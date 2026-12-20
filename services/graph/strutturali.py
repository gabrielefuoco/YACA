"""strutturali.py — la matrice `X_struct` e i blueprint STRUTTURALI (ticket 40, G10-3).

PERCHE' ESISTE.
Fino al giro 9 i blueprint nascevano SOLO dalle keyword condivise dai semi (`_gruppi_c`): una
voce fatta di soli `companies` / `languages` / `countries` / `DIR` / `GENRE_MASK` poteva solo
RINOMINARE una riga gia' esistente, non CREARNE una. Cosi' le 10 voci strutturali del giro 8
hanno avuto copertura 0 (8 rimosse) e nomi come «Medical drama» o gli studi non hanno mai
prodotto righe.

QUI: i concetti strutturali (studio, regista, Paese x Genere) hanno una colonna booleana
precalcolata offline (`data/x-struct.npz`: `T_struct` TRUE, `F_struct` FALSE; UNKNOWN = entrambe
False). A runtime la proiezione dei semi e' un singolo slicing: < 0,3 ms. I concetti con >= 2
semi (di cui almeno uno non `library`) e bacino >= `STRUTT_BACINO_MIN` titoli nel medium
generano un blueprint di prima classe, che entra nello stesso batch PPR dei concetti-keyword e
si proietta con la maschera strutturale (Purity@12 strutturalmente al 100%).
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import time
from dataclasses import dataclass
from typing import Any, Iterable, Mapping, Sequence

import numpy as np

from graph import parametri as _P
from graph.etichette_kw import ETICHETTE_KW as _ETICHETTE_KW
from graph.tassonomia import TASSONOMIA_36, TaxonomyEntry

DATA = pathlib.Path(__file__).resolve().parent / "data"
X_STRUCT_FILE = "x-struct.npz"
X_STRUCT_MANIFEST = "x-struct-manifest.json"
_PREFISSO_KW_STRUTT = "struct:"


@dataclass(frozen=True)
class ConcettoStrutturale:
    """Un concetto verificabile da metadati (nessuna keyword richiesta, o una firma di keyword)."""
    concept_id: str
    nome: str
    famiglia: str
    medium: str | None = None
    req_genres_any: frozenset[int] = frozenset()
    req_genres_all: frozenset[int] = frozenset()
    forbid_genres: frozenset[int] = frozenset()
    anime: bool | None = None
    forbid_adulto: bool = False
    languages: frozenset[str] = frozenset()
    forbid_languages: frozenset[str] = frozenset()
    countries: frozenset[str] = frozenset()
    forbid_countries: frozenset[str] = frozenset()
    companies: frozenset[int] = frozenset()
    directors: frozenset[int] = frozenset()
    req_keywords_any: frozenset[str] = frozenset()
    forbid_keywords: frozenset[str] = frozenset()
    is_documentary: bool = False
    is_creator_row: bool = False

    @property
    def kw_sintetica(self) -> str:
        return f"{_PREFISSO_KW_STRUTT}{self.concept_id}"


def _e_strutturale(entry: TaxonomyEntry) -> bool:
    """La voce ha una prova di FATTO verificabile sulla testa (studio o regista)?"""
    return bool(entry.companies or entry.directors)


# ------------------------------------------------------------------------------------------
# LA TAVOLA DEI 28 CONCETTI (26 del ticket 43 + 2 del ticket 50) — «concetti_strutturali_v2» del §4.2
# ------------------------------------------------------------------------------------------
# PERCHE' CAMBIA. Nel giro 10 `X_struct` era fatta dei soli studi/registi della tassonomia:
# 20 colonne, 4 voci con >= 3 righe (gate chiedeva >= 12 su 20) e 2 SBAGLIATE +
# 7 VAGHE proprio sugli studi multi-genere (MAPPA, Toei, Madhouse, Blumhouse, A24, Marvel Studios,
# Legendary, Syncopy — «minestrone» o «franchise singolo»). I soli due studi che i valutatori
# promuovono senza riserve sono **Studio Ghibli** e **Animazione Pixar** (8/8 BUONE, 0 S, 0 V).
#
# Qui la matrice porta concetti ad ALTA COPERTURA e PUREZZA STRUTTURALE: Paese/Lingua x Genere
# (i paesi nudi sono spenti: India/Irlanda/Scozia/Cile/Joseon), Genere x Genere, Genere x Core-KW.
# Ogni concetto e' una colonna booleana precalcolata: la sua purezza e' al 100% per costruzione.
CONCETTI_STRUTTURALI_V2: tuple[ConcettoStrutturale, ...] = (
    # --- 1. I SOLI 2 STUDI-AUTORE promossi dai dati (0 S, 0 V nel giro 10) ---
    ConcettoStrutturale(
        "studio_ghibli", "Studio Ghibli", "animazione_autore", medium="movie",
        req_genres_any=frozenset({16}), companies=frozenset({10342}), is_creator_row=True,
    ),
    ConcettoStrutturale(
        "pixar", "Animazione Pixar", "animazione_famiglia", medium="movie",
        anime=False, req_genres_any=frozenset({16}), companies=frozenset({3}),
        forbid_keywords=frozenset({"short film"}), is_creator_row=True,
    ),
    # --- 2. PAESE / LINGUA x GENERE (sostituiscono i paesi nudi) ---
    ConcettoStrutturale(
        "thriller_coreani", "Thriller coreani", "corea_thriller", medium="movie",
        anime=False, languages=frozenset({"ko"}), forbid_countries=frozenset({"US"}),
        req_genres_any=frozenset({53, 80, 9648}), forbid_genres=frozenset({16, 35}),
    ),
    ConcettoStrutturale(
        "kdrama_romantici", "K-drama romantici", "romantico", medium="series",
        anime=False, languages=frozenset({"ko"}), forbid_countries=frozenset({"US"}),
        req_genres_any=frozenset({18, 35}),
        req_keywords_any=frozenset({"romance", "love", "first love", "melodrama"}),
        forbid_genres=frozenset({16, 27, 80, 9648}),
        forbid_keywords=frozenset({"boys' love (bl)", "gay romance"}),
    ),
    ConcettoStrutturale(
        "horror_giapponese", "Horror giapponese", "j_horror", medium="movie",
        anime=False, languages=frozenset({"ja"}), forbid_countries=frozenset({"US"}),
        req_genres_any=frozenset({27}), forbid_genres=frozenset({16, 35}),
        # TICKET 47: Godzilla/Gamera sono kaiju, non horror (P22).
        forbid_keywords=frozenset({"kaiju", "giant monster", "monster movie"}),
    ),
    ConcettoStrutturale(
        "nordic_noir", "Nordic noir", "nordic_noir",
        anime=False, countries=frozenset({"SE", "NO", "DK", "FI", "IS"}),
        forbid_countries=frozenset({"US"}),
        req_genres_any=frozenset({80, 53, 9648}), forbid_genres=frozenset({16, 35, 27}),
    ),
    ConcettoStrutturale(
        "crime_britannico", "Poliziesco britannico", "poliziesco_uk",
        anime=False, countries=frozenset({"GB"}), forbid_countries=frozenset({"US"}),
        languages=frozenset({"en"}),
        req_genres_any=frozenset({80, 9648}),
        forbid_genres=frozenset({16, 35, 878, 10765, 14, 27}),
        # TICKET 47: senza la firma investigativa entravano 2001, Fargo, Hannibal (P16).
        req_keywords_any=frozenset({"detective", "police", "police investigation",
                                    "murder investigation", "scotland yard",
                                    "crime investigation", "inspector", "serial killer"}),
    ),
    ConcettoStrutturale(
        "commedie_britanniche", "Commedie britanniche", "commedia_uk", medium="movie",
        anime=False, countries=frozenset({"GB"}), forbid_countries=frozenset({"US"}),
        languages=frozenset({"en"}), req_genres_any=frozenset({35}),
        forbid_genres=frozenset({16, 27, 53, 80, 9648}),
    ),
    ConcettoStrutturale(
        "drammi_francesi", "Drammi francesi", "francia_dramma", medium="movie",
        anime=False, languages=frozenset({"fr"}), countries=frozenset({"FR"}),
        forbid_countries=frozenset({"US", "CA"}),
        req_genres_any=frozenset({18}), forbid_genres=frozenset({16, 27, 28, 35, 80}),
    ),
    ConcettoStrutturale(
        "thriller_spagnoli", "Thriller spagnoli", "spagna_thriller", medium="movie",
        anime=False, countries=frozenset({"ES"}), languages=frozenset({"es"}),
        forbid_countries=frozenset({"US"}),
        req_genres_any=frozenset({53, 80, 9648}), forbid_genres=frozenset({16, 35}),
    ),
    # --- 3. INCROCI GENERE x GENERE E GENERE x CORE-KW ---
    ConcettoStrutturale(
        "anime_sportivi", "Anime sportivi", "anime_sport",
        anime=True, req_genres_any=frozenset({16}),
        req_keywords_any=frozenset({
            "sports", "basketball", "volleyball", "baseball",
            "boxing", "tennis", "cycling", "swimming", "ice skating", "running",
        }),
    ),
    ConcettoStrutturale(
        "medical_drama", "Medical drama", "medical", medium="series",
        anime=False, req_genres_any=frozenset({18, 35}),
        # TICKET 50 (G13-4): `forbid_genres` completo (niente docu/reality) e firma ALLARGATA —
        # con le 6 keyword di prima *Scrubs* (`medical`, `medicine`, `clinic`, `surgery`) cadeva
        # sulla conferma e restava un seme orfano sul profilo vero.
        forbid_genres=frozenset({16, 27, 99, 10764}),
        req_keywords_any=frozenset({"hospital", "doctor", "surgeon", "surgery", "medical",
                                    "medical drama", "medicine", "physician", "nurse",
                                    "emergency room", "paramedic", "clinic", "hospital drama",
                                    "medical student", "medical resident", "medical comedy"}),
    ),
    ConcettoStrutturale(
        "boys_love", "Boys' Love (BL)", "lgbtq",
        # TICKET 48: senza il filtro lingua entri il cinema queer occidentale (P37 S + 7 V).
        languages=frozenset({"ja", "th", "ko", "zh", "tw", "vi", "ph"}),
        req_keywords_any=frozenset({"boys' love (bl)"}),
        forbid_keywords=frozenset({"lesbian", "lesbian romance"}),
    ),
    ConcettoStrutturale(
        "storie_lesbiche", "Storie lesbiche", "lgbtq", anime=False,
        req_keywords_any=frozenset({"lesbian", "lesbian romance", "lesbian relationship"}),
        forbid_keywords=frozenset({"gay man", "boys' love (bl)"}),
        forbid_genres=frozenset({16, 27}),
    ),
    ConcettoStrutturale(
        "commedie_natalizie", "Commedie natalizie", "natale", medium="movie",
        anime=False, forbid_adulto=True,
        # TICKET 48: la Comedy e' OBBLIGATORIA (req_genres_all), non una fra tre generi.
        req_genres_all=frozenset({35}),
        forbid_genres=frozenset({16, 27, 53, 80, 18, 10770}),
        req_keywords_any=frozenset({"christmas", "christmas eve", "santa claus"}),
    ),
    ConcettoStrutturale(
        "film_di_guerra", "Film di guerra", "guerra", medium="movie",
        anime=False, req_genres_any=frozenset({10752}),
        forbid_genres=frozenset({16, 35}),
    ),
    ConcettoStrutturale(
        "western", "Western", "western", medium="movie",
        anime=False, req_genres_any=frozenset({37}),
        forbid_genres=frozenset({16, 35}),
    ),
    ConcettoStrutturale(
        "commedie_horror", "Commedie horror", "horror_commedia", medium="movie",
        anime=False, req_genres_all=frozenset({27, 35}), forbid_genres=frozenset({16}),
    ),
    ConcettoStrutturale(
        "scifi_horror", "Fantascienza horror", "scifi_horror", medium="movie",
        anime=False, req_genres_all=frozenset({878, 27}), forbid_genres=frozenset({16}),
    ),
    ConcettoStrutturale(
        "scifi_thriller", "Fantascienza thriller", "scifi_thriller", medium="movie",
        anime=False, req_genres_all=frozenset({878, 53}), forbid_genres=frozenset({16, 27}),
    ),
    ConcettoStrutturale(
        "gangster", "Film di gangster", "gangster", medium="movie",
        anime=False, req_genres_any=frozenset({80}), forbid_genres=frozenset({16, 35}),
        req_keywords_any=frozenset({"gangster", "mafia", "mob", "mobster",
                                    "organized crime", "yakuza"}),
        # TICKET 56 (hold-out): i giustizieri da un uomo solo e i supereroi non sono gangster
        # (John Wick, The Batman, Kill Bill, The Equalizer, Death Wish: 3 S su 35 sul hold-out).
        forbid_keywords=frozenset({"based on comic", "superhero", "superhero team",
                                   "masked vigilante", "vigilante", "one man army",
                                   "comic book", "marvel cinematic universe (mcu)",
                                   "dc extended universe (dceu)"}),
    ),
    ConcettoStrutturale(
        "heist", "Colpi e rapine", "heist", medium="movie",
        anime=False, req_genres_any=frozenset({80, 53, 28}),
        forbid_genres=frozenset({16, 27}),
        req_keywords_any=frozenset({"heist", "bank robbery", "robbery", "con artist", "caper"}),
    ),
    ConcettoStrutturale(
        "courtroom", "Drammi giudiziari", "courtroom",
        anime=False, req_genres_any=frozenset({18, 80, 53}),
        forbid_genres=frozenset({16, 35}),
        req_keywords_any=frozenset({"courtroom", "courtroom drama", "trial", "lawyer",
                                    "legal drama"}),
    ),
    ConcettoStrutturale(
        "parodie", "Parodie e spoof", "parodie", medium="movie",
        anime=False, req_genres_any=frozenset({35}), forbid_genres=frozenset({16}),
        req_keywords_any=frozenset({"spoof", "parody"}),
    ),
    # --- 4. TICKET 50 (G13-4): i DUE concetti per i film del profilo vero `REOZrGNRr3` ---
    ConcettoStrutturale(
        "scifi_avventura", "Fantascienza e avventura", "scifi_avventura", medium="movie",
        anime=False, req_genres_all=frozenset({878, 12}),
        forbid_genres=frozenset({16, 27, 35, 99}),
        # TICKET 56 (hold-out): il genere (878, 12) prende quasi tutto l'MCU — la riga era
        # «Supereroi con un altro nome» (7 S su 35 sul hold-out). I supereroi restano a
        # `Supereroi`.
        forbid_keywords=frozenset({"superhero", "based on comic", "superhero team",
                                   "marvel cinematic universe (mcu)", "dc extended universe (dceu)",
                                   "masked vigilante", "comic book"}),
    ),
    ConcettoStrutturale(
        "intelligenza_artificiale", "Intelligenza artificiale", "intelligenza_artificiale",
        anime=False, req_genres_any=frozenset({878, 10765}),
        # TICKET 57 (G19): via `16` (Animation), `10751` (Family) e `35` (Comedy) dai divieti.
        # *Il robot selvaggio* e' Animazione + Famiglia e *Figli dell'intelligenza artificiale*
        # e' una Commedia: il filtro di genere li scartava PRIMA della firma, e i due semi
        # restavano fuori. La firma resta l'IA (robot / synthetic human), che e' il tema.
        # TICKET 58 (G20): `16` (Animation) TORNA nel divieto — l'invariante del giro 10
        # (`0 animazione dentro righe live-action`) non si rompe per 1 seme di watchlist.
        # Restano fuori i soli `16` e `99`: passano Commedia (35, *Figli dell'IA*) e Famiglia.
        forbid_genres=frozenset({16, 99}),
        # TICKET 57 (G19): la firma cresce del solo `synthetic human` (la keyword che
        # *Figli dell'intelligenza artificiale* porta e *Il robot selvaggio* no). Le altre
        # (`artificial intelligence` senza `(a.i.)`, `clone`, `replicant`, `humanoid robot`,
        # `sentient machine`) sono state MISURATE E TOLTE: allargavano il primo scaffale del
        # profilo reale film e ci facevano entrare *TRON: Ares* in top-5
        # (`test_rarita_diversita.py::test_caso_2026_e_bmovie_spenti_su_profilo_reale`).
        req_keywords_any=frozenset({"artificial intelligence (a.i.)", "android", "robot",
                                    "cyborg", "synthetic human"}),
        forbid_keywords=frozenset({"spoof", "parody", "superhero"}),
    ),
    ConcettoStrutturale(
        "true_crime", "Documentari true crime", "true_crime",
        req_genres_any=frozenset({99}),
        req_keywords_any=frozenset({"true crime", "serial killer", "murder",
                                    "crime investigation", "cold case"}),
        is_documentary=True,
    ),
    ConcettoStrutturale(
        "doc_natura", "Documentari naturalistici", "doc_natura",
        req_genres_any=frozenset({99}),
        req_keywords_any=frozenset({"nature", "wildlife", "ocean", "animal",
                                    "national park", "planet earth"}),
        is_documentary=True,
    ),
    # --- 5. TICKET 57 (G19) + TICKET 58 (G20): i concetti ad ALTA SPECIFICITA' per i semi
    # esclusi del caso reale (`payload_solo28`). Bacini stretti, zero rischio di contenitore
    # largo. `sitcom` ed `epica_storica_medievale` sono i due del ramo `tentativi/g16-17`
    # (ticket 54), riportati qui senza la blacklist ne' lo split `lgbtq` di quel ramo.
    # `anime_scifi_distopia` (il terzo di quel ramo) e' stato riaperto dal ticket 58 dopo il
    # fix di budget/conflitti dei blueprint: prima il suo blueprint toglieva 4 semi al
    # grappolo isekai (`Isekai · Magia` 9 -> 5, il test del ticket 50 su *Overlord* cadeva).
    ConcettoStrutturale(
        "sitcom", "Sitcom", "sitcom", medium="series",
        anime=False, req_genres_all=frozenset({35}),
        forbid_genres=frozenset({16, 27, 80, 99, 10764, 10766}),
        req_keywords_any=frozenset({
            "sitcom", "roommates", "group of friends", "workplace comedy",
            "family comedy", "mockumentary", "dysfunctional family",
        }),
        forbid_keywords=frozenset({"stand-up comedy", "sketch comedy", "anime"}),
    ),
    ConcettoStrutturale(
        "epica_storica_medievale", "Epica storica e medievale", "epica_storica", medium="series",
        anime=False, req_genres_any=frozenset({10759, 18, 10765, 10768}),
        forbid_genres=frozenset({16, 35, 99, 10764, 10766}),
        # TICKET 58 (G20, risp6 §2.3): bacino 51 -> ~130. La coda (regno/esercito/guerriero/
        # duello/historical epic) allarga ai grandi affreschi storici tenendo fuori le epoche
        # moderne e la fantascienza (`world war*`, `victorian era`, `regency`, `space`).
        req_keywords_any=frozenset({
            "middle ages", "medieval", "knight", "gladiator", "ancient rome",
            "roman empire", "viking", "vikings", "sword and sandal", "sword and sorcery",
            "11th century", "12th century", "13th century", "feudal", "crusades",
            "kingdom", "empire", "warrior", "sword fight", "historical epic",
        }),
        forbid_keywords=frozenset({"space", "spaceship", "cyberpunk", "superhero",
                                    "high school", "world war ii", "world war i",
                                    "victorian era", "regency"}),
    ),
    # TICKET 58 (G20): `anime_shonen` da demografia a SHONEN D'AZIONE (risp6 §2.3).
    # `shounen` da solo e' una demografia editoriale: sul banco prendeva commedie (*Nichijou*)
    # e seinen/horror (*Hellsing*). La firma d'azione + i divieti la tengono sui 5 semi veri.
    ConcettoStrutturale(
        "anime_shonen", "Anime shōnen", "anime_shonen", medium="series",
        anime=True, req_genres_any=frozenset({10759, 28}), forbid_genres=frozenset({27}),
        req_keywords_any=frozenset({"shounen", "martial arts", "super power", "tournament"}),
        forbid_keywords=frozenset({
            "isekai", "harem", "ecchi", "slice of life", "gag", "parody",
            "seinen", "shoujo", "josei", "romantic comedy", "sports",
        }),
    ),
    # TICKET 58 (G20): `anime_scifi_distopia` (la voce del ramo `tentativi/g16-17`). Riaperto
    # dopo il fix dell'interferenza fra blueprint (budget separati + conflitti isolati).
    ConcettoStrutturale(
        "anime_scifi_distopia", "Anime sci-fi e distopia", "anime_scifi",
        anime=True, req_genres_any=frozenset({16}),
        req_keywords_any=frozenset({
            "android", "robot", "cyborg", "cyberpunk", "mecha",
            "post-apocalyptic", "post-apocalyptic future", "dystopia",
            "artificial intelligence (a.i.)",
        }),
        forbid_keywords=frozenset({"isekai", "harem", "ecchi", "slice of life"}),
    ),
)


def concetti_strutturali() -> list[ConcettoStrutturale]:
    """I concetti con una colonna in `X_struct` (ticket 43: i 26 della tavola V2 + 2 del ticket 50)."""
    return list(CONCETTI_STRUTTURALI_V2)


def registra_kw_sintetiche(concetti: Sequence[ConcettoStrutturale] | None = None) -> None:
    """Espone le kw sintetiche `struct:<concept_id>` nella mappa delle etichette.

    Serve al ramo di nomina: `assegna_etichetta_cluster` legge `ETICHETTE_KW[kw]` come etichetta
    del tema, e `prova_del_nome(etichetta)` risolve la voce di tassonomia (con la sua prova
    strutturale). Nessun nome nuovo inventato: e' il `nome` della voce.
    """
    from graph import tassonomia as _T
    concetti = concetti or concetti_strutturali()
    cambiato = False
    for c in concetti:
        if c.kw_sintetica not in _ETICHETTE_KW:
            _ETICHETTE_KW[c.kw_sintetica] = c.nome
            cambiato = True
    if cambiato:
        _T._KWS_MAPPA_CACHE = None


# ------------------------------------------------------------------------------------------
# COSTRUZIONE OFFLINE della matrice (T_struct, F_struct)
# ------------------------------------------------------------------------------------------
def _keyword_del_canone() -> tuple[dict[str, int], Any]:
    """`(nome_kw -> colonna, X_kw)` dal KW-TFIDF, per le clausole `req_keywords_any`."""
    from graph import canon as K
    import scipy.sparse as sp
    import json as _json
    d = pathlib.Path(__file__).resolve().parent / "data" / "kw-tfidf"
    vocab, tfidf = d / "vocab.json", d / "tfidf.npz"
    if not vocab.is_file() or not tfidf.is_file():
        return {}, None
    V = _json.loads(vocab.read_text(encoding="utf-8"))
    items = [(t.split(":", 1)[1], c) for t, c in V.items() if t.startswith("kw:")]
    names = [x[0] for x in items]
    cols = [x[1] for x in items]
    X = sp.load_npz(tfidf).tocsr()[:, cols].tocsr()
    return {n: i for i, n in enumerate(names)}, X


def normalizza_paesi_sidecar(val: Any) -> tuple[str, ...]:
    """Lettore RETROCOMPATIBILE dei paesi di `tmdb-lingue.json` (ticket 47).

    Accetta sia il vecchio formato `'GB'` (un solo paese) sia il nuovo `['GB', 'US']` (tutti i
    paesi di produzione). Ritorna una tupla di codici ISO-2 maiuscoli, senza duplicati.
    """
    if not val:
        return ()
    if isinstance(val, str):
        c = val.strip().upper()
        return (c,) if len(c) == 2 else ()
    if isinstance(val, (list, tuple, set, frozenset)):
        out: list[str] = []
        for x in val:
            c = str(x or "").strip().upper()
            if len(c) == 2 and c not in out:
                out.append(c)
        return tuple(out)
    return ()


def _lingue_paesi() -> dict[int, tuple[str, tuple[str, ...]]]:
    """`{riga: (lingua, (paese1, paese2, ...))}` dal sidecar `tmdb-lingue.json`.

    TICKET 47: prima si leggeva UN SOLO paese (il primo), quindi `forbid_countries={"US"}` non
    poteva scattare sulle coproduzioni `["GB", "US"]`. Ora tutti i paesi del titolo.
    """
    from graph import canon as K
    p = DATA / "tmdb-lingue.json"
    out: dict[int, tuple[str, tuple[str, ...]]] = {}
    if not p.is_file():
        return out
    try:
        grezzo = json.loads(p.read_text(encoding="utf-8"))
        payload = grezzo.get("lingue", grezzo) if isinstance(grezzo, dict) else {}
        _keys, row_of, _n, _is_tv = K.titoli()
        for k, v in payload.items():
            if not v:
                continue
            r = row_of.get(str(k))
            if r is None:
                continue
            lg = str(v[0]).strip().lower() if len(v) > 0 and v[0] else ""
            cts = normalizza_paesi_sidecar(v[1]) if len(v) > 1 else ()
            out[int(r)] = (lg, cts)
    except Exception:
        return {}
    return out


def costruisci_matrice_strutturale(concetti: Sequence[ConcettoStrutturale] | None = None):
    """Valuta tutti i concetti strutturali su tutto il canone in UNA passata.

    Ritorna `(T_bool, F_bool, concetti, info)` con T/F array densi `(N, M)` dtype bool.
    """
    from graph import canon as K
    from graph.generi import genere_ids_a_mask, TMDB_GENRE_BITS
    concetti = list(concetti or concetti_strutturali())
    keys, row_of, n, is_tv = K.titoli()
    m = K.metadati()
    gm = np.asarray(m["GENRE_MASK"], dtype=np.uint32)
    anime_arr = np.asarray(m["ANIME"], dtype=bool) if m.get("ANIME") is not None else None
    adulto_arr = np.asarray(m["ADULTO"], dtype=bool) if m.get("ADULTO") is not None else None
    _kwn, _Xkw = _keyword_del_canone()
    dir_arr = np.asarray(m["DIR"], dtype=np.int64) if m.get("DIR") is not None else None
    is_tv_b = np.asarray(is_tv, dtype=bool)
    studi = K.studi()
    lp = _lingue_paesi()

    comp_rows: dict[int, np.ndarray] = {}
    if studi:
        acc: dict[int, list[int]] = {}
        for r, cos in studi.items():
            for c in cos:
                acc.setdefault(int(c), []).append(int(r))
        comp_rows = {c: np.asarray(v, dtype=np.int64) for c, v in acc.items()}

    lang_rows: dict[str, np.ndarray] = {}
    ctry_rows: dict[str, np.ndarray] = {}
    tmp_l: dict[str, list[int]] = {}
    tmp_c: dict[str, list[int]] = {}
    for r, (lg, cts) in lp.items():
        if lg:
            tmp_l.setdefault(lg, []).append(int(r))
        # TICKET 47: il titolo sta in TUTTE le colonne dei suoi paesi. Cosi' `countries` =
        # «almeno uno» e `forbid_countries` = «nessuno» (se US e' tra i paesi, il titolo non passa).
        for ct in cts:
            tmp_c.setdefault(ct, []).append(int(r))
    lang_rows = {k: np.asarray(v, dtype=np.int64) for k, v in tmp_l.items()}
    ctry_rows = {k: np.asarray(v, dtype=np.int64) for k, v in tmp_c.items()}

    M = len(concetti)
    T = np.zeros((n, M), dtype=bool)
    F = np.zeros((n, M), dtype=bool)
    t0 = time.perf_counter()
    for ci, c in enumerate(concetti):
        ok = np.ones(n, dtype=bool)
        if c.medium == "movie":
            ok &= ~is_tv_b
        elif c.medium in ("series", "tv"):
            ok &= is_tv_b
        if c.req_genres_any:
            mask = genere_ids_a_mask(sorted(c.req_genres_any))
            ok &= (gm & mask) != 0
        if c.req_genres_all:
            mask = genere_ids_a_mask(sorted(c.req_genres_all))
            ok &= (gm & mask) == mask
        if c.forbid_genres:
            mask = genere_ids_a_mask(sorted(c.forbid_genres))
            ok &= (gm & mask) == 0
        if c.req_keywords_any and _Xkw is not None:
            cols = [_kwn[w] for w in c.req_keywords_any if w in _kwn]
            if not cols:
                ok[:] = False
            else:
                _sub = _Xkw[:, cols]
                ok &= np.asarray((_sub > 0).sum(axis=1)).ravel() > 0
        if c.forbid_keywords and _Xkw is not None:
            cols = [_kwn[w] for w in c.forbid_keywords if w in _kwn]
            if cols:
                _sub = _Xkw[:, cols]
                ok &= ~(np.asarray((_sub > 0).sum(axis=1)).ravel() > 0)
        if c.anime is not None and anime_arr is not None:
            ok &= (anime_arr == bool(c.anime))
        if c.forbid_adulto and adulto_arr is not None:
            ok &= ~adulto_arr
        if c.languages:
            hit = np.zeros(n, dtype=bool)
            for lg in c.languages:
                rows = lang_rows.get(str(lg).lower())
                if rows is not None:
                    hit[rows] = True
            ok &= hit
        if c.forbid_languages:
            hit = np.zeros(n, dtype=bool)
            for lg in c.forbid_languages:
                rows = lang_rows.get(str(lg).lower())
                if rows is not None:
                    hit[rows] = True
            ok &= ~hit
        if c.countries:
            hit = np.zeros(n, dtype=bool)
            for ct in c.countries:
                rows = ctry_rows.get(str(ct).upper())
                if rows is not None:
                    hit[rows] = True
            ok &= hit
        if c.forbid_countries:
            hit = np.zeros(n, dtype=bool)
            for ct in c.forbid_countries:
                rows = ctry_rows.get(str(ct).upper())
                if rows is not None:
                    hit[rows] = True
            ok &= ~hit
        if c.companies:
            hit = np.zeros(n, dtype=bool)
            for cid in c.companies:
                rows = comp_rows.get(int(cid))
                if rows is not None:
                    hit[rows] = True
            ok &= hit
        if c.directors:
            if dir_arr is None:
                ok[:] = False
            else:
                ok &= np.isin(dir_arr, np.asarray(sorted(c.directors), dtype=np.int64))
        T[:, ci] = ok
        F[:, ci] = ~ok
    dt_ms = round(1000.0 * (time.perf_counter() - t0), 1)
    info = {"n": int(n), "M": int(M), "ms_valutazione": dt_ms,
            "concetti": [c.concept_id for c in concetti]}
    return T, F, concetti, info


def precalcola_bacini(T: np.ndarray, is_tv: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """I bacini per medium di ogni concetto, UNA volta (`ticket 44`: la scansione per richiesta).

    `genera_blueprint_strutturali` chiamava `K.titoli()` e `np.flatnonzero(T[:, ci])` per OGNI
    concetto ad OGNI richiesta: 26 scansioni di 76.497 righe. Qui si precalcola una volta sola
    (caricando l'artefatto) e il costo per richiesta scende a un lookup in un array.
    """
    tv = np.asarray(is_tv, dtype=bool)
    return (T[~tv].sum(axis=0).astype(np.int32), T[tv].sum(axis=0).astype(np.int32))


def salva_matrice_strutturale(out_dir: pathlib.Path | None = None) -> dict[str, Any]:
    """Costruisce e salva `data/x-struct.npz` + `data/x-struct-manifest.json` (riproducibile)."""
    out = pathlib.Path(out_dir) if out_dir else DATA
    out.mkdir(parents=True, exist_ok=True)
    t0 = time.perf_counter()
    T, F, concetti, info = costruisci_matrice_strutturale()
    tp = np.packbits(T, axis=1)
    fp = np.packbits(F, axis=1)
    p = out / X_STRUCT_FILE
    np.savez_compressed(p, T_packed=tp, F_packed=fp, shape=np.asarray([T.shape[0], T.shape[1]], dtype=np.int64))
    concetti_json = [
        {"concept_id": c.concept_id, "nome": c.nome, "famiglia": c.famiglia, "medium": c.medium,
         "is_creator_row": c.is_creator_row}
        for c in concetti
    ]
    sha = hashlib.sha256(p.read_bytes()).hexdigest()
    man = {
        "file": X_STRUCT_FILE,
        "byte": int(p.stat().st_size),
        "sha256": sha,
        "shape": [int(T.shape[0]), int(T.shape[1])],
        "n_true": int(T.sum()),
        "n_false": int(F.sum()),
        "concetti": concetti_json,
        "ms_costruzione": round(1000.0 * (time.perf_counter() - t0), 1),
        "ms_valutazione": info["ms_valutazione"],
    }
    (out / X_STRUCT_MANIFEST).write_text(json.dumps(man, ensure_ascii=False, indent=1), encoding="utf-8")
    return man


# ------------------------------------------------------------------------------------------
# CARICAMENTO a runtime (cache di processo)
# ------------------------------------------------------------------------------------------
_X_STRUCT_CACHE: dict[str, Any] | None = None


def reset_cache_x_struct() -> None:
    global _X_STRUCT_CACHE
    _X_STRUCT_CACHE = None


def carica_x_struct(path: pathlib.Path | None = None) -> dict[str, Any] | None:
    """Carica `T`/`F` densi `(N, M)` + i concetti. `None` se l'artefatto manca (degradazione)."""
    global _X_STRUCT_CACHE
    if path is None and _X_STRUCT_CACHE is not None:
        return _X_STRUCT_CACHE
    p = pathlib.Path(path) if path else DATA / X_STRUCT_FILE
    if not p.is_file():
        return None
    try:
        z = np.load(p)
        tp, fp, shape = z["T_packed"], z["F_packed"], z["shape"]
        n, m = int(shape[0]), int(shape[1])
        T = np.unpackbits(tp, axis=1)[:, :m].astype(bool)
        F = np.unpackbits(fp, axis=1)[:, :m].astype(bool)
        concetti = concetti_strutturali()
        if len(concetti) != m:
            # l'artefatto e' vecchio rispetto alla tassonomia: si dichiara e si spegne
            return None
        from graph import canon as _K
        _tv = np.asarray(_K.titoli()[3], dtype=bool)
        _bm, _bs = precalcola_bacini(T, _tv) if len(_tv) == T.shape[0] else (None, None)
        res = {"T": T, "F": F, "concetti": concetti,
               "bacino_movie": _bm, "bacino_series": _bs}
        if path is None:
            _X_STRUCT_CACHE = res
        return res
    except Exception as exc:  # degradazione dichiarata
        print(f"[strutturali] x-struct.npz illeggibile ({exc}): blueprint strutturali spenti",
              file=__import__("sys").stderr)
        return None


def soglia_semi_strutturale(bacino: int) -> tuple[int, int]:
    """`(min_semi, min_non_library)` di un concetto strutturale, ADATTIVI sul bacino (ticket 49).

    Un concetto largo (bacino 1.000-5.000: Western, Film di guerra, Commedie horror) acceso da 1-2
    semi per puro caso era la causa del blocco P01-08 (59,5% BUONE nel giro 12): qui la soglia
    sale con il bacino. Con `STRUTT_MIN_SEMI_ADATTIVO=False` (leva di rollback) torna il minimo
    fisso `STRUTT_MIN_SEMI` con un solo non-library, come prima del giro 13.
    """
    if not bool(getattr(_P, "STRUTT_MIN_SEMI_ADATTIVO", True)):
        return int(getattr(_P, "STRUTT_MIN_SEMI", 2)), 1
    b = int(bacino)
    if b <= int(getattr(_P, "STRUTT_BACINO_SOGLIA_BASSA", 500)):
        return int(getattr(_P, "STRUTT_MIN_SEMI_BACINO_BASSO", 2)), 1
    if b <= int(getattr(_P, "STRUTT_BACINO_SOGLIA_MEDIA", 2000)):
        return (int(getattr(_P, "STRUTT_MIN_SEMI_BACINO_MEDIO", 3)),
                int(getattr(_P, "STRUTT_MIN_NON_LIBRARY", 2)))
    return (int(getattr(_P, "STRUTT_MIN_SEMI_BACINO_ALTO", 4)),
            int(getattr(_P, "STRUTT_MIN_NON_LIBRARY", 2)))


def genera_blueprint_strutturali(
    seed_rows: Sequence[int],
    seed_weights: Sequence[float],
    seed_types: Sequence[str],
    medium: str,
    *,
    xstruct: Mapping[str, Any] | None = None,
    seed_is_tv: Sequence[bool] | None = None,
    min_semi: int | None = None,
    bacino_min: int | None = None,
    ammetti_singolo_loved: bool = True,
    max_blueprints: int | None = None,
) -> list[dict[str, Any]]:
    """Proietta i semi del profilo sui concetti strutturali (< 0,3 ms) -> blueprint.

    TICKET 49 (G13-3): i semi vengono FILTRATI sul medium del blueprint prima della proiezione
    (`seed_is_tv`: se non lo passa il chiamante si legge dal canone), e la soglia di semi e'
    adattiva sul bacino (`soglia_semi_strutturale`).
    """
    xs = xstruct if xstruct is not None else carica_x_struct()
    if xs is None or not seed_rows:
        return []
    T = xs["T"]
    concetti = xs["concetti"]
    bacino_min = int(getattr(_P, "STRUTT_BACINO_MIN", 25) if bacino_min is None else bacino_min)
    maxbp = int(getattr(_P, "STRUTT_BLUEPRINT_MAX", 12) if max_blueprints is None else max_blueprints)
    med_norm = "series" if str(medium) in ("series", "tv") else "movie"
    want_tv = (med_norm == "series")

    # TICKET 49: SOLO i semi dello STESSO medium del blueprint proiettano.
    _pos_medi = list(range(len(seed_rows)))
    if bool(getattr(_P, "STRUTT_SEMI_STESSO_MEDIUM", True)):
        if seed_is_tv is None:
            from graph import canon as _K
            _tv_arr = np.asarray(_K.titoli()[3], dtype=bool)
            seed_is_tv = [bool(_tv_arr[int(r)]) if 0 <= int(r) < len(_tv_arr) else False
                          for r in seed_rows]
        _pos_medi = [i for i in _pos_medi if bool(seed_is_tv[i]) == want_tv]
        if not _pos_medi:
            return []
    rows = np.asarray([int(seed_rows[i]) for i in _pos_medi], dtype=np.int64)
    w = np.asarray([float(seed_weights[i]) for i in _pos_medi], dtype=np.float64)
    tipi = [str(seed_types[i]).lower() for i in _pos_medi]

    sub = T[np.clip(rows, 0, T.shape[0] - 1)]          # (n_semi, M)
    _bac_m = xs.get("bacino_movie")
    _bac_s = xs.get("bacino_series")
    out: list[dict[str, Any]] = []
    for ci, c in enumerate(concetti):
        if c.medium is not None and c.medium != med_norm:
            continue
        col = sub[:, ci]
        pos = np.flatnonzero(col)
        if pos.size == 0:
            continue
        tipi_hit = [tipi[int(p)] for p in pos]
        if med_norm == "series" and _bac_s is not None:
            bacino = int(_bac_s[ci])
        elif med_norm == "movie" and _bac_m is not None:
            bacino = int(_bac_m[ci])
        else:
            from graph import canon as K
            _keys, _row_of, _n, is_tv = K.titoli()
            is_tv_b = np.asarray(is_tv, dtype=bool)
            col_rows = np.flatnonzero(T[:, ci])
            med_mask = is_tv_b if med_norm == "series" else ~is_tv_b
            bacino = int(med_mask[col_rows].sum())
        if bacino < bacino_min:
            continue
        n_non_lib = sum(1 for t in tipi_hit if t != "library")
        has_loved = any(t == "loved" for t in tipi_hit)
        if min_semi is not None:
            min_s, min_nl = int(min_semi), 1
        else:
            min_s, min_nl = soglia_semi_strutturale(bacino)
        if pos.size >= min_s:
            if n_non_lib < min_nl:
                continue
        elif (ammetti_singolo_loved and pos.size == 1 and has_loved
              and bacino <= int(getattr(_P, "STRUTT_SINGOLO_LOVED_BACINO_MAX", 300))):
            pass
        else:
            continue
        peso = float(w[pos].sum())
        out.append({
            "concept_id": c.concept_id, "nome": c.nome, "famiglia": c.famiglia,
            "medium": med_norm,
            "seed_positions": tuple(int(_pos_medi[int(p)]) for p in pos),
            "seed_rows": tuple(int(rows[int(p)]) for p in pos),
            "peso_semi": peso, "bacino_medium": int(bacino), "col_idx": int(ci),
            "is_creator_row": bool(c.is_creator_row),
        })
    out.sort(key=lambda b: (-b["peso_semi"] / np.log2(max(b["bacino_medium"], 4)),
                            str(b["concept_id"])))
    return out[:maxbp]


__all__ = [
    "ConcettoStrutturale", "CONCETTI_STRUTTURALI_V2", "concetti_strutturali",
    "registra_kw_sintetiche", "precalcola_bacini", "normalizza_paesi_sidecar",
    "soglia_semi_strutturale",
    "costruisci_matrice_strutturale", "salva_matrice_strutturale", "carica_x_struct",
    "genera_blueprint_strutturali", "reset_cache_x_struct",
    "X_STRUCT_FILE", "X_STRUCT_MANIFEST",
]
