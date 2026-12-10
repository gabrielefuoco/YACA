const duckdb = require('duckdb');
const db = new duckdb.Database('.cache/tmdb/catalog.duckdb', {access_mode:'READ_ONLY'});
const con = db.connect();
const q = (sql) => new Promise((res, rej) => con.all(sql, (e, r) => e ? rej(e) : res(r)));
(async () => {
  const cols = await q("SELECT column_name, data_type FROM information_schema.columns WHERE table_name='tv'");
  console.log('TV COLS:', cols.map(c=>c.column_name).join(','));
  const ids = [272418, 246, 213306, 31724, 158373, 94997, 295778, 94664, 60846, 280049, 196950, 42671, 157239, 12255, 260203, 94997];
  const rows = await q(`SELECT id, name, keywords, genres FROM tv WHERE id IN (${ids.join(',')})`);
  for (const r of rows) console.log(r.id, '|', r.name, '|', (r.keywords||'').slice(0,260), '| G:', (r.genres||'').slice(0,120));
  // members of the Robin Hood shelf
  const mem = [47703, 106734, 157239, 12255, 260203];
  const r2 = await q(`SELECT id,name,keywords FROM tv WHERE id IN (${[47703,106734,157239,12255,260203,1399,71446,2734,76479].join(',')})`);
  console.log('\nSHELF MEMBERS:');
  for (const r of r2) console.log(r.id, '|', r.name, '|', (r.keywords||'').slice(0,300));
  process.exit(0);
})().catch(e => { console.error(e.message); process.exit(1); });
