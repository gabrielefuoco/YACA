# Code Review: `2d634eba..3c063e13` (Sicurezza IDOR, A3, A2)

Revisione read-only dei commit `86187894` (sicurezza IDOR) e `3c063e13` (perf A2/A3) più i due file di test non tracciati nel working tree (`tests/idratazioneNoLocalSleep.test.js`, `tests/semiDaGrafoEfficiency.test.js`).

---

## Verifiche richieste

### 1. Sicurezza IDOR
- **`DELETE /api/auth/trakt` (`index.js:167` -> `src/api/auth/index.js:236-242`)**: funziona correttamente per gli utenti reali. `index.js:167` monta `cookieParser(), richiedeSessione, traktDisconnectHandler`. In `src/api/middleware/sessione.js:40-52`, `richiedeSessione` verifica `yaca_session`, imposta `req.utenteId = userId` e chiama `next()`; `traktDisconnectHandler` legge `req.utenteId || utenteDallaSessione(req)` e ignora `req.body.userId`.
- **`validateAuth` e rotta moderna `POST /api/configurazione` (`src/api/configurazione.js:6,27-31` -> `src/api/configure/validators.js:27-38`)**: `router.use(richiedeSessione)` imposta `req.utenteId`, `POST /` imposta `req.user = { userId: req.utenteId }`, e `validateAuth(req)` risolve `utenteDallaSessione(req)` con fallback `else if (!req.user?.userId && req.utenteId)`. Non accetta più `req.body.userId` né `req.query.userId`.
- **IDOR residui in `index.js` e router montati**: **NO, non è completamente chiuso** — vedi Blocker #1 (`POST /api/preview-catalog` in `src/api/catalog.js:17,44-46` accetta ancora `req.body.userId` senza sessione e senza `cookieParser()`) e Should-Fix #2 (`GET /api/user/:userId` in `index.js:188-204` espone `apiKeys` senza autenticazione).

### 2. Perf A3 (`src/stremio/idratazione.js`)
- **Spaziatura >= 150 ms sulle chiamate HTTP TMDB reali**: dimostrata. `waitForTmdbNetworkSlot` (`src/stremio/idratazione.js:21-30`) calcola e aggiorna `holder.nextTmdbCallAt = Math.max(now, holder.nextTmdbCallAt || 0) + 150` **sincronicamente prima dell'`await`**, garantendo >= 150 ms di distanza tra le chiamate di rete anche con `batchSize: 3` (anzi elimina il burst iniziale di 3 chiamate simultanee che il vecchio `delayMs` post-funzione consentiva). La cache hit di `tmdb.getTmdbMovieDetails(..., { cacheOnly: true })` non consuma slot.
- **Altri chiamanti di `rateLimitedMap`**: `src/infra/rateLimiter.js` non è stato modificato. Tutti gli altri chiamanti (`src/clients/tmdb.js:391,424,453` e `src/clients/trakt.js:560`) passano opzioni esplicite (`delayMs: 200` o `0`) e non dipendevano dal comportamento di `idratazione.js`.
- **Nessuna saturazione dell'event loop su DuckDB**: il percorso locale usa `rateLimitedMap` con `batchSize: 3` (`idratazione.js:178`) e `batchSize: 2` in warm-up (`idratazione.js:214`), quindi non avvia 20 query parallele ma al massimo 3 concorrenti. Inoltre `duckDbStore.query()` (`src/indice/duckDbStore.js:824`) esegue `this.con.all(...)` in modo asincrono su libuv cedendo il controllo all'event loop ad ogni query.

