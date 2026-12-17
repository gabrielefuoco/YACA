"""conferme.py — IL BUCO DELLE CONFERME (ticket 24): `conferme` dice la stessa cosa del nome?

Perche' esiste. `conferme` e' il campo che il dump registra per ogni riga (quanti dei primi 5
titoli serviti provano il nome) ed e' quello che la guardia usa per ammettere o ripescare una riga.
Fino al giro 4 la guardia lo calcolava da percorsi diversi a seconda della riga — il tema quando
c'era un tema, il fatto strutturale quando il tema dava solo un formato, il canale della ripescata —
mentre l'audit (ticket 20) lo calcola **sempre** dal testo del nome. Il risultato: **72 righe su
491** dichiaravano un numero e ne mostravano un altro.

Questo script e' il confronto, riga per riga, e serve anche alla diagnosi: per ogni riga dice
QUALE percorso l'aveva prodotta (tema / fatto / ripescata / saga), i due numeri, e i titoli.

    py -3 .scratch/tema-prima/conferme.py --dump dump-giro4d.json            # i numeri
    py -3 .scratch/tema-prima/conferme.py --dump dump-giro4d.json --dettaglio
    py -3 .scratch/tema-prima/conferme.py --dump dump-giro4d.json --dump-nomi

Definizione del SUPPORTO LETTERALE (identica a quella dell'audit, ticket 24 punto 1):
  · si spezza il NOME mostrato nelle sue parti (`Anime · Dark fantasy` -> due);
  · per ogni parte si risolvono le keyword dell'etichetta scritta (mappa: `ETICHETTE_KW`; voce di
    tassonomia: le sue `keywords` + la `firma`) — NON il tema della riga;
  · si contano i primi `TESTA_N` titoli serviti che portano almeno una di quelle keyword;
  · un nome composto e' vero quanto la sua parte piu' debole (`min`), come nell'audit.
  · una parte che si prova con un FATTO strutturale (regista/studio) e non con una keyword si
    dichiara `struttura`: il confronto e' allora fra `conferme` e il fatto, non con le keyword.

La funzione di produzione che chiude il buco e' `tassonomia.conferme_del_nome`: questo script, dopo
il ticket 24, puo' usarla (`--via-funzione`) e deve dare lo stesso numero dell'audit.
"""
from __future__ import annotations

import argparse
import collections
import json
import pathlib
import sys

sys.path.insert(0, "services")

import graph.canon as K  # noqa: E402
from graph.etichette_kw import ETICHETTE_KW  # noqa: E402
from graph.tassonomia import TASSONOMIA_36, conferme_del_nome  # noqa: E402

sys.path.insert(0, ".scratch/tema-prima")
import audit as _A  # noqa: E402  (il fatto strutturale si legge con lo stesso arricchimento dell'audit)

arricchisci = _A.arricchisci

OUT = pathlib.Path(".scratch/tema-prima")
SEP = " · "
TESTA_N = 5


# ----------------------------------------------------------------------------------------------
# le keyword che una parte del nome dichiara (il TESTO, non il tema della riga)
# ----------------------------------------------------------------------------------------------
def _kws_della_parte(parte: str) -> tuple[str, ...] | None:
    """Le keyword della parola scritta, o `None` se la parola non e' un'etichetta risolvibile."""
    if parte in ETICHETTE_KW.values() or parte in {e.nome for e in TASSONOMIA_36}:
        kws: set[str] = set()
        for kw, et in ETICHETTE_KW.items():
            if et == parte:
                kws.add(kw)
        for e in TASSONOMIA_36:
            if e.nome == parte:
                kws |= set(e.keywords) | set(e.firma or ())
        return tuple(sorted(kws))
    return None


def parti_del_nome(nome: str) -> list[str]:
    n = str(nome or "").strip()
    for suff in (" (film)", " (serie)"):
        if n.endswith(suff):
            n = n[: -len(suff)]
    return [p.strip() for p in n.split(SEP.strip()) if p.strip()]


def supporto_letterale(nome: str, testa: list[dict]) -> tuple[int, str]:
    """(conferme, stato) sul NOME mostrato. `stato` = keyword | mista | struttura | ignoto."""
    parti = parti_del_nome(nome)
    if not parti:
        return 0, "ignoto"
    per_parte: list[int] = []
    stati: list[str] = []
    for p in parti:
        kws = _kws_della_parte(p)
        if not kws:
            return 0, "ignoto"
        n = sum(1 for t in testa[:TESTA_N] if set(kws) & set(t.get("kws") or ()))
        per_parte.append(n)
        stati.append("keyword" if n else "zero")
    return min(per_parte), ("keyword" if all(s == "keyword" for s in stati) else "keyword-zero")


