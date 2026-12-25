/**
 * src/stremio/meta.js
 *
 * Modulo Meta di YACA (Ticket 41 - Fetta 2).
 * Confine di dominio per il serving dei metadati Stremio:
 * dettagli del titolo, arricchimento Kitsu/anime, allineamento id episodi verso IMDb,
 * doppiaggio ITA per le schede poster e cache del metadato finale.
 *
 * Il servire non conosce né DuckDB né il vecchio motore:
 * passa attraverso la porta del modulo indice (indice.resolveTmdbToImdb).
 */

const { getTmdbMetaDetails, fetchTmdbEpisodes, createTmdbClient, resolveImdbId } = require('../clients/tmdb');
const { translateImdbToTmdb } = require('../clients');
const cache = require('../cache');
const {
    animeMappingStore,
    animeAiringState,
    normalizeAnimeMarker,
    extractAnimeTmdbId
} = require('../anime');
const { schedulePromotion } = require('../indice');
const indice = require('../indice');
const itaAnnotations = require('../catalog/itaAnnotations');

/** TTL breve per schede serie senza episodi (evita di congelare guasti transitori per 6 h). */
const TTL_SCHEDA_SENZA_EPISODI_MS = 60 * 1000;

// --- Monitoraggio e Statistiche Kitsu Mapping (bounded in RAM) ---
const MAX_TRACKED_KEYS = 200; // Tetto massimo chiavi in memoria per il container (1536MB)
const LOG_INTERVAL_MISSES = 50; // Soglia log aggregato: ogni 50 miss
const LOG_INTERVAL_COLLISIONS = 10; // Soglia log aggregato: ogni 10 collisioni
const LOG_INTERVAL_MS = 10 * 60 * 1000; // Frequenza temporale massima per log: 10 minuti

const kitsuStats = {
    totalMisses: 0,
    totalCollisions: 0,
    misses: new Map(), // key: `${tmdbId}:${season}` -> count
    collisions: new Map() // key: targetId (`kitsu:${kitsuId}:${kitsuEpisode}`) -> count
};

let lastLoggedMisses = 0;
let lastLoggedCollisions = 0;
let lastLogTime = Date.now();

/**
 * Incrementa il contatore in una Map con tetto massimo (MAX_TRACKED_KEYS).
 */
function incrementBoundedMap(map, key) {
    if (map.has(key)) {
        map.set(key, map.get(key) + 1);
        return;
    }

    if (map.size < MAX_TRACKED_KEYS) {
        map.set(key, 1);
        return;
    }

    let minKey = null;
    let minVal = Infinity;
    for (const [k, v] of map) {
        if (v < minVal) {
            minVal = v;
            minKey = k;
            if (minVal <= 1) break;
        }
    }

    if (minVal <= 1 && minKey !== null) {
        map.delete(minKey);
        map.set(key, 1);
    }
}

function getTopEntries(map, limit = 5) {
    if (map.size === 0) return '';
    return Array.from(map.entries())
        .sort((a, b) => b[1] - a[1])
        .slice(0, limit)
        .map(([k, v]) => `${k} (${v})`)
        .join(', ');
}

function checkAndLogAggregatedStats() {
    try {
        const missDiff = kitsuStats.totalMisses - lastLoggedMisses;
        const collDiff = kitsuStats.totalCollisions - lastLoggedCollisions;
        const now = Date.now();
        const timeDiff = now - lastLogTime;

        const shouldLog =
            missDiff >= LOG_INTERVAL_MISSES ||
            collDiff >= LOG_INTERVAL_COLLISIONS ||
            ((missDiff > 0 || collDiff > 0) && timeDiff >= LOG_INTERVAL_MS);

        if (shouldLog) {
            lastLoggedMisses = kitsuStats.totalMisses;
            lastLoggedCollisions = kitsuStats.totalCollisions;
            lastLogTime = now;

            const topMisses = getTopEntries(kitsuStats.misses, 5);
            const topCollisions = getTopEntries(kitsuStats.collisions, 5);

            console.warn(
                `[KitsuMapping Stats] Misses: ${kitsuStats.totalMisses} (top: ${topMisses || 'nessuno'}), ` +
                `Collisioni: ${kitsuStats.totalCollisions} (top: ${topCollisions || 'nessuna'})`
            );
        }
    } catch (_e) {
        // Nessun errore nei log deve propagarsi o interrompere la richiesta
    }
}

