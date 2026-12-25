# Audit "solo cancellazioni" — YACA

> **Data**: 2026-12-25 · **Modalità**: sola lettura su `C:\Users\gabri\APP\YACA` (nessun file del repo modificato).
> **Fuori scope / già escluso** (non segnalato come nuovo): cascata ERDB (`src/posters/*` tranne `posterResolver.js` e `libraryPosterRefresh.js`, `src/api/staticPosters.js`, `posterBadgeVersion.js`, `noto-sans.ttf`, `scripts/erdb-builder/*`, `scripts/push-diff-in-coda.js`, `/images/poster/...`, badge poster, `EPISODE_CATALOG_IDS`, `ERDB_CONFIG`/`ERDB_LOCAL_BASE`/`ERDB_CACHE_DIR`, `ops/yaca-poster-*`, `docs/TIMER_POSTER.md`), `.scratch/`, skill `yaca-catalog-analyzer`, `src/models/UserCredentials.js`.

---

## 1. Tabella completa (ordinata per righe risparmiate × sicurezza)

| # | `file:riga` | Cosa cancellare | Righe | Evidenza | Rischio | Come verificare dopo |
|---:|---|---|---:|---|---|---|
| 1 | `scripts/tabula-rasa-profili.js:1-126` | Script una-tantum distruttivo (ticket 06, tabula rasa del vecchio modello «modalità») | 126 | 0 require/riferimenti in `src/`, `index.js`, `ops/`, `package.json`, `tests/`; citato solo in `docs/CHANGELOG.md` | Basso | Confermare che il reset sul server sia già stato eseguito; `npm test` |
| 2 | `src/api/middleware/inputSanitizer.js:1-40` | Intero middleware morto | 40 | Unica occorrenza nel repo: import inutilizzato in `index.js:26` (ESLint `no-unused-vars`) | Basso | `npm run lint` e `npm test` |
| 3 | `frontend/src/components/ui/badge.tsx:1-34` | Componente UI orfano | 34 | 0 import in tutto `frontend/src/` | Basso | `npm run build` |
| 4 | `index.js:68-92` + `public/fiamma_yaca.png` | Route fail-safe asset `/logo_yaca.png` + `/fiamma_yaca.png` e PNG duplicato (`180.391 B`) | 25 *(+180 KB)* | `public/logo_yaca.png` non esiste e `logo_yaca.png` ha 0 riferimenti in `src/` e `frontend/src/`; `public/fiamma_yaca.png` è byte-identico a `frontend/public/fiamma_yaca.png` (SHA-256 `f5e128bb...`), già servito da `express.static('frontend/out')` (`index.js:103`) | Basso | Verificare `GET /fiamma_yaca.png` dopo build Docker (da `frontend/out`) |
| 5 | `frontend/src/lib/api.ts:17-21,55-58,75-78,89-92,103-106` | Lettura cookie `yaca_csrf` e header `X-CSRF-Token` | 17 | 0 occorrenze di `yaca_csrf` e `X-CSRF-Token` in `index.js` e `src/` (confermato anche da `docs/FRONTEND.md`) | Basso | `npm run build` + test login/salvataggio UI |
| 6 | `src/api/configurazione.js:591-603` + `frontend/src/lib/api.ts:151-152` | Route `POST /api/configurazione/nome` e metodo `api.generateMergedName` | 15 | 0 chiamanti in `frontend/src/`, `scripts/`, `ops/`, `tests/` (solo definizione e `docs/FRONTEND.md`) | Basso | `npm run build` e `npm test` |
| 7 | `frontend/src/lib/api.ts:119-120,173-178,181-182,212-213` | 6 metodi morti in `api.ts`: `authGuest` (chiama `/api/auth/guest`, rotta **inesistente**), `checkUser`, `getProfileAnalytics`, `getSyncStatus`, `clearCache`, `searchTmdbGenres` | 12 | 0 chiamanti in tutto `frontend/src/`; `/api/auth/guest` non esiste in `index.js` né in `src/api/` | Basso | `npm run build` |
| 8 | `src/stremio/providers/AiDiscoveryProvider.js:1,4-5,9-13,165-167` | Import `createTmdbClient`, `hydrateResultsFromLocalDetailsCache`, `G`, helper `getTmdbVoteScore`, var `withGenres` | 12 | ESLint `no-unused-vars`; `getTmdbVoteScore` ha 0 chiamanti nell'intero repo | Basso | `npm test` (suite catalog/provider) e `npm run lint` |
| 9 | `ops/server.env.example:111-122` | Blocco commentato «VARIABILI DEPRECATE» (`HF_*`, `SPACE_HOST`, `TORRENTIO_URL`, `PROXY_ADDON_URL`, `R2_*`) | 12 | 0 letture `process.env` o `os.getenv` in tutto il codice e in `ops/*.{sh,service}` | Basso | `git diff` |
| 10 | `src/api/stremio.js:3,5-6,13,20-21,24-25,31-32,34-35` | 13 import/binding inutilizzati (`rateLimit`, `stremioClient`, `updateStremioAddonCollection`, `searchExtra`, `AddonConfig`, `accountDi`, `trovaAccountPerEmailOAuthKey`, `path`, `crypto`, `getPresets`, `isCatalogConformant`, `cookieParser`, `utenteDallaSessione`) | 11 | ESLint `no-unused-vars` + scansione statica AST | Basso | `npm run lint` e `npm test` |
| 11 | `src/pool/index.js:16,28,32,34,189-193,196` | Import e costanti inutilizzati (`hybridRecommendationsCache`, `selectedPresetsDi`, `SLUG_ADDITIVI`, `resolveAnimePolicy`, `RUOLI_SERVITI`, `HERO_MIN_FALLBACK_ITEMS`) | 10 | ESLint `no-unused-vars` | Basso | `npm run lint` e `npm test` |
| 12 | `src/stremio/formatters/StremioFormatter.js:503-511` | Blocco diagnostico one-shot commentato (`console.log` commentati + `const sample = results[0]` mai letto) | 9 | ESLint `no-unused-vars` su `sample`; nessun side-effect utile (`_loggedOnce`) | Basso | `npm run lint` e `npm test` |
| 13 | `src/profile/selettoriEffettivi.js:37-43` | Variabile `isKidsMode` calcolata e mai letta | 7 | ESLint `no-unused-vars`, 0 usi nel file | Basso | `npm run lint` e `npm test` |
| 14 | `scripts/qa/catalog-audit.js:24,57-61,1140` | Import `G`, helper `daysAgo`, var `warning` inutilizzati | 7 | ESLint `no-unused-vars`; `daysAgo` ha 0 chiamanti | Basso | `npm run lint` e `node --check scripts/qa/catalog-audit.js` |
| 15 | `secrets.env.example:35-42` | Righe commentate obsolete (`HF_TOKEN`, `HF_SPACE_ID`, `HF_BUCKET_NAME`, `CLOUDFLARE_API_TOKEN`, `CLOUDFLARE_ACCOUNT_ID`, `PROXY_ADDON_URL`; esclusa `ERDB_CONFIG`) | 7 | 0 letture in codice o script `ops/` | Basso | `git diff` |
| 16 | `src/posters/libraryPosterRefresh.js:30-31,117-120` | Import `fs`, `path` e locali `tipo`, `id`, `rawBadge`, `source` inutilizzati | 6 | ESLint `no-unused-vars` (file non escluso dal brief) | Basso | `npm test -- tests/libraryPosterRefresh.test.js` |
| 17 | `src/cache/cacheInstances.js:7`, `src/catalog/presets.js:3`, `src/catalog/validation.js:14`, `src/indice/candidati.js:22`, `src/library/ingestion/conversionStateMachine.js:80` | Costante/import morti: `ONE_MINUTE_MS`, `S`, `defineCatalog`, `isAnimeContent`, `OUTCOME_REASONS` | 5 | ESLint `no-unused-vars` (1 riga ciascuno) | Basso | `npm run lint` e `npm test` |
| 18 | `src/api/stremio.js:203-207` | Commento stantio «Sync Status Polling endpoint» sopra `GET /:userHandle/configure` | 4 | Descrive una rotta di polling sync non presente lì | Basso | Lettura diff |
| 19 | `src/api/configure/index.js:35`, `src/api/configure/profileProcessor.js:3`, `src/api/profilo.js:777` | Import/variabili morti: `createGlobalProfileInput`, `sanitizeCustomCatalogs`, `profileSettings` | 3 | ESLint `no-unused-vars` | Basso | `npm run lint` e `npm test` |
| 20 | `src/clients/tmdb.js:6-7,9` | Import morti `PAGES_PER_REQUEST`, `ITEMS_PER_PAGE`, `SERIES_META_SWR_MS` | 3 | ESLint `no-unused-vars` | Basso | `npm run lint` e `npm test` |
| 21 | `src/stremio/catalogHandler.js:16,28,34` | Import morti `getPresets`, `applyKidsMode`, `getPresetIds` | 3 | ESLint `no-unused-vars` | Basso | `npm run lint` e `npm test` |
| 22 | `.env.example:21,30-31` | Variabili commentate mai lette (`MISTRAL_API_KEY`, `CORS_ALLOWED_ORIGINS`, `TORRENTIO_URL`) | 3 | 0 letture in `index.js`, `src/`, `scripts/`, `services/`; `index.js:61` usa CORS fisso `origin: '*'` | Basso | `git diff` |
| 23 | `index.js:13,26` | Import morti `UserConfig` e `inputSanitizer` | 2 | ESLint `no-unused-vars` | Basso | `npm run lint` e `npm test` |
| 24 | `eslint.config.js:54` | Voce ignore `offline_graph_builder/**` | 0 *(voce in array)* | Directory inesistente; 0 occorrenze nel resto del repo | Basso | `npm run lint` |
| 25 | `scripts/backfill-cjk-titles.js:1-265` | Script una-tantum backfill CJK (Ticket 14) | 265 | 0 riferimenti in codice, `ops/`, `package.json`, `tests/` (solo `docs/DUCKDB_ARCHITECTURE.md`, `docs/TESTING_UTILITIES.md`) | Medio | Verificare non serva rilanciarlo su dump futuri; aggiornare i 2 docs |
| 26 | `scripts/migra-watchhistory-indice-medium.js:1-164` | Script una-tantum migrazione indice unico `WatchHistory` (ticket 06) | 164 | 0 riferimenti in codice, `ops/`, `package.json`; ha solo 1 test dedicato + citazione storica in `CHANGELOG.md`/`CURA_AND_AGENT_API.md` | Medio | Confermare migrazione già applicata su Atlas e rimuovere relativo test |
| 27 | `scripts/backfill-runtime-ignoto.js:1-141` | Script una-tantum backfill `runtime: 0` (pre 28/11/2026) | 141 | 0 riferimenti in codice, `ops/`, `package.json`, `tests/` (solo `docs/TESTING_UTILITIES.md`) | Medio | Confermare backfill già eseguito sul volume `yaca_tmdb`; aggiornare doc |
| 28 | `src/api/configurazione.js:522-565` + `frontend/src/lib/api.ts:149-150` | Route `POST /api/configurazione/verifica` + `api.validateTmdbKey` | 46 | 0 chiamanti in `frontend/src/`, `scripts/`, `ops/`; coperta solo da `tests/domainSurface.test.js` | Medio | Confermare che nessun client esterno la usi; aggiornare `tests/domainSurface.test.js` |
| 29 | `src/pool/index.js:509-528` | Ramo morto `if (rawTraktResult?.traktAvailable)` + `traktCount` | 20 | Commento esplicito «RAMO MORTO»: entrambi i chiamanti prod passano `{ traktAvailable: false, ids: [] }` | Medio | Aggiornare `tests/ticket01NodeMedAndManifestCache.test.js:76` che passa `traktAvailable: true` |
| 30 | `index.js:145-149` | Route `GET /api/cron/warmup` | 5 | 0 chiamanti nel repo; pensata per scale-to-zero free tier (Uptime Robot), ora deploy su home server Docker | Medio | Verificare assenza di monitor esterni Uptime Robot puntati a `/api/cron/warmup` |

