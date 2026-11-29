# Audit 3 — Synchronous Filesystem I/O on Request Paths

Repo: `C:/Users/gabri/APP/YACA` (read-only audit).
Scope: all `*Sync` calls (`statSync`, `existsSync`, `readFileSync`, `readdirSync`, `openSync`, `readSync`, `closeSync`, `writeFileSync`, `appendFileSync`, `mkdirSync`) in `src/`, `index.js`, and imported `services/` modules reachable from Express request paths.

---

## Executive Finding: Why `posterIndex` Still Fires `statSync` in Production

`src/posters/posterIndex.js` was added to replace per-item `statSync` with an in-RAM `Set`, **but `posterIndex.caricaSeNecessario()` is never called anywhere in `index.js` or `src/`** (it is only called in `tests/posterIndex.test.js`). Consequently, `nomi` stays `null` for the entire process lifetime and `posterIndex.esiste()` (`src/posters/posterIndex.js:72`) **still executes `fs.statSync` on every item** in catalog, meta, preview, and library conversion paths.

---

## 1. Ranked Table of Request-Path Sync I/O (Multiplicity × Cost)

| Rank | File:Line & Call | Route → Call Chain (≤4 hops) | Multiplicity | Changes Between Requests? | Size / Cost |
|---:|---|---|---|---|---|
| 1 | `src/posters/posterIndex.js:72` `fs.statSync(path.join(cartella, nome))` | `GET /:u/catalog/:t/:id.json` (`src/api/stremio.js:256`) → `catalogHandler` (`catalogHandler.js:265,339`) → `formatStremioCatalog` / `applyPostCacheBadges` (`StremioFormatter.js:397,409`) → `urlPosterInCache` → `posterIndex.esiste` | **Up to 20–40×/catalog page** (1×/item without episode/tl badge on build + 1×/item re-formatted post-cache; 1×/meta on `GET /meta`; up to 20× on `POST /api/configurazione/anteprima`; up to 500× in background `LibraryConverterService.convertAll`) | Only on poster write/GC delete (not per request) | Tiny `statSync`, huge multiplicity (`caricaSeNecessario` never called!) |
| 2 | `src/posters/sorgenti.js:39,51` `fs.statSync(target)` + `fs.readFileSync(target, 'utf8')` | `GET /:u/catalog/:t/:id.json` → `catalogHandler` → `StremioFormatter.js:172` (`urlPosterInCache`) → `sorgenti.leggiToken` → `caricaMappa` (also `GET /meta`, `POST /api/configurazione/anteprima`, and `POST /api/profilo/sincronizzazione` → `LibrarySyncService.refreshSyncPosters` → `libraryPosterRefresh.js:170`) | **1× per 60s TTL window** across requests (20–40 lookups/page hit RAM cache; **1× per call if `sorgenti.json` is missing/empty** and entry stays `size === 0` after TTL) | Only when offline builder/drainer updates `sorgenti.json` | **BIG read**: up to `MAX_SORGENTI_KEYS = 200000` (~several MB JSON + sync `JSON.parse` + `Map` rebuild) |
| 3 | `src/api/staticPosters.js:72` `fs.statSync(filePath).isFile()` | `GET /erdb-poster/:file` (`staticPosters.js:299`, and `:286` on miss) → `filePresente(filePath)` | **1× per poster image request** (20+ concurrent requests per Stremio catalog page view; **2× on miss** if `chiediPosterAErdb` returns `false`) | Only when drainer/on-miss writes or GC deletes | Tiny `statSync` (redundant with `res.sendFile` / `posterIndex`) |
| 4 | `src/indice/duckDbStore.js:816,819` `fs.existsSync(moviesParquetPath \| tvParquetPath)` | `GET /:u/catalog/:t/:id.json` / `GET /meta` / `GET /api/ricerca` / `POST /api/profilo/libreria` → `indice.*` / `posterResolver` / `idMapping` → `duckDbStore.query()` | **1× per DuckDB query** (1–4× per catalog/search/meta request; up to 2×/item × 500 in `LibraryConverterService`) | Only on daemon Parquet rebuild | Tiny `existsSync`, unthrottled on every SQL query |
| 5 | `src/ricerca/learnedNames.js:158` `fs.existsSync(dirname(dbPath))` | `GET /:u/catalog/:t/yaca_search_*.json` → `catalogHandler` → `ricercaUnificata` → `enrichTier2Items` (`tier2Enrich.js:198`) → `rememberLearnedName` → `learnNames` (`learnedNames.js:310`) | **Up to 20× per search page** (1× sync per enriched Tier-2 item in `canWrite()`, plus 1× in deferred `store.write`) | Only if `/data/tmdb` dir is mounted/unmounted | Tiny `existsSync` (note: `better-sqlite3` `write()` also runs sync SQLite in `setTimeout(0)`) |
| 6 | `src/pool/semiNuovi.js:39,41` `fs.statSync(p)` + `fs.readFileSync(p, 'utf8')` | `GET /:u/catalog/:t/yaca_hero_*.json` → `catalogHandler` → `hybridServing` (`composeCandidateIds`) → `pool/index.js:476` (`righeDelGrafo` → `espandiSemi` → `caricaVoci`) | **1× `statSync` per Hero pool build** (no TTL; `readFileSync` only when `mtimeMs` changes; if `collocati.json` absent, throws ENOENT on every build) | Only when offline collocatore updates `collocati.json` | Tiny `statSync` + small/medium JSON `readFileSync` |
| 7 | `src/ricerca/learnedNames.js:217` `fs.existsSync(this.dbPath)` | `GET /api/ricerca?tipo=titolo` or Stremio search → `candidatiLocali` (`ricercaUnificata.js:57`) → `tier2Search.searchLearnedTitles` → `searchLearnedNames` → `store.search` | **1× per title search request** (plus `:115` `existsSync(dirname)` on cold `_open()`) | Only when first learned name is written | Tiny `existsSync` (plus sync `better-sqlite3` `.all()`) |
| 8 | `src/catalog/itaAnnotations.js:37,60` `fs.existsSync('/data/tmdb')` + `fs.existsSync(filePath)` | `GET /:u/catalog/:t/:id.json` (`badges.js:116`) or `GET /meta` (`stremio.js:292` → `isMetaDubbed` → `meta.js:315`) → `itaAnnotations.getSnapshot()` | **1× per 60s TTL window** when file exists, **OR 2× per catalog/meta request when `ita_annotations.jsonl` is absent** (`suErrore: 'emptyAndRetry'` does not cache misses) | Only on 12h `doppiaggi-source` timer | Tiny `existsSync` (body read uses async `createReadStream`) |
| 9 | `src/indice/duckDbStore.js:927` `fs.existsSync(parquetPath)` | `GET /:u/meta/:t/:id.json` → `metaHandler` (`meta.js:429`) → `resolveImdbIdPerEpisodi` → `resolveImdbIdFromDump` → `duckDbStore.resolveTmdbToImdb` | **1× per non-anime `meta` request** with `tmdb:`/`kitsu:` ID and episodes | Only on daemon Parquet creation/removal | Tiny `existsSync` |
| 10 | `src/indice/duckDbStore.js:431,432` `fs.existsSync(dbPath)` + `fs.statSync(dbPath)` | Any `duckDbStore.query()` → `ensureFreshHandle()` | **1× `existsSync` + 1× `statSync` per 10s** (`checkIntervalMs = 10000`) | Only when daemon swaps `catalog.duckdb` | Tiny `existsSync` + `statSync` |
| 11 | `src/indice/tier1Promotion.js:99,229,277-286,318,322` `existsSync`, `statSync`, `openSync`, `readSync`, `closeSync`, `mkdirSync`, `appendFileSync` | `GET /:u/meta/:t/:id.json` (DuckDB miss) → `metaHandler` (`meta.js:406`) → `schedulePromotion` (fire-and-forget on event loop) → `promoteOnOpen` | **1× per uncached Tier-2 `meta` miss** (up to 4 `existsSync` in `hasTier1Id`/`promoteToTier1` + 1 `mkdirSync` + 1 `statSync` + 1 `openSync`/`readSync`/`closeSync` + 1 `appendFileSync`) | Changes as titles are promoted | Tiny metadata syscalls + single-line append (runs on main event loop) |
| 12 | `src/posters/volumeContract.js:88,103,272` `existsSync` + `readFileSync('versioni.json')` | `GET /erdb-poster/:file` miss (`staticPosters.js:223` → `leggiVersioniVolume`); `GET /erdb-poster/health` & `/erdb-poster/versioni` (`staticPosters.js:235,242` → `getStatoVolume`) | **1–2× `existsSync` + 1× `readFileSync` per on-miss render or poster health check** | Only when drainer/builder/staticPosters writes `versioni.json` | Tiny JSON (~200 B) |
| 13 | `index.js:119,120` `fs.existsSync` + `fs.readFileSync('frontend/out/version.json')` | `GET /health` (`index.js:142`) → `leggiVersioneFrontend()` | **1× `existsSync` + 1× `readFileSync` per `/health` request** | Only on frontend volume redeploy | Tiny JSON (~100 B) |
| 14 | `index.js:220` `fs.existsSync(frontendIndexPath)` | `GET /*` SPA catch-all (`index.js:219`) | **1× per SPA HTML navigation request** | Only if `frontend/out` mount changes | Tiny `existsSync` (followed by async `res.sendFile`) |
| 15 | `index.js:75,79` `fs.existsSync(filePath)` / `altPath` | `GET /fiamma_yaca.png`, `GET /logo_yaca.png` (`index.js:69`) | **1–2× per branding image request** | Never at runtime | Tiny `existsSync` |
| 16 | `src/indice/tier2.js:433` & `src/indice/people.js:351` `fs.existsSync(dbPath)` | `GET /api/ricerca` or Stremio search → `Tier2SearchClient.init()` / `PeopleSearchClient.init()` | **1× on cold start** (or **1× per search** if `.db` absent; 60s backoff for `people.db` errors) | Only when `.db` created/replaced | Tiny `existsSync` (note: SQLite queries via `better-sqlite3` are also sync) |
| 17 | `services/tmdb-daemon/tmdbDumpStore.js:218,220,256,257,291,293` + `src/infra/ingestionStatus.js:87,88,122,123` + `src/anime/mapping.js:35,44,46,150,160` | `GET /api/admin/tmdb-dump/status` (`admin.js:68`) & `GET /api/admin/ingestion-status` (`admin.js:79`) → `tmdbDumpStore.loadStatus()` / `getIngestionStatus()` | **Admin-only, 1×/request**: 13+ `existsSync`, 9 `statSync`, 2 small `readFileSync` (`cursor.json`, `dump_status.json`), plus 1 `readFileSync` of `anime-mappings.json` (multi-MB) when 60s TTL expires | Daemon artifacts update hourly/daily | Admin-only; `anime-mappings.json` `readFileSync` is big (multi-MB) on TTL miss |

