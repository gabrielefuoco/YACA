# Read-Only Staleness Audit (Audit 4)

Scope audited: `index.js`, `src/**`, `services/**` (excluding `_archivio-v10`, `data`, `fixtures`), `scripts/**`, `ops/**`, `docs/**`, root `*.md`, `docker-compose.yml`, `Dockerfile`, `frontend/src/**`.

## Summary Counts

| Category | Count | Notes |
|---|---:|---|
| 1. Exports with zero external non-test callers | **253** (247 unique symbol@line, **29** dead everywhere including 0 tests) | 149 JS/CJS in `src/` & `services/tmdb-daemon/`, 64 JS in `services/{anime,doppiaggi}-source/`, 40 TS/TSX in `frontend/src/` |
| 2. Files unreachable from any entry point | **18** non-script modules (**2** app/UI, **14** `graph_dense` shims, **2** offline/archive) + **30** standalone scripts/fetchers | `src/models/UserCredentials.js`, `frontend/src/components/ui/badge.tsx`, `services/graph_dense/*.py` (14) |
| 3. Dead / mismatched config env vars | **14** documented/set but never read; **31** read in code but absent from `.env`/`ops/server.env.example`/`docker-compose.yml` | Includes `TORRENTIO_URL`, `PROXY_ADDON_URL`, `MISTRAL_API_KEY`, `CORS_ALLOWED_ORIGINS`, `R2_*` |
| 4. Stale docs (sample of **45** references checked) | **39** broken references in living docs (`docs/*.md`, `README*.md`) + **1** broken API route ref | Excludes `docs/storico-script.md`, `docs/CHANGELOG.md`, `docs/todo/` |
| 5. Stale comments in last 20 commits (`git log -20`) | **12** verified stale comment blocks across 6 recently touched files | `index.js`, `src/api/stremio.js`, `src/api/auth/index.js`, `src/ricerca/compilatore.js`, `services/graph/servizio.py`, `src/config.js` |
| 6. Unset feature flags & constant leftovers | **6** unset runtime flags (`process.env.X` nowhere in ops/compose/.env); **0** `if (false)`/`\|\| true` leftovers | `DISABLE_MANIFEST_RECONCILE`, `RICERCA_ESPANSIONE*`, `TMDB_CAP_LIMIT`, `ERDB_CONFIG` (zombie flag) |

---

## Top 30 Findings — Ranked by `(Risk of Lying to a Future Reader × Size)`

### 1. [should-fix] `docs/ALGORITHMS.md:8-10,25,28,36,41,46,49,70,88,112,156,190,221-231,263,280-281`
- **What is stale**: Entire document describes the retired `src/engines/` + `src/profile/dnaEngine.js` + `src/db/duckDbStore.js` architecture (22 broken relative links to deleted files) instead of `src/profile/` + `src/pool/` + `src/indice/duckDbStore.js`.
- **rg proof**: `rg -n "src/engines/|dnaEngine|src/db/duckDbStore" src index.js` → 0 code files (only migration comments in `src/library/traktFetchers.js:5`, `src/profile/vectorElements.js:5`, `src/library/syncRecommendations.js:5`, `src/profile/profileContext.js:5`).
- **Action**: `update the doc` — rewrite links and module map in `docs/ALGORITHMS.md` to point to `src/profile/`, `src/pool/`, `src/indice/duckDbStore.js`, and `src/indice/HierarchicalGraph.js`.

### 2. [should-fix] `src/api/tmdb.js:8-123` & `index.js:181,184-207` (4 dead route groups / 7 endpoints)
- **What is stale**: `src/api/tmdb.js` exposes 5 legacy routes (`/api/tmdb/search/multi`, `/keyword`, `/person`, `/genre`, `/api/validate-tmdb-key`), `index.js:184` exposes `GET /api/presets`, `index.js:199` exposes unauthenticated `POST /api/clear-cache`, and `index.js:148` exposes `GET /api/cron/warmup` (HF Space keep-alive). `frontend/src/lib/api.ts:5-8` explicitly retired all of them in favor of `/api/ricerca`, `/api/configurazione/verifica`, `/api/configurazione/preset`, and `/api/profilo/aggiorna`.
- **rg proof**: `rg -n "tmdb/search|validate-tmdb-key|/api/clear-cache|/api/presets|cron/warmup" frontend/src ops scripts` → 0 callers (only comment in `frontend/src/lib/api.ts:8`).
- **Action**: `delete` — delete `src/api/tmdb.js`, unmount line 181, and remove `/api/presets`, `/api/clear-cache`, `/api/cron/warmup` from `index.js`.

### 3. [should-fix] `README.md:21,61,80,93,183,190` & `README.it.md:21,61,80,93,183,190`
- **What is stale**: Both root READMEs claim: (a) natural-language search needs `MISTRAL_API_KEY` (removed 26/11/2026 per `docs/AI_ENGINE.md:5-9`), (b) `POST /raccomanda` is live in Serving table (removed 26/11/2026 per `services/graph/servizio.py:8-9`), (c) `tmdb-daemon` uses `1024 MB` (`docker-compose.yml:144` sets `2048m`), (d) `CORS_ALLOWED_ORIGINS` is a config env var (never read anywhere; `index.js:62` hardcodes `origin: '*'`).
- **rg proof**: `rg -n "MISTRAL_API_KEY|CORS_ALLOWED_ORIGINS|/raccomanda" src services index.js frontend/src` → 0 runtime occurrences (only comment in `services/graph/servizio.py:8`).
- **Action**: `update the doc` — update `README.md` and `README.it.md` to remove `MISTRAL_API_KEY`, `CORS_ALLOWED_ORIGINS`, `POST /raccomanda`, and update `tmdb-daemon` memory to `2048 MB`.

### 4. [should-fix] `docs/FRONTEND.md:150,162,166,196`
- **What is stale**: Links to deleted components `ProfileManager.tsx` (removed in `0dd14538`), `DnaAndAiPanel.tsx`, `DnaBarChart.tsx`, and documents removed endpoint `/api/profiles/:id/analytics`.
- **rg proof**: `rg -n "ProfileManager|DnaAndAiPanel|DnaBarChart|/api/profiles" frontend/src src index.js` → 0 occurrences.
- **Action**: `update the doc` — remove deleted component links and replace `/api/profiles/:id/analytics` with current `/api/profilo` / `DashboardPage.tsx` flow.

