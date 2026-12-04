"""test_graph_pipeline.py — i contratti del modulo, in pochi secondi.

NON è la micro-fixture da 100 titoli che il ticket 15 chiedeva per intero: quella richiede che gli step
di `graph/steps/` siano chiamabili su un sottoinsieme, cioè il **ticket 14** (ancora da decidere con il
proprietario) — oggi gli step sono script a livello globale, e non si possono né importare né fermare a
100 titoli. Questa suite copre quello che si può coprire senza, e copre le due cose che più facilmente
si rompono in silenzio:

  1. **l'equivalenza delle nove varianti di diffusione**, ora unificate in `camminata.ppr` (ticket 07).
     Il test le riscrive come erano e verifica che la versione unica le riproduca *bit per bit*: è la
     prova del refactor, e resta come documentazione di quali varianti erano vere e quali no.
  2. **i contratti dell'artefatto che il prodotto legge** (`src/data/bolle.json`) e dei metadati del
     canone. Non sono test di comodo: sono le cose su cui `Bolle.js` costruisce, e se cambiano si vuole
     sapere — non scoprirlo dopo.

Cosa NON c'è, ed è dichiarato: la miscela, la chiusura triangolare, Leiden e la potatura al nucleo (i
passi 0–2 della costruzione) non si provano qui, perché non sono funzioni invocabili su un grafo piccolo.
"""
import json
import pathlib

import numpy as np
import pytest
import scipy.sparse as sp

from graph import camminata as C
from graph import canon as K
from graph import parametri as P

ROOT = pathlib.Path(__file__).resolve().parent.parent


# ------------------------------------------------------------------ 1. la diffusione, una volta sola

def _grafo_finto(n=60, semi=7):
    """Un grafo sparso deterministico, e un seme. Niente artefatti: si prova la matematica."""
    rng = np.random.default_rng(4)
    M = sp.random(n, n, density=0.05, random_state=4, format="csr").astype(np.float64)
    M = (M + M.T).tocsr()
    seme = rng.choice(n, size=semi, replace=False)
    pesi = rng.uniform(0.5, 6.0, size=semi)
    return C.transizione(M), seme, pesi


def test_ppr_riproduce_le_varianti_degli_arbitri():
    """Le nove copie erano quattro varianti. `camminata.ppr` le riproduce tutte, bit per bit.

    Le varianti vere, lette una per una dai nove file prima di cancellarle:
      · seme pesato con `pesi.sum()`      -> `alfa`, `soglia`, `liste`, `lettura`
      · seme pesato con `max(..., 1e-12)` -> `freddo`, `pesi`
      · seme UNIFORME `1/len(seme)`       -> `diffusione`
      · uscita normalizzata `r/r.sum()`   -> `ricetta` (e `diffondi`)

    `tol=0` spegne l'early stopping: il confronto e' sull'aritmetica del ciclo, non sulla
    convergenza — con la tolleranza di default `ppr` si ferma prima e i due vettori differiscono
    di ~1e-7 (che e' esattamente cio' che l'early stopping deve fare).
    """
    Tr, seme, pesi = _grafo_finto()
    for alpha in (0.15, 0.6, 0.9):
        for iters in (1, 5, 20):
            atteso = _a_mano(Tr, seme, pesi, alpha, iters, normalizza=False)
            np.testing.assert_array_equal(
                C.ppr(Tr, seme, pesi, alpha=alpha, iters=iters, tol=0), atteso)
            atteso_norm = _a_mano(Tr, seme, pesi, alpha, iters, normalizza=True)
            np.testing.assert_array_equal(
                C.ppr(Tr, seme, pesi, alpha=alpha, iters=iters, normalizza=True, tol=0), atteso_norm)


def _a_mano(Tr, seme, pesi, alpha, iters, normalizza):
    """Il ciclo com'era scritto in ognuna delle nove copie. È la stessa cosa, scritta di nuovo qui:
    se `camminata.ppr` cambia, questo test lo dice invece di lasciarlo passare."""
    e = np.zeros(Tr.shape[0], np.float64)
    e[seme] = np.asarray(pesi, np.float64) / max(float(np.sum(pesi)), 1e-12)
    r = e.copy()
    for _ in range(iters):
        r = alpha * e + (1 - alpha) * (r @ Tr)
    return r / r.sum() if normalizza else r


def test_ppr_seme_uniforme_e_il_caso_di_diffusione_py():
    Tr, seme, _ = _grafo_finto()
    e = np.zeros(Tr.shape[0], np.float64)
    e[seme] = 1.0 / len(seme)
    r = e.copy()
    for _ in range(9):
        r = 0.6 * e + (1 - 0.6) * (r @ Tr)
    np.testing.assert_array_equal(C.ppr(Tr, seme, None, alpha=0.6, iters=9), r)


