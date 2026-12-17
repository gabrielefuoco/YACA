"""test_tema_prima_giro15.py — i test del ticket 52 (sinonimi SOLO per i semi orfani) e del
difetto `sh.anime` stantio (G15-3).

Il ticket 51 (giro 14) aveva misurato due varianti e le aveva respinte entrambe: V1 = sinonimi in
tutta la generazione (-78 righe, -4 semi del profilo vero), V2 = sinonimi anche nel gate del nome
(4.350 FALSE). Il ticket 52 restringe l'ambito: i sinonimi del grafo (`data/kw-sinonimi.json`)
valgono **solo** per i semi ORFANI (Stadio A/B/C di `interessi.scaffali`); righe servite, nomi,
famiglie e gate restano ESATTI. Il flag unico resta `KW_SINONIMI_ATTIVO`, default spento.

  · `test_ambito_unico_dei_sinonimi` — guardia di sorgente: la matrice coi sinonimi si costruisce
    in UN punto solo (`_carica_tfidf_keywords_gen`), e i punti che il ticket 52 vieta
    (`clusters()`, `_kw_pre`, `prova_del_nome`) non la chiamano; `KW_SINONIMI_GATE` non esiste.
  · `test_gate_del_nome_esatto_col_flag_acceso` — `prova_del_nome` da' le stesse keyword col flag
    spento e acceso: il sinonimo non entra nella firma del nome.
  · `test_stadio_a_il_sinonimo_del_seme_conferma_il_nome_ospite` — la regola dello Stadio A resa
    esplicita su due titoli veri: *Witch Hat Atelier* (`seinen`) non conferma «Isekai · Magia»
    con le keyword esatte, la conferma con i sinonimi (`seinen` -> `isekai`).
  · `test_anime_della_riga_e_quello_della_testa_servita` — G15-3: `sh.anime` e' quello che si
    legge dalla TESTA SERVIITA (`strato_riga`), e il nome «Anime · ...» che non regge piu' su
    quella testa non e' confermato (era la porta dei 33 FALSE di P32 nel giro 14).
"""
from __future__ import annotations

import pathlib

import pytest

from graph import canon as K
from graph import interessi as I
from graph import parametri as P
from graph import tassonomia as T

ROOT = pathlib.Path(__file__).resolve().parents[3]
INTERESSI = ROOT / "services" / "graph" / "interessi.py"
TASSONOMIA = ROOT / "services" / "graph" / "tassonomia.py"


@pytest.fixture()
def _flag():
    """Ripristina il flag e svuota le cache di espansione (nessuna fuga fra i test)."""
    prima = bool(getattr(P, "KW_SINONIMI_ATTIVO", False))
    P.KW_SINONIMI_ATTIVO = False
    I.reset_cache_sinonimi()
    yield
    P.KW_SINONIMI_ATTIVO = prima
    I.reset_cache_sinonimi()


def test_ambito_unico_dei_sinonimi(_flag):
    """I sinonimi entrano in UN punto solo (la matrice dei semi orfani) e da nessun altro."""
    src = INTERESSI.read_text(encoding="utf-8")
    # `_carica_tfidf_keywords_gen` = la definizione + UNA chiamata (dentro `scaffali`, il blocco
    # `_Xgen_seme` che serve Stadio A/B/C). Se qualcuno la rimette in `clusters()` o in `_kw_pre`
    # (la V1 del giro 14) questo test cade.
    assert src.count("_carica_tfidf_keywords_gen") == 2
    assert "kw_tuple = _carica_tfidf_keywords()" in src
    assert "_kw_pre = _carica_tfidf_keywords()" in src
    assert "_car_p = _carica_tfidf_keywords()" in src
    # il gate del nome non espande niente: `prova_del_nome` non chiama `espandi_sinonimi`
    tsrc = TASSONOMIA.read_text(encoding="utf-8")
    corpo = tsrc[tsrc.index("def prova_del_nome("): tsrc.index("def _norm_paesi(")]
    assert "espandi_sinonimi" not in corpo
    assert not hasattr(P, "KW_SINONIMI_GATE")
    assert P.KW_SINONIMI_ATTIVO is False


def test_gate_del_nome_esatto_col_flag_acceso(_flag):
    """Col flag acceso il predicato del nome e' lo stesso di prima: nessun sinonimo nella firma."""
    nomi = ["Film noir", "Isekai", "Magia", "Medical drama", "Anime · Mondo fantastico"]
    P.KW_SINONIMI_ATTIVO = False
    prima = {}
    for n in nomi:
        for parte in T.parti_del_nome(n):
            pr = T.prova_del_nome(parte)
            if pr is not None:
                prima[parte] = frozenset(pr.kws)
    assert prima["Film noir"] == frozenset({"film noir"})
    P.KW_SINONIMI_ATTIVO = True
    for parte, kws in prima.items():
        pr = T.prova_del_nome(parte)
        assert pr is not None and frozenset(pr.kws) == kws, parte
    # il sinonimo esiste nell'artefatto ma non tocca il gate
    assert "film noir" in T.espandi_sinonimi({"black and white"})
    assert frozenset(T.prova_del_nome("Film noir").kws) == frozenset({"film noir"})


