const mongoose = require('mongoose');
const { leggiWatchlist, WATCHLIST_PAGE_SIZE } = require('../../library');
const { accountPerAddonUuid } = require('../../configurazione');
const AddonConfig = require('../../models/AddonConfig');
const { mapDuckDbRowToMeta, queryRaw } = require('../../indice');
const { normalizeLegacyPosterHost } = require('../../library');
const { isItemInappropriateForKids } = require('../../catalog/kidsModeFilters');

const SYNC_INTERVAL_MS = 6 * 60 * 60 * 1000; // 6 hours

/**
 * Trigger background sync if needed.
 */
async function triggerSyncIfNeeded(addonUuid) {
    if (mongoose.connection.readyState !== 1) return;
    try {
        const addonConfig = await AddonConfig.findOne({ uuid: addonUuid });
        if (!addonConfig) return;
        
        const lastSync = addonConfig.syncStatus?.lastLibrarySync;
        const now = new Date();
        
        if (!lastSync || (now.getTime() - lastSync.getTime() > SYNC_INTERVAL_MS)) {
            // Find user id to trigger sync
            const user = await accountPerAddonUuid(addonUuid);
            if (user) {
                // Fire and forget
                // La porta della libreria, non il servizio interno (decisione 29: i moduli si
                // parlano dalle porte; la libreria possiede l'ingestione).
                const { syncLibraryForUser } = require('../../library');
                syncLibraryForUser(user.userId).catch(e => console.error(e));
            }
        }
    } catch (error) {
        console.error('[WatchlistProvider] Error checking sync status:', error.message);
    }
}

function positiveTmdbId(value) {
    const id = Number(value);
    return Number.isSafeInteger(id) && id > 0 ? id : null;
}

function extractTmdbNumericId(item) {
    const fromField = positiveTmdbId(item?.tmdbId);
    if (fromField) return fromField;
    const rawId = String(item?.itemId || item?._id || '').trim();
    const match = rawId.match(/^tmdb:(?:(?:movie|tv|series):)?(\d+)$/i) || rawId.match(/^(\d+)$/);
    return match ? positiveTmdbId(match[1]) : null;
}

function typedWatchlistMetaId(item, stremioType) {
    const rawId = String(item?.itemId || item?._id || '').trim();
    if (!rawId) return rawId;
    if (/^tmdb:(?:tv|movie|series):\d+$/i.test(rawId)) {
        return rawId.replace(/^tmdb:series:/i, 'tmdb:tv:');
    }
    const bareTmdb = rawId.match(/^tmdb:(\d+)$/i) || rawId.match(/^(\d+)$/);
    if (!bareTmdb) return rawId;
    if (stremioType === 'series') return `tmdb:tv:${bareTmdb[1]}`;
    if (stremioType === 'movie' && item?.type === 'anime') return `tmdb:movie:${bareTmdb[1]}`;
    return rawId;
}

function lookupAnimeMappingType(tmdbId) {
    if (!tmdbId) return null;
    try {
        const store = require('../../anime/mapping');
        const serie = store.statoAnime(tmdbId, 'tv') === 'si';
        const film = store.statoAnime(tmdbId, 'movie') === 'si';
        if (serie && !film) return 'series';
        if (film && !serie) return 'movie';
    } catch (_e) { /* mappatura assente */ }
    return null;
}

function resolveByTitleOrTable(item, inFilm, inSerie) {
    const nome = String(item?.name || '').trim().toLowerCase();
    const combacia = (m) => Boolean(m && nome && String(m.name || m.title || '').trim().toLowerCase() === nome);
    if (inSerie && inFilm) return combacia(inFilm) && !combacia(inSerie) ? 'movie' : 'series';
    if (inFilm && !inSerie) return 'movie';
    if (inSerie && !inFilm) return 'series';
    return null;
}

