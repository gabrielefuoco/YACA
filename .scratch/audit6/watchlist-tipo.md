# Root-Cause & Patch Proposal: `yaca_watchlist_series` — Series Opened as Film / Empty Film Card

## 1. Root Cause (End-to-End Serving Path)

### 1.1 `src/library/reader.js` (`leggiWatchlist`, lines 42–76)
`leggiWatchlist` maps `yaca_watchlist_series` strictly to `query.type = 'series'` based on the stored `UserLibraryItem.type`, without inspecting or typing `itemId`:
```js
// src/library/reader.js:46-47, 67-68
} else if (catalogId === 'yaca_watchlist_series') {
    targetType = 'series';
...
query.type = targetType;
query.itemId = { $ne: null, $exists: true, $not: { $regex: /^(kitsu|hanime|anilist):/ } };
```
Because YACA's own series catalogs emit untyped `tmdb:<id>` (see `src/indice/duckDbProvider.js:339`: `id: \`tmdb:${item.id}\`` and `src/stremio/meta.js:452`: `allineaIdFilm` skips `meta.type !== 'movie'`) and Trakt sync also stores `tmdb:<id>` (`src/library/ingestion/LibrarySyncService.js:629`), `UserLibraryItem` documents with `type: 'series'` frequently carry an untyped `itemId: 'tmdb:<id>'`.

### 1.2 `src/stremio/providers/WatchlistProvider.js` (`tipoStremioDi`, `transformWatchlistItemToMeta`, `getWatchlistCatalog`, `enrichWatchlistItemsWithTmdbMetadata`)
- **`transformWatchlistItemToMeta` (lines 156–161)** emits `item.itemId` verbatim without adding a medium prefix:
  ```js
  // src/stremio/providers/WatchlistProvider.js:156-160
  function transformWatchlistItemToMeta(item) {
      const effectiveId = item.itemId || item._id;
      return {
          id: effectiveId,
          type: tipoStremioDi(item),
  ```
- **`getWatchlistCatalog` standard path (lines 181–195)** maps directly without typing `tmdb:<id>` or resolving ambiguous `anime` items against the dump:
  ```js
  // src/stremio/providers/WatchlistProvider.js:194
  return items.map(transformWatchlistItemToMeta);
  ```
- **`tipoStremioDi` (lines 143–154)** ignores `item.itemId` when `item.tmdbId` is absent, guesses `'series'` if `anime/mapping` lists both `'tv'` and `'movie'` (line 151: `if (serie) return 'series';`), and guesses `'series'` when `anime/mapping` is missing (line 153).
- **`enrichWatchlistItemsWithTmdbMetadata` (`kidsMode`, lines 55, 99, 120)** only reads `item.tmdbId` (ignoring `tmdb:<id>` in `item.itemId`), has a boolean bug on line 120 (`tipo = metadata === inFilm && !inSerie ? 'movie' : 'series';` which stays `'series'` even when `inFilm` won by title match if `inSerie` also exists), and never upgrades `id` from `tmdb:<id>` to `tmdb:tv:<id>`.

### 1.3 `src/stremio/formatters/StremioFormatter.js` (`getErdbId` vs `sanitizeCatalogMeta`)
`StremioFormatter` already upgrades bare `tmdb:<num>` to `tmdb:tv:<num>` / `tmdb:movie:<num>` **only for poster cache keys** inside `getErdbId`:
```js
// src/stremio/formatters/StremioFormatter.js:133-141
// TMDB with prefix: upgrade to typed format (tmdb:tv: or tmdb:movie:)
if (strId.startsWith('tmdb:')) {
    const numericPart = strId.slice('tmdb:'.length);
    if (/^\d+$/.test(numericPart)) {
        const tmdbType = item.type === 'movie' ? 'movie' : 'tv';
        return `tmdb:${tmdbType}:${numericPart}`;
    }
    return strId; // already has type (e.g. tmdb:tv:1399)
}
```
However, **`sanitizeCatalogMeta` (lines 420–422)** leaves `baseItem.id` untyped:
```js
// src/stremio/formatters/StremioFormatter.js:420-422
const baseItem = {
    id: item.id,
    type: item.type,
```
And `allineaIdFilm` (`src/stremio/meta.js:452`) explicitly skips non-movies (`if (!meta || meta.type !== 'movie' || !meta._imdbId) continue;`).

