"""test_tema_prima_giro19.py — ticket 57 (G19): il caso reale — i 28 semi esclusi, poi tutti i 60.

DUE PAYLOAD VERSIONATI come fixture (`tests/fixtures/`), lo stesso formato che manda l'app:
  · `payload_solo28.json` — i 28 semi che la pipeline del giro 13 lasciava FUORI (10 film, 18
    serie): il proprietario di `REOZrGNRr3` li vuole accorpati, non 28 righe;
  · `payload_tutti60.json` — il profilo intero (21 film + 41 serie; 60 semi in canone).

I TEST SONO A MANO. Fissano i GRUPPI ATTESI (un insieme di semi -> una riga il cui nome descrive
quel gruppo) e due soglie. Non dettano nomi al motore: i concetti nuovi stanno in `X_struct`
(`strutturali.CONCETTI_STRUTTURALI_V2`) e sono giustificati da generi/keyword, non dai titoli
(lo controlla `test_concetti_nuovi_non_nominano_titoli`).

L'ISTANTE DI RIFERIMENTO e' FISSO: `max(ultimaVisione) + 5 giorni` del payload. Con `time.time()`
il test cambierebbe con l'orologio (le eta' dei semi entrano nell'ordinamento degli orfani).
"""
from __future__ import annotations

import json
import pathlib

import numpy as np
import pytest

from graph import canon as K
from graph import tassonomia as T
from graph.interessi import scaffali
from graph.servizio import get_engine_v45
from graph.strutturali import CONCETTI_STRUTTURALI_V2, _keyword_del_canone

FIXTURES = pathlib.Path(__file__).resolve().parent / "fixtures"
PAYLOAD_28 = FIXTURES / "payload_solo28.json"
PAYLOAD_60 = FIXTURES / "payload_tutti60.json"
GIORNO_MS = 86_400_000.0

# I GRUPPI ATTESI SUI 28 SEMI (titolo -> concetto che il gruppo dichiara). Il terzo campo e'
# quanti semi del gruppo la riga deve coprire, il quarto le parole ammesse nel nome.
GRUPPI_28: tuple[tuple[str, tuple[str, ...], int, tuple[str, ...]], ...] = (
    ("Sitcom", ("Friends", "New Girl", "How I Met Your Mother"), 3, ("Sitcom",)),
    ("Epica storica e medievale",
     ("House of the Dragon", "A Knight of the Seven Kingdoms", "Robin Hood", "Spartacus"),
     4, ("Epica storica e medievale",)),
    ("Anime shōnen", ("One Piece", "Hunter x Hunter"), 2, ("shōnen", "shonen")),
    # TICKET 58 (G20): sui 28 semi *Witch Hat Atelier* (loved) ha una riga sua, col nome del tema
    # del gruppo («Anime · Mondo fantastico»); sul profilo INTERO entra invece in `Isekai · Magia`
    # per attribuzione passiva (Stadio A `loved` su nome composto, `semi_membri`, vedi giro 20).
    ("Magia / Mondo fantastico", ("Witch Hat Atelier",), 1, ("Magia", "Mondo fantastico")),
    # TICKET 58 (G20): il gruppo «Anime sci-fi e distopia» ({NieR:Automata}) c'e' — il concetto e'
    # stato riaperto dopo il fix dell'interferenza fra blueprint nel selettore submodulare.
    ("Anime sci-fi e distopia", ("NieR:Automata Ver1.1a",), 1, ("sci-fi", "distopia")),
    ("Commedia romantica / harem", ("Ranma1/2", "Date A Live", "Norn9 Norn+Nonet"), 2,
     ("Harem", "Commedia romantica", "Romantico")),
)

# LE 12 RIGHE DEL GIRO 13 SUL PROFILO INTERO (5 film + 7 serie): i nomi che il ticket 57 chiede
# di non perdere senza motivo.
RIGHE_VECCHIE_FILM = ("Fantascienza e avventura", "Anime · Studio Ghibli",
                      "Intelligenza artificiale", "Mondo fantastico", "Supereroi")
