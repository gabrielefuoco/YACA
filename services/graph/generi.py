"""generi.py — I GENERI TMDB come BITMASK (ticket 31).

PERCHE' ESISTE. Fino al giro 7 il canone non aveva i generi TMDB: `metadati-canone.npz` portava
solo `generi_sha`, un'impronta usata per capire se `COZY`/`IMP` erano ancora allineati ai parametri.
I generi veri stanno nei Parquet grezzi (`.cache/tmdb/{movies,tv}.parquet`, colonna `genres`), che
non sono un artefatto del modulo. Qui vivono la mappatura deterministica dei 27 id TMDB (film +
serie) sui bit di un `uint32` e le due funzioni pure che la usano: `generi_a_mask()` (l'estrattore
offline, `upstream/estrai-generi.py`) e `clausola_generi()` (il predicato a firma, ticket 31).

PERCHE' UN MASK E NON UNA LISTA. 76.497 titoli per 27 generi: una matrice booleana sarebbe 2 MB e
una lista di liste sarebbe un oggetto Python per titolo (~90 MB). 4 byte per titolo = 300 KB, e i
confronti sono bit a bit su numpy (una clausola su 76.497 titoli costa meno di un millisecondo).
"""
from __future__ import annotations

from typing import Iterable, Sequence

import numpy as np

# Mappatura deterministica dei 27 generi TMDB (movie + tv) -> bit position in uint32.
# Gli id sono quelli ufficiali TMDB; l'ordine dei bit e' quello del documento di disegno (§4.1).
TMDB_GENRE_BITS: dict[int, int] = {
    12: 0, 14: 1, 16: 2, 18: 3, 27: 4, 28: 5, 35: 6, 36: 7, 37: 8,
    53: 9, 80: 10, 99: 11, 878: 12, 9648: 13, 10402: 14, 10749: 15,
    10751: 16, 10752: 17, 10759: 18, 10762: 19, 10763: 20, 10764: 21,
    10765: 22, 10766: 23, 10767: 24, 10768: 25, 10770: 26,
}  # fmt: skip

# Nome leggibile di ogni bit: serve agli script di audit e ai test, non al runtime.
TMDB_GENRE_NOMI: dict[int, str] = {
    12: "Adventure", 14: "Fantasy", 16: "Animation", 18: "Drama", 27: "Horror",
    28: "Action", 35: "Comedy", 36: "History", 37: "Western", 53: "Thriller",
    80: "Crime", 99: "Documentary", 878: "Science Fiction", 9648: "Mystery",
    10402: "Music", 10749: "Romance", 10751: "Family", 10752: "War",
    10759: "Action & Adventure", 10762: "Kids", 10763: "News", 10764: "Reality",
    10765: "Sci-Fi & Fantasy", 10766: "Soap", 10767: "Talk", 10768: "War & Politics",
    10770: "TV Movie",
}  # fmt: skip

# I bit che accendono / spengono la *struttura* del nome: 16 Animation, 99 Documentary,
# 10751 Family, 27 Horror, 878 Sci-Fi, 10765 Sci-Fi & Fantasy (serie).
GENERE_ANIMAZIONE = 16
GENERE_DOCUMENTARIO = 99
GENERE_FAMIGLIA = 10751
GENERE_HORROR = 27
GENERE_FANTASCIENZA = 878
GENERE_FANTASY = 14
GENERE_DRAMMA = 18
GENERE_COMMEDIA = 35
GENERE_ROMANCE = 10749
GENERE_THRILLER = 53
GENERE_CRIME = 80
GENERE_AZIONE = 28
GENERE_MISTERO = 9648
GENERE_STORIA = 36
GENERE_WESTERN = 37
GENERE_MUSICA = 10402
GENERE_GUERRA = 10752
GENERE_REALITY = 10764
GENERE_SOAP = 10766
GENERE_TVMOVIE = 10770
GENERE_KIDS = 10762


def genere_ids_a_mask(ids: Iterable[int]) -> int:
    """Gli **id TMDB** dei generi (12, 16, 99, ...) -> il bitmask uint32 (0 se nessuno e' mappato)."""
    mask = 0
    for gid in ids:
        try:
            bit = TMDB_GENRE_BITS.get(int(gid))
        except (TypeError, ValueError):
            continue
        if bit is not None:
            mask |= 1 << bit
    return int(mask)


# alias storico del nome usato dal documento di disegno
generi_a_mask = genere_ids_a_mask


def nomi_del_mask(mask: int) -> list[str]:
    """I nomi TMDB accesi in un mask (per l'audit e per i report)."""
    out: list[str] = []
    for gid, bit in TMDB_GENRE_BITS.items():
        if int(mask) & (1 << bit):
            out.append(TMDB_GENRE_NOMI.get(gid, str(gid)))
    return sorted(out)


def ha_genere(masks: Sequence[int], ids: Iterable[int]) -> np.ndarray:
    """`masks & ids != 0` (vettoriale): almeno uno dei generi indicati e' acceso."""
    m = np.asarray(masks, dtype=np.uint32)
    fmask = np.uint32(genere_ids_a_mask(ids))
    return (m & fmask) != 0


def ha_tutti(masks: Sequence[int], ids: Iterable[int]) -> np.ndarray:
    """`masks & ids == ids` (vettoriale): tutti i generi indicati sono accesi."""
    m = np.asarray(masks, dtype=np.uint32)
    amask = np.uint32(genere_ids_a_mask(ids))
    return (m & amask) == amask


def senza_nessuno(masks: Sequence[int], ids: Iterable[int]) -> np.ndarray:
    """`masks & ids == 0` (vettoriale): nessuno dei generi vietati e' acceso."""
    m = np.asarray(masks, dtype=np.uint32)
    fmask = np.uint32(genere_ids_a_mask(ids))
    return (m & fmask) == 0


def bit_del_mask(mask: int) -> set[int]:
    """I bit accesi, come posizioni (diagnosi)."""
    return {b for b in range(32) if int(mask) & (1 << b)}
