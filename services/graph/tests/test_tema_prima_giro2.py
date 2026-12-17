"""Test del giro 2 di `tema-prima`: i sette difetti trovati dalla code review (ticket 07-12).

Perche' esiste questo file. I ticket 07-12 non aggiungono una funzione nuova: chiudono un difetto
di COERENZA (il tema era tre cose diverse) e una serie di promesse non mantenute (nessun rollback,
la guardia che svuota il profilo, la mappa che nomina con chiavi che non esistono, i parametri
appesi). I test stanno qui, uno per ticket, con il nome che il ticket chiede:

  · 07 `test_il_nome_di_una_riga_e_presente_nei_titoli_del_suo_medium`
  · 07 `test_un_cluster_su_aftercreditsstinger_non_esiste`
  · 08 `test_la_guardia_non_svuota_il_profilo`
  · 08 `test_nessuna_riga_di_cluster_servita_senza_nome`
  · 09 `test_il_flag_spegne_il_veto_non_i_nomi`
  · 10 `test_la_mappa_ha_chiavi_nel_vocabolario_e_valori_conformi`
  · 11 `test_nessuna_riga_di_astensione_ha_la_forma_di_una_saga`
  · 12 `test_etichette_troppo_vicine_parola_intera`
  · 12 `test_ogni_parametro_ha_un_lettore`
"""
from __future__ import annotations

import ast
import json
import pathlib
import re

import numpy as np
import pytest
import scipy.sparse as sp

from graph import camminata as _cam
from graph import canon as K
from graph import interessi as I
from graph import parametri as P
from graph.etichette_kw import ETICHETTE_KW, STRUCTURAL_KEYWORDS, etichette_troppo_vicine
from graph.tassonomia import TASSONOMIA_36, assegna_etichetta_cluster, reset_cache_tassonomia

RADICE = pathlib.Path(__file__).resolve().parents[3]


# ==============================================================================
# 07 — il tema e' uno solo, e il nome non puo' dire cio' che i titoli non mostrano
# ==============================================================================

def _matrice_con_nomi(nomi: list[str], righe_kw: dict[int, list[str]], n: int) -> sp.csr_matrix:
    rr, cc, vv = [], [], []
    for r, kws in righe_kw.items():
        for k in kws:
            rr.append(r)
            cc.append(nomi.index(k))
            vv.append(1.0)
    return sp.csr_matrix((vv, (rr, cc)), shape=(n, len(nomi)), dtype=np.float32)


def _tema(m_rows, nomi, righe_kw, n, titoli_rows=None):
    X = _matrice_con_nomi(nomi, righe_kw, n)
    return I.tema_riga(m_rows, X, nomi, titoli_rows=titoli_rows)


def test_il_nome_di_una_riga_e_presente_nei_titoli_del_suo_medium(monkeypatch):
    """Una keyword che i titoli serviti non hanno non puo' nominare la riga (ticket 07).

    E' il difetto che il giro 1 lasciava aperto: `05_congruo series` si chiamava «Internet» con
    cinque serie che `internet` non ce l'avevano, perche' il tema veniva calcolato sull'intero
    cluster (5 serie + 2 film). Il tema si calcola sui SEMI del medium E sui titoli serviti.
    """
    monkeypatch.setattr(I, "_NOMINABILI_CACHE", None)
    monkeypatch.setattr(I, "_IDF_KW_CACHE", None)
    nomi = ["internet", "cyberpunk", "aftercreditsstinger"]
    righe_kw = {
        0: ["internet", "cyberpunk", "aftercreditsstinger"],
        1: ["internet", "cyberpunk"],
        2: ["cyberpunk"],
        3: ["cyberpunk"],
    }
    # senza titoli: il tema esiste (i due semi condividono `internet` e `cyberpunk`)
    assert [t[0] for t in _tema([0, 1], nomi, righe_kw, 4)][:2] == ["internet", "cyberpunk"]
    # con i titoli che NON portano `internet`: quel tema sparisce, resta `cyberpunk`
    tema = _tema([0, 1], nomi, righe_kw, 4, titoli_rows=[2, 3])
    assert [t[0] for t in tema] == ["cyberpunk"], tema
    # con i titoli che non portano nessuna delle due: niente nome, la riga non si serve
    righe_kw[4] = []
    assert _tema([0, 1], nomi, righe_kw, 5, titoli_rows=[4]) == ()
    # e con NESSUN titolo servito (lista vuota) la riga non ha comunque un nome
    assert _tema([0, 1], nomi, righe_kw, 5, titoli_rows=[]) == ()


