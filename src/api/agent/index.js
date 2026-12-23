/**
 * Rotte dell'agente esterno sotto `/api/agent/v1` (ticket 07).
 *
 * **Perché esistono.** L'app proprietaria (chat + agente) deve poter parlare con YACA senza la
 * sessione a cookie del frontend, ma la chiave Stremio non può essere la sua credenziale: è il
 * passe-partout dell'account Stremio e non si revoca per app. Qui la chiave si verifica **contro
 * Stremio** una volta sola e si conia un token YACA revocabile. Da lì in poi il token viaggia
 * come Bearer e viene accettato da `richiedeSessione` (ticket 08).
 *
 * **Regola d'identità.** Nessuna rotta accetta `userId`/`userHandle` dal client: l'utente esce
 * sempre dall'account trovato dopo la verifica (o dal token verificato). Nessuna password Stremio
 * transita in un body.
 *
 * Il flag `AGENT_API=on` accende il router: spento, ogni rotta risponde 404 come se non esistesse.
 */
const express = require('express');
const rateLimit = require('express-rate-limit');
const crypto = require('crypto');

const { stremioClient } = require('../../stremio/client');
const { trovaAccountPerEmailOAuthKey } = require('../../configurazione');
const AddonConfig = require('../../models/AddonConfig');
const AgentToken = require('../../models/AgentToken');
const { risolviProfiloAttivo, profiliDi, contestoDi } = require('../../profile');
const { richiedeSessione, erroreDominio, hashToken } = require('../middleware/sessione');
const cura = require('../../cura');
const library = require('../../library');

const router = express.Router();

// La chiave Stremio è lunga ma non infinita: oltre questo tetto è una richiesta malformata,
// non una credenziale da mandare in rete.
const CHIAVE_STREMIO_MAX = 1024;
const ETICHETTA_MAX = 80;

/** Il flag si legge a ogni richiesta: in test e in dev si può accendere/spegnere senza riavvio. */
function agenteAbilitato() {
    return process.env.AGENT_API === 'on';
}

// Rate limit dedicato alle rotte di auth: sono l'unica porta che parla con Stremio e conia
// token, e il costo di un abuso è una raffica di login verso l'account Stremio dell'utente.
const limitatoreAuth = rateLimit({
    windowMs: 15 * 60 * 1000,
    limit: 20,
    standardHeaders: true,
    legacyHeaders: false,
    handler: (_req, res) => erroreDominio(
        res,
        429,
        'non_disponibile',
        'Troppi tentativi di autenticazione. Riprova tra qualche minuto.'
    )
});

// Spento il flag, il router non esiste: 404 con il formato d'errore del repo.
router.use((req, res, next) => {
    if (!agenteAbilitato()) {
        return erroreDominio(res, 404, 'non_trovato', 'Risorsa non trovata.');
    }
    next();
});

/**
 * Verifica una chiave Stremio contro Stremio stesso (`GetUser`): non ci si fida della stringa.
 * Restituisce l'utente Stremio, `null` se la chiave è rifiutata, e solleva se Stremio è giù.
 */
async function verificaChiaveStremio(authKey) {
    let risposta;
    try {
        risposta = await stremioClient.post('/api/getUser', {
            type: 'GetUser',
            authKey
        }, { timeout: 10000 });
    } catch (err) {
        const stato = err?.response?.status;
        // Stremio ha risposto «no» alla credenziale: non è un guasto del servizio.
        if (stato === 400 || stato === 401 || stato === 403) return null;
        throw err;
    }

    const dati = risposta?.data;
    if (dati?.error) return null;
    const utente = dati?.result;
    if (!utente || (!utente._id && !utente.email)) return null;
    return utente;
}

/**
 * POST /api/agent/v1/auth
 * Body: { stremioAuthKey, label? }
 * Restituisce { token, userId, profiles, activeProfileId }. Il token in chiaro esiste solo qui.
 */
