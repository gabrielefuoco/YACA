/**
 * seeds.js
 *
 * Estrazione pesata dei seed di libreria e cronologia (ex collectRealSeeds).
 * Modulo Libreria (Ticket 15).
 */

const { WatchHistory, UserLibraryItem } = require('./models');
const { eVisioneStremio, leggiStatoStremio } = require('./stremioState');
// La scala di forza dei segnali e le etichette di provenienza sono della libreria
// (`signals.js`): qui si leggono, non si riscrivono (ticket 22).
const { PRECEDENZA_SEGNALE, etichettaSorgente } = require('./signals');

const getLibraryModel = () => (UserLibraryItem.getModel && UserLibraryItem.getModel()) || UserLibraryItem;
const getHistoryModel = () => (WatchHistory.getModel && WatchHistory.getModel()) || WatchHistory;

const SEED_SIGNAL_WEIGHTS = Object.freeze({ loved: 4, liked: 3, watched: 2, library: 1, trakt: 3 });
const SEED_SIGNAL_LIMITS = Object.freeze({ loved: 20, liked: 15, watched: 15, library: 15 });
const SEED_RECENTI_QUANTI = 15;
// Ticket 07: la recenza e' «ultime VISIONI». Un'aggiunta in watchlist non e' una visione, e non deve
// ne' entrare fra i recenti ne' sovrascrivere la data di una visione vera (ProfileBuilder scrive
// segnali di tipo 'library' dentro WatchHistory, con la loro data).
const SIGNALI_VISIONE = Object.freeze(new Set(['watched', 'liked', 'loved']));

function toSeedMediaType(type) {
    return (type === 'tv' || type === 'series' || type === 'anime') ? 'tv' : 'movie';
}

function normalizeSeedId(rawId) {
    if (rawId === null || rawId === undefined) return null;
    const id = String(rawId).trim();
    if (!id || ['undefined', 'null', 'nan'].includes(id.toLowerCase())) return null;
    return id;
}

function getSeedTimestamp(...values) {
    for (const value of values) {
        if (!value) continue;
        const time = value instanceof Date ? value.getTime() : Date.parse(String(value));
        if (Number.isFinite(time)) return time;
    }
    return 0;
}

function keepMostRecentSeed(map, id, at) {
    const previous = map.get(id);
    if (previous === undefined || at > previous) map.set(id, at);
}

/**
 * Tiene l'istante più recente di un bucket E la sorgente che lo ha portato (ticket 22):
 * le due cose viaggiano insieme, altrimenti il tipo verrebbe da un segnale e la
 * provenienza da un altro. A parità di istante resta la sorgente già registrata.
 *
 * @param {Map<string, number>} istanti
 * @param {Map<string, string>} sorgenti
 * @param {string} id
 * @param {number} at
 * @param {string} sorgente etichetta pubblica (`agent` | `stremio` | `manuale`)
 */
function keepMostRecentConSorgente(istanti, sorgenti, id, at, sorgente) {
    const prima = istanti.get(id);
    keepMostRecentSeed(istanti, id, at);
    if (prima === undefined || at > prima) sorgenti.set(id, sorgente);
}

// Segnaposto che YACA scrive nella libreria per conto dei propri profili: non sono
// titoli, non hanno né potranno mai avere un tmdbId. Si dichiarano, non si nascondono.
const PREFISSI_NON_TITOLO = /^yaca-profile-/;

// Variante «ita offset» dello stesso titolo: il suffisso lo aggiunge YACA ai cataloghi
// doppiati, e il resto della repo lo toglie prima di leggere l'id
// (`anime/airing.js`, `anime/identita.js`, `stremio/badges.js`). Senza questa riga un
// `tmdb:213326_ita_offset` sembra un id sconosciuto e la visione sparisce.
const SUFFISSO_VARIANTE_ITA = /_ita_offset$/;

/**
 * Il tmdbId che un itemId dichiara da sé (`tmdb:1420`, `1420`), senza chiedere nulla
 * a nessuno. `null` se l'id non lo contiene.
 *
 * @param {string|null} rawId
 * @returns {string|null}
 */
