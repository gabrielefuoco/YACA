const crypto = require('crypto');
const { modiAbilitati, leggiModoAttivo, derivaLeve, selettoriDaLeve } = require('../profile/modo');
const { statoCataloghiModo } = require('../profile/cataloghiDefault');

const FINGERPRINT_SCHEMA_VERSION = 1;

function normalizeForJson(value) {
    if (value === undefined) return null;
    if (value === null || typeof value !== 'object') return value;

    if (value instanceof Date) return value.toISOString();
    if (Array.isArray(value)) return value.map(normalizeForJson);

    return Object.keys(value)
        .sort()
        .reduce((result, key) => {
            result[key] = normalizeForJson(value[key]);
            return result;
        }, {});
}

/**
 * Projects only fields that are persisted in AddonConfig and affect the
 * public manifest. Secrets, DNA, scoring weights and catalog query filters are
 * intentionally excluded.
 */
function projectManifestCatalog(catalog) {
    if (!catalog || typeof catalog !== 'object') {
        return {
            id: null,
            name: null,
            type: null,
            isAnime: null
        };
    }

    return {
        id: catalog.id ?? null,
        name: catalog.name ?? null,
        type: catalog.type ?? null,
        isAnime: typeof catalog.isAnime === 'boolean' ? catalog.isAnime : null
    };
}

function projectManifestShelf(shelf) {
    if (!shelf || typeof shelf !== 'object') {
        return {
            id: null,
            name: null
        };
    }
    return {
        id: shelf.catalog_id || shelf.id || null,
        name: shelf.nome_display || shelf.nome || shelf.name || shelf.label || null
    };
}

function projectManifestProfile(profile, fallbackShelves = null, leve = null) {
    const rawUiState = profile?.uiState || profile?.raw_ui_state || {};
    // Con le modalità accese i selettori NON sono un dato del profilo: si derivano dalla
    // modalità. Proiettare quelli salvati faceva cambiare l'impronta al variare di un campo
    // che il serving non legge — una risincronizzazione dichiarata per niente.
    const typeSelectors = leve
        ? selettoriDaLeve(leve)
        : (profile?.settings?.typeSelectors || {});

    let rawShelves = profile?.shelves || profile?.scaffali;
    if (!rawShelves && profile?.id) {
        try {
            const { getCachedProfileShelves } = require('../pool');
            rawShelves = getCachedProfileShelves(profile.id);
        } catch (_) {}
    }
    if (!rawShelves && fallbackShelves) {
        rawShelves = fallbackShelves;
    }

    return {
        id: profile?.id ?? null,
        name: profile?.name ?? null,
        selectedPresets: Array.isArray(rawUiState.selectedPresets)
            ? rawUiState.selectedPresets.map(presetId => String(presetId))
            : null,
        catalogOrder: Array.isArray(rawUiState.catalogOrder)
            ? rawUiState.catalogOrder.map(catalogId => String(catalogId))
            : [],
        catalogs: Array.isArray(profile?.catalogs)
            ? profile.catalogs.map(projectManifestCatalog)
            : [],
        shelves: Array.isArray(rawShelves)
            ? rawShelves.map(projectManifestShelf)
            : [],
        typeSelectors: {
            film: Boolean(typeSelectors.film),
            serie: Boolean(typeSelectors.serie),
            anime: typeSelectors.anime || null
        },
        kidsMode: leve ? Boolean(leve.kids) : Boolean(profile?.settings?.kidsMode)
    };
}

function getEffectiveActiveProfileId(userConfig) {
    const profiles = Array.isArray(userConfig?.profiles) ? userConfig.profiles : [];
    const configuredId = userConfig?.activeProfileId || userConfig?.config?.activeProfileId || 'global';
    const configuredProfileExists = profiles.some(profile => profile?.id === configuredId);

    if (configuredProfileExists) return String(configuredId);
    const firstProfileId = profiles[0]?.id;
    return firstProfileId !== null && firstProfileId !== undefined
        ? String(firstProfileId)
        : 'global';
}


/**
 * La forma di un extra di catalogo, ridotta a nome + opzioni: è ciò che l'utente
 * vede come menu e ciò che, se cambia, obbliga Stremio a ricaricare il manifest.
 */
function projectExtra(extra) {
    if (!Array.isArray(extra)) return [];
    return extra.map(e => ({
        name: String(e?.name ?? ''),
        options: Array.isArray(e?.options) ? e.options.map(String) : null
    }));
}

function getHeroCatalogs() {
    try {
        const { buildManifest } = require('./manifest');
        if (typeof buildManifest === 'function') {
            const manifest = buildManifest({});
            if (manifest && Array.isArray(manifest.catalogs)) {
                // TUTTI i cataloghi definiti dal codice (standard + hero): una firma che
                // coprisse solo gli hero non rileverebbe cambi ai cataloghi standard
                // (ricerca/watchlist), lasciando Stremio disallineato dopo il deploy.
                const definedCatalogs = manifest.catalogs;
                if (definedCatalogs.length > 0) {
                    return definedCatalogs.map(c => ({
                        id: c.id,
                        type: c.type,
                        name: c.name,
                        extra: projectExtra(c.extra)
                    }));
                }
            }
        }
    } catch (err) {
        console.warn('[Fingerprint] manifest non costruibile:', err?.message || err);
    }
    // Nessun elenco di riserva: `DEFAULT_HERO_CATALOGS` era una lista di venti cataloghi
    // che il manifest non dichiara più (`yaca_mondi_*`, `yaca_passo_fuori_*`, …). Un
    // ripiego che finge un contenuto è peggio di un elenco vuoto, che almeno è vero.
    return [];
}