def test_stadio_a_il_sinonimo_del_seme_conferma_il_nome_ospite(_flag):
    """LA REGOLA DELLO STADIO A: il seme orfano conferma il nome della riga ospite coi sinonimi.

    *Witch Hat Atelier* (`tv:196950`) porta `magic` e `seinen`, non `isekai`: con le keyword
    esatte non conferma «Isekai · Magia» (0), con i sinonimi si' (`seinen` -> `isekai`). E' anche
    la prova del rumore del cluster: il sinonimo e' sbagliato (non e' un isekai).
    """
    names, X = I._carica_tfidf_keywords()
    _keys, row_of, _n, _is_tv = K.titoli()
    meta = K.metadati()
    r = int(row_of["tv:196950"])
    kw = I._get_member_kws(r, names, X)
    assert "magic" in kw and "seinen" in kw and "isekai" not in kw

    def _cn(kws: set[str]) -> int:
        return int(T.conferme_del_nome(
            "Isekai · Magia", [kws], [0], [set()],
            [int(meta["ANNO"][r])], [float("nan")], [int(meta["GENRE_MASK"][r])],
            [bool(meta["ADULTO"][r])],
            ammetti_animazione=True,          # la riga ospite e' anime: head anime (>= 80%)
            testa_anime=[bool(meta["ANIME"][r])], testa_lingue=["ja"], testa_paesi=[("JP",)],
        ).conferme)

    assert _cn(kw) == 0                       # esatto: il seme non conferma il nome
    P.KW_SINONIMI_ATTIVO = True
    kw_sin = set(T.espandi_sinonimi(kw))
    assert "isekai" in kw_sin                 # il sinonimo arriva dal cluster L1
    assert _cn(kw_sin) == 1                   # con i sinonimi: verdetto 1 (Stadio A)


def test_anime_della_riga_e_quello_della_testa_servita(_flag):
    """G15-3 — `sh.anime` si legge dalla TESTA SERVIITA, e un nome «Anime · ...» cade con lui.

    `_filtra_riga_12` ricostruisce la testa: prima `sh.anime` restava quello di prima del filtro (o
    quello scritto da `_fonde_due_righe` sulla testa vecchia) e la riga usciva col prefisso di
    formato «Anime ·» e `anime=False` nel dump, con il gate esatto che rifiutava i suoi titoli
    (P32 series «Anime · Mondo fantastico», 33 FALSE, esposto dalla V1 del giro 14).
    """
    meta = K.metadati()
    _keys, row_of, _n, _is_tv = K.titoli()
    # (a) la definizione di strato: 2 anime su 5 in testa = riga live (la quota e' 0.80)
    anime = meta["ANIME"]
    # righe canoniche: due titoli anime veri e tre live-action veri (presi dal canone)
    rows_an = [int(r) for r in row_of.values() if bool(anime[int(r)])][:2]
    rows_live = [int(r) for r in row_of.values() if not bool(anime[int(r)])][:3]
    assert len(rows_an) == 2 and len(rows_live) == 3
    chiave, is_anime = T.strato_riga("series", rows_an + rows_live, anime)
    assert chiave == "series_live" and is_anime is False

    # (b) il nome «Anime · Magia» su un titolo anime conferma SOLO se lo strato dichiarato e'
    #     anime: con `sh.anime` stantio (True) passa, con quello vero (False) no.
    names, X = I._carica_tfidf_keywords()
    r_an = int(row_of["tv:196950"])          # Witch Hat Atelier: `anime` + `magic`, ja/JP
    assert bool(anime[r_an]) is True
    kw = I._get_member_kws(r_an, names, X)
    assert "anime" in kw and "magic" in kw

    def _cn(ammetti: bool | None) -> int:
        return int(T.conferme_del_nome(
            "Anime · Magia", [kw], [0], [set()],
            [int(meta["ANNO"][r_an])], [float("nan")], [int(meta["GENRE_MASK"][r_an])],
            [bool(meta["ADULTO"][r_an])],
            ammetti_animazione=ammetti,
            testa_anime=[bool(anime[r_an])],
        ).conferme)

    assert _cn(True) == 1        # strato stantio: il nome regge
    assert _cn(None) == 0        # strato riletto dalla testa (live): il nome non regge piu'

    # (c) end-to-end: su un profilo vero nessuna riga servita esce con un `anime` diverso da
    #     quello della propria testa (la invariante che il fix rende vera per costruzione).
    from graph.interessi import scaffali
    from graph.runtime import Engine
    from conftest import richiedi_storia

    engine = Engine.carica_transizione(pota=16)
    k, righe, plays, eta = richiedi_storia("warnok")
    semi = [{"key": k[i], "plays": plays[i], "eta_giorni": eta[i]} for i in range(len(k))]
    for sh in scaffali(engine, semi, n=6):
        if getattr(sh, "is_miniriga", False) or not sh.titoli:
            continue
        head = [int(rr) for t in sh.titoli[:5]
                if (rr := engine.row_of.get(str((t or {}).get("key") or ""))) is not None]
        if not head:
            continue
        _ch, atteso = T.strato_riga(sh.medium, head, anime)
        assert bool(sh.anime) is bool(atteso), f"riga «{sh.nome}»: anime={sh.anime} testa={atteso}"