### 3. Perf A2 (`src/ricerca/compilatore.js`, `src/indice/duckDbProvider.js`)
- **Equivalenza esatta della pagina in `semiDaGrafo` (`src/ricerca/compilatore.js:188-233`)**: dimostrata.
  - `compileQuery` (`src/indice/compiler.js:29`) applica sempre `adult = false`; `buildPresetFromFilters` (`src/indice/duckDbProvider.js:18`) applica `kidsMode`; entrambi i rami passano gli stessi `piano.filtri`, `type`, `uniqueById: true`, `contesto`.
  - Con `uniqueById: true` (`compiler.js:131-135`) ogni ID produce al massimo 1 riga, quindi `LIMIT headIds.length OFFSET 0` non tronca mai righe valide di `headIds` (e lo stesso vale per `tailIds`).
  - Se tutti i primi `needed = skip + cap` ID superano i filtri (`ordinati.length === needed`), nessun elemento in `ids[needed..]` può entrare in `ordinati.slice(skip, skip + cap)` perché le prime `needed` posizioni nell'ordine del grafo sono già occupate.
  - Se anche un solo elemento di `headIds` viene scartato (da `adult = false`, `kidsMode`, `piano.filtri` o assenza dal dump), `ordinati.length < needed` attiva la query su `tailIds = ids.slice(headIds.length)`, ricostruendo la mappa completa `perId` su `headIds ⊔ tailIds = ids` e poi `ordinati = ids.map(...).filter(Boolean)`, identico al comportamento precedente anche per `skip > 0`.
  - Se `needed === 0` (`skip = 0, cap = 0`), `needed > 0` è falso, quindi `headIds = ids` e `ordinati.slice(0, 0) === []`.
- **Proprietà lazy in `mapDuckDbRowToMeta` (`src/indice/duckDbProvider.js:234-249,302-320`)**:
  - `defineLazyProp` imposta `enumerable: true, configurable: true` sul getter e, alla prima lettura, ridefinisce la proprietà come `{ value, enumerable: true, writable: true, configurable: true }`.
  - `JSON.stringify(meta)` / `JSON.stringify(rawTMDB)` e `Object.assign({}, rawTMDB)` / `{ ...rawTMDB }` enumerano e leggono i getter, includendo `watch/providers` e `credits` senza perdere dati.
  - Gli spread su `meta` (`{ ...meta }` in `WatchlistProvider.js:125`, `AiDiscoveryProvider.js:184`, `badges.js:86`, `meta.js:285`) copiano il riferimento a `rawTMDB` mantenendo intatti i getter lazy.

### 4. Test e accuratezza dei commit message
- **I due nuovi test falliscono senza le patch?** Sì:
  - `tests/idratazioneNoLocalSleep.test.js`: senza A3, il test 1 (`< 150 ms` su 20 item locali) fallirebbe impiegando ~750–900 ms per le pause di `rateLimitedMap`, e il test 2 (`callTimes[2] - callTimes[0] >= 250` su 3 miss TMDB) fallirebbe a ~0 ms perché `batchSize: 3` lanciava i 3 worker insieme prima del primo `sleep`.
  - `tests/semiDaGrafoEfficiency.test.js`: senza A2, il test 1 (`tmdbIds` length 20) riceverebbe 100, il test 2 (`cerca` chiamato 2 volte) ne farebbe 1, e il test 3 (`parseSpy` chiamato 2 volte) ne farebbe 7.
- **Affermazioni nei commit message non supportate dal codice**:
  1. `3c063e13`: *"Prove: A2 e A3 arrivano con un test comportamentale ciascuno"* — **falso nella storia git**: `tests/idratazioneNoLocalSleep.test.js` e `tests/semiDaGrafoEfficiency.test.js` sono untracked (`??` in `git status`) e non sono stati committati in `3c063e13`.
  2. `3c063e13`: *"semiDaGrafo chiedeva cento vicini al grafo per servirne venti... ora si chiede il numero che serve"* — **impreciso**: `semiDaGrafo` (`src/ricerca/compilatore.js:198-201`) chiede tuttora `cap: SEMI_CAP` = **100** al grafo (`chiedi`); a essere ridotta a `skip + cap` (20) sul primo passaggio è la query DuckDB (`cerca`), non la chiamata al grafo.
  3. `86187894`: *"Il resto del patch chiude la stessa falla dove il codice e' vivo"* — **incompleto**: `POST /api/preview-catalog` (`src/api/catalog.js:17,44-46`) accetta ancora `req.body.userId` senza sessione.

