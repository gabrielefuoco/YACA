const { normalizeAnimeMarker } = require('../../anime');
const { deriveTrailerStreams } = require('../../infra/metaFields');
// La convenzione del nome file resta importata solo per gli export legacy
// (`urlPosterComposto` / `urlPosterDaRottaLegacy`), che verranno rimossi dal ticket 03.
const { posterFileName } = require('../../posters/erdb/build');
const { BADGE_IMG_VERSION } = require('./posterBadgeVersion');
const { resolveArtForMeta } = require('../artPatterns');

// Suffisso applicato al nome dei titoli doppiati in italiano (Q19): sostituisce il badge sul poster.
const SUFFISSO_ITA = ' · ITA';
const TRAILING_ITA_RE = /\s*·\s*ITA$/i;

/**
 * Pulisce il nome base dallo strip storico di "Stagione X" / "Season X" (Q20)
 * e da un eventuale suffisso ` · ITA` già presente (idempotenza).
 */
function pulisciNomeBase(rawName) {
    if (!rawName) return '';
    return String(rawName)
        .replace(TRAILING_ITA_RE, '')
        .replace(/\s*(?:-|–|—)?\s*\(?\s*(Stagione|Season)\s*\d+\s*\)?\s*/gi, '')
        .replace(TRAILING_ITA_RE, '')
        .trim();
}

/**
 * Applica in modo idempotente il suffisso ` · ITA` al nome del titolo.
 * Ritorna sia `baseName` (pulito, per `_rawName`) sia `name` (visibile al client).
 */
function formattaNomeIta(rawName, isDubbed) {
    const baseName = pulisciNomeBase(rawName);
    const name = isDubbed && baseName ? `${baseName}${SUFFISSO_ITA}` : baseName;
    return { baseName, name };
}

function getErdbId(item) {
    if (!item) return '';

    const strId = String(item.id || '').replace('_ita_offset', '');

    if (strId.startsWith('kitsu:')) {
        return strId;
    }

    if (item.tmdbId) {
        const tmdbType = item.type === 'movie' ? 'movie' : 'tv';
        return `tmdb:${tmdbType}:${item.tmdbId}`;
    }

    if (!item.id) return '';
    if (strId.startsWith('tt')) {
        return strId;
    }

    if (strId.startsWith('kitsu:') || strId.startsWith('anilist:') || strId.startsWith('mal:') || strId.startsWith('anidb:')) {
        return strId;
    }

    if (strId.startsWith('tmdb:')) {
        const numericPart = strId.slice('tmdb:'.length);
        if (/^\d+$/.test(numericPart)) {
            const tmdbType = item.type === 'movie' ? 'movie' : 'tv';
            return `tmdb:${tmdbType}:${numericPart}`;
        }
        return strId;
    }

    if (/^\d+$/.test(strId)) {
        const tmdbType = item.type === 'movie' ? 'movie' : 'tv';
        return `tmdb:${tmdbType}:${strId}`;
    }

    return strId;
}

/**
 * LEGACY (rimosso dal ticket 03): costruisce l'URL `/erdb-poster/:file`.
 * Non è più usato da `sanitizeCatalogMeta`.
 */
function urlPosterComposto(hostUrl, { erdbId, badge, source, tlBadge } = {}) {
    if (!hostUrl || !erdbId) return null;

    let nomeFile;
    try {
        nomeFile = posterFileName({ erdbId, badge: badge || null, source });
    } catch {
        return null;
    }

    const parametri = [];
    if (source) parametri.push(`fallback=${encodeURIComponent(source)}`);
    if (badge) parametri.push(`badge=${encodeURIComponent(badge)}`);
    if (tlBadge) parametri.push(`tlBadge=${encodeURIComponent(tlBadge)}`);

    const query = parametri.length > 0 ? `?${parametri.join('&')}` : '';
    return `${hostUrl}/erdb-poster/${nomeFile}${query}`;
}

/**
 * LEGACY (rimosso dal ticket 03): trampolino 302 per `/images/poster/…`.
 */
function urlPosterDaRottaLegacy(hostUrl, { type, id, episode, tlBadge, source } = {}) {
    const erdbId = getErdbId({ id, type });
    if (!erdbId) return null;

    const badge = episode && episode !== '_' ? String(episode) : null;
    return urlPosterComposto(hostUrl, { erdbId, badge, source: source || null, tlBadge });
}

/**
 * Logo su `image.tmdb.org`, se l'item ce l'ha in `rawTMDB.images.logos`.
 * Stessa scelta di `src/clients/tmdb.js`: logo italiano se c'è, altrimenti il primo.
 */
function logoTmdbDaRaw(item) {
    const logos = item?.rawTMDB?.images?.logos;
    if (!Array.isArray(logos) || logos.length === 0) return undefined;

    const itLogo = logos.find(l => l && l.iso_639_1 === 'it');
    const target = itLogo || logos.find(l => l && l.file_path);
    if (!target || !target.file_path) return undefined;

    return `https://image.tmdb.org/t/p/w500${target.file_path}`;
}

