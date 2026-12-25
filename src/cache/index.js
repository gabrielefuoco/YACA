const crypto = require('crypto');
const CacheManager = require('./CacheManager');
const cacheInstances = require('./cacheInstances');
const redisClient = require('./redisClient');
const { generateRequestHash } = require('./requestHash');

const finalMetaCache = new CacheManager('final_meta_cache', { ramMax: 300, ramTtlMs: 3600000 });
const defaultCache = new CacheManager('default_cache', { ramMax: 100, ramTtlMs: 300000 });

function hashObject(obj) {
    const keys = Object.keys(obj).sort();
    const sorted = {};
    for (const k of keys) {
        if (obj[k] !== undefined) sorted[k] = obj[k];
    }
    return crypto.createHash('md5').update(JSON.stringify(sorted)).digest('hex').slice(0, 12);
}

function getCacheInstanceForNome(nome) {
    switch (nome) {
        case 'heroes':
        case 'hero':
        case 'recommendations':
        case 'recommendation':
            return cacheInstances.hybridRecommendationsCache;
        case 'catalog_page':
        case 'catalog':
        case 'tmdb_catalog':
            return cacheInstances.catalogRequestCache;
        case 'meta':
        case 'meta_v2':
        case 'meta_v3':
        case 'final_meta':
            return finalMetaCache;
        default:
            return defaultCache;
    }
}

/** Tipo, TTL di default e id grezzo condivisi tra le generazioni della cache schede. */
function metaDefaults(varia) {
    const mediaType = varia.type || 'movie';
    const defaultTtl = mediaType === 'movie'
        ? 14 * 24 * 60 * 60 * 1000  // 14 giorni per i film
        : 6 * 60 * 60 * 1000;       // 6 ore per le serie
    const rawId = varia.id ?? varia.tmdbId ?? '';
    return { mediaType, defaultTtl, rawId };
}

/**
 * Deriva la chiave di cache e il TTL a partire dalla descrizione di una risorsa.
 * 
 * La descrizione ha la forma:
 * {
 *   nome: string,             // es. 'heroes', 'recommendations', 'catalog_page', 'meta'
 *   versione?: number|string, // es. 14, 24 - campo di invalidazione strutturale
 *   dipendenze: {
 *     varia?: object,         // ciò che varia: crea chiavi DIVERSE (profilo, kids, media, selettori...)
 *     invalida?: object       // ciò che invalida: rende VECCHIA la voce (versione, artefatto, ricetta...)
 *   },
 *   ttl?: number              // TTL esplicito della voce in millisecondi
 * }
 *
 * @param {object} descrizione
 * @returns {{ chiave: string, ttl: number, instance: CacheManager }}
 */