### 5. Standard
- **Commenti in italiano**: i nuovi test e il nuovo commento JSDoc in `src/api/auth/index.js:232-235` sono in inglese anziché in italiano; mancano commenti esplicativi su `defineLazyProp`/`parseJsonField` e sulla scelta in `semiDaGrafo` (`SEMI_CAP = 100` al grafo vs `headIds` a DuckDB).
- **Riferimenti pendenti alle rotte rimosse**: `frontend/` è pulito (0 occorrenze), ma `docs/FRONTEND.md:63,139`, `docs/CATALOG_LOGIC.md:74` e `docs/PRESETS.md:198` citano ancora `/api/configure` come rotta attiva.

---

## Findings

### Blocker

1. **[Blocker] IDOR ancora aperto su `POST /api/preview-catalog` (accetta `req.body.userId` senza autenticazione)**
   - **Posizione**: `index.js:186` + `src/api/catalog.js:15-59`
   - **Scenario di fallimento**: `app.use('/api', catalogRoutes)` in `index.js:186` monta `src/api/catalog.js` senza `cookieParser()` e senza `richiedeSessione`. In `src/api/catalog.js:24`, `req.cookies?.yaca_session` è sempre `undefined`, quindi alle righe 44-46 `if (!fullUserConfig.userId && reqUserId) fullUserConfig.userId = reqUserId;` il server accetta qualsiasi `req.body.userId` (e `req.body.profileId`) passandolo a `contestoDi(...)` (`src/api/catalog.js:55-59`) per leggere e applicare profilo, `kidsMode`, slider e selettori di un altro utente.
   - **Fix minimo**: Rimuovere la rotta legacy `/api/preview-catalog` (sostituita da `POST /api/configurazione/anteprima` in `src/api/configurazione.js:46` e già vietata al frontend da `tests/clientDomainGuard.test.js:18`), oppure applicare `cookieParser(), richiedeSessione` e usare esclusivamente `req.utenteId` ignorando `req.body.userId`.

2. **[Blocker] I due nuovi test di regressione A2/A3 non sono stati committati in `3c063e13`**
   - **Posizione**: `tests/idratazioneNoLocalSleep.test.js`, `tests/semiDaGrafoEfficiency.test.js` (untracked in `git status`)
   - **Scenario di fallimento**: Il commit `3c063e13` dichiara *"Prove: A2 e A3 arrivano con un test comportamentale ciascuno"*, ma in CI/CD o su un checkout pulito di `3c063e13` i due file di test non esistono: qualunque regressione futura su A2/A3 non verrebbe rilevata.
   - **Fix minimo**: Aggiungere e committare `tests/idratazioneNoLocalSleep.test.js` e `tests/semiDaGrafoEfficiency.test.js` (previa traduzione dei commenti/descrizioni in italiano secondo lo standard del repo).

### Should-Fix

3. **[Should-Fix] Endpoint non autenticato `GET /api/user/:userId` espone `apiKeys` (incluso `traktRefreshToken`)**
   - **Posizione**: `index.js:188-204`
   - **Scenario di fallimento**: `GET /api/user/:userId` è esposto senza `richiedeSessione` né `cookieParser()`. Chiunque conosca o enumeri un `userId` o `addonUuid` (che compare negli URL dei manifest Stremio `/:userHandle/manifest.json`) ottiene l'intero oggetto restituito da `UserConfig.resolveUserConfig`, comprese le chiavi `apiKeys.stremio`, `apiKeys.tmdb`, `apiKeys.trakt` e `apiKeys.traktRefreshToken`.
   - **Fix minimo**: Proteggere la rotta con `cookieParser(), richiedeSessione` usando `req.utenteId` (o rimuoverla se non più servita dopo l'introduzione di `GET /api/profilo` in `src/api/profilo.js:33`, verificando l'impatto su `tests/domainSurface.test.js:433`).

