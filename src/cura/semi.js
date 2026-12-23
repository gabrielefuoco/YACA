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
 * Unisce i semi dei due medium in una mappa per tmdbId.
 *
 * @param {{userId: string, profilo: {id: string, leve?: object}}} params
 * @returns {Promise<Map<string, {tmdbId: number, peso: number, tipo: string,
 *   sorgente: 'agent'|'stremio'|'manuale', at: number|null, medium: 'movie'|'series',
 *   plays: number}>>}
 */
async function raccoltaSemi({ userId, profilo }) {
    const uniti = new Map();
    const isolaSemi = Boolean(profilo?.leve?.isolaSemi);

    for (const medium of ['movie', 'series']) {
        let esito;
        try {
            // `profileId` esplicito: la storia è per profilo (ticket 05).
            esito = await library.semiDi({
                userId,
                profileId: profilo?.id,
                medium,
                isolaSemi
            });
        } catch (_err) {
            esito = null;
        }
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
            const chiave = String(tmdbId);
            const tipo = tipi.get(idGrezzo) ?? tipi.get(tmdbId) ?? tipi.get(chiave) ?? 'watched';
            const sorgente = sorgenti.get(idGrezzo)
                ?? sorgenti.get(tmdbId)
                ?? sorgenti.get(chiave)
                ?? library.etichettaSorgente(null);
            const peso = Number(pesoGrezzo) || 0;
            const atGrezzo = ultimaVisione.get(idGrezzo) ?? ultimaVisione.get(tmdbId) ?? ultimaVisione.get(chiave);
            const at = Number(atGrezzo) > 0 ? Number(atGrezzo) : null;
            const nPlays = Number(plays.get(idGrezzo) ?? plays.get(tmdbId) ?? plays.get(chiave) ?? 1);

            const esistente = uniti.get(chiave);
            if (!esistente) {
                uniti.set(chiave, {
                    tmdbId,
                    peso,
                    tipo,
                    sorgente,
                    at,
                    medium,
                    plays: Number.isFinite(nPlays) && nPlays >= 0 ? nPlays : 1
                });
            } else {
                // Stesso id nei due medium (raro): vince il segnale più forte, il peso maggiore,
                // e la sorgente viaggia col tipo vincente.
                const vinceIlNuovo = (library.PRECEDENZA_SEGNALE[tipo] ?? 0)
                    > (library.PRECEDENZA_SEGNALE[esistente.tipo] ?? 0);
                uniti.set(chiave, {
                    ...esistente,
                    peso: Math.max(esistente.peso, peso),
                    tipo: vinceIlNuovo ? tipo : esistente.tipo,
                    sorgente: vinceIlNuovo ? sorgente : esistente.sorgente,
                    at: Math.max(esistente.at || 0, at || 0) || null
                });
            }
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

/**
 * Risolve i tmdbId esplicitamente nominati dalla cura contro l'indice esistente.
 * Un seme che non esiste né come film né come serie è `richiesta_non_valida`: la cura
 * non può inventare titoli (ticket 12 §3). I semi «di curiosità» sono ammessi qui: basta
 * che esistano nell'indice, non devono stare nella storia.
 *
 * @param {Iterable<string|number>} tmdbIds
 * @returns {Promise<Map<string, {tmdbId: number, medium: 'movie'|'series', key: string}>>}
 */
async function risolviSemiDaIndice(tmdbIds) {
    const richiesti = [...new Set([...tmdbIds].map(Number).filter(n => Number.isFinite(n) && n > 0))];
    const mappa = new Map();
    if (richiesti.length === 0) return mappa;

    let indice;
    try {
        indice = require('../indice');
    } catch (_err) {
        throw nonDisponibile("L'indice non è disponibile per validare i semi.");
    }
    if (!indice || typeof indice.getById !== 'function') {
        throw nonDisponibile("L'indice non è disponibile per validare i semi.");
    }

    for (const tmdbId of richiesti) {
        let rigaFilm;
        let rigaSerie;
        try {
            rigaFilm = await indice.getById(tmdbId, 'movie');
            if (!rigaFilm) rigaSerie = await indice.getById(tmdbId, 'tv');
        } catch (_err) {
            throw nonDisponibile("L'indice non è disponibile per validare i semi.");
        }
        if (rigaFilm) {
            mappa.set(String(tmdbId), { tmdbId, medium: 'movie', key: `movie:${tmdbId}` });
        } else if (rigaSerie) {
            mappa.set(String(tmdbId), { tmdbId, medium: 'series', key: `tv:${tmdbId}` });
        } else {
            throw richiestaNonValida(`Seme sconosciuto: ${tmdbId} non esiste nell'indice.`);
        }
    }
    return mappa;
}

/**
 * Arricchisce la mappa dei semi con le chiavi già salvate nelle righe dell'istantanea viva:
 * le macro lavorano su quelle righe senza dover richiedere l'indice per ogni seme.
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
            mappa.set(String(tmdbId), {
                tmdbId,
                medium: mediumDaChiave(chiave),
                key: chiave
            });
        }
    }
    return mappa;
}

module.exports = {
    raccoltaSemi,
    conteggiSemi,
    chiaveDaMedium,
    mediumDaChiave,
    tmdbIdDaChiave,
    semiPerMotore,
    risolviSemiDaIndice,
    mappaSemiDaRighe
};
