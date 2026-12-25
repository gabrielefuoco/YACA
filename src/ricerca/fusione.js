/**
 * src/ricerca/fusione.js
 *
 * Il modulo ricerca possiede la FUSIONE e l'ORDINAMENTO dei candidati (Ticket 22).
 * Da candidati provenienti da più fonti (locale DuckDB, coda lunga Tier 2 FTS5,
 * nomi appresi, altri provider) produce un'unica lista ordinata e deduplicata.
 *
 * Regole di fusione (ereditate e formalizzate da searchTier2Merge):
 * 1. Prima i titoli locali (nell'ordine di pertinenza DuckDB/BM25: poster e titolo italiano pronti).
 * 2. Poi i titoli del Tier 2 nell'ordine dell'indice (marcati con _tier2: true).
 * 3. In coda i nomi appresi e altri risultati secondari.
 * 4. In caso di ID in comune vince il locale; il Tier 2 viene scartato (nessun doppione).
 * 5. I duplicati interni ai locali non vengono alterati.
 * 6. Nessuna chiamata di rete né eccezioni.
 */

const TIER2_FLAG = '_tier2';

/**
 * Normalizza un medium/tipo verso i due valori canonici della ricerca titoli: 'movie' | 'series'.
 * Restituisce null per valori non riconosciuti (es. 'person' di TMDB /search/multi).
 *
 * @param {*} value
 * @returns {'movie'|'series'|null}
 */
function normalizzaMedium(value) {
    const norm = String(value === null || value === undefined ? '' : value).trim().toLowerCase();
    if (norm === 'movie' || norm === 'film') return 'movie';
    if (norm === 'series' || norm === 'tv' || norm === 'serie') return 'series';
    return null;
}

/**
 * Estrae l'id TMDB numerico da un meta (`tmdb:123`), da una riga dell'indice o da un oggetto TMDB.
 *
 * @param {*} value
 * @returns {number|null} ID numerico TMDB valido (> 0) o null
 */
function toTmdbId(value) {
    if (!value) return null;
    const raw = typeof value === 'object'
        ? (value._tmdbId !== null && value._tmdbId !== undefined
            ? value._tmdbId
            : (value.tmdbId !== null && value.tmdbId !== undefined ? value.tmdbId : value.id))
        : value;
    const clean = String(raw === null || raw === undefined ? '' : raw).replace(/^tmdb:/i, '').trim();
    const id = Number(clean);
    return Number.isFinite(id) && id > 0 ? id : null;
}

/**
 * Chiave di deduplicazione medium-aware (`movie:123` / `series:123`).
 * Necessaria perché su TMDB gli id numerici dei film e delle serie vivono in namespace separati:
 * deduplicare per solo id farebbe sparire la serie omonima se esiste un film con lo stesso numero.
 */
function chiaveFusione(item) {
    const id = toTmdbId(item);
    if (!id) return null;
    const medium = item && typeof item === 'object'
        ? normalizzaMedium(item.type || item.media_type)
        : null;
    return { id, typedKey: medium ? `${medium}:${id}` : null };
}

/**
 * Fusione canonica tra risultati locali (Tier 1) e risultati coda lunga (Tier 2).
 *
 * @param {Array<Object>} [localItems=[]] - Titoli locali DuckDB
 * @param {Array<Object>} [tier2Items=[]] - Titoli coda lunga FTS5
 * @returns {Array<Object>} Lista fusa ordinata e deduplicata
 */
function mergeLocalWithTier2(localItems = [], tier2Items = []) {
    const seenTyped = new Set();
    const seenUntyped = new Set();
    const merged = [];

    const safeLocals = Array.isArray(localItems) ? localItems : [];
    const safeTier2 = Array.isArray(tier2Items) ? tier2Items : [];

    const isSeen = (key) => {
        if (!key) return false;
        if (key.typedKey) {
            return seenTyped.has(key.typedKey) || seenUntyped.has(key.id);
        }
        return seenUntyped.has(key.id) || seenTyped.has(`movie:${key.id}`) || seenTyped.has(`series:${key.id}`);
    };

    const markSeen = (key) => {
        if (!key) return;
        if (key.typedKey) seenTyped.add(key.typedKey);
        else seenUntyped.add(key.id);
    };

    for (const item of safeLocals) {
        markSeen(chiaveFusione(item));
        merged.push(item);
    }

    for (const item of safeTier2) {
        const key = chiaveFusione(item);
        if (isSeen(key)) continue;
        markSeen(key);
        merged.push(item);
    }

    return merged;
}

/**
 * Fusione generale a cascata su N fonti di candidati.
 *
 * @param {Object} tiers - Oggetto con insiemi di candidati: { locali, tier2, learned, altri }
 * @param {Object} [options] - Opzioni (limit/cap)
 * @returns {Array<Object>} Lista ordinata e deduplicata
 */
function fondiEOrdina({ locali = [], tier2 = [], learned = [], altri = [] } = {}, options = {}) {
    let result = mergeLocalWithTier2(locali, tier2);

    if (Array.isArray(learned) && learned.length > 0) {
        result = mergeLocalWithTier2(result, learned);
    }

    if (Array.isArray(altri) && altri.length > 0) {
        result = mergeLocalWithTier2(result, altri);
    }

    const limit = options.limit || options.cap;
    if (limit && Number.isFinite(limit) && limit > 0) {
        return result.slice(0, limit);
    }

    return result;
}

module.exports = {
    TIER2_FLAG,
    normalizzaMedium,
    toTmdbId,
    chiaveFusione,
    mergeLocalWithTier2,
    fondiEOrdina
};
