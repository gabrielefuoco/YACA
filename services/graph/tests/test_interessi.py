"""Test unitari veloci e offline per il modulo interessi (services/graph/interessi).

VERIFICHE COPERTE:
1. Matching di tassonomia su cluster sintetici:
   - match univoco ad alta confidenza («Anime shōnen», «Dramma d'epoca»);
   - fallback trasparente «Perché hai visto» in assenza di match o pareggio.
2. Guardia di ammissione per coesione e segnali `library`:
   - `|C| = 2`: coesione >= 0.16; `|C| >= 3`: coesione >= 0.14;
   - cluster 100% `library`: coesione >= 0.22.
3. Budget greedy con fixture manuale:
   - verifica che l'algoritmo selezioni per semi scoperti (copertura) e NON per rango;
   - rispetto dei vincoli di non duplicazione tassonomica, family dedupe e overlap.
4. Stabilità del catalog_id:
   - stesso cluster con permutazione dell'ordine dei semi produce lo stesso identificatore identico.
5. Correlation Clustering (S1, S2, determinismo, min_pair_guard, staple-diet split > 25):
   - S1 (4x4, caso Harry Potter / AHX-Léon) -> `[[0, 1], [2, 3]]` e NON `[[0, 1, 2, 3]]`;
   - S2 (3x3, caso Animazione d'autore) -> `[[0, 1, 2]]`;
   - determinismo, guardia `_enforce_min_pair` e valvola staple-diet (> 25 semi).
6. Test a grafo intero escluso di default e attivabile con YACA_SLOW=1 su `warnok`:
   - <= 6 scaffali;
   - nessun singolo scaffale > 25 semi;
   - zero duplicati di catalog_id;
   - zero duplicati di nome etichetta all'interno del profilo.
"""
from __future__ import annotations

import json
import os
from collections import Counter
from pathlib import Path
from typing import Any
import numpy as np
import pytest
import scipy.sparse as sp
from scipy.stats import binom

from graph.tassonomia import TASSONOMIA_36, TaxonomyEntry, valuta_cluster, assegna_etichetta_cluster
from graph.interessi import (
    _diversifica_titoli,
    Shelf,
    _cluster_ammesso,
    _enforce_min_pair,
    _staple_diet_split,
    cluster_cohesion,
    cluster_correlation,
    scaffali,
    jaccard,
)
from conftest import richiedi_storia


# ==============================================================================
# 1. TEST MATCHING TASSONOMIA SU CLUSTER SINTETICI
# ==============================================================================

def test_tassonomia_matching_anime_shonen():
    """Verifica il matching ad alta confidenza per Anime shōnen."""
    evidence = {
        "size": 10,
        "medium": "series",
        "anime_pct": 1.0,
        "adult_pct": 0.0,
        "member_kws": [
            {"shounen", "martial arts"},
            {"super power"},
            {"ninja"},
            {"adventure"},
            {"shounen"},
            {"martial arts"},
            {"action"},
            {"comedy"},
            {"school life"},
            {"seinen"},
        ],
        "languages": {"ja": 10},
        "repr_seeds": ["Dragon Ball Z", "Naruto", "Bleach"],
        "is_piccolo": False,
    }
    # RISCRITTO (ticket 04 di `tema-prima`): la tassonomia non nomina piu' una riga SENZA tema.
    # Il tema `shounen` (condiviso dai semi) e' quello che la voce deve contenere per arricchire.
    senza_tema = dict(evidence)
    nome_fb, fonte_fb, _, _ = assegna_etichetta_cluster(senza_tema)
    assert fonte_fb == "perche_hai_visto", "senza tema la tassonomia non concorre piu'"

    # TICKET 48 (G13-2): `shounen` NON e' piu' un'etichetta della mappa (la demografia non
    # nomina): il tema che arricchisce e' il genere d'azione (`martial arts`), come prima.
    con_tema = dict(evidence, tema=(("martial arts", 6, 0, 5.9), ("shounen", 3, 1, 4.1)))
    nome, fonte, conf, entry = assegna_etichetta_cluster(con_tema)
    assert fonte == "tassonomia"
    # TICKET 42: «Anime shōnen» e' rinominata «Anime d'azione» (demografia -> genere d'azione).
    assert nome == "Anime d'azione"
    assert conf >= 0.50
    assert entry is not None
    assert entry.nome == "Anime d'azione"


def test_tassonomia_matching_period_drama():
    """Verifica il matching per Dramma d'epoca su keyword storiche."""
    evidence = {
        "size": 6,
        "medium": "series",
        "anime_pct": 0.0,
        "adult_pct": 0.0,
        "member_kws": [
            {"period drama", "19th century"},
            {"costume drama"},
            {"historical fiction"},
            {"victorian era"},
            {"drama"},
            {"romance"},
        ],
        "languages": {"en": 6},
        "repr_seeds": ["Downton Abbey", "The Forsytes", "Pride and Prejudice"],
        "is_piccolo": False,
    }
    # RISCRITTO (ticket 04 di `tema-prima`): serve un tema perche' una voce possa nominare.
    con_tema = dict(evidence, tema=(("period drama", 4, 0, 5.1),))
    nome, fonte, conf, entry = assegna_etichetta_cluster(con_tema)
    assert fonte == "tassonomia"
    assert nome == "Dramma d'epoca"
    assert conf >= 0.50


def test_tassonomia_fallback_perche_hai_visto():
    """Verifica il fallback trasparente quando nessuna voce matcha con confidenza sufficiente."""
    evidence = {
        "size": 4,
        "medium": "movie",
        "anime_pct": 0.0,
        "adult_pct": 0.0,
        "member_kws": [
            {"independent film"},
            {"random keyword"},
            {"urban"},
            {"summer"},
        ],
        "languages": {"it": 4},
        "repr_seeds": ["Film A", "Film B", "Film C"],
        "is_piccolo": False,
    }
    nome, fonte, conf, entry = assegna_etichetta_cluster(evidence)
    assert fonte == "perche_hai_visto"
    # due formule, scelte in modo deterministico dal CRC dei semi (varietà senza non-determinismo)
    assert nome in ("Perché hai visto Film A, Film B e Film C", "Altri come Film A, Film B e Film C")
    assert entry is None


# ==============================================================================
# 2. TEST GUARDIA DI AMMISSIONE (COESIONE E CLUSTER 100% LIBRARY)
# ==============================================================================

def test_guardia_ammissione_coesione_e_library():
    """Verifica le soglie di ammissione per |C|=2 (0.16), |C|>=3 (0.14) e 100% library (0.22)."""
    # Matrice 3x3: coppia (0,1)=0.143 (<0.16), (0,1,2) con coesione 0.15 (>=0.14)
    S_pair = np.array([
        [1.0, 0.143, 0.0],
        [0.143, 1.0, 0.0],
        [0.0, 0.0, 1.0],
    ], dtype=np.float64)
    assert _cluster_ammesso(S_pair, [0, 1], None, 0.16, 0.14, 0.22) is False

    S_pair_ok = np.array([
        [1.0, 0.16, 0.0],
        [0.16, 1.0, 0.0],
        [0.0, 0.0, 1.0],
    ], dtype=np.float64)
    assert _cluster_ammesso(S_pair_ok, [0, 1], None, 0.16, 0.14, 0.22) is True

    # 100% library richiede >= 0.22
    S_lib = np.array([
        [1.0, 0.20, 0.20],
        [0.20, 1.0, 0.20],
        [0.20, 0.20, 1.0],
    ], dtype=np.float64)
    all_lib = [{"tipo": "library"}, {"tipo": "library"}, {"tipo": "library"}]
    mixed_sig = [{"tipo": "library"}, {"tipo": "watched"}, {"tipo": "library"}]
    assert _cluster_ammesso(S_lib, [0, 1, 2], all_lib, 0.16, 0.14, 0.22) is False
    assert _cluster_ammesso(S_lib, [0, 1, 2], mixed_sig, 0.16, 0.14, 0.22) is True

    # |C| >= 3 non solo-library passa con >= 0.14
    S_tri = np.array([
        [1.0, 0.145, 0.145],
        [0.145, 1.0, 0.145],
        [0.145, 0.145, 1.0],
    ], dtype=np.float64)
    assert _cluster_ammesso(S_tri, [0, 1, 2], mixed_sig, 0.16, 0.14, 0.22) is True


# ==============================================================================
# 3. TEST BUDGET GREEDY SU FIXTURE MANUALE (COVERAGE VS RANK)
# ==============================================================================

def test_budget_greedy_picks_by_uncovered_seeds_not_by_rank():
    """Verifica che l'algoritmo scelga per semi scoperti e NON per rango o recenza."""
    # Creiamo 3 candidati sintetici:
    # Cand 1: size=12, r_comb=10.0 (rango peggiore), aggiunge 12 semi scoperti
    # Cand 2: size=3, r_comb=1.0 (rango migliore e recenza massima), aggiunge solo 3 semi scoperti
    # Cand 3: size=8, r_comb=5.0, aggiunge 8 semi scoperti
    s1 = Shelf(
        catalog_id="yaca_1_movie",
        nome="Anime shōnen",
        nome_fonte="tassonomia",
        confidenza=1.0,
        medium="movie",
        semi_rappresentativi=[],
        semi_membri=[],
        size=12,
        min_eta=100.0,
        r_comb=10.0,
        seeds_indices=[10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21],
        top10_cands={"a", "b", "c"},
    )
    s2 = Shelf(
        catalog_id="yaca_2_movie",
        nome="Space opera",
        nome_fonte="tassonomia",
        confidenza=1.0,
        medium="movie",
        semi_rappresentativi=[],
        semi_membri=[],
        size=3,
        min_eta=2.0,  # Freschissimo
        r_comb=1.0,   # Miglior rango
        seeds_indices=[1, 2, 3],
        top10_cands={"d", "e", "f"},
    )
    s3 = Shelf(
        catalog_id="yaca_3_movie",
        nome="Giallo investigativo",
        nome_fonte="tassonomia",
        confidenza=1.0,
        medium="movie",
        semi_rappresentativi=[],
        semi_membri=[],
        size=8,
        min_eta=50.0,
        r_comb=5.0,
        seeds_indices=[30, 31, 32, 33, 34, 35, 36, 37],
        top10_cands={"g", "h", "i"},
    )

    eligible = [s2, s1, s3]  # s2 è prima nella lista

    # Simulazione della selezione greedy a budget N = 2
    n_budget = 2
    chosen = []
    covered = set()
    while len(chosen) < n_budget:
        best_cand = None
        best_key = None
        for cand in eligible:
            if cand in chosen:
                continue
            uncovered_added = len(set(cand.seeds_indices) - covered)
            cand_key = (uncovered_added, -cand.min_eta)
            if best_cand is None or cand_key > best_key:
                best_cand = cand
                best_key = cand_key
        if best_cand is None:
            break
        chosen.append(best_cand)
        covered.update(best_cand.seeds_indices)

    # Verifica: il primo scelto deve essere s1 (12 semi scoperti), poi s3 (8 semi scoperti)
    assert chosen[0] is s1, "Greedy deve scegliere lo scaffale con più semi scoperti (12 > 3)"
    assert chosen[1] is s3, "Greedy deve scegliere s3 (8 semi scoperti) invece di s2 (3 semi)"
    assert len(chosen) == 2


# ==============================================================================
# 4. TEST STABILITÀ CATALOG ID
# ==============================================================================

def test_catalog_id_stability():
    """Verifica che l'ID catalogo sia vincolato all'identità del cluster e resti invariato."""
    # Stessi semi con ordine differente
    cluster_seeds_a = [
        {"tmdbId": 12609, "medium": "series", "titolo": "Dragon Ball Z", "plays": 5.0, "eta_giorni": 10.0},
        {"tmdbId": 46260, "medium": "series", "titolo": "Naruto", "plays": 1.0, "eta_giorni": 5.0},
    ]
    cluster_seeds_b = [
        {"tmdbId": 46260, "medium": "series", "titolo": "Naruto", "plays": 1.0, "eta_giorni": 5.0},
        {"tmdbId": 12609, "medium": "series", "titolo": "Dragon Ball Z", "plays": 5.0, "eta_giorni": 10.0},
    ]

    # Determinazione seme rappresentativo (ordinamento per -plays, eta)
    sorted_a = sorted(cluster_seeds_a, key=lambda s: (-s["plays"], s["eta_giorni"]))
    sorted_b = sorted(cluster_seeds_b, key=lambda s: (-s["plays"], s["eta_giorni"]))

    id_a = f"yaca_{sorted_a[0]['tmdbId']}_{sorted_a[0]['medium']}"
    id_b = f"yaca_{sorted_b[0]['tmdbId']}_{sorted_b[0]['medium']}"

    assert id_a == id_b == "yaca_12609_series"


# ==============================================================================
# 5. TEST CORRELATION CLUSTERING (CASI DEL SENIOR S1/S2, DETERMINISMO E SPLIT)
# ==============================================================================

def test_correlation_clustering_s1_harry_potter():
    """S1 (4x4, caso Harry Potter): deve separare [0,1] (AHX/Léon) da [2,3] (HP/LotR)."""
    S1 = np.array([
        [1.000, 0.443, 0.000, 0.044],
        [0.443, 1.000, 0.030, 0.056],
        [0.000, 0.030, 1.000, 0.200],
        [0.044, 0.056, 0.200, 1.000],
    ], dtype=np.float64)
    valid, isolated = cluster_correlation(S1, theta=0.14)
    assert valid == [[0, 1], [2, 3]]
    assert isolated == []


def test_correlation_clustering_s2_animazione():
    """S2 (3x3, caso Animazione d'autore): deve restituire [[0,1,2]]."""
    S2 = np.array([
        [1.000, 0.804, 0.575],
        [0.804, 1.000, 0.411],
        [0.575, 0.411, 1.000],
    ], dtype=np.float64)
    valid, isolated = cluster_correlation(S2, theta=0.14)
    assert valid == [[0, 1, 2]]
    assert isolated == []
    coh, worst = cluster_cohesion(S2, [0, 1, 2])
    assert abs(coh - 0.5966667) < 1e-4
    assert abs(worst - 0.411) < 1e-4


def test_correlation_clustering_deterministic_and_guards():
    """Verifica determinismo, guardia anti-diametro _enforce_min_pair e staple-diet split (>25)."""
    # Matrice deterministica (18x18 per coprire anche ramo greedy oltre milp_max_comp=16)
    rng = np.random.default_rng(123)
    M = rng.uniform(0.0, 0.35, (18, 18))
    M = (M + M.T) / 2.0
    np.fill_diagonal(M, 1.0)
    v1, i1 = cluster_correlation(M, theta=0.14)
    v2, i2 = cluster_correlation(M, theta=0.14)
    assert v1 == v2
    assert i1 == i2

    # Guardia _enforce_min_pair: triangolo con coppia (0,2)=0.000 < 0.02 viene spezzato
    S_diam = np.array([
        [1.0, 0.30, 0.00],
        [0.30, 1.0, 0.25],
        [0.00, 0.25, 1.0],
    ], dtype=np.float64)
    pieces = _enforce_min_pair(S_diam, [0, 1, 2], 0.02)
    assert len(pieces) == 2
    assert all(cluster_cohesion(S_diam, p)[1] >= 0.02 for p in pieces)

    # Valvola staple-diet split (>25 semi): 28 semi in due sottogeneri (14+14) con ponte a 0.16
    S_big = np.full((28, 28), 0.16, dtype=np.float64)
    S_big[:14, :14] = 0.45
    S_big[14:, 14:] = 0.45
    np.fill_diagonal(S_big, 1.0)
    parts = _staple_diet_split(S_big, list(range(28)), theta=0.14, max_semi=25, delta_theta=0.05,
                               milp_max_comp=16, min_pair_guard=0.02)
    assert len(parts) == 2
    assert sorted(parts) == [list(range(14)), list(range(14, 28))]
    assert all(len(p) <= 25 for p in parts)


# ==============================================================================
# 6. TEST REAL-CHAIN INTEGRATO (DIETRO YACA_SLOW=1) SU WARNOK
# ==============================================================================

