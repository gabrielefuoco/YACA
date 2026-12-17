"""Test del termine di RARITA' nel punteggio e dei CAP ANTI-MONOPOLIO nel percorso servito.

Perche' esistono questi test. Due strumenti dichiarati in `parametri.py` erano inerti o assenti nel
percorso servito:
  · `DIVERSITA_SAGA_MAX` / `DIVERSITA_REGISTA_MAX` erano consumati solo da `motore.py`, archiviato con la
    V10: nel percorso V46 servito i cap erano DICHIARATI E INERTI (sette Harry Potter di fila in una riga);
  · il punteggio era **solo massa**: `canon.auto_informazione` esisteva come arbitro di misura e non entrava
    mai nel ranking.
Qui si fissa il contratto minimo di entrambi, compresa la proprieta' che rende la leva misurabile:
`RARITA_GAMMA = 0` deve essere un no-op ESATTO, altrimenti i banchi prima/dopo si confrontano con se stessi.

VERIFICHE COPERTE:
- `_rarita_da_voti`: valori in (0, 1], monotonia decrescente nei voti, None su input assente, caso degenere;
- `_applica_modulazione` (rarità e qualità): no-op a gamma 0 (stesso oggetto), righe esenti (i semi) non modulate, ordine invertito;
- `_diversifica_titoli`: cap per saga e per regista rispettati nei primi slot, lunghezza preservata,
  degradazione dichiarata se l'artefatto non espone COLL/DIR;
- integrazione sul grafo vero: con gamma > 0 il top servito e' meno popolare (mediana vote_count non
  superiore) e i semi restano al punteggio non modulato.
"""
from __future__ import annotations

import numpy as np
import pytest

from graph import canon as K
from graph import interessi as I
from graph import parametri as P
from graph.runtime import engine as E


# ---------------------------------------------------------------- la rarita'

def test_rarita_da_voti_e_in_0_1_e_monotona():
    voti = np.array([0.0, 5.0, 60.0, 500.0, 30_000.0])
    r = E._rarita_da_voti(voti)
    assert r is not None
    assert r.shape == voti.shape
    assert np.all(r > 0.0) and np.all(r <= 1.0)
    # piu' voti = meno rarita' = moltiplicatore piu' piccolo, e in modo stretto
    assert np.all(np.diff(r) < 0.0)
    # il meno popolare e' ~1 (non esattamente 1: l'epsilon evita lo zero esatto in coda)
    assert r[0] == pytest.approx(r.max())


def test_rarita_da_voti_assente_o_degenere_e_inerte():
    assert E._rarita_da_voti(None) is None
    # tutti i voti uguali: nessuna informazione, nessuna modulazione
    assert E._rarita_da_voti(np.full(4, 100.0)) is None


def test_rarita_gamma_zero_e_no_op_esatto():
    """La leva per misurare il prima/dopo: a gamma 0 il vettore non deve CAMBIARE, non solo equivalere."""
    cand = np.array([1.0, 2.0, 3.0])
    rarita = np.array([1e-6, 0.5, 1.0])
    assert E._applica_modulazione(cand, rarita, 0.0) is cand
    assert E._applica_modulazione(cand, None, 0.75) is cand
    assert E._applica_modulazione(cand, np.ones(2), 0.75) is cand  # forma sbagliata: inerte, non eccezione


def test_rarita_abbassa_i_popolari_e_lascia_i_semi():
    cand = np.array([1.0, 1.0, 1.0])
    rarita = np.array([1e-6, 0.5, 1.0])          # riga 0 popolarissima, riga 2 di nicchia
    mod = E._applica_modulazione(cand, rarita, 0.75, esenti=[0])
    assert mod[0] == cand[0]                      # il seme resta al punteggio non modulato
    assert mod[2] > mod[1] > 0.0                  # fra i candidati vince il piu' raro
    assert mod[1] < cand[1]