async function authHandler(req, res) {
    const corpo = req.body || {};
    const stremioAuthKey = typeof corpo.stremioAuthKey === 'string' ? corpo.stremioAuthKey.trim() : '';
    if (!stremioAuthKey || stremioAuthKey.length > CHIAVE_STREMIO_MAX) {
        return erroreDominio(res, 400, 'richiesta_non_valida', 'stremioAuthKey mancante o non valida.');
    }

    let label = null;
    if (corpo.label !== undefined && corpo.label !== null) {
        if (typeof corpo.label !== 'string' || corpo.label.trim().length > ETICHETTA_MAX) {
            return erroreDominio(res, 400, 'richiesta_non_valida', `label non valida (massimo ${ETICHETTA_MAX} caratteri).`);
        }
        label = corpo.label.trim() || null;
    }

    let utenteStremio;
    try {
        utenteStremio = await verificaChiaveStremio(stremioAuthKey);
    } catch (err) {
        console.error('[AgentAuth] Verifica chiave Stremio fallita:', err.message);
        return erroreDominio(res, 503, 'motore_giu', 'Impossibile verificare la chiave con Stremio.');
    }
    if (!utenteStremio) {
        return erroreDominio(res, 401, 'non_autenticato', 'Chiave Stremio non valida.');
    }

    try {
        const email = typeof utenteStremio.email === 'string' ? utenteStremio.email.trim() : null;
        // Solo account già esistenti: una chiave valida per Stremio ma senza account YACA non
        // deve crearne uno (l'accesso non è registrazione).
        const account = await trovaAccountPerEmailOAuthKey({ email, stremioAuthKey });
        if (!account?.userId) {
            return erroreDominio(res, 401, 'non_autenticato', 'Nessun account YACA associato a questa chiave Stremio.');
        }

        const addonConfig = account.addonUuid
            ? await AddonConfig.findOne({ uuid: account.addonUuid }).lean()
            : null;
        const profiles = (addonConfig?.profiles || []).map(p => ({
            ...p,
            id: p.id || p._id?.toString()
        }));
        const activeProfileId = risolviProfiloAttivo({ addonConfig, profiles });

        const token = crypto.randomBytes(32).toString('base64url');
        await AgentToken.create({
            tokenHash: hashToken(token),
            userId: account.userId,
            label,
            createdAt: new Date(),
            lastUsedAt: null,
            revokedAt: null
        });

        return res.json({
            token,
            userId: account.userId,
            profiles,
            activeProfileId
        });
    } catch (err) {
        console.error('[AgentAuth] Errore emissione token:', err.message);
        return erroreDominio(res, 500, 'non_disponibile', 'Impossibile emettere il token.');
    }
}

/**
 * POST /api/agent/v1/auth/revoke
 * Revoca il token corrente (quello che ha autenticato questa richiesta). Con un cookie di
 * sessione non c'è nessun token agente da revocare: 401.
 */
async function revokeHandler(req, res) {
    const tokenHash = req.agentTokenHash;
    if (!tokenHash) {
        return erroreDominio(res, 401, 'non_autenticato', 'Nessun token agente da revocare.');
    }
    try {
        await AgentToken.updateOne(
            { tokenHash, revokedAt: null },
            { $set: { revokedAt: new Date() } }
        );
        return res.json({ success: true });
    } catch (err) {
        console.error('[AgentAuth] Errore revoca token:', err.message);
        return erroreDominio(res, 500, 'non_disponibile', 'Impossibile revocare il token.');
    }
}

router.post('/auth', limitatoreAuth, authHandler);
router.post('/auth/revoke', limitatoreAuth, richiedeSessione, revokeHandler);

/**
 * Le rotte della cura (ticket 13–15, 21). Tutte parlano con la porta del modulo `src/cura`:
 * nessuna rotta tocca i modelli, e ogni errore di dominio esce nel formato unico
 * `{ error: { code, message } }`. L'identità viene solo da `richiedeSessione`; `profileId`
 * è verificato dalla porta come appartenente all'account (altrimenti 404 `non_trovato`).
 */
function eseguiRotta(handler) {
    return async (req, res) => {
        try {
            const esito = await handler(req);
            return res.json(esito);
        } catch (err) {
            if (err && err.name === 'ErroreCura' && err.code) {
                return erroreDominio(res, err.status || 400, err.code, err.message);
            }
            console.error(`[AgentCura] ${req.method} ${req.path} fallita:`, err?.message || err);
            return erroreDominio(res, 500, 'non_disponibile', 'Servizio non disponibile.');
        }
    };
}

function profiloDaRichiesta(req) {
    const dallaQuery = req.query ? req.query.profileId : undefined;
    const dalCorpo = req.body ? req.body.profileId : undefined;
    return dallaQuery !== undefined ? dallaQuery : dalCorpo;
}

router.get('/cure', richiedeSessione, eseguiRotta(req => cura.leggiCura({
    userId: req.utenteId,
    profileId: profiloDaRichiesta(req)
})));

router.put('/cure', richiedeSessione, eseguiRotta(req => cura.scriviCura({
    userId: req.utenteId,
    profileId: profiloDaRichiesta(req),
    operazioni: req.body ? req.body.operazioni : undefined,
    expectedVersion: req.body ? req.body.expectedVersion : undefined
})));

router.post('/compile', richiedeSessione, eseguiRotta(req => cura.compila({
    userId: req.utenteId,
    profileId: profiloDaRichiesta(req)
})));

router.get('/istantanee', richiedeSessione, eseguiRotta(req => cura.elencaIstantanee({
    userId: req.utenteId,
    profileId: profiloDaRichiesta(req)
})));

