/**
 * Ticket 05 — Cache: serve-stale su errore (Q12) e invalidazione al salvataggio della config arte (Q24).
 */

const mockRedisState = {
    kv: new Map(), // key -> { value, expiresAt }
    sets: new Map(), // key -> { members: Set, expiresAt }
    lastSetArgs: new Map(), // key -> { px, value }
    isAvailable: true,
    reset() {
        this.kv.clear();
        this.sets.clear();
        this.lastSetArgs.clear();
        this.isAvailable = true;
    },
    _isExpired(entry) {
        return entry && entry.expiresAt !== null && Date.now() >= entry.expiresAt;
    }
};

jest.mock('../src/cache/redisClient', () => ({
    get isAvailable() {
        return mockRedisState.isAvailable;
    },
    async get(key) {
        const entry = mockRedisState.kv.get(key);
        if (!entry) return null;
        if (mockRedisState._isExpired(entry)) {
            mockRedisState.kv.delete(key);
            return null;
        }
        return entry.value;
    },
    async set(key, value, mode, duration) {
        let expiresAt = null;
        let px = null;
        if (mode === 'PX' && Number.isFinite(duration)) {
            px = duration;
            expiresAt = Date.now() + duration;
        } else if (mode === 'EX' && Number.isFinite(duration)) {
            px = duration * 1000;
            expiresAt = Date.now() + duration * 1000;
        }
        mockRedisState.kv.set(key, { value, expiresAt });
        mockRedisState.lastSetArgs.set(key, { px, value });
        return 'OK';
    },
    async del(keys) {
        const list = Array.isArray(keys) ? keys : [keys];
        let count = 0;
        for (const k of list) {
            if (mockRedisState.kv.delete(k)) count++;
            if (mockRedisState.sets.delete(k)) count++;
        }
        return count;
    },
    async keys(pattern) {
        const prefix = String(pattern || '').replace(/\*$/, '');
        const out = [];
        for (const k of mockRedisState.kv.keys()) {
            if (k.startsWith(prefix)) out.push(k);
        }
        return out;
    },
    async sadd(key, member) {
        let entry = mockRedisState.sets.get(key);
        if (!entry || mockRedisState._isExpired(entry)) {
            entry = { members: new Set(), expiresAt: null };
            mockRedisState.sets.set(key, entry);
        }
        const before = entry.members.size;
        entry.members.add(member);
        return entry.members.size - before;
    },
    async smembers(key) {
        const entry = mockRedisState.sets.get(key);
        if (!entry) return [];
        if (mockRedisState._isExpired(entry)) {
            mockRedisState.sets.delete(key);
            return [];
        }
        return Array.from(entry.members);
    },
    async expire(key, seconds) {
        const entry = mockRedisState.sets.get(key) || mockRedisState.kv.get(key);
        if (!entry) return 0;
        entry.expiresAt = Date.now() + seconds * 1000;
        return 1;
    },
    async flushdb() {
        mockRedisState.reset();
        return 'OK';
    },
    async quit() { return null; },
    disconnect() {}
}));

jest.mock('../src/clients/tmdb', () => {
    const actual = jest.requireActual('../src/clients/tmdb');
    return {
        ...actual,
        getTmdbMetaDetails: jest.fn(),
        fetchTmdbEpisodes: jest.fn(async () => []),
        createTmdbClient: jest.fn(() => ({})),
        resolveImdbId: jest.fn(async () => null)
    };
});

jest.mock('../src/indice', () => {
    const actual = jest.requireActual('../src/indice');
    return {
        ...actual,
        getMetaDetails: jest.fn(async () => null),
        resolveTmdbToImdb: jest.fn(async () => ({})),
        resolveImdbIds: jest.fn(async () => ({})),
        schedulePromotion: jest.fn()
    };
});

jest.mock('../src/stremio/CatalogRouter', () => ({
    routeCatalogRequest: jest.fn()
}));

jest.mock('../src/models/UserConfig', () => ({
    resolveUserConfig: jest.fn(),
    saveUser: jest.fn()
}));

jest.mock('../src/stremio', () => ({
    ...jest.requireActual('../src/stremio'),
    updateStremioAddonCollection: jest.fn(async () => ({ success: true }))
}));

jest.mock('../src/catalog/itaAnnotations', () => ({
    getSnapshot: jest.fn(async () => ({})),
    getStatus: jest.fn(() => false),
    isDubbed: jest.fn(() => false)
}));

