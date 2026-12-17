"""Cronometro per fasi (senza cProfile) su 4 chiamate + conteggio colonne PPR."""
import json
import sys
import time
from collections import defaultdict

sys.path.insert(0, "services")

import graph.camminata as cam
import graph.interessi as I
import graph.tassonomia as T
from graph.runtime import engine as E
from graph.servizio import get_engine_v45

stats = defaultdict(lambda: {"n": 0, "t": 0.0, "info": []})

def wrap(mod, name, key, log_info=None):
    orig = getattr(mod, name)
    def w(*a, **k):
        t0 = time.perf_counter()
        r = orig(*a, **k)
        dt = time.perf_counter() - t0
        st = stats[key]
        st["n"] += 1
        st["t"] += dt
        if log_info:
            st["info"].append(log_info(a, k, dt, r))
        return r
    setattr(mod, name, w)

wrap(cam, "ppr_multi", "ppr_multi", lambda a, k, dt, r: (a[1].shape[1], round(1000*dt, 1)))
wrap(E.Engine, "_seleziona_top_calibrato", "seleziona_top")
wrap(T, "assegna_etichetta_cluster", "assegna")
wrap(T, "nomina_cluster_calibrato", "nomina_cluster")
wrap(T, "valuta_cluster", "valuta")
wrap(I, "cancello_finale_righe", "cancello")
wrap(I, "costruisci_pool", "costruisci_pool")
wrap(I, "calcola_sim_grafo_antihub", "sim_antihub")

engine = get_engine_v45()
FILES = ["01_congruo", "05_congruo", "22_random", "35_random"]
p0 = json.load(open(f".scratch/profili_sintetici/profilo_{FILES[0]}.json", encoding="utf-8"))
t0 = time.perf_counter()
I.scaffali(engine=engine, semi=p0["semi"], medium="movie", n=16, cap=100)
print(f"warmup {1000*(time.perf_counter()-t0):.0f} ms")

calles = []
for name in FILES:
    p = json.load(open(f".scratch/profili_sintetici/profilo_{name}.json", encoding="utf-8"))
    for med in ("movie", "series"):
        calles.append((name, med, p))
calles = calles[:2] + calles[4:6]
tutti = 0.0
for name, med, p in calles:
    for st in stats.values():
        st["n"] = 0; st["t"] = 0.0; st["info"] = []
    t0 = time.perf_counter()
    righe = I.scaffali(engine=engine, semi=p["semi"], medium=med, n=16, cap=100)
    dt = time.perf_counter() - t0
    tutti += dt
    print(f"\n=== {name} {med}: {len(righe)} righe, {1000*dt:.0f} ms ===")
    for k, st in stats.items():
        extra = st["info"] if k == "ppr_multi" else ""
        print(f"  {k:16s} n={st['n']:4d} tot={1000*st['t']:7.0f} ms  {extra}")
print(f"\nTOTALE 4 chiamate: {1000*tutti:.0f} ms  media {1000*tutti/4:.0f} ms")