*(Startup-only sync I/O excluded from request paths: `src/stremio/formatters/posterBadgeVersion.js:14-15` at module load; `src/indice/HierarchicalGraph.js:19-20` in singleton constructor; `src/anime/mapping.js:150,160` at boot `index.js:47`.)*

---

## 2. Domain Breakdown (Items 1–4 Check)

1. **`meta` path**: `src/clients/tmdb.js` and `src/anime/airing.js` have **zero sync I/O**. Sync I/O on `GET /:userHandle/meta/:type/:id.json` comes from:
   - `src/api/stremio.js:282` → `sanitizeCatalogMeta` → `urlPosterInCache` → `posterIndex.esiste` (`statSync`) + `sorgenti.leggiToken` (`caricaMappa` 60s TTL `statSync` + big `readFileSync`);
   - `src/api/stremio.js:292` → `isMetaDubbed` → `itaAnnotations.getSnapshot()` (`existsSync` x2 on TTL miss or every request if file absent);
   - `src/stremio/meta.js` → `indice.resolveImdbIds` / `indice.getMetaDetails` / `indice.resolveTmdbToImdb` (`duckDbStore.js:816,819,927,431-432`) and fire-and-forget `schedulePromotion` (`tier1Promotion.js`).
2. **`library` path**: `src/library/reader.js`, `seeds.js`, `libraryWatchedService.js`, `conversionStateMachine.js`, and `GET /api/profilo/libreria`, `DELETE /api/profilo/libreria/:itemId`, `PUT /api/profilo/libreria/ordine`, `GET|POST /api/profilo/libreria/visti` have **zero sync I/O**. Sync I/O enters only via:
   - `POST /api/profilo/libreria` → `resolvePoster` (`duckDbStore.query`) + background `LibraryConverterService.convertAll` (up to 500 items calling `queryRaw`, `resolvePoster`, and `sanitizeCatalogMeta` → `posterIndex.esiste` + `sorgenti.leggiToken`);
   - `POST /api/profilo/sincronizzazione` → `syncAllStremioData` → `LibrarySyncService.syncLibraryForUser` (`resolvePoster` + `refreshSyncPosters` → `libraryPosterRefresh.js:170` → `sorgenti.leggiToken`).
