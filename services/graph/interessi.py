"""interessi.py — Servizio di clustering degli interessi e generazione scaffali per profilo.

PERCHÉ ESISTE.
Le raccomandazioni piatte o le partizioni monolitiche non riflettono la varietà dei consumi
di un utente. Questo modulo implementa il clustering tramite Correlation Clustering (Ticket 03):
1. Matrice di affinità: similarità coseno sulle borse top-100 vicini nel grafo non potato (`W_aff`);
2. Correlation Clustering ibrido (`theta = 0.14`): componenti connesse di `G+ = {S_ij >= theta}`,
   MILP esatto (`scipy.optimize.milp`) su componenti `<= 16`, greedy + local search 1-nodo sopra,
   con guardia anti-diametro `_enforce_min_pair(0.02)` (sostituisce `micro_clustering`, `macro_merge`,
   `bisect_cluster`, `unnameable rule` e `calcola_adaptive_floor`);
3. Staple-diet split (valvola > 25 semi): ri-partizione ricorsiva via Correlation Clustering con
   `theta' = theta + 0.05` sulla stessa matrice `S`;
4. Guardia di ammissione: per `|C| = 2` coesione >= 0.16; per `|C| >= 3` >= 0.14; cluster 100%
   `library` >= 0.22;
5. Medium: separazione rigorosa film/serie per scaffale (Policy P2);
6. Budget greedy per copertura, cap anti-monopolio (`_diversifica_titoli`), naming tassonomico
   a 36 voci con fallback «Perché hai visto <2-3 semi>» e `catalog_id` stabile.
"""
from __future__ import annotations

import json
import math
import os
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Sequence

import numpy as np
import scipy.sparse as sp
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse.csgraph import connected_components

from graph import camminata as _cam
from graph import canon as K
from graph import parametri as _P
from graph import provenance as _PV
from graph.runtime import Engine
from graph.tassonomia import (
    TASSONOMIA_36,
    TaxonomyEntry,
    assegna_etichetta_cluster,
    reset_cache_tassonomia,
    valuta_cluster,
)


# ==============================================================================
# COSTANTI DI QUALITY-GATING E SOGLIE PROFILO
# ==============================================================================

# Soglia minima di qualità (ratio tra top-1 controparte e top-1 primario) per ammettere
# una riga di controparte dell'altro medium (GAP 4).
# Adottata deliberatamente permissiva (tau = 2.5%): blocca solo ciò che è chiaramente
# slegato (es. «Classici d'autore -> The Confession Tapes / American Gigolo» a 2.01%),
# preservando associazioni valide cross-medium come Marvel -> Peacemaker (4.34%),
# animazione -> Dragons (18.12%), horror -> Ash vs Evil Dead (25.98%).
# Costo misurato di un eventuale inasprimento futuro:
#   - a tau = 3.0%: 89 righe totali (invariato rispetto a 2.5% sui 10 profili)
#   - a tau = 4.5%: si perde Cinecomic -> Peacemaker su warnok (scende a 15 righe su warnok, 88 tot)
#   - a tau = 5.0%: si perde Cinecomic -> Peacemaker (88 righe tot)
#   - a tau = 10.0%: si scende a 85 righe tot
#   - a tau = 20.0%: si scende a 80 righe tot (perdita controparti horror/crime)
TAU_CONTROPARTE: float = 0.025  # 2.5% permissiva
MAX_SCAFFALI_SERVITI: int = 24  # tetto di righe per profilo (era 16)


# ==============================================================================
# CAP ANTI-MONOPOLIO (Ticket 04), riportati nel percorso SERVITO
# ==============================================================================

def _param(nome: str, default):
    """Legge un iperparametro a runtime, distinguendo «assente» da «zero».

    L'idioma `getattr(P, nome, default) or default` sembra innocuo e non lo è: con `or`, uno `0`
    diventa il default, quindi la leva per SPEGNERE una funzione non esiste. È il difetto che ha
    falsato la prima misura di questa passata (la passata residua non si spegneva e le due corse
    sembravano identiche). Qui `None` = assente; qualunque altro valore, zero compreso, si rispetta.
    """
    v = getattr(_P, nome, None)
    return default if v is None else v


def cap_saga_attivo() -> bool:
    """Il cap per saga vale se il parametro e' > 0 (0 o None lo spengono: la leva per misurare)."""
    return int(getattr(_P, "DIVERSITA_SAGA_MAX", 0) or 0) > 0


def cap_regista_attivo() -> bool:
    """Il cap per regista vale se il parametro e' > 0."""
    return int(getattr(_P, "DIVERSITA_REGISTA_MAX", 0) or 0) > 0


def _norm_titolo(t: object) -> str:
    """Titolo normalizzato per confrontare omonimi/remake ("Lolita (1962)" == "Lolita")."""
    x = re.sub(r"[^\w\s]", "", str(t or "").casefold())
    return re.sub(r"\s+", " ", x).strip()


def _diversifica_titoli(
    engine: Engine,
    titoli: list[dict],
    cap: int,
    titoli_semi_esclusi: tuple[str, ...] = (),
    titoli_testo: object = None,
) -> list[dict]:
    """Applica i cap anti-saga/anti-regista ai primi `DIVERSITA_SLOT_MAX` slot di una riga.

    PERCHÉ ESISTE. `DIVERSITA_SAGA_MAX=1` e `DIVERSITA_REGISTA_MAX=2` erano dichiarati in
    `parametri.py` e consumati solo da `motore.py`, archiviato con la V10: nel percorso V46
    servito i cap erano **dichiarati e inerti**. Il risultato si vedeva: sette Harry Potter di
    fila in una riga reale, e sul banco (100 utenti) il p90 dei titoli della stessa saga nei
    primi 20 era 4 con massimo 7.

    La selezione è greedy sull'ordine della camminata (che è già quello servito): si scorrono i
    candidati, si scarta chi viola un cap, si riempie fino a `cap`. Oltre `DIVERSITA_SLOT_MAX`
    slot nessun cap: la coda di una riga non è una vetrina.

    Se l'artefatto non espone `COLL`/`DIR` (metadati vecchi) la funzione restituisce l'ingresso
    **identico**: la degradazione è dichiarata e non silenziosa (la dichiara `canon.metadati`).

    Args:
        engine: Engine con `row_of` per tradurre le chiavi in righe del canone.
        titoli: lista di dict con `key`, nell'ordine della camminata.
        cap: lunghezza massima della riga servita.

    Returns:
        Lista di al più `cap` titoli, cap rispettati nei primi slot.
    """
    saga_max = int(getattr(_P, "DIVERSITA_SAGA_MAX", 0) or 0)
    regista_max = int(getattr(_P, "DIVERSITA_REGISTA_MAX", 0) or 0)
    slot_max = int(getattr(_P, "DIVERSITA_SLOT_MAX", 0) or 0)
    slot_max = slot_max or 20
    if not titoli:
        return []

    # ------------------------------------------------------------------------------------------
    # DEDUPLICA RIGIDA (difetti visibili trovati dal Blind A/B del 10/12/2026, E21).
    # Tre guardie, tutte a costo zero e valide anche senza `COLL`/`DIR`:
    #   (a) la stessa `key` non può comparire due volte nella riga;
    #   (b) due titoli con lo STESSO NOME NORMALIZZATO non possono stare entrambi nei primi
    #       `slot_max` slot (Lolita 1962 e Lolita 1997 hanno `tmdbId` diversi e passavano il
    #       filtro delle chiavi: a occhio sono un doppione);
    #   (c) il titolo di un seme della riga non può comparire tra i titoli serviti: il PPR da un
    #       seme ritorna il seme stesso o il suo gemello omonimo/remake (Cashback 2004 -> 2006),
    #       che buca l'esclusione per `key`.
    # ------------------------------------------------------------------------------------------
    def _testo(r: int) -> str:
        if titoli_testo is not None and 0 <= r < len(titoli_testo):
            return str(titoli_testo[r])
        return ""

    titoli_norm_semi = {t for t in (_norm_titolo(x) for x in titoli_semi_esclusi) if t}
    seen_keys: set[str] = set()
    seen_titles: set[str] = set()
    candidati: list[dict] = []
    rimandati_omonimi: list[dict] = []
    for titolo in titoli:
        k = str(titolo.get("key") or "")
        if k and k in seen_keys:
            continue
        r_i = engine.row_of.get(k) if k else None
        t_norm = _norm_titolo(_testo(int(r_i))) if r_i is not None else ""
        if t_norm and t_norm in titoli_norm_semi:
            continue                      # (c) e' il seme della riga (o un suo omonimo)
        if t_norm and t_norm in seen_titles and len(candidati) < slot_max:
            rimandati_omonimi.append(titolo)   # (b) omonimo in testa: rimandato in coda
            continue
        if k:
            seen_keys.add(k)
        if t_norm and len(candidati) < slot_max:
            seen_titles.add(t_norm)
        candidati.append(titolo)
    titoli = candidati + rimandati_omonimi
    del rimandati_omonimi

    if (saga_max <= 0 and regista_max <= 0) or slot_max <= 0 or not titoli:
        return titoli[:int(cap)] if len(titoli) > int(cap) else titoli

    meta = K.metadati()
    coll = meta.get("COLL")
    dir_ = meta.get("DIR")
    if coll is None and dir_ is None:
        return titoli[:int(cap)] if len(titoli) > int(cap) else titoli

    def riga(titolo: dict) -> int | None:
        chiave = titolo.get("key")
        if not chiave:
            return None
        r = engine.row_of.get(str(chiave))
        return int(r) if r is not None and 0 <= int(r) < engine.n else None

    per_saga: Counter[int] = Counter()
    per_regista: Counter[int] = Counter()
    scelti: list[dict] = []
    rimandati: list[dict] = []

    for titolo in titoli:
        if len(scelti) >= int(cap):
            break
        r = riga(titolo)
        dentro_testa = len(scelti) < slot_max
        if not dentro_testa or r is None:
            scelti.append(titolo)
            continue
        c = int(coll[r]) if coll is not None else 0
        d = int(dir_[r]) if dir_ is not None else 0
        if c > 0 and saga_max > 0 and per_saga[c] >= saga_max:
            rimandati.append(titolo)
            continue
        if d > 0 and regista_max > 0 and per_regista[d] >= regista_max:
            rimandati.append(titolo)
            continue
        scelti.append(titolo)
        if c > 0:
            per_saga[c] += 1
        if d > 0:
            per_regista[d] += 1

    # Se il cap ha lasciato dei buchi e ci sono titoli rimandati, si riempie con quelli
    # (l'ordine della camminata resta: nessun titolo inventato, nessuno spostato in testa).
    chiavi_scelte = {str(t.get("key") or "") for t in scelti}
    for titolo in rimandati:
        if len(scelti) >= int(cap):
            break
        k = str(titolo.get("key") or "")
        if k and k in chiavi_scelte:
            continue
        scelti.append(titolo)
    return scelti

# Soglia sotto la quale l'intero profilo ha meno semi del floor di scaffali (n=8).
# In questi profili ultra-corti (GAP 3, es. carverclan con 7 semi o test con singolo seme),
# un cluster con 1+ semi omogenei per medium può essere servito come riga, purché ogni membro
# e ogni candidato raccomandato sia rigorosamente di quel medium.
TINY_PROFILE_FLOOR: int = 8

# Soglia minima di membri per considerare uno scaffale «Anime» (Task 1 & 2).
# Misurata sulla distribuzione empirica dei 10 profili Trakt: a 70%, 80%, 90% flippano
# esattamente gli stessi 4 scaffali serie e 4 scaffali film (tutti >= 95.7% anime).
# La soglia 80% garantisce che cluster misti (es. animazione per adulti al 5.3% o
# ipotetici scaffali ibridi al 50-60%) non vengano mai classificati anime.
ANIME_SHELF_THRESHOLD: float = 0.80


# ==============================================================================
# MODELLO DATI DELLO SCAFFALE
# ==============================================================================

@dataclass
class Shelf:
    """Rappresentazione di uno scaffale personale di interesse qualificato."""
    catalog_id: str
    nome: str
    nome_fonte: str  # "keyword" | "tassonomia" | "perche_hai_visto"
    confidenza: float
    medium: str  # "movie" | "series"
    semi_rappresentativi: list[dict[str, Any]]
    semi_membri: list[dict[str, Any]]
    titoli: list[dict[str, Any]] = field(default_factory=list)
    nome_display: str | None = None
    slot_position: int = 0
    anime: bool = False
    min_eta: float = 0.0
    r_comb: float = 0.0
    consistenza: float = 0.0
    size: int = 0
    matched_entry: str | None = None
    seeds_indices: list[int] = field(default_factory=list, repr=False)
    top10_cands: set[str] = field(default_factory=set, repr=False)
    top20_keys: tuple[str, ...] = field(default_factory=tuple, repr=False)
    dom_coll: int | None = field(default=None, repr=False)
    is_miniriga: bool = field(default=False, repr=False)
    solo_watchlist: bool = False
    _other_indices: list[int] = field(default_factory=list, repr=False)
    _ratio: float = field(default=0.0, repr=False)

    def __post_init__(self) -> None:
        if self.nome_display is None:
            self.nome_display = self.nome

    def attach_titoli(self, titoli: list[dict[str, Any]]) -> Shelf:
        """Attacca la lista dei titoli raccomandati restituiti dalla camminata."""
        self.titoli = list(titoli)
        return self


# ==============================================================================
# LAZY LOADING ARTEFATTI E METADATI AUSILIARI
# ==============================================================================

_MATRICE_AFFINITA_CACHE: sp.csr_matrix | None = None
_TMDB_EXTRA_INFO_CACHE: dict[str, dict[str, Any]] | None = None
_TFIDF_KW_CACHE: tuple[list[str], sp.csr_matrix] | None = None
_TFIDF_KW_PATH: tuple[str, str] | None = None

NOISE_KEYWORDS: frozenset[str] = frozenset({"duringcreditsstinger", "aftercreditsstinger"})

# Le fonti di nome che valgono da "etichetta": `keyword` (Regola 1 del ticket 07) e `tassonomia`
# (Regola 2). Il resto e' il fallback «Perché hai visto». Serve in QUATTRO punti che decidono
# topologia e selezione: senza, una riga nominata dalla Regola 1 finiva nel ramo del fallback,
# veniva bisecata se aveva piu' di 12 semi e non entrava nemmeno fra i candidati -> non servita.
FONTI_NOMINATE: tuple[str, ...] = ("tassonomia", "keyword", "saga")


def carica_matrice_affinita(path: str | Path | None = None) -> sp.csr_matrix:
    """Carica lazily l'artefatto compatto precalcolato dei top-100 vicini non potati (7.6M archi, ~62 MB RAM).

    PERCHÉ È FONDAMENTALE (TASK MEMORIA DOCKER 512 MiB):
    In precedenza, questo metodo caricava il triangolo grezzo V45 non potato da 37,2M archi
    (`v45-triangolo.npz`, allora chiamato `bolle-eterogeneo-V45-p1.0-triangolo.npz`) e materializzava a runtime la matrice simmetrica da
    74,4M archi, generando un picco RSS di 1.007,6 MB che portava all'OOM istantaneo nel container
    di produzione vincolato a `mem_limit: 512m` (docker-compose.yml:74).
    
    CONCETTO CHIAVE:
    Per calcolare l'affinità iniziale dei semi di un profilo (~500 titoli al massimo), non serve
    mai l'intera matrice da 74M archi: per ciascun seme servono esclusivamente i suoi top-100 vicini.
    L'artefatto precalcolato `services/graph/data/v46-vicini100/vicini-top100.npz` contiene esattamente
    queste liste per ciascuna delle 76.497 righe del canone (shape 76497x76497, nnz ~7,65M).
    Caricandolo, il picco RSS del clustering scende da 1.007,6 MB a ~307 MB (misurato su warnok e pepsipex),
    rientrando stabilmente entro la soglia di sicurezza di 400 MB e lasciando ampio margine nel container.

    REGOLA CRITICA (INVARIANTE ARCHITETTURALE):
    È SEVERAMENTE VIETATO reintrodurre o caricare `v45-triangolo.npz` nel percorso di clustering.
    Questo metodo solleva ValueError esplicito se viene passato il percorso del triangolo.
    """
    if path is not None:
        p_str = str(path).replace("\\", "/")
        # Il vecchio nome resta nella guardia: se un server non aggiornato ha ancora il file
        # chiamato cosi', il divieto deve valere lo stesso. Un rinominamento che allenta la
        # guardia e' peggio di nessun rinominamento.
        if "v45-triangolo.npz" in p_str or "bolle-eterogeneo-V45-p1.0-triangolo.npz" in p_str:
            raise ValueError(
                "VIOLAZIONE ARCHITETTURALE: È severamente vietato caricare 'v45-triangolo.npz' "
                "nel clustering. Genera un picco RSS di 1.007,6 MB violando il vincolo mem_limit: 512m "
                "del container. Usare esclusivamente l'artefatto compatto precalcolato dei top-100 vicini "
                "('services/graph/data/v46-vicini100/vicini-top100.npz')."
            )
        cand_p = Path(path)
    else:
        global _MATRICE_AFFINITA_CACHE
        if _MATRICE_AFFINITA_CACHE is not None:
            return _MATRICE_AFFINITA_CACHE
        cartella = Path(__file__).resolve().parent / "data" / "v46-vicini100"
        cand_p = cartella / "vicini-top100.npz"
        if not cand_p.is_file():
            files = sorted(cartella.glob("*.npz")) if cartella.is_dir() else []
            if files:
                cand_p = files[0]
            else:
                raise FileNotFoundError(
                    "Artefatto vicini mancante: vicini-top100.npz. "
                    "Rigenerare con: PYTHONPATH=services python -m graph.runtime.prepara --target vicini"
                )

    if not cand_p.is_file():
        raise FileNotFoundError(
            "Artefatto vicini mancante: vicini-top100.npz. "
            "Rigenerare con: PYTHONPATH=services python -m graph.runtime.prepara --target vicini"
        )

    W, prov = _PV.leggi(cand_p)
    if W.shape[0] != 76497:
        raise ValueError(f"Dimensione canone errata per vicini: atteso 76497, trovato {W.shape[0]}")

    # Verifica che la matrice sia effettivamente un vicinato top-100 (degree <= 100 per riga)
    diffs = np.diff(W.indptr)
    if (diffs > 100).any():
        raise ValueError(
            f"Artefatto {cand_p} non rispetta il vincolo top-100 vicini: "
            f"massimo grado per riga trovato = {int(diffs.max())}"
        )

    _MATRICE_AFFINITA_CACHE = W
    return W


def _carica_tmdb_extra() -> dict[str, dict[str, Any]]:
    """Lingua originale e paese di produzione per titolo: prova per le voci geografiche del naming.

    TRE BUG CHIUSI QUI (13/12/2026):
    1. Il percorso era `Path(".cache/tmdb")`, cioe' **relativo alla cartella corrente**: sul
       portatile c'era, nel container di produzione no. Le stesse righe avevano percio' nomi
       diversi in locale e in produzione, e in produzione «Cinema indiano», «Thriller coreano»,
       «Dramma coreano» e «Commedia romantica asiatica» non potevano vincere **per costruzione**.
    2. Il paese si leggeva con `p_list[0].get("iso_3166_1")`, ma nei Parquet TMDB
       `production_countries` e' una lista di **codici** (`["GB","US"]`): l'accesso sollevava
       AttributeError dentro un `except` muto e il paese restava sempre `None`. Nessuna voce
       geografica ha mai avuto la sua prova.
    3. L'assenza della prova non lasciava traccia. Ora si dichiara una volta sola.

    Ordine di lettura:
      1. `graph/data/tmdb-lingue.json` — l'artefatto del modulo prodotto da
         `upstream/estrai-lingue-paesi.py`: e' l'unico che esiste anche nel container;
      2. `.cache/tmdb/*.parquet` — i Parquet grezzi, con percorso assoluto (chi rigenera l'artefatto);
      3. niente: si prosegue senza la prova geografica, e lo si dice.
    """
    global _TMDB_EXTRA_INFO_CACHE
    if _TMDB_EXTRA_INFO_CACHE is not None:
        return _TMDB_EXTRA_INFO_CACHE

    extra_info: dict[str, dict[str, Any]] = {}

    # 1. l'artefatto del modulo
    sidecar = K.DATA / "tmdb-lingue.json"
    if sidecar.is_file():
        try:
            grezzo = json.loads(sidecar.read_text(encoding="utf-8"))
            for chiave, coppia in grezzo.items():
                lingua, paese = (list(coppia) + [None, None])[:2]
                extra_info[str(chiave)] = {"orig_lang": lingua, "orig_country": paese}
        except Exception as exc:
            print(f"[Naming] tmdb-lingue.json illeggibile ({exc}): si prosegue senza", flush=True)

    # 2. i Parquet grezzi (percorso assoluto, non relativo alla CWD)
    if not extra_info:
        tmdb_dir = K.ROOT / ".cache" / "tmdb"
        if tmdb_dir.is_dir():
            for fn, tipo, id_col in [
                ("movies.parquet", "movie", "id"),
                ("tv.parquet", "tv", "id"),
                ("anime-extra-movies.parquet", "movie", "id"),
                ("anime-extra-tv.parquet", "tv", "id"),
            ]:
                p = tmdb_dir / fn
                if not p.is_file():
                    continue
                try:
                    import pandas as pd
                    df = pd.read_parquet(p, columns=[id_col, "original_language", "production_countries"])
                    for row in df.itertuples(index=False):
                        rd = row._asdict()
                        k_item = f"{tipo}:{int(rd[id_col])}"
                        extra_info[k_item] = {
                            "orig_lang": rd.get("original_language"),
                            "orig_country": _primo_paese(rd.get("production_countries")),
                        }
                except Exception as exc:
                    print(f"[Naming] {fn} illeggibile ({exc}): si prosegue senza", flush=True)

    if not extra_info:
        print(
            "[Naming] nessuna prova lingua/paese (manca graph/data/tmdb-lingue.json e .cache/tmdb): "
            "le voci tassonomiche geografiche non possono vincere. Si rigenera con "
            "`py -3 services/graph/upstream/estrai-lingue-paesi.py`.",
            flush=True,
        )

    _TMDB_EXTRA_INFO_CACHE = extra_info
    return extra_info


def _primo_paese(valore: Any) -> str | None:
    """Il primo paese di produzione, sia lista di codici (`["GB","US"]`) sia lista di oggetti."""
    if valore is None:
        return None
    try:
        lista = json.loads(valore) if isinstance(valore, str) else valore
    except Exception:
        return None
    if not isinstance(lista, (list, tuple)) or not lista:
        return None
    primo = lista[0]
    if isinstance(primo, dict):
        return primo.get("iso_3166_1") or primo.get("code")
    return str(primo) or None