def test_la_diffusione_del_motore_e_la_stessa_cosa():
    """`C.diffondi` non deve avere un ciclo suo: è `ppr` col seme costruito da `pesi_semi`."""
    Tr, seme, _ = _grafo_finto(n=40, semi=5)
    NEP = np.ones(Tr.shape[0], np.float32)
    NEP[seme[:2]] = 24.0
    plays = np.array([2, 30, 1, 1, 4])
    np.testing.assert_array_equal(
        C.diffondi(Tr, seme, plays, NEP, alpha=0.6, iters=15),
        C.ppr(Tr, seme, C.pesi_semi(seme, plays, NEP), alpha=0.6, iters=15, normalizza=True))


def test_il_ciclo_non_e_duplicato_da_nessuna_parte():
    """Il criterio di chiusura del ticket 07, in una riga: il ciclo di diffusione vive in UN modulo.

    Il ciclo e' oggi in `camminata.ppr_multi` (aggiornamento `R_next = TrT @ R`, due rami: con e
    senza early stopping). I moduli che lo contenevano una volta — `motore.py`, `bubbles.py`,
    `collocator.py` — non esistono piu', quindi il test scandisce il pacchetto invece di elencare
    file: il suo criterio e' "un solo posto", non "questi cinque file".
    """
    radice = ROOT / "services" / "graph"
    con_ciclo = {p.name for p in radice.rglob("*.py")
                 if "tests" not in p.parts and "R_next = TrT @ R" in p.read_text(encoding="utf-8")}
    assert con_ciclo == {"camminata.py"}


# ------------------------------------------------------------------ 2. l'artefatto che il prodotto legge

@pytest.fixture(scope="module")
def bolle():
    p = K.DATA / "bolle.json"
    if not p.exists():
        p = ROOT / "src" / "data" / "bolle.json"
    if not p.exists():
        p = ROOT / "tests" / "fixtures" / "bolle_synth.json"
    if not p.exists():
        pytest.skip(
            "Nessun artefatto o fixture trovato (mancano services/graph/data/bolle.json e tests/fixtures/bolle_synth.json)"
        )
    return json.loads(p.read_text(encoding="utf-8"))


def test_le_righe_di_transizione_sono_normalizzate(bolle):
    """`P` è una riga stocastica: se non lo fosse, la diffusione del prodotto perderebbe massa.

    QUESTA TOLLERANZA ERA 5e-3, e allargarla è stato il modo in cui un bug si è nascosto per un giorno.
    L'export arrotondava a 4 decimali senza rinormalizzare e le righe si scostavano da 1 fino a 7e-4:
    io ho visto lo scostamento e ho scelto una tolleranza che lo accogliesse. Adesso l'export
    rinormalizza (e scarta i pesi nulli), quindi la tolleranza può essere quella vera.
    """
    peggiori = [abs(sum(w for _, w in v["P"]) - 1.0) for v in bolle["bolle"].values() if v["P"]]
    assert peggiori and max(peggiori) < 1e-9, f"riga peggiore: {max(peggiori)}"
    zeri = [(b, d) for b, v in bolle["bolle"].items() for d, w in v["P"] if w <= 0.0]
    assert not zeri, f"{len(zeri)} archi con peso nullo: {zeri[:3]}"


def test_i_membri_di_ogni_bolla_sono_il_suo_conteggio(bolle):
    conta = {}
    for _, b in bolle["titoli"].items():
        conta[b] = conta.get(b, 0) + 1
    for b, v in bolle["bolle"].items():
        assert conta.get(int(b), 0) == v["n"], f"bolla {b}: n={v['n']}, membri={conta.get(int(b), 0)}"


def test_gli_id_delle_bolle_sono_validi(bolle):
    n = len(bolle["bolle"])
    fuori = [k for k, b in bolle["titoli"].items() if not (0 <= b < n)]
    assert not fuori, f"{len(fuori)} titoli puntano a bolle inesistenti: {fuori[:3]}"


def test_ogni_bolla_ha_un_nome_o_e_dichiarata_piccola(bolle):
    """Le bolle con centroide hanno `termini`; le 575 piccole no, ed è la verità. Nessuna via di mezzo."""
    senza = [b for b, v in bolle["bolle"].items() if not v.get("termini")]
    for b in senza:
        assert bolle["bolle"][b]["n"] < 40, f"bolla {b} senza termini ma con {bolle['bolle'][b]['n']} titoli"
    assert len(senza) < 700, f"{len(senza)} bolle senza termini: erano 575"


