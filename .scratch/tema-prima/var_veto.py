"""var_veto.py — quanto costa, sul profilo vero, il veto del ticket 07 secondo tre letture di «in mappa».

    py -3 .scratch/tema-prima/var_veto.py            # tutte e tre le varianti
    py -3 .scratch/tema-prima/var_veto.py map        # solo una

Non e' codice di produzione: monkeypatch di `_prova_catalogo_moltiplicatore` con una maschera
diversa, per avere i numeri PRIMA di decidere. Il tema della riga resta quello del ticket 07
(mappa ETICHETTE_KW + titoli serviti) in tutte e tre le varianti.
"""
from __future__ import annotations

import json
import sys
import time

sys.path.insert(0, "services")

import numpy as np  # noqa: E402
import scipy.sparse as sp  # noqa: E402

import graph.canon as K  # noqa: E402
import graph.interessi as I  # noqa: E402
from graph.etichette_kw import ETICHETTE_KW, STRUCTURAL_KEYWORDS  # noqa: E402
from graph.servizio import get_engine_v45  # noqa: E402
from graph.tassonomia import TASSONOMIA_36  # noqa: E402

MASCHERE: dict[str, np.ndarray] = {}


def _prepara_maskere(nomi: list[str]) -> None:
    mappa = np.asarray([k in ETICHETTE_KW and k not in STRUCTURAL_KEYWORDS for k in nomi])
    non_strutt = np.asarray([k not in STRUCTURAL_KEYWORDS for k in nomi])
    tax = set()
    for e in TASSONOMIA_36:
        tax |= set(e.keywords) | set(e.firma or ())
    mappa_tax = np.asarray([(k in ETICHETTE_KW or k in tax) and k not in STRUCTURAL_KEYWORDS for k in nomi])
    MASCHERE.update({"map": mappa, "nostruct": non_strutt, "maptax": mappa_tax})


def _prova_con_maschera(scelta: str):
    def f(S, X_kw, W_sub, scala, tema=True):
        n = int(X_kw.shape[0])
        positive = []
        for i in range(n):
            riga = X_kw.getrow(i)
            positive.append(frozenset(riga.indices[riga.data > 0].tolist()))
        _Wt = sp.triu(W_sub, k=1).tocoo()
        idx_i, idx_j, fattori = [], [], []
        for i, j, w in zip(_Wt.row, _Wt.col, _Wt.data):
            w = float(w)
            if w <= 0.0:
                continue
            if positive[i] & positive[j]:
                continue
            idx_i.append(int(i))
            idx_j.append(int(j))
            fattori.append(min(1.0, w / scala) if scala > 0 else 1.0)
        out = np.array(S, copy=True)
        if idx_i:
            r = np.asarray(idx_i, dtype=np.intp)
            c = np.asarray(idx_j, dtype=np.intp)
            fa = np.asarray(fattori, dtype=np.float64)
            out[r, c] *= fa
            out[c, r] *= fa
        if not tema:
            return out, np.ones((n, n), dtype=bool)
        maschera = MASCHERE[scelta][: int(X_kw.shape[1])]
        con_tema = I._matrice_keyword_condivise(X_kw, maschera)
        out[~con_tema] = 0.0
        return out, con_tema
    return f


def corsa(scelta: str, eng, payload) -> None:
    I._prova_catalogo_moltiplicatore = _prova_con_maschera(scelta)   # type: ignore[assignment]
    TIT = K.metadati()["TIT"]
    print(f"\n=== veto «{scelta}» ===")
    for med, blocco in payload["media"].items():
        m_type = "series" if med == "series" else "movie"
        pref = "tv" if m_type == "series" else "movie"
        semi = []
        for tid in blocco["seeds"]:
            key = f"{pref}:{int(tid)}"
            if key not in eng.row_of:
                continue
            semi.append({"key": key, "tipo": blocco["tipi"].get(tid, "watched"),
                         "plays": float(blocco.get("plays", {}).get(tid, 1.0)), "medium": m_type})
        t0 = time.perf_counter()
        righe = I.scaffali(engine=eng, semi=semi, medium=m_type, n=16, cap=100)
        dt = time.perf_counter() - t0
        nominate = [sh for sh in righe if sh.nome_fonte != "perche_hai_visto"]
        print(f"  {m_type:6s} semi={len(semi):3d} righe={len(righe):3d} nominate={len(nominate):3d} "
              f"mini={sum(1 for sh in righe if getattr(sh, 'is_miniriga', False)):3d}  {dt:.1f}s")
        for sh in righe:
            if getattr(sh, "is_miniriga", False):
                continue
            print(f"      {sh.nome!r:44s} {sh.nome_fonte:12s} semi={sh.size}  " +
                  " · ".join(str(TIT[eng.row_of[k]]) for k in sh.top20_keys[:4]))


def main() -> int:
    eng = get_engine_v45()
    nomi, _X = I._carica_tfidf_keywords()
    _prepara_maskere(nomi)
    payload = json.load(open(".scratch/payload_reale.json", encoding="utf-8"))
    scelte = [a for a in sys.argv[1:] if a in MASCHERE] or ["map", "nostruct", "maptax"]
    for scelta in scelte:
        corsa(scelta, eng, payload)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
