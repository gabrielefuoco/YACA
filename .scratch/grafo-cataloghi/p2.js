const fs = require('fs');
for (const line of fs.readFileSync('secrets.env','utf8').split(/\r?\n/)) {
  const m = line.match(/^([A-Z_0-9]+)=(.*)$/); if (m) process.env[m[1]] = m[2];
}
const mongoose = require('mongoose');
(async () => {
  await mongoose.connect(process.env.MONGODB_URI, { serverSelectionTimeoutMS: 15000 });
  const db = mongoose.connection.db;
  const acc = await db.collection('useraccounts').find({}).toArray();
  for (const a of acc) console.log(JSON.stringify({ id:a._id, email:a.email, uuid:a.addonUuid, keys:Object.keys(a), profiles:a.profiles }, null, 1).slice(0,3000), '\n----');
  // watch history by owner+context
  const agg = await db.collection('watchhistories').aggregate([
    { $group: { _id: { owner: '$owner', context: '$context', type: '$type' }, n: { $sum: 1 }, last: { $max: '$lastWatchedAt' } } },
    { $sort: { n: -1 } }
  ]).toArray();
  console.log('HISTORY GROUPS:');
  for (const g of agg) console.log(`owner=${g._id.owner} ctx=${g._id.context} ${g._id.type} n=${g.n} last=${g.last?.toISOString?.().slice(0,10)}`);
  process.exit(0);
})().catch(e => { console.error('ERR', e.message); process.exit(1); });
