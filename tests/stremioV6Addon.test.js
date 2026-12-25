/**
 * Handoff v6 §1 — Addon Stremio: lettura sanificata, installa/aggiorna YACA, gestione,
 * shrink guard, snapshot/ripristino, salute, rotte agente.
 *
 * Cosa MISURA questo file:
 * - `elencaAddon` non fa uscire MAI `transportUrl`/token: solo id, nome, versione, host,
 *   haConfig, abilitato, ordine, flags, più lo stato YACA (`versioneInstallata`,
 *   `versioneUltima`, `aggiornabile`);
 * - `installaOAggiornaYaca` costruisce il manifest in-process, installa se assente e
 *   aggiorna preservando posizione e URL installata se già presente;
 * - `installaAddonDaUrl` valida l'URL (SSRF: niente localhost/IP private), valida e sanifica
 *   il manifest, dedupe per URL, `dryRun` non scrive;
 * - `modificaAddon` abilita/disabilita (`flags.disabled`) e riordina;
 * - shrink guard: azzerare la collezione o lasciarne meno di metà ⇒ `409 addon_collezione_sospetta`
 *   senza `force`; con `force` passa;
 * - snapshot prima di ogni scrittura, `GET snapshot` senza `dati`, ripristino riporta la
 *   collezione allo stato salvato;
 * - errore 401/403 di Stremio ⇒ `502 stremio_credenziale_rifiutata` senza la chiave nel testo;
 * - rotta HTTP: risposta sanificata, nessun leak di URL/token nel JSON.
 */
const http = require('http');
const express = require('express');

const { stremioClient } = require('../src/stremio/client');
const axios = require('axios');

jest.mock('../src/stremio/client', () => ({
    stremioClient: { post: jest.fn(), get: jest.fn() },
    stremioLikesClient: { post: jest.fn(), get: jest.fn() }
}));

jest.mock('axios', () => ({ get: jest.fn() }));

// `richiedeSessione` vero (401 senza cookie/Bearer); l'identità del test arriva da `x-test-user`.
jest.mock('../src/api/middleware/sessione', () => {
    const actual = jest.requireActual('../src/api/middleware/sessione');
    return {
        ...actual,
        richiedeSessione: (req, res, next) => {
            if (req.headers['x-no-auth'] === '1') {
                return res.status(401).json({ error: { code: 'non_autenticato', message: 'Sessione assente o scaduta.' } });
            }
            req.utenteId = req.headers['x-test-user'] || 'utente-a';
            return next();
        }
    };
});

jest.mock('../src/stremio/snapshotStremio', () => {
    const store = [];
    let contatore = 0;
    function forma(doc) {
        return { id: doc.id, tipo: doc.tipo, scope: doc.scope, causa: doc.causa, creatoIl: doc.creatoIl, riepilogo: doc.riepilogo };
    }
    return {
        SNAPSHOT_MAX: 30,
        __store: store,
        creaSnapshot: jest.fn(async ({ owner, tipo, scope = null, causa = null, riepilogo = null, dati = null }) => {
            contatore += 1;
            const doc = {
                id: `snap_test${contatore}`,
                owner,
                tipo,
                scope,
                causa,
                creatoIl: new Date(Date.now() + contatore).toISOString(),
                riepilogo,
                dati
            };
            store.push(doc);
            return forma(doc);
        }),
        elencaSnapshot: jest.fn(async ({ owner, tipo = null }) => store
            .filter(d => d.owner === owner && (!tipo || d.tipo === tipo))
            .sort((a, b) => (a.creatoIl < b.creatoIl ? 1 : -1))
            .map(forma)),
        leggiSnapshot: jest.fn(async ({ owner, id }) => store.find(d => d.owner === owner && d.id === id) || null),
        formaSanificata: forma
    };
});

jest.mock('../src/stremio/manifest', () => ({
    VERSIONE_MANIFEST: '1.4.0',
    buildManifest: jest.fn((userConfig, _hostUrl, _handle) => ({
        id: 'org.stremio.yaca.catalog',
        name: 'YACA',
        version: `1.4.0+${userConfig.configVersion}`,
        types: ['movie', 'series'],
        resources: ['catalog', 'meta'],
        catalogs: []
    }))
}));

jest.mock('../src/stremio/shelvesResolver', () => ({
    resolveProfileShelves: jest.fn().mockResolvedValue([])
}));

jest.mock('../src/models/UserConfig', () => ({
    resolveUserConfig: jest.fn()
}));

jest.mock('../src/models/UserAccount', () => ({
    findOne: jest.fn()
}));

