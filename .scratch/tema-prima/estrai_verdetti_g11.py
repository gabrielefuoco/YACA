"""estrai_verdetti_g11.py — verdetti riga per riga e per profilo dai report della tornata g11."""
import re, json, pathlib, collections, statistics as st

R = pathlib.Path("C:/Users/gabri/.herdr/slaves/reports")
FILES = ["ef789943-5584-4037-8f9f-1e771ffebcd2", "5d6c3104-6acd-44fb-aa09-13d757fddf31",
         "e0e09057-fada-41be-b045-75cf2ddb2719", "2c96a547-bca3-4a77-a15d-ef8bafb2a0d2",
         "c60dc3a0-dd93-4680-b848-9f8af7dcc255"]

prof_tot = {}
righe = []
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
        mr = re.match(r"^\s*(?:[-*]\s*)?«(.+?)»\s*(?:\(\d+\))?\s*(B|V|S)\b\s*(?:—|–|-)?\s*(.*)$", riga)
        if mr and cur:
            righe.append({"profilo": cur, "nome": mr.group(1), "v": mr.group(2), "motivo": mr.group(3).strip()[:200]})

print("profili:", len(prof_tot), "· righe verdette:", len(righe))
tot = [sum(v[i] for v in prof_tot.values()) for i in range(3)]
t = sum(tot)
print(f"TOTALE: {t} righe -> B {tot[0]} ({100*tot[0]/t:.1f}%) · V {tot[1]} ({100*tot[1]/t:.1f}%) · S {tot[2]} ({100*tot[2]/t:.1f}%)")
for nome, rng in (("congruo", range(1, 11)), ("misto", range(11, 21)), ("random", range(21, 41))):
    b = sum(prof_tot[i][0] for i in rng if i in prof_tot); v = sum(prof_tot[i][1] for i in rng if i in prof_tot); s = sum(prof_tot[i][2] for i in rng if i in prof_tot)
    tt = b + v + s
    print(f"  {nome:8s}: {tt:4d} righe  {100*b/tt:5.1f} / {100*v/tt:5.1f} / {100*s/tt:5.1f}")
g10 = json.load(open(".scratch/tema-prima/verdetti_g11.json", encoding="utf-8"))["prof"]
sc = [100*prof_tot[i][0]/sum(prof_tot[i]) - 100*g10[str(i)][0]/sum(g10[str(i)]) for i in prof_tot if str(i) in g10]
print(f"appaiato g10→g11 (n={len(sc)}): migliorati {sum(1 for x in sc if x>2)} · peggiorati {sum(1 for x in sc if x<-2)} · mediana {st.median(sc):+.1f}")
sbag = [r for r in righe if r["v"] == "S"]
print(f"\nSBAGLIATE elencate: {len(sbag)} (conteggio {tot[2]})")
print("nomi più frequenti:", collections.Counter(r["nome"] for r in sbag).most_common(20))
for r in sorted(sbag, key=lambda x: (x["profilo"], x["nome"])):
    print(f"  P{r['profilo']:02d} «{r['nome']}» — {r['motivo'][:100]}")
json.dump({"prof": prof_tot, "righe": righe}, open(".scratch/tema-prima/verdetti_g12.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
