"""_orf51_concetti.py — che concetto porta ciascuno dei 29 semi orfani, esatto vs con i sinonimi.

`tema_riga` del seme singolo (la funzione dello Stadio B) e le etichette di mappa che ne escono.
Solo lettura del motore: nessuna modifica, nessuna chiamata a `scaffali`.
"""
from __future__ import annotations

import json
import sys

sys.path.insert(0, "services")

import graph.canon as K  # noqa: E402
import graph.parametri as P  # noqa: E402
from graph import tassonomia as T  # noqa: E402
from graph.etichette_kw import ETICHETTE_KW, ROLE_FORMATO  # noqa: E402
from graph.interessi import (  # noqa: E402
    _carica_tfidf_keywords, matrice_keyword_espansa, tema_riga,
    nome_ammesso_dal_lift, strato_di,
)
from graph.servizio import get_engine_v45  # noqa: E402

ORFANI = [
    ("movie", "movie:73"), ("movie", "movie:101"), ("movie", "movie:10830"),
    ("movie", "movie:15999"), ("movie", "movie:50531"), ("movie", "movie:454639"),
    ("movie", "movie:730047"), ("movie", "movie:823219"), ("movie", "movie:872585"),
    ("movie", "movie:889675"), ("movie", "movie:1184918"),
    ("series", "tv:246"), ("series", "tv:1100"), ("series", "tv:1420"), ("series", "tv:1668"),
    ("series", "tv:26867"), ("series", "tv:37854"), ("series", "tv:46004"), ("series", "tv:46296"),
    ("series", "tv:46298"), ("series", "tv:66120"), ("series", "tv:79788"), ("series", "tv:94997"),
    ("series", "tv:136315"), ("series", "tv:158373"), ("series", "tv:196950"),
    ("series", "tv:224372"), ("series", "tv:259140"), ("series", "tv:272418"),
]


def _lab(t) -> list[str]:
    out = []
    for k, _c, _col, _idf in t:
        e = ETICHETTE_KW.get(str(k))
        if e and str(k) not in ROLE_FORMATO:
            out.append(f"{k}->{e}")
    return out


def main() -> int:
    engine = get_engine_v45()
    TIT = K.metadati()["TIT"]
    ANIME = K.metadati().get("ANIME")
    names, X = _carica_tfidf_keywords()
    P.KW_SINONIMI_ATTIVO = True
    Xg = matrice_keyword_espansa(X)
    for med, key in ORFANI:
        r = int(engine.row_of[key])
        an = 1.0 if (ANIME is not None and bool(ANIME[r])) else 0.0
        st = strato_di(med, an)
        te = tema_riga([r], X, names, min_seed_hits=1)
        tg = tema_riga([r], Xg, names, min_seed_hits=1)
        le, lg = _lab(te), _lab(tg)
        print(f"\n{key:14s} {str(TIT[r])[:42]:44s} {med} strato={st}")
        print(f"   esatto   : {le}")
        print(f"   sinonimi : {lg}")
        nuovi = [x for x in lg if x not in le]
        if nuovi:
            print(f"   NUOVI    : {nuovi}")
            for x in nuovi:
                lab = x.split('->', 1)[1]
                print(f"      orfano_singolo_ammesso({lab!r}) = {__import__('graph.interessi', fromlist=['orfano_singolo_ammesso']).orfano_singolo_ammesso(lab, st)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
