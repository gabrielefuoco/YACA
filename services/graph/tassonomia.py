"""tassonomia.py — Vocabolario controllato a 36 voci e motore di naming a tre regole (Ticket 07).

PERCHÉ ESISTE.
Le euristiche legacy generavano nomi fragili basati su percentuali numeriche («87% Dramma») o
sulla sola copertura maggioritaria dei semi, che su cluster piccoli produceva falsi positivi
(es. {House of the Dragon, Wonder Man} -> «Sitcom animate»).
Questo modulo orchestra il naming deterministico a tre regole in ordine, con astensione onesta:
1. Regola 1 (keyword condivise): ispeziona i primi 8 titoli serviti della riga e compone il nome
   da 1-2 keyword condivise (>= 30% con evidenza dai semi, >= 40% con sola evidenza dai titoli,
   min 3 titoli) ordinate per copertura, IDF e brevità tramite la mappa curata in `etichette_kw.py`;
2. Regola 2 (tassonomia calibrata, §E.16 / §E.17): se la Regola 1 si astiene, valuta `TASSONOMIA_36`
   sui SEMI del cluster e sui TITOLI SERVIITI della riga (p-value combinati con Fisher) con test
   binomiale esatto, correzione di Bonferroni, margine >= 1.20 e confidenza >= 0.80;
3. Regola 3 (astensione): fallback trasparente «Perché hai visto <2-3 titoli>».
"""
from __future__ import annotations

