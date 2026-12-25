/**
 * Ticket 02 & Ticket 06 (handoff-v4):
 * - separazione `versione` (scritture) vs `revisioneMigrazione` / `migrazione` in `compila`;
 * - `409 conflitto_versione` diagnostico (`versioneAttuale`, `origine`, `aggiornataIl`, `soloId`, `operazioniCambiate`);
 * - `GET /cure` con `migrazione` e `ultimaScrittura: { origine, il }`;
 * - `GET /cure/storico?limit=20`;
 * - `PATCH /api/agent/v1/cure` in delta atomico (`aggiungi`, `aggiorna`, `rimuovi`, `ordina`);
 * - concorrenza tra due PATCH con la stessa `expectedVersion`;
 * - limite operazioni a 60 (60 ok, 61 400);
 * - `riga.aggiungi` + `riga.unisci` (e `riga.semiMotore` su riga motore) nella stessa richiesta (`PUT` e `PATCH`).
 */
const http = require('http');
const express = require('express');
const cookieParser = require('cookie-parser');
const crypto = require('crypto');

const mockProfiliPerUtente = {
    'utente-a': [
        { id: 'p_a', name: 'Casa', tipo: 'generale', sliders: { tonalita: 0, notorieta: 0 }, settings: {} }
    ]
};

jest.mock('../src/profile', () => ({
    profiliDi: jest.fn(async (userId) => mockProfiliPerUtente[userId] || []),
    contestoDi: jest.fn(async ({ userId, profileId } = {}) => {
        const lista = mockProfiliPerUtente[userId] || [];
        const scelto = lista.find(p => String(p.id) === String(profileId)) || lista[0] || null;
        return {
            userId,
            profileId: scelto?.id || 'p_a',
            addonUuid: `uuid-${userId}`,
            tipo: scelto?.tipo || 'generale',
            leve: { medium: null, anime: 'neutral', kids: false, isolaSemi: false },
            selettoriEffettivi: { film: true, serie: true, anime: 'neutral' },
            kidsMode: false,
            sliders: {}
        };
    }),
    risolviProfiloAttivo: jest.fn((input = {}) => input.requested || 'p_a')
}));

jest.mock('../src/api/auth/index', () => ({ getJwtSecret: () => 'segreto-test-v4-0206' }));
jest.mock('../src/configurazione', () => ({ accountDi: jest.fn(), trovaAccountPerEmailOAuthKey: jest.fn() }));
jest.mock('../src/stremio/client', () => ({ stremioClient: { post: jest.fn(), get: jest.fn() } }));
jest.mock('../src/models/AddonConfig', () => ({ findOne: jest.fn(), updateOne: jest.fn() }));
jest.mock('../src/models/AgentToken', () => ({ findOne: jest.fn(), updateOne: jest.fn() }));

jest.mock('../src/library', () => {
    const segnali = require('../src/library/signals');
    return {
        PRECEDENZA_SEGNALE: segnali.PRECEDENZA_SEGNALE,
        etichettaSorgente: segnali.etichettaSorgente,
        semiDi: jest.fn(),
        cronologiaDi: jest.fn(),
        getSeedTimestamp: jest.fn(v => {
            const t = v instanceof Date ? v.getTime() : Date.parse(String(v));
            return Number.isFinite(t) ? t : 0;
        })
    };
});

jest.mock('../src/indice', () => ({ getById: jest.fn() }));
jest.mock('../src/clients/graphClient', () => ({
    scaffali: jest.fn(),
    getGraphHealthVersionsCached: jest.fn(() => ({ artefatto: 'art-1', ricetta: 'ric-1' }))
}));