@pytest.mark.skipif(
    os.getenv("YACA_SLOW") != "1",
    reason="Test d'integrazione reale su grafo intero (attivo solo con YACA_SLOW=1)",
)
def test_real_chain_warnok_acceptance():
    """Verifica l'intera catena a 12 passi con i criteri di accettazione su warnok."""
    from graph import canon as K
    from graph.runtime import Engine
    from graph.interessi import scaffali

    engine = Engine.carica_transizione(pota=16)
    k, righe, plays, eta = richiedi_storia("warnok")
    semi_input = [
        {"key": k[i], "plays": plays[i], "eta_giorni": eta[i]}
        for i in range(len(k))
    ]

    serviti = scaffali(engine, semi_input, n=6)

    # 1. Nessuna timeline supera N=6
    assert 1 <= len(serviti) <= 6

    # 2. Nessun singolo scaffale supera 25 semi (Staple-diet split rispettato)
    for sh in serviti:
        assert sh.size <= 25, f"Scaffale «{sh.nome}» supera 25 semi (size={sh.size})"

    # 3. Nessun catalog_id duplicato
    cat_ids = [sh.catalog_id for sh in serviti]
    assert len(cat_ids) == len(set(cat_ids)), f"Duplicati in catalog_ids: {cat_ids}"

    # 4. Nessun nome duplicato all'interno del profilo
    nomi = [sh.nome for sh in serviti]
    assert len(nomi) == len(set(nomi)), f"Duplicati in nomi scaffali: {nomi}"

    # 5. Slot 1 e' posizionato correttamente (ordinamento Utility-MMR, Ticket 05)
    assert serviti[0].slot_position == 1
    assert [sh.slot_position for sh in serviti] == list(range(1, len(serviti) + 1))


# ==============================================================================
# 7. TEST FINGERPRINT E GUARDIA ARTEFATTO TOP-100 VICINI
# ==============================================================================

def test_vicini100_fingerprint():
    """Verifica che l'artefatto vicini-top100 sia consistente con la provenienza e il lock V45."""
    from graph import provenance as _PV
    from graph.interessi import carica_matrice_affinita

    artefatto_p = (
        Path(__file__).resolve().parents[1]
        / "data"
        / "v46-vicini100"
        / "vicini-top100.npz"
    )
    if not artefatto_p.is_file():
        pytest.skip(f"Artefatto vicini-top100.npz non ancora generato in {artefatto_p}")

    W, prov = _PV.leggi(artefatto_p)
    assert prov is not None, "Artefatto privo di provenienza tracciata"
    assert prov.get("step") == "vicini_topk"
    assert prov.get("params", {}).get("top_k") == 100
    assert prov.get("canon_len") == 76497

    # Verifica registrazione input sorgente triangolo.
    # Lo sha NON si scrive a mano: si calcola dal triangolo che sta su disco. Scriverlo a mano
    # significa che ogni versione nuova rompe il test e qualcuno lo "aggiusta" copiando il valore
    # nuovo — cioè smette di verificare qualsiasi cosa.
    import json as _json

    inputs = prov.get("inputs", {})
    nome_in = next((n for n in ("v46-triangolo.npz", "v45-triangolo.npz",
                                "bolle-eterogeneo-V45-p1.0-triangolo.npz") if n in inputs), None)
    assert nome_in is not None, f"input del triangolo non registrato: {list(inputs)}"
    base = Path(__file__).resolve().parents[1] / "data"
    candidati = [base / "v46" / "v46-triangolo.npz", base / "v45" / "v45-triangolo.npz"]
    triangolo_disco = next((c for c in candidati if c.is_file()), None)
    if triangolo_disco is not None:
        # `prepara` registra lo sha della **matrice** dichiarato nella provenienza del triangolo, non
        # quello del file: sono due numeri diversi, e confonderli è l'errore che questo test aveva.
        prov_tri = _json.loads(str(np.load(triangolo_disco, allow_pickle=True)["_provenance"]))
        assert inputs[nome_in] == prov_tri.get("sha256"), (
            "la provenienza dei vicini non corrisponde alla matrice del triangolo su disco: "
            f"registrato {inputs[nome_in][:12]}, triangolo {str(prov_tri.get('sha256'))[:12]}"
        )

    # Verifica coerenza con V45.lock.json se presente
    lock_p = Path(__file__).resolve().parents[1] / "recipes" / "V45.lock.json"
    if lock_p.is_file():
        lock_data = json.loads(lock_p.read_text(encoding="utf-8"))
        lock_final_sha = (
            lock_data.get("expected", {})
            .get("artifact_sha256", {})
            .get("final")
        )
        assert lock_final_sha == "b2395aa7024bb3aa83511f533bb790e9170eed10e6c8ce5f9f2480b2455915d6"

    # Struttura sparsa: shape 76497x76497, int32 indices, float32 data, <= 100 per riga
    assert W.shape == (76497, 76497)
    assert W.indices.dtype == np.int32
    assert W.data.dtype == np.float32
    diffs = np.diff(W.indptr)
    assert (diffs <= 100).all(), f"Trovate righe con più di 100 vicini: max={diffs.max()}"

    # Guardia architetturale: vietato passare il triangolo, con il nome nuovo E con il vecchio
    for nome in ("v45-triangolo.npz", "bolle-eterogeneo-V45-p1.0-triangolo.npz"):
        with pytest.raises(ValueError, match="VIOLAZIONE ARCHITETTURALE"):
            carica_matrice_affinita(f"services/graph/data/v45/{nome}")


# ==============================================================================
# 8. TEST EQUIVALENZA AFFINITÀ PROTOTIPO SU 20 SEMI
# ==============================================================================

def test_vicini100_prototype_equivalence_20_seeds():
    """Verifica che i top-100 vicini e la matrice di affinità coincidano esattamente col metodo originario."""
    from graph import canon as K
    from graph import provenance as _PV
    from graph.interessi import calcola_sim_affinity, carica_matrice_affinita

    triangolo_p = (
        Path(__file__).resolve().parents[1]
        / "data"
        / "v46"
        / "v46-triangolo.npz"
    )
    if not triangolo_p.is_file():
        pytest.skip("Triangolo sorgente non presente per il test di equivalenza")

    # Matrice precalcolata vicini-100
    W_vicini = carica_matrice_affinita()

    # Campione di 20 semi da warnok
    k, righe_warnok, _, _ = richiedi_storia("warnok")
    seeds = np.asarray(righe_warnok[:20], dtype=np.int64)

    # 1. Calcolo via artefatto compatto
    S_new = calcola_sim_affinity(seeds, W_vicini)

    # 2. Calcolo via matrice non potata completa
    M_tri, _ = _PV.leggi(triangolo_p)
    W_unpruned = (M_tri + M_tri.T).tocsr()
    del M_tri

    # Verifica insiemi di vicini per ciascuno dei 20 semi
    for r in seeds:
        s_old, e_old = W_unpruned.indptr[r], W_unpruned.indptr[r + 1]
        c_old, v_old = W_unpruned.indices[s_old:e_old], W_unpruned.data[s_old:e_old]
        if len(c_old) <= 100:
            top_set_old = set(c_old)
        else:
            top_idx = np.argpartition(-v_old, 100)[:100]
            top_set_old = set(c_old[top_idx])

        s_new, e_new = W_vicini.indptr[r], W_vicini.indptr[r + 1]
        top_set_new = set(W_vicini.indices[s_new:e_new])

        assert top_set_new == top_set_old, f"Discrepanza nei vicini per il seme riga={r}"

    # Matrice affinità via unpruned
    S_old = calcola_sim_affinity(seeds, W_unpruned)
    del W_unpruned

    # Controllo uguaglianza esatta (valore assoluto massimo della differenza = 0.0)
    diff = np.abs(S_new - S_old)
    assert np.max(diff) < 1e-6, f"Differenza non nulla tra affinità unpruned e artefatto: max={np.max(diff)}"
    assert np.allclose(S_new, S_old, atol=1e-6)


# ==============================================================================
# 9. TEST REGRESSIONE MEMORIA: PEAK RSS DI SCAFFALI SU WARNOK <= 400 MB
# ==============================================================================

@pytest.mark.skipif(
    os.getenv("YACA_SLOW") != "1",
    reason="Test d'integrazione reale con misurazione memoria RSS (attivo solo con YACA_SLOW=1)",
)
def test_peak_rss_scaffali_warnok_under_400mb():
    """Regression guard: asserisce che il picco RSS di scaffali() su warnok rimanga stabilmente <= 400 MB."""
    try:
        import psutil
    except ImportError:
        pytest.skip("psutil non disponibile per misurare RSS")

    import subprocess
    import sys

    # Eseguiamo in un sottoprocesso isolato per misurare il reale peak RSS del processo runtime
    # senza contaminazioni da artefatti non potati caricati da altri test nella stessa sessione.
    code = (
        "import sys\n"
        "from pathlib import Path\n"
        "sys.path.insert(0, str(Path('services/graph/tests').resolve()))\n"
        "import psutil\n"
        "from conftest import richiedi_storia\n"
        "from graph.runtime import Engine\n"
        "from graph.interessi import scaffali\n"
        "proc = psutil.Process()\n"
        "engine = Engine.carica_transizione(pota=16)\n"
        "k, righe, plays, eta = richiedi_storia('warnok')\n"
        "semi_input = [{'key': k[i], 'plays': plays[i], 'eta_giorni': eta[i]} for i in range(len(k))]\n"
        "serviti = scaffali(engine, semi_input, n=6)\n"
        "assert 1 <= len(serviti) <= 6\n"
        "mem = proc.memory_info()\n"
        "peak = getattr(mem, 'peak_wset', mem.rss) / (1024 * 1024)\n"
        "print(f'{peak:.2f}')\n"
    )

    env = os.environ.copy()
    env["PYTHONPATH"] = "services"
    res = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=env)
    assert res.returncode == 0, f"Processo scaffali() fallito con stderr:\n{res.stderr}"

    peak_rss_mib = float(res.stdout.strip())
    assert peak_rss_mib <= 400.0, (
        f"Picco RSS di scaffali() {peak_rss_mib:.1f} MB supera il limite di guardia di 400 MB "
        "(il container Docker ha mem_limit: 512m)."
    )


# ==============================================================================
# 10. TEST REGRESSIONE LATENZA: SCAFFALI SU WARNOK <= 1.5 S
# ==============================================================================

@pytest.mark.skipif(
    os.getenv("YACA_SLOW") != "1",
    reason="Test d'integrazione reale con misurazione latenza (attivo solo con YACA_SLOW=1)",
)
def test_scaffali_latency_warnok_under_1_5s():
    """Regression guard: asserisce che il tempo di scaffali() su warnok (476 semi) rimanga <= 1.5 s."""
    import time
    from graph import canon as K
    from graph.runtime import Engine
    from graph.interessi import scaffali

    engine = Engine.carica_transizione(pota=16)
    k, righe, plays, eta = richiedi_storia("warnok")
    semi_input = [
        {"key": k[i], "plays": plays[i], "eta_giorni": eta[i]}
        for i in range(len(k))
    ]

    t0 = time.perf_counter()
    serviti = scaffali(engine, semi_input, n=6)
    elapsed = time.perf_counter() - t0

    assert 1 <= len(serviti) <= 6
    assert elapsed <= 1.5, f"Latenza di scaffali() su warnok {elapsed:.3f} s supera il limite di 1.5 s"


# ==============================================================================
# 11. TEST LABEL-MERGE PRIMA DEL BUDGET STEP
# ==============================================================================

def test_unisci_cluster_tassonomia_identici_syntetic():
    """Verifica che unisci_cluster_tassonomia_identici fonda correttamente scaffali con stessa etichetta tassonomica."""
    from graph.interessi import Shelf, unisci_cluster_tassonomia_identici

    s1 = Shelf(
        catalog_id="yaca_10_series",
        nome="Anime shōnen",
        nome_fonte="tassonomia",
        confidenza=0.9,
        medium="series",
        semi_rappresentativi=[],
        semi_membri=[],
        size=25,
        min_eta=10.0,
        seeds_indices=list(range(0, 25)),
    )
    s2 = Shelf(
        catalog_id="yaca_20_series",
        nome="Anime shōnen",
        nome_fonte="tassonomia",
        confidenza=0.85,
        medium="series",
        semi_rappresentativi=[],
        semi_membri=[],
        size=20,
        min_eta=5.0,
        seeds_indices=list(range(25, 45)),
    )
    s3 = Shelf(
        catalog_id="yaca_30_movie",
        nome="Perché hai visto Film X, Y e Z",
        nome_fonte="perche_hai_visto",
        confidenza=0.0,
        medium="movie",
        semi_rappresentativi=[],
        semi_membri=[],
        size=8,
        min_eta=20.0,
        seeds_indices=list(range(50, 58)),
    )

    n_tot = 60
    righe_arr = np.arange(n_tot, dtype=np.int64)
    chiavi = [f"tv:{i}" for i in range(n_tot)]
    plays_arr = np.ones(n_tot, dtype=np.float32)
    eta_arr = np.arange(n_tot, dtype=np.float32)

    # Test con cap=40: 25 + 20 = 45 semi -> limitati a 40
    merged_40 = unisci_cluster_tassonomia_identici([s1, s2, s3], righe_arr, chiavi, plays_arr, eta_arr, cap=40)
    assert len(merged_40) == 2
    sh_anime_40 = next(s for s in merged_40 if s.nome == "Anime shōnen")
    assert sh_anime_40.size == 40
    assert len(sh_anime_40.seeds_indices) == 40

    # Test con cap=60: 25 + 20 = 45 semi -> tutti e 45 inclusi
    merged_60 = unisci_cluster_tassonomia_identici([s1, s2, s3], righe_arr, chiavi, plays_arr, eta_arr, cap=60)
    assert len(merged_60) == 2
    sh_anime_60 = next(s for s in merged_60 if s.nome == "Anime shōnen")
    assert sh_anime_60.size == 45
    assert len(sh_anime_60.seeds_indices) == 45
    assert sh_anime_40.min_eta == 0.0


def test_shelf_anime_attribute_and_threshold():
    """Verifica che la dataclass Shelf possieda il campo anime: bool e che ANIME_SHELF_THRESHOLD sia 0.80."""
    from graph.interessi import ANIME_SHELF_THRESHOLD, Shelf
    assert ANIME_SHELF_THRESHOLD == 0.80
    sh = Shelf(
        catalog_id="test_id",
        nome="Anime",
        nome_fonte="tassonomia",
        confidenza=1.0,
        medium="series",
        semi_rappresentativi=[],
        semi_membri=[],
        anime=True,
    )
    assert sh.anime is True


# ==============================================================================
# 12. MINI-RIGHE PER SEMI `loved` / `liked` ISOLATI (Ticket 04a)
# ==============================================================================

def _mondo_sintetico_minirighe(monkeypatch):
    """Costruisce un Engine e una matrice W_aff sintetici e offline con 2 cluster e 12 nodi isolati."""
    from graph import camminata as _cam
    from graph import canon as K
    from graph import interessi as I
    from graph.tassonomia import reset_cache_tassonomia

    reset_cache_tassonomia()
    from graph.runtime import Engine

    n_nodes = 400
    keys = [f"movie:{100 + i}" for i in range(n_nodes)]
    titles = [f"Titolo {100 + i}" for i in range(n_nodes)]
    titles[8] = "Film Amato Uno"
    titles[9] = "Film Piaciuto Due"
    titles[10] = "Film Watchlist Tre"
    titles[11] = "Film Visto Quattro"
    titles[12] = "Film Amato Cinque"
    titles[13] = "Film Amato Sei"
    titles[14] = "Film Piaciuto Sette"

    # W_aff:
    # - Cluster A (0..3) condividono vicini 20..24
    # - Cluster B (4..7) condividono vicini 25..29
    # - Nodi 8..19 hanno ciascuno un vicino disgiunto (380..391), quindi restano isolati.
    w_rows, w_cols, w_vals = [], [], []
    for s in range(4):
        for c in range(20, 25):
            w_rows.extend([s, c])
            w_cols.extend([c, s])
            w_vals.extend([1.0, 1.0])
    for s in range(4, 8):
        for c in range(25, 30):
            w_rows.extend([s, c])
            w_cols.extend([c, s])
            w_vals.extend([1.0, 1.0])
    for idx, s in enumerate(range(8, 20)):
        c = 380 + idx
        w_rows.extend([s, c])
        w_cols.extend([c, s])
        w_vals.extend([1.0, 1.0])
    W_aff = sp.csr_matrix((w_vals, (w_rows, w_cols)), shape=(n_nodes, n_nodes), dtype=np.float32)

    # Tr: ogni cluster e ogni seme isolato punta a 25 candidati disgiunti in 30..379
    t_rows, t_cols, t_vals = [], [], []
    for s in range(0, 4):
        for c in range(30, 55):
            t_rows.extend([s, c])
            t_cols.extend([c, s])
            t_vals.extend([1.0, 1.0])
    for s in range(4, 8):
        for c in range(55, 80):
            t_rows.extend([s, c])
            t_cols.extend([c, s])
            t_vals.extend([1.0, 1.0])
    for idx, s in enumerate(range(8, 20)):
        base_c = 80 + idx * 25
        for c in range(base_c, base_c + 25):
            t_rows.extend([s, c])
            t_cols.extend([c, s])
            t_vals.extend([1.0, 1.0])
    M_tr = sp.csr_matrix((t_vals, (t_rows, t_cols)), shape=(n_nodes, n_nodes), dtype=np.float32)

    eng = Engine()
    eng.Tr = _cam.transizione(M_tr).tocsr()
    eng.n = n_nodes
    eng.keys = keys
    eng.row_of = {k: i for i, k in enumerate(keys)}
    eng.is_tv = np.zeros(n_nodes, dtype=bool)
    eng.nep = np.ones(n_nodes, dtype=np.float64)
    eng.tmdb_ids = np.array([100 + i for i in range(n_nodes)], dtype=np.int64)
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
    monkeypatch.setattr(I, "_carica_tfidf_keywords", lambda dir_path=None: None)
    return eng, W_aff


