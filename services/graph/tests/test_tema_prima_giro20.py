"""test_tema_prima_giro20.py — ticket 58 (G20): i 4 micro-interventi di `risp6`.

1. **Interferenza fra blueprint** (Q2): il batch PPR e' identico con e senza il concetto
   `anime_scifi_distopia` (stessi budget separati `STRUTT_BLUEPRINT_MAX`/`KW_BLUEPRINT_MAX`,
   conflitti isolati); l'interferenza stava nel selettore submodulare (il denominatore `w_tot`
   della copertura comprendeva i semi dei concetti strutturali). Il concetto e' riacceso e
   `Isekai · Magia` resta a 9 semi + *NieR* entra in «Anime sci-fi e distopia».
2. **Orfani a 1 seme** (Q1/Q3): `un_seme_ammesso` — mai `library`, `watched` solo su profilo
   freddo, `liked` solo se il medium ha < 6 righe, mai contenitori larghi.
3. **Stadio A passivo per i `loved` su nomi composti** `A · B`: *Witch Hat Atelier* -> `Magia`
   di «Isekai · Magia» (`semi_membri`, peso 0 nel restart).
4. **Ritocchi ai 3 concetti** (Q4/Q5): `anime_shonen` piu' stretto, `intelligenza_artificiale`
   con `forbid_genres={16, 99}`, `epica_storica_medievale` piu' larga.
"""
from __future__ import annotations

import json
import pathlib

import pytest

from graph import canon as K
from graph import parametri as P
from graph import strutturali as S
from graph.interessi import scaffali, un_seme_ammesso
from graph.servizio import get_engine_v45

FIXTURES = pathlib.Path(__file__).resolve().parent / "fixtures"
PAYLOAD_28 = FIXTURES / "payload_solo28.json"
PAYLOAD_60 = FIXTURES / "payload_tutti60.json"
GIORNO_MS = 86_400_000.0


# ----------------------------------------------------------------------------------------------
# 2. UN SEME: la regola (funzione pura)
# ----------------------------------------------------------------------------------------------
def test_un_seme_ammesso():
    # `library` MAI, a qualunque eta' del medium (una watchlist non e' un gusto)
    assert not un_seme_ammesso("library", "Documentario", 0)
    assert not un_seme_ammesso("library", "Documentario", 20)
    # `loved` sempre, tranne contenitori larghi
    assert un_seme_ammesso("loved", "Streghe", 20)
    assert not un_seme_ammesso("loved", "Thriller", 20)
    assert not un_seme_ammesso("loved", "Harem", 20)
    # `liked` solo se il medium ha < 6 righe (`_UN_SEME_LIKED_RIGHE_MAX`)
    assert un_seme_ammesso("liked", "Cinema d'autore", 5)
    assert not un_seme_ammesso("liked", "Cinema d'autore", 6)
    # `watched` solo su profilo freddo (< 3 righe)
    assert un_seme_ammesso("watched", "Cinema d'autore", 2)
    assert not un_seme_ammesso("watched", "Cinema d'autore", 3)
    # i contenitori larghi sono vietati comunque
    assert not un_seme_ammesso("watched", "Commedia romantica", 0)


