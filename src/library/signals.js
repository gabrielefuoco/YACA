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
 * 1. Vince il segnale più forte (`PRECEDENZA_SEGNALE`, la scala unica dei segnali: la
 *    importa anche `ProfileBuilder`): l'agente non scavalca un segnale più forte, e non può
 *    abbassare il proprio.
 * 2. Una sorgente non tocca i segnali di un'altra: una sync Stremio successiva lascia stare
 *    quelli dell'agente, e viceversa.
 * 3. Una data non si inventa: se il chiamante non dà `at`, il segnale resta senza data
 *    (`at: null`), non «adesso».
 */
const { WatchHistory, ProfileSeedRule } = require('./models');
const { contestoCronologia } = require('./reader');
const { bumpEpochLetture } = require('../cache/epochLetture');

const SORGENTE_AGENTE = 'agent';

// I quattro segnali che l'agente può scrivere (ticket 18). `library` no: un'aggiunta in
// watchlist è un fatto di libreria, non un segnale.
const TIPI_SEGNALE_AGENTE = Object.freeze(['loved', 'liked', 'negative', 'watched']);

// LA SCALA, una sola (ticket 22). La libreria possiede i fatti, quindi possiede anche
// l'ordine di forza dei segnali: `ProfileBuilder` la importa da qui invece di riscriverla.
// Se un giorno la scala cambia, cambia in questo punto e in nessun altro.
const PRECEDENZA_SEGNALE = Object.freeze({
    loved: 4,
    liked: 3,
    watched: 2,
    library: 1,
    negative: 0
});

// Le tre etichette pubbliche di provenienza di un fatto (ticket 22): è il vocabolario
// chiuso che esce dalle letture dell'agente (`/seeds`).
const SORGENTI_PUBBLICHE = Object.freeze({
    agent: 'agent',
    stremio: 'stremio',
    manuale: 'manuale'
});

/**
 * La provenienza di un segnale nella forma pubblica (`agent` | `stremio` | `manuale`).
 *
 * Regola (ticket 22, dove il ticket non diceva altro): `agent` e `stremio` si leggono
 * dall'omonimo `source` scritto dai due percorsi; `manual` (la sync che riceve un array di
 * titoli senza provenienza dichiarata) diventa `manuale`; **tutto il resto** — `source`
 * assente, `'trakt'` di documenti vecchi, valori sconosciuti — è dichiarato `manuale`,
 * perché non viene da nessuno dei due percorsi automatici che il progetto riconosce.
 * Meglio un'etichetta di ripiego vera che attribuire a Stremio un fatto che non è suo.
 *
 * @param {string|null|undefined} source
 * @returns {'agent'|'stremio'|'manuale'}
 */
function etichettaSorgente(source) {
    const pulita = typeof source === 'string' ? source.trim().toLowerCase() : '';
    if (pulita === 'agent') return SORGENTI_PUBBLICHE.agent;
    if (pulita === 'stremio' || pulita.startsWith('stremio')) return SORGENTI_PUBBLICHE.stremio;
    return SORGENTI_PUBBLICHE.manuale;
}

const getHistoryModel = () => (WatchHistory.getModel && WatchHistory.getModel()) || WatchHistory;
const getRuleModel = () => (ProfileSeedRule && ProfileSeedRule.getModel && ProfileSeedRule.getModel()) || ProfileSeedRule;

const CHIAVE_CANONICA_RE = /^(movie|tv):([1-9]\d*)$/;

function validaChiaveCanonica(chiave, nomeCampo = 'chiave') {
    if (typeof chiave !== 'string' || !CHIAVE_CANONICA_RE.test(chiave.trim())) {
        throw new ErroreSegnale(
            'richiesta_non_valida',
            `${nomeCampo} non valida: formato atteso movie:<id> o tv:<id> in minuscolo.`
        );
    }
    return chiave.trim();
}

