"""test_tema_prima_giro23.py — ticket 61 (G23): Leiden con i due vincoli (taglia minima e K).

Due leve NUOVE, entrambe dentro `cluster_leiden_cpm` (nessuna regola ad hoc, nessuna keyword):

1. **`CLUSTERING_LEIDEN_MIN_SIZE`** — nessuna comunita' con meno di m semi diventa riga. I membri
   delle comunita' troppo piccole non spariscono: con `CLUSTERING_LEIDEN_MIN_MODE='isolati'`
   tornano SEMI ISOLATI (una lista per seme, il canale che la pipeline manda in `isolated`), con
   `'riaggancio'` si FONDONO nella comunita' con cui hanno il peso totale maggiore.
2. **`CLUSTERING_LEIDEN_K`** — numero di righe-candidate prefissato per medium. `K_MODO='merge'`
   fonde le comunita' piu' piccole fino a K; `K_MODO='bisection'` cerca la gamma che da' K
   comunita'. I semi isolati non si contano e non si fondono.

Default: `MIN_SIZE=1`, `K=0` -> il comportamento storico (nessun vincolo), e il partizionatore di
prodotto resta `correlation`. La griglia sul profilo vero e il verdetto stanno nel report del
giro 23: nessuna configurazione con taglia minima 3 batte il baseline (42/60), e le uniche sopra
(43 e 44) portano la riga `Harem` che il ticket non vuole -> Fase 2 non eseguita.
"""
from __future__ import annotations

import numpy as np
import pytest

from graph import interessi as I
from graph import parametri as P


# ==============================================================================
# 1 — i parametri nuovi, in tabella, con i default = oggi
# ==============================================================================

def test_i_vincoli_di_leiden_sono_in_tabella_e_spenti_di_default():
    voci = {n: v for n, v, *_ in P.SCHEDA}
    assert int(voci["CLUSTERING_LEIDEN_MIN_SIZE"]) == 1        # nessun vincolo
    assert voci["CLUSTERING_LEIDEN_MIN_MODE"] == "isolati"
    assert int(voci["CLUSTERING_LEIDEN_K"]) == 0               # nessun vincolo
    assert voci["CLUSTERING_LEIDEN_K_MODO"] == "merge"


def test_il_default_del_partizionatore_resta_correlation():
    """La Fase 1 del giro 23 non vince: il prodotto resta su `correlation`."""
    voci = {n: v for n, v, *_ in P.SCHEDA}
    assert voci["CLUSTERING_PARTIZIONATORE"] == "correlation"
    assert voci["CLUSTERING_TEMA_GATE"] is True


# ==============================================================================
# 2 — il vincolo di taglia minima
# ==============================================================================

def _A(n: int, archi: dict[tuple[int, int], float]) -> np.ndarray:
    A = np.zeros((n, n), dtype=np.float64)
    for (i, j), w in archi.items():
        A[i, j] = A[j, i] = w
    return A


def test_min_size_isolati_mette_i_membri_tra_gli_isolati():
    """Una comunita' di 2 semi non diventa riga: i suoi semi escono come liste da UN seme."""
    A = _A(6, {(0, 1): 0.9, (1, 2): 0.9, (0, 2): 0.9, (3, 4): 0.8})
    out = I._rispetta_min_size([[0, 1, 2], [3, 4]], A, 3, "isolati")
    assert [c for c in out if len(c) >= 2] == [[0, 1, 2]]
    assert sorted(x for c in out if len(c) == 1 for x in c) == [3, 4]
    assert sorted(x for c in out for x in c) == list(range(5))  # nessuno sparisce


