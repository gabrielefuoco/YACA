/**
 * .scratch/audit3/misura-latenza.js
 *
 * Probe READ-ONLY per misurare la latenza di ogni stadio della ricerca testuale
 * (cercaUnificata + composizione pagina in catalogHandler / StremioFormatter)
 * e lo stadio isolato di arricchimento Tier 2 (enrichTier2Items).
 *
 * Uso:
 *   node .scratch/audit3/misura-latenza.js                 # esegue tutte le 7 query + bench enrich
 *   node .scratch/audit3/misura-latenza.js --query batman  # singola query: cold + warm nello stesso processo
 *   node .scratch/audit3/misura-latenza.js --bench-enrich  # bench isolato enrichTier2Items (cold + warm)
 */

const path = require('path');
const fs = require('fs');
const { spawnSync } = require('child_process');

const REPO_ROOT = path.resolve(__dirname, '../..');
const SCRATCH_DB_PATH = path.resolve(__dirname, 'catalog.duckdb');
const SCRATCH_LEARNED_DB = path.resolve(__dirname, 'learned_names_probe.db');

if (!process.env.DUCKDB_PATH && fs.existsSync(SCRATCH_DB_PATH)) {
    process.env.DUCKDB_PATH = SCRATCH_DB_PATH;
}

const QUERIES = [
    'batman',
    'inception',
    'interstellar',
    'pulp fiction',
    'spiderman',
    'la citta incantata',
    'tema horror'
];

function parseArgs(argv) {
    if (argv.includes('--bench-enrich')) {
        return { mode: 'bench-enrich' };
    }
    const idx = argv.indexOf('--query');
    if (idx !== -1 && argv[idx + 1] !== undefined) {
        return { mode: 'single', singleQuery: argv[idx + 1] };
    }
    return { mode: 'all' };
}

function ensureScratchLearnedDb() {
    const src = path.join(REPO_ROOT, '.cache/tmdb/learned_names.db');
    if (fs.existsSync(src)) {
        fs.copyFileSync(src, SCRATCH_LEARNED_DB);
    }
    process.env.LEARNED_NAMES_DB = SCRATCH_LEARNED_DB;
}

