/**
 * Test del modulo cura (ticket 13, 14, 15, 21): cosa MISURA questo file, in una riga per
 * gruppo di casi:
 * - scrivere la cura NON chiama il motore e NON cambia la home (/rows e /state);
 * - la validazione (lista chiusa, indice, limiti 24/32/20/30) rifiuta senza scrivere;
 * - expectedVersion fa vincere un solo PUT (l'altro 409 conflitto_versione);
 * - la compilazione è sincrona, una alla volta, e un fallimento lascia viva la precedente;
 * - tornare a una istantanea precedente cambia la home senza motore;
 * - /state ha la forma esatta del ticket 09; /seeds e /rows leggono senza motore;
 * - isolamento A/B: un profilo di un altro account è 404 non_trovato.
 */
const http = require('http');
const express = require('express');
const cookieParser = require('cookie-parser');
const crypto = require('crypto');

// Profili finti: A ha due profili, B uno solo. La proprietà verifica proprio questo confine.
const mockProfiliPerUtente = {
    'utente-a': [
        { id: 'p_a', name: 'Casa', tipo: 'generale', sliders: { tonalita: 0, notorieta: 0 }, settings: {} },
        { id: 'p_a2', name: 'Bimbi', tipo: 'bambini', sliders: { tonalita: 0, notorieta: 0 }, settings: {} }
    ],
    'utente-b': [
        { id: 'p_b', name: 'Altrui', tipo: 'generale', sliders: { tonalita: 0, notorieta: 0 }, settings: {} }
    ]
};

jest.mock('../src/profile', () => ({
    profiliDi: jest.fn(async (userId) => mockProfiliPerUtente[userId] || []),
    contestoDi: jest.fn(async ({ userId, profileId } = {}) => {
        const lista = mockProfiliPerUtente[userId] || [];
        const scelto = lista.find(p => String(p.id) === String(profileId)) || lista[0] || null;
        const tipo = scelto?.tipo || 'generale';
        return {
            userId,
            profileId: scelto?.id || 'p_a',
            addonUuid: `uuid-${userId}`,
            tipo,
            leve: {
                medium: null,
                anime: tipo === 'anime' ? 'only' : 'neutral',
                kids: tipo === 'bambini',
                isolaSemi: tipo === 'bambini'
            },
            selettoriEffettivi: { film: true, serie: true, anime: tipo === 'anime' ? 'only' : 'neutral' },
            kidsMode: tipo === 'bambini',
            sliders: {}
        };
    }),
    risolviProfiloAttivo: jest.fn((input = {}) => input.requested
        || input.addonConfig?.config?.activeProfileId
        || (input.profiles && input.profiles[0]?.id)
        || 'p_a')
}));

jest.mock('../src/api/auth/index', () => ({
    getJwtSecret: () => 'segreto-test-cura'
}));

jest.mock('../src/configurazione', () => ({
    accountDi: jest.fn(),
    trovaAccountPerEmailOAuthKey: jest.fn()
}));

jest.mock('../src/stremio/client', () => ({
    stremioClient: { post: jest.fn(), get: jest.fn() }
}));

jest.mock('../src/models/AddonConfig', () => ({
    findOne: jest.fn(),
    updateOne: jest.fn()
}));

jest.mock('../src/models/AgentToken', () => ({
    findOne: jest.fn(),
    updateOne: jest.fn()
}));

