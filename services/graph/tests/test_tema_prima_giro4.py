"""Test del giro 4 di `tema-prima`: la FIRMA STRUTTURALE (ticket 21).

Il problema misurato: TMDB **non** tagga i film Ghibli come `hand drawn animation`, quindi
*Animazione d'autore* — il nome piu' bello del catalogo, su Totoro/Mononoke/Airone — non era
verificabile con l'evidenza disponibile. Ma il regista (`DIR`) e lo studio (`production_companies`)
sono fatti esatti. Questi test difendono le tre cose che il ticket chiede:

  · `test_la_voce_si_verifica_anche_col_regista`
  · `test_un_regista_fuori_lista_non_conferma`
  · `test_il_sidecar_degli_studi_ha_la_forma_attesa`

piu' le due che tengono il fatto al suo posto: il fatto nomina una riga che non ha un tema, e NON
scavalca un tema di contenuto confermato.
"""
from __future__ import annotations

import json

from graph import canon as K
from graph.tassonomia import (
    TASSONOMIA_36,
    assegna_etichetta_cluster,
    confermato,
    conferme_strutturali,
    valuta_cluster,
    voce_strutturale,
    voci_con_struttura,
)

# Gli id VERI, letti dal canone con `.scratch/tema-prima/risolvi.py` (ticket 21): Miyazaki 608,
# Takahata 628, Kon 40333, Studio Ghibli 10342. Non sono inventati: sono i `DIR` e le
# `production_companies` dei titoli che il profilo vero serve in quella riga.
MIYAZAKI, TAKAHATA, KON, GHIBLI = 608, 628, 40333, 10342

_ANIMAZIONE = next(e for e in TASSONOMIA_36 if e.nome == "Animazione d'autore")


def _ev(semi_dirs, semi_comps, testa_dirs, testa_comps, **extra) -> dict:
    """Evidenza minima di una riga: la struttura dei SEMI e i fatti della TESTA servita."""
    ev = {
        "size": len(semi_dirs),
        "medium": "movie",
        "anime_pct": 0.0,
        "adult_pct": 0.0,
        "member_kws": [set() for _ in semi_dirs],     # TMDB non ha le keyword che il nome promette
        "member_dirs": list(semi_dirs),
        "member_comps": [tuple(c) for c in semi_comps],
        "languages": {},
        "countries": {},
        "repr_seeds": ["Totoro", "Mononoke", "Pioggia di ricordi"],
        "solo_watchlist": False,
        "testa_dirs": list(testa_dirs),
        "testa_comps": [tuple(c) for c in testa_comps],
    }
    ev.update(extra)
    return ev


def test_la_voce_si_verifica_anche_col_regista():
    """`Animazione d'autore` passa il suo predicato sui REGISTI, senza una sola keyword.

    E' l'accettazione del ticket 21: la riga dei film d'animazione del profilo vero (Paprika/Kon,
    La tomba delle lucciole/Takahata, Il ragazzo e l'airone/Miyazaki) non ha `hand drawn animation`
    in nessun titolo, ma il fatto c'e' in tutti e tre.
    """
    ev = _ev([KON, TAKAHATA, MIYAZAKI], [(GHIBLI,), (), (GHIBLI,)],
             [MIYAZAKI, MIYAZAKI, TAKAHATA, TAKAHATA, KON],
             [(GHIBLI,), (GHIBLI,), (GHIBLI,), (GHIBLI,), ()])
    ok, cov = valuta_cluster(ev, _ANIMAZIONE)
    assert ok, "tre registi in lista su tre membri: la voce deve passare"
    assert cov == 1.0

    # la TESTA conferma con la stessa regola di maggioranza del canale keyword
    conferme, valutabili = conferme_strutturali(
        _ANIMAZIONE, ev["testa_dirs"], ev["testa_comps"]
    )
    assert (conferme, valutabili) == (5, 5)
    assert confermato(conferme, valutabili)

    # e la gara delle voci strutturali la sceglie: e' lei che la testa prova
    voce, n, _v = voce_strutturale(ev, TASSONOMIA_36)
    assert voce is not None and voce.nome == "Animazione d'autore", voce
    assert n >= 3


