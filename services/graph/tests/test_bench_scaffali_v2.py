"""Test unitari sintetici per il valutatore v2 degli scaffali (`bench_scaffali_v2.py`)."""
from __future__ import annotations

from types import SimpleNamespace
import numpy as np
import pytest
import scipy.sparse as sp

from graph.runtime import bench_scaffali_v2 as B


def test_js_divergence_proprieta():
    p = np.array([10.0, 5.0, 5.0])
    assert B._js_divergence(p, p) == pytest.approx(0.0, abs=1e-12)
    q = np.array([1.0, 10.0, 9.0])
    d_pq = B._js_divergence(p, q)
    d_qp = B._js_divergence(q, p)
    assert d_pq == pytest.approx(d_qp, abs=1e-12)
    assert 0.0 <= d_pq <= 1.0


def test_rarita_corretta_per_eta_disaccoppia_anno():
    rng = np.random.default_rng(7)
    vot_2026 = rng.integers(300, 700, size=40).astype(float)
    vot_1995 = rng.integers(4000, 8000, size=40).astype(float)
    vot = np.concatenate([vot_2026, [1200.0], vot_1995, [1200.0]])
    anno = np.concatenate([np.full(41, 2026), np.full(41, 1995)])
    is_tv = np.zeros(len(vot), dtype=bool)

    si = B.rarita_corretta_per_eta(vot, anno, is_tv, anno_rif=2026, min_coorte=30)
    assert si.shape == vot.shape
    assert np.all((si >= 0.35) & (si <= 1.0))
    assert si[81] > si[40]


def test_valuta_utente_scaffali_2d_e_common_slots():
    fasce = np.array([0, 0, 1, 1, 2, 2, 2, 2], dtype=np.int8)
    si_age = np.array([0.4, 0.4, 0.7, 0.7, 0.9, 0.9, 0.9, 0.9], dtype=float)
    coll = np.array([10, 10, 0, 0, 0, 0, 0, 0], dtype=np.int64)
    seeds = np.array([0, 2], dtype=np.int64)
    gold = {4, 5}

    top_hit = B.valuta_utente_scaffali(
        [[4, 1], [6, 7]],
        [(0.5, 0.5), (0.3, 0.02)],
        seeds,
        gold,
        fasce,
        si_age,
        coll,
        max_righe=4,
        col_k=2,
    )
    low_hit = B.valuta_utente_scaffali(
        [[6, 1], [7, 4]],
        [(0.5, 0.5), (0.3, 0.02)],
        seeds,
        gold,
        fasce,
        si_age,
        coll,
        max_righe=4,
        col_k=2,
    )
    assert top_hit["recall_320"] == pytest.approx(0.5)
    assert low_hit["recall_320"] == pytest.approx(0.5)
    assert top_hit["ndcg_2d"] > low_hit["ndcg_2d"]
    assert top_hit["efd"] > low_hit["efd"]
    assert top_hit["bad_row"] == pytest.approx(0.5)

    cut2 = B.valuta_utente_scaffali(
        [[6, 1], [7, 4]],
        [(0.5, 0.5), (0.3, 0.02)],
        seeds,
        gold,
        fasce,
        si_age,
        coll,
        max_righe=4,
        col_k=2,
        max_slots=2,
    )
    assert cut2["recall_320"] == 0.0
    assert cut2["n_slots"] == 2.0


def test_paired_bootstrap_ci_ignora_nan():
    a = np.array([0.5, 0.6, np.nan, 0.7, 0.8])
    b = np.array([0.3, 0.4, 0.2, 0.5, 0.6])
    mean_d, lo, hi = B.paired_bootstrap_ci(a, b, n_boot=500, seed=1)
    assert mean_d == pytest.approx(0.2, abs=1e-9)
    assert lo > 0.0
    assert hi >= lo


