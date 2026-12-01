/**
 * tests/linguaExtra.test.js
 *
 * Il filtro per riga «Lingua: Solo italiano» (extra `lingua` del manifest):
 * 1. il manifest lo dichiara sui cataloghi che possono servirlo e NON su watchlist/hero;
 * 2. la scelta di riga arriva fino alla `where` compilata, prima di LIMIT;
 * 3. senza la scelta, e con il profilo spento, la query non cambia;
 * 4. un valore non riconosciuto non filtra (mai indovinare su un filtro che toglie titoli).
 */
const duckdb = require('duckdb');
const fs = require('fs');
const os = require('os');
const path = require('path');

const moduleTempDir = fs.mkdtempSync(path.join(os.tmpdir(), 'yaca-lingua-'));
process.env.TMDB_DUMP_DIR = moduleTempDir;
process.env.DUCKDB_PATH = path.join(moduleTempDir, 'catalog.duckdb');

jest.mock('../src/stremio/hybridServing', () => ({
    TASTE_BASED_IDS: new Set(['yaca_mondi_movies']),
    getEngineHybridCatalog: jest.fn(async () => [{ id: 'tmdb:500', type: 'movie', name: 'Hero Film' }])
}));
jest.mock('../src/stremio/providers/WatchlistProvider', () => ({
    getWatchlistCatalog: jest.fn(async () => [{ id: 'tmdb:501', type: 'movie', name: 'Watchlist Film' }])
}));
jest.mock('../src/stremio/providers/AiringStateProvider', () => ({
    getAiringStateCatalog: jest.fn(async () => [{ id: 'tmdb:502', type: 'series', name: 'Simulcast Anime' }])
}));

const { getCatalogExtra } = require('../src/stremio/manifest');
const { SORT_OPTIONS } = require('../src/catalog/catalogSorting');
const { routeCatalogRequest } = require('../src/stremio/CatalogRouter');
const { catalogHandler } = require('../src/stremio/catalogHandler');
const indice = require('../src/indice');
const duckDbStore = require('../src/indice/duckDbStore');

// La clausola vera: «doppiato oppure lingua originale italiana».
const { F } = require('../src/indice/filters');
const ITA_CLAUSE = F.onlyIta();

describe('menu Lingua: dichiarazione nel manifest', () => {
    test('i cataloghi preset dichiarano le opzioni Tutte / Solo italiano', () => {
        const extra = getCatalogExtra({ id: 'preset_pop_movies', type: 'movie', name: 'Popolari (Film)' });
        const lingua = extra.find((e) => e.name === 'lingua');
        expect(lingua).toBeDefined();
        expect(lingua.options).toEqual(['Tutte', 'Solo italiano']);
        expect(extra.some((e) => e.name === 'sortBy')).toBe(true);
        expect(extra.some((e) => e.name === 'skip')).toBe(true);
    });

    test('«Solo in italiano» è anche una voce del menu degli ordinamenti', () => {
        // Il menu `lingua` è il quarto selettore della riga e Stremio mostra inline solo i primi
        // tre (Tipo, Catalogo, sortBy): senza questa voce il filtro restava invisibile.
        const extra = getCatalogExtra({ id: 'preset_pop_movies', type: 'movie', name: 'Popolari (Film)' });
        const sortBy = extra.find((e) => e.name === 'sortBy');
        expect(sortBy.options).toContain('Solo in italiano');
        expect(sortBy.options).toEqual(expect.arrayContaining(SORT_OPTIONS));
        // L'ordine nel manifest è quello che decide quali selettori stanno inline: sortBy è il terzo.
        expect(extra[0].name).toBe('sortBy');
    });

    test('watchlist e cataloghi non ordinabili NON dichiarano la lingua', () => {
        const wl = getCatalogExtra({ id: 'yaca_watchlist_movies', type: 'movie', name: 'Watchlist', extra: [{ name: 'skip' }] });
        expect(wl.some((e) => e.name === 'lingua')).toBe(false);
        const simulcast = getCatalogExtra({ id: 'preset_anime_simulcast', type: 'series', _provider: 'airing_state', sortable: false });
        expect(simulcast.some((e) => e.name === 'lingua')).toBe(false);
    });
});

