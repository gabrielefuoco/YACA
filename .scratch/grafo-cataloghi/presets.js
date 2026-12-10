const { getPresets } = require('../../src/catalog/presets');
const p = getPresets();
console.log('presets:', p.length);
const byType = {}, bySort = {}, byCat = {};
for (const x of p) {
  byType[x.type] = (byType[x.type]||0)+1;
  const s = x.presentation_strategy || (x.sort_by||'') || 'n/d';
  bySort[s] = (bySort[s]||0)+1;
  byCat[x.category] = (byCat[x.category]||0)+1;
}
console.log('byType', byType);
console.log('bySort', bySort);
console.log('byCat', byCat);
const q = p[0];
console.log('esempio:', JSON.stringify(q).slice(0,600));
console.log('chiavi usate nei filtri:', [...new Set(p.flatMap(x => (x.queries||[]).flatMap(y=>Object.keys(y))))].join(','));
process.exit(0);
