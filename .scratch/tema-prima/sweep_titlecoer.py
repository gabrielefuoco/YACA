"""sweep_titlecoer.py — tre varianti di TitleCoer sullo stesso hold-out (ticket 28, mini-sweep).

 (a) MUTUI top-10: il vicino j conta solo se j e' nei top-10 di i E i e' nei top-10 di j
 (b) PESATI per W: la quota dei top-20 e' pesata sul peso dell'arco, non contata
 (c) SOLO concetti con idf >= 5 (i rari), con la regola originale (hits>=2, lift>=2)

Per ciascuna: AUC (vere vs incidentali) e la coppia (incidentali rimosse, vere perse) al punto
operativo che tiene le vere perse < 10%, se esiste.

    py -3 .scratch/tema-prima/sweep_titlecoer.py
"""
from __future__ import annotations

import json
import pathlib
import sys

sys.path.insert(0, "services")

import numpy as np  # noqa: E402
import scipy.sparse as sp  # noqa: E402

from graph.etichette_kw import ETICHETTE_KW  # noqa: E402


def carica():
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "tcb", "services/graph/upstream/titlecoer-conflict-broad.py")
    m = importlib.util.module_from_spec(spec)
    sys.modules["tcb"] = m
    spec.loader.exec_module(m)
    return m


