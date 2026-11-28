/**
 * Behavioural test for A2:
 * - `semiDaGrafo` queries only `skip + cap` IDs when all match, and falls back to the tail
 *   when filters drop items so output & order remain identical.
 * - `mapDuckDbRowToMeta` runs only 2 `JSON.parse` calls (genres, keywords) when unused
 *   `rawTMDB['watch/providers']` and `rawTMDB.credits` are not read, while still resolving
 *   them lazily on demand.
 */

const { compilaIntento, eseguiPiano } = require('../src/ricerca/compilatore');
const { mapDuckDbRowToMeta } = require('../src/indice/duckDbProvider');

describe('A2: semiDaGrafo slicing and lazy JSON.parse in mapDuckDbRowToMeta', () => {
    afterEach(() => {
        jest.restoreAllMocks();
    });

    test('requests only skip+cap IDs when all head neighbours exist in index', async () => {
        const vicini = jest.fn(async () => ({
            vicini: Array.from({ length: 100 }, (_, i) => ({ tmdbId: 1000 + i, medium: 'movie', punteggio: 100 - i }))
        }));
        const cerca = jest.fn(async (filtri) =>
            filtri.tmdbIds.map(id => ({ id: `tmdb:${id}`, _tmdbId: id }))
        );

        const piano = compilaIntento({ simile_a: [1] }, { risolviKeyword: () => null });
        const { items, motivi } = await eseguiPiano(piano, { type: 'movie', skip: 0, cap: 20, cerca, vicini });

        expect(motivi).toContain('simile:grafo');
        expect(cerca).toHaveBeenCalledTimes(1);
        expect(cerca.mock.calls[0][0].tmdbIds).toHaveLength(20);
        expect(items.map(i => i._tmdbId)).toEqual(Array.from({ length: 20 }, (_, i) => 1000 + i));
    });

    test('falls back to tail IDs when filters exclude head items, preserving exact 20-item page & order', async () => {
        const vicini = jest.fn(async () => ({
            vicini: Array.from({ length: 100 }, (_, i) => ({ tmdbId: 1 + i, medium: 'movie', punteggio: 100 - i }))
        }));
        const cerca = jest.fn(async (filtri) =>
            filtri.tmdbIds.filter(id => id % 2 === 0).map(id => ({ id: `tmdb:${id}`, _tmdbId: id }))
        );

        const piano = compilaIntento({ simile_a: [99], anno: [2010, 2020] }, { risolviKeyword: () => null });
        const { items } = await eseguiPiano(piano, { type: 'movie', skip: 0, cap: 20, cerca, vicini });

        expect(cerca).toHaveBeenCalledTimes(2);
        expect(cerca.mock.calls[0][0].tmdbIds).toHaveLength(20);
        expect(cerca.mock.calls[1][0].tmdbIds).toHaveLength(80);
        expect(items.map(i => i._tmdbId)).toEqual(Array.from({ length: 20 }, (_, i) => (i + 1) * 2));
    });

    test('mapDuckDbRowToMeta performs 2 JSON.parse calls unless watch/providers or credits are accessed', () => {
        const parseSpy = jest.spyOn(JSON, 'parse');
        const row = {
            id: 27205,
            title: 'Inception',
            genres: '[{"id":28,"name":"Action"}]',
            keywords: '[{"id":1,"name":"dream"}]',
            watch_providers_it: '{"flatrate":[{"provider_id":8}]}',
            watch_providers_us: '{"flatrate":[{"provider_id":1899}]}',
            cast: '[{"id":6193,"name":"Leonardo DiCaprio"}]',
            directors: '[{"id":525,"name":"Christopher Nolan"}]',
            writers: '[{"id":525,"name":"Christopher Nolan"}]'
        };

        const meta = mapDuckDbRowToMeta(row, true);
        expect(meta.genres).toEqual(['Action']);
        expect(meta.genre_ids).toEqual([28]);
        expect(meta.keywords).toEqual([{ id: 1, name: 'dream' }]);
        expect(parseSpy).toHaveBeenCalledTimes(2);

        expect(meta.rawTMDB['watch/providers'].results.IT.flatrate[0].provider_id).toBe(8);
        expect(meta.rawTMDB['watch/providers'].results.US.flatrate[0].provider_id).toBe(1899);
        expect(meta.rawTMDB.credits.cast[0].id).toBe(6193);
        expect(meta.rawTMDB.credits.crew).toHaveLength(2);
        expect(parseSpy).toHaveBeenCalledTimes(7);
    });
});
