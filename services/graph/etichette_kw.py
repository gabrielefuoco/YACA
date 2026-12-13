"""etichette_kw.py — Mappa curata di etichette italiane per il naming dalle keyword (Ticket 07).

PERCHÉ ESISTE.
La Regola 1 del naming ispeziona le keyword dei primi 8 titoli SERVIITI in una riga (dalla matrice
`kw-tfidf` del canone) e compone un nome solo quando trova una keyword condivisa da almeno il 30%
dei titoli (minimo 3) e presente in questa mappa — 40% se la keyword non compare in nessuno dei
semi della riga (E40: l'evidenza da una sola fonte paga una soglia più alta).

VINCOLO DI QUALITÀ.
Una keyword senza etichetta in `ETICHETTE_KW` NON si usa mai: meglio astenersi e lasciare
la parola alla Regola 2 (tassonomia calibrata) o alla Regola 3 («Perché hai visto X e Y»)
che esporre token tecnici o inglesi come `aftercreditsstinger` o `woman director`.

STILE DELLE ETICHETTE (una sola casa, una sola voce).
Le etichette sono in italiano, con la sola iniziale maiuscola, senza `&` e senza inglese
quando esiste l'equivalente italiano (`Spy thriller` -> `Thriller di spionaggio`, `Dark comedy`
-> `Commedia nera`). Restano in inglese i nomi che in italiano sono il termine corrente
(`thriller`, `western`, `slasher`, `wrestling`, `space opera`). Il composto si fa solo con
`NAMING_SEPARATORE` (" · ") e ci sta dentro `NAMING_MAX_CHARS`: era l'unico modo perche'
righe diverse non finissero con tre separatori diversi (`·`, `&`, `/`).
"""
from __future__ import annotations

import math
from collections import Counter
from typing import Iterable, Mapping, Sequence

import numpy as np
import scipy.sparse as sp
from scipy.stats import binom

from graph.parametri import (
    NAMING_KW_COPERTURA_MIN,
    NAMING_KW_COPERTURA_TITOLI,
    NAMING_KW_SECONDA_RAPPORTO,
    NAMING_KW_TITOLI_MIN,
    NAMING_KW_TOP_TITOLI,
    NAMING_MAX_CHARS,
    NAMING_SEPARATORE,
)

# ==============================================================================
# KEYWORD STRUTTURALI (mai nella mappa tematica: descrivono formato/origine)
# ==============================================================================

STRUCTURAL_KEYWORDS: frozenset[str] = frozenset({
    "sequel",
    "prequel",
    "remake",
    "reboot",
    "spin off",
    "miniseries",
    "based on novel or book",
    "based on play or musical",
    "aftercreditsstinger",
    "duringcreditsstinger",
    "woman director",
    "short film",
    "black and white",
    "imax",
    "3d",
})

# ==============================================================================
# MAPPA CURATA KEYWORD -> ETICHETTA ITALIANA (56 voci, tutte presenti in vocab.json)
# ==============================================================================
# Esclusi intenzionalmente:
#   - tutte le `STRUCTURAL_KEYWORDS` (`sequel`, `based on novel or book`, `based on play or musical`, ...);
#   - flag di formato già gestiti a monte (`anime`, `adult animation`, `based on manga`);
#   - parole troppo generiche o rumorose (`murder`, `love`, `family`, `friendship`, `villain`).

