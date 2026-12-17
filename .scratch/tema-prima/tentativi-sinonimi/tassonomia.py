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

DAL TICKET 21 esiste una SECONDA VIA DI EVIDENZA. Alcuni nomi affermano un fatto (un autore, uno
studio) che le keyword non hanno: TMDB non tagga Ghibli come `hand drawn animation`, quindi
*Animazione d'autore* non era verificabile su una riga di Totoro/Mononoke/Airone. `TaxonomyEntry`
ha percio' `directors` e `companies` (id TMDB), e il predicato e' una disgiunzione tipizzata:
struttura obbligatoria AND (keyword/firma >= soglia OR regista OR studio). La stessa prova vale per
la verifica del nome (`confermato` + `conferme_strutturali`) e per la tabella congelata dell'audit.
"""
from __future__ import annotations

import json
import math
import pathlib
import re
import zlib
from dataclasses import dataclass, field
from typing import Any, Iterable, Mapping, Sequence

import numpy as np
from scipy.stats import binom, chi2

from graph import parametri as _P
from graph.generi import genere_ids_a_mask
from graph.generi import TMDB_GENRE_BITS as _TMDB_BITS
from graph.etichette_kw import (
    ROLE_AMBIENTAZIONE,
    ETICHETTE_KW,
    ROLE_FORMATO,
    _composto,
    etichette_troppo_vicine,
)
from graph.parametri import (
    NAMING_FALLBACK_MAX_CHARS,
    NAMING_SAGA_PREFISSO,
    RIGA_TESTA_MIN,
    RIGA_TESTA_N,
    TASSONOMIA_COPERTURA_TITOLI_MIN,
    TASSONOMIA_IDF_SINGOLA,
    NAMING_MAX_CHARS,
    SAGA_QUOTA_SEMI,
    SAGA_MIN_CHARS,
    SAGA_RIGA_MIN_TITOLI,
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
    # --- LA PROVA STRUTTURALE (ticket 21) ------------------------------------------------------
    # TMDB non tagga i film Ghibli come `hand drawn animation`: il nome piu' bello del catalogo
    # (*Animazione d'autore* su Totoro/Mononoke/Airone) non era verificabile perche' la sua prova
    # era una keyword che i dati non hanno. Ma il REGISTA e lo STUDIO sono fatti esatti: «Animazione
    # d'autore» e' vera su Miyazaki e sul catalogo Ghibli, non su un tag mancante.
    # `directors` sono TMDB person id (come `DIR` nel canone), `companies` sono TMDB company id (dal
    # sidecar `tmdb-studi.json`). Nessuno dei due si scrive a memoria: vedi
    # `.scratch/tema-prima/risolvi.py` e il report del ticket 21.
    directors: frozenset[int] | None = None
    companies: frozenset[int] | None = None
    # --- IL PREDICATO A FIRMA (ticket 31) ------------------------------------------------------
    # Il nome congiuntivo verificato con un OR di keyword e' largo: *Documentari sportivi* prendeva
    # 7 film di finzione sul pugilato, *Animazione per famiglie* prendeva Svankmajer. Da qui il
    # predicato e' una CONGIUNZIONE di clausole: struttura obbligatoria (genere TMDB via
    # `GENRE_MASK`, anime, adulto, tono) AND firma obbligatoria (una keyword della firma, o una
    # keyword del nome, o il fatto regista/studio). La struttura e' HARD: un titolo che la viola
    # non conferma il nome, anche se ha tutte le keyword del sacco.
    req_genres_any: frozenset[int] | None = None     # almeno uno di questi generi TMDB (id 12, 16, 99...)
    req_genres_all: frozenset[int] | None = None     # tutti questi generi
    forbid_genres: frozenset[int] | None = None      # nessuno di questi generi
    forbid_keywords: frozenset[str] = field(default_factory=frozenset)
    forbid_adulto: bool = False
    tono_max: float | None = None
    tono_min: float | None = None
    # La clausola di CO-OCCORRENZA del disegno (§2.1): un titolo conferma anche quando porta almeno
    # `min_support_hits` (>=2) keyword di supporto — cosi' *Cyberpunk* resta vero su *Matrix*
    # (`cyberpunk`) e su *The Creator* (`cyberpunk`+`transhumanism`), e falso su *M3GAN* o *Soulm8te*
    # che hanno solo `artificial intelligence (a.i.)`.
    support_keywords: frozenset[str] = field(default_factory=frozenset)
    min_support_hits: int = 2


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
        # TICKET 38.5 — AUDIT DELLE VOCI RECIDIVE: `Yosuga no Sora` usciva come Anime shōnen.
        # Ecchi/harem/erotica non sono shōnen: vietati nel predicato della voce.
        forbid_keywords=frozenset({"ecchi", "harem", "erotica", "hentai", "adult animation"}),
    ),
    TaxonomyEntry(
        nome="Anime romantici",
        tema="Animazione & Anime",
        priorita=85,
        derived_from_data=True,
        data_note="Derivato dai dati: castoffcrown S2 (Gachiakuta, Polar Opposites)",
        # TICKET 38.5 — AUDIT DELLE VOCI RECIDIVE: `Barakamon` e `Laid-Back Camp` uscivano come
        # Anime romantici per via di `slice of life`/`school life`. Il nome afferma il ROMANCE:
        # la prova sono le keyword del romance (shoujo/first love/love triangle), non il genere
        # di vita quotidiana. Ecchi/harem restano fuori dal predicato.
        keywords=frozenset({"romance", "shoujo", "romcom", "first love", "love triangle"}),
        anime=True,
        forbid_keywords=frozenset({"ecchi", "harem", "erotica", "hentai"}),
        # TICKET 31 — predicato a firma (CNF): la struttura obbligatoria del nome.
        # Width Index: vedi `data/width-index.json` (voce `tas:Anime romantici`).
        req_genres_any=frozenset({10749, 16}),

    ),
    TaxonomyEntry(
        nome="Animazione d'autore",
        tema="Animazione & Anime",
        priorita=80,
        derived_from_data=True,
        data_note="Derivato dai dati: film d'autore Studio Ghibli, Satoshi Kon e lungometraggi animati d'autore",
        keywords=frozenset({"hand drawn animation", "philosophical", "surrealism", "stop motion", "adult animation"}),
        anime=None,
        medium="movie",
        # Il nome dice «animazione», quindi l'animazione deve esserci: `surrealism` da solo faceva vincere la voce su *The Tree of Life*, che e' live-action
        # La firma chiede la prova dell'animazione, non l'atmosfera.
        firma=frozenset({"hand drawn animation", "adult animation", "stop motion", "animation", "clay animation"}),
        # LA PROVA STRUTTURALE (ticket 21): TMDB non tagga Ghibli come `hand drawn animation`, quindi
        # questa voce non poteva vincere su una riga di Totoro/Mononoke/Airone. Il regista e lo studio
        # sono fatti esatti e stanno qui: Hayao Miyazaki `608`, Isao Takahata `628`, Satoshi Kon
        # `40333`, Michael Dudok de Wit `935705`, Tomm Moore `96676`, Nora Twomey `96677` — id letti
        # dal canone (`DIR`) con `.scratch/tema-prima/risolvi.py`, non a memoria. Lo studio e' Ghibli
        # `10342` (dal sidecar `tmdb-studi.json`).
        directors=frozenset({608, 628, 40333, 935705, 96676, 96677}),
        companies=frozenset({10342}),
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
        # «Animate» e' nel nome: senza una keyword di animazione la voce non e' candidata
        # Era il difetto per cui *The Office* usciva come «Sitcom animate».
        firma=frozenset({"adult animation", "animated series", "animation", "cartoon"}),
        # TICKET 31 — predicato a firma (CNF): la struttura obbligatoria del nome.
        # Width Index: vedi `data/width-index.json` (voce `tas:Sitcom animate`).
        req_genres_any=frozenset({16}),

    ),
    TaxonomyEntry(
        nome="Animazione per famiglie",
        tema="Animazione & Anime",
        priorita=80,
        derived_from_data=True,
        data_note="Derivato dai dati: sappss S1 (Elio, Jumpers, La gang del bosco)",
        keywords=frozenset({"3d animation", "anthropomorphism", "pixar", "villain"}),
        anime=False,
        medium="movie",
        # Il nome afferma l'animazione: la firma la pretende.
        firma=frozenset({"3d animation", "pixar", "animation", "stop motion"}),
        # TICKET 31 — predicato a firma (CNF): la struttura obbligatoria del nome.
        # Width Index: vedi `data/width-index.json` (voce `tas:Animazione per famiglie`).
        req_genres_any=frozenset({16}),
        forbid_adulto=True,
        forbid_keywords=frozenset({"surrealism", "avant-garde", "macabre", "adult animation"}),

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
        # TICKET 31 — predicato a firma (CNF): la struttura obbligatoria del nome.
        # Width Index: vedi `data/width-index.json` (voce `tas:Animazione per adulti`).
        req_genres_any=frozenset({16}),

    ),

    # --- Fantascienza & Fantasy (7 voci) ---
    TaxonomyEntry(
        nome="Space opera",
        tema="Fantascienza & Fantasy",
        priorita=95,
        derived_from_data=True,
        data_note="Derivato dai dati: warnok S3 (Star Wars, Mandalorian)",
        keywords=frozenset({"space opera", "space travel", "galaxy", "spacecraft"}),
        firma=frozenset({"space opera", "space travel", "galaxy", "spacecraft"}),
        # TICKET 31 — predicato a firma (CNF): la struttura obbligatoria del nome.
        # Width Index: vedi `data/width-index.json` (voce `tas:Space opera`).
        req_genres_any=frozenset({878}),

    ),
    TaxonomyEntry(
        nome="Fantascienza d'invasione",
        tema="Fantascienza & Fantasy",
        priorita=85,
        derived_from_data=True,
        data_note="Derivato dai dati: sangam456 S2 e cluster alieni di warnok",
        keywords=frozenset({"alien invasion", "alien", "alien monster", "extraterrestrial"}),
        # TICKET 31 — predicato a firma (CNF): la struttura obbligatoria del nome.
        # Width Index: vedi `data/width-index.json` (voce `tas:Fantascienza d'invasione`).
        req_genres_any=frozenset({878}),

    ),
    TaxonomyEntry(
        nome="Fantascienza post-apocalittica",
        tema="Fantascienza & Fantasy",
        priorita=80,
        derived_from_data=True,
        data_note="Derivato dai dati: warnok S2 e franchise Fallout",
        keywords=frozenset({"post-apocalyptic future", "wasteland", "apocalypse"}),
        # TICKET 38.5 — AUDIT: `dystopia`, `space` e `survival` non implicano il post-apocalittico
        # (Alien, TRON). Tolte dalle keyword e vietate nel predicato; resta solo cio' che il nome
        # afferma: il futuro post-apocalittico / la terra desolata.
        forbid_keywords=frozenset({"space opera", "space travel", "spacecraft", "alien"}),
        # TICKET 31 — predicato a firma (CNF): la struttura obbligatoria del nome.
        # Width Index: vedi `data/width-index.json` (voce `tas:Fantascienza post-apocalittica`).
        req_genres_any=frozenset({878}),

    ),
    TaxonomyEntry(
        nome="Cyberpunk",
        tema="Fantascienza & Fantasy",
        priorita=80,
        derived_from_data=True,
        data_note="Derivato dai dati: 1jacobjohn S2 (Outside the Wire, Upgrade)",
        keywords=frozenset({"cyberpunk", "transhumanism", "artificial intelligence (a.i.)", "cyborg", "near future"}),
        # TICKET 31 — il sacco di keyword prendeva *M3GAN 2.0*, *Soulm8te*, *Companion* (film
        # sull'IA, non cyberpunk). La firma chiede il cyberpunk O due segnali co-occorrenti del
        # genere (cyborg + distopia, macchine pensanti + futuro prossimo), come da disegno §2.1.
        firma=frozenset({"cyberpunk", "tech noir", "biopunk"}),
        support_keywords=frozenset({"cyborg", "dystopia", "megacorporation", "virtual reality",
                                    "artificial intelligence (a.i.)", "transhumanism",
                                    "near future", "cybernetics", "hacker",
                                    "cybernetic enhancement"}),
        min_support_hits=2,
        # TICKET 31 — predicato a firma (CNF): la struttura obbligatoria del nome.
        # Width Index: vedi `data/width-index.json` (voce `tas:Cyberpunk`).
        req_genres_any=frozenset({878}),

    ),
    TaxonomyEntry(
        nome="Magia e stregoneria",
        tema="Fantascienza & Fantasy",
        priorita=85,
        derived_from_data=True,
        data_note="Derivato dai dati: moppierhead S3/S4 e flixinatoor99 S6 (Harry Potter, Wicked)",
        keywords=frozenset({"wizard", "witch", "magic", "spell", "sorcery"}),
        # TICKET 31 — predicato a firma (CNF): la struttura obbligatoria del nome.
        # Width Index: vedi `data/width-index.json` (voce `tas:Magia e stregoneria`).
        req_genres_any=frozenset({14, 16}),

    ),
    TaxonomyEntry(
        nome="Supereroi",
        tema="Fantascienza & Fantasy",
        priorita=80,
        derived_from_data=True,
        data_note="Derivato dai dati: 1jacobjohn S5 e flixinatoor99 S7 (Superman, Avatar)",
        keywords=frozenset({"superhero", "super power", "based on comic", "marvel cinematic universe (mcu)"}),
        # TICKET 31 — predicato a firma (CNF): la struttura obbligatoria del nome.
        # Width Index: vedi `data/width-index.json` (voce `tas:Supereroi`).
        req_genres_any=frozenset({28, 878, 12, 16}),

    ),
    TaxonomyEntry(
        nome="Viaggi nel tempo",
        tema="Fantascienza & Fantasy",
        priorita=80,
        derived_from_data=False,
        data_note="Pattern tematico classico di catalogo fantascientifico",
        keywords=frozenset({"time travel", "multiverse", "alternate timeline", "parallel world"}),
        # TICKET 31 — predicato a firma (CNF): la struttura obbligatoria del nome.
        # Width Index: vedi `data/width-index.json` (voce `tas:Viaggi nel tempo`).
        req_genres_any=frozenset({878, 14}),

    ),

    # --- Thriller, Giallo & Crime (6 voci) ---
    TaxonomyEntry(
        nome="Giallo investigativo",
        tema="Crime, Thriller & Mistero",
        priorita=85,
        derived_from_data=True,
        data_note="Derivato dai dati: pepsipex S1, pepsipex S2 e sangam456 S1",
        keywords=frozenset({"murder mystery", "whodunit", "detective", "investigation", "homicide detective"}),
        # TICKET 31 — predicato a firma (CNF): la struttura obbligatoria del nome.
        # Width Index: vedi `data/width-index.json` (voce `tas:Giallo investigativo`).
        req_genres_any=frozenset({9648, 80, 53}),

    ),
    TaxonomyEntry(
        nome="True crime",
        tema="Crime, Thriller & Mistero",
        priorita=90,
        derived_from_data=True,
        data_note="Derivato dai dati: sappss S5 e 1jacobjohn S4 / S6",
        keywords=frozenset({"true crime", "crime documentary", "serial killer", "dramatization"}),
        firma=frozenset({"true crime", "crime documentary"}),
        # TICKET 31 — predicato a firma (CNF): la struttura obbligatoria del nome.
        # Width Index: vedi `data/width-index.json` (voce `tas:True crime`).
        req_genres_any=frozenset({99, 80}),

    ),
    TaxonomyEntry(
        nome="Thriller di spionaggio",
        tema="Crime, Thriller & Mistero",
        priorita=85,
        derived_from_data=True,
        data_note="Derivato dai dati: pepsipex S4 (Slow Horses, Lioness, The Agency)",
        keywords=frozenset({"spy", "spy thriller", "espionage", "secret agent", "british spy", "central intelligence agency (cia)"}),
        # TICKET 31 — predicato a firma (CNF): la struttura obbligatoria del nome.
        # Width Index: vedi `data/width-index.json` (voce `tas:Thriller di spionaggio`).
        req_genres_any=frozenset({53, 28}),

    ),
    TaxonomyEntry(
        nome="Thriller psicologico",
        tema="Crime, Thriller & Mistero",
        priorita=80,
        derived_from_data=True,
        data_note="Derivato dai dati: sappss S2 e pepsipex S2",
        keywords=frozenset({"psychological thriller", "mental illness", "paranoia", "obsession", "hallucination"}),
        # TICKET 31 — predicato a firma (CNF): la struttura obbligatoria del nome.
        # Width Index: vedi `data/width-index.json` (voce `tas:Thriller psicologico`).
        req_genres_any=frozenset({53}),

    ),
    TaxonomyEntry(
        nome="Mafia e gangster",
        tema="Crime, Thriller & Mistero",
        priorita=75,
        derived_from_data=False,
        data_note="Pattern classico crime / mafia del catalogo",
        keywords=frozenset({"organized crime", "mafia", "drug cartel", "gangster", "heist"}),
        # TICKET 31 — predicato a firma (CNF): la struttura obbligatoria del nome.
        # Width Index: vedi `data/width-index.json` (voce `tas:Mafia e gangster`).
        req_genres_any=frozenset({80, 18}),

    ),
    TaxonomyEntry(
        nome="Horror soprannaturale",
        tema="Crime, Thriller & Mistero",
        priorita=85,
        derived_from_data=True,
        data_note="Derivato dai dati: carverclan S1 (I peccatori, Stranger Things) e pepsipex S5",
        keywords=frozenset({"supernatural horror", "demon", "possession", "ghost", "haunted house", "supernatural"}),
        # Il nome dice «soprannaturale», quindi il soprannaturale deve esserci. Senza firma la voce
        # vinceva su una riga di anime (Hellsing, Baccano, Trigun, Claymore, Mononoke) dove
        # `supernatural horror`/`ghost`/`haunted house`/`possession` sono **0 su 8** e l'unica
        # prova e' `demon` in 2 titoli su 8. La riga e' horror/gore (5 e 4 su 8) e in tre titoli
        # e' `dark fantasy`: con la firma vince la keyword `Dark fantasy`, che e' quello che il
        # proprietario riconosce come giusto (13/12/2026).
        firma=frozenset({"supernatural horror", "ghost", "haunted house", "possession"}),
        # TICKET 31 — predicato a firma (CNF): la struttura obbligatoria del nome.
        # Width Index: vedi `data/width-index.json` (voce `tas:Horror soprannaturale`).
        req_genres_any=frozenset({27}),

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
        # Voce di formato: la sit-com deve essere dichiarata da una keyword, non dedotta dalla struttura della riga.
        firma=frozenset({"sitcom"}),
    ),
    TaxonomyEntry(
        nome="Commedia satirica",
        tema="Comedy & Sitcom",
        priorita=75,
        derived_from_data=True,
        data_note="Derivato dai dati: flixinatoor99 S3 (Spider-Noir, Parks & Rec, White Lotus)",
        keywords=frozenset({"satire", "social satire", "political satire", "parody"}),
        # TICKET 31 — predicato a firma (CNF): la struttura obbligatoria del nome.
        # Width Index: vedi `data/width-index.json` (voce `tas:Commedia satirica`).
        req_genres_any=frozenset({35}),

    ),
    TaxonomyEntry(
        nome="Commedia nera",
        tema="Comedy & Sitcom",
        priorita=70,
        derived_from_data=True,
        data_note="Derivato dai dati: sappss S7 (Brassic, This Country)",
        keywords=frozenset({"dark comedy", "crude comedy", "satire"}),
        # TICKET 31 — predicato a firma (CNF): la struttura obbligatoria del nome.
        # Width Index: vedi `data/width-index.json` (voce `tas:Commedia nera`).
        req_genres_any=frozenset({35}),

    ),
    TaxonomyEntry(
        nome="Commedia romantica",
        tema="Comedy & Sitcom",
        priorita=80,
        derived_from_data=True,
        data_note="Derivato dai dati: commedie romantiche classiche e moderne (es. Vacanze romane, One Day, Maxton Hall)",
        keywords=frozenset({"romcom", "friends to lovers", "love triangle", "first love", "screwball comedy"}),
        anime=False,
        medium=None,
        # TICKET 31 — predicato a firma (CNF): la struttura obbligatoria del nome.
        # Width Index: vedi `data/width-index.json` (voce `tas:Commedia romantica`).
        req_genres_any=frozenset({35, 10749}),

    ),

    # --- Drama, Epoca & Internazionale (6 voci) ---
    TaxonomyEntry(
        nome="Dramma d'epoca",
        tema="Drama & Internazionale",
        priorita=85,
        derived_from_data=True,
        data_note="Derivato dai dati: pepsipex S3 (La valle dell'Eden, The Forsytes)",
        keywords=frozenset({"period drama", "costume drama", "historical fiction", "19th century", "victorian era"}),
        # TICKET 31 — predicato a firma (CNF): la struttura obbligatoria del nome.
        # Width Index: vedi `data/width-index.json` (voce `tas:Dramma d'epoca`).
        req_genres_any=frozenset({18, 36}),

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
        # TICKET 31 — predicato a firma (CNF): la struttura obbligatoria del nome.
        # Width Index: vedi `data/width-index.json` (voce `tas:Thriller coreano`).
        req_genres_any=frozenset({53, 80}),

    ),
    TaxonomyEntry(
        nome="Dramma coreano",
        tema="Drama & Internazionale",
        priorita=80,
        derived_from_data=True,
        data_note="Derivato dai dati: castoffcrown S4 (Hospital Playlist, Four Hands Two Sonatas)",
        keywords=frozenset({"romance", "friendship", "melodrama", "family", "bromance"}),
        languages=frozenset({"ko"}),
        # TICKET 31 — predicato a firma (CNF): la struttura obbligatoria del nome.
        # Width Index: vedi `data/width-index.json` (voce `tas:Dramma coreano`).
        req_genres_any=frozenset({18, 10749}),

    ),
    TaxonomyEntry(
        nome="Commedia romantica asiatica",
        tema="Drama & Internazionale",
        priorita=80,
        derived_from_data=True,
        data_note="Derivato dai dati: romance asiatiche televisive e cinematografiche",
        keywords=frozenset({"romance", "romcom", "first love", "youth"}),
        languages=frozenset({"ko", "ja", "zh"}),
        # TICKET 31 — predicato a firma (CNF): la struttura obbligatoria del nome.
        # Width Index: vedi `data/width-index.json` (voce `tas:Commedia romantica asiatica`).
        req_genres_any=frozenset({35, 10749}),

    ),
    TaxonomyEntry(
        nome="Autore contemporaneo",
        tema="Drama & Internazionale",
        priorita=85,
        derived_from_data=True,
        data_note="Derivato dai dati: castoffcrown arthouse contemporaneo (Kore-eda, PTA, Wenders, Jarmusch, Hamaguchi, Reichardt, Baker, Bong Joon-ho)",
        keywords=frozenset({
            "arthouse", "independent film", "slow cinema",
            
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
        # NIENTE PROVA STRUTTURALE, e la ragione e' misurata (ticket 21). I ventun registi
        # d'autore viventi/recenti (Nolan 525, Villeneuve 137427, Fincher 7467, ...) erano la
        # candidata piu' ovvia, ma sul banco il fatto e' disponibile su **una** riga su 506 e non
        # da' il nome a **nessuna** (un tema di contenuto vince sempre, come deve). Una voce senza
        # evidenza non entra nella lista curata: il nome resta quello delle sue keyword, come prima.
    ),
    TaxonomyEntry(
        nome="Classici d'autore",
        tema="Drama & Internazionale",
        priorita=85,
        derived_from_data=True,
        data_note="Derivato dai dati: castoffcrown classici d'autore (Kurosawa, Ozu, Antonioni, Godard, Melville, Kassovitz, Scorsese, Lang, Malle, Tarkovsky, Hitchcock)",
        keywords=frozenset({
            "film noir", "neo realism", "italian neo realism", "french new wave",
            "french new wave", "german expressionism", "expressionism", "new german cinema",
            "new hollywood", "pre-code", "film noir",
            
            "world war ii", "french resistance", "holocaust (shoah)", "fascism",
            "road movie", "psychological drama", "existentialism",
        }),
        medium="movie",
        anime=False,
        excluded_keywords=frozenset({
            "romcom", "screwball comedy", "forbidden love", "superhero", "freedom fighter",
            "action hero", "giant monster", "kaiju", "space opera", "holiday", "christmas",
        }),
        # NIENTE PROVA STRUTTURALE, misurata (ticket 21). I quattordici registi classici (Kubrick
        # 240, Kurosawa 5026, Hitchcock 2636, Wilder 3146, Fellini 4415, Leone 4385, Bergman 6648,
        # Tarkovskij 8452, Godard 3776, Truffaut 1650, Rossellini 4410, De Sica 12329, Visconti
        # 15127, Antonioni 15189) coprono **0 righe** del banco: il nome «Classici d'autore» esce
        # gia' dalle keyword (`film noir`, `french new wave`, ...), che sono la sua prova vera.
    ),

    # --- Documentari, Sport & Spettacolo (7 voci) ---
    TaxonomyEntry(
        nome="Wrestling",
        tema="Sport & Documentari",
        priorita=95,
        derived_from_data=True,
        data_note="Derivato dai dati: moppierhead S5 (SmackDown, Raw, Sumo)",
        keywords=frozenset({"wrestling", "sports entertainment", "world wrestling entertainment (wwe)", "professional wrestling", "sumo", "pro wrestling"}),
        # Il nome afferma un formato: serve la prova del wrestling (o del suo circuito).
        firma=frozenset({"wrestling", "pro wrestling", "professional wrestling", "sports entertainment", "world wrestling entertainment (wwe)", "all elite wrestling (aew)"}),
    ),
    TaxonomyEntry(
        nome="Documentari naturalistici",
        tema="Sport & Documentari",
        priorita=85,
        derived_from_data=True,
        data_note="Derivato dai dati: sappss S4 e 1jacobjohn S15 (Big Beasts, Pianeta preistorico)",
        keywords=frozenset({"nature documentary", "nature", "wildlife", "ocean", "animals", "farm"}),
        # Il nome dice «documentari»: `farm` o `animals` da soli non bastano, serve la natura.
        firma=frozenset({"nature documentary", "animal documentary", "wildlife", "ocean", "animals"}),
        # TICKET 31 — predicato a firma (CNF): la struttura obbligatoria del nome.
        # Width Index: vedi `data/width-index.json` (voce `tas:Documentari naturalistici`).
        req_genres_any=frozenset({99}),

    ),
    TaxonomyEntry(
        nome="Documentari sportivi",
        tema="Sport & Documentari",
        priorita=85,
        derived_from_data=True,
        data_note="Derivato dai dati: Formula 1, MotoGP, basket, calcio e grandi atleti",
        keywords=frozenset({
            "sports documentary", "athlete", "racing", "car race", "football (soccer)",
            "olympic games", "basketball", "motor sport", "extreme sports",
            "championship", "world cup", "boxing",
        }),
        # Il nome dice «documentari»: `boxing` da solo faceva vincere la voce su *Rocky II*, che e' un film di finzione
        # La firma chiede la parola documentario.
        # TICKET 48 (G13-2): la firma RESTA il documentario (il test su *Rocky II* lo pretende), ma
        # il nome e' «Documentari SPORTIVI»: un documentario su cinema/attori/musica non e' sportivo
        # (P39 S: *Spielberg*, *Val*, *STILL*). Il divieto e' la clausola CNF del nome.
        firma=frozenset({"sports documentary", "documentary", "documentary film", "biographical documentary"}),
        forbid_keywords=frozenset({
            "filmmaking", "film director", "cinema", "actor", "actress",
            "biography", "music",
        }),
        # TICKET 31 — predicato a firma (CNF): la struttura obbligatoria del nome.
        # Width Index: vedi `data/width-index.json` (voce `tas:Documentari sportivi`).
        req_genres_any=frozenset({99}),

    ),
    TaxonomyEntry(
        nome="Cucina",
        tema="Sport & Documentari",
        priorita=80,
        derived_from_data=True,
        data_note="Derivato dai dati: serie e documentari gastronomici, chef e food",
        keywords=frozenset({"cooking", "culinary arts", "food", "chef", "restaurant", "baking", "gastronomy", "foodie", "cuisine"}),
        # Il nome afferma un ambito: la cucina deve comparire nei titoli.
        firma=frozenset({"cooking", "cooking show", "cooking competition", "culinary arts", "chef", "baking", "gastronomy"}),
    ),
    TaxonomyEntry(
        nome="Motori e corse",
        tema="Sport & Documentari",
        priorita=85,
        derived_from_data=True,
        data_note="Derivato dai dati: 1jacobjohn S14 (Car Masters, The Grand Tour)",
        keywords=frozenset({"automobile", "car race", "classic cars", "car restoration"}),
        # Il nome afferma l'ambito motori: la prova sono le corse o le auto, non l'azione generica.
        firma=frozenset({"car race", "racing", "motorsport", "racing driver", "automobile", "car restoration", "classic cars"}),
    ),
    TaxonomyEntry(
        nome="Teatro e musical",
        tema="Sport & Documentari",
        priorita=85,
        derived_from_data=True,
        data_note="Derivato dai dati: carverclan S2 (Peter Pan Goes Wrong, Great Performances)",
        keywords=frozenset({"filmed theater", "based on play or musical", "stage musical"}),
        # Il nome afferma il formato musicale o teatrale: la firma lo pretende.
        firma=frozenset({"musical", "stage musical", "broadway musical", "based on play or musical", "filmed theater", "live musical performance"}),
    ),
    TaxonomyEntry(
        nome="Fede e spiritualità",
        tema="Sport & Documentari",
        priorita=80,
        derived_from_data=True,
        data_note="Derivato dai dati: 1jacobjohn S8 (The Chosen, Il re dei re)",
        keywords=frozenset({"christian faith", "christian film", "religion", "spirituality"}),
        # Il nome afferma un tema religioso: la prova deve essere religiosa, non genericamente «emozionante».
        firma=frozenset({"christian faith", "christian film", "faith", "religion", "spirituality", "religion and spirituality"}),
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
        # Il nome dice «western»: serve una keyword di western (il «contemporaneo» lo dice l'anno dei titoli, non una keyword).
        firma=frozenset({"western", "neo-western", "cowboy", "frontier"}),
        # TICKET 31 — predicato a firma (CNF): la struttura obbligatoria del nome.
        # Width Index: vedi `data/width-index.json` (voce `tas:Western contemporaneo`).
        req_genres_any=frozenset({37}),

    ),
    TaxonomyEntry(
        nome="Blockbuster d'azione",
        tema="Crime, Thriller & Mistero",
        priorita=85,
        derived_from_data=True,
        data_note="Derivato dai dati: franchise action e thriller (John Wick, Sisu, The Accountant, Bullet Train, The Gray Man)",
        keywords=frozenset({"assassin", "hitman", "revenge", "secret agent", "hand to hand combat", "action hero"}),
        medium="movie",
        # LA PROVA STRUTTURALE (ticket 21): il nome dice «blockbuster» e il fatto e' chi lo
        # produce. Cameron 2710, Nolan 525, Scott 578, Spielberg 488, Villeneuve 137427; 20th
        # Century Studios 127928, Legendary 923, Lightstorm 574 (la casa di Cameron), Syncopy 9996
        # (quella di Nolan). Id letti dai dati con `.scratch/tema-prima/risolvi.py`, non a memoria.
        # FUORI, e misurato: `20th Century Fox` 25 e' lo stesso studio prima del cambio di nome
        # TMDB, ma nei dati e' anche quello di *Mamma, ho perso l'aereo* e delle commedie di Natale:
        # su una riga cosi' il nome «Blockbuster d'azione» sarebbe falso. Togliendolo la riga vera
        # (Avatar/Predator/Dune/Aliens/Alien: Romulus) resta confermata 4/5, e la riga di commedie
        # scende a 0/5.
        directors=frozenset({2710, 525, 578, 488, 137427}),
        companies=frozenset({127928, 923, 574, 9996}),
        # TICKET 31 — predicato a firma (CNF): la struttura obbligatoria del nome.
        # Width Index: vedi `data/width-index.json` (voce `tas:Blockbuster d'azione`).
        req_genres_any=frozenset({28}),

    ),
    TaxonomyEntry(
        nome="Commedia d'azione",
        tema="Comedy & Sitcom",
        priorita=80,
        derived_from_data=True,
        data_note="Derivato dai dati: blockbuster d'azione comica streaming (Red Notice, The Adam Project, The Man from Toronto, Uncharted)",
        keywords=frozenset({"action comedy", "buddy comedy", "caper", "heist", "treasure hunt"}),
        medium="movie",
        # TICKET 31 — predicato a firma (CNF): la struttura obbligatoria del nome.
        # Width Index: vedi `data/width-index.json` (voce `tas:Commedia d'azione`).
        req_genres_any=frozenset({35}),

    ),
    TaxonomyEntry(
        nome="Mostri e creature",
        tema="Fantascienza & Fantasy",
        priorita=85,
        derived_from_data=True,
        data_note="Derivato dai dati: creature marine, kaiju e dinosauri (Shark, Meg, Jurassic Park, Godzilla e Kong, Crawl)",
        keywords=frozenset({"shark", "giant monster", "creature feature", "dinosaur", "kaiju", "monster"}),
        medium="movie",
        # TICKET 31 — predicato a firma (CNF): la struttura obbligatoria del nome.
        # Width Index: vedi `data/width-index.json` (voce `tas:Mostri e creature`).
        req_genres_any=frozenset({27, 878, 53, 14}),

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
        # TICKET 31 — predicato a firma (CNF): la struttura obbligatoria del nome.
        # Width Index: vedi `data/width-index.json` (voce `tas:Samurai e jidaigeki`).
        req_genres_any=frozenset({18, 28, 12, 36}),

    ),
    TaxonomyEntry(
        nome="Poliziesco britannico",
        tema="Crime, Thriller & Mistero",
        priorita=85,
        derived_from_data=True,
        data_note="Derivato dai dati: serie poliziesche e procedurali UK (Vera, Unforgotten, Happy Valley, McDonald & Dodds)",
        keywords=frozenset({"police detective", "police procedural", "murder investigation", "british crimes", "scotland yard"}),
        medium="series",
        # `british crime` non esiste nel vocabolario del canone: la firma reale e' `scotland yard`.
        # Se nemmeno quella c'e', il nome non si usa — meglio «Crime» o l'astensione di un nome
        # che afferma «britannico» su Chernobyl e I Soprano.
        firma=frozenset({"scotland yard", "british crimes"}),
        countries=frozenset({"GB"}),
        # TICKET 31 — predicato a firma (CNF): la struttura obbligatoria del nome.
        # Width Index: vedi `data/width-index.json` (voce `tas:Poliziesco britannico`).
        req_genres_any=frozenset({80, 9648}),

    ),
    TaxonomyEntry(
        nome="Storie LGBTQ+",
        tema="Drama & Internazionale",
        priorita=85,
        derived_from_data=True,
        data_note="Derivato dai dati: serie e film a tematica queer (Young Royals, Uno di noi sta mentendo, Heartstopper, Fellow Travelers)",
        keywords=frozenset({"lgbt", "gay theme", "boys' love (bl)", "queer", "lesbian"}),
    ),
    TaxonomyEntry(
        nome="Giallo classico",
        tema="Crime, Thriller & Mistero",
        priorita=85,
        derived_from_data=True,
        data_note="Derivato dai dati: adattamenti Agatha Christie e gialli deduttivi leggeri (Ludwig, Professor T, Towards Zero)",
        keywords=frozenset({"cosy crime", "whodunit", "amateur detective"}),
        # Il nome promette un giallo classico: la firma chiede la prova del giallo deduttivo.
        firma=frozenset({"cosy crime", "whodunit", "amateur detective"}),
        # TICKET 31 — predicato a firma (CNF): la struttura obbligatoria del nome.
        # Width Index: vedi `data/width-index.json` (voce `tas:Giallo classico`).
        req_genres_any=frozenset({9648, 80, 53}),

    ),

    # --- TICKET 33 — IL CANALE STRUTTURALE ALLARGATO (studi di produzione) ---------------------
    # PERCHE'. Il segnale strutturale e' verificabile al 100% (un fatto: la casa di produzione del
    # seme e del titolo di testa) e non dipende dalle keyword TMDB, che mancano o sono generiche.
    # Queste voci NON aggiungono un canale di nome nuovo: usano `voce_strutturale` (ticket 21), che
    # le consulta quando la riga non ha un tema di CONTENUTO confermato (tipicamente una riga che si
    # chiamava col solo FORMATO, «Anime»): il fatto prende il comando e il nome diventa quello dello
    # studio. Gli id sono letti dai Parquet (`production_companies`), non scritti a memoria:
    # `.scratch/tema-prima/strutturali_g8.py`.
    # ACCETTAZIONE DEL TICKET 33: ognuna deve accendersi su >= 3 righe del banco con Purity@12 >=95%
    # e NON duplicare un concetto della mappa dei conflitti (`data/conflict-map.json`). Le voci che
    # non spostano il pool di >= 1 riga/profilo si tolgono.
    # MISURATO (`copertura_strutturale.py --dump dump-g8e.json`) e APPLICATO: delle 10 voci
    # candidate 8 avevano copertura ZERO sul banco (Studio Ghibli, A24, Madhouse, MAPPA, Kyoto
    # Animation, Production I.G, Toei, Blumhouse) e sono state TOLTE qui; restano le due che il
    # fatto accende: `Animazione Pixar` (3 righe / 3 profili, nome dato a 1) e `Marvel Studios`
    # (2 righe / 2 profili, nome dato a 0: il fatto c'e' ma vince un tema di contenuto).
    TaxonomyEntry(
        nome="Animazione Pixar",
        tema="Animazione & Anime",
        priorita=85,
        derived_from_data=True,
        data_note="Studio: Pixar (TMDB company 3, 129 titoli nel canone). Il fatto e' la casa di produzione.",
        keywords=frozenset({"pixar"}),
        firma=frozenset({"pixar"}),
        companies=frozenset({3}),
        req_genres_any=frozenset({16}),
        anime=False,
    ),
    TaxonomyEntry(
        nome="Marvel Studios",
        tema="Fantascienza & Fantasy",
        priorita=80,
        derived_from_data=True,
        data_note="Studio: Marvel Studios (TMDB company 420, 125 titoli nel canone).",
        keywords=frozenset(),
        companies=frozenset({420}),
    ),
    # --- TICKET 40 — LE 8 VOCI STRUTTURALI RIPRISTINATE + LE VOCI PAESE x GENERE / REGISTI ---
    # Le 8 rimosse nel giro 8 (copertura 0 perche' mancava il generatore strutturale) tornano
    # qui: con `X_struct` (services/graph/strutturali.py) ognuna CREA righe dai semi, non solo
    # rinomina. Gli id sono quelli letti dai Parquet (`tmdb-studi.json`, `DIR`, `tmdb-lingue.json`).
    TaxonomyEntry(
        nome="Studio Ghibli", tema="Animazione & Anime", priorita=85, derived_from_data=True,
        data_note="Studio: Ghibli (TMDB company 10342, 37 titoli nel canone).",
        keywords=frozenset(), companies=frozenset({10342}), anime=True, medium="movie",
    ),
    TaxonomyEntry(
        nome="A24", tema="Drama & Internazionale", priorita=80, derived_from_data=True,
        data_note="Studio: A24 (TMDB company 41077, 104 titoli nel canone).",
        keywords=frozenset(), companies=frozenset({41077}), anime=False,
    ),
    TaxonomyEntry(
        nome="Anime Madhouse", tema="Animazione & Anime", priorita=80, derived_from_data=True,
        data_note="Studio: Madhouse (TMDB company 3464, 196 titoli nel canone).",
        keywords=frozenset(), companies=frozenset({3464}), anime=True, req_genres_any=frozenset({16}),
    ),
    TaxonomyEntry(
        nome="Anime MAPPA", tema="Animazione & Anime", priorita=80, derived_from_data=True,
        data_note="Studio: MAPPA (TMDB company 21444, 53 titoli nel canone).",
        keywords=frozenset(), companies=frozenset({21444}), anime=True, req_genres_any=frozenset({16}),
    ),
    TaxonomyEntry(
        nome="Anime Kyoto Animation", tema="Animazione & Anime", priorita=80, derived_from_data=True,
        data_note="Studio: Kyoto Animation (TMDB company 5438, 46 titoli nel canone).",
        keywords=frozenset(), companies=frozenset({5438}), anime=True, req_genres_any=frozenset({16}),
    ),
    TaxonomyEntry(
        nome="Anime Production I.G", tema="Animazione & Anime", priorita=80, derived_from_data=True,
        data_note="Studio: Production I.G (TMDB company 529, 173 titoli nel canone).",
        keywords=frozenset(), companies=frozenset({529}), anime=True, req_genres_any=frozenset({16}),
    ),
    TaxonomyEntry(
        nome="Anime Toei", tema="Animazione & Anime", priorita=80, derived_from_data=True,
        data_note="Studio: Toei Animation (TMDB company 5542, 309 titoli nel canone).",
        keywords=frozenset(), companies=frozenset({5542}), anime=True, req_genres_any=frozenset({16}),
    ),
    TaxonomyEntry(
        nome="Blumhouse", tema="Crime, Thriller & Mistero", priorita=80, derived_from_data=True,
        data_note="Studio: Blumhouse (TMDB company 3172/68884, 131+79 titoli nel canone).",
        keywords=frozenset(), companies=frozenset({3172, 68884}), anime=False, medium="movie",
        req_genres_any=frozenset({27}),
    ),
    TaxonomyEntry(
        nome="Regia: Christopher Nolan", tema="Drama & Internazionale", priorita=80, derived_from_data=True,
        data_note="Regista: Christopher Nolan (TMDB person 525, 16 titoli nel canone).",
        keywords=frozenset(), directors=frozenset({525}), medium="movie",
    ),
    TaxonomyEntry(
        nome="Regia: Denis Villeneuve", tema="Drama & Internazionale", priorita=75, derived_from_data=True,
        data_note="Regista: Denis Villeneuve (TMDB person 137427, 13 titoli nel canone).",
        keywords=frozenset(), directors=frozenset({137427}), medium="movie",
    ),
    TaxonomyEntry(
        nome="Regia: David Fincher", tema="Drama & Internazionale", priorita=75, derived_from_data=True,
        data_note="Regista: David Fincher (TMDB person 7467, 13 titoli nel canone).",
        keywords=frozenset(), directors=frozenset({7467}), medium="movie",
    ),
    TaxonomyEntry(
        nome="Regia: Hayao Miyazaki", tema="Animazione & Anime", priorita=80, derived_from_data=True,
        data_note="Regista: Hayao Miyazaki (TMDB person 608, 18 titoli nel canone).",
        keywords=frozenset(), directors=frozenset({608}), medium="movie", anime=True,
    ),
    TaxonomyEntry(
        nome="Regia: Steven Spielberg", tema="Drama & Internazionale", priorita=75, derived_from_data=True,
        data_note="Regista: Steven Spielberg (TMDB person 488, 41 titoli nel canone).",
        keywords=frozenset(), directors=frozenset({488}), medium="movie",
    ),
    TaxonomyEntry(
        nome="Regia: Satoshi Kon", tema="Animazione & Anime", priorita=75, derived_from_data=True,
        data_note="Regista: Satoshi Kon (TMDB person 40333, 5 titoli nel canone).",
        keywords=frozenset(), directors=frozenset({40333}), medium="movie", anime=True,
    ),
    TaxonomyEntry(
        nome="Legendary Pictures", tema="Fantascienza & Fantasy", priorita=75, derived_from_data=True,
        data_note="Studio: Legendary (TMDB company 923, 72 titoli nel canone).",
        keywords=frozenset(), companies=frozenset({923}), anime=False,
    ),
    TaxonomyEntry(
        nome="Syncopy", tema="Fantascienza & Fantasy", priorita=70, derived_from_data=True,
        data_note="Studio: Syncopy (TMDB company 9996, 13 titoli nel canone).",
        keywords=frozenset(), companies=frozenset({9996}), anime=False,
    ),
)

# TICKET 42 (G11-1) — LE CLAUSOLE DEL GIRO 11, applicate QUI una volta sola: le voci spente
# (`VOCI_DISATTIVATE_G11`: contenitori vuoti, stagionali ambigui, etichette cliniche, paesi nudi,
# studi multi-genere) escono dal vocabolario, e le voci recidive ricevono la loro clausola CNF
# (`clausole_g11.PATCH_VOCI_RECIDIVE`). Il nome `TASSONOMIA_36` resta: e' il nome storico del
# vocabolario, non un conteggio.
from graph.clausole_g11 import (  # noqa: E402
    FICTION_FORBID_GENRES as _G11_FICTION_G,
    FICTION_FORBID_KEYWORDS as _G11_FICTION_KW,
    LEGGERI_FORBID_GENRES as _G11_LEGGERI_G,
    GENERE_DOCUMENTARIO as _G11_GENERE_DOC,
    PATCH_PER_NOME as _PATCH_G11,
    applica_clausole_g11 as _applica_clausole_g11,
    e_concept_documentario as _e_concept_documentario,
)

TASSONOMIA_36: tuple[TaxonomyEntry, ...] = _applica_clausole_g11(TASSONOMIA_36)


# ==============================================================================
# LA LISTA CURATA CON LA PROVA STRUTTURALE (ticket 21)
# ==============================================================================
# LE DUE VOCI CON UNA PROVA STRUTTURALE, e perche' sono due e non sei.
# Il ticket 21 proponeva cinque-sei candidati. Sono entrati quelli con un'evidenza MISURATA sul
# banco dei 40 profili e sul profilo vero (`.scratch/tema-prima/copertura_strutturale.py`), e gli
# altri sono stati respinti col numero che li respinge — non per prudenza:
#   · *Animazione d'autore*  — Miyazaki 608, Takahata 628, Kon 40333, Dudok de Wit 935705,
#                              Moore 96676, Twomey 96677; Studio Ghibli 10342. Sul banco il fatto
#                              c'e' su 5 righe/5 profili e DA' IL NOME a 4 (5/5, 5/5, 3/5); sul
#                              profilo vero alla riga dei film d'animazione (5/5).
#   · *Blockbuster d'azione* — Cameron 2710, Nolan 525, Scott 578, Spielberg 488, Villeneuve
#                              137427; 20th Century Studios 127928, Legendary 923, Lightstorm 574,
#                              Syncopy 9996. Sul profilo vero da' il nome alla riga «Avatar»
#                              (5/5 su Avatar/Predator/Dune/Aliens/Alien: Romulus), che senza
#                              questo fatto non aveva nome e non veniva servita; sul banco il
#                              fatto non copre nessuna riga (0/506) — e' l'evidenza piu' debole
#                              della lista, ed e' 1 profilo su 3, NON i 3 che il ticket chiede.
# Respinte, col numero: *Classici d'autore* (14 registi classici, 0 righe sul banco: il nome esce
# gia' dalle keyword) e *Autore contemporaneo* (21 registi, fatto disponibile su 1 riga su 506, e
# il nome non lo da' mai: vince un tema di contenuto). Una voce senza evidenza non si aggiunge.
# Tutti gli id sono stati LETTI dal canone e dai Parquet (`DIR`, `production_companies`) con
# `.scratch/tema-prima/risolvi.py`: un id scritto a memoria e' un id sbagliato che nessuno vede.
#
# Non e' un secondo vocabolario: sono due voci di `TASSONOMIA_36` con due campi in piu'. La loro
# gara (quando il nome non e' un formato e la testa non conferma nessuna keyword) e' in
# `voce_strutturale()`; la loro copertura misurata sta nel report del ticket 21, voce per voce.
VOCI_CON_STRUTTURA: tuple[str, ...] = (
    "Animazione d'autore",
    "Blockbuster d'azione",
)


def voci_con_struttura(
    entries: Iterable[TaxonomyEntry] | None = None,
) -> tuple[TaxonomyEntry, ...]:
    """Le voci che hanno una prova STRUTTURALE (regista o studio), in ordine stabile.

    L'ordine e' quello di dichiarazione del vocabolario: serve al determinismo delle gare, dove il
    pareggio si scioglie sul nome della voce (mai su `hash()`, salato a ogni processo).
    """
    base = list(TASSONOMIA_36 if entries is None else entries)
    return tuple(e for e in base if e.directors or e.companies)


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
        paesi: dict[Any, int] = cluster_evidence.get("countries", {})
        tot_paesi = sum(paesi.values())
        if tot_paesi == 0:
            return False, 0.0
        # TICKET 47: `orig_country` ora e' la TUPLA di tutti i paesi del titolo (prima una stringa):
        # la voce conferma se ALMENO UNO dei paesi del titolo e' fra i suoi.
        _set_entry = {str(x).strip().upper() for x in entry.countries}
        match_p = 0
        for p, cnt in paesi.items():
            _ps = ({str(x).strip().upper() for x in p}
                   if isinstance(p, (tuple, list, set, frozenset))
                   else {str(p).strip().upper()})
            if _ps & _set_entry:
                match_p += cnt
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

    # 4d. Firma: la parte discriminante del nome deve comparire nei membri. E' parte della prova
    # KEYWORD, non della struttura: dal ticket 21 un fallimento della firma non e' piu' un rifiuto
    # definitivo, perche' la voce puo' essere provata da un regista o da uno studio (vedi 5b).
    prova_firma = True
    if entry.firma:
        member_kws_f: list[set[str]] = cluster_evidence.get("member_kws", [])
        if member_kws_f:
            prova_firma = any(kws & entry.firma for kws in member_kws_f)
        else:
            kw_counts_f: dict[str, int] = cluster_evidence.get("kw_counts", {})
            prova_firma = any(kw_counts_f.get(k, 0) > 0 for k in entry.firma)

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

    # 5b. LA PROVA STRUTTURALE (ticket 21). Il predicato della voce e' una DISGIUNZIONE
    # TIPIZZATA: la struttura (medium/anime/adulto/lingua/paese, gia' verificata sopra) e'
    # obbligatoria, e poi serve ALMENO UNA prova fra keyword/firma, regista, studio. Serve perche'
    # TMDB non ha il tag che il nome promette: i film Ghibli non sono `hand drawn animation`, ma
    # Miyazaki e la casa di produzione sono un fatto esatto. La soglia e' la stessa
    # `min_confidence` della voce (0,50): se il fatto copre meno di meta' dei membri, la riga non
    # e' quella cosa — un solo film Ghibli in mezzo a cinque non fa una riga «Animazione d'autore».
    prove: list[bool] = []
    coperture: list[float] = []
    if entry.keywords or entry.firma:
        prove.append(bool(prova_firma) and coverage >= float(entry.min_confidence))
        coperture.append(coverage)
    cov_dir = _copertura_strutturale(entry.directors, cluster_evidence.get("member_dirs"), sz)
    if entry.directors:
        prove.append(cov_dir >= float(entry.min_confidence))
        coperture.append(cov_dir)
    cov_comp = _copertura_strutturale(entry.companies, cluster_evidence.get("member_comps"), sz)
    if entry.companies:
        prove.append(cov_comp >= float(entry.min_confidence))
        coperture.append(cov_comp)

    if prove and not any(prove):
        return False, max(coperture, default=0.0)

    return True, max(coperture, default=coverage)


def _copertura_strutturale(
    ids: frozenset[int] | None,
    valori: Sequence[Any] | None,
    sz: int,
) -> float:
    """Quota dei membri il cui regista (o studio) e' nella lista della voce (ticket 21).

    `valori` e' una sequenza allineata ai membri: per i registi un id per membro (0 = nessuno,
    come `DIR` nel canone), per gli studi una tupla di id per membro. Assente o vuoto = 0.0: senza
    il fatto la voce non ha QUESTA prova (non e' un rifiuto della voce, e' assenza di evidenza).
    """
    if not ids or not valori or sz <= 0:
        return 0.0
    n = 0
    for v in list(valori)[:sz]:
        if isinstance(v, (frozenset, set, tuple, list)):
            if ids & {int(x) for x in v}:
                n += 1
        else:
            try:
                if int(v) in ids:
                    n += 1
            except (TypeError, ValueError):
                continue
    return float(n) / float(sz)


def conferme_strutturali(
    entry: TaxonomyEntry,
    testa_dirs: Sequence[Any] | None,
    testa_comps: Sequence[Any] | None,
) -> tuple[int, int]:
    """(conferme, valutabili) di un FATTO STRUTTURALE sulla testa della riga (ticket 21).

    E' la stessa regola ternaria del ticket 20, applicata al canale strutturale: un titolo
      · CONFERMA la voce se il suo regista e' in `entry.directors` oppure uno dei suoi studi e' in
        `entry.companies` — un fatto esatto, non un tag mancante;
      · e' VALUTABILE se il fatto esiste per lui (regista > 0 o almeno uno studio): un titolo senza
        regista e senza studi non e' un no, e' un'assenza (come il titolo senza keyword);
      · altrimenti e' un FALSO.
    Il conteggio dei valutabili non e' mai il numero dei titoli: la regola di maggioranza
    (`confermato`) si applica su quello che si puo' vedere. I titoli vanno passati gia' tagliati
    alla testa (`voce_strutturale` lo fa: primi `RIGA_TESTA_N`).
    """
    dirs = list(testa_dirs or ())
    comps = list(testa_comps or ())
    n = max(len(dirs), len(comps))
    conferme = valutabili = 0
    for i in range(n):
        d = 0
        if i < len(dirs):
            try:
                d = int(dirs[i] or 0)
            except (TypeError, ValueError):
                d = 0
        c = comps[i] if i < len(comps) else ()
        c = {int(x) for x in c} if isinstance(c, (frozenset, set, tuple, list)) else set()
        ha_fatto = d > 0 or bool(c)
        if not ha_fatto:
            continue                     # assenza, non negazione
        valutabili += 1
        if (entry.directors and d in entry.directors) or (entry.companies and c & entry.companies):
            conferme += 1
    return conferme, valutabili


def voce_strutturale(
    cluster_evidence: Mapping[str, Any],
    entries: Iterable[TaxonomyEntry] | None = None,
    nomi_gia_usati: set[str] | None = None,
) -> tuple[TaxonomyEntry | None, int, int]:
    """La voce che la TESTA della riga prova con un fatto: `(voce, conferme, valutabili)`.

    PERCHE' ESISTE (ticket 21). Le voci con `directors`/`companies` non possono gareggiare sulle
    keyword: la loro prova non e' una parola. Qui la gara e' un'altra, e ha TRE condizioni:
      1. la voce passa `valuta_cluster` sui SEMI (struttura + fatto che copre >= `min_confidence`);
      2. il fatto si vede nella testa: `confermato(conferme, valutabili)` sui primi
         `RIGA_TESTA_N` titoli serviti, con la regola ternaria di `conferme_strutturali`;
      3. il nome non e' gia' usato da un'altra riga della stessa home.
    Fra le voci che passano vince quella con piu' conferme; a parita' di conferme la piu' coprente
    sui semi, poi il nome (deterministico, niente `hash()`).
    """
    testa_dirs = cluster_evidence.get("testa_dirs")
    testa_comps = cluster_evidence.get("testa_comps")
    if not testa_dirs and not testa_comps:
        return None, 0, 0
    # LA TESTA E' QUELLA CHE L'UTENTE VEDE: i primi `RIGA_TESTA_N` (5), non tutti i titoli che il
    # chiamante ha in mano. La nomina passa 8-12 titoli (per le keyword della tassonomia e per la
    # regola saga), la guardia 5: se questa funzione contasse tutti, il nome verrebbe da un fatto
    # che nei primi cinque non c'e' — e il numero del gate («confermata >= 3/5») non sarebbe vero.
    _n_testa = int(RIGA_TESTA_N)
    testa_dirs = list(testa_dirs or ())[:_n_testa]
    testa_comps = list(testa_comps or ())[:_n_testa]
    _n_titoli = max(len(testa_dirs), len(testa_comps))
    _strato = strato_di(cluster_evidence.get("medium"), cluster_evidence.get("anime_pct"))
    usati = nomi_gia_usati or set()
    cand: list[tuple[int, float, str, TaxonomyEntry, int]] = []
    for entry in voci_con_struttura(entries):
        if entry.nome in usati:
            continue
        if not nome_ammesso_dal_lift(entry.nome, stratum=_strato,
                                     testa_kws=cluster_evidence.get("titoli_kws")):
            continue          # ticket 22: il gate del lift vale anche per il nome dato dal fatto
        ok, cov = valuta_cluster(dict(cluster_evidence), entry)
        if not ok:
            continue
        n_conf, n_val = conferme_strutturali(entry, testa_dirs, testa_comps)
        if not confermato(n_conf, n_val, max(0, _n_titoli - n_val)):
            continue
        cand.append((n_conf, float(cov), entry.nome, entry, int(n_val)))
    if not cand:
        return None, 0, 0
    cand.sort(key=lambda t: (-t[0], -t[1], t[2]))
    best = cand[0]
    return best[3], int(best[0]), int(best[4])



_DEFAULT_PRIOR_FALLBACK: float = 0.02

# Cache in memoria per IDF delle keyword e prior tassonomia calcolati una volta sul canone.
# Chiave: (percorso_vocab, percorso_tfidf, tuple_nomi_voci)
_STATS_CANON_CACHE: tuple[
    tuple[str, str, tuple[str, ...]],
    dict[str, float],
    dict[tuple[str, str], float],
] | None = None


def reset_cache_tassonomia() -> None:
    """Invalida la cache di IDF keyword e prior tassonomia (usato dai test / reset_singletons)."""
    global _STATS_CANON_CACHE, _KWS_MAPPA_CACHE, _VOCI_PER_NOME_CACHE, _CONCETTI_STRUTT_CACHE
    _STATS_CANON_CACHE = None
    # il predicato letterale del nome (ticket 24) ha due mappe derivate dal vocabolario: se un test
    # cambia `ETICHETTE_KW` o la tassonomia, devono rinascere come le altre cache.
    _KWS_MAPPA_CACHE = None
    _VOCI_PER_NOME_CACHE = None
    _CONCETTI_STRUTT_CACHE = None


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
) -> tuple[dict[str, float], dict[tuple[str, str], float]]:
    """Carica e mette in cache IDF keyword e prior tassonomia sul canone.

    Il BACKGROUND PER FASCIA non c'e' piu' (ticket 12): serviva solo a `nomina_da_keyword_stabile`,
    la Regola 1 ritirata dal ticket 04. Veniva calcolato al primo naming di ogni processo (su
    16.944 keyword x 6 gruppi) e poi buttato via, e `assegna_etichetta_cluster` lo assegnava a una
    variabile che non leggeva nessuno.
    """
    global _STATS_CANON_CACHE
    try:
        from graph import canon as _K
        from graph import interessi as _I

        vocab_p, tfidf_p = _I.percorso_kw_tfidf()
        entries_key = tuple(e.nome for e in entries)
        cache_key = (str(vocab_p), str(tfidf_p), entries_key)
        if _STATS_CANON_CACHE is not None and _STATS_CANON_CACHE[0] == cache_key:
            return _STATS_CANON_CACHE[1], _STATS_CANON_CACHE[2]

        kw_tuple = _I._carica_tfidf_keywords()
        if kw_tuple is None:
            return {}, {}
        kw_names, X_kw = kw_tuple
        _, _, n_canon, is_tv = _K.titoli()
        if X_kw.shape[0] != len(is_tv):
            return {}, {}
        kw_to_col = {name: i for i, name in enumerate(kw_names)}
        kw_idf = precalcola_idf_keywords(X_kw, kw_names, n_canon=n_canon)
        priors = precalcola_prior_tassonomia(X_kw, kw_to_col, entries, is_tv)
        _STATS_CANON_CACHE = (cache_key, kw_idf, priors)
        return kw_idf, priors
    except Exception:
        return {}, {}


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
    _strato_nc = strato_di(medium, cluster_evidence.get("anime_pct", 0.0))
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
        # TICKET 39.3 — un concetto largo non esce nudo nemmeno dal ramo tassonomia.
        if voce_larga_nuda(entry, _strato_nc):
            continue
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
    # LA COLLEZIONE DEVE ESSERE LA RIGA (ticket 14). Non basta che la riga PARTA dal franchise
    # (quota sui semi): la testa deve mostrarlo. Misurato sul banco: 34 righe su 40 chiamate col
    # nome del franchise avevano 0 o 1 titolo della collezione nei primi 12, e i giudici in cieco
    # le bocciavano all'89% («Amityville» con Madea, «Nativity» con un solo Nativity). Il canone
    # ha mediana 2 titoli per collezione: una riga che si chiama col nome del franchise e non lo
    # mostra non e' quella riga, e' una riga tematica con un nome preso in prestito.
    if n_testa < int(SAGA_RIGA_MIN_TITOLI):
        if diag is not None:
            diag["saga_riga"] = f"{n_testa} titoli < {int(SAGA_RIGA_MIN_TITOLI)}"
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
    # IL NOME SECCO DEL FRANCHISE (ticket 11, decisione del proprietario). «Altri come X» era la
    # stessa forma dell'astensione `_format_fallback` variante 1 — chi legge non distingueva «la
    # collezione TMDB esatta» da «non lo so» — e il prefisso di 12 caratteri sfondava i 32 su 5
    # nomi su 15. Il nome del franchise e' l'unico caso in cui il nome e' un FATTO, e con
    # `NAMING_SAGA_PREFISSO = ""` la decisione resta un parametro.
    nome = f"{NAMING_SAGA_PREFISSO}{nome}"
    if nomi_gia_usati and nome in nomi_gia_usati:
        return None, n_testa / float(n_tit)
    return nome, n_testa / float(n_tit)


# ==============================================================================
# REGOLA 1 + REGOLA 2: una sola classifica
# ==============================================================================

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


def confermato(conferme: int, valutabili: int, ignoti: int = 0) -> bool:
    """La testa conferma il nome? 4 su 5, con al massimo UN ignoto (ticket 20 -> ticket 25).

    Il ticket 25 alza l'asticella da 3/5 a **4/5**: una riga che passa 3/5 ha DUE intrusi su cinque
    nella prima schermata, e per chi guarda e' un minestrone. La regola, in una riga:

        conferme >= min(RIGA_TESTA_MIN, valutabili)   E   ignoti <= RIGA_TESTA_IGNOTI_MAX

    · con 5 titoli valutabili servono 4 conferme (4/5, precisione 0,80 >= 0,75);
    · con 1 IGNOTO (titolo senza keyword ne' fatto) i restanti 4 devono essere TUTTI veri (4/4);
    · con 2 IGNOTI la riga non ha abbastanza evidenza: non si nomina (RIGA_TESTA_IGNOTI_MAX = 1);
    · righe CORTE (< `RIGA_TESTA_MIN` titoli, test e fixture): tutti i valutabili devono confermare.

    Gli IGNOTI non entrano ne' a favore ne' contro (predicato ternario del ticket 20): non sono
    negazioni, sono assenze. La regola e' UNICA e non sa da dove vengono i due numeri: dal canale
    KEYWORD (`_conferme_testa` in `interessi.py`, `keyword_del_nome`) o dal canale STRUTTURALE del
    ticket 21 (`conferme_strutturali`, regista/studio).
    """
    if valutabili <= 0:
        return False
    if int(ignoti) > int(getattr(_P, "RIGA_TESTA_IGNOTI_MAX", 1)):
        return False
    return int(conferme) >= min(int(RIGA_TESTA_MIN), int(valutabili))


# ==============================================================================
# IL PREDICATO LETTERALE DEL NOME (ticket 24)
# ==============================================================================
# PERCHE' ESISTE. Fino al giro 4 la guardia contava le conferme in QUATTRO modi diversi a seconda
# della riga (la maschera del tema, il fatto strutturale, il canale della ripescata, il campo mai
# ricalcolato dopo la fusione) mentre l'audit del ticket 20 le contava in un modo solo: dal TESTO
# del nome. Sul dump del giro 4 il disaccordo era di **72 righe su 491**: la stessa riga dichiarava
# `conferme=4` e ne mostrava 1. Qui il predicato e' UNO, e' quello del testo, e lo usano in tre:
#   · la guardia sulla testa (`interessi._conferme_testa`),
#   · il campo `conferme` del dump, ricalcolato DOPO la nomina sul nome che si serve,
#   · l'audit (`.scratch/tema-prima/audit.py`), che non ha piu' una seconda implementazione.
#
# LA REGOLA, parte per parte (`Anime · Dark fantasy` = due parti):
#   · etichetta di mappa: le keyword che danno quell'etichetta (`ETICHETTE_KW`). Due keyword con lo
#     stesso testo (`romance`/`romantic` -> «Romantico») sono lo stesso predicato;
#   · voce di tassonomia: le sue `keywords` + la `firma` (cio' che la voce dichiara di saper
#     riconoscere), piu' il FATTO STRUTTURALE del ticket 21 (regista/studio, id TMDB).
#     NON la sola `firma`: la firma dice quale keyword e' DISCRIMINANTE per la nomina, non tutto
#     cio' che la voce afferma. Misurato sul dump del giro 4: con la firma sola cambiano 5 righe su
#     491, e 2 scendono sotto 3/5 («Documentari sportivi» 5 -> 2), cioe' la guardia direbbe 91,7%
#     dove l'audit dice 92,1% — la seconda implementazione che il ticket vieta, con un numero in
#     meno. La `firma` resta un requisito della GARA (`valuta_cluster`), non del conteggio;
#   · un nome composto e' vero quanto la sua parte piu' debole (`min`): e' la regola del ticket 20;
#   · ternario: un titolo senza keyword E senza fatto non e' un no, e' un'ASSENZA (`UNKNOWN`).

_NOME_SUFFISSI: tuple[str, ...] = (" (film)", " (serie)")


@dataclass(frozen=True)
class Qualificatore:
    """Un qualificatore STRUTTURALE esatto (ticket 26, punto 3): epoca o tono.

    E' un fatto misurabile su `ANNO` e sugli assi (`assi.py`), quindi verificabile al 100% dal
    cancello unico — mai una keyword di ambientazione (`1940s` mentiva su *Norimberga 2025*).
    """
    qual_id: str
    label: str
    asse: str                                   # "era" | "tono"
    anno_min: int | None = None
    anno_max: int | None = None
    tono_min: float | None = None
    tono_max: float | None = None


QUALIFICATORI: tuple[Qualificatore, ...] = (
    # TICKET 29, M3 — DECENNI ESATTI DI CALENDARIO (giro 7). Prima c'era `anni 2000` con
    # `anno_max=2014` (la consulenza lo chiama per nome: 5 titoli su 12 del 2010-2014 in una riga
    # chiamata «anni 2000»), e un solo qualificatore `anni '80-'90` che copriva VENTI anni. Per un
    # umano «anni 2000» significa 2000-2009: o il qualificatore e' esatto o mente, e il
    # qualificatore e' un FATTO misurabile su ANNO (verificato dal cancello unico e dall'audit
    # 12/12).
    Qualificatore("era_80", "anni '80", "era", anno_min=1980, anno_max=1989),
    Qualificatore("era_90", "anni '90", "era", anno_min=1990, anno_max=1999),
    Qualificatore("era_2000", "anni 2000", "era", anno_min=2000, anno_max=2009),
    Qualificatore("era_2010", "anni 2010", "era", anno_min=2010, anno_max=2019),
    Qualificatore("era_recenti", "recenti", "era", anno_min=2020, anno_max=2030),
    Qualificatore("tono_cupi", "cupi", "tono", tono_min=0.35),
    Qualificatore("tono_leggeri", "leggeri", "tono", tono_max=-0.25),
)
QUALIFICATORI_PER_LABEL: dict[str, Qualificatore] = {q.label: q for q in QUALIFICATORI}


def stato_qualificatore(qual: Qualificatore, anno: Any, tono: Any = None, *,
                        genere: Any = None, adulto: Any = None) -> int:
    """`1` = vero, `0` = falso, `-1` = ignoto (anno assente o tono non disponibile).

    TICKET 42 — REGOLA G2: la faccetta «leggeri» non e' solo un tono (`tono <= -0.25`): un horror
    o uno slasher ambientato a Natale puo' avere `tono` basso e restare un horror. Con `genere`
    (bitmask TMDB) e `adulto` la faccetta vieta SEMPRE horror, thriller, crime e l'adulto.
    """
    if qual.asse == "era":
        try:
            a = int(anno or 0)
        except (TypeError, ValueError):
            a = 0
        if a <= 0:
            return -1
        ok = True
        if qual.anno_min is not None:
            ok = ok and a >= int(qual.anno_min)
        if qual.anno_max is not None:
            ok = ok and a <= int(qual.anno_max)
        return 1 if ok else 0
    if tono is None:
        return -1
    try:
        t = float(tono)
    except (TypeError, ValueError):
        return -1
    if qual.label == "leggeri":
        if adulto is not None and bool(adulto):
            return 0
        if genere is not None:
            try:
                _g = int(genere)
            except (TypeError, ValueError):
                _g = 0
            if _g != 0 and (_g & genere_ids_a_mask(sorted(_G11_LEGGERI_G))) != 0:
                return 0
    ok = True
    if qual.tono_min is not None:
        ok = ok and t >= float(qual.tono_min)
    if qual.tono_max is not None:
        ok = ok and t <= float(qual.tono_max)
    return 1 if ok else 0



@dataclass(frozen=True)
class ConfermeNome:
    """Cosa dice la testa sul NOME mostrato — l'unico numero che guardia, dump e audit condividono.

    `conferme` / `valutabili` stanno nella forma di `confermato()`; `ignoti` sono i titoli che non
    parlano (senza keyword ne' fatto) e servono all'audit per dichiarare una riga non valutabile;
    `canale` dice se il numero viene da una keyword, da un fatto o da entrambi (diagnosi).
    """

    conferme: int
    valutabili: int
    ignoti: int
    canale: str

    def __iter__(self):            # compatto: `conf, val, _, _ = conferme_del_nome(...)`
        return iter((self.conferme, self.valutabili, self.ignoti, self.canale))

    def __getitem__(self, i: int):
        return (self.conferme, self.valutabili, self.ignoti, self.canale)[i]

    def __len__(self) -> int:
        return 4


@dataclass(frozen=True)
class _ProvaTesto:
    """Cosa afferma una PAROLA del nome, risolto sui metadati (mai sul tema della riga)."""

    kws: frozenset[str] = frozenset()
    direttori: frozenset[int] = frozenset()
    studi: frozenset[int] = frozenset()
    # il predicato a firma (ticket 31): clausole strutturali HARD valutate sul titolo
    req_genres_any: frozenset[int] = frozenset()
    req_genres_all: frozenset[int] = frozenset()
    forbid_genres: frozenset[int] = frozenset()
    forbid_keywords: frozenset[str] = frozenset()
    forbid_adulto: bool = False
    tono_max: float | None = None
    tono_min: float | None = None
    support: frozenset[str] = frozenset()
    min_support: int = 2
    anime: bool | None = None
    languages: frozenset[str] = frozenset()
    forbid_languages: frozenset[str] = frozenset()
    countries: frozenset[str] = frozenset()
    forbid_countries: frozenset[str] = frozenset()
    # TICKET 43: la clausola STRUTTURALE e' essa stessa la prova (Paese x Genere, Genere x Genere):
    # un titolo che soddisfa la struttura CONFERMA il nome, senza chiedere una keyword che quella
    # famiglia di concetti non ha per costruzione (`Nordic noir` e' un fatto di paese e genere).
    struttura_basta: bool = False
    # TICKET 42 (regola G1): il concetto e' FICTION? Se si', il predicato vieta in automatico
    # documentari/news/reality/talk e le keyword di stand-up, concerto, making-of. Un concetto che
    # dichiara il documentario (`req_genres_any` con 99, o «documentar*» nel nome) e' l'eccezione.
    fiction: bool = True

    @property
    def vuota(self) -> bool:
        # TICKET 43: un predicato che si regge sulla sola STRUTTURA (Paese x Genere) non e' vuoto.
        return not (self.kws or self.direttori or self.studi or self.struttura_basta)

    @property
    def ha_clausole(self) -> bool:
        return bool(
            self.anime is not None
            or self.languages or self.forbid_languages
            or self.countries or self.forbid_countries
            or self.req_genres_any or self.req_genres_all or self.forbid_genres
            or self.forbid_keywords or self.forbid_adulto
            or self.tono_max is not None or self.tono_min is not None
        )


# ==============================================================================
# TICKET 38/39 — chiave canonica, famiglia semantica, guardia animazione
# ==============================================================================
# `chiave_nome_canonica` normalizza il nome visibile per catturare le collisioni che l'utente
# percepisce come doppioni («Anime romantici» vs «Anime · Romantico», «Natale» vs «Natale · anni
# 2000»). `famiglia_semantica` raggruppa le etichette sorelle (natale/commedie natalizie,
# lgbt/gay/lesbian, ...). Il gate «un nome / una famiglia per profilo» (ticket 39) usa queste due.
_RE_FACCETTA_TEMP_NOME = re.compile(
    r"\s*[·]\s*(anni\b[^·]*|recenti|cupi|leggeri)\s*$", re.IGNORECASE,
)
_STOP_NOME_CANONICO = frozenset({
    "di", "da", "del", "della", "dei", "per", "con", "in", "e", "d", "il", "lo",
    "la", "i", "gli", "le", "un", "uno", "una", "the", "of", "a", "an", "anime",
})


def chiave_nome_canonica(nome: str) -> str:
    """Chiave canonica del nome: normalizza accenti, suffissi medium, faccette e plurali."""
    import re as _re
    import unicodedata as _ud
    nfkd = _ud.normalize("NFKD", str(nome or ""))
    s = "".join(c for c in nfkd if not _ud.combining(c)).lower().strip()
    for suff in (" (film)", " (serie)"):
        if s.endswith(suff):
            s = s[: -len(suff)]
    s = _RE_FACCETTA_TEMP_NOME.sub("", s)
    s = _re.sub(r"^anime\s*[·:]\s*", "", s)
    tokens = []
    for tok in _re.split(r"[^a-z0-9]+", s):
        if not tok or tok in _STOP_NOME_CANONICO:
            continue
        if len(tok) >= 6 and tok[-1] in "aeiou":
            tok = tok[:-1]
        tokens.append(tok)
    return " ".join(sorted(set(tokens))) if tokens else s


FAMIGLIE_SEMANTICHE_NOME: dict[str, str] = {
    "natale": "natale", "nataliz": "natale",
    "halloween": "halloween",
    "lgbt": "lgbtq", "gay": "lgbtq", "lesbic": "lgbtq", "queer": "lgbtq",
    "bisessual": "lgbtq", "transgender": "lgbtq", "boys love": "lgbtq",
    "superero": "supereroi", "marvel": "supereroi",
    "isekai": "isekai", "reincarnazion": "isekai",
    "romantic": "romantico",
    "shonen": "shonen", "shounen": "shonen",
    "seinen": "seinen", "shojo": "shojo", "shoujo": "shojo",
    "vampir": "vampiri", "zombie": "zombie", "zombi": "zombie",
    "post-apocalitt": "post_apoc", "apocaliss": "post_apoc",
    "medical": "medical", "ospedal": "medical",
    # TICKET 48 (G13-2) — LE FAMIGLIE CHE IL GATE ANTI-DOPPIONI NON VEDEVA (2 S + ~15 V):
    # «Erotico» vs «Erotismo» (P06 S), «Amore gay» vs «Cuori infranti» (P06 S), le etichette
    # LGBTQ sorelle (Storie lesbiche / Relazioni lesbiche / Girls' love / Storie LGBTQ+ / Coming
    # out / Boys' Love), Isekai / Mondo fantastico / Avventura · Mondo fantastico, Parodie e
    # spoof / Demenziale · Parodia, Dramma d'epoca / Dramma in costume.
    "erotic": "erotico", "erotism": "erotico", "sensual": "erotico",
    "cuori infranti": "lgbtq", "girls' love": "lgbtq", "girls love": "lgbtq",
    "relazioni lesb": "lgbtq", "storie lesb": "lgbtq", "adolescenti lgbt": "lgbtq",
    "coming out": "lgbtq", "amore gay": "lgbtq", "boys' love": "lgbtq",
    "mondo fantastico": "isekai",
    "parodi": "parodie", "demenzial": "parodie", "spoof": "parodie",
    "in costume": "epoca", "d'epoca": "epoca",
    "nazis": "guerra",
}


def famiglia_semantica(nome: str, concetto_padre: str = "") -> str:
    """La famiglia semantica chiusa di un nome (per il gate anti-doppioni del ticket 39).

    Si guarda PRIMA il nome visibile; il concetto padre serve solo come ripiego quando il nome
    non dice nulla di riconoscibile (es. un nome di fallback).
    """
    import re as _re
    import unicodedata as _ud

    def _norm(x: str) -> str:
        nfkd = _ud.normalize("NFKD", str(x or ""))
        return "".join(c for c in nfkd if not _ud.combining(c)).lower()

    for fonte in (_norm(nome), _norm(concetto_padre)):
        for chiave, fam in FAMIGLIE_SEMANTICHE_NOME.items():
            if chiave in fonte:
                return fam
    return chiave_nome_canonica(nome)


_KW_ANIMAZIONE: frozenset[str] = frozenset({
    "anime", "animation", "animated", "animated series", "3d animation",
    "hand drawn animation", "adult animation", "stop motion", "cartoon", "clay animation",
})


def _parte_ammette_animazione(parte: str) -> bool:
    """La parte del nome dichiara animazione/anime nel proprio predicato? (ticket 38.2)"""
    p = str(parte or "")
    pl = p.lower()
    if "anim" in pl or "anime" in pl:
        return True
    _c_str = _concetto_strutturale_per_nome(p)
    if _c_str is not None:
        if _c_str.anime is True:
            return True
        if 16 in {int(x) for x in (_c_str.req_genres_any or ())}:
            return True
    entry = _voci_per_nome().get(p)
    if entry is not None:
        if entry.anime is True:
            return True
        rg = set(int(x) for x in (entry.req_genres_any or ()))
        if rg == {16}:
            return True
        if (set(entry.keywords) | set(entry.firma or ())) & _KW_ANIMAZIONE:
            return True
        return False
    kws = _kws_di_mappa().get(p, frozenset())
    return bool(set(kws) & _KW_ANIMAZIONE)


_KWS_MAPPA_CACHE: dict[str, frozenset[str]] | None = None
_VOCI_PER_NOME_CACHE: dict[str, TaxonomyEntry] | None = None


def _kws_di_mappa() -> dict[str, frozenset[str]]:
    """`etichetta -> keyword che la producono`, letto dalla mappa curata (non dal tema)."""
    global _KWS_MAPPA_CACHE
    if _KWS_MAPPA_CACHE is None:
        acc: dict[str, set[str]] = {}
        for _kw, _et in ETICHETTE_KW.items():
            acc.setdefault(str(_et), set()).add(str(_kw))
        _KWS_MAPPA_CACHE = {k: frozenset(v) for k, v in acc.items()}
    return _KWS_MAPPA_CACHE


def _voci_per_nome() -> dict[str, TaxonomyEntry]:
    global _VOCI_PER_NOME_CACHE
    if _VOCI_PER_NOME_CACHE is None:
        _VOCI_PER_NOME_CACHE = {e.nome: e for e in TASSONOMIA_36}
    return _VOCI_PER_NOME_CACHE


def parti_del_nome(nome: str) -> list[str]:
    """Il nome come lo legge l'utente, spezzato: `Anime · Dark fantasy (film)` -> due parti."""
    n = str(nome or "").strip()
    for _suff in _NOME_SUFFISSI:
        if n.endswith(_suff):
            n = n[: -len(_suff)]
    sep = str(_P.NAMING_SEPARATORE)
    return [p.strip() for p in n.split(sep) if p.strip()]


_CONCETTI_STRUTT_CACHE: dict[str, Any] | None = None


def _concetto_strutturale_per_nome(nome: str) -> Any | None:
    """Il concetto di `X_struct` che porta QUEL nome (ticket 43), o `None`."""
    global _CONCETTI_STRUTT_CACHE
    if _CONCETTI_STRUTT_CACHE is None:
        try:
            from graph.strutturali import concetti_strutturali as _cs
            _CONCETTI_STRUTT_CACHE = {str(c.nome): c for c in _cs()}
        except Exception:
            _CONCETTI_STRUTT_CACHE = {}
    return _CONCETTI_STRUTT_CACHE.get(str(nome))


# ==============================================================================
# TICKET 51 (giro 14) / TICKET 52 (giro 15) — I SINONIMI DELLE KEYWORD DAL GRAFO GERARCHICO
# ==============================================================================
# L'ARTEFATTO e' `data/kw-sinonimi.json` (costruito da `upstream/kw-sinonimi.py`): per ogni
# keyword del nostro vocabolario i membri dello stesso micro-cluster L1 del grafo gerarchico
# (`src/data/hierarchical_graph.json`), filtrati sul vocabolario. QUI l'unico lettore e l'unica
# funzione di espansione: qualunque punto del motore che voglia i sinonimi chiama
# `espandi_sinonimi(kws)`, mai una copia della lettura o del ciclo.
# TICKET 52: i sinonimi valgono SOLO per i SEMI ORFANI (Stadio A/B/C, in `interessi.scaffali`).
# Il gate del nome (`prova_del_nome`/`conferme_del_nome`) resta ESATTO: la variante V2 del giro 14
# (gate che accetta un sinonimo) e' stata misurata e respinta (4.350 FALSE, rumore 50%) e non
# esiste piu' nel codice.
_SINONIMI_PATH = pathlib.Path(__file__).resolve().parent / "data" / "kw-sinonimi.json"
_SINONIMI_CACHE: tuple[tuple[int, int], dict[str, tuple[str, ...]]] | None = None
_SINONIMI_ATTIVI_CACHE: tuple[object, bool] | None = None


def sinonimi_attivi() -> bool:
    """L'interruttore unico dei sinonimi (`KW_SINONIMI_ATTIVO`, default spento).

    TICKET 52: acceso = i sinonimi valgono SOLO per i semi orfani (Stadio A/B/C); righe, nomi e
    gate restano esatti. E' anche la leva di rollback: spento = motore del giro 13b.
    """
    global _SINONIMI_ATTIVI_CACHE
    v = bool(getattr(_P, "KW_SINONIMI_ATTIVO", False))
    if _SINONIMI_ATTIVI_CACHE is not None and _SINONIMI_ATTIVI_CACHE[0] == v:
        return _SINONIMI_ATTIVI_CACHE[1]
    _SINONIMI_ATTIVI_CACHE = (v, v)
    return v


def carica_sinonimi() -> dict[str, tuple[str, ...]]:
    """`keyword -> sinonimi` dall'artefatto (cache di processo, chiave = stat del file)."""
    global _SINONIMI_CACHE
    p = _SINONIMI_PATH
    try:
        st = p.stat()
    except OSError:
        return {}
    chiave = (int(st.st_mtime_ns), int(st.st_size))
    if _SINONIMI_CACHE is not None and _SINONIMI_CACHE[0] == chiave:
        return _SINONIMI_CACHE[1]
    try:
        with open(p, encoding="utf-8") as f:
            d = json.load(f)
        m = {str(k): tuple(str(x) for x in v) for k, v in (d.get("sinonimi") or {}).items()}
    except Exception:
        m = {}
    _SINONIMI_CACHE = (chiave, m)
    return m


def espandi_sinonimi(kws: Iterable[str]) -> frozenset[str]:
    """LA FUNZIONE UNICA (ticket 51): l'insieme di keyword + i sinonimi di ciascuna.

    Flag spento o artefatto assente -> l'insieme di prima (identita' esatta). Non aggiunge mai
    niente all'indietro: chi non ha la keyword nel vocabolario resta com'e'. Ticket 52: si chiama
    solo per le keyword di un SEME ORFANO (Stadio A/B/C).
    """
    base = frozenset(str(k) for k in (kws or ()) if k)
    if not base or not sinonimi_attivi():
        return base
    m = carica_sinonimi()
    if not m:
        return base
    out = set(base)
    for k in base:
        s = m.get(k)
        if s:
            out.update(s)
    return frozenset(out)


def prova_del_nome(parte: str) -> _ProvaTesto | None:
    """Il predicato di una parte del nome, o `None` se quella parola non e' un'etichetta."""
    kws: set[str] = set(_kws_di_mappa().get(parte, ()))
    dirs: set[int] = set()
    studi: set[int] = set()
    trovata = bool(kws)
    entry = _voci_per_nome().get(parte)
    _c_str = _concetto_strutturale_per_nome(parte)
    req_any: tuple[int, ...] = ()
    req_all: tuple[int, ...] = ()
    forbid_g: tuple[int, ...] = ()
    forbid_kw: tuple[str, ...] = ()
    forbid_ad = False
    t_max: float | None = None
    t_min: float | None = None
    support: tuple[str, ...] = ()
    min_sup = 2
    anime_req: bool | None = None
    langs: set[str] = set()
    forbid_langs: set[str] = set()
    ctrys: set[str] = set()
    forbid_ctrys: set[str] = set()
    struttura_basta = False
    doc_cstr = False
    if entry is not None:
        trovata = True
        # TICKET 31 — la CLAUSOLA DI CO-OCCORRENZA: se la voce dichiara `support_keywords`, le sue
        # `keywords` non sono piu' prova diretta (lo sono solo la firma e la co-occorrenza di
        # >=2 support). Senza, *Cyberpunk* tornerebbe vero su *M3GAN* via `artificial intelligence`.
        if entry.support_keywords:
            kws |= set(entry.firma or ())
        else:
            kws |= set(entry.keywords) | set(entry.firma or ())
        dirs |= {int(x) for x in (entry.directors or ())}
        studi |= {int(x) for x in (entry.companies or ())}
        req_any = tuple(sorted(int(x) for x in (entry.req_genres_any or ())))
        req_all = tuple(sorted(int(x) for x in (entry.req_genres_all or ())))
        forbid_g = tuple(sorted(int(x) for x in (entry.forbid_genres or ())))
        forbid_kw = tuple(sorted(entry.forbid_keywords or ()))
        forbid_ad = bool(entry.forbid_adulto)
        t_max, t_min = entry.tono_max, entry.tono_min
        support = tuple(sorted(entry.support_keywords or ()))
        min_sup = int(entry.min_support_hits or 2)
        anime_req = entry.anime
        langs |= {str(x).strip().lower() for x in (entry.languages or ()) if x}
        forbid_langs |= {str(x).strip().lower() for x in (entry.excluded_languages or ()) if x}
        ctrys |= {str(x).strip().upper() for x in (entry.countries or ()) if x}
    if _c_str is not None:
        # TICKET 43 / 46 — IL CONCETTO STRUTTURALE DI `X_struct`: TUTTE le sue clausole devono
        # valere anche quando il nome coincide con un'etichetta di mappa o una voce tassonomica
        # (`Poliziesco britannico`, `Nordic noir`, `Western`, `Colpi e rapine`, `Medical drama`).
        trovata = True
        _kws_s = set(_c_str.req_keywords_any)
        kws |= _kws_s
        dirs |= {int(x) for x in _c_str.directors}
        studi |= {int(x) for x in _c_str.companies}
        req_any = tuple(sorted(set(req_any) | {int(x) for x in _c_str.req_genres_any}))
        req_all = tuple(sorted(set(req_all) | {int(x) for x in _c_str.req_genres_all}))
        forbid_g = tuple(sorted(set(forbid_g) | {int(x) for x in _c_str.forbid_genres}))
        forbid_kw = tuple(sorted(set(forbid_kw) | set(_c_str.forbid_keywords)))
        forbid_ad = bool(forbid_ad or _c_str.forbid_adulto)
        anime_req = _c_str.anime
        langs |= {str(x).strip().lower() for x in _c_str.languages if x}
        forbid_langs |= {str(x).strip().lower() for x in _c_str.forbid_languages if x}
        ctrys |= {str(x).strip().upper() for x in _c_str.countries if x}
        forbid_ctrys |= {str(x).strip().upper() for x in _c_str.forbid_countries if x}
        struttura_basta = not (_kws_s or _c_str.companies or _c_str.directors)
        doc_cstr = bool(_c_str.is_documentary)
    if not trovata:
        return None
    # TICKET 42 — LA CLAUSOLA CNF DELLA VOCE RECIDIVA (`clausole_g11`). Un nome che afferma
    # qualcosa ("Lupi mannari", "Zombie", "Distopia") ha la sua prova: se il patch la dichiara,
    # sostituisce le keyword del sacco invece di aggiungersi a loro.
    _patch = _PATCH_G11.get(parte)
    if _patch is not None:
        if _patch.kws is not None:
            kws = set(_patch.kws)
        forbid_g = tuple(sorted(set(int(x) for x in forbid_g) | set(int(x) for x in _patch.forbid_genres)))
        req_any = tuple(sorted(set(int(x) for x in req_any) | set(int(x) for x in _patch.req_genres_any)))
        req_all = tuple(sorted(set(int(x) for x in req_all) | set(int(x) for x in _patch.req_genres_all)))
        forbid_kw = tuple(sorted(set(forbid_kw) | set(_patch.forbid_keywords)))
        forbid_ad = bool(forbid_ad or _patch.forbid_adulto)
        if _patch.req_anime is not None:
            anime_req = bool(_patch.req_anime)
        if _patch.req_languages:
            langs |= {str(x).strip().lower() for x in _patch.req_languages if x}
    # G1: il concetto dichiara il documentario? Solo allora la fiction non si applica.
    _doc = doc_cstr or bool(entry is not None and _G11_GENERE_DOC in set(int(x) for x in req_any))
    _doc = _doc or _e_concept_documentario(parte)
    # TICKET 52 (giro 15): qui NON si espande niente. Il gate del nome e' esatto per costruzione:
    # la variante V2 del giro 14 (sinonimi nella firma, `KW_SINONIMI_GATE`) e' stata misurata e
    # respinta (4.350 FALSE, 3 violazioni indipendenti) e il suo uncino e' stato rimosso.
    return _ProvaTesto(
        frozenset(kws), frozenset(dirs), frozenset(studi),
        frozenset(req_any), frozenset(req_all), frozenset(forbid_g),
        frozenset(forbid_kw), forbid_ad, t_max, t_min,
        frozenset(support), min_sup,
        anime=anime_req,
        languages=frozenset(langs),
        forbid_languages=frozenset(forbid_langs),
        countries=frozenset(ctrys),
        forbid_countries=frozenset(forbid_ctrys),
        struttura_basta=bool(struttura_basta),
        fiction=(not _doc),
    )


def _norm_paesi(val: Any) -> frozenset[str]:
    if val is None:
        return frozenset()
    if isinstance(val, (set, frozenset, list, tuple)):
        return frozenset(str(x).strip().upper() for x in val if x and str(x).strip())
    s = str(val).strip().upper()
    return frozenset({s}) if s else frozenset()


def _struttura_del_titolo(
    pr: _ProvaTesto,
    *,
    kws_t: set[str],
    genere: int | None,
    adulto: bool | None,
    tono_t: float | None,
    anime_t: bool | None = None,
    lingua_t: str | None = None,
    paese_t: Any = None,
    lingua_nota: bool = False,
    paese_noto: bool = False,
) -> int:
    """Le clausole strutturali del predicato su UN titolo: `1` ok, `0` violata, `-1` ignota.

    Le clausole di genere si leggono sul bitmask (`GENRE_MASK`, ticket 31): un titolo senza generi
    (`0`) non parla, non e' una negazione. Senza il dato (`genere is None`, cioe' i chiamanti che
    non hanno il canone — test, script) le clausole di genere restano IGNOTE e il predicato si
    comporta come prima: nessuna regressione silenziosa.
    Lo stesso vale per `anime`, `languages`, `forbid_languages`, `countries`, `forbid_countries`:
    quando il metadato e' fornito dal chiamante, ogni clausola non soddisfatta e' `0` (violazione hard).
    """
    stato = 1
    if pr.fiction:
        # REGOLA G1 (ticket 42): su un concetto di FICTION il documentario (99), le news (10763),
        # il reality (10764) e il talk (10767) sono una VIOLAZIONE HARD, e cosi' stand-up comedy,
        # concerti, making-of. E' globale perche' la stessa eruzione e' uscita in sedici voci.
        if genere is not None and int(genere) != 0:
            _g1 = int(genere)
            _bits_g1 = sum(1 << _TMDB_BITS[i] for i in _G11_FICTION_G if i in _TMDB_BITS)
            if _g1 & _bits_g1:
                return 0
        if kws_t and (set(_G11_FICTION_KW) & set(kws_t)):
            return 0
    if pr.anime is not None:
        if anime_t is None:
            if (bool(pr.anime) and genere is not None and int(genere) != 0
                    and (int(genere) & (1 << _TMDB_BITS[16])) == 0):
                return 0
            stato = -1 if stato == 1 else stato
        elif bool(anime_t) != bool(pr.anime):
            return 0
    if pr.languages or pr.forbid_languages:
        if not lingua_nota:
            stato = -1 if stato == 1 else stato
        else:
            lg = str(lingua_t or "").strip().lower()
            if pr.languages and (not lg or lg not in pr.languages):
                return 0
            if pr.forbid_languages and lg and lg in pr.forbid_languages:
                return 0
    if pr.countries or pr.forbid_countries:
        if not paese_noto:
            stato = -1 if stato == 1 else stato
        else:
            ctry = _norm_paesi(paese_t)
            if pr.countries and not (ctry & pr.countries):
                return 0
            if pr.forbid_countries and (ctry & pr.forbid_countries):
                return 0
    if pr.req_genres_any or pr.req_genres_all or pr.forbid_genres:
        if genere is None:
            stato = -1 if stato == 1 else stato
        else:
            g = int(genere)
            if pr.req_genres_any:
                m_any = genere_ids_a_mask(pr.req_genres_any)
                if g == 0:
                    stato = -1 if stato == 1 else stato
                elif (g & m_any) == 0:
                    return 0
            if pr.req_genres_all and stato != -1:
                m_all = genere_ids_a_mask(pr.req_genres_all)
                if g == 0:
                    stato = -1 if stato == 1 else stato
                elif (g & m_all) != m_all:
                    return 0
            if pr.forbid_genres and g != 0 and (g & genere_ids_a_mask(pr.forbid_genres)) != 0:
                return 0
    if pr.forbid_keywords and (set(pr.forbid_keywords) & set(kws_t)):
        return 0
    if pr.forbid_adulto:
        if adulto is None:
            stato = -1 if stato == 1 else stato
        elif bool(adulto):
            return 0
    if pr.tono_max is not None or pr.tono_min is not None:
        if tono_t is None or tono_t != tono_t:
            stato = -1 if stato == 1 else stato
        else:
            if pr.tono_max is not None and float(tono_t) > float(pr.tono_max):
                return 0
            if pr.tono_min is not None and float(tono_t) < float(pr.tono_min):
                return 0
    return stato


def conferme_del_nome(
    nome: str,
    testa_kws: Sequence[Iterable[str]] | None = None,
    testa_dirs: Sequence[Any] | None = None,
    testa_comps: Sequence[Iterable[int]] | None = None,
    testa_anni: Sequence[Any] | None = None,
    testa_tono: Sequence[Any] | None = None,
    testa_generi: Sequence[Any] | None = None,
    testa_adulto: Sequence[Any] | None = None,
    *,
    ammetti_animazione: bool | None = None,
    testa_anime: Sequence[Any] | None = None,
    testa_lingue: Sequence[Any] | None = None,
    testa_paesi: Sequence[Any] | None = None,
) -> ConfermeNome:
    """(conferme, valutabili, ignoti, canale) del NOME sui primi `RIGA_TESTA_N` titoli serviti.

    `testa_kws` sono le keyword dei titoli della testa (una sequenza per titolo, gia' tagliata o
    tagliabile), `testa_dirs`/`testa_comps` il fatto strutturale (facoltativo: senza, il canale
    regista/studio e' spento e la funzione misura solo keyword — e' il caso dei test e degli
    script che non leggono il canone).

    La funzione non guarda il tema della riga, non guarda `sh.tema`, non guarda il nome
    provvisorio: prende un NOME e dei TITOLI. E' quello che rende la misura la stessa in tre
    posti diversi (guardia, dump, audit) senza una seconda implementazione.
    """
    parti = parti_del_nome(nome)
    n_testa = int(RIGA_TESTA_N)
    kws_seq = [list(k or ()) for k in (testa_kws or ())][:n_testa]
    dirs_seq = list(testa_dirs or ())[:n_testa]
    comps_seq = list(testa_comps or ())[:n_testa]
    gen_seq = list(testa_generi or ())[:n_testa]
    ani_seq = list(testa_anime or ())[:n_testa]
    lang_seq = list(testa_lingue or ())[:n_testa]
    ctry_seq = list(testa_paesi or ())[:n_testa]
    if not parti:
        return ConfermeNome(0, 0, 0, "nessun-nome")
    n_titoli = max(
        len(kws_seq), len(dirs_seq), len(comps_seq),
        len(gen_seq), len(ani_seq), len(lang_seq), len(ctry_seq),
    )
    if n_titoli == 0:
        return ConfermeNome(0, 0, 0, "nessun-titolo")
    per_parte: list[tuple[int, int, int, str]] = []       # (conferme, valutabili, ignoti, canale)
    for parte in parti:
        # IL QUALIFICATORE STRUTTURALE (ticket 26): «anni '90», «cupi» — un fatto su ANNO/tono,
        # non una keyword. Se manca l'anno (o il tono) il titolo e' IGNOTO, non un no.
        if parte in QUALIFICATORI_PER_LABEL:
            qual = QUALIFICATORI_PER_LABEL[parte]
            qc = qv = qi = 0
            for i in range(n_titoli):
                a_i = testa_anni[i] if (testa_anni is not None and i < len(testa_anni)) else 0
                t_i = testa_tono[i] if (testa_tono is not None and i < len(testa_tono)) else None
                g_i = None
                if testa_generi is not None and i < len(testa_generi):
                    try:
                        g_i = int(testa_generi[i]) if testa_generi[i] is not None else None
                    except (TypeError, ValueError):
                        g_i = None
                ad_i = None
                if testa_adulto is not None and i < len(testa_adulto):
                    ad_i = bool(testa_adulto[i])
                st = stato_qualificatore(qual, a_i, t_i, genere=g_i, adulto=ad_i)
                if st < 0:
                    qi += 1
                else:
                    qv += 1
                    if st == 1:
                        qc += 1
            per_parte.append((qc, qv, qi, "fatto" if qc else "nessuna"))
            continue
        pr = prova_del_nome(parte)
        if pr is None or pr.vuota:
            return ConfermeNome(0, 0, 0, "non-risolvibile")
        _amm_anim = True if (ammetti_animazione and pr.anime is not False) else _parte_ammette_animazione(parte)
        _anim_bit = 1 << _TMDB_BITS[16]
        conf = val = ign = 0
        canale_kw = canale_fatto = False
        for i in range(n_titoli):
            kws_t = set(kws_seq[i]) if i < len(kws_seq) else set()
            d = 0
            try:
                d = int(dirs_seq[i] or 0) if i < len(dirs_seq) else 0
            except (TypeError, ValueError):
                d = 0
            c = comps_seq[i] if i < len(comps_seq) else ()
            comps_t = {int(x) for x in c} if isinstance(c, (frozenset, set, tuple, list)) else set()
            # IL PREDICATO A FIRMA (ticket 31): le clausole strutturali HARD sul titolo.
            _gen = None
            if testa_generi is not None and i < len(testa_generi):
                _grez = testa_generi[i]
                if _grez is not None:
                    try:
                        _gen = int(_grez)
                    except (TypeError, ValueError):
                        _gen = None
            _ad = None
            if testa_adulto is not None and i < len(testa_adulto):
                _ad = bool(testa_adulto[i])
            _ton = None
            if testa_tono is not None and i < len(testa_tono):
                try:
                    _tt = float(testa_tono[i])
                    _ton = _tt if _tt == _tt else None
                except (TypeError, ValueError):
                    _ton = None
            _ani: bool | None = None
            if testa_anime is not None and i < len(testa_anime) and testa_anime[i] is not None:
                _ani = bool(testa_anime[i])
            _ling_nota = testa_lingue is not None and i < len(testa_lingue)
            _ling = str(testa_lingue[i] or "") if _ling_nota and testa_lingue[i] is not None else None
            _paese_noto = testa_paesi is not None and i < len(testa_paesi)
            _paese = testa_paesi[i] if _paese_noto else None
            # TICKET 42 (regola G1): il predicato si valuta SEMPRE, anche quando la voce non dichiara
            # clausole proprie — la clausola «niente documentari/stand-up sulla fiction» e' GLOBALE
            # e vive dentro `_struttura_del_titolo`. Senza `genere` (test, script) resta inerte.
            _st = _struttura_del_titolo(
                pr, kws_t=kws_t, genere=_gen, adulto=_ad, tono_t=_ton,
                anime_t=_ani, lingua_t=_ling, paese_t=_paese,
                lingua_nota=_ling_nota, paese_noto=_paese_noto,
            ) if (pr.ha_clausole or pr.fiction) else 1
            if _st == 0:
                # struttura violata: il titolo NON conferma il nome, e non e' ignoto
                val += 1
                continue
            # TICKET 38.2 — GUARDIA ANIMAZIONE / LIVE-ACTION: un titolo con genre 16 (Animation)
            # non conferma un concetto che non dichiara animazione o anime nel proprio predicato.
            if _gen is not None and not _amm_anim and (_gen & _anim_bit):
                val += 1
                continue
            ha_fatto = d > 0 or bool(comps_t)
            if not kws_t and not ha_fatto and not pr.struttura_basta:
                ign += 1                       # assenza, non negazione (ticket 20)
                continue
            _ha_support = bool(pr.support) and len(pr.support & kws_t) >= int(pr.min_support)
            _ev_kw = bool(pr.kws & kws_t) or _ha_support
            if (_st == 1) and (_ev_kw or pr.struttura_basta
                               or (pr.direttori and d in pr.direttori)
                               or (pr.studi and comps_t & pr.studi)):
                val += 1
                conf += 1
                if _ev_kw:
                    canale_kw = True
                elif pr.direttori and d in pr.direttori:
                    canale_fatto = True
                else:
                    canale_fatto = True
            elif _st == -1 and (_ev_kw
                                or (pr.direttori and d in pr.direttori)
                                or (pr.studi and comps_t & pr.studi)):
                # struttura IGNOTA = il dato manca (nessun genere TMDB su questo titolo, oppure
                # l'artefatto GENRE_MASK non c'e'): degradazione DICHIARATA — la clausola hard non
                # si puo' leggere, quindi vale l'evidenza di sempre (keyword/fatto) e la si conta.
                val += 1
                conf += 1
                if _ev_kw:
                    canale_kw = True
                else:
                    canale_fatto = True
            else:
                val += 1
        per_parte.append((conf, val, ign,
                          "mista" if (canale_kw and canale_fatto)
                          else "fatto" if canale_fatto
                          else "keyword" if canale_kw else "nessuna"))
    canonico = ["keyword", "fatto", "mista", "nessuna"]
    canale = max((p[3] for p in per_parte), key=lambda c: canonico.index(c))
    return ConfermeNome(
        min(p[0] for p in per_parte),
        min(p[1] for p in per_parte),
        max(p[2] for p in per_parte),
        canale,
    )


# ==============================================================================
# IL GATE DEL LIFT (ticket 22) — un tag incidentale non nomina una riga
# ==============================================================================
# PERCHE' ESISTE. Il lift di quartiere (`data/lift-etichette.json`, calcolato una volta da
# `upstream/lift-etichette.py`) dice se un tag e' DESCRITTIVO — chi guarda un titolo con quel tag ha
# vicini con lo stesso tag — o INCIDENTALE: `new york city` 1,05x, `1970s` 1,63x, `anime` 2,56x
# contro `neo-noir` 6,49x, `zombie` 14,85x, `isekai` 44,05x. Un nome fatto con un tag incidentale non
# e' falso, e' VUOTO: «Anni Quaranta» su *Norimberga 2025* e' vero e non dice niente.
#
# DOVE AGISCE: solo nel NAMING, mai nel clustering. La riga esiste lo stesso, cambia il nome (o non
# ne ha uno, e allora non si serve: la regola del giro 3). Un'etichetta sotto soglia viene rifiutata
# A FAVORE DEL TEMA SUCCESSIVO, non forzata.
#
# DUE SOGLIE, DICHIARATE IN `parametri.py`: `NAMING_LIFT_MIN` per le etichette di contenuto e
# `NAMING_LIFT_MIN_AMBIENTE` (3x) per le etichette di AMBIENTAZIONE — data o luogo, vedi
# `etichette_kw.ROLE_AMBIENTAZIONE`. Tre esenzioni, tutte dichiarate:
#   · i FORMATI (`Anime`, `Dal manga`): il loro lift basso non e' un errore, sono un prefisso (16);
#   · una voce provata da un FATTO (regista/studio): un fatto non e' un tag incidentale;
#   · un'etichetta che l'artefatto non conosce (o un artefatto assente): non si toglie un nome per
#     un dato che manca — si dichiara una volta e si va avanti con il naming di prima.
_LIFT_CACHE: dict[str, dict[str, Any]] | None = None
_LIFT_MANCANTE_DETTO = False


def lift_etichette() -> dict[str, dict[str, Any]]:
    """`nome -> {lift, prova, tipo}` dall'artefatto offline (una volta per processo)."""
    global _LIFT_CACHE, _LIFT_MANCANTE_DETTO
    if _LIFT_CACHE is not None:
        return _LIFT_CACHE
    p = pathlib.Path(__file__).resolve().parent / "data" / "lift-etichette.json"
    if not p.is_file():
        if not _LIFT_MANCANTE_DETTO:
            print("[tassonomia] artefatto lift mancante: data/lift-etichette.json — il gate del lift "
                  "e' SPENTO (rigenerare con services/graph/upstream/lift-etichette.py)", file=__import__("sys").stderr)
            _LIFT_MANCANTE_DETTO = True
        _LIFT_CACHE = {}
        return _LIFT_CACHE
    dati = json.loads(p.read_text(encoding="utf-8"))
    _LIFT_CACHE = dict(dati.get("nomi") or {})
    return _LIFT_CACHE


def reset_cache_lift() -> None:
    """Invalida la cache dell'artefatto del lift (test e `reset_singletons`)."""
    global _LIFT_CACHE, _LIFT_MANCANTE_DETTO
    _LIFT_CACHE = None
    _LIFT_MANCANTE_DETTO = False


# ==============================================================================
# TICKET 32 — IL `broad` NON ESCE NUDO, DA QUALUNQUE RAMO NASCA LA RIGA
# ==============================================================================
# PERCHE' ESISTE. Il 31,7% delle righe del banco e' VAGA: nomi-mush di una parola («Anime» in 5
# profili su 8, «Natale», «Romantico», «Spazio», «Halloween»). Il divieto di `broad` nudo del giro 7
# valeva SOLO per le righe nate da un concetto (`scaffali`, blocco «I CONCETTI DEL PROFILO») e non
# per quelle nate da `tema`, che sono la maggioranza: sul profilo vero usciva ancora «Anime».
#
# QUALE `broad`. La mappa `data/broad-specific.json` (ticket 28) dichiara `broad` su 114-222 concetti
# per strato, e misurata sul banco quella bandierina da sola bocciava 193 righe — comprese «Isekai»,
# «Nordic noir», «Mecha», «Gundam», che vaghi non sono (il segnale di dispersione e' rumoroso sui
# concetti piccoli). Il ticket chiede una cosa precisa: un concetto LARGO non puo' essere il nome da
# solo. Qui «largo» e' la bandierina `broad` **e** il punteggio continuo di specificita' dell'artefatto
# (`spec`) sotto `BROAD_SPEC_SOGLIA` (0,60): boccia «Anime» 0,00-0,45, «Romantico» 0,17-0,45, «Natale»
# 0,00-0,56, «Halloween» 0,00-0,60, «Spazio» 0,45-0,60 e salva «Isekai» 0,80, «Nordic noir»,
# «Gundam» — 72 righe sul banco del giro 7, tutte del tipo che i valutatori chiamano VAGO.
_BROAD_MAP_CACHE: dict[str, dict[str, Any]] | None = None
_BROAD_MANCANTE_DETTO = False


def broad_specific() -> dict[str, dict[str, Any]]:
    """`strato -> {keyword: {broad, spec, prevalenza, ...}}` dall'artefatto del ticket 28."""
    global _BROAD_MAP_CACHE, _BROAD_MANCANTE_DETTO
    if _BROAD_MAP_CACHE is not None:
        return _BROAD_MAP_CACHE
    p = pathlib.Path(__file__).resolve().parent / "data" / "broad-specific.json"
    if not p.is_file():
        if not _BROAD_MANCANTE_DETTO:
            print("[tassonomia] broad-specific.json assente: il divieto di `broad` nudo resta SPENTO "
                  "(si rigenera con services/graph/upstream/titlecoer-conflict-broad.py)",
                  file=__import__("sys").stderr)
            _BROAD_MANCANTE_DETTO = True
        _BROAD_MAP_CACHE = {}
        return _BROAD_MAP_CACHE
    try:
        dati = json.loads(p.read_text(encoding="utf-8"))
        _BROAD_MAP_CACHE = {str(st): dict(v.get("concetti") or {})
                            for st, v in (dati.get("strati") or {}).items()}
    except Exception as exc:                      # degradazione dichiarata
        print(f"[tassonomia] broad-specific.json illeggibile ({exc}): divieto di broad nudo spento",
              file=__import__("sys").stderr)
        _BROAD_MAP_CACHE = {}
    return _BROAD_MAP_CACHE


def reset_cache_broad() -> None:
    global _BROAD_MAP_CACHE, _BROAD_MANCANTE_DETTO
    _BROAD_MAP_CACHE = None
    _BROAD_MANCANTE_DETTO = False


def voce_larga_nuda(entry: "TaxonomyEntry", stratum: str | None) -> bool:
    """La VOCE di tassonomia e' un concetto largo che non puo' uscire nudo (ticket 39.3)?

    Stessa definizione di `largo_nudo` (broad + spec <= BROAD_SPEC_SOGLIA), applicata alle
    keyword/firma della voce e solo quando l'etichetta dell'artefatto e' proprio il suo nome.
    """
    if not bool(getattr(_P, "BROAD_NON_NUDO", True)):
        return False
    if not stratum:
        return False
    conc = broad_specific().get(str(stratum)) or {}
    if not conc:
        return False
    for kw in set(entry.keywords) | set(entry.firma or ()):
        info = conc.get(str(kw))
        if not info or not info.get("broad"):
            continue
        if str(info.get("label") or "").lower() != str(entry.nome or "").lower():
            continue
        spec = info.get("spec")
        try:
            if spec is None or float(spec) <= float(getattr(_P, "BROAD_SPEC_SOGLIA", 0.45)):
                return True
        except (TypeError, ValueError):
            return True
    return False


def largo_nudo(kw: str, stratum: str | None) -> bool:
    """Questo concetto e' LARGO in questo strato (e quindi non puo' essere il nome da solo)?"""
    if not bool(getattr(_P, "BROAD_NON_NUDO", True)):
        return False
    if not _righe_da_tema():
        return False
    if not stratum:
        return False
    voce = (broad_specific().get(str(stratum)) or {}).get(str(kw))
    if not voce or not voce.get("broad"):
        return False
    try:
        spec = voce.get("spec")
        if spec is None:
            return True
        # `<=`: la definizione di `spec_bassa` dell'artefatto e' `spec < broad_spec_thresh`
        # (0,45), ma il bordo 0,45 esatto (romance in movie_live/series_live) e' largo per il
        # dato del ticket 28 e per il test del giro 7: si include.
        return float(spec) <= float(getattr(_P, "BROAD_SPEC_SOGLIA", 0.45))
    except (TypeError, ValueError):
        return True


# LA SPECIALIZZAZIONE COSTRUTTIVA (ticket 32, punto 2): `Broad x Genere/Tono`.
# Invece di lasciar morire la riga quando il suo tema e' largo, il nome si specializza con una voce
# della tassonomia che quel tema lo contiene: «Anime» -> «Anime shōnen» / «Anime romantici»,
# «Natale» -> «Storie di Natale», «Romantico» -> «Commedia romantica», «Spazio» -> «Space opera»,
# «Lgbt» -> «Storie LGBTQ+», «Magia» -> «Magia e stregoneria». La coppia entra solo se:
#   · l'intersezione copre >= 2 semi (`SPEC_MIN_SEMI`) — il tema del cluster la dichiara;
#   · la testa la conferma >= `RIGA_TESTA_MIN` su `RIGA_TESTA_N` (lo stesso cancello di tutti);
#   · il nome non e' gia' usato da un'altra riga.
# Le voci sono della tabella curata: nessun nome nuovo inventato qui, nessuna regola nuova nel
# cancello — la stessa `conferme_del_nome` di sempre.
SPECIALIZZAZIONI_BROAD: dict[str, tuple[str, ...]] = {
    "anime": ("Anime d'azione", "Anime romantici", "Animazione per famiglie"),
    "3d animation": ("Animazione per famiglie", "Animazione per adulti"),
    "cartoon": ("Animazione per famiglie", "Animazione per adulti"),
    "animation": ("Animazione per famiglie", "Animazione per adulti"),
    "animated series": ("Animazione per adulti", "Sitcom animate"),
    "shounen": ("Anime d'azione",),
    "shoujo": ("Anime romantici",),
    "romance": ("Commedia romantica", "Anime romantici", "Commedia romantica asiatica"),
    "romantic": ("Commedia romantica",),
    "christmas": ("Storie di Natale",),
    "holiday": ("Storie di Natale",),
    "space": ("Space opera",),
    "magic": ("Magia e stregoneria",),
    "dystopia": ("Fantascienza post-apocalittica",),
    "time travel": ("Viaggi nel tempo",),
    "superhero": ("Supereroi",),
    "based on comic": ("Supereroi",),
    "marvel cinematic universe (mcu)": ("Supereroi",),
    "detective": ("Giallo investigativo",),
    "police procedural": ("Giallo investigativo",),
    "murder mystery": ("Giallo investigativo",),
    "serial killer": ("True crime",),
    "true crime": ("True crime",),
    "medical drama": ("Medical drama",),
    "hospital": ("Medical drama",),
    "lgbt": ("Storie LGBTQ+",),
    "gay romance": ("Storie LGBTQ+",),
    "male homosexuality": ("Storie LGBTQ+",),
    "lesbian": ("Storie LGBTQ+",),
    "queer": ("Storie LGBTQ+",),
    "cyberpunk": ("Cyberpunk",),
    "supernatural": ("Horror soprannaturale",),
    "ghost": ("Horror soprannaturale",),
    "vampire": ("Horror soprannaturale",),
    "slasher": ("Horror soprannaturale",),
    "martial arts": ("Anime d'azione", "Blockbuster d'azione"),
    "revenge": ("Blockbuster d'azione",),
    "sitcom": ("Sitcom",),
    "cooking": ("Cucina",),
    "chef": ("Cucina",),
    "wrestling": ("Wrestling",),
    "musical": ("Teatro e musical",),
    "alien": ("Fantascienza d'invasione",),
    "alien invasion": ("Fantascienza d'invasione",),
    "post-apocalyptic future": ("Fantascienza post-apocalittica",),
    "based on manga": ("Anime d'azione",),
    "school life": ("Anime romantici",),
    "slice of life": ("Anime romantici",),
    "period drama": ("Dramma d'epoca",),
    "costume drama": ("Dramma d'epoca",),
    "mafia": ("Mafia e gangster",),
    "gangster": ("Mafia e gangster",),
    "spy": ("Thriller di spionaggio",),
    "espionage": ("Thriller di spionaggio",),
    "psychological thriller": ("Thriller psicologico",),
    "satire": ("Commedia satirica",),
    "dark comedy": ("Commedia nera",),
    "mockumentary": ("True crime",),
    "documentary": ("Documentari naturalistici",),
    "teen drama": ("Dramma coreano",),
    "telenovela": ("Commedia romantica asiatica",),
    "soap opera": ("Commedia romantica asiatica",),
}


def specializzazione_broad(
    kw: str,
    stratum: str | None,
    *,
    testa_kws: Sequence[Iterable[str]] | None = None,
    testa_dirs: Sequence[Any] | None = None,
    testa_comps: Sequence[Iterable[int]] | None = None,
    testa_anni: Sequence[Any] | None = None,
    testa_tono: Sequence[Any] | None = None,
    testa_generi: Sequence[Any] | None = None,
    testa_adulto: Sequence[Any] | None = None,
    testa_anime: Sequence[Any] | None = None,
    testa_lingue: Sequence[Any] | None = None,
    testa_paesi: Sequence[Any] | None = None,
    semi_kws: Sequence[Iterable[str]] | None = None,
    nomi_gia_usati: Iterable[str] = (),
) -> tuple[str, TaxonomyEntry] | None:
    """La voce specializzata che la TESTA conferma per un tema largo, o `None`.

    `semi_kws` sono le keyword dei semi della riga: la specializzazione deve coprire almeno
    `SPEC_MIN_SEMI` semi (il tema del cluster la dichiara, non solo la testa).
    """
    from graph.etichette_kw import ETICHETTE_KW as _EK
    voci = _voci_per_nome()
    usati = set(str(x) for x in nomi_gia_usati)
    testa = [set(k or ()) for k in (testa_kws or ())][: int(RIGA_TESTA_N)]
    semi = [set(k or ()) for k in (semi_kws or ())]
    min_semi = int(getattr(_P, "SPEC_MIN_SEMI", 2))
    for nome_voce in SPECIALIZZAZIONI_BROAD.get(str(kw), ()):
        e = voci.get(nome_voce)
        if e is None or e.nome in usati:
            continue
        if voce_larga_nuda(e, stratum):
            continue
        if not nome_ammesso_dal_lift(e.nome, stratum=stratum, testa_kws=testa_kws):
            continue
        prova = set(e.keywords) | set(e.firma or ())
        if semi and prova:
            n_semi = sum(1 for s in semi if s & prova)
            if n_semi < min_semi:
                continue
        if testa:
            cn = conferme_del_nome(
                e.nome, testa, testa_dirs, testa_comps,
                testa_anni, testa_tono, testa_generi, testa_adulto,
                testa_anime=testa_anime, testa_lingue=testa_lingue, testa_paesi=testa_paesi,
            )
            if not confermato(int(cn.conferme), int(cn.valutabili), int(cn.ignoti)):
                continue
        return e.nome, e
    return None


def strato_di(medium: Any, anime_pct: Any) -> str:
    """Lo STRATO del lift (ticket 25): `(movie|series) x (anime|live)`.

    Il lift globale mescolava quattro popolazioni disgiunte: `magic` sta a 3,5x globale perche'
    unisce *Harry Potter* (film live), *Magi* (serie anime) e *Totoro* (film anime), che il grafo
    non collega fra loro. Dentro lo strato giusto sale; `1940s` resta basso in tutti e quattro.
    La soglia anime e' la stessa con cui `interessi._calcola_anime` decide `sh.anime`.
    """
    med = "series" if str(medium) in ("tv", "series") else "movie"
    try:
        a = float(anime_pct or 0.0)
    except (TypeError, ValueError):
        a = 0.0
    return f"{med}_{'anime' if a >= float(getattr(_P, "ANIME_SHELF_THRESHOLD", 0.80)) else 'live'}"


def strato_riga(
    medium: Any,
    head_rows: Sequence[int],
    anime_arr: Any,
    *,
    quota_anime: float | None = None,
) -> tuple[str, bool]:
    """LA DEFINIZIONE UNICA DI STRATO (ticket 43) — funzione PURA, una sola per codice e dump.

    PERCHE' ESISTE. Sul dump del giro 10 quattro righe (`Romantico`, `Ecchi`, `Psicologico`,
    `Vita quotidiana`) erano «broad nudi» per l'audit — che legge `sh.anime` — e non lo erano per
    il codice, che ricalcolava lo strato da `anime_pct` (una quota continua sui SEMI). Due
    definizioni della stessa parola: lo strato del codice usava i semi, il dump la testa.

    Qui la definizione e' UNA e sta sulla TESTA SERVIITA: `is_anime` e' vero se almeno
    `quota_anime` (default `FORMATO_PREFISSO_QUOTA` = 0.80) dei primi titoli serviti e' anime.
    Il chiamante scrive `sh.anime` con questo booleano e usa `chiave` per `largo_nudo`, il lift e
    il prefisso di formato: cosi' i tre non possono divergere per costruzione.

    Ritorna `(chiave_strato, is_anime)`: `chiave` in {'movie_anime','movie_live','series_anime',
    'series_live'} — lo stesso formato di `strato_di`.
    """
    med = "series" if str(medium) in ("series", "tv") else "movie"
    q = float(getattr(_P, "FORMATO_PREFISSO_QUOTA", 0.80) if quota_anime is None else quota_anime)
    rows = [int(r) for r in (head_rows or ()) if anime_arr is not None and 0 <= int(r) < len(anime_arr)]
    is_anime = bool(rows) and (float(np.mean([bool(anime_arr[r]) for r in rows])) >= q)
    return f"{med}_{'anime' if is_anime else 'live'}", is_anime


def lift_del_nome(nome: str, stratum: str | None = None) -> float | None:
    """Il lift di quartiere di un'etichetta o di una voce, `None` se non e' misurabile.

    Con `stratum` (ticket 25) si legge il lift di QUELO strato; il valore globale resta il
    fallback dichiarato (artefatto vecchio, o strato assente).
    """
    v = lift_etichette().get(str(nome))
    if v is None:
        return None
    if stratum:
        per = v.get("lift_strato") or {}
        if str(stratum) in per and per[str(stratum)] is not None:
            return float(per[str(stratum)])
    lift = v.get("lift")
    return None if lift is None else float(lift)


def prevalenza_del_nome(nome: str, stratum: str | None = None) -> float | None:
    """Quota dei titoli dello STRATO che portano il predicato del nome (ticket 25).

    Serve all'arricchimento locale: una riga che parla di `magia` in un mondo dove `magia` e'
    ovunque non dice niente (e' il test che tiene `magia` su una riga di anime fantasy e uccide
    i decenni). `None` quando il dato manca: non si toglie un nome per un dato che non c'e'.
    """
    v = lift_etichette().get(str(nome))
    if v is None or not stratum:
        return None
    per = v.get("prevalenza") or {}
    val = per.get(str(stratum))
    return None if val is None else float(val)


def soglia_lift_per(nome: str) -> float:
    """La soglia che vale per QUESTO nome: 3x piu' alta se e' una data o un luogo."""
    if str(nome) in ROLE_AMBIENTAZIONE:
        return float(getattr(_P, "NAMING_LIFT_MIN_AMBIENTE", 15.0))
    return float(getattr(_P, "NAMING_LIFT_MIN", 5.0))


def _righe_da_tema() -> bool:
    """L'interruttore del ticket 09, letto come lo legge `interessi.righe_da_tema`.

    Con `RIGHE_DA_TEMA=False` il naming torna quello di prima: la leva di rollback spegne veto e
    guardia **e il contratto del nome**, e il gate del lift fa parte del contratto (ticket 22).
    Spegnere la guardia ma lasciare il gate acceso non sarebbe un rollback: sarebbe una terza
    configurazione che non e' mai stata misurata.
    """
    legacy = getattr(_P, "CLUSTERING_PROVA_TEMA", None)
    if legacy is not None:
        return bool(legacy)
    return bool(getattr(_P, "RIGHE_DA_TEMA", True))


def lift_eff_del_nome(nome: str, stratum: str | None = None) -> float | None:
    """Il lift che il GATE usa: quello dello strato, con il globale come PAVIMENTO (ticket 25).

    MISURATO (banco del giro 5, 545 righe con nome): il solo lift dello strato, con la soglia
    invariata a 5,0, promuove **199 nomi su 323** — perche' dentro gli strati anime i temi sono
    condivisi dal 10-40% del catalogo (`magic` 14% delle serie anime, `dark fantasy` 2,5%) e il
    lift CONDIZIONATO scende a 1-4 anche per un tema vero (e' l'aritmetica: la base di confronto
    e' omogenea). Il globale come pavimento riporta i nomi a **312** senza riaprire niente:
    i decenni restano fuori in tutti e quattro gli strati (`1940s` 0,0-4,3; `1970s` 0,0-1,9;
    `New York` 0,0-1,5) e in globale (3,4 / 1,6 / 1,05).
    """
    l_strato = lift_del_nome(nome, stratum=stratum)
    l_glob = lift_del_nome(nome)
    if not bool(getattr(_P, "NAMING_LIFT_STRATO_MAX_GLOBALE", True)):
        return l_strato if l_strato is not None else l_glob
    vals = [x for x in (l_strato, l_glob) if x is not None]
    return max(vals) if vals else None


def nome_ammesso_dal_lift(
    nome: str,
    stratum: str | None = None,
    testa_kws: Sequence[Iterable[str]] | None = None,
) -> bool:
    """Questa parola puo' nominare una riga? (ticket 22, esteso dal ticket 25)

    Tre esenzioni dichiarate (invariate): il formato, una voce provata da un FATTO, un'etichetta
    che l'artefatto non conosce. Poi due condizioni:
      1. il lift dello STRATO con il globale come pavimento (`lift_eff_del_nome`) >= soglia del ruolo;
      2. ARRICCHIMENTO LOCALE: se `testa_kws` e' dato, la quota del tag nella testa e' almeno
         `NAMING_ARRICCHIMENTO_MIN` (3x) la prevalenza dello stesso tag nello strato.
    Senza `stratum` (test, chiamate senza catalogo) il punto 2 si salta: dichiarato.
    """
    nome = str(nome or "")
    if not nome:
        return False
    if not _righe_da_tema():
        return True           # leva di rollback (ticket 09): il naming e' quello di prima
    # il formato e' un prefisso, non un concorrente (ticket 16): il suo lift basso e' atteso
    et = _kws_di_mappa().get(nome)
    if et and set(et) <= ROLE_FORMATO:
        return True
    lift = lift_eff_del_nome(nome, stratum=stratum)
    if lift is None:
        return True           # fatto strutturale, o etichetta fuori artefatto: non si toglie niente
    if lift < soglia_lift_per(nome):
        return False
    if testa_kws is not None and stratum:
        prev = prevalenza_del_nome(nome, stratum)
        if prev is not None and prev > 0.0:
            prova = prova_del_nome(nome)
            testa = [set(k or ()) for k in list(testa_kws)[: int(RIGA_TESTA_N)]]
            if prova is not None and testa:
                hits = sum(1 for s in testa if prova.kws & s)
                if (hits / len(testa)) < float(_P.NAMING_ARRICCHIMENTO_MIN) * float(prev):
                    return False
    return True


def keyword_del_nome(
    tema: Sequence[tuple[str, int, int, float]],
    titoli_kws: Sequence[Iterable[str]] | None = None,
    stratum: str | None = None,
) -> tuple[str, ...]:
    """Le keyword che il NOME usera' davvero — la stessa scelta di `assegna_etichetta_cluster`.

    PERCHE' ESISTE (ticket 20, review 2B BL2). La guardia sulla testa contava i titoli che
    portavano UNA QUALUNQUE keyword del tema; il nome ne usa UNA (o due, nel composto). Sul dump
    del giro 2: 523 righe su 542 passavano con la definizione larga, 428 con la stretta — e il
    report dichiarava il primo numero come se fosse il secondo. Qui la scelta e' quella vera:
      · il formato non concorre (ticket 16): `anime` non e' il nome se c'e' un tema di contenuto;
      · IL LIFT DECIDE CHI PUO' NOMINARE (ticket 22): un'etichetta incidentale non entra in gara;
      · la prima per (semi che la portano, idf) e' il nome; la seconda entra nel composto solo se
        copre >= 2 semi, non e' «troppo vicina» e ci sta nei `NAMING_MAX_CHARS`.

    Ritorna la tupla delle keyword; vuota se il tema non ha etichette in mappa.
    """
    etichette = [
        (ETICHETTE_KW[str(kw)], int(cnt), float(idf), str(kw))
        for kw, cnt, _col, idf in tema
        if str(kw) in ETICHETTE_KW
        and nome_ammesso_dal_lift(str(ETICHETTE_KW[str(kw)]), stratum=stratum, testa_kws=titoli_kws)
    ]
    if not etichette:
        return ()
    contenuto = [e for e in etichette if e[3] not in ROLE_FORMATO]
    gara = contenuto or etichette
    gara.sort(key=lambda t: (-t[1], -t[2], t[0]))
    primo = gara[0]
    out = [primo[3]]
    _testa5 = [set(kws) for kws in (titoli_kws or ())][: int(RIGA_TESTA_N)]
    for cand in gara[1:]:
        if cand[0] == primo[0] or cand[1] < 2:
            continue
        if etichette_troppo_vicine(primo[0], cand[0]):
            continue
        if len(_composto(primo[0], cand[0])) > int(NAMING_MAX_CHARS):
            continue
        # stessa regola di `assegna_etichetta_cluster`: la seconda parte deve essere confermata
        if _testa5 and not confermato(sum(1 for s in _testa5 if cand[3] in s), len(_testa5)):
            continue
        out.append(cand[3])
        break
    return tuple(out)


def _nome_con_qual(base: str, qual_lab: str | None) -> str:
    """«Concetto · qualificatore» se ci sta nei `NAMING_MAX_CHARS` (ticket 26).

    TICKET 32 — MASSIMO DUE SLOT: un qualificatore NON si appende a un nome che e' gia' un
    composto (`A · B · leggeri` e' vietato). Il qualificatore resta dov'e' utile: su un concetto
    solo.
    """
    if not qual_lab:
        return base
    if str(_P.NAMING_SEPARATORE) in str(base or ""):
        return base
    c = f"{base}{str(_P.NAMING_SEPARATORE)}{qual_lab}"
    return c if len(c) <= int(NAMING_MAX_CHARS) else base


def assegna_etichetta_cluster(
    cluster_evidence: dict[str, Any],
    tassonomia: Iterable[TaxonomyEntry] | None = None,
    kw_idf: Mapping[str, float] | None = None,
    priors: Mapping[tuple[str, str], float] | None = None,
    nomi_gia_usati: set[str] | None = None,
    diag: dict[str, object] | None = None,
) -> tuple[str, str, float, TaxonomyEntry | None]:
    """Assegna l'etichetta al cluster: il nome E' il tema, non una congettura (ticket 04).

    L'ORDINE E' UNA PRIORITA', NON UNA CLASSIFICA (ticket 04 di `tema-prima`). Prima tre
    congetture a posteriori (saga, keyword, tassonomia) si confrontavano sullo stesso metro
    `(copertura, specificita', confidenza)`; adesso che il tema del cluster e' noto (ticket 02)
    il nome non e' piu' una congettura sul contenuto dei titoli: e' il tema, tradotto dalla
    mappa curata (`etichette_kw.ETICHETTE_KW`, ticket 01).

    1. **saga** resta prima e invariata: una collezione TMDB esatta e' piu' forte di ogni
       keyword, e non e' un'inferenza (`nomina_da_saga`).
    2. **tema**: se il cluster ha almeno un tema, il nome e' `ETICHETTE_KW[tema]`. Con piu' temi
       si sceglie per (numero di semi che lo portano, idf) e il composto `A · B` (`_composto`,
       ordine alfabetico) si forma solo se il secondo tema copre almeno 2 semi e il nome ci sta
       dentro `NAMING_MAX_CHARS`. La deduplica `nomi_gia_usati` resta: si scende al tema
       successivo invece di ripetere un nome.
    3. **arricchimento tassonomico**: una voce di `TASSONOMIA_36` che passa il suo test calibrato
       sui SEMI e la cui `keywords`/`firma` CONTIENE il tema puo' sostituire l'etichetta
       («Anime shonen» invece di «Shonen»). Se non contiene il tema non concorre: la tassonomia
       non nomina piu' da sola una riga senza tema.
    4. **fallback** `Perché hai visto X` / `Altri come X`: solo per le righe senza tema, che dal
       ticket 05 non vengono servite. In pratica restano le mini-righe.

    RITIRATA la Regola 1 (`nomina_da_keyword_stabile`) da questa funzione: era la congettura che
    il tema sostituisce. La funzione resta in `etichette_kw.py` perche' e' ancora usata dai test
    del naming e da `nomina_cluster_calibrato` per l'evidenza sui titoli.

    Returns:
        (nome_etichetta, nome_fonte, confidenza, matched_entry_or_None)
        dove `nome_fonte` è `'saga'`, `'tema'`, `'tassonomia'` oppure `'perche_hai_visto'`.
    """
    entries_list = list(TASSONOMIA_36 if tassonomia is None else tassonomia)
    repr_seeds = cluster_evidence.get("repr_seeds", [])
    solo_watchlist = bool(cluster_evidence.get("solo_watchlist", False))
    titoli_kws = cluster_evidence.get("titoli_kws")
    tema = tuple(cluster_evidence.get("tema") or ())
    # LO STRATO DELLA RIGA (ticket 25): il lift e l'arricchimento locale si misurano dentro
    # `(movie|series) x (anime|live)`, non sul canone intero.
    _strato = strato_di(cluster_evidence.get("medium"), cluster_evidence.get("anime_pct"))

    idf_map = kw_idf
    priors_map = priors
    if idf_map is None or priors_map is None:
        canon_idf, canon_priors = _ottieni_stats_canon(entries_list)
        if idf_map is None:
            idf_map = canon_idf
        if priors_map is None:
            priors_map = canon_priors

    usati = nomi_gia_usati or set()
    # La riga RIPESCATA (ticket 08) e' l'eccezione dichiarata: rientra per non lasciare un buco
    # nella home, e la si nomina col suo tema anche se la testa non lo conferma 3 su 5 — il numero
    # che la misura deve dire e' proprio quello (ticket 19: «puo' riammettere solo candidati con
    # nome valido con conferme minori», non righe senza nome).
    _rilassato = bool(cluster_evidence.get("ripescata"))

    # --- 1. LA SAGA (invariata, e prima di tutto) ---
    diag_saga: dict[str, object] = {}
    nome_saga, cov_saga = nomina_da_saga(
        cluster_evidence, nomi_gia_usati=nomi_gia_usati, diag=diag_saga
    )
    if nome_saga is not None:
        if diag is not None:
            diag.clear()
            diag.update({"regola": "saga", "copertura": round(float(cov_saga), 3)})
            diag.update({k: v for k, v in diag_saga.items() if v})
        return nome_saga, "saga", float(cov_saga), None

    # --- 2. IL TEMA ---
    # `tema` e' gia' ordinato per (quanti semi, idf): il primo elemento e' il tema della riga.
    # Si tengono solo le keyword che hanno un'etichetta in mappa: una riga senza tema in mappa
    # non ha nome (caso D del ticket 01, chiuso portando la mappa a copertura piena).
    # IL FORMATO NON CONCORRE (ticket 16): `anime`, `dal manga`, `dalle light novel`, `animazione
    # 3D` dicono COME e' fatto il titolo, non DI COSA parla, e sono veri su tutta la riga — con
    # idf 2,97 battevano sempre un tema di contenuto (idf 6,00). Restano in gara solo se la riga
    # non ha nessun tema di contenuto: allora il nome e' il formato, nudo (nessun «Anime · Anime»).
    etichette: list[tuple[str, int, float, str]] = [
        (ETICHETTE_KW[str(kw)], int(cnt), float(idf), str(kw))
        for kw, cnt, _col, idf in tema
        if str(kw) in ETICHETTE_KW
    ]
    # IL LIFT DECIDE CHI PUO' NOMINARE (ticket 22). Prima si sceglie il tema, poi si verifica: un
    # tag incidentale (`1970s` 1,63x, `london, england` 1,90x) non e' falso, e' VUOTO, e va rifiutato
    # A FAVORE DEL TEMA SUCCESSIVO — non forzato. Se nessuna etichetta passa, la riga cade sul fatto
    # strutturale o sul fallback (e allora non si serve).
    etichette = [e for e in etichette
                 if nome_ammesso_dal_lift(e[0], stratum=_strato, testa_kws=titoli_kws)]
    etichette.sort(key=lambda t: (-t[1], -t[2], t[0]))
    _testa_dirs = cluster_evidence.get("testa_dirs")
    _testa_comps = cluster_evidence.get("testa_comps")
    # TICKET 31/46: i generi TMDB, adulto, anime, lingua e paese della testa, per il predicato.
    _testa_generi = cluster_evidence.get("testa_generi")
    _testa_adulto = cluster_evidence.get("testa_adulto")
    _testa_anime = cluster_evidence.get("testa_anime")
    _testa_lingue = cluster_evidence.get("testa_lingue")
    _testa_paesi = cluster_evidence.get("testa_paesi")
    # --- 1-bis. IL CONCETTO STRUTTURALE DI `X_struct` (ticket 43, G11-2) ---------------------
    # Una riga nata da un blueprint strutturale (Paese x Genere, Genere x Genere, Genere x
    # Core-KW) ha il suo concetto in `X_struct`, e il suo NOME e' il nome del concetto. La
    # verifica e' quella di tutti: il predicato del concetto (che vive in `prova_del_nome`)
    # contato sulla testa. Il gate del lift non si applica: una struttura verificata non e' un
    # tag incidentale (stessa esenzione delle voci provate da un fatto, ticket 21).
    _cs_lab = cluster_evidence.get("concetto_struct")
    if _cs_lab and bool(getattr(_P, "STRUTT_CONCEPT_NAMING", True)):
        _nome_cs = str(_cs_lab)
        if _nome_cs not in usati:
            _cn_cs = conferme_del_nome(
                _nome_cs, [set(k or ()) for k in (titoli_kws or ())][: int(RIGA_TESTA_N)],
                _testa_dirs, _testa_comps, testa_generi=_testa_generi,
                testa_adulto=_testa_adulto,
                ammetti_animazione=(float(cluster_evidence.get("anime_pct", 0.0)) >= 0.5 or None),
                testa_anime=_testa_anime, testa_lingue=_testa_lingue, testa_paesi=_testa_paesi,
            )
            if _rilassato or confermato(int(_cn_cs.conferme), int(_cn_cs.valutabili),
                                        int(_cn_cs.ignoti)):
                if diag is not None:
                    diag.clear()
                    diag.update({"regola": "struct", "concetto": _nome_cs,
                                 "conferme": int(_cn_cs.conferme),
                                 "valutabili": int(_cn_cs.valutabili)})
                _entry_cs = next((e for e in entries_list if e.nome == _nome_cs), None)
                return (_nome_cs, "tassonomia",
                        round(min(1.0, float(_cn_cs.conferme) / max(int(_cn_cs.valutabili), 1)), 3),
                        _entry_cs)
    # --- TICKET 32: IL `broad` NON ESCE NUDO, E SI SPECIALIZZA --------------------------------
    # Il divieto vale per TUTTI i rami (qui il ramo `tema`): un concetto largo non puo' essere il
    # nome da solo. Prima si prova la SPECIALIZZAZIONE COSTRUTTIVA (`Broad x Genere/Tono`): una voce
    # della tassonomia che il tema lo contiene e che la testa conferma. Se nessuna regge, il tema
    # largo si scarta e si scende al successivo (o al fatto strutturale, o alla riga che non esce).
    if etichette and largo_nudo(etichette[0][3], _strato):
        _semis_kws = cluster_evidence.get("member_kws")
        _spec = specializzazione_broad(
            etichette[0][3], _strato,
            testa_kws=titoli_kws, testa_dirs=_testa_dirs, testa_comps=_testa_comps,
            testa_anni=cluster_evidence.get("testa_anni"),
            testa_tono=cluster_evidence.get("testa_tono"),
            testa_generi=_testa_generi, testa_adulto=_testa_adulto,
            testa_anime=_testa_anime, testa_lingue=_testa_lingue, testa_paesi=_testa_paesi,
            semi_kws=_semis_kws, nomi_gia_usati=usati,
        )
        if _spec is not None:
            _nome_spec, _entry_spec = _spec
            if diag is not None:
                diag.clear()
                diag.update({"regola": "specializzazione", "tema": etichette[0][3],
                             "etichetta": _nome_spec, "broad": True})
            return (str(_nome_spec), "tassonomia",
                    round(min(1.0, float(etichette[0][1]) / max(int(cluster_evidence.get("size", 1)), 1)), 3),
                    _entry_spec)

    # IL NOME SI SCEGLIE FRA QUELLI CHE LA TESTA CONFERMA (ticket 20). La deduplica puo' far
    # scendere al tema successivo: senza questo filtro il nome finale poteva essere una keyword che
    # nessuno dei primi cinque titoli porta (la guardia aveva verificato la PRIMA, non quella). Se
    # nessuna etichetta e' confermata la riga non ha nome: il chiamante la scarta (o la ripesca).
    _voci_strutt = {e.nome: e for e in voci_con_struttura(entries_list)}
    if etichette and titoli_kws:
        _testa_conf = [set(kws) for kws in list(titoli_kws)[: int(RIGA_TESTA_N)]]
        # IL CONTRATTO VALE QUANDO L'INTERRUTTORE E' ACCESO. Con `RIGHE_DA_TEMA=False` la guardia
        # sulla testa e' spenta (e' la leva di rollback del ticket 09): spegnere ANCHE il diritto al
        # nome vorrebbe dire servire un profilo di sole mini-righe. La degradazione resta quella
        # dichiarata: si serve quello che le regole sanno dire.
        # La riga RIPESCATA (ticket 08) e' l'eccezione dichiarata: rientra per non lasciare un buco
        # nella home, e la si nomina col suo tema anche se la testa non lo conferma 3 su 5 — il
        # numero che la misura deve dire e' proprio quello (ticket 19: «puo' riammettere solo
        # candidati con nome valido con conferme minori», non righe senza nome).
        if bool(getattr(_P, "RIGHE_DA_TEMA", True)) and not _rilassato:
            # UN'ETICHETTA CHE E' ANCHE UNA VOCE STRUTTURALE (ticket 21) ha DUE modi di essere
            # confermata: la keyword, oppure il fatto (regista/studio). Si prende il migliore dei
            # due — un film Ghibli senza `hand drawn animation` conferma lo stesso
            # «Animazione d'autore», perche' il regista e' la prova che il tag non ha.
            # LA CONFERMA SI MISURA SUL NOME (ticket 24) e con il cancello a 4/5 (ticket 25):
            # `conferme_del_nome` e' l'unica autorita' — keyword O fatto, ignoti dichiarati.
            _confermate = []
            for e in etichette:
                _cn_e = conferme_del_nome(str(e[0]), _testa_conf, _testa_dirs, _testa_comps,
                                          testa_generi=_testa_generi, testa_adulto=_testa_adulto,
                                          ammetti_animazione=(
                                              float(cluster_evidence.get("anime_pct", 0.0)) >= 0.5 or None),
                                          testa_anime=_testa_anime, testa_lingue=_testa_lingue,
                                          testa_paesi=_testa_paesi)
                if confermato(int(_cn_e.conferme), int(_cn_e.valutabili), int(_cn_e.ignoti)):
                    _confermate.append(e)
            if _confermate:
                etichette = _confermate
            else:
                # Nessuna etichetta confermata: il fatto puo' ancora dare un nome alla riga
                # (ticket 21), e lo decide `voce_strutturale` qui sotto. Solo se nemmeno il
                # fatto c'e' la riga resta senza nome.
                _entry_gia, _nc_gia, _nv_gia = voce_strutturale(
                    cluster_evidence, entries_list, nomi_gia_usati=nomi_gia_usati,
                )
                if _entry_gia is None:
                    if diag is not None:
                        diag.clear()
                        diag["regola"] = "fallback"
                        diag["motivo"] = "nessuna etichetta confermata in testa"
                    return _format_fallback(repr_seeds, solo_watchlist), "perche_hai_visto", 0.0, None
                if diag is not None:
                    diag.clear()
                    diag.update({"regola": "struttura", "voce": _entry_gia.nome,
                                 "conferme": int(_nc_gia), "valutabili": int(_nv_gia)})
                return _entry_gia.nome, "tassonomia", (
                    round(min(1.0, float(_nc_gia) / max(int(_nv_gia), 1)), 3)), _entry_gia
    # IL FORMATO NON CONCORRE (ticket 16): a parita' di conferme, se la riga ha un tema di
    # CONTENUTO confermato quello vince; il formato resta solo quando di contenuto non ce n'e'
    # (allora il nome e' il formato, nudo: vedi `nome_con_prefisso_formato`).
    _contenuto = [e for e in etichette if e[3] not in ROLE_FORMATO]
    etichette = _contenuto or etichette
    # --- 2-bis. LA PROVA STRUTTURALE (ticket 21) ------------------------------------------------
    # Il fatto vince sul SEGNO, non sul contenuto: se la riga ha un tema di contenuto confermato
    # il nome resta quello (non si sostituisce una cosa vera con un'altra cosa vera), ma se il
    # nome che resta e' solo un FORMATO (`Anime`, `Dal manga`) o non c'e' nessun nome, allora il
    # fatto prende il comando. E' il caso della riga dei film d'animazione: «Anime» era il formato
    # al posto del concetto, perche' il concetto non aveva una prova; ora ce l'ha.
    if not bool(getattr(_P, "RIGHE_DA_TEMA", True)):
        _entry_str = None
    elif etichette and any(e[3] not in ROLE_FORMATO for e in etichette):
        _entry_str = None                      # tema di contenuto confermato: il fatto non lo scavalca
    else:
        _entry_str, _n_str, _nv_str = voce_strutturale(
            cluster_evidence, entries_list, nomi_gia_usati=nomi_gia_usati,
        )
        if _entry_str is not None:
            if diag is not None:
                diag.clear()
                diag.update({"regola": "struttura", "voce": _entry_str.nome,
                             "conferme": int(_n_str), "valutabili": int(_nv_str)})
            # la confidenza e' la quota di testa che il FATTO copre (5/5 -> 1.0, 3/5 -> 0.6): un
            # fatto verificato su 3 titoli su 5 non e' piu' sicuro di una keyword su 5 su 5.
            return _entry_str.nome, "tassonomia", (
                round(min(1.0, float(_n_str) / max(int(_nv_str), 1)), 3)), _entry_str
    if etichette:
        primo = None
        nome_tema = None
        # TICKET 32 — IL `broad` NON ESCE NUDO. Un concetto largo puo' stare in un nome a DUE
        # slot (composto `A · B`, o faccetta `A · anni 2010` con un qualificatore strutturale), ma
        # NON da solo: «Anime», «Natale», «Romantico», «Halloween» da soli sono i nomi VAGHI che i
        # valutatori bocciano. Qui si sceglie il primo candidato che, dopo composizione e
        # qualificatore, NON resta un nome largo nudo. Se nessun candidato lo e' la riga scende al
        # fatto strutturale o all'astensione (piu' giu').
        _qual_lab = cluster_evidence.get("qualificatore")

        def _nome_per(cand: tuple[str, int, float, str], tutti: list) -> str:
            """Il nome che QUESTO candidato produrrebbe: composto confermato + qualificatore."""
            _n = str(cand[0])
            _sec = next(
                (c for c in tutti
                 if c[0] != _n and c[1] >= 2 and c[0] not in usati
                 and not etichette_troppo_vicine(_n, c[0])),
                None,
            )
            # IL COMPOSTO E' UN CONTRATTO, NON UN ABBELLIMENTO (ticket 20/19): la seconda parte
            # entra solo se la sua keyword sta in >= `RIGA_TESTA_MIN` dei primi `RIGA_TESTA_N`.
            if _sec is not None and titoli_kws and not _rilassato:
                _testa5 = [set(kws) for kws in list(titoli_kws)[: int(RIGA_TESTA_N)]]
                if not confermato(sum(1 for s in _testa5 if _sec[3] in s), len(_testa5)):
                    _sec = None
            if _sec is not None:
                _comp = _composto(_n, _sec[0])
                if _comp not in usati and len(_comp) <= int(NAMING_MAX_CHARS):
                    _n = _comp
            # IL QUALIFICATORE STRUTTURALE (ticket 26, punto 3): «Magia · anni '90», «Dark
            # fantasy · cupi». E' un FATTO (anno, tono), non una keyword.
            if _qual_lab:
                _c_q = _nome_con_qual(_n, _qual_lab)
                if _c_q not in usati:
                    _n = _c_q
            return _n

        for cand in etichette:
            if cand[0] in usati:
                continue
            _nome_cand = _nome_per(cand, etichette)
            # TICKET 32: largo e NUDO (una sola parte) -> non puo' essere il nome. Si prova il
            # candidato successivo; se nessuno regge, la riga scende al fatto o non esce.
            if largo_nudo(cand[3], _strato) and len(parti_del_nome(_nome_cand)) < 2:
                if diag is not None:
                    diag["broad_scartati"] = int(diag.get("broad_scartati") or 0) + 1
                continue
            primo, nome_tema = cand, _nome_cand
            break
        # TICKET 32 — SE IL TEMA LARGO E' STATO SCARTATO (broad nudo), la riga NON cade subito:
        # prima si prova l'ARRICCHIMENTO TASSONOMICO con quel tema — una voce che lo CONTIENE e che
        # il nome lo verifica (`period drama` -> «Dramma d'epoca», `christmas` -> «Storie di
        # Natale», `cyberpunk` -> «Cyberpunk», `sitcom` -> «Sitcom animate»). Senza questo ramo il
        # divieto del broad costava 22 righe su 6 profili (il 24%): il nome piu' stretto esisteva
        # gia', era solo irraggiungibile perche' l'arricchimento stava dentro `nome_tema is not None`.
        _base_arric = (next((c for c in etichette if c[0] not in usati), None)
                       if nome_tema is None else None)
        if nome_tema is not None or _base_arric is not None:
            if nome_tema is not None:
                conf_tema = round(min(1.0, primo[1] / max(int(cluster_evidence.get("size", 1)), 1)), 3)
                kw_tema = primo[3]
            else:
                primo = _base_arric
                conf_tema = round(min(1.0, primo[1] / max(int(cluster_evidence.get("size", 1)), 1)), 3)
                kw_tema = primo[3]

            # --- 3. ARRICCHIMENTO TASSONOMICO ---
            # La voce deve passare il test calibrato E la sua firma/keyword deve contenere il tema:
            # cosi' «Shonen» diventa «Anime shonen» (la voce ha `shounen` fra le keyword) e
            # «Sitcom» diventa «Sitcom animate» solo se la voce lo dichiara davvero.
            entry_scelta: TaxonomyEntry | None = None
            conf_scelta = conf_tema
            if int(cluster_evidence.get("size", 0)) >= int(TASSONOMIA_MIN_MEMBRI) or len(titoli_kws or ()) >= int(TASSONOMIA_MIN_MEMBRI):
                entry, conf_tax, _p = nomina_cluster_calibrato(
                    cluster_evidence,
                    entries_list,
                    priors=priors_map,
                    kw_idf=idf_map,
                    nomi_gia_usati=nomi_gia_usati,
                    titoli_kws=titoli_kws,
                )
                if entry is not None:
                    firma = set(entry.keywords) | set(entry.firma or ())
                    if (kw_tema in firma and entry.nome not in usati
                            and nome_ammesso_dal_lift(entry.nome, stratum=_strato,
                                                      testa_kws=titoli_kws)):
                        entry_scelta = entry
                        conf_scelta = max(conf_tema, float(conf_tax))
            if diag is not None:
                diag.clear()
                diag.update({
                    "regola": "tema",
                    "tema": kw_tema,
                    "etichetta": nome_tema,
                    "copertura": round(conf_tema, 3),
                    "temi": [[k, c, round(i, 2)] for k, c, _col, i in tema[:5]],
                    "arricchimento": entry_scelta.nome if entry_scelta else None,
                })
            if entry_scelta is not None:
                # IL NOME ARRICCHITO SI VERIFICA SUL NOME, NON SUL TEMA (ticket 24). La voce
                # tassonomica dice una parola che il tema non dice («Sitcom» -> «Sitcom animate»), e
                # fino al giro 4 nessuno contava se QUELLA parola stesse in testa: la riga usciva
                # col nome arricchito e con il numero del tema. Qui il nome arricchito passa la
                # stessa verifica di tutti gli altri; se non la passa, la riga tiene il nome del
                # tema (gia' confermato) invece di uscire con un nome che non regge.
                if titoli_kws:
                    _cn_en = conferme_del_nome(
                        entry_scelta.nome,
                        [set(k) for k in titoli_kws][: int(RIGA_TESTA_N)],
                        _testa_dirs,
                        _testa_comps,
                        testa_generi=_testa_generi,
                        testa_adulto=_testa_adulto,
                        ammetti_animazione=(
                            float(cluster_evidence.get("anime_pct", 0.0)) >= 0.5 or None),
                        testa_anime=_testa_anime,
                        testa_lingue=_testa_lingue,
                        testa_paesi=_testa_paesi,
                    )
                    if confermato(int(_cn_en.conferme), int(_cn_en.valutabili), int(_cn_en.ignoti)):
                        return _nome_con_qual(entry_scelta.nome, _qual_lab), "tassonomia", float(conf_scelta), entry_scelta
                else:
                    # senza titoli serviti non c'e' niente da verificare: vale l'evidenza dei semi
                    # (il test calibrato della voce). E' il caso dei test e delle chiamate senza
                    # catalogo, non quello di produzione.
                    return _nome_con_qual(entry_scelta.nome, _qual_lab), "tassonomia", float(conf_scelta), entry_scelta
            if nome_tema is None:
                # il tema largo non puo' uscire nudo e nessuna voce lo arricchisce: la riga cade
                # al fatto strutturale o all'astensione (piu' giu').
                if diag is not None:
                    diag.clear()
                    diag["regola"] = "fallback"
                    diag["motivo"] = "tema-broad-nudo-senza-arricchimento"
                return _format_fallback(repr_seeds, solo_watchlist), "perche_hai_visto", 0.0, None
            return nome_tema, "tema", float(conf_tema), None

    # --- 4. IL FALLBACK (righe senza tema: dal ticket 05 non vengono servite) ---
    if diag is not None:
        diag.clear()
        diag["regola"] = "fallback"
        diag["tema"] = None
        diag.update({k: v for k, v in diag_saga.items() if v})
    return _format_fallback(repr_seeds, solo_watchlist), "perche_hai_visto", 0.0, None