def test_un_regista_fuori_lista_non_conferma():
    """Un regista che NON e' nella lista non conferma la voce: il fatto e' esatto, non elastico.

    Stessa riga, registi diversi (id veri del canone ma di altri autori): il predicato rifiuta e la
    testa non conferma. Nessun «assomiglia a un autore»: o l'id e' in lista, o non c'e' prova.
    """
    ALTRI = [525, 7467, 137427]        # Nolan, Fincher, Villeneuve: autori veri, non in questa voce
    testa_altri = ALTRI + [488, 578]            # cinque registi veri, nessuno in questa voce
    ev = _ev(ALTRI, [(), (), ()], testa_altri, [(), (), (), (), ()])
    ok, _cov = valuta_cluster(ev, _ANIMAZIONE)
    assert ok is False

    conferme, valutabili = conferme_strutturali(_ANIMAZIONE, ev["testa_dirs"], ev["testa_comps"])
    assert conferme == 0
    assert valutabili == 5, "i titoli hanno un regista: sono valutabili, e sono un NO"
    assert confermato(conferme, valutabili) is False
    assert voce_strutturale(ev, [_ANIMAZIONE])[0] is None

    # il ternario: un titolo senza regista e senza studi non e' un no, e' un'assenza
    assert conferme_strutturali(_ANIMAZIONE, [0, 0], [(), ()]) == (0, 0)
    assert confermato(0, 0) is False


def test_il_sidecar_degli_studi_ha_la_forma_attesa():
    """`graph/data/tmdb-studi.json` c'e', ha il manifest e il formato `{"movie:129": [id, ...]}`."""
    p = K.DATA / "tmdb-studi.json"
    assert p.is_file(), (
        "artefatto mancante: si rigenera con "
        "`py -3 services/graph/upstream/estrai-studi.py`"
    )
    grezzo = json.loads(p.read_text(encoding="utf-8"))
    manifest = grezzo["manifest"]
    for chiave in ("versione", "generato_da", "titoli", "titoli_con_studi", "sha256"):
        assert chiave in manifest, chiave
    assert manifest["versione"] == 1
    assert manifest["titoli"] > 70_000
    assert len(manifest["sha256"]) == 64

    studi = grezzo["studi"]
    assert len(studi) == manifest["titoli"]
    chiavi = [k for k in list(studi)[:50]]
    assert all(k.startswith(("movie:", "tv:")) for k in chiavi)
    for k in chiavi:
        v = studi[k]
        assert v is None or (isinstance(v, list) and all(isinstance(c, int) and c > 0 for c in v))
    # il caso del ticket: Totoro e' Ghibli, e Ghibli e' 10342
    assert GHIBLI in (studi.get("movie:8392") or [])

    # il lettore del canone allinea il sidecar alle RIGHE, non alle chiavi
    per_riga = K.studi()
    _keys, row_of, _n, _is_tv = K.titoli()
    assert per_riga[int(row_of["movie:8392"])] == (GHIBLI, K.studi()[int(row_of["movie:8392"])][1])
    assert all(isinstance(v, tuple) for v in list(per_riga.values())[:100])


