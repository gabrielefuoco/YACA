# Audit 2 — Patch Proposals A2, A3, A5

> Tutti i diff in questo documento sono patch unificate verificate con `git apply --check` sul working tree di `C:/Users/gabri/APP/YACA` (nessun file tracciato modificato).

---

## A2 — `semiDaGrafo` over-fetch (100 vs 20) & `mapDuckDbRowToMeta` redundant `JSON.parse`

### 1. Evidence

#### 1a. `semiDaGrafo` (`src/ricerca/compilatore.js:167-221`)
- `SEMI_CAP` is `100` (`src/ricerca/compilatore.js:167`), and `semiDaGrafo` passes `{ semi, medium, cap: SEMI_CAP }` to `vicini(...)` (`lines 198-201`).
- After deduplicating up to 100 neighbour IDs into `ids` (`line 207`), it unconditionally passes **all** `ids` (`ids.length === 100`) to `cerca` (`line 210`):
  ```js
  const metas = await cerca({ ...piano.filtri, tmdbIds: ids, uniqueById: true }, type, 0, ids.length, contesto);
  ...
  const ordinati = ids.map(id => perId.get(id)).filter(Boolean);
  if (ordinati.length === 0) return null;

  return { items: ordinati.slice(skip, skip + cap), motivi: ['simile:grafo'] };
  ```
- For a standard 20-item page (`skip = 0`, `cap = 20` in `eseguiPiano` at `lines 239-240`), **100 IDs are queried in DuckDB (`WHERE "id" IN (...)`) and mapped via `mapDuckDbRowToMeta`**, then 80 items are discarded by `ordinati.slice(skip, skip + cap)` (`line 220`).
- **Safety finding on naive slicing**:
  - **NOT SAFE** to lower `SEMI_CAP` to `20` or unconditionally slice `ids.slice(0, skip + cap)` / `ids.slice(skip, skip + cap)` without a fallback tail query. `cerca` applies `piano.filtri` (e.g. `anno`, `with_genres`, `isAnime`), `adult = false` (`src/indice/compiler.js:29`), `kidsMode`, and skips IDs missing from DuckDB (`tests/compilatore.test.js:195`). If *k* of the first `skip + cap` IDs are filtered out, an unconditional slice returns fewer than `cap` items, shifts items on `skip > 0`, or wrongly falls back to `simile:colonna`.
  - **SAFE** alternative: query `headIds = ids.slice(0, skip + cap)` first; **only** if `ordinati.length < skip + cap` (i.e. filters or missing rows dropped at least one item), query `tailIds = ids.slice(headIds.length)` and merge into `perId`. Unfiltered pages query 20 IDs instead of 100 (-80%), while filtered/sparse pages produce 100% identical items in identical order.

#### 1b. `mapDuckDbRowToMeta` (`src/indice/duckDbProvider.js:243-342`)
- On the `q.tmdbIds` / `q.items` / `q.ids` path (`src/indice/duckDbProvider.js:29-31, 171-178, 195-204, 368-378`), every returned row passes through `mapDuckDbRowToMeta(item, type === 'movie')`.
- `mapDuckDbRowToMeta` executes up to **7 `JSON.parse` calls per row** (`lines 255-271`):
  1. `item.genres` (`line 255`) — **NEEDED** (`meta.genres`, `meta.genre_ids`, `normalizeAnimeMarker`, `isItemInappropriateForKids`, `StremioFormatter`).
  2. `item.watch_providers_it` (`line 256`) — **UNUSED** on catalog/ricerca path (only put into `rawTMDB['watch/providers'].results.IT`, which `StremioFormatter.sanitizeCatalogMeta` drops).
  3. `item.watch_providers_us` (`line 257`) — **UNUSED** on catalog/ricerca path (only put into `rawTMDB['watch/providers'].results.US`).
  4. `item.cast` (`line 258`) — **UNUSED** on catalog/ricerca serving path (`StremioFormatter.js:437` reads `item.cast`, not `rawTMDB.credits.cast`; `rawTMDB.credits.cast` is read by `MetadataHydrator.js:89` and `tests/compilatore.test.js:285`).
  5. `item.directors` (`line 261`) + `.map(...)` — **UNUSED** on catalog/ricerca serving path (`rawTMDB.credits.crew` is read by `src/pool/composer.js:115` and `src/profile/ProfileScorer.js:515`).
  6. `item.writers` (`line 267`) + `.map(...)` — **UNUSED** on catalog/ricerca serving path.
  7. `item.keywords` (`line 271`) — **NEEDED** (`meta.keywords`, `normalizeAnimeMarker`, `isItemInappropriateForKids`).
- **Safety finding on field removal**:
  - **NOT SAFE** to drop `rawTMDB['watch/providers']` or `rawTMDB.credits` unconditionally, because `src/pool/composer.js:115` (`credits.crew`), `src/stremio/processors/MetadataHydrator.js:89` (`credits.cast`), `tests/compilatore.test.js:285` (`credits.cast`), and `tests/watchProviderRegion.test.js:81-82` (`watch/providers`) read them from `mapDuckDbRowToMeta` output.
  - **SAFE** alternative: eagerly parse only `genres` and `keywords` (2 `JSON.parse` calls per row), and define `rawTMDB['watch/providers']` and `rawTMDB.credits` as memoized enumerable lazy getters (`Object.defineProperty`). On the catalog/ricerca path where `rawTMDB` is dropped by `StremioFormatter`, **5 of 7 `JSON.parse` calls per row are skipped** (combined with the 20-ID slice: **40 `JSON.parse` calls per page instead of 700**, -94.3%), while any caller reading `credits` or `watch/providers` gets the exact same object.

### 2. Diff

```diff
--- a/src/ricerca/compilatore.js
+++ b/src/ricerca/compilatore.js
@@ -207,14 +207,26 @@ async function semiDaGrafo(piano, { type, skip, cap, contesto, cerca, vicini })
     const ids = [...new Set(elenco.map(vicino => Number(vicino && vicino.tmdbId)).filter(id => Number.isFinite(id) && id > 0))];
     if (ids.length === 0) return null;
 
-    const metas = await cerca({ ...piano.filtri, tmdbIds: ids, uniqueById: true }, type, 0, ids.length, contesto);
+    const needed = Math.max(0, (Number(skip) || 0) + (Number(cap) || 0));
+    const headIds = needed > 0 && ids.length > needed ? ids.slice(0, needed) : ids;
+
     const perId = new Map();
-    for (const meta of Array.isArray(metas) ? metas : []) {
-        const id = idNumerico(meta);
-        if (id && !perId.has(id)) perId.set(id, meta);
+    const indicizzaMetas = (metas) => {
+        for (const meta of Array.isArray(metas) ? metas : []) {
+            const id = idNumerico(meta);
+            if (id && !perId.has(id)) perId.set(id, meta);
+        }
+    };
+
+    indicizzaMetas(await cerca({ ...piano.filtri, tmdbIds: headIds, uniqueById: true }, type, 0, headIds.length, contesto));
+    let ordinati = headIds.map(id => perId.get(id)).filter(Boolean);
+
+    if (ordinati.length < needed && headIds.length < ids.length) {
+        const tailIds = ids.slice(headIds.length);
+        indicizzaMetas(await cerca({ ...piano.filtri, tmdbIds: tailIds, uniqueById: true }, type, 0, tailIds.length, contesto));
+        ordinati = ids.map(id => perId.get(id)).filter(Boolean);
     }
 
-    const ordinati = ids.map(id => perId.get(id)).filter(Boolean);
     if (ordinati.length === 0) return null;
 
     return { items: ordinati.slice(skip, skip + cap), motivi: ['simile:grafo'] };
--- a/src/indice/duckDbProvider.js
+++ b/src/indice/duckDbProvider.js
@@ -221,6 +221,33 @@ function sanitizeBigInt(val) {
 
 const CJK_REGEX = /[\u3040-\u30ff\u4e00-\u9faf]/;
 
+function parseJsonField(raw, fallback) {
+    if (!raw) return fallback;
+    if (typeof raw !== 'string') return raw;
+    try {
+        return JSON.parse(raw);
+    } catch (_e) {
+        return fallback;
+    }
+}
+
+function defineLazyProp(target, key, compute) {
+    Object.defineProperty(target, key, {
+        enumerable: true,
+        configurable: true,
+        get() {
+            const value = compute();
+            Object.defineProperty(target, key, {
+                value,
+                enumerable: true,
+                writable: true,
+                configurable: true
+            });
+            return value;
+        }
+    });
+}
+
 function resolveDisplayTitle(item, isMovie = true) {
     const itTitle = isMovie ? (item.title || item.name) : (item.name || item.title);
     const enTitle = isMovie ? (item.title_en || item.name_en) : (item.name_en || item.title_en);
@@ -245,30 +272,8 @@ function mapDuckDbRowToMeta(item, isMovie = true) {
     let poster = item.poster_path ? `https://image.tmdb.org/t/p/w500${item.poster_path}` : null;
     let background = item.backdrop_path ? `https://image.tmdb.org/t/p/original${item.backdrop_path}` : null;
     
