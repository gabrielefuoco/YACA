/**
 * Ticket 01 (grafo-v2):
 * a) `med` in righeDelGrafo non collassa null/'all' a 'series': null significa entrambi i medium.
 * b) `cachedProfileShelves` è chiavata su (profilo, medium, versioni.artefatto, versioni.ricetta),
 *    con bypass in scrittura/lettura se le versioni sono ignote; al cambio versioni il manifest si ricalcola.
 */

const axios = require('axios');
const graphClient = require('../src/clients/graphClient');
const library = require('../src/library');
const { shelvesCache } = require('../src/cache/cacheInstances');
const { buildShelfCacheKey } = require('../src/cache/shelfKey');
const {
    righeDelGrafo,
    getCachedProfileShelves,
    setCachedProfileShelves,
    clearCachedProfileShelves
} = require('../src/pool');
const { resolveProfileShelves } = require('../src/stremio/shelvesResolver');
const { buildManifest } = require('../src/stremio/manifest');

describe('Ticket 01: med null e chiave versioni del manifest', () => {
    beforeEach(() => {
        jest.clearAllMocks();
        clearCachedProfileShelves();
        shelvesCache.clear();
        graphClient.resetHealthCache();
    });

    afterEach(() => {
        jest.restoreAllMocks();
        clearCachedProfileShelves();
        shelvesCache.clear();
        graphClient.resetHealthCache();
    });

    describe('a) med non collassa null a series', () => {
        test('righeDelGrafo passa medium: null a graphClient.scaffali quando ctx.mediaType è null (e non usa series)', async () => {
            jest.spyOn(library, 'semiDi').mockResolvedValue({
                seeds: new Map([['603', 4]]),
                tipi: new Map([['603', 'loved']]),
                ultimaVisione: new Map(),
                plays: new Map([['603', 1]]),
                counts: { loved: 1, liked: 0, watched: 0, library: 0 }
            });
            jest.spyOn(graphClient, 'getGraphHealthVersionsCached').mockReturnValue({
                artefatto: 'art_1',
                ricetta: 'ric_1'
            });
            const scaffaliSpy = jest.spyOn(graphClient, 'scaffali').mockResolvedValue({
                contratto: 2,
                versioni: { artefatto: 'art_1', ricetta: 'ric_1' },
                scaffali: [
                    {
                        catalog_id: 'yaca_603_movie',
                        nome: 'Sci-Fi',
                        medium: 'movie',
                        titoli: [{ key: 'movie:604', tmdbId: 604, medium: 'movie', punteggio: 0.9 }]
                    },
                    {
                        catalog_id: 'yaca_603_series',
                        nome: 'Sci-Fi (serie)',
                        medium: 'series',
                        titoli: [{ key: 'tv:1399', tmdbId: 1399, medium: 'series', punteggio: 0.85 }]
                    }
                ]
            });

            const assigned = {};
            const sharedState = {};
            await righeDelGrafo(
                { userId: 'u_med', context: 'p_med', mediaType: null, userConfig: {} },
                {
                    assigned,
                    sharedState,
                    rawTraktResult: { traktAvailable: true, ids: [{ id: 999 }] }
                }
            );

            expect(scaffaliSpy).toHaveBeenCalledTimes(1);
            const [semiInviati, optsInviati] = scaffaliSpy.mock.calls[0];
            expect(optsInviati.medium).toBeNull();
            // I semi Trakt e di libreria mantengono un medium valido per il servizio Python
            for (const s of semiInviati) {
                expect(['movie', 'series']).toContain(s.medium);
            }
            // Cache key per null corrisponde a 'all', distinta da 'series' e 'movie'
            const keyNull = buildShelfCacheKey({ semi: semiInviati, medium: null, versioni: { artefatto: 'art_1', ricetta: 'ric_1' } });
            const keySeries = buildShelfCacheKey({ semi: semiInviati, medium: 'series', versioni: { artefatto: 'art_1', ricetta: 'ric_1' } });
            expect(keyNull).not.toBe(keySeries);

            // Entrambi i medium restano preservati nella cache RAM
            expect(getCachedProfileShelves('p_med', 'movie')).toHaveLength(1);
            expect(getCachedProfileShelves('p_med', 'series')).toHaveLength(1);
        });

        test('righeDelGrafo mantiene medium esplicito movie e series, e graphClient.scaffali omette medium su null', async () => {
            jest.spyOn(library, 'semiDi').mockResolvedValue({
                seeds: new Map([['603', 4]]),
                tipi: new Map([['603', 'watched']]),
                ultimaVisione: new Map(),
                plays: new Map(),
                counts: { loved: 0, liked: 0, watched: 1, library: 0 }
            });
            jest.spyOn(graphClient, 'getGraphHealthVersionsCached').mockReturnValue({
                artefatto: 'art_1',
                ricetta: 'ric_1'
            });
            const scaffaliSpy = jest.spyOn(graphClient, 'scaffali').mockResolvedValue({ scaffali: [] });

            await righeDelGrafo({ userId: 'u1', context: 'p1', mediaType: 'movie', userConfig: {} }, { assigned: {} });
            expect(scaffaliSpy.mock.calls[0][1].medium).toBe('movie');

            shelvesCache.clear();
            await righeDelGrafo({ userId: 'u1', context: 'p1', mediaType: 'series', userConfig: {} }, { assigned: {} });
            expect(scaffaliSpy.mock.calls[1][1].medium).toBe('series');

            scaffaliSpy.mockRestore();
            const postSpy = jest.spyOn(axios, 'post').mockResolvedValueOnce({
                status: 200,
                data: { ok: true, scaffali: [] }
            });
            await graphClient.scaffali([{ tmdbId: 603, medium: 'movie', plays: 1 }], { medium: null });
            expect(postSpy).toHaveBeenCalledTimes(1);
            expect(postSpy.mock.calls[0][1]).not.toHaveProperty('medium');
        });
    });

    describe('b) cachedProfileShelves include versioni del grafo e fa bypass se ignote', () => {
        test('chiave diversa (artefatto o ricetta cambiati) -> cache mancata', () => {
            const v1 = { artefatto: 'art_A', ricetta: 'ric_1' };
            const v2Ricetta = { artefatto: 'art_A', ricetta: 'ric_2' };
            const v2Artefatto = { artefatto: 'art_B', ricetta: 'ric_1' };

            const shelvesV1 = [{ catalog_id: 'yaca_1_movie', nome: 'Docufiction true crime', medium: 'movie' }];
            setCachedProfileShelves('prof_1', shelvesV1, 'movie', v1);

            expect(getCachedProfileShelves('prof_1', 'movie', v1)).toEqual(shelvesV1);
            expect(getCachedProfileShelves('prof_1', 'movie', v2Ricetta)).toBeNull();
            expect(getCachedProfileShelves('prof_1', 'movie', v2Artefatto)).toBeNull();
        });

        test('se le versioni del grafo sono ignote o parziali, NON si scrive in cache (bypass)', () => {
            const shelves = [{ catalog_id: 'yaca_1_movie', nome: 'Temporaneo', medium: 'movie' }];

            jest.spyOn(graphClient, 'getGraphHealthVersionsCached').mockReturnValue(null);
            setCachedProfileShelves('prof_bypass', shelves, 'movie');
            expect(getCachedProfileShelves('prof_bypass', 'movie')).toBeNull();

            // Anche con versioni parziali (senza ricetta o senza artefatto) resta bypass
            setCachedProfileShelves('prof_bypass', shelves, 'movie', { artefatto: 'solo_art' });
            expect(getCachedProfileShelves('prof_bypass', 'movie', { artefatto: 'solo_art' })).toBeNull();
            setCachedProfileShelves('prof_bypass', shelves, 'movie', { ricetta: 'solo_ric' });
            expect(getCachedProfileShelves('prof_bypass', 'movie', { ricetta: 'solo_ric' })).toBeNull();
        });

        test('versioni cambiate -> resolveProfileShelves e buildManifest ricalcolano i nomi senza restart', async () => {
            let currentVersions = { artefatto: 'art_v1', ricetta: 'ric_vecchia' };
            jest.spyOn(graphClient, 'getGraphHealthVersions').mockImplementation(async () => currentVersions);
            jest.spyOn(graphClient, 'getGraphHealthVersionsCached').mockImplementation(() => currentVersions);

            jest.spyOn(library, 'semiDi').mockResolvedValue({
                seeds: new Map([['603', 4]]),
                tipi: new Map([['603', 'loved']]),
                ultimaVisione: new Map(),
                plays: new Map(),
                counts: { loved: 1, liked: 0, watched: 0, library: 0 }
            });

            const scaffaliSpy = jest.spyOn(graphClient, 'scaffali').mockImplementation(async (_semi, opts) => ({
                contratto: 2,
                versioni: currentVersions,
                scaffali: [
                    {
                        catalog_id: `yaca_100_${opts.medium}`,
                        nome: currentVersions.ricetta === 'ric_vecchia'
                            ? `Docufiction true crime (${opts.medium})`
                            : `Thriller psicologico (${opts.medium})`,
                        medium: opts.medium
                    }
                ]
            }));

            const userConfig = {
                userId: 'u_manifest',
                activeProfileId: 'p_manifest',
                profiles: [{ id: 'p_manifest', name: 'Principale', settings: {} }]
            };

            // 1. Prima chiamata con ricetta vecchia
            const shelves1 = await resolveProfileShelves({ userConfig });
            const manifest1 = buildManifest(userConfig, 'http://localhost:7000', 'u_manifest', { shelves: shelves1 });
            expect(manifest1.catalogs.map(c => c.name)).toContain('Docufiction true crime (movie)');
            expect(scaffaliSpy).toHaveBeenCalledTimes(2); // movie + series

            // 2. Seconda chiamata con stesse versioni -> hit RAM (0 chiamate al grafo)
            const shelves1Cached = await resolveProfileShelves({ userConfig });
            expect(shelves1Cached.map(s => s.nome)).toContain('Docufiction true crime (movie)');
            expect(scaffaliSpy).toHaveBeenCalledTimes(2);

            // 3. Deploy del grafo: cambia solo `ricetta`
            currentVersions = { artefatto: 'art_v1', ricetta: 'ric_nuova' };

            // buildManifest diretto senza options.shelves non rilegge la cache vecchia
            const manifestDirectMiss = buildManifest(userConfig, 'http://localhost:7000', 'u_manifest');
            expect(manifestDirectMiss.catalogs.map(c => c.name)).not.toContain('Docufiction true crime (movie)');

            // resolveProfileShelves + buildManifest ricalcola con i nuovi nomi senza clear/restart
            const shelves2 = await resolveProfileShelves({ userConfig });
            const manifest2 = buildManifest(userConfig, 'http://localhost:7000', 'u_manifest', { shelves: shelves2 });
            expect(scaffaliSpy).toHaveBeenCalledTimes(4); // movie + series ricalcolati
            expect(manifest2.catalogs.map(c => c.name)).toContain('Thriller psicologico (movie)');
            expect(manifest2.catalogs.map(c => c.name)).not.toContain('Docufiction true crime (movie)');
        });
    });
});
