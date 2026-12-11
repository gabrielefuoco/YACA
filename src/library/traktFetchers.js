/**
 * src/library/traktFetchers.js
 *
 * Estrazione dei fatti Trakt (cronologia, voti) con supporto refresh proattivo/reattivo (Ticket 41 - Fetta 1).
 * Spostato da src/engines/hybrid/dataFetchers.js nel modulo src/library ("la libreria possiede i fatti").
 */

const { traktClient } = require('../clients/trakt');

function toIsoOrNull(value) {
    if (!value) return null;
    const d = value instanceof Date ? value : new Date(value);
    return Number.isNaN(d.getTime()) ? null : d.toISOString();
}

function isInvalidGrantError(err) {
    return err?.response?.data?.error === 'invalid_grant' || /invalid_grant/i.test(String(err?.message || ''));
}

async function markTraktRequiresReauth(userObj, err, now = new Date()) {
    const reason = err?.response?.data?.error || err?.message || 'Trakt unauthorized';
    if (userObj) {
        userObj.traktStatus = {
            ...(userObj.traktStatus || {}),
            status: 'requires_reauth',
            lastError: reason,
            lastErrorAt: now
        };
    }
    if (userObj?.userId) {
        try {
            const { segnaTraktDaRiautorizzare } = require('../configurazione');
            if (typeof segnaTraktDaRiautorizzare === 'function') {
                await segnaTraktDaRiautorizzare(userObj.userId, reason, { now });
            }
        } catch (_e) {}
    }
}

/**
 * Fetcher generico Trakt con gestione errori, delta (start_at/end_at), paginazione e auto-refresh token.
 *
 * @param {string} endpoint Endpoint Trakt da interrogare
 * @param {string} traktToken Access token Trakt
 * @param {number} limit Numero massimo di elementi per pagina
 * @param {object|null} userObj Configurazione utente con token di refresh
 * @param {object} [options={}] Opzioni: { startAt, endAt, paginate, maxPages, now }
 * @returns {Promise<{ items: Array, available: boolean, reason: string }>}
 */
