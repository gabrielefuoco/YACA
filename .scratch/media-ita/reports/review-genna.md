# Code Review: `services/doppiaggi-source/` (Italian-Dubbing & Animation Fix)

**Verdict:** **DO NOT SHIP**  
**Scope reviewed:** `git diff services/doppiaggi-source/` (`cli.js`, `src/indici.js`, `src/parse.js`, `src/match.js`, `src/writer.js`, and `tests/`), runtime consumers (`src/catalog/itaAnnotations.js`, `src/stremio/badges.js`, `src/stremio/meta.js`, `src/stremio/formatters/StremioFormatter.js`, `src/indice/filters.js`, `services/tmdb-daemon/tmdbIngestPolicy.js`), and generated artifacts in `.cache/tmdb/`.

---

## Independent Verification & Measurements

### Test runs
- `services/doppiaggi-source`: `node --test` → **119/119 passed**, 0 failed.
- Runtime consumers: `npx jest tests/itaAnnotations tests/itaAnnotationsSingleFlight tests/animeAllCatalogsDubbedBadge` → **3/3 suites, 22/22 tests passed**.
- Ingest policy: `node --test services/tmdb-daemon/tests/visibilityThresholds.test.js` → **6/6 passed**.

### DuckDB measurements (`.cache/tmdb/ita_annotations.jsonl` joined to `movies.parquet` & `tv.parquet`)
| Metric | Measured | Notes |
|---|---:|---|
| Total rows in `ita_annotations.jsonl` | 28,068 | 24,696 `true`, 3,372 `null`, 0 malformed, 0 dupes, strictly sorted `(t, id)` |
| Animation films ≥1000 votes (`ita=true`) | **408 / 462 (88.3%)** | 2 `ita=null`, 52 absent (`false`) |
| Non-animation films ≥1000 votes (`ita=true`) | **3,781 / 4,533 (83.4%)** | 368 `ita=null` |
| Top 32 English-original Disney/Pixar animation films | **32 / 32 (100%)** | All named classics in `spec.md` (`Biancaneve`, `Aladdin`, `Il re leone`, `Toy Story`, `Shrek`, etc.) are `ita=true` |
| Japanese animation films ≥1000 votes | **67 / 74 (90.5%)** | 7 absent (e.g., *Evangelion 1.11 / 2.22* vs AG `1.01 / 2.0`, *Final Fantasy VII: Advent Children*, *Slayers*) |
| Italian originals (`original_language='it'`) | **4,311 / 4,311 movies (100%)**, **264 / 264 TV (100%)** | `inspectMerge(agRows, itRows)`: **3,861 added**, **129 `null`s promoted to `true`**, 585 already `true` |

Meta & diff files:
- `.cache/tmdb/ita_annotations.meta.json`: `rows: 28068`, `true: 24696`, `null: 3372`, `source: "antoniogenna.net/doppiaggio ∪ anime_airing_state ∪ original_language=it"`.
- `.cache/tmdb/ita_annotations.diff.json`: `primoGiro: true`, `cambiati: 0` (expected in this dev environment because `ita_annotations.jsonl` did not previously exist on disk).

---

## Review Answers (1–7)

### 1. Correctness of the fix
- **Routing (`indici.js:38-39`):** Adding `'anim-film.htm'` and `'anim-film-1.htm' .. 'anim-film-6.htm'` to `KNOWN_PAGES.anim` fixes the real root cause. Inspection of the cached HTML confirms `anim-film.htm` is an intermediate hub linking only to `anim-film-1..6.htm` (and site navigation/excluded `speciali/`), while `anim-film-1..6.htm` hold **1,487 entries** (`1,465` unique `href`s, of which **1,458 do not appear** in `film-1..24.htm` or `anim-1..24.htm`).
- **Parsing & Zone Mapping (`parse.js:109-129, 140-142`):** `normalizeZoneName` maps `anim-film-1..6.htm` → `'anim-film'`, `zoneToType` maps `'anim-film'` → `'movie'` (while keeping `anim` → `'series'` and `film-mini` → `null`), and `isAnimZone` is `true` for both `anim` and `anim-film`.
- **Where it only works partially / by accident:**
  - `anim-film` contains **7 entries** that exist on TMDB only as TV/OVA entries (e.g. *Halo: The Fall of Reach*, *Lego Hero Factory*, *Space Adventure Cobra*) — `zoneToType('anim-film') === 'movie'` drops them via `filterCandidates`.
  - `anim-film` contains **21 entries** whose TMDB movie lacks genre `16` (*Dark Crystal*, *Doggy Style - Quei bravi randagi*, *Bécassine !*) — `isAnim === true` drops them (while beneficially preventing false positives like *Padre Pio (2022)* and *Piccole donne (2019)*).
  - `cli.js:266` deduplicates by `${entry.href}|${entry.key}|${entry.year ?? ''}|${entry.type ?? ''}` **without `isAnimZone`**. Because `ZONES` processes `film` before `anim`, the 6 `href`s in both `film` and `anim-film` (e.g. *Bubble*, *Elysium*) silently keep `isAnimZone: false`.
  - `anim-film.htm` itself is still fetched into `indexPages` even though `KNOWN_PAGES.anim` hardcodes `1..6` instead of dynamically discovering sub-pages from `anim-film.htm`.