def test_un_cluster_su_aftercreditsstinger_non_esiste(monkeypatch):
    """`aftercreditsstinger` non e' nominabile: non puo' tenere insieme due semi (ticket 07).

    Nel giro 1 era proprio questa keyword (idf 5,01) a formare un cluster sul profilo reale,
    mentre `anime`, `based on manga` e `magic` (idf 2,97-4,3) restavano fuori. L'ammissione ora e'
    la mappa, non la rarita': la spazzatura strutturale non ha un'etichetta, quindi non forma righe.
    """
    monkeypatch.setattr(I, "_NOMINABILI_CACHE", None)
    monkeypatch.setattr(I, "_IDF_KW_CACHE", None)
    nomi = ["aftercreditsstinger", "duringcreditsstinger", "based on novel or book"]
    righe_kw = {0: nomi[:], 1: nomi[:]}
    assert _tema([0, 1], nomi, righe_kw, 2) == ()
    for k in nomi:
        assert k not in ETICHETTE_KW
    # e una keyword vera, con idf basso, ADESSO ammette: `anime` (idf 2,97) non e' piu' esclusa
    nomi2 = ["anime", "aftercreditsstinger"]
    tema = _tema([0, 1], nomi2, {0: nomi2, 1: nomi2}, 2)
    assert [t[0] for t in tema] == ["anime"], tema


def test_il_nome_servito_e_il_tema_della_riga_non_del_cluster(monkeypatch):
    """Il nome esce dal tema della RIGA (semi del medium + titoli), non da quello del cluster."""
    monkeypatch.setattr(I, "_NOMINABILI_CACHE", None)
    ev = {
        "size": 2,
        "medium": "series",
        "anime_pct": 0.0,
        "adult_pct": 0.0,
        "member_kws": [],
        "languages": {},
        "countries": {},
        "repr_seeds": ["Serie Uno"],
        "solo_watchlist": False,
        "tema": (("cyberpunk", 2, 0, 5.0),),
    }
    nome, fonte, _conf, _entry = assegna_etichetta_cluster(ev, tassonomia=[])
    assert (nome, fonte) == (ETICHETTE_KW["cyberpunk"], "tema")


# ==============================================================================
# 08 — la verifica dopo la nomina e il pavimento
# ==============================================================================

