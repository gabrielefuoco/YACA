const express = require('express');
const router = express.Router();
const { richiedeSessione, erroreDominio } = require('./middleware/sessione');

// Ogni rotta di dominio richiede la sessione: l'utente è sempre req.utenteId
router.use(richiedeSessione);

const UserConfig = require('../models/UserConfig');
const { accountDi } = require('../configurazione');
const AddonConfig = require('../models/AddonConfig');
const TasteProfile = require('../models/TasteProfile');
const { getHeroUiGroups } = require('../catalog/registry');
const {
    leggiLibreria,
    trovaItemLibreria,
    trovaItemLibreriaCanonico,
    salvaItemLibreria,
    applyDuplicateMarks,
    previewWatchedLibrary,
    removeWatchedLibrary,
    salvaOrdineLibreria,
    LibraryConverterService,
    LibrarySyncService,
    leggiRegoleSemi,
    ignoraSeme,
    overrideSeme,
    ErroreSegnale
} = require('../library');
const {
    normalizzaVoceLibreria,
    applicaOverrideLibreria,
    arricchisciConTipoIncoerente
} = require('../library/diagnostica');
const { syncAllStremioData, updateStremioAddonCollection } = require('../stremio');
const { hybridRecommendationsCache } = require('../cache/cacheInstances');

/**
 * GET /api/profilo
 * Restituisce i dati necessari a disegnare la dashboard: anagrafica, profili,
 * cataloghi attivi, chiavi API (mascherate) e heroCatalogs.
 * I dati pesanti (libreria, stato della sincronizzazione, anteprima) stanno su rotte dedicate.
 */
router.get('/', async (req, res) => {
    try {
        const user = await UserConfig.resolveUserConfig(req.utenteId);
        if (!user) {
            return erroreDominio(res, 404, 'non_trovato', 'Profilo utente non trovato.');
        }

        const safeApiKeys = {
            stremio: Boolean(user.apiKeys?.stremio),
            tmdb: user.apiKeys?.tmdb || null,
            trakt: Boolean(user.apiKeys?.trakt),
            traktExpiresAt: user.apiKeys?.traktExpiresAt || null
        };

        const { getCachedProfileShelves } = require('../pool');
        const { resolveProfileShelves } = require('../stremio');
        const { risolviProfiloAttivo } = require('../profile');
        const { chiaveCacheScaffali } = require('../cache/shelfKey');
        const activeProfId = risolviProfiloAttivo({
            requested: req.query.profileId ? String(req.query.profileId).trim() : undefined,
            userConfig: user
        });
        const profileObj = (user.profiles || []).find(p => String(p.id) === String(activeProfId));
        // La cache si legge con la STESSA chiave con cui si scrive (`chiaveCacheScaffali`), che
        // porta l'utente e la modalita'. Prima si leggeva con l'id nudo del profilo (`global`):
        // miss a ogni apertura, quindi si aspettava il grafo (~1,5-4 s x 2 medium) per un campo
        // — `heroCatalogs` — che la dashboard non usa per i cataloghi.
        const chiaveProfilo = chiaveCacheScaffali(activeProfId);
        let profileShelves = profileObj?.shelves
            || profileObj?.scaffali
            || getCachedProfileShelves(chiaveProfilo)
            || getCachedProfileShelves(activeProfId)
            || getCachedProfileShelves(user.userId);

        if (!profileShelves || profileShelves.length === 0) {
            // Niente attesa: la pagina si apre con quello che c'e', e il calcolo continua dietro.
            // Al primo aggiornamento gli scaffali sono in cache. Aspettare qui voleva dire tenere
            // fermo lo scheletro della dashboard per secondi, e restituire vuoto se il grafo era lento.
            profileShelves = [];
            Promise.resolve()
                .then(() => resolveProfileShelves({ userConfig: user, profileId: activeProfId }))
                .catch((err) => console.warn('[ProfiloAPI] scaffali in background falliti:', err.message));
        }

        return res.json({
            userId: user.userId,
            email: user.email || null,
            addonUuid: user.addonUuid || null,
            profiles: user.profiles || [],
            activeProfileId: activeProfId,
            configVersion: user.configVersion || null,
            customCatalogs: user.customCatalogs || [],
            apiKeys: safeApiKeys,
            artConfig: user.artConfig || null,
            heroCatalogs: getHeroUiGroups(profileShelves)
        });
    } catch (err) {
        console.error('[ProfiloAPI] Errore lettura profilo:', err.message);
        return erroreDominio(res, 500, 'non_disponibile', 'Impossibile caricare il profilo.');
    }
});

/**
 * GET /api/profilo/profili
 * L'anagrafica dei profili dell'account: id, nome, emoji, tipo, chi è attivo.
 */
router.get('/profili', async (req, res) => {
    try {
        const { elencaProfili } = require('../profile/anagrafica');
        return res.json(await elencaProfili({ userId: req.utenteId }));
    } catch (err) {
        return rispostaErroreDominio(res, err, 'Impossibile caricare i profili');
    }
});

