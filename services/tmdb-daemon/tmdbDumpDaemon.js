const fs = require('fs');
const path = require('path');
const TmdbDumpStore = require('./tmdbDumpStore');
const TmdbDumpClient = require('./tmdbDumpClient');
const { loadTrackedAiringIds, isTrackedAiringId, loadItaDubbedIds } = require('./tmdbIngestPolicy');
const { chiaveGlobale } = require('../../src/configurazione');

const apiKey = chiaveGlobale('tmdb');

// Stato globale esposto per l'admin endpoint
const dumpStatus = {
    isRunning: false,
    phase: 'idle', // 'cold-start', 'daily-sync', 'idle', 'error'
    currentTask: '',
    progress: 0,
    total: 0,
    lastSync: null,
    stats: { movies: 0, tv: 0 },
    error: null
};

let lastPersistTime = 0;
function updateStatus(store, patch = {}, forcePersist = false) {
    Object.assign(dumpStatus, patch);
    const now = Date.now();
    if (store && (forcePersist || now - lastPersistTime >= 3000)) {
        lastPersistTime = now;
        try {
            store.saveStatus(dumpStatus);
        } catch (err) {
            console.error('[TmdbDump] Errore salvataggio status:', err.message);
        }
    }
}

let daemonRunning = false;
let isFirstRun = true;

async function sleep(ms) {
    return new Promise(r => setTimeout(r, ms));
}

function isParquetFresh(store, indice) {
    const moviesJsonlExists = store.storeExists('movies');
    const tvJsonlExists = store.storeExists('tv');

    if (!moviesJsonlExists && !tvJsonlExists) {
        return true;
    }

    // Lo stato degli artefatti lo riferisce l'indice: qui non si leggono percorsi interni.
    const parquet = indice.parquetStats();
    const moviesParquetExists = parquet.movies.exists;
    const tvParquetExists = parquet.tv.exists;

    if (moviesJsonlExists) {
        if (!moviesParquetExists) return false;
        try {
            const jsonlStat = fs.statSync(store._getFilePath('movies'));
            const parquetStat = { mtimeMs: parquet.movies.mtimeMs };
            if (parquetStat.mtimeMs < jsonlStat.mtimeMs) return false;
        } catch (_) {
            return false;
        }
    }

    if (tvJsonlExists) {
        if (!tvParquetExists) return false;
        try {
            const jsonlStat = fs.statSync(store._getFilePath('tv'));
            const parquetStat = { mtimeMs: parquet.tv.mtimeMs };
            if (parquetStat.mtimeMs < jsonlStat.mtimeMs) return false;
        } catch (_) {
            return false;
        }
    }

    return true;
}

async function buildTier2Index() {
    try {
        const { buildTier2 } = require('../../src/indice/tier2');
        console.log('[TmdbDump] Ricostruzione indice Tier 2 e SQLite FTS5 su disco...');
        const res = await buildTier2();
        console.log(`[TmdbDump] Indice Tier 2 completato: ${res.count} record in ${res.durationSeconds}s`);
        return { ok: true };
    } catch (tier2Err) {
        // Non si solleva: senza Tier 2 l'app funziona (perde la coda lunga). Ma il guasto deve
        // arrivare a chi chiama, altrimenti `phase` torna `idle` e `--health-check` dice sano.
        console.error('[TmdbDump] Errore durante la build Tier 2 FTS5:', tier2Err.message);
        return { ok: false, error: `tier2: ${tier2Err.message}` };
    }
}

/**
 * L'indice delle persone (people.db): 621k righe (persona, ruolo) dai parquet, FTS5 sul nome
 * normalizzato. Stesso ciclo di vita del Tier 2: si ricostruisce quando i parquet cambiano, e al
 * boot se il file non c'è. Senza, `cast <nome>` degrada (motivo dichiarato), il resto funziona.
 */
async function buildPeopleIndexFile() {
    try {
        const { buildPeopleIndex } = require('../../src/indice/people');
        console.log('[TmdbDump] Ricostruzione indice delle persone (people.db) su disco...');
        const res = await buildPeopleIndex();
        console.log(`[TmdbDump] Indice persone completato: ${res.count} righe in ${(res.durationMs / 1000).toFixed(1)}s`);
        return { ok: true };
    } catch (peopleErr) {
        console.error('[TmdbDump] Errore durante la build people.db:', peopleErr.message);
        return { ok: false, error: `people: ${peopleErr.message}` };
    }
}

