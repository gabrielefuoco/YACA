/**
 * src/ricerca/door.js
 *
 * LA PORTA DEL MODULO RICERCA (Ticket 22).
 *
 * Firma unica: cerca({ q, tipo, contesto, cap })
 *
 * Principi di design:
 * 1. "Una porta sola": tipo opzionale (titolo, genere, keyword, persona).
 * 2. "Il caso normale non è mai un errore": restituisce sempre { items, motivi[] }.
 *    Mai un'eccezione o errore 4xx/5xx (regola Stremio STREMIO_INTERNALS.md:129).
 * 3. Degrado morbido: se una fonte è giù (TMDB, indice DuckDB, Tier 2, AI), le altre
 *    rispondono e motivi traccia la diagnosi.
 * 4. Fusione e ordinamento: da più fonti a un'unica lista ordinata e deduplicata.
 * 5. Riceve il contesto (contestoDi), non lo costruisce.
 */

const { findSourcesForSearch } = require('./registry');
const { normalizzaMedium, toTmdbId } = require('./fusione');
const { createTmdbClient } = require('../clients/tmdb');
const { elencoGeneri } = require('./generi');
const CacheManager = require('../cache/CacheManager');

const TIPI_TITOLO = new Set(['titolo', 'multi', 'movie', 'series', 'film', 'serie']);
const TIPI_GENERE = new Set(['genere', 'genre']);
const TIPI_KEYWORD = new Set(['keyword']);
const TIPI_PERSONA = new Set(['persona', 'person']);

// Cache separata da `catalogRequestCache` (i cataloghi di Stremio restano fuori dalla cache).
// Serve ad assorbire query ripetute o raffiche parallele su `/api/ricerca?tipo=titolo` senza
// ripetere scansioni DuckDB/FTS5 e chiamate TMDB: `CacheManager.getOrFetch` include anche la
// deduplicazione delle richieste in volo (singleflight).
const titleSearchCache = new CacheManager('ricerca_titolo', {
    ramMax: 300,
    ramTtlMs: 5 * 60 * 1000,
    redisTtlMs: 10 * 60 * 1000
});

// Timeout corto per la ricerca titolo interattiva: evita che una singola chiamata TMDB lenta
// (client base 20s + failover mirror) faccia scadere il batch del chiamante oltre i 10s.
const TMDB_TITLE_SEARCH_TIMEOUT_MS = 4000;

// I 19 generi vivono in un posto solo (`src/ricerca/generi.js`): la porta li mostra quando TMDB
// non risponde, il parser li riconosce, il compilatore li filtra. Tre copie divergono sempre.
const FALLBACK_GENRES = elencoGeneri();

/**
 * Normalizza un titolo per il confronto di rilevanza (minuscolo, spazi compressi, senza punteggiatura ai bordi).
 */
function normalizzaTestoTitolo(val) {
    return String(val || '')
        .toLowerCase()
        .normalize('NFD')
        .replace(/[\u0300-\u036f]/g, '')
        .replace(/[^a-z0-9]+/g, ' ')
        .trim();
}

/**
 * Estrae l'anno (YYYY) o il range già formattato da un item locale o TMDB grezzo.
 */
function estraiReleaseInfo(item) {
    if (item.releaseInfo) {
        const str = String(item.releaseInfo).trim();
        if (str) return str;
    }
    const rawDate = item.release_date || item.first_air_date || item.rawTMDB?.release_date || item.rawTMDB?.first_air_date;
    if (!rawDate) return null;
    const match = String(rawDate).match(/^(\d{4})/);
    return match ? match[1] : null;
}

/**
 * Estrae il voto numerico (0-10) se presente e finito.
 */
function estraiVoteAverage(item) {
    const candidates = [
        item.vote_average,
        item.rawTMDB?.vote_average,
        item.imdbRating !== undefined && item.imdbRating !== null ? Number(item.imdbRating) : undefined
    ];
    for (const v of candidates) {
        if (typeof v === 'number' && Number.isFinite(v)) {
            return v;
        }
    }
    return null;
}

/**
 * Converte un risultato grezzo (TMDB `/search/*`, DuckDB Tier 1, FTS5 Tier 2 o nomi appresi)
 * nella forma canonica unica richiesta per la ricerca titoli:
 *   { id: "tmdb:<id>", tmdbId: <int>, type: "movie"|"series", name, releaseInfo?, poster?, vote_average? }
 *
 * Scarta:
 * - risultati non titolo (es. `media_type: "person"` di `/search/multi`),
 * - risultati senza un `tmdbId` intero positivo valido,
 * - risultati senza un `type` risolvibile in `"movie" | "series"`.
 *
 * Non espone mai id numerici nudi né oggetti privi di `type`.
 */