function deriva(descrizione) {
    if (typeof descrizione === 'string') {
        throw new TypeError('Il modulo cache accetta solo una descrizione { nome, ... }, mai una chiave stringa');
    }
    if (!descrizione || typeof descrizione !== 'object') {
        throw new TypeError('La descrizione della cache deve essere un oggetto { nome, versione, dipendenze, ttl }');
    }
    if (!descrizione.nome || typeof descrizione.nome !== 'string') {
        throw new Error('La descrizione della cache deve includere il campo "nome"');
    }

    const { nome, versione, ttl } = descrizione;

    // Separa dipendenze che variano e che invalidano
    const dip = descrizione.dipendenze || {};
    const varia = dip.varia !== undefined ? (dip.varia || {}) : dip;
    const invalida = {
        ...(dip.invalida || {}),
        ...(versione !== undefined ? { versione } : {})
    };

    let chiave;
    let defaultTtl;

    switch (nome) {
        case 'heroes':
        case 'hero': {
            defaultTtl = 7 * 24 * 60 * 60 * 1000; // 7 giorni
            const utente = varia.utente ?? varia.userId ?? '';
            const profilo = varia.profilo ?? varia.context ?? 'global';
            const media = varia.media ?? varia.mediaType ?? 'movie';
            const kids = Boolean(varia.kids ?? varia.kidsMode);
            const selettori = varia.selettori ?? varia.typeSelectors ?? null;

            // Invalidazione: versione strutturale + artefatto e ricetta del motore
            const vRaw = invalida.versione ?? versione ?? 14;
            const vNorm = String(vRaw).startsWith('v') ? String(vRaw) : `v${vRaw}`;
            const artefatto = invalida.artefatto ?? varia.artefatto ?? varia.graphVersions?.artefatto;
            const ricetta = invalida.ricetta ?? varia.ricetta ?? varia.graphVersions?.ricetta;
            const gSuffix = artefatto
                ? `_art_${artefatto}${ricetta ? `_ric_${ricetta}` : ''}`
                : '';

            // Variazione: kids, anime e slider
            const kidsSuffix = kids ? '_kids' : '';
            const animeSuffix = selettori?.anime ? `_a_${selettori.anime}` : '';
            const sl = varia.slider ?? varia.sliders;
            let sliderSuffix = '';
            // I cursori vivi sono due: tonalità e notorietà. `largo`/`lontano` non esistono più.
            if (sl && typeof sl === 'object') {
                const tonalita = Number(sl.tonalita ?? sl.cozy ?? 0);
                const notorieta = Number(sl.notorieta ?? sl.canone ?? 0);
                if (tonalita !== 0 || notorieta !== 0) {
                    sliderSuffix = `_sl_${tonalita}_${notorieta}`;
                }
            }


            // Inclusione identità scaffali (catalog_id + nome): se cambiano gli interessi o i cluster
            // del profilo, la chiave si invalida immediatamente e l'utente non eredita il vecchio feed.
            const shelvesList = invalida.shelves ?? invalida.scaffali ?? varia.shelves ?? varia.scaffali;
            let shelvesSuffix = '';
            if (Array.isArray(shelvesList) && shelvesList.length > 0) {
                const shelfSig = shelvesList
                    .map(s => `${s.catalog_id || s.id || ''}:${s.nome || s.name || ''}`)
                    .sort()
                    .join('|');
                shelvesSuffix = `_sh_${crypto.createHash('md5').update(shelfSig).digest('hex').slice(0, 8)}`;
            }

            // Ticket 16: l'id dell'istantanea viva entra nella chiave solo quando esiste
            // (il chiamante lo passa solo con `AGENT_API=on`). Senza, la chiave di oggi
            // resta identica byte per byte.
            const istantanea = varia.istantanea ?? invalida.istantanea;
            const istSuffix = istantanea ? `_ist_${String(istantanea)}` : '';

            chiave = `${utente}_${profilo}_heroes_${vNorm}${gSuffix}_${media}${kidsSuffix}${animeSuffix}${sliderSuffix}${istSuffix}${shelvesSuffix}`;
            break;
        }

        case 'recommendations':
        case 'recommendation': {
            defaultTtl = 7 * 24 * 60 * 60 * 1000; // 7 giorni
            const utente = varia.utente ?? varia.userId ?? '';
            const profilo = varia.profilo ?? varia.context ?? 'global';
            const catalogo = varia.catalogo ?? varia.catalogId ?? '';
            const kids = Boolean(varia.kids ?? varia.kidsMode);
            const selettori = varia.selettori ?? varia.typeSelectors ?? null;

            // LA VERSIONE E IL MEDIA ENTRANO NELLA CHIAVE. La revisione del 17/10/2026 ha trovato che
            // qui mancavano: senza, alzare la versione NON invalidava niente e i film si
            // sovrapponevano alle serie per lo stesso catalogo — una collisione silenziosa, che e'
            // esattamente la trappola che questo modulo esiste per rendere impossibile.
            const vRaw = invalida.versione ?? versione ?? 14;
            const vNorm = String(vRaw).startsWith('v') ? String(vRaw) : `v${vRaw}`;
            const artefatto = invalida.artefatto ?? varia.artefatto ?? varia.graphVersions?.artefatto;
            const ricetta = invalida.ricetta ?? varia.ricetta ?? varia.graphVersions?.ricetta;
            const gSuffix = artefatto
                ? `_art_${artefatto}${ricetta ? `_ric_${ricetta}` : ''}`
                : '';
            const media = varia.media ?? varia.mediaType ?? '';

            const kidsSuffix = kids ? '_kids' : '';
            const animeSuffix = selettori?.anime ? `_a_${selettori.anime}` : '';
            const slRec = varia.slider ?? varia.sliders;
            let sliderSuffixRec = '';
            // I cursori vivi sono due: tonalità e notorietà. `largo`/`lontano` non esistono più.
            if (slRec && typeof slRec === 'object') {
                const tonalita = Number(slRec.tonalita ?? slRec.cozy ?? 0);
                const notorieta = Number(slRec.notorieta ?? slRec.canone ?? 0);
                if (tonalita !== 0 || notorieta !== 0) {
                    sliderSuffixRec = `_sl_${tonalita}_${notorieta}`;
                }
            }

            const shelvesListRec = invalida.shelves ?? invalida.scaffali ?? varia.shelves ?? varia.scaffali;
            let shelvesSuffixRec = '';
            if (Array.isArray(shelvesListRec) && shelvesListRec.length > 0) {
                const shelfSig = shelvesListRec
                    .map(s => `${s.catalog_id || s.id || ''}:${s.nome || s.name || ''}`)
                    .sort()
                    .join('|');
                shelvesSuffixRec = `_sh_${crypto.createHash('md5').update(shelfSig).digest('hex').slice(0, 8)}`;
            }

            chiave = `${utente}_${profilo}_${catalogo}_${vNorm}${gSuffix}_${media}${kidsSuffix}${animeSuffix}${sliderSuffixRec}${shelvesSuffixRec}`;
            break;
        }

        case 'catalog_page':
        case 'catalog':
        case 'tmdb_catalog': {
            defaultTtl = 14 * 24 * 60 * 60 * 1000; // 14 giorni
            const id = varia.id;
            const skip = varia.skip || 0;
            const type = varia.type || 'movie';

            const condiviso = Boolean(varia.condiviso);
            const user = condiviso ? undefined : (varia.utente ?? varia.userId);
            const profile = condiviso ? undefined : (varia.profilo ?? varia.activeProfileId);

            const badgeV = invalida.badgeVersion ?? invalida.versione ?? versione ?? 24;
            const catalogDef = invalida.catalogDef;
            const slCat = varia.slider ?? varia.sliders;
            const artefatto = invalida.artefatto ?? varia.artefatto ?? varia.graphVersions?.artefatto;
            const ricetta = invalida.ricetta ?? varia.ricetta ?? varia.graphVersions?.ricetta;

            const params = {
                type,
                extra: varia.extra,
                directFilters: varia.directFilters,
                kidsMode: varia.kids ?? varia.kidsMode,
                typeSelectors: varia.selettori ?? varia.typeSelectors,
                catalogDef,
                ...(condiviso ? {} : { user, profile }),
                landscape: Boolean(varia.landscape),
                ...(slCat ? { slider: slCat } : {}),
                ...(varia.onlyIta ? { onlyIta: true } : {}),
                ...(varia.istantanea ? { istantanea: String(varia.istantanea) } : {}),
                badgeV,
                ...(artefatto ? { artefatto } : {}),
                ...(ricetta ? { ricetta } : {})
            };

            chiave = generateRequestHash(id, params, skip, type);
            break;
        }

        case 'meta':
        case 'final_meta': {
            const { mediaType, defaultTtl: metaTtl, rawId } = metaDefaults(varia);
            defaultTtl = metaTtl;
            chiave = `meta_${rawId}_${mediaType}`;
            break;
        }

        case 'meta_v2':
        case 'meta_v3': {
            // Chiave leggibile e istanza dedicata (evita il ramo default con hash md5).
            const { mediaType, defaultTtl: metaTtl, rawId } = metaDefaults(varia);
            defaultTtl = metaTtl;
            // L'id normalizzato evita voci duplicate per lo stesso titolo (`46296` vs `tmdb:46296`).
            const id = String(rawId).replace(/^tmdb:/i, '');
            chiave = `${nome}_${id}_${mediaType}`;
            break;
        }

        default: {
            defaultTtl = 24 * 60 * 60 * 1000;
            const vRaw = invalida.versione ?? versione;
            const vPart = vRaw !== undefined ? `:v${vRaw}` : '';
            const invPart = Object.keys(invalida).length > 0 ? `:${hashObject(invalida)}` : '';
            const varPart = Object.keys(varia).length > 0 ? `:${hashObject(varia)}` : '';
            chiave = `${nome}${vPart}${invPart}${varPart}`;
            break;
        }
    }

    const effectiveTtl = typeof ttl === 'number' ? ttl : defaultTtl;
    const instance = getCacheInstanceForNome(nome);

    return {
        chiave,
        ttl: effectiveTtl,
        instance
    };
}

