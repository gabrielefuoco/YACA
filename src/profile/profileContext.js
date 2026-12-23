/**
 * src/profile/profileContext.js
 *
 * Estrazione del contesto di fatto del profilo utente (TasteProfile, AddonConfig, Account) (Ticket 41 - Fetta 1).
 * Spostato da src/engines/hybrid/dataFetchers.js nel modulo src/profile.
 */

const TasteProfile = require('../models/TasteProfile');
const AddonConfig = require('../models/AddonConfig');
const { accountDi } = require('../configurazione');

/**
 * Carica in un punto unico il contesto del profilo e le impostazioni dell'utente.
 *
 * @param {string} userId ID univoco dell'utente
 * @param {string} context ID del profilo attivo (es. 'global')
 * @returns {Promise<{profile: Object|null, user: Object|null, globalProfile: Object|null}>}
 */
async function fetchProfileContext(userId, context) {
    const account = await accountDi(userId);
    const addonConfig = account?.addonUuid
        ? await AddonConfig.findOne({ uuid: account.addonUuid }).lean()
        : null;

    const profilo = await TasteProfile.findOne({ owner: userId, context });
    // Nessun ripiego su un profilo `global`: con un profilo per persona quel documento
    // non esiste più (ticket 06, tabula rasa).
    const globalProfile = null;

    let user = null;
    if (addonConfig) {
        user = { ...addonConfig, userId, apiKeys: account?.apiKeys || {}, traktStatus: account?.traktStatus || null };
    } else if (account?.apiKeys) {
        user = { profiles: [], userId, apiKeys: account.apiKeys, traktStatus: account?.traktStatus || null };
    }

    return { profile: profilo, user, globalProfile };
}

async function getTasteProfile(owner, context) {
    try {
        return await TasteProfile.findOne({ owner, context });
    } catch (_e) {
        return null;
    }
}

async function touchTasteProfile(owner, context, options = {}) {
    try {
        if (typeof TasteProfile.updateOne === 'function') {
            const now = options?.now ? new Date(options.now) : new Date();
            return await TasteProfile.updateOne({ owner, context }, { $set: { lastUpdated: now } });
        }
    } catch (_e) {
        return null;
    }
}

module.exports = {
    fetchProfileContext,
    getTasteProfile,
    touchTasteProfile
};