def test_min_size_riaggancio_fonde_nella_comunita_col_peso_totale_maggiore():
    """Il vicino giusto e' quello col PESO TOTALE maggiore, non quello con l'arco piu' forte."""
    # {0,1,2} pesa 2.4 verso la piccola {3,4} (2 archi da 1.2), {5,6,7} pesa 1.4 (archi da 0.7):
    # vince {0,1,2} anche se 1.2 e' l'arco singolo piu' forte di entrambi.
    A = _A(8, {
        (0, 1): 0.9, (1, 2): 0.9, (0, 2): 0.9,
        (5, 6): 0.9, (6, 7): 0.9, (5, 7): 0.9,
        (3, 4): 0.9,
        (0, 3): 1.2, (1, 4): 1.2, (5, 3): 0.7, (6, 4): 0.7,
    })
    out = I._rispetta_min_size([[0, 1, 2], [5, 6, 7], [3, 4]], A, 3, "riaggancio")
    assert sorted(len(c) for c in out) == [3, 5]
    grande = max(out, key=len)
    assert grande == [0, 1, 2, 3, 4]
    assert sorted(x for c in out for x in c) == list(range(8))


def test_min_size_riaggancio_senza_comunita_grandi_non_inventa_unioni():
    """Se nessuna comunita' arriva alla taglia minima, i semi restano isolati (non si fonde a caso)."""
    A = _A(4, {(0, 1): 0.9, (2, 3): 0.9})
    out = I._rispetta_min_size([[0, 1], [2, 3]], A, 3, "riaggancio")
    assert [len(c) for c in out] == [1, 1, 1, 1]


def test_min_size_spento_lascia_tutto_com_e():
    A = np.zeros((4, 4))
    assert I._rispetta_min_size([[0, 1], [2], [3]], A, 1, "isolati") == [[0, 1], [2], [3]]


# ==============================================================================
# 3 — il numero prefissato di righe-candidate (fusione)
# ==============================================================================

def test_fondi_fino_a_k_fonde_le_piu_piccole_e_lascia_gli_isolati():
    """4 righe-candidate -> 2: si fondono le due piu' piccole nel loro vicino piu' pesante."""
    A = _A(10, {
        (0, 1): 0.9, (1, 2): 0.9, (0, 2): 0.9, (2, 3): 0.9, (0, 3): 0.9,      # {0,1,2,3}
        (4, 5): 0.9, (5, 6): 0.9, (4, 6): 0.9,                                # {4,5,6}
        (7, 8): 0.9,                                                          # {7,8}
        (0, 7): 0.8, (1, 8): 0.8,                                             # {7,8} -> {0,1,2,3}
        (4, 7): 0.5, (5, 8): 0.5,                                             # legame + debole
    })
    comunita = [[0, 1, 2, 3], [4, 5, 6], [7, 8], [9]]
    out = I._fondi_fino_a_k(comunita, A, 2)
    righe = [c for c in out if len(c) >= 2]
    assert len(righe) == 2
    assert sorted(x for c in out for x in c) == list(range(10))
    # il seme isolato 9 non si conta e non si e' fuso con nessuno
    assert [9] in out
    # {7,8} pesa 1.6 verso {0,1,2,3} e 1.0 verso {4,5,6}: finisce nel primo
    assert any(set(c) >= {0, 1, 2, 3, 7, 8} for c in righe)


def test_fondi_fino_a_k_e_deterministico():
    A = _A(6, {(0, 1): 0.5, (2, 3): 0.5, (4, 5): 0.5, (1, 2): 0.4, (3, 4): 0.4})
    a = I._fondi_fino_a_k([[0, 1], [2, 3], [4, 5]], A, 1)
    b = I._fondi_fino_a_k([[0, 1], [2, 3], [4, 5]], A, 1)
    assert a == b
    assert len([c for c in a if len(c) >= 2]) == 1
    assert sorted(x for c in a for x in c) == list(range(6))


def test_fondi_fino_a_k_non_fonde_comunita_senza_legami():
    """Una comunita' senza NESSUN arco verso le altre non si fonde a caso: K resta un obiettivo."""
    A = _A(6, {(0, 1): 0.9, (2, 3): 0.9, (4, 5): 0.9})
    out = I._fondi_fino_a_k([[0, 1], [2, 3], [4, 5]], A, 1)
    assert sorted(len(c) for c in out) == [2, 2, 2]


