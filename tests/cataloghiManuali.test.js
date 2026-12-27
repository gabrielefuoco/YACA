/**
 * tests/cataloghiManuali.test.js
 *
 * Verifica del ticket 02 (handoff-v3 §2 e §8a):
 * 1. Validazione rigorosa degli id tipizzati (`movie:<id>` / `tv:<id>` o `{ tmdbId, medium }`,
 *    con `key` che comanda): rifiuto di numeri nudi, formati invalidi, medium mancante,
 *    lista vuota, oltre il tetto, duplicati canonici, titoli inesistenti nell'indice per quel medium.
 * 2. Rotte HTTP `/api/agent/v1/cataloghi-manuali` (POST, GET, PATCH, DELETE) con `AGENT_API`,
 *    `richiedeSessione` (Bearer), `profileId` verificato, errori `{ error: { code, message } }`.
 * 3. Integrazione con Esplora (`gruppi.creazioni` + regole di servibilità per tipo profilo),
 *    attivazione (`attivaCatalogo`), `buildManifest` (`movie`/`series`, `defaultExtra`),
 *    `catalogHandler` (soli titoli scelti, nell'ordine dato, `movie:1420` e `tv:1420` coesistenti).
 * 4. `POST /api/configurazione/anteprima`: restituisce le card del catalogo manuale nell'ordine;
 *    risponde 404 su `id` sconosciuto e 400 su `type` incoerente (id `series` senza `type: "series"`).
 */

const http = require('http');
const express = require('express');
const cookieParser = require('cookie-parser');
const jwt = require('jsonwebtoken');

const _jwtPrima = process.env.JWT_SECRET;
const _agentApiPrima = process.env.AGENT_API;
process.env.JWT_SECRET = _jwtPrima || 'segreto-test-cataloghi-manuali';
process.env.AGENT_API = 'on';

const FAKE_DB = {
    movie: {
        603: { id: 603, title: 'The Matrix', release_date: '1999-03-30', poster_path: '/matrix.jpg', vote_average: 8.7, genre_ids: [28, 878] },
        1420: { id: 1420, title: 'Breakfast on Pluto', release_date: '2005-11-16', poster_path: '/pluto.jpg', vote_average: 7.0, genre_ids: [18, 35] }
    },
    tv: {
        1420: { id: 1420, name: 'New Girl', first_air_date: '2011-09-20', poster_path: '/newgirl.jpg', vote_average: 7.8, genre_ids: [35] },
        1399: { id: 1399, name: 'Game of Thrones', first_air_date: '2011-04-17', poster_path: '/got.jpg', vote_average: 8.4, genre_ids: [18, 10765] }
    }
};

jest.mock('../src/models/UserConfig', () => ({
    resolveUserConfig: jest.fn(),
    saveUser: jest.fn()
}));

jest.mock('../src/models/AddonConfig', () => ({
    findOne: jest.fn().mockReturnValue({ lean: jest.fn().mockResolvedValue(null) }),
    updateOne: jest.fn().mockResolvedValue({ matchedCount: 1 })
}));

jest.mock('../src/models/AgentToken', () => ({
    findOne: jest.fn(),
    updateOne: jest.fn().mockResolvedValue({ matchedCount: 1 })
}));

jest.mock('../src/stremio/shelvesResolver', () => ({
    resolveProfileShelves: jest.fn().mockResolvedValue([
        { catalog_id: 'yaca_12609_series', nome: 'Anime shonen', medium: 'series', slot: 1 }
    ])
}));

jest.mock('../src/clients/graphClient', () => ({
    getGraphHealthVersions: jest.fn().mockResolvedValue({ artefatto: 'v-test', ricetta: 'r-test' }),
    getGraphHealthVersionsCached: jest.fn().mockReturnValue({ artefatto: 'v-test', ricetta: 'r-test' }),
    scaffali: jest.fn().mockResolvedValue({ ok: true, scaffali: [] })
}));

