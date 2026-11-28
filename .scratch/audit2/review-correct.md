# Correctness Review (`0a752003..HEAD` + Today's Search/Manifest Fixes)

Scope reviewed (read-only): `git diff 0a752003..HEAD`, earlier today's commits (`8116fe23`, `efa448e8`, `f8a3a639`, `605cf946`, `e48d28af`, `d22dde39`), and the current state of all touched files and their callers.

Focused tests executed:
- `npx jest tests/pianificatore.test.js tests/eta.test.js tests/errorMiddleware.test.js tests/helpers.test.js tests/filtroDurataIgnota.test.js tests/tier2Index.test.js tests/daemonLavoraSuStaging.test.js tests/stremioAddonResync.test.js` → 8/8 suites, 101/101 tests passed.
- `node --test services/tmdb-daemon/tests/tmdbDumpOutcome.test.js` → 7/7 tests passed.

Summary counts:
- **Blocker**: 0
- **Should-fix**: 4
- **Nit**: 7

---

## 1. `src/ricerca/pianificatore.js` — comparators `<`/`>`/`<=`/`>=`/`≤`/`≥`

### [should-fix] Typo `≥=` in `COMPARATORE_CON_NUMERO` breaks `voto ≥7` / `durata ≥90` without space
- **Location**: `src/ricerca/pianificatore.js:85`
- **Evidence**:
  ```js
  const COMPARATORE = /^(<=|>=|<|>|≤|≥|=)$/;
  const COMPARATORE_CON_NUMERO = /^(<=|>=|<|>|≤|≥=|=)[-+.,0-9]+$/;
  const PREFISSO_COMPARATORE = /^(<=|>=|<|>|≤|≥)([-+]?[0-9]*[.,]?[0-9]+)$/;
  ```
- **Failing scenario**: When a user writes `voto ≥7` or `durata ≥90` (typographical `≥` directly attached to the number), `COMPARATORE.test('≥7')` is `false` and `COMPARATORE_CON_NUMERO.test('≥7')` is `false` because of the stray `=` after `≥`. The token falls into `testoLibero`. Verified with `node -e`:
  `analizza('voto ≥7')` → `{"grezzo":{...,"voto":null,...},"motivi":["valore_mancante: voto","ignorato: ≥7"]}` (whereas `voto ≥ 7` with a space succeeds via `COMPARATORE`).
- **Minimal fix**: Remove the stray `=` after `≥` on line 85:
  ```js
  const COMPARATORE_CON_NUMERO = /^(<=|>=|<|>|≤|≥|=)[-+.,0-9]+$/;
  ```

### [nit] `anno 1990 2000` (space-separated years) is unreachable dead logic
- **Location**: `src/ricerca/pianificatore.js:186, 418-423`
- **Evidence**: `interpretaAnno` documents `1990 2000 → [1990, 2000]` (`dueAnni = pulito.match(/^(\d{4})(\d{4})$/)`), but in `analizza()` (`:421`), after `1990` enters `buffer`, `2000` hits `else if (buffer.length > 0) testoLibero.push(pezzo)`. Verified with `node -e`: `analizza('anno 1990 2000')` → `anno: [1990, 1990], motivi: ["ignorato: 2000"]`. (Pre-existing from when numeric guard was added; not a regression from `efa448e8`.)
- **Other cases verified**: `voto < 7` → `[null, 7]`, `voto <7` → `[null, 7]`, `voto 7` → `[7, null]`, `durata 90-120` → `[90, 120]`, `anno 80 sulle navi` → `anno: [1980, 1989]` + `ignorato: sulle navi`, `voto < abc` → `voto: null` + `['ignorato: abc', 'voto_numero_non_valido: <']`. No regressions on `senza`, `ordina`, `anime`, `simili`, `cast`, `tema`, `generi`.

---

## 2. `src/api/middleware/errorMiddleware.js` + `src/infra/helpers.js` — malformed `%`

### [nit] `err instanceof URIError` matches any `URIError`, not only Express route-param decoding
- **Location**: `src/api/middleware/errorMiddleware.js:10-15`
- **Evidence**:
  ```js
  const mancataDecodifica = err instanceof URIError
      || /Failed to decode param/i.test(String((err && err.message) || ''));
  if (mancataDecodifica) {
      const percorso = String(req.originalUrl || req.url || '');
      if (percorso.includes('/catalog/')) return res.status(200).json({ metas: [] });
      if (percorso.includes('/meta/')) return res.status(200).json({ meta: null });
      return res.status(400).json({ ... });
  }
  ```
