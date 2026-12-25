/**
 * Handoff v6 §3 — Sotto-profili Stremio (Supporters, feature-detect).
 *
 * Cosa MISURA questo file:
 * - account free (`premium_expire` = `0001-01-01`, solo «Master Profile») ⇒
 *   `supportati: false`, nessun errore, `profili` con il solo Master;
 * - account Supporters (fixture) ⇒ `supportati: true`, elenco profili con `pin` booleano
 *   (`hasPin`) e **mai** il valore del PIN;
 * - `leggiAddonProfilo`: addon sanificati (nessun `transportUrl`/token); se l'endpoint
 *   non ufficiale manca o risponde in forma inattesa ⇒ `supportati: false` senza errore;
 * - `collegaProfilo`: salva `stremioProfiloId` sul profilo YACA (e `null` sgancia);
 *   sotto-profilo inesistente ⇒ 404;
 * - `clonaAddonTraProfili`: append con dedupe per `transportUrl`, overwrite; snapshot
 *   `addon-profilo` prima della scrittura; su account non Supporters ⇒ `supportati: false`;
 * - `modificaAddonProfilo`: `dryRun` non scrive, rimozione dell'ultimo addon ⇒ shrink guard 409
 *   (superabile con `force`).
 */
const { stremioClient } = require('../src/stremio/client');

jest.mock('../src/stremio/client', () => ({
    stremioClient: { post: jest.fn(), get: jest.fn() },
    stremioLikesClient: { post: jest.fn(), get: jest.fn() }
}));

jest.mock('axios', () => {
    // `create` serve all'impronta del manifest (anagrafica → fingerprint → manifest): senza,
    // il calcolo rumoroso fallisce con un warn e ripiega su eroi vuoti.
    const istanza = { get: jest.fn(), post: jest.fn(), head: jest.fn() };
    return { ...istanza, create: jest.fn(() => istanza), default: istanza };
});

jest.mock('../src/configurazione', () => ({
    accountDi: jest.fn()
}));

jest.mock('../src/models/AddonConfig', () => ({
    findOne: jest.fn(),
    updateOne: jest.fn()
}));

jest.mock('../src/stremio/snapshotStremio', () => {
    const store = [];
    let contatore = 0;
    function forma(doc) {
        return { id: doc.id, tipo: doc.tipo, scope: doc.scope, causa: doc.causa, creatoIl: doc.creatoIl, riepilogo: doc.riepilogo };
    }
    return {
        __store: store,
        creaSnapshot: jest.fn(async ({ owner, tipo, scope = null, causa = null, riepilogo = null, dati = null }) => {
            contatore += 1;
            const doc = { id: `snap_prof${contatore}`, owner, tipo, scope, causa, creatoIl: new Date(Date.now() + contatore).toISOString(), riepilogo, dati };
            store.push(doc);
            return forma(doc);
        }),
        elencaSnapshot: jest.fn(async ({ owner, tipo = null }) => store
            .filter(d => d.owner === owner && (!tipo || d.tipo === tipo))
            .map(forma)),
        leggiSnapshot: jest.fn(async ({ owner, id }) => store.find(d => d.owner === owner && d.id === id) || null),
        formaSanificata: forma
    };
});

const accountDi = require('../src/configurazione').accountDi;
const AddonConfig = require('../src/models/AddonConfig');
const snapshot = require('../src/stremio/snapshotStremio');
const profili = require('../src/stremio/profiliStremio');

const AUTH = 'chiave-stremio-segreta-789';
const UTENTE = 'utente-a';

let documentoAddon;
let profiliAddonPerProfilo;
let premiumRotto;

function addon(id, url, version = '1.0.0') {
    return {
        transportUrl: url,
        transportName: 'http',
        manifest: { id, name: id, version, types: ['movie'], resources: ['catalog'] },
        flags: { official: false, protected: false }
    };
}