**Why this reproduces the exact Stremio symptoms:**
1. TMDB `movies` and `tv` are separate numeric namespaces with **5,972** colliding IDs in `.cache/tmdb/catalog.duckdb` (e.g. `46296` is *Spartacus* in `tv` and *Simon & Malou* in `movies`; `1396` is *Breaking Bad* in `tv` and *Lo specchio* in `movies`).
2. In Stremio's TMDB-addon ecosystem (and as documented in `src/catalog/contentId.js:27-28` and `src/stremio/manifest.js:37-39`), bare `tmdb:<id>` without `:tv:` defaults to / collides with `movie`.
3. When `yaca_watchlist_series` serves `{ id: 'tmdb:46296', type: 'series' }` or `{ id: 'tmdb:202555', type: 'series' }`, Stremio resolves the bare `tmdb:<id>` as a film: for colliding IDs (`46296`) it opens the film, and for `tv`-only IDs (`202555`) a movie meta lookup returns empty → an **empty film card** in the series tab.

### 1.4 `src/stremio/meta.js` (`metaHandler`) & `src/api/stremio.js` (meta route, `isMetaDubbed`)
Once `WatchlistProvider` emits typed `tmdb:tv:<id>`, Stremio requests `GET /:userHandle/meta/series/tmdb:tv:<id>.json` (`manifest.js:289` declares `idPrefixes: ['tt', 'tmdb:', 'kitsu:']`).
- **Currently broken in `src/stremio/meta.js:373-374`**:
  ```js
  // src/stremio/meta.js:373-374
  if (id.startsWith('tmdb:')) {
      tmdbId = id.replace('tmdb:', '');
  ```
  For `tmdb:tv:202555`, `tmdbId` becomes `'tv:202555'`, causing `indice.getById('tv:202555', 'series')` (`Number('tv:202555')` → `NaN`) and `getTmdbMetaDetails` (`!/^\d+$/.test('tv:202555')`) to return `null`.
- In `src/api/stremio.js:229`, `isMetaDubbed(response.meta, type)` (`src/stremio/meta.js:311-327`) calls `extractAnimeTmdbId(meta)` (`src/anime/identita.js:198-202`), which already handles `tmdb:tv:<id>` and `tmdb:movie:<id>` via `parts[2]`.
- Note also on `tt...` cross-table collisions: `src/stremio/meta.js:375-377` calls `translateImdbToTmdb(id, tmdbApiKey)` (`src/clients/idMapping.js:21-29` → `src/indice/duckDbStore.js:870-885`), which unions `movies` and `tv` without filtering by `type` (72 `imdb_id`s appear in both `movies` and `tv`; `tv` overwrites `movies` in `resolveImdbIds`).

---

## 2. Local Dump Evidence (`.cache/tmdb/catalog.duckdb`)

Queries executed read-only via `node` + `duckdb` against `.cache/tmdb/catalog.duckdb`:

