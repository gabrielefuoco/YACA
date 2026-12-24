"""test_servizio_scaffali.py — Collaudo dell'endpoint POST /scaffali (Ticket 08 / V45).

Verifiche coperte:
1. Richiesta valida con profilo lungo (warnok) restituisce 200 con 8 scaffali qualificati;
2. Semi vuoti restituisce 200 con lista scaffali vuota e statistiche a zero (non un errore);
3. Corpo o campi malformati restituiscono 400 con messaggio esplicito;
4. Chiave sconosciuta nel dizionario del seme (es. 'play' invece di 'plays') viene RIFIUTATA con 400;
5. Artefatto mancante (transizione o vicini) restituisce 503 (monkeypatch del percorso);
6. Schema della risposta rigoroso: asserzione esatta sulle chiavi di primo livello, statistiche,
   scaffale, semi_rappresentativi, semi_membri e titoli;
7. Chiamata end-to-end su socket HTTP in-process.
"""
from __future__ import annotations

import http.client
import json
import threading
import time
from pathlib import Path
from typing import Any

import pytest

from graph import canon as K
from graph import servizio
from conftest import richiedi_storia


def _semi_da_trakt(utente: str) -> list[dict[str, Any]]:
    """I semi di un utente Trakt tramite `conftest.richiedi_storia` (cache reale o fixture sintetico)."""
    chiavi, _, plays, eta = richiedi_storia(utente)
    return [
        {"key": str(k), "plays": float(pl), "eta_giorni": float(et)}
        for k, pl, et in zip(chiavi, plays, eta)
    ]


@pytest.fixture(autouse=True)
def clean_v45_singletons():
    """Assicura che lo stato dei singleton sia pulito tra i test."""
    yield
    servizio.reset_singletons_v45()


@pytest.fixture(scope="module")
def warnok_seeds() -> list[dict[str, Any]]:
    return _semi_da_trakt("warnok")


@pytest.fixture(scope="module")
def carverclan_seeds() -> list[dict[str, Any]]:
    return _semi_da_trakt("carverclan")


@pytest.fixture(scope="module")
def sangam456_seeds() -> list[dict[str, Any]]:
    return _semi_da_trakt("sangam456")


# ------------------------------------------------------------------------------
# 1. Profilo lungo -> 200 con scaffali qualificati (fino a 16 con controparti)
# ------------------------------------------------------------------------------
def test_profilo_lungo_restituisce_200_con_16_scaffali(warnok_seeds):
    status, res = servizio.esegui_scaffali({"semi": warnok_seeds, "n": 8})

    assert status == 200
    assert res["ok"] is True
    assert res["contratto_versione"] == 2
    n_righe = len(res["scaffali"])
    # TICKET 48 (G13-2): il profilo sintetico perde la riga anime `Fantasy · Shōnen`
    # (l'etichetta demografica e' spenta) -> 3 righe, non 4.
    assert 3 <= n_righe <= 16

    stat = res["statistiche"]
    assert stat["semi_totali"] == len(warnok_seeds)
    assert stat["semi_coperti"] > 0
    assert stat["righe"] == n_righe

    # Verifica ordinamento slot 1..n_righe
    slots = [s["slot"] for s in res["scaffali"]]
    assert slots == list(range(1, n_righe + 1))


def test_seme_fuori_canone_viene_nominato(warnok_seeds, capsys):
    """Un titolo fuori canone non sparisce piu' in silenzio: lo dice la risposta, lo dice il log.

    Prima di questo test il seme fuori canone veniva contato e poi buttato via: chi guarda solo
    titoli nuovi riceveva scaffali senza sapere perche' il suo titolo non avesse seminato niente.
    """
    fuori = "movie:1751701"  # «After Impact» (2026), verificato fuori dal canone V45
    semi = list(warnok_seeds) + [{"key": fuori, "plays": 1}]

    status, res = servizio.esegui_scaffali({"semi": semi, "n": 8})

    assert status == 200
    # il contratto normale non si allarga: `statistiche` resta quello di sempre
    assert set(res["statistiche"].keys()) == {"semi_totali", "semi_coperti", "righe"}
    # la diagnostica compare solo quando c'e' uno scarto, e lo NOMINA
    assert res["diagnostica"]["semi_fuori_canone"] == 1
    assert res["diagnostica"]["semi_scartati"] == [fuori]
    # il contatore del giorno lo registra come film
    assert servizio._SCARTI_GIORNO["film"] >= 1

    err = capsys.readouterr().err
    assert fuori in err, "il log deve nominare il titolo scartato, non solo contarli"


def test_senza_scarti_nessuna_diagnostica(warnok_seeds):
    """Con soli titoli in canone la chiave non compare: assente = nessuno scarto."""
    status, res = servizio.esegui_scaffali({"semi": warnok_seeds, "n": 8})
    assert status == 200
    assert "diagnostica" not in res


def test_filtro_anime_only_toglie_i_non_anime(warnok_seeds):
    """`opzioni.filtri.anime` deve arrivare al servizio e agire sui TITOLI.

    Il difetto che questo test chiude: in modalità Anime il client mandava `only` e il servizio
    leggeva solo `filtri.kids`, quindi uscivano scaffali di film live-action («Perché hai visto
    Oppenheimer») con venti titoli su venti non anime.
    """
    status, res = servizio.esegui_scaffali(
        {"semi": warnok_seeds, "n": 8, "opzioni": {"filtri": {"anime": "only"}}}
    )
    assert status == 200
    for scaffale in res["scaffali"]:
        assert scaffale["titoli"], "uno scaffale senza titoli non va dichiarato"
        for t in scaffale["titoli"]:
            assert t["anime"] is True, f"{t['key']} non è anime ma è stato servito con filtro only"