ETICHETTE_KW: dict[str, str] = {
    # --- Commedia & Sitcom ---
    "sitcom": "Sitcom",
    "workplace comedy": "Commedia sul lavoro",
    "dark comedy": "Commedia nera",
    "romcom": "Commedia romantica",
    "satire": "Satira",

    # --- Animazione & Stile ---
    "3d animation": "Animazione 3D",
    "stop motion": "Stop-motion",
    "isekai": "Isekai",
    "mecha": "Mecha",

    # --- Supereroi & Fumetti ---
    "marvel cinematic universe (mcu)": "Marvel",
    "superhero": "Supereroi",
    "based on comic": "Dal fumetto",

    # --- Adattamenti & Origini ---
    "based on true story": "Storie vere",
    "based on video game": "Dai videogiochi",
    "biography": "Biografie",

    # --- Crime, Thriller & Mistero ---
    "thriller": "Thriller",
    "psychological thriller": "Thriller psicologico",
    "spy thriller": "Thriller di spionaggio",
    "espionage": "Spionaggio",
    "true crime": "True crime",
    "murder mystery": "Giallo investigativo",
    "detective": "Detective",
    "neo-noir": "Neo-noir",
    "film noir": "Film noir",
    "heist": "Colpi e rapine",
    "mafia": "Mafia",
    "serial killer": "Serial killer",
    # `fantasy` e `mystery` mancavano dalla mappa: righe evidenti (mondi immaginari, misteri) non
    # potevano ricevere un nome nemmeno con la parola giusta in 5 titoli su 8, perche' una keyword
    # fuori mappa non si usa mai (vincolo di qualita': meglio tacere che scrivere un token).
    "mystery": "Mistero",

    # --- Fantascienza & Fantasy ---
    "space opera": "Space opera",
    "cyberpunk": "Cyberpunk",
    "dystopia": "Distopia",
    "post-apocalyptic future": "Post-apocalittico",
    "time travel": "Viaggi nel tempo",
    "artificial intelligence (a.i.)": "Intelligenza artificiale",
    "dark fantasy": "Dark fantasy",
    "high fantasy": "High fantasy",
    "fantasy": "Fantasy",
    "magic": "Magia",
    "alien": "Alieni",

    # --- Horror ---
    "supernatural horror": "Horror soprannaturale",
    "slasher": "Slasher",
    "found footage": "Found footage",
    "zombie": "Zombie",
    "vampire": "Vampiri",

    # --- Storia, Epoca & Guerra ---
    "middle ages (476-1453)": "Medioevo",
    "atomic bomb": "Bomba atomica",
    "world war ii": "Seconda guerra mondiale",
    "period drama": "Dramma d'epoca",
    "samurai": "Samurai",
    "western": "Western",

    # --- Altri temi ---
    "martial arts": "Arti marziali",
    "medical drama": "Medical drama",
    "christmas": "Natale",
    "musical": "Musical",
    "wrestling": "Wrestling",
    "cooking": "Cucina",
    "nature documentary": "Documentari naturalistici",
    "sports documentary": "Documentari sportivi",
}


def nomina_da_keyword(
    titoli_kws: Sequence[Iterable[str]],
    kw_idf: Mapping[str, float] | None = None,
    mappa: Mapping[str, str] | None = None,
    min_copertura: float | None = None,
    min_titoli: int | None = None,
    top_titoli: int | None = None,
    rapporto_seconda: float | None = None,
) -> tuple[str | None, float]:
    """Compone il nome di una riga dalle keyword condivise dei suoi primi 20 titoli (Regola 1).

    Returns:
        (nome_composto | None, copertura_migliore)
        Restituisce `(None, 0.0)` quando nessuna keyword in mappa raggiunge la soglia.
    """
    mappa_eff = ETICHETTE_KW if mappa is None else mappa
    idf_eff = kw_idf or {}
    cov_min = NAMING_KW_COPERTURA_MIN if min_copertura is None else float(min_copertura)
    tit_min = NAMING_KW_TITOLI_MIN if min_titoli is None else int(min_titoli)
    n_top = NAMING_KW_TOP_TITOLI if top_titoli is None else int(top_titoli)
    sec_ratio = NAMING_KW_SECONDA_RAPPORTO if rapporto_seconda is None else float(rapporto_seconda)

    campione = list(titoli_kws)[:n_top]
    n_titoli = len(campione)
    if n_titoli < tit_min:
        return None, 0.0

    counts: Counter[str] = Counter()
    for kws in campione:
        for kw in set(kws):
            if kw in mappa_eff and kw not in STRUCTURAL_KEYWORDS:
                counts[kw] += 1

    candidates: list[tuple[float, float, int, str, str]] = []
    for kw, cnt in counts.items():
        if cnt < tit_min:
            continue
        cov = cnt / float(n_titoli)
        if cov < cov_min:
            continue
        score = cov * float(idf_eff.get(kw, 1.0))
        candidates.append((score, cov, cnt, kw, mappa_eff[kw]))

    if not candidates:
        return None, 0.0

    # Ordine deterministico: copertura pesata per IDF decrescente, poi copertura, poi conteggio, poi nome
    candidates.sort(key=lambda x: (-x[0], -x[1], -x[2], x[3]))
    best_score, best_cov, _, _, best_label = candidates[0]

    second_label: str | None = None
    for score2, _, _, _, label2 in candidates[1:]:
        if label2 == best_label:
            continue
        if score2 >= sec_ratio * best_score:
            second_label = label2
            break

    nome = f"{best_label}{NAMING_SEPARATORE}{second_label}" if second_label else best_label
    return nome, round(best_cov, 3)


