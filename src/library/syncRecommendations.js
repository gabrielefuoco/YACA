/**
 * src/library/syncRecommendations.js
 *
 * Sincronizzazione incrementale delle raccomandazioni (Trakt + Stremio -> Profile) (Ticket 41 - Fetta 1).
 * Spostato da src/engines/hybridRecommendations.js nel modulo src/library ("la sincronizzazione Trakt/Stremio dentro src/library").
 */

const { isStremioSyncDue } = require('../profile/profileStaleness');
const { fetchRecentHistory, fetchRecentRatings } = require('./traktFetchers');

/**
 * La parte Stremio (likes/loved) ha una cadenza PROPRIA, scritta sulla configurazione a
 * ogni sync (`config.lastStremioSync` + `config.nextSyncInterval`, 8 ore ± jitter).
 *
 * @param {object|null} userConfig configurazione risolta che porta il bookkeeping del sync
 * @returns {boolean} true se il sync Stremio è dovuto adesso
 */
function isStremioSyncDueForUser(userConfig, now = new Date()) {
    const config = userConfig?.config || userConfig || {};
    return isStremioSyncDue(config.lastStremioSync, now, config.nextSyncInterval);
}

/**
 * Sincronizzazione incrementale della cronologia utente da Trakt e Stremio.
 *
 * @param {string} userId ID utente
 * @param {'movie'|'series'} mediaType Tipo di media
 * @param {string} traktToken Access token Trakt
 * @param {string} tmdbApiKey Chiave TMDB per risoluzione metadati
 * @param {string} [context='global'] ID profilo
 * @param {object|null} [userConfig=null] Configurazione utente
 * @param {object} [options={}] Opzioni opzionali (es. { now } per determinismo)
 * @returns {Promise<boolean>} true se sincronizzato con modifiche
 */
async function syncIncrementalRecommendations(userId, mediaType, traktToken, tmdbApiKey, context = 'global', userConfig = null, options = {}) {
    if (!userId) return false;

    const now = options?.now ? new Date(options.now) : new Date();
    let stremioSynced = false;

    try {
        const stremioKey = userConfig?.apiKeys?.stremio || userConfig?.stremioKey;
        let stremioKeyToUse = stremioKey;
        if (!stremioKeyToUse) {
            try {
                const { accountDi } = require('../configurazione');
                const account = await accountDi(userId);
                stremioKeyToUse = account?.apiKeys?.stremio;
            } catch (_e) {}
        }
        if (stremioKeyToUse && isStremioSyncDueForUser(userConfig, now)) {
            try {
                const { syncAllStremioData } = require('../stremio');
                const stremioResult = await syncAllStremioData(userId, stremioKeyToUse, context);
                if (stremioResult?.success) {
                    stremioSynced = true;
                }
            } catch (sErr) {
                console.warn(`[LibrarySync] Stremio periodic likes sync failed:`, sErr.message);
            }
        }

        if (!traktToken || !tmdbApiKey) {
            if (stremioSynced) {
                const { touchTasteProfile } = require('../profile');
                if (typeof touchTasteProfile === 'function') {
                    await touchTasteProfile(userId, context, { now });
                }
            }
            return stremioSynced;
        }

        const traktType = mediaType === 'movie' ? 'movies' : 'shows';
        const [history, ratings] = await Promise.all([
            fetchRecentHistory(traktToken, traktType, 40, userConfig),
            fetchRecentRatings(traktToken, traktType, 40, userConfig)
        ]);
        const combined = [...(history || []), ...(ratings || [])];

        if (combined.length === 0) {
            const { touchTasteProfile } = require('../profile');
            if (typeof touchTasteProfile === 'function') {
                await touchTasteProfile(userId, context, { now });
            }
            return stremioSynced;
        }

        const ProfileBuilder = require('../profile/ProfileBuilder');
        const syncResult = await ProfileBuilder.syncUserHistory(userId, context, combined, tmdbApiKey);
        const { touchTasteProfile } = require('../profile');
        if (typeof touchTasteProfile === 'function') {
            await touchTasteProfile(userId, context, { now });
        }
        return (syncResult !== false) || stremioSynced;
    } catch (err) {
        console.error(`[LibrarySync] syncIncrementalRecommendations failed for ${userId}/${context}:`, err.message);
        return stremioSynced;
    }
}

module.exports = {
    isStremioSyncDueForUser,
    syncIncrementalRecommendations
};
