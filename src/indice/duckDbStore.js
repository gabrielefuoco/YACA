const duckdb = require('duckdb');
const path = require('path');
const fs = require('fs');

const TMDB_IMDB_CACHE_MAX = 500;

class DuckDbStore {
    constructor(options = {}) {
        this.db = null;
        this.con = null;
        this.isInitialized = false;
        
        const opts = typeof options === 'string' ? { basePath: options } : (options || {});

        // Determina il percorso della cache usando lo stesso pattern di tmdbDumpStore:
        // opzioni esplicite -> TMDB_DUMP_DIR -> /data/tmdb -> .cache/tmdb
        this.basePath = opts.basePath
            || (process.env.TMDB_DUMP_DIR ? path.resolve(process.env.TMDB_DUMP_DIR) : null)
            || (fs.existsSync('/data/tmdb') 
                ? '/data/tmdb' 
                : path.resolve(__dirname, '../../.cache/tmdb'));
            
        this.moviesParquetPath = opts.moviesParquetPath
            || path.join(this.basePath, 'movies.parquet');
        this.tvParquetPath = opts.tvParquetPath
            || path.join(this.basePath, 'tv.parquet');
        const configuredPath = opts.dbPath || process.env.DUCKDB_PATH || path.join(this.basePath, 'catalog.duckdb');
        if (configuredPath === ':memory:') {
            this.targetDbPath = ':memory:';
            this.stagingDbPath = ':memory:';
            this.dbPath = ':memory:';
        } else if (configuredPath.endsWith('.new')) {
            this.targetDbPath = configuredPath.slice(0, -4);
            this.stagingDbPath = configuredPath;
            this.dbPath = configuredPath;
        } else {
            this.targetDbPath = configuredPath;
            this.stagingDbPath = opts.stagingDbPath || process.env.DUCKDB_STAGING_PATH || `${configuredPath}.new`;
            this.dbPath = configuredPath;
        }

        this.masterMoviesJsonlPath = opts.masterMoviesJsonlPath || path.join(this.basePath, 'master_movies.jsonl');
        this.masterTvJsonlPath = opts.masterTvJsonlPath || path.join(this.basePath, 'master_tv.jsonl');

        // TMDB id → IMDb id letti dal dump: solo i risultati trovati (mai i "non trovato",
        // così un titolo promosso a Tier 1 dopo è visibile subito).
        this.tmdbImdbIdCache = new Map();
        this.dfMap = null;

        // Tracciamento identità file e riapertura automatica dopo scambio (Ticket 59)
        this.fileIdentity = null;
        this.lastIdentityCheckTime = 0;
        // Divieto breve dopo una riapertura fallita: si e' senza connessione, non si martella il file.
        this._riprovaDopo = 0;
        const envCheck = Number(process.env.DUCKDB_CHECK_INTERVAL_MS);
        this.checkIntervalMs = Number.isFinite(envCheck) && envCheck >= 0 ? envCheck : 10000;
        this.activeQueries = 0;
        this.reopenPromise = null;
        this._zeroActiveQueriesWaiters = [];
    }

    getStagingDbPath() {
        return this.stagingDbPath;
    }

    getTargetDbPath() {
        return this.targetDbPath;
    }

    _isLockConflictError(err) {
        if (!err || typeof err.message !== 'string') return false;
        const msg = err.message.toLowerCase();
        return msg.includes('conflicting lock')
            || msg.includes('could not set lock')
            || msg.includes('database is locked')
            || msg.includes('file is already open')
            || msg.includes('utilizzato da un altro processo')
            || msg.includes('used by another process')
            || (msg.includes('lock') && msg.includes('pid'));
    }

    async swapDatabase(fromPath = this.stagingDbPath, toPath = this.targetDbPath) {
        if (!fromPath || fromPath === ':memory:' || toPath === ':memory:') {
            return { swapped: false, reason: 'memory_or_empty' };
        }
        if (!fs.existsSync(fromPath)) {
            throw new Error(`File di staging non trovato per lo swap: ${fromPath}`);
        }

        if (this.db) {
            await this.close();
        }

        const targetDir = path.dirname(toPath);
        if (!fs.existsSync(targetDir)) {
            try { fs.mkdirSync(targetDir, { recursive: true }); } catch (_) {}
        }

        // Rimuovi eventuale vecchio WAL del target prima dello swap per evitare corruzione
        const oldTargetWal = `${toPath}.wal`;
        if (fs.existsSync(oldTargetWal)) {
            try { fs.unlinkSync(oldTargetWal); } catch (_) {}
        }

        // Swap atomico con retry limitato per Windows
        let renamed = false;
        let lastError = null;
        for (let attempt = 1; attempt <= 20; attempt++) {
            try {
                fs.renameSync(fromPath, toPath);
                renamed = true;
                break;
            } catch (err) {
                lastError = err;
                console.warn(`[swap attempt ${attempt}] ${err.code}: ${err.message}`);
                if (err.code === 'EEXIST') {
                    // ATTENZIONE — su Windows questo ramo NON è atomico, e su Linux non si prende mai.
                    // `fs.renameSync` sostituisce il file in un colpo solo su POSIX; su Windows solleva
                    // EEXIST se la destinazione esiste, quindi qui si deve cancellare e rinominare, e fra
                    // le due c'è una finestra in cui il target NON esiste: un lettore che la intercetta
                    // trova il file assente e riparte da un database vuoto ("Ricostruzione da zero").
                    // La produzione gira su Linux (mate), dove il ramo è irraggiungibile: le sonde e lo
                    // sviluppo su Windows sì. Non è una svista da correggere qui — su Windows non esiste
                    // una sostituzione atomica via rename — ma non va nemmeno chiamata «atomica» e basta.
                    try { fs.unlinkSync(toPath); } catch (_) {}
                    try {
                        fs.renameSync(fromPath, toPath);
                        renamed = true;
                        break;
                    } catch (e2) {
                        lastError = e2;
                    }
                }
                await new Promise(r => setTimeout(r, 100));
            }
        }

        if (!renamed) {
            throw lastError || new Error(`Impossibile rinominare ${fromPath} in ${toPath}`);
        }

        // Se c'è un WAL sullo staging, spostalo sul target
        const fromWal = `${fromPath}.wal`;
        if (fs.existsSync(fromWal)) {
            try {
                fs.renameSync(fromWal, `${toPath}.wal`);
            } catch (walErr) {
                if (walErr.code === 'EEXIST' || walErr.code === 'EPERM' || walErr.code === 'EBUSY') {
                    try { fs.unlinkSync(`${toPath}.wal`); } catch (_) {}
                    try { fs.renameSync(fromWal, `${toPath}.wal`); } catch (_) {}
                }
            }
        }

        this.dbPath = toPath;
        console.log(`[DuckDB Store] Swap atomico completato con successo: ${fromPath} -> ${toPath}`);
        return { swapped: true, from: fromPath, to: toPath };
    }

