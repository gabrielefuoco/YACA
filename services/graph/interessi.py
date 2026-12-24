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

import collections
import hashlib
import json
import math
import os
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping, Sequence

import numpy as np
import scipy.sparse as sp
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse.csgraph import connected_components

from graph import camminata as _cam
from graph import canon as K
from graph.generi import TMDB_GENRE_BITS as _TMDB_BITS
from graph import parametri as _P
from graph import provenance as _PV
from graph.etichette_kw import (
    ANIME_IMPLICITO,
    ETICHETTE_KW,
    ROLE_FORMATO,
    STRUCTURAL_KEYWORDS,
    _composto,
)
from graph.runtime import Engine
from graph.tassonomia import (
    TASSONOMIA_36,
    ConfermeNome,
    TaxonomyEntry,
    assegna_etichetta_cluster,
    confermato,
    conferme_del_nome,
    keyword_del_nome,
    nome_ammesso_dal_lift,
    reset_cache_tassonomia,
    strato_di,
    strato_riga,
    valuta_cluster,
    voce_strutturale,
)
from graph.tassonomia import _format_fallback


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


def righe_da_tema() -> bool:
    """L'interruttore delle righe (`RIGHE_DA_TEMA`, ticket 09): veto + guardia, mai il nome.

    `CLUSTERING_PROVA_TEMA` resta come alias deprecato per una release: se qualcuno (un compose
    vecchio, uno script di misura) lo imposta, vale quello. `None` = non impostato.
    """
    legacy = getattr(_P, "CLUSTERING_PROVA_TEMA", None)
    if legacy is not None:
        return bool(legacy)
    return bool(_param("RIGHE_DA_TEMA", True))


def cap_saga_attivo() -> bool:
    """Il cap per saga vale se il parametro e' > 0 (0 o None lo spengono: la leva per misurare)."""
    return int(getattr(_P, "DIVERSITA_SAGA_MAX", 0) or 0) > 0


def cap_regista_attivo() -> bool:
    """Il cap per regista vale se il parametro e' > 0."""
    return int(getattr(_P, "DIVERSITA_REGISTA_MAX", 0) or 0) > 0


# Quante volte `COLL` e' stata contata, per non rifarlo a ogni riga. La chiave tiene un
# RIFERIMENTO all'array (come `_NOMINABILI_CACHE`): `id()` da solo puo' essere riusato dopo un GC.
_SAGA_SIZES_CACHE: tuple[object, dict[int, int]] | None = None


def _coll_sizes(coll: object) -> dict[int, int]:
    """Quanti titoli del canone ha ogni collezione TMDB (`{coll_id: n}`), una volta per processo.

    Serve al ticket 14: una riga si chiama col nome del franchise solo se la collezione e' abbastanza
    grande da POTER riempire la testa (>= `SAGA_RIGA_MIN_TITOLI` titoli). Il canone ha 3.894
    collezioni con mediana 2 titoli: senza questo conteggio la regola chiederebbe sei titoli a una
    collezione che ne ha due, e la riga verrebbe bocciata per un motivo che non e' suo.
    """
    global _SAGA_SIZES_CACHE
    if _SAGA_SIZES_CACHE is not None and _SAGA_SIZES_CACHE[0] is coll:
        return _SAGA_SIZES_CACHE[1]
    conteggi: dict[int, int] = {}
    if coll is not None:
        arr = np.asarray(coll)
        if arr.size:
            valori, quante = np.unique(arr[arr > 0], return_counts=True)
            conteggi = {int(v): int(n) for v, n in zip(valori, quante)}
    _SAGA_SIZES_CACHE = (coll, conteggi)
    return conteggi


def _coll_esente(
    semi_rows: Sequence[int],
    coll: object,
    cap: int,
) -> int | None:
    """La collezione TMDB che QUESTA riga puo' mostrare per intero, se ce n'e' una (ticket 14).

    Una riga che si chiama col nome del franchise deve poterlo mostrare: `DIVERSITA_SAGA_MAX = 1`
    nei primi 20 slot le toglieva di mano i capitoli che il nome promette (era la contraddizione
    misurata: 34 righe su 40 con 0-1 titoli della collezione in testa). Il cap si alza a
    `min(len(collezione), cap)` SOLO per la collezione dominante dei semi, e solo se e' abbastanza
    grande e copre la quota dei semi (`SAGA_QUOTA_SEMI`): la stessa prova che usa `nomina_da_saga`,
    cosi' il cap e il nome parlano della stessa riga.
    """
    if coll is None or not semi_rows:
        return None
    arr = np.asarray(coll)
    if arr.size == 0:
        return None
    conteggi: Counter[int] = Counter()
    for r in semi_rows:
        rr = int(r)
        if 0 <= rr < arr.size:
            c = int(arr[rr])
            if c > 0:
                conteggi[c] += 1
    if not conteggi:
        return None
    coll_id, n = max(conteggi.items(), key=lambda kv: (kv[1], -kv[0]))
    if n / float(max(len(semi_rows), 1)) < float(getattr(_P, "SAGA_QUOTA_SEMI", 0.60)):
        return None
    if _coll_sizes(coll).get(coll_id, 0) < int(getattr(_P, "SAGA_RIGA_MIN_TITOLI", 6)):
        return None
    if int(cap) <= 0:
        return None
    return coll_id


def _norm_titolo(t: object) -> str:
    """Titolo normalizzato per confrontare omonimi/remake ("Lolita (1962)" == "Lolita")."""
    x = re.sub(r"[^\w\s]", "", str(t or "").casefold())
    return re.sub(r"\s+", " ", x).strip()


def _riga_dichiara_animazione(sh: Any) -> bool:
    """La riga DICHIARA l'animazione (concetto o tema con etichetta di animazione)? (ticket 44).

    Serve alla maschera di formato PRIMA del taglio dei titoli: una riga che non la dichiara non
    ammette titoli `genre=16` nel vettore proiettato (la stessa clausola del ticket 38.2, applicata
    prima di L* e non dopo).
    """
    from graph.tassonomia import _parte_ammette_animazione as _paa
    _lab = getattr(sh, "_concetto_label", None)
    if _lab and _paa(str(_lab)):
        return True
    for _t in (getattr(sh, "tema", None) or ()):
        _et = ETICHETTE_KW.get(str(_t[0]))
        if _et and _paa(str(_et)):
            return True
    return False


def nome_con_prefisso_formato(
    nome: str,
    quota_anime: float,
    tema: Sequence[tuple[str, int, int, float]] | None,
    modo_anime: bool = False,
    max_chars: int | None = None,
) -> str:
    """Il nome finale col prefisso di FORMATO condizionale (ticket 16).

    `Anime · Dark fantasy` e' 20 caratteri; `Dark fantasy` da solo lascerebbe fuori un'informazione
    vera (la testa E' anime), ma il formato non deve tornare a FARE il nome: qui si aggiunge solo
    sopra un nome che esiste gia', e solo se
      · la testa e' anime almeno `FORMATO_PREFISSO_QUOTA` (0,80);
      · non siamo in modo anime (li' sarebbe su ogni riga);
      · il nome non e' GIA' un formato (`Anime`, `Dal manga`, `Animazione 3D`): nessun «Anime · Anime»;
      · il tema non dichiara gia' l'origine (`Isekai`, `Shōnen`, `Mecha`): nessun «Anime · Isekai»;
      · il totale sta nei `NAMING_MAX_CHARS` (32): meglio il tema nudo che un nome troncato dall'UI.
    """
    if not nome or modo_anime or float(quota_anime) < float(_P.FORMATO_PREFISSO_QUOTA):
        return nome
    prefisso = str(_P.NAMING_PREFISSO_ANIME or "")
    if not prefisso:
        return nome
    sep = str(_P.NAMING_SEPARATORE)
    if nome.startswith(f"{prefisso}{sep}") or prefisso in nome:
        return nome
    # TICKET 32 — MASSIMO DUE SLOT NEL NOME: «Anime · A · B» e' vietato (tre faccette sopra un
    # composto). Il prefisso di formato si mette solo su un nome a UN slot: su un composto il
    # nome resta com'e' (il formato e' un'informazione in meno, non un nome a tre pezzi).
    if sep in nome:
        return nome
    kw_nome = keyword_del_nome(tema) if tema else ()
    if any(kw in ROLE_FORMATO for kw in kw_nome):
        return nome
    if {ETICHETTE_KW.get(kw, "") for kw in kw_nome} & ANIME_IMPLICITO:
        return nome
    nuovo = f"{prefisso}{sep}{nome}"
    if len(nuovo) > int(_P.NAMING_MAX_CHARS if max_chars is None else max_chars):
        return nome
    return nuovo