function backendFinto() {
    stremioClient.post.mockImplementation(async (percorso, corpo) => {
        if (percorso === '/api/getUser') {
            return { data: { result: utenteStremio } };
        }
        if (percorso === '/api/premiumPrefs/getProfilesAddons') {
            if (premiumRotto) return { data: { error: { code: 'not_supported', message: 'endpoint non disponibile' } } };
            return { data: { result: JSON.parse(JSON.stringify(profiliAddonPerProfilo)) } };
        }
        if (percorso === '/api/premiumPrefs/setProfileAddons') {
            profiliAddonPerProfilo[corpo.profileId] = JSON.parse(JSON.stringify(corpo.addons));
            return { data: { result: { success: true } } };
        }
        throw new Error(`endpoint inatteso: ${percorso}`);
    });
}

let utenteStremio;

// Fixture dell'account free reale (25/12/2026): `userProfiles` è una MAPPA `id → profilo`.
function utenteFree() {
    return {
        _id: 'stremio-a',
        email: 'a@example.com',
        premium_expire: '0001-01-01T00:00:00Z',
        premiumPrefs: { userProfiles: { 'stremio-user-id': { name: 'Master Profile', hasPin: false, avatar: 9 } } }
    };
}

function utenteSupporters() {
    return {
        _id: 'stremio-a',
        email: 'a@example.com',
        premium_expire: '2027-06-01T00:00:00Z',
        premiumPrefs: {
            userProfiles: [
                { id: 'prof_master', name: 'Master Profile', hasPin: true, pin: '1234', avatar: 9 },
                { id: 'prof_bimbi', name: 'Bimbi', hasPin: false, avatar: 3 }
            ]
        }
    };
}

let updateAddonConfig;

beforeEach(() => {
    jest.clearAllMocks();
    snapshot.__store.length = 0;
    premiumRotto = false;
    updateAddonConfig = null;

    utenteStremio = utenteFree();
    profiliAddonPerProfilo = {
        prof_master: [addon('org.stremio.yaca.catalog', `https://yaca.example/${AUTH}/manifest.json`)],
        prof_bimbi: []
    };
    backendFinto();

    documentoAddon = {
        uuid: 'uuid-a',
        profiles: [
            { id: 'global', name: 'Generale', tipo: 'generale' },
            { id: 'p_bimbi', name: 'Bimbi', tipo: 'bambini' }
        ],
        config: { activeProfileId: 'global', configVersion: 'v1', manifestFingerprint: null },
        customCatalogs: []
    };
    accountDi.mockResolvedValue({ userId: UTENTE, addonUuid: 'uuid-a', apiKeys: { stremio: AUTH } });
    AddonConfig.findOne.mockImplementation(() => ({
        lean: jest.fn().mockResolvedValue(JSON.parse(JSON.stringify(documentoAddon)))
    }));
    AddonConfig.updateOne.mockImplementation(async (_filtro, update) => {
        updateAddonConfig = update;
        if (update?.$set?.profiles) documentoAddon.profiles = JSON.parse(JSON.stringify(update.$set.profiles));
        return { modifiedCount: 1 };
    });
});