### 2. Generalisation vs overfitting
- **Overfitted pieces:**
  - `STUDIO_HINT_RE = /\s*\((disney)\)\s*$/i` (`parse.js:13`) is literally single-studio hardcoding. Across all **27,327** AG entries, it matches **1** entry (`Pinocchio (Disney)`, `R_studio_hint: 1` in `last-run.json`), while other real parentheticals in `anim-film` and `film` (`(Consegne a domicilio)`, `(Il sottomarino giallo)`, `(Adam Sandler)`, `(Komasa, 2025)`, `(TV)`) remain unhandled and fail exact lookup. Also, `companies.includes('disney')` matches non-Disney films distributed by `The Walt Disney Company (Japan)` (e.g., Studio Ghibli on TMDB).
  - Step 4b (`cli.js:307-331`) is scoped exclusively to `zone === 'anim-film'` + `R4_unresolved_homonym` + `.slice(0, 50)`, leaving **1,310** other `R4_unresolved_homonym` entries (`1,042` in `film`, `144` in `telefilm`, `92` in `film-mini`, `20` in `anim`, `8` in `film-corti`, `4` in `soap`) untouched, as well as `19` `main_prefix_ambiguous`/`fuzzy_strict_ambiguous` entries in `anim-film`.
- **Edge cases asked:**
  - **Japanese animation title:** 67/74 (≥1000 votes) match, largely via Italian title matching + `isAnim=true`. Failures occur on versioned/numeral differences (*Evangelion: 1.11* vs AG `1.01`), missing AG entries (*Final Fantasy VII: Advent Children*), series-vs-film zone splits (*Slayers*), and **non-Latin TMDB director names**: *Blame!* (`tmdb:movie:409421`) has `directors` `"瀬下寛之"` on TMDB vs `"Hiroyuki Seshita"` on AG, so `normBase(c.directors)` produces `""` and `R_director` fails to resolve the 2017 homonym.
  - **Title with a year in parentheses:** `YEAR_RE = /\s*\((\d{4})\)\s*$/` strips trailing `(YYYY)` as a disambiguation year. If the title itself ends in `(YYYY)` without a separate AG disambiguation year, AG's `key` loses the year while TMDB's `key` keeps it; if `(YYYY)` precedes `(The)` or `(Disney)`, e.g. `Title (1995) (The)`, `YEAR_RE` misses it because it runs before `ARTICLE_RE`; if AG has `(Author, 2025)` (observed in `film`), `YEAR_RE` fails. Furthermore, `match.js:430-433` immediately returns `no_candidate_in_db` whenever `ag.year` is >1 year away from all candidates, aborting *before* `directors`/`studioHint`/`byMainKey`/`fuzzy_strict` can run (this caused *I musicanti di Brema* 1997 to drop from `null` to `no_candidate_in_db` instead of matching *La banda del rock - I musicanti di Brema (1997)*).
  - **Homonym with three entries:** `disambiguatePool` narrows candidates sequentially (`year` → `studioHint` → `directors` → `type`). However, `resolveByYearWithMargin` returns immediately on a single `±1` year match without consulting `directors`/`studioHint`; and `match.js:445-451` matches directors via `dirTokens.some((w) => cd.includes(w))` for `w.length >= 4`, meaning a shared first name like `"John"` or substring like `"luca"` inside `"lucas"` can falsely pick 1 of 3 candidates.
  - **Title with non-Latin script:** `normBase` (`parse.js:44-53`) strips everything outside `[a-z0-9\s]`. In `movies.parquet` (`7,235` titles) and `tv.parquet` (`2,053` titles) with no ASCII alphanumeric chars, `rec.key` is `""` and `loadCatalogFromJsonl`/`loadCatalogFromParquet` drop them entirely (except `original_language === 'it'`, of which there are `0` in Parquet).