function tmdbIdDaItemId(rawId) {
    const id = normalizeSeedId(rawId);
    if (!id) return null;
    if (/^\d+$/.test(id)) return id;
    const prefissato = /^tmdb:(\d+)$/.exec(id);
    return prefissato ? prefissato[1] : null;
}

/**
 * Da che fonte si risolve un `tt…`: prima l'indice locale dei cataloghi (DuckDB in RAM,
 * batch unico, nessuna rete — sulla libreria di produzione risolve 109 dei 112 id IMDb),
 * poi la mappatura che l'archivio tiene già (`ImdbToTmdbMapping`, una query sola per i
 * pochi id rimasti). Gli id che restano fuori non si inventano: vengono dichiarati.
 *
 * @param {string[]} imdbIds
 * @returns {Promise<Map<string, string>>} imdbId → tmdbId
 */
async function mappaturaImdbDaArchivio(imdbIds) {
    const mappa = new Map();
    const richiesti = (Array.isArray(imdbIds) ? imdbIds : []).filter(id => /^tt\d+$/.test(String(id)));
    if (richiesti.length === 0) return mappa;

    try {
        const { resolveImdbIds } = require('../indice');
        const risolti = await resolveImdbIds(richiesti);
        for (const [imdbId, voce] of Object.entries(risolti || {})) {
            const tmdbId = normalizeSeedId(voce?.tmdbId);
            if (imdbId && tmdbId) mappa.set(imdbId, tmdbId);
        }
    } catch (_err) {}

    const mancanti = richiesti.filter(id => !mappa.has(id));
    if (mancanti.length > 0) {
        try {
            const { lookupImdbToTmdbBatch } = require('../clients/idMapping');
            const docs = await lookupImdbToTmdbBatch(mancanti);
            for (const doc of Array.isArray(docs) ? docs : []) {
                const tmdbId = tmdbIdDaItemId(doc?.tmdbId) || normalizeSeedId(doc?.tmdbId);
                if (doc?.imdbId && tmdbId && tmdbId !== 'NOT_FOUND') mappa.set(doc.imdbId, tmdbId);
            }
        } catch (_err) {}
    }

    return mappa;
}

/**
 * La mappatura Kitsu→TMDB già in memoria (`animeMappingStore`, Anibridge + Fribb):
 * nessuna rete. Se lo store non è pronto, l'item Kitsu resta non risolto.
 *
 * @param {string} kitsuId
 * @returns {Promise<{tmdbId: string, type: string|null}|null>}
 */
async function mappaturaKitsuDaStore(kitsuId) {
    try {
        const { animeMappingStore } = require('../anime');
        const entry = typeof animeMappingStore?.resolveTmdbEntryFromKitsu === 'function'
            ? await animeMappingStore.resolveTmdbEntryFromKitsu(kitsuId)
            : null;
        if (entry && entry.tmdbId) return { tmdbId: String(entry.tmdbId), type: entry.type || null };
        const solo = typeof animeMappingStore?.resolveTmdbFromKitsu === 'function'
            ? await animeMappingStore.resolveTmdbFromKitsu(kitsuId)
            : null;
        return solo ? { tmdbId: String(solo), type: null } : null;
    } catch (_err) {
        return null;
    }
}

/**
 * Divide gli elementi di libreria in visioni e aggiunte in watchlist, risolvendo gli
 * id che non sono già TMDB.
 *
 * Regole:
 *  1. Lo stato di visione si legge da `state`, con fallback ai campi di primo livello
 *     (`stremioState.leggiStatoStremio`).
 *  2. `removed: true` NON esclude una visione: un titolo tolto dalla watchlist resta
 *     qualcosa che hai guardato (nella libreria di produzione 44 delle 51 visioni
 *     sono su item `removed: true`).
 *  3. `tt…` si risolve con l'indice IMDb→TMDB (`mappaturaImdbDaArchivio`: DuckDB in RAM,
 *     poi la mappatura in archivio), `kitsu:…` con la mappatura anime già in memoria.
 *  4. Un item che non si risolve NON sparisce: finisce in `fuoriCanone` col motivo.
 *     Gli item con `mapped: false` sono contati in `conteggi.nonMappati`.
 *
 * @param {Array<object>} items documenti di libreria (con `state`, `itemId`, `tmdbId`)
 * @param {{lookupImdb?: Function, lookupKitsu?: Function}} [dipendenze] iniettabili nei test
 * @returns {Promise<{visioni: Array, watchlist: Array, fuoriCanone: Array, conteggi: object}>}
 */
