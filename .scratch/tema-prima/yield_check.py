"""yield_check.py — l'estimatore dei blueprint contro le righe OTTENUTE (ticket 26).

    py -3 .scratch/tema-prima/yield_check.py [n_profili]

Stampa, per ogni (profilo, medium) e per i primi `n_profili` profili del banco: blueprint,
attese (post-deduplica), morte al gate di massa, passate al cancello, scelte, righe servite con
un concetto. L'errore mediano dichiarato nel report viene da qui.
"""
from __future__ import annotations
import json, pathlib, statistics, sys, time
sys.path.insert(0, "services")
from graph.servizio import get_engine_v45
from graph.interessi import scaffali
from graph import parametri as P

SRC = pathlib.Path(".scratch/profili_sintetici")


def main() -> int:
    n_prof = int(sys.argv[1]) if len(sys.argv) > 1 else 10
    eng = get_engine_v45()
    righe = []
    for f in sorted(SRC.glob("profilo_*.json"))[:n_prof]:
        p = json.load(open(f, encoding="utf-8"))
        for med in ("movie", "series"):
            d = {}
            t0 = time.perf_counter()
            shs = scaffali(engine=eng, semi=p["semi"], medium=med, n=16, cap=100, diagnostica=d)
            dt = time.perf_counter() - t0
            y = dict(d.get("concetti_yield") or {})
            servite = len(shs)
            conc = sum(1 for sh in shs if getattr(sh, "_concetto_col", None) is not None)
            righe.append((f.stem, med, y, servite, conc, dt))
            print(f"{f.stem:20s} {med:6s} bp={y.get('blueprint', 0):3d} "
                  f"attese={y.get("attese_calibrate", 0):6.2f} (grezzo {y.get("attese_distinte", 0):6.2f}) morti_massa={y.get('morti_massa', 0):3d} "
                  f"al_cancello={y.get('al_cancello', 0):3d} scelti={y.get('scelti', 0):3d} "
                  f"servite={servite:3d} concetti_serviti={conc:3d} {dt*1000:.0f} ms")
    if righe:
        err = [(y.get("attese_calibrate", 0.0) - servite) / max(servite, 1)
               for _s, _m, y, servite, _c, _d in righe if y.get("attese_calibrate")]
        if err:
            print(f"\nerrore relativo (attese-servite)/servite: mediana {statistics.median(abs(e) for e in err):.2f} "
                  f"· media {statistics.mean(err):+.2f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
