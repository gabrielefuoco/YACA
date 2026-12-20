"""test_tema_prima_giro21.py — ticket 59 (G21): la regola del SOPRAINSIEME nel selettore greedy.

Il difetto del giro 20. Sul payload60 `Epica storica e medievale` (blueprint strutturale, 4 semi:
Spartacus, House of the Dragon, A Knight of the Seven Kingdoms, Robin Hood) non veniva scelta:
il greedy prendeva prima il blueprint keyword da 2 semi {House of the Dragon, A Knight of the
Seven Kingdoms} — che di quei 4 semi e' un SOTTOINSIEME — e la collisione RBO fra i due
(`ACCORPA_RBO_HARD`) teneva fuori il soprainsieme per sempre. La regola:

    se A ha come semi un SOPRAINSIEME PROPRIO dei semi di B gia' scelto (B ⊂ A), la collisione
    RBO fra A e B non e' un divieto: A resta in gara col suo guadagno netto (solo i semi NON
    ancora coperti, penale di sovrapposizione piena) e, se entra, B esce (sostituzione). Sotto
    `SELEZIONE_TAU_STOP` la scelta si riapre fino a `SOPRAINSIEME_TAU_STOP`.

Non e' simmetrica, e non tocca il resto: due candidati che si sovrappongono SENZA contenimento
restano in collisione RBO (divieto), e un SOTTOINSIEME di una riga gia' scelta resta vietato
(non aggiungerebbe copertura: sarebbe la stessa riga due volte).
"""
from __future__ import annotations

import json
import pathlib

import numpy as np
import pytest

from graph import canon as K
from graph import parametri as P
from graph.interessi import (CandidateShelf, _select_shelves_greedy_impl, rbo_top, scaffali,
                             soprainsieme_proprio)
from graph.servizio import get_engine_v45

FIXTURES = pathlib.Path(__file__).resolve().parent / "fixtures"
PAYLOAD_60 = FIXTURES / "payload_tutti60.json"
GIORNO_MS = 86_400_000.0


# ----------------------------------------------------------------------------------------------
# 1. LA REGOLA (funzione pura) e i suoi parametri
# ----------------------------------------------------------------------------------------------
def test_soprainsieme_proprio_e_asimmetrico():
    assert soprainsieme_proprio((0, 1, 2, 3), (0, 1))          # B ⊂ A
    assert not soprainsieme_proprio((0, 1), (0, 1, 2, 3))      # A sottoinsieme: non e' un soprainsieme
    assert not soprainsieme_proprio((0, 1), (0, 1))            # uguali: nessuna copertura nuova
    assert not soprainsieme_proprio((0, 2), (0, 1))            # sovrapposti SENZA contenimento
    assert not soprainsieme_proprio((0, 1), ())                # B vuoto non contiene nulla
    assert not soprainsieme_proprio((), (0, 1))


def test_parametri_in_tabella_con_rollback():
    voci = {n: v for n, v, *_ in P.SCHEDA}
    assert voci.get("SOPRAINSIEME_RBO_ECCEZIONE") is True
    assert 0.0 < float(voci["SOPRAINSIEME_TAU_STOP"]) < float(voci["SELEZIONE_TAU_STOP"])


# ----------------------------------------------------------------------------------------------
# 2. IL SELETTORE: caso positivo (sostituzione) e negativi (collisione senza contenimento)
# ----------------------------------------------------------------------------------------------
# B e A condividono i primi 2 titoli: RBO@20 = 0.5442 (>= ACCORPA_RBO_HARD 0,45, non 1.0).
_TOP_B = tuple(f"movie:{i}" for i in range(1, 13)) + tuple(f"movie:{100 + i}" for i in range(8))
_TOP_A = tuple(f"movie:{i}" for i in range(1, 3)) + tuple(f"movie:{200 + i}" for i in range(18))
_TOP_C = tuple(f"movie:{300 + i}" for i in range(20))


def _cand(idx, seeds, cohesion, top, novelty=0.0, strong=False):
    return CandidateShelf(idx=idx, seed_ids=tuple(seeds), cohesion=cohesion, medium="movie",
                          label=None, dom_coll=None, top_items=top, has_strong_signal=strong,
                          novelty=novelty)


def _pesi(n=40, w=1.0):
    return np.full(n, float(w), dtype=float)


def test_rbo_del_fixture_supera_la_soglia_hard():
    assert rbo_top(_TOP_B, _TOP_A, p=0.85) >= float(P.ACCORPA_RBO_HARD)
    assert rbo_top(_TOP_B, _TOP_A, p=0.85) < 0.90      # non e' un RBO da riga identica
    assert rbo_top(_TOP_B, _TOP_C, p=0.85) < 0.05


