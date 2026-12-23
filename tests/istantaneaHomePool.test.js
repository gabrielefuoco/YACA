/**
 * Ticket 16 — l'istantanea diventa la home servita.
 *
 * Cosa misura questo file, in una riga per gruppo:
 * - profilo con istantanea viva (e AGENT_API=on): `graphClient.scaffali` NON si chiama,
 *   `assigned` e `sharedState.shelves` sono le righe dell'istantanea (nell'ordine dato,
 *   col medium giusto), e il decadimento giornaliero non si applica;
 * - profilo senza istantanea, oppure AGENT_API spento: la home è identica a oggi;
 * - una nuova istantanea cambia la chiave della cache (`chiaveCacheScaffali`, `buildShelfCacheKey`).
 */

jest.mock('../src/profile/profileContext', () => ({
    fetchProfileContext: jest.fn(async () => ({ profile: null, user: null })),
    getTasteProfile: jest.fn(async () => null),
    touchTasteProfile: jest.fn(async () => null)
}));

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

// Negozio in memoria dell'istantanea: il modulo cura parla col modello, qui si misura
// il comportamento del pool, non Mongo.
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

const graphClient = require('../src/clients/graphClient');
const library = require('../src/library');
const cache = require('../src/cache');
const { shelvesCache } = require('../src/cache/cacheInstances');
const impressioni = require('../src/pool/impressioni');
const Istantanea = require('../src/cura/models/Istantanea');
const {
    righeDelGrafo,
    getHeroPool,
    getCachedProfileShelves,
    clearCachedProfileShelves
} = require('../src/pool');
const { chiaveCacheScaffali, buildShelfCacheKey } = require('../src/cache/shelfKey');

const VERSIONI = { artefatto: 'art-1', ricetta: 'ric-1' };