def _diversifica_titoli(
    engine: Engine,
    titoli: list[dict],
    cap: int,
    titoli_semi_esclusi: tuple[str, ...] = (),
    titoli_testo: object = None,
    coll_esente: int | None = None,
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
    # IL CAP NON VALE CONTRO IL PROPRIO NOME (ticket 14): se la riga e' quella collezione — la
    # prova la fa il chiamante con `_coll_esente` — il cap per QUELLA saga sale a
    # `min(len(collezione), cap)`, e `cap` e' gia' il minimo (la riga non e' piu' lunga di cosi').
    # Le altre saghe restano a `DIVERSITA_SAGA_MAX`.
    saga_max_esente = saga_max
    if coll_esente is not None and int(coll_esente) > 0:
        saga_max_esente = max(saga_max, int(cap))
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
        if c > 0 and saga_max > 0 and per_saga[c] >= (saga_max_esente if c == coll_esente else saga_max):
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

def _catalog_id_stabile(semi_chiavi: Iterable[str], medium: str) -> str:
    """Impronta stabile del cluster basata sull'insieme ordinato dei semi.

    Non usa il seme rappresentativo: se un voto cambia i plays e promuove un altro
    seme in cima, il `catalog_id` della riga resta identico finché il cluster esiste.
    """
    chiavi = sorted({str(k).strip() for k in semi_chiavi if str(k).strip()})
    digest = hashlib.sha1(",".join(chiavi).encode("utf-8")).hexdigest()[:10]
    med = "series" if medium in ("series", "tv") else "movie"
    return f"yaca_{digest}_{med}"


@dataclass
class Shelf:
    """Rappresentazione di uno scaffale personale di interesse qualificato."""
    catalog_id: str
    nome: str
    nome_fonte: str  # "tema" | "saga" | "tassonomia" | "keyword" | "perche_hai_visto" | "cura"
    # `None` per le righe DICHIARATE dal chiamante (ticket 10: il contratto vuole `null`).
    confidenza: float | None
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
    # Il seme rappresentativo resta metadato: non entra più nel `catalog_id` (ticket 01 handoff-v3).
    seme_forte: int | None = None
    # IL TEMA DELLA RIGA (ticket 02-04 di `tema-prima`): le keyword rare condivise da almeno
    # meta' dei suoi semi, nell'ordine in cui il naming le sceglie (semi che la portano, idf).
    # Non e' un'etichetta: e' la PROVA. Il nome si forma da qui, e i titoli della camminata si
    # riordinano per farla stare in testa.
    tema: tuple[tuple[str, int, int, float], ...] = field(default_factory=tuple, repr=False)
    _other_indices: list[int] = field(default_factory=list, repr=False)
    _ratio: float = field(default=0.0, repr=False)
    # Quante conferme in testa aveva la riga (`RIGA_TESTA_MIN` di `RIGA_TESTA_N`) quando e' stata
    # ammessa, e se e' rientrata dal ripescaggio del pavimento (ticket 08). Servono alla misura:
    # senza, non si distingue una riga che la testa conferma da una riammessa per non lasciare un
    # buco, e la quota «tema in 3 dei primi 5» si legge senza sapere cosa c'e' dentro.
    _conferme: int = field(default=0, repr=False)
    _ripescata: bool = field(default=False, repr=False)
    # Il nome della voce che ha dato il nome alla riga per un FATTO (ticket 21): regista o studio.
    # Serve alla misura e al popup: senza, una riga provata dal regista e' indistinguibile da una
    # riga provata da una keyword, e il report non potrebbe dire quale canale ha vinto.
    _voce_strutturale: str | None = field(default=None, repr=False)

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
# idf delle keyword, calcolato una volta sul canone intero (vedi `_idf_keywords`).
# UNA DICHIARAZIONE SOLA (ticket 12): prima c'era un secondo `_IDF_KW_CACHE = None` piu' sotto nel
# file, che all'import azzerava questo: due verita' per una cache, e chi leggeva il primo non
# capiva perche' la cache fosse sempre vuota.
_IDF_KW_CACHE: tuple[sp.csr_matrix, np.ndarray] | None = None
# maschera delle keyword NOMINABILI (quelle che hanno un'etichetta in `ETICHETTE_KW`).
# La cache tiene un RIFERIMENTO alla lista dei nomi (ticket 12): con la sola chiave `id(...)` il GC
# poteva riusare l'indirizzo di un vocabolario liberato e servire la maschera sbagliata — e la
# maschera ha la lunghezza del vocabolario, quindi si sarebbe indicizzata fuori scala.
_NOMINABILI_CACHE: tuple[Sequence[str], np.ndarray] | None = None

NOISE_KEYWORDS: frozenset[str] = frozenset({"duringcreditsstinger", "aftercreditsstinger"})

# Le fonti di nome che valgono da "etichetta": `keyword` (Regola 1 del ticket 07) e `tassonomia`
# (Regola 2). Il resto e' il fallback «Perché hai visto». Serve in QUATTRO punti che decidono
# topologia e selezione: senza, una riga nominata dalla Regola 1 finiva nel ramo del fallback,
# veniva bisecata se aveva piu' di 12 semi e non entrava nemmeno fra i candidati -> non servita.
# Il ticket 04 di `tema-prima` aggiunge `tema`: il nome di una riga e' il tema condiviso dai semi,
# tradotto dalla mappa. `keyword` resta nell'elenco perche' la Regola 1 e' ancora usata dai test e
# da `nomina_cluster_calibrato`, ma non nomina piu' una riga servita.
FONTI_NOMINATE: tuple[str, ...] = ("tassonomia", "keyword", "saga", "tema")

# Quanti titoli della testa si passano alla tassonomia come evidenza (`titoli_kws`).
_NAMING_TITOLI_TESTA: int = 8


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
                # TICKET 47: `orig_country` e' la TUPLA di tutti i paesi di produzione del titolo
                # (retrocompatibile: una stringa `'GB'` diventa `('GB',)`).
                extra_info[str(chiave)] = {"orig_lang": lingua,
                                            "orig_country": _paesi_tutti(paese)}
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
                            "orig_country": _paesi_tutti(rd.get("production_countries")),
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


def _paesi_tutti(valore: Any) -> tuple[str, ...]:
    """TUTTI i paesi di produzione del titolo (ticket 47), come tupla di codici ISO-2.

    Accetta il nuovo formato del sidecar (`['GB', 'US']`), il vecchio (`'GB'`), la lista di
    oggetti TMDB (`[{'iso_3166_1': 'GB'}]`) e la stringa JSON che li contiene.
    """
    if not valore:
        return ()
    grezzo: Any = valore
    if isinstance(valore, (str, bytes)):
        s = (valore.decode("utf-8", errors="ignore") if isinstance(valore, bytes)
             else valore).strip()
        if not s or s in ("[]", "null", "None"):
            return ()
        try:
            grezzo = json.loads(s)
        except Exception:
            return (s.upper(),) if len(s) == 2 and s.isalpha() else ()
    items = grezzo if isinstance(grezzo, (list, tuple, set, frozenset)) else [grezzo]
    out: list[str] = []
    for x in items:
        if isinstance(x, dict):
            code = str(x.get("iso_3166_1") or x.get("code") or "").strip().upper()
        else:
            code = str(x or "").strip().upper()
        if len(code) == 2 and code.isalpha() and code not in out:
            out.append(code)
    return tuple(out)


def _primo_paese(valore: Any) -> str | None:
    """Il PRIMO paese di produzione (compatibilita' con i chiamanti storici)."""
    _t = _paesi_tutti(valore)
    return _t[0] if _t else None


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


# ==============================================================================
# TICKET 39 — GATE «UN NOME / UNA FAMIGLIA PER PROFILO» (intra + cross-medium)
# ==============================================================================
# La memoria e' per PROFILO (firma = insieme delle chiavi seme) e per medium: quando il client
# chiede prima i film e poi le serie dello stesso profilo, il secondo medium vede i nomi e le
# famiglie gia' usati dal primo. Deterministica: si azzera con `reset_memoria_nomi_medium()`.
_MEMORIA_NOMI_MEDIUM: dict[frozenset, dict[str, dict[str, Any]]] = {}


def reset_memoria_nomi_medium() -> None:
    _MEMORIA_NOMI_MEDIUM.clear()


def reset_cache_tfidf_keywords() -> None:
    """Reset della cache in memoria per i test."""
    global _TFIDF_KW_CACHE, _TFIDF_KW_PATH, _IDF_KW_CACHE, _NOMINABILI_CACHE
    _TFIDF_KW_CACHE = None
    _TFIDF_KW_PATH = None
    _IDF_KW_CACHE = None
    _NOMINABILI_CACHE = None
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


# ==============================================================================
# IL POOL VERIFICATO E LA ROTAZIONE (ticket 27)
# ==============================================================================
# PERCHE' ESISTONO. Il proprietario vuole solo righe buone ma una home che sembri fresca: la
# board non e' piu' "le 6 righe di oggi" ma una VISTA giornaliera di 6 su un POOL Verificato per
# (profilo, medium). La rotazione e' una funzione PURA di (profilo, data, pool): nessun database,
# nessuno stato, due chiamate con la stessa data danno la stessa board — e un test lo verifica.
#
# I DUE LIVELLI DI DEDUPLICA (ticket 27, punto 1):
#   · fra righe del pool: RBO@20 < 0,35 E al massimo 1 titolo condiviso nei primi 5;
#   · per concetto padre: al massimo 2 righe, e solo se qualificate su assi disgiunti (le
#     faccette di un concetto saturo: «Magia · recenti» e «Magic · anni '80-'90»).
# Nella STESSA GIORNATA i vincoli sono piu' stretti: 0 titoli condivisi nei primi 5, 0 concetti
# padre ripetuti, e al massimo `ROTATION_ANIME_MAX` righe anime in modalita' generale.
#
# LE VARIANTI DI NOME (ticket 27, punto 3): ogni riga porta 1-3 nomi, TUTTI promossi dal cancello
# unico (>= 4/5 sulla testa attuale). Il rotatore sceglie la variante; nessuna variante non
# verificata puo' esistere per costruzione.


def _det_unit_hash(key: str) -> float:
    """Float deterministico uniforme in [0, 1) via BLAKE2b — immune da `PYTHONHASHSEED`."""
    import hashlib as _hl
    digest = _hl.blake2b(str(key).encode("utf-8"), digest_size=8).digest()
    return int.from_bytes(digest, "big") / float(1 << 64)


def _rbo20(a: Sequence[str], b: Sequence[str], p: float = 0.85) -> float:
    """`rbo_top` sui primi 20 titoli (il RBO del pool e' definito li')."""
    return rbo_top(list(a)[:20], list(b)[:20], p=p)


def qualita_riga(sh: Any) -> float:
    """`Q(r)` — la QUALITA' INTRINSECA di una riga (ticket 32, §2.2 del disegno).

    Prima l'utilita' del pool era `confidenza` (la quota di semi che il tema copre): non premiava
    la specificita' del nome, e una riga vaga con 4 semi batteva una nicchia precisa con 2.

        Q(r) = P_eff(r) * S_spec(r) * min(1, L*/12)^0.35 * (1 + 0.15 * 1[loved/liked])

    · `P_eff`   = la purezza effettiva della testa (`_purity_12`), con la confidenza come
                  ripiego per le righe che non sono passate dal filtro;
    · `S_spec`  = 1.0 per una voce di tassonomia o una saga (firma/fatto), 0.85 per un tema
                  specifico (lift >= 8), 0.65 per un tema medio, **0.0 per un `broad` nudo**;
    · `L*`      = i titoli che la riga serve davvero (`min(1, L/12)^0.35`: a 12 titoli vale 1);
    · il bonus  = 1.15 se la riga nasce da un seme `loved`/`liked` (segnale esplicito, non un
                  «visto»).
    Spento `Q_UTILITA_ATTIVA`, torna la confidenza del giro 7 (leva di confronto).
    """
    if not bool(getattr(_P, "Q_UTILITA_ATTIVA", True)):
        return float(getattr(sh, "confidenza", 0.0) or 0.0)
    try:
        p_eff = float(getattr(sh, "_purity_12", 0.0) or 0.0)
    except (TypeError, ValueError):
        p_eff = 0.0
    if p_eff <= 0.0:
        p_eff = float(getattr(sh, "confidenza", 0.0) or 0.0)
    fonte = str(getattr(sh, "nome_fonte", "") or "")
    nome = str(getattr(sh, "nome", "") or "")
    if fonte in ("tassonomia", "saga"):
        s_spec = 1.0
    else:
        try:
            from graph.tassonomia import lift_eff_del_nome as _lift
            _l = _lift(nome)
        except Exception:
            _l = None
        s_spec = 0.85 if (_l is not None and float(_l) >= 8.0) else 0.65
    n_tit = len(getattr(sh, "titoli", None) or ())
    f_len = min(1.0, float(n_tit) / 12.0) ** 0.35
    bonus = float(getattr(sh, "_q_bonus", 1.0) or 1.0)
    return float(max(0.0, p_eff * s_spec * f_len * bonus))


_CONCETTI_VIETATI_UN_SEME: frozenset[str] = frozenset({
    "thriller", "harem", "dramma", "commedia", "azione", "avventura",
    "supereroi", "commedia romantica", "film di guerra", "western",
    "horror soprannaturale", "fantascienza horror", "commedie horror",
    "fantascienza thriller", "fantascienza e avventura", "dramma d'epoca",
})

_UN_SEME_LIKED_RIGHE_MAX = 6
_UN_SEME_WATCHED_RIGHE_MAX = 3


def un_seme_ammesso(tipo: str, etichetta: str, righe_medium: int) -> bool:
    """TICKET 58 (G20, risp6 §2.2) — una riga da UN SEME solo: chi puo' generarla?

    · `library` MAI (una watchlist non e' un gusto: *Date A Live* -> «Harem»);
    · `watched` solo su profilo freddo (`righe_medium < 3`);
    · `liked` solo se il medium ha meno di `_UN_SEME_LIKED_RIGHE_MAX` (6) righe;
    · `loved` sempre (e' il segnale esplicito piu' forte);
    · mai un CONTENITORE LARGO (`_CONCETTI_VIETATI_UN_SEME`: Thriller, Harem, ...).
    """
    _t = str(tipo or "").strip().lower()
    _lab = str(etichetta or "").strip().lower()
    if _t == "library":
        return False
    if _t == "watched" and int(righe_medium) >= _UN_SEME_WATCHED_RIGHE_MAX:
        return False
    if _t == "liked" and int(righe_medium) >= _UN_SEME_LIKED_RIGHE_MAX:
        return False
    if _lab in _CONCETTI_VIETATI_UN_SEME:
        return False
    return True


def orfano_singolo_ammesso(lab: str, strato: str) -> bool:
    """STADIO C (ticket 45) — un seme ORFANO SOLO puo' dedicare una riga a questo concetto?

    Il doppio sigillo: il concetto non e' un luogo (paese, citta', decennio: `ROLE_AMBIENTAZIONE`),
    non e' uno studio o un regista (una riga di catalogo, non un tema), e il suo lift di strato e'
    almeno `ORFANI_STADIO_C_LIFT` (8x, contro il 5x del naming normale). La conferma sulla testa
    resta quella di tutti (`confermato` 4/5), piu' il filtro della finestra 12.
    """
    from graph.etichette_kw import ROLE_AMBIENTAZIONE as _ROLE_AMB
    from graph.tassonomia import lift_eff_del_nome as _lift_c
    _lab = str(lab)
    if _lab in _ROLE_AMB:
        return False
    _v = next((e for e in TASSONOMIA_36 if e.nome == _lab), None)
    if _v is not None and (_v.companies or _v.directors) and not _v.keywords:
        return False
    _l = _lift_c(_lab, strato)
    if _l is not None and float(_l) < float(_param("ORFANI_STADIO_C_LIFT", 8.0)):
        return False
    return True


def nome_largo_nudo(sh: Any) -> bool:
    """Il NOME di questa riga e' un concetto LARGO nudo nel suo strato? (ticket 44)

    Serve a `costruisci_pool`: la soglia alta di Q scende a 0,64 per i concetti specifici e resta
    0,72 per i larghi (il tetto vecchio). Lo strato e' quello della riga (`sh._strato`, scritto da
    `strato_riga`; se manca si ricava da `sh.anime` — la stessa definizione).
    """
    from graph.tassonomia import largo_nudo as _ln
    _med = "series" if str(getattr(sh, "medium", "")) in ("series", "tv") else "movie"
    _st = getattr(sh, "_strato", None) or f"{_med}_{'anime' if getattr(sh, 'anime', False) else 'live'}"
    for _t in (getattr(sh, "tema", None) or ()):
        try:
            if _ln(str(_t[0]), _st):
                return True
        except Exception:
            continue
    _lab = getattr(sh, "_concetto_label", None)
    if _lab:
        for _kw, _v in ETICHETTE_KW.items():
            if str(_v) == str(_lab) and _ln(str(_kw), _st):
                return True
    return False


def riga_pool_da_shelf(sh: "Shelf", *, indice: int = 0) -> dict[str, Any]:
    """Lo `Shelf` servito diventa una riga del POOL (dizionario piatto, serializzabile).

    I campi sono quelli che il rotatore e il cruscotto leggono: `shelf_id` stabile, il concetto
    padre (per l'anti-collisione), i nomi VERIFICATI (varianti comprese), i top-20 e la testa.
    """
    nomi = [str(sh.nome or "")]
    for v in (getattr(sh, "_nomi_varianti", None) or ()):
        if v and str(v) not in nomi:
            nomi.append(str(v))
    top20 = [str(x) for x in (getattr(sh, "top20_keys", None) or ())]
    return {
        "shelf_id": str(getattr(sh, "catalog_id", "") or f"riga_{indice}"),
        "medium": str(getattr(sh, "medium", "") or ""),
        "parent": str(getattr(sh, "_concetto_label", None) or sh.nome or ""),
        "qualifier": getattr(sh, "_qualificatore", None),
        "nomi": tuple(nomi[:3]),
        "top20": tuple(top20),
        "head5": frozenset(top20[:5]),
        # TICKET 29 (M4): la finestra 12 entra nella dedup del pool. Prima si guardava solo la
        # testa a 5 e l'RBO a 0,85 pesava quasi solo le prime posizioni: 12+ coppie di righe
        # con 7 titoli su 12 uguali sono passate.
        "head12": frozenset(top20[:12]),
        "utilita": round(qualita_riga(sh), 4),
        # TICKET 44: il candidato e' un concetto LARGO? La soglia alta di Q vale 0,72 per lui e
        # 0,64 per i concetti specifici/CNF (`costruisci_pool`).
        "broad": bool(nome_largo_nudo(sh)),
        "semi": tuple(
            f"{'tv' if str(m.get('medium')) in ('tv', 'series') else 'movie'}:{m.get('tmdbId')}"
            for m in (getattr(sh, "semi_membri", None) or [])
        ),
    }


def pool_corto(pool: Sequence[Mapping[str, Any]]) -> bool:
    """Il pool e' sotto `POOL_BUDGET_MIN`? E' l'unico caso in cui entrano le viste dichiarate.

    Ticket 27, punto 4: «entrano solo quando il pool concettuale e' < 12». Un predicato
    oggettivo (anno, voto) non puo' essere smentito; un nome di tema messo per riempire si'.
    """
    return len(pool) < int(getattr(_P, "POOL_BUDGET_MIN", 12))


def proietta_su_concetto(
    recs: Sequence[Mapping[str, Any]],
    *,
    col: int,
    porta_concetto: Any,
    propagati: Iterable[int],
    ha_metadati: Any,
    stato_qual: Any = None,
    lift_globale: Any = None,
    beta: float | None = None,
) -> tuple[list[dict[str, Any]], float]:
    """PPR PROIETTATA SUL CONCETTO (ticket 26, punto 2) — funzione PURA, testabile.

    Moltiplica il punteggio di ogni titolo per `1.0` se PORTA il concetto, `0.75` se e' un vicino
    a un passo dei semi del concetto (propagato), `0.35` se il titolo non ha metadati (UNKNOWN),
    `0.0` se il concetto dice esplicitamente NO. Se c'e' un qualificatore strutturale (`stato_qual`
    ritorna 1/0/-1 per anno o tono), un titolo che lo contraddice va a 0 e uno senza anno scende a
    0.35. Ritorna `(recs_proiettati_ordinati, retention)`: la quota di massa PPR LIBERA che cade
    dentro il concetto — sotto `MASSA_PPR_MIN` il candidato muore (gate di massa).
    """
    prop = set(int(x) for x in propagati)
    tot = 0.0
    dentro = 0.0
    out: list[dict[str, Any]] = []
    for rec in recs or []:
        p = float(rec.get("punteggio") or 0.0)
        if p <= 0.0:
            continue
        row = rec.get("_row")
        tot += p
        if row is None:
            continue
        row = int(row)
        diretto = bool(porta_concetto(row, col))
        if diretto:
            w = 1.0
        elif row in prop:
            w = 0.75
        elif not ha_metadati(row):
            w = 0.35
        else:
            w = 0.0
        dentro_q = diretto
        if w > 0.0 and stato_qual is not None:
            st = stato_qual(row)
            if st == 0:
                w = 0.0
            elif st is not None and st < 0:
                w = min(w, 0.35)
            elif st != 1:
                dentro_q = False
        if diretto and dentro_q:
            dentro += p
        if w <= 0.0:
            continue
        _p_fin = p * w
        # IL PROFILE LIFT (ticket 36): sui soli titoli che hanno superato il predicato a firma
        # (`w > 0`), il punteggio si modula per il rapporto fra il PageRank del PROFILO e quello
        # GLOBALE — dividere per il globale annulla il bias di popolarita' e fa salire i titoli
        # affini al RESTO del profilo, con zero intrusi.
        if (lift_globale is not None and bool(getattr(_P, "PROFILE_LIFT_ATTIVO", True))):
            try:
                _g = float(lift_globale[row]) if 0 <= row < len(lift_globale) else 0.0
            except Exception:
                _g = 0.0
            if _g > 0.0 and p > 0.0:
                _b = float(getattr(_P, "PROFILE_LIFT_BETA", 0.20) if beta is None else beta)
                _p_fin = _p_fin * float(((p + 1e-12) / (_g + 1e-12)) ** _b)
        r2 = dict(rec)
        r2["punteggio"] = _p_fin
        out.append(r2)
    out.sort(key=lambda r: (-float(r.get("punteggio") or 0.0), str(r.get("key") or "")))
    ret = (dentro / tot) if tot > 1e-12 else 0.0
    return out, float(ret)


def varianti_verificate(
    nome_primario: str,
    tema: Sequence[Any],
    *,
    testa_kws: Sequence[Iterable[str]],
    testa_dirs: Sequence[Any] | None = None,
    testa_comps: Sequence[Iterable[int]] | None = None,
    testa_anni: Sequence[Any] | None = None,
    testa_tono: Sequence[Any] | None = None,
    testa_generi: Sequence[Any] | None = None,
    testa_adulto: Sequence[Any] | None = None,
    testa_anime: Sequence[Any] | None = None,
    testa_lingue: Sequence[Any] | None = None,
    testa_paesi: Sequence[Any] | None = None,
    stratum: str | None = None,
    nomi_gia_usati: Iterable[str] = (),
    massimo: int = 3,
) -> tuple[str, ...]:
    """Le 1-3 VARIANTI DI NOME di una riga, TUTTE verificate >= 4/5 sulla testa (ticket 27).

    Il rotatore puo' scegliere fra queste solo perche' nessuna puo' mentire: ognuna passa lo
    stesso cancello unico (`confermato` + gate del lift) sulla testa ATTUALE della riga. La prima
    e' sempre il nome primario servito.
    """
    from graph.tassonomia import conferme_del_nome as _cdn, confermato as _conf
    out: list[str] = [str(nome_primario)]
    usati = set(str(x) for x in nomi_gia_usati)
    for kw, _cnt, _col, _idf in (tema or ()):
        lab = ETICHETTE_KW.get(str(kw))
        if not lab or str(lab) in out or str(lab) in usati:
            continue
        if not nome_ammesso_dal_lift(str(lab), stratum=stratum, testa_kws=testa_kws):
            continue
        cn = _cdn(str(lab), [set(k or ()) for k in testa_kws], testa_dirs, testa_comps,
                  testa_anni, testa_tono, testa_generi, testa_adulto,
                  testa_anime=testa_anime, testa_lingue=testa_lingue, testa_paesi=testa_paesi)
        if _conf(int(cn.conferme), int(cn.valutabili), int(cn.ignoti)):
            out.append(str(lab))
        if len(out) >= massimo:
            break
    return tuple(out)


# ==============================================================================
# IL GIRO 7 (ticket 28-29): gli artefatti offline, il filtro della finestra 12, il conflitto
# ==============================================================================
_MAPPE_GIRO7_CACHE: dict[str, Any] = {}

# ==============================================================================
# IL GIRO 8 (ticket 31-36): il Profile Lift, il cancello finale, la lunghezza ottima
# ==============================================================================
_PAGERANK_GLOBALE: dict[str, Any] = {}


def pagerank_globale() -> Any:
    """`r_globale` — il PageRank della transizione con restart UNIFORME (ticket 36).

    Artefatto `data/pagerank-globale.npy` (float32, N righe = 300 KB), prodotto una volta offline
    da `services/graph/upstream/estrai-pagerank-globale.py`. Se manca si dichiara una volta e il
    Profile Lift resta spento (degradazione dichiarata: si serve il punteggio del giro 7).
    """
    if "v" in _PAGERANK_GLOBALE:
        return _PAGERANK_GLOBALE["v"]
    p = K.DATA / "pagerank-globale.npy"
    v = None
    if p.is_file():
        try:
            v = np.load(p).astype(np.float64)
        except Exception as exc:
            print(f"  [giro8] pagerank-globale.npy illeggibile ({exc}) — Profile Lift spento", flush=True)
            v = None
    else:
        print("  [giro8] pagerank-globale.npy assente — Profile Lift spento "
              "(rigenerare con `py -3 services/graph/upstream/estrai-pagerank-globale.py`)", flush=True)
    _PAGERANK_GLOBALE["v"] = v
    return v


def _mappe_giro7() -> tuple[dict[str, Any], dict[str, Any]]:
    """`(broad_specific, conflict_map)` dagli artefatti del ticket 28 (una lettura per processo).

    Gli artefatti stanno in `services/graph/data/` (fuori dal commit: si rigenerano con
    `py -3 services/graph/upstream/titlecoer-conflict-broad.py`). Se mancano si dichiara una
    volta e le due regole restano spente — degradazione dichiarata, non un difetto silenzioso.
    """
    if _MAPPE_GIRO7_CACHE:
        return _MAPPE_GIRO7_CACHE.get("broad") or {}, _MAPPE_GIRO7_CACHE.get("conflitto") or {}
    broad: dict[str, Any] = {}
    confl: dict[str, Any] = {}
    try:
        pb = K.DATA / "broad-specific.json"
        if pb.is_file():
            dati = json.loads(pb.read_text(encoding="utf-8"))
            for st, voce in (dati.get("strati") or {}).items():
                broad[str(st)] = dict(voce.get("concetti") or {})
        else:
            print(f"  [giro7] {pb.name} assente — nessuna mappa `broad`/`specific`", flush=True)
        pc = K.DATA / "conflict-map.json"
        if pc.is_file():
            dati = json.loads(pc.read_text(encoding="utf-8"))
            for st, voce in (dati.get("strati") or {}).items():
                coppie: dict[tuple[str, str], int] = {}
                for c in (voce.get("coppie") or []):
                    a, b = str(c.get("a")), str(c.get("b"))
                    n_min = min(int(c.get("n_a") or 0), int(c.get("n_b") or 0))
                    coppie[(a, b)] = n_min
                    coppie[(b, a)] = n_min
                confl[str(st)] = coppie
        else:
            print(f"  [giro7] {pc.name} assente — nessun grafo di conflitto fra concetti", flush=True)
    except Exception as exc:      # degradazione dichiarata
        print(f"  [giro7] artefatti non leggibili ({exc}) — regole broad/conflitto spente", flush=True)
        broad, confl = {}, {}
    _MAPPE_GIRO7_CACHE["broad"] = broad
    _MAPPE_GIRO7_CACHE["conflitto"] = confl
    return broad, confl


def concetto_broad(kw: str, stratum: str) -> bool:
    """Il concetto e' una CATEGORIA LARGA in questo strato (ticket 28-C / 29-M5 / 32)?

    TICKET 32 — UNA SOLA DEFINIZIONE DI «LARGO», quella dell'artefatto: `broad` **e** il
    punteggio continuo di specificita' `spec` sotto `BROAD_SPEC_SOGLIA` (0,45 = la soglia che
    l'artefatto stesso dichiara per `spec_bassa`). La sola bandierina `broad` del giro 7
    dichiarava larghe 222 voci su 365 in `movie_anime` (comprese «Cyberpunk», «Time travel»,
    «Heist», «Neo-noir») e costava 84 righe sul banco; con `spec < 0,45` le larghe sono 25 sul
    banco e il divieto resta dove serve (Anime, Romantico, Shonen, Ecchi, Magia).
    """
    broad, _ = _mappe_giro7()
    voce = (broad.get(str(stratum)) or {}).get(str(kw))
    if not (voce and voce.get("broad")):
        return False
    try:
        from graph.tassonomia import broad_specific as _bs
        _v = (_bs().get(str(stratum)) or {}).get(str(kw)) or voce
        _spec = _v.get("spec")
        if _spec is None:
            return True
        return float(_spec) <= float(getattr(_P, "BROAD_SPEC_SOGLIA", 0.45))
    except Exception:
        return True


def concetti_in_conflitto(a: str, b: str, stratum: str, *, min_set: int | None = None) -> bool:
    """Due concetti sono in CONFLITTO nello strato (ticket 28-B / 29-M4)?

    Il containment si legge sull'artefatto; sotto `CONFLITTO_MIN_SET` titoli il sottoinsieme e'
    troppo piccolo perche' il containment significhi qualcosa (3 titoli stanno dentro qualunque
    cosa) e il conflitto si ignora.
    """
    if str(a) == str(b):
        return False
    _, confl = _mappe_giro7()
    n_min = (confl.get(str(stratum)) or {}).get((str(a), str(b)))
    if n_min is None:
        return False
    soglia = int(getattr(_P, "CONFLITTO_MIN_SET", 10) if min_set is None else min_set)
    return int(n_min) >= soglia


def filtra_finestra_12(
    veri: Sequence[int],
    *,
    punteggi: Sequence[float] | None = None,
    n_slot: int | None = None,
    finestra: int = 12,
    min_true: int | None = None,
    max_ignoti: int | None = None,
    pavimento: float | None = None,
    riga_len_min: int | None = None,
) -> tuple[list[int], dict[str, Any]]:
    """IL FILTRO HARD DELLA FINESTRA 12 (ticket 29, M1) — funzione PURA.

    `veri[i]`: 1 = il titolo porta il nome (TRUE), 0 = NON lo porta (FALSE esplicito),
    -1 = il titolo non ha metadati (UNKNOWN: non parla, non e' una negazione).

    REGOLE, tutte dal ticket:
      · nei primi `n_slot` (20) titoli i FALSE si TOGLIONO (non si riordinano): un titolo che
        smentisce il nome non si serve nei primi slot;
      · sotto il pavimento di punteggio (`FINESTRA_12_PAVIMENTO` = 1% del top-1) il titolo e'
        coda, non raccomandazione: si toglie;
      · sui primi 12 titoli RIMASTI servono >= `min_true` (10) TRUE e <= `max_ignoti` (2) UNKNOWN
        (i FALSE sono 0 per costruzione);
      · sotto `riga_len_min` (8) titoli la riga MUORE: meglio una riga corta di titoli veri che
        una riga da 12 con quattro intrusi.

    Ritorna `(indici tenuti, statistiche)`: `purity_12` = TRUE / (12 - UNKNOWN) sui primi 12.
    """
    n_slot = int(getattr(_P, "FINESTRA_12_SLOT", 20) if n_slot is None else n_slot)
    min_true = int(getattr(_P, "FINESTRA_12_MIN_TRUE", 10) if min_true is None else min_true)
    max_ign = int(getattr(_P, "FINESTRA_12_MAX_IGNOTI", 2) if max_ignoti is None else max_ignoti)
    pav = float(getattr(_P, "FINESTRA_12_PAVIMENTO", 0.01) if pavimento is None else pavimento)
    len_min = int(getattr(_P, "RIGA_LEN_MIN", 8) if riga_len_min is None else riga_len_min)
    tot = len(veri)
    if tot == 0:
        return [], {"ok": False, "motivo": "vuota", "purity_12": 0.0}
    punteggi = list(punteggi) if punteggi is not None else [1.0] * tot
    top1 = max(float(p) for p in punteggi) if punteggi else 1.0
    soglia = float(top1) * pav
    tenuti: list[int] = []
    for i in range(tot):
        if float(punteggi[i]) < soglia:
            continue
        # un FALSE non si serve MAI nei primi `n_slot` slot NE' dentro la testa da 12: si toglie
        # e la testa si riempie col titolo successivo (e' il «-inf nei primi 20» del ticket).
        if int(veri[i]) == 0 and (i < n_slot or len(tenuti) < finestra):
            continue
        tenuti.append(i)
    testa = tenuti[:finestra]
    n_true12 = sum(1 for i in testa if int(veri[i]) == 1)
    n_ign12 = sum(1 for i in testa if int(veri[i]) < 0)
    n_false12 = len(testa) - n_true12 - n_ign12
    eval12 = len(testa) - n_ign12
    purity = (n_true12 / eval12) if eval12 > 0 else 0.0
    ok = (
        len(tenuti) >= len_min
        and n_true12 >= min(min_true, len(testa))
        and n_ign12 <= max_ign
        and n_false12 == 0
    )
    motivo = "ok"
    if len(tenuti) < len_min:
        motivo = f"corta:{len(tenuti)}<{len_min}"
    elif n_false12 > 0 or n_true12 < min_true:
        motivo = f"finestra12:{n_true12}/{n_true12 + n_ign12 + n_false12}"
    elif n_ign12 > max_ign:
        motivo = f"ignoti12:{n_ign12}"
    return tenuti, {
        "ok": bool(ok), "motivo": motivo, "purity_12": round(purity, 4),
        "true_12": int(n_true12), "ignoti_12": int(n_ign12), "false_12": int(n_false12),
        "tenuti": len(tenuti), "tolti": int(tot - len(tenuti)),
    }


def seleziona_lunghezza_ottima(
    veri: Sequence[int],
    *,
    punteggi: Sequence[float] | None = None,
    l_min: int | None = None,
    l_max: int | None = None,
    head_eval: int | None = None,
    min_true_ratio: float | None = None,
    max_unknown_ratio: float | None = None,
    unknown_credit: float | None = None,
    eta: float | None = None,
    rho: float | None = None,
    tau_len: float | None = None,
    pavimento: float | None = None,
) -> tuple[list[int], dict[str, Any]]:
    """LA LUNGHEZZA OTTIMA DELLA RIGA `L*` (ticket 34) — funzione PURA, sostituisce la soglia rigida.

    `veri[i]`: 1 = il titolo porta il nome (TRUE), 0 = NON lo porta (FALSE), -1 = senza metadati
    (UNKNOWN: non parla, non e' una negazione).

    La regola del giro 7 era una soglia rigida (>= 8 TRUE sui primi 12, 0 FALSE, >= 8 titoli):
    una nicchia con 9 titoli tutti veri poteva morire, e una riga con 12 veri e 8 ignoti si
    sporcava. Qui, dopo aver SCARTATO i FALSE e i titoli sotto il pavimento PPR, si sceglie il
    prefisso `L* in [L_min, L_max]` che massimizza

        J(L) = P_eff(L)^eta * Rel_DCG(L)^rho * (1 - e^{-L/tau})

    sotto due vincoli HARD sulla testa visibile `h = min(L, 12)`:
      · `n_true(h) / h >= L_OTT_MIN_TRUE_RATIO` (0,75 — nove veri su dodici bastano, otto no);
      · `n_unknown(h) / h <= L_OTT_MAX_UNKNOWN_RATIO` (0,25);
      · 0 FALSE nell'intera testa (i FALSE sono gia' scartati: non tornano).
    Se nessun prefisso rispetta i vincoli la riga non vale (`ok = False`).

    Ritorna `(indici tenuti, statistiche)`. Gli indici sono quelli della lista `veri`, in ordine:
    il prefisso scelto, piu' la coda di soli TRUE (per lo scroll) fino a 60.
    """
    l_min = int(getattr(_P, "L_OTT_MIN", 8) if l_min is None else l_min)
    l_max = int(getattr(_P, "L_OTT_MAX", 20) if l_max is None else l_max)
    head_eval = int(getattr(_P, "L_OTT_HEAD_EVAL", 12) if head_eval is None else head_eval)
    min_true_ratio = float(getattr(_P, "L_OTT_MIN_TRUE_RATIO", 0.75)
                           if min_true_ratio is None else min_true_ratio)
    max_unknown_ratio = float(getattr(_P, "L_OTT_MAX_UNKNOWN_RATIO", 0.25)
                              if max_unknown_ratio is None else max_unknown_ratio)
    unknown_credit = float(getattr(_P, "L_OTT_UNKNOWN_CREDIT", 0.25)
                           if unknown_credit is None else unknown_credit)
    eta = float(getattr(_P, "L_OTT_ETA", 2.0) if eta is None else eta)
    rho = float(getattr(_P, "L_OTT_RHO", 0.5) if rho is None else rho)
    tau_len = float(getattr(_P, "L_OTT_TAU_LEN", 6.0) if tau_len is None else tau_len)
    pav = float(getattr(_P, "FINESTRA_12_PAVIMENTO", 0.01) if pavimento is None else pavimento)

    tot = len(veri)
    if tot == 0:
        return [], {"ok": False, "motivo": "vuota", "purity_12": 0.0, "L*": 0}
    pnt = [float(x) for x in punteggi] if punteggi is not None else [1.0] * tot
    top1 = max(pnt) if pnt else 1.0
    soglia = float(top1) * pav

    puliti: list[int] = []
    for i in range(tot):
        if int(veri[i]) == 0:            # FALSE: si scarta, non torna
            continue
        if pnt[i] < soglia:              # sotto il pavimento PPR: e' coda, non raccomandazione
            continue
        puliti.append(i)
    if len(puliti) < l_min:
        return [], {"ok": False, "motivo": f"sotto_l_min:{len(puliti)}<{l_min}",
                    "purity_12": 0.0, "L*": 0, "tenuti": 0}

    n_scan = min(l_max, len(puliti))
    is_true = np.array([1.0 if int(veri[i]) == 1 else 0.0 for i in puliti[:n_scan]])
    is_unk = 1.0 - is_true
    sc = np.array([pnt[i] for i in puliti[:n_scan]], dtype=np.float64)
    rel = sc / max(float(sc[0]), 1e-12)
    disc = 1.0 / np.log2(np.arange(2, n_scan + 2, dtype=np.float64))
    cum_true = np.cumsum(is_true)
    cum_unk = np.cumsum(is_unk)
    cum_dcg = np.cumsum(rel * disc)
    cum_disc = np.cumsum(disc)

    best_obj = -1.0
    best_L = 0
    best_peff = 0.0
    best_unk = 0
    for L in range(l_min, n_scan + 1):
        h = min(L, head_eval)
        t_h = float(cum_true[h - 1])
        u_h = float(cum_unk[h - 1])
        if (t_h / h) + 1e-12 < min_true_ratio:
            continue
        if (u_h / h) - 1e-12 > max_unknown_ratio:
            continue
        # TICKET 38.3 — UNKNOWN: 0 nei primi 5 titoli, <= 1 nei primi 12 (parametri).
        _u5 = float(cum_unk[min(5, L) - 1])
        if _u5 > float(getattr(_P, "L_OTT_MAX_UNKNOWN_TOP5", 0)):
            continue
        if u_h > float(getattr(_P, "L_OTT_MAX_UNKNOWN_HEAD", 1)):
            continue
        t_L = float(cum_true[L - 1])
        u_L = float(cum_unk[L - 1])
        p_eff = (t_L + unknown_credit * u_L) / L
        rel_L = float(cum_dcg[L - 1] / max(cum_disc[L - 1], 1e-12))
        cov = float(1.0 - np.exp(-L / max(tau_len, 1e-9)))
        obj = (p_eff ** eta) * (rel_L ** rho) * cov
        if obj > best_obj + 1e-12 or (abs(obj - best_obj) <= 1e-12 and p_eff >= best_peff
                                      and L > best_L):
            best_obj, best_L, best_peff, best_unk = obj, L, p_eff, int(u_h)
    if best_L == 0:
        return [], {"ok": False, "motivo": "purezza_insufficiente", "purity_12": 0.0, "L*": 0,
                    "tenuti": 0}

    testa = puliti[:best_L]
    coda = [i for i in puliti[best_L:] if int(veri[i]) == 1][: max(0, 60 - best_L)]
    tenuti = testa + coda
    h = min(best_L, head_eval)
    n_true_h = int(cum_true[h - 1])
    n_unk_h = int(cum_unk[h - 1])
    eval_h = max(h - n_unk_h, 1)
    return tenuti, {
        "ok": True, "motivo": "ok",
        "purity_12": round(n_true_h / float(eval_h), 4),
        "true_12": n_true_h, "ignoti_12": n_unk_h, "false_12": 0,
        "L*": int(best_L), "tenuti": len(tenuti), "obiettivo": round(best_obj, 6),
        "p_eff": round(best_peff, 4),
    }


def applica_filtro_testa_e_coda(
    titoli: Sequence[Mapping[str, Any]],
    indici_testa_L_star: Sequence[int],
    valuta_titolo: Callable[[int], int],
    *,
    cap_servito: int = 60,
) -> list[Mapping[str, Any]]:
    """LA TESTA VERIFICATA `L*` + LA CODA DI SOLI TRUE (ticket 47, G13-1) — funzione PURA.

    PERCHE' ESISTE. Dopo la scelta di `L*` la riga doveva essere RICOSTRUITA come testa + coda
    filtrata; invece c'era `if _tenuti12 != list(range(len(_tenuti12))): sh.titoli = [...]`, che
    quando i tenuti erano un prefisso contiguo (il caso normale!) non tagliava NIENTE: la lista
    servita restava quella lunga e sporca (P38 *Animazione Pixar*: 100 titoli serviti, 70 non-Pixar;
    *Film di guerra* con un documentario in coda).

    Garanzia, per costruzione:
      · i primi `len(indici_testa_L_star)` titoli sono la testa verificata `L*` (0 FALSE);
      · i titoli successivi (per lo scroll Stremio) entrano SOLO se `valuta_titolo(i) == 1`
        (TRUE) — ne' FALSE ne' UNKNOWN in coda;
      · la lista non supera `cap_servito` titoli.

    `valuta_titolo(i)` riceve l'INDICE nella lista originale e ritorna `1` (TRUE), `0` (FALSE) o
    `-1` (UNKNOWN).
    """
    testa_idx_set = set(int(i) for i in indici_testa_L_star)
    testa = [titoli[int(i)] for i in indici_testa_L_star if 0 <= int(i) < len(titoli)]
    cap = max(int(cap_servito), 0)
    if cap and len(testa) >= cap:
        return testa[:cap]
    if not cap:
        cap = len(titoli)
    coda_vera: list[Mapping[str, Any]] = []
    for idx, item in enumerate(titoli):
        if idx in testa_idx_set:
            continue
        if int(valuta_titolo(idx)) == 1:
            coda_vera.append(item)
            if len(testa) + len(coda_vera) >= cap:
                break
    return list(testa) + coda_vera


def assert_nessun_falso_servito(
    shelves: Sequence[Any],
    valuta_titolo_per_shelf: Callable[[Any, Mapping[str, Any]], int],
) -> None:
    """IL GATE `0 FALSE` SULL'INTERA LISTA SERVITA (ticket 47, G13-1) — funzione PURA.

    Non solo i primi 12: la coda per lo scroll Stremio e' servita quanto la testa, e un titolo
    che smentisce il nome non deve arrivare all'utente in nessuna posizione. `valuta(...)`
    ritorna `1` TRUE, `0` FALSE, `-1` UNKNOWN (i titoli senza metadati non sono una negazione).
    """
    violazioni: list[tuple[str, int, Any]] = []
    for sh in shelves:
        for pos, item in enumerate(getattr(sh, "titoli", ()) or ()):
            if int(valuta_titolo_per_shelf(sh, item)) == 0:
                violazioni.append((getattr(sh, "nome", "?"), pos,
                                   (item or {}).get("key") if isinstance(item, Mapping) else item))
                break
    if violazioni:
        raise AssertionError(
            f"Trovate {len(violazioni)} righe con titoli FALSE nella lista servita "
            f"(es. {violazioni[:5]})"
        )


def collisione_pool(
    keys_a: Sequence[str],
    keys_b: Sequence[str],
    *,
    max_ov5: int | None = None,
    max_ov12: int | None = None,
    max_coef12: float | None = None,
    max_rbo20: float | None = None,
    rbo_p: float = 0.85,
) -> tuple[bool, str]:
    """IL CANCELLO UNICO DEI DOPPIONI (ticket 35) — funzione PURA, un solo posto.

    Quattro condizioni, tutte insieme (il ticket 35 le chiede nello stesso cancello):
      · `overlap@5 <= max_ov5`      (1 nel pool, 0 nella board)
      · `overlap@12 <= max_ov12`    (2 nel pool, 1 nella board)
      · `OverlapCoefficient@12 <= max_coef12` (0,20): protegge le righe da 8-10 titoli, che
        l'overlap assoluto non vedrebbe (8 su 8 condivisi e' 1,0)
      · `RBO@20 < max_rbo20` (0,35)
    Ritorna `(collide, motivo)`.
    """
    max_ov5 = int(getattr(_P, "POOL_MAX_CONDIVISI_TESTA5", 1) if max_ov5 is None else max_ov5)
    max_ov12 = int(getattr(_P, "POOL_MAX_CONDIVISI_12", 2) if max_ov12 is None else max_ov12)
    max_coef12 = float(getattr(_P, "POOL_MAX_COEF12", 0.20) if max_coef12 is None else max_coef12)
    max_rbo20 = float(getattr(_P, "ACCORPA_RBO_HARD_POOL", 0.35)
                      if max_rbo20 is None else max_rbo20)
    s5a, s5b = set(list(keys_a)[:5]), set(list(keys_b)[:5])
    if len(s5a & s5b) > max_ov5:
        return True, "ov5"
    s12a, s12b = set(list(keys_a)[:12]), set(list(keys_b)[:12])
    ov12 = len(s12a & s12b)
    if ov12 > max_ov12:
        return True, "ov12"
    den = min(len(s12a), len(s12b))
    if den > 0 and (ov12 / float(den)) > max_coef12 + 1e-12:
        return True, "ov_coef12"
    # RBO@20 e' 0 se i due top-20 non condividono NIENTE: il controllo sugli insiemi costa un
    # hash set, il calcolo dell'RBO costa 20 iterazioni Python. Il cancello gira O(n^2) due volte
    # per chiamata: senza questo scorciatoia la latenza passava da 1,8 a ~4 s.
    if not (set(list(keys_a)[:20]) & set(list(keys_b)[:20])):
        return False, ""
    if _rbo20(list(keys_a), list(keys_b), p=rbo_p) >= max_rbo20:
        return True, "rbo20"
    return False, ""


def cancello_finale_righe(
    righe: Sequence[Any],
    *,
    abilita_peeling: bool | None = None,
    max_ov5: int | None = None,
    max_ov12: int | None = None,
    max_coef12: float | None = None,
    min_retention: float | None = None,
    lunghezza: int | None = None,
    budget: int | None = None,
) -> tuple[list[Any], list[dict[str, Any]]]:
    """IL CANCELLO FINALE POST-PIPELINE SULLE RIGHE SERVITE (ticket 35) — con Exclusive Peeling.

    PERCHE' ESISTE. Il dedup del giro 7 (`costruisci_pool`) girava SOLO sulla strada del pool
    (board): le righe che `scaffali` serve — quelle che il banco misura e che i valutatori
    giudicano — non passavano da nessun cancello sui titoli. Misurato: 26 coppie con overlap@12
    > 2 nel dump del giro 7 (7 su 12 nella coppia peggiore, «Isekai · Reincarnazione» contro
    «Anime · Dalle light novel»), tutte dentro lo stesso (profilo, medium).

    ORDINE: e' l'ULTIMO passo, dopo firma, L* e diversificazione. Per ogni riga in ordine:
      1. si confronta con le righe gia' ACCETTATE con `collisione_pool` (le quattro condizioni);
      2. se collide, EXCLUSIVE PEELING: si tolgono dalla riga i titoli gia' presi (i primi 12
         delle righe con cui collide) e si tiene la riga solo se conserva >= `L_OTT_MIN` titoli,
         purezza (nessun titolo tolto che fosse un FALSE: i FALSE non ci sono gia'), e almeno
         `PEELING_MIN_RETENTION` (0,65) della rilevanza media originale;
      3. altrimenti la riga si scarta (motivo dichiarato).
    """
    abilita_peeling = bool(getattr(_P, "PEELING_ATTIVO", True)
                           if abilita_peeling is None else abilita_peeling)
    min_retention = float(getattr(_P, "PEELING_MIN_RETENTION", 0.65)
                          if min_retention is None else min_retention)
    l_min = int(getattr(_P, "L_OTT_MIN", 8) if lunghezza is None else lunghezza)

    accettate: list[Any] = []
    chiavi: list[list[str]] = []
    scarti: list[dict[str, Any]] = []
    for sh in righe:
        if budget is not None and len(accettate) >= int(budget):
            break
        k = [str(x) for x in (getattr(sh, "top20_keys", None) or ())]
        if len(k) < l_min:
            scarti.append({"nome": getattr(sh, "nome", ""), "motivo": "troppo_corta"})
            continue
        coll: list[tuple[int, str]] = []
        for j, ka in enumerate(chiavi):
            c, motivo = collisione_pool(k, ka, max_ov5=max_ov5, max_ov12=max_ov12,
                                        max_coef12=max_coef12)
            if c:
                coll.append((j, motivo))
        if not coll:
            accettate.append(sh)
            chiavi.append(k)
            continue
        salvata = False
        if abilita_peeling and getattr(sh, "titoli", None):
            vietati: set[str] = set()
            for j, _ in coll:
                vietati.update(chiavi[j][:12])
            tit_rest = [t for t in sh.titoli
                        if str((t or {}).get("key") or "") not in vietati]
            if len(tit_rest) >= l_min:
                orig = [float((t or {}).get("punteggio") or 0.0) for t in sh.titoli[:l_min]]
                nuovo = [float((t or {}).get("punteggio") or 0.0) for t in tit_rest[:l_min]]
                r_o = float(np.mean(orig)) if orig else 0.0
                r_n = float(np.mean(nuovo)) if nuovo else 0.0
                retention = (r_n / r_o) if r_o > 1e-12 else 0.0
                k_new = [str((t or {}).get("key") or "") for t in tit_rest[:20]]
                ancora = any(collisione_pool(k_new, ka, max_ov5=max_ov5, max_ov12=max_ov12,
                                             max_coef12=max_coef12)[0] for ka in chiavi)
                if retention >= min_retention and not ancora:
                    sh.titoli = tit_rest
                    sh.top20_keys = _top20_keys(tit_rest)
                    sh.top10_cands = set(sh.top20_keys[:10])
                    sh._peeled = True
                    accettate.append(sh)
                    chiavi.append(k_new)
                    salvata = True
                    _debug_cluster("peeling-salva-riga", nome=str(getattr(sh, "nome", "")),
                                   retention=round(retention, 3), restano=len(tit_rest))
        if not salvata:
            scarti.append({"nome": str(getattr(sh, "nome", "")),
                           "motivo": f"collisione:{coll[0][1]}",
                           "contro": str(getattr(accettate[coll[0][0]], "nome", ""))})
    return accettate, scarti


def costruisci_pool(
    candidati: Sequence[Mapping[str, Any]],
    *,
    pool_budget: int | None = None,
    rbo_hard: float | None = None,
    max_head5_overlap: int | None = None,
    max_head12_overlap: int | None = None,
    max_per_parent: int | None = None,
    lam_utility: float = 0.40,
    lam_overlap: float = 0.55,
) -> list[dict[str, Any]]:
    """Costruisce il POOL VERIFICATO di un (profilo, medium) — greedy, deterministico.

    Accetta solo candidati con almeno un nome verificato e un top-20. Massimizza
    `copertura dei semi + lam_utility * utilita' - lam_overlap * overlap` sotto i vincoli rigidi:
    RBO@20 < `ACCORPA_RBO_HARD_POOL` (0,35), al massimo 1 titolo condiviso nei primi 5, al massimo
    `POOL_MAX_PER_PADRE` (2) righe per concetto padre, un solo nome primario per riga.
    """
    budget = int(getattr(_P, "POOL_BUDGET", 24) if pool_budget is None else pool_budget)
    rbo_h = float(getattr(_P, "ACCORPA_RBO_HARD_POOL", 0.35) if rbo_hard is None else rbo_hard)
    max_h5 = int(getattr(_P, "POOL_MAX_CONDIVISI_TESTA5", 1)
                 if max_head5_overlap is None else max_head5_overlap)
    max_h12 = int(getattr(_P, "POOL_MAX_CONDIVISI_12", 2)
                  if max_head12_overlap is None else max_head12_overlap)
    max_par = int(getattr(_P, "POOL_MAX_PER_PADRE", 2) if max_per_parent is None else max_per_parent)

    valid = [dict(c) for c in candidati
             if c.get("nomi") and c.get("top20")]
    if not valid or budget <= 0:
        return []

    # TICKET 35 — LA REGOLA DEI >= 2 SEMI: una riga da un seme solo e' un «interesse mai espresso»
    # (bocciata dai valutatori). Eccezione dichiarata: 1 seme `loved`/`liked` con lift >= 8 e
    # width_index < 0.35 — la nicchia precisa che il prodotto vuole comunque mostrare.
    _semi_min = int(getattr(_P, "RIGA_SEMI_MIN", 2))
    _validi_semi: list[dict[str, Any]] = []
    for _c in valid:
        _n_semi = len(_c.get("semi") or ())
        if _n_semi >= _semi_min:
            _validi_semi.append(_c)
            continue
        _l = _c.get("lift")
        _w = _c.get("width_index")
        _forte = bool(_c.get("seme_forte"))
        if (_n_semi == 1 and _forte and _l is not None and float(_l) >= 8.0
                and (_w is None or float(_w) < 0.35)):
            _validi_semi.append(_c)
    valid = _validi_semi
    if not valid:
        return []

    # TICKET 32/35 — IL GATE A DUE REGIMI: fino a `Q_REGIME_K_MIN` righe per medium basta
    # Q >= `Q_SOGLIA_BASSA`; da li' in poi entra solo chi ha Q >= `Q_SOGLIA_ALTA`, e a
    # `Q_REGIME_K_MAX` si chiude. Il pool cresce solo con righe da BUONA, mai diluendo.
    _k_min = int(getattr(_P, "Q_REGIME_K_MIN", 7))
    _k_max = int(getattr(_P, "Q_REGIME_K_MAX", 10))
    _q_bassa = float(getattr(_P, "Q_SOGLIA_BASSA", 0.55))
    _q_alta = float(getattr(_P, "Q_SOGLIA_ALTA", 0.64))
    _q_alta_broad = float(getattr(_P, "Q_SOGLIA_ALTA_BROAD", 0.72))
    if bool(getattr(_P, "Q_UTILITA_ATTIVA", True)):
        budget = min(budget, _k_max)

    semi_visti: collections.Counter = collections.Counter()
    w_tot = float(sum(len(c.get("semi") or ()) for c in valid)) or 1.0
    marginal = (1.0, 0.35, 0.10)

    scelti: list[int] = []
    scelti_set: set[int] = set()
    per_padre: collections.Counter = collections.Counter()
    nomi_usati: set[str] = set()
    rbo_cache: dict[tuple[int, int], float] = {}

    def _rbo(i: int, j: int) -> float:
        k = (i, j) if i < j else (j, i)
        v = rbo_cache.get(k)
        if v is None:
            v = _rbo20(valid[i]["top20"], valid[j]["top20"])
            rbo_cache[k] = v
        return v

    while len(scelti) < budget:
        best_i, best_gain = -1, -1e9
        _q_ora = _q_bassa if len(scelti) < _k_min else _q_alta
        for i, cand in enumerate(valid):
            if i in scelti_set:
                continue
            # TICKET 44: in regime alto la soglia e' 0,64 per i concetti SPECIFICI e resta 0,72
            # per i LARGHI (il tetto vecchio, mai allentato sul broad).
            _q_cand = _q_ora
            if len(scelti) >= _k_min and cand.get("broad"):
                _q_cand = _q_alta_broad
            if bool(getattr(_P, "Q_UTILITA_ATTIVA", True)) and float(cand.get("utilita") or 0.0) < _q_cand:
                continue
            if per_padre.get(str(cand.get("parent") or ""), 0) >= max_par:
                continue
            if all(nm in nomi_usati for nm in cand["nomi"]):
                continue
            h5 = set(cand.get("head5") or tuple(cand["top20"][:5]))
            if any(len(h5 & set(valid[j].get("head5") or tuple(valid[j]["top20"][:5]))) > max_h5
                   for j in scelti):
                continue
            h12 = set(cand.get("head12") or tuple(cand["top20"][:12]))
            if any(len(h12 & set(valid[j].get("head12") or tuple(valid[j]["top20"][:12]))) > max_h12
                   for j in scelti):
                continue
            # TICKET 35: l'OverlapCoefficient@12 e' nel cancello unico (`collisione_pool`).
            if any(collisione_pool(list(cand["top20"]), list(valid[j]["top20"]),
                                    max_ov5=max_h5, max_ov12=max_h12,
                                    max_rbo20=rbo_h)[0] for j in scelti):
                continue
            ovs = [_rbo(i, j) for j in scelti]
            if any(v >= rbo_h for v in ovs):
                continue
            cov = 0.0
            for sm in (cand.get("semi") or ()):
                cnt = int(semi_visti[sm])
                cov += (marginal[cnt] if cnt < len(marginal) else 0.0)
            cov /= w_tot
            ov_pen = (max(ovs) + 0.25 * sum(ovs)) if ovs else 0.0
            gain = cov + lam_utility * float(cand.get("utilita") or 0.0) - lam_overlap * ov_pen
            if gain > best_gain + 1e-12 or (
                abs(gain - best_gain) <= 1e-12 and best_i >= 0
                and str(cand["shelf_id"]) < str(valid[best_i]["shelf_id"])
            ):
                best_gain, best_i = gain, i
        if best_i < 0:
            break
        scelti.append(best_i)
        scelti_set.add(best_i)
        c = valid[best_i]
        for sm in (c.get("semi") or ()):
            semi_visti[sm] += 1
        per_padre[str(c.get("parent") or "")] += 1
        libero = next((nm for nm in c["nomi"] if nm not in nomi_usati), None)
        if libero:
            nomi_usati.add(libero)
    return [valid[i] for i in scelti]


def board_del_giorno(
    engine: Any,
    semi: Sequence[Any],
    medium: str | None = None,
    *,
    profile_id: str = "profilo",
    day: Any = None,
    n: int = 16,
    cap: int = 100,
    W_aff: Any = None,
    **kw: Any,
) -> tuple[list[Any], list[dict[str, Any]]]:
    """LA BOARD DI UN GIORNO (ticket 27): pool verificato + rotazione, funzione pura della data.

    Ritorna `(righe_servite, pool)`:
      · `pool` sono le righe del POOL VERIFICATO (`costruisci_pool`), con i nomi varianti;
      · `righe_servite` e' la VISTA di oggi — le righe di `scaffali` riordinate e ridotte a
        `ROTATION_K_SHOW` secondo `ruota_pool(profilo, data, pool)`, con `nome_display` preso
        dalla variante scelta dal rotatore.

    E' la funzione che il serving chiama quando vuole la board del giorno; `scaffali` resta la
    generazione (pool + nomi) e non conosce la data.
    """
    import datetime as _dt
    righe = scaffali(engine=engine, semi=semi, medium=medium, n=n, cap=cap, W_aff=W_aff, **kw)
    pool = costruisci_pool([riga_pool_da_shelf(sh, indice=i)
                            for i, sh in enumerate(righe)])
    d = day if day is not None else _dt.date.today()
    if isinstance(d, str):
        d = _dt.date.fromisoformat(d)
    viste = ruota_pool(pool, str(profile_id), d)
    per_id = {str(sh.catalog_id): sh for sh in righe}
    out: list[Any] = []
    for v in viste:
        sh = per_id.get(str(v["shelf_id"]))
        if sh is None:
            continue
        sh.nome_display = str(v["nome"])
        out.append(sh)
    return out, pool


def _pool_giorno(
    pool: Sequence[Mapping[str, Any]],
    profile_id: str,
    day: "object",
    *,
    k_show: int,
    n_ancore: int,
    eta_recenti: Mapping[str, int],
    cooldown: int,
    jitter: float,
    max_anime_rows: int | None,
) -> list[dict[str, Any]]:
    """Selezione deterministica di UNA giornata: ancore stabili + slot rotanti con cooldown."""
    day_iso = day.isoformat()
    epoca = day.toordinal() // 3          # le ancore ruotano ogni 3 giorni

    ordered = sorted(pool, key=lambda s: (-round(float(s.get("utilita") or 0.0), 8),
                                           str(s.get("shelf_id"))))
    selected: list[tuple[dict, bool]] = []
    usati_id: set[str] = set()
    usati_padri: set[str] = set()
    usati_h5: set[str] = set()
    usati_h12: list[set[str]] = []
    usati_nomi: set[str] = set()
    anime_cnt = 0

    def _anime(sh: Mapping[str, Any]) -> bool:
        return str(sh.get("medium") or "").endswith("_anime") or bool(sh.get("anime"))

    def _puo(sh: Mapping[str, Any], stretto: bool) -> bool:
        if str(sh.get("shelf_id")) in usati_id:
            return False
        if str(sh.get("parent") or "") in usati_padri:
            return False
        h5 = set(sh.get("head5") or tuple((sh.get("top20") or ())[:5]))
        if stretto and (h5 & usati_h5):
            return False
        # TICKET 29 (M4): nella STESSA GIORNATA al massimo 1 titolo condiviso nei primi 12.
        if stretto and usati_h12:
            h12 = set(sh.get("head12") or tuple((sh.get("top20") or ())[:12]))
            _max12 = int(getattr(_P, "BOARD_MAX_CONDIVISI_12", 1))
            if any(len(h12 & v) > _max12 for v in usati_h12):
                return False
        if max_anime_rows is not None and _anime(sh) and anime_cnt >= max_anime_rows:
            return False
        if all(nm in usati_nomi for nm in (sh.get("nomi") or ())):
            return False
        return True

    def _nome(sh: Mapping[str, Any]) -> str:
        nomi = list(sh.get("nomi") or (sh.get("nome") or "",))
        liberi = [nm for nm in nomi if nm not in usati_nomi] or nomi
        if len(liberi) == 1:
            return liberi[0]
        k = int(_det_unit_hash(f"name|{profile_id}|{epoca}|{sh.get('shelf_id')}") * len(liberi))
        return liberi[min(k, len(liberi) - 1)]

    def _commit(sh: Mapping[str, Any], ancora: bool) -> None:
        nonlocal anime_cnt
        selected.append((sh, ancora))
        usati_id.add(str(sh.get("shelf_id")))
        usati_padri.add(str(sh.get("parent") or ""))
        usati_h5.update(sh.get("head5") or tuple((sh.get("top20") or ())[:5]))
        usati_h12.append(set(sh.get("head12") or tuple((sh.get("top20") or ())[:12])))
        if _anime(sh):
            anime_cnt += 1

    # 1. ancore: slot stabili per finestre di 3 giorni
    anc_pool = ordered[: min(len(ordered), max(4, n_ancore * 2))]
    anc_scored = sorted(
        anc_pool,
        key=lambda sh: (
            -(float(sh.get("utilita") or 0.0)
              + 0.12 * _det_unit_hash(f"anc|{profile_id}|{epoca}|{sh.get('shelf_id')}")),
            str(sh.get("shelf_id")),
        ),
    )
    for sh in anc_scored:
        if len(selected) >= min(n_ancore, k_show):
            break
        if _puo(sh, True):
            _commit(sh, True)

    # 2. slot rotanti: penalizza le righe esposte negli ultimi `cooldown` giorni. UNA PASSATA
    #    SOLA, e i vincoli della giornata restano RIGIDI: se il pool non regge `k_show` righe
    #    senza sovrapposizioni la board esce piu' corta e lo dichiara — non si riempie con
    #    doppioni (ticket 27: «0 titoli condivisi nei primi 5 nella stessa giornata»).
    def _punteggio(sh: Mapping[str, Any]) -> float:
        eta = eta_recenti.get(str(sh.get("shelf_id")))
        if eta is None or eta > cooldown:
            cool = 1.0
        else:
            cool = min(1.0, 0.05 + 0.95 * ((eta - 1) / max(cooldown, 1)))
        jit = jitter * _det_unit_hash(f"rot|{profile_id}|{day_iso}|{sh.get('shelf_id')}")
        return float(sh.get("utilita") or 0.0) * cool + jit

    restanti = [sh for sh in ordered if _puo(sh, True)]
    restanti.sort(key=lambda sh: (-round(_punteggio(sh), 9), str(sh.get("shelf_id"))))
    for sh in restanti:
        if len(selected) >= k_show:
            break
        if _puo(sh, True):
            _commit(sh, False)

    out: list[dict[str, Any]] = []
    for pos, (sh, ancora) in enumerate(selected, 1):
        nm = _nome(sh)
        usati_nomi.add(nm)
        out.append({
            "slot": pos,
            "shelf_id": str(sh.get("shelf_id")),
            "nome": nm,
            "ancora": bool(ancora),
        })
    return out


def ruota_pool(
    pool: Sequence[Mapping[str, Any]],
    profile_id: str,
    day: "object",
    *,
    k_show: int | None = None,
    n_ancore: int | None = None,
    cooldown: int | None = None,
    jitter: float | None = None,
    max_anime_rows: int | None = None,
) -> list[dict[str, Any]]:
    """La BOARD DI UN GIORNO: funzione PURA di `(profilo, data, pool)` (ticket 27, punto 2).

    Ricostruisce deterministicamente la storia degli ultimi `2 * cooldown` giorni (nessun
    database): le righe esposte di recente sono penalizzate, le ancore ruotano ogni 3 giorni, e
    nella stessa giornata non possono comparire due righe con lo stesso concetto padre o un
    titolo condiviso nei primi 5.
    """
    k = int(getattr(_P, "ROTATION_K_SHOW", 6) if k_show is None else k_show)
    na = int(getattr(_P, "ROTATION_ANCORE", 2) if n_ancore is None else n_ancore)
    cd = int(getattr(_P, "ROTATION_COOLDOWN_GIORNI", 4) if cooldown is None else cooldown)
    jit = float(getattr(_P, "ROTATION_JITTER", 0.22) if jitter is None else jitter)
    if not pool or k <= 0:
        return []

    finestra = max(1, cd * 2)
    ultimo_visto: dict[str, int] = {}
    viste: list[dict[str, Any]] = []
    if not bool(getattr(_P, "ROTATION_ENABLED", True)):
        return []

    import datetime as _dt
    giorno_ord = day.toordinal()
    for cur in range(giorno_ord - finestra, giorno_ord + 1):
        d = _dt.date.fromordinal(cur)
        eta = {sid: (cur - o) for sid, o in ultimo_visto.items() if 0 < (cur - o) <= cd}
        viste = _pool_giorno(
            pool, profile_id, d, k_show=k, n_ancore=na, eta_recenti=eta,
            cooldown=cd, jitter=jit, max_anime_rows=max_anime_rows,
        )
        for v in viste:
            if not v["ancora"]:
                ultimo_visto[v["shelf_id"]] = cur
    return viste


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
    # NOVITA' (ticket 26): quanto questa riga porta che il resto del pool non porta. Serve alle
    # righe nate da un CONCETTO, che riusano i semi di un'altra riga per costruzione (la
    # proiezione PPR, non la partizione, le rende diverse): senza questo termine il selettore,
    # che misura solo la COPERTURA dei semi, le scarterebbe sempre (nuova copertura = 0).
    novelty: float = 0.0
    # TICKET 58 (G20): un candidato nato da un concetto STRUTTURALE (`X_struct`). Il selettore
    # non lo fa entrare nel denominatore della copertura (`w_tot`): cosi' accendere o spegnere
    # un concetto strutturale non cambia il guadagno di copertura — e l'ordine — dei blueprint
    # keyword (misurato: `anime_scifi_distopia` spostava `Isekai` 8 semi fuori selezione).
    is_struct: bool = False


def soprainsieme_proprio(a: Sequence[int], b: Sequence[int]) -> bool:
    """TICKET 59 (G21) — REGOLA DEL SOPRAINSIEME: i semi di A contengono quelli di B, e A ne ha di piu'.

    Vero quando `B ⊂ A` (inclusione stretta, B non vuoto). E' il rapporto che nel giro 20 faceva
    scartare il blueprint strutturale da 4 semi (`epica_storica_medievale`) perche' il selettore
    aveva gia' preso il blueprint keyword da 2 semi che ne e' un sottoinsieme: A aggiunge semi che
    B non copre, ma la collisione RBO con B lo teneva fuori per sempre.

    NON e' simmetrica: `soprainsieme_proprio(B, A)` e' False, quindi un sottoinsieme di una riga gia'
    scelta resta in collisione (non aggiungerebbe copertura: sarebbe la stessa riga due volte).
    """
    sb = {int(x) for x in b}
    if not sb:
        return False
    sa = {int(x) for x in a}
    return len(sa) > len(sb) and sb <= sa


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
    w_tot: float | None = None,
) -> tuple[list[int], bool]:
    """Selezione greedy submodulare con vincoli rigidi e budget dinamico (§B.6-B.7).

    TICKET 58 (G20) — ISOLAMENTO DEI CONCETTI STRUTTURALI. Il denominatore `w_tot` della
    copertura e' l'unione dei semi dei candidati NON strutturali (`is_struct=False`).
    Prima l'unione comprendeva anche i blueprint `X_struct`: accendere `anime_scifi_distopia`
    allargava il denominatore, riduceva il guadagno di copertura di OGNI riga e cambiava
    l'ordine del greedy — `Isekai` (8 semi, che diventa «Isekai · Magia») usciva dalla
    selezione. Con l'isolamento il denominatore non dipende dai concetti strutturali.
    """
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
    # TICKET 59 (G21) — interruttore della regola del soprainsieme (`False` = giro 20).
    eccezione_sopra = bool(_param("SOPRAINSIEME_RBO_ECCEZIONE", True))
    # TICKET 59 (G21) — soglia di RIAPERTURA: sotto `SELEZIONE_TAU_STOP` una candidata che sia
    # soprainsieme proprio di una riga gia' scelta entra lo stesso se il guadagno netto arriva qui.
    tau_sopra = float(_param("SOPRAINSIEME_TAU_STOP", 0.02)) if eccezione_sopra else tau_stop

    if w_tot is None:
        used_seed_ids = {s for c in candidates if not c.is_struct for s in c.seed_ids}
        if not used_seed_ids:
            used_seed_ids = {s for c in candidates for s in c.seed_ids}
        w_tot = float(sum(float(seed_weights[s]) for s in used_seed_ids
                          if 0 <= s < len(seed_weights))) or 1.0

    selected: list[int] = []
    selected_set: set[int] = set()
    covered: set[int] = set()
    used_labels: set[str] = set()
    used_colls: set[int] = set()
    stopped_by_tau = False

    _trace = os.environ.get("YACA_DEBUG_GREEDY", "") in ("1", "true", "yes")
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
            # TICKET 59 (G21) — la collisione RBO con una riga di cui questo candidato e' un
            # SOPRAINSIEME PROPRIO non e' un divieto (la scelta si riapre, vedi sotto): la
            # penalita' `ov_pen` invece resta piena, e' il prezzo della sovrapposizione che si
            # sta per sanare. Ogni collisione SENZA contenimento resta un divieto.
            if eccezione_sopra:
                ovs_veto = [v for v, s_r in zip(ovs, selected)
                            if not soprainsieme_proprio(cand.seed_ids, candidates[s_r].seed_ids)]
            else:
                ovs_veto = ovs
            if any(v >= rbo_hard for v in ovs_veto):
                if _trace:
                    _debug_cluster("greedy-rbo-veto", r=r, label=str(cand.label),
                                   seeds=list(cand.seed_ids),
                                   ovs=[round(float(v), 4) for v in ovs],
                                   ovs_veto=[round(float(v), 4) for v in ovs_veto],
                                   sel_seeds=[list(candidates[s_r].seed_ids) for s_r in selected],
                                   sel_labels=[str(candidates[s_r].label) for s_r in selected])
                continue

            new_cov = sum(
                float(seed_weights[s])
                for s in cand.seed_ids
                if s not in covered and 0 <= s < len(seed_weights)
            ) / w_tot
            q_r = (max(0.0, float(cand.cohesion)) ** alpha) * (1.0 + beta if cand.has_strong_signal else 1.0)
            ov_pen = sum(ovs)
            gain = new_cov + lam_q * q_r + float(cand.novelty) - lam_ov * ov_pen
            if gain > best_gain + 1e-12:
                best_gain = gain
                best_r = r
            if _trace:
                _debug_cluster("greedy-cand", r=r, label=str(cand.label), seeds=list(cand.seed_ids),
                               new_cov=round(new_cov, 4), q=round(lam_q * q_r, 4),
                               nov=round(float(cand.novelty), 4), ov=round(ov_pen, 4),
                               gain=round(gain, 4), best=round(best_gain, 4))

        if _trace:
            _debug_cluster("greedy-pick", step=len(selected), best_r=best_r,
                           best_label=(str(candidates[best_r].label) if best_r >= 0 else None),
                           best_gain=round(best_gain, 4), tau=tau_stop, budget=budget)
        if best_r < 0:
            break
        if selected and best_gain < tau_stop:
            # TICKET 59 (G21) — LA RIAPERTURA. Sotto `SELEZIONE_TAU_STOP` il ciclo si ferma, ma se
            # il candidato migliore e' un SOPRAINSIEME PROPRIO di una riga gia' scelta si riapre
            # fino a `SOPRAINSIEME_TAU_STOP` (0,02): il guadagno e' gia' netto sui semi non
            # ancora coperti e la penale di sovrapposizione e' piena, quindi si accetta solo un
            # guadagno residuo, non un pareggio.
            _riapre = (eccezione_sopra and best_r >= 0 and best_gain >= tau_sopra
                       and any(soprainsieme_proprio(candidates[best_r].seed_ids,
                                                    candidates[s_r].seed_ids)
                               for s_r in selected))
            if not _riapre:
                stopped_by_tau = True
                break

        selected.append(best_r)
        selected_set.add(best_r)
        cand_best = candidates[best_r]
        # TICKET 59 (G21) — SOSTITUZIONE B→A: se il candidato appena scelto e' un SOPRAINSIEME
        # PROPRIO di righe gia' selezionate, quelle escono. A ne copre tutti i semi (il guadagno
        # netto e' gia' stato misurato su `covered`) e ne aggiunge: tenerle tutte e due sarebbe
        # la stessa riga due volte. A entra solo se il suo guadagno ha passato la soglia (normale
        # o di riapertura, vedi sopra).
        if eccezione_sopra:
            _rimpiazzate = [s_r for s_r in selected
                            if s_r != best_r
                            and soprainsieme_proprio(cand_best.seed_ids, candidates[s_r].seed_ids)]
            if _rimpiazzate:
                selected = [s_r for s_r in selected if s_r not in _rimpiazzate]
                selected_set = set(selected)
                covered = {int(s) for s_r in selected for s in candidates[s_r].seed_ids}
                used_labels = {candidates[s_r].label for s_r in selected if candidates[s_r].label}
                used_colls = {candidates[s_r].dom_coll for s_r in selected
                              if candidates[s_r].dom_coll is not None and candidates[s_r].dom_coll > 0}
                if _trace:
                    _debug_cluster("greedy-sostituzione", best_r=best_r, rimpiazzate=_rimpiazzate,
                                   seeds=list(cand_best.seed_ids))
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