async function resolveAnimeItemsFromDump(items) {
    const unresolvedIds = new Set();
    for (const item of items) {
        if (!item || item.type !== 'anime') continue;
        const rawId = String(item.itemId || item._id || '').trim();
        if (rawId.startsWith('tmdb:tv:') || rawId.startsWith('tmdb:movie:')) continue;
        const tmdbId = extractTmdbNumericId(item);
        if (tmdbId && !lookupAnimeMappingType(tmdbId)) unresolvedIds.add(tmdbId);
    }
    if (unresolvedIds.size === 0) return items;

    const idList = Array.from(unresolvedIds).join(',');
    let movieRows = [];
    let tvRows = [];
    try {
        [movieRows, tvRows] = await Promise.all([
            queryRaw(`SELECT id, title AS name FROM movies WHERE id IN (${idList})`),
            queryRaw(`SELECT id, name FROM tv WHERE id IN (${idList})`)
        ]);
    } catch (_err) {
        return items;
    }

    const movieById = new Map((movieRows || []).map(r => [positiveTmdbId(r.id), r]).filter(([id]) => id));
    const tvById = new Map((tvRows || []).map(r => [positiveTmdbId(r.id), r]).filter(([id]) => id));

    return items.map(item => {
        if (!item || item.type !== 'anime') return item;
        const tmdbId = extractTmdbNumericId(item);
        if (!tmdbId) return item;
        const dumpType = resolveByTitleOrTable(item, movieById.get(tmdbId), tvById.get(tmdbId));
        return dumpType ? { ...item, _resolvedDumpType: dumpType } : item;
    });
}

/**
 * Adds the genre/keyword safety metadata kept in the local TMDB dump.
 * The library document only stores the TMDB id, so kidsMode cannot make a safe
 * decision from name/poster alone. Lookup failures deliberately leave the item
 * unenriched: the shared kids filter will then hide it (fail closed).
 */
async function enrichWatchlistItemsWithTmdbMetadata(items) {
    const movieIds = new Set();
    const tvIds = new Set();

    for (const item of items) {
        const tmdbId = extractTmdbNumericId(item);
        if (!tmdbId) continue;
        if (item.type === 'movie') movieIds.add(tmdbId);
        else if (item.type === 'series') tvIds.add(tmdbId);
        else {
            // Kitsu/Anime library ids can map to either a TMDB movie or TV row.
            movieIds.add(tmdbId);
            tvIds.add(tmdbId);
        }
    }

    if (movieIds.size === 0 && tvIds.size === 0) return items;

    const fetchRows = async (table, ids) => {
        if (ids.size === 0) return [];
        const idList = Array.from(ids).join(',');
        return queryRaw(`SELECT * FROM ${table} WHERE id IN (${idList})`);
    };

    let movieRows;
    let tvRows;
    try {
        [movieRows, tvRows] = await Promise.all([
            fetchRows('movies', movieIds),
            fetchRows('tv', tvIds)
        ]);
    } catch (error) {
        console.error('[WatchlistProvider] Errore metadata TMDB per kidsMode:', error.message);
        return items;
    }

    const metadataByTable = new Map();
    const indexRows = (rows, table) => {
        const byId = new Map();
        for (const row of rows || []) {
            const id = positiveTmdbId(row.id);
            if (id) byId.set(id, mapDuckDbRowToMeta(row, table === 'movies'));
        }
        return byId;
    };
    metadataByTable.set('movies', indexRows(movieRows, 'movies'));
    metadataByTable.set('tv', indexRows(tvRows, 'tv'));

    return items.map(item => {
        const tmdbId = extractTmdbNumericId(item);
        if (!tmdbId) return item;

        const inFilm = metadataByTable.get('movies').get(tmdbId);
        const inSerie = metadataByTable.get('tv').get(tmdbId);
        let metadata;
        // Il tipo che va a Stremio. `anime` NON è un tipo Stremio: dichiararlo faceva ricadere
        // l'apertura su `movie`, e con lo stesso id numerico in entrambe le tabelle si apriva
        // un'altra opera — «I dodici regni» (tv 42729) mostrava «Sherlock Holmes: Notti di
        // terrore» (movie 42729). Il tipo lo decide il medium: prima la serie, poi il film, e
        // quando esistono entrambi vince quello il cui titolo combacia con quello salvato.
        let tipo = item.type;
        if (item.type === 'movie') {
            metadata = inFilm;
        } else if (item.type === 'series') {
            metadata = inSerie;
        } else {
            tipo = lookupAnimeMappingType(tmdbId) || resolveByTitleOrTable(item, inFilm, inSerie) || 'series';
            metadata = tipo === 'movie' ? inFilm : inSerie;
        }
        if (tipo !== 'movie' && tipo !== 'series') tipo = 'series';
        const typedId = typedWatchlistMetaId(item, tipo);
        if (!metadata) return { ...item, id: typedId, type: tipo };

        return {
            ...item,
            id: typedId,
            type: tipo,
            genres: metadata.genres,
            genre_ids: metadata.genre_ids,
            keywords: metadata.keywords,
            rawTMDB: metadata.rawTMDB
        };
    });
}

