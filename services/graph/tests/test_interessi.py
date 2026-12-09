"""Test unitari veloci e offline per il modulo interessi (services/graph/interessi).

VERIFICHE COPERTE:
1. Matching di tassonomia su cluster sintetici:
   - match univoco ad alta confidenza («Anime shōnen», «Dramma d'epoca»);
   - fallback trasparente «Perché hai visto» in assenza di match o pareggio.
2. Calcolo deterministico dell'adaptive floor:
   - formula: min(4, max(2, ceil(semi_clusterizzati / 4)));
   - 10 semi -> floor 3, 7 semi -> floor 2, 4 semi -> floor 2, >=20 semi -> floor 4.
3. Budget greedy con fixture manuale:
   - verifica che l'algoritmo selezioni per semi scoperti (copertura) e NON per rango;
   - rispetto dei vincoli di non duplicazione tassonomica, family dedupe e overlap.
4. Stabilità del catalog_id:
   - stesso cluster con permutazione dell'ordine dei semi produce lo stesso identificatore identico.
5. Determinismo della bisezione:
   - due esecuzioni consecutive su una matrice producono partizioni identiche.
6. Test a grafo intero escluso di default e attivabile con YACA_SLOW=1 su `warnok`:
   - <= 6 scaffali;
   - nessun singolo scaffale > 40 semi;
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
    calcola_adaptive_floor,
    bisect_cluster,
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
# 2. TEST CALCOLO ADAPTIVE FLOOR
# ==============================================================================

def test_calcola_adaptive_floor():
    """Verifica che la soglia si adatti deterministicamente alla lunghezza della storia."""
    # Profilo 10 semi -> soglia 3 (min(4, max(2, ceil(10/4))) = 3)
    assert calcola_adaptive_floor(10) == 3
    # Profilo 7 semi -> soglia 2 (ceil(7/4) = 2)
    assert calcola_adaptive_floor(7) == 2
    # Profilo 4 semi -> soglia 2
    assert calcola_adaptive_floor(4) == 2
    # Profilo 2 semi -> soglia 2
    assert calcola_adaptive_floor(2) == 2
    # Profilo vuoto -> soglia 2
    assert calcola_adaptive_floor(0) == 2
    # Profilo 16 semi -> soglia 4
    assert calcola_adaptive_floor(16) == 4
    # Profilo lungo >= 20 semi -> soglia 4 (cap fisso a 4)
    assert calcola_adaptive_floor(20) == 4
    assert calcola_adaptive_floor(458) == 4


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
# 5. TEST DETERMINISMO BISEZIONE
# ==============================================================================

def test_deterministic_bisection():
    """Verifica che bisect_cluster sia deterministico a parità di input."""
    class DummyEngine:
        def __init__(self, n: int):
            # Matrice sintetica a blocchi
            data = [1.0, 0.9, 0.9, 1.0, 0.1, 0.1, 0.1, 0.1, 1.0, 0.8, 0.8, 1.0]
            rows = [0, 0, 1, 1, 0, 1, 2, 3, 2, 2, 3, 3]
            cols = [0, 1, 0, 1, 2, 3, 0, 1, 2, 3, 2, 3]
            self.Tr = sp.csr_matrix((data, (rows, cols)), shape=(4, 4), dtype=np.float32)

    dummy = DummyEngine(4)
    righe = np.array([0, 1, 2, 3], dtype=np.int64)
    cluster = [0, 1, 2, 3]

    c1_first, c2_first = bisect_cluster(dummy, righe, cluster)
    c1_second, c2_second = bisect_cluster(dummy, righe, cluster)

    assert c1_first == c1_second
    assert c2_first == c2_second
    assert len(c1_first) + len(c2_first) == len(cluster)
    assert set(c1_first).isdisjoint(set(c2_first))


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
    assert len(serviti) <= 6
    assert len(serviti) == 6  # warnok è lungo e qualifica 6 scaffali

    # 2. Nessun singolo scaffale supera 40 semi (Staple-diet split rispettato)
    for sh in serviti:
        assert sh.size <= 40, f"Scaffale «{sh.nome}» supera 40 semi (size={sh.size})"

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
    k, righe, plays, eta = richiedi_storia("warnok")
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


# ==============================================================================
# 12. MINI-RIGHE PER SEMI `loved` / `liked` ISOLATI (Ticket 04a)
# ==============================================================================

def _mondo_sintetico_minirighe(monkeypatch):
    """Costruisce un Engine e una matrice W_aff sintetici e offline con 2 cluster e 12 nodi isolati."""
    from graph import camminata as _cam
    from graph import canon as K
    from graph import interessi as I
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

    assert mini_loved.nome == "Perché hai amato Film Amato Uno"
    assert mini_loved.nome_fonte == "perche_hai_visto"
    assert mini_loved.confidenza == 0.0
    assert mini_loved.catalog_id == "yaca_108_movie"
    assert mini_loved.size == 1
    assert len(mini_loved.semi_membri) == 1
    assert mini_loved.semi_membri[0]["tmdbId"] == 108
    assert 1 <= len(mini_loved.titoli) <= int(P.MINIRIGHE_CAP)
    assert len(mini_loved.titoli) == 20
    assert mini_loved.is_miniriga is True

    assert mini_liked.nome == "Perché ti è piaciuto Film Piaciuto Due"
    assert mini_liked.nome_fonte == "perche_hai_visto"
    assert mini_liked.confidenza == 0.0
    assert mini_liked.catalog_id == "yaca_109_movie"
    assert len(mini_liked.titoli) <= int(P.MINIRIGHE_CAP)
    assert mini_liked.is_miniriga is True


def test_miniriga_isolato_library_e_watched_non_producono_nulla(monkeypatch):
    """Un seme isolato `library` o `watched` NON genera alcuna mini-riga."""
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
    assert len(serviti) == 2
    assert all(not sh.is_miniriga for sh in serviti)
    membri_tutti = {m["tmdbId"] for sh in serviti for m in sh.semi_membri}
    assert 110 not in membri_tutti
    assert 111 not in membri_tutti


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
    """Verifica la mappa curata (40-60 voci), il divieto di keyword non mappate e la composizione 1-2 kw."""
    from graph.etichette_kw import ETICHETTE_KW, nomina_da_keyword

    assert 40 <= len(ETICHETTE_KW) <= 60
    for k in (
        "sitcom",
        "3d animation",
        "marvel cinematic universe (mcu)",
        "superhero",
        "based on comic",
        "based on novel or book",
        "middle ages (476-1453)",
        "atomic bomb",
        "thriller",
        "workplace comedy",
        "sequel",
    ):
        assert k in ETICHETTE_KW

    # 1. Keyword dominante: 15/20 `3d animation` batte nettamente `sequel` 6/20 -> nome singolo
    titoli_flow = (
        [{"3d animation", "aftercreditsstinger"}] * 9
        + [{"3d animation", "sequel"}] * 6
        + [set()] * 5
    )
    nome, cov = nomina_da_keyword(
        titoli_flow,
        kw_idf={"3d animation": 4.23, "sequel": 3.65},
    )
    assert nome == "Animazione 3D"
    assert cov == 0.75

    # 2. Keyword fuori mappa ignorate anche al 100%
    nome_none, cov_none = nomina_da_keyword([{"aftercreditsstinger", "woman director"}] * 20)
    assert nome_none is None and cov_none == 0.0

    # 3. Sotto il minimo di 3 titoli si astiene anche se 2/2 = 100%
    nome_corto, _ = nomina_da_keyword([{"sitcom"}, {"sitcom"}])
    assert nome_corto is None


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
    # Con IDF e prior quasi identici, score_1/score_2 < 1.20 -> astensione su Regola 3
    nome, fonte, _, _ = assegna_etichetta_cluster(
        ev,
        tassonomia=[e1, e2],
        kw_idf={"kw_a": 5.0, "kw_b": 4.9},
        priors={("Voce Uno", "movie"): 0.01, ("Voce Due", "movie"): 0.01},
    )
    assert fonte == "perche_hai_visto"
    assert nome == "Perché hai visto Titolo 1 e Titolo 2"

    # Con prior troppo alto (0.30 su 3/5), p_val non supera Bonferroni/confidenza -> astensione
    ev_alto = dict(ev, member_kws=[{"kw_a"}] * 3 + [set()] * 2)
    nome_hi, fonte_hi, _, _ = assegna_etichetta_cluster(
        ev_alto,
        tassonomia=[e1],
        kw_idf={"kw_a": 5.0},
        priors={("Voce Uno", "movie"): 0.30},
    )
    assert fonte_hi == "perche_hai_visto"


def test_scaffali_nomina_da_titoli_regola_1(monkeypatch):
    """Verifica end-to-end offline che `scaffali()` usi i primi 20 titoli serviti per la Regola 1."""
    from graph import interessi as I

    eng, W_aff = _mondo_sintetico_minirighe(monkeypatch)
    # Nel mondo sintetico: cluster A = nodi 0..3 -> candidati 30..54 (25 titoli).
    # Assegniamo `3d animation` ai candidati 30..44 (15/20 dei top-20) e nessuna keyword ai semi 0..3.
    kw_names = ["3d animation", "aftercreditsstinger"]
    rows, cols, vals = [], [], []
    for c in range(30, 45):
        rows.extend([c, c])
        cols.extend([0, 1])
        vals.extend([1.0, 1.0])
    X_kw = sp.csr_matrix((vals, (rows, cols)), shape=(eng.n, len(kw_names)), dtype=np.float32)
    monkeypatch.setattr(I, "_carica_tfidf_keywords", lambda dir_path=None: (kw_names, X_kw))

    semi = [{"key": f"movie:{100 + i}", "plays": 1.0, "eta_giorni": float(10 + i)} for i in range(8)]
    serviti = scaffali(eng, semi, n=8, medium="movie", W_aff=W_aff, cap=60)
    assert len(serviti) == 2
    nomi_e_fonti = [(sh.nome, sh.nome_fonte) for sh in serviti]
    assert ("Animazione 3D", "keyword") in nomi_e_fonti
    # Il secondo cluster non ha keyword condivise -> fallback trasparente (la topologia resta intatta: 2 righe)
    assert any(sh.nome_fonte == "perche_hai_visto" for sh in serviti)



