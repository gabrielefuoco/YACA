const TasteProfile = require('../models/TasteProfile');
const {
    trovaCronologiaPerIds,
    scriviBatchCronologia,
    chiaveCronologia,
    PRECEDENZA_SEGNALE
} = require('../library');
const { leggiStatoStremio, eVisioneCompletata } = require('../library/stremioState');
const AddonConfig = require('../models/AddonConfig');
const { accountDi } = require('../configurazione');

/**
 * La data di visione di un documento, se è una data vera.
 *
 * `lastWatchedAt` uguale a `createdAt` (entro un minuto) è il momento in cui il documento
 * è stato inserito, non un momento in cui qualcuno ha guardato: vale come «non nota».
 *
 * @param {object} doc documento di cronologia
 * @returns {Date|null}
 */
function dataVisioneAffidabile(doc) {
    const visione = doc?.lastWatchedAt ? new Date(doc.lastWatchedAt) : null;
    if (!visione || Number.isNaN(visione.getTime())) return null;
    const inserimento = doc?.createdAt ? new Date(doc.createdAt) : null;
    if (inserimento && Math.abs(visione.getTime() - inserimento.getTime()) <= 60000) return null;
    return visione;
}

// La scala di precedenza dei segnali è una sola e vive nella libreria, che possiede i
// fatti (`src/library/signals.js`): qui si importa (`PRECEDENZA_SEGNALE`), non si riscrive.

/**
 * Ricava il tipo di segnale da un elemento della libreria Stremio rispettando
 * `state.rating`, `state.timesWatched` e `state.flaggedWatched`.
 * Precedenza: loved > liked > watched > library.
 *
 * @param {object} item elemento della libreria Stremio
 * @returns {'loved'|'liked'|'watched'|'library'|'negative'}
 */
function segnaleDaItemLibreriaStremio(item) {
    const state = item && typeof item.state === 'object' && item.state !== null ? item.state : {};
    const rawRating = state.rating ?? item?.rating;

    let ratingSignal = null;
    if (typeof rawRating === 'string') {
        const normalized = rawRating.trim().toLowerCase();
        if (normalized === 'loved' || normalized === 'liked' || normalized === 'watched' || normalized === 'negative') {
            ratingSignal = normalized;
        } else if (normalized === 'disliked') {
            ratingSignal = 'negative';
        } else if (normalized !== '' && Number.isFinite(Number(normalized))) {
            const n = Number(normalized);
            if (n >= 9) ratingSignal = 'loved';
            else if (n >= 7) ratingSignal = 'liked';
            else if (n >= 5) ratingSignal = 'watched';
            else if (n > 0) ratingSignal = 'negative';
        }
    } else if (typeof rawRating === 'number' && Number.isFinite(rawRating)) {
        if (rawRating >= 9) ratingSignal = 'loved';
        else if (rawRating >= 7) ratingSignal = 'liked';
        else if (rawRating >= 5) ratingSignal = 'watched';
        else if (rawRating > 0) ratingSignal = 'negative';
    }

    const isWatched = eVisioneCompletata(item);

    if (ratingSignal === 'loved' || ratingSignal === 'liked') {
        return ratingSignal;
    }
    if (isWatched || ratingSignal === 'watched') {
        return 'watched';
    }
    if (ratingSignal === 'negative') {
        return 'negative';
    }
    return 'library';
}

/**
 * Unisce un segnale Stremio nell'array `signals` rispettando la precedenza
 * `loved > liked > watched > library`: un segnale più debole della stessa sorgente
 * non sovrascrive mai uno più forte, mentre uno più forte promuove quello più debole.
 *
 * @param {Array<object>} existingSignals
 * @param {{ signalType: string, source: string, at: Date|null }} item
 * @returns {Array<object>}
 */
