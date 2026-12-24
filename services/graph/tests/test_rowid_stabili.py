"""test_rowid_stabili.py — `catalog_id` stabili per le righe del motore (ticket 01 handoff-v3).

COSA MISURA QUESTO FILE:
1. `_catalog_id_stabile` ha la forma `yaca_<10 hex>_<medium>`, dipende solo dall'insieme
   ordinato dei semi (non dall'ordine in ingresso) e distingue `movie` da `series`.
2. Due compilazioni `POST /scaffali` con gli stessi semi restituiscono gli stessi `catalog_id`.
3. Un voto che aumenta i `plays` di un seme secondario cambia `seme_forte` senza cambiare
   il `catalog_id` del cluster.
4. Le righe dichiarate dalla cura (`gruppi`) mantengono il loro id opaco `yaca_<riga>_<medium>`.
"""
from __future__ import annotations

import re

import pytest

from conftest import richiedi_storia
from graph import servizio
from graph.interessi import _catalog_id_stabile

HASH_RE = re.compile(r"^yaca_[a-f0-9]{10}_(movie|series)$")


@pytest.fixture(autouse=True)
def clean_v45_singletons():
    yield
    servizio.reset_singletons_v45()


def _semi_sintetici() -> list[dict]:
    chiavi, _, plays, eta = richiedi_storia("warnok")
    return [
        {"key": str(k), "plays": float(pl), "eta_giorni": float(et)}
        for k, pl, et in zip(chiavi, plays, eta)
    ]


def test_catalog_id_stabile_dipende_solo_dall_insieme_ordinato():
    """Ordine diverso e duplicati producono lo stesso id; medium o semi diversi cambiano id."""
    id_a = _catalog_id_stabile(["tv:1420", "tv:1100", "tv:1668"], "series")
    id_b = _catalog_id_stabile(["tv:1668", "tv:1420", "tv:1100", "tv:1420"], "series")
    assert HASH_RE.match(id_a)
    assert id_a == id_b

    id_movie = _catalog_id_stabile(["tv:1420", "tv:1100", "tv:1668"], "movie")
    assert id_movie != id_a
    assert id_movie.endswith("_movie")

    id_diverso = _catalog_id_stabile(["tv:1420", "tv:1100"], "series")
    assert id_diverso != id_a


def test_due_compilazioni_con_gli_stessi_semi_danno_gli_stessi_id():
    """Stessi ingressi ⇒ stessi `catalog_id` nel nuovo formato hash."""
    semi = _semi_sintetici()
    status1, res1 = servizio.esegui_scaffali({"semi": semi, "n": 8})
    servizio.reset_singletons_v45()
    status2, res2 = servizio.esegui_scaffali({"semi": semi, "n": 8})
    assert status1 == 200 and status2 == 200

    ids1 = [sh["catalog_id"] for sh in res1["scaffali"]]
    ids2 = [sh["catalog_id"] for sh in res2["scaffali"]]
    assert ids1 == ids2
    assert ids1, "ci aspettiamo almeno una riga"
    assert all(HASH_RE.match(cid) for cid in ids1)


def test_cambiare_seme_forte_lascia_invariato_il_catalog_id():
    """Un voto che promuove un altro seme in testa al cluster cambia `seme_forte`, non l'id."""
    semi = _semi_sintetici()
    status1, res1 = servizio.esegui_scaffali({"semi": semi, "n": 8})
    assert status1 == 200

    sitcom_1 = next(sh for sh in res1["scaffali"] if sh["nome"] == "Sitcom")
    membri_sitcom = [m["tmdbId"] for m in sitcom_1["semi_membri"]]
    assert len(membri_sitcom) >= 2
    seme_forte_1 = sitcom_1["seme_forte"]
    altro_seme = next(tid for tid in membri_sitcom if tid != seme_forte_1)

    semi_votati = [
        {**s, "plays": 500.0} if s["key"] == f"tv:{altro_seme}" else dict(s)
        for s in semi
    ]
    servizio.reset_singletons_v45()
    status2, res2 = servizio.esegui_scaffali({"semi": semi_votati, "n": 8})
    assert status2 == 200

    sitcom_2 = next(sh for sh in res2["scaffali"] if sh["nome"] == "Sitcom")
    assert sitcom_2["seme_forte"] == altro_seme
    assert sitcom_2["seme_forte"] != seme_forte_1
    assert sitcom_2["catalog_id"] == sitcom_1["catalog_id"]


def test_riga_dichiarata_mantiene_id_opaco():
    """Le righe dichiarate dalla cura (`gruppi`) restano `yaca_<riga>_<medium>`."""
    semi = _semi_sintetici()
    status, res = servizio.esegui_scaffali({
        "semi": semi,
        "n": 8,
        "gruppi": [{"riga": "r_test_7", "nome": "Mia riga", "semi": [semi[0]["key"]]}],
    })
    assert status == 200
    assert res["scaffali"][0]["catalog_id"] == "yaca_r_test_7_movie"
    assert res["scaffali"][0]["nome_fonte"] == "cura"


def test_guardia_blueprint_mantiene_selezione_storica_con_id_hashati():
    """La guardia anti-duplicato dei blueprint confronta `yaca_<seme_forte>_<medium>`,
    non il `catalog_id` hashato: la selezione resta identica a prima del ticket 01
    (niente «Cyberpunk · cupi» extra) mentre gli id pubblicati restano hash stabili.
    """
    semi = _semi_sintetici()
    status, res = servizio.esegui_scaffali({"semi": semi, "n": 8})
    assert status == 200
    nomi = [sh["nome"] for sh in res["scaffali"]]
    assert nomi == ["Neo-noir", "Animazione Pixar", "Sitcom"]
    assert all(HASH_RE.match(sh["catalog_id"]) for sh in res["scaffali"])
    assert all(sh["seme_forte"] is not None for sh in res["scaffali"])