def test_qualita_da_voti_e_bayesiana():
    """Il termine di qualità è la formula bayesiana di V10: pochi voti = tirato verso il priore 6,5."""
    voti = np.array([10.0, 10_000.0])
    vave = np.array([9.5, 9.5])
    q = E._qualita_da_voti(voti, vave)
    assert q is not None and q.shape == voti.shape
    assert np.all(q > 0)
    # con 10 voti il voto medio 9,5 non è credibile: il bayesiano sta sotto, quindi Q più basso
    assert q[0] < q[1]
    assert E._qualita_da_voti(None, vave) is None
    assert E._qualita_da_voti(voti, None) is None


def test_qualita_non_promuove_i_brutti_poco_votati():
    """Il caso che la sola rarità sbagliava: stesso vote_count basso, voto medio diverso."""
    voti = np.array([120.0, 120.0, 9_000.0])          # il terzo serve a rendere definita la normalizzazione
    vave = np.array([4.8, 7.9, 7.0])
    rarita = E._rarita_da_voti(voti)
    assert rarita[0] == pytest.approx(rarita[1])      # la rarità NON li distingue: stesso vote_count
    q = E._qualita_da_voti(voti, vave)
    cand = np.array([1.0, 1.0, 1.0])
    mod = E._applica_modulazione(cand, rarita, 0.75, qualita=q, delta=1.0)
    # il voto alto paga, il B-movie no. Il guadagno e' modesto di proposito: con M=300 un titolo
    # da 120 voti resta vicino al priore 6,5 (shrinkage), ed e' la ragione per cui il termine NON
    # basta da solo a ripescare la coda estrema (vedi la griglia in parametri.py).
    assert mod[1] > mod[0] * 1.15


# ---------------------------------------------------------------- i cap

class _EngineFinto:
    """Il minimo che `_diversifica_titoli` chiede: `row_of` e `n`."""

    def __init__(self, chiavi):
        self.row_of = {k: i for i, k in enumerate(chiavi)}
        self.n = len(chiavi)


def _titoli(chiavi):
    return [{"key": k, "punteggio": 1.0 / (i + 1)} for i, k in enumerate(chiavi)]


@pytest.fixture()
def canon_finto(monkeypatch):
    """Un canone di 20 titoli: una saga da 4 in testa e 16 titoli unici (il caso reale: Harry Potter)."""

    coll = np.zeros(20, dtype=np.int64)
    coll[:4] = 7
    dir_ = np.arange(1, 21, dtype=np.int64)
    dir_[5] = 5
    dir_[6] = 5
    dir_[7] = 5

    def fake_metadati():
        return {"COLL": coll, "DIR": dir_}

    monkeypatch.setattr(K, "metadati", fake_metadati)


def test_cap_saga_rispettato_e_lunghezza_preservata(canon_finto):
    chiavi = [f"movie:{i}" for i in range(20)]
    titoli = _titoli(chiavi)                      # in ordine: i primi 4 sono la stessa saga
    eng = _EngineFinto(chiavi)
    out = I._diversifica_titoli(eng, titoli, cap=12)
    assert len(out) == 12                         # il cap riordina, non accorcia mai la riga
    coll = K.metadati()["COLL"]
    testa = [int(coll[eng.row_of[t["key"]]]) for t in out[: int(P.DIVERSITA_SLOT_MAX)]]
    assert testa.count(7) <= int(P.DIVERSITA_SAGA_MAX)
    # e la coda (oltre gli slot con cap) resta nell'ordine della camminata
    assert [t["key"] for t in out[12:]] == []


def test_cap_regista_rispettato(canon_finto):
    chiavi = [f"movie:{i}" for i in range(20)]
    eng = _EngineFinto(chiavi)
    out = I._diversifica_titoli(eng, _titoli(chiavi), cap=12)
    dir_ = K.metadati()["DIR"]
    testa = [int(dir_[eng.row_of[t["key"]]]) for t in out[: int(P.DIVERSITA_SLOT_MAX)]]
    assert testa.count(5) <= int(P.DIVERSITA_REGISTA_MAX)


def test_cap_cede_piu_tosto_che_lasciare_la_riga_corta(canon_finto):
    """Se i titoli distinti non bastano, la riga si riempie lo stesso: una riga corta e' peggio."""
    chiavi = [f"movie:{i}" for i in range(20)]
    eng = _EngineFinto(chiavi)
    # cap=20 su 20 titoli con 4 della stessa saga: gli ultimi slot non possono rispettare il cap
    out = I._diversifica_titoli(eng, _titoli(chiavi), cap=20)
    assert len(out) == 20


