"""test_tema_prima_giro13b.py — i test del giro 13, blocco B (ticket 49 e 50).

TICKET 49 (G13-3) — `min_semi` adattivo per bacino + semi dello stesso medium
  · `test_min_semi_adattivo_per_bacino` — la soglia sale col bacino (2 / 3 / 4) e un concetto
    largo (Western, bacino 1.110) non si accende piu' con 2 semi: ne servono 3, di cui 2 non
    `library` (era la causa del blocco P01-08: 59,5% BUONE nel giro 12).
  · `test_blueprint_non_acceso_da_semi_altro_medium` — una riga non nasce da semi dell'altro
    medium (*Carol* -> «Storie lesbiche» in una riga di serie, P07/P08).
  · `test_singolo_loved_solo_su_concetti_stretti` — un solo `loved` accende solo i concetti
    stretti (Ghibli, bacino 35), non Western (1.110).

TICKET 50 (G13-4) — G45 corretto
  · `test_medical_drama_allargato_prende_scrubs` — *Scrubs* (entrambe le schede) e' `Medical
    drama` nella matrice, e il nome lo conferma; un non-medico no.
  · `test_stadio_a_assorbe_struttura_ok_con_vicini` — tag TMDB mancante + struttura ok + >= 4
    vicini fra i primi 12 -> assorbito in `semi_membri` (0 intrusi: i titoli non si toccano).
  · `test_stadio_a_rifiuta_violazione_structural` — una violazione strutturale non e' mai
    assorbibile, nemmeno con dieci vicini e il nome confermato.
  · `test_scifi_avventura_e_intelligenza_artificiale` — i due concetti nuovi per i film del
    profilo vero, con bacino sopra il minimo e senza i generi vietati.
"""
from __future__ import annotations

import json

import numpy as np
import pytest

from graph import canon as K
from graph import strutturali as S
from graph import tassonomia as T


@pytest.fixture(scope="module")
def _c():
    """Metadati grezzi del canone, come li legge `conferme_del_nome` (una volta per modulo)."""
    keys, row_of, _n, is_tv = K.titoli()
    m = K.metadati()
    from graph.strutturali import _keyword_del_canone

    kwn, Xkw = _keyword_del_canone()
    inv = {v: k for k, v in kwn.items()}
    lp = json.loads((K.DATA / "tmdb-lingue.json").read_text(encoding="utf-8"))
    return {
        "keys": keys, "row_of": row_of, "is_tv": np.asarray(is_tv, dtype=bool),
        "GM": np.asarray(m["GENRE_MASK"], dtype=np.uint32),
        "ANI": np.asarray(m["ANIME"], dtype=bool),
        "ADU": np.asarray(m["ADULTO"], dtype=bool),
        "DIR": m.get("DIR"), "STUDI": K.studi(), "X": Xkw, "inv": inv, "lp": lp,
        "xs": S.carica_x_struct(),
    }


def _verd_e_compat(_c, nome: str, key: str) -> tuple[int, bool]:
    """`(verdetto, struttura_compatibile)` del NOME sul titolo reale `key` (ticket 50)."""
    r = _c["row_of"].get(key)
    if r is None:
        pytest.skip(f"titolo {key} assente dal canone")
    r = int(r)
    s, e = _c["X"].indptr[r], _c["X"].indptr[r + 1]
    kws = {_c["inv"][int(x)] for x in _c["X"].indices[s:e]}
    v = _c["lp"].get(key) or [None, []]
    d = int(_c["DIR"][r]) if _c["DIR"] is not None else 0
    cn = T.conferme_del_nome(
        nome, [kws], [d], [set(int(x) for x in (_c["STUDI"].get(r) or ()))],
        # `ammetti_animazione` come lo passa il motore: una riga ANIME ammette l'animazione
        # (guardia del ticket 38.2); per il resto vale il predicato della parte.
        ammetti_animazione=(bool(_c["ANI"][r]) or None),
        testa_generi=[int(_c["GM"][r])], testa_adulto=[bool(_c["ADU"][r])],
        testa_anime=[bool(_c["ANI"][r])], testa_lingue=[v[0]],
        testa_paesi=[tuple(v[1] or ())],
    )
    if int(cn.conferme) == 1:
        verd = 1
    elif int(cn.ignoti) == 1 and int(cn.valutabili) == 0:
        verd = -1
    else:
        verd = 0
    compat = True
    for parte in T.parti_del_nome(nome):
        if parte in T.QUALIFICATORI_PER_LABEL:
            continue
        pr = T.prova_del_nome(parte)
        if pr is None or pr.vuota:
            continue
        st = T._struttura_del_titolo(
            pr, kws_t=set(kws), genere=int(_c["GM"][r]), adulto=bool(_c["ADU"][r]),
            tono_t=None, anime_t=bool(_c["ANI"][r]), lingua_t=v[0],
            paese_t=tuple(v[1] or ()), lingua_nota=True, paese_noto=True,
        )
        if int(st) == 0:
            compat = False
            break
    return verd, compat