def _mondo_pavimento(monkeypatch, confermate: int = 2):
    """14 coppie di semi, ognuna con un tema in mappa; solo `confermate` hanno i titoli giusti.

    Il grafo unisce ogni coppia e nient'altro (25 vicini disgiunti per coppia), la matrice keyword
    da' a ogni coppia la sua keyword tematica, e la testa della camminata e' controllata: per le
    coppie "confermate" i primi 25 candidati portano la keyword, per le altre no. Cosi' la guardia
    sulla testa tiene `confermate` righe e scarta le altre 12 — che e' il caso del ticket 08.
    """
    from graph.runtime import Engine

    reset_cache_tassonomia()
    nomi_tema = [
        "horror", "magic", "anime", "isekai", "slasher", "zombie", "vampire", "western",
        "samurai", "musical", "christmas", "heist", "mafia", "alien",
    ]
    n_coppie = len(nomi_tema)
    n_nodes = 40 + n_coppie * 30
    keys = [f"movie:{1000 + i}" for i in range(n_nodes)]
    titles = [f"Titolo {1000 + i}" for i in range(n_nodes)]

    w_rows, w_cols, w_vals = [], [], []
    t_rows, t_cols, t_vals = [], [], []
    righe_kw: dict[int, list[str]] = {}
    for g in range(n_coppie):
        a, b = 2 * g, 2 * g + 1
        vicini = list(range(40 + g * 30, 40 + g * 30 + 25))
        for s in (a, b):
            righe_kw[s] = [nomi_tema[g]]
            for c in vicini:
                w_rows.extend([s, c])
                w_cols.extend([c, s])
                w_vals.extend([1.0, 1.0])
            for c in vicini:
                t_rows.extend([s, c])
                t_cols.extend([c, s])
                t_vals.extend([1.0, 1.0])
            # La testa della camminata: le coppie "confermate" hanno il tema in 5 titoli su 5, le
            # altre in 2 su 5. Con ZERO titoli la riga non avrebbe nemmeno il tema (ticket 07) e
            # non sarebbe ripescabile: il pavimento non avrebbe niente da riammettere.
            # DAL TICKET 29 (M1) la riga servita deve avere >= 10 titoli veri sui primi 12 (e >= 8
            # in tutto): il mondo sintetico dava 5 titoli col tema, cioe' una riga che il filtro
            # hard della finestra 12 ucciderebbe per costruzione. 14 tiene la stessa differenza fra
            # coppie confermate e no (14 contro 2) e lascia in piedi il mondo che questo test misura.
            n_testa = 14 if g < confermate else 2
            for c in vicini[:n_testa]:
                righe_kw[c] = [nomi_tema[g]]
    W_aff = sp.csr_matrix((w_vals, (w_rows, w_cols)), shape=(n_nodes, n_nodes), dtype=np.float32)
    M_tr = sp.csr_matrix((t_vals, (t_rows, t_cols)), shape=(n_nodes, n_nodes), dtype=np.float32)

    eng = Engine()
    eng.Tr = _cam.transizione(M_tr).tocsr()
    eng.n = n_nodes
    eng.keys = keys
    eng.row_of = {k: i for i, k in enumerate(keys)}
    eng.is_tv = np.zeros(n_nodes, dtype=bool)
    eng.nep = np.ones(n_nodes, dtype=np.float64)
    eng.tmdb_ids = np.array([1000 + i for i in range(n_nodes)], dtype=np.int64)
    eng.mediums = np.full(n_nodes, "movie", dtype=object)
    eng.rarita = np.ones(n_nodes, dtype=np.float64)
    eng.qualita = np.ones(n_nodes, dtype=np.float64)
    eng.anime = np.zeros(n_nodes, dtype=bool)
    eng.kids_ok = np.ones(n_nodes, dtype=bool)
    eng.tono = np.zeros(n_nodes, dtype=np.float32)
    eng.complessita = np.zeros(n_nodes, dtype=np.float32)
    eng.assi_errore = None

    monkeypatch.setattr(
        K,
        "metadati",
        lambda: {
            "TIT": np.array(titles),
            "ANNO": np.full(n_nodes, 2020, dtype=np.int64),
            "ANIME": np.zeros(n_nodes, dtype=bool),
            "ADULTO": np.zeros(n_nodes, dtype=bool),
            "COLL": None,
            "DIR": None,
        },
    )
    monkeypatch.setattr(I, "_carica_tmdb_extra", lambda: {})
    X = _matrice_con_nomi(nomi_tema, righe_kw, n_nodes)
    monkeypatch.setattr(I, "_carica_tfidf_keywords", lambda dir_path=None: (nomi_tema, X))
    monkeypatch.setattr(I, "_NOMINABILI_CACHE", None)
    monkeypatch.setattr(I, "_IDF_KW_CACHE", None)
    monkeypatch.setattr(I, "_idf_keywords", lambda X_kw: np.full(X_kw.shape[1], 5.0))
    (RADICE / "services").as_posix()
    semi = [{"key": keys[2 * g + i], "tipo": "liked", "plays": 1.0, "medium": "movie"}
            for g in range(n_coppie) for i in (0, 1)]
    return eng, W_aff, semi, n_coppie


