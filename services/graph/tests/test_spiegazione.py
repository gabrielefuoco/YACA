"""test_spiegazione.py — Collaudo dell'endpoint POST /spiegazione (ticket 19).

Verifiche coperte:
1. I contributi per seme sommano esattamente al punteggio dichiarato, con schema rigoroso;
2. Un seme in una componente disconnessa (non tocca il candidato) ha attivazione e contributo 0;
3. Determinismo: stessi ingressi producono lo stesso identico JSON;
4. Ingressi invalidi restituiscono 400 con messaggio chiaro in italiano;
5. Un candidato vicino a un seme riceve da quel seme il contributo più alto (sintetico e reale);
6. Linearità: il punteggio coincide con il PPR combinato sui semi pesati prima delle modulazioni;
7. Chiamata HTTP end-to-end su socket `POST /spiegazione`;
8. Artefatto transizione mancante restituisce 503.
"""
from __future__ import annotations

import http.client
import json
import threading
from pathlib import Path

import numpy as np
import pytest
import scipy.sparse as sp

from graph import camminata as _cam
from graph import parametri as P
from graph import servizio
from graph.runtime import Engine


@pytest.fixture(autouse=True)
def clean_v45_singletons():
    yield
    servizio.reset_singletons_v45()


def _engine_sintetico() -> Engine:
    """Due componenti disconnesse per verificare contributo zero e seme più vicino.

    Componente A: movie:1 -- movie:2 -- movie:3 -- movie:4 (movie:1 versa tutta la massa in
    movie:2, mentre movie:3 la divide con movie:4).
    Componente B: movie:10 -- movie:11 (non tocca mai la componente A).
    """
    keys = ["movie:1", "movie:2", "movie:3", "movie:4", "movie:10", "movie:11"]
    n = len(keys)
    rows = [0, 1, 1, 2, 2, 3, 4, 5]
    cols = [1, 0, 2, 1, 3, 2, 5, 4]
    vals = [10.0, 10.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0]
    W = sp.csr_matrix((vals, (rows, cols)), shape=(n, n), dtype=np.float64)
    Tr = _cam.transizione(W)

    eng = Engine()
    eng.Tr = Tr
    eng.n = n
    eng.artefatto = "sintetico-test"
    eng.keys = list(keys)
    eng.row_of = {k: i for i, k in enumerate(keys)}
    eng.is_tv = np.zeros(n, dtype=bool)
    eng.nep = np.ones(n, dtype=np.float64)
    eng.tmdb_ids = np.array([int(k.split(":")[1]) for k in keys], dtype=np.int64)
    eng.mediums = np.array(["movie"] * n, dtype=object)
    eng.tmdb_to_indices = {int(tid): [i] for i, tid in enumerate(eng.tmdb_ids)}
    return eng


def test_contributi_sommano_al_punteggio_e_schema_esatto():
    """Verifica che i contributi per seme sommino a `punteggio` e che la risposta rispetti lo schema."""
    eng = _engine_sintetico()
    status, res = servizio.esegui_spiegazione(
        {
            "semi": [
                {"key": "movie:1", "plays": 2.0},
                {"key": "movie:3", "plays": 1.0},
                {"key": "movie:10", "plays": 3.0},
            ],
            "candidato": {"key": "movie:2"},
        },
        engine=eng,
    )

    assert status == 200
    assert set(res.keys()) == {"ok", "punteggio", "contributi", "versioni"}
    assert res["ok"] is True
    assert set(res["versioni"].keys()) == {"artefatto", "ricetta"}
    assert res["versioni"]["artefatto"] == "sintetico-test"
    assert res["versioni"]["ricetta"] == P.impronta()

    contributi = res["contributi"]
    assert len(contributi) == 3
    for c in contributi:
        assert set(c.keys()) == {"key", "tmdbId", "peso", "attivazione", "contributo"}
        assert isinstance(c["key"], str)
        assert isinstance(c["tmdbId"], int)
        assert isinstance(c["peso"], float)
        assert isinstance(c["attivazione"], float)
        assert isinstance(c["contributo"], float)

    somma_contributi = sum(c["contributo"] for c in contributi)
    assert somma_contributi == pytest.approx(res["punteggio"], rel=1e-12, abs=1e-12)

    # Verifica esatta della formula: contributo = (peso / sum(pesi)) * attivazione
    somma_pesi = sum(c["peso"] for c in contributi)
    for c in contributi:
        atteso = (c["peso"] / somma_pesi) * c["attivazione"]
        assert c["contributo"] == pytest.approx(atteso, rel=1e-12, abs=1e-12)