async function runSingleQueryProcess(query) {
    require('dotenv').config({ path: path.join(REPO_ROOT, '.env'), quiet: true });
    ensureScratchLearnedDb();
    BigInt.prototype.toJSON = function () { return Number(this); };

    const { performance } = require('perf_hooks');

    let currentTrace = null;
    let initDepth = 0;
    let textRepairDepth = 0;
    let tier1FilterDepth = 0;
    let insideBadges = false;

    function newTrace(phase, q) {
        return {
            phase,
            query: q,
            totalCatalogHandlerMs: 0,
            preRouteCatalogMs: 0,
            routeCatalogRequestMs: 0,
            cercaUnificataMs: 0,
            pianificaQueryMs: 0,
            compilaIntentiMs: 0,
            eseguiPianiMs: 0,
            ricercaLocaleMs: 0,
            candidatiLocaliMs: 0,
            tier1DuckDbMs: 0,
            tier1DuckDbInitMs: 0,
            tier1DuckDbCompileMs: 0,
            tier1DuckDbSqlMs: 0,
            tier1DuckDbMapMs: 0,
            tier2FtsMs: 0,
            learnedTitlesMs: 0,
            mergeMs: 0,
            textRepairTotalMs: 0,
            textRepairRisolviMs: 0,
            textRepairFetchMs: 0,
            enrichTotalMs: 0,
            enrichTargetCount: 0,
            enrichTmdbHttpCalls: 0,
            enrichTmdbBudgetDelta: {},
            enrichNetworkWaitSumMs: 0,
            enrichNetworkWallMs: 0,
            enrichCpuMs: 0,
            enrichCacheGetsMs: 0,
            enrichCacheSetsMs: 0,
            enrichCacheHits: 0,
            enrichCacheMisses: 0,
            postRouteFilterDedupMs: 0,
            applySpecialOrderingMs: 0,
            formatStremioCatalogMs: 0,
            sanitizeInsideBadgesMs: 0,
            sanitizeInsideBadgesCalls: 0,
            applyPostCacheBadgesMs: 0,
            itaSnapshotMs: 0,
            resolveImdbMapMs: 0,
            allineaIdFilmMs: 0,
            counts: {
                tier1: 0,
                tier2: 0,
                learned: 0,
                repaired: 0,
                afterEnrich: 0,
                finalMetas: 0
            },
            mode: null,
            repairedInfo: null,
            httpCallsDetail: []
        };
    }

    function wrapMethod(obj, key, wrapperFactory) {
        const orig = obj[key];
        if (typeof orig !== 'function') return;
        obj[key] = wrapperFactory(orig);
    }

    const axiosClientMod = require(path.join(REPO_ROOT, 'src/infra/axiosClient'));
    const httpSpans = [];
    wrapMethod(axiosClientMod, 'createAxiosClient', (origCreate) => {
        return function (...args) {
            const client = origCreate.apply(this, args);
            client.interceptors.request.use((cfg) => {
                cfg._probeStart = performance.now();
                return cfg;
            });
            client.interceptors.response.use(
                (res) => {
                    if (currentTrace && res?.config?._probeStart !== undefined) {
                        const dur = performance.now() - res.config._probeStart;
                        const t0 = res.config._probeStart;
                        if (!res.isBudgetSkipped) {
                            httpSpans.push({ t0, t1: t0 + dur, url: res.config.url, status: res.status });
                            currentTrace.enrichTmdbHttpCalls += 1;
                            currentTrace.enrichNetworkWaitSumMs += dur;
                            currentTrace.httpCallsDetail.push({ url: res.config.url, ms: Number(dur.toFixed(2)), status: res.status });
                        }
                    }
                    return res;
                },
                (err) => {
                    if (currentTrace && err?.config?._probeStart !== undefined) {
                        const dur = performance.now() - err.config._probeStart;
                        const t0 = err.config._probeStart;
                        httpSpans.push({ t0, t1: t0 + dur, url: err.config.url, status: err.response?.status || 'ERR' });
                        currentTrace.enrichTmdbHttpCalls += 1;
                        currentTrace.enrichNetworkWaitSumMs += dur;
                        currentTrace.httpCallsDetail.push({ url: err.config.url, ms: Number(dur.toFixed(2)), status: err.response?.status || 'ERR' });
                    }
                    return Promise.reject(err);
                }
            );
            return client;
        };
    });

    const tmdbBudgetMod = require(path.join(REPO_ROOT, 'src/clients/tmdbBudget'));

    const CacheManager = require(path.join(REPO_ROOT, 'src/cache/CacheManager'));
    wrapMethod(CacheManager.prototype, 'getWithStatus', (orig) => {
        return async function (...args) {
            const t0 = performance.now();
            const res = await orig.apply(this, args);
            const dt = performance.now() - t0;
            if (currentTrace && this.namespace === 'tmdb_details_raw') {
                currentTrace.enrichCacheGetsMs += dt;
                if (res?.status === 'miss') currentTrace.enrichCacheMisses += 1;
                else currentTrace.enrichCacheHits += 1;
            }
            return res;
        };
    });
    wrapMethod(CacheManager.prototype, 'set', (orig) => {
        return async function (...args) {
            const t0 = performance.now();
            const res = await orig.apply(this, args);
            const dt = performance.now() - t0;
            if (currentTrace && this.namespace === 'tmdb_details_raw') {
                currentTrace.enrichCacheSetsMs += dt;
            }
            return res;
        };
    });

    const duckDbStore = require(path.join(REPO_ROOT, 'src/indice/duckDbStore'));
    wrapMethod(duckDbStore, 'init', (orig) => {
        return async function (...args) {
            initDepth += 1;
            const t0 = performance.now();
            try {
                return await orig.apply(this, args);
            } finally {
                if (currentTrace) currentTrace.tier1DuckDbInitMs += (performance.now() - t0);
                initDepth -= 1;
            }
        };
    });
    wrapMethod(duckDbStore, 'query', (orig) => {
        return async function (...args) {
            const initBefore = currentTrace ? currentTrace.tier1DuckDbInitMs : 0;
            const t0 = performance.now();
            try {
                return await orig.apply(this, args);
            } finally {
                if (currentTrace && initDepth === 0 && textRepairDepth === 0 && tier1FilterDepth > 0) {
                    const initDelta = currentTrace.tier1DuckDbInitMs - initBefore;
                    currentTrace.tier1DuckDbSqlMs += Math.max(0, (performance.now() - t0) - initDelta);
                }
            }
        };
    });

    const compilerMod = require(path.join(REPO_ROOT, 'src/indice/compiler'));
    wrapMethod(compilerMod, 'compileQuery', (orig) => {
        return async function (...args) {
            const t0 = performance.now();
            try {
                return await orig.apply(this, args);
            } finally {
                if (currentTrace && tier1FilterDepth > 0 && textRepairDepth === 0) {
                    currentTrace.tier1DuckDbCompileMs += (performance.now() - t0);
                }
            }
        };
    });

    const duckDbProvider = require(path.join(REPO_ROOT, 'src/indice/duckDbProvider'));
    wrapMethod(duckDbProvider, 'getDuckDbCatalogFromFilters', (orig) => {
        return async function (filters, ...rest) {
            const isRepairFetch = Boolean(filters && Array.isArray(filters.ids));
            if (!isRepairFetch) tier1FilterDepth += 1;
            const sqlBefore = currentTrace ? currentTrace.tier1DuckDbSqlMs : 0;
            const compileBefore = currentTrace ? currentTrace.tier1DuckDbCompileMs : 0;
            const initBefore = currentTrace ? currentTrace.tier1DuckDbInitMs : 0;
            const t0 = performance.now();
            try {
                const res = await orig.call(this, filters, ...rest);
                const dt = performance.now() - t0;
                if (currentTrace) {
                    if (isRepairFetch) {
                        currentTrace.textRepairFetchMs += dt;
                        currentTrace.counts.repaired = Array.isArray(res) ? res.length : 0;
                    } else {
                        currentTrace.tier1DuckDbMs += dt;
                        const sqlDelta = currentTrace.tier1DuckDbSqlMs - sqlBefore;
                        const compileDelta = currentTrace.tier1DuckDbCompileMs - compileBefore;
                        const initDelta = currentTrace.tier1DuckDbInitMs - initBefore;
                        currentTrace.tier1DuckDbMapMs += Math.max(0, dt - initDelta - sqlDelta - compileDelta);
                        currentTrace.counts.tier1 = Array.isArray(res) ? res.length : 0;
                    }
                }
                return res;
            } finally {
                if (!isRepairFetch) tier1FilterDepth -= 1;
            }
        };
    });

    const indiceMod = require(path.join(REPO_ROOT, 'src/indice'));

    const tier2SearchMod = require(path.join(REPO_ROOT, 'src/ricerca/tier2Search'));
    wrapMethod(tier2SearchMod, 'searchTier2', (orig) => {
        return function (...args) {
            const t0 = performance.now();
            const res = orig.apply(this, args);
            if (currentTrace) {
                currentTrace.tier2FtsMs += (performance.now() - t0);
                currentTrace.counts.tier2 = Array.isArray(res) ? res.length : 0;
            }
            return res;
        };
    });
    wrapMethod(tier2SearchMod, 'searchLearnedTitles', (orig) => {
        return async function (...args) {
            const t0 = performance.now();
            const res = await orig.apply(this, args);
            if (currentTrace) {
                currentTrace.learnedTitlesMs += (performance.now() - t0);
                currentTrace.counts.learned = Array.isArray(res) ? res.length : 0;
            }
            return res;
        };
    });

    const fusioneMod = require(path.join(REPO_ROOT, 'src/ricerca/fusione'));
    wrapMethod(fusioneMod, 'mergeLocalWithTier2', (orig) => {
        return function (...args) {
            const t0 = performance.now();
            const res = orig.apply(this, args);
            if (currentTrace) currentTrace.mergeMs += (performance.now() - t0);
            return res;
        };
    });

    const semiTitoliMod = require(path.join(REPO_ROOT, 'src/ricerca/semiTitoli'));
    wrapMethod(semiTitoliMod, 'risolviSemeDettagliato', (orig) => {
        return async function (...args) {
            textRepairDepth += 1;
            const t0 = performance.now();
            try {
                const res = await orig.apply(this, args);
                if (currentTrace) {
                    currentTrace.textRepairRisolviMs += (performance.now() - t0);
                    currentTrace.repairedInfo = res ? { id: res.id, titolo: res.titolo } : null;
                }
                return res;
            } finally {
                textRepairDepth -= 1;
            }
        };
    });

    const tier2EnrichMod = require(path.join(REPO_ROOT, 'src/ricerca/tier2Enrich'));
    wrapMethod(tier2EnrichMod, 'enrichTier2Items', (orig) => {
        return async function (items, ...rest) {
            if (!currentTrace) return orig.call(this, items, ...rest);
            const targetCount = Array.isArray(items) ? items.filter(x => x && x[tier2EnrichMod.TIER2_FLAG]).length : 0;
            currentTrace.enrichTargetCount = targetCount;
            const mBefore = tmdbBudgetMod.getMetrics();
            httpSpans.length = 0;
            const t0 = performance.now();
            const res = await orig.call(this, items, ...rest);
            const dt = performance.now() - t0;
            const mAfter = tmdbBudgetMod.getMetrics();
            currentTrace.enrichTotalMs += dt;
            currentTrace.enrichTmdbBudgetDelta = {
                totalCalls: mAfter.totalCalls - mBefore.totalCalls,
                byCategory: Object.fromEntries(
                    Object.keys(mAfter.byCategory).map(k => [k, (mAfter.byCategory[k] || 0) - (mBefore.byCategory[k] || 0)])
                )
            };
            if (httpSpans.length > 0) {
                const sorted = [...httpSpans].sort((a, b) => a.t0 - b.t0);
                let unionMs = 0;
                let curStart = sorted[0].t0;
                let curEnd = sorted[0].t1;
                for (let i = 1; i < sorted.length; i++) {
                    if (sorted[i].t0 <= curEnd) {
                        curEnd = Math.max(curEnd, sorted[i].t1);
                    } else {
                        unionMs += (curEnd - curStart);
                        curStart = sorted[i].t0;
                        curEnd = sorted[i].t1;
                    }
                }
                unionMs += (curEnd - curStart);
                currentTrace.enrichNetworkWallMs = unionMs;
            }
            currentTrace.enrichCpuMs = Math.max(0, dt - currentTrace.enrichNetworkWallMs);
            return res;
        };
    });

    const pianificatoreMod = require(path.join(REPO_ROOT, 'src/ricerca/pianificatore'));
    wrapMethod(pianificatoreMod, 'pianifica', (orig) => {
        return async function (...args) {
            const t0 = performance.now();
            const res = await orig.apply(this, args);
            if (currentTrace) currentTrace.pianificaQueryMs += (performance.now() - t0);
            return res;
        };
    });

    const compilatoreMod = require(path.join(REPO_ROOT, 'src/ricerca/compilatore'));
    wrapMethod(compilatoreMod, 'compilaIntenti', (orig) => {
        return function (...args) {
            const t0 = performance.now();
            const res = orig.apply(this, args);
            if (currentTrace) {
                currentTrace.compilaIntentiMs += (performance.now() - t0);
                currentTrace.mode = (res?.piani || []).map(p => p.modo).join('+') || 'nessuno';
            }
            return res;
        };
    });
    wrapMethod(compilatoreMod, 'eseguiPiani', (orig) => {
        return async function (...args) {
            const t0 = performance.now();
            const res = await orig.apply(this, args);
            if (currentTrace) currentTrace.eseguiPianiMs += (performance.now() - t0);
            return res;
        };
    });

    const ricercaUnificataMod = require(path.join(REPO_ROOT, 'src/ricerca/ricercaUnificata'));
    wrapMethod(ricercaUnificataMod, 'cercaUnificata', (orig) => {
        return async function (...args) {
            const t0 = performance.now();
            const res = await orig.apply(this, args);
            const dt = performance.now() - t0;
            if (currentTrace) {
                currentTrace.cercaUnificataMs += dt;
                currentTrace.counts.afterEnrich = Array.isArray(res) ? res.length : 0;
                currentTrace.textRepairTotalMs = currentTrace.textRepairRisolviMs + currentTrace.textRepairFetchMs;
                if (currentTrace.mode === 'testo') {
                    currentTrace.ricercaLocaleMs = Math.max(0, dt - currentTrace.pianificaQueryMs - currentTrace.compilaIntentiMs);
                    currentTrace.candidatiLocaliMs = Math.max(0, currentTrace.ricercaLocaleMs - currentTrace.enrichTotalMs);
                }
            }
            return res;
        };
    });

    const StremioFormatterMod = require(path.join(REPO_ROOT, 'src/stremio/formatters/StremioFormatter'));
    wrapMethod(StremioFormatterMod, 'sanitizeCatalogMeta', (orig) => {
        return function (...args) {
            const t0 = performance.now();
            const res = orig.apply(this, args);
            const dt = performance.now() - t0;
            if (currentTrace && insideBadges) {
                currentTrace.sanitizeInsideBadgesMs += dt;
                currentTrace.sanitizeInsideBadgesCalls += 1;
            }
            return res;
        };
    });
    wrapMethod(StremioFormatterMod, 'formatStremioCatalog', (orig) => {
        return function (...args) {
            const t0 = performance.now();
            const res = orig.apply(this, args);
            if (currentTrace) currentTrace.formatStremioCatalogMs += (performance.now() - t0);
            return res;
        };
    });

    const itaAnnotationsMod = require(path.join(REPO_ROOT, 'src/catalog/itaAnnotations'));
    wrapMethod(itaAnnotationsMod, 'getSnapshot', (orig) => {
        return async function (...args) {
            const t0 = performance.now();
            const res = await orig.apply(this, args);
            if (currentTrace) currentTrace.itaSnapshotMs += (performance.now() - t0);
            return res;
        };
    });

    const badgesMod = require(path.join(REPO_ROOT, 'src/stremio/badges'));
    wrapMethod(badgesMod, 'resolveImdbMap', (orig) => {
        return async function (...args) {
            const t0 = performance.now();
            const res = await orig.apply(this, args);
            if (currentTrace) currentTrace.resolveImdbMapMs += (performance.now() - t0);
            return res;
        };
    });
    wrapMethod(badgesMod, 'applyPostCacheBadges', (orig) => {
        return async function (...args) {
            insideBadges = true;
            const t0 = performance.now();
            try {
                const res = await orig.apply(this, args);
                if (currentTrace) currentTrace.applyPostCacheBadgesMs += (performance.now() - t0);
                return res;
            } finally {
                insideBadges = false;
            }
        };
    });

    const metaMod = require(path.join(REPO_ROOT, 'src/stremio/meta'));
    wrapMethod(metaMod, 'allineaIdFilm', (orig) => {
        return function (...args) {
            const t0 = performance.now();
            const res = orig.apply(this, args);
            if (currentTrace) currentTrace.allineaIdFilmMs += (performance.now() - t0);
            return res;
        };
    });

    const catalogSortingMod = require(path.join(REPO_ROOT, 'src/catalog/catalogSorting'));
    wrapMethod(catalogSortingMod, 'applyCatalogSpecialOrdering', (orig) => {
        return function (...args) {
            const t0 = performance.now();
            const res = orig.apply(this, args);
            if (currentTrace) currentTrace.applySpecialOrderingMs += (performance.now() - t0);
            return res;
        };
    });

    let routeStartedAt = 0;
    let routeEndedAt = 0;
    let handlerStartedAt = 0;
    let formatStartedAt = 0;
    const CatalogRouterMod = require(path.join(REPO_ROOT, 'src/stremio/CatalogRouter'));
    wrapMethod(CatalogRouterMod, 'routeCatalogRequest', (orig) => {
        return async function (...args) {
            routeStartedAt = performance.now();
            if (currentTrace && handlerStartedAt > 0) {
                currentTrace.preRouteCatalogMs += (routeStartedAt - handlerStartedAt);
            }
            const res = await orig.apply(this, args);
            routeEndedAt = performance.now();
            if (currentTrace) currentTrace.routeCatalogRequestMs += (routeEndedAt - routeStartedAt);
            return res;
        };
    });

    const origFmt = StremioFormatterMod.formatStremioCatalog;
    StremioFormatterMod.formatStremioCatalog = function (...args) {
        formatStartedAt = performance.now();
        if (currentTrace && routeEndedAt > 0) {
            currentTrace.postRouteFilterDedupMs += Math.max(0, formatStartedAt - routeEndedAt - currentTrace.applySpecialOrderingMs);
        }
        return origFmt.apply(this, args);
    };

    const { catalogHandler } = require(path.join(REPO_ROOT, 'src/stremio/catalogHandler'));

    const userConfig = {
        activeProfileId: 'default',
        profiles: [
            {
                id: 'default',
                settings: {
                    typeSelectors: { movie: true, series: true, anime: 'include' }
                }
            }
        ]
    };

    const args = {
        id: 'yaca_search_standard',
        type: 'movie',
        extra: { search: query, skip: 0 }
    };
    const hostUrl = 'http://localhost:7000';

    const runs = {};
    for (const phase of ['cold', 'warm']) {
        currentTrace = newTrace(phase, query);
        routeStartedAt = 0;
        routeEndedAt = 0;
        formatStartedAt = 0;
        handlerStartedAt = performance.now();
        const response = await catalogHandler(args, userConfig, hostUrl);
        const totalMs = performance.now() - handlerStartedAt;
        currentTrace.totalCatalogHandlerMs = totalMs;
        currentTrace.counts.finalMetas = Array.isArray(response?.metas) ? response.metas.length : 0;

        const traceDone = currentTrace;
        // Disattiva currentTrace PRIMA delle misure isolate così non contaminano i contatori!
        currentTrace = null;

        const metasCopy = (response?.metas || []).map(m => ({ ...m }));
        const tSan0 = performance.now();
        for (const m of metasCopy) {
            StremioFormatterMod.sanitizeCatalogMeta(m, {
                shouldApplyEpisodeBadge: false,
                isLandscapeEnabled: false,
                userConfig,
                hostUrl
            });
        }
        const isolatedSanitizeMs = performance.now() - tSan0;

        const tFmt0 = performance.now();
        origFmt(
            metasCopy,
            'yaca_search_standard',
            'movie',
            userConfig,
            false,
            hostUrl,
            null
        );
        const isolatedFormatMs = performance.now() - tFmt0;

        traceDone.isolatedFormatting = {
            metasCount: metasCopy.length,
            sanitizeMs: Number(isolatedSanitizeMs.toFixed(3)),
            formatStremioCatalogMs: Number(isolatedFormatMs.toFixed(3))
        };

        runs[phase] = traceDone;
    }

    try { await indiceMod.close(); } catch (_) {}
    try { tier2SearchMod.closeTier2Search(); } catch (_) {}
    try { require(path.join(REPO_ROOT, 'src/ricerca/risolutori')).chiudiPersone(); } catch (_) {}
    try {
        const redisClient = require(path.join(REPO_ROOT, 'src/cache/redisClient'));
        if (redisClient && typeof redisClient.disconnect === 'function') redisClient.disconnect();
    } catch (_) {}

    process.stdout.write(`__RESULT_JSON__:${JSON.stringify({ query, runs })}\n`);
}

