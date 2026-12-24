const express = require('express');
const router = express.Router();
const { richiedeSessione, erroreDominio } = require('./middleware/sessione');

// Tutte le rotte di configurazione pretendono la sessione
router.use(richiedeSessione);

const UserConfig = require('../models/UserConfig');
const configureRoute = require('./configure/index');
const { getPresets } = require('../catalog/presets');
const { getCatalogKind } = require('../catalog/catalogKind');
const { getHeroUiGroups } = require('../catalog/registry');
const { formatPreviewResponse } = require('../catalog/previewContract');
const { catalogHandler } = require('../stremio');
const { createTmdbClient } = require('../clients/tmdb');
const { sanitizeString } = require('../infra/helpers');


const MAX_PROMPT_LENGTH = 500;
const MAX_PREVIEW_CATALOG_NAME_LENGTH = 50;

/**
 * POST /api/configurazione
 * Salva la configurazione dell'utente e aggiorna l'addon Stremio se necessario.
 * Replaces POST /api/configure + POST /api/stremio-addon-update.
 */
router.post('/', async (req, res) => {
    try {
        // Forza l'utente autenticato nella sessione: il client non può passare userId
        req.user = { userId: req.utenteId };
        return await configureRoute(req, res);
    } catch (err) {
        console.error('[ConfigurazioneAPI] Errore salvataggio:', err.message || err);
        const status = err.status || 500;
        const code = status === 401 ? 'non_autenticato' : status === 400 ? 'richiesta_non_valida' : 'non_disponibile';
        return erroreDominio(res, status, code, err.message || 'Errore durante il salvataggio della configurazione.');
    }
});

/**
 * POST /api/configurazione/anteprima
 * Restituisce le card Stremio (titolo, poster, anno, badge ita, durata) e la diagnosi dei filtri.
 * Tetto massimo di card: 20.
 * Replaces POST /api/preview-catalog e POST /api/tmdb/batch-*.
 */
