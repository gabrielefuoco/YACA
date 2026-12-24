/**
 * Ticket 07 — il token dell'agente.
 *
 * Collauda la superficie `/api/agent/v1/auth`:
 * - chiave Stremio valida ⇒ token (chiaro solo nella risposta, hash in db);
 * - chiave inventata ⇒ rifiuto e nessun account creato;
 * - chiave Stremio valida ma senza account YACA ⇒ rifiuto, nessuna creazione;
 * - flag AGENT_API spento ⇒ 404;
 * - revoca del token corrente ⇒ il token non passa più.
 */
const http = require('http');
const express = require('express');
const crypto = require('crypto');

jest.mock('../src/stremio/client', () => ({
    stremioClient: { post: jest.fn() }
}));
jest.mock('../src/models/UserAccount', () => ({
    findOne: jest.fn(),
    findOneAndUpdate: jest.fn(),
    create: jest.fn()
}));
jest.mock('../src/models/AddonConfig', () => ({
    findOne: jest.fn()
}));
jest.mock('../src/models/AgentToken', () => ({
    create: jest.fn(),
    findOne: jest.fn(),
    updateOne: jest.fn()
}));
jest.mock('../src/profile', () => {
    const { tipoDiProfilo } = require('../src/profile/tipo');
    return {
        risolviProfiloAttivo: jest.fn(({ addonConfig }) => addonConfig?.config?.activeProfileId || 'global'),
        vistaProfilo: jest.fn((profilo) => ({
            ...profilo,
            id: String(profilo.id),
            tipo: tipoDiProfilo(profilo)
        }))
    };
});

const { stremioClient } = require('../src/stremio/client');
const UserAccount = require('../src/models/UserAccount');
const AddonConfig = require('../src/models/AddonConfig');
const AgentToken = require('../src/models/AgentToken');

const agenteRouter = require('../src/api/agent');

const sha256 = (valore) => crypto.createHash('sha256').update(valore).digest('hex');

let server;
let port;
let envPrima;