# ------------------------------------------------------------------ 3. i metadati, coi numeri già noti

def test_i_metadati_riproducono_i_numeri_noti():
    """I conteggi del canone sono un incrocio indipendente: se si sfalsano, la ricostruzione ha perso
    qualcosa per strada — ed è esattamente quello che è successo quando i titoli erano un array `<U`
    da 41 MB invece di un file di righe."""
    try:
        m = K.metadati()
    except FileNotFoundError as e:
        pytest.skip(f"Dati completi del canone non presenti sul disco locale (richiesti ~138 MB in graph/data/): {e}")
    # Numeri del canone V46 oggi in `services/graph/data/` (misurati il 04/12/2026). Cambiano quando
    # il canone si rigenera: e' il segnale che questo test deve dare, non rumore da aggiornare a caso.
    assert len(m["VOT"]) == 76_497
    assert int(m["COZY"].sum()) == 36_396
    assert int(m["IMP"].sum()) == 9_127
    assert int((m["NEP"] > 1).sum()) == 17_047
    assert (m["VOT"] > 0).sum() > 76_000


# ------------------------------------------------------------------ 4. i contratti di `canon` si accendono

def test_il_contratto_di_simmetria_protesta():
    A = sp.csr_matrix(np.array([[0.0, 1.0], [0.0, 0.0]]))
    with pytest.raises(Exception):
        K.assert_simmetrica(A, nome="prova", controlla=True)


def test_i_contratti_nuovi_protestano_sui_casi_corrotti():
    """Ogni contratto deve ACCENDERSI su un caso guasto: un contratto che non protesta mai non e' un
    contratto, e' un commento. Questi quattro nascono da errori veri del 16/10/2026."""
    # 1. massa: una riga che non somma a 1 (era il round a 4 decimali senza rinormalizzazione)
    R = sp.csr_matrix(np.array([[0.5, 0.4993], [0.0, 1.0]]))
    with pytest.raises(Exception):
        K.assert_stocastica(R, nome="prova", tol=1e-9, controlla=True)
    # 2. tempo: eta' in giorni da oggi, il passato ha eta' PIU' GRANDE
    with pytest.raises(Exception):
        K.assert_split_temporale(np.array([2.0, 3.0]), np.array([400.0, 500.0]), controlla=True)
    K.assert_split_temporale(np.array([400.0, 500.0]), np.array([2.0, 3.0]), controlla=True)
    # 3. allineamento: un array slittato di una riga
    with pytest.raises(Exception):
        K.assert_lunghezza_canone(np.array([1.0, 2.0, 3.0]), "prova", atteso=66_259, controlla=True)
    # 4. ordine: una lista "ordinata per attivazione" che non lo e'
    with pytest.raises(Exception):
        K.assert_monotonia_lista([("a", 0.1), ("b", 0.9)], "prova", controlla=True)
    K.assert_monotonia_lista([("a", 0.9), ("b", 0.1)], "prova", controlla=True)


def test_il_contratto_di_ordine_protesta_col_verso_sbagliato():
    """È il bug che è stato fatto TRE volte in una sera: `argsort(argsort(v))` è ASCENDENTE, quindi
    ordina per primi i valori più bassi.

    ATTENZIONE al verso, che ho sbagliato scrivendo questo test: `atteso_positivo=False` è il caso
    normale — `ordine[0]` è il MIGLIORE, quindi il rango correla NEGATIVAMENTE col punteggio. Con
    `atteso_positivo=True` (che chiederebbe al migliore di avere il punteggio più basso) un ordine
    rovesciato risulta perfettamente correlato e il contratto non ha niente da protestare — giustamente.
    """
    valori = np.array([1.0, 2.0, 3.0, 4.0, 5.0, 6.0])
    sbagliato = np.argsort(np.argsort(valori))        # crescente: il peggiore per primo
    with pytest.raises(Exception):
        K.assert_ordine(sbagliato, valori, nome="prova", atteso_positivo=False, controlla=True)
    giusto = np.argsort(-valori)                      # decrescente: il migliore per primo
    K.assert_ordine(giusto, valori, nome="prova", atteso_positivo=False, controlla=True)


def test_le_costanti_dei_parametri_hanno_una_sola_fonte():
    """`camminata` legge da `parametri`: se qualcuno scrive un numero a mano, questo test non lo prende —
    ma prende il caso in cui il valore non esista più."""
    assert 0.0 < P.ALPHA < 1.0
    assert P.ITER >= 1
    assert P.PESO_FILM_MAX >= 1
    assert P.DELTA_FASCIA > 0
