/**
 * src/stremio/libreriaStremio.js
 *
 * La libreria Stremio alla fonte (Datastore `libraryItem`) — handoff v6 §2: lettura
 * sanificata con la stessa diagnostica della libreria YACA (`doppio-prefisso`,
 * `tipo-incoerente`, `titolo-ambiguo`, `id-non-risolto`, …), correzione di un item
 * (medium/tmdbId), rimozione con tombstone (`removed: true` e date valide: Stremio e
 * StremThru crashano con date mancanti), riparazione di date/durate/season/episode,
 * snapshot/ripristino e `datastoreMeta`.
 *
 * **Perché passa da qui e non da `PROFILO /libreria`.** `/api/profilo/libreria` resta la
 * vista di prodotto; questa è la fonte/riparazione: scrive in Stremio con `DatastorePut`
 * (mai cancellazione fisica), sempre dopo uno snapshot e senza toccare item non citati.
 */
const api = require('./accountApi');
const { ErroreStremio } = api;
const snapshotStore = require('./snapshotStremio');
const { leggiEpochLetture } = require('../cache/epochLetture');
const { accountDi } = require('../configurazione');
const {
    normalizzaVoceLibreria,
    applicaOverrideLibreria,
    arricchisciConTipoIncoerente,
    rilevaTitoliAmbigui
} = require('../library/diagnostica');
const { leggiStatoStremio, eVisioneCompletata } = require('../library/stremioState');

const COLLECTION = 'libraryItem';
const CHUNK_DATSTORE = 100;

function erroreNonValido(message) {
    return new ErroreStremio('richiesta_non_valida', message, { status: 400 });
}

function erroreNonTrovato(message) {
    return new ErroreStremio('non_trovato', message, { status: 404 });
}

function clone(valore) {
    return valore === undefined || valore === null ? valore : JSON.parse(JSON.stringify(valore));
}

/** Data ISO valida, oppure `null`. Stremio/StremThru non accettano date mancanti o corrotte. */
function isoValida(valore) {
    if (!valore) return null;
    const d = valore instanceof Date ? valore : new Date(valore);
    return Number.isNaN(d.getTime()) ? null : d.toISOString();
}

function classificaStato(item) {
    if (item?.removed === true) return 'removed';
    if (eVisioneCompletata(item)) return 'watched';
    return 'inLibrary';
}

async function regoleDelProfilo({ userId, profileId }) {
    if (!userId || !profileId) return { ignorati: [], overrides: [] };
    try {
        const { leggiRegoleSemi } = require('../library');
        const regole = await leggiRegoleSemi({ userId, profileId });
        return {
            ignorati: Array.isArray(regole?.ignorati) ? regole.ignorati : [],
            overrides: Array.isArray(regole?.overrides) ? regole.overrides : []
        };
    } catch (_err) {
        return { ignorati: [], overrides: [] };
    }
}

function chiaveIgnorata(chiave) {
    return String(chiave || '').trim().toLowerCase();
}

/**
 * Costruisce le voci normalizzate (diagnostica compresa) a partire dagli item grezzi.
 * Restituisce anche la mappa `itemId -> voce` per le ricerche per chiave canonica.
 */
async function costruisciVoci(items, { userId = null, profileId = null } = {}) {
    const grezzi = (Array.isArray(items) ? items : []).filter(it => it && typeof it === 'object' && String(it._id || '').trim());
    const voci = grezzi.map(item => {
        const voce = normalizzaVoceLibreria(item, item._id);
        return {
            ...voce,
            _grezzo: item,
            state: classificaStato(item),
            visione: riassuntoVisione(item),
            _ctime: isoValida(item._ctime),
            _mtime: isoValida(item._mtime),
            removed: item.removed === true
        };
    });

    // Titoli ambigui: stessa regola dell'ingest, calcolata sull'intera lista.
    try {
        const ambigui = rilevaTitoliAmbigui(voci.map(v => ({
            itemId: v.itemId,
            type: v.type,
            name: v.name,
            year: v.year,
            tmdbId: v.tmdbId,
            removed: v.removed
        })));
        for (const v of voci) {
            const ris = ambigui.get(String(v.itemId));
            if (ris && ris.ok === false && ris.motivo === 'titolo-ambiguo' && v.risoluzione?.ok) {
                v.risoluzione = { ok: false, motivo: ris.motivo, alternative: ris.alternative || [] };
            }
        }
    } catch (_err) {}

    await arricchisciConTipoIncoerente(voci);

    const regole = await regoleDelProfilo({ userId, profileId });
    const conOverride = applicaOverrideLibreria(voci, regole.overrides);
    const ignorati = new Set(regole.ignorati.map(r => chiaveIgnorata(r?.chiave)).filter(Boolean));
    return conOverride.map(v => ({
        ...v,
        ignorato: ignorati.has(chiaveIgnorata(v.itemId)) || ignorati.has(chiaveIgnorata(v.rawItemId || v._id))
    }));
}

