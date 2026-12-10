const duckdb = require('duckdb');
const { getPresets } = require('../../src/catalog/presets');
const db = new duckdb.Database('.cache/tmdb/catalog.duckdb', {access_mode:'READ_ONLY'});
const con = db.connect();
const all = (sql) => new Promise((res, rej) => con.all(sql, (e, r) => e ? rej(e) : res(r)));
(async () => {
  const presets = getPresets();
  let shown = 0, ok = 0;
  for (const p of presets) {
    const where = (p.filters?.where || []).join(' AND ');
    const table = p.type === 'movie' ? 'movies' : 'tv';
    const order = p.sort?.orderBy || '"popularity" DESC NULLS LAST';
    const sql = `SELECT id, vote_count FROM ${table} ${where ? 'WHERE ' + where : ''} ORDER BY ${order} LIMIT 20`;
    try { const r = await all(sql); ok++; } catch (e) { if (shown++ < 8) console.log('FAIL', p.id, '|', e.message.slice(0,150), '\n  ORDER:', order, '\n  WHERE:', where.slice(0,160), '\n'); }
  }
  console.log('ok', ok, 'fail', presets.length - ok);
  process.exit(0);
})();
