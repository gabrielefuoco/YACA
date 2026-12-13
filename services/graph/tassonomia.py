"""tassonomia.py — Vocabolario controllato di voci tematiche e motore di naming (Ticket 07 + v4).

PERCHÉ ESISTE.
Le euristiche legacy generavano nomi fragili basati su percentuali numeriche («87% Dramma») o
sulla sola copertura maggioritaria dei semi, che su cluster piccoli produceva falsi positivi
(es. {House of the Dragon, Wonder Man} -> «Sitcom animate»).
Questo modulo orchestra il naming deterministico, con astensione onesta. QUATTRO fonti, UNA sola
classifica: si sceglie per copertura dei titoli in testa, poi per specificità, poi per confidenza
(la revisione del 13/12/2026 ha tolto l'ordine fisso: una keyword al 37% non deve battere una
voce tassonomica all'87% solo perché la regola viene prima):
0. `saga`: la collezione TMDB del franchise, se i semi sono quel franchise e almeno un titolo
   servito lo mostra (`nomina_da_saga`);
1. `keyword`: le keyword condivise sui primi `NAMING_KW_TOP_TITOLI` titoli serviti, rese con la
   mappa curata di `etichette_kw.py`;
2. `tassonomia`: le voci curate, con test binomiale su SEMI e TITOLI SERVIITI, correzione di
   Bonferroni, margine, confidenza e le tre guardie (`firma`, due keyword distinte, coerenza con
   i titoli serviti);
3. `perche_hai_visto`: astensione trasparente, in due formule scelte da un CRC dei semi
   («Perché hai visto X» / «Altri come X»), corta e deterministica.
"""
from __future__ import annotations

import math
import zlib
from dataclasses import dataclass, field
from typing import Any, Iterable, Mapping, Sequence

import numpy as np
from scipy.stats import binom, chi2

from graph.etichette_kw import (
    ETICHETTE_KW,
    nomina_da_keyword_stabile,
    precalcola_bg_keyword_per_fascia,
)
from graph.parametri import (
    NAMING_FALLBACK_MAX_CHARS,
    TASSONOMIA_COPERTURA_TITOLI_MIN,
    TASSONOMIA_IDF_SINGOLA,
    NAMING_KW_TOP_TITOLI,
    NAMING_MAX_CHARS,
    SAGA_QUOTA_SEMI,
    SAGA_MIN_CHARS,
    SAGA_SEMI_MIN,
    TASSONOMIA_ALPHA_FWER,
    TASSONOMIA_CONF_MIN,
    TASSONOMIA_MARGINE_MIN,
    TASSONOMIA_MIN_MEMBRI,
)


@dataclass(frozen=True)
class TaxonomyEntry:
    """Definizione dichiarativa di una voce della tassonomia controllata YACA."""
    nome: str
    tema: str
    priorita: int
    derived_from_data: bool
    data_note: str
    keywords: frozenset[str] = field(default_factory=frozenset)
    medium: str | None = None
    anime: bool | None = None
    adulto: bool | None = None
    languages: frozenset[str] | None = None
    countries: frozenset[str] | None = None
    collections: frozenset[str] | None = None
    min_confidence: float = 0.50
    excluded_keywords: frozenset[str] = field(default_factory=frozenset)
    excluded_languages: frozenset[str] | None = None
    # `firma`: le keyword che portano la parte DISCRIMINANTE del nome. Se la lista non e' vuota,
    # almeno una deve comparire nei membri. Serve ai nomi che affermano qualcosa che il resto del
    # vocabolario non dice: «Poliziesco britannico» senza `scotland yard` / `british crime` era
    # un nome che asseriva la nazionalita' senza averne la prova (usciva su Better Call Saul,
    # I Soprano e Chernobyl). Vuoto = nessun vincolo (comportamento storico).
    firma: frozenset[str] = field(default_factory=frozenset)


# ==============================================================================
# VOCABOLARIO CONTROLLATO: 36 VOCI TEMATICHE IN ITALIANO
# ==============================================================================

