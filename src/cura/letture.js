/**
 * src/cura/letture.js
 *
 * Le tre letture dell'agente (ticket 21): `/state`, `/seeds`, `/rows`.
 *
 * Perché nessuna chiamata al motore: una volta compilata, la home è un documento fermo.
 * Lo stato si legge da Mongo e dalla porta della libreria; i titoli dei semi si chiedono
 * all'indice esistente (`getById`), non con una query nuova a DuckDB. Senza home corrente
 * `/state` lo dice (`compilata: null`, `righe: []`) invece di inventare una home.
 */
const Cura = require('./models/Cura');
const HomeCompilata = require('./models/HomeCompilata');
const library = require('../library');
const { risolviProfiloDiAccount } = require('./contesto');
const { raccoltaSemi, conteggiSemi, chiaveDaMedium, eChiaveTipizzata, mediumDaChiave, tmdbIdDaChiave } = require('./semi');
const { rigaPubblica, chiaveTitolo } = require('./istantanea');
const { isoData, versioniDi } = require('./versioni');
const { richiestaNonValida } = require('./errori');
const { leggiEpochLetture } = require('../cache/epochLetture');

// Memoizzazione breve delle letture dell'agente (handoff v8 §10): /state e /seeds
// costano un giro di libreria + indice; l'agente li chiama in raffica. TTL corto (10 s) e
// chiave con l'epoch delle scritture: una scrittura invalida subito, non a scadenza.
const LETTURE_TTL_MS = 10 * 1000;
const RISOLUZIONI_TTL_MS = 60 * 1000;
const cacheStato = new Map();
const cacheSemi = new Map();
const cacheRisoluzioni = new Map();

function chiaveCacheLettura(kind, userId, profileId) {
    return `${kind}::${userId}::${profileId}::${leggiEpochLetture()}`;
}

/** Svuota le memoizzazioni delle letture (scritture concorrenti, test). */
function svuotaCacheLetture() {
    cacheStato.clear();
    cacheSemi.clear();
    cacheRisoluzioni.clear();
}

const META_CACHE_TTL_MS = 5 * 60 * 1000;
const META_CACHE_MAX = 2000;
const BATCH_DETTAGLI_MAX = 100;

let cacheMetaIdentita = null;
const cacheMetaSemi = new Map();

function svuotaCacheMetaSemi() {
    cacheMetaSemi.clear();
    cacheMetaIdentita = null;
}

function caricaIndice() {
    try {
        const indice = require('../indice');
        return indice && typeof indice.getById === 'function' ? indice : null;
    } catch (_err) {
        return null;
    }
}

function parseGeneri(riga) {
    const raw = riga?.genres ?? riga?.genre_names ?? riga?.genre;
    if (!raw) return [];
    let elenco = [];
    if (Array.isArray(raw)) {
        elenco = raw;
    } else if (typeof raw === 'string') {
        const s = raw.trim();
        if (!s) return [];
        if (s.startsWith('[')) {
            try {
                const parsed = JSON.parse(s);
                elenco = Array.isArray(parsed) ? parsed : [];
            } catch (_err) {
                elenco = s.split(',');
            }
        } else {
            elenco = s.split(',');
        }
    }
    return elenco
        .map(g => {
            if (typeof g === 'string') return g.trim();
            if (g && typeof g === 'object' && typeof g.name === 'string') return g.name.trim();
            return '';
        })
        .filter(Boolean);
}

function parseAnno(riga) {
    const raw = riga?.year ?? riga?.release_date ?? riga?.first_air_date;
    if (raw === null || raw === undefined || raw === '') return null;
    const match = /^(\d{4})/.exec(String(raw).trim());
    return match ? Number(match[1]) : null;
}

function parseVoto(riga) {
    const raw = riga?.vote_average ?? riga?.voteAverage;
    if (raw === null || raw === undefined || raw === '') return null;
    const n = Number(raw);
    if (!Number.isFinite(n)) return null;
    return Math.round(n * 10) / 10;
}

