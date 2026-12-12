/**
 * stremioState.js
 *
 * SORGENTE UNICA dello stato di visione che Stremio dichiara su un elemento di
 * libreria (`UserLibraryItem.state`).
 *
 * Stremio scrive le visioni DENTRO `state`
 * (`{ timesWatched, lastWatched, watched, flaggedWatched, overallTimeWatched, … }`),
 * non al primo livello del documento. Chi legge `item.timesWatched` non trova mai
 * niente: nella libreria di produzione `timesWatched` al primo livello è 0 su 235
 * item, mentre `state.timesWatched > 0` su 49. Per questo la lettura dello stato
 * sta qui, in un posto solo, e i campi di primo livello restano solo un fallback
 * per i documenti scritti da versioni vecchie del sync.
 *
 * Distinzione dichiarata, perché i due predicati servono a due cose diverse:
 *  - `eVisioneCompletata`: riproduzione completata (`state.timesWatched > 0`) o
 *    marcatura manuale (`state.flaggedWatched === 1`). È la regola di «rimuovi i
 *    titoli visti», che deve proteggere le serie in corso: Stremio alza
 *    `timesWatched` solo a serie completata, quindi guardare una puntata non basta.
 *  - `eVisioneStremio`: come sopra, più `state.watched` valorizzato (Stremio ha
 *    registrato una puntata vista di quel titolo). È la regola dei semi: una
 *    puntata di una serie è comunque una visione, e un titolo che stai guardando
 *    non deve sparire dal profilo.
 *
 * Nessuna data viene inventata: se Stremio non dichiara `state.lastWatched`, la
 * data è `null`.
 */

/** Visione completata o marcata a mano: la regola stretta (serie in corso protette). */
function eVisioneCompletata(item) {
    const stato = leggiStatoStremio(item);
    if (stato.timesWatched !== null && stato.timesWatched > 0) return true;
    return stato.flaggedWatched === 1;
}

/**
 * Il titolo è stato visto per Stremio: riproduzione completata, marcatura manuale
 * o almeno una puntata registrata in `state.watched`.
 *
 * @param {object} item elemento di libreria (con `state`)
 * @returns {boolean}
 */
function eVisioneStremio(item) {
    if (eVisioneCompletata(item)) return true;
    return leggiStatoStremio(item).watched !== null;
}

/**
 * Legge lo stato di visione con fallback ai campi di primo livello.
 *
 * @param {object} item elemento di libreria Stremio
 * @returns {{timesWatched: number|null, flaggedWatched: number|null, lastWatched: Date|null, watched: string|null}}
 */
function leggiStatoStremio(item) {
    const stato = item && typeof item.state === 'object' && item.state !== null ? item.state : {};
    const rawData = stato.lastWatched ?? item?.lastWatched ?? null;
    const data = rawData ? new Date(rawData) : null;

    return {
        timesWatched: numero(stato.timesWatched ?? item?.timesWatched),
        flaggedWatched: numero(stato.flaggedWatched ?? item?.flaggedWatched),
        lastWatched: data && !Number.isNaN(data.getTime()) ? data : null,
        watched: stringaNonVuota(stato.watched ?? item?.watched)
    };
}

/**
 * Fonde due stati Stremio senza perdere il fatto di visione: quando la
 * riconciliazione della libreria sceglie quale documento tenere, lo stato del
 * documento scartato non deve portarsi via `timesWatched`/`lastWatched`.
 *
 * @param {object|null} preferito stato del documento che resta
 * @param {object|null} altro stato del documento che viene consolidato
 * @returns {object} stato fuso (nuovo oggetto)
 */
function fondiStatoStremio(preferito, altro) {
    const a = preferito && typeof preferito === 'object' ? preferito : {};
    const b = altro && typeof altro === 'object' ? altro : {};
    const fuso = { ...b, ...a };

    const timesWatched = Math.max(numero(a.timesWatched) || 0, numero(b.timesWatched) || 0);
    if (timesWatched > 0) fuso.timesWatched = timesWatched;
    const flaggedWatched = Math.max(numero(a.flaggedWatched) || 0, numero(b.flaggedWatched) || 0);
    if (flaggedWatched > 0) fuso.flaggedWatched = flaggedWatched;
    const overallTimeWatched = Math.max(numero(a.overallTimeWatched) || 0, numero(b.overallTimeWatched) || 0);
    if (overallTimeWatched > 0) fuso.overallTimeWatched = overallTimeWatched;

    const dataA = a.lastWatched ? new Date(a.lastWatched) : null;
    const dataB = b.lastWatched ? new Date(b.lastWatched) : null;
    const istanteA = dataA && !Number.isNaN(dataA.getTime()) ? dataA.getTime() : 0;
    const istanteB = dataB && !Number.isNaN(dataB.getTime()) ? dataB.getTime() : 0;
    if (istanteA || istanteB) {
        fuso.lastWatched = istanteA >= istanteB ? a.lastWatched : b.lastWatched;
    }

    if (stringaNonVuota(a.watched) === null && stringaNonVuota(b.watched) !== null) {
        fuso.watched = b.watched;
    }
    if (stringaNonVuota(a.video_id) === null && stringaNonVuota(b.video_id) !== null) {
        fuso.video_id = b.video_id;
    }
    return fuso;
}

/** Numero finito, altrimenti `null` (mai 0 al posto di «non dichiarato»). */
function numero(valore) {
    if (valore === null || valore === undefined || valore === '') return null;
    const n = Number(valore);
    return Number.isFinite(n) ? n : null;
}

/** Stringa non vuota ripulita, altrimenti `null`. */
function stringaNonVuota(valore) {
    if (typeof valore !== 'string') return null;
    const s = valore.trim();
    return s.length > 0 ? s : null;
}

module.exports = {
    leggiStatoStremio,
    eVisioneStremio,
    eVisioneCompletata,
    fondiStatoStremio
};
