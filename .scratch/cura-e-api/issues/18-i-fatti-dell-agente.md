Status: resolved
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

## Esito

Fatto. Le due rotte vivono in `src/api/agent/index.js` e parlano solo con la porta della
libreria: il writer mancante è nato in `src/library/signals.js` (esportato da `src/library`),
che è l'unico posto dove si tocca `WatchHistory` per i segnali dell'agente.

- `POST /api/agent/v1/signals` — body `{ profileId?, tmdbId, tipo, at? }`. Scrive il segnale
  nella cronologia del profilo (`owner`, `context = profileId`, `tmdbId`) con
  `source: 'agent'`, e il fatto si legge da `semiDi` (peso e tipo) e da `cronologiaDi`.
- `DELETE /api/agent/v1/signals?tmdbId=&tipo=&profileId=` — toglie **solo** il segnale
  dell'agente; i segnali di Stremio restano. Se il documento l'aveva creato l'agente e non
  resta più alcun segnale, si toglie anche il documento: una riga di cronologia senza segnali
  verrebbe riletta come una visione (`semiDi`) e il titolo risorgerebbe come `watched`.
- Conflitto con la sincronizzazione: **vince il più forte**, scala di `STREMIO_SIGNAL_PRECEDENCE`
  rispecchiata in `src/library/signals.js` (`PRECEDENZA_SEGNALE`), e una sorgente non tocca i
  segnali di un'altra (identica a `mergeSignalWithPrecedence`). Conseguenze misurate: una sync
  Stremio successiva non cancella il segnale dell'agente; l'agente più forte di Stremio vince
  nel tipo del seme, quello più debole non scavalca; l'agente non può abbassare il proprio.
- Validazione: `tmdbId` intero positivo, `tipo` fra i quattro, `at` ISO se presente —
  `richiesta_non_valida` (400) senza scrivere nulla; `profileId` di un altro account o
  inesistente ⇒ 404 `non_trovato`; senza Bearer ⇒ 401; `AGENT_API` spento ⇒ 404.
- Decisioni prese (dove il ticket taceva):
  - **medium**: il body non lo porta, quindi lo dichiara l'indice (`indice.getById`); se
    l'indice non risponde o non conosce il titolo si ripiega su `movie`. Su un documento che
    esiste già (sync Stremio) il `type` non si riscrive: è un fatto già dichiarato.
  - **data assente**: `at` mancante ⇒ il segnale resta **senza data** (`at: null`), non
    «adesso»: nessuna età inventata. La `lastWatchedAt` di un documento nuovo è l'istante
    d'inserimento, che `semiDi` riconosce e scarta.
  - **`DELETE` idempotente**: se non c'era nulla da togliere risponde 200 con `rimosso: false`.
  - **`profileId` assente** ⇒ profilo attivo dell'account (`contestoDi`), non il primo della lista.
  - La **watchlist** e la **libreria** passano dalle rotte esistenti (ticket 08): nessuna rotta
    nuova. I semi «di curiosità» dentro una riga non scrivono nulla: sono input della cura.
- Test: `tests/agentSegnaliTicket18.test.js` (libreria vera su `WatchHistory` in memoria, sync
  `ProfileBuilder` vera). `npx jest` verde a meno delle 6 suite rosse d'ambiente dichiarate.
- Rimasto: `/seeds` e `/state` (modulo cura) non espongono ancora la sorgente del seme, quindi
  l'etichetta «scritto dall'agente» si vede in `cronologiaDi` ma non nelle letture dell'agente.
