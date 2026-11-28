# Patch Proposal A1 — Cache TMDB Language Fallback in `getTmdbMetaDetails`

## 1. Evidence & Verification

**Audit claim: VERIFIED.**

In `src/clients/tmdb.js`, `getTmdbMetaDetails` (lines 525–750) writes the raw Italian TMDB payload into `tmdbDetailsCache` **before** running the IT -> EN -> `original_language` fallback block, and never writes back afterwards:

- **Cache write before fallback** (`src/clients/tmdb.js:571`):
  ```js
  await tmdbDetailsCache.set(cacheKey, data);
  ```
  This executes inside `if (cacheStatus === 'miss')` (lines 540–583), immediately after trimming `credits`, `images`, and `videos`.
- **Fallback runs after the write on every call** (`src/clients/tmdb.js:589-661`):
  ```js
  const itTitle = data.title || data.name;
  const originalTitle = data.original_title || data.original_name;
  const isItalianOriginal = data.original_language === 'it';
  const titleNeedsFallback = !isItalianOriginal && itTitle && originalTitle && itTitle === originalTitle;
  const isCleanOverview = (txt) => txt && txt.trim().length > 10 && !txt.includes("Non abbiamo ancora una descrizione in italiano");
  const overviewNeedsFallback = !isCleanOverview(data.overview);

  if (titleNeedsFallback || overviewNeedsFallback) {
      // client.get(endpoint, { params: { language: 'en-US', ... } })
      // + optional client.get(endpoint, { params: { language: data.original_language, ... } })
      ...
  }
  ```
  There is **no** `tmdbDetailsCache.set(...)` after line 660.

### Full Function & Caller Trace

1. **Cache & Key Shape**:
   - `tmdbDetailsCache` (`src/clients/tmdb.js:752`): `new CacheManager('tmdb_details_raw', { ramMax: 500, ramTtlMs: 24 * 60 * 60 * 1000, redisTtlMs: MOVIE_DETAILS_TTL_MS })` (`MOVIE_DETAILS_TTL_MS = 30 * 24 * 60 * 60 * 1000` in `src/clients/tmdbBudget.js:19`).
   - Key: `full:v2:${type}:${tmdbId}` (`src/clients/tmdb.js:533`), stored in Redis as `tmdb_details_raw:full:v2:${type}:${tmdbId}` where `type` is Stremio's `'movie'` or `'series'`.
   - Separate from `getTmdbMovieDetails` (`src/clients/tmdb.js:763`), which uses `v2:${type}:${tmdbId}` (`'movie'` or `'tv'`) in the same `CacheManager` namespace.
2. **Read & Write**:
   - Line 534 reads `await tmdbDetailsCache.getWithStatus(cacheKey)` (`L1 LRU` -> `L2 Redis`).
   - On `miss`, line 571 writes the trimmed IT payload (with default 30-day `redisTtlMs`).
   - On L1 RAM hits, lines 627–659 mutate the cached JS object reference in-place, which only masks missing overviews *until L1 eviction or process restart*; Redis L2 (`JSON.stringify` at line 571) **never** receives the fallback `title`/`overview`/`poster_path`/`images.posters`. Furthermore, when the English title equals `original_title` (common for English-language titles like `Inception`, `Fight Club`, `Better Call Saul`) or all languages lack an overview, `titleNeedsFallback || overviewNeedsFallback` remains `true` forever, firing 1–2 HTTP requests on **every single call** even with a warm L1 cache.
