/**
 * Ticket 03 — «bambini» isola anche i SEMI: la libreria dell'account (che è di tutti)
 * non diventa mai un seme di un profilo Bambini. La storia che resta è la SUA
 * (`context = profileId`).
 */
let mockHistoryDocs = [];
const mockHistoryFind = jest.fn(() => ({ lean: async () => mockHistoryDocs }));
const mockLibraryFind = jest.fn(() => ({ lean: async () => [
    { addonUuid: 'addon-1', tmdbId: 999, type: 'movie', itemId: 'tt999', state: { timesWatched: 3 } }
] }));

jest.mock('../src/library/models', () => ({
    WatchHistory: { getModel: () => ({ db: { readyState: 1 }, find: mockHistoryFind }) },
    UserLibraryItem: { getModel: () => ({ db: { readyState: 1 }, find: mockLibraryFind }) }
}));

const library = require('../src/library');

const storiaDelBambino = [
    {
        owner: 'u1',
        context: 'p-bambini',
        tmdbId: 11,
        type: 'movie',
        lastWatchedAt: new Date(),
        signals: [{ type: 'watched', at: new Date() }]
    }
];

describe('semiDi con isolaSemi (profilo Bambini)', () => {
    beforeEach(() => {
        mockHistoryDocs = storiaDelBambino;
        mockHistoryFind.mockClear();
        mockLibraryFind.mockClear();
    });

    it('non legge la libreria condivisa dell\'account: i semi vengono solo dalla storia del profilo', async () => {
        const esito = await library.semiDi({
            userId: 'u1',
            context: 'p-bambini',
            medium: 'movie',
            user: { uuid: 'addon-1' },
            isolaSemi: true
        });

        expect(mockLibraryFind).not.toHaveBeenCalled();
        expect(esito.seeds.has('11')).toBe(true);
        expect(esito.seeds.has('999')).toBe(false);
    });

    it('senza isolamento la stessa storia legge anche la libreria', async () => {
        const esito = await library.semiDi({
            userId: 'u1',
            context: 'p-adulto',
            medium: 'movie',
            user: { uuid: 'addon-1' },
            isolaSemi: false
        });

        expect(mockLibraryFind).toHaveBeenCalled();
        expect(esito.seeds.has('999')).toBe(true);
    });
});
