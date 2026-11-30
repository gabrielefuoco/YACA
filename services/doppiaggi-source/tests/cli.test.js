/**
 * cli.test.js
 * Test offline del CLI e del parsing argomenti.
 */
const test = require('node:test');
const assert = require('node:assert/strict');
const path = require('path');
const { parseArgs } = require('../cli');

test('cli parseArgs - default', () => {
    const opts = parseArgs([]);
    assert.equal(opts.dryRun, false);
    assert.equal(opts.healthCheck, false);
    assert.equal(opts.forceRefresh, false);
    assert.equal(opts.disableAnime, false);
    assert.equal(opts.limitCatalog, null);
});

test('cli parseArgs - opzioni anime (--mongo-uri, --no-anime, --disable-anime)', () => {
    const opts1 = parseArgs(['--mongo-uri', 'mongodb://custom:27017/test', '--no-anime']);
    assert.equal(opts1.mongoUri, 'mongodb://custom:27017/test');
    assert.equal(opts1.disableAnime, true);

    const opts2 = parseArgs(['--disable-anime']);
    assert.equal(opts2.disableAnime, true);
});

test('cli parseArgs - altre opzioni di catalogo e dry-run', () => {
    const opts = parseArgs([
        '--dry-run',
        '--limit-catalog', '50',
        '--movies-path', '/tmp/movies.jsonl',
        '--tv-path', '/tmp/tv.jsonl',
        '--output', '/tmp/out.jsonl'
    ]);
    assert.equal(opts.dryRun, true);
    assert.equal(opts.limitCatalog, 50);
    assert.ok(opts.moviesPath.includes('movies.jsonl'));
    assert.ok(opts.tvPath.includes('tv.jsonl'));
    assert.ok(opts.outputPath.includes('out.jsonl'));
});

// Dal ramo della risoluzione per TMDB id: le opzioni del sottocomando.
test('cli - parseArgs riconosce le opzioni di default', () => {
    const opts = parseArgs([]);
    assert.equal(opts.dryRun, false);
    assert.equal(opts.healthCheck, false);
    assert.equal(opts.resolveIds, false);
    assert.equal(opts.limit, null);
    assert.equal(opts.maxCalls, Infinity);
    assert.equal(opts.delay, 120);
});

test('cli - parseArgs riconosce le opzioni di risoluzione id', () => {
    const opts = parseArgs([
        '--resolve-ids',
        '--limit', '30',
        '--max-calls', '60',
        '--delay', '50',
        '--tmdb-cache-dir', './test-cache',
        '--dry-run'
    ]);

    assert.equal(opts.resolveIds, true);
    assert.equal(opts.limit, 30);
    assert.equal(opts.maxCalls, 60);
    assert.equal(opts.delay, 50);
    assert.equal(opts.tmdbCacheDir, path.resolve('./test-cache'));
    assert.equal(opts.dryRun, true);
});

test('cli - parseArgs riconosce --ignore-guard e --guard-reason', () => {
    const opts = parseArgs(['--ignore-guard', '--guard-reason', 'revert marcatura original_language=it']);
    assert.equal(opts.ignoreGuard, true);
    assert.equal(opts.guardReason, 'revert marcatura original_language=it');
});

