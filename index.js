require('dotenv').config();

// Fix DuckDB BIGINT JSON serialization in Express
BigInt.prototype.toJSON = function() { return Number(this); };

const express = require('express');
const cors = require('cors');
const cookieParser = require('cookie-parser');
const path = require('path');
const fs = require('fs');
const rateLimit = require('express-rate-limit');
const { ipKeyGenerator } = rateLimit;
const crypto = require('crypto');

const connectDB = require('./src/db/connection');
const {
    loginHandler,
    meHandler,
    logoutHandler,
    traktDisconnectHandler,
    traktHealthHandler,
    traktCodeHandler,
    traktTokenHandler
} = require('./src/api/auth/index.js');
const { richiedeSessione } = require('./src/api/middleware/sessione');
const { attachRequestContext } = require('./src/api/middleware/requestContext');
const { clientIp } = require('./src/api/middleware/clientIp');
const { verificaConfigurazioneAccesso } = require('./src/api/middleware/accesso');
const errorMiddleware = require('./src/api/middleware/errorMiddleware');

const stremioRoutes = require('./src/api/stremio');
const adminRoutes = require('./src/api/admin');

// Rotte di dominio (Ticket 10)
const profiloRoutes = require('./src/api/profilo');
const configurazioneRoutes = require('./src/api/configurazione');
const ricercaRoutes = require('./src/api/ricerca');
// Rotte dell'agente esterno (ticket 07-08): con AGENT_API spento restano 404 come oggi.
const agentRoutes = require('./src/api/agent');

// Connessione MongoDB
connectDB();

// Inizializza Anime Mapping in RAM
const animeMappingStore = require('./src/anime').animeMappingStore;
animeMappingStore.init().catch(err => console.error('[AnimeMappingStore] Init Error:', err.message));

// Inizializza l'indice su database persistente all'avvio
const indice = require('./src/indice');
indice.init().catch(err => console.error('[DuckDB Store] Init Error:', err.message));

// 1. Inizializza Express
const app = express();
app.set('trust proxy', 1);


const PORT = process.env.PORT || 7000;


// CORS: allowlist stretta solo su /api (pannello, cookie di sessione): `origin: '*'` con
// `credentials: true` lasciava che qualunque sito leggesse le risposte autenticate.
// Tutto il resto è pubblico per necessità (addon Stremio, poster, SPA) e vuole `*`:
// Stremio Web è un browser (web.stremio.com) e senza Access-Control-Allow-Origin non
// legge manifest.json né i cataloghi. Le richieste senza `Origin` passano sempre.
const originiAmmesse = new Set(
    [process.env.HOST_URL, ...String(process.env.LEGACY_APP_HOSTS || '').split(',')]
        .map((o) => String(o || '').trim().replace(/\/$/, ''))
        .filter(Boolean)
);
const corsOptions = {
    origin: (origine, cb) => {
        if (!origine) return cb(null, true);
        return cb(null, originiAmmesse.has(String(origine).replace(/\/$/, '')));
    },
    credentials: true,
    methods: ['GET', 'POST', 'DELETE', 'OPTIONS']
};

app.use('/api', cors(corsOptions));
const corsPubblico = cors({ origin: '*', methods: ['GET', 'HEAD', 'OPTIONS'] });
app.use((req, res, next) => (req.path === '/api' || req.path.startsWith('/api/') ? next() : corsPubblico(req, res, next)));

// Origine sulle richieste mutanti: con `sameSite:'lax'` il browser non manda il cookie sui
// POST cross-site; in più, se la richiesta dichiara un `Origin` che non è il nostro, si
// rifiuta a prescindere. Le richieste senza `Origin` (curl, Stremio, server-to-server) passano.
app.use((req, res, next) => {
    if (req.method === 'GET' || req.method === 'HEAD' || req.method === 'OPTIONS') return next();
    const origine = req.get('origin');
    if (!origine) return next();
    if (originiAmmesse.has(String(origine).replace(/\/$/, ''))) return next();
    return res.status(403).json({ error: { code: 'origine_non_ammessa', message: 'Origine non ammessa.' } });
});

app.use(express.json({ limit: '1mb' }));
app.use(attachRequestContext);

// 2. STATIC ASSETS (Actual files from public/ or frontend/out/)
const staticOptions = {
    setHeaders: (res) => {
        res.setHeader('Access-Control-Allow-Origin', '*');
        res.setHeader('Access-Control-Allow-Methods', 'GET, OPTIONS');
    }
};
app.use(express.static(path.join(__dirname, 'public'), staticOptions));
app.use(express.static(path.join(__dirname, 'frontend', 'out'), staticOptions));

// 3. STREMIO ADDON ROUTES
app.use('/', stremioRoutes);

