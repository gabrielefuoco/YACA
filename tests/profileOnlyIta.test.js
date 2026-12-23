/**
 * tests/profileOnlyIta.test.js
 *
 * Verifica end-to-end dell'interruttore per profilo `onlyIta` («Solo contenuti in italiano»):
 * 1. Switch ON su un preset -> la query compilata da `compileQuery` contiene `"ita" IS NOT FALSE` prima di `LIMIT ? OFFSET ?`.
 * 2. Switch OFF -> la query compilata NON contiene il filtro italiano.
 * 3. Hero, watchlist, ricerca e anime simulcast NON vengono filtrati.
 * 4. Persistenza e default (off) su AddonConfig, profileProcessor, contestoDi.
 * 5. Cache key isolata per i preset condivisi quando `onlyIta: true`, invariata quando off.
 * 6. Manifest e fingerprint invariati rispetto a `baseline.config` con switch off.
 */

const duckdb = require('duckdb');
const fs = require('fs');
const os = require('os');
const path = require('path');

// Isola lo stato di duckDbStore prima di importarlo
const moduleTempDir = fs.mkdtempSync(path.join(os.tmpdir(), 'yaca-profile-onlyita-'));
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

const { routeCatalogRequest } = require('../src/stremio/CatalogRouter');
const { catalogHandler } = require('../src/stremio/catalogHandler');
const indice = require('../src/indice');
const duckDbStore = require('../src/indice/duckDbStore');
const { F } = require('../src/indice/filters');
const AddonConfig = require('../src/models/AddonConfig');
const UserAccount = require('../src/models/UserAccount');
const { processProfiles } = require('../src/api/configure/profileProcessor');
const { contestoDi } = require('../src/profile/context');
const { buildCatalogDesc } = require('../src/catalog');
const cache = require('../src/cache');
const { buildManifest, buildManifestFingerprint } = require('../src/stremio');
const baseline = require('./fixtures/modi_senza_modo_baseline.json');