3. **`profile` path**: `src/profile/**` (`impressions.js`, `ProfileScorer.js`, `cataloghiEsplora.js`, `attivazioneModi.js`, `context.js`, `door.js`, `modo.js`) and all `/api/profilo/*` read/mode/catalog routes have **zero sync I/O** (only `ProfileBuilder.syncStremioData` in background sync calls `indice.resolveImdbIds` → `duckDbStore.query`).
4. **`posters` (`src/posters/**`)**:
   - **Remaining sync calls after today's fix**: `posterIndex.js:72` (`statSync`, still firing 100% of the time because `caricaSeNecessario()` is never called), `sorgenti.js:39,51` (`statSync` + multi-MB `readFileSync` every 60s), `volumeContract.js:88,103,224,272` (`existsSync` + `readFileSync` of `versioni.json`), plus `staticPosters.js:72` (`statSync` per image request).
   - **Are drainer and GC the only writers?** **No.** Writers to `ERDB_CACHE_DIR` (`/data/erdb-cache`) are:
     1. `src/api/staticPosters.js:211,225` (`chiediPosterAErdb` → `drenaPoster.scrivi` + `scriviVersioniVolume`) — **in-process** in Express on `/erdb-poster/:file` cache miss; calls `posterIndex.aggiungi`.
     2. `src/posters/drenaCodaPoster.js` (`drenaPoster.scrivi` + `scriviVersioniVolume`) — runs **out-of-process** via systemd timer (`ops/yaca-poster-eventi.service`); its `posterIndex.aggiungi` only updates the short-lived CLI process, **not** Express's `posterIndex`!
     3. `src/posters/gcPosterCache.js` — deletes expired/tmp files; if run as CLI (`require.main === module`), its `posterIndex.rimuovi` also runs **out-of-process**.
     4. `src/posters/erdb/build.js` — offline dump builder writing posters, `report.json`, `versioni.json`, and `sorgenti.json` (`scriviMappa`).