// VERSIONE DELL'EXPORT STATICO (marcatore di divergenza, 20/10/2026).
// Il frontend non viaggia con l'immagine: e' una cartella montata. Se resta vecchia, l'app risponde,
// la dashboard sembra a posto e stai guardando il JS di ieri. Qui l'app legge il `version.json`
// dell'export e lo dichiara in `/health`: se manca o e' vecchio si vede, invece di scoprirlo per caso.
function leggiVersioneFrontend() {
    const percorso = path.join(__dirname, 'frontend', 'out', 'version.json');
    try {
        if (!fs.existsSync(percorso)) return null;
        const dati = JSON.parse(fs.readFileSync(percorso, 'utf8'));
        return { sha: String(dati.sha || '').slice(0, 7), built: dati.built || null };
    } catch (_e) {
        return null;
    }
}

const versioneFrontendAvvio = leggiVersioneFrontend();
if (versioneFrontendAvvio) {
    console.log(`[Frontend] export statico sha ${versioneFrontendAvvio.sha} (build ${versioneFrontendAvvio.built})`);
} else {
    console.warn("[Frontend] export statico SENZA version.json: non so quale build stia servendo "
        + "(l'immagine non e' stata costruita dal Dockerfile: manca lo stadio frontend-build)");
}

// Health check endpoint per monitoring e deployment platforms.
// Pubblico e minimale: a chi non è autenticato non si dice versione, commit né uptime.
app.get('/health', (req, res) => {
    res.json({ status: 'ok' });
});

// --- RATE LIMIT ---
// Tutti i limiter contano il client sull'IP reale (`CF-Connecting-IP` dietro cloudflared),
// non sul peer 127.0.0.1: altrimenti tutti i client finirebbero nello stesso secchio.
const chiaveIp = (req) => ipKeyGenerator(clientIp(req));

// Limiter globale su /api/*: rete di sicurezza contro abuso generico.
const apiLimiter = rateLimit({
    windowMs: 60 * 1000,
    limit: 600,
    standardHeaders: true,
    legacyHeaders: false,
    keyGenerator: chiaveIp,
    message: { error: { code: 'troppe_richieste', message: 'Troppe richieste. Riprova tra poco.' } }
});

// Login: 10 tentativi / 15 minuti per IP (più il secchio per email qui sotto).
const authLimiter = rateLimit({
    windowMs: 15 * 60 * 1000,
    limit: 10,
    standardHeaders: true,
    legacyHeaders: false,
    keyGenerator: chiaveIp,
    message: { success: false, error: 'Troppi tentativi. Riprova tra qualche minuto.' }
});

// Login per email: un solo IP non deve poter bruciare i tentativi di tutti gli utenti (e
// viceversa). L'email si mette in chiave solo come sha-256, non in chiaro.
const chiaveEmail = (req) => {
    const email = req.body && typeof req.body.email === 'string'
        ? req.body.email.trim().toLowerCase()
        : '';
    if (!email) return chiaveIp(req);
    return 'email:' + crypto.createHash('sha256').update(email, 'utf8').digest('hex');
};
const authEmailLimiter = rateLimit({
    windowMs: 15 * 60 * 1000,
    limit: 10,
    standardHeaders: false,
    legacyHeaders: false,
    keyGenerator: chiaveEmail,
    message: { success: false, error: 'Troppi tentativi. Riprova tra qualche minuto.' }
});

// Admin: 10 tentativi / 15 minuti per IP. Il pannello admin è spento (404) se
// `ADMIN_PASS` non è configurata, quindi qui il secchio esiste solo da `adminRoutes`.
const adminLimiter = rateLimit({
    windowMs: 15 * 60 * 1000,
    limit: 10,
    standardHeaders: true,
    legacyHeaders: false,
    keyGenerator: chiaveIp,
    message: { error: 'Troppi tentativi. Riprova tra qualche minuto.' }
});

app.use('/api', apiLimiter);

// --- AUTH ROUTES ---
// `POST /api/auth/stremio` è stata rimossa: era un doppione pubblico di `/api/auth/login`
// che restituiva l'authKey di Stremio in chiaro. Il login è uno solo e passa dall'invito.
app.post('/api/auth/login', cookieParser(), authLimiter, authEmailLimiter, loginHandler);
app.get('/api/auth/me', cookieParser(), meHandler);
app.post('/api/auth/logout', cookieParser(), logoutHandler);
app.delete('/api/auth/trakt', cookieParser(), richiedeSessione, traktDisconnectHandler);
app.get('/api/auth/trakt', cookieParser(), richiedeSessione, traktHealthHandler);
app.post('/api/auth/trakt/code', cookieParser(), richiedeSessione, traktCodeHandler);
app.post('/api/auth/trakt/token', cookieParser(), richiedeSessione, traktTokenHandler);

// --- ROTTE DI DOMINIO (Ticket 10: Superficie di dominio) ---
const domainLimiter = rateLimit({ windowMs: 60 * 1000, limit: 120, standardHeaders: true, legacyHeaders: false });
app.use('/api/profilo', cookieParser(), domainLimiter, profiloRoutes);
app.use('/api/configurazione', cookieParser(), domainLimiter, configurazioneRoutes);
app.use('/api/ricerca', cookieParser(), domainLimiter, ricercaRoutes);