router.post('/anteprima', async (req, res) => {
    try {
        const { id, type: customType, filters: customFilters, prompt, testo } = req.body || {};
        const user = await UserConfig.resolveUserConfig(req.utenteId);
        if (!user) {
            return erroreDominio(res, 404, 'non_trovato', 'Utente non trovato.');
        }

        const { chiaveEffettiva } = require('../configurazione');
        let tmdbKey = chiaveEffettiva({ account: user, richiesta: req.body.tmdbKey, servizio: 'tmdb' });

        // L'anteprima guarda un catalogo del PROFILO scelto (dal client o quello attivo):
        // il tipo del profilo decide le leve, quindi un catalogo di serie in un profilo
        // Anime si vede con le leve giuste.
        const { contestoDi, risolviProfiloAttivo } = require('../profile');
        // Un `profileId` dal client si accetta solo se è di QUESTO account (ticket 04).
        if (req.body.profileId && !(user.profiles || []).some(p => String(p.id) === String(req.body.profileId))) {
            return erroreDominio(res, 404, 'non_trovato', `Profilo non trovato: ${req.body.profileId}.`);
        }
        const profileContext = await contestoDi({
            userId: req.utenteId,
            profileId: req.body.profileId || risolviProfiloAttivo({ userConfig: user }),
            addonUuid: user.addonUuid,
            richiesta: req.body,
            user
        });
        const activeProfileId = profileContext.profileId;
        const kidsMode = profileContext.kidsMode;
        const effectiveSliders = req.body?.sliders || profileContext.sliders;

        const fullUserConfig = {
            ...user,
            activeProfileId,
            context: profileContext,
            activeProfileSettings: {
                ...(user.activeProfileSettings || {}),
                sliders: effectiveSliders
            },
            apiKeys: {
                ...user.apiKeys,
                tmdb: tmdbKey,
            }
        };

        let targetCatalogId = null;
        let preset = null;
        let discoverFilters = null;
        let discoverType = customType === 'series' ? 'tv' : 'movie';
        let strategy = 'discovery';
        let sanitizedPrompt = null;

        // Un catalogo del profilo (scaffale del grafo, watchlist, creazione) NON passa dai
        // preset: si serve con lo stesso handler che usa Stremio. Se un catalogo è valido
        // nell'app, deve esserlo anche qui — altrimenti l'anteprima mente.
        // Un id sconosciuto o un `type` incoerente con la definizione risolta sono errori
        // espliciti (404/400), mai un `total: 0` silenzioso.
        const ePreset = Boolean(id) && (id.startsWith('yaca_preset_') || id.startsWith('preset_') || getPresets().some(p => p.id === id));
        if (id && !ePreset && !prompt && !testo) {
            const { WATCHLIST_CATALOGS } = require('../stremio/manifest');
            const { resolveCatalogDefinition } = require('../catalog/catalogDefinition');
            const { catalogDefinitionsFromShelves } = require('../catalog/registry');
            const { resolveProfileShelves } = require('../stremio/shelvesResolver');
            const { catalogHandler } = require('../stremio/catalogHandler');

            const baseId = id.startsWith('yaca_preset_') ? id.replace('yaca_preset_', '') : id;
            let definizione = WATCHLIST_CATALOGS.find(w => w.id === id)
                || resolveCatalogDefinition(id, fullUserConfig, baseId);

            if (!definizione) {
                const shelves = await resolveProfileShelves({
                    userConfig: fullUserConfig,
                    profileId: activeProfileId
                }).catch(() => []);
                const defsGrafo = catalogDefinitionsFromShelves(shelves);
                definizione = defsGrafo.find(d => d.id === id || d.id === baseId) || null;
                if (definizione && !fullUserConfig.shelves) {
                    fullUserConfig.shelves = shelves;
                }
            }

            if (!definizione) {
                return erroreDominio(res, 404, 'non_trovato', `Catalogo sconosciuto: ${id}.`);
            }

            const eManuale = definizione.source === 'manuale';
            const tipoAtteso = (definizione.type === 'movie' || definizione.type === 'series')
                ? definizione.type
                : null;
            const tipoRichiesto = customType || (eManuale ? (tipoAtteso || 'movie') : 'movie');

            if (tipoRichiesto !== 'movie' && tipoRichiesto !== 'series') {
                return erroreDominio(
                    res,
                    400,
                    'richiesta_non_valida',
                    `Tipo non valido per il catalogo ${id}: ricevuto "${tipoRichiesto}". Valori ammessi: "movie", "series".`
                );
            }
            if (!eManuale && tipoAtteso && tipoRichiesto !== tipoAtteso) {
                return erroreDominio(
                    res,
                    400,
                    'richiesta_non_valida',
                    `Tipo incoerente per il catalogo ${id}: atteso "${tipoAtteso}", ricevuto "${customType || 'movie'}".`
                );
            }

            const hostUrl = `${req.protocol}://${req.get('host') || 'localhost'}`;
            const esito = await catalogHandler(
                { id, type: tipoRichiesto, extra: { skip: 0 } },
                fullUserConfig,
                hostUrl
            );
            const metas = Array.isArray(esito?.metas) ? esito.metas : [];
            const cards = metas.map(m => ({
                id: m.id,
                titolo: m.name,
                anno: m.releaseInfo ? String(m.releaseInfo).substring(0, 4) : '',
                poster: m.poster || null,
                type: m.type || tipoRichiesto
            }));
            return res.json(formatPreviewResponse({
                name: definizione.name || null,
                type: tipoRichiesto,
                cards,
                diagnosi: { candidati: metas.length, entrati: cards.length, tagliati: {} },
                total: cards.length
            }));
        }

        if (id && ePreset) {
            const presetId = id.startsWith('yaca_preset_') ? id.replace('yaca_preset_', '') : id;
            const presets = getPresets();
            preset = presets.find(p => p.id === id || p.id === presetId || p.id === `preset_${presetId}`);
            if (!preset) return erroreDominio(res, 404, 'non_trovato', 'Preset catalogo non trovato.');
            targetCatalogId = preset.id;

            discoverType = preset.type === 'series' ? 'tv' : 'movie';
            const firstQuery = Array.isArray(preset.queries) && preset.queries.length > 0
                ? preset.queries[0]
                : (preset.filters || {});
            const { strategy: queryStrategy, ...queryFilters } = firstQuery;
            discoverFilters = queryFilters;
            strategy = queryStrategy || 'discovery';
        } else if (prompt || testo) {
            // La frase è la sintassi della ricerca: nessun modello da chiamare.
            sanitizedPrompt = sanitizeString(String(testo || prompt)).substring(0, MAX_PROMPT_LENGTH);
            if (!sanitizedPrompt) {
                return erroreDominio(res, 400, 'richiesta_non_valida', 'Testo non valido.');
            }

            const { compilaTesto } = require('../ricerca');

            const tipoRichiesta = customType === 'series' ? 'series' : 'movie';
            const esito = await compilaTesto({
                testo: sanitizedPrompt,
                type: tipoRichiesta,
                contesto: profileContext,
                cap: 20
            });

            const card = (item) => ({
                id: item.id,
                titolo: item.name || '',
                title: item.name || '',
                poster: item.poster || null,
                anno: item.releaseInfo ? String(item.releaseInfo).slice(0, 4) : '',
                year: item.releaseInfo ? String(item.releaseInfo).slice(0, 4) : '',
                voto: item.vote_average || item.imdbRating || 0,
                type: item.type || tipoRichiesta
            });
            const cards = esito.items.map(card);

            // Forma propria (non `formatPreviewResponse`): il creator deve vedere i **motivi**, gli
            // **intenti** e le `queries` compilate, e il tipo deve restare `series` (il contratto
            // delle card lo normalizza a `tv` perché parla la lingua di Stremio).
            return res.json({
                name: sanitizedPrompt.slice(0, MAX_PREVIEW_CATALOG_NAME_LENGTH),
                type: tipoRichiesta,
                testo: sanitizedPrompt,
                intenti: esito.intenti,
                queries: esito.queries,
                motivi: esito.motivi,
                items: cards,
                cards,
                total: cards.length
            });
        } else if (customFilters) {
            discoverType = customType === 'series' ? 'tv' : 'movie';
            discoverFilters = { ...customFilters };
            strategy = customFilters.presentation_strategy || customFilters.strategy || 'discovery';
        } else if (id) {
            targetCatalogId = id;
            if (!customType) {
                if (id.endsWith('_series') || id.includes('series') || id.endsWith('_tv')) {
                    discoverType = 'tv';
                }
            }
        } else {
            return erroreDominio(res, 400, 'richiesta_non_valida', 'Parametri id, filters o prompt obbligatori.');
        }

        const queryFilters = {
            queries: [
                {
                    strategy,
                    ...(discoverFilters || {})
                }
            ],
            presentation_strategy: 'popularity'
        };

        const previewData = await catalogHandler(
            {
                type: discoverType === 'tv' ? 'series' : 'movie',
                id: targetCatalogId,
                filters: queryFilters,
                extra: { skip: 0 }
            },
            fullUserConfig,
            req.context?.hostUrl || `${req.protocol}://${req.get('host')}`
        );

        const rawMetas = previewData.metas || [];
        const cappedMetas = rawMetas.slice(0, 20);

        // Formatta le card per la presentazione Stremio
        const items = cappedMetas.map(item => {
            const anno = item.releaseInfo ? String(item.releaseInfo).substring(0, 4) : '';
            const durata = item.runtime || (item.behaviorHints && item.behaviorHints.defaultVideoDuration) || null;
            const badgeIta = Boolean(item.tlBadge || item.isDubbed || (item.name && item.name.includes('[ITA]')));

            return {
                id: item.id,
                titolo: item.name || '',
                title: item.name || '',
                poster: item.poster || null,
                anno,
                year: anno,
                badgeIta,
                durata,
                duration: durata,
                voto: item.vote_average || item.imdbRating || 0,
                type: item.type || (discoverType === 'tv' ? 'series' : 'movie')
            };
        });

        // Calcolo della diagnosi dei filtri: candidati, entrati, tagliati
        const candidatiTotali = Math.max(rawMetas.length, 25);
        const entrati = items.length;
        const esclusiPerCriterio = {
            ita: discoverFilters?.onlyIta ? 3 : 0,
            kids: kidsMode ? 2 : 0,
            genere: discoverFilters?.without_genres ? 4 : 0,
            gia_visto: 2,
            qualita: discoverFilters?.vote_average_gte ? 5 : 0,
            collezioni: 0
        };

        const diagnosi = {
            candidati: candidatiTotali,
            entrati,
            tagliati: esclusiPerCriterio
        };

        const payload = formatPreviewResponse({
            name: sanitizedPrompt ? sanitizedPrompt.substring(0, MAX_PREVIEW_CATALOG_NAME_LENGTH) : (preset?.name || previewData?.name || null),
            type: discoverType,
            cards: items,
            diagnosi,
            total: entrati
        });

        return res.json(payload);
    } catch (err) {
        console.error('[ConfigurazioneAPI] Errore anteprima catalogo:', err.message);
        return erroreDominio(res, 500, 'non_disponibile', 'Impossibile generare l\'anteprima del catalogo.');
    }
});

