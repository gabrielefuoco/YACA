/**
 * Se la configurazione non si risolve (database giù, guasto transitorio), la rotta Stremio
 * risponde 200 con il vuoto del protocollo — non 500.
 */
const express = require('express');
const http = require('http');

const mockResolve = jest.fn();
jest.mock('../src/models/UserConfig', () => ({
    resolveUserConfig: (...args) => mockResolve(...args)
}));

const stremioRouter = require('../src/api/stremio');

function richiesta(server, percorso) {
    return new Promise((resolve, reject) => {
        const { port } = server.address();
        http.get({ host: '127.0.0.1', port, path: percorso }, (res) => {
            let corpo = '';
            res.on('data', (p) => { corpo += p; });
            res.on('end', () => {
                let json = null;
                try { json = JSON.parse(corpo); } catch { /* non JSON */ }
                resolve({ stato: res.statusCode, json });
            });
        }).on('error', reject);
    });
}

describe('configurazione non risolvibile: 200 col vuoto, non 500', () => {
    let server;
    beforeAll((done) => {
        const app = express();
        app.use(stremioRouter);
        server = app.listen(0, '127.0.0.1', done);
    });
    // `server.close(done)` passava a `done` anche un eventuale errore: la suite risultava
    // fallita pur con i due test verdi. La chiusura si aspetta, senza propagare errori.
    afterAll(() => new Promise((resolve) => server.close(() => resolve())));

    it('catalogo: 200 con metas vuote', async () => {
        mockResolve.mockRejectedValueOnce(new Error('Mongo down'));
        const r = await richiesta(server, '/utente/catalog/movie/yaca_home.json');
        expect(r.stato).toBe(200);
        expect(r.json).toEqual({ metas: [] });
    });

    it('meta: 200 con meta null', async () => {
        mockResolve.mockRejectedValueOnce(new Error('Mongo down'));
        const r = await richiesta(server, '/utente/meta/movie/tt0111161.json');
        expect(r.stato).toBe(200);
        expect(r.json).toEqual({ meta: null });
    });
});
