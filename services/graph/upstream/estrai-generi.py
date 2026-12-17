"""estrai-generi.py — aggiunge `GENRE_MASK` a `data/metadati-canone.npz` (ticket 31).

PERCHE' ESISTE. `metadati-canone.npz` porta `generi_sha` (un'impronta, non i generi): i generi veri
stanno solo nei Parquet grezzi `.cache/tmdb/{movies,tv}.parquet`, colonna `genres`, e quei Parquet
non sono un artefatto del modulo (nel container non ci sono). Il ticket 31 chiede di salvarli nel
canone: un `uint32` per riga (76.497 x 4 byte = 300 KB) con i bit di `graph/generi.TMDB_GENRE_BITS`.

Lo script NON ricostruisce l'artefatto: legge quello esistente, calcola il mask dalle chiavi
`movie:<id>` / `tv:<id>` del canone e RISCRIVE il file aggiungendo il campo. Tutti gli altri campi
restano intatti byte per byte (stessi array, stessa compressione). E' idempotente: rilanciarlo
riscrive lo stesso mask.

Uso (dalla radice del repo, con i Parquet in `.cache/tmdb/`):

    py -3 services/graph/upstream/estrai-generi.py

Scrive:
  · `services/graph/data/metadati-canone.npz` (+ campo `GENRE_MASK`, `uint32`, N)
  · `services/graph/data/generi-manifest.json` (conteggi, bit, sha256 del campo)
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
NPZ = DATA / "metadati-canone.npz"
MANIFEST = DATA / "generi-manifest.json"

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from graph.generi import TMDB_GENRE_BITS, TMDB_GENRE_NOMI, genere_ids_a_mask  # noqa: E402
from graph import canon as K  # noqa: E402


def _ids_del_valore(valore: object) -> list[int]:
    """Gli id dei generi da una cella TMDB (lista di dict, di int, o stringa JSON)."""
    if valore is None:
        return []
    try:
        lista = json.loads(valore) if isinstance(valore, str) else valore
    except Exception:
        return []
    if not isinstance(lista, (list, tuple)):
        return []
    out: list[int] = []
    for voce in lista:
        if isinstance(voce, dict):
            try:
                gid = int(voce.get("id") or 0)
            except Exception:
                continue
        else:
            try:
                gid = int(voce)
            except Exception:
                continue
        if gid > 0:
            out.append(gid)
    return out


def main(argv: list[str] | None = None) -> int:
    chiavi, _row_of, n, _is_tv = K.titoli()
    print(f"canone: {n:,} titoli")
    mask = np.zeros(n, dtype=np.uint32)
    visti = 0
    per_tipo: dict[str, int] = {}
    for file, prefisso in (("movies.parquet", "movie"), ("tv.parquet", "tv")):
        p = RAW / file
        if not p.is_file():
            print(f"  {file} assente: salto (nessun genere inventato)")
            continue
        df = pd.read_parquet(p, columns=["id", "genres"])
        letti = 0
        for riga in df.itertuples(index=False):
            chiave = f"{prefisso}:{int(riga.id)}"
            r = _row_of.get(chiave)
            if r is None:
                continue
            ids = _ids_del_valore(riga.genres)
            if ids:
                mask[int(r)] = np.uint32(genere_ids_a_mask(ids))
                visti += 1
            letti += 1
        per_tipo[prefisso] = letti
        print(f"  {file}: {letti:,} titoli nel canone")

    # riscrittura dell'npz esistente conservando ogni campo
    with np.load(NPZ, allow_pickle=True) as g:
        campi = {k: g[k] for k in g.files}
    campi["GENRE_MASK"] = mask
    np.savez_compressed(NPZ, **campi)

    sha = hashlib.sha256(mask.tobytes()).hexdigest()
    bit_accesi = {int(b): int(np.count_nonzero(mask & np.uint32(1 << b)))
                  for b in range(len(TMDB_GENRE_BITS))}
    generi = {str(gid): {"bit": int(bit), "nome": TMDB_GENRE_NOMI.get(gid, str(gid)),
                         "titoli": int(bit_accesi[bit])}
              for gid, bit in sorted(TMDB_GENRE_BITS.items()) if bit_accesi[bit] > 0}
    manifest = {
        "versione": 1,
        "generato_da": "services/graph/upstream/estrai-generi.py",
        "fonte": ".cache/tmdb/{movies,tv}.parquet · colonna genres",
        "campo": "GENRE_MASK",
        "dtype": "uint32",
        "titoli": int(n),
        "titoli_con_generi": int(visti),
        "titoli_senza_generi": int(n - visti),
        "per_tipo": per_tipo,
        "generi": generi,
        "sha256": sha,
    }
    MANIFEST.write_text(json.dumps(manifest, ensure_ascii=False, indent=1, sort_keys=True),
                        encoding="utf-8")
    print(f"GENRE_MASK: {visti:,}/{n:,} titoli con almeno un genere "
          f"(sha256 {sha[:16]}); {NPZ.stat().st_size / 1e6:.2f} MB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