-    let parsedGenres = [];
-    let parsedProvidersIT = null;
-    let parsedProvidersUS = null;
-    let parsedCast = [];
-    let parsedCrew = [];
-    let parsedKeywords = [];
-    
-    try { if (item.genres) parsedGenres = typeof item.genres === 'string' ? JSON.parse(item.genres) : item.genres; } catch(e){}
-    try { if (item.watch_providers_it) parsedProvidersIT = typeof item.watch_providers_it === 'string' ? JSON.parse(item.watch_providers_it) : item.watch_providers_it; } catch(e){}
-    try { if (item.watch_providers_us) parsedProvidersUS = typeof item.watch_providers_us === 'string' ? JSON.parse(item.watch_providers_us) : item.watch_providers_us; } catch(e){}
-    try { if (item.cast) parsedCast = typeof item.cast === 'string' ? JSON.parse(item.cast) : item.cast; } catch(e){}
-    try { 
-        if (item.directors) {
-            const dirs = typeof item.directors === 'string' ? JSON.parse(item.directors) : item.directors;
-            parsedCrew.push(...dirs.map(d => ({ ...d, job: d.job || 'Director' })));
-        }
-    } catch(e){}
-    try { 
-        if (item.writers) {
-            const wrs = typeof item.writers === 'string' ? JSON.parse(item.writers) : item.writers;
-            parsedCrew.push(...wrs.map(w => ({ ...w, job: w.job || 'Writer' })));
-        }
-    } catch(e){}
-    try { if (item.keywords) parsedKeywords = typeof item.keywords === 'string' ? JSON.parse(item.keywords) : item.keywords; } catch(e){}
+    const parsedGenres = parseJsonField(item.genres, []);
+    const parsedKeywords = parseJsonField(item.keywords, []);
 
     const voteCount = sanitizeBigInt(item.vote_count) || 0;
     const voteAverage = item.vote_average !== null && item.vote_average !== undefined ? Number(item.vote_average) : undefined;
@@ -291,11 +296,29 @@ function mapDuckDbRowToMeta(item, isMovie = true) {
         genres: parsedGenres,
         belongs_to_collection: item.collection_id ? { id: sanitizeBigInt(item.collection_id), name: item.collection_name } : null,
         collection_id: sanitizeBigInt(item.collection_id),
-        'watch/providers': { results: { IT: parsedProvidersIT, US: parsedProvidersUS } },
-        credits: { cast: parsedCast, crew: parsedCrew },
         keywords: { results: parsedKeywords, keywords: parsedKeywords }
     };
 
+    defineLazyProp(rawTMDB, 'watch/providers', () => ({
+        results: {
+            IT: parseJsonField(item.watch_providers_it, null),
+            US: parseJsonField(item.watch_providers_us, null)
+        }
+    }));
+    defineLazyProp(rawTMDB, 'credits', () => {
+        const parsedCast = parseJsonField(item.cast, []);
+        const parsedCrew = [];
+        const dirs = parseJsonField(item.directors, null);
+        if (Array.isArray(dirs)) {
+            parsedCrew.push(...dirs.map(d => ({ ...d, job: d.job || 'Director' })));
+        }
+        const wrs = parseJsonField(item.writers, null);
+        if (Array.isArray(wrs)) {
+            parsedCrew.push(...wrs.map(w => ({ ...w, job: w.job || 'Writer' })));
+        }
+        return { cast: parsedCast, crew: parsedCrew };
+    });
+
     if (item.logo_path) {
         rawTMDB.images = { logos: [{ file_path: item.logo_path }] };
     }
