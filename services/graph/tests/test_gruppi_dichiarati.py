"""test_gruppi_dichiarati.py — «questi semi sono una riga» (ticket 10 e 11 di `cura-e-api`).

COSA MISURA QUESTO FILE. Il campo opzionale `gruppi` di `POST /scaffali`: il chiamante dichiara
una riga (un id opaco, un nome, le chiavi dei suoi semi) e il motore ci mette i titoli. Le tre
cose che non si possono sbagliare:

1. **Parità bit-per-bit** — senza `gruppi` il JSON di `/scaffali` e' identico a quello di oggi,
   byte per byte (`fixtures/scaffali_parita_sintetico.json`, fotografato PRIMA di toccare il
   motore sugli stessi ingressi: fixture sintetico di `conftest.py`).
2. **La riga dichiarata nasce verificata** — primo slot, col nome del chiamante, `nome_fonte`
   "cura", `confidenza` null, `catalog_id` = `yaca_<riga>_<medium>`; e i suoi titoli non stanno
   in nessun'altra riga (assegnazione esclusiva).
3. **I casi limite del contratto** — un seme in due gruppi e' un 400, una chiave sconosciuta e'
   un 400, un gruppo con un seme solo e' ammesso, un gruppo senza titoli si omette, le righe
   dichiarate stanno SOPRA il budget `n`.
"""
from __future__ import annotations

import json
import pathlib
from typing import Any

import pytest

from graph import servizio
from conftest import richiedi_storia

FIXTURES = pathlib.Path(__file__).resolve().parent / "fixtures"
PARITA_SINTETICO = FIXTURES / "scaffali_parita_sintetico.json"

# «After Impact» (2026): verificato FUORI dal canone V45 (stessa chiave usata da
# `test_servizio_scaffali.py`). Serve al caso «gruppo che non produce titoli».
FUORI_CANONE = "movie:1751701"


@pytest.fixture(autouse=True)
def clean_v45_singletons():
    yield
    servizio.reset_singletons_v45()


@pytest.fixture(scope="module")
def semi_sintetici() -> list[dict[str, Any]]:
    """I semi del fixture sintetico versionato, nello stesso formato che manda l'app."""
    chiavi, _, plays, eta = richiedi_storia("warnok")
    return [
        {"key": str(k), "plays": float(pl), "eta_giorni": float(et)}
        for k, pl, et in zip(chiavi, plays, eta)
    ]


def _chiavi_dichiarate(res: dict) -> list[str]:
    """Le chiavi dei semi delle righe che il chiamante ha dichiarato (`nome_fonte == 'cura'`)."""
    return [str(m["tmdbId"]) for sh in res["scaffali"] if sh["nome_fonte"] == "cura"
            for m in sh["semi_membri"]]


def _righe_di(res: dict, fonte: str) -> list[dict]:
    """Le righe servite con una certa `nome_fonte`: `"cura"` sono le dichiarate."""
    return [sh for sh in res["scaffali"] if sh["nome_fonte"] == fonte]


# ==============================================================================
# 1 — LA PARITA' BIT-PER-BIT (ticket 11)
# ==============================================================================

def test_senza_gruppi_il_json_e_identico_alla_fotografia_di_oggi(semi_sintetici):
    """Stessi ingressi di sempre ⇒ stesso JSON, byte per byte, della fotografia presa prima.

    La fotografia (`fixtures/scaffali_parita_sintetico.json`) e' la risposta di `POST /scaffali`
    sul fixture sintetico PRIMA del campo `gruppi`. Se questo test rosseggia, estrarre il
    clustering ha cambiato una riga servita: e' esattamente cio' che il ticket 11 vieta.
    """
    status, res = servizio.esegui_scaffali({"semi": semi_sintetici, "n": 8})
    assert status == 200
    atteso = PARITA_SINTETICO.read_text(encoding="utf-8").strip()
    assert json.dumps(res, ensure_ascii=False) == atteso


def test_gruppi_assente_vuoto_o_null_non_spostano_un_byte(semi_sintetici):
    """`gruppi` assente, `[]` e `null` sono la stessa richiesta: il ramo nuovo non si accende."""
    forme = [
        {"semi": semi_sintetici, "n": 8},
        {"semi": semi_sintetici, "n": 8, "gruppi": []},
        {"semi": semi_sintetici, "n": 8, "gruppi": None},
    ]
    testi = []
    for dati in forme:
        servizio.reset_singletons_v45()
        status, res = servizio.esegui_scaffali(dati)
        assert status == 200
        testi.append(json.dumps(res, ensure_ascii=False))
    assert testi[0] == testi[1] == testi[2]


