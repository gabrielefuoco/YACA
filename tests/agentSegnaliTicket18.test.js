/**
 * Ticket 18 — i fatti dell'agente: segnali, etichetta, regola del più forte.
 *
 * Cosa MISURA questo file (una riga per gruppo di casi):
 * - `POST /signals` scrive un fatto nella cronologia del profilo con `source: 'agent'`, e quel
 *   fatto si vede fra i semi (`semiDi`) e nella cronologia (`cronologiaDi`) del profilo;
 * - il medium lo dichiara l'indice (una serie non finisce fra i film) e senza `at` il segnale
 *   resta senza data: nessuna età inventata;
 * - la validazione rifiuta `tipo`/`tmdbId`/`at` non validi con `richiesta_non_valida` e non
 *   scrive nulla;
 * - una sincronizzazione Stremio successiva NON cancella il segnale dell'agente, e sullo stesso
 *   titolo il tipo del seme è il segnale più forte (vince l'agente se è più forte, vince
 *   Stremio se lo è);
 * - `DELETE /signals` toglie solo il segnale dell'agente (quelli di Stremio restano) e, se il
 *   documento l'aveva creato l'agente, toglie anche quello: il titolo non risorge come `watched`;
 * - isolamento: profilo di un altro account ⇒ 404 `non_trovato`; `AGENT_API` spento ⇒ 404;
 *   senza Bearer ⇒ 401;
 * - (ticket 22) ogni seme dichiara la sua SORGENTE (`agent` | `stremio` | `manuale`), presa dal
 *   segnale più forte — lo stesso che dà tipo e peso — e la scala di precedenza è definita una
 *   volta sola in `src/library/signals.js`.
 *
 * La libreria è quella VERA (`src/library`) su un `WatchHistory` in memoria: il test misura il
 * giro completo rotta → libreria → semi, non un mock del modulo.
 */
const http = require('http');
const express = require('express');
const cookieParser = require('cookie-parser');
const crypto = require('crypto');

const PROFILI = {
    'utente-a': [
        { id: 'p_a', name: 'Casa', tipo: 'generale' },
        { id: 'p_a2', name: 'Bimbi', tipo: 'bambini' }
    ],
    'utente-b': [
        { id: 'p_b', name: 'Altrui', tipo: 'generale' }
    ]
};

// La cronologia in memoria: `WatchHistory` finto ma con la forma vera dei documenti
// (`owner`, `context`, `tmdbId`, `type`, `signals[]`, `lastWatchedAt`).
jest.mock('../src/library/models/WatchHistory', () => {
    const store = [];

    function clone(valore) {
        if (valore === null || valore === undefined) return valore;
        if (valore instanceof Date) return new Date(valore.getTime());
        if (Array.isArray(valore)) return valore.map(clone);
        if (typeof valore === 'object') {
            return Object.fromEntries(Object.entries(valore).map(([k, v]) => [k, clone(v)]));
        }
        return valore;
    }

    function match(doc, filtro = {}) {
        for (const [chiave, atteso] of Object.entries(filtro)) {
            if (atteso && typeof atteso === 'object' && !(atteso instanceof Date) && !Array.isArray(atteso)) {
                if ('$in' in atteso && !atteso.$in.some(v => String(v) === String(doc[chiave]))) return false;
                if ('$ne' in atteso && String(doc[chiave]) === String(atteso.$ne)) return false;
                continue;
            }
            if (String(doc[chiave]) !== String(atteso)) return false;
        }
        return true;
    }

    function applica(doc, update = {}) {
        const prossimo = { ...doc, ...(update.$set || {}) };
        for (const [chiave, valore] of Object.entries(update.$max || {})) {
            prossimo[chiave] = Math.max(Number(prossimo[chiave] ?? 0), Number(valore));
        }
        return prossimo;
    }

    function scrivi(filtro, update = {}, options = {}) {
        const idx = store.findIndex(d => match(d, filtro));
        if (idx >= 0) {
            store[idx] = { ...applica(store[idx], update), updatedAt: new Date() };
            return { matchedCount: 1, modifiedCount: 1 };
        }
        if (options.upsert) {
            const inserito = {
                ...filtro,
                ...(update.$setOnInsert || {}),
                ...applica({}, update),
                createdAt: new Date(),
                updatedAt: new Date()
            };
            store.push(inserito);
            return { upsertedCount: 1 };
        }
        return { matchedCount: 0, modifiedCount: 0 };
    }

    const model = {
        __store: store,
        __reset() { store.length = 0; },
        db: { readyState: 1 },
        findOne(filtro) {
            return { lean: async () => clone(store.find(d => match(d, filtro)) || null) };
        },
        find(filtro = {}) {
            const righe = () => store.filter(d => match(d, filtro)).map(clone);
            const catena = {
                sort() { return catena; },
                limit() { return catena; },
                lean: async () => righe()
            };
            return catena;
        },
        updateOne: async (filtro, update, options) => scrivi(filtro, update, options),
        deleteOne: async (filtro) => {
            const idx = store.findIndex(d => match(d, filtro));
            if (idx >= 0) store.splice(idx, 1);
            return { deletedCount: idx >= 0 ? 1 : 0 };
        },
        bulkWrite: async (ops = []) => {
            for (const op of ops) {
                if (op && op.updateOne) scrivi(op.updateOne.filter, op.updateOne.update, op.updateOne);
            }
            return { ok: 1 };
        }
    };
    model.getModel = () => model;
    return model;
});

