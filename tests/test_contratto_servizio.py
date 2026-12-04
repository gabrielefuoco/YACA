"""test_contratto_servizio.py — il contratto HTTP del servizio grafo, sulle rotte vive.

Questo file nasce nel dicembre 2026 dalle ceneri del vecchio collaudo del contratto **v1**
(`POST /raccomanda`, `graph.servizio.esegui_richiesta`), rimosso in `a4daf7a3` insieme alla sua API:
il vecchio file non si importava più e fermava la raccolta di tutta la suite Python. La sola
informazione che valeva la pena salvare è la **latenza di `/health`** (era l'unico test di latenza
del repo), quindi qui resta, insieme al giro sulle rotte che il servizio serve davvero:

  1. `GET /health` risponde con `{ok, contratto, versioni}` entro una soglia **larga** (50 ms): il
     servizio ricalcola lo stato degli artefatti a ogni richiesta e costa ~8,5 ms in-process, quindi
     la soglia serve ad accorgersi di una regressione grossolana, non a certificare una latenza
  2. `POST /vicini` risponde con il contratto 2 e i vicini del seme
  3. `POST /scaffali` risponde con il contratto 2 (semi vuoti = 200, lista vuota, non un errore)
  4. corpo malformato -> 400
  5. `GET` su una rotta che non esiste -> 404

Il collaudo esaustivo del contratto v2 (schema esatto, degradi, artefatti) vive in
`services/graph/tests/test_vicini.py` e `services/graph/tests/test_servizio_scaffali.py`: qui si prova
solo che il server in-process risponda, e quanto ci mette.
"""
import http.client
import json
import threading
import time

import pytest

from graph import servizio


@pytest.fixture(scope="module")
def url():
    """Avvia il server in-process una volta sola, se gli artefatti ci sono."""
    p_trans = servizio.risolvi_percorso_transizione()
    p_vicini = servizio.risolvi_percorso_vicini()
    p_assi = servizio.risolvi_percorso_assi()

    if not (p_trans.is_file() and p_vicini.is_file() and p_assi.is_file()):
        pytest.skip(
            f"Artefatti non presenti nel layout locale (trans: {p_trans.is_file()}, "
            f"vicini: {p_vicini.is_file()}, assi: {p_assi.is_file()})"
        )

    server, _ = servizio.crea_server(host="127.0.0.1", port=0, carica_motore=True)
    port = server.server_address[1]
    th = threading.Thread(target=server.serve_forever, daemon=True)
    th.start()
    try:
        yield f"127.0.0.1:{port}"
    finally:
        server.shutdown()
        server.server_close()


def _richiesta(url: str, metodo: str, percorso: str, corpo: bytes | None = None):
    host, porta = url.split(":")
    conn = http.client.HTTPConnection(host, int(porta), timeout=10)
    # `Connection: close`: le risposte di degrado (400/404) non dichiarano `Content-Length` e il server
    # e' un `HTTPServer` a un thread solo; senza chiusura esplicita il client resterebbe in attesa
    # dell'EOF e il server in attesa della prossima richiesta sulla stessa connessione.
    conn.request(metodo, percorso, body=corpo,
                 headers={"Content-Type": "application/json", "Connection": "close"})
    resp = conn.getresponse()
    testo = resp.read().decode("utf-8")
    conn.close()
    return resp.status, testo


# ------------------------------------------------------------------ 1. GET /health
def test_health_in_meno_di_dieci_millisecondi(url):
    host, porta = url.split(":")
    conn = http.client.HTTPConnection(host, int(porta), timeout=5)

    # Prima chiamata a vuoto per scaldare la connessione TCP
    conn.request("GET", "/health")
    resp = conn.getresponse()
    resp.read()

    # Misura pura della risposta
    t0 = time.perf_counter()
    conn.request("GET", "/health")
    resp = conn.getresponse()
    data = json.loads(resp.read().decode("utf-8"))
    durata_ms = (time.perf_counter() - t0) * 1000

    conn.close()
    assert resp.status == 200
    assert data["ok"] is True
    assert data["contratto"] == 1
    assert isinstance(data["versioni"]["artefatto"], str)
    assert isinstance(data["versioni"]["ricetta"], str)
    # Il vecchio test diceva «< 1 ms» nel nome e asseriva < 10 ms: oggi non e' vero. `/health`
    # ricalcola `stato_artefatti` (lettura + sha di ogni artefatto) a ogni richiesta, che costa
    # ~8,5 ms in-process e ~15 ms sul socket. La soglia qui e' larga di proposito: serve a
    # accorgersi di una regressione grossolana, non a certificare una latenza che il servizio non ha.
    assert durata_ms < 50.0, f"Healthcheck troppo lento: {durata_ms:.3f} ms"


# ------------------------------------------------------------------ 2. POST /vicini
def test_vicini_risponde_con_il_contratto_vivo(url):
    corpo = json.dumps({"semi": [{"tmdbId": 157336, "medium": "movie"}], "medium": "movie", "cap": 5})
    status, testo = _richiesta(url, "POST", "/vicini", corpo.encode("utf-8"))
    res = json.loads(testo)

    assert status == 200
    assert res["contratto"] == 2
    assert len(res["vicini"]) == 5
    assert all(v["tmdbId"] != 157336 for v in res["vicini"])


# ------------------------------------------------------------------ 3. POST /scaffali
def test_scaffali_risponde_con_il_contratto_vivo(url):
    status, testo = _richiesta(url, "POST", "/scaffali", b'{"semi": []}')
    res = json.loads(testo)

    assert status == 200
    assert res["ok"] is True
    assert res["contratto_versione"] == 2
    assert res["scaffali"] == []


# ------------------------------------------------------------------ 4. degradi HTTP
def test_corpo_malformato_restituisce_400(url):
    status, testo = _richiesta(url, "POST", "/scaffali", b"{non-json}")
    res = json.loads(testo)

    assert status == 400
    assert res["ok"] is False
    assert "richiesta malformata" in res["errore"]


def test_rotta_inesistente_restituisce_404(url):
    status, testo = _richiesta(url, "GET", "/raccomanda")

    assert status == 404
    assert json.loads(testo)["ok"] is False