    /**
     * Gli id anime certificati, per tipo. Chi ha bisogno di sapere *quali titoli sono anime*
     * lo chiede al proprietario del modello (decisione 31) invece di frugare nei suoi Set.
     * Tollerante verso gli store finti dei test, che non hanno l'accessore.
     */
    _animeIdsByType() {
        const { animeMappingStore } = require('../anime');
        if (animeMappingStore && typeof animeMappingStore.idsByType === 'function') {
            return animeMappingStore.idsByType();
        }
        return { movie: [], tv: [] };
    }

    async rebuildAndSwap(options = {}) {
        await this.close();
        await this.init({ ...options, forceRebuild: true, staging: true });
        await this.close();
        return this.swapDatabase(this.stagingDbPath, this.targetDbPath);
    }

    _cleanupDbFiles(filePath) {
        if (!filePath || filePath === ':memory:') return;
        const targets = [filePath, `${filePath}.wal`];
        for (const target of targets) {
            try {
                if (fs.existsSync(target)) fs.unlinkSync(target);
            } catch (_) {}
        }
    }

    _isDatabaseFresh() {
        if (!fs.existsSync(this.dbPath)) return false;
        try {
            const dbStat = fs.statSync(this.dbPath);
            if (dbStat.size === 0) return false;

            // Se esiste movies.parquet, catalog.duckdb deve essere >= movies.parquet
            if (fs.existsSync(this.moviesParquetPath)) {
                const moviesStat = fs.statSync(this.moviesParquetPath);
                if (moviesStat.mtimeMs > dbStat.mtimeMs) return false;
            }

            // Se esiste tv.parquet, catalog.duckdb deve essere >= tv.parquet
            if (fs.existsSync(this.tvParquetPath)) {
                const tvStat = fs.statSync(this.tvParquetPath);
                if (tvStat.mtimeMs > dbStat.mtimeMs) return false;
            }

            // Se esistono i JSONL master, catalog.duckdb deve essere >= JSONL
            if (fs.existsSync(this.masterMoviesJsonlPath)) {
                const jsonlStat = fs.statSync(this.masterMoviesJsonlPath);
                if (jsonlStat.mtimeMs > dbStat.mtimeMs) return false;
            }
            if (fs.existsSync(this.masterTvJsonlPath)) {
                const jsonlStat = fs.statSync(this.masterTvJsonlPath);
                if (jsonlStat.mtimeMs > dbStat.mtimeMs) return false;
            }

            return true;
        } catch (_) {
            return false;
        }
    }

    _openDb(dbFile) {
        return new Promise((resolve, reject) => {
            const db = new duckdb.Database(dbFile, { max_memory: '2GB' }, (err) => {
                if (err) return reject(err);
                resolve(db);
            });
        });
    }

    _exec(con, sql) {
        return new Promise((resolve, reject) => {
            con.exec(sql, (err) => {
                if (err) reject(err);
                else resolve();
            });
        });
    }

    _all(con, sql, params = []) {
        return new Promise((resolve, reject) => {
            con.all(sql, ...params, (err, rows) => {
                if (err) reject(err);
                else resolve(rows);
            });
        });
    }

    _closeCon(con) {
        if (!con) return Promise.resolve();
        return new Promise((resolve) => {
            try {
                con.close(() => resolve());
            } catch (_) {
                resolve();
            }
        });
    }

    _closeDb(db) {
        if (!db) return Promise.resolve();
        return new Promise((resolve) => {
            try {
                db.close(() => {
                    if (process.platform === 'win32') {
                        if (global.gc) {
                            try { global.gc(); } catch (_) {}
                        } else {
                            try { for (let i = 0; i < 50; i++) Buffer.alloc(1024 * 1024); } catch (_) {}
                        }
                    }
                    resolve();
                });
            } catch (_) {
                resolve();
            }
        });
    }

    async _verifyDatabase(con) {
        const tables = await this._all(con, "SELECT table_name FROM duckdb_tables WHERE schema_name = 'main';");
        const tableNames = new Set((tables || []).map(t => t.table_name));

        if (!tableNames.has('movies') || !tableNames.has('tv') || !tableNames.has('anime_mappings')) {
            throw new Error(`Tabelle obbligatorie mancanti (trovate: ${Array.from(tableNames).join(', ')})`);
        }

        if (fs.existsSync(this.moviesParquetPath)) {
            const mRows = await this._all(con, "SELECT count(*) AS n FROM movies;");
            const count = Number(mRows && mRows[0] ? mRows[0].n : 0);
            if (count === 0) throw new Error("Tabella movies presente ma vuota nonostante movies.parquet esista");
            await this._all(con, "SELECT fts_main_movies.match_bm25(id, 'the') FROM movies LIMIT 1;");
            await this._all(con, "SELECT watch_providers_us, title_en FROM movies LIMIT 1;");
        }

        if (fs.existsSync(this.tvParquetPath)) {
            const tvRows = await this._all(con, "SELECT count(*) AS n FROM tv;");
            const count = Number(tvRows && tvRows[0] ? tvRows[0].n : 0);
            if (count === 0) throw new Error("Tabella tv presente ma vuota nonostante tv.parquet esista");
            await this._all(con, "SELECT fts_main_tv.match_bm25(id, 'the') FROM tv LIMIT 1;");
            await this._all(con, "SELECT watch_providers_us, name_en FROM tv LIMIT 1;");
        }

        await this._all(con, "SELECT count(*) FROM anime_mappings;");
        return true;
    }

