/**
 * Ticket 01 (handoff-v3) — `rowId` stabili per le righe del motore.
 *
 * Cosa misura questo file:
 * - `isHeroCatalogId` riconosce il nuovo formato hash (`yaca_<10 hex>_<medium>`), il formato
 *   legacy numerico (`yaca_<tmdbId>_<medium>`) e le righe dichiarate dalla cura (`yaca_r_*`);
 * - il manifest dichiara correttamente gli scaffali col nuovo formato hash;
 * - `riga.ordina` / `riga.stato` / `riga.rinomina` con un `rowId` sconosciuto rispondono
 *   `400 richiesta_non_valida` nominando l'id e suggerendo di rileggere `GET /rows`;
 * - `riconciliaRighe` riconosce lo stesso cluster sia nella migrazione dal vecchio id numerico
 *   sia quando il set di semi cambia entro la soglia Jaccard;
 * - `migraOperazioni` aggiorna ogni riferimento (`rowId`, `da`, `a`, `righe`, `ids`) senza
 *   mutare l'input, e `trovaRigheOrfane` dichiara le righe rimaste senza corrispondenza;
 * - `compila` migra la cura salvata col vecchio id e restituisce `migrazioniRighe`.
 */

jest.mock('../src/clients/graphClient', () => ({
    scaffali: jest.fn(),
    getGraphHealthVersionsCached: jest.fn(() => ({ artefatto: 'art-1', ricetta: 'ric-1' }))
}));

jest.mock('../src/cura/contesto', () => ({
    risolviProfiloDiAccount: jest.fn(async () => ({
        profilo: { id: 'p1', nome: 'Generale', tipo: 'generale', attivo: true, leve: {}, grezzo: {} }
    }))
}));

jest.mock('../src/cura/semi', () => {
    const actual = jest.requireActual('../src/cura/semi');
    return {
        ...actual,
        raccoltaSemi: jest.fn(async () => new Map([
            ['1668', { tmdbId: 1668, medium: 'series', chiave: 'tv:1668', plays: 5, tipo: 'watched' }],
            ['2316', { tmdbId: 2316, medium: 'series', chiave: 'tv:2316', plays: 3, tipo: 'watched' }],
            ['1418', { tmdbId: 1418, medium: 'series', chiave: 'tv:1418', plays: 2, tipo: 'watched' }]
        ])),
        risolviRiferimentiSemi: jest.fn(async () => ({ mappa: new Map(), chiaviNumeriche: new Map() }))
    };
});

jest.mock('../src/cura/models/Cura', () => ({
    findOne: jest.fn(),
    findOneAndUpdate: jest.fn()
}));

jest.mock('../src/cura/models/Istantanea', () => ({
    findOne: jest.fn(),
    find: jest.fn(),
    create: jest.fn(),
    updateOne: jest.fn(),
    updateMany: jest.fn(),
    deleteMany: jest.fn()
}));

const { isHeroCatalogId } = require('../src/catalog/registry');
const { buildManifest } = require('../src/stremio');
const { risolviCura } = require('../src/cura/risoluzione');
const {
    riconciliaRighe,
    migraOperazioni,
    trovaRigheOrfane
} = require('../src/cura/istantanea');
const graphClient = require('../src/clients/graphClient');
const Cura = require('../src/cura/models/Cura');
const Istantanea = require('../src/cura/models/Istantanea');
const { compila } = require('../src/cura/compila');

const HASH_SITCOM = 'yaca_c8b205cdc2_series';
const HASH_NOIR = 'yaca_f8f852286e_movie';

describe('rowId stabili — registro e manifest', () => {
    test('isHeroCatalogId riconosce nuovo hash, vecchio id numerico e righe dichiarate', () => {
        expect(isHeroCatalogId(HASH_SITCOM)).toBe(true);
        expect(isHeroCatalogId(HASH_NOIR)).toBe(true);
        expect(isHeroCatalogId('yaca_1668_series')).toBe(true);
        expect(isHeroCatalogId('yaca_680_movie')).toBe(true);
        expect(isHeroCatalogId('yaca_r_abc123_movie')).toBe(true);
        expect(isHeroCatalogId('yaca_true_blend_movies')).toBe(false);
        expect(isHeroCatalogId('yaca_watchlist_movies')).toBe(false);
        expect(isHeroCatalogId('yaca_preset_pop_movies')).toBe(false);
        expect(isHeroCatalogId('yaca_search_standard')).toBe(false);
    });

    test('il manifest dichiara le righe del motore con il nuovo id hash', () => {
        const shelves = [
            { catalog_id: HASH_SITCOM, nome: 'Sitcom', medium: 'series', slot: 1 },
            { catalog_id: HASH_NOIR, nome: 'Neo-noir', medium: 'movie', slot: 2 }
        ];
        const manifest = buildManifest(
            { userId: 'u1', activeProfileId: 'p1', profiles: [{ id: 'p1', name: 'Main', shelves }], customCatalogs: [] },
            'http://localhost:7000',
            'u1',
            { shelves }
        );
        const ids = manifest.catalogs.map(c => c.id);
        expect(ids).toContain(HASH_SITCOM);
        expect(ids).toContain(HASH_NOIR);
    });
});