### 3. Cost and politeness
- **Index pages:** `KNOWN_PAGES` increased from 81 to **87** pages (+6 `anim-film-1..6.htm`). With 4-way rotation (`Math.ceil(87/4)`), normal runs refresh **22** pages/run (up from 21) at 800 ms/req (~18 s + network; ~70 s cold).
- **Detail pages (`fetchDetailPage` in `indici.js:309-351`, called from `cli.js:307-326`):**
  - **Additional requests:** Currently **24** detail pages for `anim-film` homonyms (cached in `services/doppiaggi-source/.cache/details/`), capped at `.slice(0, 50)` in `cli.js:310`.
  - **Worst-case time:** With the current cap of 50, `50 × 800 ms = 40 s` + network (~55–75 s). If the `zone === 'anim-film'` filter and `.slice(0, 50)` cap were removed across all 1,334 `R4_unresolved_homonym` entries, cold cost would be `1,334 × 800 ms = ~18 min` delay alone (~25–30 min total).
  - **Caching / resumability / double-fetch:** Successful responses (`>= 300` bytes) are written atomically to `<cacheDir>/details/<safeName>` and reused on resume. **However**, `fetchDetailPage` has **no TTL**, **ignores `opts.forceRefresh`**, has **no negative cache** for 404/short responses (`< 300B`), and `cli.js` does not deduplicate `animHomonyms` by `entry.href` before fetching. If two `animHomonyms` entries share an `href` and the fetch fails (`!res.ok` or `< 300B`), it **re-fetches the same URL in the same run and on every subsequent run**.

### 4. Non-regression, contract by contract
- **NDJSON contract (`{"t","id","ita":true|null}`, absent = `false`, key `(t, id)`):** **PASS** (verified on all 28,068 lines of `.cache/tmdb/ita_annotations.jsonl`: 0 bad lines, 0 dupes, strictly sorted).
- **Merge precedence (`true > null > assente`):** **PASS** in `annotations.js` (`mergeAnnotationRows` unchanged and tested). Note semantic impact of merging `original_language='it'` into `true` in §5.
- **`writer.js` guard (>2% drop blocks overwrite):** **PASS** (`writer.js` logic untouched; only doc comment changed).
- **`src/catalog/itaAnnotations.js` consumers:** **PASS** functionally (`itaAnnotations`, `itaAnnotationsSingleFlight`, `animeAllCatalogsDubbedBadge` Jest suites all pass, `isDubbed`/`allowTypeFallback`/never-throws intact), **subject to semantic shift in §5**.
- **`services/tmdb-daemon/tmdbIngestPolicy.js` Italian floor exception:** **PASS** (`visibilityThresholds.test.js` 6/6 pass). `shouldKeepTmdbRecord` already granted `ITALIAN_VOTE_FLOOR = 3` to `originalLanguage === 'it'` via `italian_floor` before checking `itaDubbedIds` (`dubbed_floor`); note that `tmdbDumpClient.filterDailyExportStream` also keeps `itaDubbedIds` below popularity `1.0`, so Italian-origin low-popularity titles now also bypass the `1.0` export filter.