function normalizzaRisultatoTitolo(item, fallbackMedium = null) {
    if (!item || typeof item !== 'object') return null;

    // TMDB `/search/multi` mescola film, serie e persone: solo movie/tv sono titoli.
    const rawMedia = item.type || item.media_type;
    const rawMediaNorm = rawMedia ? String(rawMedia).trim().toLowerCase() : '';
    if (rawMediaNorm === 'person') return null;

    const type = normalizzaMedium(rawMedia) || normalizzaMedium(fallbackMedium);
    if (!type) return null;

    const tmdbId = toTmdbId(item);
    if (!tmdbId || !Number.isInteger(tmdbId)) return null;

    const name = String(item.name || item.title || item.original_name || item.original_title || '').trim();
    if (!name) return null;

    const releaseInfo = estraiReleaseInfo(item);
    const poster = item.poster || (item.poster_path ? `https://image.tmdb.org/t/p/w500${item.poster_path}` : null);
    const voteAverage = estraiVoteAverage(item);
    const isAdult = Boolean(item.adult || item.rawTMDB?.adult);

    const out = {
        id: `tmdb:${tmdbId}`,
        tmdbId,
        type,
        name
    };
    if (releaseInfo) out.releaseInfo = releaseInfo;
    if (poster) out.poster = poster;
    if (voteAverage !== null) out.vote_average = voteAverage;

    return { item: out, adult: isAdult };
}

/**
 * Unisce due viste canoniche dello stesso `${type}:${tmdbId}` completando i campi opzionali mancanti.
 */
function arricchisciCanonico(base, extra) {
    if (!base.releaseInfo && extra.releaseInfo) base.releaseInfo = extra.releaseInfo;
    if (!base.poster && extra.poster) base.poster = extra.poster;
    if (base.vote_average === undefined && extra.vote_average !== undefined) base.vote_average = extra.vote_average;
    return base;
}

/**
 * Fonde e ordina i risultati canonici di ricerca titolo (locali + TMDB):
 * - deduplica per `${type}:${tmdbId}` (preservando film e serie omonimi con lo stesso numero);
 * - antepone le corrispondenze esatte e di prefisso sul titolo rispetto a spin-off/making-of,
 *   così `The Witcher` (71912) o `Ted Lasso` non vengono sepolti da documentari o omonimi parziali.
 */
function fondiEOrdinaTitoli(localNormalized, tmdbNormalized, query) {
    const byKey = new Map();
    const entries = [];

    const add = (entry, sourceRank) => {
        if (!entry) return;
        const key = `${entry.item.type}:${entry.item.tmdbId}`;
        const existing = byKey.get(key);
        if (existing) {
            arricchisciCanonico(existing.item, entry.item);
            if (entry.adult) existing.adult = true;
            return;
        }
        const record = {
            item: entry.item,
            adult: entry.adult,
            sourceRank,
            idx: entries.length
        };
        byKey.set(key, record);
        entries.push(record);
    };

    // TMDB `/search/multi` restituisce già film e serie ordinati per rilevanza/popolarità;
    // i locali completano e arricchiscono (e diventano l'unica fonte se TMDB non risponde).
    for (const entry of tmdbNormalized) add(entry, 0);
    for (const entry of localNormalized) add(entry, 1);

    const qNorm = normalizzaTestoTitolo(query);
    const rankMatch = (name) => {
        if (!qNorm) return 2;
        const n = normalizzaTestoTitolo(name);
        if (n === qNorm) return 0;
        if (n.startsWith(qNorm)) return 1;
        return 2;
    };

    entries.sort((a, b) => {
        const ra = rankMatch(a.item.name);
        const rb = rankMatch(b.item.name);
        if (ra !== rb) return ra - rb;
        if (a.sourceRank !== b.sourceRank) return a.sourceRank - b.sourceRank;
        return a.idx - b.idx;
    });

    return entries;
}

/**
 * Svuota la cache in memoria della ricerca titoli (utile nei test o dopo aggiornamenti indice).
 */
function clearTitleSearchCache() {
    if (titleSearchCache && titleSearchCache.lruFallback) {
        titleSearchCache.lruFallback.clear();
    }
}

/**
 * Ottiene o crea il client TMDB in sicurezza.
 */
