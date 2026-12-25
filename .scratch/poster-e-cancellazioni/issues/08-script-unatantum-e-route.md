Status: resolved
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

## Esito

### Conferme ricevute dall'utente
- `scripts/backfill-cjk-titles.js` — **già eseguito**: cancellato.
- `scripts/migra-watchhistory-indice-medium.js` + il suo test — **migrazione già applicata su Atlas**: cancellati.
- `scripts/backfill-runtime-ignoto.js` — **già eseguito** sul volume `yaca_tmdb`: cancellato.
- `POST /api/configurazione/verifica` e `GET /api/cron/warmup` — **nessun chiamante esterno, nessun monitor**: cancellate entrambe.

### Interventi eseguiti
- Rimossi `scripts/backfill-cjk-titles.js` (-264L), `scripts/migra-watchhistory-indice-medium.js` (-163L), `scripts/backfill-runtime-ignoto.js` (-140L).
- `services/tmdb-daemon/tests/resolveIngestTitle.test.js`: rimosso import `findCompromisedIds` da `scripts/backfill-cjk-titles` e il relativo test (plus import `fs`, `os`, `path`, `duckdb` rimasti inutilizzati). Verificato con `node --test`: 4/4 passati.
- `tests/watchHistoryPerMedium.test.js`: rimosso import e blocco `describe('scripts/migra-watchhistory-indice-medium.js', ...)` (-119L), preservando i test su schema `WatchHistory`, `ProfileBuilder` e `backfillCronologia`.
- `src/api/configurazione.js`: rimossa `POST /api/configurazione/verifica` e import `createTmdbClient` rimasto inutilizzato (-46L); `frontend/src/lib/api.ts`: rimosso `api.validateTmdbKey` (-2L); `tests/domainSurface.test.js`: rimossa la rotta dalle liste/test (-12L).
- `src/pool/index.js`: rimosso ramo morto `if (rawTraktResult?.traktAvailable)` + `traktCount`, binding `tipoSeed`/`isAnimeSeed`/`visti` e parametro `rawTraktResult` da `righeDelGrafo` (-25L netti; `isAnimeContent` resta usato in `convertiSemiPerGrafo`). `tests/ticket01NodeMedAndManifestCache.test.js`: rimosso `rawTraktResult: { traktAvailable: true, ... }`.
- `index.js`: rimossa `GET /api/cron/warmup` (-6L).
- **Totale ticket 08**: 11 file di codice/test, `+3 / -832` (**829 righe nette risparmiate**).

### Note per il ticket 09 (`docs/` non toccati)
- Restano citazioni storiche nei docs di: `scripts/backfill-cjk-titles.js` (`docs/DUCKDB_ARCHITECTURE.md:174`, `docs/TESTING_UTILITIES.md:120`), `scripts/backfill-runtime-ignoto.js` (`docs/TESTING_UTILITIES.md:121`), `scripts/migra-watchhistory-indice-medium.js` (`docs/CHANGELOG.md:42`, `docs/CURA_AND_AGENT_API.md:887,1684`).
- In `frontend/src/lib/api.ts:7` resta solo il commento architetturale che cita `/api/configurazione/verifica` (nessuna chiamata).

### Verifica
- `npx jest`: 5 suite rosse preesistenti identiche alla baseline (`animeOverridesCertify`, `presetBurtonOrdering`, `donghuaCatalog`, `duckDbAndMatchmaker`, `candidateProvider`), 250 passate, 1 skippata; 8 test falliti, 26 skippati, 2450 passati (vs 2455 baseline: -5 test rimossi intenzionalmente per le voci 2 e 4).
- `node --test services/tmdb-daemon/tests/resolveIngestTitle.test.js`: 4/4 passati.
- `npm run lint`: 262 problemi (58 errori, 204 warning) vs 314 baseline (58 errori, 256 warning). Zero nuovi errori.
- `cd frontend && npm run build`: EXIT 0.
