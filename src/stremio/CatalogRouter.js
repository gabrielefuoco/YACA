/**
 * src/stremio/CatalogRouter.js
 *
 * IL DISPATCHER DEI CATALOGHI (Consumatore del Registro delle Fonti).
 *
 * Confine architetturale (Ticket 22):
 * Il servire non possiede più i singoli provider né importa le sei fonti una a una.
 * Consulta il REGISTRO DELLE FONTI (src/ricerca/registry.js) che dichiara il contratto
 * di ciascun provider e invoca source.serveCatalog(context).
 */

const { findSourceForCatalog } = require('../ricerca/registry');
const { getPresets } = require('../catalog/presets');

const PRESET_PAGE_SIZE = 20;

/**
 * Serve un catalogo manuale (`source: 'manuale'`) leggendo direttamente dall'indice
 * i soli titoli scelti dall'utente, nell'ordine dichiarato, senza passare dal motore
 * né alterare il registro contrattualizzato delle sei fonti.
 */
/**
 * Conformità del contenuto di un catalogo manuale alle leve del profilo (handoff v8 §2):
 * stessa regola degli altri cataloghi — politica anime, bambini, medium.
 */
function metaConformeAlProfilo(meta, riga, leve) {
    if (!leve) return true;
    if (leve.medium && (meta.type === 'movie' || meta.type === 'series') && meta.type !== leve.medium) return false;
    if (leve.kids) {
        try {
            const { isItemInappropriateForKids } = require('../catalog/kidsModeFilters');
            if (isItemInappropriateForKids(meta)) return false;
        } catch (_err) { /* senza filtro kids si lascia passare */ }
    }
    if (leve.anime === 'only' || leve.anime === 'exclude') {
        let anime = meta.anime === true || meta.is_anime === true;
        if (!anime) {
            try {
                const store = require('../anime/mapping');
                anime = store.statoAnime(Number(meta.id?.replace(/^.*:/, '')), meta.type === 'series' ? 'tv' : 'movie') === 'si';
            } catch (_err) { /* mappatura assente */ }
        }
        if (!anime) {
            const generi = Array.isArray(riga?.genres) ? riga.genres : String(riga?.genres || '').split(',');
            const haAnimazione = generi.some(g => Number(g) === 16 || /animation|animazione/i.test(String(g)));
            anime = haAnimazione && String(riga?.original_language || '').toLowerCase() === 'ja';
        }
        if (leve.anime === 'exclude' && anime) return false;
        if (leve.anime === 'only' && !anime) return false;
    }
    return true;
}

async function leveProfiloDaConfig(userConfig) {
    if (!userConfig) return null;
    try {
        const { contestoDi, risolviProfiloAttivo } = require('../profile');
        const profileId = userConfig?.context?.profileId || risolviProfiloAttivo({ userConfig });
        const contesto = await contestoDi({ userId: userConfig?.userId, profileId, user: userConfig });
        return contesto?.leve || null;
    } catch (_err) {
        return null;
    }
}

async function serveCatalogoManuale(catalogMeta, skip = 0, userConfig = null) {
    const titoli = Array.isArray(catalogMeta?.titoli) ? catalogMeta.titoli : [];
    const indice = require('../indice');
    const leve = await leveProfiloDaConfig(userConfig);
    const serveFiltro = Boolean(leve && (leve.kids || leve.anime === 'only' || leve.anime === 'exclude' || leve.medium));

    const risolte = await Promise.all(titoli.map(async (chiave) => {
        const match = typeof chiave === 'string' ? chiave.match(/^(movie|tv):([1-9]\d*)$/) : null;
        if (!match) return null;
        const isTv = match[1] === 'tv';
        const tmdbId = Number(match[2]);
        try {
            const row = await indice.getById(tmdbId, isTv ? 'tv' : 'movie');
            if (!row) return null;
            const meta = indice.mapDuckDbRowToMeta(row, !isTv);
            if (!meta) return null;
            // Id tipizzato: evita collisioni tra film e serie con lo stesso tmdbId
            // (es. `movie:1420` e `tv:1420` nello stesso catalogo manuale).
            meta.id = isTv ? `tmdb:tv:${tmdbId}` : `tmdb:movie:${tmdbId}`;
            return { meta, row };
        } catch (_err) {
            return null;
        }
    }));

    const validi = risolte.filter(Boolean);
    const filtrati = serveFiltro
        ? validi.filter(v => metaConformeAlProfilo(v.meta, v.row, leve))
        : validi;
    const offset = Math.max(0, Number(skip) || 0);
    return filtrati.slice(offset, offset + PRESET_PAGE_SIZE).map(v => v.meta);
}

/**
 * Instrada una richiesta di catalogo alla fonte deputata tramite il registro.
 */
async function routeCatalogRequest(args, userConfig, tmdbClient, tmdbApiKey, activeProfileSettings, tmdbFetchOptions, catalogMeta) {
    const { id, type, extra = {}, filters: directFilters } = args || {};
    const skip = extra.skip || 0;
    const search = extra.search || null;
    const sortBy = extra.sortBy || null;

    if (catalogMeta?.source === 'manuale' && Array.isArray(catalogMeta?.titoli)) {
        return await serveCatalogoManuale(catalogMeta, skip, userConfig);
    }

    const baseId = (id || '').startsWith('yaca_preset_') ? id.replace('yaca_preset_', '') : (id || '');
    let effectiveMeta = catalogMeta;
    if (!effectiveMeta && baseId.startsWith('preset_')) {
        const presets = getPresets();
        effectiveMeta = presets.find(p => p.id === baseId || p.id === id);
    }

    const requestContext = {
        args,
        id,
        baseId,
        type,
        skip,
        search,
        sortBy,
        userConfig,
        tmdbClient,
        tmdbApiKey,
        activeProfileSettings,
        tmdbFetchOptions,
        catalogMeta,
        effectiveMeta,
        directFilters,
        extra
    };

    const source = findSourceForCatalog(requestContext);
    if (source) {
        try {
            return await source.serveCatalog(requestContext);
        } catch (err) {
            console.error(`[CatalogRouter] Errore serveCatalog per fonte ${source.id}:`, err.message);
            return [];
        }
    }

    return [];
}

module.exports = { routeCatalogRequest, PRESET_PAGE_SIZE };