4. **[Should-Fix] Riferimenti pendenti alla rotta rimossa `/api/configure` nella documentazione**
   - **Posizione**: `docs/FRONTEND.md:63,139`, `docs/CATALOG_LOGIC.md:74`, `docs/PRESETS.md:198`
   - **Scenario di fallimento**: Dopo la rimozione di `POST /api/configure` da `index.js`, la documentazione continua a indicare `/api/configure` come endpoint invocato dal frontend per l'auto-save e la configurazione, inducendo sviluppatori o agenti a chiamare o cercare una rotta inesistente (che ora restituisce 404 HTML/catch-all).
   - **Fix minimo**: Aggiornare i riferimenti da `/api/configure` a `POST /api/configurazione` nei tre file di documentazione.

5. **[Should-Fix] Commit `3c063e13` include `.scratch/audit2/` (3.300+ righe di appunti e `A5.patch` ritirato)**
   - **Posizione**: `.scratch/audit2/*` in commit `3c063e13`
   - **Scenario di fallimento**: Artefatti temporanei di audit e una patch ritirata (`A5.patch`) sono entrati nella storia tracciata del repository, sporcando i diff e la ricerca nel codebase.
   - **Fix minimo**: Rimuovere `.scratch/audit2/` dall'indice git (`git rm -r --cached .scratch/audit2` / commit di pulizia) e aggiungere `.scratch/` al `.gitignore` se non già previsto.

### Nit

6. **[Nit] Commenti/identificatori in inglese nelle modifiche nuove e commento obsoleto su `tmdbClientHolder`**
   - **Posizione**: `src/api/auth/index.js:232-235`, `src/ricerca/compilatore.js:210-225`, `src/stremio/idratazione.js:21,45,168`, `tests/idratazioneNoLocalSleep.test.js`, `tests/semiDaGrafoEfficiency.test.js`
   - **Scenario di fallimento**: `src/api/auth/index.js:232-235` usa JSDoc in inglese invece che in italiano; `compilatore.js:210-225` mescola identificatori inglesi (`needed`, `headIds`, `tailIds`) in un file interamente in italiano e non chiarisce perché `SEMI_CAP` al grafo resti 100 mentre si affetta la query DuckDB; `idratazione.js:45,168` mantiene `{ client: null }` come proprietà morta su `tmdbClientHolder` mentre vi aggancia `nextTmdbCallAt`.
   - **Fix minimo**: Tradurre i commenti nuovi in italiano, documentare in `semiDaGrafo` il perché di `SEMI_CAP = 100` vs `headIds`, e inizializzare `tmdbClientHolder = { nextTmdbCallAt: 0 }` (come `warmupHolder`).

7. **[Nit] Duplicazione in `getDuckDbMetaDetails` rispetto a `parseJsonField` e in `traktHealthHandler` rispetto a `utenteDallaSessione`**
   - **Posizione**: `src/indice/duckDbProvider.js:413-436`, `src/api/auth/index.js:264-271`
   - **Scenario di fallimento**: `getDuckDbMetaDetails` ripete i 7 blocchi `try { JSON.parse(...) } catch(e){}` nonostante `parseJsonField` sia nello stesso file; `traktHealthHandler` verifica il JWT inline duplicando `utenteDallaSessione(req)`.
   - **Fix minimo**: Riusare `parseJsonField` in `getDuckDbMetaDetails` e `utenteDallaSessione(req)` in `traktHealthHandler`.

---

## Verifica eseguita
- `npx jest tests/traktDisconnect.test.js tests/idratazioneNoLocalSleep.test.js tests/semiDaGrafoEfficiency.test.js tests/domainSurface.test.js --no-coverage`: 4 suites passed, 37 passed.
- `npx jest tests/compilatore.test.js tests/watchProviderRegion.test.js tests/proprietaDocumenti.test.js tests/filtriPrimaDelTaglio.test.js tests/clientDomainGuard.test.js tests/configureGlobalProfile.test.js tests/configureConfigVersionSync.test.js --no-coverage`: 7 suites passed, 59 passed.