### 5. [should-fix] `services/graph_dense/` (14 Python shim files)
- **What is stale**: `services/graph_dense/__init__.py` and 13 module shims (`amore.py`, `amore_res.py`, `build_graph.py`, `config.py`, `contesti.py`, `contesti_tipo.py`, `crewprop.py`, `data.py`, `listsem.py`, `provenance.py`, `scelta_k.py`, `trakt.py`, `tribu_gusto.py`) exist only to proxy `.scratch/graph_dense-archive`; nothing in `services/graph/`, `services/keyword-graph/`, `scripts/`, or `tests/` imports `graph_dense` (only `services/graph/build/config.py:9` reads `services/graph_dense/data` as data dir).
- **rg proof**: `rg -n "graph_dense" src services scripts ops -g "!services/graph/recipes/V45.lock.json"` → 0 `import`/`from` statements outside `services/graph_dense/` itself.
- **Action**: `delete` — delete the 14 `.py` files in `services/graph_dense/` while keeping `services/graph_dense/data/` (or moving data refs).

### 6. [should-fix] `src/models/UserCredentials.js:1-17` & `src/models/UserAccount.js:10,19` & `src/configurazione/index.js:11`
- **What is stale**: `UserCredentials` schema is unreachable from any entry point and never imported; `UserAccount.js:10,19` and `configurazione/index.js:11` falsely claim passwords live in `UserCredentials` (auth delegates to Stremio API in `src/api/auth/index.js:89`).
- **rg proof**: `rg -n "UserCredentials" src services scripts index.js tests` → 0 imports/callers (only comments in `UserAccount.js` and `configurazione/index.js`).
- **Action**: `delete` — delete `src/models/UserCredentials.js` and remove stale migration comments in `UserAccount.js` and `configurazione/index.js`.

### 7. [should-fix] `index.js:61,113-115,146-150,215,256` (recent commit `8c8e4f87` / `86187894`)
- **What is stale**: Five misleading comments in the app entry point:
  - `:61`: "CORS configurabile tramite variabile d'ambiente" (line 62 hardcodes `origin: '*'`).
  - `:113` & `:215`: "Il frontend non viaggia con l'immagine: e' una cartella montata" / "Se il volume frontend/out è vuoto" (`Dockerfile:15-30` & `docker-compose.yml:56-57` bake `frontend/out` inside the image).
  - `:146-147`: HF Space Scale-to-Zero / Uptime Robot keep-alive doc above `/api/cron/warmup` (HF Space retired).
  - `:256`: "L'auto-deploy del Cloudflare Worker è stato spostato nelle GitHub Actions (.github/workflows/deploy.yml)" (`deploy.yml` only builds/pushes the Docker image to GHCR).
- **rg proof**: `rg -n "CORS_ALLOWED_ORIGINS|cloudflare" .github/workflows/deploy.yml src index.js` → 0 matches for `CORS_ALLOWED_ORIGINS` or Cloudflare Worker in `deploy.yml`.
- **Action**: `update the doc` / `delete` — remove lines 146-150, 256 and update lines 61, 113-115, 215.

### 8. [should-fix] `ops/server.env.example:77,80,83,102-105` & `docs/DEPLOYMENT_HOME_SERVER.md:12,18,102-115,292`
- **What is stale**: `ops/server.env.example` documents dead env vars `TORRENTIO_URL` (`:77`), `PROXY_ADDON_URL` (`:80`), `ERDB_CONFIG` (`:83`), and unread `R2_ACCOUNT_ID`/`R2_ACCESS_KEY_ID`/`R2_SECRET_ACCESS_KEY`/`R2_BUCKET` (`:102-105`, rclone uses `R2_DESTINATION` and `rclone.conf`). `DEPLOYMENT_HOME_SERVER.md` still instructs operators to copy `MISTRAL_API_KEY` (`:12,18`), set `TORRENTIO_URL` (`:292`), and run archived `python3 -m graph.uscite` (`:102-115`, moved to `services/graph/_archivio-v10/uscite.py`).
- **rg proof**: `rg -n "TORRENTIO_URL|PROXY_ADDON_URL|R2_ACCOUNT_ID|R2_ACCESS_KEY_ID|R2_SECRET_ACCESS_KEY|R2_BUCKET" src services scripts ops index.js` → 0 reads in code or `ops/*.sh`; `rg -n "uscite\.py" services/graph/ -g "!_archivio-v10/**"` → only comment refs in `parametri.py`/`canon.py`.
- **Action**: `update the doc` — remove dead vars from `ops/server.env.example` and update `docs/DEPLOYMENT_HOME_SERVER.md`.

### 9. [should-fix] `services/graph/Dockerfile:6,15-18` & `services/graph/servizio.py:52-54`
- **What is stale**: `services/graph/Dockerfile:6` claims `Il contesto di build è questa cartella (v. docker-compose.yml)` (`docker-compose.yml:74` explicitly removed `build:`), and `:15-16` set `ENV V45_TRANSIZIONE_PATH=/app/services/graph/data/v45-transizione/...` and `V45_VICINI_PATH=/app/services/graph/data/v45-vicini100/...` (outdated `v45-*` paths and legacy env names; `docker-compose.yml:85-86` uses `YACA_TRANSIZIONE_PATH` and `v46-*`). `servizio.py:52-54` claims `motore.py è conservato sul disco` (`motore.py` was moved to `_archivio-v10/motore.py` in `5c3a2d28`).
- **rg proof**: `rg -n "v45-transizione|v45-vicini100" docker-compose.yml services/graph` → only `services/graph/Dockerfile:15-16`; `rg --files services/graph -g "*motore*"` → only `services/graph/_archivio-v10/motore.py`.
- **Action**: `update the doc` / `wire it` — update `services/graph/Dockerfile` default `ENV`s to `YACA_*` / `v46-*` and fix comments in `Dockerfile` and `servizio.py`.

