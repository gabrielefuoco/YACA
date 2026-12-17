"""test_tema_prima_giro14.py — i test del ticket 51 (sinonimi delle keyword dal grafo gerarchico).

L'artefatto `services/graph/data/kw-sinonimi.json` (costruito da `upstream/kw-sinonimi.py`) mappa
ogni keyword del NOSTRO vocabolario (`kw-tfidf/vocab.json`, 16.944) ai membri dello stesso
micro-cluster L1 del grafo gerarchico (`src/data/hierarchical_graph.json`), filtrati sul
vocabolario, esclusa la keyword stessa. Il flag `KW_SINONIMI_ATTIVO` (default False) accende
l'espansione (dal giro 15 — ticket 52 — SOLO per i semi orfani; il giro 14 l'aveva data anche
alla generazione (V1) e al gate (V2): entrambe misurate e respinte, codice rimosso).

  · `test_artefatto_sinonimi_coerente_e_riproducibile` — sha256 del manifest, forma, e
    ricalcolo indipendente dalla sorgente = artefatto (deterministico, ordinato).
  · `test_espandi_sinonimi_solo_col_flag_acceso` — flag spento = identita' esatta; flag acceso
    aggiunge i sinonimi (`knight` -> `camelot`, `excalibur`, ...).
  · `test_matrice_espansa_aggiunge_le_colonne_dei_sinonimi` — flag spento = stessa matrice
    (nessuna copia); flag acceso = matrice con i sinonimi (`movie:1495` ha `knight`, non
    `camelot`; espansa ce l'ha).

Il quarto test del giro 14 (`test_v2_gate_accetta_il_sinonimo_solo_col_gate_acceso`) e' stato
tolto col suo uncino: il gate del nome e' esatto e basta (ticket 52 §1, misurato nel giro 14).
"""
from __future__ import annotations

import hashlib
import io
import json
import pathlib

import pytest

from graph import canon as K
from graph import interessi as I
from graph import parametri as P
from graph import tassonomia as T

ROOT = pathlib.Path(__file__).resolve().parents[3]
ART = K.DATA / "kw-sinonimi.json"
MAN = K.DATA / "kw-sinonimi-manifest.json"
GRAFO = ROOT / "src" / "data" / "hierarchical_graph.json"
VOCAB = K.DATA / "kw-tfidf" / "vocab.json"


@pytest.fixture()
def _flag():
    """Ripristina il flag e svuota le cache di espansione (nessuna fuga fra i test)."""
    prima = bool(getattr(P, "KW_SINONIMI_ATTIVO", False))
    P.KW_SINONIMI_ATTIVO = False
    I.reset_cache_sinonimi()
    yield
    P.KW_SINONIMI_ATTIVO = prima
    I.reset_cache_sinonimi()


def test_artefatto_sinonimi_coerente_e_riproducibile(_flag):
    art = json.loads(ART.read_text(encoding="utf-8"))
    man = json.loads(MAN.read_text(encoding="utf-8"))
    assert man["sha256"] == hashlib.sha256(ART.read_bytes()).hexdigest()
    assert man["file"] == "kw-sinonimi.json"
    assert man["versione"] == art["versione"] == 1
    assert art["n_vocabolario"] == 16944
    assert art["n_con_sinonimi"] == man["n_con_sinonimi"] == len(art["sinonimi"]) == 6104

    with io.open(VOCAB, encoding="utf-8") as f:
        vocab = {t.split(":", 1)[1] for t in json.load(f) if t.startswith("kw:")}
    with io.open(GRAFO, encoding="utf-8") as f:
        g = json.load(f)
    k2l, L1 = g["kw_to_L1"], g["L1"]
    for kw, syn in art["sinonimi"].items():
        assert kw in vocab
        assert syn == sorted(set(syn)), kw
        assert kw not in syn, kw
        assert set(syn) <= vocab, kw
    # le due keyword del test e il loro cluster reale
    assert "camelot" in art["sinonimi"]["knight"]
    assert "black and white" in art["sinonimi"]["neo-noir"]
    # la keyword che il ticket cita come ASSENTE dal grafo (Figli dell'IA)
    assert "synthetic human" in vocab and "synthetic human" not in art["sinonimi"]

    # ricalcolo indipendente dalla sorgente: stesso dizionario, quindi artefatto riproducibile
    ricalcolato = {}
    for kw in sorted(vocab):
        cid = k2l.get(kw)
        if cid is None:
            continue
        membri = (L1.get(cid) or {}).get("keywords") or []
        ricalcolato[kw] = sorted({str(m) for m in membri if str(m) in vocab and str(m) != kw})
    assert ricalcolato == art["sinonimi"]


def test_espandi_sinonimi_solo_col_flag_acceso(_flag):
    base = {"knight", "steampunk"}
    assert T.sinonimi_attivi() is False
    assert T.espandi_sinonimi(base) == frozenset(base)
    P.KW_SINONIMI_ATTIVO = True
    assert T.sinonimi_attivi() is True
    out = T.espandi_sinonimi(base)
    assert base <= out
    assert {"camelot", "excalibur", "jousting"} <= out
    # una keyword fuori vocabolario non porta sinonimi inventati
    assert T.espandi_sinonimi({"parola-che-non-esiste"}) == frozenset({"parola-che-non-esiste"})
    # l'ordine dell'ingresso non cambia il risultato
    assert T.espandi_sinonimi({"a", "knight"}) == T.espandi_sinonimi({"knight", "a"})


def test_matrice_espansa_aggiunge_le_colonne_dei_sinonimi(_flag):
    car = I._carica_tfidf_keywords()
    assert car is not None
    names, X = car
    keys, row_of, _n, _is_tv = K.titoli()
    r = row_of["movie:1495"]                      # un titolo con `knight` e senza `camelot`
    i_k, i_c = names.index("knight"), names.index("camelot")
    assert X[r, i_k] > 0 and X[r, i_c] == 0

    assert I._carica_tfidf_keywords_gen()[1] is X      # flag spento: nessuna copia
    P.KW_SINONIMI_ATTIVO = True
    I.reset_cache_sinonimi()
    names2, Xg = I._carica_tfidf_keywords_gen()
    assert names2 == names
    assert Xg.shape == X.shape and Xg is not X
    assert Xg[r, i_c] > 0                              # il sinonimo `camelot` e' arrivato
    assert Xg[r, i_k] > 0
    assert I._carica_tfidf_keywords_gen()[1] is Xg     # cache di processo
    P.KW_SINONIMI_ATTIVO = False
    assert I._carica_tfidf_keywords_gen()[1] is X      # rollback vero
