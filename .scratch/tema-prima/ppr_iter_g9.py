"""Instrumenta ppr_multi: colonne attive per iterazione, tempo per iterazione, dtype/nnz."""
import json
import sys
import time

sys.path.insert(0, "services")

import numpy as np
import graph.camminata as cam
import graph.interessi as I
import graph.parametri as P
from graph.servizio import get_engine_v45

orig_ppr_multi = cam.ppr_multi
LOG = []

def ppr_multi_log(Tr, E, alpha=None, iters=None, normalizza=False, tol=None, TrT=None):
    alpha = P.ALPHA if alpha is None else float(alpha)
    max_iters = P.ITER if iters is None else min(int(iters), P.ITER)
    tol_val = getattr(P, "PPR_TOL", 1e-5) if tol is None else float(tol)
    dtype = Tr.dtype
    if E.dtype != dtype:
        E = E.astype(dtype, copy=False)
    if TrT is None:
        TrT = Tr.T.tocsr()
    elif TrT.dtype != dtype:
        TrT = TrT.astype(dtype, copy=False)
    B = E.shape[1]
    if B == 0:
        return E.copy()
    alpha_val = dtype.type(alpha)
    beta_val = dtype.type(1.0 - alpha)
    alpha_E = alpha_val * E
    R = E.copy()
    t0 = time.perf_counter()
    active_hist = []
    iter_times = []
    if tol_val > 0.0:
        active = np.ones(B, dtype=bool)
        diff = np.empty_like(R)
        for it in range(max_iters):
            ti = time.perf_counter()
            R_next = TrT @ R
            R_next *= beta_val
            R_next += alpha_E
            np.subtract(R_next, R, out=diff)
            np.abs(diff, out=diff)
            deltas = np.sum(diff, axis=0)
            R[:, active] = R_next[:, active]
            active[active] = deltas[active] >= tol_val
            iter_times.append(round(1000*(time.perf_counter()-ti), 1))
            active_hist.append(int(active.sum()))
            if not active.any():
                break
    tot = 1000*(time.perf_counter()-t0)
    LOG.append({
        "B": B, "dtype": str(dtype), "nnz": int(TrT.nnz), "total_ms": round(tot, 1),
        "iters": len(iter_times), "active_hist": active_hist,
        "first_iter_ms": iter_times[0] if iter_times else 0,
        "iter_ms": iter_times,
    })
    if normalizza:
        col_sums = np.sum(R, axis=0, dtype=np.float64)
        col_sums[col_sums < 1e-12] = 1.0
        R = (R / col_sums).astype(dtype, copy=False)
    return R

cam.ppr_multi = ppr_multi_log

engine = get_engine_v45()
print("Tr dtype", engine.Tr.dtype, "Tr nnz", engine.Tr.nnz, "TrT nnz", engine.TrT.nnz, "n", engine.n)
for name, med in [("01_congruo", "movie"), ("22_random", "series")]:
    LOG.clear()
    p = json.load(open(f".scratch/profili_sintetici/profilo_{name}.json", encoding="utf-8"))
    t0 = time.perf_counter()
    righe = I.scaffali(engine=engine, semi=p["semi"], medium=med, n=16, cap=100)
    dt = 1000*(time.perf_counter()-t0)
    print(f"\n=== {name} {med} righe={len(righe)} t={dt:.0f} ms ===")
    for e in LOG:
        print({k: v for k, v in e.items() if k != "iter_ms"})
        print("   iter_ms", e["iter_ms"])
