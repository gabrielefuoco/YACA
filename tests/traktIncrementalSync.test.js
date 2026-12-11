/**
 * FIX 3 — Sync Trakt incrementale (last_activities + start_at/end_at), paginazione > 40 e gestione 401/invalid_grant.
 */

jest.mock('../src/models/TasteProfile', () => ({
    findOne: jest.fn().mockResolvedValue({ lastUpdated: new Date('2026-09-01T00:00:00.000Z') }),
    updateOne: jest.fn().mockResolvedValue({ acknowledged: true })
}));

jest.mock('../src/models/UserAccount', () => ({
    findOne: jest.fn(),
    updateOne: jest.fn().mockResolvedValue({ acknowledged: true }),
    findOneAndUpdate: jest.fn().mockResolvedValue({})
}));

jest.mock('../src/models/AddonConfig', () => ({
    findOne: jest.fn().mockReturnValue({ lean: jest.fn().mockResolvedValue(null) }),
    findOneAndUpdate: jest.fn().mockResolvedValue({})
}));

jest.mock('../src/profile/ProfileBuilder', () => ({
    syncUserHistory: jest.fn().mockResolvedValue(true)
}));

jest.mock('../src/stremio', () => ({
    syncAllStremioData: jest.fn().mockResolvedValue({ success: true })
}));

const { traktClient } = require('../src/clients/trakt');
const { syncIncrementalRecommendations } = require('../src/library/syncRecommendations');
const { fetchRecentHistory, safeTraktFetchDetailed } = require('../src/library/traktFetchers');
const { syncAllStremioData } = require('../src/stremio');
const UserAccount = require('../src/models/UserAccount');
const ProfileBuilder = require('../src/profile/ProfileBuilder');

const T1 = new Date('2026-10-01T10:00:00.000Z');
const T2 = new Date('2026-10-01T14:00:00.000Z');