jest.mock('../src/indice', () => {
    const actualIndice = jest.requireActual('../src/indice');
    const actualProvider = jest.requireActual('../src/indice/duckDbProvider');
    return {
        ...actualIndice,
        getById: jest.fn(async (id, type) => {
            const tabella = (type === 'tv' || type === 'series') ? 'tv' : 'movie';
            return FAKE_DB[tabella][Number(id)] || null;
        }),
        mapDuckDbRowToMeta: actualProvider.mapDuckDbRowToMeta,
        buildPresetFromFilters: actualProvider.buildPresetFromFilters,
        getDuckDbCatalogFromPreset: jest.fn().mockResolvedValue([]),
        getDuckDbCatalogFromFilters: jest.fn().mockResolvedValue([])
    };
});

jest.mock('../src/profile/profileContext', () => ({
    fetchProfileContext: jest.fn().mockResolvedValue({ profile: {}, user: {} })
}));

const UserConfig = require('../src/models/UserConfig');
const AddonConfig = require('../src/models/AddonConfig');
const AgentToken = require('../src/models/AgentToken');
const agentRouter = require('../src/api/agent');
const configurazioneRouter = require('../src/api/configurazione');
const { getJwtSecret } = require('../src/api/auth/index');
const { elencaEsplora, attivaCatalogo } = require('../src/profile/cataloghiEsplora');
const { buildManifest } = require('../src/stremio/manifest');
const { catalogHandler } = require('../src/stremio/catalogHandler');
const {
    MAX_TITOLI_MANUALI,
    normalizzaChiaveTitolo,
    validaTitoliManuali
} = require('../src/profile/cataloghiManuali');
const cache = require('../src/cache');

let server;
let port;
let userState;
let cookie;
const BEARER_TOKEN = 'token-agente-test-manuali';

function creaStatoUtente(overrides = {}) {
    return {
        userId: 'u-manuali',
        addonUuid: 'addon-manuali',
        activeProfileId: 'p-gen',
        configVersion: 'v1',
        manifestFingerprint: 'fp-1',
        apiKeys: { tmdb: 'tmdb-test-key' },
        profiles: [
            { id: 'p-gen', name: 'Generale', tipo: 'generale', catalogs: [] },
            { id: 'p-anime', name: 'Anime', tipo: 'anime', catalogs: [] },
            { id: 'p-kids', name: 'Bambini', tipo: 'bambini', catalogs: [] }
        ],
        customCatalogs: [],
        ...overrides
    };
}

function applicaUpdateOne(update) {
    if (update?.$push?.customCatalogs) {
        userState.customCatalogs.push(update.$push.customCatalogs);
    }
    if (update?.$set) {
        for (const [k, v] of Object.entries(update.$set)) {
            const matchCat = k.match(/^customCatalogs\.(\d+)$/);
            if (matchCat) {
                userState.customCatalogs[Number(matchCat[1])] = v;
            } else if (k === 'profiles.$.catalogs') {
                const attivo = userState.profiles.find(p => p.id === userState.activeProfileId);
                if (attivo) attivo.catalogs = v;
            } else if (k === 'config.manifestFingerprint') {
                userState.manifestFingerprint = v;
            } else if (k === 'config.configVersion') {
                userState.configVersion = v;
            }
        }
    }
    if (update?.$pull) {
        if (update.$pull.customCatalogs?.id) {
            const targetId = update.$pull.customCatalogs.id;
            userState.customCatalogs = userState.customCatalogs.filter(c => c.id !== targetId);
        }
        if (update.$pull['profiles.$[].catalogs']?.id) {
            const targetId = update.$pull['profiles.$[].catalogs'].id;
            for (const p of userState.profiles) {
                if (Array.isArray(p.catalogs)) {
                    p.catalogs = p.catalogs.filter(c => c.id !== targetId);
                }
            }
        }
    }
    return { matchedCount: 1 };
}

function request(method, path, body = null, { auth = 'bearer' } = {}) {
    return new Promise((resolve, reject) => {
        const payload = body !== null ? JSON.stringify(body) : null;
        const headers = {};
        if (payload !== null) {
            headers['Content-Type'] = 'application/json';
            headers['Content-Length'] = Buffer.byteLength(payload);
        }
        if (auth === 'bearer') headers.Authorization = `Bearer ${BEARER_TOKEN}`;
        if (auth === 'cookie') headers.Cookie = cookie;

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
        if (payload !== null) req.write(payload);
        req.end();
    });
}

