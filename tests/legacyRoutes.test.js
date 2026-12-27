/**
 * tests/legacyRoutes.test.js
 *
 * Le rotte legacy rimosse il 04/12/2026 non devono tornare per sbaglio.
 *
 * Decisione (`.scratch/docs-refresh/bug-analysis.md`, gruppo F): quattro famiglie su cinque non
 * avevano chiamanti nel repo e sono state rimosse — `GET /api/tmdb/search/*`,
 * `POST /api/validate-tmdb-key`, `GET /api/presets`, `POST /trakt/device/{code,token}`.
 * `/:userHandle/stream/:type/:id.json` invece RESTA: il manifest attuale non dichiara la risorsa
 * `stream`, ma un client Stremio già installato ha in cache il manifest vecchio e continua a
 * chiamarla (VERSIONE_MANIFEST cambia solo quando la versione del manifest cambia).
 *
 * Qui si interroga l'app vera (`index.js`) su una porta effimera: se qualcuno rimonta una delle
 * rotte rimosse, questo test torna rosso; se qualcuno toglie `/stream`, pure.
 *
 * L'app viene caricata con `MONGODB_URI` vuoto: `connectDB()` è fire-and-forget e non deve
 * provare a raggiungere Atlas durante i test (il ritentativo è su un timer `unref`).
 */

process.env.MONGODB_URI = '';

const http = require('http');

const app = require('../index');

let server;
let baseUrl;

const richiesta = (metodo, urlPath, corpo = null) => new Promise((resolve, reject) => {
    const dati = corpo === null ? null : JSON.stringify(corpo);
    const req = http.request(`${baseUrl}${urlPath}`, {
        method: metodo,
        headers: dati
            ? { 'Content-Type': 'application/json', 'Content-Length': Buffer.byteLength(dati) }
            : {}
    }, (res) => {
        const chunks = [];
        res.on('data', (c) => chunks.push(c));
        res.on('end', () => resolve({
            status: res.statusCode,
            body: Buffer.concat(chunks).toString('utf8')
        }));
    });
    req.on('error', reject);
    if (dati) req.write(dati);
    req.end();
});

beforeAll((done) => {
    server = app.listen(0, '127.0.0.1', () => {
        baseUrl = `http://127.0.0.1:${server.address().port}`;
        done();
    });
});

afterAll(async () => {
    // `index.js` apre ioredis e DuckDB all'import: senza chiuderli il worker Jest resta vivo
    // ~9 s e viene ucciso a forza («worker failed to exit gracefully»). Si chiude quello che
    // l'app ha aperto, e niente di piu': un errore di chiusura non deve far fallire la suite.
    await new Promise((resolve) => server.close(resolve));
    for (const chiudi of [
        async () => { const redisClient = require('../src/cache/redisClient'); if (redisClient?.quit) await redisClient.quit(); },
        async () => { const duckDbStore = require('../src/indice/duckDbStore'); if (duckDbStore?.close) await new Promise((r) => duckDbStore.close(() => r())); }
    ]) {
        try { await chiudi(); } catch { /* gia' chiuso, o mai aperto: non e' un guasto del test */ }
    }
});

describe('rotte legacy rimosse: 404', () => {
    test.each([
        ['GET', '/api/tmdb/search/multi?query=alien'],
        ['GET', '/api/tmdb/search/keyword?query=alien'],
        ['GET', '/api/tmdb/search/person?query=ridley'],
        ['GET', '/api/tmdb/search/genre?query=28'],
        ['POST', '/api/validate-tmdb-key'],
        ['GET', '/api/presets']
    ])('%s %s risponde 404', async (metodo, urlPath) => {
        const { status } = await richiesta(metodo, urlPath, metodo === 'POST' ? {} : null);
        expect(status).toBe(404);
    });

    test('POST /trakt/device/code risponde 404', async () => {
        const { status } = await richiesta('POST', '/trakt/device/code', {});
        expect(status).toBe(404);
    });

    test('POST /trakt/device/token risponde 404', async () => {
        const { status } = await richiesta('POST', '/trakt/device/token', { device_code: 'x' });
        expect(status).toBe(404);
    });

    test('POST /api/auth/stremio risponde 404 (rimossa il 27/12/2026: era un doppione con authKey in chiaro)', async () => {
        const { status } = await richiesta('POST', '/api/auth/stremio', { email: 'a@b.c', password: 'x' });
        expect(status).toBe(404);
    });
});

describe('/stream resta per i manifest in cache', () => {
    test('GET /:userHandle/stream/:type/:id.json risponde 200 con streams vuoti', async () => {
        const { status, body } = await richiesta('GET', '/unUtente/stream/movie/tt0133093.json');
        expect(status).toBe(200);
        expect(JSON.parse(body)).toEqual({ streams: [] });
    });

    test('la variante con configVersion risponde 200', async () => {
        const { status, body } = await richiesta('GET', '/unUtente/abc123/stream/series/tt0944947:1:1.json');
        expect(status).toBe(200);
        expect(JSON.parse(body)).toEqual({ streams: [] });
    });
});
