#!/usr/bin/env node
/**
 * cli.js
 * CLI per il servizio doppiaggi-source di YACA.
 * Scraping di antoniogenna.net/doppiaggio/, lettura anime_airing_state (AnimeUnity),
 * originali italiani (original_language='it') e matching/unione con il catalogo YACA.
 * Semantica del flag prodotto: `ita` = «disponibile in italiano».
 *
 * Uso:
 *   node cli.js --dry-run
 *   node cli.js --health-check
 *   node cli.js --cache-dir <dir>
 *   node cli.js --mongo-uri <uri>
 *   node cli.js --no-anime
 *   node cli.js --help
 */

const fs = require('fs');
const { leggiIdentitaRisolte, aggiungiIdentitaRisolte } = require('./src/resolvedIdentities');
const path = require('path');
const { fetchAllIndices, fetchDetailPage } = require('./src/indici');
const { parseIndexPage, parseDetailMeta } = require('./src/parse');
const { loadCatalogFromJsonl, loadCatalogFromParquet, extractItalianOriginalRows, matchCatalog } = require('./src/match');
const { toRows, splitId, DEFAULT_FILENAME } = require('./src/writer');
const { scriviConDiff } = require('./src/giro');
const { mergeAnnotationRows, inspectMerge, readAnnotationRows } = require('./src/annotations');
const { resolveResidualCards, getTmdbApiKey } = require('./src/resolver');
const { loadAnimeDubbedRows } = require('./src/anime');

const WORKSPACE_DIR = path.resolve(__dirname, '..', '..');
const MAIN_REPO_DIR = path.resolve(__dirname, '..', '..', '..', '..', 'YACA');

function resolveFallbackFile(primary, fallback) {
    if (fs.existsSync(primary)) return primary;
    if (fs.existsSync(fallback)) return fallback;
    return primary;
}

const DEFAULT_MOVIES_PATH = resolveFallbackFile(
    path.resolve(WORKSPACE_DIR, '.cache', 'tmdb', 'master_movies.jsonl'),
    path.resolve(MAIN_REPO_DIR, '.cache', 'tmdb', 'master_movies.jsonl')
);
const DEFAULT_TV_PATH = resolveFallbackFile(
    path.resolve(WORKSPACE_DIR, '.cache', 'tmdb', 'master_tv.jsonl'),
    path.resolve(MAIN_REPO_DIR, '.cache', 'tmdb', 'master_tv.jsonl')
);
const DEFAULT_CACHE_DIR = path.resolve(__dirname, '.cache');
const DEFAULT_TMP_DIR = resolveFallbackFile(
    path.resolve(WORKSPACE_DIR, '.scratch', 'doppiaggio-ita', 'tmp'),
    path.resolve(MAIN_REPO_DIR, '.scratch', 'doppiaggio-ita', 'tmp')
);
const DEFAULT_OUTPUT_PATH = path.join(path.dirname(DEFAULT_MOVIES_PATH), DEFAULT_FILENAME);
const HEARTBEAT_FILE = 'last-run.json';
const MAX_HEALTH_AGE_MS = 24 * 60 * 60 * 1000; // 24 ore
const DEFAULT_DETAIL_LIMIT = 50;
const DEFAULT_DETAIL_ZONES = ['anim-film'];

function findMongoUri() {
    if (process.env.MONGODB_URI) return process.env.MONGODB_URI;
    if (process.env.MONGO_URI) return process.env.MONGO_URI;

    const envPaths = [
        path.resolve(WORKSPACE_DIR, '.env'),
        path.resolve(MAIN_REPO_DIR, '.env')
    ];
    for (const ep of envPaths) {
        if (fs.existsSync(ep)) {
            try {
                const content = fs.readFileSync(ep, 'utf8');
                const m = content.match(/^MONGODB_URI=(.*)$/m) || content.match(/^MONGO_URI=(.*)$/m);
                if (m && m[1].trim()) return m[1].trim();
            } catch (_) {}
        }
    }
    return null;
}