    _recordFileIdentity(filePath = this.dbPath) {
        if (!filePath || filePath === ':memory:') {
            this.fileIdentity = null;
            this.lastIdentityCheckTime = Date.now();
            return;
        }
        try {
            if (fs.existsSync(filePath)) {
                const stat = fs.statSync(filePath);
                this.fileIdentity = { mtimeMs: stat.mtimeMs, size: stat.size };
                this.lastIdentityCheckTime = Date.now();
            } else {
                this.fileIdentity = null;
            }
        } catch (_) {
            this.fileIdentity = null;
        }
    }

    /**
     * Apre il database persistente e lo valida (FTS caricato, schema verificato).
     *
     * Non tocca `this.db`/`this.con`: chi chiama decide quando il nuovo handle subentra. È la
     * differenza che evita l'outage descritto in `_reopenDueToSwap`.
     */
    async _apriEValida() {
        const db = await this._openDb(this.dbPath);
        let con = null;
        try {
            con = db.connect();
            await this._exec(con, "INSTALL fts;");
            await this._exec(con, "LOAD fts;");
            await this._exec(con, "SET scalar_subquery_error_on_multiple_rows=false;");
            await this._verifyDatabase(con);
            return { db, con };
        } catch (err) {
            await this._closeCon(con);
            await this._closeDb(db);
            throw err;
        }
    }

    async _openPersistentWithRetry(options = {}) {
        const maxRetries = Number(options.maxRetries || process.env.DUCKDB_LOCK_MAX_RETRIES || 3);
        const retryDelayMs = Number(options.retryDelayMs || process.env.DUCKDB_LOCK_RETRY_DELAY_MS || 2000);
        let lastErr = null;

        for (let attempt = 1; attempt <= maxRetries; attempt++) {
            try {
                const { db, con } = await this._apriEValida();
                return { success: true, db, con };
            } catch (err) {
                lastErr = err;

                if (this._isLockConflictError(err) && attempt < maxRetries) {
                    const delay = retryDelayMs * attempt;
                    console.warn(`[DuckDB Store] Lock conteso su ${this.dbPath} (tentativo ${attempt}/${maxRetries}: ${err.message}). Attesa di ${delay}ms...`);
                    await new Promise(r => setTimeout(r, delay));
                    continue;
                }
                break;
            }
        }
        return { success: false, error: lastErr };
    }

    async ensureFreshHandle(forceCheck = false, options = {}) {
        if (!this.isInitialized || !this.dbPath || this.dbPath === ':memory:') {
            return;
        }

        // Se siamo su staging (.new), è la build del daemon: la riapertura serve solo all'app sul file target
        if (this.stagingDbPath && this.dbPath === this.stagingDbPath) {
            return;
        }

        if (this.reopenPromise) {
            await this.reopenPromise;
            return;
        }

        // Senza connessione — init fallita, o un tentativo di riapertura che l'aveva azzerata — si
        // riapre subito, con un divieto breve se il file è ancora occupato. Aspettare che il file
        // cambi di nuovo identità vorrebbe dire servire cataloghi vuoti fino al prossimo ciclo del
        // daemon, cioè fino a un'ora.
        if (!this.con) {
            if (Date.now() < (this._riprovaDopo || 0)) return;

            this.reopenPromise = (async () => {
                const res = await this._openPersistentWithRetry(options);
                if (!res.success) {
                    this._riprovaDopo = Date.now() + this.checkIntervalMs;
                    return;
                }
                this.db = res.db;
                this.con = res.con;
                this._riprovaDopo = 0;
                this._recordFileIdentity(this.dbPath);
                this.lastIdentityCheckTime = Date.now();
                console.log('[DuckDB Store] Connessione ripristinata.');
            })();

            try {
                await this.reopenPromise;
            } catch (_err) {
                this._riprovaDopo = Date.now() + this.checkIntervalMs;
            } finally {
                this.reopenPromise = null;
            }
            return;
        }

        const now = Date.now();
        if (!forceCheck && (now - this.lastIdentityCheckTime < this.checkIntervalMs)) {
            return;
        }

        this.lastIdentityCheckTime = now;

        let currentStat = null;
        try {
            if (fs.existsSync(this.dbPath)) {
                currentStat = fs.statSync(this.dbPath);
            }
        } catch (_) {
            return;
        }

        if (!currentStat) {
            return;
        }

        if (!this.fileIdentity) {
            this.fileIdentity = { mtimeMs: currentStat.mtimeMs, size: currentStat.size };
            return;
        }

        const hasChanged = currentStat.mtimeMs !== this.fileIdentity.mtimeMs 
            || currentStat.size !== this.fileIdentity.size;

        if (!hasChanged) {
            return;
        }

        const repopulatePostReopen = async () => {
            // Post-reapertura: aggiornamento anime mappings e cache DF sul nuovo handle
            try {
                const idsByType = this._animeIdsByType();
                if (idsByType.movie.length > 0 || idsByType.tv.length > 0) {
                    await this.updateAnimeMapping(idsByType, { skipFreshCheck: true })
                        .catch(e => console.error('[DuckDB Store] Errore updateAnimeMapping post-reopen:', e));
                }
            } catch (_) {}

            await this.ensureItaColumn()
                .catch(e => console.warn('[DuckDB Store] Warning ensureItaColumn post-reopen:', e.message));

            await this.buildDfCache({ skipFreshCheck: true })
                .catch(e => console.warn('[DuckDB Store] Warning buildDfCache post-reopen:', e.message));
        };

        // Ticket 60: La barriera copre l'INTERA operazione (riapertura file E ripopolamento tabelle/cache)
        this.reopenPromise = (async () => {
            const sostituito = await this._reopenDueToSwap(options);
            if (sostituito) await repopulatePostReopen();
        })();

        try {
            await this.reopenPromise;
        } finally {
            this.reopenPromise = null;
        }
    }