function mergeSignalWithPrecedence(existingSignals, item) {
    const signals = Array.isArray(existingSignals) ? existingSignals.map(s => ({ ...s })) : [];
    const incomingRank = PRECEDENZA_SEGNALE[item.signalType] ?? 0;

    let maxSameSourceRank = -1;
    let strongestSameSourceIdx = -1;
    let existingDate = null;
    for (let i = 0; i < signals.length; i++) {
        const s = signals[i];
        if (s && s.source === item.source) {
            const rank = PRECEDENZA_SEGNALE[s.type] ?? 0;
            if (rank > maxSameSourceRank) {
                maxSameSourceRank = rank;
                strongestSameSourceIdx = i;
            }
            if (s.at && (!existingDate || new Date(s.at).getTime() > new Date(existingDate).getTime())) {
                existingDate = s.at;
            }
        }
    }

    if (maxSameSourceRank > incomingRank) {
        if (item.at && strongestSameSourceIdx >= 0 && !signals[strongestSameSourceIdx].at) {
            signals[strongestSameSourceIdx].at = item.at;
        }
        return signals;
    }

    const exactIdx = signals.findIndex(s => s && s.type === item.signalType && s.source === item.source);
    if (exactIdx >= 0) {
        if (item.at) signals[exactIdx].at = item.at;
        return signals;
    }

    const merged = signals.filter(
        s => !(s && s.source === item.source && (PRECEDENZA_SEGNALE[s.type] ?? 0) < incomingRank)
    );
    const effectiveAt = item.at || existingDate || null;
    merged.push({
        type: item.signalType,
        source: item.source,
        ...(effectiveAt ? { at: effectiveAt } : {})
    });
    return merged;
}

class ProfileBuilder {
    /**
     * Resolves the addon UUID for a given owner (userId).
     * @param {String} owner - userId of the user
     * @returns {Promise<String|null>} The addon UUID, or null if not found
     */
    static async _resolveAddonUuid(owner) {
        try {
            const account = await accountDi(owner);
            return account?.addonUuid || null;
        } catch (err) {
            console.warn('[ProfileBuilder] Failed to resolve addonUuid:', err.message);
            return null;
        }
    }

    /**
     * Updates syncStatus in BOTH TasteProfile and AddonConfig concurrently.
     * @param {String} owner - userId of the user
     * @param {String} context - profileId/context of the profile
     * @param {Object} statusUpdate - Fields to set in syncStatus
     */
    static async _updateSyncStatus(owner, context, statusUpdate) {
        try {
            const isSyncing = statusUpdate.isSyncing !== undefined ? statusUpdate.isSyncing : statusUpdate['syncStatus.isSyncing'];
            const total = statusUpdate.total !== undefined ? statusUpdate.total : statusUpdate['syncStatus.total'];
            const current = statusUpdate.current !== undefined ? statusUpdate.current : statusUpdate['syncStatus.current'];
            const lastSync = statusUpdate.lastSync !== undefined ? statusUpdate.lastSync : statusUpdate['syncStatus.lastSync'];

            const cleanStatus = {};
            if (isSyncing !== undefined) cleanStatus.isSyncing = isSyncing;
            if (total !== undefined) cleanStatus.total = total;
            if (current !== undefined) cleanStatus.current = current;
            if (lastSync !== undefined) cleanStatus.lastSync = lastSync;

            // 1. Update TasteProfile syncStatus
            await TasteProfile.updateOne(
                { owner, context },
                { $set: { syncStatus: cleanStatus } },
                { upsert: true }
            );

            // 2. Update AddonConfig syncStatus
            const uuid = await ProfileBuilder._resolveAddonUuid(owner);
            if (uuid) {
                const addonUpdate = {};
                if (isSyncing !== undefined) addonUpdate['syncStatus.isSyncing'] = isSyncing;
                if (total !== undefined) addonUpdate['syncStatus.total'] = total;
                if (current !== undefined) addonUpdate['syncStatus.current'] = current;
                if (lastSync !== undefined) addonUpdate['syncStatus.lastSync'] = lastSync;

                await AddonConfig.updateOne({ uuid }, { $set: addonUpdate });
            }
        } catch (err) {
            console.warn('[ProfileBuilder] Failed to update sync status:', err.message);
        }
    }