describe('FIX 3: Trakt sync incrementale, paginazione e 401/requires_reauth', () => {
    let mockGet;
    const ORIG_TRAKT_ID = process.env.TRAKT_CLIENT_ID;

    beforeEach(() => {
        jest.clearAllMocks();
        process.env.TRAKT_CLIENT_ID = 'test-trakt-client-id';
        mockGet = jest.spyOn(traktClient, 'get');
    });

    afterEach(() => {
        mockGet.mockRestore();
        if (ORIG_TRAKT_ID === undefined) {
            delete process.env.TRAKT_CLIENT_ID;
        } else {
            process.env.TRAKT_CLIENT_ID = ORIG_TRAKT_ID;
        }
    });

    it('due sync consecutive: la seconda usa last_activities e start_at/end_at chiedendo solo il delta', async () => {
        let persistedLastSuccess = null;

        UserAccount.findOne.mockImplementation(() => ({
            lean: jest.fn().mockResolvedValue({
                userId: 'u_delta',
                apiKeys: { trakt: 'tok_delta' },
                traktStatus: {
                    status: 'ok',
                    lastSuccess: persistedLastSuccess
                }
            })
        }));

        UserAccount.updateOne.mockImplementation(async (_filter, update) => {
            if (update?.$set?.['traktStatus.lastSuccess']) {
                persistedLastSuccess = update.$set['traktStatus.lastSuccess'];
            }
            return { acknowledged: true };
        });

        mockGet.mockImplementation(async (endpoint) => {
            if (endpoint === '/sync/last_activities') {
                return {
                    data: {
                        movies: {
                            watched_at: '2026-10-01T09:00:00.000Z',
                            rated_at: '2026-09-20T00:00:00.000Z'
                        }
                    }
                };
            }
            if (endpoint === '/users/me/history/movies') {
                return { data: [{ movie: { ids: { tmdb: 101 } }, watched_at: '2026-10-01T09:00:00.000Z' }] };
            }
            if (endpoint === '/users/me/ratings/movies') {
                return { data: [{ movie: { ids: { tmdb: 102 } }, rating: 9, rated_at: '2026-09-20T00:00:00.000Z' }] };
            }
            return { data: [] };
        });

        const userConfig = {
            userId: 'u_delta',
            apiKeys: { trakt: 'tok_delta' }
        };

        // Sync 1: nessun lastSuccess precedente -> chiamata piena senza start_at
        const firstSync = await syncIncrementalRecommendations('u_delta', 'movie', 'tok_delta', 'tmdb_key', 'global', userConfig, { now: T1 });
        expect(firstSync).toBe(true);
        expect(persistedLastSuccess.toISOString()).toBe(T1.toISOString());

        const firstHistoryCall = mockGet.mock.calls.find(c => c[0] === '/users/me/history/movies');
        expect(firstHistoryCall[1].params.start_at).toBeUndefined();
        expect(mockGet.mock.calls.some(c => c[0] === '/users/me/ratings/movies')).toBe(true);

        // Sync 2: solo watched_at è avanzato oltre T1 (12:00 > 10:00), rated_at resta <= T1 (09:20)
        mockGet.mockClear();
        ProfileBuilder.syncUserHistory.mockClear();

        mockGet.mockImplementation(async (endpoint) => {
            if (endpoint === '/sync/last_activities') {
                return {
                    data: {
                        movies: {
                            watched_at: '2026-10-01T12:30:00.000Z',
                            rated_at: '2026-09-20T00:00:00.000Z'
                        }
                    }
                };
            }
            if (endpoint === '/users/me/history/movies') {
                return { data: [{ movie: { ids: { tmdb: 202 } }, watched_at: '2026-10-01T12:30:00.000Z' }] };
            }
            return { data: [] };
        });

        const secondSync = await syncIncrementalRecommendations('u_delta', 'movie', 'tok_delta', 'tmdb_key', 'global', userConfig, { now: T2 });
        expect(secondSync).toBe(true);

        const secondHistoryCalls = mockGet.mock.calls.filter(c => c[0] === '/users/me/history/movies');
        expect(secondHistoryCalls).toHaveLength(1);
        expect(secondHistoryCalls[0][1].params).toEqual({
            limit: 40,
            page: 1,
            start_at: T1.toISOString(),
            end_at: T2.toISOString()
        });
        // Ratings non ha nuove attività dopo T1 => nessuna chiamata HTTP
        expect(mockGet.mock.calls.some(c => c[0] === '/users/me/ratings/movies')).toBe(false);
        expect(ProfileBuilder.syncUserHistory).toHaveBeenCalledWith(
            'u_delta',
            'global',
            [{ movie: { ids: { tmdb: 202 } }, watched_at: '2026-10-01T12:30:00.000Z' }],
            'tmdb_key'
        );
    });

    it('pagina oltre i 40 item raccogliendo tutte le pagine', async () => {
        const page1 = Array.from({ length: 40 }, (_, i) => ({ movie: { ids: { tmdb: 1000 + i } } }));
        const page2 = Array.from({ length: 15 }, (_, i) => ({ movie: { ids: { tmdb: 2000 + i } } }));

        mockGet
            .mockResolvedValueOnce({ data: page1, headers: { 'x-pagination-page-count': '2' } })
            .mockResolvedValueOnce({ data: page2, headers: { 'x-pagination-page-count': '2' } });

        const items = await fetchRecentHistory('tok_pag', 'movies', 40, { userId: 'u_pag' }, { now: T1 });

        expect(items).toHaveLength(55);
        expect(mockGet).toHaveBeenCalledTimes(2);
        expect(mockGet.mock.calls[0][1].params).toEqual({ limit: 40, page: 1 });
        expect(mockGet.mock.calls[1][1].params).toEqual({ limit: 40, page: 2 });
    });

    it('un 401 su Trakt non lancia, marca requires_reauth e non blocca la sync Stremio', async () => {
        UserAccount.findOne.mockReturnValue({
            lean: jest.fn().mockResolvedValue({
                userId: 'u_401',
                apiKeys: { stremio: 'stremio-key-401', trakt: 'expired_tok' },
                traktStatus: { status: 'ok' }
            })
        });

        const err401 = new Error('Unauthorized');
        err401.response = { status: 401, data: { error: 'invalid_token' } };
        mockGet.mockRejectedValue(err401);

        const userConfig = {
            userId: 'u_401',
            apiKeys: { stremio: 'stremio-key-401', trakt: 'expired_tok' },
            lastStremioSync: null
        };

        const result = await syncIncrementalRecommendations('u_401', 'movie', 'expired_tok', 'tmdb_key', 'global', userConfig, { now: T1 });

        expect(result).toBe(true);
        expect(syncAllStremioData).toHaveBeenCalledWith('u_401', 'stremio-key-401', 'global');
        expect(UserAccount.updateOne).toHaveBeenCalledWith(
            { userId: 'u_401' },
            expect.objectContaining({
                $set: expect.objectContaining({
                    'traktStatus.status': 'requires_reauth'
                })
            })
        );
        expect(userConfig.traktStatus.status).toBe('requires_reauth');
    });

    it('invalid_grant in safeTraktFetchDetailed non lancia e marca requires_reauth', async () => {
        const errInvalidGrant = new Error('invalid_grant');
        errInvalidGrant.response = { status: 400, data: { error: 'invalid_grant' } };
        mockGet.mockRejectedValueOnce(errInvalidGrant);

        const userObj = {
            userId: 'u_grant',
            apiKeys: { trakt: 'bad_tok' },
            traktStatus: { status: 'ok' }
        };

        const res = await safeTraktFetchDetailed('/users/me/history/movies', 'bad_tok', 40, userObj, { now: T1 });

        expect(res).toEqual({ items: [], available: false, reason: 'unauthorized' });
        expect(userObj.traktStatus.status).toBe('requires_reauth');
        expect(UserAccount.updateOne).toHaveBeenCalledWith(
            { userId: 'u_grant' },
            expect.objectContaining({
                $set: expect.objectContaining({
                    'traktStatus.status': 'requires_reauth',
                    'traktStatus.lastError': 'invalid_grant'
                })
            })
        );
    });
});
