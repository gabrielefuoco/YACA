/**
 * tests/stremioVisioniStato.test.js
 *
 * Le VISIONI di Stremio si leggono da `state`, non dal primo livello del documento.
 *
 * Misura che ha aperto il ticket (MongoDB di produzione, utente REOZrGNRr3, 12/12/2026):
 * `userlibraryitems` ha 235 item, `timesWatched` al primo livello è > 0 su 0 di essi,
 * mentre `state.timesWatched > 0` su 49 e `state.watched` valorizzato su 48. Inoltre
 * `New Girl` (`tmdb:1420`) ha `state.timesWatched: 16` e `state.lastWatched` di ieri
 * **ma `removed: true`**: 44 delle 51 visioni stanno su item rimossi.
 *
 * Qui si prova il pezzo puro: fixture, date iniettate, nessun `new Date()`, nessun
 * accesso a Mongo. I `tt…` e i `kitsu:…` si risolvono con mappature iniettate.
 */

let mockHistoryDocs = [];
let mockLibraryDocs = [];

const mockHistoryFind = jest.fn(() => ({ lean: async () => mockHistoryDocs }));
const mockLibraryFind = jest.fn(() => ({ lean: async () => mockLibraryDocs }));
const mockLookupImdb = jest.fn(async () => []);
const mockLookupKitsu = jest.fn(async () => null);
const mockResolveImdbIds = jest.fn(async () => ({}));

jest.mock('../src/library/models', () => ({
    WatchHistory: { getModel: () => ({ db: { readyState: 1 }, find: mockHistoryFind }) },
    UserLibraryItem: { getModel: () => ({ db: { readyState: 1 }, find: mockLibraryFind }) }
}));

jest.mock('../src/clients/idMapping', () => ({
    lookupImdbToTmdbBatch: (...args) => mockLookupImdb(...args)
}));

jest.mock('../src/indice', () => ({
    ...jest.requireActual('../src/indice'),
    resolveImdbIds: (...args) => mockResolveImdbIds(...args)
}));

jest.mock('../src/anime', () => {
    const actuale = jest.requireActual('../src/anime');
    return {
        ...actuale,
        animeMappingStore: {
            ...actuale.animeMappingStore,
            resolveTmdbEntryFromKitsu: (kitsuId) => mockLookupKitsu(kitsuId)
        }
    };
});

const library = require('../src/library');
const { eVisioneCompletata, eVisioneStremio, leggiStatoStremio } = require('../src/library/stremioState');
const ProfileBuilder = require('../src/profile/ProfileBuilder');

// Date fisse: una visione di ieri sera e una cronologia vecchia, per distinguere
// «l'ultima visione nota» dal «l'ultimo import».
const IERI_SERA = '2026-12-11T22:46:35.437Z';
const MESI_FA = '2026-06-30T19:08:15.062Z';

/** Profilo caldo: ha cronologia reale, quindi la libreria viene letta. */
function storiaVecchia(tmdbId = 999) {
    return {
        owner: 'u1',
        context: 'global',
        tmdbId,
        type: 'tv',
        lastWatchedAt: MESI_FA,
        createdAt: MESI_FA,
        signals: [{ type: 'watched', at: MESI_FA }]
    };
}

function semi(medium = 'tv') {
    return library.semiDi({
        userId: 'u1',
        context: 'global',
        medium,
        user: { uuid: 'addon-1' }
    });
}

const NEW_GIRL = {
    itemId: 'tmdb:1420',
    name: 'New Girl',
    type: 'series',
    mapped: false,
    removed: true,
    state: {
        timesWatched: 16,
        lastWatched: IERI_SERA,
        watched: 'tt1826940:1:14:14:eJxrt2dABwAN7gC/',
        flaggedWatched: 0,
        overallTimeWatched: 41117052
    }
};

beforeEach(() => {
    jest.clearAllMocks();
    mockHistoryDocs = [storiaVecchia()];
    mockLibraryDocs = [];
    mockLookupImdb.mockResolvedValue([]);
    mockLookupKitsu.mockResolvedValue(null);
    mockResolveImdbIds.mockResolvedValue({});
});

