/**
 * Behavioural test for A3:
 * Local DuckDB resolution in `idrataEImpaginaCandidati` must not incur `delayMs: 150`
 * sleeps, while real TMDB HTTP misses remain rate-limited (~150 ms spacing).
 */

const indice = require('../src/indice');
const tmdb = require('../src/clients/tmdb');
const { idrataEImpaginaCandidati } = require('../src/stremio/idratazione');

describe('A3: idratazione skips rate-limit sleep on local resolution', () => {
    afterEach(() => {
        jest.restoreAllMocks();
    });

    test('20 local DuckDB items hydrate with zero TMDB calls and well under 150 ms', async () => {
        jest.spyOn(indice, 'getDuckDbMetaDetails').mockImplementation(async (id) => ({
            rawTMDB: {
                id: Number(id),
                title: `Film ${id}`,
                poster_path: `/p${id}.jpg`,
                backdrop_path: `/b${id}.jpg`,
                vote_average: 7.5,
                genres: [{ id: 18 }],
                keywords: { keywords: [] }
            }
        }));
        const tmdbSpy = jest.spyOn(tmdb, 'getTmdbMovieDetails').mockResolvedValue(null);

        const ids = Array.from({ length: 20 }, (_, i) => 100 + i);
        const t0 = Date.now();
        const cards = await idrataEImpaginaCandidati({
            recommendationIds: ids,
            skip: 0,
            limit: 20,
            tmdbApiKey: 'test-key',
            mediaType: 'movie'
        });
        const elapsedMs = Date.now() - t0;

        expect(cards).toHaveLength(20);
        expect(cards.map(c => c.id)).toEqual(ids.map(id => `tmdb:${id}`));
        expect(tmdbSpy).not.toHaveBeenCalled();
        expect(elapsedMs).toBeLessThan(150);
    });

    test('real TMDB network misses still pace calls at >= 150 ms', async () => {
        jest.spyOn(indice, 'getDuckDbMetaDetails').mockResolvedValue(null);
        const callTimes = [];
        jest.spyOn(tmdb, 'getTmdbMovieDetails').mockImplementation(async (_key, id, _type, opts) => {
            if (opts && opts.cacheOnly) return null;
            callTimes.push(Date.now());
            return { id: Number(id), title: `Net ${id}`, genres: [], keywords: { keywords: [] } };
        });

        const cards = await idrataEImpaginaCandidati({
            recommendationIds: [1, 2, 3],
            skip: 0,
            limit: 3,
            tmdbApiKey: 'test-key',
            mediaType: 'movie'
        });

        expect(cards.map(c => c.id)).toEqual(['tmdb:1', 'tmdb:2', 'tmdb:3']);
        expect(callTimes).toHaveLength(3);
        expect(callTimes[2] - callTimes[0]).toBeGreaterThanOrEqual(250);
    });
});
