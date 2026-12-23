/**
 * Ticket 04 — anagrafica dei profili sulla superficie HTTP vera: crea, rinomina,
 * cambia tipo, elimina, attiva. Proprietà verificata (A non tocca i profili di B),
 * l'ultimo profilo non si elimina, il tipo è modificabile.
 */

const http = require('http');
const express = require('express');
const cookieParser = require('cookie-parser');
const jwt = require('jsonwebtoken');

const _jwtPrima = process.env.JWT_SECRET;
process.env.JWT_SECRET = _jwtPrima || 'segreto-test-anagrafica';

jest.mock('../src/models/UserConfig', () => ({
    resolveUserConfig: jest.fn(),
    saveUser: jest.fn()
}));

jest.mock('../src/models/UserAccount', () => ({
    findOne: jest.fn(),
    findOneAndUpdate: jest.fn(),
    updateOne: jest.fn()
}));

jest.mock('../src/models/AddonConfig', () => ({
    findOne: jest.fn(),
    updateOne: jest.fn()
}));

jest.mock('../src/models/TasteProfile', () => ({
    findOne: jest.fn(),
    updateOne: jest.fn(),
    deleteMany: jest.fn().mockResolvedValue({ deletedCount: 0 })
}));

jest.mock('../src/library', () => ({
    leggiLibreria: jest.fn().mockResolvedValue([]),
    trovaItemLibreria: jest.fn(),
    salvaItemLibreria: jest.fn(),
    normalizeLegacyPosterHost: jest.fn(p => p),
    applyDuplicateMarks: jest.fn(),
    previewWatchedLibrary: jest.fn(),
    removeWatchedLibrary: jest.fn(),
    salvaOrdineLibreria: jest.fn(),
    LibraryConverterService: { convertAll: jest.fn() },
    LibrarySyncService: { normalizeSyncItemId: jest.fn(id => id) }
}));

jest.mock('../src/library/models/WatchHistory', () => ({
    deleteMany: jest.fn().mockResolvedValue({ deletedCount: 0 })
}));

jest.mock('../src/stremio', () => ({
    syncAllStremioData: jest.fn().mockResolvedValue({}),
    updateStremioAddonCollection: jest.fn().mockResolvedValue({ success: true })
}));

const UserAccount = require('../src/models/UserAccount');
const AddonConfig = require('../src/models/AddonConfig');
const { getJwtSecret } = require('../src/api/auth/index');
const profiloRouter = require('../src/api/profilo');

let server;
let port;
let cookieA;
let cookieB;

