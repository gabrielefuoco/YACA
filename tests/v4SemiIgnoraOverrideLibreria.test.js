/**
 * Ticket 04 (handoff-v4) — Semi ignorati, override di medium, libreria normalizzata e fix ingest Stremio.
 */
const http = require('http');
const express = require('express');
const cookieParser = require('cookie-parser');
const crypto = require('crypto');

const PROFILI = {
    'utente-a': [
        { id: 'p_a', name: 'Film e serie', tipo: 'generale', sliders: {}, settings: {} },
        { id: 'p_a2', name: 'Secondo', tipo: 'generale', sliders: {}, settings: {} }
    ],
    'utente-b': [
        { id: 'p_b', name: 'Altrui', tipo: 'generale', sliders: {}, settings: {} }
    ]
};

jest.mock('../src/library/models/WatchHistory', () => {
    const store = [];
    const clone = (v) => (v === undefined ? v : JSON.parse(JSON.stringify(v)));
    const match = (doc, filtro = {}) => Object.entries(filtro).every(([k, v]) => {
        if (v && typeof v === 'object' && '$in' in v) return v.$in.some(x => String(x) === String(doc[k]));
        return String(doc[k]) === String(v);
    });
    const model = {
        __store: store,
        __reset() { store.length = 0; },
        db: { readyState: 1 },
        findOne: (f) => ({ lean: async () => clone(store.find(d => match(d, f)) || null) }),
        find: (f = {}) => {
            const chain = {
                sort() { return chain; },
                limit() { return chain; },
                lean: async () => store.filter(d => match(d, f)).map(clone)
            };
            return chain;
        },
        updateOne: async (f, u, o = {}) => {
            const idx = store.findIndex(d => match(d, f));
            if (idx >= 0) {
                store[idx] = { ...store[idx], ...(u.$set || {}) };
                return { matchedCount: 1, modifiedCount: 1 };
            }
            if (o.upsert) {
                store.push({ ...f, ...(u.$set || {}), createdAt: new Date() });
                return { upsertedCount: 1 };
            }
            return { matchedCount: 0, modifiedCount: 0 };
        },
        deleteOne: async (f) => {
            const idx = store.findIndex(d => match(d, f));
            if (idx >= 0) store.splice(idx, 1);
            return { deletedCount: idx >= 0 ? 1 : 0 };
        },
        bulkWrite: async (ops = []) => {
            for (const op of ops) {
                if (op?.updateOne) await model.updateOne(op.updateOne.filter, op.updateOne.update, op.updateOne);
            }
            return { ok: 1 };
        }
    };
    model.getModel = () => model;
    return model;
});

jest.mock('../src/library/models/ProfileSeedRule', () => {
    const store = [];
    const clone = (v) => (v === undefined ? v : JSON.parse(JSON.stringify(v)));
    const match = (doc, filtro = {}) => Object.entries(filtro).every(([k, v]) => String(doc[k]) === String(v));
    const model = {
        __store: store,
        __reset() { store.length = 0; },
        db: { readyState: 1 },
        find: (f = {}) => ({ lean: async () => store.filter(d => match(d, f)).map(clone) }),
        updateOne: async (f, u, o = {}) => {
            const idx = store.findIndex(d => match(d, f));
            if (idx >= 0) {
                store[idx] = { ...store[idx], ...(u.$set || {}) };
                return { matchedCount: 1, modifiedCount: 1 };
            }
            if (o.upsert) {
                store.push({ ...f, ...(u.$set || {}) });
                return { upsertedCount: 1 };
            }
            return { matchedCount: 0, modifiedCount: 0 };
        },
        deleteOne: async (f) => {
            const idx = store.findIndex(d => match(d, f));
            if (idx >= 0) store.splice(idx, 1);
            return { deletedCount: idx >= 0 ? 1 : 0 };
        }
    };
    model.getModel = () => model;
    return model;
});

const mockLibreriaItems = [];
jest.mock('../src/library/models/UserLibraryItem', () => {
    const model = {
        find: () => ({
            sort() { return this; },
            lean: async () => [...mockLibreriaItems]
        })
    };
    model.getModel = () => model;
    return model;
});

jest.mock('../src/profile', () => ({
    profiliDi: jest.fn(async (userId) => PROFILI[userId] || []),
    contestoDi: jest.fn(async ({ userId, profileId } = {}) => {
        const lista = PROFILI[userId] || [];
        const scelto = lista.find(p => String(p.id) === String(profileId)) || lista[0] || null;
        return {
            userId,
            profileId: scelto?.id || null,
            addonUuid: `uuid-${userId}`,
            tipo: scelto?.tipo || 'generale',
            leve: { isolaSemi: false }
        };
    }),
    risolviProfiloAttivo: jest.fn((input = {}) => input.requested || (input.profiles && input.profiles[0]?.id) || 'p_a')
}));

