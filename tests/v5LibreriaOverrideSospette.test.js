/**
 * Ticket 03 (handoff-v5) — Libreria: override/rimozione item, risoluzioniSospette in /state,
 * diagnosi titolo-ambiguo nell'ingest Stremio e comportamento di ignora_seme sulla libreria.
 */
const http = require('http');
const express = require('express');
const cookieParser = require('cookie-parser');
const crypto = require('crypto');
const jwt = require('jsonwebtoken');

const JWT_SECRET = 'segreto-test-v5-03';
const PROFILI = {
    'utente-a': [
        { id: 'p_a', name: 'Film e serie', tipo: 'generale', sliders: {}, settings: {} }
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

jest.mock('../src/library/models/UserLibraryItem', () => {
    const store = [];
    const matchExpr = (val, expr) => {
        if (expr && typeof expr === 'object' && !(expr instanceof RegExp)) {
            if ('$in' in expr) return expr.$in.some(x => String(x) === String(val));
            if ('$ne' in expr) return val !== expr.$ne;
            if ('$exists' in expr) return expr.$exists ? val !== undefined : val === undefined;
            if ('$gt' in expr) return Number(val) > Number(expr.$gt);
            if ('$nin' in expr) return !expr.$nin.includes(val);
            if ('$regex' in expr) return new RegExp(expr.$regex).test(String(val || ''));
        }
        if (expr instanceof RegExp) return expr.test(String(val || ''));
        return String(val) === String(expr);
    };
    const getByPath = (obj, path) => path.split('.').reduce((acc, p) => (acc == null ? undefined : acc[p]), obj);
    const match = (doc, filtro = {}) => Object.entries(filtro).every(([k, v]) => {
        if (k === '$or') return v.some(sub => match(doc, sub));
        if (k === 'duplicateOf' && v === null) return doc.duplicateOf == null;
        return matchExpr(getByPath(doc, k), v);
    });
    const wrapDoc = (doc) => {
        if (!doc) return null;
        return Object.assign(doc, {
            save: async () => doc
        });
    };
    const model = {
        __store: store,
        __reset() { store.length = 0; },
        find: (f = {}) => ({
            sort() { return this; },
            lean: async () => store.filter(d => match(d, f)).map(d => JSON.parse(JSON.stringify(d)))
        }),
        findOne: (f = {}) => {
            const doc = store.find(d => match(d, f)) || null;
            return wrapDoc(doc);
        }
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

jest.mock('../src/api/auth/index', () => ({ getJwtSecret: () => JWT_SECRET }));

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
        if (n === 4556 && type === 'tv') {
            return { id: 4556, name: 'Scrubs', genres: ['Comedy'], first_air_date: '2001-10-02', vote_average: 8.0 };
        }
        if (n === 295778 && type === 'tv') {
            return { id: 295778, name: 'Scrubs', genres: ['Comedy'], first_air_date: '2026-01-01', vote_average: 7.5 };
        }
        if (n === 671 && type === 'movie') {
            return { id: 671, title: 'Harry Potter e la pietra filosofale', genres: ['Adventure', 'Fantasy'], release_date: '2001-11-16', vote_average: 7.9 };
        }
        return null;
    }),
    resolveImdbIds: jest.fn(async () => ({})),
    identita: jest.fn(() => 'id-test-v5-03')
}));

const WatchHistory = require('../src/library/models/WatchHistory');
const ProfileSeedRule = require('../src/library/models/ProfileSeedRule');
const UserLibraryItem = require('../src/library/models/UserLibraryItem');
const AgentToken = require('../src/models/AgentToken');
const LibrarySyncService = require('../src/library/ingestion/LibrarySyncService');
const agenteRouter = require('../src/api/agent');
const profiloRouter = require('../src/api/profilo');
const { svuotaCacheMetaSemi } = require('../src/cura/letture');

