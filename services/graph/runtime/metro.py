"""metro.py — IL METRO DI VALUTAZIONE: `badP` affidabile e coerenza di CATALOGO.

PERCHE' ESISTE.
Il banco v2 misurava la coerenza di una riga con due soli strumenti, entrambi difettosi:

1. `badP` = percentuale di righe la cui coppia peggiore (coseno-borsa fra i semi) sta sotto
   una soglia. Due difetti misurati (E30/E31): (a) e' un MINIMO contro una soglia FISSA, quindi
   righe grandi (molte coppie) sono condannate molto piu' spesso di righe piccole, e i numeri
   di metriche diverse non sono confrontabili; (b) le righe SENZA coppie (le mini-righe del
   paracadute, `MINIRIGHE_*`: un solo seme) non hanno un minimo e finivano contate come
   automaticamente buone. Proprio le righe che il proprietario vedeva in Home.

2. La coesione era sempre il coseno-borsa (`calcola_sim_affinity`), cioe' l'unico yardstick che
   il caso Avatar aveva gia' bocciato: due film della stessa saga valgono 0,18, mentre due
   blockbuster qualsiasi valgono spesso di piu'. Misurare il clustering col metro che il
   clustering ha superato e' circolare nei fatti, anche se non nella forma.

Questo modulo porta due cose, e nient'altro:

A. `badP` ROBUSTO E CONFRONTABILE (`valuta_riga`). Il percentile della coppia peggiore fra gli
   archi POSITIVI del profilo (E30/E31) resta la statistica di partenza, ma la soglia non e' piu'
   fissa: si corregge per il numero di coppie `m` con il modello nullo della statistica. Se le `m`
   coppie di una riga fossero `m` estrazioni dalla distribuzione degli archi positivi del profilo,
   il percentile `U` della peggiore sarebbe distribuito come `Beta(1, m)`, quindi
   `P(U <= u) = 1 - (1-u)^m`. La riga e' "bad" se la sua coppia peggiore e' piu' bassa di quanto
   il caso produrrebbe con probabilita' `ALPHA_NULLO`: `u < 1 - (1-alpha)^(1/m)`.
   Conseguenza: la soglia si stringe al crescere di `m` esattamente quanto si stringe il minimo
   di `m` estrazioni, e il tasso di falsi allarmi e' lo stesso per righe di taglia 2 e di taglia 10.
   Le righe senza coppie NON sono piu' "buone": sono `bad=None` (non valutabili) e la copertura
   (`copertura`) dice quanta parte delle righe servite il metro riesce davvero a giudicare.

B. COERENZA DI CATALOGO (`carica_catalogo`, `sim_catalogo`, `valuta_riga` su CAT). Un metro
   indipendente dal grafo e dalle co-visualizzazioni, costruito SOLO dai metadati del catalogo:
   generi, keyword (idf), collezione (saga), decennio, flag anime. E' lo stesso materiale che il
   proprietario ha usato per raggruppare a occhio gli orfani in trenta secondi (genere, epoca,
   formato), e non contiene alcuna informazione su chi ha visto cosa: non puo' ereditare i
   difetti del grafo, e non e' circolare rispetto a nessuna metrica di clustering.

DETERMINISMO: nessun campionamento casuale, nessun ordinamento dipendente da hash Python; le
soglie sono chiuse in forma e il catalogo e' un artefatto con provenienza (sha256 dei due file
sorgente).
"""
from __future__ import annotations

import hashlib
import json
import math
import os
from pathlib import Path
from math import lgamma as _lgamma
from typing import Any, Iterable, Sequence

import numpy as np
import scipy.sparse as sp

from graph import canon as K

# ==============================================================================
# A. badP ROBUSTO
# ==============================================================================

ALPHA_NULLO: float = 0.05
"""Livello di significativita' della regola "riga bad".

0,05 e' DICHIARATO, non tarato sui risultati: e' lo stesso per ogni metrica e per ogni taglia di
riga, e il test che lo usa ha livello esattamente <= alpha per costruzione (permutazione), quindi
il tasso di falsi allarmi NON dipende da quante coppie ha la riga. E' il difetto che la vecchia
regola "coppia peggiore < 0,20 di percentile" non aveva: il minimo di 36 coppie sta
fisiologicamente piu' in basso del minimo di una coppia sola.
"""

