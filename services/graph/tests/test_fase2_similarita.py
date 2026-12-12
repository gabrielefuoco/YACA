"""Test della FASE 2 di E39: similarita' A/B, Leiden-CPM, potatura delle comunita'.

Le proprieta' che questi test difendono sono quelle del brief, non l'implementazione:

1. A (`calcola_sim_ppr_rarita`) deve trovare due semi affini SENZA arco diretto e non deve
   collegare tutto a tutto tramite un hub;
2. B (`calcola_sim_grafo_antihub`) non usa nessun percentile globale e trova il ponte a un
   intermediario di nicchia, mentre un hub non fa da ponte;
3. `cluster_leiden_cpm` assegna OGNI nodo a una comunita' (nessun orfano per costruzione) ed e'
   deterministica a parita' di seme;
4. `ammetti_e_pota_cluster` scarta le comunita' con un nodo a grado interno 0 e quelle con
   conduttanza alta, e i membri scartati TORNANO nel pool (il bug spento in produzione il 12/12
   li faceva sparire).
"""
from __future__ import annotations

import numpy as np
import scipy.sparse as sp
import pytest

import graph.interessi as I


def _W(n: int, archi: dict[tuple[int, int], float]) -> sp.csr_matrix:
    r = [i for i, _ in archi]
    c = [j for _, j in archi]
    v = list(archi.values())
    M = sp.csr_matrix((v, (r, c)), shape=(n, n), dtype=np.float32)
    return M


def test_ppr_rarita_trova_affini_senza_arco_diretto():
    """Due semi che condividono un vicino di NICCHIA sono simili; un hub condiviso non basta."""
    # 0 e 1 non hanno arco fra loro; entrambi puntano a 2 (nicchia) e a 3 (hub).
    # 4 e 5 sono due titoli qualunque che puntano solo all'hub 3.
    W = _W(
        8,
        {
            (0, 2): 1.0, (1, 2): 1.0,
            (0, 3): 1.0, (1, 3): 1.0,
            (4, 3): 1.0, (5, 3): 1.0,
            (6, 3): 1.0, (7, 3): 1.0,
        },
    )
    # l'hub 3 e' visto da tutti: in-degree alto, quindi pesa meno
    S = I.calcola_sim_ppr_rarita(np.array([0, 1, 4, 5], dtype=np.int64), W, passi=1, damping=0.85)
    assert S.shape == (4, 4)
    assert float(S[0, 0]) == pytest.approx(1.0, abs=1e-6)
    # 0 e 1 si somigliano piu' di 0 e 4 (che condividono solo l'hub)
    assert S[0, 1] > S[0, 2]
    assert S[0, 1] > S[0, 3]


def test_antihub_ponte_di_nicchia_contro_hub():
    """Il ponte passa da un intermediario di NICCHIA e non da un hub: il grado penalizza l'hub."""
    # scenario (a): 0 e 1 non hanno arco diretto, si parlano per il tramite di 2 (visto solo da loro)
    archi_a = {(0, 2): 0.9, (2, 0): 0.9, (1, 2): 0.9, (2, 1): 0.9}
    W_a = _W(30, archi_a)
    S_a = I.calcola_sim_grafo_antihub(np.array([0, 1], dtype=np.int64), W_a, top_k=5, bridge_weight=0.7)

    # scenario (b): stessa struttura, ma il tramite e' un HUB (visto da tutto il canone)
    archi_b = {(0, 3): 0.9, (3, 0): 0.9, (1, 3): 0.9, (3, 1): 0.9}
    for k in range(4, 30):
        archi_b[(k, 3)] = 0.9
        archi_b[(3, k)] = 0.9
    W_b = _W(30, archi_b)
    S_b = I.calcola_sim_grafo_antihub(np.array([0, 1], dtype=np.int64), W_b, top_k=5, bridge_weight=0.7)

    assert S_a[0, 1] > 0.0 and S_b[0, 1] >= 0.0
    # il ponte di nicchia vale molto piu' di quello dell'hub, a parita' di tutto il resto
    assert S_a[0, 1] > 3.0 * S_b[0, 1]
    # e non supera il peso dichiarato del ponte
    assert float(S_a[0, 1]) <= 0.7 + 1e-6