def test_la_guardia_non_svuota_il_profilo(monkeypatch):
    """La guardia scarta, ma il profilo non si buca: si riempie fino a `RIGHE_PAVIMENTO` (08).

    Nel giro 1 la guardia scartava e nessuno riempiva il budget: 13 profili su 40 sotto le 12
    righe, minimo 4. Qui il mondo sintetico ha 14 coppie e solo 2 con la testa che conferma: senza
    ripescaggio si servono 2 righe, col ripescaggio si arriva al pavimento.
    """
    monkeypatch.setattr(P, "RIGHE_DA_TEMA", True)
    eng, W_aff, semi, n_coppie = _mondo_pavimento(monkeypatch, confermate=2)
    # DAL TICKET 27 il pavimento esiste SOLO per i profili freddi (< 10 semi): questo mondo
    # sintetico ne ha 14 coppie, quindi qui si dichiara freddo per esercitare il meccanismo.
    monkeypatch.setattr(P, "PARACADUTE_SEMI_SOTTO", 100)

    monkeypatch.setattr(P, "RIGHE_PAVIMENTO", 0)
    senza = I.scaffali(engine=eng, semi=semi, medium="movie", n=16, cap=100, W_aff=W_aff)
    assert len(senza) < 12, [sh.nome for sh in senza]

    monkeypatch.setattr(P, "RIGHE_PAVIMENTO", 12)
    con = I.scaffali(engine=eng, semi=semi, medium="movie", n=16, cap=100, W_aff=W_aff)
    # Per una chiamata di UN medium il pavimento e' `min(6, RIGHE_PAVIMENTO)` (l'app mostra 6+6):
    # con medium=None sarebbe 12. Qui si misura il meccanismo, non il numero della home.
    assert len(con) >= 6, [sh.nome for sh in con]
    assert any(getattr(sh, "_ripescata", False) for sh in con), \
        "il pavimento si e' riempito senza ripescare nessuna riga scartata"
    assert all(sh.nome_fonte != "perche_hai_visto" or getattr(sh, "is_miniriga", False)
               for sh in con)


def test_nessuna_riga_di_cluster_servita_senza_nome(monkeypatch):
    """Una riga di >= 2 semi senza nome non si serve: e' la verifica DOPO la nomina (ticket 08).

    Nel giro 1 la guardia girava prima della nomina finale, e la nomina poteva ripiegare su
    «Perché hai visto X» una riga gia' ammessa (`33_random`, «Altri come Il bambino nella valigia»).
    """
    monkeypatch.setattr(P, "RIGHE_DA_TEMA", True)
    monkeypatch.setattr(P, "RIGHE_PAVIMENTO", 0)
    eng, W_aff, semi, _n = _mondo_pavimento(monkeypatch, confermate=4)
    righe = I.scaffali(engine=eng, semi=semi, medium="movie", n=16, cap=100, W_aff=W_aff)
    for sh in righe:
        if getattr(sh, "is_miniriga", False) or len(sh.seeds_indices) < 2:
            continue
        assert sh.nome_fonte in I.FONTI_NOMINATE, (sh.nome, sh.nome_fonte, sh.size)


# ==============================================================================
# 09 — l'interruttore spegne veto e guardia, mai il diritto al nome
# ==============================================================================

def test_il_flag_spegne_il_veto_non_i_nomi(monkeypatch):
    """`RIGHE_DA_TEMA=False` riporta le righe di prima, non azzera i nomi (ticket 09)."""
    monkeypatch.setattr(P, "RIGHE_DA_TEMA", True)
    eng, W_aff, semi, _n = _mondo_pavimento(monkeypatch, confermate=2)

    con = I.scaffali(engine=eng, semi=semi, medium="movie", n=16, cap=100, W_aff=W_aff)
    nominate_con = [sh for sh in con if sh.nome_fonte in I.FONTI_NOMINATE]

    monkeypatch.setattr(P, "RIGHE_DA_TEMA", False)
    senza = I.scaffali(engine=eng, semi=semi, medium="movie", n=16, cap=100, W_aff=W_aff)
    nominate_senza = [sh for sh in senza if sh.nome_fonte in I.FONTI_NOMINATE]
    # il diritto al nome resta: il tema c'e' e la riga si chiama col tema
    assert nominate_senza, [(sh.nome, sh.nome_fonte) for sh in senza]
    assert any(sh.nome_fonte == "tema" for sh in senza)
    # e la guardia non scarta piu' niente: nessuna riga di cluster finisce sull'astensione
    for sh in senza:
        if getattr(sh, "is_miniriga", False) or len(sh.seeds_indices) < 2:
            continue
        assert sh.nome_fonte in I.FONTI_NOMINATE, (sh.nome, sh.nome_fonte)
    assert len(senza) >= len(con)
    assert len(nominate_senza) >= len(nominate_con) or len(nominate_con) == 0