def _pool(cohesion_a: float) -> list[CandidateShelf]:
    """C gonfia il denominatore (`w_tot` = 20 semi); B (2 semi) vince il primo confronto sulla
    coesione; A (4 semi, B ⊂ A) resta sotto `SELEZIONE_TAU_STOP` per via della penale piena."""
    return [
        _cand(0, range(10, 26), 0.90, _TOP_C),
        _cand(1, (0, 1), 1.00, _TOP_B, strong=True),
        _cand(2, (0, 1, 2, 3), cohesion_a, _TOP_A),
    ]


def test_soprainsieme_sostituisce_il_sottoinsieme(monkeypatch):
    """A (4 semi, B ⊂ A) con guadagno netto SOPRA la soglia entra e sostituisce B."""
    monkeypatch.setattr(P, "SOPRAINSIEME_RBO_ECCEZIONE", True)
    sel, _ = _select_shelves_greedy_impl(_pool(0.90), _pesi(), budget=8)
    assert sel[0] == 0 and sel == [0, 2], sel        # A dentro, B sostituito

    # Rollback: col flag spento torna il giro 20 (B dentro, A vietato dall'RBO).
    monkeypatch.setattr(P, "SOPRAINSIEME_RBO_ECCEZIONE", False)
    sel_off, _ = _select_shelves_greedy_impl(_pool(0.90), _pesi(), budget=8)
    assert sel_off == [0, 1], sel_off


def test_riapertura_sotto_tau_fino_alla_soglia_del_soprainsieme(monkeypatch):
    """A col guadagno netto 0,0296 (sotto SELEZIONE_TAU_STOP 0,04, sopra SOPRAINSIEME_TAU_STOP
    0,02): la riapertura lo fa entrare, la soglia alzata a 0,04 no."""
    c = 0.64
    rbo = float(rbo_top(_TOP_B, _TOP_A, p=0.85))
    guadagno = 2.0 / 20.0 + 0.35 * (c ** 0.70) - float(P.SELEZIONE_LAMBDA_OV) * rbo
    assert float(P.SOPRAINSIEME_TAU_STOP) < guadagno < float(P.SELEZIONE_TAU_STOP), guadagno

    monkeypatch.setattr(P, "SOPRAINSIEME_RBO_ECCEZIONE", True)
    monkeypatch.setattr(P, "SOPRAINSIEME_TAU_STOP", 0.02)
    sel, stopped = _select_shelves_greedy_impl(_pool(c), _pesi(), budget=8)
    assert sel == [0, 2] and not stopped, (sel, stopped)

    # Con la soglia di riapertura riportata a SELEZIONE_TAU_STOP (0,04) A non entra.
    monkeypatch.setattr(P, "SOPRAINSIEME_TAU_STOP", 0.04)
    sel2, stopped2 = _select_shelves_greedy_impl(_pool(c), _pesi(), budget=8)
    assert sel2 == [0, 1] and stopped2, (sel2, stopped2)


def test_collisione_rbo_senza_contenimento_resta_vietata(monkeypatch):
    """Due candidati sovrapposti ma NON in contenimento (semi {0,1} e {0,2}): resta il divieto."""
    cands = [
        _cand(0, range(10, 26), 0.90, _TOP_C),
        _cand(1, (0, 1), 1.00, _TOP_B, strong=True),
        _cand(2, (0, 2), 0.95, _TOP_A, novelty=0.06),   # ne' soprainsieme ne' sottoinsieme di 1
    ]
    assert not soprainsieme_proprio(cands[2].seed_ids, cands[1].seed_ids)
    assert not soprainsieme_proprio(cands[1].seed_ids, cands[2].seed_ids)
    monkeypatch.setattr(P, "SOPRAINSIEME_RBO_ECCEZIONE", True)
    sel, _ = _select_shelves_greedy_impl(cands, _pesi(), budget=8)
    assert sel == [0, 1], sel
    monkeypatch.setattr(P, "SOPRAINSIEME_RBO_ECCEZIONE", False)
    sel_off, _ = _select_shelves_greedy_impl(cands, _pesi(), budget=8)
    assert sel_off == sel


def test_sottoinsieme_di_uno_scelto_resta_vietato(monkeypatch):
    """Con A (4 semi) gia' scelto, il sottoinsieme B (2 semi) NON rientra: nessuna copertura nuova."""
    cands = [
        _cand(0, range(10, 26), 0.90, _TOP_C),
        _cand(1, (0, 1, 2, 3), 0.97, _TOP_A),                  # A vince subito (coesione alta)
        _cand(2, (0, 1), 1.00, _TOP_B, novelty=0.06),          # B e' sottoinsieme di A
    ]
    monkeypatch.setattr(P, "SOPRAINSIEME_RBO_ECCEZIONE", True)
    sel, _ = _select_shelves_greedy_impl(cands, _pesi(), budget=8)
    assert sel == [0, 1], sel


