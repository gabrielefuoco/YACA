/**
 * src/cura/semi.js
 *
 * I semi del profilo letti dalla PORTA DELLA LIBRERIA (`src/library`), mai da una query
 * diretta: la libreria è l'unica proprietaria dei fatti di visione. Qui si uniscono i due
 * medium (film e serie) in una mappa sola per il profilo, con il segnale più forte che
 * vince (come fa il peso del seme).
 *
 * I titoli si chiedono all'indice esistente (`indice.getById`), non con SQL nuovo a DuckDB:
 * la regola del ticket 21 è che la lettura non inventa un secondo modo di leggere l'indice.
 */
const library = require('../library');
const { nonDisponibile, richiestaNonValida } = require('./errori');

// La forza dei tipi di seme è quella dei segnali: si legge dalla libreria, che ne è la
// proprietaria (`PRECEDENZA_SEGNALE`, ticket 22), invece di riscriverne una copia.

/**
 * Inserisce (o fonde con la precedenza del segnale più forte) una voce nella mappa `uniti`.
 */
function inserisciOFondiSeme(uniti, candidato) {
    const chiave = candidato.chiave;
    const esistente = uniti.get(chiave);
    if (!esistente) {
        uniti.set(chiave, candidato);
        return;
    }
    const forzaNuovo = library.PRECEDENZA_SEGNALE[candidato.tipo] ?? 0;
    const forzaEsistente = library.PRECEDENZA_SEGNALE[esistente.tipo] ?? 0;
    let vinceIlNuovo = false;
    if (forzaNuovo !== forzaEsistente) {
        vinceIlNuovo = forzaNuovo > forzaEsistente;
    } else if (candidato.peso !== esistente.peso) {
        vinceIlNuovo = candidato.peso > esistente.peso;
    } else if ((candidato.at || 0) !== (esistente.at || 0)) {
        vinceIlNuovo = (candidato.at || 0) > (esistente.at || 0);
    }
    const mediumVincente = vinceIlNuovo ? candidato.medium : esistente.medium;
    uniti.set(chiave, {
        ...esistente,
        peso: Math.max(esistente.peso, candidato.peso),
        tipo: vinceIlNuovo ? candidato.tipo : esistente.tipo,
        sorgente: vinceIlNuovo ? candidato.sorgente : esistente.sorgente,
        at: Math.max(esistente.at || 0, candidato.at || 0) || null,
        plays: Math.max(Number(esistente.plays) || 0, Number(candidato.plays) || 0) || 1,
        medium: mediumVincente,
        chiave: chiaveDaMedium(mediumVincente, candidato.tmdbId)
    });
}

/**
 * Unisce i semi dei due medium in una mappa per chiave canonica (`movie:<id>` / `tv:<id>`).
 * Lo stesso tmdbId presente sia come film sia come serie resta due semi distinti (ticket 10):
 * WatchHistory li tiene già separati per medium (ticket 06).
 *
 * Applica poi le regole per profilo della libreria (ticket 04 handoff-v4):
 * - prima gli `override` (es. `tv:12477` -> `movie:12477`), così un item Stremio risolto
 *   sul medium sbagliato si corregge senza alterare la cronologia raw;
 * - poi gli `ignorati`, che escludono il seme da `/seeds`, `/state`, righe e motore.
 *
 * @param {{userId: string, profilo: {id: string, leve?: object}}} params
 * @returns {Promise<Map<string, {tmdbId: number, peso: number, tipo: string,
 *   sorgente: 'agent'|'stremio'|'manuale', at: number|null, medium: 'movie'|'series',
 *   chiave: string, plays: number}>>}
 */
