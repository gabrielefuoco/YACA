"""01-copertura.py — la mappa keyword -> etichetta copre i temi delle righe del banco?

Cosa misura (accettazione del ticket 01). Per ogni profilo del banco e per ogni medium, si formano
i cluster con `interessi.clusters()` (le righe VERE, non i semi del profilo intero) e per ciascuno
si calcola il **tema**: una keyword con idf >= 5 presente in ALMENO META' dei semi della riga
(minimo 2). Una riga e' "coperta" se almeno uno dei suoi temi ha una voce in `ETICHETTE_KW` (o in
`TASSONOMIA_36`, che il naming puo' usare come arricchimento). La quota riportata e' la media per
profilo: l'accettazione chiede da 28% a >= 85%.

    py -3 .scratch/tema-prima/01-copertura.py            # solo i numeri
    py -3 .scratch/tema-prima/01-copertura.py --dump     # + i temi scoperti, per curarli a mano

Come tutto il banco, va lanciato con la config di produzione: senza `YACA_TRANSIZIONE_PATH` la
transizione e' `pota16` e i numeri non sono confrontabili. Lo script lo stampa.
"""
from __future__ import annotations

import collections
import json
import os
import pathlib
import sys

sys.path.insert(0, "services")

import numpy as np  # noqa: E402

import graph.canon as K  # noqa: E402
from graph.etichette_kw import ETICHETTE_KW, STRUCTURAL_KEYWORDS  # noqa: E402
from graph.interessi import _carica_tfidf_keywords, clusters  # noqa: E402
from graph.servizio import get_engine_v45  # noqa: E402
from graph.tassonomia import TASSONOMIA_36  # noqa: E402

SRC = pathlib.Path(".scratch/profili_sintetici")
IDF_MIN = 5.0


def _idf(names, X):
    N = X.shape[0]
    df = np.asarray((X > 0).sum(axis=0)).ravel()
    return {names[c]: float(np.log(N / max(df[c], 1))) for c in range(len(names))}


def _kws_row(X, names, r):
    s, e = X.indptr[r], X.indptr[r + 1]
    return frozenset(names[c] for c in X.indices[s:e])


def temi(sets, idf, idf_min=IDF_MIN):
    """I temi di una riga, dal piu' forte: (keyword, quanti semi la portano), ordinati."""
    if len(sets) < 2:
        return []
    need = max(2, int(np.ceil(len(sets) / 2.0)))
    cnt = collections.Counter(k for s in sets for k in s if idf.get(k, 0.0) >= idf_min)
    out = [(k, c) for k, c in cnt.items() if c >= need]
    out.sort(key=lambda kc: (-kc[1], -idf[kc[0]], kc[0]))
    return out


def in_mappa():
    m = set(ETICHETTE_KW)
    for e in TASSONOMIA_36:
        m |= set(e.keywords)
    return m


def main() -> int:
    dump = "--dump" in sys.argv
    engine = get_engine_v45()
    names, X = _carica_tfidf_keywords()
    idf = _idf(names, X)
    _, row_of, _, _ = K.titoli()
    TIT = K.metadati()["TIT"]
    mappa = in_mappa()

    tot = coperti = 0
    quote: list[float] = []
    persi = collections.Counter()
    titoli: dict[str, set[str]] = collections.defaultdict(set)
    senza_tema = 0

    for f in sorted(SRC.glob("profilo_*.json")):
        p = json.load(open(f, encoding="utf-8"))
        n_prof = n_cop = 0
        for med in ("movie", "series"):
            semi = [s for s in p["semi"]
                    if s["key"] in row_of and s["key"].startswith("tv:") == (med == "series")]
            if len(semi) < 2:
                continue
            righe = np.asarray([engine.row_of[s["key"]] for s in semi if s["key"] in engine.row_of],
                               dtype=np.int64)
            if len(righe) < 2:
                continue
            for sh in clusters(engine, righe, medium=med):
                idx = list(sh.seeds_indices)
                if len(idx) < 2:
                    continue
                temi_riga = temi([_kws_row(X, names, righe[i]) for i in idx], idf)
                if not temi_riga:
                    senza_tema += 1
                    continue
                n_prof += 1
                if any(k in mappa for k, _ in temi_riga):
                    n_cop += 1
                for k, _c in temi_riga:
                    if k in mappa or k in STRUCTURAL_KEYWORDS:
                        continue
                    persi[k] += 1
                    if len(titoli[k]) < 4:
                        titoli[k].update(str(TIT[righe[i]]) for i in idx[:3])
        tot += n_prof
        coperti += n_cop
        quote.append(100.0 * n_cop / max(n_prof, 1))

    print(f"righe di cluster con un tema: {tot} · coperte: {coperti} "
          f"({100.0 * coperti / max(tot, 1):.0f}%) · senza tema: {senza_tema}")
    print(f"quota media per profilo: {np.mean(quote):.1f}%  (mediana {np.median(quote):.1f}%, "
          f"minimo {np.min(quote):.1f}%)")
    print(f"voci in mappa: {len(ETICHETTE_KW)} · temi distinti scoperti: {len(persi)}")
    print(f"config: {os.environ.get('YACA_TRANSIZIONE_PATH', 'DEFAULT (pota16!)')}")

    if dump:
        print("\n--- temi scoperti, per numero di righe che li portano ---")
        for k, c in persi.most_common(120):
            print(f"{c:4d}  {k:38s} idf {idf[k]:5.2f}  {'; '.join(sorted(titoli[k])[:3])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