function recordMiss(tmdbId, season) {
    if (tmdbId === null || tmdbId === undefined) return;
    const cleanSeason = season !== undefined && season !== null ? season : 1;
    const key = `${tmdbId}:${cleanSeason}`;

    kitsuStats.totalMisses++;
    incrementBoundedMap(kitsuStats.misses, key);
    checkAndLogAggregatedStats();
}

function recordCollision(targetId) {
    if (!targetId) return;
    const key = String(targetId);

    kitsuStats.totalCollisions++;
    incrementBoundedMap(kitsuStats.collisions, key);
    checkAndLogAggregatedStats();
}

async function applyKitsuMappingToMeta(meta, tmdbId) {
    if (!meta) return;

    const isAnime = normalizeAnimeMarker(meta);
    if (!isAnime) return;

    if (meta.type === 'movie') {
        const kitsuId = animeMappingStore.resolveKitsuMovie(tmdbId);
        if (kitsuId) {
            meta.behaviorHints = meta.behaviorHints || {};
            meta.behaviorHints.defaultVideoId = `kitsu:${kitsuId}`;
        } else if (meta._isAnime) {
            console.log(`[Mapping Fallback] Film Anime TMDB ${tmdbId} non ha Kitsu ID. Usa ID TMDB nativo.`);
        }
        return;
    }

    if (meta.type === 'series' && Array.isArray(meta.videos)) {
        let fallbackCount = 0;
        const usedKitsuIds = new Set();

        for (const video of meta.videos) {
            const mapped = animeMappingStore.resolveKitsu(tmdbId, video.season, video.episode);
            
            if (mapped && mapped.success) {
                const targetId = `kitsu:${mapped.kitsuId}:${mapped.kitsuEpisode}`;
                if (usedKitsuIds.has(targetId)) {
                    fallbackCount++;
                    recordCollision(targetId);
                } else {
                    usedKitsuIds.add(targetId);
                    video.id = targetId;
                }
            } else if (isAnime) {
                fallbackCount++;
                recordMiss(tmdbId, video.season);
            }
        }
        if (fallbackCount > 0) {
             console.log(`[Mapping Fallback] Serie Anime TMDB ${tmdbId} ha ${fallbackCount} episodi non mappati (mantenuto ID nativo).`);
        }
    }
}

/**
 * Gli id degli episodi vanno in forma IMDb (`tt…:S:E`), se l'id IMDb è noto.
 */
function alignVideoIdsToRequestedForm(meta, requestedId, imdbIdPerEpisodi) {
    if (!meta) return meta;
    if (!Array.isArray(meta.videos) || meta.videos.length === 0) return meta;
    if (normalizeAnimeMarker(meta)) return meta;

    const prefisso =
        typeof imdbIdPerEpisodi === 'string' && imdbIdPerEpisodi.startsWith('tt')
            ? imdbIdPerEpisodi
            : typeof requestedId === 'string' && requestedId.startsWith('tt')
                ? requestedId
                : null;

    if (!prefisso) return meta;

    let rewritten = false;
    const videos = meta.videos.map((video) => {
        if (!video || typeof video.id !== 'string') return video;

        const parts = video.id.split(':');
        if (parts.length < 3 || video.id.startsWith('kitsu:')) return video;

        const season = video.season !== undefined && video.season !== null ? video.season : parts[parts.length - 2];
        const episode = video.episode !== undefined && video.episode !== null ? video.episode : parts[parts.length - 1];

        const alignedId = `${prefisso}:${season}:${episode}`;
        if (alignedId === video.id) return video;

        rewritten = true;
        return { ...video, id: alignedId };
    });

    if (!rewritten) return meta;
    return { ...meta, videos };
}