async function raccoltaSemi({ userId, profilo }) {
    const uniti = new Map();
    const isolaSemi = Boolean(profilo?.leve?.isolaSemi);

    // Le due letture (film e serie) sono indipendenti: in parallelo, non una dopo l'altra
    // (handoff v8 §10: `/seeds` e `/state` pagavano due giri di libreria in serie).
    const esiti = await Promise.all(['movie', 'series'].map(async (medium) => {
        try {
            // `profileId` esplicito: la storia è per profilo (ticket 05).
            return [medium, await library.semiDi({
                userId,
                profileId: profilo?.id,
                medium,
                isolaSemi
            })];
        } catch (_err) {
            return [medium, null];
        }
    }));

    for (const [medium, esito] of esiti) {
        if (!esito) continue;

        const seeds = esito.seeds instanceof Map ? esito.seeds : new Map(Object.entries(esito.seeds || {}));
        const tipi = esito.tipi instanceof Map ? esito.tipi : new Map(Object.entries(esito.tipi || {}));
        // La sorgente del segnale più forte (ticket 22), con lo stesso ripiego del tipo per
        // i chiamanti che non la dichiarano: `manuale` = provenienza non riconosciuta.
        const sorgenti = esito.sorgenti instanceof Map
            ? esito.sorgenti
            : new Map(Object.entries(esito.sorgenti || {}));
        const ultimaVisione = esito.ultimaVisione instanceof Map ? esito.ultimaVisione : new Map();
        const plays = esito.plays instanceof Map ? esito.plays : new Map();

        for (const [idGrezzo, pesoGrezzo] of seeds.entries()) {
            const tmdbId = Number(idGrezzo);
            if (!Number.isFinite(tmdbId) || tmdbId <= 0) continue;
            // La libreria restituisce le mappe per tmdbId (numerico o stringa): la chiave
            // canonica si usa solo nella mappa unita, così film e serie non si fondono.
            const chiaveNumerica = String(tmdbId);
            const chiave = chiaveDaMedium(medium, tmdbId);
            const tipo = tipi.get(idGrezzo) ?? tipi.get(tmdbId) ?? tipi.get(chiaveNumerica) ?? 'watched';
            const sorgente = sorgenti.get(idGrezzo)
                ?? sorgenti.get(tmdbId)
                ?? sorgenti.get(chiaveNumerica)
                ?? library.etichettaSorgente(null);
            const peso = Number(pesoGrezzo) || 0;
            const atGrezzo = ultimaVisione.get(idGrezzo) ?? ultimaVisione.get(tmdbId) ?? ultimaVisione.get(chiaveNumerica);
            const at = Number(atGrezzo) > 0 ? Number(atGrezzo) : null;
            const nPlays = Number(plays.get(idGrezzo) ?? plays.get(tmdbId) ?? plays.get(chiaveNumerica) ?? 1);

            inserisciOFondiSeme(uniti, {
                tmdbId,
                peso,
                tipo,
                sorgente,
                at,
                medium,
                chiave,
                plays: Number.isFinite(nPlays) && nPlays >= 0 ? nPlays : 1
            });
        }
    }

    if (typeof library.leggiRegoleSemi === 'function') {
        let regole = { ignorati: [], overrides: [] };
        try {
            regole = await library.leggiRegoleSemi({ userId, profileId: profilo?.id }) || regole;
        } catch (_err) {
            regole = { ignorati: [], overrides: [] };
        }

        for (const regola of Array.isArray(regole.overrides) ? regole.overrides : []) {
            const da = regola?.da;
            const a = regola?.a;
            if (!eChiaveTipizzata(da) || !eChiaveTipizzata(a) || !uniti.has(da)) continue;
            const originale = uniti.get(da);
            uniti.delete(da);
            const targetId = tmdbIdDaChiave(a);
            const targetMedium = mediumDaChiave(a);
            if (!Number.isFinite(targetId) || targetId <= 0) continue;
            inserisciOFondiSeme(uniti, {
                ...originale,
                tmdbId: targetId,
                medium: targetMedium,
                chiave: a
            });
        }

        for (const regola of Array.isArray(regole.ignorati) ? regole.ignorati : []) {
            if (regola?.chiave) uniti.delete(regola.chiave);
        }
    }

    return uniti;
}

/**
 * I conteggi compatti per `/state`: ogni seme conta per il suo segnale più forte, non per
 * la somma dei segnali (ticket 09).
 */