--- /dev/null
+++ b/tests/semiDaGrafoEfficiency.test.js
@@ -0,0 +1,78 @@
+/**
+ * Behavioural test for A2:
+ * - `semiDaGrafo` queries only `skip + cap` IDs when all match, and falls back to the tail
+ *   when filters drop items so output & order remain identical.
+ * - `mapDuckDbRowToMeta` runs only 2 `JSON.parse` calls (genres, keywords) when unused
+ *   `rawTMDB['watch/providers']` and `rawTMDB.credits` are not read, while still resolving
+ *   them lazily on demand.
+ */
+
+const { compilaIntento, eseguiPiano } = require('../src/ricerca/compilatore');
+const { mapDuckDbRowToMeta } = require('../src/indice/duckDbProvider');
+
+describe('A2: semiDaGrafo slicing and lazy JSON.parse in mapDuckDbRowToMeta', () => {
+    afterEach(() => {
+        jest.restoreAllMocks();
+    });
+
+    test('requests only skip+cap IDs when all head neighbours exist in index', async () => {
+        const vicini = jest.fn(async () => ({
+            vicini: Array.from({ length: 100 }, (_, i) => ({ tmdbId: 1000 + i, medium: 'movie', punteggio: 100 - i }))
+        }));
+        const cerca = jest.fn(async (filtri) =>
+            filtri.tmdbIds.map(id => ({ id: `tmdb:${id}`, _tmdbId: id }))
+        );
+
+        const piano = compilaIntento({ simile_a: [1] }, { risolviKeyword: () => null });
+        const { items, motivi } = await eseguiPiano(piano, { type: 'movie', skip: 0, cap: 20, cerca, vicini });
+
+        expect(motivi).toContain('simile:grafo');
+        expect(cerca).toHaveBeenCalledTimes(1);
+        expect(cerca.mock.calls[0][0].tmdbIds).toHaveLength(20);
+        expect(items.map(i => i._tmdbId)).toEqual(Array.from({ length: 20 }, (_, i) => 1000 + i));
+    });
+
+    test('falls back to tail IDs when filters exclude head items, preserving exact 20-item page & order', async () => {
+        const vicini = jest.fn(async () => ({
+            vicini: Array.from({ length: 100 }, (_, i) => ({ tmdbId: 1 + i, medium: 'movie', punteggio: 100 - i }))
+        }));
+        const cerca = jest.fn(async (filtri) =>
+            filtri.tmdbIds.filter(id => id % 2 === 0).map(id => ({ id: `tmdb:${id}`, _tmdbId: id }))
+        );
+
+        const piano = compilaIntento({ simile_a: [99], anno: [2010, 2020] }, { risolviKeyword: () => null });
+        const { items } = await eseguiPiano(piano, { type: 'movie', skip: 0, cap: 20, cerca, vicini });
+
+        expect(cerca).toHaveBeenCalledTimes(2);
+        expect(cerca.mock.calls[0][0].tmdbIds).toHaveLength(20);
+        expect(cerca.mock.calls[1][0].tmdbIds).toHaveLength(80);
+        expect(items.map(i => i._tmdbId)).toEqual(Array.from({ length: 20 }, (_, i) => (i + 1) * 2));
+    });
+
+    test('mapDuckDbRowToMeta performs 2 JSON.parse calls unless watch/providers or credits are accessed', () => {
+        const parseSpy = jest.spyOn(JSON, 'parse');
+        const row = {
+            id: 27205,
+            title: 'Inception',
+            genres: '[{"id":28,"name":"Action"}]',
+            keywords: '[{"id":1,"name":"dream"}]',
+            watch_providers_it: '{"flatrate":[{"provider_id":8}]}',
+            watch_providers_us: '{"flatrate":[{"provider_id":1899}]}',
+            cast: '[{"id":6193,"name":"Leonardo DiCaprio"}]',
+            directors: '[{"id":525,"name":"Christopher Nolan"}]',
+            writers: '[{"id":525,"name":"Christopher Nolan"}]'
+        };
+
+        const meta = mapDuckDbRowToMeta(row, true);
+        expect(meta.genres).toEqual(['Action']);
+        expect(meta.genre_ids).toEqual([28]);
+        expect(meta.keywords).toEqual([{ id: 1, name: 'dream' }]);
+        expect(parseSpy).toHaveBeenCalledTimes(2);
+
+        expect(meta.rawTMDB['watch/providers'].results.IT.flatrate[0].provider_id).toBe(8);
+        expect(meta.rawTMDB['watch/providers'].results.US.flatrate[0].provider_id).toBe(1899);
+        expect(meta.rawTMDB.credits.cast[0].id).toBe(6193);
+        expect(meta.rawTMDB.credits.crew).toHaveLength(2);
+        expect(parseSpy).toHaveBeenCalledTimes(7);
+    });
+});
```

### 3. Test
- [tests/semiDaGrafoEfficiency.test.js](file:///C:/Users/gabri/APP/YACA/tests/semiDaGrafoEfficiency.test.js) (new):
  1. Verifies `cerca` is called once with 20 IDs (instead of 100) on a 20-item page when all head neighbours match.
  2. Verifies tail fallback runs when filters drop head items, returning the exact same 20 items in the exact same graph order.
  3. Spies on `JSON.parse` to verify 2 calls per row on `mapDuckDbRowToMeta` (down from 7) while preserving `rawTMDB['watch/providers']` and `rawTMDB.credits` on lazy access.

### 4. Risk
- **Invariant that must NOT change**: A page of `semiDaGrafo` must return the **exact same items in the exact same graph order**, including when `piano.filtri`, `adult = false`, `kidsMode`, or missing DuckDB IDs filter out neighbours, and when `skip > 0`. Lazy getters on `rawTMDB` must remain enumerable and return identical `credits` and `watch/providers` shapes to `MetadataHydrator`, `pool/composer`, and tests.
- **Risk**:
  - Slicing without tail fallback (`NOT SAFE` — stopped) would under-fill filtered pages or shift `skip > 0` pages.
  - With the 2-step tail fallback, filtered queries issue 2 `cerca` calls (20 + 80 IDs) instead of 1 (100 IDs), which is slightly more DuckDB round-trip overhead only on filtered pages.
  - If an external caller clones `rawTMDB` via `{ ...meta.rawTMDB }` without reading `credits`/`watch/providers` first, `Object.assign`/spread triggers the enumerable getter (safe, falls back to eager evaluation).

---

## A3 — `idratazione.js` applies `delayMs: 150` on local DuckDB/cache path

### 1. Evidence
- Call site #1 — foreground pagination loop (`src/stremio/idratazione.js:155-169`):
  ```js
  for (let i = 0; i < recommendationIds.length && cleanResults.length < targetCount; i += BATCH_SIZE) {
      const chunk = recommendationIds.slice(i, i + BATCH_SIZE);
      processedIndex = i + chunk.length;
      const resolved = await rateLimitedMap(
          chunk,
          recItem => module.exports.resolveCardDetails(recItem, tmdbApiKey, mediaType, tmdbClientHolder),
          { batchSize: 3, delayMs: 150 }
      );
      for (const card of resolved) {
          if (cardSurvivesFilters(card, { isKidsMode, effectiveTypeSelectors })) {
              cleanResults.push(card);
              if (cleanResults.length >= targetCount) break;
          }
      }
  }
  ```
- Call site #2 — background warm-up (`src/stremio/idratazione.js:173-195`):
  ```js
  if (nextBatchIds.length > 0) {
      global.setImmediate(() => {
          rateLimitedMap(
              nextBatchIds,
              async (recItem) => {
                  try {
                      ...
                      const duckMeta = await getDuckDbMetaDetailsSafe(normalizedId, tmdbType);
                      if (!duckMeta || !duckMeta.rawTMDB) {
                          await tmdb.getTmdbMovieDetails(tmdbApiKey, normalizedId, tmdbType);
                      }
                  } catch (_e) {
                      console.warn('[Idratazione] Errore warm-up background:', _e?.message || _e);
                  }
              },
              { batchSize: 2, delayMs: 150 }
          ).catch(err => console.error('[Background-Warmup] Error:', err.message));
      });
  }
  ```
- Why the delay runs on the local path:
  - In `resolveCardDetails` (`src/stremio/idratazione.js:43-53`), `getDuckDbMetaDetailsSafe` (local DuckDB) runs first, and `tmdb.getTmdbMovieDetails` (`src/clients/tmdb.js:777-785`, which itself checks `tmdbDetailsCache` before HTTP) is only called on a DuckDB miss.
  - Yet `rateLimitedMap` (`src/infra/rateLimiter.js:39-41`) executes `if (delayMs > 0 && currentIndex < items.length) await sleep(delayMs);` unconditionally after **every** item in every worker.
  - On a 20-item page resolved 100% locally from DuckDB (`batchSize: 3`, `delayMs: 150`), workers perform ~17 sleeps (~5–6 sequential 150 ms waits), adding **~750–900 ms of pure idle latency per page** (and another ~1,350 ms in background warm-up).

### 2. Diff

```diff
--- a/src/stremio/idratazione.js
+++ b/src/stremio/idratazione.js
@@ -16,6 +16,19 @@ const { rateLimitedMap } = require('../infra/rateLimiter');
 const { isItemInappropriateForKids } = require('../catalog/kidsModeFilters');
 const { isItemAnime } = require('../anime');
 
