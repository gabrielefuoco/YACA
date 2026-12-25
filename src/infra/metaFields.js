/**
 * src/infra/metaFields.js
 *
 * Helper puri e senza dipendenze per i campi della scheda Stremio (ticket 04, Q1–Q7).
 * Condivisi fra ramo Tier-1 (duckDbProvider), ramo Tier-2 (clients/tmdb) e formatter
 * (StremioFormatter), così i due percorsi non divergono.
 */

const ENDED_STATUSES = new Set(['Ended', 'Canceled', 'Cancelled']);
const ONGOING_STATUSES = new Set(['Returning Series', 'In Production', 'Planned', 'Pilot']);

// Tabella ISO 3166-1 alpha-2 → fuso orario IANA (principali paesi di produzione TV/film).
// Per i paesi non in tabella o assenti si ricade sul mezzogiorno UTC.
const COUNTRY_TIMEZONES = Object.freeze({
    US: 'America/New_York',
    CA: 'America/Toronto',
    MX: 'America/Mexico_City',
    BR: 'America/Sao_Paulo',
    AR: 'America/Argentina/Buenos_Aires',
    CL: 'America/Santiago',
    CO: 'America/Bogota',
    GB: 'Europe/London',
    UK: 'Europe/London',
    IE: 'Europe/Dublin',
    IT: 'Europe/Rome',
    FR: 'Europe/Paris',
    DE: 'Europe/Berlin',
    ES: 'Europe/Madrid',
    PT: 'Europe/Lisbon',
    NL: 'Europe/Amsterdam',
    BE: 'Europe/Brussels',
    CH: 'Europe/Zurich',
    AT: 'Europe/Vienna',
    SE: 'Europe/Stockholm',
    NO: 'Europe/Oslo',
    DK: 'Europe/Copenhagen',
    FI: 'Europe/Helsinki',
    IS: 'Atlantic/Reykjavik',
    PL: 'Europe/Warsaw',
    CZ: 'Europe/Prague',
    HU: 'Europe/Budapest',
    RO: 'Europe/Bucharest',
    GR: 'Europe/Athens',
    TR: 'Europe/Istanbul',
    RU: 'Europe/Moscow',
    UA: 'Europe/Kyiv',
    IL: 'Asia/Jerusalem',
    EG: 'Africa/Cairo',
    SA: 'Asia/Riyadh',
    AE: 'Asia/Dubai',
    ZA: 'Africa/Johannesburg',
    IN: 'Asia/Kolkata',
    CN: 'Asia/Shanghai',
    HK: 'Asia/Hong_Kong',
    TW: 'Asia/Taipei',
    JP: 'Asia/Tokyo',
    KR: 'Asia/Seoul',
    TH: 'Asia/Bangkok',
    SG: 'Asia/Singapore',
    ID: 'Asia/Jakarta',
    PH: 'Asia/Manila',
    AU: 'Australia/Sydney',
    NZ: 'Pacific/Auckland'
});

const DATE_ONLY_REGEX = /^(\d{4})-(\d{2})-(\d{2})$/;
const YEAR_PREFIX_REGEX = /^(\d{4})/;

/**
 * Converte una data (Date o stringa) in stringa ISO 8601 valida, oppure `null`.
 */
function formatDateIso(dateVal) {
    if (!dateVal) return null;
    if (dateVal instanceof Date) {
        return Number.isNaN(dateVal.getTime()) ? null : dateVal.toISOString();
    }
    const str = String(dateVal).trim();
    if (!str) return null;
    const dateOnly = DATE_ONLY_REGEX.exec(str);
    if (dateOnly) {
        const y = Number(dateOnly[1]);
        const m = Number(dateOnly[2]);
        const d = Number(dateOnly[3]);
        const dt = new Date(Date.UTC(y, m - 1, d, 0, 0, 0, 0));
        return Number.isNaN(dt.getTime()) ? null : dt.toISOString();
    }
    const parsed = new Date(str);
    return Number.isNaN(parsed.getTime()) ? null : parsed.toISOString();
}

/**
 * Estrae l'anno (4 cifre) da una Date o stringa data, oppure `''`.
 */
function extractYear(dateVal) {
    if (!dateVal) return '';
    if (dateVal instanceof Date) {
        return Number.isNaN(dateVal.getTime()) ? '' : String(dateVal.getUTCFullYear());
    }
    const match = YEAR_PREFIX_REGEX.exec(String(dateVal).trim());
    return match ? match[1] : '';
}