/**
 * POST /api/profilo/profili
 * Body: { nome, emoji?, tipo? } — crea un profilo nuovo (non lo attiva).
 */
router.post('/profili', async (req, res) => {
    try {
        const { creaProfilo } = require('../profile/anagrafica');
        const risultato = await creaProfilo({
            userId: req.utenteId,
            nome: req.body?.nome,
            emoji: req.body?.emoji,
            tipo: req.body?.tipo
        });
        await propagaAStremio(req, risultato);
        return res.json(risultato);
    } catch (err) {
        return rispostaErroreDominio(res, err, 'Impossibile creare il profilo');
    }
});

/**
 * PATCH /api/profilo/profili/:profileId
 * Body: { nome?, emoji?, tipo? } — rinomina e/o cambia il tipo.
 * Il tipo è modificabile (ticket 01 §2): cambiarlo svuota la home corrente, la cura resta.
 */
router.patch('/profili/:profileId', async (req, res) => {
    try {
        const { rinominaProfilo, cambiaTipoProfilo } = require('../profile/anagrafica');
        const profileId = req.params.profileId;
        let risultato = null;
        if (req.body?.nome !== undefined || req.body?.emoji !== undefined) {
            risultato = await rinominaProfilo({
                userId: req.utenteId,
                profileId,
                nome: req.body?.nome,
                emoji: req.body?.emoji
            });
        }
        if (req.body?.tipo !== undefined) {
            const esitoTipo = await cambiaTipoProfilo({ userId: req.utenteId, profileId, tipo: req.body.tipo });
            risultato = risultato ? { ...esitoTipo, profilo: { ...esitoTipo.profilo, ...risultato.profilo, tipo: esitoTipo.profilo.tipo } } : esitoTipo;
        }
        if (!risultato) {
            return erroreDominio(res, 400, 'richiesta_non_valida', 'Serve almeno un campo fra `nome`, `emoji` e `tipo`.');
        }
        await propagaAStremio(req, risultato);
        return res.json(risultato);
    } catch (err) {
        return rispostaErroreDominio(res, err, 'Impossibile aggiornare il profilo');
    }
});

/**
 * DELETE /api/profilo/profili/:profileId
 * Elimina un profilo. L'ultimo non si elimina (400 dichiarato).
 */
router.delete('/profili/:profileId', async (req, res) => {
    try {
        const { eliminaProfilo } = require('../profile/anagrafica');
        const risultato = await eliminaProfilo({ userId: req.utenteId, profileId: req.params.profileId });
        await propagaAStremio(req, risultato);
        return res.json(risultato);
    } catch (err) {
        return rispostaErroreDominio(res, err, 'Impossibile eliminare il profilo');
    }
});

/**
 * POST /api/profilo/profili/:profileId/duplica
 * Body: { nome, ereditaSemiDa?: profileId, tipo?, emoji? } — crea un profilo nuovo
 * (non lo attiva; tipo `generale` salvo richiesta) e, se `ereditaSemiDa` è indicato,
 * copia i semi `WatchHistory` dal profilo sorgente senza toccarlo né copiare cura/home compilata.
 */
router.post('/profili/:profileId/duplica', async (req, res) => {
    try {
        const { duplicaProfilo } = require('../profile/anagrafica');
        const risultato = await duplicaProfilo({
            userId: req.utenteId,
            profileId: req.params.profileId,
            nome: req.body?.nome,
            emoji: req.body?.emoji,
            tipo: req.body?.tipo,
            ereditaSemiDa: req.body?.ereditaSemiDa
        });
        const cloneStremio = await clonaAddonSulSottoProfiloStremio(req, risultato);
        await propagaAStremio(req, risultato);
        return res.json(cloneStremio ? { ...risultato, stremioAddon: cloneStremio } : risultato);
    } catch (err) {
        return rispostaErroreDominio(res, err, 'Impossibile duplicare il profilo');
    }
});

/**
 * POST /api/profilo/profili/:profileId/attiva
 * Attiva un profilo: è lui a decidere cosa Stremio serve (un solo addon per account).
 */
router.post('/profili/:profileId/attiva', async (req, res) => {
    try {
        const { attivaProfilo } = require('../profile/anagrafica');
        const risultato = await attivaProfilo({ userId: req.utenteId, profileId: req.params.profileId });
        await propagaAStremio(req, risultato);
        return res.json(risultato);
    } catch (err) {
        return rispostaErroreDominio(res, err, 'Impossibile attivare il profilo');
    }
});

/**
 * Estensione `duplica` (handoff v6 §3): se `stremioProfiloDestinazione` è indicato e
 * l'account è Supporters, copia gli addon del sotto-profilo Stremio sorgente (quello
 * collegato al profilo duplicato, altrimenti il Master) in quello di destinazione e
 * collega il nuovo profilo YACA a quel sotto-profilo. Su account free o API assente:
 * `{ supportati: false }`, nessun errore (`stremioAddon` nella risposta).
 */
