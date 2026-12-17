"""_campione_g14v2.py — i titoli ammessi SOLO grazie ai sinonimi nella variante V2 (ticket 51).

Per ogni titolo servito di `dump-g14v2.json`: verdetto del nome con il gate ESATTO (flag spento)
e con il gate V2 (sinonimi nella firma). I titoli con esatto = 0 e V2 = confermato sono quelli che
esistono solo grazie ai sinonimi. Ne stampa 30 campionati in modo deterministico (ordinati per
profilo, nome, posizione, chiave; passo costante) con l'evidenza: quale parte del nome, quale
keyword della firma, quale sinonimo porta il titolo.

    py -3 .scratch/tema-prima/_campione_g14v2.py [--tutti]
"""
from __future__ import annotations

import json
import pathlib
import sys

sys.path.insert(0, "services")

import numpy as np  # noqa: E402

import graph.canon as K  # noqa: E402
import graph.parametri as P  # noqa: E402
from graph.strutturali import _keyword_del_canone  # noqa: E402
from graph.tassonomia import (  # noqa: E402
    carica_sinonimi,
    conferme_del_nome,
    parti_del_nome,
    prova_del_nome,
)

OUT = pathlib.Path(".scratch/tema-prima")


def main() -> int:
    rows = json.loads((OUT / "dump-g14v2.json").read_text(encoding="utf-8"))
    keys, row_of, n, is_tv = K.titoli()
    m = K.metadati()
    GM = np.asarray(m["GENRE_MASK"], dtype=np.uint32)
    ANI = np.asarray(m["ANIME"], dtype=bool)
    ADU = np.asarray(m["ADULTO"], dtype=bool)
    DIR = m.get("DIR")
    STUDI = K.studi()
    side = json.loads((K.DATA / "tmdb-lingue.json").read_text(encoding="utf-8"))
    kwn, Xkw = _keyword_del_canone()
    inv = {v: k for k, v in kwn.items()}
    kw_cache: dict[int, set[str]] = {}
    syn = carica_sinonimi()

    def kws_of(r: int) -> set[str]:
        if r not in kw_cache:
            s, e = Xkw.indptr[r], Xkw.indptr[r + 1]
            kw_cache[r] = {inv[int(x)] for x in Xkw.indices[s:e]}
        return kw_cache[r]

    def dati(key: str):
        r = row_of.get(key)
        if r is None:
            return None
        r = int(r)
        v = side.get(key) or [None, []]
        return dict(r=r, g=int(GM[r]), ani=bool(ANI[r]), adu=bool(ADU[r]),
                    lang=str(v[0] or "").lower(), paesi=tuple(sorted(v[1] or ())),
                    kws=kws_of(r),
                    dir=int(DIR[r]) if DIR is not None else 0,
                    studi=set(int(x) for x in (STUDI.get(r) or ())))

    P.KW_SINONIMI_ATTIVO = False
    P.KW_SINONIMI_GATE = False
    trovati = []
    for r in rows:
        nome = str(r["nome"])
        if r.get("nome_fonte") not in ("tema", "tassonomia", "saga"):
            continue
        for pos, key in enumerate(r.get("serviti") or r.get("top20") or []):
            d = dati(str(key))
            if d is None:
                continue
            kw = ([dict(kws=d["kws"], dir=d["dir"], studi=d["studi"], g=d["g"], adu=d["adu"],
                        ani=d["ani"], lang=d["lang"], paesi=d["paesi"])])
            def _cn(attivo: bool):
                P.KW_SINONIMI_ATTIVO = attivo
                P.KW_SINONIMI_GATE = attivo
                return conferme_del_nome(
                    nome, [kw[0]["kws"]], [kw[0]["dir"]], [kw[0]["studi"]],
                    testa_generi=[kw[0]["g"]], testa_adulto=[kw[0]["adu"]],
                    ammetti_animazione=(bool(r.get("anime")) or None),
                    testa_anime=[kw[0]["ani"]], testa_lingue=[kw[0]["lang"]],
                    testa_paesi=[kw[0]["paesi"]],
                )
            c_ex = _cn(False)
            c_v2 = _cn(True)
            esatto_ko = int(c_ex.conferme) == 0 and not (
                int(c_ex.ignoti) == 1 and int(c_ex.valutabili) == 0)
            if esatto_ko and int(c_v2.conferme) == 1:
                # evidenza: per ogni parte del nome, quale keyword della firma e' coperta da un
                # sinonimo presente nel titolo (e non dalla keyword esatta)
                ev = []
                for parte in parti_del_nome(nome):
                    pr = prova_del_nome(parte)
                    if pr is None:
                        continue
                    for k in sorted(pr.kws):
                        if k in d["kws"]:
                            continue
                        for s in syn.get(k, ()):
                            if s in d["kws"]:
                                ev.append(f"{parte}: firma `{k}` <- sinonimo `{s}`")
                                break
                trovati.append(dict(profilo=r["profilo"], nome=nome, pos=pos, key=str(key),
                                    ev=ev))
    P.KW_SINONIMI_ATTIVO = False
    P.KW_SINONIMI_GATE = False
    trovati.sort(key=lambda x: (x["profilo"], x["nome"], x["pos"], x["key"]))
    print(f"titoli ammessi SOLO grazie ai sinonimi: {len(trovati)}")
    print(f"per profilo: {dict(sorted((p, sum(1 for t in trovati if t['profilo'] == p)) for p in {t['profilo'] for t in trovati}))}")
    if "--tutti" in sys.argv:
        campione = trovati
    else:
        k = 30
        if len(trovati) <= k:
            campione = trovati
        else:
            passo = len(trovati) / float(k)
            campione = [trovati[int(i * passo)] for i in range(k)]
    print(f"\n=== CAMPIONE ({len(campione)}) ===")
    for i, t in enumerate(campione, 1):
        tit = K.metadati()["TIT"][row_of[t["key"]]] if t["key"] in row_of else ""
        print(f"{i:2d}. P{str(t['profilo'])[:2]} «{t['nome']}» · {t['key']} «{tit}»")
        print(f"      {t['ev']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