### 10. [should-fix] `index.js:194`, `src/api/profilo.js:71`, `src/api/configurazione.js:353`, `frontend/src/hooks/usePresets.ts:9,19,27` (`ERDB_CONFIG` / `hasGlobalErdb`)
- **What is stale**: `secrets.env.example:41` marks `ERDB_CONFIG` OBSOLETE, yet backend routes still compute `hasGlobalErdb: Boolean(process.env.ERDB_CONFIG)` and `usePresets.ts` stores/returns `hasGlobalErdb`, which zero frontend components consume.
- **rg proof**: `rg -n "hasGlobalErdb" frontend/src src index.js` → defined in `index.js:194`, `profilo.js:71`, `configurazione.js:353`, `usePresets.ts:9,19,27`; 0 consumers in `frontend/src/components` or `frontend/src/app`.
- **Action**: `delete` — remove `hasGlobalErdb` / `ERDB_CONFIG` reads from `index.js`, `profilo.js`, `configurazione.js`, and `usePresets.ts`.

### 11. [should-fix] `src/api/stremio.js:229-232` (recent commit `8c8e4f87`)
- **What is stale**: 4-line docblock describing `Sync Status Polling endpoint (Phase 0.4: Dumb Frontend Pattern)` (`syncStatus.isSyncing`) sits directly above `router.get('/:userHandle/configure', ...)` after the sync-status route was removed from `stremio.js`.
- **rg proof**: `rg -n "sync-status" src/api/stremio.js index.js` → 0 matches.
- **Action**: `delete` — delete lines 229-232 in `src/api/stremio.js`.

### 12. [should-fix] `frontend/src/lib/shelfPresentation.ts:1,3-49,51-58`
- **What is stale**: Exports `quantizeSliderValue`, `ShelfBadgeResult`, `getShelfBadge`, `FormattedShelfSeed` (and imports unused `HeroCatalogUiGroup`) with zero callers anywhere; only `formatShelfSeeds` is imported (`CatalogItem.tsx:10`).
- **rg proof**: `rg -n "quantizeSliderValue|getShelfBadge|ShelfBadgeResult|FormattedShelfSeed|HeroCatalogUiGroup" frontend/src` → 0 callers outside `shelfPresentation.ts` (and `HeroCatalogUiGroup` only in `types/index.ts:269`).
- **Action**: `delete` — remove `quantizeSliderValue`, `getShelfBadge`, `ShelfBadgeResult`, `FormattedShelfSeed`, and unused import `HeroCatalogUiGroup`.

### 13. [should-fix] `frontend/src/lib/api.ts:105-106,137-138` (`authGuest`, `generateMergedName`)
- **What is stale**: `api.authGuest` calls `POST /api/auth/guest` (a route that does not exist anywhere on the backend!) and `api.generateMergedName` calls `POST /api/configurazione/nome`; neither has any caller in `frontend/src/`.
- **rg proof**: `rg -n "auth/guest|authGuest|generateMergedName" src frontend/src index.js` → only `frontend/src/lib/api.ts:105-106,137-138`.
- **Action**: `delete` — remove `authGuest` and `generateMergedName` from `frontend/src/lib/api.ts` (and check `/api/configurazione/nome` in `src/api/configurazione.js:363`).

### 14. [should-fix] `docs/INDEX.md:152,156,160,171` (recent commit `87b8c67b`)
- **What is stale**: Env table documents removed `MISTRAL_API_KEY` (`:152`) and unread `CORS_ALLOWED_ORIGINS` (`:160`), points `GRAPH_SERVICE_URL` to non-existent `src/pool/graphClient.js` (`:156`, actual is `src/clients/graphClient.js`), and lists `src/data/bolle.json` (`:171`, deleted and gitignored).
- **rg proof**: `rg --files src/pool src/data` → no `graphClient.js` in `src/pool/`, no `bolle.json` in `src/data/`.
- **Action**: `update the doc` — remove `MISTRAL_API_KEY`, `CORS_ALLOWED_ORIGINS`, `bolle.json` entry, and fix `src/clients/graphClient.js` path.

### 15. [should-fix] `docs/STREMIO_INTERNALS.md:72,105` & `docs/KITSU_MAPPING.md:45` & `docs/PRESETS_DATE.md:190,209`
- **What is stale**: Multiple living docs point to deleted legacy paths: `src/handlers/metaHandler.js`, `src/handlers/catalogHandler.js`, `src/utils/stremioAddon.js`, `src/builder.js` (migrated to `src/stremio/meta.js`, `src/stremio/catalogHandler.js`, `src/stremio/manifest.js`).
- **rg proof**: `rg --files src/handlers src/utils src/builder.js` → paths do not exist (`0` files).
- **Action**: `update the doc` — update paths in `STREMIO_INTERNALS.md`, `KITSU_MAPPING.md`, and `PRESETS_DATE.md` to `src/stremio/*`.

### 16. [should-fix] `docs/CATALOG_LOGIC.md:37,81,144` & `docs/EPISODE_BADGES.md:143` (recent commit `051cf1b9`, `2d634eba`)
- **What is stale**: `CATALOG_LOGIC.md:37` links to `src/handlers/catalogHandler.js`; `:81` tells devs to run `node scripts/qa/verifyTypeSelectors.js` (deleted in `87b8c67b`); `:144` and `EPISODE_BADGES.md:143` refer to `src/data/animeAiringState.js` (now `src/anime/airing.js`).
- **rg proof**: `rg --files scripts/qa/verifyTypeSelectors.js src/data/animeAiringState.js src/handlers/catalogHandler.js` → 0 files found.
- **Action**: `update the doc` — update paths to `src/stremio/catalogHandler.js` and `src/anime/airing.js`, and remove the deleted `verifyTypeSelectors.js` command.

### 17. [should-fix] `docs/INTEGRATIONS.md:14,106,126-127`
- **What is stale**: `:14` links to deleted `src/utils/stremioAddon.js`, `:106` links to deleted `src/engines/hybridRecommendations.js`, and `:126-127` documents `/api/cron/warmup` for UptimeRobot cold-start mitigation (HF Space retired).
- **rg proof**: `rg --files src/utils/stremioAddon.js src/engines/hybridRecommendations.js` → 0 files found.
- **Action**: `update the doc` — update links to `src/stremio/collection.js` and `src/pool/index.js`, and remove `/api/cron/warmup` section.