TASSONOMIA_36: tuple[TaxonomyEntry, ...] = (
    # --- Animazione & Anime (6 voci) ---
    TaxonomyEntry(
        nome="Anime shōnen",
        tema="Animazione & Anime",
        priorita=90,
        derived_from_data=True,
        data_note="Derivato dai dati: warnok S1, moppierhead S2, castoffcrown S1",
        keywords=frozenset({"shounen", "super power", "seinen", "ninja", "martial arts"}),
        anime=True,
    ),
    TaxonomyEntry(
        nome="Anime romantici",
        tema="Animazione & Anime",
        priorita=85,
        derived_from_data=True,
        data_note="Derivato dai dati: castoffcrown S2 (Gachiakuta, Polar Opposites)",
        keywords=frozenset({"slice of life", "romance", "school life", "shoujo"}),
        anime=True,
    ),
    TaxonomyEntry(
        nome="Animazione d'autore",
        tema="Animazione & Anime",
        priorita=80,
        derived_from_data=True,
        data_note="Derivato dai dati: film d'autore Studio Ghibli, Satoshi Kon e lungometraggi animati d'autore",
        keywords=frozenset({"studio ghibli", "philosophical", "author animation", "surrealism", "stop motion", "independent animation", "adult animation"}),
        anime=None,
        medium="movie",
    ),
    TaxonomyEntry(
        nome="Sitcom animate",
        tema="Animazione & Anime",
        priorita=90,
        derived_from_data=True,
        data_note="Derivato dai dati: hammers-lists S2, sappss S3, moppierhead S1, 1jacobjohn S3",
        keywords=frozenset({"dysfunctional family", "adult humor", "family conflict", "sitcom", "parody"}),
        anime=False,
        medium="series",
    ),
    TaxonomyEntry(
        nome="Animazione per famiglie",
        tema="Animazione & Anime",
        priorita=80,
        derived_from_data=True,
        data_note="Derivato dai dati: sappss S1 (Elio, Jumpers, La gang del bosco)",
        keywords=frozenset({"3d animation", "anthropomorphism", "pixar", "dreamworks", "villain"}),
        anime=False,
        medium="movie",
    ),
    TaxonomyEntry(
        nome="Animazione per adulti",
        tema="Animazione & Anime",
        priorita=85,
        derived_from_data=True,
        data_note="Derivato dai dati: warnok S4, castoffcrown e flixinatoor99 (Invincible, Blue Eye Samurai, BoJack, Bob's Burgers)",
        keywords=frozenset({"adult animation", "dark fantasy", "satire", "absurdist humor", "cartoon"}),
        anime=False,
        medium="series",
        firma=frozenset({"adult animation"}),
    ),

    # --- Fantascienza & Fantasy (7 voci) ---
    TaxonomyEntry(
        nome="Space opera",
        tema="Fantascienza & Fantasy",
        priorita=95,
        derived_from_data=True,
        data_note="Derivato dai dati: warnok S3 (Star Wars, Mandalorian)",
        keywords=frozenset({"space opera", "space travel", "galaxy", "spacecraft", "star wars"}),
        firma=frozenset({"space opera", "space travel", "galaxy", "spacecraft", "star wars"}),
    ),
    TaxonomyEntry(
        nome="Fantascienza d'invasione",
        tema="Fantascienza & Fantasy",
        priorita=85,
        derived_from_data=True,
        data_note="Derivato dai dati: sangam456 S2 e cluster alieni di warnok",
        keywords=frozenset({"alien invasion", "alien", "alien monster", "extraterrestrial"}),
    ),
    TaxonomyEntry(
        nome="Fantascienza post-apocalittica",
        tema="Fantascienza & Fantasy",
        priorita=80,
        derived_from_data=True,
        data_note="Derivato dai dati: warnok S2 e franchise Fallout",
        keywords=frozenset({"post-apocalyptic future", "dystopia", "wasteland", "survival"}),
    ),
    TaxonomyEntry(
        nome="Cyberpunk",
        tema="Fantascienza & Fantasy",
        priorita=80,
        derived_from_data=True,
        data_note="Derivato dai dati: 1jacobjohn S2 (Outside the Wire, Upgrade)",
        keywords=frozenset({"cyberpunk", "transhumanism", "artificial intelligence (a.i.)", "cyborg", "near future"}),
        firma=frozenset({"cyberpunk", "cyborg", "transhumanism", "near future"}),
    ),
    TaxonomyEntry(
        nome="Magia e stregoneria",
        tema="Fantascienza & Fantasy",
        priorita=85,
        derived_from_data=True,
        data_note="Derivato dai dati: moppierhead S3/S4 e flixinatoor99 S6 (Harry Potter, Wicked)",
        keywords=frozenset({"wizard", "witch", "magic", "spell", "sorcery"}),
    ),
    TaxonomyEntry(
        nome="Supereroi",
        tema="Fantascienza & Fantasy",
        priorita=80,
        derived_from_data=True,
        data_note="Derivato dai dati: 1jacobjohn S5 e flixinatoor99 S7 (Superman, Avatar)",
        keywords=frozenset({"superhero", "super power", "based on comic", "marvel cinematic universe (mcu)"}),
    ),
    TaxonomyEntry(
        nome="Viaggi nel tempo",
        tema="Fantascienza & Fantasy",
        priorita=80,
        derived_from_data=False,
        data_note="Pattern tematico classico di catalogo fantascientifico",
        keywords=frozenset({"time travel", "multiverse", "alternate timeline", "alternate reality"}),
    ),

    # --- Thriller, Giallo & Crime (6 voci) ---
    TaxonomyEntry(
        nome="Giallo investigativo",
        tema="Crime, Thriller & Mistero",
        priorita=85,
        derived_from_data=True,
        data_note="Derivato dai dati: pepsipex S1, pepsipex S2 e sangam456 S1",
        keywords=frozenset({"murder mystery", "whodunit", "detective", "investigation", "homicide detective"}),
    ),
    TaxonomyEntry(
        nome="True crime",
        tema="Crime, Thriller & Mistero",
        priorita=90,
        derived_from_data=True,
        data_note="Derivato dai dati: sappss S5 e 1jacobjohn S4 / S6",
        keywords=frozenset({"true crime", "crime documentary", "serial killer", "dramatization"}),
        firma=frozenset({"true crime", "crime documentary"}),
    ),
    TaxonomyEntry(
        nome="Thriller di spionaggio",
        tema="Crime, Thriller & Mistero",
        priorita=85,
        derived_from_data=True,
        data_note="Derivato dai dati: pepsipex S4 (Slow Horses, Lioness, The Agency)",
        keywords=frozenset({"spy", "spy thriller", "espionage", "secret agent", "british spy", "central intelligence agency (cia)"}),
    ),
    TaxonomyEntry(
        nome="Thriller psicologico",
        tema="Crime, Thriller & Mistero",
        priorita=80,
        derived_from_data=True,
        data_note="Derivato dai dati: sappss S2 e pepsipex S2",
        keywords=frozenset({"psychological thriller", "mental illness", "paranoia", "obsession", "hallucination"}),
    ),
    TaxonomyEntry(
        nome="Mafia e gangster",
        tema="Crime, Thriller & Mistero",
        priorita=75,
        derived_from_data=False,
        data_note="Pattern classico crime / mafia del catalogo",
        keywords=frozenset({"organized crime", "mafia", "drug cartel", "gangster", "heist"}),
    ),
    TaxonomyEntry(
        nome="Horror soprannaturale",
        tema="Crime, Thriller & Mistero",
        priorita=85,
        derived_from_data=True,
        data_note="Derivato dai dati: carverclan S1 (I peccatori, Stranger Things) e pepsipex S5",
        keywords=frozenset({"supernatural horror", "demon", "possession", "ghost", "haunted house", "supernatural"}),
    ),

    # --- Comedy & Sitcom (4 voci) ---
    TaxonomyEntry(
        nome="Sitcom",
        tema="Comedy & Sitcom",
        priorita=75,
        derived_from_data=True,
        data_note="Derivato dai dati: 1jacobjohn S1 (The King of Queens, My Name Is Earl)",
        keywords=frozenset({"sitcom", "workplace comedy"}),
        anime=False,
        medium="series",
    ),
    TaxonomyEntry(
        nome="Commedia satirica",
        tema="Comedy & Sitcom",
        priorita=75,
        derived_from_data=True,
        data_note="Derivato dai dati: flixinatoor99 S3 (Spider-Noir, Parks & Rec, White Lotus)",
        keywords=frozenset({"satire", "social satire", "political satire", "parody"}),
    ),
    TaxonomyEntry(
        nome="Commedia nera",
        tema="Comedy & Sitcom",
        priorita=70,
        derived_from_data=True,
        data_note="Derivato dai dati: sappss S7 (Brassic, This Country)",
        keywords=frozenset({"dark comedy", "black comedy", "crude comedy"}),
    ),
    TaxonomyEntry(
        nome="Commedia romantica",
        tema="Comedy & Sitcom",
        priorita=80,
        derived_from_data=True,
        data_note="Derivato dai dati: commedie romantiche classiche e moderne (es. Vacanze romane, One Day, Maxton Hall)",
        keywords=frozenset({"romantic comedy", "romcom", "friends to lovers", "love triangle", "first love", "screwball comedy"}),
        anime=False,
        medium=None,
    ),

    # --- Drama, Epoca & Internazionale (6 voci) ---
    TaxonomyEntry(
        nome="Dramma d'epoca",
        tema="Drama & Internazionale",
        priorita=85,
        derived_from_data=True,
        data_note="Derivato dai dati: pepsipex S3 (La valle dell'Eden, The Forsytes)",
        keywords=frozenset({"period drama", "costume drama", "historical fiction", "19th century", "victorian era"}),
    ),
    TaxonomyEntry(
        nome="Medical drama",
        tema="Drama & Internazionale",
        priorita=90,
        derived_from_data=True,
        data_note="Derivato dai dati: hammers-lists S1 (The Good Doctor, Chicago Med, 9-1-1)",
        keywords=frozenset({"medical drama", "hospital", "doctor", "nurse", "surgery"}),
        medium="series",
        firma=frozenset({"medical drama", "hospital", "doctor", "nurse", "surgery"}),
    ),
    TaxonomyEntry(
        nome="Thriller coreano",
        tema="Drama & Internazionale",
        priorita=85,
        derived_from_data=True,
        data_note="Derivato dai dati: titoli thriller/crime K-drama in castoffcrown e warnok",
        keywords=frozenset({"revenge", "investigation", "murder", "thriller", "serial killer"}),
        languages=frozenset({"ko"}),
    ),
    TaxonomyEntry(
        nome="Dramma coreano",
        tema="Drama & Internazionale",
        priorita=80,
        derived_from_data=True,
        data_note="Derivato dai dati: castoffcrown S4 (Hospital Playlist, Four Hands Two Sonatas)",
        keywords=frozenset({"romance", "friendship", "melodrama", "family", "bromance"}),
        languages=frozenset({"ko"}),
    ),
    TaxonomyEntry(
        nome="Commedia romantica asiatica",
        tema="Drama & Internazionale",
        priorita=80,
        derived_from_data=True,
        data_note="Derivato dai dati: romance asiatiche televisive e cinematografiche",
        keywords=frozenset({"romance", "romantic comedy", "first love", "youth"}),
        languages=frozenset({"ko", "ja", "zh"}),
    ),
    TaxonomyEntry(
        nome="Autore contemporaneo",
        tema="Drama & Internazionale",
        priorita=85,
        derived_from_data=True,
        data_note="Derivato dai dati: castoffcrown arthouse contemporaneo (Kore-eda, PTA, Wenders, Jarmusch, Hamaguchi, Reichardt, Baker, Bong Joon-ho)",
        keywords=frozenset({
            "arthouse", "independent film", "criterion collection", "slow cinema",
            "mumblecore", "magic realism", "social commentary", "character study",
            "existentialism", "slice of life", "semi autobiographical", "surrealism",
            "woman director", "philosophical", "neo-noir", "poetry", "fictional biography",
            "meditative", "absurdist", "dark comedy",
        }),
        medium="movie",
        anime=False,
        excluded_keywords=frozenset({
            "superhero", "marvel cinematic universe (mcu)", "giant monster", "kaiju",
            "space opera", "freedom fighter", "action hero", "shark", "dinosaur", "holiday",
        }),
        excluded_languages=frozenset({"te", "ta", "kn", "ml"}),
    ),
    TaxonomyEntry(
        nome="Classici d'autore",
        tema="Drama & Internazionale",
        priorita=85,
        derived_from_data=True,
        data_note="Derivato dai dati: castoffcrown classici d'autore (Kurosawa, Ozu, Antonioni, Godard, Melville, Kassovitz, Scorsese, Lang, Malle, Tarkovsky, Hitchcock)",
        keywords=frozenset({
            "film noir", "neo realism", "italian neo realism", "french new wave",
            "nouvelle vague", "german expressionism", "expressionism", "new german cinema",
            "new hollywood", "pre-code", "poetic realism", "criterion collection",
            "world war ii", "french resistance", "holocaust (shoah)", "fascism",
            "road movie", "psychological drama", "existentialism",
        }),
        medium="movie",
        anime=False,
        excluded_keywords=frozenset({
            "romantic comedy", "romcom", "screwball comedy", "forbidden love", "superhero", "freedom fighter",
            "action hero", "giant monster", "kaiju", "space opera", "holiday", "christmas",
        }),
    ),

    # --- Documentari, Sport & Spettacolo (7 voci) ---
    TaxonomyEntry(
        nome="Wrestling",
        tema="Sport & Documentari",
        priorita=95,
        derived_from_data=True,
        data_note="Derivato dai dati: moppierhead S5 (SmackDown, Raw, Sumo)",
        keywords=frozenset({"wrestling", "sports entertainment", "wwe", "professional wrestling", "sumo", "prowrestling"}),
    ),
    TaxonomyEntry(
        nome="Documentari naturalistici",
        tema="Sport & Documentari",
        priorita=85,
        derived_from_data=True,
        data_note="Derivato dai dati: sappss S4 e 1jacobjohn S15 (Big Beasts, Pianeta preistorico)",
        keywords=frozenset({"nature documentary", "nature", "wildlife", "ocean", "animals", "farm"}),
    ),
    TaxonomyEntry(
        nome="Documentari sportivi",
        tema="Sport & Documentari",
        priorita=85,
        derived_from_data=True,
        data_note="Derivato dai dati: Formula 1, MotoGP, basket, calcio e grandi atleti",
        keywords=frozenset({
            "sports documentary", "athlete", "racing", "formula 1", "car race", "football (soccer)",
            "soccer", "tennis", "olympic games", "basketball", "motorcycle race", "extreme sport",
            "championship", "world cup", "boxing",
        }),
    ),
    TaxonomyEntry(
        nome="Cucina",
        tema="Sport & Documentari",
        priorita=80,
        derived_from_data=True,
        data_note="Derivato dai dati: serie e documentari gastronomici, chef e food",
        keywords=frozenset({"cooking", "culinary", "food", "chef", "restaurant", "baking", "gastronomy", "foodie", "cuisine"}),
    ),
    TaxonomyEntry(
        nome="Motori e corse",
        tema="Sport & Documentari",
        priorita=85,
        derived_from_data=True,
        data_note="Derivato dai dati: 1jacobjohn S14 (Car Masters, The Grand Tour)",
        keywords=frozenset({"automobile", "car race", "classic cars", "car restoration"}),
    ),
    TaxonomyEntry(
        nome="Teatro e musical",
        tema="Sport & Documentari",
        priorita=85,
        derived_from_data=True,
        data_note="Derivato dai dati: carverclan S2 (Peter Pan Goes Wrong, Great Performances)",
        keywords=frozenset({"filmed theater", "based on play or musical", "stage musical"}),
    ),
    TaxonomyEntry(
        nome="Fede e spiritualità",
        tema="Sport & Documentari",
        priorita=80,
        derived_from_data=True,
        data_note="Derivato dai dati: 1jacobjohn S8 (The Chosen, Il re dei re)",
        keywords=frozenset({"christian faith", "christian film", "religion", "spirituality"}),
    ),

    # --- Estensioni tematiche basate sul censimento dei cluster ---
    TaxonomyEntry(
        nome="Cinema indiano",
        tema="Drama & Internazionale",
        priorita=90,
        derived_from_data=True,
        data_note="Derivato dai dati: produzioni Bollywood, Tollywood e Kollywood (RRR, Jawan, KGF, Dangal, Pathaan)",
        languages=frozenset({"hi", "te", "ta", "kn", "ml"}),
    ),
    TaxonomyEntry(
        nome="Western contemporaneo",
        tema="Drama & Internazionale",
        priorita=85,
        derived_from_data=True,
        data_note="Derivato dai dati: universo Yellowstone / Taylor Sheridan e neo-western (1883, 1923, Mayor of Kingstown)",
        keywords=frozenset({"neo-western", "western", "montana", "ranch", "cowboy", "frontier"}),
    ),
    TaxonomyEntry(
        nome="Blockbuster d'azione",
        tema="Crime, Thriller & Mistero",
        priorita=85,
        derived_from_data=True,
        data_note="Derivato dai dati: franchise action e thriller (John Wick, Sisu, The Accountant, Bullet Train, The Gray Man)",
        keywords=frozenset({"assassin", "hitman", "revenge", "secret agent", "hand to hand combat", "action hero"}),
        medium="movie",
    ),
    TaxonomyEntry(
        nome="Commedia d'azione",
        tema="Comedy & Sitcom",
        priorita=80,
        derived_from_data=True,
        data_note="Derivato dai dati: blockbuster d'azione comica streaming (Red Notice, The Adam Project, The Man from Toronto, Uncharted)",
        keywords=frozenset({"action comedy", "buddy comedy", "caper", "heist", "treasure hunt"}),
        medium="movie",
    ),
    TaxonomyEntry(
        nome="Mostri e creature",
        tema="Fantascienza & Fantasy",
        priorita=85,
        derived_from_data=True,
        data_note="Derivato dai dati: creature marine, kaiju e dinosauri (Shark, Meg, Jurassic Park, Godzilla e Kong, Crawl)",
        keywords=frozenset({"shark", "giant monster", "creature feature", "dinosaur", "kaiju", "monster attack", "monster"}),
        medium="movie",
    ),
    TaxonomyEntry(
        nome="Storie di Natale",
        tema="Comedy & Sitcom",
        priorita=90,
        derived_from_data=True,
        data_note="Derivato dai dati: commedie e pellicole natalizie (Nutcrackers, Family Switch, Qualcuno salvi il Natale, Il Grinch)",
        keywords=frozenset({"christmas", "santa claus", "holiday", "christmas party"}),
        medium="movie",
    ),
    TaxonomyEntry(
        nome="Samurai e jidaigeki",
        tema="Drama & Internazionale",
        priorita=85,
        derived_from_data=True,
        data_note="Derivato dai dati: drammi storici feudali giapponesi (Shōgun, Sanjuro, La sfida del samurai, Rurouni Kenshin)",
        keywords=frozenset({"samurai", "jidaigeki", "bakumatsu", "feudal japan", "swordplay", "katana", "ronin"}),
        firma=frozenset({"samurai", "jidaigeki", "ronin"}),
    ),
    TaxonomyEntry(
        nome="Poliziesco britannico",
        tema="Crime, Thriller & Mistero",
        priorita=85,
        derived_from_data=True,
        data_note="Derivato dai dati: serie poliziesche e procedurali UK (Vera, Unforgotten, Happy Valley, McDonald & Dodds)",
        keywords=frozenset({"police detective", "police procedural", "murder investigation", "british crime", "scotland yard"}),
        medium="series",
        # `british crime` non esiste nel vocabolario del canone: la firma reale e' `scotland yard`.
        # Se nemmeno quella c'e', il nome non si usa — meglio «Crime» o l'astensione di un nome
        # che afferma «britannico» su Chernobyl e I Soprano.
        firma=frozenset({"scotland yard", "british crime"}),
        countries=frozenset({"GB"}),
    ),
    TaxonomyEntry(
        nome="Storie LGBTQ+",
        tema="Drama & Internazionale",
        priorita=85,
        derived_from_data=True,
        data_note="Derivato dai dati: serie e film a tematica queer (Young Royals, Uno di noi sta mentendo, Heartstopper, Fellow Travelers)",
        keywords=frozenset({"lgbt", "gay theme", "boys' love (bl)", "queer", "lesbian theme"}),
    ),
    TaxonomyEntry(
        nome="Giallo classico",
        tema="Crime, Thriller & Mistero",
        priorita=85,
        derived_from_data=True,
        data_note="Derivato dai dati: adattamenti Agatha Christie e gialli deduttivi leggeri (Ludwig, Professor T, Towards Zero)",
        keywords=frozenset({"cosy crime", "whodunit", "agatha christie", "amateur detective"}),
    ),
)