jest.mock('../src/library/models/UserLibraryItem', () => {
    const model = { find: () => ({ lean: async () => [] }) };
    model.getModel = () => model;
    return model;
});

jest.mock('../src/profile', () => ({
    profiliDi: jest.fn(async (userId) => PROFILI[userId] || []),
    contestoDi: jest.fn(async ({ userId } = {}) => ({
        userId,
        profileId: (PROFILI[userId] || [])[0]?.id || null
    })),
    risolviProfiloAttivo: jest.fn((input = {}) => input.requested
        || (input.profiles && input.profiles[0]?.id)
        || 'p_a')
}));

jest.mock('../src/configurazione', () => ({
    accountDi: jest.fn(async (userId) => (PROFILI[userId] ? { userId, addonUuid: `uuid-${userId}` } : null)),
    accountPerAddonUuid: jest.fn(async () => null),
    trovaAccountPerEmailOAuthKey: jest.fn(),
    // Le chiavi non servono qui: la libreria le importa (traktFetchers) al caricamento.
    chiaveGlobale: jest.fn(() => 'chiave-finta'),
    chiaveEffettiva: jest.fn(() => ({ chiave: 'chiave-finta', motivo: null }))
}));

jest.mock('../src/models/AddonConfig', () => ({
    findOne: jest.fn(({ uuid } = {}) => {
        const userId = String(uuid || '').replace(/^uuid-/, '');
        return {
            lean: async () => ({
                uuid,
                config: { activeProfileId: (PROFILI[userId] || [])[0]?.id || null },
                profiles: PROFILI[userId] || []
            })
        };
    }),
    updateOne: jest.fn(async () => ({ modifiedCount: 1 }))
}));

jest.mock('../src/models/TasteProfile', () => ({
    findOne: jest.fn(async () => null),
    updateOne: jest.fn(async () => ({ modifiedCount: 1 }))
}));

jest.mock('../src/models/AgentToken', () => ({
    findOne: jest.fn(),
    create: jest.fn(),
    updateOne: jest.fn(async () => ({ modifiedCount: 1 }))
}));

jest.mock('../src/api/auth/index', () => ({ getJwtSecret: () => 'segreto-test-segnali' }));

jest.mock('../src/clients/graphClient', () => ({
    scaffali: jest.fn(),
    getGraphHealthVersionsCached: jest.fn(() => null)
}));

jest.mock('../src/indice', () => ({
    getById: jest.fn(async (id, type) => {
        const n = Number(id);
        if (n === 1396 && type === 'tv') return { id: n, name: 'Serie 1396' };
        if (n === 550 && type === 'movie') return { id: n, title: 'Film 550' };
        // Caso reale (TMDB id condiviso): 1420 esiste sia come film sia come serie.
        if (n === 1420 && type === 'movie') return { id: n, title: 'Breakfast on Pluto' };
        if (n === 1420 && type === 'tv') return { id: n, name: 'New Girl' };
        return null;
    }),
    resolveImdbIds: jest.fn(async () => ({}))
}));

const library = require('../src/library');
const ProfileBuilder = require('../src/profile/ProfileBuilder');
const AgentToken = require('../src/models/AgentToken');
const WatchHistory = require('../src/library/models/WatchHistory');
const agenteRouter = require('../src/api/agent');