async function clonaAddonSulSottoProfiloStremio(req, risultato) {
    const destinazione = req.body?.stremioProfiloDestinazione;
    if (destinazione === undefined || destinazione === null || String(destinazione).trim() === '') return null;
    try {
        const account = await accountDi(req.utenteId).catch(() => null);
        const authKey = account?.apiKeys?.stremio;
        if (!authKey) return { supportati: false, copiati: 0, motivo: 'nessuna chiave Stremio' };

        const profiliStremio = require('../stremio/profiliStremio');
        let sorgenteId = null;
        if (account.addonUuid) {
            const documento = await documentoAddon(account.addonUuid).catch(() => null);
            const sorgente = (documento?.profiles || []).find(p => String(p.id) === String(req.params.profileId));
            sorgenteId = sorgente?.stremioProfiloId ? String(sorgente.stremioProfiloId) : null;
        }
        if (!sorgenteId) {
            const elenco = await profiliStremio.elencaProfili({ userId: req.utenteId, authKey });
            sorgenteId = elenco.profiloCorrente?.id ? String(elenco.profiloCorrente.id) : null;
        }
        if (!sorgenteId) return { supportati: false, copiati: 0, motivo: 'nessun sotto-profilo Stremio sorgente' };

        const esito = await profiliStremio.clonaAddonTraProfili({
            userId: req.utenteId,
            authKey,
            sorgenteStremioProfiloId: sorgenteId,
            destinazioneStremioProfiloId: String(destinazione).trim(),
            modalita: req.body?.stremioModalita
        });
        if (esito?.supportati) {
            const { impostaProfiloStremio } = require('../profile/anagrafica');
            await impostaProfiloStremio({
                userId: req.utenteId,
                profileId: risultato.profilo.id,
                stremioProfiloId: String(destinazione).trim()
            });
        }
        return esito;
    } catch (err) {
        return { supportati: false, copiati: 0, motivo: err?.message || 'clone addon non riuscito' };
    }
}

/**
 * Propagazione a Stremio (ticket 04): un cambio di manifest scrive la nuova
 * collezione con l'URL che porta il nuovo `configVersion`. Fire-and-forget: la
 * risposta HTTP non aspetta Stremio Cloud, il client vede al prossimo avvio.
 */
async function propagaAStremio(req, risultato) {
    if (!risultato?.manifestChanged) return;
    try {
        const account = await accountDi(req.utenteId).catch(() => null);
        if (!account?.apiKeys?.stremio) return;
        const hostUrl = req.context?.hostUrl || `${req.protocol}://${req.get('host')}`;
        const manifestUrl = `${hostUrl}/${req.utenteId}/${risultato.configVersion}/manifest.json`;
        updateStremioAddonCollection(account.apiKeys.stremio, manifestUrl)
            .catch(error => console.error('[ProfiloAPI] Aggiornamento Stremio fallito:', error.message));
    } catch (error) {
        console.error('[ProfiloAPI] Aggiornamento Stremio fallito:', error.message);
    }
}

/**
 * Legge il documento AddonConfig di un addonUuid, accettando sia una query Mongoose
 * (con `.lean()`) sia un documento già materializzato (mock dei test).
 */
async function documentoAddon(uuid) {
    if (!uuid) return null;
    const esito = AddonConfig.findOne({ uuid });
    const documento = esito && typeof esito.lean === 'function' ? await esito.lean() : await esito;
    return documento || null;
}

/** Forma d'errore unica per le rotte di dominio (400 dichiarato, mai un default). */
function rispostaErroreDominio(res, err, etichetta) {
    const status = err.status || 500;
    const code = err.code || (status === 400 ? 'richiesta_non_valida' : 'non_disponibile');
    if (status >= 500) console.error(`[ProfiloAPI] ${etichetta}:`, err.message);
    return erroreDominio(res, status, code, err.message || etichetta);
}

/**
 * GET /api/profilo/cataloghi
 * Tutto ciò che Esplora disegna per il profilo (query `?profileId=`): suggerimenti
 * del grafo (stesso resolver del manifest), watchlist, creazioni e «Tutti».
 * I gruppi vuoti sono omessi, non restituiti come `[]`.
 */
router.get('/cataloghi', async (req, res) => {
    try {
        const { elencaEsplora } = require('../profile/cataloghiEsplora');
        const user = await UserConfig.resolveUserConfig(req.utenteId);
        if (!user) {
            return erroreDominio(res, 404, 'non_trovato', 'Profilo utente non trovato.');
        }
        const soloAttivi = ['1', 'true', 'si'].includes(String(req.query?.soloAttivi ?? '').trim().toLowerCase());
        return res.json(await elencaEsplora(user, req.query?.profileId ?? null, { soloAttivi }));
    } catch (err) {
        return rispostaErroreDominio(res, err, 'Impossibile caricare i cataloghi');
    }
});

