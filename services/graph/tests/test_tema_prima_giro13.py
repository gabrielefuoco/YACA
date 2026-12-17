"""test_tema_prima_giro13.py — i test del giro 13, blocco A (ticket 47 e 48).

TICKET 47 (G13-1)
  · `test_paesi_lista_completa_forbid_countries` — il sidecar porta TUTTI i paesi di produzione
    (lista), il lettore e' retrocompatibile, e `forbid_countries` scatta se `US` e' TRA i paesi.
  · `test_coda_sh_titoli_zero_false` — la coda di `sh.titoli` non si tronca a 12 e non si serve
    senza verifica: 0 FALSE su TUTTA la lista servita (caso vero: `Animazione Pixar`, 0 non-Pixar).
  · `test_commedie_britanniche_esclude_coproduzioni_usa` — una coproduzione `['GB','US']` non e'
    una commedia britannica (il difetto che nel giro 12 costava 7 righe SBAGLIATE).

TICKET 48 (G13-2)
  · una clausola per voce, con un esempio POSITIVO e uno NEGATIVO REALI dal canone (non sintetici):
    Boys' Love, Documentari sportivi, Fantasmi, Clown, Commedie natalizie, Zombie, Commedia satirica;
  · il sync del ramo `tema` (etichette spente) e le faccette di tono vietate;
  · le famiglie semantiche nuove (0 doppioni sui nomi sorelle del giro 12).
"""
from __future__ import annotations

import json
import pathlib

import numpy as np
import pytest

from graph import canon as K
from graph import tassonomia as T
from graph.etichette_kw import ETICHETTE_KW


# ----------------------------------------------------------------------------------------------
# Helper: il verdetto di UN titolo reale del canone sul nome, con i metadati grezzi
# ----------------------------------------------------------------------------------------------
@pytest.fixture(scope="module")
def _canone_grezzo():
    keys, row_of, _n, _is_tv = K.titoli()
    m = K.metadati()
    from graph.strutturali import _keyword_del_canone

    kwn, Xkw = _keyword_del_canone()
    inv = {v: k for k, v in kwn.items()}
    side = json.loads((K.DATA / "tmdb-lingue.json").read_text(encoding="utf-8"))
    return {
        "keys": keys, "row_of": row_of, "TIT": m["TIT"],
        "GM": np.asarray(m["GENRE_MASK"], dtype=np.uint32),
        "ANI": np.asarray(m["ANIME"], dtype=bool),
        "ADU": np.asarray(m["ADULTO"], dtype=bool),
        "DIR": m.get("DIR"), "STUDI": K.studi(), "X": Xkw, "inv": inv, "side": side,
    }


def _verd(_c, nome: str, key: str) -> int:
    """`conferme_del_nome` (1 TRUE / 0 FALSE) sul titolo reale `key` — metadati grezzi."""
    r = _c["row_of"].get(key)
    if r is None:
        pytest.skip(f"titolo {key} assente dal canone")
    r = int(r)
    s, e = _c["X"].indptr[r], _c["X"].indptr[r + 1]
    kws = {_c["inv"][int(x)] for x in _c["X"].indices[s:e]}
    v = _c["side"].get(key) or [None, []]
    d = int(_c["DIR"][r]) if _c["DIR"] is not None else 0
    cn = T.conferme_del_nome(
        nome, [kws], [d], [set(int(x) for x in (_c["STUDI"].get(r) or ()))],
        testa_generi=[int(_c["GM"][r])], testa_adulto=[bool(_c["ADU"][r])],
        testa_anime=[bool(_c["ANI"][r])], testa_lingue=[v[0]],
        testa_paesi=[tuple(v[1] or ())],
    )
    return int(cn.conferme)


