"""audit_reale.py — il profilo VERO riga per riga, con la metrica del ticket 20.

    py -3 .scratch/tema-prima/audit_reale.py [--json file.json]

Per ogni riga servita dal profilo VERO (`.scratch/payload_reale.json`, REOZrGNRr3):
nome mostrato, fonte, concetto (keyword del tema), primi 6 titoli, e `HeadPrecision@5` per ogni
PARTE del nome — risolta con la stessa tabella congelata di `audit.py` (`audit-predicati.json`) e la
stessa regola ternaria (UNKNOWN = titolo senza keyword, max 2 ammessi nei primi 5).

Nessuna lettura di `sh.tema` per decidere il numero: il tema si stampa come DIAGNOSI, il predicato
si risolve sul testo del nome e sulle keyword grezze dei titoli.
"""
from __future__ import annotations

import json
import sys
import time

sys.path.insert(0, "services")
sys.path.insert(0, ".scratch/tema-prima")

import audit  # noqa: E402
import graph.canon as K  # noqa: E402
from graph.interessi import _carica_tfidf_keywords, scaffali  # noqa: E402
from graph.servizio import get_engine_v45  # noqa: E402

TESTA_N = 5


def main() -> int:
    args = sys.argv[1:]
    pred = audit.carica_predicati()
    engine = get_engine_v45()
    kw = _carica_tfidf_keywords()
    nomi_kw, X = kw if kw is not None else ([], None)
    TIT = K.metadati()["TIT"]
    payload = json.load(open(".scratch/payload_reale.json", encoding="utf-8"))
    adesso = time.time() * 1000.0
    out = {"profilo": payload["owners"], "media": {}}
    for med, blocco in payload["media"].items():
        m_type = "series" if med == "series" else "movie"
        pref = "tv" if m_type == "series" else "movie"
        semi = []
        for tid in blocco["seeds"]:
            key = f"{pref}:{int(tid)}"
            if key not in engine.row_of:
                continue
            voce = {"key": key, "tipo": blocco["tipi"].get(tid, "watched"),
                    "plays": float(blocco.get("plays", {}).get(tid, 1.0)), "medium": m_type}
            ts = blocco.get("ultimaVisione", {}).get(tid)
            if ts:
                voce["eta_giorni"] = max(0.0, (adesso - float(ts)) / 86_400_000.0)
            semi.append(voce)
        righe = scaffali(engine=engine, semi=semi, medium=m_type, n=16, cap=100)
        print(f"\n=== {m_type} · {len(semi)} semi · {len(righe)} righe ===")
        righe_out = []
        for sh in righe:
            testa = []
            for t in (sh.titoli or [])[:TESTA_N]:
                r = engine.row_of.get(str(t.get("key") or ""))
                testa.append({"key": (t or {}).get("key"),
                              "titolo": str(TIT[r]) if r is not None else str(t.get("key")),
                              "kws": sorted(set(nomi_kw[c] for c in X.indices[X.indptr[r]:X.indptr[r + 1]]))
                              if r is not None and X is not None else []})
            # IL FATTO STRUTTURALE (ticket 21): regista e studi di ogni titolo della testa, risolti
            # sui metadati grezzi con la stessa funzione dell'audit del banco.
            testa = audit.arricchisci(testa)
            mini = bool(getattr(sh, "is_miniriga", False))
            parti = audit.parti_del_nome(sh.nome)
            dettaglio = []
            for p in parti:
                c, _u = audit.conta_conf(testa, p, pred)
                c2, _u2 = audit.conta_conf(testa, p, pred, stretto=True)
                dettaglio.append({"parte": p, "unione": c, "stretta": c2,
                                  "nota": None if p in pred else "predicato non in tabella (saga/astensione)"})
            hp_u = min([d["unione"] for d in dettaglio if d["nota"] is None], default=None)
            _fatto = getattr(sh, "_voce_strutturale", None)
            print(f"  {sh.nome!r:44s} fonte={sh.nome_fonte:16s} semi={sh.size} conferme={sh._conferme}"
                  f"{' [mini]' if mini else ''}"
                  f"{' [fatto: ' + _fatto + ']' if _fatto else ''}")
            print(f"      concetto={[t[0] for t in (sh.tema or ())][:4]}")
            print(f"      testa={' · '.join(t['titolo'] for t in testa)}")
            print(f"      HeadPrecision@5 per parte: " + ", ".join(
                f"{d['parte']}={d['unione']}/5" + (" (stretta %d/5)" % d["stretta"] if d["stretta"] != d["unione"] else "")
                for d in dettaglio) + f"  -> min={hp_u}")
            righe_out.append({"nome": sh.nome, "fonte": sh.nome_fonte, "size": sh.size,
                              "mini": mini, "concetto": [t[0] for t in (sh.tema or ())],
                              "conferme": int(getattr(sh, "_conferme", -1)),
                              "voce_strutturale": getattr(sh, "_voce_strutturale", None),
                              "parti": dettaglio, "hp5_min": hp_u,
                              "titoli": [t["titolo"] for t in testa]})
        out["media"][m_type] = righe_out
    if "--json" in args:
        path = args[args.index("--json") + 1]
        json.dump(out, open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print(f"\nscritto {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
