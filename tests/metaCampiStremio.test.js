/**
 * Ticket 04 — I campi della scheda che Stremio legge (Q1–Q7).
 *
 * Verifica:
 * - Q1: `releaseInfo` a intervallo per le serie (`2021-2023`, `2021-`, `2021`)
 * - Q2: `released` top-level sul meta (ISO)
 * - Q3: `released` degli episodi con fuso del paese d'origine alle 20:00 locali (default 12:00 UTC)
 * - Q4: `links` sul percorso Tier-1 (DuckDB), senza homepage né social, lazy su `mapDuckDbRowToMeta`
 * - Q5: `hasScheduledVideos` calcolato su `status`/`in_production`
 * - Q6: `runtime` anche per le serie sul Tier-1
 * - Q7: `trailerStreams` (`{ name, ytId }`) derivato da `trailers` o da TMDB videos
 * - Regressione: le card di catalogo (`isMetaDetail` falso/assente) non ricevono i campi dettaglio
 */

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

const indice = require('../src/indice');
const {
    computeSeriesReleaseInfo,
    computeHasScheduledVideos,
    computeMetaReleased,
    computeEpisodeReleased,
    buildMetaLinks,
    deriveTrailerStreams
} = require('../src/infra/metaFields');
const { getDuckDbMetaDetails, mapDuckDbRowToMeta } = require('../src/indice/duckDbProvider');
const { fetchTmdbEpisodes } = require('../src/clients/tmdb');
const { sanitizeCatalogMeta } = require('../src/stremio/formatters/StremioFormatter');

describe('Ticket 04 — metaFields: releaseInfo (Q1)', () => {
    test('serie finita con anni diversi ⇒ "2021-2023"', () => {
        expect(computeSeriesReleaseInfo({
            first_air_date: '2021-03-10',
            last_air_date: '2023-11-22',
            status: 'Ended',
            in_production: false
        })).toBe('2021-2023');

        expect(computeSeriesReleaseInfo({
            first_air_date: '2021-03-10',
            last_air_date: '2023-11-22',
            status: 'Canceled',
            in_production: false
        })).toBe('2021-2023');
    });

    test('serie in corso ⇒ "2021-"', () => {
        expect(computeSeriesReleaseInfo({
            first_air_date: '2021-03-10',
            last_air_date: '2025-02-01',
            status: 'Returning Series',
            in_production: true
        })).toBe('2021-');

        expect(computeSeriesReleaseInfo({
            first_air_date: '2021-03-10',
            status: 'Returning Series',
            in_production: false
        })).toBe('2021-');

        expect(computeSeriesReleaseInfo({
            first_air_date: '2021-03-10',
            in_production: true
        })).toBe('2021-');
    });

    test('serie con anno inizio e fine coincidenti ⇒ "2021"', () => {
        expect(computeSeriesReleaseInfo({
            first_air_date: '2021-01-15',
            last_air_date: '2021-06-30',
            status: 'Ended',
            in_production: false
        })).toBe('2021');
    });

    test('serie senza status né in_production (riga parziale) ⇒ solo anno iniziale', () => {
        expect(computeSeriesReleaseInfo({
            first_air_date: '2021-01-15',
            last_air_date: '2023-06-30'
        })).toBe('2021');
    });

    test('gestisce oggetti Date', () => {
        expect(computeSeriesReleaseInfo({
            first_air_date: new Date('2020-05-01T00:00:00.000Z'),
            last_air_date: new Date('2024-09-10T00:00:00.000Z'),
            status: 'Ended'
        })).toBe('2020-2024');
    });
});

describe('Ticket 04 — metaFields: hasScheduledVideos (Q5)', () => {
    test('true solo per serie in corso', () => {
        expect(computeHasScheduledVideos({ status: 'Returning Series', in_production: true })).toBe(true);
        expect(computeHasScheduledVideos({ status: 'Returning Series', in_production: false })).toBe(true);
        expect(computeHasScheduledVideos({ status: 'In Production' })).toBe(true);
        expect(computeHasScheduledVideos({ in_production: true })).toBe(true);
    });

    test('false per serie finite, cancellate o senza stato', () => {
        expect(computeHasScheduledVideos({ status: 'Ended', in_production: false })).toBe(false);
        expect(computeHasScheduledVideos({ status: 'Ended', in_production: true })).toBe(false);
        expect(computeHasScheduledVideos({ status: 'Canceled' })).toBe(false);
        expect(computeHasScheduledVideos({ status: 'Cancelled' })).toBe(false);
        expect(computeHasScheduledVideos({})).toBe(false);
    });
});

