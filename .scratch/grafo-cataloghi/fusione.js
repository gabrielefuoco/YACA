const duckdb = require('duckdb');
const fs = require('fs');
const { getPresets } = require('../../src/catalog/presets');
const db = new duckdb.Database('.cache/tmdb/catalog.duckdb', {access_mode:'READ_ONLY'});
const con = db.connect();
const all = (sql) => new Promise((res, rej) => con.all(sql, (e, r) => e ? rej(e) : res(r)));
const shelves = fs.readFileSync('.scratch/grafo-cataloghi/shelves.txt','utf8').split('\n')
  .filter(l=>l.startsWith('SHELF')).map(l=>{const p=l.split('\t');return {id:p[1],nome:p[2],set:new Set(p[3].split(','))};});
(async () => {
  const presets = getPresets();
  const P = [];
  for (const p of presets) {
    const where = (p.filters?.where || []).join(' AND ');
    const table = p.type === 'movie' ? 'movies' : 'tv';
    const order = p.sort?.orderBy || '"popularity" DESC NULLS LAST';
    let rows = [];
    try { rows = await all(`SELECT id FROM ${table} ${where?'WHERE '+where:''} ORDER BY ${order} LIMIT 60`); } catch(e) { continue; }
    if (!rows.length) continue;
    P.push({ id:p.id, nome:p.name, cat:p.category, set:new Set(rows.map(r=>`${table==='movies'?'movie':'tv'}:${r.id}`)) });
  }
  console.log('preset con risultati:', P.length);
  const jac=(a,b)=>{let i=0;for(const x of a) if(b.has(x)) i++; return i/(a.size+b.size-i);};
  for (const s of shelves) {
    const scored = P.map(p=>({p, j:jac(s.set,p.set), cov:[...s.set].filter(x=>p.set.has(x)).length/s.set.size}))
      .sort((a,b)=>b.j-a.j).slice(0,5);
    console.log('\n=== ' + s.id + ' :: ' + s.nome);
    for (const x of scored) console.log(`   J=${x.j.toFixed(3)} copertura=${(100*x.cov).toFixed(0)}%  ${x.p.id} (${x.p.nome})`);
    // quanto del catalogo servito NON esiste in nessun preset
    const inAny = [...s.set].filter(k => P.some(p=>p.set.has(k))).length;
    console.log(`   titoli coperti da almeno un preset: ${inAny}/${s.set.size} (${(100*inAny/s.set.size).toFixed(0)}%)`);
  }
  // e il contrario: quanti dei titoli di ciascun preset sono "nel grafo" — skip
  process.exit(0);
})().catch(e=>{console.error('ERR',e.message);process.exit(1);});