function riassuntoVisione(item) {
    const stato = leggiStatoStremio(item);
    return {
        timesWatched: stato.timesWatched,
        flaggedWatched: stato.flaggedWatched,
        lastWatched: stato.lastWatched ? stato.lastWatched.toISOString() : null,
        watched: stato.watched
    };
}

/** Vista sanificata di una voce (nessun URL, nessun token: gli item non ne contengono). */
function formaSanificata(voce) {
    return {
        _id: voce._id,
        chiave: voce.itemId,
        idStremio: voce._grezzo?._id ?? null,
        type: voce.type ?? null,
        name: voce.name ?? null,
        year: voce.year ?? null,
        state: voce.state,
        removed: voce.removed === true,
        _ctime: voce._ctime,
        _mtime: voce._mtime,
        tmdbId: voce.tmdbId ?? null,
        medium: voce.medium ?? null,
        fonte: voce.fonte,
        risoluzione: voce.risoluzione || { ok: true },
        ignorato: voce.ignorato === true,
        visione: voce.visione,
        ...(voce.override ? { override: voce.override } : {}),
        ...(voce.rawItemId ? { rawItemId: voce.rawItemId } : {})
    };
}

async function leggiGrezzi(authKey) {
    const items = await api.leggiDatastore(authKey, COLLECTION);
    return Array.isArray(items) ? items.filter(i => i && typeof i === 'object' && String(i._id || '').trim()) : [];
}

/**
 * Conteggi della diagnostica. `sospetti`, `orfani` e `perMotivo` guardano **solo gli item
 * attivi**: un tombstone (`removed: true`) non è una cosa da correggere — resta contato in
 * `tombstones`. Senza questa distinzione, sull'account reale (161 tombstones su 240, quasi
 * tutti con id IMDb/kitsu) i "sospetti" (180) superavano gli attivi (79).
 */
function contaDiagnostica(voci) {
    const perMotivo = {};
    let attivi = 0;
    let tombstones = 0;
    let sospetti = 0;
    let orfani = 0;
    for (const v of voci) {
        if (v.removed) {
            tombstones += 1;
            continue;
        }
        attivi += 1;
        const sospetta = v.risoluzione?.ok === false;
        if (sospetta || v.ignorato) sospetti += 1;
        if (sospetta) {
            const motivo = v.risoluzione.motivo || 'altro';
            perMotivo[motivo] = (perMotivo[motivo] || 0) + 1;
            if (['id-non-risolto', 'kitsu-senza-mappa', 'imdb-non-mappato'].includes(motivo)) orfani += 1;
        }
    }
    return { totale: voci.length, attivi, tombstones, sospetti, orfani, perMotivo };
}

// Cache breve delle voci arricchite (handoff v9 §4): 240 item con 161 tombstones costavano
// 0,9-2,6 s a ogni lettura. TTL 20 s e chiave con l'epoch delle scritture (le correzioni,
// rimozioni e riparazioni passano dalle rotte agente non-GET che incrementano l'epoch).
const VOCI_TTL_MS = 20 * 1000;
const cacheVociLibreria = new Map();

function chiaveCacheVoci(userId, profileId) {
    return userId + '::' + (profileId || '') + '::' + leggiEpochLetture();
}

