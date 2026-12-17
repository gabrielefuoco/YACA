"""Microbenchmark kernel PPR: single vs threads, varianti, verifica uguaglianza bit per bit."""
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, "services")

import numpy as np
import scipy.sparse as sp
import graph.parametri as P
from graph.servizio import get_engine_v45

eng = get_engine_v45()
Tr = eng.Tr
TrT = eng.TrT
n = eng.n
print("n", n, "nnz", Tr.nnz, "dtype", Tr.dtype, "has_sorted_indices", TrT.has_sorted_indices, "cpu", os.cpu_count(), flush=True)

B = 26
rng = np.random.default_rng(0)
rows = rng.integers(0, n, size=(B, 8))
E = np.zeros((n, B), dtype=np.float32)
for j in range(B):
    E[rows[j], j] = 1.0 / 8.0

alpha = np.float32(P.ALPHA)
beta = np.float32(1.0 - P.ALPHA)
alpha_E = alpha * E

def run_single(mat, R0, iters=10):
    R = R0.copy()
    for _ in range(iters):
        Rn = mat @ R
        Rn *= beta
        Rn += alpha_E
        R = Rn
    return R

def run_chunks(mat, R0, iters=10, nthreads=4):
    R = R0.copy()
    Bn = R.shape[1]
    bounds = np.linspace(0, Bn, nthreads + 1, dtype=int)
    for _ in range(iters):
        Rn = np.empty_like(R)
        def work(k):
            a, b = bounds[k], bounds[k + 1]
            if b > a:
                Rn[:, a:b] = mat @ R[:, a:b]
        with ThreadPoolExecutor(max_workers=nthreads) as ex:
            list(ex.map(work, range(nthreads)))
        Rn *= beta
        Rn += alpha_E
        R = Rn
    return R

def run_split3(mat, R0, iters=10, nthreads=4):
    """Una matrice per thread, loop di iterazioni indipendenti (meglio: un solo executor)."""
    R = R0.copy()
    Bn = R.shape[1]
    bounds = np.linspace(0, Bn, nthreads + 1, dtype=int)
    chunks = [R[:, bounds[k]:bounds[k+1]].copy() for k in range(nthreads)]
    alpha_chunks = [alpha_E[:, bounds[k]:bounds[k+1]].copy() for k in range(nthreads)]
    with ThreadPoolExecutor(max_workers=nthreads) as ex:
        def work(k):
            C = chunks[k]
            aE = alpha_chunks[k]
            for _ in range(iters):
                Cn = mat @ C
                Cn *= beta
                Cn += aE
                C = Cn
            chunks[k] = C
        list(ex.map(work, range(nthreads)))
    return np.concatenate(chunks, axis=1)

for label, fn in [
    ("single", run_single),
    ("threads4-step", lambda m, r: run_chunks(m, r, nthreads=4)),
    ("threads4-split", lambda m, r: run_split3(m, r, nthreads=4)),
    ("threads2-split", lambda m, r: run_split3(m, r, nthreads=2)),
    ("threads6-split", lambda m, r: run_split3(m, r, nthreads=6)),
]:
    ts = []
    for _ in range(2):
        t0 = time.perf_counter()
        R = fn(TrT, E)
        ts.append(time.perf_counter()-t0)
    print(f"{label:18s} {[round(1000*t) for t in ts]} ms", flush=True)
    if label == "single":
        R_ref = R
    else:
        print("   max abs diff vs single:", float(np.max(np.abs(R - R_ref))), "bit-identical:", np.array_equal(R, R_ref), flush=True)