```
1) Totals & overlaps:
[
  {
    movies_cnt: 97847n,
    tv_cnt: 19649n,
    shared_tmdb_ids: 5972n,
    shared_imdb_ids: 72n
  }
]

2) Concrete watchlist series IDs (tv vs movies):
[
  { tbl: 'movies', id: 1396n, name: 'Lo specchio', imdb_id: 'tt0072443' },
  { tbl: 'tv', id: 1396n, name: 'Breaking Bad', imdb_id: 'tt0903747' },
  { tbl: 'movies', id: 42729n, name: 'Sherlock Holmes: Notti di terrore', imdb_id: 'tt0059764' },
  { tbl: 'tv', id: 42729n, name: 'The Twelve Kingdoms', imdb_id: 'tt0327386' },
  { tbl: 'movies', id: 46296n, name: 'Simon & Malou', imdb_id: 'tt1314241' },
  { tbl: 'tv', id: 46296n, name: 'Spartacus', imdb_id: 'tt1442449' },
  { tbl: 'tv', id: 202555n, name: 'Daredevil: Rinascita', imdb_id: 'tt18923754' }
]

3) IMDb lookup for Spartacus (tt1442449) & Daredevil: Rinascita (tt18923754):
[
  { tbl: 'tv', id: 46296n, name: 'Spartacus', imdb_id: 'tt1442449' },
  { tbl: 'tv', id: 202555n, name: 'Daredevil: Rinascita', imdb_id: 'tt18923754' }
]

4) Movies rows carrying an imdb_id that also belongs to a series in tv:
[
  {
    movie_id: 412477n,
    movie_title: '爆走兄弟レッツ&ゴー!! WGP 暴走ミニ四駆大追跡',
    imdb_id: 'tt1204829',
    tv_id: 81157n,
    tv_name: "Let's & Go - Sulle ali di un turbo",
    number_of_seasons: 3n
  },
  {
    movie_id: 22140n,
    movie_title: 'Riget II',
    imdb_id: 'tt0108906',
    tv_id: 4267n,
    tv_name: 'The Kingdom - Il regno',
    number_of_seasons: 3n
  },
  {
    movie_id: 64353n,
    movie_title: 'The Hitch Hikers Guide to the Galaxy',
    imdb_id: 'tt0081874',
    tv_id: 2048n,
    tv_name: "The Hitchhiker's Guide to the Galaxy",
    number_of_seasons: 1n
  },
  {
    movie_id: 925380n,
    movie_title: 'The Chronicles of Narnia: The Lion, the Witch & the Wardrobe',
    imdb_id: 'tt0094500',
    tv_id: 13793n,
    tv_name: 'Le cronache di Narnia',
    number_of_seasons: 3n
  },
  {
    movie_id: 36560n,
    movie_title: 'Golden Years',
    imdb_id: 'tt0101206',
    tv_id: 24404n,
    tv_name: 'Golden Years',
    number_of_seasons: 1n
  }
]
```

Key facts established by the dump:
- **46296** (*Spartacus*, `tt1442449` in `tv`) collides in `movies` with *Simon & Malou* (`tt1314241`).
- **202555** (*Daredevil: Rinascita*, `tt18923754`) exists **only** in `tv` (absent from `movies`).
- **1396** (*Breaking Bad*, `tt0903747`) and **42729** (*The Twelve Kingdoms*, `tt0327386`) both collide in `movies`.
- **72** `imdb_id`s appear in both `movies` and `tv` (e.g. `tt0108906`, `tt0081874`, `tt0094500`, `tt0101206`, `tt1204829`).

---

## 3. Minimal Correct Fix & Constraints Check

- **(a) Never filter/hide library items**: `WatchlistProvider` does not drop any item; `yaca_watchlist_series` keeps `type: 'series'` so `catalogHandler.js:194-204` never discards items from the page.
- **(b) Evidence-based medium resolution (no guessing)**:
  - For `series` items (`yaca_watchlist_series` or resolved `anime`), untyped `tmdb:<id>` / numeric `<id>` is upgraded to `tmdb:tv:<id>` (`typedWatchlistMetaId`).
  - For `anime` items (`yaca_watchlist_anime`), medium is decided in order by: explicit `tmdb:tv:`/`tmdb:movie:` prefix → `anime/mapping` (using TMDB id extracted from `item.tmdbId` or `item.itemId`) → DuckDB `movies`/`tv` lookup with title disambiguation (`resolveByTitleOrTable`, also fixing the `enrichWatchlistItemsWithTmdbMetadata` line 120 bug) → prudent fallback `'series'` only when neither mapping nor dump has an entry.
  - `yaca_watchlist_movies` keeps `tmdb:<id>` untouched when `item.type === 'movie'` (preserving `tests/feedProtocolAndCatalogs.test.js:166`, and bare `tmdb:<id>` already resolves as movie).
  - `src/stremio/meta.js` (`metaHandler`) parses `tmdb:tv:<id>` and `tmdb:movie:<id>` cleanly and rejects mismatched `idMedium` vs `type` (`{ meta: null }`).
- **(c) Same page, same order**: `items.map(...)` preserves exact order and pagination (`skip` / `limit`).

---

## 4. Patch (Unified Diff — `git apply --check` Verified Passing)