# ==============================================================================
# VALUTAZIONE E ASSEGNAZIONE ETICHETTA
# ==============================================================================

def valuta_cluster(
    cluster_evidence: dict[str, Any],
    entry: TaxonomyEntry,
) -> tuple[bool, float]:
    """Verifica deterministica se il cluster soddisfa i requisiti della voce tassonomica."""
    sz = int(cluster_evidence.get("size", 0))
    if sz <= 0:
        return False, 0.0

    # 1. Filtro medium
    if entry.medium and cluster_evidence.get("medium") != entry.medium:
        return False, 0.0

    # 2. Filtro Anime
    anime_pct = float(cluster_evidence.get("anime_pct", 0.0))
    if entry.anime is True and anime_pct < 0.5:
        return False, 0.0
    if entry.anime is False and anime_pct >= 0.5:
        return False, 0.0

    # 3. Filtro Adulto
    adult_pct = float(cluster_evidence.get("adult_pct", 0.0))
    if entry.adulto is True and adult_pct < 0.5:
        return False, 0.0
    if entry.adulto is False and adult_pct >= 0.5:
        return False, 0.0

    # 4. Filtro Lingua dominante
    if entry.languages:
        langs: dict[str, int] = cluster_evidence.get("languages", {})
        tot_langs = sum(langs.values())
        if tot_langs == 0:
            return False, 0.0
        match_l = sum(cnt for l, cnt in langs.items() if l in entry.languages)
        if (match_l / tot_langs) < 0.5:
            return False, 0.0

    # 4a-bis. Filtro Paese dominante (il campo esisteva dal Ticket 07 e non veniva mai applicato:
    # nessuna voce lo dichiarava, ma ora che lingua e paese arrivano dall'artefatto e' una prova
    # che si puo' chiedere, e serve ai nomi che affermano una nazionalita').
    if entry.countries:
        paesi: dict[str, int] = cluster_evidence.get("countries", {})
        tot_paesi = sum(paesi.values())
        if tot_paesi == 0:
            return False, 0.0
        match_p = sum(cnt for p, cnt in paesi.items() if p in entry.countries)
        if (match_p / tot_paesi) < 0.5:
            return False, 0.0

    # 4b. Filtro Lingue escluse
    if entry.excluded_languages:
        langs_ex: dict[str, int] = cluster_evidence.get("languages", {})
        tot_langs_ex = sum(langs_ex.values())
        if tot_langs_ex > 0:
            match_ex = sum(cnt for l, cnt in langs_ex.items() if l in entry.excluded_languages)
            if (match_ex / tot_langs_ex) > 0.15:
                return False, 0.0

    # 4c. Filtro Keyword escluse
    if entry.excluded_keywords:
        member_kws_ex: list[set[str]] = cluster_evidence.get("member_kws", [])
        if member_kws_ex:
            match_ex_k = sum(1 for kws in member_kws_ex if any(k in entry.excluded_keywords for k in kws))
            if (match_ex_k / float(sz)) > 0.15:
                return False, 0.0
        else:
            kw_counts_ex: dict[str, int] = cluster_evidence.get("kw_counts", {})
            match_ex_k = sum(kw_counts_ex.get(k, 0) for k in entry.excluded_keywords)
            if (match_ex_k / float(sz)) > 0.15:
                return False, 0.0

    # 4d. Firma: la parte discriminante del nome deve comparire nei membri
    if entry.firma:
        member_kws_f: list[set[str]] = cluster_evidence.get("member_kws", [])
        if member_kws_f:
            if not any(kws & entry.firma for kws in member_kws_f):
                return False, 0.0
        else:
            kw_counts_f: dict[str, int] = cluster_evidence.get("kw_counts", {})
            if not any(kw_counts_f.get(k, 0) > 0 for k in entry.firma):
                return False, 0.0

    # 5. Copertura keyword sui membri del cluster
    member_kws: list[set[str]] = cluster_evidence.get("member_kws", [])
    if member_kws and entry.keywords:
        covered = sum(1 for kws in member_kws if any(k in entry.keywords for k in kws))
        coverage = float(covered) / float(sz)
    elif entry.keywords:
        kw_counts: dict[str, int] = cluster_evidence.get("kw_counts", {})
        covered_counts = [kw_counts.get(k, 0) for k in entry.keywords if k in kw_counts]
        coverage = (max(covered_counts) / float(sz)) if covered_counts else 0.0
    else:
        coverage = 1.0

    if coverage < entry.min_confidence:
        return False, coverage

    return True, coverage


