/**
 * src/library/syncRecommendations.js
 *
 * Sincronizzazione incrementale delle raccomandazioni (Trakt + Stremio -> Profile) (Ticket 41 - Fetta 1).
 * Spostato da src/engines/hybridRecommendations.js nel modulo src/library ("la sincronizzazione Trakt/Stremio dentro src/library").
 */

const { isStremioSyncDue } = require('../profile/profileStaleness');
const { fetchRecentHistory, fetchRecentRatings } = require('./traktFetchers');

/**
 * Estrae il timestamp ISO più recente tra i percorsi puntati in `last_activities`
 * (es. `['episodes.watched_at', 'shows.watched_at']`).
 *
 * @param {object|null} activities risposta di GET /sync/last_activities
 * @param {string[]} paths percorsi puntati
 * @returns {string|null}
 */
function pickLatestActivityIso(activities, paths) {
    if (!activities || typeof activities !== 'object') return null;
    let bestMs = -1;
    let bestIso = null;
    for (const p of paths) {
        const parts = p.split('.');
        let cur = activities;
        for (const key of parts) {
            cur = cur && typeof cur === 'object' ? cur[key] : null;
        }
        if (!cur) continue;
        const ms = Date.parse(cur);
        if (Number.isFinite(ms) && ms > bestMs) {
            bestMs = ms;
            bestIso = new Date(ms).toISOString();
        }
    }
    return bestIso;
}

/**
 * La parte Stremio (likes/loved) ha una cadenza PROPRIA, scritta sulla configurazione a
 * ogni sync (`config.lastStremioSync` + `config.nextSyncInterval`, 8 ore ± jitter).
 *
 * @param {object|null} userConfig configurazione risolta che porta il bookkeeping del sync
 * @param {Date} [now=new Date()] istante corrente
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

        let traktRecord = null;
        try {
            const { traktDi } = require('../configurazione');
            if (typeof traktDi === 'function') {
                traktRecord = await traktDi(userId);
            }
        } catch (_e) {}

        const initialStatus = userConfig?.traktStatus || userConfig?.trakt?.status || traktRecord?.status || null;
        if (initialStatus?.status === 'requires_reauth') {
            return stremioSynced;
        }

        const previousLastSuccess = initialStatus?.lastSuccess || traktRecord?.status?.lastSuccess || null;
        const previousMs = previousLastSuccess ? new Date(previousLastSuccess).getTime() : NaN;
        const hasPreviousSuccess = Number.isFinite(previousMs);

        let effectiveToken = traktToken;
        const traktUserObj = {
            ...(userConfig || {}),
            userId,
            apiKeys: {
                ...(userConfig?.apiKeys || {}),
                trakt: effectiveToken,
                ...(userConfig?.apiKeys?.traktRefreshToken || traktRecord?.refreshToken
                    ? { traktRefreshToken: userConfig?.apiKeys?.traktRefreshToken || traktRecord?.refreshToken }
                    : {})
            },
            traktStatus: initialStatus ? { ...initialStatus } : null
        };

        let activities = null;
        let heartbeatEndAtIso = now.toISOString();
        const { checkTraktHeartbeat } = require('../clients/trakt');
        if (process.env.TRAKT_CLIENT_ID && typeof checkTraktHeartbeat === 'function') {
            const hb = await checkTraktHeartbeat(userId, effectiveToken, {
                now,
                refreshToken: traktUserObj.apiKeys.traktRefreshToken
            });
            if (hb?.accessToken) {
                effectiveToken = hb.accessToken;
                traktUserObj.apiKeys.trakt = hb.accessToken;
            }
            if (hb?.status === 'requires_reauth' || hb?.status === 'not_configured' || hb?.status === 'degraded') {
                const updatedStatus = {
                    ...(traktUserObj.traktStatus || {}),
                    status: hb.status,
                    ...(hb.lastError ? { lastError: hb.lastError } : {})
                };
                traktUserObj.traktStatus = updatedStatus;
                if (userConfig && typeof userConfig === 'object') {
                    userConfig.traktStatus = updatedStatus;
                }
                return stremioSynced;
            }
            if (hb?.status === 'ok') {
                activities = hb.data || null;
                const okLastSuccess = hb.lastSuccess || now;
                heartbeatEndAtIso = new Date(okLastSuccess).toISOString();
                if (userConfig && typeof userConfig === 'object') {
                    userConfig.traktStatus = {
                        ...(userConfig.traktStatus || {}),
                        status: 'ok',
                        lastSuccess: okLastSuccess
                    };
                }
            }
        }

        const traktType = mediaType === 'movie' ? 'movies' : 'shows';
        const historyPaths = mediaType === 'movie'
            ? ['movies.watched_at']
            : ['episodes.watched_at', 'shows.watched_at'];
        const ratingsPaths = mediaType === 'movie'
            ? ['movies.rated_at']
            : ['shows.rated_at', 'episodes.rated_at'];

        const historyActivityIso = pickLatestActivityIso(activities, historyPaths);
        const ratingsActivityIso = pickLatestActivityIso(activities, ratingsPaths);

        let shouldFetchHistory = true;
        let shouldFetchRatings = true;
        const baseFetchOpts = { paginate: true, now };
        let historyOpts = baseFetchOpts;
        let ratingsOpts = baseFetchOpts;

        if (hasPreviousSuccess) {
            const sinceIso = new Date(previousMs).toISOString();
            const historyActivityMs = historyActivityIso ? Date.parse(historyActivityIso) : NaN;
            if (Number.isFinite(historyActivityMs) && historyActivityMs <= previousMs) {
                shouldFetchHistory = false;
            } else {
                const endIso = Number.isFinite(historyActivityMs) && historyActivityMs > Date.parse(heartbeatEndAtIso)
                    ? historyActivityIso
                    : heartbeatEndAtIso;
                historyOpts = { ...baseFetchOpts, startAt: sinceIso, endAt: endIso };
            }

            const ratingsActivityMs = ratingsActivityIso ? Date.parse(ratingsActivityIso) : NaN;
            if (Number.isFinite(ratingsActivityMs) && ratingsActivityMs <= previousMs) {
                shouldFetchRatings = false;
            } else {
                const endIso = Number.isFinite(ratingsActivityMs) && ratingsActivityMs > Date.parse(heartbeatEndAtIso)
                    ? ratingsActivityIso
                    : heartbeatEndAtIso;
                ratingsOpts = { ...baseFetchOpts, startAt: sinceIso, endAt: endIso };
            }
        }

        const [history, ratings] = await Promise.all([
            shouldFetchHistory ? fetchRecentHistory(effectiveToken, traktType, 40, traktUserObj, historyOpts) : Promise.resolve([]),
            shouldFetchRatings ? fetchRecentRatings(effectiveToken, traktType, 40, traktUserObj, ratingsOpts) : Promise.resolve([])
        ]);

        if (userConfig && typeof userConfig === 'object' && traktUserObj.traktStatus?.status === 'requires_reauth') {
            userConfig.traktStatus = { ...traktUserObj.traktStatus };
        }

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