jest.mock('../src/cura/models/Cura', () => {
    const store = [];
    const clone = (v) => (v === undefined ? v : JSON.parse(JSON.stringify(v)));
    const match = (doc, filter = {}) => Object.entries(filter).every(([k, v]) => doc[k] === v);
    const applicaPush = (corrente, push) => {
        const out = Array.isArray(corrente) ? [...corrente] : [];
        if (!push || typeof push !== 'object') return out;
        for (const [campo, spec] of Object.entries(push)) {
            if (campo !== 'storico') continue;
            if (spec && typeof spec === 'object' && Array.isArray(spec.$each)) {
                out.push(...clone(spec.$each));
                if (Number.isInteger(spec.$slice) && spec.$slice < 0) {
                    return out.slice(spec.$slice);
                }
            } else {
                out.push(clone(spec));
            }
        }
        return out;
    };
    return {
        __store: store,
        __reset() { store.length = 0; },
        findOne(filter) {
            const doc = store.find(d => match(d, filter));
            return { lean: async () => clone(doc || null) };
        },
        findOneAndUpdate(filter, update, options = {}) {
            const idx = store.findIndex(d => d.owner === filter.owner && d.profilo === filter.profilo);
            if (idx >= 0) {
                if (filter.versione !== undefined && Number(store[idx].versione) !== Number(filter.versione)) {
                    const err = new Error('E11000 duplicate key');
                    err.code = 11000;
                    throw err;
                }
                const inc = update.$inc || {};
                const prossimo = {
                    ...store[idx],
                    ...(update.$set ? clone(update.$set) : {}),
                    versione: (Number(store[idx].versione) || 0) + Number(inc.versione || 0),
                    revisioneMigrazione: (Number(store[idx].revisioneMigrazione) || 0) + Number(inc.revisioneMigrazione || 0),
                    storico: update.$push ? applicaPush(store[idx].storico, update.$push) : (store[idx].storico || [])
                };
                store[idx] = prossimo;
                return { lean: async () => clone(prossimo) };
            }
            if (options.upsert) {
                const inc = update.$inc || {};
                const inserito = {
                    owner: filter.owner,
                    profilo: filter.profilo,
                    ...(update.$set ? clone(update.$set) : {}),
                    versione: Number(filter.versione ?? 0) + Number(inc.versione || 0),
                    revisioneMigrazione: Number(inc.revisioneMigrazione || 0),
                    migrazione: update.$set?.migrazione ? clone(update.$set.migrazione) : null,
                    ultimaScrittura: update.$set?.ultimaScrittura ? clone(update.$set.ultimaScrittura) : null,
                    storico: update.$push ? applicaPush([], update.$push) : []
                };
                store.push(inserito);
                return { lean: async () => clone(inserito) };
            }
            return { lean: async () => null };
        }
    };
});

jest.mock('../src/cura/models/HomeCompilata', () => {
    const store = [];
    const clone = (v) => (v === undefined ? v : JSON.parse(JSON.stringify(v)));
    function match(doc, filter = {}) {
        for (const [k, v] of Object.entries(filter)) {
            if (v && typeof v === 'object' && !(v instanceof Date)) {
                if ('$ne' in v) { if (doc[k] === v.$ne) return false; continue; }
                if ('$in' in v) { if (!v.$in.includes(doc[k])) return false; continue; }
            }
            if (typeof v === 'boolean') { if (Boolean(doc[k]) !== v) return false; continue; }
            if (doc[k] !== v) return false;
        }
        return true;
    }
    return {
        __store: store,
        __reset() { store.length = 0; },
        findOne(filter) {
            const doc = store.find(d => match(d, filter));
            return { lean: async () => clone(doc || null) };
        },
        find(filter = {}) {
            const chain = {
                lean: async () => store.filter(d => match(d, filter)).map(clone),
                sort() { return chain; },
                limit() { return chain; }
            };
            return chain;
        },
        create: jest.fn(async (doc) => { store.push(clone(doc)); return clone(doc); }),
        updateMany: jest.fn(async (filter, update) => {
            let n = 0;
            for (const d of store) {
                if (match(d, filter)) { Object.assign(d, update.$set || {}); n += 1; }
            }
            return { modifiedCount: n };
        }),
        updateOne: jest.fn(async (filter, update) => {
            const d = store.find(x => match(x, filter));
            if (!d) return { modifiedCount: 0 };
            Object.assign(d, update.$set || {});
            return { modifiedCount: 1 };
        }),
        deleteMany: jest.fn(async (filter) => {
            for (let i = store.length - 1; i >= 0; i -= 1) {
                if (match(store[i], filter)) store.splice(i, 1);
            }
            return { deletedCount: 1 };
        })
    };
});

const library = require('../src/library');
const indice = require('../src/indice');
const graphClient = require('../src/clients/graphClient');
const Cura = require('../src/cura/models/Cura');
const HomeCompilata = require('../src/cura/models/HomeCompilata');
const AgentToken = require('../src/models/AgentToken');
const agenteRouter = require('../src/api/agent');

