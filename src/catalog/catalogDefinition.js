/**
 * src/catalog/catalogDefinition.js
 *
 * Definizione canonica, risoluzione e calcolo chiavi di cache per i cataloghi (Ticket 41 - Serving su moduli).
 */

const { getPresets } = require('./presets');

const BADGE_CATALOG_VERSION = 24;

/**
 * Serializza la definizione di un catalogo in forma canonica: chiavi ordinate,
 * array nel loro ordine. Due definizioni equivalenti producono la stessa stringa,
 * arrivino da un preset, da Mongo o da un oggetto inline.
 */
function canonicalCatalogDefinition(definition) {
    const value = definition && typeof definition.toObject === 'function'
        ? definition.toObject()
        : definition;

    if (value === null || typeof value !== 'object') {
        const json = JSON.stringify(value);
        return json === undefined ? 'null' : json;
    }
    if (value instanceof Date) return JSON.stringify(value.toISOString());
    if (Array.isArray(value)) return `[${value.map(canonicalCatalogDefinition).join(',')}]`;

    const entries = Object.keys(value)
        .filter(key => key !== '_id' && key !== '__v')
        .sort()
        .map(key => `${JSON.stringify(key)}:${canonicalCatalogDefinition(value[key])}`);
    return `{${entries.join(',')}}`;
}

/**
 * Risolve la definizione del catalogo richiesto: prima i preset di codice, poi i
 * cataloghi del profilo attivo, infine i custom.
 */
function resolveCatalogDefinition(id, userConfig, baseId) {
    if (baseId === 'yaca_search_history') return null;

    const fromPresets = getPresets().find(p => p.id === baseId || p.id === id);
    if (fromPresets) return fromPresets;

    // `profile.catalogs` è la lista dei cataloghi ATTIVI (id + ordine), non una raccolta di
    // definizioni: le definizioni vivono nei preset, fra le creazioni dell'account o negli
    // scaffali del grafo. Cercarle qui restituiva la voce della whitelist (senza nome né
    // tipo) al posto del catalogo vero.
    const activeProfile = userConfig?.profiles?.find(p => p.id === userConfig.activeProfileId);
    if (userConfig?.customCatalogs) {
        const fromCustom = userConfig.customCatalogs.find(c => c.id === id);
        if (fromCustom) return fromCustom;
    }

    // Scaffali dinamici del profilo (V45): risolve l'identità del catalogo generato
    const { getCachedProfileShelves } = require('../pool');
    const shelvesList = userConfig?.shelves
        || userConfig?.scaffali
        || activeProfile?.shelves
        || activeProfile?.scaffali
        || (activeProfile?.id ? getCachedProfileShelves(activeProfile.id) : null)
        || (userConfig?.userId ? getCachedProfileShelves(userConfig.userId) : null);
    if (Array.isArray(shelvesList)) {
        const shelf = shelvesList.find(s => (s.catalog_id === id || s.catalog_id === baseId || s.id === id || s.id === baseId));
        if (shelf) {
            return {
                id: shelf.catalog_id || shelf.id,
                name: shelf.nome || shelf.name || shelf.label || 'Scaffale',
                type: shelf.medium === 'tv' ? 'series' : (shelf.medium || shelf.type || 'movie'),
                extra: [{ name: 'skip' }]
            };
        }
    }

    return null;
}

let _presetIdsCache = null;
function getPresetIds() {
    if (!_presetIdsCache) {
        _presetIdsCache = new Set(getPresets().map(p => p.id));
    }
    return _presetIdsCache;
}

function buildCatalogDesc({
    id,
    baseId,
    type,
    extra,
    directFilters,
    skip,
    catalogMeta,
    userConfig,
    activeProfileSettings,
    badgeVersion = BADGE_CATALOG_VERSION,
    graphVersions,
    istantanea,
    ttl
} = {}) {
    const presetIds = getPresetIds();
    const condiviso = presetIds.has(baseId);
    const { isHeroCatalogId } = require('./registry');
    const isHero = isHeroCatalogId(id) || isHeroCatalogId(baseId);
    // Le versioni del grafo le porta il CHIAMANTE: il catalogo è un tipo e non conosce i client di rete
    // (decisione 29). Se mancano su una riga hero lo diciamo invece di tacere: senza di esse la chiave
    // non si invalida quando il grafo cambia ricetta, ed è la classe di guasto del 19/10/2026.
    if (isHero && graphVersions === undefined) {
        console.warn('[catalogDefinition] Chiave di una riga hero senza graphVersions: la cache non si invaliderà al cambio di ricetta.');
    }

    return {
        nome: 'catalog_page',
        versione: badgeVersion,
        dipendenze: {
            varia: {
                id,
                baseId,
                type,
                extra,
                directFilters,
                skip,
                catalogMeta,
                utente: condiviso ? null : userConfig?.userId,
                profilo: condiviso ? null : userConfig?.activeProfileId,
                kids: activeProfileSettings?.kidsMode,
                selettori: activeProfileSettings?.typeSelectors,
                landscape: Boolean(activeProfileSettings?.isLandscapeEnabled),
                ...(activeProfileSettings?.sliders ? { slider: activeProfileSettings.sliders } : {}),
                ...(activeProfileSettings?.onlyIta ? { onlyIta: true } : {}),
                // Ticket 17: una nuova istantanea cambia la chiave della pagina servita,
                // così il catalogo non resta fermo sulla home compilata prima.
                ...(istantanea ? { istantanea: String(istantanea) } : {}),
                condiviso
            },
            invalida: {
                badgeVersion,
                catalogDef: canonicalCatalogDefinition(catalogMeta),
                ...(isHero && graphVersions?.artefatto ? { artefatto: graphVersions.artefatto } : {}),
                ...(isHero && graphVersions?.ricetta ? { ricetta: graphVersions.ricetta } : {})
            }
        },
        ...(ttl !== undefined ? { ttl } : {})
    };
}

module.exports = {
    BADGE_CATALOG_VERSION,
    canonicalCatalogDefinition,
    resolveCatalogDefinition,
    buildCatalogDesc,
    getPresetIds
};