function parseAnime(riga, generi) {
    if (typeof riga?.is_anime === 'boolean') return riga.is_anime;
    if (typeof riga?.is_anime === 'number') return riga.is_anime === 1;
    if (typeof riga?.anime === 'boolean') return riga.anime;
    const lang = String(riga?.original_language || riga?.originalLanguage || '').toLowerCase();
    const haAnimazione = generi.some(g => g.toLowerCase() === 'animation' || g.toLowerCase() === 'animazione');
    if (lang === 'ja' && haAnimazione) return true;
    return false;
}

function estraiMetaSeme(riga) {
    if (!riga || typeof riga !== 'object') {
        return { titolo: null, generi: [], anno: null, voto: null, anime: false, trovato: false };
    }
    const generi = parseGeneri(riga);
    return {
        titolo: riga.title || riga.name || riga.original_title || riga.original_name || null,
        generi,
        anno: parseAnno(riga),
        voto: parseVoto(riga),
        anime: parseAnime(riga, generi),
        trovato: true
    };
}

/**
 * Legge in batch i metadati Tier 1 (da indice DuckDB, nessuna chiamata TMDB) con cache in
 * memoria (TTL 5 min, max 2000 chiavi, invalidata se cambia `indice.identita()`).
 *
 * @param {Iterable<string>} chiavi chiavi canoniche `movie:<id>` / `tv:<id>`
 * @returns {Promise<Map<string, {titolo: string|null, generi: string[], anno: number|null, voto: number|null, anime: boolean, trovato: boolean}>>}
 */
async function leggiMetaSemiBatch(chiavi) {
    const indice = caricaIndice();
    const identitaCorrente = (indice && typeof indice.identita === 'function')
        ? JSON.stringify(indice.identita() || null)
        : null;
    if (identitaCorrente !== cacheMetaIdentita) {
        cacheMetaSemi.clear();
        cacheMetaIdentita = identitaCorrente;
    }

    const uniche = [...new Set([...(chiavi || [])].filter(eChiaveTipizzata))];
    const risultato = new Map();
    const adesso = Date.now();
    const mancanti = [];

    for (const chiave of uniche) {
        const cached = cacheMetaSemi.get(chiave);
        if (cached && adesso - cached.ts < META_CACHE_TTL_MS) {
            risultato.set(chiave, cached.meta);
        } else {
            mancanti.push(chiave);
        }
    }

    if (mancanti.length > 0 && indice) {
        // Batch (handoff v8 §10): due query DuckDB per tutte le chiavi mancanti invece di una
        // per chiave. Se l'indice non espone `getByIds` (mock vecchi) si ricade su `getById`.
        const righePerChiave = new Map();
        if (typeof indice.getByIds === 'function') {
            try {
                const mappa = await indice.getByIds(mancanti.map(chiave => ({
                    id: tmdbIdDaChiave(chiave),
                    type: chiave.startsWith('tv:') ? 'tv' : 'movie'
                })));
                for (const chiave of mancanti) {
                    const table = chiave.startsWith('tv:') ? 'tv' : 'movies';
                    righePerChiave.set(chiave, mappa.get(`${table}:${tmdbIdDaChiave(chiave)}`) || null);
                }
            } catch (_err) { /* si ricade sotto */ }
        }
        await Promise.all(mancanti.map(async chiave => {
            let riga = righePerChiave.has(chiave) ? righePerChiave.get(chiave) : undefined;
            if (riga === undefined) {
                const tipoIndice = chiave.startsWith('tv:') ? 'tv' : 'movie';
                try {
                    riga = await indice.getById(tmdbIdDaChiave(chiave), tipoIndice);
                } catch (_err) {
                    riga = null;
                }
            }
            const meta = estraiMetaSeme(riga);
            if (cacheMetaSemi.size >= META_CACHE_MAX) {
                const primaChiave = cacheMetaSemi.keys().next().value;
                if (primaChiave !== undefined) cacheMetaSemi.delete(primaChiave);
            }
            cacheMetaSemi.set(chiave, { meta, ts: Date.now() });
            risultato.set(chiave, meta);
        }));
    } else if (mancanti.length > 0) {
        for (const chiave of mancanti) {
            risultato.set(chiave, estraiMetaSeme(null));
        }
    }

    return risultato;
}

