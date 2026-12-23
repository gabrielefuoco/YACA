/**
 * Ticket 17 — il manifest e i cataloghi dichiarano l'istantanea viva.
 *
 * Cosa misura questo file, in una riga per gruppo:
 * - il manifest dichiara le righe dell'istantanea nell'ordine dato e con i nomi dati;
 * - una riga senza titoli (o spenta) non si dichiara;
 * - il catalog handler serve i titoli dell'istantanea, senza riempire coi popolari;
 * - senza istantanea viva (o con AGENT_API spento) manifest e cataloghi restano quelli di oggi.
 */

jest.mock('../src/profile/profileContext', () => ({
    fetchProfileContext: jest.fn(async () => ({ profile: null, user: null })),
    getTasteProfile: jest.fn(async () => null),
    touchTasteProfile: jest.fn(async () => null)
}));

jest.mock('../src/profile', () => {
    const actual = jest.requireActual('../src/profile');
    return {
        ...actual,
        fetchProfileContext: jest.fn(async () => ({ profile: null, user: null })),
        getTasteProfile: jest.fn(async () => null),
        isProfileSyncDue: jest.fn(() => false),
        isStremioSyncDue: jest.fn(() => false),
        registraImpressioni: jest.fn()
    };
});

jest.mock('../src/pool/impressioni', () => ({
    applicaDecadimento: jest.fn(async ({ assigned }) => ({
        assigned,
        statistiche: { titoli: 0, cataloghi: 0, giorniMedi: 0, spostamenti: 0, righeNonOrdinate: 0, riposati: 0 }
    }))
}));

jest.mock('../src/anime', () => {
    const actual = jest.requireActual('../src/anime');
    return { ...actual, isAnimeContent: jest.fn(() => false) };
});

jest.mock('../src/cura/models/Istantanea', () => {
    let viva = null;
    return {
        __setViva(doc) { viva = doc; },
        __reset() { viva = null; },
        findOne: jest.fn((filtro = {}) => ({
            lean: jest.fn(async () => {
                if (!viva) return null;
                if (filtro.owner !== undefined && String(filtro.owner) !== String(viva.owner)) return null;
                if (filtro.profilo !== undefined && String(filtro.profilo) !== String(viva.profilo)) return null;
                if (filtro.id !== undefined && String(filtro.id) !== String(viva.id)) return null;
                if (filtro.viva !== undefined && Boolean(viva.viva) !== Boolean(filtro.viva)) return null;
                return viva;
            })
        }))
    };
});

jest.mock('../src/configurazione', () => {
    const actual = jest.requireActual('../src/configurazione');
    return { ...actual, chiaveEffettiva: jest.fn(() => 'tmdb-test-key') };
});

jest.mock('../src/clients/tmdb', () => ({
    ...jest.requireActual('../src/clients/tmdb'),
    createTmdbClient: jest.fn(() => ({}))
}));

jest.mock('../src/stremio/badges', () => ({
    applyPostCacheBadges: jest.fn(async (dati) => dati)
}));

jest.mock('../src/stremio/formatters/StremioFormatter', () => ({
    formatStremioCatalog: jest.fn((results) => ({ metas: results }))
}));

jest.mock('../src/stremio/idratazione', () => ({
    idrataEImpaginaCandidati: jest.fn(async ({ recommendationIds, skip = 0, limit = 20 }) => (
        recommendationIds.slice(skip, skip + limit).map(item => ({
            id: item.id || `tmdb:${item.tmdbId}`,
            type: item.type,
            name: `Titolo ${item.tmdbId}`,
            poster: `http://poster/${item.tmdbId}`
        }))
    ))
}));

const graphClient = require('../src/clients/graphClient');
const library = require('../src/library');
const cache = require('../src/cache');
const { shelvesCache } = require('../src/cache/cacheInstances');
const Istantanea = require('../src/cura/models/Istantanea');
const { resolveProfileShelves } = require('../src/stremio/shelvesResolver');
const { buildManifest } = require('../src/stremio/manifest');
const { catalogHandler } = require('../src/stremio/catalogHandler');
const { isHeroCatalogId } = require('../src/catalog/registry');
const { clearCachedProfileShelves } = require('../src/pool');

