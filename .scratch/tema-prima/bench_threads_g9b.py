"""Thread scaling esteso (4..12) con pool persistente per una ppr_multi completa (10 iter)."""
import statistics
import sys
import time
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, "services")
import numpy as np
from graph.servizio import get_engine_v45

eng = get_engine_v45()
TrT = eng.TrT
n = eng.n
rng = np.random.default_rng(1)

def ppr_like(R0, nth):
    R = R0.copy()
    alpha = np.float32(0.6); beta = np.float32(0.4)
    alpha_E = alpha * R0
    B = R.shape[1]
    if nth <= 1 or B < nth:
        for _ in range(10):
            Rn = TrT @ R; Rn *= beta; Rn += alpha_E; R = Rn
        return R
    limiti = np.linspace(0, B, nth + 1, dtype=int)
    blocchi = [(int(limiti[k]), int(limiti[k+1])) for k in range(nth) if limiti[k+1] > limiti[k]]
    pool = ThreadPoolExecutor(max_workers=len(blocchi))
    try:
        for _ in range(10):
            out = np.empty_like(R)
            def work(ab):
                a, b = ab
                out[:, a:b] = TrT @ R[:, a:b]
            list(pool.map(work, blocchi))
            out *= beta; out += alpha_E; R = out
    finally:
        pool.shutdown(wait=False)
    return R

for B, rows in [(9, 9), (26, 26), (49, 49)]:
    E = np.zeros((n, B), dtype=np.float32)
    E[:rows, :] = np.eye(rows, dtype=np.float32)[:rows, :B] if B <= rows else 0
    if B > rows:
        E[np.arange(B), np.arange(B)] = np.float32(1.0 / B)
    else:
        E[:B, :] = np.eye(B, dtype=np.float32) / np.float32(1.0)
    # build realistic-ish: 8 seeds per col
    E[:] = 0
    for j in range(B):
        idx = rng.integers(0, n, size=8)
        E[idx, j] = np.float32(1.0 / 8.0)
    _ = ppr_like(E, 1)
    res = {k: [] for k in (1, 4, 6, 8, 10, 12)}
    for rep in range(2):
        for nth in (1, 4, 6, 8, 10, 12):
            t0 = time.perf_counter()
            R = ppr_like(E, nth)
            res[nth].append(1000 * (time.perf_counter() - t0))
            if rep == 0 and nth == 1:
                R_ref = R
            elif rep == 0:
                diff = float(np.max(np.abs(R - R_ref)))
                if diff != 0.0:
                    print("DIFF nth", nth, diff, flush=True)
    med = {k: round(statistics.median(v), 0) for k, v in res.items()}
    sp = {k: round(med[1] / v, 2) for k, v in med.items()}
    print(f"B={B:2d} median ms {med}  speedups {sp}", flush=True)
