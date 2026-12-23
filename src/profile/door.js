/**
 * src/profile/door.js
 *
 * La porta del modulo profilo (Ticket 21 & Ticket 26).
 *
 * Possiede:
 * - l'anagrafica di lettura (`profiliDi`, `profiloDi`) e il profilo di partenza;
 * - l'invariante «almeno uno»: ogni account ha almeno un profilo, e l'ultimo non si
 *   elimina. L'id speciale `global` non esiste più: gli id sono `nanoid` opachi
 *   (ticket 01 §3);
 * - la risoluzione del profilo attivo (`risolviProfiloAttivo`);
 * - i cursori del profilo (`leggiSliders`, `opzioniGrafo`): dal ticket 01 i due assi
 *   (Tonalità, Notorietà) appartengono al profilo, non all'account;
 * - lo stato UI del profilo (`leggiUiState`, `salvaUiState`, `selectedPresetsDi`) (Ticket 26, Decisione 2).
 */

const { nanoid } = require('nanoid');
const AddonConfig = require('../models/AddonConfig');
const ProfileUiState = require('./models/ProfileUiState');
const { accountDi } = require('../configurazione');
const { TIPO_DEFAULT, NOMI_TIPI, tipoDiProfilo } = require('./tipo');

/**
 * Id di ripiego per un processo senza documento: non è un profilo salvato, è la
 * risposta minima a chi chiede «un profilo» quando non esiste ancora un account.
 * Stabile nel processo (non cambia a ogni chiamata) e opaco come gli altri.
 */
const PROFILO_DI_RIPIEGO_ID = `p_${nanoid(10)}`;

/**
 * Il profilo con cui nasce ogni account nuovo (ticket 01 §3): nome «Generale»,
 * tipo `generale`, ed è quello attivo. I cursori partono a zero (neutri).
 *
 * @param {{id?: string, name?: string, tipo?: string}} [override]
 * @returns {object}
 */
function profiloDiPartenza(override = {}) {
    const tipo = tipoDiProfilo({ tipo: override.tipo || TIPO_DEFAULT });
    return {
        id: override.id || nanoid(12),
        name: override.name || NOMI_TIPI[tipo] || NOMI_TIPI[TIPO_DEFAULT],
        emoji: '',
        tipo,
        sliders: { tonalita: 0, notorieta: 0 },
        settings: { onlyIta: false }
    };
}

/** Ripiego storico: profilo di partenza senza id fisso `global`. */
function defaultGlobalProfile() {
    return { ...profiloDiPartenza({ id: PROFILO_DI_RIPIEGO_ID }) };
}

/**
 * Risolve il profilo attivo: `requested (se appartiene all'account) → activeProfileId
 * → primo`. Stessa regola del ticket 01 §4, senza scorciatoie sulle modalità (non
 * esistono più). Non inventa un profilo: se non ce n'è nessuno restituisce il ripiego.
 *
 * @param {object} [input]
 * @returns {string} ID del profilo attivo (sempre una stringa valida, mai undefined/null)
 */
function risolviProfiloAttivo(input = {}) {
    if (!input || typeof input !== 'object') return PROFILO_DI_RIPIEGO_ID;

    const requested = input.requested || input.requestedProfileId || input.activeProfileId || input.profileId;
    const previous = input.previous;
    const configObj = input.addonConfig?.config || input.config || input.userConfig;
    const activeFromConfig = configObj?.activeProfileId || previous;
    const rawProfiles = input.profiles || input.addonConfig?.profiles || input.userConfig?.profiles || [];
    const profiles = Array.isArray(rawProfiles) ? rawProfiles : [];

    const profileIds = new Set(profiles.map(p => p?.id || p?._id?.toString()).filter(Boolean));

    // Senza profili da confrontare (documento non ancora materializzato) l'id dichiarato
    // si accetta: non c'è nulla che possa contraddirlo.
    if (requested && (profileIds.size === 0 || profileIds.has(String(requested)))) {
        return String(requested);
    }
    if (activeFromConfig && (profileIds.size === 0 || profileIds.has(String(activeFromConfig)))) {
        return String(activeFromConfig);
    }
    if (profiles.length > 0 && profiles[0]?.id) {
        return String(profiles[0].id);
    }
    if (requested) return String(requested);
    return PROFILO_DI_RIPIEGO_ID;
}

