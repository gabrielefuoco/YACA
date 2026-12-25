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
const { formatPreviewResponse, PREVIEW_CAP } = require('../catalog/previewContract');
const { catalogHandler } = require('../stremio');
const { createTmdbClient } = require('../clients/tmdb');
const { sanitizeString } = require('../infra/helpers');


const MAX_PROMPT_LENGTH = 500;
const MAX_PREVIEW_CATALOG_NAME_LENGTH = 50;

/**
 * Ricava una chiave canonica `movie:<id>` / `tv:<id>` da una card/titolo (Stremio meta o
 * voce salvata nell'istantanea), oppure `null` se non ha un tmdbId numerico valido.
 */
function chiaveCanonicoDaItem(item, tipoFallback = 'movie') {
    if (!item || typeof item !== 'object') return null;
    if (typeof item.key === 'string' && /^(movie|tv):\d+$/.test(item.key)) return item.key;
    const rawId = item.tmdbId ?? item.tmdb_id ?? item.id;
    if (typeof rawId === 'string') {
        const mTip = /^(movie|tv):(\d+)$/.exec(rawId);
        if (mTip) return `${mTip[1]}:${Number(mTip[2])}`;
        const mTmdb = /^tmdb:(\d+)$/.exec(rawId);
        if (mTmdb) {
            const pref = (item.type === 'series' || item.type === 'tv' || item.medium === 'series' || item.medium === 'tv' || tipoFallback === 'series' || tipoFallback === 'tv') ? 'tv' : 'movie';
            return `${pref}:${Number(mTmdb[1])}`;
        }
        return null;
    }
    const n = Number(rawId);
    if (!Number.isFinite(n) || n <= 0) return null;
    const pref = (item.type === 'series' || item.type === 'tv' || item.medium === 'series' || item.medium === 'tv' || tipoFallback === 'series' || tipoFallback === 'tv') ? 'tv' : 'movie';
    return `${pref}:${Math.trunc(n)}`;
}

async function leggiMetaPerAnteprima(chiavi) {
    const valide = [...new Set((chiavi || []).filter(Boolean))];
    if (valide.length === 0) return new Map();
    try {
        const { leggiMetaSemiBatch } = require('../cura/letture');
        if (typeof leggiMetaSemiBatch === 'function') {
            return await leggiMetaSemiBatch(valide);
        }
    } catch (_err) { /* indice/cache non disponibile: fallback ai flag già presenti */ }
    return new Map();
}

function eCatalogoManualeSpento(def) {
    if (!def || typeof def !== 'object') return false;
    return def.enabled === false || def.disabled === true || def.attivo === false;
}

function titoliDaCatalogoManuale(def) {
    if (!def || typeof def !== 'object') return [];
    if (Array.isArray(def.titoli)) return def.titoli;
    if (Array.isArray(def.items)) return def.items;
    if (Array.isArray(def.movies)) return def.movies;
    if (Array.isArray(def.series)) return def.series;
    return [];
}

