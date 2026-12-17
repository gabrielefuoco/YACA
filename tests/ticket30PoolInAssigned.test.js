/**
 * Ticket 30 — `/scaffali` restituisce board e pool, il client tiene tutto il pool in `assigned`.
 *
 * Il difetto: la rotazione esiste lato Python (`board_giorno`), ma `righeDelGrafo` indicizzava in
 * `assigned` solo le righe della risposta. Con il manifest in cache di 2-5 giorni un `catalog_id`
 * di ieri non risolveva piu' -> `metas: []` (riga vuota in Stremio).
 *
 * Qui si verifica:
 *   1. con `pool` nella risposta, OGNI `catalog_id` del pool e' indicizzato in `assigned` con i
 *      suoi titoli (non solo le 6 righe della board);
 *   2. due giorni diversi (due board diverse sullo stesso pool) -> l'unione dei `catalog_id` dei
 *      due giorni e' tutta risolvibile;
 *   3. senza `pool` (contratto di prima) nulla cambia: `assigned` ha solo gli scaffali serviti;
 *   4. `poolFinestra(storia, 7)` e' la regola pura del pool risolvibile lato client.
 */
jest.mock('../src/anime', () => {
    const actual = jest.requireActual('../src/anime');
    return { ...actual, isAnimeContent: jest.fn(() => false) };
});

const graphClient = require('../src/clients/graphClient');
const library = require('../src/library');
const cache = require('../src/cache');
const { shelvesCache } = require('../src/cache/cacheInstances');
const { righeDelGrafo } = require('../src/pool');
const { poolFinestra } = require('../src/stremio/shelvesResolver');

function scaffale(catalogId, tmdbId, medium = 'movie') {
    return {
        catalog_id: catalogId,
        nome: `Riga ${tmdbId}`,
        nome_fonte: 'tema',
        confidenza: 0.9,
        medium,
        slot: 1,
        anime: false,
        semi_rappresentativi: [],
        semi_membri: [],
        titoli: [{ key: `${medium === 'movie' ? 'movie' : 'tv'}:${tmdbId}`, tmdbId, medium, punteggio: 0.9 }]
    };
}

async function eseguiConRisposta(risposta) {
    jest.clearAllMocks();
    jest.spyOn(cache, 'leggi').mockResolvedValue({ value: null, status: 'miss' });
    jest.spyOn(cache, 'scrivi').mockResolvedValue(undefined);
    if (typeof shelvesCache?.clear === 'function') shelvesCache.clear();
    jest.spyOn(library, 'semiDi').mockResolvedValue({
        seeds: new Map([['603', 4]]),
        counts: { loved: 1, liked: 1, watched: 0, library: 0 }
    });
    jest.spyOn(graphClient, 'getGraphHealthVersions').mockResolvedValue({ artefatto: 'a', ricetta: 'r' });
    jest.spyOn(graphClient, 'scaffali').mockResolvedValue(risposta);

    const assigned = {};
    await righeDelGrafo(
        { userId: 'u1', context: 'p1', mediaType: 'movie', userConfig: {} },
        { assigned, rawTraktResult: { traktAvailable: false } }
    );
    return assigned;
}

describe('Ticket 30 — board e pool in assigned', () => {
    const pool = [
        scaffale('yaca_1_movie', 1),
        scaffale('yaca_2_movie', 2),
        scaffale('yaca_3_movie', 3),
        scaffale('yaca_4_movie', 4),
        scaffale('yaca_5_movie', 5),
        scaffale('yaca_6_movie', 6)
    ];

    test('ogni catalog_id del pool e\' indicizzato in assigned con i suoi titoli', async () => {
        // La board di oggi e' fatta di 2 righe; il pool ne ha 6.
        const assigned = await eseguiConRisposta({
            versioni: { artefatto: 'a', ricetta: 'r' },
            scaffali: [pool[0], pool[1]],
            pool
        });
        for (const sh of pool) {
            const items = assigned[sh.catalog_id] || [];
            expect(items.length).toBeGreaterThan(0);
            for (const item of items) {
                expect(typeof item).toBe('object');
                expect(item.id).toMatch(/^tmdb:\d+$/);
            }
        }
    });

    test('due giorni diversi sullo stesso pool: l\'unione dei catalog_id dei due giorni risolve', async () => {
        const giornoA = [pool[0], pool[1]];
        const giornoB = [pool[4], pool[5]];
        const assignedA = await eseguiConRisposta({
            versioni: { artefatto: 'a', ricetta: 'r' }, scaffali: giornoA, pool
        });
        const assignedB = await eseguiConRisposta({
            versioni: { artefatto: 'a', ricetta: 'r' }, scaffali: giornoB, pool
        });
        // Un client che ha in cache il manifest del giorno A chiede i catalog_id del giorno B.
        for (const sh of [...giornoA, ...giornoB]) {
            expect((assignedB[sh.catalog_id] || []).length).toBeGreaterThan(0);
            expect((assignedA[sh.catalog_id] || []).length).toBeGreaterThan(0);
        }
        const unione = new Set([...Object.keys(assignedA), ...Object.keys(assignedB)]);
        expect(unione.size).toBeGreaterThanOrEqual(pool.length);
    });

    test('senza pool (contratto di prima) assigned ha solo gli scaffali serviti', async () => {
        const assigned = await eseguiConRisposta({
            versioni: { artefatto: 'a', ricetta: 'r' },
            scaffali: [pool[0]]
        });
        expect((assigned[pool[0].catalog_id] || []).length).toBeGreaterThan(0);
        expect(assigned[pool[1].catalog_id]).toBeUndefined();
    });

    test('poolFinestra unisce gli ultimi 7 giorni per catalog_id', () => {
        const storia = [
            { giorno: '2026-01-01', scaffali: [pool[0], pool[1]] },
            { giorno: '2026-01-02', scaffali: [pool[1], pool[2]] },
            { giorno: '2026-01-11', scaffali: [pool[5]] }
        ];
        const finestra = poolFinestra(storia, 7);
        const ids = finestra.map(s => s.catalog_id);
        expect(ids).toContain('yaca_1_movie');
        expect(ids).toContain('yaca_2_movie');
        expect(ids).toContain('yaca_6_movie');
        // un catalog_id non compare due volte
        expect(new Set(ids).size).toBe(ids.length);
    });
});
