Status: open
Type: task
Blocked by: 08

# 18 — I fatti dell'agente: segnali, etichetta, regola del più forte

## Perché

Decisione del grilling: **l'agente può scrivere tutto** — cronologia, segnali, watchlist.
La sincronizzazione non cancella: **fonde** (`ProfileBuilder.syncStremioData` fa upsert e tiene il
segnale più forte, `STREMIO_SIGNAL_PRECEDENCE`). Resta da dare all'agente la porta per farlo e
l'etichetta per distinguerlo.

## Cosa deve uscire

- `POST /api/agent/v1/signals` — `{ profileId?, tmdbId, tipo: 'loved'|'liked'|'negative'|'watched', at? }`,
  scritto **dalla libreria** (se manca un writer adatto, si aggiunge in `src/library`, che è la
  proprietaria dei fatti), con `source: 'agent'`.
- `DELETE /api/agent/v1/signals?tmdbId=&tipo=` — rimuove il segnale dell'agente.
- Conflitto con la sincronizzazione: **vince il più forte**, regola esistente; ogni scrittura
  dell'agente si vede come «scritto dall'agente» e si può disfare.
- La watchlist e la libreria passano dalle rotte esistenti (ticket 08): nessuna rotta nuova.
- I semi «di curiosità» dentro una riga **non** sono fatti: nessuna scrittura nella storia.
- Test: segnale scritto dall'agente → visibile in `TasteProfile`/semi; sync successiva non lo
  cancella; segnale più forte di Stremio vince; `DELETE` rimuove.

## Cosa NON deve uscire

- Nessun accesso diretto a `WatchHistory` da fuori `src/library` (i test statici di proprietà non
  ammettono import diretti di modelli).
- Nessun segnale che scavalca la regola del più forte.

## Come si verifica

Test con libreria vera (mongo in memoria o mock del modulo): scrittura, sync, rimozione;
`grep -rn "WatchHistory" src/cura` vuoto.