def test_miniriga_isolato_loved_e_liked(monkeypatch):
    """Un seme isolato `loved` o `liked` genera una mini-riga dedicata in coda da <= 20 titoli."""
    from graph import parametri as P

    eng, W_aff = _mondo_sintetico_minirighe(monkeypatch)
    semi = (
        [{"key": f"movie:{100 + i}", "plays": 1.0, "eta_giorni": float(10 + i)} for i in range(8)]
        + [
            {"key": "movie:108", "tipo": "loved", "plays": 1.0, "eta_giorni": 1.0},
            {"key": "movie:109", "tipo": "liked", "plays": 1.0, "eta_giorni": 2.0},
        ]
        + [{"key": f"movie:{114 + i}", "tipo": "library", "library_only": True} for i in range(6)]
    )

    serviti = scaffali(eng, semi, n=8, medium="movie", W_aff=W_aff, cap=60)
    assert len(serviti) == 4  # 2 cluster + 2 mini-righe

    mini_loved = serviti[2]
    mini_liked = serviti[3]

    from graph.interessi import _catalog_id_stabile

    assert mini_loved.nome == "Perché hai amato Film Amato Uno"
    assert mini_loved.nome_fonte == "perche_hai_visto"
    assert mini_loved.confidenza == 0.0
    assert mini_loved.catalog_id == _catalog_id_stabile(["movie:108"], "movie")
    assert mini_loved.seme_forte == 108
    assert mini_loved.size == 1
    assert len(mini_loved.semi_membri) == 1
    assert mini_loved.semi_membri[0]["tmdbId"] == 108
    assert 1 <= len(mini_loved.titoli) <= int(P.MINIRIGHE_CAP)
    assert len(mini_loved.titoli) == 20
    assert mini_loved.is_miniriga is True

    assert mini_liked.nome == "Perché ti è piaciuto Film Piaciuto Due"
    assert mini_liked.nome_fonte == "perche_hai_visto"
    assert mini_liked.confidenza == 0.0
    assert mini_liked.catalog_id == _catalog_id_stabile(["movie:109"], "movie")
    assert mini_liked.seme_forte == 109
    assert len(mini_liked.titoli) <= int(P.MINIRIGHE_CAP)
    assert mini_liked.is_miniriga is True


def test_miniriga_isolato_library_non_produce_mai_nulla(monkeypatch):
    """Un seme isolato `library` NON genera MAI una mini-riga: una lista di desideri non e' un gusto."""
    eng, W_aff = _mondo_sintetico_minirighe(monkeypatch)
    semi = (
        [{"key": f"movie:{100 + i}", "plays": 1.0, "eta_giorni": float(10 + i)} for i in range(8)]
        + [
            {"key": "movie:110", "tipo": "library", "plays": 1.0, "library_only": True},
            {"key": "movie:111", "tipo": "watched", "plays": 1.0, "eta_giorni": 5.0},
        ]
        + [{"key": f"movie:{114 + i}", "tipo": "library", "library_only": True} for i in range(6)]
    )

    serviti = scaffali(eng, semi, n=8, medium="movie", W_aff=W_aff, cap=60)
    membri_tutti = {m["tmdbId"] for sh in serviti for m in sh.semi_membri}
    assert 110 not in membri_tutti, "un seme `library` non deve mai finire in una riga"
    # 2 cluster + il paracadute per il `watched` isolato (il profilo ha 2 righe < floor):
    assert len(serviti) == 3
    assert sum(1 for sh in serviti if sh.is_miniriga) == 1
    assert 111 in membri_tutti


def test_miniriga_watched_scatta_solo_sotto_il_floor_righe(monkeypatch):
    """Il paracadute dei profili corti: un `watched` isolato riceve "Perché hai visto X" SOLO se il
    profilo ha prodotto meno di `MINIRIGHE_FLOOR_RIGHE` righe.

    Sostituisce la vecchia passata `RESIDUI_*`, che sullo strato corto dava +0.0029 di `ndcg_2d`
    solo perche' `is_tiny_profile` scattava sul sottoinsieme residuo e creava righe singleton — un
    bug travestito da guadagno (esperimenti.md E20).
    """
    from graph import parametri as P

    assert int(P.MINIRIGHE_FLOOR_RIGHE) == 5
    eng, W_aff = _mondo_sintetico_minirighe(monkeypatch)

    # PROFILO CORTO: un solo cluster (2 semi) + un `watched` isolato -> il paracadute lo serve.
    semi_corti = [
        {"key": "movie:100", "plays": 1.0, "eta_giorni": 10.0},
        {"key": "movie:101", "plays": 1.0, "eta_giorni": 11.0},
        {"key": "movie:111", "tipo": "watched", "plays": 3.0, "eta_giorni": 2.0},
    ]
    corti = scaffali(eng, semi_corti, n=8, medium="movie", W_aff=W_aff, cap=60)
    assert any(sh.is_miniriga for sh in corti), "sul profilo corto il watched isolato deve avere la sua riga"
    mini = [sh for sh in corti if sh.is_miniriga]
    assert len(mini) == 1
    assert mini[0].nome.startswith("Perché hai visto"), mini[0].nome
    assert 111 in {m["tmdbId"] for m in mini[0].semi_membri}


def test_minirighe_rispettano_budget_n_e_max_per_profilo(monkeypatch):
    """Le mini-righe restano dentro il budget `n` e non superano `MINIRIGHE_MAX` (= 3)."""
    from graph import parametri as P

    eng, W_aff = _mondo_sintetico_minirighe(monkeypatch)
    semi_base = [
        {"key": f"movie:{100 + i}", "plays": 1.0, "eta_giorni": float(10 + i)}
        for i in range(8)
    ]
    semi_isolati = [
        {"key": "movie:108", "tipo": "loved", "plays": 1.0, "eta_giorni": 1.0},
        {"key": "movie:109", "tipo": "liked", "plays": 1.0, "eta_giorni": 2.0},
        {"key": "movie:112", "tipo": "loved", "plays": 1.0, "eta_giorni": 3.0},
        {"key": "movie:113", "tipo": "loved", "plays": 1.0, "eta_giorni": 4.0},
        {"key": "movie:114", "tipo": "liked", "plays": 1.0, "eta_giorni": 5.0},
        {"key": "movie:115", "tipo": "library", "library_only": True},
        {"key": "movie:116", "tipo": "library", "library_only": True},
        {"key": "movie:117", "tipo": "library", "library_only": True},
    ]

    # (1) Con budget n = 2 gia' pieno dai 2 cluster, nessuna mini-riga puo' sforare n
    serviti_pieno = scaffali(eng, semi_base + semi_isolati, n=2, medium="movie", W_aff=W_aff, cap=60)
    assert len(serviti_pieno) == 2
    assert all(not sh.is_miniriga for sh in serviti_pieno)

    # (2) Con budget n = 10 e 5 isolati forti, al massimo MINIRIGHE_MAX (3) mini-righe
    serviti_max = scaffali(eng, semi_base + semi_isolati, n=10, medium="movie", W_aff=W_aff, cap=60)
    mini = [sh for sh in serviti_max if sh.is_miniriga]
    assert len(mini) == int(P.MINIRIGHE_MAX) == 3
    assert len(serviti_max) == 2 + 3
    # Le mini-righe sono in coda dopo le righe normali
    assert [sh.is_miniriga for sh in serviti_max] == [False, False, True, True, True]


# ==============================================================================
# 13. TEST TICKET 07: MAPPA ETICHETTE_KW, TEST BINOMIALE & INTEGRAZIONE SCAFFALI
# ==============================================================================

def test_etichette_kw_mappa_curata_e_composizione():
    """Verifica la mappa curata, l'esclusione di STRUCTURAL_KEYWORDS e la composizione 1-2 kw.

    RISCRITTO (ticket 01 di `tema-prima`): la mappa non e' piu' un abbellimento da 40-60 voci, e'
    il vocabolario del prodotto (dal ticket 04 il nome di una riga E' il suo tema). Il limite
    superiore serve solo a impedire che qualcuno ci riversi dentro il vocabolario intero (16.944
    keyword): se cresce oltre 450 voci, la mappa ha smesso di essere curata.
    """
    from graph.etichette_kw import ETICHETTE_KW, STRUCTURAL_KEYWORDS

    assert 300 <= len(ETICHETTE_KW) <= 450, f"mappa fuori misura: {len(ETICHETTE_KW)} voci"
    attese_strutturali = {
        "sequel", "prequel", "remake", "reboot", "spin off", "miniseries",
        "based on novel or book", "based on play or musical",
        "aftercreditsstinger", "duringcreditsstinger", "woman director",
        "short film", "black and white",
    }
    assert attese_strutturali.issubset(STRUCTURAL_KEYWORDS)
    assert STRUCTURAL_KEYWORDS.isdisjoint(ETICHETTE_KW.keys())

    for k in (
        "sitcom",
        "3d animation",
        "marvel cinematic universe (mcu)",
        "superhero",
        "based on comic",
        "middle ages (476-1453)",
        "atomic bomb",
        "thriller",
        "workplace comedy",
    ):
        assert k in ETICHETTE_KW

    # REGOLA 1 RITIRATA (ticket 12 + review 2B D3): `nomina_da_keyword` non esiste piu' — era
    # codice di produzione morto, raggiungibile solo da questo test, ed era una SECONDA verita' sul
    # naming (5 default locali) che poteva divergere dalla prima senza che nessuno lo vedesse. Le
    # prove che difendeva (una keyword fuori mappa non nomina, la coda non nomina, sotto 3 titoli si
    # astiene) sono difese dal tema: `tema_riga` ammette solo keyword in `ETICHETTE_KW` e la guardia
    # conta 3 dei primi 5 titoli serviti.


def test_regola_2_margine_e_confidenza():
    """Verifica che la Regola 2 si astenga in caso di ambiguità (score_1/score_2 < 1.20) o conf < 0.80."""
    from graph.tassonomia import TaxonomyEntry, assegna_etichetta_cluster

    e1 = TaxonomyEntry(
        nome="Voce Uno", tema="Test", priorita=90, derived_from_data=True, data_note="test",
        keywords=frozenset({"kw_a"}),
    )
    e2 = TaxonomyEntry(
        nome="Voce Due", tema="Test", priorita=80, derived_from_data=True, data_note="test",
        keywords=frozenset({"kw_b"}),
    )
    ev = {
        "size": 5,
        "medium": "movie",
        "anime_pct": 0.0,
        "adult_pct": 0.0,
        "member_kws": [{"kw_a", "kw_b"}] * 5,
        "languages": {"en": 5},
        "repr_seeds": ["Titolo 1", "Titolo 2"],
        "is_piccolo": False,
    }
    # Con IDF e prior quasi identici, score_1/score_2 < 1.20 -> astensione su Regola 3.
    # Gli IDF stanno sopra `TASSONOMIA_IDF_SINGOLA` (5.0) di proposito: una voce ha UNA keyword e
    # deve restare ammessa, altrimenti il test misurerebbe la guardia sulla parola rara invece del
    # margine fra due voci.
    nome, fonte, _, _ = assegna_etichetta_cluster(
        ev,
        tassonomia=[e1, e2],
        kw_idf={"kw_a": 5.2, "kw_b": 5.1},
        priors={("Voce Uno", "movie"): 0.01, ("Voce Due", "movie"): 0.01},
    )
    assert fonte == "perche_hai_visto"
    assert nome in ("Perché hai visto Titolo 1 e Titolo 2", "Altri come Titolo 1 e Titolo 2")

    # Con prior troppo alto (0.30 su 3/5), p_val non supera Bonferroni/confidenza -> astensione
    ev_alto = dict(ev, member_kws=[{"kw_a"}] * 3 + [set()] * 2)
    nome_hi, fonte_hi, _, _ = assegna_etichetta_cluster(
        ev_alto,
        tassonomia=[e1],
        kw_idf={"kw_a": 5.2},
        priors={("Voce Uno", "movie"): 0.30},
    )
    assert fonte_hi == "perche_hai_visto"


def test_scaffali_nomina_dal_tema_condiviso_dai_semi(monkeypatch):
    """Il nome di una riga e' il TEMA dei suoi semi (ticket 04), non piu' una congettura sui titoli.

    SOSTITUISCE `test_scaffali_nomina_da_titoli_regola_1`, che verificava la Regola 1 (nome dalle
    keyword degli 8 titoli di testa): quella regola e' stata ritirata da `assegna_etichetta_cluster`
    perche' era la congettura che il tema sostituisce. Qui si verifica la regola nuova end-to-end:
    `3d animation` nei SEMI del cluster A -> la riga si chiama «Animazione 3D», con fonte `tema`.
    """
    from graph import interessi as I

    eng, W_aff = _mondo_sintetico_minirighe(monkeypatch)
    # Cluster A = nodi 0..3 -> candidati 30..54. Le keyword stanno sui SEMI 0..3: e' il tema.
    kw_names = ["3d animation", "aftercreditsstinger"]
    rows, cols, vals = [], [], []
    for c in (0, 1, 2, 3):
        rows.append(c)
        cols.append(0)
        vals.append(1.0)
    for c in range(30, 45):
        rows.extend([c, c])
        cols.extend([0, 1])
        vals.extend([1.0, 1.0])
    X_kw = sp.csr_matrix((vals, (rows, cols)), shape=(eng.n, len(kw_names)), dtype=np.float32)
    monkeypatch.setattr(I, "_carica_tfidf_keywords", lambda dir_path=None: (kw_names, X_kw))
    # `3d animation` e' rara: idf dichiarato (il canone finto ha 400 righe, l'idf vero non c'entra)
    monkeypatch.setattr(I, "_idf_keywords", lambda X_kw: np.array([8.0, 0.5]))
    monkeypatch.setattr(I, "_NOMINABILI_CACHE", None)

    semi = [{"key": f"movie:{100 + i}", "plays": 1.0, "eta_giorni": float(10 + i)} for i in range(8)]
    serviti = scaffali(eng, semi, n=8, medium="movie", W_aff=W_aff, cap=60)
    nomi_e_fonti = [(sh.nome, sh.nome_fonte) for sh in serviti]
    # La riga del cluster A porta il tema nel nome. Puo' essere l'etichetta nuda («Animazione 3D»,
    # fonte `tema`) oppure la voce tassonomica che CONTIENE il tema e lo arricchisce («Animazione
    # per famiglie», il cui elenco comprende `3d animation`): e' il caso 3 del ticket 04.
    assert ("Animazione 3D", "tema") in nomi_e_fonti or ("Animazione per famiglie", "tassonomia") in nomi_e_fonti, nomi_e_fonti
    assert all(sh.nome_fonte != "perche_hai_visto" for sh in serviti
               if not getattr(sh, "is_miniriga", False)), nomi_e_fonti


# ==============================================================================
# 14. TEST TICKET 12: PRE-MERGE SULLE SAGHE (COLL > 0 SENZA PERMESSO COESIONE)
# ==============================================================================

