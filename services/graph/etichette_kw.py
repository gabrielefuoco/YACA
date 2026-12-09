"""etichette_kw.py — Mappa curata di etichette italiane per il naming dalle keyword (Ticket 07).

PERCHÉ ESISTE.
La Regola 1 del naming ispeziona le keyword dei primi 20 titoli serviti in una riga
(dalla matrice `kw-tfidf` del canone) e compone un nome solo quando trova una keyword
condivisa da almeno il 30% dei titoli (minimo 3) e presente in questa mappa.

VINCOLO DI QUALITÀ.
Una keyword senza etichetta in `ETICHETTE_KW` NON si usa mai: meglio astenersi e lasciare
la parola alla Regola 2 (tassonomia calibrata) o alla Regola 3 («Perché hai visto X e Y»)
che esporre token tecnici o inglesi come `aftercreditsstinger` o `woman director`.
"""
from __future__ import annotations

from collections import Counter
from typing import Iterable, Mapping, Sequence

from graph.parametri import (
    NAMING_KW_COPERTURA_MIN,
    NAMING_KW_SECONDA_RAPPORTO,
    NAMING_KW_TITOLI_MIN,
    NAMING_KW_TOP_TITOLI,
)

# ==============================================================================
# MAPPA CURATA KEYWORD -> ETICHETTA ITALIANA (59 voci, tutte presenti in vocab.json)
# ==============================================================================
# Esclusi intenzionalmente:
#   - tag tecnici/strutturali (`aftercreditsstinger`, `duringcreditsstinger`, `miniseries`,
#     `spin off`, `remake`, `woman director`, `short film`, `black and white`);
#   - flag di formato già gestiti a monte (`anime`, `adult animation`, `based on manga`);
#   - parole troppo generiche o rumorose (`murder`, `love`, `family`, `friendship`, `villain`).

ETICHETTE_KW: dict[str, str] = {
    # --- Commedia & Sitcom ---
    "sitcom": "Sitcom",
    "workplace comedy": "Commedia sul lavoro",
    "dark comedy": "Dark comedy",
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
    "based on novel or book": "Tratto da un libro",
    "based on true story": "Storie vere",
    "based on video game": "Dai videogiochi",
    "based on play or musical": "Teatro e musical",
    "biography": "Biografie",
    "sequel": "Seguiti",

    # --- Crime, Thriller & Mistero ---
    "thriller": "Thriller",
    "psychological thriller": "Thriller psicologico",
    "spy thriller": "Spy thriller",
    "espionage": "Spionaggio",
    "true crime": "True crime",
    "murder mystery": "Giallo investigativo",
    "detective": "Detective",
    "neo-noir": "Neo-noir",
    "film noir": "Film noir",
    "heist": "Colpi e rapine",
    "mafia": "Mafia",
    "serial killer": "Serial killer",

    # --- Fantascienza & Fantasy ---
    "space opera": "Space opera",
    "cyberpunk": "Cyberpunk",
    "dystopia": "Distopia",
    "post-apocalyptic future": "Post-apocalittico",
    "time travel": "Viaggi nel tempo",
    "artificial intelligence (a.i.)": "Intelligenza artificiale",
    "dark fantasy": "Dark fantasy",
    "high fantasy": "High fantasy",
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
            if kw in mappa_eff:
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

    nome = f"{best_label} · {second_label}" if second_label else best_label
    return nome, round(best_cov, 3)