function getSafeTmdbClient(client, apiKey) {
    if (client) return client;
    const { chiaveEffettiva } = require('../configurazione');
    const key = chiaveEffettiva({ richiesta: apiKey, servizio: 'tmdb' });
    if (!key) return null;
    try {
        return createTmdbClient(key);
    } catch (_) {
        return null;
    }
}

/**
 * Esegue la raccolta parallela da fonti locali + TMDB, normalizza la forma e fonde i risultati.
 */
async function eseguiRicercaTitolo({ query, normTipo, medium, contesto, limit, tmdbClient }) {
    const motivi = [];

    // A. Raccolta candidati dalle fonti abilitate nel registro (in parallelo con TMDB)
    const searchCtx = {
        q: query,
        tipo: normTipo,
        medium,
        contesto,
        cap: Math.max(limit, 20),
        userConfig: contesto
    };
    const sources = findSourcesForSearch(searchCtx);

    const localTask = Promise.all(sources.map(async (src) => {
        try {
            const items = await src.search(searchCtx);
            return Array.isArray(items) ? items : [];
        } catch (err) {
            motivi.push(`fonte_${src.id}_degradata: ${err.message}`);
            return [];
        }
    })).then(chunks => chunks.flat());

    // B. Raccolta candidati da TMDB in parallelo con le fonti locali
    const tmdbEndpoint = medium === 'movie'
        ? '/search/movie'
        : (medium === 'series' ? '/search/tv' : '/search/multi');
    const tmdbFallbackMedium = medium || 'movie';

    const tmdbTask = tmdbClient
        ? tmdbClient.get(tmdbEndpoint, {
            params: {
                query,
                language: 'it-IT',
                page: 1,
                include_adult: Boolean(contesto.kidsMode ? false : undefined)
            },
            timeout: TMDB_TITLE_SEARCH_TIMEOUT_MS
        }).then(response => (Array.isArray(response.data?.results) ? response.data.results : []))
            .catch(err => {
                motivi.push(`fonte_tmdb_degradata: ${err.message}`);
                return [];
            })
        : Promise.resolve([]);

    const [localRaw, tmdbRaw] = await Promise.all([localTask, tmdbTask]);

    // C. Normalizzazione alla forma unica (scarta person e id/type non validi)
    const localNormalized = localRaw
        .map(it => normalizzaRisultatoTitolo(it, medium))
        .filter(Boolean);
    const tmdbNormalized = tmdbRaw
        .map(it => normalizzaRisultatoTitolo(it, medium ? medium : tmdbFallbackMedium))
        .filter(Boolean);

    // D. Fusione medium-aware e ordinamento per rilevanza
    let entries = fondiEOrdinaTitoli(localNormalized, tmdbNormalized, query);

    // E. Filtro esplicito medium (se richiesto)
    if (medium) {
        entries = entries.filter(e => e.item.type === medium);
    }

    // F. Rispetto del contesto (es. Kids Mode): filtra PRIMA del taglio a `limit` (ticket 27).
    if (contesto.kidsMode) {
        entries = entries.filter(e => !e.adult);
    }

    return {
        items: entries.map(e => e.item),
        motivi
    };
}

/**
 * La porta del modulo ricerca.
 *
 * @param {Object} params
 * @param {string} params.q - Testo della query cercata
 * @param {string} [params.tipo] - 'titolo' | 'genere' | 'keyword' | 'persona' (default: 'titolo')
 * @param {string} [params.medium] - Filtro opzionale per titoli: 'movie' | 'series'
 * @param {Object} [params.contesto] - Contesto profilo ({ userId, kidsMode, selettoriEffettivi, slider })
 * @param {number} [params.cap=20] - Limite massimo di risultati
 * @param {string} [params.tmdbApiKey] - Chiave TMDB opzionale
 * @param {Object} [params.client] - Client TMDB opzionale
 * @returns {Promise<{ items: Array<Object>, motivi: Array<string> }>}
 */