def test_filtro_anime_exclude_toglie_gli_anime(warnok_seeds):
    status, res = servizio.esegui_scaffali(
        {"semi": warnok_seeds, "n": 8, "opzioni": {"filtri": {"anime": "exclude"}}}
    )
    assert status == 200
    for scaffale in res["scaffali"]:
        for t in scaffale["titoli"]:
            assert t["anime"] is False, f"{t['key']} è anime ma è stato servito con filtro exclude"


def test_filtro_kids_toglie_i_titoli_non_ammessi(warnok_seeds):
    """Con `kids` nessuno scaffale servito deve contenere un titolo fuori dalla blacklist.

    Prima `kids` era solo una guardia (503 se la blacklist mancava), mai un filtro sui titoli:
    con un seme adulto uscivano sessanta titoli, anche vietati.
    """
    status, res = servizio.esegui_scaffali({"semi": warnok_seeds, "n": 8, "kids": True})
    assert status == 200
    engine = servizio.get_engine_v45()
    ammessi = engine.kids_ok
    for scaffale in res["scaffali"]:
        for t in scaffale["titoli"]:
            riga = engine.row_of[t["key"]]
            assert bool(ammessi[riga]) is True, f"{t['key']} non è ammesso in modalità bambini"


def test_filtro_anime_assente_non_tocca_niente(warnok_seeds):
    """Senza filtro la risposta resta quella di sempre: il filtro non deve cambiare il caso normale."""
    status, res = servizio.esegui_scaffali({"semi": warnok_seeds, "n": 8})
    assert status == 200
    # TICKET 48: 3 righe sul profilo sintetico (vedi test_profilo_lungo...)
    assert 3 <= len(res["scaffali"]) <= 16


# ------------------------------------------------------------------------------
# 2. Semi vuoti -> 200 con lista vuota
# ------------------------------------------------------------------------------
def test_semi_vuoti_restituisce_200_lista_vuota():
    status, res = servizio.esegui_scaffali({"semi": []})

    assert status == 200
    assert res["ok"] is True
    assert res["contratto_versione"] == 2
    assert res["scaffali"] == []
    assert res["statistiche"] == {
        "semi_totali": 0,
        "semi_coperti": 0,
        "righe": 0,
    }


# ------------------------------------------------------------------------------
# 3. Corpo malformato -> 400
# ------------------------------------------------------------------------------
@pytest.mark.parametrize(
    "corpo_malformato",
    [
        "non-un-dizionario",
        [],
        123,
        {"semi": "non-una-lista"},
        {"semi": [123]},  # elemento non dizionario
        {"semi": [{"medium": "movie"}]},  # manca key o tmdbId
        {"semi": [{"key": "chiave_senza_due_punti"}]},
        {"semi": [{"key": "book:123"}]},  # prefisso sconosciuto
        {"semi": [{"tmdbId": "non_numero", "medium": "movie"}]},
        {"semi": [{"tmdbId": 123}]},  # manca medium quando si passa tmdbId
        {"semi": [{"key": "movie:603", "medium": "invalid_medium"}]},
        {"semi": [{"key": "movie:603", "plays": -1.0}]},
        {"semi": [{"key": "movie:603", "frazione": 1.5}]},
        {"semi": [{"key": "movie:603", "eta_giorni": -10}]},
        {"semi": [{"key": "movie:603", "watched": "not_bool"}]},
        {"semi": [{"key": "movie:603", "library_only": "not_bool"}]},
        {"semi": [{"key": "movie:603", "tipo": 123}]},
        {"semi": [{"key": "movie:603", "tipi": 123}]},
        {"semi": [], "medium": "game"},
        {"semi": [], "n": 0},
        {"semi": [], "n": -5},
        {"semi": [], "esclusi": "non-una-lista"},
        {"semi": [], "esclusi": [None]},
    ],
)
def test_corpo_malformato_restituisce_400(corpo_malformato):
    status, res = servizio.esegui_scaffali(corpo_malformato)
    assert status == 400
    assert res["ok"] is False
    assert "errore" in res
    assert isinstance(res["errore"], str)


# ------------------------------------------------------------------------------
# 4. Chiave sconosciuta nel seme -> 400 (bug 'play' vs 'plays')
# ------------------------------------------------------------------------------
def test_chiave_seme_sconosciuta_restituisce_400():
    # 'play' invece di 'plays'
    status, res = servizio.esegui_scaffali({
        "semi": [{"key": "movie:603", "play": 2.0}]
    })
    assert status == 400
    assert res["ok"] is False
    assert "chiave non riconosciuta nel seme" in res["errore"]
    assert "play" in res["errore"]

    # Altra chiave ignota casuale
    status2, res2 = servizio.esegui_scaffali({
        "semi": [{"key": "movie:603", "unsupported_field": True}]
    })
    assert status2 == 400
    assert res2["ok"] is False
    assert "unsupported_field" in res2["errore"]


# ------------------------------------------------------------------------------
# ------------------------------------------------------------------------------
# 5. Artefatti mancanti -> 503 fail-fast esplicito
# ------------------------------------------------------------------------------
def test_artefatto_transizione_mancante_restituisce_503(monkeypatch):
    servizio.reset_singletons_v45()
    monkeypatch.setattr(servizio, "TRANSIZIONE_PATH", Path("/percorso/inesistente/transizione.npz"))
    monkeypatch.delenv("V45_TRANSIZIONE_PATH", raising=False)

    # Verifica su /scaffali
    status, res = servizio.esegui_scaffali({
        "semi": [{"key": "movie:603", "plays": 1.0}]
    })
    assert status == 503
    assert res["ok"] is False
    assert "transizione-pota16.npz" in res["errore"]
    assert "graph.runtime.prepara --pota 16" in res["errore"]