import math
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
        nome="Anime romantici & slice of life",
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
    ),

    # --- Fantascienza & Fantasy (7 voci) ---
    TaxonomyEntry(
        nome="Space opera",
        tema="Fantascienza & Fantasy",
        priorita=95,
        derived_from_data=True,
        data_note="Derivato dai dati: warnok S3 (Star Wars, Mandalorian)",
        keywords=frozenset({"space opera", "space travel", "galaxy", "spacecraft", "star wars"}),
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
        nome="Cyberpunk & Futuro distopico",
        tema="Fantascienza & Fantasy",
        priorita=80,
        derived_from_data=True,
        data_note="Derivato dai dati: 1jacobjohn S2 (Outside the Wire, Upgrade)",
        keywords=frozenset({"cyberpunk", "transhumanism", "artificial intelligence (a.i.)", "cyborg", "near future"}),
    ),
    TaxonomyEntry(
        nome="Magia & Stregoneria",
        tema="Fantascienza & Fantasy",
        priorita=85,
        derived_from_data=True,
        data_note="Derivato dai dati: moppierhead S3/S4 e flixinatoor99 S6 (Harry Potter, Wicked)",
        keywords=frozenset({"wizard", "witch", "magic", "spell", "sorcery"}),
    ),
    TaxonomyEntry(
        nome="Cinecomic & Supereroi",
        tema="Fantascienza & Fantasy",
        priorita=80,
        derived_from_data=True,
        data_note="Derivato dai dati: 1jacobjohn S5 e flixinatoor99 S7 (Superman, Avatar)",
        keywords=frozenset({"superhero", "super power", "based on comic", "marvel cinematic universe (mcu)"}),
    ),
    TaxonomyEntry(
        nome="Viaggi nel tempo & Multiverso",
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
        nome="Docufiction true crime",
        tema="Crime, Thriller & Mistero",
        priorita=90,
        derived_from_data=True,
        data_note="Derivato dai dati: sappss S5 e 1jacobjohn S4 / S6",
        keywords=frozenset({"true crime", "crime documentary", "serial killer", "dramatization"}),
    ),
    TaxonomyEntry(
        nome="Spy thriller",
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
        nome="Gangster & Criminalità",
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
        nome="Dark comedy",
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
        nome="Cucina & Food",
        tema="Sport & Documentari",
        priorita=80,
        derived_from_data=True,
        data_note="Derivato dai dati: serie e documentari gastronomici, chef e food",
        keywords=frozenset({"cooking", "culinary", "food", "chef", "restaurant", "baking", "gastronomy", "foodie", "cuisine"}),
    ),
    TaxonomyEntry(
        nome="Motori & Corse automobilistiche",
        tema="Sport & Documentari",
        priorita=85,
        derived_from_data=True,
        data_note="Derivato dai dati: 1jacobjohn S14 (Car Masters, The Grand Tour)",
        keywords=frozenset({"automobile", "car race", "classic cars", "car restoration"}),
    ),
    TaxonomyEntry(
        nome="Teatro & Musical",
        tema="Sport & Documentari",
        priorita=85,
        derived_from_data=True,
        data_note="Derivato dai dati: carverclan S2 (Peter Pan Goes Wrong, Great Performances)",
        keywords=frozenset({"filmed theater", "based on play or musical", "stage musical"}),
    ),
    TaxonomyEntry(
        nome="Fede & Spiritualità",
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
        nome="Western contemporaneo & Frontiera",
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
        nome="Action comedy & Avventura",
        tema="Comedy & Sitcom",
        priorita=80,
        derived_from_data=True,
        data_note="Derivato dai dati: blockbuster d'azione comica streaming (Red Notice, The Adam Project, The Man from Toronto, Uncharted)",
        keywords=frozenset({"action comedy", "buddy comedy", "caper", "heist", "treasure hunt"}),
        medium="movie",
    ),
    TaxonomyEntry(
        nome="Mostri & Creature",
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
        nome="Samurai & Jidaigeki",
        tema="Drama & Internazionale",
        priorita=85,
        derived_from_data=True,
        data_note="Derivato dai dati: drammi storici feudali giapponesi (Shōgun, Sanjuro, La sfida del samurai, Rurouni Kenshin)",
        keywords=frozenset({"samurai", "jidaigeki", "bakumatsu", "feudal japan", "swordplay", "katana", "ronin"}),
    ),
    TaxonomyEntry(
        nome="Poliziesco britannico",
        tema="Crime, Thriller & Mistero",
        priorita=85,
        derived_from_data=True,
        data_note="Derivato dai dati: serie poliziesche e procedurali UK (Vera, Unforgotten, Happy Valley, McDonald & Dodds)",
        keywords=frozenset({"police detective", "police procedural", "murder investigation", "british crime", "scotland yard"}),
        medium="series",
    ),
    TaxonomyEntry(
        nome="Dramma & Romance LGBTQ+",
        tema="Drama & Internazionale",
        priorita=85,
        derived_from_data=True,
        data_note="Derivato dai dati: serie e film a tematica queer (Young Royals, Uno di noi sta mentendo, Heartstopper, Fellow Travelers)",
        keywords=frozenset({"lgbt", "gay theme", "boys' love (bl)", "queer", "lesbian theme"}),
    ),
    TaxonomyEntry(
        nome="Giallo classico & Cozy crime",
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

    scored: list[tuple[int, float, float, TaxonomyEntry, str]] = []
    for entry in entries_list:
        ok_seeds = m > 0 and valuta_cluster(cluster_evidence, entry)[0]
        ok_titoli = t > 0 and valuta_cluster(ev_titoli, entry)[0]
        if not (ok_seeds or ok_titoli):
            continue

        if entry.keywords:
            e_kws = set(entry.keywords)
            p0 = float(priors_map.get((entry.nome, medium), _DEFAULT_PRIOR_FALLBACK))
            pvals: list[float] = []
            idf_eff = 0.0
            fonti: list[str] = []

            # --- fonte 1: semi del cluster ---
            matched_members = 0
            idf_mass = 0.0
            if m > 0:
                if member_kws:
                    for kws in member_kws:
                        inter = kws & e_kws
                        if inter:
                            matched_members += 1
                            idf_mass += max(float(idf_map.get(k, 1.0)) for k in inter)
                else:
                    kw_counts: dict[str, int] = cluster_evidence.get("kw_counts", {})
                    hits = [(k, kw_counts[k]) for k in e_kws if kw_counts.get(k, 0) > 0]
                    if hits:
                        best_k, matched_members = max(hits, key=lambda x: x[1])
                        idf_mass = matched_members * float(idf_map.get(best_k, 1.0))
                cov = matched_members / float(m)
                if matched_members >= 2 and cov >= entry.min_confidence:
                    pvals.append(float(binom.sf(matched_members - 1, m, p0)))
                    idf_eff = max(idf_eff, idf_mass / float(m))
                    fonti.append("semi")

            # --- fonte 2: titoli serviti della riga ---
            matched_tit = 0
            idf_mass_t = 0.0
            if t > 0:
                for kws in titoli:
                    inter = kws & e_kws
                    if inter:
                        matched_tit += 1
                        idf_mass_t += max(float(idf_map.get(k, 1.0)) for k in inter)
                cov_t = matched_tit / float(t)
                if matched_tit >= 2 and cov_t >= entry.min_confidence:
                    pvals.append(float(binom.sf(matched_tit - 1, t, p0)))
                    idf_eff = max(idf_eff, idf_mass_t / float(t))
                    fonti.append("titoli")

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
        elif entry.languages:
            # Voci basate sulla lingua (es. Cinema indiano): test binomiale sul numero di membri nella lingua
            langs: dict[str, int] = cluster_evidence.get("languages", {})
            tot_langs = sum(langs.values())
            match_l = sum(cnt for l, cnt in langs.items() if l in entry.languages)
            if match_l < 2:
                continue
            pval = float(binom.sf(match_l - 1, max(tot_langs, m), _DEFAULT_PRIOR_FALLBACK))
            if pval > p_thresh:
                continue
            score = (-math.log10(max(pval, 1e-12))) * 4.0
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


def assegna_etichetta_cluster(
    cluster_evidence: dict[str, Any],
    tassonomia: Iterable[TaxonomyEntry] | None = None,
    kw_idf: Mapping[str, float] | None = None,
    priors: Mapping[tuple[str, str], float] | None = None,
    bg_per_fascia: Mapping[tuple[str, str, int], float] | None = None,
    nomi_gia_usati: set[str] | None = None,
    diag: dict[str, object] | None = None,
) -> tuple[str, str, float, TaxonomyEntry | None]:
    """Assegna l'etichetta al cluster con tre regole dichiarate in ordine (Ticket 07 + v3 + E40).

    1. Regola 1 (`keyword`): keyword condivise (>= 30% con evidenza dai semi, 40% con sola
       evidenza dai titoli serviti, min 3 titoli) sui primi 8 titoli serviti, calibrate con lift
       stratificato per fascia di popolarità.
    2. Regola 2 (`tassonomia`): se la Regola 1 si astiene, `TASSONOMIA_36` con test binomiale
       calibrato su SEMI e TITOLI SERVIITI (p-value combinati con Fisher), correzione di
       Bonferroni, margine >= 1.20 e confidenza >= 0.80.
    3. Regola 3 (`perche_hai_visto`): astensione onesta con fallback trasparente sui semi
       («Dalla tua lista: ...» quando tutti i semi propri sono `library`).

    Returns:
        (nome_etichetta, nome_fonte, confidenza, matched_entry_or_None)
        dove `nome_fonte` è `'keyword'`, `'tassonomia'` oppure `'perche_hai_visto'`.
    """
    entries_list = list(TASSONOMIA_36 if tassonomia is None else tassonomia)
    repr_seeds = cluster_evidence.get("repr_seeds", [])
    solo_watchlist = bool(cluster_evidence.get("solo_watchlist", False))

    def format_phv() -> str:
        if solo_watchlist:
            if len(repr_seeds) == 1:
                return f"Dalla tua lista: {repr_seeds[0]}"
            elif len(repr_seeds) == 2:
                return f"Dalla tua lista: {repr_seeds[0]} e {repr_seeds[1]}"
            elif len(repr_seeds) >= 3:
                return f"Dalla tua lista: {repr_seeds[0]}, {repr_seeds[1]} e {repr_seeds[2]}"
            return "Dalla tua lista"
        if len(repr_seeds) == 1:
            return f"Perché hai visto {repr_seeds[0]}"
        elif len(repr_seeds) == 2:
            return f"Perché hai visto {repr_seeds[0]} e {repr_seeds[1]}"
        elif len(repr_seeds) >= 3:
            return f"Perché hai visto {repr_seeds[0]}, {repr_seeds[1]} e {repr_seeds[2]}"
        return "Perché hai visto i tuoi titoli recenti"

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

    # REGOLA 1 (prioritaria) — keyword condivise sui primi 8 titoli serviti, con evidenza dai semi
    titoli_kws = cluster_evidence.get("titoli_kws")
    if titoli_kws:
        nome_kw, conf_kw = nomina_da_keyword_stabile(
            titoli_kws=titoli_kws,
            titoli_fasce=cluster_evidence.get("titoli_fasce"),
            seed_kws=cluster_evidence.get("member_kws") or (),
            medium=str(cluster_evidence.get("medium", "movie")),
            bg_per_fascia=bg_map,
            nomi_gia_usati=nomi_gia_usati,
            kw_idf=idf_map,
            diag=diag,
        )
        if nome_kw is not None:
            return nome_kw, "keyword", conf_kw, None

    # REGOLA 2 — tassonomia curata con test binomiale calibrato sui SEMI e sui TITOLI SERVIITI
    n_titoli_ev = len(cluster_evidence.get("titoli_kws") or ())
    if int(cluster_evidence.get("size", 0)) >= int(TASSONOMIA_MIN_MEMBRI) or (
        n_titoli_ev >= int(TASSONOMIA_MIN_MEMBRI)
    ):
        best_entry, conf_tax, _ = nomina_cluster_calibrato(
            cluster_evidence,
            entries_list,
            priors=priors_map,
            kw_idf=idf_map,
            nomi_gia_usati=nomi_gia_usati,
            titoli_kws=cluster_evidence.get("titoli_kws"),
            diag=diag,
        )
        if best_entry is not None:
            return best_entry.nome, "tassonomia", conf_tax, best_entry

    # REGOLA 3 — astensione: fallback trasparente
    if diag is not None:
        diag.clear()
        diag["regola"] = "fallback"
    return format_phv(), "perche_hai_visto", 0.0, None
