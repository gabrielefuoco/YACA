"""test_tema_prima_giro15.py — il difetto `sh.anime` stantio (G15-3, ticket 52).

`_filtra_riga_12` ricostruisce la testa della riga: prima `sh.anime` restava quello scritto da
`_nomina`/`_fonde_due_righe` (o quello di prima del filtro), e una riga poteva uscire col prefisso
di formato «Anime ·» e `anime=False` nel dump, con il gate esatto che rifiutava i suoi titoli
(P32 series «Anime · Mondo fantastico», 33 FALSE, esposto dalla V1 del giro 14). Il fix rilegge
`sh.anime` dalla testa servita, e se lo strato e' cambiato e il nome non conferma piu' la riga esce.

  · `test_anime_della_riga_e_quello_della_testa_servita` — (a) definizione di strato, (b) il nome
    «Anime · Magia» conferma con lo strato stantio e non con quello riletto dalla testa,
    (c) end-to-end su un profilo vero: `sh.anime` == `strato_riga(testa)` su ogni riga servita.
"""
from __future__ import annotations

import pathlib

import pytest

from graph import canon as K
from graph import interessi as I
from graph import tassonomia as T

ROOT = pathlib.Path(__file__).resolve().parents[3]
INTERESSI = ROOT / "services" / "graph" / "interessi.py"
TASSONOMIA = ROOT / "services" / "graph" / "tassonomia.py"


def test_anime_della_riga_e_quello_della_testa_servita():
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
