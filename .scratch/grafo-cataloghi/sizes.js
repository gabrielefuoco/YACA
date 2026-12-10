const duckdb = require('duckdb');
const { getPresets } = require('../../src/catalog/presets');
const db = new duckdb.Database('.cache/tmdb/catalog.duckdb', {access_mode:'READ_ONLY'});
const con = db.connect();
const all = (sql) => new Promise((res, rej) => con.all(sql, (e, r) => e ? rej(e) : res(r)));
(async () => {
  const presets = getPresets();
  const sizes = [];
  for (const p of presets) {
    const where = (p.filters?.where || []).join(' AND ');
    const table = p.type === 'movie' ? 'movies' : 'tv';
    let r;
    try { r = await all(`SELECT count(*) AS n FROM ${table} ${where?'WHERE '+where:''}`); } catch(e) { continue; }
    sizes.push({ id: p.id, type: p.type, n: Number(r[0].n) });
  }
  sizes.sort((a,b)=>a.n-b.n);
  const buckets = [[0,0],[1,19],[20,59],[60,199],[200,999],[1000,1e9]];
  console.log('cataloghi:', sizes.length);
  for (const [a,b] of buckets) {
    const c = sizes.filter(s=>s.n>=a && s.n<=b).length;
    console.log(`  ${a}-${b}: ${c} (${(100*c/sizes.length).toFixed(0)}%)`);
  }
  console.log('  mediana:', sizes[Math.floor(sizes.length/2)].n);
  console.log('  <20 titoli (non riordinabili):', sizes.filter(s=>s.n<20).length);
  console.log('  <60:', sizes.filter(s=>s.n<60).length);
  console.log('  esempi vuoti/piccoli:', sizes.slice(0,10).map(s=>s.id+'='+s.n).join(' '));
  const byType = {};
  for (const s of sizes) { byType[s.type] = byType[s.type]||[]; byType[s.type].push(s.n); }
  for (const [t,arr] of Object.entries(byType)) { arr.sort((a,b)=>a-b); console.log('  ', t, 'n=' + arr.length, 'mediana=' + arr[Math.floor(arr.length/2)]); }
  process.exit(0);
})().catch(e=>{console.error('ERR',e.message);process.exit(1);});
