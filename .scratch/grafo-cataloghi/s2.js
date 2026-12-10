const mongoose = require('/app/node_modules/mongoose');
(async () => {
  await mongoose.connect(process.env.MONGODB_URI, { serverSelectionTimeoutMS: 20000 });
  const { semiDi } = require('/app/src/library');
  const { graphClient } = require('/app/src/clients');
  for (const [mediaType, med] of [['series','series'],['movie','movie']]) {
    const { seeds, tipi, ultimaVisione, plays } = await semiDi({ userId: 'REOZrGNRr3', context: 'global', mediaType, user: null });
    const now = Date.now();
    const semi = [...seeds.entries()].map(([id]) => {
      const ts = ultimaVisione?.get(String(id));
      return { tmdbId: Number(id), medium: med, tipo: tipi.get(String(id)) || 'watched', plays: Number(plays.get(String(id)) || 1),
        ...(Number.isFinite(ts) && ts>0 ? { eta_giorni: Number(Math.max(0,(now-ts)/86400000).toFixed(2)) } : {}) };
    });
    console.log('SEEDS\t' + mediaType + '\t' + semi.length + '\t' + semi.map(s=>s.tmdbId+':'+s.tipo+':'+s.plays).join(' '));
    const res = await graphClient.scaffali(semi, { medium: med, cap: 60, n: 16 });
    for (const s of (res.scaffali||[])) {
      console.log('SHELF\t' + s.catalog_id + '\t' + s.nome_display + '\t' + (s.titoli||[]).map(t=>t.key).join(','));
    }
  }
  process.exit(0);
})().catch(e => { console.error('FATAL', e.message); process.exit(1); });