3. **Early Returns**:
   - Invalid numeric `tmdbId` (`!/^\d+$/.test(tmdbId)`, lines 528–531): returns `null` without touching cache.
   - HTTP error on primary IT fetch (lines 573–582): `404` writes `null` via `tmdbDetailsCache.set(cacheKey, null, 86400000, { conservaNegativo: true })` (24h negative cache); transient errors (5xx/timeout) do not write cache; returns `null`.
   - Empty/null primary payload (`!data`, line 585): returns `null` (covers 404 negative cache hit, empty 200 response, and `tmdbBudget` soft-degradation `{ data: null, isBudgetSkipped: true }` at lines 52–59 — none of the latter two are cached).
   - Missing `overview` or missing `title`/`name`: do **not** return early; missing `overview` triggers fallback (`overviewNeedsFallback = true`) and defaults to `''` in `formatRichDescription` (line 152); missing `title`/`name` skips `titleNeedsFallback` and defaults to `'Titolo sconosciuto'` in `toStremioMetaItem` (line 225).
   - `toStremioMetaItem` returning `null` (line 677): returns `null` (unreachable when `data` is truthy).
4. **Tier 2 Search Consumer (`src/ricerca/tier2Enrich.js`)**:
   - `enrichTier2Items` (lines 172–222) runs up to `ENRICH_CONCURRENCY = 5` workers within `ENRICH_BUDGET_MS = 3500`, calling `getTmdbMetaDetails(apiKey, \`tmdb:${tmdbId}\`, type, {}, { skipEpisodes: true })` (line 155).
   - `applyDetails` (lines 131–142) copies non-empty `ENRICHABLE_FIELDS` in-place onto each Tier 2 search item and triggers `rememberLearnedName` (lines 88–106).
   - On a 20-item Tier 2 search page where items need fallback (1 EN call, or 2 calls for non-EN/non-IT originals), every warm-cache page render re-issues **20–40 real TMDB HTTP requests**.

---

## 2. Chosen Approach

**Choice: (a) Write the fallback-enriched payload into `tmdbDetailsCache` under the same `full:v2:${type}:${tmdbId}` key and TTL, guarded by `_fallbackResolved: true` and transient-error/empty-payload checks.**

- **No key collisions**: `full:v2:${type}:${tmdbId}` already disambiguates `movie` vs `series`, and `getTmdbMetaDetails` always resolves a single canonical `it-IT` presentation (IT -> EN -> original), so unlike (b) a separate key, it avoids doubling `ramMax: 500` eviction pressure and Redis key count while keeping `scripts/seed_learned_names.js` (`tmdb_details_raw:full:v2:*`) working unchanged.
- **Negative caching rules respected**: `null` / `isBudgetSkipped` / `{}` payloads (without `id`, `title`, or `name`) are never persisted as fresh, `404` keeps its 24h `{ conservaNegativo: true }` entry, and if a fallback request fails transiently (non-404 or `isBudgetSkipped`), `_fallbackResolved` is left unset so the missing translation is not frozen for 30 days.
- **Memory bounded**: Caching the raw trimmed TMDB JSON instead of Stremio `meta` (c) preserves `externalRatings`/`skipEpisodes` parameterization and existing consumers, and running `prioritizeLocalizedImages(postersFromFallback)` bounds fallback posters to `MAX_IMAGES_PER_TYPE` (3).
- **Self-healing**: Pre-patch warm entries lacking `_fallbackResolved` run fallback once on their next hit and overwrite the same key.

---

## 3. Unified Diff (Application + Jest Regression Test)

