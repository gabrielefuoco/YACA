/**
 * signals.js
 *
 * La porta dei segnali scritti dall'AGENTE (ticket 18).
 *
 * **Perché vive nella libreria.** I segnali sono fatti, e i fatti appartengono alla libreria
 * («la libreria fornisce fatti, il profilo deduce»): nessuna rotta e nessun altro modulo tocca
 * `WatchHistory` da fuori. Qui, e solo qui, esiste l'etichetta `source: 'agent'` e si sa come
 * disfarla.
 *
 * **Perché il segnale si scrive dentro la cronologia e non in una collezione a parte.** La
 * sincronizzazione Stremio non cancella: **fonde** (`ProfileBuilder.syncStremioData`, upsert +
 * `mergeSignalWithPrecedence`). Un segnale accanto agli altri segue la stessa regola del più
 * forte senza doverla riscrivere: `semiDi` legge già i segnali e tiene il tipo più forte.
 *
 * **Le tre regole, in una riga l'una.**
 * 1. Vince il segnale più forte (`PRECEDENZA_SEGNALE`, la stessa scala di
 *    `STREMIO_SIGNAL_PRECEDENCE`): l'agente non scavalca un segnale più forte, e non può
 *    abbassare il proprio.
 * 2. Una sorgente non tocca i segnali di un'altra: una sync Stremio successiva lascia stare
 *    quelli dell'agente, e viceversa.
 * 3. Una data non si inventa: se il chiamante non dà `at`, il segnale resta senza data
 *    (`at: null`), non «adesso».
 */
const { WatchHistory } = require('./models');
const { contestoCronologia } = require('./reader');

const SORGENTE_AGENTE = 'agent';

// I quattro segnali che l'agente può scrivere (ticket 18). `library` no: un'aggiunta in
// watchlist è un fatto di libreria, non un segnale.
const TIPI_SEGNALE_AGENTE = Object.freeze(['loved', 'liked', 'negative', 'watched']);

// Stessa scala di `STREMIO_SIGNAL_PRECEDENCE` (`src/profile/ProfileBuilder.js`): qui è
// rispecchiata perché la libreria non può dipendere dal profilo (che la importa). Se un
// giorno la scala cambia, cambia in due punti — e il test del conflitto cade.
const PRECEDENZA_SEGNALE = Object.freeze({
    loved: 4,
    liked: 3,
    watched: 2,
    library: 1,
    negative: 0
});

const getHistoryModel = () => (WatchHistory.getModel && WatchHistory.getModel()) || WatchHistory;

/** Errore di dominio della porta: il chiamante (rotta) lo traduce in `{ error: { code, message } }`. */
class ErroreSegnale extends Error {
    constructor(code, message) {
        super(message);
        this.name = 'ErroreSegnale';
        this.code = code;
        this.status = code === 'non_trovato' ? 404 : code === 'non_disponibile' ? 500 : 400;
    }
}

function validaTmdbId(tmdbId) {
    const numero = Number(tmdbId);
    if (!Number.isInteger(numero) || numero <= 0) {
        throw new ErroreSegnale('richiesta_non_valida', 'tmdbId non valido: serve un intero positivo.');
    }
    return numero;
}

function validaTipo(tipo) {
    const pulito = typeof tipo === 'string' ? tipo.trim().toLowerCase() : '';
    if (!TIPI_SEGNALE_AGENTE.includes(pulito)) {
        throw new ErroreSegnale('richiesta_non_valida', `tipo non valido: ammessi ${TIPI_SEGNALE_AGENTE.join(', ')}.`);
    }
    return pulito;
}

/**
 * `at` è facoltativo; se c'è deve essere una data vera (ISO 8601 o `Date`).
 * Assente ⇒ `null`: il segnale esiste senza data, e nessuna età viene inventata.
 */
function validaAt(at) {
    if (at === undefined || at === null || at === '') return null;
    if (!(at instanceof Date) && typeof at !== 'string') {
        throw new ErroreSegnale('richiesta_non_valida', 'at non valido: serve una data ISO 8601.');
    }
    const data = at instanceof Date ? at : new Date(at);
    if (Number.isNaN(data.getTime())) {
        throw new ErroreSegnale('richiesta_non_valida', 'at non valido: serve una data ISO 8601.');
    }
    return data;
}

/**
 * Il medium (`movie` | `tv`) di un tmdbId, chiesto all'indice esistente.
 *
 * Perché serve: `semiDi` separa i semi per medium (`doc.type`), e senza il medium giusto un
 * segnale su una serie finirebbe fra i film. Se l'indice non risponde (o non conosce il
 * titolo) si ripiega su `movie`: il fatto resta scritto, il medium si corregge al primo
 * sync che lo dichiara.
 *
 * @param {number} tmdbId
 * @returns {Promise<'movie'|'tv'>}
 */
async function mediumDaIndice(tmdbId) {
    try {
        const indice = require('../indice');
        if (!indice || typeof indice.getById !== 'function') return 'movie';
        if (await indice.getById(tmdbId, 'movie')) return 'movie';
        if (await indice.getById(tmdbId, 'tv')) return 'tv';
    } catch (_err) {}
    return 'movie';
}

/**
 * Unisce il segnale dell'agente a quelli già presenti, con la regola del più forte valida
 * **dentro la stessa sorgente** (identica a `mergeSignalWithPrecedence` di `ProfileBuilder`).
 *
 * @param {Array<object>|undefined} signals segnali già scritti
 * @param {{tipo: string, at: Date|null}} segnale
 * @returns {Array<object>}
 */