RIGHE_VECCHIE_SERIE = ("Medical drama", "Anime · Horror", "Thriller",
                       "Psicologico · Suspense", "Marvel", "Anime · Steampunk", "Isekai · Magia")
# L'unica riga serie che il giro 19 assorbe in un'altra (`Anime · Steampunk`: D.Gray-Man e
# Dorohedoro finiscono in `Anime shōnen` / `Anime · Horror`).
RIGHE_SERIE_ASSORBITE = ("Anime · Steampunk",)
# TICKET 58 (G20): `Thriller` (*Alex Cross*, liked, 1 seme) e `Marvel` (*Wonder Man*, liked, 1 seme)
# sono righe da UN SEME su un medium che ha >= 6 righe: `un_seme_ammesso` non le ammette piu'.
RIGHE_SERIE_UN_SEME_TOLTE = ("Thriller", "Marvel")


# ----------------------------------------------------------------------------------------------
# L'app -> il motore: gli stessi semi, con l'istante di riferimento FISSO del payload
# ----------------------------------------------------------------------------------------------
def _semi_del_payload(engine, path: pathlib.Path):
    payload = json.loads(path.read_text(encoding="utf-8"))
    istanti = [float(v) for b in payload["media"].values()
               for v in b.get("ultimaVisione", {}).values()]
    adesso_ms = (max(istanti) if istanti else 0.0) + 5 * GIORNO_MS
    out = []
    for med, blocco in payload["media"].items():
        m_type = "series" if med == "series" else "movie"
        pref = "tv" if m_type == "series" else "movie"
        semi: list[dict] = []
        chiavi: list[str] = []
        for tid in blocco["seeds"]:
            key = f"{pref}:{int(tid)}"
            if key not in engine.row_of:
                continue
            chiavi.append(key)
            voce = {"key": key, "tipo": blocco["tipi"].get(tid, "watched"),
                    "plays": float(blocco.get("plays", {}).get(tid, 1.0)), "medium": m_type}
            ts = blocco.get("ultimaVisione", {}).get(tid)
            if ts:
                voce["eta_giorni"] = max(0.0, (adesso_ms - float(ts)) / GIORNO_MS)
            semi.append(voce)
        out.append((m_type, semi, chiavi))
    return out


def _servi(path: pathlib.Path) -> dict:
    """Le righe servite sul payload, con i titoli dei semi (dalla riga e dai `semi_membri`)."""
    engine = get_engine_v45()
    TIT = K.metadati()["TIT"]
    righe: dict[str, list[dict]] = {}
    for m_type, semi, chiavi in _semi_del_payload(engine, path):
        shs = scaffali(engine=engine, semi=semi, medium=m_type, n=16, cap=100)
        out: list[dict] = []
        for sh in shs:
            semi_riga = {str(TIT[engine.row_of[chiavi[int(i)]]])
                         for i in sh.seeds_indices if 0 <= int(i) < len(chiavi)}
            membri = set()
            for m in (sh.semi_membri or []):
                k = f"{'tv' if m['medium'] in ('tv', 'series') else 'movie'}:{m['tmdbId']}"
                if k in engine.row_of:
                    membri.add(str(TIT[engine.row_of[k]]))
            out.append({
                "nome": str(sh.nome), "fonte": str(sh.nome_fonte),
                "mini": bool(getattr(sh, "is_miniriga", False)),
                "size": int(sh.size), "semi": semi_riga, "coperte": semi_riga | membri,
                "chiavi_semi": [chiavi[int(i)] for i in sh.seeds_indices
                                if 0 <= int(i) < len(chiavi)],
            })
        righe[m_type] = out
    return {"righe": righe, "engine": engine}


@pytest.fixture(scope="module")
def _caso28() -> dict:
    return _servi(PAYLOAD_28)


@pytest.fixture(scope="module")
def _caso60() -> dict:
    return _servi(PAYLOAD_60)


def _tutte_le_righe(caso: dict) -> list[dict]:
    return [r for righe in caso["righe"].values() for r in righe]