async function leggiIgnoratiArricchiti({ userId, profilo }) {
    if (typeof library.leggiRegoleSemi !== 'function') return [];
    let regole;
    try {
        regole = await library.leggiRegoleSemi({ userId, profileId: profilo?.id });
    } catch (_err) {
        return [];
    }
    const ignorati = Array.isArray(regole?.ignorati) ? regole.ignorati : [];
    if (ignorati.length === 0) return [];
    const metaMappa = await leggiMetaSemiBatch(ignorati.map(i => i.chiave));
    return ignorati.map(item => {
        const meta = metaMappa.get(item.chiave);
        return {
            chiave: item.chiave,
            titolo: meta?.titolo || null,
            motivo: item.motivo || null,
            il: item.il || null
        };
    });
}

/**
 * POST /api/agent/v1/semi/dettagli — lookup batch di metadati Tier 1 (max 100 chiavi).
 */
async function leggiDettagliSemi({ chiavi } = {}) {
    if (!Array.isArray(chiavi)) {
        throw richiestaNonValida('chiavi deve essere un array di stringhe (movie:<id> o tv:<id>).');
    }
    if (chiavi.length > BATCH_DETTAGLI_MAX) {
        throw richiestaNonValida(`Massimo ${BATCH_DETTAGLI_MAX} chiavi per richiesta.`);
    }
    const normalizzate = [];
    for (const raw of chiavi) {
        if (!eChiaveTipizzata(raw)) {
            throw richiestaNonValida(`Chiave non valida: ${raw}. Formato atteso movie:<id> o tv:<id>.`);
        }
        normalizzate.push(raw);
    }
    const metaMappa = await leggiMetaSemiBatch(normalizzate);
    const dettagli = normalizzate.map(chiave => {
        const meta = metaMappa.get(chiave) || estraiMetaSeme(null);
        return {
            chiave,
            tmdbId: tmdbIdDaChiave(chiave),
            medium: mediumDaChiave(chiave),
            titolo: meta.titolo,
            generi: meta.generi,
            anno: meta.anno,
            voto: meta.voto,
            anime: meta.anime,
            trovato: meta.trovato
        };
    });
    return { dettagli };
}

/** La home corrente del profilo (documento unico), oppure `null` se non esiste. */
async function leggiHome(owner, profilo) {
    return HomeCompilata.findOne({ owner, profilo }).lean();
}

/** La home servibile: solo se è stata compilata (`compilataIl` non nullo). */
function homeViva(doc) {
    return doc && doc.compilataIl ? doc : null;
}

/**
 * Quanti segnali sono arrivati DOPO l'istante dato. I segnali si leggono dalla porta della
 * libreria (la storia è sua): nessun accesso a modelli di altri domini da qui.
 */
async function contaSegnaliDopo({ userId, profilo, istante }) {
    try {
        const docs = await library.cronologiaDi({ userId, profileId: profilo.id });
        const soglia = new Date(istante).getTime();
        if (!Number.isFinite(soglia)) return 0;
        const getTs = typeof library.getSeedTimestamp === 'function'
            ? library.getSeedTimestamp
            : (v) => {
                const t = v instanceof Date ? v.getTime() : Date.parse(String(v));
                return Number.isFinite(t) ? t : 0;
            };
        let quanti = 0;
        for (const doc of Array.isArray(docs) ? docs : []) {
            const segnali = Array.isArray(doc?.signals) ? doc.signals : null;
            if (segnali && segnali.length > 0) {
                for (const segnale of segnali) {
                    let at = getTs(segnale?.at);
                    if (!at && typeof segnale?.daysAgo === 'number') {
                        at = Date.now() - segnale.daysAgo * 86400000;
                    }
                    if (at > soglia) quanti += 1;
                }
            } else {
                const at = getTs(doc?.lastWatchedAt, doc?.createdAt);
                if (at > soglia) quanti += 1;
            }
        }
        return quanti;
    } catch (_err) {
        return 0;
    }
}

/**
 * GET /state — la forma esatta del ticket 09: profilo, conteggi semi per segnale più
 * forte, righe della home corrente, cura in atto, ultimo tentativo di compilazione,
 * segnali dopo. Nessuno storico: la home è un documento solo (handoff v7).
 */