function getPresetDefinitions() {
    try {
        const { getPresets } = require('../catalog/presets');
        if (typeof getPresets === 'function') {
            const presets = getPresets();
            if (Array.isArray(presets)) {
                return presets.map(p => ({
                    id: String(p.id),
                    name: String(p.name || ''),
                    type: String(p.type || '')
                }));
            }
        }
    } catch (_) {}
    return [];
}

/**
 * Builds a deterministic hash of the code-level manifest definitions:
 * the hero catalogs declared in buildManifest and relevant fields of presets in presets.js.
 */
/**
 * La forma degli extra dei cataloghi preset (`sortBy` + `lingua` + `skip`).
 *
 * Serve perché `buildManifest({})` non contiene nessun preset: senza questa sonda,
 * aggiungere un'opzione al menu non cambierebbe la firma, `configVersion` non si
 * muoverebbe e Stremio continuerebbe a usare il manifest vecchio — la stessa classe
 * di guasto del 27/11/2026 su `searchExtra`, ma sui menu invece che sulle risorse.
 */
function getPresetExtraShape() {
    try {
        const { getCatalogExtra } = require('./manifest');
        if (typeof getCatalogExtra === 'function') {
            return projectExtra(getCatalogExtra({ id: 'preset_fingerprint_probe', type: 'movie' }));
        }
    } catch (err) {
        console.warn('[Fingerprint] extra dei preset non leggibili:', err?.message || err);
    }
    return [];
}

function buildManifestDefinitionsSignature() {
    const rawHeroes = getHeroCatalogs();
    const heroes = rawHeroes.map(c => ({
        id: String(c?.id ?? ''),
        name: String(c?.name ?? ''),
        type: String(c?.type ?? ''),
        extra: c?.extra ?? []
    }));

    const rawPresets = getPresetDefinitions();
    const presets = rawPresets.map(p => ({
        id: String(p?.id ?? ''),
        name: String(p?.name ?? ''),
        type: String(p?.type ?? '')
    }));

    const presetExtra = getPresetExtraShape();

    const canonicalJson = JSON.stringify(normalizeForJson({ heroes, presets, presetExtra }));
    return crypto.createHash('sha256').update(canonicalJson).digest('hex').slice(0, 16);
}

/**
 * Builds a deterministic hash of the persisted configuration that determines
 * the Stremio manifest. Object key order is ignored, while array order is
 * preserved because it determines catalog ordering in the manifest.
 *
 * @param {object} userConfig normalized user config or raw AddonConfig data
 * @param {object} [options] optional overrides for testing definitions signature
 * @returns {string} SHA-256 fingerprint
 */
function buildManifestFingerprint(userConfig = {}, options = {}) {
    const profiles = Array.isArray(userConfig.profiles)
        ? userConfig.profiles
        : [];

    const definitionsSignature = buildManifestDefinitionsSignature();

    const activeProfileId = getEffectiveActiveProfileId(userConfig);
    const rootShelves = options.shelves
        || options.scaffali
        || userConfig.shelves
        || userConfig.scaffali
        || null;

    const fingerprintInput = {
        schemaVersion: `${FINGERPRINT_SCHEMA_VERSION}:${definitionsSignature}`,
        definitionsSignature,
        activeProfileId,
        // Profile order is not part of the manifest. Catalog order below is.
        profiles: profiles
            .map(p => {
                const isCurrentActive = p && String(p.id) === String(activeProfileId);
                const fallback = isCurrentActive ? rootShelves : null;
                const leve = modiAbilitati() ? derivaLeve(leggiModoAttivo(userConfig)) : null;
                return projectManifestProfile(p, fallback, leve);
            })
            .sort((a, b) => {
                const aId = String(a.id);
                const bId = String(b.id);
                return aId < bId ? -1 : (aId > bId ? 1 : 0);
            }),
        customCatalogs: Array.isArray(userConfig.customCatalogs)
            ? userConfig.customCatalogs.map(projectManifestCatalog)
            : []
    };

    // Ticket 04: la modalità attiva entra nell'impronta, altrimenti il cambio non
    // bussa mai a `configVersion` e Stremio non vede il nuovo manifest. Con il
    // flag spento l'oggetto è identico a prima (l'impronta non cambia).
    if (modiAbilitati()) {
        const activeModo = leggiModoAttivo(userConfig);
        fingerprintInput.activeModo = activeModo;
        const activeProfile = profiles.find(p => p && String(p.id) === String(activeProfileId));
        const shelvesList = rootShelves || activeProfile?.shelves || activeProfile?.scaffali || [];
        // L'elenco attivo EFFETTIVO del modo: la chiave assente (seed di default)
        // e un array vuoto (niente attivo) danno manifest diversi e devono battere
        // su `configVersion` in modo diverso.
        const stato = statoCataloghiModo({
            userConfig,
            modo: activeModo,
            profile: activeProfile,
            shelves: shelvesList,
            leve: derivaLeve(activeModo)
        });
        fingerprintInput.cataloghi = stato.voci.map(voce => ({ id: voce.id, ordine: voce.ordine }));
        fingerprintInput.cataloghiEspliciti = stato.esplicito;
    }

    const canonicalJson = JSON.stringify(normalizeForJson(fingerprintInput));
    return crypto.createHash('sha256').update(canonicalJson).digest('hex');
}

module.exports = {
    FINGERPRINT_SCHEMA_VERSION,
    buildManifestDefinitionsSignature,
    buildManifestFingerprint
};