def precalcola_bg_keyword_per_fascia(
    X_kw: sp.csr_matrix | None,
    kw_names: Sequence[str],
    mappa: Mapping[str, str] | None,
    is_tv: np.ndarray,
    fasce: np.ndarray,
) -> dict[tuple[str, str, int], float]:
    """Precalcola P(titolo di medium m e fascia f ha keyword w) con smoothing di Laplace."""
    if X_kw is None or not kw_names:
        return {}
    n_rows = int(X_kw.shape[0])
    if len(is_tv) != n_rows or len(fasce) != n_rows:
        return {}
    mappa_eff = ETICHETTE_KW if mappa is None else mappa
    kw_to_col = {
        name: i
        for i, name in enumerate(kw_names)
        if name in mappa_eff and name not in STRUCTURAL_KEYWORDS
    }
    if not kw_to_col:
        return {}
    bg: dict[tuple[str, str, int], float] = {}
    for med, tv_flag in (("movie", False), ("series", True)):
        for f in (0, 1, 2):
            mask = (is_tv == tv_flag) & (fasce == f)
            n_grp = int(mask.sum())
            if n_grp == 0:
                continue
            sub = X_kw[mask]
            col_nnz = np.asarray((sub > 0).sum(axis=0)).ravel()
            for kw, col in kw_to_col.items():
                bg[(kw, med, f)] = float((col_nnz[col] + 1.0) / (n_grp + 2.0))
    return bg


