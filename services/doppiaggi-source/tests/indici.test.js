const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('fs');
const path = require('path');
const os = require('os');
const {
    findCachedFile,
    readHtmlFile,
    extractLetterPages,
    selectPagesForRefresh,
    fetchAllIndices,
    KNOWN_PAGES
} = require('../src/indici');

test('indici.js - Rilevamento file in cache e lettura windows-1252', () => {
    const fixtureDir = path.resolve(__dirname, 'fixtures');
    const cached = findCachedFile('fixture-film.htm', fixtureDir, [], 50);
    assert.ok(cached, 'Deve trovare fixture-film.htm nella directory');

    const html = readHtmlFile(cached);
    assert.ok(html.includes('CINEMA - INDICE'));
    assert.ok(html.includes('Curiosità e Speciali') || html.includes('Curiosit&agrave;'));
});

test('indici.js - Estrazione pagine lettera escludendo news e css', () => {
    const sampleHtml = `
        <a href="telefilm-1.htm">1</a>
        <a href="telefilm-2.htm">2</a>
        <a href="telefilmnews.htm">News</a>
        <a href="telefilmnews-dvd.htm">DVD</a>
        <a href="style.css">CSS</a>
    `;

    const letters = extractLetterPages(sampleHtml, 'telefilm');
    assert.equal(letters.length, 2);
    assert.ok(letters.includes('telefilm-1.htm'));
    assert.ok(letters.includes('telefilm-2.htm'));
    assert.equal(letters.includes('telefilmnews.htm'), false);
});

test('indici.js - KNOWN_PAGES contiene le 4 zone incluse anim-film-1..6 per un totale atteso di 87 pagine', () => {
    assert.ok(KNOWN_PAGES.film);
    assert.ok(KNOWN_PAGES.telefilm);
    assert.ok(KNOWN_PAGES.anim);
    assert.ok(KNOWN_PAGES.soap);
    assert.equal(KNOWN_PAGES.altro, undefined, 'La zona altro NON deve essere presente');
    for (let i = 1; i <= 6; i++) {
        assert.ok(KNOWN_PAGES.anim.includes(`anim-film-${i}.htm`), `anim-film-${i}.htm deve essere in KNOWN_PAGES.anim`);
    }

    const totalPages =
        KNOWN_PAGES.film.length +
        KNOWN_PAGES.telefilm.length +
        KNOWN_PAGES.anim.length +
        KNOWN_PAGES.soap.length;
    // 27 + 25 + 32 + 3 = 87 pagine (anim-film.htm + anim-film-1..6.htm)
    assert.equal(totalPages, 87);
});

test('indici.js - Rotazione: tre pagine, due scadute, maxRefreshPerRun: 1 -> scelta con mtime più vecchio', () => {
    const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), 'indici-rot-'));
    try {
        const fixtureHtml = fs.readFileSync(path.resolve(__dirname, 'fixtures', 'fixture-film.htm'));
        const pages = ['page-a.htm', 'page-b.htm', 'page-c.htm'];
        const now = Date.parse('2026-11-15T12:00:00Z');

        const pathA = path.join(tmpDir, 'page-a.htm');
        fs.writeFileSync(pathA, fixtureHtml);
        const timeA = new Date(now - 30 * 3600 * 1000); // 30h fa (scaduta, più vecchia)
        fs.utimesSync(pathA, timeA, timeA);

        const pathB = path.join(tmpDir, 'page-b.htm');
        fs.writeFileSync(pathB, fixtureHtml);
        const timeB = new Date(now - 20 * 3600 * 1000); // 20h fa (scaduta)
        fs.utimesSync(pathB, timeB, timeB);

        const pathC = path.join(tmpDir, 'page-c.htm');
        fs.writeFileSync(pathC, fixtureHtml);
        const timeC = new Date(now - 2 * 3600 * 1000); // 2h fa (fresca)
        fs.utimesSync(pathC, timeC, timeC);

        const plan = selectPagesForRefresh(pages, tmpDir, [], 50, { now, maxRefreshPerRun: 1 });
        assert.equal(plan.totalStale, 2);
        assert.deepEqual(Array.from(plan.selectedStale), ['page-a.htm']);
        assert.equal(plan.missing.size, 0);
    } finally {
        fs.rmSync(tmpDir, { recursive: true, force: true });
    }
});

