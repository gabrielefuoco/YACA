# Code Review (Standards): `git diff 7e3d23bb..edd9c21e`

**Scope**: `7e3d23bb..edd9c21e` (1 commit `edd9c21e`, 26 files changed, +25 / -814 lines).
**Verification executed**:
- `npx jest tests/catalogCacheKey.test.js tests/catalogCacheKeys.test.js tests/catalogKindAndSelectors.test.js tests/catalogTypeAndValidation.test.js tests/heroCacheKeyNoVersion.test.js tests/posterRottaArchitettura.test.js tests/stremioSync.test.js tests/ticket55MondiCacheInvalidation.test.js tests/cacheModule.test.js --no-coverage` -> 9 suites, 109 tests passed.
- `rg` across `docs/`, `src/`, `tests/`, `scripts/`, `services/`, `public/`, `frontend/`, `ops/`, and `.scratch/` specs for all deleted symbols/files (`shelfPresentation`, `buildCatalogCacheKey`, `pushToStremioLibrary`, `scomponiPosterComposto`, `getIncompatibilityReason`, `validatePreviewResponse`, `getMetaDetails`, `getAllSourceCapabilities`, `entities.json`, `movieMetaCache`, `seriesMetaCache`, `aiDiscoveryCache`, `buildRecommendationCacheKey`, `C, P, N, K`, `getManifestHeroCatalogs`, `getHeroCatalogModes`, `getRegistryHash`, `catalogContentParams`, `registerSourceCapabilities`, `appliesToSearch`, and deleted `F.*` helpers).

**Summary**: **0 blockers**, **8 should-fix**, **7 nits** (15 findings total).

---

## Should-Fix

### 1. [should-fix] Dangling & lying documentation for `entities.json` and `filters.js`
- **Location**: `docs/PRESETS.md:68,71` and `docs/DUCKDB_ARCHITECTURE.md:69`
- **Standard violated**: Deletions must not leave docs lying / dangling references (`docs/INDEX.md` "il doc descrive il codice com'è adesso").
- **Details**: `docs/PRESETS.md:71` states "`src/data/entities.json` c'è ancora e `filters.js` lo carica all'avvio (`companies`, `people.directors/actors`, `networks`, `keywords`)". `src/indice/filters.js` no longer reads `entities.json` nor exports `C, P, N, K`. `docs/DUCKDB_ARCHITECTURE.md:69` also claims runtime crew/cast/keyword ID resolution lives in `src/indice/filters.js` (it only emits SQL fragments; runtime resolution is in `src/indice/people.js` and `src/indice/HierarchicalGraph.js`).
- **Concrete fix**: Update `docs/PRESETS.md:60-74` to state `entities.json` and `C/P/N/K` were removed from `src/indice/filters.js`; update `docs/DUCKDB_ARCHITECTURE.md:69` to reference `src/indice/people.js` and `src/indice/HierarchicalGraph.js`.

### 2. [should-fix] Dangling documentation for deleted `buildCatalogCacheKey`
- **Location**: `docs/PRESETS_DATE.md:200,214` (and `:190` referencing `src/handlers/catalogHandler.js`)
- **Standard violated**: Deletions must not leave dangling references or docs lying.
- **Details**: `docs/PRESETS_DATE.md:200,214` quotes `function buildCatalogCacheKey({ ... })` and `const requestCacheKey = buildCatalogCacheKey({ ..., catalogMeta, ... })`, which was removed from `src/catalog/catalogDefinition.js`, `src/catalog/index.js`, and `src/stremio/catalogHandler.js`.
- **Concrete fix**: Update `docs/PRESETS_DATE.md:190-215` to document `buildCatalogDesc(...)` in `src/catalog/catalogDefinition.js` passed by `src/stremio/catalogHandler.js` to `cache.leggi(catalogDesc, fetchCatalog)` (which calls `cache.deriva`).

### 3. [should-fix] Dangling documentation for deleted backend `getIncompatibilityReason`
- **Location**: `docs/CATALOG_LOGIC.md:67`
- **Standard violated**: Deletions must not leave dangling references or docs lying.
- **Details**: `docs/CATALOG_LOGIC.md:67` claims [catalogKind.js](../src/catalog/catalogKind.js) exposes `getIncompatibilityReason` so manifest, backend, and dashboard cannot diverge. `getIncompatibilityReason` was deleted from `src/catalog/catalogKind.js` and `src/catalog/index.js`; only the independent TS copy in `frontend/src/lib/catalogKind.ts:123` remains.
- **Concrete fix**: Update `docs/CATALOG_LOGIC.md:67` to state that `catalogKind.js` computes `kind` and conformance (`isCatalogConformant`), while `getIncompatibilityReason` lives only in `frontend/src/lib/catalogKind.ts` for dashboard UI labels.

