/**
 * tests/v5RigheEAnteprima.test.js
 *
 * Copre i ticket 01, 02, 04, 05 dell'handoff v5:
 * - Ticket 01: anteprima di riga spenta (`spenta: true`, `riga_spenta`, catalogo manuale spento, `anteprimabile`)
 * - Ticket 02: 12ª op `riga.nascondi` (solo motore + spenta, esclusa da /rows, /state, manifest, /compile, reversibile, idempotente)
 * - Ticket 04: `titoliDettagli` + `titoliTotale` in `/rows?dettagli=1` e `anime` nelle card dell'anteprima
 * - Ticket 05: `/rows` di riga spenta espone `titoli` e `semiChiavi`; `/istantanee` porta `stato` e `origine`
 */
const http = require('http');
const express = require('express');
const cookieParser = require('cookie-parser');
const jwt = require('jsonwebtoken');

const _jwtPrima = process.env.JWT_SECRET;
const _agentPrima = process.env.AGENT_API;
process.env.JWT_SECRET = _jwtPrima || 'segreto-test-v5-righe';
process.env.AGENT_API = 'on';

const mockCuraStore = new Map();
const mockIstantaneeStore = [];

function mockKeyCura(owner, profilo) {
    return `${owner}::${profilo}`;
}

function mockClone(v) {
    return v === undefined ? undefined : JSON.parse(JSON.stringify(v));
}

function mockQueryResult(val) {
    return {
        lean: async () => mockClone(val),
        sort: () => mockQueryResult(val)
    };
}

jest.mock('../src/models/UserConfig', () => ({
    resolveUserConfig: jest.fn(),
    saveUser: jest.fn()
}));

jest.mock('../src/models/AgentToken', () => ({
    findOne: jest.fn(),
    updateOne: jest.fn(async () => ({ modifiedCount: 1 }))
}));

jest.mock('../src/cura/models/Cura', () => ({
    findOne: jest.fn(({ owner, profilo }) => {
        const doc = mockCuraStore.get(mockKeyCura(owner, profilo)) || null;
        return mockQueryResult(doc);
    }),
    findOneAndUpdate: jest.fn((filter, update) => {
        const k = mockKeyCura(filter.owner, filter.profilo);
        const existing = mockCuraStore.get(k) || null;
        if (filter.versione !== undefined) {
            const currentV = Number(existing?.versione) || 0;
            if (currentV !== filter.versione) {
                return { lean: async () => null };
            }
        }
        const next = existing ? mockClone(existing) : {
            owner: filter.owner,
            profilo: filter.profilo,
            versione: 0,
            revisioneMigrazione: 0,
            operazioni: [],
            nascoste: [],
            storico: []
        };
        if (update.$set) Object.assign(next, mockClone(update.$set));
        if (update.$inc) {
            for (const [f, d] of Object.entries(update.$inc)) {
                next[f] = (Number(next[f]) || 0) + Number(d);
            }
        }
        if (update.$push?.storico?.$each) {
            next.storico = [...(next.storico || []), ...mockClone(update.$push.storico.$each)].slice(-50);
        }
        mockCuraStore.set(k, next);
        return { lean: async () => mockClone(next) };
    })
}));

jest.mock('../src/cura/models/Istantanea', () => ({
    findOne: jest.fn((filter) => {
        const match = mockIstantaneeStore.find(s => {
            if (filter.owner && s.owner !== filter.owner) return false;
            if (filter.profilo && s.profilo !== filter.profilo) return false;
            if (filter.viva !== undefined && Boolean(s.viva) !== Boolean(filter.viva)) return false;
            if (filter.id && s.id !== filter.id) return false;
            return true;
        }) || null;
        return mockQueryResult(match);
    }),
    find: jest.fn((filter) => {
        const matches = mockIstantaneeStore.filter(s => {
            if (filter.owner && s.owner !== filter.owner) return false;
            if (filter.profilo && s.profilo !== filter.profilo) return false;
            return true;
        });
        return mockQueryResult(matches);
    }),
    create: jest.fn(async (doc) => {
        const copy = mockClone(doc);
        mockIstantaneeStore.push(copy);
        return copy;
    }),
    updateMany: jest.fn(async (filter, update) => {
        for (const s of mockIstantaneeStore) {
            if (filter.owner && s.owner !== filter.owner) continue;
            if (filter.profilo && s.profilo !== filter.profilo) continue;
            if (filter.viva !== undefined && Boolean(s.viva) !== Boolean(filter.viva)) continue;
            if (filter.id?.$ne && s.id === filter.id.$ne) continue;
            if (update.$set) Object.assign(s, mockClone(update.$set));
        }
    }),
    updateOne: jest.fn(async (filter, update) => {
        const s = mockIstantaneeStore.find(x => (
            (!filter.owner || x.owner === filter.owner)
            && (!filter.profilo || x.profilo === filter.profilo)
            && (!filter.id || x.id === filter.id)
        ));
        if (s && update.$set) Object.assign(s, mockClone(update.$set));
    }),
    deleteMany: jest.fn(async () => ({ deletedCount: 0 }))
}));