jest.mock('../src/configurazione', () => ({
    accountDi: jest.fn(async (userId) => (PROFILI[userId] ? { userId, addonUuid: `uuid-${userId}` } : null)),
    accountPerAddonUuid: jest.fn(async () => null),
    trovaAccountPerEmailOAuthKey: jest.fn(),
    chiaveGlobale: jest.fn(() => 'k'),
    chiaveEffettiva: jest.fn(() => ({ chiave: 'k', motivo: null }))
}));

jest.mock('../src/models/AddonConfig', () => ({
    findOne: jest.fn(({ uuid } = {}) => {
        const userId = String(uuid || '').replace(/^uuid-/, '');
        return { lean: async () => ({ uuid, config: { activeProfileId: 'p_a' }, profiles: PROFILI[userId] || [] }) };
    }),
    updateOne: jest.fn(async () => ({ modifiedCount: 1 }))
}));

jest.mock('../src/models/TasteProfile', () => ({
    findOne: jest.fn(async () => null),
    updateOne: jest.fn(async () => ({ modifiedCount: 1 }))
}));

jest.mock('../src/models/AgentToken', () => ({
    findOne: jest.fn(),
    updateOne: jest.fn(async () => ({ modifiedCount: 1 }))
}));

jest.mock('../src/cura/models/Cura', () => ({
    findOne: jest.fn(() => ({ lean: async () => null }))
}));

jest.mock('../src/cura/models/HomeCompilata', () => ({
    findOne: jest.fn(() => ({ lean: async () => null })),
    find: jest.fn(() => ({ lean: async () => [] }))
}));

jest.mock('../src/api/auth/index', () => ({ getJwtSecret: () => 'segreto-test-v4-04' }));

jest.mock('../src/clients/graphClient', () => ({
    scaffali: jest.fn(),
    getGraphHealthVersionsCached: jest.fn(() => null)
}));

jest.mock('../src/indice', () => ({
    getById: jest.fn(async (id, type) => {
        const n = Number(id);
        if (n === 12477 && type === 'movie') {
            return { id: 12477, title: 'La tomba delle lucciole', genres: ['Animation', 'Drama', 'War'], release_date: '1988-04-16', vote_average: 8.5, original_language: 'ja' };
        }
        if (n === 12477 && type === 'tv') {
            return { id: 12477, name: 'Fourth Reading', genres: ['News'], vote_average: 8.0 };
        }
        if (n === 671 && type === 'movie') {
            return { id: 671, title: 'Harry Potter e la pietra filosofale', genres: ['Adventure', 'Fantasy'], release_date: '2001-11-16', vote_average: 7.9 };
        }
        return null;
    }),
    resolveImdbIds: jest.fn(async () => ({})),
    identita: jest.fn(() => 'id-test-04')
}));

const WatchHistory = require('../src/library/models/WatchHistory');
const ProfileSeedRule = require('../src/library/models/ProfileSeedRule');
const AgentToken = require('../src/models/AgentToken');
const { normalizeLibraryId } = require('../src/library/identity');
const LibrarySyncService = require('../src/library/ingestion/LibrarySyncService');
const ProfileBuilder = require('../src/profile/ProfileBuilder');
const agenteRouter = require('../src/api/agent');
const profiloRouter = require('../src/api/profilo');
const { svuotaCacheMetaSemi } = require('../src/cura/letture');

const sha256 = (v) => crypto.createHash('sha256').update(v).digest('hex');
const TOKEN_A = 'token-v4-04-a';

let server;
let port;
let envPrima;