---

## 3. Hot Paths with Zero Sync I/O (Clean Bill of Health)

Verified free of any direct or transitive `*Sync` filesystem calls:
1. `GET /manifest.json` & `GET /:userHandle/manifest.json` (`src/api/stremio.js:174,182` → `resolveProfileShelves` → `library.semiDi` + `graphClient.scaffali` + `buildManifest`).
2. `GET /:userHandle/stream/:type/:id.json` (`src/api/stremio.js:305`).
3. `GET /sync-status/:userId` (`src/api/stremio.js:313`).
4. `GET /:userHandle/configure`, `GET /images/poster/...`, `GET /images/fallback` (`src/api/stremio.js:346,367,422`).
5. All Auth routes: `POST /api/auth/login`, `GET /api/auth/me`, `POST /api/auth/logout`, `POST /api/auth/stremio`, `GET|POST|DELETE /api/auth/trakt*`, `GET /api/trakt/health`, plus `POST /stremio-auth`, `/check-user`, `/stremio-addon-update`, `/trakt/device/*` (`src/api/auth/index.js`, `src/api/stremio.js`).
6. Profile & Library read/mode/order/watched routes (`src/api/profilo.js`): `GET /api/profilo`, `GET|POST /api/profilo/modi*`, `GET|POST /api/profilo/cataloghi*`, `GET /api/profilo/libreria`, `DELETE /api/profilo/libreria/:itemId`, `PUT /api/profilo/libreria/ordine`, `GET|POST /api/profilo/libreria/visti`, `GET /api/profilo/sincronizzazione`, `POST /api/profilo/aggiorna` (and all of `src/profile/impressions.js`, `ProfileScorer.js`, `cataloghiEsplora.js`, `src/library/reader.js`, `src/library/seeds.js`).
7. Config & Preset routes (`src/api/configurazione.js`, `index.js`): `POST /api/configurazione`, `POST /api/configurazione/verifica`, `GET /api/configurazione/preset`, `POST /api/configurazione/nome`, `GET /api/presets`, `POST /api/clear-cache`, `GET /api/cron/warmup`.
8. TMDB proxy & non-title search (`src/api/tmdb.js`, `src/api/ricerca.js` for `tipo=genere|keyword|persona`, `src/clients/tmdb.js`, `src/anime/airing.js`).
9. Admin metrics & cache flush (`GET /api/admin/metrics`, `POST /api/admin/system/flush`).