async function convertAndReloadDuckDb(store) {
    updateStatus(store, { currentTask: 'Converting Parquet and Reloading DuckDB...' }, true);
    console.log('[TmdbDump] Esecuzione conversione in Parquet...');
    try {
        const { spawn } = require('child_process');
        await new Promise((resolve, reject) => {
            const script = path.join(__dirname, '..', '..', 'scripts', 'convert_to_parquet.js');
            const proc = spawn('node', [script], { stdio: 'inherit' });
            proc.on('close', (code) => code === 0 ? resolve() : reject(new Error(`Code ${code}`)));
        });

        console.log('[TmdbDump] Ricostruzione DuckDB da Parquet (staging + swap atomico)...');
        const indice = require('../../src/indice');
        // Una chiamata sola: la sequenza (chiudi → costruisci su staging → chiudi → scambia) e i percorsi
        // restano dentro l'indice. Il daemon non conosce né `.new` né il file di destinazione (decisione 31/53).
        await indice.rebuildAndSwap();
        console.log('[TmdbDump] DuckDB scambiato atomicamente su database persistente.');

        // Tier 2 e persone: stesso ciclo di vita dei parquet. Non si solleva (senza l'uno o
        // l'altro l'app funziona, degradata e con il motivo), ma il loro esito conta: un Tier 2
        // fallito che lasciasse `erroreDiConversione` a null farebbe dire `sano` al health-check.
        const esiti = [await buildTier2Index(), await buildPeopleIndexFile()];
        const guasti = esiti.filter(e => e && e.ok === false).map(e => e.error);
        erroreDiConversione = guasti.length > 0 ? guasti.join('; ') : null;
    } catch (convertErr) {
        console.error('[TmdbDump] Errore durante la conversione Parquet / Reload DuckDB:', convertErr);
        // `phase: 'error'` e' l'unico modo perche' il guasto si veda: senza, il giro successivo
        // riscriveva `phase: 'idle'` e `--health-check` rispondeva sano su un indice fermo.
        erroreDiConversione = convertErr.message;
        updateStatus(store, { phase: 'error', error: convertErr.message }, true);
    }
}

/**
 * Le conversioni non si sovrappongono mai.
 *
 * Durante il cold start ce n'e' una ogni 5000 titoli (per rendere visibile il progresso) e
 * quella finale del giro: due `convert_to_parquet.js` insieme scrivono sugli stessi `.tmp` e la
 * seconda cancellava i file della prima. Qui si accodano: chi arriva dopo aspetta, e se una
 * fallisce la coda prosegue.
 */
let codaConversioni = Promise.resolve();
let erroreDiConversione = null;
function accodaConversione(store, { aspetta = true } = {}) {
    const esecuzione = codaConversioni.then(() => convertAndReloadDuckDb(store));
    codaConversioni = esecuzione.catch(() => {});
    if (aspetta) return esecuzione;
    esecuzione.catch(e => console.error('[TmdbDump] Conversione in background fallita:', e.message));
    return Promise.resolve();
}

/**
 * Cold Start: scarica tutti gli ID dal Daily Export e fetcha i metadati completi.
 * Il cursor non salva gli ID (sono ~87K), ma solo l'indice di progresso.
 * In caso di restart, ri-scarica il Daily Export (è gratuito e veloce) e
 * riprende dal punto in cui si era fermato grazie all'indice salvato.
 */