const sha256 = (v) => crypto.createHash('sha256').update(v).digest('hex');
const TOKEN_A = 'token-v5-03-a';
const COOKIE_A = `yaca_session=${jwt.sign({ userId: 'utente-a' }, JWT_SECRET, { issuer: 'yaca', audience: 'yaca-panel' })}`;

let server;
let port;
let envPrima;

function richiesta(method, path, body = null, { bearer = TOKEN_A, cookie = null } = {}) {
    return new Promise((resolve, reject) => {
        const payload = body ? JSON.stringify(body) : null;
        const headers = {};
        if (payload) {
            headers['Content-Type'] = 'application/json';
            headers['Content-Length'] = Buffer.byteLength(payload);
        }
        if (cookie) headers.Cookie = cookie;
        else if (bearer) headers.Authorization = `Bearer ${bearer}`;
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
    UserLibraryItem.__reset();
    svuotaCacheMetaSemi();

    const tokens = new Map([
        [sha256(TOKEN_A), { tokenHash: sha256(TOKEN_A), userId: 'utente-a', revokedAt: null, lastUsedAt: new Date() }]
    ]);
    AgentToken.findOne.mockImplementation((filtro) => ({
        lean: async () => tokens.get(filtro.tokenHash) || null
    }));
});

describe('Ticket 03 (handoff-v5) — override e rimozione item di libreria', () => {
    test('POST /api/profilo/libreria/tv:12477/override corregge /libreria, /seeds e toglie il sospetto da /state', async () => {
        const adesso = new Date('2026-12-20T10:00:00.000Z');
        UserLibraryItem.__store.push({
            addonUuid: 'uuid-utente-a',
            itemId: 'tmdb:12477',
            type: 'series',
            tmdbId: 12477,
            name: 'Fourth Reading',
            removed: false,
            duplicateOf: null,
            state: { timesWatched: 1, lastWatched: adesso.toISOString() }
        });
        WatchHistory.__store.push({
            owner: 'utente-a',
            context: 'p_a',
            tmdbId: 12477,
            type: 'tv',
            source: 'stremio',
            signals: [{ type: 'liked', source: 'stremio', at: adesso }],
            lastWatchedAt: adesso
        });

        // Prima dell'override: /state segnala tv:12477 come tipo-incoerente con chiaveSuggerita movie:12477
        const statePrima = await richiesta('GET', '/api/agent/v1/state?profileId=p_a');
        expect(statePrima.status).toBe(200);
        expect(statePrima.body.risoluzioniSospette).toEqual([
            expect.objectContaining({
                itemId: 'tv:12477',
                rawItemId: 'tmdb:12477',
                titolo: 'Fourth Reading',
                motivo: 'tipo-incoerente',
                chiaveSuggerita: 'movie:12477'
            })
        ]);

        // Override via sessione cookie (funziona sia con cookie sia con Bearer)
        const ov = await richiesta('POST', '/api/profilo/libreria/tv:12477/override', {
            profileId: 'p_a',
            medium: 'movie',
            motivo: 'Era La tomba delle lucciole'
        }, { bearer: null, cookie: COOKIE_A });
        expect(ov.status).toBe(200);
        expect(ov.body).toMatchObject({
            success: true,
            profileId: 'p_a',
            da: 'tv:12477',
            a: 'movie:12477',
            motivo: 'Era La tomba delle lucciole'
        });

        // /api/profilo/libreria riflette l'override senza mutare il documento raw
        const lib = await richiesta('GET', '/api/profilo/libreria?profileId=p_a');
        expect(lib.status).toBe(200);
        expect(lib.body).toHaveLength(1);
        expect(lib.body[0]).toMatchObject({
            itemId: 'movie:12477',
            tmdbId: 12477,
            medium: 'movie',
            risoluzione: { ok: true, override: true },
            override: { da: 'tv:12477', a: 'movie:12477' }
        });
        expect(UserLibraryItem.__store[0].type).toBe('series');

        // /seeds espone il seme corretto come movie:12477
        const seeds = await richiesta('GET', '/api/agent/v1/seeds?profileId=p_a');
        expect(seeds.status).toBe(200);
        expect(seeds.body.semi.map(s => s.chiave)).toEqual(['movie:12477']);
        expect(seeds.body.semi[0]).toMatchObject({
            chiave: 'movie:12477',
            medium: 'movie',
            titolo: 'La tomba delle lucciole'
        });

        // /state non segnala più l'item in risoluzioniSospette
        const stateDopo = await richiesta('GET', '/api/agent/v1/state?profileId=p_a');
        expect(stateDopo.status).toBe(200);
        expect(stateDopo.body.risoluzioniSospette).toEqual([]);
    });

    test('DELETE /api/profilo/libreria/tv:12477 toglie l\'item anche da /seeds (pure se visto)', async () => {
        const adesso = new Date('2026-12-20T10:00:00.000Z');
        UserLibraryItem.__store.push({
            addonUuid: 'uuid-utente-a',
            itemId: 'tmdb:12477',
            type: 'series',
            tmdbId: 12477,
            name: 'Fourth Reading',
            removed: false,
            duplicateOf: null,
            state: { timesWatched: 2, lastWatched: adesso.toISOString() }
        });
        WatchHistory.__store.push({
            owner: 'utente-a',
            context: 'p_a',
            tmdbId: 12477,
            type: 'tv',
            source: 'stremio',
            signals: [{ type: 'watched', source: 'stremio', at: adesso }],
            lastWatchedAt: adesso
        });

        const del = await richiesta('DELETE', '/api/profilo/libreria/tv:12477?profileId=p_a');
        expect(del.status).toBe(200);
        expect(del.body).toMatchObject({ success: true, chiave: 'tv:12477' });

        // Sparisce da /libreria
        const lib = await richiesta('GET', '/api/profilo/libreria?profileId=p_a');
        expect(lib.status).toBe(200);
        expect(lib.body).toEqual([]);

        // Sparisce anche da /seeds e /state (nonostante sia una visione)
        const seeds = await richiesta('GET', '/api/agent/v1/seeds?profileId=p_a');
        expect(seeds.status).toBe(200);
        expect(seeds.body.semi).toEqual([]);
    });

    test('profilo di un altro account → 404 su GET libreria, POST override e DELETE', async () => {
        const g = await richiesta('GET', '/api/profilo/libreria?profileId=p_b');
        expect(g.status).toBe(404);

        const ov = await richiesta('POST', '/api/profilo/libreria/tv:12477/override', {
            profileId: 'p_b',
            medium: 'movie'
        });
        expect(ov.status).toBe(404);

        const del = await richiesta('DELETE', '/api/profilo/libreria/tv:12477?profileId=p_b');
        expect(del.status).toBe(404);
    });
});

describe('Ticket 03 (handoff-v5) — risoluzioniSospette e ignora_seme', () => {
    test('GET /api/agent/v1/state elenca ok:false, titolo-ambiguo e item ignorati come seme', async () => {
        const adesso = new Date('2026-12-20T10:00:00.000Z');
        UserLibraryItem.__store.push(
            {
                addonUuid: 'uuid-utente-a',
                itemId: 'kitsu:42241',
                type: 'anime',
                name: 'Anime ignoto',
                removed: false,
                duplicateOf: null
            },
            {
                addonUuid: 'uuid-utente-a',
                itemId: 'tmdb:295778',
                type: 'series',
                tmdbId: 295778,
                name: 'Scrubs',
                year: '2026',
                removed: false,
                duplicateOf: null,
                risoluzione: {
                    ok: false,
                    motivo: 'titolo-ambiguo',
                    alternative: [{ itemId: 'tv:4556', tmdbId: 4556, medium: 'tv', name: 'Scrubs', year: '2001' }]
                }
            },
            {
                addonUuid: 'uuid-utente-a',
                itemId: 'tmdb:671',
                type: 'movie',
                tmdbId: 671,
                name: 'Harry Potter e la pietra filosofale',
                removed: false,
                duplicateOf: null
            }
        );
        WatchHistory.__store.push({
            owner: 'utente-a',
            context: 'p_a',
            tmdbId: 671,
            type: 'movie',
            source: 'stremio',
            signals: [{ type: 'liked', source: 'stremio', at: adesso }],
            lastWatchedAt: adesso
        });

        await richiesta('POST', '/api/agent/v1/signals/ignora', {
            profileId: 'p_a',
            chiave: 'movie:671',
            motivo: 'Non mi serve tra i semi'
        });

        // L'item ignorato RESTA visibile in libreria
        const lib = await richiesta('GET', '/api/profilo/libreria?profileId=p_a');
        expect(lib.status).toBe(200);
        expect(lib.body.map(i => i.itemId)).toContain('movie:671');

        // /state lo cita comunque in risoluzioniSospette insieme a kitsu non risolto e titolo-ambiguo
        const state = await richiesta('GET', '/api/agent/v1/state?profileId=p_a');
        expect(state.status).toBe(200);
        expect(state.body.risoluzioniSospette).toEqual(expect.arrayContaining([
            expect.objectContaining({
                itemId: 'kitsu:42241',
                titolo: 'Anime ignoto',
                motivo: 'kitsu-senza-mappa'
            }),
            expect.objectContaining({
                itemId: 'tv:295778',
                titolo: 'Scrubs',
                motivo: 'titolo-ambiguo',
                alternative: [expect.objectContaining({ itemId: 'tv:4556', year: '2001' })]
            }),
            expect.objectContaining({
                itemId: 'movie:671',
                titolo: 'Harry Potter e la pietra filosofale',
                motivo: 'ignorato-come-seme',
                ignorato: true
            })
        ]));
    });
});

describe('Ticket 03 (handoff-v5) — rilevaTitoliAmbigui nell\'ingest Stremio', () => {
    test('due candidati stesso titolo (Scrubs 2001 vs 2026) → titolo-ambiguo con alternative valorizzato', () => {
        const mappa = LibrarySyncService.rilevaTitoliAmbigui([
            { itemId: 'tmdb:295778', type: 'series', tmdbId: 295778, name: 'Scrubs', year: '2026', removed: false },
            { itemId: 'tmdb:4556', type: 'series', tmdbId: 4556, name: 'Scrubs!', year: '2001', removed: false },
            { itemId: 'tmdb:671', type: 'movie', tmdbId: 671, name: 'Harry Potter', year: '2001', removed: false },
            { itemId: 'kitsu:999', type: 'anime', name: 'Senza mappa', removed: false }
        ]);

        expect(mappa.get('tmdb:295778')).toEqual({
            ok: false,
            motivo: 'titolo-ambiguo',
            alternative: [{ itemId: 'tv:4556', tmdbId: 4556, medium: 'tv', name: 'Scrubs!', year: '2001' }]
        });
        expect(mappa.get('tmdb:4556')).toEqual({
            ok: false,
            motivo: 'titolo-ambiguo',
            alternative: [{ itemId: 'tv:295778', tmdbId: 295778, medium: 'tv', name: 'Scrubs', year: '2026' }]
        });
        expect(mappa.get('tmdb:671')).toEqual({ ok: true });
        expect(mappa.get('kitsu:999')).toEqual({ ok: false, motivo: 'kitsu-senza-mappa' });
    });

    test('stesso titolo e stesso TMDB ID → ok: true (non è titolo-ambiguo)', () => {
        const mappa = LibrarySyncService.rilevaTitoliAmbigui([
            { itemId: 'tmdb:4556', type: 'series', tmdbId: 4556, name: 'Scrubs', year: '2001', removed: false },
            { itemId: 'tt0285403', type: 'series', tmdbId: 4556, name: 'Scrubs', year: '2001', removed: false }
        ]);
        expect(mappa.get('tmdb:4556')).toEqual({ ok: true });
        expect(mappa.get('tt0285403')).toEqual({ ok: true });
    });
});
