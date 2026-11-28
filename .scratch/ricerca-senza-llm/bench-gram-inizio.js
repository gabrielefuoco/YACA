/** Chiavi corte a inizio parola: quante voci e quanta RAM. */
const path = require('path');
const duckdb = require('duckdb');
const { creaIndiceSemi } = require('../../src/ricerca/semiTitoli');
const heap = () => { if (global.gc) global.gc(); return process.memoryUsage().heapUsed; };

function leggi(percorso, colonne) {
    return new Promise((ok, ko) => {
        const db = new duckdb.Database(':memory:');
        db.all(`SELECT ${colonne} FROM read_parquet('${percorso}') WHERE id IS NOT NULL`, (e, r) => {
            db.close();
            if (e) return ko(e);
            ok(r);
        });
    });
}

(async () => {
    const film = await leggi(path.resolve(__dirname, '../../.cache/tmdb/movies.parquet'),
        'id, title AS titolo, original_title AS titoloOriginale, COALESCE(vote_count, 0) AS voti');
    const serie = await leggi(path.resolve(__dirname, '../../.cache/tmdb/tv.parquet'),
        'id, name AS titolo, original_name AS titoloOriginale, COALESCE(vote_count, 0) AS voti');
    const norme = creaIndiceSemi([...film, ...serie]).norme;
    for (const L of [3, 4, 5, 6]) {
        const h0 = heap();
        const m = new Map();
        for (let i = 0; i < norme.length; i++) {
            const c = norme[i].replace(/ /g, '');
            let pos = 0;
            for (const p of norme[i].split(' ')) {
                const chiave = c.slice(pos, pos + L);
                if (chiave.length === L) {
                    const lista = m.get(chiave);
                    if (!lista) m.set(chiave, [i]);
                    else if (lista[lista.length - 1] !== i) lista.push(i);
                }
                pos += p.length;
            }
        }
        const h1 = heap();
        const voci = Array.from(m.values()).reduce((s, l) => s + l.length, 0);
        const media = voci / m.size;
        console.log(`${L}-gram a inizio parola: ${m.size} chiavi / ${voci} voci (media ${media.toFixed(1)}), ${((h1 - h0) / 1048576).toFixed(1)} MB`);
    }
    process.exit(0);
})().catch(e => { console.error(e.stack); process.exit(1); });