async function vociConCache({ userId, authKey, profileId = null }) {
    const chiave = chiaveCacheVoci(userId, profileId);
    const cached = cacheVociLibreria.get(chiave);
    if (cached && Date.now() - cached.ts < VOCI_TTL_MS) return cached.valore;
    const items = await leggiGrezzi(authKey);
    const voci = await costruisciVoci(items, { userId, profileId });
    if (cacheVociLibreria.size >= 100) cacheVociLibreria.clear();
    cacheVociLibreria.set(chiave, { ts: Date.now(), valore: voci });
    return voci;
}

/** Svuota la cache delle voci (test/scritture). */
function svuotaCacheVociLibreria() {
    cacheVociLibreria.clear();
}

async function elencaLibreria({ userId, authKey, profileId = null, soloSospetti = false, limit = 100, offset = 0 }) {
    const voci = await vociConCache({ userId, authKey, profileId });
    const filtrate = soloSospetti === true
        ? voci.filter(v => v.removed !== true && (v.risoluzione?.ok === false || v.ignorato === true))
        : voci;

    const lim = Math.min(Math.max(Number(limit) || 100, 1), 500);
    const off = Math.max(Number(offset) || 0, 0);
    return {
        totale: filtrate.length,
        totaleAccount: voci.length,
        limit: lim,
        offset: off,
        items: filtrate.slice(off, off + lim).map(formaSanificata)
    };
}

async function diagnosticaLibreria({ userId, authKey, profileId = null }) {
    const voci = await vociConCache({ userId, authKey, profileId });
    return contaDiagnostica(voci);
}

function trovaVoce(voci, chiave) {
    const k = String(chiave || '').trim();
    if (!k) return null;
    const kl = k.toLowerCase();
    return voci.find(v => String(v._id) === k
        || String(v.itemId).toLowerCase() === kl
        || String(v._grezzo?._id ?? '') === k
        || String(v.rawItemId ?? '').toLowerCase() === kl) || null;
}

async function indicePerTitolo(tmdbId, mediumStremio) {
    try {
        const indice = require('../indice');
        if (!indice || typeof indice.getById !== 'function') return null;
        const riga = await indice.getById(tmdbId, mediumStremio === 'movie' ? 'movie' : 'tv');
        if (!riga) return null;
        const nome = riga.title || riga.name || riga.original_title || riga.original_name || null;
        const data = riga.release_date || riga.first_air_date || null;
        const anno = typeof data === 'string' && /^\d{4}/.test(data) ? data.slice(0, 4) : (riga.year ? String(riga.year) : null);
        return { nome, anno };
    } catch (_err) {
        return null;
    }
}

function normalizzaMediumStremio(valore) {
    if (valore === undefined || valore === null || valore === '') return null;
    const m = String(valore).trim().toLowerCase();
    if (m === 'movie') return 'movie';
    if (m === 'tv' || m === 'series') return 'series';
    return undefined;
}

/**
 * Corregge un item (medium e/o tmdbId) scrivendo l'item corretto in Stremio con
 * `DatastorePut`: se l'identificativo cambia, il vecchio `_id` diventa un tombstone con
 * date valide. Aggiorna anche la mappatura locale YACA quando il documento esiste.
 */