const UserConfig = require('../src/models/UserConfig');
const UserAccount = require('../src/models/UserAccount');
const addon = require('../src/stremio/gestioneAddon');
const snapshot = require('../src/stremio/snapshotStremio');
const { registraRotteStremio } = require('../src/api/agent/stremio');

const AUTH = 'chiave-stremio-segreta-123';
const UTENTE = 'utente-a';

// Backend Stremio finto: una collezione in memoria.
let collezione;

function rispostaAddon(id, name, version, url, extra = {}) {
    return {
        transportUrl: url,
        transportName: 'http',
        manifest: {
            id,
            name,
            version,
            types: ['movie'],
            resources: ['catalog'],
            ...(extra.manifest || {})
        },
        flags: { official: false, protected: false, ...(extra.flags || {}) }
    };
}

function backendFinto({ errore401 = false } = {}) {
    stremioClient.post.mockImplementation(async (percorso, corpo) => {
        if (errore401) {
            const err = new Error('Request failed with status code 401');
            err.response = { status: 401 };
            throw err;
        }
        if (percorso === '/api/addonCollectionGet') {
            return { data: { result: { addons: collezione ? JSON.parse(JSON.stringify(collezione)) : null } } };
        }
        if (percorso === '/api/addonCollectionSet') {
            collezione = JSON.parse(JSON.stringify(corpo.addons));
            return { data: { result: { success: true } } };
        }
        throw new Error(`endpoint inatteso: ${percorso}`);
    });
}

let server;
let port;

function richiesta(method, path, body = null, extraHeaders = {}) {
    return new Promise((resolve, reject) => {
        const payload = body ? JSON.stringify(body) : null;
        const headers = { ...extraHeaders };
        if (payload) {
            headers['Content-Type'] = 'application/json';
            headers['Content-Length'] = Buffer.byteLength(payload);
        }
        const req = http.request({ host: '127.0.0.1', port, path, method, headers }, (res) => {
            let data = '';
            res.on('data', c => { data += c; });
            res.on('end', () => {
                let parsed;
                try { parsed = JSON.parse(data); } catch (_e) { parsed = data; }
                resolve({ status: res.statusCode, body: parsed, raw: data });
            });
        });
        req.on('error', reject);
        if (payload) req.write(payload);
        req.end();
    });
}

beforeAll(async () => {
    const app = express();
    app.use(express.json());
    const router = express.Router();
    registraRotteStremio(router, { profiloDiAccount: jest.fn().mockResolvedValue({ id: 'global' }) });
    app.use('/api/agent/v1', router);
    server = http.createServer(app);
    await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
    port = server.address().port;
});

afterAll(async () => {
    await new Promise(resolve => server.close(resolve));
});

beforeEach(() => {
    jest.clearAllMocks();
    addon.dimenticaCache();
    snapshot.__store.length = 0;
    collezione = [
        rispostaAddon('org.stremio.debrid', 'Debrid', '1.0.0', `https://debrid.example/${AUTH}/manifest.json`),
        rispostaAddon('org.stremio.pubblico', 'Pubblico', '2.0.0', 'https://pubblico.example/manifest.json')
    ];
    backendFinto();

    UserConfig.resolveUserConfig.mockResolvedValue({
        userId: UTENTE,
        configVersion: 'v1',
        profiles: [{ id: 'global', name: 'Generale' }]
    });
    // Account reale: `hasStremio` può essere false/assente pur avendo `apiKeys.stremio`.
    UserAccount.findOne.mockImplementation(() => ({
        lean: jest.fn().mockResolvedValue({ userId: UTENTE, addonUuid: 'uuid-a', hasStremio: false, apiKeys: { stremio: AUTH } })
    }));
    axios.get.mockImplementation(async (url) => {
        if (url === 'https://nuovo.example/manifest.json') {
            return { data: { id: 'org.nuovo', name: 'Nuovo', version: '3.1.0', types: ['movie'], resources: ['catalog'], description: 'ok' } };
        }
        if (url === 'https://senza-id.example/manifest.json') {
            return { data: { name: 'Rotto' } };
        }
        throw Object.assign(new Error('404'), { response: { status: 404 } });
    });
});

