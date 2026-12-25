#!/usr/bin/env node
/**
 * push-diff-in-coda.js
 * Invalida dalla cache Redis dei cataloghi (`tmdb_catalog:*`) le pagine che contengono
 * titoli il cui stato di doppiaggio ITA è cambiato nell'ultimo giro di `doppiaggi-source`.
 *
 * PERCHÉ: con il ticket 02 l'indicazione ITA vive nel **nome** (`Nome · ITA`) e non più
 * in un file poster ERDB. Una pagina di catalogo può restare in cache fino a 14 giorni:
 * senza invalidare le pagine colpite dal diff, continuerebbe a mostrare il nome vecchio
 * (senza ITA o con ITA quando non è più doppiato).
 *
 * USO
 *   node scripts/push-diff-in-coda.js
 *   node scripts/push-diff-in-coda.js --file /data/tmdb/ita_annotations.diff.json
 *   node scripts/push-diff-in-coda.js --dry-run
 *   node scripts/push-diff-in-coda.js --attesa-redis 20000
 */

const fs = require('fs');
const path = require('path');
const redisClient = require('../src/cache/redisClient');

const FILE_NAME = 'ita_annotations.diff.json';
const CATALOG_CACHE_PREFIX = 'tmdb_catalog:';
const DEFAULT_ATTESA_REDIS_MS = 10000;
const INTERVALLO_ATTESA_REDIS_MS = 100;

function normalizzaTipo(rawTipo) {
    const t = String(rawTipo || '').trim().toLowerCase();
    if (t === 'movie') return 'movie';
    if (t === 'tv' || t === 'series' || t === 'anime') return 'tv';
    return '';
}

function chiaveEvento(evento) {
    return `${normalizzaTipo(evento?.tipo) || evento?.tipo}|${evento?.id}`;
}

function dirDati(env = process.env) {
    if (env.ITA_DIFF_DIR) return env.ITA_DIFF_DIR;
    if (env.ITA_ANNOTATIONS_DIR) return env.ITA_ANNOTATIONS_DIR;
    if (env.TMDB_DUMP_DIR) return env.TMDB_DUMP_DIR;
    if (fs.existsSync('/data/tmdb')) return '/data/tmdb';
    return path.resolve(__dirname, '..', '.cache', 'tmdb');
}

function percorsoDiffDefault(env = process.env) {
    if (env.ITA_DIFF_PATH) return path.resolve(env.ITA_DIFF_PATH);
    return path.join(dirDati(env), FILE_NAME);
}

function interoPositivo(valore, flag, defaulto) {
    if (valore === undefined || valore === null || valore === '') return defaulto;
    const numero = Number(valore);
    if (!Number.isFinite(numero) || numero <= 0) {
        throw new Error(`${flag} vuole un numero positivo di millisecondi, non "${valore}"`);
    }
    return Math.floor(numero);
}

function parseArgs(argv = [], env = process.env) {
    const opts = {
        filePath: percorsoDiffDefault(env),
        dryRun: false,
        help: false,
        attesaRedisMs: DEFAULT_ATTESA_REDIS_MS
    };
    for (let i = 0; i < argv.length; i++) {
        const arg = argv[i];
        const eq = arg.indexOf('=');
        const flag = eq === -1 ? arg : arg.slice(0, eq);
        const inline = eq === -1 ? null : arg.slice(eq + 1);
        if (arg === '--file' || arg === '--diff' || flag === '--file' || flag === '--diff') {
            const valore = inline !== null ? inline : argv[++i];
            if (!valore) throw new Error(`${flag} richiede un percorso`);
            opts.filePath = path.resolve(valore);
        } else if (arg === '--attesa-redis' || flag === '--attesa-redis') {
            const valore = inline !== null ? inline : argv[++i];
            if (!valore) throw new Error('--attesa-redis richiede un numero di millisecondi');
            opts.attesaRedisMs = interoPositivo(valore, '--attesa-redis', DEFAULT_ATTESA_REDIS_MS);
        } else if (arg === '--dry-run') {
            opts.dryRun = true;
        } else if (arg === '--help' || arg === '-h') {
            opts.help = true;
        }
    }
    return opts;
}

function printHelp() {
    console.log(`
Legge ${FILE_NAME} e invalida in Redis le pagine di catalogo (${CATALOG_CACHE_PREFIX}*)
che contengono titoli il cui stato di doppiaggio ITA è cambiato.

Uso:
  node scripts/push-diff-in-coda.js [opzioni]

Opzioni:
  --file <path>         Percorso dell'artefatto diff
  --attesa-redis <ms>   Attesa massima per la connessione Redis (default ${DEFAULT_ATTESA_REDIS_MS})
  --dry-run             Legge il diff e conta i cambiamenti senza invalidare nulla
  --help, -h            Mostra questa guida
`);
}