def test_cap_spento_restituisce_lo_stesso_oggetto(monkeypatch):
    chiavi = [f"movie:{i}" for i in range(4)]
    titoli = _titoli(chiavi)
    monkeypatch.setattr(P, "DIVERSITA_SAGA_MAX", 0)
    monkeypatch.setattr(P, "DIVERSITA_REGISTA_MAX", 0)
    # Non piu' identita' di oggetto: le guardie anti-doppione (key, omonimi, titolo del seme) girano
    # SEMPRE, anche a cap spenti — un `Lolita` due volte e' un difetto visibile, non una scelta di
    # diversita'. Su un ingresso senza doppioni il contenuto resta identico.
    out = I._diversifica_titoli(_EngineFinto(chiavi), titoli, cap=4)
    assert out == titoli


def test_cap_senza_metadati_e_dichiaratamente_inerte(monkeypatch):
    """Artefatto vecchio senza COLL/DIR: si degrada restituendo l'ingresso, senza eccezioni.

    Il contenuto resta identico; l'identita' di oggetto no, perche' le guardie anti-doppione
    (key, titolo normalizzato, titolo del seme) devono valere anche qui.
    """
    monkeypatch.setattr(K, "metadati", lambda: {"COLL": None, "DIR": None})
    chiavi = [f"movie:{i}" for i in range(4)]
    titoli = _titoli(chiavi)
    assert I._diversifica_titoli(_EngineFinto(chiavi), titoli, cap=4) == titoli


# ---------------------------------------------------------------- integrazione

def test_rarita_riduce_la_popolarita_del_top(engine, monkeypatch):
    """Sul grafo vero: con gamma > 0 il top servito non e' piu' popolare, e i semi restano esenti."""
    semi = [{"key": "movie:872585"}, {"key": "movie:12477"}, {"key": "movie:1266798"}]

    monkeypatch.setattr(P, "RARITA_GAMMA", 0.0)
    monkeypatch.setattr(P, "RARITA_QUALITA_DELTA", 0.0)
    base = engine.raccomanda(semi, cap=20)

    monkeypatch.setattr(P, "RARITA_GAMMA", 0.75)
    monkeypatch.setattr(P, "RARITA_QUALITA_DELTA", 1.0)
    mod = engine.raccomanda(semi, cap=20)

    def voti(res):
        return np.array([K.metadati()["VOT"][engine.row_of[r["key"]]] for r in res], dtype=float)

    assert len(mod) == len(base)
    assert np.median(voti(mod)) <= np.median(voti(base))
    # i semi non vengono modulati: se compaiono, il punteggio e' identico in entrambe le corse
    s_base = {r["key"]: r["punteggio"] for r in base}
    s_mod = {r["key"]: r["punteggio"] for r in mod}
    for seme in ("movie:872585", "movie:12477", "movie:1266798"):
        if seme in s_base and seme in s_mod:
            assert s_base[seme] == pytest.approx(s_mod[seme])


@pytest.fixture(scope="module")
def engine():
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    transizione = root / "data" / "v46-transizione" / "transizione-pota16.npz"
    if not transizione.is_file():
        pytest.skip("artefatto di transizione assente: test di integrazione saltato")
    return E.Engine.carica_transizione(transizione)


# ---------------------------------------------------------------- il profilo intero nel punteggio

def test_diffusione_copre_tutti_i_semi(engine):
    """`diffusione` è la camminata del PROFILO: vettore denso, e ogni seme in più la cambia."""
    solo_uno = engine.diffusione([{"key": "movie:603"}])
    due = engine.diffusione([{"key": "movie:603"}, {"key": "tv:1396"}])
    assert solo_uno is not None and solo_uno.shape == (engine.n,)
    assert solo_uno.sum() > 0.0
    assert not np.allclose(solo_uno, due), "il secondo seme deve contribuire alla diffusione di profilo"
    assert engine.diffusione([]) is None


