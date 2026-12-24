/**
 * tests/watchHistoryPerMedium.test.js
 *
 * Handoff v3 — Ticket 06: WatchHistory indicizzata per `{ owner, context, tmdbId, type }`.
 *
 * Cosa MISURA:
 * - Lo schema Mongoose di `WatchHistory` dichiara l'indice unico
 *   `{ owner: 1, context: 1, tmdbId: 1, type: 1 }`;
 * - `syncStremioData` e `syncUserHistory` (Trakt) trattano `movie:1420` e `tv:1420` come due
 *   documenti distinti (filtri bulkWrite includono `type`, segnali non si fondono fra medium);
 * - `backfillCronologia` copia entrambi i documenti usando il filtro per `(owner, context, tmdbId, type)`;
 * - `scripts/migra-watchhistory-indice-medium.js`: dry-run non altera gli indici, `--apply`
 *   crea prima il nuovo indice poi rimuove il vecchio, e si ferma in sicurezza (fail-closed)
 *   su documenti senza `type` valido o duplicati.
 */

const WatchHistory = require('../src/library/models/WatchHistory');
const ProfileBuilder = require('../src/profile/ProfileBuilder');
const { backfillCronologia, chiaveCronologia } = require('../src/library/reader');
const {
    VECCHIO_INDICE_KEY,
    NUOVO_INDICE_KEY,
    migraIndiceWatchHistory
} = require('../scripts/migra-watchhistory-indice-medium');

jest.mock('../src/models/TasteProfile', () => ({
    updateOne: jest.fn().mockResolvedValue({ acknowledged: true })
}));
jest.mock('../src/models/AddonConfig', () => ({
    findOne: jest.fn().mockReturnValue({ lean: jest.fn().mockResolvedValue(null) }),
    updateOne: jest.fn().mockResolvedValue({ acknowledged: true })
}));
jest.mock('../src/configurazione', () => ({
    accountDi: jest.fn().mockResolvedValue(null),
    chiaveGlobale: jest.fn(() => 'chiave-finta'),
    chiaveEffettiva: jest.fn(() => ({ chiave: 'chiave-finta', motivo: null }))
}));
jest.mock('../src/indice', () => ({
    resolveImdbIds: jest.fn().mockResolvedValue({})
}));

describe('WatchHistory schema — indice unico per medium', () => {
    it('dichiara indice unico { owner: 1, context: 1, tmdbId: 1, type: 1 } e non più senza type', () => {
        const indexes = WatchHistory.schema.indexes();
        const unici = indexes.filter(([, opts]) => opts && opts.unique);

        expect(unici.some(([key]) =>
            key.owner === 1 && key.context === 1 && key.tmdbId === 1 && key.type === 1
        )).toBe(true);

        expect(unici.some(([key]) =>
            key.owner === 1 && key.context === 1 && key.tmdbId === 1 && !('type' in key)
        )).toBe(false);
    });

    it('chiaveCronologia normalizza series/anime a tv', () => {
        expect(chiaveCronologia('movie', 1420)).toBe('movie:1420');
        expect(chiaveCronologia('tv', 1420)).toBe('tv:1420');
        expect(chiaveCronologia('series', 1420)).toBe('tv:1420');
        expect(chiaveCronologia('anime', 1420)).toBe('tv:1420');
    });
});