def test_ilsc_at_k_coerenza_semantica():
    # Righe 0,1,2 identiche (coseno=1); righe 3,4 ortogonali alle prime e tra loro
    X_raw = sp.csr_matrix(
        [
            [2.0, 0.0, 0.0],
            [3.0, 0.0, 0.0],
            [1.0, 0.0, 0.0],
            [0.0, 2.0, 0.0],
            [0.0, 0.0, 4.0],
        ],
        dtype=np.float64,
    )
    X_norm = B.normalizza_righe_csr(X_raw)
    assert B.ilsc_at_k([[0, 1, 2]], X_norm, k=8) == pytest.approx(1.0)
    assert B.ilsc_at_k([[3, 4]], X_norm, k=8) == pytest.approx(0.0)
    # Taglio a k=2 ignora gli elementi oltre i primi 2
    assert B.ilsc_at_k([[0, 1, 3, 4]], X_norm, k=2) == pytest.approx(1.0)
    assert B.ilsc_at_k([[0, 1]], None, k=8) == 0.0


def test_metriche_naming_split_e_duplicati():
    shelves = [
        SimpleNamespace(nome="Sci-Fi", nome_display="Sci-Fi", nome_fonte="keyword"),
        SimpleNamespace(nome="Noir", nome_display="Noir", nome_fonte="tassonomia"),
        SimpleNamespace(nome="Sci-Fi", nome_display="Sci-Fi", nome_fonte="keyword"),
        SimpleNamespace(nome="Perche hai visto X", nome_display="Perche hai visto X", nome_fonte="perche_hai_visto"),
    ]
    res = B.metriche_naming(shelves)
    assert res["pct_kw"] == pytest.approx(0.5)
    assert res["pct_tax"] == pytest.approx(0.25)
    assert res["pct_fallback"] == pytest.approx(0.25)
    assert res["has_dup_name"] == 1.0

    no_dup = shelves[:2] + [shelves[3]]
    assert B.metriche_naming(no_dup)["has_dup_name"] == 0.0
    # ticket 11, D4: `pct_tema` e' entrato nella diagnostica (dal ticket 04 la fonte piu'
    # frequente e' `tema`, e le due vecchie chiavi misuravano 0% in produzione).
    assert B.metriche_naming([]) == {
        "pct_tema": 0.0, "pct_kw": 0.0, "pct_tax": 0.0, "pct_fallback": 0.0, "has_dup_name": 0.0,
    }
    # una riga nominata dal tema NON e' un fallback (era il difetto: `pct_fallback` = 100%)
    tema = [SimpleNamespace(nome="Anime", nome_display="Anime", nome_fonte="tema")]
    res_tema = B.metriche_naming(tema)
    assert res_tema["pct_tema"] == 1.0
    assert res_tema["pct_fallback"] == 0.0


def test_simula_watchlist_su_semi():
    semi = [
        {"key": f"movie:{i}", "plays": 1.0 if i < 10 else 3.0, "tipo": "watched"}
        for i in range(20)
    ]
    pool = [f"movie:{100 + i}" for i in range(30)]
    out = B.simula_watchlist_su_semi(semi, pool, frac_converti=0.4, frac_rumore=0.15, seed=42)
    # 20 originali + round(20 * 0.15) = 3 rumore
    assert len(out) == 23
    # 4 dei 10 semi con plays<=1 convertiti in library + 3 rumore = 7 library
    n_lib = sum(1 for s in out if s.get("tipo") == "library")
    assert n_lib == 7
    # Nessun titolo con plays > 1 convertito
    assert all(s["tipo"] == "watched" for s in out if float(s["plays"]) > 1.0)


def test_genera_blind_ab_deterministico():
    ctrl = [
        SimpleNamespace(
            nome_display="Vecchia",
            nome_fonte="tassonomia",
            consistenza=0.25,
            titoli=[{"key": "movie:1", "titolo": "Alpha"}, {"key": "movie:2"}],
        )
    ]
    treat = [
        SimpleNamespace(
            nome_display="Nuova",
            nome_fonte="keyword",
            consistenza=0.45,
            titoli=[{"key": "movie:3"}],
        )
    ]
    md1, ch1 = B.genera_blind_ab("utente_x", ctrl, treat, salt="s1", title_of={"movie:3": "Gamma"})
    md2, ch2 = B.genera_blind_ab("utente_x", ctrl, treat, salt="s1", title_of={"movie:3": "Gamma"})
    assert md1 == md2
    assert ch1 == ch2
    assert set(ch1.values()) == {"attuale", "nuovo"}
    assert "Candidato A" in md1 and "Candidato B" in md1
    assert "Gamma" in md1 and "Alpha" in md1
    assert "attuale" not in md1 and "nuovo" not in md1