async function correggiItem({ userId, authKey, chiave, medium, tmdbId, profileId = null, motivo = null }) {
    const mediumRichiesto = normalizzaMediumStremio(medium);
    if (mediumRichiesto === undefined) {
        throw erroreNonValido('medium non valido: ammessi movie, series.');
    }
    let tmdbRichiesto = null;
    if (tmdbId !== undefined && tmdbId !== null && tmdbId !== '') {
        const num = Number(tmdbId);
        if (!Number.isInteger(num) || num <= 0) {
            throw erroreNonValido('tmdbId non valido: serve un intero positivo.');
        }
        tmdbRichiesto = num;
    }

    const items = await leggiGrezzi(authKey);
    const voci = await costruisciVoci(items, { userId, profileId });
    const voce = trovaVoce(voci, chiave);
    if (!voce) throw erroreNonTrovato(`Nessun item di libreria Stremio con chiave ${chiave}.`);

    const rawId = String(voce._grezzo._id);
    const medioFinale = mediumRichiesto || (voce.medium === 'movie' ? 'movie' : 'series');
    const tmdbFinale = tmdbRichiesto || voce.tmdbId;
    if (!tmdbFinale) {
        throw erroreNonValido('tmdbId mancante: indicare `tmdbId` per correggere un item senza id TMDB.');
    }

    const tipoStremioFinale = medioFinale === 'movie' ? 'movie' : 'series';
    const chiaveFinale = `${medioFinale === 'movie' ? 'movie' : 'tv'}:${tmdbFinale}`;
    const daChiave = voce.itemId;

    if (chiaveFinale === voce.itemId && String(voce._grezzo.type || '') === tipoStremioFinale && voce.removed !== true) {
        return { success: true, invariato: true, da: daChiave, a: chiaveFinale, snapshot: null };
    }

    const adesso = new Date().toISOString();
    const ctimeValido = isoValida(voce._grezzo._ctime) || isoValida(voce._grezzo._mtime) || adesso;
    const cambioTmdb = tmdbFinale !== voce.tmdbId;
    const nuovoId = (!cambioTmdb && /^tmdb:/i.test(rawId)) ? rawId : `tmdb:${tmdbFinale}`;

    let meta = null;
    if (cambioTmdb || String(voce._grezzo.name || '') === '') {
        meta = await indicePerTitolo(tmdbFinale, tipoStremioFinale);
    }
    const corretto = {
        ...clone(voce._grezzo),
        _id: nuovoId,
        type: tipoStremioFinale,
        name: meta?.nome || voce._grezzo.name || '',
        year: meta?.anno || voce._grezzo.year || null,
        _ctime: ctimeValido,
        _mtime: adesso,
        removed: false
    };

    const changes = [corretto];
    if (nuovoId !== rawId) {
        changes.push({
            ...clone(voce._grezzo),
            _id: rawId,
            removed: true,
            _ctime: ctimeValido,
            _mtime: adesso
        });
    }

    const snapshot = await snapshotStore.creaSnapshot({
        owner: userId,
        tipo: 'libreria',
        causa: `correggi-item:${daChiave}->${chiaveFinale}`,
        riepilogo: riepilogoLibreria(items),
        dati: { items: clone(items) }
    });
    await api.scriviDatastore(authKey, COLLECTION, changes);

    await aggiornaMappaturaLocale({ userId, rawId, voce, nuovoId, tipoStremioFinale, tmdbFinale, nome: corretto.name, anno: corretto.year });

    return {
        success: true,
        da: daChiave,
        a: chiaveFinale,
        stremio: { daId: rawId, aId: nuovoId },
        ...(motivo ? { motivo: String(motivo) } : {}),
        snapshot
    };
}

async function aggiornaMappaturaLocale({ userId, rawId, voce, nuovoId, tipoStremioFinale, tmdbFinale, nome, anno }) {
    try {
        const account = await accountDi(userId);
        if (!account?.addonUuid) return;
        const lib = require('../library');
        let locale = await lib.trovaItemLibreria({ addonUuid: account.addonUuid, itemId: rawId });
        if (!locale) {
            locale = await lib.trovaItemLibreriaCanonico({ addonUuid: account.addonUuid, itemId: voce.itemId });
        }
        if (!locale) return;
        locale.itemId = nuovoId;
        locale.type = tipoStremioFinale === 'movie' ? 'movie' : 'series';
        locale.tmdbId = tmdbFinale;
        if (nome) locale.name = nome;
        if (anno) locale.year = anno;
        locale.removed = false;
        locale.risoluzione = { ok: true };
        locale._mtime = new Date();
        if (typeof locale.save === 'function') await locale.save();
    } catch (err) {
        console.warn('[StremioLibreria] Aggiornamento mappatura locale fallito:', err.message);
    }
}

function riepilogoLibreria(items) {
    const elenco = Array.isArray(items) ? items : [];
    return {
        totale: elenco.length,
        tombstones: elenco.filter(i => i?.removed === true).length
    };
}