describe('ProfileBuilder e backfill — coesistenza movie:1420 e tv:1420', () => {
    beforeEach(() => {
        jest.clearAllMocks();
        jest.spyOn(WatchHistory, 'find').mockReturnValue({ lean: jest.fn().mockResolvedValue([]) });
        jest.spyOn(WatchHistory, 'bulkWrite').mockResolvedValue({ ok: 1 });
        jest.spyOn(WatchHistory, 'countDocuments').mockResolvedValue(0);
    });

    afterEach(() => {
        jest.restoreAllMocks();
    });

    it('syncStremioData genera due upsert distinti per movie:1420 e tv:1420 senza confondere i segnali', async () => {
        await ProfileBuilder.syncStremioData('u1', {
            loved: [{ id: 'tmdb:1420', type: 'movie' }],
            library: [{ id: 'tmdb:1420', type: 'series', state: { timesWatched: 3 } }]
        }, 'p1');

        expect(WatchHistory.bulkWrite).toHaveBeenCalledTimes(1);
        const ops = WatchHistory.bulkWrite.mock.calls[0][0];
        expect(ops).toHaveLength(2);

        const movieOp = ops.find(op => op.updateOne.filter.type === 'movie');
        const tvOp = ops.find(op => op.updateOne.filter.type === 'tv');
        expect(movieOp).toBeDefined();
        expect(tvOp).toBeDefined();
        expect(movieOp.updateOne.filter).toEqual({ owner: 'u1', context: 'p1', tmdbId: 1420, type: 'movie' });
        expect(tvOp.updateOne.filter).toEqual({ owner: 'u1', context: 'p1', tmdbId: 1420, type: 'tv' });
        expect(movieOp.updateOne.update.$set.signals).toEqual([{ type: 'loved', source: 'stremio' }]);
        expect(tvOp.updateOne.update.$set.signals).toEqual([{ type: 'watched', source: 'stremio' }]);
        expect(tvOp.updateOne.update.$max.episodesWatched).toBe(3);
    });

    it('syncUserHistory (Trakt) mantiene separati movie:1420 e tv:1420', async () => {
        await ProfileBuilder.syncUserHistory('u1', 'p1', [
            { movie: { ids: { tmdb: 1420 } }, rating: 9, watched_at: '2026-12-01T10:00:00.000Z' },
            { show: { ids: { tmdb: 1420 } }, episode: { season: 1, number: 1 }, watched_at: '2026-12-02T10:00:00.000Z' },
            { show: { ids: { tmdb: 1420 } }, episode: { season: 1, number: 2 }, watched_at: '2026-12-03T10:00:00.000Z' }
        ]);

        expect(WatchHistory.bulkWrite).toHaveBeenCalledTimes(1);
        const ops = WatchHistory.bulkWrite.mock.calls[0][0];
        const movieOp = ops.find(op => op.updateOne.filter.type === 'movie');
        const tvOp = ops.find(op => op.updateOne.filter.type === 'tv');
        expect(movieOp.updateOne.update.$max.episodesWatched).toBe(1);
        expect(tvOp.updateOne.update.$max.episodesWatched).toBe(2);
    });

    it('backfillCronologia include type nel filtro updateOne', async () => {
        WatchHistory.find.mockReturnValue({
            lean: jest.fn().mockResolvedValue([
                { owner: 'u1', context: 'global', tmdbId: 1420, type: 'movie', signals: [] },
                { owner: 'u1', context: 'global', tmdbId: 1420, type: 'tv', signals: [] }
            ])
        });

        await backfillCronologia({ owner: 'u1', targetContext: 'p2' });

        expect(WatchHistory.bulkWrite).toHaveBeenCalledTimes(1);
        const ops = WatchHistory.bulkWrite.mock.calls[0][0];
        expect(ops).toHaveLength(2);
        expect(ops[0].updateOne.filter).toEqual({ owner: 'u1', context: 'p2', tmdbId: 1420, type: 'movie' });
        expect(ops[1].updateOne.filter).toEqual({ owner: 'u1', context: 'p2', tmdbId: 1420, type: 'tv' });
    });
});