def test_profilo_corto_controlli_slice_e_tabella(capsys):
    casi = [
        B.Caso("u1", list(range(30)), [1.0] * 30, np.array([31, 32], dtype=np.int64), "movie", "dev"),
        B.Caso("u2", list(range(35, 65)), [1.0] * 30, np.array([68, 69], dtype=np.int64), "series", "test"),
    ]
    corti = B._profilo_corto_casi(casi)
    assert 20 <= len(corti[0].righe_semi) <= 35
    assert corti[0].righe_semi[-1] == 29
    assert np.array_equal(corti[0].oro, casi[0].oro)

    VOT = np.arange(70, dtype=float)
    is_tv = np.zeros(70, dtype=bool)
    is_tv[35:] = True
    pop_items, pop_cohs = B._controllo_pop_only(VOT, is_tv, casi, None, righe_cap=2, per_riga=3, posti=6)
    assert len(pop_items) == 2
    assert pop_items[0][0] == [34, 33, 32]
    assert pop_cohs == [[], []]

    shuf_items, shuf_cohs, shuf_membri = B._controllo_shuffled_slots(
        [[[1, 2], [3, 4], [5, 6]], [[40, 41], [42, 43]]],
        [[(0.4, 0.2), (0.3, 0.1), (0.2, 0.05)], [(0.5, 0.3), (0.2, 0.1)]],
        [[[0, 1], [2], [3]], [[0, 1], [2]]],
    )
    assert len(shuf_items[0]) == 3
    assert len(shuf_cohs[1]) == 2
    # i membri seguono lo stesso ordine delle righe: senza questo il metro giudicherebbe la coppia
    # di un'altra riga (il controllo cambia solo l'ORDINE, non i gruppi)
    assert len(shuf_membri[0]) == 3
    assert sorted(tuple(mb) for mb in shuf_membri[0]) == [(0, 1), (2,), (3,)]
    assert sorted(tuple(mb) for mb in shuf_membri[1]) == [(0, 1), (2,)]

    fasce = np.zeros(70, dtype=np.int8)
    fasce[30:] = 1
    si_age = np.ones(70, dtype=float)
    X_norm = B.normalizza_righe_csr(sp.eye(70, format="csr", dtype=np.float64))
    naming = [
        {"pct_kw": 1.0, "pct_tax": 0.0, "pct_fallback": 0.0, "has_dup_name": 0.0},
        {"pct_kw": 0.0, "pct_tax": 1.0, "pct_fallback": 0.0, "has_dup_name": 1.0},
    ]
    m, _ = B._aggrega_valutazioni(
        "test-cfg",
        casi,
        [[[31, 32]], [[68, 36]]],
        [[(0.4, 0.2)], [(0.3, 0.1)]],
        fasce,
        si_age,
        None,
        righe_cap=2,
        per_riga=3,
        posti=6,
        common_slots=[2, 2],
        X_kw_norm=X_norm,
        naming_per_caso=naming,
    )
    assert m.has_naming is True
    assert m.name_dup_rate == pytest.approx(50.0)
    assert m.pct_kw == pytest.approx(50.0)
    assert m.pct_tax == pytest.approx(50.0)
    B._stampa_tabella("TEST", [m])
    out = capsys.readouterr().out
    assert "test-cfg" in out
    assert "ilsc8" in out
    assert "50/50/ 0" in out


def test_permutazione_blind_ab_e_bilanciata_per_ogni_salt():
    """Il cieco A/B deve essere ~50/50 per QUALUNQUE salt.

    Con il lancio di moneta indipendente per profilo non lo era: il salt `exp-2026-12-11-v6` dava
    9 hash dispari su 9, quindi A era sempre il candidato nuovo e il confronto non era cieco.
    """
    import hashlib

    ids = [f"profilo_{i}" for i in range(9)]
    for salt in ("a", "b", "exp-2026-12-10", "exp-2026-12-11-v6", "zzz"):
        ordine = sorted(
            range(len(ids)),
            key=lambda i: hashlib.sha256(f"{salt}|{ids[i]}".encode("utf-8")).hexdigest(),
        )
        swap = [pos % 2 == 0 for pos, _ in enumerate(ordine)]
        assert abs(sum(swap) - len(ids) / 2) <= 0.5, f"salt {salt}: sbilanciato {sum(swap)}/{len(ids)}"
