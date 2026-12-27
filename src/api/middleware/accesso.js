/**
 * ACCESSO AL PANNELLO — codice d'invito in `.env`.
 *
 * YACA sta su Internet per necessità (Stremio non sa fare login interattivo), quindi
 * l'unica porta d'ingresso al pannello è `POST /api/auth/login` filtrata da qui:
 *
 *   ACCESS_MODE=invite  (default) — serve `ACCESS_CODE` (min 32 caratteri) SOLO alla
 *                                   registrazione (creazione di un nuovo account). Un account
 *                                   già esistente entra con le sole credenziali Stremio.
 *   ACCESS_MODE=closed            — nessun nuovo account; entrano solo gli account esistenti.
 *   ACCESS_MODE=open              — come prima: chiunque abbia un account Stremio entra.
 *
 * Il codice si legge dall'header `x-access-code` o dal campo `accessCode` del corpo (mai
 * dalla query string: finirebbe nei log di Cloudflare e nel Referer). Il confronto è
 * timing-safe su SHA-256 dei due valori, così le lunghezze non trapelano. Il codice qui
 * non viene mai loggato.
 */
const crypto = require('crypto');

const MIN_LUNGHEZZA_CODICE = 32;
const MODI = ['invite', 'closed', 'open'];
// Stesso testo e stesso status di credenziali sbagliate: negato e password errata devono
// essere indistinguibili, altrimenti si scopre quali email hanno un account.
const MESSAGGIO_NEGATO = 'Credenziali non valide.';

/** Modalità attiva. Un valore sconosciuto ricade su `invite` (fail-safe). */
function modalitaAccesso() {
    const modo = String(process.env.ACCESS_MODE || 'invite').trim().toLowerCase();
    return MODI.includes(modo) ? modo : 'invite';
}

function impronta(valore) {
    return crypto.createHash('sha256').update(String(valore), 'utf8').digest();
}

/** Confronto timing-safe di due stringhe (mai su `undefined`: il chiamante passa sempre stringhe). */
function codiceCorretto(fornito, atteso) {
    if (typeof fornito !== 'string' || fornito.length === 0) return false;
    if (typeof atteso !== 'string' || atteso.length === 0) return false;
    return crypto.timingSafeEqual(impronta(fornito), impronta(atteso));
}

/** Il codice dal header `x-access-code` o dal corpo. Stringa vuota se non c'è. */
function codiceDaRichiesta(req) {
    const header = typeof req.get === 'function'
        ? req.get('x-access-code')
        : (req.headers && req.headers['x-access-code']);
    if (typeof header === 'string' && header.trim()) return header.trim();
    const dalCorpo = req.body && req.body.accessCode;
    return typeof dalCorpo === 'string' ? dalCorpo.trim() : '';
}

/** C'è già un account con questa email? Solo lettura, nessuna chiamata a Stremio. */
async function accountEsiste(email) {
    if (typeof email !== 'string' || !email.trim()) return false;
    try {
        const { trovaAccountPerEmailOAuthKey } = require('../../configurazione');
        const esatto = await trovaAccountPerEmailOAuthKey({ email: email.trim() });
        if (esatto) return true;
        const minuscolo = email.trim().toLowerCase();
        if (minuscolo !== email.trim()) {
            return Boolean(await trovaAccountPerEmailOAuthKey({ email: minuscolo }));
        }
        return false;
    } catch (_err) {
        // In dubbio si tratta come account nuovo: serve il codice.
        return false;
    }
}

/**
 * Decide se questa richiesta di login può passare. Va chiamata PRIMA di parlare con
 * Stremio: chi non ha il codice e non ha un account non deve poter usare YACA come
 * oracolo di credenziali Stremio.
 *
 * Decisione del proprietario (27/12/2026): il codice serve SOLO alla registrazione.
 * Un account già esistente entra con le sole credenziali Stremio (protette dal limiter).
 */
async function verificaAccessoLogin(req) {
    const modo = modalitaAccesso();
    if (modo === 'open') return { consentito: true };

    const email = req.body && typeof req.body.email === 'string' ? req.body.email.trim() : '';
    const esistente = await accountEsiste(email);

    if (modo === 'closed') {
        // Solo account già registrati.
        return { consentito: esistente };
    }

    // `invite`: l'account esistente passa; il nuovo account deve presentare il codice.
    if (esistente) return { consentito: true };

    const atteso = process.env.ACCESS_CODE;
    // Anche a runtime: un codice configurato corto non è un codice valido (fail-safe se
    // il processo è stato avviato senza il controllo di startup).
    if (typeof atteso !== 'string' || atteso.length < MIN_LUNGHEZZA_CODICE) {
        return { consentito: false };
    }
    return { consentito: codiceCorretto(codiceDaRichiesta(req), atteso) };
}

/** Risposta unica per ogni accesso negato: non rivela né l'email né il motivo. */
function rispostaAccessoNegato(res) {
    // 200 come la risposta di credenziali errate: niente differenza osservabile.
    return res.status(200).json({ success: false, error: MESSAGGIO_NEGATO });
}

/**
 * Controllo di avvio: in modalità `invite` un codice mancante o troppo corto deve
 * fermare l'app subito, non a login avvenuto. Restituisce `{ ok, messaggio?, avviso? }`
 * (non chiama `process.exit`: lo fa `index.js`).
 */
function verificaConfigurazioneAccesso() {
    const modo = modalitaAccesso();
    if (modo === 'invite') {
        const codice = process.env.ACCESS_CODE;
        if (typeof codice !== 'string' || codice.length < MIN_LUNGHEZZA_CODICE) {
            return {
                ok: false,
                messaggio: `ACCESS_MODE=invite richiede ACCESS_CODE (min ${MIN_LUNGHEZZA_CODICE} caratteri). `
                    + 'Genera: node -e "console.log(require(\'crypto\').randomBytes(24).toString(\'base64url\'))"'
            };
        }
        return { ok: true };
    }
    if (modo === 'open') {
        return { ok: true, avviso: 'ACCESS_MODE=open: chiunque abbia un account Stremio può creare un profilo.' };
    }
    return { ok: true };
}

module.exports = {
    MIN_LUNGHEZZA_CODICE,
    MESSAGGIO_NEGATO,
    modalitaAccesso,
    codiceCorretto,
    codiceDaRichiesta,
    verificaAccessoLogin,
    rispostaAccessoNegato,
    verificaConfigurazioneAccesso
};