function parseArgs(args) {
    const fallbackDirsList = [
        DEFAULT_TMP_DIR,
        path.resolve(MAIN_REPO_DIR, 'services', 'doppiaggi-source', '.cache'),
        path.resolve(MAIN_REPO_DIR, '.scratch', 'doppiaggio-ita', 'tmp')
    ].filter((d, idx, arr) => d && fs.existsSync(d) && arr.indexOf(d) === idx);

    const opts = {
        dryRun: false,
        healthCheck: false,
        resolveIds: false,
        limit: null,
        maxCalls: Infinity,
        tmdbCacheDir: null,
        delay: 120,
        cacheDir: DEFAULT_CACHE_DIR,
        fallbackDirs: fallbackDirsList,
        moviesPath: DEFAULT_MOVIES_PATH,
        tvPath: DEFAULT_TV_PATH,
        outputPath: null,
        limitCatalog: null,
        detailLimit: DEFAULT_DETAIL_LIMIT,
        detailZones: [...DEFAULT_DETAIL_ZONES],
        forceRefresh: false,
        mongoUri: findMongoUri(),
        disableAnime: false,
        ignoreGuard: false,
        guardReason: null,
        help: false
    };

    for (let i = 0; i < args.length; i++) {
        const arg = args[i];
        if (arg === '--dry-run') {
            opts.dryRun = true;
        } else if (arg === '--health-check') {
            opts.healthCheck = true;
        } else if (arg === '--force-refresh') {
            opts.forceRefresh = true;
        } else if (arg === '--resolve-ids') {
            opts.resolveIds = true;
        } else if (arg === '--limit' && i + 1 < args.length) {
            const lim = parseInt(args[++i], 10);
            if (!isNaN(lim) && lim > 0) opts.limit = lim;
        } else if (arg === '--max-calls' && i + 1 < args.length) {
            const mc = parseInt(args[++i], 10);
            if (!isNaN(mc) && mc >= 0) opts.maxCalls = mc;
        } else if (arg === '--tmdb-cache-dir' && i + 1 < args.length) {
            opts.tmdbCacheDir = path.resolve(args[++i]);
        } else if (arg === '--delay' && i + 1 < args.length) {
            const d = parseInt(args[++i], 10);
            if (!isNaN(d) && d >= 0) opts.delay = d;
        } else if (arg === '--cache-dir' && i + 1 < args.length) {
            opts.cacheDir = path.resolve(args[++i]);
        } else if (arg === '--movies-path' && i + 1 < args.length) {
            opts.moviesPath = path.resolve(args[++i]);
        } else if (arg === '--tv-path' && i + 1 < args.length) {
            opts.tvPath = path.resolve(args[++i]);
        } else if (arg === '--output' && i + 1 < args.length) {
            opts.outputPath = path.resolve(args[++i]);
        } else if (arg === '--limit-catalog' && i + 1 < args.length) {
            const lim = parseInt(args[++i], 10);
            if (!isNaN(lim) && lim > 0) opts.limitCatalog = lim;
        } else if (arg === '--detail-limit' && i + 1 < args.length) {
            const dlim = parseInt(args[++i], 10);
            if (!isNaN(dlim) && dlim >= 0) opts.detailLimit = dlim;
        } else if (arg === '--detail-zones' && i + 1 < args.length) {
            opts.detailZones = args[++i].split(',').map((z) => z.trim().toLowerCase()).filter(Boolean);
        } else if (arg === '--mongo-uri' && i + 1 < args.length) {
            opts.mongoUri = args[++i];
        } else if (arg === '--no-anime' || arg === '--disable-anime') {
            opts.disableAnime = true;
        } else if (arg === '--ignore-guard') {
            opts.ignoreGuard = true;
        } else if (arg === '--guard-reason' && i + 1 < args.length) {
            opts.guardReason = args[++i];
        } else if (arg === '--help' || arg === '-h') {
            opts.help = true;
        }
    }

    return opts;
}

function printHelp() {
    console.log(`
YACA Doppiaggi Source Service
=============================
Scraper indici Antonio Genna ("Il Mondo dei Doppiatori"), unione AnimeUnity
(anime_airing_state) e matcher con catalogo YACA.

Uso:
  node cli.js [opzioni]

Opzioni base:
  --dry-run             Esegue parsing, unione e match senza scrivere annotazioni su disco
  --health-check        Verifica il battito di salute (exit 0 se < 24h, exit 1 altrimenti)
  --force-refresh       Ignora la cache locale e scarica le pagine di rete
  --cache-dir <dir>     Cartella cache delle pagine HTML (default: services/doppiaggi-source/.cache)
  --movies-path <file>  Percorso file master_movies.jsonl
  --tv-path <file>      Percorso file master_tv.jsonl
  --output <file>       Percorso file di output annotazioni
  --limit-catalog <n>   Tetto massimo di titoli catalogo da caricare (per debug rapido)
  --mongo-uri <uri>     URI MongoDB per la collezione anime_airing_state (default: env MONGODB_URI)
  --no-anime            Disattiva l'unione anime (produce unicamente le annotazioni Antonio Genna)
  --ignore-guard        Disattiva la guardia sul calo >2% dei true (solo per cali intenzionali)
  --guard-reason <txt>  Motivo loggato quando si usa --ignore-guard
  --help, -h            Mostra questa guida

Opzioni risoluzione TMDB ID (--resolve-ids):
  --resolve-ids         Risolve le schede AG rimaste senza candidato tramite TMDB ID
  --limit <n>           Tetto massimo di schede residue da esaminare
  --max-calls <n>       Budget massimo chiamate API a TMDB (si ferma al raggiungimento)
  --tmdb-cache-dir <d>  Cartella cache risposte TMDB (default: <cache-dir>/tmdb-api)
  --delay <ms>          Ritardo tra chiamate di rete TMDB in ms (default: 120)

Esempi:
  node cli.js --dry-run
  node cli.js --health-check
  node cli.js --resolve-ids --limit 30
  node cli.js --resolve-ids --max-calls 60
`);
}