test('cli - step 4b (dedup href + detail enrichment), dedup con zona per overlap film/anim-film e unione original_language=it (promozioni da null)', async () => {
    const fs = require('fs');
    const os = require('os');
    const { main } = require('../cli');
    const { metaPathFor } = require('../src/writer');
    const { extractTokens } = require('../src/match');
    const { normBase } = require('../src/parse');

    const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), 'cli-e2e-'));
    const cacheDir = path.join(tmpDir, 'cache');
    const outputPath = path.join(tmpDir, 'ita_annotations.jsonl');
    fs.mkdirSync(cacheDir, { recursive: true });

    try {
        const indexPages = [
            {
                page: 'film-2.htm',
                zone: 'film',
                html: '<html><body><a href="film1/bubble.htm">Bubble</a><a href="film/lavita.htm">Omonimo Italiano</a></body></html>'
            },
            {
                page: 'anim-film-1.htm',
                zone: 'anim-film',
                html: '<html><body><a href="film1/bubble.htm">Bubble</a><a href="film/aladdin.htm">Aladdin</a><a href="film/aladdin.htm">Aladdin (Alt)</a></body></html>'
            }
        ];

        const catalogRecords = [
            {
                id: 'tmdb:movie:1', numId: 1, type: 'movie', title: 'Bubble',
                year: 2022, key: normBase('Bubble'), toks: extractTokens(normBase('Bubble')),
                isAnim: true, original_language: 'ja'
            },
            {
                id: 'tmdb:movie:2', numId: 2, type: 'movie', title: 'Bubble',
                year: 2005, key: normBase('Bubble'), toks: extractTokens(normBase('Bubble')),
                isAnim: false, original_language: 'en'
            },
            {
                id: 'tmdb:movie:812', numId: 812, type: 'movie', title: 'Aladdin',
                year: 1992, key: normBase('Aladdin'), toks: extractTokens(normBase('Aladdin')),
                isAnim: true, directors: JSON.stringify([{ name: 'Ron Clements' }, { name: 'John Musker' }]),
                original_language: 'en'
            },
            {
                id: 'tmdb:movie:343693', numId: 343693, type: 'movie', title: 'Aladdin',
                year: 1992, key: normBase('Aladdin'), toks: extractTokens(normBase('Aladdin')),
                isAnim: true, directors: JSON.stringify([{ name: 'Other' }]),
                original_language: 'en'
            },
            {
                id: 'tmdb:movie:637', numId: 637, type: 'movie', title: 'Omonimo Italiano',
                year: 1997, key: normBase('Omonimo Italiano'), toks: extractTokens(normBase('Omonimo Italiano')),
                isAnim: false, original_language: 'it'
            },
            {
                id: 'tmdb:movie:638', numId: 638, type: 'movie', title: 'Omonimo Italiano',
                year: 1980, key: normBase('Omonimo Italiano'), toks: extractTokens(normBase('Omonimo Italiano')),
                isAnim: false, original_language: 'fr'
            },
            {
                id: 'tmdb:tv:900', numId: 900, type: 'series', title: 'Serie Italiana Solo IT',
                year: 2024, key: normBase('Serie Italiana Solo IT'), toks: extractTokens(normBase('Serie Italiana Solo IT')),
                isAnim: false, original_language: 'it'
            }
        ];

        let detailFetchCalls = 0;
        const aladdinBuf = Buffer.from('<html><body>REGIA: Ron Clements, John Musker<br>PRODUZIONE: USA 1992' + ' '.repeat(300) + '</body></html>');

        const res = await main({
            dryRun: false,
            cacheDir,
            fallbackDirs: [],
            moviesPath: path.join(tmpDir, 'master_movies.jsonl'),
            tvPath: path.join(tmpDir, 'master_tv.jsonl'),
            outputPath,
            disableAnime: true,
            indexPages,
            catalogRecords,
            detailDelayMs: 0,
            detailFetch: async (url) => {
                detailFetchCalls++;
                assert.ok(url.includes('film/aladdin.htm'));
                return {
                    ok: true,
                    arrayBuffer: async () => aladdinBuf.buffer.slice(aladdinBuf.byteOffset, aladdinBuf.byteOffset + aladdinBuf.byteLength)
                };
            }
        });

        assert.equal(detailFetchCalls, 1, 'Aladdin condiviso o ripetuto deve essere scaricato 1 volta sola');
        const byKey = new Map(res.finalRows.map((r) => [`${r.t}:${r.id}`, r.ita]));
        assert.equal(byKey.get('movie:1'), true, 'anim-film:Bubble non deve essere oscurato da film:Bubble');
        assert.equal(byKey.get('movie:812'), true, 'step 4b deve risolvere Aladdin Disney');
        assert.equal(byKey.get('movie:637'), true, 'original_language=it promuove null a true');
        assert.equal(byKey.get('movie:638'), null, 'omonimo non italiano resta null');
        assert.equal(byKey.get('tv:900'), true, 'serie italiana nativa aggiunta come true');
        assert.equal(res.italianOriginalStats.promotedFromNull, 1);
        assert.equal(res.italianOriginalStats.added, 1);

        const meta = JSON.parse(fs.readFileSync(metaPathFor(outputPath), 'utf8'));
        assert.equal(meta.italianOriginals.promotedFromNull, 1);
        assert.equal(meta.italianOriginals.added, 1);
    } finally {
        fs.rmSync(tmpDir, { recursive: true, force: true });
    }
});

test('cli - guardia blocca calo >2% e --ignore-guard consente override esplicito', async () => {
    const fs = require('fs');
    const os = require('os');
    const { main } = require('../cli');
    const { writeAnnotations } = require('../src/writer');

    const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), 'cli-guard-'));
    const cacheDir = path.join(tmpDir, 'cache');
    const outputPath = path.join(tmpDir, 'ita_annotations.jsonl');
    fs.mkdirSync(cacheDir, { recursive: true });

    try {
        const prev = [];
        for (let i = 1; i <= 10; i++) prev.push({ id: `tmdb:movie:${i}`, type: 'movie', ita: true });
        await writeAnnotations(prev, { outputPath });

        const indexPages = [{
            page: 'film-1.htm',
            zone: 'film',
            html: '<html><body><a href="film/uno.htm">Uno</a></body></html>'
        }];
        const catalogRecords = [{
            id: 'tmdb:movie:1', numId: 1, type: 'movie', title: 'Uno',
            year: 2020, key: 'uno', toks: ['uno'], isAnim: false
        }];

        const blocked = await main({
            dryRun: false,
            cacheDir,
            fallbackDirs: [],
            moviesPath: path.join(tmpDir, 'master_movies.jsonl'),
            tvPath: path.join(tmpDir, 'master_tv.jsonl'),
            outputPath,
            disableAnime: true,
            indexPages,
            catalogRecords
        });
        assert.equal(blocked.writeResult.written, false);
        assert.equal(blocked.writeResult.reason, 'guard');
        process.exitCode = 0;

        const overridden = await main({
            dryRun: false,
            ignoreGuard: true,
            guardReason: 'test override intenzionale',
            cacheDir,
            fallbackDirs: [],
            moviesPath: path.join(tmpDir, 'master_movies.jsonl'),
            tvPath: path.join(tmpDir, 'master_tv.jsonl'),
            outputPath,
            disableAnime: true,
            indexPages,
            catalogRecords
        });
        assert.equal(overridden.writeResult.written, true);
        assert.equal(overridden.writeResult.counts.true, 1);
    } finally {
        fs.rmSync(tmpDir, { recursive: true, force: true });
    }
});