_DEFAULT_PRIOR_FALLBACK: float = 0.02

# Cache in memoria per IDF delle keyword e prior tassonomia calcolati una volta sul canone.
# Chiave: (percorso_vocab, percorso_tfidf, tuple_nomi_voci)
_STATS_CANON_CACHE: tuple[
    tuple[str, str, tuple[str, ...]],
    dict[str, float],
    dict[tuple[str, str], float],
    dict[tuple[str, str, int], float],
] | None = None


def reset_cache_tassonomia() -> None:
    """Invalida la cache di IDF keyword e prior tassonomia (usato dai test / reset_singletons)."""
    global _STATS_CANON_CACHE
    _STATS_CANON_CACHE = None


def precalcola_idf_keywords(
    X_kw: Any,
    kw_names: Sequence[str],
    n_canon: int | None = None,
) -> dict[str, float]:
    """Precalcola IDF = log(N / df) per ogni keyword sul canone."""
    if X_kw is None or not kw_names:
        return {}
    n_tot = int(n_canon) if n_canon is not None else int(X_kw.shape[0])
    if n_tot <= 0:
        return {}
    df = np.asarray((X_kw > 0).sum(axis=0)).ravel()
    idf: dict[str, float] = {}
    for i, name in enumerate(kw_names):
        d = int(df[i])
        idf[name] = math.log(n_tot / float(d)) if d > 0 else 0.0
    return idf