async function leggiStato({ userId, profileId, timings = false } = {}) {
    const inizio = Date.now();
    const { profilo } = await risolviProfiloDiAccount({ userId, profileId });
    const chiave = chiaveCacheLettura('state', userId, profilo.id);
    const cached = cacheStato.get(chiave);
    if (cached && Date.now() - cached.ts < LETTURE_TTL_MS) {
        // Anche con timings=1 la chiamata calda è servita dalla cache (handoff v9 §4):
        // timings dichiara il cache-hit invece di ricalcolare tutto.
        return timings ? { ...cached.valore, timings: { cache: 'hit', totaleMs: 0 } } : cached.valore;
    }
    const tProfilo = Date.now();
    const [curaDoc, doc] = await Promise.all([
        Cura.findOne({ owner: userId, profilo: profilo.id }).lean(),
        leggiHome(userId, profilo.id)
    ]);
    const viva = homeViva(doc);
    const tMongo = Date.now();

    // risoluzioniSospette rilegge la libreria e arricchisce sull'indice: memoizzata a parte
    // (60 s), è la voce più pesante dello stato e cambia solo quando cambia la libreria.
    const chiaveRis = chiaveCacheLettura('ris', userId, profilo.id);
    let risoluzioniSospette;
    const risCached = cacheRisoluzioni.get(chiaveRis);
    if (risCached && Date.now() - risCached.ts < RISOLUZIONI_TTL_MS) {
        risoluzioniSospette = risCached.valore;
    } else {
        risoluzioniSospette = typeof library.risoluzioniSospette === 'function'
            ? await Promise.resolve(library.risoluzioniSospette({ userId, profileId: profilo.id })).catch(() => [])
            : [];
        if (cacheRisoluzioni.size >= 200) cacheRisoluzioni.clear();
        cacheRisoluzioni.set(chiaveRis, { ts: Date.now(), valore: risoluzioniSospette });
    }

    const [mappaSemi, ignorati] = await Promise.all([
        raccoltaSemi({ userId, profilo }),
        leggiIgnoratiArricchiti({ userId, profilo })
    ]);
    const tLetture = Date.now();
    const conteggi = conteggiSemi(mappaSemi);

    const nascosteCura = new Set(Array.isArray(curaDoc?.nascoste) ? curaDoc.nascoste.map(String) : []);
    const haCura = Boolean(curaDoc);
    const righeVive = (Array.isArray(viva?.righe) ? viva.righe : [])
        .filter(r => r && !(haCura ? nascosteCura.has(String(r.rowId)) : Boolean(r.nascosta)));
    const righe = righeVive
        .slice()
        .sort((a, b) => (Number(a.ordine) || 0) - (Number(b.ordine) || 0))
        .map(r => ({
            rowId: r.rowId,
            nome: r.nome,
            ordine: Number(r.ordine) || 0,
            origine: r.origine,
            semi: Array.isArray(r.semi) ? r.semi.length : 0,
            stato: r.stato === 'spenta' ? 'spenta' : 'accesa'
        }));

    // `compilata` parla dell'ULTIMO TENTATIVO: se è fallito la home corrente resta quella
    // buona di prima, ma `/state` lo dice (`esito: 'errore'` + `errore`).
    let compilata = null;
    if (doc && (doc.compilataIl || doc.ultimoTentativo?.il)) {
        const tentativo = doc.ultimoTentativo || {};
        const esitoTentativo = tentativo.esito === 'errore' ? 'errore' : 'ok';
        compilata = {
            il: isoData(tentativo.il || doc.compilataIl),
            durataMs: Number(tentativo.durataMs ?? doc.durataMs) || 0,
            esito: esitoTentativo
        };
        if (esitoTentativo === 'errore' && tentativo.errore) {
            compilata.errore = {
                code: tentativo.errore.code,
                message: tentativo.errore.message
            };
        }
    }

    const risoluzioni = Array.isArray(risoluzioniSospette) ? risoluzioniSospette : [];
    const risposta = {
        versioni: versioniDi({ living: doc }),
        profilo: {
            id: profilo.id,
            nome: profilo.nome,
            tipo: profilo.tipo,
            attivo: Boolean(profilo.attivo)
        },
        semi: conteggi,
        ignorati,
        // risoluzioniSospette resta completa (con gravita per voce); errori è il
        // sottoinsieme che richiede davvero intervento (handoff v8 §8).
        risoluzioniSospette: risoluzioni,
        errori: risoluzioni.filter(r => r && r.richiedeIntervento === true),
        righe,
        cura: {
            versione: Number(curaDoc?.versione) || 0,
            operazioni: Array.isArray(curaDoc?.operazioni) ? curaDoc.operazioni.length : 0,
            aggiornataIl: isoData(curaDoc?.aggiornataIl)
        },
        compilata,
        segnaliDopo: viva ? await contaSegnaliDopo({ userId, profilo, istante: viva.compilataIl }) : 0,
        ...(timings ? {
            timings: {
                cache: 'miss',
                totaleMs: Date.now() - inizio,
                profiloMs: tProfilo - inizio,
                mongoMs: tMongo - tProfilo,
                lettureMs: tLetture - tMongo,
                fineMs: Date.now() - tLetture
            }
        } : {})
    };
    const { timings: _scartati, ...daCache } = risposta;
    if (cacheStato.size >= 200) cacheStato.clear();
    cacheStato.set(chiave, { ts: Date.now(), valore: daCache });
    return risposta;
}