async function visioniDaItemsLibreria(items, dipendenze = {}) {
    const elenco = (Array.isArray(items) ? items : []).filter(Boolean);
    const lookupImdb = typeof dipendenze.lookupImdb === 'function' ? dipendenze.lookupImdb : mappaturaImdbDaArchivio;
    const lookupKitsu = typeof dipendenze.lookupKitsu === 'function' ? dipendenze.lookupKitsu : mappaturaKitsuDaStore;

    const righe = elenco.map(item => {
        const itemIdOriginale = normalizeSeedId(item.itemId ?? item._id ?? item.id);
        const raw = itemIdOriginale ? itemIdOriginale.replace(SUFFISSO_VARIANTE_ITA, '') : null;
        const stato = leggiStatoStremio(item);
        return {
            item,
            raw,
            itemIdOriginale,
            nome: item.name || null,
            tipo: toSeedMediaType(item.type),
            tmdbId: normalizeSeedId(item.tmdbId),
            visione: eVisioneStremio(item),
            at: stato.lastWatched ? stato.lastWatched.getTime() : 0,
            visioni: stato.timesWatched,
            imdb: raw && /^tt\d+$/.test(raw) ? raw : null,
            kitsu: raw && raw.startsWith('kitsu:') ? raw.slice('kitsu:'.length).trim() : null
        };
    });

    // Una query sola per tutti gli IMDb da risolvere. Un id già TMDB non si chiede a nessuno.
    const imdbDaRisolvere = [...new Set(
        righe.filter(r => !r.tmdbId && !tmdbIdDaItemId(r.raw) && r.imdb).map(r => r.imdb)
    )];
    let mappaImdb = new Map();
    if (imdbDaRisolvere.length > 0) {
        try {
            const letto = await lookupImdb(imdbDaRisolvere);
            if (letto instanceof Map) mappaImdb = letto;
            else if (letto && typeof letto === 'object') mappaImdb = new Map(Object.entries(letto));
        } catch (_err) {
            mappaImdb = new Map();
        }
    }

    const mappaKitsu = new Map();
    for (const riga of righe) {
        if (!riga.kitsu || riga.tmdbId) continue;
        try {
            const trovato = await lookupKitsu(riga.kitsu);
            if (trovato) mappaKitsu.set(riga.kitsu, trovato);
        } catch (_err) {}
    }

    const visioni = [];
    const watchlist = [];
    const fuoriCanone = [];
    const conteggi = { itemLetti: elenco.length, nonMappati: 0, visioni: 0, watchlist: 0, fuoriCanone: 0 };

    for (const riga of righe) {
        if (riga.item.mapped === false) conteggi.nonMappati++;

        if (!riga.raw) {
            fuoriCanone.push({ itemId: riga.itemIdOriginale || null, name: riga.nome, motivo: 'id-assente' });
            continue;
        }
        if (PREFISSI_NON_TITOLO.test(riga.raw)) {
            fuoriCanone.push({ itemId: riga.itemIdOriginale || riga.raw, name: riga.nome, motivo: 'segnaposto-profilo' });
            continue;
        }

        let tmdbId = riga.tmdbId || tmdbIdDaItemId(riga.raw);
        let tipo = riga.tipo;
        if (!tmdbId && riga.imdb && mappaImdb.has(riga.imdb)) {
            tmdbId = normalizeSeedId(mappaImdb.get(riga.imdb));
        }
        if (!tmdbId && riga.kitsu && mappaKitsu.has(riga.kitsu)) {
            const mappato = mappaKitsu.get(riga.kitsu);
            const valore = mappato && typeof mappato === 'object' ? mappato.tmdbId : mappato;
            tmdbId = normalizeSeedId(valore);
            const tipoMappato = mappato && typeof mappato === 'object' ? mappato.type : null;
            if (tipoMappato) tipo = toSeedMediaType(tipoMappato);
        }

        if (!tmdbId) {
            const motivo = riga.kitsu ? 'kitsu-senza-mappa'
                : riga.imdb ? 'imdb-non-mappato'
                : 'id-non-risolto';
            fuoriCanone.push({ itemId: riga.itemIdOriginale || riga.raw, name: riga.nome, motivo });
            continue;
        }

        if (riga.visione) {
            visioni.push({ itemId: riga.itemIdOriginale || riga.raw, tmdbId, tipo, at: riga.at, visioni: riga.visioni });
        } else if (riga.item.removed !== true) {
            // In watchlist si entra solo se il titolo è ancora lì: un'aggiunta rimossa
            // non è un'aggiunta. Una VISIONE invece resta, anche se il titolo è uscito.
            watchlist.push({
                itemId: riga.itemIdOriginale || riga.raw,
                tmdbId,
                tipo,
                at: getSeedTimestamp(riga.item._mtime, riga.item.addedAt, riga.item.createdAt)
            });
        }
    }

    conteggi.visioni = visioni.length;
    conteggi.watchlist = watchlist.length;
    conteggi.fuoriCanone = fuoriCanone.length;

    return { visioni, watchlist, fuoriCanone, conteggi };
}

