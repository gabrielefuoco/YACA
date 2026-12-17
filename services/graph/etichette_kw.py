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

from collections import Counter
from typing import Iterable, Mapping, Sequence

from graph.parametri import (
    NAMING_SEPARATORE,
    NAMING_VICINE_MIN_LEN,
    NAMING_VICINE_PREFISSO,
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
# KEYWORD DI FORMATO (ticket 16): il formato e' un prefisso, non un concorrente
# ==============================================================================
# Una keyword di formato dice COME e' fatto un titolo, non DI COSA parla: e' vera su 5/5 dei
# titoli di qualunque riga anime (`anime` ha idf 2,97) e su questo canone batteva sempre il tema
# di contenuto (`dark fantasy`, idf 6,00, 2/5). Misurato sul banco: il 22,8% dei nomi conteneva
# una di queste parole, e sul profilo reale la riga dei seinen si chiamava «Anime shonen» mentre
# il suo tema era `dark fantasy`/`seinen`.
#
# Da qui in poi il formato NON partecipa alla gara dei nomi: se la riga ha un tema di contenuto,
# vince quello; il formato si riapplica a valle come PREFISSO condizionale
# (`Anime · <Tema>`, vedi `FORMATO_PREFISSO_QUOTA`) o resta nome nudo se di contenuto non ce n'e'.
ROLE_FORMATO: frozenset[str] = frozenset({
    # medium/fattura
    "anime",
    "3d animation",
    "donghua",
    "original video animation (ova)",
    "original net animation (ona)",
    "documentary",
    "mockumentary",
    "anthology",
    "concert film",
    "stand-up comedy",
    "telenovela",
    "soap opera",
    # origine editoriale: dice da dove viene, non di cosa parla
    "based on manga",
    "based on manhwa",
    "based on manhua",
    "based on light novel",
    "based on visual novel",
    "based on webcomic or webtoon",
    "based on web novel",
    "based on tv series",
    "based on comic",
    "based on children's book",
    "based on young adult novel",
})

# Etichette che dichiarano gia' l'origine anime/manga: il prefisso `Anime · ` sarebbe ridondante
# («Anime · Isekai», «Anime · Shōnen»). Ticket 16, punto 2.
ANIME_IMPLICITO: frozenset[str] = frozenset({
    "Isekai", "Mecha", "Shōnen", "Shōjo", "Seinen", "Josei", "Kodomo",
    "Ragazze magiche", "Bishōnen", "Yaoi", "Yuri", "Harem", "Harem inverso",
    "Super robot", "Real robot", "Mahjong", "Yōkai", "Kaijū", "Tokusatsu",
})

# ==============================================================================
# LE ETICHETTE DI AMBIENTAZIONE (ticket 22)
# ==============================================================================
# Una DATA o un LUOGO, non una storia: un decennio (`1970s`), una citta' (`new york city`), un paese
# (`ireland`), un'epoca (`victorian era`). Sono i tag su cui i giudici in cieco bocciano i nomi —
# «Anni Quaranta» con *Norimberga 2025*, «Madrid» con un film svedese — perche' sono i piu'
# INCIDENTALI: TMDB li assegna a un titolo per quando e' girato o ambientato, non per cosa racconta,
# e il loro lift di quartiere e' basso (`new york city` 1,05x, `1970s` 1,63x) tranne per i generi che
# ci vivono dentro (`ireland` 42x e' cinema irlandese, `joseon` 87x e' il sageuk).
#
# PERCHE' UNA LISTA SCRITTA E NON UNA SOGLIA DI LIFT: il lift di un'etichetta non puo' dire da solo
# se e' un luogo o un tema — `scozia` sta a 21x come `mystery` a 10x. Il RUOLO e' una scelta di
# curatela, e sta qui come `ROLE_FORMATO`; il lift e' la misura che dice se quel ruolo e' provato.
# Fuori da questa lista restano gli eventi (guerre, occupazioni) e i generi ambientati (`West`, 48x).
ROLE_AMBIENTAZIONE: frozenset[str] = frozenset({
    # decennio
    "Anni Trenta", "Anni Quaranta", "Anni Cinquanta", "Anni Sessanta",
    "Anni Settanta", "Anni Ottanta", "Anni Novanta",
    # citta'
    "New York", "Los Angeles", "Londra", "Parigi", "Madrid", "Washington", "Buenos Aires",
    # paese
    "Scozia", "Irlanda", "Inghilterra", "Giappone", "India", "Corea", "Cile",
    # epoca
    "Medioevo", "Età vittoriana", "Era Taishō", "Joseon", "Roma antica", "Cina antica",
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

    # ==========================================================================
    # TEMA DEL CLUSTER (ticket 01 di `tema-prima`): copertura piena delle keyword TMDB rare.
    # ==========================================================================
    # PERCHE' QUESTE VOCI. Dal ticket 04 il nome di una riga e' il TEMA condiviso dai suoi semi,
    # tradotto qui. Se il tema non ha una voce, la riga non ha nome e non esce: la mappa non e' piu'
    # un abbellimento, e' il vocabolario del prodotto. Le voci qui sotto coprono le keyword rare
    # (idf >= 5) che i 40 profili sintetici condividono fra i semi di una stessa riga, misurate con
    # `.scratch/tema-prima/01-copertura.py`: la copertura delle righe passa dal 28% all'85%. Il
    # residuo (15%) e' la coda di rumore: righe da 2 semi il cui unico tema e' un token
    # idiosincratico (`corn`, `mail`, `lying`, `madrid, spain`), che non vale la pena etichettare.
    # Leggere: `py -3 .scratch/tema-prima/01-copertura.py --dump`.
    #
    # COSA RESTA FUORI, e perche'. Non entrano le keyword che non descrivono un contenuto:
    # `adoring`, `admiring`, `hilarious`, `dramatic`, `heartfelt`, `angst`, `love`, `friendship`,
    # `murder`, `aftercreditsstinger`, `duringcreditsstinger`, `compilation`, `sequel`, `remake`,
    # `based on comic` da sola, e in generale tutto `STRUCTURAL_KEYWORDS`. Una riga che potrebbe
    # chiamarsi solo cosi' preferisce NON uscire: e' la regola del ticket 05.
    # Le keyword di formato (`sitcom`, `documentary`, ...) entrano, e il ticket 05 le obbliga a
    # portare una `firma` tassonomica: le voci di formato sono verificabili sui titoli.

    # --- Anime & manga (il gruppo piu' grande del banco: 20 profili su 40 sono anime) ---
    "based on manga": "Dal manga",
    "based on manhwa": "Dal manhwa",
    "based on manhua": "Dal manhua",
    "based on light novel": "Dalle light novel",
    "based on visual novel": "Dalla visual novel",
    "based on webcomic or webtoon": "Dal webtoon",
    "based on web novel": "Dal romanzo web",
    "based on young adult novel": "Da un romanzo young adult",
    "based on children's book": "Da un libro per bambini",
    "based on tv series": "Tratto da una serie",
    "original video animation (ova)": "OAV",
    "original net animation (ona)": "ONA",
    "donghua": "Animazione cinese",
    "anime": "Anime",
    "shoujo": "Shōjo",
    "shounen": "Shōnen",
    "seinen": "Seinen",
    "josei": "Josei",
    "kodomo": "Kodomo",
    "shoujo-ai": "Shōjo-ai",
    "girls' love (gl)": "Girls' love",
    "yuri": "Yuri",
    "bishounen": "Bishōnen",
    "harem": "Harem",
    "reverse harem": "Harem inverso",
    "ecchi": "Ecchi",
    "otaku": "Otaku",
    "iyashikei": "Iyashikei",
    "magical girl": "Ragazze magiche",
    "precure": "Pretty Cure",
    "super robot": "Super robot",
    "real robot": "Real robot",
    "japanese high school": "Liceo giapponese",
    "high school life": "Vita al liceo",
    "middle school": "Scuola media",
    "school life": "Vita scolastica",
    "school club": "Circoli scolastici",
    "magic school": "Scuola di magia",
    "japanese mythology": "Mitologia giapponese",
    "youkai": "Yōkai",
    "tokusatsu": "Tokusatsu",
    "kaiju": "Kaijū",
    "mahjong": "Mahjong",
    "reincarnation": "Reincarnazione",
    "parallel world": "Mondi paralleli",
    "fantasy world": "Mondo fantastico",
    "dungeon": "Dungeon",
    "mmorpg": "MMORPG",
    "esports": "E-sport",

    # --- Formati e generi televisivi ---
    "telenovela": "Telenovela",
    "soap opera": "Soap opera",
    "teen drama": "Teen drama",
    "medical": "Medical",
    "legal drama": "Dramma giudiziario",
    "police drama": "Polizia",
    "costume drama": "Dramma in costume",
    "period piece": "In costume",
    "anthology": "Antologia",
    "mockumentary": "Falso documentario",
    "documentary": "Documentario",
    "concert film": "Concerti",
    "stand-up comedy": "Stand-up",

    # --- Storia, luoghi, societa' ---
    "royalty": "Monarchie",
    "court intrigue": "Intrighi di corte",
    "palace intrigue": "Intrighi di corte",
    "xianxia": "Xianxia",
    "wuxia": "Wuxia",
    "ancient china": "Cina antica",
    "ancient rome": "Roma antica",
    "1930s": "Anni Trenta",
    "1940s": "Anni Quaranta",
    "1950s": "Anni Cinquanta",
    "1960s": "Anni Sessanta",
    "1970s": "Anni Settanta",
    "1980s": "Anni Ottanta",
    "1990s": "Anni Novanta",
    "victorian era": "Età vittoriana",
    "ireland": "Irlanda",
    "scotland": "Scozia",
    "india": "India",
    "japan": "Giappone",
    "korea": "Corea",
    "paris, france": "Parigi",
    "new york city": "New York",
    "los angeles, california": "Los Angeles",
    "london, england": "Londra",
    "patriotism": "Patriottismo",
    "revolution": "Rivoluzione",
    "child soldier": "Bambini soldato",

    # --- Sentimenti, relazioni, famiglia ---
    "romantic": "Romantico",
    "romance": "Romantico",
    "coming out": "Coming out",
    "gay romance": "Amore gay",
    "lesbian": "Storie lesbiche",
    "lesbian relationship": "Relazioni lesbiche",
    "male homosexuality": "Omosessualità maschile",
    "lgbt": "Lgbt",
    "lgbt teen": "Adolescenti Lgbt",
    "gay youth": "Gioventù gay",
    "bromance": "Bromance",
    "female friendship": "Amicizia al femminile",
    "family": "Famiglia",
    "dysfunctional family": "Famiglie disfunzionali",
    "father son relationship": "Padri e figli",
    "mother daughter relationship": "Madri e figlie",
    "sibling relationship": "Fratelli e sorelle",
    "marriage": "Matrimonio",
    "honeymoon": "Luna di miele",
    "pregnancy": "Gravidanza",

    # --- Fantasy, horror, mito ---
    "witch": "Streghe",
    "wizard": "Stregoni",
    "sorcery": "Incantesimi",
    "curse": "Maledizioni",
    "demon": "Demoni",
    "devil": "Diavolo",
    "angel": "Angeli",
    "god": "Dei",
    "mythology": "Mitologia",
    "elves": "Elfi",
    "dragon": "Draghi",
    "fairy": "Fate",
    "fairy tale": "Fiabe",
    "monster": "Mostri",
    "creature": "Creature",
    "zombie apocalypse": "Apocalisse zombie",
    "undead": "Non morti",
    "ghost": "Fantasmi",
    "spectre": "Spettri",
    "exorcism": "Esorcismi",
    "exorcist": "Esorcisti",
    "haunted house": "Case infestate",
    "possession": "Possessioni",
    "urban gothic": "Gotico urbano",
    "gothic horror": "Gotico",
    "frankenstein": "Frankenstein",
    "vampire hunter (slayer)": "Cacciatori di vampiri",
    "wolfman": "Lupi mannari",
    "werewolf": "Lupi mannari",
    "mummy": "Mummie",
    "clown": "Clown",
    "halloween": "Halloween",
    "halloween party": "Feste di Halloween",
    "horror": "Horror",
    "gore": "Splatter",

    # --- Fantascienza ---
    "android": "Androidi",
    "cyborg": "Cyborg",
    "robot": "Robot",
    "space": "Spazio",
    "space travel": "Viaggi spaziali",
    "alien invasion": "Invasione aliena",
    "steampunk": "Steampunk",
    "time loop": "Tempo in loop",
    "cyber": "Cyber",
    "cybercrime": "Crimini informatici",
    "virtual reality": "Realtà virtuale",
    "plague": "Epidemie",
    "post-apocalyptic": "Post-apocalittico",

    # --- Avventura, azione, mestieri ---
    "adventure": "Avventura",
    "pirate": "Pirati",
    "thief": "Ladri",
    "treasure": "Tesori",
    "assassin": "Assassini",
    "fighting": "Combattimenti",
    "martial arts master": "Maestri di arti marziali",
    "sword fight": "Duelli di spade",
    "spy": "Spie",
    "private investigator": "Investigatori privati",
    "nordic noir": "Nordic noir",
    "football (soccer)": "Calcio",
    "sport competition": "Competizioni sportive",
    "boxing": "Boxe",
    "basketball": "Basket",
    "baseball": "Baseball",
    "surfing": "Surf",
    "dancing": "Danza",
    "music": "Musica",
    "singing": "Canto",

    # --- Commedia ---
    "parody": "Parodia",
    "spoof": "Demenziale",
    "satirical": "Satira",
    "political satire": "Satira politica",
    "screwball comedy": "Commedia brillante",
    "absurdist": "Assurdo",
    "slapstick comedy": "Slapstick",
    "dark humor": "Umorismo nero",

    # --- Altri temi ricorrenti ---
    "tragedy": "Tragedia",
    "suspense": "Suspense",
    "paranoia": "Paranoia",
    "conspiracy": "Complotti",
    "eroticism": "Erotismo",
    "body-swap": "Scambio di corpi",
    "santa claus": "Babbo Natale",
    "christmas eve": "Vigilia di Natale",
    "new year's eve": "Capodanno",
    "killer santa claus": "Babbo Natale killer",
    "video game": "Videogiochi",
    "pixar": "Pixar",
    "native american": "Nativi americani",
    "wild west": "West",
    "rural area": "Vita di campagna",
    "working life": "Vita di lavoro",
    "slice of life": "Vita quotidiana",
    "psychology": "Psicologia",
    "psychological": "Psicologico",

    # --- Seconda passata (ticket 01): i temi che restavano scoperti dopo la prima ---
    "historical": "Storico",
    "historical drama": "Dramma storico",
    "history": "Storia",
    "military": "Militare",
    "summons": "Evocazioni",
    "cohabitation": "Convivere",
    "hero": "Eroi",
    "heroine": "Eroine",
    "female superhero": "Supereroine",
    "supervillain": "Supercriminali",
    "virus": "Virus",
    "home invasion": "Assalto in casa",
    "travel": "Viaggio",
    "journey": "Viaggio",
    "body horror": "Body horror",
    "urban fantasy": "Urban fantasy",
    "gundam": "Gundam",
    "psychic power": "Poteri psichici",
    "dungeon crawling": "Esplorazione di dungeon",
    "shapeshifting": "Mutaforma",
    "transformation": "Trasformazioni",
    "mad scientist": "Scienziati pazzi",
    "space colony": "Colonie spaziali",
    "immortality": "Immortalità",
    "psychopath": "Psicopatici",
    "sadism": "Crudeltà",
    "violence": "Violenza",
    "dreams": "Sogni",
    "castle": "Castelli",
    "orphan": "Orfani",
    "christianity": "Cristianesimo",
    "islam": "Islam",
    "nazi occupation": "Occupazione nazista",
    "joseon dynasty (1392–1910)": "Joseon",
    "england": "Inghilterra",
    "bisexual": "Bisessuale",
    "gay relationship": "Relazioni gay",
    "psychological romance": "Amore psicologico",
    "love polygon": "Triangoli amorosi",
    "unrequited love": "Amore non corrisposto",
    "secret crush": "Cotte segrete",
    "jealousy": "Gelosia",
    "heartbreak": "Cuori infranti",
    "death of a loved one": "Perdita e lutto",
    "hidden identity": "Identità nascoste",
    "prodigy": "Talenti precoci",
    "enemies to lovers": "Da nemici ad amanti",
    "step-sibling romance": "Fratellastri e sorellastre",
    "stepbrother": "Fratellastri e sorellastre",
    "teacher student relationship": "Insegnanti e allievi",
    "gigolo": "Gigolò",
    "drag queen": "Drag queen",
    "teen movie": "Film per ragazzi",
    "kids on their own": "Ragazzi soli",
    "burglar": "Scassinatori",
    "home alone": "Casa vuota",
    "future": "Futuro",
    "softcore": "Erotico",

    # --- Terza passata: la coda, per arrivare a copertura piena ---
    "drastic change of life": "Vite che cambiano",
    "madrid, spain": "Madrid",
    "internet": "Internet",
    "tragic past": "Passati tragici",
    "henshin heroes": "Eroi trasformabili",
    "superhero team": "Squadre di supereroi",
    "private detective": "Detective privati",
    "female protagonist": "Protagoniste donne",
    "suit of armor": "Armature",
    "greek mythology": "Mitologia greca",
    "adultery": "Tradimenti",
    "killer robot": "Robot assassini",
    "university": "Università",
    "rock 'n' roll": "Rock",
    "gunfight": "Sparatorie",
    "training": "Allenamenti",
    "competition": "Competizioni",
    "religion and supernatural": "Religione e soprannaturale",
    "demonic possession": "Possessioni demoniache",
    "spirit": "Spiriti",
    "high school girl": "Studentesse",
    "nazi": "Nazismo",
    "concert": "Concerti",

    # --- Quarta passata: la coda che vale la pena nominare (la coda di rumore resta fuori) ---
    "vietnam war": "Guerra del Vietnam",
    "vietnam veteran": "Veterani del Vietnam",
    "prisoner of war": "Prigionieri di guerra",
    "fighter pilots": "Piloti da caccia",
    "aerial attack": "Battaglie aeree",
    "liberation": "Liberazione",
    "american football": "Football americano",
    "reporter": "Giornalisti",
    "terminal illness": "Malattia terminale",
    "loneliness": "Solitudine",
    "falling in love": "Innamorarsi",
    "royal family": "Famiglie reali",
    "look-alike": "Sosia",
    "businessman": "Uomini d'affari",
    "carry on": "Carry On",
    "taisho period": "Era Taishō",
    "disco": "Disco music",
    "evil nun": "Suore demoniache",
    "chile": "Cile",
    "buenos aires, argentina": "Buenos Aires",
    "washington dc, usa": "Washington",
    "black humor": "Umorismo nero",
}

# TICKET 42 (G11-1) — LE ETICHETTE SPENTE. Sono i nomi che i valutatori hanno bocciato come
# contenitori vuoti, stagionali ambigui, etichette cliniche o paesi nudi (`clausole_g11`).
# Un'etichetta spenta non nomina piu' nessuna riga: la parola resta nel vocabolario dei TITOLI
# (una riga puo' essere di Natale senza chiamarsi «Natale»), ma non e' piu' un NOME.
# TICKET 48 (G13-2): si spengono anche le etichette del ramo `tema` che il giro 11 aveva spento
# solo in TASSONOMIA_36 (`Dal manga`, `Shōnen`, `Seinen`, `Shōjo`, `Nazismo`, `Occupazione
# nazista`): sono coperte da tassonomia o da voci di formato, e sul ramo `tema` rientravano
# come nomi (P02 `Anime · Dal manga`, P32 `Shōnen · leggeri`, P33 `Nazismo`).
from graph.clausole_g11 import (  # noqa: E402
    VOCI_DISATTIVATE_G11 as _VOCI_SPENTE_G11,
    VOCI_DISATTIVATE_G13 as _VOCI_SPENTE_G13,
)

for _k in [k for k, v in ETICHETTE_KW.items()
           if v in _VOCI_SPENTE_G11 or v in _VOCI_SPENTE_G13]:
    del ETICHETTE_KW[_k]


def _composto(a: str, b: str) -> str:
    """Il nome composto "A · B" in ordine CANONICO (alfabetico).

    Senza ordine canonico due righe diverse producevano `Isekai · Magia` e `Magia · Isekai`: le
    stesse due parole in ordine diverso, cioe' lo stesso nome ai fini di chi legge, ma due nomi
    per la deduplica. Con l'ordine canonico la seconda riga si accorge che il nome e' gia' usato e
    scende al suo candidato successivo (`Magia`), invece di sembrare un'altra cosa.
    """
    primo, secondo = sorted([a, b], key=lambda x: (x.lower(), x))
    return f"{primo}{NAMING_SEPARATORE}{secondo}"


def etichette_troppo_vicine(a: str, b: str) -> bool:
    """Le due etichette dicono la stessa cosa? Allora il composto «A · B» e' rumore.

    Misurato sul profilo reale: la riga di *La caduta della casa Usher* e *Carrie* usciva come
    «Horror · Horror soprannaturale» — due volte la stessa parola, che non informa e consuma i
    32 caratteri del nome.

    IL CRITERIO E' «PAROLA INTERA», e conta la posizione (ticket 12). Prima si confrontavano le
    prime sei lettere di ogni parola di almeno quattro: 185 coppie bloccate su 64.620, fra cui
    «Mitologia giapponese · Mitologia greca» e «Viaggi nel tempo · Viaggi spaziali», che dicono due
    cose diverse. Il composto e' rumore quando:
      (a) una etichetta e' CONTENUTA nell'altra («Horror» in «Horror soprannaturale»), oppure
      (b) le due condividono una parola che NON e' la testa, cioe' quella che qualifica: «Dark
          fantasy · High fantasy» (la parola in comune e' `fantasy`, in coda, e i due composti
          direbbero la stessa cosa), mentre «Mitologia giapponese · Mitologia greca» hanno la testa
          in comune (`mitologia`) e la parte che distingue e' quella che segue — due cose diverse.
    I numeri magici sono parametri: `NAMING_VICINE_PREFISSO` (0 = parola intera) e
    `NAMING_VICINE_MIN_LEN` (sotto questa lunghezza una parola non identifica niente).
    """
    x, y = a.strip().casefold(), b.strip().casefold()
    if not x or not y:
        return True
    if x in y or y in x:
        return True
    n = int(NAMING_VICINE_PREFISSO)
    min_len = int(NAMING_VICINE_MIN_LEN)

    def _parole(testo: str) -> list[str]:
        out: list[str] = []
        for w in testo.replace("'", " ").replace("-", " ").split():
            if len(w) < min_len:
                continue
            out.append(w[:n] if n > 0 else w)
        return out

    wx, wy = _parole(x), _parole(y)
    if not wx or not wy:
        return False
    teste = {wx[0], wy[0]}
    return bool((set(wx) & set(wy)) - teste)
