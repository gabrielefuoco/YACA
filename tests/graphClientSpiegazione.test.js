/**
 * Test di `graphClient.spiegazione` (ticket 23 / contratto ticket 19):
 * misura che il client inoltra semi sanitizzati e candidato normalizzato a
 * `POST /spiegazione`, aggiorna la cache delle versioni e propaga gli errori.
 */
const axios = require('axios');

jest.mock('axios', () => ({
    post: jest.fn(),
    get: jest.fn()
}));

const graphClient = require('../src/clients/graphClient');

describe('graphClient.spiegazione', () => {
    beforeEach(() => {
        jest.clearAllMocks();
        graphClient.resetHealthCache();
        axios.post.mockResolvedValue({
            status: 200,
            data: {
                ok: true,
                punteggio: 0.42,
                contributi: [{ key: 'movie:603', tmdbId: 603, peso: 1, attivazione: 0.42, contributo: 0.42 }],
                versioni: { artefatto: 'art-1', ricetta: 'ric-1' }
            }
        });
    });

    test('inoltra semi sanitizzati e candidato normalizzato (tv -> series)', async () => {
        const res = await graphClient.spiegazione({
            semi: [
                { key: 'movie:603', tmdbId: '603', medium: 'movie', campoEstraneo: 123 },
                { key: 'tv:1396', tmdbId: 1396, medium: 'tv', plays: 2 }
            ],
            candidato: { tmdbId: '550', medium: 'tv', key: 'tv:550' }
        }, { baseUrl: 'http://motore.test', timeout: 3000 });

        expect(res.ok).toBe(true);
        expect(axios.post).toHaveBeenCalledTimes(1);
        const [url, payload, config] = axios.post.mock.calls[0];
        expect(url).toBe('http://motore.test/spiegazione');
        expect(config.timeout).toBe(3000);
        expect(payload.semi).toEqual([
            { key: 'movie:603', tmdbId: 603, medium: 'movie', plays: 1 },
            { key: 'tv:1396', tmdbId: 1396, medium: 'series', plays: 2 }
        ]);
        expect(payload.candidato).toEqual({
            key: 'tv:550',
            tmdbId: 550,
            medium: 'series'
        });
        expect(graphClient.getGraphHealthVersionsCached()).toEqual({
            artefatto: 'art-1',
            ricetta: 'ric-1'
        });
    });

    test('accetta candidato numerico e lo avvolge in { tmdbId }', async () => {
        await graphClient.spiegazione({
            semi: [{ key: 'movie:603', tmdbId: 603, medium: 'movie' }],
            candidato: 550
        }, { baseUrl: 'http://motore.test' });

        const [, payload] = axios.post.mock.calls[0];
        expect(payload.candidato).toEqual({ tmdbId: 550 });
    });

    test('solleva se lo stato HTTP non è 200', async () => {
        axios.post.mockResolvedValue({ status: 502, data: {} });
        await expect(
            graphClient.spiegazione({ semi: [], candidato: 550 }, { baseUrl: 'http://motore.test' })
        ).rejects.toThrow('502');
    });
});