describe('§1 Addon — lettura sanificata', () => {
    test('elencaAddon non espone URL/token e riporta lo stato YACA', async () => {
        collezione.push(rispostaAddon('org.stremio.yaca.catalog', 'YACA', '1.4.0+v1', 'https://yaca.example/utente-a/v1/manifest.json'));

        const esito = await addon.elencaAddon({ userId: UTENTE, authKey: AUTH });
        const serializzato = JSON.stringify(esito);

        expect(serializzato).not.toContain(AUTH);
        expect(serializzato).not.toContain('transportUrl');
        expect(serializzato).not.toContain('/manifest.json');
        expect(esito.addon).toHaveLength(3);
        expect(esito.addon[0]).toMatchObject({
            id: 'org.stremio.debrid',
            nome: 'Debrid',
            versione: '1.0.0',
            host: 'debrid.example',
            haConfig: true,
            abilitato: true,
            ordine: 0
        });
        expect(esito.addon[1]).toMatchObject({ host: 'pubblico.example', haConfig: false });
        expect(esito.yaca).toEqual({
            installato: true,
            versioneInstallata: '1.4.0+v1',
            versioneUltima: '1.4.0+v1',
            aggiornabile: false
        });
    });

    test('collezione corrotta (addons: null) ⇒ elenco vuoto con avviso, scrittura bloccata', async () => {
        collezione = null;
        const esito = await addon.elencaAddon({ userId: UTENTE, authKey: AUTH });
        expect(esito.collezioneCorrotta).toBe(true);
        expect(esito.addon).toEqual([]);

        await expect(addon.installaOAggiornaYaca({ userId: UTENTE, authKey: AUTH, hostUrl: 'https://yaca.example' }))
            .rejects.toMatchObject({ code: 'addon_collezione_sospetta', status: 409 });
    });
});

describe('§1 Addon — installa/aggiorna YACA', () => {
    test('installa YACA se assente (manifest in-process) e crea snapshot', async () => {
        const esito = await addon.installaOAggiornaYaca({ userId: UTENTE, authKey: AUTH, hostUrl: 'https://yaca.example' });

        expect(esito.azione).toBe('installato');
        expect(esito.versione).toBe('1.4.0+v1');
        expect(collezione).toHaveLength(3);
        const aggiunto = collezione[2];
        expect(aggiunto.manifest.id).toBe('org.stremio.yaca.catalog');
        expect(aggiunto.transportUrl).toBe('https://yaca.example/utente-a/v1/manifest.json');
        expect(snapshot.creaSnapshot).toHaveBeenCalledTimes(1);
        expect(esito.snapshot.id).toMatch(/^snap_/);
    });

    test('aggiorna YACA preservando posizione e URL installata', async () => {
        collezione[1] = rispostaAddon('org.stremio.yaca.catalog', 'YACA', '1.3.0+v0', 'https://vecchio.example/utente-a/manifest.json');

        const esito = await addon.installaOAggiornaYaca({ userId: UTENTE, authKey: AUTH, hostUrl: 'https://yaca.example' });

        expect(esito.azione).toBe('aggiornato');
        expect(esito.versionePrecedente).toBe('1.3.0+v0');
        expect(collezione).toHaveLength(2);
        expect(collezione[1].manifest.id).toBe('org.stremio.yaca.catalog');
        expect(collezione[1].manifest.version).toBe('1.4.0+v1');
        expect(collezione[1].transportUrl).toBe('https://vecchio.example/utente-a/manifest.json');
    });
});

