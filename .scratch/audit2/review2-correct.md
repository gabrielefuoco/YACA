# Correctness Review — Diff `7e3d23bb..edd9c21e` (Block B Deletions)

**Verdict:** Everything holds. **0 blockers, 0 should-fix, 3 nits.**  
No deleted export, helper, or stub has a live caller (static, dynamic, barrel, or static-guard test), all touched modules parse and load cleanly, and the 14 focused Jest suites pass after `edd9c21e`.

---

## Summary Counts
- **Blocker:** 0
- **Should-fix:** 0
- **Nit:** 3

---

## Verification of Focus Areas

### 1. Deleted Exports, Helpers, Dynamic Access & Static Guards
Exhaustive `rg` across `index.js`, `src/`, `tests/`, `scripts/`, `public/`, `frontend/`, `services/`, `offline_graph_builder/`, `ops/` (excluding `.scratch`, `node_modules`, `.git`):
- **0 live callers** for: `buildRecommendationCacheKey`, `getAllSourceCapabilities`, `registerSourceCapabilities`, `catalogContentParams`, `buildCatalogCacheKey`, `getIncompatibilityReason` (only hit is independent frontend `frontend/src/lib/catalogKind.ts:123`), `validatePreviewResponse`, `getManifestHeroCatalogs`, `getHeroCatalogModes`, `getRegistryHash`, `movieMetaCache`, `seriesMetaCache`, `pushToStremioLibrary`, `scomponiPosterComposto`, `shelfPresentation`, `getShelfBadge` / `formatShelfSeeds` / `quantizeSliderValue` (only hits are independent frontend `frontend/src/lib/shelfPresentation.ts:3,23,65` and `frontend/src/components/shared/CatalogItem.tsx:10,76`), `getMetaDetails` on `src/stremio/meta.js` (only hits are internal `src/stremio/meta.js:399` calling `indice.getMetaDetails` and `src/indice/index.js:183,197,340`), `aiDiscoveryCache` (removed from `src/cache/cacheInstances.js` earlier in `0dd14538`; removing its `.clear()` call in `index.js:222-227` actually prevents a `TypeError` in `POST /api/clear-cache`).
- **Dynamic access:** `rg -n "require\([^)]+\)\["` returned 0 matches; `rg -n "Object\.(keys|values|entries)\([^)]*(stremio|catalog|cache|filters|capabilities|registry|collection|StremioFormatter|meta)"` returned 0 matches over module registries (`Object.entries(report.collections)`, `Object.values(value.catalogs)`, `Object.values(entry.catalogs)`, `Object.keys(catalogMeta.filters)` only).
- **Static-guard tests:** All `fs.readFileSync` guard tests (`tests/cacheModule.test.js`, `tests/clientDomainGuard.test.js`, `tests/proprietaDocumenti.test.js`, `tests/resilienceAuditFixes.test.js`, `tests/retireTmdbScoringData.test.js`) pass.

### 2. Cache Key Equivalence (`src/cache/index.js` & `src/catalog/catalogDefinition.js`)
Note on scope: `buildRecommendationCacheKey` was removed from `src/cache/index.js` (0 callers in `rg`; its 2 tests in `tests/heroCacheKeyNoVersion.test.js` were deleted, while `tests/cacheModule.test.js:100-113,206-216` already tests `cache.deriva({ nome: 'recommendations', ... })`). The three migrated tests (`tests/catalogCacheKey.test.js:21`, `tests/catalogCacheKeys.test.js:23`, `tests/ticket55MondiCacheInvalidation.test.js:17`) migrated from `buildCatalogCacheKey` (removed from `src/catalog/catalogDefinition.js`, `src/catalog/index.js`, `src/stremio/catalogHandler.js`).

- **Removed (`src/catalog/catalogDefinition.js` in `7e3d23bb`):**
  ```js
  function buildCatalogCacheKey(params = {}) {
      const desc = buildCatalogDesc(params);
      const { chiave } = cache.deriva(desc);
      return chiave;
  }
  ```