/** Rimozione di un item da Stremio: tombstone (`removed: true`) con date valide, mai delete fisico. */
async function rimuoviItem({ userId, authKey, chiave, profileId = null, dryRun = false }) {
    const items = await leggiGrezzi(authKey);
    const voci = await costruisciVoci(items, { userId, profileId });
    const voce = trovaVoce(voci, chiave);
    if (!voce) throw erroreNonTrovato(`Nessun item di libreria Stremio con chiave ${chiave}.`);

    const rawId = String(voce._grezzo._id);
    const adesso = new Date().toISOString();
    const ctimeValido = isoValida(voce._grezzo._ctime) || isoValida(voce._grezzo._mtime) || adesso;
    const tombstone = {
        ...clone(voce._grezzo),
        _id: rawId,
        removed: true,
        _ctime: ctimeValido,
        _mtime: adesso
    };
    const anteprima = {
        chiave: voce.itemId,
        id: rawId,
        name: voce._grezzo.name || null,
        type: voce._grezzo.type || null,
        year: voce._grezzo.year || null,
        azione: 'tombstone',
        removed: true
    };

    if (dryRun === true) {
        return { dryRun: true, anteprima };
    }

    const snapshot = await snapshotStore.creaSnapshot({
        owner: userId,
        tipo: 'libreria',
        causa: `rimuovi-item:${voce.itemId}`,
        riepilogo: riepilogoLibreria(items),
        dati: { items: clone(items) }
    });
    await api.scriviDatastore(authKey, COLLECTION, [tombstone]);

    // Coerenza YACA: soft-delete locale + esclusione come seme per il profilo.
    try {
        const account = await accountDi(userId);
        if (account?.addonUuid) {
            const lib = require('../library');
            if (typeof lib.marcaRimossoLibreria === 'function') {
                await lib.marcaRimossoLibreria({ addonUuid: account.addonUuid, itemId: rawId });
            }
        }
    } catch (_err) {}
    if (profileId && voce.tmdbId && voce.medium) {
        try {
            const { ignoraSeme } = require('../library');
            await ignoraSeme({
                userId,
                profileId: String(profileId),
                chiave: voce.itemId,
                motivo: 'rimosso-da-libreria-stremio'
            });
        } catch (_err) {}
    }

    return {
        success: true,
        rimosso: true,
        chiave: voce.itemId,
        id: rawId,
        snapshot
    };
}

/** Ripara date mancanti, `removed` senza date, durata/season/episode non validi. */
function calcolaRiparazioni(items) {
    const modifiche = [];
    const changes = [];
    const nonRiparabili = [];
    const adesso = new Date().toISOString();

    for (const item of items) {
        const id = String(item?._id || '').trim();
        if (!id) continue;
        const copia = clone(item);
        const campi = [];

        const ctime = isoValida(item._ctime);
        const mtime = isoValida(item._mtime);
        if (!ctime) {
            copia._ctime = mtime || adesso;
            campi.push('_ctime');
        }
        if (!mtime) {
            copia._mtime = ctime || adesso;
            campi.push('_mtime');
        }

        if (item.removed === true && !ctime && !mtime) {
            // Tombstone senza alcuna data: ora entrambe sono valorizzate sopra.
            if (!campi.includes('_ctime')) campi.push('_ctime');
            if (!campi.includes('_mtime')) campi.push('_mtime');
        }

        if (copia.duration !== undefined && copia.duration !== null) {
            const d = Number(copia.duration);
            if (!Number.isFinite(d) || d <= 0) {
                delete copia.duration;
                campi.push('duration');
            }
        }

        if (item.state && typeof item.state === 'object') {
            const stato = { ...copia.state };
            let statoCambiato = false;
            for (const campo of ['season', 'episode']) {
                if (stato[campo] !== undefined && stato[campo] !== null) {
                    const n = Number(stato[campo]);
                    if (!Number.isInteger(n) || n < 0) {
                        stato[campo] = 1;
                        statoCambiato = true;
                        campi.push(`state.${campo}`);
                    }
                }
            }
            if (stato.timeOffset !== undefined && stato.timeOffset !== null) {
                const n = Number(stato.timeOffset);
                if (!Number.isFinite(n) || n < 0) {
                    stato.timeOffset = 0;
                    statoCambiato = true;
                    campi.push('state.timeOffset');
                }
            }
            if (stato.timeAsPercentage !== undefined && stato.timeAsPercentage !== null) {
                const n = Number(stato.timeAsPercentage);
                if (!Number.isFinite(n) || n < 0 || n > 100) {
                    stato.timeAsPercentage = 0;
                    statoCambiato = true;
                    campi.push('state.timeAsPercentage');
                }
            }
            if (statoCambiato) copia.state = stato;
        }

        if (campi.length > 0) {
            modifiche.push({ id, campi });
            changes.push(copia);
        }
    }
    return { modifiche, changes, nonRiparabili };
}