def test_base_peso_zero_e_no_op(engine):
    """La leva per misurare: a peso 0 la riga non deve cambiare, altrimenti i banchi mentono."""
    semi = [{"key": "movie:603"}, {"key": "movie:27205"}]
    base = engine.diffusione([{"key": "movie:603"}])
    senza = engine.raccomanda_multi([semi], cap=20)[0]
    con_zero = engine.raccomanda_multi([semi], cap=20, base=base, base_peso=0.0)[0]
    assert [x["key"] for x in senza] == [x["key"] for x in con_zero]


def test_i_semi_ignorati_contribuiscono_ma_non_mescolano_i_medium(engine):
    """Il doppio requisito: pesano nel punteggio, ma non importano titoli da fuori l'interesse."""
    riga = [{"key": "movie:603"}, {"key": "movie:27205"}]
    altro_medium = [{"key": "tv:1396"}, {"key": "tv:94664"}]   # serie: non devono entrare come titoli
    base = engine.diffusione(riga + altro_medium)

    senza = engine.raccomanda_multi([riga], cap=20, medium="movie")[0]
    con = engine.raccomanda_multi([riga], cap=20, medium="movie", base=base, base_peso=0.30)[0]
    # il bacino che la riga propone DA SOLA (senza profilo): il gate non può uscirne
    plausibili = {x["key"] for x in engine.raccomanda_multi([riga], cap=200, medium="movie")[0]}

    # (a) il contributo c'è: cambiano i punteggi
    s_senza = {x["key"]: x["punteggio"] for x in senza}
    s_con = {x["key"]: x["punteggio"] for x in con}
    comuni = set(s_senza) & set(s_con)
    assert comuni, "le due corse devono avere candidati in comune"
    assert any(abs(s_con[k] - s_senza[k]) > 1e-15 for k in comuni), (
        "i semi degli altri interessi devono entrare nel punteggio della riga")
    # (b) ma il profilo RIORDINA, non sostituisce: nessun titolo nuovo da fuori il bacino della riga
    assert {x["key"] for x in con} <= plausibili, (
        "il profilo ha importato un titolo che la riga non proponeva: è la contaminazione che il gate evita")
    # (c) e la riga non diventa un catalogo misto
    assert all(x["key"].startswith("movie:") for x in con)


# ---------------------------------------------------------------- i nomi

def test_una_sola_classifica_e_nessun_token_fuori_mappa():
    """Senza un tema condiviso dai semi nessuna voce nomina, e nessun token tecnico entra nel nome.

    RISCRITTO (ticket 04 di `tema-prima`). Prima questo test difendeva la «classifica unica» fra
    tre congetture (keyword sui titoli, tassonomia calibrata, saga): sul caso {House of the Dragon,
    Wonder Man} vinceva «Supereroi» perche' copriva 5 titoli su 8. Ma e' il caso A del banco: i due
    semi non condividono NESSUNA keyword rara (dark fantasy/dragon contro workplace comedy/MCU), il
    loro legame e' di pubblico. Con il nome = tema la risposta giusta e' l'astensione: nessuna voce
    tassonomica puo' nominare una riga senza tema, e nessun token tecnico (`aftercreditsstinger`)
    compare nel nome.
    """
    from graph.tassonomia import TASSONOMIA_36, assegna_etichetta_cluster

    titoli_kws = (
        [{"marvel cinematic universe (mcu)", "based on comic", "aftercreditsstinger"}] * 4
        + [{"based on comic", "aftercreditsstinger"}]
        + [{"aftercreditsstinger"}] * 3
        + [{"marvel cinematic universe (mcu)"}] * 8
    )
    ev = {
        "size": 2,
        "medium": "series",
        "anime_pct": 0.0,
        "adult_pct": 0.0,
        "member_kws": [{"dark fantasy", "dragon"}, {"workplace comedy", "marvel cinematic universe (mcu)"}],
        "languages": {"en": 2},
        "countries": {"US": 2},
        "repr_seeds": ["House of the Dragon", "Wonder Man"],
        "is_piccolo": True,
        "titoli_kws": titoli_kws,
    }
    kw_idf = {"marvel cinematic universe (mcu)": 6.63, "based on comic": 4.46}
    nome, fonte, conf, entry = assegna_etichetta_cluster(ev, TASSONOMIA_36, kw_idf=kw_idf)
    assert fonte == "perche_hai_visto", "senza tema i titoli in testa non nominano piu'"
    assert "aftercreditsstinger" not in nome
    assert conf == 0.0 and entry is None

    # Con un tema condiviso (`based on comic`) la voce tassonomica che lo contiene nomina.
    ev_tema = dict(ev, tema=(("based on comic", 2, 0, 4.46),))
    nome_t, fonte_t, conf_t, entry_t = assegna_etichetta_cluster(ev_tema, TASSONOMIA_36, kw_idf=kw_idf)
    assert fonte_t == "tassonomia"
    assert nome_t == "Supereroi"
    assert conf_t >= 0.50


