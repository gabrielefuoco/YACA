"""clausole_g11.py — le clausole del giro 11 (ticket 42, G11-1).

PERCHE' ESISTE. Il giro 10 ha misurato 29 righe SBAGLIATE su 576 (5,0%). L'audit voce per voce
(`sbagliate-g10.md`) le ha ricondotte a tre cause RADICE, tutte nel codice:

  1. `assi.py` sommava `_TONO_FESTE_E_VACANZE` anche a un horror natalizio: `christmas` (+1.5
     "leggero") cancellava `horror`, e lo slasher di Natale usciva con `tono < -0.25` e passava la
     faccetta «leggeri». Fix in `assi.py` (il segno del tono) + clausola G2 qui sotto.
  2. Sui concetti di FICTION entravano documentari, stand-up comedy, concerti, making-of (regola
     **G1**): il divieto e' GLOBALE, non voce per voce, perche' la stessa eruzione e' comparsa in
     sedici voci diverse (Spazio, Scozia, India, A24, Commedia nera, Gravidanza...).
  3. Sui profili caldi (>= 15 semi) usciva il fallback «Altri come X» / «Perche' hai visto X»
     (regola **G3**): una riga senza nome non si serve, e su un profilo con 15+ semi non c'e'
     nessuna ragione di astenersi.

Piu' le **voci da spegnere** (contenitori vuoti, stagionali ambigui, etichette cliniche, paesi nudi,
studi multi-genere) e le **clausole CNF** delle voci recidive: un nome che afferma qualcosa deve
avere la prova di quel qualcosa nel titolo (la stessa idea del predicato a firma, ticket 31).

Questo modulo NON decide niente da solo: e' la tabella. La applicano `tassonomia.prova_del_nome`
(le clausole), `tassonomia.TASSONOMIA_36` (voci spente/rinominate/clausole) e
`etichette_kw.ETICHETTE_KW` (etichette spente).
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Iterable, Sequence

# --------------------------------------------------------------------------------------------
# 1. LE VOCI SPENTE (nomina e tema), ticket 42, G11-1.
# --------------------------------------------------------------------------------------------
# Coprono direttamente 15 delle 29 SBAGLIATE e ~45 delle 134 VAGHE di `sbagliate-g10.md`.
VOCI_DISATTIVATE_G11: frozenset[str] = frozenset({
    # Contenitori vuoti: nessun tema, solo un mucchio di titoli (3 S + 3 V, 1 S + 8 V, 3 S).
    "Autore contemporaneo",
    "Classici d'autore",
    "Vite che cambiano",
    "Solitudine",
    "Crudeltà",
    "Passati tragici",
    # Stagionali/ambigui: il tag TMDB e' incidentale (9 errori netti). Sostituiti da
    # «Commedie natalizie» con clausola CNF (in X_struct tematica).
    "Halloween",
    "Natale",
    "Storie di Natale",
    "Capodanno",
    # Religioni come genere / tag ambiguo (ticket 46, G11): restano coperti da «Fede e spiritualità» se c'e' firma.
    "Islam",
    "Cristianesimo",
    "Dei",
    # Cliniche / ambigue / doppioni BL-LGBTQ (3 S + 9 V). Sostituite da concetti disgiunti
    # (Boys' Love (BL), Storie lesbiche — X_struct tematica).
    "Omosessualità maschile",
    "Bisessuale",
    "Convivere",
    "Amore non corrisposto",
    "Amore psicologico",
    "Cotte segrete",
    # Broad nudi e paesi nudi (2 S + 3 V + 16 V). I paesi tornano solo come «Paese x Genere».
    "Spazio",
    "India",
    "Irlanda",
    "Scozia",
    "Cile",
    "Joseon",
    "Dalle light novel",
    # Studi multi-genere: restano solo Studio Ghibli e Animazione Pixar (dato: 8/8 BUONE).
    "Anime MAPPA",
    "Anime Toei",
    "Anime Madhouse",
    "Anime Kyoto Animation",
    "Anime Production I.G",
    "Blumhouse",
    "A24",
    "Marvel Studios",
    "Legendary Pictures",
    "Syncopy",
})

# --------------------------------------------------------------------------------------------
# 1-bis. LE VOCI SPENTE DEL GIRO 13 (ticket 48, G13-2) — il SYNC delle patch g11 sul ramo `tema`.
# --------------------------------------------------------------------------------------------
# PERCHE' ESISTE. Le patch del giro 11 hanno spento/rinominato le voci in TASSONOMIA_36, ma sul
# ramo `tema` (ETICHETTE_KW) le stesse etichette restavano attive: `Shōnen · leggeri` (P32 S),
# `Anime · Dal manga` (P02 S), `Nazismo` (P33 S) continuavano a nominare righe del ramo `tema` o
# delle loro faccette. Sono coperte da tassonomia (`Anime d'azione`, `Film di guerra`) o da voci
# di formato: qui si spengono, come `Dalle light novel`.
VOCI_DISATTIVATE_G13: frozenset[str] = frozenset({
    "Dal manga",
    "Anime · Dal manga",
    # demografie editoriali: non sono generi e non nominano (le faccette `leggeri`/`cupi` erano
    # il modo in cui rientravano dalla finestra: `Shōnen · leggeri`).
    "Shōnen",
    "Shōnen · leggeri",
    "Seinen",
    "Seinen · leggeri",
    "Shōjo",
    # etichette-tema crude: coperte da `Film di guerra`.
    "Nazismo",
    "Occupazione nazista",
})

# TICKET 48 — LE FACCETTE DI TONO VIETATE su etichette DEMOGRAFICHE e su `Stop-motion`.
# Un'etichetta demografica (Shōnen, Shōjo, Seinen, Josei, Kodomo) non e' un tono: `Shōnen ·
# leggeri` era un minestrone (P32 S). `Stop-motion` e' una tecnica, non un'atmosfera.
FACCETTE_TONO_VIETATE: frozenset[str] = frozenset({
    "Shōnen", "Shōjo", "Seinen", "Josei", "Kodomo", "Stop-motion",
})
FACCETTE_TONO_VIETATE_KW: frozenset[str] = frozenset({
    "shounen", "shoujo", "seinen", "josei", "kodomo", "stop motion",
})


# --------------------------------------------------------------------------------------------
# 2. REGOLE GLOBALI G1 (anti-documentari/stand-up sulla FICTION) e G2 (anti-horror su «leggeri»)
# --------------------------------------------------------------------------------------------
# G1: ogni concetto che non dichiara il documentario (genre=99) non ammette documentari, news,
# reality e talk, ne' stand-up comedy, concerti, making-of, dietro le quinte.
FICTION_FORBID_GENRES: frozenset[int] = frozenset({99, 10763, 10764, 10767})
FICTION_FORBID_KEYWORDS: frozenset[str] = frozenset({
    "stand-up comedy", "stand-up", "comedy special",
    "concert", "live performance", "making of", "behind the scenes",
})
# G2: la faccetta «leggeri» non e' solo un tono: vieta sempre horror, thriller e crime, e l'adulto.
LEGGERI_FORBID_GENRES: frozenset[int] = frozenset({27, 53, 80})

# Il genere che dichiara il documentario: la sola via per cui un concetto e' non-fiction.
GENERE_DOCUMENTARIO = 99


# --------------------------------------------------------------------------------------------
# 3. LE CLAUSOLE CNF DELLE VOCI RECIDIVE (ticket 42)
# --------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class PatchCNF:
    """Clausole da fondere nella voce di tassonomia (o nella sola etichetta di mappa).

    `kws`: se non None SOSTITUISCE l'insieme delle keyword di prova (il nome afferma una cosa, la
    prova e' quella firma). `nuovo_nome`: rinomina la voce. Gli altri campi si aggiungono in OR
    ai divieti esistenti e in AND ai requisiti (un titolo che viola una clausola nuova e' FALSE).
    """
    nome: str
    nuovo_nome: str | None = None
    kws: frozenset[str] | None = None
    req_anime: bool | None = None
    req_genres_any: frozenset[int] = frozenset()
    req_genres_all: frozenset[int] = frozenset()
    forbid_genres: frozenset[int] = frozenset()
    req_languages: frozenset[str] = frozenset()
    forbid_keywords: frozenset[str] = frozenset()
    forbid_adulto: bool = False
    documentario: bool = False


PATCH_VOCI_RECIDIVE: tuple[PatchCNF, ...] = (
    # --- Anime shōnen: demografia editoriale, non genere (2 S + 6 V). Diventa «Anime d'azione».
    PatchCNF(
        nome="Anime shōnen", nuovo_nome="Anime d'azione", req_anime=True,
        req_genres_any=frozenset({10759, 28}),
        forbid_genres=frozenset({27}),
        kws=frozenset({"shounen", "martial arts", "super power", "tournament", "battle"}),
        forbid_keywords=frozenset({
            "seinen", "shoujo", "josei", "slice of life", "gag", "parody",
            "ecchi", "harem", "hentai", "gore", "vampire",
        }),
    ),
    # --- Lupi mannari: la keyword larga `werewolf`/`shapeshifter` non basta (1 S + 1 V).
    PatchCNF(
        nome="Lupi mannari",
        req_genres_any=frozenset({27, 53}),
        forbid_genres=frozenset({10751, 35, 16}),
        kws=frozenset({"werewolf", "lycanthrope", "wolfman"}),
        forbid_keywords=frozenset({"wizard", "magic school", "zombie", "vampire", "witch"}),
    ),
    # --- Zombie: `undead`/`resurrection` tiravano dentro Hocus Pocus 2, Dylan Dog (1 S + 1 V).
    PatchCNF(
        nome="Zombie",
        req_genres_any=frozenset({27, 28, 53, 878, 10759, 10765}),
        # TICKET 48: la commedia zombie (P17 S) non e' `Zombie` — la clausola vale anche quando
        # la riga esce dal ramo `tema`.
        forbid_genres=frozenset({10751, 35}),
        kws=frozenset({"zombie", "zombie apocalypse"}),
        forbid_keywords=frozenset({"witch", "demon", "evil spirit", "possession", "anthology"}),
    ),
    # --- Space opera: Alien (horror) e il documentario Apollo 11 dentro la riga (2 S + 3 V).
    PatchCNF(
        nome="Space opera",
        req_genres_any=frozenset({878, 10765}),
        forbid_genres=frozenset({27}),
        kws=frozenset({"space opera", "spaceship", "space battle", "space travel"}),
        forbid_keywords=frozenset({"alien invasion", "body horror", "slasher"}),
    ),
    # --- Commedia romantica asiatica: entrava ecchi/harem e medical (1 S + 1 V).
    PatchCNF(
        nome="Commedia romantica asiatica", req_anime=False,
        req_genres_any=frozenset({35, 10749}),
        forbid_genres=frozenset({16, 27, 53, 80, 9648, 99}),
        req_languages=frozenset({"ko", "ja", "zh", "th", "tw"}),
        forbid_keywords=frozenset({"ecchi", "harem", "hospital", "doctor", "medical drama",
                                   "murder", "serial killer"}),
    ),
    # --- Animazione d'autore: speciali TV di Natale e corti cecoslovacchi (1 S + 1 V).
    PatchCNF(
        nome="Animazione d'autore",
        req_genres_any=frozenset({16}),
        forbid_genres=frozenset({10770}),
        forbid_keywords=frozenset({"christmas", "santa claus", "holiday", "short film",
                                   "tv special", "christmas special"}),
    ),
    # --- Commedia nera: dentro uno speciale di stand-up (1 S). G1 la copre; qui la firma.
    PatchCNF(
        nome="Commedia nera",
        req_genres_any=frozenset({35}),
        forbid_genres=frozenset({16}),
        kws=frozenset({"dark comedy"}),
        forbid_keywords=frozenset({"stand-up comedy", "comedy special", "spoof"}),
    ),
    # --- Thriller psicologico: B-movie casuali senza firma (1 S).
    PatchCNF(
        nome="Thriller psicologico",
        req_genres_any=frozenset({53, 9648}),
        forbid_genres=frozenset({99, 35, 10751, 16}),
        kws=frozenset({"psychological thriller", "psychological", "mind game", "gaslighting",
                       "unreliable narrator", "paranoia"}),
        forbid_keywords=frozenset({"b movie", "slasher", "gore", "monster"}),
    ),
    # --- Satira: Arancia meccanica, documentari e parodie (1 S + 3 V).
    PatchCNF(
        nome="Satira",
        req_genres_any=frozenset({35}),
        forbid_genres=frozenset({99, 27, 16}),
        kws=frozenset({"social satire", "political satire", "satire", "satirical"}),
        forbid_keywords=frozenset({"spoof", "parody", "slapstick comedy", "dystopia"}),
    ),
    # --- Commedia satirica (voce di TASSONOMIA_36, ticket 48): sono spoof demenziali, non satira
    # (P23 S + P34 V). Gli stessi divieti valgono sulla voce e sulla sua etichetta di mappa.
    PatchCNF(
        nome="Commedia satirica",
        forbid_keywords=frozenset({"spoof", "parody", "slapstick comedy"}),
    ),
    # --- Fantasmi (etichetta di mappa, ticket 48): 8 versioni del Canto di Natale in P02 S.
    # La parola `ghost` e' vera sul fantasma di Marley e falsa sul nome: il Natale non e' un
    # fantasma. Clausola CNF, nessuna keyword nuova.
    PatchCNF(
        nome="Fantasmi",
        forbid_keywords=frozenset({"christmas", "christmas eve", "scrooge",
                                   "charles dickens", "holiday"}),
    ),
    # --- Clown (etichetta di mappa, ticket 48): P05 S era un minestrone (L'uomo che ride, Terror
    # Train). Firma STRETTA sul clown e il genere horror/thriller obbligatorio.
    PatchCNF(
        nome="Clown",
        kws=frozenset({"clown", "killer clown", "evil clown"}),
        req_genres_any=frozenset({27, 53}),
    ),
    # --- Liceo giapponese: gli anime sportivi rubano la riga (1 S + 2 V).
    PatchCNF(
        nome="Liceo giapponese", req_anime=True,
        forbid_keywords=frozenset({
            "sports", "basketball", "volleyball", "baseball", "soccer",
            "football", "boxing", "tennis", "cycling", "swimming",
        }),
    ),
    # --- Distopia: Alien, TRON, Fight Club (0 S + 16 V nelle voci «bonus»).
    PatchCNF(
        nome="Distopia",
        req_genres_any=frozenset({878, 10765, 18, 53}),
        forbid_genres=frozenset({10751}),
        kws=frozenset({"dystopia", "totalitarianism", "police state", "surveillance"}),
        forbid_keywords=frozenset({"alien", "kaiju", "zombie", "virtual reality", "cyberspace"}),
    ),
    # --- Fiabe: dentro due horror (0 S + 16 V).
    PatchCNF(
        nome="Fiabe",
        forbid_genres=frozenset({27, 53, 80}),
        forbid_adulto=True,
        kws=frozenset({"fairy tale", "fairytale", "folklore"}),
    ),
    # --- Assalto in casa: Mamma ho perso l'aereo e commedie (0 S + 16 V).
    PatchCNF(
        nome="Assalto in casa",
        req_genres_any=frozenset({27, 53, 80}),
        forbid_genres=frozenset({35, 10751}),
        kws=frozenset({"home invasion"}),
    ),
    # --- Dramma d'epoca: dentro 1917 e Niente di nuovo (0 S + 16 V).
    PatchCNF(
        nome="Dramma d'epoca",
        req_genres_any=frozenset({18, 36}),
        forbid_genres=frozenset({10752, 10768, 14, 27}),
        kws=frozenset({"period drama", "costume drama", "victorian era", "edwardian era"}),
    ),
    # --- Angeli: tag generico TMDB (1 S: minestrone da un solo seme su horror/guerra/commedia).
    PatchCNF(
        nome="Angeli", req_anime=False,
        req_genres_any=frozenset({14}),
        forbid_genres=frozenset({27, 53, 80, 10752}),
        kws=frozenset({"angel", "guardian angel", "fallen angel"}),
        forbid_keywords=frozenset({"christmas", "slasher", "serial killer", "gore"}),
    ),
    # --- Josei: demografia editoriale (3 S: minestrone BL/smut/shounen/isekai).
    PatchCNF(
        nome="Josei", req_anime=True,
        forbid_keywords=frozenset({
            "boys' love (bl)", "gay theme", "erotic", "ecchi", "harem",
            "hentai", "shounen", "isekai", "short film",
        }),
    ),
)

PATCH_PER_NOME: dict[str, PatchCNF] = {p.nome: p for p in PATCH_VOCI_RECIDIVE}


def e_concept_documentario(nome: str) -> bool:
    """Il concetto DICHIARA il documentario? (allora G1 non si applica: e' il suo tema)."""
    p = PATCH_PER_NOME.get(str(nome))
    if p is not None and p.documentario:
        return True
    n = str(nome or "").lower()
    return "documentar" in n or n == "true crime"


# --------------------------------------------------------------------------------------------
# 4. APPLICAZIONE ALLA TASSONOMIA (voci spente, rinomina, clausole)
# --------------------------------------------------------------------------------------------
def _fondi_clausole(entry, p: PatchCNF):
    """Fonde le clausole del patch nella voce (campi congelati: si ricostruisce, non si muta)."""
    kw_nuove = entry.keywords
    firma_nuova = entry.firma
    if p.kws is not None:
        # la parola del nome E' la prova: le keyword del sacco non provano piu' da sole, e la
        # prova e' la stessa firma che il nome dichiara (`keywords` resta piena perche' il test
        # calibrato della voce legge quella, non la firma).
        kw_nuove = frozenset(p.kws)
        firma_nuova = frozenset(p.kws) | frozenset(entry.firma or ())
    req_any = frozenset(int(x) for x in (entry.req_genres_any or ())) | frozenset(p.req_genres_any)
    req_all = frozenset(int(x) for x in (entry.req_genres_all or ())) | frozenset(p.req_genres_all)
    forb_g = frozenset(int(x) for x in (entry.forbid_genres or ())) | frozenset(p.forbid_genres)
    forb_kw = frozenset(entry.forbid_keywords or ()) | frozenset(p.forbid_keywords)
    lang = (frozenset(p.req_languages) if p.req_languages
            else frozenset(entry.languages) if entry.languages else None)
    return replace(
        entry,
        nome=(p.nuovo_nome or entry.nome),
        keywords=kw_nuove,
        firma=firma_nuova,
        anime=(p.req_anime if p.req_anime is not None else entry.anime),
        languages=lang,
        req_genres_any=req_any or None,
        req_genres_all=req_all or None,
        forbid_genres=forb_g or None,
        forbid_keywords=forb_kw,
        forbid_adulto=bool(entry.forbid_adulto or p.forbid_adulto),
    )


def applica_clausole_g11(entries: Sequence):
    """Ritorna `TASSONOMIA_36` senza le voci spente e con le clausole CNF applicate."""
    out = []
    for e in entries:
        if str(e.nome) in VOCI_DISATTIVATE_G11 or str(e.nome) in VOCI_DISATTIVATE_G13:
            continue
        p = PATCH_PER_NOME.get(str(e.nome))
        out.append(_fondi_clausole(e, p) if p is not None else e)
    return tuple(out)


__all__ = [
    "VOCI_DISATTIVATE_G11", "VOCI_DISATTIVATE_G13",
    "FACCETTE_TONO_VIETATE", "FACCETTE_TONO_VIETATE_KW",
    "FICTION_FORBID_GENRES", "FICTION_FORBID_KEYWORDS",
    "LEGGERI_FORBID_GENRES", "GENERE_DOCUMENTARIO",
    "PatchCNF", "PATCH_VOCI_RECIDIVE", "PATCH_PER_NOME",
    "e_concept_documentario", "applica_clausole_g11",
]