def test_l_alias_deprecato_spegne_lo_stesso_interruttore(monkeypatch):
    """`CLUSTERING_PROVA_TEMA` resta un alias di `RIGHE_DA_TEMA` per una release (ticket 09)."""
    monkeypatch.setattr(P, "RIGHE_DA_TEMA", True)
    assert I.righe_da_tema() is True
    monkeypatch.setattr(P, "CLUSTERING_PROVA_TEMA", False)
    assert I.righe_da_tema() is False
    monkeypatch.setattr(P, "CLUSTERING_PROVA_TEMA", None)
    assert I.righe_da_tema() is True


# ==============================================================================
# 10 — la mappa: chiavi nel vocabolario, nessun doppione, valori conformi
# ==============================================================================

def _vocabolario_keyword() -> set[str]:
    p = RADICE / "services/graph/data/kw-tfidf/vocab.json"
    if not p.is_file():
        pytest.skip("vocabolario kw-tfidf assente")
    voci = json.loads(p.read_text(encoding="utf-8"))
    return {v.split(":", 1)[1] for v in voci if v.startswith("kw:")}


def _chiavi_sorgente_mappa() -> list[str]:
    """Le chiavi del DIZIONARIO `ETICHETTE_KW` lette dall'AST (non dal file: i duplicati contano)."""
    return list(_coppie_sorgente_mappa().keys())


def _coppie_sorgente_mappa() -> dict:
    """`chiave -> etichetta` del dizionario `ETICHETTE_KW` letto dall'AST del sorgente."""
    albero = ast.parse((RADICE / "services/graph/etichette_kw.py").read_text(encoding="utf-8"))
    for nodo in albero.body:
        if isinstance(nodo, ast.AnnAssign) and getattr(nodo.target, "id", "") == "ETICHETTE_KW":
            return {k.value: v.value for k, v in zip(nodo.value.keys, nodo.value.values)}
    raise AssertionError("ETICHETTE_KW non trovato")


def test_la_mappa_ha_chiavi_nel_vocabolario_e_valori_conformi():
    """L'invariante al posto della soglia numerica (ticket 10).

    Dal ticket 04 la mappa E' il naming: una chiave che non esiste fra le keyword del canone non
    puo' mai scattare (e' una riga che sparisce), un doppione e' una voce che il dizionario
    collassa in silenzio, un valore fuori stile arriva dritto all'utente.
    """
    vocab = _vocabolario_keyword()
    morte = sorted(k for k in ETICHETTE_KW if k not in vocab)
    assert morte == [], f"chiavi che non esistono nel vocabolario: {morte}"

    chiavi = _chiavi_sorgente_mappa()
    doppioni = sorted({k for k in chiavi if chiavi.count(k) > 1})
    assert doppioni == [], f"chiavi duplicate nel dizionario: {doppioni}"
    # TICKET 42: le etichette SPENTE (`clausole_g11.VOCI_DISATTIVATE_G11`) escono dalla mappa
    # all'import. TICKET 48 (G13-2): anche le etichette del ramo `tema` spente dal sync
    # (`VOCI_DISATTIVATE_G13`: Dal manga, Shōnen, Seinen, Shōjo, Nazismo, Occupazione nazista).
    # Il conto del sorgente e quello della mappa differiscono ESATTAMENTE di quelle.
    from graph.clausole_g11 import (VOCI_DISATTIVATE_G11 as _SPENTE_G11,
                                    VOCI_DISATTIVATE_G13 as _SPENTE_G13)
    _spente_set = set(_SPENTE_G11) | set(_SPENTE_G13)
    _coppie = _coppie_sorgente_mappa()
    _spente = sorted(k for k, v in _coppie.items() if v in _spente_set)
    assert _spente, "nessuna etichetta spenta: il ticket 42 non e' applicato"
    assert len(chiavi) - len(_spente) == len(ETICHETTE_KW), (len(chiavi), len(_spente), len(ETICHETTE_KW))
    assert not (set(_spente) & set(ETICHETTE_KW)), "un'etichetta spenta e' ancora in mappa"

    assert STRUCTURAL_KEYWORDS.isdisjoint(ETICHETTE_KW.keys())
    for chiave, etichetta in ETICHETTE_KW.items():
        assert len(etichetta) <= P.NAMING_MAX_CHARS, (chiave, etichetta)
        assert "&" not in etichetta and "::" not in etichetta, (chiave, etichetta)
        assert etichetta == etichetta.strip(), (chiave, etichetta)
        assert etichetta[0].isupper(), (chiave, etichetta)
        assert "  " not in etichetta, (chiave, etichetta)

    # stesse proprieta' per la tassonomia: un token che il canone non ha e' una prova che non
    # puo' mai accendersi (`studio ghibli` spegneva «Animazione d'autore» su un film Ghibli).
    for voce in TASSONOMIA_36:
        for token in list(voce.keywords) + list(voce.firma or ()):
            assert token in vocab, (voce.nome, token)


