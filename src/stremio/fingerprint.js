const crypto = require('crypto');
const { tipoDiProfilo, leveDiProfilo, selettoriDaLeve } = require('../profile/tipo');
const { statoCataloghiProfilo } = require('../profile/cataloghiDefault');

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

/**
 * I cataloghi attivi del profilo, proiettati sull'impronta: l'ordine conta (è quello
 * del manifest), la definizione no.
 */
function projectProfileCatalogs(profile) {
    if (!Array.isArray(profile?.catalogs)) return null;
    return profile.catalogs.map(voce => ({
        id: voce?.id !== undefined && voce?.id !== null ? String(voce.id) : null,
        ordine: Number.isFinite(Number(voce?.ordine)) ? Number(voce.ordine) : 0
    }));
}

function projectManifestProfile(profile, fallbackShelves = null) {
    const leve = leveDiProfilo(profile);
    const typeSelectors = selettoriDaLeve(leve);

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
        tipo: tipoDiProfilo(profile),
        cataloghi: projectProfileCatalogs(profile),
        shelves: Array.isArray(rawShelves)
            ? rawShelves.map(projectManifestShelf)
            : [],
        typeSelectors: {
            film: Boolean(typeSelectors.film),
            serie: Boolean(typeSelectors.serie),
            anime: typeSelectors.anime || null
        },
        kidsMode: Boolean(leve.kids)
    };
}

function getEffectiveActiveProfileId(userConfig) {
    const profiles = Array.isArray(userConfig?.profiles) ? userConfig.profiles : [];
    const configuredId = userConfig?.activeProfileId || userConfig?.config?.activeProfileId;
    const configuredProfileExists = configuredId
        && profiles.some(profile => String(profile?.id) === String(configuredId));

    if (configuredProfileExists) return String(configuredId);
    const firstProfileId = profiles[0]?.id;
    return firstProfileId !== null && firstProfileId !== undefined
        ? String(firstProfileId)
        : '';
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
                return projectManifestProfile(p, fallback);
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

    // L'elenco attivo EFFETTIVO del profilo attivo: `profile.catalogs` assente (seed di
    // default) e array vuoto (niente attivo) danno manifest diversi e devono battere su
    // `configVersion` in modo diverso.
    const activeProfile = profiles.find(p => p && String(p.id) === String(activeProfileId));
    if (activeProfile) {
        const shelvesList = rootShelves || activeProfile.shelves || activeProfile.scaffali || [];
        const stato = statoCataloghiProfilo({
            profile: activeProfile,
            shelves: shelvesList,
            leve: leveDiProfilo(activeProfile)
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