# ----------------------------------------------------------------------------------------------
# 3. IL CASO REALE (payload60): Epica entra coi 4 semi, copertura >= 42/60
# ----------------------------------------------------------------------------------------------
def _servi60() -> dict:
    engine = get_engine_v45()
    TIT = K.metadati()["TIT"]
    payload = json.loads(PAYLOAD_60.read_text(encoding="utf-8"))
    istanti = [float(v) for b in payload["media"].values()
               for v in b.get("ultimaVisione", {}).values()]
    adesso_ms = (max(istanti) if istanti else 0.0) + 5 * GIORNO_MS
    out = {"righe": {}, "coperte": set(), "semi": {}}
    for med, blocco in payload["media"].items():
        m_type = "series" if med == "series" else "movie"
        pref = "tv" if m_type == "series" else "movie"
        semi, chiavi = [], []
        for tid in blocco["seeds"]:
            key = f"{pref}:{int(tid)}"
            if key not in engine.row_of:
                continue
            chiavi.append(key)
            voce = {"key": key, "tipo": str(blocco["tipi"].get(tid, "watched")),
                    "plays": float(blocco.get("plays", {}).get(tid, 1.0)), "medium": m_type}
            ts = blocco.get("ultimaVisione", {}).get(tid)
            if ts:
                voce["eta_giorni"] = max(0.0, (adesso_ms - float(ts)) / GIORNO_MS)
            semi.append(voce)
        righe = scaffali(engine=engine, semi=semi, medium=m_type, n=16, cap=100)
        out["righe"][m_type] = righe
        out["semi"][m_type] = chiavi
        for sh in righe:
            for i in sh.seeds_indices:
                if 0 <= int(i) < len(chiavi):
                    key = chiavi[int(i)]
                    if key in engine.row_of:
                        out["coperte"].add(str(TIT[engine.row_of[key]]))
    return out


@pytest.fixture(scope="module")
def _caso60() -> dict:
    return _servi60()


def _semi_per_riga(caso: dict, m_type: str, sh) -> set[str]:
    engine = get_engine_v45()
    TIT = K.metadati()["TIT"]
    chiavi = caso["semi"][m_type]
    return {str(TIT[engine.row_of[chiavi[int(i)]]])
            for i in sh.seeds_indices if 0 <= int(i) < len(chiavi)}


def test_epica_e_il_soprainsieme_del_blueprint_da_2_semi(_caso60):
    """`Epica storica e medievale` e' servita coi suoi 4 semi; il sottoinsieme da 2 non c'e' piu'."""
    serie = _caso60["righe"]["series"]
    epica = [sh for sh in serie if str(sh.nome) == "Epica storica e medievale"]
    assert epica, [str(sh.nome) for sh in serie]
    assert len(epica) == 1
    semi_epica = _semi_per_riga(_caso60, "series", epica[0])
    attesi = {"Spartacus", "House of the Dragon", "A Knight of the Seven Kingdoms", "Robin Hood"}
    assert attesi <= semi_epica, sorted(attesi - semi_epica)
    # nessuna riga rimasta col solo sottoinsieme (House of the Dragon + A Knight)
    for sh in serie:
        assert _semi_per_riga(_caso60, "series", sh) != {
            "House of the Dragon", "A Knight of the Seven Kingdoms"}, str(sh.nome)


def test_payload60_copertura_almeno_42(_caso60):
    coperte = _caso60["coperte"]
    assert len(coperte) >= 42, f"coperte {len(coperte)}/60: {sorted(coperte)}"
    # le righe del giro 20 restano: NieR in «Anime sci-fi e distopia», Witch Hat in «Isekai · Magia»
    assert "NieR:Automata Ver1.1a" in coperte
    assert "Witch Hat Atelier" in coperte
    film = [sh for sh in _caso60["righe"]["movie"]
            if not getattr(sh, "is_miniriga", False) and str(sh.nome_fonte) != "perche_hai_visto"]
    serie = [sh for sh in _caso60["righe"]["series"]
             if not getattr(sh, "is_miniriga", False) and str(sh.nome_fonte) != "perche_hai_visto"]
    assert len(film) >= 5, [str(sh.nome) for sh in film]
    assert len(serie) >= 7, [str(sh.nome) for sh in serie]