def test_artefatto_vicini_mancante_restituisce_503(monkeypatch):
    servizio.reset_singletons_v45()
    monkeypatch.setattr(servizio, "VICINI_PATH", Path("/percorso/inesistente/vicini.npz"))
    monkeypatch.delenv("V45_VICINI_PATH", raising=False)

    status, res = servizio.esegui_scaffali({
        "semi": [{"key": "movie:603", "plays": 1.0}]
    })
    assert status == 503
    assert res["ok"] is False
    assert "vicini-top100.npz" in res["errore"]
    assert "graph.runtime.prepara --target vicini" in res["errore"]


def test_artefatto_assi_mancante_restituisce_503(monkeypatch):
    servizio.reset_singletons_v45()
    monkeypatch.setattr(servizio, "ASSI_PATH", Path("/percorso/inesistente/assi.npz"))
    monkeypatch.delenv("ASSI_CANONE_PATH", raising=False)

    status, res = servizio.esegui_scaffali({
        "semi": [{"key": "movie:603", "plays": 1.0}]
    })
    assert status == 503
    assert res["ok"] is False
    assert "assi-canone.npz" in res["errore"]
    assert "graph.assi --build" in res["errore"]


def test_tassonomia_mancante_health_segnala_warning_e_scaffali_degradano_200(monkeypatch, warnok_seeds, tmp_path):
    """Verifica che l'assenza dell'artefatto tassonomia (kw-tfidf):
    1. /scaffali continui a restituire 200 con le etichette degradate («Perché hai visto ...»);
    2. /health segnali chiaramente l'artefatto come mancante (present=False, sha=None);
    3. Il warning di startup nomini esplicitamente il file e la frase contrattuale
       «senza questo artefatto nessuno scaffale riceve un nome: tutti ricadono su “Perché hai visto”».
    """
    non_existent_dir = tmp_path / "kw_non_esiste"
    monkeypatch.setenv("KW_TFIDF_DIR", str(non_existent_dir))
    servizio.reset_singletons_v45()

    # 1. Health check segnala assenza
    payload = servizio.costruisci_health_payload()
    entry = payload["artefatti"]["tassonomia"]
    assert entry["present"] is False
    assert entry["loaded"] is False
    assert entry["sha"] is None
    assert "tfidf.npz" in entry["path"]

    # 2. Startup warning nomina il file e include la frase di contratto
    warnings: list[str] = []
    servizio.verifica_startup_e_avvertimenti(logger_fn=lambda msg, *a, **kw: warnings.append(msg))
    testo_warnings = "\n".join(warnings)
    assert "senza questo artefatto nessuno scaffale riceve un nome: tutti ricadono su “Perché hai visto”" in testo_warnings
    assert "tfidf.npz" in testo_warnings

    # 3. /scaffali risponde 200 con etichette degradate (nessun 503)
    status, res = servizio.esegui_scaffali({"semi": warnok_seeds})
    assert status == 200
    assert res["ok"] is True
    assert len(res["scaffali"]) > 0
    # Le DUE forme dell'astensione sono quelle di `tassonomia._format_fallback`: «Perché hai visto»
    # e «Altri come». Dal ticket 27 le mini-righe «Perché hai visto X» sono spente sui profili
    # caldi, quindi la degradazione si legge sulla seconda forma.
    degradati = [s for s in res["scaffali"]
                 if s["nome"].startswith(("Perché hai visto", "Altri come"))]
    assert len(degradati) > 0, "Almeno uno scaffale doveva degradare all'astensione"


def test_health_artefatti_presenti_in_layout_locale():
    p_trans = servizio.risolvi_percorso_transizione()
    p_vicini = servizio.risolvi_percorso_vicini()
    p_assi = servizio.risolvi_percorso_assi()
    p_vocab, p_tfidf = servizio.risolvi_percorso_kw_tfidf()

    if not (p_trans.is_file() and p_vicini.is_file() and p_assi.is_file() and p_vocab.is_file() and p_tfidf.is_file()):
        pytest.skip(
            f"Artefatti non presenti nel layout locale (trans: {p_trans.is_file()}, "
            f"vicini: {p_vicini.is_file()}, assi: {p_assi.is_file()}, kw: {p_tfidf.is_file()})"
        )

    # Carica i singletons
    eng = servizio.get_engine_v45()
    w_aff = servizio.get_vicini_affinita()
    servizio.get_assi_canone()
    from graph import interessi as I
    I._carica_tfidf_keywords()

    payload = servizio.costruisci_health_payload(engine=eng, w_aff=w_aff)

    # 1. Contratto base client
    assert payload["ok"] is True
    assert payload["contratto"] == 1
    assert "versioni" in payload
    assert isinstance(payload["versioni"]["artefatto"], str)
    assert isinstance(payload["versioni"]["ricetta"], str)

    # 2. Monitoraggio per-artefatto
    arts = payload["artefatti"]
    assert set(arts.keys()) == {"transizione", "vicini", "assi", "grafo_v45", "tassonomia", "blacklist"}

    for nome in ("transizione", "vicini", "assi", "tassonomia", "blacklist"):
        entry = arts[nome]
        assert entry["present"] is True
        assert entry["loaded"] is True
        assert isinstance(entry["path"], str)
        assert len(entry["path"]) > 0
        assert isinstance(entry["sha"], str)
        assert 8 <= len(entry["sha"]) <= 16  # short sha
        assert entry["provenance"] == entry["sha"]

    assert arts["grafo_v45"]["loaded"] is False
    assert "note" in arts["grafo_v45"]


