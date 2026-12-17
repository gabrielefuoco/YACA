"""bench_scaffali_v2.py — Valutatore v2 degli SCAFFALI (metriche 2D, ILSC@8, naming, watchlist sim, blind A/B).

Affianca `bench_scaffali.py` (v1, invariato) aggiungendo le metriche e i controlli definiti in
`.scratch/grafo-v2/issues/02-banco-v2.md`, nella specifica tecnica (§D.13, §D.14, §F.18, §F.19) e in §5:
  - Metriche 2D, discovery e coerenza: `ndcg_2d`, `efd_20`, `recall_320`, `recall_lt`, `head_share`,
    `pop_jsd`, `redundancy`, `mean_cohesion`, `worst_pair_frac`, `ilsc_8` (Intra-List Semantic
    Coherence@8 su `kw-tfidf`), `name_dup_rate`, `name_rule_split` (% kw / % tax / % fallback),
    `n_shelves`, `saga_max_p90`.
  - CRUSCOTTO DELLA QUALITA' DELLE RIGHE (`metriche_qualita_righe`, in ogni tabella):
    `singleton_row_rate` (% righe servite che non sono cluster veri: un solo seme), target < 25%;
    `cluster_seed_coverage` (% semi del profilo dentro un cluster con >= 2 semi), target > 65%;
    `mean_seeds_per_cluster` (semi medi per cluster vero); `named_cluster_rate` (% cluster veri con
    nome da keyword/tassonomia). Senza questi quattro indici il banco premiava le mini-righe: un
    profilo servito con venti righe da un seme ha `rec320` alto e nessun interesse.
  - `badP` a TEST DI PERMUTAZIONE ESATTO (`metro.valuta_riga`: ipergeometrica sul rango della coppia
    peggiore, livello <= alpha per OGNI taglia di riga) al posto della soglia sul 20o percentile,
    che dipendeva da quante coppie aveva la riga. Accanto, `catBadP` = la stessa regola applicata
    alla coerenza di CATALOGO (`metro.sim_catalogo`: generi, keyword idf, saga, decennio, anime),
    che e' indipendente dal grafo e quindi non circolare rispetto al clustering.
  - Budget dinamico / parita' di posti: `recall_common`, `extra_posti`, `extra_rec`.
  - Tre controlli negativi in ogni tabella: `POP-ONLY`, `RAND-CLUST`, `SHUFFLED-SLOTS`.
  - Simulazione watchlist (`simula_watchlist_su_semi`) come variante opzionale della griglia.
  - Scomposizione obbligatoria per strato: ogni tabella stampa globale + slice `film`, `serie`,
    `profilo corto` (`n_semi in [15, 35]`).
  - Generatore Blind A/B deterministico (`genera_blind_ab`) su 5 profili fissi (profilo reale +
    4 profili dal campione Trakt) con chiave di svelamento stampata solo alla fine.

Uso:
  python -m graph.runtime.bench_scaffali_v2
  UTENTI=20 python -m graph.runtime.bench_scaffali_v2
  python -m graph.runtime.bench_scaffali_v2 --blind-ab-only --blind-ab-out blind_ab.md
"""
from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import dataclass, asdict
import glob
import hashlib
import json
import os
from pathlib import Path
import time
from typing import Any, Mapping, Sequence

import numpy as np
import scipy.sparse as sp

from graph import canon as K
from graph import parametri as P
import graph.interessi as I
from graph.interessi import FONTI_NOMINATE
from graph.runtime import metro as M
from graph.runtime.engine import Engine


UTENTI_DEFAULT = int(os.environ.get("UTENTI", "100"))
POSTI_DEFAULT = int(os.environ.get("POSTI", "320"))
RIGHE_DEFAULT = int(os.environ.get("RIGHE", "16"))
PER_RIGA_DEFAULT = int(os.environ.get("PER_RIGA", "20"))
TRAKT_DIR_DEFAULT = os.environ.get("TRAKT_DIR", str(Path.cwd() / ".cache" / "trakt" / "users"))
REAL_PROFILE_DEFAULT = os.environ.get(
    "REAL_PROFILE_JSON",
    str(Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "profilo_sintetico.json"),
)

GRIGLIA_COMPLETA = (
    (0.0, 0.0, 0, 0.0, False, "riferimento: tutto spento"),
    (0.0, 0.0, 1, 0.0, False, "solo cap anti-saga"),
    (0.0, 0.0, 1, 0.0, True, "cap + passata residua"),
    (0.50, 1.0, 1, 0.0, True, "cap + residui + rarita 0.50"),
    (0.75, 1.0, 1, 0.0, True, "cap + residui + rarita 0.75"),
    (0.50, 1.0, 1, 0.15, True, "+ profilo 0.15"),
    (0.50, 1.0, 1, 0.30, True, "+ profilo 0.30"),
)

GRIGLIA_CORE = (
    (0.0, 0.0, 0, 0.0, False, "riferimento: tutto spento"),
    (0.50, 1.0, 1, 0.0, True, "cap + residui + rarita 0.50"),
)

GRIGLIA_PROD = (
    (0.50, 1.0, 1, 0.0, True, "cap + residui + rarita 0.50"),
)


@dataclass
class Caso:
    """Singola osservazione (utente x medium) del banco."""

    utente: str
    righe_semi: list[int]
    plays_semi: list[float]
    oro: np.ndarray
    med: str
    split: str = "dev"


@dataclass
class EvalMetrics:
    """Metriche aggregate per una configurazione o un controllo negativo."""

    configurazione: str
    recall_320: float
    recall_longtail: float
    ndcg_2d: float
    efd_20: float
    head_share: float
    pop_jsd: float
    redundancy: float
    mean_cohesion: float
    worst_pair_frac: float
    n_shelves: float
    saga_max_p90: float
    recall_common: float = 0.0
    extra_posti: float = 0.0
    extra_rec: float = 0.0
    posti_medi: float = 0.0
    ilsc_8: float = 0.0
    name_dup_rate: float = 0.0
    pct_kw: float = 0.0
    pct_tax: float = 0.0
    pct_fallback: float = 0.0
    has_naming: bool = False
    # --- cruscotto della qualita' delle righe (fase 1) ---
    singleton_row_rate: float = 0.0
    cluster_seed_coverage: float = 0.0
    mean_seeds_per_cluster: float = 0.0
    named_cluster_rate: float = 0.0
    has_qualita: bool = False
    # --- metro: badP esatto sul grafo e catBadP sul catalogo ---
    badp_exact: float = 0.0
    badp_copertura: float = 0.0
    cat_badp: float = 0.0
    cat_copertura: float = 0.0
    has_metro: bool = False


def metriche_qualita_righe(
    shelves: Sequence[Any],
    n_semi_profilo: int,
) -> dict[str, float]:
    """I quattro indici di QUALITA' delle righe servite per un caso (profilo x medium).

    PERCHE' ESISTE. Il banco misurava `rec320`, `ndcg`, coesione e naming, ma non diceva mai
    quante delle righe servite sono CLUSTER veri e quanti semi del profilo finiscono davvero in
    un interesse: un profilo servito con venti mini-righe da un seme ha `rec320` alto (le righe
    hanno 20 titoli ciascuna) e nessun interesse. Questi quattro numeri chiudono quel buco.

    ATTENZIONE ALLE POSIZIONI. `Shelf.seeds_indices` sono POSIZIONI nella lista dei semi del
    profilo (`righe_arr` di `interessi.clusters`), non righe canoniche: la cardinalita' e' pero'
    la stessa, quindi per CONTARE i semi di una riga basta `len(seeds_indices)`, e per sapere
    quanti semi distinti stanno in un cluster basta unire le posizioni. Mappare posizione -> riga
    canonica (errore E34) qui non serve e non va fatto.

    Definizioni (dichiarate, cosi' i numeri sono confrontabili):
      `singleton_row_rate`    % righe servite con meno di 2 semi (non sono cluster: mini-righe del
                              paracadute o righe singleton). Target: < 25%.
      `cluster_seed_coverage` % semi del profilo che stanno in almeno una riga con >= 2 semi,
                              sul numero di semi del profilo. Target: > 65%.
      `mean_seeds_per_cluster` semi medi per riga, sulle sole righe con >= 2 semi. Una mini-riga
                              non e' un cluster e non deve abbassare (ne' alzare) la media.
      `named_cluster_rate`    % di cluster veri con `nome_fonte` in `FONTI_NOMINATE` (tema,
                              tassonomia, saga, keyword): quanto spesso un interesse ha un NOME
                              vero invece del ripiego. Prima l'elenco era letterale
                              (`keyword`/`tassonomia`), e dal ticket 04 i nomi arrivano da `tema`:
                              in produzione questa metrica misurava 0%.

    Una configurazione senza shelf (POP-ONLY, RAND-CLUST) passa `None` e i quattro indici restano
    non disponibili: uno zero disegnato e' peggio di un trattino.
    """
    righe = list(shelves)
    n_righe = len(righe)
    if n_righe == 0:
        return {
            "singleton_row_rate": 0.0,
            "cluster_seed_coverage": 0.0,
            "mean_seeds_per_cluster": 0.0,
            "named_cluster_rate": 0.0,
            "n_righe": 0.0,
            "n_cluster": 0.0,
        }
    semi_per_riga: list[list[int]] = [
        [int(i) for i in (getattr(sh, "seeds_indices", None) or ())] for sh in righe
    ]
    n_singleton = sum(1 for s in semi_per_riga if len(s) < 2)
    cluster_idx = [i for i, s in enumerate(semi_per_riga) if len(s) >= 2]
    semi_in_cluster: set[int] = set()
    for i in cluster_idx:
        semi_in_cluster.update(semi_per_riga[i])
    n_named = sum(
        1
        for i in cluster_idx
        if str(_field(righe[i], "nome_fonte", "")) in FONTI_NOMINATE
    )
    denom_semi = max(int(n_semi_profilo), 1)
    return {
        "singleton_row_rate": 100.0 * n_singleton / n_righe,
        "cluster_seed_coverage": 100.0 * min(len(semi_in_cluster), denom_semi) / denom_semi,
        "mean_seeds_per_cluster": (
            float(np.mean([len(semi_per_riga[i]) for i in cluster_idx])) if cluster_idx else 0.0
        ),
        "named_cluster_rate": 100.0 * n_named / max(len(cluster_idx), 1),
        "n_righe": float(n_righe),
        "n_cluster": float(len(cluster_idx)),
    }


def _adesso_banco() -> Any:
    """L'istante di riferimento del banco, FISSATO al giorno (o a `BENCH_ADESSO`).

    PERCHE' ESISTE. `canon.storia_trakt` calcola l'eta' dei semi in GIORNI interi dall'orologio:
    quando l'orologio attraversa l'ora del giorno in cui un titolo e' stato visto, l'eta' di quel
    titolo cresce di uno e il suo posto nell'ordine cronologico cambia. Due esecuzioni identiche
    del banco a due minuti di distanza ordinavano i semi in modo diverso (scambio di posizione fra
    due titoli a eta' 1400 e 1401), il che sposta le POSIZIONI in `seeds_indices` e quindi i
    cluster che il partizionatore vede: e' la causa VERA della non riproducibilita' del banco (non
    l'hash randomizzato di Python: nel codice del grafo non c'e' nessuna chiamata a `hash()`, e
    fissare `PYTHONHASHSEED` non rende due run identiche; fissare l'orologio si').

    Il giorno intero e' il compromesso: le differenze fra due run dello stesso giorno spariscono,
    e il banco resta una fotografia del "come va oggi" invece di un numero fossilizzato di mesi fa.
    """
    import pandas as pd  # locale: il banco e' l'unico posto che ha bisogno dell'orologio

    fisso = os.environ.get("BENCH_ADESSO", "").strip()
    if fisso:
        return pd.Timestamp(fisso)
    return pd.Timestamp.now(tz="UTC").floor("D")


def _js_divergence(p: np.ndarray, q: np.ndarray) -> float:
    """Divergenza di Jensen-Shannon in base 2 fra due distribuzioni discrete."""
    p_arr = np.asarray(p, dtype=np.float64)
    q_arr = np.asarray(q, dtype=np.float64)
    p_arr = p_arr / max(p_arr.sum(), 1e-12)
    q_arr = q_arr / max(q_arr.sum(), 1e-12)
    m = 0.5 * (p_arr + q_arr)

    def _kl(a: np.ndarray, b: np.ndarray) -> float:
        mask = a > 1e-12
        return float(np.sum(a[mask] * np.log2(a[mask] / np.maximum(b[mask], 1e-12))))

    return 0.5 * _kl(p_arr, m) + 0.5 * _kl(q_arr, m)