def percorso_kw_tfidf(dir_path: str | Path | None = None) -> tuple[Path, Path]:
    """Risolve i percorsi di (vocab.json, tfidf.npz) per la tassonomia.

    Ordine di risoluzione:
      1. Parametro esplicito dir_path o variabile d'ambiente KW_TFIDF_DIR;
      2. Cartella canonica: services/graph/data/kw-tfidf/ (vocab.json, tfidf.npz);
      3. Se il canonico manca: un avviso nei log, e la tassonomia resta senza parole chiave.
    """
    env_dir = dir_path or os.environ.get("KW_TFIDF_DIR")
    if env_dir:
        d = Path(env_dir)
        v = d / "vocab.json" if (d / "vocab.json").exists() else d / "05-vocab.json"
        t = d / "tfidf.npz" if (d / "tfidf.npz").exists() else d / "05-tfidf.npz"
        return v, t

    # 2. Percorso canonico in services/graph/data/kw-tfidf
    d_canon = K.DATA / "kw-tfidf"
    v_canon = d_canon / "vocab.json"
    t_canon = d_canon / "tfidf.npz"
    if v_canon.is_file() and t_canon.is_file():
        return v_canon, t_canon

    # Niente ripiego sui prototipi di `services/graph_dense`: quel percorso esiste ancora,
    # quindi il ripiego non falliva mai in modo visibile — serviva artefatti diversi dai
    # canonici senza dirlo. Se i canonici mancano lo si dichiara, e si prosegue senza.
    if not (v_canon.is_file() and t_canon.is_file()):
        import logging
        logging.getLogger(__name__).warning(
            "kw-tfidf canonico assente in %s: la tassonomia resta senza parole chiave", d_canon
        )
    return v_canon, t_canon


def reset_cache_tfidf_keywords() -> None:
    """Reset della cache in memoria per i test."""
    global _TFIDF_KW_CACHE, _TFIDF_KW_PATH
    _TFIDF_KW_CACHE = None
    _TFIDF_KW_PATH = None
    reset_cache_tassonomia()


def _carica_tfidf_keywords(dir_path: str | Path | None = None) -> tuple[list[str], sp.csr_matrix] | None:
    """Carica lazily il vocabolario e la matrice TF-IDF delle keyword se presenti."""
    global _TFIDF_KW_CACHE, _TFIDF_KW_PATH
    vocab_p, tfidf_p = percorso_kw_tfidf(dir_path)
    cur_key = (str(vocab_p), str(tfidf_p))
    if _TFIDF_KW_CACHE is not None and _TFIDF_KW_PATH == cur_key:
        return _TFIDF_KW_CACHE

    if vocab_p.is_file() and tfidf_p.is_file():
        try:
            with open(vocab_p, encoding="utf-8") as f:
                V = json.load(f)
            kw_items = [(t.split(":", 1)[1], c) for t, c in V.items() if t.startswith("kw:")]
            kw_names = [x[0] for x in kw_items]
            kw_cols = [x[1] for x in kw_items]
            X = sp.load_npz(tfidf_p).tocsr()
            X_kw = X[:, kw_cols].tocsr()
            _TFIDF_KW_CACHE = (kw_names, X_kw)
            _TFIDF_KW_PATH = cur_key
            return _TFIDF_KW_CACHE
        except Exception:
            pass

    return None


# ==============================================================================
# FUNZIONI CORE PER AFFINITÀ E CORRELATION CLUSTERING (Ticket 03)
# ==============================================================================
# Rimossi in Ticket 03: `calcola_adaptive_floor`, `micro_clustering`, `macro_merge`,
# `bisect_cluster` e la `unnameable rule` (> 12 semi).


def jaccard(s1: set, s2: set) -> float:
    """Coefficiente di Jaccard tra due insiemi di chiavi."""
    if not s1 and not s2:
        return 1.0
    u = len(s1 | s2)
    return len(s1 & s2) / float(u) if u > 0 else 0.0


def _top20_keys(titoli: Sequence[dict[str, Any]]) -> tuple[str, ...]:
    """Estrae le chiavi dei primi 20 titoli (gia' passati da `_diversifica_titoli`)."""
    return tuple(str(t["key"]) for t in titoli[:20] if t.get("key"))


def rbo_top(a: Sequence[str], b: Sequence[str], p: float = 0.85) -> float:
    """Rank-Biased Overlap deterministico troncato sulle liste ordinate di testa (Ticket 08 / §B.6)."""
    if not a or not b:
        return 0.0
    k = min(len(a), len(b))
    seen_a: set[str] = set()
    seen_b: set[str] = set()
    overlap = 0
    acc = 0.0
    norm = 0.0
    w = 1.0
    for d in range(1, k + 1):
        ia, ib = a[d - 1], b[d - 1]
        if ia == ib:
            overlap += 1
        else:
            if ia in seen_b:
                overlap += 1
            if ib in seen_a:
                overlap += 1
        seen_a.add(ia)
        seen_b.add(ib)
        acc += w * (overlap / d)
        norm += w
        w *= p
    return float(acc / norm) if norm > 0 else 0.0


def _attribuisci_accorpamento(host: Shelf, guest: Shelf) -> None:
    """Accorpamento di sola attribuzione (peso 0 nel restart, §C.11): non modifica `host.titoli`."""
    if not hasattr(host, "_core_seeds_indices"):
        host._core_seeds_indices = list(host.seeds_indices)
    seen_seeds = set(host.seeds_indices)
    for idx in guest.seeds_indices:
        if idx not in seen_seeds:
            host.seeds_indices.append(idx)
            seen_seeds.add(idx)

    seen_members = {
        (m.get("tmdbId"), m.get("medium"))
        for m in host.semi_membri
    }
    for m in guest.semi_membri:
        key_m = (m.get("tmdbId"), m.get("medium"))
        if key_m not in seen_members:
            host.semi_membri.append(dict(m))
            seen_members.add(key_m)

    if host.semi_membri:
        host.size = len(host.semi_membri)
    elif host.seeds_indices:
        host.size = len(host.seeds_indices)


def accorpa_righe_rbo(
    shelves: Sequence[Shelf],
    rbo_soglia: float | None = None,
    rbo_p: float | None = None,
    seed_weights: np.ndarray | None = None,
) -> list[Shelf]:
    """Merge post-PPR di sola attribuzione in un solo round senza transitivita' (Ticket 08 / §C.11-C.12).

    Le coppie dello stesso medium con `RBO >= rbo_soglia` vengono ordinate per RBO decrescente;
    la riga minore viene attribuita alla maggiore (titoli, top20_keys e consistenza della riga
    ospite restano invariati) ed entrambe le righe coinvolte diventano `locked` per quel round.
    """
    n_sh = len(shelves)
    if n_sh < 2:
        return list(shelves)

    soglia = float(_param("ACCORPA_RBO_FUSIONE", 0.40)) if rbo_soglia is None else float(rbo_soglia)
    p = float(_param("ACCORPA_RBO_P", 0.85)) if rbo_p is None else float(rbo_p)

    def _top_keys_di(sh: Shelf) -> tuple[str, ...]:
        if sh.top20_keys:
            return sh.top20_keys
        if sh.titoli:
            return _top20_keys(sh.titoli)
        return tuple(sorted(sh.top10_cands))

    def _forza_riga(sh: Shelf, idx_pos: int) -> tuple[float, int, float, int]:
        if seed_weights is not None and sh.seeds_indices:
            w = sum(float(seed_weights[s]) for s in sh.seeds_indices if 0 <= s < len(seed_weights))
        else:
            w = float(getattr(sh, "weighted_support", sh.size))
        return (w, int(sh.size), float(sh.consistenza), -idx_pos)

    top_keys = [_top_keys_di(sh) for sh in shelves]
    pairs: list[tuple[float, int, int]] = []
    for i in range(n_sh):
        for j in range(i + 1, n_sh):
            if shelves[i].medium != shelves[j].medium:
                continue
            val = rbo_top(top_keys[i], top_keys[j], p=p)
            if val >= soglia:
                pairs.append((val, i, j))

    pairs.sort(key=lambda item: (-item[0], item[1], item[2]))
    locked: set[int] = set()
    merged_away: set[int] = set()

    for _, i, j in pairs:
        if i in locked or j in locked:
            continue
        if _forza_riga(shelves[i], i) >= _forza_riga(shelves[j], j):
            host_idx, guest_idx = i, j
        else:
            host_idx, guest_idx = j, i
        _attribuisci_accorpamento(shelves[host_idx], shelves[guest_idx])
        locked.add(i)
        locked.add(j)
        merged_away.add(guest_idx)

    return [sh for idx, sh in enumerate(shelves) if idx not in merged_away]


@dataclass
class CandidateShelf:
    """Rappresentazione compatta di uno scaffale candidato per la selezione submodulare (Ticket 05 / §B.6)."""
    idx: int
    seed_ids: tuple[int, ...]
    cohesion: float
    medium: str
    label: str | None
    dom_coll: int | None
    top_items: tuple[str, ...]
    is_singleton_loved: bool = False
    has_strong_signal: bool = False
    min_eta_days: float = 365.0


def _select_shelves_greedy_impl(
    candidates: Sequence[CandidateShelf],
    seed_weights: np.ndarray,
    budget: int = 16,
    lambda_q: float | None = None,
    lambda_ov: float | None = None,
    q_alpha: float | None = None,
    q_beta: float | None = None,
    hard_overlap: float | None = None,
    min_marginal_gain: float | None = None,
    rbo_p: float | None = None,
) -> tuple[list[int], bool]:
    """Selezione greedy submodulare con vincoli rigidi e budget dinamico (§B.6-B.7)."""
    m_cands = len(candidates)
    if m_cands == 0 or budget <= 0:
        return [], False

    lam_q = float(_param("SELEZIONE_LAMBDA_Q", 0.35)) if lambda_q is None else float(lambda_q)
    lam_ov = float(_param("SELEZIONE_LAMBDA_OV", 0.60)) if lambda_ov is None else float(lambda_ov)
    alpha = float(_param("SELEZIONE_Q_ALPHA", 0.70)) if q_alpha is None else float(q_alpha)
    beta = float(_param("SELEZIONE_Q_BETA", 0.25)) if q_beta is None else float(q_beta)
    rbo_hard = float(_param("ACCORPA_RBO_HARD", 0.45)) if hard_overlap is None else float(hard_overlap)
    tau_stop = float(_param("SELEZIONE_TAU_STOP", 0.04)) if min_marginal_gain is None else float(min_marginal_gain)
    p_rbo = float(_param("ACCORPA_RBO_P", 0.85)) if rbo_p is None else float(rbo_p)

    used_seed_ids = {s for c in candidates for s in c.seed_ids}
    w_tot = float(sum(float(seed_weights[s]) for s in used_seed_ids if 0 <= s < len(seed_weights))) or 1.0

    selected: list[int] = []
    selected_set: set[int] = set()
    covered: set[int] = set()
    used_labels: set[str] = set()
    used_colls: set[int] = set()
    stopped_by_tau = False

    while len(selected) < budget:
        best_r = -1
        best_gain = -1e9
        for r, cand in enumerate(candidates):
            if r in selected_set:
                continue
            if cand.label and cand.label in used_labels:
                continue
            if cand.dom_coll is not None and cand.dom_coll > 0 and cand.dom_coll in used_colls:
                continue

            ovs = [rbo_top(cand.top_items, candidates[s_r].top_items, p=p_rbo) for s_r in selected]
            if any(v >= rbo_hard for v in ovs):
                continue

            new_cov = sum(
                float(seed_weights[s])
                for s in cand.seed_ids
                if s not in covered and 0 <= s < len(seed_weights)
            ) / w_tot
            q_r = (max(0.0, float(cand.cohesion)) ** alpha) * (1.0 + beta if cand.has_strong_signal else 1.0)
            ov_pen = sum(ovs)
            gain = new_cov + lam_q * q_r - lam_ov * ov_pen
            if gain > best_gain + 1e-12:
                best_gain = gain
                best_r = r

        if best_r < 0:
            break
        if selected and best_gain < tau_stop:
            stopped_by_tau = True
            break

        selected.append(best_r)
        selected_set.add(best_r)
        cand_best = candidates[best_r]
        covered.update(cand_best.seed_ids)
        if cand_best.label:
            used_labels.add(cand_best.label)
        if cand_best.dom_coll is not None and cand_best.dom_coll > 0:
            used_colls.add(cand_best.dom_coll)

    return selected, stopped_by_tau


def select_shelves_greedy(
    candidates: Sequence[CandidateShelf],
    seed_weights: np.ndarray,
    budget: int = 16,
    lambda_q: float | None = None,
    lambda_ov: float | None = None,
    q_alpha: float | None = None,
    q_beta: float | None = None,
    hard_overlap: float | None = None,
    min_marginal_gain: float | None = None,
    rbo_p: float | None = None,
) -> list[int]:
    """Selezione greedy submodulare con stopping su guadagno marginale (Ticket 05 / §B.6-B.7)."""
    selected, _ = _select_shelves_greedy_impl(
        candidates=candidates,
        seed_weights=seed_weights,
        budget=budget,
        lambda_q=lambda_q,
        lambda_ov=lambda_ov,
        q_alpha=q_alpha,
        q_beta=q_beta,
        hard_overlap=hard_overlap,
        min_marginal_gain=min_marginal_gain,
        rbo_p=rbo_p,
    )
    return selected


def _peso_non_watchlist_scaffale(
    sh: Shelf,
    seed_weights: np.ndarray,
    spec_validi: Sequence[Any],
) -> float:
    """Somma dei pesi dei semi non-watchlist (`loved` > `liked` > `watched`) nello scaffale."""
    core_seeds = getattr(sh, "_core_seeds_indices", sh.seeds_indices)
    w_sig = 0.0
    for idx in core_seeds:
        if 0 <= idx < len(seed_weights):
            spec = spec_validi[idx] if idx < len(spec_validi) else None
            if not _seme_solo_library(spec):
                w_sig += float(seed_weights[idx])
    return w_sig


def _scaffale_solo_watchlist(sh: Shelf, spec_validi: Sequence[Any]) -> bool:
    """True se tutti i semi propri dello scaffale sono esclusivamente `library`."""
    core_seeds = getattr(sh, "_core_seeds_indices", sh.seeds_indices)
    if not core_seeds:
        return bool(getattr(sh, "solo_watchlist", False))
    specs = [spec_validi[idx] for idx in core_seeds if 0 <= idx < len(spec_validi)]
    if not specs:
        return bool(getattr(sh, "solo_watchlist", False))
    return all(_seme_solo_library(sp_item) for sp_item in specs)


def _cap_righe_watchlist(n_non_lib: int, max_abs: int, max_quota: float) -> int:
    """Calcola il tetto massimo di righe 100% library dato il numero di righe da cronologia."""
    if max_abs <= 0 or max_quota <= 0.0:
        return 0
    if n_non_lib <= 0 or max_quota >= 1.0:
        return max_abs
    rel = int(math.floor(n_non_lib * max_quota / (1.0 - max_quota) + 1e-9))
    if n_non_lib == 1:
        rel = max(1, rel)
    return min(max_abs, rel)


def _applica_tetto_righe_watchlist(
    shelves: Sequence[Shelf],
    spec_validi: Sequence[Any],
) -> list[Shelf]:
    """Applica il tetto assoluto (WATCHLIST_RIGHE_MAX) e relativo (<= 40%) alle righe 100% library."""
    if not shelves:
        return []
    max_abs = int(_param("WATCHLIST_RIGHE_MAX", 3))
    max_quota = float(_param("WATCHLIST_QUOTA_RIGHE_MAX", 0.40))
    flags = [_scaffale_solo_watchlist(sh, spec_validi) for sh in shelves]
    n_lib = sum(1 for f in flags if f)
    if n_lib == 0:
        return list(shelves)
    n_non_lib = len(shelves) - n_lib
    cap_lib = _cap_righe_watchlist(n_non_lib, max_abs, max_quota)
    if n_lib <= cap_lib:
        return list(shelves)

    kept: list[Shelf] = []
    lib_kept = 0
    for sh, is_lib in zip(shelves, flags):
        if is_lib:
            if lib_kept < cap_lib:
                kept.append(sh)
                lib_kept += 1
        else:
            kept.append(sh)
    return kept


def _utilita_intrinseca_scaffale(
    sh: Shelf,
    seed_weights: np.ndarray,
    spec_validi: Sequence[Any],
    max_w_sig: float,
) -> float:
    """U(r) = (0.40*W_sig_norm + 0.30*coesione + 0.20*exp(-min_eta/45)) / 0.90.

    IL NOME NON ENTRA PIU' NEL PUNTEGGIO (decisione del proprietario, 13/12/2026). Prima
    c'era un `+0.10*1[nominata]`, e in piu' le righe si ordinavano in due blocchi separati
    (`nominate` prima, `senza nome` dopo): una riga con un nome vero scavalcava una riga piu'
    forte e piu' recente. L'ordine lo decide il punteggio — forza del segnale, coesione,
    recenza — non l'etichetta. I tre pesi dichiarati (0,40/0,30/0,20) sono rinormalizzati a
    somma 1 dopo la rimozione del quarto termine, cosi' il confronto con il termine di
    ridondanza di `ordina_scaffali_mmr` (`MMR_GAMMA`) resta quello di prima.
    """
    w_sig = _peso_non_watchlist_scaffale(sh, seed_weights, spec_validi)
    w_sig_norm = (w_sig / max_w_sig) if max_w_sig > 0.0 else 0.0
    coh = max(0.0, min(1.0, float(sh.consistenza)))

    eta = float(sh.min_eta)
    if math.isnan(eta) or math.isinf(eta):
        recency = 0.0
    else:
        recency = math.exp(-max(0.0, eta) / 45.0)

    u_val = (0.40 * w_sig_norm + 0.30 * coh + 0.20 * recency) / 0.90
    if _scaffale_solo_watchlist(sh, spec_validi):
        u_val *= float(_param("WATCHLIST_RANGO_MOLTIPLICATORE", 0.75))
    return u_val


def ordina_scaffali_mmr(
    shelves: Sequence[Shelf],
    utilities: dict[int, float],
    gamma_mmr: float | None = None,
    rbo_p: float | None = None,
    window: int = 2,
) -> list[Shelf]:
    """Ordinamento sequenziale degli slot con Utility-MMR rispetto agli ultimi 2 slot piazzati (§B.8)."""
    if len(shelves) <= 1:
        return list(shelves)

    gamma = float(_param("MMR_GAMMA", 0.30)) if gamma_mmr is None else float(gamma_mmr)
    p_rbo = float(_param("ACCORPA_RBO_P", 0.85)) if rbo_p is None else float(rbo_p)

    placed: list[Shelf] = []
    remaining = list(shelves)

    while remaining:
        recent = placed[-window:] if (placed and window > 0) else []
        best_idx = 0
        best_key: tuple[float, float, float, int] | None = None
        for idx, sh in enumerate(remaining):
            u_val = float(utilities.get(id(sh), 0.0))
            if recent:
                top_sh = sh.top20_keys or _top20_keys(sh.titoli)
                max_rbo = max(
                    rbo_top(top_sh, prev.top20_keys or _top20_keys(prev.titoli), p=p_rbo)
                    for prev in recent
                )
            else:
                max_rbo = 0.0
            mmr_score = u_val - gamma * max_rbo
            eta_tie = -float(sh.min_eta) if not (math.isnan(sh.min_eta) or math.isinf(sh.min_eta)) else -1e18
            cand_key = (round(mmr_score, 12), round(u_val, 12), eta_tie, int(sh.size))
            if best_key is None or cand_key > best_key:
                best_key = cand_key
                best_idx = idx
        placed.append(remaining.pop(best_idx))

    return placed


def calcola_sim_affinity(righe: np.ndarray, W: sp.csr_matrix) -> np.ndarray:
    """Step 1: Calcola la matrice di affinità coseno sulle borse top-100 vicini non potati."""
    n = len(righe)
    if n < 2:
        return np.eye(n, dtype=np.float32)

    n_canon = W.shape[0]
    rows_list: list[np.ndarray] = []
    cols_list: list[np.ndarray] = []
    data_list: list[np.ndarray] = []

    for i, r in enumerate(righe):
        s, e = W.indptr[r], W.indptr[r + 1]
        c_r = W.indices[s:e]
        v_r = W.data[s:e]
        if len(c_r) <= 100:
            top_cols = c_r
            top_vals = v_r
        else:
            top_idx = np.argpartition(-v_r, 100)[:100]
            top_cols = c_r[top_idx]
            top_vals = v_r[top_idx]

        k_len = len(top_cols)
        if k_len > 0:
            rows_list.append(np.full(k_len, i, dtype=np.int32))
            cols_list.append(top_cols.astype(np.int32, copy=False))
            data_list.append(top_vals.astype(np.float32, copy=False))

    if rows_list:
        rows_arr = np.concatenate(rows_list)
        cols_arr = np.concatenate(cols_list)
        data_arr = np.concatenate(data_list)
    else:
        rows_arr = np.empty(0, dtype=np.int32)
        cols_arr = np.empty(0, dtype=np.int32)
        data_arr = np.empty(0, dtype=np.float32)

    B = sp.csr_matrix((data_arr, (rows_arr, cols_arr)), shape=(n, n_canon), dtype=np.float32)
    norms = np.array(np.sqrt(B.multiply(B).sum(axis=1))).ravel()
    norms[norms == 0] = 1.0
    B_norm = sp.diags(1.0 / norms) @ B
    S = (B_norm @ B_norm.T).toarray()
    np.fill_diagonal(S, 1.0)
    return np.clip(S, 0.0, 1.0)


_ULTIMA_S: np.ndarray | None = None


def calcola_sim_grafo(righe: np.ndarray, W: sp.csr_matrix, pct: float = 99.0) -> np.ndarray:
    """Similarità fra semi presa **direttamente dagli archi del grafo**, non dalle borse di vicini.

    PERCHÉ ESISTE. `calcola_sim_affinity` confronta le borse dei 100 vicini: misura "avete lo stesso
    pubblico?", non "siete legati?". Su un grafo piatto (il 1° vicino pesa il 3,6% della riga) due film
    della stessa saga escono a 0,18 — appena sopra θ=0,14 — e il Correlation Clustering, che ottimizza
    globalmente, sacrifica quel margine di +0,04 per guadagnare altrove. Due Avatar finiscono in due
    righe. Qui invece si usano i pesi veri: la coppia sta a 3,77 su un massimo di riga di 3,77.

    Gli archi sono direzionati dalla potatura top-100, quindi si simmetrizza con il massimo, poi si
    riporta su [0,1] dividendo per il 99° percentile delle coppie (una scala assoluta non esiste: i pesi
    del grafo sono illimitati). Il taglio è quindi relativo ai legami più forti del profilo.
    """
    n = len(righe)
    if n < 2:
        return np.eye(max(n, 1), dtype=np.float32)
    sub = W[righe][:, righe]
    S = sub.maximum(sub.T).toarray().astype(np.float32)
    np.fill_diagonal(S, 0.0)
    pos = S[S > 0]
    scala = float(np.percentile(pos, pct)) if pos.size else 1.0
    scala = max(scala, 1e-9)
    S = np.clip(S / scala, 0.0, 1.0)
    np.fill_diagonal(S, 1.0)
    return S