def test_health_chiamata_http_su_socket():
    p_trans = servizio.risolvi_percorso_transizione()
    p_vicini = servizio.risolvi_percorso_vicini()
    p_assi = servizio.risolvi_percorso_assi()

    if not (p_trans.is_file() and p_vicini.is_file() and p_assi.is_file()):
        pytest.skip("Artefatti non presenti nel layout locale per test socket /health")

    server, _ = servizio.crea_server(host="127.0.0.1", port=0, carica_motore=True)
    port = server.server_address[1]
    th = threading.Thread(target=server.serve_forever, daemon=True)
    th.start()

    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    conn.request("GET", "/health")
    resp = conn.getresponse()
    data = json.loads(resp.read().decode("utf-8"))
    conn.close()

    server.shutdown()
    server.server_close()

    assert resp.status == 200
    assert data["ok"] is True
    assert "artefatti" in data
    assert data["artefatti"]["transizione"]["loaded"] is True
    assert data["artefatti"]["vicini"]["loaded"] is True
    assert data["artefatti"]["assi"]["loaded"] is True
    assert data["artefatti"]["tassonomia"]["present"] is True
    assert data["artefatti"]["tassonomia"]["loaded"] is True


# ------------------------------------------------------------------------------
# 6. Schema esatto della risposta (blocco anti-regressione)
# ------------------------------------------------------------------------------
def test_schema_risposta_esatto(sangam456_seeds):
    status, res = servizio.esegui_scaffali({"semi": sangam456_seeds})
    assert status == 200

    # 1. Chiavi di primo livello ESATTE
    # `versioni` è stata aggiunta dal ticket 01 della mappa grafo-v2 (09/12/2026): il client Node la
    # usa nella chiave della cache degli scaffali, e senza di lei doveva ricadere su una cache di
    # 60 s che può essere disallineata rispetto alla risposta appena ricevuta. È un campo in più:
    # `contratto_versione` resta 2, e questa lista resta il blocco anti-regressione.
    assert set(res.keys()) == {"ok", "contratto_versione", "versioni", "scaffali", "statistiche"}
    assert res["ok"] is True
    assert res["contratto_versione"] == 2
    assert set(res["versioni"].keys()) == {"artefatto", "ricetta"}

    # 2. Chiavi di statistiche ESATTE
    assert set(res["statistiche"].keys()) == {"semi_totali", "semi_coperti", "righe"}
    assert isinstance(res["statistiche"]["semi_totali"], int)
    assert isinstance(res["statistiche"]["semi_coperti"], int)
    assert isinstance(res["statistiche"]["righe"], int)

    # 3. Chiavi dello scaffale ESATTE
    assert len(res["scaffali"]) > 0
    EXPECTED_SHELF_KEYS = {
        "catalog_id",
        "nome",
        "nome_display",
        "nome_fonte",
        "confidenza",
        "medium",
        "anime",
        "solo_watchlist",
        "slot",
        "seme_forte",
        "semi_rappresentativi",
        "semi_membri",
        "titoli",
    }
    EXPECTED_REP_KEYS = {"titolo", "anno", "tmdbId", "plays", "eta_giorni"}
    # `anime` è stato aggiunto col ticket 26: il flag viaggia col titolo, non solo con lo scaffale.
    # Senza, il client filtrava gli scaffali anime con `isItemAnime` e scartava tutti i titoli —
    # un catalogo dichiarato e vuoto.
    EXPECTED_TITLE_KEYS = {"key", "tmdbId", "medium", "punteggio", "anime"}
    EXPECTED_MEMBER_KEYS = {"titolo", "anno", "tmdbId", "medium"}

    for sh in res["scaffali"]:
        assert set(sh.keys()) == EXPECTED_SHELF_KEYS
        assert isinstance(sh["catalog_id"], str)
        assert isinstance(sh["nome"], str)
        assert isinstance(sh["nome_display"], str)
        assert isinstance(sh["nome_fonte"], str)
        assert isinstance(sh["confidenza"], float)
        assert isinstance(sh["medium"], str)
        assert isinstance(sh["anime"], bool)
        assert isinstance(sh["solo_watchlist"], bool)
        assert isinstance(sh["slot"], int)
        assert sh["seme_forte"] is None or isinstance(sh["seme_forte"], int)
        assert isinstance(sh["semi_rappresentativi"], list)
        assert isinstance(sh["semi_membri"], list)
        assert isinstance(sh["titoli"], list)

        # 4. Chiavi di ciascun semi_rappresentativi ESATTE
        for sr in sh["semi_rappresentativi"]:
            assert set(sr.keys()) == EXPECTED_REP_KEYS
            assert isinstance(sr["titolo"], str)
            assert isinstance(sr["anno"], int)
            assert isinstance(sr["tmdbId"], int)
            assert isinstance(sr["plays"], float)
            assert isinstance(sr["eta_giorni"], float)

        # 5. Chiavi di ciascun semi_membri ESATTE
        for sm in sh["semi_membri"]:
            assert set(sm.keys()) == EXPECTED_MEMBER_KEYS
            assert isinstance(sm["titolo"], str)
            assert isinstance(sm["anno"], int)
            assert isinstance(sm["tmdbId"], int)
            assert isinstance(sm["medium"], str)

        # 6. Chiavi di ciascun titolo raccomandato ESATTE
        for t in sh["titoli"]:
            assert set(t.keys()) == EXPECTED_TITLE_KEYS
            assert isinstance(t["key"], str)
            assert isinstance(t["tmdbId"], int)
            assert isinstance(t["medium"], str)
            assert isinstance(t["punteggio"], float)


# ------------------------------------------------------------------------------
# 7. Omogeneità rigorosa del medium per riga (senza eccezioni)
# ------------------------------------------------------------------------------
def test_omogeneita_rigorosa_medium_nessuna_eccezione(warnok_seeds):
    status, res = servizio.esegui_scaffali({"semi": warnok_seeds, "n": 8})
    assert status == 200
    assert len(res["scaffali"]) > 0

    engine = servizio.get_engine_v45()

    for sh in res["scaffali"]:
        m_row = sh["medium"]
        for rep in sh["semi_rappresentativi"]:
            pref = "tv" if m_row == "series" else "movie"
            k = f"{pref}:{rep['tmdbId']}"
            assert k in engine.row_of, f"Seme rappresentativo {k} non trovato nel canone per riga {m_row}"
        for memb in sh["semi_membri"]:
            assert memb["medium"] == m_row, f"Seme membro {memb} ha medium misto rispetto a riga {m_row}"
        for cand in sh["titoli"]:
            assert cand["medium"] == m_row, f"Titolo raccomandato {cand} medium errato in riga {m_row}"


