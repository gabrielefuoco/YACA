"""dossier_da_dump.py — costruisce i dossier ciechi da un dump di misura (senza rifare le camminate).

    py -3 .scratch/tema-prima/dossier_da_dump.py --dump dump-giro5.json --out .scratch/valutazione_sintetica/dopo5

Il dossier ha la stessa forma dei precedenti (cronologia dei 180 titoli, cataloghi, poi per ogni riga:
nome, fonte, semi, primi 12 titoli con anno). Il gruppo e i cataloghi sono visibili come nei giri
precedenti: cambiarlo adesso romperebbe il confronto con le tornate 1-3.
"""
from __future__ import annotations

import argparse
import collections
import json
import pathlib
import shutil
import sys

sys.path.insert(0, "services")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dump", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--profili", default=".scratch/profili_sintetici")
    args = ap.parse_args()

    import graph.canon as K
    from graph.servizio import get_engine_v45

    engine = get_engine_v45()
    meta = K.metadati()
    TIT = meta["TIT"]
    ANNO = meta["ANNO"]

    dump = json.load(open(args.dump, encoding="utf-8"))
    per_profilo: dict[str, list[dict]] = collections.defaultdict(list)
    for r in dump:
        per_profilo[r["profilo"]].append(r)

    out = pathlib.Path(args.out)
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True, exist_ok=True)

    def titolo(key: str) -> tuple[str, int]:
        r = engine.row_of.get(key)
        return (str(TIT[r]), int(ANNO[r])) if r is not None else (key, 0)

    tot = 0
    for pf in sorted(pathlib.Path(args.profili).glob("profilo_*.json")):
        p = json.load(open(pf, encoding="utf-8"))
        chiave = pf.stem.replace("profilo_", "")
        righe = sorted(per_profilo.get(chiave, []), key=lambda x: (x["medium"], x["pos"]))
        tot += len(righe)
        L = [f"# Profilo sintetico {chiave.split('_')[0]} — gruppo **{p['gruppo']}**\n"]
        cats = ", ".join(c["nome"] for c in p["cataloghi"])
        L.append(f"Costruito da questi cataloghi YACA ({len(p['cataloghi'])}): {cats}.\n")
        per_tipo = collections.defaultdict(list)
        for s in p["semi"]:
            t, a = titolo(s["key"])
            per_tipo[s.get("tipo", "watched")].append(f"{t} ({a})")
        L.append(
            f"**Cosa ha visto ({len(p['semi'])} titoli: {len(per_tipo['loved'])} amati, "
            f"{len(per_tipo['liked'])} piaciuti, {len(per_tipo['library'])} in lista, "
            f"{len(per_tipo['watched'])} visti)**\n"
        )
        for tipo in ("loved", "liked", "library", "watched"):
            if per_tipo[tipo]:
                L.append(f"- {tipo}: " + "; ".join(per_tipo[tipo]) + "\n")
        L.append(f"\n## Le righe che gli proponiamo ({len(righe)} righe)\n")
        for r in righe:
            L.append(f"### [{r['medium']}] «{r['nome']}»  (fonte: {r['nome_fonte']}, {r['size']} semi)")
            L.append("Costruita a partire da: " + ", ".join([s["titolo"] for s in r["semi"]] or ["—"]))
            L.append("")
            L.append(
                "Contiene: "
                + "; ".join(
                    f"{k['titolo']} ({int(ANNO[engine.row_of[k['key']]])})"
                    if k["key"] in engine.row_of
                    else k["titolo"]
                    for k in r["testa"]
                )
                + "\n"
            )
        (out / f"{pf.stem}.md").write_text("\n".join(L), encoding="utf-8")

    print(f"dossier: {len(list(out.glob('*.md')))} · righe: {tot}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