- **Assessment**: `req.originalUrl` IS available in Express 5 error middleware and preserves the unstripped path across mounted routers. `rg -n "'/.*(catalog|meta)/" src/ index.js` confirms only Stremio routes in `src/api/stremio.js:208-211,266` match `/catalog/` or `/meta/`. However, if any non-param-decoding code (e.g., `resolveUserConfig` or a downstream `/api/*` handler) ever throws a `URIError` from corrupt internal data, it is mapped to HTTP 200/400 without hitting `console.error` (`:28`).
- **Minimal fix**: Require Express's 400 status or message:
  `const mancataDecodifica = /Failed to decode param/i.test(String((err && err.message) || '')) || (err instanceof URIError && err.status === 400);`

### [nit] `tests/errorMiddleware.test.js` does not actually exercise the 400 branch
- **Location**: `tests/errorMiddleware.test.js:61-62`
- **Evidence**: `await richiesta(server, '/api/altro?x=%zz')` hits `app.get('/api/altro')` with `200 { ok: true }` because Express does not run `decode_param` on query parameters; `expect(r.stato).toBeLessThan(500)` passes without reaching `errorMiddleware.js:16-21`.
- **Minimal fix**: Test `/api/altro/%zz` (a route param) or `/%zz` and assert `expect(r.stato).toBe(400)`.

---

## 3. `src/ricerca/generi.js` — `soloFilm` genres return `null` for series

### [should-fix] `senza genere horror` (or `thriller`/`musica`/`film tv`) on series drops the exclusion instead of falling back to `senzaConcetti`
- **Location**: `src/ricerca/pianificatore.js:621-627`
- **Evidence**:
  ```js
  for (const escluso of grezzo.senza || []) {
      if (escluso.tipo === 'genere') {
          const id = genereRisolto(escluso.nome, risolutori);
          if (id === null) motivi.push(`genere_non_riconosciuto: ${escluso.nome}`);
          else if (!intento.senzaGeneri.includes(id)) intento.senzaGeneri.push(id);
          continue;
      }
  ```
- **Failing scenario**: On `type = 'series'`, `risolutori.genere('horror')` calls `genereDaNome('horror', { tipo: 'series' })` (`src/ricerca/risolutori.js:397`), which now returns `null` (`src/ricerca/generi.js:61`). While `generi horror` and `tema horror` (`pianificatore.js:586-613`) fall back to `risolutori.concetto('horror')`, `senza genere horror` emits `genere_non_riconosciuto: horror` and does NOT exclude the 362 series tagged with the `horror` keyword.
- **Minimal fix**: In `pianificatore.js:622-627`, fall back to `provaSingola(risolutori.concetto, escluso.nome)` into `intento.senzaConcetti` when `id === null` (matching the `generi` branch).

### [should-fix] `soloFilm` keyword fallback fails for Italian names/synonyms (`Film TV` 10770, `Musica`, `paura`, `tensione`)
- **Location**: `src/ricerca/generi.js:36-42`, `src/ricerca/lessico_it.js`
- **Evidence**: `GENERI_TMDB` marks `Horror` (27), `Musica` (10402), `Film TV` (10770), and `Thriller` (53) as `soloFilm: true`. When `genereDaNome(nome, { tipo: 'series' })` returns `null`, `pianificatore.js:592` falls back to `risolutori.concetto(valore)`. Searching `src/ricerca/lessico_it.js` (`rg -n "horror|thriller|musica|musical|film tv|tv movie" src/ricerca/lessico_it.js`) returns only line `83: horror: ['horror']`.
- **Failing scenario**: `genere film tv`, `genere musica`, `genere paura`, `genere tensione` on `type = 'series'` fail to resolve via `lessico_it.js` (resulting in `genere_non_riconosciuto: film tv` / `musica` unless an English keyword happens to fuzzy-match).
- **Minimal fix**: Add missing Italian mappings in `src/ricerca/lessico_it.js` (for keywords present in the dump, e.g. `musica`, `musical`, `thriller`, `tv movie`/`television`), or emit a clearer reason when a `soloFilm` genre has no series equivalent (especially `Film TV` 10770, which conceptually has no series meaning).
- **Other callers verified**: `rg -n "genereDaNome|elencoGeneri"` shows callers are only `src/ricerca/risolutori.js:397`, `src/ricerca/pianificatore.js:671`, and `src/ricerca/door.js:30` (`elencoGeneri()`). None crash on `null`.

---

## 4. `src/ricerca/eta.js` + `pianificatore.js` + `src/indice/filters.js`

- **Sync verified**: All 6 values in `FASCE` (`g`, `6+`, `pg-13`, `14+`, `r`, `18+`) and all 11 values in `ETICHETTE` (`g`, `6+`, `t`, `pg`, `pg-13`, `14+`, `vm14`, `r`, `18+`, `vm18`, `nc-17`) match the exact 11 keys of `ETA_RANK` in `src/indice/filters.js:14-19`. Every return value of `interpretaEta` maps to a rank-based `IN (...)` clause (`eta 0-6` → `'6+'` → `IN ('g', '6+', 't', 'pg')`), never falling through to exact equality.