/**
 * Id IMDb del titolo per gli id degli episodi, prima dal dump e poi dalla cache dedicata.
 */
async function resolveImdbIdPerEpisodi(meta, { requestedId, tmdbId, type, apiKey }) {
    if (!meta || !Array.isArray(meta.videos) || meta.videos.length === 0) return null;
    if (normalizeAnimeMarker({ ...meta })) return null;
    if (typeof requestedId === 'string' && requestedId.startsWith('tt')) return null;
    if (!tmdbId) return null;

    // 1) Il dump: nessuna rete quando il titolo è in Tier 1.
    const dalDump = await resolveImdbIdFromDump(tmdbId, type);
    if (dalDump) return dalDump;

    // 2) Coda lunga (Tier 2): cache dedicata, e rete solo se proprio non c'è.
    try {
        const imdbId = await resolveImdbId(String(tmdbId), type === 'movie' ? 'movie' : 'tv', apiKey);
        return typeof imdbId === 'string' && imdbId.startsWith('tt') ? imdbId : null;
    } catch (_e) {
        return null;
    }
}

/**
 * Id IMDb di un titolo letto dal dump (Tier 1 via modulo indice).
 * Non conosce DuckDB direttamente: interroga la porta pubblica del modulo indice.
 */
async function resolveImdbIdFromDump(tmdbId, type) {
    try {
        if (!indice || typeof indice.resolveTmdbToImdb !== 'function') return null;
        const mapping = await indice.resolveTmdbToImdb([String(tmdbId)], type === 'movie' ? 'movie' : 'tv');
        if (!mapping || typeof mapping !== 'object') return null;
        const imdbId = mapping[String(tmdbId)] ?? mapping[String(Number(tmdbId))];
        return typeof imdbId === 'string' && imdbId.startsWith('tt') ? imdbId : null;
    } catch (_e) {
        return null;
    }
}

/**
 * La lista episodi che vede Stremio: nessun episodio imposto, gli speciali in fondo.
 */
function preparaListaEpisodi(meta, { type, isAnime }) {
    if (!meta || type !== 'series' || isAnime) return meta;

    let risposta = meta;

    if (risposta.behaviorHints && risposta.behaviorHints.defaultVideoId !== undefined) {
        const behaviorHints = { ...risposta.behaviorHints };
        delete behaviorHints.defaultVideoId;
        risposta = { ...risposta, behaviorHints };
    }

    const videos = risposta.videos;
    if (!Array.isArray(videos) || videos.length < 2) return risposta;

    const normali = [];
    const speciali = [];
    for (const video of videos) {
        const season = video && video.season !== undefined && video.season !== null ? Number(video.season) : null;
        (season === 0 ? speciali : normali).push(video);
    }

    if (speciali.length === 0 || normali.length === 0) return risposta;

    return { ...risposta, videos: [...normali, ...speciali] };
}

/**
 * Costruisce la scheda da restituire a partire dall'ingresso di cache, senza mutarlo.
 */
function buildResponseMeta(cachedMeta, { requestedId, originalId, type, imdbIdPerEpisodi }) {
    const risposta = { ...cachedMeta };
    if (Object.prototype.hasOwnProperty.call(risposta, '_stale')) {
        delete risposta._stale;
    }

    if (cachedMeta.behaviorHints && typeof cachedMeta.behaviorHints === 'object') {
        risposta.behaviorHints = { ...cachedMeta.behaviorHints };
    }

    normalizeAnimeMarker(risposta);

    if (requestedId.startsWith('tmdb:') && risposta.id && risposta.id.startsWith('tt')) {
        if (risposta.behaviorHints && type === 'movie') {
            risposta.behaviorHints.defaultVideoId = risposta.id;
        }
    } else if (!requestedId.startsWith('tmdb:')) {
        risposta.id = requestedId;
    }

    risposta.id = originalId;

    const allineata = alignVideoIdsToRequestedForm(risposta, requestedId, imdbIdPerEpisodi);

    return preparaListaEpisodi(allineata, { type, isAnime: risposta._isAnime === true });
}