async function riparaLibreria({ userId, authKey, dryRun = false }) {
    const items = await leggiGrezzi(authKey);
    const { modifiche, changes, nonRiparabili } = calcolaRiparazioni(items);

    if (dryRun === true) {
        return {
            dryRun: true,
            totale: items.length,
            riparabili: modifiche.length,
            modifiche,
            nonRiparabili
        };
    }
    if (changes.length === 0) {
        return { success: true, totale: items.length, riparabili: 0, modifiche: [], snapshot: null };
    }

    const snapshot = await snapshotStore.creaSnapshot({
        owner: userId,
        tipo: 'libreria',
        causa: 'ripara-libreria',
        riepilogo: riepilogoLibreria(items),
        dati: { items: clone(items) }
    });
    for (let i = 0; i < changes.length; i += CHUNK_DATSTORE) {
        await api.scriviDatastore(authKey, COLLECTION, changes.slice(i, i + CHUNK_DATSTORE));
    }
    return {
        success: true,
        totale: items.length,
        riparabili: modifiche.length,
        modifiche,
        snapshot
    };
}

const ANNO_MIN_SANO = 2000;
const CAMPI_MTIME = ['mtime', 'modified', 'lastModified', 'updatedAt', '_mtime', 'time'];

/**
 * Numero → millisecondi, riconoscendo l'unità dalla grandezza (ns/µs/ms/s).
 * Un numero che non sta in nessun intervallo plausibile è `null`, mai una data inventata.
 */
function msDaNumero(n) {
    if (!Number.isFinite(n) || n <= 0) return null;
    if (n > 1e17) return n / 1e6;   // nanosecondi
    if (n > 1e14) return n / 1e3;   // microsecondi
    if (n > 1e11) return n;         // millisecondi
    if (n > 1e8) return n * 1000;   // secondi
    return null;
}

/** Solo date plausibili (2000 .. anno prossimo): una data nel 9965 è un valore frainteso. */
function dataSana(ms) {
    if (!Number.isFinite(ms)) return null;
    const d = new Date(ms);
    if (Number.isNaN(d.getTime())) return null;
    const anno = d.getUTCFullYear();
    if (anno < ANNO_MIN_SANO || anno > new Date().getUTCFullYear() + 1) return null;
    return d.toISOString();
}

/**
 * Candidati data dentro la risposta di `datastoreMeta`. La forma reale (verificata il
 * 25/12/2026) è un array di tuple `[id, mtimeMs]`; si accettano anche `{ mtime|modified|… }`,
 * numeri/stringhe isolate. Le stringhe non-ISO (es. un id `"9965"`) si scartano: `new Date`
 * le leggerebbe come anni.
 */
function candidatiMtime(valore, profondita = 0) {
    if (valore === null || valore === undefined || profondita > 3) return [];
    if (typeof valore === 'number') return [valore];
    if (typeof valore === 'string') {
        if (/^\d{4}-\d{2}-\d{2}T/.test(valore)) return [valore];
        if (/^\d+$/.test(valore.trim())) return [Number(valore.trim())];
        return [];
    }
    if (Array.isArray(valore)) {
        if (valore.length === 2) {
            const secondo = valore[1];
            if (typeof secondo === 'number' || (typeof secondo === 'string' && /^\d+$/.test(secondo.trim()))) {
                return [typeof secondo === 'number' ? secondo : Number(secondo.trim())];
            }
        }
        return valore.flatMap(v => candidatiMtime(v, profondita + 1));
    }
    if (typeof valore === 'object') {
        return CAMPI_MTIME
            .filter(campo => valore[campo] !== undefined)
            .flatMap(campo => candidatiMtime(valore[campo], profondita + 1));
    }
    return [];
}

