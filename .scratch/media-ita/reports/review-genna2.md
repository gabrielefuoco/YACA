# Second-Pass Code Review: Italian-Dubbing Pipeline Fix

**Verdict:** **DO NOT SHIP**  
**Scope reviewed:** `services/doppiaggi-source/` (`cli.js`, `src/indici.js`, `src/parse.js`, `src/match.js`, `src/writer.js`, `src/diff.js`, and `tests/`), orchestrator & downstream consumers (`src/catalog/itaAnnotations.js`, `src/stremio/badges.js`, `src/stremio/meta.js`, `src/api/stremio.js`, `src/clients/tmdb.js`, `src/clients/trakt.js`, `src/stremio/providers/WatchlistProvider.js`, `src/stremio/formatters/StremioFormatter.js`, `src/indice/filters.js`, `services/tmdb-daemon/tmdbIngestPolicy.js`, `services/tmdb-daemon/tmdbDumpClient.js`, `scripts/erdb-builder/dump-list.js`, `scripts/erdb-builder/dump-list-anime.js`, `scripts/push-diff-in-coda.js`, `scripts/convert_to_parquet.js`), and `.cache/tmdb/` artifacts.

The `services/doppiaggi-source/` second-pass fixes are solid and close all worker-side issues from the first review. However, the **blocker** from the first review is **not fully closed** on the consumer side: `src/stremio/meta.js` was never actually modified in git (`isMetaDubbed` still returns `true` for `original_language='it'`), `scripts/erdb-builder/dump-list.js` and `diff.js`/`push-diff-in-coda.js` will still pre-render and queue ~4,000+ `_ITA` posters for native Italian titles, and Trakt/non-kids Watchlist catalogs do not carry `original_language` so `badges.js` will still display `ITA` on Italian originals there.

---

## Independent Verification & Measurements

### Test runs (all executed after final edits on disk)
- `cd services/doppiaggi-source && node --test` → **124/124 passed**, 0 failed.
- `npx jest tests/itaAnnotations tests/itaAnnotationsSingleFlight tests/animeAllCatalogsDubbedBadge tests/itaBadgeOriginaleItaliano` → **4/4 suites, 24/24 tests passed**.
- `node --test services/tmdb-daemon/tests/visibilityThresholds.test.js` → **6/6 passed**.

### Re-measured Acceptance Table (DuckDB join: `.cache/tmdb/ita_annotations.jsonl` NEW vs `.cache/tmdb/*.parquet` OLD)

> **Important workspace state:** `movies.parquet` and `tv.parquet` were **not** rebuilt in this workspace (master JSONLs are absent). Therefore, the `ita` column *inside* the parquet files still holds the **OLD** pre-fix values (`old_t_cnt`), whereas joining `.cache/tmdb/ita_annotations.jsonl` against the parquet metadata reproduces the **NEW** values that `scripts/convert_to_parquet.js` will materialize once the daemon/conversion pass runs.

