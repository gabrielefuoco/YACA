/**
 * src/indice/duckDbProvider.js
 * 
 * Accesso e trasformazione dati DuckDB posseduto dall'Indice (Ticket 41 - Punto 2).
 * L'indice possiede DuckDB (map §16); catalog e meta dipendono dall'indice, mai il contrario.
 */

const { F, S } = require('./filters');
const { animeMappingStore, normalizeAnimeMarker } = require('../anime');
const {
    extractYear,
    computeSeriesReleaseInfo,
    computeHasScheduledVideos,
    computeMetaReleased,
    buildMetaLinks,
    deriveTrailerStreams
} = require('../infra/metaFields');
// Vocabolario del catalogo, letto pigramente (ciclo indice <-> catalog: vedi decisione 29).
const kidsVocab = () => require('../catalog/kidsModeFilters');

// Vocabolario di ordinamento del catalogo, letto pigramente (stesso motivo).
const sorting = () => require('../catalog/catalogSorting');

function buildPresetFromFilters(q, type = 'movie', options = {}) {
    const where = [];
    if (options?.kidsMode) q = kidsVocab().applyKidsMode(q || {});
    if (!q) return { type, where, orderBy: S.POPULAR };

    const isTv = type === 'tv' || type === 'series';

    if (q._search || q.text_search) {
        where.push({ _fts: q._search || q.text_search });
    }

    // Id già risolti (la ricerca testuale che ha riparato un titolo scritto male): è un filtro
    // esatto, non una ricerca.
    if (Array.isArray(q.ids) && q.ids.length > 0) {
        where.push(F.ids(...q.ids));
    }
    
    if (q.similar_to) {
        where.push({ _similar: true, tmdbId: q.similar_to });
    }

    // Ticket 13: usa F.animeOf(tipo) per selezionare la partizione corretta (film vs serie)
    const animeTipo = isTv ? 'tv' : 'movie';
    if (q.isAnime || options?.isAnime) {
        where.push(F.animeOf(animeTipo));
    } else if (q.notAnime || options?.notAnime) {
        where.push(`NOT (${F.animeOf(animeTipo)})`);
    }

    if (q.onlyIta || q.isDubbed || options?.onlyIta) {
        const strictIta = q.strictIta === true || options?.strictIta === true;
        where.push(F.onlyIta(strictIta));
    }

    if (q.permissive_recent && q['vote_count.gte']) {
        const standardFloor = q['vote_count.gte'];
        const recentFloor = typeof q.recent_vote_floor === 'number' ? q.recent_vote_floor : 0;
        let recentDate = q.recent_since;
        if (!recentDate) {
            const d = new Date();
            if (isTv) {
                d.setMonth(d.getMonth() - 6);
            } else {
                d.setMonth(d.getMonth() - 2);
            }
            recentDate = d.toISOString().split('T')[0];
        }
        where.push(F.permissiveFloor(standardFloor, recentDate, recentFloor, isTv));
    } else if (q['vote_count.gte']) {
        where.push(F.minVotes(q['vote_count.gte']));
    }
    // `!== undefined`: con il controllo truthy, uno `0` spariva e il filtro cadeva nel vuoto.
    // `voto 0-0` e `durata 0-0` diventavano `where: []`, cioe' «tutto il catalogo».
    const c0 = (v) => v !== undefined && v !== null && v !== '';
    if (q['vote_count.lte']) where.push(F.maxVotes(q['vote_count.lte']));
    if (c0(q['vote_average.gte'])) where.push(F.minScore(q['vote_average.gte']));
    if (c0(q['vote_average.lte'])) where.push(F.maxScore(q['vote_average.lte']));
    if (q['popularity.lte']) where.push(F.maxPopularity(q['popularity.lte']));
    // Solo film: `revenue` non esiste nella tabella `tv`.
    if (!isTv && c0(q['revenue.gte'])) where.push(F.minRevenue(q['revenue.gte']));
    if (c0(q['with_runtime.gte'])) where.push(F.minRuntime(q['with_runtime.gte']));
    if (c0(q['with_runtime.lte'])) where.push(F.maxRuntime(q['with_runtime.lte']));
    if (q.with_status) where.push(F.status(q.with_status));
    if (q['number_of_seasons.lte'] !== undefined) where.push(F.maxSeasons(q['number_of_seasons.lte']));
    if (q['number_of_episodes.lte'] !== undefined) where.push(F.maxEpisodes(q['number_of_episodes.lte']));
    
    if (q.with_original_language) {
        const langs = q.with_original_language.split('|');
        if (langs.length === 1) where.push(F.lang(langs[0]));
        else where.push(F.any(...langs.map(l => F.lang(l))));
    }

    if (q.without_original_language) {
        const notLangs = q.without_original_language.split('|');
        where.push(F.notLang(...notLangs));
    }

    if (q.with_origin_country) {
        const countries = String(q.with_origin_country)
            .split('|')
            .map(code => code.trim())
            .filter(Boolean);
        where.push(
            countries.length === 0 ? '1=0'
                : countries.length === 1 ? F.country(countries[0])
                    : F.any(...countries.map(code => F.country(code)))
        );
    }

    if (q.without_origin_country) {
        const notCountries = String(q.without_origin_country)
            .split('|')
            .map(code => code.trim())
            .filter(Boolean);
        if (notCountries.length > 0) where.push(F.notCountry(...notCountries));
    }

    if (q.with_genres) {
        const str = String(q.with_genres);
        if (str.includes('|')) {
            where.push(F.genre(...str.split('|').map(Number)));
        } else if (str.includes(',')) {
            where.push(F.allGenres(...str.split(',').map(Number)));
        } else {
            where.push(F.genre(Number(str)));
        }
    }

    if (q.without_genres) {
        where.push(F.notGenre(...String(q.without_genres).split(/[,|]/).map(Number)));
    }

    if (q.with_keywords) {
        // `a,b` = AND; `a|b` = OR. I gruppi separati da virgola possono
        // contenere alternative OR: `a,b|c` = a AND (b OR c).
        const keywordGroups = String(q.with_keywords)
            .split(',')
            .map(group => group.split('|').map(Number))
            .filter(ids => ids.length > 0 && ids.every(Number.isFinite));
        where.push(keywordGroups.length > 0
            ? keywordGroups.map(ids => F.keyword(...ids)).join(' AND ')
            : '1=0');
    }

    if (q.without_keywords) {
        where.push(F.notKeyword(...String(q.without_keywords).split(/[,|]/).map(Number)));
    }

    // Nota architetturale: la tabella 'tv' del parquet TMDB include 'cast' e le colonne
    // watch_providers_it/us, ma NON include 'directors' e 'writers' (in TMDB le serie TV usano 'created_by').
    // Pertanto, F.crew DEVE rimanere guardato da !isTv per evitare errori Binder SQL in DuckDB
    // ("Referenced column directors not found in FROM clause").
    if (!isTv) {
        if (q.with_crew) where.push(F.crew(...String(q.with_crew).split(/[,|]/).map(Number)));
    }
    // `regista` sulle serie: TMDB non ha i registi, ha i creatori (`created_by`).
    if (isTv && q.with_created_by) {
        where.push(F.creator(...String(q.with_created_by).split(/[,|]/).map(Number)));
    }
    if (q.with_cast) where.push(F.actor(...String(q.with_cast).split('|').map(Number)));
    if (q.with_watch_providers) {
        // Più provider = OR (regola della sintassi: valori dello stesso operatore sono alternative).
        // `F.provider` conosce un id solo, quindi la lista si spezza qui.
        const providerIds = String(q.with_watch_providers).split(/[,|]/).map(s => s.trim()).filter(Boolean);
        where.push(
            providerIds.length <= 1
                ? F.provider(providerIds[0], q.watch_region)
                : F.any(...providerIds.map(id => F.provider(id, q.watch_region)))
        );
    }
    if (q.with_companies) where.push(F.company(...String(q.with_companies).split('|').map(Number)));
    if (q.without_companies) where.push(F.notCompany(...String(q.without_companies).split('|').map(Number)));
    if (q.with_collections) where.push(F.collections(...String(q.with_collections).split('|').map(Number)));
    if (q.with_networks) where.push(F.network(...String(q.with_networks).split('|').map(Number)));

    const dateCol = isTv ? '"first_air_date"' : '"release_date"';
    const dateGte = q['primary_release_date.gte'] || q['first_air_date.gte'] || q['air_date.gte'];
    const dateLte = q['primary_release_date.lte'] || q['first_air_date.lte'] || q['air_date.lte'];
    if (dateGte) where.push(`${dateCol} >= '${dateGte}'`);
    if (dateLte) where.push(`${dateCol} <= '${dateLte}'`);

    if (q.primary_release_year) {
        if (isTv) {
            where.push(F.airedInYear(q.primary_release_year));
        } else {
            where.push(F.releasedInYear(q.primary_release_year));
        }
    }

    if (Array.isArray(q.tmdbIds)) {
        const validIds = q.tmdbIds.map(Number).filter(n => Number.isFinite(n) && n > 0);
        if (validIds.length > 0) {
            where.push(`"id" IN (${validIds.join(',')})`);
        } else {
            where.push('1=0');
        }
    }

    if (q.without_tmdbIds) {
        const validIds = String(q.without_tmdbIds)
            .split(/[,|]/)
            .map(Number)
            .filter(n => Number.isSafeInteger(n) && n > 0);
        where.push(validIds.length > 0 ? `"id" NOT IN (${validIds.join(',')})` : '1=1');
    }

    if (q.with_id || q.params?.with_id) {
        const singleId = Number(String(q.with_id || q.params.with_id).replace(/^tmdb:/i, ''));
        if (Number.isFinite(singleId) && singleId > 0) {
            where.push(`"id" = ${singleId}`);
        }
    }

    if (Array.isArray(q.items)) {
        const validItemIds = q.items
            .map(it => Number(String(typeof it === 'object' && it !== null ? (it.tmdbId || it.id) : it).replace(/^tmdb:/i, '')))
            .filter(n => Number.isFinite(n) && n > 0);
        if (validItemIds.length > 0) {
            where.push(`"id" IN (${validItemIds.join(',')})`);
        } else {
            where.push('1=0');
        }
    }

    if (q['certification.lte']) where.push(F.ratingMax(q['certification.lte']));

    const preset = {
        type,
        where,
        orderBy: sorting().mapSortBy(q.sort_by, type)
    };
    if (q.uniqueById) preset.uniqueById = true;
    return preset;
}