describe('§3 Sotto-profili — feature-detect', () => {
    test('account free: supportati false, nessun errore, Master Profile dalla mappa userProfiles', async () => {
        utenteStremio = utenteFree();
        const esito = await profili.elencaProfili({ userId: UTENTE, authKey: AUTH });

        expect(esito.supportati).toBe(false);
        expect(esito.premium).toBe(false);
        expect(esito.profili).toEqual([{ id: 'stremio-user-id', nome: 'Master Profile', avatar: 9, pin: false, èMaster: true }]);
        expect(esito.profiloCorrente).toMatchObject({ id: 'stremio-user-id', èMaster: true });
    });

    test('userProfiles assente o vuoto: il Master di fallback c\'è comunque (mai lista vuota)', () => {
        expect(profili.normalizzaProfili({})).toEqual([{ id: 'master', nome: 'Master Profile', avatar: null, pin: false, èMaster: true }]);
        expect(profili.normalizzaProfili({ premiumPrefs: { userProfiles: {} } })).toHaveLength(1);
        expect(profili.normalizzaProfili(null)).toHaveLength(1);
    });

    test('supporters con userProfiles a mappa: id = chiave della mappa', async () => {
        utenteStremio = {
            premium_expire: '2027-06-01T00:00:00Z',
            premiumPrefs: {
                userProfiles: {
                    prof_master: { name: 'Master Profile', hasPin: true, pin: '1234', avatar: 9 },
                    prof_bimbi: { name: 'Bimbi', hasPin: false, avatar: 3 }
                }
            }
        };
        const esito = await profili.elencaProfili({ userId: UTENTE, authKey: AUTH });
        expect(esito.supportati).toBe(true);
        expect(esito.profili.map(p => p.id)).toEqual(['prof_master', 'prof_bimbi']);
        expect(JSON.stringify(esito)).not.toContain('1234');
    });

    test('account Supporters: profili elencati, pin solo booleano (mai il valore)', async () => {
        utenteStremio = utenteSupporters();
        const esito = await profili.elencaProfili({ userId: UTENTE, authKey: AUTH });

        expect(esito.supportati).toBe(true);
        expect(esito.premium).toBe(true);
        expect(esito.profili).toEqual([
            { id: 'prof_master', nome: 'Master Profile', avatar: 9, pin: true, èMaster: true },
            { id: 'prof_bimbi', nome: 'Bimbi', avatar: 3, pin: false, èMaster: false }
        ]);
        expect(JSON.stringify(esito)).not.toContain('1234');
        expect(JSON.stringify(esito)).not.toContain(AUTH);
    });

    test('leggiAddonProfilo: sanitizzati, nessun URL/token', async () => {
        utenteStremio = utenteSupporters();
        profiliAddonPerProfilo.prof_master = [
            addon('org.stremio.yaca.catalog', `https://yaca.example/${AUTH}/manifest.json`),
            addon('org.stremio.debrid', `https://debrid.example/${AUTH}/manifest.json`, '2.0.0')
        ];
        const esito = await profili.leggiAddonProfilo({ userId: UTENTE, authKey: AUTH, stremioProfiloId: 'prof_master' });

        expect(esito.supportati).toBe(true);
        expect(esito.addon).toHaveLength(2);
        expect(esito.addon[1]).toMatchObject({ id: 'org.stremio.debrid', versione: '2.0.0', host: 'debrid.example', haConfig: true, abilitato: true, ordine: 1 });
        const serializzato = JSON.stringify(esito);
        expect(serializzato).not.toContain(AUTH);
        expect(serializzato).not.toContain('transportUrl');
        expect(serializzato).not.toContain('/manifest.json');
    });

    test('endpoint non ufficiale che risponde errore ⇒ supportati false, nessuna eccezione', async () => {
        utenteStremio = utenteSupporters();
        premiumRotto = true;
        const esito = await profili.leggiAddonProfilo({ userId: UTENTE, authKey: AUTH, stremioProfiloId: 'prof_master' });
        expect(esito.supportati).toBe(false);
        expect(esito.addon).toEqual([]);
        expect(esito.motivo).toBeTruthy();
    });

    test('premiumAttivo: data 0001 = false, data futura = true', () => {
        expect(profili.premiumAttivo(utenteFree())).toBe(false);
        expect(profili.premiumAttivo(utenteSupporters())).toBe(true);
        expect(profili.premiumAttivo(null)).toBe(false);
    });
});