/**
 * Restituisce l'addonUuid associato a un utente o pass-through se già fornito.
 * @private
 */
async function resolveAddonUuid(userId, explicitAddonUuid = null) {
    if (explicitAddonUuid) return explicitAddonUuid;
    if (!userId) return null;
    try {
        const account = await accountDi(userId);
        return account?.addonUuid || null;
    } catch (_e) {
        return null;
    }
}

function numeroFinito(value, fallback = 0) {
    if (value === null || value === undefined || value === '') return fallback;
    const numero = Number(value);
    return Number.isFinite(numero) ? numero : fallback;
}

/**
 * I due cursori del profilo (Tonalità, Notorietà), nella forma d'account
 * (`tonalita`/`notorieta`). Un profilo senza cursori parte da zero: neutro.
 *
 * @param {object|null} profilo
 * @returns {{tonalita: number, notorieta: number}}
 */
function leggiSliders(profilo) {
    const sorgente = profilo?.sliders
        || profilo?.settings?.sliders
        || profilo?.settings?.slider
        || profilo?.slider
        || {};
    return {
        tonalita: numeroFinito(sorgente.tonalita, numeroFinito(sorgente.cozy, 0)),
        notorieta: numeroFinito(sorgente.notorieta, numeroFinito(sorgente.canone, 0))
    };
}

/**
 * Scrive i cursori sul profilo, in memoria. Il chiamante persiste il documento.
 *
 * @param {object} profilo
 * @param {{tonalita?: number, notorieta?: number}} sliders
 * @returns {object} lo stesso profilo
 */
function scriviSliders(profilo, sliders = {}) {
    const target = profilo && typeof profilo === 'object' ? profilo : {};
    const attuali = leggiSliders(target);
    target.sliders = {
        tonalita: numeroFinito(sliders?.tonalita, attuali.tonalita),
        notorieta: numeroFinito(sliders?.notorieta, attuali.notorieta)
    };
    return target;
}

/**
 * Le `opzioni` che la richiesta al grafo porta oggi, con i cursori del profilo.
 * Le chiavi restano `cozy`/`canone`: sono quelle che il servizio legge
 * (`opzioni.tono ?? opzioni.cozy`), quindi tonalità e notorietà arrivano al motore
 * con gli stessi valori di prima.
 *
 * @param {object|null} profilo
 * @returns {object}
 */
function opzioniGrafo(profilo) {
    const { tonalita, notorieta } = leggiSliders(profilo);
    // Un profilo senza cursori non manda niente al motore: i suoi default valgono già.
    if (tonalita === 0 && notorieta === 0) return {};
    return { cozy: tonalita, canone: notorieta };
}

/**
 * Legge lo stato della UI per un dato profilo (Ticket 26, Decisione 2).
 * Modello dedicato `ProfileUiState` con fallback di lettura su `raw_ui_state` in AddonConfig.
 *
 * @param {Object} params
 * @param {string} params.addonUuid
 * @param {string} params.profileId
 * @param {Object} [params.fallbackProfile=null]
 * @returns {Promise<{selectedPresets: string[], catalogOrder: string[], newPrompts: any[], heroPresetsInitialized: boolean}>}
 */
