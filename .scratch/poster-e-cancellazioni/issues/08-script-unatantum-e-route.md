Status: open
Type: task
Blocked by: —

# 08 — Script una-tantum e route a rischio medio (641 righe)

## Perché

Dall'audit: sei voci più grosse, ma a **rischio medio** — non si cancellano senza una conferma
operativa o un test da aggiornare. Valgono da sole 641 righe, di cui 570 sono tre script
una-tantum. Fonte: [`../audit-cancellazioni.md`](../audit-cancellazioni.md) §1 voci 25–30.

## Cosa deve uscire

Per ognuna: **prima la conferma**, poi la cancellazione.

1. **`scripts/backfill-cjk-titles.js`** (265L) — backfill una-tantum titoli CJK (ticket 14).
   *Conferma*: non serve rilanciarlo su dump futuri. Poi: cancellare e togliere le citazioni da
   `docs/DUCKDB_ARCHITECTURE.md`, `docs/TESTING_UTILITIES.md` (i docs li sistema il 09, qui si
   segnalano).
2. **`scripts/migra-watchhistory-indice-medium.js`** (164L) — migrazione una-tantum di
   `WatchHistory` (ticket 06). *Conferma*: migrazione già applicata su Atlas. Poi: cancellare
   insieme al suo test e alle citazioni storiche.
3. **`scripts/backfill-runtime-ignoto.js`** (141L) — backfill `runtime: 0` pre 28/11/2026.
   *Conferma*: già eseguito sul volume `yaca_tmdb`. Poi: cancellare.
4. **`POST /api/configurazione/verifica`** (`src/api/configurazione.js:522-565`) +
   `api.validateTmdbKey` (`frontend/src/lib/api.ts:149-150`) — 46L. *Conferma*: nessun client
   esterno la chiama; coperta solo da `tests/domainSurface.test.js` → aggiornare il test.
5. **Ramo morto in `src/pool/index.js:509-528`** (`if (rawTraktResult?.traktAvailable)` +
   `traktCount`) — 20L. Il commento lo dichiara «RAMO MORTO»: i chiamanti passano
   `{ traktAvailable: false, ids: [] }`. Aggiornare `tests/ticket01NodeMedAndManifestCache.test.js:76`
   che passa `traktAvailable: true`.
6. **`GET /api/cron/warmup`** (`index.js:145-149`) — 5L. *Conferma*: nessun monitor esterno
   (Uptime Robot) puntato lì, il deploy è su home server.

## Cosa NON deve uscire

- Niente si cancella senza la conferma scritta qui sopra: se una delle conferme non arriva, la
  voce resta e si scrive il perché nell'Esito.
- Nessuna modifica ai test oltre a quella necessaria alla voce cancellata.

## Come si verifica

- `npx jest` verde (suite aggiornate per le voci 4 e 5); `npm run lint` pulito.
- `git grep` delle voci cancellate: 0 risultati nel codice (restano solo citazioni storiche nei
  docs, che sistema il 09).