function conteggiSemi(mappaSemi) {
    const conteggi = { totale: 0, loved: 0, liked: 0, watched: 0, libreria: 0 };
    for (const voce of mappaSemi.values()) {
        conteggi.totale += 1;
        if (voce.tipo === 'loved') conteggi.loved += 1;
        else if (voce.tipo === 'liked') conteggi.liked += 1;
        else if (voce.tipo === 'library') conteggi.libreria += 1;
        else conteggi.watched += 1;
    }
    return conteggi;
}

/** La chiave di canone di un seme: `movie:<id>` oppure `tv:<id>`. */
function chiaveDaMedium(medium, tmdbId) {
    const prefisso = (medium === 'series' || medium === 'tv') ? 'tv' : 'movie';
    return `${prefisso}:${Number(tmdbId)}`;
}

const CHIAVE_TIPIZZATA_RE = /^(movie|tv):(\d+)$/;

function eChiaveTipizzata(valore) {
    return typeof valore === 'string' && CHIAVE_TIPIZZATA_RE.test(valore);
}

function etichettaMedium(medium) {
    return (medium === 'series' || medium === 'tv') ? 'serie' : 'film';
}

function mediumDaChiave(chiave) {
    return String(chiave).startsWith('tv:') ? 'series' : 'movie';
}

function tmdbIdDaChiave(chiave) {
    const numero = Number(String(chiave).split(':')[1]);
    return Number.isFinite(numero) ? numero : null;
}

/**
 * Costruisce la lista `semi` del payload `/scaffali` a partire dalla mappa del profilo.
 * Il tipo viaggia col seme (ticket 17); l'età si dichiara solo se c'è una data vera.
 */
function semiPerMotore(mappaSemi) {
    const now = Date.now();
    const elenco = [];
    for (const voce of mappaSemi.values()) {
        const etaGiorni = voce.at && voce.at > 0
            ? Number(Math.max(0, (now - voce.at) / 86400000).toFixed(2))
            : null;
        elenco.push({
            key: chiaveDaMedium(voce.medium, voce.tmdbId),
            tmdbId: voce.tmdbId,
            medium: voce.medium,
            plays: Number.isFinite(voce.plays) && voce.plays >= 0 ? voce.plays : 1,
            tipo: voce.tipo,
            ...(etaGiorni === null ? {} : { eta_giorni: etaGiorni })
        });
    }
    return elenco;
}

function indicaChiaviProfiloPerTmdb(chiaviProfilo) {
    const perTmdb = new Map();
    if (!chiaviProfilo) return perTmdb;
    const voci = chiaviProfilo instanceof Map ? chiaviProfilo.keys() : chiaviProfilo;
    for (const raw of voci) {
        if (!eChiaveTipizzata(raw)) continue;
        const tmdbId = tmdbIdDaChiave(raw);
        if (!Number.isFinite(tmdbId) || tmdbId <= 0) continue;
        let set = perTmdb.get(tmdbId);
        if (!set) {
            set = new Set();
            perTmdb.set(tmdbId, set);
        }
        set.add(raw);
    }
    return perTmdb;
}

/**
 * Risolve i riferimenti ai semi (numeri tmdbId oppure chiavi tipizzate `movie:<id>`/`tv:<id>`)
 * contro le chiavi note del profilo e l'indice esistente.
 *
 * Precedenza per un seme numerico:
 * 1. unico seme del profilo con quel tmdbId ⇒ quella chiave;
 * 2. entrambi i medium nel profilo ⇒ 400 «Seme ambiguo»;
 * 3. altrimenti indice `movie` poi `tv`;
 * 4. altrimenti 400 «Seme sconosciuto».
 *
 * Per un seme tipizzato si verifica SOLO il medium dichiarato, senza ripiego sull'altro.
 *
 * @param {Iterable<string|number>} riferimenti
 * @param {Map<string, object>|Iterable<string>|null} [chiaviProfilo]
 * @param {{semiTollerati?: Set<string>|null}} [opzioni]
 *   Semi tipizzati che si stanno rimuovendo da una riga viva che li contiene già:
 *   se non risolvono nell'indice (es. seme risolto sul medium sbagliato), si accettano
 *   per permettere la pulizia invece di bloccare con «Seme sconosciuto».
 * @returns {Promise<{mappa: Map<string, {tmdbId: number, medium: 'movie'|'series', key: string}>,
 *   chiaviNumeriche: Map<number, string>}>}
 */
