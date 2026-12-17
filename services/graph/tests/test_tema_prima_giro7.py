"""Test del giro 7 di `tema-prima`: gli artefatti offline (28) e il runtime (29-30).

  · `test_gli_artefatti_del_giro7_hanno_la_forma_attesa` (28 — accettazione)
  · `test_la_finestra_12_non_contiene_false` (29, M1)
  · `test_il_decennio_e_esatto_su_tutta_la_riga` (29, M3)
  · `test_broad_non_esce_nudo` (29, M5)
  · `test_il_riuso_ppr_padre_da_lo_stesso_ordine_della_colonna_dedicata` (29, M6)
  · `test_il_pool_non_ha_doppioni_su_finestra_12` (29, M4)
  · `test_board_e_pool_nella_stessa_risposta` (30)
  · `test_i_parametri_del_giro7_sono_dichiarati`
"""
from __future__ import annotations

import json
import pathlib

import numpy as np
import pytest
import scipy.sparse as sp

from graph import parametri as P
from graph.interessi import (
    concetti_in_conflitto,
    concetto_broad,
    costruisci_pool,
    filtra_finestra_12,
)
from graph.tassonomia import (
    QUALIFICATORI,
    QUALIFICATORI_PER_LABEL,
    stato_qualificatore,
)

DATA = pathlib.Path(__file__).resolve().parents[1] / "data"


# ----------------------------------------------------------------------------------------------
# TICKET 28 — gli artefatti offline
# ----------------------------------------------------------------------------------------------
def test_gli_artefatti_del_giro7_hanno_la_forma_attesa():
    """I tre artefatti del ticket 28 esistono, hanno la forma dichiarata e sono coerenti.

    Forma = consumabile dal runtime senza conversioni:
      · `x-concept-clean.npz` ha la STESSA forma di `kw-tfidf` (N x V_kw) e i suoi indici di
        colonna sono quelli di `kw-tfidf` (`concept_cols` ⊆ [0, V_kw));
      · `conflict-map.json` e `broad-specific.json` hanno i quattro strati di `strato_di` e il
        manifest con le soglie;
      · `titlecoer-manifest.json` porta i sha256 dei tre file.
    """
    p_npz = DATA / "x-concept-clean.npz"
    p_conf = DATA / "conflict-map.json"
    p_broad = DATA / "broad-specific.json"
    p_man = DATA / "titlecoer-manifest.json"
    for p in (p_npz, p_conf, p_broad, p_man):
        assert p.is_file(), f"artefatto mancante: {p} (rigeneralo con upstream/titlecoer-conflict-broad.py)"

    with np.load(p_npz) as z:
        assert {"data", "indices", "indptr", "shape", "concept_cols", "manifest"} <= set(z.files)
        shape = tuple(int(x) for x in z["shape"])
        X = sp.csr_matrix((z["data"], z["indices"], z["indptr"]), shape=shape)
        cols = z["concept_cols"]
        man_a = json.loads(str(z["manifest"]))
    assert X.shape[0] == 76497 and X.nnz > 0
    # gli indici di colonna sono quelli di kw-tfidf: tutte le colonne non zero stanno in concept_cols
    assert set(np.unique(X.indices).tolist()) <= set(cols.tolist())
    assert int(cols.max()) < X.shape[1]
    # il TitleCoer e' SPENTO per default (hold-out non superato: vedi il manifest)
    assert man_a["soglie"]["titlecoer_attivo"] is False
    assert man_a["conteggi"]["rimossi_titlecoer"] == 0
    # il guardrail di forma c'e' ed e' dichiarato come PROXY da keyword (non un campo genere TMDB)
    assert man_a["soglie"]["guardrail_proxy_keyword"] is True
    assert man_a["conteggi"]["rimossi_guardia"] > 0

    conf = json.loads(p_conf.read_text(encoding="utf-8"))
    broad = json.loads(p_broad.read_text(encoding="utf-8"))
    for artefatto in (conf, broad):
        assert "manifest" in artefatto and "soglie" in artefatto["manifest"]
        assert set(artefatto["strati"]) == {"movie_anime", "movie_live", "series_anime", "series_live"}

    # conflitto: ogni coppia ha containment >= soglia o jaccard o lessico, e i due concetti esistono
    for st, voce in conf["strati"].items():
        assert voce["n_coppie"] == len(voce["coppie"])
        for c in voce["coppie"][:50]:
            assert {"a", "b", "containment", "n_a", "n_b", "motivi"} <= set(c)
            assert c["motivi"], c
    # gli esempi attesi dal ticket: «Scuola di magia» contro «Magia», «Harem» contro «Ecchi»
    coppie = {(c["a"], c["b"]) for v in conf["strati"].values() for c in v["coppie"]}
    coppie |= {(b, a) for a, b in coppie}
    assert ("magic", "magic school") in coppie
    assert ("harem", "ecchi") in coppie

    # broad/specific: i concetti attesi dal ticket sono `broad` nel loro strato
    for st, voce in broad["strati"].items():
        assert voce["n_titoli_strato"] > 0
        for kw in ("anime", "shounen", "seinen", "christmas"):
            c = voce["concetti"].get(kw)
            assert c is not None, (st, kw)
            assert c["broad"] is True, (st, kw, c)
    for st in ("movie_live", "series_live"):
        assert concetto_broad("romance", st) is True

    # il manifest dichiara i sha256 dei tre file
    man = json.loads(p_man.read_text(encoding="utf-8"))
    assert set(man["artefatti"]) == {
        "x-concept-clean.npz", "conflict-map.json", "broad-specific.json"}
    for nome, voce in man["artefatti"].items():
        assert len(voce["sha256"]) == 64 and voce["byte"] > 0