beforeAll(async () => {
    const app = express();
    app.use(express.json());
    app.use(cookieParser());
    app.use('/api/agent/v1', agentRouter);
    app.use('/api/configurazione', configurazioneRouter);

    server = http.createServer(app);
    await new Promise(r => server.listen(0, '127.0.0.1', r));
    port = server.address().port;

    const jwtToken = jwt.sign({ userId: 'u-manuali' }, getJwtSecret(), { issuer: 'yaca', audience: 'yaca-panel' });
    cookie = `yaca_session=${jwtToken}`;
});

afterAll(async () => {
    if (server) await new Promise(r => server.close(r));
    if (_jwtPrima === undefined) delete process.env.JWT_SECRET;
    else process.env.JWT_SECRET = _jwtPrima;
    if (_agentApiPrima === undefined) delete process.env.AGENT_API;
    else process.env.AGENT_API = _agentApiPrima;
});

beforeEach(async () => {
    jest.clearAllMocks();
    process.env.AGENT_API = 'on';
    userState = creaStatoUtente();
    UserConfig.resolveUserConfig.mockImplementation(async () => userState);
    AddonConfig.updateOne.mockImplementation(async (_query, update) => applicaUpdateOne(update));
    AgentToken.findOne.mockReturnValue({
        lean: jest.fn().mockResolvedValue({
            userId: 'u-manuali',
            revokedAt: null
        })
    });
    jest.spyOn(cache, 'leggi').mockImplementation(async (_desc, fn) => fn());
});

describe('Validazione chiavi tipizzate per cataloghi manuali', () => {
    test('accetta chiavi canoniche e oggetti { tmdbId, medium }, e la chiave comanda', () => {
        expect(normalizzaChiaveTitolo('movie:603')).toEqual({ key: 'movie:603', tmdbId: 603, medium: 'movie' });
        expect(normalizzaChiaveTitolo('tv:1420')).toEqual({ key: 'tv:1420', tmdbId: 1420, medium: 'tv' });
        expect(normalizzaChiaveTitolo({ tmdbId: 1420, medium: 'series' })).toEqual({ key: 'tv:1420', tmdbId: 1420, medium: 'tv' });
        expect(normalizzaChiaveTitolo({ key: 'tv:1420', tmdbId: 603, medium: 'movie' })).toEqual({ key: 'tv:1420', tmdbId: 1420, medium: 'tv' });
    });

    test('rifiuta id numerico nudo, stringa senza prefisso, prefisso non canonico e medium mancante', () => {
        expect(() => normalizzaChiaveTitolo(1420)).toThrow(/non sono ammessi/i);
        expect(() => normalizzaChiaveTitolo('1420')).toThrow(/movie:<id>/i);
        expect(() => normalizzaChiaveTitolo('series:1420')).toThrow(/movie:<id>/i);
        expect(() => normalizzaChiaveTitolo('MOVIE:603')).toThrow(/movie:<id>/i);
        expect(() => normalizzaChiaveTitolo({ tmdbId: 1420 })).toThrow(/medium obbligatorio/i);
    });

    test('rifiuta lista vuota, oltre il tetto, duplicati canonici e titolo inesistente nominando la chiave', async () => {
        await expect(validaTitoliManuali([])).rejects.toThrow(/vuoto/i);
        await expect(validaTitoliManuali(Array.from({ length: MAX_TITOLI_MANUALI + 1 }, (_, i) => `movie:${i + 1}`)))
            .rejects.toThrow(/Troppi titoli/i);
        await expect(validaTitoliManuali(['movie:1420', { tmdbId: 1420, medium: 'movie' }]))
            .rejects.toThrow(/duplicato.*movie:1420/i);
        await expect(validaTitoliManuali(['movie:999999']))
            .rejects.toThrow(/movie:999999/);
    });
});