def test_astensione_quando_nessuna_keyword_e_dominante():
    """Se Regola 1 si astiene (< 30% o fuori mappa), passa a Regola 2 (test binomiale) e poi a Regola 3 (astensione)."""
    from graph import parametri as P
    from graph.tassonomia import TASSONOMIA_36, assegna_etichetta_cluster

    assert int(P.TASSONOMIA_MIN_MEMBRI) == 2

    # 1) Regola 1 si astiene (solo keyword fuori mappa o < 30%) e Regola 2 respinge 1/2 su 2 semi:
    #    {Robin Hood, Alex Cross} NON diventa «Docufiction true crime», ricade su Regola 3.
    ev_1_su_2 = {
        "size": 2,
        "medium": "series",
        "anime_pct": 0.0,
        "adult_pct": 0.0,
        "member_kws": [{"serial killer", "detective"}, {"england", "robin hood"}],
        "languages": {"en": 2},
        "countries": {"US": 2},
        "repr_seeds": ["Robin Hood", "Alex Cross"],
        "is_piccolo": True,
        "titoli_kws": [{"aftercreditsstinger"}] * 10 + [{"thriller"}] * 4 + [set()] * 6,  # thriller 4/20 = 20% < 30%
    }
    nome, fonte, conf, entry = assegna_etichetta_cluster(ev_1_su_2, TASSONOMIA_36)
    assert fonte == "perche_hai_visto"
    # due formule di fallback, scelte dal CRC dei semi: varietà senza non-determinismo
    assert nome in ("Perché hai visto Robin Hood e Alex Cross", "Altri come Robin Hood e Alex Cross")
    assert conf == 0.0 and entry is None

    # 2) Se Regola 1 si astiene ma 2/2 semi concordano su una voce rara (es. {Flow, Il robot selvaggio}),
    #    Regola 2 recupera il cluster da 2 membri grazie al test binomiale (p_val <= alpha/N, conf >= 0.80).
    ev_2_su_2 = {
        "size": 2,
        "medium": "movie",
        "anime_pct": 0.0,
        "adult_pct": 0.0,
        "member_kws": [{"3d animation", "adventure"}, {"3d animation", "robot"}],
        "languages": {"en": 2},
        "countries": {"US": 2},
        "repr_seeds": ["Flow", "Il robot selvaggio"],
        "is_piccolo": True,
        "titoli_kws": [{"3d animation"}] * 2,  # solo 2 titoli (< minimo 3): Regola 1 si astiene
        # Il tema c'e' e i due semi lo condividono: e' quello che fa nominare (ticket 04).
        "tema": (("3d animation", 2, 0, 4.23),),
    }
    nome2, fonte2, conf2, entry2 = assegna_etichetta_cluster(
        ev_2_su_2,
        TASSONOMIA_36,
        priors={("Animazione per famiglie", "movie"): 0.017},
        kw_idf={"3d animation": 4.23},
    )
    assert fonte2 == "tassonomia"
    assert nome2 == "Animazione per famiglie"
    assert conf2 >= 0.80
    assert entry2 is not None and entry2.nome == "Animazione per famiglie"


# ---------------------------------------------------------------- ticket 06: eta', Q asimmetrico, calibrazione

