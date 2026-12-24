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
async function serveCatalogoManuale(catalogMeta, skip = 0) {
    const titoli = Array.isArray(catalogMeta?.titoli) ? catalogMeta.titoli : [];
    const offset = Math.max(0, Number(skip) || 0);
    const pagina = titoli.slice(offset, offset + PRESET_PAGE_SIZE);
    if (pagina.length === 0) return [];

    const indice = require('../indice');
    const righe = await Promise.all(pagina.map(async (chiave) => {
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
            return meta;
        } catch (_err) {
            return null;
        }
    }));

    return righe.filter(Boolean);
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
        return await serveCatalogoManuale(catalogMeta, skip);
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