def percorso(r: dict) -> str:
    """Quale percorso del codice ha prodotto il `conferme` di questa riga (diagnosi del ticket 24)."""
    if r.get("ripescata"):
        return "ripescata"
    if r.get("voce_strutturale"):
        return "fatto-strutturale"
    if r.get("nome_fonte") == "saga":
        return "saga"
    if r.get("nome_fonte") == "tassonomia":
        return "tassonomia"
    if r.get("nome_fonte") == "tema":
        return "tema"
    return str(r.get("nome_fonte") or "?")


def analizza(rows: list[dict], dettaglio: bool = False, via_funzione: bool = True) -> dict:
    cluster = [r for r in rows if not r["mini"] and r.get("size", 0) >= 2]
    con_nome = [r for r in cluster if r.get("nome_fonte") not in ("perche_hai_visto", None)]
    diff: list[dict] = []
    per_percorso: collections.Counter = collections.Counter()
    per_percorso_diff: collections.Counter = collections.Counter()
    n_valutabili = 0
    for r in cluster:
        p = percorso(r)
        per_percorso[p] += 1
        if r.get("nome_fonte") == "perche_hai_visto" or not r.get("nome"):
            continue
        testa = arricchisci(r.get("testa") or [])
        if via_funzione:
            kws_testa = [set(t.get("kws") or ()) for t in testa[:TESTA_N]]
            dirs = [int(t.get("dir") or 0) for t in testa[:TESTA_N]]
            comps = [set(t.get("studi") or ()) for t in testa[:TESTA_N]]
            cn = conferme_del_nome(str(r["nome"]), kws_testa, dirs, comps)
            if cn.canale == "non-risolvibile":
                continue
            lett, stato = int(cn.conferme), cn.canale
        else:
            lett, stato = supporto_letterale(str(r["nome"]), testa)
        if stato == "ignoto":
            continue
        n_valutabili += 1
        dich = int(r.get("conferme", -1))
        if dich != lett:
            per_percorso_diff[p] += 1
            diff.append({
                "profilo": r["profilo"], "medium": r["medium"], "nome": r["nome"],
                "fonte": r.get("nome_fonte"), "percorso": p,
                "conferme": dich, "letterale": lett,
                "delta": lett - dich,
                "voce_strutturale": r.get("voce_strutturale"),
                "tema_riga": r.get("tema_riga"),
                "titoli": [t.get("titolo") for t in testa[:TESTA_N]],
            })
    out = {
        "righe_cluster": len(cluster),
        "righe_con_nome": len(con_nome),
        "righe_valutabili": n_valutabili,
        "conferme_diverse_dal_letterale": len(diff),
        "per_percorso": dict(sorted(per_percorso.items())),
        "differenze_per_percorso": dict(sorted(per_percorso_diff.items())),
        "delta_distribuzione": dict(sorted(collections.Counter(d["delta"] for d in diff).items())),
    }
    if dettaglio:
        out["differenze"] = sorted(diff, key=lambda d: (-abs(d["delta"]), d["profilo"]))
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dump", required=True)
    ap.add_argument("--dettaglio", action="store_true")
    ap.add_argument("--keyword-only", action="store_true",
                    help="solo keyword (nessun fatto strutturale): la ricostruzione piu' stretta")
    a = ap.parse_args()
    path = pathlib.Path(a.dump)
    if not path.is_absolute() and not path.is_file():
        path = OUT / a.dump
    rows = json.loads(path.read_text(encoding="utf-8"))
    m = analizza(rows, dettaglio=a.dettaglio, via_funzione=not a.keyword_only)
    print(f"=== {path.name} · {'conferme_del_nome (produzione)' if not a.keyword_only else 'solo keyword'} ===")
    for k, v in m.items():
        if k == "differenze":
            continue
        print(f"  {k:32s} {v}")
    if a.dettaglio:
        print("  righe con conferme != supporto letterale:")
        for d in m["differenze"]:
            print(f"    {d['profilo']} {d['medium']:6s} [{d['percorso']}] {d['nome']!r:40s} "
                  f"conferme={d['conferme']} letterale={d['letterale']} delta={d['delta']:+d} · "
                  + " | ".join(str(t) for t in d["titoli"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
