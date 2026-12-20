/**
 * Decisioni condivise (grilling):
 * - manifest in modalità: `config.cataloghi[modo]` è l'unica verità; assente =
 *   seed di default (watchlist + scaffali correnti + preset mappabili), vuoto =
 *   niente; ricerca fissa in testa e poi l'ordine utente; watchlist disattivabili.
 * - ordinamento: preset_new_series_eps non ordinabile e ordine SQL su
 *   last_air_date; «Incassi» assente dal menu serie; creazioni con testo/intenti
 *   rispettano sortBy (anche multi-blocco); «Solo in italiano» canonico e stessa
 *   chiave di cache tra le due porte.
 */

const { buildManifest, getCatalogExtra, defaultExtra, presetExtra } = require('../src/stremio');
const { buildManifestFingerprint } = require('../src/stremio/fingerprint');
const { getPresets } = require('../src/catalog/presets');
const { catalogHandler } = require('../src/stremio/catalogHandler');
const cache = require('../src/cache');
const { eseguiPiano, eseguiPiani } = require('../src/ricerca/compilatore');
const { routeCatalogRequest } = require('../src/stremio/CatalogRouter');
const compilatore = require('../src/ricerca/compilatore');

function configModo({
    modo = 'generale',
    cataloghi = undefined,
    selectedPresets = ['preset_pop_movies', 'yaca_mondi_movies'],
    customCatalogs = []
} = {}) {
    const profiloId = `modo_${modo}`;
    const cfg = {
        activeProfileId: profiloId,
        activeModo: modo,
        configVersion: 'v-test',
        apiKeys: { tmdb: 'test-key' },
        profiles: [{
            id: profiloId,
            name: modo,
            modo,
            raw_ui_state: { selectedPresets },
            catalogs: [],
            settings: {}
        }],
        customCatalogs
    };
    if (cataloghi !== undefined) {
        cfg.cataloghi = cataloghi;
        cfg.config = { activeProfileId: profiloId, activeModo: modo, cataloghi };
    }
    return cfg;
}

const SCAFFALI = [
    { catalog_id: 'yaca_603_movie', nome: 'Film A', medium: 'movie', slot: 2 },
    { catalog_id: 'yaca_1399_series', nome: 'Serie B', medium: 'series', slot: 1 }
];

describe('Manifest in modalità: whitelist cataloghi[modo]', () => {
    beforeEach(() => { process.env.MODI_ABILITATI = '1'; });
    afterEach(() => { delete process.env.MODI_ABILITATI; jest.restoreAllMocks(); });

    test('chiave assente = seed di default: watchlist, scaffali correnti, preset mappabili (niente id legacy)', () => {
        const manifest = buildManifest(configModo(), 'http://x', 'u', { shelves: SCAFFALI });
        const ids = manifest.catalogs.map(c => c.id);

        expect(ids).toEqual([
            'yaca_search_standard',
            'yaca_search_standard',
            'yaca_watchlist_movies',
            'yaca_watchlist_series',
            'yaca_watchlist_anime',
            'yaca_1399_series',
            'yaca_603_movie',
            'preset_pop_movies'
        ]);
        expect(ids).not.toContain('yaca_mondi_movies');
    });

    test('array vuoto = niente attivo: solo le due ricerche fisse', () => {
        const manifest = buildManifest(configModo({ cataloghi: { generale: [] } }), 'http://x', 'u', { shelves: SCAFFALI });
        expect(manifest.catalogs.map(c => c.id)).toEqual(['yaca_search_standard', 'yaca_search_standard']);
    });

    test('la whitelist esplicita decide contenuto e ordine; gli scaffali non elencati spariscono', () => {
        const manifest = buildManifest(configModo({
            cataloghi: {
                generale: [
                    { id: 'yaca_watchlist_series', ordine: 0 },
                    { id: 'preset_pop_series', ordine: 1 },
                    { id: 'yaca_1399_series', ordine: 2 }
                ]
            }
        }), 'http://x', 'u', { shelves: SCAFFALI });

        const ids = manifest.catalogs.map(c => c.id);
        expect(ids).toEqual([
            'yaca_search_standard',
            'yaca_search_standard',
            'yaca_watchlist_series',
            'preset_pop_series',
            'yaca_1399_series'
        ]);
        expect(ids).not.toContain('yaca_watchlist_movies');
        expect(ids).not.toContain('yaca_603_movie');
    });

    test('la watchlist è disattivabile: non compare se non è nella whitelist', () => {
        const manifest = buildManifest(configModo({
            cataloghi: { generale: [{ id: 'preset_pop_movies', ordine: 0 }] }
        }), 'http://x', 'u', { shelves: [] });
        expect(manifest.catalogs.map(c => c.id)).not.toContain('yaca_watchlist_movies');
    });

    test('chiave assente e array vuoto hanno impronte diverse (due manifest diversi)', () => {
        const assente = buildManifestFingerprint(configModo(), { shelves: SCAFFALI });
        const vuoto = buildManifestFingerprint(configModo({ cataloghi: { generale: [] } }), { shelves: SCAFFALI });
        expect(assente).not.toBe(vuoto);
    });

    test('la modalità filtra medium e asse anime (film vs serie, bambini)', () => {
        const film = buildManifest(configModo({ modo: 'film' }), 'http://x', 'u', { shelves: SCAFFALI });
        expect(film.catalogs.map(c => c.id)).not.toContain('yaca_1399_series');
        expect(film.catalogs.map(c => c.id)).not.toContain('yaca_watchlist_anime');
        expect(film.catalogs.map(c => c.id)).toContain('yaca_603_movie');
    });
});

