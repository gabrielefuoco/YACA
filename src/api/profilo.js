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
    salvaItemLibreria,
    applyDuplicateMarks,
    previewWatchedLibrary,
    removeWatchedLibrary,
    salvaOrdineLibreria,
    LibraryConverterService,
    LibrarySyncService
} = require('../library');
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
            hasGlobalErdb: Boolean(process.env.ERDB_CONFIG),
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
 * Il tipo è modificabile (ticket 01 §2): cambiarlo butta l'istantanea viva, la cura resta.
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
 * copia i semi `WatchHistory` dal profilo sorgente senza toccarlo né copiare cura/istantanee.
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
        await propagaAStremio(req, risultato);
        return res.json(risultato);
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
        return res.json(await elencaEsplora(user, req.query?.profileId ?? null));
    } catch (err) {
        return rispostaErroreDominio(res, err, 'Impossibile caricare i cataloghi');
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
            profileId: req.body?.profileId ?? null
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
            profileId: req.body?.profileId ?? null
        });
        await propagaAStremio(req, risultato);
        return res.json(risultato);
    } catch (err) {
        return rispostaErroreDominio(res, err, 'Impossibile riordinare i cataloghi');
    }
});

/**
 * Normalizza un elemento di libreria con `itemId` canonico (`movie:<id>`/`tv:<id>`),
 * `tmdbId`, `medium`, `fonte` (`stremio`|`yaca`) e diagnostica `risoluzione: { ok, motivo? }`
 * (ticket 04 handoff-v4).
 */
function normalizzaVoceLibreria(item, rawEffectiveId) {
    const raw = String(rawEffectiveId || '').trim();
    const doppioMatch = /^tmdb:\s*(movie|tv|series):\s*(\d+)$/i.exec(raw);
    const tmdbMatch = /^tmdb:\s*(\d+)$/i.exec(raw);
    const canonicoMatch = /^(movie|tv):(\d+)$/i.exec(raw);
    const numericoMatch = /^(\d+)$/.exec(raw);

    const tmdbIdRaw = item.tmdbId !== undefined && item.tmdbId !== null && item.tmdbId !== ''
        ? Number(item.tmdbId)
        : (doppioMatch ? Number(doppioMatch[2])
            : (tmdbMatch ? Number(tmdbMatch[1])
                : (canonicoMatch ? Number(canonicoMatch[2])
                    : (numericoMatch ? Number(numericoMatch[1]) : null))));
    const tmdbId = Number.isInteger(tmdbIdRaw) && tmdbIdRaw > 0 ? tmdbIdRaw : null;

    const rawType = String(item.type || '').trim().toLowerCase();
    let medium = null;
    if (doppioMatch) {
        medium = doppioMatch[1].toLowerCase() === 'movie' ? 'movie' : 'tv';
    } else if (canonicoMatch) {
        medium = canonicoMatch[1].toLowerCase();
    } else if (rawType === 'movie') {
        medium = 'movie';
    } else if (rawType === 'tv' || rawType === 'series') {
        medium = 'tv';
    } else if (rawType === 'anime') {
        medium = 'tv';
    }

    const fonte = (item.source === 'yaca' || /^yaca-/i.test(raw)) ? 'yaca' : 'stremio';
    const itemIdCanonico = (tmdbId && medium) ? `${medium}:${tmdbId}` : raw;

    let risoluzione = { ok: true };
    if (doppioMatch) {
        risoluzione = { ok: false, motivo: 'doppio-prefisso' };
    } else if (!tmdbId) {
        const motivo = /^kitsu:/i.test(raw) ? 'kitsu-senza-mappa'
            : /^tt\d+/i.test(raw) ? 'imdb-non-mappato'
            : 'id-non-risolto';
        risoluzione = { ok: false, motivo };
    }

    // Tipo incoerente (es. genere News su un titolo marcato film o anime):
    const rawGenres = item.genres || item.genre;
    const generiTesto = Array.isArray(rawGenres)
        ? rawGenres.map(g => (typeof g === 'string' ? g : (g?.name || ''))).join(',').toLowerCase()
        : String(rawGenres || '').toLowerCase();
    if (risoluzione.ok && (rawType === 'movie' || rawType === 'anime') && /\bnews\b/.test(generiTesto)) {
        risoluzione = { ok: false, motivo: 'tipo-incoerente' };
    }

    return {
        ...item,
        _id: itemIdCanonico,
        itemId: itemIdCanonico,
        ...(itemIdCanonico !== raw ? { rawItemId: raw } : {}),
        tmdbId,
        medium,
        fonte,
        risoluzione
    };
}

/**
 * GET /api/profilo/libreria
 * Restituisce i titoli presenti nella libreria dell'utente con itemId canonico e diagnostica.
 */
router.get('/libreria', async (req, res) => {
    try {
        const account = await accountDi(req.utenteId);
        if (!account?.addonUuid) {
            return erroreDominio(res, 404, 'non_trovato', 'Account utente non trovato.');
        }

        // I poster su host ritirati si correggono con `scripts/migra-host-poster.js` e ai
        // sync della libreria: riscriverli qui era una migrazione pagata a ogni lettura.
        const items = await leggiLibreria({ addonUuid: account.addonUuid });

        const seen = new Set();
        const mappedItems = [];

        for (const item of items) {
            const effectiveId = String(item.itemId || item._id).trim();
            if (!effectiveId || seen.has(effectiveId)) continue;
            seen.add(effectiveId);

            mappedItems.push(normalizzaVoceLibreria(item, effectiveId));
        }

        // Verifica tipo incoerente sull'indice locale (es. `tv:12477` genere News quando esiste
        // `movie:12477` — *La tomba delle lucciole* risolto come *Fourth Reading*).
        let indice = null;
        try {
            indice = require('../indice');
        } catch (_err) {
            indice = null;
        }
        if (indice && typeof indice.getById === 'function') {
            await Promise.all(mappedItems.map(async voce => {
                if (!voce.risoluzione.ok || !voce.tmdbId || voce.medium !== 'tv') return;
                try {
                    const rigaTv = await indice.getById(voce.tmdbId, 'tv');
                    const generiTv = rigaTv?.genres || rigaTv?.genre_names || '';
                    const testoGeneri = Array.isArray(generiTv)
                        ? generiTv.map(g => (typeof g === 'string' ? g : (g?.name || ''))).join(',').toLowerCase()
                        : String(generiTv || '').toLowerCase();
                    if (/\bnews\b/.test(testoGeneri)) {
                        const rigaFilm = await indice.getById(voce.tmdbId, 'movie');
                        if (rigaFilm) {
                            voce.risoluzione = { ok: false, motivo: 'tipo-incoerente' };
                        }
                    }
                } catch (_err) {}
            }));
        }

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
 * DELETE /api/profilo/libreria/:itemId
 * Rimuove un titolo dalla libreria (soft-delete).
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

        const item = await trovaItemLibreria({
            addonUuid: account.addonUuid,
            itemId
        });

        if (item) {
            item.removed = true;
            item._mtime = new Date();
            await item.save();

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
        }

        return res.json({ success: true });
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
        const profileSettings = (addonConfig?.profiles || []).find((p) => String(p.id) === String(profileId))?.settings || {};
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