# ----------------------------------------------------------------------------------------------
# 3/4. I CONCETTI: clausole del ticket 58 + bacini misurati
# ----------------------------------------------------------------------------------------------
def test_concetti_giro20():
    assert len(S.concetti_strutturali()) == 32
    by_id = {c.concept_id: c for c in S.concetti_strutturali()}

    # (1) `anime_scifi_distopia` riacceso (la voce del ramo `tentativi/g16-17`)
    sc = by_id["anime_scifi_distopia"]
    assert sc.nome == "Anime sci-fi e distopia"
    assert sc.anime is True
    assert sc.req_genres_any == frozenset({16})
    assert {"android", "robot", "cyborg", "cyberpunk", "mecha",
            "post-apocalyptic", "dystopia", "artificial intelligence (a.i.)"} \
        <= set(sc.req_keywords_any)
    assert sc.forbid_keywords == frozenset({"isekai", "harem", "ecchi", "slice of life"})

    # (2) `anime_shonen`: shonen d'AZIONE, non una demografia editoriale
    sh = by_id["anime_shonen"]
    assert sh.req_genres_any == frozenset({10759, 28})
    assert sh.forbid_genres == frozenset({27})
    assert {"shounen", "martial arts", "super power", "tournament"} <= set(sh.req_keywords_any)
    assert {"isekai", "harem", "ecchi", "slice of life", "gag", "parody",
            "seinen", "shoujo", "josei", "romantic comedy", "sports"} <= set(sh.forbid_keywords)

    # (3) `intelligenza_artificiale`: 16 (Animation) TORNA nel divieto (invariante giro 10)
    ia = by_id["intelligenza_artificiale"]
    assert ia.forbid_genres == frozenset({16, 99})
    assert "synthetic human" in ia.req_keywords_any

    # (4) `epica_storica_medievale`: bacino allargato (~51 -> 87 serie misurate)
    ep = by_id["epica_storica_medievale"]
    assert {"kingdom", "empire", "warrior", "sword fight", "historical epic"} \
        <= set(ep.req_keywords_any)
    assert {"world war ii", "world war i", "victorian era", "regency",
            "space", "spaceship", "cyberpunk", "superhero", "high school"} \
        <= set(ep.forbid_keywords)

    xs = S.carica_x_struct()
    assert xs is not None and xs["T"].shape[1] == 32
    i_ep = [k for k, c in enumerate(xs["concetti"]) if c.concept_id == "epica_storica_medievale"][0]
    assert 51 < int(xs["bacino_series"][i_ep]) < 500
    i_sc = [k for k, c in enumerate(xs["concetti"]) if c.concept_id == "anime_scifi_distopia"][0]
    assert int(xs["bacino_series"][i_sc]) > int(P.STRUTT_BACINO_MIN)


def test_i_budget_dei_blueprint_sono_separati():
    """I due budget esistono come parametri dichiarati e distinti."""
    nomi = {n for n, *_ in P.SCHEDA}
    assert "STRUTT_BLUEPRINT_MAX" in nomi and "KW_BLUEPRINT_MAX" in nomi
    assert int(P.STRUTT_BLUEPRINT_MAX) < int(P.KW_BLUEPRINT_MAX)


# ----------------------------------------------------------------------------------------------
# 1/3. SUL PROFILO VERO (payload60): Isekai · Magia + NieR + Witch Hat passivo
# ----------------------------------------------------------------------------------------------
def _servi(path: pathlib.Path) -> dict:
    engine = get_engine_v45()
    TIT = K.metadati()["TIT"]
    payload = json.loads(path.read_text(encoding="utf-8"))
    istanti = [float(v) for b in payload["media"].values()
               for v in b.get("ultimaVisione", {}).values()]
    adesso_ms = (max(istanti) if istanti else 0.0) + 5 * GIORNO_MS
    out = {"righe": {}, "semi_righe": {}}
    for med, blocco in payload["media"].items():
        m_type = "series" if med == "series" else "movie"
        pref = "tv" if m_type == "series" else "movie"
        semi, chiavi, tipi = [], [], {}
        for tid in blocco["seeds"]:
            key = f"{pref}:{int(tid)}"
            if key not in engine.row_of:
                continue
            chiavi.append(key)
            tipi[key] = str(blocco["tipi"].get(tid, "watched"))
            voce = {"key": key, "tipo": tipi[key],
                    "plays": float(blocco.get("plays", {}).get(tid, 1.0)), "medium": m_type}
            ts = blocco.get("ultimaVisione", {}).get(tid)
            if ts:
                voce["eta_giorni"] = max(0.0, (adesso_ms - float(ts)) / GIORNO_MS)
            semi.append(voce)
        righe = scaffali(engine=engine, semi=semi, medium=m_type, n=16, cap=100)
        out["righe"][m_type] = righe
        out["semi_righe"][m_type] = (chiavi, tipi)
    return out


