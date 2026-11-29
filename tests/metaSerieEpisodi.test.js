/**
 * Le serie con id IMDb (watchlist) si aprono come un FILM: nessuna stagione, nessun episodio.
 *
 * 29/11/2026 — `GET /:user/:ver/meta/series/tt1442449.json` rispondeva `type: "series"` con
 * `videos: []`. La causa non era il tipo: era che gli episodi venivano chiesti a TMDB con l'id
 * **prefissato** (`/tv/tmdb:46296` → 404), perche' l'indice locale restituisce `tmdb:46296`
 * mentre MongoDB e TMDB restituiscono `46296`. Il secondo download, vuoto, cancellava la
 * griglia appena ottenuta dal primo.
 *
 * Questi test falliscono prima della correzione e passano dopo.
 */

jest.mock('../src/clients', () => ({
    translateImdbToTmdb: jest.fn()
}));

jest.mock('../src/cache', () => ({
    leggi: jest.fn(async () => ({ status: 'miss', value: undefined })),
    scrivi: jest.fn(async () => {})
}));

jest.mock('../src/clients/tmdb', () => ({
    getTmdbMetaDetails: jest.fn(),
    fetchTmdbEpisodes: jest.fn(),
    createTmdbClient: jest.fn(() => ({})),
    resolveImdbId: jest.fn(async () => null)
}));

jest.mock('../src/indice', () => ({
    getMetaDetails: jest.fn(),
    schedulePromotion: jest.fn(),
    resolveTmdbToImdb: jest.fn(async () => null)
}));

const mockAnimeMappingStore = {
    statoAnime: jest.fn(() => null),
    resolveKitsu: jest.fn(() => null),
    resolveKitsuMovie: jest.fn(() => null),
    resolveTmdbFromKitsu: jest.fn(() => null),
    isAnimeTmdbId: jest.fn(() => false)
};

jest.mock('../src/anime', () => ({
    ...jest.requireActual('../src/anime'),
    animeMappingStore: mockAnimeMappingStore
}));

const cache = require('../src/cache');
const indice = require('../src/indice');
const { translateImdbToTmdb } = require('../src/clients');
const { getTmdbMetaDetails, fetchTmdbEpisodes } = require('../src/clients/tmdb');
const { metaHandler } = require('../src/stremio/meta');

const CONFIG_UTENTE = { apiKeys: { tmdb: 'chiave-di-prova' } };

const EPISODI = [
    { id: 'tt1442449:1:1', title: 'Il sanguinario', season: 1, episode: 1 },
    { id: 'tt1442449:1:2', title: 'La sfida', season: 1, episode: 2 },
    { id: 'tt1442449:1:3', title: 'Il lupo', season: 1, episode: 3 }
];

/** Scheda dell'indice locale: ricca, ma **senza** episodi (il dump non li contiene). */
function metaDaIndice() {
    return {
        id: 'tmdb:46296',
        type: 'series',
        name: 'Spartacus',
        description: 'Roma, prima della caduta.',
        _numberOfSeasons: 3,
        _originalLanguage: 'en'
    };
}