def test_seme_disconnesso_da_contributo_zero():
    """Un seme che non raggiunge il candidato deve avere attivazione e contributo esattamente 0."""
    eng = _engine_sintetico()
    status, res = servizio.esegui_spiegazione(
        {
            "semi": [
                {"key": "movie:1", "plays": 1.0},
                {"key": "movie:10", "plays": 3.0},
            ],
            "candidato": {"tmdbId": 2, "medium": "movie"},
        },
        engine=eng,
    )

    assert status == 200
    per_chiave = {c["key"]: c for c in res["contributi"]}
    assert per_chiave["movie:10"]["attivazione"] == 0.0
    assert per_chiave["movie:10"]["contributo"] == 0.0
    assert per_chiave["movie:1"]["contributo"] > 0.0
    assert res["punteggio"] == pytest.approx(per_chiave["movie:1"]["contributo"], rel=1e-12, abs=1e-12)


def test_linearita_rispetto_a_ppr_combinato():
    """Su grafo sintetico, il punteggio spiegato coincide con il PPR combinato sui semi pesati."""
    eng = _engine_sintetico()
    semi = [
        {"key": "movie:1", "plays": 2.0},
        {"key": "movie:3", "plays": 1.0},
        {"key": "movie:10", "plays": 3.0},
    ]
    status, res = servizio.esegui_spiegazione(
        {"semi": semi, "candidato": {"key": "movie:2"}},
        engine=eng,
    )
    assert status == 200

    righe, pesi, _ = eng._prepara_semi_vettore(semi)
    ppr_comb = _cam.ppr(
        eng.Tr,
        seme=righe,
        pesi=pesi,
        alpha=P.ALPHA,
        iters=P.ITER,
        normalizza=True,
        tol=getattr(P, "PPR_TOL", 1e-5),
    )
    assert res["punteggio"] == pytest.approx(float(ppr_comb[eng.row_of["movie:2"]]), rel=1e-4, abs=1e-5)


def test_determinismo_stessi_ingressi_stesso_json():
    """Stessi ingressi devono produrre esattamente lo stesso payload JSON byte per byte."""
    eng = _engine_sintetico()
    payload = {
        "semi": [
            {"key": "movie:3", "plays": 1.0},
            {"key": "movie:1", "plays": 2.0},
            {"key": "movie:10", "plays": 1.0},
        ],
        "candidato": {"key": "movie:2"},
    }
    s1, r1 = servizio.esegui_spiegazione(payload, engine=eng)
    s2, r2 = servizio.esegui_spiegazione(payload, engine=eng)

    assert s1 == 200 and s2 == 200
    assert json.dumps(r1, sort_keys=True) == json.dumps(r2, sort_keys=True)


def test_candidato_vicino_riceve_contributo_piu_alto_sintetico():
    """movie:2 è connesso a movie:1 con peso 10 e a movie:3 con peso 1: vince movie:1."""
    eng = _engine_sintetico()
    status, res = servizio.esegui_spiegazione(
        {
            "semi": [
                {"key": "movie:1", "plays": 1.0},
                {"key": "movie:3", "plays": 1.0},
                {"key": "movie:10", "plays": 1.0},
            ],
            "candidato": {"key": "movie:2"},
        },
        engine=eng,
    )

    assert status == 200
    assert res["contributi"][0]["key"] == "movie:1"
    assert res["contributi"][0]["contributo"] > res["contributi"][1]["contributo"]
    assert res["contributi"][2]["key"] == "movie:10"
    assert res["contributi"][2]["contributo"] == 0.0


def test_candidato_vicino_riceve_contributo_piu_alto_grafo_reale():
    """Sul grafo reale, Matrix Reloaded (movie:604) deve essere tirato più da Matrix che da titoli lontani."""
    eng = servizio.get_engine_v45()
    candidato = "movie:604"  # The Matrix Reloaded
    seme_vicino = "movie:603"  # The Matrix
    seme_lontano = "movie:862"  # Toy Story
    for k in (candidato, seme_vicino, seme_lontano):
        if k not in eng.row_of:
            pytest.skip(f"{k} assente nel canone locale")

    status, res = servizio.esegui_spiegazione(
        {
            "semi": [
                {"key": seme_lontano, "plays": 1.0},
                {"key": seme_vicino, "plays": 1.0},
            ],
            "candidato": {"key": candidato},
        },
        engine=eng,
    )

    assert status == 200
    assert res["contributi"][0]["key"] == seme_vicino
    assert res["contributi"][0]["contributo"] > res["contributi"][1]["contributo"]
    somma = sum(c["contributo"] for c in res["contributi"])
    assert somma == pytest.approx(res["punteggio"], rel=1e-12, abs=1e-12)