def main() -> int:
    m = carica()
    nomi, X_kw = m.carica_kw()
    idx = {n: i for i, n in enumerate(nomi)}
    W = m.carica_vicini()
    n = X_kw.shape[0]
    cols = [idx[k] for k in ETICHETTE_KW if k in idx]
    kw_of_col = {idx[k]: k for k in ETICHETTE_KW if k in idx}
    Xc = m.matrice_concetti(X_kw, cols)
    prev = np.asarray(Xc.sum(axis=0)).ravel() / n
    df = np.asarray((X_kw > 0).sum(axis=0)).ravel()
    idf = np.log(n / np.maximum(df, 1))
    hold = json.loads(pathlib.Path("services/graph/data/titlecoer-holdout.json")
                      .read_text(encoding="utf-8"))["coppie"]

    # matrici dei vicini: top-10 e top-20 con i pesi
    def topk(k):
        rows, colsi, vals = [], [], []
        indptr, indices, data = W.indptr, W.indices, W.data
        for i in range(n):
            lo, hi = indptr[i], indptr[i + 1]
            cc, vv = indices[lo:hi], data[lo:hi]
            if cc.size > k:
                o = np.lexsort((cc.astype(np.int64), -vv.astype(np.float64)))[:k]
                cc, vv = cc[o], vv[o]
            if cc.size:
                rows.append(np.full(cc.size, i, dtype=np.int32))
                colsi.append(cc.astype(np.int32, copy=False))
                vals.append(vv.astype(np.float32, copy=False))
        return (sp.csr_matrix((np.concatenate(vals), (np.concatenate(rows), np.concatenate(colsi))),
                              shape=(n, n), dtype=np.float32))

    W20 = topk(20)
    W10 = topk(10)
    WT10 = W10.T.tocsr()
    # mutui top-10: j in top10(i) e i in top10(j)
    M10 = W10.multiply(WT10).tocsr()
    M10.data[:] = 1.0
    A20 = W20.copy()
    A20.data[:] = 1.0
    A10 = W10.copy()
    A10.data[:] = 1.0

    def hits_matrix(A, Xbin, weighted=False):
        H = (A @ Xbin).tocsr()
        if not weighted:
            # conta: la matrice A ha 1.0 e Xbin 1.0 -> H = conteggi
            pass
        return H.multiply(Xbin).tocsr()

    Xb = (Xc > 0).astype(np.float32).tocsr()
    H_cnt20 = hits_matrix(A20, Xb)
    H_cnt10 = hits_matrix(A10, Xb)
    H_mut10 = hits_matrix(M10, Xb)
    # pesato: H = W20 @ Xb (somma dei pesi dei vicini che portano c), denominatore = somma pesi
    # della riga sui top-20 (solo sui vicini con concetto? no: su tutti i top-20)
    W20_sum = np.asarray(W20.sum(axis=1)).ravel()
    H_w20 = (W20 @ Xb).tocsr().multiply(Xb).tocsr()

    def tabella(H):
        H.sort_indices()
        indptr, indices, data = H.indptr, H.indices, H.data
        rows = np.repeat(np.arange(n), np.diff(indptr))
        return {(int(r), int(c)): float(v) for r, c, v in zip(rows, indices, data)}

    t_cnt20 = tabella(H_cnt20)
    t_cnt10 = tabella(H_cnt10)
    t_mut10 = tabella(H_mut10)
    t_w20 = tabella(H_w20)

    def auc(scores_vera, scores_incid):
        a, b = np.asarray(scores_vera), np.asarray(scores_incid)
        if a.size == 0 or b.size == 0:
            return 0.0
        if a.sum() == 0 and b.sum() == 0:
            return 0.5
        w = 0.0
        for x in a:
            w += float(np.sum(x > b)) + 0.5 * float(np.sum(x == b))
        return round(w / (a.size * b.size), 3)

    def punto(score_fn, vere, incid):
        """Il miglior punto operativo con perdita < 10%: soglia sul punteggio."""
        vals = np.array([score_fn(c) for c in hold if c["vera"]])
        valsi = np.array([score_fn(c) for c in hold if not c["vera"]])
        best = None
        for s in np.unique(np.concatenate([vals, valsi])):
            perse = float(np.mean(vals < s))
            rimosse = float(np.mean(valsi < s))
            if perse < 0.10 and (best is None or rimosse > best[0]):
                best = (round(rimosse, 3), round(perse, 3), float(s))
        return best

    righe = []

    def val(c, tab, denom_vec, label):
        cc = idx.get(c["concetto"])
        if cc is None:
            return None
        h = tab.get((c["riga"], cc), 0.0)
        d = float(denom_vec[c["riga"]])
        if d <= 0:
            return None
        return (h / d) / max(float(prev[cc]), 1e-9)

    # (0) originale: conteggio top-20, lift
    def s_orig(c):
        cc = idx.get(c["concetto"])
        h = t_cnt20.get((c["riga"], cc), 0.0)
        return (h / 20.0) / max(float(prev[cc]), 1e-9)

    # (a) mutui top-10
    deg_mut = np.diff(M10.indptr).astype(float)
    def s_mut(c):
        cc = idx.get(c["concetto"])
        h = t_mut10.get((c["riga"], cc), 0.0)
        return (h / max(deg_mut[c["riga"]], 1.0)) / max(float(prev[cc]), 1e-9)

    # (b) pesati
    def s_w(c):
        cc = idx.get(c["concetto"])
        h = t_w20.get((c["riga"], cc), 0.0)
        return (h / max(float(W20_sum[c["riga"]]), 1e-9)) / max(float(prev[cc]), 1e-9)

    # (c) solo idf >= 5
    def s_idf(c):
        cc = idx.get(c["concetto"])
        if cc is None or idf[cc] < 5.0:
            return 1e9   # esente: non si tocca
        h = t_cnt20.get((c["riga"], cc), 0.0)
        return (h / 20.0) / max(float(prev[cc]), 1e-9)

    for nome, fn in (("originale (top-20, conteggio)", s_orig),
                     ("(a) mutui top-10", s_mut),
                     ("(b) pesati per W (top-20)", s_w),
                     ("(c) solo concetti idf>=5", s_idf)):
        vere = [fn(c) for c in hold if c["vera"]]
        incid = [fn(c) for c in hold if not c["vera"]]
        a = auc(vere, incid)
        best = punto(fn, vere, incid)
        righe.append({"variante": nome, "auc": a, "miglior_punto": best})
        print(f"{nome:32s} AUC {a:.3f}  miglior punto (<10% perse): {best}")

    # guardrail + variante migliore? resta dichiarato
    out = pathlib.Path(".scratch/tema-prima/sweep-titlecoer.json")
    out.write_text(json.dumps(righe, ensure_ascii=False, indent=1), encoding="utf-8")
    print("scritto", out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