/**
 * `releaseInfo` a intervallo per le serie TV (Q1):
 * - finita con anni diversi → `"2021-2023"`
 * - in corso → `"2021-"`
 * - inizio e fine coincidono (o solo anno di inizio / status assente) → `"2021"`
 */
function computeSeriesReleaseInfo({ first_air_date, last_air_date, status, in_production } = {}) {
    const startYear = extractYear(first_air_date);
    const endYear = extractYear(last_air_date);

    if (!startYear) {
        return endYear || '';
    }

    const isFinished = ENDED_STATUSES.has(status);
    const isOngoing = !isFinished && (in_production === true || ONGOING_STATUSES.has(status));

    if (isFinished) {
        if (endYear && endYear !== startYear) return `${startYear}-${endYear}`;
        return startYear;
    }

    if (isOngoing) {
        return `${startYear}-`;
    }

    return startYear;
}

/**
 * `behaviorHints.hasScheduledVideos` calcolato per le serie TV (Q5):
 * `true` solo se la serie è in corso (non `Ended`/`Canceled`/`Cancelled`).
 */
function computeHasScheduledVideos({ status, in_production } = {}) {
    if (ENDED_STATUSES.has(status)) return false;
    return in_production === true || ONGOING_STATUSES.has(status);
}

/**
 * `released` top-level sul meta (Q2):
 * film → `release_date`; serie → `first_air_date`.
 */
function computeMetaReleased(item, isMovie = true) {
    if (!item) return null;
    const rawDate = isMovie ? item.release_date : item.first_air_date;
    return formatDateIso(rawDate);
}

/**
 * Risolve il fuso orario IANA dal paese d'origine (array di stringhe ISO-2 o
 * oggetti `{ iso_3166_1 }`, o stringa JSON/singola). Ritorna `null` se non mappato.
 */
function resolveOriginTimezone(originCountries) {
    if (!originCountries) return null;

    let list = originCountries;
    if (typeof list === 'string') {
        const trimmed = list.trim();
        if (!trimmed) return null;
        if (trimmed.startsWith('[')) {
            try {
                list = JSON.parse(trimmed);
            } catch (_e) {
                return null;
            }
        } else {
            list = [trimmed];
        }
    }

    if (!Array.isArray(list) || list.length === 0) return null;

    for (const entry of list) {
        const code = typeof entry === 'string'
            ? entry.trim().toUpperCase()
            : (entry && typeof entry.iso_3166_1 === 'string' ? entry.iso_3166_1.trim().toUpperCase() : '');
        if (code && COUNTRY_TIMEZONES[code]) {
            return COUNTRY_TIMEZONES[code];
        }
    }

    return null;
}

function getTzOffsetMs(dtf, utcMs) {
    const parts = {};
    for (const p of dtf.formatToParts(new Date(utcMs))) {
        parts[p.type] = p.value;
    }
    const hour = parts.hour === '24' ? 0 : Number(parts.hour);
    const localAsUtcMs = Date.UTC(
        Number(parts.year),
        Number(parts.month) - 1,
        Number(parts.day),
        hour,
        Number(parts.minute),
        Number(parts.second),
        0
    );
    return localAsUtcMs - utcMs;
}

function localTimeToUtcIso(year, month, day, hour, minute, timeZone) {
    const dtf = new Intl.DateTimeFormat('en-US', {
        timeZone,
        year: 'numeric',
        month: '2-digit',
        day: '2-digit',
        hour: '2-digit',
        minute: '2-digit',
        second: '2-digit',
        hour12: false
    });
    const approxUtcMs = Date.UTC(year, month - 1, day, hour, minute, 0, 0);
    // Due passaggi per essere esatti anche nei giorni di cambio ora legale/solare.
    const firstPassMs = approxUtcMs - getTzOffsetMs(dtf, approxUtcMs);
    const finalMs = approxUtcMs - getTzOffsetMs(dtf, firstPassMs);
    return new Date(finalMs).toISOString();
}

/**
 * `released` di un episodio con fuso del paese d'origine alle 20:00 locali (Q3).
 * Se il paese non è noto o non è in tabella: mezzogiorno UTC (`12:00:00.000Z`).
 * Se `airDate` contiene già un orario esplicito (non solo `YYYY-MM-DD`), lo conserva.
 */