### 18. [should-fix] `docs/LIBRARY_MODULE.md:25,121`
- **What is stale**: `:25` links to `src/library/context.js` for `resolveLibraryContext` (actually exported from `src/library/index.js:55`), and `:121` cites `src/cache/posterDaEvento.js` (lives in `src/posters/posterDaEvento.js`).
- **rg proof**: `rg -n "resolveLibraryContext" src/library/` → `src/library/index.js:55`; `rg --files src/cache/posterDaEvento.js` → 0 files.
- **Action**: `update the doc` — fix links to `src/library/index.js` and `src/posters/posterDaEvento.js`.

### 19. [should-fix] `docs/TESTING_UTILITIES.md:96`, `docs/TIMER_DOPPIAGGI.md:128`, `docs/TIMER_POSTER.md:11`
- **What is stale**: All three ops/testing docs point to `src/cache/codaEventi.js` (also echoed in `scripts/push-diff-in-coda.js:51`), whereas `codaEventi.js` lives in `src/posters/codaEventi.js`.
- **rg proof**: `rg --files src -g "*codaEventi*"` → `src/posters/codaEventi.js` (not `src/cache/`).
- **Action**: `update the doc` — change `src/cache/codaEventi.js` to `src/posters/codaEventi.js` in all 3 docs and `scripts/push-diff-in-coda.js:51`.

### 20. [should-fix] `docs/RECOMMENDATION_GRAPH.md:39` (recent commit `87b8c67b`)
- **What is stale**: Architecture diagram displays `[services/graph/motore.py] + [camminata.py] + [bubbles.py]`, both `motore.py` and `bubbles.py` were archived into `services/graph/_archivio-v10/`.
- **rg proof**: `rg --files services/graph -g "*motore*" -g "*bubbles*"` → only under `services/graph/_archivio-v10/`.
- **Action**: `update the doc` — replace diagram box with `services/graph/runtime/engine.py` + `camminata.py` + `interessi.py`.

### 21. [should-fix] `src/posters/index.js:89-93` & `src/indice/index.js:336` & `src/ricerca/semiTitoli.js:483` & `services/tmdb-daemon/tmdbDumpDaemon.js:649`
- **What is stale**: Barrel/module exports with **zero callers in app, scripts, OR tests**: `leggiMappaSorgenti`, `leggiTokenSorgente`, `scriviTokenSorgente`, `scriviMappaSorgenti`, `resetCacheSorgenti` (`src/posters/index.js:89-93`), `grafoGerarchico` (`src/indice/index.js:336`), `svuotaCache` (`src/ricerca/semiTitoli.js:483`), and `getDumpStatus` (`services/tmdb-daemon/tmdbDumpDaemon.js:649`).
- **rg proof**: `rg -n "\b(leggiMappaSorgenti|leggiTokenSorgente|scriviTokenSorgente|scriviMappaSorgenti|resetCacheSorgenti|grafoGerarchico|svuotaCache|getDumpStatus)\b" src services scripts tests index.js` → 1 occurrence each (only their own export line, except `svuotaCache` defined+exported in `semiTitoli.js`).
- **Action**: `delete` — remove these 8 dead exports (and `svuotaCache` function body).

### 22. [should-fix] `frontend/src/components/ui/badge.tsx` (unreachable UI component)
- **What is stale**: Complete shadcn `Badge` component (`Badge`, `badgeVariants`, `BadgeProps`) is never imported anywhere in `frontend/src/`.
- **rg proof**: `rg -n "ui/badge" frontend/src` → 0 matches.
- **Action**: `delete` — delete `frontend/src/components/ui/badge.tsx` (or wire if intended).

### 23. [should-fix] `frontend/src/lib/catalogKind.ts:24,123` & `frontend/src/lib/utils.ts:239` & `frontend/src/lib/constants.ts:51`
- **What is stale**: Four exported frontend helpers/constants with zero callers anywhere: `registerHeroCatalogs` (`catalogKind.ts:24`), `getIncompatibilityReason` (`catalogKind.ts:123`), `countCatalogFilters` (`utils.ts:239`), and `KEYWORD_NAMES` (`constants.ts:51`).
- **rg proof**: `rg -n "\b(registerHeroCatalogs|getIncompatibilityReason|countCatalogFilters|KEYWORD_NAMES)\b" frontend/src tests` → only their definitions in those 3 files.
- **Action**: `delete` — remove the 4 dead exports.

### 24. [should-fix] `frontend/src/types/index.ts:30,158,220,244,291,311`
- **What is stale**: Six exported TypeScript interfaces (`ProfileSettings`, `CataloghiEsploraGruppi`, `AppConfig`, `AnalyticsData`, `WatchHistoryItem`, `TmdbMetadata`) have zero consumers in `frontend/src/` (e.g., `AnalyticsData` belonged to deleted `/api/profiles/:id/analytics`).
- **rg proof**: `rg -n "\b(ProfileSettings|CataloghiEsploraGruppi|AppConfig|AnalyticsData|WatchHistoryItem|TmdbMetadata)\b" frontend/src` → only inside `frontend/src/types/index.ts`.
- **Action**: `delete` — remove these 6 unused interfaces from `frontend/src/types/index.ts`.

### 25. [should-fix] Feature flags nobody sets in ops/compose/.env (`index.js:247`, `src/ricerca/risolutori.js:39-40`, `src/ricerca/compilatore.js:160`, `src/clients/tmdbBudget.js:115-117`, `src/config.js:14`)
- **What is stale**: Runtime behavior knobs read via `process.env.*` that appear nowhere in `.env`, `ops/server.env.example`, `docker-compose.yml`, `Dockerfile`, or `ops/*.{sh,service}`: `DISABLE_MANIFEST_RECONCILE`, `RICERCA_ESPANSIONE`, `RICERCA_ESPANSIONE_MAX`, `RICERCA_GRAFO_TIMEOUT_MS`, `TMDB_CAP_LIMIT`, `TMDB_CAP_WINDOW_MS`, `CATALOG_PAGE_SIZE`, plus undocumented `FRONTEND_URL` (`src/api/stremio.js:234`) and `BASE_URL` (`src/api/profilo.js:337,546`, `LibraryConverterService.js:230`, redundant with `HOST_URL`).
- **rg proof**: `rg -n "DISABLE_MANIFEST_RECONCILE|RICERCA_ESPANSIONE|RICERCA_GRAFO_TIMEOUT_MS|TMDB_CAP_LIMIT|TMDB_CAP_WINDOW_MS|CATALOG_PAGE_SIZE|FRONTEND_URL" .env ops docker-compose.yml Dockerfile` → 0 matches.
- **Action**: `delete` (if unused safety valves/legacy `BASE_URL`) or `update the doc` / `wire it` in `ops/server.env.example` if intentionally tunable.