function istantanea(id = 'ist_uno', righe = null) {
    return {
        owner: 'u1',
        profilo: 'p1',
        id,
        esito: 'ok',
        viva: true,
        versioni: VERSIONI,
        righe: righe || [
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
                rowId: 'yaca_1399_series',
                catalog_id: 'yaca_1399_series',
                nome: 'Serie lunga',
                ordine: 2,
                origine: 'motore',
                stato: 'accesa',
                medium: 'series',
                semi: [1399],
                titoli: [
                    { key: 'tv:1399', tmdbId: 1399, medium: 'series', punteggio: 0.7 }
                ]
            },
            // Una riga senza titoli non si serve né si dichiara.
            {
                rowId: 'r_vuota',
                catalog_id: 'yaca_r_vuota_movie',
                nome: 'Vuota',
                ordine: 3,
                origine: 'agente',
                stato: 'accesa',
                medium: 'movie',
                semi: [1],
                titoli: []
            },
            // Una riga spenta resta nel documento ma non nella home.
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
}

function scaffaleMotore(catalogId, tmdbId, medium = 'movie', nome = 'Riga motore') {
    return {
        catalog_id: catalogId,
        nome,
        nome_fonte: 'tema',
        confidenza: 0.8,
        medium,
        slot: 1,
        titoli: [{ key: `${medium === 'movie' ? 'movie' : 'tv'}:${tmdbId}`, tmdbId, medium, punteggio: 0.9 }]
    };
}

describe('Ticket 16 — il pool serve l\'istantanea viva', () => {
    let envPrima;

    beforeEach(() => {
        envPrima = process.env.AGENT_API;
        process.env.AGENT_API = 'on';
        jest.clearAllMocks();
        Istantanea.__reset();
        clearCachedProfileShelves();
        if (typeof shelvesCache?.clear === 'function') shelvesCache.clear();
        jest.spyOn(cache, 'leggi').mockResolvedValue({ value: null, status: 'miss' });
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

    test('righeDelGrafo con istantanea viva: nessuna chiamata al motore, righe e medium dell\'istantanea', async () => {
        Istantanea.__setViva(istantanea());
        const scaffaliSpy = jest.spyOn(graphClient, 'scaffali');
        const semiSpy = jest.spyOn(library, 'semiDi');

        const assigned = {};
        const sharedState = { graphCallFailed: false, shelves: [] };
        await righeDelGrafo(
            { userId: 'u1', context: 'p1', mediaType: 'movie', userConfig: {} },
            { assigned, sharedState }
        );

        expect(scaffaliSpy).not.toHaveBeenCalled();
        expect(semiSpy).not.toHaveBeenCalled();

        // Tutte le righe servibili dell'istantanea sono indicizzate in assigned, col medium giusto.
        expect(assigned['yaca_r_serata_movie']).toHaveLength(2);
        expect(assigned['yaca_r_serata_movie'][0]).toMatchObject({
            id: 'tmdb:550', tmdbId: 550, type: 'movie', media_type: 'movie'
        });
        expect(assigned['yaca_1399_series'][0]).toMatchObject({
            id: 'tmdb:1399', tmdbId: 1399, type: 'series', media_type: 'tv'
        });
        expect(assigned['yaca_r_vuota_movie']).toBeUndefined();
        expect(assigned['yaca_r_spenta_movie']).toBeUndefined();

        // sharedState.shelves = le righe dell'istantanea nell'ordine dato, coi nomi dati.
        expect(sharedState.shelves.map(s => [s.catalog_id, s.nome, s.slot, s.medium])).toEqual([
            ['yaca_r_serata_movie', 'Serata con amici', 1, 'movie'],
            ['yaca_1399_series', 'Serie lunga', 2, 'series']
        ]);
        expect(sharedState.istantanea).toBe('ist_uno');
    });

    test('getHeroPool con istantanea viva: niente motore, niente decadimento/alpha del giorno', async () => {
        Istantanea.__setViva(istantanea());
        const scaffaliSpy = jest.spyOn(graphClient, 'scaffali');
        impressioni.applicaDecadimento.mockClear();

        const pool = await getHeroPool({
            userId: 'u1',
            context: 'p1',
            mediaType: 'movie',
            userConfig: { userId: 'u1', activeProfileId: 'p1', profiles: [{ id: 'p1', tipo: 'generale' }] }
        });

        expect(scaffaliSpy).not.toHaveBeenCalled();
        expect(impressioni.applicaDecadimento).not.toHaveBeenCalled();
        expect(pool['yaca_r_serata_movie'].map(i => i.id)).toEqual(['tmdb:550', 'tmdb:13']);
        expect(pool['yaca_1399_series'].map(i => i.id)).toEqual(['tmdb:1399']);
        // L'ordine dei titoli è quello compilato: nessun alpha del giorno applicato.
        expect(pool['yaca_r_serata_movie'][0].alpha_giorno).toBeUndefined();
        expect(pool.shelves.map(s => s.nome)).toEqual(['Serata con amici', 'Serie lunga']);
    });

    test('profilo senza istantanea / AGENT_API spento: stessa impronta di oggi', async () => {
        const scaffale = scaffaleMotore('yaca_555_movie', 555, 'movie', 'Oggi');
        jest.spyOn(graphClient, 'scaffali').mockResolvedValue({
            versioni: VERSIONI,
            scaffali: [scaffale]
        });
        jest.spyOn(library, 'semiDi').mockResolvedValue({
            seeds: new Map([['555', 4]]),
            tipi: new Map([['555', 'loved']]),
            ultimaVisione: new Map(),
            plays: new Map([['555', 2]])
        });

        async function esegui() {
            clearCachedProfileShelves();
            if (typeof shelvesCache?.clear === 'function') shelvesCache.clear();
            graphClient.scaffali.mockClear();
            const assigned = {};
            const sharedState = { graphCallFailed: false, shelves: [] };
            await righeDelGrafo(
                { userId: 'u1', context: 'p1', mediaType: 'movie', userConfig: {} },
                { assigned, sharedState }
            );
            return { assigned, shelves: sharedState.shelves };
        }

        // Flag acceso ma nessuna istantanea viva.
        process.env.AGENT_API = 'on';
        Istantanea.__reset();
        const senzaIstantanea = await esegui();
        expect(graphClient.scaffali).toHaveBeenCalledTimes(1);

        // Flag spento, anche se in Mongo ci fosse un'istantanea viva: non si guarda proprio.
        process.env.AGENT_API = 'off';
        Istantanea.__setViva(istantanea());
        const flagSpento = await esegui();
        expect(graphClient.scaffali).toHaveBeenCalledTimes(1);

        expect(flagSpento.assigned['yaca_555_movie'].map(i => i.id))
            .toEqual(senzaIstantanea.assigned['yaca_555_movie'].map(i => i.id));
        expect(flagSpento.shelves.map(s => [s.catalog_id, s.nome]))
            .toEqual(senzaIstantanea.shelves.map(s => [s.catalog_id, s.nome]));
        expect(flagSpento.assigned['yaca_r_serata_movie']).toBeUndefined();
    });

    test('una nuova istantanea cambia la chiave di cache e la voce in RAM', async () => {
        Istantanea.__setViva(istantanea('ist_uno'));
        const assignedA = {};
        await righeDelGrafo(
            { userId: 'u1', context: 'p1', mediaType: 'movie', userConfig: {} },
            { assigned: assignedA, sharedState: { graphCallFailed: false, shelves: [] } }
        );

        const chiaveUno = chiaveCacheScaffali('p1', 'ist_uno');
        const chiaveDue = chiaveCacheScaffali('p1', 'ist_due');
        expect(chiaveUno).not.toBe(chiaveDue);
        expect(chiaveUno).not.toBe(chiaveCacheScaffali('p1'));
        expect(buildShelfCacheKey({ semi: [], medium: 'movie', cap: 60, n: 16, versioni: VERSIONI, istantanea: 'ist_uno' }))
            .not.toBe(buildShelfCacheKey({ semi: [], medium: 'movie', cap: 60, n: 16, versioni: VERSIONI, istantanea: 'ist_due' }));

        expect(getCachedProfileShelves(chiaveUno, 'movie', VERSIONI).map(s => s.catalog_id))
            .toEqual(['yaca_r_serata_movie']);
        expect(getCachedProfileShelves(chiaveUno, 'series', VERSIONI).map(s => s.catalog_id))
            .toEqual(['yaca_1399_series']);
        // La chiave del profilo senza istantanea non viene toccata da chi ha l'istantanea.
        expect(getCachedProfileShelves('p1', 'movie', VERSIONI)).toBeNull();

        const nuova = istantanea('ist_due', [{
            rowId: 'r_nuova',
            catalog_id: 'yaca_r_nuova_movie',
            nome: 'Nuova',
            ordine: 1,
            origine: 'agente',
            stato: 'accesa',
            medium: 'movie',
            semi: [42],
            titoli: [{ key: 'movie:42', tmdbId: 42, medium: 'movie', punteggio: 0.99 }]
        }]);
        Istantanea.__setViva(nuova);
        const assignedB = {};
        await righeDelGrafo(
            { userId: 'u1', context: 'p1', mediaType: 'movie', userConfig: {} },
            { assigned: assignedB, sharedState: { graphCallFailed: false, shelves: [] } }
        );

        expect(assignedB['yaca_r_nuova_movie'].map(i => i.id)).toEqual(['tmdb:42']);
        expect(assignedB['yaca_r_serata_movie']).toBeUndefined();
        expect(getCachedProfileShelves(chiaveDue, 'movie', VERSIONI).map(s => s.catalog_id))
            .toEqual(['yaca_r_nuova_movie']);
    });
});