function writeHeartbeat(cacheDir, stats) {
    fs.mkdirSync(cacheDir, { recursive: true });
    const file = path.join(cacheDir, HEARTBEAT_FILE);
    const data = {
        timestamp: new Date().toISOString(),
        stats
    };
    fs.writeFileSync(file, JSON.stringify(data, null, 2), 'utf8');
}

function checkHealth(cacheDir) {
    const file = path.join(cacheDir, HEARTBEAT_FILE);
    if (!fs.existsSync(file)) {
        return { ok: false, message: 'Nessun battito registrato (file last-run.json mancante).' };
    }
    try {
        const raw = JSON.parse(fs.readFileSync(file, 'utf8'));
        const ageMs = Date.now() - new Date(raw.timestamp).getTime();
        const ageHours = (ageMs / (1000 * 60 * 60)).toFixed(1);
        if (ageMs < MAX_HEALTH_AGE_MS) {
            return {
                ok: true,
                message: `Battito di salute regolare: ultimo giro eseguito ${ageHours}h fa (${raw.timestamp}).`
            };
        }
        return {
            ok: false,
            message: `Battito scaduto: ultimo giro eseguito ${ageHours}h fa (superiore a 24h).`
        };
    } catch (err) {
        return { ok: false, message: `Errore lettura battito: ${err.message}` };
    }
}