async function risolviRiferimentiSemi(riferimenti, chiaviProfilo = null, { semiTollerati = null } = {}) {
    const tipizzati = new Set();
    const numerici = new Set();
    for (const raw of riferimenti || []) {
        if (eChiaveTipizzata(raw)) {
            tipizzati.add(raw);
        } else {
            const n = Number(raw);
            if (Number.isFinite(n) && n > 0) numerici.add(n);
        }
    }

    const mappa = new Map();
    const chiaviNumeriche = new Map();
    if (tipizzati.size === 0 && numerici.size === 0) {
        return { mappa, chiaviNumeriche };
    }

    const perTmdb = indicaChiaviProfiloPerTmdb(chiaviProfilo);

    // Per i numerici risolti direttamente dal profilo non serve interrogare l'indice.
    const numericiDaIndice = [];
    for (const tmdbId of numerici) {
        const candidate = perTmdb.get(tmdbId);
        if (candidate && candidate.size === 1) {
            const chiave = [...candidate][0];
            mappa.set(chiave, { tmdbId, medium: mediumDaChiave(chiave), key: chiave });
            chiaviNumeriche.set(tmdbId, chiave);
        } else if (candidate && candidate.size >= 2) {
            const ordinate = [...candidate].sort();
            throw richiestaNonValida(
                `Seme ambiguo: ${tmdbId} è sia ${ordinate[0]} sia ${ordinate[1]}; usa la chiave tipizzata (${ordinate[1]}).`
            );
        } else {
            numericiDaIndice.push(tmdbId);
        }
    }

    if (tipizzati.size === 0 && numericiDaIndice.length === 0) {
        return { mappa, chiaviNumeriche };
    }

    let indice;
    try {
        indice = require('../indice');
    } catch (_err) {
        throw nonDisponibile("L'indice non è disponibile per validare i semi.");
    }
    if (!indice || typeof indice.getById !== 'function') {
        throw nonDisponibile("L'indice non è disponibile per validare i semi.");
    }

    for (const chiave of tipizzati) {
        const [prefisso, idStr] = chiave.split(':');
        const tmdbId = Number(idStr);
        let trovato;
        try {
            trovato = await indice.getById(tmdbId, prefisso);
        } catch (_err) {
            throw nonDisponibile("L'indice non è disponibile per validare i semi.");
        }
        if (!trovato) {
            if (semiTollerati && semiTollerati.has(chiave)) {
                mappa.set(chiave, { tmdbId, medium: mediumDaChiave(chiave), key: chiave });
                continue;
            }
            throw richiestaNonValida(
                `Seme sconosciuto: ${chiave} non esiste nell'indice come ${etichettaMedium(prefisso)}.`
            );
        }
        mappa.set(chiave, { tmdbId, medium: mediumDaChiave(chiave), key: chiave });
    }

    for (const tmdbId of numericiDaIndice) {
        let rigaFilm;
        let rigaSerie;
        try {
            rigaFilm = await indice.getById(tmdbId, 'movie');
            if (!rigaFilm) rigaSerie = await indice.getById(tmdbId, 'tv');
        } catch (_err) {
            throw nonDisponibile("L'indice non è disponibile per validare i semi.");
        }
        if (rigaFilm) {
            const chiave = `movie:${tmdbId}`;
            mappa.set(chiave, { tmdbId, medium: 'movie', key: chiave });
            chiaviNumeriche.set(tmdbId, chiave);
        } else if (rigaSerie) {
            const chiave = `tv:${tmdbId}`;
            mappa.set(chiave, { tmdbId, medium: 'series', key: chiave });
            chiaviNumeriche.set(tmdbId, chiave);
        } else {
            throw richiestaNonValida(`Seme sconosciuto: ${tmdbId} non esiste nell'indice.`);
        }
    }

    return { mappa, chiaviNumeriche };
}

