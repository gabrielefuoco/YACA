"""Benchmark latenza: 3 passate x 40 profili x 2 medium, con warmup fuori misura."""
import json
import statistics
import sys
import time

sys.path.insert(0, "services")
sys.path.insert(0, ".scratch/tema-prima")

import numpy as np

PRE = "--pre" in sys.argv
if PRE:
    import graph.camminata as cam
    import graph.parametri as P
    from graph.runtime import engine as E

    def old_ppr_multi(Tr, E_mat, alpha=None, iters=None, normalizza=False, tol=None, TrT=None):
        alpha = P.ALPHA if alpha is None else float(alpha)
        max_iters = P.ITER if iters is None else min(int(iters), P.ITER)
        tol_val = getattr(P, "PPR_TOL", 1e-5) if tol is None else float(tol)
        dtype = Tr.dtype
        if E_mat.dtype != dtype:
            E_mat = E_mat.astype(dtype, copy=False)
        if TrT is None:
            TrT = Tr.T.tocsr()
        elif TrT.dtype != dtype:
            TrT = TrT.astype(dtype, copy=False)
        B = E_mat.shape[1]
        if B == 0:
            return E_mat.copy()
        alpha_val = dtype.type(alpha)
        beta_val = dtype.type(1.0 - alpha)
        alpha_E = alpha_val * E_mat
        R = E_mat.copy()
        if tol_val > 0.0:
            active = np.ones(B, dtype=bool)
            diff = np.empty_like(R)
            for _ in range(max_iters):
                R_next = TrT @ R
                R_next *= beta_val
                R_next += alpha_E
                np.subtract(R_next, R, out=diff)
                np.abs(diff, out=diff)
                deltas = np.sum(diff, axis=0)
                R[:, active] = R_next[:, active]
                active[active] = deltas[active] >= tol_val
                if not active.any():
                    break
        else:
            for _ in range(max_iters):
                R_next = TrT @ R
                R_next *= beta_val
                R_next += alpha_E
                R = R_next
        if normalizza:
            col_sums = np.sum(R, axis=0, dtype=np.float64)
            col_sums[col_sums < 1e-12] = 1.0
            R = (R / col_sums).astype(dtype, copy=False)
        return R

    cam.ppr_multi = old_ppr_multi
    P.PPR_THREADS = 0
    E._potenza_in_cache = lambda chiave, arr, esp: np.power(arr, esp)

    from graph.runtime.engine import _calcola_priori_fasce, _distribuzione_target_utente, _js_divergenza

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

    E.Engine._seleziona_top_calibrato = old_seleziona

from graph.interessi import scaffali
from graph.servizio import get_engine_v45

engine = get_engine_v45()
import pathlib
files = sorted(pathlib.Path(".scratch/profili_sintetici").glob("profilo_*.json"))
prof = [json.load(open(f, encoding="utf-8")) for f in files]

# warmup
scaffali(engine=engine, semi=prof[0]["semi"], medium="movie", n=16, cap=100)
passate = []
for p_i in range(3):
    tempi = []
    for p in prof:
        for med in ("movie", "series"):
            t0 = time.perf_counter()
            scaffali(engine=engine, semi=p["semi"], medium=med, n=16, cap=100)
            tempi.append(1000.0 * (time.perf_counter() - t0))
    passate.append({
        "pass": p_i + 1,
        "n_chiamate": len(tempi),
        "media_ms": round(float(np.mean(tempi)), 1),
        "mediana_ms": round(float(np.median(tempi)), 1),
        "p90_ms": round(float(np.percentile(tempi, 90)), 1),
        "min_ms": round(float(np.min(tempi)), 1),
        "max_ms": round(float(np.max(tempi)), 1),
    })
    print(json.dumps(passate[-1]), flush=True)

medie = [p["media_ms"] for p in passate]
print(json.dumps({"modo": "pre" if PRE else "post",
                  "mediana_delle_medie_ms": round(float(np.median(medie)), 1),
                  "media_delle_medie_ms": round(float(np.mean(medie)), 1)}), flush=True)