def calcola_sim_diffusione(righe: np.ndarray, W: sp.csr_matrix) -> np.ndarray:
    """Similarità fra semi a **due passi** nel grafo: coseno fra i vicinati espansi.

    PERCHÉ ESISTE. L'arco diretto della top-100 è troppo sparso per i profili eclettici: sui 41 semi
    reali di un utente, **64 coppie su 820** hanno un arco (7,8%). Due titoli senza arco diretto
    possono pero' essere legati da un percorso comune (totoro -> ghibli -> la citta' incantata). Qui
    si propaga un passo e si confrontano i vicinati espansi:

        H = W_norm[seeds] @ W_norm          (n x N, due passi)
        S = coseno fra le righe di H        (n x n)

    Cosi' la similarità non chiede "siete vicini diretti?" ma "avete gli stessi vicini?", che è la
    domanda giusta per un grafo costruito su chi-guarda-cosa. Funziona meglio sui profili piccoli
    proprio perché non dipende dal numero di archi diretti.
    """
    n = len(righe)
    if n < 2:
        return np.eye(max(n, 1), dtype=np.float32)
    somme = np.asarray(W.sum(axis=1)).ravel()
    somme[somme <= 0] = 1.0
    Wn = sp.diags(1.0 / somme) @ W
    Wn = Wn.tocsr().astype(np.float32)
    H = (Wn[righe] @ Wn).tocsr()
    norme = np.sqrt(np.asarray(H.multiply(H).sum(axis=1)).ravel())
    norme[norme <= 0] = 1.0
    Hn = sp.diags(1.0 / norme) @ H
    S = (Hn @ Hn.T).toarray().astype(np.float32)
    np.fill_diagonal(S, 1.0)
    return np.clip(S, 0.0, 1.0)


def calcola_sim_catalogo(righe: np.ndarray) -> np.ndarray | None:
    """Similarità fra semi dal **catalogo** (keyword TMDB), indipendente dal grafo.

    PERCHÉ ESISTE. Il proprietario ha guardato i semi isolati dal clustering e li ha raggruppati a occhio
    in trenta secondi — isekai, anime dark anni '90, sitcom, crime, fantasy live-action — usando **genere,
    epoca e formato**, cioe' informazione che il grafo non contiene. `S` guarda solo le co-visualizzazioni
    fra i semi: un profilo eclettico si sfalda perche' chi guarda Totoro non guarda Oppenheimer, non perche'
    i titoli non abbiano un genere.

    Questa similarita' usa la matrice TF-IDF delle keyword (la stessa del naming) e serve SOLO come rete di
    soccorso per i semi che il clustering lascia isolati: non tocca le righe gia' decise.
    """
    car = _carica_tfidf_keywords()
    if car is None:
        return None
    _, X_kw = car
    n = len(righe)
    if n < 2:
        return None
    sub = X_kw[np.asarray(righe, dtype=np.int64)]
    norme = np.sqrt(np.asarray(sub.multiply(sub).sum(axis=1)).ravel())
    norme[norme <= 0] = 1.0
    sub = sp.diags(1.0 / norme) @ sub
    S = (sub @ sub.T).toarray().astype(np.float32)
    np.fill_diagonal(S, 0.0)
    return np.clip(S, 0.0, 1.0)


def calcola_sim_ppr_rarita(
    righe: np.ndarray,
    W: sp.csr_matrix,
    passi: int | None = None,
    damping: float | None = None,
) -> np.ndarray:
    """Similarita' PPR + RARITA' (approccio A): propaga la massa e pesa i nodi di nicchia.

    PERCHE' ESISTE (difetto misurato della diffusione). `calcola_sim_diffusione` fa due passi sulla
    trasposta stocastica e confronta i vicinati espansi: trova i semi affini senza arco diretto, ma
    pesa allo stesso modo un hub mainstream (un titolo che mezzo canone ha visto) e un titolo di
    nicchia. Con gli hub nella media, due semi qualunque condividono un vicino popolare e la
    similarita' sale per tutti: e' la ragione per cui la diffusione da sola univa Oppenheimer e
    Totoro (badP 51,8%, E29).

    COME.
      1. Transizione stocastica per riga `P = D^-1 W` (chi ha visto cosa, normalizzato);
      2. propagazione con restart sui semi, troncata a `passi` passi (default 2, il costo cresce
         come nnz^passi): `V = (1-d) R + d R P + d^2 (1-d) R P^2` con `d = CLUSTERING_PPR_DAMPING`;
      3. PESO DI RARITA' per colonna: `r_j = log1p(N / (1 + in_degree_j))`, normalizzato a media 1.
         Un hub visto da 20.000 titoli pesa `log1p(3,8) ~ 1,6`, una nicchia da 3 titoli `log1p(19.000)
         ~ 9,9`: la massa che passa dagli hub vale sei volte meno. E' l'IDF applicato alla massa,
         non al vocabolario;
      4. coseno fra i vettori pesati (righe L2).

    COSTO. `R` ha n non-zeri, `R P` ~ 100n, `R P^2` ~ 10^4 n: su n = 200 semi sono ~2M valori, e il
    coseno finale e' n x n. Misurato sul profilo reale: < 50 ms.
    """
    n = len(righe)
    if n < 2:
        return np.eye(max(n, 1), dtype=np.float32)
    k_passi = int(_param("CLUSTERING_PPR_PASSI", 2)) if passi is None else int(passi)
    d = float(_param("CLUSTERING_PPR_DAMPING", 0.85)) if damping is None else float(damping)
    k_passi = max(1, min(k_passi, 3))
    k_top = int(_param("CLUSTERING_PPR_TOP", 200))

    n_nodi = int(W.shape[0])
    somme = np.asarray(W.sum(axis=1)).ravel()
    somme[somme <= 0] = 1.0
    inv_somme = (1.0 / somme).astype(np.float32)

    def _passo(X: sp.spmatrix) -> sp.csr_matrix:
        """`X @ P` con `P = D^-1 W`, SENZA costruire P: (X D^-1) @ W.

        Costruire P costa quanto scalare tutti i 7,6M non-zeri del grafo (misurato: 90-140 ms su
        un profilo da 47 semi), mentre `X` ha migliaia di non-zeri. La scalatura per colonna e'
        fatta sui soli non-zeri di X (`X.data *= inv_somme[X.col]`): `X.multiply(riga_densa)` la
        faceva scipy materializzando una matrice densa 47 x 76.497 (altri ~40 ms per passo).
        """
        coo = X.tocoo()
        nuovo = sp.csr_matrix(
            (
                (coo.data * inv_somme[coo.col]).astype(np.float32),
                (coo.row.astype(np.int32), coo.col.astype(np.int32)),
            ),
            shape=X.shape,
        )
        return (nuovo @ W).tocsr().astype(np.float32)

    righe_arr = np.asarray(righe, dtype=np.int64)
    # R: restart one-hot sui semi (n x N)
    R = sp.csr_matrix(
        (np.ones(n, dtype=np.float32), (np.arange(n), righe_arr)), shape=(n, n_nodi), dtype=np.float32
    )
    # PROPAGAZIONE PURA: il termine di restart NON entra nel confronto. Il seme non dice niente su
    # se stesso (la massa di restart e' un picco sulla propria colonna) e lasciarla dentro il coseno
    # inflazionava il denominatore di ogni coppia: misurato, la similarita' massima del profilo reale
    # era 0,138 con il restart dentro e nessuna coppia arrivava a theta = 0,14.
    V = sp.csr_matrix((n, n_nodi), dtype=np.float32)
    corrente = R
    peso = d * (1.0 - d)
    for _ in range(k_passi):
        corrente = _passo(corrente)
        V = V + (peso * corrente)
        peso *= d
    if V.nnz:
        # togli la colonna del seme da se stesso (restart residuo del primo passo)
        propria = np.asarray(V[np.arange(n), righe_arr]).ravel()
        if np.any(propria):
            V = V - sp.csr_matrix(
                (propria.astype(np.float32), (np.arange(n), righe_arr)), shape=(n, n_nodi)
            )
            V.eliminate_zeros()

    # RARITA': in-degree sul grafo binario (quanti titoli hanno questo come vicino), dalla cache
    _massimo, in_deg = _statistiche_grafo(W)
    rarita = np.log1p(float(n_nodi) / (1.0 + in_deg))
    media = float(rarita.mean()) if rarita.size else 1.0
    rarita = rarita / (media if media > 0 else 1.0)
    Vr = sp.csr_matrix(V.multiply(rarita[None, :].astype(np.float32)).tocsr())

    # IMPRONTA: si tengono i `k_top` nodi di massa MAGGIORE per seme. Senza questo taglio il
    # coseno e' fra vettori sparsi su ~10^4 nodi (la coda di due passi) e vale 0,02-0,05 per tutti:
    # misurato sul profilo reale, senza impronta la metrica lasciava 41 semi su 47 orfani. Non e'
    # un parametro di comodo: e' la stessa idea della borsa dei 100 vicini, applicata alla massa
    # invece che al grado, e rende la similarita' confrontabile con theta = 0,14.
    if k_top > 0:
        righe_i: list[int] = []
        cols_i: list[int] = []
        dati_i: list[float] = []
        indptr = [0]
        for i in range(n):
            s, e = Vr.indptr[i], Vr.indptr[i + 1]
            cols = Vr.indices[s:e]
            vals = Vr.data[s:e]
            if cols.size == 0:
                indptr.append(indptr[-1])
                continue
            if cols.size > k_top:
                sel = np.argpartition(-vals, k_top - 1)[:k_top]
                cols, vals = cols[sel], vals[sel]
            ordine = np.argsort(-vals)
            righe_i.extend([i] * cols.size)
            cols_i.extend(int(c) for c in cols[ordine])
            dati_i.extend(float(v) for v in vals[ordine])
            indptr.append(indptr[-1] + cols.size)
        Vr = sp.csr_matrix(
            (np.asarray(dati_i, dtype=np.float32), np.asarray(cols_i, dtype=np.int32), np.asarray(indptr, dtype=np.int32)),
            shape=(n, n_nodi),
        )

    norme = np.sqrt(np.asarray(Vr.multiply(Vr).sum(axis=1)).ravel())
    norme[norme <= 1e-12] = 1.0
    Vn = (sp.diags(1.0 / norme.astype(np.float32)) @ Vr).tocsr()
    S = np.asarray((Vn @ Vn.T).todense(), dtype=np.float32)
    np.fill_diagonal(S, 1.0)
    _debug_cluster(
        "ppr-rarita",
        semi=n,
        passi=k_passi,
        damping=round(float(d), 3),
        nnz=int(V.nnz),
        rarita_max=round(float(rarita.max()) if rarita.size else 1.0, 2),
    )
    return np.clip(S, 0.0, 1.0)


_STAT_CACHE: dict[int, tuple[np.ndarray, np.ndarray]] = {}


def _statistiche_grafo(W: sp.csr_matrix) -> tuple[np.ndarray, np.ndarray]:
    """(massimo di riga, grado in entrata) del grafo, calcolati UNA volta per matrice.

    PERCHE' ESISTE. `W.max(axis=1)` e `(W > 0).sum(axis=0)` costano ~40 ms l'una su 7,6M non-zeri.
    La stessa matrice viene usata per OGNI chiamata della generazione scaffali (due medium, piu' il
    banco), quindi ricalcolarle ogni volta sfondava il budget. La cache e' per identita' della
    matrice e porta con se' forma e numero di non-zeri: se il grafo cambia, si ricalcola.
    """
    chiave = id(W)
    salvato = _STAT_CACHE.get(chiave)
    if salvato is not None and salvato[0].size == W.shape[0]:
        return salvato
    massimo = np.asarray(W.max(axis=1).todense()).ravel().astype(np.float64)
    massimo[massimo <= 0] = 1.0
    # in-degree = quante righe hanno questa colonna. `np.bincount` sugli indici e' O(nnz) in C
    # (misurato: 8 ms), mentre `(W > 0).sum(axis=0)` materializza una copia booleana di 7,6M
    # non-zeri e la somma per colonna costa 100 ms (era il collo di bottiglia di PPR-rarita).
    in_deg = np.bincount(
        np.asarray(W.indices, dtype=np.int64), minlength=int(W.shape[1])
    ).astype(np.float64)
    _STAT_CACHE[chiave] = (massimo, in_deg)
    return massimo, in_deg


def calcola_sim_grafo_antihub(
    righe: np.ndarray,
    W: sp.csr_matrix,
    top_k: int | None = None,
    bridge_weight: float | None = None,
) -> np.ndarray:
    """Similarita' di GRAFO anti-hub (approccio B): forza mutua per riga + ponte non-hub.

    PERCHE' ESISTE. `calcola_sim_grafo` (la metrica di produzione) divide i pesi per il 99o
    percentile GLOBALE del profilo. Due difetti: (a) la scala la decide un solo numero preso da
    tutte le coppie, quindi un profilo con una coppia fortissima schiaccia tutte le altre; (b) non
    esiste nessun ponte, quindi due semi affini senza arco diretto restano a zero anche se hanno un
    intermediario in comune.

    COME.
      1. FORZA MUTUA NORMALIZZATA PER RIGA (niente p99):
             m(i,j) = sqrt( (W_ij / max_i) * (W_ji / max_j) )
         `max_i` e' il massimo della riga i: la similarita' e' "quanto e' forte questo legame
         rispetto al legame piu' forte di ciascuno dei due", che e' confrontabile fra righe e non
         dipende da un percentile scelto a mano.
      2. PONTE A UN INTERMEDIARIO NON-HUB: se `m(i,j) = 0`, si guarda un solo k che stia nei top_k
         di entrambi, penalizzato dal grado (Adamic-Adar):
             S_ij = bridge_weight * max_k m(i,k) * m(k,j) / log(1 + in_degree(k))
         Un hub che sta nei top_k di tutti non porta nessun ponte utile (il denominatore lo
         punisce); un intermediario di nicchia condiviso si'.

    COSTO. I candidati si costruiscono sul solo insieme `K` = semi + top_k dei semi (~4000 nodi),
    non su tutto il canone: O(n * top_k) per le liste e O(n^2 * top_k) per i ponti (~400k letture
    su 200 semi). Misurato: < 50 ms.
    """
    n = len(righe)
    if n < 2:
        return np.eye(max(n, 1), dtype=np.float32)
    k_top = int(_param("CLUSTERING_ANTIHUB_TOP_K", 20)) if top_k is None else int(top_k)
    peso_ponte = float(_param("CLUSTERING_ANTIHUB_BRIDGE", 0.7)) if bridge_weight is None else float(bridge_weight)
    k_top = max(1, k_top)

    n_nodi = int(W.shape[0])
    righe_arr = np.asarray(righe, dtype=np.int64)
    max_riga, in_deg = _statistiche_grafo(W)

    # insieme dei candidati: semi + i loro top_k vicini (per peso di riga)
    cand: set[int] = set(int(r) for r in righe_arr)
    for r in righe_arr:
        s, e = W.indptr[int(r)], W.indptr[int(r) + 1]
        if e > s:
            cols = W.indices[s:e]
            vals = W.data[s:e]
            if len(cols) > k_top:
                sel = np.argpartition(-vals, k_top - 1)[:k_top]
                cols = cols[sel]
            cand.update(int(c) for c in cols)
    K = np.array(sorted(cand), dtype=np.int64)
    pos_in_K = {int(k): i for i, k in enumerate(K.tolist())}

    # matrice mutua RISTRETTA ai candidati: |K| x |K|, righe = nodi di K (CSR: indptr per riga).
    # Si costruisce DIRETTAMENTE il blocco K x K: passare per una matrice |K| x N e poi tagliarne
    # le colonne costa una conversione CSR->CSC su 940 x 76.497 (misurato: 200 ms per profilo).
    inv_max_K = (1.0 / max_riga[K]).astype(np.float32)
    blocco = W[K][:, K].tocsr()
    M_out_K = sp.csr_matrix(blocco.multiply(inv_max_K[:, None]))
    # W^T[k, j] = W[j, k]: la direzione opposta sta nella TRASPOSTA DEL BLOCCO, non in una
    # trasposta di tutto il canone (che su 7,6M non-zeri costa ~80 ms per profilo).
    M_in_K = sp.csr_matrix(blocco.T.tocsr().multiply(inv_max_K[:, None]))
    M_KK = M_out_K.multiply(M_in_K)
    M_KK.data = np.sqrt(np.maximum(M_KK.data, 0.0))
    M_KK = M_KK.tocsr()
    # top_k per ciascun nodo di K, indicizzati per RIGA (mai per posizione del seme)
    top_di: dict[int, dict[int, float]] = {}
    for a, nodo in enumerate(K.tolist()):
        s, e = M_KK.indptr[a], M_KK.indptr[a + 1]
        cols = M_KK.indices[s:e]
        vals = M_KK.data[s:e]
        if len(cols) > k_top:
            sel = np.argpartition(-vals, k_top - 1)[:k_top]
            cols, vals = cols[sel], vals[sel]
        top_di[int(nodo)] = {int(K[c]): float(v) for c, v in zip(cols, vals)}

    S = np.zeros((n, n), dtype=np.float32)
    nodi = [int(r) for r in righe_arr]
    pos = {int(k): i for i, k in enumerate(K.tolist())}

    # LEGAME DIRETTO in un colpo solo: `M_KK[pos_a, pos_b]` chiesto n*(n-1)/2 volte alla CSR era
    # l'altro costo nascosto (lettura scalare su matrice sparsa a ogni coppia). Il blocco n x n
    # dei soli semi sono gli stessi valori, presi una volta sola.
    # NB: si legge SOLO il triangolo alto e lo si rispecchia, perche' e' quello che faceva il ciclo
    # (`i < j`). Non e' un dettaglio accademico: `M_KK` non e' simmetrica all'ultimo bit quando
    # l'artefatto porta archi duplicati (le somme dei duplicati non coincidono nei due versi), e
    # leggere il triangolo basso cambierebbe i valori.
    pos_seed = np.asarray([pos[a] for a in nodi], dtype=np.intp)
    diretto = np.triu(
        np.asarray(M_KK[pos_seed][:, pos_seed].todense(), dtype=np.float64), k=1
    )

    # PONTE A UN INTERMEDIARIO, riformulato per intermediario invece che per coppia.
    # Il ciclo precedente, per ogni coppia senza legame diretto, scorreva i top_k dei due semi e
    # teneva il massimo su k. Qui si rovescia: per ogni intermediario k si prendono i semi che lo
    # hanno nei propri top_k e si generano solo le coppie che passano davvero da k. E' la stessa
    # massimizzazione (stessi prodotti, stesso ordine delle operazioni, stesso `den`), ma il numero
    # di operazioni scende da n^2*top_k a somma di C(grado,2).
    semi_per_intermediario: dict[int, list[tuple[int, float]]] = {}
    for a_idx, nodo in enumerate(nodi):
        for k, m_ik in top_di.get(nodo, {}).items():
            semi_per_intermediario.setdefault(int(k), []).append((a_idx, float(m_ik)))

    ponte_max: dict[int, float] = {}
    for k, lista in semi_per_intermediario.items():
        if len(lista) < 2:
            continue
        # Adamic-Adar: un hub che sta nei top_k di tutti non e' un ponte utile
        den = max(float(np.log1p(float(in_deg[k]))), 0.5)
        for x in range(len(lista)):
            i, m_ik = lista[x]
            if m_ik <= 0.0:
                continue
            for y in range(x + 1, len(lista)):
                j, m_kj = lista[y]
                if m_kj <= 0.0:
                    continue
                ponte = peso_ponte * m_ik * m_kj / den
                chiave = i * n + j
                if ponte > ponte_max.get(chiave, 0.0):
                    ponte_max[chiave] = ponte

    for chiave, ponte in ponte_max.items():
        i, j = divmod(chiave, n)
        if diretto[i, j] > 0.0:
            continue                                   # il legame diretto vince sul ponte
        val = float(min(ponte, 1.0))
        if val > 0.0:
            S[i, j] = S[j, i] = val

    # i legami diretti si scrivono dopo, cosi' vincono sempre sul ponte
    maschera = diretto > 0.0
    if maschera.any():
        valori = np.minimum(diretto + diretto.T, 1.0).astype(np.float32)
        simmetrica = valori > 0.0
        S[simmetrica] = valori[simmetrica]
    np.fill_diagonal(S, 1.0)
    _debug_cluster(
        "antihub",
        semi=n,
        candidati=int(K.size),
        top_k=k_top,
        ponti=int((np.triu(S, 1) > 0).sum()),
        peso_ponte=round(float(peso_ponte), 3),
    )
    return np.clip(S, 0.0, 1.0)


def cluster_cohesion(S: np.ndarray, members: list[int]) -> tuple[float, float]:
    """Ritorna (coesione_media, coppia_peggiore) per un cluster di size >= 2."""
    m = len(members)
    if m < 2:
        return 1.0, 1.0
    sub = S[np.ix_(members, members)]
    iu = np.triu_indices(m, k=1)
    vals = sub[iu]
    return float(vals.mean()), float(vals.min())


def _cc_milp_component(sub_S: np.ndarray, theta: float) -> list[list[int]]:
    """Risolve Correlation Clustering esattamente su una componente piccola (m <= 16)."""
    m = sub_S.shape[0]
    if m == 1:
        return [[0]]
    if m == 2:
        return [[0, 1]] if sub_S[0, 1] >= theta else [[0], [1]]

    pairs = [(i, j) for i in range(m) for j in range(i + 1, m)]
    pair_idx = {p: k for k, p in enumerate(pairs)}
    n_vars = len(pairs)

    c = np.array([-(float(sub_S[i, j]) - theta) for i, j in pairs], dtype=np.float64)

    rows, cols, data = [], [], []
    r_id = 0
    for i in range(m):
        for j in range(i + 1, m):
            ij = pair_idx[(i, j)]
            for k in range(j + 1, m):
                ik = pair_idx[(i, k)]
                jk = pair_idx[(j, k)]
                for a, b, d in ((ij, jk, ik), (ij, ik, jk), (ik, jk, ij)):
                    rows.extend((r_id, r_id, r_id))
                    cols.extend((a, b, d))
                    data.extend((1.0, 1.0, -1.0))
                    r_id += 1

    A = sp.csr_matrix((data, (rows, cols)), shape=(r_id, n_vars), dtype=np.float64)
    constraints = LinearConstraint(A, -np.inf, np.ones(r_id, dtype=np.float64))
    integrality = np.ones(n_vars, dtype=np.int8)
    bounds = Bounds(np.zeros(n_vars), np.ones(n_vars))

    res = milp(c=c, integrality=integrality, bounds=bounds, constraints=constraints)
    if not res.success or res.x is None:
        return _cc_greedy_component(sub_S, theta)

    adj = np.zeros((m, m), dtype=np.int8)
    for (i, j), val in zip(pairs, res.x):
        if val > 0.5:
            adj[i, j] = adj[j, i] = 1
    n_comp, labels = connected_components(sp.csr_matrix(adj), directed=False)
    groups: list[list[int]] = [[] for _ in range(n_comp)]
    for node, lbl in enumerate(labels):
        groups[int(lbl)].append(node)
    return groups