> **Nota su `docs/` e verifiche anti-falso-positivo**:
> - Le citazioni di file rimossi in `docs/AI_ENGINE.md`, `ALGORITHMS.md`, `CATALOG_LOGIC.md`, `DUCKDB_ARCHITECTURE.md`, `EPISODE_BADGES.md`, `INDEX.md`, `KITSU_MAPPING.md`, `PRESETS.md`, `PROFILE_AND_IDENTITY.md`, `STREMIO_INTERNALS.md`, `storico-script.md` sono già marcate esplicitamente come storiche (`Superata il ...`) e **non** sono state conteggiate come errori.
> - `docs/TIMER_DOPPIAGGI.md` usa path relativi a `services/doppiaggi-source/` (`src/indici.js`, ecc.): esistono tutti.
> - `docs/FRONTEND.md:34,204,213,224-225,241-245,254` andrà aggiornato contestualmente alle cancellazioni #4, #6, #7, #28.
> - **Non segnalati come orfani** perché usati: `start.sh` (invocato da `Dockerfile:61,67`), `services/graph/runtime/bench_scaffali.py` (importato da `bench_scaffali_v2.py`), CLI operative in `scripts/` documentate in `TESTING_UTILITIES.md` / `DEPLOYMENT_HOME_SERVER.md` (`build-people-index.js`, `seed_learned_names.js`, `qa/preflight-deploy.js`, `qa/lib/compare.js`, `qa/lib/fetch.js`).
> - **Dipendenze `package.json`**: tutte le 12 `dependencies` e le 3 `devDependencies` (`@eslint/js`, `eslint`, `jest` via npm script) risultano in uso. Nessuna dipendenza inutile in `services/anime-source/package.json`. In `frontend/package.json`, `react-dom` e `typescript` sono richiesti da Next.js/tsc.
> - **Route `api/profilo.js`**: `POST /profili/:profileId/duplica` e `POST /libreria/:itemId/override` non sono chiamate dal frontend ma sono documentate e testate (uso agente/API): non incluse come codice morto. Stesso discorso per `GET /api/auth/trakt`, `src/api/admin.js`, `src/api/agent/index.js` e `GET /:userHandle/stream/:type/:id.json` (commento esplicito in `stremio.js:196-199`).