const VERSIONI = { artefatto: 'art-1', ricetta: 'ric-1' };

const SNAPSHOT = {
    owner: 'u1',
    profilo: 'p1',
    id: 'ist_manifest',
    esito: 'ok',
    viva: true,
    versioni: VERSIONI,
    righe: [
        // Documento fuori ordine di proposito: l'ordine è `ordine`.
        {
            rowId: 'yaca_1399_series',
            catalog_id: 'yaca_1399_series',
            nome: 'Seconda riga',
            ordine: 2,
            origine: 'motore',
            stato: 'accesa',
            medium: 'series',
            semi: [1399],
            titoli: [{ key: 'tv:1399', tmdbId: 1399, medium: 'series', punteggio: 0.8 }]
        },
        {
            rowId: 'r_serata',
            catalog_id: 'yaca_r_serata_movie',
            nome: 'Serata con amici',
            ordine: 1,
            origine: 'agente',
            stato: 'accesa',
            medium: 'movie',
            semi: [550],
            titoli: [
                { key: 'movie:550', tmdbId: 550, medium: 'movie', punteggio: 0.9 },
                { key: 'movie:13', tmdbId: 13, medium: 'movie', punteggio: 0.8 }
            ]
        },
        {
            rowId: 'r_vuota',
            catalog_id: 'yaca_r_vuota_movie',
            nome: 'Senza titoli',
            ordine: 3,
            origine: 'agente',
            stato: 'accesa',
            medium: 'movie',
            semi: [1],
            titoli: []
        },
        {
            rowId: 'r_spenta',
            catalog_id: 'yaca_r_spenta_movie',
            nome: 'Spenta',
            ordine: 4,
            origine: 'agente',
            stato: 'spenta',
            medium: 'movie',
            semi: [2],
            titoli: [{ key: 'movie:2', tmdbId: 2, medium: 'movie', punteggio: 0.5 }]
        }
    ]
};

function userConfig() {
    return {
        userId: 'u1',
        activeProfileId: 'p1',
        apiKeys: { tmdb: 'tmdb-test-key' },
        profiles: [{ id: 'p1', name: 'Generale', tipo: 'generale', settings: {} }],
        context: {
            userId: 'u1',
            profileId: 'p1',
            tipo: 'generale',
            leve: { medium: null, anime: 'neutral', kids: false, isolaSemi: false },
            selettoriEffettivi: { film: true, serie: true, anime: 'neutral' },
            kidsMode: false,
            sliders: {}
        }
    };
}