test('indici.js - Fresca non si scarica: mtime di 1 h fa con TTL 12 h -> zero richieste per quella pagina', async () => {
    const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), 'indici-fresh-'));
    try {
        const fixtureHtml = fs.readFileSync(path.resolve(__dirname, 'fixtures', 'fixture-film.htm'));
        const now = Date.parse('2026-11-15T12:00:00Z');
        const filePath = path.join(tmpDir, 'film-fresh.htm');
        fs.writeFileSync(filePath, fixtureHtml);
        const timeFresh = new Date(now - 1 * 3600 * 1000);
        fs.utimesSync(filePath, timeFresh, timeFresh);

        let netCalls = 0;
        const results = await fetchAllIndices({
            cacheDir: tmpDir,
            fallbackDirs: [],
            pages: ['film-fresh.htm'],
            minBytes: 50,
            delayMs: 0,
            now,
            fetch: async () => {
                netCalls++;
                throw new Error('Chiamata di rete non attesa per pagina fresca');
            }
        });

        assert.equal(netCalls, 0);
        assert.equal(results.length, 1);
        assert.equal(results[0].fromCache, true);
        assert.equal(results[0].page, 'film-fresh.htm');
    } finally {
        fs.rmSync(tmpDir, { recursive: true, force: true });
    }
});

test('indici.js - Errore su scaduta con copia -> riusa la copia, nessuna eccezione', async () => {
    const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), 'indici-stale-err-'));
    try {
        const fixtureHtml = fs.readFileSync(path.resolve(__dirname, 'fixtures', 'fixture-film.htm'));
        const now = Date.parse('2026-11-15T12:00:00Z');
        const filePath = path.join(tmpDir, 'film-stale.htm');
        fs.writeFileSync(filePath, fixtureHtml);
        const timeStale = new Date(now - 24 * 3600 * 1000);
        fs.utimesSync(filePath, timeStale, timeStale);

        let netCalls = 0;
        const results = await fetchAllIndices({
            cacheDir: tmpDir,
            fallbackDirs: [],
            pages: ['film-stale.htm'],
            minBytes: 50,
            delayMs: 0,
            now,
            maxRefreshPerRun: 1,
            fetch: async () => {
                netCalls++;
                throw new Error('503 Service Unavailable');
            }
        });

        assert.equal(netCalls, 1);
        assert.equal(results.length, 1);
        assert.equal(results[0].fromCache, true);
        assert.equal(results[0].page, 'film-stale.htm');
        assert.ok(results[0].html.includes('CINEMA - INDICE'));
    } finally {
        fs.rmSync(tmpDir, { recursive: true, force: true });
    }
});

test('indici.js - Errore su assente -> il giro prosegue sulle altre', async () => {
    const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), 'indici-missing-err-'));
    try {
        const fixtureHtml = fs.readFileSync(path.resolve(__dirname, 'fixtures', 'fixture-film.htm'));
        const now = Date.parse('2026-11-15T12:00:00Z');

        const cachedFile = path.join(tmpDir, 'present.htm');
        fs.writeFileSync(cachedFile, fixtureHtml);
        const timeFresh = new Date(now - 1 * 3600 * 1000);
        fs.utimesSync(cachedFile, timeFresh, timeFresh);

        const results = await fetchAllIndices({
            cacheDir: tmpDir,
            fallbackDirs: [],
            pages: ['missing-fail.htm', 'present.htm', 'missing-ok.htm'],
            minBytes: 50,
            delayMs: 0,
            now,
            fetch: async (url) => {
                if (url.includes('missing-fail.htm')) {
                    throw new Error('404 Not Found');
                }
                return {
                    ok: true,
                    arrayBuffer: async () => fixtureHtml.buffer.slice(fixtureHtml.byteOffset, fixtureHtml.byteOffset + fixtureHtml.byteLength)
                };
            }
        });

        assert.equal(results.length, 2);
        assert.equal(results.some((r) => r.page === 'missing-fail.htm'), false);
        assert.equal(results.some((r) => r.page === 'present.htm' && r.fromCache === true), true);
        assert.equal(results.some((r) => r.page === 'missing-ok.htm' && r.fromCache === false), true);
    } finally {
        fs.rmSync(tmpDir, { recursive: true, force: true });
    }
});