    /**
     * Entry point per la sincronizzazione Trakt (ottimizzato Bulk + fasce + dedup Stremio-first + fan-out).
     */
    static async syncUserHistory(owner, context, traktHistory) {
        if (!owner || !traktHistory?.length) return;

        // Trakt resta sul profilo che l'ha chiesto: non è un consumatore dell'API e non
        // fa fan-out (ticket 01 §5).
        const { contestoCronologia } = require('../library/reader');
        const contestoUnico = contestoCronologia(context);
        const targetContexts = [contestoUnico];

        for (const ctx of targetContexts) {
            await ProfileBuilder._updateSyncStatus(owner, ctx, {
                isSyncing: true,
                total: traktHistory.length,
                current: 0
            });
        }

        try {
            const parsedEntries = [];
            for (let i = 0; i < traktHistory.length; i++) {
                const entry = traktHistory[i];
                const tmdbId = entry.movie?.ids?.tmdb || entry.show?.ids?.tmdb;
                const type = entry.movie ? 'movie' : 'tv';
                if (!tmdbId) continue;

                let signalType = 'watched';
                let isRating = false;
                let ratingVal = null;

                if (typeof entry.rating === 'number') {
                    isRating = true;
                    ratingVal = entry.rating;
                    if (entry.rating >= 9) signalType = 'loved';
                    else if (entry.rating >= 7) signalType = 'liked';
                    else if (entry.rating >= 5) signalType = 'watched';
                    else signalType = 'negative';
                }

                // Trakt consegna UNA voce per episodio: quante voci distinte per un titolo è
                // il numero di episodi visti. L'episodio si identifica con stagione+numero;
                // se manca (film, o voci vecchie) si usa l'istante di visione.
                const episodio = entry.episode
                    ? `${entry.episode.season ?? '?'}-${entry.episode.number ?? '?'}`
                    : `at:${entry.watched_at || entry.rated_at || ''}`;

                parsedEntries.push({
                    tmdbId: Number(tmdbId),
                    type,
                    signalType,
                    isRating,
                    ratingVal,
                    episodio,
                    // Trakt dichiara sempre la data. Se non lo facesse, la voce resta senza:
                    // un `new Date()` qui è il modo in cui è nato il «visto oggi».
                    at: entry.watched_at || entry.rated_at || null
                });
            }

            const tmdbIds = [...new Set(parsedEntries.map(e => e.tmdbId))];

            // Episodi distinti per (type, tmdbId): si CALCOLA, non si somma a ogni sincronizzazione.
            // Con `$inc 1` per voce, ogni sync ri-aggiungeva tutta la storia: da lì i valori
            // come 401796 «visioni» di una serie.
            const episodiPerTitolo = new Map();
            for (const e of parsedEntries) {
                const chiave = chiaveCronologia(e.type, e.tmdbId);
                if (!episodiPerTitolo.has(chiave)) episodiPerTitolo.set(chiave, new Set());
                episodiPerTitolo.get(chiave).add(e.episodio);
            }
            const conteggioEpisodi = new Map(
                [...episodiPerTitolo.entries()].map(([chiave, set]) => [chiave, Math.max(1, set.size)])
            );

            for (const ctx of targetContexts) {
                const existingDocs = await trovaCronologiaPerIds({ owner, context: ctx, tmdbIds });
                const existingMap = new Map(existingDocs.map(d => [chiaveCronologia(d.type, d.tmdbId), d]));

                const bulkOps = [];
                for (const item of parsedEntries) {
                    const chiave = chiaveCronologia(item.type, item.tmdbId);
                    const existing = existingMap.get(chiave);
                    const existingSignals = existing?.signals || [];
                    const hasStremioSignal = existingSignals.some(s => s.source === 'stremio' || s.source?.startsWith('stremio'));

                    // Dedup Stremio-first: se l'item ha già un segnale Stremio, non contare il rating Trakt
                    if (item.isRating && hasStremioSignal) {
                        continue;
                    }

                    const signals = [...existingSignals];
                    if (signals.length === 0 && existing?.source) {
                        // Ricostruzione di un documento scritto da versioni vecchie: il tipo si
                        // deduce da `source`, la data solo se è una data vera (non se coincide
                        // con l'istante in cui il documento è stato importato).
                        const quando = dataVisioneAffidabile(existing);
                        signals.push({ type: 'watched', source: existing.source, ...(quando ? { at: quando } : {}) });
                    }

                    const signalIdx = signals.findIndex(s => s.type === item.signalType && s.source === 'trakt');
                    if (signalIdx >= 0) {
                        if (item.at) signals[signalIdx].at = item.at;
                        if (item.ratingVal !== null) signals[signalIdx].value = item.ratingVal;
                    } else {
                        signals.push({
                            type: item.signalType,
                            source: 'trakt',
                            ...(item.at ? { at: item.at } : {}),
                            ...(item.ratingVal !== null ? { value: item.ratingVal } : {})
                        });
                    }

                    // `lastWatchedAt` si scrive solo se la voce porta una data: mai `null`.
                    const setTrakt = {
                        type: item.type,
                        source: 'trakt',
                        signals,
                        ...(item.at ? { lastWatchedAt: item.at } : {})
                    };

                    bulkOps.push({
                        updateOne: {
                            filter: { owner, context: ctx, tmdbId: item.tmdbId, type: item.type },
                            update: {
                                $set: setTrakt,
                                // `$max`: cresce quando la storia porta più episodi, non si
                                // gonfia ripetendo la stessa sincronizzazione.
                                $max: { episodesWatched: conteggioEpisodi.get(chiave) || 1 }
                            },
                            upsert: true
                        }
                    });
                }

                if (bulkOps.length > 0) {
                    await scriviBatchCronologia(bulkOps);
                }

                await ProfileBuilder._updateSyncStatus(owner, ctx, {
                    isSyncing: false,
                    current: traktHistory.length,
                    lastSync: new Date()
                });
            }
        } catch (err) {
            console.error('[ProfileBuilder] Trakt Sync Error:', err.message);
            for (const ctx of targetContexts) {
                await ProfileBuilder._updateSyncStatus(owner, ctx, { isSyncing: false });
            }
        }
    }

