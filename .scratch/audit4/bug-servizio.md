# Service & Route Bug Hunt (`src/stremio/**`, `src/api/**`, `src/catalog/**`, `index.js`)

**Total findings:** 19 (3 Critical, 7 High, 7 Medium, 2 Low)

---

### 1. [CRITICAL] Cross-user & cross-mode shelf cache collision on `'global'` + read/write key mismatch
- **Location:** `src/stremio/shelvesResolver.js:101`, `106-111`, `244-249` (also read by `src/stremio/manifest.js:138`, `src/catalog/catalogDefinition.js:61`, `src/api/profilo.js:55`, `src/stremio/fingerprint.js:70`)
- **Triggering request:**
  1. `GET /userA/manifest.json` (user A with default profile `id: 'global'`)
  2. `GET /userB/manifest.json` (user B with default profile `id: 'global'`)
- **What the client sees:** `resolveProfileShelves` writes user A's personalized shelves into the process-wide `cachedProfileShelves` Map (`src/pool/index.js:46`) under the bare key `idProfilo` (`'global'`, line 244 & 248) **without** `chiaveCacheScaffali` and **without** scoping by `userId`. User B then reads `getCachedProfileShelves(chiaveProfilo, 'movie')` (where `chiaveCacheScaffali('global', userConfig)` returns `'global'` when `MODI_ABILITATI` is off) and receives **user A's personal shelves** in user B's manifest, dashboard (`GET /api/profilo`), and catalog resolution. Furthermore, when `MODI_ABILITATI=1`, lines 106–111 read `global::film` / `userA::film` while lines 244–249 write `global` / `userA`, so `shelvesResolver` never hits its own RAM cache and re-fetches on every request.
- **Expected:** Cache keys for profile shelves must always include both `userId` and the mode suffix (`chiaveCacheScaffali`), never bare `'global'`.
- **Proof (observed Node harness output):**
  ```
  1) shelvesA: [ 'yaca_101_movie', 'yaca_101_series' ]
  1) shelvesB (EXPECTED yaca_202_*, ACTUAL leaked): [ 'yaca_101_movie', 'yaca_101_series' ]
  1b) MODI_ABILITATI=1 scaffaliCalls across 2 calls (expected 2, actual due to read/write key mismatch): 4
  ```

---

### 2. [CRITICAL] Async Stremio catalog/meta/manifest handlers throw outside `try/catch`, returning HTTP 500
- **Location:** `src/api/stremio.js:103`, `133`, `158`, `187`, `254`
- **Triggering request:**
  - `GET /user1/catalog/movie/preset_pop_movies.json` (when `UserConfig.resolveUserConfig` throws, e.g. Mongo/network error)
  - `GET /user1/meta/movie/tt12345.json` (same)
  - `GET /user1/manifest.json` (same)
  - `GET /images/poster/movie/tt12345/1` (async handler at line 254 has no `try/catch`)
- **What the client sees:** `resolveUserConfig(req.params.userHandle)` (lines 103, 133, 187) and `getSortByValue` (line 158) execute **before** the `try { ... } catch` blocks (lines 113, 164, 194). In Express 5 (`express@^5.2.1`), rejected async handlers pass straight to `errorMiddleware`, which responds **HTTP 500** `{"error":"DB down","status":500,...}`.
- **Expected:** Stremio resource endpoints must never return 4xx/5xx; `catalog` must return `200 { metas: [] }`, `meta` must return `200 { meta: null }`, and `manifest` must return `200` root manifest.
- **Proof (observed Express harness output):**
  ```
  4) catalog resolveUserConfig throw: { status: 500, body: '{"error":"DB down","status":500,"path":"/user1/catalog/movie/preset_pop_movies.json",...}' }
  5) meta resolveUserConfig throw: { status: 500, body: '{"error":"DB down","status":500,"path":"/user1/meta/movie/tt12345.json",...}' }
  ```

---

### 3. [CRITICAL] Infinite pagination loop & silent fallback poisoning in `hybridServing`
- **Location:** `src/stremio/hybridServing.js:128-133`, `150-168`
- **Triggering request:**
  - `GET /user1/catalog/movie/yaca_mondi_movies/skip=60.json` (or `skip=500`, `skip=10000` — any `skip >= recommendationIds.length`)
  - Or `GET /user1/catalog/movie/custom_hybrid.json` when `composeCandidateIds` fails/returns `[]`