/**
 * GET /seeds — i semi del profilo con peso, data e provenienza (`agent` | `stremio` |
 * `manuale`), dal segnale più forte; il titolo (e con `dettagli=1` anche `generi`, `anno`,
 * `voto`, `anime`) si legge dall'indice esistente tramite cache in memoria.
 * Espone anche `ignorati: [{ chiave, titolo?, motivo?, il }]`.
 */
async function leggiSemi({ userId, profileId, dettagli = false } = {}) {
    const { profilo } = await risolviProfiloDiAccount({ userId, profileId });
    const chiave = chiaveCacheLettura(`seeds${dettagli ? 'D' : ''}`, userId, profilo.id);
    const cached = cacheSemi.get(chiave);
    if (cached && Date.now() - cached.ts < LETTURE_TTL_MS) return cached.valore;
    const [doc, mappaSemi, ignorati] = await Promise.all([
        leggiHome(userId, profilo.id),
        raccoltaSemi({ userId, profilo }),
        leggiIgnoratiArricchiti({ userId, profilo })
    ]);

    const voci = [...mappaSemi.values()].sort((a, b) => {
        const forza = (library.PRECEDENZA_SEGNALE[b.tipo] ?? 0) - (library.PRECEDENZA_SEGNALE[a.tipo] ?? 0);
        if (forza !== 0) return forza;
        if (b.peso !== a.peso) return b.peso - a.peso;
        return (b.at || 0) - (a.at || 0);
    });

    const chiavi = voci.map(voce => voce.chiave || chiaveDaMedium(voce.medium, voce.tmdbId));
    const metaMappa = await leggiMetaSemiBatch(chiavi);

    const semi = voci.map((voce, idx) => {
        const chiave = chiavi[idx];
        const meta = metaMappa.get(chiave) || estraiMetaSeme(null);
        const base = {
            tmdbId: voce.tmdbId,
            medium: voce.medium,
            chiave,
            titolo: meta.titolo,
            tipo: voce.tipo,
            sorgente: voce.sorgente,
            peso: Math.round(Number(voce.peso) * 10000) / 10000,
            at: voce.at ? isoData(voce.at) : null
        };
        if (dettagli) {
            base.generi = meta.generi;
            base.anno = meta.anno;
            base.voto = meta.voto;
            base.anime = meta.anime;
        }
        return base;
    });

    const risposta = {
        versioni: versioniDi({ living: doc }),
        semi,
        ignorati
    };
    if (cacheSemi.size >= 200) cacheSemi.clear();
    cacheSemi.set(chiave, { ts: Date.now(), valore: risposta });
    return risposta;
}

