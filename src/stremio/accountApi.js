/**
 * src/stremio/accountApi.js
 *
 * La porta verso le API dell'account Stremio (`https://api.strem.io/api`), usate dalla
 * gestione addon (handoff v6 §1), dalla libreria Datastore (§2) e dai sotto-profili (§3).
 *
 * **Perché una porta sola.** Le API sono non ufficiali: POST JSON `{ type, authKey, … }`,
 * risposta `{ result }` oppure `{ error }`. Qui stanno una volta sola timeout (30 s),
 * classificazione degli errori in errori di dominio leggibili (mai con la `authKey` dentro),
 * retry **solo** sulle richieste idempotenti (letture) e nessun retry cieco sulle scritture.
 *
 * **Regola sui segreti.** Nessun messaggio d'errore, log o `details` contiene `authKey`,
 * `transportUrl` o il body della richiesta.
 */
const { stremioClient } = require('./client');

const TIMEOUT_MS = 30000;

const MESSAGGI = {
    stremio_non_disponibile: 'Stremio non è raggiungibile o non risponde in tempo.',
    stremio_credenziale_rifiutata: "Stremio ha rifiutato la credenziale dell'account.",
    stremio_errore: 'Stremio ha risposto con un errore.'
};

class ErroreStremio extends Error {
    constructor(code, message = null, { status = 502, details = null } = {}) {
        super(message || MESSAGGI[code] || MESSAGGI.stremio_errore);
        this.name = 'ErroreStremio';
        this.code = code;
        this.status = status;
        this.details = details;
    }
}

/** Classifica un guasto HTTP/axios senza riportare mai il body della richiesta. */
function erroreDaEccezione(err, azione) {
    const stato = err?.response?.status;
    if (stato === 401 || stato === 403) {
        const errore = new ErroreStremio('stremio_credenziale_rifiutata');
        errore.rete = false;
        return errore;
    }
    if (stato === 400) {
        // Stremio usa 400 anche per «authKey non valida»: messaggio generico, nessun leak.
        const errore = new ErroreStremio('stremio_credenziale_rifiutata', "Stremio ha rifiutato la richiesta (credenziale o parametri non validi).");
        errore.rete = false;
        return errore;
    }
    const codiceRete = err?.code;
    const timeout = codiceRete === 'ECONNABORTED' || codiceRete === 'ETIMEDOUT' || /timeout/i.test(String(err?.message || ''));
    const messaggio = timeout
        ? `Stremio non ha risposto in tempo durante ${azione}.`
        : MESSAGGI.stremio_non_disponibile;
    const errore = new ErroreStremio('stremio_non_disponibile', messaggio);
    errore.rete = true;
    return errore;
}

/** Traduce `{ error }` di Stremio in un errore di dominio leggibile. */
function erroreDaRisposta(dati, azione) {
    const errore = dati?.error;
    if (!errore) return null;
    const codice = typeof errore === 'object' ? errore.code : null;
    const testo = typeof errore === 'object' ? errore.message : String(errore);
    if (codice === 'session' || /auth|unauthorized|forbidden/i.test(String(codice || ''))) {
        return new ErroreStremio('stremio_credenziale_rifiutata');
    }
    // Il testo di Stremio non cita mai la chiave, ma per prudenza si ripulisce.
    const messaggio = typeof testo === 'string' && testo.length > 0 && testo.length <= 200
        ? `Stremio: ${testo}`
        : `${MESSAGGI.stremio_errore} (${azione})`;
    return new ErroreStremio('stremio_errore', messaggio);
}

/**
 * Chiama un endpoint `/api/...` di Stremio.
 *
 * @param {{ authKey: string, percorso: string, corpo: object, azione: string, idempotente?: boolean }} params
 * @returns {Promise<any>} il campo `result` della risposta
 */
async function chiama({ authKey, percorso, corpo = {}, azione, idempotente = false }) {
    if (!authKey || typeof authKey !== 'string') {
        throw new ErroreStremio('stremio_credenziale_rifiutata', "Nessuna credenziale Stremio per l'account.", { status: 409 });
    }
    const tentativi = idempotente ? 2 : 1;
    let ultimoErrore = null;

    for (let tentativo = 1; tentativo <= tentativi; tentativo += 1) {
        let risposta;
        try {
            risposta = await stremioClient.post(percorso, { ...corpo, authKey }, { timeout: TIMEOUT_MS });
        } catch (err) {
            const classificato = erroreDaEccezione(err, azione);
            ultimoErrore = classificato;
            // Retry solo su guasto di rete/5xx e solo per richieste idempotenti.
            if (tentativo < tentativi && classificato.rete !== false) continue;
            throw classificato;
        }

        const dati = risposta?.data;
        const errore = erroreDaRisposta(dati, azione);
        if (errore) throw errore;
        return dati?.result;
    }
    throw ultimoErrore || new ErroreStremio('stremio_non_disponibile');
}

