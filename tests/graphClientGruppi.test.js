/**
 * Test del solo inoltro `gruppi` in `graphClient.scaffali` (ticket 14): misura che il campo
 * arriva al motore quando c'è, e che senza `gruppi` il payload è quello di oggi (nessuna
 * chiave in più: la parità bit-per-bit del ticket 11 comincia dal client).
 */
const axios = require('axios');

jest.mock('axios', () => ({
    post: jest.fn(),
    get: jest.fn()
}));

const graphClient = require('../src/clients/graphClient');

describe('graphClient.scaffali e i gruppi dichiarati dalla cura', () => {
    beforeEach(() => {
        jest.clearAllMocks();
        axios.post.mockResolvedValue({ status: 200, data: { ok: true, scaffali: [] } });
    });

    test('con gruppi il payload li inoltra normalizzati', async () => {
        await graphClient.scaffali({
            semi: [{ key: 'movie:603', tmdbId: 603, medium: 'movie', plays: 1 }],
            gruppi: [{ riga: 'r_7', nome: 'Serata', semi: ['movie:603'] }]
        }, { baseUrl: 'http://motore.test' });

        const [, payload] = axios.post.mock.calls[0];
        expect(payload.gruppi).toEqual([
            { riga: 'r_7', nome: 'Serata', semi: ['movie:603'] }
        ]);
        expect(payload).not.toHaveProperty('board_giorno');
    });

    test('senza gruppi il payload non ha la chiave: è quello di oggi', async () => {
        await graphClient.scaffali(
            [{ key: 'movie:603', tmdbId: 603, medium: 'movie', plays: 1 }],
            { medium: 'movie', n: 8 },
            { baseUrl: 'http://motore.test' }
        );
        const [, payload] = axios.post.mock.calls[0];
        expect(payload).not.toHaveProperty('gruppi');
        expect(payload.medium).toBe('movie');
        expect(payload.n).toBe(8);
    });
});

describe('graphClient.vicini e cache di /health', () => {
    beforeEach(() => {
        jest.clearAllMocks();
        graphClient.resetHealthCache();
    });

    test('vicini() non sovrascrive le versioni di /health in cache', async () => {
        const versioniHealth = { artefatto: '9badb7783a88731c+acc64dd603ad4831', ricetta: '1a77ac6c7b6ee0ca' };
        axios.get.mockResolvedValueOnce({
            status: 200,
            data: { ok: true, versioni: versioniHealth }
        });
        await graphClient.getGraphHealthVersions({ baseUrl: 'http://motore.test' });
        expect(graphClient.getGraphHealthVersionsCached()).toEqual(versioniHealth);

        axios.post.mockResolvedValueOnce({
            status: 200,
            data: {
                contratto: 2,
                versioni: { artefatto: 'ce896c8a8d483a4c', ricetta: '5a5e734736ddb7db' },
                vicini: [{ tmdbId: 603, medium: 'movie', punteggio: 0.9 }]
            }
        });
        await graphClient.vicini(
            { semi: [{ tmdbId: 550, medium: 'movie' }], medium: 'movie', cap: 10 },
            { baseUrl: 'http://motore.test' }
        );

        expect(graphClient.getGraphHealthVersionsCached()).toEqual(versioniHealth);
    });
});