jest.mock('../src/anime', () => {
    const actual = jest.requireActual('../src/anime');
    return {
        ...actual,
        animeAiringState: {
            ...actual.animeAiringState,
            getSnapshot: jest.fn(async () => ({ byTmdbId: new Map(), docs: [] })),
            isDubbedFilmDocForCard: jest.fn(() => false)
        }
    };
});

const CacheManager = require('../src/cache/CacheManager');
const cache = require('../src/cache');
const { catalogRequestCache } = require('../src/cache/cacheInstances');
const { metaHandler } = require('../src/stremio/meta');
const { catalogHandler } = require('../src/stremio/catalogHandler');
const { buildCatalogDesc } = require('../src/catalog/catalogDefinition');
const { routeCatalogRequest } = require('../src/stremio/CatalogRouter');
const { getTmdbMetaDetails } = require('../src/clients/tmdb');
const indice = require('../src/indice');
const configureRoute = require('../src/api/configure');
const UserConfig = require('../src/models/UserConfig');

describe('Ticket 05 — Serve-stale su errore (Q12)', () => {
    let nowMs;
    let dateNowSpy;

    beforeEach(async () => {
        mockRedisState.reset();
        await cache.finalMetaCache.clear();
        await catalogRequestCache.clear();
        nowMs = 1_700_000_000_000;
        dateNowSpy = jest.spyOn(Date, 'now').mockImplementation(() => nowMs);
        jest.clearAllMocks();
        process.env.TMDB_API_KEY = 'test-tmdb-key';
    });

    afterEach(() => {
        dateNowSpy.mockRestore();
        delete process.env.TMDB_API_KEY;
    });

    test('Redis conserva la voce buona per 2× il TTL dichiarato lasciando envelope.ttl invariato', async () => {
        const cm = new CacheManager('test_stale_ttl', { ramMax: 10, ramTtlMs: 60_000, redisTtlMs: 60_000 });
        const ttl = 100_000;

        await cm.set('k1', { id: 'tmdb:1', name: 'Inception' }, ttl);

        const saved = mockRedisState.lastSetArgs.get('test_stale_ttl:k1');
        expect(saved).toBeDefined();
        const envelope = JSON.parse(saved.value);
        expect(envelope.ttl).toBe(ttl);
        // Con jitter ±5% e staleFactor=2: tra 190_000 e 210_000 ms
        expect(saved.px).toBeGreaterThanOrEqual(ttl * 2 * 0.94);
        expect(saved.px).toBeLessThanOrEqual(ttl * 2 * 1.06);
    });

    test('payload vuoto/null non viene esteso col fattore stale', async () => {
        const cm = new CacheManager('test_stale_empty', { ramMax: 10, ramTtlMs: 60_000, redisTtlMs: 60_000 });
        const ttl = 14 * 24 * 60 * 60 * 1000;

        await cm.set('empty_cat', { metas: [] }, ttl);
        const savedEmpty = mockRedisState.lastSetArgs.get('test_stale_empty:empty_cat');
        expect(savedEmpty.px).toBeLessThanOrEqual(60_000 * 1.06);

        await cm.set('null_entry', null, ttl);
        const savedNull = mockRedisState.lastSetArgs.get('test_stale_empty:null_entry');
        expect(savedNull.px).toBeLessThanOrEqual(60_000 * 1.06);
    });

    test('voce scaduta: errore di fetch ⇒ serve la voce scaduta senza _stale; getWithStatus normale resta miss', async () => {
        const cm = new CacheManager('test_stale_err', { ramMax: 0, ramTtlMs: 60_000, redisTtlMs: 60_000 });
        const ttl = 10_000;
        const payload = { id: 'tmdb:27205', name: 'Inception', _stale: true };

        await cm.set('k_err', payload, ttl);

        // Oltre t + ttl (12s), ma entro t + 2*ttl (~20s)
        nowMs += 12_000;

        const normalRead = await cm.getWithStatus('k_err');
        expect(normalRead).toEqual({ value: undefined, status: 'miss' });

        const withStale = await cm.getWithStatus('k_err', { includeStale: true });
        expect(withStale.status).toBe('miss');
        expect(withStale.value).toBeUndefined();
        expect(withStale.staleValue).toEqual({ id: 'tmdb:27205', name: 'Inception' });
        expect(withStale.staleValue).not.toHaveProperty('_stale');

        const failingFetch = jest.fn(async () => {
            throw new Error('TMDB timeout');
        });
        const result = await cm.getOrFetch('k_err', failingFetch, ttl);
        expect(failingFetch).toHaveBeenCalledTimes(1);
        expect(result).toEqual({ id: 'tmdb:27205', name: 'Inception' });
        expect(result).not.toHaveProperty('_stale');
        // Il payload originale passato non è stato mutato
        expect(payload._stale).toBe(true);
    });

    test('voce scaduta senza errore ⇒ si rifà il fetch e si restituisce/salva il dato fresco', async () => {
        const cm = new CacheManager('test_stale_refresh', { ramMax: 10, ramTtlMs: 60_000, redisTtlMs: 60_000 });
        const ttl = 10_000;

        await cm.set('k_ok', { version: 1 }, ttl);
        nowMs += 12_000;

        const okFetch = jest.fn(async () => ({ version: 2 }));
        const res = await cm.getOrFetch('k_ok', okFetch, ttl);

        expect(okFetch).toHaveBeenCalledTimes(1);
        expect(res).toEqual({ version: 2 });

        // Ora la nuova voce è fresh
        const next = await cm.getWithStatus('k_ok');
        expect(next.status).toBe('fresh');
        expect(next.value).toEqual({ version: 2 });
    });

    test('voce scaduta oltre 2× ttl ⇒ Redis ha evitto, errore di fetch si propaga', async () => {
        const cm = new CacheManager('test_stale_expired', { ramMax: 0, ramTtlMs: 60_000, redisTtlMs: 60_000 });
        const ttl = 10_000;

        await cm.set('k_gone', { version: 1 }, ttl);
        nowMs += 25_000; // oltre 2 * ttl + jitter

        const failingFetch = jest.fn(async () => {
            throw new Error('Upstream down');
        });
        await expect(cm.getOrFetch('k_gone', failingFetch, ttl)).rejects.toThrow('Upstream down');
    });

    test('L1 stale non maschera una voce L2 fresca scritta da un altro processo', async () => {
        const cm = new CacheManager('test_stale_l1_l2', { ramMax: 10, ramTtlMs: 60_000, redisTtlMs: 60_000 });
        const ttl = 10_000;

        await cm.set('k_skew', { v: 'old' }, ttl);
        nowMs += 12_000;

        // Un altro processo scrive una voce fresca direttamente in Redis
        const freshEnv = { v: { v: 'new' }, t: nowMs, ttl };
        await mockRedisState.kv.set('test_stale_l1_l2:k_skew', {
            value: JSON.stringify(freshEnv),
            expiresAt: nowMs + ttl * 2
        });

        const read = await cm.getWithStatus('k_skew', { includeStale: true });
        expect(read.status).toBe('fresh');
        expect(read.value).toEqual({ v: 'new' });
    });

    test('metaHandler (meta_v3): serve copia scaduta su errore TMDB e su degrado silenzioso a null, senza _stale', async () => {
        const userConfig = { userId: 'u1', apiKeys: { tmdb: 'test-tmdb-key' } };
        const metaDesc = {
            nome: 'meta_v3',
            dipendenze: { varia: { id: '27205', type: 'movie' } },
            ttl: 14 * 24 * 60 * 60 * 1000
        };
        const staleMeta = {
            id: 'tmdb:27205',
            type: 'movie',
            name: 'Inception (stale)',
            poster: 'https://image.tmdb.org/t/p/w500/p.jpg',
            _stale: true
        };

        await cache.scrivi(metaDesc, staleMeta);
        // Oltre il TTL di 14 giorni, ma entro 28 giorni
        nowMs += 15 * 24 * 60 * 60 * 1000;

        // Caso A: TMDB lancia eccezione
        indice.getMetaDetails.mockResolvedValueOnce(null);
        getTmdbMetaDetails.mockRejectedValueOnce(new Error('TMDB 503'));
        const resErr = await metaHandler({ type: 'movie', id: 'tmdb:27205' }, userConfig);
        expect(resErr.meta).not.toBeNull();
        expect(resErr.meta.name).toBe('Inception (stale)');
        expect(resErr.meta).not.toHaveProperty('_stale');

        // Caso B: tmdbBudget degrada silenziosamente a null
        indice.getMetaDetails.mockResolvedValueOnce(null);
        getTmdbMetaDetails.mockResolvedValueOnce(null);
        const resNull = await metaHandler({ type: 'movie', id: 'tmdb:27205' }, userConfig);
        expect(resNull.meta).not.toBeNull();
        expect(resNull.meta.name).toBe('Inception (stale)');
        expect(resNull.meta).not.toHaveProperty('_stale');

        // Caso C: fetch riesce ⇒ ritorna la scheda fresca e aggiorna la cache
        const freshMeta = {
            id: 'tmdb:27205',
            type: 'movie',
            name: 'Inception (fresh)',
            poster: 'https://image.tmdb.org/t/p/w500/p2.jpg'
        };
        indice.getMetaDetails.mockResolvedValueOnce(null);
        getTmdbMetaDetails.mockResolvedValueOnce(freshMeta);
        const resFresh = await metaHandler({ type: 'movie', id: 'tmdb:27205' }, userConfig);
        expect(resFresh.meta.name).toBe('Inception (fresh)');
    });
});