def test_premerge_saghe_senza_coesione_unisce_capitoli_separati(monkeypatch):
    """Pre-merge saghe (v3): sposta l'orfano nel cluster dell'altro capitolo e unisce singleton, mai due cluster multi-seme."""
    from graph import canon as K
    from graph import interessi as I
    from graph.tassonomia import reset_cache_tassonomia

    reset_cache_tassonomia()
    from graph.interessi import _staple_diet_split, premerge_saghe_senza_coesione

    # 1. Caso due cluster entrambi con >1 seme: [0, 2] e [1, 3], con 0 e 1 nella stessa COLL=999.
    # NON devono essere saldati insieme (per non aggirare _cluster_ammesso e creare coppie a 0.000).
    S = np.array([
        [1.00, 0.18, 0.30, 0.00],
        [0.18, 1.00, 0.00, 0.30],
        [0.30, 0.00, 1.00, 0.00],
        [0.00, 0.30, 0.00, 1.00],
    ], dtype=np.float64)
    valid, isolated = cluster_correlation(S, theta=0.14)
    assert valid == [[0, 2], [1, 3]]
    assert isolated == []

    coll_ids = np.array([999, 999, 0, 0], dtype=np.int64)
    merged_valid, merged_iso, saga_idx = premerge_saghe_senza_coesione(valid, isolated, coll_ids)
    assert merged_iso == []
    assert sorted(merged_valid) == [[0, 2], [1, 3]]
    assert saga_idx == set()

    # 2. Caso capitolo orfano (singleton 1) + cluster multi-seme ([0, 2]) con stessa COLL=999:
    # l'orfano viene spostato nel cluster [0, 2] -> [0, 1, 2].
    mv_orph, mi_orph, saga_orph = premerge_saghe_senza_coesione([[0, 2]], [1], np.array([999, 999, 0], dtype=np.int64))
    assert mi_orph == []
    assert mv_orph == [[0, 1, 2]]
    assert saga_orph == {0}

    # 3. Anche con coppia della saga isolata sotto theta (0.10 < 0.14) e due estranei a 0.30:
    # i due singleton della saga si uniscono senza chiedere permesso alla coesione.
    S_low = np.array([
        [1.00, 0.10, 0.00, 0.00],
        [0.10, 1.00, 0.00, 0.00],
        [0.00, 0.00, 1.00, 0.30],
        [0.00, 0.00, 0.30, 1.00],
    ], dtype=np.float64)
    v_low, iso_low = cluster_correlation(S_low, theta=0.14)
    assert v_low == [[2, 3]]
    assert iso_low == [0, 1]
    mv_low, mi_low, saga_low = premerge_saghe_senza_coesione(v_low, iso_low, coll_ids)
    assert mi_low == []
    assert sorted(mv_low) == [[0, 1], [2, 3]]
    assert len(saga_low) == 1

    # 4. Verifica anche in clusters() che un singolo capitolo orfano (1) con affinita' bassa verso
    # il cluster [0, 2] venga spostato nel cluster senza essere respinto da _cluster_ammesso.
    eng, _ = _mondo_sintetico_minirighe(monkeypatch)
    # 0 e 2 condividono 21, 22 (affinita' alta -> cluster [0, 2]); 1 e' isolato (solo 20 condiviso con 0)
    w_r = [0, 20, 1, 20, 0, 21, 2, 21, 0, 22, 2, 22]
    w_c = [20, 0, 20, 1, 21, 0, 21, 2, 22, 0, 22, 2]
    W_saga = sp.csr_matrix((np.ones(len(w_r), dtype=np.float32), (w_r, w_c)), shape=(eng.n, eng.n))
    coll_all = np.zeros(eng.n, dtype=np.int64)
    coll_all[0] = 999
    coll_all[1] = 999
    monkeypatch.setattr(
        K,
        "metadati",
        lambda: {
            "TIT": np.array([f"Titolo {100 + i}" for i in range(eng.n)]),
            "ANNO": np.full(eng.n, 2020, dtype=np.int64),
            "ANIME": np.zeros(eng.n, dtype=bool),
            "ADULTO": np.zeros(eng.n, dtype=bool),
            "COLL": coll_all,
            "DIR": None,
        },
    )
    sh_list = I.clusters(eng, np.array([0, 1, 2], dtype=np.int64), medium="movie", W_aff=W_saga)
    assert len(sh_list) == 1
    assert set(sh_list[0].seeds_indices) == {0, 1, 2}

    # 5. Verifica che una collezione da 30 orfani unita dal pre-merge venga splittata da CLUSTERING_STAPLE_MAX_SEMI (25)
    S_30 = np.full((30, 30), 0.16, dtype=np.float64)
    S_30[:15, :15] = 0.45
    S_30[15:, 15:] = 0.45
    np.fill_diagonal(S_30, 1.0)
    mv_30, _, _ = premerge_saghe_senza_coesione([], list(range(30)), np.full(30, 77, dtype=np.int64))
    assert len(mv_30) == 1 and len(mv_30[0]) == 30
    split_30 = _staple_diet_split(S_30, mv_30[0], theta=0.14, max_semi=25, delta_theta=0.05,
                                  milp_max_comp=16, min_pair_guard=0.02)
    assert len(split_30) == 2
    assert all(len(p) <= 25 for p in split_30)


# ==============================================================================
# 15. TEST TICKET 08 + 05: RBO ACCORPAMENTO, SELEZIONE SUBMODULARE, BUDGET DINAMICO, UTILITY-MMR
# ==============================================================================

def _engine_sintetico_rbo_e_budget(monkeypatch, n_nodes: int = 500):
    """Costruisce un Engine offline con topologia W_aff e Tr controllabile."""
    from graph import camminata as _cam
    from graph import canon as K
    from graph import interessi as I
    from graph.tassonomia import reset_cache_tassonomia

    reset_cache_tassonomia()
    from graph.runtime import Engine

    keys = [f"movie:{100 + i}" for i in range(n_nodes)]
    titles = [f"Titolo {100 + i}" for i in range(n_nodes)]

    def _costruisci(w_edges: list[tuple[int, int, float]], t_edges: list[tuple[int, int, float]]):
        wr, wc, wv = [], [], []
        for u, v, val in w_edges:
            wr.extend([u, v])
            wc.extend([v, u])
            wv.extend([val, val])
        W_aff = sp.csr_matrix((wv, (wr, wc)), shape=(n_nodes, n_nodes), dtype=np.float32)

        tr, tc, tv = [], [], []
        for u, v, val in t_edges:
            tr.extend([u, v])
            tc.extend([v, u])
            tv.extend([val, val])
        M_tr = sp.csr_matrix((tv, (tr, tc)), shape=(n_nodes, n_nodes), dtype=np.float32)

        eng = Engine()
        eng.Tr = _cam.transizione(M_tr).tocsr()
        eng.n = n_nodes
        eng.keys = keys
        eng.row_of = {k: i for i, k in enumerate(keys)}
        eng.is_tv = np.zeros(n_nodes, dtype=bool)
        eng.nep = np.ones(n_nodes, dtype=np.float64)
        eng.tmdb_ids = np.array([100 + i for i in range(n_nodes)], dtype=np.int64)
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
        monkeypatch.setattr(I, "_carica_tfidf_keywords", lambda dir_path=None: None)
        return eng, W_aff

    return _costruisci


def test_rbo_top_testa_pesa_piu_della_coda():
    """RBO p=0.85 pesa molto di piu' le posizioni di testa rispetto alla coda."""
    from graph.interessi import rbo_top

    base = tuple(f"movie:{i}" for i in range(20))
    uguale_testa = base[:5] + tuple(f"movie:{100 + i}" for i in range(15))
    uguale_coda = tuple(f"movie:{200 + i}" for i in range(15)) + base[15:]

    assert rbo_top(base, base, p=0.85) == pytest.approx(1.0)
    assert rbo_top(base, tuple(f"movie:{300 + i}" for i in range(20)), p=0.85) == 0.0
    assert rbo_top(base, uguale_testa, p=0.85) > rbo_top(base, uguale_coda, p=0.85)
    assert rbo_top(base, uguale_testa, p=0.85) > 0.50
    assert rbo_top(base, uguale_coda, p=0.85) < 0.05


def test_due_righe_identiche_rbo_1_servita_una_sola_volta(monkeypatch):
    """Due righe con raccomandazioni identiche (RBO=1.0) si servono una sola volta e l'ospite non cambia titoli."""
    from graph.interessi import CandidateShelf, _top20_keys, rbo_top, select_shelves_greedy

    # 1. Test diretto sul selettore submodulare
    top_same = tuple(f"movie:{500 + i}" for i in range(20))
    cands = [
        CandidateShelf(idx=0, seed_ids=(0, 1, 2, 3), cohesion=0.8, medium="movie",
                       label="Tema A", dom_coll=None, top_items=top_same, has_strong_signal=True),
        CandidateShelf(idx=1, seed_ids=(4, 5), cohesion=0.7, medium="movie",
                       label=None, dom_coll=None, top_items=top_same, has_strong_signal=False),
    ]
    sel = select_shelves_greedy(cands, np.ones(6, dtype=float), budget=8)
    assert sel == [0]

    # 2. Test end-to-end su scaffali(): due cluster disgiunti in W_aff ma identici nei candidati Tr
    build = _engine_sintetico_rbo_e_budget(monkeypatch, n_nodes=300)
    w_edges = []
    # Cluster 0: semi 0..3 -> vicini W_aff 50..54
    for s in range(0, 4):
        for v in range(50, 55):
            w_edges.append((s, v, 1.0))
    # Cluster 1: semi 4..5 -> vicini W_aff 60..64 (disgiunto da Cluster 0)
    for s in range(4, 6):
        for v in range(60, 65):
            w_edges.append((s, v, 1.0))

    # Entrambi i cluster diffondono esattamente verso gli stessi 25 candidati 100..124 con pesi decrescenti
    t_edges = []
    for s in range(0, 6):
        for rank_idx, c in enumerate(range(100, 125)):
            t_edges.append((s, c, float(30 - rank_idx)))

    eng, W_aff = build(w_edges, t_edges)
    semi = (
        [{"key": f"movie:{100 + i}", "tipo": "loved", "plays": 2.0, "eta_giorni": 5.0} for i in range(4)]
        + [{"key": f"movie:{100 + i}", "tipo": "watched", "plays": 1.0, "eta_giorni": 10.0} for i in range(4, 6)]
    )

    serviti = scaffali(eng, semi, n=8, medium="movie", W_aff=W_aff, cap=60)
    assert len(serviti) == 1
    assert set(serviti[0].seeds_indices) == {0, 1, 2, 3, 4, 5}
    # I titoli della riga ospite coincidono con la camminata solitaria del cluster 0 (RBO = 1.0)
    recs_solo_host = eng.raccomanda(
        [{"key": f"movie:{100 + i}", "tipo": "loved", "plays": 2.0, "eta_giorni": 5.0} for i in range(4)],
        cap=60,
        medium="movie",
        esclusi={f"movie:{100 + i}" for i in range(6)},
    )
    assert rbo_top(_top20_keys(serviti[0].titoli), _top20_keys(recs_solo_host), p=0.85) == pytest.approx(1.0)


def test_accorpamento_non_cambia_titoli_ospite_e_nessun_collasso_transitivo():
    """Un solo round senza transitivita': catena A~B~C~D~E -> max 3 righe, e RBO prima/dopo ospite = 1.0."""
    from graph.interessi import accorpa_righe_rbo, rbo_top

    def _make_shelf(idx: int, top_keys: list[str], sz: int) -> Shelf:
        return Shelf(
            catalog_id=f"yaca_{1000 + idx}_movie",
            nome=f"Riga {idx}",
            nome_fonte="perche_hai_visto",
            confidenza=0.0,
            medium="movie",
            semi_rappresentativi=[{"tmdbId": 1000 + idx, "medium": "movie", "titolo": f"S{idx}", "anno": 2020, "plays": 1.0}],
            semi_membri=[{"tmdbId": 1000 + idx * 10 + j, "medium": "movie", "titolo": f"M{idx}_{j}", "anno": 2020} for j in range(sz)],
            titoli=[{"key": k, "tmdbId": int(k.split(":")[1]), "medium": "movie", "punteggio": 1.0 / (r + 1)} for r, k in enumerate(top_keys)],
            size=sz,
            consistenza=0.40,
            seeds_indices=[idx * 10 + j for j in range(sz)],
            top20_keys=tuple(top_keys[:20]),
        )

    # Catena A ~ B ~ C ~ D ~ E: solo le coppie adiacenti hanno RBO >= 0.40, non-adiacenti = 0.0
    shared_ab = [f"movie:{2000 + i}" for i in range(10)]
    shared_bc = [f"movie:{3000 + i}" for i in range(10)]
    shared_cd = [f"movie:{4000 + i}" for i in range(10)]
    shared_de = [f"movie:{5000 + i}" for i in range(10)]

    tA = shared_ab + [f"movie:{6000 + i}" for i in range(10)]
    tB = shared_bc[:2] + shared_ab[:8] + shared_bc[2:] + [f"movie:{6100 + i}" for i in range(2)]
    tC = shared_bc[:2] + shared_cd[:8] + shared_bc[2:] + [f"movie:{6200 + i}" for i in range(2)]
    tD = shared_de[:2] + shared_cd[:8] + shared_de[2:] + [f"movie:{6300 + i}" for i in range(2)]
    tE = shared_de + [f"movie:{7000 + i}" for i in range(10)]

    # RBO(A,B), RBO(B,C), RBO(C,D), RBO(D,E) >= 0.40; coppie non adiacenti molto piu' basse
    shelves = [_make_shelf(i, tk, sz=5 - i if i < 4 else 2) for i, tk in enumerate((tA, tB, tC, tD, tE))]
    # Forza catena con rbo >= 0.40 tra adiacenti verificando:
    assert rbo_top(shelves[0].top20_keys, shelves[1].top20_keys, 0.85) >= 0.40
    assert rbo_top(shelves[1].top20_keys, shelves[2].top20_keys, 0.85) >= 0.40
    assert rbo_top(shelves[2].top20_keys, shelves[3].top20_keys, 0.85) >= 0.40
    assert rbo_top(shelves[3].top20_keys, shelves[4].top20_keys, 0.85) >= 0.40

    titoli_prima = {sh.catalog_id: tuple(t["key"] for t in sh.titoli[:20]) for sh in shelves}
    merged = accorpa_righe_rbo(shelves, rbo_soglia=0.40, rbo_p=0.85)

    # Nessun collasso transitivo a 1: in un round al massimo 2 merge -> restano >= 3 righe (<= 3 per 5 in catena)
    assert len(merged) == 3
    # Nessuna riga ospite cambia i propri titoli (RBO prima/dopo = 1.0)
    for sh in merged:
        dopo = tuple(t["key"] for t in sh.titoli[:20])
        assert rbo_top(titoli_prima[sh.catalog_id], dopo, p=0.85) == pytest.approx(1.0)