# ------------------------------------------------------------------------------
# 8. GAP 3: Profili minuscoli tornano a servire righe (carverclan = 4 righe)
# ------------------------------------------------------------------------------
def test_profilo_corto_serve_scaffali(carverclan_seeds):
    status, res = servizio.esegui_scaffali({"semi": carverclan_seeds})
    assert status == 200
    assert res["ok"] is True
    assert res["contratto_versione"] == 2
    # carverclan: 2 scaffali base + 2 controparti ammesse, PIÙ le righe della passata residua.
    # Il contratto è «almeno le 2 base con le loro controparti», non un numero esatto: i semi che il
    # floor adattivo scartava ora producono una riga (o vengono accorpati a una esistente), e la
    # copertura dei semi sale di conseguenza.
    # TICKET 48: 3 righe sul profilo sintetico (l'etichetta demografica non nomina piu')
    assert len(res["scaffali"]) >= 3
    assert res["statistiche"]["semi_totali"] == len(carverclan_seeds)
    assert res["statistiche"]["semi_coperti"] >= 4
    assert res["statistiche"]["righe"] == len(res["scaffali"])
    # L'invariante che conta dopo il Ticket 07: una riga CON NOME tassonomico o non ha membri propri
    # (è la controparte di un altro medium) o ha almeno `TASSONOMIA_MIN_MEMBRI` (= 2) membri e
    # confidenza >= 0.80 dal test binomiale calibrato.
    from graph import parametri as _P
    for s in res["scaffali"]:
        if s["nome_fonte"] == "tassonomia" and s["semi_membri"]:
            assert len(s["semi_membri"]) >= int(_P.TASSONOMIA_MIN_MEMBRI), (
                f"riga con nome tassonomico e {len(s['semi_membri'])} membri: {s['nome']}")
            assert s["confidenza"] >= float(_P.TASSONOMIA_CONF_MIN)

    # Verifica omogeneità rigorosa del medium
    for sh in res["scaffali"]:
        m_row = sh["medium"]
        for memb in sh["semi_membri"]:
            assert memb["medium"] == m_row
        for cand in sh["titoli"]:
            assert cand["medium"] == m_row
        # TICKET 34 — la riga non e' piu' lunga 20-60 titoli: la testa e' il prefisso ottimo
        # `L*` (>= `L_OTT_MIN` = 8) piu' la coda dei soli TRUE. Il minimo del contratto e' L_OTT_MIN.
        assert int(_P.L_OTT_MIN) <= len(sh["titoli"]) <= 60


# ------------------------------------------------------------------------------
# 9. Chiamata HTTP end-to-end su socket
# ------------------------------------------------------------------------------
def test_chiamata_http_scaffali_su_socket(sangam456_seeds):
    server, _ = servizio.crea_server(host="127.0.0.1", port=0, carica_motore=False)
    port = server.server_address[1]
    th = threading.Thread(target=server.serve_forever, daemon=True)
    th.start()

    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    payload = json.dumps({"semi": sangam456_seeds}).encode("utf-8")
    conn.request("POST", "/scaffali", body=payload, headers={"Content-Type": "application/json"})
    resp = conn.getresponse()
    data = json.loads(resp.read().decode("utf-8"))
    conn.close()

    server.shutdown()
    server.server_close()

    assert resp.status == 200
    assert data["ok"] is True
    assert data["contratto_versione"] == 2
    # Con Correlation Clustering (theta=0.14, guardia |C|=2 >= 0.16), sangam456 (10 semi)
    # produce i soli cluster realmente coesi (1 coppia + eventuale controparte = >= 1 riga),
    # invece delle catene a micro_tau=0.02 che gonfiavano il conteggio a >= 4.
    assert len(data["scaffali"]) >= 1
    assert data["statistiche"]["semi_totali"] == len(sangam456_seeds)
    assert data["statistiche"]["righe"] == len(data["scaffali"])
    for sh in data["scaffali"]:
        assert sh["titoli"], f"riga vuota via HTTP: {sh['catalog_id']}"
        assert all(t["medium"] == sh["medium"] for t in sh["titoli"])


# ------------------------------------------------------------------------------
# 10. GAP 2: Ogni riga servita deve restituire tra RIGA_LEN_MIN e cap candidati
# ------------------------------------------------------------------------------
# DAL TICKET 29 (M1, giro 7) il limite inferiore non e' piu' 20 ma `RIGA_LEN_MIN` (8): il filtro
# hard della finestra 12 TOGLIE i titoli che non portano il nome, quindi una riga lunga 15 e'
# una riga di 15 titoli VERI (prima i 20 erano 20 titoli di cui anche 6 fuori tema). Il tetto
# (`cap`) resta quello di prima.
def test_candidati_per_riga_tra_20_e_cap(warnok_seeds):
    from graph import parametri as _P
    _len_min = int(getattr(_P, "RIGA_LEN_MIN", 20))
    # Verifica su profilo lungo con cap di default (60)
    status, res = servizio.esegui_scaffali({"semi": warnok_seeds, "n": 8, "cap": 60})
    assert status == 200
    # TICKET 48: 3 righe sul profilo sintetico (vedi test_profilo_lungo...)
    assert 3 <= len(res["scaffali"]) <= 16
    for sh in res["scaffali"]:
        assert _len_min <= len(sh["titoli"]) <= 60, f"Riga '{sh['nome']}' ({sh['medium']}) ha {len(sh['titoli'])} candidati"

    # Verifica su profilo giustificato da un singolo seme (The Matrix)
    status_single, res_single = servizio.esegui_scaffali({
        "semi": [{"key": "movie:603", "plays": 1.0, "eta_giorni": 0.0}],
        "cap": 60,
    })
    assert status_single == 200
    assert len(res_single["scaffali"]) >= 1
    for sh in res_single["scaffali"]:
        assert _len_min <= len(sh["titoli"]) <= 60, f"Riga da singolo seme ha {len(sh['titoli'])} candidati"

    # Verifica con cap personalizzato (es. cap = 25)
    status_custom, res_custom = servizio.esegui_scaffali({
        "semi": [{"key": "movie:603", "plays": 1.0, "eta_giorni": 0.0}],
        "cap": 25,
    })
    assert status_custom == 200
    assert len(res_custom["scaffali"]) >= 1
    for sh in res_custom["scaffali"]:
        assert _len_min <= len(sh["titoli"]) <= 25, f"Riga con cap=25 ha {len(sh['titoli'])} candidati"