test('indici.js - Cache di produzione (87 file scaduti di 44 giorni): ruota tutti i file entro 4 giri con budget ~22', async () => {
    const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), 'indici-prod-bug-'));
    try {
        const fixtureHtml = fs.readFileSync(path.resolve(__dirname, 'fixtures', 'fixture-film.htm'));
        const now = Date.now();
        const prodDate = new Date(now - 44 * 24 * 3600 * 1000); // 44 giorni fa

        const allPages = [];
        for (const zone of ['film', 'telefilm', 'anim', 'soap']) {
            for (const p of KNOWN_PAGES[zone]) {
                if (!allPages.some((x) => x.page === p)) {
                    allPages.push({ page: p, zone });
                }
            }
        }
        assert.equal(allPages.length, 87);

        for (const { page } of allPages) {
            const p = path.join(tmpDir, page);
            fs.writeFileSync(p, fixtureHtml);
            fs.utimesSync(p, prodDate, prodDate);
        }

        const refreshedSoFar = new Set();
        const runsDownloads = [];

        for (let run = 1; run <= 4; run++) {
            let downloadedThisRun = 0;

            await fetchAllIndices({
                cacheDir: tmpDir,
                fallbackDirs: [],
                minBytes: 50,
                delayMs: 0,
                fetch: async (url) => {
                    const pageName = url.split('/').pop();
                    downloadedThisRun++;
                    refreshedSoFar.add(pageName);
                    return {
                        ok: true,
                        arrayBuffer: async () => fixtureHtml.buffer.slice(fixtureHtml.byteOffset, fixtureHtml.byteOffset + fixtureHtml.byteLength)
                    };
                }
            });

            runsDownloads.push(downloadedThisRun);
        }

        assert.deepEqual(runsDownloads, [22, 22, 22, 21]);
        assert.equal(refreshedSoFar.size, 87);

        const planAfter4Runs = selectPagesForRefresh(allPages, tmpDir, [], 50);
        assert.equal(planAfter4Runs.totalStale, 0);
        assert.equal(planAfter4Runs.selectedStale.size, 0);
    } finally {
        fs.rmSync(tmpDir, { recursive: true, force: true });
    }
});

test('indici.js - fetchDetailPage: cache su disco e ripiego offline', async () => {
    const { fetchDetailPage } = require('../src/indici');
    const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), 'indici-detail-'));
    try {
        const htmlBody = Buffer.from('<html><body>REGIA: Ron Clements<br>PRODUZIONE: USA 1992' + ' '.repeat(300) + '</body></html>');
        let calls = 0;
        const mockFetch = async () => {
            calls++;
            return {
                ok: true,
                arrayBuffer: async () => htmlBody.buffer.slice(htmlBody.byteOffset, htmlBody.byteOffset + htmlBody.byteLength)
            };
        };

        const first = await fetchDetailPage('film/aladdin.htm', { cacheDir: tmpDir, delayMs: 0, fetch: mockFetch });
        assert.ok(first);
        assert.equal(first.fromCache, false);
        assert.equal(calls, 1);

        const second = await fetchDetailPage('film/aladdin.htm', { cacheDir: tmpDir, delayMs: 0, offline: true });
        assert.ok(second);
        assert.equal(second.fromCache, true);
        assert.ok(second.html.includes('Ron Clements'));
    } finally {
        fs.rmSync(tmpDir, { recursive: true, force: true });
    }
});