---

## 4. Candidates for the Same In-RAM Index / Async-Reload Pattern

1. **`src/posters/posterIndex.js` (wire + cross-process refresh)**: Call `posterIndex.caricaSeNecessario()` at Express startup in `index.js`, and add a periodic async `ricarica()` TTL (e.g. 60s–5m) or mtime check because `drenaCodaPoster.js` and `gcPosterCache.js` modify `/data/erdb-cache` out-of-process.
2. **`src/posters/sorgenti.js` (`caricaMappa`)**: Keep the in-RAM `Map`, but load/reload `sorgenti.json` via async `fs.promises.stat` + `fs.promises.readFile` (or background refresh on TTL expiry returning stale `Map` immediately), and avoid re-statting on every call when the file is absent (`entry.map.size === 0` currently forces reload attempts on every TTL expiry; track `loaded: true` or `lastErrorAt`).
3. **`src/api/staticPosters.js` (`filePresente`)**: Check `posterIndex` first (once wired), or replace `fs.statSync` with `fs.promises.stat` / direct `res.sendFile` (which already handles `ENOENT` asynchronously in its callback).
4. **`src/indice/duckDbStore.js` (`moviesParquetPath` / `tvParquetPath` / `dbPath` checks)**: Cache `hasMoviesParquet` / `hasTvParquet` flags in RAM updated at `init()`, `_reopenDueToSwap()`, and `close()` (instead of `fs.existsSync` on every single SQL query and `resolveTmdbToImdb`), and make `ensureFreshHandle()` use `fs.promises.stat`.
5. **`src/pool/semiNuovi.js` (`caricaVoci`)**: Add an in-RAM TTL (e.g. 60s) + async `fs.promises.stat`/`readFile` (or `snapshotDaArtefatto`) so `collocati.json` isn't `statSync`ed on every Hero pool build (especially when absent).
6. **`src/catalog/itaAnnotations.js` & `src/ricerca/learnedNames.js`**:
   - In `itaAnnotations.js`, switch `suErrore` (or absence) to respect `ttlMs` (`60s`) so a missing `ita_annotations.jsonl` doesn't trigger 2× `existsSync` on every catalog/meta request; resolve `/data/tmdb` once at startup or use `fs.promises.access`.
   - In `learnedNames.js`, cache `dirExists` / `dbExists` in memory with a TTL (or open once lazily with `fs.promises.access`) instead of `fs.existsSync` on every `learnNames` (20×/search) and `searchLearnedNames`.
7. **`src/posters/volumeContract.js` & `index.js` (`/health`, SPA catch-all, branding PNGs)**:
   - Cache `leggiVersioneFrontend()` (`index.js:116`) and `frontendIndexPath` existence once at boot (or async `fs.promises` with TTL); remove `fs.existsSync` in `/fiamma_yaca.png` & `/logo_yaca.png` by using async `res.sendFile` fallback.
   - Cache `versioni.json` + cache dir existence in `volumeContract.js` with a short TTL or async `fs.promises` reload.
