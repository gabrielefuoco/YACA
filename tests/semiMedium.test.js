/**
 * Test unitari per `medium` e `chiave` nella raccolta semi (ticket 01) e
 * `semiChiavi` in `rigaPubblica` (ticket 02):
 * - fusione di uno stesso tmdbId fra film e serie: vince il segnale più forte, poi peso,
 *   poi data; `medium` e `chiave` seguono sempre il segnale vincente;
 * - valori legacy `series`/`anime` normalizzati a `series`; `type` assente → `movie`;
 * - `rigaPubblica` mantiene `semiChiavi` allineate e ripiega su `chiaveDaMedium` per
 *   istantanee vecchie prive del campo.
 */
jest.mock('../src/library', () => {
    const segnali = require('../src/library/signals');
    return {
        PRECEDENZA_SEGNALE: segnali.PRECEDENZA_SEGNALE,
        etichettaSorgente: segnali.etichettaSorgente,
        semiDi: jest.fn()
    };
});

const library = require('../src/library');
const { raccoltaSemi } = require('../src/cura/semi');
const { rigaPubblica } = require('../src/cura/istantanea');
const { toSeedMediaType } = require('../src/library/seeds');

beforeEach(() => {
    jest.clearAllMocks();
});

describe('raccoltaSemi — fusione cross-medium segue il segnale vincente (ticket 01)', () => {
    test('movie watched (peso basso) vs series loved ⇒ vince series con chiave tv:1420', async () => {
        library.semiDi.mockImplementation(async ({ medium }) => {
            if (medium === 'movie') {
                return {
                    seeds: new Map([['1420', 1]]),
                    tipi: new Map([['1420', 'watched']]),
                    sorgenti: new Map([['1420', 'stremio']]),
                    ultimaVisione: new Map([['1420', Date.parse('2026-12-01T00:00:00.000Z')]]),
                    plays: new Map([['1420', 1]])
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

        const uniti = await raccoltaSemi({ userId: 'u1', profilo: { id: 'p1' } });
        expect(uniti.size).toBe(1);
        expect(uniti.get('1420')).toMatchObject({
            tmdbId: 1420,
            medium: 'series',
            chiave: 'tv:1420',
            tipo: 'loved',
            sorgente: 'agent',
            peso: 4
        });
    });

    test('stesso tipo, peso maggiore su series ⇒ vince series', async () => {
        library.semiDi.mockImplementation(async ({ medium }) => ({
            seeds: new Map([['1420', medium === 'series' ? 3.5 : 1.5]]),
            tipi: new Map([['1420', 'watched']]),
            sorgenti: new Map([['1420', medium === 'series' ? 'agent' : 'stremio']]),
            ultimaVisione: new Map([['1420', Date.parse('2026-12-01T00:00:00.000Z')]]),
            plays: new Map([['1420', 1]])
        }));

        const uniti = await raccoltaSemi({ userId: 'u1', profilo: { id: 'p1' } });
        expect(uniti.get('1420')).toMatchObject({
            medium: 'series',
            chiave: 'tv:1420',
            sorgente: 'agent',
            peso: 3.5
        });
    });

    test('stesso tipo e peso, data più recente su series ⇒ vince series', async () => {
        library.semiDi.mockImplementation(async ({ medium }) => ({
            seeds: new Map([['1420', 2]]),
            tipi: new Map([['1420', 'liked']]),
            sorgenti: new Map([['1420', medium === 'series' ? 'agent' : 'stremio']]),
            ultimaVisione: new Map([[
                '1420',
                Date.parse(medium === 'series' ? '2026-12-20T00:00:00.000Z' : '2026-12-01T00:00:00.000Z')
            ]]),
            plays: new Map([['1420', 1]])
        }));

        const uniti = await raccoltaSemi({ userId: 'u1', profilo: { id: 'p1' } });
        expect(uniti.get('1420')).toMatchObject({
            medium: 'series',
            chiave: 'tv:1420',
            sorgente: 'agent'
        });
    });

    test('movie più forte di series ⇒ resta movie con chiave movie:1420', async () => {
        library.semiDi.mockImplementation(async ({ medium }) => ({
            seeds: new Map([['1420', medium === 'movie' ? 4 : 1]]),
            tipi: new Map([['1420', medium === 'movie' ? 'loved' : 'watched']]),
            sorgenti: new Map([['1420', medium === 'movie' ? 'stremio' : 'manuale']]),
            ultimaVisione: new Map([['1420', Date.parse('2026-12-01T00:00:00.000Z')]]),
            plays: new Map([['1420', 1]])
        }));

        const uniti = await raccoltaSemi({ userId: 'u1', profilo: { id: 'p1' } });
        expect(uniti.get('1420')).toMatchObject({
            medium: 'movie',
            chiave: 'movie:1420',
            tipo: 'loved',
            sorgente: 'stremio'
        });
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