describe('rowId stabili — errori 400 espliciti su id sconosciuto', () => {
    const righeVive = [
        { rowId: HASH_SITCOM, nome: 'Sitcom', origine: 'motore', medium: 'series', semi: [1668, 2316], semiChiavi: ['tv:1668', 'tv:2316'] },
        { rowId: HASH_NOIR, nome: 'Neo-noir', origine: 'motore', medium: 'movie', semi: [680, 807], semiChiavi: ['movie:680', 'movie:807'] }
    ];

    test.each([
        ['riga.ordina', { op: 'riga.ordina', ids: ['yaca_1420_series', HASH_SITCOM] }, 'yaca_1420_series'],
        ['riga.stato', { op: 'riga.stato', rowId: 'yaca_1420_series', acceso: false }, 'yaca_1420_series'],
        ['riga.rinomina', { op: 'riga.rinomina', rowId: 'yaca_1420_series', nome: 'Nuovo' }, 'yaca_1420_series']
    ])('%s con rowId sconosciuto risponde 400 nominando l\'id e suggerendo GET /rows', (_nome, op, idAtteso) => {
        try {
            risolviCura({ operazioni: [op], righeVive });
            throw new Error('doveva lanciare ErroreCura');
        } catch (err) {
            expect(err.code).toBe('richiesta_non_valida');
            expect(err.status).toBe(400);
            expect(err.message).toContain(idAtteso);
            expect(err.message).toContain('GET /rows');
        }
    });
});

