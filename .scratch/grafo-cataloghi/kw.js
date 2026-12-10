const duckdb = require('duckdb');
const db = new duckdb.Database('.cache/tmdb/catalog.duckdb', {access_mode:'READ_ONLY'});
const con = db.connect();
const q = (sql) => new Promise((res, rej) => con.all(sql, (e, r) => e ? rej(e) : res(r)));
(async () => {
  const tabs = await q("SELECT table_name FROM information_schema.tables");
  console.log(tabs);
  process.exit(0);
})().catch(e => { console.error(e.message); process.exit(1); });