- **What the client sees:**
  1. When `pageResults.length < ITEMS_PER_PAGE` (which is always `0 < 20` once `skip >= recommendationIds.length`), lines 150–168 fetch `fetchPopularFallbackIds` and call `idrataEImpaginaCandidati({ recommendationIds: extraCandidateIds, skip: 0, limit: needed })` with hardcoded **`skip: 0`**. Every page past the end (`skip=60, 80, 100, 500...`) returns the exact same 20 popular fallback items forever, creating an infinite scroll loop in Stremio.
  2. For non-hero catalogs, when `composeCandidateIds` returns `[]` (line 128), it silently substitutes generic popular titles and **writes them into the 7-day `recommendations` cache** (`await cache.scrivi(recDesc, { ids: recommendationIds })`, line 131).
- **Expected:** When `skip >= recommendationIds.length`, return `[]` (`{ metas: [] }`). Do not backfill past the end with `skip: 0`, and do not poison 7-day personalized cache with generic fallback on composition failure.
- **Proof (observed Node harness output):**
  ```
  4) hybridServing skip=60: 20 first: tmdb:900 skip=500: 20 first: tmdb:900
  ```

---

### 4. [HIGH] Unauthenticated cache flush endpoint (`POST /api/clear-cache`)
- **Location:** `index.js:199-207`
- **Triggering request:** `POST /api/clear-cache` (no session cookie, no auth headers, empty body)
- **What the client sees:** HTTP `200` `{"success":true,"message":"Cache svuotata con successo."}` — `cookieParser()` is attached at line 199, but neither `richiedeSessione` nor `utenteDallaSessione(req)` is ever checked. Any unauthenticated caller can wipe `hybridRecommendationsCache` (L1 + Redis L2) for all users (unlike its replacement `POST /api/profilo/aggiorna` in `src/api/profilo.js:568-580`, which requires `richiedeSessione`).
- **Expected:** HTTP `401` when unauthenticated (or removal/auth-gating).
- **Proof (observed Express harness output against `require('./index')`):**
  ```
  C) clear-cache unauth: { status: 200, body: '{"success":true,"message":"Cache svuotata con successo."}' }
  ```

---