test('indici.js - fetchDetailPage: !res.ok, payload < minBytes, network throw, fallbackDirs, cache negativa e forceRefresh', async () => {
    const { fetchDetailPage } = require('../src/indici');
    const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), 'indici-detail-neg-'));
    const fallbackDir = fs.mkdtempSync(path.join(os.tmpdir(), 'indici-detail-fb-'));
    try {
        // 1. !res.ok -> cache negativa evita refetch entro TTL, forceRefresh ritenta
        let calls404 = 0;
        const r404 = await fetchDetailPage('film/missing404.htm', {
            cacheDir: tmpDir,
            delayMs: 0,
            quiet: true,
            fetch: async () => {
                calls404++;
                return { ok: false, status: 404 };
            }
        });
        assert.equal(r404, null);
        assert.equal(calls404, 1);

        const r404Cached = await fetchDetailPage('film/missing404.htm', {
            cacheDir: tmpDir,
            delayMs: 0,
            quiet: true,
            fetch: async () => {
                calls404++;
                return { ok: false, status: 404 };
            }
        });
        assert.equal(r404Cached, null);
        assert.equal(calls404, 1, 'la cache negativa deve bloccare il secondo tentativo entro TTL');

        const okBuf = Buffer.from('<html><body>PRODUZIONE: USA 1995' + ' '.repeat(300) + '</body></html>');
        const rForced = await fetchDetailPage('film/missing404.htm', {
            cacheDir: tmpDir,
            delayMs: 0,
            quiet: true,
            forceRefresh: true,
            fetch: async () => {
                calls404++;
                return {
                    ok: true,
                    arrayBuffer: async () => okBuf.buffer.slice(okBuf.byteOffset, okBuf.byteOffset + okBuf.byteLength)
                };
            }
        });
        assert.ok(rForced && rForced.fromCache === false);
        assert.equal(calls404, 2, 'forceRefresh deve bypassare la cache negativa');

        // 2. payload < minBytes -> cache negativa
        let callsShort = 0;
        const shortBuf = Buffer.from('<html>tiny</html>');
        const rShort = await fetchDetailPage('film/short.htm', {
            cacheDir: tmpDir,
            delayMs: 0,
            minBytes: 300,
            quiet: true,
            fetch: async () => {
                callsShort++;
                return {
                    ok: true,
                    arrayBuffer: async () => shortBuf.buffer.slice(shortBuf.byteOffset, shortBuf.byteOffset + shortBuf.byteLength)
                };
            }
        });
        assert.equal(rShort, null);
        await fetchDetailPage('film/short.htm', {
            cacheDir: tmpDir,
            delayMs: 0,
            minBytes: 300,
            quiet: true,
            fetch: async () => {
                callsShort++;
                return { ok: false, status: 500 };
            }
        });
        assert.equal(callsShort, 1, 'risposta < minBytes va in cache negativa');

        // 3. network throw -> cache negativa
        let callsErr = 0;
        const rErr = await fetchDetailPage('film/neterr.htm', {
            cacheDir: tmpDir,
            delayMs: 0,
            quiet: true,
            fetch: async () => {
                callsErr++;
                throw new Error('ECONNRESET');
            }
        });
        assert.equal(rErr, null);
        await fetchDetailPage('film/neterr.htm', {
            cacheDir: tmpDir,
            delayMs: 0,
            quiet: true,
            fetch: async () => {
                callsErr++;
                return { ok: true };
            }
        });
        assert.equal(callsErr, 1, 'errore di rete va in cache negativa');

        // 4. fallbackDirs
        fs.mkdirSync(path.join(fallbackDir, 'details'), { recursive: true });
        fs.writeFileSync(path.join(fallbackDir, 'details', 'film__fromfb.htm'), okBuf);
        const rFb = await fetchDetailPage('film/fromfb.htm', {
            cacheDir: tmpDir,
            fallbackDirs: [fallbackDir],
            delayMs: 0,
            fetch: async () => {
                throw new Error('non deve chiamare rete con fallbackDirs');
            }
        });
        assert.ok(rFb && rFb.fromCache === true);
    } finally {
        fs.rmSync(tmpDir, { recursive: true, force: true });
        fs.rmSync(fallbackDir, { recursive: true, force: true });
    }
});

