jest.mock('../src/library/models/UserLibraryItem', () => ({
    find: jest.fn()
}));

jest.mock('../src/library/ingestion/LibrarySyncService', () => ({
    syncLibraryForUser: jest.fn()
}));

const mockAnimeMappingStore = {
    statoAnime: jest.fn(() => null),
    resolveKitsu: jest.fn(() => null),
    resolveKitsuMovie: jest.fn(() => null),
    resolveTmdbFromKitsu: jest.fn(() => null),
    isAnimeTmdbId: jest.fn(() => false)
};

jest.mock('../src/anime/mapping', () => mockAnimeMappingStore);
jest.mock('../src/anime', () => ({
    ...jest.requireActual('../src/anime'),
    animeMappingStore: mockAnimeMappingStore,
    mappingStore: mockAnimeMappingStore
}));

jest.mock('../src/cache', () => ({
    leggi: jest.fn(async () => ({ status: 'miss', value: undefined })),
    scrivi: jest.fn(async () => {})
}));

jest.mock('../src/clients/tmdb', () => ({
    getTmdbMetaDetails: jest.fn(async () => null),
    createTmdbClient: jest.fn(() => ({})),
    resolveImdbId: jest.fn(async () => null),
    fetchTmdbEpisodes: jest.fn(async () => [])
}));

jest.mock('../src/indice/duckDbProvider', () => ({
    getDuckDbMetaDetails: jest.fn()
}));

const UserLibraryItem = require('../src/library/models/UserLibraryItem');
const duckDbStore = require('../src/indice/duckDbStore');
const { getDuckDbMetaDetails } = require('../src/indice/duckDbProvider');
const { getWatchlistCatalog } = require('../src/stremio/providers/WatchlistProvider');
const { metaHandler } = require('../src/stremio/meta');

function mockLibraryItems(items) {
    UserLibraryItem.find.mockReturnValue({
        sort: jest.fn().mockReturnValue({
            skip: jest.fn().mockReturnValue({
                limit: jest.fn().mockReturnValue({
                    lean: jest.fn().mockResolvedValue(items)
                })
            })
        })
    });
}

describe('Watchlist series: tipo e id tipizzato coerenti con il medium', () => {
    afterEach(() => {
        jest.restoreAllMocks();
        jest.clearAllMocks();
    });

    test('item watchlist con id presente solo in tv viene servito con type series e id tipizzato tmdb:tv:<id>', async () => {
        mockLibraryItems([
            { itemId: 'tmdb:202555', type: 'series', name: 'Daredevil: Rinascita', year: '2025' },
            { itemId: 'tmdb:46296', type: 'series', name: 'Spartacus', year: '2010' },
            { itemId: 'tt1442449', type: 'series', name: 'Spartacus', year: '2010' }
        ]);

        jest.spyOn(duckDbStore, 'query').mockImplementation(async (sql) => {
            if (sql.includes('FROM tv')) {
                return [
                    { id: 202555n, name: 'Daredevil: Rinascita', imdb_id: 'tt18923754' },
                    { id: 46296n, name: 'Spartacus', imdb_id: 'tt1442449' }
                ];
            }
            if (sql.includes('FROM movies')) {
                return [
                    { id: 46296n, title: 'Simon & Malou', name: 'Simon & Malou', imdb_id: 'tt1314241' }
                ];
            }
            return [];
        });

        const metas = await getWatchlistCatalog(
            'yaca_watchlist_series',
            'series',
            0,
            { addonUuid: 'uuid-test' },
            {}
        );

        expect(metas).toHaveLength(3);
        expect(metas[0].type).toBe('series');
        expect(metas[0].id).toBe('tmdb:tv:202555');
        expect(metas[1].type).toBe('series');
        expect(metas[1].id).toBe('tmdb:tv:46296');
        expect(metas[2].type).toBe('series');
        expect(metas[2].id).toBe('tt1442449');
    });

    test('metaHandler risolve tmdb:tv:<id> come serie e rifiuta tmdb:movie:<id> richiesto come series', async () => {
        getDuckDbMetaDetails.mockImplementation(async (tmdbId, mediaType) => {
            if (tmdbId === '202555' && mediaType === 'series') {
                return { id: 'tmdb:202555', type: 'series', name: 'Daredevil: Rinascita' };
            }
            return null;
        });

        const userConfig = { apiKeys: { tmdb: 'fake-key' } };
        const ok = await metaHandler({ type: 'series', id: 'tmdb:tv:202555' }, userConfig);
        expect(ok.meta).not.toBeNull();
        expect(ok.meta.type).toBe('series');
        expect(ok.meta.id).toBe('tmdb:tv:202555');

        const mismatched = await metaHandler({ type: 'series', id: 'tmdb:movie:550' }, userConfig);
        expect(mismatched.meta).toBeNull();
    });
});