async function leggiUiState({ addonUuid, profileId, fallbackProfile = null } = {}) {
    const defaultState = {
        selectedPresets: [],
        catalogOrder: [],
        newPrompts: [],
        heroPresetsInitialized: false
    };

    if (!addonUuid && !fallbackProfile) {
        return defaultState;
    }

    try {
        // 1. Lettura dal modello proprietario del profilo
        if (addonUuid && profileId && ProfileUiState && typeof ProfileUiState.findOne === 'function') {
            const doc = await ProfileUiState.findOne({ addonUuid, profileId }).lean();
            if (doc) {
                return {
                    selectedPresets: Array.isArray(doc.selectedPresets) ? doc.selectedPresets : [],
                    catalogOrder: Array.isArray(doc.catalogOrder) ? doc.catalogOrder : [],
                    newPrompts: Array.isArray(doc.newPrompts) ? doc.newPrompts : [],
                    heroPresetsInitialized: Boolean(doc.heroPresetsInitialized)
                };
            }
        }

        // 2. Fallback da fallbackProfile passato
        const rawUi = fallbackProfile?.raw_ui_state || fallbackProfile?.uiState;
        if (rawUi && typeof rawUi === 'object') {
            return {
                selectedPresets: Array.isArray(rawUi.selectedPresets) ? rawUi.selectedPresets : [],
                catalogOrder: Array.isArray(rawUi.catalogOrder) ? rawUi.catalogOrder : [],
                newPrompts: Array.isArray(rawUi.newPrompts) ? rawUi.newPrompts : [],
                heroPresetsInitialized: Boolean(rawUi.heroPresetsInitialized)
            };
        }

        // 3. Fallback per scansione da AddonConfig
        if (addonUuid && profileId && AddonConfig && typeof AddonConfig.findOne === 'function') {
            const config = await AddonConfig.findOne({ uuid: addonUuid }).lean();
            const prof = (config?.profiles || []).find(p => (p.id || p._id?.toString()) === profileId);
            if (prof?.raw_ui_state) {
                return {
                    selectedPresets: Array.isArray(prof.raw_ui_state.selectedPresets) ? prof.raw_ui_state.selectedPresets : [],
                    catalogOrder: Array.isArray(prof.raw_ui_state.catalogOrder) ? prof.raw_ui_state.catalogOrder : [],
                    newPrompts: Array.isArray(prof.raw_ui_state.newPrompts) ? prof.raw_ui_state.newPrompts : [],
                    heroPresetsInitialized: Boolean(prof.raw_ui_state.heroPresetsInitialized)
                };
            }
        }

        return defaultState;
    } catch (_err) {
        return defaultState;
    }
}

/**
 * Salva lo stato UI nel modello ProfileUiState con mirroring transizionale (Ticket 26, Decisione 2).
 *
 * @param {Object} params
 * @param {string} params.addonUuid
 * @param {string} params.profileId
 * @param {Object} params.uiState
 * @returns {Promise<Object>}
 */
async function salvaUiState({ addonUuid, profileId, uiState = {} } = {}) {
    if (!addonUuid) throw new Error('addonUuid obbligatorio per salvare uiState.');
    if (!profileId) throw new Error('profileId obbligatorio per salvare uiState.');

    const cleanUiState = {
        selectedPresets: Array.isArray(uiState.selectedPresets) ? [...new Set(uiState.selectedPresets)] : [],
        catalogOrder: Array.isArray(uiState.catalogOrder) ? [...new Set(uiState.catalogOrder)] : [],
        newPrompts: Array.isArray(uiState.newPrompts) ? uiState.newPrompts : [],
        heroPresetsInitialized: Boolean(uiState.heroPresetsInitialized)
    };

    if (ProfileUiState && typeof ProfileUiState.updateOne === 'function') {
        await ProfileUiState.updateOne(
            { addonUuid, profileId },
            { $set: cleanUiState },
            { upsert: true }
        );
    }

    // Mirroring transizionale su AddonConfig
    try {
        if (AddonConfig && typeof AddonConfig.updateOne === 'function') {
            await AddonConfig.updateOne(
                { uuid: addonUuid, 'profiles.id': profileId },
                { $set: { 'profiles.$.raw_ui_state': cleanUiState } }
            );
        }
    } catch (_err) {}

    return cleanUiState;
}