def nomina_da_keyword_stabile(
    titoli_kws: Sequence[Iterable[str]],
    titoli_fasce: Sequence[int] | None,
    seed_kws: Sequence[Iterable[str]] | None,
    medium: str,
    bg_per_fascia: Mapping[tuple[str, str, int], float] | None,
    mappa: Mapping[str, str] | None = None,
    min_copertura: float | None = None,
    min_titoli: int | None = None,
    top_titoli: int | None = None,
    min_lift: float = 2.5,
    max_pval: float = 0.01,
    rapporto_seconda: float | None = None,
    nomi_gia_usati: set[str] | None = None,
    kw_idf: Mapping[str, float] | None = None,
    min_copertura_titoli: float | None = None,
    max_chars: int | None = None,
    diag: dict[str, object] | None = None,
) -> tuple[str | None, float]:
    """Regola 1 stabile: lift stratificato per fascia + evidenza dai TITOLI SERVIITI e dai SEMI.

    LE DUE FONTI SI SOMMANO (E40). I titoli serviti sono l'evidenza principale (sono quello che
    l'utente vede), i semi aggiungono un'informazione indipendente: una keyword presente in
    ENTRAMBE le fonti e' un nome piu' solido di una presente in una sola, e per questo
    (a) paga una soglia di copertura piu' bassa (`min_copertura`, dai semi) contro
    `min_copertura_titoli` (solo titoli serviti, 40%) e (b) sta in un gradino superiore
    dell'ordinamento (`extra_tier`), che viene prima dello score statistico.

    Scelta del nome, in ordine: piu' titoli coperti > keyword piu' specifica (IDF piu' alto) >
    piu' corta. `max_chars` tiene il nome leggibile su Stremio; il nome composto "A · B" si usa
    solo se ci sta tutto, altrimenti resta la sola etichetta migliore.
    """
    mappa_eff = ETICHETTE_KW if mappa is None else mappa
    cov_min = NAMING_KW_COPERTURA_MIN if min_copertura is None else float(min_copertura)
    tit_min = NAMING_KW_TITOLI_MIN if min_titoli is None else int(min_titoli)
    n_top = NAMING_KW_TOP_TITOLI if top_titoli is None else int(top_titoli)
    sec_ratio = NAMING_KW_SECONDA_RAPPORTO if rapporto_seconda is None else float(rapporto_seconda)
    cov_tit = (
        NAMING_KW_COPERTURA_TITOLI if min_copertura_titoli is None else float(min_copertura_titoli)
    )
    max_len = int(NAMING_MAX_CHARS if max_chars is None else max_chars)
    bg_map = bg_per_fascia or {}
    idf_map = kw_idf or {}

    campione = [set(kws) for kws in list(titoli_kws)[:n_top]]
    n_tit = len(campione)
    if n_tit < tit_min:
        return None, 0.0

    fasce_c = list(titoli_fasce)[:n_tit] if titoli_fasce is not None else []
    if len(fasce_c) < n_tit:
        fasce_c.extend([1] * (n_tit - len(fasce_c)))

    seed_union = {kw for s_kws in (seed_kws or ()) for kw in s_kws}
    counts: Counter[str] = Counter()
    for kws in campione:
        for kw in kws:
            if kw in mappa_eff and kw not in STRUCTURAL_KEYWORDS:
                counts[kw] += 1

    # (tier, copertura, idf, score, pval, kw, label): il tier dice quante fonti portano l'evidenza
    scored: list[tuple[int, float, float, float, float, str, str]] = []
    for kw, cnt in counts.items():
        if cnt < tit_min:
            continue
        cov = cnt / float(n_tit)
        in_seeds = kw in seed_union
        if cov < (cov_min if in_seeds else cov_tit):
            continue

        # Conteggio atteso data la fascia di popolarità dei titoli in testa
        mu = 0.0
        for f in fasce_c:
            key_bg = (kw, medium, int(f))
            if key_bg in bg_map:
                mu += bg_map[key_bg]
            elif kw in idf_map:
                mu += min(0.5, max(1e-4, math.exp(-float(idf_map[kw]))))
            else:
                mu += 0.15

        p_eff = min(max(mu / n_tit, 1e-4), 0.999)
        lift = cnt / max(mu, 0.05)
        pval = float(binom.sf(cnt - 1, n_tit, p_eff))

        # Filtro anti-banale (blocca keyword generiche sui blockbuster)
        if lift < min_lift or pval > max_pval:
            continue

        # Score: sorpresa statistica * log(lift) * bonus ancoraggio (usato solo a parita' di
        # copertura e di IDF: la preferenza dichiarata e' copertura > specificita' > brevita').
        score = (-math.log10(max(pval, 1e-12))) * math.log1p(lift) * (1.25 if in_seeds else 1.0)
        scored.append((1 if in_seeds else 0, cov, float(idf_map.get(kw, 1.0)), score, pval, kw, mappa_eff[kw]))

    if not scored:
        return None, 0.0

    # Piu' fonti prima, poi piu' titoli coperti, poi keyword piu' specifica, poi piu' corta.
    scored = [c for c in scored if len(c[6]) <= max_len]
    if not scored:
        return None, 0.0
    scored.sort(
        key=lambda x: (-x[0], -x[1], -x[2], len(x[6]), -x[3], x[5])
    )
    usati = nomi_gia_usati or set()

    # Scegli la prima etichetta non già assegnata a un'altra riga
    best_idx = -1
    for idx_c, cand in enumerate(scored):
        if cand[6] not in usati:
            best_idx = idx_c
            break
    if best_idx < 0:
        return None, 0.0

    best_score, best_cov = scored[best_idx][3], scored[best_idx][1]
    best_label = scored[best_idx][6]
    second_label: str | None = None
    for cand2 in scored[best_idx + 1:]:
        label2, score2 = cand2[6], cand2[3]
        if label2 == best_label or label2 in usati:
            continue
        if score2 >= sec_ratio * best_score:
            composto = f"{best_label}{NAMING_SEPARATORE}{label2}"
            if composto not in usati and len(composto) <= max_len:
                second_label = label2
                break

    nome = f"{best_label}{NAMING_SEPARATORE}{second_label}" if second_label else best_label
    if diag is not None:
        diag.update(
            {
                "regola": "keyword",
                "keyword": scored[best_idx][5],
                "etichetta": best_label,
                "copertura": round(best_cov, 3),
                "n_titoli": n_tit,
                "fonti": "semi+titoli" if scored[best_idx][0] else "titoli",
                "idf": round(float(scored[best_idx][2]), 3),
            }
        )
    return nome, round(best_cov, 3)
