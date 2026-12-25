/**
 * tests/ricercaTitoliTicket03.test.js
 *
 * Collaudo del Ticket 03 — ricerca titoli:
 * 1. `tipo=titolo` cerca SIA film SIA serie nelle fonti locali e in TMDB (`/search/multi`),
 *    e restituisce le serie attese (The Witcher 71912, Ted Lasso, The Good Place, The Sandman)
 *    anche quando esistono film omonimi o spin-off.
 * 2. Parametro `medium=movie|series`: filtra lato YACA sia nella porta `cerca()` sia nella
 *    rotta HTTP `GET /api/ricerca`, rifiutando valori non validi con 400.
 * 3. Forma unica canonica per ogni risultato:
 *      { id: "tmdb:<id>", tmdbId: <int>, type: "movie"|"series", name, releaseInfo?, poster?, vote_average? }
 *    Mai id numerico nudo, mai risultati senza `type`, mai persone (`media_type: "person"`).
 * 4. Deduplicazione medium-aware: film e serie con lo stesso id numerico (es. 12477) convivono.
 * 5. Prestazioni: fonti locali e TMDB girano in parallelo (non in sequenza) e le chiamate TMDB
 *    portano un timeout corto (<= 5s).
 */

const express = require('express');
const http = require('http');

jest.mock('../src/indice/duckDbProvider', () => {
    const actual = jest.requireActual('../src/indice/duckDbProvider');
    return {
        ...actual,
        getDuckDbCatalogFromFilters: jest.fn().mockResolvedValue([]),
        getDuckDbCatalogFromPreset: jest.fn().mockResolvedValue([]),
        getDuckDbMetaDetails: jest.fn().mockResolvedValue(null)
    };
});

jest.mock('../src/ricerca/tier2Search', () => ({
    searchTier2: jest.fn(() => []),
    searchLearnedTitles: jest.fn(async () => []),
    closeTier2Search: jest.fn()
}));

jest.mock('../src/api/middleware/sessione', () => {
    const actual = jest.requireActual('../src/api/middleware/sessione');
    return {
        ...actual,
        richiedeSessione: (req, _res, next) => {
            req.utenteId = 'u-test';
            req.contesto = { userId: 'u-test' };
            next();
        }
    };
});

const { getDuckDbCatalogFromFilters } = require('../src/indice/duckDbProvider');
const {
    cerca,
    mergeLocalWithTier2,
    normalizzaRisultatoTitolo,
    clearTitleSearchCache
} = require('../src/ricerca');

function assertFormaCanonina(item) {
    expect(typeof item.id).toBe('string');
    expect(item.id).toMatch(/^tmdb:\d+$/);
    expect(Number.isInteger(item.tmdbId)).toBe(true);
    expect(item.id).toBe(`tmdb:${item.tmdbId}`);
    expect(['movie', 'series']).toContain(item.type);
    expect(typeof item.name).toBe('string');
    expect(item.name.length).toBeGreaterThan(0);
    expect(item).not.toHaveProperty('media_type');
    expect(item).not.toHaveProperty('title');
    if (item.releaseInfo !== undefined) expect(typeof item.releaseInfo).toBe('string');
    if (item.poster !== undefined) expect(typeof item.poster).toBe('string');
    if (item.vote_average !== undefined) expect(typeof item.vote_average).toBe('number');
}

