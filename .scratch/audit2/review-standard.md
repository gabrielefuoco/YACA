# Code Review: `git diff 0a752003..HEAD` against YACA Standards

**Scope**: `0a752003..HEAD` (7 commits, 141 files changed, +1,237 / -23,562 lines).
**Verification executed**:
- `npx jest tests/daemonLavoraSuStaging.test.js tests/tier2Index.test.js tests/ticket14CatalogFixes.test.js --no-coverage` -> 3 suites, 28 tests passed.
- `Push-Location frontend; npx tsc --noEmit; Pop-Location` -> exit 0.
- `git grep` across tracked files outside `.scratch/` for dangling references to all deleted scripts, components, routes, ops units, and `_archivio-v10`.

**Summary**: **2 blockers**, **9 should-fix**, **7 nits** (18 findings total).

---

## Blockers

### 1. [blocker] Deleted test covering active backup safety net (`ops/yaca-backup.sh`)
- **Location**: `tests/backupDumpRetry.test.js` (deleted in `526400ae`) vs `ops/yaca-backup.sh:1-139`
- **Standard violated**: Safety nets (backup recipes) are not dead code; every fix must keep a test that would fail if the defect returned.
- **Details**: Commit `526400ae` explicitly preserved `ops/yaca-backup.*` and `ops/yaca-dump-backup.*` as backup recipes, but deleted `tests/backupDumpRetry.test.js` alongside the removed `/api/admin/tmdb-dump/backup` stub and `scripts/analyze_presets.js`. `tests/backupDumpRetry.test.js` did not test the removed admin route — it executed `ops/yaca-backup.sh` directly with stub `mongodump`/`rclone` binaries to verify DNS `ESERVFAIL` retries and exit-code failure paths.
- **Concrete fix**: Restore `tests/backupDumpRetry.test.js` (`git checkout 0a752003 -- tests/backupDumpRetry.test.js`).

### 2. [blocker] `ops/yaca-doppiaggi.sh --health-check` blocked behind batch `flock` and exits `0` on contention
- **Location**: `ops/yaca-doppiaggi.sh:17-21,89-94` (and `docs/TIMER_DOPPIAGGI.md:96-100`)
- **Standard violated**: Operational correctness / non-silent failure (breaks the documented contract that `--health-check` can be queried at any time).
- **Details**: Commit `4daad4a4` placed `exec 9>/run/yaca-doppiaggi.lock` and `flock -w 300 9 || { echo "..."; exit 0; }` at the top of `ops/yaca-doppiaggi.sh`, before step 5 (`--health-check` at lines 89-94). Any `--health-check` call while a scrape run is in progress stalls up to 300 seconds behind the batch lock, and if the run exceeds 300 seconds the lock timeout exits `0` (false healthy) without ever reading `last-run.json`.
- **Concrete fix**: Handle `--health-check` before acquiring `/run/yaca-doppiaggi.lock` (or move the `flock` guard after step 5, right before step 6).

---

## Should-Fix

### 3. [should-fix] Boundary violations in `services/tmdb-daemon/tmdbDumpDaemon.js`: bypassing `src/indice/index.js`
- **Location**: `services/tmdb-daemon/tmdbDumpDaemon.js:83,99` (compared with `services/tmdb-daemon/tmdbDumpDaemon.js:120` and `src/indice/index.js:327,330`)
- **Standard violated**: `docs/INDEX.md:19` ("Regola dei Moduli e Confini": consumers must go through canonical module doors like `src/indice/`, never internals).
- **Details**: `tmdbDumpDaemon.js` already uses the canonical door `require('../../src/indice')` at line 120 (`rebuildAndSwap`) and line 468 (`parquetStats`), and `src/indice/index.js` already exports `tier2` (line 327) and `people` (line 330). Yet `buildTier2Index()` (line 83) requires `../../src/indice/tier2` directly and `buildPeopleIndexFile()` (line 99) requires `../../src/indice/people` directly.
- **Concrete fix**: Replace both direct internal imports with `const { tier2, people } = require('../../src/indice');` and call `tier2.buildTier2()` / `people.buildPeopleIndex()`.

