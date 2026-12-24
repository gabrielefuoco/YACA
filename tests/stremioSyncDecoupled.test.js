/**
 * FIX 1 — Disaccoppiamento sync Stremio da Trakt e da profilo esistente (cold-start).
 */

jest.mock('../src/models/TasteProfile', () => ({
    findOne: jest.fn(),
    updateOne: jest.fn().mockResolvedValue({ acknowledged: true })
}));

jest.mock('../src/models/UserAccount', () => ({
    findOne: jest.fn()
}));

jest.mock('../src/models/AddonConfig', () => ({
    findOne: jest.fn().mockReturnValue({ lean: jest.fn().mockResolvedValue(null) }),
    findOneAndUpdate: jest.fn().mockResolvedValue({})
}));

jest.mock('../src/library/models/WatchHistory', () => ({
    find: jest.fn().mockReturnValue({ lean: jest.fn().mockResolvedValue([]) }),
    bulkWrite: jest.fn().mockResolvedValue({ ok: 1 }),
    getModel: function () { return this; }
}));

jest.mock('../src/library/models/UserLibraryItem', () => ({
    find: jest.fn().mockReturnValue({ lean: jest.fn().mockResolvedValue([]) }),
    bulkWrite: jest.fn().mockResolvedValue({ ok: 1 }),
    getModel: function () { return this; }
}));

jest.mock('../src/stremio/client', () => ({
    stremioClient: { post: jest.fn() },
    stremioLikesClient: { get: jest.fn() }
}));

jest.mock('../src/clients/trakt', () => ({
    traktClient: { get: jest.fn() },
    syncTraktRatings: jest.fn(),
    checkTraktHeartbeat: jest.fn()
}));

jest.mock('../src/indice', () => {
    const actual = jest.requireActual('../src/indice');
    return {
        ...actual,
        resolveImdbIds: jest.fn().mockResolvedValue({
            tt0133093: { tmdbId: 603, type: 'movie' }
        })
    };
});

jest.mock('../src/cache/cacheInstances', () => ({
    hybridRecommendationsCache: {
        getWithStatus: jest.fn(),
        set: jest.fn().mockResolvedValue(null),
        delete: jest.fn().mockResolvedValue(null),
        clear: jest.fn().mockResolvedValue(null)
    }
}));

jest.mock('../src/pool/composer', () => ({
    composeCandidateIds: jest.fn().mockResolvedValue([]),
    fetchPopularFallbackIds: jest.fn().mockResolvedValue([])
}));

const { syncIncrementalRecommendations } = require('../src/library/syncRecommendations');
const { serveHybridCatalog } = require('../src/stremio/hybridServing');
const { stremioClient, stremioLikesClient } = require('../src/stremio/client');
const { traktClient } = require('../src/clients/trakt');
const UserAccount = require('../src/models/UserAccount');
const TasteProfile = require('../src/models/TasteProfile');
const WatchHistory = require('../src/library/models/WatchHistory');
const { hybridRecommendationsCache } = require('../src/cache/cacheInstances');

const FIXED_NOW = new Date('2026-10-10T12:00:00.000Z');
const H = 60 * 60 * 1000;

