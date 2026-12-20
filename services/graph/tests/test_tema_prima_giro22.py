"""test_tema_prima_giro22.py — ticket 60 (G22): il clustering sul grafo, senza il gate delle keyword.

Due cose, entrambe leve di CLUSTERING (nessuna regola ad hoc, nessuna keyword annotata a mano):

1. **`CLUSTERING_TEMA_GATE`** — l'interruttore NUOVO e SEPARATO che spegne il solo gate tema del
   clustering (la coppia di semi senza keyword nominabile in comune non viene piu' azzerata) senza
   toccare `RIGHE_DA_TEMA`, cioe' senza toccare la guardia e la nomina a valle. Default = acceso,
   cioe' il comportamento di sempre.
2. **Le comunita' di UN seme sotto Leiden non sono cluster**: sono semi ISOLATI. Prima finivano in
   `valid` e `isolated` restava vuoto per costruzione, quindi sotto `leiden-cpm` le regole di
   aggancio (ibrido, lucchetto freddi, soccorso) e il paracadute delle mini-righe dei profili
   corti non giravano MAI.

La griglia misurata (profilo vero + banco 40) e il verdetto stanno nel report del giro 22: il
vincitore sul profilo vero (antihub + leiden-cpm, 43/60) e' BOCCIATO dal banco (45 FALSE,
`tema_in_3dei5` 86,4%), quindi il default del partizionatore resta `correlation`.
"""
from __future__ import annotations

import json
import pathlib

import pytest

from graph import interessi as I
from graph import parametri as P
from graph.interessi import scaffali
from graph.servizio import get_engine_v45

from test_interessi import _mondo_sintetico_minirighe

FIXTURES = pathlib.Path(__file__).resolve().parent / "fixtures"
PAYLOAD_28 = FIXTURES / "payload_solo28.json"
GIORNO_MS = 86_400_000.0


# ==============================================================================
# 1 — CLUSTERING_TEMA_GATE: parametro nuovo, separato, default = oggi
# ==============================================================================

def test_tema_gate_e_in_tabella_e_acceso_di_default():
    voci = {n: v for n, v, *_ in P.SCHEDA}
    assert voci.get("CLUSTERING_TEMA_GATE") is True


def test_tema_gate_e_separato_da_righe_da_tema(monkeypatch):
    """Spegnere il gate del clustering NON spegne `RIGHE_DA_TEMA` (guardia + nomina restano)."""
    monkeypatch.setattr(P, "CLUSTERING_TEMA_GATE", False)
    monkeypatch.setattr(P, "RIGHE_DA_TEMA", True)
    monkeypatch.setattr(P, "CLUSTERING_PROVA_TEMA", None)
    assert I.righe_da_tema() is True
    # e viceversa: `RIGHE_DA_TEMA=False` resta il rollback di prodotto
    monkeypatch.setattr(P, "RIGHE_DA_TEMA", False)
    assert I.righe_da_tema() is False


def _semi_28_serie() -> list[dict]:
    """I semi SERIE di `payload_solo28.json`, con l'istante fisso del payload."""
    payload = json.loads(PAYLOAD_28.read_text(encoding="utf-8"))
    blocco = payload["media"]["series"]
    istanti = [float(v) for v in blocco.get("ultimaVisione", {}).values()]
    adesso = (max(istanti) if istanti else 0.0) + 5 * GIORNO_MS
    semi = []
    for tid in blocco["seeds"]:
        voce = {"key": f"tv:{int(tid)}", "tipo": blocco["tipi"].get(tid, "watched"),
                "plays": float(blocco.get("plays", {}).get(tid, 1.0)), "medium": "series"}
        ts = blocco.get("ultimaVisione", {}).get(tid)
        if ts:
            voce["eta_giorni"] = max(0.0, (adesso - float(ts)) / GIORNO_MS)
        semi.append(voce)
    return semi


def test_il_gate_arriva_al_clustering_e_non_alla_guardia(monkeypatch):
    """`CLUSTERING_TEMA_GATE=False` cambia l'argomento `tema` di `_prova_catalogo_moltiplicatore`
    (cioe' il veto sulle coppie), ma `righe_da_tema()` — la guardia a valle — resta acceso."""
    visti: list[bool] = []
    vero = I._prova_catalogo_moltiplicatore

    def spia(*args, **kwargs):
        visti.append(bool(kwargs.get("tema", True)))
        return vero(*args, **kwargs)

    monkeypatch.setattr(I, "_prova_catalogo_moltiplicatore", spia)
    engine = get_engine_v45()
    semi = _semi_28_serie()

    monkeypatch.setattr(P, "CLUSTERING_TEMA_GATE", False)
    scaffali(engine=engine, semi=semi, medium="series", n=8, cap=100)
    assert visti and not any(visti), "col gate spento il veto tema non deve essere applicato"
    assert I.righe_da_tema() is True

    visti.clear()
    monkeypatch.setattr(P, "CLUSTERING_TEMA_GATE", True)
    scaffali(engine=engine, semi=semi, medium="series", n=8, cap=100)
    assert visti and all(visti), "col gate acceso il veto tema si applica come sempre"


# ==============================================================================
# 2 — Leiden: le comunita' di UN seme sono semi isolati
# ==============================================================================

def test_leiden_manda_le_comunita_di_un_seme_negli_isolati(monkeypatch):
    """Il paracadute del profilo corto (`Perché hai visto X`) funziona anche con `leiden-cpm`.

    Con `leiden-cpm` il seme `watched` isolato (terzo seme di un profilo da 3) e' una comunita' di
    UN seme: se resta in `valid` diventa una riga da un seme con un altro nome, e `isolated` vuoto
    spegne tutte le regole di aggancio. Qui si pretende lo stesso esito di `correlation`.

    NB: si passa il `monkeypatch` VERO di pytest. `_mondo_sintetico_minirighe` sostituisce
    `canon.metadati` con un canone finto: con un monkeypatch finto quella sostituzione resterebbe
    attiva dopo il test e `test_genre_mask_nell_artefatto` (giro 8) non troverebbe piu' GENRE_MASK.
    """
    pytest.importorskip("leidenalg")
    eng, W_aff = _mondo_sintetico_minirighe(monkeypatch)
    semi_corti = [
        {"key": "movie:100", "plays": 1.0, "eta_giorni": 10.0},
        {"key": "movie:101", "plays": 1.0, "eta_giorni": 11.0},
        {"key": "movie:111", "tipo": "watched", "plays": 3.0, "eta_giorni": 2.0},
    ]
    esiti = {}
    for partizionatore in ("correlation", "leiden-cpm"):
        monkeypatch.setattr(P, "CLUSTERING_PARTIZIONATORE", partizionatore)
        righe = scaffali(eng, semi_corti, n=8, medium="movie", W_aff=W_aff, cap=60)
        esiti[partizionatore] = [(sh.nome, bool(sh.is_miniriga), sh.nome_fonte) for sh in righe]
    assert esiti["leiden-cpm"] == esiti["correlation"]


def test_il_default_del_partizionatore_resta_correlation():
    """Il verdetto del giro 22: `leiden-cpm` e' bocciato dal banco 40 (45 FALSE, tema 86,4%)."""
    voci = {n: v for n, v, *_ in P.SCHEDA}
    assert voci["CLUSTERING_PARTIZIONATORE"] == "correlation"
    assert float(voci["CLUSTERING_LEIDEN_GAMMA"]) == 0.14