+const TMDB_NETWORK_DELAY_MS = 150;
+
+async function waitForTmdbNetworkSlot(holder, delayMs = TMDB_NETWORK_DELAY_MS) {
+    if (!holder || delayMs <= 0) return;
+    const now = Date.now();
+    const scheduledAt = Math.max(now, holder.nextTmdbCallAt || 0);
+    holder.nextTmdbCallAt = scheduledAt + delayMs;
+    const waitMs = scheduledAt - now;
+    if (waitMs > 0) {
+        await new Promise(resolve => setTimeout(resolve, waitMs));
+    }
+}
+
 async function getDuckDbMetaDetailsSafe(id, type) {
     try {
         const duckDbProvider = require('../indice');
@@ -49,7 +62,11 @@ async function resolveCardDetails(recItem, tmdbApiKey, mediaType, tmdbClientHold
         } catch (_e) {}
 
         if (!item) {
-            item = await tmdb.getTmdbMovieDetails(tmdbApiKey, normalizedId, tmdbType);
+            item = await tmdb.getTmdbMovieDetails(tmdbApiKey, normalizedId, tmdbType, { cacheOnly: true });
+            if (!item) {
+                await waitForTmdbNetworkSlot(tmdbClientHolder);
+                item = await tmdb.getTmdbMovieDetails(tmdbApiKey, normalizedId, tmdbType);
+            }
         }
 
         if (!item) return null;
@@ -158,7 +175,7 @@ async function idrataEImpaginaCandidati({
         const resolved = await rateLimitedMap(
             chunk,
             recItem => module.exports.resolveCardDetails(recItem, tmdbApiKey, mediaType, tmdbClientHolder),
-            { batchSize: 3, delayMs: 150 }
+            { batchSize: 3, delayMs: 0 }
         );
         for (const card of resolved) {
             if (cardSurvivesFilters(card, { isKidsMode, effectiveTypeSelectors })) {
@@ -171,6 +188,7 @@ async function idrataEImpaginaCandidati({
     // Warm-up dei successivi elementi in background
     const nextBatchIds = recommendationIds.slice(processedIndex, processedIndex + limit);
     if (nextBatchIds.length > 0) {
+        const warmupHolder = { nextTmdbCallAt: 0 };
         global.setImmediate(() => {
             rateLimitedMap(
                 nextBatchIds,
@@ -183,13 +201,17 @@ async function idrataEImpaginaCandidati({
                         const tmdbType = (itemMedium === 'tv' || itemMedium === 'series') ? 'tv' : (itemMedium === 'movie' ? 'movie' : (mediaType === 'movie' ? 'movie' : 'tv'));
                         const duckMeta = await getDuckDbMetaDetailsSafe(normalizedId, tmdbType);
                         if (!duckMeta || !duckMeta.rawTMDB) {
-                            await tmdb.getTmdbMovieDetails(tmdbApiKey, normalizedId, tmdbType);
+                            const cached = await tmdb.getTmdbMovieDetails(tmdbApiKey, normalizedId, tmdbType, { cacheOnly: true });
+                            if (!cached) {
+                                await waitForTmdbNetworkSlot(warmupHolder);
+                                await tmdb.getTmdbMovieDetails(tmdbApiKey, normalizedId, tmdbType);
+                            }
                         }
                     } catch (_e) {
                         console.warn('[Idratazione] Errore warm-up background:', _e?.message || _e);
                     }
                 },
-                { batchSize: 2, delayMs: 150 }
+                { batchSize: 2, delayMs: 0 }
             ).catch(err => console.error('[Background-Warmup] Error:', err.message));
         });
     }
--- /dev/null
+++ b/tests/idratazioneNoLocalSleep.test.js
@@ -0,0 +1,68 @@
+/**
+ * Behavioural test for A3:
+ * Local DuckDB resolution in `idrataEImpaginaCandidati` must not incur `delayMs: 150`
+ * sleeps, while real TMDB HTTP misses remain rate-limited (~150 ms spacing).
+ */
+
+const indice = require('../src/indice');
+const tmdb = require('../src/clients/tmdb');
+const { idrataEImpaginaCandidati } = require('../src/stremio/idratazione');
+
+describe('A3: idratazione skips rate-limit sleep on local resolution', () => {
+    afterEach(() => {
+        jest.restoreAllMocks();
+    });
+
+    test('20 local DuckDB items hydrate with zero TMDB calls and well under 150 ms', async () => {
+        jest.spyOn(indice, 'getDuckDbMetaDetails').mockImplementation(async (id) => ({
+            rawTMDB: {
+                id: Number(id),
+                title: `Film ${id}`,
+                poster_path: `/p${id}.jpg`,
+                backdrop_path: `/b${id}.jpg`,
+                vote_average: 7.5,
+                genres: [{ id: 18 }],
+                keywords: { keywords: [] }
+            }
+        }));
+        const tmdbSpy = jest.spyOn(tmdb, 'getTmdbMovieDetails').mockResolvedValue(null);
+
+        const ids = Array.from({ length: 20 }, (_, i) => 100 + i);
+        const t0 = Date.now();
+        const cards = await idrataEImpaginaCandidati({
+            recommendationIds: ids,
+            skip: 0,
+            limit: 20,
+            tmdbApiKey: 'test-key',
+            mediaType: 'movie'
+        });
+        const elapsedMs = Date.now() - t0;
+
+        expect(cards).toHaveLength(20);
+        expect(cards.map(c => c.id)).toEqual(ids.map(id => `tmdb:${id}`));
+        expect(tmdbSpy).not.toHaveBeenCalled();
+        expect(elapsedMs).toBeLessThan(150);
+    });
+
+    test('real TMDB network misses still pace calls at >= 150 ms', async () => {
+        jest.spyOn(indice, 'getDuckDbMetaDetails').mockResolvedValue(null);
+        const callTimes = [];
+        jest.spyOn(tmdb, 'getTmdbMovieDetails').mockImplementation(async (_key, id, _type, opts) => {
+            if (opts && opts.cacheOnly) return null;
+            callTimes.push(Date.now());
+            return { id: Number(id), title: `Net ${id}`, genres: [], keywords: { keywords: [] } };
+        });
+
+        const cards = await idrataEImpaginaCandidati({
+            recommendationIds: [1, 2, 3],
+            skip: 0,
+            limit: 3,
+            tmdbApiKey: 'test-key',
+            mediaType: 'movie'
+        });
+
+        expect(cards.map(c => c.id)).toEqual(['tmdb:1', 'tmdb:2', 'tmdb:3']);
+        expect(callTimes).toHaveLength(3);
+        expect(callTimes[2] - callTimes[0]).toBeGreaterThanOrEqual(250);
+    });
+});
```

### 3. Test
- [tests/idratazioneNoLocalSleep.test.js](file:///C:/Users/gabri/APP/YACA/tests/idratazioneNoLocalSleep.test.js) (new):
  1. Hydrates 20 DuckDB-backed IDs via `idrataEImpaginaCandidati`: asserts all 20 cards match `tmdb:100..tmdb:119` in order, `tmdb.getTmdbMovieDetails` is called 0 times, and wall-clock time is `< 150 ms` (vs `~750-900 ms` with `delayMs: 150`).
  2. Forces 3 DuckDB + `cacheOnly` misses: asserts real TMDB calls still run in order and are paced (`callTimes[2] - callTimes[0] >= 250 ms`).

### 4. Risk
- **Invariant that must NOT change**: Cards returned by `idrataEImpaginaCandidati` must keep the exact same items, fields, filters (`kidsMode`, `animePolicy`), and order of `recommendationIds`; real TMDB HTTP calls must remain rate-limited (~150 ms spacing).
- **Risk**:
  - Adding the `{ cacheOnly: true }` pre-check before `waitForTmdbNetworkSlot` introduces one extra cache lookup only on DuckDB misses (same pattern already used in `src/stremio/processors/MetadataHydrator.js:20-23`).
  - If a test mocks `tmdb.getTmdbMovieDetails` without checking `options?.cacheOnly`, the `cacheOnly: true` call returns the mocked payload directly without sleeping (faster in tests, safe in prod).

---

## A5 — Double `sanitizeCatalogMeta` & 20–40 synchronous `statSync` calls per page

### 1. Evidence

#### 1a. Call chain proving double `sanitizeCatalogMeta` per item
1. **Call #1**: `catalogHandler` (`src/stremio/catalogHandler.js:265`) inside `fetchCatalog()` calls `formatStremioCatalog(finalResults, baseId, type, userConfig, isLandscape, hostUrl, catalogMeta)` (`src/stremio/formatters/StremioFormatter.js:501`), which runs `results.map(item => sanitizeCatalogMeta(item, sanitizeOptions))` (`StremioFormatter.js:525`) on all 20 items before caching (`cache.leggi` at `catalogHandler.js:322`) — and even when caching is bypassed (`extra?.search`, `yaca_search_history`, `versioniGrafoIgnote` at `catalogHandler.js:315-319`).
2. **Call #2**: `catalogHandler` (`src/stremio/catalogHandler.js:339`) unconditionally calls `applyPostCacheBadges(responseData, userConfig, hostUrl, catalogMeta, type, baseId)` (`src/stremio/badges.js:80`):
   - On airing-state catalogs (`isAiringStateCatalog(baseId, catalogMeta)` at `badges.js:100`): `applyAiringStateBadges` (`src/anime/airing.js:751, 783, 791, 796, 802`) calls `sanitizeCatalogMeta` on every item again.
   - On standard catalogs (`badges.js:160-161, 172-173`):
     - Anime items: `if (sanitizeOptions.shouldApplyEpisodeBadge || animeDubbed) processedMetas.push(sanitizeCatalogMeta(animeItem, sanitizeOptions));`
     - Non-anime items: `if (dubbed || sanitizeOptions.shouldApplyEpisodeBadge) processedMetas.push(sanitizeCatalogMeta(outItem, sanitizeOptions));`
   - Thus every item on search/simulcast/episode-badge catalogs and every dubbed item on normal catalogs runs `sanitizeCatalogMeta` **twice** per request (note also that calling `sanitizeCatalogMeta` a second time when `!dubbed && shouldApplyEpisodeBadge` on already-cached cards where `rawTMDB`/`videos` were stripped would even lose episode badges derived from `rawTMDB`).

#### 1b. 20–40 synchronous `statSync` calls per page
- `itaAnnotations.getSnapshot()` (`src/catalog/itaAnnotations.js:126`) and `animeAiringState.getSnapshot()` (`src/anime/airing.js:762`) are already called **once per page** (`src/stremio/badges.js:94, 116`) with a 60 s in-memory TTL, and `leggiToken` (`src/posters/sorgenti.js:21-67`) caches `sorgenti.json` for 60 s (`CHECK_INTERVAL_MS = 60000`).
- The 20–40 per-item `statSync` calls come from `sanitizeCatalogMeta` (`src/stremio/formatters/StremioFormatter.js:401, 413`) -> `urlPosterInCache` (`line 171`) -> `esistePosterInCache(nomeFile)` (`lines 157-164`):
  ```js
  function esistePosterInCache(nomeFile) {
      try {
          const stats = fs.statSync(path.join(getCacheDir(), nomeFile));
          return stats.isFile() && stats.size > 0;
      } catch {
          return false;
      }
  }
  ```
- Every item invokes `fs.statSync` synchronously during Pass 1 (`formatStremioCatalog`: 20 `statSync`s) and again during Pass 2 (`applyPostCacheBadges`: up to 20 more `statSync`s) = **20–40 synchronous `fs.statSync` calls per page**.
- **Fix**:
  1. Add `preloadPosterCache(items, { hostUrl, isLandscapeEnabled })` in `StremioFormatter.js`: checks `fs.promises.stat(cacheDir)` once per page (returning an empty `Map` immediately if missing), and stats the page's unique candidate poster files concurrently once per page via `Promise.all`, passing `posterCacheMap` into `sanitizeCatalogMeta` so `esistePosterInCache` does an O(1) `Map.get` with **0 `fs.statSync` calls per item** (and synchronous `formatStremioCatalog` without `posterCacheMap` checks `fs.statSync(cacheDir)` once for missing dirs).
  2. Eliminate the double `sanitizeCatalogMeta` pass:
     - `catalogHandler.js` skips `formatStremioCatalog` when `skipCache` (`extra?.search`, `yaca_search_history`, `versioniGrafoIgnote`) or `isAiringStateCatalogId`, letting `applyPostCacheBadges` (`forceSanitize: skipCache`) / `applyAiringStateBadges` sanitize each item **once**.
     - `badges.js` skips `sanitizeCatalogMeta` on already-formatted items (`item._rawPoster !== undefined && !options.forceSanitize`) when `!dubbed`, and for dubbed pre-formatted items without `_forceBadgeText`/`videos`/`rawTMDB` updates only `poster` via `applicaBadgeItaSuPreformattato` — resulting in **1 `sanitizeCatalogMeta` call per item** across all catalog paths.

### 2. Diff

```diff
--- a/src/stremio/formatters/StremioFormatter.js
+++ b/src/stremio/formatters/StremioFormatter.js
@@ -154,7 +154,10 @@ function getErdbId(item, context = 'default') {
  * sostituire un URL funzionante con un'immagine vuota sarebbe una regressione.
  * La cartella può non esistere (o non essere ancora montata): non è un errore.
  */
-function esistePosterInCache(nomeFile) {
+function esistePosterInCache(nomeFile, posterCacheMap = null) {
+    if (posterCacheMap instanceof Map) {
+        return posterCacheMap.get(nomeFile) === true;
+    }
     try {
         const stats = fs.statSync(path.join(getCacheDir(), nomeFile));
         return stats.isFile() && stats.size > 0;
@@ -168,7 +171,7 @@ function esistePosterInCache(nomeFile) {
  * Ritorna `null` in ogni altro caso (cartella vuota, nome non valido, file assente):
  * il chiamante deve allora tenere l'URL di oggi, identico.
  */
-function urlPosterInCache(hostUrl, erdbId, badge) {
+function urlPosterInCache(hostUrl, erdbId, badge, posterCacheMap = null) {
     if (!hostUrl || !erdbId) return null;
 
     let nomeFile;
@@ -179,10 +182,71 @@ function urlPosterInCache(hostUrl, erdbId, badge) {
         return null; // erdbId non utilizzabile: nessun nome, nessun file
     }
 
-    if (!esistePosterInCache(nomeFile)) return null;
+    if (!esistePosterInCache(nomeFile, posterCacheMap)) return null;
     return `${hostUrl}/erdb-poster/${nomeFile}`;
 }
 
+async function preloadPosterCache(items, { hostUrl, isLandscapeEnabled } = {}) {
+    if (!hostUrl || isLandscapeEnabled || !Array.isArray(items) || items.length === 0) {
+        return null;
+    }
+
+    const cacheDir = getCacheDir();
+    try {
+        const dirStat = await fs.promises.stat(cacheDir);
+        if (!dirStat.isDirectory()) return new Map();
+    } catch {
+        return new Map();
+    }
+
+    const candidateFiles = new Set();
+    for (const item of items) {
+        if (!item) continue;
+        const erdbId = getErdbId(item, 'poster') || getErdbId(item);
+        if (!erdbId) continue;
+        let source = null;
+        try {
+            source = leggiToken(erdbId, cacheDir) || null;
+        } catch {
+            source = null;
+        }
+        for (const badge of [null, BADGE_ITA]) {
+            try {
+                candidateFiles.add(posterFileName({ erdbId, badge, source }));
+            } catch {
+                // erdbId non utilizzabile
+            }
+        }
+    }
+
+    const cacheMap = new Map();
+    await Promise.all(Array.from(candidateFiles).map(async (nomeFile) => {
+        try {
+            const stats = await fs.promises.stat(path.join(cacheDir, nomeFile));
+            cacheMap.set(nomeFile, stats.isFile() && stats.size > 0);
+        } catch {
+            cacheMap.set(nomeFile, false);
+        }
+    }));
+    return cacheMap;
+}
+
+function applicaBadgeItaSuPreformattato(item, { hostUrl, isLandscapeEnabled, posterCacheMap } = {}) {
+    if (!item || isLandscapeEnabled || !hostUrl) return item;
+    const sourceImage = item._rawPoster || item.poster;
+    const posterErdbId = getErdbId(item, 'poster') || getErdbId(item) || null;
+    if (!sourceImage || !posterErdbId) return item;
+
+    const poster = urlPosterInCache(hostUrl, posterErdbId, BADGE_ITA, posterCacheMap)
+        || urlPosterComposto(hostUrl, {
+            erdbId: posterErdbId,
+            badge: BADGE_ITA,
+            source: sourceImage
+        })
+        || item.poster;
+    return { ...item, poster };
+}
+
 /**
  * Versione del poster composto: dipende dal CONTENUTO (id ERDB e badge) e dalla versione
  * del disegno, e la calcola `posterFileName` insieme al nome del file.
@@ -395,10 +459,11 @@ function sanitizeCatalogMeta(item, options = {}) {
     // - per titoli doppiati (soloIta o itaCacheBadge) si rimanda a urlPosterComposto per rendering on-miss;
     // - per titoli non doppiati e senza badge, si resta sul poster di TMDB (nessuna composizione necessaria).
     if (hostUrl && posterErdbId && finalPosterShape === 'poster') {
+        const posterCacheMap = options.posterCacheMap || null;
         const soloIta = !tlBadge && badgeText === BADGE_ITA;
         const senzaBadge = !badgeText && !tlBadge;
         if (soloIta) {
-            const urlInCache = urlPosterInCache(hostUrl, posterErdbId, BADGE_ITA);
+            const urlInCache = urlPosterInCache(hostUrl, posterErdbId, BADGE_ITA, posterCacheMap);
             if (urlInCache) {
                 poster = urlInCache;
             } else {
@@ -410,7 +475,7 @@ function sanitizeCatalogMeta(item, options = {}) {
             }
         } else if (senzaBadge) {
             const cacheBadge = (options.itaCacheBadge === true) ? BADGE_ITA : null;
-            const urlInCache = urlPosterInCache(hostUrl, posterErdbId, cacheBadge);
+            const urlInCache = urlPosterInCache(hostUrl, posterErdbId, cacheBadge, posterCacheMap);
             if (urlInCache) {
                 poster = urlInCache;
             }
@@ -498,7 +563,7 @@ function sanitizeCatalogMeta(item, options = {}) {
  * Funzione di formattazione finale pura: non esegue più fetch/hydrate (!).
  * Da richiamare DOPO che MetadataHydrator ha finito il suo lavoro.
  */
-function formatStremioCatalog(results, id, type, userConfig, isLandscapeEnabled, hostUrl, catalogMeta) {
+function formatStremioCatalog(results, id, type, userConfig, isLandscapeEnabled, hostUrl, catalogMeta, extraOptions = {}) {
     if (!Array.isArray(results)) return { metas: [] };
 
     const baseId = (id || '').startsWith('yaca_preset_') ? id.replace('yaca_preset_', '') : (id || '');
@@ -514,21 +579,34 @@ function formatStremioCatalog(results, id, type, userConfig, isLandscapeEnabled,
         formatStremioCatalog._loggedOnce = true;
     }
 
+    let posterCacheMap = extraOptions?.posterCacheMap || null;
+    if (!posterCacheMap && hostUrl && !isLandscapeEnabled) {
+        try {
+            const dirStat = fs.statSync(getCacheDir());
+            if (!dirStat.isDirectory()) posterCacheMap = new Map();
+        } catch {
+            posterCacheMap = new Map();
+        }
+    }
+
     const sanitizeOptions = {
         shouldApplyEpisodeBadge,
         isLandscapeEnabled,
         userConfig,
-        hostUrl
+        hostUrl,
+        ...(posterCacheMap ? { posterCacheMap } : {})
     };
 
     return {
-        metas: results.map(item => sanitizeCatalogMeta(item, sanitizeOptions))
+        metas: results.map(item => module.exports.sanitizeCatalogMeta(item, sanitizeOptions))
     };
 }
 
 module.exports = {
     formatStremioCatalog,
     sanitizeCatalogMeta,
+    preloadPosterCache,
+    applicaBadgeItaSuPreformattato,
     // Esportata perche' e' l'unica fonte di verita' degli id ERDB: anche gli script
     // offline (es. scripts/erdb-builder/dump-list.js) costruiscono cosi' le liste di poster.
     getErdbId,
--- a/src/stremio/badges.js
+++ b/src/stremio/badges.js
@@ -17,7 +17,7 @@ const {
     applyAiringStateBadges,
     findAiringStateDocument
 } = require('../anime');
-const { sanitizeCatalogMeta } = require('./formatters/StremioFormatter');
+const StremioFormatter = require('./formatters/StremioFormatter');
 
 const extractTmdbId = extractAnimeTmdbId;
 
@@ -103,11 +103,15 @@ async function applyPostCacheBadges(cachedData, userConfig, hostUrl, catalogMeta
 
     const activeProfileSettings = userConfig?.profiles?.find((p) => p.id === userConfig.activeProfileId)?.settings || {};
     const isLandscape = activeProfileSettings.isLandscapeEnabled || catalogMeta?.isLandscape || false;
+    const posterCacheMap = options.posterCacheMap !== undefined
+        ? options.posterCacheMap
+        : await StremioFormatter.preloadPosterCache(metas, { hostUrl, isLandscapeEnabled: isLandscape });
     const sanitizeOptions = {
         shouldApplyEpisodeBadge: (type === 'series' || type === 'anime') && (catalogMeta?.showEpisodeBadge === true || EPISODE_CATALOG_IDS.has(baseId)),
         isLandscapeEnabled: isLandscape,
         userConfig,
-        hostUrl
+        hostUrl,
+        ...(posterCacheMap ? { posterCacheMap } : {})
     };
 
     let itaSnapshot = options.itaSnapshot || null;
@@ -150,6 +154,7 @@ async function applyPostCacheBadges(cachedData, userConfig, hostUrl, catalogMeta
 
     for (let i = 0; i < metas.length; i++) {
         const item = metas[i];
+        const alreadyFormatted = item._rawPoster !== undefined && options.forceSanitize !== true;
 
         if (isItemAnime(item)) {
             const doc = animeSnapshot ? findAiringStateDocument(animeSnapshot, item) : null;
@@ -157,8 +162,13 @@ async function applyPostCacheBadges(cachedData, userConfig, hostUrl, catalogMeta
             const animeDubbed = await itaDubbed(item.type === 'movie' ? 'movie' : 'tv', animeTmdbId);
             const animeItem = { ...item, _itaBadge: animeDubbed, _itaOnlyBadge: true };
 
-            if (sanitizeOptions.shouldApplyEpisodeBadge || animeDubbed) {
-                processedMetas.push(sanitizeCatalogMeta(animeItem, sanitizeOptions));
+            if (!alreadyFormatted) {
+                processedMetas.push(StremioFormatter.sanitizeCatalogMeta(animeItem, sanitizeOptions));
+            } else if (animeDubbed) {
+                const needsSanitize = Boolean(animeItem._forceBadgeText || animeItem.videos || animeItem.rawTMDB);
+                processedMetas.push(needsSanitize
+                    ? StremioFormatter.sanitizeCatalogMeta(animeItem, sanitizeOptions)
+                    : StremioFormatter.applicaBadgeItaSuPreformattato(animeItem, sanitizeOptions));
             } else {
                 processedMetas.push(animeItem);
             }
@@ -169,8 +179,13 @@ async function applyPostCacheBadges(cachedData, userConfig, hostUrl, catalogMeta
         const dubbed = key ? await itaDubbed(key.type, key.id) : false;
         const outItem = { ...item, _itaBadge: dubbed };
 
-        if (dubbed || sanitizeOptions.shouldApplyEpisodeBadge) {
-            processedMetas.push(sanitizeCatalogMeta(outItem, sanitizeOptions));
+        if (!alreadyFormatted) {
+            processedMetas.push(StremioFormatter.sanitizeCatalogMeta(outItem, sanitizeOptions));
+        } else if (dubbed) {
+            const needsSanitize = Boolean(outItem._forceBadgeText || outItem.videos || outItem.rawTMDB);
+            processedMetas.push(needsSanitize
+                ? StremioFormatter.sanitizeCatalogMeta(outItem, sanitizeOptions)
+                : StremioFormatter.applicaBadgeItaSuPreformattato(outItem, sanitizeOptions));
         } else {
             processedMetas.push(outItem);
         }
--- a/src/anime/airing.js
+++ b/src/anime/airing.js
@@ -762,13 +762,15 @@ async function applyAiringStateBadges(metas, {
         const state = snapshot || await getSnapshot();
         const activeProfileSettings = userConfig?.profiles?.find((p) => p.id === userConfig.activeProfileId)?.settings || {};
         const isLandscape = activeProfileSettings.isLandscapeEnabled || catalogMeta?.isLandscape || false;
+        const { sanitizeCatalogMeta, preloadPosterCache } = require('../stremio/formatters/StremioFormatter');
+        const posterCacheMap = await preloadPosterCache(metas, { hostUrl, isLandscapeEnabled: isLandscape });
         const sanitizeOptions = {
             shouldApplyEpisodeBadge: type === 'series' || type === 'anime',
             isLandscapeEnabled: isLandscape,
             userConfig,
-            hostUrl
+            hostUrl,
+            ...(posterCacheMap ? { posterCacheMap } : {})
         };
-        const { sanitizeCatalogMeta } = require('../stremio/formatters/StremioFormatter');
         const mStore = mappingStore || require('./mapping');
 
         const processed = [];
--- a/src/stremio/catalogHandler.js
+++ b/src/stremio/catalogHandler.js
@@ -18,7 +18,7 @@ const { EPISODE_CATALOG_IDS } = require('./constants');
 
 const CatalogRouter = require('./CatalogRouter');
 const { hydrateEpisodeBadgesFromCache } = require('../stremio/processors/MetadataHydrator');
-const { formatStremioCatalog } = require('../stremio/formatters/StremioFormatter');
+const { formatStremioCatalog, preloadPosterCache } = require('../stremio/formatters/StremioFormatter');
 const {
     normalizeAnimeMarker,
     isAiringStateCatalog,
@@ -131,8 +131,9 @@ async function catalogHandler(args, userConfig, hostUrl) {
     const ttl = CACHE_TTL_MS;
 
     let builds = 0;
+    const isAiringStateCatalogId = isAiringStateCatalog(baseId, catalogMeta);
 
-    const fetchCatalog = async () => {
+    const fetchCatalog = async (skipFormat = false) => {
         builds += 1;
         const buildStartedAt = Date.now();
         let builtMetas = 0;
@@ -260,8 +261,14 @@ async function catalogHandler(args, userConfig, hostUrl) {
 
             applyCatalogSpecialOrdering(finalResults, baseId);
 
+            if (skipFormat || isAiringStateCatalogId) {
+                builtMetas = finalResults.length;
+                return { metas: finalResults };
+            }
+
             // 4. FORMATTAZIONE (STREMIO)
             const isLandscape = activeProfileSettings.isLandscapeEnabled || catalogMeta?.isLandscape || false;
+            const posterCacheMap = await preloadPosterCache(finalResults, { hostUrl, isLandscapeEnabled: isLandscape });
             const formattedData = formatStremioCatalog(
                 finalResults,
                 baseId,
@@ -269,7 +276,8 @@ async function catalogHandler(args, userConfig, hostUrl) {
                 userConfig,
                 isLandscape,
                 hostUrl,
-                catalogMeta
+                catalogMeta,
+                { posterCacheMap }
             );
 
             builtMetas = formattedData?.metas?.length || 0;
@@ -290,7 +298,6 @@ async function catalogHandler(args, userConfig, hostUrl) {
 
     const isWatchlistCatalog = typeof id === 'string' && id.startsWith('yaca_watchlist');
     const isDailyWindow = isDailyWindowCatalog(id);
-    const isAiringStateCatalogId = isAiringStateCatalog(baseId, catalogMeta);
 
     // Un solo posto decide il TTL effettivo. Le finestre strette non sono un dettaglio di cache:
     // un catalogo che si muove (watchlist) o che cambia ogni giorno (daily window, simulcast) non
@@ -311,15 +318,14 @@ async function catalogHandler(args, userConfig, hostUrl) {
     // transitorio non si memorizza (decisione 14): si ricalcola, e si torna in cache da soli
     // appena il grafo risponde.
     const versioniGrafoIgnote = isHero && !(graphVersions && graphVersions.artefatto && graphVersions.ricetta);
+    const skipCache = Boolean(extra?.search || baseId === 'yaca_search_history' || versioniGrafoIgnote);
     let responseData;
-    if (extra?.search || baseId === 'yaca_search_history') {
-        responseData = await fetchCatalog();
-    } else if (versioniGrafoIgnote) {
-        responseData = await fetchCatalog();
+    if (skipCache) {
+        responseData = await fetchCatalog(true);
     } else if (extra?.warmupMode) {
-        responseData = await cache.leggi(catalogDesc, fetchCatalog);
+        responseData = await cache.leggi(catalogDesc, () => fetchCatalog(false));
     } else {
-        responseData = await cache.leggi(catalogDesc, fetchCatalog);
+        responseData = await cache.leggi(catalogDesc, () => fetchCatalog(false));
     }
 
     if (builds === 0 && !versioniGrafoIgnote) {
@@ -342,7 +348,8 @@ async function catalogHandler(args, userConfig, hostUrl) {
         hostUrl,
         catalogMeta,
         type,
-        baseId
+        baseId,
+        { forceSanitize: skipCache }
     );
 
     return allineaIdFilm(conBadge);
--- /dev/null
+++ b/tests/catalogSingleSanitizeNoStatStorm.test.js
@@ -0,0 +1,122 @@
+/**
+ * Behavioural test for A5:
+ * - `sanitizeCatalogMeta` runs at most once per item on the catalog path (search & cached).
+ * - `fs.statSync` is not called per item across a 20-item page.
+ */
+
+const fs = require('fs');
+const os = require('os');
+const path = require('path');
+
+jest.mock('../src/stremio/CatalogRouter', () => ({
+    routeCatalogRequest: jest.fn()
+}));
+
+jest.mock('../src/cache', () => ({
+    leggi: jest.fn(async (_desc, fn) => fn())
+}));
+
+jest.mock('../src/catalog/itaAnnotations', () => ({
+    getSnapshot: jest.fn()
+}));
+
+jest.mock('../src/indice', () => ({
+    resolveImdbIds: jest.fn(async () => ({})),
+    resolveTmdbToImdb: jest.fn(async () => ({}))
+}));
+
+const CatalogRouter = require('../src/stremio/CatalogRouter');
+const itaAnnotations = require('../src/catalog/itaAnnotations');
+const StremioFormatter = require('../src/stremio/formatters/StremioFormatter');
+const { catalogHandler } = require('../src/stremio/catalogHandler');
+
+describe('A5: single sanitizeCatalogMeta per item and no per-item statSync storm', () => {
+    const prevCacheDir = process.env.ERDB_CACHE_DIR;
+    let cacheDir;
+
+    beforeAll(() => {
+        cacheDir = fs.mkdtempSync(path.join(os.tmpdir(), 'yaca-a5-'));
+        fs.writeFileSync(
+            path.join(cacheDir, 'tmdb-movie-238-e5611aea_ITA.jpg'),
+            Buffer.from([0xff, 0xd8, 0xff, 0xe0])
+        );
+        process.env.ERDB_CACHE_DIR = cacheDir;
+    });
+
+    afterAll(() => {
+        if (prevCacheDir === undefined) delete process.env.ERDB_CACHE_DIR;
+        else process.env.ERDB_CACHE_DIR = prevCacheDir;
+        fs.rmSync(cacheDir, { recursive: true, force: true });
+    });
+
+    beforeEach(() => {
+        jest.clearAllMocks();
+        itaAnnotations.getSnapshot.mockResolvedValue({
+            byKey: new Map([['movie:238', true], ['tv:1001', true]]),
+            count: 2,
+            trueCount: 2,
+            nullCount: 0,
+            error: null
+        });
+    });
+
+    afterEach(() => {
+        jest.restoreAllMocks();
+    });
+
+    const userConfig = {
+        userId: 'u1',
+        activeProfileId: 'global',
+        profiles: [{ id: 'global', settings: { tmdbApiKey: 'k' } }]
+    };
+
+    test('uncached search path sanitizes each item once with zero per-item statSync', async () => {
+        const rawItems = Array.from({ length: 20 }, (_, i) => ({
+            id: i === 0 ? 'tmdb:238' : `tmdb:${2000 + i}`,
+            type: 'movie',
+            name: `Film ${i}`,
+            poster: `https://image.tmdb.org/t/p/w500/${i}.jpg`
+        }));
+        CatalogRouter.routeCatalogRequest.mockResolvedValue(rawItems);
+
+        const sanitizeSpy = jest.spyOn(StremioFormatter, 'sanitizeCatalogMeta');
+        const statSyncSpy = jest.spyOn(fs, 'statSync');
+
+        const res = await catalogHandler(
+            { id: 'yaca_search_standard', type: 'movie', extra: { search: 'film' } },
+            userConfig,
+            'http://localhost:7860'
+        );
+
+        expect(res.metas).toHaveLength(20);
+        expect(res.metas[0]._itaBadge).toBe(true);
+        expect(res.metas[0].poster).toBe('http://localhost:7860/erdb-poster/tmdb-movie-238-e5611aea_ITA.jpg');
+        expect(sanitizeSpy).toHaveBeenCalledTimes(20);
+        expect(statSyncSpy).not.toHaveBeenCalled();
+    });
+
+    test('cached catalog miss with dubbed items sanitizes each item once with zero per-item statSync', async () => {
+        const rawItems = Array.from({ length: 20 }, (_, i) => ({
+            id: i === 0 ? 'tmdb:238' : `tmdb:${3000 + i}`,
+            type: 'movie',
+            name: `Catalog ${i}`,
+            poster: `https://image.tmdb.org/t/p/w500/${i}.jpg`
+        }));
+        CatalogRouter.routeCatalogRequest.mockResolvedValue(rawItems);
+
+        const sanitizeSpy = jest.spyOn(StremioFormatter, 'sanitizeCatalogMeta');
+        const statSyncSpy = jest.spyOn(fs, 'statSync');
+
+        const res = await catalogHandler(
+            { id: 'preset_top_rated_movies', type: 'movie', extra: { skip: 0 } },
+            userConfig,
+            'http://localhost:7860'
+        );
+
+        expect(res.metas).toHaveLength(20);
+        expect(res.metas[0]._itaBadge).toBe(true);
+        expect(res.metas[0].poster).toBe('http://localhost:7860/erdb-poster/tmdb-movie-238-e5611aea_ITA.jpg');
+        expect(sanitizeSpy).toHaveBeenCalledTimes(20);
+        expect(statSyncSpy).not.toHaveBeenCalled();
+    });
+});
```

### 3. Test
- [tests/catalogSingleSanitizeNoStatStorm.test.js](file:///C:/Users/gabri/APP/YACA/tests/catalogSingleSanitizeNoStatStorm.test.js) (new):
  1. Uncached search (`yaca_search_standard`) with 20 items (1 dubbed with cached `_ITA.jpg` file): asserts `sanitizeCatalogMeta` runs **20 times** (1 per item, not 40), `fs.statSync` runs **0 times**, and the dubbed item receives the static `_ITA.jpg` URL.
  2. Cached catalog miss (`preset_top_rated_movies`) with 20 items (1 dubbed): asserts `sanitizeCatalogMeta` runs **20 times**, `fs.statSync` runs **0 times**, and output poster/badges match.

### 4. Risk
- **Invariant that must NOT change**:
  - Catalog cache (`cache.leggi`) must continue storing **un-badged** formatted metas (without `_itaBadge` baked into `poster`) so the 14-day catalog cache stays decoupled from the 60 s `itaAnnotations` snapshot.
  - Items with `_itaBadge: true` must still receive the exact same static `/erdb-poster/..._ITA.jpg` (when present & non-empty) or on-miss `/erdb-poster/...?badge=ITA` URL, and 0-byte files must still be rejected.
  - Standalone callers of `sanitizeCatalogMeta` (e.g. `src/api/stremio.js` meta endpoint and unit tests) must behave identically.
- **Risk**:
  - `badges.js` calls `StremioFormatter.sanitizeCatalogMeta` and `formatStremioCatalog` calls `module.exports.sanitizeCatalogMeta` so `jest.spyOn(StremioFormatter, 'sanitizeCatalogMeta')` tracks both call sites cleanly without altering runtime behaviour.
  - `preloadPosterCache` performs `Promise.all` of `fs.promises.stat` for up to ~40 unique filenames on the page (`null` and `ITA` variants); if `erdb-cache` is on slow NFS, it runs concurrently instead of blocking the event loop synchronously.
  - On `isAiringStateCatalogId` (`preset_anime_simulcast`), skipping `formatStremioCatalog` in `fetchCatalog` stores unformatted items (including `rawTMDB` if present) for the 20-minute `TTL_SIMULCAST` window so `applyAiringStateBadges` performs the single `sanitizeCatalogMeta` pass.