- **Migrated in all 3 tests:**
  ```js
  const buildCatalogCacheKey = (params = {}) => cache.deriva(buildCatalogDesc(params)).chiave;
  ```
- **Equivalence:** Identical evaluation order and inputs/outputs (`buildCatalogDesc(params)` passed to `cache.deriva(...)`, returning `.chiave`). Confirmed by the frozen SHA-256 assertion in `tests/catalogCacheKeys.test.js:112` (`7eca66a53c7781eb065017a74046c4e1091b8481977c5fa0656462233c2e7cd0`), which passes.
- **Note on `buildRecommendationCacheKey` (`src/cache/index.js` in `7e3d23bb`):**
  ```js
  function buildRecommendationCacheKey({ userId, context, catalogId, kidsMode, typeSelectors }) {
      const { chiave } = deriva({
          nome: 'recommendations',
          dipendenze: {
              varia: {
                  utente: userId,
                  profilo: context,
                  catalogo: catalogId,
                  kids: kidsMode,
                  selettori: typeSelectors
              }
          }
      });
      return chiave;
  }
  ```
  Production (`src/stremio/hybridServing.js:56-69`) already calls `cache.leggi`/`scrivi`/`cancella` directly with `nome: 'recommendations'`.

### 3. `src/indice/filters.js`
- `rg` across `index.js`, `src/`, `tests/`, `scripts/`, `services/` shows **0** calls to `F.allKeywords`, `F.releasedBefore`, `F.releasedBetween`, `F.airedBefore`, `F.franchise`, `F.validBoxOffice`, `F.search`, `F.similarTo`, and **0** `F[...]` dynamic bracket lookups in JS/TS files.
- `rg` shows **0** `{ C, P, N, K }` imports from `filters` and **0** references to `entities.json` anywhere in code/tests/scripts (`src/data/entities.json` still exists on disk).
- `rg -n "\b(fs|path)\b" src/indice/filters.js` returns **0** matches: removing `fs` and `path` is safe.

### 4. `src/ricerca/registry.js`
- Removing `appliesToSearch() { return false; }` and `async search() { return []; }` from `hybridSourceEntry`, `traktSourceEntry`, `watchlistSourceEntry`, `airingStateSourceEntry`, and `aiDiscoverySourceEntry` preserves exact behavior because `defineSourceEntry(spec)` (`src/ricerca/registry.js:53-54`) supplies those exact defaults:
  ```js
  appliesToSearch: spec.appliesToSearch || (() => false),
  search: spec.search || (async () => [])
  ```
- Both `typeof source.appliesToSearch === 'function'` and `typeof source.search === 'function'` remain `true` on all 5 frozen entries; `findSourceForCatalog` (`src/ricerca/registry.js:386-393`) and `findSourcesForSearch` (`src/ricerca/registry.js:402-410`) behave identically (`tests/ricercaDoor.test.js` passes).

### 5. `src/catalog/*` & `src/stremio/*` Parse & Export Checks
- `node -c` across `index.js` and all `src/**/*.js` passed (`SYNTAX_OK`).
- `require()` smoke check across all 15 touched modules succeeded with expected export counts:
  `./src/cache` (8), `./src/catalog` (62), `./src/catalog/capabilities` (9), `./src/catalog/catalogDefinition` (5), `./src/catalog/catalogKind` (4), `./src/catalog/previewContract` (3), `./src/catalog/registry` (14), `./src/clients/tmdb` (9), `./src/indice/filters` (6), `./src/ricerca/registry` (12), `./src/stremio` (29), `./src/stremio/catalogHandler` (6), `./src/stremio/collection` (5), `./src/stremio/formatters/StremioFormatter` (6), `./src/stremio/meta` (6).
- Unused imports removed in `catalogDefinition.js` (`cache`), `registry.js` (`crypto`), `collection.js` (`sanitizeCatalogMeta`), `StremioFormatter.js` (`erdbIdDaNomeFile`), and `tmdb.js` (`MOVIE_META_CACHE_TTL_MS`): `rg` confirms 0 remaining uses in those files.