# ==============================================================================
# 11 — la superficie: nomi saga, formato dell'astensione, badge del frontend
# ==============================================================================

def test_nessuna_riga_di_astensione_ha_la_forma_di_una_saga():
    """«Altri come X» era sia l'astensione sia il nome di ogni saga: ora la saga e' `X` (11).

    RISCRITTO DAL TICKET 14: la saga si nomina solo se la testa MOSTRA la collezione (>= 6 dei
    primi 12 titoli). Il caso con UN solo capitolo in testa — che prima bastava — oggi e' una riga
    tematica, e senza tema e' l'astensione onesta: e' il difetto «Nativity con un solo Nativity».
    """
    from graph import tassonomia as T

    ev = {
        "size": 3,
        "medium": "movie",
        "anime_pct": 0.0,
        "adult_pct": 0.0,
        "member_kws": [],
        "languages": {},
        "countries": {},
        "repr_seeds": ["Saw III", "Saw II", "Saw"],
        "solo_watchlist": False,
        "member_coll": [2150, 2150, 2150],
        "titoli_coll": [2150, 2150, 2150, 2150, 2150, 2150, 0, 0, 0, 0, 0, 0],
        "titoli_testi": ["Saw X", "Saw II", "Saw", "Saw III", "Saw IV", "Saw V",
                         "Hostel", "The Ring", "It", "Hannibal", "Alien", "Heat"],
        "member_titoli": ["Saw III", "Saw II", "Saw"],
    }
    nome, fonte, _conf, _entry = assegna_etichetta_cluster(ev, tassonomia=[])
    assert fonte == "saga"
    assert not nome.startswith("Altri come "), nome
    assert len(nome) <= P.NAMING_MAX_CHARS
    assert nome == f"{P.NAMING_SAGA_PREFISSO}{nome}"
    # UN SOLO capitolo della collezione in testa: non e' quella riga, e senza tema resta l'astensione
    poca = {**ev, "titoli_coll": [2150] + [0] * 11}
    nome_p, fonte_p, _c, _e = assegna_etichetta_cluster(poca, tassonomia=[])
    assert fonte_p == "perche_hai_visto"
    assert nome_p.startswith(("Perché hai visto ", "Altri come "))
    # e nessun nome di astensione comincia col nome secco di un franchise
    fallback, fonte_fb, _c, _e = assegna_etichetta_cluster(
        {**ev, "size": 0, "member_coll": [0], "titoli_coll": [0], "tema": ()}, tassonomia=[]
    )
    assert fonte_fb == "perche_hai_visto"
    assert fallback.startswith(("Perché hai visto ", "Altri come ")), fallback