async function coldStart(store, client) {
    updateStatus(store, { phase: 'cold-start', currentTask: 'Starting Cold Start...' }, true);
    console.log('[TmdbDump] Starting Cold Start...');

    const mediaTypes = ['movies', 'tv'];
    let cursor = store.loadCursor() || {};

    for (const mediaType of mediaTypes) {
        // Se questo media type è già stato completato in un run precedente, skippa
        if (cursor.completed && cursor.completed[mediaType]) {
            console.log(`[TmdbDump] ${mediaType} already completed in a previous run. Skipping.`);
            continue;
        }

        // Scarica il Daily Export (sempre, ~2s per file compresso)
        const itaDubbedIds = await loadItaDubbedIds(mediaType);
        updateStatus(store, { currentTask: `Downloading Daily Export for ${mediaType}` }, true);
        console.log(`[TmdbDump] ${dumpStatus.currentTask}`);
        const allIds = await client.downloadDailyExport(mediaType, { itaDubbedIds });
        
        // Determina da dove riprendere
        let startIndex = 0;
        if (cursor.mediaType === mediaType && typeof cursor.index === 'number') {
            startIndex = cursor.index;
        }
        
        const idsToFetch = allIds.slice(startIndex);
        updateStatus(store, { total: allIds.length, progress: startIndex }, true);

        console.log(`[TmdbDump] Cold Start for ${mediaType}: resuming at ${startIndex}/${allIds.length} (${idsToFetch.length} remaining)`);
        
        const trackedIds = await loadTrackedAiringIds();
        let batch = [];
        const causeCounters = {
            dubbed_inclusion: 0,
            italian_floor: 0,
            airing_exception: 0
        };

        // Concorrenza del cold start: il dump è ~530k titoli e una richiesta alla volta
        // significa ~3 giorni. Con N richieste in volo il tempo si divide quasi per N.
        // Configurabile da .env (TMDB_DUMP_CONCURRENCY / TMDB_DUMP_DELAY_MS).
        const CONCURRENCY = Math.max(1, Number(process.env.TMDB_DUMP_CONCURRENCY) || 8);
        const DELAY_MS = Math.max(0, Number(process.env.TMDB_DUMP_DELAY_MS) || 285);
        const CHUNK = 500; // stessa granularità di flush/cursor di prima
        console.log(`[TmdbDump] Concorrenza: ${CONCURRENCY} richieste in volo, pausa ${DELAY_MS}ms per gruppo`);

        for (let chunkStart = 0; chunkStart < idsToFetch.length; chunkStart += CHUNK) {
            if (!daemonRunning) {
                console.log('[TmdbDump] Daemon interrupted. Saving cursor...');
                break;
            }

            const chunk = idsToFetch.slice(chunkStart, chunkStart + CHUNK);
            let doneInChunk = 0;

            for (let j = 0; j < chunk.length; j += CONCURRENCY) {
                if (!daemonRunning) break;

                const slice = chunk.slice(j, j + CONCURRENCY);
                const actualIndex = startIndex + chunkStart + j;
                updateStatus(store, {
                    currentTask: `Fetching ${mediaType} ${slice[0]}…${slice[slice.length - 1]} (${actualIndex + 1}/${allIds.length})`,
                    progress: actualIndex
                });

                // ponytail: cold start keeps using fetchMovie/fetchTv to avoid overhead/diff churn, discard reasons are logged in dailySync only
                const rows = await Promise.all(slice.map(id =>
                    mediaType === 'movies' ? client.fetchMovie(id, { trackedIds, itaDubbedIds }) : client.fetchTv(id, { trackedIds, itaDubbedIds })
                ));
                for (const row of rows) {
                    if (row) {
                        batch.push(row);
                        if (row.vote_count < 10) {
                            if (isTrackedAiringId(row.id, trackedIds)) {
                                causeCounters.airing_exception++;
                            } else if (itaDubbedIds.has(row.id)) {
                                causeCounters.dubbed_inclusion++;
                            } else if (row.original_language === 'it') {
                                causeCounters.italian_floor++;
                            }
                        } else if (itaDubbedIds.has(row.id) && row.popularity < 1.0) {
                            causeCounters.dubbed_inclusion++;
                        }
                    }
                }
                doneInChunk += slice.length;

                // Rate limiting: pausa per gruppo, non per singola richiesta
                if (DELAY_MS > 0) await sleep(DELAY_MS);
            }

            // Flush e cursor: la granularità è il chunk, così il resume resta esatto
            if (batch.length > 0) {
                store.appendBatch(batch, mediaType);
                batch = [];
            }

            cursor = {
                mediaType,
                index: startIndex + chunkStart + doneInChunk,
                completed: cursor.completed || {}
            };
            store.saveCursor(cursor);
            updateStatus(store, { progress: cursor.index }, true);

            const percent = ((cursor.index / allIds.length) * 100).toFixed(1);
            console.log(`[TmdbDump] [${mediaType.toUpperCase()}] Progress: ${cursor.index}/${allIds.length} (${percent}%)`);

            // Conversione parziale in background ogni 5000 item, in coda a quella eventualmente in corso.
            if (cursor.index % 5000 === 0 && cursor.index > 0) {
                console.log(`[TmdbDump] Triggering intermediate Parquet conversion at ${cursor.index}...`);
                accodaConversione(store, { aspetta: false });
            }

            if (!daemonRunning) {
                console.log('[TmdbDump] Daemon interrupted. Saving cursor...');
                break;
            }
        }
        
        // Segna questo media type come completato
        if (!cursor.completed) cursor.completed = {};
        cursor.completed[mediaType] = true;
        cursor.mediaType = mediaType;
        cursor.index = allIds.length;
        store.saveCursor(cursor);

        const finalCount = await store.countLines(mediaType);
        updateStatus(store, { stats: { ...dumpStatus.stats, [mediaType]: finalCount } }, true);
        console.log(`[TmdbDump] Cold Start for ${mediaType} COMPLETED. Total records: ${finalCount}`);
        console.log(`[TmdbDump] Cold Start ingestion causes for ${mediaType}: dubbed_inclusion=${causeCounters.dubbed_inclusion}, italian_floor=${causeCounters.italian_floor}, airing_exception=${causeCounters.airing_exception}`);
    }

    updateStatus(store, { lastSync: new Date().toISOString() }, true);
    console.log('[TmdbDump] Cold Start FULLY COMPLETED.');
}