### [nit] Inverted numeric range `eta 14-6` silently accepted as `6+`
- **Location**: `src/ricerca/eta.js:47-48`
- **Evidence**:
  ```js
  const intervallo = scritto.match(/^([0-9]{1,2})[-–—]([0-9]{1,2})$/);
  const anni = intervallo ? Number(intervallo[2]) : ...;
  ```
- **Failing scenario**: `interpretaEta('14-6')` ignores `intervallo[1]` (`14 > 6`) and returns `'6+'` instead of `eta_non_valida`.
- **Minimal fix**: If `intervallo && Number(intervallo[1]) > Number(intervallo[2])`, return `{ eta: null, motivo: \`eta_non_valida: ${valore}\` }`.

---

## 5. `src/indice/filters.js` `maxRuntime` → `BETWEEN 1 AND N`

- **Verified clean**: `rg -n "maxRuntime|with_runtime\.lte"` confirms callers are `src/indice/duckDbProvider.js:72` (`if (q['with_runtime.lte']) where.push(F.maxRuntime(q['with_runtime.lte']))`), `src/ricerca/compilatore.js:92`, `src/api/catalog.js:138`, and `src/catalog/capabilities.js:105`. No caller or preset relies on `runtime <= N` matching `0` or `NULL`.

---

## 6. `services/tmdb-daemon/tmdbDumpDaemon.js`

### [should-fix] Stale `erroreDiConversione` / `dumpStatus.error` and misleading `lastSync` on error
- **Location**: `services/tmdb-daemon/tmdbDumpDaemon.js:130-137, 465, 520-531`
- **Evidence**:
  ```js
  // convertAndReloadDuckDb:
  erroreDiConversione = null; // :130 (does not clear dumpStatus.error)
  ...
  } catch (convertErr) {
      erroreDiConversione = convertErr.message; // :135
      updateStatus(store, { phase: 'error', error: convertErr.message }, true); // :136
  }
  ...
  // runTmdbDumpDaemon:
  if (!options.skipParquetRebuild) {
      await accodaConversione(store); // :522
  }
  updateStatus(store, {
      phase: erroreDiConversione ? 'error' : 'idle', // :527
      currentTask: erroreDiConversione ? 'Conversione fallita' : 'Waiting for next sync...', // :528
      isRunning: !once, // :529
      lastSync: new Date().toISOString() // :530
  }, true);
  ```
- **Failing scenarios**:
  1. If a previous in-process run failed conversion (`erroreDiConversione !== null`) and a subsequent run sets `options.skipParquetRebuild = true`, `erroreDiConversione` is never reset at `:465`, so `:527` falsely marks the new run `phase: 'error'`.
  2. If an intermediate `coldStart` conversion at 5000 items fails (`dumpStatus.error = '...'`) and the final conversion at `:522` succeeds, `:130` resets `erroreDiConversione = null` and `:527` sets `phase: 'idle'`, but `dumpStatus.error` still holds the old error string.
  3. When conversion fails (`erroreDiConversione` truthy), `:530` still updates `lastSync` to `now`, making `dump_status.json` report a fresh `lastSync` timestamp for a failed index rebuild.
- **Minimal fix**: Reset `erroreDiConversione = null` at `:465`; pass `error: erroreDiConversione || null` in `:526-531`; and only update `lastSync` when `!erroreDiConversione` (or spread `...(erroreDiConversione ? {} : { lastSync: new Date().toISOString() })`).

### [nit] `buildTier2Index()` and `buildPeopleIndexFile()` swallow errors inside `convertAndReloadDuckDb`
- **Location**: `services/tmdb-daemon/tmdbDumpDaemon.js:81-106, 127-129`
- **Evidence**: Both helpers catch and log errors without rethrowing, so a failed `titles_fts5.db` or `people.db` build does not trigger `convertAndReloadDuckDb`'s `catch` (`:131`), leaving `phase: 'idle'` instead of `'error'`.
- **Queue & `dailySync` checks**:
  - `accodaConversione` (`:150-156`) is FIFO, cannot deadlock (`convertAndReloadDuckDb` catches all errors internally), and preserves order.
  - All `runTmdbDumpDaemon` paths (`--once`, `coldStart`, `dailySync`, `skipParquetRebuild`) execute `:521-523` consistently. Note: `dailySync` is exported at `:614` (only external caller in repo is `services/tmdb-daemon/tests/tmdbDumpOutcome.test.js:207` with `skipParquetRebuild: true`), so any future standalone caller of `dailySync()` no longer runs conversion on its own.