```diff
--- a/src/clients/tmdb.js
+++ b/src/clients/tmdb.js
@@ -535,6 +535,7 @@
     let data = cachedData;
+    let shouldPersistCache = false;
 
     const client = createTmdbClient(apiKey);
     const endpoint = type === 'movie' ? `/movie/${tmdbId}` : `/tv/${tmdbId}`;
 
     if (cacheStatus === 'miss') {
@@ -568,7 +569,7 @@
                         .filter(v => v.site === 'YouTube' && v.type === 'Trailer')
                         .slice(0, MAX_TRAILERS);
                 }
-                await tmdbDetailsCache.set(cacheKey, data);
+                shouldPersistCache = Boolean(data.id || data.title || data.name);
             }
         } catch (err) {
             logError('TMDB', `Richiesta fallita: ${endpoint}`, { params: { append_to_response: 'videos,credits,images,external_ids,release_dates,content_ratings,keywords', include_image_language: 'it,en,null' }, status: err.response?.status, data: err.response?.data });
@@ -597,27 +598,37 @@
     const isCleanOverview = (txt) => txt && txt.trim().length > 10 && !txt.includes("Non abbiamo ancora una descrizione in italiano");
     const overviewNeedsFallback = !isCleanOverview(data.overview);
 
-    if (titleNeedsFallback || overviewNeedsFallback) {
+    if (!data._fallbackResolved && (titleNeedsFallback || overviewNeedsFallback)) {
+        let fallbackTransientError = false;
+        const onFallbackError = (err) => {
+            if (err?.response?.status !== 404) fallbackTransientError = true;
+            return null;
+        };
+        const needsOrigLang = Boolean(data.original_language && data.original_language !== 'it' && data.original_language !== 'en');
         try {
             const [enRes, origRes] = await Promise.all([
                 client.get(endpoint, {
                     params: {
                         language: 'en-US',
                         append_to_response: 'images',
                         include_image_language: 'it,en,null'
                     }
-                }).catch(() => null),
-                (data.original_language && data.original_language !== 'it' && data.original_language !== 'en')
+                }).catch(onFallbackError),
+                needsOrigLang
                     ? client.get(endpoint, {
                         params: {
                             language: data.original_language,
                             append_to_response: 'images',
                             include_image_language: 'it,en,null'
                         }
-                    }).catch(() => null)
+                    }).catch(onFallbackError)
                     : Promise.resolve(null)
             ]);
 
+            if (enRes?.isBudgetSkipped || (needsOrigLang && origRes?.isBudgetSkipped)) {
+                fallbackTransientError = true;
+            }
+
             const enData = enRes?.data;
             const origData = origRes?.data;
             if (enData) {
@@ -653,12 +664,23 @@
             if (!data.images?.posters?.length) {
                 const postersFromFallback = enData?.images?.posters || origData?.images?.posters || [];
                 if (postersFromFallback.length > 0) {
                     data.images = data.images || {};
-                    data.images.posters = postersFromFallback;
+                    data.images.posters = prioritizeLocalizedImages(postersFromFallback);
                 }
             }
+
+            if (!fallbackTransientError) {
+                data._fallbackResolved = true;
+                if (data.id || data.title || data.name) shouldPersistCache = true;
+            }
         } catch (_e) { /* fallback silenzioso */ }
+    } else if (shouldPersistCache) {
+        data._fallbackResolved = true;
+    }
+
+    if (shouldPersistCache) {
+        await tmdbDetailsCache.set(cacheKey, data);
     }
 
     // Estrazione Certificazione Età (Age Rating)
     let certification = null;
--- /dev/null
+++ b/tests/tmdbMetaFallbackCache.test.js
@@ -0,0 +1,158 @@
+/**
+ * Regression test for A1: linguistic fallback in `getTmdbMetaDetails` must be
+ * persisted into `tmdbDetailsCache` so warm-cache hits do not re-issue TMDB calls.
+ */
+
+const mockHttpCalls = [];
+let mockGetHandler = null;
+
+jest.mock('../src/infra/axiosClient', () => ({
+    createAxiosClient: jest.fn(() => ({
+        interceptors: { request: { use: () => {} }, response: { use: () => {} } },
+        request: jest.fn(),
+        get: jest.fn(async (url, config) => {
+            mockHttpCalls.push({ url, params: config?.params });
+            return mockGetHandler(url, config);
+        })
+    }))
+}));
+
+// Serialize values like Redis L2 so in-place RAM mutation cannot mask missing cache writes.
+const mockCacheStores = new Map();
+jest.mock('../src/cache/CacheManager', () => {
+    class FakeCacheManager {
+        constructor(namespace) {
+            this.namespace = namespace;
+            if (!mockCacheStores.has(namespace)) mockCacheStores.set(namespace, new Map());
+            this.store = mockCacheStores.get(namespace);
+        }
+        async getWithStatus(key) {
+            if (!this.store.has(key)) return { value: undefined, status: 'miss' };
+            return { value: JSON.parse(this.store.get(key)), status: 'fresh' };
+        }
+        async get(key) {
+            return (await this.getWithStatus(key)).value;
+        }
+        async set(key, value) {
+            this.store.set(key, JSON.stringify(value));
+        }
+        async delete(key) {
+            this.store.delete(key);
+        }
+        async clear() {
+            this.store.clear();
+        }
+    }
+    return FakeCacheManager;
+});
+
+jest.mock('../src/clients/tmdbBudget', () => ({
+    tmdbBudget: {
+        determineCategory: () => 'meta_click',
+        checkBudget: () => ({ allowed: true }),
+        recordCall: () => {}
+    },
+    TMDB_CATEGORIES: {
+        BACKFILL: 'backfill',
+        META_CLICK: 'meta_click',
+        SEARCH_LIVE: 'search_live',
+        EPISODES: 'episodes',
+        GENERAL: 'general'
+    }
+}));
+
+jest.mock('../src/infra/logger', () => ({ logError: jest.fn() }));
+
+const { getTmdbMetaDetails } = require('../src/clients/tmdb');
+
+describe('getTmdbMetaDetails language fallback caching', () => {
+    beforeEach(() => {
+        mockHttpCalls.length = 0;
+        mockCacheStores.forEach(store => store.clear());
+        jest.spyOn(console, 'error').mockImplementation(() => {});
+    });
+
+    afterEach(() => {
+        jest.restoreAllMocks();
+    });
+
+    test('persists EN fallback overview and serves second call with zero HTTP requests', async () => {
+        mockGetHandler = async (url, config) => {
+            if (url !== '/movie/550') throw new Error(`Unexpected url: ${url}`);
+            if (config?.params?.language === 'en-US') {
+                return {
+                    status: 200,
+                    data: {
+                        id: 550,
+                        title: 'Fight Club',
+                        original_title: 'Fight Club',
+                        original_language: 'en',
+                        overview: 'A ticking-time-bomb insomniac and a slippery soap salesman channel primal male aggression.',
+                        poster_path: '/en-poster.jpg',
+                        images: { posters: [{ iso_639_1: 'en', file_path: '/en-poster.jpg' }] }
+                    }
+                };
+            }
+            return {
+                status: 200,
+                data: {
+                    id: 550,
+                    title: 'Fight Club',
+                    original_title: 'Fight Club',
+                    original_language: 'en',
+                    overview: '',
+                    poster_path: null,
+                    release_date: '1999-10-15',
+                    images: { posters: [] },
+                    external_ids: { imdb_id: 'tt0137523' }
+                }
+            };
+        };
+
+        const first = await getTmdbMetaDetails('test-key', 'tmdb:550', 'movie');
+        expect(first.description).toContain('insomniac');
+        expect(mockHttpCalls).toHaveLength(2); // IT + EN fallback on cold miss
+
+        const second = await getTmdbMetaDetails('test-key', 'tmdb:550', 'movie');
+        expect(second.description).toContain('insomniac');
+        expect(mockHttpCalls).toHaveLength(2); // 0 extra HTTP calls on warm cache
+    });
+
+    test('does not re-run fallback when EN title matches original_title', async () => {
+        mockGetHandler = async () => ({
+            status: 200,
+            data: {
+                id: 27205,
+                title: 'Inception',
+                original_title: 'Inception',
+                original_language: 'en',
+                overview: 'Un ladro che entra nei sogni delle persone per rubare segreti aziendali.',
+                release_date: '2010-07-16'
+            }
+        });
+
+        await getTmdbMetaDetails('test-key', 'tmdb:27205', 'movie');
+        expect(mockHttpCalls).toHaveLength(2);
+
+        await getTmdbMetaDetails('test-key', 'tmdb:27205', 'movie');
+        expect(mockHttpCalls).toHaveLength(2);
+    });
+
+    test('retries fallback when EN request fails transiently instead of freezing incomplete data', async () => {
+        let failEn = true;
+        mockGetHandler = async (_url, config) => {
+            if (config?.params?.language === 'en-US') {
+                if (failEn) throw Object.assign(new Error('TMDB 503'), { response: { status: 503 } });
+                return { status: 200, data: { overview: 'Recovered English overview for this film.' } };
+            }
+            return {
+                status: 200,
+                data: { id: 999, title: 'Original', original_title: 'Original', original_language: 'en', overview: '' }
+            };
+        };
+
+        const first = await getTmdbMetaDetails('test-key', 'tmdb:999', 'movie');
+        expect(first.description).toBe('');
+        expect(mockHttpCalls).toHaveLength(2);
+
+        failEn = false;
+        const second = await getTmdbMetaDetails('test-key', 'tmdb:999', 'movie');
+        expect(second.description).toContain('Recovered English overview');
+        expect(mockHttpCalls).toHaveLength(3); // retried EN only, IT stayed cached
+
+        const third = await getTmdbMetaDetails('test-key', 'tmdb:999', 'movie');
+        expect(third.description).toContain('Recovered English overview');
+        expect(mockHttpCalls).toHaveLength(3); // now resolved and cached
+    });
+});
```