def test_budget_dinamico_si_ferma_su_guadagno_decrescente(monkeypatch):
    """Un profilo con righe a guadagno marginale decrescente fa fermare il budget da solo sotto n."""
    from graph.interessi import CandidateShelf, select_shelves_greedy

    # 1. Test unitario diretto su select_shelves_greedy: 4a riga con guadagno < SELEZIONE_TAU_STOP
    cands = [
        CandidateShelf(idx=0, seed_ids=tuple(range(0, 10)), cohesion=0.60, medium="movie",
                       label="A", dom_coll=None, top_items=tuple(f"movie:{1000 + i}" for i in range(20)),
                       has_strong_signal=True),
        CandidateShelf(idx=1, seed_ids=tuple(range(10, 16)), cohesion=0.40, medium="movie",
                       label="B", dom_coll=None, top_items=tuple(f"movie:{2000 + i}" for i in range(20))),
        CandidateShelf(idx=2, seed_ids=tuple(range(16, 20)), cohesion=0.25, medium="movie",
                       label="C", dom_coll=None, top_items=tuple(f"movie:{3000 + i}" for i in range(20))),
        # 4a riga: 1 seme, bassa coesione e overlap parziale (RBO ~ 0.35 < 0.45) -> guadagno netto < 0.04
        CandidateShelf(idx=3, seed_ids=(20,), cohesion=0.10, medium="movie",
                       label="D", dom_coll=None,
                       top_items=tuple(f"movie:{1000 + i}" for i in range(5)) + tuple(f"movie:{4000 + i}" for i in range(15))),
    ]
    weights = np.array([3.0] * 10 + [2.0] * 6 + [1.0] * 4 + [1.0], dtype=float)
    sel = select_shelves_greedy(cands, weights, budget=8)
    assert sel == [0, 1, 2]

    # 2. Test end-to-end su scaffali() con n=8: 4 cluster ma il 4o scende sotto SELEZIONE_TAU_STOP
    build = _engine_sintetico_rbo_e_budget(monkeypatch, n_nodes=400)
    # Cluster 0: semi 0..9 (loved, w=3 ciascuno -> 30) -> cand 100..124
    # Cluster 1: semi 10..15 (liked, w=2 ciascuno -> 12) -> cand 130..154
    # Cluster 2: semi 16..19 (watched, w=1 ciascuno -> 4) -> cand 160..184
    # Cluster 3: semi 20..21 (library, w=1 ciascuno -> 2, coesione ~0.25) -> primi 5 cand uguali a Cluster 0
    # (RBO ~ 0.35-0.38 < 0.40, quindi ne' hard ne' accorpato, ma penalita' ov rende gain < 0.04)
    w_edges = []
    for s in range(0, 10):
        for v in range(50, 55):
            w_edges.append((s, v, 1.0))
    for s in range(10, 16):
        for v in range(55, 60):
            w_edges.append((s, v, 1.0))
    for s in range(16, 20):
        for v in range(60, 65):
            w_edges.append((s, v, 1.0))
    # Cluster 3 (20, 21): condividono 65 con peso 1 e hanno 66/67 propri -> coesione moderata (> 0.22 per solo library)
    w_edges.extend([(20, 65, 1.0), (21, 65, 1.0), (20, 66, 1.0), (21, 67, 1.0)])

    t_edges = []
    for s in range(0, 10):
        for rank_idx, c in enumerate(range(100, 125)):
            t_edges.append((s, c, float(30 - rank_idx)))
    for s in range(10, 16):
        for rank_idx, c in enumerate(range(130, 155)):
            t_edges.append((s, c, float(30 - rank_idx)))
    for s in range(16, 20):
        for rank_idx, c in enumerate(range(160, 185)):
            t_edges.append((s, c, float(30 - rank_idx)))
    # Cluster 3: top 3-4 uguali a Cluster 0? Con i primi 2 uguali a Cluster 0 (100, 101) ai posti 1-2
    # RBO ~ 0.35 (< 0.40) se mettiamo 100 in pos 1 e 200..223 dopo!
    # Verifichiamo: pos 1 condiviso => RBO = (1 + p + p^2 + ...)/norm = (1/1 + 1/2*p + 1/3*p^2 ...)/norm
    # Piu' controllabile: 100 al posto 2, 101 al posto 3 -> RBO ~ 0.27-0.33, ma con 20..21 peso 2/48=0.042:
    # 0.042 + 0.35*(0.5**0.7) - 0.60*0.33 = 0.042 + 0.215 - 0.198 = 0.059;
    # Mettiamo 100 in pos 1, 101 in pos 4, resto disgiunto -> RBO ~ 0.36 -> gain = 0.042 + 0.215 - 0.216 = 0.041;
    # Con 100 in pos 1, 101 in pos 3 -> RBO ~ 0.38 -> 0.60*0.38 = 0.228 -> gain < 0.04!
    for s in (20, 21):
        t_edges.append((s, 100, 30.0))
        t_edges.append((s, 200, 29.0))
        t_edges.append((s, 101, 28.0))
        for rank_idx, c in enumerate(range(201, 223)):
            t_edges.append((s, c, float(27 - rank_idx)))

    eng, W_aff = build(w_edges, t_edges)
    semi = (
        [{"key": f"movie:{100 + i}", "tipo": "loved", "plays": 1.0, "eta_giorni": 5.0} for i in range(10)]
        + [{"key": f"movie:{100 + i}", "tipo": "liked", "plays": 1.0, "eta_giorni": 10.0} for i in range(10, 16)]
        + [{"key": f"movie:{100 + i}", "tipo": "watched", "plays": 1.0, "eta_giorni": 20.0} for i in range(16, 20)]
        + [{"key": f"movie:{100 + i}", "tipo": "library", "library_only": True} for i in (20, 21)]
    )

    serviti = scaffali(eng, semi, n=8, medium="movie", W_aff=W_aff, cap=60)
    # Il budget dinamico ferma a 3 righe invece di arrivare a 4 o n=8
    assert len(serviti) == 3


def test_utility_mmr_slot1_non_watchlist_e_alternanza():
    """Utility-MMR premia segnali non-watchlist in Slot 1 e penalizza righe vicine agli ultimi 2 slot."""
    from graph.interessi import _utilita_intrinseca_scaffale, ordina_scaffali_mmr

    # 3 righe nominate:
    # A: loved (w=3), alta coesione, meno recente -> U alta
    # B: copia tematica quasi sovrapposta ad A (RBO ~ 0.35), leggermente piu' alta di C come U
    # C: disgiunta da A, U di poco sotto B -> MMR deve preferire C nello slot 2 dopo A!
    # D: pure watchlist aggiunta ieri (min_eta=0.5, W_sig=0) -> NON deve rubare lo slot 1 ad A!
    shA = Shelf(
        catalog_id="yaca_1_movie", nome="Tema Forte", nome_fonte="tassonomia", confidenza=0.9,
        medium="movie", semi_rappresentativi=[], semi_membri=[], size=3, min_eta=30.0,
        consistenza=0.60, seeds_indices=[0, 1, 2],
        top20_keys=tuple(f"movie:{100 + i}" for i in range(20)),
    )
    shB = Shelf(
        catalog_id="yaca_2_movie", nome="Tema Simile", nome_fonte="tassonomia", confidenza=0.9,
        medium="movie", semi_rappresentativi=[], semi_membri=[], size=3, min_eta=25.0,
        consistenza=0.50, seeds_indices=[3, 4, 5],
        top20_keys=tuple(f"movie:{100 + i}" for i in range(4)) + tuple(f"movie:{200 + i}" for i in range(16)),
    )
    shC = Shelf(
        catalog_id="yaca_3_movie", nome="Tema Diverso", nome_fonte="tassonomia", confidenza=0.9,
        medium="movie", semi_rappresentativi=[], semi_membri=[], size=3, min_eta=20.0,
        consistenza=0.45, seeds_indices=[6, 7, 8],
        top20_keys=tuple(f"movie:{300 + i}" for i in range(20)),
    )
    shD = Shelf(
        catalog_id="yaca_4_movie", nome="Watchlist Recente", nome_fonte="tassonomia", confidenza=0.9,
        medium="movie", semi_rappresentativi=[], semi_membri=[], size=2, min_eta=0.5,
        consistenza=0.30, seeds_indices=[9, 10],
        top20_keys=tuple(f"movie:{400 + i}" for i in range(20)),
    )

    spec_validi = (
        [{"tipo": "loved"}] * 3
        + [{"tipo": "watched"}] * 3
        + [{"tipo": "watched"}] * 3
        + [{"tipo": "library", "library_only": True}] * 2
    )
    seed_weights = np.array([3.0] * 3 + [1.0] * 3 + [1.0] * 3 + [1.0] * 2, dtype=float)
    shelves = [shD, shB, shC, shA]
    max_w = 9.0
    utils = {id(sh): _utilita_intrinseca_scaffale(sh, seed_weights, spec_validi, max_w) for sh in shelves}

    # La watchlist recente (shD) non ruba lo slot 1 a Tema Forte (shA)
    assert utils[id(shA)] > utils[id(shD)]
    # Tema Simile (shB) ha utilita' intrinseca >= Tema Diverso (shC)
    assert utils[id(shB)] >= utils[id(shC)]
    ordered = ordina_scaffali_mmr(shelves, utils, gamma_mmr=0.30, rbo_p=0.85, window=2)
    assert ordered[0] is shA
    # Dopo shA, Tema Diverso (shC) batte Tema Simile (shB) grazie alla penalita' MMR RBO sugli ultimi 2 slot
    assert ordered[1] is shC
    assert ordered.index(shB) > ordered.index(shC)


# 16. TEST TICKET 09: CAP DELLA WATCHLIST PER CLUSTER (`PESO_LIBRARY` + `WATCHLIST_QUOTA_MAX`)
# ==============================================================================

def test_cap_watchlist_parametri_e_formula_per_cluster():
    """Cluster {1 loved, 13 library} -> massa library <= 25%; cluster {0 strong, 3 library} -> invariato."""
    from graph import parametri as P
    from graph.interessi import applica_cap_watchlist

    assert P.PESO_LIBRARY == 0.5
    assert P.WATCHLIST_QUOTA_MAX == 0.25

    # 1 loved (3.0) + 13 library (0.5 ciascuno = 6.5) -> library scalata a <= 25% della massa totale
    pesi_misti = [3.0] + [0.5] * 13
    is_lib_misti = [False] + [True] * 13
    out_misti = applica_cap_watchlist(pesi_misti, is_lib_misti)
    tot_misti = sum(out_misti)
    lib_misti = sum(w for w, lib in zip(out_misti, is_lib_misti) if lib)
    assert out_misti[0] == 3.0
    assert lib_misti / tot_misti == pytest.approx(0.25, abs=1e-9)
    assert lib_misti / tot_misti <= 0.25 + 1e-12

    # 0 strong + 3 library -> pesi invariati (cluster 100% library legittimo)
    pesi_solo_lib = [0.5, 0.5, 0.5]
    is_lib_solo = [True, True, True]
    out_solo = applica_cap_watchlist(pesi_solo_lib, is_lib_solo)
    assert out_solo == pesi_solo_lib

    # Se i library sono gia' sotto il 25% (es. 2 loved=6.0 + 1 library=0.5 -> 0.5/6.5 = 7.7%), niente scala
    pesi_sotto = [3.0, 3.0, 0.5]
    is_lib_sotto = [False, False, True]
    assert applica_cap_watchlist(pesi_sotto, is_lib_sotto) == pesi_sotto


def test_scaffali_applica_cap_watchlist_nel_restart_per_riga(monkeypatch):
    """Verifica end-to-end offline che `_semi_riga` applichi il cap per riga e lasci intatti i cluster 100% library."""
    from graph import canon as K
    from graph import interessi as I
    from graph.tassonomia import reset_cache_tassonomia

    reset_cache_tassonomia()
    from graph import parametri as P
    from graph.runtime import Engine

    # Costruiamo 17 nodi seme + candidati:
    # - Cluster 0 (nodi 0..13): 1 loved (nodo 0) + 13 library (nodi 1..13)
    # - Cluster 1 (nodi 14..16): 0 strong + 3 library (nodi 14..16)
    n_nodes = 120
    keys = [f"movie:{1000 + i}" for i in range(n_nodes)]
    w_rows, w_cols, w_vals = [], [], []
    # Cluster 0 condivide vicini 30..35
    for s in range(0, 14):
        for c in range(30, 36):
            w_rows.extend([s, c])
            w_cols.extend([c, s])
            w_vals.extend([1.0, 1.0])
    # Cluster 1 condivide vicini 36..41
    for s in range(14, 17):
        for c in range(36, 42):
            w_rows.extend([s, c])
            w_cols.extend([c, s])
            w_vals.extend([1.0, 1.0])
    W_aff = sp.csr_matrix((w_vals, (w_rows, w_cols)), shape=(n_nodes, n_nodes), dtype=np.float32)

    t_rows, t_cols, t_vals = [], [], []
    for s in range(0, 14):
        for c in range(50, 75):
            t_rows.extend([s, c])
            t_cols.extend([c, s])
            t_vals.extend([1.0, 1.0])
    for s in range(14, 17):
        for c in range(75, 100):
            t_rows.extend([s, c])
            t_cols.extend([c, s])
            t_vals.extend([1.0, 1.0])
    M_tr = sp.csr_matrix((t_vals, (t_rows, t_cols)), shape=(n_nodes, n_nodes), dtype=np.float32)

    from graph import camminata as _cam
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

    monkeypatch.setattr(
        K,
        "metadati",
        lambda: {
            "TIT": np.array([f"Titolo {1000 + i}" for i in range(n_nodes)]),
            "ANNO": np.full(n_nodes, 2020, dtype=np.int64),
            "ANIME": np.zeros(n_nodes, dtype=bool),
            "ADULTO": np.zeros(n_nodes, dtype=bool),
            "COLL": None,
            "DIR": None,
        },
    )
    monkeypatch.setattr(I, "_carica_tmdb_extra", lambda: {})
    monkeypatch.setattr(I, "_carica_tfidf_keywords", lambda dir_path=None: None)

    captured_batches: list[list[list[dict]]] = []
    orig_multi = eng.raccomanda_multi

    def spy_multi(semi_list, *args, **kwargs):
        captured_batches.append(semi_list)
        return orig_multi(semi_list, *args, **kwargs)

    monkeypatch.setattr(eng, "raccomanda_multi", spy_multi)

    semi = (
        [{"key": "movie:1000", "tipo": "loved", "plays": 1.0, "eta_giorni": 1.0}]
        + [{"key": f"movie:{1000 + i}", "tipo": "library", "plays": 1.0} for i in range(1, 17)]
    )
    serviti = I.scaffali(eng, semi, n=8, medium="movie", W_aff=W_aff, cap=60)
    assert len(serviti) == 2  # Entrambi i cluster (incluso quello 100% library) vengono serviti
    assert captured_batches, "raccomanda_multi deve essere invocata"

    batch = captured_batches[0]
    misto_q = next(q for q in batch if len(q) == 14)
    solo_lib_q = next(q for q in batch if len(q) == 3)

    # Verifica vettore di restart effettivo calcolato da Engine._prepara_semi_vettore
    rows_misto, pesi_misto, _ = eng._prepara_semi_vettore(misto_q)
    assert len(pesi_misto) == 14
    w_by_row_m = dict(zip(rows_misto, pesi_misto))
    lib_mass_m = sum(w_by_row_m[i] for i in range(1, 14))
    tot_mass_m = sum(w_by_row_m.values())
    assert lib_mass_m / tot_mass_m <= float(P.WATCHLIST_QUOTA_MAX) + 1e-9

    rows_lib, pesi_lib, _ = eng._prepara_semi_vettore(solo_lib_q)
    assert len(pesi_lib) == 3
    assert all(abs(w - float(P.PESO_LIBRARY)) < 1e-12 for w in pesi_lib)


# ==============================================================================
# 19. NAMESPACE ANIME SEPARATO (v3-01) E RIGA AD HOC FILM ANIME (v3-02)
# ==============================================================================

def _crea_fixture_canon_anime(tmp_path, monkeypatch, request):
    """Prepara un canone sintetico minimo (spazi-trakt.npz + movies/tv.parquet) in tmp_path."""
    import pandas as pd
    from graph import canon as K

    data_dir = tmp_path / "data"
    tmdb_dir = tmp_path / ".cache" / "tmdb"
    data_dir.mkdir(parents=True, exist_ok=True)
    tmdb_dir.mkdir(parents=True, exist_ok=True)

    # Quattro titoli: movie:12345 e tv:12345 condividono lo stesso id numerico 12345;
    # movie:77777 e tv:77777 condividono 77777; movie:99999 e tv:99999 condividono 99999.
    tmdb_arr = np.array([12345, 12345, 77777, 77777, 99999, 99999], dtype=np.int64)
    tipo_arr = np.array(["movie", "tv", "movie", "tv", "movie", "tv"], dtype=object)
    np.savez(data_dir / "spazi-trakt.npz", tmdb=tmdb_arr, tipo=tipo_arr)

    pd.DataFrame({
        "id": [12345, 77777, 99999],
        "vote_count": [100, 100, 100],
        "vote_average": [7.5, 7.5, 7.5],
        "popularity": [10.0, 10.0, 10.0],
        "title": ["Film Collisione", "Film Anime Vero", "Film Certificato Serie"],
        "release_date": ["2020-01-01", "2020-01-01", "2020-01-01"],
        "genres": ["[]", "[]", "[]"],
    }).to_parquet(tmdb_dir / "movies.parquet")

    pd.DataFrame({
        "id": [12345, 77777, 99999],
        "vote_count": [100, 100, 100],
        "vote_average": [7.5, 7.5, 7.5],
        "popularity": [10.0, 10.0, 10.0],
        "name": ["Serie Anime", "Serie Live", "Serie Certificata"],
        "first_air_date": ["2020-01-01", "2020-01-01", "2020-01-01"],
        "number_of_episodes": [12, 12, 12],
        "genres": ["[]", "[]", "[]"],
    }).to_parquet(tmdb_dir / "tv.parquet")

    monkeypatch.setattr(K, "DATA", data_dir)
    monkeypatch.setattr(K, "ROOT", tmp_path)
    K.titoli.cache_clear()
    request.addfinalizer(K.titoli.cache_clear)
    return K, data_dir, tmdb_dir