---

## 2. Artefatti locali non tracciati (fuori dal totale git)

File presenti nella working copy ma **non tracciati da git** (cancellabili localmente per igiene del disco, non contati nel totale del repo):

- `digest.txt` — 2.492 righe (115 KB)
- `frontend/lint_output.json` — 158 KB
- `frontend/tsconfig.tsbuildinfo` — 109 KB
- `services/graph/log/*.log` (5 file) — 329 righe (21,6 KB)
- `bash.exe.stackdump` — 29 righe (1,2 KB)
- `grep.exe.stackdump` — 31 righe (1,7 KB)
- `.pytest_cache/` (5 file)
- `services/graph/_archivio-v10/` (cartella vuota)

*(Bonus segnalato da ESLint, fuori scope cancellazioni: `src/library/ingestion/LibrarySyncService.js:601` ha `UserAccount is not defined` (`no-undef`). Altri 17 errori `no-useless-assignment` sono inizializzazioni ridondanti, non blocchi cancellabili senza ritocco.)*

---

## 3. Top 10 per rapporto valore / rischio

1. **`scripts/tabula-rasa-profili.js`** — **126L** · rischio basso (script distruttivo una-tantum del vecchio modello).
2. **`src/api/middleware/inputSanitizer.js`** + `index.js:26` — **42L** · rischio basso (0 chiamanti attivi).
3. **`frontend/src/components/ui/badge.tsx`** — **34L** · rischio basso (0 import).
4. **`index.js:68-92` + `public/fiamma_yaca.png`** — **25L + 180 KB** · rischio basso (`logo_yaca.png` assente, `fiamma_yaca.png` duplicato byte-identico).
5. **`frontend/src/lib/api.ts` CSRF morto (`yaca_csrf` / `X-CSRF-Token`)** — **17L** · rischio basso (mai emesso/letto lato backend).
6. **`POST /api/configurazione/nome` + `api.generateMergedName`** — **15L** · rischio basso (0 chiamanti ovunque).
7. **`frontend/src/lib/api.ts` 6 metodi morti (incl. `authGuest` → 404)** — **12L** · rischio basso.
8. **`src/stremio/providers/AiDiscoveryProvider.js` import/helper morti** — **12L** · rischio basso (`getTmdbVoteScore` + import morti).
9. **`ops/server.env.example:111-122` + `secrets.env.example:35-42` + `.env.example:21,30-31`** — **22L** · rischio basso (variabili dismesse).
10. **`src/api/stremio.js` (13 import morti) + `src/pool/index.js` (import/costanti morte)** — **21L** · rischio basso (pulizia immediata ESLint).

*(Subito dopo, se si confermano come già eseguite le migrazioni/backfill: i 3 script una-tantum #25–#27 valgono da soli **570L** a rischio medio.)*

---

## 4. Totale righe risparmiabili

- **Rischio basso (cancellazione immediata)**: **373 righe** (+ **180 KB** PNG duplicato)
- **Rischio medio (previa conferma operativa/test)**: **641 righe**
- **Totale codice/config tracciato da git**: **1.014 righe**
- *(Separato, non tracciato da git: ~2.881 righe / ~405 KB di file locali di comodo/log/cache)*