def _cc_greedy_component(sub_S: np.ndarray, theta: float) -> list[list[int]]:
    """Greedy agglomerativo su guadagno netto + Local Search 1-node (deterministico)."""
    m = sub_S.shape[0]
    W = sub_S.astype(np.float64) - float(theta)
    np.fill_diagonal(W, 0.0)

    clusters: list[list[int]] = [[i] for i in range(m)]
    # Matrice delle somme inter-cluster G[a, b] per evitare O(m^3) slice np.ix_ in Python puro.
    G = W.copy()
    mask = np.triu(np.ones((m, m), dtype=bool), k=1)
    score = np.where(mask, G, -np.inf)

    # Fase 1: merge finche' il guadagno netto somma_{i in A, j in B} (S_ij - theta) > 0
    for _ in range(m - 1):
        flat = int(np.argmax(score))
        a, b = divmod(flat, m)
        if float(score[a, b]) <= 1e-12:
            break
        clusters[a] = sorted(clusters[a] + clusters[b])
        clusters[b] = []
        G[a, :] += G[b, :]
        G[:, a] += G[:, b]
        G[a, a] = 0.0
        mask[b, :] = False
        mask[:, b] = False
        score[a, a + 1:] = np.where(mask[a, a + 1:], G[a, a + 1:], -np.inf)
        score[:a, a] = np.where(mask[:a, a], G[:a, a], -np.inf)
        score[b, :] = -np.inf
        score[:, b] = -np.inf

    clusters = [c for c in clusters if c]

    # Fase 2: Local Search deterministica (sposta singolo nodo se aumenta l'obiettivo)
    node_to_c = [0] * m
    for cid, members in enumerate(clusters):
        for u in members:
            node_to_c[u] = cid

    C_sum = np.zeros((m, len(clusters)), dtype=np.float64)
    for cid, members in enumerate(clusters):
        C_sum[:, cid] = W[:, members].sum(axis=1)

    improved = True
    max_passes = 20
    while improved and max_passes > 0:
        improved = False
        max_passes -= 1
        for u in range(m):
            cur_c = node_to_c[u]
            cur_gain = float(C_sum[u, cur_c])
            best_target = cur_c
            best_delta = 0.0
            if -cur_gain > best_delta + 1e-12 and len(clusters[cur_c]) > 1:
                best_delta = -cur_gain
                best_target = -1
            deltas = C_sum[u, :] - cur_gain
            for cid, members in enumerate(clusters):
                if cid == cur_c or not members:
                    continue
                delta = float(deltas[cid])
                if delta > best_delta + 1e-12:
                    best_delta = delta
                    best_target = cid
            if best_target != cur_c:
                clusters[cur_c].remove(u)
                C_sum[:, cur_c] -= W[:, u]
                if best_target == -1:
                    clusters.append([u])
                    C_sum = np.hstack([C_sum, W[:, u:u + 1]])
                    node_to_c[u] = len(clusters) - 1
                else:
                    clusters[best_target].append(u)
                    clusters[best_target].sort()
                    C_sum[:, best_target] += W[:, u]
                    node_to_c[u] = best_target
                improved = True

    return [sorted(c) for c in clusters if c]


def _enforce_min_pair(S: np.ndarray, members: list[int], min_pair: float) -> list[list[int]]:
    """Se la coppia peggiore del cluster e' < min_pair, bipartisce rispetto ai due poli."""
    if len(members) <= 2 or min_pair <= 0.0:
        return [members]
    _, worst = cluster_cohesion(S, members)
    if worst >= min_pair:
        return [members]

    sub = S[np.ix_(members, members)]
    m = len(members)
    iu = np.triu_indices(m, k=1)
    k_min = int(np.argmin(sub[iu]))
    p1, p2 = int(iu[0][k_min]), int(iu[1][k_min])

    g1, g2 = [members[p1]], [members[p2]]
    for idx in range(m):
        if idx in (p1, p2):
            continue
        if sub[idx, p1] >= sub[idx, p2]:
            g1.append(members[idx])
        else:
            g2.append(members[idx])
    return _enforce_min_pair(S, sorted(g1), min_pair) + _enforce_min_pair(S, sorted(g2), min_pair)


def cluster_ancore(
    S: np.ndarray,
    tipi: Sequence[Any],
    tau: float = 0.16,
    tau_membro_medio: float = 0.06,
) -> tuple[list[list[int]], list[int]]:
    """Righe per ancora (Greedy Star Cover): nessun partizionamento globale.

    PERCHE' ESISTE. Con 20-47 semi il Correlation Clustering chiede una clique su un sottografo sparso
    al 7,8% e produce 1-2 cluster. Una riga e' invece "un seme forte e i suoi fratelli entro tau":
    e' il modo in cui un umano costruisce gli scaffali, non richiede il MILP, non richiede la guardia
    e non lascia nessuno fuori per costruzione (chi resta senza fratelli e' un singleton onesto).
    """
    n = S.shape[0]
    if n < 2:
        return [], list(range(n))

    def _prio(spec: Any) -> int:
        tf = _tipo_forte(spec)
        if tf == "loved":
            return 0
        if tf == "liked":
            return 1
        return 3 if _seme_solo_library(spec) else 2

    deg = ((S >= tau).sum(axis=1) - 1).astype(int)
    ordine = sorted(range(n), key=lambda i: (_prio(tipi[i]), -int(deg[i]), i))
    usati: set[int] = set()
    valid: list[list[int]] = []
    isolated: list[int] = []
    for ancora in ordine:
        if ancora in usati:
            continue
        cand = [j for j in range(n) if j != ancora and j not in usati and float(S[ancora, j]) >= tau]
        cand.sort(key=lambda j: (-float(S[ancora, j]), j))
        gruppo = [ancora]
        for j in cand:
            if len(gruppo) == 1 or float(S[j, gruppo].mean()) >= tau_membro_medio:
                gruppo.append(j)
        if len(gruppo) >= 2:
            usati.update(gruppo)
            valid.append(sorted(gruppo))
        else:
            usati.add(ancora)
            isolated.append(ancora)
    valid.sort(key=lambda g: (-len(g), g[0]))
    return valid, sorted(isolated)


def cluster_correlation(
    S: np.ndarray,
    theta: float = 0.14,
    milp_max_comp: int = 16,
    min_pair_guard: float = 0.02,
) -> tuple[list[list[int]], list[int]]:
    """Correlation Clustering esatto su componenti <= 16, greedy+LS oltre.

    `min_pair_guard` applica uno split ricorsivo se una coppia interna e' < soglia.
    """
    n = S.shape[0]
    if n < 2:
        return [], list(range(n))

    pos_adj = (S >= theta).astype(np.int8)
    np.fill_diagonal(pos_adj, 0)
    n_comp, labels = connected_components(sp.csr_matrix(pos_adj), directed=False)

    valid: list[list[int]] = []
    isolated: list[int] = []

    for cid in range(n_comp):
        nodes = np.where(labels == cid)[0].tolist()
        if len(nodes) == 1:
            isolated.append(nodes[0])
            continue
        sub_S = S[np.ix_(nodes, nodes)]
        if len(nodes) <= milp_max_comp:
            local_groups = _cc_milp_component(sub_S, theta)
        else:
            local_groups = _cc_greedy_component(sub_S, theta)

        for grp in local_groups:
            global_grp = sorted(nodes[i] for i in grp)
            if len(global_grp) >= 2:
                for piece in _enforce_min_pair(S, global_grp, min_pair_guard):
                    if len(piece) >= 2:
                        valid.append(piece)
                    else:
                        isolated.extend(piece)
            else:
                isolated.extend(global_grp)

    valid.sort(key=lambda c: (-len(c), -cluster_cohesion(S, c)[0], c[0]))
    isolated.sort()
    return valid, isolated