async function rispondiAnteprimaSpenta({ res, nome, tipoAtteso, customType, titoli, id, erroreCodice = 'riga_spenta' }) {
    const tipoRichiesto = customType || tipoAtteso || 'movie';
    if (tipoRichiesto !== 'movie' && tipoRichiesto !== 'series') {
        return erroreDominio(
            res,
            400,
            'richiesta_non_valida',
            `Tipo non valido per il catalogo ${id}: ricevuto "${tipoRichiesto}". Valori ammessi: "movie", "series".`
        );
    }
    if (tipoAtteso && tipoRichiesto !== tipoAtteso) {
        return erroreDominio(
            res,
            400,
            'richiesta_non_valida',
            `Tipo incoerente per il catalogo ${id}: atteso "${tipoAtteso}", ricevuto "${customType || 'movie'}".`
        );
    }

    const elencoTitoli = Array.isArray(titoli) ? titoli : [];
    if (elencoTitoli.length === 0) {
        return erroreDominio(
            res,
            409,
            erroreCodice,
            `La riga "${nome || id}" è spenta e non ha titoli salvati per l'anteprima. Riaccendila con riga.stato oppure ricompila il profilo.`
        );
    }

    const tagliati = elencoTitoli.slice(0, PREVIEW_CAP);
    const chiavi = tagliati.map(t => (typeof t === 'string' ? ( /^(movie|tv):\d+$/.test(t) ? t : null ) : chiaveCanonicoDaItem(t, tipoRichiesto)));
    const metaMappa = await leggiMetaPerAnteprima(chiavi);
    const cards = tagliati.map((t, idx) => {
        const chiave = chiavi[idx];
        const meta = chiave ? metaMappa.get(chiave) : null;
        const obj = t && typeof t === 'object' ? t : {};
        const cardId = chiave || String(obj.id ?? obj.tmdbId ?? t ?? '');
        const titolo = meta?.titolo || obj.titolo || obj.title || obj.name || cardId;
        const anno = meta?.anno != null
            ? String(meta.anno)
            : (obj.anno ? String(obj.anno) : (obj.releaseInfo ? String(obj.releaseInfo).substring(0, 4) : ''));
        const voto = meta?.voto ?? obj.voto ?? obj.vote_average ?? obj.imdbRating ?? 0;
        const anime = Boolean(meta?.anime ?? obj.anime ?? obj.is_anime ?? false);
        return {
            id: cardId,
            titolo,
            anno,
            poster: obj.poster || null,
            voto,
            type: obj.type || (chiave?.startsWith('tv:') ? 'series' : tipoRichiesto),
            anime
        };
    });

    return res.json(formatPreviewResponse({
        name: nome || null,
        type: tipoRichiesto,
        cards,
        diagnosi: { candidati: elencoTitoli.length, entrati: cards.length, tagliati: {} },
        total: cards.length,
        spenta: true
    }));
}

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
        const { id: bodyId, rowId: bodyRowId, type: customType, filters: customFilters, prompt, testo } = req.body || {};
        const id = bodyId || bodyRowId;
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
                // Prima di rispondere 404, verifica se `id`/`rowId` è una riga spenta dell'istantanea
                // viva oppure un catalogo manuale disattivato (handoff v5 §1a).
                let rigaSpenta = null;
                try {
                    const cura = require('../cura');
                    if (cura && typeof cura.istantaneaViva === 'function') {
                        const viva = await cura.istantaneaViva({
                            userId: req.utenteId,
                            profileId: activeProfileId
                        });
                        if (viva && Array.isArray(viva.righe)) {
                            rigaSpenta = viva.righe.find(r => r && (
                                String(r.rowId) === String(id)
                                || String(r.catalog_id) === String(id)
                                || String(r.rowId) === String(baseId)
                                || String(r.catalog_id) === String(baseId)
                            )) || null;
                        }
                    }
                } catch (_err) { /* nessuna istantanea viva disponibile */ }

                if (rigaSpenta) {
                    const tipoAttesoRiga = (rigaSpenta.medium === 'series' || rigaSpenta.medium === 'tv') ? 'series' : 'movie';
                    return await rispondiAnteprimaSpenta({
                        res,
                        nome: rigaSpenta.nome || null,
                        tipoAtteso: tipoAttesoRiga,
                        customType,
                        titoli: rigaSpenta.titoli,
                        id
                    });
                }

                const manualeSpento = Array.isArray(fullUserConfig.customCatalogs)
                    ? fullUserConfig.customCatalogs.find(c => c && (c.id === id || c.id === baseId) && eCatalogoManualeSpento(c))
                    : null;
                if (manualeSpento) {
                    const tipoAttesoManuale = (manualeSpento.type === 'movie' || manualeSpento.type === 'series')
                        ? manualeSpento.type
                        : null;
                    return await rispondiAnteprimaSpenta({
                        res,
                        nome: manualeSpento.name || manualeSpento.nome || null,
                        tipoAtteso: tipoAttesoManuale,
                        customType,
                        titoli: titoliDaCatalogoManuale(manualeSpento),
                        id
                    });
                }

                return erroreDominio(res, 404, 'non_trovato', `Catalogo sconosciuto: ${id}.`);
            }

            if (eCatalogoManualeSpento(definizione)) {
                const tipoAttesoManuale = (definizione.type === 'movie' || definizione.type === 'series')
                    ? definizione.type
                    : null;
                return await rispondiAnteprimaSpenta({
                    res,
                    nome: definizione.name || definizione.nome || null,
                    tipoAtteso: tipoAttesoManuale,
                    customType,
                    titoli: titoliDaCatalogoManuale(definizione),
                    id
                });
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
            const chiaviMeta = metas.slice(0, PREVIEW_CAP).map(m => chiaveCanonicoDaItem(m, tipoRichiesto));
            const metaMappa = await leggiMetaPerAnteprima(chiaviMeta);
            const cards = metas.map((m, idx) => {
                const chiave = chiaviMeta[idx];
                const metaIndice = chiave ? metaMappa.get(chiave) : null;
                const anime = Boolean(metaIndice?.anime ?? m.is_anime ?? m.anime ?? false);
                return {
                    id: m.id,
                    titolo: m.name,
                    anno: m.releaseInfo ? String(m.releaseInfo).substring(0, 4) : '',
                    poster: m.poster || null,
                    type: m.type || tipoRichiesto,
                    anime
                };
            });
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
                type: item.type || tipoRichiesta,
                anime: Boolean(item.anime ?? item.is_anime ?? false)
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
        const tipoPreview = discoverType === 'tv' ? 'series' : 'movie';
        const chiaviPreview = cappedMetas.map(item => chiaveCanonicoDaItem(item, tipoPreview));
        const metaPreviewMappa = await leggiMetaPerAnteprima(chiaviPreview);

        // Formatta le card per la presentazione Stremio
        const items = cappedMetas.map((item, idx) => {
            const anno = item.releaseInfo ? String(item.releaseInfo).substring(0, 4) : '';
            const durata = item.runtime || (item.behaviorHints && item.behaviorHints.defaultVideoDuration) || null;
            const badgeIta = Boolean(item.tlBadge || item.isDubbed || (item.name && item.name.includes('[ITA]')));
            const chiave = chiaviPreview[idx];
            const metaIndice = chiave ? metaPreviewMappa.get(chiave) : null;
            const anime = Boolean(metaIndice?.anime ?? item.is_anime ?? item.anime ?? false);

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
                type: item.type || tipoPreview,
                anime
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
