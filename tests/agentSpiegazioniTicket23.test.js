/**
 * Ticket 23 — le rotte delle spiegazioni dell'agente: `POST /explain` e `GET /neighbors`.
 *
 * Cosa MISURA questo file:
 * - `POST /explain` con `rowId` legge i semi dall'istantanea viva tramite la porta di
 *   `src/cura`, risolve medium e titoli dall'indice, ordina i contributi per `contributo`
 *   decrescente e include `versioni.istantanea`;
 * - `POST /explain` con `semi` espliciti risolve medium (senza inventarlo) e chiama
 *   `graphClient.spiegazione`;
 * - senza né `rowId` né `semi`, o con `semi` vuoto, o con seme sconosciuto ⇒ 400;
 * - `rowId` inesistente o nessuna istantanea viva ⇒ 404 `non_trovato`;
 * - motore giù ⇒ 503 `motore_giu`; errore 400 del motore ⇒ 400 `richiesta_non_valida`;
 * - `GET /neighbors` risolve il medium dall'indice se assente, passa `cap: k`, arricchisce
 *   i titoli, e rifiuta `k` oltre il tetto (`NEIGHBORS_K_MAX` = 100) con 400;
 * - isolamento A/B (profilo altrui ⇒ 404), `AGENT_API` spento ⇒ 404, senza Bearer ⇒ 401.
 */
const http = require('http');
const express = require('express');
const cookieParser = require('cookie-parser');
const crypto = require('crypto');

const PROFILI = {
    'utente-a': [
        { id: 'p_a', name: 'Casa', tipo: 'generale' }
    ],
    'utente-b': [
        { id: 'p_b', name: 'Altrui', tipo: 'generale' }
    ]
};

const TITOLI = {
    movie: {
        550: { id: 550, title: 'Fight Club' },
        603: { id: 603, title: 'The Matrix' },
        680: { id: 680, title: 'Pulp Fiction' },
        155: { id: 155, title: 'The Dark Knight' }
    },
    tv: {
        1396: { id: 1396, name: 'Breaking Bad' },
        1399: { id: 1399, name: 'Game of Thrones' }
    }
};

jest.mock('../src/profile', () => ({
    profiliDi: jest.fn(async (userId) => PROFILI[userId] || []),
    contestoDi: jest.fn(async ({ userId } = {}) => ({
        userId,
        profileId: (PROFILI[userId] || [])[0]?.id || null
    })),
    risolviProfiloAttivo: jest.fn((input = {}) => input.requested
        || (input.profiles && input.profiles[0]?.id)
        || 'p_a')
}));

jest.mock('../src/configurazione', () => ({
    accountDi: jest.fn(async (userId) => (PROFILI[userId] ? { userId, addonUuid: `uuid-${userId}` } : null)),
    accountPerAddonUuid: jest.fn(async () => null),
    trovaAccountPerEmailOAuthKey: jest.fn(),
    chiaveGlobale: jest.fn(() => 'chiave-finta'),
    chiaveEffettiva: jest.fn(() => ({ chiave: 'chiave-finta', motivo: null }))
}));

jest.mock('../src/models/AddonConfig', () => ({
    findOne: jest.fn(() => ({ lean: async () => null }))
}));

jest.mock('../src/models/AgentToken', () => ({
    findOne: jest.fn(),
    create: jest.fn(),
    updateOne: jest.fn(async () => ({ modifiedCount: 1 }))
}));

jest.mock('../src/api/auth/index', () => ({ getJwtSecret: () => 'segreto-test-spiegazioni' }));

jest.mock('../src/cura', () => ({
    istantaneaViva: jest.fn(),
    leggiCura: jest.fn(),
    scriviCura: jest.fn(),
    compila: jest.fn(),
    elencaIstantanee: jest.fn(),
    tornaAIstantanea: jest.fn(),
    leggiStato: jest.fn(),
    leggiSemi: jest.fn(),
    leggiRighe: jest.fn()
}));