describe('API /api/agent/v1/cataloghi-manuali (CRUD + auth)', () => {
    test('senza sessione risponde 401; con AGENT_API spento risponde 404', async () => {
        const noAuth = await request('GET', '/api/agent/v1/cataloghi-manuali', null, { auth: 'none' });
        expect(noAuth.status).toBe(401);

        process.env.AGENT_API = 'off';
        const spento = await request('GET', '/api/agent/v1/cataloghi-manuali');
        expect(spento.status).toBe(404);
    });

    test('profileId estraneo all\'account risponde 404', async () => {
        const res = await request('POST', '/api/agent/v1/cataloghi-manuali', {
            profileId: 'p-inesistente',
            nome: 'Lista',
            tipo: 'movie',
            titoli: ['movie:603']
        });
        expect(res.status).toBe(404);
        expect(res.body.error.code).toBe('non_trovato');
    });

    test('POST con id nudo / ambiguo / titolo inesistente restituisce 400 con messaggio chiaro', async () => {
        const nudo = await request('POST', '/api/agent/v1/cataloghi-manuali', {
            nome: 'Lista',
            tipo: 'movie',
            titoli: [1420]
        });
        expect(nudo.status).toBe(400);
        expect(nudo.body.error.code).toBe('richiesta_non_valida');

        const inesistente = await request('POST', '/api/agent/v1/cataloghi-manuali', {
            nome: 'Lista',
            tipo: 'series',
            titoli: ['tv:603'] // 603 esiste come movie, non come tv
        });
        expect(inesistente.status).toBe(400);
        expect(inesistente.body.error.message).toContain('tv:603');
    });

    test('ciclo completo POST -> GET -> PATCH -> DELETE', async () => {
        const creato = await request('POST', '/api/agent/v1/cataloghi-manuali', {
            nome: 'Serata Mista',
            tipo: 'movie',
            titoli: ['tv:1420', 'movie:1420', 'movie:603']
        });
        expect(creato.status).toBe(201);
        expect(creato.body.id).toMatch(/^creazione_/);
        expect(creato.body).toMatchObject({
            nome: 'Serata Mista',
            tipo: 'movie',
            titoli: ['tv:1420', 'movie:1420', 'movie:603'],
            attivo: false
        });

        const id = creato.body.id;

        const lista = await request('GET', '/api/agent/v1/cataloghi-manuali');
        expect(lista.status).toBe(200);
        expect(lista.body.cataloghi).toHaveLength(1);
        expect(lista.body.cataloghi[0].id).toBe(id);

        const modificato = await request('PATCH', `/api/agent/v1/cataloghi-manuali/${id}`, {
            nome: 'Serata Aggiornata',
            titoli: ['movie:603', 'tv:1399']
        });
        expect(modificato.status).toBe(200);
        expect(modificato.body).toMatchObject({
            id,
            nome: 'Serata Aggiornata',
            tipo: 'movie',
            titoli: ['movie:603', 'tv:1399']
        });

        const eliminato = await request('DELETE', `/api/agent/v1/cataloghi-manuali/${id}`);
        expect(eliminato.status).toBe(200);
        expect(eliminato.body).toMatchObject({ id, eliminato: true });
        expect(userState.customCatalogs).toHaveLength(0);
    });
});

