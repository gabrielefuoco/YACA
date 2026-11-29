/**
 * Cache-Control sulla rotta `/meta/:type/:id.json`:
 * - film: `max-age=86400, public`
 * - serie con episodi: `max-age=1800, public`
 * - serie senza episodi: `max-age=60, public` (allineato al TTL server ridotto)
 */

const http = require('http');
const express = require('express');
const axios = require('axios');

jest.mock('../src/models/UserConfig', () => ({
    resolveUserConfig: jest.fn(async () => ({
        apiKeys: { tmdb: 'test-key' },
        profiles: [{ id: 'global', settings: {} }],
        activeProfileId: 'global'
    }))
}));

const mockMetaHandler = jest.fn();
jest.mock('../src/stremio', () => {
    const actual = jest.requireActual('../src/stremio');
    return {
        ...actual,
        metaHandler: (...args) => mockMetaHandler(...args),
        isMetaDubbed: jest.fn(async () => false)
    };
});

jest.mock('../src/stremio/formatters/StremioFormatter', () => ({
    ...jest.requireActual('../src/stremio/formatters/StremioFormatter'),
    sanitizeCatalogMeta: jest.fn((meta) => meta)
}));

const stremioRouter = require('../src/api/stremio');

let server;
let baseUrl;

beforeAll((done) => {
    const app = express();
    app.use(stremioRouter);
    server = http.createServer(app);
    server.listen(0, '127.0.0.1', () => {
        baseUrl = `http://127.0.0.1:${server.address().port}`;
        done();
    });
});

afterAll((done) => {
    if (server) server.close(() => done());
    else done();
});

beforeEach(() => {
    mockMetaHandler.mockReset();
});

describe('Rotta /meta: Cache-Control per serie senza episodi', () => {
    test('serie senza episodi risponde con max-age=60, public', async () => {
        mockMetaHandler.mockResolvedValue({
            meta: { id: 'tt1442449', type: 'series', name: 'Spartacus', videos: [] }
        });

        const res = await axios.get(`${baseUrl}/prova/meta/series/tt1442449.json`);
        expect(res.status).toBe(200);
        expect(res.headers['cache-control']).toBe('max-age=60, public');
    });

    test('serie con { meta: null } risponde con max-age=60, public', async () => {
        mockMetaHandler.mockResolvedValue({ meta: null });

        const res = await axios.get(`${baseUrl}/prova/meta/series/tt9999999.json`);
        expect(res.status).toBe(200);
        expect(res.headers['cache-control']).toBe('max-age=60, public');
    });

    test('serie sana con episodi mantiene max-age=1800, public', async () => {
        mockMetaHandler.mockResolvedValue({
            meta: {
                id: 'tt1442449',
                type: 'series',
                name: 'Spartacus',
                videos: [{ id: 'tt1442449:1:1', season: 1, episode: 1 }]
            }
        });

        const res = await axios.get(`${baseUrl}/prova/meta/series/tt1442449.json`);
        expect(res.status).toBe(200);
        expect(res.headers['cache-control']).toBe('max-age=1800, public');
    });

    test('film mantiene max-age=86400, public', async () => {
        mockMetaHandler.mockResolvedValue({
            meta: { id: 'tmdb:603', type: 'movie', name: 'The Matrix' }
        });

        const res = await axios.get(`${baseUrl}/prova/meta/movie/tmdb%3A603.json`);
        expect(res.status).toBe(200);
        expect(res.headers['cache-control']).toBe('max-age=86400, public');
    });
});
