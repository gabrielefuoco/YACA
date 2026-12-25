Status: resolved
Type: task
Blocked by: 01, 02

# 03 — Eviscerazione di ERDB

## Perché

Con i poster su URL pattern (01) e l'ITA nel nome (02), tutto l'apparato di ERDB non serve
più: un container (361 MiB RAM, 2,8 GB di dati), un volume (15,9 GB, 109.887 file), una coda
Redis, un drenatore, un GC, due unit systemd, ~2.750 righe di `src/posters/` e 1.329 righe di
script. Decisione Q14 in [`../decisioni.md`](../decisioni.md).

## Cosa deve uscire

1. **`src/posters/`**: spariscono `erdb/build.js`, `drenaCodaPoster.js`, `drenaPoster.js`,
   `gcPosterCache.js`, `codaEventi.js`, `posterDaEvento.js`, `posterIndex.js`, `sorgenti.js`,
   `volumeContract.js`, `index.js`. Restano `posterResolver.js` (serve ai poster di libreria) e
   `libraryPosterRefresh.js` (semplificato dal ticket 06).
2. **`src/api/staticPosters.js`**: resta solo `/images/fallback` (il PNG 1×1); spariscono
   `/erdb-poster/:file`, `/erdb-poster/health`, `/erdb-poster/versioni` e `getCacheDir` /
   `getStatoVolume` / `leggiVersioniVolume`.
