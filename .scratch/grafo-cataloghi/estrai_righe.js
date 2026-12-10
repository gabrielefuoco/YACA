// Estrae le righe servite (chiavi dei titoli) per il confronto coi cataloghi curati.
const mongoose = require('/app/node_modules/mongoose');
(async () => {
    await mongoose.connect(process.env.MONGODB_URI, { serverSelectionTimeoutMS: 20000 });
    const { semiDi } = require('/app/src/library');
    const { graphClient } = require('/app/src/clients');
    const { derivaLeve } = require('/app/src/profile/modo');
    const { isAnimeContent } = require('/app/src/anime');
    const out = [];
    for (const modo of ['film', 'serie']) {
        const leve = derivaLeve(modo);
        const mediaType = leve.medium === 'movie' ? 'movie' : 'series';
        const med = mediaType;
        const { seeds, tipi, ultimaVisione, plays } = await semiDi({ userId: 'REOZrGNRr3', context: 'global', mediaType, user: null });
        const now = Date.now(); const semi = [];
        for (const [id] of seeds.entries()) {
            if (leve.anime === 'exclude' && isAnimeContent({ tmdbId: Number(id), tipo: med === 'movie' ? 'movie' : 'tv' })) continue;
            const ts = ultimaVisione && ultimaVisione.get(String(id));
            semi.push({ tmdbId: Number(id), medium: med, tipo: tipi.get(String(id)) || 'watched',
                        plays: Number(plays.get(String(id)) || 1),
                        ...(Number.isFinite(ts) && ts > 0 ? { eta_giorni: Number(Math.max(0, (now - ts) / 86400000).toFixed(2)) } : {}) });
        }
        const filtri = { anime: leve.anime === 'exclude' ? 'exclude' : null, kids: Boolean(leve.kids) };
        const res = await graphClient.scaffali(semi, { medium: med, cap: 60, n: 16, opzioni: { filtri } });
        for (const s of res.scaffali || []) out.push({ nome: s.nome_display, medium: s.medium, titoli: s.titoli.map(t => t.key) });
    }
    require('fs').writeFileSync('/tmp/righe.json', JSON.stringify(out));
    console.log('righe estratte:', out.length);
    process.exit(0);
})().catch(e => { console.error('ERR', e.message); process.exit(1); });