// --- Addon collection -----------------------------------------------------

/**
 * Legge la collezione addon dell'account. `aggiorna: false` per letture veloci (evita il
 * refresh forzato lato Stremio).
 * `result.addons === null` significa collezione corrotta lato Stremio: si restituisce
 * `{ addons: null }` e decide il chiamante (riparazione solo se richiesta).
 */
async function leggiCollezioneAddon(authKey, { aggiorna = false } = {}) {
    const result = await chiama({
        authKey,
        percorso: '/api/addonCollectionGet',
        corpo: {
            type: 'AddonCollectionGet',
            update: aggiorna === true,
            addFromURL: []
        },
        azione: 'lettura collezione addon',
        idempotente: true
    });
    const addons = result && Array.isArray(result.addons) ? result.addons : null;
    return { addons };
}

async function scriviCollezioneAddon(authKey, addons) {
    const result = await chiama({
        authKey,
        percorso: '/api/addonCollectionSet',
        corpo: { type: 'AddonCollectionSet', addons },
        azione: 'scrittura collezione addon',
        idempotente: false
    });
    if (result && result.success === false) {
        throw new ErroreStremio('stremio_errore', 'Stremio ha rifiutato la nuova collezione addon.');
    }
    return { success: true };
}

// --- Datastore (libraryItem) ---------------------------------------------

async function leggiDatastore(authKey, collection) {
    // **`all: true` obbligatorio.** Senza, Stremio restituisce tuple `[id, _mtime]`
    // (verificato il 25/12/2026 su account reale: 240 tuple senza `_id`/`type`, quindi zero
    // item leggibili); con `all: true` restituisce i documenti interi (240, di cui 161
    // tombstones). La forma di `result` può essere l'array oppure `{ library: [...] }`.
    const result = await chiama({
        authKey,
        percorso: '/api/datastoreGet',
        corpo: { type: 'DatastoreGet', collection, all: true },
        azione: `lettura datastore ${collection}`,
        idempotente: true
    });
    if (Array.isArray(result)) return result;
    if (result && Array.isArray(result.library)) return result.library;
    if (result && Array.isArray(result.items)) return result.items;
    return [];
}

async function scriviDatastore(authKey, collection, changes) {
    const result = await chiama({
        authKey,
        percorso: '/api/datastorePut',
        corpo: { type: 'DatastorePut', collection, changes },
        azione: `scrittura datastore ${collection}`,
        idempotente: false
    });
    if (result && result.success === false) {
        throw new ErroreStremio('stremio_errore', `Stremio ha rifiutato la scrittura su ${collection}.`);
    }
    return { success: true };
}

/**
 * `datastoreMeta`: serve a sapere se la libreria è cambiata dall'ultimo sync YACA.
 * La forma della risposta non è documentata: si restituisce il `result` grezzo e si
 * estrae un `mtime` solo se riconoscibile (numero o data ISO).
 */
async function metaDatastore(authKey, collection) {
    const result = await chiama({
        authKey,
        percorso: '/api/datastoreMeta',
        corpo: { type: 'DatastoreMeta', collection },
        azione: `lettura meta datastore ${collection}`,
        idempotente: true
    });
    return result;
}

// --- Utente e sotto-profili (Stremio Supporters) -------------------------

async function utenteStremio(authKey) {
    return chiama({
        authKey,
        percorso: '/api/getUser',
        corpo: { type: 'GetUser' },
        azione: 'lettura utente Stremio',
        idempotente: true
    });
}

/**
 * Addon di un sotto-profilo Stremio. Endpoint **non verificato** su account Supporters
 * (handoff v6 §3): il chiamante lo tratta come feature opzionale e, su qualunque forma
 * inattesa o errore, ricade sul modello a profili YACA.
 */
async function leggiAddonProfilo(authKey) {
    return chiama({
        authKey,
        percorso: '/api/premiumPrefs/getProfilesAddons',
        corpo: { type: 'GetProfilesAddons' },
        azione: 'lettura addon per profilo',
        idempotente: true
    });
}

async function scriviAddonProfilo(authKey, stremioProfiloId, addons) {
    const result = await chiama({
        authKey,
        percorso: '/api/premiumPrefs/setProfileAddons',
        corpo: {
            type: 'SetProfileAddons',
            profileId: stremioProfiloId,
            addons
        },
        azione: 'scrittura addon per profilo',
        idempotente: false
    });
    if (result && result.success === false) {
        throw new ErroreStremio('stremio_errore', 'Stremio ha rifiutato gli addon del sotto-profilo.');
    }
    return { success: true };
}

module.exports = {
    TIMEOUT_MS,
    ErroreStremio,
    leggiCollezioneAddon,
    scriviCollezioneAddon,
    leggiDatastore,
    scriviDatastore,
    metaDatastore,
    utenteStremio,
    leggiAddonProfilo,
    scriviAddonProfilo
};