@pytest.fixture(scope="module")
def _caso60() -> dict:
    return _servi(PAYLOAD_60)


def test_isekai_magia_resta_e_nier_entra(_caso60):
    serie = _caso60["righe"]["series"]
    chiavi, _tipi = _caso60["semi_righe"]["series"]
    TIT = K.metadati()["TIT"]
    per_nome = {}
    for sh in serie:
        semi = {str(TIT[get_engine_v45().row_of[chiavi[int(i)]]])
                for i in sh.seeds_indices if 0 <= int(i) < len(chiavi)}
        membri = set()
        for m in (sh.semi_membri or []):
            k = f"{'tv' if m['medium'] in ('tv', 'series') else 'movie'}:{m['tmdbId']}"
            if k in get_engine_v45().row_of:
                membri.add(str(TIT[get_engine_v45().row_of[k]]))
        per_nome[str(sh.nome)] = semi | membri

    # «Isekai · Magia» c'e' e tiene tutti i suoi 9 semi (non cade a 5 come nel giro 19)
    assert "Isekai · Magia" in per_nome, sorted(per_nome)
    attesi_9 = {
        "The Familiar of Zero", "The Twelve Kingdoms", "Log Horizon",
        "Ascendance of a Bookworm", "Mushoku Tensei: Jobless Reincarnation",
        "Isekai Farming - Vita contadina in un altro mondo",
        "The Exiled Heavy Knight Knows How to Game the System",
        "Hell Mode ~ Il giocatore hardcore domina in un altro mondo con settaggi folli ~",
        "Overlord",
    }
    assert attesi_9 <= per_nome["Isekai · Magia"], sorted(attesi_9 - per_nome["Isekai · Magia"])
    # TICKET 58 — Stadio A passivo `loved` su nome composto: *Witch Hat Atelier* -> `Magia`
    assert "Witch Hat Atelier" in per_nome["Isekai · Magia"]

    # *NieR:Automata* entra nel concetto riaperto «Anime sci-fi e distopia» (4 semi)
    assert "Anime sci-fi e distopia" in per_nome, sorted(per_nome)
    assert "NieR:Automata Ver1.1a" in per_nome["Anime sci-fi e distopia"]
    assert "Anime sci-fi e distopia" in {str(sh.nome) for sh in serie
                                          if not getattr(sh, "is_miniriga", False)}


def test_zero_righe_da_un_seme_library(_caso60):
    """Nessuna riga a 1 seme nasce da un seme `library` (payload60 e payload28)."""
    engine = get_engine_v45()
    for path in (PAYLOAD_60, PAYLOAD_28):
        caso = _servi(path)
        for m_type, righe in caso["righe"].items():
            chiavi, tipi = caso["semi_righe"][m_type]
            for sh in righe:
                if len(sh.seeds_indices) != 1:
                    continue
                i = int(sh.seeds_indices[0])
                key = chiavi[i] if 0 <= i < len(chiavi) else None
                tipo = tipi.get(key, "?")
                assert tipo != "library", f"{path.name}: riga a 1 seme library: {sh.nome} ({key})"


def test_nessuna_riga_da_un_seme_su_medium_lungo(_caso60):
    """Sul medium serie (>= 6 righe) nessuna riga a 1 seme `liked`/`watched` (ticket 58)."""
    chiavi, tipi = _caso60["semi_righe"]["series"]
    serie = [sh for sh in _caso60["righe"]["series"] if not getattr(sh, "is_miniriga", False)]
    assert len(serie) >= 6
    for sh in serie:
        if len(sh.seeds_indices) != 1:
            continue
        i = int(sh.seeds_indices[0])
        key = chiavi[i] if 0 <= i < len(chiavi) else None
        assert tipi.get(key) in ("loved",), (str(sh.nome), key, tipi.get(key))