MIN_POSITIVI_PROFILO: int = 200
"""Sotto questo numero di archi positivi locali il rank test sul profilo e' senza potere (con 30
archi positivi una riga da 6 coppie non puo' MAI essere dichiarata bad: la sua probabilita' minima
e' 6/36 = 0,17). Si usa allora il pool globale della sessione, costruito una volta sola.
"""

MAX_POSITIVI_PER_PROFILO: int = 500
"""Tetto deterministico di contributo di ogni profilo al pool globale.

Senza tetto il pool sarebbe dominato dai profili lunghi (un profilo da 400 semi porta 79.800
coppie, uno da 20 ne porta 190) e il riferimento descriverebbe i profili lunghi, non i profili.
Il taglio e' un passo uniforme deterministico sull'array ordinato: nessun campionamento casuale.
"""


def percentile_peggiore(vals: np.ndarray, riferimento: np.ndarray) -> float:
    """Frazione degli archi positivi di `riferimento` che stanno SOTTO la coppia peggiore di `vals`.

    `riferimento` deve contenere i soli archi POSITIVI: su tutte le coppie il 20o percentile vale 0
    (il 92% delle coppie di un profilo non ha arco) e nessuna riga risulterebbe mai bad (E30).
    Questo numero resta nel referto per leggibilita', ma la decisione la prende `p_value_riga`.
    """
    if vals.size == 0 or riferimento.size == 0:
        return 1.0
    return float((riferimento < float(vals.min())).mean())


def p_value_riga(peggiore: float, riferimento: np.ndarray, m: int) -> float:
    """Test di permutazione ESATTO: la riga e' un interesse o un gruppo di titoli presi a caso?

    Statistica: `R` = quanti archi positivi di riferimento stanno sotto la coppia peggiore della
    riga (rank `r = R+1`). Sotto l'ipotesi nulla "le `m` coppie della riga sono scambiali con gli
    `n` archi positivi di riferimento", la probabilita' che TUTTE le `m` coppie stiano sopra la
    `r`-esima del pool congiunto e' `C(n+m-r, m) / C(n+m, m)` (ipergeometrica: e' la probabilita'
    che l'estrazione senza reimmissione delle `m` posizioni della riga eviti le `r` piu' basse).
    Il p-value e' quindi `1 - quel rapporto`.

    Perche' un test e non una soglia sul percentile: la soglia sul percentile non ha livello
    costante al variare di `m` (il minimo di piu' estrazioni e' piu' estremo), mentre un test di
    permutazione ha livello `alpha` per ogni `m` per costruzione. Verificato sul banco sintetico
    (test_metro.py::test_il_tasso_di_false_allarmi_non_dipende_dalla_taglia_della_riga).

    Ritorna 1,0 quando il test e' impossibile (pool piu' piccolo della riga): meglio dichiarare
    "non so" che sparare un verdetto senza potere.
    """
    n = int(riferimento.size)
    if m <= 0 or n <= 0:
        return 1.0
    r = int((riferimento < float(peggiore)).sum()) + 1
    if n + m - r < m:
        return 1.0
    log_p = (
        _lgamma(n + m - r + 1)
        - _lgamma(n + m - r - m + 1)
        - _lgamma(n + m + 1)
        + _lgamma(n + 1)
    )
    return float(min(1.0, max(0.0, 1.0 - math.exp(min(0.0, log_p)))))


def potenza_minima(m: int, n_riferimento: int) -> float:
    """Il p-value piu' basso ottenibile da una riga con `m` coppie: `m / (n + m)`.

    Se questo valore e' >= alpha la riga NON PUO' essere dichiarata bad, qualunque cosa contenga:
    il numero di righe in questa condizione va dichiarato (`righe_senza_potere`), altrimenti un
    `badP` basso sembra una buona notizia ed e' solo mancanza di potere statistico.
    """
    if m <= 0:
        return 1.0
    return float(m / (n_riferimento + m))