# ==============================================================================================
# TICKET 47 — paesi di produzione (lista completa), coda sh.titoli, coproduzioni USA
# ==============================================================================================
def test_paesi_lista_completa_forbid_countries():
    """`tmdb-lingue.json` tiene TUTTI i paesi; `forbid_countries` vieta se UNO dei paesi vieta."""
    from graph.strutturali import normalizza_paesi_sidecar, _lingue_paesi
    from graph import strutturali as S

    # il lettore retrocompatibile: stringa vecchia, lista nuova, vuoto
    assert normalizza_paesi_sidecar("gb") == ("GB",)
    assert normalizza_paesi_sidecar(["GB", "US"]) == ("GB", "US")
    assert normalizza_paesi_sidecar(["gb", "GB", "us"]) == ("GB", "US")
    assert normalizza_paesi_sidecar(None) == () and normalizza_paesi_sidecar([]) == ()

    # il sidecar su disco: una coproduzione GB/US ha ENTRAMBI i paesi
    side = json.loads((K.DATA / "tmdb-lingue.json").read_text(encoding="utf-8"))
    assert isinstance(side["movie:1368337"][1], list)
    assert set(side["movie:1368337"][1]) >= {"GB", "US"}
    _keys, row_of, _n, _is_tv = K.titoli()
    lp = _lingue_paesi()
    _lg, cts = lp[int(row_of["movie:1368337"])]
    assert "GB" in cts and "US" in cts, "il lettore di strutturali deve leggere TUTTI i paesi"

    # `forbid_countries` = «nessuno dei paesi del titolo»: con US fra i paesi il titolo e' FALSE
    from graph.generi import genere_ids_a_mask
    bit_com = int(genere_ids_a_mask({35}))
    cn_coprod = T.conferme_del_nome(
        "Commedie britanniche", [set()] * 5, [0] * 5, [set()] * 5,
        testa_generi=[bit_com] * 5, testa_anime=[False] * 5,
        testa_lingue=["en"] * 5,
        testa_paesi=[("GB", "US")] * 5,     # il vecchio sidecar diceva solo 'GB'
    )
    assert cn_coprod.conferme == 0, cn_coprod
    cn_gb = T.conferme_del_nome(
        "Commedie britanniche", [set()] * 5, [0] * 5, [set()] * 5,
        testa_generi=[bit_com] * 5, testa_anime=[False] * 5,
        testa_lingue=["en"] * 5, testa_paesi=[("GB",)] * 5,
    )
    assert cn_gb.conferme == 5, cn_gb

    # e nella matrice `x-struct.npz` ricostruita: nessun titolo `Commedie britanniche` ha US
    xs = S.carica_x_struct()
    assert xs is not None
    i = [j for j, c in enumerate(xs["concetti"]) if c.concept_id == "commedie_britanniche"][0]
    righe = np.flatnonzero(xs["T"][:, i])
    assert righe.size > 0
    con_us = [k for k in (K.titoli()[0][int(r)] for r in righe)
              if "US" in (lp[int(row_of[k])][1] if k in row_of else ())]
    assert con_us == [], f"{len(con_us)} commedie «britanniche» hanno US fra i paesi (es. {con_us[:3]})"

    # e i concetti nazionali del ticket: Drammi francesi ha `countries={'FR'}` e vieta CA
    c_fr = [c for c in S.concetti_strutturali() if c.concept_id == "drammi_francesi"][0]
    assert c_fr.countries == frozenset({"FR"})
    assert c_fr.forbid_countries == frozenset({"US", "CA"})
    assert c_fr.forbid_genres == frozenset({16, 27, 28, 35, 80})


def test_commedie_britanniche_esclude_coproduzioni_usa(_canone_grezzo):
    """Il caso vero del giro 12: *Barbie* (GB+US) non e' una commedia britannica."""
    c = _canone_grezzo
    # *Barbie* (2023): paesi GB+US, lingua en, genre Comedy (35)
    assert "US" in c["side"]["movie:346698"][1] and "GB" in c["side"]["movie:346698"][1]
    assert _verd(c, "Commedie britanniche", "movie:346698") == 0
    # *Il Grinch* (USA/DE) e *Mamma, ho riperso l'aereo* (USA): FALSE
    assert _verd(c, "Commedie britanniche", "movie:8871") == 0
    assert _verd(c, "Commedie britanniche", "movie:772") == 0
    # *Paddington* (GB+FR, nessun US): la commedia britannica VERA resta
    assert _verd(c, "Commedie britanniche", "movie:116149") == 1