async function dailySync(store, client, options = {}) {
    updateStatus(store, { phase: 'daily-sync', currentTask: 'Starting Daily Sync...' }, true);
    console.log('[TmdbDump] Starting Daily Sync...');

    const wasRunning = daemonRunning;
    daemonRunning = true;

    try {
        const mediaTypes = ['movies', 'tv'];
        
        for (const mediaType of mediaTypes) {
            updateStatus(store, { currentTask: `Fetching Changes for ${mediaType}` }, true);
            const changedIds = new Set();
            
            // Pagina API Changes
            let page = 1;
            let totalPages = 1;
            const tmdbType = mediaType === 'movies' ? 'movie' : 'tv';

            while (page <= totalPages) {
                const data = await client.fetchChanges(tmdbType, page);
                for (const res of (data.results || [])) {
                    changedIds.add(res.id);
                }
                totalPages = Math.min(data.total_pages || 1, 50);
                page++;
                const changeDelay = options.delayMs ?? 285;
                if (changeDelay > 0) await sleep(changeDelay);
            }

            console.log(`[TmdbDump] Found ${changedIds.size} changed IDs for ${mediaType}`);

            // Cross-reference con il DB locale (solo colonna ID)
            const localIds = await store.loadIds(mediaType);
            const trackedIds = await loadTrackedAiringIds();
            const itaDubbedIds = await loadItaDubbedIds(mediaType);
            
            // Scarica Daily Export per filtrare nuovi ID per popolarità
            updateStatus(store, { currentTask: `Downloading Daily Export for ${mediaType}` }, true);
            const popularIds = await client.downloadDailyExport(mediaType, { itaDubbedIds });
            const popularSet = new Set(popularIds);

            const idsToFetch = [];
            for (const id of changedIds) {
                if (localIds.has(id) || popularSet.has(id) || isTrackedAiringId(id, trackedIds)) {
                    idsToFetch.push(id);
                }
            }

            console.log(`[TmdbDump] ${idsToFetch.length} relevant changes to fetch for ${mediaType}`);
            updateStatus(store, { total: idsToFetch.length, progress: 0 }, true);

            const toUpsert = [];
            const toDelete = [];
            const counters = {
                not_found: 0,
                errore: 0,
                filtered: 0
            };
            const causeCounters = {
                dubbed_inclusion: 0,
                italian_floor: 0,
                airing_exception: 0
            };

            for (let i = 0; i < idsToFetch.length; i++) {
                if (!daemonRunning) break;
                
                const id = idsToFetch[i];
                updateStatus(store, {
                    progress: i + 1,
                    currentTask: `Syncing ${mediaType} ${id} (${i+1}/${idsToFetch.length})`
                });

                try {
                    const outcome = mediaType === 'movies' 
                        ? await client.fetchMovieOutcome(id, { trackedIds, itaDubbedIds }) 
                        : await client.fetchTvOutcome(id, { trackedIds, itaDubbedIds });
                        
                    if (outcome.status === 'ok' && outcome.row) {
                        toUpsert.push(outcome.row);
                        const r = outcome.row;
                        if (outcome.keepReason === 'airing_exception') {
                            causeCounters.airing_exception++;
                        } else if (outcome.keepReason === 'italian_floor') {
                            causeCounters.italian_floor++;
                        } else if (outcome.keepReason === 'dubbed_floor' || (itaDubbedIds.has(id) && r.popularity < 1.0)) {
                            causeCounters.dubbed_inclusion++;
                        }
                    } else {
                        if (outcome.status === 'not_found') {
                            counters.not_found++;
                        } else if (outcome.status === 'errore') {
                            counters.errore++;
                        } else if (outcome.status === 'adult_filtered' || outcome.status === 'filtered_vote_floor') {
                            counters.filtered++;
                        }

                        if (localIds.has(id) && (outcome.status === 'not_found' || outcome.status === 'adult_filtered')) {
                            // Cancella SOLO se è un vero 404 su TMDB o marcato adulto, mai se errore o oscillazione voti!
                            if (!isTrackedAiringId(id, trackedIds)) {
                                toDelete.push(id);
                            }
                        }
                    }
                } catch (err) {
                    counters.errore++;
                    console.error(`[TmdbDump] Failed to sync ${id}:`, err.message);
                }

                const delayMs = options.delayMs ?? 285;
                if (delayMs > 0) await sleep(delayMs);
            }

            // Applica le modifiche al file JSONL
            updateStatus(store, { currentTask: `Writing changes to disk for ${mediaType}` }, true);
            console.log(`[TmdbDump] Disk Apply: ${toUpsert.length} upserts, ${toDelete.length} deletes for ${mediaType} (not_found=${counters.not_found}, errore=${counters.errore}, filtered=${counters.filtered})`);
            console.log(`[TmdbDump] Ingestion causes for ${mediaType}: dubbed_inclusion=${causeCounters.dubbed_inclusion}, italian_floor=${causeCounters.italian_floor}, airing_exception=${causeCounters.airing_exception}`);
            
            if (toUpsert.length > 0) await store.upsert(toUpsert, mediaType);
            if (toDelete.length > 0) await store.deleteIds(toDelete, mediaType);

            const finalCount = await store.countLines(mediaType);
            updateStatus(store, { stats: { ...dumpStatus.stats, [mediaType]: finalCount } }, true);
        }

        // Niente conversione qui: il giro la fa una volta sola in fondo (`accodaConversione`).
        // Prima erano due — una a fine `dailySync` e una qui — e ogni conversione costa ~55 s
        // (parquet 14 s + swap + Tier 2 28 s + people.db 12 s) per lo stesso identico risultato.
        if (options.skipParquetRebuild) {
            console.log('[TmdbDump] Parquet rebuild saltato su richiesta (skipParquetRebuild).');
        }
        updateStatus(store, { lastSync: new Date().toISOString() }, true);
    } finally {
        if (!wasRunning) daemonRunning = false;
    }
}