---

## 4. Existing Tests Impact (`rg "tmdbDetailsCache|getTmdbMetaDetails" tests/`)

All 13 test files matching `tmdbDetailsCache|getTmdbMetaDetails` in `tests/` were inspected:

- **11 tests mock `getTmdbMetaDetails` directly and are completely unaffected**:
  `tests/feedProtocolAndCatalogs.test.js`, `tests/hybridRatingsSync.test.js`, `tests/hybridRecommendationsModuleResolution.test.js`, `tests/metaHandlerEpisodeIds.test.js`, `tests/metaHandlerDumpImdbId.test.js`, `tests/metaHandlerCacheImmutability.test.js`, `tests/metaHandlerSeriesVideoOrder.test.js`, `tests/metaHandlerTier1Promotion.test.js`, `tests/schedaPosterCacheIta.test.js`, `tests/stremioSyncCadence.test.js` (plus `tests/schedaSenzaErdb.test.js`, comment only).
- **`tests/seedLearnedNames.test.js`**: Tests `scripts/seed_learned_names.js` against key pattern `tmdb_details_raw:full:v2:*` and raw TMDB fields (`title`/`name`/`original_title`/`original_name`/`release_date`/`first_air_date`). Unaffected because key shape and raw payload structure are preserved.
- **`tests/tier2SearchEnrich.test.js`**: Runs real `getTmdbMetaDetails` with mocked HTTP + `FakeCacheManager`. None of its 24 tests break:
  - Tests asserting `mockCacheKeys` contains `tmdb_details_raw:full:v2:...` still pass (`tmdbDetailsCache.set` is still called once on miss).
  - Warm-cache assertions (line 426) used `'Gli Avengers: Endgame'` (`itTitle !== originalTitle`), which did not enter the fallback branch — explaining why this bug passed CI.

## 5. Risks & Caveats

- **Extra field `_fallbackResolved: true`** on cached `tmdb_details_raw:full:v2:*` objects: ignored by `toStremioMetaItem` and `seed_learned_names.js`, but any future test doing `toEqual` against raw cached JSON would need to expect it.
- **Transient-error check**: `onFallbackError` assumes Axios-style `err.response.status` (treating `404` as authoritative and everything else as transient).
- **Unapplied verification**: Because this audit run is read-only, the diff above has not yet been applied or executed with `npx jest`; apply with `git apply` and run `npx jest tests/tmdbMetaFallbackCache.test.js tests/tier2SearchEnrich.test.js`.
