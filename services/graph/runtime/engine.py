"""engine.py — Runtime sparso per il grafo congelato V45.

PERCHÉ ESISTE.
Il motore storico di YACA (`motore.py` / `servizio.py`) è nato per servire raccomandazioni basate
sulle 3.497 partizioni in bolle (V10), con complessi waterfall per riga hero, micro-cluster e
ripescaggi.
Con la congelazione di V45 a 76.497 nodi (50.660.592 archi in `v45-triangolo.npz`),
questo modulo realizza il runtime puro per la camminata sparsa (Personalized PageRank):
  - carica l'artefatto V45 con provenance canonica;
  - simmetrizza preliminarmente `(W + W.T)` come fa `camminata.transizione_pronta()`, garantendo che
    sia la configurazione non potata (`pota=None`) sia quella potata (`pota=k`) abbiano supporto
    simmetrico e differiscano unicamente per la potatura (risolvendo il bug delle camminate a fondo cieco);
  - supporta la potatura top-k per riga (riducendo da ~50,6M a ~1,9M archi con pota=16);
  - supporta il caricamento diretto di transizioni già potate (`carica_transizione`) per evitare il burst
    di memoria di 50,6M archi all'avvio e rientrare stabilmente nel limite di 512 MiB del container;
  - calcola la transizione riga-stocastica e diffonde il PPR riusando le funzioni canoniche di
    `camminata.py` senza duplicazione di logica numerica;
  - calcola i pesi dei semi riusando canonicamente `camminata.pesi_semi(righe, plays, nep, tipi)`:
    rispetta il cap di ri-visioni per i film (min(plays, PESO_FILM_MAX=3)) e la proporzione degli
    episodi visti per le serie (1 + 2 x min(plays/nep, 1.0)), moltiplicati per il tipo di segnale;
  - espone `Engine.nep` (conteggio episodi per titolo) e accetta `frazione` (0..1) oltre a `plays`;
  - espone l'helper read-only `Engine.profilo_freddo(n_semi)` basato sulla soglia dichiarata
    `parametri.FREDDO_SOTTO` (3);
  - applica la regola del repository "dichiarare, non ingoiare": errori espliciti su pesi/frazioni invalidi,
    RuntimeError se il grafo non è caricato, e tracciamento in `ultimo_scarto` dei titoli fuori canone;
  - filtra per medium ("movie", "series", None) ed esclusi PRIMA di applicare il cap richiesto;
  - garantisce determinismo assoluto, zero I/O di rete, nessun download e nessuna scrittura su disco.
"""
from __future__ import annotations

from collections import defaultdict
from pathlib import Path
from typing import Any, Iterable

import numpy as np
import scipy.sparse as sp

from graph import assi as _assi
from graph import camminata as _cam
from graph import canon as K
from graph import kids as _kids
from graph import parametri as P
from graph import provenance as _PV

DEFAULT_CAP: int = 60
"""Cap di default per il numero massimo di raccomandazioni restituite da `raccomanda`.

PERCHÉ È UNA COSTANTE DI MODULO.
Non appartiene a `parametri.py` perché quella tabella è riservata ai parametri numerici
misurati/congelati di prodotto (es. ALPHA, ITER, POTA_PER_RIGA) e modificarla richiederebbe
una decisione di prodotto formale. Trattandosi di un valore di default dichiarativo per l'API
di runtime, è definito qui come costante di modulo visibile ed esplicita.
"""


def _rarita_da_voti(voti) -> np.ndarray | None:
    """L'AUTO-INFORMAZIONE DEL CANONE, normalizzata in (0, 1] e allineata alle righe.

    PERCHÉ ESISTE. Il punteggio servito era **solo massa** (`cand[idx]`): la camminata non sa
    distinguere «questo titolo assorbe massa perché è ovunque» da «questo titolo assorbe massa
    perché è esattamente il tuo gusto». Canon ha già lo strumento (`canon.auto_informazione`,
    -log2 della probabilità di popolarità) ma lo usava solo come **arbitro di misura**: nel
    percorso servito non entrava. Qui entra, come moltiplicatore.

    La normalizzazione è affine sull'auto-informazione (quindi lineare in BIT) e schiacciata in
    (0, 1] con un epsilon: il moltiplicatore può SOLO ridurre, mai gonfiare, e a
    `RARITA_GAMMA = 0` vale esattamente 1 su ogni titolo (comportamento identico a prima).
    L'epsilon evita lo zero esatto, che renderebbe indistinguibile la coda della coda.

    Args:
        voti: vote_count TMDB per riga (`metadati-canone.npz` -> `VOT`).

    Returns:
        Array `(N,)` in (0, 1], oppure `None` se i voti non sono disponibili (motore inerte).
    """
    if voti is None:
        return None
    v = np.maximum(np.asarray(voti, dtype=np.float64), 0.0) + 1.0
    si = -np.log2(v / v.sum())
    lo = float(np.min(si))
    hi = float(np.max(si))
    if not (np.isfinite(lo) and np.isfinite(hi)) or hi <= lo:
        return None
    x = (si - lo) / (hi - lo)                     # 1 = il piu' raro, 0 = il piu' popolare
    eps = 1e-6
    return (eps + (1.0 - eps) * x).astype(np.float64)   # in [eps, 1]: non supera mai 1


def _rarita_da_eta(
    vot,
    anno,
    is_tv=None,
    anno_rif: int | None = None,
    min_coorte: int = 30,
    temp: float = 2.0,
) -> np.ndarray | None:
    """Rarita' intrinseca corretta per eta' in (0, 1], disaccoppiata dall'anno di uscita.

    PERCHÉ ESISTE. `vote_count` grezzo confonde eta' con nicchia: un film del 2026 con 1.200
    voti ha avuto pochi mesi per accumulare voti, non e' di nicchia. Calcolando lo z-score di
    `log1p(VOT)` dentro la coorte d'eta' (separata per medium: anno per anno negli ultimi 10 anni
    rispetto ad `anno_rif`, poi a passi di 5 anni, con fallback alle statistiche globali del
    medium sotto `min_coorte` titoli e per `anno == 0`), `SI_age = 0.35 + 0.65 * sigmoid(-z / 2)`
    resta in (0.35, 1.0) e non supera mai 1 (il moltiplicatore puo' solo ridurre).
    Il binning relativo ad `anno_rif` rende la funzione invariante a traslazioni uniformi degli anni.
    """
    if vot is None or anno is None:
        return None
    v = np.maximum(np.nan_to_num(np.asarray(vot, dtype=np.float64), nan=0.0), 0.0)
    a = np.nan_to_num(np.asarray(anno, dtype=np.float64), nan=0.0).astype(np.int64)
    n = len(v)
    if n == 0:
        return np.zeros(0, dtype=np.float64)
    tv_arr = np.zeros(n, dtype=bool) if is_tv is None else np.asarray(is_tv, dtype=bool)

    if anno_rif is None:
        pos_a = a[a > 0]
        ref = int(pos_a.max()) if len(pos_a) else 2026
    else:
        ref = int(anno_rif)

    log_v = np.log1p(v)
    z_pop = np.zeros(n, dtype=np.float64)

    for tv_flag in (False, True):
        mask_m = tv_arr == tv_flag
        if not np.any(mask_m):
            continue
        anni_m = a[mask_m]
        lv_m = log_v[mask_m]

        pos_lv = lv_m[lv_m > 0]
        glob_med = float(np.median(pos_lv)) if len(pos_lv) else 3.0
        glob_iqr = float(np.subtract(*np.percentile(pos_lv, [75, 25]))) if len(pos_lv) else 1.5
        glob_scale = max(glob_iqr / 1.349, 0.5)

        z_m = np.zeros(len(lv_m), dtype=np.float64)
        # Esclude anno <= 0; ultimi 10 anni per anno singolo, precedenti a passi di 5 relativi a ref.
        bins = np.where(
            anni_m <= 0,
            -999_999,
            np.where(
                anni_m >= ref - 10,
                1_000_000 + (anni_m - ref),
                (anni_m - ref) // 5,
            ),
        )
        for b in np.unique(bins):
            idx_b = np.where(bins == b)[0]
            if b == -999_999 or len(idx_b) < min_coorte:
                med, scale = glob_med, glob_scale
            else:
                vals = lv_m[idx_b]
                med = float(np.median(vals))
                iqr = float(np.subtract(*np.percentile(vals, [75, 25])))
                scale = max(iqr / 1.349, 0.5)
            z_m[idx_b] = (lv_m[idx_b] - med) / scale

        z_pop[mask_m] = z_m

    sig = 1.0 / (1.0 + np.exp(np.clip(z_pop / float(temp), -10.0, 10.0)))
    return (0.35 + 0.65 * sig).astype(np.float64)