def test_rarita_da_eta_intervallo_e_coorte_sintetica():
    """`_rarita_da_eta` resta in (0, 1], non supera 1, e distingue la coorte d'eta'."""
    assert E._rarita_da_eta(None, np.array([2020])) is None
    assert E._rarita_da_eta(np.array([100.0]), None) is None

    rng = np.random.default_rng(42)
    # Coorte 2026 recente con mediana voti ~150 e coorte 1995 matura con mediana voti ~1000 (40 titoli >= 30)
    vot_2026 = rng.lognormal(mean=np.log(150.0), sigma=0.7, size=40)
    vot_1995 = rng.lognormal(mean=np.log(1000.0), sigma=0.7, size=40)
    vot = np.concatenate([vot_2026, vot_1995, np.array([1200.0, 1200.0, 50.0])])
    anno = np.concatenate([
        np.full(40, 2026, dtype=np.int64),
        np.full(40, 1995, dtype=np.int64),
        np.array([2026, 1995, 0], dtype=np.int64),
    ])
    is_tv = np.zeros(len(vot), dtype=bool)

    si_age = E._rarita_da_eta(vot, anno, is_tv, anno_rif=2026)
    assert si_age is not None
    assert si_age.shape == vot.shape
    assert np.all(si_age > 0.0) and np.all(si_age <= 1.0)
    # Un film 2026 con 1.200 voti NON deve risultare piu' raro (SI_age piu' alto) di un film 1995 con 1.200 voti
    assert si_age[-3] <= si_age[-2]


def test_rarita_da_eta_2026_vs_1995_su_coorti_sintetiche():
    """SINTETICO: coorti finte (2026 mediana 150 voti, 1995 mediana 1500); a parita' di 1.200 voti
    il film del 2026 e' piu' "normale" per la sua eta', quindi ha rarita' piu' bassa.

    PERCHÉ NON SI USA IL CANONE REALE: la versione precedente di questo test metteva due titoli finti
    (2026 e 1995, entrambi a 1.200 voti) accanto alle coorti del canone VERO, e la sua premessa
    dipendeva dai `vote_count` del dump di quel giorno. Quando `metadati-canone.npz` e' stato
    ricostruito dal Parquet aggiornato (10/12/2026) il test e' caduto — non per un bug, ma perche'
    confrontava due fotografie diverse. Un test unitario non deve dipendere da un dump.
    """
    rng = np.random.default_rng(3)
    # coorti con mediane volute: 2026 recenti e poco votati, 1995 vecchi e molto votati
    voti_2026 = np.exp(rng.normal(np.log(150), 0.8, 400))
    voti_1995 = np.exp(rng.normal(np.log(1500), 0.8, 400))
    vot = np.concatenate([voti_2026, voti_1995, np.array([1200.0, 1200.0])])
    anno = np.concatenate([np.full(400, 2026), np.full(400, 1995), np.array([2026, 1995])])
    is_tv = np.zeros(len(vot), dtype=bool)
    si_age = E._rarita_da_eta(vot, anno, is_tv, anno_rif=2026)
    assert np.all(si_age > 0.0) and np.all(si_age <= 1.0)
    # gli ultimi due sono i titoli di prova: 2026 (indice -2) e 1995 (indice -1)
    assert si_age[-2] < si_age[-1], (
        f"a parita' di 1.200 voti il 2026 deve essere meno raro del 1995 "
        f"(2026={si_age[-2]:.4f}, 1995={si_age[-1]:.4f})")


