/**
 * ACCESSO AL PANNELLO — codice d'invito (27/12/2026).
 *
 * Cosa si verifica (decisione 27/12/2026: il codice serve SOLO alla registrazione):
 * - in `invite` un account NUOVO senza codice o con codice sbagliato è 403 e Stremio NON
 *   viene mai chiamato;
 * - la risposta negata è identica per codice mancante e codice sbagliato;
 * - con il codice giusto (header o corpo) si arriva a Stremio e il cookie è `SameSite=Lax`,
 *   `HttpOnly`;
 * - un account ESISTENTE entra con le sole credenziali Stremio, senza codice;
 * - `closed` fa entrare solo gli account esistenti; `open` lascia passare tutti;
 * - `adminAuth`: 404 se `ADMIN_PASS` non c'è, 401 con password sbagliata, next con quella giusta.
 */
const http = require('http');
const express = require('express');
const cookieParser = require('cookie-parser');

const SEGRETO = 'segreto-test-invito';

jest.mock('../src/stremio', () => ({
    stremioClient: {
        post: jest.fn().mockResolvedValue({ data: { result: { authKey: 'k-stremio', user: { email: 'ok@test.com' } } } })
    },
    syncAllStremioData: jest.fn(),
    updateStremioAddonCollection: jest.fn(),
    resolveProfileShelves: jest.fn(),
    buildManifest: jest.fn(),
    catalogHandler: jest.fn()
}));

jest.mock('../src/clients/trakt', () => ({
    traktClient: { post: jest.fn() },
    checkTraktHeartbeat: jest.fn()
}));

jest.mock('../src/models/UserConfig', () => ({
    saveUser: jest.fn().mockResolvedValue({})
}));

jest.mock('../src/models/AddonConfig', () => ({
    findOne: jest.fn().mockReturnValue({ lean: jest.fn().mockResolvedValue(null) }),
    create: jest.fn().mockResolvedValue({ profiles: [], config: {} })
}));

jest.mock('../src/configurazione', () => ({
    accountDi: jest.fn().mockResolvedValue({ userId: 'u1', addonUuid: 'a1', apiKeys: {} }),
    trovaAccountPerEmailOAuthKey: jest.fn().mockResolvedValue(null),
    salvaTraktCredenziali: jest.fn(),
    disconnettiTrakt: jest.fn()
}));

const { stremioClient } = require('../src/stremio');
const configurazione = require('../src/configurazione');
const { loginHandler, getJwtSecret } = require('../src/api/auth/index');
const adminAuth = require('../src/api/middleware/adminAuth');

const CODICE = 'codice-di-invito-lungo-almeno-32-caratteri';
const JWT_PRIMA = process.env.JWT_SECRET;
const ACCESS_MODE_PRIMA = process.env.ACCESS_MODE;
const ACCESS_CODE_PRIMA = process.env.ACCESS_CODE;
const ADMIN_PASS_PRIMA = process.env.ADMIN_PASS;

let server;
let baseUrl;

function richiesta(metodo, percorso, corpo, headers = {}) {
    return new Promise((resolve, reject) => {
        const dati = corpo ? JSON.stringify(corpo) : null;
        const req = http.request(`${baseUrl}${percorso}`, {
            method: metodo,
            headers: {
                ...(dati ? { 'Content-Type': 'application/json', 'Content-Length': Buffer.byteLength(dati) } : {}),
                ...headers
            }
        }, (res) => {
            const chunks = [];
            res.on('data', (c) => chunks.push(c));
            res.on('end', () => {
                let parsed;
                const testo = Buffer.concat(chunks).toString('utf8');
                try { parsed = JSON.parse(testo); } catch (_e) { parsed = testo; }
                resolve({ status: res.statusCode, body: parsed, headers: res.headers });
            });
        });
        req.on('error', reject);
        if (dati) req.write(dati);
        req.end();
    });
}

beforeAll(async () => {
    process.env.JWT_SECRET = SEGRETO;

    const app = express();
    app.use(express.json());
    app.use(cookieParser());
    app.post('/api/auth/login', loginHandler);
    app.get('/api/admin/prova', adminAuth, (_req, res) => res.json({ ok: true }));

    await new Promise((resolve) => {
        server = http.createServer(app);
        server.listen(0, '127.0.0.1', resolve);
    });
    baseUrl = `http://127.0.0.1:${server.address().port}`;
});

