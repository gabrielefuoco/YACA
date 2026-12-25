/**
 * src/stremio/artPatterns.js
 *
 * Motore puro di risoluzione URL pattern per l'arte (poster, background, landscape,
 * logo, thumbnail episodi). Configurazione globale a livello di account (Q15).
 *
 * Regola d'oro: un placeholder obbligatorio senza valore scarta l'intera URL (ritorna
 * `null`), così il chiamante resta sull'arte normale (TMDB). Mai una URL mezza risolta
 * o un <img> rotto.
 */

const ART_PATTERN_SLOTS = Object.freeze([
    'poster',
    'background',
    'landscape',
    'logo',
    'thumbnail'
]);

const ART_PROVIDER_KEYS = Object.freeze([
    'pictorium_u',
    'pictorium_key',
    'rpdb_key',
    'top_key'
]);

const TEXT_ENCODED_PLACEHOLDERS = new Set([
    'title',
    'thumbnail',
    'badge',
    'release_date'
]);

const ART_PRESETS = Object.freeze({
    pictorium: Object.freeze({
        id: 'pictorium',
        label: 'Pictorium (ElfHosted)',
        patterns: Object.freeze({
            poster: 'https://pictorium.elfhosted.com/api/poster/{type}/{tmdb_id|imdb_id}?u={pictorium_u}&api_key={pictorium_key}&rv={rv?}&fmt=jpeg',
            background: '',
            landscape: '',
            logo: '',
            thumbnail: 'https://pictorium.elfhosted.com/api/thumbnail/tv/{tmdb_id}/season/{season}/episode/{episode}?still={thumbnail?}&w=320&badges=both&blur={blur}&u={pictorium_u}&api_key={pictorium_key}&rv={rv?}&fmt=jpeg'
        })
    }),
    rpdb: Object.freeze({
        id: 'rpdb',
        label: 'RPDB (RatingPosterDB)',
        patterns: Object.freeze({
            poster: 'https://api.ratingposterdb.com/{rpdb_key}/imdb/poster-default/{imdb_id}.jpg?fallback=true',
            background: 'https://api.ratingposterdb.com/{rpdb_key}/imdb/backdrop-default/{imdb_id}.jpg?fallback=true',
            landscape: '',
            logo: '',
            thumbnail: ''
        })
    }),
    top: Object.freeze({
        id: 'top',
        label: 'TOP Posters',
        patterns: Object.freeze({
            poster: 'https://api.top-streaming.stream/{top_key}/imdb/poster-default/{imdb_id}.jpg?fallback=true',
            background: '',
            landscape: '',
            logo: '',
            thumbnail: ''
        })
    })
});

const ART_PLACEHOLDERS = Object.freeze([
    { token: '{id}', group: 'id', desc: 'ID completo dell\'item (non encodato)' },
    { token: '{imdb_id}', group: 'id', desc: 'ID IMDb (tt...)' },
    { token: '{tmdb_id}', group: 'id', desc: 'ID TMDB numerico' },
    { token: '{tvdb_id}', group: 'id', desc: 'ID TVDB numerico' },
    { token: '{mal_id}', group: 'id', desc: 'ID MyAnimeList' },
    { token: '{kitsu_id}', group: 'id', desc: 'ID Kitsu' },
    { token: '{anilist_id}', group: 'id', desc: 'ID AniList' },
    { token: '{anidb_id}', group: 'id', desc: 'ID AniDB' },
    { token: '{type}', group: 'id', desc: 'Tipo media: movie | tv' },
    { token: '{language}', group: 'lingua', desc: 'Lingua completa (es. it-IT)' },
    { token: '{language_short}', group: 'lingua', desc: 'Codice lingua breve (es. it)' },
    { token: '{season}', group: 'episodio', desc: 'Numero stagione' },
    { token: '{episode}', group: 'episodio', desc: 'Numero episodio' },
    { token: '{blur}', group: 'episodio', desc: 'Blur miniatura (true | false)' },
    { token: '{thumbnail}', group: 'episodio', desc: 'URL still episodio (url-encoded)' },
    { token: '{title}', group: 'episodio', desc: 'Titolo episodio o item (url-encoded)' },
    { token: '{release_date}', group: 'episodio', desc: 'Data di uscita (url-encoded)' },
    { token: '{badge}', group: 'extra', desc: 'Valore badge opzionale (url-encoded)' },
    { token: '{rv}', group: 'extra', desc: 'Revisione/cache-busting provider' },
    { token: '{shape}', group: 'extra', desc: 'Forma: poster | landscape | square' },
    { token: '{pictorium_u}', group: 'chiavi', desc: 'Spazio/utente Pictorium (u=)' },
    { token: '{pictorium_key}', group: 'chiavi', desc: 'API key Pictorium' },
    { token: '{rpdb_key}', group: 'chiavi', desc: 'API key RPDB' },
    { token: '{top_key}', group: 'chiavi', desc: 'API key TOP Posters' },
    { token: '{tmdb_key}', group: 'chiavi', desc: 'API key TMDB dell\'account' },
    { token: '{x?}', group: 'modificatori', desc: 'Opzionale: se manca si svuota invece di scartare l\'URL' },
    { token: '{a|b}', group: 'modificatori', desc: 'Fallback: primo placeholder disponibile' }
]);

