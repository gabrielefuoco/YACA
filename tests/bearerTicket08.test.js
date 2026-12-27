/**
 * Ticket 08 — il Bearer entra da `richiedeSessione`.
 *
 * Verifica che l'unico middleware d'identità accetti cookie **o** Bearer e produca lo stesso
 * `req.utenteId`:
 * - `/api/profilo` risponde uguale con cookie e con Bearer;
 * - il token di A non apre i dati di B (nessun `userId`/`userHandle` dal client);
 * - token revocato/assente ⇒ 401 `non_autenticato`;
 * - le rotte degli altri router protetti (`/api/configurazione`, `/api/ricerca`) accettano il Bearer.
 */
const http = require('http');
const express = require('express');
const cookieParser = require('cookie-parser');
const jwt = require('jsonwebtoken');
const crypto = require('crypto');

const SEGRETO = 'segreto-test-bearer';

jest.mock('../src/api/auth/index', () => ({
    getJwtSecret: () => SEGRETO
}));

jest.mock('../src/stremio', () => ({
    syncAllStremioData: jest.fn().mockResolvedValue({ success: true }),
    updateStremioAddonCollection: jest.fn().mockResolvedValue({ success: true }),
    resolveProfileShelves: jest.fn().mockResolvedValue([]),
    buildManifest: jest.fn(),
    catalogHandler: jest.fn().mockResolvedValue({ metas: [] }),
    stremioClient: { post: jest.fn().mockResolvedValue({ data: { result: {} } }), get: jest.fn() }
}));

jest.mock('../src/pool', () => ({
    getCachedProfileShelves: jest.fn().mockReturnValue(null),
    resolveProfileShelves: jest.fn().mockResolvedValue([])
}));

jest.mock('../src/cache/cacheInstances', () => {
    const cache = { get: jest.fn(), set: jest.fn(), clear: jest.fn().mockResolvedValue(true) };
    return {
        hybridRecommendationsCache: cache,
        catalogRequestCache: cache,
        shelvesCache: cache
    };
});

jest.mock('../src/models/UserConfig', () => ({
    resolveUserConfig: jest.fn(),
    saveUser: jest.fn()
}));

jest.mock('../src/models/UserAccount', () => ({
    findOne: jest.fn(),
    findOneAndUpdate: jest.fn(),
    updateOne: jest.fn()
}));

jest.mock('../src/models/AddonConfig', () => ({
    findOne: jest.fn(),
    updateOne: jest.fn()
}));

jest.mock('../src/models/TasteProfile', () => ({
    findOne: jest.fn(),
    updateOne: jest.fn()
}));

jest.mock('../src/models/AgentToken', () => ({
    findOne: jest.fn(),
    create: jest.fn(),
    updateOne: jest.fn()
}));

jest.mock('../src/library', () => ({
    leggiLibreria: jest.fn(),
    trovaItemLibreria: jest.fn(),
    salvaItemLibreria: jest.fn(),
    normalizeLegacyPosterHost: jest.fn((p) => p),
    applyDuplicateMarks: jest.fn(),
    previewWatchedLibrary: jest.fn(),
    removeWatchedLibrary: jest.fn(),
    salvaOrdineLibreria: jest.fn(),
    cronologiaDi: jest.fn(),
    LibraryConverterService: { convertAll: jest.fn().mockResolvedValue({}) },
    LibrarySyncService: { normalizeSyncItemId: jest.fn((id) => id) }
}));

jest.mock('../src/ricerca', () => ({
    cerca: jest.fn().mockResolvedValue({ items: [], motivi: [] }),
    TIPI_TITOLO: new Set(['titolo']),
    TIPI_GENERE: new Set(['genere']),
    TIPI_KEYWORD: new Set(['keyword']),
    TIPI_PERSONA: new Set(['persona'])
}));

const UserConfig = require('../src/models/UserConfig');
const UserAccount = require('../src/models/UserAccount');
const AddonConfig = require('../src/models/AddonConfig');
const AgentToken = require('../src/models/AgentToken');
const library = require('../src/library');

const profiloRouter = require('../src/api/profilo');
const configurazioneRouter = require('../src/api/configurazione');
const ricercaRouter = require('../src/api/ricerca');

const sha256 = (valore) => crypto.createHash('sha256').update(valore).digest('hex');

const TOKEN_A = 'token-agente-utente-a';
const TOKEN_B = 'token-agente-utente-b';
const tokenStore = new Map();

let server;
let port;
let jwtPrima;

