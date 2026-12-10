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
    assert I._diversifica_titoli(_EngineFinto(chiavi), titoli, cap=4) is titoli


def test_cap_senza_metadati_e_dichiaratamente_inerte(monkeypatch):
    """Artefatto vecchio senza COLL/DIR: si degrada restituendo l'ingresso, senza eccezioni."""
    monkeypatch.setattr(K, "metadati", lambda: {"COLL": None, "DIR": None})
    chiavi = [f"movie:{i}" for i in range(4)]
    titoli = _titoli(chiavi)
    assert I._diversifica_titoli(_EngineFinto(chiavi), titoli, cap=4) is titoli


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

def test_la_regola_1_vince_sulla_tassonomia():
    """Regola 1 (keyword condivise sulla testa della riga) vince su Regola 2 (tassonomia) e non usa token fuori mappa."""
    from graph.tassonomia import TASSONOMIA_36, assegna_etichetta_cluster

    # Caso {House of the Dragon, Wonder Man}: senza Regola 1 la vecchia maggioritaria lo chiamava
    # «Sitcom animate»; con Regola 1 i primi 8 titoli (NAMING_KW_TOP_TITOLI=8) condividono MCU (4/8)
    # e Dal fumetto (5/8), mentre `aftercreditsstinger` (8/8, fuori mappa) non deve MAI comparire.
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
    assert fonte == "keyword"
    assert nome == "Marvel · Dal fumetto"
    assert "aftercreditsstinger" not in nome
    assert conf == 0.50
    assert entry is None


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
    assert nome == "Perché hai visto Robin Hood e Alex Cross"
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
