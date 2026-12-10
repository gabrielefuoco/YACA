const fs = require('fs');
for (const line of fs.readFileSync('secrets.env','utf8').split(/\r?\n/)) {
  const m = line.match(/^([A-Z_0-9]+)=(.*)$/); if (m) process.env[m[1]] = m[2];
}
const mongoose = require('mongoose');
(async () => {
  await mongoose.connect(process.env.MONGODB_URI, { serverSelectionTimeoutMS: 15000 });
  const db = mongoose.connection.db;
  const cfgs = await db.collection('addonconfigs').find({}).toArray();
  for (const c of cfgs) {
    console.log('\n=== addonconfig uuid', c.uuid);
    for (const p of (c.profiles||[])) {
      console.log(`  ${p.id} | ${p.name} | selCats=${(p.selectedCatalogs||[]).length} | typeSelectors=${JSON.stringify(p.settings?.typeSelectors)} | kids=${p.settings?.kidsMode} ita=${p.settings?.onlyIta} | DNA=${JSON.stringify(p.settings?.manualDNA||[])} sug=${(p.settings?.suggestedDNA||[]).length}`);
    }
    if (c.config) console.log('  config keys:', Object.keys(c.config).join(','), '| selectedCatalogs:', (c.config.selectedCatalogs||[]).length);
    if (c.customCatalogs) console.log('  customCatalogs:', c.customCatalogs.length, JSON.stringify(c.customCatalogs.slice(0,3)).slice(0,300));
  }
  // library items sample
  const items = await db.collection('userlibraryitems').find({}).limit(5).toArray();
  console.log('\nLIB SAMPLE:', JSON.stringify(items, null, 1).slice(0,1500));
  // history sample
  const h = await db.collection('watchhistories').find({}).sort({lastWatchedAt:-1}).limit(40).toArray();
  console.log('\nHISTORY (last 40):');
  for (const x of h) console.log(`  ${x.type}:${x.tmdbId} eps=${x.episodesWatched} last=${x.lastWatchedAt?.toISOString?.().slice(0,10)} sig=${(x.signals||[]).map(s=>s.type).join('/')} src=${x.source}`);
  process.exit(0);
})().catch(e => { console.error('ERR', e.message); process.exit(1); });