def _rispetta_min_size(
    comunita: Sequence[Sequence[int]],
    A: np.ndarray,
    min_size: int,
    modo: str = "isolati",
) -> list[list[int]]:
    """VINCOLO «nessuna comunita' sotto `min_size` semi» (ticket 61) su una partizione di Leiden.

    Leiden assegna ogni nodo a una comunita' e non conosce taglie minime: su un profilo reale
    produce anche comunita' da 1-2 semi. Questo e' il vincolo che le toglie di mezzo, con due
    modi possibili (misurati entrambi sul profilo vero, vedi report giro 23):

      · `modo="isolati"`: i membri tornano SEMI ISOLATI (una lista per seme -> la pipeline li
        mette in `isolated`, dove agiscono le regole di aggancio e il paracadute delle mini-righe
        gia' esistenti). Nessuna invenzione: e' lo stesso canale dei singleton di Leiden.
      · `modo="riaggancio"`: la comunita' troppo piccola si FONDE con la comunita' abbastanza
        grande con cui ha il PESO TOTALE maggiore (`sum_{i in piccola, j in grande} A[i,j]`). Se
        non esiste nessuna comunita' abbastanza grande (o il peso e' zero) resta isolata.

    I semi delle comunita' piccole non spariscono MAI: o finiscono in una comunita' abbastanza
    grande, o finiscono nel canale degli isolati.
    """
    if min_size <= 1 or not comunita:
        return [sorted(int(x) for x in c) for c in comunita]

    tenute = [sorted(int(x) for x in c) for c in comunita if len(c) >= min_size]
    piccole = sorted(
        (sorted(int(x) for x in c) for c in comunita if len(c) < min_size),
        key=lambda c: (len(c), c[0]),
    )
    isolate: list[list[int]] = []
    for c in piccole:
        agganciata = False
        if str(modo) == "riaggancio" and tenute:
            migliore, val = None, 0.0
            for t in tenute:
                w = float(A[np.ix_(c, t)].sum())
                if w > val + 1e-12:
                    migliore, val = t, w
            if migliore is not None:
                migliore.extend(c)
                migliore.sort()
                agganciata = True
        if not agganciata:
            isolate.extend([int(x)] for x in c)
    return sorted(tenute + isolate, key=lambda c: (-len(c), c[0]))


def _fondi_fino_a_k(
    comunita: Sequence[Sequence[int]],
    A: np.ndarray,
    k_obiettivo: int,
) -> list[list[int]]:
    """VINCOLO «esattamente K righe-candidate» (ticket 61): fonde le comunita' piu' piccole.

    Si contano le comunita' DA ALMENO DUE SEMI (le uniche che possono diventare riga: le liste da
    un seme sono semi isolati). Finche' sono piu' di `k_obiettivo`, la piu' piccola si FONDE con la
    comunita' con cui ha il PESO TOTALE maggiore (`sum A[i,j]`); a parita' di taglia si parte dalla
    comunita' col primo indice piu' basso (deterministico). Se una comunita' non ha NESSUN legame
    positivo con le altre non si fonde a caso: si prova con la successiva, e se nessuna e'
    fondibile il ciclo si ferma (K e' un obiettivo, non un taglio arbitrario).

    Le comunita' da un seme restano dove sono (non si contano e non assorbono nulla), cosi' il
    vincolo non cambia il canale degli isolati.
    """
    gruppi = [sorted(int(x) for x in c) for c in comunita if len(c) > 0]
    if k_obiettivo <= 0:
        return sorted(gruppi, key=lambda c: (-len(c), c[0]))

    def _righe(gs: list[list[int]]) -> int:
        return sum(1 for c in gs if len(c) >= 2)

    while _righe(gruppi) > k_obiettivo and len(gruppi) > 1:
        candidate = sorted((j for j, c in enumerate(gruppi) if len(c) >= 2),
                           key=lambda j: (len(gruppi[j]), gruppi[j][0]))
        fatto = False
        for i in candidate:
            c = gruppi[i]
            migliore, val = None, 0.0
            for j, t in enumerate(gruppi):
                if j == i:
                    continue
                w = float(A[np.ix_(c, t)].sum())
                if w > val + 1e-12:
                    migliore, val = j, w
            if migliore is not None:
                gruppi[migliore] = sorted(gruppi[migliore] + c)
                gruppi.pop(i)
                fatto = True
                break
        if not fatto:
            break
    return sorted(gruppi, key=lambda c: (-len(c), c[0]))