def _qualita_da_voti(voti, vave) -> np.ndarray | None:
    """Il termine di QUALITA' bayesiano asimmetrico (Ticket 06, §D.14).

    PERCHÉ ESISTE. La rarità da sola non distingue «poco votato perché è nuovo» da «poco votato perché
    nessuno l'ha voluto vedere». Il termine asimmetrico `clip((bayes - 5.5) / 1.5, 0.25, 1.0)**1.5`
    non dà alcun boost sopra 7,0 (un buon film da 7,0 non viene surclassato da un 8,3 solo perché
    più mainstream) ma penalizza nettamente sotto 6,2 (un B-movie da 5,9 scende a ~0,14x).

    Args:
        voti: vote_count TMDB per riga.
        vave: voto medio TMDB per riga.

    Returns:
        Array `(N,)` di moltiplicatori in [0.125, 1.0], oppure `None` se i metadati mancano.
    """
    if voti is None or vave is None:
        return None
    v = np.maximum(np.asarray(voti, dtype=np.float64), 0.0)
    a = np.nan_to_num(np.asarray(vave, dtype=np.float64), nan=0.0)
    m_conf = float(getattr(P, "BAYESIAN_M", 300.0))
    c_priore = float(getattr(P, "BAYESIAN_C", 6.5))
    bayes = (m_conf * c_priore + v * a) / (m_conf + v)
    base = float(getattr(P, "RANKING_BAYES_BASE", 7.0)) or 7.0
    esp = float(getattr(P, "RANKING_BAYES_EXP", 1.5))
    floor_val = 5.5
    scala = max(base - floor_val, 1e-6)
    return np.power(np.clip((bayes - floor_val) / scala, 0.25, 1.0), esp)


def _js_divergenza(p: np.ndarray, q: np.ndarray) -> float:
    """Divergenza di Jensen-Shannon in base 2 tra due distribuzioni su 3 fasce, in [0, 1]."""
    m = 0.5 * (p + q)
    mp = p > 0.0
    mq = q > 0.0
    kl_p = float(np.sum(p[mp] * np.log2(p[mp] / m[mp]))) if np.any(mp) else 0.0
    kl_q = float(np.sum(q[mq] * np.log2(q[mq] / m[mq]))) if np.any(mq) else 0.0
    return 0.5 * (kl_p + kl_q)


def _calcola_priori_fasce(fasce: np.ndarray, is_tv: np.ndarray) -> dict[str | None, np.ndarray]:
    """Distribuzioni a priori delle 3 fasce [testa, mezzo, coda] per medium e globale."""
    def _norm(arr: np.ndarray) -> np.ndarray:
        if len(arr) == 0:
            return np.full(3, 1.0 / 3.0, dtype=np.float64)
        c = np.bincount(arr, minlength=3).astype(np.float64)
        tot = float(c.sum())
        return c / tot if tot > 0.0 else np.full(3, 1.0 / 3.0, dtype=np.float64)

    p_all = _norm(fasce)
    p_mov = _norm(fasce[~is_tv]) if np.any(~is_tv) else p_all
    p_ser = _norm(fasce[is_tv]) if np.any(is_tv) else p_all
    return {
        None: p_all,
        "movie": p_mov,
        "series": p_ser,
        "tv": p_ser,
    }


def _distribuzione_target_utente(
    fasce: np.ndarray,
    seed_rows: Iterable[int],
    prior: np.ndarray,
    dirichlet_k: float,
    shift_testa: float,
) -> np.ndarray:
    """Stima p_u(f) dai semi con smoothing di Dirichlet e la sposta verso mezzo+coda."""
    rows_arr = np.fromiter((int(r) for r in seed_rows if 0 <= int(r) < len(fasce)), dtype=np.int64)
    if len(rows_arr) > 0:
        counts = np.bincount(fasce[rows_arr], minlength=3).astype(np.float64)
        n_u = float(len(rows_arr))
    else:
        counts = np.zeros(3, dtype=np.float64)
        n_u = 0.0

    k = max(float(dirichlet_k), 0.0)
    denom = n_u + k
    p_u = (counts + k * prior) / denom if denom > 0.0 else prior.copy()
    tot = float(p_u.sum())
    if tot > 0.0:
        p_u /= tot

    p_star = p_u.copy()
    shift = float(shift_testa)
    if shift < 0.0:
        nuova_testa = max(0.0, float(p_star[0]) + shift)
        spostato = float(p_star[0]) - nuova_testa
        p_star[0] = nuova_testa
        resto = float(p_star[1] + p_star[2])
        if resto > 1e-12:
            p_star[1] += spostato * (p_star[1] / resto)
            p_star[2] += spostato * (p_star[2] / resto)
        else:
            p_star[1] += 0.5 * spostato
            p_star[2] += 0.5 * spostato
    elif shift > 0.0:
        nuova_testa = min(1.0, float(p_star[0]) + shift)
        aggiunto = nuova_testa - float(p_star[0])
        p_star[0] = nuova_testa
        resto = float(p_star[1] + p_star[2])
        if resto > 1e-12:
            p_star[1] = max(0.0, p_star[1] - aggiunto * (p_star[1] / resto))
            p_star[2] = max(0.0, p_star[2] - aggiunto * (p_star[2] / resto))

    s_tot = float(p_star.sum())
    if s_tot > 0.0:
        p_star /= s_tot
    return p_star


def _applica_modulazione(
    cand: np.ndarray,
    rarita,
    gamma: float,
    qualita=None,
    delta: float = 0.0,
    esenti=None,
) -> np.ndarray:
    """`cand * rarita**gamma * qualita**delta`, con le uscite dichiarate che la rendono innocua.

    Si applica al vettore dei punteggi PRIMA dei filtri (nessun -inf è ancora stato scritto),
    quindi non c'è alcun `-inf * 0` da gestire. Con `gamma <= 0` e `delta <= 0`, o con i vettori
    assenti o di forma sbagliata, la funzione restituisce l'ingresso **identico**: è la leva per
    misurare il prima/dopo senza due versioni del codice.

    `esenti` sono le righe dei SEMI, che restano al punteggio non modulato. La ragione non è
    cosmetica: il seme è già tuo, e la sua posizione in classifica non è una raccomandazione ma
    un diagnostico. Modulandolo, una serie popolare e vista per intero finiva sotto una serie
    di nicchia vista a metà (misurato: 0,052 contro 0,0997), cioè il termine di rarità avrebbe
    riscritto il peso dei segnali — che è un'altra cosa e ha già la sua misura (`pesi_semi`).
    """
    g = float(gamma or 0.0)
    d = float(delta or 0.0)
    usa_r = g > 0.0 and rarita is not None and getattr(rarita, "shape", None) == cand.shape
    usa_q = d > 0.0 and qualita is not None and getattr(qualita, "shape", None) == cand.shape
    if not usa_r and not usa_q:
        return cand
    mod = cand
    if usa_r:
        mod = mod * _potenza_in_cache("r", rarita, g)
    if usa_q:
        mod = mod * _potenza_in_cache("q", qualita, d)
    if esenti is not None:
        idx = np.asarray(esenti, dtype=np.int64)
        if idx.size:
            mod[idx] = cand[idx]
    return mod