### 5. [HIGH] `catalogHandler` silently drops anime movies in `yaca_watchlist_anime`
- **Location:** `src/stremio/catalogHandler.js:156-163`, `194-204` (with `src/stremio/manifest.js:37` & `src/stremio/providers/WatchlistProvider.js:143-172`)
- **Triggering request:** `GET /user1/catalog/series/yaca_watchlist_anime.json` (when user's anime watchlist contains anime films like *Spirited Away*, mapped by `WatchlistProvider.tipoStremioDi` to `type: 'movie'`)
- **What the client sees:** `WATCHLIST_CATALOGS` declares `yaca_watchlist_anime` with `type: 'series'` (since Stremio lacks an `anime` catalog type), while `WatchlistProvider` returns `type: 'movie'` for anime movies. `catalogHandler` then enforces `expectedType = 'tv'`, `accettati = ['tv', 'series']`, and **filters out every `movie` item**, returning only TV anime.
- **Expected:** `yaca_watchlist_anime` (a mixed movie+series anime watchlist) must preserve both anime `movie` and `series` items.
- **Proof (observed Node harness output):**
  ```
  2) yaca_watchlist_anime metas: [ 'tmdb:1429:series:Attack on Titan' ]   (tmdb:129:movie:Spirited Away was dropped)
  ```

---

### 6. [HIGH] `/images/fallback` broken array redirect, SSRF via unvalidated `axios.head(url)`, and open redirect
- **Location:** `src/api/stremio.js:295-300`, `309-339`
- **Triggering request:**
  - `GET /images/fallback?url=https://127.0.0.1:1/nope&fallback=https://a&fallback=https://b` (duplicate `fallback` query param)
  - `GET /images/fallback?url=http://169.254.169.254/latest/meta-data/&fallback=https://evil.example/`
- **What the client sees:**
  1. Duplicate `fallback` parses as an `Array`; `res.redirect(302, ['https://a', 'https://b'])` coerces it to `Location: https://a,https://b` (broken URL, Express deprecation warning).
  2. `axios.head(url, { timeout: 8000 })` (line 330) performs outbound HTTP HEAD to arbitrary user-supplied URLs (including loopback/RFC1918/metadata IPs) with no `isAllowedUrl` check and no `AbortSignal`.
  3. `fallback` is passed directly to `res.redirect(302, fallback)` with no host allowlist (unlike `staticPosters.js:87-103`'s `fallbackAmmesso`), creating an open redirect.
- **Expected:** Normalize string query params (reject/ignore arrays), enforce host allowlist on `url` and `fallback`, and attach `AbortSignal`.
- **Proof (observed Express harness output):**
  ```
  2) fallback array: { status: 302, body: 'Found. Redirecting to https://a,https://b' }
  ```

---

### 7. [HIGH] Post-filter pagination bugs in `catalogHandler` (`PAGINA_SORGENTE = 20` & offset drift)
- **Location:** `src/stremio/catalogHandler.js:181-183`, `187-215`, `218-246`
- **Triggering request:**
  - `GET /user1/catalog/series/trakt_popular_shows.json` (with `anime: 'exclude'` or `kidsMode: true`, where Trakt returns 18/20 items after `deduplicateAndEnrich` drops 2 unresolvable items)
  - `GET /user1/catalog/series/custom_cat/skip=20.json` after `skip=0.json` (with `anime: 'exclude'` or `kidsMode: true`)
- **What the client sees:**
  1. Line 244 breaks whenever `batch.length < PAGINA_SORGENTE` (`20`), even if the source is not exhausted (e.g. `TraktProvider` drops unresolvable items in `deduplicateAndEnrich`, returning 18 items on page 1; `catalogHandler` stops with 8 surviving items instead of fetching page 2).
  2. When page 1 (`skip=0`) pulls from `skip=0` + `skip=20` to reach 20 surviving items, the next request (`skip=20`) restarts `currentSkip = 20` (line 218), **repeating items already returned on page 1** (10-item overlap observed).
  3. When `!hasPostFetchFilter` (lines 187–215) and `CATALOG_PAGE_SIZE > 20`, only 1 fetch is ever executed, never reaching `TARGET_PAGE_SIZE`.
- **Expected:** Providers should signal source exhaustion explicitly rather than comparing `batch.length < 20`, post-filter pagination needs deterministic page/offset tracking without repeating items, and `!hasPostFetchFilter` should respect `TARGET_PAGE_SIZE`.
- **Proof (observed Node harness output):**
  ```
  3a) Trakt 18-item page with anime=exclude -> calls: [ 0 ] returned count: 8
  3b) Offset drift overlap between skip=0 and skip=20: 10 items: [ 'tmdb:20', 'tmdb:21', 'tmdb:22', 'tmdb:23', 'tmdb:24' ]
  ```

---

### 8. [HIGH] `errorMiddleware` returns HTTP 400 on malformed `%` in `/stream/` & `/manifest.json`, and lacks `res.headersSent` guard
- **Location:** `src/api/middleware/errorMiddleware.js:10-22`, `33`
- **Triggering request:**
  - `GET /user1/stream/movie/100%ZZ.json`
  - `GET /user%ZZ/manifest.json`
- **What the client sees:** On `URIError` ("Failed to decode param"), `errorMiddleware` only special-cases `/catalog/` (`200 { metas: [] }`) and `/meta/` (`200 { meta: null }`), returning **HTTP 400** `{"error":"Richiesta non valida","status":400,...}` for `/stream/` and `/manifest.json`. Additionally, line 33 calls `res.status(statusCode).json(...)` without checking `if (res.headersSent) return next(err)`.
- **Expected:** Return `200 { streams: [] }` for `/stream/` and `200` root manifest for `/manifest.json` on decode errors, and guard `res.headersSent`.
- **Proof (observed Express harness output):**
  ```
  1) stream invalid %: { status: 400, body: '{"error":"Richiesta non valida","status":400,"path":"/user1/stream/movie/100%ZZ.json",...}' }
  3) manifest invalid %: { status: 400, body: '{"error":"Richiesta non valida","status":400,"path":"/user%ZZ/manifest.json",...}' }
  ```

---

### 9. [HIGH] Silent degradation & cache poisoning via stale `graphVersions` and aggressive `Cache-Control` on empty responses
- **Location:** `src/stremio/catalogHandler.js:107-113`, `313-323` (coupled with `src/clients/graphClient.js:59-64`) & `src/api/stremio.js:177`, `216`
- **Triggering request:** `GET /user1/catalog/movie/yaca_mondi_movies.json` or `GET /user1/meta/movie/tt9999999.json` while graph service / TMDB fails
- **What the client sees:**
  1. `graphClient.getGraphHealthVersions()` catches `/health` failures and returns `cachedHealth.data || null` even **after** `expiresAt` has expired. Thus `versioniGrafoIgnote` (`catalogHandler.js:313`) evaluates to `false`, and `catalogHandler` writes degraded fallback pages (`hybridServing` fallback) into `catalogRequestCache` under the old version key.
  2. `src/api/stremio.js:177` sets `Cache-Control: max-age=60, public` even when `response.metas` is `[]`, and line 216 sets `Cache-Control: max-age=86400, public` (24 hours!) on `{ meta: null }`, pinning transient misses at the CDN/client for a full day.
- **Expected:** Bypass caching on degraded/empty responses (`Cache-Control: no-store` on empty `meta: null` / failed `metas: []`), and do not return expired `cachedHealth.data` as live graph versions.

---

### 10. [HIGH] Unbounded `Promise.all` of up to 60 concurrent TMDB network calls in `MetadataHydrator`
- **Location:** `src/stremio/processors/MetadataHydrator.js:10-31` (`MAX_BADGE_CACHE_HYDRATION_ITEMS = 60`)
- **Triggering request:** `GET /user1/catalog/series/preset_new_series_eps.json` (on cold TMDB details cache)
- **What the client sees / behavior:** `hydrateEpisodeBadgesFromCache` executes `Promise.all(metas.slice(0, 60).map(...))`, falling back to live `getTmdbMovieDetails(tmdbApiKey, tmdbId, 'tv')` for every cache miss simultaneously with no concurrency cap (`rateLimitedMap`) and no `AbortSignal`, triggering TMDB 429 bursts and slow tail latencies.
- **Expected:** Either remain strictly cache-only as the function name states (`cacheOnly: true`) or bound concurrency and attach an `AbortSignal` / deadline.

---

### 11. [MEDIUM] Missing `AbortSignal` & unbounded body read in `/erdb-poster/:file` + unguarded outer calls
- **Location:** `src/api/staticPosters.js:209`, `258-309` (calling `src/posters/drenaPoster.js:117-149`)
- **Triggering request:** `GET /erdb-poster/tmdb_movie_550-abc12345.jpg` (cache miss with `ERDB_LOCAL_BASE` set to a slow/stalled ERDB instance)
- **What the client sees:** `scarica` uses `Promise.race` around `fetchImpl` with **no `AbortController`/`AbortSignal`** (leaving the upstream socket open after timeout) and **no timeout on `await risposta.arrayBuffer()`** (line 140 of `drenaPoster.js`), so a stalled response body hangs the request indefinitely. Also `chiedi()` (lines 280–303) only catches errors from `chiediPosterAErdb`, not from `registraRichiestaPoster` or `inviaFile`, returning a rejected promise to Express 5 (-> HTTP 500).
- **Expected:** Pass an `AbortSignal.timeout(TIMEOUT_ERDB_MS)` covering both headers and `arrayBuffer()`, and wrap `chiedi()` in `try/catch` returning 404/fallback.

---

### 12. [MEDIUM] Cache key collisions in `hybridServing` (`recDesc` missing `media`) and `catalogDefinition` (`userId: null`)
- **Location:** `src/stremio/hybridServing.js:56-69` & `src/catalog/catalogDefinition.js:123-124`
- **Triggering request:**
  - `getEngineHybridCatalog('custom_rec', 'movie', 0, ...)` followed by `getEngineHybridCatalog('custom_rec', 'series', 0, ...)`
  - `GET /:addonUuid/catalog/movie/yaca_watchlist_movies.json` for two orphaned `AddonConfig` docs where `userConfig.userId` is `null`
- **What the client sees:**
  1. `hybridServing.js:56-69` omits `media` / `mediaType` from `recDesc.dipendenze.varia`, so `src/cache/index.js:149, 174` generates an empty `${media}` segment (`u1_global_custom_cat_v14_`), colliding `movie` and `series` for any catalog ID not ending in `_movies`/`_series`.
  2. `catalogDefinition.js:123` uses `userConfig?.userId` without `userConfig?.addonUuid` fallback, making all `userId: null` configs collide on non-shared catalogs (`yaca_watchlist_*`, `trakt_*`).
- **Expected:** Include `media: mediaType` in `recDesc.dipendenze.varia` and fall back to `userConfig?.addonUuid` when `userConfig?.userId` is absent.
- **Proof (observed Node harness output):**
  ```
  6) recDesc key collision: true u1_global_custom_cat_v14_
  4) Watchlist cache key collision when userId is null: true bd756c9c4a7d3864a8b8c89b9d3dd2383a6eb34bc7debb4924e047f75b04a59f
  ```

---

### 13. [MEDIUM] Missing `skip` sanitization inside `catalogHandler` and providers (negative, non-numeric, unbounded)
- **Location:** `src/stremio/catalogHandler.js:51`, `src/stremio/idratazione.js:166-219`, `src/stremio/providers/WatchlistProvider.js:186, 199, 230`, `src/stremio/providers/AiDiscoveryProvider.js:196, 242`
- **Triggering request:** Direct invocation of `catalogHandler` / `serveHybridCatalog` / `idrataEImpaginaCandidati` (e.g. `extra: { skip: -3 }`, `skip: 'abc'`, or `skip: 100000`)
- **What the client sees:** Only `src/api/stremio.js:146-147` clamps `extra.skip`. Inside `catalogHandler` (`const skip = extra?.skip || 0`) and `idrataEImpaginaCandidati`:
  - `skip = -3, limit = 5` on 10 items calls `cleanResults.slice(-3, 2)` -> `['tmdb:1', 'tmdb:2']` (or passes `-3` to Mongoose `.skip(-3)`, throwing `MongoServerError`);
  - `skip = 'abc'` produces `'abc' + 20 = 'abc20'`, making `Math.max(60, 'abc20') = NaN` in `AiDiscoveryProvider.js:196`;
  - `skip = 100000` causes `idrataEImpaginaCandidati` to hydrate every item in `recommendationIds` via TMDB before returning `[]`, and `AiDiscoveryProvider.js:196` sets `fetchLimit = 100020` across all `Promise.all(queries)`.
- **Expected:** Normalize `skip = Math.max(0, Math.floor(Number(skip)) || 0)` at the `catalogHandler` / provider boundary, cap `fetchLimit`, and short-circuit `idrataEImpaginaCandidati` when `skip >= recommendationIds.length`.
- **Proof (observed Node harness output):**
  ```
  5) idrataEImpaginaCandidati skip=-3 limit=5: [ 'tmdb:1', 'tmdb:2' ]
  ```

---

### 14. [MEDIUM] `type: 'anime'` skips episode hydration in `metaHandler` and `catalogHandler`
- **Location:** `src/stremio/meta.js:412`, `src/stremio/catalogHandler.js:256` (with `src/stremio/manifest.js:261`)
- **Triggering request:**
  - `GET /user1/meta/anime/tmdb:1429.json`
  - `GET /user1/catalog/anime/preset_anime_simulcast.json`
- **What the client sees:** `buildManifest` declares `types: ['movie', 'series', 'anime', 'other']`, and `resolveCatalogType` can return `'anime'`. However, `metaHandler` line 412 checks `if (type === 'series')` (skipping `resolveAnimeEpisodes` -> `meta.videos` is `undefined`), and `catalogHandler` line 256 checks `type === 'series'` (skipping `hydrateEpisodeBadgesFromCache` even though `StremioFormatter.js:501` and `badges.js:107` check `type === 'series' || type === 'anime'`).
- **Expected:** Handle `type === 'anime'` consistently (either coerce to `series` when episodic or check `type === 'series' || type === 'anime'`).
- **Proof (observed Node harness output):**
  ```
  metaHandler type=anime videos: undefined
  ```

---

### 15. [MEDIUM] `GET /api/ricerca` lacks `try/catch` and `limit` validation
- **Location:** `src/api/ricerca.js:20-57`
- **Triggering request:**
  - `GET /api/ricerca?tipo=titolo&q=matrix` (when `cerca()` throws)
  - `GET /api/ricerca?tipo=titolo&q=matrix&limit=abc` (`cap = NaN`)
- **What the client sees:** No `try/catch` wraps `await cerca(...)`; thrown errors fall through to `errorMiddleware` and return `500` `{"error":"...","status":500,"path":...,"timestamp":...}` instead of the domain contract `erroreDominio` (`{ error: { code, message } }`). `req.query.limit` is coerced with `Number(req.query.limit)` without clamping `NaN` or negative/excessive values.
- **Expected:** Validate/clamp `limit` (e.g. `1..100`) and wrap handler in `try/catch` returning `erroreDominio(res, 500, 'non_disponibile', ...)`.
- **Proof (observed Express harness output):**
  ```
  5) GET /api/ricerca throw: { status: 500, body: '{"error":"Unexpected DuckDB error","status":500,"path":"/api/ricerca?tipo=titolo&q=matrix",...}' }
  ```

---

### 16. [MEDIUM] `inputSanitizer` imported in `index.js` but never mounted
- **Location:** `index.js:28`, `66` (and `src/api/middleware/inputSanitizer.js:5-37`)
- **Triggering request:** `POST /api/profilo/sincronizzazione` with body `{"profileId":{"$ne":""}}`
- **What the client sees:** `index.js` imports `{ inputSanitizer }` at line 28 but never calls `app.use(inputSanitizer)`. Routes that pass `req.body` fields directly to Mongoose queries (e.g., `src/api/profilo.js:527, 535` `TasteProfile.updateOne({ owner: req.utenteId, context: profileId }, ...)`) accept raw `$` operator objects instead of returning `400`.
- **Expected:** Mount `app.use(inputSanitizer)` after `express.json()` and validate string types on `profileId` / query params.

---

### 17. [MEDIUM] HTTP 200 returned on auth failures, expired tokens, and upstream errors
- **Location:** `src/api/auth/index.js:93-96`, `162` & `src/api/stremio.js:78-82`
- **Triggering request:**
  - `POST /api/auth/login` with body `{"email":"a@b.c","password":"wrong"}`
  - `POST /trakt/device/token` with expired/denied `device_code` (Trakt 404/410 or 409)
- **What the client sees:** `loginHandler` returns HTTP `200` `{"success":false,"error":"Wrong email or password"}` on invalid credentials and HTTP `200` on connection/DB error (whereas `stremioAuthHandler` at lines 307–319 returns `401` and `503`). Legacy `POST /trakt/device/token` returns HTTP `200` `{"error":"Token scaduto o invalido"}` on Trakt `404`/`410`/`409` (whereas `traktTokenHandler` at lines 404–416 returns `400` and `403`).
- **Expected:** Return `401`/`503` on auth/upstream failures and `400`/`403` on expired/denied Trakt device codes.
- **Proof (observed Express harness output):**
  ```
  2) POST /api/auth/login bad creds: { status: 200, body: '{"success":false,"error":"Wrong email or password"}' }
  3) POST /trakt/device/token on 404: { status: 200, body: '{"error":"Token scaduto o invalido"}' }
  ```

---

### 18. [LOW] `GET /:userHandle/manifest.json` returns HTTP 500 JSON on manifest build error
- **Location:** `src/api/stremio.js:118-121`
- **Triggering request:** `GET /user1/manifest.json` when `buildManifest` throws
- **What the client sees:** HTTP `500` `{"error":"Errore caricamento manifest"}`, causing Stremio to mark the addon errored/uninstallable.
- **Expected:** Degrade gracefully (e.g., fall back to `buildRootManifest(hostUrl)` or minimal valid manifest with `200`).

---

### 19. [LOW] `POST /api/configurazione` returns legacy `{ error: string }` instead of domain contract `{ error: { code, message } }`
- **Location:** `src/api/configurazione.js:27-37` & `src/api/configure/index.js:177-183`
- **Triggering request:** `POST /api/configurazione` with invalid `customCatalogs` or missing TMDB key
- **What the client sees:** `configureRoute` catches all errors itself at `src/api/configure/index.js:177-183` and sends `res.status(err.status).json({ error: err.message })` (or `500`), making `configurazione.js:32-36`'s `erroreDominio` translation unreachable.
- **Expected:** Return `{ error: { code, message } }` consistently across `/api/configurazione*`.