/** Wrapper che restituisce solo la mappa per chiave canonica. */
async function risolviSemiDaIndice(riferimenti, chiaviProfilo = null) {
    const { mappa } = await risolviRiferimentiSemi(riferimenti, chiaviProfilo);
    return mappa;
}

/**
 * Arricchisce la mappa dei semi con le chiavi già salvate nelle righe della home corrente,
 * indicizzate per CHIAVE CANONICA (`movie:<id>` / `tv:<id>`) per evitare collisioni quando
 * lo stesso tmdbId esiste sia come film sia come serie.
 */
function mappaSemiDaRighe(righe) {
    const mappa = new Map();
    for (const riga of Array.isArray(righe) ? righe : []) {
        const semi = Array.isArray(riga?.semi) ? riga.semi : [];
        const chiavi = Array.isArray(riga?.semiChiavi) ? riga.semiChiavi : [];
        for (let i = 0; i < semi.length; i += 1) {
            const tmdbId = Number(semi[i]);
            if (!Number.isFinite(tmdbId) || tmdbId <= 0) continue;
            const chiave = chiavi[i] || chiaveDaMedium(riga.medium, tmdbId);
            mappa.set(chiave, {
                tmdbId,
                medium: mediumDaChiave(chiave),
                key: chiave
            });
        }
    }
    return mappa;
}

/**
 * Individua i semi tipizzati presenti in `riga.semiMotore.togli` che compaiono davvero
 * nella riga viva indicata e non vengono aggiunti altrove nella stessa cura.
 * Serve a rimuovere un seme rotto (es. Watchmen risolto come `movie:79788`) anche se
 * non risolve nell'indice.
 */
function semiRimozioneTollerati(operazioni, righeVive) {
    const righePerId = new Map((Array.isArray(righeVive) ? righeVive : [])
        .filter(r => r && r.rowId)
        .map(r => [String(r.rowId), r]));
    const usatiPerAggiunta = new Set();
    const candidati = new Set();

    for (const op of Array.isArray(operazioni) ? operazioni : []) {
        if (!op || typeof op !== 'object') continue;
        if (op.op === 'riga.aggiungi' || op.op === 'riga.separa') {
            for (const s of op.semi || []) usatiPerAggiunta.add(String(s));
        } else if (op.op === 'riga.semi' || op.op === 'riga.semiMotore') {
            for (const s of op.aggiungi || []) usatiPerAggiunta.add(String(s));
            if (op.op === 'riga.semiMotore') {
                const riga = righePerId.get(String(op.rowId));
                if (!riga) continue;
                const semiRiga = new Set(Array.isArray(riga.semiChiavi) && riga.semiChiavi.length > 0
                    ? riga.semiChiavi
                    : (Array.isArray(riga.semi) ? riga.semi.map(id => chiaveDaMedium(riga.medium, id)) : []));
                for (const s of op.togli || []) {
                    if (eChiaveTipizzata(s) && semiRiga.has(s)) {
                        candidati.add(s);
                    }
                }
            }
        } else if (op.op === 'riga.sposta' && op.seme !== undefined) {
            usatiPerAggiunta.add(String(op.seme));
        }
    }

    const tollerati = new Set();
    for (const c of candidati) {
        if (!usatiPerAggiunta.has(c)) tollerati.add(c);
    }
    return tollerati;
}

module.exports = {
    raccoltaSemi,
    conteggiSemi,
    chiaveDaMedium,
    eChiaveTipizzata,
    etichettaMedium,
    mediumDaChiave,
    tmdbIdDaChiave,
    semiPerMotore,
    risolviRiferimentiSemi,
    risolviSemiDaIndice,
    mappaSemiDaRighe,
    semiRimozioneTollerati
};
