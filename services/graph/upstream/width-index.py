"""width-index.py — il WIDTH INDEX offline delle voci (ticket 31, §2.1 del disegno).

PERCHE' ESISTE. Un nome congiuntivo verificato con un OR di keyword e' largo: *Documentari sportivi*
prendeva 7 film di finzione sul pugilato, *Animazione per famiglie* prendeva Svankmajer. Il ticket
chiede di individuare **a priori** (0 LLM, offline, <3 s) le voci larghe e di convertirle in un
predicato a firma. Qui si calcolano i quattro segnali del disegno su TUTTE le voci di
`TASSONOMIA_36` e su tutte le etichette di `ETICHETTE_KW`:

  1. `non_sig_dominance` — quota dell'estensione del concetto che NON porta la firma;
  2. `genre_entropy`     — entropia normalizzata dei generi TMDB (da `GENRE_MASK`, ticket 31);
  3. `axis_spread`       — dispersione di tono e complessita' (`assi-canone.npz`);
  4. `leave_out_coherence` — coseno medio su X_kw normalizzata dopo aver azzerato le colonne del
     concetto (e' il test che smaschera i tag trasversali: togliendo `christmas`, *Krampus* ed
     *Elf* non condividono piu' niente).

`width_index` = 0.35*non_sig + 0.25*genre_entropy + 0.15*axis_spread + 0.25*incoerenza, in [0,1].

Uso:
    py -3 services/graph/upstream/width-index.py [--uscita services/graph/data/width-index.json]

Scrive `width-index.json` con TUTTE le voci (segnali, classe, `n_ext`) e stampa la lista di quelle
da convertire (`width_index > 0.50` o `non_sig_dominance > 0.40`).
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys

import numpy as np
import scipy.sparse as sp

HERE = pathlib.Path(__file__).resolve().parent
DATA = HERE.parent / "data"
sys.path.insert(0, str(HERE.parents[1]))

from graph import canon as K  # noqa: E402
from graph.etichette_kw import ETICHETTE_KW  # noqa: E402
from graph.generi import TMDB_GENRE_BITS  # noqa: E402
from graph.interessi import _carica_tfidf_keywords  # noqa: E402
from graph.tassonomia import TASSONOMIA_36  # noqa: E402

ESTESO = "services/graph/data/metadati-canone.npz"


def _carica_assi() -> tuple[np.ndarray, np.ndarray]:
    p = pathlib.Path("services/graph/data/assi-canone.npz")
    with np.load(p) as z:
        return z["tono"].astype(np.float64), z["complessita"].astype(np.float64)


def _entropia_generi(mask: np.ndarray) -> float:
    """Entropia (bit) della distribuzione dei generi TMDB su un insieme di titoli."""
    if len(mask) == 0:
        return 0.0
    gm = np.asarray(mask, dtype=np.uint32)
    counts = np.array([int(np.count_nonzero(gm & np.uint32(1 << b)))
                       for b in range(len(TMDB_GENRE_BITS))], dtype=np.float64)
    tot = counts.sum()
    if tot <= 0:
        return 0.0
    p = counts[counts > 0] / tot
    return float(-np.sum(p * np.log2(p)))


# GLI ANCORAGGI DELLA CALIBRAZIONE (ticket 31). Il documento di disegno dava ancore assolute
# (leave_out_coherence "0,08..0,15", genre_entropy normalizzata su log2(8)) tarate su un altro
# catalogo: su questo canone `genre_entropy` saturava a 1,00 e `leave_out_coherence` stava sotto
# 0,03 per TUTTE le 412 voci (l'estensione di una keyword e' grande e X_kw e' sparsa), quindi
# l'indice non separava niente. Le ancore sono percio' i percentili p20/p80 misurati sulle voci
# con almeno 20 titoli (stessa popolazione su cui si applica la soglia) — e sono scritte nel
# manifest, cosi' chi legge sa che cosa significano.
ANCORE_DEFAULT = {
    "genre_entropy": (2.8349, 3.5463),
    "axis_spread": (0.9463, 1.2524),
    "leave_out_coherence": (0.0095, 0.0409),
}


def calcola(
    ext_rows: np.ndarray,
    concept_keywords: list[str],
    firma_keywords: list[str],
    *,
    X_kw: sp.csr_matrix,
    vocab: dict[str, int],
    genre_mask: np.ndarray,
    tono: np.ndarray,
    complessita: np.ndarray,
    ancore: dict[str, tuple[float, float]] | None = None,
    std_tono: float = 1.0,
    std_complessita: float = 1.0,
) -> dict:
    """I quattro segnali su una voce (i valori GREZZI + la classe)."""
    ext = np.asarray(ext_rows, dtype=np.int64)
    n_ext = int(len(ext))
    if n_ext < 5:
        return {"n_ext": n_ext, "non_sig_dominance": 0.0, "genre_entropy": 0.0,
                "axis_spread": 0.0, "leave_out_coherence": 0.0, "width_index": 0.0,
                "classe": "specific"}

    X_ext = X_kw[ext]

    def _col(kw: str) -> int | None:
        if kw in vocab:
            return int(vocab[kw])
        if f"kw:{kw}" in vocab:
            return int(vocab[f"kw:{kw}"])
        return None

    # 1. dominanza di keyword fuori-firma
    sig_cols = [c for kw in firma_keywords if (c := _col(kw)) is not None]
    if sig_cols:
        has_sig = np.diff(X_ext[:, sig_cols].indptr) > 0
        non_sig_dom = float(1.0 - has_sig.mean())
    else:
        non_sig_dom = 0.65 if len(concept_keywords) > 1 else 0.0

    # 2. entropia dei generi TMDB (bit, non normalizzata: l'ancora e' nel manifest)
    genre_ent = _entropia_generi(genre_mask[ext])

    # 3. dispersione sugli assi, RELATIVA alla dispersione dell'intero canone
    axis_spread = 0.5 * (float(np.std(tono[ext])) / max(std_tono, 1e-9)
                         + float(np.std(complessita[ext])) / max(std_complessita, 1e-9))

    # 4. coerenza leave-concept-out (esatta in O(nnz))
    own_cols = {c for kw in concept_keywords if (c := _col(kw)) is not None}
    X_lo = X_ext.copy().tocsr()
    if own_cols and X_lo.nnz:
        drop = np.isin(X_lo.indices, list(own_cols))
        X_lo.data[drop] = 0.0
        X_lo.eliminate_zeros()
    norms = np.sqrt(np.asarray(X_lo.multiply(X_lo).sum(axis=1)).ravel())
    nz = norms > 1e-12
    k = int(nz.sum())
    if k >= 2:
        U = sp.diags(1.0 / norms[nz]) @ X_lo[nz]
        s_vec = np.asarray(U.sum(axis=0)).ravel()
        mean_cos = float((float(np.dot(s_vec, s_vec)) - k) / (k * (k - 1)))
        mean_cos = max(0.0, min(1.0, mean_cos))
    else:
        mean_cos = 0.0

    anc = dict(ANCORE_DEFAULT)
    if ancore:
        anc.update(ancore)

    def _su(val: float, a: tuple[float, float]) -> float:
        lo, hi = float(a[0]), float(a[1])
        if hi - lo <= 1e-12:
            return 0.5
        return float(min(1.0, max(0.0, (val - lo) / (hi - lo))))

    ge_n = _su(genre_ent, anc["genre_entropy"])
    ax_n = _su(axis_spread, anc["axis_spread"])
    # la coerenza va al contrario: alta coerenza = concetto STRETTO
    lo_a, hi_a = anc["leave_out_coherence"]
    incoerenza = float(min(1.0, max(0.0, (hi_a - mean_cos) / max(hi_a - lo_a, 1e-12))))

    width_index = 0.35 * non_sig_dom + 0.25 * ge_n + 0.15 * ax_n + 0.25 * incoerenza
    if non_sig_dom >= 0.40:
        classe = "needs_cnf"
    elif width_index > 0.50:
        classe = "broad"
    else:
        classe = "specific"
    return {
        "n_ext": n_ext,
        "non_sig_dominance": round(non_sig_dom, 4),
        "genre_entropy": round(genre_ent, 4),
        "genre_entropy_norm": round(ge_n, 4),
        "axis_spread": round(axis_spread, 4),
        "axis_spread_norm": round(ax_n, 4),
        "leave_out_coherence": round(mean_cos, 4),
        "incoerenza_norm": round(incoerenza, 4),
        "width_index": round(float(width_index), 4),
        "classe": classe,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--uscita", default=str(DATA / "width-index.json"))
    args = ap.parse_args(argv)

    names, X = _carica_tfidf_keywords()
    vocab = {str(n): i for i, n in enumerate(names)}
    meta = K.metadati()
    gm = meta.get("GENRE_MASK")
    if gm is None:
        print("GENRE_MASK assente: lanciare prima `py -3 services/graph/upstream/estrai-generi.py`")
        return 2
    tono, compl = _carica_assi()
    n = X.shape[0]
    assert len(gm) == n == len(tono), (len(gm), n, len(tono))
    std_tono = float(np.std(tono))
    std_compl = float(np.std(compl))

    # l'estensione di ogni keyword: le righe che la portano (X_kw e' binaria per costruzione)
    def _ext_di_kw(kw: str) -> np.ndarray:
        c = vocab.get(kw)
        if c is None:
            c = vocab.get(f"kw:{kw}")
        if c is None:
            return np.zeros(0, dtype=np.int64)
        col = X[:, c]
        return np.asarray(col.nonzero()[0], dtype=np.int64)

    voci: dict[str, dict] = {}
    print(f"voci: {len(TASSONOMIA_36)} tassonomia + {len(set(ETICHETTE_KW.values()))} etichette")
    for e in TASSONOMIA_36:
        rows = np.unique(np.concatenate(
            [_ext_di_kw(k) for k in sorted(set(e.keywords) | set(e.firma or ()))] or
            [np.zeros(0, dtype=np.int64)]))
        d = calcola(rows, sorted(e.keywords), sorted(e.firma or ()), X_kw=X, vocab=vocab,
                    genre_mask=gm, tono=tono, complessita=compl,
                    std_tono=std_tono, std_complessita=std_compl)
        d["tipo"] = "tassonomia"
        d["chiave"] = e.nome
        voci[f"tas:{e.nome}"] = d

    for kw, lab in sorted(ETICHETTE_KW.items()):
        rows = _ext_di_kw(str(kw))
        d = calcola(rows, [str(kw)], [str(kw)], X_kw=X, vocab=vocab,
                    genre_mask=gm, tono=tono, complessita=compl,
                    std_tono=std_tono, std_complessita=std_compl)
        d["tipo"] = "etichetta"
        d["chiave"] = str(lab)
        d["kw"] = str(kw)
        voci[f"kw:{kw}"] = d

    larghe = [k for k, v in voci.items()
              if v["n_ext"] >= 20 and (v["width_index"] > 0.50 or v["non_sig_dominance"] > 0.40)]
    out = {
        "manifest": {
            "generato_da": "services/graph/upstream/width-index.py",
            "formula": "0.35*non_sig_dominance + 0.25*ge_norm + 0.15*ax_norm + 0.25*incoerenza_norm",
            "ancore_calibrate": ANCORE_DEFAULT,
            "ancore_nota": "percentili p20/p80 misurati sulle voci con n_ext >= 20 (le ancore assolute "
                           "del documento di disegno saturavano su questo canone)",
            "std_canone": {"tono": round(std_tono, 4), "complessita": round(std_compl, 4)},
            "soglie": {"width_index": 0.50, "non_sig_dominance": 0.40, "n_ext_min": 20},
            "fonti": {"kw": "services/graph/data/kw-tfidf", "generi": "metadati-canone.npz:GENRE_MASK",
                      "assi": "services/graph/data/assi-canone.npz"},
            "voci": len(voci),
            "da_convertire": len(larghe),
        },
        "voci": voci,
        "da_convertire": sorted(larghe),
    }
    p = pathlib.Path(args.uscita)
    p.write_text(json.dumps(out, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")
    print(f"scritto {p} ({p.stat().st_size / 1e3:.0f} KB): {len(larghe)} voci da convertire "
          f"su {len(voci)}")
    ordinate = sorted(larghe, key=lambda k: -voci[k]["width_index"])
    for k in ordinate[:50]:
        v = voci[k]
        print(f"  {k:52s} wi={v['width_index']:.3f} nsd={v['non_sig_dominance']:.2f} "
              f"ge={v['genre_entropy']:.2f} ax={v['axis_spread']:.2f} "
              f"lo={v['leave_out_coherence']:.3f} n={v['n_ext']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