def test_coda_sh_titoli_zero_false():
    """La coda di `sh.titoli` entra solo se TRUE: 0 FALSE su TUTTA la lista servita.

    Il difetto del giro 12 (`interessi.py`: `if _tenuti12 != list(range(len(_tenuti12)))`) non
    tagliava niente quando i tenuti erano un prefisso contiguo: P38 `Animazione Pixar` serviva
    100 titoli, 70 non-Pixar. Qui: la funzione pura + il caso vero sul motore.
    """
    from graph.interessi import applica_filtro_testa_e_coda, assert_nessun_falso_servito

    # 1. funzione PURA: testa contigua + coda con TRUE, FALSE, UNKNOWN
    titoli = [{"key": f"movie:{i}", "punteggio": 1.0} for i in range(8)]
    verdetti = [1, 1, 0, 0, -1, 1, 0, 1]     # 0..7 (la testa 0,1 e' contigua!)
    tenuti = applica_filtro_testa_e_coda(titoli, [0, 1], lambda i: verdetti[i], cap_servito=60)
    assert [t["key"] for t in tenuti] == [
        "movie:0", "movie:1", "movie:5", "movie:7"], "in coda entrano SOLO i TRUE"
    assert all(verdetti[int(t["key"].split(":")[1])] == 1 for t in tenuti)
    # il tetto si rispetta
    tenuti_cap = applica_filtro_testa_e_coda(titoli, [0, 1], lambda i: verdetti[i], cap_servito=3)
    assert len(tenuti_cap) == 3

    # 2. il gate: una riga con un FALSE servito fa fallire
    class _Sh:
        nome = "Finta"
        titoli = [{"key": "a"}, {"key": "b"}]

    verd_per_shelf = {("Finta", "a"): 1, ("Finta", "b"): 0}
    with pytest.raises(AssertionError):
        assert_nessun_falso_servito([_Sh()], lambda sh, t: verd_per_shelf[(sh.nome, t["key"])])
    verd_per_shelf[("Finta", "b")] = 1
    assert_nessun_falso_servito([_Sh()], lambda sh, t: verd_per_shelf[(sh.nome, t["key"])])

    # 3. il caso vero: 5 semi Pixar -> la riga `Animazione Pixar` non serve NESSUN non-Pixar
    from graph.interessi import scaffali
    from graph.servizio import get_engine_v45

    engine = get_engine_v45()
    semi = [{"key": k, "plays": 3.0, "eta_giorni": 10.0, "tipo": "loved"}
            for k in ("movie:862", "movie:863", "movie:12", "movie:14160", "movie:920")]
    righe = scaffali(engine=engine, semi=semi, medium="movie", n=6, cap=60)
    assert righe, "attesa almeno la riga Animazione Pixar"
    for sh in righe:
        if getattr(sh, "is_miniriga", False) or not sh.nome:
            continue
        kws = {}
        _keys, row_of, _n, _is_tv = K.titoli()
        m = K.metadati()
        _gm = np.asarray(m["GENRE_MASK"], dtype=np.uint32)
        _ani = np.asarray(m["ANIME"], dtype=bool)
        _adu = np.asarray(m["ADULTO"], dtype=bool)
        _dir = m.get("DIR")
        _stud = K.studi()
        _side = json.loads((K.DATA / "tmdb-lingue.json").read_text(encoding="utf-8"))
        from graph.strutturali import _keyword_del_canone
        _kwn, _X = _keyword_del_canone()
        _inv = {v: k for k, v in _kwn.items()}

        def _valuta(_sh, _t, _kwn=_kwn, _X=_X, _inv=_inv, _side=_side, _gm=_gm,
                    _ani=_ani, _adu=_adu, _dir=_dir, _stud=_stud, _row_of=row_of):
            r = _row_of.get(str(_t.get("key") or ""))
            if r is None:
                return -1
            r = int(r)
            s, e = _X.indptr[r], _X.indptr[r + 1]
            kw = {_inv[int(x)] for x in _X.indices[s:e]}
            v = _side.get(str(_t.get("key") or "")) or [None, []]
            cn = T.conferme_del_nome(
                _sh.nome, [kw],
                [int(_dir[r]) if _dir is not None else 0],
                [set(int(x) for x in (_stud.get(r) or ()))],
                testa_generi=[int(_gm[r])], testa_adulto=[bool(_adu[r])],
                testa_anime=[bool(_ani[r])], testa_lingue=[v[0]],
                testa_paesi=[tuple(v[1] or ())],
            )
            if int(cn.conferme) == 1:
                return 1
            if int(cn.ignoti) == 1 and int(cn.valutabili) == 0:
                return -1
            return 0

        # 0 FALSE su TUTTA la lista servita (non solo i primi 12)
        assert_nessun_falso_servito(righe, _valuta)
        assert len(sh.titoli) >= 8