describe('Ticket 04 — metaFields: released top-level (Q2) e episodi con fuso (Q3)', () => {
    test('released top-level: film usa release_date, serie usa first_air_date', () => {
        expect(computeMetaReleased({ release_date: '2016-11-11' }, true))
            .toBe('2016-11-11T00:00:00.000Z');
        expect(computeMetaReleased({ first_air_date: '2021-09-17' }, false))
            .toBe('2021-09-17T00:00:00.000Z');
        expect(computeMetaReleased({ release_date: new Date('2022-01-02T00:00:00.000Z') }, true))
            .toBe('2022-01-02T00:00:00.000Z');
        expect(computeMetaReleased({}, true)).toBeNull();
    });

    test('episodio in Italia (inverno CET UTC+1): 20:00 locali = 19:00Z — alle 01:00 italiane non è ancora uscito', () => {
        const released = computeEpisodeReleased('2026-01-15', ['IT']);
        expect(released).toBe('2026-01-15T19:00:00.000Z');

        const releasedMs = new Date(released).getTime();
        const at01Local = new Date('2026-01-15T00:00:00.000Z').getTime(); // 01:00 CET
        const at21Local = new Date('2026-01-15T20:00:00.000Z').getTime(); // 21:00 CET
        expect(releasedMs > at01Local).toBe(true);
        expect(releasedMs <= at21Local).toBe(true);
    });

    test('episodio in Italia (estate CEST UTC+2): 20:00 locali = 18:00Z', () => {
        expect(computeEpisodeReleased('2026-07-15', ['IT'])).toBe('2026-07-15T18:00:00.000Z');
    });

    test('episodio US (America/New_York): inverno EST 20:00 = 01:00Z giorno dopo; estate EDT = 00:00Z giorno dopo', () => {
        expect(computeEpisodeReleased('2026-01-15', ['US'])).toBe('2026-01-16T01:00:00.000Z');
        expect(computeEpisodeReleased('2026-07-15', ['US'])).toBe('2026-07-16T00:00:00.000Z');
    });

    test('episodio JP (Asia/Tokyo): 20:00 JST = 11:00Z', () => {
        expect(computeEpisodeReleased('2026-01-15', [{ iso_3166_1: 'JP', name: 'Japan' }]))
            .toBe('2026-01-15T11:00:00.000Z');
    });

    test('paese sconosciuto o assente ⇒ mezzogiorno UTC', () => {
        expect(computeEpisodeReleased('2026-01-15', null)).toBe('2026-01-15T12:00:00.000Z');
        expect(computeEpisodeReleased('2026-01-15', ['ZZ'])).toBe('2026-01-15T12:00:00.000Z');
        expect(computeEpisodeReleased('2026-01-15', [])).toBe('2026-01-15T12:00:00.000Z');
    });

    test('fetchTmdbEpisodes applica il fuso orario del paese passato', async () => {
        const client = {
            async get() {
                return {
                    data: {
                        id: 777,
                        'season/1': {
                            season_number: 1,
                            episodes: [{
                                season_number: 1,
                                episode_number: 1,
                                name: 'Pilota',
                                overview: 'Trama completa episodio',
                                air_date: '2026-01-15',
                                still_path: '/s.jpg'
                            }]
                        }
                    }
                };
            }
        };

        const videos = await fetchTmdbEpisodes(client, 777, 1, 'tt0000777', 'it', ['IT']);
        expect(videos).toHaveLength(1);
        expect(videos[0].released).toBe('2026-01-15T19:00:00.000Z');
    });
});