function richiesta(method, path, body = null, bearer = TOKEN_A) {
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

beforeAll(async () => {
    envPrima = process.env.AGENT_API;
    process.env.AGENT_API = 'on';
    const app = express();
    app.use(express.json());
    app.use(cookieParser());
    app.use('/api/agent/v1', agenteRouter);
    app.use('/api/profilo', profiloRouter);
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
    WatchHistory.__reset();
    ProfileSeedRule.__reset();
    mockLibreriaItems.length = 0;
    svuotaCacheMetaSemi();

    const tokens = new Map([
        [sha256(TOKEN_A), { tokenHash: sha256(TOKEN_A), userId: 'utente-a', revokedAt: null, lastUsedAt: new Date() }]
    ]);
    AgentToken.findOne.mockImplementation((filtro) => ({
        lean: async () => tokens.get(filtro.tokenHash) || null
    }));
});

describe('Ticket 04 — semi ignorati', () => {
    test('ignora tv:12477 → sparisce da /seeds e /state, resta in cronologia raw, DELETE ripristina', async () => {
        const adesso = new Date('2026-12-20T10:00:00.000Z');
        WatchHistory.__store.push(
            {
                owner: 'utente-a',
                context: 'p_a',
                tmdbId: 12477,
                type: 'movie',
                source: 'stremio',
                signals: [{ type: 'loved', source: 'stremio', at: adesso }],
                lastWatchedAt: adesso
            },
            {
                owner: 'utente-a',
                context: 'p_a',
                tmdbId: 12477,
                type: 'tv',
                source: 'stremio',
                signals: [{ type: 'watched', source: 'stremio', at: adesso }],
                lastWatchedAt: adesso
            }
        );

        const ignora = await richiesta('POST', '/api/agent/v1/signals/ignora', {
            profileId: 'p_a',
            chiave: 'tv:12477',
            motivo: 'Risoluzione sbagliata Fourth Reading'
        });
        expect(ignora.status).toBe(200);
        expect(ignora.body).toMatchObject({
            profileId: 'p_a',
            chiave: 'tv:12477',
            motivo: 'Risoluzione sbagliata Fourth Reading'
        });

        const seeds = await richiesta('GET', '/api/agent/v1/seeds?profileId=p_a');
        expect(seeds.status).toBe(200);
        expect(seeds.body.semi.map(s => s.chiave)).toEqual(['movie:12477']);
        expect(seeds.body.ignorati).toHaveLength(1);
        expect(seeds.body.ignorati[0]).toMatchObject({
            chiave: 'tv:12477',
            titolo: 'Fourth Reading',
            motivo: 'Risoluzione sbagliata Fourth Reading'
        });

        const state = await richiesta('GET', '/api/agent/v1/state?profileId=p_a');
        expect(state.status).toBe(200);
        expect(state.body.semi).toEqual({ totale: 1, loved: 1, liked: 0, watched: 0, libreria: 0 });
        expect(state.body.ignorati).toHaveLength(1);
        expect(state.body.ignorati[0].chiave).toBe('tv:12477');

        // Resta in cronologia raw
        expect(WatchHistory.__store).toHaveLength(2);

        // DELETE ripristina il seme
        const del = await richiesta('DELETE', '/api/agent/v1/signals/ignora?chiave=tv:12477&profileId=p_a');
        expect(del.status).toBe(200);
        expect(del.body.rimosso).toBe(true);

        const seedsDopo = await richiesta('GET', '/api/agent/v1/seeds?profileId=p_a');
        expect(seedsDopo.body.semi.map(s => s.chiave).sort()).toEqual(['movie:12477', 'tv:12477']);
        expect(seedsDopo.body.ignorati).toEqual([]);
    });

    test('validazione chiave e isolamento profilo per ignora', async () => {
        const invalida = await richiesta('POST', '/api/agent/v1/signals/ignora', {
            profileId: 'p_a',
            chiave: '12477'
        });
        expect(invalida.status).toBe(400);

        const altrui = await richiesta('POST', '/api/agent/v1/signals/ignora', {
            profileId: 'p_b',
            chiave: 'tv:12477'
        });
        expect(altrui.status).toBe(404);
    });
});

describe('Ticket 04 — override di medium', () => {
    test('override tv:12477 → movie:12477 corregge /seeds e /state', async () => {
        const adesso = new Date('2026-12-20T10:00:00.000Z');
        WatchHistory.__store.push({
            owner: 'utente-a',
            context: 'p_a',
            tmdbId: 12477,
            type: 'tv',
            source: 'stremio',
            signals: [{ type: 'liked', source: 'stremio', at: adesso }],
            lastWatchedAt: adesso
        });

        const ov = await richiesta('POST', '/api/agent/v1/signals/override', {
            profileId: 'p_a',
            da: 'tv:12477',
            a: 'movie:12477',
            motivo: 'Era La tomba delle lucciole'
        });
        expect(ov.status).toBe(200);
        expect(ov.body).toMatchObject({ da: 'tv:12477', a: 'movie:12477' });

        const seeds = await richiesta('GET', '/api/agent/v1/seeds?profileId=p_a');
        expect(seeds.body.semi.map(s => s.chiave)).toEqual(['movie:12477']);
        expect(seeds.body.semi[0]).toMatchObject({
            chiave: 'movie:12477',
            medium: 'movie',
            titolo: 'La tomba delle lucciole',
            tipo: 'liked'
        });

        const state = await richiesta('GET', '/api/agent/v1/state?profileId=p_a');
        expect(state.body.semi).toEqual({ totale: 1, loved: 0, liked: 1, watched: 0, libreria: 0 });
    });

    test('override supporta anche chiave + medium', async () => {
        WatchHistory.__store.push({
            owner: 'utente-a',
            context: 'p_a',
            tmdbId: 12477,
            type: 'tv',
            source: 'stremio',
            signals: [{ type: 'watched', source: 'stremio', at: new Date() }],
            lastWatchedAt: new Date()
        });

        const ov = await richiesta('POST', '/api/agent/v1/signals/override', {
            profileId: 'p_a',
            chiave: 'tv:12477',
            medium: 'movie'
        });
        expect(ov.status).toBe(200);
        expect(ov.body).toMatchObject({ da: 'tv:12477', a: 'movie:12477' });
    });
});

describe('Ticket 04 — libreria normalizzata + diagnostica', () => {
    test('GET /api/profilo/libreria normalizza itemId e segnala doppio prefisso, irrisolti e tipo incoerente', async () => {
        mockLibreriaItems.push(
            { itemId: 'tmdb:671', type: 'movie', tmdbId: 671, name: 'Harry Potter' },
            { itemId: 'tmdb:movie:671', type: 'movie', name: 'Harry Potter doppio' },
            { itemId: 'kitsu:42241', type: 'anime', name: 'Anime senza mappa' },
            { itemId: 'tmdb:12477', type: 'series', tmdbId: 12477, name: 'Fourth Reading' }
        );

        const res = await richiesta('GET', '/api/profilo/libreria');
        expect(res.status).toBe(200);
        expect(Array.isArray(res.body)).toBe(true);

        const ok = res.body.find(i => i.name === 'Harry Potter');
        expect(ok).toMatchObject({
            itemId: 'movie:671',
            tmdbId: 671,
            medium: 'movie',
            fonte: 'stremio',
            risoluzione: { ok: true }
        });

        const doppio = res.body.find(i => i.name === 'Harry Potter doppio');
        expect(doppio).toMatchObject({
            itemId: 'movie:671',
            rawItemId: 'tmdb:movie:671',
            tmdbId: 671,
            medium: 'movie',
            fonte: 'stremio',
            risoluzione: { ok: false, motivo: 'doppio-prefisso' }
        });

        const kitsu = res.body.find(i => i.name === 'Anime senza mappa');
        expect(kitsu).toMatchObject({
            itemId: 'kitsu:42241',
            tmdbId: null,
            fonte: 'stremio',
            risoluzione: { ok: false, motivo: 'kitsu-senza-mappa' }
        });

        const incoerente = res.body.find(i => i.name === 'Fourth Reading');
        expect(incoerente).toMatchObject({
            itemId: 'tv:12477',
            tmdbId: 12477,
            medium: 'tv',
            risoluzione: { ok: false, motivo: 'tipo-incoerente' }
        });
    });
});

describe('Ticket 04 — fix ingest Stremio e normalizzazione doppio prefisso', () => {
    test('classifySyncItemType non trasforma un film giapponese d\'animazione in anime (tv:12477)', () => {
        const tombaLucciole = {
            _id: 'tmdb:12477',
            type: 'movie',
            name: 'La tomba delle lucciole',
            genre_ids: [16, 18, 10752],
            original_language: 'ja'
        };
        expect(LibrarySyncService.classifySyncItemType(tombaLucciole, '12477', { isAnimeTmdbId: () => true })).toBe('movie');
    });

    test('normalizeLibraryId collassa i doppi prefissi tmdb:movie:<id> e tmdb:tv:<id>', () => {
        expect(normalizeLibraryId('tmdb:movie:671')).toBe('tmdb:671');
        expect(normalizeLibraryId('tmdb:tv:12477')).toBe('tmdb:12477');
        expect(normalizeLibraryId('TMDB:series:1399')).toBe('tmdb:1399');
    });

    test('ProfileBuilder.syncStremioData preserva type=movie e tmdbId da tmdb:movie:671', async () => {
        await ProfileBuilder.syncStremioData('utente-a', {
            library: [{ id: 'tmdb:movie:671', type: 'series', state: { timesWatched: 1 } }]
        }, 'p_a');

        const doc = WatchHistory.__store.find(d => d.context === 'p_a' && Number(d.tmdbId) === 671);
        expect(doc).toBeDefined();
        expect(doc.type).toBe('movie');
    });
});