const DEFAULT_ART_CONFIG = Object.freeze({
    preset: '',
    patterns: Object.freeze({
        poster: '',
        background: '',
        landscape: '',
        logo: '',
        thumbnail: ''
    }),
    keys: Object.freeze({
        pictorium_u: '',
        pictorium_key: '',
        rpdb_key: '',
        top_key: ''
    }),
    language: 'it-IT',
    blur: 'false',
    rv: '',
    badge: ''
});

function cleanString(value) {
    if (value === undefined || value === null) return '';
    return String(value).trim();
}

function normalizeBlur(value) {
    if (value === true) return 'true';
    if (value === false) return 'false';
    const str = cleanString(value).toLowerCase();
    if (str === 'true' || str === '1' || str === 'yes') return 'true';
    if (str === 'false' || str === '0' || str === 'no') return 'false';
    return str || 'false';
}

/**
 * Normalizza un oggetto `artConfig` (anche parziale o proveniente da JSON/Mongo)
 * nella sua forma canonica. Mai eccezioni su input nullo/malformato.
 */
function normalizeArtConfig(raw) {
    if (!raw || typeof raw !== 'object') {
        return {
            preset: '',
            patterns: { ...DEFAULT_ART_CONFIG.patterns },
            keys: { ...DEFAULT_ART_CONFIG.keys },
            language: DEFAULT_ART_CONFIG.language,
            blur: DEFAULT_ART_CONFIG.blur,
            rv: '',
            badge: ''
        };
    }

    const preset = cleanString(raw.preset).toLowerCase();
    const rawPatterns = raw.patterns && typeof raw.patterns === 'object' ? raw.patterns : {};
    const rawKeys = raw.keys && typeof raw.keys === 'object' ? raw.keys : {};

    const patterns = {};
    for (const slot of ART_PATTERN_SLOTS) {
        const val = rawPatterns[slot] !== undefined ? rawPatterns[slot] : raw[slot];
        patterns[slot] = cleanString(val);
    }

    const keys = {};
    for (const key of ART_PROVIDER_KEYS) {
        const val = rawKeys[key] !== undefined ? rawKeys[key] : raw[key];
        keys[key] = cleanString(val);
    }

    return {
        preset,
        patterns,
        keys,
        language: cleanString(raw.language) || DEFAULT_ART_CONFIG.language,
        blur: normalizeBlur(raw.blur),
        rv: cleanString(raw.rv),
        badge: cleanString(raw.badge)
    };
}

/**
 * Unisce un aggiornamento parziale `incoming` sopra `existing` senza cancellare
 * campi non inviati (permette però di svuotare esplicitamente un pattern a `''`).
 */