test('indici.js - Routing end-to-end hub anim-film.htm -> anim-film-1..7.htm + parseIndexPage', async () => {
    const { parseIndexPage } = require('../src/parse');
    const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), 'indici-hub-e2e-'));
    try {
        const hubHtml = Buffer.from(
            '<html><body><a href="anim-film-1.htm">A-B</a><a href="anim-film-7.htm">Extra</a>' + ' '.repeat(500) + '</body></html>'
        );
        const sub1Html = Buffer.from(
            '<html><body><a href="film/biancaneveeisettenani.htm">Biancaneve e i sette nani</a>' + ' '.repeat(500) + '</body></html>'
        );
        const sub7Html = Buffer.from(
            '<html><body><a href="film1/nuovoanim.htm">Nuovo Film Animato</a>' + ' '.repeat(500) + '</body></html>'
        );

        const pages = await fetchAllIndices({
            cacheDir: tmpDir,
            fallbackDirs: [],
            minBytes: 100,
            delayMs: 0,
            fetch: async (url) => {
                const name = url.split('/').pop();
                let buf = Buffer.from('<html><body>' + ' '.repeat(500) + '</body></html>');
                if (name === 'anim-film.htm') buf = hubHtml;
                else if (name === 'anim-film-1.htm') buf = sub1Html;
                else if (name === 'anim-film-7.htm') buf = sub7Html;
                return {
                    ok: true,
                    arrayBuffer: async () => buf.buffer.slice(buf.byteOffset, buf.byteOffset + buf.byteLength)
                };
            }
        });

        assert.ok(pages.some((p) => p.page === 'anim-film-7.htm'), 'deve scoprire dinamicamente anim-film-7.htm dal hub');
        const entries = pages.flatMap((p) => parseIndexPage(p.html, p.page));
        const biancaneve = entries.find((e) => e.href === 'film/biancaneveeisettenani.htm');
        const nuovo = entries.find((e) => e.href === 'film1/nuovoanim.htm');
        assert.ok(biancaneve && biancaneve.type === 'movie' && biancaneve.isAnimZone === true);
        assert.ok(nuovo && nuovo.type === 'movie' && nuovo.isAnimZone === true);
    } finally {
        fs.rmSync(tmpDir, { recursive: true, force: true });
    }
});

test('decodeHtml: pagina UTF-8 e pagina windows-1252 danno lo stesso testo accentato', () => {
    const { decodeHtml } = require('../src/indici');

    const utf8 = Buffer.from('Qualcuno volò sul nido del cuculo', 'utf8');
    const cp1252 = Buffer.from(
        [...'Qualcuno vol'].map((c) => c.charCodeAt(0)).concat([0xf2]).concat([...' sul nido del cuculo'].map((c) => c.charCodeAt(0)))
    );
    const ascii = Buffer.from('Léon senza accenti', 'ascii');

    assert.equal(decodeHtml(utf8), 'Qualcuno volò sul nido del cuculo');
    assert.equal(decodeHtml(cp1252), 'Qualcuno volò sul nido del cuculo');
    assert.ok(!decodeHtml(utf8).includes('\uFFFD'));
    assert.equal(decodeHtml(ascii), 'Léon senza accenti');
});