function richiesta(method, path, { body = null, cookie = null, bearer = null } = {}) {
    return new Promise((resolve, reject) => {
        const payload = body ? JSON.stringify(body) : null;
        const headers = {};
        if (payload) {
            headers['Content-Type'] = 'application/json';
            headers['Content-Length'] = Buffer.byteLength(payload);
        }
        if (cookie) headers.Cookie = cookie;
        if (bearer) headers.Authorization = `Bearer ${bearer}`;

        const req = http.request({ host: '127.0.0.1', port, path, method, headers }, (res) => {
            let data = '';
            res.on('data', chunk => { data += chunk; });
            res.on('end', () => {
                let parsed = null;
                try { parsed = JSON.parse(data); } catch (_e) { parsed = data; }
                resolve({ status: res.statusCode, body: parsed });
            });
        });
        req.on('error', reject);
        if (payload) req.write(payload);
        req.end();
    });
}

function cookiePer(userId) {
    return `yaca_session=${jwt.sign({ userId }, SEGRETO, { issuer: 'yaca', audience: 'yaca-panel' })}`;
}

beforeAll(async () => {
    jwtPrima = process.env.JWT_SECRET;
    process.env.JWT_SECRET = SEGRETO;

    const app = express();
    app.use(express.json());
    app.use(cookieParser());
    app.use('/api/profilo', profiloRouter);
    app.use('/api/configurazione', configurazioneRouter);
    app.use('/api/ricerca', ricercaRouter);
    server = http.createServer(app);
    await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve));
    port = server.address().port;
});

afterAll(async () => {
    await new Promise((resolve) => server.close(resolve));
    if (jwtPrima === undefined) delete process.env.JWT_SECRET;
    else process.env.JWT_SECRET = jwtPrima;
});

beforeEach(() => {
    jest.clearAllMocks();
    tokenStore.clear();
    tokenStore.set(sha256(TOKEN_A), {
        tokenHash: sha256(TOKEN_A),
        userId: 'utente-a',
        revokedAt: null,
        lastUsedAt: new Date()
    });
    tokenStore.set(sha256(TOKEN_B), {
        tokenHash: sha256(TOKEN_B),
        userId: 'utente-b',
        revokedAt: null,
        lastUsedAt: new Date()
    });

    AgentToken.findOne.mockImplementation((filtro) => {
        const doc = tokenStore.get(filtro.tokenHash);
        const richiedeNonRevocato = Object.prototype.hasOwnProperty.call(filtro, 'revokedAt') && filtro.revokedAt === null;
        const valido = doc && (!richiedeNonRevocato || doc.revokedAt === null);
        return { lean: jest.fn().mockResolvedValue(valido ? doc : null) };
    });
    AgentToken.updateOne.mockResolvedValue({ modifiedCount: 1 });

    UserConfig.resolveUserConfig.mockImplementation(async (userId) => ({
        userId,
        email: `${userId}@yaca.local`,
        addonUuid: `uuid-${userId}`,
        profiles: [{ id: 'global', name: 'Generale' }],
        activeProfileId: 'global',
        configVersion: 'v1',
        customCatalogs: [],
        apiKeys: { stremio: 'chiave-stremio' }
    }));

    UserAccount.findOne.mockImplementation((filtro) => {
        const userId = typeof filtro === 'string' ? filtro : filtro?.userId;
        return {
            lean: jest.fn().mockResolvedValue({
                userId,
                addonUuid: `uuid-${userId}`,
                apiKeys: { stremio: 'chiave-stremio' }
            })
        };
    });
});