describe('Meta serie: gli episodi non si perdono per strada', () => {
    beforeEach(() => {
        jest.clearAllMocks();
        // L'indice locale restituisce l'id **con** il prefisso: e' la forma che rompeva la URL.
        translateImdbToTmdb.mockResolvedValue({ id: 'tmdb:46296', type: 'series' });
        indice.getMetaDetails.mockResolvedValue(metaDaIndice());
        // Fedele a TMDB: con il prefisso la richiesta e' 404, quindi zero episodi.
        fetchTmdbEpisodes.mockImplementation(async (_client, tmdbId) =>
            (/^\d+$/.test(String(tmdbId)) ? EPISODI : [])
        );
    });

    afterEach(() => {
        jest.restoreAllMocks();
    });

    test('serie con id IMDb (indice locale) esce con gli episodi, non con videos vuoto', async () => {
        getTmdbMetaDetails.mockResolvedValue({
            id: 'tmdb:46296',
            type: 'series',
            name: 'Spartacus',
            videos: EPISODI
        });
        const warn = jest.spyOn(console, 'warn').mockImplementation(() => {});

        const res = await metaHandler({ type: 'series', id: 'tt1442449' }, CONFIG_UTENTE);

        expect(res.meta).not.toBeNull();
        expect(res.meta.type).toBe('series');
        expect(Array.isArray(res.meta.videos)).toBe(true);
        expect(res.meta.videos).toHaveLength(EPISODI.length);
        expect(warn).not.toHaveBeenCalledWith(expect.stringContaining('serie senza episodi'));

        // Nessuna chiamata a TMDB con l'id prefissato: e' quella che rispondeva 404.
        for (const chiamata of fetchTmdbEpisodes.mock.calls) {
            expect(String(chiamata[1])).toMatch(/^\d+$/);
        }
        expect(cache.scrivi.mock.calls[0][2]).toEqual({});
    });

    test('una voce di cache serie senza episodi non viene servita come fresca: si ricostruisce', async () => {
        cache.leggi.mockResolvedValueOnce({
            status: 'fresh',
            value: { id: 'tt1442449', type: 'series', name: 'Spartacus', videos: [] }
        });
        getTmdbMetaDetails.mockResolvedValue({
            id: 'tmdb:46296',
            type: 'series',
            name: 'Spartacus',
            videos: EPISODI
        });
        const warn = jest.spyOn(console, 'warn').mockImplementation(() => {});

        const res = await metaHandler({ type: 'series', id: 'tt1442449' }, CONFIG_UTENTE);

        expect(res.meta.videos).toHaveLength(EPISODI.length);
        expect(warn).toHaveBeenCalledWith(expect.stringContaining('motivo=cache_senza_episodi'));
        // La voce monca e' stata riscritta: la cache guarisce da sola.
        expect(cache.scrivi).toHaveBeenCalledTimes(1);
        expect(cache.scrivi.mock.calls[0][0].dipendenze.varia.id).toBe('46296');
    });

    test('se gli episodi non arrivano, il perche\' e\' un motivo dichiarato e la voce vive poco', async () => {
        getTmdbMetaDetails.mockResolvedValue(null);
        fetchTmdbEpisodes.mockResolvedValue([]);
        const warn = jest.spyOn(console, 'warn').mockImplementation(() => {});

        const res = await metaHandler({ type: 'series', id: 'tt1442449' }, CONFIG_UTENTE);

        expect(res.meta.videos || []).toHaveLength(0);
        expect(warn).toHaveBeenCalledWith(expect.stringContaining('motivo=tmdb_senza_episodi'));
        // Col TTL pieno (6 h) la scheda monca resterebbe congelata per mezza giornata.
        expect(cache.scrivi).toHaveBeenCalledTimes(1);
        expect(cache.scrivi.mock.calls[0][2]).toEqual({ ttl: 60000 });
    });

    test('id TMDB non risolvibile dichiara il motivo invece di restituire { meta: null } in silenzio', async () => {
        translateImdbToTmdb.mockResolvedValue(null);
        const warn = jest.spyOn(console, 'warn').mockImplementation(() => {});

        const res = await metaHandler({ type: 'series', id: 'tt9999999' }, CONFIG_UTENTE);

        expect(res).toEqual({ meta: null });
        expect(warn).toHaveBeenCalledWith(expect.stringContaining('motivo=tmdb_id_non_valido'));
        expect(warn).toHaveBeenCalledWith(expect.stringContaining('id=tt9999999'));
    });

    test('prefisso id non riconosciuto dichiara il motivo prima di restituire { meta: null }', async () => {
        const warn = jest.spyOn(console, 'warn').mockImplementation(() => {});

        const res = await metaHandler({ type: 'series', id: 'altro:123' }, CONFIG_UTENTE);

        expect(res).toEqual({ meta: null });
        expect(warn).toHaveBeenCalledWith(expect.stringContaining('motivo=prefisso_id_non_riconosciuto'));
        expect(warn).toHaveBeenCalledWith(expect.stringContaining('id=altro:123'));
    });

    test('tmdbId valido ma scheda assente su indice e TMDB dichiara motivo=meta_non_trovato', async () => {
        indice.getMetaDetails.mockResolvedValueOnce(null);
        getTmdbMetaDetails.mockResolvedValueOnce(null);
        const warn = jest.spyOn(console, 'warn').mockImplementation(() => {});

        const res = await metaHandler({ type: 'series', id: 'tt1442449' }, CONFIG_UTENTE);

        expect(res).toEqual({ meta: null });
        expect(warn).toHaveBeenCalledWith(expect.stringContaining('motivo=meta_non_trovato'));
        expect(warn).toHaveBeenCalledWith(expect.stringContaining('tmdb=46296'));
    });
});