describe('A. lo stato di visione si legge da `state`, con fallback al primo livello', () => {
    test('legge timesWatched, lastWatched e watched da `state`', () => {
        const stato = leggiStatoStremio(NEW_GIRL);
        expect(stato.timesWatched).toBe(16);
        expect(stato.flaggedWatched).toBe(0);
        expect(stato.lastWatched.toISOString()).toBe(IERI_SERA);
        expect(stato.watched).toBe('tt1826940:1:14:14:eJxrt2dABwAN7gC/');
    });

    test('un documento vecchio con i campi al primo livello non resta invisibile', () => {
        const leggacy = { itemId: 'tmdb:8', timesWatched: 3, lastWatched: IERI_SERA, watched: 'tt1:1:1:abc' };
        const stato = leggiStatoStremio(leggacy);
        expect(stato.timesWatched).toBe(3);
        expect(stato.lastWatched.toISOString()).toBe(IERI_SERA);
        expect(stato.watched).toBe('tt1:1:1:abc');
    });

    test('`state` vince sul primo livello quando i due si contraddicono', () => {
        const contraddittorio = { timesWatched: 0, state: { timesWatched: 5 } };
        expect(leggiStatoStremio(contraddittorio).timesWatched).toBe(5);
    });

    test('una data assente non diventa «adesso»', () => {
        expect(leggiStatoStremio({ state: { timesWatched: 2 } }).lastWatched).toBeNull();
    });

    test('la stessa lettura alimenta la cronologia (fonte unica, nessun ramo parallelo)', () => {
        const dati = ProfileBuilder.datiVisioneDaStremio(NEW_GIRL);
        expect(dati.conteggio).toBe(16);
        expect(dati.ultima.toISOString()).toBe(IERI_SERA);
        expect(ProfileBuilder.datiVisioneDaStremio({ id: 'tt1' })).toEqual({ ultima: null, conteggio: null });
    });
});

describe('B. `removed` non esclude una visione', () => {
    test('New Girl: 16 episodi con `removed: true` producono un seme `watched` con la data vera', async () => {
        mockLibraryDocs = [NEW_GIRL];

        const { seeds, tipi, ultimaVisione, plays, conteggiLibreria } = await semi('tv');

        expect(seeds.has('1420')).toBe(true);
        expect(tipi.get('1420')).toBe('watched');
        expect(ultimaVisione.get('1420')).toBe(Date.parse(IERI_SERA));
        expect(plays.get('1420')).toBe(16);
        expect(conteggiLibreria.nonMappati).toBe(1);
    });

    test('un titolo rimasto in watchlist senza visione resta un segnale `library`, non `watched`', async () => {
        mockLibraryDocs = [{
            itemId: 'tmdb:555',
            name: 'Solo in watchlist',
            type: 'movie',
            removed: false,
            state: { timesWatched: 0, flaggedWatched: 0, lastWatched: null }
        }];

        const { seeds, tipi, ultimaVisione } = await semi('movie');

        expect(seeds.has('555')).toBe(true);
        expect(tipi.get('555')).toBe('library');
        expect(ultimaVisione.has('555')).toBe(false);
    });

    test('un titolo RIMOSSO e mai visto non entra nei semi', async () => {
        mockLibraryDocs = [{
            itemId: 'tmdb:556',
            name: 'Tolto dalla watchlist e mai aperto',
            type: 'movie',
            removed: true,
            state: { timesWatched: 0, flaggedWatched: 0 }
        }];

        const { seeds } = await semi('movie');
        expect(seeds.has('556')).toBe(false);
    });

    test('una puntata registrata in `state.watched` è una visione per i semi ma non per «rimuovi i visti»', async () => {
        const inCorso = {
            itemId: 'tmdb:777',
            name: 'Serie in corso',
            type: 'series',
            removed: false,
            state: { timesWatched: 0, flaggedWatched: 0, watched: 'tt1:1:3:abc' }
        };
        mockLibraryDocs = [inCorso];

        const { seeds, tipi } = await semi('tv');
        expect(seeds.has('777')).toBe(true);
        expect(tipi.get('777')).toBe('watched');
        // La regola stretta resta stretta: un episodio non è «serie completata».
        expect(eVisioneStremio(inCorso)).toBe(true);
        expect(eVisioneCompletata(inCorso)).toBe(false);
    });

    test('`flaggedWatched: 1` è una visione anche con timesWatched a 0', async () => {
        mockLibraryDocs = [{
            itemId: 'tmdb:888',
            name: 'Marcato a mano',
            type: 'movie',
            removed: true,
            state: { timesWatched: 0, flaggedWatched: 1, lastWatched: IERI_SERA }
        }];

        const { seeds, plays } = await semi('movie');
        expect(seeds.has('888')).toBe(true);
        expect(plays.get('888')).toBe(1);
    });
});