function validaMotivo(motivo) {
    if (motivo === undefined || motivo === null || motivo === '') return null;
    if (typeof motivo !== 'string') {
        throw new ErroreSegnale('richiesta_non_valida', 'motivo non valido: serve una stringa.');
    }
    const pulito = motivo.trim();
    if (pulito.length > 240) {
        throw new ErroreSegnale('richiesta_non_valida', 'motivo troppo lungo (massimo 240 caratteri).');
    }
    return pulito || null;
}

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
 * Normalizza un campo `medium` esplicito nel tipo di `WatchHistory` (`movie` | `tv`).
 * Assente ⇒ `null`; valore sconosciuto ⇒ 400 `richiesta_non_valida`.
 *
 * @param {string|null|undefined} medium
 * @returns {'movie'|'tv'|null}
 */
function validaMediumEsplicito(medium) {
    if (medium === undefined || medium === null || medium === '') return null;
    if (typeof medium !== 'string') {
        throw new ErroreSegnale('richiesta_non_valida', 'medium non valido: ammessi movie, series.');
    }
    const pulito = medium.trim().toLowerCase();
    if (pulito === 'movie') return 'movie';
    if (pulito === 'series' || pulito === 'tv') return 'tv';
    throw new ErroreSegnale('richiesta_non_valida', 'medium non valido: ammessi movie, series.');
}

/**
 * Estrae `{ id, type }` da `tmdbId` (intero/cifre oppure chiave canonica `movie:<id>`/`tv:<id>`)
 * e dall'eventuale campo `medium` esplicito.
 *
 * Se il chiamante dichiara il medium (via chiave tipizzata o `medium`), quel medium è
 * autoritativo: niente ripiego sull'altro medium. Se entrambi sono presenti e discordano,
 * è 400 `richiesta_non_valida`.
 *
 * @param {number|string} tmdbId
 * @param {string|null|undefined} medium
 * @returns {{id: number, typeEsplicito: 'movie'|'tv'|null}}
 */
function parseSemeSegnale(tmdbId, medium) {
    const mediumDaCampo = validaMediumEsplicito(medium);
    let id = null;
    let mediumDaChiave = null;

    if (typeof tmdbId === 'string') {
        const s = tmdbId.trim();
        if (/^(movie|tv):[1-9]\d*$/.test(s)) {
            const [prefisso, numStr] = s.split(':');
            mediumDaChiave = prefisso === 'tv' ? 'tv' : 'movie';
            id = Number(numStr);
        } else if (/^[1-9]\d*$/.test(s)) {
            id = Number(s);
        } else if (s.includes(':')) {
            throw new ErroreSegnale(
                'richiesta_non_valida',
                `tmdbId non valido (${s}): formato atteso movie:<id> o tv:<id> in minuscolo.`
            );
        } else {
            id = validaTmdbId(tmdbId);
        }
    } else {
        id = validaTmdbId(tmdbId);
    }

    if (!Number.isInteger(id) || id <= 0) {
        throw new ErroreSegnale('richiesta_non_valida', 'tmdbId non valido: serve un intero positivo.');
    }

    if (mediumDaChiave && mediumDaCampo && mediumDaChiave !== mediumDaCampo) {
        throw new ErroreSegnale(
            'richiesta_non_valida',
            `Conflitto tra tmdbId (${tmdbId}) e medium (${medium}).`
        );
    }

    return { id, typeEsplicito: mediumDaChiave || mediumDaCampo };
}

/**
 * Il medium (`movie` | `tv`) di un tmdbId, chiesto all'indice esistente.
 *
 * Perché serve: `WatchHistory` è indicizzata per `{ owner, context, tmdbId, type }` e
 * `semiDi` separa i semi per medium (`doc.type`). Se `typeEsplicito` è dichiarato (chiave
 * tipizzata o campo `medium`), la verifica sull'indice è autoritativa per quel solo medium
 * — nessun ripiego silenzioso sull'altro. Se invece arriva un id numerico nudo, si controllano
 * **entrambi** i medium: se l'id esiste sia come film sia come serie è ambiguo (400), così
 * un segnale non finisce mai sul titolo sbagliato per caso.
 *
 * @param {number} tmdbId
 * @param {'movie'|'tv'|null} [typeEsplicito=null]
 * @returns {Promise<'movie'|'tv'>}
 */