function request(method, path, body = null, cookie = cookieA) {
    return new Promise((resolve, reject) => {
        const payload = body ? JSON.stringify(body) : null;
        const req = http.request({
            host: '127.0.0.1',
            port,
            path,
            method,
            headers: {
                ...(payload ? { 'Content-Type': 'application/json', 'Content-Length': Buffer.byteLength(payload) } : {}),
                ...(cookie ? { Cookie: cookie } : {})
            }
        }, (res) => {
            let data = '';
            res.on('data', chunk => { data += chunk; });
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

/** Documento dell'account A (due profili) e dell'account B (un profilo). */
function documenti() {
    return {
        A: {
            uuid: 'addon-A',
            profiles: [
                { id: 'pA1', name: 'Generale', tipo: 'generale', settings: { onlyIta: false } },
                { id: 'pA2', name: 'Bambini', tipo: 'bambini', settings: { onlyIta: false } }
            ],
            customCatalogs: [],
            config: { activeProfileId: 'pA1', configVersion: 'v1', manifestFingerprint: 'fp-old' }
        },
        B: {
            uuid: 'addon-B',
            profiles: [{ id: 'pB1', name: 'Generale', tipo: 'generale', settings: { onlyIta: false } }],
            customCatalogs: [],
            config: { activeProfileId: 'pB1', configVersion: 'v1', manifestFingerprint: 'fp-old' }
        }
    };
}

let docs;

beforeAll(async () => {
    const app = express();
    app.use(express.json());
    app.use(cookieParser());
    app.use('/api/profilo', profiloRouter);

    server = http.createServer(app);
    await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
    port = server.address().port;

    cookieA = `yaca_session=${jwt.sign({ userId: 'utente-A' }, getJwtSecret())}`;
    cookieB = `yaca_session=${jwt.sign({ userId: 'utente-B' }, getJwtSecret())}`;
});

afterAll(async () => {
    await new Promise(resolve => server.close(resolve));
    if (_jwtPrima === undefined) delete process.env.JWT_SECRET;
    else process.env.JWT_SECRET = _jwtPrima;
});

beforeEach(() => {
    jest.clearAllMocks();
    docs = documenti();
    UserAccount.findOne.mockImplementation((query) => ({
        lean: jest.fn().mockResolvedValue(
            query.userId === 'utente-A'
                ? { userId: 'utente-A', addonUuid: 'addon-A', apiKeys: {} }
                : (query.userId === 'utente-B' ? { userId: 'utente-B', addonUuid: 'addon-B', apiKeys: {} } : null)
        )
    }));
    AddonConfig.findOne.mockImplementation((query) => ({
        lean: jest.fn().mockResolvedValue(
            query.uuid === 'addon-A' ? docs.A : (query.uuid === 'addon-B' ? docs.B : null)
        )
    }));
    AddonConfig.updateOne.mockImplementation(async (filtro, aggiornamento) => {
        const doc = filtro.uuid === 'addon-A' ? docs.A : docs.B;
        const set = aggiornamento.$set || {};
        if (set.profiles) doc.profiles = set.profiles;
        for (const [chiave, valore] of Object.entries(set)) {
            if (chiave.startsWith('config.')) doc.config[chiave.slice('config.'.length)] = valore;
        }
        return { matchedCount: 1 };
    });
});

describe('GET /api/profilo/profili', () => {
    it('elenca i profili dell\'account con tipo e chi è attivo', async () => {
        const res = await request('GET', '/api/profilo/profili');

        expect(res.status).toBe(200);
        expect(res.body.attivo).toBe('pA1');
        expect(res.body.profili.map(p => [p.id, p.tipo, p.attivo])).toEqual([
            ['pA1', 'generale', true],
            ['pA2', 'bambini', false]
        ]);
    });
});

describe('POST /api/profilo/profili', () => {
    it('crea un profilo nuovo con id opaco (nanoid), senza attivarlo', async () => {
        const res = await request('POST', '/api/profilo/profili', { nome: 'Anime', tipo: 'anime', emoji: '🌸' });

        expect(res.status).toBe(200);
        expect(res.body.profilo.id).toBeTruthy();
        expect(res.body.profilo.id).not.toBe('global');
        expect(res.body.profilo.id).not.toMatch(/^modo_/);
        expect(res.body.profilo).toMatchObject({ name: 'Anime', tipo: 'anime', emoji: '🌸' });
        expect(docs.A.profiles).toHaveLength(3);
        // il nuovo profilo non ruba l'attivazione
        expect(docs.A.config.activeProfileId).toBe('pA1');
    });

    it('un tipo sconosciuto è 400 richiesta_non_valida (nessun default muto)', async () => {
        const res = await request('POST', '/api/profilo/profili', { nome: 'X', tipo: 'film' });

        expect(res.status).toBe(400);
        expect(res.body.error.code).toBe('richiesta_non_valida');
        expect(AddonConfig.updateOne).not.toHaveBeenCalled();
    });

    it('un nome mancante è 400', async () => {
        const res = await request('POST', '/api/profilo/profili', { tipo: 'anime' });
        expect(res.status).toBe(400);
        expect(AddonConfig.updateOne).not.toHaveBeenCalled();
    });
});

describe('PATCH /api/profilo/profili/:profileId', () => {
    it('rinomina un profilo senza toccare il tipo', async () => {
        const res = await request('PATCH', '/api/profilo/profili/pA2', { nome: 'Piccoli' });

        expect(res.status).toBe(200);
        expect(docs.A.profiles.find(p => p.id === 'pA2')).toMatchObject({ name: 'Piccoli', tipo: 'bambini' });
    });

    it('cambia il tipo (è modificabile) e bumpa il manifest', async () => {
        const res = await request('PATCH', '/api/profilo/profili/pA2', { tipo: 'anime' });

        expect(res.status).toBe(200);
        expect(docs.A.profiles.find(p => p.id === 'pA2').tipo).toBe('anime');
        expect(res.body.manifestChanged).toBe(true);
        expect(docs.A.config.configVersion).not.toBe('v1');
    });

    it('un tipo invalido è 400 e non scrive', async () => {
        const res = await request('PATCH', '/api/profilo/profili/pA2', { tipo: 'serie' });

        expect(res.status).toBe(400);
        expect(res.body.error.code).toBe('richiesta_non_valida');
        expect(docs.A.profiles.find(p => p.id === 'pA2').tipo).toBe('bambini');
    });

    it('un corpo senza campi è 400', async () => {
        const res = await request('PATCH', '/api/profilo/profili/pA2', {});
        expect(res.status).toBe(400);
    });
});

describe('Proprietà verificata: A non tocca i profili di B', () => {
    it('rinominare un profilo di un altro account è 404', async () => {
        const res = await request('PATCH', '/api/profilo/profili/pB1', { nome: 'Rubato' });
        expect(res.status).toBe(404);
        expect(res.body.error.code).toBe('non_trovato');
        expect(docs.B.profiles[0].name).toBe('Generale');
    });

    it('eliminare o attivare un profilo di un altro account è 404', async () => {
        const elimina = await request('DELETE', '/api/profilo/profili/pB1');
        expect(elimina.status).toBe(404);

        const attiva = await request('POST', '/api/profilo/profili/pB1/attiva');
        expect(attiva.status).toBe(404);
        expect(docs.B.config.activeProfileId).toBe('pB1');
    });
});

describe('DELETE /api/profilo/profili/:profileId', () => {
    it('elimina un profilo e, se era l\'attivo, passa al primo rimasto', async () => {
        const res = await request('DELETE', '/api/profilo/profili/pA1');

        expect(res.status).toBe(200);
        expect(docs.A.profiles.map(p => p.id)).toEqual(['pA2']);
        expect(docs.A.config.activeProfileId).toBe('pA2');
    });

    it('l\'ultimo profilo non si elimina: 400 dichiarato', async () => {
        const res = await request('DELETE', '/api/profilo/profili/pB1', null, cookieB);

        expect(res.status).toBe(400);
        expect(res.body.error.code).toBe('richiesta_non_valida');
        expect(docs.B.profiles).toHaveLength(1);
    });

    it('eliminare un profilo che non esiste è 404', async () => {
        const res = await request('DELETE', '/api/profilo/profili/non-esiste');
        expect(res.status).toBe(404);
    });
});

describe('POST /api/profilo/profili/:profileId/attiva', () => {
    it('attiva il profilo e riscrive config.activeProfileId', async () => {
        const res = await request('POST', '/api/profilo/profili/pA2/attiva');

        expect(res.status).toBe(200);
        expect(res.body.attivo).toBe('pA2');
        expect(docs.A.config.activeProfileId).toBe('pA2');
    });

    it('riattivare lo stesso profilo non riscrive nulla: impronta e versione restano', async () => {
        // Il primo salvataggio allinea l'impronta persistita allo stato effettivo (in questo
        // documento di prova era un valore vecchio); dal secondo in poi nulla si muove.
        await request('POST', '/api/profilo/profili/pA2/attiva');
        const versioneDopoPrimo = docs.A.config.configVersion;

        const res = await request('POST', '/api/profilo/profili/pA2/attiva');
        expect(res.status).toBe(200);
        expect(res.body.manifestChanged).toBe(false);
        expect(docs.A.config.configVersion).toBe(versioneDopoPrimo);
    });
});
