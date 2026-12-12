/**
 * Misura (read-only) della porta dei semi sul DB di produzione, eseguita col codice
 * dell'immagine (PRIMA) e con il codice nuovo copiato sopra (DOPO).
 * Nessuna scrittura sul database: solo `find`/`lean`.
 */
const fs = require('fs');
const path = require('path');

const USER = process.env.MISURA_USER || 'REOZrGNRr3';

if (process.env.NEW_SEEDS_DIR) {
    fs.copyFileSync(path.join(process.env.NEW_SEEDS_DIR, 'stremioState.js'), '/app/src/library/stremioState.js');
    fs.copyFileSync(path.join(process.env.NEW_SEEDS_DIR, 'seeds.js'), '/app/src/library/seeds.js');
    console.log('# codice: NUOVO (seeds.js + stremioState.js copiati sopra l\'immagine)');
} else {
    console.log('# codice: IMMAGINE (codice in produzione)');
}

const mongoose = require('mongoose');

// Stesse inizializzazioni di `index.js`: anima + indice locale (DuckDB) in RAM.
// Servono alla risoluzione IMDb→TMDB, che nel servizio vero è già calda all'avvio.
process.env.DUCKDB_PATH = process.env.DUCKDB_PATH || '/duck/catalog.duckdb';

(async () => {
    await require('/app/src/anime').animeMappingStore.init();
    await require('/app/src/indice').init();
    await mongoose.connect(process.env.MONGODB_URI, { serverSelectionTimeoutMS: 20000 });
    const db = mongoose.connection.db;
    const account = await db.collection('useraccounts').findOne({ _id: USER })
        || await db.collection('useraccounts').findOne({ userId: USER });
    const addonUuid = account?.addonUuid;

    const { semiDi } = require('/app/src/library/seeds');
    const indice = require('/app/src/indice');
    const risultato = {
        addonUuid,
        sondaImdb: Object.keys(await indice.resolveImdbIds(['tt0092067', 'tt0095327'])),
        perMedio: {}
    };
    for (const medium of ['movie', 'tv']) {
        const r = await semiDi({ userId: USER, context: 'global', medium, user: { uuid: addonUuid } });
        const date = [...r.ultimaVisione.values()].filter(t => Number.isFinite(t) && t > 0);
        risultato.perMedio[medium] = {
            semiDistinti: r.seeds.size,
            counts: r.counts,
            visioniConData: date.length,
            ultimaVisione: date.length ? new Date(Math.max(...date)).toISOString() : null,
            newGirlSeme: r.seeds.has('1420'),
            newGirlPlays: r.plays.get('1420') ?? null,
            newGirlUltimaVisione: r.ultimaVisione.has('1420') ? new Date(r.ultimaVisione.get('1420')).toISOString() : null,
            fuoriCanone: (r.fuoriCanone || []).length,
            fuoriCanonePerMotivo: (r.fuoriCanone || []).reduce((acc, x) => { acc[x.motivo] = (acc[x.motivo] || 0) + 1; return acc; }, {}),
            fuoriCanoneEsempi: (r.fuoriCanone || []).slice(0, 6).map(x => `${x.itemId}:${x.motivo}`),
            conteggiLibreria: r.conteggiLibreria || null
        };
    }
    console.log(JSON.stringify(risultato, null, 2));
    await mongoose.disconnect();
    process.exit(0);
})().catch(err => { console.error('ERRORE:', err.message); process.exit(1); });