def precalcola_prior_tassonomia(
    X_kw: Any,
    kw_to_col: Mapping[str, int],
    entries: Sequence[TaxonomyEntry],
    is_tv: np.ndarray,
) -> dict[tuple[str, str], float]:
    """Precalcola P(titolo casuale di quel medium matcha la voce e) con smoothing di Laplace (§E.16)."""
    priors: dict[tuple[str, str], float] = {}
    for med, mask in (("movie", ~is_tv), ("series", is_tv)):
        sub = X_kw[mask]
        n_med = max(int(sub.shape[0]), 1)
        for entry in entries:
            cols = [kw_to_col[k] for k in entry.keywords if k in kw_to_col]
            if not cols:
                priors[(entry.nome, med)] = 1.0
                continue
            hits = np.asarray((sub[:, cols] > 0).sum(axis=1)).ravel() > 0
            priors[(entry.nome, med)] = float((hits.sum() + 1.0) / (n_med + 2.0))
    return priors


def _ottieni_stats_canon(
    entries: Sequence[TaxonomyEntry],
) -> tuple[dict[str, float], dict[tuple[str, str], float], dict[tuple[str, str, int], float]]:
    """Carica e mette in cache IDF keyword, prior tassonomia e background stratificato per fascia sul canone."""
    global _STATS_CANON_CACHE
    try:
        from graph import canon as _K
        from graph import interessi as _I

        vocab_p, tfidf_p = _I.percorso_kw_tfidf()
        entries_key = tuple(e.nome for e in entries)
        cache_key = (str(vocab_p), str(tfidf_p), entries_key)
        if _STATS_CANON_CACHE is not None and _STATS_CANON_CACHE[0] == cache_key:
            return _STATS_CANON_CACHE[1], _STATS_CANON_CACHE[2], _STATS_CANON_CACHE[3]

        kw_tuple = _I._carica_tfidf_keywords()
        if kw_tuple is None:
            return {}, {}, {}
        kw_names, X_kw = kw_tuple
        _, _, n_canon, is_tv = _K.titoli()
        if X_kw.shape[0] != len(is_tv):
            return {}, {}, {}
        kw_to_col = {name: i for i, name in enumerate(kw_names)}
        kw_idf = precalcola_idf_keywords(X_kw, kw_names, n_canon=n_canon)
        priors = precalcola_prior_tassonomia(X_kw, kw_to_col, entries, is_tv)
        bg_per_fascia: dict[tuple[str, str, int], float] = {}
        try:
            meta = _K.metadati()
            vot = meta.get("VOT") if meta else None
            if vot is not None and len(vot) == len(is_tv):
                fasce = _K.fasce(vot)
                bg_per_fascia = precalcola_bg_keyword_per_fascia(
                    X_kw, kw_names, ETICHETTE_KW, is_tv, fasce
                )
        except Exception:
            bg_per_fascia = {}
        _STATS_CANON_CACHE = (cache_key, kw_idf, priors, bg_per_fascia)
        return kw_idf, priors, bg_per_fascia
    except Exception:
        return {}, {}, {}