def cluster_leiden_cpm(
    S: np.ndarray,
    gamma: float | None = None,
    per_cluster: int | None = None,
    max_comunita: int = 14,
    seed: int | None = None,
) -> list[list[int]]:
    """Comunita' di Leiden con partizione **CPM** (Constant Potts Model).

    PERCHE' CPM E NON RBConfiguration. In `RBConfigurationVertexPartition` il termine di
    risoluzione si misura sulla DENSITA' attesa di un grafo nullo (Erdos-Renyi con lo stesso numero
    di archi), quindi la stessa `gamma` produce partizioni diverse su profili con densita' diverse:
    un profilo da 12 semi fitti e uno da 200 semi radi non sono confrontabili. CPM non ha modello
    nullo: ogni comunita' e' ottima se il guadagno interno `(e_c - gamma * n_c(n_c-1)/2)` e' positivo,
    quindi `gamma` e' una SOGLIA DI DENSITA' con lo stesso significato su ogni profilo ("quanto
    devono essere fitti due semi per stare nella stessa riga").

    COME. Grafo non diretto con un arco per ogni coppia con `S > 0` (peso = S), `find_partition` con
    `CPMVertexPartition`, `seed` fisso. Se `gamma` non e' data si cerca per bisezione quella che
    produce `min(max_comunita, max(2, round(n / per_cluster)))` comunita' — la stessa ragione del
    target in `cluster_leiden` (in Home si servono al massimo ~14 righe). La partizione vincente e'
    rieseguita fino a convergenza, cosi' la ricerca veloce scegle *dove* guardare e la partizione
    servita e' quella ottima a quella risoluzione.

    DETERMINISMO. `seed` fisso (default `CLUSTERING_LEIDEN_SEED`) e bisezione deterministica: due
    esecuzioni sulla stessa S danno la stessa partizione (verificato dal test).

    Returns:
        Comunita' come liste di indici posizionali (0..n-1) in `S`, ordinate per dimensione
        decrescente.
    """
    import igraph as ig  # import locale: la metrica e' opzionale, il modulo non pretende igraph
    import leidenalg

    n = int(S.shape[0])
    if n == 0:
        return []
    if n == 1:
        return [[0]]

    M = np.asarray(S, dtype=np.float64)
    M = np.maximum(M, M.T)
    A = np.array(M, copy=True)
    np.fill_diagonal(A, 0.0)
    A[A < 1e-4] = 0.0
    g = ig.Graph.Weighted_Adjacency(A.tolist(), mode="undirected", attr="weight", loops=False)

    seme = int(_param("CLUSTERING_LEIDEN_SEED", 42)) if seed is None else int(seed)
    perc = int(_param("CLUSTERING_LEIDEN_PER_CLUSTER", 6)) if per_cluster is None else int(per_cluster)
    perc = max(1, perc)
    if gamma is None:
        gamma_par = float(_param("CLUSTERING_LEIDEN_GAMMA", 0.14))
        gamma = float(gamma_par) if gamma_par > 0 else None
    target = min(int(max_comunita), max(2, int(round(n / perc))))
    target = max(1, min(target, n // 2))

    cache: dict[tuple[float, int], list[list[int]]] = {}

    def _part(gamma_: float, iterazioni: int) -> list[list[int]]:
        chiave = (round(float(gamma_), 12), int(iterazioni))
        if chiave not in cache:
            part = leidenalg.find_partition(
                g,
                leidenalg.CPMVertexPartition,
                resolution_parameter=chiave[0],
                weights="weight",
                seed=seme,
                n_iterations=chiave[1],
            )
            cache[chiave] = sorted(
                (sorted(int(u) for u in c) for c in part if len(c) > 0), key=lambda c: (-len(c), c[0])
            )
        return cache[chiave]

    if gamma is not None:
        comunita = [list(c) for c in _part(float(gamma), -1)]
    else:
        # CPM: gamma ha le unita' del peso (coseno, 0..1), non un numero puro come in RB.
        lo, hi = 1e-4, 1.0
        migliore = _part(0.05, 2)
        gamma_migliore = 0.05
        for _ in range(14):
            k = len(migliore)
            if k == target or hi / lo < 1.02:
                break
            medio = math.sqrt(lo * hi)
            cand = _part(medio, 2)
            kc = len(cand)
            if abs(kc - target) < abs(k - target):
                migliore, gamma_migliore = cand, medio
            if kc == target:
                migliore, gamma_migliore = cand, medio
                break
            if kc < target:
                lo = medio
            else:
                hi = medio
        comunita = [list(c) for c in _part(gamma_migliore, -1)]

    comunita.sort(key=lambda c: (-len(c), c[0]))
    _debug_cluster(
        "leiden-cpm",
        semi=n,
        target=target,
        comunita=[len(c) for c in comunita],
        gamma=round(float(gamma if gamma is not None else gamma_migliore), 4),
        seed=seme,
    )
    return comunita


def _conduttanza(S: np.ndarray, membri: Sequence[int], tutti: np.ndarray) -> float:
    """Conduttanza di un gruppo sul grafo positivo: taglio / volume minore.

    Un gruppo e' un interesse se e' piu' fitto DENTRO che verso il resto del profilo: la
    conduttanza e' esattamente quel rapporto (0 = nessun arco verso fuori, 1 = tutto fuori).
    """
    m = np.asarray(list(membri), dtype=np.int64)
    if m.size < 2:
        return 1.0
    sub = S[np.ix_(m, m)]
    volume = float(np.maximum(sub, 0).sum() - np.trace(sub))
    resto = np.setdiff1d(tutti, m, assume_unique=False)
    if resto.size == 0:
        return 0.0
    taglio = float(np.maximum(S[np.ix_(m, resto)], 0).sum())
    vol_resto = float(np.maximum(S[np.ix_(resto, resto)], 0).sum())
    denom = min(volume, vol_resto) / 2.0
    if denom <= 1e-12:
        return 1.0
    return taglio / (2.0 * denom)


def ammetti_e_pota_cluster(
    S: np.ndarray,
    community: Sequence[Sequence[int]],
    conduttanza_max: float | None = None,
) -> tuple[list[list[int]], list[int]]:
    """Potatura delle comunita' (fase 2): ammette solo interessi veri, il resto TORNA NEL POOL.

    PERCHE' ESISTE. `_cluster_ammesso` chiede a ogni comunita' "sei coesa in assoluto?" con soglie
    fisse, e boccia in blocco le comunita' grandi (la media cala con la taglia). Le due regole
    strutturali che un interesse deve rispettare sono altre:

      1. NESSUN NODO ISOLATO DENTRO LA COMUNITA': se un membro non ha nessun arco interno (grado
         interno 0), la comunita' non e' un gruppo di titoli affini ma un resto; si scarta;
      2. CONDUTTANZA CONTRO IL RESTO DEL PROFILO: se il gruppo ha piu' archi verso fuori che dentro
         (conduttanza > soglia), non e' una riga, e' un taglio arbitrario della nuvola.

    IL BUG CHE QUESTA FUNZIONE CHIUDE. Le comunita' scartate non devono sparire: i loro membri
    tornano nel POOL (il secondo valore di ritorno), cioe' fra i semi da recuperare. Il soccorso di
    catalogo appena spento in produzione sbagliava proprio questo: bocciava il cluster ospite e i
    suoi semi non tornavano nel pool degli orfani (spegneva il rimedio insieme al difetto).

    ATTENZIONE: sostituisce `_cluster_ammesso` SOLO se `CLUSTERING_AMMISSIONE_POTA` e' acceso; spenta,
    la guardia storica resta quella che decide (nessun cambio di comportamento silenzioso).
    """
    n = int(S.shape[0])
    tutti = np.arange(n, dtype=np.int64)
    soglia = (
        float(_param("CLUSTERING_POTA_CONDUCTANCE", 0.90))
        if conduttanza_max is None
        else float(conduttanza_max)
    )
    tenute: list[list[int]] = []
    pool: list[int] = []
    for c in community:
        membri = sorted(int(x) for x in c)
        if len(membri) < 2:
            pool.extend(membri)
            continue
        sub = S[np.ix_(membri, membri)]
        interno = np.maximum(sub, 0.0).sum(axis=1) - np.maximum(np.diag(sub), 0.0)
        if bool((interno <= 1e-9).any()):
            pool.extend(membri)
            continue
        cond = _conduttanza(S, membri, tutti)
        if cond > soglia:
            pool.extend(membri)
            continue
        tenute.append(membri)
    tenute.sort(key=lambda c: (-len(c), c[0]))
    pool = sorted(set(pool))
    _debug_cluster(
        "pota-cluster",
        comunita=len(community),
        tenute=len(tenute),
        taglie=[len(c) for c in tenute],
        pool=len(pool),
        conduttanza_max=round(float(soglia), 3),
    )
    return tenute, pool


def _contiene_stessa_saga(members: Sequence[int], coll_ids: Sequence[int] | np.ndarray | None) -> bool:
    """True se almeno due semi in `members` condividono la stessa `COLL > 0` (solo film)."""
    if coll_ids is None or len(members) < 2:
        return False
    viste: set[int] = set()
    for idx in members:
        cid = int(coll_ids[idx])
        if cid > 0:
            if cid in viste:
                return True
            viste.add(cid)
    return False


def premerge_saghe_senza_coesione(
    valid_clusters: list[list[int]],
    isolated: list[int],
    coll_ids: Sequence[int] | np.ndarray | None,
) -> tuple[list[list[int]], list[int], set[int]]:
    """Pre-merge sulle saghe (Ticket 12 / E08 / v3): gestisce i capitoli della stessa `COLL > 0`.

    UNICA ECCEZIONE DICHIARATA A §A.4:
    Due capitoli della stessa saga sono lo stesso interesse per definizione, **senza chiedere
    permesso alla coesione**. Per non saldare due cluster eterogenei aggirando `_cluster_ammesso`:
    - due o piu' capitoli orfani (singleton) con la stessa `COLL > 0` formano un cluster;
    - un singolo capitolo orfano con la stessa `COLL > 0` di un capitolo dentro un cluster
      viene spostato in quel cluster;
    - se entrambi i capitoli stanno gia' in cluster con piu' di un seme, NON si fonde nulla e
      i due cluster restano separati.

    NOTA SUI MEDIUM: `COLL` esiste solo sui film (11,9% del canone); sulle serie non esiste
    alcun equivalente nei metadati e non si applica alcuna euristica sui titoli.
    """
    if coll_ids is None:
        return [list(c) for c in valid_clusters], list(isolated), set()

    multi_clusters: list[list[int]] = []
    orphans: list[int] = list(isolated)
    for cl in valid_clusters:
        if len(cl) >= 2:
            multi_clusters.append(sorted(cl))
        elif len(cl) == 1:
            orphans.append(cl[0])

    if len(multi_clusters) + len(orphans) < 2:
        return [list(c) for c in valid_clusters], list(isolated), set()

    multi_by_coll: dict[int, list[int]] = defaultdict(list)
    for c_idx, cl in enumerate(multi_clusters):
        cids_in_cl = {int(coll_ids[seed]) for seed in cl if int(coll_ids[seed]) > 0}
        for cid in cids_in_cl:
            multi_by_coll[cid].append(c_idx)

    orphans_by_coll: dict[int, list[int]] = defaultdict(list)
    out_isolated: list[int] = []
    for seed in sorted(orphans):
        cid = int(coll_ids[seed])
        if cid > 0:
            orphans_by_coll[cid].append(seed)
        else:
            out_isolated.append(seed)

    merged_flags: list[bool] = [False] * len(multi_clusters)
    for cid, orph_list in orphans_by_coll.items():
        if cid in multi_by_coll:
            target_idx = max(
                multi_by_coll[cid],
                key=lambda ci: (len(multi_clusters[ci]), -multi_clusters[ci][0]),
            )
            multi_clusters[target_idx].extend(orph_list)
            merged_flags[target_idx] = True
        elif len(orph_list) >= 2:
            multi_clusters.append(sorted(orph_list))
            merged_flags.append(True)
        else:
            out_isolated.extend(orph_list)

    multi_items: list[tuple[list[int], bool]] = [
        (sorted(cl), was_merged) for cl, was_merged in zip(multi_clusters, merged_flags)
    ]
    multi_items.sort(key=lambda item: (-len(item[0]), item[0][0]))

    out_valid: list[list[int]] = []
    saga_merged_idx: set[int] = set()
    for idx_out, (m_sorted, was_merged) in enumerate(multi_items):
        out_valid.append(m_sorted)
        if was_merged:
            saga_merged_idx.add(idx_out)

    out_isolated.sort()
    return out_valid, out_isolated, saga_merged_idx


def _tipo_segnale(spec: Any) -> str:
    """Tipo di segnale normalizzato per i pesi: loved, liked, watched o library."""
    _tf = _tipo_forte(spec)
    if _tf:
        return _tf
    return "library" if _seme_solo_library(spec) else "watched"


def _seme_solo_library(spec: Any) -> bool:
    """True se il seme ha esclusivamente segnale `library` (nessun watched/liked/loved)."""
    if spec is None or isinstance(spec, (int, float)):
        return False
    signals: set[str] = set()
    watched_flag: bool | None = None
    items = spec if isinstance(spec, (list, tuple, set)) else [spec]
    for it in items:
        if isinstance(it, dict):
            for key_name in ("tipo", "type"):
                s_val = it.get(key_name)
                if s_val:
                    signals.add(str(s_val).lower())
            for list_key in ("tipi", "signals"):
                sub_val = it.get(list_key)
                if isinstance(sub_val, str):
                    signals.add(sub_val.lower())
                elif isinstance(sub_val, (list, tuple, set)):
                    for sub in sub_val:
                        sub_name = sub.get("type", sub.get("tipo")) if isinstance(sub, dict) else sub
                        if sub_name:
                            signals.add(str(sub_name).lower())
            if it.get("watched") is True:
                watched_flag = True
            elif it.get("watched") is False and not signals:
                watched_flag = False
                signals.add("library")
            if it.get("library_only"):
                signals.add("library")
        elif isinstance(it, str):
            signals.add(it.strip().lower())
    if watched_flag is True:
        signals.add("watched")
    other_signals = signals - {"library"}
    if other_signals:
        return False
    return "library" in signals


def applica_cap_watchlist(
    pesi: Sequence[float],
    is_library: Sequence[bool],
    eta_lib: float | None = None,
) -> list[float]:
    """Normalizzazione gerarchica a budget di tipo per la watchlist dentro un cluster (Ticket 09).

    Se il cluster contiene almeno un seme non-library ({loved, liked, watched}) e almeno un seme
    `library`, scala i pesi dei semi `library` affinche' la loro massa non superi `eta_lib`
    (`WATCHLIST_QUOTA_MAX = 0.25`):
        w'_i = w_i * min(1, eta/(1 - eta) * sum(strong) / sum(lib))
    Un cluster composto al 100% da semi `library` resta legittimo e i pesi restano invariati.
    """
    w_out = [float(w) for w in pesi]
    if not w_out:
        return w_out
    has_strong = any(not lib for lib in is_library)
    if not has_strong:
        return w_out
    sum_strong = sum(w for w, lib in zip(w_out, is_library) if not lib)
    sum_lib = sum(w for w, lib in zip(w_out, is_library) if lib)
    if sum_lib <= 0.0 or sum_strong <= 0.0:
        return w_out
    eta = float(_param("WATCHLIST_QUOTA_MAX", 0.25)) if eta_lib is None else float(eta_lib)
    if eta <= 0.0:
        scale = 0.0
    elif eta >= 1.0:
        scale = 1.0
    else:
        scale = min(1.0, (eta / (1.0 - eta)) * (sum_strong / sum_lib))
    return [w * scale if lib else w for w, lib in zip(w_out, is_library)]


def _calcola_pesi_base_semi(
    engine: Engine,
    righe_arr: np.ndarray,
    chiavi: Sequence[str],
    plays_arr: np.ndarray,
    spec_validi: Sequence[Any],
) -> tuple[np.ndarray, list[bool]]:
    """Calcola peso base e flag solo-library per ciascun seme valido (Ticket 09)."""
    nep_arr = engine.nep[righe_arr] if len(engine.nep) > 0 else np.ones(len(righe_arr))
    is_tv_arr = np.array([k.startswith("tv:") for k in chiavi])
    film_max = float(_param("PESO_FILM_MAX", 3.0))
    serie_base = float(_param("PESO_SERIE_BASE", 1.0))
    serie_fascia = float(_param("PESO_SERIE_FASCIA", 2.0))
    peso_lib = float(_param("PESO_LIBRARY", 0.5))

    base_w = np.where(
        is_tv_arr & (nep_arr > 1.0),
        serie_base + serie_fascia * np.minimum(plays_arr / nep_arr, 1.0),
        np.minimum(plays_arr, film_max),
    )
    seed_weights = np.empty(len(righe_arr), dtype=float)
    is_library_flags: list[bool] = []
    for i, spec in enumerate(spec_validi):
        solo_lib = _seme_solo_library(spec)
        is_library_flags.append(solo_lib)
        if isinstance(spec, dict) and spec.get("peso") is not None:
            seed_weights[i] = float(spec["peso"])
        elif solo_lib:
            seed_weights[i] = peso_lib
        else:
            tipo_i = None
            if isinstance(spec, dict):
                tipo_i = spec.get("tipo")
                if tipo_i is None:
                    tipo_i = spec.get("tipi")
                if tipo_i is None:
                    tipo_i = spec.get("signals")
            seed_weights[i] = (
                _cam.calcola_peso_segnale(float(base_w[i]), tipo_i) if tipo_i else float(base_w[i])
            )
    return seed_weights, is_library_flags


def _cluster_ammesso(
    S: np.ndarray,
    members: list[int],
    tipi: Sequence[Any] | None,
    coh_pair_min: float,
    coh_min: float,
    coh_lib_min: float,
) -> bool:
    """Guardia di ammissione (Ticket 03 / §A.4):

    - |C| = 2: coesione >= coh_pair_min (0.16)
    - |C| >= 3: coesione >= coh_min (0.14)
    - cluster 100% `library`: coesione >= coh_lib_min (0.22)
    """
    m = len(members)
    if m < 2:
        return True
    coh, _ = cluster_cohesion(S, members)
    soglia = coh_pair_min if m == 2 else coh_min
    if tipi is not None and all(_seme_solo_library(tipi[i]) for i in members):
        soglia = max(soglia, coh_lib_min)
    return coh >= soglia


def _debug_cluster(evento: str, **dati: Any) -> None:
    """Log diagnostico del clustering, attivo solo con `YACA_DEBUG_CLUSTER=1`.

    PERCHÉ ESISTE. Il caso "due righe per lo stesso franchise" (Avatar 76600 + 83533, S = 0,1821) non è
    stato riproducibile con tre ricostruzioni sintetiche del profilo: i semi veri non sono conservati sul
    server (l'app li prende da Trakt a ogni richiesta). Senza vedere gli ingressi reali si può solo
    dedurre, e tre deduzioni di fila hanno sbagliato. Questo strumento scrive l'una e l'altra cosa:
    quanti semi sono arrivati, come si sono raggruppati, cosa ha fatto lo split staple-diet, e quali
    righe sono uscite con quale `catalog_id` e quali semi.
    """
    if os.environ.get("YACA_DEBUG_CLUSTER", "") not in ("1", "true", "yes"):
        return
    parti = " ".join(f"{k}={v}" for k, v in dati.items())
    print(f"[cluster-debug] {evento} {parti}", flush=True)


def _staple_diet_split(
    S: np.ndarray,
    members: list[int],
    theta: float,
    max_semi: int,
    delta_theta: float,
    milp_max_comp: int,
    min_pair_guard: float,
) -> list[list[int]]:
    """Valvola staple-diet (> max_semi): ri-partiziona con Correlation Clustering a theta alzato."""
    if len(members) <= max_semi:
        return [members]
    theta_next = theta + delta_theta
    if theta_next >= 1.0:
        return [members[i:i + max_semi] for i in range(0, len(members), max_semi)]
    sub_S = S[np.ix_(members, members)]
    sub_valid, _ = cluster_correlation(
        sub_S,
        theta=theta_next,
        milp_max_comp=milp_max_comp,
        min_pair_guard=min_pair_guard,
    )
    if not sub_valid:
        return [members[i:i + max_semi] for i in range(0, len(members), max_semi)]
    out: list[list[int]] = []
    for grp in sub_valid:
        global_grp = sorted(members[i] for i in grp)
        if len(global_grp) > max_semi:
            out.extend(
                _staple_diet_split(
                    S,
                    global_grp,
                    theta_next,
                    max_semi,
                    delta_theta,
                    milp_max_comp,
                    min_pair_guard,
                )
            )
        else:
            out.append(global_grp)
    return out


# ==============================================================================
# STEP 1 - 8: GENERAZIONE DEI CLUSTER AMMISSIBILI
# ==============================================================================

def _get_member_kws(r_idx: int, kw_names: list[str], X_kw: sp.csr_matrix | None) -> set[str]:
    """Estrae il set di keyword (escluse le noise) per una riga del canone."""
    if X_kw is None:
        return set()
    s, e = X_kw.indptr[r_idx], X_kw.indptr[r_idx + 1]
    cols = X_kw.indices[s:e]
    return {kw_names[c] for c in cols if kw_names[c] not in NOISE_KEYWORDS}


def _build_cluster_evidence(
    m_indices: Sequence[int],
    righe_arr: np.ndarray,
    engine_keys: Sequence[str],
    plays_arr: np.ndarray,
    eta_arr: np.ndarray,
    titles: Any,
    anime_flags: Any,
    adult_flags: Any,
    extra_info: dict[str, dict[str, Any]],
    kw_names: list[str],
    X_kw: sp.csr_matrix | None,
    medium_override: str | None = None,
    titoli_kws: list[set[str]] | None = None,
    titoli_fasce: Sequence[int] | None = None,
    solo_watchlist: bool = False,
    coll: np.ndarray | None = None,
    titoli_coll: Sequence[int] | None = None,
    titoli_testi: Sequence[str] | None = None,
) -> tuple[dict[str, Any], str]:
    """Costruisce il dizionario di evidenza per le regole di naming del cluster."""
    sz = len(m_indices)
    m_rows = righe_arr[list(m_indices)]
    m_keys = [engine_keys[r] for r in m_rows]
    if medium_override in ("movie", "series"):
        m_med = medium_override
    else:
        media_list = ["series" if k.startswith("tv:") else "movie" for k in m_keys]
        c_med = Counter(media_list)
        if c_med["series"] > c_med["movie"]:
            m_med = "series"
        elif c_med["movie"] > c_med["series"]:
            m_med = "movie"
        else:
            best_idx = max(m_indices, key=lambda idx: (plays_arr[idx], -_eta_ordinabile(eta_arr[idx])))
            m_med = "series" if m_keys[list(m_indices).index(best_idx)].startswith("tv:") else "movie"

    anime_pct = float(anime_flags[m_rows].mean()) if anime_flags is not None else 0.0
    adult_pct = float(adult_flags[m_rows].mean()) if adult_flags is not None else 0.0
    m_sorted = sorted(m_indices, key=lambda idx: (-plays_arr[idx], _eta_ordinabile(eta_arr[idx])))
    repr_seeds = [str(titles[righe_arr[idx]]) if titles is not None else engine_keys[righe_arr[idx]] for idx in m_sorted[:3]]

    ev: dict[str, Any] = {
        "size": sz,
        "medium": m_med,
        "anime_pct": anime_pct,
        "adult_pct": adult_pct,
        "member_kws": [_get_member_kws(int(r), kw_names, X_kw) for r in m_rows],
        "languages": Counter(extra_info.get(m_keys[i], {}).get("orig_lang") for i in range(sz) if extra_info.get(m_keys[i], {}).get("orig_lang")),
        "countries": Counter(extra_info.get(m_keys[i], {}).get("orig_country") for i in range(sz) if extra_info.get(m_keys[i], {}).get("orig_country")),
        "repr_seeds": repr_seeds,
        "is_piccolo": sz < 3,
        "solo_watchlist": bool(solo_watchlist),
    }
    if titoli_kws is not None:
        ev["titoli_kws"] = titoli_kws
    if titoli_fasce is not None:
        ev["titoli_fasce"] = list(titoli_fasce)
    # La collezione TMDB (saga) dei SEMI e i loro titoli: servono alla regola `saga`, che senza
    # queste due liste non potrebbe verificare che la collezione sia anche un interesse del profilo.
    if coll is not None:
        ev["member_coll"] = [int(coll[r]) for r in m_rows]
    if titles is not None:
        ev["member_titoli"] = [str(titles[r]) for r in m_rows]
    if titoli_coll is not None:
        ev["titoli_coll"] = [int(c) for c in titoli_coll]
    if titoli_testi is not None:
        ev["titoli_testi"] = [str(t) for t in titoli_testi]
    return ev, m_med


def _eta_ordinabile(valore: float) -> float:
    """Ordinamento tollerante all'età ignota.

    `NaN` non è confrontabile: senza questo, ordinare i semi per recenza solleva o
    restituisce ordini casuali. Un'età ignota vale come «molto vecchia» per l'ordine,
    ma resta `NaN` nell'uscita, dove significa «non la conosciamo».
    """
    try:
        v = float(valore)
    except (TypeError, ValueError):
        return float("inf")
    return float("inf") if math.isnan(v) else v


def _prova_catalogo_moltiplicatore(
    S: np.ndarray,
    X_kw: sp.spmatrix,
    W_sub: sp.spmatrix,
    scala: float,
) -> np.ndarray:
    """Pesa la similarita' per la forza dell'arco quando il catalogo non porta nessuna prova.

    Se due semi NON condividono nessuna keyword, l'unica prova del legame e' l'arco: `S[i, j]`
    viene moltiplicato per `min(1, w / scala)`. Si guardano SOLO le coppie che hanno un arco nel
    **triangolo alto** di `W_sub` (k=1), perche' era esattamente quello che faceva il doppio ciclo
    precedente: `W_sub[i, j]` su una CSR non simmetrica vale 0 per `i > j`, quindi leggere il solo
    triangolo alto non e' un'approssimazione ma la stessa semantica. Il fattore viene poi applicato
    a entrambi i versi, come prima.

    L'uguaglianza del test "condividono una keyword" e' esatta: `sum(prodotti) > 0` con valori
    TF-IDF non negativi equivale a "esiste una colonna con valore > 0 in entrambe le righe", ed e'
    quello che si calcola qui con l'intersezione degli insiemi di colonne positive. Il doppio ciclo
    precedente costava O(n^2) moltiplicazioni sparse (476 semi = 113.050 coppie, ~20 s sul profilo
    reale): ora si paga solo sugli archi (3.348 coppie, ~20 ms) con memoria O(1).
    """
    n = int(X_kw.shape[0])
    # colonne con valore > 0 per ogni riga: l'equivalente esatto di `sum(prodotti) > 0`
    positive: list[frozenset[int]] = []
    for i in range(n):
        riga = X_kw.getrow(i)
        positive.append(frozenset(riga.indices[riga.data > 0].tolist()))

    _Wt = sp.triu(W_sub, k=1).tocoo()
    idx_i: list[int] = []
    idx_j: list[int] = []
    fattori: list[float] = []
    for i, j, w in zip(_Wt.row, _Wt.col, _Wt.data):
        w = float(w)
        if w <= 0.0:
            continue                                   # ponte o nessun arco: non e' il caso di questa regola
        if positive[i] & positive[j]:
            continue                                   # c'e' almeno una keyword in comune: nessuna prova mancante
        idx_i.append(int(i))
        idx_j.append(int(j))
        fattori.append(min(1.0, w / scala) if scala > 0 else 1.0)

    out = np.array(S, copy=True)
    if idx_i:
        r = np.asarray(idx_i, dtype=np.intp)
        c = np.asarray(idx_j, dtype=np.intp)
        f = np.asarray(fattori, dtype=np.float64)
        out[r, c] *= f
        out[c, r] *= f
    return out


def clusters(
    engine: Engine,
    righe: Sequence[int] | np.ndarray,
    medium: str | None = None,
    eta: Sequence[float] | None = None,
    plays: Sequence[float] | None = None,
    W_aff: sp.csr_matrix | None = None,
    theta: float | None = None,
    tipi: Sequence[Any] | None = None,
) -> list[Shelf]:
    """Genera la lista dei cluster/scaffali ammissibili via Correlation Clustering (Ticket 03).

    Args:
        engine: Istanza di Engine caricata (camminata PPR su grafo potato).
        righe: Indici di riga canonici dei semi nel grafo.
        medium: Filtro medium opzionale ("movie", "series", o None per entrambi).
        eta: Giorni trascorsi dall'interazione per ciascun seme (opzionale, default NaN).
        plays: Numero di visualizzazioni per ciascun seme (opzionale, default 1.0).
        W_aff: Matrice non potata opzionale (se None, caricata lazily via `carica_matrice_affinita`).
        theta: Soglia di pareggio Correlation Clustering (default `parametri.CLUSTERING_THETA = 0.14`).
        tipi: Sequenza opzionale di specifiche/tipi segnale allineata a `righe`.

    Returns:
        Lista di `Shelf` ammissibili (guardia di coesione + medium conforme + etichetta).
    """
    righe_arr = np.asarray(righe, dtype=np.int64)
    n_seeds = len(righe_arr)
    if n_seeds == 0:
        return []

    # Età ignota = NaN, non 0: zero significa «visto oggi».
    eta_arr = np.asarray(eta, dtype=np.float64) if eta is not None else np.full(n_seeds, np.nan)
    plays_arr = np.asarray(plays, dtype=np.float64) if plays is not None else np.ones(n_seeds, dtype=np.float64)

    theta_val = float(_param("CLUSTERING_THETA", 0.14)) if theta is None else float(theta)
    milp_max_comp = int(_param("CLUSTERING_MILP_MAX_COMP", 16))
    min_pair_guard = float(_param("CLUSTERING_MIN_PAIR_GUARD", 0.02))
    coh_pair_min = float(_param("CLUSTERING_COESIONE_COPPIA_MIN", 0.16))
    coh_min = float(_param("CLUSTERING_COESIONE_MIN", 0.14))
    coh_lib_min = float(_param("CLUSTERING_COESIONE_SOLO_LIBRARY", 0.22))
    staple_max = int(_param("CLUSTERING_STAPLE_MAX_SEMI", 25))
    staple_delta = float(_param("CLUSTERING_STAPLE_DELTA_THETA", 0.05))

    # Carica metadati canone (COLL serve anche per il pre-merge saghe sui soli film, Ticket 12)
    meta = K.metadati()
    coll = meta.get("COLL")
    anime_flags = meta.get("ANIME")
    adult_flags = meta.get("ADULTO")
    titles = meta.get("TIT")
    years = meta.get("ANNO")

    # 1. Matrice di affinità
    if W_aff is None:
        W_aff = carica_matrice_affinita()
    metrica = str(_param("CLUSTERING_METRICA", "borsa"))
    if metrica == "diffusione":
        S = calcola_sim_diffusione(righe_arr, W_aff)
    elif metrica == "grafo":
        S = calcola_sim_grafo(righe_arr, W_aff)
    elif metrica == "ppr-rarita":
        S = calcola_sim_ppr_rarita(righe_arr, W_aff)
    elif metrica in ("antihub", "ancore"):
        S = calcola_sim_grafo_antihub(righe_arr, W_aff)
    else:
        S = calcola_sim_affinity(righe_arr, W_aff)
    _debug_cluster("metrica", tipo=metrica, scala="p99" if metrica == "grafo" else "-")
    global _ULTIMA_S
    _ULTIMA_S = S   # la consistenza usata da selezione/MMR deve essere QUELLA della metrica attiva

    # PROVA DI CATALOGO COME MOLTIPLICATORE (non come veto).
    # Se due semi NON condividono nessuna keyword, l'unica prova del legame e' l'arco del grafo: allora
    # la similarita' viene pesata con la forza dell'arco, `min(1, w / CLUSTERING_PROVA_GRAFO_MIN)`. Un
    # legame forte (Avatar 3,77, Scrubs 3,35) resta intatto; un legame debole senza nessuna parola in
    # comune (Oppenheimer+Avengers: w 0,45, 0 keyword) scende sotto theta. I ponti (w=0) non si toccano:
    # li' il legame passa per un intermediario ed e' gia' pesato da Adamic-Adar.
    if bool(_param("CLUSTERING_PROVA_CATALOGO", True)):
        _car_p = _carica_tfidf_keywords()
        if _car_p is not None:
            _nm, _Xp = _car_p
            S = _prova_catalogo_moltiplicatore(
                S, _Xp[righe_arr], W_aff[righe_arr][:, righe_arr],
                float(_param("CLUSTERING_PROVA_GRAFO_MIN", 1.0)),
            )

    # DUE REGOLE MINIME (niente parametri nuovi), prima dei vincoli di collection.
    # (a) TESTA-TESTA: due titoli entrambi di testa di popolarita' non fanno un interesse. Che mezzo
    #     canone guardi sia Oppenheimer sia Avengers dice che sono popolari, non che siano lo stesso
    #     gusto: e' l'unico merge sbagliato che restava. Si azzera solo la coppia, non le righe.
    # (b) STESSO TITOLO NORMALIZZATO nello stesso medium (Scrubs 2001 vs 2026): legame forzato.
    try:
        _m = K.metadati()
        # NB: la regola "testa-testa" (due titoli entrambi popolari non fanno un interesse) e' stata
        # provata e RITIRATA: sul profilo reale azzera anche American History X + Leon e Flow + Il robot
        # selvaggio, perche' quasi tutti i film del profilo stanno in testa. Non e' la leva giusta.
        _tit = _m.get("TIT")
        if _tit is not None:
            _tn = [_norm_titolo(_tit[int(r)]) for r in righe_arr]
            S = np.array(S, copy=True)
            for _i in range(len(_tn)):
                for _j in range(_i + 1, len(_tn)):
                    if _tn[_i] and _tn[_i] == _tn[_j]:
                        S[_i, _j] = S[_j, _i] = 1.0
    except Exception:
        pass

    # VINCOLO LOCALE SULLE COLLECTION: due film della stessa saga devono stare insieme, sempre.
    # E' un vincolo sull'arco (S_ij = 1.0), non un moltiplicatore globale: il moltiplicatore x3/x6
    # univa gli Avatar ma gonfiava il gruppo attorno assorbendo Oppenheimer, Avengers e Harry Potter.
    if bool(_param("CLUSTERING_COLL_VINCOLO", True)):
        _coll_s = coll[righe_arr] if coll is not None else None
        if _coll_s is not None:
            _cs = np.asarray(_coll_s)
            _same = (_cs[:, None] == _cs[None, :]) & (_cs[:, None] > 0)
            if _same.any():
                S = np.array(S, dtype=np.float32, copy=True)
                S[_same] = 1.0
                _debug_cluster("coll-vincolo", coppie=int((np.triu(_same, 1)).sum()))

    # 2. PARTIZIONATORE (fase 2): Correlation Clustering (storico) oppure Leiden-CPM
    partizionatore = str(_param("CLUSTERING_PARTIZIONATORE", "correlation"))
    if partizionatore in ("leiden-cpm", "leiden"):
        # Leiden assegna OGNI nodo a una comunita': l'orfano di un passo sparisce per costruzione.
        valid = cluster_leiden_cpm(S)
        isolated = []
        _debug_cluster("partizionatore", tipo="leiden-cpm", comunita=[len(c) for c in valid])
    else:
        if metrica == "ancore":
            valid, isolated = cluster_ancore(
                S, tipi if tipi is not None else [None] * len(righe_arr),
                tau=float(_param("CLUSTERING_ANCORE_TAU", 0.16)),
            )
        else:
            valid, isolated = cluster_correlation(
                S,
                theta=theta_val,
                milp_max_comp=milp_max_comp,
                min_pair_guard=min_pair_guard,
            )

    _debug_cluster(
        "clustering",
        semi=n_seeds,
        theta=round(float(theta_val), 4),
        guardia=round(float(min_pair_guard), 4),
        cluster=[len(g) for g in valid],
        isolati=len(isolated),
        max_dim=max((len(g) for g in valid), default=0),
    )

    # 2b. Ticket 12: Pre-merge sulle saghe (union-find su COLL > 0, senza permesso alla coesione)
    coll_righe = coll[righe_arr] if coll is not None else None
    if metrica != "ancore" and bool(_param("CLUSTERING_PREMERGE_SAGHE", True)) and coll_righe is not None:
        valid, isolated, saga_merged_idx = premerge_saghe_senza_coesione(valid, isolated, coll_righe)
    else:
        saga_merged_idx = set()

    # ------------------------------------------------------------------------------------------
    # IBRIDO (11/12/2026): un passo per le righe, due passi come rete di soccorso.
    # Il clustering a un passo e' preciso ma sparso: sul profilo reale del proprietario isolava 27
    # semi su 41 (il 92% delle coppie non ha arco diretto nella top-100). La diffusione a due passi
    # da sola li recupera tutti ma unisce anche Oppenheimer e Totoro (badP 51,8% sul banco).
    # Qui i due passi agiscono SOLO sui semi rimasti isolati, e solo se il legame e' forte: cosi' si
    # recuperano gli orfani senza toccare le righe che il passo singolo ha gia' deciso.
    # ------------------------------------------------------------------------------------------
    if isolated and bool(_param("CLUSTERING_IBRIDO", True)):
        soglia_ibr = float(_param("CLUSTERING_IBRIDO_SOGLIA", 0.50))
        try:
            S2 = calcola_sim_diffusione(righe_arr, W_aff)
        except Exception:
            S2 = None
        if S2 is not None:
            restano: list[int] = []
            for iso in isolated:
                migliore, mig_val = None, 0.0
                for grp in valid:
                    val = float(np.mean(S2[iso, grp])) if grp else 0.0
                    if val > mig_val:
                        migliore, mig_val = grp, val
                if migliore is not None and mig_val >= soglia_ibr:
                    migliore.append(int(iso))
                else:
                    restano.append(int(iso))
            _debug_cluster("ibrido", soglia=soglia_ibr,
                           recuperati=len(isolated) - len(restano), restano=len(restano))
            isolated = restano

    # DOPPIO LUCCHETTO DI CATALOGO (solo semi FREDDI, solo aggancio a cluster esistenti).
    # Il catalogo non decide mai da solo: entra solo se il seme e' recente o quasi senza archi, stesso
    # medium/formato, e la similarita' keyword e' >= soglia. Mai per creare cluster nuovi.
    if isolated and metrica in ("ancore", "antihub") and bool(_param("CLUSTERING_LUCCHETTO_FREDDI", True)):
        _anni = K.metadati().get("ANNO")
        if _anni is not None and valid:
            _car = _carica_tfidf_keywords()
            if _car is not None:
                _names, _X = _car
                _sub = _X[np.asarray(righe_arr, dtype=np.int64)]
                _nn = np.sqrt(np.asarray(_sub.multiply(_sub).sum(axis=1)).ravel()); _nn[_nn <= 0] = 1.0
                _X = (sp.diags(1.0 / _nn) @ _sub).tocsr()
                _soglia_kw = float(_param("CLUSTERING_LUCCHETTO_SOGLIA", 0.20))
                _annate = np.asarray(_anni)[righe_arr]
                _restano: list[int] = []
                for _iso in isolated:
                    _freddo = int(_annate[_iso]) >= 2025
                    if not _freddo:
                        _restano.append(_iso); continue
                    _migliore, _val = None, 0.0
                    for _g in valid:
                        _v = float(np.mean([float(_X[_iso].multiply(_X[_j]).sum()) for _j in _g]))
                        if _v > _val: _migliore, _val = _g, _v
                    if _migliore is not None and _val >= _soglia_kw:
                        _migliore.append(_iso)
                    else:
                        _restano.append(_iso)
                _debug_cluster("lucchetto-freddi", recuperati=len(isolated) - len(_restano), restano=len(_restano))
                isolated = _restano

    # SOCCORSO DI CATALOGO: il seme resta isolato perche' nessun suo vicino forte e' a sua volta un seme?
    # Allora lo si aggancia per GENERE (keyword TMDB), non per co-visualizzazione. Misurato a occhio dal
    # proprietario: i 28 semi isolati del suo profilo formano 5 gruppi evidenti (isekai, anime dark '90,
    # sitcom, crime, fantasy) usando solo genere/epoca/formato.
    if isolated and bool(_param("CLUSTERING_SOCCORSO_CATALOGO", True)):
        soglia_cat = float(_param("CLUSTERING_SOCCORSO_SOGLIA", 0.20))
        Sc = calcola_sim_catalogo(righe_arr)
        if Sc is not None and valid:
            restano_c: list[int] = []
            for iso in isolated:
                migliore, mig_val = None, 0.0
                for grp in valid:
                    val = float(np.mean(Sc[iso, grp])) if grp else 0.0
                    if val > mig_val:
                        migliore, mig_val = grp, val
                if migliore is not None and mig_val >= soglia_cat:
                    migliore.append(int(iso))
                else:
                    restano_c.append(int(iso))
            _debug_cluster("soccorso-catalogo", soglia=soglia_cat,
                           recuperati=len(isolated) - len(restano_c), restano=len(restano_c))
            isolated = restano_c

    is_tiny_profile = n_seeds < TINY_PROFILE_FLOOR

    if not valid:
        if is_tiny_profile:
            # Profilo minuscolo (GAP 3, es. test con singolo seme): ciascun seme forma un gruppo
            raw_clusters: list[tuple[list[int], bool]] = [([i], False) for i in range(n_seeds)]
        else:
            return []
    else:
        # Valvola staple-diet split (> 25 semi) via Correlation Clustering con theta + 0.05
        raw_clusters = []
        for idx_g, grp in enumerate(valid):
            is_saga = idx_g in saga_merged_idx
            pieces = _staple_diet_split(
                S,
                grp,
                theta_val,
                staple_max,
                staple_delta,
                milp_max_comp,
                min_pair_guard,
            )
            for piece in pieces:
                piece_saga = is_saga and _contiene_stessa_saga(piece, coll_righe)
                raw_clusters.append((piece, piece_saga))

    _debug_cluster(
        "staple-diet",
        prima=[len(g) for g in valid],
        dopo=[len(p) for p, _ in raw_clusters],
        soglia_split=round(float(theta_val) + float(staple_delta), 4),
        scattato=any(len(g) > staple_max for g in valid),
    )

    # Nessun floor adattivo: minimo 2 semi per interesse (1 su profili minuscoli < 8 semi)
    min_cluster_size = 1 if is_tiny_profile else 2

    extra_info = _carica_tmdb_extra()
    kw_tuple = _carica_tfidf_keywords()
    kw_names, X_kw = kw_tuple if kw_tuple is not None else ([], None)

    def get_member_kws(r_idx: int) -> set[str]:
        return _get_member_kws(r_idx, kw_names, X_kw)

    def build_evidence(m_indices: list[int], solo_wl: bool = False) -> tuple[dict[str, Any], str]:
        return _build_cluster_evidence(
            m_indices,
            righe_arr=righe_arr,
            engine_keys=engine.keys,
            plays_arr=plays_arr,
            eta_arr=eta_arr,
            titles=titles,
            anime_flags=anime_flags,
            adult_flags=adult_flags,
            extra_info=extra_info,
            kw_names=kw_names,
            X_kw=X_kw,
            solo_watchlist=solo_wl,
        )

    # AMMISSIONE (fase 2): potatura per comunita' al posto della guardia di coesione, se accesa.
    # Le comunità bocciate NON spariscono: i loro semi tornano nel pool degli isolati, da cui il
    # soccorso puo' riprenderli (il bug spento in produzione il 12/12 faceva sparire i membri).
    usa_pota = bool(_param("CLUSTERING_AMMISSIONE_POTA", False))
    if usa_pota:
        era_saga = {tuple(sorted(m)): bool(u) for m, u in raw_clusters}
        tenute, pool_pota = ammetti_e_pota_cluster(S, [m for m, _ in raw_clusters])
        raw_clusters = [(m, era_saga.get(tuple(sorted(m)), False)) for m in tenute]
        isolated = sorted(set(isolated) | set(pool_pota))

    eligible_raw: list[dict[str, Any]] = []
    for m_indices, unito_per_saga in raw_clusters:
        sz = len(m_indices)
        if sz < min_cluster_size:
            continue
        # Eccezione dichiarata a §A.4 (Ticket 12): i cluster uniti dal pre-merge saghe non chiedono
        # permesso alla coesione. Con la potatura accesa l'ammissione e' gia' avvenuta sopra.
        if not unito_per_saga and not usa_pota and not _cluster_ammesso(S, m_indices, tipi, coh_pair_min, coh_min, coh_lib_min):
            continue
        solo_wl_raw = bool(tipi is not None and m_indices and all(_seme_solo_library(tipi[idx]) for idx in m_indices))
        ev, macro_med = build_evidence(m_indices, solo_wl=solo_wl_raw)
        nome_base, nome_fonte, conf, matched_entry = assegna_etichetta_cluster(ev)
        eligible_raw.append({
            "seeds": m_indices,
            "size": sz,
            "medium": macro_med,
            "nome": nome_base,
            "nome_fonte": nome_fonte,
            "conf": conf,
            "matched_entry": matched_entry.nome if (nome_fonte in FONTI_NOMINATE and matched_entry) else None,
            "unito_per_saga": unito_per_saga,
        })

    # Filtro o split per medium se richiesto con omogeneità rigorosa (nessuna eccezione)
    tassonomia_map = {e.nome: e for e in TASSONOMIA_36}
    shelves: list[Shelf] = []
    for item in eligible_raw:
        # Separa i semi per medium in modo rigoroso: ogni riga servita deve avere membri
        # rigorosamente omogenei rispetto al proprio medium (nessuna eccezione).
        raw_mov = [idx for idx in item["seeds"] if not engine.keys[righe_arr[idx]].startswith("tv:")]
        raw_ser = [idx for idx in item["seeds"] if engine.keys[righe_arr[idx]].startswith("tv:")]

        # Split sull'asse anime per le righe di medium movie (decisione del proprietario, 10/12):
        # i film anime formano una riga ad hoc e non si mescolano mai ai film live-action.
        def _split_movie_anime(mov_indices: list[int]) -> list[list[int]]:
            if not mov_indices or anime_flags is None:
                return [mov_indices] if mov_indices else []
            mov_live: list[int] = []
            mov_anime: list[int] = []
            for idx in mov_indices:
                r_idx = righe_arr[idx]
                if 0 <= r_idx < len(anime_flags) and bool(anime_flags[r_idx]):
                    mov_anime.append(idx)
                else:
                    mov_live.append(idx)
            gruppi: list[list[int]] = []
            if mov_live:
                gruppi.append(mov_live)
            if mov_anime:
                gruppi.append(mov_anime)
            return gruppi

        candidati_media: list[tuple[str, list[int], list[int], bool]] = []
        if medium == "movie":
            for grp_mov in _split_movie_anime(raw_mov):
                candidati_media.append(("movie", grp_mov, raw_ser, len(grp_mov) < len(raw_mov)))
        elif medium == "series":
            candidati_media = [("series", raw_ser, raw_mov, False)]
        else:
            # Policy P2 (Conditional): se il cluster possiede semi nel medium e raggiunge la dimensione minima
            for grp_mov in _split_movie_anime(raw_mov):
                candidati_media.append(("movie", grp_mov, raw_ser, len(grp_mov) < len(raw_mov)))
            candidati_media.append(("series", raw_ser, raw_mov, False))

        for m_type, raw_indices, other_indices, split_anime in candidati_media:
            if len(raw_indices) < min_cluster_size:
                continue

            m_indices = raw_indices

            solo_wl_med = bool(tipi is not None and m_indices and all(_seme_solo_library(tipi[idx]) for idx in m_indices))

            if split_anime:
                ev_side, _ = _build_cluster_evidence(
                    m_indices,
                    righe_arr=righe_arr,
                    engine_keys=engine.keys,
                    plays_arr=plays_arr,
                    eta_arr=eta_arr,
                    titles=titles,
                    anime_flags=anime_flags,
                    adult_flags=adult_flags,
                    extra_info=extra_info,
                    kw_names=kw_names,
                    X_kw=X_kw,
                    medium_override=m_type,
                    solo_watchlist=solo_wl_med,
                )
                nome_side, fonte_side, conf_side, entry_side = assegna_etichetta_cluster(ev_side)
                matched_side = (
                    entry_side.nome if (fonte_side in FONTI_NOMINATE and entry_side) else None
                )
            else:
                nome_side = item["nome"]
                fonte_side = item["nome_fonte"]
                conf_side = item["conf"]
                matched_side = item["matched_entry"]

            # Filtro semi esclusi se il cluster ha un'etichetta tassonomica con clausole di esclusione
            entry_obj = tassonomia_map.get(nome_side)
            if entry_obj and (entry_obj.excluded_keywords or entry_obj.excluded_languages):
                pruned_indices = []
                for s_idx in m_indices:
                    r = righe_arr[s_idx]
                    k_seme = engine.keys[r]
                    kws = get_member_kws(r)
                    lang = extra_info.get(k_seme, {}).get("orig_lang")
                    if entry_obj.excluded_languages and lang in entry_obj.excluded_languages:
                        continue
                    if entry_obj.excluded_keywords and any(k in entry_obj.excluded_keywords for k in kws):
                        continue
                    pruned_indices.append(s_idx)
                m_indices = pruned_indices

            if len(m_indices) < min_cluster_size:
                continue
            unito_per_saga_med = (
                bool(item.get("unito_per_saga"))
                and m_type == "movie"
                and (not split_anime or _contiene_stessa_saga(m_indices, coll_righe))
            )
            if metrica != "ancore" and not unito_per_saga_med and not _cluster_ammesso(S, m_indices, tipi, coh_pair_min, coh_min, coh_lib_min):
                continue

            m_sorted = sorted(m_indices, key=lambda idx: (-plays_arr[idx], _eta_ordinabile(eta_arr[idx])))
            top_seed_idx = m_sorted[0]
            top_row = righe_arr[top_seed_idx]
            top_key = engine.keys[top_row]
            top_tmdb_id = int(top_key.split(":")[1]) if ":" in top_key else top_row

            catalog_id = f"yaca_{top_tmdb_id}_{m_type}"

            # Dominant collection
            dom_coll = None
            if coll is not None:
                c_coll = coll[righe_arr[m_indices]]
                pos = [x for x in c_coll if x > 0]
                if pos:
                    dom_cid, dom_cnt = Counter(pos).most_common(1)[0]
                    if (dom_cnt / len(m_indices)) >= 0.5:
                        dom_coll = int(dom_cid)

            # Se il nome è un fallback 'Perché hai visto...', rigeneriamo il nome con i semi del medium specifico
            solo_wl_med = bool(tipi is not None and m_indices and all(_seme_solo_library(tipi[idx]) for idx in m_indices))
            nome_scaffale = nome_side
            if fonte_side == "perche_hai_visto":
                repr_titles = [str(titles[righe_arr[idx]]) for idx in m_sorted[:3]]
                if solo_wl_med:
                    if len(repr_titles) == 1:
                        nome_scaffale = f"Dalla tua lista: {repr_titles[0]}"
                    elif len(repr_titles) == 2:
                        nome_scaffale = f"Dalla tua lista: {repr_titles[0]} e {repr_titles[1]}"
                    elif len(repr_titles) >= 3:
                        nome_scaffale = f"Dalla tua lista: {repr_titles[0]}, {repr_titles[1]} e {repr_titles[2]}"
                else:
                    if len(repr_titles) == 1:
                        nome_scaffale = f"Perché hai visto {repr_titles[0]}"
                    elif len(repr_titles) == 2:
                        nome_scaffale = f"Perché hai visto {repr_titles[0]} e {repr_titles[1]}"
                    elif len(repr_titles) >= 3:
                        nome_scaffale = f"Perché hai visto {repr_titles[0]}, {repr_titles[1]} e {repr_titles[2]}"

            semi_rappresentativi = []
            for idx in m_sorted[:3]:
                r = righe_arr[idx]
                k_seme = engine.keys[r]
                semi_rappresentativi.append({
                    "tmdbId": int(k_seme.split(":")[1]) if ":" in k_seme else r,
                    "medium": m_type,
                    "titolo": str(titles[r]) if titles is not None else k_seme,
                    "anno": int(years[r]) if years is not None else 0,
                    "plays": float(plays_arr[idx]),
                    **({"eta_giorni": float(eta_arr[idx])} if not np.isnan(eta_arr[idx]) else {}),
                })

            semi_membri = []
            for idx in m_indices:
                r = righe_arr[idx]
                k_seme = engine.keys[r]
                semi_membri.append({
                    "tmdbId": int(k_seme.split(":")[1]) if ":" in k_seme else r,
                    "medium": m_type,
                    "titolo": str(titles[r]) if titles is not None else k_seme,
                    "anno": int(years[r]) if years is not None else 0,
                })

            is_anime_side = False
            if m_indices and anime_flags is not None:
                n_a = sum(
                    1 for idx in m_indices
                    if 0 <= righe_arr[idx] < len(anime_flags) and bool(anime_flags[righe_arr[idx]])
                )
                is_anime_side = (n_a / len(m_indices)) >= ANIME_SHELF_THRESHOLD

            sh = Shelf(
                catalog_id=catalog_id,
                nome=nome_scaffale,
                nome_fonte=fonte_side,
                confidenza=round(float(conf_side), 3),
                medium=m_type,
                semi_rappresentativi=semi_rappresentativi,
                semi_membri=semi_membri,
                anime=is_anime_side,
                size=len(m_indices),
                # Con età ignote (NaN) `min` restituirebbe NaN: si prende la più vecchia nota.
                min_eta=min((float(eta_arr[idx]) for idx in m_indices if not math.isnan(float(eta_arr[idx]))), default=float("inf")),
                matched_entry=matched_side,
                seeds_indices=m_indices,
                dom_coll=dom_coll,
                solo_watchlist=solo_wl_med,
                _other_indices=other_indices,
            )
            shelves.append(sh)

    return shelves


def unisci_cluster_tassonomia_identici(
    eligible: list[Shelf],
    righe_arr: np.ndarray,
    chiavi: list[str],
    plays_arr: np.ndarray,
    eta_arr: np.ndarray,
    cap: int = 40,
) -> list[Shelf]:
    """Unisce i cluster con identica etichetta tassonomica e medesimo medium prima del budget step, fino a cap.

    Args:
        eligible: Lista di scaffali candidati da clusters().
        righe_arr: Array degli indici di riga canonici per il profilo.
        chiavi: Lista delle chiavi item (es. 'movie:123', 'tv:456').
        plays_arr: Array dei play count per i semi.
        eta_arr: Array dei giorni di anzianità per i semi.
        cap: Dimensione massima ammessa per lo scaffale unito (default 40).

    Returns:
        Lista di scaffali con le etichette tassonomiche duplicate fuse fino a cap.
    """
    meta = K.metadati()
    titles = meta.get("TIT")
    years = meta.get("ANNO")

    tax_groups: dict[tuple[str, str], list[Shelf]] = defaultdict(list)
    other_clusters: list[Shelf] = []

    for sh in eligible:
        if sh.nome_fonte in FONTI_NOMINATE:
            tax_groups[(sh.nome, sh.medium)].append(sh)
        else:
            other_clusters.append(sh)

    merged: list[Shelf] = list(other_clusters)
    for (nome, m_med), sh_list in tax_groups.items():
        if len(sh_list) == 1:
            merged.append(sh_list[0])
            continue

        all_seeds: set[int] = set()
        for sh in sh_list:
            all_seeds.update(sh.seeds_indices)

        m_sorted = sorted(all_seeds, key=lambda idx: (-plays_arr[idx], _eta_ordinabile(eta_arr[idx])))
        capped_seeds = m_sorted[:cap]

        top_s = capped_seeds[0]
        top_r = righe_arr[top_s]
        top_k = chiavi[top_s]
        top_tid = int(top_k.split(":")[1]) if ":" in top_k else top_r
        cat_id = f"yaca_{top_tid}_{m_med}"

        semi_rappresentativi = []
        for idx in capped_seeds[:3]:
            r = righe_arr[idx]
            k_seme = chiavi[idx]
            semi_rappresentativi.append({
                "tmdbId": int(k_seme.split(":")[1]) if ":" in k_seme else r,
                "medium": m_med,
                "titolo": str(titles[r]) if titles is not None else k_seme,
                "anno": int(years[r]) if years is not None else 0,
                "plays": float(plays_arr[idx]),
                **({"eta_giorni": float(eta_arr[idx])} if not np.isnan(eta_arr[idx]) else {}),
            })

        semi_membri = []
        for idx in capped_seeds:
            r = righe_arr[idx]
            k_seme = chiavi[idx]
            semi_membri.append({
                "tmdbId": int(k_seme.split(":")[1]) if ":" in k_seme else r,
                "medium": m_med,
                "titolo": str(titles[r]) if titles is not None else k_seme,
                "anno": int(years[r]) if years is not None else 0,
            })

        merged_sh = Shelf(
            catalog_id=cat_id,
            nome=nome,
            nome_fonte="tassonomia",
            confidenza=max(s.confidenza for s in sh_list),
            medium=m_med,
            semi_rappresentativi=semi_rappresentativi,
            semi_membri=semi_membri,
            size=len(capped_seeds),
            min_eta=min(eta_arr[idx] for idx in capped_seeds),
            matched_entry=sh_list[0].matched_entry,
            seeds_indices=capped_seeds,
            dom_coll=sh_list[0].dom_coll,
        )
        merged.append(merged_sh)

    return merged


# ==============================================================================
# STEP 9 - 10: SELEZIONE GREEDY SUL BUDGET N ED ORDINAMENTO DISPLAY
# ==============================================================================

def _chiave_seme(item: Any) -> str:
    """La chiave di un seme, come e' arrivata — per poterla NOMINARE in un log.

    Non valida niente: serve solo a non lasciare anonimo uno scarto. Un conteggio dice che il
    buco esiste, il nome dice quale titolo lo ha aperto.
    """
    if isinstance(item, str):
        return item
    if isinstance(item, dict):
        k = item.get("key")
        if k:
            return str(k)
        tid = item.get("tmdbId") or item.get("tmdb_id")
        if tid is not None:
            pref = "tv" if item.get("medium") in ("tv", "series", "show") else "movie"
            return f"{pref}:{tid}"
        return ""
    if isinstance(item, (tuple, list)) and item:
        return str(item[0])
    return str(item)[:40]


def _tipo_forte(spec: Any) -> str | None:
    """Restituisce `'loved'` o `'liked'` se il seme porta un segnale forte esplicito, altrimenti `None`.

    Un seme di sola `library` o `watched` (o privo di tipo) restituisce `None`: una lista di
    desideri non è un gusto, e un singolo titolo visto senza segnale forte non giustifica una riga.
    Se coesistono più segnali (es. `["watched", "loved", "library"]`), prevale il segnale più forte.
    """
    segnali: set[str] = set()

    def _raccogli(val: Any) -> None:
        if val is None:
            return
        if isinstance(val, str):
            s = val.strip().lower()
            if s:
                segnali.add(s)
        elif isinstance(val, (list, tuple, set)):
            for elem in val:
                if isinstance(elem, dict):
                    _raccogli(elem.get("type", elem.get("tipo")))
                    if "signals" in elem:
                        _raccogli(elem.get("signals"))
                else:
                    _raccogli(elem)

    if isinstance(spec, dict):
        _raccogli(spec.get("tipo"))
        _raccogli(spec.get("tipi"))
        _raccogli(spec.get("signals"))
    elif isinstance(spec, (tuple, list)) and len(spec) >= 3:
        _raccogli(spec[2])

    if "loved" in segnali:
        return "loved"
    if "liked" in segnali:
        return "liked"
    return None


def _tipo_visto(spec: Any) -> str | None:
    """Restituisce `'watched'` se il seme e' un titolo visto senza segnale forte, altrimenti `None`.

    Serve SOLO al paracadute dei profili corti (vedi `MINIRIGHE_FLOOR_RIGHE`): su un profilo con
    meno di 5 righe, dopo i cluster restano semi isolati e senza di loro il profilo non riceve
    nulla. NON riapre la porta ai semi `library` (una lista di desideri non e' un gusto) e non
    tocca il comportamento dei profili pieni.
    """
    segnali: set[str] = set()

    def _raccogli(val: Any) -> None:
        if val is None:
            return
        if isinstance(val, str):
            x = val.strip().lower()
            if x:
                segnali.add(x)
        elif isinstance(val, (list, tuple, set)):
            for elem in val:
                if isinstance(elem, dict):
                    _raccogli(elem.get("type", elem.get("tipo")))
                    if "signals" in elem:
                        _raccogli(elem.get("signals"))
                else:
                    _raccogli(elem)

    if isinstance(spec, dict):
        _raccogli(spec.get("tipo"))
        _raccogli(spec.get("tipi"))
        _raccogli(spec.get("signals"))
    elif isinstance(spec, (tuple, list)) and len(spec) >= 3:
        _raccogli(spec[2])
    if "library" in segnali and "watched" not in segnali:
        return None
    return "watched" if "watched" in segnali else None


def scaffali(
    engine: Engine,
    semi: Sequence[Any],
    n: int = 8,
    medium: str | None = None,
    W_aff: sp.csr_matrix | None = None,
    label_merge: bool = False,
    cap: int = 60,
    cand_cap: int | None = None,
    weighted_support: bool = True,
    esclusi: Sequence[str] | None = None,
    tono: float = 0.0,
    complessita: float = 0.0,
    kids: bool = False,
    diagnostica: dict | None = None,
) -> list[Shelf]:
    """Genera gli scaffali serviti per il profilo spendendo il budget N per copertura (Steps 9-10).

    Args:
        engine: Istanza dell'Engine per calcolo raccomandazioni.
        semi: Lista di semi (possono essere dict TMDB, stringhe key o interi riga).
        n: Budget massimo di scaffali base da servire (default 8).
        medium: Filtro medium opzionale ("movie", "series").
        W_aff: Matrice non potata opzionale per l'affinità.
        label_merge: Se True, fonde i cluster con la stessa etichetta tassonomica prima del budget step.
        cap: Cap massimo di candidati per riga servita (default 60, ammessi tra 20 e cap).
        cand_cap: Alias esplicito per il cap dei candidati per riga (se None, usa cap).
        weighted_support: Se True, la selezione greedy e il rank supporto usano il peso/interazioni dei semi.
        esclusi: Lista di chiavi escluse dalle raccomandazioni.
        diagnostica: Dizionario opzionale che viene riempito con `{"semi_fuori_canone": [...],
            "semi_ricevuti": n}`. Serve a NOMINARE i semi scartati: prima sparivano senza lasciare
            traccia, e chi guarda solo titoli nuovi non sapeva perche' non arrivava nulla.

    Returns:
        Lista di oggetti `Shelf` ordinati per esposizione UI (righe primarie + controparti ammesse).
    """
    if cand_cap is None:
        cand_cap = cap
    # DUE cose diverse, e prima erano la stessa:
    #   · `lunghezza_riga` = quanti titoli escono nella riga servita (non cresce MAI: il cap
    #     anti-monopolio riordina, non allunga);
    #   · `cand_cap` = quanti candidati chiede la camminata. Con i cap attivi serve un margine,
    #     altrimenti un titolo scartato lascia un buco e la riga esce corta.
    lunghezza_riga = int(cand_cap)
    if cap_saga_attivo() or cap_regista_attivo():
        cand_cap = lunghezza_riga + int(getattr(_P, "DIVERSITA_CANDIDATI_EXTRA", 0))
    if not semi:
        return []

    # Risoluzione indici e metadati
    righe: list[int] = []
    eta_list: list[float] = []
    plays_list: list[float] = []
    chiavi: list[str] = []
    fuori_canone: list[str] = []
    # Le specifiche ORIGINALI dei semi entrati nel canone, allineate a `righe`. Servono alla camminata
    # di profilo: così il tipo di segnale (loved/liked/watched/library) viaggia fino a `pesi_semi` senza
    # doverlo re-interpretare qui — e senza il `peso` esplicito che lo scavalca.
    spec_validi: list[Any] = []

    for idx, s in enumerate(semi):
        r_idx = None
        s_eta = float("nan")  # età ignota: nessun fallback, l'indice non è una data
        s_plays = 1.0

        if isinstance(s, int):
            r_idx = s
        elif isinstance(s, str):
            r_idx = engine.row_of.get(s)
        elif isinstance(s, dict):
            k = s.get("key")
            if not k:
                tid = s.get("tmdbId") or s.get("tmdb_id")
                med = s.get("medium")
                if tid is not None:
                    pref = "tv" if med in ("tv", "series") else "movie"
                    k = f"{pref}:{int(tid)}"
            if k:
                r_idx = engine.row_of.get(k)
            if s.get("eta_giorni") is not None:
                s_eta = float(s["eta_giorni"])
            elif s.get("eta") is not None:
                s_eta = float(s["eta"])
            s_plays = float(s.get("plays", 1.0))

        if r_idx is not None and 0 <= r_idx < engine.n:
            righe.append(r_idx)
            eta_list.append(s_eta)
            plays_list.append(s_plays)
            chiavi.append(engine.keys[r_idx])
            spec_validi.append(s)
        else:
            # Il seme non e' nel canone: si conta E si nomina. Un conteggio senza il nome
            # dice che il buco esiste; il nome dice quale titolo lo ha aperto.
            fuori_canone.append(_chiave_seme(s))

    if diagnostica is not None:
        diagnostica["semi_ricevuti"] = len(semi)
        diagnostica["semi_fuori_canone"] = fuori_canone

    if not righe:
        return []

    righe_arr = np.asarray(righe, dtype=np.int64)
    plays_arr = np.asarray(plays_list, dtype=np.float32)
    eta_arr = np.asarray(eta_list, dtype=np.float32)

    # 1. Ottieni tutti i cluster ammissibili (Correlation Clustering + pre-merge saghe)
    eligible = clusters(
        engine,
        righe=righe_arr,
        medium=medium,
        eta=eta_list,
        plays=plays_list,
        W_aff=W_aff,
        tipi=spec_validi,
    )

    tutti_esclusi = set(chiavi) | set(esclusi or [])

    meta = K.metadati()
    titles = meta.get("TIT")
    years = meta.get("ANNO")
    anime_flags = meta.get("ANIME")

    def _calcola_anime(shelf: Shelf, parent_shelf: Shelf | None = None) -> bool:
        """Calcola se uno scaffale è a prevalenza schiacciante Anime (>= ANIME_SHELF_THRESHOLD).
        
        Usa il flag canon.metadati()['ANIME'] indicizzato per riga canonica.
        Se la controparte non possiede membri propri (in quanto generata direttamente dalla camminata
        dei semi primari), eredita lo stato anime dal primario generatore.
        """
        if shelf.semi_membri and anime_flags is not None:
            n_a = 0
            for sm in shelf.semi_membri:
                pref = "tv" if sm.get("medium") in ("tv", "series") else "movie"
                k = f"{pref}:{sm.get('tmdbId')}"
                r = engine.row_of.get(k)
                if r is not None and 0 <= r < len(anime_flags) and anime_flags[r]:
                    n_a += 1
            return (n_a / len(shelf.semi_membri)) >= ANIME_SHELF_THRESHOLD
        elif parent_shelf is not None:
            return bool(parent_shelf.anime)
        return False

    # LA CAMMINATA DEL PROFILO INTERO (tutti i semi, anche quelli che non hanno formato un cluster
    # e anche quelli dell'altro medium). Entra nel punteggio di OGNI riga col peso dichiarato
    # `PROFILO_PESO`: è così che «nessun seme va buttato» e che il cross-medium contribuisce senza
    # mescolare i medium nella riga (il filtro medium resta applicato dopo).
    r_profilo = None
    profilo_peso = float(_param("PROFILO_PESO", 0.0))
    if profilo_peso > 0.0:
        try:
            r_profilo = engine.diffusione(list(spec_validi))
        except Exception as exc:  # degradazione dichiarata: senza profilo le righe restano cluster-only
            print(f"[Scaffali] camminata di profilo non disponibile: {exc}", flush=True)
            r_profilo = None
    if r_profilo is None:
        profilo_peso = 0.0

    # ONE BATCHED WALK: prepara semi per tutti i candidati ammissibili (primari + controparti)
    # prima della selezione greedy, così top10_cands e titoli finali derivano dalla stessa camminata.
    #
    # Calcoliamo qui i pesi base (con PESO_LIBRARY = 0.5 per i semi in sola watchlist) e applichiamo
    # il cap di quota `WATCHLIST_QUOTA_MAX = 0.25` DENTRO ogni cluster (Ticket 09 / §D.15) dove si
    # costruisce il vettore di restart della riga. I cluster 100% library restano invariati.
    seed_weights, is_library_flags = _calcola_pesi_base_semi(
        engine, righe_arr, chiavi, plays_arr, spec_validi
    )

    def _semi_riga(indici) -> list[dict]:
        idx_list = list(indici)
        w_raw = [float(seed_weights[i]) for i in idx_list]
        lib_flags = [bool(is_library_flags[i]) for i in idx_list]
        w_capped = applica_cap_watchlist(w_raw, lib_flags)
        out = []
        for i, lib, w_eff in zip(idx_list, lib_flags, w_capped):
            spec = spec_validi[i] if i < len(spec_validi) else None
            voce = dict(spec) if isinstance(spec, dict) else {}
            voce["key"] = chiavi[i]
            if lib and voce.get("peso") is None:
                voce["peso"] = float(w_eff)
            out.append(voce)
        return out

    chosen: list[Shelf] = []
    covered_seeds: set[int] = set()

    if eligible:
        # Label-merge opzionale prima del budget step
        if label_merge:
            eligible = unisci_cluster_tassonomia_identici(
                eligible=eligible,
                righe_arr=righe_arr,
                chiavi=chiavi,
                plays_arr=plays_arr,
                eta_arr=eta_arr,
                cap=cap,
            )

        # 2. Consistenza intra-cluster: si usa la matrice S DELLA METRICA ATTIVA, non la borsa.
        # Prima qui si ricalcolava sempre `calcola_sim_affinity` (borsa): la selezione greedy e MMR
        # ordinavano quindi con la borsa anche quando il clustering usava grafo/antihub, e i due Avatar
        # tornavano a 0,18 nella fase che sceglie le righe. La borsa resta solo come ripiego.
        if W_aff is None:
            W_aff = carica_matrice_affinita()
        S = _ULTIMA_S if _ULTIMA_S is not None else calcola_sim_affinity(righe_arr, W_aff)

        for sh in eligible:
            sz = len(sh.seeds_indices)
            if sz >= 2:
                sub = S[np.ix_(sh.seeds_indices, sh.seeds_indices)]
                iu = np.triu_indices(sz, k=1)
                sh.consistenza = round(float(np.mean(sub[iu])), 4)
            else:
                sh.consistenza = 0.0

        # Pesi semi per eventuale modalità weighted_support (già calcolati sopra con PESO_LIBRARY)
        if weighted_support:
            for sh in eligible:
                sh.weighted_support = float(sum(seed_weights[idx] for idx in sh.seeds_indices))
        else:
            seed_weights = np.ones(len(righe_arr), dtype=float)

        # Precalcolo ranghi per combined rank display (compatibilita' diagnostica)
        eligible.sort(key=lambda x: x.min_eta)
        for r_idx, item in enumerate(eligible):
            item._r_rec = r_idx + 1

        if weighted_support:
            eligible.sort(key=lambda x: (-getattr(x, "weighted_support", float(x.size)), -x.consistenza))
        else:
            eligible.sort(key=lambda x: (-x.size, -x.consistenza))

        for r_idx, item in enumerate(eligible):
            item._r_sup = r_idx + 1
            item.r_comb = round((item._r_rec + item._r_sup) / 2.0, 1)

        # Restringi ai candidati top-K per massa (proxy con catalogo identico verificato per budget n)
        K_tax = max(16, 2 * n)
        K_perche = max(8, n)
        tax_cands = [s for s in eligible if s.nome_fonte in FONTI_NOMINATE][:K_tax]
        perche_cands = [s for s in eligible if s.nome_fonte == "perche_hai_visto"][:K_perche]
        eligible_cands = tax_cands + perche_cands
        if weighted_support:
            eligible_cands.sort(key=lambda x: (-getattr(x, "weighted_support", float(x.size)), -x.consistenza))
        else:
            eligible_cands.sort(key=lambda x: (-x.size, -x.consistenza))

        def _filtro_anime_camminata(shelf: Shelf, med_target: str | None = None) -> bool | str:
            is_a = _calcola_anime(shelf)
            m_target = med_target or shelf.medium
            if m_target == "movie":
                return True if is_a else "exclude"
            return is_a

        for sh in eligible_cands:
            sh.anime = _calcola_anime(sh)

        # Evita che una libreria enorme occupi tutto il budget del selettore submodulare prima
        # della selezione: al più WATCHLIST_RIGHE_MAX candidati 100% library accedono al budget.
        max_wl_cands = int(_param("WATCHLIST_RIGHE_MAX", 3))
        if max_wl_cands >= 0:
            filtered_cands: list[Shelf] = []
            wl_cnt = 0
            for sh_c in eligible_cands:
                if _scaffale_solo_watchlist(sh_c, spec_validi):
                    if wl_cnt >= max_wl_cands:
                        continue
                    wl_cnt += 1
                filtered_cands.append(sh_c)
            eligible_cands = filtered_cands

        batch_semi_primaries = [_semi_riga(sh.seeds_indices) for sh in eligible_cands]
        batch_medium_primaries = [sh.medium for sh in eligible_cands]
        batch_anime_primaries = [_filtro_anime_camminata(sh) for sh in eligible_cands]

        m_cands = len(eligible_cands)
        if medium is None:
            batch_semi_counterparts = [_semi_riga(sh.seeds_indices) for sh in eligible_cands]
            batch_medium_counterparts = ["series" if sh.medium == "movie" else "movie" for sh in eligible_cands]
            batch_anime_counterparts = [
                _filtro_anime_camminata(sh, med_target=c_med)
                for sh, c_med in zip(eligible_cands, batch_medium_counterparts)
            ]
            all_batch_semi = batch_semi_primaries + batch_semi_counterparts
            all_batch_medium = batch_medium_primaries + batch_medium_counterparts
            all_batch_anime = batch_anime_primaries + batch_anime_counterparts
        else:
            all_batch_semi = batch_semi_primaries
            all_batch_medium = batch_medium_primaries
            all_batch_anime = batch_anime_primaries

        # CONTRIBUTO FUZZY DEGLI ORFANI (parametro, spento di default).
        # Un seme che non e' entrato in nessun cluster non contribuiva a nulla. Qui entra nell'avvio PPR
        # dei cluster esistenti con un peso proporzionale alla similarita' DI CATALOGO (il grafo, per un
        # orfano, e' ~0 per definizione) e a un tetto per tipo di segnale. Solo i primi 2 cluster per seme;
        # sotto la soglia il seme non vota. I `library` sono esclusi: una voglia non e' un gusto.
        # orfani = semi che non stanno in NESSUN candidato ammissibile (posizioni nella lista dei semi)
        _coperti: set[int] = set()
        for _g in eligible_cands:
            _coperti.update(int(_i) for _i in (getattr(_g, "seeds_indices", []) or []))
        _orfani_local = [i for i in range(len(chiavi)) if i not in _coperti]
        if bool(_param("CLUSTERING_ORFANI_FUZZY", False)) and _orfani_local and all_batch_semi:
            try:
                _car_f = _carica_tfidf_keywords()
                _sog = float(_param("CLUSTERING_ORFANI_SOGLIA", 0.15))
                _cap = {"loved": 0.35, "liked": 0.35, "watched": 0.15}
                _peso = {"loved": 1.0, "liked": 0.8, "watched": 0.5}
                if _car_f is not None:
                    _Xf = _car_f[1][righe_arr]
                    _nn = np.sqrt(np.asarray(_Xf.multiply(_Xf).sum(axis=1)).ravel()); _nn[_nn <= 0] = 1.0
                    _Xf = (sp.diags(1.0 / _nn) @ _Xf).tocsr()
                    for _iso in _orfani_local:
                        _tf = _tipo_forte(spec_validi[_iso])
                        if _tf not in _cap:
                            continue
                        _modo = str(_param("CLUSTERING_ORFANI_MODO", "profilo"))
                        _mu = []
                        for _g in eligible_cands:
                            _idx = [int(j) for j in _g.seeds_indices if 0 <= int(j) < _Xf.shape[0]]
                            if not _idx:
                                continue
                            if _modo == "profilo":
                                # profilo del cluster: si SOMMANO le keyword dei membri (unione pesata), non
                                # si mediano i coseni a coppie. Una keyword rara del tema condivisa da uno solo
                                # dei membri conta: e' la variante giusta quando i membri sono pochi.
                                _prof = _Xf[_idx].sum(axis=0)
                                _n = float(np.sqrt(float(_prof.multiply(_prof).sum())))
                                _v = float(_Xf[_iso].multiply(_prof).sum()) / _n if _n > 0 else 0.0
                            elif _modo == "max":
                                _v = max(float(_Xf[_iso].multiply(_Xf[_j]).sum()) for _j in _idx)
                            else:
                                _v = float(np.mean([float(_Xf[_iso].multiply(_Xf[_j]).sum()) for _j in _idx]))
                            _mu.append((_v, _g))
                        _mu.sort(key=lambda x: -x[0])
                        for _v, _g in _mu[:2]:
                            if _v < _sog:
                                continue
                            _pos = eligible_cands.index(_g)
                            if _pos < 0 or _pos >= len(all_batch_semi):
                                continue
                            _sk = chiavi[_iso]
                            _w = _peso[_tf] * min(_v, 1.0) * _cap[_tf]
                            all_batch_semi[_pos].append({"key": _sk, "peso": _w, "tipo": _tf})
                        _debug_cluster("orfani-fuzzy", seme=_iso, voti=[round(x, 3) for x, _ in _mu[:2]])
            except Exception as _e:
                _debug_cluster("orfani-fuzzy-errore", messaggio=str(_e)[:80])

        # UNA sola esecuzione PPR batched per tutti i candidati ammissibili
        all_recs = engine.raccomanda_multi(
            all_batch_semi,
            cap=cand_cap,
            medium=all_batch_medium,
            esclusi=tutti_esclusi,
            tono=tono,
            complessita=complessita,
            anime=all_batch_anime,
            kids=kids,
            base=r_profilo,
            base_peso=profilo_peso,
        )

        # Assegna titoli diversificati e top-20 RBO keys ai candidati dall'unico batched PPR
        for i, sh in enumerate(eligible_cands):
            sh.titoli = _diversifica_titoli(engine, all_recs[i], lunghezza_riga, titoli_testo=titles)
            sh.top20_keys = _top20_keys(sh.titoli)
            sh.top10_cands = set(sh.top20_keys[:10])
            sh._core_seeds_indices = list(sh.seeds_indices)
            if medium is None:
                sh._recs_counterpart = all_recs[m_cands + i]

        # Step 10 (Ticket 05 + Ticket 08): Selezione submodulare greedy con RBO sui top-20 diversificati
        # e stopping su guadagno marginale (`SELEZIONE_TAU_STOP`).
        rbo_p = float(_param("ACCORPA_RBO_P", 0.85))
        rbo_hard = float(_param("ACCORPA_RBO_HARD", 0.45))
        rbo_fusione = float(_param("ACCORPA_RBO_FUSIONE", 0.40))
        tau_stop = float(_param("SELEZIONE_TAU_STOP", 0.04))

        def _label_dedup(sh: Shelf) -> str | None:
            base_lbl = sh.matched_entry or (sh.nome if sh.nome_fonte in FONTI_NOMINATE else None)
            if base_lbl and sh.medium == "movie" and sh.anime:
                return f"{base_lbl}::anime"
            return base_lbl

        cand_objs: list[CandidateShelf] = []
        for idx_c, sh in enumerate(eligible_cands):
            label_c = _label_dedup(sh)
            has_strong = any(
                _tipo_forte(spec_validi[s_i]) is not None
                for s_i in sh.seeds_indices
                if 0 <= s_i < len(spec_validi)
            )
            is_sing_loved = (
                len(sh.seeds_indices) == 1
                and 0 <= sh.seeds_indices[0] < len(spec_validi)
                and _tipo_forte(spec_validi[sh.seeds_indices[0]]) is not None
            )
            eta_d = 365.0 if (math.isnan(sh.min_eta) or math.isinf(sh.min_eta)) else float(sh.min_eta)
            cand_objs.append(
                CandidateShelf(
                    idx=idx_c,
                    seed_ids=tuple(sh.seeds_indices),
                    cohesion=float(sh.consistenza),
                    medium=sh.medium,
                    label=label_c,
                    dom_coll=sh.dom_coll,
                    top_items=sh.top20_keys,
                    is_singleton_loved=is_sing_loved,
                    has_strong_signal=has_strong,
                    min_eta_days=eta_d,
                )
            )

        selected_pos, _ = _select_shelves_greedy_impl(
            candidates=cand_objs,
            seed_weights=seed_weights,
            budget=int(n),
            hard_overlap=rbo_hard,
            min_marginal_gain=tau_stop,
            rbo_p=rbo_p,
        )

        selected_pos_set = set(selected_pos)
        chosen = [eligible_cands[p] for p in selected_pos]
        for sh in chosen:
            covered_seeds.update(sh.seeds_indices)

        # Accorpamento post-selezione di sola attribuzione (Ticket 08 / §C.11-C.12):
        # un solo round senza transitivita' sulle righe scartate vicine (RBO >= ACCORPA_RBO_FUSIONE).
        locked_host_ids: set[int] = set()
        locked_guest_pos: set[int] = set()
        attrib_pairs: list[tuple[float, int, Shelf]] = []
        for u_pos, u_sh in enumerate(eligible_cands):
            if u_pos in selected_pos_set:
                continue
            for h_sh in chosen:
                if h_sh.medium != u_sh.medium:
                    continue
                val = rbo_top(u_sh.top20_keys, h_sh.top20_keys, p=rbo_p)
                if val >= rbo_fusione:
                    attrib_pairs.append((val, u_pos, h_sh))
        attrib_pairs.sort(key=lambda item: (-item[0], item[1]))
        for _, u_pos, h_sh in attrib_pairs:
            if u_pos in locked_guest_pos or id(h_sh) in locked_host_ids:
                continue
            u_sh = eligible_cands[u_pos]
            _attribuisci_accorpamento(h_sh, u_sh)
            covered_seeds.update(u_sh.seeds_indices)
            locked_guest_pos.add(u_pos)
            locked_host_ids.add(id(h_sh))
    else:
        seed_weights = np.ones(len(righe_arr), dtype=float)
        rbo_p = float(_param("ACCORPA_RBO_P", 0.85))

    if chosen and diagnostica is not None:
        diagnostica["semi_ignorati"] = [chiavi[i] for i in range(len(chiavi)) if i not in covered_seeds]
        diagnostica["profilo_walk"] = r_profilo is not None

    # ==========================================================================================
    # MINI-RIGHE PER SEMI `loved`/`liked` ISOLATI (Ticket 04a):
    # I segnali forti che restano fuori da ogni riga scelta ricevono una mini-riga dedicata
    # (`MINIRIGHE_CAP` = 20 titoli, max `MINIRIGHE_MAX` = 3 per profilo, dentro il budget `n` e
    # in coda all'ordinamento). I semi `library` o `watched` isolati NON generano mini-riga.
    # ==========================================================================================
    max_minirighe = int(_param("MINIRIGHE_MAX", 3))
    cap_miniriga = int(_param("MINIRIGHE_CAP", 20))
    # PARACADUTE PER I PROFILI CORTI (sostituisce la vecchia passata `RESIDUI_*`, che funzionava
    # solo grazie a un bug: `is_tiny_profile` scattava sul sottoinsieme residuo, portava
    # `min_cluster_size` a 1 e creava righe singleton da un seme `watched`). Qui la regola e'
    # esplicita e dichiarata: se il profilo ha prodotto meno di `MINIRIGHE_FLOOR_RIGHE` righe, anche
    # i semi `watched` isolati (mai `library`) possono ricevere una mini-riga, con nome onesto
    # "Perché hai visto X". Sui profili pieni non cambia nulla.
    floor_righe = int(_param("MINIRIGHE_FLOOR_RIGHE", 5))
    consenti_visti = len(chosen) < floor_righe
    posti_liberi = max(0, int(n) - len(chosen))
    quota_minirighe = min(max_minirighe, posti_liberi)

    if quota_minirighe > 0 and cap_miniriga > 0:
        semi_in_chosen = set(covered_seeds) | {idx for sh in chosen for idx in sh.seeds_indices}
        chiavi_in_chosen = {chiavi[idx] for idx in semi_in_chosen}
        seen_catalog_ids = {sh.catalog_id for sh in chosen}

        candidati_mini: list[tuple[tuple[int, float, float, int], int, str, str, int]] = []
        chiavi_mini_viste: set[str] = set()
        for i in range(len(chiavi)):
            if i in semi_in_chosen or chiavi[i] in chiavi_in_chosen or chiavi[i] in chiavi_mini_viste:
                continue
            m_type = "series" if chiavi[i].startswith("tv:") else "movie"
            if medium is not None and m_type != medium:
                continue
            tipo_f = _tipo_forte(spec_validi[i])
            if tipo_f is None:
                if not consenti_visti:
                    continue
                tipo_f = _tipo_visto(spec_validi[i])
                if tipo_f is None:
                    continue
            r_row = righe_arr[i]
            t_id = int(chiavi[i].split(":")[1]) if ":" in chiavi[i] else int(r_row)
            cat_id = f"yaca_{t_id}_{m_type}"
            if cat_id in seen_catalog_ids:
                continue
            chiavi_mini_viste.add(chiavi[i])
            prio = {"loved": 0, "liked": 1, "watched": 2}[tipo_f]
            chiave_ord = (prio, -float(plays_arr[i]), _eta_ordinabile(eta_arr[i]), i)
            candidati_mini.append((chiave_ord, i, tipo_f, m_type, t_id))

        if candidati_mini:
            candidati_mini.sort(key=lambda x: x[0])
            mini_cands: list[Shelf] = []
            for _, i, tipo_f, m_type, t_id in candidati_mini:
                r_row = righe_arr[i]
                titolo_seme = str(titles[r_row]) if titles is not None else chiavi[i]
                anno_seme = int(years[r_row]) if years is not None else 0
                prefisso_nome = {
                    "loved": "Perché hai amato",
                    "liked": "Perché ti è piaciuto",
                    "watched": "Perché hai visto",
                }[tipo_f]
                nome_mini = f"{prefisso_nome} {titolo_seme}"
                cat_id = f"yaca_{t_id}_{m_type}"
                eta_val = float(eta_arr[i])
                semi_rep = [{
                    "tmdbId": t_id,
                    "medium": m_type,
                    "titolo": titolo_seme,
                    "anno": anno_seme,
                    "plays": float(plays_arr[i]),
                    **({"eta_giorni": eta_val} if not math.isnan(eta_val) else {}),
                }]
                semi_mem = [{
                    "tmdbId": t_id,
                    "medium": m_type,
                    "titolo": titolo_seme,
                    "anno": anno_seme,
                }]
                sh_mini = Shelf(
                    catalog_id=cat_id,
                    nome=nome_mini,
                    nome_fonte="perche_hai_visto",
                    confidenza=0.0,
                    medium=m_type,
                    semi_rappresentativi=semi_rep,
                    semi_membri=semi_mem,
                    size=1,
                    min_eta=eta_val if not math.isnan(eta_val) else float("inf"),
                    matched_entry=None,
                    seeds_indices=[i],
                    is_miniriga=True,
                )
                sh_mini.anime = _calcola_anime(sh_mini)
                mini_cands.append(sh_mini)

            mini_lunghezza = min(lunghezza_riga, cap_miniriga)
            mini_extra = int(getattr(_P, "DIVERSITA_CANDIDATI_EXTRA", 0)) if (cap_saga_attivo() or cap_regista_attivo()) else 0
            mini_cand_cap = mini_lunghezza + mini_extra

            mini_recs = engine.raccomanda_multi(
                [_semi_riga(sh.seeds_indices) for sh in mini_cands],
                cap=mini_cand_cap,
                medium=[sh.medium for sh in mini_cands],
                esclusi=tutti_esclusi,
                tono=tono,
                complessita=complessita,
                anime=[
                    (True if sh.anime else "exclude") if sh.medium == "movie" else sh.anime
                    for sh in mini_cands
                ],
                kids=kids,
                base=r_profilo,
                base_peso=profilo_peso,
            )

            mini_accettate = 0
            for sh_mini, recs in zip(mini_cands, mini_recs):
                if mini_accettate >= quota_minirighe:
                    break
                # ATTENZIONE: qui `titolo_seme` e' una variabile STALE del ciclo che ha costruito i
                # candidati (l'ultima valutata, non quella di questa riga) — con quella il seme
                # "Cashback" entrava nella propria riga. Il nome della mini-riga e' costruito come
                # "<prefisso> <titolo del seme>", quindi il seme si ricava da li'.
                nome_seme = str(getattr(sh_mini, "nome", "") or "")
                for _pfx in ("Perché hai visto ", "Perché hai amato ", "Perché ti è piaciuto "):
                    if nome_seme.startswith(_pfx):
                        nome_seme = nome_seme[len(_pfx):]
                        break
                titoli_mini = _diversifica_titoli(
                    engine, recs, mini_lunghezza,
                    titoli_semi_esclusi=(nome_seme,) if nome_seme else (),
                    titoli_testo=titles,
                )
                if not titoli_mini:
                    continue
                sh_mini.titoli = titoli_mini
                sh_mini.top20_keys = _top20_keys(sh_mini.titoli)
                sh_mini.top10_cands = set(sh_mini.top20_keys[:10])
                chosen.append(sh_mini)
                mini_accettate += 1

    if not chosen:
        return []

    # Naming finale sulle righe servite (escluse le mini-righe). Quattro fonti confrontate sullo
    # stesso metro, non in ordine fisso (vedi `tassonomia.assegna_etichetta_cluster`):
    #   1. `saga` (collezione TMDB visibile in testa e con almeno due semi)
    #   2. `keyword` (parole chiave condivise sui primi NAMING_KW_TOP_TITOLI=8 titoli di testa)
    #   3. `tassonomia` (voci curate, test binomiale su semi + titoli serviti)
    #   4. `perche_hai_visto` (astensione onesta, formula variabile e corta)
    # Assegnato DOPO la selezione in un passaggio unico con deduplica per copertura decrescente.
    extra_info_naming = _carica_tmdb_extra()
    kw_tuple_naming = _carica_tfidf_keywords()
    kw_names_naming, X_kw_naming = kw_tuple_naming if kw_tuple_naming is not None else ([], None)
    adult_flags = meta.get("ADULTO")
    coll_arr = meta.get("COLL")
    n_top_kw = int(_param("NAMING_KW_TOP_TITOLI", 8))
    fasce_arr = getattr(engine, "fasce", None)
    if fasce_arr is None:
        vot_meta = meta.get("VOT")
        if vot_meta is not None and len(vot_meta) == engine.n:
            fasce_arr = K.fasce(vot_meta)

    naming_proposals: list[tuple[tuple[int, float, float, float, int], Shelf, dict[str, Any]]] = []
    for idx_pos, sh in enumerate(chosen):
        sh.solo_watchlist = _scaffale_solo_watchlist(sh, spec_validi)
        if getattr(sh, "is_miniriga", False) or not sh.seeds_indices:
            continue
        titoli_kws: list[set[str]] = []
        titoli_fasce: list[int] = []
        titoli_coll: list[int] = []
        titoli_testi: list[str] = []
        if X_kw_naming is not None:
            for tit in sh.titoli[:n_top_kw]:
                r_t = engine.row_of.get(tit.get("key", ""))
                if r_t is not None and 0 <= int(r_t) < engine.n:
                    ri = int(r_t)
                    titoli_kws.append(_get_member_kws(ri, kw_names_naming, X_kw_naming))
                    f_val = int(fasce_arr[ri]) if fasce_arr is not None and ri < len(fasce_arr) else 1
                    titoli_fasce.append(f_val)
                    # testa della riga: collezione TMDB (per la regola saga) e titolo leggibile
                    titoli_coll.append(int(coll_arr[ri]) if coll_arr is not None else 0)
                    titoli_testi.append(str(titles[ri]) if titles is not None else "")
        ev_sh, _ = _build_cluster_evidence(
            getattr(sh, "_core_seeds_indices", sh.seeds_indices),
            righe_arr=righe_arr,
            engine_keys=engine.keys,
            plays_arr=plays_arr,
            eta_arr=eta_arr,
            titles=titles,
            anime_flags=anime_flags,
            adult_flags=adult_flags,
            extra_info=extra_info_naming,
            kw_names=kw_names_naming,
            X_kw=X_kw_naming,
            medium_override=sh.medium,
            titoli_kws=titoli_kws,
            titoli_fasce=titoli_fasce,
            solo_watchlist=sh.solo_watchlist,
            coll=coll_arr,
            titoli_coll=titoli_coll,
            titoli_testi=titoli_testi,
        )
        _, fonte_p, conf_p, _ = assegna_etichetta_cluster(ev_sh)
        prio_key = (
            1 if fonte_p in FONTI_NOMINATE else 0,
            float(conf_p),
            float(getattr(sh, "weighted_support", float(sh.size))),
            float(sh.consistenza),
            -idx_pos,
        )
        naming_proposals.append((prio_key, sh, ev_sh))

    naming_proposals.sort(key=lambda item: item[0], reverse=True)
    nomi_gia_usati: set[str] = {
        c.nome for c in chosen if getattr(c, "is_miniriga", False) and c.nome
    }
    for _, sh, ev_sh in naming_proposals:
        nome_fin, fonte_fin, conf_fin, entry_fin = assegna_etichetta_cluster(
            ev_sh, nomi_gia_usati=nomi_gia_usati
        )
        sh.nome = nome_fin
        sh.nome_display = nome_fin
        sh.nome_fonte = fonte_fin
        sh.confidenza = round(float(conf_fin), 3)
        sh.matched_entry = entry_fin.nome if entry_fin is not None else None
        nomi_gia_usati.add(nome_fin)

    # Step 9 (Ticket 05): Ordinamento per esposizione UI via Utility-MMR (§B.8):
    # U(r) = (0.40*W_sig_norm + 0.30*coesione + 0.20*exp(-min_eta/45)) / 0.90
    # poi MMR rispetto agli ultimi 2 slot piazzati con `MMR_GAMMA`. Il nome non è un termine di
    # questa formula: la recenza sì (13/12/2026). Le mini-righe restano in coda, come da disegno.
    mini_shelves = [c for c in chosen if getattr(c, "is_miniriga", False)]
    # UNA SOLA PASSATA. Prima erano due (`nominate` poi `senza nome`): cosi' il nome decideva
    # l'ordine della home. Ora l'ordine lo decide l'utilità, che pesa segnale, coesione e recenza
    # (`_utilita_intrinseca_scaffale`); le mini-righe restano in coda, come da disegno.
    non_mini_shelves = [c for c in chosen if not getattr(c, "is_miniriga", False)]
    if non_mini_shelves:
        max_w_sig = max(
            (_peso_non_watchlist_scaffale(sh, seed_weights, spec_validi) for sh in non_mini_shelves),
            default=0.0,
        )
        utilities = {
            id(sh): _utilita_intrinseca_scaffale(sh, seed_weights, spec_validi, max_w_sig)
            for sh in non_mini_shelves
        }
        mmr_gamma = float(_param("MMR_GAMMA", 0.30))
        ordered_shelves = ordina_scaffali_mmr(
            non_mini_shelves, utilities, gamma_mmr=mmr_gamma, rbo_p=rbo_p, window=2
        ) + mini_shelves
    else:
        ordered_shelves = mini_shelves

    ordered_shelves = _applica_tetto_righe_watchlist(ordered_shelves, spec_validi)

    all_served: list[Shelf] = []
    if medium is None:
        for sh in ordered_shelves:
            sh.anime = _calcola_anime(sh)
            recs_c = getattr(sh, "_recs_counterpart", [])
            c_med = "series" if sh.medium == "movie" else "movie"

            top1_p = sh.titoli[0]["punteggio"] if sh.titoli else 0.0
            top1_c = recs_c[0]["punteggio"] if recs_c else 0.0
            ratio = (top1_c / top1_p) if top1_p > 0 else 0.0

            if ratio >= TAU_CONTROPARTE and recs_c:
                other_indices = getattr(sh, "_other_indices", [])
                other_members = []
                other_rep = []
                if other_indices:
                    other_sorted = sorted(other_indices, key=lambda idx: (-plays_arr[idx], _eta_ordinabile(eta_arr[idx])))
                    for idx in other_sorted:
                        r = righe_arr[idx]
                        k_seme = engine.keys[r]
                        other_members.append({
                            "tmdbId": int(k_seme.split(":")[1]) if ":" in k_seme else r,
                            "medium": c_med,
                            "titolo": str(titles[r]) if titles is not None else k_seme,
                            "anno": int(years[r]) if years is not None else 0,
                        })
                    for idx in other_sorted[:3]:
                        r = righe_arr[idx]
                        k_seme = engine.keys[r]
                        other_rep.append({
                            "tmdbId": int(k_seme.split(":")[1]) if ":" in k_seme else r,
                            "medium": c_med,
                            "titolo": str(titles[r]) if titles is not None else k_seme,
                            "anno": int(years[r]) if years is not None else 0,
                            "plays": float(plays_arr[idx]),
                            **({"eta_giorni": float(eta_arr[idx])} if not np.isnan(eta_arr[idx]) else {}),
                        })

                cat_prefix = sh.catalog_id.rsplit("_", 1)[0]
                sh_c = Shelf(
                    catalog_id=f"{cat_prefix}_{c_med}",
                    nome=sh.nome,
                    nome_fonte=sh.nome_fonte,
                    confidenza=sh.confidenza,
                    medium=c_med,
                    semi_rappresentativi=other_rep,
                    semi_membri=other_members,
                    size=len(other_indices),
                    min_eta=sh.min_eta,
                    matched_entry=sh.matched_entry,
                    seeds_indices=other_indices,
                    dom_coll=sh.dom_coll,
                    solo_watchlist=(
                        all(_seme_solo_library(spec_validi[idx]) for idx in other_indices if 0 <= idx < len(spec_validi))
                        if other_indices
                        else sh.solo_watchlist
                    ),
                    _ratio=ratio,
                )
                sh_c.titoli = _diversifica_titoli(engine, recs_c, lunghezza_riga, titoli_testo=titles)
                sh_c.anime = _calcola_anime(sh_c, parent_shelf=sh)

                # DEFECT 2: Il suffisso medium viene aggiunto SOLO quando la controparte esiste nel set servito
                sh.nome_display = f"{sh.nome} ({'film' if sh.medium == 'movie' else 'serie'})"
                sh_c.nome_display = f"{sh_c.nome} ({'film' if c_med == 'movie' else 'serie'})"

                # DEFECT 1: Adiacenza immediata (primario seguito immediatamente dalla sua controparte)
                all_served.append(sh)
                all_served.append(sh_c)
            else:
                # Nessuna controparte servita: nome pulito senza suffisso
                sh.nome_display = sh.nome
                all_served.append(sh)
    else:
        # Filtro medium specifico: solo primari già materializzati
        for sh in ordered_shelves:
            sh.anime = _calcola_anime(sh)
            sh.nome_display = sh.nome
            all_served.append(sh)

    if medium is None:
        all_served = _applica_tetto_righe_watchlist(all_served, spec_validi)
        all_served = all_served[:MAX_SCAFFALI_SERVITI]
        prefix_counts = Counter(sh.catalog_id.rsplit("_", 1)[0] for sh in all_served)
        for sh in all_served:
            if prefix_counts[sh.catalog_id.rsplit("_", 1)[0]] < 2:
                sh.nome_display = sh.nome

        # DUE RIGHE DIVERSE (una film, una serie) CON LO STESSO NOME, NELLA STESSA HOME.
        # In `modo_generale` il client manda `medium: null` e film e serie convivono: il suffisso
        # qui sopra copre solo le controparti dirette (ratio >= TAU_CONTROPARTE), non due righe
        # INDIPENDENTI che hanno preso la stessa etichetta (es. "Sitcom" su un film e su una serie).
        # Senza questo, `name_dup_rate = 0%` vale solo per le richieste di un medium singolo e non
        # per la Home reale in modo generale (correzione del Senior, 10/12/2026).
        _media_per_nome: dict[str, set[str]] = defaultdict(set)
        for sh in all_served:
            _media_per_nome[sh.nome_display].add(sh.medium)
        for sh in all_served:
            if len(_media_per_nome[sh.nome_display]) > 1:
                _etichetta = "film" if sh.medium == "movie" else "serie"
                if not sh.nome_display.endswith(f" ({_etichetta})"):
                    sh.nome_display = f"{sh.nome_display} ({_etichetta})"
    else:
        all_served = all_served[:MAX_SCAFFALI_SERVITI]

    # FUSIONE DI CONTENUTO FRA RIGHE (impronta sul grafo, non RBO sui risultati).
    # Due righe sono la stessa cosa se, proiettate sulla top-100, convergono: la RBO sulle uscite non lo
    # vede (Dark fantasy vs Mushishi: RBO 0,20 ma impronta 0,66) perche' i cap anti-saga e la
    # diversificazione rendono diversi i top-20 di righe che insistono sulla stessa zona.
    # Soglia 0,20 misurata sul profilo reale: prende Dark fantasy+Mushishi (0,66) e Magia+Isekai (0,24)
    # e LASCIA FUORI Medical+Sitcom (0,16), che e' l'unica fusione sbagliata osservata.
    # Un solo round, senza transitivita', tetto di semi sulla riga risultante.
    if bool(_param("FUSIONE_IMPRONTA", True)) and len(all_served) > 1:
        try:
            _sog_f = float(_param("FUSIONE_IMPRONTA_SOGLIA", 0.20))
            _max_s = int(_param("FUSIONE_IMPRONTA_MAX_SEMI", 8))
            _pesi_t = {"loved": 1.0, "liked": 0.8, "watched": 0.5, "library": 0.2}

            def _impronta(sh) -> np.ndarray | None:
                v = np.zeros(W_aff.shape[0], dtype=np.float32)
                for _i in (getattr(sh, "seeds_indices", []) or []):
                    if 0 <= int(_i) < len(chiavi) and chiavi[int(_i)] in engine.row_of:
                        _r = engine.row_of[chiavi[int(_i)]]
                        _s, _e = W_aff.indptr[_r], W_aff.indptr[_r + 1]
                        np.add.at(v, W_aff.indices[_s:_e],
                                  W_aff.data[_s:_e] * _pesi_t.get(_tipo_segnale(spec_validi[int(_i)]), 0.3))
                _n = float(np.linalg.norm(v))
                return (v / _n) if _n > 0 else None

            _impr = [_impronta(sh) for sh in all_served]
            _coppie = []
            for _a in range(len(all_served)):
                if _impr[_a] is None:
                    continue
                for _b in range(_a + 1, len(all_served)):
                    if _impr[_b] is None or all_served[_a].medium != all_served[_b].medium:
                        continue
                    # il formato conta: una riga di film anime non si fonde con una live-action (e' la
                    # stessa separazione che fa lo split per formato: fondersi le disferebbe)
                    if bool(getattr(all_served[_a], "anime", False)) != bool(getattr(all_served[_b], "anime", False)):
                        continue
                    _c = float(np.dot(_impr[_a], _impr[_b]))
                    if _c >= _sog_f:
                        _unione = set(int(x) for x in all_served[_a].seeds_indices) | set(int(x) for x in all_served[_b].seeds_indices)
                        if len(_unione) <= _max_s:
                            _coppie.append((_c, _a, _b))
            _coppie.sort(reverse=True)
            _usati: set[int] = set()
            _fuse = 0
            for _c, _a, _b in _coppie:
                if _a in _usati or _b in _usati:
                    continue
                _usati.update({_a, _b})
                _sa, _sb = all_served[_a], all_served[_b]
                _semi_u = list(dict.fromkeys(list(_sa.seeds_indices) + list(_sb.seeds_indices)))
                _recs = engine.raccomanda_multi(
                    [_semi_riga(_semi_u)], cap=lunghezza_riga, medium=_sa.medium,
                    esclusi=[chiavi[int(i)] for i in _semi_u if 0 <= int(i) < len(chiavi)],
                )
                _tit = _diversifica_titoli(engine, _recs[0], lunghezza_riga, titoli_testo=titles)
                if not _tit:
                    continue
                _sa.seeds_indices = _semi_u
                _sa.titoli = _tit
                _sa.top20_keys = _top20_keys(_sa.titoli)
                _sa.top10_cands = set(_sa.top20_keys[:10])
                _sa.size = len(_semi_u)
                all_served[_b] = None
                _fuse += 1
            if _fuse:
                all_served = [sh for sh in all_served if sh is not None]
                _debug_cluster("fusione-impronta", fuse=_fuse, soglia=_sog_f, righe=len(all_served))
        except Exception as _e:
            _debug_cluster("fusione-impronta-errore", messaggio=str(_e)[:90])

    for slot_idx, sh in enumerate(all_served, 1):
        sh.slot_position = slot_idx

    _debug_cluster(
        "servite",
        medio=medium,
        n=len(all_served),
        righe=[
            (
                getattr(sh, "catalog_id", ""),
                len(sh.titoli),
                bool(getattr(sh, "is_miniriga", False)),
                list(sh.seeds_indices),
            )
            for sh in all_served
        ],
    )

    return all_served