# I SEMI SERIE DEL PROFILO VERO `REOZrGNRr3` (snapshot `.scratch/payload_reale.json`, giro 13):
# 39 semi in canone su 41. E' il profilo che i ticket 49/50 citano — *Scrubs* (`tv:4556`,
# `tv:295778`), *Overlord* (`tv:64196`, 47 play), *Ranma 1/2* (`tv:259140`).
_SEMI_VERI_SERIE: tuple[tuple[str, str, float, float | None], ...] = (
    ("tv:246", "liked", 1.0, 35.0), ("tv:1087", "library", 1.0, None),
    ("tv:1100", "watched", 2.0, 17.8), ("tv:1420", "watched", 17.0, 3.8),
    ("tv:1668", "watched", 20.0, 67.8), ("tv:4556", "watched", 12.0, 249.9),
    ("tv:26867", "library", 10.0, 83.7), ("tv:30669", "loved", 1.0, 284.8),
    ("tv:30981", "library", 1.0, None), ("tv:31724", "loved", 1.0, 35.0),
    ("tv:34141", "library", 1.0, None), ("tv:35753", "library", 1.0, 152.8),
    ("tv:35935", "loved", 1.0, 281.1), ("tv:37854", "watched", 1.0, 13.0),
    ("tv:42671", "watched", 1.0, 264.3), ("tv:42729", "library", 1.0, None),
    ("tv:46004", "library", 1.0, None), ("tv:46296", "library", 1.0, None),
    ("tv:46298", "watched", 4.0, 356.7), ("tv:60846", "loved", 1.0, 168.8),
    ("tv:64196", "watched", 47.0, 45.9), ("tv:66120", "library", 1.0, None),
    ("tv:79788", "library", 1.0, None), ("tv:91768", "watched", 2.0, 118.8),
    ("tv:94404", "library", 1.0, None), ("tv:94664", "watched", 14.0, 83.0),
    ("tv:94997", "loved", 3.0, 153.2), ("tv:136315", "watched", 3.0, 100.9),
    ("tv:158373", "loved", 1.0, 35.0), ("tv:196285", "watched", 14.0, 31.4),
    ("tv:196950", "loved", 1.0, 182.9), ("tv:198178", "liked", 1.0, 287.0),
    ("tv:213306", "liked", 1.0, 35.0), ("tv:224372", "watched", 1.0, 294.2),
    ("tv:259140", "watched", 1.0, 73.8), ("tv:270603", "library", 1.0, None),
    ("tv:272418", "loved", 12.0, 11.7), ("tv:280049", "watched", 1.0, 151.5),
    ("tv:295778", "loved", 1.0, 160.1),
)


@pytest.fixture(scope="module")
def _righe_vere():
    """Le righe servite sul profilo vero (serie) — una `scaffali` per tutto il modulo."""
    from graph.interessi import scaffali
    from graph.servizio import get_engine_v45

    engine = get_engine_v45()
    semi = []
    for k, tp, pl, eta in _SEMI_VERI_SERIE:
        voce: dict = {"key": k, "plays": float(pl), "tipo": tp}
        if eta is not None:
            voce["eta_giorni"] = float(eta)
        semi.append(voce)
    return engine, scaffali(engine=engine, semi=semi, medium="series", n=16, cap=100)


