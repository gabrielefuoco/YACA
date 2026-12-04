# Architettura SQL-First e Motore Dati dell'Indice

Questo documento descrive come il **Modulo Indice** ([src/indice/index.js](../src/indice/index.js)) gestisce i dati locali di YACA: il database DuckDB persistente, il contratto della DSL SQL, il compilatore parametrizzato, la concorrenza con il daemon del dump, `people.db`, FTS5 Tier 2 e la promozione Tier 2 → Tier 1. Serve a chi deve interrogare o estendere l'indice e a chi diagnostica avvii, lock o freschezza dei cataloghi.

---

## 1. Il Paradigma SQL-First e i Confini del Modulo Indice

YACA non traduce più richieste TMDB al volo per interrogare il catalogo locale: tutti i cataloghi SQL, la ricerca e i candidati di gusto passano dalla porta pubblica [src/indice/index.js](../src/indice/index.js) (`IndiceModule`, esportata come singleton `module.exports = indice`).

> **Superata il 23/07/2026** (commit `73a023d`): l'adattatore ponte `src/utils/legacyTmdbAdapter.js` è stato rimosso.
> **Superata il 17/10/2026** (ticket 22 e 41): `src/db/queryBuilder.js` e il vecchio traduttore `tmdbToSqlTranslator.js` non esistono più; il compilatore appartiene a `src/indice/`.
> **Superata il 18/10/2026** (ticket 42 e 48): `src/utils/` è stata smontata (`tier1Promotion.js` e `tier1LazyPromotion.js` vivono in `src/indice/`, `keywordIds.js` in `src/indice/`, `tmdbDump*` in `services/tmdb-daemon/`).

### Confini di accesso (Ticket 53)

Nessun modulo esterno importa [src/indice/duckDbStore.js](../src/indice/duckDbStore.js) per percorso: tutti transitano dalla porta [src/indice/index.js](../src/indice/index.js). La porta separa esplicitamente:

- [`query(filtersOrPreset, { skip, limit, type })`](../src/indice/index.js#L109-L119) (alias [`getTitles`](../src/indice/index.js#L124-L126)): compila filtri dichiarativi (`{ type, where, orderBy, uniqueById }`) via `compiler.compileQuery` ed esegue via prepared statement.
- [`queryRaw(sql, params)`](../src/indice/index.js#L85-L90): esegue SQL grezza direttamente su `duckDb.query(sql, params)` (usata da libreria, profilo, hydrator, watchlist, mappa provider e `semiTitoli`).
- **Trappola `query` vs `queryRaw` e store interno**: passare una stringa SQL a `indice.query` non esegue la SQL (la tratta come `filtersOrPreset` con `where: []`). Al contrario, sullo store interno [`duckDbStore.query(sql, params = [], options = {})`](../src/indice/duckDbStore.js#L792-L847) esegue SQL grezza (`duckDbStore.queryRaw` ne è un alias alle righe `:842-847`); inoltre, se `params` non è un Array ma un oggetto viene trattato come `options` con `params = []` ([`:794-797`](../src/indice/duckDbStore.js#L794-L797)), e se la query contiene `FROM movies` o `FROM tv` ma il rispettivo `.parquet` manca su disco restituisce `[]` senza interrogare DuckDB ([`:816-821`](../src/indice/duckDbStore.js#L816-L821)).
- [`search`](../src/indice/index.js#L135-L143), [`searchTier2`](../src/indice/index.js#L152-L158), [`getById`](../src/indice/index.js#L167-L174), [`getMetaDetails`](../src/indice/index.js#L183-L191), [`getCatalogFromFilters`](../src/indice/index.js#L203-L211), [`getCatalogFromPreset`](../src/indice/index.js#L216-L224), [`candidati`](../src/indice/index.js#L251-L258).
- [`resolveImdbIds(imdbIds)`](../src/indice/index.js#L233-L235) ([`duckDbStore.js:854-890`](../src/indice/duckDbStore.js#L854-L890)): chunk da `500`, ritorna `{ [imdbId]: { tmdbId, type } }`; [`resolveTmdbToImdb(tmdbIds, type = 'both')`](../src/indice/index.js#L240-L242) ([`duckDbStore.js:907-949`](../src/indice/duckDbStore.js#L907-L949)): ritorna `{ [tmdbId]: 'tt...' }` con cache solo per i trovati (`TMDB_IMDB_CACHE_MAX = 500`, [`:5`](../src/indice/duckDbStore.js#L5)).
- [`init`](../src/indice/index.js#L42-L48), [`isInitialized`](../src/indice/index.js#L54-L56) (getter sincrono), [`isFresh`](../src/indice/index.js#L61-L66), [`identita`](../src/indice/index.js#L73-L75), [`parquetStats`](../src/indice/index.js#L274-L277), [`getDfCache`](../src/indice/index.js#L279-L284), [`updateAnimeMapping`](../src/indice/index.js#L98-L100), [`swapDatabase`](../src/indice/index.js#L289-L294), [`rebuildAndSwap`](../src/indice/index.js#L300-L308), [`close`](../src/indice/index.js#L313-L318).
- Sotto-moduli e helper riesportati sulla porta: `people`, `keywordIds`, `grafoGerarchico`, `duckDbProvider`, `schedulePromotion` ([src/indice/index.js:330-353](../src/indice/index.js#L330-L353)).

> [!IMPORTANT]
> **Trappola già pagata (`module.exports === indice`)**: in [src/indice/index.js:324](../src/indice/index.js#L324) `module.exports` è l'istanza `indice` stessa. Esporre un metodo con un wrapper omonimo su `module.exports` (es. `module.exports.getDfCache = (...a) => indice.getDfCache(...a)`) provoca ricorsione infinita (`RangeError: Maximum call stack size exceeded`). I metodi sull'istanza che vengono destrutturati dai chiamanti vanno esposti con `.bind(indice)` nel costruttore o su `module.exports` ([src/indice/index.js:22-29,343-350](../src/indice/index.js#L22-L29)).

---

## 2. Proprietà di DuckDB, Lock e Scambio Atomico

Due container condividono la cartella dati (`TMDB_DUMP_DIR`, oppure `/data/tmdb` se esiste, altrimenti `.cache/tmdb`; percorso DuckDB configurabile via `DUCKDB_PATH`, `:memory:` nei test):

1. `yaca-app` ([index.js:50-51](../index.js#L50-L51), shutdown in [index.js:255-261](../index.js#L255-L261)) apre e mantiene aperto `catalog.duckdb` per servire tutte le richieste in lettura.
2. `yaca-tmdb-daemon` ([services/tmdb-daemon/tmdbDumpDaemon.js](../services/tmdb-daemon/tmdbDumpDaemon.js)) aggiorna i JSONL, lancia `scripts/convert_to_parquet.js` e rigenera il database.

### Regola del lock e soluzione (Ticket 54, 59, 60)

DuckDB su file ammette **un solo scrittore** per file, e una connessione `READ_ONLY` **non** può convivere con uno scrittore che tiene il lock sul medesimo file (ticket 54). Prima del ticket 54, daemon e app aprivano entrambi `catalog.duckdb`: all'avvio dell'app durante una build del daemon, l'app incontrava `Conflicting lock is held in PID 0` e ricostruiva da parquet (misura del 19/10/2026: **~9,3 s** contro **~2,4 s** con riapertura persistente).

Oggi i ruoli sono separati ([duckDbStore.js:27-40,82-178](../src/indice/duckDbStore.js#L27-L40)):

1. **Il daemon costruisce su staging e scambia**: `convertAndReloadDuckDb` invoca [`indice.rebuildAndSwap()`](../src/indice/duckDbStore.js#L173-L178) ([tmdbDumpDaemon.js:126-130](../services/tmdb-daemon/tmdbDumpDaemon.js#L126-L130)). Lo store costruisce tabelle, indici FTS, `anime_mappings` e cache DF su `catalog.duckdb.new` (`stagingDbPath`), chiude gli handle e chiama [`swapDatabase`](../src/indice/duckDbStore.js#L82-L158) (`fs.renameSync` verso `catalog.duckdb`, rimuovendo eventuali `.wal` obsoleti sul target e spostando l'eventuale `.wal` dello staging). Al boot, se `titles_fts5.db` o `people.db` esistono già, il daemon non tocca il `catalog.duckdb` vivo ([tmdbDumpDaemon.js:507-513](../services/tmdb-daemon/tmdbDumpDaemon.js#L507-L513)).
2. **Paracadute con retry limitato**: in [`_openPersistentWithRetry`](../src/indice/duckDbStore.js#L352-L374), su conflitto di lock (`_isLockConflictError` riconosce le sottostringhe case-insensitive `'conflicting lock'`, `'could not set lock'`, `'database is locked'`, `'file is already open'`, `'utilizzato da un altro processo'`, `'used by another process'`, oppure `'lock'` + `'pid'`: [duckDbStore.js:70-80](../src/indice/duckDbStore.js#L70-L80)) l'app ritenta fino a `DUCKDB_LOCK_MAX_RETRIES` volte (default `3`) con attesa `attempt * DUCKDB_LOCK_RETRY_DELAY_MS` (default `2000` ms). Se il fallimento in `init()` è dovuto a lock conteso, **non** cancella il file target ([duckDbStore.js:555-557](../src/indice/duckDbStore.js#L555-L557)); se tutti i tentativi falliscono, degrada ricostruendo su `.tmp` e scambiando sul target ([duckDbStore.js:564-636](../src/indice/duckDbStore.js#L564-L636)). `swapDatabase` ritenta `fs.renameSync` fino a `20` volte con pausa `100` ms ([duckDbStore.js:108-136](../src/indice/duckDbStore.js#L108-L136)).
3. **Riapertura automatica dopo scambio (Ticket 59)**: un `rename` su POSIX sostituisce il nome del file, ma il processo app continuerebbe a leggere il vecchio inode. [`ensureFreshHandle`](../src/indice/duckDbStore.js#L376-L482), chiamato all'ingresso di `query()`, `queryRaw()` e `updateAnimeMapping()`, confronta `{ mtimeMs, size }` di `dbPath` rispetto a `this.fileIdentity` (con throttle `DUCKDB_CHECK_INTERVAL_MS`, default `10000` ms; no-op su `:memory:` e `DUCKDB_STAGING_PATH`, default `${configuredPath}.new` alla riga `:38`). Se `!this.con` (init fallita o connessione azzerata) e `Date.now() < this._riprovaDopo`, ritorna subito senza riaprire; altrimenti ritenta `_openPersistentWithRetry` e su fallimento imposta `_riprovaDopo = Date.now() + this.checkIntervalMs` ([duckDbStore.js:395-419](../src/indice/duckDbStore.js#L395-L419)). Se invece il file è cambiato:
   - attende lo svuotamento di `activeQueries` in volo (`_reopenDueToSwap`, [duckDbStore.js:495-521](../src/indice/duckDbStore.js#L495-L521));
   - apre e valida **prima** il nuovo handle con [`_apriEValida`](../src/indice/duckDbStore.js#L335-L350) (`INSTALL/LOAD fts`, `SET scalar_subquery_error_on_multiple_rows=false`, `_verifyDatabase`), e **solo dopo** chiude il vecchio handle (`_closeCon`, `_closeDb`): in caso di errore di riapertura il vecchio handle resta attivo e continua a rispondere;
   - emette `[DuckDB Store] Database scambiato: riaperto` ([duckDbStore.js:519](../src/indice/duckDbStore.js#L519)).
4. **Barriera unica di ripopolamento (Ticket 60)**: `this.reopenPromise` in [`ensureFreshHandle`](../src/indice/duckDbStore.js#L471-L481) copre sia `_reopenDueToSwap` sia `repopulatePostReopen()` (`updateAnimeMapping`, `ensureItaColumn`, `buildDfCache` con `{ skipFreshCheck: true }`). Qualsiasi query concorrente in arrivo attende `this.reopenPromise` ([`:386-389`](../src/indice/duckDbStore.js#L386-L389)) e non vede mai `anime_mappings` vuota o parziale.

Variabili d'ambiente lette da `duckDbStore.js`: `TMDB_DUMP_DIR` ([`:18`](../src/indice/duckDbStore.js#L18)), `DUCKDB_PATH` ([`:27`](../src/indice/duckDbStore.js#L27)), `DUCKDB_STAGING_PATH` ([`:38`](../src/indice/duckDbStore.js#L38), default `${configuredPath}.new`), `DUCKDB_CHECK_INTERVAL_MS` ([`:55-56`](../src/indice/duckDbStore.js#L55-L56), default `10000`), `DUCKDB_LOCK_MAX_RETRIES` ([`:353`](../src/indice/duckDbStore.js#L353), default `3`), `DUCKDB_LOCK_RETRY_DELAY_MS` ([`:354`](../src/indice/duckDbStore.js#L354), default `2000`).

> [!NOTE]
> **Ramo Windows nello swap (`EEXIST`)**: su POSIX `fs.renameSync` sostituisce atomicamente la destinazione. Su Windows `renameSync` solleva `EEXIST` se il target esiste, quindi [`swapDatabase`](../src/indice/duckDbStore.js#L116-L133) elimina il target prima di rinominare, aprendo una breve finestra in cui il file non esiste; questo ramo è irraggiungibile in produzione su Linux (`mate`).

### Verifica di validità al boot e misure storiche

Al boot, [`_isDatabaseFresh`](../src/indice/duckDbStore.js#L190-L222) verifica che `catalog.duckdb` esista, non sia vuoto e abbia `mtimeMs >=` di `movies.parquet`, `tv.parquet`, `master_movies.jsonl` e `master_tv.jsonl`. [`_verifyDatabase`](../src/indice/duckDbStore.js#L282-L308) controlla presenza di `movies`, `tv`, `anime_mappings`, conteggi non nulli (quando i rispettivi parquet esistono), colonne estese (`watch_providers_us`, `title_en`/`name_en`) e funzionamento reale di `fts_main_movies.match_bm25` / `fts_main_tv.match_bm25`.

*Misure storiche (17/10/2026 su container `yaca-app`, ticket 19)*: la persistenza ha portato il tempo da `StartedAt` a DuckDB pronto da `18,75 s` (ricostruzione in RAM) a `1,125 s` alla riapertura, riducendo la RAM del container da `788,8 MiB` a `215,8 MiB`.

---

## 3. Il Contratto della DSL (`src/indice/filters.js`) e il Compilatore (`src/indice/compiler.js`)

### A. Primitive di filtro `F` ([src/indice/filters.js:18-170](../src/indice/filters.js#L18-L170))

Ogni funzione di `F` restituisce un frammento SQL (stringa).

| Categoria | Primitiva | Comportamento SQL |
| :--- | :--- | :--- |
| **Generi** | `F.genre(...ids)` | OR su `genres` per ID JSON (`jsonHas`) |
| | `F.genreStr(...strs)` | OR su `genres` per ID numerico o `"name":"..."` (`ILIKE`) |
| | `F.allGenres(...ids)` | AND su `genres` per ID JSON |
| | `F.notGenre(...ids)` | AND di `NOT` su ID JSON o nome genere |
| **Keyword** | `F.keyword(...ids)` | OR su `keywords` per ID JSON |
| | `F.keywordStr(...strs)` | OR su `keywords` per ID numerico o sottostringa (`ILIKE`) |
| | `F.notKeyword(...ids)` | AND di `NOT` su ID JSON o sottostringa (`NOT ILIKE`) |
| **Persone e Reti** | `F.director(id)` | Match ID su `directors` (solo `movies`) |
| | `F.creator(...ids)` | OR su `created_by` (solo `tv`) |
| | `F.actor(...ids)` | OR su `cast` |
| | `F.crew(...ids)` | OR di `(directors OR writers)` — in `duckDbProvider.js:148` va guardato con `!isTv` perché `tv` non ha `directors`/`writers` |
| | `F.company(...ids)` | OR su `production_companies` |
| | `F.network(...ids)` | OR su `networks` |
| **ID e Collezioni** | `F.ids(...ids)` | `id IN (...)` (`1=0` se nessun intero positivo) |
| | `F.collections(...ids)` | `"collection_id" IN (...)` (`1=0` se vuoto) |
| **Età** | `F.ratingMax(valore)` | Confronta `lower("content_rating")` per fascia tramite [`ETA_RANK`](../src/indice/filters.js#L11-L16) (`g:0`, `6+/t/pg:1`, `pg-13/14+/vm14:2`, `r:3`, `18+/vm18/nc-17:4`; `NR` escluso) |
| **Lingua e Paese** | `F.lang(code)` / `F.notLang(...codes)` | `"original_language" = '...'` / AND di `!=` |
| | `F.country(code)` / `F.notCountry(...codes)` | Match su `production_countries` / AND di `NOT` |
| **Doppiaggio ITA** | `F.onlyIta(strict = false)` | `strict=false`: `("ita" IS NOT FALSE OR "original_language" = 'it')`; `strict=true`: `("ita" IS TRUE OR "original_language" = 'it')` |
| **Soglie** | `F.minVotes(n)` / `F.maxVotes(n)` | `"vote_count" >= n` / `<= n` |
| | `F.minRevenue(n)` | `"revenue" >= n` (solo `movies`, `tv` non ha `revenue`) |
| | `F.minScore(n)` / `F.maxScore(n)` | `"vote_average" >= n` / `<= n` |
| | `F.maxPopularity(n)` | `"popularity" <= n` |
| | `F.minRuntime(m)` / `F.maxRuntime(m)` | `"runtime" >= m` / `"runtime" BETWEEN 1 AND m` (esclude `runtime = 0`) |
| | `F.permissiveFloor(std, recentDate, recentFloor, isTv)` | `vote_count >= std` oppure (`col >= recentDate` e `vote_count >= recentFloor`) |
| | `F.status(val)` / `F.maxSeasons(n)` / `F.maxEpisodes(n)` | `"status" = ...`, `"number_of_seasons" <= n`, `"number_of_episodes" <= n` |
| **Date** | `F.releasedAfter(d)` / `F.airedAfter(d)` | `"release_date" >= '...'` / `"first_air_date" >= '...'` |
| | `F.releasedInYear(y)` / `F.airedInYear(y)` | `BETWEEN 'y-01-01' AND 'y-12-31'` su `release_date` / `first_air_date` |
| **Provider** | `F.provider(id, region = 'IT')` | Match `"provider_id"` su `watch_providers_us` (`US`) o `watch_providers_it` |
| **Speciali** | `F.animeOf(tipo)` | `id IN (SELECT tmdb_id FROM anime_mappings WHERE tipo = ...)` OR `(genere 16 AND original_language = 'ja')` |
| | `F.shortFilm` | Stringa costante `'"runtime" BETWEEN 1 AND 45'` |
| **Logica Booleana** | `F.any(...clauses)` | Unisce più clausole in `(c1 OR c2 OR ...)` |

> [!IMPORTANT]
> **Trappola `onlyIta` e `NULL`**: `ita` ha tre stati (`true` = doppiato certo, `null` = omonimia irrisolta, `false` = non doppiato o riga assente in `ita_annotations.jsonl`). Non usare mai `COALESCE(ita, false)`: appiattirebbe `null` e falserebbe il comportamento dichiarato di `IS NOT FALSE` ([filters.js:91-100](../src/indice/filters.js#L91-L100), [convert_to_parquet.js:77-83](../scripts/convert_to_parquet.js#L77-L83)).

### B. Ordinamenti `SortExpr` / `S` e generi `G`

- [`SortExpr`](../src/indice/filters.js#L173-L185): `popular`, `score`, `bayesian`, `quality` (media bayesiana con `m = 500`, media di prior `6.8`), `release`, `airDate`, `revenue`, `roi`.
- [`S`](../src/indice/filters.js#L190-L199): `POPULAR`, `TOP_RATED`, `BAYESIAN`, `QUALITY` (qualità bayesiana poi popolarità), `NEWEST_MOVIE`, `NEWEST_TV`, `REVENUE` (costruiti con `desc`/`asc` e `NULLS LAST`).
- [`G`](../src/indice/filters.js#L202-L291): mappa ID statici `G.Movie`, `G.TV` e conversione cross-type `_movieToTv`, `_tvToMovie`, `getEquivalentGenreIds`, `mapGenre`, `mapGenres`.

### C. Composizione `and`/`or` annidati e Compilatore ([src/indice/compiler.js](../src/indice/compiler.js))

[`compileQuery(preset, skip, limit, dbClient)`](../src/indice/compiler.js#L25-L138) produce `{ sql, params }` usando esclusivamente prepared statement posizionali `?` (nessuna interpolazione o `escapeSqlString`).

- **Livello top-level (`AND`)**: `preset.where` è un array i cui elementi vengono uniti in `AND` dopo il filtro fisso `adult = false` ([compiler.js:29,75,126](../src/indice/compiler.js#L29)).
- **Annidamento `OR` / `AND`**: si esprime combinando `F.any(...)` per raggruppare disgiunzioni arbitrarie dentro `where` (e all'interno di `F.any` si possono passare clausole composte con `AND`). Nel builder [`buildPresetFromFilters`](../src/indice/duckDbProvider.js#L16-L228), `with_keywords` supporta gruppi misti `a,b|c` compilati come `a AND (b OR c)` ([duckDbProvider.js:128-138](../src/indice/duckDbProvider.js#L128-L138)), mentre `with_watch_providers` spezza liste `,` o `|` in `F.any(...F.provider(...))` ([duckDbProvider.js:156-165](../src/indice/duckDbProvider.js#L156-L165)).
- **Modalità speciali**:
  - `{ _fts: "..." }` (o `{ query: "..." }`): usa `fts_main_<table>.match_bm25(id, ?) IS NOT NULL` più un `ILIKE ?` per ciascun token estratto su `title`/`original_title` (o `name`/`original_name`) — semantica AND rigida sui token — ordinando per match esatto, punteggio BM25 e `id ASC` ([compiler.js:55-94](../src/indice/compiler.js#L55-L94)).
  - `{ _similar: true, tmdbId }`: legge la colonna JSON `recommendations` della riga `id = ?` in DuckDB e filtra `id IN (...)` ([compiler.js:97-123](../src/indice/compiler.js#L97-L123)).
  - `preset.uniqueById`: deduplica per `id` tramite `row_number() OVER (PARTITION BY id)` prima di `ORDER BY ... LIMIT ? OFFSET ?` ([compiler.js:131-135](../src/indice/compiler.js#L131-L135)).

### D. `src/indice/duckDbProvider.js` e `src/indice/candidati.js`

- [`duckDbProvider.js`](../src/indice/duckDbProvider.js) traduce i filtri ad alto livello (`buildPresetFromFilters`, applicando `kidsVocab().applyKidsMode` se `options.kidsMode` e `applyKidsModeToPreset` per i preset) e mappa le righe DuckDB in Stremio Meta (`mapDuckDbRowToMeta`, `getDuckDbMetaDetails`), invocando la porta `./index` (`getTitles`, `getById`).
- [`candidati.js`](../src/indice/candidati.js) è il fornitore di candidati di gusto usati dal modulo profilo/pool: compila filtri DuckDB (`S.QUALITY`, `F.animeOf`, `F.notGenre`, `F.notKeyword`, soglie `hidden_gems`) e applica scoring VSM e cap di diversità via `ProfileScorer`.

---

## 4. `people.db`, FTS5 Tier 2, Tier 1 e Politica dei Titoli

### A. L'indice delle persone (`people.db` — [src/indice/people.js](../src/indice/people.js))

Scandire il JSON del cast su `movies.parquet` a ogni query costava **711 ms misurati** (26/11/2026); l'indice è un SQLite persistente (`better-sqlite3`, file `people.db` accanto a `titles_fts5.db`, override `PEOPLE_DB`) estratto dai parquet via DuckDB ([buildPeopleSelect](../src/indice/people.js#L128-L158)):

| Tabella | Schema / Indice | Scopo |
| :--- | :--- | :--- |
| `people` (FTS5) | `name_norm`, `tmdb_id`, `name`, `ruolo`, `titoli`, `popolarita` (`unicode61 remove_diacritics 2`) | Una riga per `(persona, ruolo)` (`actor`, `director`, `writer`, `creator`); esclude `adult = true`. Ordinamento: `popolarita DESC, titoli DESC`. |
| `people_words` | `word`, `person_rowid` + B-tree `people_words_word` | Ripiego per refusi sul primo o altri token: range scan `word >= prefisso AND word < limitePrefisso(prefisso)` (3 char, `FUZZY_CANDIDATI = 500`), poi Levenshtein `<= 2`. |

- **Schema DDL e soglie esatte** ([`src/indice/people.js`](../src/indice/people.js)):
  - Tabella `people` ([`:250-258`](../src/indice/people.js#L250-L258)): `CREATE VIRTUAL TABLE people USING fts5(name_norm, tmdb_id UNINDEXED, name UNINDEXED, ruolo UNINDEXED, titoli UNINDEXED, popolarita UNINDEXED, tokenize = 'unicode61 remove_diacritics 2')`.
  - Tabella `people_words` ([`:263`](../src/indice/people.js#L263)) e indice `people_words_word ON people_words(word)` ([`:297`](../src/indice/people.js#L297)): `word TEXT NOT NULL, person_rowid INTEGER NOT NULL`; in build vengono indicizzate solo parole con `length >= 2` ([`:286`](../src/indice/people.js#L286), `batchSize = 25000` a [`:213`](../src/indice/people.js#L213)).
  - Soglie di ricerca in `PeopleSearchClient.search(nome, { limit = 5, ruolo = null, minTitoli = 1 })` ([`:405-484`](../src/indice/people.js#L405-L484)): `sanitizePeopleQuery` ([`:68-76`](../src/indice/people.js#L68-L76)) appende `*` a ogni token; FTS5 legge `righeDaChiedere = Math.min(40, Math.max(limit, limit * 4))` ([`:414`](../src/indice/people.js#L414)); se FTS5 dà `0` righe, `_ricercaFuzzy` ([`:444-484`](../src/indice/people.js#L444-L484)) estrae prefissi unici di **3 caratteri** dai soli token di query con `length >= 3` ([`:447`](../src/indice/people.js#L447)), raccoglie al massimo `FUZZY_CANDIDATI = 500` rowid per prefisso ([`:49,457`](../src/indice/people.js#L49)) e filtra con distanza Levenshtein `<= DISTANZA_MASSIMA` (`2`, [`:41,477`](../src/indice/people.js#L41)).

> [!NOTE]
> **Due regole verificate sui dati reali**: (1) l'ordinamento usa la **somma delle popolarità** dei titoli, non il conteggio dei titoli (evita che doppiatori con molti titoli battano registi noti); (2) il limite sul numero di persone e `minTitoli` si applicano **dopo** `_aggrega`, che fonde più ruoli della stessa persona ([people.js:430-435,487-511](../src/indice/people.js#L430-L435)).

*Misure sul dump reale (26/11/2026, `.scratch/ricerca-senza-llm/spec.md` §8 e §10)*: build in ~14 s, 621.034 righe, ~100 MB su disco; lookup `leonardo dicaprio` ~1 ms, `cristopher nolan` (refuso) ~14 ms. Se il file manca o è corrotto (`brokenUntil` di 60 s), `PeopleSearchClient.search()` restituisce `[]` senza sollevare. Si costruisce con [`scripts/build-people-index.js`](../scripts/build-people-index.js) e automaticamente dal daemon al boot (se assente) e dopo ogni conversione dei parquet ([tmdbDumpDaemon.js:135,525-531](../services/tmdb-daemon/tmdbDumpDaemon.js#L135)).

### B. FTS5 Tier 2 (`titles_fts5.db` — [src/indice/tier2.js](../src/indice/tier2.js))

- **Sorgente**: [`buildTier2`](../src/indice/tier2.js#L264-L420) scarica il *daily export* TMDB (`fetchDailyExport`: `movie_ids_*.json.gz` + `tv_series_ids_*.json.gz`, escludendo `adult`) e ripiega sui parquet/JSONL locali se l'export non è raggiungibile. Non scrive più l'artefatto intermedio `tier2_titles.parquet` ([tier2.js:318-319](../src/indice/tier2.js#L318-L319)).
- **Schema**: tabella FTS5 `titles(id UNINDEXED, type UNINDEXED, title, original_title, popularity UNINDEXED, release_date UNINDEXED, tokenize = 'unicode61 remove_diacritics 2')`.
- **Query**: [`sanitizeFts5Query`](../src/indice/tier2.js#L59-L80) rimuove caratteri non alfanumerici, scarta operatori FTS (`AND`, `OR`, `NOT`, `NEAR`), quota ogni token e appende `*` all'ultimo token se lungo `>= 2` caratteri.
- **Ciclo di vita**: ricostruito dal daemon dopo la conversione parquet e al boot se `titles_fts5.db` manca ([tmdbDumpDaemon.js:135,516-522](../services/tmdb-daemon/tmdbDumpDaemon.js#L135)). *Conteggio storico*: ~1.485.129 titoli (misura del 26/11/2026 in `.scratch/ricerca-senza-llm/ricognizione.md`).

### C. Tier 1: Spool Append-Only e Promozione Lazy

La promozione Tier 2 → Tier 1 ([tier1Promotion.js](../src/indice/tier1Promotion.js), [tier1LazyPromotion.js](../src/indice/tier1LazyPromotion.js)) si attiva in modo fire-and-forget (`schedulePromotion`) quando `metaHandler` apre un titolo non presente nel Tier 1 locale:

1. [`promoteOnOpen`](../src/indice/tier1LazyPromotion.js#L62-L102) verifica un memo LRU in RAM (`MAX_MEMO_KEYS = 500`), poi controlla [`hasTier1Id`](../src/indice/tier1Promotion.js#L257-L273) prima sullo spool `promoted_*.jsonl` e poi su `master_*.jsonl`.
2. Se assente, scarica i dettagli tramite `TmdbDumpClient` (`fetchMovie`/`fetchTv`, soggetti alla policy di ingestione in [tmdbIngestPolicy.js](../services/tmdb-daemon/tmdbIngestPolicy.js)) e chiama [`promoteToTier1`](../src/indice/tier1Promotion.js#L301-L325).
3. **Spool per evitare lost-update**: quando la destinazione è `master_movies.jsonl` o `master_tv.jsonl`, `promoteToTier1` scrive in append su `promoted_movies.jsonl` / `promoted_tv.jsonl` (un solo scrittore per file). Al ciclo successivo, [`tmdbDumpStore.upsert`](../services/tmdb-daemon/tmdbDumpStore.js#L123-L199) rivendica lo spool rinominandolo in `.draining` e lo fonde nel master; `scripts/convert_to_parquet.js:201` legge `[master, spool]` se lo spool esiste.

### D. Politica dei Titoli (IT → EN → Originale) e Colonna `ita`

- **Ingestione**: [`TmdbDumpClient`](../services/tmdb-daemon/tmdbDumpClient.js#L294) richiede `translations` in `append_to_response` (anche per le serie a [riga 315](../services/tmdb-daemon/tmdbDumpClient.js#L315)); [`resolveIngestTitle`](../services/tmdb-daemon/tmdbDumpClient.js#L100-L140) seleziona italiano (se presente o latino) → inglese (`title_en`/`name_en`) → originale, salvando le colonne dedicate `title_en` (film) e `name_en` (serie).
- **Lettura**: [`DuckDbProvider.resolveDisplayTitle`](../src/indice/duckDbProvider.js#L264-L281) sceglie il primo titolo non-CJK tra italiano, inglese e originale.
- **Backfill**: [`scripts/backfill-cjk-titles.js`](../scripts/backfill-cjk-titles.js) rigenera i titoli compromessi da caratteri CJK (`--visible-only` di default).
- **Colonna `ita` (doppiaggio italiano)**: [`convert_to_parquet.js:77-87`](../scripts/convert_to_parquet.js#L77-L87) esegue una `LEFT JOIN` su `ita_annotations.jsonl` preservando i tre stati (`true`, `null`, `false`; riga assente = `false`). In DuckDB, [`ensureItaColumn`](../src/indice/duckDbStore.js#L769-L790) non copia più righe a caldo dal JSONL: aggiunge la colonna (`DEFAULT false`) solo per retrocompatibilità coi parquet vecchi ed esegue `CHECKPOINT;` per evitare replay di WAL obsoleti su DB scambiati.

---

## 5. Artefatti di `src/data/` e Asset Runtime

| Percorso | Versionato in git? | Produttore | Consumatori |
| :--- | :--- | :--- | :--- |
| [src/data/hierarchical_graph.json](../src/data/hierarchical_graph.json) | **Sì** | `services/keyword-graph/build_graph.py` (offline) | [HierarchicalGraph.js](../src/indice/HierarchicalGraph.js), `services/graph/upstream/spazi-trakt.py` |
| [src/data/sorelle-affini.json](../src/data/sorelle-affini.json) | **Sì** | [scripts/build-sorelle-affini.js](../scripts/build-sorelle-affini.js) (offline, `versione: 1`, 1.203 ancore, soglia ≥15% e ≥3 titoli comuni) | [src/ricerca/risolutori.js](../src/ricerca/risolutori.js#L142-L152) (`espandiConcetto`) |
| `master_*.jsonl`, `promoted_*.jsonl`, `*.parquet`, `catalog.duckdb*`, `titles_fts5.db`, `people.db`, `learned_names.db`, `export/` | **No** (volume `/data/tmdb` o `.cache/tmdb`) | `yaca-tmdb-daemon`, `scripts/convert_to_parquet.js`, `yaca-app` (`promoted_*`, `learned_names.db`) | Modulo Indice, Modulo Ricerca |

Dimensioni misurate sul workspace locale e stato `.gitignore` (misura al 04/12/2026 via `Get-ChildItem` + `git ls-files src/data/` + `git check-ignore -v`):

| Artefatto | Dimensione al 04/12/2026 | Stato git / regola `.gitignore` |
| :--- | :--- | :--- |
| `src/data/hierarchical_graph.json` | `1.033.340` B (~0,99 MiB) | Tracciato (`git ls-files src/data/`) |
| `src/data/sorelle-affini.json` | `57.487` B (~56 KiB) | Tracciato (`git ls-files src/data/`) |
| `.cache/tmdb/catalog.duckdb` | `164.900.864` B (~157,26 MiB) | Gitignorato ([`.gitignore:112`](../.gitignore#L112): `.cache`) |
| `.cache/tmdb/people.db` | `104.976.384` B (~100,11 MiB) | Gitignorato ([`.gitignore:112`](../.gitignore#L112): `.cache`) |
| `.cache/tmdb/movies.parquet` | `60.032.657` B (~57,25 MiB) | Gitignorato ([`.gitignore:112`](../.gitignore#L112) `.cache` e [`:171`](../.gitignore#L171) `*.parquet`) |
| `.cache/tmdb/tv.parquet` | `9.409.148` B (~8,97 MiB) | Gitignorato ([`.gitignore:112`](../.gitignore#L112) `.cache` e [`:171`](../.gitignore#L171) `*.parquet`) |
| `.cache/tmdb/ita_annotations.jsonl` | `1.002.432` B (~979 KiB) | Gitignorato ([`.gitignore:112`](../.gitignore#L112) `.cache` e [`:172`](../.gitignore#L172) `*.jsonl`) |
| `.cache/tmdb/learned_names.db` (+ `-shm` / `-wal`) | `12.288` B (+ `32.768` B / `0` B) | Gitignorato ([`.gitignore:112`](../.gitignore#L112): `.cache`) |
| `titles_fts5.db`, `master_*.jsonl` | *(assenti in `.cache/tmdb/` al 04/12/2026)* | Gitignorati in `.cache/` ([`.gitignore:112`](../.gitignore#L112)); `*.jsonl` ([`.gitignore:172`](../.gitignore#L172)) |

*(Nota: i vecchi file JS `presets.js`, `filters.js`, `itaAnnotations.js`, `keywordIds.js` e `bolle.json` non risiedono più in `src/data/`).*