def test_il_badge_del_frontend_conosce_ogni_fonte():
    """Il popup non mostra la stringa di codice: `tema` non esce grezzo (ticket 11, D3)."""
    percorso = RADICE / "frontend/src/components/shared/CatalogItem.tsx"
    if not percorso.is_file():
        pytest.skip("frontend assente")
    sorgente = percorso.read_text(encoding="utf-8")
    mappa = re.search(r"const NOMI_FONTE_SHELF[^{]*\{(.*?)\};", sorgente, re.S)
    assert mappa, "manca la mappa NOMI_FONTE_SHELF"
    for fonte in I.FONTI_NOMINATE + ("perche_hai_visto",):
        assert re.search(rf"\b{fonte}\s*:", mappa.group(1)), fonte
    assert "NOMI_FONTE_SHELF[nomeFonte] ?? 'Argomento'" in sorgente


# ==============================================================================
# 12 — i numeri magici diventano parametri, e i parametri hanno un lettore
# ==============================================================================

def test_etichette_troppo_vicine_parola_intera(monkeypatch):
    """La regola che blocca i composti inutili non butta via informazione vera (ticket 12)."""
    assert etichette_troppo_vicine("Mitologia giapponese", "Mitologia greca") is False
    assert etichette_troppo_vicine("Dark fantasy", "High fantasy") is True
    assert etichette_troppo_vicine("Viaggi nel tempo", "Viaggi spaziali") is False
    assert etichette_troppo_vicine("Horror", "Horror soprannaturale") is True
    assert etichette_troppo_vicine("", "Horror") is True
    # i due numeri magici sono parametri: il prefisso confronta le prime N lettere e fa mordere
    # anche le parole che differiscono solo nella desinenza (prima erano un 6 e un 4 scritti a mano)
    monkeypatch.setattr("graph.etichette_kw.NAMING_VICINE_PREFISSO", 6)
    assert etichette_troppo_vicine("Post-apocalittico", "Post-apocalittica") is True
    assert etichette_troppo_vicine("Mitologia giapponese", "Mitologia greca") is False
    monkeypatch.setattr("graph.etichette_kw.NAMING_VICINE_PREFISSO", 0)
    assert etichette_troppo_vicine("Post-apocalittico", "Post-apocalittica") is False
    monkeypatch.setattr("graph.etichette_kw.NAMING_VICINE_MIN_LEN", 20)
    assert etichette_troppo_vicine("Dark fantasy", "High fantasy") is False