### 4. [should-fix] `buildTier2Index()` swallows errors inside `convertAndReloadDuckDb()`, masking conversion failures from `phase: 'error'` / `--health-check`
- **Location**: `services/tmdb-daemon/tmdbDumpDaemon.js:81-90,127-137,525-531`
- **Standard violated**: Mirrors the defect targeted by `4daad4a4` (conversion failures must persist `phase: 'error'` so `--health-check` exits `1`).
- **Details**: `buildTier2Index()` catches all exceptions and logs only to `console.error` without rethrowing. If `buildTier2()` fails during `convertAndReloadDuckDb()` (line 127), `convertAndReloadDuckDb()` never enters its `catch` block (lines 131-137), resets `erroreDiConversione = null` (line 130), and lets `runTmdbDumpDaemon` write `phase: 'idle'` (line 527), causing `--health-check` to report `OK` despite a broken/stale Tier 2 search index.
- **Concrete fix**: Rethrow from `buildTier2Index()` (or propagate failure state to `erroreDiConversione` if Tier 2 failure should fail the health check, while keeping `people.db` explicitly soft-degrading if intended) and cover it with a unit test.

### 5. [should-fix] Missing behavioral tests for `accodaConversione`, `erroreDiConversione`, single-conversion `dailySync`, and `getPresets()` daily cache
- **Location**: `tests/daemonLavoraSuStaging.test.js:1-41`, `services/tmdb-daemon/tmdbDumpDaemon.js:148-178,428-433,521-531`, `src/catalog/presets.js:55-63`
- **Standard violated**: "Tests mirror behaviour: each fix leaves a test that would fail again if the defect returned."
- **Details**:
  1. `tests/daemonLavoraSuStaging.test.js` only reads source files via `fs.readFileSync` and matches regexes (`not.toMatch(/indice\.init\s*\(/)`, `!r.includes('tier2_titles.parquet')`). It does not exercise runtime behavior of `runTmdbDumpDaemon`, `dailySync`, or `accodaConversione`.
  2. No test verifies that `accodaConversione` serializes overlapping conversions and recovers after an error, that conversion errors keep `phase: 'error'` through `runTmdbDumpDaemon` so `--health-check` fails, or that `dailySync` + `runTmdbDumpDaemon` runs conversion once instead of twice.
  3. No test covers `getPresets()`'s new daily cache (`_cachePresets` in `src/catalog/presets.js:55-63`) — same object reference within the same UTC day and rebuild after UTC midnight.
- **Concrete fix**: Add behavioral Jest tests mocking daemon dependencies (`store`, `client`, `indice`) for queue serialization, `phase: 'error'` retention, and single conversion per sync; add a Jest test with `jest.useFakeTimers()` verifying `getPresets()` same-day caching and midnight rollover.

### 6. [should-fix] `ops/yaca-poster-eventi.service`: `flock -n` causes unit `failed` state on lock contention, and comment cites wrong timer interval
- **Location**: `ops/yaca-poster-eventi.service:34-36` vs `ops/yaca-poster-eventi.timer:8`
- **Standard violated**: Operational correctness & comments that lie.
- **Details**:
  1. `ExecStart=/usr/bin/flock -n /run/yaca-poster-eventi.lock ...` exits with status `1` when the lock is already held. With `Restart=no`, any normal overlap when a drain runs longer than 10 minutes marks `yaca-poster-eventi.service` as `failed` in systemd (unlike `ops/yaca-doppiaggi.sh:21`, which exits `0` on lock timeout, and contradicting lines 24-27 of the unit itself).
  2. The comment on line 34 states `Il timer e' da 5 minuti`, whereas `ops/yaca-poster-eventi.timer:8` schedules `OnCalendar=*-*-* *:00,10,20,30,40,50:00` (every 10 minutes).
- **Concrete fix**: Pass `-E 0` to `flock` (`flock -n -E 0 /run/yaca-poster-eventi.lock ...`) and update line 34's comment from `5 minuti` to `10 minuti`.

### 7. [should-fix] Dangling references to 6 deleted scripts in `.agents/skills/yaca-catalog-analyzer/SKILL.md`
- **Location**: `.agents/skills/yaca-catalog-analyzer/SKILL.md:18,25,27,34,44,50-52,55-56,58`
- **Standard violated**: Deletions must not leave dangling references (docs, imports, systemd units, scripts).
- **Details**: The skill instructs agents to execute and inspect scripts deleted in `526400ae` / `87b8c67b`: `scripts/analyze_presets.js`, `scripts/test_relevance_all_presets.js`, `scripts/fetch_catalogs.js`, `scripts/clear_caches.js`, `scripts/find_user.js`, and `scripts/migrate_library_itemid_null.js`.
- **Concrete fix**: Update `SKILL.md` to reference `scripts/qa/catalog-audit.js` and the admin endpoints (`GET /api/admin/metrics`, `POST /api/admin/system/flush`), removing the deleted scripts from the toolbelt.

