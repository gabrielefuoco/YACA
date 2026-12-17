"""Verifica se le differenze g9a vs g8e vengono dal JS o dal threading."""
import json
import sys

sys.path.insert(0, "services")

import numpy as np
import graph.camminata as cam
import graph.interessi as I
import graph.parametri as P
from graph.runtime.engine import Engine, _calcola_priori_fasce, _distribuzione_target_utente, _js_divergenza
from graph.servizio import get_engine_v45
from graph import tassonomia as T

# --- Vecchia _seleziona_top_calibrato (copia dall'originale prima della patch) ---
def old_seleziona(self, cand, valid_idx, cap, seed_rows, medium):
    k = min(cap, len(valid_idx))
    if k <= 0:
        return np.zeros(0, dtype=np.int64)
    lam = float(getattr(P, "CALIBRAZIONE_PESO", 0.0) or 0.0)
    gate = int(getattr(P, "CALIBRAZIONE_GATE", 80) or 0)
    fasce = getattr(self, "fasce", None)
    if lam <= 0.0 or gate <= 0 or fasce is None or len(fasce) != self.n or len(valid_idx) <= 1:
        if k < len(valid_idx):
            rel_top = np.argpartition(-cand[valid_idx], k - 1)[:k]
            top_idx = valid_idx[rel_top]
        else:
            top_idx = valid_idx
        return top_idx[np.argsort(-cand[top_idx], kind="stable")]
    m_pool = min(max(gate, k), len(valid_idx))
    if m_pool < len(valid_idx):
        rel_pool = np.argpartition(-cand[valid_idx], m_pool - 1)[:m_pool]
        pool_idx = valid_idx[rel_pool]
    else:
        pool_idx = valid_idx
    pool_idx = pool_idx[np.argsort(-cand[pool_idx], kind="stable")]
    gate_idx = pool_idx[:gate]
    tail_idx = pool_idx[gate:k]
    g = len(gate_idx)
    n_pick = min(k, g)
    if n_pick <= 1 or g <= 1:
        return pool_idx[:k]
    priors = getattr(self, "_prior_fasce", None)
    if not priors or medium not in priors:
        priors = _calcola_priori_fasce(fasce, self.is_tv)
        self._prior_fasce = priors
    prior = priors.get(medium, priors[None])
    dir_k = float(getattr(P, "CALIBRAZIONE_DIRICHLET_K", 5))
    shift = float(getattr(P, "CALIBRAZIONE_SHIFT_TESTA", -0.10))
    p_star = _distribuzione_target_utente(fasce, seed_rows, prior, dir_k, shift)
    scores_gate = cand[gate_idx].astype(np.float64, copy=False)
    s_max = float(scores_gate[0]); s_min = float(scores_gate[-1])
    if s_max > s_min + 1e-18:
        rel = (scores_gate - s_min) / (s_max - s_min)
    elif s_max > 0.0:
        rel = np.ones(g, dtype=np.float64)
    else:
        rel = np.zeros(g, dtype=np.float64)
    bands_gate = fasce[gate_idx]
    counts_L = np.zeros(3, dtype=np.float64)
    available = np.ones(g, dtype=bool)
    chosen_gate = np.empty(n_pick, dtype=np.int64)
    js_b = np.empty(3, dtype=np.float64)
    for t in range(n_pick):
        denom = float(t + 1)
        for b in (0, 1, 2):
            q = counts_L.copy(); q[b] += 1.0; q /= denom
            js_b[b] = _js_divergenza(p_star, q)
        obj = (1.0 - lam) * rel - lam * js_b[bands_gate]
        obj[~available] = -np.inf
        best_pos = int(np.argmax(obj))
        available[best_pos] = False
        counts_L[bands_gate[best_pos]] += 1.0
        chosen_gate[t] = gate_idx[best_pos]
    if len(tail_idx) > 0:
        return np.concatenate([chosen_gate, tail_idx])
    return chosen_gate

eng = get_engine_v45()
NEW = Engine._seleziona_top_calibrato

def run(names, med, threads):
    P.PPR_THREADS = threads
    p = json.load(open(f".scratch/profili_sintetici/profilo_{names}.json", encoding="utf-8"))
    shs = I.scaffali(engine=eng, semi=p["semi"], medium=med, n=16, cap=100)
    return [s.nome for s in shs]

# warmup
run("01_congruo", "movie", 6)

for name, med in [("07_congruo", "movie"), ("13_misto", "movie"), ("15_misto", "movie"), ("22_random", "movie")]:
    print(f"\n=== {name} {med}")
    for label, fn, th in [
        ("new+thr", NEW, 6), ("new-nothr", NEW, 0), ("old+thr", old_seleziona, 6), ("old-nothr", old_seleziona, 0),
    ]:
        Engine._seleziona_top_calibrato = fn
        out = run(name, med, th)
        print(f"  {label:10s} ({len(out)}): {out}")

# verifica bit-identita ppr threaded vs non threaded su una chiamata reale
Engine._seleziona_top_calibrato = NEW
orig = cam.ppr_multi
diffmax = [0.0]
def wrap_compare(Tr, E, **kw):
    r1 = orig(Tr, E, threads=0, **kw)
    r2 = orig(Tr, E, threads=6, **kw)
    diffmax[0] = max(diffmax[0], float(np.max(np.abs(r1 - r2))))
    if not np.array_equal(r1, r2):
        print("   PPR DIFFERENT! max diff", float(np.max(np.abs(r1-r2))), "B", E.shape[1])
    return r2
cam.ppr_multi = wrap_compare
P.PPR_THREADS = 6
out = run("07_congruo", "movie", 6)
print("\nppr threaded vs non: max diff", diffmax[0], "out", out)