```diff
diff --git a/src/stremio/providers/WatchlistProvider.js b/src/stremio/providers/WatchlistProvider.js
index 3a3f2bd0..8d051e35 100644
--- a/src/stremio/providers/WatchlistProvider.js
+++ b/src/stremio/providers/WatchlistProvider.js
@@ -41,6 +41,83 @@ function positiveTmdbId(value) {
     return Number.isSafeInteger(id) && id > 0 ? id : null;
 }
 
+function extractTmdbNumericId(item) {
+    const fromField = positiveTmdbId(item?.tmdbId);
+    if (fromField) return fromField;
+    const rawId = String(item?.itemId || item?._id || '').trim();
+    const match = rawId.match(/^tmdb:(?:(?:movie|tv|series):)?(\d+)$/i) || rawId.match(/^(\d+)$/);
+    return match ? positiveTmdbId(match[1]) : null;
+}
+
+function typedWatchlistMetaId(item, stremioType) {
+    const rawId = String(item?.itemId || item?._id || '').trim();
+    if (!rawId) return rawId;
+    if (/^tmdb:(?:tv|movie|series):\d+$/i.test(rawId)) {
+        return rawId.replace(/^tmdb:series:/i, 'tmdb:tv:');
+    }
+    const bareTmdb = rawId.match(/^tmdb:(\d+)$/i) || rawId.match(/^(\d+)$/);
+    if (!bareTmdb) return rawId;
+    if (stremioType === 'series') return `tmdb:tv:${bareTmdb[1]}`;
+    if (stremioType === 'movie' && item?.type === 'anime') return `tmdb:movie:${bareTmdb[1]}`;
+    return rawId;
+}
+
+function lookupAnimeMappingType(tmdbId) {
+    if (!tmdbId) return null;
+    try {
+        const store = require('../../anime/mapping');
+        const serie = store.statoAnime(tmdbId, 'tv') === 'si';
+        const film = store.statoAnime(tmdbId, 'movie') === 'si';
+        if (serie && !film) return 'series';
+        if (film && !serie) return 'movie';
+    } catch (_e) { /* mappatura assente */ }
+    return null;
+}
+
+function resolveByTitleOrTable(item, inFilm, inSerie) {
+    const nome = String(item?.name || '').trim().toLowerCase();
+    const combacia = (m) => Boolean(m && nome && String(m.name || m.title || '').trim().toLowerCase() === nome);
+    if (inSerie && inFilm) return combacia(inFilm) && !combacia(inSerie) ? 'movie' : 'series';
+    if (inFilm && !inSerie) return 'movie';
+    if (inSerie && !inFilm) return 'series';
+    return null;
+}
+
+async function resolveAnimeItemsFromDump(items) {
+    const unresolvedIds = new Set();
+    for (const item of items) {
+        if (!item || item.type !== 'anime') continue;
+        const rawId = String(item.itemId || item._id || '').trim();
+        if (rawId.startsWith('tmdb:tv:') || rawId.startsWith('tmdb:movie:')) continue;
+        const tmdbId = extractTmdbNumericId(item);
+        if (tmdbId && !lookupAnimeMappingType(tmdbId)) unresolvedIds.add(tmdbId);
+    }
+    if (unresolvedIds.size === 0) return items;
+
+    const idList = Array.from(unresolvedIds).join(',');
+    let movieRows = [];
+    let tvRows = [];
+    try {
+        [movieRows, tvRows] = await Promise.all([
+            queryRaw(`SELECT id, title AS name FROM movies WHERE id IN (${idList})`),
+            queryRaw(`SELECT id, name FROM tv WHERE id IN (${idList})`)
+        ]);
+    } catch (_err) {
+        return items;
+    }
+
+    const movieById = new Map((movieRows || []).map(r => [positiveTmdbId(r.id), r]).filter(([id]) => id));
+    const tvById = new Map((tvRows || []).map(r => [positiveTmdbId(r.id), r]).filter(([id]) => id));
+
+    return items.map(item => {
+        if (!item || item.type !== 'anime') return item;
+        const tmdbId = extractTmdbNumericId(item);
+        if (!tmdbId) return item;
+        const dumpType = resolveByTitleOrTable(item, movieById.get(tmdbId), tvById.get(tmdbId));
+        return dumpType ? { ...item, _resolvedDumpType: dumpType } : item;
+    });
+}
+
 /**
  * Adds the genre/keyword safety metadata kept in the local TMDB dump.
  * The library document only stores the TMDB id, so kidsMode cannot make a safe
@@ -52,7 +129,7 @@ async function enrichWatchlistItemsWithTmdbMetadata(items) {
     const tvIds = new Set();
 
     for (const item of items) {
-        const tmdbId = positiveTmdbId(item.tmdbId);
+        const tmdbId = extractTmdbNumericId(item);
         if (!tmdbId) continue;
         if (item.type === 'movie') movieIds.add(tmdbId);
         else if (item.type === 'series') tvIds.add(tmdbId);
@@ -96,7 +173,7 @@ async function enrichWatchlistItemsWithTmdbMetadata(items) {
     metadataByTable.set('tv', indexRows(tvRows, 'tv'));
 
     return items.map(item => {
-        const tmdbId = positiveTmdbId(item.tmdbId);
+        const tmdbId = extractTmdbNumericId(item);
         if (!tmdbId) return item;
 
         const inFilm = metadataByTable.get('movies').get(tmdbId);
@@ -113,17 +190,16 @@ async function enrichWatchlistItemsWithTmdbMetadata(items) {
         } else if (item.type === 'series') {
             metadata = inSerie;
         } else {
-            const nome = String(item.name || '').trim().toLowerCase();
-            const combacia = (m) => Boolean(m && nome && String(m.name || '').trim().toLowerCase() === nome);
-            if (inSerie && inFilm) metadata = combacia(inFilm) && !combacia(inSerie) ? inFilm : inSerie;
-            else metadata = inSerie || inFilm;
-            tipo = metadata === inFilm && !inSerie ? 'movie' : 'series';
+            tipo = lookupAnimeMappingType(tmdbId) || resolveByTitleOrTable(item, inFilm, inSerie) || 'series';
+            metadata = tipo === 'movie' ? inFilm : inSerie;
         }
         if (tipo !== 'movie' && tipo !== 'series') tipo = 'series';
-        if (!metadata) return { ...item, type: tipo };
+        const typedId = typedWatchlistMetaId(item, tipo);
+        if (!metadata) return { ...item, id: typedId, type: tipo };
 
         return {
             ...item,
+            id: typedId,
             type: tipo,
             genres: metadata.genres,
             genre_ids: metadata.genre_ids,
@@ -142,22 +218,23 @@ async function enrichWatchlistItemsWithTmdbMetadata(items) {
  */
 function tipoStremioDi(item) {
     if (!item || item.type !== 'anime') return item?.type;
-    try {
-        const store = require('../../anime/mapping');
-        const serie = store.statoAnime(item.tmdbId, 'tv') === 'si';
-        const film = store.statoAnime(item.tmdbId, 'movie') === 'si';
-        if (serie && !film) return 'series';
-        if (film && !serie) return 'movie';
-        if (serie) return 'series';
-    } catch (_e) { /* mappatura assente: si ricade sulla scelta prudente */ }
+    const rawId = String(item.itemId || item._id || '').trim();
+    if (rawId.startsWith('tmdb:tv:')) return 'series';
+    if (rawId.startsWith('tmdb:movie:')) return 'movie';
+    const tmdbId = extractTmdbNumericId(item);
+    const mappedType = lookupAnimeMappingType(tmdbId);
+    if (mappedType) return mappedType;
+    if (item._resolvedDumpType === 'movie' || item._resolvedDumpType === 'series') {
+        return item._resolvedDumpType;
+    }
     return 'series';   // un anime senza informazione: la grande maggioranza sono serie
 }
 
 function transformWatchlistItemToMeta(item) {
-    const effectiveId = item.itemId || item._id;
+    const resolvedType = tipoStremioDi(item);
     return {
-        id: effectiveId,
-        type: tipoStremioDi(item),
+        id: item.id || typedWatchlistMetaId(item, resolvedType),
+        type: resolvedType,
         name: item.name || 'Unknown',
         poster: normalizeLegacyPosterHost(item.poster, process.env.HOST_URL),
         posterShape: item.posterShape || 'poster',
@@ -191,7 +268,8 @@ async function getWatchlistCatalog(id, type, skip, userConfig, activeProfileSett
             return [];
         }
 
-        return items.map(transformWatchlistItemToMeta);
+        const resolvedItems = await resolveAnimeItemsFromDump(items);
+        return resolvedItems.map(transformWatchlistItemToMeta);
     }
 
     // Modalità Bambini: i filtri agiscono PRIMA del taglio.
diff --git a/src/stremio/meta.js b/src/stremio/meta.js
index a4ccd793..fae5365a 100644
--- a/src/stremio/meta.js
+++ b/src/stremio/meta.js
@@ -371,7 +371,16 @@ async function metaHandler(args, userConfig) {
         // Fetch metadata via TMDB
         if (id.startsWith('tmdb:') || id.startsWith('tt') || id.startsWith('kitsu:')) {
             if (id.startsWith('tmdb:')) {
-                tmdbId = id.replace('tmdb:', '');
+                const typedMatch = id.match(/^tmdb:(?:(movie|tv|series):)?(\d+)$/i);
+                if (typedMatch) {
+                    const idMedium = typedMatch[1] ? typedMatch[1].toLowerCase() : null;
+                    if (idMedium && ((type === 'movie' && idMedium !== 'movie') || (type === 'series' && idMedium === 'movie'))) {
+                        return { meta: null };
+                    }
+                    tmdbId = typedMatch[2];
+                } else {
+                    tmdbId = id.replace('tmdb:', '');
+                }
             } else if (id.startsWith('tt')) {
                 const tmdbIdResult = await translateImdbToTmdb(id, tmdbApiKey);
                 tmdbId = tmdbIdResult?.id;
```