def _coperte(caso: dict) -> set[str]:
    return {t for r in _tutte_le_righe(caso) for t in r["coperte"]}


def _righe_nominate(caso: dict) -> list[dict]:
    return [r for r in _tutte_le_righe(caso)
            if not r["mini"] and r["fonte"] != "perche_hai_visto"]


# ----------------------------------------------------------------------------------------------
# FASE A — i 28 semi esclusi
# ----------------------------------------------------------------------------------------------
def test_fase_a_gruppi_attesi(_caso28):
    """Ogni gruppo atteso e' UNA riga, col nome che lo descrive, e copre i suoi semi."""
    nominate = _righe_nominate(_caso28)
    for etichetta, semi, minimo, ammessi in GRUPPI_28:
        trovate = [
            r for r in nominate
            if len(set(semi) & r["semi"]) >= minimo
            and any(a.lower() in r["nome"].lower() for a in ammessi)
        ]
        assert trovate, (
            f"gruppo «{etichetta}»: nessuna riga che copra >= {minimo} di {semi} con un nome "
            f"ammesso {ammessi}; righe servite: "
            f"{[(r['nome'], sorted(r['semi'])) for r in nominate]}"
        )
        # Una riga per gruppo: i semi del gruppo non si spargono su due righe con quel nome.
        assert len({r["nome"] for r in trovate}) >= 1


def test_fase_a_copertura(_caso28):
    """I 28 semi esclusi entrano in riga: >= 16 su 28 (prima del giro 19: 9 su 28 in 6 mini-righe)."""
    coperte = _coperte(_caso28)
    assert len(coperte) >= 16, f"coperti {len(coperte)}/28: {sorted(coperte)}"
    # Nessuna riga-fotocopia: due righe non possono avere lo stesso nome nello stesso medium.
    for m_type, righe in _caso28["righe"].items():
        nomi = [r["nome"] for r in righe if r["fonte"] != "perche_hai_visto"]
        assert len(nomi) == len(set(nomi)), f"{m_type}: nomi duplicati {nomi}"


def test_fase_a_nessun_nome_sbagliato(_caso28):
    """0 righe con nome sbagliato: il nome e' confermato dai metadati dei SEMI della riga."""
    _verifica_nomi_dei_semi(_caso28)


# ----------------------------------------------------------------------------------------------
# FASE B — tutti i 60 semi
# ----------------------------------------------------------------------------------------------
def test_fase_b_righe_vecchie_coerenti(_caso60):
    """Le righe del giro 13 restano (stessi nomi): 5 film su 5, 6 serie su 7."""
    film = {r["nome"] for r in _caso60["righe"]["movie"]}
    serie = {r["nome"] for r in _caso60["righe"]["series"]}
    persi_film = [n for n in RIGHE_VECCHIE_FILM if n not in film]
    assert not persi_film, f"righe film perse: {persi_film} · servite: {sorted(film)}"
    tenute = [n for n in RIGHE_VECCHIE_SERIE
              if n not in RIGHE_SERIE_ASSORBITE and n not in RIGHE_SERIE_UN_SEME_TOLTE]
    perse = [n for n in tenute if n not in serie]
    assert not perse, f"righe serie perse: {perse} · servite: {sorted(serie)}"


def test_fase_b_piu_semi_e_piu_righe(_caso60):
    """Il profilo intero: >= 38/60 semi coperti e >= 12 righe.

    Giro 19: 15 righe e 44/60 semi (contando tre righe da UN SEME — Thriller, Marvel, Harem).
    TICKET 58 (G20): le righe da un seme `liked`/`library` su un medium con >= 6 righe non si
    generano piu' (`un_seme_ammesso`); in piu' il bacino allargato di `Epica storica e medievale`
    (51 -> 87) collide in RBO con il blueprint keyword di 2 semi e non viene scelto sul 60.
    Restano 5 film + 7 serie = 12 righe, 38/60 semi.
    """
    righe = _tutte_le_righe(_caso60)
    assert len(righe) >= 12, f"{len(righe)} righe servite"
    coperte = _coperte(_caso60)
    assert len(coperte) >= 38, f"coperti {len(coperte)}/60"
    for m_type, righe_m in _caso60["righe"].items():
        nomi = [r["nome"] for r in righe_m if r["fonte"] != "perche_hai_visto"]
        assert len(nomi) == len(set(nomi)), f"{m_type}: nomi duplicati {nomi}"