function stopDaemon() {
    daemonRunning = false;
    dumpStatus.isRunning = false;
    try {
        const store = new TmdbDumpStore();
        updateStatus(store, { isRunning: false, currentTask: 'Daemon fermato' }, true);
    } catch (_) {}
}

/**
 * Può partire un altro giro?
 *
 * Due chiamanti: quello esterno (`cli.js`, che deve essere ignorato se un giro è già in corso) e
 * il **rientro** dal `finally` (che invece deve partire proprio perché il giro precedente è
 * finito, e `daemonRunning` in quel momento è ancora `true`). Senza questa distinzione il rientro
 * veniva rifiutato dalla guardia, il processo restava senza timer e Node usciva con 0: Docker lo
 * riavviava, e ogni ora ripartiva un **sync completo** con parquet, Tier 2 e people.db — invece di
 * un giro all'ora in un processo solo. Misurato sui log del 28/11: quattro avvii in quattro ore.
 *
 * @param {boolean} rientro true se la chiamata arriva dal `finally` del giro precedente
 * @param {boolean} inCorso il flag del daemon
 */
function puoPartire(rientro, inCorso) {
    return rientro ? Boolean(inCorso) : !inCorso;
}

async function runTmdbDumpDaemon(options = {}, client = null) {
    const once = Boolean(options.once);
    const intervalMs = options.intervalMs || (60 * 60 * 1000); // 1 ora di default
    const rientro = options.__rientro === true;

    if (!puoPartire(rientro, daemonRunning)) return;
    
    const store = options.store || new TmdbDumpStore();
    const tmdbClient = client || options.client || (apiKey ? new TmdbDumpClient(apiKey) : null);

    if (!apiKey && !tmdbClient) {
        console.error('[TmdbDump] TMDB_API_KEY non definita in .env. Il demone non partirà.');
        updateStatus(store, { error: 'Missing TMDB_API_KEY', phase: 'error', isRunning: false }, true);
        return;
    }

    daemonRunning = true;
    // L'errore del giro precedente non si eredita: se questo giro va bene lo stato torna sano.
    erroreDiConversione = null;
    updateStatus(store, { isRunning: true, error: null, phase: 'starting' }, true);

    try {
        const indice = require('../../src/indice');
        
        // Conversione al boot: se i parquet esistono e sono freschi, salta convert_to_parquet.js
        if (isFirstRun && !options.skipParquetRebuild) {
            const parquetFresh = isParquetFresh(store, indice);
            if (!parquetFresh && (store.storeExists('movies') || store.storeExists('tv'))) {
                console.log('[TmdbDump] Pre-existing JSONL detected. Parquet missing or stale: running boot conversion...');
                await accodaConversione(store);
            } else {
                if (parquetFresh && (store.storeExists('movies') || store.storeExists('tv'))) {
                    console.log('[TmdbDump] Parquet già presenti e aggiornati rispetto ai JSONL. Conversione al boot saltata.');
                }
                // Il daemon NON apre il database vivo: lo tiene aperto l'app, e DuckDB ammette un
                // solo scrittore per file. Aprirlo qui era la causa del lock conteso all'avvio
                // (`Conflicting lock is held`, tre tentativi da due secondi) e, se il daemon lo
                // teneva mentre l'app provava a riaprire dopo uno swap, di un'app senza indice.
                // Il daemon scrive solo su staging (`rebuildAndSwap`) e poi scambia i file:
                // l'unico momento in cui i due processi si toccano e' il rename, che e' atomico.
                console.log("[TmdbDump] Indice DuckDB lasciato all'app: il daemon lavora su staging.");

                // Tier 2: controlla se titles_fts5.db esiste già
                const tier2DbFile = path.join(store.basePath, 'titles_fts5.db');
                if (!fs.existsSync(tier2DbFile)) {
                    console.log('[TmdbDump] titles_fts5.db non presente su disco. Costruzione Tier 2 al boot...');
                    await buildTier2Index();
                } else {
                    console.log('[TmdbDump] titles_fts5.db già presente sul volume. Ricostruzione Tier 2 al boot saltata.');
                }

                // Persone: stesso controllo di presenza del Tier 2
                const peopleDbFile = path.join(store.basePath, 'people.db');
                if (!fs.existsSync(peopleDbFile)) {
                    console.log('[TmdbDump] people.db non presente su disco. Costruzione al boot...');
                    await buildPeopleIndexFile();
                } else {
                    console.log('[TmdbDump] people.db già presente sul volume. Costruzione al boot saltata.');
                }
            }
        }
        isFirstRun = false;

        const cursor = store.loadCursor();
        const moviesExist = store.storeExists('movies');
        const tvExist = store.storeExists('tv');
        const allCompleted = cursor?.completed?.movies && cursor?.completed?.tv;

        if (!moviesExist || !tvExist || !allCompleted) {
            await coldStart(store, tmdbClient);
        } else {
            await dailySync(store, tmdbClient, options);
        }
        
        // Conversione DuckDB e Hot-Reload (Eseguito sempre alla fine del sync)
        if (!options.skipParquetRebuild) {
            await accodaConversione(store);
        }

        // Se la conversione e' fallita lo stato resta `error`: `--health-check` deve dire 1, non 0.
        updateStatus(store, {
            phase: erroreDiConversione ? 'error' : 'idle',
            currentTask: erroreDiConversione ? 'Conversione fallita' : 'Waiting for next sync...',
            isRunning: !once,
            // `lastSync` e' la data che il health-check considera "sync riuscito": non avanza se
            // il giro si chiude in errore, altrimenti un guasto sembra un successo.
            lastSync: erroreDiConversione ? dumpStatus.lastSync : new Date().toISOString()
        }, true);

        if (once) {
            console.log('[TmdbDump] Giro batch completato con successo (--once). Uscita.');
            daemonRunning = false;
            return;
        }

        console.log(`[TmdbDump] Waiting ${Math.round(intervalMs / 60000)} minutes for next sync cycle...`);
        
        // Attesa interrompibile con heartbeat ogni 60s
        let waited = 0;
        while (waited < intervalMs && daemonRunning) {
            await sleep(60000);
            waited += 60000;
            if (daemonRunning) {
                updateStatus(store, { isRunning: true }, true);
            }
        }
    } catch (e) {
        console.error('[TmdbDump] Fatal error:', e);
        updateStatus(store, { error: e.message, phase: 'error', isRunning: false }, true);
        if (once) {
            daemonRunning = false;
            throw e;
        }
        // Dopo errore fatale, aspetta 5 minuti prima di riprovare
        await sleep(5 * 60 * 1000);
    } finally {
        if (!once && daemonRunning) {
            // `__rientro`: questa chiamata deve passare la guardia anche se `daemonRunning` è true
            // (è il giro precedente che l'ha lasciato così). Il `.catch` non è decorazione: una
            // promessa rifiutata e non gestita fa uscire Node, e Docker riavvierebbe il container.
            setTimeout(() => {
                runTmdbDumpDaemon({ ...options, __rientro: true }, client).catch(e => {
                    console.error('[TmdbDump] Giro successivo fallito:', e && e.message ? e.message : e);
                });
            }, 5000);
        } else {
            daemonRunning = false;
            updateStatus(store, { isRunning: false }, true);
        }
    }
}

