/**
 * Handoff v6 §2 — Libreria Stremio via Datastore (`libraryItem`): diagnosi, correzione
 * (`tv:12477` → `movie:12477`), rimozione con tombstone e date valide, riparazione,
 * snapshot/ripristino, `datastoreMeta`.
 *
 * Cosa MISURA questo file:
 * - `elencaLibreria` espone voci sanificate con `state` (`removed`/`watched`/`inLibrary`),
 *   diagnostica riusata da `src/library/diagnostica.js` (`tipo-incoerente` con
 *   `chiaveSuggerita` per `tv:12477`), filtri `soloSospetti` e paginazione;
 * - `diagnosticaLibreria` conta totale, attivi, tombstones, sospetti, orfani, perMotivo;
 * - `correggiItem('tv:12477', { medium: 'movie' })` scrive l'item corretto in Stremio con
 *   `DatastorePut` (stesso `_id` `tmdb:12477`, `type: 'movie'`, date ISO valide) dopo snapshot;
 * - `rimuoviItem`: `dryRun` non scrive; con `dryRun` assente scrive un tombstone
 *   `removed: true` con `_ctime`/`_mtime` validi, mai una cancellazione fisica;
 * - `riparaLibreria`: `dryRun` riporta e non scrive; apply ripara date mancanti, tombstone
 *   senza date, `duration` non valida e `state.season/episode/timeOffset/timeAsPercentage`;
 * - snapshot/ripristino: lo snapshot non espone `dati`; il ripristino rimette gli item e
 *   mette a tombstone quelli aggiunti dopo;
 * - `metaLibreria`: `mtime` + `ultimoSync` ⇒ `cambiata`.
 */
const { stremioClient } = require('../src/stremio/client');

jest.mock('../src/stremio/client', () => ({
    stremioClient: { post: jest.fn(), get: jest.fn() },
    stremioLikesClient: { post: jest.fn(), get: jest.fn() }
}));

jest.mock('../src/configurazione', () => ({
    accountDi: jest.fn()
}));

jest.mock('../src/indice', () => ({
    getById: jest.fn()
}));

jest.mock('../src/library', () => ({
    leggiRegoleSemi: jest.fn(),
    ignoraSeme: jest.fn().mockResolvedValue({}),
    marcaRimossoLibreria: jest.fn().mockResolvedValue(null),
    trovaItemLibreria: jest.fn().mockResolvedValue(null),
    trovaItemLibreriaCanonico: jest.fn().mockResolvedValue(null)
}));