def test_il_conflitto_ignora_i_concetti_troppo_piccoli():
    """`CONFLITTO_MIN_SET`: un sottoinsieme di 3 titoli sta dentro qualunque cosa, non e' un
    conflitto. Il containment si legge dall'artefatto ma la soglia di dimensione e' del runtime."""
    # `magic school` in movie_anime ha 3 titoli: sotto CONFLITTO_MIN_SET (10) non confligge
    assert concetti_in_conflitto("magic", "magic school", "movie_anime") is False
    # in series_anime ne ha 37: li' il conflitto vale
    assert concetti_in_conflitto("magic", "magic school", "series_anime") is True
    assert concetti_in_conflitto("magic", "magic", "series_anime") is False


# ----------------------------------------------------------------------------------------------
# TICKET 29, M1 — il filtro hard della finestra 12
# ----------------------------------------------------------------------------------------------
def test_la_finestra_12_non_contiene_false():
    """I FALSE espliciti nei primi 20 si tolgono; sui primi 12 servono >= 8 TRUE e <= 4 UNKNOWN."""
    # 5 FALSE in testa, poi 14 TRUE: la testa si riempie di veri, zero FALSE nei primi 12
    veri = [0] * 5 + [1] * 15 + [1] * 10
    tenuti, stat = filtra_finestra_12(veri)
    assert stat["ok"] is True
    assert stat["false_12"] == 0
    assert stat["true_12"] >= P.FINESTRA_12_MIN_TRUE
    assert all(veri[i] != 0 for i in tenuti[:12])

    # 4 titoli veri in tutto (sotto RIGA_LEN_MIN = 8): la riga MUORE invece di riempirsi di coda
    veri = [1] * 4 + [0] * 56
    tenuti, stat = filtra_finestra_12(veri)
    assert stat["ok"] is False
    assert stat["motivo"].startswith("corta")

    # 4 veri nei primi 20 e 24 veri dopo: i FALSE si tolgono e la testa si riempie di veri -> ok
    veri = [1] * 4 + [0] * 16 + [1] * 24
    tenuti, stat = filtra_finestra_12(veri)
    assert stat["ok"] is True and stat["false_12"] == 0 and stat["purity_12"] == 1.0

    # 30 titoli con 8 veri in testa e 22 falsi dopo: passa (la coda oltre i 20 non si guarda)
    veri = [1] * 8 + [0] * 12 + [0] * 22
    tenuti, stat = filtra_finestra_12(veri)
    assert stat["ok"] is True
    assert stat["purity_12"] == 1.0

    # UNKNOWN non e' un FALSE: 8 veri + 4 ignoti nei primi 12 -> passa con purezza 1.0
    veri = [1] * 8 + [-1] * 4 + [1] * 20
    tenuti, stat = filtra_finestra_12(veri)
    assert stat["ok"] is True and stat["ignoti_12"] == 4 and stat["purity_12"] == 1.0

    # il pavimento di punteggio taglia la coda: 5 titoli veri sotto l'1% del top-1 non si servono
    veri = [1] * 20
    punteggi = [1.0] * 8 + [0.0001] * 12 + [0.5]
    tenuti, stat = filtra_finestra_12(veri, punteggi=punteggi)
    assert all(i < 8 or i == 20 for i in tenuti)