/**
 * "Questo titolo è doppiato", per il solo file del poster in cache.
 */
async function isMetaDubbed(meta, type) {
    try {
        const tmdbId = extractAnimeTmdbId(meta);
        if (!tmdbId) return false;
        const snapshot = await itaAnnotations.getSnapshot();
        const tipo = type === 'movie' ? 'movie' : 'tv';
        if (itaAnnotations.getStatus(snapshot, tipo, tmdbId) !== false) {
            return itaAnnotations.isDubbed(snapshot, tipo, tmdbId);
        }
        const doc = await findAiringDocByTmdbId(tmdbId);
        return itaAnnotations.isDubbed(snapshot, tipo, tmdbId, {
            allowTypeFallback: animeAiringState.isDubbedFilmDocForCard(doc, tmdbId, animeMappingStore)
        });
    } catch (_e) {
        return false;
    }
}

/** Documento `anime_airing_state` di un id TMDB, o `null` (mai un'eccezione). */
async function findAiringDocByTmdbId(tmdbId) {
    try {
        const state = await animeAiringState.getSnapshot();
        if (!state || !state.byTmdbId) return null;
        return state.byTmdbId.get(String(tmdbId)) || null;
    } catch (_e) {
        return null;
    }
}

/**
 * Id TMDB nudo in stringa (`'46296'`) o `null`: le URL TMDB richiedono l'id numerico
 * senza prefisso e `getTmdbMetaDetails` si aspetta una stringa.
 */
function normalizzaTmdbId(tmdbId) {
    if (tmdbId === null || tmdbId === undefined) return null;
    const nudo = String(tmdbId).trim().replace(/^tmdb:/i, '').trim();
    return /^\d+$/.test(nudo) ? nudo : null;
}

/** Vero se la scheda porta una griglia episodi utilizzabile. */
function haEpisodi(meta) {
    return Boolean(meta) && Array.isArray(meta.videos) && meta.videos.length > 0;
}

async function resolveAnimeEpisodes(metaObj, tmdbId, tmdbApiKey) {
    if (metaObj._numberOfSeasons && !haEpisodi(metaObj)) {
        const source = metaObj._isAnime ? 'Anime' : 'TMDB';
        console.log(`[${source}] Carico episodi TMDB per ${tmdbId}`);
        const tmdbClient = createTmdbClient(tmdbApiKey);
        metaObj.videos = await fetchTmdbEpisodes(
            tmdbClient,
            tmdbId,
            metaObj._numberOfSeasons,
            metaObj.id.startsWith('tt') ? metaObj.id : null,
            metaObj._originalLanguage || null
        );
    }
}

/**
 * Popola gli episodi di una serie servita dall'indice locale.
 *
 * @returns {Promise<string|null>} `motivo` dichiarato se la scheda resta senza episodi, altrimenti `null`.
 */
async function arricchisciEpisodiSerie(meta, tmdbId, tmdbApiKey) {
    let motivo = null;

    if (!haEpisodi(meta)) {
        try {
            const daTmdb = await getTmdbMetaDetails(tmdbApiKey, tmdbId, 'series', {});
            if (haEpisodi(daTmdb)) {
                meta.videos = daTmdb.videos;
            } else {
                // Il client TMDB non scarica gli episodi degli anime (li mappa Kitsu) e degrada in silenzio su budget esaurito.
                motivo = normalizeAnimeMarker(meta) ? 'anime_episodi_da_kitsu' : 'tmdb_senza_episodi';
            }
        } catch (err) {
            motivo = `tmdb_errore: ${err.message}`;
        }
    }

    if (!haEpisodi(meta)) {
        // Senza _numberOfSeasons non c'e' niente da chiedere a TMDB.
        if (!meta._numberOfSeasons) {
            motivo = motivo || 'indice_senza_stagioni';
        } else {
            await resolveAnimeEpisodes(meta, tmdbId, tmdbApiKey);
        }
    }

    if (haEpisodi(meta)) return null;
    return motivo || (normalizeAnimeMarker(meta) ? 'anime_mappatura_kitsu_vuota' : 'episodi_non_recuperati');
}