jest.mock('../src/library', () => {
    const segnali = require('../src/library/signals');
    return {
        PRECEDENZA_SEGNALE: segnali.PRECEDENZA_SEGNALE,
        etichettaSorgente: segnali.etichettaSorgente,
        semiDi: jest.fn(async () => ({
            seeds: new Map(),
            tipi: new Map(),
            sorgenti: new Map(),
            ultimaVisione: new Map(),
            plays: new Map()
        })),
        leggiRegoleSemi: jest.fn(async () => ({ ignorati: [], overrides: [] })),
        cronologiaDi: jest.fn(async () => [])
    };
});

jest.mock('../src/profile', () => {
    const actual = jest.requireActual('../src/profile');
    return {
        ...actual,
        profiliDi: jest.fn(async () => [
            { id: 'p_main', name: 'Film e serie', tipo: 'generale', sliders: {}, settings: {} }
        ]),
        contestoDi: jest.fn(async ({ userId, profileId } = {}) => ({
            userId: userId || 'utente-v5',
            profileId: profileId || 'p_main',
            addonUuid: 'uuid-v5',
            tipo: 'generale',
            kidsMode: false,
            sliders: {},
            leve: { isolaSemi: false }
        })),
        risolviProfiloAttivo: jest.fn(() => 'p_main'),
        vistaProfilo: jest.fn(p => p)
    };
});

jest.mock('../src/profile/door', () => ({
    ...jest.requireActual('../src/profile/door'),
    opzioniGrafo: jest.fn(() => ({}))
}));

jest.mock('../src/clients/graphClient', () => ({
    scaffali: jest.fn(),
    getGraphHealthVersionsCached: jest.fn(() => ({ artefatto: 'a-v5', ricetta: 'r-v5' }))
}));

jest.mock('../src/indice', () => ({
    identita: jest.fn(() => ({ v: 'v5-test' })),
    buildPresetFromFilters: (...args) => jest.requireActual('../src/indice/duckDbProvider').buildPresetFromFilters(...args),
    getById: jest.fn(async (id, type) => {
        const n = Number(id);
        if (n === 12477 && type === 'movie') {
            return {
                id: 12477,
                title: 'La tomba delle lucciole',
                genres: JSON.stringify(['Animation', 'Drama']),
                release_date: '1988-04-16',
                vote_average: 8.5,
                original_language: 'ja'
            };
        }
        if (n === 603 && type === 'movie') {
            return {
                id: 603,
                title: 'Matrix',
                genres: JSON.stringify(['Action', 'Science Fiction']),
                release_date: '1999-03-31',
                vote_average: 8.7,
                original_language: 'en'
            };
        }
        if (n === 46298 && type === 'tv') {
            return {
                id: 46298,
                name: 'Hunter x Hunter',
                genres: JSON.stringify(['Animation', 'Action']),
                first_air_date: '2011-10-02',
                vote_average: 9.0,
                original_language: 'ja'
            };
        }
        if (n === 1399 && type === 'tv') {
            return {
                id: 1399,
                name: 'Game of Thrones',
                genres: JSON.stringify(['Drama', 'Fantasy']),
                first_air_date: '2011-04-17',
                vote_average: 8.4,
                original_language: 'en'
            };
        }
        return null;
    })
}));

const UserConfig = require('../src/models/UserConfig');
const graphClient = require('../src/clients/graphClient');
const indice = require('../src/indice');
const { svuotaCacheMetaSemi } = require('../src/cura/letture');
const { OPERAZIONI_AMMESSE } = require('../src/cura/operazioni');
const { righeServibili } = require('../src/pool/istantanea');
const { formatPreviewResponse } = require('../src/catalog/previewContract');
const configurazioneRouter = require('../src/api/configurazione');
const agentRouter = require('../src/api/agent');