/**
 * Helper sincrono/puro per estrarre selectedPresets da un oggetto profilo (Decisione 2).
 * Utilizzato da buildManifest e fingerprint per non leggere direttamente raw_ui_state.
 *
 * @param {Object} profile
 * @returns {string[]}
 */
function selectedPresetsDi(profile) {
    if (!profile) return [];
    if (profile.uiState?.selectedPresets && Array.isArray(profile.uiState.selectedPresets)) {
        return profile.uiState.selectedPresets;
    }
    if (profile.raw_ui_state?.selectedPresets && Array.isArray(profile.raw_ui_state.selectedPresets)) {
        return profile.raw_ui_state.selectedPresets;
    }
    return [];
}

/**
 * Normalizza in memoria i profili di un AddonConfig: se non ce n'è nessuno ne
 * aggiunge uno di partenza. È l'invariante «almeno uno» applicata alla nascita
 * di un account (ticket 01 §3). Non salva: la persistenza è del chiamante.
 *
 * @param {object} addonConfig
 * @returns {object} lo stesso documento
 */
function assicuraProfiloInConfig(addonConfig) {
    if (!addonConfig || typeof addonConfig !== 'object') return addonConfig;
    if (!Array.isArray(addonConfig.profiles) || addonConfig.profiles.length === 0) {
        addonConfig.profiles = [profiloDiPartenza()];
    }
    return addonConfig;
}

/**
 * Restituisce la lista di profili per un dato utente.
 * Invariante «almeno uno»: non ritorna mai un array vuoto.
 *
 * @param {string} userId
 * @param {string} [addonUuid]
 * @returns {Promise<Array<object>>}
 */
async function profiliDi(userId, addonUuid = null) {
    const uuid = await resolveAddonUuid(userId, addonUuid);
    if (!uuid) {
        return [defaultGlobalProfile()];
    }

    try {
        const addonConfig = await AddonConfig.findOne({ uuid }).lean();
        const profiles = (addonConfig?.profiles || []).map(p => ({
            ...p,
            id: p.id || p._id?.toString()
        }));

        if (profiles.length === 0) {
            return [defaultGlobalProfile()];
        }
        return profiles;
    } catch (err) {
        return [defaultGlobalProfile()];
    }
}

/**
 * Restituisce il profilo grezzo (raw) per un utente e un profileId.
 * Il profilo non contiene campi derivati o selettori effettivi pre-calcolati: le leve
 * si derivano dal `tipo` (`src/profile/tipo.js`).
 *
 * @param {{userId?: string, profileId?: string, addonUuid?: string}} params
 * @returns {Promise<object>}
 */
async function profiloDi({ userId, profileId, addonUuid } = {}) {
    const uuid = await resolveAddonUuid(userId, addonUuid);
    if (!uuid) {
        return defaultGlobalProfile();
    }

    try {
        const addonConfig = await AddonConfig.findOne({ uuid }).lean();
        const profiles = addonConfig?.profiles || [];
        const targetId = profileId || risolviProfiloAttivo({ addonConfig });

        const found = profiles.find(p => (p.id || p._id?.toString()) === targetId);
        if (found) {
            return {
                ...found,
                id: found.id || found._id?.toString()
            };
        }

        // Se non trovato per ID, prendi il primo
        if (profiles.length > 0) {
            const first = profiles[0];
            return {
                ...first,
                id: first.id || first._id?.toString()
            };
        }

        return defaultGlobalProfile();
    } catch (err) {
        return defaultGlobalProfile();
    }
}

module.exports = {
    PROFILO_DI_RIPIEGO_ID,
    profiloDiPartenza,
    defaultGlobalProfile,
    risolviProfiloAttivo,
    resolveActiveProfileId: risolviProfiloAttivo,
    leggiUiState,
    salvaUiState,
    selectedPresetsDi,
    assicuraProfiloInConfig,
    profiliDi,
    profiloDi,
    leggiSliders,
    scriviSliders,
    opzioniGrafo
};