function sleep(ms) {
    return new Promise((resolve) => setTimeout(resolve, ms));
}

async function aspettaRedis(redis, {
    tettoMs = DEFAULT_ATTESA_REDIS_MS,
    intervalloMs = INTERVALLO_ATTESA_REDIS_MS,
    log = console,
    prefisso = 'PushDiff'
} = {}) {
    if (!redis) return { pronto: false, attesoMs: 0 };
    if (redis.isAvailable === true || redis.isAvailable === undefined) {
        return { pronto: true, attesoMs: 0 };
    }

    const inizio = Date.now();
    while (Date.now() - inizio < tettoMs) {
        if (redis.isAvailable === true) {
            return { pronto: true, attesoMs: Date.now() - inizio };
        }
        await sleep(intervalloMs);
    }

    if (redis.isAvailable === true) {
        return { pronto: true, attesoMs: Date.now() - inizio };
    }

    log.warn(`[${prefisso}] Redis non pronto dopo ${tettoMs} ms.`);
    return { pronto: false, attesoMs: Date.now() - inizio };
}

function messaggioRedisNonPronto(tettoMs, eventi) {
    return `Redis NON pronto dopo ${tettoMs} ms: impossibile invalidare la cache cataloghi per ${eventi} titoli cambiati.`;
}

function rigaRiepilogo(riassunto, log) {
    log.log(
        `[PushDiff] ${riassunto.eventi} cambiamenti in ${path.basename(riassunto.filePath)}: ` +
        `${riassunto.pagineControllate} pagine controllate, ${riassunto.pagineInvalidate} invalidate, ` +
        `${riassunto.falliti} falliti.`
    );
}

function leggiArtefatto(filePath) {
    if (!fs.existsSync(filePath)) {
        return { ok: false, artefatto: null, motivo: `file assente (${filePath})` };
    }

    let testo;
    try {
        testo = fs.readFileSync(filePath, 'utf8');
    } catch (err) {
        return { ok: false, artefatto: null, motivo: `file illeggibile (${err.code || err.message})` };
    }

    let artefatto;
    try {
        artefatto = JSON.parse(testo);
    } catch (err) {
        return { ok: false, artefatto: null, motivo: `JSON malformato (${err.message})` };
    }

    if (!artefatto || typeof artefatto !== 'object' || Array.isArray(artefatto)) {
        return { ok: false, artefatto: null, motivo: 'il file non contiene un oggetto JSON' };
    }
    if (!Array.isArray(artefatto.changes)) {
        return { ok: false, artefatto: null, motivo: 'il file non ha una lista `changes` (formato diverso?)' };
    }

    return { ok: true, artefatto, motivo: null };
}

function eventoDaCambio(cambio) {
    if (!cambio || typeof cambio !== 'object') return null;
    const tipo = typeof cambio.tipo === 'string' ? cambio.tipo.trim() : '';
    let id = '';
    if (typeof cambio.id === 'number' && Number.isFinite(cambio.id)) id = String(cambio.id);
    else if (typeof cambio.id === 'string' && cambio.id.trim()) id = cambio.id.trim();

    if (!tipo || !id) return null;
    return { tipo, id, badge: cambio.badge === undefined ? null : cambio.badge };
}

function eventiDaArtefatto(artefatto) {
    const eventi = [];
    let scartati = 0;
    for (const cambio of artefatto.changes || []) {
        const evento = eventoDaCambio(cambio);
        if (evento) eventi.push(evento);
        else scartati++;
    }
    return { eventi, scartati };
}

