const { nanoid } = require('nanoid');
const { getPresets } = require('../../catalog/presets');
const { sanitizeCustomCatalogs } = require('./validators');
const { isTipoValido } = require('../../profile/tipo');

/**
 * Input di partenza per un account senza profili: il profilo «Generale» del ticket 01 §3.
 *
 * @returns {Object} Raw profile input object
 */
function createGlobalProfileInput() {
    return {
        id: nanoid(12),
        name: 'Generale',
        tipo: 'generale',
        selectedPresets: ['pop_movies', 'pop_series'],
        existingCatalogs: [],
        settings: { onlyIta: false }
    };
}

/**
 * Porta i cursori del payload nella forma del profilo (`tonalita`, `notorieta`).
 * La dashboard può ancora mandare i nomi storici `cozy`/`canone`: si accettano in
 * ingresso e si normalizzano qui.
 */
function slidersDelPayload(input) {
    const sorgente = input.sliders || input.settings?.sliders || null;
    if (!sorgente || typeof sorgente !== 'object') return undefined;
    const tonalita = Number(sorgente.tonalita ?? sorgente.cozy ?? 0);
    const notorieta = Number(sorgente.notorieta ?? sorgente.canone ?? 0);
    return {
        tonalita: Number.isFinite(tonalita) ? tonalita : 0,
        notorieta: Number.isFinite(notorieta) ? notorieta : 0
    };
}

/**
 * La whitelist dei cataloghi attivi del profilo (`profile.catalogs`): `[{ id, ordine }]`.
 *
 * Nasce da ciò che il payload porta già (whitelist `catalogs` o `existingCatalogs`) più i
 * preset scelti (`selectedPresets`): è la stessa informazione di prima (quali righe sono
 * accese) nella forma nuova. Niente definizioni qui: una definizione vive nei preset di
 * codice o fra le creazioni dell'account.
 */
function whitelistDi(input, presetIds = null) {
    const ids = [];
    const visti = new Set();
    const aggiungi = (id) => {
        if (typeof id !== 'string') return;
        const pulito = id.trim();
        if (!pulito || visti.has(pulito)) return;
        visti.add(pulito);
        ids.push(pulito);
    };

    if (Array.isArray(input.catalogs)) {
        for (const voce of input.catalogs) {
            const id = typeof voce === 'string' ? voce : voce?.id;
            aggiungi(id);
        }
    }
    if (Array.isArray(input.existingCatalogs)) {
        for (const catalogo of input.existingCatalogs) aggiungi(catalogo?.id);
    }
    if (Array.isArray(input.selectedPresets)) {
        for (const presetId of input.selectedPresets) {
            const id = String(presetId || '').trim();
            if (!id) continue;
            const canonico = id.startsWith('yaca_preset_') ? id : `yaca_preset_${id}`;
            // Un id che non è un preset di codice (es. una riga del grafo, o un id
            // storico) non entra dalla porta dei preset: non è una definizione, è un
            // riferimento a qualcosa che non esiste più.
            if (presetIds && !presetIds.has(canonico)) continue;
            aggiungi(canonico);
        }
    }

    return ids.map((id, ordine) => ({ id, ordine }));
}

/**
 * Processes incoming profile data from the frontend.
 * Struttura il profilo nella forma del ticket 01: tipo, cataloghi attivi (whitelist),
 * cursori, stato UI.
 *
 * @param {Array} inputProfiles - Raw profile objects from request body
 * @param {string} userId - Current user ID
 * @param {Array} warnings - Array to collect processing warnings
 * @returns {Promise<Array>} Processed profile objects
 */
async function processProfiles(inputProfiles, userId, warnings, tmdbKey) {
    const allPresets = getPresets();
    const presetIds = new Set(allPresets.map(p => `yaca_preset_${p.id}`));

    const processed = [];

    for (const input of inputProfiles) {
        // 1. Basic Structure
        const sliders = slidersDelPayload(input);
        const profile = {
            id: input.id || nanoid(8),
            // Il nome è libero: 'Generale' resta solo il default di chi non ne manda uno.
            name: (typeof input.name === 'string' && input.name.trim()) ? input.name.trim() : 'Generale',
            ...(typeof input.emoji === 'string' && input.emoji.trim() ? { emoji: input.emoji.trim().slice(0, 8) } : {}),
            ...(isTipoValido(input.tipo) ? { tipo: String(input.tipo).trim().toLowerCase() } : {}),
            catalogs: whitelistDi(input, presetIds),
            raw_ui_state: {
                selectedPresets: Array.isArray(input.selectedPresets) ? [...new Set(input.selectedPresets)] : [],
                catalogOrder: Array.isArray(input.catalogOrder) ? [...new Set(input.catalogOrder)] : [],
                libraryOrder: Array.isArray(input.libraryOrder)
                    ? [...new Set(input.libraryOrder)]
                    : (Array.isArray(input.raw_ui_state?.libraryOrder) ? [...new Set(input.raw_ui_state.libraryOrder)] : []),
                newPrompts: Array.isArray(input.newPrompts) ? input.newPrompts : [],
                heroPresetsInitialized: input.heroPresetsInitialized ?? false
            },
            settings: {
                onlyIta: Boolean(input.settings?.onlyIta),
                ...(Array.isArray(input.settings?.manualDNA) ? { manualDNA: input.settings.manualDNA } : {}),
                ...(Array.isArray(input.settings?.suggestedDNA) ? { suggestedDNA: input.settings.suggestedDNA } : {})
            },
            ...(sliders ? { sliders } : {})
        };

        // 2. Nessuno scarto silenzioso: un preset scelto che non esiste si dichiara.
        for (const presetId of profile.raw_ui_state.selectedPresets) {
            const canonico = String(presetId).startsWith('yaca_preset_') ? String(presetId) : `yaca_preset_${presetId}`;
            if (!presetIds.has(canonico)) warnings.push(`Preset non riconosciuto: ${presetId}`);
        }

        processed.push(profile);
    }

    return processed;
}

module.exports = {
    processProfiles,
    createGlobalProfileInput,
    whitelistDi
};