---

## 5. Jest Test (`tests/watchlistTipoAndTypedId.test.js`)

Verified failing against unpatched source (`Expected: "tmdb:tv:202555"`, `Received: "tmdb:202555"` and `metaHandler` returning `null` for `tmdb:tv:202555`):

```js
jest.mock('../src/library/models/UserLibraryItem', () => ({
    find: jest.fn()
}));

jest.mock('../src/library/ingestion/LibrarySyncService', () => ({
    syncLibraryForUser: jest.fn()
}));

const mockAnimeMappingStore = {
    statoAnime: jest.fn(() => null),
    resolveKitsu: jest.fn(() => null),
    resolveKitsuMovie: jest.fn(() => null),
    resolveTmdbFromKitsu: jest.fn(() => null),
    isAnimeTmdbId: jest.fn(() => false)
};

jest.mock('../src/anime/mapping', () => mockAnimeMappingStore);
jest.mock('../src/anime', () => ({
    ...jest.requireActual('../src/anime'),
    animeMappingStore: mockAnimeMappingStore,
    mappingStore: mockAnimeMappingStore
}));

jest.mock('../src/cache', () => ({
    leggi: jest.fn(async () => ({ status: 'miss', value: undefined })),
    scrivi: jest.fn(async () => {})
}));

jest.mock('../src/clients/tmdb', () => ({
    getTmdbMetaDetails: jest.fn(async () => null),
    createTmdbClient: jest.fn(() => ({})),
    resolveImdbId: jest.fn(async () => null),
    fetchTmdbEpisodes: jest.fn(async () => [])
}));

jest.mock('../src/indice/duckDbProvider', () => ({
    getDuckDbMetaDetails: jest.fn()
}));

const UserLibraryItem = require('../src/library/models/UserLibraryItem');
const duckDbStore = require('../src/indice/duckDbStore');
const { getDuckDbMetaDetails } = require('../src/indice/duckDbProvider');
const { getWatchlistCatalog } = require('../src/stremio/providers/WatchlistProvider');
const { metaHandler } = require('../src/stremio/meta');

function mockLibraryItems(items) {
    UserLibraryItem.find.mockReturnValue({
        sort: jest.fn().mockReturnValue({
            skip: jest.fn().mockReturnValue({
                limit: jest.fn().mockReturnValue({
                    lean: jest.fn().mockResolvedValue(items)
                })
            })
        })
    });
}

describe('Watchlist series: tipo e id tipizzato coerenti con il medium', () => {
    afterEach(() => {
        jest.restoreAllMocks();
        jest.clearAllMocks();
    });

    test('item watchlist con id presente solo in tv viene servito con type series e id tipizzato tmdb:tv:<id>', async () => {
        mockLibraryItems([
            { itemId: 'tmdb:202555', type: 'series', name: 'Daredevil: Rinascita', year: '2025' },
            { itemId: 'tmdb:46296', type: 'series', name: 'Spartacus', year: '2010' },
            { itemId: 'tt1442449', type: 'series', name: 'Spartacus', year: '2010' }
        ]);

        jest.spyOn(duckDbStore, 'query').mockImplementation(async (sql) => {
            if (sql.includes('FROM tv')) {
                return [
                    { id: 202555n, name: 'Daredevil: Rinascita', imdb_id: 'tt18923754' },
                    { id: 46296n, name: 'Spartacus', imdb_id: 'tt1442449' }
                ];
            }
            if (sql.includes('FROM movies')) {
                return [
                    { id: 46296n, title: 'Simon & Malou', name: 'Simon & Malou', imdb_id: 'tt1314241' }
                ];
            }
            return [];
        });

        const metas = await getWatchlistCatalog(
            'yaca_watchlist_series',
            'series',
            0,
            { addonUuid: 'uuid-test' },
            {}
        );

        expect(metas).toHaveLength(3);
        expect(metas[0].type).toBe('series');
        expect(metas[0].id).toBe('tmdb:tv:202555');
        expect(metas[1].type).toBe('series');
        expect(metas[1].id).toBe('tmdb:tv:46296');
        expect(metas[2].type).toBe('series');
        expect(metas[2].id).toBe('tt1442449');
    });

    test('metaHandler risolve tmdb:tv:<id> come serie e rifiuta tmdb:movie:<id> richiesto come series', async () => {
        getDuckDbMetaDetails.mockImplementation(async (tmdbId, mediaType) => {
            if (tmdbId === '202555' && mediaType === 'series') {
                return { id: 'tmdb:202555', type: 'series', name: 'Daredevil: Rinascita' };
            }
            return null;
        });

        const userConfig = { apiKeys: { tmdb: 'fake-key' } };
        const ok = await metaHandler({ type: 'series', id: 'tmdb:tv:202555' }, userConfig);
        expect(ok.meta).not.toBeNull();
        expect(ok.meta.type).toBe('series');
        expect(ok.meta.id).toBe('tmdb:tv:202555');

        const mismatched = await metaHandler({ type: 'series', id: 'tmdb:movie:550' }, userConfig);
        expect(mismatched.meta).toBeNull();
    });
});
```