describe('rowId stabili — riconciliazione e migrazione operazioni', () => {
    test('riconciliaRighe migra il vecchio id numerico al nuovo hash quando i semi coincidono', () => {
        const vecchie = [
            { rowId: 'yaca_1668_series', origine: 'motore', medium: 'series', semi: [1668, 2316, 1418], semiChiavi: ['tv:1668', 'tv:2316', 'tv:1418'] }
        ];
        const nuove = [
            { rowId: HASH_SITCOM, origine: 'motore', medium: 'series', semi: [1668, 2316, 1418], semiChiavi: ['tv:1668', 'tv:2316', 'tv:1418'] }
        ];
        expect(riconciliaRighe(vecchie, nuove)).toEqual({ yaca_1668_series: HASH_SITCOM });
    });

    test('riconciliaRighe riconosce anche overlap sotto Jaccard 0.5 con stesso medium e rifiuta medium diversi senza semi comuni', () => {
        const vecchie = [
            { rowId: 'yaca_aaaaaaaaaa_series', origine: 'motore', medium: 'series', semi: [1, 2, 3], semiChiavi: ['tv:1', 'tv:2', 'tv:3'] },
            { rowId: 'yaca_bbbbbbbbbb_movie', origine: 'motore', medium: 'movie', semi: [10, 11, 12, 13], semiChiavi: ['movie:10', 'movie:11', 'movie:12', 'movie:13'] },
            { rowId: 'yaca_eeeeeeeeee_movie', origine: 'motore', medium: 'movie', semi: [50], semiChiavi: ['movie:50'] }
        ];
        const nuove = [
            // 2/3 in comune su unione 3 -> Jaccard 0.667 >= 0.5
            { rowId: 'yaca_cccccccccc_series', origine: 'motore', medium: 'series', semi: [1, 2], semiChiavi: ['tv:1', 'tv:2'] },
            // 1/5 -> Jaccard 0.2 < 0.5, ma stesso medium + seme in comune (ticket 01 v4)
            { rowId: 'yaca_dddddddddd_movie', origine: 'motore', medium: 'movie', semi: [10, 99], semiChiavi: ['movie:10', 'movie:99'] },
            // medium diverso e nessun seme in comune -> rifiutato
            { rowId: 'yaca_ffffffffff_series', origine: 'motore', medium: 'series', semi: [50], semiChiavi: ['tv:50'] }
        ];
        expect(riconciliaRighe(vecchie, nuove)).toEqual({
            yaca_aaaaaaaaaa_series: 'yaca_cccccccccc_series',
            yaca_bbbbbbbbbb_movie: 'yaca_dddddddddd_movie'
        });
    });

    test('migraOperazioni riscrive ogni riferimento senza mutare l\'input', () => {
        const originali = [
            { op: 'riga.rinomina', rowId: 'yaca_1668_series', nome: 'Le mie sitcom' },
            { op: 'riga.ordina', ids: ['yaca_1668_series', HASH_NOIR] },
            { op: 'riga.sposta', seme: 'tv:1668', da: 'yaca_1668_series', a: 'r_custom' }
        ];
        const { operazioni, migrate } = migraOperazioni(originali, { yaca_1668_series: HASH_SITCOM });
        expect(migrate).toBe(true);
        expect(originali[0].rowId).toBe('yaca_1668_series');
        expect(operazioni[0].rowId).toBe(HASH_SITCOM);
        expect(operazioni[1].ids).toEqual([HASH_SITCOM, HASH_NOIR]);
        expect(operazioni[2].da).toBe(HASH_SITCOM);
    });

    test('trovaRigheOrfane individua id non più presenti nelle righe compilate', () => {
        const ops = [
            { op: 'riga.rinomina', rowId: 'yaca_morta_movie', nome: 'X' },
            { op: 'riga.stato', rowId: HASH_SITCOM, acceso: false }
        ];
        expect(trovaRigheOrfane(ops, [{ rowId: HASH_SITCOM }])).toEqual(['yaca_morta_movie']);
    });

    test('compila migra la cura salvata con il vecchio id e restituisce migrazioniRighe', async () => {
        jest.clearAllMocks();
        const vivaVecchia = {
            id: 'ist_old',
            owner: 'u1',
            profilo: 'p1',
            viva: true,
            righe: [
                {
                    rowId: 'yaca_1668_series',
                    catalog_id: 'yaca_1668_series',
                    nome: 'Sitcom',
                    ordine: 1,
                    origine: 'motore',
                    stato: 'accesa',
                    medium: 'series',
                    semi: [1668, 2316, 1418],
                    semiChiavi: ['tv:1668', 'tv:2316', 'tv:1418'],
                    titoli: [{ key: 'tv:1100', tmdbId: 1100, medium: 'series', punteggio: 0.9 }]
                }
            ]
        };
        Cura.findOne.mockReturnValue({
            lean: jest.fn(async () => ({
                owner: 'u1',
                profilo: 'p1',
                versione: 1,
                operazioni: [
                    { op: 'riga.rinomina', rowId: 'yaca_1668_series', nome: 'Sitcom preferite' },
                    { op: 'riga.ordina', ids: ['yaca_1668_series'] }
                ]
            }))
        });
        Cura.findOneAndUpdate.mockResolvedValue({ versione: 2 });
        Istantanea.findOne.mockReturnValue({ lean: jest.fn(async () => vivaVecchia) });
        Istantanea.find.mockReturnValue({ lean: jest.fn(async () => []) });
        Istantanea.create.mockResolvedValue({});
        Istantanea.updateOne.mockResolvedValue({});
        Istantanea.updateMany.mockResolvedValue({});
        graphClient.scaffali.mockResolvedValue({
            versioni: { artefatto: 'art-1', ricetta: 'ric-1' },
            scaffali: [
                {
                    catalog_id: HASH_SITCOM,
                    nome: 'Sitcom',
                    nome_fonte: 'tassonomia',
                    medium: 'series',
                    semi_membri: [
                        { tmdbId: 1668, medium: 'series' },
                        { tmdbId: 2316, medium: 'series' },
                        { tmdbId: 1418, medium: 'series' }
                    ],
                    titoli: [{ key: 'tv:1100', tmdbId: 1100, medium: 'series', punteggio: 0.9 }]
                }
            ]
        });

        const res = await compila({ userId: 'u1', profileId: 'p1' });
        expect(res.migrazioniRighe).toEqual({ yaca_1668_series: HASH_SITCOM });
        expect(Cura.findOneAndUpdate).toHaveBeenCalledTimes(1);
        const [, update] = Cura.findOneAndUpdate.mock.calls[0];
        expect(update.$set.operazioni[0].rowId).toBe(HASH_SITCOM);
        expect(update.$set.operazioni[1].ids).toEqual([HASH_SITCOM]);
    });
});
