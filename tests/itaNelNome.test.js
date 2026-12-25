/**
 * tests/itaNelNome.test.js
 *
 * Test unitari per il ticket 02:
 * - ITA nel nome (`Nome · ITA`), idempotente, rimosso se il doppiaggio decade
 * - Nessun badge sul poster, nessun `tlBadge` / `_forceBadgeText` / `/erdb-poster`
 * - Invalidazione cache cataloghi su diff dei doppiaggi (`scripts/push-diff-in-coda.js`)
 */

const fs = require('fs');
const os = require('os');
const path = require('path');

const {
    sanitizeCatalogMeta,
    formattaNomeIta,
    SUFFISSO_ITA
} = require('../src/stremio/formatters/StremioFormatter');
const {
    FILE_NAME,
    invalidaCachePerDiff,
    main
} = require('../scripts/push-diff-in-coda');

const RAW_POSTER = 'https://image.tmdb.org/t/p/w500/27205.jpg';

describe('ITA nel nome: sanitizeCatalogMeta e idempotenza', () => {
    test('titolo doppiato ⇒ nome con suffisso · ITA e poster invariato (TMDB)', () => {
        const meta = sanitizeCatalogMeta(
            { id: 'tmdb:27205', type: 'movie', name: 'Inception', poster: RAW_POSTER, _itaBadge: true },
            { hostUrl: 'http://localhost:7860' }
        );
        expect(meta.name).toBe(`Inception${SUFFISSO_ITA}`);
        expect(meta._rawName).toBe('Inception');
        expect(meta.poster).toBe(RAW_POSTER);
        expect(meta.poster).not.toContain('/erdb-poster');
    });

    test('titolo non doppiato ⇒ nome invariato e nessun badge sul poster', () => {
        const meta = sanitizeCatalogMeta(
            {
                id: 'tmdb:1396',
                type: 'series',
                name: 'Breaking Bad',
                poster: RAW_POSTER,
                _itaBadge: false,
                _forceBadgeText: 'EP 12',
                rawTMDB: { next_episode_to_air: { season_number: 5, episode_number: 16 } }
            },
            { hostUrl: 'http://localhost:7860' }
        );
        expect(meta.name).toBe('Breaking Bad');
        expect(meta._forceBadgeText).toBeUndefined();
        expect(meta._itaOnlyBadge).toBeUndefined();
        expect(meta.poster).toBe(RAW_POSTER);
        expect(meta.poster).not.toContain('/erdb-poster');
    });

    test('doppio giro di formattazione ⇒ ITA una sola volta (anche senza _rawName)', () => {
        const primo = sanitizeCatalogMeta(
            { id: 'tmdb:27205', type: 'movie', name: 'Inception', poster: RAW_POSTER, _itaBadge: true },
            {}
        );
        const secondo = sanitizeCatalogMeta({ ...primo, _itaBadge: true }, {});
        expect(secondo.name).toBe('Inception · ITA');

        const senzaRaw = sanitizeCatalogMeta(
            { id: 'tmdb:27205', type: 'movie', name: 'Inception · ITA', poster: RAW_POSTER, _itaBadge: true },
            {}
        );
        expect(senzaRaw.name).toBe('Inception · ITA');
    });

    test('cambio stato da doppiato a non doppiato ⇒ rimuove · ITA dal nome', () => {
        const prima = sanitizeCatalogMeta(
            { id: 'tmdb:27205', type: 'movie', name: 'Inception', poster: RAW_POSTER, _itaBadge: true },
            {}
        );
        expect(prima.name).toBe('Inception · ITA');

        const dopo = sanitizeCatalogMeta({ ...prima, _itaBadge: false }, {});
        expect(dopo.name).toBe('Inception');

        const legacyNome = formattaNomeIta('Inception · ITA', false);
        expect(legacyNome.name).toBe('Inception');
    });

    test('Q20: Stagione X resta strippata dal nome e non produce tlBadge', () => {
        const meta = sanitizeCatalogMeta(
            { id: 'kitsu:123', type: 'series', name: 'Attack on Titan Season 2', poster: RAW_POSTER, _itaBadge: true },
            { hostUrl: 'http://localhost:7860' }
        );
        expect(meta.name).toBe('Attack on Titan · ITA');
        expect(meta._rawName).toBe('Attack on Titan');
        expect(meta.poster).toBe(RAW_POSTER);
        expect(meta.poster).not.toContain('tlBadge');
    });
});

