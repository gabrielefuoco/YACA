/**
 * Admin auth: password in header `x-admin-pass`, confronto timing-safe su SHA-256.
 *
 * Due cambi rispetto a prima:
 * - il confronto non è più `!==` in chiaro (che usciva al primo byte diverso e rivelava
 *   quanto della password coincideva);
 * - se `ADMIN_PASS` non è configurata la sezione non esiste (404), invece di dire al mondo
 *   «c'è un admin ma non è configurato» (503).
 */
const crypto = require('crypto');

function impronta(valore) {
    return crypto.createHash('sha256').update(String(valore), 'utf8').digest();
}

const adminAuth = (req, res, next) => {
    // L'header con la password non deve finire in nessun Referer.
    res.setHeader('Referrer-Policy', 'no-referrer');

    const adminPass = process.env.ADMIN_PASS;
    if (typeof adminPass !== 'string' || adminPass.length === 0) {
        return res.status(404).json({ error: 'Non trovato.' });
    }

    const clientPass = req.headers['x-admin-pass'];
    if (typeof clientPass !== 'string' || clientPass.length === 0) {
        return res.status(401).json({ error: 'Non autorizzato.' });
    }

    if (!crypto.timingSafeEqual(impronta(clientPass), impronta(adminPass))) {
        return res.status(401).json({ error: 'Non autorizzato.' });
    }

    return next();
};

module.exports = adminAuth;