### 8. [should-fix] Dangling references to deleted `ProfileManager.tsx` in `docs/FRONTEND.md`
- **Location**: `docs/FRONTEND.md:33,38,150`
- **Standard violated**: Deletions must not leave dangling references.
- **Details**: `frontend/src/components/dashboard/ProfileManager.tsx` was deleted in `0dd14538`, but `docs/FRONTEND.md` still renders `PM["ProfileManager.tsx"]` / `DashPage --> PM` in the Mermaid diagram (lines 33, 38) and links to `../frontend/src/components/dashboard/ProfileManager.tsx` in prose (line 150).
- **Concrete fix**: Remove `ProfileManager.tsx` from the Mermaid diagram and update line 150 to reference the active profile UI component/hook (`useProfiles.ts` / `Header.tsx`).

### 9. [should-fix] Dangling reference to deleted `scripts/qa/verifyTypeSelectors.js` in `docs/CATALOG_LOGIC.md`
- **Location**: `docs/CATALOG_LOGIC.md:81`
- **Standard violated**: Deletions must not leave dangling references.
- **Details**: `scripts/qa/verifyTypeSelectors.js` and its section in `docs/TESTING_UTILITIES.md` (`#verifytypeselectorsjs`) were both removed in `87b8c67b`, leaving a broken command and broken doc anchor in `docs/CATALOG_LOGIC.md:81`.
- **Concrete fix**: Replace the deleted script command and anchor in `docs/CATALOG_LOGIC.md:81` with the active Jest suite covering profile `typeSelectors`.

### 10. [should-fix] Dangling reference to deleted `scripts/qa/measure-cjk-titles.js` in `docs/DUCKDB_ARCHITECTURE.md`
- **Location**: `docs/DUCKDB_ARCHITECTURE.md:86`
- **Standard violated**: Deletions must not leave dangling references.
- **Details**: `scripts/qa/measure-cjk-titles.js` was deleted in `87b8c67b`, yet `docs/DUCKDB_ARCHITECTURE.md:86` still cites `(misurabile con scripts/qa/measure-cjk-titles.js)`.
- **Concrete fix**: Remove the `scripts/qa/measure-cjk-titles.js` reference (or mark it as removed to git history).

### 11. [should-fix] Lying documentation in `docs/PRESETS_DATE.md`: claims `getPresets()` recalculates on every call
- **Location**: `docs/PRESETS_DATE.md:17-22`
- **Standard violated**: Comments/docs that now lie (describe code that changed).
- **Details**: `docs/PRESETS_DATE.md:17-18` states `Tutte le date nascono in src/catalog/presets.js, dentro getPresets() (riga 44), calcolate **a ogni chiamata** di getPresets()`, quoting the pre-`0dd14538` implementation. `getPresets()` now memoizes by UTC date via `_cachePresets` and `_costruisciPresets()`.
- **Concrete fix**: Update `docs/PRESETS_DATE.md:17-37` to reflect that `getPresets()` caches once per UTC day and `_costruisciPresets()` computes the four dates.

---

## Nits

### 12. [nit] Dangling reference to deleted `scripts/migra-host-poster.js` in `src/api/profilo.js`
- **Location**: `src/api/profilo.js:246`
- **Standard violated**: Deletions must not leave dangling references.
- **Details**: Comment reads `I poster su host ritirati si correggono con scripts/migra-host-poster.js`, which was deleted in `87b8c67b`.
- **Concrete fix**: Reword the comment to note the one-shot migration was already applied (available in git history) and retired hosts are normalized during library sync.

### 13. [nit] Dangling references to deleted scripts/probes in code and test comments
- **Location**: `scripts/qa/lib/fetch.js:6` (`scripts/fetch_catalogs.js`), `services/graph/parametri.py:322` (`scripts/qa/probe-ticket-19-flag.py`), `tests/filtriAMonte.test.js:9` (`scripts/qa/probe-ticket-12-filtri.py`)
- **Standard violated**: Deletions must not leave dangling references.
- **Details**: All three referenced scripts were deleted in `87b8c67b`, yet the comments/docstrings refer to them as present in the tree.
- **Concrete fix**: Update those three lines to note the scripts/probes were removed after verification (in git history) or remove the stale path references.

