/**
 * Ticket 05 (handoff-v4) — Metadati dei semi (`generi`, `anno`, `voto`, `anime`) nelle letture con cache.
 */
const http = require('http');
const express = require('express');
const cookieParser = require('cookie-parser');
const crypto = require('crypto');

const PROFILI = {
    'utente-a': [
        { id: 'p_a', name: 'Film e serie', tipo: 'generale', sliders: {}, settings: {} }
    ]
};

jest.mock('../src/library', () => {
    const segnali = require('../src/library/signals');
    return {
        PRECEDENZA_SEGNALE: segnali.PRECEDENZA_SEGNALE,
        etichettaSorgente: segnali.etichettaSorgente,
        semiDi: jest.fn(async ({ medium }) => {
            if (medium === 'movie') {
                return {
                    seeds: new Map([['12477', 4], ['603', 3]]),
                    tipi: new Map([['12477', 'loved'], ['603', 'liked']]),
                    sorgenti: new Map([['12477', 'stremio'], ['603', 'agent']]),
                    ultimaVisione: new Map(),
                    plays: new Map([['12477', 1], ['603', 2]])
                };
            }
            return {
                seeds: new Map([['87108', 2]]),
                tipi: new Map([['87108', 'watched']]),
                sorgenti: new Map([['87108', 'stremio']]),
                ultimaVisione: new Map(),
                plays: new Map([['87108', 1]])
            };
        }),
        leggiRegoleSemi: jest.fn(async () => ({ ignorati: [], overrides: [] })),
        cronologiaDi: jest.fn(async () => [])
    };
});

jest.mock('../src/profile', () => ({
    profiliDi: jest.fn(async (userId) => PROFILI[userId] || []),
    contestoDi: jest.fn(async ({ userId } = {}) => ({
        userId,
        profileId: 'p_a',
        addonUuid: 'uuid-utente-a',
        tipo: 'generale',
        leve: { isolaSemi: false }
    })),
    risolviProfiloAttivo: jest.fn(() => 'p_a')
}));

jest.mock('../src/models/AgentToken', () => ({
    findOne: jest.fn(),
    updateOne: jest.fn(async () => ({ modifiedCount: 1 }))
}));

jest.mock('../src/cura/models/Cura', () => ({
    findOne: jest.fn(() => ({ lean: async () => null }))
}));

jest.mock('../src/cura/models/Istantanea', () => ({
    findOne: jest.fn(() => ({
        lean: async () => ({
            id: 'ist_test',
            viva: true,
            esito: 'ok',
            versioni: { artefatto: 'a1', ricetta: 'r1' },
            righe: [
                {
                    rowId: 'r_1',
                    catalog_id: 'yaca_r_1_movie',
                    nome: 'Riga Uno',
                    ordine: 0,
                    origine: 'agente',
                    stato: 'accesa',
                    medium: 'movie',
                    semi: [12477, 603],
                    semiChiavi: ['movie:12477', 'movie:603'],
                    titoli: [{ key: 'movie:12477', tmdbId: 12477, medium: 'movie', punteggio: 0.9 }]
                },
                {
                    rowId: 'r_2',
                    catalog_id: 'yaca_r_2_series',
                    nome: 'Riga Due',
                    ordine: 1,
                    origine: 'motore',
                    stato: 'accesa',
                    medium: 'series',
                    semi: [87108, 12477],
                    semiChiavi: ['tv:87108', 'movie:12477'],
                    titoli: [{ key: 'tv:87108', tmdbId: 87108, medium: 'series', punteggio: 0.85 }]
                }
            ]
        })
    })),
    find: jest.fn(() => ({ lean: async () => [] }))
}));

jest.mock('../src/api/auth/index', () => ({ getJwtSecret: () => 'segreto-test-v4-05' }));
jest.mock('../src/clients/graphClient', () => ({ scaffali: jest.fn(), getGraphHealthVersionsCached: jest.fn(() => null) }));

jest.mock('../src/indice', () => ({
    getById: jest.fn(async (id, type) => {
        const n = Number(id);
        if (n === 12477 && type === 'movie') {
            return {
                id: 12477,
                title: 'La tomba delle lucciole',
                genres: JSON.stringify(['Animation', 'Drama', 'War']),
                release_date: '1988-04-16',
                vote_average: 8.46,
                original_language: 'ja'
            };
        }
        if (n === 603 && type === 'movie') {
            return {
                id: 603,
                title: 'Matrix',
                genres: [{ id: 28, name: 'Action' }, { id: 878, name: 'Science Fiction' }],
                release_date: '1999-03-31',
                vote_average: 8.2,
                original_language: 'en'
            };
        }
        if (n === 87108 && type === 'tv') {
            return {
                id: 87108,
                name: 'Chernobyl',
                genres: 'Drama',
                first_air_date: '2019-05-06',
                vote_average: 8.7,
                original_language: 'en'
            };
        }
        return null;
    }),
    identita: jest.fn(() => 'id-v4-05')
}));

const indice = require('../src/indice');
const AgentToken = require('../src/models/AgentToken');
const agenteRouter = require('../src/api/agent');
const { svuotaCacheMetaSemi } = require('../src/cura/letture');

const sha256 = (v) => crypto.createHash('sha256').update(v).digest('hex');
const TOKEN_A = 'token-v4-05-a';

let server;
let port;
let envPrima;