def _righe_del_concetto(_c, concept_id: str, *, movie: bool) -> list[int]:
    """Le righe del canone TRUE su `concept_id`, filtrate sul medium."""
    xs = _c["xs"]
    assert xs is not None, "x-struct.npz mancante"
    i = [j for j, c in enumerate(xs["concetti"]) if c.concept_id == concept_id][0]
    righe = np.flatnonzero(xs["T"][:, i])
    return [int(r) for r in righe if bool(_c["is_tv"][int(r)]) != bool(movie)]


def _bacino(_c, concept_id: str) -> int:
    xs = _c["xs"]
    i = [j for j, c in enumerate(xs["concetti"]) if c.concept_id == concept_id][0]
    return int(xs["bacino_movie"][i]), int(xs["bacino_series"][i])


# ==============================================================================================
# TICKET 49 — min_semi adattivo per bacino + semi dello stesso medium
# ==============================================================================================
def test_min_semi_adattivo_per_bacino(_c):
    """`soglia_semi_strutturale`: 2 fino a 500, 3 fino a 2000, 4 sopra (2 non-library da 3 in su)."""
    assert S.soglia_semi_strutturale(0) == (2, 1)
    assert S.soglia_semi_strutturale(500) == (2, 1)
    assert S.soglia_semi_strutturale(501) == (3, 2)
    assert S.soglia_semi_strutturale(2000) == (3, 2)
    assert S.soglia_semi_strutturale(2001) == (4, 2)

    xs = _c["xs"]
    assert xs is not None
    bm, _bs = _bacino(_c, "western")
    assert bm > 500, bm                      # Western e' un contenitore LARGO
    righe = _righe_del_concetto(_c, "western", movie=True)
    assert len(righe) >= 3

    # 2 semi (uno loved, uno watched) su un concetto largo: NIENTE blueprint
    bps2 = S.genera_blueprint_strutturali(
        righe[:2], [1.0, 1.0], ["loved", "watched"], "movie",
        xstruct=xs, seed_is_tv=[False, False],
    )
    assert all(b["concept_id"] != "western" for b in bps2), \
        [b["nome"] for b in bps2]

    # 3 semi, di cui 2 non library: il blueprint nasce
    bps3 = S.genera_blueprint_strutturali(
        righe[:3], [1.0, 1.0, 1.0], ["loved", "watched", "watched"], "movie",
        xstruct=xs, seed_is_tv=[False, False, False],
    )
    assert any(b["concept_id"] == "western" for b in bps3), [b["nome"] for b in bps3]

    # 3 semi ma 2 su 3 sono `library`: non basta (servono 2 non-library)
    bps_lib = S.genera_blueprint_strutturali(
        righe[:3], [1.0, 1.0, 1.0], ["loved", "library", "library"], "movie",
        xstruct=xs, seed_is_tv=[False, False, False],
    )
    assert all(b["concept_id"] != "western" for b in bps_lib), [b["nome"] for b in bps_lib]


def test_blueprint_non_acceso_da_semi_altro_medium(_c):
    """«Storie lesbiche» da film dichiarati semi di SERIE: nessun blueprint (P07/P08, *Carol*)."""
    xs = _c["xs"]
    assert xs is not None
    righe = _righe_del_concetto(_c, "storie_lesbiche", movie=True)
    assert len(righe) >= 2
    # il concetto non ha medium: senza il filtro, i 2 film accenderebbero una riga qualunque
    c_sl = [c for c in S.concetti_strutturali() if c.concept_id == "storie_lesbiche"][0]
    assert c_sl.medium is None

    # semi dichiarati SERIE, proiettati sul medium movie -> filtrati via, niente blueprint
    bps_altro = S.genera_blueprint_strutturali(
        righe[:2], [1.0, 1.0], ["loved", "watched"], "movie",
        xstruct=xs, seed_is_tv=[True, True],
    )
    assert all(b["concept_id"] != "storie_lesbiche" for b in bps_altro), \
        [b["nome"] for b in bps_altro]

    # stessi semi, stessi medium -> il blueprint nasce
    bps_ok = S.genera_blueprint_strutturali(
        righe[:2], [1.0, 1.0], ["loved", "watched"], "movie",
        xstruct=xs, seed_is_tv=[False, False],
    )
    assert any(b["concept_id"] == "storie_lesbiche" for b in bps_ok), [b["nome"] for b in bps_ok]
    # e il medium dichiarato del blueprint e' quello dei semi
    assert all(b["medium"] == "movie" for b in bps_ok if b["concept_id"] == "storie_lesbiche")

    # il filtro e' anche quello dei METADATI quando `seed_is_tv` non viene passato:
    # i film veri in colonna `storie_lesbiche` sono movie nel canone, ma qui chiediamo SERIE
    bps_serie = S.genera_blueprint_strutturali(
        righe[:2], [1.0, 1.0], ["loved", "watched"], "series", xstruct=xs,
    )
    assert all(b["concept_id"] != "storie_lesbiche" or b["medium"] == "series"
               for b in bps_serie)