const sha256 = (valore) => crypto.createHash('sha256').update(valore).digest('hex');
const TOKEN_A = 'token-segnali-utente-a';
const TOKEN_B = 'token-segnali-utente-b';

let server;
let port;
let envPrima;

function richiesta(method, path, { body = null, bearer = TOKEN_A } = {}) {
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

const postSegnale = (body, opts = {}) => richiesta('POST', '/api/agent/v1/signals', { body, ...opts });
const deleteSegnale = (query, opts = {}) => richiesta('DELETE', `/api/agent/v1/signals?${query}`, opts);

const semi = (profileId, medium = 'movie', userId = 'utente-a') =>
    library.semiDi({ userId, profileId, medium });

beforeAll(async () => {
    envPrima = process.env.AGENT_API;
    const app = express();
    app.use(express.json());
    app.use(cookieParser());
    app.use('/api/agent/v1', agenteRouter);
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

    const tokens = new Map([
        [sha256(TOKEN_A), { tokenHash: sha256(TOKEN_A), userId: 'utente-a', revokedAt: null, lastUsedAt: new Date() }],
        [sha256(TOKEN_B), { tokenHash: sha256(TOKEN_B), userId: 'utente-b', revokedAt: null, lastUsedAt: new Date() }]
    ]);
    AgentToken.findOne.mockImplementation((filtro) => ({
        lean: async () => tokens.get(filtro.tokenHash) || null
    }));
});

describe('Ticket 18 — il segnale dell\'agente è un fatto della libreria', () => {
    test('POST /signals scrive con source: agent, e il seme si vede in semiDi e cronologiaDi', async () => {
        const risposta = await postSegnale({
            profileId: 'p_a',
            tmdbId: 550,
            tipo: 'loved',
            at: '2026-12-01T10:00:00.000Z'
        });

        expect(risposta.status).toBe(200);
        expect(risposta.body).toMatchObject({
            profileId: 'p_a',
            tmdbId: 550,
            tipo: 'loved',
            source: 'agent'
        });
        expect(risposta.body.at).toBe('2026-12-01T10:00:00.000Z');

        const esito = await semi('p_a', 'movie');
        expect(esito.tipi.get('550')).toBe('loved');
        expect(esito.seeds.get('550')).toBe(library.SEED_SIGNAL_WEIGHTS.loved);
        expect(esito.counts.loved).toBe(1);

        const cronologia = await library.cronologiaDi({ userId: 'utente-a', profileId: 'p_a' });
        expect(cronologia).toHaveLength(1);
        expect(cronologia[0].signals).toHaveLength(1);
        expect(cronologia[0].signals[0]).toMatchObject({ type: 'loved', source: 'agent' });
        expect(new Date(cronologia[0].signals[0].at).toISOString()).toBe('2026-12-01T10:00:00.000Z');

        // Il fatto è del PROFILO: l'altro profilo dello stesso account non lo vede.
        const altro = await semi('p_a2', 'movie');
        expect(altro.seeds.has('550')).toBe(false);
    });

    test('il medium lo dichiara l\'indice, e senza `at` il segnale resta senza data', async () => {
        const serie = await postSegnale({ profileId: 'p_a', tmdbId: 1396, tipo: 'watched' });
        expect(serie.status).toBe(200);
        expect(serie.body.at).toBeNull();

        const series = await semi('p_a', 'series');
        expect(series.seeds.has('1396')).toBe(true);
        expect(series.tipi.get('1396')).toBe('watched');
        const movies = await semi('p_a', 'movie');
        expect(movies.seeds.has('1396')).toBe(false);

        // Nessuna età inventata: `ultimaVisione` non ha una data perché nessuno l'ha dichiarata,
        // e il peso sta al minimo (0.20), non a 1.0 come se fosse stato guardato oggi.
        expect(series.ultimaVisione.has('1396')).toBe(false);
        expect(series.seeds.get('1396')).toBeCloseTo(0.2, 4);

        // Un `watched` con data recente pesa di più di uno senza data.
        const recente = new Date(Date.now() - 2 * 86400000).toISOString();
        await postSegnale({ profileId: 'p_a', tmdbId: 550, tipo: 'watched', at: recente });
        const movieRecente = await semi('p_a', 'movie');
        expect(movieRecente.seeds.get('550')).toBeGreaterThan(series.seeds.get('1396'));

        // Senza `profileId` si scrive sul profilo ATTIVO dell'account (qui il primo).
        const senzaProfilo = await postSegnale({ tmdbId: 550, tipo: 'liked' });
        expect(senzaProfilo.status).toBe(200);
        expect(senzaProfilo.body.profileId).toBe('p_a');
    });

    test('la validazione rifiuta tipo/tmdbId/at non validi con richiesta_non_valida e non scrive nulla', async () => {
        const casi = [
            [{ profileId: 'p_a', tmdbId: 550, tipo: 'library' }, 'tipo fuori dai quattro'],
            [{ profileId: 'p_a', tmdbId: 550 }, 'tipo assente'],
            [{ profileId: 'p_a', tmdbId: 'abc', tipo: 'loved' }, 'tmdbId non numerico'],
            [{ profileId: 'p_a', tmdbId: -5, tipo: 'loved' }, 'tmdbId negativo'],
            [{ profileId: 'p_a', tmdbId: 550, tipo: 'loved', at: 'ieri' }, 'at non ISO']
        ];
        for (const [corpo, perche] of casi) {
            const risposta = await postSegnale(corpo);
            expect([risposta.status, perche]).toEqual([400, perche]);
            expect(risposta.body.error.code).toBe('richiesta_non_valida');
        }
        expect(WatchHistory.__store).toHaveLength(0);

        const cancellazione = await deleteSegnale('tmdbId=550&tipo=library&profileId=p_a');
        expect(cancellazione.status).toBe(400);
        expect(cancellazione.body.error.code).toBe('richiesta_non_valida');
    });

    test('isolamento: profilo di un altro account ⇒ 404, AGENT_API spento ⇒ 404, senza Bearer ⇒ 401', async () => {
        const altrui = await postSegnale({ profileId: 'p_b', tmdbId: 550, tipo: 'loved' }, { bearer: TOKEN_A });
        expect(altrui.status).toBe(404);
        expect(altrui.body.error.code).toBe('non_trovato');
        expect(WatchHistory.__store).toHaveLength(0);

        const inesistente = await postSegnale({ profileId: 'p_fantasma', tmdbId: 550, tipo: 'loved' });
        expect(inesistente.status).toBe(404);
        expect(inesistente.body.error.code).toBe('non_trovato');

        const altruiDelete = await deleteSegnale('tmdbId=550&tipo=loved&profileId=p_b');
        expect(altruiDelete.status).toBe(404);

        process.env.AGENT_API = 'off';
        const spento = await postSegnale({ profileId: 'p_a', tmdbId: 550, tipo: 'loved' });
        expect(spento.status).toBe(404);
        expect(spento.body.error.code).toBe('non_trovato');
        const spentoDelete = await deleteSegnale('tmdbId=550&tipo=loved&profileId=p_a');
        expect(spentoDelete.status).toBe(404);
        process.env.AGENT_API = 'on';

        const senzaBearer = await postSegnale({ profileId: 'p_a', tmdbId: 550, tipo: 'loved' }, { bearer: null });
        expect(senzaBearer.status).toBe(401);
        expect(senzaBearer.body.error.code).toBe('non_autenticato');
        expect(WatchHistory.__store).toHaveLength(0);
    });
});

describe('Ticket 18 — conflitto con la sincronizzazione: vince il più forte, e il segnale dell\'agente resta', () => {
    const syncStremio = (stremioData) => ProfileBuilder.syncStremioData('utente-a', stremioData, 'p_a');

    test('una sync Stremio successiva non cancella il segnale dell\'agente', async () => {
        await postSegnale({ profileId: 'p_a', tmdbId: 550, tipo: 'liked', at: '2026-12-01T10:00:00.000Z' });

        await syncStremio({
            library: [{ id: '550', type: 'movie', state: { lastWatched: '2026-12-10T10:00:00.000Z', timesWatched: 1 } }]
        });

        const doc = WatchHistory.__store.find(d => d.profileId === undefined && d.context === 'p_a' && Number(d.tmdbId) === 550);
        const segnali = doc.signals;
        expect(segnali.some(s => s.source === 'agent' && s.type === 'liked')).toBe(true);
        expect(segnali.some(s => s.source === 'stremio' && s.type === 'watched')).toBe(true);

        // Sullo stesso titolo il seme vale il segnale più forte: `liked` (agente) > `watched` (Stremio).
        const esito = await semi('p_a', 'movie');
        expect(esito.tipi.get('550')).toBe('liked');

        // Il fan-out della sync ha scritto anche all'altro profilo, ma SENZA il segnale dell'agente.
        const altro = WatchHistory.__store.find(d => d.context === 'p_a2' && Number(d.tmdbId) === 550);
        expect(altro).toBeDefined();
        expect(altro.signals.some(s => s.source === 'agent')).toBe(false);
    });

    test('un segnale dell\'agente più debole non scavalca quello più forte di Stremio', async () => {
        await postSegnale({ profileId: 'p_a', tmdbId: 550, tipo: 'watched', at: '2026-12-01T10:00:00.000Z' });

        await syncStremio({ loved: [{ id: '550', type: 'movie' }] });

        const esito = await semi('p_a', 'movie');
        expect(esito.tipi.get('550')).toBe('loved');
        // Il fatto scritto dall'agente resta scritto (e disfabile): è la forza a decidere il seme.
        const doc = WatchHistory.__store.find(d => d.context === 'p_a' && Number(d.tmdbId) === 550);
        expect(doc.signals.some(s => s.source === 'agent' && s.type === 'watched')).toBe(true);
    });

    test('lo stesso agente non può abbassare il proprio segnale', async () => {
        await postSegnale({ profileId: 'p_a', tmdbId: 550, tipo: 'loved', at: '2026-12-01T10:00:00.000Z' });
        await postSegnale({ profileId: 'p_a', tmdbId: 550, tipo: 'watched', at: '2026-12-02T10:00:00.000Z' });

        const doc = WatchHistory.__store.find(d => d.context === 'p_a' && Number(d.tmdbId) === 550);
        expect(doc.signals.filter(s => s.source === 'agent').map(s => s.type)).toEqual(['loved']);
        const esito = await semi('p_a', 'movie');
        expect(esito.tipi.get('550')).toBe('loved');
    });
});

describe('Ticket 18 — DELETE toglie il segnale dell\'agente, e solo quello', () => {
    test('toglie il segnale dell\'agente e lascia quelli di Stremio', async () => {
        await postSegnale({ profileId: 'p_a', tmdbId: 550, tipo: 'liked', at: '2026-12-01T10:00:00.000Z' });
        await ProfileBuilder.syncStremioData('utente-a', {
            library: [{ id: '550', type: 'movie', state: { lastWatched: '2026-12-10T10:00:00.000Z', timesWatched: 1 } }]
        }, 'p_a');

        const risposta = await deleteSegnale('tmdbId=550&tipo=liked&profileId=p_a');
        expect(risposta.status).toBe(200);
        expect(risposta.body).toMatchObject({ tmdbId: 550, tipo: 'liked', rimosso: true });

        const doc = WatchHistory.__store.find(d => d.context === 'p_a' && Number(d.tmdbId) === 550);
        expect(doc.signals.some(s => s.source === 'agent')).toBe(false);
        expect(doc.signals.some(s => s.source === 'stremio' && s.type === 'watched')).toBe(true);

        const esito = await semi('p_a', 'movie');
        expect(esito.tipi.get('550')).toBe('watched');

        const seconda = await deleteSegnale('tmdbId=550&tipo=liked&profileId=p_a');
        expect(seconda.status).toBe(200);
        expect(seconda.body.rimosso).toBe(false);
    });

    test('se il titolo l\'aveva creato l\'agente, il documento sparisce: non risorge come `watched`', async () => {
        await postSegnale({ profileId: 'p_a', tmdbId: 550, tipo: 'liked' });
        expect((await semi('p_a', 'movie')).seeds.has('550')).toBe(true);

        const risposta = await deleteSegnale('tmdbId=550&tipo=liked&profileId=p_a');
        expect(risposta.body.rimosso).toBe(true);

        expect(WatchHistory.__store.filter(d => Number(d.tmdbId) === 550)).toHaveLength(0);
        const esito = await semi('p_a', 'movie');
        expect(esito.seeds.has('550')).toBe(false);
        expect(esito.counts.watched).toBe(0);
    });

    test('un segnale solo di Stremio non si cancella da qui', async () => {
        await ProfileBuilder.syncStremioData('utente-a', {
            library: [{ id: '550', type: 'movie', state: { lastWatched: '2026-12-10T10:00:00.000Z', timesWatched: 2 } }]
        }, 'p_a');

        const risposta = await deleteSegnale('tmdbId=550&tipo=watched&profileId=p_a');
        expect(risposta.status).toBe(200);
        expect(risposta.body.rimosso).toBe(false);

        const esito = await semi('p_a', 'movie');
        expect(esito.tipi.get('550')).toBe('watched');
        expect(esito.plays.get('550')).toBe(2);
    });
});

describe('Ticket 22 — la sorgente del seme nelle letture, e una scala di precedenza sola', () => {
    const syncStremio = (stremioData) => ProfileBuilder.syncStremioData('utente-a', stremioData, 'p_a');

    test('un seme scritto dall\'agente si legge con sorgente agent; uno di Stremio con stremio', async () => {
        await postSegnale({ profileId: 'p_a', tmdbId: 550, tipo: 'loved', at: '2026-12-01T10:00:00.000Z' });
        await syncStremio({
            library: [{ id: '13', type: 'movie', state: { lastWatched: '2026-12-10T10:00:00.000Z', timesWatched: 1 } }]
        });

        const esito = await semi('p_a', 'movie');
        expect(esito.tipi.get('550')).toBe('loved');
        expect(esito.sorgenti.get('550')).toBe('agent');
        expect(esito.tipi.get('13')).toBe('watched');
        expect(esito.sorgenti.get('13')).toBe('stremio');
    });

    test('la sorgente segue il segnale più forte: vince il tipo, vince la sua provenienza', async () => {
        // Agente `liked` (3) contro Stremio `watched` (2): il seme è liked, e la sorgente è l'agente.
        await postSegnale({ profileId: 'p_a', tmdbId: 550, tipo: 'liked', at: '2026-12-01T10:00:00.000Z' });
        await syncStremio({
            library: [{ id: '550', type: 'movie', state: { lastWatched: '2026-12-10T10:00:00.000Z', timesWatched: 1 } }]
        });
        let esito = await semi('p_a', 'movie');
        expect(esito.tipi.get('550')).toBe('liked');
        expect(esito.sorgenti.get('550')).toBe('agent');

        // Agente `watched` (2) contro Stremio `loved` (4): il seme è loved, e la sorgente è Stremio.
        WatchHistory.__reset();
        await postSegnale({ profileId: 'p_a', tmdbId: 603, tipo: 'watched', at: '2026-12-01T10:00:00.000Z' });
        await syncStremio({ loved: [{ id: '603', type: 'movie' }] });
        esito = await semi('p_a', 'movie');
        expect(esito.tipi.get('603')).toBe('loved');
        expect(esito.sorgenti.get('603')).toBe('stremio');
    });

    test('una sorgente non riconosciuta (o `manual`) si dichiara manuale, non si attribuisce a Stremio', async () => {
        const adesso = new Date('2026-12-01T10:00:00.000Z');
        WatchHistory.__store.push(
            {
                owner: 'utente-a',
                context: 'p_a',
                tmdbId: 550,
                type: 'movie',
                signals: [{ type: 'liked', source: 'manual', at: adesso }],
                lastWatchedAt: adesso,
                createdAt: adesso
            },
            {
                owner: 'utente-a',
                context: 'p_a',
                tmdbId: 603,
                type: 'movie',
                // Documento vecchio: nessun segnale, la sorgente è quella del documento (`trakt`).
                signals: [],
                source: 'trakt',
                lastWatchedAt: adesso,
                createdAt: adesso
            }
        );

        const esito = await semi('p_a', 'movie');
        expect(esito.tipi.get('550')).toBe('liked');
        expect(esito.sorgenti.get('550')).toBe('manuale');
        expect(esito.tipi.get('603')).toBe('watched');
        expect(esito.sorgenti.get('603')).toBe('manuale');
        expect(library.etichettaSorgente('stremio')).toBe('stremio');
        expect(library.etichettaSorgente('agent')).toBe('agent');
        expect(library.etichettaSorgente(undefined)).toBe('manuale');
    });

    test('la scala di precedenza è definita una volta sola, nella libreria', () => {
        const fs = require('fs');
        const path = require('path');
        const radice = path.join(__dirname, '..', 'src');
        const sorgenti = [];
        (function cammina(dir) {
            for (const voce of fs.readdirSync(dir, { withFileTypes: true })) {
                const pieno = path.join(dir, voce.name);
                if (voce.isDirectory()) cammina(pieno);
                else if (voce.name.endsWith('.js')) sorgenti.push(pieno);
            }
        })(radice);

        // La scala si riconosce da `negative: 0`, che i pesi dei semi (`SEED_SIGNAL_WEIGHTS`)
        // non hanno: senza quel campo la ricerca pescherebbe anche i pesi.
        const conLaScala = sorgenti
            .filter(f => /loved:\s*4[^{}]*liked:\s*3[^{}]*negative:\s*0/.test(fs.readFileSync(f, 'utf8')))
            .map(f => path.relative(path.join(__dirname, '..'), f).replace(/\\/g, '/'));
        expect(conLaScala).toEqual(['src/library/signals.js']);

        // Il vecchio nome (la copia in ProfileBuilder) non esiste più da nessuna parte.
        const conIlVecchioNome = sorgenti.filter(f => fs.readFileSync(f, 'utf8').includes('STREMIO_SIGNAL_PRECEDENCE'));
        expect(conIlVecchioNome).toEqual([]);
        expect(library.PRECEDENZA_SEGNALE).toEqual({ loved: 4, liked: 3, watched: 2, library: 1, negative: 0 });
    });
});

describe('Ticket 06 — /signals accetta seme tipizzato (tv:1420 / medium esplicito)', () => {
    test('tv:1420 crea il documento con type tv anche se esiste il film 1420 nell\'indice', async () => {
        const risposta = await postSegnale({
            profileId: 'p_a',
            tmdbId: 'tv:1420',
            tipo: 'loved',
            at: '2026-12-20T18:30:00.000Z'
        });

        expect(risposta.status).toBe(200);
        expect(risposta.body).toMatchObject({ profileId: 'p_a', tmdbId: 1420, tipo: 'loved', source: 'agent' });

        expect(WatchHistory.__store).toHaveLength(1);
        expect(WatchHistory.__store[0].type).toBe('tv');

        const series = await semi('p_a', 'series');
        const movies = await semi('p_a', 'movie');
        expect(series.tipi.get('1420')).toBe('loved');
        expect(movies.seeds.has('1420')).toBe(false);
    });

    test('medium esplicito series crea un documento distinto senza sovrascrivere movie:1420', async () => {
        WatchHistory.__store.push({
            owner: 'utente-a',
            context: 'p_a',
            tmdbId: 1420,
            type: 'movie',
            source: 'agent',
            signals: [{ type: 'watched', source: 'agent', at: new Date('2026-12-01T10:00:00.000Z') }],
            lastWatchedAt: new Date('2026-12-01T10:00:00.000Z'),
            createdAt: new Date('2026-12-01T10:00:00.000Z')
        });

        const risposta = await postSegnale({
            profileId: 'p_a',
            tmdbId: 1420,
            medium: 'series',
            tipo: 'loved'
        });

        expect(risposta.status).toBe(200);
        expect(WatchHistory.__store).toHaveLength(2);
        expect(WatchHistory.__store.find(d => d.type === 'movie')).toBeDefined();
        expect(WatchHistory.__store.find(d => d.type === 'tv')).toBeDefined();
        expect((await semi('p_a', 'movie')).tipi.get('1420')).toBe('watched');
        expect((await semi('p_a', 'series')).tipi.get('1420')).toBe('loved');
    });

    test('chiave tipizzata inesistente in quel medium ⇒ 400 senza ripiego sull\'altro medium', async () => {
        // 550 esiste solo come film, non come serie.
        const risposta = await postSegnale({
            profileId: 'p_a',
            tmdbId: 'tv:550',
            tipo: 'liked'
        });

        expect(risposta.status).toBe(400);
        expect(risposta.body.error.code).toBe('richiesta_non_valida');
        expect(risposta.body.error.message).toContain('tv:550');
        expect(risposta.body.error.message).toContain('serie');
        expect(WatchHistory.__store).toHaveLength(0);
    });

    test('conflitto fra chiave tipizzata e medium esplicito, o formato errato ⇒ 400', async () => {
        const conflitto = await postSegnale({
            profileId: 'p_a',
            tmdbId: 'tv:1420',
            medium: 'movie',
            tipo: 'liked'
        });
        expect(conflitto.status).toBe(400);
        expect(conflitto.body.error.code).toBe('richiesta_non_valida');

        const malformato = await postSegnale({
            profileId: 'p_a',
            tmdbId: 'series:1420',
            tipo: 'liked'
        });
        expect(malformato.status).toBe(400);
        expect(malformato.body.error.code).toBe('richiesta_non_valida');
        expect(WatchHistory.__store).toHaveLength(0);
    });

    test('DELETE /signals con chiave tipizzata è coerente col medium del documento', async () => {
        await postSegnale({ profileId: 'p_a', tmdbId: 'tv:1420', tipo: 'loved' });

        // Medium opposto: non cancella il segnale della serie.
        const wrong = await deleteSegnale('tmdbId=movie:1420&tipo=loved&profileId=p_a');
        expect(wrong.status).toBe(200);
        expect(wrong.body.rimosso).toBe(false);
        expect(WatchHistory.__store).toHaveLength(1);

        // Medium giusto: rimuove il segnale e il documento creato dall'agente.
        const ok = await deleteSegnale('tmdbId=tv:1420&tipo=loved&profileId=p_a');
        expect(ok.status).toBe(200);
        expect(ok.body.rimosso).toBe(true);
        expect(WatchHistory.__store).toHaveLength(0);
    });
});

describe('Handoff v3 Ticket 07 — tmdbId numerico ambiguo ⇒ 400', () => {
    test('POST /signals con 1420 numerico (film e serie in indice) ⇒ 400 e nulla scritto', async () => {
        const resNum = await postSegnale({ profileId: 'p_a', tmdbId: 1420, tipo: 'loved' });
        expect(resNum.status).toBe(400);
        expect(resNum.body.error.code).toBe('richiesta_non_valida');
        expect(resNum.body.error.message).toContain('id ambiguo');
        expect(resNum.body.error.message).toContain('tv:1420');
        expect(resNum.body.error.message).toContain('movie:1420');

        const resStr = await postSegnale({ profileId: 'p_a', tmdbId: '1420', tipo: 'loved' });
        expect(resStr.status).toBe(400);
        expect(resStr.body.error.code).toBe('richiesta_non_valida');
        expect(WatchHistory.__store).toHaveLength(0);
    });

    test('POST /signals con id non ambiguo (solo film 550) continua a funzionare', async () => {
        const res = await postSegnale({ profileId: 'p_a', tmdbId: 550, tipo: 'liked' });
        expect(res.status).toBe(200);
        expect(WatchHistory.__store).toHaveLength(1);
        expect(WatchHistory.__store[0].type).toBe('movie');
    });

    test('POST /signals con chiave tipizzata tv:1420 o movie:1420 funziona anche su id ambiguo', async () => {
        const resTv = await postSegnale({ profileId: 'p_a', tmdbId: 'tv:1420', tipo: 'loved' });
        const resMovie = await postSegnale({ profileId: 'p_a', tmdbId: 'movie:1420', tipo: 'liked' });
        expect(resTv.status).toBe(200);
        expect(resMovie.status).toBe(200);
        expect(WatchHistory.__store).toHaveLength(2);
    });

    test('DELETE /signals con 1420 numerico ⇒ 400 e non cancella nessuno dei due documenti', async () => {
        await postSegnale({ profileId: 'p_a', tmdbId: 'tv:1420', tipo: 'loved' });
        await postSegnale({ profileId: 'p_a', tmdbId: 'movie:1420', tipo: 'loved' });

        const ambiguo = await deleteSegnale('tmdbId=1420&tipo=loved&profileId=p_a');
        expect(ambiguo.status).toBe(400);
        expect(ambiguo.body.error.code).toBe('richiesta_non_valida');
        expect(ambiguo.body.error.message).toContain('id ambiguo');
        expect(WatchHistory.__store).toHaveLength(2);

        const soloTv = await deleteSegnale('tmdbId=tv:1420&tipo=loved&profileId=p_a');
        expect(soloTv.status).toBe(200);
        expect(soloTv.body.rimosso).toBe(true);
        expect(WatchHistory.__store).toHaveLength(1);
        expect(WatchHistory.__store[0].type).toBe('movie');
    });
});