function computeEpisodeReleased(airDate, originCountries = null) {
    if (!airDate) return null;

    let dateOnlyMatch;
    if (airDate instanceof Date) {
        if (Number.isNaN(airDate.getTime())) return null;
        const iso = airDate.toISOString();
        if (!iso.endsWith('T00:00:00.000Z')) return iso;
        dateOnlyMatch = DATE_ONLY_REGEX.exec(iso.slice(0, 10));
    } else {
        const str = String(airDate).trim();
        if (!str) return null;
        dateOnlyMatch = DATE_ONLY_REGEX.exec(str);
        if (!dateOnlyMatch) {
            return formatDateIso(str);
        }
    }

    if (!dateOnlyMatch) return null;

    const year = Number(dateOnlyMatch[1]);
    const month = Number(dateOnlyMatch[2]);
    const day = Number(dateOnlyMatch[3]);

    const timeZone = resolveOriginTimezone(originCountries);
    if (!timeZone) {
        const noonUtc = new Date(Date.UTC(year, month - 1, day, 12, 0, 0, 0));
        return Number.isNaN(noonUtc.getTime()) ? null : noonUtc.toISOString();
    }

    try {
        return localTimeToUtcIso(year, month, day, 20, 0, timeZone);
    } catch (_e) {
        const noonUtc = new Date(Date.UTC(year, month - 1, day, 12, 0, 0, 0));
        return Number.isNaN(noonUtc.getTime()) ? null : noonUtc.toISOString();
    }
}

function entryName(entry) {
    if (!entry) return '';
    if (typeof entry === 'string') return entry.trim();
    if (typeof entry === 'object' && typeof entry.name === 'string') return entry.name.trim();
    return '';
}

function pushSearchLinks(links, list, category, limit = Infinity) {
    if (!Array.isArray(list) || list.length === 0) return;
    const max = Math.min(list.length, limit);
    let count = 0;
    for (let i = 0; i < list.length && count < max; i++) {
        const name = entryName(list[i]);
        if (!name) continue;
        links.push({
            name,
            category,
            url: `stremio:///search?search=${encodeURIComponent(name)}`
        });
        count++;
    }
}

/**
 * Costruisce `meta.links` per il percorso Tier-1 DuckDB (Q4):
 * generi, regia/creatori, sceneggiatura, cast (5), keywords/temi (5), saga, reti (serie),
 * link IMDb. Niente homepage né social (restano sul Tier-2).
 */
function buildMetaLinks(sources = {}, isMovie = true) {
    const links = [];

    pushSearchLinks(links, sources.genres, 'Generi');

    if (isMovie) {
        pushSearchLinks(links, sources.directors, 'Regia', 3);
    } else {
        pushSearchLinks(links, sources.created_by, 'Creato da', 3);
    }

    pushSearchLinks(links, sources.writers, 'Sceneggiatura', 3);
    pushSearchLinks(links, sources.cast, 'Cast', 5);
    pushSearchLinks(links, sources.keywords, 'Tema', 5);

    const collectionName = typeof sources.collection_name === 'string' ? sources.collection_name.trim() : '';
    if (collectionName) {
        links.push({
            name: collectionName,
            category: 'Saga',
            url: `stremio:///search?search=${encodeURIComponent(collectionName)}`
        });
    }

    if (!isMovie) {
        pushSearchLinks(links, sources.networks, 'Network');
    }

    const imdbId = typeof sources.imdb_id === 'string' ? sources.imdb_id.trim() : '';
    if (imdbId.startsWith('tt')) {
        links.push({
            name: 'IMDb',
            category: 'ID Esterni',
            url: `https://www.imdb.com/title/${imdbId}`
        });
    }

    return links.length > 0 ? links : undefined;
}

/**
 * Proietta `trailers` (`[{ source, type, name? }]`) in `trailerStreams` (`[{ name, ytId }]`) (Q7).
 */
function deriveTrailerStreams(trailers) {
    if (!Array.isArray(trailers) || trailers.length === 0) return undefined;
    const streams = [];
    for (const t of trailers) {
        if (!t || !t.source) continue;
        streams.push({
            name: t.name || t.title || t.type || 'Trailer',
            ytId: String(t.source)
        });
    }
    return streams.length > 0 ? streams : undefined;
}

module.exports = {
    COUNTRY_TIMEZONES,
    ENDED_STATUSES,
    ONGOING_STATUSES,
    formatDateIso,
    extractYear,
    computeSeriesReleaseInfo,
    computeHasScheduledVideos,
    computeMetaReleased,
    resolveOriginTimezone,
    computeEpisodeReleased,
    buildMetaLinks,
    deriveTrailerStreams
};
