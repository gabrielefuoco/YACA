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