def cluster_leiden_cpm(
    S: np.ndarray,
    gamma: float | None = None,
    per_cluster: int | None = None,
    max_comunita: int = 14,
    seed: int | None = None,
    k: int | None = None,
    min_size: int | None = None,
    min_mode: str | None = None,
    k_mode: str | None = None,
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

    DUE VINCOLI (ticket 61, default = comportamento storico: nessun vincolo).

      · `CLUSTERING_LEIDEN_MIN_SIZE` = m > 1: nessuna comunita' con meno di m semi diventa riga.
        `CLUSTERING_LEIDEN_MIN_MODE` sceglie dove finiscono i membri: `"isolati"` (default) o
        `"riaggancio"` — vedi `_rispetta_min_size`. Con m = 1 (default) nulla cambia.
      · `CLUSTERING_LEIDEN_K` = K > 0: il NUMERO DI RIGHE-CANDIDATE e' PREFISSATO (per medium: la
        pipeline chiama il clustering una volta per film e una per serie). Due modi, scelti da
        `CLUSTERING_LEIDEN_K_MODO`:
          - `"merge"` (default): si parte dalla partizione alla gamma attiva (quella fissa, o la
            ricerca automatica) e si FONDONO le comunita' piu' piccole in quella con cui hanno il
            peso totale maggiore finche' ne restano K (vedi `_fondi_fino_a_k`). I semi isolati non
            si contano e non si fondono: K parla delle righe, non dei semi orfani.
          - `"bisection"`: si cerca per bisezione (stessa ricerca deterministica, stesso seme) la
            gamma che produce esattamente K comunita' — la leva che il giro 22 aveva gia' bocciato.
        Con K = 0 (default) nulla cambia.

    ORDINE DEI VINCOLI. Partizione -> taglia minima (`MIN_SIZE`) -> numero prefissato (`K`).

    Returns:
        Comunita' come liste di indici posizionali (0..n-1) in `S`, ordinate per dimensione
        decrescente. Con `min_size > 1` e modo `"isolati"` le comunita' troppo piccole escono come
        liste da UN seme (la pipeline le manda in `isolated`).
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
    # I DUE VINCOLI DEL TICKET 61 (default = nessun vincolo, comportamento storico).
    k_fisso = int(_param("CLUSTERING_LEIDEN_K", 0)) if k is None else int(k)
    modo_k = str(_param("CLUSTERING_LEIDEN_K_MODO", "merge")) if k_mode is None else str(k_mode)
    taglia_min = int(_param("CLUSTERING_LEIDEN_MIN_SIZE", 1)) if min_size is None else int(min_size)
    taglia_min = max(1, taglia_min)
    modo_min = str(_param("CLUSTERING_LEIDEN_MIN_MODE", "isolati")) if min_mode is None else str(min_mode)
    if gamma is None:
        gamma_par = float(_param("CLUSTERING_LEIDEN_GAMMA", 0.14))
        gamma = float(gamma_par) if gamma_par > 0 else None
    target = min(int(max_comunita), max(2, int(round(n / perc))))
    target = max(1, min(target, n // 2))
    if k_fisso > 0 and modo_k == "bisection":
        # K chiesto in comunita' di Leiden: la gamma non e' piu' un valore fisso ma il mezzo per
        # arrivarci (bisezione identica a quella del target automatico).
        target = max(1, min(int(k_fisso), n))
        gamma = None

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
        gamma_usata = float(gamma)
    else:
        # CPM: gamma ha le unita' del peso (coseno, 0..1), non un numero puro come in RB.
        lo, hi = 1e-4, 1.0
        migliore = _part(0.05, 2)
        gamma_migliore = 0.05
        for _ in range(14):
            k_ = len(migliore)
            if k_ == target or hi / lo < 1.02:
                break
            medio = math.sqrt(lo * hi)
            cand = _part(medio, 2)
            kc = len(cand)
            if abs(kc - target) < abs(k_ - target):
                migliore, gamma_migliore = cand, medio
            if kc == target:
                migliore, gamma_migliore = cand, medio
                break
            if kc < target:
                lo = medio
            else:
                hi = medio
        comunita = [list(c) for c in _part(gamma_migliore, -1)]
        gamma_usata = float(gamma_migliore)

    comunita.sort(key=lambda c: (-len(c), c[0]))
    if taglia_min > 1:
        comunita = _rispetta_min_size(comunita, A, taglia_min, modo_min)
    if k_fisso > 0 and modo_k != "bisection":
        comunita = _fondi_fino_a_k(comunita, A, int(k_fisso))
    _debug_cluster(
        "leiden-cpm",
        semi=n,
        target=target,
        comunita=[len(c) for c in comunita],
        gamma=round(float(gamma_usata), 4),
        seed=seme,
        k=k_fisso,
        k_modo=modo_k,
        min_size=taglia_min,
        min_mode=modo_min,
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


def regola_stadio_a(verd: int, struttura_ok: bool, hit_top: int, w_graph: float,
                    *, min_vicini_top12: int = 4) -> tuple[bool, bool, float]:
    """Lo Stadio A corretto (ticket 50) in una riga: `(ammesso, direct, score)`.

    Distingue la VIOLAZIONE STRUTTURALE (mai assorbibile) dal TAG TMDB MANCANTE:
      · `struttura_ok` False -> violazione (medium, `anime`, `forbid_genres`/`forbid_keywords`);
      · `verd == 1` (il titolo conferma il nome) + un legame nel grafo -> assorbito come prima,
        ri-camminando la riga col seme in piu' (`direct=True`);
      · `verd <= 0` (tag mancante: *Overlord* senza la keyword `isekai`) MA struttura ok e
        almeno `min_vicini_top12` vicini diretti in `W_aff` fra i primi 12 titoli della riga ->
        assorbito SOLO in `semi_membri` (`direct=False`): copertura, 0 intrusi nei titoli serviti.
    """
    if not struttura_ok:
        return False, False, 0.0
    if int(verd) == 1:
        if w_graph <= 0.0 and int(hit_top) <= 0:
            return False, False, 0.0
        return True, True, 100.0 + float(w_graph) + 0.5 * float(hit_top)
    if int(hit_top) < int(min_vicini_top12):
        return False, False, 0.0
    return True, False, float(w_graph) + float(hit_top)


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
    tema: Sequence[tuple[str, int, int, float]] | None = None,
    dirs_arr: np.ndarray | None = None,
    comps_map: Mapping[int, Sequence[int]] | None = None,
    titoli_rows: Sequence[int] | None = None,
    qualificatore: str | None = None,
    generi_arr: np.ndarray | None = None,
) -> tuple[dict[str, Any], str]:
    """Costruisce il dizionario di evidenza per le regole di naming del cluster.

    `tema` — se il chiamante lo passa, e' IL tema della riga gia' calcolato da `tema_riga` sui semi
    nel loro medium E sui titoli serviti. E' cosi' che il nome non puo' piu' riferirsi a keyword che
    i titoli della riga non hanno (ticket 07): la riga non lo ricalcola, lo riceve.

    `dirs_arr` / `comps_map` / `titoli_rows` — LA PROVA STRUTTURALE (ticket 21). `dirs_arr` e' l'array
    `DIR` dei metadati (id TMDB del primo regista per riga), `comps_map` e' `canon.studi()`
    (riga -> case di produzione) e `titoli_rows` sono le righe dei titoli di testa, allineate a
    `titoli_kws`. Con queste tre, `voce_strutturale()` puo' dire se un regista o uno studio della
    voce compaiono davvero nei SEMI (la struttura della riga) e nella TESTA (quello che l'utente
    vede). Senza, l'evidenza e' quella di prima e il canale strutturale resta spento.
    """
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
    # LA PROVA STRUTTURALE (ticket 21): regista per membro e studio per membro, piu' gli stessi
    # due fatti per i titoli di TESTA (allineati a `titoli_kws`, che resta l'elenco delle keyword).
    if dirs_arr is not None:
        ev["member_dirs"] = [int(dirs_arr[r]) for r in m_rows]
    if comps_map is not None:
        ev["member_comps"] = [tuple(int(c) for c in (comps_map.get(int(r)) or ())) for r in m_rows]
    if titoli_rows is not None and (dirs_arr is not None or comps_map is not None):
        ev["testa_dirs"] = [
            int(dirs_arr[int(r)]) if dirs_arr is not None and 0 <= int(r) < len(dirs_arr) else 0
            for r in titoli_rows
        ]
        ev["testa_comps"] = [
            tuple(int(c) for c in (comps_map.get(int(r)) or ())) if comps_map is not None else ()
            for r in titoli_rows
        ]
    # IL PREDICATO A FIRMA (ticket 31): i generi TMDB (bitmask) e il flag adulto della TESTA,
    # allineati a `titoli_kws`. Senza `generi_arr` (test, chiamate senza canone) le clausole di
    # genere restano ignote e il predicato si comporta come prima.
    if titoli_rows is not None and generi_arr is not None:
        ev["testa_generi"] = [
            int(generi_arr[int(r)]) if 0 <= int(r) < len(generi_arr) else 0
            for r in titoli_rows
        ]
    if titoli_rows is not None and adult_flags is not None:
        ev["testa_adulto"] = [
            bool(adult_flags[int(r)]) if 0 <= int(r) < len(adult_flags) else False
            for r in titoli_rows
        ]
    if titoli_rows is not None and anime_flags is not None:
        ev["testa_anime"] = [
            bool(anime_flags[int(r)]) if 0 <= int(r) < len(anime_flags) else False
            for r in titoli_rows
        ]
    if titoli_rows is not None and extra_info:
        ev["testa_lingue"] = [
            extra_info.get(engine_keys[int(r)], {}).get("orig_lang")
            if 0 <= int(r) < len(engine_keys) else None
            for r in titoli_rows
        ]
        ev["testa_paesi"] = [
            extra_info.get(engine_keys[int(r)], {}).get("orig_country")
            if 0 <= int(r) < len(engine_keys) else None
            for r in titoli_rows
        ]
    # IL TEMA: la prova su cui si forma il nome, calcolata da `tema_riga` — la stessa funzione che
    # governa il veto sulle coppie (ticket 07). Se il chiamante l'ha gia' calcolato sui titoli
    # serviti, si usa quello: ricalcolarlo qui sui soli semi riaprirebbe la strada a un nome che i
    # titoli non confermano.
    if tema is not None:
        ev["tema"] = tuple(tema)
    else:
        ev["tema"] = (tema_riga(m_rows, X_kw, kw_names) if X_kw is not None else ())
    # IL QUALIFICATORE STRUTTURALE (ticket 26): «anni '90», «cupi» — il nome del padre diventa
    # «Concetto · qualificatore». E' un fatto su ANNO/tono, verificato dal cancello unico.
    if qualificatore:
        ev["qualificatore"] = str(qualificatore)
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


def _tema_con_gruppo(con_tema: np.ndarray | None, iso: int, gruppo: Sequence[int]) -> bool:
    """Il seme isolato condivide un tema (keyword rara) con ALMENO un membro del gruppo?

    E' la condizione che il ticket 02 estende alle regole che agganciano gli isolati (ibrido,
    lucchetto freddi, soccorso di catalogo): prima bastava la similarita' media, e un titolo
    senza niente in comune entrava in una riga solo perche' il grafo lo avvicinava. Senza la
    matrice (`con_tema is None`, catalogo assente o regola spenta) la guardia non esiste e il
    comportamento e' quello di prima: la funzione non deve mai essere piu' severa del parametro.
    """
    if con_tema is None or not gruppo:
        return True
    return bool(np.any(con_tema[iso, np.asarray(list(gruppo), dtype=np.int64)]))


def _maschera_nominabili(kw_names: Sequence[str]) -> np.ndarray:
    """Maschera booleana (una voce per colonna keyword): la keyword SA NOMINARE una riga?

    Nominabile = ha un'etichetta in `ETICHETTE_KW` e non e' una `STRUCTURAL_KEYWORD` (ticket 07).
    E' il criterio di AMMISSIONE del tema, al posto della soglia di idf: la spazzatura strutturale
    (`aftercreditsstinger`, `sequel`, `based on novel or book`) non e' nominabile, quindi non puo'
    formare un cluster, e `anime`/`based on manga`/`magic` — che con idf 2,97-4,3 restavano fuori —
    adesso ci entrano. Sul profilo reale erano i film a pagarla: 7 righe prima, 4 dopo il giro 1.

    La cache tiene un RIFERIMENTO alla lista dei nomi: `id()` da solo non basta (ticket 12).
    """
    global _NOMINABILI_CACHE
    if _NOMINABILI_CACHE is not None and _NOMINABILI_CACHE[0] is kw_names:
        return _NOMINABILI_CACHE[1]
    m = np.asarray([(str(k) in ETICHETTE_KW and str(k) not in STRUCTURAL_KEYWORDS) for k in kw_names],
                   dtype=bool)
    _NOMINABILI_CACHE = (kw_names, m)
    return m


def tema_riga(
    m_rows: Sequence[int],
    X_kw: sp.spmatrix | None,
    kw_names: Sequence[str],
    titoli_rows: Sequence[int] | None = None,
    min_seed_hits: int | None = None,
) -> tuple[tuple[str, int, int, float], ...]:
    """IL TEMA DI UNA RIGA — una definizione, una funzione, un posto (ticket 07).

    Prima «tema» voleva dire tre cose diverse, calcolate in tre punti diversi: il veto nel
    clustering (keyword condivisa con idf >= 5), il nome (tema dell'INTERO cluster, anche dei
    membri dell'altro medium) e la guardia («uno qualunque dei temi in 3 dei primi 5»). Ne
    uscivano i tre difetti misurati dalla review: `aftercreditsstinger` che formava cluster e
    `anime`/`based on manga`/`magic` che non potevano formarlo; una riga di sole serie chiamata
    «Internet» per colpa dei due film del cluster; il 96,5% della guardia che diventa 76,2%
    quando si pretende il tema che DA' il nome.

    Qui:
      1. candidate = keyword condivise da >= `max(2, ceil(n_semi/2))` semi della riga E, se
         `titoli_rows` e' dato, presenti in ALMENO UNO dei primi `RIGA_TESTA_N` titoli serviti;
      2. ammissione: la keyword ha un'etichetta in `ETICHETTE_KW` (`_maschera_nominabili`). Non
         e' la soglia di idf a decidere CHI entra: e' la mappa. Un token che non sa nominare una
         riga non ha titolo per formarne una;
      3. ordine, e quindi tema principale: piu' semi la portano, poi rarita' (idf piu' alto =
         piu' specifico; le keyword sopra `CLUSTERING_TEMA_IDF_MIN` battono quelle sotto), poi
         la parola — ordine totale, deterministico.

    Il tema si calcola sui SEMI della riga NEL SUO MEDIUM (la separazione per medium la fa
    `clusters()`), e — quando i titoli ci sono — deve anche vedersi in testa: il nome di una riga
    non puo' essere una keyword che i titoli serviti non hanno.

    `min_seed_hits` (ticket 17) esiste per le righe a UN seme. Con `need = max(2, ceil(n/2))` un
    solo seme non poteva avere un tema per costruzione, e il nome cadeva sul fallback: regressione
    misurata contro HEAD («Anime shonen» -> «Altri come Dragon Ball DAIMA», «Horror soprannaturale»
    -> «Altri come Gremlins»), e sul profilo reale spariva *Neo-noir* (lo porta solo *Leon*). Con
    `min_seed_hits=1` il candidato e' il concetto del seme (keyword in mappa, non di formato,
    ordinata per specificita' = idf) e la conferma vera la fa la guardia sulla testa (>= 3 dei
    primi 5 titoli serviti): se il concetto non e' confermato, la riga resta una mini-riga.

    Returns:
        Tuple di `(keyword, quanti semi la portano, colonna, idf)`: il primo elemento e' il tema
        principale. Vuota quando la riga non ha un tema (caso A) o il catalogo non c'e'.
    """
    if X_kw is None or len(m_rows) == 0 or not kw_names:
        return ()
    nominabili = _maschera_nominabili(kw_names)
    if not nominabili.any():
        return ()
    # Si legge UNA RIGA SPARSA ALLA VOLTA, senza `getrow` (che alloca un oggetto per riga) e senza
    # `X[rows][:, maschera]` (che con 16.856 colonne costa quanto una conversione CSR->CSC: era
    # il motivo per cui `POST /scaffali` passava da 3,0 a 4,9 s). Il conteggio e' un vettore di
    # interi lungo quanto il vocabolario: 17 KB, azzerato a ogni riga.
    n_col = int(X_kw.shape[1])
    conteggi = np.zeros(n_col, dtype=np.int32)
    indptr, indices = X_kw.indptr, X_kw.indices
    for r in m_rows:
        rr = int(r)
        if 0 <= rr < X_kw.shape[0]:
            np.add.at(conteggi, indices[indptr[rr]:indptr[rr + 1]], 1)
    conteggi *= nominabili
    need = max(2, int(np.ceil(len(m_rows) / 2.0)))
    if min_seed_hits is not None:
        need = min(need, max(1, int(min_seed_hits)))
    sel = np.flatnonzero(conteggi >= need)
    if sel.size == 0:
        return ()
    idf = _idf_keywords(X_kw)
    soglia_idf = float(_param("CLUSTERING_TEMA_IDF_MIN", 5.0))
    if titoli_rows is not None:
        # Il tema deve vedersi nei primi titoli serviti (`[]` = nessun titolo servito, quindi
        # nessun tema: e' il caso della riga che non ha prodotto titoli)`: una keyword che i titoli non hanno non
        # puo' nominare la riga (era il nome «Internet» su 5 serie che non portavano `internet`).
        testa = np.zeros(n_col, dtype=bool)
        for r in list(titoli_rows)[: int(_param("RIGA_TESTA_N", 5))]:
            rr = int(r)
            if 0 <= rr < X_kw.shape[0]:
                testa[indices[indptr[rr]:indptr[rr + 1]]] = True
        sel = sel[testa[sel]]
        if sel.size == 0:
            return ()
    candidati = [
        (str(kw_names[int(c)]), int(conteggi[int(c)]), int(c), float(idf[int(c)]))
        for c in sel
    ]
    # Le righe a UN seme vogliono prima il CONCETTO di contenuto, poi la specificita': con le
    # keyword di formato in gara `anime` (idf 2,97, presente in tutto) vinceva sempre e il nome
    # cadeva su «Anime» invece che su «Dark fantasy» (ticket 16).
    candidati.sort(key=lambda t: (
        -t[1],
        -int(t[0] not in ROLE_FORMATO),
        -int(t[3] >= soglia_idf),
        -t[3],
        t[0],
    ))
    return tuple(candidati)


def _riordina_per_tema(
    recs: list[dict[str, Any]],
    tema: Sequence[tuple[str, int, int, float]],
    X_kw: sp.spmatrix | None,
    row_of: Mapping[str, int] | None,
    rapporto: float | None = None,
) -> list[dict[str, Any]]:
    """La camminata serve il tema: i titoli che lo portano salgono, ma non troppo (ticket 03).

    Non e' un filtro (i titoli fuori tema restano, in coda) e non e' una seconda camminata:
    costa O(cap) letture di riga sparse. Un titolo col tema supera uno senza tema solo se il suo
    punteggio di PPR e' almeno `RIGA_TEMA_RAPPORTO` volte quello dell'altro (default 0,6): un
    titolo senza tema molto piu' forte resta davanti, ed e' voluto — il tema ordina, non decide.

    L'ordine e' totale e deterministico: a parita' di punteggio adjusted vince la posizione di
    partenza, quindi due run danno la stessa lista.
    """
    if not recs or not tema or X_kw is None:
        return recs
    ratio = float(getattr(_P, "RIGA_TEMA_RAPPORTO", 0.6) if rapporto is None else rapporto)
    if ratio <= 0.0 or ratio > 1.0:
        return recs
    maschera = np.zeros(int(X_kw.shape[1]), dtype=bool)
    maschera[np.asarray([t[2] for t in tema], dtype=np.int64)] = True
    indptr, indices = X_kw.indptr, X_kw.indices
    chiavi: list[tuple[float, int]] = []
    for pos, r in enumerate(recs):
        punteggio = float(r.get("punteggio", 0.0) or 0.0)
        idx = None
        chiave_t = r.get("key")
        if punteggio > 0.0 and chiave_t is not None and row_of is not None:
            idx = row_of.get(str(chiave_t))
        colpito = False
        if idx is not None and 0 <= idx < X_kw.shape[0]:
            rr = int(idx)
            colpito = bool(maschera[indices[indptr[rr]:indptr[rr + 1]]].any())
        chiavi.append((-(punteggio / ratio) if colpito else -punteggio, pos))
    ordine = [i for _c, i in sorted(chiavi)]
    return [recs[i] for i in ordine]


def _idf_keywords(X_kw: sp.spmatrix) -> np.ndarray:
    """IDF di ogni colonna keyword, calcolato sul CANONE INTERO (cache di processo).

    Perche' non sull'insieme dei semi correnti: `CLUSTERING_TEMA_IDF_MIN` — che dal ticket 07
    ordina i temi di una riga, non li ammette piu' — deve voler dire la stessa cosa in ogni riga
    del banco e nella misura `.scratch/tema-prima/01-copertura.py`. Sui soli semi di una chiamata
    l'IDF cambierebbe con il profilo, e la stessa keyword sarebbe «specifica» per uno e «generica»
    per un altro.
    """
    global _IDF_KW_CACHE
    if _IDF_KW_CACHE is not None and _IDF_KW_CACHE[0] is X_kw:
        return _IDF_KW_CACHE[1]
    N = int(X_kw.shape[0])
    df = np.diff(sp.csc_matrix(X_kw > 0).indptr)
    idf = np.log(N / np.maximum(df.astype(np.float64), 1.0))
    _IDF_KW_CACHE = (X_kw, idf)
    return idf


def _matrice_keyword_condivise(
    X_kw: sp.spmatrix, maschera: np.ndarray | None = None
) -> np.ndarray:
    """Matrice booleana (n, n): i due semi condividono ALMENO una keyword del sottoinsieme dato.

    `maschera=None` significa "qualunque keyword"; altrimenti conta solo la colonna con maschera
    vera (le keyword rare, cioe' il TEMA). Un prodotto sparso, nessun doppio ciclo: su 476 semi il
    confronto a coppie costava O(n^2) intersezioni di insiemi, qui costa O(nnz).

    LA MASCHERA SI APPLICA SUGLI INDICI, NON SULLE COLONNE. `B[:, maschera]` con 16.856 colonne
    rare costringe scipy a convertire la matrice in CSC: su un profilo da 180 semi erano ~1,5 s per
    chiamata (la misura del ticket 03 l'ha visto: `POST /scaffali` raddoppiato, p90 12 s). Qui si
    azzerano i valori delle colonne escluse, restando in CSR: O(nnz).
    """
    n = int(X_kw.shape[0])
    valori = np.ones(X_kw.nnz, dtype=np.float64)
    if maschera is not None:
        if not bool(np.asarray(maschera).any()):
            return np.zeros((n, n), dtype=bool)
        valori = np.asarray(maschera)[X_kw.indices].astype(np.float64)
    B = sp.csr_matrix((valori, X_kw.indices.copy(), X_kw.indptr.copy()), shape=X_kw.shape)
    B.eliminate_zeros()
    C = (B @ B.T).tocsr()
    # SEMPRE DENSA (ticket 12). `n` e' il numero di semi di UNA chiamata (<= 500, il tetto e'
    # `MAX_SCAFFALI_SERVITI` moltiplicato per i candidati), quindi 500x500 bool = 250 KB: il
    # ritorno a due tipi (densa sotto 2000 semi, sparsa sopra) costringeva il chiamante a
    # ri-densificare comunque la stessa matrice.
    return C.toarray() > 0.0


def _prova_catalogo_moltiplicatore(
    S: np.ndarray,
    X_kw: sp.spmatrix,
    W_sub: sp.spmatrix,
    scala: float,
    tema: bool = True,
) -> tuple[np.ndarray, np.ndarray]:
    """Il grafo dice QUANTO due semi sono legati; il catalogo dice SE lo sono.

    Due regole, in ordine:
    1. **moltiplicatore** (dal 12/12): se due semi non condividono NESSUNA keyword, l'unica prova
       del legame e' l'arco, e `S[i, j]` viene pesato con `min(1, w / scala)`;
    2. **tema** (`RIGHE_DA_TEMA`, ticket 02 -> 07): se due semi non condividono NESSUNA keyword
       NOMINABILE (una keyword con un'etichetta in `ETICHETTE_KW`, vedi `_maschera_nominabili`), la
       coppia viene AZZERATA. Non e' un moltiplicatore: e' la condizione perche' la riga esista.
       E' la stessa definizione di tema che poi nomina la riga e che la guardia verifica — prima
       erano tre definizioni diverse, ed e' il difetto che il ticket 07 chiude.

    Il moltiplicatore resta perche' agisce su un'altra cosa: la FORZA del legame fra titoli che
    comunque si somigliano. Il tema agisce sul DIRITTO della coppia a stare insieme.

    Returns:
        (S pesata e azzerata, matrice `con_tema` dei semi che condividono un tema).
        La matrice serve a valle: ibrido, lucchetto freddi e soccorso di catalogo devono agganciare
        un isolato solo a un cluster con cui condivide un tema.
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

    if not tema:
        # spento: nessun veto. Il DIRITTO AL NOME resta (lo decide il naming), la topologia torna
        # a essere quella del solo grafo + moltiplicatore (ticket 09).
        return out, np.ones((n, n), dtype=bool)

    _glob = _carica_tfidf_keywords()
    if _glob is None:
        return out, np.ones((n, n), dtype=bool)
    maschera = _maschera_nominabili(_glob[0])[: int(X_kw.shape[1])]
    con_tema = _matrice_keyword_condivise(X_kw, maschera)
    azzerate = int(np.triu(~con_tema, k=1).sum())
    out[~con_tema] = 0.0
    _debug_cluster("tema", coppie_azzerate=azzerate,
                   keyword_nominabili=int(np.asarray(maschera).sum()))
    return out, con_tema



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

    # IL GRAFO DICE *QUANTO*, IL CATALOGO DICE *SE*.
    # Due regole nello stesso posto, una dentro l'altra:
    #   · MOLTIPLICATORE (`CLUSTERING_PROVA_CATALOGO`): se due semi NON condividono nessuna keyword,
    #     la similarita' viene pesata con la forza dell'arco, `min(1, w / CLUSTERING_PROVA_GRAFO_MIN)`.
    #   · TEMA (`RIGHE_DA_TEMA`, default acceso): se due semi NON condividono nessuna keyword
    #     NOMINABILE — una keyword che ha un'etichetta in `ETICHETTE_KW`, cioe' la stessa
    #     definizione che poi da' il nome alla riga (ticket 07) — la coppia viene azzerata.
    #   · GATE DEL SOLO CLUSTERING (`CLUSTERING_TEMA_GATE`, ticket 60): spegne il veto precedente
    #     SENZA toccare `RIGHE_DA_TEMA`, cioe' senza toccare guardia e nomina a valle.
    con_tema: np.ndarray | None = None
    _tema_on = righe_da_tema() and bool(_param("CLUSTERING_TEMA_GATE", True))
    if bool(_param("CLUSTERING_PROVA_CATALOGO", True)) or _tema_on:
        _car_p = _carica_tfidf_keywords()
        if _car_p is not None:
            _nm, _Xp = _car_p
            S, con_tema = _prova_catalogo_moltiplicatore(
                S, _Xp[righe_arr], W_aff[righe_arr][:, righe_arr],
                float(_param("CLUSTERING_PROVA_GRAFO_MIN", 1.0)),
                tema=_tema_on,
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
        # Leiden assegna OGNI nodo a una comunita': nessun seme esce dalla partizione. Una comunita'
        # di UN seme pero' non e' un cluster: e' un seme ISOLATO. Va nel canale degli isolati
        # (`isolated`), perche' e' li' che agiscono le regole di aggancio (ibrido, lucchetto freddi,
        # soccorso di catalogo) e il paracadute delle mini-righe dei profili corti. Senza questa
        # separazione, sotto Leiden quelle regole non giravano MAI (`isolated` era sempre vuoto per
        # costruzione): misurato sul caso sintetico di `test_miniriga_watched_scatta_sotto_il_floor`,
        # dove un seme `watched` a 3 semi totali riceveva una riga da UN seme invece del paracadute.
        _comunita = cluster_leiden_cpm(S)
        valid = [c for c in _comunita if len(c) >= 2]
        isolated = [int(c[0]) for c in _comunita if len(c) == 1]
        _debug_cluster("partizionatore", tipo="leiden-cpm", comunita=[len(c) for c in valid],
                       isolati=len(isolated))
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
                    if not _tema_con_gruppo(con_tema, iso, grp):
                        continue          # nessun tema in comune: il soccorso non e' un permesso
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
                        if not _tema_con_gruppo(con_tema, _iso, _g):
                            continue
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
                    if not _tema_con_gruppo(con_tema, iso, grp):
                        continue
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

            catalog_id = _catalog_id_stabile((engine.keys[righe_arr[idx]] for idx in m_indices), m_type)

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
                seme_forte=int(top_tmdb_id),
                # Con età ignote (NaN) `min` restituirebbe NaN: si prende la più vecchia nota.
                min_eta=min((float(eta_arr[idx]) for idx in m_indices if not math.isnan(float(eta_arr[idx]))), default=float("inf")),
                matched_entry=matched_side,
                seeds_indices=m_indices,
                dom_coll=dom_coll,
                solo_watchlist=solo_wl_med,
                # IL TEMA DELLA RIGA SERMITA (non del cluster grezzo): i semi sono già separati per
                # medium e senza quelli esclusi dalla tassonomia, quindi il tema è quello che
                # l'utente vedrebbe davvero.
                tema=(
                    tema_riga(
                        np.asarray([righe_arr[idx] for idx in m_indices], dtype=np.int64),
                        X_kw,
                        kw_names,
                    )
                    if X_kw is not None else ()
                ),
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
        cat_id = _catalog_id_stabile((chiavi[idx] for idx in capped_seeds), m_med)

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
            seme_forte=int(top_tid),
            min_eta=min(eta_arr[idx] for idx in capped_seeds),
            matched_entry=sh_list[0].matched_entry,
            seeds_indices=capped_seeds,
            dom_coll=sh_list[0].dom_coll,
            tema=next((s.tema for s in sh_list if s.tema), ()),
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


def _fonde_due_righe(
    sa: "Shelf",
    sb: "Shelf",
    semi_u: Sequence[int],
    titoli_nuovi: list[dict[str, Any]],
    *,
    engine: Engine,
    titles: Any,
    righe_arr: np.ndarray,
    kw_names: Sequence[str],
    X_kw: sp.spmatrix | None,
    coll_arr: Any,
    lunghezza_riga: int,
    nomi_gia_usati: set[str],
    dirs_arr: Any = None,
    comps_map: Mapping[int, Sequence[int]] | None = None,
    generi_arr: Any = None,
    adulti: Any = None,
) -> bool:
    """La fusione per impronta di DUE righe, con il nome ricalcolato sui titoli nuovi (ticket 15).

    Prima questa operazione riscriveva `titoli` e `size` e lasciava `tema`, `nome`, `_conferme` e
    `semi_membri` a parlare della riga di prima: 2 righe su 720 avevano un nome che nessun titolo
    servito portava («Apocalisse zombie · Suspense» su cinque anime), 51/510 un nome sotto 3/5 nella
    testa, 80/720 un `semi_membri` che nel popup non era piu' l'insieme dei semi della riga.

    Ritorna True se la fusione e' avvenuta (e `sa` e' la riga risultante), False se la riga fusa
    non avrebbe un nome confermato: in quel caso nessuna delle due viene toccata.
    """
    # una riga-saga e' un fatto (collezione TMDB): fonderla vuol dire smentirlo
    if (sa.nome_fonte == "saga" or sb.nome_fonte == "saga"
            or getattr(sa, "dom_coll", None) or getattr(sb, "dom_coll", None)):
        return False
    if getattr(sa, "is_miniriga", False) or getattr(sb, "is_miniriga", False):
        return False
    _tema_a = {str(t[0]) for t in (sa.tema or ())}
    _tema_b = {str(t[0]) for t in (sb.tema or ())}
    if _tema_a and _tema_b and not (_tema_a & _tema_b):
        return False        # temi disgiunti: non sono la stessa riga
    _semi_rows_u = [int(righe_arr[_s]) for _s in semi_u if 0 <= _s < len(righe_arr)]
    _n_testa = int(_param("RIGA_TESTA_N", 5))
    _rows_u: list[int] = []
    for _t in titoli_nuovi[:_n_testa]:
        _r = engine.row_of.get(str((_t or {}).get("key") or ""))
        if _r is not None:
            _rows_u.append(int(_r))
    _tema_u = tema_riga(
        _semi_rows_u, X_kw, kw_names, titoli_rows=_rows_u,
        min_seed_hits=(1 if len(semi_u) == 1 else None),
    ) if X_kw is not None else ()
    if not _tema_u:
        return False        # senza tema la riga fusa non ha nome
    # le keyword della testa: servono sia alla maschera di conferma sia alla scelta del composto,
    # esattamente come nella nomina finale (senza, la fusione poteva produrre un nome che la testa
    # non conferma — la porta da cui sono passate le 2 righe a 0/5 del giro 2)
    _tit_kws = [
        _get_member_kws(int(_r), kw_names, X_kw) for _r in _rows_u
    ] if X_kw is not None else []
    # la testa conferma il nome che la riga fusa usera' — e il numero e' quello della STESSA
    # funzione che usano la guardia, il dump e l'audit (ticket 24): prima qui c'era una maschera
    # lasca sulle keyword del composto, senza il `min` delle parti e senza il canale del fatto.
    _kw_u = set(keyword_del_nome(_tema_u, _tit_kws))
    if not _kw_u and not (dirs_arr is not None or comps_map):
        return False
    _righe_semi = [int(righe_arr[_s]) for _s in semi_u if 0 <= _s < len(righe_arr)]
    _an_arr_u = K.metadati().get("ANIME")
    _eng_keys_u = getattr(engine, "keys", None)
    _extra_u = _carica_tmdb_extra() if _eng_keys_u is not None else None
    _ev_u: dict[str, Any] = {
        "size": len(semi_u),
        "medium": sa.medium,
        "tema": _tema_u,
        "repr_seeds": list(getattr(sa, "semi_rappresentativi", []) or [])[:3],
        "solo_watchlist": bool(getattr(sa, "solo_watchlist", False)),
        "member_kws": [],
        "titoli_kws": _tit_kws,
        # LA PROVA STRUTTURALE VALE ANCHE DOPO LA FUSIONE (ticket 21): la riga fusa deve poter
        # essere nominata dal fatto come tutte le altre, altrimenti la fusione sarebbe una porta
        # da cui rientra un nome che nessun'altra riga puo' avere.
        "member_dirs": [int(dirs_arr[int(_r)]) if dirs_arr is not None else 0 for _r in _righe_semi],
        "member_comps": [tuple((comps_map or {}).get(int(_r), ())) for _r in _righe_semi],
        "testa_dirs": [int(dirs_arr[_r]) if dirs_arr is not None else 0 for _r in _rows_u],
        "testa_comps": [tuple((comps_map or {}).get(int(_r), ())) for _r in _rows_u],
    }
    if generi_arr is not None:
        _ev_u["testa_generi"] = [int(generi_arr[_r]) for _r in _rows_u]
    if adulti is not None:
        _ev_u["testa_adulto"] = [bool(adulti[_r]) for _r in _rows_u]
    if _an_arr_u is not None and _eng_keys_u is not None:
        _ev_u["testa_anime"] = [bool(_an_arr_u[_r]) if _r < len(_an_arr_u) else False for _r in _rows_u]
    if _extra_u and _eng_keys_u is not None:
        _ev_u["testa_lingue"] = [
            _extra_u.get(_eng_keys_u[int(_r)], {}).get("orig_lang")
            if 0 <= int(_r) < len(_eng_keys_u) else None for _r in _rows_u
        ]
        _ev_u["testa_paesi"] = [
            _extra_u.get(_eng_keys_u[int(_r)], {}).get("orig_country")
            if 0 <= int(_r) < len(_eng_keys_u) else None for _r in _rows_u
        ]
    # TICKET 43 — LO STRATO DELLA RIGA FUSA E' ANCHE ESSO LA DEFINIZIONE UNICA (testa servita):
    # senza, `_ev_u` non portava `anime_pct` e la nomina leggeva lo strato live mentre la testa
    # era anime (era la porta da cui uscivano i `broad` nudi: «Ecchi», «Psicologico», «Avventura»,
    # «Vita quotidiana» su series_anime nel banco del giro 11).
    if bool(getattr(_P, "STRATO_DA_TESTA", True)):
        _st_u, _an_u = strato_riga(sa.medium, _rows_u, _an_arr_u)
        sa.anime = bool(_an_u)
        sa._strato = _st_u
        _ev_u["anime_pct"] = 1.0 if _an_u else 0.0
    _nomi_noti = set(nomi_gia_usati) - {sa.nome, sb.nome}
    _diag_u: dict[str, object] = {}
    _nome_u, _fonte_u, _conf_nome_u, _entry_u = assegna_etichetta_cluster(
        _ev_u, nomi_gia_usati=_nomi_noti, diag=_diag_u
    )
    if _fonte_u not in FONTI_NOMINATE:
        return False        # fallback: la fusione non puo' produrre una riga senza nome
    # IL NOME FUSO SI VERIFICA SUL NOME FUSO (ticket 24): la nomina puo' aver scelto un'altra
    # parola (composto, voce tassonomica, fatto); il numero da pubblicare e' quello del nome che
    # la riga mostrera', non quello del tema da cui si e' partiti.
    _cn_u = conferme_del_nome(
        _nome_u,
        _tit_kws,
        [int(dirs_arr[_r]) if dirs_arr is not None else 0 for _r in _rows_u],
        [tuple((comps_map or {}).get(int(_r), ())) for _r in _rows_u],
        testa_generi=_ev_u.get("testa_generi"),
        testa_adulto=_ev_u.get("testa_adulto"),
        ammetti_animazione=(bool(getattr(sa, "anime", False))
                            or bool(getattr(sb, "anime", False)) or None),
        testa_anime=_ev_u.get("testa_anime"),
        testa_lingue=_ev_u.get("testa_lingue"),
        testa_paesi=_ev_u.get("testa_paesi"),
    )
    if not confermato(int(_cn_u.conferme), int(_cn_u.valutabili), int(_cn_u.ignoti)):
        return False        # la fusione non puo' invalidare il nome (ticket 15)
    sa.seeds_indices = list(semi_u)
    sa.titoli = titoli_nuovi
    sa._fuso_flag = True        # la testa e' nuova: la finestra 12 si ricontrolla (ticket 29)
    sa.tema = _tema_u
    sa.nome = _nome_u
    sa.nome_display = _nome_u
    sa.nome_fonte = _fonte_u
    sa.confidenza = round(float(_conf_nome_u), 3)
    sa.matched_entry = _entry_u.nome if _entry_u is not None else None
    sa._voce_strutturale = (
        str(_diag_u.get("voce")) if _diag_u.get("regola") == "struttura" else None
    )
    sa._conferme = int(_cn_u.conferme)
    # `semi_membri` e' quello che l'utente legge nel popup: senza questo aggiornamento restava la
    # lista dei semi di PRIMA della fusione (80 righe su 720).
    _visti_m: set[tuple[int, str]] = set()
    _membri_u: list[dict[str, Any]] = []
    for _sh_m in (sa, sb):
        for _m in (getattr(_sh_m, "semi_membri", None) or []):
            _k_m = (int(_m.get("tmdbId", 0)), str(_m.get("medium", "")))
            if _k_m in _visti_m:
                continue
            _visti_m.add(_k_m)
            _membri_u.append(_m)
    sa.semi_membri = _membri_u
    nomi_gia_usati.discard(sb.nome)
    nomi_gia_usati.add(_nome_u)
    sa.top20_keys = _top20_keys(sa.titoli)
    sa.top10_cands = set(sa.top20_keys[:10])
    sa.size = len(semi_u)
    return True


# ==============================================================================
# «QUESTI SEMI SONO UNA RIGA» (ticket 10 e 11 di `cura-e-api`)
# ==============================================================================
# Il motore non conosce cura, istantanea ne' agente: riceve semi e gruppi, restituisce righe. Un
# gruppo dichiarato e' una riga che il CHIAMANTE ha deciso (un id opaco, un nome, le sue chiavi);
# il motore ci mette quello che sa fare — la camminata, i titoli, il medium, il flag anime. Le
# righe dichiarate stanno SOPRA il budget `n` (che resta per quelle automatiche) e non
# attraversano il clustering: i loro semi escono dal pool automatico, altrimenti lo stesso seme
# farebbe due righe, una col nome dato e una no.


def _risolvi_semi(
    engine: Engine,
    semi: Sequence[Any],
) -> tuple[list[int], list[float], list[float], list[str], list[Any], list[str]]:
    """Traduce i semi della richiesta negli indici del canone, allineati posizione per posizione.

    Ritorna `(righe, eta_list, plays_list, chiavi, spec_validi, fuori_canone)`. Un seme che il
    canone non conosce non entra: finisce in `fuori_canone` con la sua chiave, perche' un
    conteggio senza il nome dice che il buco esiste ma non quale titolo lo ha aperto.

    UNA funzione per due chiamanti (righe automatiche e righe dichiarate): eta' e pesi dei semi
    devono nascere dallo stesso posto, altrimenti la stessa chiave peserebbe in due modi diversi
    a seconda di chi l'ha chiesta.
    """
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

    return righe, eta_list, plays_list, chiavi, spec_validi, fuori_canone


def _cap_riga(cap: int, cand_cap: int | None) -> tuple[int, int]:
    """I DUE cap di una riga, in un posto solo: `(lunghezza_riga, cap_candidati_camminata)`.

    Non sono la stessa cosa e prima erano la stessa variabile:
      · `lunghezza_riga` = quanti titoli ESCONO nella riga servita (non cresce mai: il cap
        anti-monopolio riordina, non allunga);
      · il cap della camminata = quanti candidati si chiedono, con il margine
        `DIVERSITA_CANDIDATI_EXTRA` quando i cap sono attivi — senza margine un titolo scartato
        lascia un buco e la riga esce corta.
    """
    lunghezza = int(cap if cand_cap is None else cand_cap)
    camminata = lunghezza
    if cap_saga_attivo() or cap_regista_attivo():
        camminata = lunghezza + int(getattr(_P, "DIVERSITA_CANDIDATI_EXTRA", 0))
    return lunghezza, camminata


def _semi_riga_da(
    indici: Sequence[int],
    chiavi: Sequence[str],
    spec_validi: Sequence[Any],
    seed_weights: np.ndarray,
    is_library_flags: Sequence[bool],
) -> list[dict[str, Any]]:
    """Il vettore di restart di una riga: i suoi semi con i pesi, cap watchlist compreso.

    Uno solo per le righe automatiche e per quelle dichiarate: una riga dichiarata semina con
    gli stessi pesi di una riga nata dal clustering, altrimenti lo stesso seme varrebbe due
    cose a seconda di chi l'ha nominata.
    """
    idx_list = list(indici)
    w_raw = [float(seed_weights[i]) for i in idx_list]
    lib_flags = [bool(is_library_flags[i]) for i in idx_list]
    w_capped = applica_cap_watchlist(w_raw, lib_flags)
    out: list[dict[str, Any]] = []
    for i, lib, w_eff in zip(idx_list, lib_flags, w_capped):
        spec = spec_validi[i] if i < len(spec_validi) else None
        voce = dict(spec) if isinstance(spec, dict) else {}
        voce["key"] = chiavi[i]
        if lib and voce.get("peso") is None:
            voce["peso"] = float(w_eff)
        out.append(voce)
    return out


def _medium_di_gruppo(chiavi: Sequence[str], indici: Sequence[int]) -> str:
    """Il medium di una riga dichiarata: quello dei SEMI che il chiamante le ha dato.

    Maggioranza, e a parita' `movie`. Il campo `medium` della richiesta resta il filtro delle
    righe automatiche: una riga dichiarata parla la lingua dei semi che la compongono (una
    raccolta di serie non diventa un catalogo di film perche' la richiesta era per i film).
    """
    if not indici:
        return "movie"
    n_tv = sum(1 for i in indici if str(chiavi[int(i)]).startswith("tv:"))
    return "series" if (n_tv * 2) > len(indici) else "movie"


def _righe_dichiarate(
    engine: Engine,
    gruppi: Sequence[Mapping[str, Any]],
    semi: Sequence[Any],
    *,
    tono: float = 0.0,
    complessita: float = 0.0,
    kids: bool = False,
    esclusi: Sequence[str] | None = None,
    cap: int = 60,
    cand_cap: int | None = None,
) -> tuple[list[Shelf], list[str]]:
    """Le righe che il chiamante ha dichiarato: id opaco, nome dato, semi suoi.

    Il motore mette i TITOLI (la camminata PPR, con gli stessi pesi e gli stessi cap di una riga
    automatica), il `medium` della riga e il flag `anime` dalla testa servita. Non passa dal
    clustering, non prende il nome dal motore, non attraversa la guardia sulla testa: nasce
    dichiarata. `catalog_id` = `yaca_<riga>_<medium>`, `nome_fonte` = "cura", `confidenza` =
    `None` (il client la accetta gia': `src/catalog/registry.js`).

    Un gruppo senza titoli si omette: uno scaffale senza titoli non si dichiara. Le chiavi del
    gruppo che il canone non conosce non spariscono in silenzio: tornano in `fuori_canone`.

    L'ordine dei titoli e' quello della camminata, con i cap anti-saga/anti-regista di sempre
    (`_diversifica_titoli`): qui non c'e' nessun riordino per tema, perche' il tema e' il motore
    che lo da' ai nomi e questo nome l'ha gia' dato il chiamante.
    """
    righe, eta_list, plays_list, chiavi, spec_validi, fuori_canone = _risolvi_semi(engine, semi)
    chiavi_dichiarate = {str(k) for g in gruppi for k in (g.get("semi") or ())}
    fuori_dichiarati = [k for k in fuori_canone if str(k) in chiavi_dichiarate]
    if not gruppi or not righe:
        return [], fuori_dichiarati

    righe_arr = np.asarray(righe, dtype=np.int64)
    plays_arr = np.asarray(plays_list, dtype=np.float32)
    seed_weights, is_library_flags = _calcola_pesi_base_semi(
        engine, righe_arr, chiavi, plays_arr, spec_validi
    )

    pos_di_chiave: dict[str, int] = {}
    for _i, _k in enumerate(chiavi):
        pos_di_chiave.setdefault(str(_k), _i)

    meta = K.metadati()
    titles = meta.get("TIT")
    years = meta.get("ANNO")
    anime_flags = meta.get("ANIME")
    coll = meta.get("COLL")

    # I piani: le posizioni in canone di ogni gruppo (nell'ordine dichiarato) e il suo medium.
    piani: list[dict[str, Any]] = []
    for g in gruppi:
        indici: list[int] = []
        for k in (g.get("semi") or ()):
            p = pos_di_chiave.get(str(k))
            if p is not None and p not in indici:
                indici.append(p)
        if not indici:
            continue            # nessun seme in canone: nessun titolo possibile, si omette
        piani.append({"riga": str(g.get("riga") or ""), "nome": str(g.get("nome") or ""),
                      "indici": indici, "medium": _medium_di_gruppo(chiavi, indici)})
    if not piani:
        return [], fuori_dichiarati

    # La camminata di profilo (`PROFILO_PESO`) entra nel punteggio delle righe automatiche: se
    # accesa, una riga dichiarata la riceve come tutte le altre (di default e' spenta, quindi non
    # costa nulla).
    r_profilo = None
    profilo_peso = float(_param("PROFILO_PESO", 0.0))
    if profilo_peso > 0.0:
        try:
            r_profilo = engine.diffusione(list(spec_validi))
        except Exception:
            r_profilo = None
    if r_profilo is None:
        profilo_peso = 0.0

    lunghezza_riga, cap_camminata = _cap_riga(cap, cand_cap)
    batch_semi = [
        _semi_riga_da(p["indici"], chiavi, spec_validi, seed_weights, is_library_flags)
        for p in piani
    ]
    # I semi del profilo non si raccomandano mai (come per le righe automatiche): un titolo del
    # chiamante non torna indietro tra i titoli suggeriti.
    tutti_esclusi = set(chiavi) | set(esclusi or [])

    def _anime_dei_semi(indici: Sequence[int]) -> bool:
        if anime_flags is None or not indici:
            return False
        n_a = sum(1 for i in indici
                  if righe[int(i)] < len(anime_flags) and bool(anime_flags[righe[int(i)]]))
        return (n_a / float(len(indici))) >= ANIME_SHELF_THRESHOLD

    recs_tutte = engine.raccomanda_multi(
        batch_semi,
        cap=cap_camminata,
        medium=[p["medium"] for p in piani],
        esclusi=tutti_esclusi,
        tono=tono,
        complessita=complessita,
        anime=[_anime_dei_semi(p["indici"]) for p in piani],
        kids=kids,
        base=r_profilo,
        base_peso=profilo_peso,
    )

    dichiarate: list[Shelf] = []
    for i, p in enumerate(piani):
        indici = list(p["indici"])
        med = str(p["medium"])
        recs = list((recs_tutte[i] if i < len(recs_tutte) else None) or [])
        righe_seed = [int(righe[j]) for j in indici]
        titoli = _diversifica_titoli(
            engine, recs, lunghezza_riga, titoli_testo=titles,
            coll_esente=_coll_esente(righe_seed, coll, lunghezza_riga),
        )
        if not titoli:
            # Uno scaffale senza titoli non si dichiara (stessa regola delle righe automatiche
            # svuotate dai filtri).
            continue

        membri: list[dict[str, Any]] = []
        rappresentativi: list[dict[str, Any]] = []
        for j in indici:
            _k = str(chiavi[j])
            _r = int(righe[j])
            _tmdb = int(_k.split(":", 1)[1]) if ":" in _k else _r
            # Il medium del SEME, non quello della riga: un gruppo puo' mescolare film e serie, e
            # il popup deve dire di ciascun seme cosa e'.
            _med_seme = "series" if _k.startswith("tv:") else "movie"
            voce = {
                "titolo": str(titles[_r]) if titles is not None and _r < len(titles) else _k,
                "anno": int(years[_r]) if years is not None and _r < len(years) else 0,
                "tmdbId": _tmdb,
                "medium": _med_seme,
            }
            membri.append(dict(voce))
            _eta = float(eta_list[j])
            rappresentativi.append({
                **voce, "plays": float(plays_list[j]),
                **({} if math.isnan(_eta) else {"eta_giorni": _eta}),
            })

        # Il `catalog_id` si compone di `riga` (id opaco del chiamante) e `medium`: stabile
        # finche' la riga esiste, anche se il chiamante cambia i suoi semi.
        _riga_id = str(p["riga"])
        sh = Shelf(
            catalog_id=f"yaca_{_riga_id}_{med}",
            nome=str(p["nome"]),
            nome_fonte="cura",
            confidenza=None,
            medium=med,
            semi_rappresentativi=rappresentativi[:3],
            semi_membri=membri,
            titoli=titoli,
            size=len(indici),
            seeds_indices=indici,
            min_eta=min((float(eta_list[j]) for j in indici
                         if not math.isnan(float(eta_list[j]))), default=float("inf")),
            solo_watchlist=all(bool(is_library_flags[j]) for j in indici),
        )
        sh.top20_keys = _top20_keys(titoli)
        sh.top10_cands = set(sh.top20_keys[:10])
        sh._core_seeds_indices = list(indici)
        # Lo strato e il flag anime dalla TESTA SERVIITA, come per ogni riga (`strato_riga`):
        # il client filtra gli scaffali anime su questo booleano.
        _testa = []
        for _t in titoli[: int(_param("RIGA_TESTA_N", 5))]:
            _rt = engine.row_of.get(str((_t or {}).get("key") or ""))
            if _rt is not None:
                _testa.append(int(_rt))
        _strato, _an = strato_riga(med, _testa, anime_flags)
        sh._strato = _strato
        sh.anime = bool(_an)
        dichiarate.append(sh)

    return dichiarate, fuori_dichiarati


def _assegna_titoli_esclusivi(
    dichiarate: Sequence[Shelf],
    automatiche: Sequence[Shelf],
    lunghezza_min: int,
) -> tuple[list[Shelf], list[Shelf]]:
    """L'assegnazione esclusiva dei titoli: un titolo sta in UNA riga sola (ticket 10, punto 6).

    Un solo giro per tutto il pool, con le righe dichiarate PRIME e nell'ordine dato: sono quelle
    che l'utente vedra' in cima e la cura le ha chieste per nome, quindi hanno la precedenza sui
    titoli. Una dichiarata a cui non resta nemmeno un titolo si omette; un'automatica a cui
    restano meno di `lunghezza_min` titoli si scarta — una riga mezza svuotata non e' un
    interesse. I titoli tolti non si rimpiazzano: meglio una riga corta che una riga rifatta con
    criteri diversi da quelli che l'hanno scelta.
    """
    prese: set[str] = set()
    out_d: list[Shelf] = []
    for sh in dichiarate:
        titoli = [t for t in (sh.titoli or []) if str((t or {}).get("key") or "") not in prese]
        if not titoli:
            continue
        for t in titoli:
            prese.add(str((t or {}).get("key") or ""))
        sh.titoli = titoli
        sh.top20_keys = _top20_keys(titoli)
        sh.top10_cands = set(sh.top20_keys[:10])
        out_d.append(sh)
    out_a: list[Shelf] = []
    for sh in automatiche:
        titoli = [t for t in (sh.titoli or []) if str((t or {}).get("key") or "") not in prese]
        if len(titoli) < int(lunghezza_min):
            continue
        sh.titoli = titoli
        sh.top20_keys = _top20_keys(titoli)
        sh.top10_cands = set(sh.top20_keys[:10])
        out_a.append(sh)
    return out_d, out_a


def _scaffali_automatici(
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
    modo_anime: bool = False,
) -> list[Shelf]:
    """LA FUNZIONE PURA DEL CLUSTERING: le righe che il motore sa trovare da solo.

    Estratta da `esegui_scaffali` (ticket 11) e chiamata da `scaffali` — con o senza gruppi
    dichiarati — cosi' la strada vecchia e quella nuova hanno UNA implementazione sola: senza
    `gruppi` questa funzione gira sugli stessi ingressi di sempre e restituisce lo stesso JSON,
    bit per bit.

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
    # DUE cose diverse, e prima erano la stessa: `lunghezza_riga` = quanti titoli ESCONO nella
    # riga servita; il cap della camminata = quanti candidati si chiedono (col margine
    # `DIVERSITA_CANDIDATI_EXTRA` quando i cap sono attivi). Vedi `_cap_riga`.
    lunghezza_riga, cand_cap = _cap_riga(cap, cand_cap)
    if not semi:
        return []

    # Risoluzione indici e metadati (la funzione condivisa con le righe dichiarate)
    righe, eta_list, plays_list, chiavi, spec_validi, fuori_canone = _risolvi_semi(engine, semi)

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

    def _anime_riga(sh: Shelf, parent_shelf: Shelf | None = None) -> bool:
        """TICKET 43 — `sh.anime` dalla TESTA SERVIITA (`tassonomia.strato_riga`), non dai semi.

        E' la definizione UNICA: la stessa che decide `largo_nudo`, il lift e il prefisso di
        formato. Prima `sh.anime` veniva riscritto dai semi (`_calcola_anime`) DOPO la nomina, e
        il dump dichiarava uno strato diverso da quello con cui il nome era stato scelto (4 broad
        nudi residui nel giro 10). Se i titoli non ci sono ancora (righe in costruzione) si
        ricade sull'evidenza dei semi, dichiarato.
        """
        if not bool(_param("STRATO_DA_TESTA", True)):
            return _calcola_anime(sh, parent_shelf)
        _rows_an: list[int] = []
        for _ta in (sh.titoli or [])[: int(_param("RIGA_TESTA_N", 5))]:
            _ra = engine.row_of.get(str((_ta or {}).get("key") or ""))
            if _ra is not None:
                _rows_an.append(int(_ra))
        if not _rows_an:
            return _calcola_anime(sh, parent_shelf)
        _strato_r, _an_r = strato_riga(sh.medium, _rows_an, anime_flags)
        sh._strato = _strato_r
        return bool(_an_r)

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
        # Un solo posto costruisce il vettore di restart (`_semi_riga_da`): lo usano anche le
        # righe dichiarate dal chiamante, cosi' lo stesso seme pesa uguale in tutta la risposta.
        return _semi_riga_da(indici, chiavi, spec_validi, seed_weights, is_library_flags)

    chosen: list[Shelf] = []
    covered_seeds: set[int] = set()
    _concetti_stima: dict[str, Any] = {}
    # La verifica «la testa conferma il tema» vale solo se un tema si puo' calcolare (catalogo
    # presente e `RIGHE_DA_TEMA` acceso). Si dichiara QUI perche' la verifica dopo la nomina gira
    # anche quando non c'e' nessun candidato ammissibile.
    _applica_testa = False
    # IL PARACADUTE DEI PROFILI FREDDI (ticket 27, punto 5): `RIGHE_PAVIMENTO` (i ripescaggi) e le
    # mini-righe restano solo per i profili con meno di `PARACADUTE_SEMI_SOTTO` semi. Sul profilo
    # caldo non esistono piu': con il cancello a 4/5 (ticket 25) lasciarli accesi vorrebbe dire
    # servire righe con nome < 4/5, cioe' disfare il cancello.
    _paracadute = len(chiavi) < int(_param("PARACADUTE_SEMI_SOTTO", 10))
    # Le MINI-RIGHE hanno un tetto diverso dal pavimento: spente sui profili con >= 40 semi
    # (`MINIRIGHE_SPENTE_SOPRA`, la regola del ticket 27 punto 5), accese sotto. Il RIPESCAGGIO
    # (`RIGHE_PAVIMENTO`) invece e' l'unico che puo' servire un nome < 4/5: resta solo ai profili
    # freddi (< 10 semi), perche' un cancello a 4/5 e un ripescaggio che lo scavalca non stanno
    # insieme.
    _mini_on = len(chiavi) < int(_param("MINIRIGHE_SPENTE_SOPRA", 40))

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
        # Quanti candidati nominati entrano nella camminata. NON si taglia sotto `2*n`: provato a
        # `n + 8` (ticket 07, perche' con il veto sulla mappa i cluster sono piu' numerosi e ogni
        # candidato costa una colonna di PPR), su `01_congruo` le righe servite scendevano da 10 a
        # 8. Fra un secondo e due righe in meno si scelgono le righe: il tempo si recupera altrove.
        K_tax = max(16, 2 * n)
        K_perche = max(8, n)
        # IL BUDGET DI COLONNE PPR E' UNO SOLO (ticket 26). La camminata batch costa
        # proporzionale al numero di colonne: i concetti si PAGANO, quindi quando sono accesi la
        # quota dei candidati-cluster scende (`CONCETTI_QUOTA_CANDIDATI`) per lasciare spazio ai
        # blueprint senza sfondare il tetto di 2,5 s per chiamata.
        if bool(_param("CONCETTI_RIGHE", True)) and righe_da_tema():
            _qc = float(_param("CONCETTI_QUOTA_CANDIDATI", 0.5))
            K_tax = max(12, int(round(K_tax * _qc)))
            K_perche = max(4, int(round(K_perche * _qc)))
        # REGOLA G3 (ticket 42): su un profilo caldo (>= PERCHE_VIETATO_SOPRA_SEMI semi) il
        # fallback «Altri come X» / «Perche' hai visto X» non entra nemmeno nel pool. Il gate vale
        # solo quando la nomina e' operativa (catalogo keyword presente): senza catalogo tutte le
        # righe hanno `perche_hai_visto` e spegnerle vorrebbe dire servire una home vuota.
        _g3_attivo = (len(chiavi) >= int(_param("PERCHE_VIETATO_SOPRA_SEMI", 15))
                      and _carica_tfidf_keywords() is not None)
        tax_cands = [s for s in eligible if s.nome_fonte in FONTI_NOMINATE][:K_tax]
        perche_cands = ([] if _g3_attivo
                        else [s for s in eligible if s.nome_fonte == "perche_hai_visto"][:K_perche])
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

        # IL FILTRO CHE NON COSTA (ticket 05, ma per una ragione di TEMPO). Una riga senza tema, o
        # con un tema che non ha una voce in mappa, non puo' essere servita: la guardia sulla testa
        # la scarterebbe comunque. Scartarla QUI, prima della camminata, evita di pagare una PPR
        # completa per righe che non vedremo mai: misurato sul banco, `POST /scaffali` passava da
        # 2,6 a 5,3 s proprio per quelle (fino a 16 righe-gia'-morte per chiamata).
        _kw_pre = _carica_tfidf_keywords()
        _tema_on = righe_da_tema()
        if _tema_on and _kw_pre is not None:
            _prima_del_filtro = len(eligible_cands)
            eligible_cands = [
                sh for sh in eligible_cands
                if len(sh.seeds_indices) < 2
                or sh.nome_fonte == "saga"
                # una riga dominata da una collezione TMDB e' una saga: il nome lo da' la regola
                # `saga` DOPO la camminata (prima non c'e' nessun titolo servito da guardare),
                # quindi qui non si puo' ancora sapere che avra' un nome. Scartarla qui e' il modo
                # in cui «Altri come Avatar» spariva dal profilo vero.
                or getattr(sh, "dom_coll", None)
                or (sh.tema and any(k in ETICHETTE_KW for k, _c, _col, _i in sh.tema))
            ]
            if len(eligible_cands) != _prima_del_filtro:
                _debug_cluster("filtro-tema-pre-camminata",
                               candidate=_prima_del_filtro, tenute=len(eligible_cands))

        # ==========================================================================================
        # I CONCETTI DEL PROFILO (ticket 26): i semi si PROIETTANO sui concetti, non si partizionano
        # ==========================================================================================
        # PERCHE' ESISTE. Il Correlation Clustering e' una PARTIZIONE DISGIUNTA: un seme alimenta un
        # solo cluster, e 62 semi producono 6-9 cluster. Il tetto di 9 righe sul profilo vero non
        # era il budget, era la partizione. Qui, per ogni CONCETTO (keyword con etichetta in mappa,
        # non di formato, che passa il gate del lift nel SUO strato) che copre >= 2 semi del profilo
        # (o 1 seme loved/liked con lift >= 6) e ha un bacino nel canone >= `CONCETTO_BACINO_MIN`
        # titoli, nasce un candidato (concetto, semi, strato). Lo stesso seme puo' alimentare due
        # concetti ortogonali: la PPR PROIETTATA sul concetto (dopo la camminata) garantisce che le
        # due righe escano disgiunte. Faccette per i concetti saturi (>= `FACCETTE_SEMI_MIN` semi,
        # bacino >= `FACCETTE_BACINO_MIN`): epoca e tono, qualificatori STRUTTURALI (ANNO, asse
        # tono), mai keyword di ambientazione.
        #
        # LO YIELD ESTIMATOR (prima di pagare la PPR): retention a un passo sui vicini top-100
        # (`sum w_sj * 1[j nel concetto] / sum w_sj`, media pesata sui semi), bacino nel canone,
        # Jaccard fra i semi dei candidati. Stima le righe attese e le scrive in `diagnostica`.
        if bool(_param("CONCETTI_RIGHE", True)) and _kw_pre is not None and _tema_on:
            try:
                from graph.tassonomia import (
                    QUALIFICATORI as _QUAL_C,
                    lift_eff_del_nome as _lift_eff,
                    stato_qualificatore as _stato_q,
                )
                _kwC = _kw_pre[0]
                _XC = _kw_pre[1]
                _n_seed = len(righe_arr)
                _c_indptr, _c_indices = _XC.indptr, _XC.indices
                _idfC = _idf_keywords(_XC)
                _med_seme = ["series" if str(chiavi[i]).startswith("tv:") else "movie"
                             for i in range(_n_seed)]
                _an_seme = [bool(anime_flags[int(righe_arr[i])])
                            if anime_flags is not None else False for i in range(_n_seed)]
                _strato_seme = [strato_di(_med_seme[i], 1.0 if _an_seme[i] else 0.0)
                                for i in range(_n_seed)]

                # 1. i concetti portati dai semi: (strato, colonna keyword) -> posizioni dei semi
                _gruppi_c: dict[tuple[str, int], list[int]] = {}
                for _i in range(_n_seed):
                    _r = int(righe_arr[_i])
                    for _c in _c_indices[_c_indptr[_r]:_c_indptr[_r + 1]].tolist():
                        _gruppi_c.setdefault((_strato_seme[_i], int(_c)), []).append(_i)

                # 2. bacino nel canone per medium (una volta per chiamata, cache di processo)
                _CONC = globals().setdefault("_CONCETTI_CPU_CACHE", {})
                def _conta_canone(med: str) -> np.ndarray:
                    _k = (id(_XC), med)
                    _got = _CONC.get(_k)
                    if _got is not None:
                        return _got
                    _tv = getattr(engine, "is_tv", None)
                    if _tv is None or len(_tv) != _XC.shape[0]:
                        _rows_m = np.arange(_XC.shape[0])
                    elif med == "series":
                        _rows_m = np.flatnonzero(np.asarray(_tv, dtype=bool))
                    else:
                        _rows_m = np.flatnonzero(~np.asarray(_tv, dtype=bool))
                    _arr = np.asarray((_XC[_rows_m] > 0).sum(axis=0)).ravel().astype(np.int32)
                    _CONC[_k] = _arr
                    return _arr

                # 3. retention a un passo (vicini top-100) per seme, calcolata una volta
                _Wc = W_aff if W_aff is not None else carica_matrice_affinita()
                _nbr_tot = np.ones(_n_seed, dtype=np.float64)
                _nbr_col: list[dict[int, float]] = []
                for _i in range(_n_seed):
                    _r = int(righe_arr[_i])
                    _lo, _hi = _Wc.indptr[_r], _Wc.indptr[_r + 1]
                    _vals = _Wc.data[_lo:_hi]
                    _tot = float(_vals.sum())
                    _nbr_tot[_i] = _tot if _tot > 1e-12 else 1.0
                    _d: dict[int, float] = {}
                    for _nb, _wv in zip(_Wc.indices[_lo:_hi].tolist(), _vals.tolist()):
                        _l2, _h2 = _c_indptr[_nb], _c_indptr[_nb + 1]
                        for _cc in _c_indices[_l2:_h2].tolist():
                            _d[int(_cc)] = _d.get(int(_cc), 0.0) + float(_wv)
                    _nbr_col.append(_d)

                def _retention(members: Sequence[int], col: int) -> float:
                    _num = _den = 0.0
                    for _m in members:
                        _w = float(seed_weights[_m])
                        _num += _w * (_nbr_col[_m].get(col, 0.0) / _nbr_tot[_m])
                        _den += _w
                    return (_num / _den) if _den > 1e-12 else 0.0

                def _pass_prob(ret: float, canon_n: int, n_m: int) -> float:
                    """Stima sigmoidea della probabilita' di superare il cancello con PPR proiettata."""
                    if canon_n < 25 or ret < 0.02:
                        return 0.0
                    _z = (ret - float(_param("MASSA_PPR_MIN", 0.08))) / 0.06
                    _pr = 1.0 / (1.0 + float(np.exp(-float(np.clip(_z, -8.0, 8.0)))))
                    _ps = min(1.0, (canon_n - 10) / 50.0)
                    _psd = 0.72 if n_m == 1 else min(1.0, 0.80 + 0.05 * n_m)
                    return float(np.clip(_pr * _ps * _psd, 0.0, 0.98))

                _bacino_min = int(_param("CONCETTO_BACINO_MIN", 25))
                _fac_semi = int(_param("FACCETTE_SEMI_MIN", 5))
                _fac_bac = int(_param("FACCETTE_BACINO_MIN", 120))
                _seme_solo_lift = float(_param("CONCETTO_SEME_SOLO_LIFT", 6.0))
                _anno_arr = years
                _tono_arr = getattr(engine, "tono", None)
                _bps: list[dict[str, Any]] = []
                for (_st, _c), _memb in sorted(_gruppi_c.items()):
                    if medium is not None:
                        _med_att = "series" if str(medium) in ("series", "tv") else "movie"
                        if not _st.startswith(_med_att):
                            continue
                    if not (0 <= _c < len(_kwC)):
                        continue
                    _kw = str(_kwC[_c])
                    _lab = ETICHETTE_KW.get(_kw)
                    if not _lab or _kw in ROLE_FORMATO:
                        continue
                    if not nome_ammesso_dal_lift(str(_lab), stratum=_st):
                        continue
                    _med_i = "series" if _st.startswith("series") else "movie"
                    _n_can = int(_conta_canone(_med_i)[_c])
                    if _n_can < _bacino_min:
                        continue
                    _memb_u = sorted(set(_memb))
                    if len(_memb_u) == 1:
                        _i0 = _memb_u[0]
                        if _tipo_forte(spec_validi[_i0]) is None:
                            continue
                        if (_lift_eff(str(_lab), _st) or 0.0) < _seme_solo_lift:
                            continue
                    _ret = _retention(_memb_u, _c)
                    _p = _pass_prob(_ret, _n_can, len(_memb_u))
                    if _p < 0.15:
                        continue
                    _wsum = float(sum(float(seed_weights[_m]) for _m in _memb_u))
                    # TICKET 29 (M5): UN CONCETTO `broad` NON ESCE NUDO. Se e' una categoria
                    # larga nello strato (prevalenza > 7%, o coerenza interna sotto il 30°
                    # percentile, o ruolo demografico — mappa del ticket 28), il blueprint nudo
                    # non nasce: restano solo le sue FACCETTE (qualificatore strutturale) e,
                    # dove il naming lo permette, il composto con un secondo concetto.
                    _nudo_vietato = bool(_param("BROAD_NON_NUDO", True)) and concetto_broad(_kw, _st)
                    if not _nudo_vietato:
                        _bps.append({
                            "id": f"{_st}:{_lab}", "stratum": _st, "med": _med_i, "col": _c,
                            "kw": _kw, "label": str(_lab), "members": _memb_u, "qual": None,
                            "ret": _ret, "p": _p, "w": _wsum,
                        })
                    # LE FACCETTE (ticket 26, punto 3): un concetto SATURO si specializza su un
                    # qualificatore strutturale disgiunto e verificabile (epoca o tono).
                    # TICKET 38.4 — NIENTE FACCETTE TEMPORALI sui concetti non storici: le
                    # faccette d'epoca («anni 2010», «recenti») si ammettono solo se
                    # `FACCETTE_ERA_ATTIVE` e' acceso; restano le faccette semantiche (tono).
                    if len(_memb_u) >= _fac_semi and _n_can >= _fac_bac:
                        from graph.clausole_g11 import (
                            FACCETTE_TONO_VIETATE as _FAC_TONO_V,
                            FACCETTE_TONO_VIETATE_KW as _FAC_TONO_KW,
                        )
                        _tono_vietato = (str(_lab) in _FAC_TONO_V
                                         or str(_kw) in _FAC_TONO_KW)
                        for _q in _QUAL_C:
                            if _q.asse == "era" and not bool(_param("FACCETTE_ERA_ATTIVE", False)):
                                continue
                            # TICKET 48 (G13-2): NIENTE faccette di tono (`leggeri`/`cupi`) sulle
                            # etichette demografiche (Shōnen, Shōjo, Seinen, Josei, Kodomo) ne' su
                            # `Stop-motion`: non sono toni, e `Shōnen · leggeri` era un minestrone.
                            if _q.asse == "tono" and _tono_vietato:
                                continue
                            _sub = []
                            for _m in _memb_u:
                                _rr = int(righe_arr[_m])
                                _a_v = int(_anno_arr[_rr]) if _anno_arr is not None else 0
                                _t_v = (float(_tono_arr[_rr])
                                        if _tono_arr is not None and _rr < len(_tono_arr)
                                        else None)
                                if _stato_q(_q, _a_v, _t_v) == 1:
                                    _sub.append(_m)
                            if len(_sub) < 2 or len(_sub) >= len(_memb_u) - 1:
                                continue
                            _sret = _retention(_sub, _c) * 0.75
                            _sp = _pass_prob(_sret, max(_n_can // 3, 1), len(_sub)) * 0.85
                            if _sp < 0.25:
                                continue
                            _bps.append({
                                "id": f"{_st}:{_lab}:{_q.qual_id}", "stratum": _st, "med": _med_i,
                                "col": _c, "kw": _kw, "label": str(_lab), "members": _sub,
                                "qual": _q, "ret": _sret, "p": _sp, "padre": f"{_st}:{_lab}",
                                "w": float(sum(float(seed_weights[_m]) for _m in _sub)),
                            })

                # --- TICKET 40 (G10-3): I BLUEPRINT STRUTTURALI (`X_struct`) ------------------
                # Una voce di soli fatti (studio, regista) non nasce dalle keyword condivise dai
                # semi: qui i semi si proiettano sulla matrice strutturale (una colonna booleana
                # per concetto, precalcolata in `data/x-struct.npz`).
                # TICKET 49 (G13-3): i semi che proiettano devono essere dello STESSO medium del
                # blueprint (una riga di serie non nasce da due film: *Carol* -> «Storie lesbiche»
                # in P07/P08), e il minimo di semi e' ADATTIVO sul bacino del concetto (2 se
                # <= 500, 3 se <= 2000, 4 sopra; un singolo `loved` solo se bacino <= 300).
                if bool(_param("STRUTT_BLUEPRINT_ATTIVI", True)) and medium is not None:
                    try:
                        from graph import strutturali as _STR
                        _xs = _STR.carica_x_struct()
                    except Exception:
                        _xs = None
                    if _xs is not None:
                        _Tx = _xs["T"]
                        _consx = _xs["concetti"]
                        _med_xs = "series" if str(medium) in ("series", "tv") else "movie"
                        _is_tv_x = np.asarray(getattr(engine, "is_tv", np.zeros(_Tx.shape[0], bool)), dtype=bool)
                        _mask_med_x = _is_tv_x if _med_xs == "series" else ~_is_tv_x
                        # I semi dello STESSO medium del blueprint (`_med_seme` viene dalle chiavi).
                        _ix_med = list(range(_n_seed))
                        if bool(_param("STRUTT_SEMI_STESSO_MEDIUM", True)):
                            _ix_med = [i for i in _ix_med if _med_seme[i] == _med_xs]
                        _rows_x = np.asarray([int(righe_arr[i]) for i in _ix_med], dtype=np.int64)
                        _tipi_x = [str(_tipo_segnale(spec_validi[i])).lower() for i in _ix_med]
                        _pesi_x = np.asarray([float(seed_weights[i]) for i in _ix_med], dtype=np.float64)
                        _an_x = [bool(_an_seme[i]) for i in _ix_med]
                        _Wxs = W_aff if W_aff is not None else carica_matrice_affinita()
                        _bac_sx = int(_param("STRUTT_BACINO_MIN", 25))
                        _bac_arr_x = _xs.get("bacino_series") if _med_xs == "series" \
                            else _xs.get("bacino_movie")
                        for _cix, _cx in enumerate(_consx):
                            if _cx.medium is not None and _cx.medium != _med_xs:
                                continue
                            _posx = np.flatnonzero(_Tx[_rows_x, _cix])
                            if _posx.size == 0:
                                continue
                            _bacx = (int(_bac_arr_x[_cix]) if _bac_arr_x is not None
                                     else int(_mask_med_x[_Tx[:, _cix]].sum()))
                            if _bacx < _bac_sx:
                                continue
                            _tipix = [_tipi_x[int(p)] for p in _posx]
                            _min_sx, _min_nlx = _STR.soglia_semi_strutturale(_bacx)
                            if _posx.size >= _min_sx:
                                if sum(1 for t in _tipix if t != "library") < _min_nlx:
                                    continue
                            elif (bool(_param("STRUTT_SINGOLO_LOVED", True)) and _posx.size == 1
                                  and "loved" in _tipix
                                  and _bacx <= int(_param("STRUTT_SINGOLO_LOVED_BACINO_MAX", 300))):
                                pass
                            else:
                                continue
                            _pesox = float(sum(float(_pesi_x[int(p)]) for p in _posx))
                            _numx = _denx = 0.0
                            for _px in _posx:
                                _rsx = int(_rows_x[int(_px)])
                                _l3, _h3 = _Wxs.indptr[_rsx], _Wxs.indptr[_rsx + 1]
                                _nbx = _Wxs.indices[_l3:_h3]
                                _wvx = _Wxs.data[_l3:_h3]
                                _totx = float(_wvx.sum())
                                if _totx <= 1e-12 or _nbx.size == 0:
                                    continue
                                _dentro = float(_wvx[_Tx[_nbx, _cix]].sum())
                                _numx += float(_pesi_x[int(_px)]) * (_dentro / _totx)
                                _denx += float(_pesi_x[int(_px)])
                            _retx = (_numx / _denx) if _denx > 1e-12 else 0.0
                            if _retx < 0.06:
                                continue
                            _px2 = _pass_prob(_retx, _bacx, int(_posx.size))
                            if _px2 < 0.15:
                                continue
                            _stx = (f"{_med_xs}_" + ("anime" if any(_an_x[int(p)] for p in _posx) else "live"))
                            _bps.append({
                                "id": f"struct:{_cx.concept_id}",
                                "stratum": _stx, "med": _med_xs, "col": 0,
                                "kw": _cx.kw_sintetica, "label": _cx.nome,
                                "members": [int(_ix_med[int(p)]) for p in _posx], "qual": None,
                                "ret": _retx, "p": _px2, "w": _pesox,
                                "struct_col": int(_cix),
                            })

                # 4. ordine deterministico + FILTRO DI CONFLITTO + taglio al budget PPR
                _bps.sort(key=lambda b: (
                    -round(b["p"] * math.log1p(b["w"]), 8), -b["ret"], b["id"]))
                # TICKET 58 (G20): la diagnostica del campo `bp-fasi` (attiva solo con
                # `YACA_DEBUG_CLUSTER=1`) — i blueprint PRIMA del conflitto, dopo, e dopo il cap.
                _dbg_bp = os.environ.get("YACA_DEBUG_CLUSTER", "") in ("1", "true", "yes")
                _bp_gen = ([(str(b["id"]), len(b.get("members") or ())) for b in _bps]
                           if _dbg_bp else None)
                # TICKET 58 (G20) — BUDGET SEPARATI + CONFLITTI ISOLATI FRA I DUE TIPI.
                # I blueprint strutturali (`X_struct`) e quelli keyword hanno budget DISGIUNTI
                # (`STRUTT_BLUEPRINT_MAX` / `KW_BLUEPRINT_MAX`) e il filtro di conflitto gira
                # DENTRO ciascun gruppo: un concetto strutturale non puo' MAI far uscire un
                # blueprint keyword dal batch PPR (ne' viceversa).
                _kw_max = int(_param("KW_BLUEPRINT_MAX", _param("BLUEPRINT_MAX", 32)))
                _bp_kw_all = [b for b in _bps if b.get("struct_col") is None]
                _bp_st_all = [b for b in _bps if b.get("struct_col") is not None]

                def _filtra_conflitti_bp(_lista: list[dict[str, Any]]) -> list[dict[str, Any]]:
                    # TICKET 29 (M4): due concetti in conflitto nello stesso strato (containment
                    # >= 0,40, artefatto del ticket 28) non pagano due colonne PPR: entra il primo
                    # dell'ordine (il piu' probabile), il secondo si scarta. Vince la piu'
                    # SPECIFICA quando i due si scontrano a parita' di famiglia.
                    if not bool(_param("CONFLITTO_FRA_CONCETTI", True)):
                        return list(_lista)
                    _tenuti_bp: list[dict[str, Any]] = []
                    for _b in _lista:
                        if any(
                            _o["stratum"] == _b["stratum"]
                            and concetti_in_conflitto(str(_b["kw"]), str(_o["kw"]), str(_b["stratum"]))
                            for _o in _tenuti_bp
                        ):
                            continue
                        _tenuti_bp.append(_b)
                    return _tenuti_bp

                _bp_kw = _filtra_conflitti_bp(_bp_kw_all)[:_kw_max]
                _bp_st = _filtra_conflitti_bp(_bp_st_all)[: int(_param("STRUTT_BLUEPRINT_MAX", 12))]
                _bp_confl = ([(str(b["id"]), len(b.get("members") or ()))
                              for b in (_bp_kw + _bp_st)] if _dbg_bp else None)
                # TICKET 50 (G13-4) — I BLUEPRINT STRUTTURALI PRIMA, quando rivendicano il
                # `catalog_id` dei semi. Il bp strutturale e' PROIETTATO sulla maschera del
                # concetto (`_concetto_struct`, Purity@12 100% per costruzione) e il suo nome e' il
                # nome del concetto; il bp keyword sugli stessi semi non lo e' (*Scrubs* +
                # *Scrubs*: «Medical drama» keyword -> testa di sitcom, 2/5; «Medical drama»
                # strutturale -> 5/5). Con i keyword davanti, il secondo perdeva il `catalog_id`
                # (`if _cat_id is None: continue`) e spariva: ne restava zero.
                _bps = _bp_st + _bp_kw
                if _dbg_bp:
                    _debug_cluster("bp-fasi", medio=str(medium),
                                   generati=_bp_gen, dopo_conflitto=_bp_confl,
                                   dopo_cap=[(str(b["id"]), len(b.get("members") or ()))
                                             for b in _bps])
                # Diagnostica (solo con `YACA_DEBUG_CLUSTER=1`): i blueprint strutturali di questa
                # chiamata con la loro ritenzione e probabilita' stimata (ticket 49/50).
                if _bp_st:
                    _debug_cluster("bps-strutturali", medio=str(medium), n=len(_bp_st),
                                   lista=[(str(b.get("label")), len(b.get("members") or ()),
                                           round(float(b.get("ret") or 0.0), 3),
                                           round(float(b.get("p") or 0.0), 3)) for b in _bp_st])

                # 5. yield estimator post-deduplica (Jaccard fra i semi; una faccetta non colloca
                #    col padre perche' ha assi disgiunti)
                _exp_raw = 0.0
                _exp_distinct = 0.0
                for _bi, _bp in enumerate(_bps):
                    _exp_raw += _bp["p"]
                    _load = 0.0
                    _si = set(_bp["members"])
                    for _bj, _bo in enumerate(_bps):
                        if _bi == _bj or _bo["stratum"] != _bp["stratum"]:
                            continue
                        _sj = set(_bo["members"])
                        _inter = len(_si & _sj)
                        if _inter == 0:
                            continue
                        _jacc = _inter / float(len(_si | _sj))
                        if _jacc > 0.55:
                            if _bp["label"] == _bo["label"] and _bp["qual"] != _bo["qual"]:
                                continue
                            _load += _bo["p"] * _jacc
                    _exp_distinct += _bp["p"] / (1.0 + _load)
                # CALIBRAZIONE (misurata, non inventata): `_pass_prob` stima la probabilita' che il
                # blueprint passi il CANCELLO; fra li' e una riga SERVITA ci sono il gate di massa
                # (`MASSA_PPR_MIN`), il selettore submodulare (budget, RBO, `SELEZIONE_TAU_STOP`) e
                # la nomina. Il rapporto misurato su 6 profili x 2 medium (12 gruppi,
                # `.scratch/tema-prima/yield_check.py`) fra attese distinte e righe servite e'
                # 3,2x: il fattore dichiarato e' 1/3,2. Il numero grezzo resta accanto.
                _cal = float(_param("CONCETTO_CALIBRAZIONE_STIMA", 0.31))
                _concetti_stima = {
                    "blueprint": len(_bps),
                    "attese_grezze": round(_exp_raw, 2),
                    "attese_distinte": round(_exp_distinct, 2),
                    "attese_calibrate": round(_exp_distinct * _cal, 2),
                }

                # 6. i candidati diventano Shelf: stessi campi di una riga di cluster, piu' il
                #    concetto e il qualificatore che la nomina e la guardia useranno.
                #    La guardia anti-duplicato usa la chiave storica basata sul seme
                #    rappresentativo (`yaca_<seme_forte>_<medium>`), distinta dal `catalog_id`
                #    hashato pubblicato (ticket 01 handoff-v3), così la selezione resta invariata.
                _guardia_visti = {
                    f"yaca_{int(sh.seme_forte)}_{sh.medium}"
                    if sh.seme_forte is not None
                    else str(sh.catalog_id)
                    for sh in eligible_cands
                }
                _nuovi_c: list[Shelf] = []
                for _bp in _bps:
                    _memb = list(_bp["members"])
                    _med_i = _bp["med"]
                    _rep_c: list[dict[str, Any]] = []
                    _mem_c: list[dict[str, Any]] = []
                    _guardia_id = None
                    for _m in _memb:
                        _r_s = int(righe_arr[_m])
                        _k_s = str(chiavi[_m])
                        _t_id = int(_k_s.split(":")[1]) if ":" in _k_s else int(_r_s)
                        _tit_s = str(titles[_r_s]) if titles is not None else _k_s
                        _eta_v = float(eta_arr[_m])
                        _voce = {
                            "tmdbId": _t_id, "medium": _med_i, "titolo": _tit_s,
                            "anno": int(years[_r_s]) if years is not None else 0,
                        }
                        _mem_c.append(_voce)
                        _rep_c.append({
                            **_voce, "plays": float(plays_arr[_m]),
                            **({"eta_giorni": _eta_v} if not math.isnan(_eta_v) else {}),
                        })
                        if _guardia_id is None and f"yaca_{_t_id}_{_med_i}" not in _guardia_visti:
                            _guardia_id = f"yaca_{_t_id}_{_med_i}"
                    _cat_id_cand = _catalog_id_stabile((chiavi[_m] for _m in _memb), _med_i)
                    if _guardia_id is None:
                        if _bp.get("struct_col") is not None:
                            _debug_cluster("struct-scartato-catid", label=str(_bp.get("label")))
                        continue
                    _guardia_visti.add(_guardia_id)
                    _cat_id = _cat_id_cand
                    if _bp.get("struct_col") is not None:
                        _debug_cluster("struct-shelf", label=str(_bp.get("label")),
                                       cat=_cat_id, membri=len(_memb))
                    _seme_forte_c = int(_rep_c[0]["tmdbId"]) if _rep_c else None
                    _sh_c = Shelf(
                        catalog_id=_cat_id,
                        nome="", nome_fonte="perche_hai_visto", confidenza=0.0, medium=_med_i,
                        semi_rappresentativi=_rep_c[:3], semi_membri=_mem_c,
                        size=len(_memb),
                        seme_forte=_seme_forte_c,
                        min_eta=min((float(eta_arr[_m]) for _m in _memb
                                     if not math.isnan(float(eta_arr[_m]))), default=float("inf")),
                        matched_entry=None, seeds_indices=list(_memb),
                    )
                    _sh_c.anime = _calcola_anime(_sh_c)
                    if _bp.get("struct_col") is not None:
                        _sh_c._concetto_col = None
                        _sh_c._concetto_struct = int(_bp["struct_col"])
                        _sh_c._concetto_kw = str(_bp["kw"])
                        _sh_c._concetto_label = str(_bp["label"])
                        _sh_c._qualificatore = None
                        _sh_c._blueprint_id = str(_bp["id"])
                        _sh_c._ppr_padre_id = None
                        _sh_c._concetto_idf = 1.0
                        _sh_c.tema = ()
                    else:
                        _sh_c._concetto_col = int(_bp["col"])
                        _sh_c._concetto_kw = str(_bp["kw"])
                        _sh_c._concetto_label = str(_bp["label"])
                        _sh_c._qualificatore = (_bp["qual"].label if _bp["qual"] is not None else None)
                        _sh_c._blueprint_id = str(_bp["id"])
                        # TICKET 29 (M6): la faccetta non paga una colonna PPR — riusa il vettore del
                        # PADRE e ci applica sopra la maschera di epoca/tono (proiezione).
                        _sh_c._ppr_padre_id = _bp.get("padre")
                        _sh_c._concetto_idf = float(_idfC[int(_bp["col"])])
                        _sh_c.tema = ((str(_bp["kw"]), len(_memb), int(_bp["col"]),
                                       float(_idfC[int(_bp["col"])])),)
                    _sh_c._ppr_retention_est = float(_bp["ret"])
                    _sh_c.weighted_support = float(_bp["w"])
                    _sh_c.consistenza = 0.0
                    if len(_memb) >= 2:
                        _sub_s = S[np.ix_(_memb, _memb)]
                        _iu = np.triu_indices(len(_memb), k=1)
                        _sh_c.consistenza = round(float(np.mean(_sub_s[_iu])), 4)
                    _nuovi_c.append(_sh_c)
                if _nuovi_c:
                    eligible_cands = eligible_cands + _nuovi_c
                    _debug_cluster("concetti-candidati", blueprint=_concetti_stima.get("blueprint"),
                                   attese=_concetti_stima.get("attese_distinte"),
                                   righe=len(_nuovi_c))
            except Exception as _e:  # degradazione dichiarata: senza concetti restano i cluster
                _debug_cluster("concetti-errore", messaggio=str(_e)[:110])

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

        # UNA sola esecuzione PPR batched per tutti i candidati ammissibili — E UNA COLONNA PER
        # CAMMINATA, NON PER RIGA (ticket 29, M6). LA FACCETTA RIUSA IL VETTORE PPR DEL PADRE:
        # ha lo stesso concetto, lo stesso medium e gli stessi semi del padre (cambia solo la
        # maschera di epoca/tono, che si applica DOPO, nella proiezione). Camminare due volte la
        # stessa colonna era il modo in cui ~20-25 colonne su ~90 si pagavano per niente.
        _pos_padre: dict[str, int] = {}
        for _ip, _shp in enumerate(eligible_cands):
            _bid_p = getattr(_shp, "_blueprint_id", None)
            if _bid_p is not None:
                _pos_padre[str(_bid_p)] = _ip
        _col_semi: list[Any] = []
        _col_med: list[Any] = []
        _col_ani: list[Any] = []
        _idx_col: dict[tuple, int] = {}
        _mappa_col: list[int] = []
        for _pos in range(len(all_batch_semi)):
            _sh_pos = eligible_cands[_pos % m_cands]
            _semi_pos = all_batch_semi[_pos]
            _med_pos = all_batch_medium[_pos]
            _ani_pos = all_batch_anime[_pos]
            _padre_p = getattr(_sh_pos, "_ppr_padre_id", None)
            if _padre_p:
                _pos_p = _pos_padre.get(str(_padre_p))
                if _pos_p is not None:
                    _rif = _pos_p if _pos < m_cands else (m_cands + _pos_p)
                    _semi_pos = all_batch_semi[_rif]
                    _med_pos = all_batch_medium[_rif]
                    _ani_pos = all_batch_anime[_rif]
            _chiave = (json.dumps(_semi_pos, sort_keys=True, default=str),
                       str(_med_pos), str(_ani_pos))
            _ci = _idx_col.get(_chiave)
            if _ci is None:
                _ci = len(_col_semi)
                _idx_col[_chiave] = _ci
                _col_semi.append(_semi_pos)
                _col_med.append(_med_pos)
                _col_ani.append(_ani_pos)
            _mappa_col.append(_ci)
        _recs_compatti = engine.raccomanda_multi(
            _col_semi,
            cap=cand_cap,
            medium=_col_med,
            esclusi=tutti_esclusi,
            tono=tono,
            complessita=complessita,
            anime=_col_ani,
            kids=kids,
            base=r_profilo,
            base_peso=profilo_peso,
        )
        # una lista per posizione (non condivisa: il ciclo sotto la riassegna/riordina)
        all_recs = [list(_recs_compatti[_mappa_col[_pos]]) for _pos in range(len(all_batch_semi))]
        _debug_cluster("ppr-colonne", righe=len(all_batch_semi), colonne=len(_col_semi),
                       riusate=len(all_batch_semi) - len(_col_semi))

        # Assegna titoli diversificati e top-20 RBO keys ai candidati dall'unico batched PPR
        # IL TEMA VIENE PRIMA DELLA DIVERSIFICAZIONE (ticket 03): si riordina il vettore della
        # camminata, e solo dopo i cap anti-saga/anti-regista scelgono gli slot. Cosi' il tema
        # non viene cancellato a valle da un cap, e la testa della riga e' quella che il nome dice.
        _kw_riordino = _carica_tfidf_keywords()
        _Xriordino = _kw_riordino[1] if _kw_riordino is not None else None
        _rapporto_tema = float(_param("RIGA_TEMA_RAPPORTO", 0.6))
        _massa_min = float(_param("MASSA_PPR_MIN", 0.08))
        _tono_arr_p = getattr(engine, "tono", None)
        _studi_p = K.studi()

        def _porta_concetto(row: int, col: int) -> bool:
            if _Xriordino is None or not (0 <= row < _Xriordino.shape[0]):
                return False
            _a, _b = _Xriordino.indptr[row], _Xriordino.indptr[row + 1]
            _cols = _Xriordino.indices[_a:_b]
            return bool((_cols == col).any())

        def _proietta_su_concetto(recs: list[dict[str, Any]], sh: Shelf):
            """Adatta `proietta_su_concetto` (funzione pura) a questa riga e a questo engine."""
            _col = int(getattr(sh, "_concetto_col", 0) or 0)
            _scol = getattr(sh, "_concetto_struct", None)
            _Tx_p = None
            if _scol is not None:
                try:
                    from graph import strutturali as _STRp
                    _xsp = _STRp.carica_x_struct()
                    _Tx_p = _xsp["T"] if _xsp is not None else None
                except Exception:
                    _Tx_p = None
                if _Tx_p is None:
                    return list(recs or []), 0.0

            def _porta_x(row: int, col: int) -> bool:
                if _Tx_p is not None:
                    return bool(0 <= row < _Tx_p.shape[0] and _Tx_p[row, int(_scol)])
                return _porta_concetto(row, col)

            _qlab = getattr(sh, "_qualificatore", None)
            _q = None
            if _qlab:
                from graph.tassonomia import QUALIFICATORI_PER_LABEL as _QPL
                _q = _QPL.get(str(_qlab))
            _prop: set[int] = set()
            if _scol is None:
                _Wp = W_aff if W_aff is not None else carica_matrice_affinita()
                for _m in sh.seeds_indices:
                    _rr = int(righe_arr[int(_m)])
                    _lo2, _hi2 = _Wp.indptr[_rr], _Wp.indptr[_rr + 1]
                    _prop.update(int(x) for x in _Wp.indices[_lo2:_hi2].tolist())

            def _ha_meta(row: int) -> bool:
                if _scol is not None:
                    return True
                _a3, _b3 = _Xriordino.indptr[row], _Xriordino.indptr[row + 1]
                if _b3 > _a3:
                    return True
                if meta.get("DIR") is not None and int(meta["DIR"][row]) > 0:
                    return True
                return bool(_studi_p.get(row))

            _stato_fn = None
            if _q is not None:
                from graph.tassonomia import stato_qualificatore as _sq

                def _stato_fn(row: int) -> int:      # noqa: F811
                    _av = int(years[row]) if years is not None and row < len(years) else 0
                    _tv2 = (float(_tono_arr_p[row]) if _tono_arr_p is not None
                            and row < len(_tono_arr_p) else None)
                    return int(_sq(_q, _av, _tv2))

            _recs2 = []
            for _r in (recs or []):
                _rr2 = dict(_r)
                _row2 = engine.row_of.get(str(_r.get("key") or ""))
                _rr2["_row"] = None if _row2 is None else int(_row2)
                _recs2.append(_rr2)
            return proietta_su_concetto(
                _recs2, col=_col, porta_concetto=_porta_x, propagati=_prop,
                ha_metadati=_ha_meta, stato_qual=_stato_fn,
                lift_globale=pagerank_globale(),
            )

        for i, sh in enumerate(eligible_cands):
            recs_i = all_recs[i]
            # IL CONCETTO PROIETTA LA CAMMINATA (ticket 26): prima del riordino per tema.
            if (getattr(sh, "_concetto_col", None) is not None
                    or getattr(sh, "_concetto_struct", None) is not None):
                recs_i, _ret_ppr = _proietta_su_concetto(recs_i, sh)
                all_recs[i] = recs_i
                sh._ppr_retention = _ret_ppr
                if _ret_ppr < _massa_min or not recs_i:
                    sh._concetto_morto = True
                    sh.titoli = []
                    sh.top20_keys = ()
                    sh.top10_cands = set()
                    continue
            # TICKET 17 — il concetto del seme singolo, PRIMA della diversificazione: senza tema
            # non c'e' niente da mettere in testa e il nome cadrebbe sul fallback («Altri come
            # Gremlins» invece di «Horror soprannaturale»). Il concetto e' la keyword in mappa piu'
            # specifica del seme; la conferma vera (>= 3 dei primi 5) la fa la guardia qui sotto.
            if (
                _tema_on and _Xriordino is not None and not sh.tema
                and len(sh.seeds_indices) == 1
            ):
                _seme_rows = [int(righe_arr[_s]) for _s in sh.seeds_indices if 0 <= _s < len(righe_arr)]
                sh.tema = tema_riga(
                    _seme_rows, _Xriordino, _kw_riordino[0], min_seed_hits=1
                )
            if sh.tema and len(sh.seeds_indices) >= 1:
                recs_i = _riordina_per_tema(
                    recs_i, sh.tema, _Xriordino, engine.row_of, rapporto=_rapporto_tema
                )
                all_recs[i] = recs_i
            # ==========================================================================================
            # TICKET 44 (G11-3) — LA MASCHERA DI FORMATO PRIMA DEL TAGLIO DEI TITOLI E DI L*
            # ==========================================================================================
            # La guardia di animazione (ticket 38.2) scartava i titoli `genre=16` da una riga che non
            # dichiara animazione DOPO la scelta dei titoli, nel filtro della finestra 12: la riga
            # perdeva 3-5 titoli su 12 e moriva sotto `RIGA_LEN_MIN=8` per fame di candidati,
            # trascinando con se' i titoli live-action sani che stavano piu' in basso nella
            # camminata. Qui la stessa maschera si applica PRIMA: i titoli anime escono dal
            # vettore proiettato, e i candidati live-action entrano in testa da soli.
            _gen_pre = meta.get("GENRE_MASK")
            if bool(_param("F_ANIM_PRE_TAGLIO", True)) and _gen_pre is not None \
                    and not bool(getattr(sh, "anime", False)):
                _riga_anim = _riga_dichiara_animazione(sh)
                if not _riga_anim:
                    _bit_anim = 1 << int(_TMDB_BITS[16])
                    _recs_f: list[Any] = []
                    for _rc in recs_i:
                        _rr_f = engine.row_of.get(str((_rc or {}).get("key") or ""))
                        if _rr_f is not None and 0 <= int(_rr_f) < len(_gen_pre):
                            _gf = int(_gen_pre[int(_rr_f)])
                            if _gf and (_gf & _bit_anim):
                                continue
                        _recs_f.append(_rc)
                    if len(_recs_f) >= int(_param("RIGA_LEN_MIN", 8)):
                        recs_i = _recs_f
            sh.titoli = _diversifica_titoli(
                engine, recs_i, lunghezza_riga, titoli_testo=titles,
                coll_esente=_coll_esente(
                    [int(righe_arr[_s]) for _s in sh.seeds_indices if 0 <= _s < len(righe_arr)],
                    meta.get("COLL"), lunghezza_riga,
                ),
            )
            sh.top20_keys = _top20_keys(sh.titoli)
            sh.top10_cands = set(sh.top20_keys[:10])
            sh._core_seeds_indices = list(sh.seeds_indices)
            # TICKET 43 — LO STRATO DELLA RIGA, UNA DEFINIZIONE SOLA (`tassonomia.strato_riga`).
            # `sh.anime` si scrive dalla TESTA SERVIITA (>= 0.80 dei primi titoli anime), non dai
            # semi: era la discordanza fra `sh.anime` (dump) e `anime_pct` (codice) che faceva
            # vedere larghi nudi i broad del ramo `tema`. `largo_nudo`, il lift e il prefisso di
            # formato leggono questo stesso booleano.
            _head_rows_an = []
            for _ta in (sh.titoli or [])[: int(_param("RIGA_TESTA_N", 5))]:
                _ra = engine.row_of.get(str((_ta or {}).get("key") or ""))
                if _ra is not None:
                    _head_rows_an.append(int(_ra))
            if bool(_param("STRATO_DA_TESTA", True)):
                _strato_r, _an_r = strato_riga(sh.medium, _head_rows_an, anime_flags)
                sh.anime = bool(_an_r)
                sh._strato = _strato_r
            # IL TEMA DELLA RIGA, definitivo (ticket 07): semi nel loro medium **e** i titoli
            # serviti. Prima il veto usava l'idf, il nome il tema del cluster intero e la guardia
            # «uno qualunque dei temi»: tre cose diverse. Qui il tema e' UNA cosa, e il nome non
            # puo' essere una keyword che la testa non mostra.
            if _tema_on and _Xriordino is not None and len(sh.seeds_indices) >= 1:
                _rows_semi = [int(righe_arr[_s]) for _s in sh.seeds_indices if 0 <= _s < len(righe_arr)]
                _rows_testa: list[int] = []
                for _t in sh.titoli or []:
                    _r = engine.row_of.get(str((_t or {}).get("key") or ""))
                    if _r is not None:
                        _rows_testa.append(int(_r))
                sh.tema = tema_riga(
                    _rows_semi, _Xriordino, _kw_riordino[0], titoli_rows=_rows_testa,
                    min_seed_hits=(1 if len(sh.seeds_indices) == 1 else None),
                )
                # IL CONCETTO DEL BLUEPRINT RESTA IL TEMA DELLA RIGA (ticket 26): `tema_riga`
                # potrebbe preferirgli un'altra keyword con piu' semi; la riga e' nata per QUESTO
                # concetto e il nome deve dirlo (la guardia verifica comunque la testa).
                if getattr(sh, "_concetto_struct", None) is not None:
                    sh.tema = ()
                elif getattr(sh, "_concetto_col", None) is not None:
                    _kwc = str(sh._concetto_kw)
                    _resto_t = tuple(t for t in (sh.tema or ()) if str(t[0]) != _kwc)
                    sh.tema = ((_kwc, len(sh.seeds_indices),
                                int(getattr(sh, "_concetto_col", 0) or 0),
                                float(getattr(sh, "_concetto_idf", 0.0))),) + _resto_t
            if medium is None:
                # La controparte e' la stessa riga nell'altro medium: stesso tema, stesso riordino.
                recs_c = all_recs[m_cands + i]
                if sh.tema and len(sh.seeds_indices) >= 1:
                    recs_c = _riordina_per_tema(
                        recs_c, sh.tema, _Xriordino, engine.row_of, rapporto=_rapporto_tema
                    )
                    all_recs[m_cands + i] = recs_c
                sh._recs_counterpart = recs_c

        # LA TESTA CONFERMA IL NOME (ticket 05 -> 07 -> 08). Una riga esce solo se il tema che le
        # da' il nome si vede davvero nella testa: `RIGA_TESTA_MIN` dei primi `RIGA_TESTA_N` titoli
        # serviti devono portare una keyword del tema. Il tema qui e' quello DEFINITIVO (semi del
        # medium + titoli serviti, ticket 07), quindi la verifica e il nome parlano della stessa
        # cosa: era il difetto per cui il 96,5% della guardia diventava 76,2% col tema che da' il
        # nome.
        #
        # LA GUARDIA E' A GRADINI, NON UN VETO (ticket 08). Prima scartava e nessuno riempiva il
        # budget: 13 profili su 40 sotto le 12 righe (minimo 4). Le righe scartate non si buttano,
        # si mettono in fila per numero di conferme: se dopo la selezione il profilo resta sotto
        # `RIGHE_PAVIMENTO` si riammettono, prima quelle con 2 conferme, poi quelle con 1. Escono
        # col nome del loro tema, che e' comunque un tema dei semi.
        _testa_n = int(_param("RIGA_TESTA_N", 5))
        _testa_min = int(_param("RIGA_TESTA_MIN", 3))
        _saga_testa_n = max(int(_param("SAGA_RIGA_MIN_TITOLI", 6)) * 2, _testa_n)
        # SENZA CATALOGO LA GUARDIA NON ESISTE. Se la matrice keyword non e' disponibile (o
        # `RIGHE_DA_TEMA` e' spento) nessuna riga ha un tema: applicare la regola qui vorrebbe dire
        # non servire PIU' NULLA. La degradazione dichiarata e' quella di prima: si serve quello
        # che le regole sanno dire, e le righe prendono il nome dal tema dove il tema c'e'.
        _applica_testa = _tema_on and _Xriordino is not None
        _tenute: list[Shelf] = []
        _ripescabili: list[tuple[int, int, Shelf]] = []   # (-conferme, ordine di arrivo, riga)
        _scartate_testa = 0

        # --- LA PROVA STRUTTURALE NELLA GUARDIA (ticket 21) -------------------------------------
        # Regista e studio sono fatti esatti (`DIR` nel canone, `canon.studi()` dal sidecar), e la
        # loro conferma si conta con la stessa regola di maggioranza della keyword (`confermato`).
        # L'evidenza che serve qui e' minima: semi (la struttura della riga) e primi titoli serviti
        # (quello che l'utente vede). Niente tema, niente keyword dell'etichetta.
        _studi_map = K.studi()
        _dirs_arr = meta.get("DIR")
        _anime_arr = meta.get("ANIME")
        _adulto_arr = meta.get("ADULTO")
        _generi_arr = meta.get("GENRE_MASK")      # TICKET 31: il bitmask dei generi TMDB
        _extra_guard = _carica_tmdb_extra()

        def _ev_prova_strutturale(sh: Shelf) -> dict[str, Any]:
            """Evidenza minima per `tassonomia.voce_strutturale` (ticket 21)."""
            _semis = [int(righe_arr[_s]) for _s in sh.seeds_indices if 0 <= _s < len(righe_arr)]
            _testa_rows: list[int] = []
            for _t in (sh.titoli or [])[:_testa_n]:
                _r = engine.row_of.get(str((_t or {}).get("key") or ""))
                if _r is not None:
                    _testa_rows.append(int(_r))
            ev_s: dict[str, Any] = {
                "size": len(_semis),
                "medium": sh.medium,
                "anime_pct": (float(np.mean([bool(_anime_arr[r]) for r in _semis]))
                              if _anime_arr is not None and _semis else 0.0),
                "adult_pct": (float(np.mean([bool(_adulto_arr[r]) for r in _semis]))
                              if _adulto_arr is not None and _semis else 0.0),
                "member_kws": [_get_member_kws(int(r), _kw_riordino[0], _Xriordino)
                               for r in _semis],
                "member_dirs": [int(_dirs_arr[r]) if _dirs_arr is not None else 0 for r in _semis],
                "member_comps": [tuple(_studi_map.get(int(r), ())) for r in _semis],
                "testa_dirs": [int(_dirs_arr[r]) if _dirs_arr is not None else 0 for r in _testa_rows],
                "testa_comps": [tuple(_studi_map.get(int(r), ())) for r in _testa_rows],
            }
            return ev_s

        def _voce_dal_fatto(sh: Shelf) -> tuple[TaxonomyEntry | None, int, int]:
            """La voce provata da un fatto sulla testa di questa riga, o `(None, 0, 0)`. """
            if _Xriordino is None or (_dirs_arr is None and not _studi_map):
                return None, 0, 0
            entry_s, n_s, _v_s = voce_strutturale(
                _ev_prova_strutturale(sh), TASSONOMIA_36, nomi_gia_usati=None,
            )
            return entry_s, int(n_s), int(_v_s)

        def _testa_evidenza(sh: Shelf) -> tuple[list[set[str]], list[int], list[set[int]], list[int], list[float]]:
            """Le keyword, il FATTO e l'ANNO/TONO dei primi `RIGA_TESTA_N` titoli serviti."""
            _kws: list[set[str]] = []
            _dirs: list[int] = []
            _comps: list[set[int]] = []
            _anni: list[int] = []
            _toni: list[float] = []
            _tono_arr = getattr(engine, "tono", None)
            for _t in (sh.titoli or [])[:_testa_n]:
                _r = engine.row_of.get(str((_t or {}).get("key") or ""))
                if _r is None:
                    continue
                _rr = int(_r)
                _kws.append(_get_member_kws(_rr, _kw_riordino[0], _Xriordino))
                _dirs.append(int(_dirs_arr[_rr]) if _dirs_arr is not None and _rr < len(_dirs_arr) else 0)
                _comps.append(set(int(x) for x in _studi_map.get(_rr, ())))
                _anni.append(int(years[_rr]) if years is not None and _rr < len(years) else 0)
                _toni.append(float(_tono_arr[_rr]) if _tono_arr is not None and _rr < len(_tono_arr) else float("nan"))
            return _kws, _dirs, _comps, _anni, _toni

        def _testa_clausole(sh: Shelf) -> tuple[list[int], list[bool], list[bool] | None, list[str | None] | None, list[str | None] | None]:
            """I GENERI TMDB (bitmask), adulto, anime, lingua e paese dei primi `RIGA_TESTA_N` titoli."""
            _gen: list[int] = []
            _ad: list[bool] = []
            _ani: list[bool] = []
            _ling: list[str | None] = []
            _paes: list[str | None] = []
            for _t in (sh.titoli or [])[:_testa_n]:
                _r = engine.row_of.get(str((_t or {}).get("key") or ""))
                if _r is None:
                    continue
                _rr = int(_r)
                _gen.append(int(_generi_arr[_rr])
                            if _generi_arr is not None and _rr < len(_generi_arr) else 0)
                _ad.append(bool(_adulto_arr[_rr])
                           if _adulto_arr is not None and _rr < len(_adulto_arr) else False)
                if _anime_arr is not None:
                    _ani.append(bool(_anime_arr[_rr]) if _rr < len(_anime_arr) else False)
                if _extra_guard:
                    _ex_i = _extra_guard.get(engine.keys[_rr], {}) if 0 <= _rr < len(engine.keys) else {}
                    _ling.append(_ex_i.get("orig_lang"))
                    _paes.append(_ex_i.get("orig_country"))
            return (
                _gen, _ad,
                (_ani if _anime_arr is not None else None),
                (_ling if _extra_guard else None),
                (_paes if _extra_guard else None),
            )

        def _nome_previsto(sh: Shelf) -> str | None:
            """Il nome che `assegna_etichetta_cluster` dara' a questa riga, senza la deduplica.

            Il composto si forma con le STESSE regole della nomina (`keyword_del_nome` sceglie la
            prima per (semi, idf) e ammette la seconda solo se la testa la conferma) e va in ordine
            canonico (`_composto`): cosi' la guardia misura il nome che l'utente leggera', non il
            tema. Se il nome che resta e' solo un FORMATO la nomina preferisce il fatto, e questo
            ramo ritorna `None` per lasciare il comando a `voce_strutturale`.
            """
            if not sh.tema:
                return None
            _kws_t, _dirs_t, _comps_t, _anni_t, _toni_t = _testa_evidenza(sh)
            _strato_p = strato_di(sh.medium, 1.0 if getattr(sh, "anime", False) else 0.0)
            _kwn = keyword_del_nome(sh.tema, _kws_t, stratum=_strato_p)
            _etichette = [ETICHETTE_KW[k] for k in _kwn if k in ETICHETTE_KW]
            if not _etichette or not any(k not in ROLE_FORMATO for k in _kwn):
                return None
            _etichette = list(dict.fromkeys(_etichette))
            _nome_p = _etichette[0] if len(_etichette) == 1 else _composto(_etichette[0], _etichette[1])
            _qual = getattr(sh, "_qualificatore", None)
            if _qual:
                _nome_p = f"{_nome_p}{_param('NAMING_SEPARATORE', ' · ')}{_qual}"
            return _nome_p

        def _conferme_nome_testa(sh: Shelf) -> ConfermeNome:
            """Il verdetto del nome PREVISTO sulla testa: conferme, valutabili, ignoti (ticket 24/25)."""
            if _Xriordino is None:
                return ConfermeNome(0, 0, 0, "nessun-nome")
            _kws_t, _dirs_t, _comps_t, _anni_t, _toni_t = _testa_evidenza(sh)
            _gen_t, _ad_t, _ani_t, _ling_t, _paes_t = _testa_clausole(sh)
            # TICKET 43 — il blueprint strutturale ha un nome solo: il nome del suo concetto.
            _lab_cs = (str(getattr(sh, "_concetto_label", "") or "") or None
                       if getattr(sh, "_concetto_struct", None) is not None else None)
            if _lab_cs:
                return conferme_del_nome(
                    _lab_cs, _kws_t, _dirs_t, _comps_t, _anni_t, _toni_t, _gen_t, _ad_t,
                    ammetti_animazione=(bool(getattr(sh, "anime", False)) or None),
                    testa_anime=_ani_t, testa_lingue=_ling_t, testa_paesi=_paes_t)
            _nome = _nome_previsto(sh)
            _conf_tema = (conferme_del_nome(_nome, _kws_t, _dirs_t, _comps_t, _anni_t, _toni_t,
                                            _gen_t, _ad_t,
                                            ammetti_animazione=(bool(getattr(sh, "anime", False)) or None),
                                            testa_anime=_ani_t, testa_lingue=_ling_t, testa_paesi=_paes_t)
                          if _nome else None)
            if _conf_tema is not None:
                return _conf_tema
            _entry_s, _n_fatto, _v_fatto = _voce_dal_fatto(sh)
            if _entry_s is not None:
                # il fatto prende il comando (nome di formato o nessun nome): si misura il SUO
                # nome, che include anche le keyword della voce (`conferme_del_nome`).
                return conferme_del_nome(_entry_s.nome, _kws_t, _dirs_t, _comps_t,
                                          _anni_t, _toni_t, _gen_t, _ad_t,
                                          ammetti_animazione=(bool(getattr(sh, "anime", False)) or None),
                                          testa_anime=_ani_t, testa_lingue=_ling_t, testa_paesi=_paes_t)
            if _conf_tema is not None:
                return _conf_tema
            return ConfermeNome(0, 0, 0, "nessuna")

        def _conferme_testa(sh: Shelf) -> int:
            """Quanti dei primi `RIGA_TESTA_N` titoli serviti portano il nome che la riga usera'.

            UNA FUNZIONE, UN NUMERO (ticket 24). Prima questa funzione era una seconda
            implementazione del predicato: maschera lasca sul tema, `max` fra keyword e fatto,
            conteggio mai ricalcolato dopo la nomina. Sul dump del giro 4 il risultato era **72
            righe su 491** in cui il campo `conferme` diceva un numero e il nome ne mostrava un
            altro (e in un caso su tre la riga era stata servita con un numero gonfiato). Qui il
            numero lo da' `tassonomia.conferme_del_nome`, che e' la STESSA funzione usata dall'audit
            (`.scratch/tema-prima/audit.py`) e dal campo `conferme` del dump: la misura non puo' piu'
            divergere perche' non c'e' piu' una seconda implementazione.

            Il nome misurato e' quello PREVISTO dalla nomina (`_nome_previsto`: il tema, o il fatto
            quando il tema da' solo un formato). Dopo la nomina vera il campo viene RICALCOLATO sul
            nome servito (`_nomina`): se la deduplica dei nomi ha cambiato la parola, il numero
            cambia con lei.
            """
            return int(_conferme_nome_testa(sh).conferme)

        if _concetti_stima:
            _concetti_stima["morti_massa"] = sum(
                1 for sh in eligible_cands if getattr(sh, "_concetto_morto", False))
            _concetti_stima["al_cancello"] = sum(
                1 for sh in eligible_cands if getattr(sh, "_concetto_col", None) is not None)
        eligible_cands = [sh for sh in eligible_cands if not getattr(sh, "_concetto_morto", False)]
        for _ord, sh in enumerate(eligible_cands):
            if not _applica_testa:
                _tenute.append(sh)
                continue
            # Una riga da UN seme senza concetto non ha un tema condiviso per costruzione: e' una
            # mini-riga mascherata (succede sui profili minuscoli, `TINY_PROFILE_FLOOR`) e il suo
            # nome e' onesto come quello delle mini-righe. La guardia non la riguarda.
            # DAL TICKET 17 la riga a un seme PUO' avere un concetto (il suo, il piu' specifico):
            # quando ce l'ha la guardia si applica come a tutte le altre, e se il concetto non e'
            # in >= `RIGA_TESTA_MIN` dei primi 5 titoli la riga resta senza nome (fallback).
            if len(sh.seeds_indices) < 2 and not sh.tema:
                _tenute.append(sh)
                continue
            # La saga e' un fatto esatto (una collezione TMDB), non un'inferenza: non si verifica.
            # MA L'ESENZIONE SI CALCOLA, NON SI CREDE ALLA FONTE PROVVISORIA (ticket 14 + review 2B
            # BL2): prima bastava `nome_fonte == "saga"` o `dom_coll`, e 117 righe su 548 (21,4%)
            # uscivano con `_conferme` mai calcolato — 11 delle quali non avrebbero passato la
            # guardia. Adesso l'esenzione e' la stessa prova del nome: la collezione dominante dei
            # semi esiste, ha >= `SAGA_RIGA_MIN_TITOLI` titoli nel canone, e la testa ne mostra
            # almeno altrettanti. Se no, la riga e' una riga tematica come tutte le altre.
            _saga_c = _coll_esente(
                [int(righe_arr[_s]) for _s in sh.seeds_indices if 0 <= _s < len(righe_arr)],
                meta.get("COLL"), lunghezza_riga,
            )
            if _saga_c is not None and meta.get("COLL") is not None:
                _coll_head = 0
                for _t in (sh.titoli or [])[:_saga_testa_n]:
                    _r = engine.row_of.get(str((_t or {}).get("key") or ""))
                    if _r is not None and int(meta["COLL"][int(_r)]) == _saga_c:
                        _coll_head += 1
                if _coll_head >= int(_param("SAGA_RIGA_MIN_TITOLI", 6)):
                    # il campo si calcola anche qui: una riga esentata dal FATTO non e' una riga
                    # non misurata (sul banco del giro 3 erano 2, con `_conferme` a 0 per sempre)
                    if sh.tema:
                        sh._conferme = int(_conferme_testa(sh))
                    _tenute.append(sh)
                    continue
            # Senza un tema in mappa la riga non ha nome: non e' una riga da ripescare, e' una
            # riga che non esiste (caso D del ticket 01). DAL TICKET 21 c'e' un'eccezione che non e'
            # un'allentamento: una riga senza tema puo' avere un NOME se la testa prova un fatto
            # (regista/studio) con la stessa maggioranza (`voce_strutturale`). Era la riga «Avatar»
            # (due film, nessuna keyword in comune): senza tema non aveva nome e spariva; con
            # Cameron e la casa di produzione nella testa il nome e' un fatto verificabile.
            if not sh.tema:
                # TICKET 43 — una riga nata da un blueprint strutturale (X_struct) ha il nome del
                # suo concetto: la guardia misura quel nome come tutti gli altri.
                if getattr(sh, "_concetto_struct", None) is not None and getattr(
                        sh, "_concetto_label", None):
                    _cn_cs = _conferme_nome_testa(sh)
                    sh._conferme = int(_cn_cs.conferme)
                    if confermato(int(_cn_cs.conferme), int(_cn_cs.valutabili),
                                  int(_cn_cs.ignoti)):
                        _tenute.append(sh)
                        _debug_cluster("testa-struct-ok", nome=str(sh._concetto_label),
                                       conf=int(_cn_cs.conferme), val=int(_cn_cs.valutabili),
                                       ign=int(_cn_cs.ignoti), cat=str(sh.catalog_id))
                    else:
                        _scartate_testa += 1
                        _ripescabili.append((-_cn_cs.conferme, _ord, sh))
                        _debug_cluster("testa-scarto-struct", nome=str(sh._concetto_label),
                                       conf=int(_cn_cs.conferme), val=int(_cn_cs.valutabili),
                                       ign=int(_cn_cs.ignoti))
                    continue
                _entry_s, _n_s, _v_s = _voce_dal_fatto(sh)
                if _entry_s is not None:
                    sh._conferme = int(_n_s)
                    sh._voce_strutturale = _entry_s.nome
                    _tenute.append(sh)
                    continue
                _scartate_testa += 1
                continue
            _cn_prev = _conferme_nome_testa(sh)
            _conf = int(_cn_prev.conferme)
            sh._conferme = int(_conf)
            if confermato(int(_conf), int(_cn_prev.valutabili), int(_cn_prev.ignoti)):
                _tenute.append(sh)
            else:
                _scartate_testa += 1
                _ripescabili.append((-_conf, _ord, sh))
                _debug_cluster("testa-scarto", nome=str(getattr(sh, "_concetto_label", None) or _nome_previsto(sh) or "?"),
                               conf=int(_conf), val=int(_cn_prev.valutabili), ign=int(_cn_prev.ignoti))
        if _scartate_testa:
            _debug_cluster("testa-non-conferma", scartate=_scartate_testa, tenute=len(_tenute),
                           testa=[_testa_min, _testa_n])
        eligible_cands = _tenute
        if _tenute:
            _debug_cluster("righe-dopo-testina", righe=[
                (str(getattr(sh, "_concetto_label", None) or _nome_previsto(sh) or "?"),
                 len(sh.seeds_indices), int(getattr(sh, "_conferme", 0) or 0),
                 "struct" if getattr(sh, "_concetto_struct", None) is not None else "kw")
                for sh in _tenute])
        # TICKET 58 (G20) — LA REGOLA DELLE RIGHE A UN SEME, applicata PRIMA del selettore:
        # un candidato con UN solo seme che non ha titolo (`un_seme_ammesso`) non entra in
        # selezione: `library` mai, `watched` solo su mezzo freddo, `liked` solo se il medium ha
        # meno di 6 righe, mai contenitori larghi (Thriller, Harem, ...). `loved` resta sempre.
        if eligible_cands:
            _n_righe_med: dict[str, int] = {}
            for _sh_g in eligible_cands:
                if len(_sh_g.seeds_indices) >= 2:
                    _n_righe_med[_sh_g.medium] = _n_righe_med.get(_sh_g.medium, 0) + 1
            _tenute_u: list[Shelf] = []
            for _sh_g in eligible_cands:
                if len(_sh_g.seeds_indices) == 1:
                    _i_g = int(_sh_g.seeds_indices[0])
                    _t_g = (_tipo_segnale(spec_validi[_i_g])
                            if 0 <= _i_g < len(spec_validi) else "watched")
                    _lab_g_u = str(getattr(_sh_g, "_concetto_label", None)
                                   or getattr(_sh_g, "nome", "") or "")
                    _rg_med = int(_n_righe_med.get(_sh_g.medium, 0))
                    if not un_seme_ammesso(_t_g, _lab_g_u, _rg_med):
                        _debug_cluster("un-seme-scartato", nome=_lab_g_u, tipo=_t_g,
                                       righe_medium=_rg_med)
                        continue
                _tenute_u.append(_sh_g)
            eligible_cands = _tenute_u
        if not eligible_cands:
            # Nessuna riga con la testa che conferma: il ripescaggio (sotto) e le mini-righe
            # tengono in piedi il profilo.
            _debug_cluster("nessuna-riga-confermata", scartate=_scartate_testa)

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
                    # TICKET 43/45: il bonus di NOVITA' vale per OGNI concetto nuovo — anche
                    # quello strutturale di `X_struct` (prima solo `_concetto_col`): senza, una
                    # riga di concetto strutturale con pochi semi perdeva sempre il confronto sul
                    # guadagno marginale e veniva fermata da `SELEZIONE_TAU_STOP`.
                    novelty=(
                        float(_param("NOVITA_CONCETTO", 0.06))
                        if (getattr(sh, "_concetto_col", None) is not None
                            or getattr(sh, "_concetto_struct", None) is not None) else 0.0
                    ),
                    is_struct=bool(getattr(sh, "_concetto_struct", None) is not None),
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

        _debug_cluster("selezione", candidati=len(eligible_cands), scelti=len(selected_pos),
                       nomi=[(str(getattr(x, "_concetto_label", None) or x.nome or "?"),
                              len(x.seeds_indices)) for x in eligible_cands])
        selected_pos_set = set(selected_pos)
        chosen = [eligible_cands[p] for p in selected_pos]
        _debug_cluster("selezione-scelti", nomi=[
            (str(getattr(x, "_concetto_label", None) or x.nome or "?"),
             len(x.seeds_indices), str(x.catalog_id),
             "struct" if getattr(x, "_concetto_struct", None) is not None else "kw")
            for x in chosen])
        if _concetti_stima:
            _concetti_stima["scelti"] = sum(
                1 for sh in chosen if getattr(sh, "_concetto_col", None) is not None)
        for sh in chosen:
            covered_seeds.update(sh.seeds_indices)

        # IL RIPESCAGGIO A GRADINI (ticket 08, punto b). Se dopo la selezione il profilo resta
        # sotto il pavimento, le righe rientrano in due gradini: PRIMA quelle che la guardia sulla
        # testa ha scartato, in ordine di conferme decrescenti (2 su 5, poi 1 su 5); POI le
        # candidate che il selettore greedy non ha preso, nel suo stesso ordine. Si riempie FINO AL
        # PAVIMENTO, non fino a `n`: meglio una riga debole che un buco, peggio un profilo pieno di
        # righe deboli. Una riga che condivide semi con una gia' scelta non rientra (sarebbe la
        # stessa riga due volte).
        # Il secondo gradino non era nel ticket: il ticket dava per scontato che il profilo corto
        # venisse dalla guardia, ma sul banco dei 40 profili 5 restano sotto le 12 righe anche con
        # la guardia permissiva, perche' il selettore si ferma su `SELEZIONE_TAU_STOP`.
        if _applica_testa:
            _pavimento = int(_param("RIGHE_PAVIMENTO", 12)) if _paracadute else 0
            if medium is not None:
                _pavimento = min(6, _pavimento)
            _posti = min(_pavimento, int(n)) - len(chosen)
            if _posti > 0:
                _selezionati = {id(sh) for sh in chosen}
                _pool: list[Shelf] = [t[2] for t in sorted(_ripescabili, key=lambda t: (t[0], t[1]))]
                _pool += [
                    sh for sh in eligible_cands
                    if id(sh) not in _selezionati and not getattr(sh, "is_miniriga", False)
                ]
                _ripescate = 0
                _semi_occupati: set[int] = set()
                for _sh in chosen:
                    _semi_occupati.update(int(_i) for _i in _sh.seeds_indices)
                for _sh in _pool:
                    if _ripescate >= _posti:
                        break
                    if id(_sh) in _selezionati:
                        continue
                    if any(int(_i) in _semi_occupati for _i in _sh.seeds_indices):
                        continue
                    _sh._ripescata = True
                    chosen.append(_sh)
                    _semi_occupati.update(int(_i) for _i in _sh.seeds_indices)
                    covered_seeds.update(_sh.seeds_indices)
                    _selezionati.add(id(_sh))
                    _ripescate += 1
                if _ripescate:
                    _debug_cluster("ripescaggio-pavimento", ripescate=_ripescate,
                                   righe=len(chosen), pavimento=_pavimento)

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
    if diagnostica is not None and _concetti_stima:
        diagnostica["concetti_yield"] = dict(_concetti_stima)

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
    # Quanti titoli della testa entrano nell'evidenza della tassonomia. Era
    # `NAMING_KW_TOP_TITOLI`, ritirato col ticket 12 insieme alla Regola 1: la tassonomia ha il suo
    # metro (`TASSONOMIA_COPERTURA_TITOLI_MIN`), e il numero che le serve e' questo.
    n_top_kw = _NAMING_TITOLI_TESTA
    fasce_arr = getattr(engine, "fasce", None)
    if fasce_arr is None:
        vot_meta = meta.get("VOT")
        if vot_meta is not None and len(vot_meta) == engine.n:
            fasce_arr = K.fasce(vot_meta)

    def _nomina(righe: list[Shelf]) -> list[Shelf]:
        """Nomina le righe servite e ritorna quelle rimaste SENZA nome (>= 2 semi).

        E' una funzione e non un blocco lineare perche' il pavimento ha bisogno di DUE giri: la
        guardia ammette righe che la nomina finale non sa nominare (nessuna etichetta confermata
        dalla testa), e senza un secondo giro il pavimento resta bucato — era il difetto latente
        trovato dalla review 2B (§3.4). La funzione e' idempotente: ricalcola tutto da capo.
        """
        props: list[tuple[tuple[int, float, float, float, int], Shelf, dict[str, Any]]] = []
        for idx_pos, sh in enumerate(righe):
            sh.solo_watchlist = _scaffale_solo_watchlist(sh, spec_validi)
            if getattr(sh, "is_miniriga", False) or not sh.seeds_indices:
                continue
            titoli_kws: list[set[str]] = []
            titoli_fasce: list[int] = []
            titoli_coll: list[int] = []
            titoli_testi: list[str] = []
            titoli_rows: list[int] = []
            if X_kw_naming is not None:
                # LA TESTA DELLA SAGA E' DI 12 TITOLI (ticket 14), non di 8: la regola chiede almeno
                # `SAGA_RIGA_MIN_TITOLI` capitoli della stessa collezione, e su una riga da 8 titoli
                # non potrebbe mai contarne piu' di 8. Le keyword/fasce restano sugli 8 titoli della
                # tassonomia (`_NAMING_TITOLI_TESTA`): sono due misure diverse, non una svista.
                n_coll = max(n_top_kw, int(_param("SAGA_RIGA_MIN_TITOLI", 6)) * 2)
                for tit in sh.titoli[:n_coll]:
                    r_t = engine.row_of.get(tit.get("key", ""))
                    if r_t is not None and 0 <= int(r_t) < engine.n:
                        ri = int(r_t)
                        if len(titoli_kws) < n_top_kw:
                            titoli_kws.append(_get_member_kws(ri, kw_names_naming, X_kw_naming))
                            titoli_rows.append(ri)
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
                tema=sh.tema,
                dirs_arr=meta.get("DIR"),
                comps_map=_studi_map,
                titoli_rows=titoli_rows,
                qualificatore=getattr(sh, "_qualificatore", None),
                generi_arr=_generi_arr,
            )
            # la riga ripescata e' l'eccezione dichiarata al contratto del nome (vedi
            # `assegna_etichetta_cluster`): il ripescaggio esiste per non bucare la home.
            ev_sh["ripescata"] = bool(getattr(sh, "_ripescata", False))
            # TICKET 43 — IL CONCETTO STRUTTURALE CHE DA' IL NOME (se la riga nasce da un
            # blueprint di `X_struct`): il nome e' il nome del concetto, verificato sul predicato.
            ev_sh["concetto_struct"] = (
                str(getattr(sh, "_concetto_label", "") or "") or None
                if getattr(sh, "_concetto_struct", None) is not None else None
            )
            # TICKET 43 — LO STRATO CHE LA NOMINA LEGGE E' QUELLO DELLA TESTA (`strato_riga`):
            # `anime_pct` diventa il booleano della testa servita (0.0/1.0), non la quota dei semi.
            # Era la doppia definizione che faceva uscire `broad` nudi dal ramo `tema` (4 righe
            # nel giro 10: il dump diceva live, il codice leggeva anime_pct 0.82).
            if bool(_param("STRATO_DA_TESTA", True)):
                ev_sh["anime_pct"] = 1.0 if bool(getattr(sh, "anime", False)) else 0.0
            _, fonte_p, conf_p, _ = assegna_etichetta_cluster(ev_sh)
            prio_key = (
                1 if fonte_p in FONTI_NOMINATE else 0,
                float(conf_p),
                float(getattr(sh, "weighted_support", float(sh.size))),
                float(sh.consistenza),
                -idx_pos,
            )
            props.append((prio_key, sh, ev_sh))

        props.sort(key=lambda item: item[0], reverse=True)
        usati: set[str] = {
            c.nome for c in righe if getattr(c, "is_miniriga", False) and c.nome
        }
        for _, sh, ev_sh in props:
            _diag_fin: dict[str, object] = {}
            nome_fin, fonte_fin, conf_fin, entry_fin = assegna_etichetta_cluster(
                ev_sh, nomi_gia_usati=usati, diag=_diag_fin
            )
            sh.nome = nome_fin
            sh.nome_display = nome_fin
            sh.nome_fonte = fonte_fin
            sh.confidenza = round(float(conf_fin), 3)
            sh.matched_entry = entry_fin.nome if entry_fin is not None else None
            # QUALE CANALE HA DATO IL NOME (ticket 21): `struttura` = il fatto (regista/studio),
            # `tema`/`tassonomia` con arricchimento = la keyword. Serve alla misura (la copertura
            # di ogni voce e' un numero che il report deve portare) e alla diagnosi: senza, una
            # riga provata dal regista e' indistinguibile da una provata da un tag.
            sh._voce_strutturale = (
                str(_diag_fin.get("voce")) if _diag_fin.get("regola") == "struttura" else None
            )
            usati.add(nome_fin)

        # IL FORMATO E' UN PREFISSO, NON UN CONCORRENTE (ticket 16, punto 2). Il formato non puo'
        # piu' vincere la gara dei nomi (lo esclude `assegna_etichetta_cluster`), ma non si perde:
        # quando la testa E' anime (>= `FORMATO_PREFISSO_QUOTA` dei primi `RIGA_TESTA_N` titoli), il
        # nome lo dice come prefisso `Anime · <Tema>`. In modo anime (tutta la home e' anime, filtro
        # `only` a monte) non si mette: sarebbe su ogni riga.
        if anime_flags is not None and not modo_anime:
            _n_pref = int(_param("RIGA_TESTA_N", 5))
            for sh in righe:
                if getattr(sh, "is_miniriga", False) or sh.nome_fonte not in FONTI_NOMINATE:
                    continue
                if sh.nome_fonte == "saga" or not sh.titoli:
                    continue  # la saga e' un fatto: il formato non la qualifica
                _rows_t: list[int] = []
                for _t in sh.titoli[:_n_pref]:
                    _r = engine.row_of.get(str((_t or {}).get("key") or ""))
                    if _r is not None and 0 <= int(_r) < len(anime_flags):
                        _rows_t.append(int(_r))
                if not _rows_t:
                    continue
                _quota = float(np.mean([bool(anime_flags[r]) for r in _rows_t]))
                _nuovo = nome_con_prefisso_formato(
                    sh.nome or "", _quota, sh.tema, modo_anime=modo_anime,
                )
                if _nuovo != (sh.nome or ""):
                    sh.nome = _nuovo
                    sh.nome_display = _nuovo
        # ==========================================================================================
        # IL NUMERO DEL NOME SERVITO (ticket 24)
        # ==========================================================================================
        # La guardia ha misurato il nome PREVISTO, prima della deduplica, dell'arricchimento
        # tassonomico e del prefisso di formato: se la nomina e' finita su un'altra parola, il campo
        # `conferme` deve seguire la parola vera o il dump torna a dichiarare un numero che il nome
        # non mostra (era il buco: 72 righe su 491). Qui si ricalcola UNA volta, sul nome che si
        # serve, con la stessa funzione dell'audit (`conferme_del_nome`). E se quel nome non e'
        # confermato dalla testa, la riga non ha un nome onesto: si ripiega e la riga esce — la
        # regola del giro 3 («se il nome non e' confermato la riga non esce»), applicata dove il nome
        # si conosce davvero. Esenzioni dichiarate: la SAGA (fatto esatto: la collezione) e la riga
        # RIPESCATA (l'eccezione del ticket 08, rientra per non bucare la home).
        # IL CONTRATTO VALE QUANDO L'INTERRUTTORE E' ACCESO (ticket 09): con `RIGHE_DA_TEMA=False`
        # la guardia e' spenta, e spegnere ANCHE il diritto al nome vorrebbe dire servire solo
        # mini-righe. La degradazione dichiarata resta quella di prima.
        # LE VARIANTI DI NOME VERIFICATE (ticket 27, punto 3): ogni riga porta 1-3 nomi, e TUTTI
        # passano il cancello unico sulla testa attuale (>= RIGA_TESTA_MIN). Il rotatore potra'
        # scegliere fra queste; nessuna variante non verificata puo' esistere.
        _varianti_riga: dict[int, list[str]] = {}
        if X_kw_naming is not None and _applica_testa:
            _usati_fin: set[str] = {
                str(sh.nome) for sh in righe
                if str(sh.nome_fonte) in FONTI_NOMINATE
            }
            for sh in righe:
                if getattr(sh, "is_miniriga", False) or not sh.seeds_indices:
                    continue
                if sh.nome_fonte not in FONTI_NOMINATE or sh.nome_fonte == "saga":
                    continue
                _kws_fin: list[set[str]] = []
                _dirs_fin: list[int] = []
                _comps_fin: list[set[int]] = []
                _anni_fin: list[int] = []
                _toni_fin: list[float] = []
                _gen_fin: list[int] = []
                _ad_fin: list[bool] = []
                _ani_fin: list[bool] = []
                _ling_fin: list[str | None] = []
                _paes_fin: list[str | None] = []
                _tono_n = getattr(engine, "tono", None)
                for _t in (sh.titoli or [])[: int(_param("RIGA_TESTA_N", 5))]:
                    _r = engine.row_of.get(str((_t or {}).get("key") or ""))
                    if _r is None:
                        continue
                    _rr = int(_r)
                    _kws_fin.append(_get_member_kws(_rr, kw_names_naming, X_kw_naming))
                    _dirs_fin.append(
                        int(meta["DIR"][_rr])
                        if meta.get("DIR") is not None and _rr < len(meta["DIR"]) else 0
                    )
                    _comps_fin.append(set(int(x) for x in _studi_map.get(_rr, ())))
                    _anni_fin.append(int(years[_rr]) if years is not None and _rr < len(years) else 0)
                    _toni_fin.append(
                        float(_tono_n[_rr]) if _tono_n is not None and _rr < len(_tono_n)
                        else float("nan")
                    )
                    _gen_fin.append(int(_generi_arr[_rr])
                                    if _generi_arr is not None and _rr < len(_generi_arr) else 0)
                    _ad_fin.append(bool(_adulto_arr[_rr])
                                   if _adulto_arr is not None and _rr < len(_adulto_arr) else False)
                    if _anime_arr is not None:
                        _ani_fin.append(bool(_anime_arr[_rr]) if _rr < len(_anime_arr) else False)
                    if extra_info_naming:
                        _ex_f = extra_info_naming.get(engine.keys[_rr], {}) if 0 <= _rr < len(engine.keys) else {}
                        _ling_fin.append(_ex_f.get("orig_lang"))
                        _paes_fin.append(_ex_f.get("orig_country"))
                _t_ani_f = _ani_fin if _anime_arr is not None else None
                _t_ling_f = _ling_fin if extra_info_naming else None
                _t_paes_f = _paes_fin if extra_info_naming else None
                _cn_fin = conferme_del_nome(sh.nome, _kws_fin, _dirs_fin, _comps_fin,
                                            _anni_fin, _toni_fin, _gen_fin, _ad_fin,
                                            ammetti_animazione=(bool(getattr(sh, "anime", False)) or None),
                                            testa_anime=_t_ani_f, testa_lingue=_t_ling_f,
                                            testa_paesi=_t_paes_f)
                sh._conferme = int(_cn_fin.conferme)
                sh._nomi_varianti = varianti_verificate(
                    str(sh.nome), sh.tema or (),
                    testa_kws=_kws_fin, testa_dirs=_dirs_fin, testa_comps=_comps_fin,
                    testa_anni=_anni_fin, testa_tono=_toni_fin,
                    testa_generi=_gen_fin, testa_adulto=_ad_fin,
                    testa_anime=_t_ani_f, testa_lingue=_t_ling_f, testa_paesi=_t_paes_f,
                    stratum=strato_di(sh.medium, 1.0 if getattr(sh, "anime", False) else 0.0),
                    nomi_gia_usati=_usati_fin, massimo=int(_param("NAMING_VARIANTI_MAX", 3)),
                )
                _ok_fin = bool(getattr(sh, "_ripescata", False)) or confermato(
                    int(_cn_fin.conferme), int(_cn_fin.valutabili), int(_cn_fin.ignoti))
                if _ok_fin:
                    continue
                # IL NOME RIFIUTATO NON PORTA VIA LA RIGA: si scende al TEMA SUCCESSIVO (ticket 22,
                # punto 3: «il nome va rifiutato a favore del tema successivo, non forzato»).
                # Stessa regola di tutti: etichetta in mappa, lift ammesso, nome non gia' usato,
                # e conferma sul nome (non sul tema). Se nessun tema della riga regge, la riga esce.
                _nome_scartato = sh.nome
                _alt: tuple[str, ConfermeNome] | None = None
                _strato_fin = strato_di(sh.medium, 1.0 if getattr(sh, "anime", False) else 0.0)
                for _k_alt, _c_alt, _col_alt, _idf_alt in (sh.tema or ()):
                    _lab = ETICHETTE_KW.get(str(_k_alt))
                    # TICKET 39.3 — il ripiego sul tema successivo non riapre il buco del broad nudo
                    # dal ramo tassonomia/tema (era il residuo rimasto dopo il giro 8).
                    from graph.tassonomia import largo_nudo as _largo_alt
                    if (_lab and _largo_alt(str(_k_alt), _strato_fin)
                            and bool(_param("NOME_RIPIEGO_LARGO_VIETATO", True))):
                        continue
                    if not _lab or _lab in _usati_fin or not nome_ammesso_dal_lift(
                            str(_lab), stratum=_strato_fin, testa_kws=_kws_fin):
                        continue
                    _cn_alt = conferme_del_nome(str(_lab), _kws_fin, _dirs_fin, _comps_fin,
                                                _anni_fin, _toni_fin, _gen_fin, _ad_fin,
                                                ammetti_animazione=(bool(getattr(sh, "anime", False)) or None),
                                                testa_anime=_t_ani_f, testa_lingue=_t_ling_f,
                                                testa_paesi=_t_paes_f)
                    if confermato(int(_cn_alt.conferme), int(_cn_alt.valutabili), int(_cn_alt.ignoti)):
                        _alt = (str(_lab), _cn_alt)
                        break
                if _alt is not None:
                    _usati_fin.discard(_nome_scartato)
                    _usati_fin.add(_alt[0])
                    sh.nome = _alt[0]
                    sh.nome_display = _alt[0]
                    sh.nome_fonte = "tema"
                    sh.matched_entry = None
                    sh._voce_strutturale = None
                    sh._conferme = int(_alt[1].conferme)
                    sh._nome_ripiegato = True
                    _debug_cluster("nome-ripiegato-sul-tema-successivo", scartato=_nome_scartato,
                                   preso=_alt[0], conferme=int(_alt[1].conferme))
                    continue
                sh.nome = _format_fallback(
                    [str((_t or {}).get("titolo") or (_t or {}).get("key") or "")
                     for _t in (sh.titoli or [])[:2]],
                    bool(sh.solo_watchlist),
                )
                sh.nome_display = sh.nome
                sh.nome_fonte = "perche_hai_visto"
                sh.matched_entry = None
                sh._voce_strutturale = None
                _debug_cluster("nome-non-confermato-dopo-la-nomina", nome=_nome_scartato,
                               conferme=int(_cn_fin.conferme),
                               valutabili=int(_cn_fin.valutabili))
        return [
            sh for sh in righe
            if not getattr(sh, "is_miniriga", False)
            and len(sh.seeds_indices) >= 2
            and sh.nome_fonte not in FONTI_NOMINATE
        ]

    _senza_nome_fin = _nomina(chosen)
    if not _applica_testa:
        # senza catalogo (o con `RIGHE_DA_TEMA=False`) la verifica del tema non esiste: le righe
        # restano dove sono, e' la degradazione dichiarata.
        _senza_nome_fin = []

    # LA VERIFICA DOPO LA NOMINA FINALE (ticket 08, punto a). La guardia sulla testa gira prima
    # della nomina, e la nomina finale — che conosce `nomi_gia_usati` — poteva ripiegare su
    # `perche_hai_visto` una riga gia' ammessa: sul banco del giro 1 era «Altri come Il bambino
    # nella valigia» di `33_random`, l'unica riga servita senza nome. Una riga di due o piu' semi
    # senza nome non si serve: i suoi semi tornano nel pool e, se sono `loved`/`liked`, prendono la
    # loro mini-riga. (Le righe da UN seme sono mini-righe mascherate: restano.)
    # Vale solo quando la verifica del tema e' attiva: senza catalogo (o con `RIGHE_DA_TEMA=False`)
    # nessuna riga puo' avere il nome dal tema, e scartarle tutte vorrebbe dire servire solo
    # mini-righe. La degradazione dichiarata e' quella di prima: si serve quello che si sa dire.
    _senza_nome_fin = [
        sh for sh in chosen
        if not getattr(sh, "is_miniriga", False)
        and len(sh.seeds_indices) >= 2
        and sh.nome_fonte not in FONTI_NOMINATE
    ] if _applica_testa else []
    if _senza_nome_fin:
        _via = {id(sh) for sh in _senza_nome_fin}
        chosen = [sh for sh in chosen if id(sh) not in _via]
        # i semi di una riga non servita tornano nel pool: `covered_seeds` non li copre piu'
        _ancora = {int(i_) for sh in chosen for i_ in sh.seeds_indices}
        covered_seeds &= _ancora
        _debug_cluster("righe-scartate-dopo-la-nomina", scartate=len(_senza_nome_fin),
                       restano=len(chosen))

    # IL PAVIMENTO SI RIFA' DOPO LA NOMINA (ticket 08 + 19, review 2B §3.4). La guardia e il
    # ripescaggio lavorano PRIMA che si sappia quali righe hanno davvero un nome: con il contratto
    # del nome (ticket 20) le righe ammesse ma non nominabili vengono tolte QUI, e senza un secondo
    # giro il pavimento appena raggiunto torna sotto (sul profilo reale: film 5 righe su un
    # pavimento di 6). Si riammettono le candidate scartate, con la stessa regola dei semi
    # disgiunti, e si rinominano con il giro di ripescaggio (`_ripescata` -> nome dal tema anche se
    # la testa non conferma 3 su 5: l'eccezione dichiarata).
    if _applica_testa and _paracadute and int(_param("RIGHE_PAVIMENTO", 12)) > 0:
        _pav2 = int(_param("RIGHE_PAVIMENTO", 12))
        if medium is not None:
            _pav2 = min(6, _pav2)
        _posti2 = min(_pav2, int(n)) - len(chosen)
        if _posti2 > 0:
            _ids = {id(sh) for sh in chosen}
            _pool2: list[Shelf] = [t[2] for t in sorted(_ripescabili, key=lambda t: (t[0], t[1]))]
            _pool2 += [
                sh for sh in eligible_cands
                if id(sh) not in _ids and not getattr(sh, "is_miniriga", False)
            ]
            _semi2: set[int] = {int(i_) for sh in chosen for i_ in sh.seeds_indices}
            _aggiunte: list[Shelf] = []
            for _sh in _pool2:
                if len(_aggiunte) >= _posti2:
                    break
                if id(_sh) in _ids:
                    continue
                if any(int(_i) in _semi2 for _i in _sh.seeds_indices):
                    continue
                _sh._ripescata = True
                _aggiunte.append(_sh)
                _ids.add(id(_sh))
                _semi2.update(int(_i) for _i in _sh.seeds_indices)
                covered_seeds.update(_sh.seeds_indices)
            if _aggiunte:
                chosen = chosen + _aggiunte
                _restano_senza = _nomina(chosen)
                if _restano_senza:
                    _via2 = {id(sh) for sh in _restano_senza}
                    chosen = [sh for sh in chosen if id(sh) not in _via2]
                    _ancora2 = {int(i_) for sh in chosen for i_ in sh.seeds_indices}
                    covered_seeds &= _ancora2
                _debug_cluster("ripescaggio-dopo-la-nomina", aggiunte=len(_aggiunte),
                               restano=len(chosen), pavimento=_pav2)

    # ==========================================================================================
    # TICKET 45 (G11-4) — STADIO A: L'ORFANO FORTE ENTRA IN UNA RIGA CHE ESISTE GIA'
    # ==========================================================================================
    # PERCHE' ESISTE. Un seme `loved`/`liked` che nessuna riga copre e' il buco piu' caro: il
    # profilo vero ne aveva 31 su 60, e quasi tutti erano titoli che il NOME di una riga gia'
    # servita conferma (*Overlord* porta `isekai`, *Scrubs* porta `hospital`/`doctor`: la riga
    # «Medical drama» esiste gia'). L'assorbimento e' la mossa meno inventiva che esista: il seme
    # entra fra i semi della riga, la riga si ri-cammina con quel seme in piu', e si ri-verifica
    # la testa con lo stesso predicato di sempre. Se la testa non regge (un FALSE o un IGNOTO
    # nei primi 5, o meno di `RIGA_LEN_MIN` titoli) si torna indietro e non e' successo niente.
    # NON tocca il grafo, non tocca `raccomanda_multi`, non inventa nomi: aggiunge un seme a una
    # riga e riprova.
    _assorb_stadio_a = int(_param("ORFANI_ASSORBIMENTO", 1))
    if (bool(_param("ORFANI_STADIO_A", True)) and _applica_testa and _assorb_stadio_a > 0
            and chosen and _Xriordino is not None):
        from graph.tassonomia import (
            parti_del_nome as _Tparti_a,
            prova_del_nome as _Tprova_a,
            _struttura_del_titolo as _Tstrutt_a,
            QUALIFICATORI_PER_LABEL as _Tqual_a,
        )

        def _verd_struttura_nome(nome: str, row: int,
                                 ammetti_anim: bool | None) -> tuple[int, bool]:
            """`(verdetto, struttura_compatibile)` del NOME su UN titolo del canone (ticket 50).

            `verdetto`: `1` = il titolo conferma il nome, `0` = lo smentisce, `-1` = IGNOTO (il tag
            TMDB manca: nessuna keyword, nessun fatto, e il predicato non e' di sola struttura).
            `struttura_compatibile`: NESSUNA clausola strutturale del nome e' VIOLATA su questo
            titolo. E' la differenza che il G45 confondeva: *Overlord* senza la keyword `isekai`
            ha verdetto `-1` ma struttura compatibile; un titolo con un `forbid_genre` violato no.
            """
            _kw = _get_member_kws(int(row), _kw_riordino[0], _Xriordino)
            _kw_seme = _kw
            _d = int(_dirs_arr[int(row)]) if _dirs_arr is not None and int(row) < len(_dirs_arr) else 0
            _c = set(int(x) for x in _studi_map.get(int(row), ()))
            _a = int(years[int(row)]) if years is not None and int(row) < len(years) else 0
            _tv = (float(_tono_arr_p[int(row)]) if _tono_arr_p is not None
                   and int(row) < len(_tono_arr_p) else float("nan"))
            _g = (int(_generi_arr[int(row)]) if _generi_arr is not None
                  and int(row) < len(_generi_arr) else 0)
            _ad = (bool(_adulto_arr[int(row)]) if _adulto_arr is not None
                   and int(row) < len(_adulto_arr) else False)
            _an_a = ([bool(_anime_arr[int(row)]) if int(row) < len(_anime_arr) else False]
                     if _anime_arr is not None else None)
            _ex_a = (extra_info_naming.get(engine.keys[int(row)], {})
                     if extra_info_naming and 0 <= int(row) < len(engine.keys) else None)
            _lg_a = [_ex_a.get("orig_lang")] if _ex_a is not None else None
            _ct_a = [_ex_a.get("orig_country")] if _ex_a is not None else None
            _cn = conferme_del_nome(nome, [_kw_seme], [_d], [_c], [_a], [_tv], [_g], [_ad],
                                    ammetti_animazione=ammetti_anim,
                                    testa_anime=_an_a, testa_lingue=_lg_a, testa_paesi=_ct_a)
            if int(_cn.conferme) == 1:
                _verd = 1
            elif int(_cn.ignoti) == 1 and int(_cn.valutabili) == 0:
                _verd = -1
            else:
                _verd = 0
            _ton_a = _tv if _tv == _tv else None
            _compat = True
            for _parte_a in _Tparti_a(nome):
                if _parte_a in _Tqual_a:
                    continue          # un qualificatore (anni '90, cupi) non e' una clausola
                _pr_a = _Tprova_a(_parte_a)
                if _pr_a is None or _pr_a.vuota:
                    continue
                if int(_Tstrutt_a(
                    _pr_a, kws_t=set(_kw), genere=_g, adulto=_ad, tono_t=_ton_a,
                    anime_t=(bool(_an_a[0]) if _an_a else None),
                    lingua_t=(_lg_a[0] if _lg_a else None),
                    paese_t=(_ct_a[0] if _ct_a else None),
                    lingua_nota=_lg_a is not None, paese_noto=_ct_a is not None,
                )) == 0:
                    _compat = False
                    break
            return _verd, _compat

        def _conferma_titolo_nome(nome: str, row: int, ammetti_anim: bool | None) -> int:
            """`1` = il titolo conferma il nome, `0` = lo smentisce, `-1` = IGNOTO (ticket 45)."""
            _kw = _get_member_kws(int(row), _kw_riordino[0], _Xriordino)
            _d = int(_dirs_arr[int(row)]) if _dirs_arr is not None and int(row) < len(_dirs_arr) else 0
            _c = set(int(x) for x in _studi_map.get(int(row), ()))
            _a = int(years[int(row)]) if years is not None and int(row) < len(years) else 0
            _tv = (float(_tono_arr_p[int(row)]) if _tono_arr_p is not None
                   and int(row) < len(_tono_arr_p) else float("nan"))
            _g = (int(_generi_arr[int(row)]) if _generi_arr is not None
                  and int(row) < len(_generi_arr) else 0)
            _ad = (bool(_adulto_arr[int(row)]) if _adulto_arr is not None
                   and int(row) < len(_adulto_arr) else False)
            _an_a = ([bool(_anime_arr[int(row)]) if int(row) < len(_anime_arr) else False]
                     if _anime_arr is not None else None)
            _ex_a = (extra_info_naming.get(engine.keys[int(row)], {})
                     if extra_info_naming and 0 <= int(row) < len(engine.keys) else None)
            _lg_a = [_ex_a.get("orig_lang")] if _ex_a is not None else None
            _ct_a = [_ex_a.get("orig_country")] if _ex_a is not None else None
            _cn = conferme_del_nome(nome, [_kw], [_d], [_c], [_a], [_tv], [_g], [_ad],
                                    ammetti_animazione=ammetti_anim,
                                    testa_anime=_an_a, testa_lingue=_lg_a, testa_paesi=_ct_a)
            if int(_cn.conferme) == 1:
                return 1
            if int(_cn.ignoti) == 1 and int(_cn.valutabili) == 0:
                return -1
            return 0

        # I VICINI DIRETTI in `W_aff` e i primi 12 titoli di ogni riga (ticket 50): servono a
        # distinguere «il tag manca» da «il titolo non c'entra niente».
        _min_vic_a = int(_param("ORFANI_STADIO_A_VICINI_TOP12", 4))
        _Waff_a = W_aff if W_aff is not None else carica_matrice_affinita()
        _vicini_a: dict[int, dict[int, float]] = {}

        def _nbr_a(row: int) -> dict[int, float]:
            _n = _vicini_a.get(int(row))
            if _n is None:
                _l_a, _h_a = _Waff_a.indptr[int(row)], _Waff_a.indptr[int(row) + 1]
                _n = {int(_cc): float(_ww) for _cc, _ww in
                      zip(_Waff_a.indices[_l_a:_h_a], _Waff_a.data[_l_a:_h_a])}
                _vicini_a[int(row)] = _n
            return _n

        _top12_a: list[set[int]] = []
        for _sh in chosen:
            _t12: set[int] = set()
            for _k_t in (getattr(_sh, "top20_keys", ()) or ())[:12]:
                _r_t = engine.row_of.get(str(_k_t))
                if _r_t is not None:
                    _t12.add(int(_r_t))
            _top12_a.append(_t12)

        def _testa_nuova_ok(titoli: Sequence[Mapping[str, Any]], nome: str,
                            ammetti_anim: bool | None) -> tuple[bool, list[dict[str, Any]], int]:
            """Finestra 12 sul nome dato: 0 FALSE e 0 IGNOTI nei primi 5, >= RIGA_LEN_MIN tenuti."""
            _ten: list[Any] = []
            _stati: list[int] = []
            for _t in titoli[: int(_param("FINESTRA_12_SLOT", 20))]:
                _r_t = engine.row_of.get(str((_t or {}).get("key") or ""))
                if _r_t is None:
                    _ten.append(_t)
                    _stati.append(-1)
                    continue
                _st_t = _conferma_titolo_nome(nome, int(_r_t), ammetti_anim)
                if _st_t == 0:
                    continue          # si TOGLIE, non si riordina (come `_filtra_riga_12`)
                _ten.append(_t)
                _stati.append(_st_t)
                if len(_ten) >= 12 and all(_s == 1 for _s in _stati[:5]):
                    break
            if len(_ten) < int(_param("RIGA_LEN_MIN", 8)):
                return False, [], 0
            _testa5 = _stati[: int(_param("RIGA_TESTA_N", 5))]
            if len(_testa5) < min(int(_param("RIGA_TESTA_N", 5)), len(_ten)):
                return False, [], 0
            if any(_s != 1 for _s in _testa5):
                return False, [], 0          # 0 FALSE / 0 UNKNOWN nei primi 5
            return True, list(_ten), int(sum(1 for _s in _stati[:12] if _s == 1))

        _occ_a = {int(i_) for sh in chosen for i_ in sh.seeds_indices}
        _prio_a = {"loved": 0, "liked": 1}
        _plays_min_a = float(_param("ORFANI_STADIO_A_PLAYS_MIN", 10.0))
        _orf_a: list[tuple[tuple[int, float, int], int]] = []
        for _i in range(len(chiavi)):
            if _i in _occ_a:
                continue
            _m_ta = "series" if chiavi[_i].startswith("tv:") else "movie"
            if medium is not None and _m_ta != medium:
                continue
            _ts = _tipo_segnale(spec_validi[_i])
            if _ts in _prio_a:
                _orf_a.append(((_prio_a[_ts], -float(plays_arr[_i]), _i), _i))
            elif _ts == "watched" and float(plays_arr[_i]) >= _plays_min_a:
                # TICKET 50 (G13-4): anche un `watched` con molti replay e' un seme forte — *Overlord*
                # (47 play) era il caso simbolo del G45 e restava orfano perche' `watched` non
                # entrava nemmeno fra i candidati dello Stadio A.
                _orf_a.append(((2, -float(plays_arr[_i]), _i), _i))
        _orf_a.sort(key=lambda x: x[0])
        _debug_cluster("stadio-a-orfani", n=len(_orf_a),
                       lista=[(str(chiavi[int(_i)]),
                               _tipo_segnale(spec_validi[int(_i)])) for _ch, _i in _orf_a[:12]])
        _assorbiti_a = 0
        _assorbiti_ids: set[int] = set()
        for _chi, _i in _orf_a:
            if _assorbiti_a >= _assorb_stadio_a:
                break
            _m_ta = "series" if chiavi[_i].startswith("tv:") else "movie"
            _r_s = int(righe_arr[_i])
            _ts_s = _tipo_segnale(spec_validi[_i]) if 0 <= int(_i) < len(spec_validi) else ""
            _nbr_s = _nbr_a(_r_s)
            # TICKET 50 (G13-4) — LE RIGHE OSPITI, IN ORDINE DI PUNTEGGIO.
            # `struttura_compatibile` e' False -> violazione strutturale: MAI assorbibile.
            # verdetto 1 (TRUE) + un legame nel grafo -> assorbito come sempre (ri-camminata).
            # verdetto <= 0 (tag TMDB mancante: *Overlord* senza `isekai`) MA struttura ok e
            # >= ORFANI_STADIO_A_VICINI_TOP12 vicini diretti fra i primi 12 titoli della riga ->
            # assorbito SOLO in `semi_membri` (copertura, 0 intrusi nei titoli serviti).
            _cand_a: list[tuple[float, bool, Shelf, int]] = []
            _diag_a: list[tuple[str, int, bool, int]] = []
            for _pos_sh, _sh in enumerate(chosen):
                if _sh.medium != _m_ta or getattr(_sh, "is_miniriga", False):
                    continue
                if not _sh.nome or _sh.nome_fonte not in FONTI_NOMINATE:
                    continue
                _verd_s, _compat_s = _verd_struttura_nome(
                    str(_sh.nome), _r_s, bool(getattr(_sh, "anime", False)) or None)
                # TICKET 58 (G20) — `loved` su NOME COMPOSTO `A · B`: basta che il seme confermi
                # UNA parte del nome (es. *Witch Hat Atelier* -> `Magia` di «Isekai · Magia»).
                # Vale SOLO per i `loved` e solo per l'attribuzione passiva in `semi_membri`.
                _parte_loved = False
                if _compat_s and _ts_s == "loved":
                    _parti_l = [_p for _p in _Tparti_a(str(_sh.nome)) if _p not in _Tqual_a]
                    if len(_parti_l) >= 2:
                        for _pl in _parti_l:
                            if _conferma_titolo_nome(
                                _pl, _r_s, bool(getattr(_sh, "anime", False)) or None
                            ) == 1:
                                _parte_loved = True
                                break
                if os.environ.get("YACA_DEBUG_CLUSTER", "") in ("1", "true", "yes"):
                    _t12_d = _top12_a[_pos_sh] if _pos_sh < len(_top12_a) else set()
                    _diag_a.append((str(_sh.nome), int(_verd_s), bool(_compat_s),
                                    sum(1 for _t in _t12_d if _t in _nbr_s)))
                if not _compat_s:
                    continue
                _top12_s = _top12_a[_pos_sh] if _pos_sh < len(_top12_a) else set()
                _hit_top = sum(1 for _t in _top12_s if _t in _nbr_s)
                _w_graph = sum(_nbr_s.get(_t, 0.0) for _t in _top12_s) + sum(
                    _nbr_s.get(int(righe_arr[int(_sx)]), 0.0)
                    for _sx in _sh.seeds_indices if 0 <= int(_sx) < len(righe_arr)
                )
                _amm_a, _dir_a, _sc_a0 = regola_stadio_a(
                    _verd_s, _compat_s, _hit_top, _w_graph, min_vicini_top12=_min_vic_a)
                if (not _amm_a and _parte_loved
                        and _hit_top >= int(_param("ORFANI_STADIO_A_VICINI_LOVED", 1))):
                    _amm_a, _dir_a, _sc_a0 = True, False, float(_w_graph) + float(_hit_top)
                    _debug_cluster("stadio-a-loved-composto", seme=chiavi[int(_i)],
                                   riga=str(_sh.nome), vicini12=int(_hit_top))
                if not _amm_a:
                    continue
                _cand_a.append((_sc_a0, _dir_a, _sh, _hit_top))
            _cand_a.sort(key=lambda _t: -_t[0])
            if _diag_a:
                _debug_cluster("stadio-a-cand", seme=chiavi[int(_i)], righe=_diag_a)
            for _sc_a, _direct_a, _sh, _hit_top_s in _cand_a:
                if _assorbiti_a >= _assorb_stadio_a:
                    break
                if int(_i) in _assorbiti_ids:
                    break
                if not _direct_a:
                    # ASSORBIMENTO IN `semi_membri`: il seme entra fra i semi della riga (copertura)
                    # e la riga NON si ri-cammina — i titoli serviti restano quelli di prima, quindi
                    # 0 intrusi per costruzione.
                    _sh.seeds_indices = list(_sh.seeds_indices) + [int(_i)]
                    _sh.size = len(_sh.seeds_indices)
                    _sh._assorbito = list(getattr(_sh, "_assorbito", ())) + [int(_i)]
                    try:
                        _t_id_b = int(chiavi[_i].split(":")[1]) if ":" in chiavi[_i] else int(_r_s)
                        _me_b = {
                            "tmdbId": _t_id_b, "medium": _m_ta,
                            "titolo": str(titles[_r_s]) if titles is not None else chiavi[_i],
                            "anno": int(years[_r_s]) if years is not None else 0,
                        }
                        _membri_b = list(getattr(_sh, "semi_membri", None) or [])
                        if all(str(x.get("tmdbId")) != str(_me_b["tmdbId"])
                               or str(x.get("medium")) != str(_me_b["medium"])
                               for x in _membri_b):
                            _membri_b.append(_me_b)
                            _sh.semi_membri = _membri_b
                    except Exception:
                        pass
                    covered_seeds.add(int(_i))
                    _assorbiti_ids.add(int(_i))
                    _assorbiti_a += 1
                    _debug_cluster("stadio-a-membri", riga=str(_sh.nome), seme=chiavi[int(_i)],
                                   vicini12=int(_hit_top_s))
                    break
                _semi_u = list(_sh.seeds_indices) + [_i]
                if len(_semi_u) > int(_param("FUSIONE_IMPRONTA_MAX_SEMI", 8)) + 2:
                    continue
                _recs_u = engine.raccomanda_multi(
                    [_semi_riga(_semi_u)], cap=lunghezza_riga, medium=_sh.medium,
                    esclusi=tutti_esclusi, tono=tono, complessita=complessita,
                    anime=[(True if getattr(_sh, "anime", False) else "exclude")
                           if _sh.medium == "movie" else bool(getattr(_sh, "anime", False))],
                    kids=kids, base=r_profilo, base_peso=profilo_peso,
                )[0]
                _tit_u = _diversifica_titoli(
                    engine, _recs_u, lunghezza_riga, titoli_testo=titles,
                    coll_esente=_coll_esente(
                        [int(righe_arr[_s]) for _s in _semi_u if 0 <= _s < len(righe_arr)],
                        meta.get("COLL"), lunghezza_riga,
                    ),
                )
                _ok_u, _tit_ok, _n_veri = _testa_nuova_ok(
                    _tit_u, str(_sh.nome), bool(getattr(_sh, "anime", False)) or None)
                if not _ok_u:
                    continue
                # assorbimento: la riga tiene i suoi semi + l'orfano, e la testa nuova
                _semi_vecchi = list(_sh.seeds_indices)
                _tit_vecchi = list(_sh.titoli or [])
                _top_vecchi = _sh.top20_keys
                _sh.seeds_indices = _semi_u
                _sh.titoli = _tit_ok
                _sh.top20_keys = _top20_keys(_sh.titoli)
                _sh.top10_cands = set(_sh.top20_keys[:10])
                _sh.size = len(_semi_u)
                _sh._assorbito = list(getattr(_sh, "_assorbito", ())) + [int(_i)]
                _sh._conferme = int(_n_veri)
                try:
                    _t_id_a = int(chiavi[_i].split(":")[1]) if ":" in chiavi[_i] else int(_r_s)
                    _me = {
                        "tmdbId": _t_id_a, "medium": _m_ta,
                        "titolo": str(titles[_r_s]) if titles is not None else chiavi[_i],
                        "anno": int(years[_r_s]) if years is not None else 0,
                    }
                    _membri = list(getattr(_sh, "semi_membri", None) or [])
                    if all(str(x.get("tmdbId")) != str(_me["tmdbId"])
                           or str(x.get("medium")) != str(_me["medium"])
                           for x in _membri):
                        _membri.append(_me)
                        _sh.semi_membri = _membri
                except Exception:
                    pass
                covered_seeds.update(_semi_u)
                _assorbiti_ids.add(int(_i))
                _assorbiti_a += 1
                _debug_cluster("stadio-a-assorbito", riga=str(_sh.nome), seme=chiavi[int(_i)],
                               semi=len(_semi_u), veri12=int(_n_veri))
                if _sh.seeds_indices == _semi_vecchi or _sh.titoli == _tit_vecchi:
                    pass
                break
        if _assorbiti_a:
            _debug_cluster("stadio-a", assorbiti=_assorbiti_a, righe=len(chosen))

    # ==========================================================================================
    # I SEMI ORFANI ENTRANO IN UNA RIGA (ticket 23)
    # ==========================================================================================
    # PERCHE' ESISTE. Le righe erano diventate piu' vere ma piu' STRETTE: sul profilo vero i semi
    # coperti erano 10 su 21 nei film e 25 su 41 nelle serie. Cioe' 11 film e 16 serie non
    # finivano in nessuna riga. Il caso simbolo e' *Leon*: e' `library`, porta `neo-noir` (lift
    # 6,49x), ma non e' una «riga a un seme» — e' un seme isolato dentro un profilo da 21, e la
    # mini-riga lo esclude perche' `library` non e' un segnale forte e la quota (3) e' gia' spesa.
    #
    # LA REGOLA E' QUELLA DEL TICKET 17, ESTESA A QUALUNQUE SEME ORFANO (non solo ai profili a un
    # seme): il seme puo' generare una riga se il suo CONCETTO e' confermato in >= `RIGA_TESTA_MIN`
    # dei primi `RIGA_TESTA_N` titoli della sua camminata, se il concetto non e' un FORMATO e se
    # passa il gate del lift (ticket 22). La riga e' una riga come le altre: nome confermato in
    # testa, lift, 32 caratteri, e se non passa il seme resta fuori (non si inventa un nome).
    # TETTO: `ORFANI_RIGHE_MAX` righe per profilo — l'aumento resta contenuto (gate del ticket:
    # <= 760 righe servite). IL RAGGRUPPAMENTO: due semi orfani che portano lo STESSO concetto
    # fanno UNA riga, non due. Senza, il tetto di 2 righe coprirebbe 2 semi su 10 orfani e la
    # copertura dei film non arriverebbe a 14 su 21; con il raggruppamento la riga e' quella che
    # sarebbe stata comunque (semi + camminata + nome confermato in testa), e copre 2-4 semi.
    # Il concetto di un seme si legge SENZA camminata (`tema_riga` su un seme solo): costa niente.
    orfani_max = int(_param("ORFANI_RIGHE_MAX", 2))
    orfani_semi_max = int(_param("ORFANI_SEMI_MAX", 4))
    if _applica_testa and orfani_max > 0 and len(chosen) < int(n) and _Xriordino is not None:
        _occupati = {int(i_) for sh in chosen for i_ in sh.seeds_indices}
        _prio_tipo = {"loved": 0, "liked": 1, "watched": 2, "library": 3}
        _orfani: list[tuple[tuple[int, float, float, int], int, str]] = []
        _chiavi_orf_viste: set[str] = set()
        for _i in range(len(chiavi)):
            if _i in _occupati:
                continue
            _m_t = "series" if chiavi[_i].startswith("tv:") else "movie"
            if medium is not None and _m_t != medium:
                continue
            if chiavi[_i] in _chiavi_orf_viste:
                continue
            _chiavi_orf_viste.add(chiavi[_i])
            _tipo_s = _tipo_segnale(spec_validi[_i])
            _orfani.append(((_prio_tipo.get(_tipo_s, 4), -float(plays_arr[_i]),
                             _eta_ordinabile(eta_arr[_i]), _i), _i, _m_t))
        if _orfani:
            _orfani.sort(key=lambda x: x[0])
            # IL CONCETTO DI OGNI SEME ORFANO (ticket 17, punto 2): la keyword in mappa piu'
            # specifica del seme, che NON sia un formato (`anime` e' vero su tutta la riga e non
            # dice di cosa parla) e che passi il gate del lift (ticket 22).
            # FINO A `ORFANI_CONCETTI_MAX` concetti per seme: un seme porta piu' cose
            # (*Avengers: Infinity War* e' «Marvel», «Supereroi», «Spazio»), e scegliere solo il
            # primo impedisce il raggruppamento proprio dove servirebbe. Il concetto resta quello
            # che il seme DICHIARA (keyword in mappa, non formato, lift ammesso): non si inventa.
            _concetti_max = int(_param("ORFANI_CONCETTI_MAX", 3))
            _gruppi: dict[str, list[int]] = {}
            for _chiave_ord, _i, _m_t in _orfani:
                _t_seme = tema_riga(
                    [int(righe_arr[_i])], _Xriordino, _kw_riordino[0], min_seed_hits=1,
                )
                _strato_seme = strato_di(
                    _m_t,
                    1.0 if (anime_flags is not None
                            and bool(anime_flags[int(righe_arr[_i])])) else 0.0,
                )
                _presi = 0
                for _k_seme, _c_seme, _col_seme, _idf_seme in _t_seme:
                    _lab = ETICHETTE_KW.get(str(_k_seme))
                    if not (_lab and str(_k_seme) not in ROLE_FORMATO
                            and nome_ammesso_dal_lift(str(_lab), stratum=_strato_seme)):
                        continue
                    _lista = _gruppi.setdefault(str(_lab), [])
                    if _i not in _lista:
                        _lista.append(_i)
                    _presi += 1
                    if _presi >= _concetti_max:
                        break
            # STADIO B — BRIDGE-GROUPING SULLA `X_struct` TEMATICA (ticket 45).
            # Due semi orfani che stanno nella STESSA colonna di `X_struct` (Paese x Genere, Genere
            # x Genere, Genere x Core-KW) sono un concetto solo: nasce UNA riga col nome del
            # concetto (e' il caso *Scrubs + Scrubs* -> «Medical drama», *Chien 51 + Figli dell'IA*
            # -> «Fantascienza thriller»). Senza questo stadio il raggruppamento vedeva solo le
            # keyword in mappa: due titoli con `hospital` ma senza etichetta condivisa restavano
            # due righe a un seme (o nessuna).
            _gruppi_x: dict[str, int] = {}
            if bool(_param("ORFANI_BRIDGE_XSTRUCT", True)):
                try:
                    from graph import strutturali as _STR2
                    _xs2 = _STR2.carica_x_struct()
                except Exception:
                    _xs2 = None
                if _xs2 is not None:
                    _Tx2 = _xs2["T"]
                    _med_orf = ("series" if str(medium) in ("series", "tv") else "movie") \
                        if medium is not None else None
                    for _chiave_ord, _i, _m_t in _orfani:
                        if _med_orf is not None and _m_t != _med_orf:
                            continue
                        _r_sx = int(righe_arr[_i])
                        if not (0 <= _r_sx < _Tx2.shape[0]):
                            continue
                        _presi_x = 0
                        for _ci in np.flatnonzero(_Tx2[_r_sx]).tolist():
                            _cx = _xs2["concetti"][int(_ci)]
                            if _cx.medium is not None and _cx.medium != _m_t:
                                continue
                            _lab_x = str(_cx.nome)
                            _lista_x = _gruppi.setdefault(_lab_x, [])
                            if _i not in _lista_x:
                                _lista_x.append(_i)
                            _gruppi_x[_lab_x] = int(_ci)
                            _presi_x += 1
                            if _presi_x >= _concetti_max:
                                break
            # TICKET 58 (G20, risp6 §2.2) — IL FILTRO DEI GRUPPI A UN SEME ORFANO: le stesse
            # regole di `un_seme_ammesso` applicate qui, dove il numero di righe del medium e'
            # quello delle righe gia' scelte (`chosen`). `library` mai, `watched` solo su
            # profilo freddo, `liked` solo se il medium ha < 6 righe, mai contenitori larghi.
            _n_righe_orf: dict[str, int] = {}
            for _sh_o in chosen:
                if getattr(_sh_o, "is_miniriga", False):
                    continue
                if len(getattr(_sh_o, "seeds_indices", ()) or ()) >= 2:
                    _n_righe_orf[_sh_o.medium] = _n_righe_orf.get(_sh_o.medium, 0) + 1
            _gruppi_u: dict[str, list[int]] = {}
            for _lab_u, _semi_u in _gruppi.items():
                if len(_semi_u) == 1:
                    _i_u = int(_semi_u[0])
                    _m_u = "series" if chiavi[_i_u].startswith("tv:") else "movie"
                    _t_u = (_tipo_segnale(spec_validi[_i_u])
                            if 0 <= _i_u < len(spec_validi) else "watched")
                    _rg_u = int(_n_righe_orf.get(_m_u, 0))
                    if not un_seme_ammesso(_t_u, _lab_u, _rg_u):
                        _debug_cluster("orfano-un-seme-vietato", gruppo=_lab_u, tipo=_t_u,
                                       righe_medium=_rg_u)
                        continue
                _gruppi_u[_lab_u] = _semi_u
            _gruppi = _gruppi_u
            # L'ORDINE: prima i concetti che la home NON ha ancora, poi i gruppi piu' numerosi, poi il
            # seme piu' forte (e a parita' di segnale, piu' plays). Un concetto che nessuna riga
            # porta dice qualcosa di nuovo (ed e' una riga nominata in piu'); un concetto che una
            # riga gia' porta finirebbe nella FUSIONE per impronta (`_fonde_due_righe`, ticket 15)
            # e diventerebbe una riga esistente piu' grande invece di una riga nuova — legittimo,
            # ma allora non ha senso spendere un seme orfano per farlo.
            _nomi_presenti = {str(sh.nome) for sh in chosen if sh.nome}
            _ordine_gruppi = sorted(
                _gruppi,
                key=lambda g: (
                    int(any(g in n for n in _nomi_presenti)),
                    -len(_gruppi[g]),
                    min(_prio_tipo.get(_tipo_segnale(spec_validi[i_]), 4) for i_ in _gruppi[g]),
                    -max(float(plays_arr[i_]) for i_ in _gruppi[g]),
                    g,
                ),
            )
            _cand_gruppi = _ordine_gruppi[: orfani_max + int(_param("ORFANI_MARGINE", 6))]
            _debug_cluster("orfani-gruppi", orfani=len(_orfani), gruppi=len(_gruppi),
                           candidati=len(_cand_gruppi), lista=[(g, len(_gruppi[g]))
                                                               for g in _cand_gruppi[:10]])
            _sh_orf: list[Shelf] = []
            for _lab_g in _cand_gruppi:
                _semi_g = _gruppi[_lab_g][: max(orfani_semi_max, 1)]
                _m_g = "series" if chiavi[_semi_g[0]].startswith("tv:") else "movie"
                _rep: list[dict[str, Any]] = []
                _mem: list[dict[str, Any]] = []
                for _i in _semi_g:
                    _r_seme = int(righe_arr[_i])
                    _seme_tit = str(titles[_r_seme]) if titles is not None else chiavi[_i]
                    _t_id = int(chiavi[_i].split(":")[1]) if ":" in chiavi[_i] else int(_r_seme)
                    _eta_v = float(eta_arr[_i])
                    _mem.append({
                        "tmdbId": _t_id, "medium": _m_g, "titolo": _seme_tit,
                        "anno": int(years[_r_seme]) if years is not None else 0,
                    })
                    _rep.append({
                        **_mem[-1], "plays": float(plays_arr[_i]),
                        **({"eta_giorni": _eta_v} if not math.isnan(_eta_v) else {}),
                    })
                _sh = Shelf(
                    catalog_id=_catalog_id_stabile((chiavi[_i] for _i in _semi_g), _m_g),
                    nome="", nome_fonte="perche_hai_visto", confidenza=0.0, medium=_m_g,
                    semi_rappresentativi=_rep[:3], semi_membri=_mem,
                    size=len(_semi_g),
                    seme_forte=int(_mem[0]["tmdbId"]) if _mem else None,
                    min_eta=min((float(eta_arr[i_]) for i_ in _semi_g
                                 if not math.isnan(float(eta_arr[i_]))), default=float("inf")),
                    matched_entry=None,
                    seeds_indices=list(_semi_g),
                )
                _sh.anime = _anime_riga(_sh)
                _sh._orfano = True
                _sh._concetto_orfano = _lab_g
                _sh_orf.append(_sh)
            if _sh_orf:
                _recs_orf = engine.raccomanda_multi(
                    [_semi_riga(sh.seeds_indices) for sh in _sh_orf],
                    cap=lunghezza_riga, medium=[sh.medium for sh in _sh_orf],
                    esclusi=tutti_esclusi, tono=tono, complessita=complessita,
                    anime=[(True if sh.anime else "exclude") if sh.medium == "movie" else sh.anime
                           for sh in _sh_orf],
                    kids=kids, base=r_profilo, base_peso=profilo_peso,
                )
                _aggiunti_orf = 0
                _semi_orf_presi: set[int] = set()
                for _sh, _recs in zip(_sh_orf, _recs_orf):
                    if _aggiunti_orf >= orfani_max:
                        break
                    if any(int(i_) in _semi_orf_presi for i_ in _sh.seeds_indices):
                        continue          # un gruppo puo' contenere semi gia' presi da un altro
                    _tit_semi = tuple(
                        str(titles[int(righe_arr[i_])]) for i_ in _sh.seeds_indices
                    ) if titles is not None else ()
                    _tit_or = _diversifica_titoli(
                        engine, _recs, lunghezza_riga,
                        titoli_semi_esclusi=_tit_semi if titles is not None else (),
                        titoli_testo=titles,
                    )
                    if not _tit_or:
                        continue
                    _sh.titoli = _tit_or
                    _sh.top20_keys = _top20_keys(_sh.titoli)
                    _sh.top10_cands = set(_sh.top20_keys[:10])
                    _sh._core_seeds_indices = list(_sh.seeds_indices)
                    _rows_or = [int(_r) for _t in _sh.titoli[: _testa_n]
                                if (_r := engine.row_of.get(str((_t or {}).get("key") or ""))) is not None]
                    _lab_sh = str(getattr(_sh, "_concetto_orfano", "") or "")
                    _e_x = _lab_sh in _gruppi_x
                    if _e_x:
                        # STADIO B (ticket 45): il nome e' il concetto di `X_struct`; la verifica
                        # e' quella di tutti (`_conferme_nome_testa` legge `_concetto_label`).
                        _sh.tema = ()
                        _sh._concetto_struct = int(_gruppi_x[_lab_sh])
                        _sh._concetto_col = None
                        _sh._concetto_label = _lab_sh
                        _sh._concetto_kw = f"struct:{_lab_sh}"
                    else:
                        # il concetto della riga: quello del gruppo, chiesto ai SUOI semi (con
                        # `min_seed_hits=1` un seme basta, e i semi del gruppo lo portano tutti).
                        _sh.tema = tema_riga(
                            [int(righe_arr[i_]) for i_ in _sh.seeds_indices],
                            _Xriordino, _kw_riordino[0],
                            titoli_rows=_rows_or, min_seed_hits=1,
                        )
                        _k_conc = [str(t[0]) for t in _sh.tema if str(t[0]) in ETICHETTE_KW]
                        _strato_or = strato_di(_sh.medium, 1.0 if getattr(_sh, "anime", False) else 0.0)
                        _kws_or = [_get_member_kws(int(_r), _kw_riordino[0], _Xriordino) for _r in _rows_or]
                        # TICKET 45: qui il gate del lift si applica SENZA l'arricchimento locale
                        # (`testa_kws`): la riga da seme orfano e' misurata sul lift di strato (e,
                        # per il seme singolo, blindata a `ORFANI_STADIO_C_LIFT` = 8x). L'altro
                        # criterio — la quota del tag nella testa >= 3x la prevalenza — e' pensato
                        # per una riga che nasce da un cluster di piu' semi; su un seme solo
                        # pretende che il seme porti il tag in 3/5 dei titoli della camminata.
                        _k_conc = [k for k in _k_conc if k not in ROLE_FORMATO
                                   and nome_ammesso_dal_lift(ETICHETTE_KW[k], stratum=_strato_or)]
                        if not _k_conc:
                            _debug_cluster("orfano-scarto", gruppo=_lab_g, motivo="nessun-concetto")
                            continue
                        # STADIO C (ticket 45) — UN SEME SOLO, BLINDATO: solo concetti specifici
                        # con clausola CNF (o X_struct tematica, che e' il ramo `_e_x`), mai un
                        # paese/luogo (ROLE_AMBIENTAZIONE), mai uno studio o un regista, mai un
                        # fallback; e il lift deve essere >= `ORFANI_STADIO_C_LIFT` (8.0).
                        if (len(_sh.seeds_indices) < 2
                                and bool(_param("ORFANI_STADIO_C", True))):
                            _lab_c = str(ETICHETTE_KW[_k_conc[0]])
                            if not orfano_singolo_ammesso(_lab_c, _strato_or):
                                continue
                    # la conferma vera la fa la stessa funzione della guardia
                    _cn_or = _conferme_nome_testa(_sh)
                    _sh._conferme = int(_cn_or.conferme)
                    if not confermato(int(_cn_or.conferme), int(_cn_or.valutabili), int(_cn_or.ignoti)):
                        _debug_cluster("orfano-non-conferma", gruppo=_lab_sh,
                                       conf=int(_cn_or.conferme), val=int(_cn_or.valutabili),
                                       ign=int(_cn_or.ignoti),
                                       nome=str(getattr(_sh, "_concetto_label", None)
                                                or _lab_sh))
                        continue
                    _debug_cluster("orfano-aggiunto", gruppo=_lab_sh,
                                   semi=[str(chiavi[int(i_)]) for i_ in _sh.seeds_indices],
                                   cat=str(_sh.catalog_id))
                    chosen.append(_sh)
                    covered_seeds.update(_sh.seeds_indices)
                    _semi_orf_presi.update(int(i_) for i_ in _sh.seeds_indices)
                    _aggiunti_orf += 1
                if _aggiunti_orf:
                    # LA RIGA ORFANA E' UNA RIGA COME LE ALTRE: si nomina con la stessa macchina
                    # (dedup compresa) e se il nome non regge esce — non riceve un nome inventato.
                    _nomina(chosen)
                    _via_orf = [sh for sh in chosen
                                if getattr(sh, "_orfano", False)
                                and sh.nome_fonte not in FONTI_NOMINATE]
                    if _via_orf:
                        _ids_orf = {id(sh) for sh in _via_orf}
                        chosen = [sh for sh in chosen if id(sh) not in _ids_orf]
                        _ancora_orf = {int(i_) for sh in chosen for i_ in sh.seeds_indices}
                        covered_seeds &= _ancora_orf
                    _debug_cluster("righe-da-seme-orfano", aggiunte=_aggiunti_orf,
                                   restano=len(chosen), tetto=orfani_max)

    # ==========================================================================================
    # MINI-RIGHE PER SEMI `loved`/`liked` ISOLATI (Ticket 04a):
    # I segnali forti che restano fuori da ogni riga scelta ricevono una mini-riga dedicata
    # (`MINIRIGHE_CAP` = 20 titoli, max `MINIRIGHE_MAX` = 3 per profilo, dentro il budget `n` e
    # in coda all'ordinamento). I semi `library` o `watched` isolati NON generano mini-riga.
    # ==========================================================================================
    max_minirighe = int(_param("MINIRIGHE_MAX", 3)) if _mini_on else 0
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
            cat_id = _catalog_id_stabile([chiavi[i]], m_type)
            if cat_id in seen_catalog_ids:
                continue
            chiavi_mini_viste.add(chiavi[i])
            prio = {"loved": 0, "liked": 1, "watched": 2}[tipo_f]
            chiave_ord = (prio, -float(plays_arr[i]), _eta_ordinabile(eta_arr[i]), i)
            candidati_mini.append((chiave_ord, i, tipo_f, m_type, t_id))

        if candidati_mini:
            candidati_mini.sort(key=lambda x: x[0])
            # SI PAGA LA CAMMINATA SOLO PER LE MINI-RIGHE CHE POSSONO USCIRE. La quota e' `quota_minirighe`
            # (max 3) e i candidati sono gia' in ordine di priorita': pagare una PPR per tutti gli
            # isolati del profilo costava 6,5 s per chiamata sui profili random (67 semi isolati
            # dalla prova di tema, 3 mini-righe servite). Il margine copre le righe che escono
            # vuote (senza titoli) e vengono saltate subito dopo.
            _margine_mini = int(_param("MINIRIGHE_MARGINE_CAMMINATA", 5))
            candidati_mini = candidati_mini[: max(quota_minirighe, 0) + _margine_mini]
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
                cat_id = _catalog_id_stabile([chiavi[i]], m_type)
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
                    seme_forte=int(t_id),
                    min_eta=eta_val if not math.isnan(eta_val) else float("inf"),
                    matched_entry=None,
                    seeds_indices=[i],
                    is_miniriga=True,
                )
                sh_mini.anime = _anime_riga(sh_mini)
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

    # ==========================================================================================
    # IL FILTRO HARD DELLA FINESTRA 12 (ticket 29, M1). I valutatori vedono 12 titoli e il
    # cancello ne verificava 5: le posizioni 6-12 si riempivano di titoli che il nome lo
    # smentivano («Lupi mannari» con *Twilight*, «Gravidanza» con *Sissi*). Qui, DOPO la nomina
    # (il nome c'e' e si sa quale predicato verificare), i primi `FINESTRA_12_SLOT` titoli di
    # ogni riga si guardano uno per uno: un titolo che non porta il nome si TOGLIE (non si
    # riordina), un titolo senza metadati resta (UNKNOWN), e sui primi 12 servono >= 10 TRUE,
    # <= 2 UNKNOWN, 0 FALSE. Sotto `RIGA_LEN_MIN` (8) titoli la riga muore.
    # ==========================================================================================
    _fin12_stat: dict[str, Any] = {"scartate": 0, "righe": 0, "purita": []}
    _f12_on = bool(
        bool(_param("CONCETTI_ATTIVI_FINESTRA12", True))
        and _applica_testa and X_kw_naming is not None and kw_names_naming
    )
    _tono_f12 = getattr(engine, "tono", None)
    # quante posizioni si VALUTANO al massimo: la testa da 12 puo' richiedere di scorrere oltre i
    # primi 20 (i FALSE si tolgono), e un tetto a 44 tagliava la testa a meta' (misurato: 28 righe
    # su 560 con un FALSE nei primi 12). Si smette prima, appena la testa e' decisa (`_basta`).
    _n_val12 = 10 ** 6     # nessun tetto: si smette prima, appena la testa da 12 e' decisa (`_basta`)

    def _evidenza_titolo_12(_t12: Mapping[str, Any]) -> tuple:
        """`(kws, dir, comps, anno, tono, genere, adulto, anime, lingua, paese)` di un titolo."""
        _r12 = engine.row_of.get(str((_t12 or {}).get("key") or ""))
        if _r12 is None:
            return set(), 0, set(), 0, float("nan"), 0, False, None, None, None
        _r12 = int(_r12)
        _kw12 = _get_member_kws(_r12, kw_names_naming, X_kw_naming)
        _a12 = int(years[_r12]) if years is not None and _r12 < len(years) else 0
        _tv = (float(_tono_f12[_r12]) if _tono_f12 is not None and _r12 < len(_tono_f12)
               else float("nan"))
        _d12 = int(meta["DIR"][_r12]) if meta.get("DIR") is not None and _r12 < len(meta["DIR"]) else 0
        _c12 = set(int(x) for x in _studi_map.get(_r12, ()))
        _g12 = int(_generi_arr[_r12]) if _generi_arr is not None and _r12 < len(_generi_arr) else 0
        _ad12 = (bool(_adulto_arr[_r12])
                 if _adulto_arr is not None and _r12 < len(_adulto_arr) else False)
        _an12 = (bool(_anime_arr[_r12])
                 if _anime_arr is not None and _r12 < len(_anime_arr) else None)
        _ex12 = (extra_info_naming.get(engine.keys[_r12], {})
                 if extra_info_naming and 0 <= _r12 < len(engine.keys) else None)
        _lg12 = _ex12.get("orig_lang") if _ex12 is not None else None
        _ct12 = _ex12.get("orig_country") if _ex12 is not None else None
        return _kw12, _d12, _c12, _a12, _tv, _g12, _ad12, _an12, _lg12, _ct12

    def _filtra_riga_12(sh: "Shelf") -> tuple[bool, dict[str, Any]]:
        """Il filtro hard della finestra 12 su UNA riga (ticket 29, M1). Muta `sh.titoli`.

        Ritorna `(ok, statistiche)`. Una riga senza nome verificabile (mini-riga, fallback) non
        si tocca: il filtro misura il NOME, e senza nome non c'e' niente da verificare.
        """
        if (getattr(sh, "is_miniriga", False) or not sh.titoli
                or not sh.nome or sh.nome_fonte not in FONTI_NOMINATE):
            return True, {"ok": True, "motivo": "senza-nome"}
        from graph.tassonomia import (
            QUALIFICATORI_PER_LABEL as _QPL12,
            stato_qualificatore as _sq12,
            conferme_del_nome as _cdn12,
        )
        _q12 = None
        _qlab12 = getattr(sh, "_qualificatore", None)
        if _qlab12:
            _q12 = _QPL12.get(str(_qlab12))
        _veri12: list[int] = []
        _punt12: list[float] = []
        _lim = min(len(sh.titoli), _n_val12)
        _n_slot_f12 = int(_param("FINESTRA_12_SLOT", 20))
        _pav_f12 = float(_param("FINESTRA_12_PAVIMENTO", 0.01))
        _top1_f12 = max((float((_t or {}).get("punteggio") or 0.0) for _t in sh.titoli),
                        default=0.0)
        _soglia_f12 = _top1_f12 * _pav_f12
        _basta = False        # si smette di valutare quando la testa da 12 e' decisa

        def _verd12(_t12: Mapping[str, Any], _punt: float | None = None) -> int:
            """Il verdetto di UN titolo sul nome della riga: 1 TRUE, 0 FALSE, -1 UNKNOWN."""
            _kw12, _d12, _c12, _a12, _tv, _g12, _ad12, _an12, _lg12, _ct12 = _evidenza_titolo_12(_t12)
            _cn12 = _cdn12(sh.nome, [_kw12], [_d12], [_c12], [_a12], [_tv], [_g12], [_ad12],
                           ammetti_animazione=(bool(getattr(sh, "anime", False)) or None),
                           testa_anime=([_an12] if _anime_arr is not None and _an12 is not None else None),
                           testa_lingue=([_lg12] if extra_info_naming else None),
                           testa_paesi=([_ct12] if extra_info_naming else None))
            if int(_cn12.conferme) == 1:
                _v12 = 1
            elif int(_cn12.ignoti) == 1 and int(_cn12.valutabili) == 0:
                _v12 = -1
            else:
                _v12 = 0
            if _q12 is not None and _v12 >= 0 and int(_sq12(_q12, _a12, _tv)) != 1:
                _v12 = 0
            # il pavimento di punteggio (1% del top-1) e' un FALSE come gli altri: cosi' il conto
            # dei «tenuti» che decide quando smettere di valutare e' esatto.
            _p = float((_t12 or {}).get("punteggio") or 0.0) if _punt is None else float(_punt)
            if _p < _soglia_f12:
                _v12 = 0
            return int(_v12)

        for _i12, _t12 in enumerate(sh.titoli):
            _punt12.append(float((_t12 or {}).get("punteggio") or 0.0))
            if _i12 >= _lim or _basta:
                _veri12.append(-1)
                continue
            _v12 = _verd12(_t12, _punt12[-1])
            _veri12.append(int(_v12))
            # la testa da 12 e' decisa appena ci sono 12 titoli non-FALSE dentro i primi `n_slot`:
            # oltre non serve valutare (costa una chiamata per titolo) e il verdetto sarebbe -1.
            if _i12 + 1 >= _n_slot_f12 and sum(1 for _v in _veri12 if _v != 0) >= 12:
                _basta = True

        def _valuta_idx_12(_i: int) -> int:
            """Verdetto dell'indice `_i` della lista ORIGINALE (riusa `_veri12` se gia' calcolato)."""
            if not (0 <= _i < len(sh.titoli)):
                return 0
            if _i < len(_veri12) and int(_veri12[_i]) > -1:
                return int(_veri12[_i])
            # il pavimento di punteggio (1% del top-1) e' gia' un FALSE: non si valuta nulla
            if _i < len(_punt12) and float(_punt12[_i]) < _soglia_f12:
                return 0
            _v = _verd12(sh.titoli[_i])
            if _i < len(_veri12):
                _veri12[_i] = _v
            return int(_v)

        _cap_servito = max(0, min(len(sh.titoli),
                                  int(_param("FINESTRA_12_CODA_CAP", 60))
                                  or len(sh.titoli)))

        if getattr(sh, "_ripescata", False):
            # IL RIPESCAGGIO (ticket 08) E' L'ECCEZIONE DICHIARATA: la riga resta anche quando la
            # testa non conferma 4/5 — a maggior ragione non pretende 10/12. Si tolgono solo i
            # FALSE espliciti dei primi `FINESTRA_12_SLOT` slot, senza uccidere la riga.
            # TICKET 47: anche qui la lista servita si RICOSTRUISCE (testa ripulita + coda di soli
            # TRUE), altrimenti la coda resta quella sporca della PPR.
            _n_slot12 = int(_param("FINESTRA_12_SLOT", 20))
            # TICKET 58 (G20): `_tieni` tiene SOLO i titoli non-FALSE, in QUALUNQUE posizione
            # (prima, oltre `FINESTRA_12_SLOT`, i FALSE rientravano nella testa: la riga
            # ripescata «West» di `047_crumb4life` serviva 6 FALSE su 12 — il gate «0 FALSE
            # sull'intera sh.titoli» dell'hold-out cadeva per questo).
            _tieni = [i for i, v in enumerate(_veri12) if int(v) != 0]
            _testa_rip = _tieni[:12]
            if _testa_rip:
                sh.titoli = applica_filtro_testa_e_coda(
                    sh.titoli, _testa_rip, _valuta_idx_12, cap_servito=_cap_servito)
                # TICKET 52 — la testa e' cambiata: lo strato si rilegge da quella (vedi sotto).
                sh.anime = _anime_riga(sh)
            _testa12 = sh.titoli[:12]
            _nt = sum(1 for i in _testa_rip if int(_veri12[i]) == 1)
            _ni = sum(1 for i in _testa_rip if int(_veri12[i]) < 0)
            _ev = max(len(_testa_rip) - _ni, 1)
            sh._purity_12 = round(_nt / _ev, 4)
            return True, {"ok": True, "motivo": "ripescata",
                          "purity_12": round(_nt / _ev, 4),
                          "tenuti": len(sh.titoli)}
        if bool(_param("LUNGHEZZA_OTTIMA_ATTIVA", True)):
            # TICKET 34 — LA LUNGHEZZA OTTIMA L* al posto della soglia rigida 8/12.
            _tenuti12, _stat12 = seleziona_lunghezza_ottima(_veri12, punteggi=_punt12)
        else:
            _tenuti12, _stat12 = filtra_finestra_12(_veri12, punteggi=_punt12)
        if not _stat12.get("ok"):
            _debug_cluster("finestra-12-scartata", nome=sh.nome,
                           motivo=_stat12.get("motivo"),
                           t12=_stat12.get("true_12"), i12=_stat12.get("ignoti_12"),
                           f12=_stat12.get("false_12"), tenuti=_stat12.get("tenuti"),
                           purity=_stat12.get("purity_12"),
                           veri=_veri12[:16], n_tit=len(sh.titoli))
            if os.environ.get("YACA_DEBUG_CLUSTER", "") in ("1", "true", "yes"):
                for _t in (sh.titoli or [])[:4]:
                    _ev = _evidenza_titolo_12(_t)
                    _row_d = engine.row_of.get(str((_t or {}).get("key") or ""))
                    print(f"[cluster-debug]   scarto-deg: {str(titles[_row_d])[:40] if _row_d is not None else '?'}"
                          f" kws={sorted(_ev[0])[:8]} g={_ev[5]}", flush=True)
            return False, _stat12
        # TICKET 38.6 — CAP DI PREFISSO E DI STUDIO IN TESTA: max `TESTA_MAX_PREFISSO` titoli con
        # lo stesso prefisso significativo (2 parole) nei primi 12; max `TESTA_MAX_STUDIO` titoli
        # dello stesso studio nei primi 12 quando la riga non e' una riga di studio (o una saga).
        _STOP_PREF = frozenset({
            "the", "a", "an", "il", "lo", "la", "i", "gli", "le", "un", "uno", "una",
            "di", "da", "in", "of", "and", "e",
        })
        _cap_pref = int(_param("TESTA_MAX_PREFISSO", 2))
        _cap_studio = int(_param("TESTA_MAX_STUDIO", 5))
        if (_cap_pref > 0 or _cap_studio > 0) and len(_tenuti12) >= 1:
            _e_saga = str(getattr(sh, "nome_fonte", "")) == "saga" or bool(getattr(sh, "dom_coll", None))
            _e_studio = bool(getattr(sh, "_voce_strutturale", None))
            _pref_c: dict[str, int] = {}
            _stud_c: dict[int, int] = {}
            _sel_cap: list[int] = []
            for _ix_c in _tenuti12:
                if len(_sel_cap) >= 12 or _ix_c >= len(sh.titoli):
                    _sel_cap.append(_ix_c)
                    continue
                _t_c = sh.titoli[_ix_c]
                _r_c = engine.row_of.get(str((_t_c or {}).get("key") or ""))
                if _r_c is None:
                    _sel_cap.append(_ix_c)
                    continue
                _rr_c = int(_r_c)
                _scarta_c = False
                if _cap_pref > 0 and not _e_saga:
                    _raw_c = re.sub(r"[^a-z0-9\s]", " ", _norm_titolo(
                        str(titles[_rr_c]) if titles is not None else ""))
                    _par_c = [w for w in _raw_c.split()
                              if len(w) >= 3 and w not in _STOP_PREF]
                    if len(_par_c) >= 2:
                        _pf = f"{_par_c[0]} {_par_c[1]}"
                    elif len(_par_c) == 1 and len(_par_c[0]) >= 5:
                        _pf = _par_c[0]
                    else:
                        _pf = ""
                    if _pf:
                        if _pref_c.get(_pf, 0) >= _cap_pref:
                            _scarta_c = True
                        else:
                            _pref_c[_pf] = _pref_c.get(_pf, 0) + 1
                if not _scarta_c and _cap_studio > 0 and not _e_studio:
                    _cos_c = _studi_map.get(_rr_c, ())
                    if _cos_c:
                        _cos_c = tuple(_cos_c)[:2]
                        if any(_stud_c.get(int(_cc), 0) >= _cap_studio for _cc in _cos_c):
                            _scarta_c = True
                        else:
                            for _cc in _cos_c:
                                _stud_c[int(_cc)] = _stud_c.get(int(_cc), 0) + 1
                if not _scarta_c:
                    _sel_cap.append(_ix_c)
            if len(_sel_cap) >= int(_param("RIGA_LEN_MIN", 8)):
                _tenuti12 = _sel_cap
        # TICKET 47 (G13-1) — LA CODE NON SI TRONCA A 12 E NON SI SERVE SENZA VERIFICA.
        # Prima: `if _tenuti12 != list(range(len(_tenuti12))): sh.titoli = [...]` — quando i tenuti
        # erano un prefisso contiguo la condizione era FALSA e la lista restava quella lunga della
        # PPR, con i FALSE in coda (P38 Animazione Pixar: 70/100 non-Pixar). Ora si ricostruisce
        # SEMPRE: testa `L*` verificata + coda di soli TRUE fino a `FINESTRA_12_CODA_CAP`.
        sh.titoli = applica_filtro_testa_e_coda(
            sh.titoli, _tenuti12, _valuta_idx_12, cap_servito=_cap_servito)
        sh.top20_keys = _top20_keys(sh.titoli)
        sh.top10_cands = set(sh.top20_keys[:10])
        # TICKET 52 (G15-3) — LO STRATO SI RILEGGE DALLA TESTA NUOVA, PRIMA DEL NOME.
        # `sh.anime` era quello di PRIMA del filtro (o quello scritto da `_fonde_due_righe` sulla
        # testa vecchia): la riga usciva col prefisso di formato «Anime ·» e `anime=False` nel
        # dump, e il gate esatto rifiutava i suoi titoli (P32 series «Anime · Mondo fantastico»,
        # 33 FALSE, esposto dalla V1 del giro 14). Qui lo strato si legge dalla testa SERVITA con
        # la definizione unica (`_anime_riga`); se cambia, il nome si ri-verifica sullo strato
        # vero e una riga il cui nome non regge piu' esce (era la porta dei 33 FALSE).
        _an_prima = bool(getattr(sh, "anime", False))
        sh.anime = _anime_riga(sh)
        # il numero del nome segue la testa NUOVA (ticket 24: un solo predicato)
        _n5 = min(int(_param("RIGA_TESTA_N", 5)), len(sh.titoli))
        _ev5 = [_evidenza_titolo_12(t) for t in sh.titoli[:_n5]]
        _cn5 = _cdn12(
            sh.nome,
            [e[0] for e in _ev5], [e[1] for e in _ev5], [e[2] for e in _ev5],
            [e[3] for e in _ev5],
            [(e[4] if e[4] == e[4] else float("nan")) for e in _ev5],
            [e[5] for e in _ev5], [e[6] for e in _ev5],
            ammetti_animazione=(bool(sh.anime) or None),
            testa_anime=([e[7] for e in _ev5] if _anime_arr is not None else None),
            testa_lingue=([e[8] for e in _ev5] if extra_info_naming else None),
            testa_paesi=([e[9] for e in _ev5] if extra_info_naming else None),
        )
        sh._conferme = int(_cn5.conferme)
        sh._purity_12 = float(_stat12.get("purity_12") or 0.0)
        if bool(sh.anime) != _an_prima and not confermato(
                int(_cn5.conferme), int(_cn5.valutabili), int(_cn5.ignoti)):
            _debug_cluster("finestra-12-scartata", nome=sh.nome, motivo="strato-cambiato",
                           prima=_an_prima, dopo=bool(sh.anime),
                           conferme=int(_cn5.conferme), n_tit=len(sh.titoli))
            return False, {"ok": False, "motivo": "strato-cambiato",
                           "conferme": int(_cn5.conferme)}
        return True, _stat12

    if _f12_on:
        _tenute12: list[Shelf] = []
        for sh in chosen:
            _ok12, _stat12 = _filtra_riga_12(sh)
            if not _ok12:
                _fin12_stat["scartate"] += 1
                continue
            if _stat12.get("motivo") != "senza-nome":
                _fin12_stat["righe"] += 1
                _fin12_stat["purita"].append(float(_stat12.get("purity_12") or 0.0))
            _tenute12.append(sh)
        if _fin12_stat["scartate"]:
            _debug_cluster("finestra-12", scartate=_fin12_stat["scartate"],
                           restano=len(_tenute12))
        chosen = _tenute12
        if _fin12_stat["purita"]:
            _fin12_stat["purita_media"] = round(float(np.mean(_fin12_stat["purita"])), 4)
        if diagnostica is not None:
            diagnostica["finestra_12"] = {
                "righe": int(_fin12_stat["righe"]),
                "scartate": int(_fin12_stat["scartate"]),
                "purita_media": _fin12_stat.get("purita_media"),
            }

    if not chosen:
        return []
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

    # IL CANCELLO FINALE SUI TITOLI SERVITI (ticket 35): ultimo passo, dopo firma, L*,
    # diversificazione e ordinamento. `collisione_pool` controlla insieme overlap@5, overlap@12,
    # OverlapCoefficient@12 e RBO@20; se due righe collidono si prova l'Exclusive Peeling, poi si
    # scarta. Il dedup del giro 7 girava solo sulla strada del pool (board), non qui.
    _debug_cluster("righe-prima-del-cancello", n=len(ordered_shelves),
                   righe=[(str(getattr(sh_, "nome", "") or "?"), len(sh_.seeds_indices))
                          for sh_ in ordered_shelves])
    if ordered_shelves and bool(_param("CANCELLO_FINALE_ATTIVO", True)):
        _prima_del_cancello = len(ordered_shelves)
        _accettate_fin, _scarti_fin = cancello_finale_righe(ordered_shelves)
        if _scarti_fin:
            _debug_cluster("cancello-finale", righe=_prima_del_cancello,
                           restano=len(_accettate_fin),
                           scarti=[{k: v for k, v in d.items()} for d in _scarti_fin[:6]])
            _ancora_fin = {int(i_) for sh_ in _accettate_fin for i_ in sh_.seeds_indices}
            covered_seeds &= _ancora_fin
        if diagnostica is not None:
            diagnostica["cancello_finale"] = {
                "righe": _prima_del_cancello, "restano": len(_accettate_fin),
                "scartate": len(_scarti_fin),
            }
        ordered_shelves = _accettate_fin

    all_served: list[Shelf] = []
    if medium is None:
        for sh in ordered_shelves:
            sh.anime = _anime_riga(sh)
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
                    seme_forte=int(other_rep[0]["tmdbId"]) if other_rep else None,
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
                sh_c.titoli = _diversifica_titoli(
                    engine, recs_c, lunghezza_riga, titoli_testo=titles,
                    coll_esente=_coll_esente(
                        [int(righe_arr[_s]) for _s in sh_c.seeds_indices if 0 <= _s < len(righe_arr)],
                        meta.get("COLL"), lunghezza_riga,
                    ),
                )
                sh_c.anime = _anime_riga(sh_c, parent_shelf=sh)
                # TICKET 29 (M1): la controparte porta lo stesso nome della primaria, quindi lo
                # stesso filtro della finestra 12. Senza, la riga "film" era filtrata e la riga
                # "serie" con lo stesso nome no.
                _okc12 = True
                if _f12_on:
                    sh_c.nome = sh.nome
                    sh_c.nome_fonte = sh.nome_fonte
                    sh_c._qualificatore = getattr(sh, "_qualificatore", None)
                    _okc12, _statc12 = _filtra_riga_12(sh_c)
                    _debug_cluster("contro-check", nome=str(sh.nome), med_c=str(c_med),
                                   ok=bool(_okc12), motivo=str(_statc12.get("motivo")),
                                   tenuti=_statc12.get("tenuti"))
                    if _okc12:
                        _fin12_stat["righe"] += 1
                        _fin12_stat["purita"].append(float(_statc12.get("purity_12") or 0.0))
                if not _okc12:
                    # la CONTROPARTE non passa la finestra 12: si serve la sola primaria, col
                    # nome pulito (il suffisso «(film)/(serie)» esiste solo se ci sono entrambe)
                    sh.nome_display = sh.nome
                    all_served.append(sh)
                    continue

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
            sh.anime = _anime_riga(sh)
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
    # i nomi gia' assegnati: la fusione ne toglie uno e ne mette uno nuovo, e la deduplica deve
    # saperlo (prima questa variabile era locale al blocco di nomina: la fusione non la vedeva piu')
    nomi_gia_usati = {sh.nome for sh in all_served if getattr(sh, "nome", None)}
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
            # UNA FUSIONE NON PUO' INVALIDARE IL NOME (ticket 15). Prima questa girava dopo la
            # guardia e dopo la nomina finale, e riscriveva i titoli lasciando `tema`, `nome`,
            # `_conferme` e `semi_membri` a parlare della riga di prima: 2 righe su 720 avevano un
            # nome che NESSUN titolo servito portava («Apocalisse zombie · Suspense» su cinque
            # anime), 51/510 un nome sotto 3/5, 80/720 un `semi_membri` disallineato (mostrato nel
            # popup). Adesso: temi disgiunti -> non si fonde; tema/nome/verifica ricalcolati sui
            # titoli nuovi -> se il nome non e' confermato dalla testa, non si fonde e le due righe
            # restano come erano.
            _testa_min_f = int(_param("RIGA_TESTA_MIN", 3))
            _testa_n_f = int(_param("RIGA_TESTA_N", 5))
            for _c, _a, _b in _coppie:
                if _a in _usati or _b in _usati:
                    continue
                _usati.update({_a, _b})
                _sa, _sb = all_served[_a], all_served[_b]
                # una riga-saga e' un fatto (collezione TMDB): fonderla vuol dire smentirlo
                if (_sa.nome_fonte == "saga" or _sb.nome_fonte == "saga"
                        or getattr(_sa, "dom_coll", None) or getattr(_sb, "dom_coll", None)):
                    continue
                if getattr(_sa, "is_miniriga", False) or getattr(_sb, "is_miniriga", False):
                    continue
                _tema_a = {str(t[0]) for t in (_sa.tema or ())}
                _tema_b = {str(t[0]) for t in (_sb.tema or ())}
                if _tema_a and _tema_b and not (_tema_a & _tema_b):
                    continue    # temi disgiunti: non sono la stessa riga
                _semi_u = list(dict.fromkeys(list(_sa.seeds_indices) + list(_sb.seeds_indices)))
                _recs = engine.raccomanda_multi(
                    [_semi_riga(_semi_u)], cap=lunghezza_riga, medium=_sa.medium,
                    esclusi=[chiavi[int(i)] for i in _semi_u if 0 <= int(i) < len(chiavi)],
                )
                _tit = _diversifica_titoli(
                    engine, _recs[0], lunghezza_riga, titoli_testo=titles,
                    coll_esente=_coll_esente(
                        [int(righe_arr[_s]) for _s in _semi_u if 0 <= _s < len(righe_arr)],
                        coll_arr, lunghezza_riga,
                    ),
                )
                if not _tit:
                    continue
                if not _fonde_due_righe(
                    _sa, _sb, _semi_u, _tit,
                    engine=engine, titles=titles, righe_arr=righe_arr,
                    kw_names=kw_names_naming, X_kw=X_kw_naming, coll_arr=coll_arr,
                    lunghezza_riga=lunghezza_riga, nomi_gia_usati=nomi_gia_usati,
                    dirs_arr=meta.get("DIR"), comps_map=_studi_map,
                    generi_arr=_generi_arr, adulti=_adulto_arr,
                ):
                    continue
                all_served[_b] = None
                _fuse += 1
            if _fuse:
                all_served = [sh for sh in all_served if sh is not None]
                _debug_cluster("fusione-impronta", fuse=_fuse, soglia=_sog_f, righe=len(all_served))
        except Exception as _e:
            _debug_cluster("fusione-impronta-errore", messaggio=str(_e)[:90])

    # LA FINESTRA 12 SI RICONTROLLA DOPO LA FUSIONE (ticket 29, M1). `_fonde_due_righe` rifa' la
    # camminata dei semi uniti e RISCRIVE `titoli`: una riga fusa usciva dal filtro hard con una
    # testa nuova e non verificata (misurato sul banco: 56 righe su 549 con almeno un FALSE nei
    # primi 12). Qui il filtro passa una seconda volta, e chi non regge esce.
    if _f12_on and all_served:
        _dopo_f12: list[Any] = []
        _rifatte = 0
        for sh in all_served:
            if getattr(sh, "is_miniriga", False) or not getattr(sh, "_fuso_flag", False):
                _dopo_f12.append(sh)
                continue
            _ok_f12, _stat_f12 = _filtra_riga_12(sh)
            _rifatte += 1
            if not _ok_f12:
                _fin12_stat["scartate"] += 1
                continue
            _fin12_stat["purita"].append(float(_stat_f12.get("purity_12") or 0.0))
            _dopo_f12.append(sh)
        if _rifatte:
            _debug_cluster("finestra-12-dopo-fusione", rifatte=_rifatte,
                           restano=len(_dopo_f12))
            all_served = _dopo_f12

    # TICKET 39 — GATE «UN NOME CANONICO / UNA FAMIGLIA PER PROFILO» (intra + cross-medium).
    # 0 duplicati di `chiave_nome_canonica` nello stesso profilo; max 1 riga per famiglia per
    # medium; max 2 per famiglia nel profilo (film+serie). La memoria di processo per firma dei
    # semi copre il caso di due chiamate separate (film poi serie).
    if bool(_param("GATE_NOMI_ATTIVO", True)) and all_served:
        from graph.tassonomia import (
            chiave_nome_canonica as _ckn39,
            famiglia_semantica as _fsem39,
        )
        _med_n39 = ("series" if str(medium) in ("series", "tv") else "movie") if medium is not None else None
        _sig39 = frozenset(chiavi) if _med_n39 is not None else None
        _store39 = _MEMORIA_NOMI_MEDIUM.setdefault(_sig39, {}) if _sig39 is not None else {}
        _altro_med39 = ("movie" if _med_n39 == "series" else "series") if _med_n39 else None
        _alt39 = (_store39.get(_altro_med39) or {}) if _altro_med39 else {}
        _chiavi_v39: set[str] = set(_alt39.get("chiavi") or ())
        _fam_altro39: dict[str, int] = dict(_alt39.get("famiglie") or {})
        _fam_med39: dict[tuple[str, str], int] = {}
        _fam_prof39: dict[str, int] = dict(_fam_altro39)
        _tenuti39: list[Any] = []
        _scarti39 = 0
        for _sh39 in all_served:
            if getattr(_sh39, "is_miniriga", False):
                _tenuti39.append(_sh39)
                continue
            _nome39 = str(getattr(_sh39, "nome_display", None) or getattr(_sh39, "nome", "") or "")
            _k39 = _ckn39(_nome39)
            _f39 = _fsem39(_nome39, str(getattr(_sh39, "matched_entry", None) or
                                         getattr(_sh39, "_voce_strutturale", None) or ""))
            _m39 = str(getattr(_sh39, "medium", "") or "")
            if (_k39 in _chiavi_v39
                    or _fam_med39.get((_m39, _f39), 0) >= 1
                    or _fam_prof39.get(_f39, 0) >= 2):
                _scarti39 += 1
                _debug_cluster("gate-nomi", nome=_nome39, motivo="duplicato-o-famiglia",
                               famiglia=_f39, chiave=_k39)
                continue
            _chiavi_v39.add(_k39)
            _fam_med39[(_m39, _f39)] = _fam_med39.get((_m39, _f39), 0) + 1
            _fam_prof39[_f39] = _fam_prof39.get(_f39, 0) + 1
            _tenuti39.append(_sh39)
        if _scarti39:
            all_served = _tenuti39
        if _sig39 is not None:
            # si registra quello che QUESTO medium ha davvero servito (chiavi canoniche + famiglie)
            _mie_chiavi = {_ckn39(str(getattr(s, "nome_display", None) or getattr(s, "nome", "") or ""))
                           for s in _tenuti39 if not getattr(s, "is_miniriga", False)}
            _mie_fam: dict[str, int] = {}
            for s in _tenuti39:
                if getattr(s, "is_miniriga", False):
                    continue
                _ff = _fsem39(str(getattr(s, "nome_display", None) or getattr(s, "nome", "") or ""),
                              str(getattr(s, "matched_entry", None) or ""))
                _mie_fam[_ff] = _mie_fam.get(_ff, 0) + 1
            _store39[_med_n39] = {"chiavi": _mie_chiavi, "famiglie": _mie_fam}

    # IL CANCELLO FINALE ANCHE QUI, DOPO TUTTO (ticket 35). Girando prima della fusione per
    # impronta e del secondo filtro della finestra, 6 coppie con overlap@12 > 2 sopravvivevano
    # (misurato sul banco g8c: `Isekai` contro `Isekai · Reincarnazione` 7/12, `Distopia` contro
    # `Distopia · anni 2000` 4/12): la fusione RISCRIVE i titoli di due righe e il filtro dopo la
    # fusione ne toglie i FALSE, quindi due righe che prima non collidevano possono collidere.
    # Qui e' l'ultimo passo assoluto: nessuno tocca piu' i titoli dopo.
    if all_served and bool(_param("CANCELLO_FINALE_ATTIVO", True)):
        _prima_fin2 = len(all_served)
        _acc_fin2, _sc_fin2 = cancello_finale_righe(all_served)
        if _sc_fin2:
            _debug_cluster("cancello-finale-dopo-fusione", righe=_prima_fin2,
                           restano=len(_acc_fin2), scartate=len(_sc_fin2))
        all_served = _acc_fin2

    # ==========================================================================================
    # TICKET 42 — REGOLA G3: SUI PROFILI CALDI IL FALLBACK NON SI EMETTE
    # ==========================================================================================
    # `Altri come X` / `Perche' hai visto X` e' l'ASTENSIONE ONESTA: su un profilo con pochi semi
    # e' meglio di un nome falso. Su un profilo con >= `PERCHE_VIETATO_SOPRA_SEMI` semi non c'e'
    # niente da cui astenersi: la riga e' un minestrone di uscite recenti («Altri come Eternity»,
    # P26 del giro 10, SBAGLIATA) o una frase che non descrive il contenuto. Una riga senza nome
    # non si serve (§ regola del giro 3).
    _semi_profilo_n = len(chiavi)
    if (_applica_testa and _semi_profilo_n >= int(_param("PERCHE_VIETATO_SOPRA_SEMI", 15))
            and all_served):
        _prima_g3 = len(all_served)
        all_served = [sh for sh in all_served
                      if str(getattr(sh, "nome_fonte", "")) != "perche_hai_visto"]
        if len(all_served) != _prima_g3:
            covered_seeds = {int(_i) for sh in all_served for _i in sh.seeds_indices}
            _debug_cluster("g3-perche-vietato", scartate=_prima_g3 - len(all_served),
                           semi_profilo=_semi_profilo_n)

    for slot_idx, sh in enumerate(all_served, 1):
        sh.slot_position = slot_idx

    # TICKET 32 — il bonus di Q(r): una riga che nasce da un seme `loved`/`liked` pesa 1.15.
    for _sh in all_served:
        try:
            _sh._q_bonus = 1.15 if any(
                _tipo_forte(spec_validi[int(_i)]) in ("loved", "liked")
                for _i in (_sh.seeds_indices or ()) if 0 <= int(_i) < len(spec_validi)
            ) else 1.0
        except Exception:
            _sh._q_bonus = 1.0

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
    modo_anime: bool = False,
    gruppi: Sequence[Mapping[str, Any]] | None = None,
) -> list[Shelf]:
    """Le righe servite: quelle DICHIARATE dal chiamante sopra, quelle automatiche sotto.

    PERCHE' ESISTE (ticket 10-11 di `cura-e-api`). Il motore sapeva ricevere solo un elenco di
    semi e faceva tutto da solo; la cura invece SA gia' che «questi cinque semi sono una riga, si
    chiama cosi'». Qui i due ingressi convivono in un giro solo:

      · `gruppi` = `[{riga, nome, semi: [chiavi]}]` (chiavi del chiamante, validate a monte);
      · i semi di un gruppo ESCONO dal clustering automatico: la riga dichiarata e' l'unico posto
        dove vanno, altrimenti lo stesso seme produrrebbe due righe (una col nome dato e una no);
      · le righe dichiarate stanno SOPRA il budget `n` (che resta per le automatiche), nell'ordine
        dato, e prendono gli slot 1..k; poi seguono le automatiche;
      · l'assegnazione dei titoli e' esclusiva su tutto il pool: le dichiarate scelgono per prime,
        le automatiche tengono solo i titoli che avanza;
      · senza `gruppi` (o con `gruppi` vuota) la strada e' UNA sola ed e' quella di sempre:
        `_scaffali_automatici` sugli stessi ingressi, stesso JSON bit per bit.

    Returns:
        Lista di `Shelf`: prima le dichiarate (ordine del chiamante), poi le automatiche.
    """
    if not gruppi:
        # PARITA' BIT-PER-BIT (ticket 11): nessun ramo nuovo, nessuna riga in piu' nel percorso.
        return _scaffali_automatici(
            engine, semi, n=n, medium=medium, W_aff=W_aff, label_merge=label_merge, cap=cap,
            cand_cap=cand_cap, weighted_support=weighted_support, esclusi=esclusi, tono=tono,
            complessita=complessita, kids=kids, diagnostica=diagnostica, modo_anime=modo_anime,
        )

    # I semi dichiarati escono dal pool automatico. `mappa` riporta le posizioni delle righe
    # automatiche (indici nel pool ridotto) nello spazio dei semi della richiesta: cosi'
    # `seeds_indices` di tutte le righe servite parla la stessa lingua (lo legge `semi_coperti`).
    chiavi_dichiarate = {str(k) for g in gruppi for k in (g.get("semi") or ())}
    semi_auto = [s for s in semi if _chiave_seme(s) not in chiavi_dichiarate]
    mappa = [i for i, s in enumerate(semi) if _chiave_seme(s) not in chiavi_dichiarate]

    diag_auto: dict = {}
    automatiche = _scaffali_automatici(
        engine, semi_auto, n=n, medium=medium, W_aff=W_aff, label_merge=label_merge, cap=cap,
        cand_cap=cand_cap, weighted_support=weighted_support, esclusi=esclusi, tono=tono,
        complessita=complessita, kids=kids, diagnostica=diag_auto, modo_anime=modo_anime,
    ) if semi_auto else []
    for sh in automatiche:
        sh.seeds_indices = [mappa[i] for i in sh.seeds_indices if 0 <= i < len(mappa)]
        if getattr(sh, "_core_seeds_indices", None) is not None:
            sh._core_seeds_indices = [mappa[i] for i in sh._core_seeds_indices
                                      if 0 <= i < len(mappa)]

    dichiarate, fuori_dichiarati = _righe_dichiarate(
        engine, gruppi, semi, tono=tono, complessita=complessita, kids=kids,
        esclusi=esclusi, cap=cap, cand_cap=cand_cap,
    )

    if diagnostica is not None:
        diagnostica.update(diag_auto)
        diagnostica["semi_ricevuti"] = len(semi)
        # I nomi degli scarti si sommano: un seme dichiarato che il canone non conosce non deve
        # sparire dal conteggio solo perche' il chiamante l'aveva messo in una riga.
        diagnostica["semi_fuori_canone"] = (
            list(fuori_dichiarati) + list(diag_auto.get("semi_fuori_canone") or [])
        )

    # Esclusivita' dei titoli: le dichiarate prendono i loro (in ordine), le automatiche quello
    # che avanza. `L_OTT_MIN` e' la stessa soglia sotto la quale una riga non si serve.
    dichiarate, automatiche = _assegna_titoli_esclusivi(
        dichiarate, automatiche, int(getattr(_P, "L_OTT_MIN", 8))
    )

    servite: list[Shelf] = list(dichiarate) + list(automatiche)
    for posizione, sh in enumerate(servite, 1):
        sh.slot_position = posizione
    return servite