jest.mock('../src/library', () => {
    // La scala di precedenza e le etichette di provenienza sono le VERE (ticket 22): il
    // modulo cura le legge dalla porta della libreria, e qui si sostituisce solo la lettura.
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

jest.mock('../src/indice', () => ({
    getById: jest.fn()
}));

jest.mock('../src/clients/graphClient', () => ({
    scaffali: jest.fn(),
    getGraphHealthVersionsCached: jest.fn(() => null)
}));

// I modelli del modulo cura sono sostituiti da negozi in memoria: il test misura il
// comportamento del modulo, non MongoDB.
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
    const model = {
        __store: store,
        __reset() { store.length = 0; },
        findOne(filter) {
            const doc = store.find(d => match(d, filter));
            return { lean: async () => clone(doc || null) };
        },
        find(filter = {}) {
            const rows = () => store.filter(d => match(d, filter)).map(clone);
            const chain = {
                lean: async () => rows(),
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
    return model;
});

const library = require('../src/library');
const indice = require('../src/indice');
const graphClient = require('../src/clients/graphClient');
const Cura = require('../src/cura/models/Cura');
const Istantanea = require('../src/cura/models/Istantanea');
const AgentToken = require('../src/models/AgentToken');
const agenteRouter = require('../src/api/agent');

const sha256 = (v) => crypto.createHash('sha256').update(v).digest('hex');
const TOKEN_A = 'token-cura-a';
const TOKEN_B = 'token-cura-b';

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

function semiDiProfilo(profileId, medium) {
    const tabella = {
        p_a: {
            movie: {
                seeds: { 603: 4, 13: 3 },
                tipi: { 603: 'loved', 13: 'liked' },
                sorgenti: { 603: 'agent', 13: 'stremio' },
                ultimaVisione: { 603: Date.parse('2026-12-01T10:00:00.000Z') },
                plays: { 603: 2 }
            },
            series: {
                seeds: { 1399: 2 },
                tipi: { 1399: 'watched' },
                sorgenti: { 1399: 'stremio' },
                ultimaVisione: { 1399: Date.parse('2026-12-02T10:00:00.000Z') },
                plays: { 1399: 1 }
            }
        },
        p_a2: {
            movie: { seeds: { 550: 3 }, tipi: { 550: 'liked' }, sorgenti: { 550: 'manuale' } },
            series: { seeds: {}, tipi: {} }
        },
        p_b: { movie: { seeds: { 603: 1 }, tipi: { 603: 'watched' } }, series: { seeds: {}, tipi: {} } }
    };
    const dato = (tabella[profileId] || {})[medium] || { seeds: {}, tipi: {} };
    return {
        seeds: new Map(Object.entries(dato.seeds || {})),
        tipi: new Map(Object.entries(dato.tipi || {})),
        sorgenti: new Map(Object.entries(dato.sorgenti || {})),
        ultimaVisione: new Map(Object.entries(dato.ultimaVisione || {})),
        plays: new Map(Object.entries(dato.plays || {}))
    };
}

function scaffaliFinto(payload) {
    const scaffali = [];
    for (const gruppo of payload.gruppi || []) {
        const med = (gruppo.semi || []).some(k => String(k).startsWith('tv:')) ? 'series' : 'movie';
        scaffali.push({
            catalog_id: `yaca_${gruppo.riga}_${med}`,
            nome: gruppo.nome,
            nome_display: gruppo.nome,
            nome_fonte: 'cura',
            confidenza: null,
            medium: med,
            semi_membri: (gruppo.semi || []).map(k => ({
                tmdbId: Number(String(k).split(':')[1]),
                medium: String(k).startsWith('tv:') ? 'series' : 'movie'
            })),
            semi_rappresentativi: (gruppo.semi || []).map(k => ({
                tmdbId: Number(String(k).split(':')[1]),
                plays: 1
            })),
            titoli: [{ key: `movie:${900 + scaffali.length}`, tmdbId: 900 + scaffali.length, medium: 'movie', punteggio: 0.9 }]
        });
    }
    if ((payload.semi || []).length > 0) {
        scaffali.push({
            catalog_id: 'yaca_603_movie',
            nome: 'Automatica',
            nome_display: 'Automatica',
            nome_fonte: 'tema',
            confidenza: 0.8,
            medium: 'movie',
            semi_membri: [{ tmdbId: 603, medium: 'movie' }, { tmdbId: 13, medium: 'movie' }],
            semi_rappresentativi: [{ tmdbId: 603, plays: 2 }],
            titoli: [{ key: 'movie:603', tmdbId: 603, medium: 'movie', punteggio: 0.95 }]
        });
    }
    return {
        versioni: { artefatto: 'art-1', ricetta: 'ric-1' },
        scaffali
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
    process.env.AGENT_API = 'on';
    Cura.__reset();
    Istantanea.__reset();

    const tokens = new Map([
        [sha256(TOKEN_A), { tokenHash: sha256(TOKEN_A), userId: 'utente-a', revokedAt: null, lastUsedAt: new Date() }],
        [sha256(TOKEN_B), { tokenHash: sha256(TOKEN_B), userId: 'utente-b', revokedAt: null, lastUsedAt: new Date() }]
    ]);
    AgentToken.findOne.mockImplementation((filtro) => ({
        lean: jest.fn().mockResolvedValue(tokens.get(filtro.tokenHash) || null)
    }));
    AgentToken.updateOne.mockResolvedValue({ modifiedCount: 1 });

    // L'indice finto: tutti gli id 1..9999 esistono come film, tranne 999999; 1399/1396/1420
    // esistono come serie. Basta per provare semi validi, di curiosità, omonimi e sconosciuti.
    indice.getById.mockImplementation(async (id, type) => {
        const n = Number(id);
        if (!Number.isFinite(n) || n <= 0 || n === 999999) return null;
        if (type === 'tv') {
            return [1399, 1396, 1420].includes(n) ? { id: n, name: `Serie ${n}` } : null;
        }
        return { id: n, title: `Film ${n}` };
    });

    library.semiDi.mockImplementation(async ({ profileId, medium }) => semiDiProfilo(profileId, medium));
    library.cronologiaDi.mockResolvedValue([]);

    graphClient.getGraphHealthVersionsCached.mockReturnValue(null);
    graphClient.scaffali.mockImplementation(async (payload) => scaffaliFinto(payload));
});

async function compilaPer(token = TOKEN_A, profileId = null) {
    const query = profileId ? `?profileId=${profileId}` : '';
    return richiesta('POST', `/api/agent/v1/compile${query}`, {}, token);
}

describe('Ticket 13 — scrivere la cura non tocca la home e non chiama il motore', () => {
    test('dopo una compilazione, PUT /cure cambia la cura ma non /rows né /state, e non chiama il motore', async () => {
        const prima = await compilaPer();
        expect(prima.status).toBe(200);
        const chiamateMotorePrima = graphClient.scaffali.mock.calls.length;

        const rowsPrima = await richiesta('GET', '/api/agent/v1/rows');
        const statoPrima = await richiesta('GET', '/api/agent/v1/state');
        expect(rowsPrima.body.righe.length).toBeGreaterThan(0);

        const put = await richiesta('PUT', '/api/agent/v1/cure', {
            operazioni: [{ op: 'riga.rinomina', rowId: 'yaca_603_movie', nome: 'Rinominata' }]
        });
        expect(put.status).toBe(200);
        expect(put.body.versione).toBe(1);

        const rowsDopo = await richiesta('GET', '/api/agent/v1/rows');
        const statoDopo = await richiesta('GET', '/api/agent/v1/state');
        expect(rowsDopo.body).toEqual(rowsPrima.body);
        expect(statoDopo.body.righe).toEqual(statoPrima.body.righe);
        expect(statoDopo.body.cura).toMatchObject({ versione: 1, operazioni: 1 });
        // La scrittura della cura è gratis: il motore non è stato chiamato una seconda volta.
        expect(graphClient.scaffali).toHaveBeenCalledTimes(chiamateMotorePrima);
    });

    test('GET /cure senza cura salvata risponde versione 0 e lista vuota', async () => {
        const res = await richiesta('GET', '/api/agent/v1/cure?profileId=p_a');
        expect(res.status).toBe(200);
        expect(res.body.versione).toBe(0);
        expect(res.body.operazioni).toEqual([]);
        expect(res.body.aggiornataIl).toBeNull();
        expect(res.body.versioni).toHaveProperty('artefatto');
    });

    test('expectedVersion: due PUT con la stessa versione, uno solo vince e l\'altro è 409 conflitto_versione', async () => {
        const corpo = (nome) => ({
            operazioni: [{ op: 'riga.aggiungi', rowId: `r_${nome}`, nome: `Riga ${nome}`, semi: [603] }],
            expectedVersion: 0
        });
        const esiti = await Promise.all([
            richiesta('PUT', '/api/agent/v1/cure', corpo('uno')),
            richiesta('PUT', '/api/agent/v1/cure', corpo('due'))
        ]);
        const stati = esiti.map(e => e.status).sort();
        expect(stati).toEqual([200, 409]);
        const conflitto = esiti.find(e => e.status === 409);
        expect(conflitto.body.error.code).toBe('conflitto_versione');
        expect(Cura.__store).toHaveLength(1);
        expect(Cura.__store[0].versione).toBe(1);
    });
});

describe('Ticket 13/15 — validazione e limiti dichiarati: oltre il tetto nessuna scrittura', () => {
    test('operazione sconosciuta o campo estraneo ⇒ richiesta_non_valida e nessuna cura scritta', async () => {
        const sconosciuta = await richiesta('PUT', '/api/agent/v1/cure', {
            operazioni: [{ op: 'riga.vola', rowId: 'r_1' }]
        });
        expect(sconosciuta.status).toBe(400);
        expect(sconosciuta.body.error.code).toBe('richiesta_non_valida');

        const campoEstraneo = await richiesta('PUT', '/api/agent/v1/cure', {
            operazioni: [{ op: 'riga.togli', rowId: 'r_1', extra: true }]
        });
        expect(campoEstraneo.status).toBe(400);
        expect(campoEstraneo.body.error.code).toBe('richiesta_non_valida');
        expect(Cura.__store).toHaveLength(0);
    });

    test('seme sconosciuto (non nell\'indice) ⇒ richiesta_non_valida, nessuna scrittura', async () => {
        const res = await richiesta('PUT', '/api/agent/v1/cure', {
            operazioni: [{ op: 'riga.aggiungi', rowId: 'r_x', nome: 'Curiosità', semi: [999999] }]
        });
        expect(res.status).toBe(400);
        expect(res.body.error.code).toBe('richiesta_non_valida');
        expect(res.body.error.message).toContain('999999');
        expect(Cura.__store).toHaveLength(0);
    });

    test('riferimento a una riga inesistente ⇒ richiesta_non_valida, nessuna scrittura', async () => {
        const res = await richiesta('PUT', '/api/agent/v1/cure', {
            operazioni: [{ op: 'riga.rinomina', rowId: 'riga-che-non-esiste', nome: 'X' }]
        });
        expect(res.status).toBe(400);
        expect(res.body.error.code).toBe('richiesta_non_valida');
        expect(Cura.__store).toHaveLength(0);
    });

    test('confine del nome: 32 caratteri sì, 33 no (con il limite nel messaggio)', async () => {
        const ok = await richiesta('PUT', '/api/agent/v1/cure', {
            operazioni: [{ op: 'riga.aggiungi', rowId: 'r_ok', nome: 'a'.repeat(32), semi: [603] }]
        });
        expect(ok.status).toBe(200);

        const no = await richiesta('PUT', '/api/agent/v1/cure', {
            operazioni: [{ op: 'riga.aggiungi', rowId: 'r_no', nome: 'a'.repeat(33), semi: [603] }]
        });
        expect(no.status).toBe(400);
        expect(no.body.error.message).toContain('32');
        expect(Cura.__store).toHaveLength(1);
        expect(Cura.__store[0].versione).toBe(1);
    });

    test('confine dei semi per riga: 20 sì, 21 no', async () => {
        const venti = Array.from({ length: 20 }, (_, i) => i + 1);
        const ok = await richiesta('PUT', '/api/agent/v1/cure', {
            operazioni: [{ op: 'riga.aggiungi', rowId: 'r_venti', nome: 'Venti', semi: venti }]
        });
        expect(ok.status).toBe(200);

        const ventuno = Array.from({ length: 21 }, (_, i) => i + 1);
        const no = await richiesta('PUT', '/api/agent/v1/cure', {
            operazioni: [{ op: 'riga.aggiungi', rowId: 'r_ventuno', nome: 'Ventuno', semi: ventuno }]
        });
        expect(no.status).toBe(400);
        expect(no.body.error.message).toContain('20');
        expect(Cura.__store[0].operazioni).toHaveLength(1);
    });

    test('confine delle operazioni per richiesta: 60 sì, 61 no', async () => {
        const sessanta = [{ op: 'riga.aggiungi', rowId: 'r_base', nome: 'Base', semi: [603] }];
        for (let i = 0; i < 59; i += 1) {
            sessanta.push({ op: 'riga.rinomina', rowId: 'r_base', nome: `Nome ${i}` });
        }
        const ok = await richiesta('PUT', '/api/agent/v1/cure', { operazioni: sessanta });
        expect(ok.status).toBe(200);

        const sessantuno = [...sessanta, { op: 'riga.rinomina', rowId: 'r_base', nome: 'Ancora' }];
        const no = await richiesta('PUT', '/api/agent/v1/cure', { operazioni: sessantuno });
        expect(no.status).toBe(400);
        expect(no.body.error.message).toContain('60');
        expect(Cura.__store[0].versione).toBe(1);
    });

    test('confine delle righe per profilo: 24 sì, 25 no', async () => {
        const righe = (n) => Array.from({ length: n }, (_, i) => ({
            op: 'riga.aggiungi',
            rowId: `r_${i + 1}`,
            nome: `Riga ${i + 1}`,
            semi: [i + 1]
        }));
        const ok = await richiesta('PUT', '/api/agent/v1/cure', { operazioni: righe(24) });
        expect(ok.status).toBe(200);

        const no = await richiesta('PUT', '/api/agent/v1/cure', { operazioni: righe(25) });
        expect(no.status).toBe(400);
        expect(no.body.error.message).toContain('24');
        expect(Cura.__store[0].operazioni).toHaveLength(24);
    });
});

describe('Ticket 14 — compilazione sincrona, fallita, concorrente e ritorno indietro', () => {
    test('compile riuscita: chiama il motore senza board_giorno e con i gruppi della cura, e /rows mostra le righe nuove', async () => {
        await richiesta('PUT', '/api/agent/v1/cure', {
            operazioni: [{ op: 'riga.aggiungi', rowId: 'r_serata', nome: 'Serata', semi: [550] }]
        });
        const res = await compilaPer();
        expect(res.status).toBe(200);
        expect(res.body.id).toMatch(/^ist_/);
        expect(res.body.versioni).toMatchObject({ artefatto: 'art-1', ricetta: 'ric-1', istantanea: res.body.id });
        expect(res.body.righe.some(r => r.rowId === 'r_serata' && r.origine === 'agente')).toBe(true);

        const chiamata = graphClient.scaffali.mock.calls[0];
        expect(chiamata[0]).not.toHaveProperty('board_giorno');
        expect(chiamata[0].gruppi).toEqual([
            { riga: 'r_serata', nome: 'Serata', semi: ['movie:550'] }
        ]);

        const rows = await richiesta('GET', '/api/agent/v1/rows');
        expect(rows.body.righe.map(r => r.rowId)).toEqual(expect.arrayContaining(['r_serata']));
        const riga = rows.body.righe.find(r => r.rowId === 'r_serata');
        expect(riga.origine).toBe('agente');
        expect(riga.catalog_id).toBe('yaca_r_serata_movie');
        expect(riga.titoli.length).toBeGreaterThan(0);
    });

    test('compile senza cura: nessun campo gruppi nel payload (payload di oggi, senza board_giorno)', async () => {
        const res = await compilaPer();
        expect(res.status).toBe(200);
        const payload = graphClient.scaffali.mock.calls[0][0];
        expect(payload).not.toHaveProperty('gruppi');
        expect(payload).not.toHaveProperty('board_giorno');
        expect(Array.isArray(payload.semi)).toBe(true);
        expect(payload.semi.map(s => s.key)).toEqual(expect.arrayContaining(['movie:603', 'movie:13', 'tv:1399']));
    });

    test('compile fallita (motore giù): 503 motore_giu, la viva precedente resta e /state dice esito errore', async () => {
        const prima = await compilaPer();
        expect(prima.status).toBe(200);
        const primaViva = Istantanea.__store.find(s => s.viva);
        const rowsPrima = await richiesta('GET', '/api/agent/v1/rows');

        graphClient.scaffali.mockRejectedValueOnce(Object.assign(new Error('connect ECONNREFUSED'), {
            code: 'ECONNREFUSED'
        }));
        const fallita = await compilaPer();
        expect(fallita.status).toBe(503);
        expect(fallita.body.error.code).toBe('motore_giu');

        const rowsDopo = await richiesta('GET', '/api/agent/v1/rows');
        expect(rowsDopo.body.righe).toEqual(rowsPrima.body.righe);
        const vivaDopo = Istantanea.__store.find(s => s.viva);
        expect(vivaDopo.id).toBe(primaViva.id);

        const stato = await richiesta('GET', '/api/agent/v1/state');
        expect(stato.body.compilata.esito).toBe('errore');
        expect(stato.body.compilata.errore.code).toBe('motore_giu');
        expect(stato.body.righe.length).toBe(rowsPrima.body.righe.length);
    });

    test('due compilazioni concorrenti dello stesso profilo: la seconda è 409 compilazione_in_corso', async () => {
        let risolvi;
        const lenta = new Promise((resolve) => { risolvi = resolve; });
        graphClient.scaffali.mockImplementationOnce(async (payload) => {
            await lenta;
            return scaffaliFinto(payload);
        });

        const prima = compilaPer();
        // Aspetta che la prima abbia davvero preso il lock e sia entrata nel motore.
        for (let i = 0; i < 50 && graphClient.scaffali.mock.calls.length === 0; i += 1) {
            await new Promise(r => setTimeout(r, 0));
        }
        const seconda = await compilaPer();
        expect(seconda.status).toBe(409);
        expect(seconda.body.error.code).toBe('compilazione_in_corso');

        risolvi();
        const esitoPrima = await prima;
        expect(esitoPrima.status).toBe(200);
    });

    test('tornare a una istantanea precedente cambia la home senza chiamare il motore; una fallita non torna online', async () => {
        const prima = await compilaPer();
        expect(prima.status).toBe(200);

        await richiesta('PUT', '/api/agent/v1/cure', {
            operazioni: [{ op: 'riga.aggiungi', rowId: 'r_nuova', nome: 'Nuova', semi: [550] }]
        });
        const seconda = await compilaPer();
        expect(seconda.status).toBe(200);
        expect(seconda.body.id).not.toBe(prima.body.id);

        const chiamate = graphClient.scaffali.mock.calls.length;
        const ritorno = await richiesta('POST', `/api/agent/v1/istantanee/${prima.body.id}/attiva`, {});
        expect(ritorno.status).toBe(200);
        expect(ritorno.body.id).toBe(prima.body.id);
        expect(graphClient.scaffali).toHaveBeenCalledTimes(chiamate);

        const rows = await richiesta('GET', '/api/agent/v1/rows');
        expect(rows.body.righe.some(r => r.rowId === 'r_nuova')).toBe(false);

        // Una compilazione fallita non ha righe e non si elegge a viva.
        graphClient.scaffali.mockRejectedValueOnce(new Error('timeout'));
        const fallita = await compilaPer();
        expect(fallita.status).toBe(503);
        const errorSnap = Istantanea.__store.find(s => s.esito === 'errore');
        const tentativo = await richiesta('POST', `/api/agent/v1/istantanee/${errorSnap.id}/attiva`, {});
        expect(tentativo.status).toBe(400);
        expect(tentativo.body.error.code).toBe('richiesta_non_valida');

        const elenco = await richiesta('GET', '/api/agent/v1/istantanee');
        expect(elenco.status).toBe(200);
        expect(elenco.body.istantanee.length).toBeGreaterThanOrEqual(2);
        expect(elenco.body.istantanee[0]).toHaveProperty('viva');
    });
});

describe('Ticket 21 — /state, /seeds, /rows: forma esatta e nessuna chiamata al motore', () => {
    test('senza istantanea viva /state dice compilata: null, righe: [] e non chiama il motore', async () => {
        const res = await richiesta('GET', '/api/agent/v1/state?profileId=p_a');
        expect(res.status).toBe(200);
        expect(res.body.compilata).toBeNull();
        expect(res.body.righe).toEqual([]);
        expect(res.body.versioni.istantanea).toBeUndefined();
        expect(graphClient.scaffali).not.toHaveBeenCalled();

        const rows = await richiesta('GET', '/api/agent/v1/rows?profileId=p_a');
        expect(rows.status).toBe(200);
        expect(rows.body.righe).toEqual([]);
        expect(graphClient.scaffali).not.toHaveBeenCalled();
    });

    test('/state ha la forma esatta del ticket 09 (campi e nomi, non uno di più)', async () => {
        await richiesta('PUT', '/api/agent/v1/cure', {
            operazioni: [{ op: 'riga.aggiungi', rowId: 'r_serata', nome: 'Serata con amici', semi: [550] }]
        });
        const comp = await compilaPer();
        const idSnap = comp.body.id;

        const stato = await richiesta('GET', '/api/agent/v1/state');
        expect(stato.status).toBe(200);
        expect(Object.keys(stato.body).sort()).toEqual([
            'compilata', 'cura', 'ignorati', 'profilo', 'righe', 'risoluzioniSospette', 'segnaliDopo', 'semi', 'versioni'
        ]);
        expect(stato.body.versioni).toEqual({ artefatto: 'art-1', ricetta: 'ric-1', istantanea: idSnap });
        expect(stato.body.profilo).toEqual({ id: 'p_a', nome: 'Casa', tipo: 'generale', attivo: true });
        // I semi per segnale più forte: 603 loved, 13 liked, 1399 watched.
        expect(stato.body.semi).toEqual({ totale: 3, loved: 1, liked: 1, watched: 1, libreria: 0 });
        expect(Object.keys(stato.body.righe[0]).sort()).toEqual([
            'nome', 'ordine', 'origine', 'rowId', 'semi', 'stato'
        ]);
        expect(Object.keys(stato.body.cura).sort()).toEqual(['aggiornataIl', 'operazioni', 'versione']);
        expect(Object.keys(stato.body.compilata).sort()).toEqual(['durataMs', 'esito', 'il']);
        expect(typeof stato.body.segnaliDopo).toBe('number');
        expect(graphClient.scaffali).toHaveBeenCalledTimes(1); // solo la compilazione, non la lettura
    });

    test('segnaliDopo conta i segnali arrivati dopo la compilazione (numero, non elenco)', async () => {
        await compilaPer();
        const futuro1 = new Date(Date.now() + 60_000).toISOString();
        const futuro2 = new Date(Date.now() + 120_000).toISOString();
        const passato = new Date(Date.now() - 120_000).toISOString();
        library.cronologiaDi.mockResolvedValueOnce([
            { signals: [{ type: 'watched', at: futuro1 }, { type: 'liked', at: futuro2 }] },
            { signals: [{ type: 'watched', at: passato }] }
        ]);
        const stato = await richiesta('GET', '/api/agent/v1/state');
        expect(stato.body.segnaliDopo).toBe(2);
    });

    test('/seeds porta peso, data e sorgente dalla porta della libreria e il titolo dall\'indice', async () => {
        const res = await richiesta('GET', '/api/agent/v1/seeds?profileId=p_a');
        expect(res.status).toBe(200);
        expect(Object.keys(res.body).sort()).toEqual(['ignorati', 'semi', 'versioni']);
        // Dal segnale più forte: loved (603) prima di liked (13), poi watched (1399).
        expect(res.body.semi.map(s => s.tmdbId)).toEqual([603, 13, 1399]);
        expect(res.body.semi[0]).toEqual({
            tmdbId: 603,
            medium: 'movie',
            chiave: 'movie:603',
            titolo: 'Film 603',
            tipo: 'loved',
            sorgente: 'agent',
            peso: 4,
            at: '2026-12-01T10:00:00.000Z'
        });
        expect(res.body.semi[1]).toMatchObject({ tmdbId: 13, medium: 'movie', chiave: 'movie:13', sorgente: 'stremio' });
        expect(res.body.semi[2]).toMatchObject({
            tmdbId: 1399,
            medium: 'series',
            chiave: 'tv:1399',
            titolo: 'Serie 1399',
            tipo: 'watched',
            sorgente: 'stremio'
        });
        for (const seme of res.body.semi) {
            expect(['movie', 'series']).toContain(seme.medium);
            expect(seme.chiave).toBe(`${seme.medium === 'series' ? 'tv' : 'movie'}:${seme.tmdbId}`);
        }
        // Una sorgente non riconosciuta si dichiara `manuale`, non si attribuisce a Stremio.
        const altro = await richiesta('GET', '/api/agent/v1/seeds?profileId=p_a2');
        expect(altro.body.semi[0]).toMatchObject({ tmdbId: 550, sorgente: 'manuale' });
        expect(graphClient.scaffali).not.toHaveBeenCalled();
    });

    test('/rows porta le righe dell\'istantanea viva con i titoli dentro, nell\'ordine dato', async () => {
        await compilaPer();
        const res = await richiesta('GET', '/api/agent/v1/rows');
        expect(res.status).toBe(200);
        expect(res.body.righe.length).toBeGreaterThan(0);
        for (const riga of res.body.righe) {
            expect(riga).toHaveProperty('rowId');
            expect(riga).toHaveProperty('nome');
            expect(Array.isArray(riga.titoli)).toBe(true);
            expect(riga.titoli.length).toBeGreaterThan(0);
        }
        const ordini = res.body.righe.map(r => r.ordine);
        expect(ordini).toEqual([...ordini].sort((a, b) => a - b));
        expect(graphClient.scaffali).toHaveBeenCalledTimes(1);
    });

    test('isolamento A/B: il profilo di un altro account è 404 non_trovato; la cura di A non si vede da B', async () => {
        await richiesta('PUT', '/api/agent/v1/cure', {
            operazioni: [{ op: 'riga.aggiungi', rowId: 'r_solo_a', nome: 'Solo A', semi: [550] }]
        });
        const compA = await compilaPer(TOKEN_A);
        expect(compA.status).toBe(200);

        const cross = await richiesta('GET', '/api/agent/v1/state?profileId=p_b', null, TOKEN_A);
        expect(cross.status).toBe(404);
        expect(cross.body.error.code).toBe('non_trovato');

        const crossRows = await richiesta('GET', '/api/agent/v1/rows?profileId=p_b', null, TOKEN_A);
        expect(crossRows.status).toBe(404);

        const rowsB = await richiesta('GET', '/api/agent/v1/rows?profileId=p_b', null, TOKEN_B);
        expect(rowsB.status).toBe(200);
        expect(rowsB.body.righe).toEqual([]);
        const statoB = await richiesta('GET', '/api/agent/v1/state?profileId=p_b', null, TOKEN_B);
        expect(statoB.body.compilata).toBeNull();
        expect(statoB.body.cura).toMatchObject({ versione: 0, operazioni: 0 });
    });

    test('senza token (o con AGENT_API spento) la rotta non risponde: 401 / 404', async () => {
        const senza = await richiesta('GET', '/api/agent/v1/state', null, null);
        expect(senza.status).toBe(401);
        expect(senza.body.error.code).toBe('non_autenticato');

        process.env.AGENT_API = 'off';
        const spento = await richiesta('GET', '/api/agent/v1/state');
        expect(spento.status).toBe(404);
        expect(spento.body.error.code).toBe('non_trovato');
    });
});

describe('Le macro della cura si risolvono in gruppi dichiarati (ticket 12)', () => {
    test('riga.sposta toglie il seme da una riga del motore e lo mette in una dell\'agente', async () => {
        // Prima compilazione: nasce la riga automatica yaca_603_movie con i semi 603 e 13.
        await compilaPer();
        await richiesta('PUT', '/api/agent/v1/cure', {
            operazioni: [
                { op: 'riga.aggiungi', rowId: 'r_serata', nome: 'Serata', semi: [550] },
                { op: 'riga.sposta', seme: 603, da: 'yaca_603_movie', a: 'r_serata' }
            ]
        });
        graphClient.scaffali.mockClear();
        const comp = await compilaPer();
        expect(comp.status).toBe(200);
        const gruppi = graphClient.scaffali.mock.calls[0][0].gruppi;
        expect(gruppi).toEqual(expect.arrayContaining([
            { riga: 'r_serata', nome: 'Serata', semi: ['movie:550', 'movie:603'] },
            { riga: 'yaca_603_movie', nome: 'Automatica', semi: ['movie:13'] }
        ]));
    });

    test('riga.unisci fonde due righe in una; riga.separa ne genera una nuova con id stabile', async () => {
        await compilaPer();
        await richiesta('PUT', '/api/agent/v1/cure', {
            operazioni: [
                { op: 'riga.aggiungi', rowId: 'r_due', nome: 'Due', semi: [550, 551] },
                { op: 'riga.separa', rowId: 'r_due', nome: 'Separata', semi: [551] },
                { op: 'riga.unisci', righe: ['yaca_603_movie', 'r_due'], nome: 'Unita' }
            ]
        });
        graphClient.scaffali.mockClear();
        const comp = await compilaPer();
        expect(comp.status).toBe(200);
        const gruppi = graphClient.scaffali.mock.calls[0][0].gruppi;
        const unita = gruppi.find(g => g.riga === 'yaca_603_movie');
        expect(unita.nome).toBe('Unita');
        expect(unita.semi).toEqual(expect.arrayContaining(['movie:603', 'movie:13', 'movie:550']));
        const separata = gruppi.find(g => g.nome === 'Separata');
        expect(separata).toBeDefined();
        expect(separata.riga).toMatch(/^r_s[0-9a-f]{10}$/);
        expect(separata.semi).toEqual(['movie:551']);
        // La seconda riga dell'unione non compare più fra le righe servite.
        expect(gruppi.some(g => g.riga === 'r_due')).toBe(false);
    });

    test('cura.svuota riporta all\'automatico: nessun gruppo dichiarato', async () => {
        await richiesta('PUT', '/api/agent/v1/cure', {
            operazioni: [{ op: 'riga.aggiungi', rowId: 'r_x', nome: 'X', semi: [550] }]
        });
        await compilaPer();
        await richiesta('PUT', '/api/agent/v1/cure', { operazioni: [{ op: 'cura.svuota' }] });
        graphClient.scaffali.mockClear();
        const comp = await compilaPer();
        expect(comp.status).toBe(200);
        expect(graphClient.scaffali.mock.calls[0][0]).not.toHaveProperty('gruppi');
    });

    test('rowId del motore scomparso dall\'istantanea viva ⇒ 400 dichiarato e istantanea intatta', async () => {
        const comp = await compilaPer();
        expect(comp.status).toBe(200);
        const vivaPrima = Istantanea.__store.find(s => s.viva);
        const rowsPrima = await richiesta('GET', '/api/agent/v1/rows');

        const res = await richiesta('PUT', '/api/agent/v1/cure', {
            operazioni: [{ op: 'riga.rinomina', rowId: 'yaca_999999_movie', nome: 'Nuovo nome' }]
        });

        expect(res.status).toBe(400);
        expect(res.body.error.code).toBe('richiesta_non_valida');
        expect(res.body.error.message).toContain('yaca_999999_movie');

        // Nessuna cura scritta e l'istantanea viva precedente resta identica.
        expect(Cura.__store).toHaveLength(0);
        const vivaDopo = Istantanea.__store.find(s => s.viva);
        expect(vivaDopo.id).toBe(vivaPrima.id);
        const rowsDopo = await richiesta('GET', '/api/agent/v1/rows');
        expect(rowsDopo.body.righe).toEqual(rowsPrima.body.righe);
    });
});

describe('Medium esplicito — /rows semiChiavi e cure con semi tipizzati (ticket 02, 03)', () => {
    const { idSepara } = require('../src/cura/risoluzione');
    const { tmdbIdDaChiave } = require('../src/cura/semi');

    test('riga.aggiungi tipizzata: PUT/GET conservano la forma, compile e attiva pubblicano semiChiavi allineate', async () => {
        const put = await richiesta('PUT', '/api/agent/v1/cure', {
            operazioni: [{
                op: 'riga.aggiungi',
                rowId: 'r_mista01',
                nome: 'Mista',
                semi: ['tv:1420', 'movie:603']
            }]
        });
        expect(put.status).toBe(200);
        expect(put.body.operazioni[0].semi).toEqual(['tv:1420', 'movie:603']);

        const getCura = await richiesta('GET', '/api/agent/v1/cure');
        expect(getCura.body.operazioni[0].semi).toEqual(['tv:1420', 'movie:603']);

        const comp = await compilaPer();
        expect(comp.status).toBe(200);
        expect(graphClient.scaffali.mock.calls[0][0].gruppi).toEqual([
            { riga: 'r_mista01', nome: 'Mista', semi: ['tv:1420', 'movie:603'] }
        ]);
        const rigaComp = comp.body.righe.find(r => r.rowId === 'r_mista01');
        expect(rigaComp.semi).toEqual([1420, 603]);
        expect(rigaComp.semiChiavi).toEqual(['tv:1420', 'movie:603']);

        const rows = await richiesta('GET', '/api/agent/v1/rows');
        for (const r of rows.body.righe) {
            expect(Array.isArray(r.semiChiavi)).toBe(true);
            expect(r.semiChiavi).toHaveLength(r.semi.length);
            for (let i = 0; i < r.semi.length; i += 1) {
                expect(tmdbIdDaChiave(r.semiChiavi[i])).toBe(r.semi[i]);
            }
        }
        const rigaRows = rows.body.righe.find(r => r.rowId === 'r_mista01');
        expect(rigaRows.semiChiavi).toEqual(['tv:1420', 'movie:603']);

        const attiva = await richiesta('POST', `/api/agent/v1/istantanee/${comp.body.id}/attiva`, {});
        expect(attiva.status).toBe(200);
        expect(attiva.body.righe.find(r => r.rowId === 'r_mista01').semiChiavi).toEqual(['tv:1420', 'movie:603']);
    });

    test('movie:1420 e tv:1420 convivono nella stessa riga e in righe diverse senza collisioni', async () => {
        const stessaRiga = await richiesta('PUT', '/api/agent/v1/cure', {
            operazioni: [{
                op: 'riga.aggiungi',
                rowId: 'r_dual',
                nome: 'Omonimi',
                semi: ['movie:1420', 'tv:1420']
            }]
        });
        expect(stessaRiga.status).toBe(200);
        const comp = await compilaPer();
        expect(comp.status).toBe(200);
        expect(graphClient.scaffali.mock.calls[0][0].gruppi[0].semi).toEqual(['movie:1420', 'tv:1420']);
        expect(comp.body.righe.find(r => r.rowId === 'r_dual').semiChiavi).toEqual(['movie:1420', 'tv:1420']);

        const dueRighe = await richiesta('PUT', '/api/agent/v1/cure', {
            operazioni: [
                { op: 'riga.aggiungi', rowId: 'r_film', nome: 'Film', semi: ['movie:1420'] },
                { op: 'riga.aggiungi', rowId: 'r_serie', nome: 'Serie', semi: ['tv:1420'] }
            ]
        });
        expect(dueRighe.status).toBe(200);
    });

    test('precedenza seme numerico: profilo unico tv:1420 ⇒ risolve tv:1420; entrambi ⇒ 400 ambiguo; nessuno ⇒ indice movie', async () => {
        // Caso 1: profilo ha solo tv:1420 → numerico 1420 risolve tv:1420.
        library.semiDi.mockImplementation(async ({ medium }) => (medium === 'series'
            ? { seeds: new Map([['1420', 4]]), tipi: new Map([['1420', 'loved']]) }
            : { seeds: new Map(), tipi: new Map() }));

        const ok = await richiesta('PUT', '/api/agent/v1/cure', {
            operazioni: [{ op: 'riga.aggiungi', rowId: 'r_num', nome: 'Numerico', semi: [1420] }]
        });
        expect(ok.status).toBe(200);
        expect(ok.body.operazioni[0].semi).toEqual([1420]); // forma inviata invariata
        const comp1 = await compilaPer();
        expect(comp1.status).toBe(200);
        expect(graphClient.scaffali.mock.calls[0][0].gruppi[0].semi).toEqual(['tv:1420']);

        // Caso 1b: duplicato canonico ['tv:1420', 1420] quando il profilo ha tv:1420 ⇒ 400.
        const dup = await richiesta('PUT', '/api/agent/v1/cure', {
            operazioni: [{ op: 'riga.aggiungi', rowId: 'r_dup', nome: 'Dup', semi: ['tv:1420', 1420] }]
        });
        expect(dup.status).toBe(400);
        expect(dup.body.error.code).toBe('richiesta_non_valida');
        expect(dup.body.error.message).toContain('Il campo semi contiene il seme duplicato tv:1420.');

        // Caso 2: istantanea viva contiene sia movie:1420 sia tv:1420 ⇒ numerico 1420 è ambiguo.
        Istantanea.__reset();
        await Istantanea.create({
            owner: 'utente-a',
            profilo: 'p_a',
            id: 'ist_amb',
            creataIl: new Date(),
            durataMs: 1,
            esito: 'ok',
            versioni: { artefatto: 'a', ricetta: 'r' },
            righe: [{
                rowId: 'yaca_1420_movie',
                catalog_id: 'yaca_1420_movie',
                nome: 'Entrambi',
                ordine: 1,
                origine: 'motore',
                stato: 'accesa',
                medium: 'movie',
                semi: [1420, 1420],
                semiChiavi: ['movie:1420', 'tv:1420'],
                titoli: [{ key: 'movie:1420', tmdbId: 1420, medium: 'movie', punteggio: 1 }]
            }],
            viva: true
        });
        const amb = await richiesta('PUT', '/api/agent/v1/cure', {
            operazioni: [{ op: 'riga.aggiungi', rowId: 'r_amb', nome: 'Ambiguo', semi: [1420] }]
        });
        expect(amb.status).toBe(400);
        expect(amb.body.error.code).toBe('richiesta_non_valida');
        expect(amb.body.error.message).toBe(
            'Seme ambiguo: 1420 è sia movie:1420 sia tv:1420; usa la chiave tipizzata (tv:1420).'
        );

        // Caso 3: profilo senza 1420 → numerico 1420 interroga l'indice (movie prima),
        // quindi ['tv:1420', 1420] sono due semi distinti.
        Istantanea.__reset();
        library.semiDi.mockImplementation(async () => ({ seeds: new Map(), tipi: new Map() }));
        const distinti = await richiesta('PUT', '/api/agent/v1/cure', {
            operazioni: [{ op: 'riga.aggiungi', rowId: 'r_dist', nome: 'Distinti', semi: ['tv:1420', 1420] }]
        });
        expect(distinti.status).toBe(200);
        graphClient.scaffali.mockClear();
        const comp3 = await compilaPer();
        expect(comp3.status).toBe(200);
        expect(graphClient.scaffali.mock.calls[0][0].gruppi[0].semi).toEqual(['tv:1420', 'movie:1420']);
    });

    test('seme tipizzato inesistente in quel medium ⇒ 400 senza ripiego; chiave malformata ⇒ 400', async () => {
        const noSerie = await richiesta('PUT', '/api/agent/v1/cure', {
            operazioni: [{ op: 'riga.aggiungi', rowId: 'r_noserie', nome: 'Errore', semi: ['tv:603'] }]
        });
        expect(noSerie.status).toBe(400);
        expect(noSerie.body.error.code).toBe('richiesta_non_valida');
        expect(noSerie.body.error.message).toBe("Seme sconosciuto: tv:603 non esiste nell'indice come serie.");

        for (const bad of ['tv:abc', 'series:1420', 'TV:1420', '1420:tv', 'tv:0']) {
            const res = await richiesta('PUT', '/api/agent/v1/cure', {
                operazioni: [{ op: 'riga.aggiungi', rowId: 'r_bad', nome: 'Bad', semi: [bad] }]
            });
            expect(res.status).toBe(400);
            expect(res.body.error.code).toBe('richiesta_non_valida');
        }
    });

    test('riga.sposta, riga.separa e riga.semi agiscono solo sul medium indicato', async () => {
        const put = await richiesta('PUT', '/api/agent/v1/cure', {
            operazioni: [
                { op: 'riga.aggiungi', rowId: 'r_a1', nome: 'Origine', semi: ['movie:1420', 'tv:1420', 'movie:603'] },
                { op: 'riga.aggiungi', rowId: 'r_b1', nome: 'Dest', semi: ['movie:550'] },
                { op: 'riga.sposta', seme: 'tv:1420', da: 'r_a1', a: 'r_b1' },
                { op: 'riga.separa', rowId: 'r_a1', nome: 'Film1420', semi: ['movie:1420'] },
                { op: 'riga.semi', rowId: 'r_b1', aggiungi: ['tv:1399'], togli: ['movie:550'] }
            ]
        });
        expect(put.status).toBe(200);
        const comp = await compilaPer();
        expect(comp.status).toBe(200);
        const gruppi = graphClient.scaffali.mock.calls[0][0].gruppi;
        expect(gruppi.find(g => g.riga === 'r_a1').semi).toEqual(['movie:603']);
        expect(gruppi.find(g => g.riga === 'r_b1').semi).toEqual(['tv:1420', 'tv:1399']);
        expect(gruppi.find(g => g.nome === 'Film1420').semi).toEqual(['movie:1420']);

        // sposta un seme tipizzato assente nella riga `da` ⇒ 400 dichiarato.
        const assente = await richiesta('PUT', '/api/agent/v1/cure', {
            operazioni: [
                { op: 'riga.aggiungi', rowId: 'r_s1', nome: 'Uno', semi: ['movie:1420'] },
                { op: 'riga.aggiungi', rowId: 'r_s2', nome: 'Due', semi: ['movie:603'] },
                { op: 'riga.sposta', seme: 'tv:1420', da: 'r_s1', a: 'r_s2' }
            ]
        });
        expect(assente.status).toBe(400);
        expect(assente.body.error.message).toBe('Il seme tv:1420 non è nella riga di partenza r_s1.');
    });

    test('idSepara: soli numeri conserva la formula legacy; tipizzato usa prefisso v2 senza collidere', () => {
        const legacy = idSepara({ rowId: 'r_1', nome: 'Split', semi: [1420, 603] });
        const atteso = `r_s${crypto.createHash('sha1').update('r_1|Split|603,1420').digest('hex').slice(0, 10)}`;
        expect(legacy).toBe(atteso);

        const tv = idSepara({ rowId: 'r_1', nome: 'Split', semi: ['tv:1420', 'movie:603'] });
        const movie = idSepara({ rowId: 'r_1', nome: 'Split', semi: ['movie:1420', 'movie:603'] });
        expect(tv).toMatch(/^r_s[0-9a-f]{10}$/);
        expect(tv).not.toBe(legacy);
        expect(tv).not.toBe(movie);
        expect(movie).not.toBe(legacy);
    });
});