function mergeArtConfig(existing, incoming) {
    const base = normalizeArtConfig(existing);
    if (!incoming || typeof incoming !== 'object') return base;

    const rawPatterns = incoming.patterns && typeof incoming.patterns === 'object' ? incoming.patterns : {};
    const rawKeys = incoming.keys && typeof incoming.keys === 'object' ? incoming.keys : {};

    const patterns = { ...base.patterns };
    for (const slot of ART_PATTERN_SLOTS) {
        if (Object.prototype.hasOwnProperty.call(rawPatterns, slot)) {
            patterns[slot] = cleanString(rawPatterns[slot]);
        } else if (Object.prototype.hasOwnProperty.call(incoming, slot)) {
            patterns[slot] = cleanString(incoming[slot]);
        }
    }

    const keys = { ...base.keys };
    for (const key of ART_PROVIDER_KEYS) {
        if (Object.prototype.hasOwnProperty.call(rawKeys, key)) {
            keys[key] = cleanString(rawKeys[key]);
        } else if (Object.prototype.hasOwnProperty.call(incoming, key)) {
            keys[key] = cleanString(incoming[key]);
        }
    }

    return {
        preset: Object.prototype.hasOwnProperty.call(incoming, 'preset')
            ? cleanString(incoming.preset).toLowerCase()
            : base.preset,
        patterns,
        keys,
        language: Object.prototype.hasOwnProperty.call(incoming, 'language')
            ? (cleanString(incoming.language) || DEFAULT_ART_CONFIG.language)
            : base.language,
        blur: Object.prototype.hasOwnProperty.call(incoming, 'blur')
            ? normalizeBlur(incoming.blur)
            : base.blur,
        rv: Object.prototype.hasOwnProperty.call(incoming, 'rv')
            ? cleanString(incoming.rv)
            : base.rv,
        badge: Object.prototype.hasOwnProperty.call(incoming, 'badge')
            ? cleanString(incoming.badge)
            : base.badge
    };
}

function hasAnyArtPattern(artConfig) {
    if (!artConfig || typeof artConfig !== 'object') return false;
    const patterns = artConfig.patterns && typeof artConfig.patterns === 'object'
        ? artConfig.patterns
        : artConfig;
    return ART_PATTERN_SLOTS.some((slot) => cleanString(patterns[slot]).length > 0);
}

function extractPrefixedId(rawId, prefix) {
    const str = cleanString(rawId);
    if (!str.toLowerCase().startsWith(`${prefix}:`)) return '';
    const rest = str.slice(prefix.length + 1).split(':')[0];
    return /^\d+$/.test(rest) ? rest : '';
}

function extractImdbId(item) {
    const candidates = [
        item?._imdbId,
        item?.imdb_id,
        item?.imdbId,
        item?.rawTMDB?.imdb_id,
        item?.rawTMDB?.external_ids?.imdb_id,
        item?.id
    ];
    for (const c of candidates) {
        const s = cleanString(c).replace(/_ita_offset$/, '');
        if (/^tt\d+$/i.test(s)) return s;
        if (s.toLowerCase().startsWith('imdb:')) {
            const inner = s.slice(5);
            if (/^tt\d+$/i.test(inner)) return inner;
        }
    }
    return '';
}

function extractTmdbId(item) {
    const explicit = [
        item?._tmdbId,
        item?.tmdb_id,
        item?.tmdbId,
        item?.rawTMDB?.id
    ];
    for (const c of explicit) {
        const s = cleanString(c);
        if (/^\d+$/.test(s)) return s;
        const m = /^tmdb:(?:(?:movie|tv|series):)?(\d+)$/i.exec(s);
        if (m) return m[1];
    }

    const rawId = cleanString(item?.id).replace(/_ita_offset$/, '');
    const m = /^tmdb:(?:(?:movie|tv|series):)?(\d+)$/i.exec(rawId);
    if (m) return m[1];
    if (/^\d+$/.test(rawId)) return rawId;
    return '';
}

/**
 * Estrae tutti gli ID disponibili dall'item senza codificarli.
 */