    /**
     * Sostituisce l'handle dopo che il daemon ha scambiato il file.
     *
     * L'ordine conta: si apre e si valida il NUOVO handle, e solo dopo si chiude il vecchio. Prima
     * era il contrario (chiudi → apri), e bastava un lock conteso — il daemon che tiene il file, o
     * un handle nostro non ancora rilasciato — perché il processo restasse senza `con`: ogni
     * catalogo a filtri rispondeva `[]` con `Cannot read properties of null (reading 'all')`
     * finché il file non cambiava di nuovo identità, cioè fino a un'ora. Servito vuoto, non rotto.
     *
     * @returns {Promise<boolean>} true se l'handle è stato sostituito
     */
    async _reopenDueToSwap(options = {}) {
        while (this.activeQueries > 0) {
            await new Promise(resolve => {
                this._zeroActiveQueriesWaiters.push(resolve);
            });
        }

        const res = await this._openPersistentWithRetry(options);
        if (!res.success) {
            // Il vecchio handle resta al suo posto e continua a rispondere (le tabelle sono in RAM).
            // Si riprova al prossimo giro: un guasto di riapertura non spegne il database.
            console.error(`[DuckDB Store] Database scambiato non ancora leggibile (${res.error ? res.error.message : 'sconosciuto'}): resto sul vecchio handle e riprovo.`);
            return false;
        }

        const oldCon = this.con;
        const oldDb = this.db;
        this.db = res.db;
        this.con = res.con;
        this._recordFileIdentity(this.dbPath);

        await this._closeCon(oldCon);
        await this._closeDb(oldDb);

        console.log('[DuckDB Store] Database scambiato: riaperto');
        return true;
    }