jest.mock('../src/models/AddonConfig', () => ({
    findOne: jest.fn()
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
            const doc = { id: `snap_lib${contatore}`, owner, tipo, scope, causa, creatoIl: new Date(Date.now() + contatore).toISOString(), riepilogo, dati };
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
const indice = require('../src/indice');
const library = require('../src/library');
const AddonConfig = require('../src/models/AddonConfig');
const libreria = require('../src/stremio/libreriaStremio');
const snapshot = require('../src/stremio/snapshotStremio');
const { bumpEpochLetture } = require('../src/cache/epochLetture');

const AUTH = 'chiave-stremio-segreta-456';
const UTENTE = 'utente-a';

// Datastore finto: item per `_id`, `datastorePut` applica i changes come upsert/merge.
let datastore;
let ultimoPut;
let formaRisposta = { library: false };

function item(extra) {
    return {
        _id: 'tmdb:1',
        type: 'movie',
        name: 'Titolo',
        year: '2020',
        _ctime: '2025-01-01T00:00:00.000Z',
        _mtime: '2025-01-02T00:00:00.000Z',
        state: { timesWatched: 1, timeOffset: 0, season: 1, episode: 1, timeAsPercentage: 50 },
        ...extra
    };
}

function backendFinto() {
    stremioClient.post.mockImplementation(async (percorso, corpo) => {
        if (percorso === '/api/datastoreGet') {
            // Come Stremio: senza `all: true` tornano tuple `[id, _mtime]`, non documenti.
            if (corpo.all !== true) {
                return { data: { result: datastore.map(d => [d._id, Date.parse(d._mtime) || 0]) } };
            }
            if (formaRisposta.library) {
                return { data: { result: { library: JSON.parse(JSON.stringify(datastore)) } } };
            }
            return { data: { result: JSON.parse(JSON.stringify(datastore)) } };
        }
        if (percorso === '/api/datastorePut') {
            ultimoPut = JSON.parse(JSON.stringify(corpo.changes));
            for (const cambio of corpo.changes) {
                const idx = datastore.findIndex(d => d._id === cambio._id);
                // `DatastorePut` sostituisce il documento per `_id` (come il datastore Stremio).
                if (idx >= 0) datastore[idx] = cambio;
                else datastore.push(cambio);
            }
            return { data: { result: { success: true } } };
        }
        if (percorso === '/api/datastoreMeta') {
            // Forma reale verificata: array di tuple `[id, mtimeMs]`.
            return { data: { result: [['tmdb:555', 1766743200000], ['tmdb:12477', 1766314797566]] } };
        }
        throw new Error(`endpoint inatteso: ${percorso}`);
    });
}

function datastoreIniziale() {
    return [
        // Il caso tv:12477: *Fourth Reading* (News) invece di *La tomba delle lucciole*.
        item({ _id: 'tmdb:12477', type: 'series', name: 'Fourth Reading', year: '2025', state: { timesWatched: 0 } }),
        item({ _id: 'tmdb:555', type: 'movie', name: 'Visto', state: { timesWatched: 1, flaggedWatched: 0 } }),
        item({ _id: 'tmdb:777', type: 'movie', name: 'Tombstone', removed: true }),
        item({ _id: 'tt0000001', type: 'movie', name: 'Senza mappa' })
    ];
}

beforeEach(() => {
    jest.clearAllMocks();
    snapshot.__store.length = 0;
    libreria.svuotaCacheVociLibreria();
    bumpEpochLetture();
    ultimoPut = null;
    formaRisposta = { library: false };
    datastore = datastoreIniziale();
    backendFinto();

    accountDi.mockResolvedValue({ userId: UTENTE, addonUuid: 'uuid-a', apiKeys: { stremio: AUTH } });
    library.leggiRegoleSemi.mockResolvedValue({ ignorati: [], overrides: [] });
    AddonConfig.findOne.mockImplementation(() => ({
        lean: jest.fn().mockResolvedValue({ config: { lastStremioSync: '2025-12-25T00:00:00.000Z' } })
    }));
    indice.getById.mockImplementation(async (id, tipo) => {
        if (id === 12477 && tipo === 'tv') return { genres: ['News'], title: 'Fourth Reading' };
        if (id === 12477 && tipo === 'movie') return { title: 'La tomba delle lucciole', release_date: '1988-04-16' };
        return null;
    });
});

describe('§2 Libreria — lettura e diagnosi', () => {
    test('elenco sanificato: state, risoluzione tipo-incoerente con chiaveSuggerita', async () => {
        const esito = await libreria.elencaLibreria({ userId: UTENTE, authKey: AUTH, limit: 100 });

        expect(esito.totale).toBe(4);
        const reading = esito.items.find(i => i.chiave === 'tv:12477');
        expect(reading).toMatchObject({
            _id: 'tv:12477',
            idStremio: 'tmdb:12477',
            type: 'series',
            name: 'Fourth Reading',
            state: 'inLibrary',
            removed: false
        });
        expect(reading.risoluzione).toEqual({ ok: false, motivo: 'tipo-incoerente', chiaveSuggerita: 'movie:12477' });
        expect(reading.visione).toMatchObject({ timesWatched: 0 });

        expect(esito.items.find(i => i.chiave === 'movie:555')?.state).toBe('watched');
        expect(esito.items.find(i => i.chiave === 'movie:777')).toMatchObject({ state: 'removed', removed: true });
        expect(esito.items.find(i => i.chiave === 'movie:777').risoluzione).toEqual({ ok: true });
        expect(esito.items.find(i => i.idStremio === 'tt0000001').risoluzione.motivo).toBe('imdb-non-mappato');
        expect(JSON.stringify(esito)).not.toContain(AUTH);
    });

    test('soloSospetti e paginazione', async () => {
        const sospetti = await libreria.elencaLibreria({ userId: UTENTE, authKey: AUTH, soloSospetti: true });
        expect(sospetti.items.map(i => i.chiave).sort()).toEqual(['tt0000001', 'tv:12477']);
        expect(sospetti.totale).toBe(sospetti.items.length);

        const pagina = await libreria.elencaLibreria({ userId: UTENTE, authKey: AUTH, limit: 2, offset: 1 });
        expect(pagina.items).toHaveLength(2);
        expect(pagina.totale).toBe(4);
    });

    test('datastoreGet manda `all: true` (senza, Stremio torna tuple) e accetta `result.library`', async () => {
        const esito = await libreria.elencaLibreria({ userId: UTENTE, authKey: AUTH });
        expect(esito.totale).toBe(4);
        const chiamata = stremioClient.post.mock.calls.find(c => c[0] === '/api/datastoreGet');
        expect(chiamata[1]).toMatchObject({ type: 'DatastoreGet', collection: 'libraryItem', all: true });

        formaRisposta = { library: true };
        const conLibrary = await libreria.elencaLibreria({ userId: UTENTE, authKey: AUTH });
        expect(conLibrary.totale).toBe(4);
        expect(conLibrary.items.find(i => i.chiave === 'tv:12477')).toBeTruthy();
    });

    test('diagnostica: conteggi e motivi; i tombstones non contano fra i sospetti', async () => {
        const diag = await libreria.diagnosticaLibreria({ userId: UTENTE, authKey: AUTH });
        expect(diag).toMatchObject({ totale: 4, attivi: 3, tombstones: 1, sospetti: 2, orfani: 1 });
        expect(diag.perMotivo).toEqual({ 'tipo-incoerente': 1, 'imdb-non-mappato': 1 });

        // un tombstone con id non risolto non è un sospetto da correggere
        datastore.push(item({ _id: 'tt0000002', name: 'Tombstone senza mappa', removed: true }));
        libreria.svuotaCacheVociLibreria();
        const conTombstone = await libreria.diagnosticaLibreria({ userId: UTENTE, authKey: AUTH });
        expect(conTombstone).toMatchObject({ totale: 5, attivi: 3, tombstones: 2, sospetti: 2, orfani: 1 });
        const sospetti = await libreria.elencaLibreria({ userId: UTENTE, authKey: AUTH, soloSospetti: true });
        expect(sospetti.items.map(i => i.chiave).sort()).toEqual(['tt0000001', 'tv:12477']);
    });
});

describe('§2 Libreria — correzione item', () => {
    test('correggi tv:12477 su medium movie: scrive il tipo corretto con date valide e snapshot', async () => {
        const esito = await libreria.correggiItem({ userId: UTENTE, authKey: AUTH, chiave: 'tv:12477', medium: 'movie' });

        expect(esito).toMatchObject({ success: true, da: 'tv:12477', a: 'movie:12477', stremio: { daId: 'tmdb:12477', aId: 'tmdb:12477' } });
        expect(ultimoPut).toHaveLength(1);
        expect(ultimoPut[0]._id).toBe('tmdb:12477');
        expect(ultimoPut[0].type).toBe('movie');
        expect(Date.parse(ultimoPut[0]._ctime)).not.toBeNaN();
        expect(Date.parse(ultimoPut[0]._mtime)).not.toBeNaN();
        expect(snapshot.creaSnapshot).toHaveBeenCalledTimes(1);

        const dopo = await libreria.elencaLibreria({ userId: UTENTE, authKey: AUTH });
        expect(dopo.items.find(i => i.idStremio === 'tmdb:12477')).toMatchObject({ chiave: 'movie:12477', type: 'movie' });
    });

    test('correggi con tmdbId diverso: nuovo _id tmdb:<nuovo> e tombstone del vecchio con date valide', async () => {
        indice.getById.mockImplementation(async (id, tipo) => {
            if (id === 999 && tipo === 'movie') return { title: 'Titolo giusto', release_date: '1999-05-01' };
            return null;
        });
        const esito = await libreria.correggiItem({ userId: UTENTE, authKey: AUTH, chiave: 'tmdb:555', medium: 'movie', tmdbId: 999 });

        expect(esito.stremio).toEqual({ daId: 'tmdb:555', aId: 'tmdb:999' });
        expect(ultimoPut).toHaveLength(2);
        const nuovo = ultimoPut.find(c => c._id === 'tmdb:999');
        const tombstone = ultimoPut.find(c => c._id === 'tmdb:555');
        expect(nuovo).toMatchObject({ type: 'movie', name: 'Titolo giusto', year: '1999', removed: false });
        expect(tombstone).toMatchObject({ removed: true });
        expect(Date.parse(tombstone._ctime)).not.toBeNaN();
        expect(Date.parse(tombstone._mtime)).not.toBeNaN();
    });

    test('item inesistente ⇒ 404; medium non valido ⇒ 400', async () => {
        await expect(libreria.correggiItem({ userId: UTENTE, authKey: AUTH, chiave: 'movie:123456', medium: 'movie' }))
            .rejects.toMatchObject({ code: 'non_trovato', status: 404 });
        await expect(libreria.correggiItem({ userId: UTENTE, authKey: AUTH, chiave: 'tv:12477', medium: 'libro' }))
            .rejects.toMatchObject({ code: 'richiesta_non_valida', status: 400 });
    });
});

describe('§2 Libreria — rimozione con tombstone', () => {
    test('dryRun mostra l\'anteprima senza scrivere né snapshot', async () => {
        const esito = await libreria.rimuoviItem({ userId: UTENTE, authKey: AUTH, chiave: 'movie:555', dryRun: true });
        expect(esito.dryRun).toBe(true);
        expect(esito.anteprima).toMatchObject({ chiave: 'movie:555', id: 'tmdb:555', azione: 'tombstone', removed: true });
        expect(ultimoPut).toBeNull();
        expect(snapshot.creaSnapshot).not.toHaveBeenCalled();
    });

    test('rimozione: tombstone removed:true con date valide, mai delete fisico; ignoraSeme coerente', async () => {
        const esito = await libreria.rimuoviItem({ userId: UTENTE, authKey: AUTH, chiave: 'movie:555', profileId: 'global' });

        expect(esito).toMatchObject({ success: true, rimosso: true, chiave: 'movie:555', id: 'tmdb:555' });
        expect(ultimoPut).toHaveLength(1);
        expect(ultimoPut[0]._id).toBe('tmdb:555');
        expect(ultimoPut[0].removed).toBe(true);
        expect(Date.parse(ultimoPut[0]._ctime)).not.toBeNaN();
        expect(Date.parse(ultimoPut[0]._mtime)).not.toBeNaN();
        expect(datastore.find(d => d._id === 'tmdb:555').removed).toBe(true);
        expect(library.marcaRimossoLibreria).toHaveBeenCalledWith({ addonUuid: 'uuid-a', itemId: 'tmdb:555' });
        expect(library.ignoraSeme).toHaveBeenCalledWith({
            userId: UTENTE,
            profileId: 'global',
            chiave: 'movie:555',
            motivo: 'rimosso-da-libreria-stremio'
        });
        expect(snapshot.creaSnapshot).toHaveBeenCalledTimes(1);
    });

    test('chiave inesistente ⇒ 404', async () => {
        await expect(libreria.rimuoviItem({ userId: UTENTE, authKey: AUTH, chiave: 'movie:987654' }))
            .rejects.toMatchObject({ code: 'non_trovato', status: 404 });
    });
});

describe('§2 Libreria — riparazione', () => {
    beforeEach(() => {
        datastore = [
            item({ _id: 'tmdb:10', _ctime: 'non-una-data', _mtime: null, duration: -5, state: { season: 'x', episode: -2, timeOffset: -1, timeAsPercentage: 150 } }),
            item({ _id: 'tmdb:20', name: 'Tombstone senza date', removed: true, _ctime: undefined, _mtime: undefined }),
            item({ _id: 'tmdb:30', name: 'Sano' })
        ];
    });

    test('dryRun riporta i campi da riparare e non scrive', async () => {
        const esito = await libreria.riparaLibreria({ userId: UTENTE, authKey: AUTH, dryRun: true });
        expect(esito.dryRun).toBe(true);
        expect(esito.riparabili).toBe(2);
        const dieci = esito.modifiche.find(m => m.id === 'tmdb:10');
        expect(dieci.campi).toEqual(expect.arrayContaining(['_ctime', '_mtime', 'duration', 'state.season', 'state.episode', 'state.timeOffset', 'state.timeAsPercentage']));
        expect(esito.modifiche.find(m => m.id === 'tmdb:20').campi).toEqual(expect.arrayContaining(['_ctime', '_mtime']));
        expect(ultimoPut).toBeNull();
    });

    test('apply ripara date, tombstone, duration e state; gli item sani non si toccano', async () => {
        const esito = await libreria.riparaLibreria({ userId: UTENTE, authKey: AUTH, dryRun: false });
        expect(esito.riparabili).toBe(2);
        expect(ultimoPut.map(c => c._id).sort()).toEqual(['tmdb:10', 'tmdb:20']);

        const dieci = datastore.find(d => d._id === 'tmdb:10');
        expect(Date.parse(dieci._ctime)).not.toBeNaN();
        expect(Date.parse(dieci._mtime)).not.toBeNaN();
        expect(dieci.duration).toBeUndefined();
        expect(dieci.state).toMatchObject({ season: 1, episode: 1, timeOffset: 0, timeAsPercentage: 0 });

        const venti = datastore.find(d => d._id === 'tmdb:20');
        expect(venti.removed).toBe(true);
        expect(Date.parse(venti._ctime)).not.toBeNaN();
        expect(Date.parse(venti._mtime)).not.toBeNaN();

        expect(snapshot.creaSnapshot).toHaveBeenCalledTimes(1);
    });

    test('libreria sana: nessuna scrittura e nessuno snapshot', async () => {
        datastore = [item({ _id: 'tmdb:10', state: { season: 1, episode: 2, timeOffset: 10, timeAsPercentage: 20 } })];
        const esito = await libreria.riparaLibreria({ userId: UTENTE, authKey: AUTH, dryRun: false });
        expect(esito.riparabili).toBe(0);
        expect(ultimoPut).toBeNull();
        expect(snapshot.creaSnapshot).not.toHaveBeenCalled();
    });
});

describe('§2 Libreria — snapshot, ripristino e meta', () => {
    test('snapshot senza dati; il ripristino rimette gli item e mette a tombstone quelli aggiunti dopo', async () => {
        const creato = await libreria.creaSnapshotLibreria({ userId: UTENTE, authKey: AUTH, causa: 'test' });
        expect(creato).toMatchObject({ tipo: 'libreria', riepilogo: { totale: 4, tombstones: 1 } });
        expect(creato.dati).toBeUndefined();

        // Dopo lo snapshot: un item nuovo e uno rimosso.
        datastore = datastore.filter(d => d._id !== 'tmdb:555');
        datastore.push(item({ _id: 'tmdb:9999', name: 'Aggiunto dopo' }));

        const elenco = await libreria.elencaSnapshotLibreria({ userId: UTENTE });
        expect(elenco[0].dati).toBeUndefined();

        const esito = await libreria.ripristinaSnapshotLibreria({ userId: UTENTE, authKey: AUTH, snapshotId: creato.id });
        expect(esito).toMatchObject({ success: true, totale: 4, rimossi: 1 });
        expect(datastore.find(d => d._id === 'tmdb:555').removed).toBeFalsy();
        expect(datastore.find(d => d._id === 'tmdb:9999').removed).toBe(true);
    });

    test('ripristino di snapshot inesistente ⇒ 404', async () => {
        await expect(libreria.ripristinaSnapshotLibreria({ userId: UTENTE, authKey: AUTH, snapshotId: 'snap_assente' }))
            .rejects.toMatchObject({ code: 'non_trovato', status: 404 });
    });

    test('meta: mtime dalle tuple [id, mtimeMs] di datastoreMeta + ultimo sync', async () => {
        const meta = await libreria.metaLibreria({ userId: UTENTE, authKey: AUTH });
        expect(meta).toEqual({
            mtime: new Date(1766743200000).toISOString(),
            ultimoSync: '2025-12-25T00:00:00.000Z',
            cambiata: true
        });
    });

    test('estraiMtime: tuple, oggetti, unità diverse; mai date assurde', () => {
        const atteso = new Date(1766743200000).toISOString();
        // forma reale: array di tuple [id, mtimeMs]
        expect(libreria.estraiMtime([['a', 1766314797566], ['b', 1766743200000]])).toBe(atteso);
        expect(libreria.estraiMtime({ modified: '2025-12-26T10:00:00.000Z' })).toBe('2025-12-26T10:00:00.000Z');
        expect(libreria.estraiMtime({ mtime: 1766743200000 })).toBe(atteso);
        expect(libreria.estraiMtime(1766743200)).toBe(atteso); // secondi
        expect(libreria.estraiMtime(1766743200000 * 1000)).toBe(atteso); // microsecondi
        expect(libreria.estraiMtime([{ _mtime: '2025-12-01T00:00:00.000Z' }, { _mtime: '2025-12-02T00:00:00.000Z' }]))
            .toBe('2025-12-02T00:00:00.000Z');

        // valori fraintesi: una data nel 9965 o stringhe che sembrano anni ⇒ null, mai inventate
        expect(libreria.estraiMtime(['9965', '9965'])).toBeNull();
        expect(libreria.estraiMtime({ mtime: '9965' })).toBeNull();
        expect(libreria.estraiMtime([['id', 252460800000000000000]])).toBeNull();
        expect(libreria.estraiMtime(null)).toBeNull();
        expect(libreria.estraiMtime('tt2098220')).toBeNull();
    });
});
