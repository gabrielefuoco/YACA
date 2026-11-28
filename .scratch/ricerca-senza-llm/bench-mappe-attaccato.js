/** Quanto costano in RAM le strutture candidate per il passaggio «attaccato». */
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
    const indice = creaIndiceSemi([...film, ...serie]);
    const norme = indice.norme;
    console.log(`titoli: ${norme.length}, caratteri compatti: ${norme.reduce((s, n) => s + n.replace(/ /g, '').length, 0)}`);

    const prova = (nome, costruisci) => {
        const h0 = heap();
        const m = costruisci();
        const h1 = heap();
        const voci = Array.from(m.values()).reduce((s, l) => s + l.length, 0);
        console.log(`${nome}: ${m.size} chiavi / ${voci} voci, ${((h1 - h0) / 1048576).toFixed(1)} MB`);
    };

    prova('6-gram sliding', () => {
        const m = new Map();
        for (let i = 0; i < norme.length; i++) {
            const c = norme[i].replace(/ /g, '');
            for (let k = 0; k + 6 <= c.length; k++) {
                const chiave = c.slice(k, k + 6);
                const lista = m.get(chiave);
                if (!lista) m.set(chiave, [i]);
                else if (lista[lista.length - 1] !== i) lista.push(i);
            }
        }
        return m;
    });

    prova('trigrammi', () => {
        const m = new Map();
        for (let i = 0; i < norme.length; i++) {
            const c = norme[i].replace(/ /g, '');
            for (let k = 0; k + 3 <= c.length; k++) {
                const chiave = c.slice(k, k + 3);
                const lista = m.get(chiave);
                if (!lista) m.set(chiave, [i]);
                else if (lista[lista.length - 1] !== i) lista.push(i);
            }
        }
        return m;
    });

    prova('5-gram sliding', () => {
        const m = new Map();
        for (let i = 0; i < norme.length; i++) {
            const c = norme[i].replace(/ /g, '');
            for (let k = 0; k + 5 <= c.length; k++) {
                const chiave = c.slice(k, k + 5);
                const lista = m.get(chiave);
                if (!lista) m.set(chiave, [i]);
                else if (lista[lista.length - 1] !== i) lista.push(i);
            }
        }
        return m;
    });
    prova('6-gram a inizio parola', () => {
        const m = new Map();
        for (let i = 0; i < norme.length; i++) {
            const parole = norme[i].split(' ');
            let pos = 0;
            for (const p of parole) {
                const c = norme[i].replace(/ /g, '');
                const chiave = c.slice(pos, pos + 6);
                if (chiave.length === 6) {
                    const lista = m.get(chiave);
                    if (!lista) m.set(chiave, [i]);
                    else if (lista[lista.length - 1] !== i) lista.push(i);
                }
                pos += p.length;
            }
        }
        return m;
    });
    process.exit(0);
})().catch(e => { console.error(e.stack); process.exit(1); });