def nomina_cluster_calibrato(
    cluster_evidence: dict[str, Any],
    entries: Sequence[TaxonomyEntry],
    priors: Mapping[tuple[str, str], float] | None = None,
    kw_idf: Mapping[str, float] | None = None,
    alpha_fwer: float | None = None,
    min_margin: float | None = None,
    min_conf: float | None = None,
    nomi_gia_usati: set[str] | None = None,
    titoli_kws: Sequence[Iterable[str]] | None = None,
    diag: dict[str, object] | None = None,
) -> tuple[TaxonomyEntry | None, float, float]:
    """Regola 2 (§E.16 / §E.17): test binomiale con Bonferroni, IDF, margine e confidenza >= 0.80.

    LE DUE FONTI SI SOMMANO (E40). Il test si fa sui SEMI del cluster (n = membri) **e** sui
    TITOLI SERVIITI della riga (n = titoli valutati): i titoli sono quello che l'utente vede e
    dicono molto piu' chiaramente di cosa parla la riga. I due p-value si combinano con il metodo
    di Fisher (X = -2*(ln p_semi + ln p_titoli), 4 gradi di liberta'), che non e' ne' un "vince il
    piu' piccolo" ne' una media: due evidenze moderate valgono piu' di una sola. Una voce con
    evidenza da ENTRAMBE le fonti sta in un gradino superiore dell'ordinamento rispetto a una con
    evidenza da una sola. Soglie invariate: Bonferroni su alpha, margine >= 1.20, confidenza >= 0.80.

    Returns:
        (TaxonomyEntry | None, confidenza_calibrata, p_value)
    """
    m = int(cluster_evidence.get("size", 0))
    if m < int(TASSONOMIA_MIN_MEMBRI) or m < 2:
        m = 0  # fonte «semi» non disponibile (riga senza semi utili)
    titoli = [set(kws) for kws in (titoli_kws or ())]
    t = len(titoli)
    if t < int(TASSONOMIA_MIN_MEMBRI):
        t = 0
    if m == 0 and t == 0:
        return None, 0.0, 1.0

    entries_list = list(entries)
    n_tests = max(len(entries_list), 1)
    alpha = float(TASSONOMIA_ALPHA_FWER if alpha_fwer is None else alpha_fwer)
    margin_req = float(TASSONOMIA_MARGINE_MIN if min_margin is None else min_margin)
    conf_req = float(TASSONOMIA_CONF_MIN if min_conf is None else min_conf)
    p_thresh = alpha / float(n_tests)

    medium = str(cluster_evidence.get("medium", "movie"))
    member_kws: list[set[str]] = cluster_evidence.get("member_kws", [])
    priors_map = priors or {}
    idf_map = kw_idf or {}

    # Evidenza dai titoli serviti: stessi filtri strutturali dei semi (medium, anime, adult,
    # lingue), ma cardinalita' e member_kws sono quelli dei titoli.
    ev_titoli = dict(cluster_evidence)
    ev_titoli["size"] = t
    ev_titoli["member_kws"] = titoli
    ev_titoli.pop("kw_counts", None)

    soglia_titoli = float(TASSONOMIA_COPERTURA_TITOLI_MIN)
    conf_cap: dict[str, float] = {}
    scored: list[tuple[int, float, float, TaxonomyEntry, str]] = []
    for entry in entries_list:
        ok_seeds = m > 0 and valuta_cluster(cluster_evidence, entry)[0]
        ok_titoli = t > 0 and valuta_cluster(ev_titoli, entry)[0]
        if not (ok_seeds or ok_titoli):
            continue

        if entry.keywords:
            e_kws = set(entry.keywords)
            semi_ok = False
            cap_conf = 1.0
            p0 = float(priors_map.get((entry.nome, medium), _DEFAULT_PRIOR_FALLBACK))
            pvals: list[float] = []
            idf_eff = 0.0
            fonti: list[str] = []

            # --- fonte 1: semi del cluster ---
            matched_members = 0
            idf_mass = 0.0
            kws_semi: set[str] = set()
            if m > 0:
                if member_kws:
                    for kws in member_kws:
                        inter = kws & e_kws
                        if inter:
                            matched_members += 1
                            kws_semi |= inter
                            idf_mass += max(float(idf_map.get(k, 1.0)) for k in inter)
                else:
                    kw_counts: dict[str, int] = cluster_evidence.get("kw_counts", {})
                    hits = [(k, kw_counts[k]) for k in e_kws if kw_counts.get(k, 0) > 0]
                    if hits:
                        best_k, matched_members = max(hits, key=lambda x: x[1])
                        kws_semi.add(best_k)
                        idf_mass = matched_members * float(idf_map.get(best_k, 1.0))
                cov = matched_members / float(m)
                # Due keyword DISTINTE, non la stessa parola generica ripetuta: e' cosi' che
                # "detective" da solo faceva vincere «Poliziesco britannico» su una riga di
                # Better Call Saul, House of the Dragon e Chernobyl.
                idf_best_semi = max((float(idf_map.get(k, 1.0)) for k in kws_semi), default=0.0)
                semi_ok = (
                    matched_members >= 2
                    and cov >= entry.min_confidence
                    and (len(kws_semi) >= 2 or idf_best_semi >= TASSONOMIA_IDF_SINGOLA)
                )
                if semi_ok:
                    pvals.append(float(binom.sf(matched_members - 1, m, p0)))
                    idf_eff = max(idf_eff, idf_mass / float(m))
                    fonti.append("semi")

            # --- fonte 2: titoli serviti della riga ---
            matched_tit = 0
            idf_mass_t = 0.0
            kws_tit: set[str] = set()
            if t > 0:
                for kws in titoli:
                    inter = kws & e_kws
                    if inter:
                        matched_tit += 1
                        kws_tit |= inter
                        idf_mass_t += max(float(idf_map.get(k, 1.0)) for k in inter)
                cov_t = matched_tit / float(t)
                idf_best_tit = max((float(idf_map.get(k, 1.0)) for k in kws_tit), default=0.0)
                # Due keyword distinte, oppure UNA parola gia' rara (IDF >= 5), oppure una
                # copertura cosi' larga (meta' dei titoli in testa) da non aver bisogno di
                # conferme: «{Flow, Il robot selvaggio}» con `3d animation` in 2/2 titoli e' la
                # definizione di «Animazione per famiglie» anche con una parola sola.
                tit_ok = (
                    matched_tit >= 2
                    and cov_t >= soglia_titoli
                    and (
                        len(kws_tit) >= 2
                        or idf_best_tit >= TASSONOMIA_IDF_SINGOLA
                        or cov_t >= 0.5
                    )
                )
                if tit_ok:
                    pvals.append(float(binom.sf(matched_tit - 1, t, p0)))
                    idf_eff = max(idf_eff, idf_mass_t / float(t))
                    fonti.append("titoli")

            # IL NOME DEVE DESCRIVERE QUELLO CHE L'UTENTE VEDE. Prima una voce poteva vincere
            # con la sola evidenza dei SEMI: «Thriller di spionaggio» usciva con confidenza 0,99
            # su una riga di commedie (semi: My Spy 1 e 2; titoli: Ricomincio da me, Eddie the
            # Eagle, ...). Ora, quando i titoli serviti ci sono, una voce che non tocca la testa
            # della riga non nomina: al massimo resta candidata con confidenza ridotta, cosi'
            # perde il confronto con chi la testa la descrive davvero (la classifica unica
            # pesa prima la copertura dei titoli).
            if t > 0 and not tit_ok:
                if not (semi_ok and matched_tit >= 1):
                    continue
                cap_conf = min(cap_conf, 0.70)

            if not pvals:
                continue
            if len(pvals) == 2:
                # Fisher: due fonti indipendenti si sommano in un solo test a 4 gradi di liberta'
                stat = -2.0 * (math.log(max(pvals[0], 1e-300)) + math.log(max(pvals[1], 1e-300)))
                pval = float(chi2.sf(stat, 4))
            else:
                pval = pvals[0]
            if pval > p_thresh:
                continue

            score = (-math.log10(max(pval, 1e-12))) * idf_eff
            scored.append((len(pvals), score, pval, entry, "+".join(fonti)))
            conf_cap[entry.nome] = cap_conf
        elif entry.languages:
            # Voci basate sulla lingua (es. Cinema indiano): test binomiale sul numero di membri nella lingua.
            # La lingua da sola pero' non distingue «Thriller coreano» da «Dramma coreano»: entrambe
            # hanno lo stesso p-value e il margine 1.20 le bocciava entrambe, quindi una riga di
            # drama coreani restava senza nome. La copertura delle keyword della voce dice quale
            # delle due descrive la riga, e moltiplica lo score.
            langs: dict[str, int] = cluster_evidence.get("languages", {})
            tot_langs = sum(langs.values())
            match_l = sum(cnt for l, cnt in langs.items() if l in entry.languages)
            if match_l < 2:
                continue
            pval = float(binom.sf(match_l - 1, max(tot_langs, m), _DEFAULT_PRIOR_FALLBACK))
            if pval > p_thresh:
                continue
            e_kws_l = set(entry.keywords)
            n_fonte = len(titoli) if titoli else m
            kws_fonte = titoli if titoli else member_kws
            copertura_kw = (
                sum(1 for kws in kws_fonte if kws & e_kws_l) / float(max(n_fonte, 1))
                if e_kws_l and kws_fonte else 0.0
            )
            score = (-math.log10(max(pval, 1e-12))) * (1.0 + copertura_kw)
            scored.append((1, score, pval, entry, "lingua"))

    if nomi_gia_usati:
        scored = [s for s in scored if s[3].nome not in nomi_gia_usati]

    if not scored:
        return None, 0.0, 1.0

    # Prima le voci con evidenza da ENTRAMBE le fonti, poi lo score statistico.
    scored.sort(key=lambda x: (-x[0], -x[1], -x[3].priorita, x[3].nome))
    best_tier, best_score, best_pval, best_entry, best_fonti = scored[0]

    if len(scored) >= 2 and scored[1][1] > 0.0:
        if (best_score / scored[1][1]) < margin_req:
            return None, 0.0, best_pval

    conf = float(1.0 - min(1.0, best_pval * float(n_tests)))
    conf = min(conf, float(conf_cap.get(best_entry.nome, 1.0)))
    if conf < conf_req:
        return None, 0.0, best_pval

    if diag is not None:
        diag.update(
            {
                "regola": "tassonomia",
                "voce": best_entry.nome,
                "fonti": best_fonti,
                "n_fonti": best_tier,
                "p_val": best_pval,
            }
        )
    return best_entry, round(conf, 3), best_pval


# ==============================================================================
# REGOLA SAGA — il franchise quando la riga E' il franchise
# ==============================================================================

_SEPARATORI_SOTTOTITOLO: tuple[str, ...] = (" - ", " – ", " — ", ": ", " / ", " (")
_STOPWORD_TESTA: frozenset[str] = frozenset({
    "il", "lo", "la", "i", "gli", "le", "un", "uno", "una", "the", "a", "an",
    "of", "di", "da", "in", "su", "per", "e", "and", "or", "o",
})


def _testa_titolo(titolo: object) -> str:
    """La testa di un titolo: via il sottotitolo dopo ` - `, `: `, ` / ` o la parentesi."""
    s = " ".join(str(titolo).split())
    for sep in _SEPARATORI_SOTTOTITOLO:
        s = s.split(sep)[0]
    return s.strip(" -–—:.,;·")


