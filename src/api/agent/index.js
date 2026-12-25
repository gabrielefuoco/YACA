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
const UserConfig = require('../../models/UserConfig');
const { risolviProfiloAttivo, profiliDi, contestoDi, vistaProfilo } = require('../../profile');
const cataloghiManuali = require('../../profile/cataloghiManuali');
const { richiedeSessione, erroreDominio, hashToken } = require('../middleware/sessione');
const cura = require('../../cura');
const library = require('../../library');
const graphClient = require('../../clients/graphClient');
const { bumpEpochLetture } = require('../../cache/epochLetture');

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
        const grezzi = (addonConfig?.profiles || []).map(p => ({
            ...p,
            id: p.id || p._id?.toString()
        }));
        const activeProfileId = risolviProfiloAttivo({ addonConfig, profiles: grezzi });
        // Riusa la forma di `elencaProfili` senza rileggere Mongo: `tipo` normalizzato e `attivo`.
        const profiles = grezzi.map(p => ({
            ...vistaProfilo(p),
            attivo: String(p.id) === String(activeProfileId)
        }));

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
            // Ogni scrittura invalida le letture memoizzate (/state, /seeds, sospetti).
            if (req.method !== 'GET') bumpEpochLetture();
            return res.json(esito);
        } catch (err) {
            if (err && err.name === 'ErroreCura' && err.code) {
                return erroreDominio(res, err.status || 400, err.code, err.message, err.details || null);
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

function origineDaRichiesta(req) {
    return req.agentTokenHash ? 'agente' : 'pannello';
}

router.get('/cure', richiedeSessione, eseguiRotta(req => cura.leggiCura({
    userId: req.utenteId,
    profileId: profiloDaRichiesta(req)
})));

router.get('/cure/storico', richiedeSessione, eseguiRotta(req => cura.leggiStoricoCura({
    userId: req.utenteId,
    profileId: profiloDaRichiesta(req),
    limit: req.query ? req.query.limit : undefined
})));

router.put('/cure', richiedeSessione, eseguiRotta(req => cura.scriviCura({
    userId: req.utenteId,
    profileId: profiloDaRichiesta(req),
    operazioni: req.body ? req.body.operazioni : undefined,
    expectedVersion: req.body ? req.body.expectedVersion : undefined,
    origine: origineDaRichiesta(req)
})));

router.patch('/cure', richiedeSessione, eseguiRotta(req => cura.patchCura({
    userId: req.utenteId,
    profileId: profiloDaRichiesta(req),
    expectedVersion: req.body ? req.body.expectedVersion : undefined,
    aggiungi: req.body ? req.body.aggiungi : undefined,
    aggiorna: req.body ? req.body.aggiorna : undefined,
    rimuovi: req.body ? req.body.rimuovi : undefined,
    ordina: req.body ? req.body.ordina : undefined,
    origine: origineDaRichiesta(req)
})));

router.post('/compile', richiedeSessione, eseguiRotta(req => cura.compila({
    userId: req.utenteId,
    profileId: profiloDaRichiesta(req),
    opzioni: req.body ? req.body.opzioni : undefined
})));

// Nessuna rotta `/istantanee*`: le istantanee di profilo non esistono più (handoff v7).
// La home del profilo è una sola, quella scritta da `POST /compile`.
router.get('/state', richiedeSessione, eseguiRotta(req => cura.leggiStato({
    userId: req.utenteId,
    profileId: profiloDaRichiesta(req),
    timings: booleanoDaQuery(req.query ? req.query.timings : null)
})));

function booleanoDaQuery(valore) {
    const v = String(valore ?? '').trim().toLowerCase();
    return v === '1' || v === 'true' || v === 'si';
}

/**
 * GET /api/agent/v1/cataloghi/storico?limit= — log leggero di attivazioni/ordine dei
 * cataloghi del profilo (handoff v8 §7): `[{ il, configVersion, origine, cambi }]`.
 */
router.get('/cataloghi/storico', richiedeSessione, eseguiRotta(req => {
    const { leggiStoricoCataloghi } = require('../../profile/cataloghiEsplora');
    return leggiStoricoCataloghi({
        userId: req.utenteId,
        profileId: profiloDaRichiesta(req),
        limit: req.query ? req.query.limit : undefined
    });
}));

function vuotaDettagliDaRichiesta(req) {
    const q = req.query || {};
    const d = String(q.dettagli ?? '').trim().toLowerCase();
    const a = String(q.arricchisci ?? '').trim().toLowerCase();
    return d === '1' || d === 'true' || a === 'semi' || a === '1' || a === 'true';
}

router.get('/seeds', richiedeSessione, eseguiRotta(req => cura.leggiSemi({
    userId: req.utenteId,
    profileId: profiloDaRichiesta(req),
    dettagli: vuotaDettagliDaRichiesta(req)
})));

router.get('/rows', richiedeSessione, eseguiRotta(req => cura.leggiRighe({
    userId: req.utenteId,
    profileId: profiloDaRichiesta(req),
    dettagli: vuotaDettagliDaRichiesta(req),
    includiNascoste: booleanoDaQuery(req.query ? (req.query.nascoste ?? req.query.includiNascoste) : null)
})));

router.post('/semi/dettagli', richiedeSessione, eseguiRotta(req => cura.leggiDettagliSemi({
    chiavi: req.body ? req.body.chiavi : undefined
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
            if (req.method !== 'GET') bumpEpochLetture();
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
        medium: corpo.medium,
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
        medium: query.medium,
        tipo: query.tipo
    });
}

async function segnaliIgnoraPostHandler(req, res) {
    const corpo = req.body || {};
    const profilo = await profiloDiAccount(req.utenteId, corpo.profileId);
    if (!profilo) {
        return erroreDominio(res, 404, 'non_trovato', 'Profilo non trovato.');
    }
    return library.ignoraSeme({
        userId: req.utenteId,
        profileId: String(profilo.id),
        chiave: corpo.chiave,
        motivo: corpo.motivo
    });
}

async function segnaliIgnoraDeleteHandler(req, res) {
    const query = req.query || {};
    const profilo = await profiloDiAccount(req.utenteId, query.profileId);
    if (!profilo) {
        return erroreDominio(res, 404, 'non_trovato', 'Profilo non trovato.');
    }
    return library.rimuoviIgnoraSeme({
        userId: req.utenteId,
        profileId: String(profilo.id),
        chiave: query.chiave
    });
}

async function segnaliOverridePostHandler(req, res) {
    const corpo = req.body || {};
    const profilo = await profiloDiAccount(req.utenteId, corpo.profileId);
    if (!profilo) {
        return erroreDominio(res, 404, 'non_trovato', 'Profilo non trovato.');
    }
    return library.overrideSeme({
        userId: req.utenteId,
        profileId: String(profilo.id),
        da: corpo.da,
        a: corpo.a,
        chiave: corpo.chiave,
        medium: corpo.medium,
        motivo: corpo.motivo
    });
}

router.post('/signals', richiedeSessione, eseguiRottaSegnale(segnaliPostHandler));
router.delete('/signals', richiedeSessione, eseguiRottaSegnale(segnaliDeleteHandler));
router.post('/signals/ignora', richiedeSessione, eseguiRottaSegnale(segnaliIgnoraPostHandler));
router.delete('/signals/ignora', richiedeSessione, eseguiRottaSegnale(segnaliIgnoraDeleteHandler));
router.post('/signals/override', richiedeSessione, eseguiRottaSegnale(segnaliOverridePostHandler));

/**
 * Le rotte delle spiegazioni (ticket 23): `POST /explain` e `GET /neighbors`.
 *
 * **Perché esistono.** Rispondono alle due domande dell'agente in chat: «perché questo titolo
 * è in questa riga?» (contributi PPR per seme da `POST /spiegazione`, ticket 19) e «chi
 * somiglia a questo titolo?» (lettura diretta da `POST /vicini`). Nessuna seconda camminata
 * sul grafo, nessun sidecar di canali: i semi della riga si leggono dalla porta di `src/cura`,
 * medium e titoli dall'indice esistente.
 */
const NEIGHBORS_K_DEFAULT = 20;
// Il tetto rispecchia la matrice precalcolata `vicini-top100.npz` del motore.
const NEIGHBORS_K_MAX = 100;

function parseTmdbId(valore) {
    if (valore === undefined || valore === null || valore === '') return null;
    const numero = Number(valore);
    return Number.isInteger(numero) && numero > 0 ? numero : null;
}

function normalizzaMedium(valore) {
    if (valore === undefined || valore === null || valore === '') return null;
    const pulito = String(valore).trim().toLowerCase();
    if (pulito === 'movie') return 'movie';
    if (pulito === 'series' || pulito === 'tv') return 'series';
    return undefined;
}

function estraiTitolo(riga) {
    return riga?.title || riga?.name || riga?.original_title || riga?.original_name || null;
}

function caricaIndice() {
    try {
        const indice = require('../../indice');
        return indice && typeof indice.getById === 'function' ? indice : null;
    } catch (_err) {
        return null;
    }
}

async function cercaInIndice(indice, tmdbId, mediumRichiesto) {
    if (!indice) return null;
    const tipi = mediumRichiesto === 'series'
        ? ['tv']
        : mediumRichiesto === 'movie'
            ? ['movie']
            : ['movie', 'tv'];

    for (const tipo of tipi) {
        try {
            const riga = await indice.getById(tmdbId, tipo);
            if (riga) {
                return {
                    medium: tipo === 'tv' ? 'series' : 'movie',
                    titolo: estraiTitolo(riga),
                    riga
                };
            }
        } catch (_err) {
            return null;
        }
    }
    return null;
}

function versioniRisposta(versioniMotore) {
    return {
        artefatto: versioniMotore?.artefatto ?? null,
        ricetta: versioniMotore?.ricetta ?? null
    };
}

function erroreDalMotore(res, err) {
    const stato = err?.response?.status;
    if (stato === 400) {
        const messaggio = err?.response?.data?.errore
            || err?.response?.data?.error?.message
            || 'Richiesta non valida per il motore.';
        return erroreDominio(res, 400, 'richiesta_non_valida', messaggio);
    }
    console.error('[AgentSpiegazioni] Chiamata al motore fallita:', err?.message || err);
    return erroreDominio(res, 503, 'motore_giu', 'Il motore non è raggiungibile.');
}

async function explainHandler(req, res) {
    const corpo = req.body || {};
    const profilo = await profiloDiAccount(req.utenteId, corpo.profileId);
    if (!profilo) {
        return erroreDominio(res, 404, 'non_trovato', 'Profilo non trovato.');
    }

    // Accetta sia `candidato: { tmdbId, medium? }`, sia `candidato: tmdbId`, sia `tmdbId` top-level.
    let candidatoTmdbId = null;
    let candidatoMedium = null;
    if (corpo.candidato && typeof corpo.candidato === 'object') {
        candidatoTmdbId = parseTmdbId(corpo.candidato.tmdbId);
        candidatoMedium = normalizzaMedium(corpo.candidato.medium);
    } else if (corpo.candidato !== undefined && corpo.candidato !== null) {
        candidatoTmdbId = parseTmdbId(corpo.candidato);
    } else {
        candidatoTmdbId = parseTmdbId(corpo.tmdbId);
        candidatoMedium = normalizzaMedium(corpo.medium);
    }

    if (!candidatoTmdbId) {
        return erroreDominio(res, 400, 'richiesta_non_valida', 'candidato mancante o non valido.');
    }
    if (candidatoMedium === undefined) {
        return erroreDominio(res, 400, 'richiesta_non_valida', 'medium del candidato non valido.');
    }

    const haRowId = corpo.rowId !== undefined && corpo.rowId !== null && String(corpo.rowId).trim() !== '';
    let semiGrezzi = null;

    if (haRowId) {
        const rowId = String(corpo.rowId).trim();
        const home = await cura.homeCorrente({
            userId: req.utenteId,
            profileId: String(profilo.id)
        });
        if (!home) {
            return erroreDominio(res, 404, 'non_trovato', 'Nessuna home compilata per questo profilo.');
        }
        const riga = (Array.isArray(home.righe) ? home.righe : [])
            .find(r => r && String(r.rowId) === rowId);
        if (!riga) {
            return erroreDominio(res, 404, 'non_trovato', `Riga non trovata: ${rowId}.`);
        }
        semiGrezzi = Array.isArray(riga.semi) ? riga.semi : [];
        if (semiGrezzi.length === 0) {
            return erroreDominio(res, 400, 'richiesta_non_valida', 'La riga non contiene semi.');
        }
    } else if (Array.isArray(corpo.semi)) {
        if (corpo.semi.length === 0) {
            return erroreDominio(res, 400, 'richiesta_non_valida', 'semi non può essere vuoto.');
        }
        semiGrezzi = corpo.semi;
    } else {
        return erroreDominio(res, 400, 'richiesta_non_valida', 'Indicare rowId oppure semi.');
    }

    const indice = caricaIndice();
    if (!indice) {
        return erroreDominio(res, 500, 'non_disponibile', "L'indice non è disponibile per risolvere i semi.");
    }

    const visti = new Set();
    const semiRisolti = [];
    const infoPerId = new Map();
    for (const grezzo of semiGrezzi) {
        const id = parseTmdbId(grezzo);
        if (!id) {
            return erroreDominio(res, 400, 'richiesta_non_valida', 'Seme non valido: serve un intero positivo.');
        }
        if (visti.has(id)) continue;
        visti.add(id);

        const trovato = await cercaInIndice(indice, id, null);
        if (!trovato) {
            return erroreDominio(res, 400, 'richiesta_non_valida', `Seme sconosciuto: ${id} non esiste nell'indice.`);
        }
        infoPerId.set(id, trovato);
        semiRisolti.push({
            key: `${trovato.medium === 'series' ? 'tv' : 'movie'}:${id}`,
            tmdbId: id,
            medium: trovato.medium,
            plays: 1
        });
    }

    let candidatoPerMotore = { tmdbId: candidatoTmdbId };
    if (candidatoMedium) {
        candidatoPerMotore.medium = candidatoMedium;
        candidatoPerMotore.key = `${candidatoMedium === 'series' ? 'tv' : 'movie'}:${candidatoTmdbId}`;
    } else {
        const trovatoCand = await cercaInIndice(indice, candidatoTmdbId, null);
        if (trovatoCand) {
            candidatoPerMotore.medium = trovatoCand.medium;
            candidatoPerMotore.key = `${trovatoCand.medium === 'series' ? 'tv' : 'movie'}:${candidatoTmdbId}`;
        }
    }

    let esitoMotore;
    try {
        esitoMotore = await graphClient.spiegazione({
            semi: semiRisolti,
            candidato: candidatoPerMotore
        });
    } catch (err) {
        return erroreDalMotore(res, err);
    }

    const contributiGrezzi = Array.isArray(esitoMotore?.contributi) ? esitoMotore.contributi : [];
    const contributi = await Promise.all(contributiGrezzi.map(async voce => {
        const id = Number(voce?.tmdbId);
        let info = infoPerId.get(id);
        if (!info && Number.isFinite(id) && id > 0) {
            info = await cercaInIndice(indice, id, voce?.key && String(voce.key).startsWith('tv:') ? 'series' : null);
        }
        return {
            tmdbId: id,
            titolo: info?.titolo ?? null,
            peso: Number(voce?.peso) || 0,
            attivazione: Number(voce?.attivazione) || 0,
            contributo: Number(voce?.contributo) || 0
        };
    }));
    contributi.sort((a, b) => b.contributo - a.contributo);

    return res.json({
        versioni: versioniRisposta(esitoMotore?.versioni),
        punteggio: Number(esitoMotore?.punteggio) || 0,
        contributi
    });
}

async function neighborsHandler(req, res) {
    const query = req.query || {};
    const profilo = await profiloDiAccount(req.utenteId, query.profileId);
    if (!profilo) {
        return erroreDominio(res, 404, 'non_trovato', 'Profilo non trovato.');
    }

    const tmdbId = parseTmdbId(query.tmdbId);
    if (!tmdbId) {
        return erroreDominio(res, 400, 'richiesta_non_valida', 'tmdbId mancante o non valido.');
    }

    let k = NEIGHBORS_K_DEFAULT;
    if (query.k !== undefined && query.k !== null && query.k !== '') {
        const kNum = Number(query.k);
        if (!Number.isInteger(kNum) || kNum < 1 || kNum > NEIGHBORS_K_MAX) {
            return erroreDominio(res, 400, 'richiesta_non_valida', `k deve essere un intero tra 1 e ${NEIGHBORS_K_MAX}.`);
        }
        k = kNum;
    }

    let medium = normalizzaMedium(query.medium);
    if (medium === undefined) {
        return erroreDominio(res, 400, 'richiesta_non_valida', 'medium non valido.');
    }

    const indice = caricaIndice();
    if (!medium) {
        if (!indice) {
            return erroreDominio(res, 500, 'non_disponibile', "L'indice non è disponibile per risolvere il medium.");
        }
        const trovato = await cercaInIndice(indice, tmdbId, null);
        if (!trovato) {
            return erroreDominio(res, 400, 'richiesta_non_valida', `Titolo sconosciuto: ${tmdbId} non esiste nell'indice.`);
        }
        medium = trovato.medium;
    }

    let esitoMotore;
    try {
        esitoMotore = await graphClient.vicini({
            semi: [{ tmdbId, medium }],
            medium,
            cap: k
        });
    } catch (err) {
        return erroreDalMotore(res, err);
    }

    const vicini = Array.isArray(esitoMotore?.vicini) ? esitoMotore.vicini : [];
    const titoli = await Promise.all(vicini.map(async v => {
        const id = Number(v?.tmdbId);
        const m = v?.medium === 'tv' ? 'series' : (v?.medium || medium);
        const trovato = Number.isFinite(id) && id > 0 ? await cercaInIndice(indice, id, m) : null;
        return {
            tmdbId: id,
            titolo: trovato?.titolo ?? null,
            medium: m,
            punteggio: Number(v?.punteggio) || 0
        };
    }));

    // `esitoMotore.versioni` riporta le versioni dell'artefatto vicini, non quelle di `/health`:
    // per coerenza con `/state` e le altre rotte si espongono sempre le versioni di `/health`.
    let versioniHealth = typeof graphClient.getGraphHealthVersionsCached === 'function'
        ? graphClient.getGraphHealthVersionsCached()
        : null;
    if (!versioniHealth && typeof graphClient.getGraphHealthVersions === 'function') {
        versioniHealth = await graphClient.getGraphHealthVersions();
    }

    return res.json({
        versioni: versioniRisposta(versioniHealth),
        titoli
    });
}

router.post('/explain', richiedeSessione, explainHandler);
router.get('/neighbors', richiedeSessione, neighborsHandler);

/**
 * Cataloghi manuali («creazioni» con lista esplicita di titoli tipizzati `movie:<id>` / `tv:<id>`).
 * Indipendenti dalla cura: vivono in `AddonConfig.customCatalogs` e compaiono in Esplora sotto
 * `gruppi.creazioni`.
 */
function eseguiRottaCatalogoManuale(handler, statusSuccesso = 200) {
    return async (req, res) => {
        try {
            const userConfig = await UserConfig.resolveUserConfig(req.utenteId);
            const esito = await handler(req, userConfig);
            return res.status(statusSuccesso).json(esito);
        } catch (err) {
            if (err && (err.name === 'ErroreCatalogoManuale' || err.code) && err.status) {
                return erroreDominio(res, err.status, err.code || 'richiesta_non_valida', err.message);
            }
            console.error(`[AgentCataloghiManuali] ${req.method} ${req.path} fallita:`, err?.message || err);
            return erroreDominio(res, 500, 'non_disponibile', 'Servizio non disponibile.');
        }
    };
}

router.get('/cataloghi-manuali', richiedeSessione, eseguiRottaCatalogoManuale((req, userConfig) =>
    cataloghiManuali.elencaCataloghiManuali({
        userConfig,
        profileId: profiloDaRichiesta(req)
    })
));

router.post('/cataloghi-manuali', richiedeSessione, eseguiRottaCatalogoManuale((req, userConfig) =>
    cataloghiManuali.creaCatalogoManuale({
        userConfig,
        profileId: profiloDaRichiesta(req),
        nome: req.body?.nome,
        tipo: req.body?.tipo,
        titoli: req.body?.titoli
    }), 201
));

router.patch('/cataloghi-manuali/:id', richiedeSessione, eseguiRottaCatalogoManuale((req, userConfig) =>
    cataloghiManuali.modificaCatalogoManuale({
        userConfig,
        id: req.params.id,
        profileId: profiloDaRichiesta(req),
        nome: req.body?.nome,
        tipo: req.body?.tipo,
        titoli: req.body?.titoli
    })
));

router.delete('/cataloghi-manuali/:id', richiedeSessione, eseguiRottaCatalogoManuale((req, userConfig) =>
    cataloghiManuali.eliminaCatalogoManuale({
        userConfig,
        id: req.params.id,
        profileId: profiloDaRichiesta(req)
    })
));

// Handoff v6: rotte dell'account Stremio (addon, libreria Datastore, sotto-profili).
// Registrate qui perché condividono `richiedeSessione` e la verifica di proprietà del profilo.
require('./stremio').registraRotteStremio(router, { profiloDiAccount });

module.exports = router;
module.exports.agenteAbilitato = agenteAbilitato;
module.exports.authHandler = authHandler;
module.exports.revokeHandler = revokeHandler;
module.exports.segnaliPostHandler = segnaliPostHandler;
module.exports.segnaliDeleteHandler = segnaliDeleteHandler;
module.exports.explainHandler = explainHandler;
module.exports.neighborsHandler = neighborsHandler;
module.exports.NEIGHBORS_K_MAX = NEIGHBORS_K_MAX;