# ==============================================================================
# 2 — LA RIGA DICHIARATA NASCE VERIFICATA
# ==============================================================================

def test_la_riga_dichiarata_nasce_col_nome_dato_e_sta_sopra_il_budget(semi_sintetici):
    """Misura: la riga dichiarata e' lo slot 1, col nome del chiamante, senza passare dal
    motore dei nomi (`nome_fonte` "cura", `confidenza` null), col `catalog_id` composto da
    `riga` e `medium`; le sue chiavi sono i `semi_membri`; le automatiche vengono dopo e il
    budget `n` resta tutto per loro."""
    gruppo = {
        "riga": "r_7",
        "nome": "Serate con amici",
        "semi": [semi_sintetici[0]["key"], semi_sintetici[1]["key"]],
    }
    status, res = servizio.esegui_scaffali(
        {"semi": semi_sintetici, "n": 8, "gruppi": [gruppo]}
    )
    assert status == 200

    prima = res["scaffali"][0]
    assert prima["slot"] == 1
    assert prima["nome"] == "Serate con amici"
    assert prima["nome_display"] == "Serate con amici"
    assert prima["nome_fonte"] == "cura"
    assert prima["confidenza"] is None
    assert prima["medium"] == "movie"
    assert prima["catalog_id"] == "yaca_r_7_movie"
    assert prima["titoli"], "una riga dichiarata senza titoli non si dichiara"
    assert [m["tmdbId"] for m in prima["semi_membri"]] == [
        int(gruppo["semi"][0].split(":")[1]), int(gruppo["semi"][1].split(":")[1]),
    ]
    assert prima["semi_rappresentativi"], "i semi rappresentativi sono i suoi, come per le altre"

    # Le righe dichiarate non consumano il budget `n`: le automatiche sono tutte quelle che il
    # profilo produce, dietro alle dichiarate.
    automatiche = _righe_di(res, "tema") + _righe_di(res, "tassonomia")
    assert automatiche, "il clustering automatico gira ancora, sugli altri semi"
    assert all(sh["slot"] > 1 for sh in automatiche)
    assert res["statistiche"]["righe"] == len(res["scaffali"])
    assert res["statistiche"]["semi_totali"] == len(semi_sintetici)


def test_i_semi_dichiarati_escono_dal_clustering_automatico(semi_sintetici):
    """Misura: la riga dichiarata e' l'UNICO posto dove vanno i suoi semi. Nessuna riga
    automatica li ha fra i `semi_membri` (altrimenti lo stesso seme farebbe due righe, una col
    nome dato e una no)."""
    chiavi_gruppo = [semi_sintetici[0]["key"], semi_sintetici[2]["key"]]
    status, res = servizio.esegui_scaffali({"semi": semi_sintetici, "n": 8, "gruppi": [
        {"riga": "r_1", "nome": "La mia riga", "semi": chiavi_gruppo},
    ]})
    assert status == 200

    dichiarate = _righe_di(res, "cura")
    assert len(dichiarate) == 1
    # `semi_membri` porta `{tmdbId, medium}`: si ricostruisce la chiave come fa il canone.
    def _chiave(m: dict) -> str:
        pref = "tv" if m["medium"] in ("tv", "series") else "movie"
        tmdb = m["tmdbId"]
        return f"{pref}:{tmdb}"

    dichiarate_keys = {_chiave(m) for m in dichiarate[0]["semi_membri"]}
    assert dichiarate_keys == set(chiavi_gruppo)
    for sh in res["scaffali"]:
        if sh["nome_fonte"] == "cura":
            continue
        nome_riga = sh["nome"]
        assert not (dichiarate_keys & {_chiave(m) for m in sh["semi_membri"]}), (
            f"la riga automatica {nome_riga!r} ha un seme dichiarato"
        )


def test_la_riga_dichiarata_non_ha_titoli_in_due_righe(semi_sintetici):
    """Misura: l'assegnazione dei titoli e' esclusiva. Nessun titolo della riga dichiarata
    compare in un'altra riga, e due righe dichiarate non si dividono un titolo."""
    gruppi = [
        {"riga": "r_a", "nome": "Prima riga", "semi": [semi_sintetici[5]["key"]]},
        {"riga": "r_b", "nome": "Seconda riga", "semi": [semi_sintetici[6]["key"]]},
    ]
    status, res = servizio.esegui_scaffali({"semi": semi_sintetici, "n": 8, "gruppi": gruppi})
    assert status == 200

    dichiarate = _righe_di(res, "cura")
    assert [sh["catalog_id"] for sh in dichiarate][:2] == ["yaca_r_a_movie", "yaca_r_b_movie"]
    per_titolo: dict[str, list[str]] = {}
    for sh in res["scaffali"]:
        for t in sh["titoli"]:
            per_titolo.setdefault(str(t["key"]), []).append(str(sh["catalog_id"]))
    dichiarate_ids = {str(sh["catalog_id"]) for sh in dichiarate}
    condivisi = {k: v for k, v in per_titolo.items() if len(v) > 1}
    colpevoli = {k: v for k, v in condivisi.items() if dichiarate_ids & set(v)}
    assert not colpevoli, f"titoli in due righe (una dichiarata): {colpevoli}"
    # Due dichiarate non si dividono nemmeno un titolo fra loro.
    assert not [k for k, v in condivisi.items() if len(dichiarate_ids & set(v)) > 1]