/**
 * Legge una risorsa dalla cache a partire dalla sua descrizione.
 * 
 * Se viene fornito `costruttore`, in caso di miss lo esegue per calcolare il valore fresco e
 * memorizzarlo (in caso di errore del costruttore, serve l'eventuale copia stale se ancora in finestra).
 * Se `costruttore` non è una funzione, restituisce l'oggetto { value, status, chiave, ttl }
 * (e `staleValue` quando `options.includeStale` è true ed esiste una copia scaduta valida).
 *
 * @param {object} descrizione
 * @param {Function} [costruttore]
 * @param {object} [options]
 */
async function leggi(descrizione, costruttore, options = {}) {
    const derived = deriva(descrizione);
    const instance = options.instance || derived.instance;
    const chiave = derived.chiave;
    const ttl = options.ttl !== undefined ? options.ttl : derived.ttl;

    // Se non è fornito un costruttore, restituisce lo stato della cache { value, status }
    if (typeof costruttore !== 'function') {
        const res = options.includeStale
            ? await instance.getWithStatus(chiave, { includeStale: true })
            : await instance.getWithStatus(chiave);
        const out = { value: res.value, status: res.status, chiave, ttl };
        if (options.includeStale && res.staleValue !== undefined) {
            out.staleValue = res.staleValue;
        }
        return out;
    }

    // Se è fornito un costruttore, delega a getOrFetch dell'istanza
    return instance.getOrFetch(chiave, costruttore, ttl);
}

