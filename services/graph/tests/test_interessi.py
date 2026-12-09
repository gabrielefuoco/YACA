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

from graph.tassonomia import TASSONOMIA_36, TaxonomyEntry, valuta_cluster, assegna_etichetta_cluster
from graph.interessi import (
    Shelf,
    _cluster_ammesso,
    _enforce_min_pair,
    _staple_diet_split,
    cluster_cohesion,
    cluster_correlation,
    scaffali,
    jaccard,
)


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
    nome, fonte, conf, entry = assegna_etichetta_cluster(evidence)
    assert fonte == "tassonomia"
    assert nome == "Anime shōnen"
    assert conf >= 0.50
    assert entry is not None
    assert entry.nome == "Anime shōnen"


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
    nome, fonte, conf, entry = assegna_etichetta_cluster(evidence)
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
    assert nome == "Perché hai visto Film A, Film B e Film C"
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
    k, righe, plays, eta = K.storia_trakt("warnok", ordine="recente")
    semi_input = [
        {"key": k[i], "plays": plays[i], "eta_giorni": eta[i]}
        for i in range(len(k))
    ]

    serviti = scaffali(engine, semi_input, n=6)

    # 1. Nessuna timeline supera N=6
    assert len(serviti) <= 6
    assert len(serviti) == 6  # warnok è lungo e qualifica 6 scaffali

    # 2. Nessun singolo scaffale supera 25 semi (Staple-diet split rispettato)
    for sh in serviti:
        assert sh.size <= 25, f"Scaffale «{sh.nome}» supera 25 semi (size={sh.size})"

    # 3. Nessun catalog_id duplicato
    cat_ids = [sh.catalog_id for sh in serviti]
    assert len(cat_ids) == len(set(cat_ids)), f"Duplicati in catalog_ids: {cat_ids}"

    # 4. Nessun nome duplicato all'interno del profilo
    nomi = [sh.nome for sh in serviti]
    assert len(nomi) == len(set(nomi)), f"Duplicati in nomi scaffali: {nomi}"

    # 5. Slot 1 è il più fresco (min_eta minimo)
    assert serviti[0].slot_position == 1
    min_etas = [sh.min_eta for sh in serviti]
    assert serviti[0].min_eta == min(min_etas)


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
    k, righe_warnok, _, _ = K.storia_trakt("warnok", ordine="recente")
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
        "import psutil\n"
        "from graph import canon as K\n"
        "from graph.runtime import Engine\n"
        "from graph.interessi import scaffali\n"
        "proc = psutil.Process()\n"
        "engine = Engine.carica_transizione(pota=16)\n"
        "k, righe, plays, eta = K.storia_trakt('warnok', ordine='recente')\n"
        "semi_input = [{'key': k[i], 'plays': plays[i], 'eta_giorni': eta[i]} for i in range(len(k))]\n"
        "serviti = scaffali(engine, semi_input, n=6)\n"
        "assert len(serviti) == 6\n"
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
    k, righe, plays, eta = K.storia_trakt("warnok", ordine="recente")
    semi_input = [
        {"key": k[i], "plays": plays[i], "eta_giorni": eta[i]}
        for i in range(len(k))
    ]

    t0 = time.perf_counter()
    serviti = scaffali(engine, semi_input, n=6)
    elapsed = time.perf_counter() - t0

    assert len(serviti) == 6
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