3. **`src/stremio/formatters/posterBadgeVersion.js`** e **`src/assets/fonts/noto-sans.ttf`**
   (il font aveva quell'unico uso).
4. **`src/api/stremio.js`**: rotta legacy `/images/poster/:type/:id/:episode[/:cacheBuster]` e
   `urlPosterDaRottaLegacy`.
5. **`scripts/erdb-builder/`**. *Attenzione: `scripts/push-diff-in-coda.js` **resta** — dal ticket 02 è stato riconvertito a invalidare la cache Redis dei cataloghi al posto della coda poster (non dipende più da `src/posters`).*
5b. **Export legacy in `src/stremio/formatters/StremioFormatter.js`** (lasciati dal ticket 01 per questo ticket): `getErdbId`, `urlPosterComposto`, `urlPosterDaRottaLegacy`, gli import `posterFileName` (da `../../posters/erdb/build`) e `BADGE_IMG_VERSION` (da `./posterBadgeVersion`).
6. **`ops/yaca-poster-eventi.{service,timer}`** e **`ops/yaca-poster-gc.{service,timer}`**;
   in `ops/server.env.example` via `ERDB_CONFIG`, `ERDB_LOCAL_BASE`, `ERDB_CACHE_DIR`; via il
   flag legacy `hasGlobalErdb` da `index.js`, `src/api/profilo.js`, `src/api/configurazione.js`.
7. **`src/infra/ingestionStatus.js:149`**: via il controllo sulla cartella dei poster.
8. **Deploy**: `docker-compose.yml` senza il volume `yaca_erdb_cache`; sul server si ferma e
   rimuove il container `erdb-mate` (`erdb-patch:0.7.5`, porta 3121) e i suoi dati
   (`/home/gabri/erdb-test`, 2,8 GB) e il volume (15,9 GB).
9. Test: aggiornare o togliere le suite dei moduli rimossi.

## Cosa NON deve uscire

- **Nessuna rotta 302 ponte** per `/erdb-poster`: le copertine di libreria si riscrivono al
  sync (Q25 → ticket 06).
- Non si toccano `itaAnnotations`, `animeAiringState`, `posterResolver.js`.
- Niente docs (ticket 09).

## Come si verifica

- `npx jest` verde, `npm run lint` pulito.
- `git grep -i erdb` dopo il lavoro: restano solo citazioni storiche in docs/CHANGELOG (che
  sistema il 09) e nessun codice.
- `docker compose config` valido; `/health` 200; catalogo e scheda serviti con poster dal
  pattern.

## Esito

Rimosso tutto il sottosistema ERDB dal codice, dai file di configurazione, dalle unit systemd e dai test (mantenendo `scripts/push-diff-in-coda.js`, `ops/yaca-doppiaggi.sh`, `itaAnnotations`, `animeAiringState` e `posterResolver.js`).

- **Rimossi (`src/posters/`, `src/api/`, `src/stremio/`, `src/assets/`, `scripts/`, `ops/`)**: `src/posters/erdb/build.js`, `drenaCodaPoster.js`, `drenaPoster.js`, `gcPosterCache.js`, `codaEventi.js`, `posterDaEvento.js`, `posterIndex.js`, `sorgenti.js`, `volumeContract.js`, `index.js`; `src/api/staticPosters.js`; `src/stremio/formatters/posterBadgeVersion.js`; `src/assets/fonts/noto-sans.ttf`; `scripts/erdb-builder/`; `ops/yaca-poster-eventi.{service,timer}`, `ops/yaca-poster-gc.{service,timer}` e `ops/erdb-legion/`.
- **Puliti**: `StremioFormatter.js` (rimossi `getErdbId`, `urlPosterComposto`, `urlPosterDaRottaLegacy`, import `posterFileName` e `BADGE_IMG_VERSION`); `src/api/stremio.js` (rimossa `/images/poster/...`, tenuta `/images/fallback` e rinominata `erdbHeadCache` → `fallbackHeadCache`); `index.js` (tolto `registerStaticPostersRoute` e `posterIndex.caricaSeNecessario()`); `src/api/profilo.js` e `src/api/configurazione.js` (tolto `hasGlobalErdb`); `src/infra/ingestionStatus.js` (tolto check 5 volume poster); `src/models/AddonConfig.js` (tolto `erdbConfig`); `docker-compose.yml` (tolto volume `yaca_erdb_cache`); `.env.example`, `ops/server.env.example`, `secrets.env.example`, `ops/yaca-anime-source-watchdog.timer`, `scripts/qa/preflight-deploy.js`, `scripts/push-diff-in-coda.js` (commento); `frontend/src/hooks/usePresets.ts`, `frontend/src/types/index.ts`, `frontend/src/components/modals/SyncLibraryModal.tsx`.
- **Test**: rimosse 16 suite dei moduli eliminati (`codaEventi`, `drenaCodaPoster`, `drenaPoster`, `erdbBuilder`, `erdbList`, `erdbListAnime`, `gcPosterCache`, `moduloPoster`, `posterDaEvento`, `posterIndex`, `posterInvalidazioneSorgente`, `posterNameConcordance`, `posterRottaArchitettura`, `posterVolumeContract`, `staticPosters`, `staticPostersCoda`); aggiornate `tests/domainSurface.test.js` e `tests/ingestionStatus.test.js`.
- **Non toccati**: `docs/`, `CHANGELOG.md`, `README*.md`, `itaAnnotations`, `animeAiringState`, `posterResolver.js`, `scripts/push-diff-in-coda.js` (funzionalità), `ops/yaca-doppiaggi.sh`.
- **Da fare dopo il deploy sul server**:
  1. Disabilitare e rimuovere le unit systemd `yaca-poster-eventi.{service,timer}` e `yaca-poster-gc.{service,timer}`.
  2. Fermare e rimuovere il container `erdb-mate` (`erdb-patch:0.7.5`, porta 3121) e i suoi dati (`/home/gabri/erdb-test`, ~2,8 GB).
  3. Rimuovere il volume Docker `yaca_erdb_cache` (~15,9 GB) dopo aver applicato il nuovo `docker-compose.yml` (`docker compose up -d --no-build`).
  4. Rimuovere eventuali variabili `ERDB_CONFIG`, `ERDB_LOCAL_BASE`, `ERDB_CACHE_DIR` da `/srv/yaca/.env`.
  5. Verificare `/health` 200 e che cataloghi/schede vengano serviti con i poster dal pattern.
