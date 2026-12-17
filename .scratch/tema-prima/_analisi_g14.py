"""_analisi_g14.py — righe nuove e perse (per profilo+medium+nome) del giro 14 contro `g13b`.

    py -3 .scratch/tema-prima/_analisi_g14.py g14v1
    py -3 .scratch/tema-prima/_analisi_g14.py g14v2
"""
from __future__ import annotations

import collections
import json
import pathlib
import sys

OUT = pathlib.Path(".scratch/tema-prima")


def _pid(r) -> int:
    return int(str(r["profilo"]).split("_")[0])


def _key(r):
    return (_pid(r), str(r.get("medium") or ""), str(r["nome"]))


def main() -> int:
    tag = sys.argv[1] if len(sys.argv) > 1 else "g14v1"
    base = json.loads((OUT / "dump-g13b.json").read_text(encoding="utf-8"))
    new = json.loads((OUT / f"dump-{tag}.json").read_text(encoding="utf-8"))
    v13 = json.loads((OUT / "verdetti_g13.json").read_text(encoding="utf-8"))
    verd = {}
    for v in v13["righe"]:
        verd.setdefault((int(v["profilo"]), str(v["nome"])), []).append(v["v"])

    kb = collections.Counter(_key(r) for r in base)
    kn = collections.Counter(_key(r) for r in new)
    perse = sorted((k, kb[k] - kn.get(k, 0)) for k in kb if kn.get(k, 0) < kb[k])
    nuove = sorted((k, kn[k] - kb.get(k, 0)) for k in kn if kb.get(k, 0) < kn[k])
    print(f"=== {tag}: {len(new)} righe (base {len(base)})")
    print(f"  righe perse (profilo,medium,nome): {sum(n for _, n in perse)} · nuove: {sum(n for _, n in nuove)}")
    cp = collections.Counter()
    for (p, m, nome), n in perse:
        for _ in range(n):
            cp["/".join(verd.get((p, nome), ["?"]))] += 1
    print("  perse per verdetto giro 13:", dict(cp))
    print("\n  PERSE:")
    for (p, m, nome), n in perse:
        v = "/".join(verd.get((p, nome), ["(nuova-g13)"]))
        print(f"    P{p:02d} {m:6s} «{nome}» x{n} [{v}]")
    print("\n  NUOVE:")
    for (p, m, nome), n in nuove:
        print(f"    P{p:02d} {m:6s} «{nome}» x{n}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