/**
 * POST /api/profilo/cataloghi/valuta
 * Body: { ids: string[], profileId?: string } — metriche di scelta (voto medio, quota sotto
 * 7, quota anime, esempi) calcolate dallo stesso serving/cache dell'anteprima.
 */
router.post('/cataloghi/valuta', async (req, res) => {
    try {
        const { valutaCataloghi } = require('../profile/cataloghiEsplora');
        const user = await UserConfig.resolveUserConfig(req.utenteId);
        if (!user) {
            return erroreDominio(res, 404, 'non_trovato', 'Profilo utente non trovato.');
        }
        return res.json(await valutaCataloghi({
            userConfig: user,
            ids: req.body?.ids,
            profileId: req.body?.profileId ?? null
        }));
    } catch (err) {
        return rispostaErroreDominio(res, err, 'Impossibile valutare i cataloghi');
    }
});

/**
 * POST /api/profilo/cataloghi/attiva
 * Body: { id: string, attivo: boolean, profileId?: string } — idempotente, in coda
 * all'attivazione. I cataloghi appartengono al profilo, non all'atto di attivarlo.
 */
router.post('/cataloghi/attiva', async (req, res) => {
    try {
        const { attivaCatalogo } = require('../profile/cataloghiEsplora');
        const user = await UserConfig.resolveUserConfig(req.utenteId);
        if (!user) {
            return erroreDominio(res, 404, 'non_trovato', 'Profilo utente non trovato.');
        }
        const risultato = await attivaCatalogo({
            userConfig: user,
            id: req.body?.id,
            attivo: req.body?.attivo,
            profileId: req.body?.profileId ?? null,
            origine: req.agentTokenHash ? 'agente' : 'pannello'
        });
        await propagaAStremio(req, risultato);
        return res.json(risultato);
    } catch (err) {
        return rispostaErroreDominio(res, err, 'Impossibile attivare il catalogo');
    }
});

/**
 * POST /api/profilo/cataloghi/ordine
 * Body: { ids: string[], profileId?: string } — permutazione esatta dei cataloghi
 * attivi del profilo.
 */
router.post('/cataloghi/ordine', async (req, res) => {
    try {
        const { riordinaCataloghi } = require('../profile/cataloghiEsplora');
        const user = await UserConfig.resolveUserConfig(req.utenteId);
        if (!user) {
            return erroreDominio(res, 404, 'non_trovato', 'Profilo utente non trovato.');
        }
        const risultato = await riordinaCataloghi({
            userConfig: user,
            ids: req.body?.ids,
            profileId: req.body?.profileId ?? null,
            origine: req.agentTokenHash ? 'agente' : 'pannello'
        });
        await propagaAStremio(req, risultato);
        return res.json(risultato);
    } catch (err) {
        return rispostaErroreDominio(res, err, 'Impossibile riordinare i cataloghi');
    }
});

/**
 * Verifica che il `profileId` richiesto appartenga all'account autenticato.
 * Se omesso, restituisce il profilo attivo (o `null` se non determinabile).
 * Se specificato e assente dall'account, restituisce `{ errore: true }` così la rotta risponde 404.
 */
async function validaProfiloRichiesto(userId, rawProfileId, addonConfig = null) {
    const chiesto = rawProfileId === undefined || rawProfileId === null ? '' : String(rawProfileId).trim();
    const profileMod = require('../profile');
    let profili = [];
    if (typeof profileMod.profiliDi === 'function') {
        try {
            profili = await profileMod.profiliDi(userId);
        } catch (_err) {
            profili = [];
        }
    }
    if ((!Array.isArray(profili) || profili.length === 0) && Array.isArray(addonConfig?.profiles)) {
        profili = addonConfig.profiles.map(p => ({ ...p, id: p.id || p._id?.toString() }));
    }
    const elenco = (Array.isArray(profili) ? profili : []).filter(p => p && p.id !== undefined && p.id !== null);

    if (chiesto) {
        const trovato = elenco.find(p => String(p.id) === chiesto);
        return trovato ? { profileId: String(trovato.id), errore: false } : { profileId: null, errore: true };
    }

    if (typeof profileMod.risolviProfiloAttivo === 'function') {
        const attivo = profileMod.risolviProfiloAttivo({ addonConfig: addonConfig || undefined, profiles: elenco });
        if (attivo) return { profileId: String(attivo), errore: false };
    }
    return { profileId: elenco[0] ? String(elenco[0].id) : null, errore: false };
}

/**
 * GET /api/profilo/libreria
 * Restituisce i titoli presenti nella libreria dell'utente con itemId canonico e diagnostica.
 *
 * Nota su `ignora_seme`: un item ignorato come seme resta visibile in libreria (si esclude
 * solo dai gusti); `risoluzioniSospette` in `GET /api/agent/v1/state` lo cita comunque.
 */