def _testa_comune(titoli: Sequence[object]) -> str | None:
    """Il nome della saga come testa comune dei titoli che ne fanno parte.

    Non si usa `collection_name` di TMDB perche' non e' negli artefatti del servizio (e inventarne
    uno a runtime avrebbe lo stesso difetto del path `.cache` relativo: locale si', produzione no).
    La testa comune e' deterministica e vive nei dati che il motore ha gia' in memoria:
      `Saw III - ...` / `Saw II - ...` / `Saw - ...`        -> `Saw`
      `Maze Runner - La fuga` / `Maze Runner - ...`         -> `Maze Runner`
      `Alien - La clonazione` / `Alien³` / `Aliens - ...`   -> `Alien`
    Si astiene (None) se la testa e' un articolo, un frammento di meno di `SAGA_MIN_CHARS`
    caratteri o se non e' una testa di parola (mai troncare a meta' parola).
    """
    basi = [b for b in (_testa_titolo(t) for t in titoli) if b]
    if len(basi) < 2:
        return None
    testa = basi[0]
    for base in basi[1:]:
        n = 0
        while n < min(len(testa), len(base)) and testa[n].lower() == base[n].lower():
            n += 1
        testa = testa[:n]
        if not testa:
            return None
    if len(testa) < len(min(basi, key=len)):
        # la testa e' piu' corta del titolo piu' corto: si taglia all'ultimo confine di parola
        if " " not in testa:
            return None
        testa = testa[: testa.rfind(" ")]
    testa = testa.strip(" -–—:.,;·&/")
    if len(testa) < int(SAGA_MIN_CHARS) or len(testa) > int(NAMING_MAX_CHARS):
        return None
    if not any(c.isalpha() for c in testa):
        return None
    if testa.lower() in _STOPWORD_TESTA:
        return None
    return testa[:1].upper() + testa[1:]


def nomina_da_saga(
    cluster_evidence: dict[str, Any],
    nomi_gia_usati: set[str] | None = None,
    diag: dict[str, object] | None = None,
) -> tuple[str | None, float]:
    """Regola `saga`: il nome del franchise quando la riga PARTE da quel franchise.

    PERCHE' DAI SEMI E NON DAI TITOLI. La prima stesura chiedeva che la collezione si vedesse in
    testa alla riga (3 titoli su 8). Non puo' funzionare: il cap anti-saga (`DIVERSITA_SAGA_MAX = 1`
    sui primi 20 slot) garantisce che in testa ci sia **al massimo un titolo per saga** — la
    diversita' e' voluta, il nome no. Misurato sul profilo reale: tutte le righe hanno 1/8 di
    copertura di collezione, quindi la regola non sarebbe mai scattata.

    Quindi la prova sta nei semi: almeno `SAGA_SEMI_MIN` semi della stessa collezione, e almeno
    `SAGA_QUOTA_SEMI` (60%) dei semi del cluster, **piu'** almeno un titolo servito della stessa
    collezione. Il secondo requisito e' quello che tiene fuori il caso sbagliato: una riga di
    commedie d'azione che ha per semi `My Spy 1` e `2` non e' la saga My Spy — e infatti nei titoli
    serviti non c'e' nemmeno un capitolo (0/8). La riga `Saw` invece comincia con `Saw X`: li' il
    franchise e' la riga.

    Il nome si ricava dalla testa comune dei titoli dei membri (`_testa_comune`), perche'
    `collection_name` di TMDB non e' negli artefatti del servizio.

    Returns:
        (nome | None, copertura sui titoli in testa)
    """
    titoli_coll = [int(c) if c is not None else 0 for c in (cluster_evidence.get("titoli_coll") or [])]
    semi_coll = [int(c) if c is not None else 0 for c in (cluster_evidence.get("member_coll") or [])]
    n_tit = len(titoli_coll)
    n_semi = len(semi_coll)
    if n_semi < int(SAGA_SEMI_MIN):
        return None, 0.0
    if not semi_coll:
        return None, 0.0
    conteggio_semi: dict[int, int] = {}
    for c in semi_coll:
        if c > 0:
            conteggio_semi[c] = conteggio_semi.get(c, 0) + 1
    if not conteggio_semi:
        return None, 0.0
    coll, n_semi_coll = max(conteggio_semi.items(), key=lambda kv: (kv[1], -kv[0]))
    quota = n_semi_coll / float(max(n_semi, 1))
    n_testa = sum(1 for c in titoli_coll if c == coll)
    if diag is not None:
        diag.update({"saga": coll, "saga_semi": n_semi_coll, "saga_quota": round(quota, 3),
                     "saga_titoli": n_testa})
    if quota < float(SAGA_QUOTA_SEMI) or n_testa < 1:
        return None, (n_testa / float(n_tit)) if n_tit else 0.0

    titoli = list(cluster_evidence.get("titoli_testi") or [])
    semi_testi = list(cluster_evidence.get("member_titoli") or [])
    testi = [t for t, c in zip(titoli, titoli_coll) if c == coll]
    testi += [t for t, c in zip(semi_testi, semi_coll) if c == coll]
    nome = _testa_comune(testi)
    if nome is None:
        if diag is not None:
            diag["saga_nota"] = "testa comune non utilizzabile"
        return None, n_testa / float(n_tit)
    if nomi_gia_usati and nome in nomi_gia_usati:
        return None, n_testa / float(n_tit)
    return nome, n_testa / float(n_tit)


# ==============================================================================
# REGOLA 1 + REGOLA 2: una sola classifica
# ==============================================================================

def _copertura_e_specificita(
    titoli_kws: Sequence[Iterable[str]] | None,
    trigger: Iterable[str],
    kw_idf: Mapping[str, float] | None,
) -> tuple[float, float]:
    """Copertura dei titoli in testa e specificita' della prova che ha prodotto il nome.

    `copertura` = quota dei primi `NAMING_KW_TOP_TITOLI` titoli serviti che contengono almeno una
    delle keyword del candidato. `specificita` = IDF massimo fra le keyword effettivamente trovate
    (piu' alto = piu' raro = piu' informativo). Serve a confrontare le due regole con lo STESSO
    metro: prima la Regola 1 vinceva per posizione, e una keyword al 37% (`Arti marziali`)
    batteva una voce tassonomica al 87% (`Anime shonen`).
    """
    trig = set(trigger or ())
    campione = [set(x) for x in list(titoli_kws or ())[: int(NAMING_KW_TOP_TITOLI)]]
    if not campione or not trig:
        return 0.0, 0.0
    colpiti = [kws & trig for kws in campione]
    copertura = sum(1 for c in colpiti if c) / float(len(campione))
    idf_map = kw_idf or {}
    specificita = max((float(idf_map.get(k, 1.0)) for c in colpiti for k in c), default=0.0)
    return copertura, specificita


def _elenco(titoli: Sequence[str], n: int) -> str:
    titoli = [str(t) for t in titoli[:n]]
    if not titoli:
        return ""
    if len(titoli) == 1:
        return titoli[0]
    return ", ".join(titoli[:-1]) + " e " + titoli[-1]


def _variante_fallback(titoli: Sequence[str]) -> int:
    """Quale formula tocca a questa riga: 0 = «Perché hai visto», 1 = «Altri come».

    La varietà si ottiene senza rendere il motore non deterministico: si parte da un CRC32 della
    testa dei semi (la stessa riga prende sempre la stessa formula, due righe diverse possono
    prenderne due diverse). `hash()` di Python NON andrebbe bene: e' salato a ogni processo.
    """
    base = "|".join(str(t) for t in titoli) or "profilo"
    return zlib.crc32(base.encode("utf-8")) % 2