def test_antihub_forza_mutua_non_simmetrica():
    """La forza e' MUTUA: un legame forte in una sola direzione non vale come un legame reciproco."""
    W = _W(4, {(0, 1): 1.0, (1, 0): 1.0, (2, 3): 1.0})  # 2->3 solo in una direzione
    S = I.calcola_sim_grafo_antihub(np.array([0, 1, 2, 3], dtype=np.int64), W, top_k=3)
    assert S[0, 1] > 0.0
    assert S[2, 3] == pytest.approx(0.0, abs=1e-6)


def test_leiden_cpm_assegna_tutti_i_nodi_ed_e_deterministico():
    ig = pytest.importorskip("igraph")
    pytest.importorskip("leidenalg")
    rng = np.random.default_rng(5)
    n = 12
    M = rng.random((n, n)) * 0.5
    S = ((M + M.T) / 2.0).astype(np.float32)
    np.fill_diagonal(S, 1.0)
    # due blocchi fitti
    S[0:6, 0:6] += 0.4
    S[6:, 6:] += 0.4
    S = np.clip(S, 0.0, 1.0).astype(np.float32)
    a = I.cluster_leiden_cpm(S, gamma=0.5, seed=7)
    b = I.cluster_leiden_cpm(S, gamma=0.5, seed=7)
    assert a == b  # determinismo a parita' di seme
    nodi = sorted(i for c in a for i in c)
    assert nodi == list(range(n))  # nessun orfano per costruzione


def test_potatura_rimette_i_membri_nel_pool():
    """Comunita' con un nodo a grado interno 0 -> scartata, e i suoi membri tornano nel pool."""
    S = np.zeros((5, 5), dtype=np.float32)
    np.fill_diagonal(S, 1.0)
    S[0, 1] = S[1, 0] = 0.8  # comunita' vera {0,1}
    # {2,3,4}: 2-3 legati, 4 senza archi interni -> la comunita' non e' ammessa
    S[2, 3] = S[3, 2] = 0.8
    tenute, pool = I.ammetti_e_pota_cluster(S, [[0, 1], [2, 3, 4]], conduttanza_max=0.99)
    assert tenute == [[0, 1]]
    assert pool == [2, 3, 4]  # NESSUNO sparisce


def test_potatura_scarta_conduttanza_alta():
    """Un gruppo con quasi tutto il volume verso fuori non e' una riga."""
    n = 6
    S = np.full((n, n), 0.5, dtype=np.float32)
    np.fill_diagonal(S, 1.0)
    # {0,1} ha un solo arco interno debole e molti archi verso l'esterno
    S[0, 1] = S[1, 0] = 0.2
    tenute, pool = I.ammetti_e_pota_cluster(S, [[0, 1]], conduttanza_max=0.9)
    assert tenute == []
    assert pool == [0, 1]


def test_cruscotto_qualita_righe():
    class Finto:
        def __init__(self, seeds, fonte):
            self.seeds_indices = seeds
            self.nome_fonte = fonte

    shelves = [
        Finto([0, 1, 2], "keyword"),  # cluster vero, nome vero
        Finto([3], "fallback"),  # mini-riga
        Finto([4, 5], "tassonomia"),  # cluster vero
        Finto([6], "fallback"),  # mini-riga
    ]
    q = I.__dict__.get("metriche_qualita_righe")  # non e' in interessi: vive nel banco
    from graph.runtime import bench_scaffali_v2 as B

    q = B.metriche_qualita_righe(shelves, n_semi_profilo=8)
    assert q["singleton_row_rate"] == pytest.approx(50.0)
    assert q["cluster_seed_coverage"] == pytest.approx(100.0 * 5 / 8)
    assert q["mean_seeds_per_cluster"] == pytest.approx(2.5)
    assert q["named_cluster_rate"] == pytest.approx(100.0)


def test_storia_trakt_accetta_un_orologio_fisso():
    """`adesso` iniettabile: e' la leva che rende il banco riproducibile."""
    import inspect

    from graph import canon as K

    firma = inspect.signature(K.storia_trakt)
    assert "adesso" in firma.parameters
    assert firma.parameters["adesso"].default is None