describe('§1 Addon — installa da URL, aggiorna, modifica, rimuovi', () => {
    test('SSRF e manifest invalido sono rifiutati con 400', async () => {
        await expect(addon.installaAddonDaUrl({ userId: UTENTE, authKey: AUTH, url: 'http://127.0.0.1:7000/manifest.json' }))
            .rejects.toMatchObject({ code: 'richiesta_non_valida', status: 400 });
        await expect(addon.installaAddonDaUrl({ userId: UTENTE, authKey: AUTH, url: 'ftp://esempio.example/manifest.json' }))
            .rejects.toMatchObject({ code: 'richiesta_non_valida', status: 400 });
        await expect(addon.installaAddonDaUrl({ userId: UTENTE, authKey: AUTH, url: 'https://senza-id.example/manifest.json' }))
            .rejects.toMatchObject({ code: 'richiesta_non_valida', status: 400 });
        expect(axios.get.mock.calls.every(c => c[0] !== 'http://127.0.0.1:7000/manifest.json')).toBe(true);
    });

    test('dryRun mostra l\'anteprima senza scrivere né snapshot', async () => {
        const esito = await addon.installaAddonDaUrl({ userId: UTENTE, authKey: AUTH, url: 'https://nuovo.example/manifest.json', dryRun: true });
        expect(esito).toEqual({
            dryRun: true,
            anteprima: { id: 'org.nuovo', nome: 'Nuovo', versione: '3.1.0', giaInstallato: false, azione: 'installa', host: 'nuovo.example' }
        });
        expect(collezione).toHaveLength(2);
        expect(snapshot.creaSnapshot).not.toHaveBeenCalled();
    });

    test('installa un addon nuovo, dedupe per URL e manifest sanificato', async () => {
        const esito = await addon.installaAddonDaUrl({ userId: UTENTE, authKey: AUTH, url: 'https://nuovo.example/manifest.json' });
        expect(esito.anteprima.giaInstallato).toBe(false);
        expect(collezione).toHaveLength(3);
        expect(collezione[2].manifest).toMatchObject({ id: 'org.nuovo', name: 'Nuovo', version: '3.1.0' });

        const secondo = await addon.installaAddonDaUrl({ userId: UTENTE, authKey: AUTH, url: 'https://nuovo.example/manifest.json' });
        expect(secondo.anteprima.giaInstallato).toBe(true);
        expect(collezione).toHaveLength(3);
    });

    test('aggiorna il manifest di un addon riportando daVersione/aVersione', async () => {
        axios.get.mockResolvedValueOnce({ data: { id: 'org.stremio.pubblico', name: 'Pubblico', version: '2.5.0', types: ['movie'], resources: ['catalog'] } });
        const esito = await addon.aggiornaAddon({ userId: UTENTE, authKey: AUTH, id: 'org.stremio.pubblico' });
        expect(esito).toMatchObject({ daVersione: '2.0.0', aVersione: '2.5.0' });
        expect(collezione[1].manifest.version).toBe('2.5.0');
        expect(collezione[1].transportUrl).toBe('https://pubblico.example/manifest.json');
    });

    test('abilita/disabilita e riordina', async () => {
        const disabilitato = await addon.modificaAddon({ userId: UTENTE, authKey: AUTH, id: 'org.stremio.debrid', abilitato: false });
        expect(disabilitato.addon.abilitato).toBe(false);
        expect(collezione[0].flags.disabled).toBe(true);

        const riordinato = await addon.modificaAddon({ userId: UTENTE, authKey: AUTH, id: 'org.stremio.debrid', ordine: 1, abilitato: true });
        expect(riordinato.addon).toMatchObject({ id: 'org.stremio.debrid', ordine: 1, abilitato: true });
        expect(collezione[1].manifest.id).toBe('org.stremio.debrid');
        expect(collezione[1].flags.disabled).toBeUndefined();
    });

    test('rimozione: cancella l\'addon ma non l\'ultimo senza force (shrink guard 409)', async () => {
        const esito = await addon.rimuoviAddon({ userId: UTENTE, authKey: AUTH, id: 'org.stremio.pubblico' });
        expect(esito).toMatchObject({ rimosso: 'org.stremio.pubblico', totalePrima: 2, totaleDopo: 1 });

        await expect(addon.rimuoviAddon({ userId: UTENTE, authKey: AUTH, id: 'org.stremio.debrid' }))
            .rejects.toMatchObject({ code: 'addon_collezione_sospetta', status: 409 });
        expect(collezione).toHaveLength(1);

        const conForce = await addon.rimuoviAddon({ userId: UTENTE, authKey: AUTH, id: 'org.stremio.debrid', force: true });
        expect(conForce.totaleDopo).toBe(0);
        expect(collezione).toHaveLength(0);
    });

    test('rimuovere un addon inesistente ⇒ 404', async () => {
        await expect(addon.rimuoviAddon({ userId: UTENTE, authKey: AUTH, id: 'non.esiste' }))
            .rejects.toMatchObject({ code: 'non_trovato', status: 404 });
    });

    test('salute: riporta ok/versioneRemota per addon raggiungibili', async () => {
        axios.get.mockImplementation(async (url) => {
            if (url === 'https://pubblico.example/manifest.json') {
                return { data: { id: 'org.stremio.pubblico', name: 'Pubblico', version: '2.1.0', types: ['movie'], resources: ['catalog'] } };
            }
            throw Object.assign(new Error('404'), { response: { status: 404 } });
        });
        const esito = await addon.saluteAddon({ userId: UTENTE, authKey: AUTH });
        const pubblico = esito.addon.find(a => a.id === 'org.stremio.pubblico');
        const debrid = esito.addon.find(a => a.id === 'org.stremio.debrid');
        expect(pubblico).toMatchObject({ ok: true, versioneRemota: '2.1.0', aggiornabile: true });
        expect(debrid.ok).toBe(false);
        expect(JSON.stringify(esito)).not.toContain(AUTH);
    });
});