/**
 * Il tipo Stremio di un item di libreria. `anime` NON è un tipo Stremio: dichiararlo faceva
 * ricadere l'apertura su `movie`, e con lo stesso id numerico in `movies` e `tv` si apriva
 * un'altra opera («I dodici regni» tv:42729 mostrato come «Sherlock Holmes: Notti di terrore»
 * movie:42729). Il tipo è il MEDIUM: lo dice la mappatura anime, che tiene insiemi separati
 * per film e per serie.
 */
function tipoStremioDi(item) {
    if (!item || item.type !== 'anime') return item?.type;
    const rawId = String(item.itemId || item._id || '').trim();
    if (rawId.startsWith('tmdb:tv:')) return 'series';
    if (rawId.startsWith('tmdb:movie:')) return 'movie';
    const tmdbId = extractTmdbNumericId(item);
    const mappedType = lookupAnimeMappingType(tmdbId);
    if (mappedType) return mappedType;
    if (item._resolvedDumpType === 'movie' || item._resolvedDumpType === 'series') {
        return item._resolvedDumpType;
    }
    return 'series';   // un anime senza informazione: la grande maggioranza sono serie
}

function transformWatchlistItemToMeta(item) {
    const resolvedType = tipoStremioDi(item);
    return {
        id: item.id || typedWatchlistMetaId(item, resolvedType),
        type: resolvedType,
        name: item.name || 'Unknown',
        poster: normalizeLegacyPosterHost(item.poster, process.env.HOST_URL),
        posterShape: item.posterShape || 'poster',
        background: item.background,
        logo: item.logo,
        year: item.year,
        releaseInfo: item.year ? String(item.year) : item.year,
        genres: item.genres,
        genre_ids: item.genre_ids,
        keywords: item.keywords,
        rawTMDB: item.rawTMDB
    };
}

/**
 * Le leve del profilo (handoff v8 §2): la watchlist è la libreria condivisa dell'account,
 * ma il CONTENUTO servito deve rispettare il profilo come gli altri cataloghi — niente
 * anime dove la politica è `exclude`, solo anime dove è `only`, solo titoli conformi in
 * Bambini, solo il medium del profilo quando dichiarato.
 */
async function leveDelProfilo(userConfig) {
    try {
        const { contestoDi, risolviProfiloAttivo } = require('../../profile');
        const profileId = userConfig?.context?.profileId || risolviProfiloAttivo({ userConfig });
        const contesto = await contestoDi({ userId: userConfig?.userId, profileId, user: userConfig });
        return contesto?.leve || { kids: false, anime: 'neutral', medium: null };
    } catch (_err) {
        return { kids: false, anime: 'neutral', medium: null };
    }
}

