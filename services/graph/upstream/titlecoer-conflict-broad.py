#!/usr/bin/env python3
"""titlecoer-conflict-broad.py — gli artefatti offline del giro 7 (ticket 28).

TRE COSE, UNA PASSATA, ZERO ms DI RUNTIME:

  A. `x-concept-clean.npz` — la matrice dei CONCETTI (le keyword di `ETICHETTE_KW`) ripulita
     dal rumore INCIDENTALE con `TitleCoer(i, c)` e con il guardrail di forma:
       TitleCoer(i, c) = |N_20(i) ∩ K_c| / |N_20(i)|
       dove N_20(i) sono i primi 20 vicini di co-visione di `i` (`vicini-top100.npz`, i 20 archi
       di peso maggiore della riga). Un tag che nessuno dei vicini porta e' incidentale:
       *Sissi* taggata `pregnancy`, uno stand-up special taggato `robot`.
     L'ingresso si azzera se `hits < TITLECOER_MIN_VICINI` (2) O `lift_locale < 2.0`, tranne i
     titoli FREDDI (grado < 5: senza quartiere non si giudica, si esenta — dichiarato).
     Guardrail di forma (hard, vale anche per i freddi):
       · un concetto DOCUMENTARIO pretende il tag `documentary` sul titolo;
       · un concetto di FINZIONE esclude `documentary` e le keyword di non-finzione
         (`stand-up comedy`, `concert`, `making of`, `behind the scenes`, `talk show`, ...).
     Il formato dell'artefatto e' quello di `kw-tfidf`: stessa forma (N x V_kw), stessi indici di
     colonna — il runtime lo legge senza conversioni.

  B. `conflict-map.json` — il GRAFO DI CONFLITTO fra concetti, per STRATO (`tassonomia.strato_di`):
     containment C(a,b) = |K_a ∩ K_b| / min(|K_a|, |K_b|) >= 0.40 (uno e' un sottocaso dell'altro),
     oppure Jaccard >= 0.28, oppure una parola del nome condivisa (>= 5 caratteri).
     Nel pool puo' entrare al massimo UNA delle due righe.

  C. `broad-specific.json` — `broad` vs `specific` per strato: un concetto e' BROAD (non puo'
     uscire nudo come nome di riga) se vale almeno una:
       (1) prevalenza nello strato > 7% (`|K_c ∩ strato| / |strato|`);
       (2) dispersione interna alta: coerenza semantica (coseno medio su `X_kw` normalizzata,
           tolta la colonna di `c`) sotto il 30° percentile dei concetti dello strato;
       (3) ruolo demografico/stagionale dichiarato (`shounen`, `seinen`, `shoujo`, `josei`,
           `anime`, `fantasy`, `romance`, `christmas`, `holiday`).

L'HOLD-OUT (`--holdout-*`) misura A su 200 coppie `(titolo, concetto)` etichettate a mano
(`titlecoer-holdout.json`, 100 vere + 100 incidentali — vedi il campo `procedura` del file).

Uso:
    py -3 services/graph/upstream/titlecoer-conflict-broad.py            # scrive i tre artefatti
    py -3 services/graph/upstream/titlecoer-conflict-broad.py --holdout  # misura l'hold-out
    py -3 services/graph/upstream/titlecoer-conflict-broad.py --dump-candidati 400 > cand.json

Determinismo: nessun `random`, nessun `hash()` salato. Due run danno lo stesso sha256.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import sys
from dataclasses import dataclass
from typing import Any, Iterable, Mapping, Sequence

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

import numpy as np  # noqa: E402
import scipy.sparse as sp  # noqa: E402

# ------------------------------------------------------------------ soglie dichiarate (manifest)
TITLECOER_TOP_K: int = 20
TITLECOER_MIN_VICINI: int = 2
TITLECOER_MIN_LIFT: float = 2.0
TITLECOER_GRADO_FREDDO: int = 5
# POTENZA STATISTICA DEL TEST (misurata sull'hold-out, ticket 28): con `prev` piccola il test non
# ha potere — attesi = deg*prev < 0,2 significa meno di un quinto di vicino atteso su 20, e il
# verdetto e' rumore. Senza questo cancello `min_vicini=2` perde il **36%** dei tag VERI; 
TITLECOER_MIN_ATTESI: float = 0.25
# TITLECOER SPENTO PER DEFAULT (decisione del coordinatore, giro 7). L'hold-out da 200 coppie
# etichettate a mano dice che il test non separa: AUC 0.615 (conteggio top-20), 0.578 (mutui
# top-10), 0.596 (pesati per W), 0.509 (solo idf>=5). Il punto operativo che tiene le VERE perse
# sotto il 10% rimuove il 6% delle incidentali (bersaglio: 70%). Non si applica un segnale che
# perde il 36% dei tag veri: l'artefatto si produce lo stesso, con i numeri, perche' la prossima
# volta si sappia dove attaccare. `--titlecoer-attivo` riaccende la variante conservativa.
TITLECOER_ATTIVO: bool = False
# Il guardrail di forma si appoggia al tag `documentary` delle keyword TMDB, NON a un campo
# genere del canone (che non c'e'): e' un PROXY dichiarato e non si conta fra i guadagni.
GUARDRAIL_PROXY_KEYWORD: bool = True
CONTAINMENT_THRESH: float = 0.40
JACCARD_THRESH: float = 0.28
LEX_MIN_LEN: int = 5
BROAD_PREVALENZA: float = 0.07
BROAD_PERCENTILE_COERENZA: float = 30.0
BROAD_SPEC_THRESH: float = 0.45
MAX_CAMPIONE_PER_CONCETTO: int = 250

GENRE_DOC_KEYWORD: str = "documentary"
NON_FICTION_NOISE_KWS: frozenset[str] = frozenset({
    "stand-up comedy", "stand-up", "concert", "concert film",
    "making of", "behind the scenes", "talk show", "reality show",
})
# Ruolo demografico / stagionale dichiarato (per KEYWORD, non per etichetta).
DEMOGRAFICI_STAGIONALI: frozenset[str] = frozenset({
    "shounen", "seinen", "shoujo", "josei", "anime", "fantasy",
    "romance", "romantic", "christmas", "holiday",
})

DATA = pathlib.Path(__file__).resolve().parents[1] / "data"


# ==============================================================================
# 0. IL CANONE: matrice concetti, vicini, strati
# ==============================================================================
def carica_kw(dir_path: pathlib.Path | None = None) -> tuple[list[str], sp.csr_matrix]:
    """(nomi keyword, X_kw) — la STESSA lettura di `interessi._carica_tfidf_keywords`."""
    d = pathlib.Path(dir_path) if dir_path else DATA / "kw-tfidf"
    V = json.loads((d / "vocab.json").read_text(encoding="utf-8"))
    kw_items = [(t.split(":", 1)[1], c) for t, c in V.items() if t.startswith("kw:")]
    names = [x[0] for x in kw_items]
    cols = [x[1] for x in kw_items]
    X = sp.load_npz(d / "tfidf.npz").tocsr()
    return names, X[:, cols].tocsr()


def carica_vicini(path: pathlib.Path | None = None) -> sp.csr_matrix:
    p = pathlib.Path(path) if path else DATA / "v46-vicini100" / "vicini-top100.npz"
    z = np.load(p)
    n = int(z["shape"][0])
    W = sp.csr_matrix((z["data"], z["indices"], z["indptr"]), shape=(n, n), dtype=np.float32)
    z.close()
    return W


def matrici_strati() -> dict[str, np.ndarray]:
    """Le maschere dei quattro strati (`strato_di`), dallo stesso canone del runtime."""
    import graph.canon as K  # noqa: WPS433

    _keys, _row_of, n, is_tv = K.titoli()
    md = K.metadati()
    anime = md.get("ANIME")
    is_tv = np.asarray(is_tv, dtype=bool)
    if anime is None or len(anime) != n:
        anime = np.zeros(n, dtype=bool)
    anime = np.asarray(anime, dtype=bool)
    return {
        "movie_anime": (~is_tv) & anime,
        "movie_live": (~is_tv) & (~anime),
        "series_anime": is_tv & anime,
        "series_live": is_tv & (~anime),
    }


# ==============================================================================
# A. TitleCoer + guardrail di forma
# ==============================================================================
def _top_k_vicini(W: sp.csr_matrix, k: int = TITLECOER_TOP_K) -> tuple[sp.csr_matrix, np.ndarray]:
    """La matrice binaria dei `k` vicini di peso MAGGIORE per riga (deterministica: peso desc,
    indice asc a parita' di peso) e il grado (`deg[i]` = quanti vicini ha riga i)."""
    n = W.shape[0]
    rows: list[np.ndarray] = []
    cols: list[np.ndarray] = []
    deg = np.zeros(n, dtype=np.int32)
    indptr, indices, data = W.indptr, W.indices, W.data
    for i in range(n):
        lo, hi = indptr[i], indptr[i + 1]
        cc = indices[lo:hi]
        vv = data[lo:hi]
        if cc.size > k:
            # ordine stabile su (-peso, indice): niente `argpartition` che non rompe i pareggi
            ordine = np.lexsort((cc.astype(np.int64), -vv.astype(np.float64)))
            sel = ordine[:k]
            cc = cc[sel]
        deg[i] = cc.size
        if cc.size:
            rows.append(np.full(cc.size, i, dtype=np.int32))
            cols.append(cc.astype(np.int32, copy=False))
    if rows:
        r = np.concatenate(rows)
        c = np.concatenate(cols)
    else:
        r = np.array([], dtype=np.int32)
        c = np.array([], dtype=np.int32)
    A = sp.csr_matrix((np.ones(r.size, dtype=np.float32), (r, c)), shape=(n, n))
    return A, deg


def concetto_e_documentario(kw: str, label: str) -> bool:
    """Il concetto parla di documentari? (parola `documentary` nella keyword o `Documentari` nel nome)"""
    return ("documentary" in str(kw)) or ("documentar" in str(label).casefold())


def matrice_concetti(
    X_kw: sp.csr_matrix, concept_cols: Sequence[int]
) -> sp.csr_matrix:
    """La matrice binaria dei concetti NELLO SPAZIO DI COLONNA DI `kw-tfidf` (N x V_kw).

    `X_kw[:, concept_cols]` rinumera le colonne da 0 a C-1: qui si RIMETTONO gli indici veri
    (`concept_cols[j]`), cosi' l'artefatto si legge con gli stessi indici di `X_kw` — e' il
    contratto «consumabile dal runtime senza conversioni» del ticket 28.
    """
    n, n_kw = X_kw.shape
    sub = (X_kw[:, list(concept_cols)] > 0).tocoo()
    if sub.nnz == 0:
        return sp.csr_matrix((n, n_kw), dtype=np.float32)
    cols_reali = np.asarray(concept_cols, dtype=np.int64)[sub.col.astype(np.int64)]
    X = sp.csr_matrix(
        (np.ones(sub.nnz, dtype=np.float32), (sub.row.astype(np.int64), cols_reali)),
        shape=(n, n_kw), dtype=np.float32,
    )
    X.sum_duplicates()
    X.eliminate_zeros()
    return X


@dataclass
class EsitoTitleCoer:
    X_clean: sp.csr_matrix
    x_concept: sp.csr_matrix
    n_rimossi_guardia: int
    n_rimossi_titlecoer: int
    n_esentati_freddi: int
    n_totali: int


def denoisa(
    X_concept: sp.csr_matrix,
    W_vicini: sp.csr_matrix,
    *,
    concept_cols: Sequence[int],
    kw_concept: Sequence[str],
    label_concept: Sequence[str],
    is_doc_title: np.ndarray,
    is_nonfiction_title: np.ndarray,
    top_k: int = TITLECOER_TOP_K,
    min_vicini: int = TITLECOER_MIN_VICINI,
    min_lift: float = TITLECOER_MIN_LIFT,
    grado_freddo: int = TITLECOER_GRADO_FREDDO,
    min_attesi: float = TITLECOER_MIN_ATTESI,
    attivo: bool = TITLECOER_ATTIVO,
) -> EsitoTitleCoer:
    """`TitleCoer(i, c)` + guardrail di forma, VETTORIZZATO (nessun ciclo sulle coppie).

    X_concept: CSR binaria (N x V_kw) con 1.0 sulle colonne `concept_cols` (indici di kw-tfidf).
    Ritorna la matrice ripulita con la STESSA forma.
    """
    n, n_cols = X_concept.shape
    assert W_vicini.shape[0] == n, (W_vicini.shape, X_concept.shape)
    assert len(concept_cols) == len(kw_concept) == len(label_concept)
    A_top, deg = _top_k_vicini(W_vicini, top_k)
    X_bin = (X_concept > 0).astype(np.float32).tocsr()
    prevalenza = np.asarray(X_bin.sum(axis=0)).ravel().astype(np.float64) / max(n, 1)
    prevalenza = np.maximum(prevalenza, 1e-9)

    prodotto = (A_top @ X_bin).tocsr()
    hits_m = prodotto.multiply(X_bin).tocsr()      # pattern ⊂ X_bin, valori = hits
    hits_m.sort_indices()

    indptr, indices, data = hits_m.indptr, hits_m.indices, hits_m.data
    rows = np.repeat(np.arange(n, dtype=np.int64), np.diff(indptr))
    cols = indices.astype(np.int64)
    hits = data.astype(np.float64)
    grado = deg[rows].astype(np.float64)
    lift_loc = (hits / np.maximum(grado, 1.0)) / prevalenza[cols]

    # guardrail di forma: per colonna
    concept_doc = np.zeros(n_cols, dtype=bool)
    for c_idx, kw, lab in zip(concept_cols, kw_concept, label_concept):
        concept_doc[int(c_idx)] = concetto_e_documentario(kw, lab)

    doc_i = np.asarray(is_doc_title, dtype=bool)[rows]
    nf_i = np.asarray(is_nonfiction_title, dtype=bool)[rows]
    c_doc = concept_doc[cols]
    # documentario -> pretende il tag documentary; finzione -> esclude documentary e non-finzione
    guardia_ok = np.where(c_doc, doc_i, ~(doc_i | nf_i))

    freddo = grado < float(grado_freddo)
    attesi = grado * prevalenza[cols]
    esente = freddo | (attesi < float(min_attesi))
    if not attivo:
        esente = np.ones_like(esente, dtype=bool)   # titlecoer spento: nessun ingresso tolto
    titl_ok = esente | ((hits >= float(min_vicini)) & (lift_loc >= float(min_lift)))
    tieni = guardia_ok & titl_ok
    dati_nuovi = np.where(tieni, 1.0, 0.0).astype(np.float32)
    X_clean = sp.csr_matrix((dati_nuovi, indices.copy(), indptr.copy()),
                            shape=X_concept.shape, dtype=np.float32)
    X_clean.eliminate_zeros()

    return EsitoTitleCoer(
        X_clean=X_clean,
        x_concept=X_bin,
        n_rimossi_guardia=int(np.sum((~guardia_ok))),
        n_rimossi_titlecoer=int(np.sum(guardia_ok & (~esente) & (~titl_ok))),
        n_esentati_freddi=int(np.sum(guardia_ok & esente)),
        n_totali=int(rows.size),
    )


# ==============================================================================
# B. Il grafo di conflitto fra concetti, per strato
# ==============================================================================
def _tokens_lessicali(label: str) -> set[str]:
    testo = str(label).casefold().replace("'", " ").replace("-", " ")
    return {w for w in testo.split() if len(w) >= LEX_MIN_LEN}


def conflitto_per_strato(
    X_clean: sp.csr_matrix,
    concept_cols: Sequence[int],
    kw_concept: Sequence[str],
    label_concept: Sequence[str],
    maschera_strato: np.ndarray,
) -> dict[str, Any]:
    """Coppie di concetti in conflitto dentro UNO strato (containment / Jaccard / lessico)."""
    X_sub = (X_clean[np.asarray(maschera_strato, dtype=bool)][:, list(concept_cols)] > 0)
    X_sub = X_sub.astype(np.float64).tocsr()
    cooc = (X_sub.T @ X_sub).toarray()
    sizes = np.diag(cooc).copy()
    n_c = len(kw_concept)
    tokens = [_tokens_lessicali(l) for l in label_concept]
    coppie: list[dict[str, Any]] = []
    grafo: dict[str, list[str]] = {k: [] for k in kw_concept}
    for i in range(n_c):
        if sizes[i] <= 0:
            continue
        for j in range(i + 1, n_c):
            if sizes[j] <= 0:
                continue
            inter = float(cooc[i, j])
            if inter <= 0.0:
                # il lessico puo' scattare anche senza intersezione
                if not (tokens[i] & tokens[j]):
                    continue
                cont = 0.0
                jacc = 0.0
            else:
                min_s = min(sizes[i], sizes[j])
                union = sizes[i] + sizes[j] - inter
                cont = inter / min_s if min_s > 0 else 0.0
                jacc = inter / union if union > 0 else 0.0
            motivi = []
            if cont >= CONTAINMENT_THRESH:
                motivi.append("containment")
            if jacc >= JACCARD_THRESH:
                motivi.append("jaccard")
            if tokens[i] & tokens[j]:
                motivi.append("lessico")
            if not motivi:
                continue
            coppie.append({
                "a": kw_concept[i], "b": kw_concept[j],
                "label_a": label_concept[i], "label_b": label_concept[j],
                "n_a": int(sizes[i]), "n_b": int(sizes[j]),
                "containment": round(cont, 4), "jaccard": round(jacc, 4),
                "intersezione": int(inter),
                "motivi": motivi,
            })
            grafo[kw_concept[i]].append(kw_concept[j])
            grafo[kw_concept[j]].append(kw_concept[i])
    coppie.sort(key=lambda d: (-round(d["containment"], 4), d["a"], d["b"]))
    return {
        "n_titoli_strato": int(X_sub.shape[0]),
        "n_coppie": len(coppie),
        "coppie": coppie,
        "conflitti": {k: sorted(set(v)) for k, v in grafo.items() if v},
        "esempi": [
            f"{c['label_a']} ({c['a']}) ~ {c['label_b']} ({c['b']}) "
            f"C={c['containment']:.2f} J={c['jaccard']:.2f} [{','.join(c['motivi'])}]"
            for c in coppie[:10]
        ],
    }


# ==============================================================================
# C. broad vs specific, per strato
# ==============================================================================
def specificita_per_strato(
    X_clean: sp.csr_matrix,
    X_kw: sp.csr_matrix,
    concept_cols: Sequence[int],
    kw_concept: Sequence[str],
    label_concept: Sequence[str],
    maschera_strato: np.ndarray,
    lift_per_label: Mapping[str, Any],
    nome_strato: str = "",
) -> dict[str, Any]:
    """Prevalenza, coerenza interna e punteggio di specificita' di ogni concetto nello strato.

    La coerenza interna e' la media dei coseni a coppie fra i titoli del concetto su `X_kw`
    normalizzata L2, TOLTA la colonna del concetto: si calcola in O(|righe|) con l'identita'
    `mean_{i,j} u_i·u_j = ||mean(u_i)||^2` (nessuna coppia esplicita).
    """
    righe_strato = np.flatnonzero(np.asarray(maschera_strato, dtype=bool))
    n_s = int(righe_strato.size)
    if n_s == 0:
        return {"n_titoli_strato": 0, "concetti": {}, "broad": [], "specific": []}

    X_kn = X_kw.tocsr().astype(np.float64)
    norme = np.sqrt(np.asarray(X_kn.multiply(X_kn).sum(axis=1)).ravel())
    norme[norme <= 0] = 1.0
    X_kn = sp.diags(1.0 / norme) @ X_kn
    X_kn = X_kn.tocsr()

    Xc = (X_clean > 0).astype(np.float32).tocsc()
    grezzi: list[tuple[str, str, int, float, float, float]] = []
    coerenze: list[float] = []
    for c_idx, kw, lab in zip(concept_cols, kw_concept, label_concept):
        lo, hi = Xc.indptr[int(c_idx)], Xc.indptr[int(c_idx) + 1]
        righe_c = Xc.indices[lo:hi]
        if righe_c.size:
            # tiene solo le righe dello strato (indici ordinati in CSC)
            pos = np.searchsorted(righe_strato, righe_c)
            pos = np.clip(pos, 0, max(n_s - 1, 0))
            dentro = righe_strato[pos] == righe_c
            righe_c = righe_c[dentro]
        cnt = int(righe_c.size)
        if cnt == 0:
            grezzi.append((kw, lab, 0, 0.0, 0.0, 0.0))
            continue
        prev = cnt / float(n_s)
        righe_s = righe_c
        if righe_s.size > MAX_CAMPIONE_PER_CONCETTO:
            sel = np.linspace(0, righe_s.size - 1, num=MAX_CAMPIONE_PER_CONCETTO).round().astype(np.int64)
            righe_s = righe_s[sel]
        sub = X_kn[righe_s]
        # la colonna del concetto si toglie: si azzera il suo contributo per riga e si rinormalizza
        col_c = None
        if 0 <= int(c_idx) < sub.shape[1]:
            col_c = np.asarray(sub[:, [int(c_idx)]].todense()).ravel()
        if col_c is not None and np.any(col_c != 0.0):
            resta = np.maximum(1.0 - col_c ** 2, 1e-6)
            s = 1.0 / np.sqrt(resta)
            sub = sp.diags(s) @ sub
            media = np.asarray(sub.mean(axis=0)).ravel()
            media[int(c_idx)] = 0.0
        else:
            media = np.asarray(sub.mean(axis=0)).ravel()
        coh = float(np.dot(media, media))
        coerenze.append(coh)
        lift_v = 0.0
        v = lift_per_label.get(str(lab))
        if isinstance(v, dict):
            per = v.get("lift_strato") or {}
            val = per.get(nome_strato)
            if val is not None:
                lift_v = float(val)
            elif v.get("lift") is not None:
                lift_v = float(v.get("lift"))
        grezzi.append((kw, lab, cnt, prev, coh, lift_v))

    coh_ok = [g[4] for g in grezzi if g[2] >= 5]
    p30 = float(np.percentile(coh_ok, BROAD_PERCENTILE_COERENZA)) if len(coh_ok) >= 10 else 0.0
    p20 = float(np.percentile(coh_ok, 20)) if len(coh_ok) >= 10 else 0.04
    p85 = float(np.percentile(coh_ok, 85)) if len(coh_ok) >= 10 else 0.25
    span = max(p85 - p20, 1e-4)

    concetti: dict[str, Any] = {}
    broad: list[str] = []
    specific: list[str] = []
    for kw, lab, cnt, prev, coh, lift_v in grezzi:
        if prev <= 0.0:
            concetti[str(kw)] = {"label": lab, "n": 0, "prevalenza": 0.0, "coerenza": 0.0,
                                 "lift": lift_v, "spec": 0.0, "broad": True, "perche": ["vuoto"]}
            broad.append(str(kw))
            continue
        s_narrow = float(np.clip((-np.log2(prev) - 2.0) / 4.64, 0.0, 1.0))
        s_coh = float(np.clip((coh - p20) / span, 0.0, 1.0))
        s_lift = float(np.clip((np.log1p(max(lift_v, 1.0)) - np.log1p(4.0))
                               / (np.log1p(15.0) - np.log1p(4.0)), 0.0, 1.0))
        spec = 0.45 * s_narrow + 0.35 * s_coh + 0.20 * s_lift
        perche: list[str] = []
        if str(kw) in DEMOGRAFICI_STAGIONALI:
            perche.append("demografico")
        if prev > BROAD_PREVALENZA:
            perche.append("prevalenza")
        if cnt >= 5 and coh < p30:
            perche.append("dispersione")
        # IL TICKET 28-C DEFINISCE `broad` CON TRE CONDIZIONI (prevalenza, dispersione, ruolo).
        # `spec` e' il punteggio continuo che serve alla REGOLA DEL NOME (ticket 29, M5): un
        # concetto puo' essere specifico ma con `spec` basso, e allora non nomina nudo lo stesso.
        # I due giudizi restano separati e dichiarati: `broad` = categoria larga (dato),
        # `spec_bassa` = il nome non e' abbastanza informativo (soglia).
        is_broad = bool(perche)
        concetti[str(kw)] = {
            "label": lab, "n": cnt, "prevalenza": round(prev, 4),
            "coerenza": round(coh, 4), "lift": round(float(lift_v), 4),
            "spec": round(spec, 4), "broad": is_broad,
            "spec_bassa": bool(spec < BROAD_SPEC_THRESH), "perche": perche,
        }
        (broad if is_broad else specific).append(str(kw))
    return {
        "n_titoli_strato": n_s,
        "soglie": {"prevalenza": BROAD_PREVALENZA, "coerenza_p30": round(p30, 4),
                   "spec_thresh": BROAD_SPEC_THRESH},
        "coerenza_p20": round(p20, 4), "coerenza_p85": round(p85, 4),
        "concetti": concetti,
        "broad": sorted(broad),
        "specific": sorted(specific),
    }


# ==============================================================================
# manifest
# ==============================================================================
def _sha256_file(p: pathlib.Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for blocco in iter(lambda: f.read(1 << 20), b""):
            h.update(blocco)
    return h.hexdigest()


def _soglie() -> dict[str, Any]:
    return {
        "titlecoer_top_k": TITLECOER_TOP_K,
        "titlecoer_min_vicini": TITLECOER_MIN_VICINI,
        "titlecoer_min_lift": TITLECOER_MIN_LIFT,
        "titlecoer_grado_freddo": TITLECOER_GRADO_FREDDO,
        "titlecoer_min_attesi": TITLECOER_MIN_ATTESI,
        "titlecoer_attivo": TITLECOER_ATTIVO,
        "guardrail_proxy_keyword": GUARDRAIL_PROXY_KEYWORD,
        "containment_thresh": CONTAINMENT_THRESH,
        "jaccard_thresh": JACCARD_THRESH,
        "lex_min_len": LEX_MIN_LEN,
        "broad_prevalenza": BROAD_PREVALENZA,
        "broad_percentile_coerenza": BROAD_PERCENTILE_COERENZA,
        "broad_spec_thresh": BROAD_SPEC_THRESH,
        "genere_documentario": GENRE_DOC_KEYWORD,
        "non_fiction_noise": sorted(NON_FICTION_NOISE_KWS),
        "demografici_stagionali": sorted(DEMOGRAFICI_STAGIONALI),
    }


def _lift_artefatto() -> dict[str, Any]:
    p = DATA / "lift-etichette.json"
    if not p.is_file():
        return {}
    try:
        return json.loads(p.read_text(encoding="utf-8")).get("nomi") or {}
    except Exception:
        return {}


# ==============================================================================
# main: costruisce e scrive i tre artefatti
# ==============================================================================
def costruisci(out_dir: pathlib.Path | None = None, *, verbose: bool = True,
               titlecoer_attivo: bool | None = None) -> dict[str, Any]:
    from graph.etichette_kw import ETICHETTE_KW

    out = pathlib.Path(out_dir) if out_dir else DATA
    out.mkdir(parents=True, exist_ok=True)
    nomi_kw, X_kw = carica_kw()
    idx_kw = {n: i for i, n in enumerate(nomi_kw)}
    W = carica_vicini()
    n, n_kw = X_kw.shape

    pairs = [(k, lab) for k, lab in ETICHETTE_KW.items() if k in idx_kw]
    kw_concept = [k for k, _ in pairs]
    label_concept = [lab for _, lab in pairs]
    concept_cols = [idx_kw[k] for k in kw_concept]

    # matrice binaria dei concetti, nella forma di kw-tfidf
    X_concept = matrice_concetti(X_kw, concept_cols)

    # guardrail di forma: chi e' un documentario, chi e' non-finzione
    doc_cols = [idx_kw[k] for k in (GENRE_DOC_KEYWORD,) if k in idx_kw]
    if doc_cols:
        is_doc = np.asarray((X_kw[:, doc_cols] > 0).sum(axis=1)).ravel() > 0
    else:
        is_doc = np.zeros(n, dtype=bool)
    noise_cols = [idx_kw[k] for k in sorted(NON_FICTION_NOISE_KWS) if k in idx_kw]
    if noise_cols:
        is_nf = np.asarray((X_kw[:, noise_cols] > 0).sum(axis=1)).ravel() > 0
    else:
        is_nf = np.zeros(n, dtype=bool)

    esito = denoisa(
        X_concept, W,
        concept_cols=concept_cols, kw_concept=kw_concept, label_concept=label_concept,
        is_doc_title=is_doc, is_nonfiction_title=is_nf,
        attivo=(TITLECOER_ATTIVO if titlecoer_attivo is None else bool(titlecoer_attivo)),
    )
    if verbose:
        print(f"  titlecoer: ingressi {esito.n_totali} · guardia -{esito.n_rimossi_guardia} · "
              f"quartiere -{esito.n_rimossi_titlecoer} · esentati freddi {esito.n_esentati_freddi} · "
              f"restano {esito.X_clean.nnz}", flush=True)

    # A. x-concept-clean.npz — stessa forma di kw-tfidf, indici coerenti
    p_npz = out / "x-concept-clean.npz"
    man_a = {
        "generatore": "services/graph/upstream/titlecoer-conflict-broad.py",
        "soglie": _soglie(),
        "conteggi": {
            "canone": int(n), "colonne_kw": int(n_kw), "concetti": len(concept_cols),
            "ingressi_prima": esito.n_totali, "ingressi_dopo": int(esito.X_clean.nnz),
            "rimossi_guardia": esito.n_rimossi_guardia,
            "rimossi_titlecoer": esito.n_rimossi_titlecoer,
            "esentati_freddi": esito.n_esentati_freddi,
        },
    }
    np.savez_compressed(
        p_npz,
        data=esito.X_clean.data, indices=esito.X_clean.indices, indptr=esito.X_clean.indptr,
        shape=np.asarray(esito.X_clean.shape, dtype=np.int64),
        concept_cols=np.asarray(concept_cols, dtype=np.int32),
        manifest=np.asarray(json.dumps(man_a, ensure_ascii=False)),
    )

    # B. conflict-map.json e C. broad-specific.json, per strato
    strati = matrici_strati()
    lift_nomi = _lift_artefatto()
    conflitti: dict[str, Any] = {}
    specificita: dict[str, Any] = {}
    for nome_strato, maschera in strati.items():
        # il lift per etichetta dello strato: si legge dall'artefatto del giro 6
        lift_s: dict[str, Any] = {}
        for lab, v in lift_nomi.items():
            if isinstance(v, dict):
                l_str = (v.get("lift_strato") or {}).get(nome_strato)
                lift_s[lab] = {"lift": v.get("lift"), "lift_strato": {nome_strato: l_str}}
        conflitti[nome_strato] = conflitto_per_strato(
            esito.X_clean, concept_cols, kw_concept, label_concept, maschera)
        specificita[nome_strato] = specificita_per_strato(
            esito.X_clean, X_kw, concept_cols, kw_concept, label_concept, maschera, lift_s,
            nome_strato=nome_strato)
        if verbose:
            b = specificita[nome_strato]["broad"]
            print(f"  {nome_strato}: conflitti {conflitti[nome_strato]['n_coppie']} · "
                  f"broad {len(b)}/{len(concept_cols)}", flush=True)

    p_conf = out / "conflict-map.json"
    p_broad = out / "broad-specific.json"
    p_man = out / "titlecoer-manifest.json"

    man_b = {"generatore": "services/graph/upstream/titlecoer-conflict-broad.py", "soglie": _soglie()}
    p_conf.write_text(json.dumps(
        {"manifest": man_b, "strati": conflitti}, ensure_ascii=False, indent=1,
    ), encoding="utf-8")

    man_c = {"generatore": "services/graph/upstream/titlecoer-conflict-broad.py", "soglie": _soglie()}
    p_broad.write_text(json.dumps(
        {"manifest": man_c, "strati": specificita}, ensure_ascii=False, indent=1,
    ), encoding="utf-8")

    artefatti = {
        "x-concept-clean.npz": {"byte": p_npz.stat().st_size, "sha256": _sha256_file(p_npz)},
        "conflict-map.json": {"byte": p_conf.stat().st_size, "sha256": _sha256_file(p_conf)},
        "broad-specific.json": {"byte": p_broad.stat().st_size, "sha256": _sha256_file(p_broad)},
    }
    manifest = {
        "generatore": "services/graph/upstream/titlecoer-conflict-broad.py",
        "soglie": _soglie(),
        "conteggi": man_a["conteggi"],
        "conflitti_per_strato": {k: v["n_coppie"] for k, v in conflitti.items()},
        "broad_per_strato": {k: len(v["broad"]) for k, v in specificita.items()},
        "artefatti": artefatti,
    }
    p_man.write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    return manifest


# ==============================================================================
# hold-out: 200 coppie etichettate a mano
# ==============================================================================
def _carica_holdout(path: pathlib.Path) -> dict[str, Any]:
    return json.loads(pathlib.Path(path).read_text(encoding="utf-8"))


def misura_holdout(
    holdout: Mapping[str, Any],
    *,
    min_vicini: int = TITLECOER_MIN_VICINI,
    min_lift: float = TITLECOER_MIN_LIFT,
    top_k: int = TITLECOER_TOP_K,
    min_attesi: float = TITLECOER_MIN_ATTESI,
) -> dict[str, Any]:
    """Quante INCIDENTALI TitleCoer rimuove e quante VERE perde (sul file etichettato a mano).

    Il verdetto si calcola sull'ingresso della matrice PRIMA del denoising: per ogni coppia
    `(riga, keyword)` si guarda `hits` (= vicini top-k che portano il concetto) e `lift_locale`.
    """
    from graph.etichette_kw import ETICHETTE_KW

    nomi_kw, X_kw = carica_kw()
    idx_kw = {n: i for i, n in enumerate(nomi_kw)}
    W = carica_vicini()
    n = X_kw.shape[0]
    pairs = [(k, lab) for k, lab in ETICHETTE_KW.items() if k in idx_kw]
    kw_concept = [k for k, _ in pairs]
    label_concept = [lab for _, lab in pairs]
    concept_cols = [idx_kw[k] for k in kw_concept]
    X_concept = matrice_concetti(X_kw, concept_cols)
    A_top, deg = _top_k_vicini(W, top_k)
    X_bin = (X_concept > 0).astype(np.float32).tocsr()
    prevalenza = np.asarray(X_bin.sum(axis=0)).ravel().astype(np.float64) / max(n, 1)
    prevalenza = np.maximum(prevalenza, 1e-9)
    hits_m = (A_top @ X_bin).tocsr().multiply(X_bin).tocsr()
    hits_m.sort_indices()
    indptr, indices, data = hits_m.indptr, hits_m.indices, hits_m.data
    rows = np.repeat(np.arange(n, dtype=np.int64), np.diff(indptr))
    hits_tab = {(int(r), int(c)): float(v) for r, c, v in zip(rows, indices, data)}

    doc_col = idx_kw.get(GENRE_DOC_KEYWORD)
    is_doc = (np.asarray((X_kw[:, [doc_col]] > 0).sum(axis=1)).ravel() > 0) if doc_col is not None \
        else np.zeros(n, dtype=bool)
    noise_cols = [idx_kw[k] for k in sorted(NON_FICTION_NOISE_KWS) if k in idx_kw]
    is_nf = (np.asarray((X_kw[:, noise_cols] > 0).sum(axis=1)).ravel() > 0) if noise_cols \
        else np.zeros(n, dtype=bool)

    esito = {"rimosse_incidentali": 0, "incidentali": 0, "perse_vere": 0, "vere": 0,
             "dettaglio": []}
    for coppia in holdout.get("coppie", []):
        kw = str(coppia["concetto"])
        row = int(coppia["riga"])
        vera = bool(coppia["vera"])
        c = idx_kw.get(kw)
        if c is None:
            continue
        h = float(hits_tab.get((row, c), 0.0))
        g = float(deg[row])
        lift_loc = (h / max(g, 1.0)) / float(prevalenza[c])
        c_doc = concetto_e_documentario(kw, ETICHETTE_KW.get(kw, ""))
        guardia_ok = bool(is_doc[row]) if c_doc else not bool(is_doc[row] or is_nf[row])
        freddo = g < float(TITLECOER_GRADO_FREDDO)
        esente = freddo or (g * float(prevalenza[c]) < float(min_attesi))
        tenuto = guardia_ok and (esente or (h >= min_vicini and lift_loc >= min_lift))
        rimosso = not tenuto
        esito["dettaglio"].append({
            "riga": row, "concetto": kw, "vera": vera, "hits": h, "grado": g,
            "lift": round(lift_loc, 3), "guardia_ok": guardia_ok, "rimosso": rimosso,
        })
        if vera:
            esito["vere"] += 1
            if rimosso:
                esito["perse_vere"] += 1
        else:
            esito["incidentali"] += 1
            if rimosso:
                esito["rimosse_incidentali"] += 1
    if esito["incidentali"]:
        esito["tasso_incidentali_rimosse"] = round(
            esito["rimosse_incidentali"] / esito["incidentali"], 4)
    if esito["vere"]:
        esito["tasso_vere_perse"] = round(esito["perse_vere"] / esito["vere"], 4)
    return esito


def dump_candidati(n_campioni: int, seed: int = 7) -> dict[str, Any]:
    """Estrae `n_campioni` coppie `(riga, concetto)` dal canone, per l'etichettatura a mano.

    Campionamento DETERMINISTICO (generatore PCG64 con seme fisso) su TUTTE le coppie della
    matrice dei concetti fra i titoli con grado >= 5 (quelli su cui TitleCoer decide). Il
    campione NON guarda `hits` ne' il lift: l'etichettatura e' cieca rispetto a TitleCoer.
    """
    import graph.canon as K
    from graph.etichette_kw import ETICHETTE_KW

    nomi_kw, X_kw = carica_kw()
    idx_kw = {n: i for i, n in enumerate(nomi_kw)}
    W = carica_vicini()
    deg = np.diff(W.indptr)
    pairs = [(k, lab) for k, lab in ETICHETTE_KW.items() if k in idx_kw]
    concept_cols = [idx_kw[k] for k, _ in pairs]
    X_concept = matrice_concetti(X_kw, concept_cols)
    coo = X_concept.tocoo()
    tieni = deg[coo.row.astype(np.int64)] >= TITLECOER_GRADO_FREDDO
    rr = coo.row.astype(np.int64)[tieni]
    cc = coo.col.astype(np.int64)[tieni]
    ordine = np.lexsort((cc, rr))
    rr, cc = rr[ordine], cc[ordine]
    rng = np.random.default_rng(int(seed))
    sel = rng.choice(rr.size, size=min(int(n_campioni), rr.size), replace=False)
    sel.sort()
    keys, row_of, _n, _is_tv = K.titoli()
    md = K.metadati()
    TIT = md.get("TIT")
    ANNO = md.get("ANNO")
    nomi_kw_arr = nomi_kw
    uscita = []
    for p in sel.tolist():
        r = int(rr[p])
        c = int(cc[p])
        kw = nomi_kw_arr[c]
        a, b = X_kw.indptr[r], X_kw.indptr[r + 1]
        altre = sorted(
            ((str(nomi_kw_arr[cc2]), float(val)) for cc2, val in
             zip(X_kw.indices[a:b].tolist(), X_kw.data[a:b].tolist()) if cc2 != c),
            key=lambda t: (-t[1], t[0]),
        )[:14]
        uscita.append({
            "riga": r,
            "tmdb": str(keys[r]),
            "titolo": str(TIT[r]) if TIT is not None else "",
            "anno": int(ANNO[r]) if ANNO is not None else 0,
            "concetto": kw,
            "etichetta": ETICHETTE_KW.get(kw, ""),
            "altre_kw": [t[0] for t in altre],
        })
    return {"seed": int(seed), "n": len(uscita), "candidati": uscita}


def main() -> int:
    ap = argparse.ArgumentParser(description="artefatti offline del giro 7 (ticket 28)")
    ap.add_argument("--out", default=None, help="cartella artefatti (default services/graph/data)")
    ap.add_argument("--holdout", nargs="?", const=str(DATA / "titlecoer-holdout.json"),
                    default=None, help="misura l'hold-out (file etichettato a mano)")
    ap.add_argument("--dump-candidati", type=int, default=0, help="stampa `n` coppie da etichettare")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--titlecoer-attivo", action="store_true",
                    help="riaccende TitleCoer (spento per default: hold-out non superato)")
    ap.add_argument("--json", default=None, help="scrive l'esito JSON su file")
    args = ap.parse_args()

    if args.dump_candidati:
        print(json.dumps(dump_candidati(args.dump_candidati, args.seed), ensure_ascii=False, indent=1))
        return 0
    if args.holdout:
        h = _carica_holdout(pathlib.Path(args.holdout))
        esito = misura_holdout(h)
        riassunto = {k: v for k, v in esito.items() if k != "dettaglio"}
        riassunto["holdout"] = str(args.holdout)
        riassunto["procedura"] = h.get("procedura")
        if args.json:
            pathlib.Path(args.json).write_text(
                json.dumps(esito, ensure_ascii=False, indent=1), encoding="utf-8")
        print(json.dumps(riassunto, ensure_ascii=False, indent=1))
        return 0
    man = costruisci(pathlib.Path(args.out) if args.out else None,
                     titlecoer_attivo=True if args.titlecoer_attivo else None)
    print(json.dumps(man, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