def valuta_riga(
    vals: np.ndarray,
    riferimento: np.ndarray,
    alpha: float = ALPHA_NULLO,
) -> dict[str, Any]:
    """Giudica una riga a partire dalle sue coppie di similarita' e dal riferimento positivo.

    Restituisce:
      `m`          numero di coppie (0 = riga senza coppie: mini-riga / seme singolo);
      `peggiore`   coppia peggiore (NaN se m=0);
      `media`      coppia media, cioe' la coesione vera della riga (NaN se m=0);
      `pct`        frazione di archi positivi sotto la peggiore (NaN se m=0), solo descrittiva;
      `pval`       p-value del test di permutazione;
      `potenza`    p-value minimo ottenibile con questa taglia (1,0 se la riga non e' decidibile);
      `bad`        True/False, oppure None quando la riga NON ha coppie.

    `bad=None` e' la correzione piu' importante rispetto al banco v1/v2: una mini-riga da un seme
    non e' un interesse coerente, e' un interesse di cui il metro non sa nulla. Contarla come
    "buona" e' il motivo per cui `badP` restava a 0,0% sul profilo reale mentre l'utente vedeva
    quasi solo mini-righe del paracadute.
    """
    arr = np.asarray(vals, dtype=np.float64)
    m = int(arr.size)
    if m == 0:
        return {
            "m": 0,
            "peggiore": float("nan"),
            "media": float("nan"),
            "pct": float("nan"),
            "pval": 1.0,
            "potenza": 1.0,
            "bad": None,
        }
    peggiore = float(arr.min())
    p = p_value_riga(peggiore, riferimento, m)
    return {
        "m": m,
        "peggiore": peggiore,
        "media": float(arr.mean()),
        "pct": percentile_peggiore(arr, riferimento),
        "pval": p,
        "potenza": potenza_minima(m, int(np.asarray(riferimento).size)),
        "bad": bool(p < alpha),
    }


def coppie(vals: np.ndarray) -> np.ndarray:
    """Le coppie non ordinate di una matrice simmetrica gia' ristretta ai membri."""
    arr = np.asarray(vals, dtype=np.float64)
    if arr.ndim != 2 or arr.shape[0] < 2:
        return np.empty(0, dtype=np.float64)
    iu = np.triu_indices(arr.shape[0], k=1)
    return arr[iu]


def archi_positivi(S: np.ndarray, minimo_positivi: int = 1) -> np.ndarray:
    """Gli archi positivi (> 0) di una matrice di similarita' gia' ristretta ai semi del profilo."""
    arr = np.asarray(S, dtype=np.float64)
    if arr.ndim != 2 or arr.shape[0] < 2:
        return np.empty(0, dtype=np.float64)
    tutto = coppie(arr)
    pos = tutto[tutto > 0]
    return pos if pos.size >= minimo_positivi else np.empty(0, dtype=np.float64)


def pool_riferimento(profili: Sequence[np.ndarray], tetto: int = MAX_POSITIVI_PER_PROFILO) -> np.ndarray:
    """Il pool globale degli archi positivi: contributo uguale per profilo, taglio deterministico.

    Ogni profilo contribuisce al massimo con `tetto` archi, scelti con un passo uniforme sul suo
    array ordinato. Serve perche' il rank test sul profilo singolo e' senza potere (con 30 archi
    positivi nemmeno una riga da 6 coppie puo' essere bad), mentre il pool globale ha decine di
    migliaia di valori e una granularita' utile.
    """
    pezzi: list[np.ndarray] = []
    for arr in profili:
        a = np.sort(np.asarray(arr, dtype=np.float64))
        if a.size == 0:
            continue
        if a.size > tetto:
            idx = np.linspace(0, a.size - 1, num=tetto).round().astype(np.int64)
            a = a[np.unique(idx)]
        pezzi.append(a)
    if not pezzi:
        return np.empty(0, dtype=np.float64)
    return np.sort(np.concatenate(pezzi))


