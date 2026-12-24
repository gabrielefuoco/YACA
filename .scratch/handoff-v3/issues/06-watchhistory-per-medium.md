Status: resolved
Type: task
Blocked by: —

# 06 — Indice unico di `WatchHistory` per medium (`type`)

## Perché

L'indice unico è `{ owner, context, tmdbId }` **senza `type`**: film e serie con lo stesso
`tmdbId` (`1420`) non possono coesistere in cronologia, e dopo il fix dei medium tipizzati il
rischio è concreto. Specifica: [`../handoff-v3.md`](../handoff-v3.md) §6.

## Cosa deve uscire

- Indice unico `{ owner, context, tmdbId, type }` su `WatchHistory`
  (`src/library/models/WatchHistory.js`), con **migrazione**: script che protegge/verifica i
  documenti esistenti (nessuno viola il nuovo indice: un doc per tmdbId oggi, quindi al più si
  aggiunge `type` se manca?), crea il nuovo indice e rimuove il vecchio.
- `seeds`/`semiDi`, `signals` (`scriviSegnaleAgente`, `rimuoviSegnaleAgente`), `ProfileBuilder`
  (sync Stremio) e `cronologiaDi` leggono/scrivono la coppia per **chiave canonica** (`type` +
  `tmdbId`): due documenti distinti per `movie:1420` e `tv:1420` nello stesso profilo convivono.
- Test: due segnali `movie:1420` e `tv:1420` nello stesso profilo → due documenti, `/seeds`
  restituisce entrambi (o la regola che dichiari) e nessuno si sovrascrive; la sync Stremio non
  li confonde; migrazione su db con documenti esistenti.

## Cosa NON deve uscire

- Nessun `docs/` (ticket 09). Non toccare `src/cura/` (un altro lavoro lo tocca).

## Come si verifica

`npx jest` verde + test nuovi; prova viva: scrivi `movie:1420` e `tv:1420` in un profilo e leggi
`/seeds`.

## Esito

- Indice unico di `WatchHistory` aggiornato a `{ owner: 1, context: 1, tmdbId: 1, type: 1 }` in `src/library/models/WatchHistory.js`.
- Aggiunto lo script di migrazione `scripts/migra-watchhistory-indice-medium.js` (dry-run di default, `--apply` per eseguire): verifica `type` valido (`movie`/`tv`) e assenza di duplicati sulla nuova chiave (fail-closed), crea prima il nuovo indice unico e solo dopo rimuove il vecchio.
- Introdotto `chiaveCronologia(type, tmdbId)` in `src/library/reader.js` (esportato da `src/library/index.js`) e aggiornati `backfillCronologia`, `src/library/signals.js` (`scriviSegnaleAgente`/`rimuoviSegnaleAgente`), `src/profile/ProfileBuilder.js` (`syncStremioData` e `syncUserHistory`) per leggere/scrivere per coppia `(tmdbId, type)`. `seeds.js`/`semiDi` separano già per `toSeedMediaType(doc.type)`.
- Aggiornati `tests/agentSegnaliTicket18.test.js` e `tests/stremioSyncDecoupled.test.js`; aggiunto `tests/watchHistoryPerMedium.test.js` (schema, sync Stremio/Trakt, backfill, migrazione dry-run/apply/fail-closed).
- Nota operativa: eseguire `node scripts/migra-watchhistory-indice-medium.js` (poi `--apply`) su produzione dopo il deploy.