const sha256 = (v) => crypto.createHash('sha256').update(v).digest('hex');
const TOKEN_A = 'token-v4-0206-a';

let server;
let port;
let envPrima;

function richiesta(method, path, body = null) {
    return new Promise((resolve, reject) => {
        const payload = body !== null ? JSON.stringify(body) : null;
        const headers = { Authorization: `Bearer ${TOKEN_A}` };
        if (payload !== null) {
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
        if (payload !== null) req.write(payload);
        req.end();
    });
}

beforeAll(async () => {
    envPrima = process.env.AGENT_API;
    process.env.AGENT_API = 'on';
    const app = express();
    app.use(express.json());
    app.use(cookieParser());
    app.use('/api/agent/v1', cookieParser(), agenteRouter);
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
    Cura.__reset();
    HomeCompilata.__reset();

    const tokens = new Map([
        [sha256(TOKEN_A), { tokenHash: sha256(TOKEN_A), userId: 'utente-a', revokedAt: null, lastUsedAt: new Date() }]
    ]);
    AgentToken.findOne.mockImplementation((filtro) => ({
        lean: jest.fn().mockResolvedValue(tokens.get(filtro.tokenHash) || null)
    }));

    indice.getById.mockImplementation(async (id, type) => {
        const n = Number(id);
        if (!Number.isFinite(n) || n <= 0) return null;
        if (type === 'tv') return { id: n, name: `Serie ${n}` };
        return { id: n, title: `Film ${n}` };
    });

    library.semiDi.mockImplementation(async ({ medium }) => (medium === 'movie'
        ? { seeds: new Map([['155', 4], ['603', 3], ['13', 3]]), tipi: new Map([['155', 'loved'], ['603', 'liked'], ['13', 'liked']]) }
        : { seeds: new Map([['1399', 4]]), tipi: new Map([['1399', 'loved']]) }));
    library.cronologiaDi.mockResolvedValue([]);
});

describe('Ticket 02 — versione e migrazione separate, diagnosi 409 e storico', () => {
    test('compilazione con migrazione non incrementa versione, valorizza migrazione e preserva expectedVersion', async () => {
        // Compilazione 1: crea riga motore
        graphClient.scaffali.mockResolvedValueOnce({
            versioni: { artefatto: 'art-1', ricetta: 'ric-1' },
            scaffali: [
                {
                    catalog_id: 'yaca_anime00001_series',
                    nome: 'Isekai',
                    nome_fonte: 'tassonomia',
                    medium: 'series',
                    semi_membri: [
                        { tmdbId: 1001, medium: 'series' },
                        { tmdbId: 1002, medium: 'series' }
                    ],
                    titoli: [{ key: 'tv:5001', tmdbId: 5001, medium: 'series', punteggio: 0.9 }]
                }
            ]
        });
        await richiesta('POST', '/api/agent/v1/compile', {});

        // Scrittura utente -> versione 1
        const put1 = await richiesta('PUT', '/api/agent/v1/cure', {
            operazioni: [{ op: 'riga.stato', rowId: 'yaca_anime00001_series', acceso: false }]
        });
        expect(put1.status).toBe(200);
        expect(put1.body.versione).toBe(1);
        expect(put1.body.migrazione).toBeNull();
        expect(put1.body.ultimaScrittura).toEqual({
            origine: 'agente',
            il: expect.any(String)
        });

        // Compilazione 2: il cluster cambia id -> migrazione automatica
        graphClient.scaffali.mockResolvedValueOnce({
            versioni: { artefatto: 'art-1', ricetta: 'ric-1' },
            scaffali: [
                {
                    catalog_id: 'yaca_anime99999_series',
                    nome: 'Isekai · Reincarnazione',
                    nome_fonte: 'tassonomia',
                    medium: 'series',
                    semi_membri: [
                        { tmdbId: 1001, medium: 'series' },
                        { tmdbId: 1002, medium: 'series' }
                    ],
                    titoli: [{ key: 'tv:5001', tmdbId: 5001, medium: 'series', punteggio: 0.9 }]
                }
            ]
        });
        const comp2 = await richiesta('POST', '/api/agent/v1/compile', {});
        expect(comp2.status).toBe(200);
        expect(comp2.body.migrazioniRighe).toEqual({
            yaca_anime00001_series: 'yaca_anime99999_series'
        });

        // GET /cure: versione resta 1, migrazione è valorizzata
        const getCura = await richiesta('GET', '/api/agent/v1/cure');
        expect(getCura.status).toBe(200);
        expect(getCura.body.versione).toBe(1);
        expect(getCura.body.migrazione).toEqual({
            il: expect.any(String),
            da: 0,
            a: 1
        });
        expect(getCura.body.ultimaScrittura.origine).toBe('agente');
        expect(getCura.body.operazioni[0].rowId).toBe('yaca_anime99999_series');

        // 409 con expectedVersion sbagliata (0) riporta origine: 'migrazione' e soloId: true
        const conflitto = await richiesta('PUT', '/api/agent/v1/cure', {
            expectedVersion: 0,
            operazioni: [{ op: 'riga.stato', rowId: 'yaca_anime99999_series', acceso: false }]
        });
        expect(conflitto.status).toBe(409);
        expect(conflitto.body.error).toMatchObject({
            code: 'conflitto_versione',
            versioneAttuale: 1,
            origine: 'migrazione',
            aggiornataIl: expect.any(String),
            soloId: true,
            operazioniCambiate: false
        });

        // expectedVersion: 1 (quella di prima della migrazione) è ancora valida!
        const put2 = await richiesta('PUT', '/api/agent/v1/cure', {
            expectedVersion: 1,
            operazioni: [{ op: 'riga.rinomina', rowId: 'yaca_anime99999_series', nome: 'Anime Spenti' }]
        });
        expect(put2.status).toBe(200);
        expect(put2.body.versione).toBe(2);

        // GET /cure/storico elenca dalla più recente: scrittura v2, migrazione rev 1, scrittura v1
        const storico = await richiesta('GET', '/api/agent/v1/cure/storico?limit=20');
        expect(storico.status).toBe(200);
        expect(storico.body.versione).toBe(2);
        expect(storico.body.storico).toHaveLength(3);
        expect(storico.body.storico[0]).toMatchObject({
            versione: 2,
            origine: 'agente',
            soloId: false
        });
        expect(storico.body.storico[1]).toMatchObject({
            versione: 1,
            revisioneMigrazione: 1,
            origine: 'migrazione',
            soloId: true,
            operazioniCambiate: 1
        });
        expect(storico.body.storico[2]).toMatchObject({
            versione: 1,
            origine: 'agente',
            soloId: false
        });
    });

    test('409 dopo scrittura agente riporta origine agente e soloId false; storico valida limit', async () => {
        await richiesta('PUT', '/api/agent/v1/cure', {
            operazioni: [{ op: 'riga.aggiungi', rowId: 'r_uno', nome: 'Uno', semi: ['movie:603'] }]
        });
        const conflitto = await richiesta('PATCH', '/api/agent/v1/cure', {
            expectedVersion: 0,
            aggiungi: [{ op: 'riga.aggiungi', rowId: 'r_due', nome: 'Due', semi: ['movie:155'] }]
        });
        expect(conflitto.status).toBe(409);
        expect(conflitto.body.error).toMatchObject({
            code: 'conflitto_versione',
            versioneAttuale: 1,
            origine: 'agente',
            aggiornataIl: expect.any(String),
            soloId: false,
            operazioniCambiate: true
        });

        const limitBad = await richiesta('GET', '/api/agent/v1/cure/storico?limit=0');
        expect(limitBad.status).toBe(400);
    });
});

describe('Ticket 06 — PATCH delta, limite 60 e aggiungi+unisci atomici', () => {
    test('PATCH delta: aggiungi, aggiorna, rimuovi, ordina preservano le righe esistenti e alzano versione di 1', async () => {
        const init = await richiesta('PUT', '/api/agent/v1/cure', {
            operazioni: [
                { op: 'riga.aggiungi', rowId: 'r_prima', nome: 'Prima', semi: ['movie:603'] },
                { op: 'riga.aggiungi', rowId: 'r_seconda', nome: 'Seconda', semi: ['movie:155'] }
            ]
        });
        expect(init.status).toBe(200);
        expect(init.body.versione).toBe(1);

        const patched = await richiesta('PATCH', '/api/agent/v1/cure', {
            expectedVersion: 1,
            aggiungi: [{ op: 'riga.aggiungi', rowId: 'r_terza', nome: 'Terza', semi: ['movie:13'] }],
            aggiorna: [{ op: 'riga.aggiungi', rowId: 'r_prima', nome: 'Prima Aggiornata', semi: ['movie:603'] }],
            rimuovi: [{ op: 'riga.aggiungi', rowId: 'r_seconda' }],
            ordina: ['r_terza', 'r_prima']
        });
        expect(patched.status).toBe(200);
        expect(patched.body.versione).toBe(2);
        expect(patched.body.operazioni).toEqual([
            { op: 'riga.aggiungi', rowId: 'r_prima', nome: 'Prima Aggiornata', semi: ['movie:603'] },
            { op: 'riga.aggiungi', rowId: 'r_terza', nome: 'Terza', semi: ['movie:13'] },
            { op: 'riga.ordina', ids: ['r_terza', 'r_prima'] }
        ]);
    });

    test('due PATCH concorrenti con stessa expectedVersion: uno solo vince', async () => {
        await richiesta('PUT', '/api/agent/v1/cure', {
            operazioni: [{ op: 'riga.aggiungi', rowId: 'r_base', nome: 'Base', semi: ['movie:603'] }]
        });

        const [res1, res2] = await Promise.all([
            richiesta('PATCH', '/api/agent/v1/cure', {
                expectedVersion: 1,
                aggiungi: [{ op: 'riga.aggiungi', rowId: 'r_a', nome: 'Riga A', semi: ['movie:155'] }]
            }),
            richiesta('PATCH', '/api/agent/v1/cure', {
                expectedVersion: 1,
                aggiungi: [{ op: 'riga.aggiungi', rowId: 'r_b', nome: 'Riga B', semi: ['movie:13'] }]
            })
        ]);
        const stati = [res1.status, res2.status].sort();
        expect(stati).toEqual([200, 409]);
        const perdente = res1.status === 409 ? res1 : res2;
        expect(perdente.body.error.code).toBe('conflitto_versione');
        expect(perdente.body.error.versioneAttuale).toBe(2);
    });

    test('limite 60 operazioni: 60 passano, 61 rifiutate', async () => {
        const ops60 = [{ op: 'riga.aggiungi', rowId: 'r_lim', nome: 'Limite', semi: ['movie:603'] }];
        for (let i = 0; i < 59; i += 1) {
            ops60.push({ op: 'riga.rinomina', rowId: 'r_lim', nome: `N${i}` });
        }
        const ok = await richiesta('PUT', '/api/agent/v1/cure', { operazioni: ops60 });
        expect(ok.status).toBe(200);

        const no = await richiesta('PUT', '/api/agent/v1/cure', {
            operazioni: [...ops60, { op: 'riga.rinomina', rowId: 'r_lim', nome: 'Extra' }]
        });
        expect(no.status).toBe(400);
        expect(no.body.error.message).toContain('60');
    });

    test('riga.aggiungi + riga.unisci nella stessa richiesta passano sia in PUT sia in PATCH', async () => {
        const put = await richiesta('PUT', '/api/agent/v1/cure', {
            operazioni: [
                { op: 'riga.aggiungi', rowId: 'r_uno', nome: 'Uno', semi: ['movie:603'] },
                { op: 'riga.aggiungi', rowId: 'r_due', nome: 'Due', semi: ['movie:155'] },
                { op: 'riga.unisci', righe: ['r_uno', 'r_due'], nome: 'Unite' }
            ]
        });
        expect(put.status).toBe(200);
        expect(put.body.operazioni).toHaveLength(3);

        const patch = await richiesta('PATCH', '/api/agent/v1/cure', {
            expectedVersion: put.body.versione,
            aggiungi: [
                { op: 'riga.aggiungi', rowId: 'r_tre', nome: 'Tre', semi: ['movie:13'] },
                { op: 'riga.unisci', righe: ['r_uno', 'r_tre'], nome: 'Tre Unite' }
            ]
        });
        expect(patch.status).toBe(200);
        expect(patch.body.versione).toBe(2);
    });
});
