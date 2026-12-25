/**
 * tests/pushDiffInCoda.test.js
 *
 * Test dello script `scripts/push-diff-in-coda.js` dopo il ticket 02:
 * il diff dei doppiaggi non spinge più eventi poster in coda ma invalida
 * in Redis le pagine di catalogo (`tmdb_catalog:*`) che contengono titoli cambiati.
 */

const fs = require('fs');
const os = require('os');
const path = require('path');

const {
    FILE_NAME,
    DEFAULT_ATTESA_REDIS_MS,
    percorsoDiffDefault,
    parseArgs,
    leggiArtefatto,
    aspettaRedis,
    invalidaCachePerDiff,
    main
} = require('../scripts/push-diff-in-coda');

function creaRedisFinto(datiIniziali = {}) {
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

function creaRedisPigro({ dopoMs = 25, datiIniziali = {} } = {}) {
    const dentro = creaRedisFinto(datiIniziali);
    const stato = { colto: false, scritte: 0, tentativi: 0 };
    const timer = setTimeout(() => { stato.colto = true; }, dopoMs);
    const client = {
        get isAvailable() { return stato.colto; },
        get store() { return dentro.store; },
        chiudi() { clearTimeout(timer); },
        async scan(...args) {
            stato.tentativi++;
            if (!stato.colto) {
                stato.scritte++;
                throw new Error("Stream isn't writeable and enableOfflineQueue options is false");
            }
            return dentro.scan(...args);
        },
        async get(...args) { return dentro.get(...args); },
        async del(...args) { return dentro.del(...args); },
        async quit() {}
    };
    return { client, stato };
}

const ARTEFATTO = {
    schemaVersion: 1,
    generato: '2026-10-02T04:00:00.000Z',
    file: FILE_NAME,
    primoGiro: false,
    cap: 5000,
    oltreSoglia: false,
    cambiati: 3,
    diventatiDoppiati: 2,
    nonPiuDoppiati: 1,
    changes: [
        { tipo: 'movie', id: 5, badge: 'ITA' },
        { tipo: 'tv', id: 1399, badge: 'ITA' },
        { tipo: 'movie', id: 7, badge: null }
    ]
};

describe('invalidazione cache cataloghi da diff dei doppiaggi', () => {
    let dir;
    let file;
    let log;

    const scriviArtefatto = (contenuto) => {
        fs.writeFileSync(file, typeof contenuto === 'string' ? contenuto : JSON.stringify(contenuto, null, 1), 'utf8');
        return file;
    };

    beforeEach(() => {
        dir = fs.mkdtempSync(path.join(os.tmpdir(), 'push-diff-'));
        file = path.join(dir, FILE_NAME);
        log = { log: jest.fn(), warn: jest.fn(), error: jest.fn() };
    });

    afterEach(() => {
        fs.rmSync(dir, { recursive: true, force: true });
    });

    test('il percorso si prende da --file, dall\'ambiente o dal default', () => {
        expect(path.basename(parseArgs(['--file', 'qualche/cartella/x.json'], {}).filePath)).toBe('x.json');
        expect(path.basename(parseArgs(['--file=qualche/cartella/y.json'], {}).filePath)).toBe('y.json');
        expect(path.basename(parseArgs([], { ITA_DIFF_PATH: '/data/tmdb/x.json' }).filePath)).toBe('x.json');
        expect(path.basename(percorsoDiffDefault({ TMDB_DUMP_DIR: '/data/tmdb' }))).toBe(FILE_NAME);
        expect(path.isAbsolute(parseArgs([], {}).filePath)).toBe(true);
        expect(parseArgs(['--dry-run']).dryRun).toBe(true);
        expect(() => parseArgs(['--file'])).toThrow(/richiede un percorso/);
    });

    test('l\'attesa di Redis ha un tetto e si può regolare da riga di comando', () => {
        expect(parseArgs([]).attesaRedisMs).toBe(DEFAULT_ATTESA_REDIS_MS);
        expect(parseArgs(['--attesa-redis', '25000']).attesaRedisMs).toBe(25000);
        expect(parseArgs(['--attesa-redis=25000']).attesaRedisMs).toBe(25000);
        expect(() => parseArgs(['--attesa-redis', 'mai'])).toThrow(/numero positivo/);
        expect(() => parseArgs(['--attesa-redis', '0'])).toThrow(/numero positivo/);
    });

    test('invalida solo le pagine contenenti i titoli cambiati', async () => {
        scriviArtefatto(ARTEFATTO);
        const redis = creaRedisFinto({
            'tmdb_catalog:p1': JSON.stringify({ v: { metas: [{ id: 'tmdb:5', type: 'movie', name: 'Five' }] } }),
            'tmdb_catalog:p2': JSON.stringify({ v: { metas: [{ id: 'tmdb:1399', type: 'series', name: 'GoT' }] } }),
            'tmdb_catalog:p3': JSON.stringify({ v: { metas: [{ id: 'tmdb:7', type: 'movie', name: 'Seven · ITA' }] } }),
            'tmdb_catalog:p4': JSON.stringify({ v: { metas: [{ id: 'tmdb:999', type: 'movie', name: 'Intoccato' }] } }),
            'tmdb_catalog:p5': JSON.stringify({ v: { metas: [{ id: 'tmdb:5', type: 'series', name: 'Stesso id altro tipo' }] } })
        });

        const esito = await invalidaCachePerDiff({ filePath: file, redis, log, mappingStore: null });
        expect(esito.eventi).toBe(3);
        expect(esito.pagineInvalidate).toBe(3);
        expect(esito.falliti).toBe(0);
        expect(redis.store.has('tmdb_catalog:p1')).toBe(false);
        expect(redis.store.has('tmdb_catalog:p2')).toBe(false);
        expect(redis.store.has('tmdb_catalog:p3')).toBe(false);
        expect(redis.store.has('tmdb_catalog:p4')).toBe(true);
        expect(redis.store.has('tmdb_catalog:p5')).toBe(true);
    });

    test('file assente o malformato: esce pulito con 0 e spiega perché', async () => {
        const assente = await invalidaCachePerDiff({ filePath: path.join(dir, 'non-esiste.json'), redis: creaRedisFinto(), log });
        expect(assente.motivo).toMatch(/file assente/);
        expect(assente.falliti).toBe(0);

        scriviArtefatto('{rotto');
        expect(leggiArtefatto(file).ok).toBe(false);
        expect(await main(['--file', file], {}, { redis: creaRedisFinto(), log, mappingStore: null })).toBe(0);

        scriviArtefatto({ altro: true });
        expect(await main(['--file', file], {}, { redis: creaRedisFinto(), log, mappingStore: null })).toBe(0);
    });

    test('cambi malformati dentro un artefatto valido: applica i buoni e conta gli scarti', async () => {
        scriviArtefatto({
            schemaVersion: 1,
            changes: [
                { tipo: 'movie', id: 5, badge: 'ITA' },
                { tipo: '', id: 9 },
                null
            ]
        });
        const redis = creaRedisFinto({
            'tmdb_catalog:p1': JSON.stringify({ v: { metas: [{ id: 'tmdb:5', type: 'movie', name: 'Five' }] } })
        });
        const esito = await invalidaCachePerDiff({ filePath: file, redis, log, mappingStore: null });
        expect(esito.eventi).toBe(1);
        expect(esito.scartati).toBe(2);
        expect(esito.pagineInvalidate).toBe(1);
    });

    test('artefatto di primo giro o bloccato dalla guardia: nessuna invalidazione', async () => {
        scriviArtefatto({ schemaVersion: 1, primoGiro: true, changes: [] });
        const redis = creaRedisFinto({
            'tmdb_catalog:p1': JSON.stringify({ v: { metas: [{ id: 'tmdb:5', type: 'movie', name: 'Five' }] } })
        });
        expect((await invalidaCachePerDiff({ filePath: file, redis, log })).pagineInvalidate).toBe(0);

        scriviArtefatto({ schemaVersion: 1, guardia: true, conteggioNonApplicati: 1, changes: [] });
        const esitoGuardia = await invalidaCachePerDiff({ filePath: file, redis, log });
        expect(esitoGuardia.eventi).toBe(0);
        expect(redis.store.has('tmdb_catalog:p1')).toBe(true);
    });

    test('dry-run: legge e conta, non invalida', async () => {
        scriviArtefatto(ARTEFATTO);
        const redis = creaRedisFinto({
            'tmdb_catalog:p1': JSON.stringify({ v: { metas: [{ id: 'tmdb:5', type: 'movie', name: 'Five' }] } })
        });
        const esito = await invalidaCachePerDiff({ filePath: file, redis, dryRun: true, log });
        expect(esito.eventi).toBe(3);
        expect(esito.pagineInvalidate).toBe(0);
        expect(redis.store.has('tmdb_catalog:p1')).toBe(true);
    });

    test('aspettaRedis attende il client pigro e poi invalida senza perdere il diff', async () => {
        scriviArtefatto(ARTEFATTO);
        const { client, stato } = creaRedisPigro({
            dopoMs: 25,
            datiIniziali: {
                'tmdb_catalog:p1': JSON.stringify({ v: { metas: [{ id: 'tmdb:5', type: 'movie', name: 'Five' }] } })
            }
        });
        try {
            const esito = await invalidaCachePerDiff({
                filePath: file,
                redis: client,
                log,
                mappingStore: null,
                attesaRedisMs: 500,
                attesaRedisIntervalloMs: 10
            });
            expect(stato.scritte).toBe(0);
            expect(esito.pagineInvalidate).toBe(1);
            expect(esito.falliti).toBe(0);
        } finally {
            client.chiudi();
        }
    });

    test('aspettaRedis scade ⇒ exit 1 e nessuna bugia silenziosa', async () => {
        scriviArtefatto(ARTEFATTO);
        const offline = { isAvailable: false };
        const attesa = await aspettaRedis(offline, { tettoMs: 30, intervalloMs: 10, log });
        expect(attesa.pronto).toBe(false);
        expect(await main(['--file', file, '--attesa-redis', '30'], {}, { redis: offline, log, mappingStore: null })).toBe(1);
    });
});