router.get('/libreria', async (req, res) => {
    try {
        const account = await accountDi(req.utenteId);
        if (!account?.addonUuid) {
            return erroreDominio(res, 404, 'non_trovato', 'Account utente non trovato.');
        }

        const chiesto = req.query?.profileId;
        let profileId = null;
        if (chiesto !== undefined && chiesto !== null && String(chiesto).trim() !== '') {
            const addonConfig = await documentoAddon(account.addonUuid);
            const esitoProfilo = await validaProfiloRichiesto(req.utenteId, chiesto, addonConfig);
            if (esitoProfilo.errore) {
                return erroreDominio(res, 404, 'non_trovato', 'Profilo non trovato.');
            }
            profileId = esitoProfilo.profileId;
        } else {
            const addonConfig = await documentoAddon(account.addonUuid).catch(() => null);
            const esitoProfilo = await validaProfiloRichiesto(req.utenteId, null, addonConfig);
            profileId = esitoProfilo.profileId;
        }

        // I poster su host ritirati si correggono con `scripts/migra-host-poster.js` e ai
        // sync della libreria: riscriverli qui era una migrazione pagata a ogni lettura.
        const items = await leggiLibreria({ addonUuid: account.addonUuid });

        const seen = new Set();
        let mappedItems = [];

        for (const item of items) {
            const effectiveId = String(item.itemId || item._id).trim();
            if (!effectiveId || seen.has(effectiveId)) continue;
            seen.add(effectiveId);

            mappedItems.push(normalizzaVoceLibreria(item, effectiveId));
        }

        if (profileId && typeof leggiRegoleSemi === 'function') {
            const regole = await leggiRegoleSemi({ userId: req.utenteId, profileId });
            mappedItems = applicaOverrideLibreria(mappedItems, regole?.overrides);
        }

        // Verifica tipo incoerente sull'indice locale (es. `tv:12477` genere News quando esiste
        // `movie:12477` — *La tomba delle lucciole* risolto come *Fourth Reading*).
        await arricchisciConTipoIncoerente(mappedItems);

        return res.json(mappedItems);
    } catch (err) {
        console.error('[ProfiloAPI] Errore fetch libreria:', err.message);
        return erroreDominio(res, 500, 'non_disponibile', 'Impossibile recuperare la libreria.');
    }
});

/**
 * POST /api/profilo/libreria
 * Aggiunge un nuovo titolo alla libreria.
 */
router.post('/libreria', async (req, res) => {
    const { item } = req.body || {};
    if (!item || !item.id || !item.type) {
        return erroreDominio(res, 400, 'richiesta_non_valida', 'Dati elemento mancanti (id, type obbligatori).');
    }

    try {
        const account = await accountDi(req.utenteId);
        if (!account?.addonUuid) {
            return erroreDominio(res, 404, 'non_trovato', 'Account utente non trovato.');
        }

        const normalizedItemId = LibrarySyncService.normalizeSyncItemId(item.id);
        if (!normalizedItemId) {
            return erroreDominio(res, 400, 'richiesta_non_valida', 'Identificatore elemento non valido.');
        }

        const now = new Date();
        let poster = item.poster || '';
        if (!poster) {
            const { resolvePoster } = require('../posters/posterResolver');
            const resolved = await resolvePoster({ itemId: normalizedItemId, type: item.type, name: item.name });
            if (resolved) poster = resolved;
        }

        let existing = await trovaItemLibreria({
            addonUuid: account.addonUuid,
            itemId: normalizedItemId
        }) || (normalizedItemId !== item.id ? await trovaItemLibreria({
            addonUuid: account.addonUuid,
            itemId: item.id
        }) : null);

        const ctime = existing?._ctime || (item._ctime ? new Date(item._ctime) : now);

        const doc = {
            addonUuid: account.addonUuid,
            itemId: normalizedItemId,
            type: item.type,
            name: item.name || '',
            poster,
            posterShape: item.posterShape || 'poster',
            background: item.background || '',
            year: item.year ? item.year.toString() : '',
            removed: false,
            temp: false,
            _ctime: ctime,
            _mtime: now,
            mapped: false
        };

        if (existing) {
            Object.assign(existing, doc);
            existing.itemId = normalizedItemId;
            await existing.save();
        } else {
            await salvaItemLibreria(doc);
        }

        await applyDuplicateMarks(account.addonUuid);

        let hostUrl = process.env.BASE_URL;
        if (!hostUrl) {
            const fwdHost = req.headers['x-forwarded-host'];
            hostUrl = fwdHost ? `https://${fwdHost}` : `${req.protocol}://${req.get('host')}`;
        }

        LibraryConverterService.convertAll(req.utenteId, hostUrl)
            .catch(e => console.error('[ProfiloAPI] Errore background converter:', e.message));

        return res.json({ success: true, item: doc });
    } catch (err) {
        console.error('[ProfiloAPI] Errore aggiunta titolo in libreria:', err.message);
        return erroreDominio(res, 500, 'non_disponibile', 'Impossibile aggiungere il titolo alla libreria.');
    }
});

