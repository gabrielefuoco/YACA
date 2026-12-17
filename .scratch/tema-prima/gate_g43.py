"""gate_g43.py — il gate G43 (ticket 43, G11-2) misurato sul dump.

    py -3 .scratch/tema-prima/gate_g43.py dump-g11c.json [--base dump-g11b.json]

1. `X_struct` tematica: per ogni concetto della tavola V2, quante righe ha generato; il gate
   chiede >= 12 concetti su 26 con >= 3 righe;
2. righe totali: +55/+85 sul banco del ticket 42 (`dump-g11b.json` = 506);
3. 0 righe nominate con studi multi-genere (MAPPA, Toei, Madhouse, Blumhouse, A24, Marvel...);
4. 0 `broad` nudi residui — lo STRATO e' quello del dump (`sh.anime`), la stessa definizione
   unica di `tassonomia.strato_riga`.
"""
from __future__ import annotations

import collections
import json
import pathlib
import sys

sys.path.insert(0, "services")
sys.path.insert(0, ".scratch/tema-prima")

from graph import tassonomia as T  # noqa: E402
from graph.etichette_kw import ETICHETTE_KW  # noqa: E402
from graph.strutturali import CONCETTI_STRUTTURALI_V2  # noqa: E402

OUT = pathlib.Path(".scratch/tema-prima")
STUDI_SPENTI = ("Anime MAPPA", "Anime Toei", "Anime Madhouse", "Kyoto Animation",
                "Production I.G", "Blumhouse", "A24", "Marvel Studios", "Legendary",
                "Syncopy")


def main() -> int:
    args = sys.argv[1:]
    dump_p = OUT / args[0] if not args[0].startswith((".", "/", "C:")) else pathlib.Path(args[0])
    base_p = OUT / "dump-g11b.json"
    if "--base" in args:
        base_p = OUT / args[args.index("--base") + 1]
    rows = json.loads(dump_p.read_text(encoding="utf-8"))
    base = json.loads(base_p.read_text(encoding="utf-8"))

    cnt = collections.Counter(r["nome"] for r in rows)
    print("=== G43 / 1 — `X_struct` tematica: righe per concetto (26 concetti)")
    n3 = 0
    for c in CONCETTI_STRUTTURALI_V2:
        v = int(cnt.get(c.nome, 0))
        n3 += int(v >= 3)
        print(f"  {v:3d}  {c.nome}")
    print(f"  concetti con >= 3 righe: {n3}/26 (gate: >= 12)")
    print(f"  righe strutturali totali: {sum(int(cnt.get(c.nome, 0)) for c in CONCETTI_STRUTTURALI_V2)}")

    print(f"\n=== G43 / 2 — righe: {len(rows)} contro {len(base)} del ticket 42 "
          f"({len(rows) - len(base):+d}; gate: +55/+85)")

    brutti = [(r["profilo"], r["nome"]) for r in rows
              if any(s in str(r.get("nome") or "") for s in STUDI_SPENTI)]
    print(f"\n=== G43 / 3 — righe con studi multi-genere: {len(brutti)} (gate: 0)")
    for x in brutti[:10]:
        print("   ", x)

    # 4. broad nudi residui, con lo strato del dump (`anime`)
    rev: dict[str, list[str]] = collections.defaultdict(list)
    for kw, lab in ETICHETTE_KW.items():
        rev[str(lab)].append(str(kw))
    nudi = []
    for r in rows:
        nome = str(r.get("nome") or "")
        parti = T.parti_del_nome(nome)
        if len(parti) >= 2:
            continue
        st = f"{'series' if r['medium'] in ('series', 'tv') else 'movie'}_" \
             f"{'anime' if r.get('anime') else 'live'}"
        for kw in rev.get(parti[0] if parti else "", ()):
            if T.largo_nudo(kw, st):
                nudi.append((r["profilo"], r["medium"], nome, st))
                break
    print(f"\n=== G43 / 4 — `broad` nudi residui (strato del dump): {len(nudi)} (gate: 0)")
    for x in nudi[:12]:
        print("   ", x)

    # quadro
    import collections as C
    print("\n--- nomi per fonte:", C.Counter(r["nome_fonte"] for r in rows))
    print("    nomi distinti:", len({r["nome"] for r in rows}),
          "· profili:", len({r["profilo"] for r in rows}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