// Supporto CLI autonomo: node services/tmdb-daemon/tmdbDumpDaemon.js [--once|--status|--health-check]
if (require.main === module) {
    const args = process.argv.slice(2);
    const once = args.includes('--once');
    const status = args.includes('--status');
    const healthCheck = args.includes('--health-check');

    const store = new TmdbDumpStore();

    if (status) {
        console.log(JSON.stringify(store.loadStatus(), null, 2));
        process.exit(0);
    }

    if (healthCheck) {
        const s = store.loadStatus();
        if (s.isStale || s.phase === 'error') {
            console.error(`[TmdbDump HealthCheck] UNHEALTHY: phase=${s.phase}, isStale=${s.isStale}, reason=${s.staleReason}`);
            process.exit(1);
        }
        console.log(`[TmdbDump HealthCheck] OK: phase=${s.phase}, lastSync=${s.lastSync}`);
        process.exit(0);
    }

    process.on('SIGTERM', () => {
        console.log('[TmdbDump] SIGTERM ricevuto. Arresto ordinato...');
        stopDaemon();
        process.exit(0);
    });
    process.on('SIGINT', () => {
        console.log('[TmdbDump] SIGINT ricevuto. Arresto ordinato...');
        stopDaemon();
        process.exit(0);
    });

    runTmdbDumpDaemon({ once }).catch((err) => {
        console.error('[TmdbDump Daemon] Fatal Error:', err);
        process.exit(1);
    });
}

module.exports = { 
    runTmdbDumpDaemon,
    stopDaemon,
    getDumpStatus: () => (new TmdbDumpStore()).loadStatus(),
    dailySync,
    puoPartire
};