@pytest.mark.parametrize(
    "corpo",
    [
        "non-un-oggetto",
        [],
        {},
        {"semi": [], "candidato": {"key": "movie:1"}},
        {"semi": "movie:1", "candidato": {"key": "movie:1"}},
        {"semi": [123], "candidato": {"key": "movie:1"}},
        {"semi": [{"plays": 1.0}], "candidato": {"key": "movie:1"}},
        {"semi": [{"key": "movie:1", "play": 2.0}], "candidato": {"key": "movie:1"}},
        {"semi": [{"key": "movie:999999"}], "candidato": {"key": "movie:1"}},
        {"semi": [{"key": "book:1"}], "candidato": {"key": "movie:1"}},
        {"semi": [{"tmdbId": 1}], "candidato": {"key": "movie:1"}},
        {"semi": [{"key": "movie:1", "plays": -1.0}], "candidato": {"key": "movie:1"}},
        {"semi": [{"key": "movie:1", "frazione": 2.0}], "candidato": {"key": "movie:1"}},
        {"semi": [{"key": "movie:1"}]},
        {"semi": [{"key": "movie:1"}], "candidato": "movie:2"},
        {"semi": [{"key": "movie:1"}], "candidato": {}},
        {"semi": [{"key": "movie:1"}], "candidato": {"key": "movie:2", "extra": 1}},
        {"semi": [{"key": "movie:1"}], "candidato": {"key": "movie:999999"}},
        {"semi": [{"key": "movie:1"}], "candidato": {"tmdbId": 2}},
    ],
)
def test_ingressi_invalidi_restituiscono_400(corpo):
    eng = _engine_sintetico()
    status, res = servizio.esegui_spiegazione(corpo, engine=eng)
    assert status == 400
    assert res["ok"] is False
    assert isinstance(res["errore"], str) and res["errore"]


def test_artefatto_mancante_restituisce_503(monkeypatch):
    servizio.reset_singletons_v45()
    monkeypatch.setattr(servizio, "TRANSIZIONE_PATH", Path("/percorso/inesistente/transizione.npz"))
    monkeypatch.delenv("V45_TRANSIZIONE_PATH", raising=False)

    status, res = servizio.esegui_spiegazione({
        "semi": [{"key": "movie:603"}],
        "candidato": {"key": "movie:604"},
    })
    assert status == 503
    assert res["ok"] is False
    assert "transizione-pota16.npz" in res["errore"]


def test_chiamata_http_spiegazione_su_socket():
    eng = _engine_sintetico()
    server, _ = servizio.crea_server(host="127.0.0.1", port=0, engine_v45=eng, carica_motore=False)
    port = server.server_address[1]
    th = threading.Thread(target=server.serve_forever, daemon=True)
    th.start()

    conn = None
    conn2 = None
    try:
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        body = json.dumps({
            "semi": [{"key": "movie:1"}, {"key": "movie:10"}],
            "candidato": {"key": "movie:2"},
        }).encode("utf-8")
        conn.request("POST", "/spiegazione", body=body, headers={"Content-Type": "application/json"})
        resp = conn.getresponse()
        data = json.loads(resp.read().decode("utf-8"))
        conn.close()
        conn = None

        assert resp.status == 200
        assert data["ok"] is True
        assert len(data["contributi"]) == 2
        assert sum(c["contributo"] for c in data["contributi"]) == pytest.approx(data["punteggio"], rel=1e-12, abs=1e-12)

        # Richiesta malformata -> 400
        conn2 = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        conn2.request("POST", "/spiegazione", body=b"{not-json", headers={"Content-Type": "application/json"})
        resp2 = conn2.getresponse()
        data2 = json.loads(resp2.read().decode("utf-8"))
        conn2.close()
        conn2 = None

        assert resp2.status == 400
        assert data2["ok"] is False
    finally:
        if conn is not None:
            conn.close()
        if conn2 is not None:
            conn2.close()
        server.shutdown()
        server.server_close()
