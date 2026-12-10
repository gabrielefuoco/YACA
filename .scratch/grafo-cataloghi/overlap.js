const duckdb = require('duckdb');
const { getPresets } = require('../../src/catalog/presets');
const db = new duckdb.Database('.cache/tmdb/catalog.duckdb', {access_mode:'READ_ONLY'});
const con = db.connect();
const all = (sql) => new Promise((res, rej) => con.all(sql, (e, r) => e ? rej(e) : res(r)));
(async () => {
  const presets = getPresets();
  const freq = new Map(); const perPreset = []; let skipped = 0;
  for (const p of presets) {
    const where = (p.filters?.where || []).join(' AND ');
    const table = p.type === 'movie' ? 'movies' : 'tv';
    const order = p.sort?.orderBy || '"popularity" DESC NULLS LAST';
    const sql = `SELECT id, vote_count FROM ${table} ${where ? 'WHERE ' + where : ''} ORDER BY ${order} LIMIT 20`;
    let rows;
    try { rows = await all(sql); } catch (e) { skipped++; continue; }
    if (!rows.length) continue;
    const vc = rows.map(r => Number(r.vote_count) || 0).sort((a,b)=>a-b);
    perPreset.push({ id: p.id, cat: p.category, n: rows.length, med: vc[Math.floor(vc.length/2)], max: vc[vc.length-1] });
    for (const r of rows) { const k = table + ':' + r.id; freq.set(k, (freq.get(k)||0)+1); }
  }
  const tot = perPreset.length;
  console.log('preset valutati:', tot, 'falliti:', skipped);
  console.log('titoli distinti nell\'unione dei top-20:', freq.size, '→ slot totali:', tot*20, '(riempimento unico', (100*freq.size/(tot*20)).toFixed(1)+'%)');
  const sorted = [...freq.entries()].sort((a,b)=>b[1]-a[1]);
  console.log('\ntitoli che compaiono in PIU\' cataloghi (top 25):');
  for (const [k,v] of sorted.slice(0,25)) console.log('  ', k, 'in', v, 'cataloghi');
  const dist = {}; for (const [,v] of sorted) dist[v]=(dist[v]||0)+1;
  console.log('\ndistribuzione: quanti titoli compaiono in N cataloghi');
  console.log(Object.entries(dist).sort((a,b)=>Number(a[0])-Number(b[0])).slice(0,12).map(([k,v])=>`${k}x:${v}`).join('  '));
  const meds = perPreset.map(x=>x.med).sort((a,b)=>a-b);
  console.log('\nvote_count mediano del top-20 per catalogo: p10=%d p50=%d p90=%d (canone 60)', meds[Math.floor(meds.length*0.1)], meds[Math.floor(meds.length*0.5)], meds[Math.floor(meds.length*0.9)]);
  const byCat = {};
  for (const x of perPreset) { (byCat[x.cat] ||= []).push(x.med); }
  console.log('\nmediana vote_count del top-20 per categoria:');
  for (const [c, arr] of Object.entries(byCat).sort((a,b)=>b[1].length-a[1].length)) {
    arr.sort((a,b)=>a-b); console.log('  ', c, '| n=' + arr.length, '| mediana=' + arr[Math.floor(arr.length/2)]);
  }
  process.exit(0);
})().catch(e => { console.error('ERR', e.message); process.exit(1); });