### 14. [nit] Dangling references to deleted `services/graph/_archivio-v10/measure/` in `docs/ENGINE.md` and `services/graph/parametri.py`
- **Location**: `docs/ENGINE.md:147`, `services/graph/parametri.py:316,331,336,340`
- **Standard violated**: Deletions must not leave dangling references.
- **Details**: Commit `5c3a2d28` deleted `services/graph/_archivio-v10/` (including `measure/`), leaving `docs/ENGINE.md:147` (`Il banco è archiviato in _archivio-v10/measure/`) and `parametri.py` provenance strings (`"measure/ricetta.py"`, `"measure/liste.py"`, etc.) pointing to paths no longer on disk.
- **Concrete fix**: Annotate in `docs/ENGINE.md:147` (and optionally `parametri.py`) that `_archivio-v10/measure/` now resides in git history (matching `docs/RECOMMENDATION_GRAPH.md:290,302`).

### 15. [nit] Orphan/lying comments in `src/api/admin.js` and `services/graph/servizio.py`
- **Location**: `src/api/admin.js:64` and `services/graph/servizio.py:52-54`
- **Standard violated**: Comments that now lie / dead comments after deletion.
- **Details**: `src/api/admin.js:64` retains `// Trigger per eseguire utility in background` directly above `/tmdb-dump/status` after `router.post('/scripts/trigger')` was removed in `526400ae`. `services/graph/servizio.py:54` still states `motore.py è conservato sul disco per compatibilità con script esterni offline`, even though `_archivio-v10/motore.py` was deleted in `5c3a2d28`.
- **Concrete fix**: Delete line 64 in `src/api/admin.js` and lines 52-54 in `services/graph/servizio.py`.

### 16. [nit] `docs/TIMER_POSTER.md` `ExecStart` snippet omits `flock -n`
- **Location**: `docs/TIMER_POSTER.md:44` vs `ops/yaca-poster-eventi.service:36`
- **Standard violated**: Docs/comments describing changed code.
- **Details**: `docs/TIMER_POSTER.md:44` still documents `ExecStart=/usr/bin/docker exec ...` without the `flock` prefix added in `4daad4a4`.
- **Concrete fix**: Update line 44 of `docs/TIMER_POSTER.md` to match `ops/yaca-poster-eventi.service:36`.

### 17. [nit] `src/catalog/presets.js`: UTC day cache key vs local `today.getFullYear()` in `preset_top_current_year`
- **Location**: `src/catalog/presets.js:58,66-79,289`
- **Standard violated**: Subtle consistency defect in the new daily cache.
- **Details**: `getPresets()` keys `_cachePresets.giorno` by UTC date (`toISOString().split('T')[0]`), and lines 67-79 compute UTC date strings, whereas line 289 uses `today.getFullYear()` (local timezone year). On a host with a non-UTC offset on Dec 31 / Jan 1, the cache key and `preset_top_current_year` can disagree for up to 24 hours. Also, the docblock at line 48-49 omits `primary_release_year` among the calculated date fields.
- **Concrete fix**: Use `today.getUTCFullYear()` on line 289 and mention the annual year filter in the docblock.

### 18. [nit] Stale/English comments in `src/indice/tier2.js` and unused `.catch` in `accodaConversione`
- **Location**: `src/indice/tier2.js:281,338` and `services/tmdb-daemon/tmdbDumpDaemon.js:150-156,172-177`
- **Standard violated**: Comments in Italian; no dead code kept around.
- **Details**: `src/indice/tier2.js:281` has an English comment (`// Clean up any stale temp files`) and line 338 still says `// 3. SQLite FTS5: crea titles_fts5_tmp.db e ingerisci dal TSV` (step 2 was removed and the temp filename is `titles_fts5.db.tmp`). In `services/tmdb-daemon/tmdbDumpDaemon.js:172-177`, `accodaConversione` attaches `.catch(() => {})` and `.catch(e => ...)` to `convertAndReloadDuckDb`, which never rejects because it catches internally.
- **Concrete fix**: Translate/update the two comments in `src/indice/tier2.js`; either rethrow conversion errors from `convertAndReloadDuckDb` (so `accodaConversione`'s `.catch` actually handles rejections) or remove the dead `.catch` log handler.