describe('Ticket 04 — links Tier-1 (Q4), runtime serie (Q6), trailerStreams (Q7)', () => {
    beforeEach(() => {
        jest.clearAllMocks();
    });

    test('getDuckDbMetaDetails film costruisce links completi (senza homepage né social), released e trailerStreams', async () => {
        indice.getById.mockResolvedValueOnce({
            id: 27205n,
            imdb_id: 'tt1375666',
            title: 'Inception',
            release_date: '2010-07-16',
            runtime: 148,
            genres: JSON.stringify([{ id: 28, name: 'Azione' }, { id: 878, name: 'Fantascienza' }]),
            directors: JSON.stringify([{ id: 525, name: 'Christopher Nolan' }]),
            writers: JSON.stringify([{ id: 525, name: 'Christopher Nolan' }]),
            cast: JSON.stringify([
                { id: 1, name: 'Leonardo DiCaprio' },
                { id: 2, name: 'Joseph Gordon-Levitt' },
                { id: 3, name: 'Elliot Page' },
                { id: 4, name: 'Tom Hardy' },
                { id: 5, name: 'Ken Watanabe' },
                { id: 6, name: 'Cillian Murphy' }
            ]),
            keywords: JSON.stringify([
                { id: 1, name: 'dream' },
                { id: 2, name: 'heist' },
                { id: 3, name: 'subconscious' },
                { id: 4, name: 'memory' },
                { id: 5, name: 'architecture' },
                { id: 6, name: 'extra' }
            ]),
            collection_name: 'Sogni Saga',
            trailer_key: 'YoHD9XEInc0',
            homepage: 'https://example.com',
            original_language: 'en'
        });

        const meta = await getDuckDbMetaDetails(27205, 'movie');

        expect(meta.released).toBe('2010-07-16T00:00:00.000Z');
        expect(meta.runtime).toBe('148m');
        expect(meta.trailers).toEqual([{ source: 'YoHD9XEInc0', type: 'Trailer' }]);
        expect(meta.trailerStreams).toEqual([{ name: 'Trailer', ytId: 'YoHD9XEInc0' }]);

        expect(meta.links).toEqual(expect.arrayContaining([
            { name: 'Azione', category: 'Generi', url: 'stremio:///search?search=Azione' },
            { name: 'Christopher Nolan', category: 'Regia', url: 'stremio:///search?search=Christopher%20Nolan' },
            { name: 'Christopher Nolan', category: 'Sceneggiatura', url: 'stremio:///search?search=Christopher%20Nolan' },
            { name: 'Leonardo DiCaprio', category: 'Cast', url: 'stremio:///search?search=Leonardo%20DiCaprio' },
            { name: 'dream', category: 'Tema', url: 'stremio:///search?search=dream' },
            { name: 'Sogni Saga', category: 'Saga', url: 'stremio:///search?search=Sogni%20Saga' },
            { name: 'IMDb', category: 'ID Esterni', url: 'https://www.imdb.com/title/tt1375666' }
        ]));

        // Limiti: cast max 5, tema max 5; niente homepage/social sul Tier-1
        expect(meta.links.filter(l => l.category === 'Cast')).toHaveLength(5);
        expect(meta.links.filter(l => l.category === 'Tema')).toHaveLength(5);
        expect(meta.links.some(l => l.category === 'Social' || l.category === 'Link')).toBe(false);
    });

    test('getDuckDbMetaDetails serie: releaseInfo intervallo, hasScheduledVideos, runtime episodio, networks e created_by', async () => {
        indice.getById.mockResolvedValueOnce({
            id: 1396n,
            imdb_id: 'tt0903747',
            name: 'Breaking Bad',
            first_air_date: '2008-01-20',
            last_air_date: '2013-09-29',
            status: 'Ended',
            in_production: false,
            runtime: 47n,
            number_of_seasons: 5n,
            genres: JSON.stringify([{ id: 18, name: 'Dramma' }]),
            created_by: JSON.stringify([{ id: 66633, name: 'Vince Gilligan' }]),
            networks: JSON.stringify([{ id: 174, name: 'AMC' }]),
            original_language: 'en'
        });

        const endedMeta = await getDuckDbMetaDetails(1396, 'tv');
        expect(endedMeta.releaseInfo).toBe('2008-2013');
        expect(endedMeta.released).toBe('2008-01-20T00:00:00.000Z');
        expect(endedMeta.behaviorHints).toEqual({ hasScheduledVideos: false });
        expect(endedMeta.runtime).toBe('47m');
        expect(endedMeta.links).toEqual(expect.arrayContaining([
            { name: 'Vince Gilligan', category: 'Creato da', url: 'stremio:///search?search=Vince%20Gilligan' },
            { name: 'AMC', category: 'Network', url: 'stremio:///search?search=AMC' },
            { name: 'IMDb', category: 'ID Esterni', url: 'https://www.imdb.com/title/tt0903747' }
        ]));

        indice.getById.mockResolvedValueOnce({
            id: 95396n,
            name: 'Scissione',
            first_air_date: '2022-02-18',
            status: 'Returning Series',
            in_production: true,
            runtime: 50,
            number_of_seasons: 2n,
            genres: JSON.stringify([{ id: 18, name: 'Dramma' }]),
            original_language: 'en'
        });

        const ongoingMeta = await getDuckDbMetaDetails(95396, 'tv');
        expect(ongoingMeta.releaseInfo).toBe('2022-');
        expect(ongoingMeta.behaviorHints).toEqual({ hasScheduledVideos: true });
        expect(ongoingMeta.runtime).toBe('50m');
    });

    test('mapDuckDbRowToMeta calcola links in modo pigro e espone released e releaseInfo', () => {
        const parseSpy = jest.spyOn(JSON, 'parse');
        const row = {
            id: 1396,
            imdb_id: 'tt0903747',
            name: 'Breaking Bad',
            first_air_date: '2008-01-20',
            last_air_date: '2013-09-29',
            status: 'Ended',
            in_production: false,
            genres: JSON.stringify([{ id: 18, name: 'Dramma' }]),
            keywords: JSON.stringify([{ id: 1, name: 'chemistry' }]),
            cast: JSON.stringify([{ id: 1, name: 'Bryan Cranston' }]),
            created_by: JSON.stringify([{ id: 2, name: 'Vince Gilligan' }]),
            networks: JSON.stringify([{ id: 3, name: 'AMC' }])
        };

        const meta = mapDuckDbRowToMeta(row, false);
        expect(meta.releaseInfo).toBe('2008-2013');
        expect(meta.released).toBe('2008-01-20T00:00:00.000Z');
        // Solo genres e keywords vengono parsati eagerly
        expect(parseSpy).toHaveBeenCalledTimes(2);

        expect(meta.links).toEqual(expect.arrayContaining([
            { name: 'Dramma', category: 'Generi', url: 'stremio:///search?search=Dramma' },
            { name: 'Vince Gilligan', category: 'Creato da', url: 'stremio:///search?search=Vince%20Gilligan' },
            { name: 'Bryan Cranston', category: 'Cast', url: 'stremio:///search?search=Bryan%20Cranston' },
            { name: 'chemistry', category: 'Tema', url: 'stremio:///search?search=chemistry' },
            { name: 'AMC', category: 'Network', url: 'stremio:///search?search=AMC' },
            { name: 'IMDb', category: 'ID Esterni', url: 'https://www.imdb.com/title/tt0903747' }
        ]));
        parseSpy.mockRestore();
    });

    test('buildMetaLinks ritorna undefined quando non ci sono link', () => {
        expect(buildMetaLinks({}, true)).toBeUndefined();
    });

    test('deriveTrailerStreams proietta { source, type, name } in { name, ytId }', () => {
        expect(deriveTrailerStreams([
            { source: 'abc', type: 'Trailer' },
            { source: 'def', type: 'Trailer', name: 'Trailer Ufficiale IT' }
        ])).toEqual([
            { name: 'Trailer', ytId: 'abc' },
            { name: 'Trailer Ufficiale IT', ytId: 'def' }
        ]);
        expect(deriveTrailerStreams([])).toBeUndefined();
    });

    test('sanitizeCatalogMeta espone released/trailerStreams/links solo con isMetaDetail: true', () => {
        const item = {
            id: 'tmdb:27205',
            type: 'movie',
            name: 'Inception',
            poster: 'https://image.tmdb.org/t/p/w500/p.jpg',
            releaseInfo: '2010',
            released: '2010-07-16T00:00:00.000Z',
            trailers: [{ source: 'YoHD9XEInc0', type: 'Trailer' }],
            links: [{ name: 'Azione', category: 'Generi', url: 'stremio:///search?search=Azione' }],
            runtime: '148m'
        };

        const card = sanitizeCatalogMeta(item, { isMetaDetail: false });
        expect(card.released).toBeUndefined();
        expect(card.trailers).toBeUndefined();
        expect(card.trailerStreams).toBeUndefined();
        expect(card.links).toBeUndefined();
        expect(card.runtime).toBeUndefined();

        const detail = sanitizeCatalogMeta(item, { isMetaDetail: true });
        expect(detail.released).toBe('2010-07-16T00:00:00.000Z');
        expect(detail.trailers).toEqual([{ source: 'YoHD9XEInc0', type: 'Trailer' }]);
        expect(detail.trailerStreams).toEqual([{ name: 'Trailer', ytId: 'YoHD9XEInc0' }]);
        expect(detail.links).toEqual(item.links);
        expect(detail.runtime).toBe('148m');
    });
});