| Metric | Parquet `ita` (OLD) | `ita_annotations.jsonl` join (NEW) | `genna-fix.md` reported | Status |
|---|---:|---:|---:|---|
| Animation films ≥1000 votes (`ita=true`) | 81 / 462 (17.5%) | **408 / 462 (88.3%)** *(f=52, n=2)* | 408 / 462 (88.3%) | **PASS (matches)** |
| Non-animation films ≥1000 votes (`ita=true`) | 3,673 / 4,533 (81.0%) | **3,783 / 4,533 (83.5%)** *(f=382, n=368)* | 3,783 / 4,533 (83.5%) | **PASS (matches)** |
| Named classics (Disney/Pixar/DreamWorks sample) | — | **100% `ita=true`** on all named classics checked (*Toy Story 1–5*, *Shrek*, *Aladdin*, *Il re leone*, *Biancaneve*, *Pinocchio*, *Frozen*, *Luca*, *Up*, *Inside Out*, *Coco*, *Hercules*, *Anastasia*, *Mulan*, *Bambi*, *Dumbo*, *Robin Hood*, *Cenerentola*, *La sirenetta*, *La bella e la bestia*, *Il libro della giungla*, *Ratatouille*, *Gli Incredibili*, *Alla ricerca di Nemo*, *Monsters & Co.*, *Oceania*, *Soul*, *Kung Fu Panda*, *Madagascar*, *L'era glaciale*, *Dragon Trainer*, *Lilo & Stitch*) | 32 / 32 (100%) | **PASS** |
| Italian originals (`original_language='it'`, movies) | 531 / 4,311 (12.3%) | **4,311 / 4,311 (100.0%)** | 4,311 / 4,311 (100%) | **PASS (matches)** |
| Italian originals (`original_language='it'`, TV) | 41 / 264 (15.5%) | **264 / 264 (100.0%)** | 264 / 264 (100%) | **PASS (matches)** |
| Movies ≥50 votes (animation / non-anim) | — | 1,136 / 2,946 (`n=58, f=1,752`) / 13,263 / 33,485 (`n=1,491, f=18,731`) | 1,136 / 13,263 | **Matches** |
| TV ≥20 votes (animation / non-anim) | — | 1,200 / 3,049 (`n=67, f=1,782`) / 3,393 / 9,621 (`n=314, f=5,914`) | 1,200 / 3,393 | **Matches** |

Artifacts verified on disk:
- `.cache/tmdb/ita_annotations.meta.json`: `rows: 28110`, `true: 24717`, `null: 3393`, `italianOriginals: { total: 4575, added: 3861, promotedFromNull: 129, alreadyTrue: 585 }`.
- `.cache/tmdb/ita_annotations.diff.json`: `primoGiro: false`, `cambiati: 2`, `diventatiDoppiati: 2`, `nonPiuDoppiati: 0`.
- `services/doppiaggi-source/.cache/last-run.json`: `totalExtracted: 27332`, `matchedTrue: 20845`, `ambiguousNull: 1610`, `unmatchedZero: 4877`, `catalogStats.trueCount: 20493`, `anime.count: 909`.

### Spot checks (DuckDB join)
- *I musicanti di Brema* (1997) → `movie:78694` (*La banda del rock - I musicanti di Brema*): **OLD parquet `false` → NEW jsonl `true`**.
- *I dodici mesi* (1980) → `movie:80536`: **OLD parquet `false` → NEW jsonl `true`**.
- *Pinocchio* (1940) → `movie:10895`: **OLD parquet `null` → NEW jsonl `true`**.
- *Bubble* (2022) → `movie:912598`: **NEW jsonl `true`**.
- *Blame!* (2017) → `movie:409421`: **NEW jsonl `null`** (genuine 2017 homonym + non-Latin TMDB director `"瀬下寛之"`).

---

## Review Answers (1–6)

### 1. Is the blocker actually closed?
**No — partially fixed, with active gaps that still treat `ita: true` as «doppiato»:**
- **Coherent paths:**
  - Artifact (`ita_annotations.jsonl` + `meta.json`) + `services/doppiaggi-source/src/writer.js:23-27` + `src/catalog/itaAnnotations.js:6-9` clearly document the new semantics (`ita: true` = «disponibile in italiano»).
  - `src/indice/filters.js:95` (`F.onlyIta`) benefits directly once Parquet is rebuilt (`"ita" IS NOT FALSE` now includes native Italian works).
  - `services/tmdb-daemon/tmdbIngestPolicy.js:126-135` already gave `ITALIAN_VOTE_FLOOR = 3` to `originalLanguage === 'it'` before checking `itaDubbedIds`; `tmdbDumpClient.js:431-434` (`filterDailyExportStream`) now also lets low-popularity (`< 1.0`) Italian originals pass export pre-filtering (still gated by `vote_count >= 3` in `shouldKeepTmdbRecord`).
  - `src/stremio/badges.js:144-145` suppresses `_itaBadge` when `item.original_language || item._originalLanguage` is `'it'` (pinned by `tests/itaBadgeOriginaleItaliano.test.js`).
- **Broken / missed consumers:**
  1. **`src/stremio/meta.js` was NOT updated** (`git diff src/stremio/meta.js` is empty): `isMetaDubbed` (`meta.js:313-329`) calls `itaAnnotations.isDubbed` without checking `original_language`, `metaHandler` (`meta.js:505`) deletes `meta._originalLanguage` before caching `meta_v2`, and `getTmdbMetaDetails` (`src/clients/tmdb.js:752-755`) only sets `_originalLanguage` on anime series. `src/api/stremio.js:229` passes `itaCacheBadge: await isMetaDubbed(response.meta, type)` into `sanitizeCatalogMeta`, serving `_ITA` posters on detail pages for Italian originals whenever an `_ITA` poster exists in cache.
  2. **`scripts/erdb-builder/dump-list.js:74, 125`, `dump-list-anime.js:194`, `services/doppiaggi-source/src/diff.js`, and `scripts/push-diff-in-coda.js`**: Both the offline poster prefill builder (`dump-list.js`: `if (row.ita === true) entry.badge = BADGE_ITA;`) and the daily diff queue (`diff.js` → `push-diff-in-coda.js`) still treat `ita: true` as `badge: 'ITA'`. On the first production run, `diff.js` will emit ~3,990 `badge: 'ITA'` poster builds for Italian originals, and `dump-list.js` will build `_ITA` posters for all 4,575 Italian-origin titles — wasting ~4k renders and feeding the `isMetaDubbed` bug above.
  3. **Catalog providers missing `original_language` in `badges.js`**: `enhanceTraktItem` (`src/clients/trakt.js:322-386`) and `WatchlistProvider` when `kidsMode` is off (`src/stremio/providers/WatchlistProvider.js:233-249, 258-273`) do not attach `original_language` / `_originalLanguage`, so `badges.js:144-145` evaluates `lingua === ''` and still badges Italian originals as `ITA` in Trakt and Watchlist rows (as well as any stale 14-day cached catalog entries).

### 2. Are the four fixes correct?
- **(a) Dedup key includes zone (`cli.js:279`):** **Yes, right and tested.** Adding `entry.zone ?? ''` prevents `film` from shadowing `anim-film` on the 6 shared `href`s (*Bubble* `movie:912598` now matches via `anim-film` `isAnimZone: true`, while `matchedRecordIds` takes precedence over `ambiguousRecordIds` from the `film` duplicate). Minor side effect: non-animated homonyms of those 6 titles (e.g., *Bubble* 2005) receive `null` instead of `false` from the `film` copy, and `agStats.totalExtracted` counts both entries.
- **(b) `year_mismatch` early return & `match.js` / `parseDetailMeta` fixes:** **Mostly right, one edge case remains.** `disambiguatePool` (`match.js:534-538`) now only returns `year_mismatch` after `hintMatches` and `dirMatches` have been given a chance, and `matchCatalog` (`match.js:615-617`) no longer aborts before `byMainKey` / `fuzzy_strict`. *I musicanti di Brema* (1997) now resolves to `movie:78694`. `parseDetailMeta` (`parse.js:232-244`) uses bounded `matchAll` over `PRODUZIONE:` blocks and handles multi-`PRODUZIONE:`. **Remaining failure mode:** `match.js:526-532` (`dirMatches.length === 1`) does **not** check `!yearConflict` (unlike `hintMatches` at line 520), so a single candidate matching the director by surname+initial can match across an arbitrary year gap (e.g., remakes by the same director).
- **(c) `STUDIO_HINT_RE` removed, replaced by generic `qualifierHint` (`parse.js:75-121`, `match.js:133-163, 584-601`):** **Mostly right, two caveats.** Removing hardcoded `(disney)` and `_extraItalianOriginals` is a clear improvement, and `Pinocchio (1940) (Disney)` resolves cleanly. **Caveats:** (1) `qualifierMatchesCandidate` (`match.js:135`) filters `t.length >= 3`, so 2-char qualifiers like `(TV)` or `(2)` never match; (2) when `baseCands.length > 1` and `hinted.length === 0` (`match.js:596-599`), it still falls back to `cands = baseCands` with `lookupKey = ag.baseKey`, which can strip a meaningful distinguishing qualifier and turn unrelated homonyms into `null`.
- **(d) `fetchDetailPage` (`indici.js:320-405`, `cli.js:323-361`):** **Right and tested.** Deduplicates `href`s before fetching (`homonymEntriesByHref`), propagates `forceRefresh`, adds `ttlMs`, `fallbackDirs`, diagnostic warnings, and `<safeName>.miss.json` negative cache for `!res.ok`, `< minBytes`, and network throws, and unlinks stale `.miss.json` on `forceRefresh` success. **Minor caveat:** `indici.js:342, 353` uses `ttlMs <= 0 || (nowMs - ...) < ttlMs`, so passing `ttlMs: 0` behaves as "infinite TTL" rather than "expired".

### 3. The two deliberate refusals
- **7 `anim-film` entries with `movie=0, tv(isAnim)>=1`:** **Agree completely.** Verified all 7 entries in the cached `anim-film-*.htm` pages: **all 7** have `year: null` in the index, and even with detail-page years, *Tarzan e Jane* (2002 film vs 2017 `tv:69450`) and *Il gatto col cappello* (1971 special vs 2010 `tv:32896`) are wrong-era collisions, while *Space Adventure Cobra* (1982 film vs 1982 `tv:8880`) and *Pippi Calzelunghe* (1997 film vs 1997 `tv:10748`) share the **exact same year** as the TV series. A year-gated TV fallback would still mis-attribute those TV series.
- **21 `anim-film` entries whose TMDB movie lacks genre `16`:** **Agree completely.** Verified all 21 entries: ~18 are live-action homonyms (*Transformers* 2007, *Piccole donne*, *Padre Pio* 2022, *Il paradiso può attendere* 1978, *Kamasutra* 1997, *I tre moschettieri*, *Ventimila leghe sotto i mari* 1916, *La spada magica* 1962, *Anna dei miracoli*, etc.) and only ~3 are live-action/puppet hybrids (*Dark Crystal*, *Doggy Style*, *Bécassine !*). Relaxing `isAnim` would cause ~17+ high-visibility live-action false positives.

### 4. Non-Latin titles (9,287 records)
- **Conclusion is sound.** Verified directly on `.cache/tmdb/movies.parquet` and `tv.parquet`: **9,287** records have `normBase === ''` (`7,234` movies, `2,053` TV; `551` have `title_en`/`name_en`; `0` have `original_language = 'it'`), while **0** of 27,393 AG index entries have empty `normBase` (all AG titles are Latin-script Italian/romanized).
- Verified the `title_en` experiment directly: matching those 551 `title_en`/`name_en` values against AG keys yields **34** hits, nearly all false cross-language collisions (*Noise* `ko` 2025 vs *Noise* US, *Psycho* `ta` 2020 vs Hitchcock, *Wanted* `hi` 2009 vs *Wanted* 2009, *Baby* `te` 2023, *Crash* `ko` 2024, *Turbo* `ml` 2024, *Remember* `ko` 2022, *Master* `ta` 2021, *Invasion* `fa` 2017).
- `movies.parquet` / `tv.parquet` do **not** store `alternative_titles`, so an offline `alternative_titles` comparison is not possible without API calls — which is already what `--resolve-ids` (`src/resolver.js`) does safely (checking `title`, `original_title`, and `alternative_titles` with exact year + type checks).

### 5. Regressions in `match.js` second pass
- Checked `disambiguatePool` and `matchCatalog` precedence: no regressions observed on the real catalog. Coverage improved cleanly from first pass (`28,068` rows / `24,696` `true` → `28,110` rows / `24,717` `true`; non-anim ≥1000 votes `3,781 → 3,783`), and all 5 spot checks behave as expected.
- Only structural flaw introduced/left in `match.js` is `dirMatches` bypassing `yearConflict` at `match.js:526-532` and `buildCatalogRecord` (`match.js:262-263`) using `String(o.production_companies)` / `String(o.directors)` (which coerces JS arrays into `"[object Object]"` if callers don't pre-serialize to JSON strings).

### 6. Tests (119 → 124)
- **Covered by the 5 new tests + `parse.test.js` update:**
  1. `indici.test.js:402-443`: end-to-end `anim-film.htm → anim-film-1..7.htm` hub routing + `parseIndexPage`.
  2. `indici.test.js:284-400`: `fetchDetailPage` `!res.ok`, `< minBytes`, network throw, `fallbackDirs`, negative cache, `forceRefresh`.
  3. `cli.test.js:72-179`: CLI step 4b (`href` dedup), zone dedup on `film`/`anim-film` overlap, `original_language='it'` merge + `promotedFromNull` in `meta.json`.
  4. `match.test.js:560-611`: *I musicanti di Brema* (1997) `year_mismatch` → `fuzzy_strict` regression.
  5. `match.test.js:613-737`: `qualifierHint` (`Pinocchio (Disney)`), non-Latin directors (`Blame!`), 3 homonyms (`Tre Omonimi` / `Luca` vs `John Lucas`), `parseIsAnim` boundary (`id: 160`).
  6. `parse.test.js:102-142`: `qualifierHint`, `(YYYY)/(The)/(Disney)` order, multi-`PRODUZIONE:` in `parseDetailMeta`.
- **Still untested:**
  - `src/stremio/meta.js` (`isMetaDubbed`) + `src/api/stremio.js` (`itaCacheBadge`) with `original_language='it'`.
  - `scripts/erdb-builder/dump-list.js` and `diff.js`/`push-diff-in-coda.js` interaction with `original_language='it'` + `ita: true`.
  - `src/stremio/badges.js` with Trakt / Watchlist items lacking `original_language`.
  - `loadCatalogFromParquet` (`match.js:328-401`) has no automated unit test.
  - `directorsMatch` with `yearConflict = true` (`match.js:526-532`) and `--detail-limit`/`--detail-zones` in `cli.test.js`.

---

## Findings Ranked by Severity

### Blocker
1. **`src/stremio/meta.js:313-329, 505`, `src/clients/tmdb.js:752-755`, `src/api/stremio.js:229` — `isMetaDubbed` still reads `ita: true` as «doppiato» and ignores `original_language = 'it'`**
   - **Wrong:** Despite `src/catalog/itaAnnotations.js:8-9` stating that "`badges.js` e `meta.js` lo spengono sulle opere italiane", `src/stremio/meta.js` was never modified. `isMetaDubbed` (`meta.js:313-329`) returns `true` for all 4,575 Italian-origin titles, `metaHandler` (`meta.js:505`) deletes `meta._originalLanguage` before caching `meta_v2`, and `getTmdbMetaDetails` (`src/clients/tmdb.js:752-755`) only sets `_originalLanguage` on anime series. Consequently, `src/api/stremio.js:229` passes `itaCacheBadge: true` to `sanitizeCatalogMeta` and serves `_ITA` posters on detail pages for Italian originals.
   - **Fix:** Attach `original_language` (or preserve `_originalLanguage`) in `getTmdbMetaDetails`, `getDuckDbMetaDetails`, and `meta_v2` cache, and return `false` in `isMetaDubbed` when `original_language === 'it'` (plus add a regression test in `tests/itaBadgeOriginaleItaliano.test.js`).

2. **`scripts/erdb-builder/dump-list.js:74, 125`, `scripts/erdb-builder/dump-list-anime.js:194`, `services/doppiaggi-source/src/diff.js:61-64`, `scripts/push-diff-in-coda.js:228-238` — Poster prefill and diff queue still emit `badge: 'ITA'` for all `ita: true` including `original_language = 'it'`**
   - **Wrong:** Both `dump-list.js` (`SELECT id, ita ...` → `if (row.ita === true) entry.badge = BADGE_ITA;`) and `diff.js` → `push-diff-in-coda.js` treat `ita: true` as «build an `_ITA` poster». Once deployed/rebuilt, ~3,990–4,575 native Italian films and series will be queued and rendered with `_ITA` posters in `/erdb-poster/`, wasting build work and triggering Blocker #1 on detail pages.
   - **Fix:** In `dump-list.js`, project `original_language` (when present) and omit `BADGE_ITA` when `original_language === 'it'`; in `push-diff-in-coda.js` (or `diff.js` / `cli.js`), exclude `original_language === 'it'` items from `badge: 'ITA'` poster generation events.

### Major
3. **`src/stremio/badges.js:144-145`, `src/clients/trakt.js:322-386`, `src/stremio/providers/WatchlistProvider.js:233-273` — Trakt and non-kids Watchlist cards omit `original_language`, leaking `ITA` badges onto Italian originals**
   - **Wrong:** `badges.js:144-145` relies on `item?.original_language || item?._originalLanguage` to suppress `ITA` on Italian originals. `enhanceTraktItem` (`src/clients/trakt.js:341-385`) never copies `original_language` (even when calling TMDB at line 359), and `WatchlistProvider` (`WatchlistProvider.js:233-273`) returns bare library items without `original_language` when `kidsMode` is `false`.
   - **Fix:** Populate `original_language` in `enhanceTraktItem` (from TMDB enrich response) and in `WatchlistProvider` / `badges.js` (or resolve `original_language === 'it'` IDs via a lightweight set/DuckDB lookup in `applyPostCacheBadges` if `original_language` is missing).

### Minor
4. **`services/doppiaggi-source/src/match.js:526-532` — `dirMatches` ignores `yearConflict`**
   - **Wrong:** `hintMatches` checks `&& !yearConflict` (`match.js:520`), whereas `dirMatches` (`match.js:528`) returns `hit` even when `yearConflict` is `true`, allowing a director surname+initial match to link an AG entry to a remake by the same director in a conflicting year.
   - **Fix:** Guard `if (dirMatches.length === 1 && !yearConflict)` (or require exact/margin year when `ag.year` is known and candidates have years).

5. **`services/doppiaggi-source/src/match.js:135, 596-599` — `qualifierHint` drops 2-char tokens and falls back unconditionally to `baseCands` when `> 1`**
   - **Wrong:** `t.length >= 3` skips short qualifiers like `(TV)` or `(2)`; and when `baseCands.length > 1` and `hinted.length === 0`, `cands = baseCands; lookupKey = ag.baseKey` runs disambiguation on all `baseCands` without the qualifier.
   - **Fix:** Allow 2-char alphanumeric qualifiers when non-stopword (or keep `baseKey` fallback conservative when `hinted.length === 0` and `ag.year === null`).

6. **`services/doppiaggi-source/src/indici.js:342, 353` — `ttlMs <= 0` treated as "never expires"**
   - **Wrong:** `(ttlMs <= 0 || (nowMs - stat.mtimeMs) < ttlMs)` makes `ttlMs: 0` cache forever instead of expiring immediately.
   - **Fix:** Use `ttlMs < 0` for "no expiry" and `ttlMs === 0` for immediate expiry.

7. **`services/doppiaggi-source/src/match.js:262-263, 328-401` — `buildCatalogRecord` `String()` coercion on arrays & untested `loadCatalogFromParquet`**
   - **Wrong:** `String(o.directors)` / `String(o.production_companies)` produces `"[object Object]"` if a caller passes a JS array rather than a JSON string; `loadCatalogFromParquet` has no dedicated unit test.

### Nit
8. **`services/doppiaggi-source/cli.js:155-191`** — `--detail-limit` and `--detail-zones` are implemented in `parseArgs` (`cli.js:138-143`) but undocumented in `printHelp()`.
9. **`services/doppiaggi-source/src/parse.js:218-240`** — `META_END_LABELS` requires `:` immediately after `DISTRIBUZIONE`, so `"DISTRIBUZIONE IN ITALIA:"` relies on the 120-char slice cap rather than `endBound`.

---

## What Must Happen Before the Production Deploy

1. **Fix the open Blocker/Major consumer gaps first:**
   - Update `src/stremio/meta.js` (`isMetaDubbed` + preserve `original_language` across `getTmdbMetaDetails`, `getDuckDbMetaDetails`, and `meta_v2` cache).
   - Update `scripts/erdb-builder/dump-list.js` and `services/doppiaggi-source/src/diff.js` / `scripts/push-diff-in-coda.js` so `original_language = 'it'` titles do not prefill or queue `_ITA` posters.
   - Ensure `original_language` is present on Trakt (`src/clients/trakt.js`) and non-kids Watchlist (`src/stremio/providers/WatchlistProvider.js`) items (or resolved before `badges.js` checks `lingua === 'it'`).
2. **Rebuild Parquet (`movies.parquet` & `tv.parquet` / `catalog.duckdb`) via TMDB daemon / `scripts/convert_to_parquet.js`:**
   - In production, `ita_annotations.jsonl` must be regenerated against `master_movies.jsonl` + `master_tv.jsonl` and then materialized into `movies.parquet` / `tv.parquet` via `convert_to_parquet.js` before `F.onlyIta` (`src/indice/filters.js:95`) will reflect the fixed animation and Italian-original rows.
3. **Verify `CAP_CAMBI` and first-run poster diff (`diff.js` & `push-diff-in-coda.js`):**
   - `CAP_CAMBI` in `services/doppiaggi-source/src/diff.js:48` is already raised to `20000`. Once Italian originals are excluded from poster `ITA` diff events, the first real production run will emit ~1,500 legitimate animation poster rebuilds (instead of ~5,500) via `push-diff-in-coda.js` into the Redis poster queue.
4. **Catalog & meta cache invalidation / rollout:**
   - Existing Redis/RAM `meta_v2` cache entries (TTL 14 days for movies, 6h for series) and catalog cache entries (TTL 14 days for stable catalogs) without `original_language` should either be flushed/version-bumped (`BADGE_CATALOG_VERSION` / `meta_v2` -> `meta_v3`) or allowed to age out; otherwise Italian-original cards served from warm cache without `original_language` will keep showing `ITA` badges until TTL expiry.
   - Note that `services/doppiaggi-source/.cache/details/` (24 files) should be seeded or allowed one cold pass (`detailLimit=50` × 800ms ≈ 40s + network, within service budget).