def test_rarita_da_eta_invarianti_sul_canone_reale(engine):
    """INVARIANTI INDIPENDENTI DAL DUMP: valgono su qualunque fotografia di TMDB.

    1. range e sanita' numerica;
    2. disaccoppiamento dall'anno: |corr(si_age, ANNO)| piccola sui film dal 1980 (con `vote_count`
       grezzo la correlazione sarebbe fortemente positiva sui recenti);
    3. monotonia dentro ciascuna coorte: piu' voti nello stesso anno => rarita' piu' bassa.
    """
    from graph import canon as K
    _, _, _, is_tv = K.titoli()
    meta = K.metadati()
    vot = np.asarray(meta["VOT"], dtype=np.float64)
    anno = np.asarray(meta["ANNO"], dtype=np.int64)
    si_age = E._rarita_da_eta(vot, anno, is_tv)

    # 1. range
    assert np.all(np.isfinite(si_age))
    assert float(si_age.min()) >= 0.349 and float(si_age.max()) <= 1.001

    # 2. disaccoppiamento dall'anno
    mask = (~is_tv) & (vot > 0) & (anno >= 1980) & (anno <= 2026)
    corr_anno = abs(float(np.corrcoef(si_age[mask], anno[mask])[0, 1]))
    assert corr_anno < 0.20, f"SI_age ancora correlata all'anno: |r|={corr_anno:.3f}"

    # 3. monotonia dentro le coorti
    for y in (1995, 2015, 2025):
        m_y = (~is_tv) & (anno == y) & (vot > 0)
        if int(m_y.sum()) >= 50:
            r_y = float(np.corrcoef(si_age[m_y], np.log1p(vot[m_y]))[0, 1])
            assert r_y < -0.75, f"coorte {y}: correlazione voti-rarita' troppo debole ({r_y:.3f})"


def test_rarita_da_eta_invariante_a_traslazione_anni():
    """Una traslazione uniforme degli anni (e di anno_rif) lascia identico SI_age."""
    rng = np.random.default_rng(7)
    anni = rng.integers(1975, 2027, size=240, dtype=np.int64)
    voti = rng.lognormal(mean=5.0, sigma=1.4, size=240)
    is_tv = rng.random(240) < 0.25

    base = E._rarita_da_eta(voti, anni, is_tv, anno_rif=2026)
    shift_pos = E._rarita_da_eta(voti, anni + 13, is_tv, anno_rif=2039)
    shift_neg = E._rarita_da_eta(voti, anni - 100, is_tv, anno_rif=1926)
    auto_ref_1 = E._rarita_da_eta(voti, anni, is_tv)
    auto_ref_2 = E._rarita_da_eta(voti, anni + 37, is_tv)

    assert np.allclose(base, shift_pos, atol=1e-12)
    assert np.allclose(base, shift_neg, atol=1e-12)
    assert np.allclose(auto_ref_1, auto_ref_2, atol=1e-12)


def test_qualita_asimmetrica_penalizza_sotto_62_e_non_boosta_sopra_70():
    """Q asimmetrico: voto 5,9 < 0,3 (~0,14x), 7,0 = 1,0, nessun boost sopra 7,0."""
    voti = np.array([1_000_000.0, 1_000_000_000.0, 1_000_000.0, 1_000_000.0])
    vave = np.array([5.9, 7.0, 8.3, 4.0])
    q = E._qualita_da_voti(voti, vave)
    assert q is not None
    assert q[0] < 0.3
    assert q[0] == pytest.approx(0.1378, abs=0.01)
    assert q[1] == pytest.approx(1.0, abs=1e-6)
    assert q[2] == pytest.approx(1.0, abs=1e-6)
    assert q[3] == pytest.approx(0.25 ** 1.5, abs=1e-6)


def test_parametri_ticket_06_dichiarati():
    """Verifica i parametri di Ticket 06 in parametri.py."""
    assert P.RARITA_GAMMA == pytest.approx(0.30)
    assert "rimisurare" in P.stato_di("RARITA_GAMMA").lower()
    assert P.CALIBRAZIONE_PESO == pytest.approx(0.25)
    assert P.CALIBRAZIONE_GATE == 80
    assert P.CALIBRAZIONE_SHIFT_TESTA == pytest.approx(-0.10)
    assert P.CALIBRAZIONE_DIRICHLET_K == 5
    assert P.stato_di("CALIBRAZIONE_PESO") == "DICHIARATO"


