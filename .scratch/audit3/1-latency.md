# Warm Text-Search Latency Breakdown (`.scratch/audit3/1-latency.md`)

Measured on Windows with Node `v20.19.0` using `.scratch/audit3/misura-latenza.js` (raw data in [raw-results.json](file:///C:/Users/gabri/APP/YACA/.scratch/audit3/raw-results.json)). Each query was executed in a fresh Node process (`cold` = first call in fresh process, `warm` = second call in the same process) via the real `catalogHandler` → `CatalogRouter.routeCatalogRequest` → `cercaUnificata` → `StremioFormatter` / `badges` / `allineaIdFilm` functions, instrumented with `performance.now()`.

> **Key finding:** On the local dump (`titles_fts5.db` absent), warm text search averages **254.94 ms** (vs **28.90 ms** for the filter control `tema horror`). **96.81% (`246.80 ms`)** of that warm time is spent in a **single stage**: the Tier 1 DuckDB FTS SQL query (`fts_main_movies.match_bm25` evaluated twice + `ILIKE '%term%'` across 97,847 rows).

---

## 1. Per-Query Stage Breakdown (`stage | cold ms | warm ms`)

Note on `cold` runs: in a fresh process, `duckDbStore.init()` (`396.58–487.96 ms`) runs lazily inside the first query (`Reopen catalog.duckdb` + `anime_mappings` + `ensureItaColumn` + `buildDfCache`). In a live server (`index.js`), `indice.init()` runs at boot, so `Post-boot Cold` (`Total - duckDbInit`) represents the first query after server startup.

### 1.1 `batman` (`mode=testo`, `metas=20`, `tier1=20`, `tier2=0`, `learned=1`, `repaired=0`)

| Stage | Cold (ms) | Warm (ms) | Warm Share |
| --- | ---: | ---: | ---: |
| `preRouteCatalog` (config/guard/desc) | 46.27 | 0.68 | 0.26% |
| `pianificaQuery` + `compilaIntenti` | 4.62 | 0.26 | 0.10% |
| `duckDbStore.init()` (lazy boot open + DF cache) | 456.16 | 0.00 | 0.00% |
| `tier1DuckDb` query (ex-init: compile + SQL + map) | 281.07 | 256.99 | 98.22% |
| — `tier1DuckDbSql` (`match_bm25` × 2 + `ILIKE`) | 276.21 | 255.84 | 97.78% |
| — `tier1DuckDbMap` (`mapDuckDbRowToMeta`) | 4.06 | 0.57 | 0.22% |
| `searchTier2` (FTS5 — absent locally, 0 rows) | 0.76 | 0.13 | 0.05% |
| `searchLearnedTitles` (`learned_names.db`, 1 row) | 19.34 | 0.62 | 0.24% |
| `mergeLocalWithTier2` (×2) | 0.18 | 0.22 | 0.08% |
| `risolviSemeDettagliato` + repair fetch | 0.00 | 0.00 | 0.00% |
| `enrichTier2Items` (`targets=0`, `http=0`) | 0.12 | 0.00 | 0.00% |
| `formatStremioCatalog` (20 metas) | 4.17 | 1.76 | 0.67% |
| `applyPostCacheBadges` (`itaSnapshot` 0.56 / 0.28 ms) | 2.12 | 0.42 | 0.16% |
| `postRouteFilterDedup` + ordering + `allineaIdFilm` | 0.29 | 0.03 | 0.01% |
| **Total `catalogHandler`** | **819.31** | **261.65** | **100.00%** |
| *Post-boot Cold (`Total - duckDbInit`)* | *363.15* | — | — |

Isolated 20-meta formatting (`batman`): `sanitizeCatalogMeta` × 20 = `2.28 ms` cold / `1.58 ms` warm; `formatStremioCatalog` = `2.07 ms` cold / `1.43 ms` warm.

### 1.2 `inception` (`mode=testo`, `metas=2`, `tier1=2`, `tier2=0`, `learned=0`, `repaired=0`)

| Stage | Cold (ms) | Warm (ms) | Warm Share |
| --- | ---: | ---: | ---: |
| `preRouteCatalog` | 45.05 | 0.50 | 0.18% |
| `pianificaQuery` + `compilaIntenti` | 5.00 | 0.12 | 0.04% |
| `duckDbStore.init()` | 474.52 | 0.00 | 0.00% |
| `tier1DuckDb` query (ex-init: SQL 315.42 / 273.37 ms) | 319.05 | 274.10 | 99.11% |
| `searchTier2` (absent locally, 0 rows) | 0.64 | 0.09 | 0.03% |
| `searchLearnedTitles` | 20.74 | 0.53 | 0.19% |
| `mergeLocalWithTier2` | 0.19 | 0.02 | 0.01% |
| `risolviSemeDettagliato` + repair fetch | 0.00 | 0.00 | 0.00% |
| `enrichTier2Items` (`targets=0`, `http=0`) | 0.12 | 0.00 | 0.00% |
| `formatStremioCatalog` (2 metas) | 2.57 | 0.32 | 0.12% |
| `applyPostCacheBadges` | 1.81 | 0.35 | 0.13% |
| `postRouteFilterDedup` + ordering + `allineaIdFilm` | 0.24 | 0.02 | 0.01% |
| **Total `catalogHandler`** | **874.98** | **276.56** | **100.00%** |
| *Post-boot Cold (`Total - duckDbInit`)* | *400.46* | — | — |

### 1.3 `interstellar` (`mode=testo`, `metas=6`, `tier1=6`, `tier2=0`, `learned=0`, `repaired=0`)

| Stage | Cold (ms) | Warm (ms) | Warm Share |
| --- | ---: | ---: | ---: |
| `preRouteCatalog` | 46.44 | 0.75 | 0.31% |
| `pianificaQuery` + `compilaIntenti` | 3.62 | 0.19 | 0.08% |
| `duckDbStore.init()` | 470.08 | 0.00 | 0.00% |
| `tier1DuckDb` query (ex-init: SQL 274.09 / 237.74 ms) | 277.31 | 239.40 | 98.56% |
| `searchTier2` (absent locally, 0 rows) | 0.53 | 0.15 | 0.06% |
| `searchLearnedTitles` | 19.94 | 0.54 | 0.22% |
| `mergeLocalWithTier2` | 0.24 | 0.02 | 0.01% |
| `risolviSemeDettagliato` + repair fetch | 0.00 | 0.00 | 0.00% |
| `enrichTier2Items` (`targets=0`, `http=0`) | 0.13 | 0.01 | 0.00% |
| `formatStremioCatalog` (6 metas) | 2.48 | 0.89 | 0.37% |
| `applyPostCacheBadges` | 1.73 | 0.35 | 0.14% |
| `postRouteFilterDedup` + ordering + `allineaIdFilm` | 0.25 | 0.03 | 0.01% |
| **Total `catalogHandler`** | **826.90** | **242.89** | **100.00%** |
| *Post-boot Cold (`Total - duckDbInit`)* | *356.82* | — | — |

### 1.4 `pulp fiction` (`mode=testo`, `metas=1`, `tier1=1`, `tier2=0`, `learned=0`, `repaired=0`)

| Stage | Cold (ms) | Warm (ms) | Warm Share |
| --- | ---: | ---: | ---: |
| `preRouteCatalog` | 42.65 | 0.33 | 0.15% |
| `pianificaQuery` + `compilaIntenti` | 3.49 | 0.14 | 0.06% |
| `duckDbStore.init()` | 396.58 | 0.00 | 0.00% |
| `tier1DuckDb` query (ex-init: SQL 268.73 / 219.16 ms) | 271.79 | 219.80 | 99.15% |
| `searchTier2` (absent locally, 0 rows) | 0.73 | 0.08 | 0.04% |
| `searchLearnedTitles` | 18.87 | 0.31 | 0.14% |
| `mergeLocalWithTier2` | 0.16 | 0.02 | 0.01% |
| `risolviSemeDettagliato` + repair fetch | 0.00 | 0.00 | 0.00% |
| `enrichTier2Items` (`targets=0`, `http=0`) | 0.10 | 0.00 | 0.00% |
| `formatStremioCatalog` (1 meta) | 1.35 | 0.21 | 0.09% |
| `applyPostCacheBadges` | 1.60 | 0.30 | 0.14% |
| `postRouteFilterDedup` + ordering + `allineaIdFilm` | 0.22 | 0.02 | 0.01% |
| **Total `catalogHandler`** | **741.18** | **221.68** | **100.00%** |
| *Post-boot Cold (`Total - duckDbInit`)* | *344.60* | — | — |

### 1.5 `spiderman` (`mode=testo`, `metas=1`, `tier1=0`, `tier2=0`, `learned=0`, `repaired=1`)

| Stage | Cold (ms) | Warm (ms) | Warm Share |
| --- | ---: | ---: | ---: |
| `preRouteCatalog` | 44.39 | 0.55 | 0.22% |
| `pianificaQuery` + `compilaIntenti` | 3.63 | 0.16 | 0.06% |
| `duckDbStore.init()` | 408.28 | 0.00 | 0.00% |
| `tier1DuckDb` query (ex-init: SQL 264.41 / 229.41 ms) | 265.68 | 230.28 | 92.30% |
| `searchTier2` (absent locally, 0 rows) | 0.82 | 0.14 | 0.06% |
| `searchLearnedTitles` | 19.86 | 0.86 | 0.34% |
| `mergeLocalWithTier2` | 0.08 | 0.01 | 0.00% |
| `risolviSemeDettagliato` (RAM index build + lookup) | 910.68 | 0.28 | 0.11% |
| Text repair DuckDB `ids` fetch | 16.89 | 15.51 | 6.22% |
| `enrichTier2Items` (`targets=0`, `http=0`) | 0.11 | 0.01 | 0.00% |
| `formatStremioCatalog` (1 meta) | 1.45 | 0.43 | 0.17% |
| `applyPostCacheBadges` | 2.19 | 0.51 | 0.20% |
| `postRouteFilterDedup` + ordering + `allineaIdFilm` | 0.24 | 0.03 | 0.01% |
| **Total `catalogHandler`** | **1,678.56** | **249.50** | **100.00%** |
| *Post-boot Cold (`Total - duckDbInit`)* | *1,270.29* | — | — |

### 1.6 `la citta incantata` (`mode=testo`, `metas=1`, `tier1=0`, `tier2=0`, `learned=0`, `repaired=1`)

| Stage | Cold (ms) | Warm (ms) | Warm Share |
| --- | ---: | ---: | ---: |
| `preRouteCatalog` | 43.63 | 0.38 | 0.14% |
| `pianificaQuery` + `compilaIntenti` | 3.44 | 0.19 | 0.07% |
| `duckDbStore.init()` | 411.95 | 0.00 | 0.00% |
| `tier1DuckDb` query (ex-init: SQL 260.04 / 259.72 ms) | 261.27 | 260.22 | 93.82% |
| `searchTier2` (absent locally, 0 rows) | 0.82 | 0.19 | 0.07% |
| `searchLearnedTitles` | 16.05 | 1.43 | 0.52% |
| `mergeLocalWithTier2` | 0.07 | 0.01 | 0.00% |
| `risolviSemeDettagliato` (RAM index build + lookup) | 767.37 | 0.14 | 0.05% |
| Text repair DuckDB `ids` fetch | 20.43 | 16.66 | 6.01% |
| `enrichTier2Items` (`targets=0`, `http=0`) | 0.11 | 0.01 | 0.00% |
| `formatStremioCatalog` (1 meta) | 1.88 | 0.23 | 0.08% |
| `applyPostCacheBadges` | 1.85 | 0.78 | 0.28% |
| `postRouteFilterDedup` + ordering + `allineaIdFilm` | 0.33 | 0.02 | 0.01% |
| **Total `catalogHandler`** | **1,533.67** | **277.37** | **100.00%** |
| *Post-boot Cold (`Total - duckDbInit`)* | *1,121.72* | — | — |

### 1.7 `tema horror` (control: `mode=filtri`, `metas=20`, `tier1=20`)

| Stage | Cold (ms) | Warm (ms) | Warm Share |
| --- | ---: | ---: | ---: |
| `preRouteCatalog` | 50.92 | 0.33 | 1.14% |
| `pianificaQuery` + `compilaIntenti` | 3.87 | 0.16 | 0.55% |
| `duckDbStore.init()` | 422.61 | 0.00 | 0.00% |
| `eseguiPiani` (ex-init: compile + SQL + map) | 40.47 | 26.01 | 90.00% |
| — `duckDbSql` (`with_keywords` filter) | 37.20 | 25.42 | 87.96% |
| — `mapDuckDbRowToMeta` | 2.62 | 0.49 | 1.70% |
| `formatStremioCatalog` (20 metas) | 3.79 | 1.75 | 6.06% |
| `applyPostCacheBadges` | 1.86 | 0.31 | 1.07% |
| `postRouteFilterDedup` + ordering + `allineaIdFilm` | 0.26 | 0.03 | 0.10% |
| **Total `catalogHandler`** | **526.32** | **28.90** | **100.00%** |
| *Post-boot Cold (`Total - duckDbInit`)* | *103.71* | — | — |

Isolated 20-meta formatting (`tema horror`): `sanitizeCatalogMeta` × 20 = `2.11 ms` cold / `1.55 ms` warm; `formatStremioCatalog` = `1.55 ms` cold / `1.40 ms` warm.

---

## 2. Isolated Enrichment Stage Benchmark (`enrichTier2Items`)

Because `searchTier2` returned 0 rows locally (`titles_fts5.db` absent), `enrichTier2Items` was also benchmarked in isolation (`--bench-enrich` in a fresh process) with 14 real Tier-2-shaped items (`mapTier2RowToMeta`, `ENRICH_CONCURRENCY=5`, `ENRICH_BUDGET_MS=3500`, real `TMDB_API_KEY` against `api.themoviedb.org`, `LEARNED_NAMES_DB` pointed to `.scratch/audit3/learned_names_probe.db`):

| Metric | Cold (cache miss) | Warm (L1 RAM hit) |
| --- | ---: | ---: |
| Titles needing enrichment (`_tier2: true`) | 14 (14 enriched) | 14 (14 enriched) |
| TMDB HTTP calls (`axios` spy & `tmdbBudget` delta) | 19 (`meta_click`: 14 primary + 5 lang fallback) | 0 |
| Stage total wall time | **585.92 ms** | **2.99 ms** |
| Network wait (wall-clock union of concurrent spans) | **570.31 ms (97.3%)** | 0.00 ms (0.0%) |
| Network wait (sum across 19 calls) | 2,683.07 ms | 0.00 ms |
| CPU + cache/mapping overhead | **15.61 ms (2.7%)** | **2.99 ms (100.0%)** |
| `tmdbDetailsCache.getWithStatus` / `.set` | 9.93 ms / 0.52 ms (14 misses) | 2.33 ms / 0.00 ms (14 hits) |

---

## 3. Top 3 Contributors & Share of Total (Warm Text Search)

Across the 6 text-search queries (`batman`, `inception`, `interstellar`, `pulp fiction`, `spiderman`, `la citta incantata`), mean warm total = **254.94 ms**:

1. **Tier 1 DuckDB FTS query (`getDuckDbCatalogFromFilters` / `compiler.js`)** — **246.80 ms (96.81%)**
   - `245.88 ms (96.45%)` is raw DuckDB SQL (`fts_main_movies.match_bm25` evaluated in both `WHERE` and `ORDER BY`, plus `ILIKE '%term%'` over `concat_ws(title, original_title)`). By comparison, the `tema horror` DuckDB filter SQL took `25.42 ms` (~9.7× faster).
2. **Text repair (`risolviSemeDettagliato` + `ids` DuckDB fetch)** — **4.85 ms mean (1.90%)** across all 6 queries; **14.55 ms (~5.5%)** on the 2 queries that hit empty Tier 1 (`spiderman` = `15.79 ms` / `6.33%`, `la citta incantata` = `13.30 ms` / `4.80%`).
   - Note: on the very first text repair in a process (`cold`), building the RAM seed index `creaIndiceSemi` over 97,847 rows took `767–911 ms`; once warm, RAM lookup is `0.14–0.28 ms` and the follow-up `WHERE id IN (...)` DuckDB fetch is `13.0–16.7 ms`.
3. **Page composition (`formatStremioCatalog` + `applyPostCacheBadges` + `allineaIdFilm`)** — **1.12 ms mean (0.44%)**; **2.21 ms (0.85%)** on the full 20-meta `batman` page (`1.76 ms` `formatStremioCatalog` + `0.42 ms` `applyPostCacheBadges` + `0.03 ms` ordering/align).

*(Remaining warm stages: `searchLearnedTitles` = `0.72 ms` / `0.28%`, `preRouteCatalog` = `0.53 ms` / `0.21%`, `pianifica+compila` = `0.18 ms` / `0.07%`, `searchTier2` absent = `0.13 ms` / `0.05%`, `enrichTier2Items` 0 targets = `0.01 ms`.)*

---

## 4. The Three Big Levers: Measured Cost & Single Reduction Lever

1. **Tier 2 FTS query (`searchTier2` in [tier2Search.js](file:///C:/Users/gabri/APP/YACA/src/ricerca/tier2Search.js) & [tier2.js](file:///C:/Users/gabri/APP/YACA/src/indice/tier2.js))**
   - **Measured cost:** `0.53–0.82 ms` cold / `0.08–0.19 ms` warm (`0` rows locally because `titles_fts5.db` is absent). Production query latency on the 1.485M-row SQLite FTS5 file is unmeasured here.
   - **One change to reduce it:** In `candidatiLocali` ([ricercaUnificata.js](file:///C:/Users/gabri/APP/YACA/src/ricerca/ricercaUnificata.js#L48-L60)), skip `searchTier2` and `searchLearnedTitles` whenever Tier 1 (`localItems`) already fills `limit` (20 items, e.g. `batman`). Currently both queries run unconditionally on every text search even when Tier 1 already returned 20 results.

2. **TMDB enrichment (`enrichTier2Items` in [tier2Enrich.js](file:///C:/Users/gabri/APP/YACA/src/ricerca/tier2Enrich.js) & [tmdb.js](file:///C:/Users/gabri/APP/YACA/src/clients/tmdb.js#L522-L679))**
   - **Measured cost:** `0.00–0.01 ms` warm locally (0 Tier-2 targets). In isolated bench on 14 Tier-2 items: **585.92 ms** cold (**570.31 ms / 97.3% network wait**, 19 HTTP calls) and **2.99 ms** warm on L1 RAM hit (`0` HTTP calls).
   - **One change to reduce it:** In `tier2Enrich.js`, use a lightweight card-only TMDB fetch instead of full `getTmdbMetaDetails` (which requests `append_to_response=videos,credits,images,external_ids,release_dates,content_ratings,keywords` and fires up to 2 extra fallback HTTP requests per item when Italian metadata is incomplete).

3. **Page composition (`catalogHandler` in [catalogHandler.js](file:///C:/Users/gabri/APP/YACA/src/stremio/catalogHandler.js), [StremioFormatter.js](file:///C:/Users/gabri/APP/YACA/src/stremio/formatters/StremioFormatter.js), [badges.js](file:///C:/Users/gabri/APP/YACA/src/stremio/badges.js))**
   - **Measured cost:** **2.21 ms** warm for 20 metas (`batman`), of which `formatStremioCatalog` = `1.76 ms` (`sanitizeCatalogMeta` × 20 isolated = `1.58 ms`), `applyPostCacheBadges` = `0.42 ms`, `allineaIdFilm` = `0.01 ms`.
   - **One change to reduce it:** Call `posterIndex.caricaSeNecessario()` at server boot (currently never called in `index.js` or `src/`, causing `esistePosterInCache` to fall back to synchronous `fs.statSync` per item on every page in production where `/data/erdb-cache` exists), and avoid re-calling `sanitizeCatalogMeta` inside `applyPostCacheBadges` on items already sanitized by `formatStremioCatalog`.

*(Outside those three levers, the single biggest lever overall in the local warm path is **Tier 1 DuckDB FTS** in [compiler.js](file:///C:/Users/gabri/APP/YACA/src/indice/compiler.js#L55-L93): replacing double `match_bm25` + `ILIKE` with a single CTE/subquery `match_bm25` pass or precomputed/SQLite-FTS title index would target the 220–274 ms / 96.8% dominant cost.)*

---

## 5. Honest Notes on What the Local Dump Cannot Represent

1. **Row count & DuckDB lock:** Local `.cache/tmdb/movies.parquet` + `tv.parquet` contain **117,496 rows** (`97,847` movies + `19,649` TV) vs ~98k in production. Because `.cache/tmdb/catalog.duckdb` was held open by a running local `node -e require('./index.js')` process (PID 22924), the probe opened an identical local DuckDB build at `.scratch/audit3/catalog.duckdb` created from those exact `.cache/tmdb/*.parquet` files.
2. **Tier 2 FTS5 index (`titles_fts5.db`) is absent locally:** `searchTier2` returned **`[]` (0 rows)** on all 6 text queries. As a result:
   - Production SQLite FTS5 query latency over ~1.485M rows is not reflected in the 7-query table.
   - Five of the six text queries returned fewer than 20 metas (`inception`: 2, `interstellar`: 6, `pulp fiction`: 1, `spiderman`: 1, `la citta incantata`: 1).
   - `enrichTier2Items` saw 0 targets in the end-to-end runs, so its network/cache cost was measured via the separate `--bench-enrich` run.
3. **Redis L2, MongoDB, `ita_annotations.jsonl`, and `/data/erdb-cache` are absent locally:**
   - `REDIS_URL` is unset, so warm `tmdbDetailsCache` hits in `--bench-enrich` were L1 RAM hits (`ramMax: 500`, `2.99 ms`); production cache misses from L1 RAM that hit Redis L2 add Redis RTT + `JSON.parse` overhead.
   - `ita_annotations.jsonl` and `/data/erdb-cache` do not exist locally, so `applyPostCacheBadges` did 0 `sanitizeCatalogMeta` re-runs (`_itaBadge: false` for all items) and `fs.statSync` only hit local ENOENT rather than a populated directory.
   - Production also executes Express middleware (`resolveUserConfig`, Mongo `contestoDi`) before `catalogHandler`, which is outside this in-process `catalogHandler` probe. This explains part of the gap between local warm text search (~`255 ms`) and the `440–500 ms` observed on the production server (alongside Tier 2 FTS5, Redis/TMDB enrichment, and `ita_annotations`/poster `statSync`).