def _format_fallback(repr_seeds: Sequence[str], solo_watchlist: bool) -> str:
    """Il fallback onesto, corto e leggibile: «Altri come Saw» oppure «Perché hai visto Saw».

    Prima la frase infilava fino a TRE titoli interi con il sottotitolo: la riga Saw usciva con
    **76 caratteri** («Perché hai visto Saw III - L'enigma senza fine, Saw II - La soluzione
    dell'enigma e Saw - L'enigmista»). Qui si scende da 3 a 1 titolo finché la frase sta dentro
    `NAMING_FALLBACK_MAX_CHARS`, e la formula alternativa dice la stessa cosa in 12 caratteri.
    """
    semi = [str(t) for t in repr_seeds]
    if solo_watchlist:
        for n in (3, 2, 1):
            if len(semi) >= n:
                testo = f"Dalla tua lista: {_elenco(semi, n)}"
                if len(testo) <= int(NAMING_FALLBACK_MAX_CHARS) or n == 1:
                    return testo
        return "Dalla tua lista"
    variante = _variante_fallback(semi)
    for n in (3, 2, 1):
        if len(semi) >= n:
            testo = (f"Perché hai visto {_elenco(semi, n)}" if variante == 0
                     else f"Altri come {_elenco(semi, n)}")
            if len(testo) <= int(NAMING_FALLBACK_MAX_CHARS) or n == 1:
                return testo
    return "Perché hai visto i tuoi titoli recenti" if variante == 0 else "Altri come i tuoi titoli"


def assegna_etichetta_cluster(
    cluster_evidence: dict[str, Any],
    tassonomia: Iterable[TaxonomyEntry] | None = None,
    kw_idf: Mapping[str, float] | None = None,
    priors: Mapping[tuple[str, str], float] | None = None,
    bg_per_fascia: Mapping[tuple[str, str, int], float] | None = None,
    nomi_gia_usati: set[str] | None = None,
    diag: dict[str, object] | None = None,
) -> tuple[str, str, float, TaxonomyEntry | None]:
    """Assegna l'etichetta al cluster con QUATTRO fonti confrontate sullo stesso metro.

    1. `saga`: la collezione TMDB visibile in testa e con almeno due semi (`nomina_da_saga`).
    2. `keyword`: keyword condivise sui primi `NAMING_KW_TOP_TITOLI` titoli serviti, rese con la
       mappa curata di `etichette_kw.py` (lift stratificato per fascia, ancoraggio ai semi).
    3. `tassonomia`: `TASSONOMIA_36` con test binomiale calibrato sui SEMI e sui TITOLI SERVIITI
       (Fisher), Bonferroni, margine >= 1.2, confidenza >= 0.8.
    4. `perche_hai_visto`: astensione onesta, con formula variabile e corta.

    CAMBIA RISPETTO A PRIMA: le fonti non hanno piu' un ordine fisso. Si sceglie con
    `(copertura dei titoli in testa, specificita', confidenza)`, quindi un nome che descrive 7
    titoli su 8 batte un nome che ne descrive 3 — quale sia la regola che l'ha prodotto non conta.
    La specificita' della saga e' un sentinella alta (10.0): una collezione esatta a pari
    copertura e' la prova piu' forte che esista, non un idf.

    Returns:
        (nome_etichetta, nome_fonte, confidenza, matched_entry_or_None)
        dove `nome_fonte` è `'saga'`, `'keyword'`, `'tassonomia'` oppure `'perche_hai_visto'`.
    """
    entries_list = list(TASSONOMIA_36 if tassonomia is None else tassonomia)
    repr_seeds = cluster_evidence.get("repr_seeds", [])
    solo_watchlist = bool(cluster_evidence.get("solo_watchlist", False))
    titoli_kws = cluster_evidence.get("titoli_kws")

    idf_map = kw_idf
    priors_map = priors
    bg_map = bg_per_fascia
    if idf_map is None or priors_map is None or bg_map is None:
        canon_idf, canon_priors, canon_bg = _ottieni_stats_canon(entries_list)
        if idf_map is None:
            idf_map = canon_idf
        if priors_map is None:
            priors_map = canon_priors
        if bg_map is None:
            bg_map = canon_bg

    # (copertura, specificità, fonte, nome, confidenza, entry) — un solo confronto per tutte
    candidati: list[tuple[float, float, str, str, float, TaxonomyEntry | None]] = []

    # --- Regola 0: la saga ---
    diag_saga: dict[str, object] = {}
    nome_saga, cov_saga = nomina_da_saga(
        cluster_evidence, nomi_gia_usati=nomi_gia_usati, diag=diag_saga
    )
    if nome_saga is not None:
        candidati.append((cov_saga, 10.0, "saga", nome_saga, cov_saga, None))

    # --- Regola 1: keyword condivise ---
    if titoli_kws:
        diag_kw: dict[str, object] = {}
        nome_kw, conf_kw = nomina_da_keyword_stabile(
            titoli_kws=titoli_kws,
            titoli_fasce=cluster_evidence.get("titoli_fasce"),
            seed_kws=cluster_evidence.get("member_kws") or (),
            medium=str(cluster_evidence.get("medium", "movie")),
            bg_per_fascia=bg_map,
            nomi_gia_usati=nomi_gia_usati,
            kw_idf=idf_map,
            diag=diag_kw,
        )
        if nome_kw is not None:
            cov_kw = float(diag_kw.get("copertura") or 0.0)
            _, idf_kw = _copertura_e_specificita(
                titoli_kws, [str(diag_kw.get("keyword") or "")], idf_map
            )
            candidati.append((cov_kw, idf_kw, "keyword", nome_kw, conf_kw, None))

    # --- Regola 2: tassonomia calibrata ---
    n_titoli_ev = len(titoli_kws or ())
    if int(cluster_evidence.get("size", 0)) >= int(TASSONOMIA_MIN_MEMBRI) or (
        n_titoli_ev >= int(TASSONOMIA_MIN_MEMBRI)
    ):
        best_entry, conf_tax, _ = nomina_cluster_calibrato(
            cluster_evidence,
            entries_list,
            priors=priors_map,
            kw_idf=idf_map,
            nomi_gia_usati=nomi_gia_usati,
            titoli_kws=titoli_kws,
        )
        if best_entry is not None:
            cov_tax, idf_tax = _copertura_e_specificita(titoli_kws, best_entry.keywords, idf_map)
            candidati.append((cov_tax, idf_tax, "tassonomia", best_entry.nome, conf_tax, best_entry))

    if not candidati:
        if diag is not None:
            diag.clear()
            diag["regola"] = "fallback"
            diag.update({k: v for k, v in diag_saga.items() if v})
        return _format_fallback(repr_seeds, solo_watchlist), "perche_hai_visto", 0.0, None

    # Copertura dei titoli in testa prima, poi specificita', poi confidenza; a parita' l'ordine
    # dichiarato delle fonti (saga, keyword, tassonomia) resta il criterio finale.
    ordine_fonte = {"saga": 0, "keyword": 1, "tassonomia": 2}
    candidati.sort(key=lambda c: (-c[0], -c[1], -c[4], ordine_fonte.get(c[2], 9), c[3]))
    copertura, _spec, fonte, nome, conf, entry = candidati[0]

    if diag is not None:
        diag.clear()
        diag.update({"regola": fonte, "copertura": round(copertura, 3),
                     "n_candidati": len(candidati),
                     "fonti": [c[2] for c in candidati],
                     "candidati": [[c[2], c[3], round(c[0], 3), round(c[1], 2)] for c in candidati]})
        if fonte == "saga":
            diag.update({k: v for k, v in diag_saga.items() if v})
        elif fonte == "tassonomia" and entry is not None:
            diag["voce"] = entry.nome
    return nome, fonte, float(conf), entry
