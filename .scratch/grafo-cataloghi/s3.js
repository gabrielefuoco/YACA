const mongoose = require('/app/node_modules/mongoose');
const { derivaLeve } = require('/app/src/profile/modo');
(async () => {
  await mongoose.connect(process.env.MONGODB_URI, { serverSelectionTimeoutMS: 20000 });
  const { semiDi } = require('/app/src/library');
  const { graphClient } = require('/app/src/clients');
  for (const modo of ['generale','film','serie','anime','bambini']) {
    const leve = derivaLeve(modo);
    const mediaType = leve.medium === 'movie' ? 'movie' : 'series';
    const med = leve.medium === 'movie' ? 'movie' : 'series';
    const { seeds, tipi, ultimaVisione, plays } = await semiDi({ userId: 'REOZrGNRr3', context: 'global', mediaType, user: null });
    const now = Date.now();
    const semi = [...seeds.entries()].map(([id]) => {
      const ts = ultimaVisione?.get(String(id));
      return { tmdbId: Number(id), medium: med, tipo: tipi.get(String(id)) || 'watched', plays: Number(plays.get(String(id)) || 1),
        ...(Number.isFinite(ts) && ts>0 ? { eta_giorni: Number(Math.max(0,(now-ts)/86400000).toFixed(2)) } : {}) };
    });
    const opzioni = { filtri: { anime: leve.anime === 'neutral' ? null : leve.anime, kids: leve.kids }, ...(leve.kids?{kids:true}:{}) };
    let res=null, err=null;
    try { res = await graphClient.scaffali(semi, { medium: med, opzioni, cap: 60, n: 16 }); } catch(e){ err=e.message; }
    console.log('MODO\t'+modo+'\tleve='+JSON.stringify(leve)+'\tsemi='+semi.length+'\terr='+err);
    for (const s of (res?.scaffali||[])) {
      console.log('  SHELF\t' + s.catalog_id + '\t' + s.nome_display + '\t' + s.nome_fonte + '\t' + (s.titoli||[]).length + '\t' + (s.titoli||[]).slice(0,10).map(t=>t.key).join(','));
    }
    if (res) console.log('  STATS\t' + JSON.stringify(res.statistiche));
  }
  process.exit(0);
})().catch(e => { console.error('FATAL', e.message); process.exit(1); });
