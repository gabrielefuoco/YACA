"""estrai-lingue-paesi.py — produce `graph/data/tmdb-lingue.json`: lingua e paese per titolo.

PERCHE' ESISTE. La Regola 2 del naming usa lingua e paese come prova per le voci che affermano
qualcosa di geografico («Cinema indiano», «Thriller coreano»). Quella prova veniva letta a runtime
dai Parquet grezzi di TMDB in `.cache/tmdb/` con un percorso **relativo alla cartella corrente**:
sul portatile c'erano, nel container di produzione no. Risultato: le stesse righe avevano nomi
diversi in locale e in produzione, e in produzione quattro voci della tassonomia non potevano
vincere per costruzione. Dichiararlo nel log non bastava: la cura e' un artefatto del modulo, come
per le altre cose che il servizio legge (`collocati.json`, `assi-canone.npz`).

Uso (dalla radice del repo, con i Parquet in `.cache/tmdb/`):

    py -3 services/graph/upstream/estrai-lingue-paesi.py

Scrive solo le chiavi presenti nel canone (`data/spazi-trakt.npz`): ~76.500 titoli, ~1,4 MB.
Il formato e' compatto, `{ "movie:603": ["en", "US"], ... }`, con `null` dove TMDB non dichiara.
"""
from __future__ import annotations

import json
import pathlib
import sys

import numpy as np
import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parents[3]
DATA = pathlib.Path(__file__).resolve().parents[1] / "data"
RAW = ROOT / ".cache" / "tmdb"
USCITA = DATA / "tmdb-lingue.json"


def _paese(valore: object) -> str | None:
    """Il primo paese di produzione, sia che TMDB dia una lista di codici sia una di oggetti."""
    if valore is None:
        return None
    try:
        lista = json.loads(valore) if isinstance(valore, str) else valore
    except Exception:
        return None
    if not isinstance(lista, (list, tuple)) or not lista:
        return None
    primo = lista[0]
    if isinstance(primo, dict):
        return primo.get("iso_3166_1") or primo.get("code")
    return str(primo) or None


def main(argv: list[str] | None = None) -> int:
    chiavi: set[str] = set()
    spazi = DATA / "spazi-trakt.npz"
    if spazi.is_file():
        with np.load(spazi, allow_pickle=True) as g:
            for tmdb, tipo in zip(g["tmdb"], g["tipo"]):
                chiavi.add(f"{'tv' if str(tipo) in ('tv', 'show', 'series') else 'movie'}:{int(tmdb)}")
    print(f"canone: {len(chiavi):,} titoli")

    out: dict[str, list] = {}
    for file, prefisso in (("movies.parquet", "movie"), ("tv.parquet", "tv")):
        p = RAW / file
        if not p.is_file():
            print(f"  {file} assente: salto (nessun proxy inventato)")
            continue
        df = pd.read_parquet(p, columns=["id", "original_language", "production_countries"])
        letti = 0
        for riga in df.itertuples(index=False):
            chiave = f"{prefisso}:{int(riga.id)}"
            if chiavi and chiave not in chiavi:
                continue
            out[chiave] = [riga.original_language or None, _paese(riga.production_countries)]
            letti += 1
        print(f"  {file}: {letti:,} titoli")

    USCITA.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"scritto {USCITA} ({USCITA.stat().st_size / 1_000_000:.2f} MB, {len(out):,} voci)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