def test_la_riga_senza_tema_prende_il_nome_dal_fatto():
    """Una riga senza tema (la «Avatar» del profilo vero) puo' avere un nome SOLO dal fatto.

    Prima del ticket 21 la riga spariva: nessuna keyword condivisa dai semi -> nessun tema -> nessun
    nome -> non servita. Se la testa prova un fatto, il nome e' verificabile come tutti gli altri.
    """
    ev = _ev([465, 466], [(), ()], [465, 466, 467, 468, 469], [(), (), (), (), ()])
    # «Blockbuster d'azione» ha Cameron (2710) e i grandi studi: qui la testa non li ha
    voce, _n, _v = voce_strutturale(ev, TASSONOMIA_36)
    assert voce is None

    BLOCKBUSTER = next(e for e in TASSONOMIA_36 if e.nome == "Blockbuster d'azione")
    testa_dirs = [2710, 2710, 488, 525, 578]           # Cameron, Cameron, Spielberg, Nolan, Scott
    ev_fatto = _ev([2710, 2710], [(574,), (574,)], testa_dirs, [(574,), (574,), (), (), ()])
    assert valuta_cluster(ev_fatto, BLOCKBUSTER)[0] is True
    nome, fonte, _c, entry = assegna_etichetta_cluster(
        ev_fatto, tassonomia=[BLOCKBUSTER], kw_idf={}, priors={}
    )
    assert nome == "Blockbuster d'azione"
    assert fonte == "tassonomia"
    assert entry is BLOCKBUSTER


def test_un_fatto_strutturale_non_scavalca_un_tema_di_contenuto():
    """Se la riga ha un tema di contenuto confermato, il nome resta quello: il fatto e' una prova
    in piu', non una promozione."""
    ev = _ev(
        [KON, TAKAHATA, MIYAZAKI], [(GHIBLI,), (), (GHIBLI,)],
        [MIYAZAKI, MIYAZAKI, TAKAHATA, TAKAHATA, KON],
        [(GHIBLI,), (GHIBLI,), (GHIBLI,), (GHIBLI,), ()],
        tema=(("dark fantasy", 5, 0, 6.0),),
        # 4/5 sul tema di contenuto: sotto il cancello del ticket 25 il nome non sarebbe piu' suo
        # e il test non starebbe piu' misurando il fatto strutturale.
        titoli_kws=[{"dark fantasy"}, {"dark fantasy"}, {"dark fantasy"}, {"dark fantasy"},
                    {"anime"}],
    )
    assert valuta_cluster(ev, _ANIMAZIONE)[0] is True      # il fatto c'e'
    nome, fonte, _c, _e = assegna_etichetta_cluster(ev, tassonomia=[_ANIMAZIONE], kw_idf={}, priors={})
    assert (nome, fonte) == ("Dark fantasy", "tema"), (nome, fonte)


def test_la_lista_curata_e_dichiarata():
    """Le voci con una prova strutturale sono DUE, e sono quelle con un'evidenza misurata.

    Il ticket 21 proponeva anche *Classici d'autore* e *Autore contemporaneo*: la misura le ha
    respinte (0 righe e 1 riga su 506 del banco, e il nome non lo danno mai). La lista e' corta
    perche' e' misurata, non per prudenza.
    """
    nomi = {e.nome for e in voci_con_struttura()}
    # TICKET 33 — la lista curata con prova strutturale si e' allargata: le due voci del ticket 21
    # restano, piu' gli studi di produzione (companies) con l'id letto dai Parquet. La verifica
    # resta quella che il ticket chiedeva: ogni voce con `directors`/`companies` e' DICHIARATA.
    assert {"Animazione d'autore", "Blockbuster d'azione"} <= nomi, nomi
    # Delle 10 voci strutturali candidate dal ticket 33 ne restano DUE (le altre 8 avevano
    # copertura zero sul banco e sono state tolte per la regola di accettazione del ticket).
    # TICKET 42: gli studi multi-genere (Marvel Studios, MAPPA, Toei, Madhouse, Blumhouse, A24,
    # Legendary, Syncopy) sono SPENTI: restano solo i due studi-autore promossi dai dati.
    assert {"Animazione Pixar"} <= nomi, nomi
    assert not ({"Marvel Studios", "A24", "Blumhouse", "Anime MAPPA", "Anime Toei"} & nomi), nomi
    for voce in voci_con_struttura():
        assert voce.directors or voce.companies
        assert all(int(x) > 0 for x in (voce.directors or ()))
        assert all(int(x) > 0 for x in (voce.companies or ()))