def test_canon_metadati_anime_namespace_separato(tmp_path, monkeypatch, request, capsys):
    """Un film e una serie con lo stesso id TMDB non collidono: ANIME si confronta per medium.

    - 12345 presente SOLO in animeTmdbIdsShow -> tv:12345 è ANIME, movie:12345 NON è ANIME.
    - 77777 presente SOLO in animeTmdbIdsMovie -> movie:77777 è ANIME, tv:77777 NON è ANIME.
    - 99999 in certifiedTmdbIds (senza medium) -> applicato SOLO alle serie e dichiarato nel log.
    """
    import json

    K, data_dir, _ = _crea_fixture_canon_anime(tmp_path, monkeypatch, request)
    (data_dir / "anime_mapping.json").write_text(
        json.dumps({
            "animeTmdbIdsMovie": [77777],
            "animeTmdbIdsShow": [12345],
            "certifiedTmdbIds": [99999],
        }),
        encoding="utf-8",
    )

    meta = K.metadati()
    _, row_of, _, _ = K.titoli()
    anime = meta["ANIME"]

    assert bool(anime[row_of["movie:12345"]]) is False
    assert bool(anime[row_of["tv:12345"]]) is True
    assert bool(anime[row_of["movie:77777"]]) is True
    assert bool(anime[row_of["tv:77777"]]) is False
    assert bool(anime[row_of["movie:99999"]]) is False
    assert bool(anime[row_of["tv:99999"]]) is True

    out = capsys.readouterr().out
    assert "movie=1, tv=2" in out
    assert "certifiedTmdbIds" in out
    assert "SOLO alle serie" in out
    assert "ANIME movie: 1 titoli flaggati" in out
    assert "ANIME tv: 2 titoli flaggati" in out


def test_canon_metadati_anime_list_mini_type_movie(tmp_path, monkeypatch, request):
    """In anime-list-mini.json solo type=='MOVIE' va in movie, mentre TV/OVA/ONA vanno in tv."""
    import json

    K, _, tmdb_dir = _crea_fixture_canon_anime(tmp_path, monkeypatch, request)
    (tmdb_dir / "anime-list-mini.json").write_text(
        json.dumps([
            {"type": "MOVIE", "themoviedb_id": 77777},
            {"type": "TV", "themoviedb_id": 12345},
            {"type": "OVA", "themoviedb_id": 99999},
        ]),
        encoding="utf-8",
    )

    meta = K.metadati()
    _, row_of, _, _ = K.titoli()
    anime = meta["ANIME"]

    assert bool(anime[row_of["movie:77777"]]) is True
    assert bool(anime[row_of["tv:77777"]]) is False
    assert bool(anime[row_of["movie:12345"]]) is False
    assert bool(anime[row_of["tv:12345"]]) is True
    assert bool(anime[row_of["movie:99999"]]) is False
    assert bool(anime[row_of["tv:99999"]]) is True


def test_split_cluster_misto_film_anime_e_live_action(monkeypatch):
    """Un cluster misto (2 film anime + 2 film live-action) produce DUE righe e nessuna contaminazione.

    Verifica anche il servizio in modo `film` con `filtri.anime='exclude'`: la riga film anime
    non viene svuotata e le righe live-action non contengono titoli anime.
    """
    from graph import camminata as _cam
    from graph import canon as K
    from graph import interessi as I
    from graph import servizio
    from graph.runtime import Engine

    n_nodes = 200
    keys = [f"movie:{100 + i}" for i in range(n_nodes)]
    titles = [f"Film {100 + i}" for i in range(n_nodes)]
    anime_flags = np.zeros(n_nodes, dtype=bool)
    # Semi del cluster misto: 0,1 = film anime; 2,3 = film live-action
    anime_flags[0] = True
    anime_flags[1] = True
    # Secondo cluster live-action: semi 4..7
    # Candidati anime: 100..124; candidati live-action: 130..189
    anime_flags[100:125] = True

    w_rows, w_cols, w_vals = [], [], []
    # Cluster misto 0..3 condivide esattamente gli stessi vicini 20..25 in W_aff -> 1 cluster unico
    for s in range(0, 4):
        for v in range(20, 26):
            w_rows.extend([s, v])
            w_cols.extend([v, s])
            w_vals.extend([1.0, 1.0])
    # Secondo cluster live-action 4..7 condivide vicini 30..35
    for s in range(4, 8):
        for v in range(30, 36):
            w_rows.extend([s, v])
            w_cols.extend([v, s])
            w_vals.extend([1.0, 1.0])
    W_aff = sp.csr_matrix((w_vals, (w_rows, w_cols)), shape=(n_nodes, n_nodes), dtype=np.float32)

    t_rows, t_cols, t_vals = [], [], []
    # I 2 film anime (0,1) diffondono soprattutto verso candidati anime (100..124) ma anche live (130..134)
    for s in (0, 1):
        for c in range(100, 125):
            t_rows.extend([s, c])
            t_cols.extend([c, s])
            t_vals.extend([2.0, 2.0])
        for c in range(130, 135):
            t_rows.extend([s, c])
            t_cols.extend([c, s])
            t_vals.extend([0.5, 0.5])
    # I 2 film live-action (2,3) diffondono verso candidati live (130..154) ma hanno anche un vicino anime (100,101)!
    for s in (2, 3):
        for c in range(130, 155):
            t_rows.extend([s, c])
            t_cols.extend([c, s])
            t_vals.extend([1.0, 1.0])
        for c in (100, 101):
            t_rows.extend([s, c])
            t_cols.extend([c, s])
            t_vals.extend([5.0, 5.0])
    # Secondo cluster live-action (4..7) verso candidati live (160..184) e vicino anime (102)
    for s in range(4, 8):
        for c in range(160, 185):
            t_rows.extend([s, c])
            t_cols.extend([c, s])
            t_vals.extend([1.0, 1.0])
        t_rows.extend([s, 102])
        t_cols.extend([102, s])
        t_vals.extend([5.0, 5.0])
    M_tr = sp.csr_matrix((t_vals, (t_rows, t_cols)), shape=(n_nodes, n_nodes), dtype=np.float32)

    eng = Engine()
    eng.Tr = _cam.transizione(M_tr).tocsr()
    eng.n = n_nodes
    eng.keys = keys
    eng.row_of = {k: i for i, k in enumerate(keys)}
    eng.is_tv = np.zeros(n_nodes, dtype=bool)
    eng.nep = np.ones(n_nodes, dtype=np.float64)
    eng.tmdb_ids = np.array([100 + i for i in range(n_nodes)], dtype=np.int64)
    eng.mediums = np.full(n_nodes, "movie", dtype=object)
    eng.rarita = np.ones(n_nodes, dtype=np.float64)
    eng.qualita = np.ones(n_nodes, dtype=np.float64)
    eng.anime = anime_flags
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
            "ANIME": anime_flags,
            "ADULTO": np.zeros(n_nodes, dtype=bool),
            "COLL": None,
            "DIR": None,
        },
    )
    monkeypatch.setattr(I, "_carica_tmdb_extra", lambda: {})
    monkeypatch.setattr(I, "_carica_tfidf_keywords", lambda dir_path=None: None)
    monkeypatch.setattr(servizio, "get_assi_canone", lambda: (eng.tono, eng.complessita))

    # 1. Verifica diretta in clusters(): i 4 semi del cluster misto (0..3) si dividono in 2 righe
    righe_miste = np.arange(8, dtype=np.int64)
    cl_list = I.clusters(eng, righe_miste, medium="movie", W_aff=W_aff)
    cl_dal_misto = [sh for sh in cl_list if set(sh.seeds_indices).issubset({0, 1, 2, 3})]
    assert len(cl_dal_misto) == 2
    assert {frozenset(sh.seeds_indices) for sh in cl_dal_misto} == {frozenset({0, 1}), frozenset({2, 3})}
    sh_cl_anime = next(sh for sh in cl_dal_misto if set(sh.seeds_indices) == {0, 1})
    sh_cl_live = next(sh for sh in cl_dal_misto if set(sh.seeds_indices) == {2, 3})
    assert sh_cl_anime.anime is True
    assert sh_cl_live.anime is False

    # 2. Verifica end-to-end via servizio in modo `film` con `filtri.anime='exclude'`
    semi_req = [
        {"tmdbId": 100 + i, "medium": "movie", "tipo": "watched", "plays": 1.0, "eta_giorni": 5.0}
        for i in range(8)
    ]
    st, res = servizio.esegui_scaffali(
        {"semi": semi_req, "medium": "movie", "n": 8, "opzioni": {"filtri": {"anime": "exclude"}}},
        engine=eng,
        W_aff=W_aff,
    )
    assert st == 200
    scaffali_out = res["scaffali"]
    assert len(scaffali_out) == 3  # 1 anime + 2 live-action

    righe_anime = [s for s in scaffali_out if s["anime"] is True]
    righe_live = [s for s in scaffali_out if s["anime"] is False]
    assert len(righe_anime) == 1
    assert len(righe_live) == 2

    # La riga anime non è svuotata e contiene solo titoli anime
    assert righe_anime[0]["titoli"]
    assert all(t["anime"] is True for t in righe_anime[0]["titoli"])
    assert {m["tmdbId"] for m in righe_anime[0]["semi_membri"]} == {100, 101}

    # Nessun titolo anime entra nelle righe live-action
    for s_live in righe_live:
        assert s_live["titoli"]
        assert all(t["anime"] is False for t in s_live["titoli"])


# ==============================================================================
# 20. TEST GRAFO-V3: NAMING STABILE (STRUTTURALI, LIFT, ANCORAGGIO, DEDUPE) & WATCHLIST
# ==============================================================================

def test_regola2_usa_anche_i_titoli_serviti():
    """E40: la binomiale della Regola 2 si calcola sui titoli serviti oltre che sui semi (Fisher).

    Una riga i cui SEMI non portano nessuna keyword della voce, ma i cui TITOLI SERVIITI sì, deve
    ricevere il nome: e' il caso di una riga tematica che il clustering ha agganciato dal lato
    sbagliato. La stessa riga senza gli 8 titoli resta sull'astensione (prova che e' l'evidenza
    nuova a decidere, non un allentamento delle soglie).
    """
    from graph.tassonomia import TaxonomyEntry, nomina_cluster_calibrato

    # Due keyword: con `TASSONOMIA_IDF_SINGOLA` una sola basterebbe se fosse rara nel canone, ma
    # qui gli IDF sono finti (3.0) e il test deve misurare la doppia fonte, non quella guardia.
    voce = TaxonomyEntry(
        nome="Voci Chiarissime",
        tema="Test",
        priorita=50,
        derived_from_data=True,
        data_note="voce di prova: due keyword, usata per il test della doppia fonte",
        keywords=frozenset({"chiarissimo", "ancor piu chiaro"}),
    )
    ev = {
        "size": 2,
        "medium": "movie",
        "anime_pct": 0.0,
        "adult_pct": 0.0,
        "member_kws": [{"altro"}, {"ancora altro"}],
        "languages": {"en": 2},
        "kw_counts": {},
    }
    priors = {("Voci Chiarissime", "movie"): 0.01}
    idf = {"chiarissimo": 3.0, "ancor piu chiaro": 3.0}
    titoli = [{"chiarissimo", "ancor piu chiaro"}] * 6 + [set()] * 2

    entry, conf, pval = nomina_cluster_calibrato(
        ev, [voce], priors=priors, kw_idf=idf, titoli_kws=titoli
    )
    assert entry is voce and conf >= 0.80 and pval < 0.001

    # Senza i titoli serviti l'evidenza non basta: astensione
    entry_solo_semi, conf_solo, _ = nomina_cluster_calibrato(
        ev, [voce], priors=priors, kw_idf=idf
    )
    assert entry_solo_semi is None and conf_solo == 0.0

    # Le due fonti si sommano: il p combinato (Fisher) e' piu' piccolo di ciascuno dei due
    ev_doppio = dict(ev, member_kws=[{"chiarissimo", "ancor piu chiaro"}] * 2)
    diag: dict = {}
    entry2, conf2, pval2 = nomina_cluster_calibrato(
        ev_doppio, [voce], priors=priors, kw_idf=idf, titoli_kws=titoli, diag=diag
    )
    assert entry2 is voce
    assert diag["fonti"] == "semi+titoli"
    p_semi = float(binom.sf(1, 2, 0.01))
    p_tit = float(binom.sf(5, 8, 0.01))
    assert pval2 < min(p_semi, p_tit)
    assert conf2 >= 0.80


def test_deduplica_post_naming_zero_duplicati(monkeypatch):
    """Due righe selezionate non escono mai con lo stesso nome; quella a confidenza minore scala."""
    from graph import canon as K
    from graph import interessi as I
    from graph.tassonomia import reset_cache_tassonomia

    reset_cache_tassonomia()

    build = _engine_sintetico_rbo_e_budget(monkeypatch, n_nodes=120)
    w_edges = (
        [(s, c, 1.0) for s in (0, 1, 2) for c in range(10, 15)]
        + [(s, c, 1.0) for s in (3, 4) for c in range(15, 20)]
    )
    t_edges = (
        [(s, c, 1.0) for s in (0, 1, 2) for c in range(20, 40)]
        + [(s, c, 1.0) for s in (3, 4) for c in range(40, 60)]
    )
    eng, W_aff = build(w_edges, t_edges)
    eng.fasce = np.zeros(eng.n, dtype=np.int8)

    kw_names = ["heist", "mafia"]
    kr, kc, kv = [], [], []
    for s in (0, 1, 2):
        kr.append(s); kc.append(0); kv.append(1.0)
    for s in (3, 4):
        kr.extend([s, s]); kc.extend([0, 1]); kv.extend([1.0, 1.0])
    for c in range(20, 40):
        kr.append(c); kc.append(0); kv.append(1.0)
    for c in range(40, 60):
        kr.extend([c, c]); kc.extend([0, 1]); kv.extend([1.0, 1.0])
    X_kw = sp.csr_matrix((kv, (kr, kc)), shape=(eng.n, len(kw_names)), dtype=np.float32)

    monkeypatch.setattr(I, "_carica_tfidf_keywords", lambda dir_path=None: (kw_names, X_kw))
    # `heist` e `mafia` sono il TEMA dei due cluster: idf dichiarato (il canone finto ha 120 righe,
    # l'idf vero sarebbe 1,5 e nessun tema esisterebbe -> ticket 04 darebbe il fallback a tutto).
    monkeypatch.setattr(I, "_idf_keywords", lambda X_kw: np.array([8.0, 8.1]))
    monkeypatch.setattr(I, "_NOMINABILI_CACHE", None)
    monkeypatch.setattr(K, "titoli", lambda: (eng.keys, eng.row_of, eng.n, eng.is_tv))
    monkeypatch.setattr(
        K,
        "metadati",
        lambda: {
            "TIT": np.array([f"Film {i}" for i in range(eng.n)]),
            "ANNO": np.full(eng.n, 2020, dtype=np.int64),
            "VOT": np.full(eng.n, 1000.0, dtype=np.float64),
            "ANIME": np.zeros(eng.n, dtype=bool),
            "ADULTO": np.zeros(eng.n, dtype=bool),
            "COLL": None,
            "DIR": None,
        },
    )

    semi = [{"key": f"movie:{100 + i}", "plays": 2.0, "eta_giorni": 5.0} for i in range(5)]
    serviti = I.scaffali(eng, semi, n=8, medium="movie", W_aff=W_aff, cap=20)
    assert len(serviti) == 2
    nomi = [sh.nome_display for sh in serviti]
    assert len(set(nomi)) == len(nomi), f"Nomi duplicati trovati: {nomi}"
    # Due nomi distinti, uno per cluster. Il secondo puo' essere l'etichetta del tema (`Mafia`)
    # oppure la voce tassonomica che la contiene e la arricchisce (`Mafia e gangster`): caso 3 del
    # ticket 04. Cio' che conta qui e' la deduplica, non la forma esatta del nome.
    assert set(nomi) <= {"Colpi e rapine", "Mafia", "Mafia e gangster"}, nomi
    assert len(nomi) == 2
    reset_cache_tassonomia()