# ------------------------------------------------------------------------------
# 11. DEFECT 1 & 2: Adiacenza controparti, nome_display e limite <= 16 righe
# ------------------------------------------------------------------------------
def test_adiacenza_controparti_e_nome_display(warnok_seeds):
    """Verifica che primario e controparte siano adiacenti e che nome_display contenga il suffisso."""
    status, res = servizio.esegui_scaffali({"semi": warnok_seeds, "n": 8, "cap": 60})
    assert status == 200
    scaffali = res["scaffali"]
    assert len(scaffali) <= 16

    # Verifica adiacenza: a coppie (primario, controparte) condividono il prefisso di catalog_id
    for i in range(0, len(scaffali) - 1, 2):
        s1 = scaffali[i]
        s2 = scaffali[i + 1]
        pref1 = s1["catalog_id"].rsplit("_", 1)[0]
        pref2 = s2["catalog_id"].rsplit("_", 1)[0]
        if pref1 == pref2:
            assert s1["medium"] != s2["medium"], f"Coppia adiacente {s1['nome']} ha stesso medium"
            assert s1["nome_display"].endswith("(film)") or s1["nome_display"].endswith("(serie)")
            assert s2["nome_display"].endswith("(film)") or s2["nome_display"].endswith("(serie)")
            assert s1["nome"] == s2["nome"]
            expected_s1 = f"{s1['nome']} ({'film' if s1['medium'] == 'movie' else 'serie'})"
            expected_s2 = f"{s2['nome']} ({'film' if s2['medium'] == 'movie' else 'serie'})"
            assert s1["nome_display"] == expected_s1
            assert s2["nome_display"] == expected_s2

    # Verifica che con filtro medium esplicito non ci sia suffisso
    status_m, res_m = servizio.esegui_scaffali({"semi": warnok_seeds, "n": 8, "medium": "movie"})
    assert status_m == 200
    for sh in res_m["scaffali"]:
        assert sh["nome_display"] == sh["nome"]
        assert not sh["nome_display"].endswith("(film)")
        assert not sh["nome_display"].endswith("(serie)")


# ------------------------------------------------------------------------------
# 13. Classificazione Anime e completezza campi semi (Task Anime Medium Subtype)
# ------------------------------------------------------------------------------
def test_classificazione_anime_scaffali(warnok_seeds):
    """Verifica che gli scaffali composti in modo schiacciante da anime abbiano anime: True,
    sia per il medium series sia per il medium movie, e che i cluster non anime o ibridi
    rimangano anime: False.

    TICKET 48 (G13-2): dal profilo sintetico sono spente le etichette demografiche (`Shōnen`,
    `Seinen`, `Shōjo`), quindi la sua riga anime non ha piu' un nome e non si serve: per
    misurare il caso misto (almeno una riga anime e almeno una live) si aggiungono 5 serie
    anime del canone.
    """
    from graph.interessi import ANIME_SHELF_THRESHOLD

    _anime_serie = ("tv:30984", "tv:30983", "tv:60572", "tv:46260", "tv:45790")
    semi = list(warnok_seeds) + [
        {"key": k, "plays": 5.0, "eta_giorni": 10.0, "tipo": "liked"} for k in _anime_serie
    ]
    status, res = servizio.esegui_scaffali({"semi": semi, "n": 8})
    assert status == 200
    scaffali = res["scaffali"]

    engine = servizio.get_engine_v45()
    anime_flags = K.metadati().get("ANIME")
    assert anime_flags is not None

    anime_shelves = [s for s in scaffali if s["anime"] is True]
    non_anime_shelves = [s for s in scaffali if s["anime"] is False]
    assert anime_shelves, "Almeno uno scaffale anime=True atteso nel profilo"
    assert non_anime_shelves, "Almeno uno scaffale non-anime (anime=False) atteso nel profilo"
    assert any(s["medium"] == "series" for s in anime_shelves), "Atteso almeno uno scaffale anime serie"

    # Ogni scaffale anime con membri propri deve raggiungere ANIME_SHELF_THRESHOLD (>= 80%);
    # quelli non-anime devono restare sotto soglia.
    for sh in scaffali:
        membri = sh["semi_membri"]
        if not membri:
            continue
        pref = "tv" if sh["medium"] == "series" else "movie"
        n_a = sum(
            1 for m in membri
            if (r := engine.row_of.get(f"{pref}:{m['tmdbId']}")) is not None and anime_flags[r]
        )
        pct = n_a / len(membri)
        assert sh["anime"] is (pct >= ANIME_SHELF_THRESHOLD), (
            f"Scaffale {sh['nome_display']} ha {pct:.0%} anime ma anime={sh['anime']}"
        )

    # Verifica esplicita se presente il caso storico di warnok ('Animazione per adulti')
    sh_anim_adult = next((s for s in scaffali if "Animazione per adulti" in s["nome"] and s["medium"] == "series"), None)
    if sh_anim_adult is not None:
        assert sh_anim_adult["anime"] is False