### 26. [nit] `src/ricerca/compilatore.js:15-16` & `src/config.js:29` (recent commits `3c063e13`, `2d634eba`)
- **What is stale**: `compilatore.js:15-16` still says `"la diffusione sul grafo arriva con la fetta 5"` even though `semiDaGrafo` (`POST /vicini`) is already implemented on lines 188-233. `src/config.js:29` keeps unused `SERIES_META_SWR_MS` with comment `"dichiarato in tmdbBudget, non applicato"`.
- **rg proof**: `rg -n "SERIES_META_SWR_MS" src services index.js` → only `src/config.js:29` and `src/clients/tmdbBudget.js`? (check: `rg -n "SERIES_META_SWR_MS" src` shows only `src/config.js:29`!).
- **Action**: `update the doc` in `compilatore.js:15-16`; `delete` `SERIES_META_SWR_MS` if unused.

### 27. [nit] `services/graph/parametri.py` (`motore.py`, `uscite.py`, `src/engines/hybrid/dataFetchers.js` citations)
- **What is stale**: Parameter registry cites `"services/graph/motore.py"` (30+ rows), `"services/graph/uscite.py"` (3 rows), and `"src/engines/hybrid/dataFetchers.js"` (2 rows) — all three files are gone or archived under `_archivio-v10/`.
- **rg proof**: `rg -n "motore\.py|uscite\.py|dataFetchers\.js" services/graph/parametri.py` → 35+ matches.
- **Action**: `update the doc` — update source paths in `parametri.py` to `graph/runtime/engine.py`, `graph/interessi.py`, `src/pool/index.js`.

### 28. [nit] `src/api/middleware/sessione.js:64` & `src/api/configure/validators.js:158` & `src/stremio/idratazione.js:224` & `src/stremio/providers/WatchlistProvider.js:235`
- **What is stale**: Internal helpers exported with zero external non-test callers (`COOKIE` in `sessione.js`, `cardSurvivesFilters` in `idratazione.js`, `tipoStremioDi` in `WatchlistProvider.js` — 0 callers even in tests; `sanitizeCustomCatalog` in `validators.js` — only 2 tests).
- **rg proof**: `rg -n "\b(cardSurvivesFilters|tipoStremioDi)\b" src tests` → only inside their own files.
- **Action**: `delete` — unexport internal helpers (`COOKIE`, `cardSurvivesFilters`, `tipoStremioDi`) from `module.exports`.

### 29. [nit] `frontend/src/components/dashboard/ExplorePanel.tsx:11,35,40` & `frontend/src/components/ui/{button,dialog,input,select,action-sheet}.tsx`
- **What is stale**: `ExplorePanel.tsx` exports internal constants/helpers (`ESPLORA_CATEGORIES`, `DEFAULT_ANIME_CATEGORY`, `resolveAnimeCategory`) with 0 external callers; shadcn UI primitives export unused subcomponents/types (`DialogClose`, `DialogTrigger`, `DialogPortal`, `DialogOverlay`, `SelectGroup`, `SelectLabel`, `SelectSeparator`, `SelectScrollUpButton`, `SelectScrollDownButton`, `ButtonProps`, `buttonVariants`, `InputProps`, `ActionSheetItem`, plus `PosterCardSize`, `PosterTitlePlacement`, `PosterCardProps`, `TipoMeta`).
- **rg proof**: `rg -n "\b(ESPLORA_CATEGORIES|DEFAULT_ANIME_CATEGORY|resolveAnimeCategory|DialogClose|DialogTrigger|SelectGroup|SelectSeparator)\b" frontend/src` → only inside their own defining files.
- **Action**: `delete` — drop `export` on internal `ExplorePanel.tsx` symbols and trim unused UI primitive exports if desired.

### 30. [nit] `services/doppiaggi-source/src/anime.js:7-11,67,75,81,146,152` & `services/doppiaggi-source/README.md:78` & `scripts/qa/catalog-audit.js:71,96,116`
- **What is stale**: Comments and docs cite `src/data/animeAiringState.js` (now `src/anime/airing.js`) and `catalogStrategies.js` / `dataFetchers.js` (retired `src/engines/hybrid/`).
- **rg proof**: `rg --files src/data/animeAiringState.js src/engines` → 0 files found.
- **Action**: `update the doc` — update comments to `src/anime/airing.js` and `src/pool/`.

---

## Appendix A — Complete List of Zero-External-Caller Exports (Category 1)

All **253** exports below have **0 callers outside their own file and tests** (verified across `index.js`, `src/`, `services/` non-test, `scripts/`, `frontend/src/`).

### A.1 Completely Dead Exports (0 external callers AND 0 test callers, `own=1..2` or internal-only)
- **Backend (`src/`, `services/tmdb-daemon/`)**:
  - `src/anime/mapping.js:639` -> `mappingDir`
  - `src/api/middleware/sessione.js:64` -> `COOKIE`
  - `src/catalog/catalogKind.js:205` -> `FIXED_CATALOGS_REGISTRY`
  - `src/indice/filters.js:282` -> `SortExpr`
  - `src/indice/index.js:336` -> `grafoGerarchico`
  - `src/indice/people.js:547,548,553,555` -> `PEOPLE_DB_FILE`, `DISTANZA_MASSIMA`, `limitePrefisso`, `buildPeopleSelect`
  - `src/infra/mongoConnect.js:71` -> `DEFAULT_MAX_ATTEMPTS`
  - `src/infra/retry.js:175` -> `TRANSIENT_STATUS`, `TRANSIENT_SYSTEM_CODES`
  - `src/posters/index.js:89-93` -> `leggiMappaSorgenti`, `leggiTokenSorgente`, `scriviTokenSorgente`, `scriviMappaSorgenti`, `resetCacheSorgenti`
  - `src/posters/sorgenti.js:126` -> `CHECK_INTERVAL_MS`
  - `src/profile/attivazioneModi.js:176,177` -> `MESSAGGIO_PROPAGAZIONE`, `ModoNonValidoError`
  - `src/profile/cataloghiEsplora.js:497-501` -> `modoAttivoStretto`, `tipoDi`, `mediaDi`, `ePerBambini`, `servibileNelModo`
  - `src/profile/modo.js:468-470` -> `PREFISSO_ID_MODO`, `LEVE_PER_MODO`, `FLAG_MODI_ENV`
  - `src/ricerca/compilatore.js:382` -> `GRAFO_TIMEOUT_MS`
  - `src/ricerca/semiTitoli.js:483` -> `svuotaCache`
  - `src/stremio/idratazione.js:224` -> `cardSurvivesFilters`
  - `src/stremio/providers/WatchlistProvider.js:235` -> `tipoStremioDi`
  - `services/tmdb-daemon/tmdbDumpDaemon.js:649` -> `getDumpStatus`