router.post('/istantanee/:istantaneaId/attiva', richiedeSessione, eseguiRotta(req => cura.tornaAIstantanea({
    userId: req.utenteId,
    profileId: profiloDaRichiesta(req),
    istantaneaId: req.params.istantaneaId
})));

router.get('/state', richiedeSessione, eseguiRotta(req => cura.leggiStato({
    userId: req.utenteId,
    profileId: profiloDaRichiesta(req)
})));

router.get('/seeds', richiedeSessione, eseguiRotta(req => cura.leggiSemi({
    userId: req.utenteId,
    profileId: profiloDaRichiesta(req)
})));

router.get('/rows', richiedeSessione, eseguiRotta(req => cura.leggiRighe({
    userId: req.utenteId,
    profileId: profiloDaRichiesta(req)
})));

/**
 * I fatti dell'agente (ticket 18): `POST /signals` e `DELETE /signals`.
 *
 * **Perché passano dalla libreria.** I segnali sono fatti, e i fatti sono della libreria:
 * qui non si tocca nessun modello, si chiama `library.scriviSegnaleAgente` /
 * `library.rimuoviSegnaleAgente`, che scrive con l'etichetta `source: 'agent'` e sa disfarla.
 *
 * **Perché il profilo si verifica qui.** `profileId` arriva dal client: appartiene
 * all'account della sessione o è 404 `non_trovato`, mai un profilo di qualcun altro.
 * Senza `profileId` si parla del profilo ATTIVO dell'account (non del primo della lista).
 *
 * **Perché nessun conflitto con la sincronizzazione.** Vince il segnale più forte, regola che
 * vive già nella libreria e in `ProfileBuilder`: questi segnali convivono con quelli di
 * Stremio e non vengono cancellati da una sync.
 */
function eseguiRottaSegnale(handler) {
    return async (req, res) => {
        try {
            const esito = await handler(req, res);
            // Il gestore può aver già risposto da sé (un errore di dominio): in quel caso non si
            // riscrive sopra.
            if (res.headersSent) return undefined;
            return res.json(esito);
        } catch (err) {
            if (err && err.name === 'ErroreSegnale' && err.code) {
                return erroreDominio(res, err.status || 400, err.code, err.message);
            }
            console.error(`[AgentSegnali] ${req.method} ${req.path} fallita:`, err?.message || err);
            return erroreDominio(res, 500, 'non_disponibile', 'Servizio non disponibile.');
        }
    };
}

/**
 * Il profilo su cui si scrive: quello chiesto (se è dell'account) o l'attivo.
 * Restituisce `null` se il profilo chiesto non esiste fra quelli dell'account.
 */
async function profiloDiAccount(userId, richiesto) {
    const profili = await profiliDi(userId);
    const elenco = (Array.isArray(profili) ? profili : []).filter(p => p && p.id !== undefined && p.id !== null);
    const chiesto = richiesto === undefined || richiesto === null ? '' : String(richiesto).trim();

    if (chiesto) {
        return elenco.find(p => String(p.id) === chiesto) || null;
    }

    let attivo = null;
    try {
        attivo = (await contestoDi({ userId }))?.profileId || null;
    } catch (_err) {
        attivo = null;
    }
    return elenco.find(p => String(p.id) === String(attivo)) || elenco[0] || null;
}

async function segnaliPostHandler(req, res) {
    const corpo = req.body || {};
    const profilo = await profiloDiAccount(req.utenteId, corpo.profileId);
    if (!profilo) {
        return erroreDominio(res, 404, 'non_trovato', 'Profilo non trovato.');
    }
    return library.scriviSegnaleAgente({
        userId: req.utenteId,
        profileId: String(profilo.id),
        tmdbId: corpo.tmdbId,
        tipo: corpo.tipo,
        at: corpo.at
    });
}

async function segnaliDeleteHandler(req, res) {
    const query = req.query || {};
    const profilo = await profiloDiAccount(req.utenteId, query.profileId);
    if (!profilo) {
        return erroreDominio(res, 404, 'non_trovato', 'Profilo non trovato.');
    }
    return library.rimuoviSegnaleAgente({
        userId: req.utenteId,
        profileId: String(profilo.id),
        tmdbId: query.tmdbId,
        tipo: query.tipo
    });
}

router.post('/signals', richiedeSessione, eseguiRottaSegnale(segnaliPostHandler));
router.delete('/signals', richiedeSessione, eseguiRottaSegnale(segnaliDeleteHandler));

module.exports = router;
module.exports.agenteAbilitato = agenteAbilitato;
module.exports.authHandler = authHandler;
module.exports.revokeHandler = revokeHandler;
module.exports.segnaliPostHandler = segnaliPostHandler;
module.exports.segnaliDeleteHandler = segnaliDeleteHandler;