def normalizza_righe_csr(X: sp.csr_matrix) -> sp.csr_matrix:
    """Normalizza ogni riga di una matrice CSR a norma L2 unitaria (righe nulle invariate)."""
    norms = np.sqrt(np.asarray(X.multiply(X).sum(axis=1)).ravel()).astype(np.float64)
    norms[norms <= 1e-12] = 1.0
    return (sp.diags(1.0 / norms) @ X).tocsr()


def _carica_X_kw_norm() -> sp.csr_matrix | None:
    """Carica `kw-tfidf` tramite `interessi` e restituisce la matrice normalizzata L2 per riga."""
    kw_tuple = I._carica_tfidf_keywords()
    if kw_tuple is None:
        return None
    _, X_kw = kw_tuple
    return normalizza_righe_csr(X_kw)


def ilsc_at_k(
    shelves_item_rows: Sequence[Sequence[int]],
    X_kw_norm: sp.csr_matrix | None,
    k: int = 8,
) -> float:
    """Intra-List Semantic Coherence@k: coseno TF-IDF medio fra i primi k titoli di ogni riga.

    Misura oggettivamente se la testa della riga servita (quella visibile su Stremio)
    condivide un filo tematico coerente. Va confrontata col controllo RAND-CLUST.
    """
    if X_kw_norm is None or not shelves_item_rows:
        return 0.0
    n_rows = X_kw_norm.shape[0]
    row_scores: list[float] = []
    for rows in shelves_item_rows:
        sub = [int(r) for r in rows[:k] if 0 <= int(r) < n_rows]
        if len(sub) < 2:
            continue
        M = X_kw_norm[sub]
        S = (M @ M.T).toarray()
        iu = np.triu_indices(len(sub), k=1)
        row_scores.append(float(S[iu].mean()))
    return float(np.mean(row_scores)) if row_scores else 0.0


def _field(obj: Any, name: str, default: Any = "") -> Any:
    if isinstance(obj, Mapping):
        return obj.get(name, default)
    return getattr(obj, name, default)


def metriche_naming(shelves: Sequence[Any]) -> dict[str, float]:
    """Diagnostica automatica del naming sull'output finale servito.

    `pct_fallback` NON e' piu' `n - kw - tax` (ticket 11, D4): quell'aritmetica contava come
    fallback tutte le fonti che non fossero le due vecchie, cioe' `tema` e `saga`, e in produzione
    dava `pct_fallback` = 100% e `named_cluster_rate` = 0%. Adesso il nome del fallback si guarda
    in faccia, e `pct_tema` dice quanta parte del naming arriva dal tema (la fonte del ticket 04).
    """
    if not shelves:
        return {"pct_tema": 0.0, "pct_kw": 0.0, "pct_tax": 0.0, "pct_fallback": 0.0,
                "has_dup_name": 0.0}
    n = len(shelves)
    conteggio = {fonte: 0 for fonte in FONTI_NOMINATE}
    for s in shelves:
        fonte = str(_field(s, "nome_fonte", ""))
        if fonte in conteggio:
            conteggio[fonte] += 1
    n_nominate = sum(conteggio.values())
    nomi = [str(_field(s, "nome_display", None) or _field(s, "nome", "")) for s in shelves]
    has_dup = 1.0 if len(set(nomi)) < len(nomi) else 0.0
    return {
        "pct_tema": conteggio.get("tema", 0) / n,
        "pct_kw": conteggio.get("keyword", 0) / n,
        "pct_tax": conteggio.get("tassonomia", 0) / n,
        "pct_saga": conteggio.get("saga", 0) / n,
        "pct_fallback": (n - n_nominate) / n,
        "has_dup_name": has_dup,
    }


def simula_watchlist_su_semi(
    semi_passati: Sequence[dict[str, Any]],
    pool_popolari_medium: Sequence[str],
    frac_converti: float = 0.35,
    frac_rumore: float = 0.15,
    seed: int = 42,
) -> list[dict[str, Any]]:
    """Simula una libreria Stremio realistica sui profili Trakt del banco:
    - converte `frac_converti` dei semi con `plays <= 1` in `tipo='library'` (mantenendoli nei semi);
    - aggiunge `frac_rumore * len(semi)` titoli popolari casuali non visti come `tipo='library'`.
    Serve a misurare Ticket 09 (cap watchlist) sul banco senza overfitting sul profilo reale.
    """
    rng = np.random.default_rng(seed)
    out = [dict(s) for s in semi_passati]
    chiavi_note = {s.get("key") for s in out}

    idx_plays1 = [i for i, s in enumerate(out) if float(s.get("plays", 1.0)) <= 1.0]
    n_conv = int(round(len(idx_plays1) * frac_converti))
    if n_conv > 0:
        scelti = rng.choice(idx_plays1, size=n_conv, replace=False)
        for i in scelti:
            out[int(i)]["tipo"] = "library"
            out[int(i)]["library_only"] = True

    n_noise = max(0, int(round(len(out) * frac_rumore)))
    cand_noise = [k for k in pool_popolari_medium if k not in chiavi_note]
    if n_noise > 0 and cand_noise:
        pick = rng.choice(len(cand_noise), size=min(n_noise, len(cand_noise)), replace=False)
        for p in pick:
            out.append({"key": cand_noise[int(p)], "plays": 1, "tipo": "library", "library_only": True})
    return out


def genera_blind_ab(
    profilo_id: str,
    righe_ctrl: Sequence[Any],
    righe_treat: Sequence[Any],
    salt: str = "exp-2026-12-10",
    title_of: Mapping[str, str] | None = None,
    cronologia: str = "",
    descrizione: str = "",
    swap: bool | None = None,
) -> tuple[str, dict[str, str]]:
    """Formatta un confronto cieco A vs B con permutazione deterministica.
    Restituisce (markdown_cieco, chiave_svelamento).
    """
    # Se il chiamante passa `swap`, si usa quello: e' l'assegnazione BILANCIATA calcolata su tutti
    # i profili (meta' per lato). Il lancio di moneta indipendente qui sotto non garantisce nulla:
    # con salt `exp-2026-12-11-v6` e 9 profili tutti e 9 gli hash sono usciti dispari, quindi A era
    # sempre il candidato nuovo e il confronto NON era cieco (1 possibilita' su 512, ed e' capitata).
    if swap is None:
        h = int(hashlib.sha256(f"{salt}|{profilo_id}".encode("utf-8")).hexdigest()[:8], 16)
        swap = (h % 2) == 1
    A, B = (righe_treat, righe_ctrl) if swap else (righe_ctrl, righe_treat)
    chiave = {"A": "nuovo" if swap else "attuale", "B": "attuale" if swap else "nuovo"}

    def _titolo_str(t: Mapping[str, Any]) -> str:
        if t.get("titolo"):
            return str(t["titolo"])
        k = str(t.get("key", ""))
        if title_of and k in title_of:
            return title_of[k]
        return k

    def fmt(tag: str, righe: Sequence[Any]) -> str:
        lines = [f"### Candidato {tag} ({len(righe)} righe)"]
        for idx, sh in enumerate(righe, 1):
            titoli = _field(sh, "titoli", []) or []
            top5 = ", ".join(_titolo_str(t) for t in titoli[:5])
            nome_disp = _field(sh, "nome_display", None) or _field(sh, "nome", "")
            nome_f = _field(sh, "nome_fonte", "")
            coh = float(_field(sh, "consistenza", 0.0) or 0.0)
            lines.append(f"{idx}. **{nome_disp}** ({nome_f}, coh={coh:.2f}) -> {top5}")
        return "\n".join(lines)

    testa = f"## Profilo `{profilo_id}`"
    if descrizione:
        testa += f" — {descrizione}"
    md = f"{testa}\n\n{cronologia}\n\n{fmt('A', A)}\n\n{fmt('B', B)}\n"
    return md, chiave