afterAll(async () => {
    await new Promise((resolve) => server.close(resolve));
    const ripristina = (chiave, valore) => {
        if (valore === undefined) delete process.env[chiave];
        else process.env[chiave] = valore;
    };
    ripristina('JWT_SECRET', JWT_PRIMA);
    ripristina('ACCESS_MODE', ACCESS_MODE_PRIMA);
    ripristina('ACCESS_CODE', ACCESS_CODE_PRIMA);
    ripristina('ADMIN_PASS', ADMIN_PASS_PRIMA);
});

beforeEach(() => {
    jest.clearAllMocks();
    process.env.ACCESS_MODE = 'invite';
    process.env.ACCESS_CODE = CODICE;
    configurazione.trovaAccountPerEmailOAuthKey.mockResolvedValue(null);
});

describe('ACCESS_MODE=invite: il codice serve solo alla registrazione, e sta PRIMA di Stremio', () => {
    test('account nuovo senza codice: 200 come credenziali errate e Stremio non viene chiamato', async () => {
        const res = await richiesta('POST', '/api/auth/login', { email: 'a@b.c', password: 'pw' });
        expect(res.status).toBe(200);
        expect(res.body.success).toBe(false);
        expect(res.body.error).toBe('Credenziali non valide.');
        expect(stremioClient.post).not.toHaveBeenCalled();
    });

    test('codice sbagliato: stesso corpo del codice mancante, indistinguibile da password errata', async () => {
        const senzaCodice = await richiesta('POST', '/api/auth/login', { email: 'a@b.c', password: 'pw' });
        const codiceSbagliato = await richiesta('POST', '/api/auth/login',
            { email: 'a@b.c', password: 'pw', accessCode: 'sbagliato-sbagliato-sbagliato-sbagliato' },
            { 'x-access-code': 'sbagliato-sbagliato-sbagliato-sbagliato' });
        expect(codiceSbagliato.status).toBe(200);
        expect(codiceSbagliato.body).toEqual(senzaCodice.body);
        expect(codiceSbagliato.body.error).toBe('Credenziali non valide.');
        expect(JSON.stringify(codiceSbagliato.body)).not.toContain('a@b.c');
        expect(JSON.stringify(codiceSbagliato.body)).not.toContain(CODICE);
        expect(stremioClient.post).not.toHaveBeenCalled();
    });

    test('codice giusto nell header: si arriva a Stremio e il cookie è HttpOnly + SameSite=Lax', async () => {
        const res = await richiesta('POST', '/api/auth/login',
            { email: 'a@b.c', password: 'pw' },
            { 'x-access-code': CODICE });
        expect(res.status).toBe(200);
        expect(res.body.success).toBe(true);
        expect(stremioClient.post).toHaveBeenCalledTimes(1);
        const setCookie = (res.headers['set-cookie'] || []).join(';');
        expect(setCookie).toContain('yaca_session=');
        expect(setCookie).toContain('HttpOnly');
        expect(setCookie).toContain('SameSite=Lax');
    });

    test('codice giusto nel corpo (accessCode)', async () => {
        const res = await richiesta('POST', '/api/auth/login', { email: 'a@b.c', password: 'pw', accessCode: CODICE });
        expect(res.status).toBe(200);
        expect(stremioClient.post).toHaveBeenCalledTimes(1);
    });

    test('codice troppo corto configurato: nessun nuovo account entra', async () => {
        process.env.ACCESS_CODE = 'corto';
        const res = await richiesta('POST', '/api/auth/login',
            { email: 'a@b.c', password: 'pw' }, { 'x-access-code': 'corto' });
        expect(res.status).toBe(200);
        expect(res.body.success).toBe(false);
        expect(stremioClient.post).not.toHaveBeenCalled();
    });

    test('account esistente entra con le sole credenziali Stremio, senza codice', async () => {
        configurazione.trovaAccountPerEmailOAuthKey.mockResolvedValue({ userId: 'u1', email: 'a@b.c' });
        const res = await richiesta('POST', '/api/auth/login', { email: 'a@b.c', password: 'pw' });
        expect(res.status).toBe(200);
        expect(res.body.success).toBe(true);
        expect(stremioClient.post).toHaveBeenCalledTimes(1);
    });

    test('account esistente entra anche con un codice sbagliato (il codice non lo riguarda)', async () => {
        configurazione.trovaAccountPerEmailOAuthKey.mockResolvedValue({ userId: 'u1', email: 'a@b.c' });
        const res = await richiesta('POST', '/api/auth/login',
            { email: 'a@b.c', password: 'pw', accessCode: 'sbagliato-sbagliato-sbagliato-sbagliato' });
        expect(res.status).toBe(200);
        expect(res.body.success).toBe(true);
    });
});