function extractArtIds(item) {
    const rawId = cleanString(item?.id).replace(/_ita_offset$/, '');
    const typeRaw = cleanString(item?.type || item?.media_type).toLowerCase();
    const type = typeRaw === 'movie' ? 'movie' : 'tv';

    const tvdbId = cleanString(item?.tvdb_id ?? item?.tvdbId ?? item?._tvdbId ?? item?.rawTMDB?.external_ids?.tvdb_id)
        || extractPrefixedId(rawId, 'tvdb');
    const malId = cleanString(item?.mal_id ?? item?.malId ?? item?._malId)
        || extractPrefixedId(rawId, 'mal');
    const kitsuId = cleanString(item?.kitsu_id ?? item?.kitsuId ?? item?._kitsuId)
        || extractPrefixedId(rawId, 'kitsu');
    const anilistId = cleanString(item?.anilist_id ?? item?.anilistId ?? item?._anilistId)
        || extractPrefixedId(rawId, 'anilist');
    const anidbId = cleanString(item?.anidb_id ?? item?.anidbId ?? item?._anidbId)
        || extractPrefixedId(rawId, 'anidb');

    return {
        id: rawId,
        imdb_id: extractImdbId(item),
        tmdb_id: extractTmdbId(item),
        tvdb_id: tvdbId,
        mal_id: malId,
        kitsu_id: kitsuId,
        anilist_id: anilistId,
        anidb_id: anidbId,
        type
    };
}

function isPresent(value) {
    if (value === undefined || value === null) return false;
    return String(value).length > 0;
}

function encodeIfText(name, value) {
    const str = String(value);
    if (TEXT_ENCODED_PLACEHOLDERS.has(name)) {
        return encodeURIComponent(str);
    }
    return str;
}

/**
 * Risolve un pattern con la grammatica AIO + estensioni YACA:
 * - `{x}`: obbligatorio — se manca o è vuoto, scarta l'intera URL e ritorna `null`
 * - `{x?}`: opzionale — se manca o è vuoto, sostituisce con `''`
 * - `{a|b}`: fallback — sceglie il primo placeholder con valore presente
 * - `{a|b?}`: fallback opzionale — se nessuno ha valore, sostituisce con `''`
 * - I placeholder testuali (`title`, `thumbnail`, `badge`, `release_date`) vengono URL-encodati; gli id no.
 *
 * @param {string} pattern
 * @param {object} vars
 * @returns {string|null}
 */
function resolvePattern(pattern, vars = {}) {
    if (typeof pattern !== 'string') return null;
    const trimmed = pattern.trim();
    if (!trimmed) return null;

    let failed = false;
    const resolved = trimmed.replace(/\{([^{}]+)\}/g, (_match, rawExpr) => {
        if (failed) return '';

        let expr = rawExpr.trim();
        let optional = false;
        if (expr.endsWith('?')) {
            optional = true;
            expr = expr.slice(0, -1).trim();
        }

        if (!expr) {
            if (!optional) failed = true;
            return '';
        }

        const candidates = expr.split('|').map((c) => c.trim()).filter(Boolean);
        for (const candidate of candidates) {
            const val = vars[candidate];
            if (isPresent(val)) {
                return encodeIfText(candidate, val);
            }
        }

        if (!optional) {
            failed = true;
        }
        return '';
    });

    if (failed || !resolved) return null;
    return resolved;
}

/**
 * Costruisce il dizionario completo di variabili per `resolvePattern`.
 */
function buildArtVariables({
    item = null,
    video = null,
    artConfig = null,
    tmdbKey = '',
    shape = 'poster',
    blur = undefined,
    badge = undefined,
    rv = undefined
} = {}) {
    const cfg = normalizeArtConfig(artConfig);
    const ids = extractArtIds(item || {});
    const language = cfg.language || 'it-IT';
    const languageShort = language.split(/[-_]/)[0] || 'it';

    const effectiveTitle = video
        ? cleanString(video.title || video.name || '')
        : cleanString(item?._rawName || item?.name || '');
    const effectiveReleaseDate = video
        ? cleanString(video.released || '')
        : cleanString(item?.released || item?.releaseInfo || '');
    const effectiveThumbnail = video
        ? cleanString(video.thumbnail || '')
        : cleanString(item?._rawPoster || item?.poster || '');

    return {
        ...ids,
        language,
        language_short: languageShort,
        season: video && video.season !== undefined && video.season !== null ? String(video.season) : '',
        episode: video && video.episode !== undefined && video.episode !== null ? String(video.episode) : '',
        blur: blur !== undefined ? cleanString(blur) : cfg.blur,
        thumbnail: effectiveThumbnail,
        title: effectiveTitle,
        release_date: effectiveReleaseDate,
        badge: badge !== undefined ? cleanString(badge) : cfg.badge,
        rv: rv !== undefined ? cleanString(rv) : cfg.rv,
        shape: cleanString(shape) || 'poster',
        pictorium_u: cfg.keys.pictorium_u,
        pictorium_key: cfg.keys.pictorium_key,
        rpdb_key: cfg.keys.rpdb_key,
        top_key: cfg.keys.top_key,
        tmdb_key: cleanString(tmdbKey)
    };
}