async function main(customOpts = null) {
    const opts = customOpts || parseArgs(process.argv.slice(2));

    if (opts.help) {
        printHelp();
        process.exit(0);
    }

    if (opts.healthCheck) {
        const health = checkHealth(opts.cacheDir);
        if (health.ok) {
            console.log(`[HealthCheck] ${health.message}`);
            process.exit(0);
        } else {
            console.error(`[HealthCheck] ${health.message}`);
            process.exit(1);
        }
    }

    console.log('===============================================================');
    console.log('YACA DOPPIAGGI SOURCE - Scraper AG & Unione AnimeUnity');
    console.log(`Modalità: ${opts.dryRun ? 'DRY-RUN (nessuna scrittura)' : 'NORMALE'}`);
    console.log('===============================================================\n');

    const startTime = Date.now();

    // 1. Download / caricamento indici Antonio Genna
    console.log('[Indici] Recupero pagine d\'indice (4 zone utili)...');
    const indexPages = Array.isArray(opts.indexPages)
        ? opts.indexPages
        : await fetchAllIndices({
            cacheDir: opts.cacheDir,
            fallbackDirs: opts.fallbackDirs,
            forceRefresh: opts.forceRefresh,
            onProgress: ({ page, index, total, fromCache }) => {
                if (index === 1 || index % 20 === 0 || index === total) {
                    console.log(`  [Indici] [${index}/${total}] ${page} ${fromCache ? '(da cache)' : '(scaricato)'}`);
                }
            }
        });

    if (indexPages.length === 0) {
        console.error('[Indici] Errore critico: Nessuna pagina d\'indice disponibile.');
        process.exit(1);
    }

    // 2. Parsing dei titoli Antonio Genna (deduplica per scheda+titolo+anno+tipo+zona per preservare isAnimZone sugli overlap film/anim-film)
    console.log('\n[Parse] Estrazione titoli e normalizzazione...');
    const agMapByKey = new Map();
    for (const page of indexPages) {
        const entries = parseIndexPage(page.html, page.page);
        for (const entry of entries) {
            const dedupKey = `${entry.href}|${entry.key}|${entry.year ?? ''}|${entry.type ?? ''}|${entry.zone ?? ''}`;
            if (!agMapByKey.has(dedupKey)) {
                agMapByKey.set(dedupKey, entry);
            }
        }
    }

    const agEntries = Array.from(agMapByKey.values());
    console.log(`[Parse] Schede uniche estratte: ${agEntries.length} su ${indexPages.length} pagine analizzate.`);

    // 3. Caricamento catalogo YACA (JSONL primario; fallback automatico su Parquet/DuckDB se i JSONL non sono presenti)
    console.log('\n[Catalogo] Caricamento catalogo YACA (master_movies + master_tv)...');
    let catalogRecords = Array.isArray(opts.catalogRecords)
        ? opts.catalogRecords
        : await loadCatalogFromJsonl(opts.moviesPath, opts.tvPath, opts.limitCatalog);
    if (!Array.isArray(opts.catalogRecords) && catalogRecords.length === 0) {
        const dataDir = path.dirname(opts.moviesPath);
        const fromParquet = await loadCatalogFromParquet(dataDir, opts.limitCatalog);
        if (fromParquet.length > 0) {
            catalogRecords = fromParquet;
            console.log(`[Catalogo] JSONL assenti: caricati ${catalogRecords.length} record da Parquet/DuckDB in ${dataDir}.`);
        }
    }
    console.log(`[Catalogo] Record caricati: ${catalogRecords.length} (film: ${catalogRecords.filter((r) => r.type === 'movie').length}, serie: ${catalogRecords.filter((r) => r.type === 'series').length})`);

    if (catalogRecords.length === 0) {
        console.warn('[Catalogo] Avviso: Nessun record caricato dal catalogo. Verifica i percorsi specificati.');
    }

    // Set di id TV e Movie per la risoluzione precisa del tipo delle righe anime
    const tvIds = new Set();
    const movieIds = new Set();
    for (const r of catalogRecords) {
        const { t, id } = splitId(r.id, r.type, r.t);
        if (t === 'tv') tvIds.add(id);
        else if (t === 'movie') movieIds.add(id);
    }

    // 4. Riconciliazione (Scala di match) Antonio Genna
    console.log('\n[Match] Esecuzione scala di match Antonio Genna...');
    let matchResult = matchCatalog(catalogRecords, agEntries);

    // 4b. Disambiguazione omonimi delle zone configurate (default: anim-film) tramite anno e regia da scheda AG.
    // Deduplica per href prima di fetchDetailPage così un URL condiviso o fallito si tenta una sola volta.
    const detailZonesSet = new Set(Array.isArray(opts.detailZones) ? opts.detailZones : DEFAULT_DETAIL_ZONES);
    const detailLimit = typeof opts.detailLimit === 'number' ? opts.detailLimit : DEFAULT_DETAIL_LIMIT;
    const homonymEntriesByHref = new Map();
    for (const r of matchResult.agResults) {
        if (r.reason !== 'R4_unresolved_homonym') continue;
        if (!detailZonesSet.has(r.agEntry.zone) || r.agEntry.year !== null) continue;
        if (!homonymEntriesByHref.has(r.agEntry.href)) {
            if (homonymEntriesByHref.size >= detailLimit) continue;
            homonymEntriesByHref.set(r.agEntry.href, []);
        }
        homonymEntriesByHref.get(r.agEntry.href).push(r.agEntry);
    }

    if (homonymEntriesByHref.size > 0) {
        let enriched = 0;
        for (const [href, entriesForHref] of homonymEntriesByHref.entries()) {
            const detail = await fetchDetailPage(href, {
                cacheDir: opts.cacheDir,
                fallbackDirs: opts.fallbackDirs,
                forceRefresh: opts.forceRefresh,
                fetch: opts.detailFetch,
                delayMs: opts.detailDelayMs,
                offline: opts.offlineDetails
            });
            if (!detail || !detail.html) continue;
            const meta = parseDetailMeta(detail.html);
            if (meta.year !== null || meta.directors) {
                for (const entry of entriesForHref) {
                    if (meta.year !== null) entry.year = meta.year;
                    if (meta.directors) entry.directors = meta.directors;
                }
                enriched += entriesForHref.length;
            }
        }
        if (enriched > 0) {
            console.log(`[Match] Arricchiti ${enriched} omonimi (${homonymEntriesByHref.size} schede AG uniche); rieseguo match...`);
            matchResult = matchCatalog(catalogRecords, agEntries);
        }
    }

    const agRows = toRows(matchResult.annotations);

    // 5. Unione Anime (anime_airing_state da MongoDB)
    let animeRows = [];
    let animeDegraded = false;
    let animeDegradedReason = null;
    let mergeStats = null;

    if (opts.disableAnime) {
        console.log('\n[Anime] Unione AnimeUnity disattivata (--no-anime). Procedo con le sole voci AG.');
    } else {
        console.log('\n[Anime] Recupero anime doppiati da collezione MongoDB anime_airing_state...');
        const animeRes = await loadAnimeDubbedRows({
            docs: opts.animeDocs,
            mongoUri: opts.mongoUri,
            tvIds,
            movieIds
        });

        if (!animeRes.ok) {
            animeDegraded = true;
            animeDegradedReason = animeRes.error;
            console.warn(`[Anime] ATTENZIONE: Connessione MongoDB non riuscita (${animeRes.error}).`);
            console.warn('[Anime] Procedo in modalità degradata: il file conterrà solo le annotazioni Antonio Genna.');
        } else {
            animeRows = animeRes.rows;
            console.log(`[Anime] Trovati ${animeRows.length} anime doppiati da anime_airing_state.`);
        }
    }

    // Le identità provate dal resolver (--resolve-ids) vivono in un sidecar, non nel file che
    // questo giro rigenera: senza, il giro successivo le perderebbe tutte e la guardia lo
    // bloccherebbe (successo davvero il 26/11: -6,5% e job fermo). Si uniscono sempre.
    const identitaRisolte = leggiIdentitaRisolte(path.dirname(opts.moviesPath));

    // 6. Fusione multi-fonte con precedenza true > null > assente
    const italianOriginalRows = extractItalianOriginalRows(catalogRecords);
    let finalRows = agRows;
    if (animeRows.length > 0) {
        mergeStats = inspectMerge(finalRows, animeRows);
        finalRows = mergeAnnotationRows(finalRows, animeRows);
        console.log('\n[Anime] Unione AG ∪ AnimeUnity completata:');
        console.log(`  - Righe aggiunte (nuove da AnimeUnity): ${mergeStats.addedRows}`);
        console.log(`  - Righe promosse (da null AG a true):    ${mergeStats.promotedRows}`);
        console.log(`  - Righe già true in entrambe le fonti:  ${mergeStats.alreadyTrue}`);
        console.log(`  - Totale righe risultanti:              ${finalRows.length} (true: ${mergeStats.mergedTrue} · null: ${mergeStats.mergedNull})`);
    } else {
        console.warn('[Anime] ATTENZIONE: unione saltata — 0 righe da anime_airing_state.');
        console.warn('[Anime] Il file conterrà SOLO le annotazioni Antonio Genna: il badge ITA degli anime');
        console.warn('[Anime] resterà assente dai cataloghi finché questa unione non produce righe.');
    }

    let italianOriginalStats = null;
    if (italianOriginalRows.length > 0) {
        const itMerge = inspectMerge(finalRows, italianOriginalRows);
        finalRows = mergeAnnotationRows(finalRows, italianOriginalRows);
        italianOriginalStats = {
            total: italianOriginalRows.length,
            added: itMerge.addedRows,
            promotedFromNull: itMerge.promotedRows,
            alreadyTrue: itMerge.alreadyTrue
        };
        console.log(`[OriginalIt] Unione lingua originale 'it': ${italianOriginalStats.total} titoli (nuovi: ${italianOriginalStats.added}, promossi da null: ${italianOriginalStats.promotedFromNull}, già true: ${italianOriginalStats.alreadyTrue}).`);
    }

    if (identitaRisolte.length > 0) {
        finalRows = mergeAnnotationRows(finalRows, identitaRisolte);
        console.log(`[ResolveIDs] Identità provate riusate dal sidecar: ${identitaRisolte.length}`);
    }

    const finalTrueCount = finalRows.filter((r) => r.ita === true).length;
    const finalNullCount = finalRows.filter((r) => r.ita === null).length;
    const elapsed = ((Date.now() - startTime) / 1000).toFixed(2);

    // Stampa report completo e numeri richiesti
    console.log('\n===============================================================');
    console.log('RIASSUNTO ESECUZIONE E NUMERI DI MATCH');
    console.log('===============================================================');
    console.log(`Tempo totale impiegato: ${elapsed}s`);
    console.log(`Pagine d'indice caricate: ${indexPages.length}`);
    console.log(`Voci AG estratte (schede uniche): ${agEntries.length}`);
    console.log('---------------------------------------------------------------');
    console.log('STATISTICHE SULLE VOCI ANTONIO GENNA:');
    console.log(`  - Matched univoche (true):  ${matchResult.agStats.matchedTrue} (${agEntries.length ? ((matchResult.agStats.matchedTrue / agEntries.length) * 100).toFixed(1) : '0.0'}%)`);
    console.log(`  - Omonimi irrisolti (null): ${matchResult.agStats.ambiguousNull} (${agEntries.length ? ((matchResult.agStats.ambiguousNull / agEntries.length) * 100).toFixed(1) : '0.0'}%)`);
    console.log(`  - Non trovate nel DB:       ${matchResult.agStats.unmatchedZero} (${agEntries.length ? ((matchResult.agStats.unmatchedZero / agEntries.length) * 100).toFixed(1) : '0.0'}%)`);
    if (matchResult.agStats.byReason) {
        console.log('  Distribuzione motivi:');
        const reasons = matchResult.agStats.byReason;
        const ordered = [
            'R1_single_candidate',
            'R2_exact_year',
            'R2_exact_year_and_type',
            'R2_year_margin_1yr',
            'R3_zone_type',
            'R4_unresolved_homonym',
            'fuzzy_strict_single',
            'fuzzy_strict_year',
            'fuzzy_strict_type',
            'fuzzy_strict_ambiguous',
            'no_candidate_in_db'
        ];
        for (const r of ordered) {
            if (reasons[r] !== undefined) {
                console.log(`    * ${r.padEnd(24)}: ${reasons[r]}`);
            }
        }
        for (const [r, count] of Object.entries(reasons)) {
            if (!ordered.includes(r)) {
                console.log(`    * ${r.padEnd(24)}: ${count}`);
            }
        }
    }
    console.log('---------------------------------------------------------------');
    console.log('STATISTICHE SUL CATALOGO (SOLO AG):');
    console.log(`  - Totale record catalogo:   ${matchResult.catalogStats.total}`);
    console.log(`  - true  (doppiati certi):   ${matchResult.catalogStats.trueCount}`);
    console.log(`  - null  (indecisione omon.): ${matchResult.catalogStats.nullCount}`);
    console.log(`  - false (non toccati):      ${matchResult.catalogStats.falseCount}`);
    console.log('---------------------------------------------------------------');
    console.log('STATISTICHE FINALI POST-FUSIONE:');
    console.log(`  - Righe totali annotate:    ${finalRows.length}`);
    console.log(`  - true totali:              ${finalTrueCount}`);
    console.log(`  - null totali:              ${finalNullCount}`);
    if (italianOriginalStats) {
        console.log(`  - Originali IT ('it'):      ${italianOriginalStats.total} (aggiunti: ${italianOriginalStats.added}, promossi da null: ${italianOriginalStats.promotedFromNull}, già true: ${italianOriginalStats.alreadyTrue})`);
    }
    console.log('===============================================================\n');

    // 5. Risoluzione TMDB ID (se richiesta tramite --resolve-ids)
    if (opts.resolveIds) {
        console.log('===============================================================');
        console.log('RISOLUZIONE SCHEDE RESIDUE PER TMDB ID');
        console.log('===============================================================');

        const residualCards = matchResult.agResults
            .filter((r) => r.reason === 'no_candidate_in_db')
            .map((r) => r.agEntry);

        console.log(`[ResolveIDs] Schede AG senza candidato nel catalogo (residuo): ${residualCards.length}`);

        const outputPath = opts.outputPath || DEFAULT_OUTPUT_PATH;
        let baseRows = [];
        if (fs.existsSync(outputPath)) {
            baseRows = await readAnnotationRows(outputPath);
            console.log(`[ResolveIDs] Caricate ${baseRows.length} annotazioni preesistenti da: ${outputPath}`);
        } else {
            baseRows = mergeAnnotationRows(finalRows, identitaRisolte);
            console.log(`[ResolveIDs] File annotazioni non trovato. Usate ${baseRows.length} annotazioni base del match catalogo.`);
        }

        const apiKey = getTmdbApiKey();
        if (!apiKey) {
            console.warn('[ResolveIDs] Avviso: Nessuna chiave TMDB_API_KEY trovata nell\'ambiente o nel file .env.');
        }

        const tmdbCacheDir = opts.tmdbCacheDir || path.join(opts.cacheDir, 'tmdb-api');
        const fallbackDirs = [
            path.join(DEFAULT_TMP_DIR, 'tmdb-api'),
            DEFAULT_TMP_DIR
        ];

        console.log(`[ResolveIDs] Avvio risoluzione (limit: ${opts.limit || 'tutti'}, maxCalls: ${opts.maxCalls === Infinity ? 'illimitato' : opts.maxCalls})...\n`);

        const resolveRes = await resolveResidualCards(residualCards, {
            limit: opts.limit,
            maxCalls: opts.maxCalls,
            cacheDir: tmdbCacheDir,
            fallbackDirs,
            apiKey,
            delayMs: opts.delay,
            onProgress: ({ index, total, card, result, confirmedCount, callsMade, cacheHits, budgetExceeded }) => {
                if (index === 1 || index % 50 === 0 || index === total || budgetExceeded) {
                    const statusStr = result.confirmed && result.hit
                        ? `CONFERMATO (${result.hit.type}:${result.hit.id} via ${result.hit.matchPath})`
                        : `NON confermato (${result.reason})`;
                    console.log(`  [ResolveIDs] [${index}/${total}] "${card.rawTitle}" -> ${statusStr} (tot confermati: ${confirmedCount}, chiamate: ${callsMade}, cache: ${cacheHits})`);
                }
            }
        });

        console.log('\n===============================================================');
        console.log('RIASSUNTO RISOLUZIONE RESIDUO PER TMDB ID');
        console.log('===============================================================');
        console.log(`Schede esaminate:                 ${resolveRes.totalExamined}`);
        console.log(`Identità provata (id confermati): ${resolveRes.confirmedCount} (${resolveRes.totalExamined ? ((resolveRes.confirmedCount / resolveRes.totalExamined) * 100).toFixed(1) : 0}%)`);
        console.log(`  - via titolo italiano:          ${resolveRes.byPath.titolo}`);
        console.log(`  - via titolo originale:         ${resolveRes.byPath.originale}`);
        console.log(`  - via titoli alternativi:       ${resolveRes.byPath.alternativo}`);
        console.log(`Non confermate / nessun match:    ${resolveRes.unconfirmedCount}`);
        console.log(`Chiamate API effettive a TMDB:    ${resolveRes.callsMade}`);
        console.log(`Risposte lette da cache su disco: ${resolveRes.cacheHits}`);
        console.log(`Budget chiamate raggiunto:        ${resolveRes.budgetExceeded ? 'SI (esecuzione interrotta al limite del budget)' : 'NO'}`);
        console.log('===============================================================\n');

        if (opts.dryRun) {
            console.log(`[Writer] Modalità dry-run: nessun file scritto (${resolveRes.resolvedRows.length} nuove righe risolte non salvate).`);
            return { matchResult, resolveResult: resolveRes };
        }

        if (resolveRes.budgetExceeded) {
            console.warn('[Writer] ATTENZIONE: Budget chiamate raggiunto prima di completare il residuo. Nessun file scritto per evitare un file incompleto spacciato per completo. Le chiamate effettuate sono conservate nella cache su disco per la prossima esecuzione.');
            return { matchResult, resolveResult: resolveRes };
        }

        // Unione delle nuove righe risolte con le annotazioni di base.
        // `scriviConDiff` = il writer più il diff agganciato (calcolato prima della scrittura:
        // è l'unico momento in cui su disco c'è ancora il giro precedente).
        const respectGuard = !opts.ignoreGuard && opts.respectGuard !== false;
        if (!respectGuard) {
            console.warn(`[Writer] Guardia disattivata esplicitamente (--ignore-guard): ${opts.guardReason || 'override esplicito da CLI'}`);
        }
        const finalRows = mergeAnnotationRows(baseRows, resolveRes.resolvedRows);
        const writeResult = await scriviConDiff(finalRows, {
            dryRun: false,
            outputPath,
            respectGuard,
            source: 'antoniogenna.net/doppiaggio+tmdb-resolved'
        });

        if (writeResult.written) {
            console.log(`[Writer] Annotazioni aggiornate con successo in: ${writeResult.path}`);
            console.log(`[Writer]   ${writeResult.counts.rows} righe totali (true ${writeResult.counts.true} · null ${writeResult.counts.null}) · meta: ${writeResult.metaPath}`);
            const sidecar = await aggiungiIdentitaRisolte(path.dirname(outputPath), resolveRes.resolvedRows);
            if (sidecar.aggiunte > 0) {
                console.log(`[ResolveIDs] ${sidecar.aggiunte} identità scritte nel sidecar durevole (${sidecar.totali} totali): ${sidecar.path}`);
            }
        } else if (writeResult.reason === 'guard') {
            const drop = (100 - (writeResult.counts.true / writeResult.previous.counts.true) * 100).toFixed(1);
            console.error('[Writer] GUARDIA: le voci vere sono calate a ' + writeResult.counts.true +
                ' da ' + writeResult.previous.counts.true + ' (-' + drop + '%). ' +
                'Il file precedente NON è stato sovrascritto.');
            process.exitCode = 2;
        }

        return { matchResult, resolveResult: resolveRes, writeResult };
    }

    // 7. Scrittura annotazioni: NDJSON accanto al parquet/dump
    const outputPath = opts.outputPath || path.join(path.dirname(opts.moviesPath), DEFAULT_FILENAME);
    const sourceParts = ['antoniogenna.net/doppiaggio'];
    if (animeRows.length > 0) sourceParts.push('anime_airing_state');
    if (italianOriginalRows.length > 0) sourceParts.push('original_language=it');
    if (identitaRisolte.length > 0) sourceParts.push('tmdb-resolved');
    const sourceDesc = sourceParts.join(' ∪ ') + (animeDegraded ? ' (degradato: anime_airing_state assente)' : '');

    const respectGuard = !opts.ignoreGuard && opts.respectGuard !== false;
    if (!respectGuard && !opts.dryRun) {
        console.warn(`[Writer] Guardia disattivata esplicitamente (--ignore-guard): ${opts.guardReason || 'override esplicito da CLI'}`);
    }

    // Il diff di doppiaggio è agganciato qui: calcolato **prima** della riscrittura (su disco c'è
    // ancora il giro precedente) e scritto solo se il giro ha scritto davvero.
    const writeResult = await scriviConDiff(finalRows, {
        dryRun: opts.dryRun,
        outputPath,
        respectGuard,
        source: sourceDesc,
        extraMeta: italianOriginalStats ? { italianOriginals: italianOriginalStats } : null
    });

    if (writeResult.written) {
        console.log(`[Writer] Annotazioni salvate in: ${writeResult.path}`);
        console.log(`[Writer]   ${writeResult.counts.rows} righe (true ${writeResult.counts.true} · null ${writeResult.counts.null}) · meta: ${writeResult.metaPath}`);
    } else if (writeResult.reason === 'guard') {
        const drop = (100 - (writeResult.counts.true / writeResult.previous.counts.true) * 100).toFixed(1);
        console.error('[Writer] GUARDIA: le voci vere sono calate a ' + writeResult.counts.true +
            ' da ' + writeResult.previous.counts.true + ' (-' + drop + '%). ' +
            'Il file precedente NON è stato sovrascritto. Indagare prima di forzare.');
        if (animeDegraded || opts.disableAnime) {
            console.error('[Writer] NOTA: Il calo potrebbe essere causato dall\'assenza dell\'unione anime in questo giro.');
        }
        process.exitCode = 2;
    } else {
        console.log(`[Writer] Modalità dry-run: nessun file scritto (${writeResult.counts.rows} righe che sarebbero scritte: true ${writeResult.counts.true} · null ${writeResult.counts.null}).`);
    }

    // Registra battito di salute
    writeHeartbeat(opts.cacheDir, {
        catalogStats: matchResult.catalogStats,
        agStats: matchResult.agStats,
        anime: {
            enabled: !opts.disableAnime,
            degraded: animeDegraded,
            degradedReason: animeDegradedReason,
            count: animeRows.length,
            mergeStats
        },
        counts: writeResult.counts,
        italianOriginals: italianOriginalStats,
        // Il numero di cambi è ciò che l'operatore guarda dopo un giro: dentro il battito è
        // sopravvive al riavvio della finestra di log.
        diff: writeResult.diff
            ? {
                path: writeResult.diff.path,
                cambiati: writeResult.diff.cambiati,
                diventatiDoppiati: writeResult.diff.diventatiDoppiati,
                nonPiuDoppiati: writeResult.diff.nonPiuDoppiati,
                primoGiro: writeResult.diff.primoGiro
            }
            : null,
        elapsedSeconds: elapsed
    });
    console.log('[HealthCheck] Battito di salute registrato.');

    return {
        matchResult,
        agRows,
        animeRows,
        finalRows,
        mergeStats,
        italianOriginalStats,
        writeResult
    };
}

if (require.main === module) {
    main().catch((err) => {
        console.error('[Cli] Errore irreversibile:', err);
        process.exit(1);
    });
}

module.exports = {
    parseArgs,
    main
};