function chiaviMetaPerDiff(meta, mappingStore = null) {
    if (!meta || typeof meta !== 'object') return [];
    const out = [];
    const tipoFallback = normalizzaTipo(meta.media_type || meta.type);

    const aggiungi = (tipo, id) => {
        const t = normalizzaTipo(tipo) || tipoFallback;
        const cleanId = String(id || '').trim();
        if (t && cleanId) out.push(`${t}|${cleanId}`);
    };

    if (meta._airingDocTmdbId !== undefined && meta._airingDocTmdbId !== null) {
        aggiungi(tipoFallback, meta._airingDocTmdbId);
    }
    if (meta._tmdbId !== undefined && meta._tmdbId !== null) {
        aggiungi(tipoFallback, meta._tmdbId);
    }
    if (meta.tmdbId !== undefined && meta.tmdbId !== null) {
        aggiungi(tipoFallback, meta.tmdbId);
    }
    if (meta.tmdb_id !== undefined && meta.tmdb_id !== null) {
        aggiungi(tipoFallback, meta.tmdb_id);
    }

    const rawId = String(meta.id || '').replace(/_ita_offset$/, '').trim();
    if (rawId.startsWith('tmdb:')) {
        const parts = rawId.split(':');
        if (parts.length >= 3 && (parts[1] === 'movie' || parts[1] === 'tv' || parts[1] === 'series')) {
            aggiungi(parts[1], parts[2]);
        } else if (parts[1]) {
            aggiungi(tipoFallback, parts[1]);
        }
    } else if (rawId.startsWith('kitsu:') && mappingStore && typeof mappingStore.resolveTmdbFromKitsu === 'function') {
        const kitsuId = rawId.slice('kitsu:'.length).split(':')[0];
        if (/^\d+$/.test(kitsuId)) {
            try {
                const mapped = mappingStore.resolveTmdbFromKitsu(kitsuId);
                if (mapped) aggiungi(tipoFallback, mapped);
            } catch (_e) { /* difensivo */ }
        }
    } else if (/^\d+$/.test(rawId)) {
        aggiungi(tipoFallback, rawId);
    }

    return out;
}

async function elencaChiaviCatalogo(redis, prefix = CATALOG_CACHE_PREFIX) {
    if (typeof redis.scan === 'function') {
        const chiavi = [];
        let cursor = '0';
        do {
            const res = await redis.scan(cursor, 'MATCH', `${prefix}*`, 'COUNT', 200);
            cursor = String(res[0]);
            const batch = Array.isArray(res[1]) ? res[1] : [];
            for (const k of batch) chiavi.push(k);
        } while (cursor !== '0');
        return chiavi;
    }
    if (typeof redis.keys === 'function') {
        return await redis.keys(`${prefix}*`);
    }
    throw new Error('Il client Redis non supporta scan né keys.');
}

async function invalidaCacheCataloghi(redis, eventi, {
    prefix = CATALOG_CACHE_PREFIX,
    mappingStore = null,
    log = console
} = {}) {
    const cambiSet = new Set(eventi.map(chiaveEvento));
    const chiavi = await elencaChiaviCatalogo(redis, prefix);
    let pagineControllate = 0;
    let pagineInvalidate = 0;
    let falliti = 0;

    for (const key of chiavi) {
        try {
            const raw = await redis.get(key);
            if (!raw) continue;
            pagineControllate++;
            const parsed = JSON.parse(raw);
            const metas = parsed?.v?.metas;
            if (!Array.isArray(metas) || metas.length === 0) continue;

            const colpita = metas.some((meta) =>
                chiaviMetaPerDiff(meta, mappingStore).some((k) => cambiSet.has(k))
            );
            if (colpita) {
                await redis.del(key);
                pagineInvalidate++;
            }
        } catch (err) {
            falliti++;
            log.warn(`[PushDiff] Errore controllo/invalidazione chiave ${key}: ${err.message}`);
        }
    }

    return { pagineControllate, pagineInvalidate, falliti };
}

/**
 * Legge il diff e invalida in Redis le pagine di catalogo (`tmdb_catalog:*`) che contengono
 * i titoli cambiati. Mantiene la firma e i contatori compatibili con lo script chiamato da timer.
 */