/**
 * POST /api/profilo/libreria/:itemId/override
 * Corregge la risoluzione di un item di libreria per profilo salvando una regola
 * `ProfileSeedRule` (`kind: 'override'`), senza perdere il fatto originale di Stremio.
 *
 * Accetta sia la sessione cookie (pannello) sia il Bearer dell'agente (`richiedeSessione`).
 * Body: { profileId?, medium?, tmdbId?, a?, motivo? }
 */
router.post('/libreria/:itemId/override', async (req, res) => {
    const rawParam = String(req.params.itemId || '').trim();
    if (!rawParam) {
        return erroreDominio(res, 400, 'richiesta_non_valida', 'Identificatore elemento mancante.');
    }

    try {
        const account = await accountDi(req.utenteId);
        if (!account?.addonUuid) {
            return erroreDominio(res, 404, 'non_trovato', 'Account utente non trovato.');
        }

        const corpo = req.body || {};
        const addonConfig = await documentoAddon(account.addonUuid).catch(() => null);
        const esitoProfilo = await validaProfiloRichiesto(
            req.utenteId,
            corpo.profileId !== undefined ? corpo.profileId : req.query?.profileId,
            addonConfig
        );
        if (esitoProfilo.errore || !esitoProfilo.profileId) {
            return erroreDominio(res, 404, 'non_trovato', 'Profilo non trovato.');
        }

        // Risolve la chiave canonica `da`: prima cerca l'item in libreria (supportando anche
        // `movie:<id>`/`tv:<id>`), altrimenti interpreta il parametro `:itemId` se già canonico.
        let item = null;
        try {
            item = await trovaItemLibreriaCanonico({ addonUuid: account.addonUuid, itemId: rawParam });
        } catch (_err) {
            item = null;
        }
        const voceNorm = item ? normalizzaVoceLibreria(item, item.itemId || item._id || rawParam) : null;
        const da = (voceNorm && voceNorm.tmdbId && voceNorm.medium)
            ? voceNorm.itemId
            : rawParam;

        let a = corpo.a;
        let mediumDest = corpo.medium;
        if (!a && corpo.tmdbId !== undefined && corpo.tmdbId !== null && corpo.tmdbId !== '') {
            const numDest = Number(corpo.tmdbId);
            if (!Number.isInteger(numDest) || numDest <= 0) {
                return erroreDominio(res, 400, 'richiesta_non_valida', 'tmdbId non valido: serve un intero positivo.');
            }
            const mNorm = mediumDest !== undefined && mediumDest !== null && mediumDest !== ''
                ? (String(mediumDest).trim().toLowerCase() === 'movie' ? 'movie'
                    : (['tv', 'series'].includes(String(mediumDest).trim().toLowerCase()) ? 'tv' : null))
                : (voceNorm?.medium || (String(da).startsWith('tv:') ? 'tv' : 'movie'));
            if (!mNorm) {
                return erroreDominio(res, 400, 'richiesta_non_valida', 'medium non valido: ammessi movie, series.');
            }
            a = `${mNorm}:${numDest}`;
            mediumDest = undefined;
        }

        const esito = await overrideSeme({
            userId: req.utenteId,
            profileId: esitoProfilo.profileId,
            da,
            a,
            medium: mediumDest,
            motivo: corpo.motivo
        });

        return res.json({ success: true, ...esito });
    } catch (err) {
        if ((err instanceof ErroreSegnale || err?.name === 'ErroreSegnale') && err.code) {
            return erroreDominio(res, err.status || 400, err.code, err.message);
        }
        console.error('[ProfiloAPI] Errore override item libreria:', err.message);
        return erroreDominio(res, 500, 'non_disponibile', 'Impossibile registrare l\'override.');
    }
});

/**
 * DELETE /api/profilo/libreria/:itemId
 * Rimuove un titolo dalla libreria (soft-delete) e, quando l'identità canonica è nota,
 * lo esclude anche come seme per il profilo (`ignoraSeme`), così anche gli item visti
 * spariscono da `/seeds` e `/state` oltre che da `/api/profilo/libreria`.
 *
 * Accetta sia la sessione cookie (pannello) sia il Bearer dell'agente (`richiedeSessione`).
 */