function sanitizeBigInt(val) {
    if (typeof val === 'bigint') return Number(val);
    return val;
}

const CJK_REGEX = /[\u3040-\u30ff\u4e00-\u9faf]/;

function parseJsonField(raw, fallback) {
    if (!raw) return fallback;
    if (typeof raw !== 'string') return raw;
    try {
        return JSON.parse(raw);
    } catch (_e) {
        return fallback;
    }
}

function defineLazyProp(target, key, compute) {
    Object.defineProperty(target, key, {
        enumerable: true,
        configurable: true,
        get() {
            const value = compute();
            Object.defineProperty(target, key, {
                value,
                enumerable: true,
                writable: true,
                configurable: true
            });
            return value;
        }
    });
}

function resolveDisplayTitle(item, isMovie = true) {
    const itTitle = isMovie ? (item.title || item.name) : (item.name || item.title);
    const enTitle = isMovie ? (item.title_en || item.name_en) : (item.name_en || item.title_en);
    const origTitle = isMovie ? (item.original_title || item.original_name) : (item.original_name || item.original_title);

    // 1. Titolo italiano (se presente e non è un fallback CJK giapponese)
    if (itTitle && !CJK_REGEX.test(itTitle)) {
        return itTitle;
    }

    // 2. Titolo inglese (se disponibile e non CJK)
    if (enTitle && !CJK_REGEX.test(enTitle)) {
        return enTitle;
    }

    // 3. Fallback sull'originale o sul titolo disponibile
    return itTitle || enTitle || origTitle || 'Unknown';
}