# ==============================================================================================
# TICKET 48 — le clausole strette (una per voce, esempio POSITIVO e NEGATIVO reale dal canone)
# ==============================================================================================
def test_clausola_boys_love_solo_lingue_asiatiche(_canone_grezzo):
    """*Noi siamo infinito* / *Moonlight* (USA) non sono BL; *Cherry Magic!* (JP) si'."""
    from graph import strutturali as S

    c = _canone_grezzo
    c_bl = [x for x in S.concetti_strutturali() if x.concept_id == "boys_love"][0]
    assert c_bl.languages == frozenset({"ja", "th", "ko", "zh", "tw", "vi", "ph"})

    assert _verd(c, "Boys' Love (BL)", "movie:84892") == 0, "Noi siamo infinito (en, US)"
    assert _verd(c, "Boys' Love (BL)", "movie:376867") == 0, "Moonlight (en, US)"
    assert _verd(c, "Boys' Love (BL)", "movie:926916") == 1, "Cherry Magic! (ja, JP)"

    # nella matrice: ogni titolo di `boys_love` ha lingua asiatica
    xs = S.carica_x_struct()
    i = [j for j, x in enumerate(xs["concetti"]) if x.concept_id == "boys_love"][0]
    righe = np.flatnonzero(xs["T"][:, i])
    lingue = {str((c["side"].get(c["keys"][int(r)]) or [None, []])[0] or "").lower()
              for r in righe}
    assert lingue and lingue <= {"ja", "th", "ko", "zh", "tw", "vi", "ph"}, lingue


def test_clausola_documentari_sportivi_non_nomina_i_documentari_sul_cinema(_canone_grezzo):
    """*Essere James Bond* (genere 99 + `biography`) non e' un documentario sportivo."""
    c = _canone_grezzo
    assert _verd(c, "Documentari sportivi", "movie:869250") == 0, "Essere James Bond"
    assert _verd(c, "Documentari sportivi", "movie:631143") == 0, "QT8 Quentin Tarantino"
    assert _verd(c, "Documentari sportivi", "movie:283317") == 1, "Messi (football, 99)"

    voce = next(e for e in T.TASSONOMIA_36 if e.nome == "Documentari sportivi")
    assert {"filmmaking", "film director", "cinema", "actor", "actress",
            "biography", "music"} <= set(voce.forbid_keywords)


def test_clausola_fantasmi_vieta_il_natale(_canone_grezzo):
    """8 versioni del *Canto di Natale* non sono «Fantasmi»; *The Conjuring* si'."""
    c = _canone_grezzo
    assert _verd(c, "Fantasmi", "movie:17979") == 0, "A Christmas Carol"
    assert _verd(c, "Fantasmi", "movie:1001865") == 0, "Scrooge: Canto di Natale"
    assert _verd(c, "Fantasmi", "movie:138843") == 1, "The Conjuring"
    pr = T.prova_del_nome("Fantasmi")
    assert pr is not None and {"christmas", "christmas eve", "scrooge", "holiday"} <= set(pr.forbid_keywords)