### 4. [should-fix] Deleting `tests/shelfPresentation.test.js` left live `formatShelfSeeds` (and `shelfPresentation.ts`) 100% untested
- **Location**: `tests/shelfPresentation.test.js` (deleted) vs `frontend/src/lib/shelfPresentation.ts:3-108` and `frontend/src/components/shared/CatalogItem.tsx:76`
- **Standard violated**: Tests mirror behaviour (no remaining production behaviour left without regression coverage).
- **Details**: `src/stremio/shelfPresentation.js` was deleted, but `frontend/src/lib/shelfPresentation.ts` is an active TypeScript mirror whose `formatShelfSeeds()` is called at runtime by `CatalogItem.tsx:76`. `frontend/package.json` has no Jest/Vitest runner or tests, so deleting `tests/shelfPresentation.test.js` leaves `formatShelfSeeds` (preserving `semi_membri` order, enriching/rounding `plays` and `eta_giorni` from `semi_rappresentativi`, fallback when `semi_membri` is empty, `{}` -> `[]`), plus `getShelfBadge` and `quantizeSliderValue` in `shelfPresentation.ts`, completely untested.
- **Concrete fix**: Add a unit test suite in `frontend/` (or verify `frontend/src/lib/shelfPresentation.ts` via a lightweight test target) covering at least `formatShelfSeeds`'s ordering, `plays`/`eta_giorni` enrichment, and empty-shelf behavior (and clean up unused `getShelfBadge`/`quantizeSliderValue` if not planned for use).

### 5. [should-fix] `tests/heroCacheKeyNoVersion.test.js`: deleted `buildRecommendationCacheKey` tests instead of migrating to `cache.deriva`
- **Location**: `tests/heroCacheKeyNoVersion.test.js` (deleted lines 38-55, 79-89 in `7e3d23bb`) vs `src/cache/index.js:129-176` and `src/stremio/hybridServing.js:56-69`
- **Standard violated**: Tests mirror behaviour (active `case 'recommendations'` in `src/cache/index.js` lost its catalog-separation regression test).
- **Details**: Unlike the three `buildCatalogCacheKey` suites (which were migrated to `cache.deriva(buildCatalogDesc(...)).chiave`), `tests/heroCacheKeyNoVersion.test.js` simply deleted both `buildRecommendationCacheKey` tests. `src/cache/index.js:129-176` (`case 'recommendations'`) is still actively used by `src/stremio/hybridServing.js:56-69`. Checking `tests/cacheModule.test.js:99-113,206-216`, it only tests determinism and the `u_p_cat_v14_` shape/TTL — **no test now verifies** that `cache.deriva({ nome: 'recommendations', ... })` separates distinct `catalogo` values, separates `media` (`movie` vs `series`), bumps on `versione`/`artefatto`/`ricetta`, or varies on `kids`/`selettori`/`slider`/`shelves`.
- **Concrete fix**: Migrate the deleted assertions (plus `media` and `versione`/`artefatto`/`ricetta` variation checks) into `tests/cacheModule.test.js` (or `tests/heroCacheKeyNoVersion.test.js`) calling `cache.deriva({ nome: 'recommendations', ... })`.

### 6. [should-fix] Lying contract docblocks in `src/catalog/registry.js` and `src/catalog/index.js`
- **Location**: `src/catalog/registry.js:7` and `src/catalog/index.js:10-11,94`
- **Standard violated**: Comments in touched files must not lie about removed code.
- **Details**: `src/catalog/registry.js:7` claims "tutte le 10 proiezioni del prodotto discendono da queste definizioni:" above a list reduced to 4 bullets after deleting `getManifestHeroCatalogs`, `getHeroCatalogModes`, and `getRegistryHash`. `src/catalog/index.js:11` still lists `manifest` and `registry hash` under `3. Le DERIVAZIONI (...)` (and lines `10` and `94` still say `12 righe hero` instead of `20` / `10 famiglie`).
- **Concrete fix**: Update `src/catalog/registry.js:7` to reflect the 4 remaining projections, and update `src/catalog/index.js:10-11,94` to remove `manifest` / `registry hash` and correct `12 righe hero` to `20 righe hero (10 famiglie)`.