let server;
let port;
let cookie;

function request(method, path, body = null) {
    return new Promise((resolve, reject) => {
        const payload = body ? JSON.stringify(body) : null;
        const req = http.request({
            host: '127.0.0.1',
            port,
            path,
            method,
            headers: {
                ...(payload ? { 'Content-Type': 'application/json', 'Content-Length': Buffer.byteLength(payload) } : {}),
                Cookie: cookie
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

function seedBase({ customCatalogs = [], extraRighe = [] } = {}) {
    mockCuraStore.clear();
    mockIstantaneeStore.length = 0;
    svuotaCacheMetaSemi();
    jest.clearAllMocks();

    mockIstantaneeStore.push({
        owner: 'utente-v5',
        profilo: 'p_main',
        id: 'ist_viva',
        creataIl: new Date('2026-12-25T10:00:00.000Z'),
        durataMs: 120,
        esito: 'ok',
        errore: null,
        versioni: { artefatto: 'a-v5', ricetta: 'r-v5' },
        viva: true,
        righe: [
            {
                rowId: 'yaca_5ce9573d88_series',
                catalog_id: 'yaca_5ce9573d88_series',
                nome: 'Anime shōnen',
                ordine: 1,
                origine: 'motore',
                stato: 'spenta',
                medium: 'series',
                semi: [46298],
                semiChiavi: ['tv:46298'],
                titoli: [
                    { key: 'tv:46298', tmdbId: 46298, medium: 'series', punteggio: 0.95 },
                    { key: 'tv:1399', tmdbId: 1399, medium: 'series', punteggio: 0.85 }
                ]
            },
            {
                rowId: 'yaca_603_movie',
                catalog_id: 'yaca_603_movie',
                nome: 'Fantascienza',
                ordine: 2,
                origine: 'motore',
                stato: 'accesa',
                medium: 'movie',
                semi: [603],
                semiChiavi: ['movie:603'],
                titoli: [
                    { key: 'movie:603', tmdbId: 603, medium: 'movie', punteggio: 0.91 },
                    { key: 'movie:12477', tmdbId: 12477, medium: 'movie', punteggio: 0.82 }
                ]
            },
            {
                rowId: 'r_agente_1',
                catalog_id: 'yaca_r_agente_1_movie',
                nome: 'Scelta agente',
                ordine: 3,
                origine: 'agente',
                stato: 'accesa',
                medium: 'movie',
                semi: [603],
                semiChiavi: ['movie:603'],
                titoli: [
                    { key: 'movie:603', tmdbId: 603, medium: 'movie', punteggio: 0.88 }
                ]
            },
            ...extraRighe
        ]
    });

    UserConfig.resolveUserConfig.mockResolvedValue({
        userId: 'utente-v5',
        activeProfileId: 'p_main',
        apiKeys: { tmdb: 'tmdb-test' },
        profiles: [{ id: 'p_main', name: 'Film e serie', tipo: 'generale', settings: {} }],
        customCatalogs,
        shelves: []
    });
}

beforeAll(async () => {
    const app = express();
    app.use(express.json());
    app.use(cookieParser());
    app.use('/api/configurazione', configurazioneRouter);
    app.use('/api/agent/v1', agentRouter);

    server = http.createServer(app);
    await new Promise(r => server.listen(0, '127.0.0.1', r));
    port = server.address().port;

    const token = jwt.sign({ userId: 'utente-v5' }, process.env.JWT_SECRET);
    cookie = `yaca_session=${token}`;
});

afterAll(async () => {
    if (server) await new Promise(r => server.close(r));
    if (_jwtPrima === undefined) delete process.env.JWT_SECRET;
    else process.env.JWT_SECRET = _jwtPrima;
    if (_agentPrima === undefined) delete process.env.AGENT_API;
    else process.env.AGENT_API = _agentPrima;
});

describe('Ticket 01 — Anteprima di riga spenta e campo anteprimabile', () => {
    test('anteprima di riga motore spenta con id restituisce 200, spenta: true e card con anime', async () => {
        seedBase();
        const res = await request('POST', '/api/configurazione/anteprima', {
            id: 'yaca_5ce9573d88_series',
            type: 'series',
            profileId: 'p_main'
        });

        expect(res.status).toBe(200);
        expect(res.body.spenta).toBe(true);
        expect(res.body.cards).toHaveLength(2);
        expect(res.body.cards[0].titolo).toBe('Hunter x Hunter');
        expect(res.body.cards[0].anime).toBe(true);
        expect(res.body.cards[1].titolo).toBe('Game of Thrones');
        expect(res.body.cards[1].anime).toBe(false);
    });

    test('anteprima di riga spenta accetta anche rowId', async () => {
        seedBase();
        const res = await request('POST', '/api/configurazione/anteprima', {
            rowId: 'yaca_5ce9573d88_series',
            type: 'series',
            profileId: 'p_main'
        });

        expect(res.status).toBe(200);
        expect(res.body.spenta).toBe(true);
        expect(res.body.cards).toHaveLength(2);
    });

    test('riga spenta senza titoli salvati restituisce errore strutturato riga_spenta (non non_trovato)', async () => {
        seedBase({
            extraRighe: [{
                rowId: 'yaca_vuota_movie',
                catalog_id: 'yaca_vuota_movie',
                nome: 'Riga vuota',
                ordine: 4,
                origine: 'motore',
                stato: 'spenta',
                medium: 'movie',
                semi: [603],
                semiChiavi: ['movie:603'],
                titoli: []
            }]
        });

        const res = await request('POST', '/api/configurazione/anteprima', {
            id: 'yaca_vuota_movie',
            type: 'movie',
            profileId: 'p_main'
        });

        expect(res.status).toBe(409);
        expect(res.body.error.code).toBe('riga_spenta');
    });

    test('tipo incoerente su riga spenta restituisce 400 richiesta_non_valida', async () => {
        seedBase();
        const res = await request('POST', '/api/configurazione/anteprima', {
            id: 'yaca_5ce9573d88_series',
            type: 'movie',
            profileId: 'p_main'
        });

        expect(res.status).toBe(400);
        expect(res.body.error.code).toBe('richiesta_non_valida');
    });

    test('anteprima di catalogo manuale disattivato restituisce spenta: true o errore riga_spenta', async () => {
        seedBase({
            customCatalogs: [
                {
                    id: 'manuale_spento_1',
                    name: 'Lista spenta',
                    type: 'movie',
                    source: 'manuale',
                    enabled: false,
                    titoli: ['movie:603']
                },
                {
                    id: 'manuale_spento_vuoto',
                    name: 'Lista vuota',
                    type: 'movie',
                    source: 'manuale',
                    enabled: false,
                    titoli: []
                }
            ]
        });

        const ok = await request('POST', '/api/configurazione/anteprima', {
            id: 'manuale_spento_1',
            type: 'movie',
            profileId: 'p_main'
        });
        expect(ok.status).toBe(200);
        expect(ok.body.spenta).toBe(true);
        expect(ok.body.cards).toHaveLength(1);
        expect(ok.body.cards[0].titolo).toBe('Matrix');
        expect(ok.body.cards[0].anime).toBe(false);

        const vuota = await request('POST', '/api/configurazione/anteprima', {
            id: 'manuale_spento_vuoto',
            type: 'movie',
            profileId: 'p_main'
        });
        expect(vuota.status).toBe(409);
        expect(vuota.body.error.code).toBe('riga_spenta');
    });

    test('GET /rows espone anteprimabile true per righe con titoli e false per riga spenta senza titoli', async () => {
        seedBase({
            extraRighe: [{
                rowId: 'yaca_vuota_movie',
                catalog_id: 'yaca_vuota_movie',
                nome: 'Riga vuota',
                ordine: 4,
                origine: 'motore',
                stato: 'spenta',
                medium: 'movie',
                semi: [603],
                semiChiavi: ['movie:603'],
                titoli: []
            }]
        });

        const res = await request('GET', '/api/agent/v1/rows?profileId=p_main');
        expect(res.status).toBe(200);
        const byId = new Map(res.body.righe.map(r => [r.rowId, r]));
        expect(byId.get('yaca_603_movie').anteprimabile).toBe(true);
        expect(byId.get('yaca_5ce9573d88_series').anteprimabile).toBe(true);
        expect(byId.get('yaca_vuota_movie').anteprimabile).toBe(false);
    });
});

describe('Ticket 02 — riga.nascondi (12ª op della cura)', () => {
    test('OPERAZIONI_AMMESSE contiene esattamente 12 operazioni inclusa riga.nascondi', () => {
        expect(OPERAZIONI_AMMESSE).toHaveLength(12);
        expect(OPERAZIONI_AMMESSE).toContain('riga.nascondi');
    });

    test('rifiuta riga.nascondi su riga motore accesa (400) e su riga agente (400)', async () => {
        seedBase();
        const suAccesa = await request('PUT', '/api/agent/v1/cure', {
            profileId: 'p_main',
            operazioni: [{ op: 'riga.nascondi', rowId: 'yaca_603_movie' }]
        });
        expect(suAccesa.status).toBe(400);
        expect(suAccesa.body.error.message).toMatch(/riga\.stato/i);

        const suAgente = await request('PUT', '/api/agent/v1/cure', {
            profileId: 'p_main',
            operazioni: [{ op: 'riga.nascondi', rowId: 'r_agente_1' }]
        });
        expect(suAgente.status).toBe(400);
    });

    test('idempotenza: nascondere due volte la stessa riga spenta non è errore', async () => {
        seedBase();
        const put = await request('PUT', '/api/agent/v1/cure', {
            profileId: 'p_main',
            operazioni: [
                { op: 'riga.nascondi', rowId: 'yaca_5ce9573d88_series' },
                { op: 'riga.nascondi', rowId: 'yaca_5ce9573d88_series', nascosto: true }
            ]
        });
        expect(put.status).toBe(200);
        expect(mockCuraStore.get('utente-v5::p_main').nascoste).toEqual(['yaca_5ce9573d88_series']);
    });

    test('spegni -> nascondi -> esclusa da /rows, /state, /compile e manifest; reversibile con nascosto:false, rimozione op e cura.svuota', async () => {
        seedBase();
        const put = await request('PUT', '/api/agent/v1/cure', {
            profileId: 'p_main',
            operazioni: [
                { op: 'riga.nascondi', rowId: 'yaca_5ce9573d88_series' }
            ]
        });
        expect(put.status).toBe(200);

        const curaDoc = mockCuraStore.get('utente-v5::p_main');
        expect(curaDoc.nascoste).toEqual(['yaca_5ce9573d88_series']);

        const rows = await request('GET', '/api/agent/v1/rows?profileId=p_main');
        expect(rows.status).toBe(200);
        expect(rows.body.righe.map(r => r.rowId)).not.toContain('yaca_5ce9573d88_series');

        const state = await request('GET', '/api/agent/v1/state?profileId=p_main');
        expect(state.status).toBe(200);
        expect(state.body.righe.map(r => r.rowId)).not.toContain('yaca_5ce9573d88_series');

        // POST /compile: il motore restituisce di nuovo lo stesso rowId, ma resta nascosta
        graphClient.scaffali.mockResolvedValue({
            versioni: { artefatto: 'a-v5', ricetta: 'r-v5' },
            scaffali: [
                {
                    catalog_id: 'yaca_5ce9573d88_series',
                    nome: 'Anime shōnen',
                    medium: 'series',
                    semi_membri: [{ tmdbId: 46298, medium: 'series' }],
                    titoli: [{ key: 'tv:46298', tmdbId: 46298, medium: 'series', punteggio: 0.95 }]
                },
                {
                    catalog_id: 'yaca_603_movie',
                    nome: 'Fantascienza',
                    medium: 'movie',
                    semi_membri: [{ tmdbId: 603, medium: 'movie' }],
                    titoli: [{ key: 'movie:603', tmdbId: 603, medium: 'movie', punteggio: 0.91 }]
                }
            ]
        });

        const compile = await request('POST', '/api/agent/v1/compile', { profileId: 'p_main' });
        expect(compile.status).toBe(200);
        expect(compile.body.righe.map(r => r.rowId)).not.toContain('yaca_5ce9573d88_series');
        expect(compile.body.righeMotore.nascoste.map(r => r.rowId)).toContain('yaca_5ce9573d88_series');
        expect(compile.body.righeMotore.aggiunte.map(r => r.rowId)).not.toContain('yaca_5ce9573d88_series');

        const nuovaViva = mockIstantaneeStore.find(s => s.viva);
        expect(righeServibili(nuovaViva).map(r => r.rowId)).not.toContain('yaca_5ce9573d88_series');

        // Reversibilità con nascosto: false
        const unhide = await request('PATCH', '/api/agent/v1/cure', {
            profileId: 'p_main',
            expectedVersion: put.body.versione,
            aggiorna: [{ op: 'riga.nascondi', rowId: 'yaca_5ce9573d88_series', nascosto: false }]
        });
        expect(unhide.status).toBe(200);
        const rowsDopoUnhide = await request('GET', '/api/agent/v1/rows?profileId=p_main');
        expect(rowsDopoUnhide.body.righe.map(r => r.rowId)).toContain('yaca_5ce9573d88_series');

        // Re-nascondi poi rimuovi con PATCH rimuovi
        await request('PATCH', '/api/agent/v1/cure', {
            profileId: 'p_main',
            expectedVersion: unhide.body.versione,
            aggiorna: [{ op: 'riga.nascondi', rowId: 'yaca_5ce9573d88_series', nascosto: true }]
        });
        expect((await request('GET', '/api/agent/v1/rows?profileId=p_main')).body.righe.map(r => r.rowId))
            .not.toContain('yaca_5ce9573d88_series');

        await request('PATCH', '/api/agent/v1/cure', {
            profileId: 'p_main',
            rimuovi: [{ op: 'riga.nascondi', rowId: 'yaca_5ce9573d88_series' }]
        });
        expect((await request('GET', '/api/agent/v1/rows?profileId=p_main')).body.righe.map(r => r.rowId))
            .toContain('yaca_5ce9573d88_series');

        // cura.svuota riporta all'automatico
        await request('PUT', '/api/agent/v1/cure', {
            profileId: 'p_main',
            operazioni: [{ op: 'cura.svuota' }]
        });
        expect(mockCuraStore.get('utente-v5::p_main').nascoste).toEqual([]);
        expect((await request('GET', '/api/agent/v1/rows?profileId=p_main')).body.righe.map(r => r.rowId))
            .toContain('yaca_5ce9573d88_series');
    });

    test('garanzia v4: riga motore spenta (non nascosta) resta spenta dopo POST /compile', async () => {
        seedBase();
        await request('PUT', '/api/agent/v1/cure', {
            profileId: 'p_main',
            operazioni: [{ op: 'riga.stato', rowId: 'yaca_5ce9573d88_series', acceso: false }]
        });
        graphClient.scaffali.mockResolvedValue({
            versioni: { artefatto: 'a-v5', ricetta: 'r-v5' },
            scaffali: [{
                catalog_id: 'yaca_5ce9573d88_series',
                nome: 'Anime shōnen',
                medium: 'series',
                semi_membri: [{ tmdbId: 46298, medium: 'series' }],
                titoli: [{ key: 'tv:46298', tmdbId: 46298, medium: 'series', punteggio: 0.95 }]
            }]
        });

        const compile = await request('POST', '/api/agent/v1/compile', { profileId: 'p_main' });
        expect(compile.status).toBe(200);
        const riga = compile.body.righe.find(r => r.rowId === 'yaca_5ce9573d88_series');
        expect(riga).toBeDefined();
        expect(riga.stato).toBe('spenta');
    });
});

describe('Ticket 04 — titoliDettagli in /rows?dettagli=1 e anime nel contratto anteprima', () => {
    test('senza dettagli=1 non espone semiDettagli/titoliDettagli/titoliTotale', async () => {
        seedBase();
        const res = await request('GET', '/api/agent/v1/rows?profileId=p_main');
        expect(res.status).toBe(200);
        expect(res.body.righe[0].semiDettagli).toBeUndefined();
        expect(res.body.righe[0].titoliDettagli).toBeUndefined();
        expect(res.body.righe[0].titoliTotale).toBeUndefined();
    });

    test('con dettagli=1 arricchisce titoliDettagli con cache condivisa e gestisce titoli senza chiave valida', async () => {
        seedBase({
            extraRighe: [{
                rowId: 'yaca_mista_movie',
                catalog_id: 'yaca_mista_movie',
                nome: 'Mista',
                ordine: 4,
                origine: 'motore',
                stato: 'accesa',
                medium: 'movie',
                semi: [603],
                semiChiavi: ['movie:603'],
                titoli: [
                    { key: 'movie:603', tmdbId: 603, medium: 'movie' },
                    { titolo: 'Titolo senza id' }
                ]
            }]
        });

        const res = await request('GET', '/api/agent/v1/rows?profileId=p_main&dettagli=1');
        expect(res.status).toBe(200);

        const byId = new Map(res.body.righe.map(r => [r.rowId, r]));
        const rigaAnime = byId.get('yaca_5ce9573d88_series');
        expect(rigaAnime.titoliTotale).toBe(2);
        expect(rigaAnime.titoliDettagli).toEqual([
            {
                chiave: 'tv:46298',
                tmdbId: 46298,
                medium: 'series',
                titolo: 'Hunter x Hunter',
                anno: 2011,
                generi: ['Animation', 'Action'],
                voto: 9,
                anime: true
            },
            {
                chiave: 'tv:1399',
                tmdbId: 1399,
                medium: 'series',
                titolo: 'Game of Thrones',
                anno: 2011,
                generi: ['Drama', 'Fantasy'],
                voto: 8.4,
                anime: false
            }
        ]);

        const rigaMista = byId.get('yaca_mista_movie');
        expect(rigaMista.titoliTotale).toBe(2);
        expect(rigaMista.titoliDettagli[1]).toEqual({
            chiave: null,
            tmdbId: null,
            medium: null,
            titolo: 'Titolo senza id',
            anno: null,
            generi: [],
            voto: null,
            anime: false
        });

        // movie:603 appare in più righe ma viene letto una volta sola dall'indice
        const chiamate603 = indice.getById.mock.calls.filter(([id, tipo]) => Number(id) === 603 && tipo === 'movie');
        expect(chiamate603).toHaveLength(1);
    });

    test('formatPreviewResponse include anime su ogni card e spenta solo se true', () => {
        const normale = formatPreviewResponse({
            name: 'Test',
            type: 'movie',
            cards: [{ id: 'movie:603', titolo: 'Matrix', anime: false }]
        });
        expect(normale.spenta).toBeUndefined();
        expect(normale.cards[0].anime).toBe(false);

        const spenta = formatPreviewResponse({
            name: 'Test',
            type: 'series',
            spenta: true,
            cards: [{ id: 'tv:46298', titolo: 'Hunter x Hunter', is_anime: true }]
        });
        expect(spenta.spenta).toBe(true);
        expect(spenta.cards[0].anime).toBe(true);
    });
});

describe('Ticket 05 — Minori: /rows spenta con titoli e /istantanee con stato/origine', () => {
    test('/rows di una riga spenta espone comunque titoli e semiChiavi', async () => {
        seedBase();
        const res = await request('GET', '/api/agent/v1/rows?profileId=p_main');
        expect(res.status).toBe(200);
        const spenta = res.body.righe.find(r => r.rowId === 'yaca_5ce9573d88_series');
        expect(spenta.stato).toBe('spenta');
        expect(spenta.semiChiavi).toEqual(['tv:46298']);
        expect(spenta.titoli).toHaveLength(2);
    });

    test('/istantanee espone stato e origine per ogni riga (con fallback se mancanti)', async () => {
        seedBase();
        mockIstantaneeStore.push({
            owner: 'utente-v5',
            profilo: 'p_main',
            id: 'ist_vecchia',
            creataIl: new Date('2026-12-24T10:00:00.000Z'),
            durataMs: 90,
            esito: 'ok',
            viva: false,
            righe: [{
                rowId: 'yaca_old_movie',
                nome: 'Vecchia',
                ordine: 1,
                medium: 'movie',
                semi: [603],
                titoli: [{ key: 'movie:603', tmdbId: 603, medium: 'movie' }]
            }]
        });

        const res = await request('GET', '/api/agent/v1/istantanee?profileId=p_main');
        expect(res.status).toBe(200);
        const viva = res.body.istantanee.find(i => i.id === 'ist_viva');
        const spenta = viva.righe.find(r => r.rowId === 'yaca_5ce9573d88_series');
        expect(spenta.stato).toBe('spenta');
        expect(spenta.origine).toBe('motore');

        const vecchia = res.body.istantanee.find(i => i.id === 'ist_vecchia');
        expect(vecchia.righe[0].stato).toBe('accesa');
        expect(vecchia.righe[0].origine).toBe('motore');
    });
});
