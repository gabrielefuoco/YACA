"""Quante righe del giro 12 NON ci sono piu' nel giro 13, distinte fra RINOMINATE e PERSE.

Confronto per CONTENUTO (profilo + medium + semi della riga + titoli della testa), non per nome:
una riga che ha cambiato nome non e' una riga persa.
"""
from __future__ import annotations
import collections, json, pathlib, sys

OUT = pathlib.Path(".scratch/tema-prima")
old = json.loads((OUT / "dump-ver46.json").read_text(encoding="utf-8"))
new = json.loads((OUT / "dump-g13a.json").read_text(encoding="utf-8"))
verd = json.loads((OUT / "verdetti_g12.json").read_text(encoding="utf-8"))


def pid(r):
    return str(int(str(r["profilo"]).split("_")[0]))


def tk(r):
    return [str(t.get("key") or "") for t in (r.get("testa") or [])[:12]]


def semi(r):
    return {str(s.get("key") or "") for s in (r.get("semi") or [])}


verd_by = collections.defaultdict(list)
for v in verd["righe"]:
    verd_by[(str(int(v["profilo"])), str(v["nome"]))].append(v["v"])

new_by_pm = collections.defaultdict(list)
for r in new:
    new_by_pm[(pid(r), r["medium"])].append(r)
old_by_pm = collections.defaultdict(list)
for r in old:
    old_by_pm[(pid(r), r["medium"])].append(r)

usati_new = set()
perdute = []
rinominate = []
for r in old:
    k = (pid(r), r["nome"])
    if any(x["nome"] == r["nome"] for x in new_by_pm[(pid(r), r["medium"])]):
        continue  # nome ancora presente in quel profilo/medium
    v = "/".join(verd_by.get(k, ["?"]))
    ts = set(tk(r))
    ss = semi(r)
    migliore = None
    for j, cand in enumerate(new_by_pm[(pid(r), r["medium"])]):
        if (pid(r), r["medium"], j) in usati_new:
            continue
        ov = len(ts & set(tk(cand))) / max(len(ts), 1)
        ovs = len(ss & semi(cand)) / max(len(ss), 1)
        score = max(ov, ovs)
        if score >= 0.5 and (migliore is None or score > migliore[0]):
            migliore = (score, j, cand)
    if migliore is not None:
        usati_new.add((pid(r), r["medium"], migliore[1]))
        rinominate.append((pid(r), r["medium"], r["nome"], v, migliore[2]["nome"],
                           round(migliore[0], 2)))
    else:
        perdute.append((pid(r), r["medium"], r["nome"], v))

print(f"RINOMINATE (stessa riga, altro nome): {len(rinominate)}")
for x in sorted(rinominate, key=lambda x: (x[3], int(x[0]), x[2])):
    print(f"  P{int(x[0]):02d} {x[1]:6s} «{x[2]}» [{x[3]}] -> «{x[4]}» (somiglianza {x[5]})")

print(f"\nPERSE (nessuna riga corrispondente): {len(perdute)}")
cnt = collections.Counter(x[3] for x in perdute)
print("  per verdetto g12:", dict(cnt))
for x in sorted(perdute, key=lambda x: (x[3], int(x[0]), x[2])):
    print(f"  P{int(x[0]):02d} {x[1]:6s} «{x[2]}» [{x[3]}]")

nuove = []
for r in new:
    k = (pid(r), r["nome"])
    if not any(x["nome"] == r["nome"] for x in old_by_pm[(pid(r), r["medium"])]):
        nuove.append((pid(r), r["medium"], r["nome"]))
print(f"\nNUOVE (nome non presente nel giro 12 nello stesso profilo/medium): {len(nuove)}")
for x in sorted(nuove, key=lambda x: (int(x[0]), x[1], x[2])):
    print(f"  P{int(x[0]):02d} {x[1]:6s} «{x[2]}»")