describe('Bearer dentro richiedeSessione', () => {
    test('GET /api/profilo risponde uguale con cookie e con Bearer', async () => {
        const conCookie = await richiesta('GET', '/api/profilo', { cookie: cookiePer('utente-a') });
        const conBearer = await richiesta('GET', '/api/profilo', { bearer: TOKEN_A });

        expect(conCookie.status).toBe(200);
        expect(conBearer.status).toBe(200);
        expect(conBearer.body).toEqual(conCookie.body);
        expect(conBearer.body.userId).toBe('utente-a');

        // Il lookup del Bearer è per hash, con la revoca nel filtro.
        expect(AgentToken.findOne).toHaveBeenCalledWith({
            tokenHash: sha256(TOKEN_A),
            revokedAt: null
        });
    });

    test('token di A non apre i dati di B: userId/userHandle dal client ignorati', async () => {
        library.leggiLibreria.mockResolvedValueOnce([{ itemId: 'tt1', name: 'Film di A', type: 'movie' }]);

        const res = await richiesta(
            'GET',
            '/api/profilo/libreria?userId=utente-b&userHandle=utente-b',
            { bearer: TOKEN_A }
        );

        expect(res.status).toBe(200);
        expect(UserConfig.resolveUserConfig).not.toHaveBeenCalledWith('utente-b');
        expect(UserAccount.findOne).toHaveBeenCalledWith({ userId: 'utente-a' });
        expect(library.leggiLibreria).toHaveBeenCalledWith({ addonUuid: 'uuid-utente-a' });

        const profilo = await richiesta(
            'GET',
            '/api/profilo?userId=utente-b&userHandle=utente-b',
            { bearer: TOKEN_A }
        );
        expect(profilo.status).toBe(200);
        expect(profilo.body.userId).toBe('utente-a');
        expect(UserConfig.resolveUserConfig).toHaveBeenCalledWith('utente-a');
        expect(UserConfig.resolveUserConfig).not.toHaveBeenCalledWith('utente-b');
    }, 15000);

    test('token revocato ⇒ 401 non_autenticato e nessun accesso ai dati', async () => {
        tokenStore.get(sha256(TOKEN_A)).revokedAt = new Date();

        const res = await richiesta('GET', '/api/profilo', { bearer: TOKEN_A });

        expect(res.status).toBe(401);
        expect(res.body).toEqual({
            error: {
                code: 'non_autenticato',
                message: expect.any(String)
            }
        });
        expect(UserConfig.resolveUserConfig).not.toHaveBeenCalled();
    });

    test('userHandle/userId da soli non autorizzano nulla', async () => {
        const res = await richiesta('GET', '/api/profilo?userHandle=utente-a&userId=utente-a');

        expect(res.status).toBe(401);
        expect(res.body.error.code).toBe('non_autenticato');
        expect(UserConfig.resolveUserConfig).not.toHaveBeenCalled();
    });

    test('Bearer malformato o sconosciuto ⇒ 401 non_autenticato', async () => {
        const malformato = await richiesta('GET', '/api/profilo', { bearer: 'token-che-non-esiste' });
        expect(malformato.status).toBe(401);
        expect(malformato.body.error.code).toBe('non_autenticato');

        const senzaSchema = await new Promise((resolve, reject) => {
            const req = http.request({
                host: '127.0.0.1',
                port,
                path: '/api/profilo',
                method: 'GET',
                headers: { Authorization: 'Basic abc' }
            }, (res) => {
                let data = '';
                res.on('data', c => { data += c; });
                res.on('end', () => resolve({ status: res.statusCode, body: JSON.parse(data) }));
            });
            req.on('error', reject);
            req.end();
        });
        expect(senzaSchema.status).toBe(401);
        expect(senzaSchema.body.error.code).toBe('non_autenticato');
    });

    test('le altre rotte protette accettano il Bearer come il cookie', async () => {
        const presetCookie = await richiesta('GET', '/api/configurazione/preset', { cookie: cookiePer('utente-a') });
        const presetBearer = await richiesta('GET', '/api/configurazione/preset', { bearer: TOKEN_A });
        expect(presetCookie.status).toBe(200);
        expect(presetBearer.status).toBe(200);
        expect(presetBearer.body).toEqual(presetCookie.body);

        const ricercaBearer = await richiesta('GET', '/api/ricerca?tipo=titolo&q=', { bearer: TOKEN_A });
        expect(ricercaBearer.status).toBe(200);
        expect(ricercaBearer.body.results).toEqual([]);

        const ricercaAnonima = await richiesta('GET', '/api/ricerca?tipo=titolo&q=');
        expect(ricercaAnonima.status).toBe(401);
        expect(ricercaAnonima.body.error.code).toBe('non_autenticato');
    });

    test('lastUsedAt si aggiorna solo se è vecchio di almeno 60 secondi', async () => {
        // Vecchio: aggiorna.
        tokenStore.get(sha256(TOKEN_A)).lastUsedAt = new Date(Date.now() - 5 * 60 * 1000);
        await richiesta('GET', '/api/profilo', { bearer: TOKEN_A });
        expect(AgentToken.updateOne).toHaveBeenCalledWith(
            { tokenHash: sha256(TOKEN_A), revokedAt: null },
            { $set: { lastUsedAt: expect.any(Date) } }
        );

        // Recente: non riscrive.
        AgentToken.updateOne.mockClear();
        tokenStore.get(sha256(TOKEN_A)).lastUsedAt = new Date(Date.now() - 5 * 1000);
        await richiesta('GET', '/api/profilo', { bearer: TOKEN_A });
        expect(AgentToken.updateOne).not.toHaveBeenCalled();
    });
});
