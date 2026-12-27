/**
 * Le opzioni con cui YACA firma e verifica il JWT di sessione (`yaca_session`).
 *
 * Stanno in un modulo senza dipendenze perché firma (`src/api/auth/index.js`), verifica
 * (`src/api/middleware/sessione.js`) e i test devono usare la stessa identica regola:
 * `iss`/`aud` fissi (un token emesso per altro scopo non apre la sessione) e `HS256`
 * esplicito in verifica (niente `none` né altri algoritmi).
 */
const ISSUER = 'yaca';
const AUDIENCE = 'yaca-panel';
const JWT_EXPIRY = '7d';
// Deve combaciare con `COOKIE_MAX_AGE_MS` in `src/api/auth/index.js`.
const COOKIE_MAX_AGE_MS = 7 * 24 * 60 * 60 * 1000;

const OPZIONI_FIRMA = Object.freeze({ expiresIn: JWT_EXPIRY, issuer: ISSUER, audience: AUDIENCE });
const OPZIONI_VERIFICA = Object.freeze({ algorithms: ['HS256'], issuer: ISSUER, audience: AUDIENCE });

module.exports = { ISSUER, AUDIENCE, JWT_EXPIRY, COOKIE_MAX_AGE_MS, OPZIONI_FIRMA, OPZIONI_VERIFICA };