    async init(options = {}) {
        const forceRebuild = Boolean(options && options.forceRebuild);
        const staging = Boolean(options && options.staging);
        if (this.isInitialized && !forceRebuild) return this.initPromise;
        if (this.initPromise && !forceRebuild) return this.initPromise;

        if (!fs.existsSync(this.basePath)) {
            try { fs.mkdirSync(this.basePath, { recursive: true }); } catch (_) {}
        }

        console.log(`[DuckDB Store] Inizializzazione in corso...`);
        if (!fs.existsSync(this.moviesParquetPath) && !fs.existsSync(this.tvParquetPath)) {
            console.warn(`[DuckDB Store] Attenzione: File Parquet non trovati in ${this.basePath}.`);
            console.warn(`[DuckDB Store] DuckDB è avviato in memoria vuota. Per favore attendi la fine del sync o lancia scripts/convert_to_parquet.js`);
        }

        this.initPromise = (async () => {
            const isMemory = this.dbPath === ':memory:';
            let reopened = false;

            // 1. Prova a riaprire il database persistente esistente se fresco e non forzato
            if (!isMemory && !forceRebuild && !staging && this._isDatabaseFresh()) {
                const res = await this._openPersistentWithRetry(options);
                if (res.success) {
                    this.db = res.db;
                    this.con = res.con;
                    this._recordFileIdentity(this.dbPath);
                    this._riprovaDopo = 0;
                    reopened = true;
                    console.log(`[DuckDB Store] Database persistente valido riaperto con successo da ${this.dbPath}.`);
                } else {
                    console.warn(`[DuckDB Store] Database persistente esistente non valido o corrotto (${res.error ? res.error.message : 'sconosciuto'}). Ricostruzione da zero...`);
                    if (!this._isLockConflictError(res.error)) {
                        this._cleanupDbFiles(this.dbPath);
                    }
                    reopened = false;
                }
            }

            // 2. Se non è stato possibile riaprirlo, procedi con la costruzione completa
            if (!reopened) {
                let targetDbPath;
                if (isMemory) {
                    targetDbPath = ':memory:';
                } else if (staging) {
                    targetDbPath = this.stagingDbPath;
                } else {
                    targetDbPath = `${this.dbPath}.tmp`;
                }

                if (!isMemory) {
                    this._cleanupDbFiles(targetDbPath);
                }

                let buildDb = null;
                let buildCon = null;
                try {
                    buildDb = await this._openDb(targetDbPath);
                    buildCon = buildDb.connect();

                    await this._exec(buildCon, "INSTALL fts;");
                    await this._exec(buildCon, "LOAD fts;");
                    await this._exec(buildCon, "SET scalar_subquery_error_on_multiple_rows=false;");

                    if (fs.existsSync(this.moviesParquetPath)) {
                        await this._exec(buildCon, `DROP TABLE IF EXISTS movies;`);
                        await this._exec(buildCon, `CREATE TABLE movies AS SELECT * FROM read_parquet('${this.moviesParquetPath.replace(/\\/g, '/')}');`);
                        await this._exec(buildCon, `PRAGMA create_fts_index('movies', 'id', 'title', 'original_title');`);
                    } else {
                        await this._exec(buildCon, `CREATE TABLE IF NOT EXISTS movies (id BIGINT, title VARCHAR, original_title VARCHAR, overview VARCHAR, poster_path VARCHAR, backdrop_path VARCHAR, release_date VARCHAR, vote_average DOUBLE, vote_count BIGINT, popularity DOUBLE, genres VARCHAR, keywords VARCHAR, watch_providers_it VARCHAR, watch_providers_us VARCHAR, production_companies VARCHAR, production_countries VARCHAR, original_language VARCHAR, adult BOOLEAN, title_en VARCHAR);`);
                    }

                    if (fs.existsSync(this.tvParquetPath)) {
                        await this._exec(buildCon, `DROP TABLE IF EXISTS tv;`);
                        await this._exec(buildCon, `CREATE TABLE tv AS SELECT * FROM read_parquet('${this.tvParquetPath.replace(/\\/g, '/')}');`);
                        await this._exec(buildCon, `PRAGMA create_fts_index('tv', 'id', 'name', 'original_name');`);
                    } else {
                        await this._exec(buildCon, `CREATE TABLE IF NOT EXISTS tv (id BIGINT, name VARCHAR, original_name VARCHAR, overview VARCHAR, poster_path VARCHAR, backdrop_path VARCHAR, first_air_date VARCHAR, last_air_date VARCHAR, vote_average DOUBLE, vote_count BIGINT, popularity DOUBLE, genres VARCHAR, keywords VARCHAR, watch_providers_it VARCHAR, watch_providers_us VARCHAR, networks VARCHAR, production_companies VARCHAR, production_countries VARCHAR, original_language VARCHAR, number_of_seasons INTEGER, number_of_episodes INTEGER, status VARCHAR, adult BOOLEAN, name_en VARCHAR);`);
                    }

                    await this._exec(buildCon, `DROP TABLE IF EXISTS anime_mappings;`);
                    await this._exec(buildCon, `CREATE TABLE anime_mappings (tmdb_id BIGINT, tipo VARCHAR, PRIMARY KEY (tmdb_id, tipo));`);

                    await this._exec(buildCon, 'ALTER TABLE movies ADD COLUMN IF NOT EXISTS watch_providers_us VARCHAR;');
                    await this._exec(buildCon, 'ALTER TABLE tv ADD COLUMN IF NOT EXISTS watch_providers_us VARCHAR;');
                    await this._exec(buildCon, 'ALTER TABLE movies ADD COLUMN IF NOT EXISTS title_en VARCHAR;');
                    await this._exec(buildCon, 'ALTER TABLE tv ADD COLUMN IF NOT EXISTS name_en VARCHAR;');
                    await this._exec(buildCon, 'ALTER TABLE tv ADD COLUMN IF NOT EXISTS last_air_date VARCHAR;');

                    console.log(`[DuckDB Store] Tabelle caricate in RAM e indici FTS creati con successo.`);

                    if (staging) {
                        this.db = buildDb;
                        this.con = buildCon;
                        this.dbPath = this.stagingDbPath;
                        this._recordFileIdentity(this.stagingDbPath);
                    } else if (!isMemory) {
                        await this._closeCon(buildCon);
                        buildCon = null;
                        await this._closeDb(buildDb);
                        buildDb = null;

                        await this.swapDatabase(targetDbPath, this.dbPath);

                        this.db = await this._openDb(this.dbPath);
                        this.con = this.db.connect();
                        await this._exec(this.con, "INSTALL fts;");
                        await this._exec(this.con, "LOAD fts;");
                        await this._exec(this.con, "SET scalar_subquery_error_on_multiple_rows=false;");
                        this._recordFileIdentity(this.dbPath);
                    } else {
                        this.db = buildDb;
                        this.con = buildCon;
                        this.fileIdentity = null;
                    }
                } catch (buildErr) {
                    await this._closeCon(buildCon);
                    await this._closeDb(buildDb);
                    if (!isMemory) this._cleanupDbFiles(targetDbPath);
                    this.initPromise = null;
                    throw buildErr;
                }
            }

            this.isInitialized = true;

            // Seeding anime mappings post-init se presenti
            const idsByType = this._animeIdsByType();
            if (idsByType.movie.length > 0 || idsByType.tv.length > 0) {
                await this.updateAnimeMapping(idsByType).catch(e => console.error('[DuckDB Store] Errore updateAnimeMapping post-init:', e));
            }

            await this.ensureItaColumn()
                .catch(e => console.warn('[DuckDB Store] Warning ensureItaColumn post-init:', e.message));

            await this.buildDfCache().catch(e => console.warn('[DuckDB Store] Warning buildDfCache:', e.message));
        })();

        return this.initPromise;
    }