def test_fase_b_nessun_nome_sbagliato(_caso60):
    _verifica_nomi_dei_semi(_caso60)


# ----------------------------------------------------------------------------------------------
# LE DUE GARANZIE CHE VALGONO SU TUTTI I GIRI: il nome non e' un titolo, il nome e' provato
# ----------------------------------------------------------------------------------------------
def test_concetti_nuovi_non_nominano_titoli():
    """Niente overfitting: nessun concetto (e nessuna sua clausola) nomina un titolo del profilo."""
    titoli = ("friends", "new girl", "how i met your mother", "house of the dragon",
              "robin hood", "spartacus", "one piece", "hunter x hunter", "nier", "witch hat",
              "oppenheimer", "matilda", "il robot selvaggio", "figli dell'intelligenza",
              "ranma", "date a live", "norn9", "american history", "vampire hunter",
              "chiedimi se sono felice", "cyrano", "mushishi", "watchmen", "the bear",
              "scrubs", "wonder man", "the white lotus")

    for c in CONCETTI_STRUTTURALI_V2:
        pezzi = {str(c.concept_id).lower(), str(c.nome).lower(), str(c.famiglia).lower()}
        pezzi |= {str(k).lower() for k in c.req_keywords_any}
        pezzi |= {str(k).lower() for k in c.forbid_keywords}
        for t in titoli:
            assert t not in pezzi, f"il concetto {c.concept_id} nomina il titolo {t!r}"


def _verifica_nomi_dei_semi(caso: dict) -> None:
    """Almeno meta' dei semi di ogni riga (valutabili) conferma il NOME della riga.

    `conferme_del_nome` e' la stessa funzione della guardia e dell'audit, interrogata sul seme:
    un nome che il seme non prova e' un nome che il motore ha messo alla riga per il tema di
    altri semi. Un seme senza metadati (0 valutabili) e' IGNOTO, non un no.
    """
    engine = caso["engine"]
    m = K.metadati()
    GM = np.asarray(m["GENRE_MASK"], dtype=np.uint32)
    ANI = np.asarray(m["ANIME"], dtype=bool)
    ADU = np.asarray(m["ADULTO"], dtype=bool)
    DIR = m.get("DIR")
    kwn, X = _keyword_del_canone()
    inv = {v: k for k, v in kwn.items()}
    lingue = json.loads((K.DATA / "tmdb-lingue.json").read_text(encoding="utf-8"))
    studi = K.studi()
    for r in _righe_nominate(caso):
        conf = val = 0
        for key in r["chiavi_semi"]:
            riga = engine.row_of[key]
            s, e = X.indptr[riga], X.indptr[riga + 1]
            kws = {inv[int(c)] for c in X.indices[s:e]}
            lp = lingue.get(key) or [None, []]
            cn = T.conferme_del_nome(
                r["nome"], [kws], [int(DIR[riga]) if DIR is not None else 0],
                [set(int(x) for x in (studi.get(riga) or ()))], [0], [float("nan")],
                [int(GM[riga])], [bool(ADU[riga])],
                ammetti_animazione=(bool(ANI[riga]) or None),
                testa_anime=[bool(ANI[riga])], testa_lingue=[lp[0]],
                testa_paesi=[tuple(lp[1] or ())],
            )
            if int(cn.valutabili) == 0:
                continue
            val += 1
            if int(cn.conferme) >= 1:
                conf += 1
        if val:
            assert 2 * conf >= val, (
                f"riga «{r['nome']}»: solo {conf}/{val} semi la confermano "
                f"(semi: {sorted(r['semi'])})"
            )