### 5. The new semantics (`original_language='it'` → `ita: true`)
- **Where it happens:** `extractItalianOriginalRows` (`match.js:329-354`) merged in `cli.js:368, 389-393` (and documented in `writer.js:23-27`).
- **Overwriting legitimate `null`s:** **YES — 129 `null`s overwritten.** Examples verified in DuckDB: *La vita è bella* (`tmdb:movie:637`), *Pinocchio* (2019, `tmdb:movie:413518`), *8½* (`tmdb:movie:422`), *Django* (`tmdb:movie:10772`), *Diabolik* (`tmdb:movie:593395`).
- **Silent shift from «doppiato» to «in italiano»:** **YES.** All consumer code (`src/catalog/itaAnnotations.js:3,7,175`, `src/stremio/meta.js:311`, `src/stremio/badges.js:139`, `src/stremio/formatters/StremioFormatter.js:20,261`, `src/indice/filters.js:91-95`) still treats `ita: true` as **«doppiato»**. Every Italian film/series (4,575 titles) will now get the `ITA` ("doppiato") poster badge, and on first production deploy `ita_annotations.diff.json` will emit ~4,000+ `diventatiDoppiati` events (approaching `CAP_CAMBI = 5000` in `diff.js:46`).
- **Consumer follow-up needed:** **Yes.** Either revert `original_language='it'` out of `ita_annotations.jsonl` and evaluate `("ita" IS NOT FALSE OR "original_language" = 'it')` in `src/indice/filters.js` (`F.onlyIta`) as designed in `.scratch/media-ita/spec.md:109`, OR explicitly update all consumers (`itaAnnotations.js`, `StremioFormatter.js`, `meta.js`, `filters.js`) to redefine `ita` / `ITA` badge as «in italiano» and accept the one-time poster-cache regeneration.

### 6. Tests
- New tests in `indici.test.js`, `parse.test.js`, and `match.test.js` mostly pin the **happy path**.
- **Covered well (pre-existing + updated):** writer >2% guard (`writer.test.js`), merge `null` precedence (`annotations.test.js`), index cache rotation (`indici.test.js` updated to 87 pages), TMDB resolver cache/budget (`resolver.test.js`).
- **Missing / gaps:**
  1. **Routing regression:** `indici.test.js:47-55` only asserts `KNOWN_PAGES` array length (`87`), not an end-to-end `fetchAllIndices` + `parseIndexPage` flow where `anim-film.htm` is an intermediate hub pointing to `anim-film-1..6.htm`.
  2. **`fetchDetailPage` error/retry/cache paths:** `indici.test.js:256-282` only tests `ok: true` (>=300B) then `offline: true`; no tests for `!res.ok`, `< minBytes`, network errors, or `fallbackDirs`.
  3. **`cli.js` step 4b & `original_language='it'` merge:** `cli.test.js` only tests `parseArgs`; zero tests for detail enrichment re-matching or `italianOriginalRows` overwriting `null`s.
  4. **`match.js` & `parse.js` new paths:** no test for `studioHint` inside `matchCatalog`, `loadCatalogFromParquet`, `parseDetailMeta` with missing/multiline fields, or non-Latin `directors`.

### 7. Other smells
- **Broken summary stats in `cli.js:442-448, 556-566`:** Prints `finalRows.length` (post-`original_language='it'`) alongside `mergeStats.mergedTrue` and `mergeStats.mergedNull` (pre-`original_language='it'`), and merges `identitaRisolte` *after* the summary and outside `sourceDesc`.
- **Non-enumerable array property (`match.js:215-217, 312-314, 347-352`):** `_extraItalianOriginals` attached to an `Array` is silently lost on any `.filter()` / `.slice()` / `[...arr]`.
- **Silent `catch (_)` blocks:** `indici.js:327, 348` (`fetchDetailPage` swallows network/parse errors with no warning), `match.js:206, 229`, `cli.js:68`.
- **Formatting / stray collapses:** `cli.js:51` (`DEFAULT_OUTPUT_PATH` + `HEARTBEAT_FILE` on one line) and `cli.js:90` (`fallbackDirs` + `moviesPath` on one line).

---

## Findings Ranked by Severity

