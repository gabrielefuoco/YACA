"""Benchmark kernel PPR: partizione per COLONNE vs per RIGHE con blocchi CSR condivisi."""
import statistics
import sys
import time
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, "services")
import numpy as np
import scipy.sparse as sp
from graph.servizio import get_engine_v45

eng = get_engine_v45()
TrT = eng.TrT
n = TrT.shape[0]
print("dtype", TrT.dtype, "nnz", TrT.nnz, flush=True)

def split_rows(M, nth):
    n_ = M.shape[0]
    lim = np.linspace(0, n_, nth + 1, dtype=int)
    blocchi = []
    indptr = M.indptr
    for k in range(nth):
        a, b = int(lim[k]), int(lim[k + 1])
        p0, p1 = int(indptr[a]), int(indptr[b])
        blocchi.append((a, b, sp.csr_matrix(
            (M.data[p0:p1], M.indices[p0:p1], indptr[a:b+1] - p0),
            shape=(b - a, M.shape[1]), copy=False)))
    return blocchi

def mv_col(R, nth):
    B = R.shape[1]
    out = np.empty_like(R)
    lim = np.linspace(0, B, nth + 1, dtype=int)
    blocchi = [(int(lim[k]), int(lim[k+1])) for k in range(nth) if lim[k+1] > lim[k]]
    def work(ab):
        a, b = ab
        out[:, a:b] = TrT @ R[:, a:b]
    with ThreadPoolExecutor(max_workers=len(blocchi)) as ex:
        list(ex.map(work, blocchi))
    return out

def mv_row(R, blocchi_rows, pool):
    out = np.empty_like(R)
    def work(item):
        a, b, M = item
        out[a:b, :] = M @ R
    list(pool.map(work, blocchi_rows))
    return out

rng = np.random.default_rng(2)
for B in [9, 26, 49]:
    E = np.zeros((n, B), dtype=np.float32)
    for j in range(B):
        E[rng.integers(0, n, size=8), j] = np.float32(1 / 8)
    _ = TrT @ E
    for nth in [1, 2, 4, 6, 8]:
        if nth == 1:
            bl = None
            pool = None
        else:
            bl = split_rows(TrT, nth)
            pool = ThreadPoolExecutor(max_workers=nth)
        res_row = []
        res_col = []
        for rep in range(3):
            t0 = time.perf_counter()
            if nth == 1:
                R0 = TrT @ E
            else:
                R0 = mv_row(E, bl, pool)
            res_row.append(1000 * (time.perf_counter() - t0))
            t0 = time.perf_counter()
            if nth == 1:
                R1 = TrT @ E
            else:
                R1 = mv_col(E, nth)
            res_col.append(1000 * (time.perf_counter() - t0))
        if nth > 1:
            if not np.array_equal(R0, R1):
                print("DIFF", B, nth, float(np.max(np.abs(R0 - R1))))
        print(f"B={B:2d} nth={nth} row={statistics.median(res_row):6.1f} ms  col={statistics.median(res_col):6.1f} ms", flush=True)
        if pool is not None:
            pool.shutdown()
