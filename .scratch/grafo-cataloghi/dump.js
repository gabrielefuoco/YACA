const mongoose = require('/app/node_modules/mongoose');
const { derivaLeve } = require('/app/src/profile/modo');
const { isAnimeContent } = require('/app/src/anime');
(async () => {
  await mongoose.connect(process.env.MONGODB_URI, { serverSelectionTimeoutMS: 20000 });
  const { semiDi } = require('/app/src/library');
  const out = {};
  for (const modo of ['generale', 'film', 'serie', 'anime', 'bambini']) {
    const leve = derivaLeve(modo);
    const mediaType = leve.medium === 'movie' ? 'movie' : 'series';
    const med = leve.medium === 'movie' ? 'movie' : 'series';
    const tipoSeed = med === 'movie' ? 'movie' : 'tv';
    const { seeds, tipi, ultimaVisione, plays } = await semiDi({ userId: 'REOZrGNRr3', context: 'global', mediaType, user: null });
    const now = Date.now();
    const semi = [];
    for (const [id] of seeds.entries()) {
      const isAnime = isAnimeContent({ tmdbId: Number(id), tipo: tipoSeed });
      if (leve.anime === 'exclude' && isAnime) continue;   // convertiSemiPerGrafo: policy exclude
      const ts = ultimaVisione && ultimaVisione.get(String(id));
      const p = Number(plays.get(String(id)) || 1);
      semi.push({
        tmdbId: Number(id), medium: med,
        tipo: tipi.get(String(id)) || 'watched',
        plays: Number.isFinite(p) && p >= 0 ? p : 1,
        ...(Number.isFinite(ts) && ts > 0 ? { eta_giorni: Number(Math.max(0, (now - ts) / 86400000).toFixed(2)) } : {}),
      });
    }
    const filtri = { anime: (leve.anime === 'only' || leve.anime === 'exclude') ? leve.anime : null, kids: Boolean(leve.kids) };
    out[modo] = {
      semi, medium: med, cap: 60, n: 16,
      opzioni: { ...(filtri.anime || filtri.kids ? { filtri } : {}), ...(filtri.kids ? { kids: true } : {}) },
    };
  }
  console.log('###JSON###' + JSON.stringify(out));
  process.exit(0);
})().catch(e => { console.error('FATAL', e.message); process.exit(1); });
