/**
 * Test unitari per `medium` e `chiave` nella raccolta semi (ticket 01 / ticket 10 handoff-v3)
 * e `semiChiavi` in `rigaPubblica` (ticket 02):
 * - stesso tmdbId presente sia come film sia come serie ⇒ due voci distinte indicizzate per
 *   chiave canonica (`movie:<id>` e `tv:<id>`) in `raccoltaSemi`, `conteggiSemi`,
 *   `semiPerMotore`, `mappaSemiDaRighe`, `/seeds`, `/state` e nel payload verso il motore;
 * - numero nudo `1420` con entrambi i medium nel profilo ⇒ `400` «Seme ambiguo»;
 * - stessa chiave canonica ripetuta nello stesso medium ⇒ vince il segnale più forte, poi
 *   peso, poi data;
 * - valori legacy `series`/`anime` normalizzati a `series`; `type` assente → `movie`;
 * - `rigaPubblica` mantiene `semiChiavi` allineate e ripiega su `chiaveDaMedium` per
 *   istantanee vecchie prive del campo.
 */
jest.mock('../src/library', () => {
    const segnali = require('../src/library/signals');
    return {
        PRECEDENZA_SEGNALE: segnali.PRECEDENZA_SEGNALE,
        etichettaSorgente: segnali.etichettaSorgente,
        semiDi: jest.fn(),
        cronologiaDi: jest.fn(async () => [])
    };
});

jest.mock('../src/indice', () => ({
    getById: jest.fn(async (id, medium) => ({
        title: `${medium}:${id}`
    }))
}));

jest.mock('../src/cura/contesto', () => ({
    risolviProfiloDiAccount: jest.fn(async () => ({
        profilo: { id: 'p1', nome: 'Generale', tipo: 'generale', attivo: true, leve: {}, grezzo: {} }
    }))
}));

jest.mock('../src/cura/models/Cura', () => ({
    findOne: jest.fn()
}));

jest.mock('../src/cura/models/HomeCompilata', () => ({
    findOne: jest.fn(),
    find: jest.fn(),
    create: jest.fn(),
    updateOne: jest.fn(),
    updateMany: jest.fn(),
    deleteMany: jest.fn()
}));

jest.mock('../src/clients/graphClient', () => ({
    scaffali: jest.fn(),
    getGraphHealthVersionsCached: jest.fn(() => ({ artefatto: 'art-1', ricetta: 'ric-1' }))
}));

const library = require('../src/library');
const Cura = require('../src/cura/models/Cura');
const HomeCompilata = require('../src/cura/models/HomeCompilata');
const graphClient = require('../src/clients/graphClient');
const {
    raccoltaSemi,
    conteggiSemi,
    semiPerMotore,
    risolviRiferimentiSemi,
    mappaSemiDaRighe
} = require('../src/cura/semi');
const { leggiSemi, leggiStato } = require('../src/cura/letture');
const { compila } = require('../src/cura/compila');
const { rigaPubblica } = require('../src/cura/istantanea');
const { toSeedMediaType } = require('../src/library/seeds');

function chainLean(valore) {
    return { lean: jest.fn(async () => valore) };
}

beforeEach(() => {
    jest.clearAllMocks();
    Cura.findOne.mockReturnValue(chainLean({ operazioni: [], versione: 0 }));
    HomeCompilata.findOne.mockReturnValue(chainLean(null));
    HomeCompilata.find.mockReturnValue(chainLean([]));
    HomeCompilata.create.mockResolvedValue({});
    HomeCompilata.updateOne.mockResolvedValue({});
    HomeCompilata.updateMany.mockResolvedValue({});
    HomeCompilata.deleteMany.mockResolvedValue({});
    graphClient.scaffali.mockResolvedValue({ scaffali: [], versioni: { artefatto: 'art-1', ricetta: 'ric-1' } });
});

