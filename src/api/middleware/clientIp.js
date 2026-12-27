/**
 * L'IP REALE DEL CLIENT, PER I RATE LIMITER.
 *
 * Dietro Cloudflare (cloudflared su loopback) `req.socket.remoteAddress` è sempre
 * `127.0.0.1`: contarci vorrebbe dire un solo secchio per tutti i client. L'header che
 * scrive il bordo Cloudflare e che il client non può falsificare è `CF-Connecting-IP`.
 * Ce ne fidiamo solo se la connessione arriva da loopback (cioè da cloudflared); in tutti
 * gli altri casi si ricade su `req.ip` (con `trust proxy = 1` è l'entry più a destra
 * dell'XFF, quella aggiunta dal proxy, non dall'attaccante).
 */
function daLoopback(req) {
    const remoto = req.socket && req.socket.remoteAddress;
    return remoto === '127.0.0.1' || remoto === '::1' || remoto === '::ffff:127.0.0.1';
}

function clientIp(req) {
    const cf = typeof req.get === 'function'
        ? req.get('cf-connecting-ip')
        : (req.headers && req.headers['cf-connecting-ip']);
    if (typeof cf === 'string' && cf.trim() && daLoopback(req)) return cf.trim();
    return req.ip || 'sconosciuto';
}

module.exports = { clientIp };
