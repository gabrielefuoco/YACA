/**
 * tests/librarySyncPosterRefresh.test.js
 *
 * Riscrittura delle copertine YACA al sync (ticket 06, Q25):
 * - item con `/erdb-poster/...` o `/images/poster/...` ⇒ riscritto dal pattern corrente dell'account
 * - poster esterno (TMDB, Kitsu, custom) ⇒ invariato
 * - diagnostica nei log del sync con il conteggio delle copertine riscritte
 */

jest.mock('../src/models/ImdbToTmdbMapping', () => ({
    find: jest.fn(() => ({ lean: jest.fn().mockResolvedValue([]) }))
}));

const LibrarySyncService = require('../src/library/ingestion/LibrarySyncService');
const UserLibraryItem = require('../src/library/models/UserLibraryItem');
const UserAccount = require('../src/models/UserAccount');
const AddonConfig = require('../src/models/AddonConfig');
const { stremioClient } = require('../src/stremio');
const { ART_PRESETS } = require('../src/stremio/artPatterns');

const HOST = 'https://yaca.test';
const TMDB = 'https://image.tmdb.org/t/p/w500/kwXG1DSpciHsBvcBojqMqGkU7pe.jpg';

const PICTORIUM_CONFIG = {
    preset: 'pictorium',
    patterns: { ...ART_PRESETS.pictorium.patterns },
    keys: {
        pictorium_u: 'utente-1',
        pictorium_key: 'pk-secret',
        rpdb_key: '',
        top_key: ''
    },
    language: 'it-IT',
    blur: 'false',
    rv: 'rev1'
};

describe('sync: riscrittura copertine YACA dal pattern corrente (Q25)', () => {
    let previousHost;

    beforeEach(() => {
        previousHost = process.env.HOST_URL;
        process.env.HOST_URL = HOST;
    });

    afterEach(() => {
        jest.restoreAllMocks();
        if (previousHost === undefined) delete process.env.HOST_URL;
        else process.env.HOST_URL = previousHost;
    });

    const mountSync = (stremioItems, storedDocs = [], artConfig = PICTORIUM_CONFIG) => {
        jest.spyOn(UserAccount, 'findOne').mockResolvedValue({
            userId: 'u1',
            addonUuid: 'uuid-sync',
            apiKeys: { stremio: 'key' },
            artConfig
        });
        jest.spyOn(AddonConfig, 'findOne').mockResolvedValue({
            uuid: 'uuid-sync',
            save: jest.fn().mockResolvedValue(true),
            syncStatus: {}
        });
        stremioClient.post = jest.fn().mockResolvedValue({ data: { result: stremioItems } });

        const stored = storedDocs.map(d => ({ ...d }));
        jest.spyOn(UserLibraryItem, 'find').mockReturnValue({
            lean: jest.fn().mockResolvedValue(stored),
            sort: jest.fn().mockResolvedValue(stored)
        });
        jest.spyOn(UserLibraryItem.collection, 'find').mockReturnValue({
            toArray: jest.fn().mockResolvedValue(stored)
        });
        jest.spyOn(UserLibraryItem.collection, 'updateOne').mockResolvedValue({ modifiedCount: 1 });
        jest.spyOn(UserLibraryItem.collection, 'updateMany').mockResolvedValue({ modifiedCount: 0 });
        return jest.spyOn(UserLibraryItem, 'bulkWrite').mockResolvedValue({});
    };

    const posterScritto = (bulkWrite) => {
        const ops = bulkWrite.mock.calls[0][0];
        return ops[0].updateOne.update.$set.poster;
    };

    test('item già mapped: true con /erdb-poster/... ⇒ riscritto con URL del pattern e loggato', async () => {
        const vecchio = `${HOST}/erdb-poster/tmdb-movie-12477-deadbeef_ITA.jpg`;
        const logSpy = jest.spyOn(console, 'log').mockImplementation(() => {});
        const bulkWrite = mountSync(
            [{ _id: 'tt0095327', name: 'La tomba delle lucciole', type: 'movie', poster: vecchio }],
            [{ itemId: 'tt0095327', mapped: true, poster: vecchio }]
        );

        await LibrarySyncService.syncLibraryForUser('u1');

        expect(posterScritto(bulkWrite)).toBe(
            'https://pictorium.elfhosted.com/api/poster/movie/12477?u=utente-1&api_key=pk-secret&rv=rev1&fmt=jpeg'
        );
        expect(logSpy).toHaveBeenCalledWith(
            expect.stringContaining('[LibrarySync] Copertine YACA riscritte dal pattern: 1/1')
        );
    });

    test('item con URL legacy /images/poster/... ⇒ riscritto con URL del pattern', async () => {
        const vecchio = `${HOST}/images/poster/movie/tt0095327/ITA/23?t=1783098497462`;
        const bulkWrite = mountSync(
            [{ _id: 'tt0095327', name: 'La tomba delle lucciole', type: 'movie', poster: vecchio }]
        );

        await LibrarySyncService.syncLibraryForUser('u1');

        expect(posterScritto(bulkWrite)).toBe(
            'https://pictorium.elfhosted.com/api/poster/movie/tt0095327?u=utente-1&api_key=pk-secret&rv=rev1&fmt=jpeg'
        );
    });

    test('item con poster TMDB ⇒ invariato', async () => {
        const bulkWrite = mountSync(
            [{ _id: 'tt0111161', name: 'Le ali della libertà', type: 'movie', poster: TMDB }],
            [{ itemId: 'tt0111161', mapped: true, poster: 'https://image.tmdb.org/t/p/w500/vecchio.jpg' }]
        );

        await LibrarySyncService.syncLibraryForUser('u1');

        expect(posterScritto(bulkWrite)).toBe(TMDB);
    });

    test('poster /erdb-poster/... ripristinato dall\'archivio (Stremio manda null) ⇒ riscritto dal pattern', async () => {
        const vecchio = `${HOST}/erdb-poster/tmdb-movie-12477-deadbeef_ITA.jpg`;
        const bulkWrite = mountSync(
            [{ _id: 'tt0095327', name: 'La tomba delle lucciole', type: 'movie', poster: null }],
            [{ itemId: 'tt0095327', mapped: true, poster: vecchio }]
        );

        await LibrarySyncService.syncLibraryForUser('u1');

        expect(posterScritto(bulkWrite)).toBe(
            'https://pictorium.elfhosted.com/api/poster/movie/12477?u=utente-1&api_key=pk-secret&rv=rev1&fmt=jpeg'
        );
    });

    test('senza pattern configurato l\'URL /erdb-poster/... resta invariata e viene loggata come rimasta', async () => {
        const vecchio = `${HOST}/erdb-poster/tmdb-movie-12477-deadbeef_ITA.jpg`;
        const logSpy = jest.spyOn(console, 'log').mockImplementation(() => {});
        const bulkWrite = mountSync(
            [{ _id: 'tt0095327', name: 'La tomba delle lucciole', type: 'movie', poster: vecchio }],
            [],
            null
        );

        await LibrarySyncService.syncLibraryForUser('u1');

        expect(posterScritto(bulkWrite)).toBe(vecchio);
        expect(logSpy).toHaveBeenCalledWith(
            expect.stringContaining('[LibrarySync] Copertine YACA riscritte dal pattern: 0/1 (1 invariate')
        );
    });
});