def aggrega_righe(righe: Sequence[dict[str, Any]]) -> dict[str, float]:
    """Aggrega i giudizi per-riga in numeri di banco.

    - `badp`              % di righe bad fra quelle VALUTABILI (m >= 1);
    - `badp_tot`          % di righe bad fra TUTTE le righe servite (mini-righe contate come buone):
                          e' il numero confrontabile col banco storico, che non sapeva distinguere;
    - `copertura`         % di righe servite che il metro riesce a giudicare (m >= 1);
    - `righe_senza_potere`% di righe valutabili che non possono essere bad per costruzione
                          (`potenza >= alpha`): un `badP` che scende per questa ragione NON e' buona
                          notizia ed e' la ragione per cui il numero va letto insieme alla copertura;
    - `n_righe`, `n_minirighe`.
    """
    n = len(righe)
    if n == 0:
        return {
            "badp": 0.0, "badp_tot": 0.0, "copertura": 0.0, "righe_senza_potere": 0.0,
            "n_righe": 0.0, "n_minirighe": 0.0,
        }
    valutabili = [r for r in righe if r.get("bad") is not None]
    bad = [r for r in valutabili if r.get("bad")]
    senza_potere = [r for r in valutabili if float(r.get("potenza", 0.0)) >= ALPHA_NULLO]
    n_singole = n - len(valutabili)
    return {
        "badp": 100.0 * len(bad) / max(len(valutabili), 1),
        "badp_tot": 100.0 * len(bad) / max(n, 1),
        "copertura": 100.0 * len(valutabili) / max(n, 1),
        "righe_senza_potere": 100.0 * len(senza_potere) / max(len(valutabili), 1),
        "n_righe": float(n),
        "n_minirighe": float(n_singole),
    }


def badp_vecchio(pct: float, soglia: float = 0.20) -> bool:
    """La regola del banco v1/v2, tenuta solo per riprodurre i numeri storici nel confronto.

    Una riga e' bad se il percentile della coppia peggiore sta sotto 0,20. Il difetto misurato
    (E30) e' che il percentile del minimo dipende da quante coppie ha la riga, quindi questa
    regola penalizza le righe grandi: non e' un metro, e' un artefatto di taglia.
    """
    return bool(pct < soglia)


# ==============================================================================
# B. COERENZA DI CATALOGO (indipendente dal grafo)
# ==============================================================================

CAT_VERSIONE: str = "cat-v1"
"""Versione dello schema dell'artefatto: se cambiano pesi o campi va cambiata, e la cache si
invalida da sola (stesso patto di `metadati-canone.npz`)."""

W_GENERE: float = 1.0
W_KEYWORD: float = 1.0
W_COLL: float = 3.0
"""La collezione TMDB (saga) e' il legame dichiarato piu' forte del catalogo: due capitoli della
stessa saga SONO lo stesso interesse (Ticket 12, unica eccezione dichiarata a §A.4)."""

W_DECENNIO: float = 0.35
"""Epoca: il proprietario ha usato il decennio per separare «anime dark '90-2000» da «blockbuster
sci-fi recenti». Peso basso ma non nullo: da solo non fa un interesse."""

W_ANIME: float = 1.0
"""Formato: anime vs live-action e' una separazione che il prodotto gia' applica sulle righe
(`_split_movie_anime`), quindi il metro deve vederla."""

NOISE_KEYWORDS: frozenset[str] = frozenset({"duringcreditsstinger", "aftercreditsstinger"})


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for blocco in iter(lambda: f.read(1 << 20), b""):
            h.update(blocco)
    return h.hexdigest()


def _cartella_cache() -> Path:
    """Cartella della cache dell'artefatto di catalogo (`METRO_CACHE`, default `.cache/metro`)."""
    return Path(os.environ.get("METRO_CACHE", ".cache/metro"))


def percorso_sorgenti() -> tuple[Path, Path]:
    """I due JSONL grezzi del catalogo (TMDB master). Percorsi sovrascrivibili da ambiente."""
    base = Path(os.environ.get("METRO_CATALOGO_DIR", "/var/lib/docker/volumes/yaca_tmdb/_data"))
    m = Path(os.environ.get("METRO_MASTER_MOVIES", base / "master_movies.jsonl"))
    t = Path(os.environ.get("METRO_MASTER_TV", base / "master_tv.jsonl"))
    return m, t


def _lista(valore: Any) -> list:
    """Normalizza un campo lista del dump TMDB.

    Nel master JSONL `genres` e `keywords` sono STRINGHE che contengono JSON (`'[{"id":35,...}]'`),
    non liste: senza questo parsing il catalogo veniva costruito con 0 generi e 0 keyword e
    l'unico segnale rimasto erano le collezioni (misurato sulla prima build). Il formato e'
    accettato anche come lista vera, perche' il dump puo' cambiare.
    """
    if valore is None:
        return []
    if isinstance(valore, list):
        return valore
    if isinstance(valore, str):
        try:
            parsed = json.loads(valore)
            return parsed if isinstance(parsed, list) else []
        except Exception:
            return []
    return []


