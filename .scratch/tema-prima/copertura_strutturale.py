"""copertura_strutturale.py — la copertura MISURATA di ogni voce con la prova strutturale.

Ticket 21: «ogni voce aggiunta deve portare nel report la sua copertura misurata; nessuna voce nuova
senza >=2 righe di evidenza su almeno 3 profili». Questo script produce esattamente quel numero.

    py -3 .scratch/tema-prima/copertura_strutturale.py --dump dump-giro4.json

COME MISURA. Per ogni riga del dump ricostruisce i fatti (regista e studi dei SEMI e dei primi 5
titoli serviti) dalle chiavi del dump e dai metadati del canone — la stessa risoluzione di
`audit.arricchisci`, quindi nessun dump da rigenerare — e chiede a `voce_strutturale` quale voce la
riga proverebbe. Il canale keyword e' spento di proposito (`member_kws` vuoto): qui si misura il
CANALE STRUTTURALE, non la somma dei due. Una riga puo' quindi comparire come «provata dal fatto»
anche quando il suo nome, a runtime, viene da una keyword: e' la copertura del fatto, non del nome.
"""
from __future__ import annotations

import argparse
import collections
import json
import pathlib
import sys

sys.path.insert(0, "services")
sys.path.insert(0, ".scratch/tema-prima")

import audit  # noqa: E402
import graph.canon as K  # noqa: E402
from graph.tassonomia import TASSONOMIA_36, voce_strutturale, voci_con_struttura  # noqa: E402

OUT = pathlib.Path(".scratch/tema-prima")


def _fatti(keys: list[str]) -> tuple[list[int], list[tuple[int, ...]]]:
    DIR = K.metadati().get("DIR")
    STUDI = K.studi()
    _keys, row_of, _n, _is_tv = K.titoli()
    dirs: list[int] = []
    comps: list[tuple[int, ...]] = []
    for k in keys:
        r = row_of.get(str(k or ""))
        dirs.append(int(DIR[r]) if (r is not None and DIR is not None) else 0)
        comps.append(tuple(STUDI.get(int(r), ())) if r is not None else ())
    return dirs, comps


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dump", default="dump-giro4.json")
    a = ap.parse_args()
    path = pathlib.Path(a.dump)
    if not path.is_absolute() and not path.is_file():
        path = OUT / a.dump
    rows = json.loads(path.read_text(encoding="utf-8"))
    per_voce: dict[str, dict] = {
        e.nome: {"righe": 0, "profili": set(), "medium": collections.Counter(), "esempi": [],
                 "usate": 0, "profili_usati": set(), "esempi_usati": []}
        for e in voci_con_struttura()
    }
    righe_valutabili = 0
    for r in rows:
        if r.get("mini"):
            continue          # una mini-riga non riceve mai un nome (e' il paracadute)
        semi = [str((s or {}).get("key") or "") for s in (r.get("semi") or [])]
        testa = [str((t or {}).get("key") or "") for t in (r.get("testa") or [])[:5]]
        if not semi or not testa:
            continue
        righe_valutabili += 1
        semi_dirs, semi_comps = _fatti(semi)
        testa_dirs, testa_comps = _fatti(testa)
        ev = {
            "size": len(semi),
            "medium": r.get("medium"),
            "anime_pct": 0.0,
            "adult_pct": 0.0,
            "member_kws": [],          # il canale keyword e' spento: si misura il FATTO
            "member_dirs": semi_dirs,
            "member_comps": semi_comps,
            "testa_dirs": testa_dirs,
            "testa_comps": testa_comps,
            "languages": {},
            "countries": {},
        }
        voce, n_conf, _n_val = voce_strutturale(ev, TASSONOMIA_36)
        if voce is None:
            continue
        d = per_voce[voce.nome]
        d["righe"] += 1
        d["profili"].add(str(r.get("profilo")))
        d["medium"][str(r.get("medium"))] += 1
        # USATA = la voce ha DAVVERO dato il nome a questa riga (canale strutturale, ticket 21)
        if r.get("voce_strutturale") == voce.nome:
            d["usate"] += 1
            d["profili_usati"].add(str(r.get("profilo")))
            if len(d["esempi_usati"]) < 5:
                d["esempi_usati"].append({
                    "profilo": r.get("profilo"), "medium": r.get("medium"), "nome": r.get("nome"),
                    "conferme_fatto": n_conf,
                    "titoli": [str((t or {}).get("titolo") or "") for t in (r.get("testa") or [])[:5]],
                })
        if len(d["esempi"]) < 5:
            d["esempi"].append({
                "profilo": r.get("profilo"), "medium": r.get("medium"),
                "nome_servito": r.get("nome"), "fonte_servita": r.get("nome_fonte"),
                "conferme_fatto": n_conf, "semi": len(semi),
                "titoli": [str((t or {}).get("titolo") or "") for t in (r.get("testa") or [])[:5]],
            })
    print(f"=== {path.name} · righe con semi e testa: {righe_valutabili} ===")
    for nome, d in per_voce.items():
        print(f"\n{nome}: fatto disponibile su {d['righe']} righe · {len(d['profili'])} profili · "
              f"media {dict(d['medium'])}")
        print(f"   nome DATO DAL FATTO: {d['usate']} righe · {len(d['profili_usati'])} profili")
        for e in d["esempi_usati"]:
            print(f"    -> {e['profilo']:14s} {e['medium']:6s} {e['nome']!r} "
                  f"({e['conferme_fatto']}/5) · {' | '.join(e['titoli'])}")
        for e in d["esempi"]:
            print(f"    {e['profilo']:14s} {e['medium']:6s} fatto={e['conferme_fatto']}/5 "
                  f"servito={e['nome_servito']!r} ({e['fonte_servita']})")
            print(f"        {' | '.join(e['titoli'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