- **Frontend (`frontend/src/`) — ALL 40 have 0 test callers**:
  - `frontend/src/components/dashboard/ExplorePanel.tsx:11,30,35,40` -> `ESPLORA_CATEGORIES`, `ANIME_MEDIA_CATEGORY_MAP`, `DEFAULT_ANIME_CATEGORY`, `resolveAnimeCategory`
  - `frontend/src/components/shared/PosterCard.tsx:7,8,10` -> `PosterCardSize`, `PosterTitlePlacement`, `PosterCardProps`
  - `frontend/src/components/ui/action-sheet.tsx:7` -> `ActionSheetItem`
  - `frontend/src/components/ui/badge.tsx:25,33` -> `BadgeProps`, `badgeVariants` (plus default/named `Badge` — whole file unreachable)
  - `frontend/src/components/ui/button.tsx:32,52` -> `ButtonProps`, `buttonVariants`
  - `frontend/src/components/ui/dialog.tsx:74` -> `DialogPortal`, `DialogOverlay`, `DialogClose`, `DialogTrigger`
  - `frontend/src/components/ui/input.tsx:4` -> `InputProps`
  - `frontend/src/components/ui/select.tsx:114` -> `SelectGroup`, `SelectLabel`, `SelectSeparator`, `SelectScrollUpButton`, `SelectScrollDownButton`
  - `frontend/src/lib/api.ts:105,137` -> `api.authGuest`, `api.generateMergedName`
  - `frontend/src/lib/catalogKind.ts:24,123` -> `registerHeroCatalogs`, `getIncompatibilityReason`
  - `frontend/src/lib/catalogPresentation.ts:5` -> `TipoMeta`
  - `frontend/src/lib/constants.ts:51` -> `KEYWORD_NAMES`
  - `frontend/src/lib/shelfPresentation.ts:3,8,23,51` -> `quantizeSliderValue`, `ShelfBadgeResult`, `getShelfBadge`, `FormattedShelfSeed`
  - `frontend/src/lib/utils.ts:58,239` -> `sanitizeTypeSelectors`, `countCatalogFilters`
  - `frontend/src/types/index.ts:30,158,220,244,291,311` -> `ProfileSettings`, `CataloghiEsploraGruppi`, `AppConfig`, `AnalyticsData`, `WatchHistoryItem`, `TmdbMetadata`

