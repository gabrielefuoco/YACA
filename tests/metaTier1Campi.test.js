/**
 * Ticket 04 — Meta Tier 1 completo: `genres`, `runtime`, `trailers` + bump cache `meta_v3`.
 *
 * Cosa misura:
 * - `getDuckDbMetaDetails` valorizza `genres` (nomi, non soli id), `runtime` (`"${min}m"` solo
 *   per i film, gestendo anche `BigInt` di DuckDB) e `trailers` (`[{ source, type: 'Trailer' }]`);
 * - `metaHandler` con cache fredda interroga il descrittore con namespace `meta_v3` (non `meta_v2`),
 *   così le vecchie schede prive dei tre campi non vengono riusate.
 */
const mockCacheLeggi = jest.fn(async () => ({ value: null, status: 'miss' }));
const mockCacheScrivi = jest.fn(async () => {});

jest.mock('../src/cache', () => ({
    leggi: (...args) => mockCacheLeggi(...args),
    scrivi: (...args) => mockCacheScrivi(...args)
}));

jest.mock('../src/cache/CacheManager', () => {
    return class FakeCacheManager {
        getWithStatus() { return Promise.resolve({ value: null, status: 'miss' }); }
        set() { return Promise.resolve(); }
    };
});

jest.mock('../src/indice', () => ({
    getById: jest.fn(),
    getMetaDetails: jest.fn()
}));

jest.mock('../src/clients', () => ({
    translateImdbToTmdb: jest.fn(async () => null)
}));

const mockAnimeMappingStore = {
    resolveKitsu: jest.fn(() => null),
    resolveKitsuMovie: jest.fn(() => null),
    resolveTmdbFromKitsu: jest.fn(() => null),
    isAnimeTmdbId: jest.fn(() => false)
};

jest.mock('../src/anime', () => ({
    ...jest.requireActual('../src/anime'),
    animeMappingStore: mockAnimeMappingStore,
    mappingStore: mockAnimeMappingStore
}));

jest.mock('../src/clients/tmdb', () => ({
    getTmdbMetaDetails: jest.fn(async () => null),
    fetchTmdbEpisodes: jest.fn(async () => []),
    createTmdbClient: jest.fn(() => ({}))
}));

jest.mock('../src/indice/tier1LazyPromotion', () => ({
    schedulePromotion: jest.fn()
}));

const indice = require('../src/indice');
const { getDuckDbMetaDetails } = require('../src/indice/duckDbProvider');
const { metaHandler } = require('../src/stremio/meta');

describe('Ticket 04 — getDuckDbMetaDetails espone genres, runtime e trailers', () => {
    beforeEach(() => {
        jest.clearAllMocks();
    });

    test('film Tier 1 con genres JSON, runtime e trailer_key ⇒ meta completo', async () => {
        indice.getById.mockResolvedValueOnce({
            id: 329865n,
            imdb_id: 'tt2543164',
            title: 'Arrival',
            overview: 'Una linguista viene chiamata a comunicare con gli alieni.',
            poster_path: '/x2FJsf1ElAgr63Y3PNPtJrcmpoe.jpg',
            backdrop_path: '/yIZ1xendyqKvY3FGeeUYUd5X9Mm.jpg',
            release_date: '2016-11-11',
            vote_average: 7.6,
            vote_count: 17000n,
            popularity: 60n,
            runtime: 139,
            genres: JSON.stringify([
                { id: 18, name: 'Dramma' },
                { id: 878, name: 'Fantascienza' }
            ]),
            trailer_key: 'abc123xyz',
            original_language: 'en'
        });

        const meta = await getDuckDbMetaDetails(329865, 'movie');

        expect(meta).not.toBeNull();
        expect(meta.id).toBe('tmdb:329865');
        expect(meta.genres).toEqual(['Dramma', 'Fantascienza']);
        expect(meta.runtime).toBe('139m');
        expect(meta.trailers).toEqual([{ source: 'abc123xyz', type: 'Trailer' }]);
    });

    test('film Tier 1 con runtime BigInt e senza trailer_key ⇒ runtime stringato, trailers assente', async () => {
        indice.getById.mockResolvedValueOnce({
            id: 286217n,
            title: 'The Martian',
            runtime: 141n,
            genres: JSON.stringify([{ id: 18, name: 'Dramma' }]),
            original_language: 'en'
        });

        const meta = await getDuckDbMetaDetails(286217, 'movie');

        expect(meta.genres).toEqual(['Dramma']);
        expect(meta.runtime).toBe('141m');
        expect(meta.trailers).toBeUndefined();
    });

    test('serie Tier 1 ⇒ genres, runtime episodio e trailers presenti (Q6)', async () => {
        indice.getById.mockResolvedValueOnce({
            id: 1420n,
            name: 'New Girl',
            runtime: 22,
            number_of_seasons: 7n,
            genres: JSON.stringify([{ id: 35, name: 'Commedia' }]),
            trailer_key: 'ng_trailer',
            original_language: 'en'
        });

        const meta = await getDuckDbMetaDetails(1420, 'tv');

        expect(meta.genres).toEqual(['Commedia']);
        expect(meta.runtime).toBe('22m');
        expect(meta.trailers).toEqual([{ source: 'ng_trailer', type: 'Trailer' }]);
    });
});

describe('Ticket 04 — metaHandler usa il namespace di cache meta_v3', () => {
    beforeEach(() => {
        jest.clearAllMocks();
        mockCacheLeggi.mockResolvedValue({ value: null, status: 'miss' });
    });

    test('cache fredda su film Tier 1 ⇒ legge e scrive con metaDesc.nome === meta_v3 e restituisce i tre campi', async () => {
        indice.getMetaDetails.mockResolvedValueOnce({
            id: 'tmdb:329865',
            _tmdbId: 329865,
            type: 'movie',
            name: 'Arrival',
            description: 'Descrizione',
            genres: ['Dramma', 'Fantascienza'],
            runtime: '139m',
            trailers: [{ source: 'abc123xyz', type: 'Trailer' }],
            behaviorHints: { defaultVideoId: 'tmdb:329865' }
        });

        const res = await metaHandler({ type: 'movie', id: 'tmdb:329865' }, { apiKeys: { tmdb: 'k' } });

        expect(mockCacheLeggi).toHaveBeenCalledTimes(1);
        const descLetto = mockCacheLeggi.mock.calls[0][0];
        expect(descLetto.nome).toBe('meta_v3');

        expect(res.meta).not.toBeNull();
        expect(res.meta.genres).toEqual(['Dramma', 'Fantascienza']);
        expect(res.meta.runtime).toBe('139m');
        expect(res.meta.trailers).toEqual([{ source: 'abc123xyz', type: 'Trailer' }]);
    });
});