function msDaValore(valore) {
    if (typeof valore === 'number') return msDaNumero(valore);
    if (typeof valore === 'string') {
        const d = new Date(valore);
        return Number.isNaN(d.getTime()) ? null : d.getTime();
    }
    return null;
}

/** Data più recente plausibile fra i candidati, in ISO 8601 valido, oppure `null`. */
function estraiMtime(meta) {
    let massimo = null;
    for (const candidato of candidatiMtime(meta)) {
        const iso = dataSana(msDaValore(candidato));
        if (iso && (!massimo || iso > massimo)) massimo = iso;
    }
    return massimo;
}

/** `datastoreMeta` + ultimo sync YACA: dice se la libreria è cambiata senza rileggerla. */
async function metaLibreria({ userId, authKey }) {
    const meta = await api.metaDatastore(authKey, COLLECTION);
    const mtime = estraiMtime(meta);
    let ultimoSync = null;
    try {
        const account = await accountDi(userId);
        if (account?.addonUuid) {
            const AddonConfig = require('../models/AddonConfig');
            const doc = await AddonConfig.findOne({ uuid: account.addonUuid }).lean();
            ultimoSync = isoValida(doc?.config?.lastStremioSync);
        }
    } catch (_err) {}
    return {
        mtime,
        ultimoSync,
        cambiata: mtime && ultimoSync ? new Date(mtime).getTime() > new Date(ultimoSync).getTime() : null
    };
}

// --- Snapshot ------------------------------------------------------------

async function creaSnapshotLibreria({ userId, authKey, causa = 'manuale' }) {
    const items = await leggiGrezzi(authKey);
    return snapshotStore.creaSnapshot({
        owner: userId,
        tipo: 'libreria',
        causa,
        riepilogo: riepilogoLibreria(items),
        dati: { items: clone(items) }
    });
}

async function elencaSnapshotLibreria({ userId, limit = 20 }) {
    return snapshotStore.elencaSnapshot({ owner: userId, tipo: 'libreria', limit });
}

async function ripristinaSnapshotLibreria({ userId, authKey, snapshotId }) {
    const snapshot = await snapshotStore.leggiSnapshot({ owner: userId, id: snapshotId });
    if (!snapshot || snapshot.tipo !== 'libreria') throw erroreNonTrovato(`Snapshot non trovato: ${snapshotId}.`);
    const items = snapshot?.dati?.items;
    if (!Array.isArray(items)) {
        throw erroreNonValido('Lo snapshot non contiene una libreria ripristinabile.');
    }

    let correnti;
    try {
        correnti = await leggiGrezzi(authKey);
    } catch (_err) {
        correnti = [];
    }
    await snapshotStore.creaSnapshot({
        owner: userId,
        tipo: 'libreria',
        causa: `pre-ripristino:${snapshotId}`,
        riepilogo: riepilogoLibreria(correnti),
        dati: { items: clone(correnti) }
    });

    const adesso = new Date().toISOString();
    const idsSnapshot = new Set(items.map(i => String(i?._id || '')).filter(Boolean));
    const changes = items.map(i => clone(i));
    let rimossi = 0;
    for (const corrente of correnti) {
        const id = String(corrente?._id || '');
        if (!id || idsSnapshot.has(id) || corrente.removed === true) continue;
        changes.push({
            ...clone(corrente),
            removed: true,
            _ctime: isoValida(corrente._ctime) || adesso,
            _mtime: adesso
        });
        rimossi += 1;
    }

    for (let i = 0; i < changes.length; i += CHUNK_DATSTORE) {
        await api.scriviDatastore(authKey, COLLECTION, changes.slice(i, i + CHUNK_DATSTORE));
    }
    return {
        success: true,
        ripristinato: snapshotId,
        totale: items.length,
        rimossi
    };
}

module.exports = {
    COLLECTION,
    svuotaCacheVociLibreria,
    isoValida,
    estraiMtime,
    elencaLibreria,
    diagnosticaLibreria,
    correggiItem,
    rimuoviItem,
    calcolaRiparazioni,
    riparaLibreria,
    metaLibreria,
    creaSnapshotLibreria,
    elencaSnapshotLibreria,
    ripristinaSnapshotLibreria
};
