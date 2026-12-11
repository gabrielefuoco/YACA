/**
 * tests/profileBuilder.test.js
 *
 * Il costruttore di profilo non scrive più cronologia: `appendToHistory` e
 * `registraVisione` sono state rimosse insieme al fan-out. La scrittura della
 * cronologia passa da `syncUserHistory` (Trakt) e `syncStremioData` (Stremio),
 * provate dai loro test. Qui resta il controllo che il modulo sia caricabile e
 * che non esponga più i vecchi ingressi.
 */

const ProfileBuilder = require('../src/profile/ProfileBuilder');

jest.mock('../src/models/TasteProfile', () => ({
    updateOne: jest.fn().mockResolvedValue({ acknowledged: true })
}));
jest.mock('../src/models/AddonConfig', () => ({
    updateOne: jest.fn().mockResolvedValue({ acknowledged: true })
}));
jest.mock('../src/models/UserAccount', () => ({
    findOne: jest.fn().mockReturnValue({ lean: jest.fn().mockResolvedValue(null) })
}));
jest.mock('../src/library/models/WatchHistory', () => ({
    find: jest.fn().mockReturnValue({ lean: jest.fn().mockResolvedValue([]) }),
    bulkWrite: jest.fn().mockResolvedValue({ ok: 1 }),
    getModel: function () { return this; }
}));
jest.mock('../src/indice', () => ({
    resolveImdbIds: jest.fn().mockResolvedValue({})
}));

const WatchHistory = require('../src/library/models/WatchHistory');

describe('ProfileBuilder', () => {
    beforeEach(() => {
        jest.clearAllMocks();
        WatchHistory.find.mockReturnValue({ lean: jest.fn().mockResolvedValue([]) });
    });

    it('non espone più appendToHistory', () => {
        expect(ProfileBuilder.appendToHistory).toBeUndefined();
    });

    it('non espone più il fan-out sui contesti', () => {
        expect(ProfileBuilder._resolveAllContexts).toBeUndefined();
    });

    it('legge i dati di visione da Stremio invece di inventarli', () => {
        const dati = ProfileBuilder.datiVisioneDaStremio({
            state: { lastWatched: '2026-05-29T19:51:21.453Z', timesWatched: 2 }
        });
        expect(dati.ultima.toISOString()).toBe('2026-05-29T19:51:21.453Z');
        expect(dati.conteggio).toBe(2);
    });

    describe('FIX 2: merge segnali per tmdbId e precedenza in syncStremioData', () => {
        it('stesso tmdbId prima library poi loved (in batch o da DB) => resta loved', async () => {
            await ProfileBuilder.syncStremioData('u_merge_1', {
                library: [
                    { id: 'tmdb:603', type: 'movie', state: { timesWatched: 0 } },
                    { id: 'tmdb:603', type: 'movie', state: { rating: 'loved' } }
                ]
            }, 'global');

            expect(WatchHistory.bulkWrite).toHaveBeenCalledTimes(1);
            const ops1 = WatchHistory.bulkWrite.mock.calls[0][0];
            expect(ops1).toHaveLength(1);
            expect(ops1[0].updateOne.update.$set.signals).toEqual([
                { type: 'loved', source: 'stremio' }
            ]);

            jest.clearAllMocks();
            WatchHistory.find.mockReturnValue({
                lean: jest.fn().mockResolvedValue([
                    { tmdbId: 603, type: 'movie', source: 'stremio', signals: [{ type: 'library', source: 'stremio' }] }
                ])
            });

            await ProfileBuilder.syncStremioData('u_merge_1', {
                loved: [{ id: 'tmdb:603', type: 'movie' }]
            }, 'global');

            const ops2 = WatchHistory.bulkWrite.mock.calls[0][0];
            expect(ops2[0].updateOne.update.$set.signals).toEqual([
                { type: 'loved', source: 'stremio' }
            ]);
        });

        it('stesso tmdbId prima loved poi library => library non sovrascrive loved', async () => {
            await ProfileBuilder.syncStremioData('u_merge_2', {
                loved: [{ id: 'tmdb:155', type: 'movie' }],
                library: [{ id: 'tmdb:155', type: 'movie', state: { timesWatched: 0, flaggedWatched: 0 } }]
            }, 'global');

            expect(WatchHistory.bulkWrite).toHaveBeenCalledTimes(1);
            const ops = WatchHistory.bulkWrite.mock.calls[0][0];
            expect(ops).toHaveLength(1);
            expect(ops[0].updateOne.update.$set.signals).toEqual([
                { type: 'loved', source: 'stremio' }
            ]);
        });

        it('emette watched quando timesWatched > 0 o flaggedWatched === 1 in library', async () => {
            await ProfileBuilder.syncStremioData('u_watched', {
                library: [
                    {
                        id: 'tmdb:27205',
                        type: 'movie',
                        state: { timesWatched: 2, lastWatched: '2026-05-29T19:51:21.453Z' }
                    },
                    {
                        id: 'tmdb:1399',
                        type: 'series',
                        state: { timesWatched: 0, flaggedWatched: 1 }
                    },
                    {
                        id: 'tmdb:550',
                        type: 'movie',
                        state: { timesWatched: 0, flaggedWatched: 0 }
                    }
                ]
            }, 'global');

            const ops = WatchHistory.bulkWrite.mock.calls[0][0];
            const byId = new Map(ops.map(op => [op.updateOne.filter.tmdbId, op.updateOne.update]));

            expect(byId.get(27205).$set.signals).toEqual([
                { type: 'watched', source: 'stremio', at: new Date('2026-05-29T19:51:21.453Z') }
            ]);
            expect(byId.get(27205).$max.episodesWatched).toBe(2);

            expect(byId.get(1399).$set.signals).toEqual([
                { type: 'watched', source: 'stremio' }
            ]);

            expect(byId.get(550).$set.signals).toEqual([
                { type: 'library', source: 'stremio' }
            ]);
        });

        it('rispetta state.rating numerico e non sovrascrive un segnale forte già in DB', async () => {
            WatchHistory.find.mockReturnValue({
                lean: jest.fn().mockResolvedValue([
                    { tmdbId: 999, type: 'movie', source: 'stremio', signals: [{ type: 'liked', source: 'stremio' }] }
                ])
            });

            await ProfileBuilder.syncStremioData('u_rating', {
                library: [
                    { id: 'tmdb:999', type: 'movie', state: { timesWatched: 0 } },
                    { id: 'tmdb:888', type: 'movie', state: { rating: 8 } }
                ]
            }, 'global');

            const ops = WatchHistory.bulkWrite.mock.calls[0][0];
            const byId = new Map(ops.map(op => [op.updateOne.filter.tmdbId, op.updateOne.update]));

            expect(byId.get(999).$set.signals).toEqual([
                { type: 'liked', source: 'stremio' }
            ]);
            expect(byId.get(888).$set.signals).toEqual([
                { type: 'liked', source: 'stremio' }
            ]);
        });
    });
});
