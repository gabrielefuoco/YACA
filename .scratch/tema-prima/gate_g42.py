"""gate_g42.py — il gate G42 (ticket 42, G11-1) misurato sul dump nuovo.

    py -3 .scratch/tema-prima/gate_g42.py dump-g11a.json [--base dump-g10i.json]

Quattro numeri, tutti dal dump (nessun test adeguato all'esito):
 1. delle 29 righe SBAGLIATE di `verdetti_g10.json` (profilo, nome), quante non ci sono piu'
    (sparita) o ci sono con un CONTENUTO DIVERSO (primi 12 titoli diversi) — gate: >= 23;
 2. 0 titoli `genre=99` (Documentary) o `stand-up comedy` dentro righe di FICTION;
 3. 0 titoli horror dentro righe con la faccetta «leggeri»;
 4. 0 righe chiamate «Autore contemporaneo» / «Classici d'autore» / «Halloween» e 0 fallback
    `perche_hai_visto` su profili con >= 15 semi.
"""
from __future__ import annotations

import collections
import json
import pathlib
import sys

sys.path.insert(0, "services")
sys.path.insert(0, ".scratch/tema-prima")

OUT = pathlib.Path(".scratch/tema-prima")
FICTION_FORBID_GENRES = {99, 10763, 10764, 10767}
FICTION_FORBID_KW = {"stand-up comedy", "stand-up", "comedy special", "concert",
                     "live performance", "making of", "behind the scenes"}
LEGGERI_FORBID = {27, 53, 80}
NOMI_SPENTI = {"Autore contemporaneo", "Classici d'autore", "Halloween"}


def _carica_canone():
    import numpy as np
    import graph.canon as K
    from graph.generi import genere_ids_a_mask
    _keys, row_of, _n, _is_tv = K.titoli()
    m = K.metadati()
    gm = np.asarray(m["GENRE_MASK"], dtype=np.uint32)
    return row_of, gm, genere_ids_a_mask


def _testa_keys(r: dict) -> list[str]:
    return [str(t.get("key") or "") for t in (r.get("testa") or [])[:12]]


def main() -> int:
    args = sys.argv[1:]
    dump_p = OUT / args[0] if not args[0].startswith((".", "/", "C:")) else pathlib.Path(args[0])
    base_p = OUT / "dump-g10i.json"
    if "--base" in args:
        base_p = OUT / args[args.index("--base") + 1]
    rows = json.loads(dump_p.read_text(encoding="utf-8"))
    base = json.loads(base_p.read_text(encoding="utf-8"))
    verd = json.loads((OUT / "verdetti_g10.json").read_text(encoding="utf-8"))
    sbagliate = [r for r in verd["righe"] if r["v"] == "S"]

    def _pid(r) -> str:
        # dump: "01_congruo" -> "1"; verdetti: 1
        return str(int(str(r["profilo"]).split("_")[0]))

    per_p = collections.defaultdict(list)
    for r in rows:
        per_p[((_pid(r)), str(r["nome"]))].append(r)
    base_p_idx = collections.defaultdict(list)
    for r in base:
        base_p_idx[((_pid(r)), str(r["nome"]))].append(r)

    esiti = []
    for s in sbagliate:
        k = (str(int(s["profilo"])), str(s["nome"]))
        ora = per_p.get(k) or []
        prima = base_p_idx.get(k) or []
        if not ora:
            esiti.append((k, "SPARITA", ""))
            continue
        # contenuto cambiato: la testa (primi 12) e' diversa da quella del giro 10
        t_ora = sorted(tuple(_testa_keys(x)) for x in ora)
        t_prima = sorted(tuple(_testa_keys(x)) for x in prima)
        if t_ora != t_prima:
            esiti.append((k, "CAMBIATA", f"{len(prima)}->{len(ora)} righe, testa diversa"))
        else:
            esiti.append((k, "INVARIATA", ""))

    n_ok = sum(1 for _k, e, _ in esiti if e in ("SPARITA", "CAMBIATA"))
    print(f"=== G42 / 1 — le 29 SBAGLIATE del giro 10: {n_ok}/29 sparite o cambiate "
          f"(gate: >= 23)")
    for (pid, nome), esito, nota in esiti:
        print(f"  P{pid:>2s} | {nome!r:38s} | {esito:10s} {nota}")

    row_of, gm, gmask = _carica_canone()
    m_doc = gmask(sorted(FICTION_FORBID_GENRES))

    # 2. documentari / stand-up dentro righe di finzione
    doc_tit = 0
    doc_righe = []
    for r in rows:
        nome = str(r.get("nome") or "")
        if "documentar" in nome.lower() or "true crime" in nome.lower():
            continue        # il documentario DICHIARATO e' il suo tema
        for t in (r.get("testa") or []):
            row = row_of.get(str(t.get("key") or ""))
            g = int(gm[row]) if row is not None else 0
            kw = set(t.get("kws") or ())
            if (g & m_doc) or (kw & FICTION_FORBID_KW):
                doc_tit += 1
                doc_righe.append((r["profilo"], nome, t.get("titolo"), sorted(kw & FICTION_FORBID_KW)))
    print(f"\n=== G42 / 2 — titoli documentary/news/reality/talk o stand-up in righe di fiction: "
          f"{doc_tit} (gate: 0)")
    for x in doc_righe[:10]:
        print("   ", x)

    # 3. horror dentro «leggeri»
    m_leg = gmask(sorted(LEGGERI_FORBID))
    hor = []
    for r in rows:
        nome = str(r.get("nome") or "")
        if "leggeri" not in nome:
            continue
        for t in (r.get("testa") or []):
            row = row_of.get(str(t.get("key") or ""))
            g = int(gm[row]) if row is not None else 0
            if g & m_leg:
                hor.append((r["profilo"], nome, t.get("titolo")))
    print(f"\n=== G42 / 3 — titoli horror/thriller/crime in righe «leggeri»: {len(hor)} (gate: 0)")
    for x in hor[:10]:
        print("   ", x)

    # 4. nomi spenti e fallback su profili caldi
    spenti = [(r["profilo"], r["nome"]) for r in rows if str(r.get("nome") or "") in NOMI_SPENTI]
    fb_caldi = []
    for r in rows:
        if str(r.get("nome_fonte") or "") != "perche_hai_visto":
            continue
        tot = max((int(x.get("semi_profilo_totali") or 0) for x in rows
                   if x["profilo"] == r["profilo"]), default=0)
        if tot >= 15:
            fb_caldi.append((r["profilo"], r["medium"], r["nome"], tot))
    print(f"\n=== G42 / 4 — righe con nome spento (Autore contemporaneo/Classici d'autore/"
          f"Halloween): {len(spenti)} (gate: 0)")
    print(f"=== G42 / 4 — fallback perche_hai_visto su profili >= 15 semi: {len(fb_caldi)} "
          f"(gate: 0)")
    for x in fb_caldi[:10]:
        print("   ", x)

    # quadro del banco
    nominate = [r for r in rows if r["nome_fonte"] != "perche_hai_visto"]
    print(f"\n--- banco: {len(rows)} righe, {len(nominate)} nominate, "
          f"{len(rows) - len(nominate)} fallback, "
          f"{len({r['profilo'] for r in rows})} profili")
    _fac = sum(1 for r in rows
               if any(x in str(r['nome']) for x in ("anni '", "anni 20", "recenti")))
    print(f"    nomi distinti: {len({r['nome'] for r in rows})}, faccette temporali: {_fac}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