describe('Ticket 17 — manifest e cataloghi dall\'istantanea', () => {
    let envPrima;

    beforeEach(() => {
        envPrima = process.env.AGENT_API;
        process.env.AGENT_API = 'on';
        jest.clearAllMocks();
        Istantanea.__reset();
        clearCachedProfileShelves();
        if (typeof shelvesCache?.clear === 'function') shelvesCache.clear();
        jest.spyOn(cache, 'leggi').mockImplementation(async (_desc, fetch) => (
            typeof fetch === 'function' ? await fetch() : { value: null, status: 'miss' }
        ));
        jest.spyOn(cache, 'scrivi').mockResolvedValue(true);
        jest.spyOn(graphClient, 'getGraphHealthVersions').mockResolvedValue(VERSIONI);
        jest.spyOn(graphClient, 'getGraphHealthVersionsCached').mockReturnValue(VERSIONI);
    });

    afterEach(() => {
        if (envPrima === undefined) delete process.env.AGENT_API;
        else process.env.AGENT_API = envPrima;
        jest.restoreAllMocks();
        clearCachedProfileShelves();
        if (typeof shelvesCache?.clear === 'function') shelvesCache.clear();
    });

    test('il manifest dichiara le righe dell\'istantanea nell\'ordine dato, coi nomi dati, e omette la riga vuota', async () => {
        Istantanea.__setViva(SNAPSHOT);
        const scaffaliSpy = jest.spyOn(graphClient, 'scaffali');

        const shelves = await resolveProfileShelves({ userConfig: userConfig(), profileId: 'p1' });
        expect(scaffaliSpy).not.toHaveBeenCalled();
        expect(shelves.map(s => s.catalog_id)).toEqual(['yaca_r_serata_movie', 'yaca_1399_series']);

        const manifest = buildManifest(userConfig(), 'http://localhost:7000', 'u1', { shelves });
        const hero = manifest.catalogs.filter(c => isHeroCatalogId(c.id));
        expect(hero.map(c => [c.id, c.name, c.type])).toEqual([
            ['yaca_r_serata_movie', 'Serata con amici', 'movie'],
            ['yaca_1399_series', 'Seconda riga', 'series']
        ]);
        expect(manifest.catalogs.map(c => c.id)).not.toContain('yaca_r_vuota_movie');
        expect(manifest.catalogs.map(c => c.id)).not.toContain('yaca_r_spenta_movie');
    });

    test('il catalog handler serve i titoli dell\'istantanea (senza riempimento coi popolari)', async () => {
        Istantanea.__setViva(SNAPSHOT);
        const scaffaliSpy = jest.spyOn(graphClient, 'scaffali');

        const res = await catalogHandler(
            { type: 'movie', id: 'yaca_r_serata_movie', extra: { skip: 0 } },
            userConfig(),
            'http://localhost:7000'
        );

        expect(scaffaliSpy).not.toHaveBeenCalled();
        // Esattamente i due titoli compilati, nell'ordine dell'istantanea: nessun popolare aggiunto.
        expect(res.metas.map(m => m.id)).toEqual(['tmdb:550', 'tmdb:13']);

        // Anche la riga serie riconosciuta come hero (id dichiarato, non numerico) serve il suo titolo.
        const serie = await catalogHandler(
            { type: 'series', id: 'yaca_1399_series', extra: { skip: 0 } },
            userConfig(),
            'http://localhost:7000'
        );
        expect(serie.metas.map(m => m.id)).toEqual(['tmdb:1399']);
    });

    test('senza istantanea viva (o con AGENT_API spento) manifest e cataloghi restano quelli del motore', async () => {
        Istantanea.__setViva(SNAPSHOT);
        process.env.AGENT_API = 'off';
        const scaffale = {
            catalog_id: 'yaca_888_movie',
            nome: 'Riga del motore',
            nome_fonte: 'tema',
            confidenza: 0.8,
            medium: 'movie',
            slot: 1,
            titoli: [{ key: 'movie:888', tmdbId: 888, medium: 'movie', punteggio: 0.9 }]
        };
        const scaffaliSpy = jest.spyOn(graphClient, 'scaffali').mockResolvedValue({
            versioni: VERSIONI,
            scaffali: [scaffale]
        });
        jest.spyOn(library, 'semiDi').mockResolvedValue({
            seeds: new Map([['888', 3]]),
            tipi: new Map([['888', 'liked']]),
            ultimaVisione: new Map(),
            plays: new Map([['888', 1]])
        });

        const shelves = await resolveProfileShelves({ userConfig: userConfig(), profileId: 'p1' });
        expect(scaffaliSpy).toHaveBeenCalled();
        expect(shelves.map(s => s.catalog_id)).toEqual(['yaca_888_movie']);

        const manifest = buildManifest(userConfig(), 'http://localhost:7000', 'u1', { shelves });
        const hero = manifest.catalogs.filter(c => isHeroCatalogId(c.id));
        expect(hero.map(c => c.name)).toEqual(['Riga del motore']);
        expect(manifest.catalogs.map(c => c.id)).not.toContain('yaca_r_serata_movie');
    });
});