def _leggi_master(path: Path, tipo: str, row_of: dict[str, int], n_canone: int):
    """Estrae (genere_ids, keyword_ids, coll, anno) per riga di canone da un JSONL TMDB.

    Streaming riga per riga: i due file insieme sono ~410 MB e il vincolo e' 512 MB di container.
    Nessun campo inventato: se un titolo del canone non e' nel dump, resta senza feature (e il
    metro lo dira' con `copertura_catalogo`).
    """
    generi: list[list[int]] = [[] for _ in range(n_canone)]
    keywords: list[list[int]] = [[] for _ in range(n_canone)]
    coll = np.full(n_canone, -1, dtype=np.int64)
    anno = np.full(n_canone, 0, dtype=np.int64)
    visti = 0
    with open(path, encoding="utf-8") as f:
        for linea in f:
            if not linea.strip():
                continue
            try:
                d = json.loads(linea)
            except Exception:
                continue
            tid = d.get("id")
            if tid is None:
                continue
            riga = row_of.get(f"{tipo}:{int(tid)}")
            if riga is None:
                continue
            visti += 1
            g = []
            for x in _lista(d.get("genres")):
                if isinstance(x, dict) and x.get("id") is not None:
                    g.append(int(x["id"]))
            k = []
            for x in _lista(d.get("keywords")):
                if isinstance(x, dict) and x.get("id") is not None:
                    nome = str(x.get("name", "")).strip().lower()
                    if nome and nome in NOISE_KEYWORDS:
                        continue
                    k.append(int(x["id"]))
            generi[riga] = g
            keywords[riga] = k
            c = d.get("collection_id")
            if isinstance(c, (int, float)) and not (isinstance(c, float) and np.isnan(c)) and int(c) > 0:
                coll[riga] = int(c)
            data = d.get("release_date") if tipo == "movie" else d.get("first_air_date")
            if isinstance(data, str) and len(data) >= 4 and data[:4].isdigit():
                anno[riga] = int(data[:4])
    return generi, keywords, coll, anno, visti