    async updateAnimeMapping(idsByType, options = {}) {
        if (!options?.skipFreshCheck) {
            await this.ensureFreshHandle();
        }

        if (!this.isInitialized) {
            await this.init();
        }
        
        // Ticket 13: validazione rigorosa della forma { movie, tv }. Qualsiasi altra forma genera console.warn e no-op (mai indovinare il tipo).
        const isValidIterable = (val) => Array.isArray(val) || (val !== null && typeof val === 'object' && typeof val[Symbol.iterator] === 'function');
        if (!idsByType || typeof idsByType !== 'object' || Array.isArray(idsByType) || !isValidIterable(idsByType.movie) || !isValidIterable(idsByType.tv)) {
            console.warn('[DuckDB Store] updateAnimeMapping: forma non valida (richiesto { movie: [...], tv: [...] }), no-op');
            return;
        }

        const normalizeList = (rawList) => {
            let list = [];
            if (Array.isArray(rawList)) {
                list = rawList;
            } else if (rawList && typeof rawList[Symbol.iterator] === 'function') {
                list = Array.from(rawList);
            } else if (rawList !== null && rawList !== undefined) {
                list = [rawList];
            }

            const validIds = [];
            let invalidCount = 0;

            for (const rawId of list) {
                let str = String(rawId || '').trim();
                if (!str) {
                    invalidCount++;
                    continue;
                }
                // Rimuove prefissi noti come tmdb_show:, tmdb_movie:, o qualsiasi prefisso alfabetico con underscore
                str = str.replace(/^(?:[a-zA-Z][a-zA-Z0-9_]*:)+/, '');
                // Estrae la parte prima di ':' (suffisso stagione, es. 12345:1 -> 12345)
                const idPart = str.split(':')[0].trim();
                const clean = Number(idPart);
                if (Number.isInteger(clean) && clean > 0) {
                    validIds.push(clean);
                } else {
                    invalidCount++;
                }
            }

            const uniqueIds = Array.from(new Set(validIds));
            return { uniqueIds, invalidCount, totalCount: list.length };
        };

        const movieNorm = normalizeList(idsByType.movie);
        const tvNorm = normalizeList(idsByType.tv);

        this.activeQueries++;
        try {
            return await new Promise((resolve, reject) => {
                let sql = `
                    DROP TABLE IF EXISTS anime_mappings;
                    CREATE TABLE anime_mappings (tmdb_id BIGINT, tipo VARCHAR, PRIMARY KEY (tmdb_id, tipo));
                `;

                const rows = [
                    ...movieNorm.uniqueIds.map(id => `(${id}, 'movie')`),
                    ...tvNorm.uniqueIds.map(id => `(${id}, 'tv')`)
                ];

                if (rows.length > 0) {
                    // Inserimento a blocchi per evitare limiti su dimensioni query SQL
                    const chunkSize = 2000;
                    for (let i = 0; i < rows.length; i += chunkSize) {
                        const chunk = rows.slice(i, i + chunkSize);
                        sql += `\nINSERT INTO anime_mappings VALUES ${chunk.join(',')};`;
                    }
                }

                this.con.exec(sql, (err) => {
                    if (err) {
                        console.error('[DuckDB Store] Errore aggiornamento tabella anime_mappings:', err);
                        return reject(err);
                    }
                    const totalInserted = movieNorm.uniqueIds.length + tvNorm.uniqueIds.length;
                    console.log(`[DuckDB Store] Tabella anime_mappings creata in RAM con ${totalInserted} anime certificati (${movieNorm.uniqueIds.length} movie, ${tvNorm.uniqueIds.length} tv).`);
                    resolve();
                });
            });
        } finally {
            this.activeQueries--;
            if (this.activeQueries === 0 && this._zeroActiveQueriesWaiters.length > 0) {
                const waiters = this._zeroActiveQueriesWaiters.slice();
                this._zeroActiveQueriesWaiters.length = 0;
                for (const w of waiters) w();
            }
        }
    }

    /**
     * Garantisce che la colonna `ita` esista nelle tabelle in RAM.
     *
     * Non copia più i dati dal file: la colonna la scrive `convert_to_parquet` a ogni conversione
     * (il daemon ri-converte ogni ora), quindi qui serve solo il caso del parquet vecchio, dove la
     * colonna manca e un filtro `onlyIta` fallirebbe con un errore di binder.
     *
     * Prima qui c'era un allineamento a caldo dal JSONL (UPDATE + CHECKPOINT): comprava meno di
     * un'ora di freschezza e ci è costato il caso del WAL rigiocato contro il database scambiato.
     */
    async ensureItaColumn() {
        if (!this.con) return { ok: false, reason: 'no_connection' };
        this.activeQueries++;
        try {
            await this._exec(this.con, 'ALTER TABLE movies ADD COLUMN IF NOT EXISTS ita BOOLEAN DEFAULT false;');
            await this._exec(this.con, 'ALTER TABLE tv ADD COLUMN IF NOT EXISTS ita BOOLEAN DEFAULT false;');
            await this._exec(this.con, 'ALTER TABLE tv ADD COLUMN IF NOT EXISTS last_air_date VARCHAR;');
            // Il WAL è legato al PATH: se resta in giro, lo swap del daemon lo rigioca contro il
            // database nuovo. Il CHECKPOINT lo consuma qui.
            await this._exec(this.con, 'CHECKPOINT;');
            return { ok: true };
        } catch (err) {
            console.warn('[DuckDB Store] Warning ensureItaColumn:', err.message);
            return { ok: false, reason: err.message };
        } finally {
            this.activeQueries--;
            if (this.activeQueries === 0 && this._zeroActiveQueriesWaiters.length > 0) {
                const waiters = this._zeroActiveQueriesWaiters.slice();
                this._zeroActiveQueriesWaiters.length = 0;
                for (const w of waiters) w();
            }
        }
    }

    async query(sql, params = [], options = {}) {
        let opt = options;
        if (params && !Array.isArray(params) && typeof params === 'object') {
            opt = params;
            params = [];
        }

        if (!opt?.skipFreshCheck) {
            await this.ensureFreshHandle();
        }

        if (!this.isInitialized) {
            await this.init();
        }

        if (typeof sql === 'object' && sql !== null && typeof sql.sql === 'string') {
            params = sql.params || [];
            sql = sql.sql;
        }

        this.activeQueries++;
        try {
            return await new Promise((resolve, reject) => {
                // Protezione query a tabelle vuote
                if (/\bFROM\s+movies\b/i.test(sql) && !fs.existsSync(this.moviesParquetPath)) {
                    return resolve([]); 
                }
                if (/\bFROM\s+tv\b/i.test(sql) && !fs.existsSync(this.tvParquetPath)) {
                    return resolve([]); 
                }
                
                // Usiamo con.all per ottenere tutti i risultati come array di oggetti JS
                this.con.all(sql, ...params, (err, res) => {
                    if (err) {
                        console.error(`[DuckDB Store] Errore Query: ${sql}`, err);
                        return reject(err);
                    }
                    resolve(res);
                });
            });
        } finally {
            this.activeQueries--;
            if (this.activeQueries === 0 && this._zeroActiveQueriesWaiters.length > 0) {
                const waiters = this._zeroActiveQueriesWaiters.slice();
                this._zeroActiveQueriesWaiters.length = 0;
                for (const w of waiters) w();
            }
        }
    }

