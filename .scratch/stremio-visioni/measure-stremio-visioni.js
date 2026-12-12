/**
 * Misura read-only: quante visioni si leggono da Stremio oggi (codice attuale) e
 * quante se ne leggerebbero leggendo `state` (codice nuovo).
 * Nessuna scrittura: solo find/aggregate.
 */
const mongoose = require('mongoose');

const USER = process.env.MISURA_USER || 'REOZrGNRr3';

function ts(v) {
    if (!v) return 0;
    const t = v instanceof Date ? v.getTime() : Date.parse(String(v));
    return Number.isFinite(t) ? t : 0;
}

(async () => {
    await mongoose.connect(process.env.MONGODB_URI, { serverSelectionTimeoutMS: 15000 });
    const db = mongoose.connection.db;
    const item = db.collection('userlibraryitems');
    const hist = db.collection('watchhistories');
    const acc = db.collection('useraccounts');

    const account = await acc.findOne({ _id: USER }).catch(() => null)
        || await acc.findOne({ userId: USER }).catch(() => null);
    const addonUuid = account?.addonUuid || (await acc.findOne({})).addonUuid;

    const out = { user: USER, addonUuid };

    // --- stato archivio libreria ---
    out.libreria = {
        totale: await item.countDocuments({ addonUuid }),
        removed: await item.countDocuments({ addonUuid, removed: true }),
        mappedFalse: await item.countDocuments({ addonUuid, mapped: false }),
        topLevelTimesWatchedPositivi: await item.countDocuments({ addonUuid, timesWatched: { $gt: 0 } }),
        stateTimesWatchedPositivi: await item.countDocuments({ addonUuid, 'state.timesWatched': { $gt: 0 } }),
        stateFlaggedWatched1: await item.countDocuments({ addonUuid, 'state.flaggedWatched': 1 }),
        stateWatchedValorizzato: await item.countDocuments({ addonUuid, 'state.watched': { $nin: [null, '', undefined] } }),
        conTmdbId: await item.countDocuments({ addonUuid, tmdbId: { $exists: true, $ne: null } }),
        prefissi: (await item.aggregate([
            { $match: { addonUuid } },
            {
                $project: {
                    prefisso: {
                        $switch: {
                            branches: [
                                { case: { $regexMatch: { input: '$itemId', regex: '^tt' } }, then: 'tt' },
                                { case: { $regexMatch: { input: '$itemId', regex: '^kitsu:' } }, then: 'kitsu' },
                                { case: { $regexMatch: { input: '$itemId', regex: '^tmdb:' } }, then: 'tmdb' },
                                { case: { $regexMatch: { input: '$itemId', regex: '^[0-9]+$' } }, then: 'numerico' }
                            ],
                            default: 'altro'
                        }
                    }
                }
            },
            { $group: { _id: '$prefisso', n: { $sum: 1 } } },
            { $sort: { n: -1 } }
        ])).toArray()
    };

    // --- cronologia: prima (fonte dichiarata dal codice attuale) ---
    const hCount = await hist.countDocuments({ owner: USER });
    const contexts = await hist.aggregate([
        { $match: { owner: USER } },
        { $group: { _id: '$context', n: { $sum: 1 }, max: { $max: '$lastWatchedAt' } } }
    ]).toArray();
    out.cronologia = { totale: hCount, contesti: contexts.map(c => ({ context: c._id, n: c.n, max: c.max })) };

    // --- PRIMA: semi come li legge il codice attuale ---
    const primaWatchHistoryIds = new Set((await hist.find({ owner: USER }).toArray())
        .map(d => String(d.tmdbId)).filter(Boolean));
    const lettereAttuali = await item.find({
        addonUuid,
        removed: { $ne: true },
        tmdbId: { $exists: true, $ne: null }
    }).project({ tmdbId: 1, type: 1 }).toArray();
    const primaLibreriaIds = new Set(lettereAttuali.map(d => String(d.tmdbId)));
    const primaIds = new Set([...primaWatchHistoryIds, ...primaLibreriaIds]);
    const primaDate = (await hist.find({ owner: USER }).toArray())
        .map(d => ts(d.lastWatchedAt)).filter(t => t > 0);

    out.prima = {
        idsWatchHistory: primaWatchHistoryIds.size,
        idsLibreria: primaLibreriaIds.size,
        semiDistinti: primaIds.size,
        ultimaVisione: primaDate.length ? new Date(Math.max(...primaDate)).toISOString() : null
    };

    // --- DOPO: stato Stremio letto da `state` con fallback top-level ---
    const docs = await item.find({ addonUuid }).toArray();
    const visti = [];
    const nonRisolti = [];
    let nonMappati = 0;
    for (const d of docs) {
        if (d.mapped === false) nonMappati++;
        const st = d.state || {};
        const tw = Number(st.timesWatched ?? d.timesWatched) || 0;
        const fw = Number(st.flaggedWatched ?? d.flaggedWatched) || 0;
        const w = st.watched ?? d.watched;
        const visto = tw > 0 || fw === 1 || (typeof w === 'string' && w.trim().length > 0);
        if (!visto) continue;
        let tmdbId = d.tmdbId ? String(d.tmdbId) : null;
        const raw = String(d.itemId || '');
        if (!tmdbId && /^tmdb:/.test(raw)) tmdbId = raw.slice(5);
        if (!tmdbId && /^\d+$/.test(raw)) tmdbId = raw;
        const data = ts(st.lastWatched || d.lastWatched);
        if (!tmdbId) { nonRisolti.push({ itemId: raw, name: d.name, removed: !!d.removed, data: data ? new Date(data).toISOString() : null, tipo: 'id-non-risolto' }); continue; }
        visti.push({ itemId: raw, name: d.name, tmdbId, removed: !!d.removed, timesWatched: tw, flagged: fw, watched: typeof w === 'string' && w ? 'si' : 'no', data: data ? new Date(data).toISOString() : null });
    }
    const dopoIds = new Set([...primaWatchHistoryIds, ...visti.map(v => v.tmdbId)]);
    const dopoDate = [...primaDate, ...visti.map(v => ts(v.data)).filter(t => t > 0)];
    out.dopo = {
        itemVistiStatoStremio: visti.length,
        itemVistiRimossiMaVisti: visti.filter(v => v.removed).length,
        semiDistinti: dopoIds.size,
        ultimaVisione: dopoDate.length ? new Date(Math.max(...dopoDate)).toISOString() : null,
        nonMappati,
        nonRisolti
    };
    out.newGirl = docs.filter(d => String(d.itemId) === 'tmdb:1420').map(d => ({
        itemId: d.itemId, name: d.name, removed: d.removed, mapped: d.mapped, tmdbId: d.tmdbId, state: d.state
    }));
    out.topVisioni = visti.sort((a, b) => ts(b.data) - ts(a.data)).slice(0, 12);

    console.log(JSON.stringify(out, null, 2));
    await mongoose.disconnect();
    process.exit(0);
})().catch(err => { console.error('ERRORE:', err.message); process.exit(1); });
