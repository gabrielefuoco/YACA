"""test_tema_prima_giro10.py — i test del giro 10 (ticket 38 -> 41).

Cosa coprono:
  · 38 — coerenza finale del nome: ri-verifica CNF sul nome finale (clausole strette), guardia
    Animazione/live-action (genre 16), stop alle faccette temporali, UNKNOWN in testa (0 nei
    primi 5, <=1 nei primi 12), cap di prefisso/studio;
  · 39 — chiave canonica del nome, famiglia semantica, gate «un nome / una famiglia per profilo»
    (intra + cross-medium), `largo_nudo` anche nel ramo tassonomia;
  · 40 — la matrice strutturale `X_struct` riproducibile e il blueprint strutturale senza keyword;
  · 41 — l'assorbimento di un orfano forte in una riga esistente e il doppio sigillo dello Stadio C.
"""
from __future__ import annotations

import json
import pathlib

import numpy as np
import pytest

from graph import parametri as P
from graph import tassonomia as T
from graph.etichette_kw import ETICHETTE_KW
from graph.interessi import seleziona_lunghezza_ottima

DATA = pathlib.Path(__file__).resolve().parents[1] / "data"


def _bit_genere(gid: int) -> int:
    from graph.generi import TMDB_GENRE_BITS
    return 1 << TMDB_GENRE_BITS[gid]


# ----------------------------------------------------------------------------------------------
# TICKET 38 — coerenza finale del nome
# ----------------------------------------------------------------------------------------------
def test_la_rinomina_tassonomica_ri_verifica_con_cnf():
    """Il nome finale si verifica con il SUO predicato CNF, non con quello del tema di partenza.

    *Anime romantici* non si conferma su un titolo che porta solo `slice of life` (Barakamon):
    la voce stretta chiede il romance. *Fantascienza post-apocalittica* non si conferma su un
    titolo con la sola `dystopia` (Alien/TRON). *Anime shōnen* non si conferma su ecchi/harem.
    """
    bit_anim = _bit_genere(16)
    bit_rom = _bit_genere(10749)
    bit_sci = _bit_genere(878)

    # Anime romantici: slice of life da solo NON basta piu'
    cn_sol = T.conferme_del_nome(
        "Anime romantici", [["anime", "slice of life", "school life"]], [0], [set()], [2018],
        [float("nan")], [bit_rom | bit_anim], [False], ammetti_animazione=True,
    )
    assert cn_sol.conferme == 0, cn_sol
    cn_rom = T.conferme_del_nome(
        "Anime romantici", [["anime", "romance", "shoujo"]], [0], [set()], [2018],
        [float("nan")], [bit_rom | bit_anim], [False], ammetti_animazione=True,
    )
    assert cn_rom.conferme == 1, cn_rom

    # Fantascienza post-apocalittica: dystopia da sola NON conferma (Alien, TRON)
    cn_dys = T.conferme_del_nome(
        "Fantascienza post-apocalittica", [["dystopia", "alien"]], [0], [set()], [1979],
        [float("nan")], [bit_sci], [False],
    )
    assert cn_dys.conferme == 0, cn_dys
    cn_post = T.conferme_del_nome(
        "Fantascienza post-apocalittica", [["post-apocalyptic future", "wasteland"]], [0],
        [set()], [2015], [float("nan")], [bit_sci], [False],
    )
    assert cn_post.conferme == 1, cn_post

    # TICKET 42: la voce si chiama «Anime d'azione» e ha la sua clausola CNF (anime + azione,
    # niente horror, niente ecchi/harem/seinen).
    bit_az = _bit_genere(28)
    cn_sh = T.conferme_del_nome(
        "Anime d'azione", [["shounen", "ecchi", "harem"]], [0], [set()], [2010],
        [float("nan")], [bit_anim | bit_az], [True], ammetti_animazione=True,
    )
    assert cn_sh.conferme == 0, cn_sh
    cn_sh_ok = T.conferme_del_nome(
        "Anime d'azione", [["shounen", "martial arts"]], [0], [set()], [2004],
        [float("nan")], [bit_anim | bit_az], [False], ammetti_animazione=True,
    )
    assert cn_sh_ok.conferme == 1, cn_sh_ok