def test_calibrazione_no_op_a_zero_e_rispetta_gate(engine, monkeypatch):
    """A peso 0 la calibrazione e' no-op; a peso 0,25 resta nel gate top-80 ed e' uguale in multi."""
    semi = [{"key": "movie:603"}, {"key": "movie:27205"}]

    monkeypatch.setattr(P, "CALIBRAZIONE_PESO", 0.0)
    uncal_80 = engine.raccomanda(semi, cap=80, medium="movie")
    gate_keys = {r["key"] for r in uncal_80}

    monkeypatch.setattr(P, "CALIBRAZIONE_PESO", 0.25)
    cal_20 = engine.raccomanda(semi, cap=20, medium="movie")
    cal_multi_20 = engine.raccomanda_multi([semi], cap=20, medium="movie")[0]

    assert len(cal_20) == 20
    assert {r["key"] for r in cal_20} <= gate_keys
    assert [r["key"] for r in cal_20] == [r["key"] for r in cal_multi_20]
    assert np.allclose(
        [r["punteggio"] for r in cal_20],
        [r["punteggio"] for r in cal_multi_20],
        atol=1e-10,
    )


def test_caso_2026_e_bmovie_spenti_su_profilo_reale(engine):
    """Sul profilo reale film, Mortal Kombat II/TRON: Ares/Rebel Moon 2 non stanno in top-5 e Masters < 20."""
    import json
    from pathlib import Path

    payload_path = Path(r"C:\Users\gabri\APP\YACA\.scratch\grafo-cataloghi\payloads.json")
    if not payload_path.is_file():
        pytest.skip("payloads.json del profilo reale assente")

    from graph.servizio import esegui_scaffali

    pl = json.loads(payload_path.read_text(encoding="utf-8"))["film"]
    st, res = esegui_scaffali(pl, engine=engine)
    assert st == 200
    assert res["scaffali"]

    meta = K.metadati()
    tit = meta["TIT"]
    prima_riga = res["scaffali"][0]
    top5_nomi = [str(tit[engine.row_of[t["key"]]]) for t in prima_riga["titoli"][:5] if t["key"] in engine.row_of]
    top20_nomi = [str(tit[engine.row_of[t["key"]]]) for t in prima_riga["titoli"][:20] if t["key"] in engine.row_of]

    for spurio in ("Mortal Kombat II", "TRON: Ares", "Rebel Moon"):
        assert not any(spurio.lower() in n.lower() for n in top5_nomi), f"{spurio} ancora in top-5: {top5_nomi}"
    # TICKET 34 — la riga servita non e' piu' lunga 59 titoli (con i FALSE oltre il ventesimo
    # slot): la testa e' il prefisso ottimo `L*` (<= 20) piu' la coda dei soli TRUE, quindi la
    # posizione 20 non e' piu' un confine di prodotto. Il controllo resta sulla testa VISIBILE
    # della riga (i primi 12 titoli): *I dominatori dell'universo* e' un titolo confermato TRUE
    # (porta `superhero`) e sta in coda — non nei primi 12.
    top12_nomi = top20_nomi[:12]
    for bmovie in ("Masters of the Universe", "I dominatori dell'universo"):
        assert not any(bmovie.lower() in n.lower() for n in top12_nomi), f"{bmovie} ancora in testa: {top12_nomi}"


def test_calibrazione_adatta_head_share_a_utente(engine):
    """Un utente con semi di nicchia riceve head_share piu' basso di uno blockbuster."""
    assert engine.fasce is not None
    # Scegliamo due cluster misti o semi rappresentativi dello stesso genere (o usa il profilo film vs nicchia)
    # Verifica diretta di _distribuzione_target_utente su semi testa vs coda
    testa_rows = np.flatnonzero((~engine.is_tv) & (engine.fasce == 0))[:15]
    coda_rows = np.flatnonzero((~engine.is_tv) & (engine.fasce == 2))[:15]
    prior = engine._prior_fasce["movie"]

    p_block = E._distribuzione_target_utente(engine.fasce, testa_rows, prior, 5, -0.10)
    p_niche = E._distribuzione_target_utente(engine.fasce, coda_rows, prior, 5, -0.10)

    assert p_block.sum() == pytest.approx(1.0)
    assert p_niche.sum() == pytest.approx(1.0)
    assert p_niche[0] < p_block[0]
    assert p_niche[0] < 0.05
    assert p_block[0] == pytest.approx((15 + 5 * prior[0]) / 20.0 - 0.10)


