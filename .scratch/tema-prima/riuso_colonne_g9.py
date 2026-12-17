"""Misura riuso potenziale delle colonne PPR fra chiamate (movie/series stesso profilo)."""
import hashlib
import json
import sys
import time

sys.path.insert(0, "services")

import numpy as np
import graph.camminata as cam
import graph.interessi as I
from graph.servizio import get_engine_v45

orig = cam.ppr_multi
chiamate = []

def sig_cols(E):
    out = []
    for j in range(E.shape[1]):
        nz = np.flatnonzero(E[:, j])
        vals = np.ascontiguousarray(E[nz, j])
        h = hashlib.blake2b(nz.astype(np.int64).tobytes() + vals.tobytes(), digest_size=8).hexdigest()
        out.append(h)
    return out

def wrap(Tr, E, **kw):
    t0 = time.perf_counter()
    r = orig(Tr, E, **kw)
    dt = time.perf_counter() - t0
    chiamate.append({"B": E.shape[1], "sig": sig_cols(E), "ms": round(1000*dt, 1)})
    return r

cam.ppr_multi = wrap

engine = get_engine_v45()
files = ["01_congruo", "05_congruo", "11_misto", "22_random", "27_random", "35_random"]
# warmup
p = json.load(open(".scratch/profili_sintetici/profilo_01_congruo.json", encoding="utf-8"))
I.scaffali(engine=engine, semi=p["semi"], medium="movie", n=16, cap=100)
chiamate.clear()

for name in files:
    p = json.load(open(f".scratch/profili_sintetici/profilo_{name}.json", encoding="utf-8"))
    visti = {}
    print(f"\n=== {name} ===")
    for med in ("movie", "series"):
        chiamate.clear()
        t0 = time.perf_counter()
        r = I.scaffali(engine=engine, semi=p["semi"], medium=med, n=16, cap=100)
        dt = 1000*(time.perf_counter()-t0)
        totB = sum(c["B"] for c in chiamate)
        # dedup sighe di tutte le ppr_multi della chiamata
        sighe = [h for c in chiamate for h in c["sig"]]
        uniq = set(sighe)
        if med == "movie":
            base = uniq
            print(f"  {med:7s} righe={len(r):2d} call={len(chiamate)} totB={totB:3d} uniq={len(uniq):3d} t={dt:.0f}ms cols_ms={[c['B'] for c in chiamate]}")
        else:
            riuso = len(uniq & base)
            print(f"  {med:7s} righe={len(r):2d} call={len(chiamate)} totB={totB:3d} uniq={len(uniq):3d} t={dt:.0f}ms "
                  f"riuso_da_movie={riuso}/{len(uniq)} cols_ms={[c['B'] for c in chiamate]}")
