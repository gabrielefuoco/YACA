const fs = require('fs');
for (const line of fs.readFileSync('secrets.env','utf8').split(/\r?\n/)) {
  const m = line.match(/^([A-Z_0-9]+)=(.*)$/); if (m) process.env[m[1]] = m[2];
}
const mongoose = require('mongoose');
(async () => {
  await mongoose.connect(process.env.MONGODB_URI, { serverSelectionTimeoutMS: 15000 });
  const db = mongoose.connection.db;
  const c = await db.collection('addonconfigs').findOne({ uuid: 'ff7084d8-904b-42d9-91f5-ea2b4ae37590' });
  console.log('activeProfileId', c.config.activeProfileId, 'activeModo', c.config.activeModo, 'configVersion', c.config.configVersion);
  const cat = c.config.cataloghi;
  console.log('cataloghi type:', Array.isArray(cat) ? 'array '+cat.length : typeof cat, Object.keys(cat||{}).slice(0,10));
  if (cat && !Array.isArray(cat)) {
    for (const k of Object.keys(cat)) console.log(' ', k, '->', Array.isArray(cat[k]) ? cat[k].length : typeof cat[k], JSON.stringify(cat[k]).slice(0,200));
  }
  // taste profiles
  const tp = await db.collection('tasteprofiles').find({}).toArray();
  for (const t of tp) console.log('TASTE', t.context||t.profileId, Object.keys(t).join(','), JSON.stringify(t).slice(0,200));
  process.exit(0);
})().catch(e => { console.error('ERR', e.message); process.exit(1); });