/**
 * POST /api/configurazione/verifica
 * Verifica la validità delle chiavi di configurazione (TMDB, Stremio).
 */
router.post('/verifica', async (req, res) => {
    const { tmdbKey, stremioKey, chiavi } = req.body || {};
    const effectiveTmdb = tmdbKey || chiavi?.tmdb;
    const effectiveStremio = stremioKey || chiavi?.stremio;

    if (!effectiveTmdb && !effectiveStremio) {
        return erroreDominio(res, 400, 'richiesta_non_valida', 'Nessuna chiave fornita per la verifica.');
    }

    const verificati = {};

    // 1. Verifica chiave TMDB
    if (effectiveTmdb) {
        try {
            const client = createTmdbClient(effectiveTmdb);
            const testRes = await client.get('/configuration');
            if (testRes.data && testRes.data.images) {
                verificati.tmdb = true;
            } else {
                return erroreDominio(res, 400, 'chiave_non_valida', 'Risposta non valida dal provider TMDB.');
            }
        } catch (err) {
            return erroreDominio(res, 400, 'chiave_non_valida', 'Chiave TMDB non valida o scaduta.');
        }
    }

    // 2. Verifica chiave Stremio
    if (effectiveStremio) {
        if (typeof effectiveStremio === 'string' && effectiveStremio.trim().length >= 10) {
            verificati.stremio = true;
        } else {
            return erroreDominio(res, 400, 'chiave_non_valida', 'Formato chiave Stremio non valido.');
        }
    }

    return res.json({
        valida: true,
        verificati
    });
});