### 7. [should-fix] Dead config constant `MOVIE_META_CACHE_TTL_MS` left in `src/config.js`
- **Location**: `src/config.js:27` (after deletion in `src/clients/tmdb.js:7,89`)
- **Standard violated**: Clean deletions / no dead code left behind after removing its sole consumer.
- **Details**: Deleting `movieMetaCache` from `src/clients/tmdb.js` removed the only consumer of `MOVIE_META_CACHE_TTL_MS` across `src/` and `tests/` (`rg` shows `src/config.js:27` is now the sole remaining occurrence).
- **Concrete fix**: Remove `MOVIE_META_CACHE_TTL_MS` from `src/config.js:27`.

### 8. [should-fix] Orphaned `src/data/entities.json` asset left on disk with 0 readers
- **Location**: `src/data/entities.json` (after deletion in `src/indice/filters.js:498-509`)
- **Standard violated**: Deletions must not leave unreferenced dead files behind.
- **Details**: After removing the `fs.readFileSync` boot load and `C, P, N, K` exports in `src/indice/filters.js`, `src/data/entities.json` (5,769 bytes) has 0 references in `src/`, `scripts/`, `services/`, `frontend/`, or `tests/`.
- **Concrete fix**: Remove `src/data/entities.json` (it remains recoverable in git history if ever needed offline).

---

## Nits

### 9. [nit] Shifted line citations in `docs/` caused by deletions in `registry.js`, `filters.js`, `catalogKind.js`, `StremioFormatter.js`
- **Location**: `docs/RECOMMENDATION_GRAPH.md:173,218`, `docs/ALGORITHMS.md:142,246,269`, `docs/KITSU_MAPPING.md:89`, `docs/PRESETS_DATE.md:113`
- **Standard violated**: `docs/INDEX.md` ("Verifica a mano delle citazioni ... `file:riga`").
- **Details**: Line deletions shifted referenced targets: `getHeroPoolSpec` in `src/catalog/registry.js` moved from `:303` to `:399`; `F.animeOf` moved from `filters.js#L110` to `:148`; `S.BAYESIAN`/`S.QUALITY` moved from `:127,:131,:144,:146` to `:165,:169,:182,:184`; `F.permissiveFloor` moved from `:68-77` to `:106-115`; `isCatalogConformant` moved from `catalogKind.js#L187-L239` to `:163-202` (file now ends at 209); `_kitsuPart` moved from `StremioFormatter.js:262` to `:317`.
- **Concrete fix**: Update those `file:line` references in the four doc files.

### 10. [nit] Stale comments in `tests/catalogTypeAndValidation.test.js`, `src/catalog/catalogDefinition.js`, and `src/ricerca/registry.js`
- **Location**: `tests/catalogTypeAndValidation.test.js:8`, `src/catalog/catalogDefinition.js:4`, `src/ricerca/registry.js:11-12`
- **Standard violated**: Comments describing removed code.
- **Details**: `tests/catalogTypeAndValidation.test.js:8` still lists `manifest` and `registry hash` in its suite overview after deleting those tests; `src/catalog/catalogDefinition.js:4` still says `e calcolo chiavi di cache` after removing `buildCatalogCacheKey` (it now builds the descriptor `buildCatalogDesc`, while `src/cache/index.js` derives the key); `src/ricerca/registry.js:11-12` states all six source entries declare `(appliesToCatalog, appliesToSearch)` and `(serveCatalog, search)`, whereas the 5 non-search sources now omit `appliesToSearch`/`search` and rely on `defineSourceEntry` defaults.
- **Concrete fix**: Trim `manifest` and `registry hash` from `tests/catalogTypeAndValidation.test.js:8`, change `calcolo chiavi` to `descrizione canonica di cache` in `src/catalog/catalogDefinition.js:4`, and note in `src/ricerca/registry.js:11-12` that `appliesToSearch`/`search` default to `false`/`[]` for catalog-only sources.