describe('Interruttore per profilo: Solo contenuti in italiano (onlyIta)', () => {
    let db;
    let con;
    let compiledQueries = [];
    let compileSpy;
    let originalCompileQuery;

    beforeAll(async () => {
        db = new duckdb.Database(':memory:');
        con = db.connect();

        await new Promise((resolve, reject) => {
            con.exec(`
                CREATE TABLE movies (
                    id BIGINT,
                    imdb_id VARCHAR,
                    title VARCHAR,
                    original_title VARCHAR,
                    title_en VARCHAR,
                    overview VARCHAR,
                    poster_path VARCHAR,
                    backdrop_path VARCHAR,
                    vote_average DOUBLE,
                    vote_count BIGINT,
                    popularity DOUBLE,
                    release_date VARCHAR,
                    original_language VARCHAR,
                    genres VARCHAR,
                    keywords VARCHAR,
                    "cast" VARCHAR,
                    directors VARCHAR,
                    writers VARCHAR,
                    watch_providers_it VARCHAR,
                    watch_providers_us VARCHAR,
                    collection_id BIGINT,
                    collection_name VARCHAR,
                    logo_path VARCHAR,
                    trailer_key VARCHAR,
                    content_rating VARCHAR,
                    adult BOOLEAN,
                    ita BOOLEAN
                );
                INSERT INTO movies (id, title, vote_count, popularity, original_language, adult, ita) VALUES
                    (1, 'Film Doppiato', 500, 100.0, 'en', false, true),
                    (2, 'Film Ambiguo', 500, 90.0, 'en', false, NULL),
                    (3, 'Film Non Doppiato', 500, 95.0, 'en', false, false);
            `, (err) => (err ? reject(err) : resolve()));
        });

        jest.spyOn(duckDbStore, 'query').mockImplementation((sql, params = []) => {
            return new Promise((resolve, reject) => {
                con.all(sql, ...params, (err, rows) => (err ? reject(err) : resolve(rows)));
            });
        });

        originalCompileQuery = indice.compiler.compileQuery.bind(indice.compiler);
        compileSpy = jest.spyOn(indice.compiler, 'compileQuery');
    });

    beforeEach(() => {
        compiledQueries = [];
        compileSpy.mockClear();
        compileSpy.mockImplementation(async (...args) => {
            const actual = await originalCompileQuery(...args);
            compiledQueries.push(actual);
            return actual;
        });
    });

    afterAll(async () => {
        jest.restoreAllMocks();
        await new Promise((resolve) => con.close(() => db.close(resolve)));
        fs.rmSync(moduleTempDir, { recursive: true, force: true });
    });

    test('switch ON: la query compilata per un preset contiene "ita" IS NOT FALSE prima di LIMIT e filtra i risultati', async () => {
        const items = await routeCatalogRequest(
            { id: 'yaca_preset_preset_pop_movies', type: 'movie', extra: { skip: 0 } },
            { profiles: [], activeProfileId: 'global' },
            {},
            'tmdb-key',
            { onlyIta: true },
            {}
        );

        expect(compiledQueries).toHaveLength(1);
        const { sql } = compiledQueries[0];
        expect(sql).toContain(F.onlyIta());
        expect(sql.indexOf(F.onlyIta())).toBeLessThan(sql.indexOf('LIMIT ? OFFSET ?'));

        // true (1) e null (2) restano dentro; false (3) escluso prima di LIMIT
        expect(items.map((m) => m._tmdbId)).toEqual([1, 2]);
    });

    test('switch OFF: la query compilata per un preset NON contiene il filtro italiano', async () => {
        const items = await routeCatalogRequest(
            { id: 'yaca_preset_preset_pop_movies', type: 'movie', extra: { skip: 0 } },
            { profiles: [], activeProfileId: 'global' },
            {},
            'tmdb-key',
            { onlyIta: false },
            {}
        );

        expect(compiledQueries).toHaveLength(1);
        const { sql } = compiledQueries[0];
        expect(sql).not.toContain(F.onlyIta());
        expect(sql).not.toContain('"ita"');

        expect(items.map((m) => m._tmdbId)).toEqual([1, 3, 2]);
    });

    test('hero, watchlist e simulcast NON ricevono il filtro; i cataloghi serviti da SQL sì', async () => {
        const { getEngineHybridCatalog } = require('../src/stremio/hybridServing');
        const { getWatchlistCatalog } = require('../src/stremio/providers/WatchlistProvider');
        const { getAiringStateCatalog } = require('../src/stremio/providers/AiringStateProvider');

        const hero = await routeCatalogRequest(
            { id: 'yaca_mondi_movies', type: 'movie', extra: { skip: 0 } },
            { profiles: [], activeProfileId: 'global' },
            {},
            'tmdb-key',
            { onlyIta: true },
            {}
        );
        expect(getEngineHybridCatalog).toHaveBeenCalled();
        expect(hero).toHaveLength(1);

        const watchlist = await routeCatalogRequest(
            { id: 'yaca_watchlist_movies', type: 'movie', extra: { skip: 0 } },
            { profiles: [], activeProfileId: 'global' },
            {},
            'tmdb-key',
            { onlyIta: true },
            {}
        );
        expect(getWatchlistCatalog).toHaveBeenCalled();
        expect(watchlist).toHaveLength(1);

        const simulcast = await routeCatalogRequest(
            { id: 'yaca_preset_preset_anime_simulcast', type: 'series', extra: { skip: 0 } },
            { profiles: [], activeProfileId: 'global' },
            {},
            'tmdb-key',
            { onlyIta: true },
            {}
        );
        expect(getAiringStateCatalog).toHaveBeenCalled();
        expect(simulcast).toHaveLength(1);

        // Un catalogo custom È servito da SQL (ha una `where`), quindi si filtra come i preset:
        // l'interruttore dice «sono disposto a vedere solo cose in italiano», non «solo i preset».
        await routeCatalogRequest(
            { id: 'custom_my_list', type: 'movie', extra: { skip: 0 } },
            { profiles: [], activeProfileId: 'global' },
            {},
            'tmdb-key',
            { onlyIta: true },
            {},
            { id: 'custom_my_list', type: 'movie', where: ['"vote_count" >= 100'] }
        );
        expect(compiledQueries).toHaveLength(1);
        expect(compiledQueries[0].sql).toContain(F.onlyIta());
    });

    test('persistenza e default off su AddonConfig, profileProcessor e contestoDi', async () => {
        const defaultDoc = new AddonConfig({
            uuid: 'uuid-default',
            profiles: [{ id: 'global', name: 'Generale', settings: {} }]
        });
        expect(defaultDoc.validateSync()).toBeUndefined();
        expect(defaultDoc.profiles[0].settings.onlyIta).toBe(false);

        const enabledDoc = new AddonConfig({
            uuid: 'uuid-ita',
            profiles: [{ id: 'global', name: 'Generale', settings: { onlyIta: true } }]
        });
        expect(enabledDoc.validateSync()).toBeUndefined();
        expect(enabledDoc.profiles[0].settings.onlyIta).toBe(true);

        const [processedOff, processedOn] = await processProfiles([
            { id: 'global', name: 'Generale', selectedPresets: [], settings: {} },
            { id: 'p2', name: 'Solo ITA', selectedPresets: [], settings: { onlyIta: true } }
        ], 'u1', [], null);
        expect(processedOff.settings.onlyIta).toBe(false);
        expect(processedOn.settings.onlyIta).toBe(true);

        const findOneSpy = jest.spyOn(AddonConfig, 'findOne').mockReturnValue({
            lean: jest.fn().mockResolvedValue({
                uuid: 'uuid-ita-ctx',
                config: { activeProfileId: 'p2' },
                profiles: [{ id: 'p2', name: 'Solo ITA', settings: { onlyIta: true } }]
            })
        });
        const accSpy = jest.spyOn(UserAccount, 'findOne').mockReturnValue({
            lean: jest.fn().mockResolvedValue({ userId: 'u-ita', addonUuid: 'uuid-ita-ctx' })
        });
        const ctx = await contestoDi({ userId: 'u-ita', addonUuid: 'uuid-ita-ctx', profileId: 'p2' });
        expect(ctx.onlyIta).toBe(true);
        findOneSpy.mockRestore();
        accSpy.mockRestore();
    });

    test('cache key separata per onlyIta: true e identica quando off', () => {
        const base = cache.deriva(buildCatalogDesc({
            id: 'yaca_preset_preset_pop_movies',
            baseId: 'preset_pop_movies',
            type: 'movie',
            catalogMeta: { id: 'preset_pop_movies', type: 'movie', name: 'Popolari' },
            userConfig: { userId: 'u1', activeProfileId: 'global' },
            activeProfileSettings: {}
        })).chiave;

        const offExplicit = cache.deriva(buildCatalogDesc({
            id: 'yaca_preset_preset_pop_movies',
            baseId: 'preset_pop_movies',
            type: 'movie',
            catalogMeta: { id: 'preset_pop_movies', type: 'movie', name: 'Popolari' },
            userConfig: { userId: 'u1', activeProfileId: 'global' },
            activeProfileSettings: { onlyIta: false }
        })).chiave;

        const onExplicit = cache.deriva(buildCatalogDesc({
            id: 'yaca_preset_preset_pop_movies',
            baseId: 'preset_pop_movies',
            type: 'movie',
            catalogMeta: { id: 'preset_pop_movies', type: 'movie', name: 'Popolari' },
            userConfig: { userId: 'u1', activeProfileId: 'global' },
            activeProfileSettings: { onlyIta: true }
        })).chiave;

        expect(offExplicit).toBe(base);
        expect(onExplicit).not.toBe(base);
    });

    test('catalogHandler propaga profile.settings.onlyIta fino a compileQuery', async () => {
        const makeCfg = (onlyIta) => ({
            userId: 'u-handler',
            activeProfileId: 'global',
            apiKeys: { tmdb: 'fake-tmdb-key' },
            profiles: [{ id: 'global', name: 'Generale', settings: { onlyIta } }]
        });

        await catalogHandler(
            { id: 'yaca_preset_preset_pop_movies', type: 'movie', extra: { skip: 0 } },
            makeCfg(true),
            'http://localhost:7000'
        );
        expect(compiledQueries).toHaveLength(1);
        expect(compiledQueries[0].sql).toContain(F.onlyIta());

        compiledQueries = [];
        await catalogHandler(
            { id: 'yaca_preset_preset_pop_movies', type: 'movie', extra: { skip: 0 } },
            makeCfg(false),
            'http://localhost:7000'
        );
        expect(compiledQueries).toHaveLength(1);
        expect(compiledQueries[0].sql).not.toContain(F.onlyIta());
    });

    test('onlyIta non è un input del manifest: assente o false danno la stessa impronta e lo stesso manifest', () => {
        const withFieldOff = JSON.parse(JSON.stringify(baseline.config));
        withFieldOff.profiles.forEach((p) => {
            p.settings = { ...(p.settings || {}), onlyIta: false };
        });

        const withFieldAbsent = JSON.parse(JSON.stringify(baseline.config));
        withFieldAbsent.profiles.forEach((p) => {
            delete p.settings.onlyIta;
        });

        expect(buildManifestFingerprint(withFieldOff)).toBe(buildManifestFingerprint(withFieldAbsent));
        expect(buildManifest(withFieldOff, 'http://localhost:7000', 'characterisation-user', { shelves: [] }))
            .toEqual(buildManifest(withFieldAbsent, 'http://localhost:7000', 'characterisation-user', { shelves: [] }));
    });
});