/**
 * GET /rows — le righe della home corrente con i titoli dentro, nell'ordine dato.
 * Senza home compilata: lista vuota, nessun errore.
 * Con `dettagli=1`, aggiunge `semiDettagli` su ogni riga usando la cache condivisa
 * (così un seme presente in più righe si legge dall'indice una volta sola).
 */
async function leggiRighe({ userId, profileId, dettagli = false, includiNascoste = false } = {}) {
    const { profilo } = await risolviProfiloDiAccount({ userId, profileId });
    const [curaDoc, doc] = await Promise.all([
        Cura.findOne({ owner: userId, profilo: profilo.id }).lean(),
        leggiHome(userId, profilo.id)
    ]);
    const viva = homeViva(doc);
    const nascosteCura = new Set(Array.isArray(curaDoc?.nascoste) ? curaDoc.nascoste.map(String) : []);
    const haCura = Boolean(curaDoc);
    const eNascosta = (r) => (haCura ? nascosteCura.has(String(r.rowId)) : Boolean(r?.nascosta));
    const righe = (Array.isArray(viva?.righe) ? viva.righe : [])
        .filter(r => r && (includiNascoste === true || !eNascosta(r)))
        .slice()
        .sort((a, b) => (Number(a.ordine) || 0) - (Number(b.ordine) || 0))
        .map(riga => {
            const pubblica = rigaPubblica(riga);
            pubblica.anteprimabile = Array.isArray(pubblica.titoli) && pubblica.titoli.length > 0;
            if (includiNascoste === true && eNascosta(riga)) pubblica.nascosta = true;
            return pubblica;
        });

    if (dettagli && righe.length > 0) {
        const tutteChiavi = [];
        for (const riga of righe) {
            for (const chiave of (Array.isArray(riga.semiChiavi) ? riga.semiChiavi : [])) {
                tutteChiavi.push(chiave);
            }
            for (const titolo of (Array.isArray(riga.titoli) ? riga.titoli : [])) {
                const chiave = chiaveTitolo(titolo, riga.medium);
                if (chiave && eChiaveTipizzata(chiave)) tutteChiavi.push(chiave);
            }
        }
        const metaMappa = await leggiMetaSemiBatch(tutteChiavi);
        for (const riga of righe) {
            const chiaviRiga = Array.isArray(riga.semiChiavi) ? riga.semiChiavi : [];
            riga.semiDettagli = chiaviRiga.map(chiave => {
                const meta = metaMappa.get(chiave) || estraiMetaSeme(null);
                return {
                    chiave,
                    tmdbId: tmdbIdDaChiave(chiave),
                    medium: mediumDaChiave(chiave),
                    titolo: meta.titolo,
                    generi: meta.generi,
                    anno: meta.anno,
                    voto: meta.voto,
                    anime: meta.anime
                };
            });
            const titoliRiga = Array.isArray(riga.titoli) ? riga.titoli : [];
            riga.titoliTotale = titoliRiga.length;
            riga.titoliDettagli = titoliRiga.map(t => {
                const chiave = chiaveTitolo(t, riga.medium);
                if (!chiave || !eChiaveTipizzata(chiave)) {
                    return {
                        chiave: null,
                        tmdbId: null,
                        medium: null,
                        titolo: t?.titolo ?? t?.title ?? t?.name ?? null,
                        anno: null,
                        generi: [],
                        voto: null,
                        anime: false
                    };
                }
                const meta = metaMappa.get(chiave) || estraiMetaSeme(null);
                return {
                    chiave,
                    tmdbId: tmdbIdDaChiave(chiave),
                    medium: mediumDaChiave(chiave),
                    titolo: meta.titolo ?? t?.titolo ?? t?.title ?? t?.name ?? null,
                    anno: meta.anno,
                    generi: meta.generi,
                    voto: meta.voto,
                    anime: meta.anime
                };
            });
        }
    }

    return {
        versioni: versioniDi({ living: viva }),
        righe
    };
}

module.exports = {
    svuotaCacheLetture,
    leggiStato,
    leggiSemi,
    leggiRighe,
    leggiDettagliSemi,
    leggiMetaSemiBatch,
    svuotaCacheMetaSemi,
    contaSegnaliDopo,
    BATCH_DETTAGLI_MAX
};