def test_clausola_clown_firma_stretta_e_genere(_canone_grezzo):
    """*L'ala o la coscia?* (commedia) non e' «Clown»; *Terrifier* si'."""
    c = _canone_grezzo
    assert _verd(c, "Clown", "movie:761") == 0, "L'ala o la coscia? (commedia)"
    assert _verd(c, "Clown", "movie:28971") == 0, "Luci della ribalta (commedia)"
    assert _verd(c, "Clown", "movie:420634") == 1, "Terrifier (horror)"
    pr = T.prova_del_nome("Clown")
    assert pr is not None
    assert set(pr.kws) == {"clown", "killer clown", "evil clown"}
    assert set(pr.req_genres_any) == {27, 53}


def test_clausola_commedie_natalizie_comedy_obbligatoria(_canone_grezzo):
    """*Carol* (romantico, non commedia) non e' una commedia natalizia; *C'e' post@ per te* si'."""
    from graph import strutturali as S

    c = _canone_grezzo
    assert _verd(c, "Commedie natalizie", "movie:258480") == 0, "Carol (romance, no Comedy)"
    assert _verd(c, "Commedie natalizie", "movie:331482") == 0, "Piccole donne"
    assert _verd(c, "Commedie natalizie", "movie:9489") == 1, "C'e' post@ per te"
    c_nat = [x for x in S.concetti_strutturali() if x.concept_id == "commedie_natalizie"][0]
    assert c_nat.req_genres_all == frozenset({35})
    assert c_nat.req_genres_any == frozenset()
    assert {16, 27, 53, 80, 18, 10770} <= set(c_nat.forbid_genres)


def test_clausola_zombie_vieta_la_commedia(_canone_grezzo):
    """*L'alba dei morti dementi* e *Zombieland* (commedie) non sono «Zombie»; *28 giorni dopo* si'."""
    c = _canone_grezzo
    assert _verd(c, "Zombie", "movie:747") == 0, "L'alba dei morti dementi (commedia)"
    assert _verd(c, "Zombie", "movie:19908") == 0, "Benvenuti a Zombieland (commedia)"
    assert _verd(c, "Zombie", "movie:170") == 1, "28 giorni dopo"
    pr = T.prova_del_nome("Zombie")
    assert pr is not None and 35 in set(pr.forbid_genres)


def test_clausola_commedia_satirica_vieta_spoof_e_parodia(_canone_grezzo):
    """*Scary Movie* (parodia) non e' satira; *Barbie* e *Glass Onion* si'."""
    c = _canone_grezzo
    assert _verd(c, "Commedia satirica", "movie:4247") == 0, "Scary Movie (spoof)"
    assert _verd(c, "Commedia satirica", "movie:808") == 0, "Shrek (parodia)"
    assert _verd(c, "Commedia satirica", "movie:346698") == 1, "Barbie"
    assert _verd(c, "Commedia satirica", "movie:661374") == 1, "Glass Onion"
    pr = T.prova_del_nome("Commedia satirica")
    assert pr is not None and {"spoof", "parody", "slapstick comedy"} <= set(pr.forbid_keywords)


def test_clausole_paese_ticket47_positivo_e_negativo(_canone_grezzo):
    """Le altre clausole paese del ticket 47: un positivo e un negativo reale per ognuna."""
    c = _canone_grezzo
    # Poliziesco britannico: la firma investigativa chiude 2001 e Fargo (US) e i non-investigativi
    assert _verd(c, "Poliziesco britannico", "movie:62") == 0, "2001: Odissea nello spazio"
    assert _verd(c, "Poliziesco britannico", "movie:379170") == 1, "Sherlock - L'abominevole sposa"
    # Drammi francesi: `countries={'FR'}` + `forbid CA` (Polytechnique era canadese)
    assert _verd(c, "Drammi francesi", "movie:9479") == 0, "Nightmare Before Christmas (US)"
    assert _verd(c, "Drammi francesi", "movie:147") == 1, "I 400 colpi (fr, FR)"
    # Nordic noir: Midsommar e' SE+US -> non e' nordic noir
    assert _verd(c, "Nordic noir", "movie:530385") == 0, "Midsommar (SE+US)"
    assert _verd(c, "Nordic noir", "movie:15472") == 1, "Uomini che odiano le donne (sv, SE)"
    # Thriller spagnoli
    assert _verd(c, "Thriller spagnoli", "movie:1954") == 0, "The Butterfly Effect (US)"
    assert _verd(c, "Thriller spagnoli", "movie:619264") == 1, "Il buco (es, ES)"
    # Horror giapponese: Godzilla e' kaiju, non horror
    assert _verd(c, "Horror giapponese", "movie:1678") == 0, "Godzilla (kaiju)"
    assert _verd(c, "Horror giapponese", "movie:2671") == 1, "Ring (ja, JP)"
    # Thriller coreani: Train to Busan (ko, KR) si'
    assert _verd(c, "Thriller coreani", "movie:396535") == 1, "Train to Busan"
    # K-drama romantici: una coproduzione con US non e' piu' un K-drama
    assert _verd(c, "K-drama romantici", "tv:66256") == 0, "Love in the Moonlight (KR+US)"