describe('diff doppiaggi: invalidazione cache cataloghi in Redis', () => {
    function creaRedisCatalogo(datiIniziali = {}) {
        const store = new Map(Object.entries(datiIniziali));
        return {
            isAvailable: true,
            store,
            async scan(cursor, _match, pattern) {
                const prefix = pattern.replace(/\*$/, '');
                const keys = [...store.keys()].filter((k) => k.startsWith(prefix));
                return cursor === '0' ? ['0', keys] : ['0', []];
            },
            async get(k) {
                return store.has(k) ? store.get(k) : null;
            },
            async del(k) {
                return store.delete(k) ? 1 : 0;
            },
            async quit() {}
        };
    }

    let dir;
    let file;
    let log;

    beforeEach(() => {
        dir = fs.mkdtempSync(path.join(os.tmpdir(), 'diff-invalida-'));
        file = path.join(dir, FILE_NAME);
        log = { log: jest.fn(), warn: jest.fn(), error: jest.fn() };
    });

    afterEach(() => {
        fs.rmSync(dir, { recursive: true, force: true });
    });

    test('invalida solo le pagine contenenti i titoli cambiati (movie/tv/kitsu)', async () => {
        fs.writeFileSync(file, JSON.stringify({
            schemaVersion: 1,
            changes: [
                { tipo: 'movie', id: 27205, badge: 'ITA' },
                { tipo: 'tv', id: 240411, badge: null }
            ]
        }));

        const redis = creaRedisCatalogo({
            'tmdb_catalog:page-inception': JSON.stringify({
                v: { metas: [{ id: 'tmdb:27205', type: 'movie', name: 'Inception' }] }
            }),
            'tmdb_catalog:page-dandadan': JSON.stringify({
                v: { metas: [{ id: 'kitsu:48269', type: 'series', name: 'Dandadan · ITA', _airingDocTmdbId: '240411' }] }
            }),
            'tmdb_catalog:page-altro': JSON.stringify({
                v: { metas: [{ id: 'tmdb:1396', type: 'series', name: 'Breaking Bad' }] }
            }),
            'tmdb_catalog:stesso-id-altro-tipo': JSON.stringify({
                v: { metas: [{ id: 'tmdb:27205', type: 'series', name: 'Non Inception' }] }
            }),
            'final_meta_cache:meta_v3_27205_movie': JSON.stringify({ v: { id: 'tmdb:27205' } })
        });

        const esito = await invalidaCachePerDiff({ filePath: file, redis, log, mappingStore: null });
        expect(esito.eventi).toBe(2);
        expect(esito.pagineInvalidate).toBe(2);
        expect(esito.falliti).toBe(0);

        expect(redis.store.has('tmdb_catalog:page-inception')).toBe(false);
        expect(redis.store.has('tmdb_catalog:page-dandadan')).toBe(false);
        expect(redis.store.has('tmdb_catalog:page-altro')).toBe(true);
        expect(redis.store.has('tmdb_catalog:stesso-id-altro-tipo')).toBe(true);
        expect(redis.store.has('final_meta_cache:meta_v3_27205_movie')).toBe(true);
    });

    test('Redis non pronto ⇒ exit 1 e nessuna bugia silenziosa', async () => {
        fs.writeFileSync(file, JSON.stringify({
            schemaVersion: 1,
            changes: [{ tipo: 'movie', id: 27205, badge: 'ITA' }]
        }));
        const redisOffline = { isAvailable: false };
        const code = await main(['--file', file, '--attesa-redis', '50'], {}, { redis: redisOffline, log, mappingStore: null });
        expect(code).toBe(1);
    });

    test('file assente o dry-run ⇒ exit 0 senza toccare Redis', async () => {
        const redis = creaRedisCatalogo({
            'tmdb_catalog:page-inception': JSON.stringify({
                v: { metas: [{ id: 'tmdb:27205', type: 'movie', name: 'Inception' }] }
            })
        });
        expect(await main(['--file', path.join(dir, 'manca.json')], {}, { redis, log, mappingStore: null })).toBe(0);

        fs.writeFileSync(file, JSON.stringify({
            schemaVersion: 1,
            changes: [{ tipo: 'movie', id: 27205, badge: 'ITA' }]
        }));
        expect(await main(['--file', file, '--dry-run'], {}, { redis, log, mappingStore: null })).toBe(0);
        expect(redis.store.has('tmdb_catalog:page-inception')).toBe(true);
    });
});