describe('Esplora, attivazione, manifest, catalogHandler e anteprima', () => {
    test('compare in Esplora sotto creazioni e rispetta la servibilità per tipo profilo', async () => {
        const resAnime = await request('POST', '/api/agent/v1/cataloghi-manuali', {
            nome: 'Anime Scelti',
            tipo: 'anime',
            titoli: ['tv:1399']
        });
        const resKids = await request('POST', '/api/agent/v1/cataloghi-manuali', {
            nome: 'Per Bambini',
            tipo: 'bambini',
            titoli: ['movie:603']
        });

        const gen = await elencaEsplora(userState, 'p-gen');
        expect(gen.gruppi.creazioni.map(c => c.id)).toEqual([resAnime.body.id, resKids.body.id]);

        const anime = await elencaEsplora(userState, 'p-anime');
        expect(anime.gruppi.creazioni.map(c => c.id)).toEqual([resAnime.body.id]);

        const kids = await elencaEsplora(userState, 'p-kids');
        expect(kids.gruppi.creazioni.map(c => c.id)).toEqual([resKids.body.id]);
    });

    test('attivazione -> manifest -> catalogHandler serve solo i titoli scelti nell\'ordine (anche movie:1420 + tv:1420)', async () => {
        const creato = await request('POST', '/api/agent/v1/cataloghi-manuali', {
            nome: 'Stesso ID',
            tipo: 'movie',
            titoli: ['tv:1420', 'movie:1420', 'movie:603']
        });
        const id = creato.body.id;

        const attivato = await attivaCatalogo({ userConfig: userState, id, attivo: true, profileId: 'p-gen' });
        expect(attivato.attivo).toBe(true);
        userState.profiles[0].catalogs = [{ id, ordine: 0 }];

        const manifest = buildManifest(userState, 'http://localhost:7000');
        const entry = manifest.catalogs.find(c => c.id === id);
        expect(entry).toBeDefined();
        expect(entry.type).toBe('movie');
        expect(entry.extra).toEqual([{ name: 'skip' }]);

        const servito = await catalogHandler(
            { id, type: 'movie', extra: { skip: 0 } },
            userState,
            'http://localhost:7000'
        );
        expect(servito.metas.map(m => m.name)).toEqual([
            'New Girl',
            'Breakfast on Pluto',
            'The Matrix'
        ]);
        expect(servito.metas.map(m => m.id)).toEqual([
            'tmdb:tv:1420',
            'tmdb:movie:1420',
            'tmdb:movie:603'
        ]);
    });

    test('DELETE rimuove la creazione e la disattiva dai profili', async () => {
        const creato = await request('POST', '/api/agent/v1/cataloghi-manuali', {
            nome: 'Da Rimuovere',
            tipo: 'series',
            titoli: ['tv:1399']
        });
        const id = creato.body.id;
        userState.profiles[0].catalogs = [{ id, ordine: 0 }];

        const res = await request('DELETE', `/api/agent/v1/cataloghi-manuali/${id}`);
        expect(res.status).toBe(200);
        expect(res.body.rimossoDaProfili).toBe(1);
        expect(userState.profiles[0].catalogs).toEqual([]);
    });

    test('anteprima con id del catalogo manuale restituisce le card nell\'ordine', async () => {
        const creato = await request('POST', '/api/agent/v1/cataloghi-manuali', {
            nome: 'Anteprima Manuale',
            tipo: 'movie',
            titoli: ['movie:603', 'tv:1420']
        });
        const id = creato.body.id;

        const res = await request('POST', '/api/configurazione/anteprima', {
            id,
            profileId: 'p-gen'
        }, { auth: 'cookie' });
        expect(res.status).toBe(200);
        expect(res.body.name).toBe('Anteprima Manuale');
        expect(res.body.total).toBe(2);
        expect(res.body.cards.map(c => c.titolo)).toEqual(['The Matrix', 'New Girl']);
    });

    test('anteprima §8a: id sconosciuto -> 404; id series senza type deduce il tipo; type incoerente -> 400', async () => {
        const sconosciuto = await request('POST', '/api/configurazione/anteprima', {
            id: 'catalogo_che_non_esiste',
            type: 'movie',
            profileId: 'p-gen'
        }, { auth: 'cookie' });
        expect(sconosciuto.status).toBe(404);
        expect(sconosciuto.body.error.code).toBe('non_trovato');

        // Handoff v8 §9: senza type il tipo si deduce dal catalogo noto (niente 400 a priori):
        // una creazione di serie si apre senza dichiarare type.
        const creataSerie = await request('POST', '/api/agent/v1/cataloghi-manuali', {
            nome: 'Anteprima Serie',
            tipo: 'series',
            titoli: ['tv:1420']
        });
        const dedotto = await request('POST', '/api/configurazione/anteprima', {
            id: creataSerie.body.id,
            profileId: 'p-gen'
        }, { auth: 'cookie' });
        expect(dedotto.status).toBe(200);

        const incoerente = await request('POST', '/api/configurazione/anteprima', {
            id: 'yaca_12609_series',
            type: 'movie',
            profileId: 'p-gen'
        }, { auth: 'cookie' });
        expect(incoerente.status).toBe(400);
        expect(incoerente.body.error.code).toBe('richiesta_non_valida');
        expect(incoerente.body.error.message).toMatch(/series/i);
    });
});
