/**
 * Quattro difetti trovati dall'audit dei bug, ognuno con la sua prova.
 */
// La funzione che costruisce la WHERE dai filtri (esportata dal provider).
const { buildPresetFromFilters } = require('../src/indice/duckDbProvider');

describe('filtri numerici a zero', () => {
    it('`voto 0-0` non diventa «tutto il catalogo»', () => {
        // Prima: `if (q['vote_average.gte'])` scartava lo 0 e la WHERE restava vuota.
        const preset = buildPresetFromFilters({ 'vote_average.gte': 0, 'vote_average.lte': 0 }, 'movie');
        const sql = preset.where.join(' AND ');
        expect(sql).toContain('"vote_average" >= 0');
        expect(sql).toContain('"vote_average" <= 0');
    });

    it('`durata 0-0` filtra, non ignora', () => {
        const preset = buildPresetFromFilters({ 'with_runtime.gte': 0, 'with_runtime.lte': 0 }, 'movie');
        const sql = preset.where.join(' AND ');
        expect(sql).toContain('"runtime" >= 0');
        expect(sql).toContain('"runtime" BETWEEN 1 AND 0');
    });
});

describe('i TTL dei dettagli arrivano da chi li dichiara', () => {
    it('non sono undefined', () => {
        // `tmdb.js` li importava da `config`, dove non esistono: la cache dei dettagli valeva
        // `undefined` e scadeva col default, quindi ogni pagina rifaceva le chiamate TMDB.
        const ttl = require('../src/clients/tmdbBudget');
        expect(ttl.MOVIE_DETAILS_TTL_MS).toBeGreaterThan(0);
        expect(ttl.SERIES_FINISHED_TTL_MS).toBeGreaterThan(0);
        expect(ttl.SERIES_ONGOING_TTL_MS).toBeGreaterThan(0);
    });
});

describe('la rotta catch-all ha il suo percorso', () => {
    it('index.js dichiara frontendIndexPath prima di usarlo', () => {
        // Successo davvero in produzione: togliendo /api/clear-cache era sparita anche la
        // dichiarazione, e ogni percorso senza estensione rispondeva 500
        // («frontendIndexPath is not defined»).
        const fs = require('fs');
        const path = require('path');
        const sorgente = fs.readFileSync(path.join(__dirname, '..', 'index.js'), 'utf8');
        const dichiarazione = sorgente.indexOf("const frontendIndexPath");
        const primoUso = sorgente.indexOf('fs.existsSync(frontendIndexPath)');
        expect(dichiarazione).toBeGreaterThan(0);
        expect(dichiarazione).toBeLessThan(primoUso);
    });
});