describe('FIX 1: sync Stremio disaccoppiata da Trakt e cold-start', () => {
    beforeEach(() => {
        jest.clearAllMocks();
        process.env.TRAKT_CLIENT_ID = 'test-trakt-id';
    });

    it('scrive i segnali Stremio anche quando traktToken e tmdbApiKey sono assenti', async () => {
        UserAccount.findOne.mockReturnValue({
            lean: jest.fn().mockResolvedValue({
                userId: 'user_no_trakt',
                addonUuid: 'uuid_no_trakt',
                apiKeys: { stremio: 'stremio-auth-1' }
            })
        });

        stremioLikesClient.get.mockImplementation(async (url) => {
            if (url.includes('/getAddonKey')) return { data: { key: 'addon-key-1' } };
            if (url.includes('stremio-loved-movie')) {
                return { data: { metas: [{ id: 'tt0133093', type: 'movie', name: 'The Matrix' }] } };
            }
            return { data: { metas: [] } };
        });
        stremioClient.post.mockResolvedValue({ data: { result: [] } });

        const userConfig = {
            userId: 'user_no_trakt',
            apiKeys: { stremio: 'stremio-auth-1' },
            lastStremioSync: null,
            nextSyncInterval: null
        };

        const synced = await syncIncrementalRecommendations(
            'user_no_trakt',
            'movie',
            null,
            null,
            'global',
            userConfig,
            { now: FIXED_NOW }
        );

        expect(synced).toBe(true);
        expect(traktClient.get).not.toHaveBeenCalled();
        expect(WatchHistory.bulkWrite).toHaveBeenCalledTimes(1);

        const bulkOps = WatchHistory.bulkWrite.mock.calls[0][0];
        expect(bulkOps).toHaveLength(1);
        expect(bulkOps[0].updateOne.filter).toEqual({
            owner: 'user_no_trakt',
            context: 'global',
            tmdbId: 603,
            type: 'movie'
        });
        expect(bulkOps[0].updateOne.update.$set.signals).toEqual([
            { type: 'loved', source: 'stremio' }
        ]);
    });

    it('serveHybridCatalog sincronizza Stremio anche con profilo cold-start (null) e senza traktToken', async () => {
        TasteProfile.findOne.mockResolvedValue(null);
        UserAccount.findOne.mockReturnValue({
            lean: jest.fn().mockResolvedValue({
                userId: 'user_cold',
                addonUuid: 'uuid_cold',
                apiKeys: { stremio: 'stremio-auth-cold' }
            })
        });

        stremioLikesClient.get.mockImplementation(async (url) => {
            if (url.includes('/getAddonKey')) return { data: { key: 'addon-key-cold' } };
            if (url.includes('stremio-liked-movie')) {
                return { data: { metas: [{ id: 'tt0133093', type: 'movie', name: 'The Matrix' }] } };
            }
            return { data: { metas: [] } };
        });
        stremioClient.post.mockResolvedValue({ data: { result: [] } });

        const userConfig = {
            userId: 'user_cold',
            addonUuid: 'uuid_cold',
            activeProfileId: 'global',
            apiKeys: { stremio: 'stremio-auth-cold' },
            profiles: [{ id: 'global', name: 'Global', settings: {} }],
            lastStremioSync: null
        };

        await serveHybridCatalog('yaca_mondi_movies', 0, null, null, 'user_cold', 'global', userConfig);
        await new Promise(resolve => setTimeout(resolve, 25));

        expect(WatchHistory.bulkWrite).toHaveBeenCalledTimes(1);
        const bulkOps = WatchHistory.bulkWrite.mock.calls[0][0];
        expect(bulkOps[0].updateOne.update.$set.signals).toEqual([
            { type: 'liked', source: 'stremio' }
        ]);
        expect(hybridRecommendationsCache.delete).toHaveBeenCalled();
    });

    afterEach(() => {
        jest.useRealTimers();
    });

    it('serveHybridCatalog sincronizza Stremio quando la cadenza Stremio (8h) è scaduta anche se TasteProfile è fresco (<12h)', async () => {
        jest.useFakeTimers({ now: FIXED_NOW, doNotFake: ['setTimeout', 'nextTick', 'setImmediate'] });
        const nineHoursAgo = new Date(FIXED_NOW.getTime() - 9 * H);
        TasteProfile.findOne.mockResolvedValue({ owner: 'user_9h', context: 'global', lastUpdated: nineHoursAgo });
        UserAccount.findOne.mockReturnValue({
            lean: jest.fn().mockResolvedValue({
                userId: 'user_9h',
                addonUuid: 'uuid_9h',
                apiKeys: { stremio: 'stremio-auth-9h' }
            })
        });

        stremioLikesClient.get.mockImplementation(async (url) => {
            if (url.includes('/getAddonKey')) return { data: { key: 'addon-key-9h' } };
            if (url.includes('stremio-loved-movie')) {
                return { data: { metas: [{ id: 'tt0133093', type: 'movie', name: 'The Matrix' }] } };
            }
            return { data: { metas: [] } };
        });
        stremioClient.post.mockResolvedValue({ data: { result: [] } });

        const userConfig = {
            userId: 'user_9h',
            addonUuid: 'uuid_9h',
            activeProfileId: 'global',
            apiKeys: { stremio: 'stremio-auth-9h' },
            profiles: [{ id: 'global', name: 'Global', settings: {} }],
            lastStremioSync: nineHoursAgo,
            nextSyncInterval: 8 * H
        };

        await serveHybridCatalog('yaca_mondi_movies', 0, null, null, 'user_9h', 'global', userConfig);
        await new Promise(resolve => setTimeout(resolve, 25));

        expect(WatchHistory.bulkWrite).toHaveBeenCalledTimes(1);
    });
});
