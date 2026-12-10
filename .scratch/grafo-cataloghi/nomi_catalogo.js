// Per ogni riga servita dal grafo: qual e' il catalogo curato che le somiglia di piu'?
const duckdb = require('/app/node_modules/duckdb');
const { getPresets } = require('/app/src/catalog/presets');
const db = new duckdb.Database('/data/tmdb/catalog.duckdb', { access_mode: 'READ_ONLY' });
const con = db.connect();
const all = (sql) => new Promise((res, rej) => con.all(sql, (e, r) => (e ? rej(e) : res(r))));
const jac = (a, b) => { let i = 0; for (const x of a) if (b.has(x)) i++; return a.size + b.size - i ? i / (a.size + b.size - i) : 0; };

(async () => {
    const righe = JSON.parse(require('fs').readFileSync('/tmp/righe.json', 'utf8'));   // [{nome, medium, titoli:[key...]}]
    const presets = getPresets();
    const P = [];
    for (const p of presets) {
        const where = (p.filters?.where || []).join(' AND ');
        const table = p.type === 'movie' ? 'movies' : 'tv';
        const order = p.sort?.orderBy || '"popularity" DESC NULLS LAST';
        let rows = [];
        try { rows = await all(`SELECT id FROM ${table} ${where ? 'WHERE ' + where : ''} ORDER BY ${order} LIMIT 40`); } catch (e) { continue; }
        if (!rows.length) continue;
        P.push({ id: p.id, nome: p.name, cat: p.category, set: new Set(rows.map(r => `${table === 'movies' ? 'movie' : 'tv'}:${r.id}`)) });
    }
    console.log(`cataloghi con risultati: ${P.length}\n`);
    for (const r of righe) {
        const set = new Set(r.titoli);
        const best = P.map(p => ({ p, j: jac(set, p.set) })).sort((a, b) => b.j - a.j).slice(0, 3);
        console.log(`RIGA: ${r.nome}`);
        for (const b of best) console.log(`   ${(b.j * 100).toFixed(0).padStart(3)}%  ${b.p.nome}   [${b.p.id}]`);
        console.log('');
    }
    process.exit(0);
})().catch(e => { console.error('ERR', e.message); process.exit(1); });