describe('Ordinamento: decisioni condivise', () => {
    test('«Incassi» non è nel menu sortBy delle serie; c\'è in quello dei film', () => {
        const movie = getCatalogExtra({ id: 'preset_pop_movies', type: 'movie' });
        const series = getCatalogExtra({ id: 'preset_pop_series', type: 'series' });

        expect(movie.find(e => e.name === 'sortBy').options).toContain('Incassi');
        expect(series.find(e => e.name === 'sortBy').options).not.toContain('Incassi');
        expect(series.find(e => e.name === 'sortBy').options).toEqual([
            'Popolarità', 'Voto Medio', 'Data di Uscita', 'Solo in italiano'
        ]);
    });

    test('preset_new_series_eps non è ordinabile e ordina per last_air_date in SQL', () => {
        const eps = getPresets().find(p => p.id === 'preset_new_series_eps');
        expect(eps.sortable).toBe(false);
        expect(eps.orderBy).toContain('last_air_date');
        expect(getCatalogExtra(eps)).toEqual(defaultExtra);
    });

    test('le creazioni con testo/intenti ricevono il menu sortBy (ora applicato)', () => {
        const creazione = { id: 'crea_testo_1', name: 'Creazione', type: 'series', testo: 'horror' };
        const extra = getCatalogExtra(creazione);
        expect(extra.find(e => e.name === 'sortBy')).toBeDefined();
        expect(extra.find(e => e.name === 'sortBy').options).not.toContain('Incassi');
    });

    test('eseguiPiano applica sortBy ai filtri passati alla ricerca locale', async () => {
        let visto = null;
        const cerca = jest.fn(async (filtri) => {
            visto = filtri;
            return [{ id: 'tmdb:1', vote_average: 7 }];
        });

        await eseguiPiano(
            { modo: 'filtri', filtri: { with_genres: '27' }, semi: [] },
            { type: 'movie', skip: 0, cap: 20, sortBy: 'vote_average.desc', cerca }
        );

        expect(visto.sort_by).toBe('vote_average.desc');
    });

    test('eseguiPiani multi-blocco: il sortBy esplicito vince sul consensus', async () => {
        const itemA = { id: 'tmdb:a', vote_average: 9, vote_count: 10, popularity: 1 };
        const itemB = { id: 'tmdb:b', vote_average: 8, vote_count: 10, popularity: 100 };
        const itemC = { id: 'tmdb:c', vote_average: 1, vote_count: 10, popularity: 50 };

        const cerca = jest.fn(async (filtri) => {
            if (filtri.with_genres === '27') return [itemA, itemB];
            return [itemB, itemC];
        });

        const piani = [
            { modo: 'filtri', filtri: { with_genres: '27' }, semi: [] },
            { modo: 'filtri', filtri: { with_genres: '35' }, semi: [] }
        ];

        const perVoto = await eseguiPiani(piani, {
            type: 'movie', skip: 0, cap: 2, sortBy: 'vote_average.desc', cerca
        });
        expect(perVoto.items.map(i => i.id)).toEqual(['tmdb:a', 'tmdb:b']);

        // Senza sortBy vince il consensus (b è presente in entrambi i blocchi).
        const senzaSort = await eseguiPiani(piani, { type: 'movie', skip: 0, cap: 2, cerca });
        expect(senzaSort.items[0].id).toBe('tmdb:b');
    });

    test('serveCatalogoScritto (creazioni testo/intenti) passa sortBy a eseguiPiani', async () => {
        const spy = jest.spyOn(compilatore, 'eseguiPiani').mockResolvedValue({ items: [], motivi: [] });
        try {
            await routeCatalogRequest(
                { id: 'crea_1', type: 'movie', extra: { sortBy: 'vote_average.desc' } },
                { activeProfileId: 'p1', profiles: [{ id: 'p1', catalogs: [], settings: {} }], customCatalogs: [] },
                null, 'test-key', {}, {},
                { id: 'crea_1', name: 'Creazione', type: 'movie', intenti: [{ generi: ['27'] }] }
            );
            expect(spy).toHaveBeenCalled();
            expect(spy.mock.calls[0][1]).toEqual(expect.objectContaining({ sortBy: 'vote_average.desc' }));
        } finally {
            spy.mockRestore();
        }
    });

    test('«Solo in italiano» da sortBy e da lingua producono la stessa chiave di cache', async () => {
        const descrizioni = [];
        jest.spyOn(cache, 'leggi').mockImplementation(async (desc) => {
            descrizioni.push(desc);
            return { metas: [] };
        });

        const utenteBase = {
            activeProfileId: 'p1',
            profiles: [{ id: 'p1', settings: {} }],
            apiKeys: { tmdb: 'test-key' }
        };

        await catalogHandler(
            { type: 'movie', id: 'preset_horror_all', extra: { sortBy: 'Solo in italiano' } },
            { ...utenteBase },
            'http://localhost:7000'
        );
        await catalogHandler(
            { type: 'movie', id: 'preset_horror_all', extra: { lingua: 'Solo italiano' } },
            { ...utenteBase },
            'http://localhost:7000'
        );

        expect(descrizioni).toHaveLength(2);
        expect(descrizioni[0].dipendenze.varia.extra).toEqual({ sortBy: 'popularity.desc' });
        expect(descrizioni[1].dipendenze.varia.extra).toEqual({ sortBy: 'popularity.desc' });
        expect(descrizioni[0]).toEqual(descrizioni[1]);
    });
});