# ==============================================================================
# 3 — IL BUDGET `n` E' DELLE AUTOMATICHE
# ==============================================================================

def test_le_righe_dichiarate_non_consumano_il_budget_n(semi_sintetici):
    """Misura: con `n = 1` e due gruppi dichiarati escono le due dichiarate (slot 1 e 2) PIU' al
    piu' una automatica (slot 3). Il budget `n` conta solo le righe che il motore ha trovato da
    solo, altrimenti dichiarare due righe vorrebbe dire servire due righe in meno."""
    gruppi = [
        {"riga": "r_a", "nome": "Prima riga", "semi": [semi_sintetici[0]["key"]]},
        {"riga": "r_b", "nome": "Seconda riga", "semi": [semi_sintetici[2]["key"]]},
    ]
    status, res = servizio.esegui_scaffali({"semi": semi_sintetici, "n": 1, "gruppi": gruppi})
    assert status == 200
    dichiarate = _righe_di(res, "cura")
    assert len(dichiarate) == 2
    assert [sh["slot"] for sh in dichiarate] == [1, 2]
    automatiche = [sh for sh in res["scaffali"] if sh["nome_fonte"] != "cura"]
    assert len(automatiche) <= 1, "il budget n e' 1: le automatiche non possono essere due"


# ==============================================================================
# 4 — I CASI LIMITE AMMESSI
# ==============================================================================

def test_gruppo_con_un_seme_solo_e_ammesso(semi_sintetici):
    """Un gruppo con un seme solo non e' un errore: e' una riga dichiarata da un titolo."""
    status, res = servizio.esegui_scaffali({"semi": semi_sintetici, "n": 4, "gruppi": [
        {"riga": "r_solo", "nome": "Da un seme", "semi": [semi_sintetici[0]["key"]]},
    ]})
    assert status == 200
    dichiarate = _righe_di(res, "cura")
    assert len(dichiarate) == 1
    assert len(dichiarate[0]["semi_membri"]) == 1
    assert dichiarate[0]["titoli"]


def test_due_gruppi_con_lo_stesso_nome_sono_ammessi(semi_sintetici):
    """Il nome non e' l'identita' di una riga: lo e' il `catalog_id`, che porta la `riga`."""
    status, res = servizio.esegui_scaffali({"semi": semi_sintetici, "n": 4, "gruppi": [
        {"riga": "r_1", "nome": "Preferiti", "semi": [semi_sintetici[0]["key"]]},
        {"riga": "r_2", "nome": "Preferiti", "semi": [semi_sintetici[2]["key"]]},
    ]})
    assert status == 200
    dichiarate = _righe_di(res, "cura")
    assert [sh["nome"] for sh in dichiarate] == ["Preferiti", "Preferiti"]
    assert len({sh["catalog_id"] for sh in dichiarate}) == 2


def test_gruppo_senza_titoli_si_omette(semi_sintetici, capsys):
    """Un seme fuori canone non produce titoli: il gruppo non esce, e il seme scartato si NOMINA
    nella diagnostica (un buco muto non si sa perche' c'e')."""
    semi = list(semi_sintetici) + [{"key": FUORI_CANONE, "plays": 1.0}]
    status, res = servizio.esegui_scaffali({"semi": semi, "n": 4, "gruppi": [
        {"riga": "r_vuota", "nome": "Senza titoli", "semi": [FUORI_CANONE]},
    ]})
    assert status == 200
    assert not _righe_di(res, "cura"), "uno scaffale senza titoli non si dichiara"
    assert res["diagnostica"]["semi_scartati"] == [FUORI_CANONE]