async function runEnrichBenchProcess() {
    require('dotenv').config({ path: path.join(REPO_ROOT, '.env'), quiet: true });
    ensureScratchLearnedDb();
    BigInt.prototype.toJSON = function () { return Number(this); };

    const { performance } = require('perf_hooks');
    const { chiaveEffettiva } = require(path.join(REPO_ROOT, 'src/configurazione'));
    const tmdbApiKey = chiaveEffettiva({ servizio: 'tmdb' });

    const axiosClientMod = require(path.join(REPO_ROOT, 'src/infra/axiosClient'));
    let activePhase = null;
    const httpSpans = [];
    const origCreate = axiosClientMod.createAxiosClient;
    axiosClientMod.createAxiosClient = function (...args) {
        const client = origCreate.apply(this, args);
        client.interceptors.request.use((cfg) => {
            cfg._probeStart = performance.now();
            return cfg;
        });
        client.interceptors.response.use(
            (res) => {
                if (activePhase && res?.config?._probeStart !== undefined && !res.isBudgetSkipped) {
                    const dur = performance.now() - res.config._probeStart;
                    httpSpans.push({ t0: res.config._probeStart, t1: res.config._probeStart + dur, url: res.config.url, status: res.status });
                }
                return res;
            },
            (err) => {
                if (activePhase && err?.config?._probeStart !== undefined) {
                    const dur = performance.now() - err.config._probeStart;
                    httpSpans.push({ t0: err.config._probeStart, t1: err.config._probeStart + dur, url: err.config.url, status: err.response?.status || 'ERR' });
                }
                return Promise.reject(err);
            }
        );
        return client;
    };

    const CacheManager = require(path.join(REPO_ROOT, 'src/cache/CacheManager'));
    const cacheMetrics = { gets: 0, hits: 0, misses: 0, sets: 0, getMs: 0, setMs: 0 };
    const origGet = CacheManager.prototype.getWithStatus;
    CacheManager.prototype.getWithStatus = async function (...args) {
        const t0 = performance.now();
        const res = await origGet.apply(this, args);
        const dt = performance.now() - t0;
        if (activePhase && this.namespace === 'tmdb_details_raw') {
            cacheMetrics.gets += 1;
            cacheMetrics.getMs += dt;
            if (res?.status === 'miss') cacheMetrics.misses += 1;
            else cacheMetrics.hits += 1;
        }
        return res;
    };
    const origSet = CacheManager.prototype.set;
    CacheManager.prototype.set = async function (...args) {
        const t0 = performance.now();
        const res = await origSet.apply(this, args);
        const dt = performance.now() - t0;
        if (activePhase && this.namespace === 'tmdb_details_raw') {
            cacheMetrics.sets += 1;
            cacheMetrics.setMs += dt;
        }
        return res;
    };

    const tmdbBudgetMod = require(path.join(REPO_ROOT, 'src/clients/tmdbBudget'));
    const { mapTier2RowToMeta } = require(path.join(REPO_ROOT, 'src/ricerca/tier2Search'));
    const { enrichTier2Items, ENRICH_BUDGET_MS, ENRICH_CONCURRENCY } = require(path.join(REPO_ROOT, 'src/ricerca/tier2Enrich'));

    // 14 titoli reali TMDB (mix di film popolari e di coda lunga, rappresentativi di una pagina
    // con 6 locali + 14 Tier 2 come `interstellar`)
    const sampleRows = [
        { id: 157336, type: 'movie', title: 'Interstellar', original_title: 'Interstellar', popularity: 120 },
        { id: 27205, type: 'movie', title: 'Inception', original_title: 'Inception', popularity: 110 },
        { id: 155, type: 'movie', title: 'The Dark Knight', original_title: 'The Dark Knight', popularity: 100 },
        { id: 680, type: 'movie', title: 'Pulp Fiction', original_title: 'Pulp Fiction', popularity: 90 },
        { id: 129, type: 'movie', title: 'Sen to Chihiro no kamikakushi', original_title: '千と千尋の神隠し', popularity: 85 },
        { id: 550, type: 'movie', title: 'Fight Club', original_title: 'Fight Club', popularity: 80 },
        { id: 13, type: 'movie', title: 'Forrest Gump', original_title: 'Forrest Gump', popularity: 75 },
        { id: 603, type: 'movie', title: 'The Matrix', original_title: 'The Matrix', popularity: 70 },
        { id: 496243, type: 'movie', title: 'Gisaengchung', original_title: '기생충', popularity: 65 },
        { id: 372058, type: 'movie', title: 'Kimi no na wa.', original_title: '君の名は。', popularity: 60 },
        { id: 497, type: 'movie', title: 'The Green Mile', original_title: 'The Green Mile', popularity: 55 },
        { id: 238, type: 'movie', title: 'The Godfather', original_title: 'The Godfather', popularity: 50 },
        { id: 122, type: 'movie', title: 'The Lord of the Rings: The Return of the King', original_title: 'The Lord of the Rings: The Return of the King', popularity: 45 },
        { id: 278, type: 'movie', title: 'The Shawshank Redemption', original_title: 'The Shawshank Redemption', popularity: 40 }
    ];

    const out = {};
    for (const phase of ['cold', 'warm']) {
        const items = sampleRows.map(r => mapTier2RowToMeta(r));
        httpSpans.length = 0;
        Object.assign(cacheMetrics, { gets: 0, hits: 0, misses: 0, sets: 0, getMs: 0, setMs: 0 });
        const bBefore = tmdbBudgetMod.getMetrics();
        activePhase = phase;
        const t0 = performance.now();
        await enrichTier2Items(items, { apiKey: tmdbApiKey });
        const totalMs = performance.now() - t0;
        activePhase = null;
        const bAfter = tmdbBudgetMod.getMetrics();

        let networkWallMs = 0;
        if (httpSpans.length > 0) {
            const sorted = [...httpSpans].sort((a, b) => a.t0 - b.t0);
            let s = sorted[0].t0;
            let e = sorted[0].t1;
            for (let i = 1; i < sorted.length; i++) {
                if (sorted[i].t0 <= e) e = Math.max(e, sorted[i].t1);
                else { networkWallMs += (e - s); s = sorted[i].t0; e = sorted[i].t1; }
            }
            networkWallMs += (e - s);
        }
        const networkSumMs = httpSpans.reduce((acc, x) => acc + (x.t1 - x.t0), 0);
        const enrichedCount = items.filter(it => Boolean(it.poster)).length;

        out[phase] = {
            targetCount: items.length,
            enrichedCount,
            budgetMs: ENRICH_BUDGET_MS,
            concurrency: ENRICH_CONCURRENCY,
            totalMs: Number(totalMs.toFixed(2)),
            networkWallMs: Number(networkWallMs.toFixed(2)),
            networkSumMs: Number(networkSumMs.toFixed(2)),
            cpuMs: Number(Math.max(0, totalMs - networkWallMs).toFixed(2)),
            httpCallsSpy: httpSpans.length,
            tmdbBudgetCallsDelta: bAfter.totalCalls - bBefore.totalCalls,
            tmdbBudgetByCategoryDelta: Object.fromEntries(
                Object.keys(bAfter.byCategory).map(k => [k, (bAfter.byCategory[k] || 0) - (bBefore.byCategory[k] || 0)])
            ),
            cacheHits: cacheMetrics.hits,
            cacheMisses: cacheMetrics.misses,
            cacheGetMs: Number(cacheMetrics.getMs.toFixed(2)),
            cacheSetMs: Number(cacheMetrics.setMs.toFixed(2))
        };
    }

    try {
        const redisClient = require(path.join(REPO_ROOT, 'src/cache/redisClient'));
        if (redisClient && typeof redisClient.disconnect === 'function') redisClient.disconnect();
    } catch (_) {}

    process.stdout.write(`__ENRICH_JSON__:${JSON.stringify(out)}\n`);
}