def costruisci_catalogo(
    master_movies: Path | None = None,
    master_tv: Path | None = None,
    *,
    keys: Sequence[str] | None = None,
    row_of: dict[str, int] | None = None,
) -> tuple[sp.csr_matrix, dict[str, Any]]:
    """Costruisce la matrice di catalogo (una riga per titolo di canone, L2-normalizzata).

    Colonne: generi (idf), keyword (idf), collezione (one-hot, peso alto), decennio (one-hot),
    flag anime. Vedi i pesi dichiarati sopra.
    """
    if keys is None or row_of is None:
        keys, row_of, _, _ = K.titoli()
    n = len(keys)
    m_p, t_p = percorso_sorgenti()
    master_movies = Path(master_movies) if master_movies else m_p
    master_tv = Path(master_tv) if master_tv else t_p
    for p in (master_movies, master_tv):
        if not p.is_file():
            raise FileNotFoundError(
                f"catalogo TMDB assente: {p}. Il metro di catalogo non inventa feature: "
                "passare METRO_CATALOGO_DIR / METRO_MASTER_MOVIES / METRO_MASTER_TV."
            )

    gen_m, kw_m, coll_m, anno_m, visti_m = _leggi_master(master_movies, "movie", row_of, n)
    gen_t, kw_t, coll_t, anno_t, visti_t = _leggi_master(master_tv, "tv", row_of, n)

    coll = np.where(coll_m > 0, coll_m, coll_t)
    anno = np.where(anno_m > 0, anno_m, anno_t)

    # Vocabolari
    generi_vocab = sorted({g for lst in (gen_m, gen_t) for kws in lst for g in kws})
    g_idx = {g: i for i, g in enumerate(generi_vocab)}
    df_kw: dict[int, int] = {}
    for lst in (kw_m, kw_t):
        for r, kws in enumerate(lst):
            for k in set(kws):
                df_kw[k] = df_kw.get(k, 0) + 1
    kw_vocab = sorted(df_kw)
    k_idx = {k: i for i, k in enumerate(kw_vocab)}
    coll_vocab = sorted({int(c) for c in coll if int(c) > 0})
    c_idx = {c: i for i, c in enumerate(coll_vocab)}
    dec_vocab = sorted({int(a) // 10 * 10 for a in anno if int(a) > 0})
    d_idx = {d: i for i, d in enumerate(dec_vocab)}

    anime = K.metadati().get("ANIME")

    off_g = 0
    off_k = len(generi_vocab)
    off_c = off_k + len(kw_vocab)
    off_d = off_c + len(coll_vocab)
    off_a = off_d + len(dec_vocab)
    n_col = off_a + 1

    # idf delle keyword: log(N/df), mai negativo (df <= N per costruzione)
    n_con_kw = max(sum(1 for lst in (kw_m, kw_t) for kws in lst if kws), 1)
    idf_kw = {k: float(np.log((1.0 + n_con_kw) / (1.0 + df))) + 1.0 for k, df in df_kw.items()}
    idf_gen = {g: float(np.log((1.0 + n) / (1.0 + sum(1 for lst in (gen_m, gen_t) for kws in lst if g in kws)))) + 1.0
               for g in generi_vocab}
    # normalizza gli idf su media 1 per non far dipendere la scala del coseno dalla taglia del vocabolario
    med_g = float(np.mean(list(idf_gen.values()))) if idf_gen else 1.0
    med_k = float(np.mean(list(idf_kw.values()))) if idf_kw else 1.0
    idf_gen = {g: v / med_g for g, v in idf_gen.items()}
    idf_kw = {k: v / med_k for k, v in idf_kw.items()}

    righe_i: list[int] = []
    cols_i: list[int] = []
    dati: list[float] = []
    for r in range(n):
        for g in set(gen_m[r]) | set(gen_t[r]):
            if g in g_idx:
                righe_i.append(r)
                cols_i.append(off_g + g_idx[g])
                dati.append(W_GENERE * idf_gen[g])
        for k in set(kw_m[r]) | set(kw_t[r]):
            if k in k_idx:
                righe_i.append(r)
                cols_i.append(off_k + k_idx[k])
                dati.append(W_KEYWORD * idf_kw[k])
        c = int(coll[r])
        if c in c_idx:
            righe_i.append(r)
            cols_i.append(off_c + c_idx[c])
            dati.append(W_COLL)
        a = int(anno[r])
        if a > 0 and (a // 10 * 10) in d_idx:
            righe_i.append(r)
            cols_i.append(off_d + d_idx[a // 10 * 10])
            dati.append(W_DECENNIO)
        if anime is not None and bool(anime[r]):
            righe_i.append(r)
            cols_i.append(off_a)
            dati.append(W_ANIME)

    X = sp.csr_matrix(
        (np.asarray(dati, dtype=np.float32), (np.asarray(righe_i, dtype=np.int32), np.asarray(cols_i, dtype=np.int32))),
        shape=(n, n_col),
    )
    X.sum_duplicates()
    norme = np.sqrt(np.asarray(X.multiply(X).sum(axis=1)).ravel()).astype(np.float64)
    norme[norme <= 1e-12] = 1.0
    X = (sp.diags(1.0 / norme) @ X).tocsr().astype(np.float32)

    meta = {
        "versione": CAT_VERSIONE,
        "n_canone": int(n),
        "n_colonne": int(n_col),
        "n_generi": len(generi_vocab),
        "n_keyword": len(kw_vocab),
        "n_collezioni": len(coll_vocab),
        "n_decenni": len(dec_vocab),
        "titoli_con_feature": int((np.diff(X.indptr) > 0).sum()),
        "titoli_visti_movie": visti_m,
        "titoli_visti_tv": visti_t,
        "sha_master_movies": _sha256_file(master_movies),
        "sha_master_tv": _sha256_file(master_tv),
        "pesi": {
            "genere": W_GENERE,
            "keyword": W_KEYWORD,
            "collezione": W_COLL,
            "decennio": W_DECENNIO,
            "anime": W_ANIME,
        },
    }
    return X, meta


def carica_catalogo(
    *,
    cache_dir: str | Path | None = None,
    forza: bool = False,
) -> tuple[sp.csr_matrix, dict[str, Any]]:
    """Carica l'artefatto di catalogo dalla cache; se manca o e' di un'altra provenienza, lo costruisce.

    La cache vive fuori dal repository (`METRO_CACHE`, default `.cache/metro`) e porta con se'
    gli sha256 dei due JSONL: se il dump TMDB cambia, l'artefatto si rigenera invece di servire
    in silenzio un catalogo vecchio.
    """
    m_p, t_p = percorso_sorgenti()
    if not m_p.is_file() or not t_p.is_file():
        raise FileNotFoundError(
            f"catalogo TMDB assente ({m_p}, {t_p}): il metro di catalogo non inventa feature."
        )
    sha_m = _sha256_file(m_p)
    sha_t = _sha256_file(t_p)
    c_dir = Path(cache_dir) if cache_dir else _cartella_cache()
    npz = c_dir / f"catalogo-{CAT_VERSIONE}.npz"
    js = c_dir / f"catalogo-{CAT_VERSIONE}.json"
    if not forza and npz.is_file() and js.is_file():
        try:
            meta = json.loads(js.read_text(encoding="utf-8"))
            if meta.get("sha_master_movies") == sha_m and meta.get("sha_master_tv") == sha_t:
                X = sp.load_npz(npz).tocsr()
                if X.shape[0] == int(meta.get("n_canone", -1)):
                    return X, meta
        except Exception:
            pass

    X, meta = costruisci_catalogo(m_p, t_p)
    c_dir.mkdir(parents=True, exist_ok=True)
    sp.save_npz(npz, X)
    js.write_text(json.dumps(meta, indent=2, sort_keys=True), encoding="utf-8")
    return X, meta


def sim_catalogo(X: sp.csr_matrix, righe: Iterable[int]) -> np.ndarray:
    """Coseno di catalogo fra le righe indicate (matrice densa k x k, righe gia' L2-normalizzate)."""
    idx = [int(r) for r in righe]
    if len(idx) < 2:
        return np.eye(len(idx), dtype=np.float64)
    sub = X[idx].astype(np.float64)
    return np.asarray((sub @ sub.T).todense(), dtype=np.float64)


def separazione_gruppi(
    X: sp.csr_matrix,
    gruppi: Sequence[Sequence[int]],
) -> dict[str, float]:
    """Quanto il catalogo separa gruppi etichettati (validazione umana del metro).

    Ritorna la similarita' media INTRA-gruppo, quella INTER-gruppo e la frazione di coppie
    intra-gruppo che sta sopra la mediana delle coppie inter-gruppo (AUC a coppie: 1,0 = il metro
    riproduce la separazione umana, 0,5 = il metro non vede alcuna differenza).
    """
    gruppi = [list(g) for g in gruppi if len(g) >= 2]
    if len(gruppi) < 2:
        return {"intra": float("nan"), "inter": float("nan"), "auc": float("nan"), "n_coppie_intra": 0.0}
    tutti = sorted({r for g in gruppi for r in g})
    S = sim_catalogo(X, tutti)
    pos = {r: i for i, r in enumerate(tutti)}
    intra: list[float] = []
    for g in gruppi:
        idx = [pos[r] for r in g]
        intra.extend(coppie(S[np.ix_(idx, idx)]).tolist())
    inter: list[float] = []
    for i in range(len(gruppi)):
        for j in range(i + 1, len(gruppi)):
            ia = [pos[r] for r in gruppi[i]]
            ib = [pos[r] for r in gruppi[j]]
            inter.extend(S[np.ix_(ia, ib)].ravel().tolist())
    ia_np = np.asarray(intra, dtype=np.float64)
    ie_np = np.asarray(inter, dtype=np.float64)
    if ia_np.size == 0 or ie_np.size == 0:
        return {"intra": float("nan"), "inter": float("nan"), "auc": float("nan"), "n_coppie_intra": 0.0}
    med = float(np.median(ie_np))
    return {
        "intra": float(ia_np.mean()),
        "inter": float(ie_np.mean()),
        "auc": float((ia_np > med).mean()),
        "n_coppie_intra": float(ia_np.size),
    }