    async queryRaw(sql, params) {
        if (params !== undefined) {
            return this.query(sql, params);
        }
        return this.query(sql);
    }

    /**
     * Risolve un array di IMDb ID (tt...) in { tmdbId, type } via parquet DuckDB in-memory.
     * @param {string[]} imdbIds
     * @returns {Promise<Record<string, { tmdbId: number, type: 'movie'|'tv' }>>}
     */
    async resolveImdbIds(imdbIds) {
        if (!Array.isArray(imdbIds) || imdbIds.length === 0) return {};
        if (!this.isInitialized) await this.init();

        const cleanIds = Array.from(new Set(
            imdbIds
                .map(id => String(id || '').trim())
                .filter(id => /^tt\d+$/.test(id))
        ));
        if (cleanIds.length === 0) return {};

        const mapping = {};
        const chunkSize = 500;
        for (let i = 0; i < cleanIds.length; i += chunkSize) {
            const chunk = cleanIds.slice(i, i + chunkSize);
            const inList = chunk.map(id => `'${id}'`).join(',');
            const sql = `
                SELECT id, imdb_id, 'movie' as type FROM movies WHERE imdb_id IN (${inList})
                UNION ALL
                SELECT id, imdb_id, 'tv' as type FROM tv WHERE imdb_id IN (${inList})
            `;
            try {
                const rows = await this.query(sql);
                for (const row of (rows || [])) {
                    if (row.imdb_id && row.id) {
                        mapping[row.imdb_id] = {
                            tmdbId: Number(row.id),
                            type: row.type === 'tv' ? 'tv' : 'movie'
                        };
                    }
                }
            } catch (err) {
                console.error('[DuckDbStore] Errore resolveImdbIds:', err.message);
            }
        }
        return mapping;
    }

    /**
     * Risolve TMDB id → IMDb id leggendo la colonna `imdb_id` dei parquet (`movies`/`tv`).
     *
     * È il verso opposto di `resolveImdbIds`, e serve a non fare richieste di rete: se il titolo
     * è nel dump (Tier 1) l'id IMDb è già qui, quindi non serve chiederlo a TMDB. Quando il
     * titolo non c'è — cioè è la coda lunga — semplicemente non risponde, e il chiamante cade
     * sulla strada che usava prima (cache `tmdb_imdb_id`, e rete solo se proprio serve).
     *
     * Non è una cache: se il titolo viene promosso a Tier 1 la risposta cambia subito, quindi
     * qui si tengono solo gli id trovati (bounded), mai i "non trovato".
     *
     * @param {Array<string|number>} tmdbIds
     * @param {'movie'|'tv'|'both'} [type] Tabella da leggere (default: entrambe).
     * @returns {Promise<Record<string, string>>} `{ '<tmdbId>': 'tt…' }`
     */
    async resolveTmdbToImdb(tmdbIds, type = 'both') {
        if (!Array.isArray(tmdbIds) || tmdbIds.length === 0) return {};

        const wanted = type === 'movie' || type === 'tv' ? type : 'both';
        const ids = Array.from(new Set(
            tmdbIds
                .map(raw => Number(String(raw ?? '').replace(/^tmdb:/i, '').trim()))
                .filter(n => Number.isInteger(n) && n > 0)
        ));
        if (ids.length === 0) return {};

        const mapping = {};
        const tables = wanted === 'both' ? ['movies', 'tv'] : [wanted === 'movie' ? 'movies' : 'tv'];
        const inList = ids.join(',');

        for (const table of tables) {
            // Senza parquet non c'è dump: si risponde vuoto **senza** inizializzare DuckDB,
            // così questa strada non può costringere un cold start a un processo che
            // del dump (per ora) non si serve.
            const parquetPath = table === 'movies' ? this.moviesParquetPath : this.tvParquetPath;
            if (!fs.existsSync(parquetPath)) continue;

            const rows = await this.resolveTmdbToImdbUncached(table, inList);
            for (const row of rows) {
                const imdbId = row.imdb_id ? String(row.imdb_id).trim() : '';
                if (!/^tt\d+$/.test(imdbId)) continue;
                const key = String(Number(row.id));
                if (!mapping[key]) {
                    mapping[key] = imdbId;
                    this.rememberTmdbImdbId(key, imdbId);
                }
            }
        }

        for (const id of ids) {
            const key = String(id);
            if (mapping[key]) continue;
            const cached = this.tmdbImdbIdCache.get(key);
            if (cached) mapping[key] = cached;
        }

        return mapping;
    }

    /**
     * Lettura singola dal dump, con cache dei soli risultati trovati.
     * @param {string} table `movies` o `tv`.
     * @param {string} inList Lista di id già sanitizzata (interi separati da virgola).
     * @returns {Promise<Array<{id: number, imdb_id: string}>>}
     */
    async resolveTmdbToImdbUncached(table, inList) {
        const sql = `SELECT CAST(id AS BIGINT) AS id, imdb_id FROM ${table} WHERE id IN (${inList})`;
        try {
            const rows = await this.query(sql);
            return Array.isArray(rows) ? rows : [];
        } catch (err) {
            // Dump vecchio senza la colonna `imdb_id`, tabella assente, parquet non
            // caricato: degrado deciso, il chiamante cade sulla strada che usava prima.
            console.warn('[DuckDbStore] resolveTmdbToImdb: lettura da', table, 'fallita:', err.message);
            return [];
        }
    }

