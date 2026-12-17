"""TICKET 37 — la camminata batched su piu' thread e' identica bit per bit a quella a un thread."""
from __future__ import annotations

import numpy as np
import scipy.sparse as sp

from graph import camminata as C


def _matrice_riga_stocastica(n: int, archi_per_riga: int, seed: int = 7) -> sp.csr_matrix:
    rng = np.random.default_rng(seed)
    righe, colonne, dati = [], [], []
    for i in range(n):
        js = rng.choice(n, size=archi_per_riga, replace=False)
        righe.extend([i] * archi_per_riga)
        colonne.extend(js.tolist())
        dati.extend(rng.random(archi_per_riga).astype(np.float32))
    M = sp.csr_matrix((np.asarray(dati, dtype=np.float32),
                       (np.asarray(righe, dtype=np.int32), np.asarray(colonne, dtype=np.int32))),
                      shape=(n, n))
    M.sum_duplicates()
    return M


def test_ppr_multi_thread_identico_al_sequenziale():
    # nnz >= 100.000: sopra la soglia che accende la partizione per righe
    Tr = _matrice_riga_stocastica(n=500, archi_per_riga=250)
    assert int(Tr.nnz) >= 100_000
    rng = np.random.default_rng(3)
    E = np.zeros((Tr.shape[0], 3), dtype=np.float32)
    for j in range(3):
        idx = rng.integers(0, Tr.shape[0], size=4)
        E[idx, j] = np.float32(0.25)
    args = dict(alpha=0.6, iters=4, normalizza=True, tol=0.0)
    R1 = C.ppr_multi(Tr, E, threads=1, **args)
    R8 = C.ppr_multi(Tr, E, threads=8, **args)
    np.testing.assert_array_equal(R8, R1)


def test_blocchi_riga_coprono_tutte_le_righe():
    Tr = _matrice_riga_stocastica(n=128, archi_per_riga=16)
    blocchi = C._blocchi_riga(Tr, 4)
    assert sum(b - a for a, b, _ in blocchi) == Tr.shape[0]
    assert [i for a, b, _ in blocchi for i in range(a, b)] == list(range(Tr.shape[0]))
