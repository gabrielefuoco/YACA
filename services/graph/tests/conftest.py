"""conftest.py — gli aiuti condivisi della suite del servizio grafo.

PERCHÉ ESISTE.
I test di accettazione usano le cronologie di utenti Trakt reali (`warnok`, `sangam456`,
`carverclan`), lette da `.cache/trakt/users/`. Quella cartella **non è versionata** (1,3 GB) e il
09/12/2026 è stata persa su questa macchina: il rifetch mirato ha risposto **403** (la cronologia
pubblica non è più leggibile con la sola api-key), quindi i test che ne dipendono non possono
girare qui.

Un test rosso per ambiente è peggio di uno skip: nasconde le regressioni vere (è la regola della
mappa `confini`, «le sonde sbagliano più del codice»). Quindi la dipendenza si dichiara con uno
`skip`, che si legge nel report e non fa rumore.
"""
from __future__ import annotations

import pytest

from graph import canon as K


def richiedi_storia(utente: str):
    """La storia Trakt di `utente`, o uno skip dichiarato se la cache locale non c'è.

    Returns:
        La tupla di `canon.storia_trakt(utente, ordine="recente")`.
    """
    presente = (K.TK / f"show-{utente}.json").exists() or (K.TK / f"movie-{utente}.json").exists()
    if not presente:
        pytest.skip(f"cache Trakt assente per '{utente}' ({K.TK}): vedi fetch-trakt-users.js")
    storia = K.storia_trakt(utente, ordine="recente")
    if len(storia[0]) == 0:
        pytest.skip(f"cronologia Trakt vuota per '{utente}' ({K.TK})")
    return storia
