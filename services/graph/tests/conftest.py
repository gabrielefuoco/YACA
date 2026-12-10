"""conftest.py — gli aiuti condivisi della suite del servizio grafo.

PERCHÉ ESISTE.
I test di accettazione usano le cronologie di utenti Trakt reali (`warnok`, `sangam456`,
`carverclan`) quando `.cache/trakt/users/` li contiene. Quando quella cache non c'è (non è
versionata in git, 1,3 GB), `richiedi_storia` ripiega sul profilo sintetico versionato in
`services/graph/tests/fixtures/profilo_sintetico.json` (Ticket 11), così la suite gira
autosufficiente e offline senza skip da cache mancante.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from graph import canon as K


FIXTURE_SINTETICO = Path(__file__).resolve().parent / "fixtures" / "profilo_sintetico.json"


def _carica_profilo_sintetico():
    """Carica il fixture sintetico versionato come tupla `(chiavi, righe, plays, eta)` ordinata per recenza."""
    dati = json.loads(FIXTURE_SINTETICO.read_text(encoding="utf-8"))
    _, row_of, _, _ = K.titoli()
    voci = []
    for item in dati:
        chiave = str(item["key"])
        riga = row_of.get(chiave)
        if riga is None:
            raise KeyError(f"Titolo del fixture sintetico assente dal canone: {chiave}")
        voci.append((chiave, int(riga), int(item.get("plays", 1)), int(item.get("eta_giorni", 30))))
    voci.sort(key=lambda v: v[3])
    chiavi = [v[0] for v in voci]
    righe = np.array([v[1] for v in voci], dtype=np.int64)
    plays = np.array([v[2] for v in voci], dtype=np.int64)
    eta = np.array([v[3] for v in voci], dtype=np.int64)
    return chiavi, righe, plays, eta


def richiedi_storia(utente: str):
    """La storia Trakt di `utente` se presente in `.cache/trakt/users/`, altrimenti il fixture sintetico.

    Returns:
        La tupla `(chiavi, righe, plays, eta)` nel formato di `canon.storia_trakt(utente, ordine="recente")`.
    """
    presente = (K.TK / f"show-{utente}.json").exists() or (K.TK / f"movie-{utente}.json").exists()
    if presente:
        storia = K.storia_trakt(utente, ordine="recente")
        if len(storia[0]) > 0:
            return storia
    return _carica_profilo_sintetico()
