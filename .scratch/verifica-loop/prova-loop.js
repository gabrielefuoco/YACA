/**
 * Il daemon deve fare il secondo giro NELLO STESSO PROCESSO.
 *
 * Difetto verificato in produzione il 28/11: a ogni fine attesa il processo usciva con 0 (la
 * guardia `if (daemonRunning) return` respingeva il rientro dal `finally`) e Docker lo riavviava,
 * rifacendo sync + parquet + Tier 2 + people.db ogni ora.
 *
 * Qui lo si guarda in piccolo: store in una cartella temporanea, client finto, attesa 2 s.
 * Atteso: due cicli, un solo avvio, e il processo ancora vivo alla fine.
 */
const fs = require('fs');
const os = require('os');
const path = require('path');

const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'yaca-loop-'));
process.env.TMDB_DUMP_DIR = tmp;
fs.writeFileSync(path.join(tmp, 'master_movies.jsonl'), '');
fs.writeFileSync(path.join(tmp, 'master_tv.jsonl'), '');

const TmdbDumpStore = require('../../services/tmdb-daemon/tmdbDumpStore');
const { runTmdbDumpDaemon, stopDaemon } = require('../../services/tmdb-daemon/tmdbDumpDaemon');

const avvii = [];
const cicli = [];
const originale = console.log;
console.log = (...args) => {
    const riga = args.join(' ');
    if (riga.includes('Indice DuckDB lasciato') || riga.includes('Cold Start')) avvii.push(Date.now());
    if (riga.includes('Starting Daily Sync') || riga.includes('Cold Start')) cicli.push(Date.now());
    if (riga.includes('Waiting') || riga.includes('Indice DuckDB') || riga.includes('Starting Daily Sync') || riga.includes('Cold Start')) originale(riga);
};

const client = {
    async fetchChanges() { return { results: [], total_pages: 0, total_results: 0 }; },
    async downloadDailyExport() { return []; },
    async fetchMovieOutcome() { return { status: 'not_found', row: null }; },
    async fetchTvOutcome() { return { status: 'not_found', row: null }; }
};

(async () => {
    const store = new TmdbDumpStore(tmp);
    runTmdbDumpDaemon({ intervalMs: 2000, store, client, skipParquetRebuild: true }, client)
        .catch(e => originale('errore dal daemon:', e.message));

    // 9 secondi: due attese da 2 s = spazio per due-tre cicli.
    await new Promise(r => setTimeout(r, 9000));
    originale(`\n=== esito ===\nprocesso ancora vivo: sì\navvii: ${avvii.length} · cicli: ${cicli.length}`);
    originale(avvii.length === 1 && cicli.length >= 2
        ? 'OK: il secondo giro è partito nello stesso processo'
        : 'KO: atteso 1 avvio e almeno 2 cicli');
    stopDaemon();
    process.exit(0);
})();