jest.mock('../src/clients/graphClient', () => ({
    spiegazione: jest.fn(),
    vicini: jest.fn(),
    scaffali: jest.fn(),
    getGraphHealthVersionsCached: jest.fn(() => null),
    getGraphHealthVersions: jest.fn(async () => null)
}));

jest.mock('../src/indice', () => ({
    getById: jest.fn(async (id, type) => {
        const n = Number(id);
        return (TITOLI[type] && TITOLI[type][n]) || null;
    })
}));

const AgentToken = require('../src/models/AgentToken');
const cura = require('../src/cura');
const graphClient = require('../src/clients/graphClient');
const agenteRouter = require('../src/api/agent');

const sha256 = (valore) => crypto.createHash('sha256').update(valore).digest('hex');
const TOKEN_A = 'token-spiegazioni-a';

let server;
let port;
let envPrima;

function richiesta(method, path, { body = null, bearer = TOKEN_A } = {}) {
    return new Promise((resolve, reject) => {
        const payload = body ? JSON.stringify(body) : null;
        const headers = {};
        if (payload) {
            headers['Content-Type'] = 'application/json';
            headers['Content-Length'] = Buffer.byteLength(payload);
        }
        if (bearer) headers.Authorization = `Bearer ${bearer}`;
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

const postExplain = (body, opts = {}) => richiesta('POST', '/api/agent/v1/explain', { body, ...opts });
const getNeighbors = (query, opts = {}) => richiesta('GET', `/api/agent/v1/neighbors?${query}`, opts);

beforeAll(async () => {
    envPrima = process.env.AGENT_API;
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

    const tokens = new Map([
        [sha256(TOKEN_A), { tokenHash: sha256(TOKEN_A), userId: 'utente-a', revokedAt: null, lastUsedAt: new Date() }]
    ]);
    AgentToken.findOne.mockImplementation((filtro) => ({
        lean: async () => tokens.get(filtro.tokenHash) || null
    }));

    cura.istantaneaViva.mockResolvedValue({
        id: 'ist_7',
        versioni: { artefatto: 'art-v1', ricetta: 'ric-v1' },
        righe: [
            { rowId: 'r_1', nome: 'Sci-fi', medium: 'movie', semi: [603, 1396] },
            { rowId: 'r_vuota', nome: 'Vuota', medium: 'movie', semi: [] }
        ]
    });

    graphClient.spiegazione.mockResolvedValue({
        ok: true,
        punteggio: 0.75,
        contributi: [
            { key: 'tv:1396', tmdbId: 1396, peso: 1, attivazione: 0.25, contributo: 0.15 },
            { key: 'movie:603', tmdbId: 603, peso: 1.5, attivazione: 0.8, contributo: 0.6 }
        ],
        versioni: { artefatto: 'art-v1', ricetta: 'ric-v1' }
    });

    graphClient.getGraphHealthVersionsCached.mockReturnValue({ artefatto: 'art-v1', ricetta: 'ric-v1' });
    graphClient.getGraphHealthVersions.mockResolvedValue({ artefatto: 'art-v1', ricetta: 'ric-v1' });

    graphClient.vicini.mockResolvedValue({
        contratto: 2,
        versioni: { artefatto: 'vicini-16hex', ricetta: 'ric-vicini' },
        vicini: [
            { tmdbId: 603, medium: 'movie', punteggio: 0.91 },
            { tmdbId: 680, medium: 'movie', punteggio: 0.84 }
        ]
    });
});

describe('Ticket 23 — POST /api/agent/v1/explain', () => {
    test('con rowId legge i semi dall\'istantanea viva, risolve il medium e ordina i contributi', async () => {
        const res = await postExplain({
            profileId: 'p_a',
            candidato: { tmdbId: 550, medium: 'movie' },
            rowId: 'r_1'
        });

        expect(res.status).toBe(200);
        expect(cura.istantaneaViva).toHaveBeenCalledWith({ userId: 'utente-a', profileId: 'p_a' });
        expect(graphClient.spiegazione).toHaveBeenCalledWith({
            semi: [
                { key: 'movie:603', tmdbId: 603, medium: 'movie', plays: 1 },
                { key: 'tv:1396', tmdbId: 1396, medium: 'series', plays: 1 }
            ],
            candidato: { key: 'movie:550', tmdbId: 550, medium: 'movie' }
        });
        expect(res.body).toEqual({
            versioni: { artefatto: 'art-v1', ricetta: 'ric-v1', istantanea: 'ist_7' },
            punteggio: 0.75,
            contributi: [
                { tmdbId: 603, titolo: 'The Matrix', peso: 1.5, attivazione: 0.8, contributo: 0.6 },
                { tmdbId: 1396, titolo: 'Breaking Bad', peso: 1, attivazione: 0.25, contributo: 0.15 }
            ]
        });
    });

    test('con semi espliciti e candidato numerico non legge l\'istantanea', async () => {
        const res = await postExplain({
            candidato: 550,
            semi: [603, 1396]
        });

        expect(res.status).toBe(200);
        expect(cura.istantaneaViva).not.toHaveBeenCalled();
        expect(res.body.versioni).toEqual({ artefatto: 'art-v1', ricetta: 'ric-v1' });
        expect(res.body.contributi[0].tmdbId).toBe(603);
    });

    test('senza rowId né semi, con semi vuoti o con seme sconosciuto ⇒ 400', async () => {
        const mancaTutto = await postExplain({ candidato: 550 });
        expect(mancaTutto.status).toBe(400);
        expect(mancaTutto.body.error.code).toBe('richiesta_non_valida');

        const vuoti = await postExplain({ candidato: 550, semi: [] });
        expect(vuoti.status).toBe(400);
        expect(vuoti.body.error.code).toBe('richiesta_non_valida');

        const semeIgnoto = await postExplain({ candidato: 550, semi: [9999999] });
        expect(semeIgnoto.status).toBe(400);
        expect(semeIgnoto.body.error.code).toBe('richiesta_non_valida');

        const senzaCand = await postExplain({ semi: [603] });
        expect(senzaCand.status).toBe(400);
        expect(senzaCand.body.error.code).toBe('richiesta_non_valida');
    });

    test('rowId inesistente o assenza di istantanea viva ⇒ 404 non_trovato', async () => {
        const ignota = await postExplain({ candidato: 550, rowId: 'r_non_esiste' });
        expect(ignota.status).toBe(404);
        expect(ignota.body.error.code).toBe('non_trovato');

        cura.istantaneaViva.mockResolvedValueOnce(null);
        const nessuna = await postExplain({ candidato: 550, rowId: 'r_1' });
        expect(nessuna.status).toBe(404);
        expect(nessuna.body.error.code).toBe('non_trovato');
    });

    test('motore giù ⇒ 503 motore_giu; 400 del motore ⇒ 400 richiesta_non_valida', async () => {
        graphClient.spiegazione.mockRejectedValueOnce(new Error('connect ECONNREFUSED'));
        const giu = await postExplain({ candidato: 550, semi: [603] });
        expect(giu.status).toBe(503);
        expect(giu.body.error.code).toBe('motore_giu');

        const err400 = new Error('bad request');
        err400.response = { status: 400, data: { errore: 'candidato non nel canone' } };
        graphClient.spiegazione.mockRejectedValueOnce(err400);
        const bad = await postExplain({ candidato: 550, semi: [603] });
        expect(bad.status).toBe(400);
        expect(bad.body.error.code).toBe('richiesta_non_valida');
        expect(bad.body.error.message).toBe('candidato non nel canone');
    });
});

describe('Ticket 23 — GET /api/agent/v1/neighbors', () => {
    test('chiama graphClient.vicini con k e arricchisce i titoli dall\'indice', async () => {
        const res = await getNeighbors('tmdbId=550&k=10&profileId=p_a');

        expect(res.status).toBe(200);
        expect(graphClient.vicini).toHaveBeenCalledWith({
            semi: [{ tmdbId: 550, medium: 'movie' }],
            medium: 'movie',
            cap: 10
        });
        expect(res.body).toEqual({
            versioni: { artefatto: 'art-v1', ricetta: 'ric-v1' },
            titoli: [
                { tmdbId: 603, titolo: 'The Matrix', medium: 'movie', punteggio: 0.91 },
                { tmdbId: 680, titolo: 'Pulp Fiction', medium: 'movie', punteggio: 0.84 }
            ]
        });
    });

    test('con cache /health vuota chiama getGraphHealthVersions e non espone le versioni vicini', async () => {
        graphClient.getGraphHealthVersionsCached.mockReturnValueOnce(null);
        graphClient.getGraphHealthVersions.mockResolvedValueOnce({ artefatto: 'health-art', ricetta: 'health-ric' });

        const res = await getNeighbors('tmdbId=550&k=5&profileId=p_a');

        expect(res.status).toBe(200);
        expect(graphClient.getGraphHealthVersions).toHaveBeenCalledTimes(1);
        expect(res.body.versioni).toEqual({ artefatto: 'health-art', ricetta: 'health-ric' });
    });

    test('normalizza medium=tv in series e usa default k=20', async () => {
        const res = await getNeighbors('tmdbId=1396&medium=tv');

        expect(res.status).toBe(200);
        expect(graphClient.vicini).toHaveBeenCalledWith({
            semi: [{ tmdbId: 1396, medium: 'series' }],
            medium: 'series',
            cap: 20
        });
    });

    test('k oltre il tetto o non valido ⇒ 400; motore giù ⇒ 503', async () => {
        const oltre = await getNeighbors(`tmdbId=550&k=${agenteRouter.NEIGHBORS_K_MAX + 1}`);
        expect(oltre.status).toBe(400);
        expect(oltre.body.error.code).toBe('richiesta_non_valida');

        const zero = await getNeighbors('tmdbId=550&k=0');
        expect(zero.status).toBe(400);
        expect(zero.body.error.code).toBe('richiesta_non_valida');

        const senzaId = await getNeighbors('k=10');
        expect(senzaId.status).toBe(400);
        expect(senzaId.body.error.code).toBe('richiesta_non_valida');

        graphClient.vicini.mockRejectedValueOnce(new Error('timeout'));
        const giu = await getNeighbors('tmdbId=550&k=5');
        expect(giu.status).toBe(503);
        expect(giu.body.error.code).toBe('motore_giu');
    });
});

describe('Ticket 23 — isolamento, guardia AGENT_API e autenticazione', () => {
    test('profilo di un altro account ⇒ 404; AGENT_API spento ⇒ 404; senza Bearer ⇒ 401', async () => {
        const explainAltrui = await postExplain({ profileId: 'p_b', candidato: 550, semi: [603] });
        expect(explainAltrui.status).toBe(404);
        expect(explainAltrui.body.error.code).toBe('non_trovato');

        const neighborsAltrui = await getNeighbors('tmdbId=550&profileId=p_b');
        expect(neighborsAltrui.status).toBe(404);
        expect(neighborsAltrui.body.error.code).toBe('non_trovato');

        process.env.AGENT_API = 'off';
        const explainSpento = await postExplain({ candidato: 550, semi: [603] });
        expect(explainSpento.status).toBe(404);
        const neighborsSpento = await getNeighbors('tmdbId=550');
        expect(neighborsSpento.status).toBe(404);
        process.env.AGENT_API = 'on';

        const explainNoAuth = await postExplain({ candidato: 550, semi: [603] }, { bearer: null });
        expect(explainNoAuth.status).toBe(401);
        expect(explainNoAuth.body.error.code).toBe('non_autenticato');

        const neighborsNoAuth = await getNeighbors('tmdbId=550', { bearer: null });
        expect(neighborsNoAuth.status).toBe(401);
        expect(neighborsNoAuth.body.error.code).toBe('non_autenticato');
    });
});