def rarita_corretta_per_eta(
    vot: np.ndarray,
    anno: np.ndarray,
    is_tv: np.ndarray,
    anno_rif: int = 2026,
    min_coorte: int = 30,
    temp: float = 2.0,
) -> np.ndarray:
    """Rarita' intrinseca in [0.35, 1.0] disaccoppiata dall'anno di uscita (§D.14)."""
    n = len(vot)
    vot_clean = np.nan_to_num(np.asarray(vot, dtype=np.float64), nan=0.0)
    anno_clean = np.nan_to_num(np.asarray(anno, dtype=np.float64), nan=0.0).astype(np.int32)
    log_v = np.log1p(np.maximum(vot_clean, 0.0))
    z_pop = np.zeros(n, dtype=np.float64)

    for tv_flag in (False, True):
        mask_m = is_tv == tv_flag
        if not np.any(mask_m):
            continue
        anni_m = anno_clean[mask_m]
        lv_m = log_v[mask_m]
        pos = lv_m > 0
        glob_med = float(np.median(lv_m[pos])) if np.any(pos) else 3.0
        glob_iqr = float(np.subtract(*np.percentile(lv_m[pos], [75, 25]))) if np.any(pos) else 1.5
        glob_scale = max(glob_iqr / 1.349, 0.5)

        z_m = np.zeros(len(lv_m), dtype=np.float64)
        bins = np.where(
            anni_m <= 1900,
            0,
            np.where(anni_m >= anno_rif - 10, anni_m, (anni_m // 5) * 5),
        )
        for b in np.unique(bins):
            idx_b = np.where(bins == b)[0]
            if b == 0 or len(idx_b) < min_coorte:
                med, scale = glob_med, glob_scale
            else:
                vals = lv_m[idx_b]
                med = float(np.median(vals))
                iqr = float(np.subtract(*np.percentile(vals, [75, 25])))
                scale = max(iqr / 1.349, 0.5)
            z_m[idx_b] = (lv_m[idx_b] - med) / scale

        z_pop[mask_m] = z_m

    sig = 1.0 / (1.0 + np.exp(np.clip(z_pop / temp, -10.0, 10.0)))
    return (0.35 + 0.65 * sig).astype(np.float64)


def _precompute_pos_weights(max_righe: int, col_k: int) -> list[float]:
    return sorted(
        (
            1.0 / (float(np.log2(r + 2.0)) * float(np.log2(c + 2.0)))
            for r in range(max_righe)
            for c in range(col_k)
        ),
        reverse=True,
    )


def valuta_utente_scaffali(
    shelves_items: list[list[int]],
    shelves_cohesions: list[tuple[float, float]],
    seed_rows: np.ndarray,
    gold_rows: set[int],
    fasce: np.ndarray,
    si_age: np.ndarray,
    coll: np.ndarray | None,
    max_righe: int = 16,
    col_k: int = 20,
    max_slots: int | None = None,
    pos_weights: list[float] | None = None,
    X_kw_norm: sp.csr_matrix | None = None,
) -> dict[str, float]:
    """Valuta le righe servite per un singolo caso utente x medium (§F.18 + ILSC@8)."""
    righe: list[list[int]] = []
    tot_budget = max_righe * col_k if max_slots is None else int(max_slots)
    rem = tot_budget
    for row in shelves_items[:max_righe]:
        if not row or rem <= 0:
            continue
        clipped = row[: min(col_k, rem)]
        if clipped:
            righe.append(clipped)
            rem -= len(clipped)

    gold_lt = {g for g in gold_rows if fasce[g] >= 1}
    if not gold_rows or not righe:
        return {
            "recall_320": 0.0,
            "recall_lt": np.nan if not gold_lt else 0.0,
            "ndcg_2d": 0.0,
            "efd": 0.0,
            "head_share": 0.0,
            "pop_jsd": 1.0,
            "redundancy": 0.0,
            "cohesion": 0.0,
            "bad_row": 0.0,
            "ilsc_8": 0.0,
            "n_shelves": float(len(righe)),
            "saga_max": 0.0,
            "hits_all": 0.0,
            "n_gold": float(len(gold_rows)),
            "hits_lt": 0.0,
            "n_gold_lt": float(len(gold_lt)),
            "n_head": 0.0,
            "n_slots": 0.0,
        }

    all_slots: list[int] = []
    seen_unique: set[int] = set()
    dcg_2d = 0.0
    efd_num = 0.0
    total_pos = 0
    max_saga = 0

    for r_idx, row in enumerate(righe):
        row_disc = 1.0 / float(np.log2(r_idx + 2.0))
        if coll is not None:
            c_vals = [int(coll[it]) for it in row if coll[it] > 0]
            if c_vals:
                _, counts = np.unique(c_vals, return_counts=True)
                max_saga = max(max_saga, int(counts.max()))

        for c_idx, it in enumerate(row):
            all_slots.append(it)
            total_pos += 1
            col_disc = 1.0 / float(np.log2(c_idx + 2.0))
            if it in gold_rows and it not in seen_unique:
                dcg_2d += row_disc * col_disc
                efd_num += float(si_age[it]) * row_disc
            seen_unique.add(it)

    weights = pos_weights if pos_weights is not None else _precompute_pos_weights(max_righe, col_k)
    idcg_2d = sum(weights[: min(len(gold_rows), len(weights))])

    hits_all = len(seen_unique & gold_rows)
    recall_320 = hits_all / len(gold_rows)

    hits_lt = len(seen_unique & gold_lt) if gold_lt else 0
    recall_lt = (hits_lt / len(gold_lt)) if gold_lt else np.nan

    slots_arr = np.array(all_slots, dtype=np.int64)
    p_user = np.bincount(fasce[np.asarray(seed_rows, dtype=np.int64)], minlength=3).astype(np.float64) + 0.5
    q_serv = np.bincount(fasce[slots_arr], minlength=3).astype(np.float64) + 0.5
    pop_jsd = _js_divergence(p_user, q_serv)

    n_head = int((fasce[slots_arr] == 0).sum())
    head_share = float(n_head / len(slots_arr))
    redundancy = 1.0 - (len(seen_unique) / max(total_pos, 1))

    cohs = [c[0] for c in shelves_cohesions[: len(righe)]]
    # coesione sui soli cluster con |C| >= 2: le mini-righe da un seme non hanno coppie, quindi la
    # loro coesione e' indefinita, non nulla (artefatto smontato dal Senior il 10/12/2026).
    cohs_cluster = [
        c for c, riga_i in zip(cohs, shelves_items[: len(righe)]) if len(riga_i) >= 2
    ]
    # Una riga e' "bad" se la sua coppia peggiore sta sotto il 20o percentile delle coppie del profilo:
    # misura robusta, confrontabile fra metriche e fra righe di dimensioni diverse (il minimo assoluto
    # < 0,03 penalizzava le righe grandi: una sola coppia debole condannava la riga).
    # REGOLA STORICA (ripristinata): soglia assoluta sulla coppia peggiore. Il tentativo di usare il
    # percentile (c[2]) e' stato bocciato dalla misura: la distribuzione delle coppie di un profilo e'
    # fatta al 92% di zeri (nessun arco), quindi il 20o percentile vale 0 e NESSUNA riga risulta piu'
    # "bad" (0.0% su tutte le metriche). Il percentile resta calcolato e disponibile in c[2], ma va
    # usato sui soli archi POSITIVI per avere un senso.
    # badP sul percentile fra gli archi positivi (E30): una riga e' "bad" se la sua coppia peggiore sta
    # sotto il 20o percentile delle coppie positive del profilo. Robusta alle righe grandi e confrontabile
    # fra metriche, che il minimo contro la soglia fissa 0,03 non era.
    bads = [
        1.0 if (c[2] < 0.20 if len(c) > 2 else c[1] < 0.03) else 0.0
        for c in shelves_cohesions[: len(righe)]
    ]
    ilsc8 = ilsc_at_k(righe, X_kw_norm, k=8)

    return {
        "recall_320": recall_320,
        "recall_lt": recall_lt,
        "ndcg_2d": dcg_2d / max(idcg_2d, 1e-12),
        # Denominatore sul BUDGET FISSO, non sui posti effettivamente serviti: con
        # `len(righe) * col_k` aggiungere righe abbassa meccanicamente l'indicatore (E20: 4,3 -> 6,1
        # righe = -42% di denominatore = -0,0081 "di costo" che non esisteva). Stesso principio per
        # cui `idcg_2d` si normalizza sul budget e non sul servito.
        "efd": efd_num / max(max_righe * col_k, 1),
        "head_share": head_share,
        "pop_jsd": pop_jsd,
        "redundancy": redundancy,
        "cohesion": float(np.mean(cohs_cluster)) if cohs_cluster else 0.0,
        "bad_row": float(np.mean(bads)) if bads else 0.0,
        "ilsc_8": ilsc8,
        "n_shelves": float(len(righe)),
        "saga_max": float(max_saga),
        "hits_all": float(hits_all),
        "n_gold": float(len(gold_rows)),
        "hits_lt": float(hits_lt),
        "n_gold_lt": float(len(gold_lt)),
        "n_head": float(n_head),
        "n_slots": float(len(slots_arr)),
    }


def paired_bootstrap_ci(
    vals_new: np.ndarray,
    vals_base: np.ndarray,
    n_boot: int = 2000,
    seed: int = 42,
) -> tuple[float, float, float]:
    """Differenza media appaiata + IC 95% bootstrap (ignora eventuali NaN appaiati)."""
    arr_new = np.asarray(vals_new, dtype=np.float64)
    arr_base = np.asarray(vals_base, dtype=np.float64)
    mask = np.isfinite(arr_new) & np.isfinite(arr_base)
    diff = arr_new[mask] - arr_base[mask]
    if len(diff) == 0:
        return 0.0, 0.0, 0.0
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(diff), size=(n_boot, len(diff)))
    means = diff[idx].mean(axis=1)
    lo, hi = np.percentile(means, [2.5, 97.5])
    return float(diff.mean()), float(lo), float(hi)


def _casi(casi_max: int, trakt_dir: str) -> list[Caso]:
    """Le osservazioni del banco: identiche al v1 per riproducibilita' e split utente Dev/Test."""
    K.TK = Path(trakt_dir)
    files = sorted(glob.glob(str(K.TK / "show-*.json")))
    if not files:
        raise SystemExit(f"nessun file Trakt in {K.TK}: montarlo o passare TRAKT_DIR")
    np.random.default_rng(20261208).shuffle(files)
    _, _, _, is_tv = K.titoli()
    casi: list[Caso] = []
    adesso = _adesso_banco()
    for f in files:
        utente = os.path.basename(f)[len("show-") : -len(".json")]
        _, righe, plays, _ = K.storia_trakt(utente, ordine="cronologico", adesso=adesso)
        if len(righe) < int(P.BANCO_MIN_TITOLI):
            continue
        for med in ("movie", "series"):
            idx = np.flatnonzero((is_tv if med == "series" else ~is_tv)[righe])
            if len(idx) < 4:
                continue
            taglio = int(len(idx) * float(P.TAGLIO_TEMPORALE))
            if taglio < 2 or len(idx) - taglio < 2:
                continue
            casi.append(
                Caso(
                    utente=utente,
                    righe_semi=[int(righe[i]) for i in idx[:taglio]],
                    plays_semi=[float(plays[i]) for i in idx[:taglio]],
                    oro=np.unique(np.array([int(righe[i]) for i in idx[taglio:]], dtype=np.int64)),
                    med=med,
                )
            )
        if len(casi) >= casi_max:
            break

    utenti_ordinati = list(dict.fromkeys(c.utente for c in casi))
    n_dev = len(utenti_ordinati) // 2
    dev_set = set(utenti_ordinati[:n_dev])
    for c in casi:
        c.split = "dev" if c.utente in dev_set else "test"
    return casi


def _profilo_corto_casi(casi: Sequence[Caso], seed: int = 20261209) -> list[Caso]:
    """Strato «profilo corto»: ultimi 20-35 titoli della parte training, oro e utente invariati."""
    rng = np.random.default_rng(seed)
    corti: list[Caso] = []
    for c in casi:
        k = int(rng.integers(20, 36))
        if len(c.righe_semi) > k:
            r_short = c.righe_semi[-k:]
            p_short = c.plays_semi[-k:]
        else:
            r_short = list(c.righe_semi)
            p_short = list(c.plays_semi)
        corti.append(
            Caso(
                utente=c.utente,
                righe_semi=r_short,
                plays_semi=p_short,
                oro=c.oro,
                med=c.med,
                split=c.split,
            )
        )
    return corti


def _righe_membri_shelf(
    sh: Any,
    row_of: Mapping[str, int],
    row_to_local: Mapping[int, int],
    n_semi: int,
) -> list[int]:
    """Le righe LOCALI dei membri di uno scaffale (stessa mappatura di `_shelf_cohesion`).

    Serve al metro (`metro.valuta_riga`), che ragiona sulle coppie fra i MEMBRI del cluster e non
    sui titoli serviti: la coppia peggiore di una riga e' una proprieta' del gruppo di semi, non
    della lista di 20 titoli che ne esce.
    """
    out: list[int] = []
    seen: set[int] = set()
    for sm in getattr(sh, "semi_membri", None) or ():
        tid = sm.get("tmdbId")
        if tid is None:
            continue
        pref = "tv" if sm.get("medium") in ("tv", "series") else "movie"
        r = row_of.get(f"{pref}:{int(tid)}")
        if r is not None and r in row_to_local:
            li = row_to_local[r]
            if li not in seen:
                seen.add(li)
                out.append(li)
    if not out:
        for idx in getattr(sh, "seeds_indices", None) or ():
            if 0 <= idx < n_semi and idx not in seen:
                seen.add(idx)
                out.append(idx)
    return out


def _S_metrica(righe: np.ndarray, W, metrica: str | None = None) -> np.ndarray:
    """La matrice di similarita' della metrica ATTIVA (o di quella indicata).

    Il banco misurava sempre la coesione con `calcola_sim_affinity` (la borsa), anche quando il
    clustering aveva deciso le righe con un'altra metrica: un metro che guarda una matrice diversa
    da quella che ha deciso le righe e' circolare al contrario (loda o condanna un'altra cosa).
    """
    m = str(metrica if metrica is not None else getattr(P, "CLUSTERING_METRICA", "borsa"))
    righe_arr = np.asarray(righe, dtype=np.int64)
    if m == "diffusione":
        return I.calcola_sim_diffusione(righe_arr, W)
    if m == "grafo":
        return I.calcola_sim_grafo(righe_arr, W)
    if m == "ppr-rarita" and hasattr(I, "calcola_sim_ppr_rarita"):
        return I.calcola_sim_ppr_rarita(righe_arr, W)
    if m == "antihub" and hasattr(I, "calcola_sim_grafo_antihub"):
        return I.calcola_sim_grafo_antihub(righe_arr, W)
    return I.calcola_sim_affinity(righe_arr, W)


def _prepara_metro(casi: Sequence[Caso], W) -> tuple[list[np.ndarray], np.ndarray]:
    """Le matrici di similarita' per caso (metrica ATTIVA) e il pool degli archi positivi.

    Il pool e' `metro.pool_riferimento`: il contributo di ogni profilo e' limitato (`MAX_POSITIVI_PER_PROFILO`)
    con un taglio deterministico, altrimenti i profili lunghi (300 semi = 45.000 coppie) deciderebbero
    da soli cosa vuol dire "coppia debole" e il p-value misurerebbe la coda dei profili lunghi.
    """
    S_per_caso: list[np.ndarray] = []
    positivi: list[np.ndarray] = []
    for c in casi:
        S = _S_metrica(np.asarray(c.righe_semi, dtype=np.int64), W)
        S_per_caso.append(S)
        positivi.append(M.archi_positivi(S))
    return S_per_caso, M.pool_riferimento(positivi)


def _prepara_metro_catalogo(casi: Sequence[Caso]) -> tuple[list[np.ndarray] | None, np.ndarray | None]:
    """Le matrici di CATALOGO per caso e il loro pool. `None` quando il catalogo TMDB non c'e'.

    Il catalogo e' l'unico metro che non contiene informazione su chi guarda cosa: se manca, il
    banco lo dichiara e stampa `-` invece di inventare un numero (un `catBadP` calcolato sul grafo
    sarebbe il metro di prima con un altro nome).
    """
    X_cat = _carica_catalogo_metro()
    if X_cat is None:
        return None, None
    per_caso: list[np.ndarray] = []
    positivi: list[np.ndarray] = []
    for c in casi:
        Sc = M.sim_catalogo(X_cat, [int(r) for r in c.righe_semi])
        per_caso.append(Sc)
        positivi.append(M.archi_positivi(Sc))
    return per_caso, M.pool_riferimento(positivi)


def _carica_catalogo_metro():
    """Carica (o costruisce) l'artefatto di catalogo del metro, o `None` se il dump TMDB manca."""
    try:
        X_cat, _meta = M.carica_catalogo()
        return X_cat
    except FileNotFoundError as exc:
        print(f"[metro] catalogo di coerenza NON disponibile: {exc}", flush=True)
        return None
    except Exception as exc:  # degradazione dichiarata, non silenziosa
        print(f"[metro] catalogo di coerenza non caricabile: {exc}", flush=True)
        return None


def _giudizi_metro(
    membri_per_caso: Sequence[Sequence[Sequence[int]]],
    S_per_caso: Sequence[np.ndarray],
    cat_per_caso: Sequence[np.ndarray] | None,
    pool_rif: np.ndarray,
    pool_cat: np.ndarray | None,
) -> list[dict[str, float]]:
    """badP esatto (grafo) e catBadP (catalogo) PER CASO, sulle coppie dei membri di ogni riga.

    Le righe con meno di 2 membri (mini-righe) NON sono "buone": sono non valutabili (`bad=None`),
    e finiscono nel denominatore della sola copertura. E' la correzione che rendeva il vecchio
    `badP` 0,0% mentre l'utente vedeva quasi solo mini-righe.
    """
    out: list[dict[str, float]] = []
    for i, membri in enumerate(membri_per_caso):
        S = S_per_caso[i]
        Sc = cat_per_caso[i] if cat_per_caso is not None else None
        righe_b: list[dict[str, Any]] = []
        righe_c: list[dict[str, Any]] = []
        for mb in membri:
            if len(mb) >= 2:
                v_b = M.coppie(S[np.ix_(list(mb), list(mb))])
                righe_b.append(M.valuta_riga(v_b, pool_rif))
                if Sc is not None and pool_cat is not None:
                    v_c = M.coppie(Sc[np.ix_(list(mb), list(mb))])
                    righe_c.append(M.valuta_riga(v_c, pool_cat))
            else:
                righe_b.append(M.valuta_riga(np.empty(0), pool_rif))
                if Sc is not None:
                    righe_c.append(M.valuta_riga(np.empty(0), pool_cat))
        val_b = [r for r in righe_b if r["bad"] is not None]
        val_c = [r for r in righe_c if r["bad"] is not None]
        out.append(
            {
                "n_righe": float(len(righe_b)),
                "n_valutabili": float(len(val_b)),
                "n_bad": float(sum(1 for r in val_b if r["bad"])),
                "n_valutabili_cat": float(len(val_c)),
                "n_bad_cat": float(sum(1 for r in val_c if r["bad"])),
            }
        )
    return out


def _shelf_cohesion(
    sh,
    S_prof: np.ndarray,
    row_to_local: dict[int, int],
    row_of: dict[str, int],
) -> tuple[float, float, float]:
    """Calcola (coesione_media, coppia_peggiore, percentile della peggiore) da W_aff.

    Il terzo valore serve a una misura robusta di `badP`: la soglia assoluta 0,03 e' fragile, perche'
    il minimo condanna una riga per una sola coppia e le righe grandi ne hanno molte di piu'. Il
    percentile dice «quanto e' brutta la coppia peggiore rispetto alle coppie di QUESTO profilo», ed e'
    confrontabile fra metriche e fra righe di dimensioni diverse.
    """
    local_idx: list[int] = []
    seen: set[int] = set()
    for sm in getattr(sh, "semi_membri", None) or ():
        tid = sm.get("tmdbId")
        if tid is None:
            continue
        pref = "tv" if sm.get("medium") in ("tv", "series") else "movie"
        r = row_of.get(f"{pref}:{int(tid)}")
        if r is not None and r in row_to_local:
            li = row_to_local[r]
            if li not in seen:
                seen.add(li)
                local_idx.append(li)

    if not local_idx and getattr(sh, "seeds_indices", None):
        for idx in sh.seeds_indices:
            if 0 <= idx < S_prof.shape[0] and idx not in seen:
                seen.add(idx)
                local_idx.append(idx)

    if len(local_idx) >= 2:
        sub = S_prof[np.ix_(local_idx, local_idx)]
        iu = np.triu_indices(len(local_idx), k=1)
        vals = sub[iu]
        # percentile della coppia peggiore fra TUTTE le coppie di questo profilo
        # Percentile sui soli archi POSITIVI: su tutte le coppie il 20o percentile vale 0 (il 92% delle
        # coppie di un profilo non ha arco) e nessuna riga risulterebbe mai "bad" (misurato, E30).
        tutte = S_prof[np.triu_indices(S_prof.shape[0], k=1)]
        pos = tutte[tutte > 0]
        pct = float((pos <= float(vals.min())).mean()) if pos.size >= 10 else 1.0
        return float(vals.mean()), float(vals.min()), pct
    return float(getattr(sh, "consistenza", 0.0)), 1.0, 1.0


def _imposta_parametri(gamma: float, delta: float, saga: int, profilo: float, residui: bool) -> dict:
    """Imposta i parametri della ricetta su `parametri` restituendo lo stato precedente."""
    chiavi = (
        "RARITA_GAMMA",
        "RARITA_QUALITA_DELTA",
        "DIVERSITA_SAGA_MAX",
        "DIVERSITA_REGISTA_MAX",
        "PROFILO_PESO",
        "PROFILO_GATE",
        "RESIDUI_MAX_RIGHE",
    )
    prev = {k: getattr(P, k, None) for k in chiavi}
    P.RARITA_GAMMA = gamma
    P.RARITA_QUALITA_DELTA = delta
    P.DIVERSITA_SAGA_MAX = saga
    P.DIVERSITA_REGISTA_MAX = 2
    P.PROFILO_PESO = profilo
    P.PROFILO_GATE = 200
    P.RESIDUI_MAX_RIGHE = 6 if residui else 0
    return prev


def _ripristina_parametri(prev: dict) -> None:
    for k, v in prev.items():
        setattr(P, k, v)


def _pool_popolari_per_medium(
    keys: list[str],
    VOT: np.ndarray,
    is_tv: np.ndarray,
    fasce: np.ndarray,
    top_n: int = 500,
) -> dict[str, list[str]]:
    """Costruisce il pool di titoli popolari (fascia testa) per medium per la watchlist simulata."""
    pools: dict[str, list[str]] = {}
    for med, tv_flag in (("movie", False), ("series", True)):
        mask = (is_tv == tv_flag) & (fasce == 0)
        idx = np.flatnonzero(mask)
        if len(idx) == 0:
            idx = np.flatnonzero(is_tv == tv_flag)
        order = idx[np.argsort(-VOT[idx])]
        pools[med] = [keys[int(r)] for r in order[:top_n]]
    return pools


def _esegui_ricetta(
    eng: Engine,
    W,
    keys: list[str],
    row_of: dict[str, int],
    casi: Sequence[Caso],
    esclusi_per_caso: Sequence[list[int]] | None,
    gamma: float,
    delta: float,
    saga: int,
    profilo: float,
    residui: bool,
    righe_cap: int,
    per_riga: int,
    simula_watchlist: bool = False,
    pool_popolari_by_med: Mapping[str, Sequence[str]] | None = None,
) -> tuple[
    list[list[list[int]]],
    list[list[tuple[float, float]]],
    list[list[int]],
    list[dict[str, float]],
    list[list[list[int]]],
    list[dict[str, float] | None],
]:
    """Esegue `interessi.scaffali` su tutti i casi raccogliendo righe, coesioni, taglie semi, naming,
    MEMBRI (per il metro) e i quattro indici di qualita' delle righe."""
    prev = _imposta_parametri(gamma, delta, saga, profilo, residui)
    all_items: list[list[list[int]]] = []
    all_cohs: list[list[tuple[float, float]]] = []
    all_sizes: list[list[int]] = []
    all_namings: list[dict[str, float]] = []
    all_membri: list[list[list[int]]] = []
    all_qualita: list[dict[str, float] | None] = []

    try:
        for i, c in enumerate(casi):
            semi: list[dict[str, Any]] = [
                {"key": keys[r], "plays": float(p), "tipo": "watched"}
                for r, p in zip(c.righe_semi, c.plays_semi)
            ]
            if simula_watchlist and pool_popolari_by_med is not None:
                oro_keys = {keys[int(r)] for r in c.oro}
                pool_med = [k for k in pool_popolari_by_med.get(c.med, ()) if k not in oro_keys]
                semi = simula_watchlist_su_semi(semi, pool_med, seed=42 + i)

            excl_rows = esclusi_per_caso[i] if esclusi_per_caso is not None else c.righe_semi
            shelves = I.scaffali(
                eng,
                semi,
                n=righe_cap,
                medium=c.med,
                W_aff=W,
                cap=per_riga,
                esclusi=[keys[r] for r in excl_rows],
                cand_cap=per_riga,
            )

            if simula_watchlist:
                eff_rows = [int(row_of[s["key"]]) for s in semi if s.get("key") in row_of]
            else:
                eff_rows = list(c.righe_semi)
            S_prof = _S_metrica(np.asarray(eff_rows, dtype=np.int64), W)
            row_to_local = {r: idx for idx, r in enumerate(eff_rows)}

            items_u: list[list[int]] = []
            cohs_u: list[tuple[float, float]] = []
            sizes_u: list[int] = []
            membri_u: list[list[int]] = []
            served_shelves_u = []
            for sh in shelves:
                row_items = [int(row_of[t["key"]]) for t in sh.titoli if t["key"] in row_of][:per_riga]
                if not row_items:
                    continue
                items_u.append(row_items)
                cohs_u.append(_shelf_cohesion(sh, S_prof, row_to_local, row_of))
                sizes_u.append(max(len(getattr(sh, "semi_membri", []) or ()), len(getattr(sh, "seeds_indices", []) or ()), 1))
                membri_u.append(_righe_membri_shelf(sh, row_of, row_to_local, len(eff_rows)))
                served_shelves_u.append(sh)

            all_items.append(items_u)
            all_cohs.append(cohs_u)
            all_sizes.append(sizes_u)
            all_namings.append(metriche_naming(served_shelves_u[:righe_cap]))
            all_membri.append(membri_u)
            all_qualita.append(
                metriche_qualita_righe(served_shelves_u[:righe_cap], len(eff_rows))
            )
    finally:
        _ripristina_parametri(prev)

    return all_items, all_cohs, all_sizes, all_namings, all_membri, all_qualita


def _controllo_pop_only(
    VOT: np.ndarray,
    is_tv: np.ndarray,
    casi: Sequence[Caso],
    esclusi_per_caso: Sequence[list[int]] | None,
    righe_cap: int,
    per_riga: int,
    posti: int,
) -> tuple[list[list[list[int]]], list[list[tuple[float, float]]]]:
    """Controllo negativo 1: classifica globale per popolarita' (`VOT`) nello stesso medium."""
    order_movie = np.argsort(-np.where(~is_tv, VOT, -np.inf))
    order_series = np.argsort(-np.where(is_tv, VOT, -np.inf))
    order_movie = order_movie[~is_tv[order_movie]]
    order_series = order_series[is_tv[order_series]]

    all_items: list[list[list[int]]] = []
    all_cohs: list[list[tuple[float, float]]] = []
    target = min(posti, righe_cap * per_riga)
    for i, c in enumerate(casi):
        excl = set(esclusi_per_caso[i] if esclusi_per_caso is not None else c.righe_semi)
        pool = order_series if c.med == "series" else order_movie
        top: list[int] = []
        for r in pool:
            ri = int(r)
            if ri not in excl:
                top.append(ri)
                if len(top) >= target:
                    break
        rows = [top[j : j + per_riga] for j in range(0, len(top), per_riga)][:righe_cap]
        all_items.append(rows)
        all_cohs.append([])
    return all_items, all_cohs


def _controllo_rand_clust(
    eng: Engine,
    W,
    keys: list[str],
    row_of: dict[str, int],
    casi: Sequence[Caso],
    esclusi_per_caso: Sequence[list[int]] | None,
    ref_sizes: Sequence[Sequence[int]],
    gamma: float,
    delta: float,
    saga: int,
    profilo: float,
    residui: bool,
    per_riga: int,
    seed: int = 20261209,
) -> tuple[list[list[list[int]]], list[list[tuple[float, float]]], list[list[list[int]]]]:
    """Controllo negativo 2: stessa taglia e #righe della ricetta, semi partizionati a caso, stessa PPR."""
    rng = np.random.default_rng(seed)
    prev = _imposta_parametri(gamma, delta, saga, profilo, residui)
    cand_cap = per_riga
    if I.cap_saga_attivo() or I.cap_regista_attivo():
        cand_cap = per_riga + int(getattr(P, "DIVERSITA_CANDIDATI_EXTRA", 0))

    all_items: list[list[list[int]]] = []
    all_cohs: list[list[tuple[float, float]]] = []
    all_membri: list[list[list[int]]] = []
    try:
        for i, c in enumerate(casi):
            sizes = ref_sizes[i]
            if not sizes:
                all_items.append([])
                all_cohs.append([])
                all_membri.append([])
                continue

            n_s = len(c.righe_semi)
            perm = rng.permutation(n_s).tolist()
            cursor = 0
            clusters_loc: list[list[int]] = []
            for sz in sizes:
                k_sz = min(int(sz), n_s)
                if cursor + k_sz > len(perm):
                    perm = rng.permutation(n_s).tolist()
                    cursor = 0
                clusters_loc.append(perm[cursor : cursor + k_sz])
                cursor += k_sz

            batch_semi = [
                [
                    {"key": keys[c.righe_semi[idx]], "plays": float(c.plays_semi[idx]), "tipo": "watched"}
                    for idx in cl
                ]
                for cl in clusters_loc
            ]
            excl_rows = esclusi_per_caso[i] if esclusi_per_caso is not None else c.righe_semi
            recs_list = eng.raccomanda_multi(
                batch_semi,
                cap=cand_cap,
                medium=c.med,
                esclusi=[keys[r] for r in excl_rows],
            )

            S_prof = _S_metrica(np.asarray(c.righe_semi, dtype=np.int64), W)
            items_u: list[list[int]] = []
            cohs_u: list[tuple[float, float]] = []
            membri_u: list[list[int]] = []
            for cl, recs in zip(clusters_loc, recs_list):
                div = I._diversifica_titoli(eng, recs, per_riga)
                row_items = [int(row_of[t["key"]]) for t in div if t["key"] in row_of][:per_riga]
                if not row_items:
                    continue
                items_u.append(row_items)
                membri_u.append(sorted(int(x) for x in cl))
                if len(cl) >= 2:
                    sub = S_prof[np.ix_(cl, cl)]
                    iu = np.triu_indices(len(cl), k=1)
                    vals = sub[iu]
                    cohs_u.append((float(vals.mean()), float(vals.min())))
                else:
                    cohs_u.append((0.0, 1.0, 1.0))

            all_items.append(items_u)
            all_cohs.append(cohs_u)
            all_membri.append(membri_u)
    finally:
        _ripristina_parametri(prev)

    return all_items, all_cohs, all_membri


def _controllo_shuffled_slots(
    ref_items: Sequence[Sequence[list[int]]],
    ref_cohs: Sequence[Sequence[tuple[float, float]]],
    ref_membri: Sequence[Sequence[list[int]]] | None = None,
    seed: int = 20261209,
) -> tuple[list[list[list[int]]], list[list[tuple[float, float]]], list[list[list[int]]]]:
    """Controllo negativo 3: stesse righe della ricetta di riferimento in ordine casuale."""
    rng = np.random.default_rng(seed)
    all_items: list[list[list[int]]] = []
    all_cohs: list[list[tuple[float, float]]] = []
    all_membri: list[list[list[int]]] = []
    for k, (rows, cohs) in enumerate(zip(ref_items, ref_cohs)):
        if not rows:
            all_items.append([])
            all_cohs.append([])
            all_membri.append([])
            continue
        order = rng.permutation(len(rows))
        all_items.append([rows[j] for j in order])
        all_cohs.append([cohs[j] for j in order] if cohs else [])
        if ref_membri is not None and k < len(ref_membri):
            mb = list(ref_membri[k])
            all_membri.append([mb[j] for j in order if j < len(mb)])
        else:
            all_membri.append([])
    return all_items, all_cohs, all_membri


def _aggrega_valutazioni(
    nome: str,
    casi: Sequence[Caso],
    items_per_caso: Sequence[list[list[int]]],
    cohs_per_caso: Sequence[list[tuple[float, float]]],
    fasce: np.ndarray,
    si_age: np.ndarray,
    coll: np.ndarray | None,
    righe_cap: int,
    per_riga: int,
    posti: int,
    common_slots: Sequence[int] | None = None,
    indices: Sequence[int] | None = None,
    X_kw_norm: sp.csr_matrix | None = None,
    naming_per_caso: Sequence[dict[str, float] | None] | None = None,
    qualita_per_caso: Sequence[dict[str, float] | None] | None = None,
    metro_per_caso: Sequence[dict[str, float] | None] | None = None,
) -> tuple[EvalMetrics, list[dict[str, float]]]:
    """Valuta una serie di casi e restituisce (EvalMetrics, lista per-caso)."""
    sel = list(range(len(casi))) if indices is None else list(indices)
    pw = _precompute_pos_weights(righe_cap, per_riga)

    per_caso: list[dict[str, float]] = []
    per_caso_com: list[dict[str, float]] = []
    for idx in sel:
        c = casi[idx]
        gold = set(int(x) for x in c.oro)
        seeds = np.asarray(c.righe_semi, dtype=np.int64)
        res = valuta_utente_scaffali(
            items_per_caso[idx],
            cohs_per_caso[idx],
            seeds,
            gold,
            fasce,
            si_age,
            coll,
            max_righe=righe_cap,
            col_k=per_riga,
            max_slots=posti,
            pos_weights=pw,
            X_kw_norm=X_kw_norm,
        )
        per_caso.append(res)

        if common_slots is not None:
            res_com = valuta_utente_scaffali(
                items_per_caso[idx],
                cohs_per_caso[idx],
                seeds,
                gold,
                fasce,
                si_age,
                coll,
                max_righe=righe_cap,
                col_k=per_riga,
                max_slots=int(common_slots[idx]),
                pos_weights=pw,
                X_kw_norm=X_kw_norm,
            )
            per_caso_com.append(res_com)

    tot_hits = sum(r["hits_all"] for r in per_caso)
    tot_gold = sum(r["n_gold"] for r in per_caso)
    tot_hits_lt = sum(r["hits_lt"] for r in per_caso)
    tot_gold_lt = sum(r["n_gold_lt"] for r in per_caso)
    tot_head = sum(r["n_head"] for r in per_caso)
    tot_slots = sum(r["n_slots"] for r in per_caso)

    recall_320 = 100.0 * tot_hits / max(tot_gold, 1.0)
    recall_lt = 100.0 * tot_hits_lt / max(tot_gold_lt, 1.0)
    head_share = 100.0 * tot_head / max(tot_slots, 1.0)

    ndcg_2d = float(np.mean([r["ndcg_2d"] for r in per_caso])) if per_caso else 0.0
    efd_20 = float(np.mean([r["efd"] for r in per_caso])) if per_caso else 0.0
    pop_jsd = float(np.mean([r["pop_jsd"] for r in per_caso])) if per_caso else 0.0
    redundancy = 100.0 * (float(np.mean([r["redundancy"] for r in per_caso])) if per_caso else 0.0)
    active = [r for r in per_caso if r["n_shelves"] > 0]
    mean_cohesion = float(np.mean([r["cohesion"] for r in active])) if active else 0.0
    worst_pair_frac = 100.0 * (float(np.mean([r["bad_row"] for r in active])) if active else 0.0)
    ilsc_8 = float(np.mean([r["ilsc_8"] for r in active])) if active else 0.0
    n_shelves = float(np.mean([r["n_shelves"] for r in per_caso])) if per_caso else 0.0
    saga_vals = [r["saga_max"] for r in active]
    saga_max_p90 = float(np.percentile(saga_vals, 90)) if saga_vals else 0.0
    posti_medi = tot_slots / max(len(per_caso), 1)

    has_naming = False
    name_dup_rate = 0.0
    pct_kw = 0.0
    pct_tax = 0.0
    pct_fallback = 0.0
    if naming_per_caso is not None:
        active_nm = [
            (naming_per_caso[idx], len(items_per_caso[idx][:righe_cap]))
            for idx in sel
            if items_per_caso[idx] and naming_per_caso[idx] is not None
        ]
        if active_nm:
            has_naming = True
            name_dup_rate = 100.0 * float(np.mean([nm["has_dup_name"] for nm, _ in active_nm]))
            tot_sh_nm = sum(n_sh for _, n_sh in active_nm)
            if tot_sh_nm > 0:
                pct_kw = 100.0 * sum(nm["pct_kw"] * n_sh for nm, n_sh in active_nm) / tot_sh_nm
                pct_tax = 100.0 * sum(nm["pct_tax"] * n_sh for nm, n_sh in active_nm) / tot_sh_nm
                pct_fallback = 100.0 * sum(nm["pct_fallback"] * n_sh for nm, n_sh in active_nm) / tot_sh_nm

    if common_slots is not None and per_caso_com:
        com_hits = sum(r["hits_all"] for r in per_caso_com)
        com_slots = sum(r["n_slots"] for r in per_caso_com)
        recall_common = 100.0 * com_hits / max(tot_gold, 1.0)
        extra_posti = (tot_slots - com_slots) / max(len(per_caso), 1)
        extra_rec = recall_320 - recall_common
    else:
        recall_common = recall_320
        extra_posti = 0.0
        extra_rec = 0.0

    # --- cruscotto della qualita' delle righe: aggregato PER PROFILO, non per riga ---
    # `singleton_row_rate` e `named_cluster_rate` sono quote di RIGHE, quindi si pesano sul numero di
    # righe; `cluster_seed_coverage` e' una quota di SEMI e si media sul profilo (ogni profilo pesa
    # uguale: un profilo da 300 semi non deve decidere il numero da solo).
    singleton_row_rate = 0.0
    cluster_seed_coverage = 0.0
    mean_seeds_per_cluster = 0.0
    named_cluster_rate = 0.0
    has_qualita = False
    if qualita_per_caso is not None:
        q = [qualita_per_caso[idx] for idx in sel if qualita_per_caso[idx] is not None]
        if q:
            has_qualita = True
            n_righe_q = sum(float(x["n_righe"]) for x in q)
            n_cluster_q = sum(float(x["n_cluster"]) for x in q)
            # i valori per-caso sono GIA' percentuali (0-100): si pesano, non si riconvertono
            singleton_row_rate = (
                sum(float(x["singleton_row_rate"]) * float(x["n_righe"]) for x in q) / n_righe_q
                if n_righe_q > 0
                else 0.0
            )
            named_cluster_rate = (
                sum(float(x["named_cluster_rate"]) * float(x["n_cluster"]) for x in q) / n_cluster_q
                if n_cluster_q > 0
                else 0.0
            )
            cluster_seed_coverage = float(np.mean([x["cluster_seed_coverage"] for x in q]))
            con_cluster = [x["mean_seeds_per_cluster"] for x in q if x["n_cluster"] > 0]
            mean_seeds_per_cluster = float(np.mean(con_cluster)) if con_cluster else 0.0

    # --- metro: badP esatto (grafo) e catBadP (catalogo), aggregati sulle righe VALUTABILI ---
    badp_exact = 0.0
    badp_copertura = 0.0
    cat_badp = 0.0
    cat_copertura = 0.0
    has_metro = False
    if metro_per_caso is not None:
        mm = [metro_per_caso[idx] for idx in sel if metro_per_caso[idx] is not None]
        if mm:
            has_metro = True
            n_val = sum(float(x["n_valutabili"]) for x in mm)
            n_bad = sum(float(x["n_bad"]) for x in mm)
            n_righe_m = sum(float(x["n_righe"]) for x in mm)
            n_val_c = sum(float(x["n_valutabili_cat"]) for x in mm)
            n_bad_c = sum(float(x["n_bad_cat"]) for x in mm)
            badp_exact = 100.0 * n_bad / n_val if n_val > 0 else 0.0
            badp_copertura = 100.0 * n_val / n_righe_m if n_righe_m > 0 else 0.0
            cat_badp = 100.0 * n_bad_c / n_val_c if n_val_c > 0 else 0.0
            cat_copertura = 100.0 * n_val_c / n_righe_m if n_righe_m > 0 else 0.0

    return (
        EvalMetrics(
            configurazione=nome,
            recall_320=round(recall_320, 2),
            recall_longtail=round(recall_lt, 2),
            ndcg_2d=round(ndcg_2d, 4),
            efd_20=round(efd_20, 4),
            head_share=round(head_share, 1),
            pop_jsd=round(pop_jsd, 4),
            redundancy=round(redundancy, 1),
            mean_cohesion=round(mean_cohesion, 4),
            worst_pair_frac=round(worst_pair_frac, 1),
            n_shelves=round(n_shelves, 1),
            saga_max_p90=round(saga_max_p90, 1),
            recall_common=round(recall_common, 2),
            extra_posti=round(extra_posti, 1),
            extra_rec=round(extra_rec, 2),
            posti_medi=round(posti_medi, 0),
            ilsc_8=round(ilsc_8, 4),
            name_dup_rate=round(name_dup_rate, 1),
            pct_kw=round(pct_kw, 1),
            pct_tax=round(pct_tax, 1),
            pct_fallback=round(pct_fallback, 1),
            has_naming=has_naming,
            singleton_row_rate=round(singleton_row_rate, 1),
            cluster_seed_coverage=round(cluster_seed_coverage, 1),
            mean_seeds_per_cluster=round(mean_seeds_per_cluster, 1),
            named_cluster_rate=round(named_cluster_rate, 1),
            has_qualita=has_qualita,
            badp_exact=round(badp_exact, 1),
            badp_copertura=round(badp_copertura, 1),
            cat_badp=round(cat_badp, 1),
            cat_copertura=round(cat_copertura, 1),
            has_metro=has_metro,
        ),
        per_caso,
    )


def _stampa_tabella(titolo: str, righe: Sequence[EvalMetrics]) -> None:
    print(f"\n=== {titolo} ===", flush=True)
    hdr = (
        "%-30s | %6s | %17s | %6s | %6s | %6s | %5s | %6s | %5s | %5s | %5s | %5s | %5s | %8s | %5s | %4s | %5s | %6s | %5s | %5s | %5s"
        % (
            "configurazione",
            "rec320",
            "recCom(+exP/exRc)",
            "rec_lt",
            "ndcg2d",
            "efd_20",
            "testa",
            "popJSD",
            "ridon",
            "coes",
            "badP",
            "ilsc8",
            "dup%",
            "kw/tx/fb",
            "righe",
            "sg90",
            "sing%",
            "cov%/semi",
            "nom%",
            "catBP",
            "catCov",
        )
    )
    print(hdr, flush=True)
    print("-" * len(hdr), flush=True)
    for m in righe:
        dup_str = f"{m.name_dup_rate:4.1f}%" if m.has_naming else "  -  "
        split_str = (
            f"{m.pct_kw:2.0f}/{m.pct_tax:2.0f}/{m.pct_fallback:2.0f}"
            if m.has_naming
            else "   -    "
        )
        sing_str = f"{m.singleton_row_rate:4.1f}%" if m.has_qualita else "  -  "
        cov_str = (
            f"{m.cluster_seed_coverage:4.1f}%/{m.mean_seeds_per_cluster:3.1f}" if m.has_qualita else "     -      "
        )
        nom_str = f"{m.named_cluster_rate:4.1f}%" if m.has_qualita else "  -  "
        bp_str = f"{m.badp_exact:4.1f}%" if m.has_metro else "  -  "
        cat_str = f"{m.cat_badp:4.1f}%" if m.has_metro else "  -  "
        catcov_str = f"{m.cat_copertura:4.1f}%" if m.has_metro else "  -  "
        print(
            "%-30s | %5.2f%% | %5.2f%%(+%3.0f/%4.2f) | %5.2f%% | %6.4f | %6.4f | %4.1f%% | %6.4f | %4.1f%% | %5.3f | %5s | %5.3f | %5s | %8s | %5.1f | %4.0f | %5s | %9s | %5s | %5s | %5s"
            % (
                m.configurazione[:30],
                m.recall_320,
                m.recall_common,
                m.extra_posti,
                m.extra_rec,
                m.recall_longtail,
                m.ndcg_2d,
                m.efd_20,
                m.head_share,
                m.pop_jsd,
                m.redundancy,
                m.mean_cohesion,
                bp_str,
                m.ilsc_8,
                dup_str,
                split_str,
                m.n_shelves,
                m.saga_max_p90,
                sing_str,
                cov_str,
                nom_str,
                cat_str,
                catcov_str,
            ),
            flush=True,
        )
    print(
        "  badP = % di righe BAD sul test di permutazione esatto (coppie dei membri, livello 0,05); "
        "catBP = stessa regola sulla coerenza di CATALOGO; catCov = % righe con coppie di catalogo.",
        flush=True,
    )


def _esegui_sezione(
    titolo: str,
    eng: Engine,
    W,
    keys: list[str],
    row_of: dict[str, int],
    VOT: np.ndarray,
    is_tv: np.ndarray,
    fasce: np.ndarray,
    si_age: np.ndarray,
    COLL: np.ndarray | None,
    casi: Sequence[Caso],
    esclusi_per_caso: Sequence[list[int]] | None,
    griglia: Sequence[tuple],
    righe_cap: int,
    per_riga: int,
    posti: int,
    split_mode: str,
    X_kw_norm: sp.csr_matrix | None = None,
    watchlist_sim: bool = True,
    pool_popolari_by_med: Mapping[str, Sequence[str]] | None = None,
) -> dict:
    """Esegue griglia (+ wl-sim opzionale) + 3 controlli negativi + slice + bootstrap Dev/Test."""
    if split_mode == "dev":
        casi_run = [c for c in casi if c.split == "dev"]
        excl_run = (
            [esclusi_per_caso[i] for i, c in enumerate(casi) if c.split == "dev"]
            if esclusi_per_caso is not None
            else None
        )
    elif split_mode == "test":
        casi_run = [c for c in casi if c.split == "test"]
        excl_run = (
            [esclusi_per_caso[i] for i, c in enumerate(casi) if c.split == "test"]
            if esclusi_per_caso is not None
            else None
        )
    else:
        casi_run = list(casi)
        excl_run = list(esclusi_per_caso) if esclusi_per_caso is not None else None

    risultati_raw: list[dict[str, Any]] = []
    for cfg in griglia:
        items_u, cohs_u, sizes_u, namings_u, membri_u, qualita_u = _esegui_ricetta(
            eng,
            W,
            keys,
            row_of,
            casi_run,
            excl_run,
            cfg[0],
            cfg[1],
            cfg[2],
            cfg[3],
            cfg[4],
            righe_cap,
            per_riga,
        )
        risultati_raw.append(
            {
                "cfg": cfg,
                "items": items_u,
                "cohs": cohs_u,
                "sizes": sizes_u,
                "namings": namings_u,
                "membri": membri_u,
                "qualita": qualita_u,
                "metro": None,
            }
        )

    # Riferimento per controlli negativi e watchlist sim: ricetta di produzione
    ref_idx = len(risultati_raw) - 1
    for i, voce in enumerate(risultati_raw):
        cfg = voce["cfg"]
        if abs(cfg[0] - 0.50) < 1e-6 and cfg[4]:
            ref_idx = i
            break
    ref_voce = risultati_raw[ref_idx]
    ref_cfg = ref_voce["cfg"]
    ref_items = ref_voce["items"]
    ref_cohs = ref_voce["cohs"]
    ref_sizes = ref_voce["sizes"]
    ref_namings = ref_voce["namings"]

    wl_voce: dict[str, Any] | None = None
    if watchlist_sim:
        pools_pop = pool_popolari_by_med or _pool_popolari_per_medium(keys, VOT, is_tv, fasce)
        wl_items, wl_cohs, _, wl_namings, wl_membri, wl_qualita = _esegui_ricetta(
            eng,
            W,
            keys,
            row_of,
            casi_run,
            excl_run,
            ref_cfg[0],
            ref_cfg[1],
            ref_cfg[2],
            ref_cfg[3],
            ref_cfg[4],
            righe_cap,
            per_riga,
            simula_watchlist=True,
            pool_popolari_by_med=pools_pop,
        )
        wl_voce = {
            "nome": f"wl-sim ({ref_cfg[5][:19]})",
            "items": wl_items,
            "cohs": wl_cohs,
            "namings": wl_namings,
            "membri": wl_membri,
            "qualita": wl_qualita,
            "metro": None,
        }

    # Controlli negativi obbligatori
    pop_items, pop_cohs = _controllo_pop_only(VOT, is_tv, casi_run, excl_run, righe_cap, per_riga, posti)
    rand_items, rand_cohs, rand_membri = _controllo_rand_clust(
        eng,
        W,
        keys,
        row_of,
        casi_run,
        excl_run,
        ref_sizes,
        ref_cfg[0],
        ref_cfg[1],
        ref_cfg[2],
        ref_cfg[3],
        ref_cfg[4],
        per_riga,
    )
    shuf_items, shuf_cohs, shuf_membri = _controllo_shuffled_slots(ref_items, ref_cohs, ref_voce["membri"])

    # Budget dinamico: massimo comune dei posti effettivamente serviti tra le ricette confrontate
    n_casi = len(casi_run)
    recipe_items_lists = [voce["items"] for voce in risultati_raw]
    if wl_voce is not None:
        recipe_items_lists.append(wl_voce["items"])
    common_slots = []
    for i in range(n_casi):
        counts = [
            min(posti, sum(len(r[:per_riga]) for r in items_u[i][:righe_cap]))
            for items_u in recipe_items_lists
        ]
        common_slots.append(min(counts) if counts else 0)

    voci_da_valutare: list[dict[str, Any]] = [
        {
            "nome": voce["cfg"][5],
            "items": voce["items"],
            "cohs": voce["cohs"],
            "namings": voce["namings"],
            "membri": voce["membri"],
            "qualita": voce["qualita"],
            "metro": None,
        }
        for voce in risultati_raw
    ]
    if wl_voce is not None:
        voci_da_valutare.append(wl_voce)
    voci_da_valutare.extend(
        [
            {
                "nome": "POP-ONLY",
                "items": pop_items,
                "cohs": pop_cohs,
                "namings": None,
                "membri": None,
                "qualita": None,
                "metro": None,
            },
            {
                "nome": "RAND-CLUST",
                "items": rand_items,
                "cohs": rand_cohs,
                "namings": None,
                "membri": rand_membri,
                "qualita": None,
                "metro": None,
            },
            {
                "nome": "SHUFFLED-SLOTS",
                "items": shuf_items,
                "cohs": shuf_cohs,
                "namings": ref_namings,
                "membri": shuf_membri,
                "qualita": None,
                "metro": None,
            },
        ]
    )

    # ------------------------------------------------------------------------------------------
    # CRUSCOTTO + METRO (fase 1): i quattro indici di qualita' sono gia' per-caso; qui si aggiungono
    # i giudizi del METRO (`badP` a permutazione esatta e `catBadP` di catalogo) sui MEMBRI di ogni
    # riga. Il pool di riferimento e' costruito UNA volta per sezione, sulla stessa matrice che ha
    # deciso le righe (`CLUSTERING_METRICA` attiva), cosi' il metro misura la metrica giusta.
    # ------------------------------------------------------------------------------------------
    S_per_caso, pool_rif = _prepara_metro(casi_run, W)
    cat_per_caso, pool_cat = _prepara_metro_catalogo(casi_run)
    for voce in voci_da_valutare:
        if voce["membri"] is None:
            continue
        voce["metro"] = _giudizi_metro(voce["membri"], S_per_caso, cat_per_caso, pool_rif, pool_cat)

    metriche: list[EvalMetrics] = []
    per_caso_map: dict[str, list[dict[str, float]]] = {}
    for voce in voci_da_valutare:
        m, pc = _aggrega_valutazioni(
            voce["nome"],
            casi_run,
            voce["items"],
            voce["cohs"],
            fasce,
            si_age,
            COLL,
            righe_cap,
            per_riga,
            posti,
            common_slots=common_slots,
            X_kw_norm=X_kw_norm,
            naming_per_caso=voce["namings"],
            qualita_per_caso=voce["qualita"],
            metro_per_caso=voce["metro"],
        )
        metriche.append(m)
        per_caso_map[voce["nome"]] = pc

    _stampa_tabella(f"{titolo} (globale · {n_casi} casi)", metriche)

    # Scomposizione obbligatoria su 3 slice: film, serie, profilo corto (n_semi in [15, 35])
    slices_def = (
        ("film", [i for i, c in enumerate(casi_run) if c.med == "movie"]),
        ("serie", [i for i, c in enumerate(casi_run) if c.med == "series"]),
        ("profilo corto", [i for i, c in enumerate(casi_run) if 15 <= len(c.righe_semi) <= 35]),
    )
    slices_out: dict[str, list[dict[str, Any]]] = {}
    for slice_name, slice_idx in slices_def:
        if not slice_idx:
            print(f"\n=== {titolo} · slice {slice_name} (0 casi) ===", flush=True)
            slices_out[slice_name] = []
            continue
        slice_metrics: list[EvalMetrics] = []
        for voce in voci_da_valutare:
            m_sl, _ = _aggrega_valutazioni(
                voce["nome"],
                casi_run,
                voce["items"],
                voce["cohs"],
                fasce,
                si_age,
                COLL,
                righe_cap,
                per_riga,
                posti,
                common_slots=common_slots,
                indices=slice_idx,
                X_kw_norm=X_kw_norm,
                naming_per_caso=voce["namings"],
                qualita_per_caso=voce["qualita"],
                metro_per_caso=voce["metro"],
            )
            slice_metrics.append(m_sl)
        _stampa_tabella(f"{titolo} · slice {slice_name} ({len(slice_idx)} casi)", slice_metrics)
        slices_out[slice_name] = [asdict(m_sl) for m_sl in slice_metrics]

    # Split Dev/Test + paired_bootstrap_ci (IC 95%)
    ci_summary: dict[str, dict] = {}
    ref_name = ref_cfg[5]
    test_idx = [i for i, c in enumerate(casi_run) if c.split == "test"]
    dev_idx = [i for i, c in enumerate(casi_run) if c.split == "dev"]

    confronti = [voce["nome"] for voce in voci_da_valutare if voce["nome"] != ref_name]
    if split_mode == "all" and dev_idx and test_idx:
        for split_label, idx_list in (("DEV", dev_idx), ("TEST", test_idx)):
            ci_summary[split_label] = {}
            print(f"\n[{titolo} · {split_label} ({len(idx_list)} casi) · paired_bootstrap_ci vs '{ref_name}']", flush=True)
            for other_name in confronti:
                diffs = {}
                for k_met, scale in (
                    ("ndcg_2d", 1.0),
                    ("efd", 1.0),
                    ("recall_320", 100.0),
                    ("pop_jsd", 1.0),
                    ("ilsc_8", 1.0),
                ):
                    v_ref = np.array([per_caso_map[ref_name][i][k_met] * scale for i in idx_list], dtype=np.float64)
                    v_oth = np.array([per_caso_map[other_name][i][k_met] * scale for i in idx_list], dtype=np.float64)
                    mean_d, lo, hi = paired_bootstrap_ci(v_ref, v_oth)
                    diffs[k_met] = {"mean": round(mean_d, 4), "ci95": [round(lo, 4), round(hi, 4)]}
                ci_summary[split_label][other_name] = diffs
                print(
                    "  vs %-28s | d_ndcg2d %+.4f [%+.4f, %+.4f] | d_efd %+.4f [%+.4f, %+.4f] | d_ilsc8 %+.4f [%+.4f, %+.4f] | d_rec %+.2f%% [%+.2f, %+.2f]"
                    % (
                        other_name[:28],
                        diffs["ndcg_2d"]["mean"],
                        diffs["ndcg_2d"]["ci95"][0],
                        diffs["ndcg_2d"]["ci95"][1],
                        diffs["efd"]["mean"],
                        diffs["efd"]["ci95"][0],
                        diffs["efd"]["ci95"][1],
                        diffs["ilsc_8"]["mean"],
                        diffs["ilsc_8"]["ci95"][0],
                        diffs["ilsc_8"]["ci95"][1],
                        diffs["recall_320"]["mean"],
                        diffs["recall_320"]["ci95"][0],
                        diffs["recall_320"]["ci95"][1],
                    ),
                    flush=True,
                )

    return {
        "titolo": titolo,
        "n_casi": n_casi,
        "common_posti_medi": round(float(np.mean(common_slots)) if common_slots else 0.0, 1),
        "metriche": [asdict(m) for m in metriche],
        "slices": slices_out,
        "bootstrap_ci": ci_summary,
    }


def seleziona_5_profili_fissi(
    trakt_dir: str,
    keys: Sequence[str],
    row_of: Mapping[str, int],
    is_tv: np.ndarray,
    fasce: np.ndarray,
    real_profile_path: str | None = None,
) -> list[dict[str, Any]]:
    """Costruisce 5 profili fissi per il Blind A/B: profilo reale + 4 archetipi fissi da Trakt."""
    profili: list[dict[str, Any]] = []

    # 1. Profilo reale (payloads.json o fixture profilo_sintetico.json)
    rp_path = Path(real_profile_path or REAL_PROFILE_DEFAULT)
    semi_reali: list[dict[str, Any]] = []
    if rp_path.is_file():
        raw = json.loads(rp_path.read_text(encoding="utf-8"))
        if isinstance(raw, list):
            semi_reali = [dict(x) for x in raw]
        elif isinstance(raw, dict):
            if isinstance(raw.get("semi"), list):
                semi_reali = [dict(x) for x in raw["semi"]]
            elif isinstance(raw.get("film"), dict) and isinstance(raw["film"].get("semi"), list):
                seen_k: set[str] = set()
                for block in raw.values():
                    if isinstance(block, dict):
                        for s in block.get("semi", []):
                            sd = dict(s)
                            k = sd.get("key") or f"{'tv' if sd.get('medium') == 'series' else 'movie'}:{sd.get('tmdbId')}"
                            sd.setdefault("key", k)
                            if k not in seen_k:
                                seen_k.add(k)
                                semi_reali.append(sd)
    for s in semi_reali:
        if "key" not in s and "tmdbId" in s:
            pref = "tv" if s.get("medium") in ("tv", "series") else "movie"
            s["key"] = f"{pref}:{int(s['tmdbId'])}"
    profili.append(
        {
            "profilo_id": "profilo_reale",
            "descrizione": f"Profilo reale/fixture ({len(semi_reali)} semi)",
            "semi": semi_reali,
            "medium": None,
        }
    )

    # 2-5. 4 profili fissi dal campione Trakt (scansione deterministica ordinata per nome file)
    K.TK = Path(trakt_dir)
    files = sorted(glob.glob(str(K.TK / "show-*.json")))
    if not files:
        return profili

    candidati: list[dict[str, Any]] = []
    for f in files:
        utente = os.path.basename(f)[len("show-") : -len(".json")]
        _, righe, plays, _ = K.storia_trakt(utente, ordine="cronologico")
        if len(righe) < int(P.BANCO_MIN_TITOLI):
            continue
        idx_mov = [i for i in range(len(righe)) if not is_tv[righe[i]]]
        idx_ser = [i for i in range(len(righe)) if is_tv[righe[i]]]
        n_m, n_s = len(idx_mov), len(idx_ser)
        lt_m = float(np.mean([fasce[righe[i]] >= 1 for i in idx_mov])) if n_m else 0.0
        candidati.append(
            {
                "utente": utente,
                "righe": righe,
                "plays": plays,
                "idx_mov": idx_mov,
                "idx_ser": idx_ser,
                "n_m": n_m,
                "n_s": n_s,
                "lt_m": lt_m,
            }
        )

    usati: set[str] = set()

    def _semi_da(cand: dict[str, Any], idxs: Sequence[int]) -> list[dict[str, Any]]:
        return [
            {"key": keys[int(cand["righe"][i])], "plays": float(cand["plays"][i]), "tipo": "watched"}
            for i in idxs
        ]

    # Archetipo 1: Film bilanciato (40..120 film)
    c_film = next((c for c in candidati if 40 <= c["n_m"] <= 120), None) or (candidati[0] if candidati else None)
    if c_film is not None:
        usati.add(c_film["utente"])
        profili.append(
            {
                "profilo_id": f"trakt_film_{c_film['utente']}",
                "descrizione": f"Film bilanciato ({c_film['n_m']} film)",
                "semi": _semi_da(c_film, c_film["idx_mov"]),
                "medium": "movie",
            }
        )

    # Archetipo 2: Serie-heavy
    c_serie = next(
        (c for c in candidati if c["utente"] not in usati and c["n_s"] >= 35 and c["n_s"] >= c["n_m"]),
        None,
    ) or next((c for c in candidati if c["utente"] not in usati and c["n_s"] >= 20), None)
    if c_serie is not None:
        usati.add(c_serie["utente"])
        profili.append(
            {
                "profilo_id": f"trakt_serie_{c_serie['utente']}",
                "descrizione": f"Serie-heavy ({c_serie['n_s']} serie)",
                "semi": _semi_da(c_serie, c_serie["idx_ser"]),
                "medium": "series",
            }
        )

    # Archetipo 3: Cinefilo / nicchia (alta frazione mezzo+coda)
    pool_nicchia = [c for c in candidati if c["utente"] not in usati and c["n_m"] >= 40]
    c_nicchia = max(pool_nicchia, key=lambda c: c["lt_m"], default=None)
    if c_nicchia is not None:
        usati.add(c_nicchia["utente"])
        profili.append(
            {
                "profilo_id": f"trakt_nicchia_{c_nicchia['utente']}",
                "descrizione": f"Film nicchia ({c_nicchia['n_m']} film, {c_nicchia['lt_m']:.0%} mezzo+coda)",
                "semi": _semi_da(c_nicchia, c_nicchia["idx_mov"]),
                "medium": "movie",
            }
        )

    # Archetipo 4: Profilo corto da 22 titoli
    c_corto = next((c for c in candidati if c["utente"] not in usati and 20 <= c["n_m"] <= 35), None) or next(
        (c for c in candidati if c["utente"] not in usati and c["n_m"] >= 22), None
    )
    if c_corto is not None:
        usati.add(c_corto["utente"])
        idxs_22 = c_corto["idx_mov"][-22:]
        profili.append(
            {
                "profilo_id": f"trakt_corto22_{c_corto['utente']}",
                "descrizione": f"Profilo corto ({len(idxs_22)} film)",
                "semi": _semi_da(c_corto, idxs_22),
                "medium": "movie",
            }
        )

    # Archetipo 5: Anime-heavy (frazione alta di `is_tv`+animazione nei semi)
    _anime = K.metadati().get("ANIME")
    if _anime is not None:
        for _c in candidati:
            _idx = list(_c["idx_mov"]) + list(_c["idx_ser"])
            if _idx:
                _c["anime_frac"] = float(np.mean([bool(_anime[int(_c["righe"][i])]) for i in _idx]))
            else:
                _c["anime_frac"] = 0.0
    pool_anime = [c for c in candidati if c["utente"] not in usati and (c["n_m"] + c["n_s"]) >= 30]
    if pool_anime:
        c_an = max(pool_anime, key=lambda c: c.get("anime_frac", 0.0))
        if c_an.get("anime_frac", 0.0) >= 0.25:
            usati.add(c_an["utente"])
            profili.append({
                "profilo_id": f"trakt_anime_{c_an['utente']}",
                "descrizione": f"Anime-heavy ({c_an['anime_frac']:.0%} animazione, {c_an['n_m']} film / {c_an['n_s']} serie)",
                "semi": _semi_da(c_an, list(c_an["idx_mov"]) + list(c_an["idx_ser"])),
                "medium": None,
            })

    # Archetipo 6: Blockbuster / testa di distribuzione (bassa frazione mezzo+coda)
    pool_head = [c for c in candidati if c["utente"] not in usati and c["n_m"] >= 40]
    if pool_head:
        c_hd = min(pool_head, key=lambda c: c["lt_m"])
        usati.add(c_hd["utente"])
        profili.append({
            "profilo_id": f"trakt_blockbuster_{c_hd['utente']}",
            "descrizione": f"Blockbuster ({c_hd['n_m']} film, solo {c_hd['lt_m']:.0%} mezzo+coda)",
            "semi": _semi_da(c_hd, c_hd["idx_mov"]),
            "medium": "movie",
        })

    # Archetipo 7: Profilo misto (film e serie insieme, modo generale)
    pool_misti = [
        c for c in candidati
        if c["utente"] not in usati and c["n_m"] >= 25 and c["n_s"] >= 20
    ]
    if pool_misti:
        c_mx = max(pool_misti, key=lambda c: min(c["n_m"], c["n_s"]))
        usati.add(c_mx["utente"])
        profili.append({
            "profilo_id": f"trakt_misto_{c_mx['utente']}",
            "descrizione": f"Misto ({c_mx['n_m']} film + {c_mx['n_s']} serie, modo generale)",
            "semi": _semi_da(c_mx, list(c_mx["idx_mov"]) + list(c_mx["idx_ser"])),
            "medium": None,
        })

    # Archetipo 8: Profilo lungo (molti semi: stress del clustering)
    pool_lunghi = [c for c in candidati if c["utente"] not in usati and (c["n_m"] + c["n_s"]) >= 200]
    if pool_lunghi:
        c_lg = max(pool_lunghi, key=lambda c: c["n_m"] + c["n_s"])
        usati.add(c_lg["utente"])
        profili.append({
            "profilo_id": f"trakt_lungo_{c_lg['utente']}",
            "descrizione": f"Profilo lungo ({c_lg['n_m']} film + {c_lg['n_s']} serie)",
            "semi": _semi_da(c_lg, list(c_lg["idx_mov"]) + list(c_lg["idx_ser"])),
            "medium": None,
        })

    return profili


def _cronologia_profilo(prof: dict[str, Any], title_of: Mapping[str, str], years: Mapping[str, int]) -> str:
    """Blocco di contesto umano: cosa ha visto questo utente, per giudicare le righe servite.

    Mostra solo il PASSATO (i semi), mai il futuro su cui il banco misura: altrimenti chi giudica
    saprebbe quali titoli "deve" vedere e il confronto cieco non sarebbe piu' cieco.
    """
    semi = prof.get("semi", []) or []
    if not semi:
        return "_nessun seme disponibile per questo profilo_"
    chiavi = [str(x.get("key", "")) for x in semi]
    n_film = sum(1 for k in chiavi if k.startswith("movie:"))
    n_serie = len(chiavi) - n_film
    anni = [years.get(k, 0) for k in chiavi if years.get(k, 0)]
    ordina = sorted(semi, key=lambda x: -float(x.get("plays", 0.0) or 0.0))[:10]
    righe = [
        f"**Cronologia**: {len(semi)} semi ({n_film} film · {n_serie} serie)"
        + (f" · anni {min(anni)}–{max(anni)}" if anni else "")
        + f" · mediana anno {int(np.median(anni)) if anni else 'n/d'}",
        "",
        "| # | titolo | anno | plays |",
        "|---|---|---|---|",
    ]
    for i, x in enumerate(ordina, 1):
        k = str(x.get("key", ""))
        righe.append(
            f"| {i} | {title_of.get(k, k)} | {years.get(k, '')} | {float(x.get('plays', 0.0) or 0.0):.2f} |"
        )
    if anni:
        decenni = Counter((a // 10) * 10 for a in anni)
        dist = " · ".join(f"{d}s {100.0 * n / len(anni):.0f}%" for d, n in sorted(decenni.items()))
        righe += ["", f"**Distribuzione per decennio**: {dist}"]
    return "\n".join(righe)


def esegui_blind_ab_5_profili(
    eng: Engine,
    W,
    keys: Sequence[str],
    row_of: Mapping[str, int],
    is_tv: np.ndarray,
    fasce: np.ndarray,
    trakt_dir: str,
    ctrl_cfg: tuple,
    treat_cfg: tuple,
    righe_cap: int = RIGHE_DEFAULT,
    per_riga: int = PER_RIGA_DEFAULT,
    salt: str = "exp-2026-12-10",
    real_profile_path: str | None = None,
    out_path: str | None = None,
) -> tuple[str, dict[str, dict[str, str]]]:
    """Genera il report Markdown cieco A/B su 5 profili fissi e restituisce (markdown, chiavi)."""
    meta = K.metadati()
    tit_arr = meta.get("TIT")
    title_of: dict[str, str] = {}
    if tit_arr is not None:
        for idx, k in enumerate(keys):
            title_of[str(k)] = str(tit_arr[idx])

    profili = seleziona_5_profili_fissi(
        trakt_dir,
        keys=keys,
        row_of=row_of,
        is_tv=is_tv,
        fasce=fasce,
        real_profile_path=real_profile_path,
    )

    def _run_cfg(cfg: tuple, prof: dict[str, Any]):
        prev = _imposta_parametri(cfg[0], cfg[1], cfg[2], cfg[3], cfg[4])
        try:
            semi = prof["semi"]
            excl = [s["key"] for s in semi if "key" in s]
            return I.scaffali(
                eng,
                semi,
                n=righe_cap,
                medium=prof["medium"],
                W_aff=W,
                cap=per_riga,
                esclusi=excl,
                cand_cap=per_riga,
            )
        finally:
            _ripristina_parametri(prev)

    years_of: dict[str, int] = {}
    anno_arr = meta.get("ANNO")
    if anno_arr is not None:
        for k, r in row_of.items():
            years_of[str(k)] = int(anno_arr[int(r)])
    blocchi = [
        f"# Confronto cieco A/B ({len(profili)} profili fissi)",
        "",
        f"Salt permutazione: `{salt}` · Segna `A`, `B` o `=` su ciascun profilo prima di leggere la chiave.",
        "",
    ]
    # Assegnazione BILANCIATA: si ordinano i profili per hash del salt e si alterna A/B.
    # Cosi' il cieco e' garantito al 50% per qualunque salt, e resta imprevedibile senza il salt.
    ordine = sorted(
        range(len(profili)),
        key=lambda i: hashlib.sha256(
            f"{salt}|{profili[i]['profilo_id']}".encode("utf-8")
        ).hexdigest(),
    )
    swap_di = {profili[i]["profilo_id"]: (pos % 2 == 0) for pos, i in enumerate(ordine)}

    chiavi: dict[str, dict[str, str]] = {}
    for prof in profili:
        r_ctrl = _run_cfg(ctrl_cfg, prof)
        r_treat = _run_cfg(treat_cfg, prof)
        md_p, ch_p = genera_blind_ab(
            prof["profilo_id"],
            r_ctrl,
            r_treat,
            salt=salt,
            title_of=title_of,
            cronologia=_cronologia_profilo(prof, title_of, years_of),
            descrizione=str(prof.get("descrizione", "")),
            swap=swap_di[prof["profilo_id"]],
        )
        blocchi.append(md_p)
        chiavi[prof["profilo_id"]] = {**ch_p, "descrizione": prof["descrizione"]}

    md_completo = "\n".join(blocchi)
    if out_path:
        Path(out_path).write_text(md_completo, encoding="utf-8")
        print(f"\nscritto blind A/B ({len(profili)} profili): {out_path}", flush=True)
    else:
        print("\n" + md_completo, flush=True)

    print("\n=== CHIAVE DI SVELAMENTO BLIND A/B (stampata solo alla fine) ===", flush=True)
    print(f"attuale = {ctrl_cfg[5]} | nuovo = {treat_cfg[5]}", flush=True)
    for pid, info in chiavi.items():
        print(f"  {pid:28s} ({info['descrizione']}): A={info['A']} | B={info['B']}", flush=True)

    return md_completo, chiavi


def _seleziona_griglia(nome: str) -> tuple:
    if nome == "full":
        return GRIGLIA_COMPLETA
    if nome == "prod":
        return GRIGLIA_PROD
    return GRIGLIA_CORE


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Banco v2 degli scaffali YACA")
    parser.add_argument("--utenti", type=int, default=UTENTI_DEFAULT)
    parser.add_argument("--posti", type=int, default=POSTI_DEFAULT)
    parser.add_argument("--righe", type=int, default=RIGHE_DEFAULT)
    parser.add_argument("--per-riga", type=int, default=PER_RIGA_DEFAULT)
    parser.add_argument("--trakt-dir", default=TRAKT_DIR_DEFAULT)
    parser.add_argument("--griglia", choices=("core", "full", "prod"), default=os.environ.get("BENCH_GRIGLIA", "core"))
    parser.add_argument("--split", choices=("all", "dev", "test"), default=os.environ.get("BENCH_SPLIT", "all"))
    parser.add_argument("--no-short", action="store_true", help="Salta lo strato profilo corto (20-35 semi)")
    parser.add_argument("--no-watchlist-sim", action="store_true", help="Salta la variante watchlist simulata")
    parser.add_argument("--blind-ab", action="store_true", help="Genera confronto cieco A/B sui profili fissi")
    parser.add_argument("--blind-ab-only", action="store_true", help="Esegue solo il confronto cieco A/B sui 5 profili")
    parser.add_argument("--blind-ab-out", default=os.environ.get("BLIND_AB_OUT", ""), help="Percorso Markdown per blind A/B")
    parser.add_argument("--blind-ab-salt", default=os.environ.get("BLIND_AB_SALT", "exp-2026-12-10"))
    parser.add_argument("--real-profile", default=REAL_PROFILE_DEFAULT)
    parser.add_argument(
        "--metrica",
        default=os.environ.get("CLUSTERING_METRICA", ""),
        help="metrica di clustering da misurare: borsa|grafo|diffusione|ppr-rarita|antihub "
        "(default: CLUSTERING_METRICA dei parametri)",
    )
    parser.add_argument("--out", default=os.environ.get("BENCH_OUT", ""))
    args = parser.parse_args(argv)

    t0 = time.time()
    eng = Engine.carica_transizione(os.environ.get("YACA_TRANSIZIONE_PATH"))
    W = I.carica_matrice_affinita(os.environ.get("YACA_VICINI_PATH"))
    keys, row_of, n, is_tv = K.titoli()
    meta = K.metadati()
    VOT = np.asarray(meta["VOT"], dtype=np.float64)
    ANNO = np.asarray(meta["ANNO"], dtype=np.float64)
    COLL = meta.get("COLL")

    fasce = K.fasce(VOT)
    griglia = _seleziona_griglia(args.griglia)

    # LA METRICA SI SCEGLIE QUI. `CLUSTERING_METRICA` e' un attributo di modulo (non una variabile
    # letta da `_param`), quindi va scritto: senza questo il banco misurava sempre 'grafo' e le
    # configurazioni A/B della fase 2 non sarebbero confrontabili con la produzione.
    if args.metrica:
        P.CLUSTERING_METRICA = str(args.metrica)
    print(f"metrica di clustering in misura: {P.CLUSTERING_METRICA}", flush=True)

    if args.blind_ab_only:
        ctrl_cfg = griglia[0]
        treat_cfg = griglia[-1]
        esegui_blind_ab_5_profili(
            eng,
            W,
            keys,
            row_of,
            is_tv,
            fasce,
            args.trakt_dir,
            ctrl_cfg,
            treat_cfg,
            righe_cap=args.righe,
            per_riga=args.per_riga,
            salt=args.blind_ab_salt,
            real_profile_path=args.real_profile,
            out_path=args.blind_ab_out or None,
        )
        print(f"\ntotale {time.time() - t0:.0f}s", flush=True)
        return 0

    X_kw_norm = _carica_X_kw_norm()
    si_age = rarita_corretta_per_eta(VOT, ANNO, is_tv)
    pool_popolari_by_med = _pool_popolari_per_medium(keys, VOT, is_tv, fasce)
    casi = _casi(args.utenti * 2, args.trakt_dir)
    n_dev = sum(1 for c in casi if c.split == "dev")
    n_test = sum(1 for c in casi if c.split == "test")

    # PROVENANCE DEL TERRENO DI MISURA (step 1 del piano del Senior, 10/12/2026).
    # Senza questa terna si confrontano per sbaglio due fotografie diverse del dump TMDB: e' successo,
    # e ha invalidato i numeri presi prima della ricostruzione di `metadati-canone.npz`.
    import os as _os
    from graph import provenance as _PV
    from graph import parametri as _P2
    _tr = _os.environ.get("YACA_TRANSIZIONE_PATH", "")
    _md = str(__import__("pathlib").Path(_os.environ.get(
        "YACA_METADATI_PATH", "/app/services/graph/data/metadati-canone.npz")))
    def _sha16(path):
        try:
            return _PV.sha256_file(path)[:16]
        except Exception:
            return "assente"
    print(f"provenance: artefatto_sha={_sha16(_tr)} · metadati_sha={_sha16(_md)} · ricetta_sha={_P2.impronta()}",
          flush=True)

    print(
        f"canone {n} · casi {len(casi)} (dev {n_dev} / test {n_test}) · cap {args.posti} "
        f"({args.righe} righe x {args.per_riga}) · griglia={args.griglia} · split={args.split} · "
        f"kw_tfidf={'ok' if X_kw_norm is not None else 'assente'} · "
        f"preparato in {time.time() - t0:.1f}s",
        flush=True,
    )

    watchlist_sim = not args.no_watchlist_sim
    report = {
        "full": _esegui_sezione(
            "PROFILO COMPLETO (70/30)",
            eng,
            W,
            keys,
            row_of,
            VOT,
            is_tv,
            fasce,
            si_age,
            COLL,
            casi,
            None,
            griglia,
            args.righe,
            args.per_riga,
            args.posti,
            args.split,
            X_kw_norm=X_kw_norm,
            watchlist_sim=watchlist_sim,
            pool_popolari_by_med=pool_popolari_by_med,
        )
    }

    if not args.no_short:
        casi_corti = _profilo_corto_casi(casi)
        esclusi_completi = [c.righe_semi for c in casi]
        report["short"] = _esegui_sezione(
            "PROFILO CORTO (ultimi 20-35 semi, oro intatto)",
            eng,
            W,
            keys,
            row_of,
            VOT,
            is_tv,
            fasce,
            si_age,
            COLL,
            casi_corti,
            esclusi_completi,
            griglia,
            args.righe,
            args.per_riga,
            args.posti,
            args.split,
            X_kw_norm=X_kw_norm,
            watchlist_sim=watchlist_sim,
            pool_popolari_by_med=pool_popolari_by_med,
        )

    if args.blind_ab or args.blind_ab_out:
        _, chiavi_ab = esegui_blind_ab_5_profili(
            eng,
            W,
            keys,
            row_of,
            is_tv,
            fasce,
            args.trakt_dir,
            griglia[0],
            griglia[-1],
            righe_cap=args.righe,
            per_riga=args.per_riga,
            salt=args.blind_ab_salt,
            real_profile_path=args.real_profile,
            out_path=args.blind_ab_out or None,
        )
        report["blind_ab_chiavi"] = chiavi_ab

    if args.out:
        Path(args.out).write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(f"\nscritto {args.out}", flush=True)

    print(f"\ntotale {time.time() - t0:.0f}s", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
