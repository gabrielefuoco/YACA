const duckdb = require('duckdb');
const { getPresets } = require('../../src/catalog/presets');
const db = new duckdb.Database('.cache/tmdb/catalog.duckdb', {access_mode:'READ_ONLY'});
const con = db.connect();
const all = (sql) => new Promise((res, rej) => con.all(sql, (e, r) => e ? rej(e) : res(r)));
(async () => {
  const presets = getPresets();
  let shown = 0;
  for (const p of presets) {
    const where = (p.filters?.where || []).join(' AND ');
    const table = p.type === 'movie' ? 'movies' : 'tv';
    const sql = `SELECT id FROM ${table} ${where ? 'WHERE ' + where : ''} LIMIT 5`;
    try { await all(sql); } catch (e) { if (shown++ < 6) console.log(p.id, '|', e.message.slice(0,180), '\n   WHERE:', where.slice(0,200), '\n'); }
  }
  process.exit(0);
})();
