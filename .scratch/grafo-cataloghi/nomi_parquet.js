// Quale catalogo curato somiglia di piu' a ogni riga del grafo? Dati da Parquet (snapshot 2026-10-06).
const duckdb = require('/app/node_modules/duckdb');
const { getPresets } = require('/app/src/catalog/presets');
const B = '/data/tmdb/backups/pre-ticket14-20261006-1342';
const db = new duckdb.Database(':memory:');
const con = db.connect();
const all = (sql) => new Promise((res, rej) => con.all(sql, (e, r) => (e ? rej(e) : res(r))));
const jac = (a, b) => { let i = 0; for (const x of a) if (b.has(x)) i++; const u = a.size + b.size - i; return u ? i / u : 0; };

(async () => {
    await all(`CREATE VIEW movies AS SELECT * FROM read_parquet('${B}/movies.parquet')`);
    await all(`CREATE VIEW tv AS SELECT * FROM read_parquet('${B}/tv.parquet')`);
    const n = await all('SELECT (SELECT count(*) FROM movies) AS m, (SELECT count(*) FROM tv) AS t');
    console.log(`snapshot: ${n[0].m} film, ${n[0].t} serie\n`);

    const righe = JSON.parse(require('fs').readFileSync('/tmp/righe.json', 'utf8'));
    const presets = getPresets();
    const P = [];
    let ko = 0;
    for (const p of presets) {
        const where = (p.filters?.where || []).join(' AND ');
        const table = p.type === 'movie' ? 'movies' : 'tv';
        const order = p.sort?.orderBy || '"popularity" DESC NULLS LAST';
        let rows = [];
        try { rows = await all(`SELECT id FROM ${table} ${where ? 'WHERE ' + where : ''} ORDER BY ${order} LIMIT 40`); }
        catch (e) { ko++; continue; }
        if (!rows.length) continue;
        P.push({ id: p.id, nome: p.name, cat: p.category, set: new Set(rows.map(r => `${table === 'movies' ? 'movie' : 'tv'}:${r.id}`)) });
    }
    console.log(`cataloghi con risultati: ${P.length} (query fallite: ${ko})\n`);
    for (const r of righe) {
        const set = new Set(r.titoli);
        const best = P.map(p => ({ p, j: jac(set, p.set) })).sort((a, b) => b.j - a.j).slice(0, 3);
        console.log(`RIGA (${r.medium}): ${r.nome.slice(0, 62)}`);
        for (const b of best) console.log(`   ${String(Math.round(b.j * 100)).padStart(3)}%  ${b.p.nome}  ·  ${b.p.cat}  [${b.p.id}]`);
        console.log('');
    }
    process.exit(0);
})().catch(e => { console.error('ERR', e.message); process.exit(1); });