def test_sync_ramo_tema_etichette_g13_spente():
    """Le etichette demografiche e il nazismo non nominano piu' dal ramo `tema`."""
    from graph.clausole_g11 import VOCI_DISATTIVATE_G13

    attese = {"Dal manga", "Anime · Dal manga", "Shōnen", "Shōnen · leggeri", "Seinen",
              "Seinen · leggeri", "Shōjo", "Nazismo", "Occupazione nazista"}
    assert attese <= set(VOCI_DISATTIVATE_G13)
    valori = set(ETICHETTE_KW.values())
    assert not (attese & valori), attese & valori
    nomi_tass = {e.nome for e in T.TASSONOMIA_36}
    assert not (attese & nomi_tass), attese & nomi_tass
    # e le parole non sono piu' un predicato risolvibile
    for lab in ("Dal manga", "Shōnen", "Seinen", "Shōjo", "Nazismo", "Occupazione nazista"):
        pr = T.prova_del_nome(lab)
        assert pr is None or pr.vuota, (lab, pr)
    # le parole restano nel vocabolario delle keyword (una riga puo' essere «Nazismo» nei titoli)
    assert "nazi" not in ETICHETTE_KW and "shounen" not in ETICHETTE_KW


def test_faccette_tono_vietate_su_demografiche_e_stop_motion():
    """`Shōnen · leggeri` (P32 S) non puo' nascere: il tono non si attacca a una demografia."""
    from graph.clausole_g11 import FACCETTE_TONO_VIETATE, FACCETTE_TONO_VIETATE_KW

    assert {"Shōnen", "Shōjo", "Seinen", "Josei", "Kodomo", "Stop-motion"} <= set(FACCETTE_TONO_VIETATE)
    assert {"shounen", "shoujo", "seinen", "josei", "stop motion"} <= set(FACCETTE_TONO_VIETATE_KW)
    # il qualificatore di tono esiste ancora e non e' stato spento: e' solo vietato su quelle voci
    assert T.QUALIFICATORI_PER_LABEL["leggeri"].asse == "tono"
    assert T.QUALIFICATORI_PER_LABEL["cupi"].asse == "tono"


def test_famiglie_semantiche_chiudono_i_doppioni_del_giro12():
    """Le famiglie nuove: i doppioni che il gate del ticket 39 non vedeva (2 S + ~15 V)."""
    coppie = [
        ("Erotico", "Erotismo"),
        ("Amore gay", "Cuori infranti"),
        ("Storie lesbiche", "Relazioni lesbiche"),
        ("Girls' love", "Storie LGBTQ+"),
        ("Coming out", "Boys' Love (BL)"),
        ("Isekai", "Mondo fantastico"),
        ("Mondo fantastico", "Avventura · Mondo fantastico"),
        ("Parodie e spoof", "Demenziale · Parodia"),
        ("Dramma d'epoca", "Dramma in costume"),
    ]
    for a, b in coppie:
        assert T.famiglia_semantica(a) == T.famiglia_semantica(b), (a, b,
            T.famiglia_semantica(a), T.famiglia_semantica(b))
    # e non collassano famiglie che devono restare distinte
    assert T.famiglia_semantica("Erotismo") != T.famiglia_semantica("Dramma d'epoca")
    assert T.famiglia_semantica("Storie lesbiche") != T.famiglia_semantica("Isekai")