/**
 * Gestisce la richiesta di metadati dettagliati quando l'utente clicca su un titolo
 */
async function metaHandler(args, userConfig) {
    let fallbackMeta = undefined;
    try {
        const { type, id: originalId } = args;
        const id = typeof originalId === 'string' ? originalId.replace('_ita_offset', '') : originalId;

        if (!userConfig) throw new Error("Configurazione utente mancante");

        const { chiaveEffettiva } = require('../configurazione');
        const tmdbApiKey = chiaveEffettiva({ account: userConfig, servizio: 'tmdb' });
        if (!tmdbApiKey) throw new Error("TMDB API key mancante");
        let meta = null;
        let tmdbId = null;
        let motivoSchedaInCache = null;

        // Fetch metadata via TMDB
        if (typeof id === 'string' && (id.startsWith('tmdb:') || id.startsWith('tt') || id.startsWith('kitsu:'))) {
            if (id.startsWith('tmdb:')) {
                const typedMatch = id.match(/^tmdb:(?:(movie|tv|series):)?(\d+)$/i);
                if (typedMatch) {
                    const idMedium = typedMatch[1] ? typedMatch[1].toLowerCase() : null;
                    if (idMedium && ((type === 'movie' && idMedium !== 'movie') || (type === 'series' && idMedium === 'movie'))) {
                        console.warn(`[Meta] motivo=tipo_id_incompatibile id=${originalId} type=${type}`);
                        return { meta: null };
                    }
                    tmdbId = typedMatch[2];
                } else {
                    tmdbId = id.replace('tmdb:', '');
                }
            } else if (id.startsWith('tt')) {
                const tmdbIdResult = await translateImdbToTmdb(id, tmdbApiKey);
                tmdbId = tmdbIdResult?.id;
            } else if (id.startsWith('kitsu:')) {
                const kitsuId = id.split(':')[1];
                tmdbId = animeMappingStore.resolveTmdbFromKitsu(kitsuId);
            }

            // Da qui in poi l'id e' sempre nudo: chiave di cache, URL TMDB ed episodi.
            tmdbId = normalizzaTmdbId(tmdbId);

            if (tmdbId) {
                const metaDesc = {
                    // Namespace dedicato nella cache schede (bump v3: meta Tier 1 con genres, runtime, trailers).
                    nome: 'meta_v3',
                    dipendenze: {
                        varia: { id: tmdbId, type }
                    },
                    ttl: type === 'movie' ? (14 * 24 * 60 * 60 * 1000) : (6 * 60 * 60 * 1000)
                };

                const cached = await cache.leggi(metaDesc, null, { includeStale: true });
                let cacheStatus = cached.status;
                const cachedMeta = cached.value;
                fallbackMeta = cached.staleValue;

                // Una scheda serie in cache senza episodi vale come miss (self-healing).
                if (type === 'series' && cacheStatus === 'fresh' && !haEpisodi(cachedMeta)) {
                    console.warn(
                        `[Meta] scheda serie in cache senza episodi: la ricostruisco ` +
                        `(id=${originalId} tmdb=${tmdbId}) motivo=cache_senza_episodi`
                    );
                    if (fallbackMeta === undefined) {
                        fallbackMeta = cachedMeta;
                    }
                    cacheStatus = 'miss';
                }

                if (cacheStatus === 'fresh') {
                    meta = cachedMeta;
                } else {
                    try {
                        meta = await indice.getMetaDetails(tmdbId, type);

                        if (!meta) {
                            meta = await getTmdbMetaDetails(tmdbApiKey, tmdbId, type, {});

                            if (meta) {
                                try {
                                    schedulePromotion({ tmdbId, type, apiKey: tmdbApiKey });
                                } catch (_e) { /* promozione mai sul percorso di risposta */ }
                            }
                        }

                        if (meta) {
                            if (type === 'series') {
                                motivoSchedaInCache = await arricchisciEpisodiSerie(meta, tmdbId, tmdbApiKey);
                            }

                            await applyKitsuMappingToMeta(meta, tmdbId);

                            if (type === 'series' && !haEpisodi(meta)) {
                                console.warn(
                                    `[Meta] serie senza episodi: id=${originalId} tmdb=${tmdbId} ` +
                                    `motivo=${motivoSchedaInCache || 'non_dichiarato'} ` +
                                    `chiave=${tmdbApiKey ? 'si' : 'NO'} stagioni=${meta._numberOfSeasons ?? 'assenti'} ` +
                                    `anime=${normalizeAnimeMarker(meta) ? 'si' : 'no'}`
                                );
                            }

                            delete meta._keywordNames;
                            delete meta._numberOfSeasons;
                            delete meta._originalLanguage;

                            const senzaEpisodi = type === 'series' && !haEpisodi(meta);
                            await cache.scrivi(metaDesc, meta, senzaEpisodi ? { ttl: TTL_SCHEDA_SENZA_EPISODI_MS } : {});
                        } else if (fallbackMeta !== undefined) {
                            console.warn(`[Meta] uso copia stale per id=${originalId} tmdb=${tmdbId} type=${type} (motivo=meta_non_trovato)`);
                            meta = fallbackMeta;
                        } else {
                            console.warn(`[Meta] motivo=meta_non_trovato id=${originalId} tmdb=${tmdbId} type=${type}`);
                        }
                    } catch (fetchErr) {
                        if (fallbackMeta !== undefined) {
                            console.warn(`[Meta] errore fetch, uso copia stale per id=${originalId} tmdb=${tmdbId} type=${type}: ${fetchErr.message}`);
                            meta = fallbackMeta;
                        } else {
                            throw fetchErr;
                        }
                    }
                }
            } else {
                console.warn(`[Meta] motivo=tmdb_id_non_valido id=${originalId} type=${type}`);
            }
        } else {
            console.warn(`[Meta] motivo=prefisso_id_non_riconosciuto id=${originalId} type=${type}`);
        }

        if (meta) {
            const imdbIdPerEpisodi = await resolveImdbIdPerEpisodi(meta, {
                requestedId: id,
                tmdbId,
                type,
                apiKey: tmdbApiKey
            });
            return { meta: buildResponseMeta(meta, { requestedId: id, originalId, type, imdbIdPerEpisodi }) };
        }

        return { meta: null };

    } catch (err) {
        console.error("Errore Meta Handler:", err.message);
        if (fallbackMeta !== undefined) {
            try {
                const { type, id: originalId } = args;
                const id = typeof originalId === 'string' ? originalId.replace('_ita_offset', '') : originalId;
                return { meta: buildResponseMeta(fallbackMeta, { requestedId: id, originalId, type, imdbIdPerEpisodi: null }) };
            } catch (_e) {
                return { meta: null };
            }
        }
        return { meta: null };
    }
}

/**
 * Allinea l'ID delle card film a IMDb se disponibile.
 */
function allineaIdFilm(risposta) {
    if (!risposta || !Array.isArray(risposta.metas)) return risposta;
    for (const meta of risposta.metas) {
        if (!meta || meta.type !== 'movie' || !meta._imdbId) continue;
        const id = String(meta.id || '');
        if (id.startsWith('tt')) continue;
        const suffisso = id.endsWith('_ita_offset') ? '_ita_offset' : '';
        meta.id = `${meta._imdbId}${suffisso}`;
        if (meta.behaviorHints && meta.behaviorHints.defaultVideoId) {
            meta.behaviorHints.defaultVideoId = meta.id;
        }
    }
    return risposta;
}

module.exports = {
    metaHandler,
    isMetaDubbed,
    applyKitsuMappingToMeta,
    buildResponseMeta,
    resolveImdbIdPerEpisodi,
    allineaIdFilm
};