### Blocker
1. **`services/doppiaggi-source/src/match.js:329-354`, `services/doppiaggi-source/cli.js:368,389-393`, `services/doppiaggi-source/src/writer.js:23-27` — Overloading `ita: true` with `original_language='it'` breaks the «doppiato» contract and overwrites 129 legitimate `null`s**
   - **Wrong:** Forces `ita: true` onto all 4,575 Italian-origin titles in `ita_annotations.jsonl`, promoting 129 ambiguous AG `null`s (*La vita è bella*, *Pinocchio* 2019, *8½*, *Django*, *Diabolik*) to `true`, applying the «doppiato» `ITA` poster badge to native Italian works (`itaAnnotations.isDubbed`, `StremioFormatter.js`, `meta.js`, `filters.js`), and generating ~4,000+ `diventatiDoppiati` poster-diff events on rollout.
   - **Proof:** DuckDB check on `.cache/tmdb/ita_annotations.jsonl` (`4311/4311` Italian movies & `264/264` Italian TV are `ita: true`); `inspectMerge(agRows, itRows)` → `addedRows: 3861, promotedRows: 129`.
   - **Fix:** Remove `extractItalianOriginalRows` from `doppiaggi-source` and handle «in italiano» in `src/indice/filters.js` (`"ita" IS NOT FALSE OR "original_language" = 'it'`) per `.scratch/media-ita/spec.md:109` (or, if `ITA` badge on Italian originals is explicitly wanted, separate the flag from `isDubbed` and update all consumers together).

### Major
2. **`services/doppiaggi-source/src/parse.js:186-194` & `services/doppiaggi-source/src/match.js:444-457` — Fragile `parseDetailMeta` regexes and substring `directors` matching**
   - **Wrong:** `PRODUZIONE:\s*([^]*?)\b(19\d{2}|20\d{2})\b` spans across the whole page if `PRODUZIONE:` omits a year; `REGIA:` terminator omits labels like `CAST`/`DOPPIAGGIO`/`ANNO`; `dirTokens.some((w) => cd.includes(w))` matches first names (`"john"`) and substrings (`"luca"` in `"lucas"`); and non-Latin TMDB director names (*Blame!* `"瀬下寛之"`) yield empty `normBase`. Also `match.js:420-433` exits with `no_candidate_in_db` before trying `directors`/`studioHint`/`byMainKey`/`fuzzy_strict` when `ag.year` is ≥2 years off.
   - **Proof:** `Blame!` (`tmdb:movie:409421`) failed `R_director` despite cached `film1__blame.htm` having `Hiroyuki Seshita`; *I musicanti di Brema* (`film__imusicantidibrema.htm`) dropped from `null` to `no_candidate_in_db` at line 432.
   - **Fix:** Bound `PRODUZIONE:` and `REGIA:` extraction to the metadata line/header block; require full surname/multi-token match (word boundaries, not `.includes` on first names); and let `directors`/`studioHint` participate before failing to `no_candidate_in_db` on `ag.year` mismatch.

3. **`services/doppiaggi-source/cli.js:307-331` & `services/doppiaggi-source/src/indici.js:309-351` — Detail-page fetch lacks `href` dedup, TTL/`forceRefresh`, negative caching, and generalizes poorly**
   - **Wrong:** Hardcoded `zone === 'anim-film'` + `.slice(0, 50)` ignores 1,310 homonyms in other zones and truncates silently past 50; `fetchDetailPage` has no TTL, ignores `opts.forceRefresh`, swallows errors silently, and does not cache failures (`!res.ok` / `< minBytes`), so duplicate `href`s or recurring runs re-hit `antoniogenna.net` for broken pages.
   - **Proof:** Code inspection (`cli.js:307-318`, `indici.js:318-350`); `indici.test.js:256-282` only tests `ok: true` + `offline: true`.
   - **Fix:** Deduplicate `href`s before fetching, add TTL + `forceRefresh` + short-lived negative cache (or in-run `Set` of attempted `href`s) + error logging, and expose `--detail-limit` / zone configuration cleanly.

4. **`services/doppiaggi-source/src/match.js:372,407-409` & `services/doppiaggi-source/cli.js:266` — `hasGenreMeta` drops records missing `genres`, and `dedupKey` drops `isAnimZone`**
   - **Wrong:** `hasGenreMeta` is true if *any* record has `genres`, causing `c.isAnim === true` to reject records where `c.isAnim === undefined` in mixed catalogs. In `cli.js:266`, `dedupKey` omits `isAnimZone`, so the 6 `href`s shared between `film` and `anim-film` lose `isAnimZone: true`.
   - **Proof:** Measured 6 `film`/`anim-film` `href` overlaps (*Bubble*, *Elysium*, etc.) where `film` runs first in `ZONES` and blocks `anim-film` in `agMapByKey`.
   - **Fix:** Filter `c.isAnim !== false` when `c.isAnim === undefined` (or check `typeof c.isAnim === 'boolean'` per candidate), and preserve `isAnimZone` on `agMapByKey` merge.