### 6. Hidden Behavior Changes
- No removed default arguments or short-circuiting guards alter runtime behavior.
- In `src/clients/tmdb.js`, `movieMetaCache` and `seriesMetaCache` were dead `CacheManager` instances; `rg -n "tmdb_movie_meta|tmdb_series_meta"` returns 0 matches (so `src/api/admin.js:51` `CacheManager.instances.find(...)` never targets them).

---

## Findings

### Nit 1 — Stale Header Comments & Orphaned Config Constant
- **Severity:** nit
- **Location:** `src/catalog/index.js:10-11`, `src/catalog/registry.js:7`, `src/config.js:27`
- **Detail:** `src/catalog/index.js:11` still documents `(manifest, ... registry hash)` and `src/catalog/registry.js:7` says `tutte le 10 proiezioni` above 4 bullets after removing `getManifestHeroCatalogs`, `getHeroCatalogModes`, and `getRegistryHash`. In `src/config.js:27`, `MOVIE_META_CACHE_TTL_MS` now has 0 consumers (`rg` returns only `src/config.js:27`) after `movieMetaCache` was removed from `src/clients/tmdb.js`.
- **Minimal fix:** Update the header comments in `src/catalog/index.js` and `src/catalog/registry.js`, and remove `MOVIE_META_CACHE_TTL_MS` in the next cleanup pass if unused.

### Nit 2 — `recommendations` Cache Key Coverage Dropped in `tests/heroCacheKeyNoVersion.test.js`
- **Severity:** nit
- **Location:** `tests/heroCacheKeyNoVersion.test.js` (diff lines 1129-1163), `tests/cacheModule.test.js:206-216`
- **Detail:** Deleting the two `buildRecommendationCacheKey` tests instead of migrating them to `cache.deriva({ nome: 'recommendations', ... })` leaves `tests/cacheModule.test.js` without an assertion that `recommendations` keys separate distinct `catalogo` values (though `src/cache/index.js:134,174` clearly interpolates `${catalogo}`).
- **Minimal fix:** Add one `expect(cache.deriva({ nome: 'recommendations', dipendenze: { varia: { utente: 'u', profilo: 'p', catalogo: 'a' } } }).chiave).not.toBe(...)` assertion to `tests/cacheModule.test.js`.

### Nit 3 — Minor ESLint Unused-Import Warnings on Touched Files
- **Severity:** nit
- **Location:** `tests/catalogTypeAndValidation.test.js:18,22,23,29`, `src/stremio/catalogHandler.js:16,28,34`, `index.js:228`
- **Detail:** `npx eslint` on the 25 existing touched files reports 0 errors and 22 warnings, including unused imports in `tests/catalogTypeAndValidation.test.js` (`HERO_REGISTRY`, `HERO_PREFIXES`, `getHeroPrefixes`, `getSourceCapabilities`) and `src/stremio/catalogHandler.js` (`getPresets`, `applyKidsMode`, `getPresetIds`).
- **Minimal fix:** Prune unused destructured imports in a later lint cleanup.

---

## Commands Executed
- `node -c index.js` + all `src/**/*.js`: exit 0 (`SYNTAX_OK`).
- `npx eslint` on all 25 existing files in `7e3d23bb..edd9c21e`: exit 0 (0 errors, 22 warnings).
- `npx jest tests/cacheModule.test.js tests/catalogCacheKey.test.js tests/catalogCacheKeys.test.js tests/catalogKindAndSelectors.test.js tests/catalogTypeAndValidation.test.js tests/heroCacheKeyNoVersion.test.js tests/posterRottaArchitettura.test.js tests/stremioSync.test.js tests/ticket55MondiCacheInvalidation.test.js tests/ricercaDoor.test.js tests/retireTmdbScoringData.test.js tests/resilienceAuditFixes.test.js tests/proprietaDocumenti.test.js tests/clientDomainGuard.test.js --runInBand`: **14/14 suites passed** (158 passed, 1 skipped in `tests/retireTmdbScoringData.test.js` requiring live `TMDB_API_KEY`).
- `npx jest --runInBand` (full suite) did not finish within the wait window (~90s) and was cancelled rather than blocking.