// Agente esterno: il flag `AGENT_API=on` accende la superficie. Spento, le rotte non sono
// montate e qualunque percorso sotto /api/agent/v1 cade nel 404 di sempre.
if (process.env.AGENT_API === 'on') {
    app.use('/api/agent/v1', cookieParser(), agentRoutes);
}




// --- CONFIG & UTILITY ROUTES ---
// /api/tmdb/* e /api/presets sono state rimosse il 04/12/2026: nessun chiamante nel repo
// (il client usa /api/ricerca e /api/configurazione/preset). Vedi tests/legacyRoutes.test.js.
app.use('/api/admin', adminLimiter, adminRoutes);

// Catch-all per il routing lato client di Next.js. Il percorso dell'export si risolve qui:
// era dichiarato accanto a una rotta rimossa (clear-cache) e togliendo quella era sparito anche
// lui, con l'effetto di un 500 su ogni percorso che non finisce per estensione.
const frontendIndexPath = path.join(__dirname, 'frontend', 'out', 'index.html');
app.get(/^(?!\/api|\/manifest\.json|.*\.(png|jpg|jpeg|gif|svg|ico|js|css|json|mp4|webm)).*$/, (req, res) => {
    if (fs.existsSync(frontendIndexPath)) {
        return res.sendFile(frontendIndexPath, (err) => {
            if (err && !res.headersSent) {
                res.status(404).type('text/html').send('<!DOCTYPE html><html><body><h1>YACA Addon</h1><p>Frontend static export not found.</p></body></html>');
            }
        });
    }
    res.status(404).type('text/html').send('<!DOCTYPE html><html><body><h1>YACA Addon</h1><p>Frontend static export not found or volume not mounted.</p></body></html>');
});

// Centralized error handler (must be last)
app.use(errorMiddleware);

// Avvia il server
let server;
if (require.main === module) {
    // Controlli di avvio: fail-fast sui segreti/codici mancanti, non a login avvenuto.
    const controlloAccesso = verificaConfigurazioneAccesso();
    if (!controlloAccesso.ok) {
        console.error('[Accesso] ' + controlloAccesso.messaggio);
        process.exit(1);
    }
    if (controlloAccesso.avviso) console.warn('[Accesso] ' + controlloAccesso.avviso);
    const segretoJwt = process.env.JWT_SECRET;
    if (typeof segretoJwt !== 'string' || segretoJwt.length < 32) {
        console.error('[Auth] JWT_SECRET mancante o più corto di 32 caratteri: sessioni non verificabili, avvio rifiutato. '
            + 'Genera: node -e "console.log(require(\'crypto\').randomBytes(32).toString(\'hex\'))"');
        process.exit(1);
    }

    server = app.listen(PORT, () => {
        console.log(`🚀 YACA Server in esecuzione su http://localhost:${PORT}`);
        if (!process.env.HOST_URL) {
            console.warn('⚠️ HOST_URL non configurato nel file .env. Verranno usati gli header proxy (X-Forwarded-Host/X-Forwarded-Proto) quando disponibili.');
        }


        // Riconciliazione automatica manifest Stremio all'avvio
        if (process.env.DISABLE_MANIFEST_RECONCILE === '1') {
            console.log('[ManifestReconciler] Disattivato da DISABLE_MANIFEST_RECONCILE=1');
        } else {
            const { reconcileManifests } = require('./src/stremio');
            reconcileManifests().catch(err => console.warn('[ManifestReconciler] Startup Error:', err.message));
        }

        // L'unico posto in cui si può dire che build del frontend sta servendo.
        if (versioneFrontendAvvio) {
            console.log(`[Frontend] in servizio sha ${versioneFrontendAvvio.sha} (build ${versioneFrontendAvvio.built})`);
        }
    });
}

// L'auto-deploy del Cloudflare Worker è stato spostato nelle GitHub Actions (.github/workflows/deploy.yml)

// Graceful shutdown
const shutdown = (signal) => {
    console.log(`\n${signal} ricevuto. Spegnimento in corso...`);
    if (server) {
        server.close(async () => {
            console.log('Server chiuso correttamente.');
            try {
                const mongoose = require('mongoose');
                await mongoose.disconnect();
                console.log('MongoDB disconnesso.');
            } catch (err) {
                console.error('Errore durante la disconnessione:', err.message);
            }
            try {
                const indice = require('./src/indice');
                await indice.close();
                console.log('DuckDB disconnesso.');
            } catch (err) {
                console.error('Errore chiusura DuckDB:', err.message);
            }
            process.exit(0);
        });
        const shutdownTimer = setTimeout(() => {
            console.error('Spegnimento forzato dopo timeout.');
            process.exit(1);
        }, 10000);
        if (shutdownTimer?.unref) shutdownTimer.unref();
    } else {
        process.exit(0);
    }
};

process.on('SIGTERM', () => shutdown('SIGTERM'));
process.on('SIGINT', () => shutdown('SIGINT'));

process.on('unhandledRejection', (reason, promise) => {
    console.error('Unhandled Rejection at:', promise, 'reason:', reason);
});

process.on('uncaughtException', (err) => {
    console.error('Uncaught Exception:', err);
});

module.exports = app;