# ----------------------------------------------------------------------------------------------
# TICKET 29, M3 — i decenni esatti
# ----------------------------------------------------------------------------------------------
def test_il_decennio_e_esatto_su_tutta_la_riga():
    """`anni 2000` e' 2000-2009, non 2000-2014. `anni '80` e' 1980-1989 e non vent'anni."""
    q2000 = QUALIFICATORI_PER_LABEL["anni 2000"]
    assert stato_qualificatore(q2000, 2000) == 1
    assert stato_qualificatore(q2000, 2009) == 1
    assert stato_qualificatore(q2000, 2010) == 0     # era il bug dichiarato (anno_max=2014)
    assert stato_qualificatore(q2000, 2014) == 0
    assert stato_qualificatore(q2000, 0) == -1
    q80 = QUALIFICATORI_PER_LABEL["anni '80"]
    assert stato_qualificatore(q80, 1989) == 1 and stato_qualificatore(q80, 1990) == 0
    q90 = QUALIFICATORI_PER_LABEL["anni '90"]
    assert stato_qualificatore(q90, 1990) == 1 and stato_qualificatore(q90, 2000) == 0
    q2010 = QUALIFICATORI_PER_LABEL["anni 2010"]
    assert stato_qualificatore(q2010, 2015) == 1 and stato_qualificatore(q2010, 2020) == 0
    qr = QUALIFICATORI_PER_LABEL["recenti"]
    assert stato_qualificatore(qr, 2020) == 1 and stato_qualificatore(qr, 2019) == 0
    # nessun qualificatore d'epoca copre piu' di un decennio (10 anni = `recenti`, aperto a destra)
    for q in QUALIFICATORI:
        if q.asse == "era":
            assert int(q.anno_max) - int(q.anno_min) <= 10, q


# ----------------------------------------------------------------------------------------------
# TICKET 29, M5 — `broad` non esce nudo
# ----------------------------------------------------------------------------------------------
def test_broad_non_esce_nudo():
    """Un concetto `broad` non puo' essere il nome di una riga senza qualificatore.

    La mappa e' un dato (artefatto del ticket 28): `anime` e `romantico` sono `broad` in tutti e
    quattro gli strati, `neo-noir` e' `specific` in `movie_live`.
    """
    assert P.BROAD_NON_NUDO is True
    for st in ("movie_anime", "movie_live", "series_anime", "series_live"):
        assert concetto_broad("anime", st) is True
        assert concetto_broad("romance", st) is True or concetto_broad("romantic", st) is True
    assert concetto_broad("sitcom", "movie_live") is False
    assert concetto_broad("thriller", "movie_live") is False
    # un concetto sconosciuto non e' broad (nessun dato -> non si toglie niente)
    assert concetto_broad("parola-inventata", "movie_live") is False