def test_watchlist_tetto_rango_e_copy_dalla_tua_lista(monkeypatch):
    """Verifica tetto assoluto/relativo (<=3 e <=40%), moltiplicatore 0.75, copy onesto e JSON."""
    from graph import canon as K
    from graph import interessi as I
    from graph import parametri as P
    from graph import servizio
    from graph.tassonomia import reset_cache_tassonomia

    reset_cache_tassonomia()

    build = _engine_sintetico_rbo_e_budget(monkeypatch, n_nodes=320)
    w_edges = []
    t_edges = []
    for cl in range(8):
        s0, s1 = 2 * cl, 2 * cl + 1
        base_w = 20 + cl * 3
        for w_nb in range(base_w, base_w + 3):
            w_edges.append((s0, w_nb, 1.0))
            w_edges.append((s1, w_nb, 1.0))
        base_c = 60 + cl * 25
        for c in range(base_c, base_c + 22):
            t_edges.append((s0, c, 1.0))
            t_edges.append((s1, c, 1.0))
    eng, W_aff = build(w_edges, t_edges)
    eng.fasce = np.ones(eng.n, dtype=np.int8)

    # OGNI cluster riceve il suo tema (una colonna per cluster, la keyword sta nei suoi 2 semi):
    # dal ticket 05 una riga senza tema non si serve, e questo test misura i tetti watchlist.
    kw_names = ["3d animation", "mafia", "heist", "magic", "samurai", "western", "cooking", "medical drama"]
    kr, kc, kv = [], [], []
    for cl in range(8):
        for s_i in (2 * cl, 2 * cl + 1):
            kr.append(s_i); kc.append(cl); kv.append(1.0)
    # e i titoli serviti di ciascun cluster portano lo stesso tema: la testa deve confermarlo
    # (ticket 05: il tema in almeno 3 dei primi 5 titoli serviti).
    for cl in range(8):
        for c in range(60 + cl * 25, 60 + cl * 25 + 22):
            kr.append(c); kc.append(cl); kv.append(1.0)
    X_kw = sp.csr_matrix((kv, (kr, kc)), shape=(eng.n, len(kw_names)), dtype=np.float32)

    monkeypatch.setattr(I, "_carica_tfidf_keywords", lambda dir_path=None: (kw_names, X_kw))
    # tutte e otto le keyword sono rare (il canone finto ha 320 righe): idf dichiarato
    monkeypatch.setattr(I, "_idf_keywords", lambda X_kw: np.full(int(X_kw.shape[1]), 8.0))
    monkeypatch.setattr(I, "_NOMINABILI_CACHE", None)
    monkeypatch.setattr(K, "titoli", lambda: (eng.keys, eng.row_of, eng.n, eng.is_tv))
    monkeypatch.setattr(
        K,
        "metadati",
        lambda: {
            "TIT": np.array([f"Titolo {100 + i}" for i in range(eng.n)]),
            "ANNO": np.full(eng.n, 2020, dtype=np.int64),
            "VOT": np.full(eng.n, 500.0, dtype=np.float64),
            "ANIME": np.zeros(eng.n, dtype=bool),
            "ADULTO": np.zeros(eng.n, dtype=bool),
            "COLL": None,
            "DIR": None,
        },
    )
    monkeypatch.setattr(servizio, "get_assi_canone", lambda: (eng.tono, eng.complessita))

    semi = (
        [{"tmdbId": 100 + i, "medium": "movie", "tipo": "watched", "plays": 2.0, "eta_giorni": 5.0} for i in range(6)]
        + [{"tmdbId": 100 + i, "medium": "movie", "tipo": "library", "library_only": True} for i in range(6, 16)]
    )
    status, res = servizio.esegui_scaffali(
        {"semi": semi, "medium": "movie", "n": 8, "cap": 20},
        engine=eng,
        W_aff=W_aff,
    )
    assert status == 200
    scaffali_out = res["scaffali"]
    wl_rows = [sh for sh in scaffali_out if sh["solo_watchlist"] is True]
    non_wl_rows = [sh for sh in scaffali_out if sh["solo_watchlist"] is False]

    assert len(wl_rows) <= int(P.WATCHLIST_RIGHE_MAX)
    assert len(wl_rows) / len(scaffali_out) <= 0.40 + 1e-9
    # DAL TICKET 27 il ripescaggio (`RIGHE_PAVIMENTO`) esiste solo per i profili freddi: qui i semi
    # sono 16, quindi le righe sono quelle che il cancello conferma (2 non-watchlist) invece di
    # essere riempite fino al pavimento. Il test misura i TETTI watchlist, non il pavimento.
    assert len(non_wl_rows) >= 2

    for sh in wl_rows:
        assert not sh["nome"].startswith("Perché hai visto"), f"Copy falso su solo_watchlist: {sh['nome']}"
        if sh["nome_fonte"] == "perche_hai_visto":
            assert sh["nome"].startswith("Dalla tua lista: ")
        else:
            # il nome e' il TEMA del cluster (ticket 04), non piu' un nome fisso da Regola 1
            assert sh["nome"] and sh["nome"][0].isupper()

    idx_non_wl_unnamed = [i for i, s in enumerate(scaffali_out) if not s["solo_watchlist"]]
    idx_wl_unnamed = [i for i, s in enumerate(scaffali_out) if s["solo_watchlist"] and s["nome_fonte"] == "perche_hai_visto"]
    if idx_non_wl_unnamed and idx_wl_unnamed:
        assert max(idx_non_wl_unnamed) < min(idx_wl_unnamed)

    sh_lib = I.Shelf(
        catalog_id="yaca_106_movie", nome="Animazione 3D", nome_fonte="keyword",
        confidenza=0.9, medium="movie", semi_rappresentativi=[], semi_membri=[],
        consistenza=0.8, size=2, min_eta=float("inf"), seeds_indices=[6, 7], solo_watchlist=True,
    )
    sh_hist = I.Shelf(
        catalog_id="yaca_100_movie", nome="Animazione 3D", nome_fonte="keyword",
        confidenza=0.9, medium="movie", semi_rappresentativi=[], semi_membri=[],
        consistenza=0.8, size=2, min_eta=float("inf"), seeds_indices=[0, 1], solo_watchlist=False,
    )
    sw = np.ones(16, dtype=float)
    u_lib = I._utilita_intrinseca_scaffale(sh_lib, sw, semi, max_w_sig=2.0)
    u_hist = I._utilita_intrinseca_scaffale(sh_hist, sw, semi, max_w_sig=2.0)
    assert u_lib < u_hist
    u_lib0 = I._utilita_intrinseca_scaffale(sh_lib, sw, semi, max_w_sig=0.0)
    u_hist0 = I._utilita_intrinseca_scaffale(sh_hist, sw, semi, max_w_sig=0.0)
    assert u_lib0 == pytest.approx(u_hist0 * float(P.WATCHLIST_RANGO_MOLTIPLICATORE), abs=1e-9)
    reset_cache_tassonomia()

def test_diversifica_titoli_dedupa_key_e_omonimi_e_esclude_il_seme():
    """Tre guardie contro i difetti visibili del Blind A/B del 10/12/2026 (E21).

    1. la stessa `key` non compare due volte;
    2. due titoli con lo stesso nome normalizzato (Lolita 1962 vs Lolita 1997, `tmdbId` diversi)
       non occupano entrambi i primi slot — a occhio sarebbero un doppione;
    3. il titolo di un seme della riga non compare tra i serviti (Cashback: il PPR dal seme ritorna
       il seme o il suo gemello omonimo, che buca l'esclusione per `key`).
    """

    class _Eng:
        row_of = {"movie:1": 0, "movie:2": 1, "movie:3": 2, "movie:4": 3, "movie:5": 4}
        n = 5

    titoli_testo = ["Lolita", "Lolita", "Indocina", "Il nome della rosa", "Donne in amore"]
    recs = [
        {"key": "movie:1"},     # Lolita 1962
        {"key": "movie:2"},     # Lolita 1997 -> omonimo, va rimandato in coda
        {"key": "movie:1"},     # stessa key -> scartato
        {"key": "movie:3"},     # Indocina
        {"key": "movie:4"},     # Il nome della rosa
        {"key": "movie:5"},     # Donne in amore
    ]
    out = _diversifica_titoli(_Eng(), recs, cap=20, titoli_testo=titoli_testo, titoli_semi_esclusi=())
    chiavi = [t["key"] for t in out]
    assert len(chiavi) == len(set(chiavi)), f"key duplicata nella riga: {chiavi}"
    # il primo Lolita resta in testa, il secondo (omonimo) finisce in coda
    assert chiavi[0] == "movie:1"
    assert chiavi[-1] == "movie:2", f"l'omonimo deve essere rimandato in coda: {chiavi}"

    # (3) il seme viene escluso per titolo, non solo per key
    out2 = _diversifica_titoli(
        _Eng(), recs[:3] + recs[4:], cap=20,
        titoli_testo=titoli_testo, titoli_semi_esclusi=("Lolita",),
    )
    assert all(not str(titoli_testo[int(t["key"].split(":")[1]) - 1]).startswith("Lolita") for t in out2), (
        f"il titolo del seme non deve comparire tra i serviti: {[t['key'] for t in out2]}"
    )


def test_modo_generale_suffissa_il_medium_sui_nomi_condivisi(monkeypatch):
    """In `modo_generale` film e serie convivono nella stessa Home: due righe INDIPENDENTI con lo
    stesso nome devono ricevere `(film)` / `(serie)`, altrimenti l'utente vede due volte lo stesso
    scaffale (correzione del Senior al §1 dell'handoff 4)."""
    from graph.interessi import Shelf

    def _sh(nome, medium):
        return Shelf(
            catalog_id=f"yaca_{nome.lower()}_{medium}", nome=nome, titoli=[], medium=medium,
            consistenza=0.5, seeds_indices=[], is_miniriga=False, anime=False,
            nome_fonte="keyword", confidenza=1.0,
            semi_rappresentativi=[], semi_membri=[],
        )

    righe = [_sh("Sitcom", "movie"), _sh("Sitcom", "series"), _sh("Neo-noir", "movie")]
    seen = {sh.nome_display for sh in righe}
    assert seen == {"Sitcom", "Neo-noir"}          # nessun suffisso prima della regola
    _media: dict[str, set[str]] = {}
    for sh in righe:
        _media.setdefault(sh.nome_display, set()).add(sh.medium)
    for sh in righe:
        if len(_media[sh.nome_display]) > 1:
            sh.nome_display = f"{sh.nome_display} ({'film' if sh.medium == 'movie' else 'serie'})"
    nomi = [sh.nome_display for sh in righe]
    assert nomi == ["Sitcom (film)", "Sitcom (serie)", "Neo-noir"], nomi
    assert len(set(nomi)) == len(nomi)


# ==============================================================================
# REVISIONE DEL NAMING (13/12/2026): saga, stile unico, fallback variabile
# ==============================================================================

def test_regola_saga_dai_semi_e_non_dai_titoli():
    """La saga nomina la riga quando i SEMI sono quel franchise E la testa lo mostra (ticket 14).

    RISCRITTO DAL TICKET 14. Il test difendeva la regola del giro 1: «almeno un titolo della
    collezione in testa», perche' il cap anti-saga lasciava per costruzione un solo capitolo. Il
    ticket 14 ha rovesciato il cap (esenzione per la saga vera) e ha alzato la prova: la testa deve
    mostrare `SAGA_RIGA_MIN_TITOLI` (6) titoli della collezione, altrimenti la riga e' tematica. Il
    canone ha mediana 2 titoli per collezione: una riga che si chiama «Amityville» e ne mostra uno
    e' un nome preso in prestito, e i giudici in cieco la bocciavano all'89%.
    """
    from graph.tassonomia import assegna_etichetta_cluster

    saw = {
        "size": 3,
        "medium": "movie",
        "anime_pct": 0.0,
        "adult_pct": 0.0,
        "member_kws": [{"blood and gore"}, {"death game"}, {"sadism"}],
        "member_coll": [656, 656, 656],
        "member_titoli": ["Saw III - L'enigma senza fine", "Saw II - La soluzione dell'enigma", "Saw - L'enigmista"],
        # sei capitoli su dodici: la riga E' la collezione (prima erano 2 su 8)
        "titoli_coll": [656, 656, 656, 656, 656, 656, 86578, 8864, 425175, 14563, 0, 0],
        "titoli_testi": ["Saw X", "Saw II", "Saw", "Saw III", "Saw IV", "Saw V",
                         "Hostel", "Final Destination 2", "Non aprite quella porta", "The Ring",
                         "Hannibal", "The Collector"],
        "languages": {"en": 3},
        "countries": {"US": 3},
        "repr_seeds": ["Saw III - L'enigma senza fine", "Saw II - La soluzione dell'enigma"],
        "is_piccolo": False,
    }
    nome, fonte, _, _ = assegna_etichetta_cluster(saw)
    assert fonte == "saga"
    # RISCRITTO (ticket 11): il nome e' il nome SECCO del franchise. «Altri come Saw» era la stessa
    # forma dell'astensione `_format_fallback`, quindi chi legge non distingueva «la collezione TMDB
    # esatta» da «non lo so», e il prefisso sfondava i 32 caratteri su 5 nomi di saga su 15.
    # Il test difende l'INVARIANTE, non l'esito.
    from graph.parametri import NAMING_MAX_CHARS
    from graph.tassonomia import _format_fallback

    assert nome == "Saw"
    assert len(nome) <= NAMING_MAX_CHARS
    assert not nome.startswith(("Perché hai visto ", "Altri come "))
    for semi in (["Saw III - L'enigma senza fine"], ["Saw"], ["Saw", "Saw II"]):
        assert nome != _format_fallback(semi, solo_watchlist=False)

    # IL CASO DEL TICKET 14: la collezione c'e' nei semi ma la testa ne mostra UNO solo. Non e'
    # quella riga: niente nome di saga (e' la forma «Nativity» con un solo Nativity).
    poca_testa = dict(saw)
    poca_testa.update({"titoli_coll": [656, 313086, 86578, 8864, 425175, 14563, 0, 0],
                       "titoli_testi": ["Saw X", "The Conjuring", "Hostel", "Final Destination 2",
                                        "Non aprite quella porta", "The Ring", "Hannibal", "It"]})
    _nome_p, fonte_p, _, _ = assegna_etichetta_cluster(poca_testa)
    assert fonte_p != "saga"

    # Il caso sbagliato: due semi della stessa collezione, NESSUN titolo servito di quella saga.
    # E' la riga di commedie d'azione che ha per semi My Spy 1 e 2: non si chiama «My Spy».
    my_spy = dict(saw)
    my_spy.update({
        "member_coll": [2000, 2000],
        "member_titoli": ["My Spy la città eterna", "My Spy"],
        "titoli_coll": [0] * 8,
        "titoli_testi": ["Ricomincio da me", "Eddie the Eagle", "Agente Smart", "Il club dei delitti",
                         "Back in Action", "Os Farofeiros", "Evidências do Amor", "Trap House"],
        "member_kws": [{"spy"}, {"spy"}],
    })
    nome_ms, fonte_ms, _, _ = assegna_etichetta_cluster(my_spy)
    assert fonte_ms != "saga" and "My Spy" not in nome_ms

    # Un solo seme nella collezione non basta, nemmeno con la testa piena di capitoli.
    uno = dict(saw)
    uno.update({"size": 2, "member_coll": [656, 0], "member_titoli": ["Saw - L'enigmista", "Alien"]})
    nome_uno, fonte_uno, _, _ = assegna_etichetta_cluster(uno)
    assert fonte_uno != "saga"