describe('C. gli id non-TMDB si risolvono o si dichiarano', () => {
    test('un `tt…` viene risolto dall’indice IMDb→TMDB, in un batch solo', async () => {
        mockResolveImdbIds.mockResolvedValue({ tt0944947: { tmdbId: 1399, type: 'tv' } });
        mockLookupImdb.mockResolvedValue([
            { imdbId: 'tt7654321', tmdbId: 'NOT_FOUND', type: 'unknown' }
        ]);
        mockLibraryDocs = [
            { itemId: 'tt0944947', name: 'Il Trono di Spade', type: 'series', removed: true, state: { timesWatched: 2, lastWatched: IERI_SERA } },
            { itemId: 'tt7654321', name: 'Film sconosciuto', type: 'movie', removed: true, state: { timesWatched: 1, lastWatched: MESI_FA } }
        ];

        const { seeds, fuoriCanone } = await semi('tv');

        expect(seeds.has('1399')).toBe(true);
        // Un batch per tutti gli id, non una chiamata per id.
        expect(mockResolveImdbIds).toHaveBeenCalledTimes(1);
        expect(mockResolveImdbIds.mock.calls[0][0]).toEqual(['tt0944947', 'tt7654321']);
        // All'archivio si chiedono solo i buchi rimasti, mai tutti di nuovo.
        expect(mockLookupImdb).toHaveBeenCalledWith(['tt7654321']);
        expect(fuoriCanone).toEqual([
            { itemId: 'tt7654321', name: 'Film sconosciuto', motivo: 'imdb-non-mappato' }
        ]);
    });

    test('un `kitsu:…` si risolve con la mappatura anime già in memoria', async () => {
        mockLookupKitsu.mockImplementation(async id => (id === '47694' ? { tmdbId: '94664', type: 'tv' } : null));
        mockLibraryDocs = [{
            itemId: 'kitsu:47694',
            name: 'Mushoku Tensei',
            type: 'anime',
            removed: true,
            state: { timesWatched: 5, lastWatched: IERI_SERA }
        }];

        const { seeds, plays } = await semi('tv');

        expect(mockLookupKitsu).toHaveBeenCalledWith('47694');
        expect(seeds.has('94664')).toBe(true);
        expect(plays.get('94664')).toBe(5);
    });

    test('un `kitsu:…` senza mappa NON sparisce: viene dichiarato fuori canone', async () => {
        mockLibraryDocs = [{
            itemId: 'kitsu:999999',
            name: 'Anime senza mappa',
            type: 'anime',
            removed: true,
            state: { timesWatched: 1, lastWatched: IERI_SERA }
        }];

        const { seeds, fuoriCanone } = await semi('tv');

        expect(seeds.has('999999')).toBe(false);
        expect(fuoriCanone).toEqual([
            { itemId: 'kitsu:999999', name: 'Anime senza mappa', motivo: 'kitsu-senza-mappa' }
        ]);
    });

    test('i segnaposto di profilo non sono titoli: si dichiarano, non si contano', async () => {
        mockLibraryDocs = [{
            itemId: 'yaca-profile-global',
            name: 'Generale',
            type: 'series',
            removed: true,
            state: { timesWatched: 0, watched: 'x:1:1:abc' }
        }];

        const { fuoriCanone } = await semi('tv');
        expect(fuoriCanone).toEqual([
            { itemId: 'yaca-profile-global', name: 'Generale', motivo: 'segnaposto-profilo' }
        ]);
    });

    test('`mapped: false` è contato, non lasciato silenzioso', async () => {
        mockLibraryDocs = [
            { itemId: 'tmdb:1', name: 'A', type: 'movie', mapped: false, removed: true, state: { timesWatched: 1, lastWatched: IERI_SERA } },
            { itemId: 'tmdb:2', name: 'B', type: 'movie', mapped: true, removed: false, state: { timesWatched: 1, lastWatched: IERI_SERA } }
        ];

        const { conteggiLibreria } = await semi('movie');
        expect(conteggiLibreria.nonMappati).toBe(1);
        expect(conteggiLibreria.visioni).toBe(2);
    });
});

describe('D. dedup: lo stesso titolo da Stremio e da Trakt è un seme solo', () => {
    test('Storia (Trakt, tmdb 94664) e Stremio (kitsu:47694 → 94664) non producono due semi', async () => {
        mockHistoryDocs = [{
            owner: 'u1',
            context: 'global',
            tmdbId: 94664,
            type: 'tv',
            lastWatchedAt: MESI_FA,
            createdAt: MESI_FA,
            signals: [{ type: 'watched', at: MESI_FA }]
        }];
        mockLookupKitsu.mockResolvedValue({ tmdbId: '94664', type: 'tv' });
        mockLibraryDocs = [{
            itemId: 'kitsu:47694',
            name: 'Mushoku Tensei',
            type: 'anime',
            removed: true,
            state: { timesWatched: 4, lastWatched: IERI_SERA }
        }];

        const { seeds, counts } = await semi('tv');

        const occorrenze = [...seeds.keys()].filter(id => id === '94664');
        expect(occorrenze).toHaveLength(1);
        expect(counts.watched).toBe(1);
    });
});