def test_completezza_semi_membri_e_rappresentativi(warnok_seeds):
    """Verifica che semi_membri contenga (titolo, anno, tmdbId, medium) per ogni membro,
    e che semi_rappresentativi conservi plays ed eta_giorni.
    """
    status, res = servizio.esegui_scaffali({"semi": warnok_seeds, "n": 8})
    assert status == 200
    for sh in res["scaffali"]:
        # semi_membri
        for sm in sh["semi_membri"]:
            assert "titolo" in sm and isinstance(sm["titolo"], str)
            assert "anno" in sm and isinstance(sm["anno"], int)
            assert "tmdbId" in sm and isinstance(sm["tmdbId"], int)
            assert "medium" in sm and sm["medium"] in ("movie", "series")
        # semi_rappresentativi
        for sr in sh["semi_rappresentativi"]:
            assert "titolo" in sr and isinstance(sr["titolo"], str)
            assert "anno" in sr and isinstance(sr["anno"], int)
            assert "tmdbId" in sr and isinstance(sr["tmdbId"], int)
            assert "plays" in sr and isinstance(sr["plays"], float)
            assert "eta_giorni" in sr and isinstance(sr["eta_giorni"], float)





# ------------------------------------------------------------------------------
# 13. RIMOZIONE PASSATA RESIDUA (v3-05): solo mini-righe per loved/liked isolati
# ------------------------------------------------------------------------------
def test_passata_residua_rimossa_solo_righe_valide_e_minirighe(carverclan_seeds):
    """Con la passata residua rimossa, tutte le righe servite hanno titoli validi del proprio medium."""
    from graph import parametri as P

    assert not hasattr(P, "RESIDUI_MAX_RIGHE")
    assert not hasattr(P, "RESIDUI_FLOOR")
    assert not hasattr(P, "RESIDUI_JACCARD_ACCORPA")

    status, res = servizio.esegui_scaffali({"semi": carverclan_seeds})
    assert status == 200
    assert res["scaffali"]
    for sh in res["scaffali"]:
        assert sh["titoli"], f"riga vuota: {sh['catalog_id']}"
        assert all(t["medium"] == sh["medium"] for t in sh["titoli"])


# ------------------------------------------------------------------------------
# 14. Ticket 01 (mappa grafo-v2): /scaffali dichiara le versioni che hanno prodotto la risposta
# ------------------------------------------------------------------------------
def test_scaffali_espone_le_versioni(warnok_seeds):
    """`versioni` deve stare in `/scaffali` come sta in `/health` e `/vicini`.

    PERCHÉ: il client Node la usa nella chiave della cache degli scaffali. Senza questo campo
    doveva ricadere su `getGraphHealthVersionsCached()` — una cache di 60 s che può essere
    disallineata rispetto alla risposta appena ricevuta, cioè il manifest di Stremio poteva
    restare fermo su un grafo che non c'era più.
    """
    from graph import parametri as P

    status, res = servizio.esegui_scaffali({"semi": warnok_seeds, "n": 2, "cap": 20})
    assert status == 200
    assert "versioni" in res, "la risposta di /scaffali non dichiara le versioni"
    versioni = res["versioni"]
    assert set(versioni) == {"artefatto", "ricetta"}
    assert versioni["ricetta"] == P.impronta()
    # `artefatto` è il nome dell'artefatto di transizione servito (come in /health), non null
    assert versioni["artefatto"], "versioni.artefatto non può essere vuoto: la transizione è caricata"
    # il contratto non cambia: `versioni` è un campo in più, non una versione nuova
    assert res["contratto_versione"] == 2