function runAllOrchestrator() {
    const results = [];
    for (const q of QUERIES) {
        console.error(`[Probe] Running fresh process for query="${q}"...`);
        const proc = spawnSync(
            process.execPath,
            [__filename, '--query', q],
            {
                cwd: REPO_ROOT,
                env: { ...process.env, DUCKDB_PATH: process.env.DUCKDB_PATH || SCRATCH_DB_PATH },
                encoding: 'utf8',
                timeout: 60000
            }
        );
        if (proc.error) throw new Error(`Query "${q}" spawn error: ${proc.error.message}`);
        if (proc.status !== 0) {
            console.error(proc.stdout);
            console.error(proc.stderr);
            throw new Error(`Query "${q}" exited with code ${proc.status}`);
        }
        const line = (proc.stdout || '').split(/\r?\n/).find(l => l.startsWith('__RESULT_JSON__:'));
        if (!line) throw new Error(`Missing __RESULT_JSON__ for query "${q}"`);
        results.push(JSON.parse(line.slice('__RESULT_JSON__:'.length)));
    }

    console.error(`[Probe] Running fresh process for isolated enrichTier2Items benchmark...`);
    const enrichProc = spawnSync(
        process.execPath,
        [__filename, '--bench-enrich'],
        {
            cwd: REPO_ROOT,
            env: { ...process.env, DUCKDB_PATH: process.env.DUCKDB_PATH || SCRATCH_DB_PATH },
            encoding: 'utf8',
            timeout: 60000
        }
    );
    if (enrichProc.error) throw new Error(`Enrich bench spawn error: ${enrichProc.error.message}`);
    if (enrichProc.status !== 0) {
        console.error(enrichProc.stdout);
        console.error(enrichProc.stderr);
        throw new Error(`Enrich bench exited with code ${enrichProc.status}`);
    }
    const enrichLine = (enrichProc.stdout || '').split(/\r?\n/).find(l => l.startsWith('__ENRICH_JSON__:'));
    if (!enrichLine) throw new Error(`Missing __ENRICH_JSON__`);
    const enrichBench = JSON.parse(enrichLine.slice('__ENRICH_JSON__:'.length));

    const outPath = path.join(__dirname, 'raw-results.json');
    fs.writeFileSync(outPath, JSON.stringify({ queries: results, enrichBench }, null, 2), 'utf8');
    console.log(`Saved raw results to ${outPath}`);
}

(async () => {
    const parsed = parseArgs(process.argv.slice(2));
    if (parsed.mode === 'single') {
        await runSingleQueryProcess(parsed.singleQuery);
        process.exit(0);
    } else if (parsed.mode === 'bench-enrich') {
        await runEnrichBenchProcess();
        process.exit(0);
    } else {
        runAllOrchestrator();
    }
})().catch((err) => {
    console.error(err);
    process.exit(1);
});