describe('§3 Sotto-profili — collegamento con i profili YACA', () => {
    test('collega un profilo YACA a un sotto-profilo Stremio e lo salva', async () => {
        utenteStremio = utenteSupporters();
        const esito = await profili.collegaProfilo({ userId: UTENTE, authKey: AUTH, profileId: 'p_bimbi', stremioProfiloId: 'prof_bimbi' });

        expect(esito).toEqual({ success: true, profileId: 'p_bimbi', stremioProfiloId: 'prof_bimbi' });
        const salvato = updateAddonConfig.$set.profiles.find(p => p.id === 'p_bimbi');
        expect(salvato.stremioProfiloId).toBe('prof_bimbi');
        const altro = updateAddonConfig.$set.profiles.find(p => p.id === 'global');
        expect(altro.stremioProfiloId).toBeUndefined();
    });

    test('sgancia (stremioProfiloId: null) e sotto-profilo inesistente ⇒ 404', async () => {
        utenteStremio = utenteSupporters();
        await profili.collegaProfilo({ userId: UTENTE, authKey: AUTH, profileId: 'p_bimbi', stremioProfiloId: 'prof_bimbi' });
        const sgancio = await profili.collegaProfilo({ userId: UTENTE, authKey: AUTH, profileId: 'p_bimbi', stremioProfiloId: null });
        expect(sgancio.stremioProfiloId).toBeNull();
        expect(updateAddonConfig.$set.profiles.find(p => p.id === 'p_bimbi').stremioProfiloId).toBeNull();

        await expect(profili.collegaProfilo({ userId: UTENTE, authKey: AUTH, profileId: 'p_bimbi', stremioProfiloId: 'prof_inesistente' }))
            .rejects.toMatchObject({ code: 'non_trovato', status: 404 });
    });

    test('elencaProfili riporta i collegamenti salvati', async () => {
        utenteStremio = utenteSupporters();
        documentoAddon.profiles[1].stremioProfiloId = 'prof_bimbi';
        const esito = await profili.elencaProfili({ userId: UTENTE, authKey: AUTH });
        expect(esito.collegamenti).toEqual([{ profileId: 'p_bimbi', stremioProfiloId: 'prof_bimbi' }]);
    });

    test('account free: id inventato ⇒ 404, id del Master reale ⇒ 200', async () => {
        utenteStremio = utenteFree();
        await expect(profili.collegaProfilo({ userId: UTENTE, authKey: AUTH, profileId: 'p_bimbi', stremioProfiloId: 'non-esiste-v6' }))
            .rejects.toMatchObject({ code: 'non_trovato', status: 404 });
        expect(updateAddonConfig).toBeNull();

        const ok = await profili.collegaProfilo({ userId: UTENTE, authKey: AUTH, profileId: 'p_bimbi', stremioProfiloId: 'stremio-user-id' });
        expect(ok).toEqual({ success: true, profileId: 'p_bimbi', stremioProfiloId: 'stremio-user-id' });
    });

    test('GET/PUT addon di un sotto-profilo inesistente ⇒ 404, non fallback silenzioso', async () => {
        utenteStremio = utenteFree();
        await expect(profili.leggiAddonProfilo({ authKey: AUTH, stremioProfiloId: 'non-esiste-v6' }))
            .rejects.toMatchObject({ code: 'non_trovato', status: 404 });
        await expect(profili.modificaAddonProfilo({
            userId: UTENTE, authKey: AUTH, stremioProfiloId: 'non-esiste-v6', azione: 'rimuovi', id: 'x'
        })).rejects.toMatchObject({ code: 'non_trovato', status: 404 });
    });
});