def test_se_tutti_i_semi_sono_dichiarati_resta_solo_la_riga_dichiarata(semi_sintetici):
    """Il caso limite del profilo minuscolo: tre semi, tutti dentro un gruppo. Il clustering
    automatico non ha piu' niente da partizionare e non deve rompersi."""
    semi = semi_sintetici[:3]
    status, res = servizio.esegui_scaffali({"semi": semi, "n": 8, "gruppi": [
        {"riga": "r_tutto", "nome": "Tutto qui", "semi": [s["key"] for s in semi]},
    ]})
    assert status == 200
    assert [sh["nome_fonte"] for sh in res["scaffali"]] == ["cura"]
    assert res["scaffali"][0]["titoli"]


# ==============================================================================
# 5 — IL CAMPO `gruppi` MALFORMATO E' UN 400
# ==============================================================================

def test_chiave_di_gruppo_sconosciuta_e_400(semi_sintetici):
    """Una chiave che non sta fra i `semi` della richiesta non si inventa un peso: 400."""
    status, res = servizio.esegui_scaffali({"semi": semi_sintetici, "n": 4, "gruppi": [
        {"riga": "r_1", "nome": "Riga", "semi": ["movie:999999999"]},
    ]})
    assert status == 400
    assert res["ok"] is False
    assert "sconosciuta" in res["errore"]


def test_lo_stesso_seme_in_due_gruppi_e_400(semi_sintetici):
    """Un seme ha una riga sola: la riga dichiarata e' l'unico posto dove va."""
    chiave = semi_sintetici[0]["key"]
    status, res = servizio.esegui_scaffali({"semi": semi_sintetici, "n": 4, "gruppi": [
        {"riga": "r_1", "nome": "Prima", "semi": [chiave]},
        {"riga": "r_2", "nome": "Seconda", "semi": [chiave]},
    ]})
    assert status == 400
    assert res["ok"] is False
    assert "compare in due gruppi" in res["errore"]


@pytest.mark.parametrize("gruppi,parola", [
    ("non-una-lista", "lista"),
    ([{"riga": "r_1", "nome": "Riga", "semi": ["movie:603"], "extra": 1}], "non riconosciuta"),
    ([{"nome": "Senza riga", "semi": ["movie:603"]}], "riga"),
    ([{"riga": "r_1", "semi": ["movie:603"]}], "nome"),
    ([{"riga": "r_1", "nome": "x" * 33, "semi": ["movie:603"]}], "32 caratteri"),
    ([{"riga": "r_1", "nome": "Riga", "semi": []}], "non vuota"),
    ([{"riga": "r_1", "nome": "Riga", "semi": [603]}], "non valida"),
    ([{"riga": "r_1", "nome": "Riga", "semi": ["movie:603"]},
      {"riga": "r_1", "nome": "Altra", "semi": ["movie:680"]}], "duplicata"),
])
def test_gruppi_malformati_sono_400(gruppi, parola):
    """Ogni forma sbagliata del campo `gruppi` e' un 400 con un messaggio che dice QUALE: il
    chiamante e' un agente, un errore muto lo farebbe insistere a vuoto."""
    status, res = servizio.esegui_scaffali(
        {"semi": [{"key": "movie:603", "plays": 1.0}], "n": 4, "gruppi": gruppi}
    )
    assert status == 400
    assert res["ok"] is False
    assert parola in res["errore"]


def test_un_gruppo_con_un_seme_ma_semi_vuoti_e_400_anche_senza_semi():
    """`semi` vuota non deve trasformare una richiesta malformata in un 200 vuoto."""
    status, res = servizio.esegui_scaffali({"semi": [], "n": 4, "gruppi": [
        {"riga": "r_1", "nome": "Riga", "semi": ["movie:603"]},
    ]})
    assert status == 400
    assert "sconosciuta" in res["errore"]


# ==============================================================================
# 6 — `valida_gruppi` E' UNA FUNZIONE PURA (senza motore, senza HTTP)
# ==============================================================================

def test_valida_gruppi_normalizza_senza_motore():
    """La validazione del campo si prova da sola: nessun engine, nessun HTTP, solo dati."""
    gruppi, errore = servizio.valida_gruppi(
        [{"riga": " r_7 ", "nome": " Serate con amici ", "semi": ["movie:603", "movie:603"]}],
        {"movie:603", "movie:9297"},
    )
    assert errore is None
    # Gli spazi ai bordi si tolgono e un seme ripetuto dentro lo STESSO gruppo si conta una volta.
    assert gruppi == [{"riga": "r_7", "nome": "Serate con amici", "semi": ["movie:603"]}]


def test_valida_gruppi_senza_gruppi_e_vuota_e_senza_errore():
    """`None` (campo assente) e `[]` sono la stessa cosa: nessuna riga dichiarata."""
    assert servizio.valida_gruppi(None, set()) == ([], None)
    assert servizio.valida_gruppi([], set()) == ([], None)