    /** Cache bounded dei soli id trovati nel dump (bounded FIFO, come le altre mappe in RAM). */
    rememberTmdbImdbId(key, imdbId) {
        if (this.tmdbImdbIdCache.size >= TMDB_IMDB_CACHE_MAX) {
            const oldest = this.tmdbImdbIdCache.keys().next().value;
            if (oldest !== undefined) this.tmdbImdbIdCache.delete(oldest);
        }
        this.tmdbImdbIdCache.set(key, imdbId);
    }

    /**
     * Calcola e memorizza in RAM la tabella dei Document Frequencies (DF)
     * per il calcolo della rarità dolce nel DNA.
     *
     * Dalla stessa lettura costruisce anche la mappa id <-> nome delle keyword
     * (ticket «il livello latente»): il grafo gerarchico è indicizzato per NOME,
     * mentre parquet, preset e ProfileBuilder consegnano ID. Senza la mappa un id
     * non raggiunge `L1:`-`L5:` e il contenuto del DNA dipendeva dall'ordine delle
     * richieste nel processo. Costo: zero query in più — le keyword si leggono già
     * tutte qui per la rarità.
     */
    async buildDfCache(options = {}) {
        if (!this.isInitialized) return;
        try {
            const genresRes = await this.query(`
                SELECT 'g:' || (json_extract(g, '$.id')::VARCHAR) as k, count(*) as df
                FROM (
                    SELECT unnest(from_json(genres, '["JSON"]')) as g FROM movies WHERE genres IS NOT NULL
                    UNION ALL
                    SELECT unnest(from_json(genres, '["JSON"]')) as g FROM tv WHERE genres IS NOT NULL
                ) GROUP BY k
            `, [], options);
            const kwRes = await this.query(`
                SELECT 'k:' || (k->>'id') as k, max(k->>'name') as name, count(*) as df
                FROM (
                    SELECT unnest(from_json(keywords, '["JSON"]')) as k FROM movies WHERE keywords IS NOT NULL
                    UNION ALL
                    SELECT unnest(from_json(keywords, '["JSON"]')) as k FROM tv WHERE keywords IS NOT NULL
                ) GROUP BY k
            `, [], options);
            const dfMap = new Map();
            for (const r of (genresRes || [])) if (r.k) dfMap.set(r.k, Number(r.df));

            const idToName = new Map();
            const nameToId = new Map();
            for (const r of (kwRes || [])) {
                if (!r.k) continue;
                const df = Number(r.df);
                dfMap.set(r.k, df);
                const id = String(r.k).slice(2);
                const name = typeof r.name === 'string' ? r.name.trim().toLowerCase() : '';
                if (!name) continue;
                // Le due forme della stessa keyword devono avere la STESSA rarità:
                // il vettore può contenerle entrambe (id + nome) e un fallback
                // stimato per una sola delle due altererebbe i pesi in silenzio.
                dfMap.set(`k:${name}`, df);
                idToName.set(id, name);
                if (!nameToId.has(name)) nameToId.set(name, id);
                // La cache DF resta qui e chi la vuole la LEGGE (getDfCache): niente callback push.
                // L'indice non conosce il profilo, e il profilo non importa i file interni dell'indice.
                this.dfMap = dfMap;
            }

            const { setKeywordNameMaps } = require('./keywordIds');
            setKeywordNameMaps({ idToName, nameToId });
            // La mappa cambia ciò che `vectorizeKeywords` può produrre: le cache
            // costruite prima dell'iniezione (es. in un test, o se il dump si
            // carica dopo le prime richieste) vanno buttate, non riusate.
            try {
                require('./HierarchicalGraph').invalidateKeywordCaches();
            } catch (_e) { /* grafo non caricato: niente da invalidare */ }
        } catch (err) {
            console.warn('[DuckDbStore] Error building DF cache:', err.message);
        }
    }

    /**
     * Restituisce la cache DF calcolata dall'indice (Ticket 49).
     * @returns {Map<string, number>|null}
     */
    /**
     * Stato degli artefatti parquet dell'indice: esistenza e mtime, non i percorsi.
     * Serve a chi deve decidere se riconvertire (il daemon del dump confronta questi
     * mtime con i suoi JSONL) senza che un estraneo legga gli interni di questo modulo.
     * @returns {{movies: {exists: boolean, mtimeMs: number|null}, tv: {exists: boolean, mtimeMs: number|null}}}
     */
    parquetStats() {
        const stat = (filePath) => {
            try {
                if (!fs.existsSync(filePath)) return { exists: false, mtimeMs: null };
                return { exists: true, mtimeMs: fs.statSync(filePath).mtimeMs };
            } catch (_e) {
                return { exists: false, mtimeMs: null };
            }
        };
        return { movies: stat(this.moviesParquetPath), tv: stat(this.tvParquetPath) };
    }

    getDfCache() {
        return this.dfMap || null;
    }

    async close(callback) {
        const oldCon = this.con;
        const oldDb = this.db;
        this.con = null;
        this.db = null;
        this.initPromise = null;
        this.isInitialized = false;
        this.dfMap = null;
        this.fileIdentity = null;
        this.lastIdentityCheckTime = 0;
        this.activeQueries = 0;
        this.reopenPromise = null;
        this._zeroActiveQueriesWaiters = [];
        if (this.stagingDbPath && this.dbPath === this.stagingDbPath && this.targetDbPath) {
            this.dbPath = this.targetDbPath;
        }

        await this._closeCon(oldCon);
        await this._closeDb(oldDb);

        if (callback) callback();
    }
}

// Esportiamo un'istanza singola (Singleton) con accesso alla classe
const duckDbStore = new DuckDbStore();
duckDbStore.DuckDbStore = DuckDbStore;
module.exports = duckDbStore;