def test_singolo_loved_solo_su_concetti_stretti(_c):
    """Un solo `loved` accende Ghibli (bacino 35) ma non Western (bacino 1.110)."""
    xs = _c["xs"]
    assert xs is not None
    bm_ghibli, _ = _bacino(_c, "studio_ghibli")
    bm_western, _ = _bacino(_c, "western")
    assert bm_ghibli <= 300 < 500 < bm_western

    ghibli = _righe_del_concetto(_c, "studio_ghibli", movie=True)
    assert ghibli
    bps_g = S.genera_blueprint_strutturali(
        [ghibli[0]], [1.0], ["loved"], "movie", xstruct=xs, seed_is_tv=[False],
    )
    assert any(b["concept_id"] == "studio_ghibli" for b in bps_g), [b["nome"] for b in bps_g]

    west = _righe_del_concetto(_c, "western", movie=True)
    bps_w = S.genera_blueprint_strutturali(
        [west[0]], [1.0], ["loved"], "movie", xstruct=xs, seed_is_tv=[False],
    )
    assert all(b["concept_id"] != "western" for b in bps_w), [b["nome"] for b in bps_w]

    # e un singolo `watched` non accende nemmeno un concetto stretto
    bps_w2 = S.genera_blueprint_strutturali(
        [ghibli[0]], [1.0], ["watched"], "movie", xstruct=xs, seed_is_tv=[False],
    )
    assert all(b["concept_id"] != "studio_ghibli" for b in bps_w2)


# ==============================================================================================
# TICKET 50 — medical_drama allargato, Stadio A «struttura ok + >= 4 vicini», 2 concetti nuovi
# ==============================================================================================
def test_medical_drama_allargato_prende_scrubs(_c, _righe_vere):
    """*Scrubs* (tv:4556 e tv:295778) e' `Medical drama` nella matrice, e il nome lo conferma."""
    c_md = [c for c in S.concetti_strutturali() if c.concept_id == "medical_drama"][0]
    assert c_md.forbid_genres == frozenset({16, 27, 99, 10764})
    assert {"medicine", "medical", "physician", "paramedic", "clinic", "surgery",
            "medical student", "medical resident", "hospital drama",
            "medical comedy"} <= set(c_md.req_keywords_any)

    xs = _c["xs"]
    assert xs is not None
    i = [j for j, c in enumerate(xs["concetti"]) if c.concept_id == "medical_drama"][0]
    for k in ("tv:4556", "tv:295778"):
        r = int(_c["row_of"][k])
        assert bool(xs["T"][r, i]), f"{k} (Scrubs) deve stare nella colonna `medical_drama`"
    # un non-medico resta fuori dalla colonna
    assert not bool(xs["T"][int(_c["row_of"]["tv:1100"]), i]), "How I Met Your Mother"

    # il NOME «Medical drama» conferma *Scrubs* (5 keyword della firma allargata)
    assert _verd_e_compat(_c, "Medical drama", "tv:4556")[0] == 1
    assert _verd_e_compat(_c, "Medical drama", "tv:295778")[0] == 1
    assert _verd_e_compat(_c, "Medical drama", "tv:1100")[0] == 0

    # e sul motore, col profilo vero, la riga «Medical drama» ESISTE, ha *Scrubs* fra i semi e
    # una testa tutta medica (0 FALSE nei primi 5).
    _engine, righe = _righe_vere
    md = [sh for sh in righe
          if str(sh.nome) == "Medical drama" and not getattr(sh, "is_miniriga", False)]
    assert md, [sh.nome for sh in righe]
    chiavi = [k for k, _t, _p, _e in _SEMI_VERI_SERIE]
    semi_md = {chiavi[int(s_)] for s_ in md[0].seeds_indices if 0 <= int(s_) < len(chiavi)}
    assert {"tv:4556", "tv:295778"} <= semi_md, semi_md
    assert len(md[0].titoli) >= 8
    for t in md[0].titoli[:5]:
        v, _compat = _verd_e_compat(_c, "Medical drama", str(t.get("key")))
        assert v == 1, (t.get("key"))


