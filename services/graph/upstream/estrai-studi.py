"""estrai-studi.py — produce `graph/data/tmdb-studi.json`: le case di produzione per titolo.

PERCHE' ESISTE (ticket 21). La voce *Animazione d'autore* non si poteva verificare: TMDB **non**
tagga i film Ghibli come `hand drawn animation` / `adult animation`, e `firma` legge solo keyword.
Uno studio non e' una keyword, e' una casa di produzione: `production_companies` e' un fatto esatto
come `DIR` (il regista) e come `COLL` (la collezione), ma vive **solo nei Parquet grezzi**, che
stanno in `.cache/` — cioe' non sono il prodotto del modulo e nel container non ci sono. Lo stesso
problema era gia' stato risolto per lingua e paese (`estrai-lingue-paesi.py`): la cura e' un
artefatto del modulo, non una lettura a runtime dei Parquet grezzi.

Uso (dalla radice del repo, con i Parquet in `.cache/tmdb/`):

    py -3 services/graph/upstream/estrai-studi.py

Scrive solo le chiavi presenti nel canone (`data/spazi-trakt.npz`): ~76.500 titoli.
Il formato del payload e' quello di `tmdb-lingue.json`, `{ "movie:129": [10342, 1779], ... }`, con
`null` dove TMDB non dichiara nessuna casa di produzione (assenza dichiarata, non lista vuota
inventata). In piu' — cosa che `tmdb-lingue.json` non ha — un `manifest` con il sha256 del payload e
i conteggi, cosi' chi legge il file sa **cosa** sta leggendo senza doverlo indovinare.

I registi NON stanno qui: `DIR` e' gia' nel canone (`metadati-canone.npz`), e un artefatto in piu'
sarebbe una seconda verita' da tenere allineata.
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import sys

import numpy as np
import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parents[3]
DATA = pathlib.Path(__file__).resolve().parents[1] / "data"
RAW = ROOT / ".cache" / "tmdb"
USCITA = DATA / "tmdb-studi.json"
VERSIONE = 1


def _studi(valore: object) -> list[int] | None:
    """Gli id delle case di produzione, sia che TMDB dia una lista di oggetti sia una di id."""
    if valore is None:
        return None
    try:
        lista = json.loads(valore) if isinstance(valore, str) else valore
    except Exception:
        return None
    if not isinstance(lista, (list, tuple)):
        return None
    out: list[int] = []
    for voce in lista:
        if isinstance(voce, dict):
            try:
                cid = int(voce.get("id") or 0)
            except Exception:
                continue
        else:
            try:
                cid = int(voce)
            except Exception:
                continue
        if cid > 0 and cid not in out:
            out.append(cid)
    return out


def _chiavi_canone() -> set[str]:
    chiavi: set[str] = set()
    spazi = DATA / "spazi-trakt.npz"
    if spazi.is_file():
        with np.load(spazi, allow_pickle=True) as g:
            for tmdb, tipo in zip(g["tmdb"], g["tipo"]):
                chiavi.add(f"{'tv' if str(tipo) in ('tv', 'show', 'series') else 'movie'}:{int(tmdb)}")
    return chiavi


def main(argv: list[str] | None = None) -> int:
    chiavi = _chiavi_canone()
    print(f"canone: {len(chiavi):,} titoli")

    studi: dict[str, list[int] | None] = {}
    per_tipo: dict[str, int] = {}
    for file, prefisso in (("movies.parquet", "movie"), ("tv.parquet", "tv")):
        p = RAW / file
        if not p.is_file():
            print(f"  {file} assente: salto (nessun proxy inventato)")
            continue
        df = pd.read_parquet(p, columns=["id", "production_companies"])
        letti = 0
        for riga in df.itertuples(index=False):
            chiave = f"{prefisso}:{int(riga.id)}"
            if chiavi and chiave not in chiavi:
                continue
            studi[chiave] = _studi(riga.production_companies)
            letti += 1
        per_tipo[prefisso] = letti
        print(f"  {file}: {letti:,} titoli")

    payload = json.dumps(studi, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    sha = hashlib.sha256(payload.encode("utf-8")).hexdigest()
    con_studi = sum(1 for v in studi.values() if v)
    manifest = {
        "versione": VERSIONE,
        "generato_da": "services/graph/upstream/estrai-studi.py",
        "fonte": ".cache/tmdb/{movies,tv}.parquet · colonna production_companies",
        "titoli": len(studi),
        "titoli_con_studi": con_studi,
        "titoli_senza_studi": len(studi) - con_studi,
        "per_tipo": per_tipo,
        "studi_distinti": len({c for v in studi.values() if v for c in v}),
        "sha256": sha,
    }
    USCITA.write_text(
        json.dumps({"manifest": manifest, "studi": studi}, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )
    print(f"scritto {USCITA} ({USCITA.stat().st_size / 1_000_000:.2f} MB, {len(studi):,} voci, "
          f"{con_studi:,} con studi) sha256_payload={sha[:16]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