# I parametri che NESSUN file di `services/` nomina, misurati al 14/12/2026 (80 su ~186). Sono
# debito preesistente, non di questo giro: molti vivono in script di misura fuori da `services/`,
# altri sono stati ritirati col loro codice e sono rimasti nella tabella. Il ticket 12 chiede che
# il conteggio non CRESCA e che i cinque nomi della Regola 1 spariscano: questo e' il cricchetto.
ORFANI_NOTI: frozenset[str] = frozenset({
    "SOGLIA_PORTAFOGLIO", "RIPESCAGGIO_MAX", "RIPESCAGGIO_TOP_PCT", "RIPESCAGGIO_VAVE_MIN",
    "NIENTE_RECENZA", "NIENTE_RANGO", "NIENTE_BOOST", "CATALOGHI_MIN_RIPETIZIONI",
    "CATALOGHI_QUANTI", "CATALOGHI_TOP_PER_CATALOGO", "IL_TUO_MONDO_MIN_TITOLI",
    "IL_TUO_MONDO_MASSA_TARGET", "IL_TUO_MONDO_MIN_CANDIDATI", "IL_TUO_MONDO_VICINI_PER_BOLLA",
    "PAVIMENTO_VAVE_MIN", "PAVIMENTO_VOT_MIN", "PAVIMENTO_VOT_FATTORE_CANONE",
    "ULTIME_VISIONI_MIN_SEMI", "ULTIME_VISIONI_BOLLE_MAX", "MICRO_CLUSTER_MAX",
    "MICRO_CLUSTER_MIN_SEMI", "MICRO_CLUSTER_MIN_PESO", "MICRO_CLUSTER_SEMI_PARLANTI",
    "SPECIFICITA", "SPECIFICITA_DEFAULT", "WATERFALL_SOVRAPPOSIZIONE_MICRO",
    "PUNTI_INCONTRO_VAVE_MIN", "MICRO_CLUSTER_BOLLE_MAX", "CANONE_METADATI_VERSIONE",
    "TASSONOMIA_IDF_SEMI_SOLI", "MIN_TITOLI_MONDO", "NICCHIA_POPOLARITA_MAX",
    "NICCHIA_VOTO_MIN", "NICCHIA_FATTORE_V_MONDO", "NICCHIA_TETTO_VOT_MAX",
    "NICCHIA_PAVIMENTO_VOT_MIN", "NICCHIA_DELTA_VAVE_MU", "NICCHIA_VAVE_MIN_FILM",
    "NICCHIA_SERIE_OFFSET_VOTO", "NICCHIA_BONUS_LISTE", "NICCHIA_V_MONDO_FALLBACK",
    "MONDI_DIVERSI_QUANTI", "MONDI_DIVERSI_SOGLIA_FASCIA", "USCITE_NUOVE_DAL",
    "USCITE_COLLOCATE_VOTI_MIN", "USCITE_COLLOCATE_VOTO_MIN", "USCITE_COLLOCATE_SCHEMA",
    "FILTRO_VS_MODULAZIONE", "ASSE_PESO", "DELTA_FASCIA", "SAGHE_ROTTE_SU_SERIE",
    "BANCO_UTENTI", "EQUILIBRIO_UTENTI", "EQUILIBRIO_MIN_TITOLI", "FILM_HEAVY_SOTTO",
    "STORIA_CORTA_SOTTO", "MOD_EMBEDDING", "TRAMA_TOPK", "TRAMA_SOGLIA", "TRAMA_BLOCCO",
    "PARTIZIONE_RES", "PARTIZIONE_PESI", "PARTIZIONE_MIN_SIM_KW", "PARTIZIONE_MIN_SIM_CAST",
    "VOTI_SPREAD_MIN", "VOTI_MIN_MEMBRI", "VOTI_RISOLUZIONI", "CENTROIDI_MIN_MEMBRI",
    "V3_DF_MIN", "V3_TETTO_IDF", "PESI_TOKEN", "COLLOCA_MARGINE", "COLLOCA_FATTORE_VOTI",
    "MAPPA_INTRA", "MAPPA_CROSS", "CLUSTERING_ORFANI_SECONDO_PASSO",
    "CLUSTERING_ORFANI_SECONDO_THETA", "CLUSTERING_ORFANI_SECONDO_GUARDIA",
    "ORDINA_ETA_TAU_GIORNI", "ORDINA_BOOST_RECENZA",
})


def test_ogni_parametro_ha_un_lettore():
    """Nessun parametro APPESO NUOVO: ogni nome della tabella deve comparire in `services/` (12).

    Il ticket 12 elenca cinque `NAMING_KW_*` e vuole che spariscano; il controllo automatico e'
    esteso a tutta la tabella, con la lista dei debiti preesistenti congelata: se un parametro
    nuovo nasce senza lettore, questo test lo vede.
    """
    servizi = RADICE / "services"
    testo = "\n".join(
        p.read_text(encoding="utf-8", errors="ignore")
        for p in servizi.rglob("*.py")
        if "__pycache__" not in p.as_posix() and p.name != "parametri.py"
    )
    orfani = {nome for nome, *_ in P.SCHEDA if not re.search(rf"\b{re.escape(nome)}\b", testo)}
    assert orfani <= ORFANI_NOTI, f"parametri nuovi senza lettore: {sorted(orfani - ORFANI_NOTI)}"
    for morto in ("NAMING_KW_TOP_TITOLI", "NAMING_KW_COPERTURA_MIN", "NAMING_KW_COPERTURA_TITOLI",
                  "NAMING_KW_TITOLI_MIN", "NAMING_KW_SECONDA_RAPPORTO", "CLUSTERING_PROVA_PONTE"):
        assert morto not in {nome for nome, *_ in P.SCHEDA}, morto
