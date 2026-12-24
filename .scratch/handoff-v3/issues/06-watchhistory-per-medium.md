Status: open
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