---

## 7. `src/indice/tier2.js` — parquet removal

- **Verified clean**: `rg -n "parquetFile|parquetExists|parquetSizeBytes|getTier2Stats|tier2_titles"` across `src/`, `services/`, `tests/`, `ops/`, `scripts/` confirms no daemon status (`tmdbDumpStore.js` checks `movies.parquet`, `tv.parquet`, `titles_fts5.db`), health check, or ops script reads the removed `tier2_titles.parquet` artifact or removed fields.

---

## 8. `src/catalog/presets.js` — daily memoisation

- **Mutation check**: `rg -n "getPresets\(" src/` and `rg -n "\.(sort|push|pop|shift|unshift|splice|reverse)\(" src/catalog/ src/stremio/ src/api/ src/pool/ src/profile/` + manual inspection of all callers (`CatalogRouter.js`, `catalogHandler.js`, `duckDbProvider.js`, `registry.js`, `composer.js`, `hybridServing.js`, `manifest.js`, `catalogKind.js`, `catalogDefinition.js`, `cataloghiEsplora.js`, `configurazione.js`, `catalog.js`, `profileProcessor.js`, `fingerprint.js`, `index.js`) confirm no caller mutates the cached array or its preset objects.

### [nit] `today.getFullYear()` uses local timezone while cache key `giorno` uses UTC
- **Location**: `src/catalog/presets.js:58, 289`
- **Evidence**: Line 58 computes `const giorno = new Date().toISOString().split('T')[0]` (UTC), and `_costruisciPresets` computes `todayStr`, `twoMonthsAgoStr`, `sixMonthsAgoStr`, `recentEpisodesWindowStr` in UTC, but line 289 uses `primary_release_year: today.getFullYear()` (local time).
- **Failing scenario**: On Jan 1 between `00:00` and `01:00` CET (`23:00–24:00 UTC` Dec 31), `giorno` is still Dec 31: a warm cache keeps `2026`, while a cold boot caches `2027` under Dec 31's UTC key. (And for `preset_new_*`, UTC dates lag local midnight by 1–2 hours in `Europe/Rome`, matching TMDB's UTC daily export boundary.)
- **Minimal fix**: Use `today.getUTCFullYear()` on line 289.

---

## 9. `src/stremio/manifest.js` — `VERSIONE_MANIFEST` bump (`1.0.4` → `1.1.0`)

### [nit] Residual `1.0.4` strings in `/health` and test mock
- **Location**: `index.js:141`, `src/cache/requestHash.js:16`, `tests/stremioAddonResync.test.js:29`
- **Evidence**: `rg -n "1\.0\.4|VERSIONE_MANIFEST"` shows:
  - `index.js:141` `/health` still reports `version: '1.0.4'`.
  - `src/cache/requestHash.js:16` uses `v: "1.0.4"` as a TMDB cache-key salt.
  - `tests/stremioAddonResync.test.js:29` mocks `{ version: '1.0.4+sim' }` (passes because `buildManifest` is mocked).
  - No test or doc asserts `'1.0.4'` against `manifest.js` (`tests/fixtures/modi_senza_modo_baseline.json:66` was updated to `'1.1.0'`).

---

## 10. Deletions

- **Runtime safety verified**: Searched `src/`, `services/`, `frontend/`, `ops/`, `.github/`, `Dockerfile`, `services/graph/Dockerfile`, `services/tmdb-daemon/Dockerfile`, `docker-compose.yml`, `package.json`, `index.js` for all deleted files (`ProfileManager`, `ProfileSettingsDialog`, `erdb-legion`, `ops/timing`, `yaca-grafo`, `analyze_presets`, `backfill-mediatype-anime`, `clear_caches`, `fetch_catalogs`, `find_user`, `migra-*`, `migrate_*`, `pulisci-cronologia-profili`, `ripara-cronologia`, `test_relevance_all_presets`, `verifyTypeSelectors`, `_archivio-v10`, `probe-*`, and removed `/api/admin` routes). Zero runtime imports, Dockerfile `COPY`s, compose commands, workflow triggers, or frontend callers remain.

### [nit] Stale documentation/comment references to deleted files
- **Locations**:
  - `docs/FRONTEND.md:33,150` (`ProfileManager.tsx`)
  - `docs/CATALOG_LOGIC.md:81` (`scripts/qa/verifyTypeSelectors.js`)
  - `docs/CHANGELOG.md:62` (`scripts/fetch_catalogs.js`)
  - `src/api/profilo.js:246` (`scripts/migra-host-poster.js`)
  - `scripts/qa/lib/fetch.js:6`, `services/graph/parametri.py:322`, `tests/filtriAMonte.test.js:9` (comments referencing deleted QA/fetch scripts)