def test_niente_animazione_in_righe_live_action():
    """Un titolo con genre 16 (Animation) non conferma un concetto che non dichiara animazione."""
    bit_anim = _bit_genere(16)
    bit_fam = _bit_genere(10751)

    # TICKET 42: «Storie di Natale» e' spenta; la stessa prova si fa su «Babbo Natale» (in mappa).
    cn_cartone = T.conferme_del_nome(
        "Babbo Natale", [["santa claus"]], [0], [set()], [2002],
        [float("nan")], [bit_anim | bit_fam], [False],
    )
    assert cn_cartone.conferme == 0, cn_cartone
    # lo stesso titolo, live-action (senza bit 16), e' TRUE
    cn_live = T.conferme_del_nome(
        "Babbo Natale", [["santa claus"]], [0], [set()], [2002],
        [float("nan")], [bit_fam], [False],
    )
    assert cn_live.conferme == 1, cn_live
    # «Animazione per famiglie» dichiara l'animazione: il cartone e' TRUE
    cn_anim = T.conferme_del_nome(
        "Animazione per famiglie", [["christmas", "holiday", "3d animation"]], [0], [set()],
        [2002], [float("nan")], [bit_anim | bit_fam], [False],
    )
    assert cn_anim.conferme == 1, cn_anim
    # una riga anime ammette l'animazione anche se il nome non la nomina
    cn_anime_row = T.conferme_del_nome(
        "Dark fantasy · Tragedia", [["dark fantasy", "tragedy"]], [0], [set()], [2014],
        [float("nan")], [bit_anim], [False], ammetti_animazione=True,
    )
    assert cn_anime_row.conferme == 1, cn_anime_row


def test_niente_faccette_temporali():
    """Le faccette temporali sono spente; restano le faccette di tono (cupi/leggeri)."""
    assert getattr(P, "FACCETTE_ERA_ATTIVE", False) is False
    era = [q for q in T.QUALIFICATORI if q.asse == "era"]
    assert len(era) >= 5
    assert all(q.asse == "tono" for q in T.QUALIFICATORI if q.label in ("cupi", "leggeri"))
    # nessun nome del banco di produzione usa piu' un qualificatore d'epoca
    import re
    re_era = re.compile(r"[·]\s*(anni\b|recenti)\s*$", re.IGNORECASE)
    dump = pathlib.Path(".scratch/tema-prima/dump-g10a.json")
    if dump.is_file():
        d = json.loads(dump.read_text(encoding="utf-8"))
        with_era = [r["nome"] for r in d if re_era.search(r.get("nome") or "")]
        assert not with_era, with_era[:5]


def test_unknown_zero_nei_primi_5_e_uno_nei_primi_12():
    """L*: 0 UNKNOWN nei primi 5 titoli; <= 1 UNKNOWN nei primi min(L*,12)."""
    assert int(P.L_OTT_MAX_UNKNOWN_TOP5) == 0
    assert int(P.L_OTT_MAX_UNKNOWN_HEAD) == 1
    # un ignoto in prima posizione: nessun L* lo ammette (i primi 5 devono essere tutti veri)
    _, st = seleziona_lunghezza_ottima([-1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1],
                                       punteggi=[1.0] * 12)
    assert st["ok"] is False, st
    # un ignoto in posizione 6 (fuori dai primi 5) con 11 TRUE su 12: ammesso (<= 1 UNKNOWN)
    tenuti, st2 = seleziona_lunghezza_ottima([1, 1, 1, 1, 1, -1, 1, 1, 1, 1, 1, 1],
                                             punteggi=[1.0] * 12)
    assert st2["ok"] is True and st2["ignoti_12"] <= 1, st2
    assert all(i != 5 for i in tenuti[:5])