5. **`services/doppiaggi-source/src/parse.js:13` & `services/doppiaggi-source/src/match.js:520-534` & `tests/` — Single-title `STUDIO_HINT_RE`, unguarded `byMainKey`, and missing behavior tests**
   - **Wrong:** `STUDIO_HINT_RE` only matches `(disney)` (1 hit out of 27,327 AG entries), leaving other parentheticals broken; `byMainKey` can attribute an un-subtitled AG entry (`year: null`) to a lone subtitled sequel if the base film is missing from TMDB; tests lack coverage for `cli.js` step 4b, `fetchDetailPage` error/negative paths, `loadCatalogFromParquet`, `studioHint` matching, `parseDetailMeta` edge cases, and `anim-film` routing regression.
   - **Proof:** `last-run.json:27` (`"R_studio_hint": 1`), `parse.test.js`/`indici.test.js`/`match.test.js`/`cli.test.js`.
   - **Fix:** Generalize parenthetical studio/subtitle handling (or remove single-studio regex in favor of detail-page disambiguation), guard `main_prefix_single` against obvious mismatches, and add unit/integration tests for all new paths and error branches.

6. **`services/doppiaggi-source/cli.js:442-448, 556-566` — Summary stats and `sourceDesc` are internally inconsistent**
   - **Wrong:** Summary prints post-`original_language='it'` `finalRows.length` alongside pre-`original_language='it'` `mergeStats.mergedTrue`/`mergedNull`, omits final totals when `animeRows.length === 0`, and merges `identitaRisolte` after logging and without updating `sourceDesc`.
   - **Proof:** `last-run.json` + `cli.js:445-447` (`20706 + 3501 != 27851`).
   - **Fix:** Compute and log `finalRows` `true`/`null` counts after all merges (including `identitaRisolte`).

### Minor
7. **`services/doppiaggi-source/src/match.js:215-217, 312-314, 347-352`** — Non-enumerable `_extraItalianOriginals` property on `Array` is lost on `.slice()`/`.filter()`/`[...arr]`. (Pass a wrapper object or separate list if kept.)
8. **`services/doppiaggi-source/src/indici.js:38, 156`** — `anim-film.htm` is fetched only to sit unused because `KNOWN_PAGES.anim` hardcodes `anim-film-1..6.htm`; future `anim-film-7.htm` will be missed. (Discover `anim-film-*.htm` from `anim-film.htm` via `extractLetterPages`.)
9. **`services/doppiaggi-source/src/match.js:65`** — `parseIsAnim` checks `s.includes('"id": 16')` without a delimiter/boundary (`"id": 160` would match). (Use `/\"id\"\s*:\s*16\b/` or `JSON.parse`.)

### Nit
10. **`services/doppiaggi-source/cli.js:51, 90`** — Two declarations/fields collapsed onto single lines (`DEFAULT_OUTPUT_PATH`/`HEARTBEAT_FILE`, `fallbackDirs`/`moviesPath`).
11. **`services/doppiaggi-source/src/indici.js:327, 348`** — Bare `catch (_) {}` suppresses diagnostic context on detail fetch failures.

---

## Second-Pass Checklist
1. Remove `original_language='it'` injection from `doppiaggi-source` (restore `ita: true` = «doppiato», or coordinate a schema/consumer migration across `itaAnnotations.js`, `StremioFormatter.js`, `meta.js`, `filters.js` and handle the ~4k poster diff).
2. Fix `parseDetailMeta` regex scoping and `match.js` `directors` matching (word boundaries, multi-token/surname check, don't short-circuit `no_candidate_in_db` before `directors`/`studioHint`).
3. Harden `fetchDetailPage` (`href` dedup, `forceRefresh`/TTL, negative/in-run failure cache, error logging) and replace hardcoded `anim-film` + `.slice(0, 50)` with explicit config.
4. Fix `hasGenreMeta` (`c.isAnim !== false` when `undefined`), `dedupKey` (`isAnimZone` preservation), and `cli.js` post-merge summary counts.
5. Add tests for `cli.js` step 4b, `fetchDetailPage` failure/404 paths, `loadCatalogFromParquet`, `parseDetailMeta` edge cases, `studioHint` in `matchCatalog`, and end-to-end `anim-film` routing.