def test_fondi_fino_a_k_spento_non_tocca_nulla():
    A = np.zeros((4, 4))
    assert I._fondi_fino_a_k([[0, 1], [2, 3]], A, 0) == [[0, 1], [2, 3]]


# ==============================================================================
# 4 — Leiden: i vincoli arrivano davvero alla partizione
# ==============================================================================

def _S_due_blocchi(n: int = 8) -> np.ndarray:
    S = np.full((n, n), 0.01, dtype=np.float32)
    np.fill_diagonal(S, 1.0)
    for blocco in ((0, 1, 2, 3), (4, 5)):
        for i in blocco:
            for j in blocco:
                if i != j:
                    S[i, j] = 0.9
    S[2, 6] = S[6, 2] = 0.05   # 6 e 7 restano fuori da tutto
    S[3, 7] = S[7, 3] = 0.05
    return S


def test_leiden_senza_vincoli_e_come_prima():
    pytest.importorskip("igraph")
    pytest.importorskip("leidenalg")
    S = _S_due_blocchi()
    a = I.cluster_leiden_cpm(S, gamma=0.5, seed=7)
    b = I.cluster_leiden_cpm(S, gamma=0.5, seed=7, k=0, min_size=1, min_mode="isolati",
                            k_mode="merge")
    assert a == b
    assert sorted(i for c in a for i in c) == list(range(8))   # ogni nodo ha una comunita'


def test_leiden_min_size_toglie_di_mezzo_le_comunita_piccole():
    pytest.importorskip("igraph")
    pytest.importorskip("leidenalg")
    S = _S_due_blocchi()
    out = I.cluster_leiden_cpm(S, gamma=0.5, seed=7, min_size=3, min_mode="isolati")
    assert [c for c in out if len(c) >= 2] == [[0, 1, 2, 3]]
    assert sorted(x for c in out if len(c) == 1 for x in c) == [4, 5, 6, 7]
    # e col riaggancio TUTTE le comunita' piccole ({4,5} e i singleton 6 e 7) finiscono
    # nell'unica comunita' abbastanza grande: nessun seme resta sotto la taglia minima
    out2 = I.cluster_leiden_cpm(S, gamma=0.5, seed=7, min_size=3, min_mode="riaggancio")
    assert out2 == [list(range(8))]


def test_leiden_k_prefissato_col_merge_e_deterministico():
    pytest.importorskip("igraph")
    pytest.importorskip("leidenalg")
    S = _S_due_blocchi()
    a = I.cluster_leiden_cpm(S, gamma=0.5, seed=7, k=1, k_mode="merge")
    b = I.cluster_leiden_cpm(S, gamma=0.5, seed=7, k=1, k_mode="merge")
    assert a == b
    assert len([c for c in a if len(c) >= 2]) == 1
    nodi = sorted(i for c in a for i in c)
    assert nodi == list(range(8))


def test_leiden_k_e_min_size_si_leggono_dai_parametri(monkeypatch):
    """I due vincoli arrivano da `parametri` (env/attributo), non solo dagli argomenti."""
    pytest.importorskip("igraph")
    pytest.importorskip("leidenalg")
    S = _S_due_blocchi()
    monkeypatch.setattr(P, "CLUSTERING_LEIDEN_MIN_SIZE", 3)
    monkeypatch.setattr(P, "CLUSTERING_LEIDEN_MIN_MODE", "isolati")
    out = I.cluster_leiden_cpm(S, gamma=0.5, seed=7)
    assert [c for c in out if len(c) >= 2] == [[0, 1, 2, 3]]
    monkeypatch.setattr(P, "CLUSTERING_LEIDEN_MIN_SIZE", 1)
    monkeypatch.setattr(P, "CLUSTERING_LEIDEN_K", 1)
    monkeypatch.setattr(P, "CLUSTERING_LEIDEN_K_MODO", "merge")
    out2 = I.cluster_leiden_cpm(S, gamma=0.5, seed=7)
    assert len([c for c in out2 if len(c) >= 2]) == 1