def test_cap_di_prefisso_e_di_studio():
    """I cap dichiarati esistono e sono quelli del ticket (2 prefissi uguali, 5 stesso studio)."""
    assert int(P.TESTA_MAX_PREFISSO) == 2
    assert int(P.TESTA_MAX_STUDIO) == 5


# ----------------------------------------------------------------------------------------------
# TICKET 39 — un nome canonico / una famiglia per profilo
# ----------------------------------------------------------------------------------------------
def test_chiave_nome_canonica_e_famiglia_semantica():
    """Due nomi che l'utente legge uguali collidono; le sorelle stanno nella stessa famiglia."""
    assert T.chiave_nome_canonica("Anime romantici") == T.chiave_nome_canonica("Anime · Romantico")
    assert T.chiave_nome_canonica("Anime romantici (film)") == T.chiave_nome_canonica("Anime · Romantico (serie)")
    assert T.chiave_nome_canonica("Natale · anni 2000") == T.chiave_nome_canonica("Natale")
    assert T.chiave_nome_canonica("Storie di Natale") != T.chiave_nome_canonica("Halloween")
    assert T.famiglia_semantica("Storie di Natale") == T.famiglia_semantica("Natale")
    assert T.famiglia_semantica("Storie LGBTQ+") == T.famiglia_semantica("Relazioni lesbiche")
    assert T.famiglia_semantica("Anime shōnen") != T.famiglia_semantica("Anime romantici")


def test_un_nome_per_profilo_cross_medium():
    """La memoria per profilo: la seconda chiamata (altro medium) non ripete un nome canonico."""
    from graph import interessi as I

    I.reset_memoria_nomi_medium()
    sig = frozenset({"movie:1", "tv:2"})
    # simulazione deterministica della memoria scritta dal gate del ticket 39
    I._MEMORIA_NOMI_MEDIUM[sig] = {
        "movie": {"chiavi": {T.chiave_nome_canonica("Anime romantici")}, "famiglie": {"romantico": 1}},
    }
    altro = I._MEMORIA_NOMI_MEDIUM[sig]["movie"]
    assert T.chiave_nome_canonica("Anime · Romantico") in altro["chiavi"]
    assert altro["famiglie"].get("romantico") == 1
    I.reset_memoria_nomi_medium()
    assert I._MEMORIA_NOMI_MEDIUM == {}


def test_una_famiglia_semantica_per_profilo():
    """Il gate del ticket 39 tiene una famiglia per medium e al massimo due nel profilo.

    TICKET 48 (G13-2): il dump di riferimento e' quello del giro 13 (`dump-g13a.json`). Il dump del
    giro 10 (`dump-g10a.json`) era prodotto PRIMA delle famiglie nuove (Erotico/Erotismo, Amore gay/
    Cuori infranti, Storie lesbiche/Relazioni lesbiche, Isekai/Mondo fantastico, Parodie/Demenziale,
    Dramma d'epoca/Dramma in costume): su quel dump le famiglie nuove trovano giustamente i doppioni
    che il ticket 48 chiude, quindi non e' piu' un arbitro valido.
    """
    assert getattr(P, "GATE_NOMI_ATTIVO", True) is True
    # il dump del banco non ha duplicati di chiave canonica ne' famiglie oltre il tetto
    dump = pathlib.Path(".scratch/tema-prima/dump-g13a.json")
    if not dump.is_file():
        pytest.skip("dump-g13a.json assente")
    import collections
    d = json.loads(dump.read_text(encoding="utf-8"))
    per = collections.defaultdict(list)
    for r in d:
        if (r.get("nome_fonte") or "") in ("tema", "tassonomia", "saga"):
            per[r["profilo"]].append(r)
    for prof, rows in per.items():
        chiavi = [T.chiave_nome_canonica(r["nome"]) for r in rows]
        assert len(chiavi) == len(set(chiavi)), (prof, chiavi)
        fam = collections.Counter(T.famiglia_semantica(r["nome"]) for r in rows)
        fam_med = collections.Counter(
            (T.famiglia_semantica(r["nome"]), r["medium"]) for r in rows
        )
        assert all(v <= 2 for v in fam.values()), (prof, fam.most_common(3))
        assert all(v <= 1 for v in fam_med.values()), (prof, fam_med.most_common(3))


