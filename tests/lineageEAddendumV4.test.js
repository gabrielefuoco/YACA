/**
 * Ticket 01 & Ticket 07 (handoff-v4) — Lineage del cluster motore, diff `righeMotore`,
 * `righeMotoreNonRispettate`, `migrazioniRighe` in `GET /istantanee`, addendum
 * `riga.semiMotore` e `righeOrfane`.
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

jest.mock('../src/api/auth/index', () => ({ getJwtSecret: () => 'segreto-test-v4' }));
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
const {
    riconciliaRigheDettaglio,
    trovaRigheOrfane,
    calcolaDiffRigheMotore
} = require('../src/cura/istantanea');

const sha256 = (v) => crypto.createHash('sha256').update(v).digest('hex');
const TOKEN_A = 'token-v4-a';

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

    // 79788 (Watchmen serie) non esiste come film, solo come serie.
    indice.getById.mockImplementation(async (id, type) => {
        const n = Number(id);
        if (!Number.isFinite(n) || n <= 0 || n === 999999) return null;
        if (n === 79788) return type === 'tv' ? { id: 79788, name: 'Watchmen' } : null;
        if (type === 'tv') return { id: n, name: `Serie ${n}` };
        return { id: n, title: `Film ${n}` };
    });

    library.semiDi.mockImplementation(async ({ medium }) => (medium === 'movie'
        ? { seeds: new Map([['155', 4], ['603', 3]]), tipi: new Map([['155', 'loved'], ['603', 'liked']]) }
        : { seeds: new Map([['1399', 4]]), tipi: new Map([['1399', 'loved']]) }));
    library.cronologiaDi.mockResolvedValue([]);
});

describe('Ticket 01 — lineage del cluster motore e diff righeMotore', () => {
    test('riconciliaRigheDettaglio: jaccard, lineage, nome, seme e nessun cross-medium', () => {
        const vecchie = [
            { rowId: 'yaca_old_jac_series', origine: 'motore', nome: 'A', medium: 'series', semiChiavi: ['tv:1', 'tv:2', 'tv:3'] },
            { rowId: 'yaca_old_lin_series', origine: 'motore', nome: 'B', medium: 'series', semiChiavi: ['tv:10', 'tv:11'] },
            { rowId: 'yaca_old_nom_movie', origine: 'motore', nome: 'Epica storica', medium: 'movie', semiChiavi: ['movie:50'] },
            { rowId: 'yaca_old_sem_movie', origine: 'motore', nome: 'Vecchio', medium: 'movie', semiChiavi: ['movie:70', 'movie:71', 'movie:72', 'movie:73'] },
            { rowId: 'yaca_old_xmd_movie', origine: 'motore', nome: 'Stesso Nome', medium: 'movie', semiChiavi: ['movie:99'] }
        ];
        const nuove = [
            // jaccard 2/3 >= 0.5
            { rowId: 'yaca_new_jac_series', origine: 'motore', nome: 'A2', medium: 'series', semiChiavi: ['tv:1', 'tv:2'] },
            // lineage: {10,11} ⊆ {10,11,12,13,14} (jaccard 0.4 < 0.5)
            { rowId: 'yaca_new_lin_series', origine: 'motore', nome: 'B2', medium: 'series', semiChiavi: ['tv:10', 'tv:11', 'tv:12', 'tv:13', 'tv:14'] },
            // stesso nome normalizzato, 0 semi in comune
            { rowId: 'yaca_new_nom_movie', origine: 'motore', nome: '  epica  storica ', medium: 'movie', semiChiavi: ['movie:60'] },
            // 1 seme in comune sotto soglia (jaccard 0.2)
            { rowId: 'yaca_new_sem_movie', origine: 'motore', nome: 'Nuovo', medium: 'movie', semiChiavi: ['movie:70', 'movie:88'] },
            // medium diverso: NON deve fare match
            { rowId: 'yaca_new_xmd_series', origine: 'motore', nome: 'Stesso Nome', medium: 'series', semiChiavi: ['tv:99'] }
        ];

        const { mappa, motivi } = riconciliaRigheDettaglio(vecchie, nuove);
        expect(mappa).toEqual({
            yaca_old_jac_series: 'yaca_new_jac_series',
            yaca_old_lin_series: 'yaca_new_lin_series',
            yaca_old_nom_movie: 'yaca_new_nom_movie',
            yaca_old_sem_movie: 'yaca_new_sem_movie'
        });
        expect(motivi).toEqual({
            yaca_old_jac_series: 'jaccard',
            yaca_old_lin_series: 'lineage',
            yaca_old_nom_movie: 'nome',
            yaca_old_sem_movie: 'seme'
        });
    });

    test('riga motore spenta resta spenta anche quando rigenera sotto Jaccard 0.5; migrazioniRighe nella home corrente', async () => {
        // Compilazione 1: nascono due righe motore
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
                        { tmdbId: 1002, medium: 'series' },
                        { tmdbId: 1003, medium: 'series' },
                        { tmdbId: 1004, medium: 'series' }
                    ],
                    titoli: [{ key: 'tv:5001', tmdbId: 5001, medium: 'series', punteggio: 0.9 }]
                },
                {
                    catalog_id: 'yaca_drama00001_movie',
                    nome: 'Drammi',
                    nome_fonte: 'tassonomia',
                    medium: 'movie',
                    semi_membri: [{ tmdbId: 603, medium: 'movie' }],
                    titoli: [{ key: 'movie:5002', tmdbId: 5002, medium: 'movie', punteggio: 0.8 }]
                }
            ]
        });
        const comp1 = await richiesta('POST', '/api/agent/v1/compile', {});
        expect(comp1.status).toBe(200);

        // L'agente spegne, rinomina e ordina la riga anime
        const put = await richiesta('PUT', '/api/agent/v1/cure', {
            operazioni: [
                { op: 'riga.stato', rowId: 'yaca_anime00001_series', acceso: false },
                { op: 'riga.rinomina', rowId: 'yaca_anime00001_series', nome: 'Anime (spenti)' },
                { op: 'riga.ordina', ids: ['yaca_drama00001_movie', 'yaca_anime00001_series'] }
            ]
        });
        expect(put.status).toBe(200);

        // Compilazione 2: il cluster anime rigenera con id nuovo e solo 1 seme in comune (Jaccard 0.2 < 0.5)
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
                        { tmdbId: 2002, medium: 'series' }
                    ],
                    titoli: [{ key: 'tv:5001', tmdbId: 5001, medium: 'series', punteggio: 0.9 }]
                },
                {
                    catalog_id: 'yaca_drama00001_movie',
                    nome: 'Drammi',
                    nome_fonte: 'tassonomia',
                    medium: 'movie',
                    semi_membri: [{ tmdbId: 603, medium: 'movie' }],
                    titoli: [{ key: 'movie:5002', tmdbId: 5002, medium: 'movie', punteggio: 0.8 }]
                },
                {
                    catalog_id: 'yaca_scifi00001_movie',
                    nome: 'Fantascienza',
                    nome_fonte: 'tassonomia',
                    medium: 'movie',
                    semi_membri: [{ tmdbId: 155, medium: 'movie' }],
                    titoli: [{ key: 'movie:5003', tmdbId: 5003, medium: 'movie', punteggio: 0.7 }]
                }
            ]
        });

        const comp2 = await richiesta('POST', '/api/agent/v1/compile', {});
        expect(comp2.status).toBe(200);
        expect(comp2.body.migrazioniRighe).toEqual({
            yaca_anime00001_series: 'yaca_anime99999_series'
        });

        const animeDopo = comp2.body.righe.find(r => r.rowId === 'yaca_anime99999_series');
        expect(animeDopo).toBeDefined();
        expect(animeDopo.stato).toBe('spenta');
        expect(animeDopo.nome).toBe('Anime (spenti)');
        expect(animeDopo.ordine).toBe(2);

        expect(comp2.body.righeCambiate).toEqual([
            {
                rowId: 'yaca_anime99999_series',
                oldRowId: 'yaca_anime00001_series',
                nome: 'Anime (spenti)',
                azione: 'rigenerata',
                motivo: 'seme'
            }
        ]);
        expect(comp2.body.righeMotore.spente).toEqual([
            { rowId: 'yaca_anime99999_series', nome: 'Anime (spenti)', motivo: 'seme' }
        ]);
        expect(comp2.body.righeMotore.aggiunte).toEqual([
            { rowId: 'yaca_scifi00001_movie', nome: 'Fantascienza' }
        ]);
        expect(comp2.body.righeMotore.rimosse).toEqual([]);
        expect(comp2.body.righeMotoreNonRispettate).toBeUndefined();

        // Un solo documento di home per profilo: la seconda compilazione ha sovrascritto la
        // prima e porta `migrazioniRighe`; nessuna rotta `/istantanee` (handoff v7).
        expect(HomeCompilata.__store).toHaveLength(1);
        expect(HomeCompilata.__store[0].migrazioniRighe).toEqual({
            yaca_anime00001_series: 'yaca_anime99999_series'
        });
        expect(HomeCompilata.__store[0].righe.map(r => r.rowId)).toEqual(expect.arrayContaining(['yaca_anime99999_series']));
        const elenco = await richiesta('GET', '/api/agent/v1/istantanee');
        expect(elenco.status).toBe(404);
    });

    test('riga motore spenta che sparisce senza riconciliazione compare in righeMotoreNonRispettate; riga.togli è idempotente', async () => {
        graphClient.scaffali.mockResolvedValueOnce({
            versioni: { artefatto: 'art-1', ricetta: 'ric-1' },
            scaffali: [
                {
                    catalog_id: 'yaca_scomp00001_series',
                    nome: 'Sparita',
                    nome_fonte: 'tassonomia',
                    medium: 'series',
                    semi_membri: [{ tmdbId: 9001, medium: 'series' }],
                    titoli: [{ key: 'tv:7001', tmdbId: 7001, medium: 'series', punteggio: 0.9 }]
                },
                {
                    catalog_id: 'yaca_tolta00001_movie',
                    nome: 'Tolta',
                    nome_fonte: 'tassonomia',
                    medium: 'movie',
                    semi_membri: [{ tmdbId: 9002, medium: 'movie' }],
                    titoli: [{ key: 'movie:7002', tmdbId: 7002, medium: 'movie', punteggio: 0.8 }]
                }
            ]
        });
        await richiesta('POST', '/api/agent/v1/compile', {});

        await richiesta('PUT', '/api/agent/v1/cure', {
            operazioni: [
                { op: 'riga.stato', rowId: 'yaca_scomp00001_series', acceso: false },
                { op: 'riga.togli', rowId: 'yaca_tolta00001_movie' }
            ]
        });

        // Entrambe spariscono e non c'è nessun cluster riconciliabile
        graphClient.scaffali.mockResolvedValueOnce({
            versioni: { artefatto: 'art-1', ricetta: 'ric-1' },
            scaffali: [
                {
                    catalog_id: 'yaca_nuova00001_movie',
                    nome: 'Totalmente Nuova',
                    nome_fonte: 'tassonomia',
                    medium: 'movie',
                    semi_membri: [{ tmdbId: 3333, medium: 'movie' }],
                    titoli: [{ key: 'movie:7003', tmdbId: 7003, medium: 'movie', punteggio: 0.7 }]
                }
            ]
        });

        const comp2 = await richiesta('POST', '/api/agent/v1/compile', {});
        expect(comp2.status).toBe(200);
        expect(comp2.body.righeMotoreNonRispettate).toEqual([
            {
                rowId: 'yaca_scomp00001_series',
                nome: 'Sparita',
                statoRichiesto: 'spenta',
                esito: 'scomparsa_non_riconciliata'
            }
        ]);
        // `yaca_tolta00001_movie` era gestita solo con `riga.togli`: non è un problema
        expect(comp2.body.righeOrfane).toEqual(['yaca_scomp00001_series']);
    });

    test('calcolaDiffRigheMotore classifica aggiunte, rimosse, riattivate e spente', () => {
        const diff = calcolaDiffRigheMotore(
            [
                { rowId: 'm_1', nome: 'Uno', origine: 'motore', stato: 'spenta' },
                { rowId: 'm_2', nome: 'Due', origine: 'motore', stato: 'accesa' },
                { rowId: 'm_3', nome: 'Tre', origine: 'motore', stato: 'accesa' }
            ],
            [
                { rowId: 'm_1', nome: 'Uno', origine: 'motore', stato: 'accesa' },
                { rowId: 'm_2', nome: 'Due', origine: 'motore', stato: 'spenta' },
                { rowId: 'm_4', nome: 'Quattro', origine: 'motore', stato: 'accesa' }
            ]
        );
        expect(diff.righeMotore).toEqual({
            aggiunte: [{ rowId: 'm_4', nome: 'Quattro' }],
            rimosse: [{ rowId: 'm_3', nome: 'Tre' }],
            riattivate: [{ rowId: 'm_1', nome: 'Uno' }],
            spente: [{ rowId: 'm_2', nome: 'Due' }],
            nascoste: []
        });
        expect(diff.righeCambiate).toEqual([]);
    });
});

describe('Ticket 07 — addendum riga.semiMotore e righeOrfane', () => {
    test('togli di un seme rotto presente nella riga (movie:79788) è accettato; aggiungi lo rifiuta', async () => {
        graphClient.scaffali.mockResolvedValueOnce({
            versioni: { artefatto: 'art-1', ricetta: 'ric-1' },
            scaffali: [
                {
                    catalog_id: 'yaca_super00001_movie',
                    nome: 'Supereroi',
                    nome_fonte: 'tassonomia',
                    medium: 'movie',
                    semi_membri: [
                        { tmdbId: 79788, medium: 'movie' },
                        { tmdbId: 603, medium: 'movie' }
                    ],
                    titoli: [{ key: 'movie:155', tmdbId: 155, medium: 'movie', punteggio: 0.9 }]
                }
            ]
        });
        await richiesta('POST', '/api/agent/v1/compile', {});

        // Rimozione del seme rotto presente nella riga: OK
        const rimuovi = await richiesta('PUT', '/api/agent/v1/cure', {
            operazioni: [
                { op: 'riga.semiMotore', rowId: 'yaca_super00001_movie', togli: ['movie:79788'] }
            ]
        });
        expect(rimuovi.status).toBe(200);
        expect(rimuovi.body.operazioni[0]).toEqual({
            op: 'riga.semiMotore',
            rowId: 'yaca_super00001_movie',
            togli: ['movie:79788']
        });

        // Aggiunta di un seme inesistente come film: ancora 400
        const aggiungi = await richiesta('PUT', '/api/agent/v1/cure', {
            operazioni: [
                { op: 'riga.semiMotore', rowId: 'yaca_super00001_movie', aggiungi: ['movie:79788'] }
            ]
        });
        expect(aggiungi.status).toBe(400);
        expect(aggiungi.body.error.message).toContain('movie:79788');
    });

    test('GET /cure omette array vuoti, PUT ri-valida in modo idempotente e controlla expectedVersion prima', async () => {
        graphClient.scaffali.mockResolvedValue({
            versioni: { artefatto: 'art-1', ricetta: 'ric-1' },
            scaffali: [
                {
                    catalog_id: 'yaca_super00001_movie',
                    nome: 'Supereroi',
                    nome_fonte: 'tassonomia',
                    medium: 'movie',
                    semi_membri: [
                        { tmdbId: 603, medium: 'movie' },
                        { tmdbId: 155, medium: 'movie' }
                    ],
                    titoli: [{ key: 'movie:155', tmdbId: 155, medium: 'movie', punteggio: 0.9 }]
                }
            ]
        });
        await richiesta('POST', '/api/agent/v1/compile', {});

        // Simula una cura legacy già salvata con `togli: []`
        Cura.__store.push({
            owner: 'utente-a',
            profilo: 'p_a',
            versione: 2,
            operazioni: [
                { op: 'riga.semiMotore', rowId: 'yaca_super00001_movie', aggiungi: ['movie:155'], togli: [] }
            ],
            aggiornataIl: new Date()
        });

        // GET /cure deve omettere `togli: []`
        const getCura = await richiesta('GET', '/api/agent/v1/cure');
        expect(getCura.status).toBe(200);
        expect(getCura.body.operazioni[0]).toEqual({
            op: 'riga.semiMotore',
            rowId: 'yaca_super00001_movie',
            aggiungi: ['movie:155']
        });

        // PUT con expectedVersion stantia → 409 (non 400 per "già nella riga")
        const conflitto = await richiesta('PUT', '/api/agent/v1/cure', {
            expectedVersion: 1,
            operazioni: [
                { op: 'riga.semiMotore', rowId: 'yaca_super00001_movie', aggiungi: ['movie:155'] }
            ]
        });
        expect(conflitto.status).toBe(409);
        expect(conflitto.body.error.code).toBe('conflitto_versione');

        // PUT con expectedVersion corretta e op già accettata → 200 idempotente (anche con `togli: []`)
        const ok = await richiesta('PUT', '/api/agent/v1/cure', {
            expectedVersion: 2,
            operazioni: [
                { op: 'riga.semiMotore', rowId: 'yaca_super00001_movie', aggiungi: ['movie:155'], togli: [] }
            ]
        });
        expect(ok.status).toBe(200);
        expect(ok.body.versione).toBe(3);
        expect(ok.body.operazioni[0]).toEqual({
            op: 'riga.semiMotore',
            rowId: 'yaca_super00001_movie',
            aggiungi: ['movie:155']
        });
    });

    test('trovaRigheOrfane esclude le righe agente rimosse esplicitamente con riga.togli', () => {
        const ops = [
            { op: 'riga.togli', rowId: 'r_abc1234567' },
            { op: 'riga.rinomina', rowId: 'r_abc1234567', nome: 'Vecchia' },
            { op: 'riga.rinomina', rowId: 'yaca_morta_movie', nome: 'Sparita' }
        ];
        expect(trovaRigheOrfane(ops, [{ rowId: 'yaca_viva_movie' }])).toEqual(['yaca_morta_movie']);
    });
});