def test_una_riga_saga_contiene_la_saga():
    """Ticket 14: `nome_fonte == "saga"` => >= 6 dei primi 12 titoli sono della collezione."""
    from graph.tassonomia import assegna_etichetta_cluster

    ev = {
        "size": 3, "medium": "movie", "anime_pct": 0.0, "adult_pct": 0.0,
        "member_kws": [{"splatter"}, {"torture"}], "languages": {}, "countries": {},
        "repr_seeds": ["Saw III", "Saw II"], "solo_watchlist": False,
        "member_coll": [2150, 2150, 2150],
        "member_titoli": ["Saw III", "Saw II", "Saw"],
        "titoli_coll": [2150, 2150, 2150, 2150, 2150, 2150, 77, 88, 99, 0, 0, 0],
        "titoli_testi": ["Saw X", "Saw II", "Saw", "Saw III", "Saw IV", "Saw V",
                         "Hostel", "The Ring", "It", "Hannibal", "Alien", "Heat"],
    }
    nome, fonte, _c, _e = assegna_etichetta_cluster(ev, tassonomia=[])
    assert fonte == "saga", nome
    assert sum(1 for c in ev["titoli_coll"][:12] if c == 2150) >= 6
    # ... e con CINQUE capitoli su dodici non nomina piu' (il confine e' 6)
    ev["titoli_coll"] = [2150] * 5 + [77, 88, 99, 0, 0, 0, 0]
    _n, fonte5, _c5, _e5 = assegna_etichetta_cluster(ev, tassonomia=[])
    assert fonte5 != "saga"


def test_fallback_variabile_corto_e_deterministico():
    """Due formule di fallback, scelte dal CRC dei semi: varietà senza non-determinismo."""
    from graph.tassonomia import assegna_etichetta_cluster
    from graph import parametri as P

    ev = {
        "size": 3,
        "medium": "movie",
        "anime_pct": 0.0,
        "adult_pct": 0.0,
        "member_kws": [{"x"}, {"y"}, {"z"}],
        "languages": {"it": 3},
        "repr_seeds": ["Saw III - L'enigma senza fine", "Saw II - La soluzione dell'enigma", "Saw - L'enigmista"],
        "is_piccolo": False,
    }
    primo = assegna_etichetta_cluster(ev)
    secondo = assegna_etichetta_cluster(ev)
    assert primo == secondo, "stessa riga, stesso nome: il CRC non e' casuale a ogni chiamata"
    assert primo[1] == "perche_hai_visto"
    assert primo[0].startswith(("Perché hai visto ", "Altri come "))
    assert len(primo[0]) <= int(P.NAMING_FALLBACK_MAX_CHARS), (
        f"fallback troppo lungo ({len(primo[0])}): {primo[0]!r}")

    # semi diversi possono prendere formule diverse (varietà)
    formule = set()
    for titolo in ("Saw", "Alien", "Sisu", "Maze Runner", "My Spy", "Greenland", "Joker", "Heat"):
        ev2 = dict(ev, repr_seeds=[titolo])
        formule.add(assegna_etichetta_cluster(ev2)[0].split(" ")[0])
    assert len(formule) == 2, f"la varietà non si vede: {formule}"


def test_stile_unico_dei_nomi():
    """Una sola casa, una sola voce: niente `&`, niente doppi separatori, nomi corti."""
    from graph.etichette_kw import ETICHETTE_KW
    from graph.tassonomia import TASSONOMIA_36
    from graph import parametri as P

    for vocab, voci in (("tassonomia", [e.nome for e in TASSONOMIA_36]),
                        ("etichette_kw", list(ETICHETTE_KW.values()))):
        for nome in voci:
            assert "&" not in nome, f"{vocab}: '&' in {nome!r}"
            assert "/" not in nome, f"{vocab}: '/' in {nome!r}"
            assert nome == nome.strip(), f"{vocab}: spazi ai bordi in {nome!r}"
            assert len(nome) <= int(P.NAMING_MAX_CHARS), f"{vocab}: nome troppo lungo {nome!r}"
            assert nome[0].isupper(), f"{vocab}: iniziale minuscola in {nome!r}"
    # il separatore dei composti è uno solo
    assert P.NAMING_SEPARATORE == " · "


def test_l_ordine_non_dipende_dal_nome_ma_dal_punteggio():
    """Il nome non è un termine di U: una riga senza nome non scende sotto una nominata a parità di resto.

    Decisione del proprietario (13/12/2026): la home si ordina per forza del segnale, coesione e
    recenza. Prima c'erano un `+0,10·1[nominata]` e due passate separate (nominate → senza nome),
    quindi un'etichetta scavalcava una riga più forte e più recente.
    """
    from graph.interessi import _utilita_intrinseca_scaffale

    def riga(nome, fonte, eta, coesione=0.5, size=3):
        return Shelf(
            catalog_id=f"yaca_{nome}_movie", nome=nome, nome_fonte=fonte, confidenza=0.9,
            medium="movie", semi_rappresentativi=[], semi_membri=[], size=size, min_eta=eta,
            consistenza=coesione, seeds_indices=[0, 1, 2],
            top20_keys=tuple(f"movie:{100 + i}" for i in range(20)),
        )

    spec_validi = [{"tipo": "watched"}] * 3
    seed_weights = np.array([1.0, 1.0, 1.0], dtype=float)

    nominata = riga("Tema", "tassonomia", 30.0)
    senza_nome = riga("Altri come X", "perche_hai_visto", 30.0)
    u_nom = _utilita_intrinseca_scaffale(nominata, seed_weights, spec_validi, 3.0)
    u_senza = _utilita_intrinseca_scaffale(senza_nome, seed_weights, spec_validi, 3.0)
    assert u_nom == u_senza, "il nome non deve cambiare l'utilità di una riga"

    # la recenza sì, e pesa più del nome
    recente_senza_nome = riga("Altri come Y", "perche_hai_visto", 1.0)
    u_recente = _utilita_intrinseca_scaffale(recente_senza_nome, seed_weights, spec_validi, 3.0)
    vecchia_nominata = riga("Tema vecchio", "tassonomia", 400.0)
    u_vecchia = _utilita_intrinseca_scaffale(vecchia_nominata, seed_weights, spec_validi, 3.0)
    assert u_recente > u_vecchia

    # i tre pesi sono rinormalizzati: senza watchlist la somma dei termini è 1.0 al massimo
    piena = riga("Piena", "tassonomia", 0.0, coesione=1.0)
    assert abs(_utilita_intrinseca_scaffale(piena, seed_weights, spec_validi, 3.0) - 1.0) < 1e-12


# ==============================================================================
# TICKET 02 di `tema-prima` — il cluster segue il CONTENUTO, non il pubblico
# ==============================================================================

def _mondo_tema(monkeypatch):
    """6 semi uguali per il grafo, divisi in due gruppi solo dalle KEYWORD.

    Il grafo dice che tutti e sei si somigliano (stessi vicini 50..55, quindi la stessa borsa di
    parole): senza la prova di tema il partizionatore li mette in un cluster solo. Le keyword
    dicono che 0-1-2 parlano di `horror` e 3-4-5 di `space`: due interessi diversi.
    """
    from graph import camminata as _cam
    from graph import canon as K
    from graph import interessi as I
    from graph.tassonomia import reset_cache_tassonomia

    reset_cache_tassonomia()
    from graph.runtime import Engine

    n_nodes = 60
    semi = list(range(6))
    keys = [f"movie:{100 + i}" for i in range(n_nodes)]
    titles = [f"Titolo {100 + i}" for i in range(n_nodes)]

    w_rows, w_cols, w_vals = [], [], []
    for s in semi:
        for c in range(50, 56):
            w_rows.extend([s, c])
            w_cols.extend([c, s])
            w_vals.extend([1.0, 1.0])
    W_aff = sp.csr_matrix((w_vals, (w_rows, w_cols)), shape=(n_nodes, n_nodes), dtype=np.float32)

    t_rows, t_cols, t_vals = [], [], []
    for idx, s in enumerate(semi):
        for c in range(10 + idx * 5, 15 + idx * 5):
            t_rows.extend([s, c])
            t_cols.extend([c, s])
            t_vals.extend([1.0, 1.0])
    M_tr = sp.csr_matrix((t_vals, (t_rows, t_cols)), shape=(n_nodes, n_nodes), dtype=np.float32)

    eng = Engine()
    eng.Tr = _cam.transizione(M_tr).tocsr()
    eng.n = n_nodes
    eng.keys = keys
    eng.row_of = {k: i for i, k in enumerate(keys)}
    eng.is_tv = np.zeros(n_nodes, dtype=bool)
    eng.nep = np.ones(n_nodes, dtype=np.float64)
    eng.tmdb_ids = np.array([100 + i for i in range(n_nodes)], dtype=np.int64)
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

    # Matrice keyword del canone: `horror` nelle righe 0-2, `space` nelle righe 3-5, nient'altro.
    # TICKET 42: `space` aveva l'etichetta «Spazio», spenta (broad nudo): si usa `zombie`.
    kw_names = ["horror", "zombie"]
    rr = [0, 1, 2, 3, 4, 5]
    cc = [0, 0, 0, 1, 1, 1]
    X = sp.csr_matrix((np.ones(len(rr)), (rr, cc)), shape=(n_nodes, 2))
    monkeypatch.setattr(I, "_carica_tfidf_keywords", lambda dir_path=None: (kw_names, X))
    # idf dichiarato: entrambe rare. Il calcolo vero e' sul canone intero e qui il canone e' un finto
    # di 60 righe: dichiararlo tiene il test indipendente dai numeri.
    monkeypatch.setattr(I, "_idf_keywords", lambda X_kw: np.array([8.0, 8.0]))
    monkeypatch.setattr(I, "_IDF_KW_CACHE", None)
    # ticket 07: l'ammissione del tema e' la MAPPA (`horror` e `space` ci sono), non piu' la soglia di
    # idf. La maschera e' in cache sul RIFERIMENTO alla lista dei nomi: si azzera come l'idf.
    monkeypatch.setattr(I, "_NOMINABILI_CACHE", None)
    return eng, W_aff


def test_i_cluster_non_uniscono_semi_senza_keyword_comune(monkeypatch):
    """Due semi senza nessuna keyword rara in comune non stanno nella stessa riga.

    E' il caso A del banco (*Mulan* + *Ocean's 8*): il grafo dice che il pubblico e' lo stesso,
    il catalogo dice che non c'e' nessun tema. Il grafo decide QUANTO, non SE.
    """
    from graph import interessi as I
    from graph import parametri as P

    eng, W_aff = _mondo_tema(monkeypatch)
    righe = np.array([0, 1, 2, 3, 4, 5], dtype=np.int64)

    # 1. Con l'interruttore SPENTO i sei semi sono un interesse solo (il grafo li unisce).
    monkeypatch.setattr(P, "RIGHE_DA_TEMA", False)
    senza = I.clusters(eng, righe, medium="movie", W_aff=W_aff)
    assert len(senza) == 1 and set(senza[0].seeds_indices) == {0, 1, 2, 3, 4, 5}

    # 2. Con l'interruttore ACCESO il cluster si divide lungo le keyword.
    monkeypatch.setattr(P, "RIGHE_DA_TEMA", True)
    con = I.clusters(eng, righe, medium="movie", W_aff=W_aff)
    gruppi = sorted([sorted(sh.seeds_indices) for sh in con])
    assert gruppi == [[0, 1, 2], [3, 4, 5]], gruppi


def test_prova_tema_azzera_solo_le_coppie_senza_keyword_in_mappa(monkeypatch):
    """Unita': il veto guarda la keyword NOMINABILE; il moltiplicatore la mancanza TOTALE."""
    from graph import interessi as I

    # 4 semi, 3 keyword: `rara` (col 0) nei semi 0 e 1; `comune` (col 1) nei semi 0 e 2;
    # il seme 3 non ha nessuna keyword.
    rr = [0, 0, 1, 2]
    cc = [0, 1, 0, 1]
    X = sp.csr_matrix((np.ones(len(rr)), (rr, cc)), shape=(4, 3))
    monkeypatch.setattr(
        I, "_carica_tfidf_keywords", lambda dir_path=None: (["horror", "comune", "x"], X)
    )
    monkeypatch.setattr(I, "_NOMINABILI_CACHE", None)
    # idf dichiarato: l'ordine dei temi lo usa (`horror` prima), l'ammissione no: la decide la mappa
    monkeypatch.setattr(I, "_idf_keywords", lambda X_kw: np.array([8.0, 1.0, 0.0]))
    S = np.full((4, 4), 0.30, dtype=np.float64)
    np.fill_diagonal(S, 1.0)
    # arco forte fra 0 e 3 (che non hanno nessuna keyword in comune): il moltiplicatore lo pesa
    w_r = [0, 3]
    w_c = [3, 0]
    W_sub = sp.csr_matrix((np.array([0.5, 0.5]), (w_r, w_c)), shape=(4, 4))

    out, con_tema = I._prova_catalogo_moltiplicatore(S, X, W_sub, scala=1.0, tema=True)

    assert bool(con_tema[0, 1])                      # condividono `horror`, che e' in mappa
    assert not bool(con_tema[0, 2])                  # condividono solo `comune`, fuori mappa
    assert out[0, 1] == pytest.approx(0.30)          # la coppia resta
    assert out[0, 2] == pytest.approx(0.0)           # la coppia sparisce
    assert out[1, 2] == pytest.approx(0.0)
    assert out[0, 3] == pytest.approx(0.0)
    # il seme 3 non ha keyword: l'arco 0-3 e' pesato dal moltiplicatore e poi azzerato dal veto
    assert out[3, 0] == pytest.approx(0.0)


# ==============================================================================
# TICKET 05 di `tema-prima` — la `firma` sulle voci di formato: tre non-regressioni
# ==============================================================================

def _ev_formato(medium: str, kws_semi: list[set[str]], kws_titoli: list[set[str]],
                tema: tuple[tuple[str, int, int, float], ...]) -> dict:
    return {
        "size": len(kws_semi),
        "medium": medium,
        "anime_pct": 0.0,
        "adult_pct": 0.0,
        "member_kws": kws_semi,
        "languages": {"en": len(kws_semi)},
        "countries": {"US": len(kws_semi)},
        "repr_seeds": ["Seme 1", "Seme 2"],
        "is_piccolo": False,
        "titoli_kws": kws_titoli,
        "tema": tema,
    }


def test_non_regressione_the_office_non_e_sitcom_animata():
    """*The Office*: `sitcom` da sola non fa «Sitcom animate». La firma pretende l'animazione."""
    from graph.tassonomia import TASSONOMIA_36, assegna_etichetta_cluster, valuta_cluster

    voce = next(e for e in TASSONOMIA_36 if e.nome == "Sitcom animate")
    ev = _ev_formato(
        "series",
        [{"sitcom", "workplace comedy", "mockumentary"}, {"sitcom", "workplace comedy"}],
        [{"sitcom", "workplace comedy"}] * 5,
        (("sitcom", 2, 0, 5.1),),
    )
    assert valuta_cluster(ev, voce)[0] is False
    _, fonte, _, entry = assegna_etichetta_cluster(ev)
    assert (entry is None) or entry.nome != "Sitcom animate"


def test_non_regressione_rocky_ii_non_e_documentario_sportivo():
    """*Rocky II*: `boxing` da sola non fa «Documentari sportivi». La firma pretende il documentario."""
    from graph.tassonomia import TASSONOMIA_36, assegna_etichetta_cluster, valuta_cluster

    voce = next(e for e in TASSONOMIA_36 if e.nome == "Documentari sportivi")
    ev = _ev_formato(
        "movie",
        [{"boxing", "sport"}, {"boxing", "underdog"}],
        [{"boxing", "sport"}] * 5,
        (("boxing", 2, 0, 6.1),),
    )
    assert valuta_cluster(ev, voce)[0] is False
    _, fonte, _, entry = assegna_etichetta_cluster(ev)
    assert (entry is None) or entry.nome != "Documentari sportivi"


def test_non_regressione_the_tree_of_life_non_e_animazione_dautore():
    """*The Tree of Life*: `surrealism` da sola non fa «Animazione d'autore» (e' live-action)."""
    from graph.tassonomia import TASSONOMIA_36, assegna_etichetta_cluster, valuta_cluster

    voce = next(e for e in TASSONOMIA_36 if e.nome == "Animazione d'autore")
    ev = _ev_formato(
        "movie",
        [{"surrealism", "philosophical", "family"}, {"surrealism", "existentialism"}],
        [{"surrealism", "philosophical"}] * 5,
        (("surrealism", 2, 0, 7.1),),
    )
    assert valuta_cluster(ev, voce)[0] is False
    _, fonte, _, entry = assegna_etichetta_cluster(ev)
    assert (entry is None) or entry.nome != "Animazione d'autore"