router.delete('/libreria/:itemId', async (req, res) => {
    const { itemId } = req.params;
    if (!itemId) {
        return erroreDominio(res, 400, 'richiesta_non_valida', 'Identificatore elemento mancante.');
    }

    try {
        const account = await accountDi(req.utenteId);
        if (!account?.addonUuid) {
            return erroreDominio(res, 404, 'non_trovato', 'Account utente non trovato.');
        }

        const profileIdRaw = req.query?.profileId !== undefined ? req.query.profileId : req.body?.profileId;
        const addonConfig = await documentoAddon(account.addonUuid).catch(() => null);
        const esitoProfilo = await validaProfiloRichiesto(req.utenteId, profileIdRaw, addonConfig);
        if (esitoProfilo.errore) {
            return erroreDominio(res, 404, 'non_trovato', 'Profilo non trovato.');
        }

        const item = await trovaItemLibreriaCanonico({
            addonUuid: account.addonUuid,
            itemId
        });

        let chiaveEsclusa = null;
        if (item) {
            const voceNorm = normalizzaVoceLibreria(item, item.itemId || item._id || itemId);
            if (voceNorm.tmdbId && voceNorm.medium) {
                chiaveEsclusa = voceNorm.itemId;
            }
            item.removed = true;
            item._mtime = new Date();
            if (typeof item.save === 'function') {
                await item.save();
            }

            if (account.apiKeys?.stremio) {
                const { stremioClient } = require('../stremio');
                await stremioClient.post('/api/datastorePut', {
                    authKey: account.apiKeys.stremio,
                    collection: 'libraryItem',
                    changes: [{
                        _id: item.itemId || item._id,
                        removed: true,
                        _mtime: item._mtime
                    }]
                }).catch(e => console.warn('[ProfiloAPI] Stremio datastorePut warning:', e.message));
            }
        } else if (/^(movie|tv):[1-9]\d*$/i.test(String(itemId).trim())) {
            chiaveEsclusa = String(itemId).trim().toLowerCase();
        }

        // `visioniDaItemsLibreria` mantiene intenzionalmente le visioni anche se `removed: true`:
        // registrare la regola `ignora` per il profilo garantisce che l'item rimosso esca anche
        // da `/seeds` e `/state`, mantenendo intatta la cronologia raw.
        if (chiaveEsclusa && esitoProfilo.profileId && typeof ignoraSeme === 'function') {
            try {
                await ignoraSeme({
                    userId: req.utenteId,
                    profileId: esitoProfilo.profileId,
                    chiave: chiaveEsclusa,
                    motivo: 'rimosso-da-libreria'
                });
            } catch (_err) {}
        }

        return res.json({ success: true, ...(chiaveEsclusa ? { chiave: chiaveEsclusa } : {}) });
    } catch (err) {
        console.error('[ProfiloAPI] Errore rimozione titolo dalla libreria:', err.message);
        return erroreDominio(res, 500, 'non_disponibile', 'Impossibile rimuovere il titolo.');
    }
});

/**
 * PUT /api/profilo/libreria/ordine
 * Aggiorna l'ordine personalizzato della libreria nel profilo.
 */
router.put('/libreria/ordine', async (req, res) => {
    const { itemIds } = req.body || {};
    if (!Array.isArray(itemIds)) {
        return erroreDominio(res, 400, 'richiesta_non_valida', 'itemIds deve essere un array.');
    }

    try {
        const account = await accountDi(req.utenteId);
        if (!account?.addonUuid) {
            return erroreDominio(res, 404, 'non_trovato', 'Account utente non trovato.');
        }

        const addonConfig = await documentoAddon(account.addonUuid);
        if (!addonConfig) {
            return erroreDominio(res, 404, 'non_trovato', 'Configurazione addon non trovata.');
        }

        // Il profilo si accetta dal client solo se è di QUESTO account: un id altrui è 404.
        const { risolviProfiloAttivo } = require('../profile');
        const profileId = req.body?.profileId || risolviProfiloAttivo({ addonConfig });
        const profile = (addonConfig.profiles || []).find(p => String(p.id) === String(profileId));
        if (!profile) {
            return erroreDominio(res, 404, 'non_trovato', 'Profilo specificato non trovato.');
        }

        const cleanOrder = [...new Set(itemIds.map(String))];

        // L'ordine e' della LIBRERIA (ticket 21): si scrive dal suo writer, che scrive il modello
        // nuovo (UserLibraryOrder) E lo specchio di transizione su AddonConfig. Scrivendo qui il
        // solo posto vecchio, la migrazione restava FERMA: il modello nuovo non veniva mai
        // popolato, il ripiego in lettura si attivava sempre, e il ticket 21 non si chiudeva mai.
        await salvaOrdineLibreria({ addonUuid: account.addonUuid, profileId, itemIds: cleanOrder });

        return res.json({ success: true, libraryOrder: cleanOrder });
    } catch (err) {
        console.error('[ProfiloAPI] Errore riordino libreria:', err.message);
        return erroreDominio(res, 500, 'non_disponibile', 'Impossibile riordinare la libreria.');
    }
});

/**
 * GET /api/profilo/libreria/visti
 * Anteprima read-only dei titoli visti che verrebbero rimossi.
 */
router.get('/libreria/visti', async (req, res) => {
    try {
        const account = await accountDi(req.utenteId);
        if (!account?.addonUuid) {
            return erroreDominio(res, 404, 'non_trovato', 'Account utente non trovato.');
        }

        const preview = await previewWatchedLibrary({ addonUuid: account.addonUuid });
        return res.json({
            count: preview.count,
            totalRecords: preview.totalRecords,
            items: preview.items.map(item => ({
                itemId: String(item.itemId || item._id || '').trim(),
                name: item.name || '',
                type: item.type || ''
            }))
        });
    } catch (err) {
        console.error('[ProfiloAPI] Errore anteprima visti:', err.message);
        return erroreDominio(res, 500, 'non_disponibile', 'Impossibile calcolare i titoli visti.');
    }
});