async function mediumDaIndice(tmdbId, typeEsplicito = null) {
    if (typeEsplicito) {
        const etichetta = typeEsplicito === 'tv' ? 'serie' : 'film';
        const chiave = `${typeEsplicito}:${tmdbId}`;
        let indice = null;
        try {
            indice = require('../indice');
        } catch (_err) {
            indice = null;
        }
        if (indice && typeof indice.getById === 'function') {
            const trovato = await indice.getById(tmdbId, typeEsplicito);
            if (!trovato) {
                throw new ErroreSegnale(
                    'richiesta_non_valida',
                    `Seme sconosciuto: ${chiave} non esiste nell'indice come ${etichetta}.`
                );
            }
        }
        return typeEsplicito;
    }

    let indice = null;
    try {
        indice = require('../indice');
    } catch (_err) {
        return 'movie';
    }
    if (!indice || typeof indice.getById !== 'function') return 'movie';

    const trovatoFilm = await indice.getById(tmdbId, 'movie');
    const trovatoSerie = await indice.getById(tmdbId, 'tv');
    if (trovatoFilm && trovatoSerie) {
        throw new ErroreSegnale(
            'richiesta_non_valida',
            `id ambiguo: ${tmdbId} esiste sia come film sia come serie; usa \`tv:${tmdbId}\` o \`movie:${tmdbId}\` (o il campo \`medium\`).`
        );
    }
    if (trovatoSerie) return 'tv';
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
 * @param {{userId: string, profileId?: string, tmdbId: number|string, medium?: string, tipo: string, at?: string|Date}} params
 * @returns {Promise<{profileId: string, tmdbId: number, tipo: string, source: 'agent', at: string|null}>}
 */
async function scriviSegnaleAgente({ userId, profileId, tmdbId, medium, tipo, at } = {}) {
    bumpEpochLetture();
    if (!userId) throw new ErroreSegnale('richiesta_non_valida', "Serve l'account su cui scrivere il segnale.");
    const { id, typeEsplicito } = parseSemeSegnale(tmdbId, medium);
    const tipoPulito = validaTipo(tipo);
    const quando = validaAt(at);

    const HistoryModel = getHistoryModel();
    if (!HistoryModel || typeof HistoryModel.findOne !== 'function') {
        throw new ErroreSegnale('non_disponibile', 'Cronologia non disponibile.');
    }

    // La risoluzione del medium precede lettura e scrittura: se il medium è dichiarato
    // esplicitamente verifica quel solo medium; se è un id numerico nudo rifiuta con 400
    // gli id ambigui presenti sia come film sia come serie.
    const tipoRisolto = await mediumDaIndice(id, typeEsplicito);

    const context = contestoCronologia(profileId);
    const filtro = { owner: userId, context, tmdbId: id, type: tipoRisolto };
    const esistente = await HistoryModel.findOne(filtro).lean();
    const signals = unisciSegnaleAgente(esistente?.signals, { tipo: tipoPulito, at: quando });

    const set = { signals };
    if (!esistente) {
        // Un documento nuovo nasce con il minimo che lo schema impone: il tipo è quello
        // già risolto dall'indice (o dalla chiave tipizzata), la data di inserimento non è
        // una data di visione (`semiDi` la riconosce perché coincide con `createdAt` e la scarta).
        set.type = tipoRisolto;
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
 * @param {{userId: string, profileId?: string, tmdbId: number|string, medium?: string, tipo: string}} params
 * @returns {Promise<{profileId: string, tmdbId: number, tipo: string, rimosso: boolean}>}
 */
async function rimuoviSegnaleAgente({ userId, profileId, tmdbId, medium, tipo } = {}) {
    bumpEpochLetture();
    if (!userId) throw new ErroreSegnale('richiesta_non_valida', "Serve l'account su cui rimuovere il segnale.");
    const { id, typeEsplicito } = parseSemeSegnale(tmdbId, medium);
    const tipoPulito = validaTipo(tipo);

    const HistoryModel = getHistoryModel();
    if (!HistoryModel || typeof HistoryModel.findOne !== 'function') {
        throw new ErroreSegnale('non_disponibile', 'Cronologia non disponibile.');
    }

    // Stessa regola di POST /signals: un id numerico ambiguo va rifiutato con 400 prima
    // di toccare la cronologia, e la cancellazione agisce solo sulla coppia (tmdbId, type).
    const tipoRisolto = await mediumDaIndice(id, typeEsplicito);

    const context = contestoCronologia(profileId);
    const filtro = { owner: userId, context, tmdbId: id, type: tipoRisolto };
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

/**
 * Legge le regole per profilo sui semi (`ignora` e `override`).
 * Degrada silenziosamente a liste vuote se il modello o la connessione Mongo non sono pronti,
 * così i chiamanti e i test con mock parziali non rompono la lettura dei semi.
 *
 * @param {{userId: string, profileId?: string}} params
 * @returns {Promise<{ignorati: Array<{chiave: string, motivo: string|null, il: string|null}>,
 *   overrides: Array<{da: string, a: string, motivo: string|null, il: string|null}>}>}
 */
async function leggiRegoleSemi({ userId, profileId } = {}) {
    if (!userId) return { ignorati: [], overrides: [] };
    const RuleModel = getRuleModel();
    if (!RuleModel || typeof RuleModel.find !== 'function') {
        return { ignorati: [], overrides: [] };
    }
    if (RuleModel.db && RuleModel.db.readyState !== 1) {
        return { ignorati: [], overrides: [] };
    }
    try {
        const context = contestoCronologia(profileId);
        const query = RuleModel.find({ owner: userId, context });
        const docs = query && typeof query.lean === 'function' ? await query.lean() : await query;
        const elenco = Array.isArray(docs) ? docs : [];
        const ignorati = [];
        const overrides = [];
        for (const doc of elenco) {
            if (!doc || !doc.chiave) continue;
            const il = doc.il ? new Date(doc.il).toISOString() : null;
            if (doc.kind === 'ignora') {
                ignorati.push({ chiave: doc.chiave, motivo: doc.motivo || null, il });
            } else if (doc.kind === 'override' && doc.a) {
                overrides.push({ da: doc.chiave, a: doc.a, motivo: doc.motivo || null, il });
            }
        }
        return { ignorati, overrides };
    } catch (_err) {
        return { ignorati: [], overrides: [] };
    }
}

/**
 * Marca un seme come ignorato per il profilo (non tocca la cronologia raw).
 *
 * @param {{userId: string, profileId?: string, chiave: string, motivo?: string}} params
 */
async function ignoraSeme({ userId, profileId, chiave, motivo } = {}) {
    bumpEpochLetture();
    if (!userId) throw new ErroreSegnale('richiesta_non_valida', "Serve l'account su cui ignorare il seme.");
    const chiavePulita = validaChiaveCanonica(chiave, 'chiave');
    const motivoPulito = validaMotivo(motivo);
    const RuleModel = getRuleModel();
    if (!RuleModel || typeof RuleModel.updateOne !== 'function') {
        throw new ErroreSegnale('non_disponibile', 'Archivio regole semi non disponibile.');
    }
    const context = contestoCronologia(profileId);
    const il = new Date();
    await RuleModel.updateOne(
        { owner: userId, context, kind: 'ignora', chiave: chiavePulita },
        { $set: { motivo: motivoPulito, il } },
        { upsert: true }
    );
    return { profileId: context, chiave: chiavePulita, motivo: motivoPulito, il: il.toISOString() };
}

/**
 * Rimuove un seme dalla lista ignorati del profilo.
 *
 * @param {{userId: string, profileId?: string, chiave: string}} params
 */
async function rimuoviIgnoraSeme({ userId, profileId, chiave } = {}) {
    bumpEpochLetture();
    if (!userId) throw new ErroreSegnale('richiesta_non_valida', "Serve l'account su cui rimuovere l'esclusione.");
    const chiavePulita = validaChiaveCanonica(chiave, 'chiave');
    const RuleModel = getRuleModel();
    if (!RuleModel || typeof RuleModel.deleteOne !== 'function') {
        throw new ErroreSegnale('non_disponibile', 'Archivio regole semi non disponibile.');
    }
    const context = contestoCronologia(profileId);
    const esito = await RuleModel.deleteOne({ owner: userId, context, kind: 'ignora', chiave: chiavePulita });
    return {
        profileId: context,
        chiave: chiavePulita,
        rimosso: Number(esito?.deletedCount || 0) > 0
    };
}

/**
 * Registra un override di medium per il profilo (`da` -> `a`, oppure `chiave` + `medium`).
 * Permette di correggere un item Stremio risolto sul medium sbagliato (es. tv:12477 -> movie:12477)
 * senza alterare la cronologia raw.
 *
 * @param {{userId: string, profileId?: string, da?: string, a?: string, chiave?: string, medium?: string, motivo?: string}} params
 */
async function overrideSeme({ userId, profileId, da, a, chiave, medium, motivo } = {}) {
    if (!userId) throw new ErroreSegnale('richiesta_non_valida', "Serve l'account su cui registrare l'override.");
    const sorgenteRaw = da !== undefined ? da : chiave;
    const chiaveDa = validaChiaveCanonica(sorgenteRaw, da !== undefined ? 'da' : 'chiave');
    const [, idStr] = chiaveDa.split(':');
    let chiaveA;
    if (a !== undefined && a !== null && a !== '') {
        chiaveA = validaChiaveCanonica(a, 'a');
    } else if (medium !== undefined && medium !== null && medium !== '') {
        const tipoDest = validaMediumEsplicito(medium);
        chiaveA = `${tipoDest}:${Number(idStr)}`;
    } else {
        throw new ErroreSegnale('richiesta_non_valida', 'Serve il campo `a` (chiave canonica) oppure `medium` (movie|series).');
    }
    if (chiaveDa === chiaveA) {
        throw new ErroreSegnale('richiesta_non_valida', `Override inutile: ${chiaveDa} e ${chiaveA} coincidono.`);
    }
    const motivoPulito = validaMotivo(motivo);

    // Verifica il medium di destinazione sull'indice, se disponibile, per evitare override
    // verso chiavi che non esistono nel catalogo locale.
    const [prefissoA, idAStr] = chiaveA.split(':');
    await mediumDaIndice(Number(idAStr), prefissoA);

    const RuleModel = getRuleModel();
    if (!RuleModel || typeof RuleModel.updateOne !== 'function') {
        throw new ErroreSegnale('non_disponibile', 'Archivio regole semi non disponibile.');
    }
    const context = contestoCronologia(profileId);
    const il = new Date();
    await RuleModel.updateOne(
        { owner: userId, context, kind: 'override', chiave: chiaveDa },
        { $set: { a: chiaveA, motivo: motivoPulito, il } },
        { upsert: true }
    );
    bumpEpochLetture();
    return { profileId: context, da: chiaveDa, a: chiaveA, motivo: motivoPulito, il: il.toISOString() };
}

module.exports = {
    SORGENTE_AGENTE,
    TIPI_SEGNALE_AGENTE,
    PRECEDENZA_SEGNALE,
    SORGENTI_PUBBLICHE,
    etichettaSorgente,
    ErroreSegnale,
    unisciSegnaleAgente,
    scriviSegnaleAgente,
    rimuoviSegnaleAgente,
    leggiRegoleSemi,
    ignoraSeme,
    rimuoviIgnoraSeme,
    overrideSeme
};