function mapDuckDbRowToMeta(item, isMovie = true) {
    let name = resolveDisplayTitle(item, isMovie);
    let poster = item.poster_path ? `https://image.tmdb.org/t/p/w500${item.poster_path}` : null;
    let background = item.backdrop_path ? `https://image.tmdb.org/t/p/original${item.backdrop_path}` : null;
    
    const parsedGenres = parseJsonField(item.genres, []);
    const parsedKeywords = parseJsonField(item.keywords, []);

    const voteCount = sanitizeBigInt(item.vote_count) || 0;
    const voteAverage = item.vote_average !== null && item.vote_average !== undefined ? Number(item.vote_average) : undefined;

    const rawTMDB = {
        id: sanitizeBigInt(item.id),
        title: name,
        original_title: item.original_title || item.original_name,
        title_en: item.title_en || null,
        name_en: item.name_en || null,
        overview: item.overview,
        poster_path: item.poster_path,
        backdrop_path: item.backdrop_path,
        vote_average: voteAverage,
        vote_count: voteCount,
        popularity: sanitizeBigInt(item.popularity) || 0,
        release_date: item.release_date,
        first_air_date: item.first_air_date,
        original_language: item.original_language,
        genres: parsedGenres,
        belongs_to_collection: item.collection_id ? { id: sanitizeBigInt(item.collection_id), name: item.collection_name } : null,
        collection_id: sanitizeBigInt(item.collection_id),
        keywords: { results: parsedKeywords, keywords: parsedKeywords }
    };

    defineLazyProp(rawTMDB, 'watch/providers', () => ({
        results: {
            IT: parseJsonField(item.watch_providers_it, null),
            US: parseJsonField(item.watch_providers_us, null)
        }
    }));
    defineLazyProp(rawTMDB, 'credits', () => {
        const parsedCast = parseJsonField(item.cast, []);
        const parsedCrew = [];
        const dirs = parseJsonField(item.directors, null);
        if (Array.isArray(dirs)) {
            parsedCrew.push(...dirs.map(d => ({ ...d, job: d.job || 'Director' })));
        }
        const wrs = parseJsonField(item.writers, null);
        if (Array.isArray(wrs)) {
            parsedCrew.push(...wrs.map(w => ({ ...w, job: w.job || 'Writer' })));
        }
        return { cast: parsedCast, crew: parsedCrew };
    });

    if (item.logo_path) {
        rawTMDB.images = { logos: [{ file_path: item.logo_path }] };
    }
    if (item.trailer_key) {
        rawTMDB.videos = { results: [{ key: item.trailer_key, type: 'Trailer', site: 'YouTube' }] };
    }
    if (item.content_rating) {
        rawTMDB.release_dates = { results: [{ iso_3166_1: 'IT', release_dates: [{ certification: item.content_rating }] }] };
    }

    const d = item.release_date || item.first_air_date || item.last_air_date || '';
    const dateStr = d instanceof Date ? d.toISOString() : String(d);
    const releaseInfo = isMovie
        ? (extractYear(item.release_date) || (dateStr ? dateStr.substring(0, 4) : null))
        : (computeSeriesReleaseInfo(item) || (dateStr ? dateStr.substring(0, 4) : null));
    const released = computeMetaReleased(item, isMovie);

    const meta = {
        id: `tmdb:${item.id}`,
        _tmdbId: sanitizeBigInt(item.id),
        // L'id IMDb del titolo, quando il parquet ce l'ha. Non sostituisce `id` qui: dentro il
        // codice l'id `tmdb:` serve a decine di ricerche (badge, poster in cache, mappa IMDb).
        // Serve a chi formatta la risposta, che è l'unico punto in cui l'id diventa quello che
        // vede Stremio — e per un film deve essere IMDb, o gli altri addon non rispondono.
        _imdbId: item.imdb_id || null,
        type: isMovie ? 'movie' : 'series',
        name,
        poster,
        posterShape: 'poster',
        background,
        description: item.overview || '',
        releaseInfo,
        ...(released ? { released } : {}),
        imdbRating: voteAverage ? voteAverage.toFixed(1) : undefined,
        popularity: sanitizeBigInt(item.popularity) || 0,
        genres: parsedGenres.map(g => g.name || g),
        genre_ids: parsedGenres.map(g => (g && typeof g === 'object' ? g.id : g)),
        vote_count: voteCount,
        keywords: parsedKeywords,
        rawTMDB
    };

    // Deep link Tier-1 calcolati in modo pigro: evita JSON.parse extra sulle card di catalogo
    // (`sanitizeCatalogMeta` legge `item.links` solo quando `isMetaDetail` è attivo).
    defineLazyProp(meta, 'links', () => {
        const cast = parseJsonField(item.cast, []);
        const directors = parseJsonField(item.directors, []);
        const writers = parseJsonField(item.writers, []);
        const createdBy = parseJsonField(item.created_by, []);
        const networks = parseJsonField(item.networks, []);
        return buildMetaLinks({
            genres: parsedGenres,
            cast,
            directors,
            writers,
            created_by: createdBy,
            keywords: parsedKeywords,
            networks,
            collection_name: item.collection_name,
            imdb_id: item.imdb_id
        }, isMovie);
    });

    // Ticket 13: inoltriamo il tipo ('movie' o 'tv') per isolare il namespace dello store anime
    normalizeAnimeMarker(meta, {
        mappingStore: animeMappingStore,
        tipo: isMovie ? 'movie' : 'tv'
    });
    return meta;
}