async function safeTraktFetchDetailed(endpoint, traktToken, limit = 40, userObj = null, options = {}) {
    if (!traktToken || !process.env.TRAKT_CLIENT_ID) {
        return { items: [], available: false, reason: 'credentials' };
    }

    const statusStr = userObj?.traktStatus?.status || userObj?.trakt?.status?.status;
    if (statusStr === 'requires_reauth') {
        return { items: [], available: false, reason: 'unauthorized' };
    }

    const now = options?.now ? new Date(options.now) : new Date();
    const nowMs = now.getTime();
    const startAtIso = toIsoOrNull(options?.startAt ?? options?.start_at);
    const endAtIso = toIsoOrNull(options?.endAt ?? options?.end_at);
    const shouldPaginate = Boolean(options?.paginate);
    const maxPages = Number.isFinite(options?.maxPages) && options.maxPages > 0 ? options.maxPages : 50;

    // Refresh proattivo: se apiKeys.traktExpiresAt è entro ~1 ora, rinnova prima della chiamata
    const PROACTIVE_REFRESH_WINDOW_MS = 60 * 60 * 1000;
    const expiresAt = userObj?.apiKeys?.traktExpiresAt;
    if (expiresAt && userObj?.apiKeys?.traktRefreshToken && userObj?.userId) {
        const expTime = new Date(expiresAt).getTime();
        if (!isNaN(expTime) && (expTime - nowMs <= PROACTIVE_REFRESH_WINDOW_MS)) {
            console.log(`[safeTraktFetch] Token Trakt in scadenza entro 1h (${new Date(expiresAt).toISOString()}). Avvio refresh proattivo...`);
            const { smartTraktRefresh } = require('../clients/trakt');
            try {
                const newTokens = await smartTraktRefresh(userObj.userId, userObj.apiKeys.traktRefreshToken);
                if (newTokens && newTokens.access_token) {
                    traktToken = newTokens.access_token;
                    userObj.apiKeys.trakt = newTokens.access_token;
                    userObj.apiKeys.traktRefreshToken = newTokens.refresh_token;
                    if (newTokens.expires_at) {
                        userObj.apiKeys.traktExpiresAt = newTokens.expires_at;
                    }
                    console.log(`[safeTraktFetch] Refresh proattivo completato con successo.`);
                }
            } catch (proactiveErr) {
                console.error(`[safeTraktFetch] Refresh proattivo fallito:`, proactiveErr.message);
            }
        }
    }

    const executePage = async (token, page) => {
        const params = { limit, page };
        if (startAtIso) params.start_at = startAtIso;
        if (endAtIso) params.end_at = endAtIso;

        return await traktClient.get(endpoint, {
            headers: {
                'trakt-api-version': '2',
                'trakt-api-key': process.env.TRAKT_CLIENT_ID,
                'Authorization': `Bearer ${token}`
            },
            params,
            timeout: 10000
        });
    };

    const toResult = items => ({
        items,
        available: items.length > 0,
        reason: items.length > 0 ? 'ok' : 'empty'
    });

    const allItems = [];
    let currentToken = traktToken;
    let refreshed = false;
    let page = 1;

    while (page <= maxPages) {
        let res;
        try {
            res = await executePage(currentToken, page);
        } catch (err) {
            console.error(`[safeTraktFetch] Error for ${endpoint}: status=${err.response?.status}, msg=${err.message}, hasUserObj=${!!userObj}, hasRefreshToken=${!!userObj?.apiKeys?.traktRefreshToken}`);
            const status = err.response?.status;
            const invalidGrant = isInvalidGrantError(err);

            if (!refreshed && (status === 401 || status === 403) && userObj?.apiKeys?.traktRefreshToken) {
                refreshed = true;
                console.log(`[safeTraktFetch] Token expired or forbidden (${status}) for ${endpoint}. Attempting refresh...`);
                const { smartTraktRefresh } = require('../clients/trakt');

                let refreshSucceeded = false;
                try {
                    const newTokens = await smartTraktRefresh(userObj.userId, userObj.apiKeys.traktRefreshToken);
                    if (newTokens && newTokens.access_token) {
                        currentToken = newTokens.access_token;
                        userObj.apiKeys.trakt = newTokens.access_token;
                        userObj.apiKeys.traktRefreshToken = newTokens.refresh_token;
                        if (newTokens.expires_at) {
                            userObj.apiKeys.traktExpiresAt = newTokens.expires_at;
                        }
                        refreshSucceeded = true;
                        console.log(`[safeTraktFetch] Token refreshed successfully. Retrying ${endpoint}...`);
                    }
                } catch (refreshErr) {
                    console.error(`[safeTraktFetch] Refresh failed:`, refreshErr.message);
                }

                if (refreshSucceeded) {
                    try {
                        res = await executePage(currentToken, page);
                    } catch (retryErr) {
                        const retryStatus = retryErr.response?.status;
                        if (retryStatus === 401 || isInvalidGrantError(retryErr)) {
                            await markTraktRequiresReauth(userObj, retryErr, now);
                            return { items: allItems, available: allItems.length > 0, reason: 'unauthorized' };
                        }
                        return { items: allItems, available: allItems.length > 0, reason: retryStatus === 403 ? 'forbidden' : 'error' };
                    }
                } else {
                    if (status === 401 || invalidGrant) {
                        await markTraktRequiresReauth(userObj, err, now);
                    }
                    return { items: allItems, available: allItems.length > 0, reason: status === 403 ? 'forbidden' : 'unauthorized' };
                }
            } else {
                if (status === 401 || invalidGrant) {
                    await markTraktRequiresReauth(userObj, err, now);
                    return { items: allItems, available: allItems.length > 0, reason: 'unauthorized' };
                }
                return { items: allItems, available: allItems.length > 0, reason: status === 403 ? 'forbidden' : 'error' };
            }
        }

        const pageItems = Array.isArray(res?.data) ? res.data : [];
        allItems.push(...pageItems);

        const pageCountHeader = Number(res?.headers?.['x-pagination-page-count'] ?? res?.headers?.['X-Pagination-Page-Count']);
        const hasMoreByHeader = Number.isFinite(pageCountHeader) && pageCountHeader > 0
            ? page < pageCountHeader
            : null;
        const hasMore = hasMoreByHeader !== null ? hasMoreByHeader : (limit > 0 && pageItems.length >= limit);

        if (!shouldPaginate || !hasMore || pageItems.length === 0) {
            break;
        }
        page++;
    }

    return toResult(allItems);
}

async function safeTraktFetch(endpoint, traktToken, limit = 40, userObj = null, options = {}) {
    const result = await safeTraktFetchDetailed(endpoint, traktToken, limit, userObj, options);
    return result.items;
}

async function fetchRecentHistory(traktToken, mediaType, limit = 40, userObj = null, options = {}) {
    return safeTraktFetch(`/users/me/history/${mediaType}`, traktToken, limit, userObj, { paginate: true, ...options });
}

async function fetchRecentRatings(traktToken, mediaType, limit = 40, userObj = null, options = {}) {
    return safeTraktFetch(`/users/me/ratings/${mediaType}`, traktToken, limit, userObj, { paginate: true, ...options });
}

module.exports = {
    safeTraktFetchDetailed,
    safeTraktFetch,
    fetchRecentHistory,
    fetchRecentRatings
};