describe('Ticket 03 — ricerca titoli: film e serie, forma unica, prestazioni', () => {
    beforeEach(() => {
        jest.clearAllMocks();
        clearTitleSearchCache();
        getDuckDbCatalogFromFilters.mockResolvedValue([]);
    });

    describe('1. Film e serie insieme su tipo=titolo', () => {
        test('misura che The Witcher restituisca la serie 71912 anche con film/spin-off locali presenti', async () => {
            getDuckDbCatalogFromFilters.mockImplementation(async (_filters, type) => {
                if (type === 'movie') {
                    return [
                        { id: 'tmdb:751034', _tmdbId: 751034, type: 'movie', name: 'The Witcher: Nightmare of the Wolf', releaseInfo: '2021', imdbRating: '7.3' },
                        { id: 'tmdb:999001', _tmdbId: 999001, type: 'movie', name: 'Making The Witcher', releaseInfo: '2020' }
                    ];
                }
                if (type === 'series') {
                    return [
                        { id: 'tmdb:71912', _tmdbId: 71912, type: 'series', name: 'The Witcher', releaseInfo: '2019', imdbRating: '8.0', poster: 'https://image.tmdb.org/t/p/w500/witcher.jpg' }
                    ];
                }
                return [];
            });

            const mockClient = {
                get: jest.fn().mockResolvedValue({
                    data: {
                        results: [
                            { id: 71912, media_type: 'tv', name: 'The Witcher', first_air_date: '2019-12-20', vote_average: 8.0 },
                            { id: 751034, media_type: 'movie', title: 'The Witcher: Nightmare of the Wolf', release_date: '2021-08-23', vote_average: 7.3 },
                            { id: 12345, media_type: 'person', name: 'Henry Cavill' }
                        ]
                    }
                })
            };

            const res = await cerca({ q: 'The Witcher', tipo: 'titolo', cap: 5, client: mockClient });

            expect(getDuckDbCatalogFromFilters).toHaveBeenCalledWith({ _search: 'The Witcher' }, 'movie', 0, 20, {});
            expect(getDuckDbCatalogFromFilters).toHaveBeenCalledWith({ _search: 'The Witcher' }, 'series', 0, 20, {});
            expect(res.items.some(i => i.id === 'tmdb:71912' && i.type === 'series')).toBe(true);
            expect(res.items[0].id).toBe('tmdb:71912');
            expect(res.items.every(i => i.name !== 'Henry Cavill')).toBe(true);
            for (const item of res.items) assertFormaCanonina(item);
        });

        test.each([
            ['Ted Lasso', 97546, '2020-08-14', 'Ted Lasso'],
            ['The Good Place', 66573, '2016-09-19', 'The Good Place'],
            ['The Sandman', 90802, '2022-08-05', 'The Sandman']
        ])('misura che %s restituisca la serie attesa accanto a film omonimi', async (query, expectedSeriesId, firstAirDate, seriesName) => {
            getDuckDbCatalogFromFilters.mockImplementation(async (_filters, type) => {
                if (type === 'movie') {
                    return [
                        { id: 'tmdb:500001', _tmdbId: 500001, type: 'movie', name: `${query} (Documentary)`, releaseInfo: '1991' }
                    ];
                }
                if (type === 'series') {
                    return [
                        { id: `tmdb:${expectedSeriesId}`, _tmdbId: expectedSeriesId, type: 'series', name: seriesName, releaseInfo: firstAirDate.slice(0, 4), imdbRating: '8.2' }
                    ];
                }
                return [];
            });

            const mockClient = {
                get: jest.fn().mockResolvedValue({
                    data: {
                        results: [
                            { id: 500001, media_type: 'movie', title: `${query} (1991)`, release_date: '1991-01-01', vote_average: 5.1 },
                            { id: expectedSeriesId, media_type: 'tv', name: seriesName, first_air_date: firstAirDate, vote_average: 8.2 }
                        ]
                    }
                })
            };

            const res = await cerca({ q: query, tipo: 'titolo', cap: 5, client: mockClient });

            expect(res.items[0].id).toBe(`tmdb:${expectedSeriesId}`);
            expect(res.items[0].tmdbId).toBe(expectedSeriesId);
            expect(res.items[0].type).toBe('series');
            for (const item of res.items) assertFormaCanonina(item);
        });
    });

    describe('2. Parametro medium=movie|series', () => {
        test('misura che medium=series interroghi solo le serie (locale + TMDB /search/tv) e filtri i film', async () => {
            getDuckDbCatalogFromFilters.mockImplementation(async (_filters, type) => {
                if (type === 'series') {
                    return [{ id: 'tmdb:71912', _tmdbId: 71912, type: 'series', name: 'The Witcher', releaseInfo: '2019' }];
                }
                return [{ id: 'tmdb:751034', _tmdbId: 751034, type: 'movie', name: 'The Witcher: Nightmare of the Wolf', releaseInfo: '2021' }];
            });

            const mockClient = {
                get: jest.fn().mockResolvedValue({
                    data: {
                        results: [
                            { id: 71912, name: 'The Witcher', first_air_date: '2019-12-20', vote_average: 8.0 }
                        ]
                    }
                })
            };

            const res = await cerca({ q: 'The Witcher', tipo: 'titolo', medium: 'series', cap: 5, client: mockClient });

            expect(mockClient.get).toHaveBeenCalledWith(
                '/search/tv',
                expect.objectContaining({ timeout: expect.any(Number) })
            );
            expect(mockClient.get.mock.calls[0][1].timeout).toBeLessThanOrEqual(5000);
            expect(getDuckDbCatalogFromFilters).toHaveBeenCalledTimes(1);
            expect(getDuckDbCatalogFromFilters).toHaveBeenCalledWith({ _search: 'The Witcher' }, 'series', 0, 20, {});
            expect(res.items.length).toBeGreaterThan(0);
            expect(res.items.every(i => i.type === 'series')).toBe(true);
            for (const item of res.items) assertFormaCanonina(item);
        });

        test('misura che la rotta HTTP GET /api/ricerca accetti medium=series e rifiuti valori invalidi con 400', async () => {
            const app = express();
            app.use((req, _res, next) => {
                req.utenteId = 'u-test';
                req.contesto = { userId: 'u-test' };
                next();
            });
            app.use('/api/ricerca', require('../src/api/ricerca'));

            const server = await new Promise((resolve) => {
                const s = app.listen(0, '127.0.0.1', () => resolve(s));
            });
            const port = server.address().port;
            const getJson = (path) => new Promise((resolve, reject) => {
                http.get(`http://127.0.0.1:${port}${path}`, (res) => {
                    let body = '';
                    res.on('data', chunk => { body += chunk; });
                    res.on('end', () => resolve({ status: res.statusCode, json: JSON.parse(body) }));
                }).on('error', reject);
            });

            try {
                getDuckDbCatalogFromFilters.mockImplementation(async (_filters, type) => {
                    if (type === 'series') {
                        return [{ id: 'tmdb:71912', _tmdbId: 71912, type: 'series', name: 'The Witcher', releaseInfo: '2019' }];
                    }
                    return [{ id: 'tmdb:751034', _tmdbId: 751034, type: 'movie', name: 'The Witcher Film', releaseInfo: '2021' }];
                });

                const ok = await getJson('/api/ricerca?tipo=titolo&q=The%20Witcher&medium=series&limit=5');
                expect(ok.status).toBe(200);
                expect(ok.json.results.length).toBeGreaterThan(0);
                expect(ok.json.results.every(i => i.type === 'series')).toBe(true);
                for (const item of ok.json.results) assertFormaCanonina(item);

                const bad = await getJson('/api/ricerca?tipo=titolo&q=The%20Witcher&medium=podcast');
                expect(bad.status).toBe(400);
            } finally {
                await new Promise(resolve => server.close(resolve));
            }
        });
    });

    describe('3. Forma unica e deduplicazione medium-aware', () => {
        test('misura che normalizzaRisultatoTitolo scarti persone, id non validi e oggetti senza type', () => {
            expect(normalizzaRisultatoTitolo({ id: 123, media_type: 'person', name: 'Keanu Reeves' })).toBeNull();
            expect(normalizzaRisultatoTitolo({ id: 85720, name: 'Senza Tipo', vote_average: 7.5 })).toBeNull();
            expect(normalizzaRisultatoTitolo({ id: 'non-numerico', type: 'movie', name: 'Rotto' })).toBeNull();

            const normalized = normalizzaRisultatoTitolo({
                id: 85720,
                media_type: 'tv',
                name: 'Shadow and Bone',
                first_air_date: '2021-04-23',
                poster_path: '/abc.jpg',
                vote_average: 7.8
            });
            expect(normalized.item).toEqual({
                id: 'tmdb:85720',
                tmdbId: 85720,
                type: 'series',
                name: 'Shadow and Bone',
                releaseInfo: '2021',
                poster: 'https://image.tmdb.org/t/p/w500/abc.jpg',
                vote_average: 7.8
            });
        });

        test('misura che movie:12477 e series:12477 non si sovrascrivano in fusione', () => {
            const fusi = mergeLocalWithTier2(
                [{ id: 'tmdb:12477', _tmdbId: 12477, type: 'movie', name: 'La tomba delle lucciole' }],
                [{ id: 'tmdb:12477', _tmdbId: 12477, type: 'series', name: 'Serie Omonima ID' }]
            );
            expect(fusi).toHaveLength(2);
            expect(fusi.map(x => `${x.type}:${x._tmdbId}`)).toEqual(['movie:12477', 'series:12477']);
        });
    });

    describe('4. Prestazioni: esecuzione parallela locale + TMDB', () => {
        test('misura che locale e TMDB partano in parallelo (tempo < somma dei due ritardi)', async () => {
            const delay = (ms) => new Promise(resolve => setTimeout(resolve, ms));
            const events = [];

            getDuckDbCatalogFromFilters.mockImplementation(async (filters, type) => {
                if (!filters || !filters._search) return [];
                events.push(`local:${type}:start`);
                await delay(120);
                events.push(`local:${type}:end`);
                if (type === 'series') {
                    return [{ id: 'tmdb:71912', _tmdbId: 71912, type: 'series', name: 'The Witcher', releaseInfo: '2019' }];
                }
                return [{ id: 'tmdb:751034', _tmdbId: 751034, type: 'movie', name: 'The Witcher: Nightmare of the Wolf', releaseInfo: '2021' }];
            });

            const mockClient = {
                get: jest.fn(async () => {
                    events.push('tmdb:start');
                    await delay(120);
                    events.push('tmdb:end');
                    return {
                        data: {
                            results: [
                                { id: 71912, media_type: 'tv', name: 'The Witcher', first_air_date: '2019-12-20', vote_average: 8.0 }
                            ]
                        }
                    };
                })
            };

            const t0 = Date.now();
            const res = await cerca({ q: 'The Witcher', tipo: 'titolo', client: mockClient });
            const elapsed = Date.now() - t0;

            expect(res.items[0].id).toBe('tmdb:71912');
            // TMDB deve partire prima che le fonti locali finiscano.
            const tmdbStartIdx = events.indexOf('tmdb:start');
            const firstLocalEndIdx = events.findIndex(e => e.startsWith('local:') && e.endsWith(':end'));
            expect(tmdbStartIdx).toBeGreaterThanOrEqual(0);
            expect(tmdbStartIdx).toBeLessThan(firstLocalEndIdx);
            // Sequenziale sarebbe >= 240 ms; parallelo sta ben sotto.
            expect(elapsed).toBeLessThan(220);
        });
    });
});