/**
 * POST /api/profilo/libreria/visti
 * Esegue la rimozione dei titoli visti dalla libreria locale e su Stremio.
 */
router.post('/libreria/visti', async (req, res) => {
    try {
        const account = await accountDi(req.utenteId);
        if (!account?.addonUuid) {
            return erroreDominio(res, 404, 'non_trovato', 'Account utente non trovato.');
        }

        if (!account.apiKeys?.stremio) {
            return erroreDominio(res, 400, 'chiave_non_valida', 'Chiave Stremio mancante per sincronizzare la rimozione.');
        }

        const result = await removeWatchedLibrary({
            addonUuid: account.addonUuid,
            stremioAuthKey: account.apiKeys.stremio
        });

        return res.json(result);
    } catch (err) {
        console.error('[ProfiloAPI] Errore rimozione titoli visti:', err.message);
        return erroreDominio(res, 500, 'non_disponibile', 'Impossibile rimuovere i titoli visti.');
    }
});

/**
 * GET /api/profilo/sincronizzazione
 * Restituisce lo stato di avanzamento e i dati della sincronizzazione del profilo.
 */
router.get('/sincronizzazione', async (req, res) => {
    try {
        const account = await accountDi(req.utenteId);
        const addonConfig = account?.addonUuid ? await documentoAddon(account.addonUuid) : null;
        const { risolviProfiloAttivo } = require('../profile');
        const profileId = risolviProfiloAttivo({
            requested: req.query && req.query.profileId,
            addonConfig: addonConfig || { profiles: [] }
        });
        const profile = await TasteProfile.findOne({ owner: req.utenteId, context: profileId });

        return res.json({
            isSyncing: profile?.syncStatus?.isSyncing || false,
            total: profile?.syncStatus?.total || 0,
            current: profile?.syncStatus?.current || 0,
            lastSync: profile?.syncStatus?.lastSync || null,
            onboardingCompleted: profile?.onboardingCompleted || false
        });
    } catch (err) {
        console.error('[ProfiloAPI] Errore stato sincronizzazione:', err.message);
        return erroreDominio(res, 500, 'non_disponibile', 'Impossibile leggere lo stato di sincronizzazione.');
    }
});

/**
 * POST /api/profilo/sincronizzazione
 * Avvia l'orchestrazione della sincronizzazione: aggiornamento Stremio, conversione metadati.
 */
router.post('/sincronizzazione', async (req, res) => {
    try {
        const account = await accountDi(req.utenteId);
        if (!account) {
            return erroreDominio(res, 404, 'non_trovato', 'Account utente non trovato.');
        }
        const addonConfigSync = account.addonUuid ? await documentoAddon(account.addonUuid) : null;
        const { risolviProfiloAttivo } = require('../profile');
        const profileId = risolviProfiloAttivo({
            requested: req.body && req.body.profileId,
            addonConfig: addonConfigSync || { profiles: [] }
        });

        await TasteProfile.updateOne(
            { owner: req.utenteId, context: profileId },
            {
                $set: {
                    'syncStatus.isSyncing': true,
                    'syncStatus.total': 1,
                    'syncStatus.current': 0
                }
            },
            { upsert: true }
        );

        let hostUrl = process.env.BASE_URL;
        if (!hostUrl) {
            const fwdHost = req.headers['x-forwarded-host'];
            hostUrl = fwdHost ? `https://${fwdHost}` : `${req.protocol}://${req.get('host')}`;
        }

        if (account.apiKeys?.stremio) {
            syncAllStremioData(req.utenteId, account.apiKeys.stremio, profileId)
                .catch(err => console.error('[ProfiloAPI] Errore syncAllStremioData:', err.message));
        }

        LibraryConverterService.convertAll(req.utenteId, hostUrl)
            .catch(err => console.error('[ProfiloAPI] Errore convertAll:', err.message));

        return res.json({ success: true, message: 'Sincronizzazione avviata.' });
    } catch (err) {
        console.error('[ProfiloAPI] Errore avvio sincronizzazione:', err.message);
        return erroreDominio(res, 500, 'non_disponibile', 'Impossibile avviare la sincronizzazione.');
    }
});

/**
 * POST /api/profilo/aggiorna
 * Replaces POST /api/clear-cache: intenzione utente «ricostruisci i miei suggerimenti».
 * Invalida le cache di raccomandazione dell'utente.
 */
router.post('/aggiorna', async (req, res) => {
    try {
        await hybridRecommendationsCache.clear();
        return res.json({ success: true, message: 'Suggerimenti aggiornati con successo.' });
    } catch (err) {
        console.error('[ProfiloAPI] Errore aggiornamento suggerimenti:', err.message);
        return erroreDominio(res, 500, 'non_disponibile', 'Impossibile aggiornare i suggerimenti.');
    }
});

module.exports = router;