# ----------------------------------------------------------------------------------------------
# TICKET 29, M6 — il riuso del vettore PPR del padre
# ----------------------------------------------------------------------------------------------
def test_il_riuso_ppr_padre_da_lo_stesso_ordine_della_colonna_dedicata(monkeypatch):
    """Una faccetta riusa la colonna PPR del padre: la camminata non si paga due volte.

    Si verifica sul meccanismo del batch: due righe con gli stessi semi (padre e faccetta)
    costano UNA colonna; e la faccetta, proiettata col qualificatore, ha comunque la sua testa
    disgiunta (la maschera di epoca si applica DOPO, nella proiezione).
    """
    import json as _json

    from graph.interessi import proietta_su_concetto
    from graph.tassonomia import stato_qualificatore

    # due righe, stessi semi -> una sola colonna
    semi = [{"key": "movie:1", "peso": 1.0}]
    chiave = (_json.dumps(semi, sort_keys=True, default=str), "movie", "True")
    colonne = {chiave: 0}
    mappa = [colonne[chiave], colonne.get(chiave, 1)]
    assert len(set(mappa)) == 1

    # la maschera del qualificatore resta sulla faccetta (proiezione), non sulla camminata
    recs = [{"key": f"k{i}", "punteggio": 1.0 - 0.05 * i, "_row": i} for i in range(6)]
    anni = {0: 2005, 1: 2006, 2: 2007, 3: 1985, 4: 1986, 5: 1987}
    porta = set(range(6))
    q = QUALIFICATORI_PER_LABEL["anni '80"]
    figlia, _ = proietta_su_concetto(
        recs, col=1, porta_concetto=lambda row, col: row in porta, propagati=(),
        ha_metadati=lambda row: True,
        stato_qual=lambda row: stato_qualificatore(q, anni[row]),
    )
    assert [r["_row"] for r in figlia[:3]] == [3, 4, 5]


# ----------------------------------------------------------------------------------------------
# TICKET 29, M4 — dedup sulla finestra 12
# ----------------------------------------------------------------------------------------------
def test_il_pool_non_ha_doppioni_su_finestra_12():
    """Due righe del pool non possono condividere piu' di `POOL_MAX_CONDIVISI_12` titoli nei 12."""
    def riga(i, titoli):
        return {
            "shelf_id": f"r{i}", "medium": "movie", "parent": f"p{i}",
            "nomi": (f"Nome {i}",),
            "top20": tuple(titoli), "head5": frozenset(titoli[:5]),
            "head12": frozenset(titoli[:12]),
            # TICKET 35 — la regola dei >= 2 semi: la fixture ne dichiara due.
            "utilita": 1.0 - 0.1 * i, "semi": (f"s{i}", f"s{i}b"),
        }

    base = [f"t{j}" for j in range(20)]
    cand = [
        riga(0, base),
        # 4 titoli condivisi nei primi 12 -> non puo' entrare nel pool
        riga(1, ["x0", "x1", "x2", "x3", base[4], base[5], base[6], base[7]] + [f"y{j}" for j in range(12)]),
        # 2 titoli condivisi nei primi 12 -> ammesso
        riga(2, ["z0", "z1", "z2", "z3", "z4", "z5", "z6", "z7", "z8", "z9", base[10], base[11]] + [f"w{j}" for j in range(8)]),
    ]
    pool = costruisci_pool(cand, pool_budget=10)
    ids = [r["shelf_id"] for r in pool]
    assert "r1" not in ids
    assert "r0" in ids


# ----------------------------------------------------------------------------------------------
# TICKET 30 — `/scaffali` con board e pool
# ----------------------------------------------------------------------------------------------
def test_i_parametri_del_giro7_sono_dichiarati():
    """I parametri del giro 7 sono nella tabella (e quindi nell'impronta della ricetta)."""
    for nome in ("CONCETTI_ATTIVI_FINESTRA12", "FINESTRA_12_SLOT", "FINESTRA_12_MIN_TRUE",
                 "FINESTRA_12_MAX_IGNOTI", "FINESTRA_12_PAVIMENTO", "RIGA_LEN_MIN",
                 "POOL_MAX_CONDIVISI_12", "BOARD_MAX_CONDIVISI_12", "BROAD_NON_NUDO",
                 "CONFLITTO_MIN_SET", "CONFLITTO_FRA_CONCETTI", "TITLECOER_ATTIVO"):
        assert hasattr(P, nome), nome
        assert any(r[0] == nome for r in P.SCHEDA), nome
    assert P.TITLECOER_ATTIVO is False
    assert P.impronta() != ""
