"""kw-sinonimi.py — costruisce `services/graph/data/kw-sinonimi.json` (ticket 51, giro 14).

PERCHE' ESISTE. Il grafo gerarchico delle keyword TMDB (`src/data/hierarchical_graph.json`,
costruito da `services/keyword-graph/build_graph.py`: PPMI + embedding `bge-small-en-v1.5` +
Leiden) raggruppa 6.125 keyword in 1.382 micro-cluster L1. I membri dello stesso cluster L1 sono
**sinonimi** (co-occorrenza + coseno >= 0,75): `knight` -> {camelot, excalibur, jousting, king
arthur, medieval times, ...}, `artificial intelligence (a.i.)` -> {android, android horror, ...}.

Questo script produce, per OGNI keyword del NOSTRO vocabolario (`kw-tfidf/vocab.json`, 16.944
keyword con prefisso `kw:`), la lista ordinata dei sinonimi = membri dello stesso cluster L1 del
grafo **filtrati sul nostro vocabolario** (esclusa la keyword stessa). Solo lettura: nessun
modello, nessuna GPU, nessun Parquet. Deterministico: stessa sorgente -> stesso sha256.

    py -3 services/graph/upstream/kw-sinonimi.py

Scrive:
  · `services/graph/data/kw-sinonimi.json`         (l'artefatto: `sinonimi`, `k_to_L1`?)
  · `services/graph/data/kw-sinonimi-manifest.json` (sha256, conteggi, sorgenti)

Lo strato opzionale di co-occorrenza sul canone (per le keyword FUORI dal grafo) NON e' qui:
vedi il report del giro 14, §"Scostamenti".
"""
from __future__ import annotations

import hashlib
import io
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[3]
DATA = pathlib.Path(__file__).resolve().parents[1] / "data"
GRAFO = ROOT / "src" / "data" / "hierarchical_graph.json"
VOCAB = DATA / "kw-tfidf" / "vocab.json"
USCITA = DATA / "kw-sinonimi.json"
MANIFEST = DATA / "kw-sinonimi-manifest.json"
VERSIONE = 1


def _sha256(p: pathlib.Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _vocabolario() -> list[str]:
    """Le NOSTRE keyword (`kw:` in `vocab.json`), ordinate: l'ordine non deve dipendere dal file."""
    with io.open(VOCAB, encoding="utf-8") as f:
        V = json.load(f)
    return sorted(str(t.split(":", 1)[1]) for t in V if str(t).startswith("kw:"))


def costruisci() -> dict:
    with io.open(GRAFO, encoding="utf-8") as f:
        g = json.load(f)
    k2l = g["kw_to_L1"]
    L1 = g["L1"]
    vocab = _vocabolario()
    nostro = set(vocab)

    # I cluster L1 sono gia' la partizione: per ogni keyword del nostro vocabolario, i membri del
    # suo cluster che stanno anche nel nostro vocabolario (esclusa la keyword stessa), ordinati.
    # Un keyword assente dal grafo non ha sinonimi: NON si inventa niente (resta fuori dalla mappa).
    sinonimi: dict[str, list[str]] = {}
    for k in vocab:
        cid = k2l.get(k)
        if cid is None:
            continue
        membri = (L1.get(cid) or {}).get("keywords") or []
        syn = sorted({str(m) for m in membri if str(m) in nostro and str(m) != k})
        sinonimi[k] = syn

    n_cluster = len({k2l[k] for k in sinonimi})
    n_coppie = sum(len(v) for v in sinonimi.values())
    payload = {
        "versione": VERSIONE,
        "fonte": "src/data/hierarchical_graph.json (kw_to_L1 + L1)",
        "vocabolario": "services/graph/data/kw-tfidf/vocab.json (kw: 16944)",
        "n_vocabolario": len(vocab),
        "n_con_sinonimi": len(sinonimi),
        "n_cluster": n_cluster,
        "n_coppie": n_coppie,
        "n_vuoti": sum(1 for v in sinonimi.values() if not v),
        "sinonimi": sinonimi,
    }
    testo = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    USCITA.write_text(testo, encoding="utf-8")

    manifest = {
        "file": USCITA.name,
        "byte": USCITA.stat().st_size,
        "sha256": _sha256(USCITA),
        "versione": VERSIONE,
        "generato_da": "services/graph/upstream/kw-sinonimi.py",
        "fonte": payload["fonte"],
        "fonte_sha256": _sha256(GRAFO),
        "vocab_sha256": _sha256(VOCAB),
        "n_vocabolario": payload["n_vocabolario"],
        "n_con_sinonimi": payload["n_con_sinonimi"],
        "n_cluster": payload["n_cluster"],
        "n_coppie": payload["n_coppie"],
        "n_vuoti": payload["n_vuoti"],
        "note": (
            "Sinonimi = membri dello stesso micro-cluster L1 del grafo gerarchico, filtrati sul "
            "nostro vocabolario kw-tfidf, esclusa la keyword stessa. Deterministico e ordinato. "
            "Nessuno strato di co-occorrenza sul canone (dichiarato nel report del giro 14)."
        ),
    }
    MANIFEST.write_text(json.dumps(manifest, ensure_ascii=False, indent=1, sort_keys=True) + "\n",
                        encoding="utf-8")
    return manifest


def main() -> int:
    man = costruisci()
    print(json.dumps(man, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