describe('raccoltaSemi — convivenza dei due medium con stesso tmdbId (ticket 10)', () => {
    test('movie:1420 (watched) + tv:1420 (loved) + movie:603 restano tre semi distinti', async () => {
        library.semiDi.mockImplementation(async ({ medium }) => {
            if (medium === 'movie') {
                return {
                    seeds: new Map([['1420', 1], ['603', 2]]),
                    tipi: new Map([['1420', 'watched'], ['603', 'liked']]),
                    sorgenti: new Map([['1420', 'stremio'], ['603', 'agent']]),
                    ultimaVisione: new Map([
                        ['1420', Date.parse('2026-12-01T00:00:00.000Z')],
                        ['603', Date.parse('2026-12-10T00:00:00.000Z')]
                    ]),
                    plays: new Map([['1420', 1], ['603', 2]])
                };
            }
            return {
                seeds: new Map([['1420', 4]]),
                tipi: new Map([['1420', 'loved']]),
                sorgenti: new Map([['1420', 'agent']]),
                ultimaVisione: new Map([['1420', Date.parse('2026-12-20T00:00:00.000Z')]]),
                plays: new Map([['1420', 3]])
            };
        });

        const uniti = await raccoltaSemi({ userId: 'u1', profilo: { id: 'p1' } });
        expect(uniti.size).toBe(3);
        expect(uniti.get('movie:1420')).toMatchObject({
            tmdbId: 1420,
            medium: 'movie',
            chiave: 'movie:1420',
            tipo: 'watched',
            sorgente: 'stremio',
            peso: 1,
            plays: 1
        });
        expect(uniti.get('tv:1420')).toMatchObject({
            tmdbId: 1420,
            medium: 'series',
            chiave: 'tv:1420',
            tipo: 'loved',
            sorgente: 'agent',
            peso: 4,
            plays: 3
        });
        expect(uniti.get('movie:603')).toMatchObject({
            tmdbId: 603,
            medium: 'movie',
            chiave: 'movie:603',
            tipo: 'liked',
            sorgente: 'agent',
            peso: 2,
            plays: 2
        });

        expect(conteggiSemi(uniti)).toEqual({
            totale: 3,
            loved: 1,
            liked: 1,
            watched: 1,
            libreria: 0
        });

        const perMotore = semiPerMotore(uniti);
        expect(perMotore.map(s => s.key).sort()).toEqual(['movie:1420', 'movie:603', 'tv:1420']);
        expect(perMotore.find(s => s.key === 'movie:1420')).toMatchObject({
            tmdbId: 1420,
            medium: 'movie',
            tipo: 'watched'
        });
        expect(perMotore.find(s => s.key === 'tv:1420')).toMatchObject({
            tmdbId: 1420,
            medium: 'series',
            tipo: 'loved'
        });
    });

    test('stesso id ripetuto nello stesso medium ⇒ vince segnale più forte, poi peso, poi data', async () => {
        library.semiDi.mockImplementation(async ({ medium }) => {
            if (medium === 'series') {
                return { seeds: new Map(), tipi: new Map(), sorgenti: new Map(), ultimaVisione: new Map(), plays: new Map() };
            }
            return {
                seeds: new Map([[1420, 1], ['1420', 4]]),
                tipi: new Map([[1420, 'watched'], ['1420', 'loved']]),
                sorgenti: new Map([[1420, 'stremio'], ['1420', 'agent']]),
                ultimaVisione: new Map([[1420, Date.parse('2026-12-01T00:00:00.000Z')], ['1420', Date.parse('2026-12-20T00:00:00.000Z')]]),
                plays: new Map([[1420, 1], ['1420', 2]])
            };
        });

        const uniti = await raccoltaSemi({ userId: 'u1', profilo: { id: 'p1' } });
        expect(uniti.size).toBe(1);
        expect(uniti.get('movie:1420')).toMatchObject({
            tmdbId: 1420,
            medium: 'movie',
            chiave: 'movie:1420',
            tipo: 'loved',
            sorgente: 'agent',
            peso: 4
        });
    });

    test('risolviRiferimentiSemi: numero nudo 1420 con entrambi i medium nel profilo resta 400 «Seme ambiguo»', async () => {
        library.semiDi.mockImplementation(async ({ medium }) => ({
            seeds: new Map([['1420', medium === 'series' ? 4 : 1]]),
            tipi: new Map([['1420', medium === 'series' ? 'loved' : 'watched']]),
            sorgenti: new Map([['1420', 'agent']]),
            ultimaVisione: new Map([['1420', Date.parse('2026-12-20T00:00:00.000Z')]]),
            plays: new Map([['1420', 1]])
        }));

        const uniti = await raccoltaSemi({ userId: 'u1', profilo: { id: 'p1' } });
        await expect(risolviRiferimentiSemi([1420], uniti)).rejects.toMatchObject({
            status: 400,
            message: expect.stringMatching(/Seme ambiguo/i)
        });
    });

    test('mappaSemiDaRighe mantiene sia movie:1420 sia tv:1420 come chiavi distinte', () => {
        const mappa = mappaSemiDaRighe([
            { medium: 'movie', semi: [1420, 603], semiChiavi: ['movie:1420', 'movie:603'] },
            { medium: 'series', semi: [1420], semiChiavi: ['tv:1420'] }
        ]);
        expect([...mappa.keys()].sort()).toEqual(['movie:1420', 'movie:603', 'tv:1420']);
    });

    test('/seeds, /state e compila espongono e mandano entrambe le chiavi movie:1420 e tv:1420', async () => {
        library.semiDi.mockImplementation(async ({ medium }) => {
            if (medium === 'movie') {
                return {
                    seeds: new Map([['1420', 1], ['603', 2]]),
                    tipi: new Map([['1420', 'watched'], ['603', 'liked']]),
                    sorgenti: new Map([['1420', 'stremio'], ['603', 'agent']]),
                    ultimaVisione: new Map([
                        ['1420', Date.parse('2026-12-01T00:00:00.000Z')],
                        ['603', Date.parse('2026-12-10T00:00:00.000Z')]
                    ]),
                    plays: new Map([['1420', 1], ['603', 1]])
                };
            }
            return {
                seeds: new Map([['1420', 4]]),
                tipi: new Map([['1420', 'loved']]),
                sorgenti: new Map([['1420', 'agent']]),
                ultimaVisione: new Map([['1420', Date.parse('2026-12-20T00:00:00.000Z')]]),
                plays: new Map([['1420', 2]])
            };
        });

        const resSemi = await leggiSemi({ userId: 'u1', profileId: 'p1' });
        expect(resSemi.semi.map(s => s.chiave)).toEqual(['tv:1420', 'movie:603', 'movie:1420']);
        expect(resSemi.semi.find(s => s.chiave === 'movie:1420')).toMatchObject({ tmdbId: 1420, medium: 'movie', tipo: 'watched' });
        expect(resSemi.semi.find(s => s.chiave === 'tv:1420')).toMatchObject({ tmdbId: 1420, medium: 'series', tipo: 'loved' });

        const resStato = await leggiStato({ userId: 'u1', profileId: 'p1' });
        expect(resStato.semi).toEqual({
            totale: 3,
            loved: 1,
            liked: 1,
            watched: 1,
            libreria: 0
        });

        Cura.findOne.mockReturnValue(chainLean({
            versione: 1,
            operazioni: [
                { op: 'riga.aggiungi', rowId: 'r_doppio', nome: 'Doppio', semi: ['movie:1420', 'tv:1420'] }
            ]
        }));
        await compila({ userId: 'u1', profileId: 'p1' });
        expect(graphClient.scaffali).toHaveBeenCalledTimes(1);
        const payload = graphClient.scaffali.mock.calls[0][0];
        expect(payload.semi.map(s => s.key).sort()).toEqual(['movie:1420', 'movie:603', 'tv:1420']);
        expect(payload.gruppi).toEqual([
            { riga: 'r_doppio', nome: 'Doppio', semi: ['movie:1420', 'tv:1420'] }
        ]);
    });

    test('toSeedMediaType normalizza series/anime a tv e undefined a movie (ripiego dichiarato)', () => {
        expect(toSeedMediaType('tv')).toBe('tv');
        expect(toSeedMediaType('series')).toBe('tv');
        expect(toSeedMediaType('anime')).toBe('tv');
        expect(toSeedMediaType('movie')).toBe('movie');
        expect(toSeedMediaType(undefined)).toBe('movie');
    });
});

describe('rigaPubblica — semiChiavi e ripiego legacy (ticket 02)', () => {
    test('espone semiChiavi nello stesso ordine di semi anche per righe miste', () => {
        const pub = rigaPubblica({
            rowId: 'r_mista',
            catalog_id: 'yaca_r_mista_movie',
            nome: 'Mista',
            ordine: 1,
            origine: 'agente',
            stato: 'accesa',
            medium: 'movie',
            semi: [603, 1420],
            semiChiavi: ['movie:603', 'tv:1420'],
            titoli: []
        });
        expect(pub.semi).toEqual([603, 1420]);
        expect(pub.semiChiavi).toEqual(['movie:603', 'tv:1420']);
    });

    test('istantanea vecchia senza semiChiavi ripiega su chiaveDaMedium(riga.medium, id)', () => {
        const pub = rigaPubblica({
            rowId: 'yaca_1399_series',
            catalog_id: 'yaca_1399_series',
            nome: 'Vecchia',
            ordine: 1,
            origine: 'motore',
            stato: 'accesa',
            medium: 'series',
            semi: [1399, 1396],
            titoli: []
        });
        expect(pub.semiChiavi).toEqual(['tv:1399', 'tv:1396']);
    });
});
