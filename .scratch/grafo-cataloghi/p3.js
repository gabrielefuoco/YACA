const fs = require('fs');
for (const line of fs.readFileSync('secrets.env','utf8').split(/\r?\n/)) {
  const m = line.match(/^([A-Z_0-9]+)=(.*)$/); if (m) process.env[m[1]] = m[2];
}
const mongoose = require('mongoose');
(async () => {
  await mongoose.connect(process.env.MONGODB_URI, { serverSelectionTimeoutMS: 15000 });
  const db = mongoose.connection.db;
  for (const c of ['userlibraryitems','addonconfigs','tasteprofiles','profileuistates','recommendationimpressions','userlists']) {
    const n = await db.collection(c).countDocuments();
    console.log(`### ${c}: ${n}`);
  }
  const lib = await db.collection('userlibraryitems').aggregate([
    { $group: { _id: { owner:'$owner', context:'$context', type:'$type', status:'$status' }, n: { $sum: 1 } } }, { $sort: { n:-1 } }
  ]).toArray();
  console.log('LIB:', JSON.stringify(lib.slice(0,30)));
  const cfgs = await db.collection('addonconfigs').find({}).toArray();
  for (const c of cfgs) {
    console.log('\n=== addonconfig', c._id, 'keys:', Object.keys(c).join(','));
    const s = JSON.stringify(c);
    console.log('len', s.length);
    if (c.profiles) console.log('profiles:', c.profiles.map(p=>({id:p.id,name:p.name,context:p.context,cats:(p.selectedCatalogs||[]).length,settings:p.settings})));
    if (c.customCatalogs) console.log('customCatalogs:', (c.customCatalogs||[]).length);
  }
  process.exit(0);
})().catch(e => { console.error('ERR', e.message); process.exit(1); });