### 11. [nit] Duplicated local `buildCatalogCacheKey` helper across 3 migrated test files, plus untested `buildCatalogDesc` fields
- **Location**: `tests/catalogCacheKey.test.js:21`, `tests/catalogCacheKeys.test.js:23`, `tests/ticket55MondiCacheInvalidation.test.js:17`
- **Standard violated**: Avoid duplicated logic; test coverage completeness.
- **Details**: The three migrated tests repeat `const buildCatalogCacheKey = (params = {}) => cache.deriva(buildCatalogDesc(params)).chiave;`. Behavioral parity with `catalogHandler` is preserved (since `catalogHandler.js:118,320-322` passes `buildCatalogDesc(...)` to `cache.leggi`), though `sliders` (`src/catalog/catalogDefinition.js:128`) and `ttl` (`:138`) on `buildCatalogDesc` remain untested in all three cache-key suites.
- **Concrete fix**: Optionally inline `cache.deriva(buildCatalogDesc(...)).chiave` or add a test in `tests/catalogCacheKey.test.js` asserting that `activeProfileSettings.sliders` changes the derived `catalog_page` key.

### 12. [nit] Pre-existing module-door bypasses in touched files (`src/indice/filters.js` and `src/stremio/catalogHandler`)
- **Location**: `src/catalog/index.js:162,168-169` and `tests/ticket55MondiCacheInvalidation.test.js:10-11`
- **Standard violated**: `docs/INDEX.md:19` ("Regola dei Moduli e Confini": pass through canonical module doors `src/indice/`, `src/catalog/`, `src/stremio/`).
- **Details**: No new boundary violations were introduced by `edd9c21e`, but touched file `src/catalog/index.js:162,168-169` reaches past `src/indice/index.js` directly into `../indice/filters` (because `src/indice/index.js` does not re-export `filters`/`F`/`G`), and `tests/ticket55MondiCacheInvalidation.test.js:10-11` imports `../src/catalog/catalogDefinition` and `../src/stremio/catalogHandler` instead of `../src/catalog` and `../src/stremio`.
- **Concrete fix**: Export `filters`, `F`, `S`, `G` from `src/indice/index.js` and switch `src/catalog/index.js` (and `tests/ticket55MondiCacheInvalidation.test.js:10-11`) to the canonical doors.

### 13. [nit] Unused imports left in touched files (`SERIES_META_SWR_MS`, `getPresetIds`)
- **Location**: `src/clients/tmdb.js:9` and `src/stremio/catalogHandler.js:34`
- **Standard violated**: No dead imports in touched files.
- **Details**: `SERIES_META_SWR_MS` is imported in `src/clients/tmdb.js:9` and never referenced in `tmdb.js`; `getPresetIds` is imported in `src/stremio/catalogHandler.js:34` and never referenced in `catalogHandler.js`.
- **Concrete fix**: Remove both unused imports.

### 14. [nit] Pre-existing English comments/logs in touched files
- **Location**: `src/catalog/registry.js:369`, `src/stremio/collection.js:204`, `src/stremio/catalogHandler.js:53,278`, `src/clients/tmdb.js:36,54`, `tests/stremioSync.test.js:22-74`
- **Standard violated**: Repo standard ("comments/prose in Italian").
- **Details**: All new lines added in `edd9c21e` use proper Italian, while the touched files still contain pre-existing English JSDoc/comments/logs (e.g. `Derives unique hero prefixes...`, `[StremioSync] Failed to fetch library:`).
- **Concrete fix**: Translate remaining English comments in touched files to Italian when next editing them.

### 15. [nit] Historical `.scratch` maps & `audit2` notes still reference deleted symbols (expected, informational)
- **Location**: `.scratch/confini/issues/{23,24,35,41,42,43}*`, `.scratch/ingestione-hardening/issues/18*`, `.scratch/ingestione-hardening/ricerche/17*`, `.scratch/righe-vive/issues/13*`, `.scratch/qc-cataloghi/issues/01*`, `.scratch/frontend-responsive/slaves/ui-library.md`, `.scratch/ponytail-audit.md`
- **Standard violated**: `docs/INDEX.md:200-206` (marking superseded decisions in closed maps if needed).
- **Details**: Active `.scratch` specs outside closed/audit maps have 0 dangling references; only historical closed ticket logs/audits mention the deleted symbols.
- **Concrete fix**: No action required for historical logs unless reopening those maps (in which case add the `> **Superata il ...**` marker per `docs/INDEX.md:204`).