describe('§3 Sotto-profili — clone addon e modifiche', () => {
    test('clona gli addon mancanti (append con dedupe) e crea snapshot addon-profilo', async () => {
        utenteStremio = utenteSupporters();
        profiliAddonPerProfilo.prof_master = [
            addon('org.stremio.yaca.catalog', `https://yaca.example/${AUTH}/manifest.json`),
            addon('org.stremio.debrid', `https://debrid.example/${AUTH}/manifest.json`)
        ];
        profiliAddonPerProfilo.prof_bimbi = [
            addon('org.stremio.yaca.catalog', `https://yaca.example/${AUTH}/manifest.json`)
        ];

        const esito = await profili.clonaAddonTraProfili({
            userId: UTENTE,
            authKey: AUTH,
            sorgenteStremioProfiloId: 'prof_master',
            destinazioneStremioProfiloId: 'prof_bimbi'
        });

        expect(esito).toMatchObject({ supportati: true, copiati: 1, totale: 2, modalita: 'append' });
        expect(profiliAddonPerProfilo.prof_bimbi.map(a => a.manifest.id)).toEqual(['org.stremio.yaca.catalog', 'org.stremio.debrid']);
        expect(snapshot.creaSnapshot).toHaveBeenCalledWith(expect.objectContaining({ tipo: 'addon-profilo', scope: 'prof_bimbi' }));
        expect(JSON.stringify(esito)).not.toContain(AUTH);
    });

    test('overwrite sostituisce la lista di destinazione', async () => {
        utenteStremio = utenteSupporters();
        profiliAddonPerProfilo.prof_master = [addon('org.stremio.debrid', 'https://debrid.example/manifest.json')];
        profiliAddonPerProfilo.prof_bimbi = [addon('org.stremio.vecchio', 'https://vecchio.example/manifest.json')];

        const esito = await profili.clonaAddonTraProfili({
            userId: UTENTE,
            authKey: AUTH,
            sorgenteStremioProfiloId: 'prof_master',
            destinazioneStremioProfiloId: 'prof_bimbi',
            modalita: 'overwrite'
        });
        expect(esito).toMatchObject({ copiati: 1, totale: 1, modalita: 'overwrite' });
        expect(profiliAddonPerProfilo.prof_bimbi.map(a => a.manifest.id)).toEqual(['org.stremio.debrid']);
    });

    test('account free: destinazione inesistente ⇒ 404, nessuna scrittura; endpoint assente ⇒ supportati false', async () => {
        utenteStremio = utenteFree();
        await expect(profili.clonaAddonTraProfili({
            userId: UTENTE,
            authKey: AUTH,
            sorgenteStremioProfiloId: 'prof_master',
            destinazioneStremioProfiloId: 'prof_bimbi'
        })).rejects.toMatchObject({ code: 'non_trovato', status: 404 });
        expect(snapshot.creaSnapshot).not.toHaveBeenCalled();

        utenteStremio = utenteSupporters();
        premiumRotto = true;
        const esito = await profili.clonaAddonTraProfili({
            userId: UTENTE,
            authKey: AUTH,
            sorgenteStremioProfiloId: 'prof_master',
            destinazioneStremioProfiloId: 'prof_bimbi'
        });
        expect(esito).toMatchObject({ supportati: false, copiati: 0 });
        expect(snapshot.creaSnapshot).not.toHaveBeenCalled();
    });

    test('modificaAddonProfilo: dryRun non scrive; rimozione ultimo addon ⇒ 409 salvo force', async () => {
        utenteStremio = utenteSupporters();
        profiliAddonPerProfilo.prof_bimbi = [addon('org.stremio.yaca.catalog', 'https://yaca.example/manifest.json')];

        const dry = await profili.modificaAddonProfilo({
            userId: UTENTE, authKey: AUTH, stremioProfiloId: 'prof_bimbi', azione: 'rimuovi', id: 'org.stremio.yaca.catalog', dryRun: true
        });
        expect(dry.dryRun).toBe(true);
        expect(snapshot.creaSnapshot).not.toHaveBeenCalled();

        await expect(profili.modificaAddonProfilo({
            userId: UTENTE, authKey: AUTH, stremioProfiloId: 'prof_bimbi', azione: 'rimuovi', id: 'org.stremio.yaca.catalog'
        })).rejects.toMatchObject({ code: 'addon_collezione_sospetta', status: 409 });

        const forzato = await profili.modificaAddonProfilo({
            userId: UTENTE, authKey: AUTH, stremioProfiloId: 'prof_bimbi', azione: 'rimuovi', id: 'org.stremio.yaca.catalog', force: true
        });
        expect(forzato.success).toBe(true);
        expect(profiliAddonPerProfilo.prof_bimbi).toEqual([]);
    });

    test('modificaAddonProfilo: abilita/disabilita e riordina', async () => {
        utenteStremio = utenteSupporters();
        profiliAddonPerProfilo.prof_master = [
            addon('a.uno', 'https://uno.example/manifest.json'),
            addon('b.due', 'https://due.example/manifest.json')
        ];
        const esito = await profili.modificaAddonProfilo({
            userId: UTENTE, authKey: AUTH, stremioProfiloId: 'prof_master', azione: 'modifica', id: 'b.due', abilitato: false, ordine: 0
        });
        expect(esito.addon.map(a => a.id)).toEqual(['b.due', 'a.uno']);
        expect(esito.addon[0]).toMatchObject({ abilitato: false, ordine: 0 });
        expect(profiliAddonPerProfilo.prof_master[0].flags.disabled).toBe(true);
    });
});
