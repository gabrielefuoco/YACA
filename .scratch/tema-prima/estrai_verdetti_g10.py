"""estrai_verdetti_g10.py — verdetti riga per riga e per profilo dai report della tornata g10."""
import re, json, pathlib, collections, statistics as st

R = pathlib.Path("C:/Users/gabri/.herdr/slaves/reports")
FILES = ["a2736e52-3cfc-4492-b52e-14b1dcdc58a5", "3bb508f4-1659-4f8a-bd51-16224aaa7f1f",
         "3787bd83-aa33-4b72-9b88-035db7d5b1b0", "e8eb94e6-1c6b-41db-ad48-b8d9f3d5c942",
         "cfd206e6-2c47-4d86-a0c5-b69d9fcaf95d"]

prof_tot = {}
righe_verdette = []
for f in FILES:
    t = (R / f"{f}.md").read_text(encoding="utf-8", errors="replace")
    cur = None
    for riga in t.splitlines():
        mh = re.match(r"^#{2,4}\s*(?:Profilo\s*)?P?(\d{1,2})\b", riga)
        if mh and 1 <= int(mh.group(1)) <= 40 and ("righe" in riga or "/" in riga):
            cur = int(mh.group(1))
            for pat in (
                r"(\d+)\s*BUONE?\s*/\s*(\d+)\s*VAGHE?\s*/\s*(\d+)\s*SBAGLIAT[AE]?",
                r"B\s*(\d+)\s*/\s*V\s*(\d+)\s*/\s*S\s*(\d+)",
                r"(\d+)\s*B\s*/\s*(\d+)\s*V\s*/\s*(\d+)\s*S",
            ):
                mc = re.search(pat, riga, re.I)
                if mc:
                    prof_tot[cur] = tuple(int(mc.group(k)) for k in (1, 2, 3))
                    break
            continue
        mr = re.match(r"^\s*[-*]\s*«(.+?)»\s*(?:\(\d+\))?\s*(B|V|S)\b\s*(?:—|–|-)?\s*(.*)$", riga)
        if mr and cur:
            righe_verdette.append({"profilo": cur, "nome": mr.group(1), "v": mr.group(2),
                                   "motivo": mr.group(3).strip()[:200]})

print("profili:", len(prof_tot), "· righe verdette:", len(righe_verdette))
tot = [sum(v[i] for v in prof_tot.values()) for i in range(3)]
t = sum(tot)
print(f"TOTALE: {t} righe -> B {tot[0]} ({100*tot[0]/t:.1f}%) · V {tot[1]} ({100*tot[1]/t:.1f}%) · S {tot[2]} ({100*tot[2]/t:.1f}%)")
for nome, rng in (("congruo", range(1, 11)), ("misto", range(11, 21)), ("random", range(21, 41))):
    b = sum(prof_tot[i][0] for i in rng if i in prof_tot); v = sum(prof_tot[i][1] for i in rng if i in prof_tot); s = sum(prof_tot[i][2] for i in rng if i in prof_tot)
    tt = b + v + s
    print(f"  {nome:8s}: {tt:4d} righe  {100*b/tt:5.1f} / {100*v/tt:5.1f} / {100*s/tt:5.1f}")
# confronto appaiato con g8
v8 = json.load(open(".scratch/tema-prima/verdetti_g7_g8.json"))["g8"]
sc = [100*prof_tot[i][0]/sum(prof_tot[i]) - 100*v8[str(i)][0]/sum(v8[str(i)]) for i in prof_tot if str(i) in v8]
print(f"appaiato g8→g10 (n={len(sc)}): migliorati {sum(1 for x in sc if x>2)} · peggiorati {sum(1 for x in sc if x<-2)} · mediana {st.median(sc):+.1f}")
sbagliate = [r for r in righe_verdette if r["v"] == "S"]
print(f"\nrighe SBAGLIATE elencate dai valutatori: {len(sbagliate)} (il conteggio dice {tot[2]})")
by = collections.Counter(r["nome"] for r in sbagliate)
print("nomi più ricorrenti fra le SBAGLIATE:", by.most_common(12))
for r in sbagliate[:40]:
    print(f"  P{r['profilo']:02d} «{r['nome']}» — {r['motivo'][:110]}")
json.dump({"prof": prof_tot, "righe": righe_verdette}, open(".scratch/tema-prima/verdetti_g10.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