### A.2 Test-Only Exports in `src/` & `services/tmdb-daemon/` (0 prod callers outside own file, >=1 test file)
- `src/anime/index.js:63,67` -> `getMappingSnapshot`, `getAiringSnapshot`
- `src/anime/mapping.js:641` -> `LEGACY_FILE_NAME`
- `src/api/configure/validators.js:158` -> `sanitizeCustomCatalog`
- `src/cache/index.js:311` -> `finalMetaCache`
- `src/cache/shelfKey.js:126` -> `CHIAVE_VERSIONE`
- `src/catalog/catalogSorting.js:416` -> `extractSecondaryTieBreakers`
- `src/catalog/presets.js:564` -> `TMDB_PEOPLE`
- `src/clients/graphClient.js:233,238` -> `sanitizeScaffaliSeed`, `resetHealthCache`
- `src/clients/tmdbBudget.js:373,374,377,380,381,382` -> `DECLARED_TTLS`, `TmdbBudgetTracker`, `configureCap`, `getMetrics`, `resetMetrics`, `executeWithBudget`
- `src/clients/trakt.js:585,586,591` -> `refreshTraktTokens`, `syncTraktTokensToDb`, `classifyRefreshError`
- `src/indice/candidati.js:379,380,381` -> `isCompilationOrBoxSet`, `passesQualityFloor`, `isQualityFloorItemRecent`
- `src/indice/index.js:325` -> `IndiceModule`
- `src/indice/keywordIds.js:158` -> `RETIRED_TMDB_KEYWORD_IDS`
- `src/indice/people.js:550,551,552` -> `defaultPeopleDbPath`, `normalizzaNome`, `sanitizePeopleQuery`
- `src/indice/tier1LazyPromotion.js:129` -> `promoteOnOpen`
- `src/indice/tier1Promotion.js:328,329,333,336,337` -> `toTier1Line`, `toTier1Json`, `promotedFileFor`, `MOVIE_FIELDS`, `TV_FIELDS`
- `src/indice/tier2.js:511,512,514` -> `buildExportSelect`, `sanitizeFts5Query`, `getTier2Stats`
- `src/library/ingestion/libraryConversionAdmission.js:69` -> `EXCLUSION_REASONS`
- `src/library/ingestion/libraryMediaTypeResolution.js:246,248,249,250` -> `resolveMediaTypeFromDb`, `trackUnresolvedType`, `getUnresolvedTypeLog`, `clearUnresolvedTypeLog`
- `src/library/ingestion/libraryWatchedService.js:241` -> `isWatchedItem`
- `src/pool/composer.js:281` -> `buildDirectPresetCatalog`
- `src/pool/impressioni.js:248-254` -> `alphaDelGiorno`, `casualeDelGiorno`, `serieInCorso`, `DECADIMENTO_GIORNI_MINIMI`, `DECADIMENTO_FATTORE`, `DECADIMENTO_RESET_GIORNI_FUORI`, `DECADIMENTO_ALPHA_BANDA`
- `src/pool/index.js:844-847,850,853-856` -> `buildSharedHeroCatalogs`, `buildSharedHeroCacheKey`, `getRecommendationId`, `getHeroCatalogId`, `clearCachedProfileShelves`, `HERO_CACHE_KEY_VERSION`, `HERO_CACHE_SCHEMA_VERSION`, `HERO_PRIORITY`, `righeDelGrafo`
- `src/pool/semiNuovi.js:104` -> `caricaVoci`, `PERCORSO_DEFAULT`
- `src/posters/drenaCodaPoster.js:521` -> `adattatoreKitsu`
- `src/posters/gcPosterCache.js:164-168` -> `gcPosterCache`, `DEFAULT_MAX_DELETE`, `DEFAULT_TTL_DAYS`, `WRITER_GRACE_MS`, `TMP_ORPHAN_MS`
- `src/posters/index.js:64` -> `drenaCommand`
- `src/posters/libraryPosterRefresh.js:215-217` -> `refreshComposedPoster`, `refreshStaticPoster`, `unwrapComposedSource`
- `src/profile/attivazioneModi.js:179` -> `validaModo`
- `src/profile/cataloghiEsplora.js:502` -> `servibileWatchlist`
- `src/profile/impressions.js:190,192` -> `aggregaImpressioni`, `IMPRESSIONI_FINESTRA_GIORNI`
- `src/profile/modo.js:481` -> `modoDaSelettori`
- `src/ricerca/compilatore.js:383,385` -> `compilaIntento`, `eseguiPiano`
- `src/ricerca/eta.js:58` -> `FASCE`, `ETICHETTE`
- `src/ricerca/generi.js:86` -> `GENERI_TMDB`
- `src/ricerca/pianificatore.js:731,732,737,738` -> `LINGUE`, `PAESI`, `risolviLista`, `intentoVuoto`
- `src/ricerca/risolutori.js:406-411,414,416,418-420` -> `ESPANSIONE_MAX`, `sogliaPer`, `migliorPerDistanza`, `indicePrefissi`, `keywordPerRefuso`, `espandiConcetto`, `risolviCrew`, `numeroId`, `mappaProvider`, `azzeraProvider`, `scegliProvider`
- `src/ricerca/semiTitoli.js:479,480` -> `creaIndiceSemi`, `cercaSeme`
- `src/ricerca/tier2Enrich.js:226,227` -> `ENRICH_CONCURRENCY`, `ENRICH_BUDGET_MS`
- `src/ricerca/tier2Search.js:227` -> `closeTier2Search`
- `src/stremio/formatters/posterBadgeVersion.js:58` -> `calcolaVersioneDisegno`
- `src/stremio/formatters/StremioFormatter.js:531` -> `urlPosterComposto`
- `src/stremio/hybridServing.js:203,204` -> `serveHybridCatalog`, `getHybridCatalog`
- `src/stremio/idratazione.js:223` -> `resolveCardDetails`
- `src/stremio/meta.js:467-469` -> `applyKitsuMappingToMeta`, `buildResponseMeta`, `resolveImdbIdPerEpisodi`
- `services/tmdb-daemon/tmdbDumpDaemon.js:650,651` -> `dailySync`, `puoPartire`
- `services/tmdb-daemon/tmdbIngestPolicy.js:150,151` -> `VOTE_FLOOR`, `ITALIAN_VOTE_FLOOR`

### A.3 Service-Internal / Test-Only Exports in `services/anime-source/` & `services/doppiaggi-source/`
- `services/anime-source/cli.js:885-889,892,893` -> `groupRecordsByTmdb`, `groupHomeRowsByTmdb`, `collectHomeAnimes`, `processTmdbGroup`, `runHomePass`, `HOME_INCREMENTAL_MS`, `HOME_FULL_MS`
- `services/anime-source/src/aggregate.js:664,670` -> `compareEpisodes`, `toIsoDate`
- `services/anime-source/src/animeunity.js:724-726,728` -> `decodeHtmlEntities`, `extractArchiveRecords`, `extractHomeItems`, `HOME_MAX_PAGES`
- `services/anime-source/src/discovery.js:480-485` -> `MAX_LIST_AGE_MS`, `AIRING_SERIES_FILE`, `DUBBED_SERIES_FILE`, `LAST_RUN_FILE`, `LAST_HOME_RUN_FILE`, `LAST_HOME_FULL_RUN_FILE`
- `services/anime-source/src/identity.js:825` -> `DEFAULT_MAX_AGE_MS`
- `services/anime-source/src/mappingIndex.js:397` -> `writeMappingIndexAtomic`
- `services/anime-source/src/store.js:127` -> `DEFAULT_COLLECTION_NAME`
- `services/anime-source/src/tmdbFallback.js:293,294` -> `getParentTitles`, `getCandidateQueries`
- `services/doppiaggi-source/src/anime.js:294,298-302` -> `DOC_PROJECTION`, `isAnimeDubbed`, `maxEpisodeNumber`, `declaredMediaType`, `animeDocsToRows`, `fetchAnimeAiringDocs`
- `services/doppiaggi-source/src/diff.js:438,440-442,445` -> `CAP_CAMBI`, `diffPathFor`, `streamRows`, `computeChanges`, `runDiff`
- `services/doppiaggi-source/src/indici.js:303,305-312` -> `DEFAULT_UA`, `DEFAULT_TTL_MS`, `ZONES`, `KNOWN_PAGES`, `findCachedFile`, `readHtmlFile`, `decodeHtml`, `extractLetterPages`, `selectPagesForRefresh`
- `services/doppiaggi-source/src/match.js:370-373` -> `STOPWORDS`, `extractTokens`, `isStrictContainment`, `resolveByYearWithMargin`
- `services/doppiaggi-source/src/parse.js:157,159,160,163` -> `stripTags`, `normalizeAgTitle`, `zoneToType`, `EXCLUDED_DIRS`
- `services/doppiaggi-source/src/resolver.js:494-501,503` -> `getAgNameVariants`, `getReleaseYear`, `buildSanitizedCacheFilename`, `findExistingCacheFile`, `callTmdb`, `searchCandidates`, `getAlternativeTitles`, `resolveCard`, `MAX_ALTERNATIVE_CANDIDATES`
- `services/doppiaggi-source/src/writer.js:145,146` -> `GUARD_THRESHOLD`, `metaPathFor`