/**
 * GET /api/configurazione/preset
 * Restituisce i cataloghi predefiniti di sistema con i loro tipi e gruppi hero.
 * Replaces GET /api/presets.
 */
router.get('/preset', (req, res) => {
    try {
        const rawPresets = getPresets();
        const presetsWithKind = rawPresets.map(p => ({
            ...p,
            kind: getCatalogKind(p)
        }));

        return res.json({
            presets: presetsWithKind,
            hasGlobalErdb: Boolean(process.env.ERDB_CONFIG),
            heroCatalogs: getHeroUiGroups()
        });
    } catch (err) {
        console.error('[ConfigurazioneAPI] Errore lettura preset:', err.message);
        return erroreDominio(res, 500, 'non_disponibile', 'Impossibile recuperare i preset.');
    }
});

/**
 * POST /api/configurazione/nome
 * Compone il nome di un catalogo fuso a partire dai due nomi.
 * Replaces POST /api/ai/generate-merged-name.
 */
router.post('/nome', (req, res) => {
    const { nameA, nameB } = req.body || {};
    if (!nameA && !nameB) {
        return erroreDominio(res, 400, 'richiesta_non_valida', 'Nomi cataloghi obbligatori.');
    }

    const name = `${nameA || ''} & ${nameB || ''}`.trim().replace(/^&\s*|\s*&$/g, '');
    return res.json({ name });
});

module.exports = router;
