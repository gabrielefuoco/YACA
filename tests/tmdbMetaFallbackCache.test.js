/**
 * A1: il fallback linguistico va in cache.
 *
 * `getTmdbMetaDetails` scriveva in `tmdbDetailsCache` il payload italiano **prima** del ripiego
 * IT → EN → lingua originale, e non riscriveva mai il risultato: una pagina calda di ricerca
 * rifaceva 20-40 chiamate TMDB vere (una o due per titolo) per un dato che non cambia.
 *
 * Qui si prova il contratto, non l'implementazione: due chiamate sullo stesso titolo devono
 * produrre **una sola** richiesta di fallback. La cache è finta ma serializza come Redis, così una
 * mutazione in RAM non può mascherare l'assenza della scrittura.
 */
const mockChiamate = [];
const mockCache = new Map();

jest.mock('../src/infra/axiosClient', () => ({
    createAxiosClient: jest.fn(() => ({
        interceptors: { request: { use: () => {} }, response: { use: () => {} } },
        request: jest.fn(),
        get: jest.fn(async (url, config) => {
            mockChiamate.push({ url, params: config?.params || {} });
            const lingua = config?.params?.language || 'it-IT';
            if (lingua === 'it-IT') {
                return {
                    data: {
                        id: 27205,
                        title: 'Inception',
                        original_title: 'Inception',
                        original_language: 'en',
                        overview: '',
                        poster_path: null,
                        images: { posters: [], backdrops: [], logos: [] },
                        videos: { results: [] },
                        credits: { cast: [], crew: [] }
                    }
                };
            }
            return {
                data: {
                    id: 27205,
                    title: 'Inception',
                    original_title: 'Inception',
                    overview: 'A thief who steals corporate secrets through dream-sharing.',
                    poster_path: '/en-poster.jpg',
                    images: { posters: [{ file_path: '/en-poster.jpg', iso_639_1: 'en' }], backdrops: [], logos: [] }
                }
            };
        })
    }))
}));

jest.mock('../src/cache/CacheManager', () => {
    return class CacheManagerFinto {
        async getWithStatus(key) {
            if (!mockCache.has(key)) return { value: undefined, status: 'miss' };
            return { value: JSON.parse(mockCache.get(key)), status: 'fresh' };
        }
        async get(key) {
            return mockCache.has(key) ? JSON.parse(mockCache.get(key)) : undefined;
        }
        async set(key, value) {
            mockCache.set(key, JSON.stringify(value));
        }
        async delete(key) { mockCache.delete(key); }
        async clear() { mockCache.clear(); }
        async getAllStats() { return {}; }
    };
});

const { getTmdbMetaDetails } = require('../src/clients/tmdb');

describe('fallback linguistico in cache', () => {
    beforeEach(() => {
        mockChiamate.length = 0;
        mockCache.clear();
    });

    it('la seconda lettura non rifà la chiamata di fallback', async () => {
        await getTmdbMetaDetails('chiave', 'tmdb:27205', 'movie');
        const fallbackPrima = mockChiamate.filter(c => c.params.language === 'en-US').length;
        expect(fallbackPrima).toBe(1);

        await getTmdbMetaDetails('chiave', 'tmdb:27205', 'movie');
        const fallbackDopo = mockChiamate.filter(c => c.params.language === 'en-US').length;

        // Prima della correzione questa era 2: la cache conteneva il payload italiano senza
        // overview, quindi il ripiego ripartiva a ogni chiamata.
        expect(fallbackDopo).toBe(fallbackPrima);
    });

    it('il titolo servito ha l\'overview del ripiego già dalla cache', async () => {
        await getTmdbMetaDetails('chiave', 'tmdb:27205', 'movie');
        const secondo = await getTmdbMetaDetails('chiave', 'tmdb:27205', 'movie');
        const descrizione = secondo?.description || secondo?.overview || '';
        expect(String(descrizione)).toContain('dream-sharing');
    });
});
