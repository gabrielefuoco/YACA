/**
 * LA SESSIONE, IN UN POSTO SOLO.
 *
 * **Perché esiste (17/10/2026).** Le undici rotte di `src/api/profiles.js` prendevano l'utente da
 * `req.query.userId` / `req.body.userId` **senza verificare niente**: chiunque poteva leggere e scrivere
 * la libreria di chiunque altro passando un altro id — e l'id di un utente sta nell'URL del manifest che si
 * condivide con Stremio (`/:userHandle/manifest.json`, vedi `src/api/stremio.js`). Un IDOR, non un'ombra.
 *
 * Nello stesso giro è emerso il rovescio: `src/api/bolle.js` leggeva `req.cookies`, ma nessuno montava un
 * parser dei cookie su quel percorso (`cookieParser` c'era solo sulle rotte di auth e su `/api/configure`)
 * — quindi `req.cookies` era `undefined` e `POST /api/bolle` rispondeva **401 sempre**.
 *
 * Qui c'è il meccanismo una volta: il cookie `yaca_session` è un JWT firmato con `getJwtSecret`
 * (`src/api/auth/index.js`), e l'utente è il `userId` dentro il token. Chi monta un router che vuole un
 * utente mette `richiedeSessione` e legge `req.utenteId`: **il chiamante non ha più voce in capitolo su
 * *chi* sta chiedendo**. E chi quel cookie lo deve solo leggere mette `cookieParser()` prima (altrimenti
 * `req.cookies` è `undefined` e la sessione sembra assente).
 *
 * La forma dell'errore resta quella che il client già conosce (`error` stringa) più un `code` per il
 * vocabolario nuovo: il ticket 10 della mappa `confini` unificherà tutti gli errori di dominio in
 * `{ error: { code, message } }`.
 *
 * **Il Bearer entra da qui (ticket 08).** L'app esterna non ha il cookie del frontend: manda
 * l'header bearer con il token (emesso da `/api/agent/v1/auth`, salvato solo come sha256 in
 * `agenttokens`). La verifica del Bearer vive in questo file e in nessun altro: questo è l'unico
 * punto in cui si legge l'header bearer, e produce lo stesso `req.utenteId` del cookie.
 * Un secondo middleware parallelo duplicherebbe la regola d'identità e riaprirebbe la porta
 * all'IDOR che questo file esiste per chiudere.
 */
const crypto = require('crypto');
const COOKIE = 'yaca_session';
// `lastUsedAt` è bookkeeping, non autenticazione: scriverlo a ogni chiamata sarebbe un update Mongo
// per richiesta. Sessanta secondi bastano a sapere se un token è vivo.
const INTERVALLO_ULTIMO_USO_MS = 60 * 1000;

/** L'utente dalla sessione, o `null`. Non solleva mai: una sessione manomessa è una sessione assente. */
function utenteDallaSessione(req) {
    const token = req.cookies && req.cookies[COOKIE];
    if (!token) return null;
    try {
        const jwt = require('jsonwebtoken');
        const { getJwtSecret } = require('../auth/index');
        const { OPZIONI_VERIFICA } = require('../auth/token');
        const decoded = jwt.verify(token, getJwtSecret(), OPZIONI_VERIFICA);
        return decoded && decoded.userId ? decoded.userId : null;
    } catch (e) {
        return null;
    }
}

/** L'hash con cui un token agente è cercato in `agenttokens`: il chiaro non tocca mai il db. */
function hashToken(token) {
    return crypto.createHash('sha256').update(String(token)).digest('hex');
}

/** Il token dall'intestazione bearer, o `null`. Unico punto che legge l'header. */
function tokenBearer(req) {
    const intestazione = typeof req.get === 'function'
        ? req.get('Authorization')
        : (req.headers && req.headers.authorization);
    if (typeof intestazione !== 'string') return null;
    const match = /^Bearer\s+(.+)$/i.exec(intestazione.trim());
    if (!match) return null;
    const token = match[1].trim();
    return token || null;
}

/**
 * L'utente dal Bearer: sha256 → lookup in `agenttokens` → `userId`. `null` se assente o revocato.
 * Aggiorna `lastUsedAt` al massimo ogni 60 s, senza far aspettare la richiesta.
 */
async function utenteDaBearer(token) {
    if (!token) return null;
    const AgentToken = require('../../models/AgentToken');
    const tokenHash = hashToken(token);
    try {
        const query = AgentToken.findOne({ tokenHash, revokedAt: null });
        const doc = query && typeof query.lean === 'function' ? await query.lean() : await query;
        if (!doc || !doc.userId) return null;

        const adesso = Date.now();
        const ultimoUso = doc.lastUsedAt ? new Date(doc.lastUsedAt).getTime() : 0;
        if (!ultimoUso || adesso - ultimoUso >= INTERVALLO_ULTIMO_USO_MS) {
            Promise.resolve(AgentToken.updateOne(
                { tokenHash, revokedAt: null },
                { $set: { lastUsedAt: new Date(adesso) } }
            )).catch(() => {});
        }
        return { userId: doc.userId, tokenHash };
    } catch (_e) {
        return null;
    }
}

function rispostaNonAutenticato(res, message) {
    return res.status(401).json({
        error: {
            code: 'non_autenticato',
            message
        }
    });
}

/**
 * Middleware: pretende cookie **o** Bearer e mette l'utente in `req.utenteId` (unico campo identità).
 * Con un Bearer valido mette anche `req.agentTokenHash`, che `/auth/revoke` usa per revocare
 * esattamente il token corrente.
 */
async function richiedeSessione(req, res, next) {
    const daCookie = utenteDallaSessione(req);
    if (daCookie) {
        req.utenteId = daCookie;
        return next();
    }

    const bearer = tokenBearer(req);
    if (!bearer) {
        return rispostaNonAutenticato(res, 'Sessione assente o scaduta.');
    }

    const sessione = await utenteDaBearer(bearer);
    if (!sessione) {
        return rispostaNonAutenticato(res, 'Token non valido o revocato.');
    }
    req.utenteId = sessione.userId;
    req.agentTokenHash = sessione.tokenHash;
    return next();
}

/** Risponde con il contratto di errore unico di dominio: `{ error: { code, message, ...extra } }`. */
function erroreDominio(res, status, code, message, extra = null) {
    const error = { code, message };
    if (extra && typeof extra === 'object') {
        Object.assign(error, extra);
    }
    return res.status(status).json({ error });
}

module.exports = {
    COOKIE,
    INTERVALLO_ULTIMO_USO_MS,
    utenteDallaSessione,
    hashToken,
    tokenBearer,
    utenteDaBearer,
    richiedeSessione,
    erroreDominio
};

