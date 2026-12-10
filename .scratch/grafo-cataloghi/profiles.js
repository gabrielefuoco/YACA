const fs = require('fs');
for (const line of fs.readFileSync('secrets.env','utf8').split(/\r?\n/)) {
  const m = line.match(/^([A-Z_0-9]+)=(.*)$/); if (m) process.env[m[1]] = m[2];
}
const mongoose = require('mongoose');
(async () => {
  await mongoose.connect(process.env.MONGODB_URI, { serverSelectionTimeoutMS: 15000 });
  const db = mongoose.connection.db;
  const cols = (await db.listCollections().toArray()).map(c => c.name).sort();
  console.log('COLLECTIONS:', cols.join(', '));
  const acc = await db.collection('useraccounts').find({}).limit(50).toArray().catch(()=>[]);
  console.log('\nACCOUNTS:', acc.length);
  for (const a of acc) {
    const profs = (a.profiles||[]).map(p => p.name || p.id || p.context).join(' | ');
    console.log(`- ${a.email||a.handle||a._id} handle=${a.handle||''} uuid=${a.addonUuid||''} profiles=[${profs}]`);
  }
  process.exit(0);
})().catch(e => { console.error('ERR', e.message); process.exit(1); });
