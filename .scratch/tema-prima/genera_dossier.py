"""genera_dossier.py — i dossier ciechi del banco, con la cartella di uscita parametrica.

Stessa forma di `.scratch/genera_dossier_sintetici.py` (stessi profili, stesso `cap=100`, `n=16`),
con tre differenze chieste dal ticket 06:

  1. la cartella di uscita si sceglie (`--out`), cosi' il «prima» e il «dopo» convivono e la
     tornata in cieco puo' essere rifatta due volte sugli stessi profili;
  2. NON tocca `CLUSTERING_PROVA_PONTE`, che il ticket 02 ha ritirato: i dossier si generano con
     il DEFAULT del codice, qualunque esso sia (ed e' quello che va in produzione);
  3. richiede `YACA_TRANSIZIONE_PATH` = `pota100-lineare.npz` come in produzione e si ferma se
     non c'e': il baseline precedente girava con `pota16` e non era confrontabile sui titoli.

    export YACA_TRANSIZIONE_PATH=services/graph/data/v46-transizione/pota100-lineare.npz
    py -3 .scratch/tema-prima/genera_dossier.py --out .scratch/valutazione_sintetica/dopo
"""
from __future__ import annotations

import json
import os
import pathlib
import sys

sys.path.insert(0, "services")

import graph.canon as K  # noqa: E402
from graph.interessi import scaffali  # noqa: E402
from graph.servizio import get_engine_v45, get_vicini_affinita  # noqa: E402

SRC = pathlib.Path(".scratch/profili_sintetici")

args = sys.argv[1:]
out_dir = pathlib.Path(".scratch/valutazione_sintetica/dopo")
if "--out" in args:
    out_dir = pathlib.Path(args[args.index("--out") + 1])
out_dir.mkdir(parents=True, exist_ok=True)

if "pota100-lineare" not in os.environ.get("YACA_TRANSIZIONE_PATH", ""):
    raise SystemExit(
        "Manca YACA_TRANSIZIONE_PATH=pota100-lineare.npz: i dossier con pota16 non sono "
        "confrontabili con la produzione (ticket 06)."
    )

meta = K.metadati()
TIT = meta["TIT"]
ANNO = meta["ANNO"]
engine = get_engine_v45()
W = get_vicini_affinita()
_, row_of, _, _ = K.titoli()
indice = {x["id"]: x for x in json.load(open(SRC / "_indice.json", encoding="utf-8"))}
ordinati = sorted(int(f.stem.split("_")[1]) for f in SRC.glob("profilo_*.json"))

for n in ordinati:
    p = json.load(open(next(SRC.glob(f"profilo_{n:02d}_*.json")), encoding="utf-8"))
    righe = []
    for med in ("movie", "series"):
        semi_med = [s for s in p["semi"] if str(s["key"]).startswith("tv:") == (med == "series")]
        if not semi_med:
            continue
        for s in scaffali(engine=engine, semi=p["semi"], medium=med, n=16, cap=100):
            righe.append((med, s))
    per_tipo: dict[str, list[str]] = {}
    for s in p["semi"]:
        r = row_of.get(s["key"])
        if r is not None:
            per_tipo.setdefault(s["tipo"], []).append(f"{TIT[r]} ({int(ANNO[r])})")
    f = out_dir / f"profilo_{n:02d}_{p['gruppo']}.md"
    with f.open("w", encoding="utf-8") as fh:
        fh.write(f"# Profilo sintetico {n:02d} — gruppo **{p['gruppo']}**\n\n")
        fh.write(f"Costruito da questi cataloghi YACA ({len(p['cataloghi'])}): "
                 + ", ".join(c["nome"] for c in p["cataloghi"]) + ".\n\n")
        fh.write(f"**Cosa ha visto (180 titoli: {len(per_tipo.get('loved', []))} amati, "
                 f"{len(per_tipo.get('liked', []))} piaciuti, {len(per_tipo.get('library', []))} in lista, "
                 f"{len(per_tipo.get('watched', []))} visti)**\n\n")
        for tipo in ("loved", "liked", "library", "watched"):
            if per_tipo.get(tipo):
                fh.write(f"- {tipo}: " + "; ".join(per_tipo[tipo]) + "\n")
        fh.write("\n## Le righe che gli proponiamo\n\n")
        for med, s in righe:
            semi_txt = ", ".join(str(x.get("titolo")) for x in (s.semi_rappresentativi or [])[:4])
            titoli = [f"{TIT[row_of[t['key']]]} ({int(ANNO[row_of[t['key']]])})"
                      for t in s.titoli[:12] if t.get("key") in row_of]
            fh.write(f"### [{med}] «{s.nome}»  (fonte: {s.nome_fonte}, confidenza {s.confidenza:.2f}, "
                     f"{len(s.titoli)} titoli)\n")
            fh.write(f"Costruita a partire da: {semi_txt}\n\nContiene: " + "; ".join(titoli) + "\n\n")
    print(f"  {n:02d} {p['gruppo']:7s} -> {len(righe)} righe", flush=True)
print("fatto:", out_dir)