---

## Appendix B — Stale Docs Sample (45 References Checked, 39 Broken)

Every broken reference below was verified absent via `rg --files` / `rg -n` across `src/`, `services/`, `scripts/`, `frontend/src/`, `index.js`:

1. `docs/AI_ENGINE.md:26` -> `src/engines/hybrid/catalogStrategies.js` (GONE)
2. `docs/ALGORITHMS.md:8` -> `src/profile/dnaEngine.js` (GONE)
3. `docs/ALGORITHMS.md:9` -> `src/engines/hybrid/scoringEngine.js` (GONE)
4. `docs/ALGORITHMS.md:10` -> `src/engines/hybrid/catalogStrategies.js` (GONE)
5. `docs/ALGORITHMS.md:28` -> `src/db/duckDbStore.js` (GONE; now `src/indice/duckDbStore.js`)
6. `docs/ALGORITHMS.md:33` -> `tests/dnaScalesInvariant.test.js` (GONE)
7. `docs/ALGORITHMS.md:112` -> `tests/diag.recommender.h1.lightMeta.test.js` (GONE)
8. `docs/ALGORITHMS.md:156` -> `src/engines/hybrid/dataFetchers.js` (GONE)
9. `docs/ALGORITHMS.md:221` -> `src/engines/hybridRecommendations.js` (GONE)
10. `docs/ALGORITHMS.md:231` -> `src/engines/keywords/HierarchicalGraph.js` (GONE; now `src/indice/HierarchicalGraph.js`)
11. `docs/CATALOG_LOGIC.md:37` -> `src/handlers/catalogHandler.js` (GONE; now `src/stremio/catalogHandler.js`)
12. `docs/CATALOG_LOGIC.md:81` -> `scripts/qa/verifyTypeSelectors.js` (GONE; deleted in `87b8c67b`)
13. `docs/CATALOG_LOGIC.md:144` -> `src/data/animeAiringState.js` (GONE; now `src/anime/airing.js`)
14. `docs/DEPLOYMENT_HOME_SERVER.md:12,18` -> `MISTRAL_API_KEY` (GONE; 0 reads in code)
15. `docs/DEPLOYMENT_HOME_SERVER.md:102,111` -> `services/graph/uscite.py` / `python3 -m graph.uscite` (GONE; moved to `_archivio-v10/uscite.py`)
16. `docs/DEPLOYMENT_HOME_SERVER.md:292` -> `TORRENTIO_URL` (GONE; 0 reads in code)
17. `docs/EPISODE_BADGES.md:143` -> `src/data/animeAiringState.js` (GONE; now `src/anime/airing.js`)
18. `docs/FRONTEND.md:150` -> `frontend/src/components/dashboard/ProfileManager.tsx` (GONE; deleted in `0dd14538`)
19. `docs/FRONTEND.md:162` -> `frontend/src/components/dashboard/DnaAndAiPanel.tsx` (GONE)
20. `docs/FRONTEND.md:166` -> `frontend/src/components/dashboard/DnaBarChart.tsx` (GONE)
21. `docs/FRONTEND.md:196` -> `GET /api/profiles/:id/analytics` (GONE; 0 matches for `analytics` route)
22. `docs/INDEX.md:152` -> `MISTRAL_API_KEY` (GONE)
23. `docs/INDEX.md:156` -> `src/pool/graphClient.js` (GONE; now `src/clients/graphClient.js`)
24. `docs/INDEX.md:160` -> `CORS_ALLOWED_ORIGINS` (GONE; 0 reads in code)
25. `docs/INDEX.md:171` -> `src/data/bolle.json` (GONE)
26. `docs/INTEGRATIONS.md:14` -> `src/utils/stremioAddon.js` (GONE; now `src/stremio/collection.js`)
27. `docs/INTEGRATIONS.md:106` -> `src/engines/hybridRecommendations.js` (GONE)
28. `docs/KITSU_MAPPING.md:45` -> `src/handlers/metaHandler.js` (GONE; now `src/stremio/meta.js`)
29. `docs/LIBRARY_MODULE.md:25` -> `src/library/context.js` (GONE; `resolveLibraryContext` is in `src/library/index.js`)
30. `docs/LIBRARY_MODULE.md:121` -> `src/cache/posterDaEvento.js` (GONE; now `src/posters/posterDaEvento.js`)
31. `docs/PRESETS_DATE.md:190,209` -> `src/handlers/catalogHandler.js` (GONE)
32. `docs/RECOMMENDATION_GRAPH.md:39` -> `services/graph/motore.py` & `bubbles.py` (GONE; moved to `_archivio-v10/`)
33. `docs/STREMIO_INTERNALS.md:72` -> `src/handlers/metaHandler.js` (GONE)
34. `docs/STREMIO_INTERNALS.md:105` -> `src/builder.js` & `src/utils/stremioAddon.js` (GONE)
35. `docs/TESTING_UTILITIES.md:96` -> `src/cache/codaEventi.js` (GONE; now `src/posters/codaEventi.js`)
36. `docs/TIMER_DOPPIAGGI.md:128` -> `src/cache/codaEventi.js` (GONE)
37. `docs/TIMER_POSTER.md:11` -> `src/cache/codaEventi.js` (GONE)
38. `README.md:21,61,183,190` -> `MISTRAL_API_KEY`, `POST /raccomanda`, `CORS_ALLOWED_ORIGINS` (all 3 GONE; plus `1024 MB` vs `2048m` in compose)
39. `README.it.md:21,61,183,190` -> `MISTRAL_API_KEY`, `POST /raccomanda`, `CORS_ALLOWED_ORIGINS` (all 3 GONE; plus `1024 MB` vs `2048m` in compose)

*(6 valid spot-checked references from the 45-ref sample: `docs/AI_ENGINE.md:13-19` (`pianificatore.js`, `risolutori.js`, `compilatore.js`, `ricercaUnificata.js`), `docs/TESTING_UTILITIES.md:105` (`scripts/convert_to_parquet.js`), `docs/INDEX.md:170` (`src/data/hierarchical_graph.json`).)*
