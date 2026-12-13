/**
 * Misura read-only, parte 2: dettaglio cronologia, risolvibilità degli id non-TMDB,
 * e confronto prima/dopo includendo ANCHE i segnali di watchlist.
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
    const account = await acc.findOne({ _id: USER }).catch(() => null) || await acc.findOne({ userId: USER });
    const addonUuid = account?.addonUuid;

    const out = {};

    // 1. I 22 documenti di cronologia: che date portano davvero
    const hdocs = await hist.find({ owner: USER }).toArray();
    out.cronologia = hdocs
        .map(d => ({
            tmdbId: d.tmdbId,
            type: d.type,
            source: d.source,
            lastWatchedAt: d.lastWatchedAt ? new Date(d.lastWatchedAt).toISOString() : null,
            createdAt: d.createdAt ? new Date(d.createdAt).toISOString() : null,
            episodesWatched: d.episodesWatched ?? null,
            signals: (d.signals || []).map(s => ({ type: s.type, at: s.at ? new Date(s.at).toISOString() : null, daysAgo: s.daysAgo ?? null }))
        }))
        .sort((a, b) => ts(b.lastWatchedAt) - ts(a.lastWatchedAt));

    // 2. Data di visione che il codice ATTUALE riesce a usare (segnale di visione con data)
    let ultimaPrima = 0;
    for (const d of hdocs) {
        for (const s of (d.signals || [])) {
            if (!['watched', 'liked', 'loved'].includes(s.type)) continue;
            const t = ts(s.at);
            if (t > ultimaPrima) ultimaPrima = t;
        }
    }
    out.ultimaVisioneLetaAttuale = ultimaPrima ? new Date(ultimaPrima).toISOString() : null;

    // 3. Item visti per stato Stremio: quanti hanno un tmdbId diretto, quanti un tt, quanti kitsu
    const docs = await item.find({ addonUuid }).toArray();
    const visti = [];
    for (const d of docs) {
        const st = d.state || {};
        const tw = Number(st.timesWatched ?? d.timesWatched) || 0;
        const fw = Number(st.flaggedWatched ?? d.flaggedWatched) || 0;
        const w = st.watched ?? d.watched;
        const visto = tw > 0 || fw === 1 || (typeof w === 'string' && w.trim().length > 0);
        if (!visto) continue;
        visti.push({
            itemId: String(d.itemId || ''),
            name: d.name,
            removed: !!d.removed,
            mapped: d.mapped,
            tmdbId: d.tmdbId ?? null,
            timesWatched: tw,
            flaggedWatched: fw,
            watched: typeof w === 'string' && w ? w.slice(0, 12) : null,
            lastWatched: st.lastWatched || d.lastWatched ? new Date(st.lastWatched || d.lastWatched).toISOString() : null
        });
    }
    const perPrefisso = {};
    for (const v of visti) {
        const p = v.tmdbId ? 'tmdbId' : /^tt/.test(v.itemId) ? 'tt' : /^kitsu:/.test(v.itemId) ? 'kitsu' : /^tmdb:/.test(v.itemId) ? 'tmdb:' : /^\d+$/.test(v.itemId) ? 'numerico' : 'altro';
        perPrefisso[p] = (perPrefisso[p] || 0) + 1;
    }

    // 4. Gli id tt/kitsu dei visti sono risolvibili con la mappatura già in archivio?
    const imdbIds = visti.map(v => v.itemId).filter(id => /^tt\d+$/.test(id));
    const imdbMap = imdbIds.length
        ? await db.collection('imdbtotmdbmappings').find({ imdbId: { $in: imdbIds } }).toArray()
        : [];
    const risoltiImdb = new Map(imdbMap.filter(m => m.tmdbId && m.tmdbId !== 'NOT_FOUND').map(m => [m.imdbId, m.tmdbId]));

    out.visti = {
        totale: visti.length,
        rimossiMaVisti: visti.filter(v => v.removed).length,
        perPrefisso,
        imdbCercati: imdbIds.length,
        imdbRisolvibiliDaMappatura: risoltiImdb.size,
        kitsuVisti: visti.filter(v => /^kitsu:/.test(v.itemId)).map(v => v.itemId),
        profiliInterni: visti.filter(v => /^yaca-profile-/.test(v.itemId)).map(v => v.itemId)
    };

    // 5. Confronto semi distinti prima/dopo (dopo = cronologia + watchlist + stato Stremio)
    const whIds = new Set(hdocs.map(d => String(d.tmdbId)).filter(Boolean));
    const libVisibili = docs.filter(d => d.removed !== true && d.tmdbId != null).map(d => String(d.tmdbId));
    const prima = new Set([...whIds, ...libVisibili]);

    const dopo = new Set(prima);
    const esclusi = [];
    for (const v of visti) {
        let id = v.tmdbId != null ? String(v.tmdbId) : null;
        if (!id && /^tmdb:/.test(v.itemId)) id = v.itemId.slice(5);
        if (!id && /^\d+$/.test(v.itemId)) id = v.itemId;
        if (!id && risoltiImdb.has(v.itemId)) id = String(risoltiImdb.get(v.itemId)).replace('tmdb:', '');
        if (!id) { esclusi.push({ itemId: v.itemId, name: v.name, motivo: /^kitsu:/.test(v.itemId) ? 'kitsu-senza-mappa' : /^yaca-profile-/.test(v.itemId) ? 'profilo-interno' : 'imdb-non-mappato' }); continue; }
        dopo.add(id);
    }
    const dateDopo = visti.map(v => ts(v.lastWatched)).filter(t => t > 0);

    out.confronto = {
        prima_idsRisolti: prima.size,
        dopo_idsRisolti: dopo.size,
        delta: [...dopo].filter(id => !prima.has(id)).length,
        ultimaVisionePrima: out.ultimaVisioneLetaAttuale,
        ultimaVisioneDopo: dateDopo.length ? new Date(Math.max(...dateDopo)).toISOString() : null,
        esclusiDichiarati: esclusi
    };

    out.newGirl = docs.filter(d => String(d.itemId) === 'tmdb:1420').map(d => ({
        itemId: d.itemId, name: d.name, removed: d.removed, mapped: d.mapped, tmdbId: d.tmdbId, state: d.state
    }));

    console.log(JSON.stringify(out, null, 2));
    await mongoose.disconnect();
    process.exit(0);
})().catch(err => { console.error('ERRORE:', err.message); process.exit(1); });