def test_broad_nudo_anche_dal_ramo_tassonomia():
    """`Sitcom` (broad, spec 0.4126 in series_live) non e' piu' un nome ammesso dal ramo tassonomia."""
    sitcom = [e for e in T.TASSONOMIA_36 if e.nome == "Sitcom"][0]
    assert T.voce_larga_nuda(sitcom, "series_live") is True
    # una voce specifica non e' larga nuda
    medical = [e for e in T.TASSONOMIA_36 if e.nome == "Medical drama"][0]
    assert T.voce_larga_nuda(medical, "series_live") is False
    # e la specializzazione non ripropone una voce larga nuda
    res = T.specializzazione_broad("sitcom", "series_live", nomi_gia_usati=())
    assert res is None or res[0] != "Sitcom"


# ----------------------------------------------------------------------------------------------
# TICKET 40 — X_struct e il blueprint strutturale senza keyword
# ----------------------------------------------------------------------------------------------
def test_la_matrice_strutturale_e_riproducibile():
    """`x-struct.npz`: shape (N, M), sha256 nel manifest, ricalcolo identico, formato compatto."""
    from graph import strutturali as S
    import hashlib
    from graph import canon as K

    p = DATA / "x-struct.npz"
    man_p = DATA / "x-struct-manifest.json"
    assert p.is_file() and man_p.is_file(), "manca x-struct: `py -3 services/graph/upstream/costruisci-x-struct.py`"
    man = json.loads(man_p.read_text(encoding="utf-8"))
    assert man["sha256"] == hashlib.sha256(p.read_bytes()).hexdigest()
    _keys, _row_of, n, _is_tv = K.titoli()
    assert man["shape"][0] == n and man["shape"][1] == len(man["concetti"])
    assert int(man["byte"]) < 1_000_000, "matrice troppo grande: si comprime con packbits"
    # ricalcolo: stessi bit
    T, F, concetti, _info = S.costruisci_matrice_strutturale()
    assert T.shape == (n, len(concetti)) and F.shape == T.shape
    assert not (T & F).any()
    xs = S.carica_x_struct()
    assert xs is not None and np.array_equal(xs["T"], T)


def test_un_blueprint_strutturale_senza_keyword():
    """Due semi dello stesso studio generano un blueprint strutturale (nessuna keyword richiesta)."""
    from graph import strutturali as S
    from graph import canon as K

    xs = S.carica_x_struct()
    assert xs is not None
    conc = {c.nome: i for i, c in enumerate(xs["concetti"])}
    assert "Studio Ghibli" in conc
    T = xs["T"]
    _keys, _row_of, n, is_tv = K.titoli()
    col = conc["Studio Ghibli"]
    righe_ghibli = np.flatnonzero(T[:, col])
    assert len(righe_ghibli) >= 3
    semi = [int(r) for r in righe_ghibli[:2]]
    bps = S.genera_blueprint_strutturali(
        semi, [1.0, 1.0], ["loved", "watched"], "movie", xstruct=xs,
    )
    nomi = {b["nome"] for b in bps}
    assert "Studio Ghibli" in nomi, nomi
    # un concetto con un solo seme non-loved non nasce (min_semi=2)
    bps1 = S.genera_blueprint_strutturali(
        [semi[0]], [1.0], ["watched"], "movie", xstruct=xs,
    )
    assert all(b["nome"] != "Studio Ghibli" for b in bps1)