describe('Ticket 05 — Invalidazione cache catalogo al salvataggio della config arte (Q24)', () => {
    beforeEach(async () => {
        mockRedisState.reset();
        await catalogRequestCache.clear();
        jest.clearAllMocks();
        process.env.TMDB_API_KEY = 'test-tmdb-key';
    });

    afterEach(() => {
        delete process.env.TMDB_API_KEY;
    });

    function makeRes() {
        return {
            status: jest.fn().mockReturnThis(),
            json: jest.fn()
        };
    }

    test('la chiave catalog_page non contiene hash dei pattern artConfig', () => {
        const baseParams = {
            id: 'yaca_preset_preset_pop_movies',
            baseId: 'preset_pop_movies',
            type: 'movie',
            catalogMeta: { id: 'preset_pop_movies', type: 'movie' },
            activeProfileSettings: {}
        };
        const k1 = cache.deriva(buildCatalogDesc({
            ...baseParams,
            userConfig: { userId: 'uA', activeProfileId: 'p1', artConfig: { patterns: { poster: 'https://a/{tmdb_id}.jpg' } } }
        })).chiave;
        const k2 = cache.deriva(buildCatalogDesc({
            ...baseParams,
            userConfig: { userId: 'uA', activeProfileId: 'p1', artConfig: { patterns: { poster: 'https://b/{tmdb_id}.jpg' } } }
        })).chiave;

        expect(k1).toBe(k2);
    });

    test('salvare un nuovo artConfig invalida le pagine di catalogo dell account e la richiesta successiva usa le URL nuove', async () => {
        const userA = {
            userId: 'user-A',
            activeProfileId: 'prof-A',
            apiKeys: { tmdb: 'test-tmdb-key' },
            artConfig: {
                patterns: { poster: 'https://old-art.example/p/{tmdb_id}.jpg' }
            },
            profiles: [{ id: 'prof-A', name: 'A', settings: {} }]
        };
        const userB = {
            userId: 'user-B',
            activeProfileId: 'prof-B',
            apiKeys: { tmdb: 'test-tmdb-key' },
            artConfig: {
                patterns: { poster: 'https://b-art.example/p/{tmdb_id}.jpg' }
            },
            profiles: [{ id: 'prof-B', name: 'B', settings: {} }]
        };

        routeCatalogRequest.mockResolvedValue([
            { id: 'tmdb:27205', type: 'movie', media_type: 'movie', name: 'Inception', poster: 'https://image.tmdb.org/t/p/w500/orig.jpg' }
        ]);

        // 1. User A popola una pagina preset (condivisa) e una pagina privata (watchlist)
        const catA1 = await catalogHandler(
            { id: 'yaca_preset_preset_pop_movies', type: 'movie', extra: {} },
            userA,
            'http://localhost:7000'
        );
        expect(catA1.metas[0].poster).toBe('https://old-art.example/p/27205.jpg');
        expect(routeCatalogRequest).toHaveBeenCalledTimes(1);

        // User B popola un catalogo privato (non deve essere toccato dal salvataggio di A)
        const catB1 = await catalogHandler(
            { id: 'yaca_watchlist_movie', type: 'movie', extra: {} },
            userB,
            'http://localhost:7000'
        );
        expect(catB1.metas[0].poster).toBe('https://b-art.example/p/27205.jpg');
        expect(routeCatalogRequest).toHaveBeenCalledTimes(2);

        // Verifica hit di cache per A prima del salvataggio
        await catalogHandler(
            { id: 'yaca_preset_preset_pop_movies', type: 'movie', extra: {} },
            userA,
            'http://localhost:7000'
        );
        expect(routeCatalogRequest).toHaveBeenCalledTimes(2);

        // 2. Simula riavvio processo: indice in memoria svuotato, ma Redis conserva tutto
        catalogRequestCache.userKeys.clear();

        // 3. User A salva un nuovo artConfig via POST /api/configurazione
        const newArtConfig = {
            patterns: { poster: 'https://new-art.example/p/{tmdb_id}.jpg' }
        };
        UserConfig.resolveUserConfig.mockResolvedValue({
            userId: 'user-A',
            configVersion: 'v1',
            apiKeys: { tmdb: 'test-tmdb-key' },
            artConfig: userA.artConfig,
            profiles: userA.profiles
        });
        UserConfig.saveUser.mockResolvedValue({
            userId: 'user-A',
            apiKeys: { tmdb: 'test-tmdb-key' },
            artConfig: newArtConfig,
            config: { activeProfileId: 'prof-A', configVersion: 'v1' }
        });

        const resSave = makeRes();
        await configureRoute({
            user: { userId: 'user-A', email: 'a@example.invalid' },
            context: { hostUrl: 'http://localhost:7000' },
            body: { artConfig: newArtConfig },
            protocol: 'http',
            get: () => 'localhost:7000'
        }, resSave);
        expect(resSave.json).toHaveBeenCalledWith(expect.objectContaining({ success: true }));

        // 4. User A richiede di nuovo il catalogo ⇒ ricostruito con le URL nuove!
        const userAUpdated = { ...userA, artConfig: newArtConfig };
        const catA2 = await catalogHandler(
            { id: 'yaca_preset_preset_pop_movies', type: 'movie', extra: {} },
            userAUpdated,
            'http://localhost:7000'
        );
        expect(catA2.metas[0].poster).toBe('https://new-art.example/p/27205.jpg');
        expect(routeCatalogRequest).toHaveBeenCalledTimes(3);

        // 5. La pagina privata di User B è ancora in cache (nessuna ricostruzione!)
        const catB2 = await catalogHandler(
            { id: 'yaca_watchlist_movie', type: 'movie', extra: {} },
            userB,
            'http://localhost:7000'
        );
        expect(catB2.metas[0].poster).toBe('https://b-art.example/p/27205.jpg');
        expect(routeCatalogRequest).toHaveBeenCalledTimes(3);
    });

    test('salvare artConfig identico non invalida la cache dell account', async () => {
        const sameArt = { patterns: { poster: 'https://same.example/p/{tmdb_id}.jpg' } };
        const userA = {
            userId: 'user-same',
            activeProfileId: 'prof-same',
            apiKeys: { tmdb: 'test-tmdb-key' },
            artConfig: sameArt,
            profiles: [{ id: 'prof-same', name: 'S', settings: {} }]
        };

        routeCatalogRequest.mockResolvedValue([
            { id: 'tmdb:27205', type: 'movie', media_type: 'movie', name: 'Inception', poster: 'https://image.tmdb.org/t/p/w500/orig.jpg' }
        ]);

        await catalogHandler(
            { id: 'yaca_watchlist_movie', type: 'movie', extra: {} },
            userA,
            'http://localhost:7000'
        );
        expect(routeCatalogRequest).toHaveBeenCalledTimes(1);

        UserConfig.resolveUserConfig.mockResolvedValue({
            userId: 'user-same',
            configVersion: 'v1',
            apiKeys: { tmdb: 'test-tmdb-key' },
            artConfig: sameArt,
            profiles: userA.profiles
        });
        UserConfig.saveUser.mockResolvedValue({
            userId: 'user-same',
            apiKeys: { tmdb: 'test-tmdb-key' },
            artConfig: sameArt,
            config: { activeProfileId: 'prof-same', configVersion: 'v1' }
        });

        await configureRoute({
            user: { userId: 'user-same', email: 's@example.invalid' },
            context: { hostUrl: 'http://localhost:7000' },
            body: { artConfig: sameArt },
            protocol: 'http',
            get: () => 'localhost:7000'
        }, makeRes());

        await catalogHandler(
            { id: 'yaca_watchlist_movie', type: 'movie', extra: {} },
            userA,
            'http://localhost:7000'
        );
        expect(routeCatalogRequest).toHaveBeenCalledTimes(1);
    });
});
