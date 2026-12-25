/**
 * libraryPosterRefresh.js — riscrive al sync le copertine di libreria costruite in passato
 * da YACA (`/erdb-poster/<file>` e `/images/poster/...`) usando il pattern arte corrente
 * dell'account (ticket 01/06, decisione Q25). Nessuna rotta 302 ponte.
 *
 * I poster che non sono di YACA (TMDB, Kitsu, URL custom dell'utente) restano identici.
 * Se non c'è un pattern configurato o manca un placeholder obbligatorio, l'URL resta
 * invariato finché l'item non viene risincronizzato con una configurazione valida.
 */

const { resolveArtForMeta, hasAnyArtPattern } = require('../stremio/artPatterns');

const COMPOSED_PREFIX = '/images/poster/';
const STATIC_PREFIX = '/erdb-poster/';

/**
 * Interpreta un poster come URL (assoluto o relativo).
 *
 * @param {string} poster
 * @returns {{ url: URL, isAbsolute: boolean } | null}
 */
function parsePosterUrl(poster) {
    if (typeof poster !== 'string') return null;
    const value = poster.trim();
    if (!value) return null;

    const isAbsolute = /^https?:\/\//i.test(value);
    try {
        return { url: new URL(value, isAbsolute ? undefined : 'http://yaca.invalid'), isAbsolute };
    } catch (_err) {
        return null;
    }
}

/**
 * Vero se l'URL è una copertina costruita in passato da YACA (`/erdb-poster/` o `/images/poster/`).
 *
 * @param {string} poster
 * @returns {boolean}
 */
function isYacaPosterUrl(poster) {
    const parsed = parsePosterUrl(poster);
    if (!parsed) return false;
    const p = parsed.url.pathname;
    return p.startsWith(STATIC_PREFIX) || p.startsWith(COMPOSED_PREFIX);
}

/**
 * Estrae id/tipo minimi dal solo path URL di YACA quando l'item non li fornisce già.
 *
 * @param {URL} url
 * @returns {{ id?: string, tmdbId?: string, type?: string }}
 */
function extractItemFromYacaUrl(url) {
    const p = url.pathname;
    if (p.startsWith(STATIC_PREFIX)) {
        const fileName = p.slice(STATIC_PREFIX.length);
        if (!fileName || /[/\\]/.test(fileName) || fileName.includes('..') || fileName.includes('\0')) {
            return {};
        }
        const tmdb = /^tmdb-(movie|tv)-(\d+)(?:[-_].+)?\.(?:jpg|jpeg|webp)$/i.exec(fileName);
        if (tmdb) {
            return {
                id: `tmdb:${tmdb[2]}`,
                tmdbId: tmdb[2],
                type: tmdb[1].toLowerCase() === 'movie' ? 'movie' : 'series'
            };
        }
        const kitsu = /^kitsu-(\d+)(?:[-_].+)?\.(?:jpg|jpeg|webp)$/i.exec(fileName);
        if (kitsu) {
            return { id: `kitsu:${kitsu[1]}`, type: 'anime' };
        }
        const imdb = /^(tt\d+)(?:[-_].+)?\.(?:jpg|jpeg|webp)$/i.exec(fileName);
        if (imdb) {
            return { id: imdb[1].toLowerCase() };
        }
        return {};
    }

    if (p.startsWith(COMPOSED_PREFIX)) {
        // ['', 'images', 'poster', tipo, id, ...]
        const segments = p.split('/');
        if (segments.length >= 5) {
            const type = decodeURIComponent(segments[3] || '').trim();
            const rawId = decodeURIComponent(segments[4] || '').trim();
            return {
                ...(rawId ? { id: rawId } : {}),
                ...(type ? { type } : {})
            };
        }
    }

    return {};
}

/**
 * Riscrive il poster di un item di libreria al momento del sync se è un URL costruito
 * da YACA (`/erdb-poster/...` o `/images/poster/...`), ricalcolandolo dal pattern corrente.
 * Un poster che non è di YACA (TMDB, Kitsu, URL dell'utente) resta identico.
 *
 * @param {string} poster - il poster così com'è arrivato da Stremio (o già in archivio)
 * @param {{ item?: object, artConfig?: object|null, tmdbKey?: string }} [options]
 * @returns {string} il poster dal pattern corrente, oppure il valore originale invariato
 */
function refreshLibraryPoster(poster, options = {}) {
    if (typeof poster !== 'string' || !poster.trim()) return poster;

    const parsed = parsePosterUrl(poster);
    if (!parsed) return poster;
    const p = parsed.url.pathname;
    if (!p.startsWith(STATIC_PREFIX) && !p.startsWith(COMPOSED_PREFIX)) return poster;

    const artConfig = options.artConfig || null;
    if (!hasAnyArtPattern(artConfig)) return poster;

    const fromUrl = extractItemFromYacaUrl(parsed.url);
    const item = options.item && typeof options.item === 'object' ? options.item : {};
    const effectiveItem = {
        ...fromUrl,
        ...item,
        id: item.id || item.itemId || item._id || fromUrl.id || '',
        type: item.type || fromUrl.type || 'movie',
        tmdbId: item.tmdbId || item._tmdbId || fromUrl.tmdbId
    };

    const art = resolveArtForMeta(effectiveItem, {
        artConfig,
        tmdbKey: options.tmdbKey || '',
        rawPoster: null
    });

    if (art && typeof art.poster === 'string' && art.poster.trim()) {
        return art.poster;
    }
    return poster;
}

module.exports = {
    refreshLibraryPoster,
    isYacaPosterUrl,
    extractItemFromYacaUrl,
    STATIC_PREFIX,
    COMPOSED_PREFIX
};