/**
 * Scrive un valore in cache a partire dalla descrizione della risorsa.
 *
 * @param {object} descrizione
 * @param {*} valore
 * @param {object} [options]
 * @returns {Promise<{ chiave: string, ttl: number }>}
 */
async function scrivi(descrizione, valore, options = {}) {
    const derived = deriva(descrizione);
    const instance = options.instance || derived.instance;
    const chiave = derived.chiave;
    const ttl = options.ttl !== undefined ? options.ttl : derived.ttl;

    await instance.set(chiave, valore, ttl);
    return { chiave, ttl };
}

/**
 * Rimuove una voce di cache corrispondente alla descrizione.
 *
 * @param {object} descrizione
 * @param {object} [options]
 * @returns {Promise<{ chiave: string }>}
 */
async function cancella(descrizione, options = {}) {
    const derived = deriva(descrizione);
    const instance = options.instance || derived.instance;
    await instance.delete(derived.chiave);
    return { chiave: derived.chiave };
}

/**
 * Associa una chiave di catalogo cacheata all'account per permettere invalidazione mirata (Q24).
 */
async function registraChiaveCatalogoUtente(userId, chiave, ttlMs = null) {
    if (!userId || !chiave) return;
    await cacheInstances.catalogRequestCache.trackKeyForUser(userId, chiave, ttlMs);
}

/**
 * Invalida tutte le pagine di catalogo in cache associate all'account (Q24).
 */
async function invalidaCataloghiUtente(userId) {
    if (!userId) return 0;
    return cacheInstances.catalogRequestCache.invalidateUserKeys(userId);
}

module.exports = {
    leggi,
    scrivi,
    cancella,
    deriva,
    registraChiaveCatalogoUtente,
    invalidaCataloghiUtente,
    finalMetaCache,
    CacheManager,
    cacheInstances,
    redisClient
};
