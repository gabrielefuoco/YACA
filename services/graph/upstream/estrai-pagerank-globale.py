"""estrai-pagerank-globale.py — `data/pagerank-globale.npy` (ticket 36, Profile Lift).

PERCHE' ESISTE. Dentro un concetto denso (isekai, supereroi, Pixar) la PPR proiettata converge
sugli stessi hub: gli stessi 12 titoli in profili diversissimi. La correzione del ticket 36 non e'
un vincolo di unicita' fra utenti (due utenti non vedono mai la home l'uno dell'altro, e un vincolo
globale romperebbe il determinismo per profilo): e' il PROFILE LIFT, sui soli titoli che hanno
superato il predicato a firma:

    score *= ((r_profilo(i) + eps) / (r_globale(i) + eps)) ** PROFILE_LIFT_BETA

dove `r_globale` e' il PageRank della STESSA transizione con restart UNIFORME — precalcolato una
volta qui, perche' a runtime non si paga.

Uso:
    py -3 services/graph/upstream/estrai-pagerank-globale.py

Scrive `services/graph/data/pagerank-globale.npy` (float32, N righe del canone) e un manifest
JSON con l'impronta della transizione e i conteggi.
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import sys

import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
DATA = HERE.parent / "data"
sys.path.insert(0, str(HERE.parents[1]))

import scipy.sparse as sp  # noqa: E402

from graph import canon as K  # noqa: E402
from graph import parametri as P  # noqa: E402
from graph.camminata import pota, ppr, transizione  # noqa: E402
from graph.servizio import risolvi_percorso_transizione  # noqa: E402

USCITA = DATA / "pagerank-globale.npy"
MANIFEST = DATA / "pagerank-globale-manifest.json"


def main(argv: list[str] | None = None) -> int:
    # LA TRANSIZIONE E' QUELLA CHE IL MOTORE USA A RUNTIME (`YACA_TRANSIZIONE_PATH` o il default
    # del modulo): leggerla da qui e non da `transizione_pronta()` tiene allineati il PageRank
    # globale e la camminata che lo legge.
    pt = risolvi_percorso_transizione()
    with np.load(pt) as z:
        Tr = sp.csr_matrix((z["data"], z["indices"], z["indptr"]),
                           shape=tuple(int(x) for x in z["shape"])).tocsr()
    print(f"transizione: {pt.name} ({Tr.shape[0]:,} nodi, {Tr.nnz:,} archi)")
    n = int(Tr.shape[0])
    print(f"transizione: {n:,} nodi, {Tr.nnz:,} archi")
    seme = np.arange(n, dtype=np.int64)
    r = ppr(Tr, seme, iters=int(P.ITER), normalizza=True)
    r = np.asarray(r, dtype=np.float32)
    assert r.shape == (n,)
    assert np.isfinite(r).all() and float(r.sum()) > 0.0
    np.save(USCITA, r)
    sha = hashlib.sha256(r.tobytes()).hexdigest()
    manifest = {
        "versione": 1,
        "generato_da": "services/graph/upstream/estrai-pagerank-globale.py",
        "fonte": f"transizione potata (POTA_PER_RIGA={int(P.POTA_PER_RIGA)}, ALPHA={float(P.ALPHA)}, "
                 f"ITER={int(P.ITER)}) · restart uniforme",
        "dtype": "float32",
        "titoli": int(n),
        "somma": round(float(r.sum()), 6),
        "min": float(r.min()),
        "max": float(r.max()),
        "sha256": sha,
    }
    MANIFEST.write_text(json.dumps(manifest, ensure_ascii=False, indent=1, sort_keys=True),
                        encoding="utf-8")
    print(f"scritto {USCITA} ({USCITA.stat().st_size / 1e6:.2f} MB) sha256={sha[:16]} "
          f"somma={float(r.sum()):.4f} max={float(r.max()):.3e}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