    /**
     * I dati di visione che Stremio dichiara davvero su un elemento di libreria.
     *
     * Stremio mette `state.lastWatched` (ISO) e `state.timesWatched` (numero). Il codice
     * precedente li ignorava e scriveva `new Date()` e `+1` a ogni sync: da lì sono nate
     * cronologie con 30360 «visioni» e titoli «visti oggi». Qui si legge, non si inventa.
     *
     * La lettura sta in `library/stremioState` — la stessa che usano i semi: se Stremio
     * cambia posto ai suoi campi, si corregge lì una volta sola (con fallback ai campi di
     * primo livello dei documenti vecchi).
     *
     * @param {object} item elemento della libreria Stremio
     * @returns {{ultima: Date|null, conteggio: number|null}}
     */
    static datiVisioneDaStremio(item) {
        const stato = leggiStatoStremio(item);
        return { ultima: stato.lastWatched, conteggio: stato.timesWatched };
    }

    /**
     * Entry point per la sincronizzazione Stremio (ottimizzato Bulk + DuckDB IMDb resolution + fan-out).
     */
    /**
     * I contesti (profili) su cui scrivere la storia di Stremio: tutti quelli
     * dell'account. Se l'account non è leggibile, resta il profilo richiesto.
     *
     * @param {string} owner userId
     * @param {string} [context] profilo richiesto
     * @returns {Promise<string[]>}
     */
    static async _contestiStremio(owner, context = null) {
        const ripiego = [context || 'global'];
        try {
            const account = await require('../configurazione').accountDi(owner);
            if (!account?.addonUuid) return ripiego;
            const documento = await AddonConfig.findOne({ uuid: account.addonUuid }).lean();
            const ids = (documento?.profiles || [])
                .map(p => p?.id)
                .filter(id => id !== undefined && id !== null && String(id).trim())
                .map(String);
            return ids.length > 0 ? ids : ripiego;
        } catch (_err) {
            return ripiego;
        }
    }