async function invalidaCachePerDiff(opts = {}) {
    const {
        filePath = percorsoDiffDefault(),
        redis = redisClient,
        mappingStore = undefined,
        log = console,
        dryRun = false,
        attesaRedisMs = DEFAULT_ATTESA_REDIS_MS,
        attesaRedisIntervalloMs = INTERVALLO_ATTESA_REDIS_MS,
        prefix = CATALOG_CACHE_PREFIX
    } = opts;

    const riassunto = {
        filePath,
        eventi: 0,
        pagineControllate: 0,
        pagineInvalidate: 0,
        falliti: 0,
        scartati: 0,
        primoGiro: false,
        motivo: null,
        saltato: null
    };

    const lettura = leggiArtefatto(filePath);
    if (!lettura.ok) {
        riassunto.motivo = lettura.motivo;
        log.log(`[PushDiff] ${lettura.motivo}: nessuna invalidazione da eseguire.`);
        return riassunto;
    }

    const artefatto = lettura.artefatto;
    riassunto.primoGiro = artefatto.primoGiro === true;

    const { eventi, scartati } = eventiDaArtefatto(artefatto);
    riassunto.eventi = eventi.length;
    riassunto.scartati = scartati;

    if (scartati > 0) {
        log.warn(`[PushDiff] ${scartati} cambi senza tipo/id leggibili: scartati.`);
    }

    if (riassunto.primoGiro) {
        log.log('[PushDiff] artefatto di primo giro: nessuna invalidazione per contratto.');
    }

    if (artefatto.guardia === true) {
        log.log('[PushDiff] giro bloccato dalla guardia: nessun doppiaggio è cambiato.');
    }

    if (dryRun) {
        log.log(`[PushDiff] dry-run: ${eventi.length} cambiamenti in ${path.basename(filePath)}, nessuna chiave invalidata.`);
        return riassunto;
    }

    if (!eventi.length) {
        rigaRiepilogo(riassunto, log);
        return riassunto;
    }

    const attesa = await aspettaRedis(redis, {
        tettoMs: attesaRedisMs,
        intervalloMs: attesaRedisIntervalloMs,
        log,
        prefisso: 'PushDiff'
    });
    if (!attesa.pronto) {
        riassunto.saltato = messaggioRedisNonPronto(attesaRedisMs, eventi.length);
        log.warn(`[PushDiff] ${riassunto.saltato}`);
        riassunto.falliti = eventi.length;
        rigaRiepilogo(riassunto, log);
        return riassunto;
    }

    let resolver = mappingStore;
    if (resolver === undefined) {
        try {
            resolver = require('../src/anime').animeMappingStore;
        } catch (_e) {
            resolver = null;
        }
    }

    try {
        const esito = await invalidaCacheCataloghi(redis, eventi, { prefix, mappingStore: resolver, log });
        riassunto.pagineControllate = esito.pagineControllate;
        riassunto.pagineInvalidate = esito.pagineInvalidate;
        riassunto.falliti = esito.falliti;
    } catch (err) {
        log.error(`[PushDiff] Errore invalidazione cache cataloghi: ${err.message}`);
        riassunto.falliti = eventi.length;
    }

    rigaRiepilogo(riassunto, log);
    return riassunto;
}

async function chiudiRedis(redis = redisClient) {
    if (!redis || typeof redis.quit !== 'function') return;
    try {
        await redis.quit();
    } catch (_) { /* già chiuso */ }
}

async function main(argv = process.argv.slice(2), env = process.env, dip = {}) {
    const log = dip.log || console;

    let opts;
    try {
        opts = parseArgs(argv, env);
    } catch (err) {
        log.error(`[PushDiff] ${err.message}`);
        return 1;
    }

    if (opts.help) {
        printHelp();
        return 0;
    }

    const redis = dip.redis === undefined ? redisClient : dip.redis;

    try {
        try { require('dotenv').config(); } catch (_) { /* dotenv opzionale */ }
        const esito = await invalidaCachePerDiff({ ...opts, redis, log, mappingStore: dip.mappingStore });
        return esito.falliti > 0 ? 1 : 0;
    } catch (err) {
        log.error('[PushDiff] errore inatteso:', err);
        return 1;
    } finally {
        await chiudiRedis(redis);
    }
}

if (require.main === module) {
    let tetto = DEFAULT_ATTESA_REDIS_MS;
    try {
        tetto = parseArgs(process.argv.slice(2), process.env).attesaRedisMs;
    } catch (_) { /* argomenti invalidi gestiti da main */ }

    let finito = false;
    const watchdog = setTimeout(() => {
        process.exit(finito ? (process.exitCode || 0) : 1);
    }, tetto + 5000);
    watchdog.unref();

    main().then((codice) => { finito = true; process.exitCode = codice; });
}

module.exports = {
    FILE_NAME,
    CATALOG_CACHE_PREFIX,
    DEFAULT_ATTESA_REDIS_MS,
    INTERVALLO_ATTESA_REDIS_MS,
    dirDati,
    percorsoDiffDefault,
    parseArgs,
    leggiArtefatto,
    eventoDaCambio,
    eventiDaArtefatto,
    chiaviMetaPerDiff,
    invalidaCacheCataloghi,
    invalidaCachePerDiff,
    // Alias temporaneo per retrocompatibilità
    pushDiffInCoda: invalidaCachePerDiff,
    aspettaRedis,
    messaggioRedisNonPronto,
    rigaRiepilogo,
    main
};
