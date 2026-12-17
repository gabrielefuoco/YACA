"""_diff_dump.py — confronta due dump di misura.py riga per riga, ignorando `ms`.

    py -3 .scratch/tema-prima/_diff_dump.py dump-orf51off.json dump-g13b.json
"""
from __future__ import annotations

import json
import sys


def _norm(d: dict) -> dict:
    out = {}
    for r in d.get("righe", d if isinstance(d, list) else []):
        if not isinstance(r, dict):
            continue
        k = (str(r.get("profilo")), str(r.get("medium")), str(r.get("nome")), str(r.get("catalog_id")))
        rr = {kk: vv for kk, vv in r.items() if kk not in ("ms",)}
        out.setdefault(k, []).append(rr)
    return out


def main() -> int:
    a = json.load(open(sys.argv[1], encoding="utf-8"))
    b = json.load(open(sys.argv[2], encoding="utf-8"))
    ka, kb = set(a.keys()), set(b.keys())
    print("chiavi top-level A:", sorted(ka), "B:", sorted(kb))
    na, nb = _norm(a), _norm(b)
    sa, sb = set(na), set(nb)
    print(f"righe: {sum(len(v) for v in na.values())} vs {sum(len(v) for v in nb.values())} · "
          f"chiavi {len(sa)} vs {len(sb)}")
    solo_a = sorted(sa - sb)
    solo_b = sorted(sb - sa)
    print(f"solo in A ({len(solo_a)}):")
    for k in solo_a[:40]:
        print("   +", k)
    print(f"solo in B ({len(solo_b)}):")
    for k in solo_b[:40]:
        print("   -", k)
    diff = 0
    for k in sorted(sa & sb):
        if json.dumps(na[k], sort_keys=True) != json.dumps(nb[k], sort_keys=True):
            diff += 1
            if diff <= 10:
                print("  DIVERSO", k)
                for f in sorted(set(na[k][0]) | set(nb[k][0])):
                    x, y = na[k][0].get(f), nb[k][0].get(f)
                    if json.dumps(x, sort_keys=True) != json.dumps(y, sort_keys=True):
                        print(f"     {f}: A={str(x)[:120]} B={str(y)[:120]}")
    print(f"righe con campi diversi: {diff}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