describe('§1 Addon — snapshot e ripristino', () => {
    test('lo snapshot si elenca senza dati e il ripristino riporta la collezione', async () => {
        const creato = await addon.creaSnapshotAddon({ userId: UTENTE, authKey: AUTH, causa: 'test' });
        expect(creato).toMatchObject({ tipo: 'addon', causa: 'test', riepilogo: { totale: 2, disabilitati: 0 } });
        expect(creato.dati).toBeUndefined();

        collezione = [collezione[0]];
        const elenco = await addon.elencaSnapshotAddon({ userId: UTENTE });
        expect(elenco[0].dati).toBeUndefined();
        expect(JSON.stringify(elenco)).not.toContain(AUTH);

        const ripristino = await addon.ripristinaSnapshotAddon({ userId: UTENTE, authKey: AUTH, snapshotId: creato.id });
        expect(ripristino.totale).toBe(2);
        expect(collezione.map(a => a.manifest.id)).toEqual(['org.stremio.debrid', 'org.stremio.pubblico']);
    });

    test('collezione vuota/403 transitoria: torna l\'ultima buona e la ripristina su Stremio', async () => {
        await addon.elencaAddon({ userId: UTENTE, authKey: AUTH });

        // Lettura vuota (transitoria) seguita da un Set di riparazione.
        stremioClient.post.mockImplementation(async (percorso, corpo) => {
            if (percorso === '/api/addonCollectionGet') return { data: { result: { addons: [] } } };
            if (percorso === '/api/addonCollectionSet') {
                collezione = JSON.parse(JSON.stringify(corpo.addons));
                return { data: { result: { success: true } } };
            }
            throw new Error(`endpoint inatteso: ${percorso}`);
        });

        const esito = await addon.elencaAddon({ userId: UTENTE, authKey: AUTH });
        expect(esito.addon).toHaveLength(2);
        expect(esito.avviso).toBeTruthy();
        expect(collezione).toHaveLength(2);
    });
});

describe('§1 Addon — errori e rotta HTTP', () => {
    test('401 di Stremio ⇒ 502 stremio_credenziale_rifiutata senza la chiave nel messaggio', async () => {
        backendFinto({ errore401: true });
        await expect(addon.elencaAddon({ userId: UTENTE, authKey: AUTH })).rejects.toMatchObject({
            code: 'stremio_credenziale_rifiutata',
            status: 502
        });
        await addon.elencaAddon({ userId: UTENTE, authKey: AUTH }).catch(err => {
            expect(err.message).not.toContain(AUTH);
        });
    });

    test('GET /api/agent/v1/stremio/addon risponde sanificato', async () => {
        collezione.push(rispostaAddon('org.stremio.yaca.catalog', 'YACA', '1.4.0+v1', 'https://yaca.example/utente-a/v1/manifest.json'));
        const res = await richiesta('GET', '/api/agent/v1/stremio/addon');
        expect(res.status).toBe(200);
        expect(res.raw).not.toContain(AUTH);
        expect(res.raw).not.toContain('/manifest.json');
        expect(res.raw).not.toContain('transportUrl');
        expect(res.body.addon).toHaveLength(3);
        expect(res.body.yaca.aggiornabile).toBe(false);
    });

    test('409 stremio_non_collegato dipende da apiKeys.stremio, non dal flag hasStremio', async () => {
        // hasStremio: false ma apiKeys.stremio presente ⇒ funziona
        const esito = await addon.elencaAddon({ userId: UTENTE, authKey: AUTH });
        expect(esito.addon).toHaveLength(2);

        // apiKeys.stremio assente ⇒ 409 dalla rotta
        UserAccount.findOne.mockImplementation(() => ({
            lean: jest.fn().mockResolvedValue({ userId: UTENTE, addonUuid: 'uuid-a', hasStremio: false, apiKeys: {} })
        }));
        const res = await richiesta('GET', '/api/agent/v1/stremio/addon');
        expect(res.status).toBe(409);
        expect(res.body.error.code).toBe('stremio_non_collegato');
    });

    test('le rotte Stremio pretendono la sessione: senza identità ⇒ 401 non_autenticato', async () => {
        const res = await richiesta('GET', '/api/agent/v1/stremio/addon', null, { 'x-no-auth': '1' });
        expect(res.status).toBe(401);
        expect(res.body.error.code).toBe('non_autenticato');
        expect(stremioClient.post).not.toHaveBeenCalled();
    });

    test('DELETE addon con shrink guard ⇒ 409 in formato errore di dominio', async () => {
        collezione = [rispostaAddon('org.stremio.debrid', 'Debrid', '1.0.0', `https://debrid.example/${AUTH}/manifest.json`)];
        const res = await richiesta('DELETE', '/api/agent/v1/stremio/addon/org.stremio.debrid');
        expect(res.status).toBe(409);
        expect(res.body.error.code).toBe('addon_collezione_sospetta');
        expect(res.raw).not.toContain(AUTH);
    });
});