function sanitizeCatalogMeta(item, options = {}) {
    if (!item) return item;

    // Boundary di serializzazione: preserva il marker anime.
    normalizeAnimeMarker(item);

    const { isLandscapeEnabled, userConfig } = options;
    const artConfig = options.artConfig || userConfig?.artConfig || null;
    const tmdbKey = options.tmdbKey || userConfig?.apiKeys?.tmdb || '';

    const finalPosterShape = isLandscapeEnabled ? 'landscape' : (item.posterShape || 'poster');
    const sourceImage = isLandscapeEnabled
        ? (item.background || item._rawPoster || item.poster)
        : (item._rawPoster || item.poster);

    // Salva `_rawPoster` per idempotenza su passaggi ripetuti (es. applyPostCacheBadges).
    const rawPoster = item._rawPoster || sourceImage;
    const rawBackground = item.background;
    const rawLogo = item.logo || logoTmdbDaRaw(item);

    // Unico punto di decisione per l'arte (Q14–Q18, Q21, Q22): risolve i 5 slot
    // via URL pattern globale dell'account. Pattern vuoto o placeholder obbligatorio
    // mancante ⇒ fallback all'arte normale (TMDB). Nessun badge sul poster.
    const art = resolveArtForMeta(item, {
        artConfig,
        tmdbKey,
        isLandscapeEnabled,
        rawPoster,
        rawBackground,
        rawLogo
    });

    // Q19/Q20: l'ITA vive nel nome (idempotente), `tlBadge` e badge episodio spariscono.
    // Lo strip di "Stagione X" / "Season X" dal nome resta invariato.
    const { baseName, name } = formattaNomeIta(item._rawName || item.name || '', Boolean(item._itaBadge));

    const baseItem = {
        id: item.id,
        type: item.type,
        name,
        poster: art.poster,
        posterShape: finalPosterShape,
        background: art.background,
        logo: art.logo,
        description: item.description,
        releaseInfo: item.releaseInfo,
        imdbRating: item.imdbRating,
        genre_ids: item.genre_ids,
        genres: item.genres,
        cast: item.cast,
        director: item.director,
        original_language: item.original_language || item.originalLanguage || item._originalLanguage || item.rawTMDB?.original_language,
        _isAnime: item._isAnime,
        _rawName: baseName,
        _rawPoster: rawPoster
    };

    if (art.landscapePoster) {
        baseItem.landscapePoster = art.landscapePoster;
    }

    if (item._yacaMatch !== undefined) {
        baseItem._yacaMatch = item._yacaMatch;
    }
    if (item._airingDocTmdbId !== undefined) {
        baseItem._airingDocTmdbId = item._airingDocTmdbId;
    }
    if (item._imdbId) {
        baseItem._imdbId = item._imdbId;
    }
    if (item._itaBadge !== undefined) {
        baseItem._itaBadge = item._itaBadge;
    }
    if (item.fallbackUsed !== undefined) {
        baseItem.fallbackUsed = item.fallbackUsed;
    }
    if (item.traktAvailable !== undefined) {
        baseItem.traktAvailable = item.traktAvailable;
    }

    if (options.isMetaDetail) {
        if (item.released) baseItem.released = item.released;
        if (item.trailers) baseItem.trailers = item.trailers;
        const trailerStreams = (Array.isArray(item.trailerStreams) && item.trailerStreams.length > 0)
            ? item.trailerStreams
            : deriveTrailerStreams(item.trailers);
        if (trailerStreams && trailerStreams.length > 0) baseItem.trailerStreams = trailerStreams;
        if (art.videos) baseItem.videos = art.videos;
        if (item.behaviorHints) baseItem.behaviorHints = item.behaviorHints;
        if (item.links) baseItem.links = item.links;
        if (item.runtime) baseItem.runtime = item.runtime;
        if (item.certification) baseItem.certification = item.certification;
        if (item.website) baseItem.website = item.website;
        if (item.writer) baseItem.writer = item.writer;
        if (item.inTheaters !== undefined) baseItem.inTheaters = item.inTheaters;
    }

    return baseItem;
}

/**
 * Formattazione finale pura dei risultati di catalogo (senza fetch/hydrate).
 */
function formatStremioCatalog(results, _id, _type, userConfig, isLandscapeEnabled, hostUrl, _catalogMeta) {
    if (!Array.isArray(results)) return { metas: [] };

    const sanitizeOptions = {
        isLandscapeEnabled,
        userConfig,
        hostUrl
    };

    return {
        metas: results.map(item => sanitizeCatalogMeta(item, sanitizeOptions))
    };
}

module.exports = {
    formatStremioCatalog,
    sanitizeCatalogMeta,
    formattaNomeIta,
    pulisciNomeBase,
    SUFFISSO_ITA,
    // Export legacy mantenuti fino al ticket 03 (eviscerazione ERDB)
    getErdbId,
    urlPosterComposto,
    urlPosterDaRottaLegacy,
    BADGE_IMG_VERSION
};
