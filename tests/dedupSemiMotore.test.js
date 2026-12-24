/**
 * Ticket 03 & Ticket 04 (handoff-v3) — Dedup tra righe + metriche per riga nella compilazione
 * e operazione `riga.semiMotore` sulle righe del motore.
 *
 * Cosa misura questo file:
 * - Ticket 03:
 *   - senza `opzioni.dedupRighe`, la compilazione mantiene i duplicati (`duplicatiRimossi: 0`)
 *     e restituisce `metriche` coerenti su ogni riga;
 *   - con `opzioni: { dedupRighe: true }`, un titolo presente in due righe compare solo nella
 *     riga più prioritaria (`ordine` dichiarato), senza buchi; una riga svuotata viene omessa
 *     e `ordine` è rinumerato 1..k;
 *   - `GET /istantanee` espone `duplicatiRimossi` e `metriche` per riga, con ripiego dichiarato
 *     per le istantanee vecchie prive di `metriche` (`giaVisti: 0`);
 *   - `opzioni` malformate o sconosciute su `POST /compile` → `400 richiesta_non_valida`.
 * - Ticket 04:
 *   - `riga.semiMotore` modifica i semi di una riga del motore usando SOLO chiavi tipizzate;
 *   - rifiuta con `400` numeri nudi, semi inesistenti, duplicati, già presenti/assenti,
 *     righe che resterebbero senza semi, oltre i 20 semi, e righe dell'agente;
 *   - `riga.semi` su una riga del motore resta `400`;
 *   - `GET /cure` restituisce `riga.semiMotore` nella forma inviata;
 *   - alla compilazione la riga resta `origine: 'motore'` con `rowId` e `catalog_id` stabili
 *     (riconosciuto da `isHeroCatalogId`), e una seconda compilazione è idempotente.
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

jest.mock('../src/api/auth/index', () => ({ getJwtSecret: () => 'segreto-test-t0304' }));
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
                const prossimo = {
                    ...store[idx],
                    ...(update.$set || {}),
                    versione: (Number(store[idx].versione) || 0) + Number(update.$inc?.versione || 0)
                };
                store[idx] = prossimo;
                return { lean: async () => clone(prossimo) };
            }
            if (options.upsert) {
                const inserito = {
                    ...filter,
                    ...(update.$set || {}),
                    versione: Number(filter.versione ?? 0) + Number(update.$inc?.versione || 0)
                };
                store.push(inserito);
                return { lean: async () => clone(inserito) };
            }
            return { lean: async () => null };
        }
    };
});

jest.mock('../src/cura/models/Istantanea', () => {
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
const Istantanea = require('../src/cura/models/Istantanea');
const AgentToken = require('../src/models/AgentToken');
const agenteRouter = require('../src/api/agent');
const { isHeroCatalogId } = require('../src/catalog/registry');
const { applicaDedupEMetriche } = require('../src/cura/istantanea');

const sha256 = (v) => crypto.createHash('sha256').update(v).digest('hex');
const TOKEN_A = 'token-t0304-a';
const ROW_ANIME_1 = 'yaca_aaaa111111_series';
const ROW_ANIME_2 = 'yaca_bbbb222222_series';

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

function rispostaMotoreConSovrapposizione() {
    return {
        versioni: { artefatto: 'art-1', ricetta: 'ric-1' },
        scaffali: [
            {
                catalog_id: ROW_ANIME_1,
                nome: 'Anime Thriller',
                nome_fonte: 'tema',
                medium: 'series',
                semi_membri: [
                    { tmdbId: 1399, medium: 'series' },
                    { tmdbId: 1396, medium: 'series' }
                ],
                titoli: [
                    { key: 'tv:1399', tmdbId: 1399, medium: 'series', punteggio: 0.9 }, // già visto dal profilo
                    { key: 'tv:2001', tmdbId: 2001, medium: 'series', punteggio: 0.7 },
                    { key: 'tv:2002', tmdbId: 2002, medium: 'series', punteggio: 0.5 }
                ]
            },
            {
                catalog_id: ROW_ANIME_2,
                nome: 'Anime Psicologici',
                nome_fonte: 'tema',
                medium: 'series',
                semi_membri: [
                    { tmdbId: 1420, medium: 'series' }
                ],
                titoli: [
                    { key: 'tv:2001', tmdbId: 2001, medium: 'series', punteggio: 0.85 }, // dup con riga 1
                    { key: 'tv:2002', tmdbId: 2002, medium: 'series', punteggio: 0.6 },  // dup con riga 1
                    { key: 'tv:2003', tmdbId: 2003, medium: 'series', punteggio: 0.4 }
                ]
            }
        ]
    };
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
    Istantanea.__reset();

    const tokens = new Map([
        [sha256(TOKEN_A), { tokenHash: sha256(TOKEN_A), userId: 'utente-a', revokedAt: null, lastUsedAt: new Date() }]
    ]);
    AgentToken.findOne.mockImplementation((filtro) => ({
        lean: jest.fn().mockResolvedValue(tokens.get(filtro.tokenHash) || null)
    }));

    indice.getById.mockImplementation(async (id, type) => {
        const n = Number(id);
        if (!Number.isFinite(n) || n <= 0 || n === 999999) return null;
        if (type === 'tv') return { id: n, name: `Serie ${n}` };
        return { id: n, title: `Film ${n}` };
    });

    library.semiDi.mockImplementation(async ({ medium }) => {
        if (medium === 'series') {
            return {
                seeds: new Map([['1399', 4], ['1396', 3], ['1420', 2]]),
                tipi: new Map([['1399', 'loved'], ['1396', 'liked'], ['1420', 'watched']]),
                sorgenti: new Map([['1399', 'stremio'], ['1396', 'stremio'], ['1420', 'agent']])
            };
        }
        return { seeds: new Map(), tipi: new Map(), sorgenti: new Map() };
    });
    library.cronologiaDi.mockResolvedValue([]);
    graphClient.scaffali.mockImplementation(async () => rispostaMotoreConSovrapposizione());
});

describe('Ticket 03 — dedup tra righe e metriche per riga', () => {
    test('applicaDedupEMetriche: rimuove duplicati, elimina righe svuotate e calcola punteggi null se assenti', () => {
        const righe = [
            {
                rowId: 'r1',
                ordine: 1,
                medium: 'series',
                titoli: [
                    { key: 'tv:1', tmdbId: 1, medium: 'series', punteggio: 0.9 },
                    { key: 'tv:2', tmdbId: 2, medium: 'series', punteggio: 0.4 }
                ]
            },
            {
                rowId: 'r2',
                ordine: 2,
                medium: 'series',
                // Interamente duplicata della riga 1: con dedupRighe va omessa senza lasciare buchi.
                titoli: [
                    { key: 'tv:1', tmdbId: 1, medium: 'series', punteggio: 0.8 },
                    { key: 'tv:2', tmdbId: 2, medium: 'series', punteggio: 0.3 }
                ]
            },
            {
                rowId: 'r3',
                ordine: 3,
                medium: 'series',
                titoli: [
                    { key: 'tv:2', tmdbId: 2, medium: 'series' },
                    { key: 'tv:3', tmdbId: 3, medium: 'series' }
                ]
            }
        ];

        const esito = applicaDedupEMetriche(righe, {
            dedupRighe: true,
            chiaviVisteProfilo: new Set(['tv:1'])
        });
        expect(esito.duplicatiRimossi).toBe(3);
        expect(esito.righe.map(r => r.rowId)).toEqual(['r1', 'r3']);
        expect(esito.righe.map(r => r.ordine)).toEqual([1, 2]);
        expect(esito.righe[0].metriche).toEqual({
            titoli: 2,
            giaVisti: 1,
            duplicatiConRighePrecedenti: 0,
            punteggioMin: 0.4,
            punteggioMax: 0.9
        });
        expect(esito.righe[1].titoli.map(t => t.key)).toEqual(['tv:3']);
        expect(esito.righe[1].metriche).toEqual({
            titoli: 1,
            giaVisti: 0,
            duplicatiConRighePrecedenti: 1,
            punteggioMin: null,
            punteggioMax: null
        });
    });

    test('POST /compile senza opzioni mantiene i duplicati e riporta metriche + duplicatiRimossi: 0', async () => {
        const res = await richiesta('POST', '/api/agent/v1/compile', {});
        expect(res.status).toBe(200);
        expect(res.body.duplicatiRimossi).toBe(0);
        expect(res.body.righe[0].titoli.map(t => t.key)).toEqual(['tv:1399', 'tv:2001', 'tv:2002']);
        expect(res.body.righe[1].titoli.map(t => t.key)).toEqual(['tv:2001', 'tv:2002', 'tv:2003']);
        expect(res.body.righe[0].metriche).toEqual({
            titoli: 3,
            giaVisti: 1,
            duplicatiConRighePrecedenti: 0,
            punteggioMin: 0.5,
            punteggioMax: 0.9
        });
        expect(res.body.righe[1].metriche).toEqual({
            titoli: 3,
            giaVisti: 0,
            duplicatiConRighePrecedenti: 2,
            punteggioMin: 0.4,
            punteggioMax: 0.85
        });
    });

    test('POST /compile con opzioni.dedupRighe: true rimuove i duplicati e persiste metriche in GET /istantanee e /attiva', async () => {
        const comp = await richiesta('POST', '/api/agent/v1/compile', { opzioni: { dedupRighe: true } });
        expect(comp.status).toBe(200);
        expect(comp.body.duplicatiRimossi).toBe(2);
        expect(comp.body.righe[0].titoli.map(t => t.key)).toEqual(['tv:1399', 'tv:2001', 'tv:2002']);
        expect(comp.body.righe[1].titoli.map(t => t.key)).toEqual(['tv:2003']);
        expect(comp.body.righe[1].metriche).toEqual({
            titoli: 1,
            giaVisti: 0,
            duplicatiConRighePrecedenti: 2,
            punteggioMin: 0.4,
            punteggioMax: 0.4
        });

        const elenco = await richiesta('GET', '/api/agent/v1/istantanee');
        expect(elenco.status).toBe(200);
        expect(elenco.body.istantanee[0].duplicatiRimossi).toBe(2);
        expect(elenco.body.istantanee[0].righe[1].metriche).toEqual({
            titoli: 1,
            giaVisti: 0,
            duplicatiConRighePrecedenti: 2,
            punteggioMin: 0.4,
            punteggioMax: 0.4
        });

        const attiva = await richiesta('POST', `/api/agent/v1/istantanee/${comp.body.id}/attiva`, {});
        expect(attiva.status).toBe(200);
        expect(attiva.body.duplicatiRimossi).toBe(2);
        expect(attiva.body.righe[1].metriche.titoli).toBe(1);
    });

    test('GET /istantanee calcola un ripiego dichiarato per istantanee vecchie senza metriche', async () => {
        await Istantanea.create({
            owner: 'utente-a',
            profilo: 'p_a',
            id: 'ist_vecchia',
            creataIl: new Date('2026-12-01T00:00:00.000Z'),
            durataMs: 120,
            esito: 'ok',
            viva: true,
            versioni: { artefatto: 'art-0', ricetta: 'ric-0' },
            righe: [
                {
                    rowId: ROW_ANIME_1,
                    ordine: 1,
                    origine: 'motore',
                    stato: 'accesa',
                    medium: 'series',
                    semi: [1399],
                    titoli: [{ key: 'tv:500', tmdbId: 500, medium: 'series', punteggio: 0.8 }]
                },
                {
                    rowId: ROW_ANIME_2,
                    ordine: 2,
                    origine: 'motore',
                    stato: 'accesa',
                    medium: 'series',
                    semi: [1420],
                    titoli: [
                        { key: 'tv:500', tmdbId: 500, medium: 'series', punteggio: 0.7 },
                        { key: 'tv:501', tmdbId: 501, medium: 'series', punteggio: 0.3 }
                    ]
                }
            ]
        });

        const elenco = await richiesta('GET', '/api/agent/v1/istantanee');
        expect(elenco.status).toBe(200);
        const vecchia = elenco.body.istantanee[0];
        expect(vecchia.duplicatiRimossi).toBe(0);
        expect(vecchia.righe[0].metriche).toEqual({
            titoli: 1,
            giaVisti: 0,
            duplicatiConRighePrecedenti: 0,
            punteggioMin: 0.8,
            punteggioMax: 0.8
        });
        expect(vecchia.righe[1].metriche).toEqual({
            titoli: 2,
            giaVisti: 0,
            duplicatiConRighePrecedenti: 1,
            punteggioMin: 0.3,
            punteggioMax: 0.7
        });
    });

    test('POST /compile rifiuta opzioni non valide con 400 richiesta_non_valida', async () => {
        for (const opzioni of ['si', { dedupRighe: 'true' }, { dedup_righe: true }]) {
            const res = await richiesta('POST', '/api/agent/v1/compile', { opzioni });
            expect(res.status).toBe(400);
            expect(res.body.error.code).toBe('richiesta_non_valida');
        }
    });
});

describe('Ticket 04 — operazione riga.semiMotore sulle righe del motore', () => {
    async function preparaViva() {
        const comp = await richiesta('POST', '/api/agent/v1/compile', {});
        expect(comp.status).toBe(200);
        return comp.body;
    }

    test('aggiungi/togli su riga motore: GET /cure preserva la forma, compile mantiene origine motore, rowId e catalog_id stabili ed è idempotente', async () => {
        await preparaViva();
        const op = {
            op: 'riga.semiMotore',
            rowId: ROW_ANIME_1,
            aggiungi: ['tv:3000'],
            togli: ['tv:1396']
        };
        const chiamateMotorePrima = graphClient.scaffali.mock.calls.length;
        const put = await richiesta('PUT', '/api/agent/v1/cure', { operazioni: [op] });
        expect(put.status).toBe(200);
        // PUT /cure valida senza chiamare il motore.
        expect(graphClient.scaffali).toHaveBeenCalledTimes(chiamateMotorePrima);

        const getCura = await richiesta('GET', '/api/agent/v1/cure');
        expect(getCura.status).toBe(200);
        expect(getCura.body.operazioni).toEqual([op]);

        graphClient.scaffali.mockImplementation(async (payload) => {
            const gruppo = (payload.gruppi || []).find(g => g.riga === ROW_ANIME_1);
            expect(gruppo).toBeDefined();
            expect(gruppo.semi).toEqual(['tv:1399', 'tv:3000']);
            return {
                versioni: { artefatto: 'art-1', ricetta: 'ric-1' },
                scaffali: [
                    {
                        catalog_id: `yaca_${ROW_ANIME_1}_series`,
                        nome: 'Anime Thriller',
                        nome_fonte: 'cura',
                        medium: 'series',
                        semi_membri: gruppo.semi.map(k => ({ tmdbId: Number(k.split(':')[1]), medium: 'series' })),
                        titoli: [{ key: 'tv:2001', tmdbId: 2001, medium: 'series', punteggio: 0.9 }]
                    }
                ]
            };
        });

        const comp1 = await richiesta('POST', '/api/agent/v1/compile', {});
        expect(comp1.status).toBe(200);
        expect(comp1.body.migrazioniRighe).toBeUndefined();
        const riga1 = comp1.body.righe.find(r => r.rowId === ROW_ANIME_1);
        expect(riga1).toBeDefined();
        expect(riga1.origine).toBe('motore');
        expect(riga1.catalog_id).toBe(ROW_ANIME_1);
        expect(isHeroCatalogId(riga1.catalog_id)).toBe(true);
        expect(riga1.semiChiavi).toEqual(['tv:1399', 'tv:3000']);

        // Seconda compilazione con la stessa cura: deve restare idempotente (niente 400).
        const comp2 = await richiesta('POST', '/api/agent/v1/compile', {});
        expect(comp2.status).toBe(200);
        expect(comp2.body.righe[0].semiChiavi).toEqual(['tv:1399', 'tv:3000']);
    });

    test('validazioni 400: numeri nudi, riga svuotata, seme inesistente, duplicati, già presente/assente, >20 semi', async () => {
        await preparaViva();

        // Numero nudo vietato su riga.semiMotore
        const nudo = await richiesta('PUT', '/api/agent/v1/cure', {
            operazioni: [{ op: 'riga.semiMotore', rowId: ROW_ANIME_1, aggiungi: [3000] }]
        });
        expect(nudo.status).toBe(400);
        expect(nudo.body.error.message).toContain('tipizzati');

        // Riga che resterebbe senza semi
        const vuota = await richiesta('PUT', '/api/agent/v1/cure', {
            operazioni: [{ op: 'riga.semiMotore', rowId: ROW_ANIME_2, togli: ['tv:1420'] }]
        });
        expect(vuota.status).toBe(400);
        expect(vuota.body.error.message).toContain('senza semi');

        // Seme inesistente nell'indice
        const inesistente = await richiesta('PUT', '/api/agent/v1/cure', {
            operazioni: [{ op: 'riga.semiMotore', rowId: ROW_ANIME_1, aggiungi: ['movie:999999'] }]
        });
        expect(inesistente.status).toBe(400);
        expect(inesistente.body.error.message).toContain('movie:999999');

        // Duplicato in aggiungi
        const dup = await richiesta('PUT', '/api/agent/v1/cure', {
            operazioni: [{ op: 'riga.semiMotore', rowId: ROW_ANIME_1, aggiungi: ['tv:3000', 'tv:3000'] }]
        });
        expect(dup.status).toBe(400);

        // Già presente nella riga
        const gia = await richiesta('PUT', '/api/agent/v1/cure', {
            operazioni: [{ op: 'riga.semiMotore', rowId: ROW_ANIME_1, aggiungi: ['tv:1399'] }]
        });
        expect(gia.status).toBe(400);
        expect(gia.body.error.message).toContain('già nella riga');

        // Assente in togli
        const assente = await richiesta('PUT', '/api/agent/v1/cure', {
            operazioni: [{ op: 'riga.semiMotore', rowId: ROW_ANIME_1, togli: ['tv:3000'] }]
        });
        expect(assente.status).toBe(400);
        expect(assente.body.error.message).toContain('non è nella riga');

        // Supera 20 semi totali (2 esistenti + 19 aggiunti = 21)
        const diciannove = Array.from({ length: 19 }, (_, i) => `tv:${4000 + i}`);
        const troppi = await richiesta('PUT', '/api/agent/v1/cure', {
            operazioni: [{ op: 'riga.semiMotore', rowId: ROW_ANIME_1, aggiungi: diciannove }]
        });
        expect(troppi.status).toBe(400);
        expect(troppi.body.error.message).toContain('20');
    });

    test('riga.semiMotore rifiuta righe dell\'agente e riga.semi resta solo-agente (400 su riga motore)', async () => {
        await preparaViva();

        const suAgente = await richiesta('PUT', '/api/agent/v1/cure', {
            operazioni: [
                { op: 'riga.aggiungi', rowId: 'r_mia', nome: 'Mia', semi: ['movie:603'] },
                { op: 'riga.semiMotore', rowId: 'r_mia', aggiungi: ['movie:550'] }
            ]
        });
        expect(suAgente.status).toBe(400);
        expect(suAgente.body.error.message).toContain('riga.semi');

        const semiSuMotore = await richiesta('PUT', '/api/agent/v1/cure', {
            operazioni: [{ op: 'riga.semi', rowId: ROW_ANIME_1, aggiungi: ['tv:3000'] }]
        });
        expect(semiSuMotore.status).toBe(400);
        expect(semiSuMotore.body.error.message).toContain('solo righe dell\'agente');
    });
});
