"""Profilazione del banco (ticket 37): 4 chiamate, top 12 cumtime/tottime per chiamata e aggregate."""
import cProfile
import io
import json
import pstats
import sys
import time

sys.path.insert(0, "services")

from graph.interessi import scaffali
from graph.servizio import get_engine_v45

engine = get_engine_v45()

FILES = ["01_congruo", "05_congruo", "22_random", "35_random"]

# warm-up (fuori profilo)
p0 = json.load(open(".scratch/profili_sintetici/profilo_01_congruo.json", encoding="utf-8"))
t0 = time.perf_counter()
scaffali(engine=engine, semi=p0["semi"], medium="movie", n=16, cap=100)
print(f"warmup {1000*(time.perf_counter()-t0):.0f} ms", flush=True)

calles = []
for name in FILES:
    p = json.load(open(f".scratch/profili_sintetici/profilo_{name}.json", encoding="utf-8"))
    for med in ("movie", "series"):
        calles.append((name, med, p))

# 4 chiamate: 2 profili x 2 medium
calles = calles[:2] + calles[4:6]
agg = pstats.Stats()
for name, med, p in calles:
    pr = cProfile.Profile()
    t0 = time.perf_counter()
    pr.enable()
    righe = scaffali(engine=engine, semi=p["semi"], medium=med, n=16, cap=100)
    pr.disable()
    dt = time.perf_counter() - t0
    print(f"\n=== {name} {med}: {len(righe)} righe, {1000*dt:.0f} ms ===")
    s = io.StringIO()
    st = pstats.Stats(pr, stream=s).sort_stats("cumulative")
    st.print_stats(12)
    print(s.getvalue())
    s = io.StringIO()
    st = pstats.Stats(pr, stream=s).sort_stats("tottime")
    st.print_stats(12)
    print("--- tottime ---")
    print(s.getvalue())
    agg.add(pr)

print("\n=== AGGREGATE 4 chiamate — cumtime ===")
agg.sort_stats("cumulative").print_stats(15)
print("\n=== AGGREGATE 4 chiamate — tottime ===")
agg.sort_stats("tottime").print_stats(15)