describe('scripts/migra-watchhistory-indice-medium.js', () => {
    function makeFakeDb({ docs = [], indici = [] }) {
        const azioni = [];
        const statoIndici = indici.map(i => ({ ...i, key: { ...i.key } }));

        const col = {
            countDocuments: async (filtro = {}) => {
                if (filtro.type && filtro.type.$nin) {
                    return docs.filter(d => !filtro.type.$nin.includes(d.type)).length;
                }
                return docs.length;
            },
            aggregate: () => ({
                toArray: async () => {
                    const gruppi = new Map();
                    for (const d of docs) {
                        const k = `${d.owner}|${d.context}|${d.tmdbId}|${d.type}`;
                        gruppi.set(k, (gruppi.get(k) || 0) + 1);
                    }
                    return [...gruppi.entries()]
                        .filter(([, count]) => count > 1)
                        .map(([id, count]) => ({ _id: id, count }));
                }
            }),
            indexes: async () => statoIndici.map(i => ({ ...i, key: { ...i.key } })),
            createIndex: async (key, opts) => {
                const name = 'owner_1_context_1_tmdbId_1_type_1';
                azioni.push(`create:${name}`);
                statoIndici.push({ name, key: { ...key }, unique: Boolean(opts?.unique) });
                return name;
            },
            dropIndex: async (name) => {
                azioni.push(`drop:${name}`);
                const idx = statoIndici.findIndex(i => i.name === name);
                if (idx >= 0) statoIndici.splice(idx, 1);
            }
        };

        return { db: { collection: () => col }, azioni, statoIndici };
    }

    it('dry-run non modifica gli indici e riporta conteggi prima/dopo', async () => {
        const fake = makeFakeDb({
            docs: [
                { owner: 'u1', context: 'p1', tmdbId: 550, type: 'movie' },
                { owner: 'u1', context: 'p1', tmdbId: 1420, type: 'tv' }
            ],
            indici: [{ name: 'owner_1_context_1_tmdbId_1', key: VECCHIO_INDICE_KEY, unique: true }]
        });

        const esito = await migraIndiceWatchHistory({ apply: false, db: fake.db });
        expect(esito).toMatchObject({
            apply: false,
            totalePrima: 2,
            totaleDopo: 2,
            senzaType: 0,
            vecchioPresente: true,
            nuovoPresente: false,
            creatoNuovo: false,
            rimossoVecchio: false
        });
        expect(fake.azioni).toEqual([]);
    });

    it('--apply crea prima il nuovo indice poi rimuove il vecchio', async () => {
        const fake = makeFakeDb({
            docs: [
                { owner: 'u1', context: 'p1', tmdbId: 1420, type: 'movie' },
                { owner: 'u1', context: 'p1', tmdbId: 1420, type: 'tv' }
            ],
            indici: [{ name: 'owner_1_context_1_tmdbId_1', key: VECCHIO_INDICE_KEY, unique: true }]
        });

        const esito = await migraIndiceWatchHistory({ apply: true, db: fake.db });
        expect(esito.creatoNuovo).toBe(true);
        expect(esito.rimossoVecchio).toBe(true);
        expect(esito.totalePrima).toBe(2);
        expect(esito.totaleDopo).toBe(2);
        expect(fake.azioni).toEqual([
            'create:owner_1_context_1_tmdbId_1_type_1',
            'drop:owner_1_context_1_tmdbId_1'
        ]);
        expect(fake.statoIndici).toEqual([
            { name: 'owner_1_context_1_tmdbId_1_type_1', key: { ...NUOVO_INDICE_KEY }, unique: true }
        ]);
    });

    it('fail-closed: rifiuta la migrazione se ci sono documenti senza type valido o duplicati', async () => {
        const senzaType = makeFakeDb({
            docs: [{ owner: 'u1', context: 'p1', tmdbId: 550 }],
            indici: [{ name: 'owner_1_context_1_tmdbId_1', key: VECCHIO_INDICE_KEY, unique: true }]
        });
        await expect(migraIndiceWatchHistory({ apply: true, db: senzaType.db }))
            .rejects.toThrow(/senza type valido/i);
        expect(senzaType.azioni).toEqual([]);

        const duplicati = makeFakeDb({
            docs: [
                { owner: 'u1', context: 'p1', tmdbId: 1420, type: 'movie' },
                { owner: 'u1', context: 'p1', tmdbId: 1420, type: 'movie' }
            ],
            indici: [{ name: 'owner_1_context_1_tmdbId_1', key: VECCHIO_INDICE_KEY, unique: true }]
        });
        await expect(migraIndiceWatchHistory({ apply: true, db: duplicati.db }))
            .rejects.toThrow(/duplicati/i);
        expect(duplicati.azioni).toEqual([]);
    });
});
