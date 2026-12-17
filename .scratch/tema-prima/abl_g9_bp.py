"""Ablazione giri 9 su 5 profili: BLUEPRINT_MAX x CONCETTI_QUOTA_CANDIDATI -> righe, colonne PPR, tempo."""
import json
import sys
import time
from collections import defaultdict

sys.path.insert(0, "services")

import graph.camminata as cam
import graph.interessi as I
import graph.parametri as P
from graph.servizio import get_engine_v45

cols_tot = [0]
cols_call = [0]

orig_ppr = cam.ppr_multi

def wrap(Tr, E, **kw):
    cols_tot[0] += E.shape[1]
    cols_call[0] += E.shape[1]
    return orig_ppr(Tr, E, **kw)

cam.ppr_multi = wrap

engine = get_engine_v45()
files = ["01_congruo", "05_congruo", "11_misto", "22_random", "35_random"]
prof = [json.load(open(f".scratch/profili_sintetici/profilo_{x}.json", encoding="utf-8")) for x in files]

# warmup
I.scaffali(engine=engine, semi=prof[0]["semi"], medium="movie", n=16, cap=100)

configs = [
    ("base 32/0.50", 32, 0.50),
    ("bp24 24/0.50", 24, 0.50),
    ("bp16 16/0.50", 16, 0.50),
    ("bp08 08/0.50", 8, 0.50),
    ("q35 32/0.35", 32, 0.35),
    ("q25 32/0.25", 32, 0.25),
    ("bp16q35 16/0.35", 16, 0.35),
]

base_rows = None
for label, bpmax, q in configs:
    P.BLUEPRINT_MAX = bpmax
    P.CONCETTI_QUOTA_CANDIDATI = q
    rows_tot = 0
    cols_tot[0] = 0
    t0 = time.perf_counter()
    det = []
    for name, p in zip(files, prof):
        for med in ("movie", "series"):
            cols_call[0] = 0
            r = I.scaffali(engine=engine, semi=p["semi"], medium=med, n=16, cap=100)
            rows_tot += len(r)
            det.append((name[:8], med[0], len(r), cols_call[0]))
    dt = time.perf_counter() - t0
    if base_rows is None:
        base_rows = rows_tot
    print(f"{label:18s} righe={rows_tot:4d} (delta {rows_tot-base_rows:+d}) colonne={cols_tot[0]:4d} tempo={1000*dt:7.0f} ms", flush=True)
    print("   dettaglio:", det, flush=True)