async function cerca({
    q = '',
    tipo = 'titolo',
    medium = null,
    contesto = {},
    cap = 20,
    tmdbApiKey = null,
    client = null
} = {}) {
    const motivi = [];

    try {
        const query = String(q === null || q === undefined ? '' : q).trim();
        if (!query) {
            return { items: [], motivi: ['query_vuota'] };
        }

        const normTipo = String(tipo || 'titolo').trim().toLowerCase();
        const limit = Math.max(1, Math.min(Number(cap) || 20, 100));
        const tmdbClient = getSafeTmdbClient(client, tmdbApiKey);

        // ============================================
        // 1. TIPO: GENERE
        // ============================================
        if (TIPI_GENERE.has(normTipo)) {
            if (tmdbClient) {
                try {
                    const [movieRes, tvRes] = await Promise.all([
                        tmdbClient.get('/genre/movie/list', { params: { language: 'it-IT' } }),
                        tmdbClient.get('/genre/tv/list', { params: { language: 'it-IT' } })
                    ]);
                    const merged = [...(movieRes.data?.genres || []), ...(tvRes.data?.genres || [])];
                    const dedup = Array.from(new Map(merged.map(g => [String(g.id), g])).values());
                    const filtered = dedup.filter(g => String(g.name || '').toLowerCase().includes(query.toLowerCase()));
                    if (filtered.length === 0) motivi.push('nessun_risultato');
                    return { items: filtered.slice(0, limit), motivi };
                } catch (err) {
                    motivi.push(`fonte_tmdb_degradata: ${err.message}`);
                }
            }

            // Fallback locale generi
            const filtered = FALLBACK_GENRES.filter(g => g.name.toLowerCase().includes(query.toLowerCase()));
            if (filtered.length === 0) motivi.push('nessun_risultato');
            return { items: filtered.slice(0, limit), motivi };
        }

        // ============================================
        // 2. TIPO: KEYWORD
        // ============================================
        if (TIPI_KEYWORD.has(normTipo)) {
            if (!tmdbClient) {
                return { items: [], motivi: ['servizio_ricerca_non_disponibile'] };
            }
            try {
                const response = await tmdbClient.get('/search/keyword', { params: { query, page: 1 } });
                const results = response.data?.results || [];
                if (results.length === 0) motivi.push('nessun_risultato');
                return { items: results.slice(0, limit), motivi };
            } catch (err) {
                return { items: [], motivi: [`fonte_tmdb_degradata: ${err.message}`] };
            }
        }

        // ============================================
        // 3. TIPO: PERSONA
        // ============================================
        if (TIPI_PERSONA.has(normTipo)) {
            if (!tmdbClient) {
                return { items: [], motivi: ['servizio_ricerca_non_disponibile'] };
            }
            try {
                const response = await tmdbClient.get('/search/person', {
                    params: { query, language: 'it-IT', page: 1, include_adult: false }
                });
                const results = response.data?.results || [];
                if (results.length === 0) motivi.push('nessun_risultato');
                return { items: results.slice(0, limit), motivi };
            } catch (err) {
                return { items: [], motivi: [`fonte_tmdb_degradata: ${err.message}`] };
            }
        }

        // ============================================
        // 4. TIPO NON SUPPORTATO
        // ============================================
        if (!TIPI_TITOLO.has(normTipo)) {
            return { items: [], motivi: [`tipo_non_supportato: ${normTipo}`] };
        }

        // ============================================
        // 5. TIPO: TITOLO / MULTI (Fusione multi-fonte)
        // ============================================

        const effectiveMedium = normalizzaMedium(medium) || normalizzaMedium(normTipo);
        const run = () => eseguiRicercaTitolo({
            query,
            normTipo,
            medium: effectiveMedium,
            contesto,
            limit,
            tmdbClient
        });

        // Cache + singleflight solo quando non è passato un `client` mockato (evita interferenze
        // nei test e garantisce risposte fresche sui mock). La chiave esclude `limit` così query
        // uguali con limiti diversi condividono lo stesso risultato in cache.
        let esito;
        if (!client) {
            const cacheKey = `titolo:${effectiveMedium || 'all'}:${contesto.kidsMode ? 'k' : 'a'}:${normalizzaTestoTitolo(query) || query.toLowerCase()}`;
            esito = await titleSearchCache.getOrFetch(cacheKey, run);
        } else {
            esito = await run();
        }

        const allItems = Array.isArray(esito?.items) ? esito.items : [];
        const allMotivi = Array.isArray(esito?.motivi) ? [...esito.motivi] : [];

        if (allItems.length === 0 && !allMotivi.includes('nessun_risultato')) {
            allMotivi.push('nessun_risultato');
        }

        return {
            items: allItems.slice(0, limit),
            motivi: allMotivi
        };
    } catch (unhandledErr) {
        // La porta non solleva MAI eccezioni
        return {
            items: [],
            motivi: [`errore_imprevisto: ${unhandledErr.message || 'sconosciuto'}`]
        };
    }
}

module.exports = {
    cerca,
    normalizzaMedium,
    normalizzaRisultatoTitolo,
    clearTitleSearchCache,
    TIPI_TITOLO,
    TIPI_GENERE,
    TIPI_KEYWORD,
    TIPI_PERSONA
};
