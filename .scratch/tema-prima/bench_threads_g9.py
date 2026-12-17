"""Benchmark thread scaling per matvec `TrT @ R` su B diversi, interleaved, mediana."""
import os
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
rng = np.random.default_rng(0)

def matvec_threads(R, nthreads, pool=None):
    B = R.shape[1]
    if nthreads <= 1 or B < nthreads:
        return TrT @ R
    out = np.empty_like(R)
    bounds = np.linspace(0, B, nthreads + 1, dtype=int)
    def work(k):
        a, b = bounds[k], bounds[k + 1]
        if b > a:
            out[:, a:b] = TrT @ R[:, a:b]
    if pool is not None:
        list(pool.map(work, range(nthreads)))
    else:
        with ThreadPoolExecutor(max_workers=nthreads) as ex:
            list(ex.map(work, range(nthreads)))
    return out

for B in [1, 5, 9, 26, 49]:
    E = np.zeros((n, B), dtype=np.float32)
    E[:B, :] = np.eye(B, dtype=np.float32)
    # warmup
    _ = TrT @ E
    res = {}
    for nth in [1, 2, 4, 6]:
        res[nth] = []
    for rep in range(3):
        for nth in [1, 2, 4, 6]:
            t0 = time.perf_counter()
            if nth == 1:
                R = TrT @ E
            else:
                R = matvec_threads(E, nth)
            dt = 1000*(time.perf_counter()-t0)
            res[nth].append(dt)
    med = {k: round(statistics.median(v), 1) for k, v in res.items()}
    print(f"B={B:2d} median ms {med}  speedup4={med[1]/med[4]:.2f}x  speedup6={med[1]/med[6]:.2f}x", flush=True)