describe('menu Lingua: il filtro arriva nella query', () => {
    beforeAll(async () => {
        await duckDbStore.init();
    }, 30000);

    const preset = () => {
        const { getPresets } = require('../src/catalog/presets');
        return getPresets().find((p) => p.id === 'preset_horror_all');
    };

    test('con lingua "Solo italiano" la where compilata contiene il filtro', async () => {
        const p = preset();
        const { compileQuery } = require('../src/indice/compiler');
        const where = [...p.where, ITA_CLAUSE];
        const query = await compileQuery({ type: 'movie', where, orderBy: p.orderBy }, 0, 20);
        expect(query.sql).toContain(ITA_CLAUSE);
        expect(query.sql.indexOf(ITA_CLAUSE)).toBeLessThan(query.sql.indexOf('LIMIT'));
    });

    test('senza lingua la where resta quella del preset', async () => {
        const p = preset();
        expect(p.where).not.toContain(ITA_CLAUSE);
    });
});

describe('menu Lingua: dalla richiesta alla riga servita', () => {
    const CatalogRouter = require('../src/stremio/CatalogRouter');

    const chiamaHandler = async (lingua) => {
        const spy = jest.spyOn(CatalogRouter, 'routeCatalogRequest').mockResolvedValue([]);
        try {
            await catalogHandler(
                { type: 'movie', id: 'preset_horror_all', extra: { lingua } },
                {
                    profiles: [{ id: 'p1', settings: { onlyIta: false } }],
                    activeProfileId: 'p1',
                    context: { profileId: 'p1', onlyIta: false },
                    apiKeys: { tmdb: 'test-key' }
                },
                'http://localhost:7000'
            );
            return spy.mock.calls.at(-1)[4]; // activeProfileSettings
        } finally {
            spy.mockRestore();
        }
    };

    test('la scelta di riga accende onlyIta per quella richiesta', async () => {
        const impostazioni = await chiamaHandler('Solo italiano');
        expect(impostazioni.onlyIta).toBe(true);
    });

    test('senza scelta di riga onlyIta resta quello del profilo', async () => {
        const impostazioni = await chiamaHandler(undefined);
        expect(impostazioni.onlyIta).toBe(false);
    });

    test('un valore non riconosciuto non filtra (mai indovinare)', async () => {
        const impostazioni = await chiamaHandler('Klingon');
        expect(impostazioni.onlyIta).toBe(false);
    });

    test('«Solo in italiano» nel menu degli ordinamenti accende onlyIta e non arriva a SQL', async () => {
        const spy = jest.spyOn(CatalogRouter, 'routeCatalogRequest').mockResolvedValue([]);
        try {
            await catalogHandler(
                { type: 'movie', id: 'preset_horror_all', extra: { sortBy: 'Solo in italiano' } },
                {
                    profiles: [{ id: 'p1', settings: { onlyIta: false } }],
                    activeProfileId: 'p1',
                    context: { profileId: 'p1', onlyIta: false },
                    apiKeys: { tmdb: 'test-key' }
                },
                'http://localhost:7000'
            );
            const [argomenti, , , , impostazioni] = spy.mock.calls.at(-1);
            expect(impostazioni.onlyIta).toBe(true);
            // La voce non è un ordinamento: al router arriva quello che significa, la popolarità.
            expect(argomenti.extra.sortBy).toBe('Popolarità');
        } finally {
            spy.mockRestore();
        }
    });

    test('con onlyIta acceso il filtro entra nella where servita al provider', async () => {
        const spy = jest.spyOn(indice, 'getDuckDbCatalogFromPreset').mockResolvedValue([]);
        try {
            await CatalogRouter.routeCatalogRequest(
                { type: 'movie', id: 'preset_horror_all', extra: {} },
                { profiles: [{ id: 'p1', settings: { onlyIta: true } }], activeProfileId: 'p1', context: { profileId: 'p1', onlyIta: true } },
                null, 'key', { onlyIta: true }, {}, null
            );
            const wherePassata = spy.mock.calls.at(-1)[0].where || [];
            expect(wherePassata).toContain(ITA_CLAUSE);
        } finally {
            spy.mockRestore();
        }
    });
});