/**
 * Regola di dominio della porta: un profilo mai sincronizzato resta freddo.
 * La libreria Stremio è a livello di account (UserLibraryItem), mentre la cronologia
 * è specifica per profilo (owner + context).
 * Se il profilo non ha alcuno storico reale registrato in WatchHistory, NON andiamo
 * a leggere gli item di libreria dell'account, garantendo che un profilo secondario
 * o mai sincronizzato rimanga freddo finché non ha vera attività.
 */
function profiloHaCronologiaReale(historyDocs) {
    return Array.isArray(historyDocs) && historyDocs.length > 0;
}

/**
 * Confine di dominio Account: risoluzione dell'addonUuid.
 * L'addonUuid appartiene al dominio Account (UserAccount), non al dominio Libreria.
 * Viene normalmente fornito dall'invocante via oggetto user (`user.uuid` o `user.addonUuid`).
 * In caso di assenza, la libreria tenta il recupero tramite UserAccount come degradazione
 * di compatibilità; se fallisce o non è configurato, degrada a null: la lettura della
 * libreria viene ignorata, ma i semi da cronologia (WatchHistory) rimangono intatti.
 */
async function risolviAddonUuid({ userId, user }) {
    let addonUuid = user?.uuid || user?.addonUuid || null;
    if (!addonUuid && userId) {
        try {
            const { accountDi } = require('../configurazione');
            const account = await accountDi(userId);
            addonUuid = account?.addonUuid || null;
        } catch (_e) {
            addonUuid = null;
        }
    }
    return addonUuid;
}

/**
 * semiDi — Porta di lettura dei seed reali.
 * Contratto invariato rispetto a collectRealSeeds:
 * restituisce { seeds: Map<string, number>, counts: { loved, liked, watched, library }, ultimaVisione: Map<string, number> }
 * Pesi: loved 4, liked 3, library 1, watched con decadimento temporale:
 * max(0.20, 0.5^(giorni / 60)).
 *
 * @param {Object} params
 * @param {string} params.userId
 * @param {string} [params.profileId]
 * @param {string} [params.context] - Alias di profileId per compatibilità
 * @param {string} [params.medium] - 'movie' o 'tv'/'series'
 * @param {string} [params.mediaType] - Alias di medium per compatibilità
 * @param {Object} [params.user] - Dati utente opzionali per addonUuid
 * @returns {Promise<{ seeds: Map<string, number>, tipi: Map<string, string>, sorgenti: Map<string, string>, counts: { loved: number, liked: number, watched: number, library: number }, ultimaVisione: Map<string, number>, plays: Map<string, number>, fuoriCanone: Array<{itemId: string|null, name: string|null, motivo: string}>, conteggiLibreria: { itemLetti: number, nonMappati: number, visioni: number, watchlist: number, fuoriCanone: number } }>}
 * `tipi` (Ticket 17): id -> 'loved' | 'liked' | 'library' | 'watched'. Il tipo e' un DATO, non un
 * numero da indovinare: prima `convertiSemiPerGrafo` lo deduceva dal peso con soglie cablate
 * (`w >= 4 -> loved`), che e' la ragione per cui il ticket 02 ha dovuto smettere di mandare il peso.
 * Se un id riceve piu' segnali vince il piu' forte (`PRECEDENZA_SEGNALE`).
 * `sorgenti` (Ticket 22): id -> 'agent' | 'stremio' | 'manuale', la provenienza del segnale più
 * forte (lo stesso che ha dato `tipi` e peso).
 * ultimaVisione: Map<id string, timestamp ms> dell'ULTIMA VISIONE, fonte WatchHistory
 * (lastWatchedAt / signals[].at / createdAt / daysAgo). Solo i segnali di visione
 * (watched/liked/loved): un'aggiunta in libreria non e' una visione. Data mancante => assente.
 */