# ------------------------------------------------------------------------------
# 15. Ticket 04a: mini-righe `loved`/`liked` non entrano in `semi_coperti`
# ------------------------------------------------------------------------------
def test_miniriga_non_conta_in_semi_coperti(monkeypatch):
    """`semi_coperti` conta solo i semi coperti dai cluster, non le mini-righe di servizio."""
    import numpy as np
    import scipy.sparse as sp
    from graph import camminata as _cam
    from graph import interessi as I
    from graph.runtime import Engine

    n_nodes = 350
    keys = [f"movie:{100 + i}" for i in range(n_nodes)]
    titles = [f"Titolo {100 + i}" for i in range(n_nodes)]
    titles[8] = "Film Amato Uno"
    titles[9] = "Film Watchlist Due"

    w_rows, w_cols, w_vals = [], [], []
    for s in range(4):
        for c in range(20, 25):
            w_rows.extend([s, c])
            w_cols.extend([c, s])
            w_vals.extend([1.0, 1.0])
    for s in range(4, 8):
        for c in range(25, 30):
            w_rows.extend([s, c])
            w_cols.extend([c, s])
            w_vals.extend([1.0, 1.0])
    for idx, s in enumerate(range(8, 17)):
        c = 330 + idx
        w_rows.extend([s, c])
        w_cols.extend([c, s])
        w_vals.extend([1.0, 1.0])
    W_aff = sp.csr_matrix((w_vals, (w_rows, w_cols)), shape=(n_nodes, n_nodes), dtype=np.float32)

    t_rows, t_cols, t_vals = [], [], []
    for s in range(0, 4):
        for c in range(30, 55):
            t_rows.extend([s, c])
            t_cols.extend([c, s])
            t_vals.extend([1.0, 1.0])
    for s in range(4, 8):
        for c in range(55, 80):
            t_rows.extend([s, c])
            t_cols.extend([c, s])
            t_vals.extend([1.0, 1.0])
    for idx, s in enumerate(range(8, 17)):
        base_c = 80 + idx * 25
        for c in range(base_c, base_c + 25):
            t_rows.extend([s, c])
            t_cols.extend([c, s])
            t_vals.extend([1.0, 1.0])
    M_tr = sp.csr_matrix((t_vals, (t_rows, t_cols)), shape=(n_nodes, n_nodes), dtype=np.float32)

    eng = Engine()
    eng.Tr = _cam.transizione(M_tr).tocsr()
    eng.n = n_nodes
    eng.keys = keys
    eng.row_of = {k: i for i, k in enumerate(keys)}
    eng.is_tv = np.zeros(n_nodes, dtype=bool)
    eng.nep = np.ones(n_nodes, dtype=np.float64)
    eng.tmdb_ids = np.array([100 + i for i in range(n_nodes)], dtype=np.int64)
    eng.mediums = np.full(n_nodes, "movie", dtype=object)
    eng.rarita = np.ones(n_nodes, dtype=np.float64)
    eng.qualita = np.ones(n_nodes, dtype=np.float64)
    eng.anime = np.zeros(n_nodes, dtype=bool)
    eng.kids_ok = np.ones(n_nodes, dtype=bool)
    eng.tono = np.zeros(n_nodes, dtype=np.float32)
    eng.complessita = np.zeros(n_nodes, dtype=np.float32)
    eng.assi_errore = None

    monkeypatch.setattr(
        K,
        "metadati",
        lambda: {
            "TIT": np.array(titles),
            "ANNO": np.full(n_nodes, 2020, dtype=np.int64),
            "ANIME": np.zeros(n_nodes, dtype=bool),
            "ADULTO": np.zeros(n_nodes, dtype=bool),
            "COLL": None,
            "DIR": None,
        },
    )
    monkeypatch.setattr(I, "_carica_tmdb_extra", lambda: {})
    monkeypatch.setattr(I, "_carica_tfidf_keywords", lambda dir_path=None: None)
    monkeypatch.setattr(servizio, "get_assi_canone", lambda: (eng.tono, eng.complessita))

    semi_cluster = (
        [{"tmdbId": 100 + i, "medium": "movie", "plays": 1.0, "eta_giorni": float(10 + i)} for i in range(8)]
        + [{"tmdbId": 110 + i, "medium": "movie", "tipo": "library", "library_only": True} for i in range(8)]
    )
    semi_con_loved = semi_cluster + [
        {"tmdbId": 108, "medium": "movie", "tipo": "loved", "plays": 1.0, "eta_giorni": 1.0},
        {"tmdbId": 109, "medium": "movie", "tipo": "library", "library_only": True},
    ]

    st_base, res_base = servizio.esegui_scaffali(
        {"semi": semi_cluster, "medium": "movie", "n": 8},
        engine=eng,
        W_aff=W_aff,
    )
    st_con, res_con = servizio.esegui_scaffali(
        {"semi": semi_con_loved, "medium": "movie", "n": 8},
        engine=eng,
        W_aff=W_aff,
    )

    assert st_base == 200 and st_con == 200
    assert res_base["statistiche"]["semi_coperti"] == 8
    assert any(sh["nome"] == "Perché hai amato Film Amato Uno" for sh in res_con["scaffali"])
    assert not any("Film Watchlist Due" in sh["nome"] for sh in res_con["scaffali"])
    assert res_con["statistiche"]["semi_coperti"] == res_base["statistiche"]["semi_coperti"] == 8
    assert res_con["statistiche"]["righe"] == res_base["statistiche"]["righe"] + 1
    mini_out = next(sh for sh in res_con["scaffali"] if sh["nome"] == "Perché hai amato Film Amato Uno")
    assert len(mini_out["titoli"]) <= 20
    assert mini_out["slot"] == len(res_con["scaffali"])


# ------------------------------------------------------------------------------
# 20. TICKET 30: `/scaffali` con `board_giorno` restituisce `scaffali` E `pool`
# ------------------------------------------------------------------------------
def test_board_e_pool_nella_stessa_risposta(warnok_seeds):
    """Con `board_giorno` la risposta porta DUE chiavi: la board di oggi e l'intero pool.

    Senza `board_giorno` resta la sola `scaffali` (contratto di prima, la chiave `pool` non c'e').
    Ogni `catalog_id` del pool e' anche un `catalog_id` servibile: e' quello che il client
    indicizza in `assigned`, cosi' un manifest in cache da ieri trova i suoi titoli.
    """
    # senza board_giorno: nessuna chiave `pool`
    st0, r0 = servizio.esegui_scaffali({"semi": warnok_seeds, "n": 8, "cap": 60})
    assert st0 == 200
    assert "pool" not in r0
    assert len(r0["scaffali"]) >= 1

    # con board_giorno: due chiavi distinte
    st, r = servizio.esegui_scaffali({"semi": warnok_seeds, "n": 8, "cap": 60,
                                      "board_giorno": "2026-01-05", "profilo": "p_test"})
    assert st == 200
    assert "scaffali" in r and "pool" in r
    board = r["scaffali"]
    pool = r["pool"]
    assert len(board) >= 1 and len(pool) >= len(board)
    assert all(sh["titoli"] for sh in board)
    assert all(sh["titoli"] for sh in pool)
    ids_board = {sh["catalog_id"] for sh in board}
    ids_pool = {sh["catalog_id"] for sh in pool}
    assert ids_board <= ids_pool

    # due giorni diversi: l'unione dei catalog_id dei due giorni sta nel pool
    st2, r2 = servizio.esegui_scaffali({"semi": warnok_seeds, "n": 8, "cap": 60,
                                        "board_giorno": "2026-01-07", "profilo": "p_test"})
    assert st2 == 200
    ids_b2 = {sh["catalog_id"] for sh in r2["scaffali"]}
    ids_pool2 = {sh["catalog_id"] for sh in r2["pool"]}
    assert (ids_board | ids_b2) <= (ids_pool | ids_pool2)