function applyKidsModeToPreset(preset, options = {}) {
    if (!options?.kidsMode) return preset;
    return {
        ...preset,
        where: [
            ...(preset.where || []),
            F.notGenre(...kidsVocab().ADULT_GENRE_IDS.split(',').map(Number)),
            F.notKeyword(...kidsVocab().ADULT_KEYWORD_IDS.split(',').map(Number))
        ]
    };
}

async function getDuckDbCatalogFromPreset(preset, skip = 0, limit = 100, options = {}) {
    try {
        const indice = require('./index');
        const safePreset = applyKidsModeToPreset(preset, options);
        const rows = await indice.getTitles(safePreset, { skip, limit });
        return rows.map(item => mapDuckDbRowToMeta(item, safePreset.type === 'movie'));
    } catch (e) {
        console.error('[duckDbProvider] Error in getDuckDbCatalogFromPreset:', e);
        return [];
    }
}

async function getDuckDbCatalogFromFilters(filters, type = 'movie', skip = 0, limit = 100, options = {}) {
    try {
        const indice = require('./index');
        const preset = buildPresetFromFilters(filters, type, options);
        const rows = await indice.getTitles(preset, { skip, limit });
        return rows.map(item => mapDuckDbRowToMeta(item, type === 'movie'));
    } catch (err) {
        console.error(`[duckDbProvider] Errore nella generazione del catalogo:`, err);
        return [];
    }
}

