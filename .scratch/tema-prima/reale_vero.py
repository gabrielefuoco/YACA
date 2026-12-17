"""reale_vero.py — le righe del profilo VERO (REOZrGNRr3) dal payload che manda l'app.

`.scratch/payload_reale.json` e' lo snapshot preso dal server (`/tmp/payload_reale.json`): 21 semi
film + 41 semi serie, con tipo (loved/liked/watched/library), plays e ultima visione in ms.

    py -3 .scratch/tema-prima/reale_vero.py [--param NOME=valore] [--json file.json]

Stampa, per medium, ogni riga servita: nome, fonte, quanti semi, etichetta di tema e i primi 6 titoli.
"""
from __future__ import annotations

import json
import sys
import time

sys.path.insert(0, "services")

import graph.canon as K  # noqa: E402
import graph.parametri as P  # noqa: E402
from graph.interessi import scaffali  # noqa: E402
from graph.servizio import get_engine_v45  # noqa: E402


def main() -> int:
    args = sys.argv[1:]
    i = 0
    while i < len(args):
        if args[i] == "--param":
            nome, _, valore = args[i + 1].partition("=")
            attuale = getattr(P, nome, None)
            if isinstance(attuale, bool):
                nuovo: object = valore.lower() in ("1", "true", "si", "yes", "on")
            elif isinstance(attuale, int):
                nuovo = int(valore)
            elif isinstance(attuale, float):
                nuovo = float(valore)
            else:
                nuovo = valore
            setattr(P, nome, nuovo)
            i += 2
            continue
        i += 1

    engine = get_engine_v45()
    TIT = K.metadati()["TIT"]
    payload = json.load(open(".scratch/payload_reale.json", encoding="utf-8"))
    adesso_ms = time.time() * 1000.0
    out = {"profilo": payload["owners"], "media": {}}
    for med, blocco in payload["media"].items():
        m_type = "series" if med == "series" else "movie"
        pref = "tv" if m_type == "series" else "movie"
        semi = []
        for tid in blocco["seeds"]:
            key = f"{pref}:{int(tid)}"
            if key not in engine.row_of:
                continue
            voce = {
                "key": key,
                "tipo": blocco["tipi"].get(tid, "watched"),
                "plays": float(blocco.get("plays", {}).get(tid, 1.0)),
                "medium": m_type,
            }
            ts = blocco.get("ultimaVisione", {}).get(tid)
            if ts:
                voce["eta_giorni"] = max(0.0, (adesso_ms - float(ts)) / 86_400_000.0)
            semi.append(voce)
        righe = scaffali(engine=engine, semi=semi, medium=m_type, n=16, cap=100)
        print(f"\n=== {m_type} — {len(semi)} semi in canone su {len(blocco['seeds'])} · "
              f"{len(righe)} righe servite ===")
        righe_out = []
        for sh in righe:
            titoli = [str(TIT[engine.row_of[k]]) for k in sh.top20_keys[:6]]
            marca = " [mini]" if getattr(sh, "is_miniriga", False) else ""
            print(f"  {sh.nome!r:46s} fonte={sh.nome_fonte:16s} semi={sh.size}{marca}")
            print(f"      tema={(getattr(sh, 'tema', None) or '-')!s:28s} | " + " · ".join(titoli))
            righe_out.append({"nome": sh.nome, "fonte": sh.nome_fonte, "size": sh.size,
                              "tema": getattr(sh, "tema", None),
                              "mini": bool(getattr(sh, "is_miniriga", False)),
                              "titoli": titoli})
        out["media"][m_type] = righe_out
    if "--json" in args:
        path = args[args.index("--json") + 1]
        json.dump(out, open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print(f"\nscritto {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