describe('ACCESS_MODE=closed e open', () => {
    test('closed: account esistente entra senza codice, account nuovo no', async () => {
        process.env.ACCESS_MODE = 'closed';
        process.env.ACCESS_CODE = '';

        configurazione.trovaAccountPerEmailOAuthKey.mockResolvedValueOnce({ userId: 'u1', email: 'a@b.c' });
        const esistente = await richiesta('POST', '/api/auth/login', { email: 'a@b.c', password: 'pw' });
        expect(esistente.status).toBe(200);

        configurazione.trovaAccountPerEmailOAuthKey.mockResolvedValueOnce(null);
        stremioClient.post.mockClear();
        const nuovo = await richiesta('POST', '/api/auth/login', { email: 'nuovo@b.c', password: 'pw' });
        expect(nuovo.status).toBe(200);
        expect(nuovo.body.success).toBe(false);
        expect(stremioClient.post).not.toHaveBeenCalled();
    });

    test('open: entra senza codice', async () => {
        process.env.ACCESS_MODE = 'open';
        delete process.env.ACCESS_CODE;
        const res = await richiesta('POST', '/api/auth/login', { email: 'a@b.c', password: 'pw' });
        expect(res.status).toBe(200);
    });

    test('modalità sconosciuta ricade su invite (fail-safe)', async () => {
        process.env.ACCESS_MODE = 'boh';
        const res = await richiesta('POST', '/api/auth/login', { email: 'a@b.c', password: 'pw' });
        expect(res.status).toBe(200);
        expect(res.body.success).toBe(false);
        expect(stremioClient.post).not.toHaveBeenCalled();
    });
});

describe('adminAuth', () => {
    test('senza ADMIN_PASS la sezione non esiste (404)', async () => {
        delete process.env.ADMIN_PASS;
        const res = await richiesta('GET', '/api/admin/prova');
        expect(res.status).toBe(404);
    });

    test('password mancante o errata: 401', async () => {
        process.env.ADMIN_PASS = 'password-admin-di-prova';
        const senzaHeader = await richiesta('GET', '/api/admin/prova');
        expect(senzaHeader.status).toBe(401);
        const errata = await richiesta('GET', '/api/admin/prova', null, { 'x-admin-pass': 'sbagliata' });
        expect(errata.status).toBe(401);
    });

    test('password giusta: passa', async () => {
        process.env.ADMIN_PASS = 'password-admin-di-prova';
        const res = await richiesta('GET', '/api/admin/prova', null, { 'x-admin-pass': 'password-admin-di-prova' });
        expect(res.status).toBe(200);
    });
});

describe('token di sessione', () => {
    test('un token senza iss/aud (o firmato per altro) non apre la sessione', async () => {
        const jwt = require('jsonwebtoken');
        const { richiedeSessione } = require('../src/api/middleware/sessione');
        const app = express();
        app.use(cookieParser());
        app.get('/protetto', richiedeSessione, (req, res) => res.json({ utenteId: req.utenteId }));
        const s = await new Promise((resolve) => {
            const srv = http.createServer(app).listen(0, '127.0.0.1', () => resolve(srv));
        });
        const url = `http://127.0.0.1:${s.address().port}/protetto`;

        const senzaClaim = jwt.sign({ userId: 'u1' }, getJwtSecret());
        const perAltro = jwt.sign({ userId: 'u1' }, getJwtSecret(), { issuer: 'altro', audience: 'altro' });
        const buono = jwt.sign({ userId: 'u1' }, getJwtSecret(), { issuer: 'yaca', audience: 'yaca-panel' });

        const r1 = await globalThis.fetch(url, { headers: { Cookie: `yaca_session=${senzaClaim}` } });
        const r2 = await globalThis.fetch(url, { headers: { Cookie: `yaca_session=${perAltro}` } });
        const r3 = await globalThis.fetch(url, { headers: { Cookie: `yaca_session=${buono}` } });

        expect(r1.status).toBe(401);
        expect(r2.status).toBe(401);
        expect(r3.status).toBe(200);

        await new Promise((resolve) => s.close(resolve));
    });
});