# TICKET 37: `rarita**gamma` e `qualita**delta` sono lo stesso vettore per tutte le B colonne di
# una chiamata (e per tutte le chiamate dello stesso motore): ricalcolare `np.power` 76.497
# volte per colonna era ~0,12 s per chiamata. La cache tiene un RIFERIMENTO all'array (l'id da
# solo puo' essere riusato dal GC) e la coppia potenza/esponente.
_POTENZE_CACHE: dict[str, tuple[object, float, np.ndarray]] = {}

def _potenza_in_cache(chiave: str, arr: np.ndarray, esp: float) -> np.ndarray:
    voce = _POTENZE_CACHE.get(chiave)
    if voce is not None and voce[0] is arr and float(voce[1]) == float(esp):
        return voce[2]
    pot = np.power(arr, esp)
    _POTENZE_CACHE[chiave] = (arr, float(esp), pot)
    return pot



class Engine:
    """Motore di raccomandazione sparso basato su camminata PageRank personalizzata."""

    FREDDO_SOTTO: int = P.FREDDO_SOTTO
    """Soglia dichiarata di prodotto (pari a 3) sotto cui un profilo utente è considerato 'freddo'."""

    def __init__(self) -> None:
        self.Tr: sp.csr_matrix | None = None
        self._TrT: sp.csr_matrix | None = None
        self.prov: dict | None = None
        self.n: int = 0
        self.percorso: str | None = None
        self.artefatto: str | None = None
        self.pota: int | None = None
        self.keys: list[str] = []
        self.row_of: dict[str, int] = {}
        self.is_tv: np.ndarray = np.zeros(0, dtype=bool)
        self.nep: np.ndarray = np.ones(0, dtype=np.float64)
        self.tmdb_ids: np.ndarray = np.zeros(0, dtype=np.int64)
        self.mediums: np.ndarray = np.empty(0, dtype=object)
        self.tono: np.ndarray | None = None
        self.complessita: np.ndarray | None = None
        self.kids_ok: np.ndarray | None = None
        self.kids_errore: str | None = None
        self.rarita: np.ndarray | None = None
        self.qualita: np.ndarray | None = None
        self.fasce: np.ndarray | None = None
        self._prior_fasce: dict[str | None, np.ndarray] = {}
        self.tmdb_to_indices: dict[int, list[int]] = {}
        self._chiavi_scartate: list[str] = []
        self.ultimo_scarto: dict[str, Any] = {
            "semi_fuori_canone": 0,
            "esclusi_fuori_canone": 0,
        }

    @staticmethod
    def profilo_freddo(n_semi: int) -> bool:
        """Determina se un profilo utente è 'freddo' in base al numero di semi forniti.

        PERCHÉ ESISTE.
        Usa la soglia dichiarata di prodotto `parametri.FREDDO_SOTTO` (pari a 3).
        Sotto 3 titoli, il profilo è considerato 'freddo' e richiede strategie di arricchimento
        da catalogo (ticket cold-start).
        """
        return int(n_semi) < P.FREDDO_SOTTO

    @property
    def TrT(self) -> sp.csr_matrix | None:
        """Matrice trasposta CSR del grafo di transizione, cachata per batched PPR."""
        if self._TrT is None and self.Tr is not None:
            self._TrT = self.Tr.T.tocsr()
        return self._TrT

    def _init_canone(self, n: int) -> None:
        """Inizializza le strutture del canone titoli, mappature TMDB e nep per N nodi."""
        canon_keys, canon_row_of, canon_n, canon_is_tv = K.titoli()

        if n == canon_n:
            self.keys = list(canon_keys)
            self.row_of = dict(canon_row_of)
            self.is_tv = np.asarray(canon_is_tv, dtype=bool)
            meta = K.metadati()
            self.nep = np.asarray(meta["NEP"], dtype=np.float64)
            vot = meta.get("VOT")
            anno = meta.get("ANNO")
            if vot is not None and anno is not None:
                self.rarita = _rarita_da_eta(vot, anno, self.is_tv)
            else:
                self.rarita = _rarita_da_voti(vot)
            self.qualita = _qualita_da_voti(vot, meta.get("VAVE"))
            if vot is not None and len(vot) == n:
                self.fasce = K.fasce(vot)
                self._prior_fasce = _calcola_priori_fasce(self.fasce, self.is_tv)
            else:
                self.fasce = None
                self._prior_fasce = {}
            self.anime = np.asarray(meta["ANIME"], dtype=bool) if ("ANIME" in meta and meta["ANIME"] is not None) else np.zeros(n, dtype=bool)
            try:
                self.tono, self.complessita = _assi.carica_assi()
                self.assi_errore = None
            except Exception as exc:
                self.tono = np.zeros(n, dtype=np.float32)
                self.complessita = np.zeros(n, dtype=np.float32)
                self.assi_errore = str(exc)
            kok, kerr = _kids.carica_kids_ok(n)
            self.kids_ok = kok
            self.kids_errore = kerr
        else:
            # Consente fixture o sottomatrici di test con dimensione diversa
            self.keys = [f"item:{i}" for i in range(n)]
            self.row_of = {k: i for i, k in enumerate(self.keys)}
            self.is_tv = np.zeros(n, dtype=bool)
            self.nep = np.ones(n, dtype=np.float64)
            self.rarita = np.ones(n, dtype=np.float64)
            self.qualita = np.ones(n, dtype=np.float64)
            self.fasce = None
            self._prior_fasce = {}
            self.anime = np.zeros(n, dtype=bool)
            self.tono = np.zeros(n, dtype=np.float32)
            self.complessita = np.zeros(n, dtype=np.float32)
            self.kids_ok = np.ones(n, dtype=bool)
            self.kids_errore = None

        self.tmdb_ids = np.zeros(n, dtype=np.int64)
        self.mediums = np.empty(n, dtype=object)
        for i, k in enumerate(self.keys):
            parti = k.split(":", 1)
            self.tmdb_ids[i] = int(parti[1]) if len(parti) > 1 and parti[1].isdigit() else i
            self.mediums[i] = "series" if self.is_tv[i] else "movie"

        self.tmdb_to_indices = {}
        for idx, tid in enumerate(self.tmdb_ids):
            self.tmdb_to_indices.setdefault(int(tid), []).append(idx)

    @classmethod
    def carica(
        cls,
        path: str | Path | None = None,
        pota: int | None = None,
    ) -> Engine:
        """Carica l'artefatto V45 con simmetrizzazione e potatura opzionale per riga.

        Args:
            path: Percorso al file `.npz` di V45. Se None, carica il default congelato:
                  `services/graph/data/v45/v45-triangolo.npz` (V45, non V46: il servizio HTTP non passa
                  di qui — usa `carica_transizione()`, che risolve `data/v46-transizione/`).
            pota: Numero di archi massimi da tenere per riga (es. 16, 32, 64).
                  Se None, conserva tutti gli archi del grafo senza potatura.

        Returns:
            Istanza di `Engine` configurata e pronta all'uso.
        """
        if path is None:
            path = (
                Path(__file__).resolve().parents[1]
                / "data"
                / "v45"
                / "v45-triangolo.npz"
            )
        path = Path(path)
        if not path.is_file():
            raise FileNotFoundError(f"Artefatto non trovato: {path}")

        M, prov = _PV.leggi(path)
        n = M.shape[0]

        # SIMMETRIZZAZIONE PREVENTIVA: il triangolo V45 su disco è asimmetrico.
        # Come fa canonicamente `camminata.transizione_pronta()` con `(W + W.T)`, simmetrizziamo
        # in ENTRAMBI i percorsi (sia pota=None che pota=k) in modo che le due configurazioni
        # differiscano unicamente per la potatura e non per la topologia del grafo sottostante.
        M = (M + M.T).tocsr()

        if pota is not None:
            # Riuso della potatura canonica: top-k archi per riga e simmetrizzazione
            M = _cam.pota(M, k=int(pota))

        Tr = _cam.transizione(M)
        del M  # Rilascia immediatamente la matrice per contenere il picco di memoria

        inst = cls()
        inst.Tr = Tr
        inst.prov = prov
        inst.n = n
        inst.percorso = str(path)
        inst.artefatto = _PV.chiave_cache(path, pota=pota)
        inst.pota = pota
        inst._init_canone(n)

        return inst

    @classmethod
    def carica_transizione(
        cls,
        path: str | Path | None = None,
        pota: int | None = None,
    ) -> Engine:
        """Carica una matrice di transizione o adiacenza già potata e precalcolata.

        PERCHÉ ESISTE.
        In un ambiente vincolato a 512 MiB (es. container Docker di produzione), caricare
        l'artefatto grezzo V45 da 50,6 milioni di archi produce un picco transitorio di RSS
        (~627 MiB) anche se poi la matrice viene potata a 1,9M archi.
        Questo metodo carica direttamente l'artefatto pre-potato (scritto da `prepara.py`
        o da `camminata.transizione_pronta`), eliminando il picco di avvio e consentendo
        all'Engine di avviarsi stabilmente in meno di 100 MiB di memoria totale.

        Args:
            path: Percorso al file `.npz` pre-potato. Se None, cerca nel percorso predefinito
                  `services/graph/data/v46-transizione/`.
            pota: Valore di potatura atteso o dichiarato. Se None, viene dedotto dai parametri
                  della provenienza inclusa nel file `.npz`.

        Returns:
            Istanza di `Engine` configurata e pronta all'uso.
        """
        if path is None:
            cartella = Path(__file__).resolve().parents[1] / "data" / "v46-transizione"
            if pota is not None:
                candidato = cartella / f"transizione-pota{pota}.npz"
            else:
                candidato = cartella / "transizione-pota16.npz"
            if not candidato.is_file():
                files = sorted(cartella.glob("*.npz")) if cartella.is_dir() else []
                if files:
                    candidato = files[0]
                else:
                    raise FileNotFoundError(
                        "Artefatto transizione mancante: transizione-pota16.npz. "
                        "Rigenerare con: PYTHONPATH=services python -m graph.runtime.prepara --pota 16"
                    )
            path = candidato

        path = Path(path)
        if not path.is_file():
            raise FileNotFoundError(
                "Artefatto transizione mancante: transizione-pota16.npz. "
                "Rigenerare con: PYTHONPATH=services python -m graph.runtime.prepara --pota 16"
            )

        M, prov = _PV.leggi(path)
        n = M.shape[0]

        if pota is None and prov and "params" in prov:
            pota = prov["params"].get("pota")

        # Verifica se la matrice è già riga-stocastica: se le righe con grado > 0 sommano già
        # a ~1.0, non serve alcuna ri-normalizzazione.
        deg = np.asarray(M.sum(1)).ravel()
        vive = deg > 0
        if vive.any() and np.allclose(deg[vive], 1.0, atol=1e-4):
            Tr = M.tocsr()
        else:
            Tr = _cam.transizione(M)
        del M

        inst = cls()
        inst.Tr = Tr
        inst.prov = prov
        inst.n = n
        inst.percorso = str(path)
        inst.artefatto = _PV.chiave_cache(path, pota=pota)
        inst.pota = pota
        inst._init_canone(n)

        return inst

    @staticmethod
    def _chiave_per_log(item: Any) -> str:
        """La chiave di un seme cosi' come e' arrivata, per poterla NOMINARE in un log.

        `_parse_seme` ritorna `None` quando il titolo e' fuori canone e la chiave si perde:
        il chiamante saprebbe dire «1 scarto» ma non «quale». Questo estrattore non valida
        niente — serve solo a non lasciare anonimo uno scarto.
        """
        if isinstance(item, str):
            return item
        if isinstance(item, dict):
            k = item.get("key")
            if k:
                return str(k)
            if "tmdbId" in item:
                pref = "tv" if item.get("medium") in ("tv", "series", "show") else "movie"
                return f"{pref}:{item['tmdbId']}"
            return ""
        if isinstance(item, (tuple, list)) and item:
            return str(item[0])
        return str(item)[:40]

    def _parse_seme(self, item: Any) -> dict | None:
        """Estrae i parametri di un seme validandone i campi.

        Supporta:
        - tuple o liste: `(key, peso, tipo)`, `(key, peso)`, `(key,)`, o con plays/frazione;
        - stringhe pure: `"movie:603"`;
        - dizionari con chiavi: `key`, `tmdbId`, `medium`, `peso`, `tipo`, `plays`, `frazione`, `nep`.

        DICHIARARE, NON INGOIARE:
        - `peso`: se specificato, ha precedenza assoluta sulla formula di pesatura. Se non valido
          (stringa non numerica, negativo o NaN), solleva `ValueError`.
        - `plays`: se non valido, solleva `ValueError` (default: 1.0).
        - `frazione`: float in [0.0, 1.0]; se non valida solleva `ValueError`.
        - `nep`: conteggio episodi esplicito; se sconosciuto o <= 1, per le serie si calcola
          `plays = PESO_SERIE_BASE + PESO_SERIE_FASCIA * frazione` impostando nep=1.0, garantendo
          che il tetto del ramo film in camminata.pesi_semi (min(plays, 3)) sia una no-op e preservi
          esattamente la formula dichiarata [1, 3] senza numeri arbitrari.

        Returns:
            Dizionario con parametri del seme validato o None se fuori dal canone.
        """
        key = None
        peso = None
        tipo = None
        signals = None
        plays = None
        frazione = None
        nep = None
        watched = None
        library_only = None

        if isinstance(item, dict):
            key = item.get("key")
            peso = item.get("peso")
            tipo = item.get("tipo")
            signals = item.get("signals")
            plays = item.get("plays")
            frazione = item.get("frazione")
            nep = item.get("nep")
            watched = item.get("watched")
            library_only = item.get("library_only")
            if library_only is True:
                watched = False
                if not tipo and not signals:
                    tipo = "library"
            elif watched is False:
                if not tipo and not signals:
                    tipo = "library"
            elif tipo == "library":
                if watched is None:
                    watched = False
            if not key:
                tmdb_id = item.get("tmdbId") if "tmdbId" in item else (item.get("tmdb_id") or item.get("tmdb"))
                medium = item.get("medium")
                if tmdb_id is not None:
                    try:
                        tid_int = int(tmdb_id)
                    except (ValueError, TypeError) as exc:
                        raise ValueError(f"tmdbId non valido: {tmdb_id!r}") from exc
                    pref = "tv" if medium in ("tv", "series", "show") else "movie"
                    key = f"{pref}:{tid_int}"
        elif isinstance(item, (tuple, list)):
            if len(item) == 1:
                key = item[0]
            elif len(item) == 2:
                key, peso = item[0], item[1]
            elif len(item) == 3:
                key, peso, tipo = item[0], item[1], item[2]
            elif len(item) == 4:
                key, peso, tipo, plays = item[0], item[1], item[2], item[3]
            elif len(item) >= 5:
                key, peso, tipo, plays, frazione = item[0], item[1], item[2], item[3], item[4]
            if tipo == "library":
                watched = False
        elif isinstance(item, str):
            key = item

        # Validazione esplicita del peso (se fornito come override numerico)
        explicit_peso = None
        if peso is not None:
            try:
                explicit_peso = float(peso)
            except (ValueError, TypeError) as exc:
                raise ValueError(
                    f"peso non valido: {peso!r} (deve essere un numero float/int >= 0)"
                ) from exc
            if np.isnan(explicit_peso) or explicit_peso < 0.0:
                raise ValueError(
                    f"peso non valido: {peso!r} (deve essere un numero finito >= 0)"
                )

        # Validazione plays
        pl = None
        if plays is not None:
            try:
                pl = float(plays)
            except (ValueError, TypeError) as exc:
                raise ValueError(
                    f"plays non valido: {plays!r} (deve essere un numero float/int >= 0)"
                ) from exc
            if np.isnan(pl) or pl < 0.0:
                raise ValueError(
                    f"plays non valido: {plays!r} (deve essere un numero finito >= 0)"
                )

        # Validazione frazione (0..1)
        fr = None
        if frazione is not None:
            try:
                fr = float(frazione)
            except (ValueError, TypeError) as exc:
                raise ValueError(
                    f"frazione non valida: {frazione!r} (deve essere compresa tra 0.0 e 1.0)"
                ) from exc
            if np.isnan(fr) or fr < 0.0 or fr > 1.0:
                raise ValueError(
                    f"frazione non valida: {frazione!r} (deve essere compresa tra 0.0 e 1.0)"
                )

        # Validazione nep esplicito
        np_val = None
        if nep is not None:
            try:
                np_val = float(nep)
            except (ValueError, TypeError) as exc:
                raise ValueError(
                    f"nep non valido: {nep!r} (deve essere un numero float/int >= 0)"
                ) from exc
            if np.isnan(np_val) or np_val < 0.0:
                raise ValueError(
                    f"nep non valido: {nep!r} (deve essere un numero finito >= 0)"
                )

        if not key or key not in self.row_of:
            return None

        row_idx = self.row_of[key]
        is_series = bool(self.is_tv[row_idx]) if len(self.is_tv) > row_idx else key.startswith("tv:")

        # Determinazione nep effettivo
        if np_val is not None:
            nep_effettivo = np_val
        elif len(self.nep) > row_idx:
            nep_effettivo = float(self.nep[row_idx])
        else:
            nep_effettivo = 1.0

        # Quando nep è sconosciuto o 0, si ripiega sulla regola del film (min(plays, 3))
        # impostando nep_effettivo = 1.0 per attivare il ramo film in camminata.pesi_semi
        if nep_effettivo <= 0.0:
            nep_effettivo = 1.0

        # Determinazione plays effettivo
        if is_series:
            if fr is not None:
                if nep_effettivo > 1.0:
                    plays_effettivo = fr * nep_effettivo
                else:
                    # Quando nep <= 1.0 (episodi sconosciuti o singoli), pesi_semi applica il ramo film
                    # min(plays, PESO_FILM_MAX=3). Applicando la formula canonica delle serie:
                    # plays = PESO_SERIE_BASE + PESO_SERIE_FASCIA * fr (compreso in [1, 3]),
                    # min(plays, 3) risulta una no-op e il peso finale è esattamente quello dichiarato.
                    plays_effettivo = float(P.PESO_SERIE_BASE + P.PESO_SERIE_FASCIA * fr)
            elif pl is not None:
                plays_effettivo = pl
            else:
                plays_effettivo = 1.0
        else:
            # Per i film nep_effettivo resta 1.0 e plays conta le ri-visioni
            nep_effettivo = 1.0
            plays_effettivo = pl if pl is not None else 1.0

        return {
            "row": row_idx,
            "explicit_peso": explicit_peso,
            "tipo": tipo,
            "signals": signals,
            "plays": plays_effettivo,
            "nep": nep_effettivo,
            "watched": watched,
            "library_only": library_only,
        }

    def _parse_esclusi(self, esclusi: Iterable[Any]) -> tuple[set[int], int]:
        """Converte elementi esclusi in indici di riga, contando quelli fuori canone.

        Returns:
            Tupla `(indici_trovati, conteggio_fuori_canone)`.
        """
        indici: set[int] = set()
        fuori_canone: int = 0

        for item in esclusi:
            trovato = False
            if isinstance(item, str):
                if item in self.row_of:
                    indici.add(self.row_of[item])
                    trovato = True
                elif item.isdigit():
                    tid = int(item)
                    righe = self.tmdb_to_indices.get(tid, ())
                    if righe:
                        indici.update(righe)
                        trovato = True
            elif isinstance(item, (int, np.integer)):
                righe = self.tmdb_to_indices.get(int(item), ())
                if righe:
                    indici.update(righe)
                    trovato = True
            elif isinstance(item, dict):
                k = item.get("key")
                if not k and "tmdbId" in item and "medium" in item:
                    pref = "tv" if item["medium"] in ("tv", "series", "show") else "movie"
                    k = f"{pref}:{item['tmdbId']}"
                if k and k in self.row_of:
                    indici.add(self.row_of[k])
                    trovato = True
                elif "tmdbId" in item:
                    try:
                        tid = int(item["tmdbId"])
                        righe = self.tmdb_to_indices.get(tid, ())
                        if righe:
                            indici.update(righe)
                            trovato = True
                    except (ValueError, TypeError):
                        pass
            elif isinstance(item, (tuple, list)) and len(item) == 2:
                m, tid = item
                pref = "tv" if m in ("tv", "series", "show") else "movie"
                k = f"{pref}:{tid}"
                if k in self.row_of:
                    indici.add(self.row_of[k])
                    trovato = True

            if not trovato:
                fuori_canone += 1

        return indici, fuori_canone

    def _prepara_semi_vettore(self, semi: list | tuple) -> tuple[list[int], list[float], int]:
        """Converte una specifica semi in vettori di righe e pesi, applicando le regole di segnale e libreria.

        Returns:
            Tupla (final_rows, final_pesi, semi_fuori_canone).
        """
        parsed_seeds: list[dict] = []
        semi_fuori_canone = 0
        self._chiavi_scartate: list[str] = []

        for s in semi:
            parsed = self._parse_seme(s)
            if parsed is not None:
                parsed_seeds.append(parsed)
            else:
                semi_fuori_canone += 1
                chiave = self._chiave_per_log(s)
                if chiave:
                    self._chiavi_scartate.append(chiave)

        if not parsed_seeds:
            return [], [], semi_fuori_canone

        # Raggruppamento per titolo (riga di canone):
        grouped_by_row: dict[int, list[dict]] = defaultdict(list)
        for s in parsed_seeds:
            grouped_by_row[s["row"]].append(s)

        final_rows = []
        final_pesi = []

        for r_idx, items in grouped_by_row.items():
            # 1. Override numerico esplicito
            exp_override = next((it["explicit_peso"] for it in items if it["explicit_peso"] is not None), None)
            if exp_override is not None:
                final_rows.append(r_idx)
                final_pesi.append(float(exp_override))
                continue

            # 2. Aggregazione segnali e verifica cronologia vs libreria
            all_signals: set[str] = set()
            history_plays = []
            history_neps = []
            has_history = False
            is_never_watched = False

            for it in items:
                t_val = it.get("tipo")
                sigs = it.get("signals")
                w_flag = it.get("watched")
                lib_only = it.get("library_only")

                if lib_only is True or w_flag is False:
                    is_never_watched = True

                if sigs:
                    if isinstance(sigs, (list, tuple, set)):
                        for s_ in sigs:
                            all_signals.add(str(s_.get("type", s_.get("tipo")) if isinstance(s_, dict) else s_).lower())
                    else:
                        all_signals.add(str(sigs).lower())
                if t_val:
                    all_signals.add(str(t_val).lower())

                if t_val == "watched" or "watched" in all_signals or w_flag is True:
                    has_history = True
                    history_plays.append(it["plays"])
                    history_neps.append(it["nep"])
                elif it["plays"] is not None and it["plays"] > 1.0 and not is_never_watched:
                    has_history = True
                    history_plays.append(it["plays"])
                    history_neps.append(it["nep"])

            other_signals = all_signals - {"library"}
            if has_history or other_signals:
                eff_signals = list(other_signals) if other_signals else ["watched"]
                eff_plays = max(history_plays) if history_plays else (items[0]["plays"] if items else 1.0)
                eff_nep = history_neps[0] if history_neps else (items[0]["nep"] if items else 1.0)
                base_calc = _cam.pesi_semi(np.array([0]), np.array([eff_plays]), np.array([eff_nep]))[0]
                w_calc = _cam.calcola_peso_segnale(
                    base_val=base_calc,
                    t=eff_signals,
                )
            else:
                w_calc = 1.0

            final_rows.append(r_idx)
            final_pesi.append(min(5.0, float(w_calc)))

        return final_rows, final_pesi, semi_fuori_canone

    def diffusione(self, semi: list | tuple) -> np.ndarray | None:
        """La camminata su un insieme di semi come VETTORE DENSO, senza il taglio top-k.

        PERCHÉ ESISTE. `raccomanda` restituisce i migliori k, ma per far pesare TUTTI i semi del profilo
        dentro ogni riga serve il vettore completo: è la base con cui si mescola la camminata del singolo
        cluster (`PROFILO_PESO`). Il vettore esce **già modulato** da rarità e qualità (con i semi esenti),
        perché è così che entra nel punteggio: mescolare un vettore modulato con uno grezzo produrrebbe
        una scala incoerente fra le due componenti.

        Args:
            semi: lista di specifiche seme (qualsiasi forma ammessa da `_prepara_semi_vettore`).

        Returns:
            Array denso `(N,)` di massa, oppure `None` se nessun seme è nel canone.
        """
        if self.Tr is None:
            raise RuntimeError(
                "Nessun grafo caricato nell'Engine: invocare prima 'Engine.carica()' "
                "o 'Engine.carica_transizione()'."
            )
        final_rows, final_pesi, _ = self._prepara_semi_vettore(semi)
        if not final_rows:
            return None
        r = _cam.ppr(
            self.Tr,
            seme=final_rows,
            pesi=final_pesi,
            alpha=P.ALPHA,
            iters=P.ITER,
            normalizza=True,
            tol=getattr(P, "PPR_TOL", 1e-5),
        )
        return _applica_modulazione(
            r,
            getattr(self, "rarita", None),
            getattr(P, "RARITA_GAMMA", 0.0),
            qualita=getattr(self, "qualita", None),
            delta=getattr(P, "RARITA_QUALITA_DELTA", 0.0),
            esenti=final_rows,
        )

    def _seleziona_top_calibrato(
        self,
        cand: np.ndarray,
        valid_idx: np.ndarray,
        cap: int,
        seed_rows: Iterable[int],
        medium: str | None,
    ) -> np.ndarray:
        """Seleziona i top-k candidati applicando la Calibrated Popularity (Steck 2018) dentro il gate."""
        k = min(cap, len(valid_idx))
        if k <= 0:
            return np.zeros(0, dtype=np.int64)

        lam = float(getattr(P, "CALIBRAZIONE_PESO", 0.0) or 0.0)
        gate = int(getattr(P, "CALIBRAZIONE_GATE", 80) or 0)
        fasce = getattr(self, "fasce", None)

        if lam <= 0.0 or gate <= 0 or fasce is None or len(fasce) != self.n or len(valid_idx) <= 1:
            if k < len(valid_idx):
                rel_top = np.argpartition(-cand[valid_idx], k - 1)[:k]
                top_idx = valid_idx[rel_top]
            else:
                top_idx = valid_idx
            return top_idx[np.argsort(-cand[top_idx], kind="stable")]

        m_pool = min(max(gate, k), len(valid_idx))
        if m_pool < len(valid_idx):
            rel_pool = np.argpartition(-cand[valid_idx], m_pool - 1)[:m_pool]
            pool_idx = valid_idx[rel_pool]
        else:
            pool_idx = valid_idx
        pool_idx = pool_idx[np.argsort(-cand[pool_idx], kind="stable")]

        gate_idx = pool_idx[:gate]
        tail_idx = pool_idx[gate:k]
        g = len(gate_idx)
        n_pick = min(k, g)
        if n_pick <= 1 or g <= 1:
            return pool_idx[:k]

        priors = getattr(self, "_prior_fasce", None)
        if not priors or medium not in priors:
            priors = _calcola_priori_fasce(fasce, self.is_tv)
            self._prior_fasce = priors
        prior = priors.get(medium, priors[None])

        dir_k = float(getattr(P, "CALIBRAZIONE_DIRICHLET_K", 5))
        shift = float(getattr(P, "CALIBRAZIONE_SHIFT_TESTA", -0.10))
        p_star = _distribuzione_target_utente(fasce, seed_rows, prior, dir_k, shift)

        scores_gate = cand[gate_idx].astype(np.float64, copy=False)
        s_max = float(scores_gate[0])
        s_min = float(scores_gate[-1])
        if s_max > s_min + 1e-18:
            rel = (scores_gate - s_min) / (s_max - s_min)
        elif s_max > 0.0:
            rel = np.ones(g, dtype=np.float64)
        else:
            rel = np.zeros(g, dtype=np.float64)

        bands_gate = fasce[gate_idx]
        bands_list = [int(x) for x in bands_gate.tolist()]
        counts_L = [0.0, 0.0, 0.0]
        available = np.ones(g, dtype=bool)
        chosen_gate = np.empty(n_pick, dtype=np.int64)
        js_b = np.empty(3, dtype=np.float64)
        # TICKET 37: `_js_divergenza` su 3 fasce chiamata 3 volte per posizione (36.960 chiamate
        # sul solo banco di sviluppo, ~10,6 ms per selezione) diventa uno scalare in Python puro.
        # La formula e' la stessa (base 2, m = (p+q)/2, termini solo su p>0 / q>0).
        import math as _math
        _p0, _p1, _p2 = (float(p_star[0]), float(p_star[1]), float(p_star[2]))
        _log2 = _math.log2

        def _js3(pl: tuple[float, float, float],
                 ql: tuple[float, float, float]) -> float:
            kl_p = 0.0
            kl_q = 0.0
            for pi, qi in zip(pl, ql):
                mi = 0.5 * (pi + qi)
                if pi > 0.0:
                    kl_p += pi * _log2(pi / mi)
                if qi > 0.0:
                    kl_q += qi * _log2(qi / mi)
            return 0.5 * (kl_p + kl_q)

        for t in range(n_pick):
            denom = float(t + 1)
            q0 = counts_L[0] / denom
            q1 = counts_L[1] / denom
            q2 = counts_L[2] / denom
            js_b[0] = _js3((_p0, _p1, _p2), ((counts_L[0] + 1.0) / denom, q1, q2))
            js_b[1] = _js3((_p0, _p1, _p2), (q0, (counts_L[1] + 1.0) / denom, q2))
            js_b[2] = _js3((_p0, _p1, _p2), (q0, q1, (counts_L[2] + 1.0) / denom))
            obj = (1.0 - lam) * rel - lam * js_b[bands_gate]
            obj[~available] = -np.inf
            best_pos = int(np.argmax(obj))
            available[best_pos] = False
            counts_L[bands_list[best_pos]] += 1.0
            chosen_gate[t] = gate_idx[best_pos]

        if len(tail_idx) > 0:
            return np.concatenate([chosen_gate, tail_idx])
        return chosen_gate

    def raccomanda(
        self,
        semi: list | tuple,
        cap: int = DEFAULT_CAP,
        medium: str | None = None,
        esclusi: Iterable[Any] = (),
        tono: float = 0.0,
        complessita: float = 0.0,
        anime: bool | str | None = None,
        kids: bool = False,
    ) -> list[dict]:
        """Esegue Personalized PageRank e restituisce i top raccomandati ordinati per punteggio.

        DICHIARARE, NON INGOIARE:
        - Se invocato senza grafo caricato (Tr is None), solleva RuntimeError.
        - Se peso/plays/frazione nei semi è invalido, solleva ValueError.
        - I pesi dei semi sono calcolati tramite `camminata.pesi_semi(righe, plays, nep, tipi)`,
          tenendo conto delle ri-visioni dei film (tetto a 3) e della frazione di serie vista.
          Un eventuale `peso` numerico esplicito sovrascrive la formula.
        - Se i semi o gli esclusi sono fuori dal canone, vengono saltati ma il loro conteggio
          è registrato in `self.ultimo_scarto` per trasparenza del chiamante.

        Args:
            semi: Lista di tuple o dizionari con specifica semi (key, peso, tipo, plays, frazione, nep).
            cap: Numero massimo di risultati da restituire (default `DEFAULT_CAP` = 60).
            medium: Filtro medium in ("movie", "series", None). "tv" è ammesso come sinonimo di "series".
            esclusi: Collezione di chiavi, tmdbId o dizionari da escludere prima del cap.

        Returns:
            Lista di dizionari `[{key, tmdbId, medium, punteggio}]` ordinati per punteggio decrescente.
        """
        if self.Tr is None:
            raise RuntimeError(
                "Nessun grafo caricato nell'Engine: invocare prima 'Engine.carica()' "
                "o 'Engine.carica_transizione()'."
            )

        if medium is not None:
            if medium not in ("movie", "series", "tv"):
                raise ValueError(
                    f"medium non valido: {medium!r} (ammessi 'movie', 'series', None)"
                )

        try:
            tono_val = float(tono) if tono is not None else 0.0
            if np.isnan(tono_val) or tono_val < -1.0 or tono_val > 1.0:
                raise ValueError(f"tono non valido: {tono!r} (deve essere compreso tra -1.0 e 1.0)")
        except (TypeError, ValueError) as exc:
            raise ValueError(f"tono non valido: {tono!r} (deve essere compreso tra -1.0 e 1.0)") from exc

        try:
            comp_val = float(complessita) if complessita is not None else 0.0
            if np.isnan(comp_val) or comp_val < -1.0 or comp_val > 1.0:
                raise ValueError(f"complessita non valida: {complessita!r} (deve essere compresa tra -1.0 e 1.0)")
        except (TypeError, ValueError) as exc:
            raise ValueError(f"complessita non valida: {complessita!r} (deve essere compresa tra -1.0 e 1.0)") from exc

        final_rows, final_pesi, semi_fuori_canone = self._prepara_semi_vettore(semi)
        escl_indici, esclusi_fuori_canone = self._parse_esclusi(esclusi)

        self.ultimo_scarto = {
            "semi_fuori_canone": semi_fuori_canone,
            "esclusi_fuori_canone": esclusi_fuori_canone,
            "semi_scartati": list(getattr(self, "_chiavi_scartate", []) or []),
        }

        if cap <= 0 or not final_rows:
            return []

        # Camminata PPR riga-stocastica con early stopping
        r = _cam.ppr(
            self.Tr,
            seme=final_rows,
            pesi=final_pesi,
            alpha=P.ALPHA,
            iters=P.ITER,
            normalizza=True,
            tol=getattr(P, "PPR_TOL", 1e-5),
        )

        cand = r.copy()
        cand = _applica_modulazione(
            cand,
            self.rarita,
            getattr(P, "RARITA_GAMMA", 0.0),
            qualita=getattr(self, "qualita", None),
            delta=getattr(P, "RARITA_QUALITA_DELTA", 0.0),
            esenti=final_rows,
        )

        # Applicazione filtro medium prima del cap
        if medium == "movie":
            cand[self.is_tv] = -np.inf
        elif medium in ("series", "tv"):
            cand[~self.is_tv] = -np.inf

        # Applicazione esclusione prima del cap
        if escl_indici:
            cand[list(escl_indici)] = -np.inf

        # Applicazione filtro anime prima del cap (Ticket 11)
        if (anime is True or anime == "only") and getattr(self, "anime", None) is not None:
            cand[~self.anime] = -np.inf
        elif anime == "exclude" and getattr(self, "anime", None) is not None:
            cand[self.anime] = -np.inf

        # Applicazione filtro kids prima del cap (Ticket 11)
        if kids:
            if getattr(self, "kids_ok", None) is None:
                raise RuntimeError(
                    getattr(self, "kids_errore", None)
                    or "Filtro kids non disponibile: artefatto blacklist mancante."
                )
            cand[~self.kids_ok] = -np.inf

        valid_idx = np.flatnonzero(cand > -np.inf)
        if len(valid_idx) == 0:
            return []

        # Applicazione filtro di retrieval su tono e complessità (Ticket Tono/Complessità)
        if (abs(tono_val) >= 1e-6 or abs(comp_val) >= 1e-6) and self.tono is not None and self.complessita is not None:
            penalita = _assi.calcola_penalita(
                valid_idx,
                tono_req=tono_val,
                comp_req=comp_val,
                tono_arr=self.tono,
                comp_arr=self.complessita,
            )
            cand[valid_idx] = cand[valid_idx] * penalita

        top_idx = self._seleziona_top_calibrato(cand, valid_idx, cap, final_rows, medium)

        risultati: list[dict] = []
        for idx in top_idx:
            risultati.append({
                "key": self.keys[idx],
                "tmdbId": int(self.tmdb_ids[idx]),
                "medium": self.mediums[idx],
                "punteggio": float(cand[idx]),
            })

        return risultati

    def raccomanda_multi(
        self,
        semi_list: Sequence[Any],
        cap: int = DEFAULT_CAP,
        medium: str | Sequence[str | None] | None = None,
        esclusi: Iterable[Any] = (),
        tono: float | Sequence[float] = 0.0,
        complessita: float | Sequence[float] = 0.0,
        anime: bool | str | Sequence[bool | str | None] | None = None,
        kids: bool | Sequence[bool] = False,
        base: np.ndarray | None = None,
        base_peso: float = 0.0,
    ) -> list[list[dict]]:
        """Esegue una camminata Personalized PageRank batched per B liste di semi.

        Requisiti garantiti:
        - Risultati identici alla chiamata singola (`max |score_batch - score_single| <= 1e-10`).
        - Normalizzazione per colonna indipendente e somma duplicati con `np.add.at`.
        - Mascheramento per medium e penalità assi applicati per colonna.

        Args:
            semi_list: Sequenza di B liste di semi (ciascuna compatibile con `raccomanda`).
            cap: Numero massimo di risultati (intero broadcast o lista di interi).
            medium: Filtro medium broadcast ("movie", "series", None) o sequenza per colonna.
            esclusi: Insieme comune di chiavi/tmdbId esclusi da tutte le colonne.
            tono: Valore tono broadcast (-1..1) o sequenza per colonna.
            complessita: Valore complessità broadcast (-1..1) o sequenza per colonna.

        Returns:
            Lista di B liste di raccomandazioni ordinate per punteggio decrescente.
        """
        if self.Tr is None:
            raise RuntimeError(
                "Nessun grafo caricato nell'Engine: invocare prima 'Engine.carica()' "
                "o 'Engine.carica_transizione()'."
            )

        if not semi_list:
            return []

        B = len(semi_list)

        # 1. Risoluzione medium per colonna
        if isinstance(medium, (list, tuple)):
            if len(medium) != B:
                raise ValueError(f"Lunghezza lista medium ({len(medium)}) != numero query ({B})")
            med_list = [("series" if m == "tv" else m) for m in medium]
        else:
            m_single = "series" if medium == "tv" else medium
            med_list = [m_single] * B

        for m in med_list:
            if m not in ("movie", "series", None):
                raise ValueError(f"medium non valido: {m!r} (ammessi 'movie', 'series', None)")

        # 2. Risoluzione cap per colonna
        if isinstance(cap, (list, tuple)):
            if len(cap) != B:
                raise ValueError(f"Lunghezza lista cap ({len(cap)}) != numero query ({B})")
            cap_list = [int(c) for c in cap]
        else:
            cap_list = [int(cap)] * B

        # 3. Risoluzione tono per colonna
        if isinstance(tono, (list, tuple, np.ndarray)):
            if len(tono) != B:
                raise ValueError(f"Lunghezza lista tono ({len(tono)}) != numero query ({B})")
            tono_list = [float(t) for t in tono]
        else:
            tono_list = [float(tono)] * B

        for t in tono_list:
            if np.isnan(t) or t < -1.0 or t > 1.0:
                raise ValueError(f"tono non valido: {t!r} (deve essere compreso tra -1.0 e 1.0)")

        # 4. Risoluzione complessità per colonna
        if isinstance(complessita, (list, tuple, np.ndarray)):
            if len(complessita) != B:
                raise ValueError(f"Lunghezza lista complessita ({len(complessita)}) != numero query ({B})")
            comp_list = [float(c) for c in complessita]
        else:
            comp_list = [float(complessita)] * B

        for c in comp_list:
            if np.isnan(c) or c < -1.0 or c > 1.0:
                raise ValueError(f"complessita non valida: {c!r} (deve essere compresa tra -1.0 e 1.0)")

        # 4b. Risoluzione anime per colonna
        if isinstance(anime, (list, tuple, np.ndarray)):
            if len(anime) != B:
                raise ValueError(f"Lunghezza lista anime ({len(anime)}) != numero query ({B})")
            anime_list = [a for a in anime]
        else:
            anime_list = [anime] * B

        # 4c. Risoluzione kids per colonna
        if isinstance(kids, (list, tuple, np.ndarray)):
            if len(kids) != B:
                raise ValueError(f"Lunghezza lista kids ({len(kids)}) != numero query ({B})")
            kids_list = [bool(k) for k in kids]
        else:
            kids_list = [bool(kids)] * B

        if any(kids_list) and getattr(self, "kids_ok", None) is None:
            raise RuntimeError(
                getattr(self, "kids_errore", None)
                or "Filtro kids non disponibile: artefatto blacklist mancante."
            )

        # 5. Esclusioni comuni
        escl_indici, _ = self._parse_esclusi(esclusi)

        # 6. Preparazione matrice restart E (n, U) con deduplicazione configurazioni semi identiche
        n = self.n
        seed_signatures: dict[tuple[tuple[int, ...], tuple[float, ...]], int] = {}
        query_to_unique: list[int] = []
        unique_rows_pesi: list[tuple[list[int], list[float]]] = []
        empty_cols: set[int] = set()

        for j in range(B):
            seeds_j = semi_list[j]
            if not seeds_j or cap_list[j] <= 0:
                empty_cols.add(j)
                query_to_unique.append(-1)
                continue

            f_rows, f_pesi, _ = self._prepara_semi_vettore(seeds_j)
            if not f_rows:
                empty_cols.add(j)
                query_to_unique.append(-1)
                continue

            sig = (tuple(f_rows), tuple(f_pesi))
            if sig in seed_signatures:
                u_idx = seed_signatures[sig]
            else:
                u_idx = len(unique_rows_pesi)
                seed_signatures[sig] = u_idx
                unique_rows_pesi.append((f_rows, f_pesi))
            query_to_unique.append(u_idx)

        U = len(unique_rows_pesi)
        if U == 0:
            return [[] for _ in range(B)]

        dtype = self.Tr.dtype
        E = np.zeros((n, U), dtype=dtype)
        for u in range(U):
            f_rows, f_pesi = unique_rows_pesi[u]
            np.add.at(E[:, u], f_rows, f_pesi)
            c_sum = float(E[:, u].sum())
            if c_sum >= 1e-12:
                E[:, u] /= c_sum

        # 7. PageRank personalizzato batched con early stopping e kernel trasposto
        R = _cam.ppr_multi(
            self.Tr,
            E,
            alpha=P.ALPHA,
            iters=P.ITER,
            normalizza=True,
            tol=getattr(P, "PPR_TOL", 1e-5),
            TrT=self.TrT,
        )

        # 8. Slicing e selezione candidati per ciascuna query
        risultati_batch: list[list[dict]] = []
        for j in range(B):
            u_idx = query_to_unique[j]
            if u_idx < 0:
                risultati_batch.append([])
                continue

            cand = R[:, u_idx].copy()
            cand = _applica_modulazione(
                cand,
                getattr(self, "rarita", None),
                getattr(P, "RARITA_GAMMA", 0.0),
                qualita=getattr(self, "qualita", None),
                delta=getattr(P, "RARITA_QUALITA_DELTA", 0.0),
                esenti=unique_rows_pesi[u_idx][0],
            )
            # Il contributo del profilo INTERO (tutti i semi, anche quelli che non hanno formato un
            # cluster servito, e anche quelli dell'altro medium).
            #
            # NON è una somma di masse: è un RIORDINO GATED dentro il bacino che la riga già propone.
            # Perché: misurato sul profilo di prova, la somma lineare `(1-p)*cluster + p*profilo`
            # importava titoli da fuori l'interesse — nella riga «Animazione d'autore» (Ghibli, Kon,
            # Miyazaki) entravano «Bac Nord» e «French Connection» (3 titoli nuovi su 13 al 10%, 17 su
            # 24 al 30%). La causa è che la massa del profilo è concentrata su dieci film popolari,
            # quindi anche una frazione piccola pesa più della coda del cluster.
            # Con il gate il profilo può solo spostare l'ordine dei migliori `PROFILO_GATE` candidati
            # del cluster: l'identità della riga resta, e i segnali di tutto il profilo contano lo stesso.
            p_base = float(base_peso or 0.0)
            if base is not None and p_base > 0.0 and getattr(base, "shape", None) == cand.shape:
                gate = int(getattr(P, "PROFILO_GATE", 0) or 0)
                if 0 < gate < cand.size:
                    soglia = np.partition(cand, cand.size - gate)[cand.size - gate]
                    maschera = cand >= soglia
                else:
                    maschera = np.ones(cand.size, dtype=bool)
                c_max = float(cand[maschera].max()) if maschera.any() else 0.0
                b_max = float(base[maschera].max()) if maschera.any() else 0.0
                if c_max > 0.0 and b_max > 0.0:
                    cand = cand / c_max + p_base * (base * maschera) / b_max
            med_j = med_list[j]
            if med_j == "movie":
                cand[self.is_tv] = -np.inf
            elif med_j == "series":
                cand[~self.is_tv] = -np.inf

            if escl_indici:
                cand[list(escl_indici)] = -np.inf

            a_j = anime_list[j]
            if (a_j is True or a_j == "only") and getattr(self, "anime", None) is not None:
                cand[~self.anime] = -np.inf
            elif a_j == "exclude" and getattr(self, "anime", None) is not None:
                cand[self.anime] = -np.inf

            if kids_list[j] and getattr(self, "kids_ok", None) is not None:
                cand[~self.kids_ok] = -np.inf

            valid_idx = np.flatnonzero(cand > -np.inf)
            if len(valid_idx) == 0:
                risultati_batch.append([])
                continue

            t_val = tono_list[j]
            c_val = comp_list[j]
            if (abs(t_val) >= 1e-6 or abs(c_val) >= 1e-6) and self.tono is not None and self.complessita is not None:
                penalita = _assi.calcola_penalita(
                    valid_idx,
                    tono_req=t_val,
                    comp_req=c_val,
                    tono_arr=self.tono,
                    comp_arr=self.complessita,
                )
                cand[valid_idx] = cand[valid_idx] * penalita

            top_idx = self._seleziona_top_calibrato(
                cand, valid_idx, cap_list[j], unique_rows_pesi[u_idx][0], med_j
            )

            out = [
                {
                    "key": self.keys[idx],
                    "tmdbId": int(self.tmdb_ids[idx]),
                    "medium": self.mediums[idx],
                    "punteggio": float(cand[idx]),
                }
                for idx in top_idx
            ]
            risultati_batch.append(out)

        return risultati_batch