function richiesta(method, path, body = null, headers = {}) {
    return new Promise((resolve, reject) => {
        const payload = body ? JSON.stringify(body) : null;
        const req = http.request({
            host: '127.0.0.1',
            port,
            path,
            method,
            headers: {
                ...(payload ? { 'Content-Type': 'application/json', 'Content-Length': Buffer.byteLength(payload) } : {}),
                ...headers
            }
        }, (res) => {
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

function accountEsistente() {
    return { userId: 'utente-a', email: 'a@example.com', addonUuid: 'uuid-a' };
}

function addonConfigEsistente() {
    return {
        uuid: 'uuid-a',
        profiles: [{ id: 'global', name: 'Generale' }],
        config: { activeProfileId: 'global' }
    };
}

beforeAll(async () => {
    envPrima = process.env.AGENT_API;
    process.env.AGENT_API = 'on';

    const app = express();
    app.use(express.json());
    app.use('/api/agent/v1', agenteRouter);
    server = http.createServer(app);
    await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve));
    port = server.address().port;
});

afterAll(async () => {
    await new Promise((resolve) => server.close(resolve));
    if (envPrima === undefined) delete process.env.AGENT_API;
    else process.env.AGENT_API = envPrima;
});

beforeEach(() => {
    jest.clearAllMocks();
    process.env.AGENT_API = 'on';
    AgentToken.create.mockResolvedValue({});
    AgentToken.updateOne.mockResolvedValue({ modifiedCount: 1 });
    AddonConfig.findOne.mockReturnValue({ lean: jest.fn().mockResolvedValue(addonConfigEsistente()) });
    UserAccount.findOne.mockReturnValue({ lean: jest.fn().mockResolvedValue(accountEsistente()) });
    stremioClient.post.mockResolvedValue({
        data: { result: { _id: 'stremio-1', email: 'a@example.com' } }
    });
});

describe('POST /api/agent/v1/auth', () => {
    test('chiave Stremio valida ⇒ token, in chiaro solo nella risposta e hash in db', async () => {
        const res = await richiesta('POST', '/api/agent/v1/auth', {
            stremioAuthKey: 'chiave-stremio-vera',
            label: 'agente casa'
        });

        expect(res.status).toBe(200);
        expect(typeof res.body.token).toBe('string');
        expect(res.body.token.length).toBeGreaterThanOrEqual(40);
        expect(res.body.userId).toBe('utente-a');
        expect(res.body.profiles).toEqual([
            { id: 'global', name: 'Generale', tipo: 'generale', attivo: true }
        ]);
        expect(res.body.activeProfileId).toBe('global');

        // La chiave è stata verificata contro Stremio, non solo presa per buona.
        expect(stremioClient.post).toHaveBeenCalledWith(
            '/api/getUser',
            { type: 'GetUser', authKey: 'chiave-stremio-vera' },
            expect.objectContaining({ timeout: 10000 })
        );
        // L'account è stato cercato per email/chiave, mai creato.
        expect(UserAccount.findOne).toHaveBeenCalledWith(expect.objectContaining({
            $or: expect.arrayContaining([{ 'apiKeys.stremio': 'chiave-stremio-vera' }])
        }));
        expect(UserAccount.findOneAndUpdate).not.toHaveBeenCalled();
        expect(UserAccount.create).not.toHaveBeenCalled();

        // In db finisce solo l'hash, mai il token in chiaro.
        expect(AgentToken.create).toHaveBeenCalledTimes(1);
        const salvato = AgentToken.create.mock.calls[0][0];
        expect(salvato.tokenHash).toBe(sha256(res.body.token));
        expect(salvato.tokenHash).not.toBe(res.body.token);
        expect(salvato.userId).toBe('utente-a');
        expect(salvato.label).toBe('agente casa');
        expect(salvato).toEqual(expect.objectContaining({
            createdAt: expect.any(Date),
            lastUsedAt: null,
            revokedAt: null
        }));
        expect(salvato.token).toBeUndefined();
    });

    test('chiave inventata ⇒ 401 non_autenticato e nessun account creato', async () => {
        stremioClient.post.mockResolvedValueOnce({
            data: { error: { code: 101, message: 'Session does not exist' } }
        });

        const res = await richiesta('POST', '/api/agent/v1/auth', { stremioAuthKey: 'chiave-inventata' });

        expect(res.status).toBe(401);
        expect(res.body.error.code).toBe('non_autenticato');
        expect(typeof res.body.error.message).toBe('string');
        expect(AgentToken.create).not.toHaveBeenCalled();
        expect(UserAccount.findOne).not.toHaveBeenCalled();
        expect(UserAccount.findOneAndUpdate).not.toHaveBeenCalled();
    });

    test('chiave Stremio valida ma nessun account YACA ⇒ 401, nessuna creazione', async () => {
        UserAccount.findOne.mockReturnValueOnce({ lean: jest.fn().mockResolvedValue(null) });

        const res = await richiesta('POST', '/api/agent/v1/auth', { stremioAuthKey: 'chiave-senza-account' });

        expect(res.status).toBe(401);
        expect(res.body.error.code).toBe('non_autenticato');
        expect(AgentToken.create).not.toHaveBeenCalled();
        expect(UserAccount.findOneAndUpdate).not.toHaveBeenCalled();
        expect(UserAccount.create).not.toHaveBeenCalled();
    });

    test('body senza stremioAuthKey ⇒ 400 richiesta_non_valida, nessuna chiamata a Stremio', async () => {
        const res = await richiesta('POST', '/api/agent/v1/auth', { label: 'vuoto' });

        expect(res.status).toBe(400);
        expect(res.body.error.code).toBe('richiesta_non_valida');
        expect(stremioClient.post).not.toHaveBeenCalled();
        expect(AgentToken.create).not.toHaveBeenCalled();
    });

    test('Stremio irraggiungibile ⇒ 503 motore_giu, nessun token', async () => {
        stremioClient.post.mockRejectedValueOnce(new Error('ECONNREFUSED'));

        const res = await richiesta('POST', '/api/agent/v1/auth', { stremioAuthKey: 'chiave-valida' });

        expect(res.status).toBe(503);
        expect(res.body.error.code).toBe('motore_giu');
        expect(AgentToken.create).not.toHaveBeenCalled();
    });

    test('due profili, attivo il secondo ⇒ profiles[].attivo true solo sul secondo e tipo normalizzato', async () => {
        AddonConfig.findOne.mockReturnValueOnce({
            lean: jest.fn().mockResolvedValue({
                uuid: 'uuid-a',
                profiles: [
                    { id: 'p1', name: 'Casa' },
                    { id: 'p2', name: 'Anime', tipo: 'anime' }
                ],
                config: { activeProfileId: 'p2' }
            })
        });

        const res = await richiesta('POST', '/api/agent/v1/auth', {
            stremioAuthKey: 'chiave-stremio-vera'
        });

        expect(res.status).toBe(200);
        expect(res.body.activeProfileId).toBe('p2');
        expect(res.body.profiles).toEqual([
            { id: 'p1', name: 'Casa', tipo: 'generale', attivo: false },
            { id: 'p2', name: 'Anime', tipo: 'anime', attivo: true }
        ]);
        // Nessuna seconda lettura di Mongo: l'anagrafica esce dallo stesso `AddonConfig`.
        expect(AddonConfig.findOne).toHaveBeenCalledTimes(1);
    });

    test('AGENT_API spento ⇒ 404, come se la rotta non esistesse', async () => {
        process.env.AGENT_API = 'off';

        const res = await richiesta('POST', '/api/agent/v1/auth', { stremioAuthKey: 'chiave-valida' });

        expect(res.status).toBe(404);
        expect(res.body.error.code).toBe('non_trovato');
        expect(stremioClient.post).not.toHaveBeenCalled();
        expect(AgentToken.create).not.toHaveBeenCalled();
    });
});

describe('POST /api/agent/v1/auth/revoke', () => {
    test('revoca il token corrente (solo quello presentato in Bearer)', async () => {
        const token = 'token-corrente';
        const hash = sha256(token);
        AgentToken.findOne.mockReturnValueOnce({
            lean: jest.fn().mockResolvedValue({
                tokenHash: hash,
                userId: 'utente-a',
                revokedAt: null,
                lastUsedAt: new Date()
            })
        });

        const res = await richiesta(
            'POST',
            '/api/agent/v1/auth/revoke',
            null,
            { Authorization: `Bearer ${token}` }
        );

        expect(res.status).toBe(200);
        expect(res.body.success).toBe(true);
        expect(AgentToken.findOne).toHaveBeenCalledWith({ tokenHash: hash, revokedAt: null });
        expect(AgentToken.updateOne).toHaveBeenCalledWith(
            { tokenHash: hash, revokedAt: null },
            { $set: { revokedAt: expect.any(Date) } }
        );
    });

    test('token revocato ⇒ 401 non_autenticato', async () => {
        AgentToken.findOne.mockReturnValueOnce({ lean: jest.fn().mockResolvedValue(null) });

        const res = await richiesta(
            'POST',
            '/api/agent/v1/auth/revoke',
            null,
            { Authorization: 'Bearer token-revocato' }
        );

        expect(res.status).toBe(401);
        expect(res.body.error.code).toBe('non_autenticato');
        expect(AgentToken.updateOne).not.toHaveBeenCalled();
    });
});