def test_stadio_a_assorbe_struttura_ok_con_vicini(_c, _righe_vere):
    """Struttura ok + tag TMDB mancante + >= 4 vicini nei top-12 -> `semi_membri`, non `direct`."""
    from graph.interessi import regola_stadio_a

    # 1. la regola pura: ammesso, NON direct (nessuna ri-camminata), score senza il +100
    amm, direct, sc = regola_stadio_a(0, True, 6, 0.4, min_vicini_top12=4)
    assert (amm, direct) == (True, False) and sc < 100.0
    # sotto la soglia dei vicini non si assorbe niente
    assert regola_stadio_a(0, True, 3, 0.4, min_vicini_top12=4)[0] is False
    # il caso «nome confermato» resta quello di sempre: direct + ri-camminata
    amm2, direct2, sc2 = regola_stadio_a(1, True, 0, 0.2, min_vicini_top12=4)
    assert (amm2, direct2) == (True, True) and sc2 >= 100.0

    # 2. il caso vero: *Overlord* (tv:64196) non porta `isekai` (verdetto <= 0) ma la sua
    #    STRUTTURA e' compatibile con «Isekai»: e' il tag mancante che il G45 confondeva con una
    #    violazione.
    verd, compat = _verd_e_compat(_c, "Isekai", "tv:64196")
    assert verd <= 0, "Overlord non porta la keyword `isekai`: il nome non lo conferma"
    assert compat is True, "ma nessuna clausola strutturale e' violata: assorbibile"

    # 3. sul motore, col profilo vero: *Overlord* e' un seme orfano `watched` con 47 play.
    #    Con la regola nuova entra in `semi_membri` della riga Isekai (copertura), e i titoli
    #    serviti restano quelli di prima — 0 intrusi, 0 FALSE nei primi 12.
    engine, righe = _righe_vere
    assert righe
    coperto = [sh for sh in righe if any(
        0 <= int(s_) < len(_SEMI_VERI_SERIE) and _SEMI_VERI_SERIE[int(s_)][0] == "tv:64196"
        for s_ in sh.seeds_indices)]
    assert coperto, [(sh.nome, sh.size) for sh in righe]
    sh_o = coperto[0]
    assert len(sh_o.titoli) >= 8
    # la testa resta verificata dal nome: 0 FALSE fra i primi 5
    for t in sh_o.titoli[:5]:
        v, _compat = _verd_e_compat(_c, str(sh_o.nome), str(t.get("key")))
        assert v != 0, (sh_o.nome, t.get("key"))


def test_stadio_a_rifiuta_violazione_structural(_c):
    """Una violazione strutturale non si assorbe mai — nemmeno con dieci vicini e il nome vero."""
    from graph.interessi import regola_stadio_a

    assert regola_stadio_a(0, False, 10, 5.0, min_vicini_top12=4) == (False, False, 0.0)
    assert regola_stadio_a(1, False, 10, 5.0, min_vicini_top12=4) == (False, False, 0.0)

    # il caso vero: *Oppenheimer* (movie:872585, liked) NON e' «Fantascienza e avventura»
    # (genere 12 mancante) — il nome non lo conferma E la clausola e' violata.
    verd_o, compat_o = _verd_e_compat(_c, "Fantascienza e avventura", "movie:872585")
    assert compat_o is False, "Oppenheimer viola `req_genres_all={12,878}`: mai assorbibile"
    assert verd_o == 0
    i_sa = [j for j, c in enumerate(_c["xs"]["concetti"]) if c.concept_id == "scifi_avventura"][0]
    assert not bool(_c["xs"]["T"][int(_c["row_of"]["movie:872585"]), i_sa])

    # e una serie anime non e' un «Medical drama» (clausola `anime=False` violata)
    _verd_m, compat_m = _verd_e_compat(_c, "Medical drama", "tv:64196")
    assert compat_m is False, "Overlord e' anime: `anime=False` di Medical drama e' violato"
    assert regola_stadio_a(_verd_m, compat_m, 9, 3.0)[0] is False