async function semiDi({ userId, profileId, context, medium, mediaType, user = null, isolaSemi = false }) {
    const ctx = context || profileId || 'global';
    const rawType = medium || mediaType || 'movie';
    const targetType = rawType === 'movie' ? 'movie' : 'tv';

    const buckets = {
        loved: new Map(),
        liked: new Map(),
        watched: new Map(),
        library: new Map()
    };
    // Per ogni bucket, la sorgente del segnale che ha vinto l'istante (ticket 22): la
    // provenienza del seme è quella del segnale più forte, lo stesso che dà tipo e peso.
    const sorgentiPerTipo = {
        loved: new Map(),
        liked: new Map(),
        watched: new Map(),
        library: new Map()
    };
    const ultimaVisione = new Map();
    const plays = new Map();

    let historyDocs = [];
    try {
        const HistoryModel = getHistoryModel();
        if (HistoryModel?.db && HistoryModel.db.readyState !== 1) {
            return {
                seeds: new Map(),
                tipi: new Map(),
                sorgenti: new Map(),
                counts: { loved: 0, liked: 0, watched: 0, library: 0 },
                ultimaVisione: new Map(),
                plays: new Map(),
                fuoriCanone: [],
                conteggiLibreria: { itemLetti: 0, nonMappati: 0, visioni: 0, watchlist: 0, fuoriCanone: 0 }
            };
        }
        // Stessa regola di `reader.js`: con i modi accesi la storia è in `global`.
        const { contestoCronologia } = require('./reader');
        historyDocs = await HistoryModel.find({ owner: userId, context: contestoCronologia(context || ctx) }).lean();
        if (!Array.isArray(historyDocs)) historyDocs = [];
    } catch (_e) {
        historyDocs = [];
    }

    for (const doc of historyDocs) {
        if (toSeedMediaType(doc.type) !== targetType) continue;
        const id = normalizeSeedId(doc.tmdbId);
        if (!id) continue;
        const fallbackAt = getSeedTimestamp(doc.lastWatchedAt, doc.createdAt)
            || (typeof doc.daysAgo === 'number' ? Date.now() - doc.daysAgo * 86400000 : 0);
        // Un documento senza segnali (scritto da versioni vecchie) viene letto come una
        // visione, ma la sua data vale solo se è una data di visione: `lastWatchedAt` uguale
        // a `createdAt` è il momento dell'importazione, non un momento in cui hai guardato.
        const dataImportazione = getSeedTimestamp(doc.createdAt);
        const dataVisione = getSeedTimestamp(doc.lastWatchedAt);
        const dataAffidabile = dataVisione > 0
            && !(dataImportazione > 0 && Math.abs(dataVisione - dataImportazione) <= 60000);
        const haSegnaliEspliciti = Array.isArray(doc.signals) && doc.signals.length > 0;
        const signals = haSegnaliEspliciti
            ? doc.signals
            : [{ type: 'watched', ...(dataAffidabile ? { at: doc.lastWatchedAt } : {}), daysAgo: doc.daysAgo }];
        for (const signal of signals) {
            const bucket = buckets[signal?.type];
            if (!bucket) continue;
            const signalAt = getSeedTimestamp(signal.at)
                || (typeof signal.daysAgo === 'number' ? Date.now() - signal.daysAgo * 86400000 : 0);
            // Con `signals` espliciti si usa solo la data del segnale (0 se manca -> peso 0.20,
            // nessuna età inventata da `lastWatchedAt`/`createdAt`). `fallbackAt` resta solo
            // per i documenti legacy senza `signals`.
            const bucketAt = haSegnaliEspliciti ? signalAt : (signalAt || fallbackAt);
            keepMostRecentConSorgente(
                bucket,
                sorgentiPerTipo[signal.type],
                id,
                bucketAt,
                etichettaSorgente(signal.source || doc.source)
            );
            if (SIGNALI_VISIONE.has(signal?.type)) {
                // L'età di una visione viene SOLO dalla data di un segnale di visione. Non da
                // `lastWatchedAt`, che è un riassunto scritto da chi sincronizza e può essere
                // inventato (prima ci finiva `new Date()`), né da `createdAt`, che è la data
                // d'importazione. Meglio nessuna età che una falsa.
                const at = signalAt || 0;
                if (at > 0) keepMostRecentSeed(ultimaVisione, id, at);
            }
        }
        const docPlays = Number(doc.episodesWatched || doc.plays || doc.timesWatched || signals.filter(s => SIGNALI_VISIONE.has(s?.type)).length || 1);
        plays.set(id, Math.max(1, docPlays));
    }

    // Regola esplicita: se il profilo non ha cronologia reale, resta freddo (niente lettura libreria).
    // Anche un profilo che ISOLA I SEMI (`bambini`, ticket 03) resta fermo qui: la libreria
    // dell'account è di tutti, e i suoi titoli non possono diventare i semi di un bambino.
    // «Non è gusto, è sicurezza»: i semi del profilo Bambini vengono solo dalla SUA storia.
    let letturaLibreria = { visioni: [], watchlist: [], fuoriCanone: [], conteggi: { itemLetti: 0, nonMappati: 0, visioni: 0, watchlist: 0, fuoriCanone: 0 } };
    if (!isolaSemi && profiloHaCronologiaReale(historyDocs)) {
        try {
            const addonUuid = await risolviAddonUuid({ userId, user });
            if (addonUuid) {
                const LibraryModel = getLibraryModel();
                // Non si filtra più su `removed: false` né su `tmdbId` esistente: entrambe
                // le condizioni buttavano via visioni vere (44 delle 51 visioni di
                // produzione sono su item `removed: true`, e 27 su id non-TMDB). Si legge
                // ciò che può portare un fatto di visione, la decisione sta in
                // `visioniDaItemsLibreria`.
                const libraryDocs = await LibraryModel.find({
                    addonUuid,
                    $or: [
                        { tmdbId: { $exists: true, $ne: null } },
                        { 'state.timesWatched': { $gt: 0 } },
                        { 'state.flaggedWatched': 1 },
                        { 'state.watched': { $exists: true, $nin: [null, ''] } },
                        { itemId: { $regex: /^(tt\d|kitsu:|tmdb:)/ } }
                    ]
                }).lean();
                letturaLibreria = await visioniDaItemsLibreria(libraryDocs);

                for (const visione of letturaLibreria.visioni) {
                    if (toSeedMediaType(visione.tipo) !== targetType) continue;
                    const id = normalizeSeedId(visione.tmdbId);
                    if (!id) continue;
                    // La libreria dell'account è di Stremio: un fatto letto da lì viene da lì.
                    keepMostRecentConSorgente(
                        buckets.watched,
                        sorgentiPerTipo.watched,
                        id,
                        Number(visione.at) || 0,
                        'stremio'
                    );
                    // La data è quella che Stremio dichiara (`state.lastWatched`): se non
                    // c'è, l'id resta un seme ma senza età — una data non si inventa.
                    if (Number(visione.at) > 0) keepMostRecentSeed(ultimaVisione, id, Number(visione.at));
                    const dichiarate = Number(visione.visioni);
                    if (Number.isFinite(dichiarate) && dichiarate > 0) {
                        plays.set(id, Math.max(plays.get(id) || 1, dichiarate));
                    } else if (!plays.has(id)) {
                        plays.set(id, 1);
                    }
                }

                for (const aggiunta of letturaLibreria.watchlist) {
                    if (toSeedMediaType(aggiunta.tipo) !== targetType) continue;
                    const id = normalizeSeedId(aggiunta.tmdbId);
                    if (!id) continue;
                    keepMostRecentConSorgente(
                        buckets.library,
                        sorgentiPerTipo.library,
                        id,
                        aggiunta.at || 0,
                        'stremio'
                    );
                }

                if (letturaLibreria.fuoriCanone.length > 0) {
                    console.warn(`[Semi] ${letturaLibreria.fuoriCanone.length} item di libreria fuori canone ` +
                        `(id non risolti, dichiarati e non contati come semi): ` +
                        letturaLibreria.fuoriCanone.slice(0, 5).map(x => `${x.itemId || '?'}(${x.motivo})`).join(', '));
                }
                if (letturaLibreria.conteggi.nonMappati > 0) {
                    console.warn(`[Semi] ${letturaLibreria.conteggi.nonMappati} item con mapped:false in libreria ` +
                        `(${letturaLibreria.conteggi.visioni} visti letti da Stremio)`);
                }
            }
        } catch (_e) {}
    }

    const seeds = new Map();
    const tipi = new Map();
    // La sorgente del seme segue il tipo vincente: stesso segnale, stessa riga di risposta.
    const sorgenti = new Map();
    const counts = { loved: 0, liked: 0, watched: 0, library: 0 };
    // Il tipo viaggia col seme (Ticket 17). Fra piu' segnali vince il piu' forte secondo
    // `PRECEDENZA_SEGNALE` (ticket 22). `watched` e' il piu' debole ma resta il default
    // quando non c'e' altro.
    const registraTipo = (id, tipo) => {
        const attuale = tipi.get(id);
        if (!attuale || (PRECEDENZA_SEGNALE[tipo] ?? 0) > (PRECEDENZA_SEGNALE[attuale] ?? 0)) {
            tipi.set(id, tipo);
            sorgenti.set(id, sorgentiPerTipo[tipo].get(id) || etichettaSorgente(null));
        }
    };
    const now = Date.now();
    for (const [type, bucket] of Object.entries(buckets)) {
        if (type === 'watched') {
            const selected = [...bucket.entries()].sort((a, b) => b[1] - a[1]);
            counts.watched = selected.length;
            for (const [id, timestamp] of selected) {
                const days = timestamp > 0 ? Math.max(0, (now - timestamp) / 86400000) : Infinity;
                const weight = Math.max(0.20, Math.pow(0.5, days / 60));
                seeds.set(id, (seeds.get(id) || 0) + weight);
                registraTipo(id, 'watched');
            }
        } else {
            const limit = SEED_SIGNAL_LIMITS[type] ?? 0;
            const selected = [...bucket.entries()].sort((a, b) => b[1] - a[1]).slice(0, limit);
            counts[type] = selected.length;
            for (const [id] of selected) {
                seeds.set(id, (seeds.get(id) || 0) + SEED_SIGNAL_WEIGHTS[type]);
                registraTipo(id, type);
            }
        }
    }

    return {
        seeds,
        tipi,
        sorgenti,
        counts,
        ultimaVisione,
        plays,
        // Dichiarazioni, non silenzi: gli item di libreria che non entrano nel canone
        // (`tt…` senza mappatura, `kitsu:…` senza mappa, segnaposto di profilo) e i
        // conteggi che li riguardano. Prima sparivano senza che nessuno lo sapesse.
        fuoriCanone: letturaLibreria.fuoriCanone,
        conteggiLibreria: letturaLibreria.conteggi
    };
}

const collectRealSeeds = semiDi;

module.exports = {
    semiDi,
    collectRealSeeds,
    profiloHaCronologiaReale,
    risolviAddonUuid,
    SEED_SIGNAL_WEIGHTS,
    SEED_SIGNAL_LIMITS,
    SEED_RECENTI_QUANTI,
    toSeedMediaType,
    normalizeSeedId,
    getSeedTimestamp,
    keepMostRecentSeed,
    visioniDaItemsLibreria,
    tmdbIdDaItemId
};