function unisciSegnaleAgente(signals, { tipo, at }) {
    const elenco = Array.isArray(signals) ? signals.map(s => ({ ...s })) : [];
    const rango = PRECEDENZA_SEGNALE[tipo] ?? 0;

    const miei = elenco.filter(s => s && s.source === SORGENTE_AGENTE);
    // Un segnale più forte già scritto dall'agente non si abbassa.
    if (miei.some(s => (PRECEDENZA_SEGNALE[s.type] ?? 0) > rango)) return elenco;

    // Lo stesso segnale riscritto aggiorna la data (se ne arriva una) e basta: niente doppioni.
    const uguale = elenco.find(s => s && s.source === SORGENTE_AGENTE && s.type === tipo);
    if (uguale) {
        if (at) uguale.at = at;
        return elenco;
    }

    // Il segnale nuovo promuove: i segnali più deboli della stessa sorgente escono.
    const filtrati = elenco.filter(
        s => !(s && s.source === SORGENTE_AGENTE && (PRECEDENZA_SEGNALE[s.type] ?? 0) < rango)
    );
    filtrati.push({ type: tipo, source: SORGENTE_AGENTE, at: at || null });
    return filtrati;
}

/**
 * Scrive (o promuove) un segnale dell'agente nella cronologia del profilo.
 *
 * @param {{userId: string, profileId?: string, tmdbId: number|string, tipo: string, at?: string|Date}} params
 * @returns {Promise<{profileId: string, tmdbId: number, tipo: string, source: 'agent', at: string|null}>}
 */
async function scriviSegnaleAgente({ userId, profileId, tmdbId, tipo, at } = {}) {
    if (!userId) throw new ErroreSegnale('richiesta_non_valida', "Serve l'account su cui scrivere il segnale.");
    const id = validaTmdbId(tmdbId);
    const tipoPulito = validaTipo(tipo);
    const quando = validaAt(at);

    const HistoryModel = getHistoryModel();
    if (!HistoryModel || typeof HistoryModel.findOne !== 'function') {
        throw new ErroreSegnale('non_disponibile', 'Cronologia non disponibile.');
    }

    const context = contestoCronologia(profileId);
    const filtro = { owner: userId, context, tmdbId: id };
    const esistente = await HistoryModel.findOne(filtro).lean();
    const signals = unisciSegnaleAgente(esistente?.signals, { tipo: tipoPulito, at: quando });

    const set = { signals };
    if (!esistente) {
        // Un documento nuovo nasce con il minimo che lo schema impone: il tipo lo dichiara
        // l'indice, la data di inserimento non è una data di visione (`semiDi` la riconosce
        // perché coincide con `createdAt` e la scarta).
        set.type = await mediumDaIndice(id);
        set.source = SORGENTE_AGENTE;
        set.lastWatchedAt = quando || new Date();
    }
    await HistoryModel.updateOne(filtro, { $set: set }, { upsert: true });

    const scritto = signals.find(s => s && s.source === SORGENTE_AGENTE && s.type === tipoPulito) || null;
    const atScritto = scritto && scritto.at ? new Date(scritto.at).toISOString() : null;
    return { profileId: context, tmdbId: id, tipo: tipoPulito, source: SORGENTE_AGENTE, at: atScritto };
}

/**
 * Toglie il segnale scritto dall'agente, e **solo** quello: i segnali di Stremio restano.
 *
 * Se il documento l'ha creato l'agente e non resta più alcun segnale, si toglie anche il
 * documento: una riga di cronologia senza segnali viene letta come una visione
 * (`semiDi`), e il titolo risorgerebbe come `watched`. Un documento che c'era già (Stremio)
 * invece resta com'era.
 *
 * @param {{userId: string, profileId?: string, tmdbId: number|string, tipo: string}} params
 * @returns {Promise<{profileId: string, tmdbId: number, tipo: string, rimosso: boolean}>}
 */
async function rimuoviSegnaleAgente({ userId, profileId, tmdbId, tipo } = {}) {
    if (!userId) throw new ErroreSegnale('richiesta_non_valida', "Serve l'account su cui rimuovere il segnale.");
    const id = validaTmdbId(tmdbId);
    const tipoPulito = validaTipo(tipo);

    const HistoryModel = getHistoryModel();
    if (!HistoryModel || typeof HistoryModel.findOne !== 'function') {
        throw new ErroreSegnale('non_disponibile', 'Cronologia non disponibile.');
    }

    const context = contestoCronologia(profileId);
    const filtro = { owner: userId, context, tmdbId: id };
    const esito = { profileId: context, tmdbId: id, tipo: tipoPulito, rimosso: false };

    const esistente = await HistoryModel.findOne(filtro).lean();
    if (!esistente) return esito;

    const signals = Array.isArray(esistente.signals) ? esistente.signals : [];
    const restanti = signals.filter(
        s => !(s && s.source === SORGENTE_AGENTE && s.type === tipoPulito)
    );
    if (restanti.length === signals.length) return esito;

    if (restanti.length === 0 && esistente.source === SORGENTE_AGENTE) {
        await HistoryModel.deleteOne(filtro);
    } else {
        await HistoryModel.updateOne(filtro, { $set: { signals: restanti } });
    }
    return { ...esito, rimosso: true };
}

module.exports = {
    SORGENTE_AGENTE,
    TIPI_SEGNALE_AGENTE,
    PRECEDENZA_SEGNALE,
    ErroreSegnale,
    unisciSegnaleAgente,
    scriviSegnaleAgente,
    rimuoviSegnaleAgente
};