def test_scifi_avventura_e_intelligenza_artificiale(_c):
    """I due concetti nuovi: clausole esatte, bacino sopra il minimo, negativi veri."""
    by_id = {c.concept_id: c for c in S.concetti_strutturali()}
    assert len(by_id) == 32, len(by_id)          # + i 3 del ticket 57 (g19) + `anime_scifi_distopia` (t58)
    sa = by_id["scifi_avventura"]
    assert (sa.nome, sa.medium, sa.anime) == ("Fantascienza e avventura", "movie", False)
    assert sa.req_genres_all == frozenset({878, 12})
    assert sa.req_genres_any == frozenset()
    assert sa.forbid_genres == frozenset({16, 27, 35, 99})
    ia = by_id["intelligenza_artificiale"]
    assert (ia.nome, ia.medium, ia.anime) == ("Intelligenza artificiale", None, False)
    assert ia.req_genres_any == frozenset({878, 10765})
    # TICKET 57 (G19): via 16/10751/35 dai divieti — *Il robot selvaggio* e' Animazione + Famiglia
    # e *Figli dell'intelligenza artificiale* e' una Commedia: il filtro li scartava prima della
    # firma. TICKET 58 (G20): `16` (Animation) TORNA nel divieto (invariante 0 animazione in
    # live-action): restano fuori `16` e `99`.
    assert ia.forbid_genres == frozenset({16, 99})
    assert {"artificial intelligence (a.i.)", "android", "robot", "cyborg"} \
        <= set(ia.req_keywords_any)

    # bacini: sopra `STRUTT_BACINO_MIN` (25) e sotto i 2000 (non sono contenitori larghi)
    from graph import parametri as P
    bm_sa, _bs_sa = _bacino(_c, "scifi_avventura")
    bm_ia, _bs_ia = _bacino(_c, "intelligenza_artificiale")
    assert int(P.STRUTT_BACINO_MIN) <= bm_sa <= int(P.STRUTT_BACINO_SOGLIA_MEDIA), bm_sa
    assert int(P.STRUTT_BACINO_MIN) <= bm_ia, bm_ia

    # nella matrice: Avatar e' «Fantascienza e avventura», Chien 51 e' «Intelligenza artificiale»
    xs = _c["xs"]
    i_sa = [j for j, c in enumerate(xs["concetti"]) if c.concept_id == "scifi_avventura"][0]
    i_ia = [j for j, c in enumerate(xs["concetti"]) if c.concept_id == "intelligenza_artificiale"][0]
    assert bool(xs["T"][int(_c["row_of"]["movie:76600"]), i_sa])        # Avatar
    assert bool(xs["T"][int(_c["row_of"]["movie:1266798"]), i_ia])      # Chien 51
    # negativi: un film d'animazione non e' ne' l'uno ne' l'altro (forbid_genres 16)
    assert not bool(xs["T"][int(_c["row_of"]["movie:862"]), i_sa])
    assert not bool(xs["T"][int(_c["row_of"]["movie:862"]), i_ia])

    # i nomi sono risolvibili come predicati (l'audit e il gate di nomina li leggono)
    for nome in ("Fantascienza e avventura", "Intelligenza artificiale"):
        pr = T.prova_del_nome(nome)
        assert pr is not None and not pr.vuota, nome
    assert _verd_e_compat(_c, "Fantascienza e avventura", "movie:76600")[0] == 1
    assert _verd_e_compat(_c, "Fantascienza e avventura", "movie:872585")[0] == 0