async function getDuckDbMetaDetails(tmdbId, type = 'movie') {
    try {
        const indice = require('./index');
        const item = await indice.getById(tmdbId, type);
        if (!item) return null;
        const isMovie = type === 'movie';
        let name = item.title || item.name || item.original_title || item.original_name || 'Unknown';
        let poster = item.poster_path ? `https://image.tmdb.org/t/p/w500${item.poster_path}` : null;
        let background = item.backdrop_path ? `https://image.tmdb.org/t/p/original${item.backdrop_path}` : null;

        let parsedGenres = [];
        let parsedProvidersIT = null;
        let parsedProvidersUS = null;
        let parsedCast = [];
        let parsedCrew = [];
        let parsedDirectors = [];
        let parsedWriters = [];
        let parsedKeywords = [];
        let parsedCreatedBy = [];
        let parsedNetworks = [];
        
        try { if (item.genres) parsedGenres = typeof item.genres === 'string' ? JSON.parse(item.genres) : item.genres; } catch(e){}
        try { if (item.watch_providers_it) parsedProvidersIT = typeof item.watch_providers_it === 'string' ? JSON.parse(item.watch_providers_it) : item.watch_providers_it; } catch(e){}
        try { if (item.watch_providers_us) parsedProvidersUS = typeof item.watch_providers_us === 'string' ? JSON.parse(item.watch_providers_us) : item.watch_providers_us; } catch(e){}
        try { if (item.cast) parsedCast = typeof item.cast === 'string' ? JSON.parse(item.cast) : item.cast; } catch(e){}
        try { 
            if (item.directors) {
                const dirs = typeof item.directors === 'string' ? JSON.parse(item.directors) : item.directors;
                parsedDirectors = Array.isArray(dirs) ? dirs : [];
                parsedCrew.push(...parsedDirectors.map(d => ({ ...d, job: d.job || 'Director' })));
            }
        } catch(e){}
        try { 
            if (item.writers) {
                const wrs = typeof item.writers === 'string' ? JSON.parse(item.writers) : item.writers;
                parsedWriters = Array.isArray(wrs) ? wrs : [];
                parsedCrew.push(...parsedWriters.map(w => ({ ...w, job: w.job || 'Writer' })));
            }
        } catch(e){}
        try { if (item.keywords) parsedKeywords = typeof item.keywords === 'string' ? JSON.parse(item.keywords) : item.keywords; } catch(e){}
        try { if (item.created_by) parsedCreatedBy = typeof item.created_by === 'string' ? JSON.parse(item.created_by) : item.created_by; } catch (_e) {}
        try { if (item.networks) parsedNetworks = typeof item.networks === 'string' ? JSON.parse(item.networks) : item.networks; } catch (_e) {}

        const voteCount = sanitizeBigInt(item.vote_count) || 0;
        const voteAverage = item.vote_average !== null && item.vote_average !== undefined ? Number(item.vote_average) : undefined;

        const rawTMDB = {
            id: sanitizeBigInt(item.id),
            title: item.title || item.name,
            original_title: item.original_title || item.original_name,
            overview: item.overview,
            poster_path: item.poster_path,
            backdrop_path: item.backdrop_path,
            vote_average: voteAverage,
            vote_count: voteCount,
            popularity: sanitizeBigInt(item.popularity) || 0,
            release_date: item.release_date,
            first_air_date: item.first_air_date,
            original_language: item.original_language,
            genres: parsedGenres,
            'watch/providers': { results: { IT: parsedProvidersIT, US: parsedProvidersUS } },
            credits: { cast: parsedCast, crew: parsedCrew },
            keywords: { results: parsedKeywords, keywords: parsedKeywords }
        };

        if (type === 'tv') {
            rawTMDB.keywords = { results: parsedKeywords }; // TMDB api difference (keywords vs results)
        }

        if (item.logo_path) rawTMDB.images = { logos: [{ file_path: item.logo_path }] };
        if (item.trailer_key) rawTMDB.videos = { results: [{ key: item.trailer_key, type: 'Trailer', site: 'YouTube' }] };
        if (item.content_rating) rawTMDB.release_dates = { results: [{ iso_3166_1: 'IT', release_dates: [{ certification: item.content_rating }] }] };

        const d = item.release_date || item.first_air_date || item.last_air_date || '';
        const dateStr = d instanceof Date ? d.toISOString() : String(d || '');
        const releaseInfo = isMovie
            ? dateStr.substring(0, 4)
            : (computeSeriesReleaseInfo(item) || dateStr.substring(0, 4));
        const released = computeMetaReleased(item, isMovie);

        const genres = parsedGenres
            .map(g => (g && typeof g === 'object' ? (g.name || g.id) : g))
            .filter(Boolean);
        // DuckDB restituisce le colonne numeriche come BigInt: normalizziamo prima del confronto.
        const runtimeMin = sanitizeBigInt(item.runtime);
        // Nel parquet `runtime` esiste anche per le serie (durata episodio, Q6).
        const runtime = runtimeMin > 0 ? `${runtimeMin}m` : undefined;
        const trailers = item.trailer_key
            ? [{ source: item.trailer_key, type: 'Trailer' }]
            : undefined;
        const trailerStreams = deriveTrailerStreams(trailers);
        const links = buildMetaLinks({
            genres: parsedGenres,
            cast: parsedCast,
            directors: parsedDirectors,
            writers: parsedWriters,
            created_by: parsedCreatedBy,
            keywords: parsedKeywords,
            networks: parsedNetworks,
            collection_name: item.collection_name,
            imdb_id: item.imdb_id
        }, isMovie);

        const metaObj = {
            id: `tmdb:${item.id}`,
            _tmdbId: sanitizeBigInt(item.id),
            _imdbId: item.imdb_id || null,
            type: isMovie ? 'movie' : 'series',
            name,
            poster,
            posterShape: 'poster',
            background,
            description: item.overview || '',
            releaseInfo,
            ...(released ? { released } : {}),
            imdbRating: item.vote_average ? Number(item.vote_average).toFixed(1) : undefined,
            popularity: sanitizeBigInt(item.popularity) || 0,
            genre_ids: parsedGenres.map(g => (g && typeof g === 'object' ? g.id : g)),
            genres,
            ...(runtime ? { runtime } : {}),
            ...(trailers ? { trailers } : {}),
            ...(trailerStreams ? { trailerStreams } : {}),
            ...(links ? { links } : {}),
            behaviorHints: isMovie
                ? { defaultVideoId: item.imdb_id || `tmdb:${item.id}` }
                : { hasScheduledVideos: computeHasScheduledVideos(item) },
            rawTMDB
        };

        metaObj._originalLanguage = item.original_language;
        // Ticket 13: inoltriamo il tipo ('movie' o 'tv') per isolare il namespace dello store anime
        normalizeAnimeMarker(metaObj, {
            tmdbId: item.id,
            originalLanguage: item.original_language,
            keywords: parsedKeywords,
            mappingStore: animeMappingStore,
            tipo: isMovie ? 'movie' : 'tv'
        });

        if (!isMovie) {
            // DuckDB restituisce le colonne BIGINT come BigInt: senza la conversione,
            // chi fa aritmetica su questo valore (fetchTmdbEpisodes) lancia
            // "Cannot convert a BigInt value to a number" e la serie resta senza episodi.
            metaObj._numberOfSeasons = sanitizeBigInt(item.number_of_seasons) || 1;
        }

        return metaObj;

    } catch (err) {
        console.error(`[duckDbProvider] Errore in getDuckDbMetaDetails per TMDB ${tmdbId}:`, err);
        return null;
    }
}

module.exports = {
    // Vocabolario inoltrato dal catalogo: getter, così il require resta pigro.
    get SUPPORTED_SORT_BY() { return sorting().SUPPORTED_SORT_BY; },
    isMappedSortBy: (...a) => sorting().isMappedSortBy(...a),
    mapSortBy: (...a) => sorting().mapSortBy(...a),
    applySortWithTieBreakers: (...a) => sorting().applySortWithTieBreakers(...a),
    buildPresetFromFilters,
    getDuckDbCatalogFromFilters,
    getDuckDbCatalogFromPreset,
    getDuckDbMetaDetails,
    mapDuckDbRowToMeta
};