function richiesta(method, path, body = null) {
    return new Promise((resolve, reject) => {
        const payload = body ? JSON.stringify(body) : null;
        const headers = { Authorization: `Bearer ${TOKEN_A}` };
        if (payload) {
            headers['Content-Type'] = 'application/json';
            headers['Content-Length'] = Buffer.byteLength(payload);
        }
        const req = http.request({ host: '127.0.0.1', port, path, method, headers }, (res) => {
            let data = '';
            res.on('data', c => { data += c; });
            res.on('end', () => {
                let parsed;
                try { parsed = JSON.parse(data); } catch (_e) { parsed = data; }
                resolve({ status: res.statusCode, body: parsed });
            });
        });
        req.on('error', reject);
        if (payload) req.write(payload);
        req.end();
    });
}

beforeAll(async () => {
    envPrima = process.env.AGENT_API;
    process.env.AGENT_API = 'on';
    const app = express();
    app.use(express.json());
    app.use(cookieParser());
    app.use('/api/agent/v1', agenteRouter);
    server = http.createServer(app);
    await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
    port = server.address().port;
});

afterAll(async () => {
    await new Promise(resolve => server.close(resolve));
    if (envPrima === undefined) delete process.env.AGENT_API;
    else process.env.AGENT_API = envPrima;
});

beforeEach(() => {
    jest.clearAllMocks();
    process.env.AGENT_API = 'on';
    svuotaCacheMetaSemi();
    AgentToken.findOne.mockImplementation((filtro) => ({
        lean: async () => filtro.tokenHash === sha256(TOKEN_A)
            ? { tokenHash: sha256(TOKEN_A), userId: 'utente-a', revokedAt: null, lastUsedAt: new Date() }
            : null
    }));
});

describe('Ticket 05 — metadati dei semi in /seeds, /rows e batch', () => {
    test('/seeds senza dettagli=1 resta retrocompatibile', async () => {
        const res = await richiesta('GET', '/api/agent/v1/seeds?profileId=p_a');
        expect(res.status).toBe(200);
        expect(res.body.semi[0]).not.toHaveProperty('generi');
        expect(res.body.semi[0]).not.toHaveProperty('anno');
    });

    test('/seeds?dettagli=1 espone generi, anno, voto e anime con cache', async () => {
        const res = await richiesta('GET', '/api/agent/v1/seeds?profileId=p_a&dettagli=1');
        expect(res.status).toBe(200);
        const tomba = res.body.semi.find(s => s.chiave === 'movie:12477');
        expect(tomba).toMatchObject({
            titolo: 'La tomba delle lucciole',
            generi: ['Animation', 'Drama', 'War'],
            anno: 1988,
            voto: 8.5,
            anime: true
        });
        const matrix = res.body.semi.find(s => s.chiave === 'movie:603');
        expect(matrix).toMatchObject({
            generi: ['Action', 'Science Fiction'],
            anno: 1999,
            voto: 8.2,
            anime: false
        });
        expect(indice.getById).toHaveBeenCalledTimes(3);

        // Seconda chiamata: servita interamente dalla cache
        await richiesta('GET', '/api/agent/v1/seeds?profileId=p_a&dettagli=1');
        expect(indice.getById).toHaveBeenCalledTimes(3);
    });

    test('/rows senza dettagli=1 resta retrocompatibile; con dettagli=1 include semiDettagli deduplicati in cache', async () => {
        const base = await richiesta('GET', '/api/agent/v1/rows?profileId=p_a');
        expect(base.status).toBe(200);
        expect(base.body.righe[0]).not.toHaveProperty('semiDettagli');

        const arricchita = await richiesta('GET', '/api/agent/v1/rows?profileId=p_a&dettagli=1');
        expect(arricchita.status).toBe(200);
        expect(arricchita.body.righe[0].semiDettagli).toHaveLength(2);
        expect(arricchita.body.righe[0].semiDettagli[0]).toMatchObject({
            chiave: 'movie:12477',
            generi: ['Animation', 'Drama', 'War'],
            anno: 1988,
            voto: 8.5,
            anime: true
        });
        expect(arricchita.body.righe[1].semiDettagli[0]).toMatchObject({
            chiave: 'tv:87108',
            titolo: 'Chernobyl',
            generi: ['Drama'],
            anno: 2019,
            voto: 8.7,
            anime: false
        });
        // movie:12477 è presente in entrambe le righe ma è stato letto dall'indice una sola volta
        expect(indice.getById).toHaveBeenCalledTimes(3);
    });

    test('POST /api/agent/v1/semi/dettagli restituisce metadati batch e rifiuta >100 chiavi o formato errato', async () => {
        const res = await richiesta('POST', '/api/agent/v1/semi/dettagli', {
            chiavi: ['movie:12477', 'tv:87108', 'movie:999999']
        });
        expect(res.status).toBe(200);
        expect(res.body.dettagli).toHaveLength(3);
        expect(res.body.dettagli[0]).toMatchObject({
            chiave: 'movie:12477',
            tmdbId: 12477,
            medium: 'movie',
            generi: ['Animation', 'Drama', 'War'],
            anno: 1988,
            voto: 8.5,
            anime: true,
            trovato: true
        });
        expect(res.body.dettagli[2]).toMatchObject({
            chiave: 'movie:999999',
            trovato: false
        });

        const troppe = await richiesta('POST', '/api/agent/v1/semi/dettagli', {
            chiavi: Array.from({ length: 101 }, (_, i) => `movie:${i + 1}`)
        });
        expect(troppe.status).toBe(400);

        const invalida = await richiesta('POST', '/api/agent/v1/semi/dettagli', {
            chiavi: ['12477']
        });
        expect(invalida.status).toBe(400);
    });
});