/** Un titolo è anime? Stessa regola del resto di YACA: mappatura anime, tipo `anime`, o giapponese + Animation. */
function eContenutoAnime(item, rigaIndice = null) {
    if (item?.type === 'anime') return true;
    const tmdbId = extractTmdbNumericId(item);
    if (lookupAnimeMappingType(tmdbId)) return true;
    const generiRaw = item?.genres || item?.genre_ids || rigaIndice?.genres || rigaIndice?.genre_names || [];
    const generi = Array.isArray(generiRaw)
        ? generiRaw.map(g => (g && typeof g === 'object' ? (g.name || g.id) : g))
        : String(generiRaw).split(',');
    const haAnimazione = generi.some(g => Number(g) === 16 || /animation|animazione/i.test(String(g)));
    const lingua = String(item?.rawTMDB?.original_language || rigaIndice?.original_language || item?.original_language || '').toLowerCase();
    return haAnimazione && lingua === 'ja';
}

async function getWatchlistCatalog(id, type, skip, userConfig, activeProfileSettings) {
    const uuid = userConfig.addonUuid || userConfig.uuid;

    // 1. Fire async sync if interval passed
    triggerSyncIfNeeded(uuid);

    const leve = await leveDelProfilo(userConfig);
    const kidsMode = Boolean(leve.kids) || Boolean(activeProfileSettings?.kidsMode);
    const animePolicy = leve.anime === 'only' || leve.anime === 'exclude' ? leve.anime : 'neutral';
    const mediumRichiesto = leve.medium === 'movie' || leve.medium === 'series' ? leve.medium : null;
    const serveFiltroContenuto = kidsMode || animePolicy !== 'neutral' || Boolean(mediumRichiesto);

    if (!serveFiltroContenuto) {
        // 2. Query library reading port (percorso deterministico standard)
        const items = await leggiWatchlist({
            addonUuid: uuid,
            catalogId: id,
            skip,
            limit: WATCHLIST_PAGE_SIZE
        });

        if (!items || items.length === 0) {
            return [];
        }

        const resolvedItems = await resolveAnimeItemsFromDump(items);
        return resolvedItems.map(transformWatchlistItemToMeta);
    }

    // Filtri di contenuto (bambini, politica anime, medium): agiscono PRIMA del taglio.
    // Paginazione a monte da MongoDB con arricchimento progressivo finché la pagina non è piena.
    const targetCount = (Number(skip) || 0) + WATCHLIST_PAGE_SIZE;
    const safeCatalog = [];
    const BATCH_SIZE = WATCHLIST_PAGE_SIZE;
    const MAX_WATCHLIST_PAGES = 8;
    let currentMongoSkip = 0;
    let pagesFetched = 0;

    while (safeCatalog.length < targetCount && pagesFetched < MAX_WATCHLIST_PAGES) {
        pagesFetched++;
        const batch = await leggiWatchlist({
            addonUuid: uuid,
            catalogId: id,
            skip: currentMongoSkip,
            limit: BATCH_SIZE
        });
        if (!batch || batch.length === 0) break;

        const enrichedBatch = await enrichWatchlistItemsWithTmdbMetadata(batch);
        for (const item of enrichedBatch) {
            const metaItem = transformWatchlistItemToMeta(item);
            if (mediumRichiesto && metaItem.type !== mediumRichiesto) continue;
            if (kidsMode && isItemInappropriateForKids(metaItem)) continue;
            if (animePolicy !== 'neutral') {
                const anime = eContenutoAnime(item, metaItem.rawTMDB ? { original_language: metaItem.rawTMDB.original_language } : null);
                if (animePolicy === 'exclude' && anime) continue;
                if (animePolicy === 'only' && !anime) continue;
            }
            safeCatalog.push(metaItem);
            if (safeCatalog.length >= targetCount) break;
        }

        if (safeCatalog.length >= targetCount) break;
        if (batch.length < BATCH_SIZE) break;
        currentMongoSkip += batch.length;
    }

    const safeSkip = Number(skip) || 0;
    return safeCatalog.slice(safeSkip, safeSkip + WATCHLIST_PAGE_SIZE);
}

module.exports = {
    tipoStremioDi,
    getWatchlistCatalog,
    WATCHLIST_PAGE_SIZE
};