---

## 6. Risk Assessment (Impact on Other Watchlist Items)

- **`yaca_watchlist_series` items with bare `tmdb:<id>`**: their served `id` changes from `tmdb:<id>` to `tmdb:tv:<id>`. In Stremio, YACA's `manifest.json` (`idPrefixes: ['tt', 'tmdb:', 'kitsu:']`) continues to match `tmdb:tv:<id>` and `metaHandler` handles it cleanly, while third-party TMDB movie addons stop hijacking bare `tmdb:<id>` as a film. Watch-history/library matching inside Stremio will treat `tmdb:tv:<id>` as a distinct meta ID from the old untyped `tmdb:<id>` card (expected, since the untyped ID was colliding with `movie`).
- **`yaca_watchlist_series` items with `tt...` IMDb IDs**: unchanged (`tt1442449` stays `tt1442449`). Note: if a `UserLibraryItem` was synced from Stremio with `type: 'series'` and an IMDb ID that actually belongs only to a movie (e.g. a corrupted/misclassified library entry), keeping `type: 'series'` preserves the item in the page (per Ticket 14 / `catalogHandler` filter) without rewriting `tt...`.
- **`yaca_watchlist_movies`**: completely unchanged for `type: 'movie'` (`tmdb:501` remains `tmdb:501`, preserving `tests/feedProtocolAndCatalogs.test.js`).
- **`yaca_watchlist_anime`**: unmapped anime with `tmdb:<id>` now consult `movies`/`tv` in DuckDB (when `anime/mapping` doesn't uniquely resolve them) and emit `tmdb:tv:<id>` or `tmdb:movie:<id>`; `kitsu:` IDs remain `kitsu:...`.
- **Caching**: `catalogHandler` caches watchlist pages for `TTL_WATCHLIST` (2 minutes, `src/stremio/catalogHandler.js:298`); existing cached pages expire within 2 minutes or upon `BADGE_CATALOG_VERSION` bump.