    static async syncStremioData(owner, stremioData, context = 'global') {
        if (!owner || !stremioData) return;

        let allItems = [];
        if (Array.isArray(stremioData)) {
            allItems = stremioData.map(item => ({ item, signalType: 'watched', source: 'manual' }));
        } else {
            allItems = [
                ...(stremioData.loved || []).map(item => ({ item, signalType: 'loved', source: 'stremio' })),
                ...(stremioData.liked || []).map(item => ({ item, signalType: 'liked', source: 'stremio' })),
                ...(stremioData.library || []).map(item => ({
                    item,
                    signalType: segnaleDaItemLibreriaStremio(item),
                    source: 'stremio'
                }))
            ];
        }

        // La sincronizzazione Stremio scrive a TUTTI i profili dell'account (ticket 01 §5):
        // uno, tre, pochi. Ogni scrittura resta guardata da un documento per
        // (titolo, profilo) e da contatori `$max`, quindi il fan-out non gonfia niente.
        const targetContexts = await ProfileBuilder._contestiStremio(owner, context);

        for (const ctx of targetContexts) {
            await ProfileBuilder._updateSyncStatus(owner, ctx, {
                isSyncing: true,
                total: allItems.length,
                current: 0
            });
        }

        try {
            // 1. Risolve gli ID IMDb (tt...) via DuckDB in-memory a zero chiamate di rete
            const imdbIds = allItems
                .map(({ item }) => String(item.id || item._id || item.itemId || '').trim())
                .filter(id => /^tt\d+$/.test(id));

            let duckDbResolved = {};
            if (imdbIds.length > 0) {
                try {
                    const { resolveImdbIds } = require('../indice');
                    duckDbResolved = await resolveImdbIds(imdbIds);
                } catch (e) {
                    console.warn('[ProfileBuilder] DuckDB resolveImdbIds error:', e.message);
                }
            }

            // 2. Mappa ogni item al proprio tmdbId numerico
            const resolvedItems = [];
            for (const entry of allItems) {
                const { item, signalType, source } = entry;
                const rawId = String(item.id || item._id || item.itemId || '').trim();
                let tmdbId = null;
                let type = (item.type === 'series' || item.type === 'tv') ? 'tv' : 'movie';

                if (/^tt\d+$/.test(rawId)) {
                    if (duckDbResolved[rawId]) {
                        tmdbId = duckDbResolved[rawId].tmdbId;
                        type = duckDbResolved[rawId].type;
                    } else {
                        // Fallback idMapping / Mongo
                        try {
                            const { translateImdbToTmdb } = require('../clients');
                            const res = await translateImdbToTmdb(rawId);
                            if (res?.id) {
                                tmdbId = Number(res.id.replace('tmdb:', ''));
                                if (res.type) type = res.type === 'series' ? 'tv' : 'movie';
                            }
                        } catch (_e) {}
                    }
                } else if (/^\d+$/.test(rawId)) {
                    tmdbId = parseInt(rawId, 10);
                } else if (rawId.startsWith('tmdb:')) {
                    const doppio = /^tmdb:(movie|tv|series):(\d+)$/i.exec(rawId);
                    if (doppio) {
                        type = doppio[1].toLowerCase() === 'movie' ? 'movie' : 'tv';
                        tmdbId = parseInt(doppio[2], 10);
                    } else {
                        const parsed = parseInt(rawId.replace(/^tmdb:/, ''), 10);
                        if (!isNaN(parsed)) tmdbId = parsed;
                    }
                }

                if (tmdbId && !isNaN(tmdbId) && tmdbId > 0) {
                    const datiVisione = ProfileBuilder.datiVisioneDaStremio(item);
                    resolvedItems.push({
                        tmdbId,
                        type,
                        signalType,
                        source,
                        // Solo una data che la sorgente dichiara. `_ctime` è quando il titolo è
                        // entrato in libreria, non una visione: usarlo farebbe sembrare visto
                        // oggi ciò che è stato solo aggiunto. Se non c'è, resta `null`.
                        at: datiVisione.ultima,
                        // Il conteggio vero delle visioni, quando Stremio lo dichiara.
                        visioniDichiarate: datiVisione.conteggio
                    });
                }
            }

            const tmdbIds = [...new Set(resolvedItems.map(i => i.tmdbId))];

            // 3. Fan-out su tutti i contesti del profilo
            for (const ctx of targetContexts) {
                const existingDocs = await trovaCronologiaPerIds({ owner, context: ctx, tmdbIds });
                const existingMap = new Map(existingDocs.map(d => [chiaveCronologia(d.type, d.tmdbId), d]));

                const bulkOpsMap = new Map();
                for (const item of resolvedItems) {
                    const chiave = chiaveCronologia(item.type, item.tmdbId);
                    const existing = existingMap.get(chiave);
                    const signals = mergeSignalWithPrecedence(existing?.signals, item);

                    // Le visioni si CONTANO dai segnali di visione, non si incrementano a ogni
                    // sincronizzazione: con `$inc: 1` il numero cresceva di uno per sync fino a
                    // valori impossibili (30360 visioni di un titolo), e l'interfaccia li mostrava.
                    const visioniDaiSegnali = new Set(
                        signals
                            .filter(s => s && s.type === 'watched' && s.at)
                            .map(s => new Date(s.at).getTime())
                    ).size;
                    // Se Stremio dichiara un conteggio, quello vince: è un dato suo, non una
                    // nostra deduzione. Altrimenti si contano i segnali di visione.
                    const visioniReali = Number.isFinite(item.visioniDichiarate) && item.visioniDichiarate !== null
                        ? Math.max(visioniDaiSegnali, item.visioniDichiarate)
                        : visioniDaiSegnali;

                    const strongestExistingRank = (existing?.signals || []).reduce(
                        (max, s) => Math.max(max, PRECEDENZA_SEGNALE[s?.type] ?? 0),
                        -1
                    );
                    const incomingRank = PRECEDENZA_SEGNALE[item.signalType] ?? 0;
                    const effectiveSource = (existing?.source && strongestExistingRank > incomingRank)
                        ? existing.source
                        : item.source;

                    // `episodesWatched` NON sta qui: è assegnato con `$max` sotto, e MongoDB
                    // rifiuta lo stesso campo in due operatori.
                    const setOperazione = {
                        type: item.type,
                        source: effectiveSource,
                        signals
                    };
                    let pendingLastWatchedAt = existing?._pendingLastWatchedAt || null;
                    // `lastWatchedAt` si tocca solo quando c'è una data vera: prima ogni sync lo
                    // portava a «adesso» anche per un titolo solo messo in libreria.
                    if (item.at) {
                        setOperazione.lastWatchedAt = item.at;
                        pendingLastWatchedAt = item.at;
                    // Un documento nuovo richiede una data (lo schema la impone). Questa è
                    // l'istante dell'inserimento, e la lettura la riconosce come tale: se
                    // coincide con `createdAt` non diventa l'età di una visione.
                    } else if (!existing) {
                        setOperazione.lastWatchedAt = new Date();
                        pendingLastWatchedAt = setOperazione.lastWatchedAt;
                    } else if (existing._pendingLastWatchedAt) {
                        setOperazione.lastWatchedAt = existing._pendingLastWatchedAt;
                    }

                    const maxEpisodesWatched = Math.max(
                        existing?.episodesWatched || 0,
                        1,
                        visioniReali,
                        item.visioniDichiarate || 0
                    );

                    existingMap.set(chiave, {
                        ...(existing || {}),
                        tmdbId: item.tmdbId,
                        type: item.type,
                        source: effectiveSource,
                        signals,
                        episodesWatched: maxEpisodesWatched,
                        ...(setOperazione.lastWatchedAt ? { lastWatchedAt: setOperazione.lastWatchedAt } : {}),
                        ...(pendingLastWatchedAt ? { _pendingLastWatchedAt: pendingLastWatchedAt } : {})
                    });

                    bulkOpsMap.set(chiave, {
                        updateOne: {
                            filter: { owner, context: ctx, tmdbId: item.tmdbId, type: item.type },
                            update: {
                                $set: setOperazione,
                                $max: { episodesWatched: maxEpisodesWatched }
                            },
                            upsert: true
                        }
                    });
                }

                const bulkOps = Array.from(bulkOpsMap.values());

                if (bulkOps.length > 0) {
                    await scriviBatchCronologia(bulkOps);
                }

                await ProfileBuilder._updateSyncStatus(owner, ctx, {
                    isSyncing: false,
                    current: allItems.length,
                    lastSync: new Date()
                });
            }
        } catch (err) {
            console.error('[ProfileBuilder] Stremio Sync Error:', err.message);
            for (const ctx of targetContexts) {
                await ProfileBuilder._updateSyncStatus(owner, ctx, { isSyncing: false });
            }
        }
    }
}

module.exports = ProfileBuilder;