/**
 * Risolve i 5 slot arte (poster, background, landscapePoster, logo, miniature episodi)
 * a partire dall'item, dai fallback già presenti e dalla configurazione arte dell'account.
 */
function resolveArtForMeta(item, {
    artConfig = null,
    tmdbKey = '',
    isLandscapeEnabled = false,
    rawPoster = undefined,
    rawBackground = undefined,
    rawLogo = undefined
} = {}) {
    const posterFallback = rawPoster !== undefined ? rawPoster : (item?._rawPoster || item?.poster);
    const backgroundFallback = rawBackground !== undefined ? rawBackground : item?.background;
    const logoFallback = rawLogo !== undefined ? rawLogo : item?.logo;
    const videosFallback = item?.videos;

    if (!hasAnyArtPattern(artConfig)) {
        return {
            poster: isLandscapeEnabled ? (backgroundFallback || posterFallback) : posterFallback,
            background: backgroundFallback,
            landscapePoster: undefined,
            logo: logoFallback,
            videos: videosFallback
        };
    }

    const cfg = normalizeArtConfig(artConfig);
    const { patterns } = cfg;
    const posterUsesShape = Boolean(patterns.poster && patterns.poster.includes('{shape}'));

    // landscapePoster (Q21): dal pattern landscape se impostato, altrimenti dal pattern poster se usa {shape}
    let landscapePoster;
    if (patterns.landscape) {
        landscapePoster = resolvePattern(
            patterns.landscape,
            buildArtVariables({ item, artConfig: cfg, tmdbKey, shape: 'landscape' })
        ) || undefined;
    } else if (posterUsesShape) {
        landscapePoster = resolvePattern(
            patterns.poster,
            buildArtVariables({ item, artConfig: cfg, tmdbKey, shape: 'landscape' })
        ) || undefined;
    }

    // poster
    let poster;
    if (isLandscapeEnabled) {
        const landscapeFallback = backgroundFallback || posterFallback;
        poster = landscapePoster || landscapeFallback;
    } else if (patterns.poster) {
        poster = resolvePattern(
            patterns.poster,
            buildArtVariables({ item, artConfig: cfg, tmdbKey, shape: 'poster' })
        ) || posterFallback;
    } else {
        poster = posterFallback;
    }

    // background
    const background = patterns.background
        ? (resolvePattern(
            patterns.background,
            buildArtVariables({ item, artConfig: cfg, tmdbKey, shape: 'landscape' })
        ) || backgroundFallback)
        : backgroundFallback;

    // logo
    const logo = patterns.logo
        ? (resolvePattern(
            patterns.logo,
            buildArtVariables({ item, artConfig: cfg, tmdbKey, shape: 'landscape' })
        ) || logoFallback)
        : logoFallback;

    // videos (miniatura episodio)
    let videos = videosFallback;
    if (patterns.thumbnail && Array.isArray(videosFallback) && videosFallback.length > 0) {
        let changed = false;
        const mapped = videosFallback.map((video) => {
            if (!video || typeof video !== 'object') return video;
            const epVars = buildArtVariables({
                item,
                video,
                artConfig: cfg,
                tmdbKey,
                shape: 'landscape'
            });
            const resolvedThumb = resolvePattern(patterns.thumbnail, epVars);
            if (resolvedThumb && resolvedThumb !== video.thumbnail) {
                changed = true;
                return { ...video, thumbnail: resolvedThumb };
            }
            return video;
        });
        if (changed) videos = mapped;
    }

    return {
        poster,
        background,
        landscapePoster,
        logo,
        videos
    };
}

module.exports = {
    ART_PATTERN_SLOTS,
    ART_PROVIDER_KEYS,
    ART_PRESETS,
    ART_PLACEHOLDERS,
    DEFAULT_ART_CONFIG,
    normalizeArtConfig,
    mergeArtConfig,
    hasAnyArtPattern,
    extractArtIds,
    buildArtVariables,
    resolvePattern,
    resolveArtForMeta
};
