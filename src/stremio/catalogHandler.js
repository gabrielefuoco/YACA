/**
 * src/stremio/catalogHandler.js
 *
 * Serving del catalogo Stremio (Ticket 41 - Fetta 2 e 3).
 * Orchestra le richieste di catalogo coordinando i moduli di dominio:
 * - src/catalog: definizioni, filtri, router, formattazione
 * - src/anime: stato anime, conformità e badge airing
 * - src/stremio/meta: allineamento id film
 * - src/indice: interrogazione e risoluzione id
 * - src/pool: composizione delle righe hero (invocata ad un unico punto tramite il router)
 */

const { createTmdbClient } = require('../clients/tmdb');
const cache = require('../cache');
const { CACHE_TTL_MS, CATALOG_PAGE_SIZE } = require('../config');
const { EPISODE_CATALOG_IDS } = require('./constants');

const CatalogRouter = require('./CatalogRouter');
const { hydrateEpisodeBadgesFromCache } = require('../stremio/processors/MetadataHydrator');
const { formatStremioCatalog } = require('../stremio/formatters/StremioFormatter');
const {
    normalizeAnimeMarker,
    isAiringStateCatalog,
    isItemAnime
} = require('../anime');
const { isCatalogConformant, isAlwaysVisible } = require('../catalog/catalogKind');
const { isItemInappropriateForKids } = require('../catalog/kidsModeFilters');
const {
    BADGE_CATALOG_VERSION,
    canonicalCatalogDefinition,
    resolveCatalogDefinition,
    buildCatalogDesc
} = require('../catalog/catalogDefinition');
const { SORT_ITA } = require('../catalog/catalogSorting');
const { isDailyWindowCatalog, isHeroCatalogId } = require('../catalog/registry');
const { applyPostCacheBadges } = require('./badges');
const { allineaIdFilm } = require('./meta');
const { leggiHomeCorrente, tokenHome } = require('../pool/istantanea');

function logCatalogTiming({ id, catalog, cache, ms, titles }) {
    const count = Array.isArray(titles) ? titles.length : (Number(titles) || 0);
    console.log(`[CatalogTiming] id=${id} catalog=${catalog} cache=${cache} ms=${ms} titles=${count}`);
}

/**
 * Funzione principale (Orchestrator) che riceve la richiesta da Stremio ed elabora il catalogo.
 */
/**
 * L'opzione «Lingua: Solo italiano» del menu di riga. Stremio rimanda il valore così com'è nel
 * manifest, ma accettiamo anche le forme corte. Un valore non riconosciuto **non** filtra: su un
 * filtro che toglie titoli, indovinare è peggio che non fare niente.
 */
function linguaSoloIta(extra) {
    const v = String(extra?.lingua || '').trim().toLowerCase();
    return v === 'solo italiano' || v === 'ita' || v === 'italiano';
}

/**
 * La stessa scelta presa dal menu `sortBy` (`SORT_ITA`). Vive lì perché il menu `lingua` è il
 * quarto selettore della riga e Stremio ne mostra inline solo tre: senza questa porta il filtro
 * restava invisibile. Filtrare e ordinare per popolarità, non un ordinamento.
 */
function sortSoloIta(extra) {
    const v = String(extra?.sortBy || '').trim().toLowerCase();
    return v === String(SORT_ITA).toLowerCase();
}

/** La `lingua` nel manifest serve solo al filtro ITA: nella chiave di cache è rumore. */

async function catalogHandler(rawArgs, userConfig, hostUrl) {
    // «Solo in italiano» (menu lingua o voce dentro sortBy) non è un ordinamento: si
    // consuma qui prima del compilatore SQL. La semantica effettiva è sempre
    // `onlyIta: true` + `popularity.desc` canonico (se non c'è già un ordinamento
    // esplicito scelto dall'utente), e l'extra viene normalizzato — via la `lingua`,
    // che non ha altri significati — così le due porte producono la stessa chiave
    // di cache. Senza `sortBy` esplicito anche il menu Lingua ordina per popolarità.
    const itaDaMenuLingua = linguaSoloIta(rawArgs?.extra);
    const itaDaSort = sortSoloIta(rawArgs?.extra);
    const soloIta = itaDaMenuLingua || itaDaSort;
    const extraNormalizzato = { ...(rawArgs?.extra || {}) };
    const avevaLingua = Object.prototype.hasOwnProperty.call(extraNormalizzato, 'lingua');
    if (Object.prototype.hasOwnProperty.call(extraNormalizzato, 'lingua')) delete extraNormalizzato.lingua;
    if (soloIta) {
        const sortEsplicito = !itaDaSort && extraNormalizzato.sortBy
            ? String(extraNormalizzato.sortBy).trim()
            : null;
        extraNormalizzato.sortBy = sortEsplicito || 'popularity.desc';
    }
    const args = (soloIta || avevaLingua)
        ? { ...rawArgs, extra: extraNormalizzato }
        : rawArgs;
    const { id, type, extra, filters: directFilters } = args;
    const skip = extra?.skip || 0;
    
    // Resolve active profile settings directly from userConfig (prioritizing context if resolved at edge)
    const rawSettings = userConfig?.profiles?.find((p) => p.id === userConfig.activeProfileId)?.settings || {};
    const activeProfileSettings = userConfig?.context
        ? {
            ...rawSettings,
            typeSelectors: userConfig.context.selettoriEffettivi || rawSettings.typeSelectors,
            kidsMode: userConfig.context.kidsMode !== undefined ? userConfig.context.kidsMode : rawSettings.kidsMode,
            onlyIta: userConfig.context.onlyIta !== undefined ? Boolean(userConfig.context.onlyIta) : Boolean(rawSettings.onlyIta),
            // La scelta per riga («Solo italiano» nel menu Lingua, o «Solo in italiano» nel menu
            // degli ordinamenti) vince come richiesta esplicita sulla riga; è locale a questa
            // richiesta e non tocca il profilo.
            ...(soloIta ? { onlyIta: true } : {}),
            sliders: userConfig.context.sliders || userConfig.context.slider || rawSettings.sliders || rawSettings.slider
        }
        : {
            ...rawSettings,
            onlyIta: Boolean(rawSettings.onlyIta) || soloIta,
            sliders: rawSettings.sliders || rawSettings.slider
        };
    
    // TMDB Client Initialization
    const { chiaveEffettiva } = require('../configurazione');
    const tmdbApiKey = chiaveEffettiva({ account: userConfig, servizio: 'tmdb' });
    if (!tmdbApiKey) {
        throw new Error("Manca la TMDB API KEY nella configurazione.");
    }
    const tmdbClient = createTmdbClient(tmdbApiKey);
    // Il tier "fast/slow" non esisteva: `userConfig.ttl` non è mai impostato e `catalogTier` non
    // era letto da nessuno. Un solo TTL di partenza, poi le finestre strette sotto.
    const tmdbFetchOptions = {};

    let baseId = id;
    if (id && id.startsWith('yaca_preset_')) {
        baseId = id.replace('yaca_preset_', '');
    }

    const catalogMeta = resolveCatalogDefinition(id, userConfig, baseId);
    const isManuale = catalogMeta?.source === 'manuale' && Array.isArray(catalogMeta?.titoli);

    // GUARDIA TIPO: nel profilo un catalogo fuori asse anime non esiste —
    // `{ metas: [] }`, mai una riga vuota con contenuti sbagliati. Le leve vengono dal
    // tipo del profilo (`derivaLeve`), calcolate a monte in `contestoDi`.
    const leve = userConfig?.context?.leve || null;
    if (leve) {
        const { conformeAlTipo } = require('../profile/tipo');
        const daValutare = catalogMeta || { id, type };
        if (!conformeAlTipo(daValutare, leve)) {
            return { metas: [] };
        }
    }

    // GUARDIA CONFORMITÀ (definizione del catalogo): un catalogo non conforme alle
    // leve del profilo (proiezione dei selettori) -> { metas: [] }.
    const targetCatalog = catalogMeta || { id, type };
    const leveSelettori = leve
        ? require('../profile/tipo').selettoriDaLeve(leve)
        : activeProfileSettings?.typeSelectors;
    if (!isCatalogConformant(targetCatalog, leveSelettori)) {
        return { metas: [] };
    }

    const isHero = isHeroCatalogId(id) || isHeroCatalogId(baseId);
    // Ticket 17: l'id dell'istantanea viva entra nella chiave della pagina servita.
    // Senza istantanea (o con `AGENT_API` spento) resta `undefined` e la chiave è quella di oggi.
    const istantaneaViva = isHero
        ? await leggiHomeCorrente({
            userId: userConfig?.userId,
            profileId: userConfig?.context?.profileId || userConfig?.activeProfileId
        })
        : null;
    let graphVersions = undefined;
    if (isHero) {
        const { graphClient } = require('../clients');
        if (istantaneaViva) {
            // L'istantanea è già ferma: niente giro di `/health`, solo la cache RAM se c'è.
            graphVersions = typeof graphClient.getGraphHealthVersionsCached === 'function'
                ? graphClient.getGraphHealthVersionsCached()
                : null;
        } else {
            try {
                graphVersions = await graphClient.getGraphHealthVersions();
            } catch (_e) {
                graphVersions = null;
            }
        }
    }

    // Check Full CACHE Request. La chiave nasce DOPO la risoluzione del catalogo,
    // perché la sua definizione è uno degli ingredienti.
    const catalogDesc = buildCatalogDesc({
        id,
        baseId,
        type,
        extra,
        directFilters,
        skip,
        catalogMeta,
        userConfig,
        activeProfileSettings,
        graphVersions,
        ...(istantaneaViva ? { istantanea: tokenHome(istantaneaViva) } : {})
    });

    const ttl = CACHE_TTL_MS;

    let builds = 0;

    const fetchCatalog = async () => {
        builds += 1;
        const buildStartedAt = Date.now();
        let builtMetas = 0;
        try {
            const routerArgs = { ...args, extra: { ...extra, hostUrl } };

            const isKidsMode = Boolean(activeProfileSettings?.kidsMode);
            const animeSelector = activeProfileSettings?.typeSelectors?.anime;
            const isSubjectCatalog = !isAlwaysVisible(id) && !isAlwaysVisible(baseId) && !extra?.search;
            const isAnimeCatalog = Boolean(
                catalogMeta?.isAnime ||
                targetCatalog?.isAnime ||
                catalogMeta?.filters?.isAnime ||
                directFilters?.isAnime ||
                directFilters?.filters?.isAnime
            );
            const hasPostFetchFilter = isKidsMode || (isSubjectCatalog && (animeSelector === 'exclude' || animeSelector === 'only')) || isAnimeCatalog;

            function matchesFilters(item) {
                if (!item) return false;
                if (!isManuale && (type === 'movie' || type === 'series')) {
                    const medium = item.media_type || (item.type === 'series' ? 'tv' : item.type);
                    if (medium) {
                        const expectedType = type === 'series' ? 'tv' : 'movie';
                        const accettati = expectedType === 'tv' ? ['tv', 'series'] : ['movie'];
                        if (!accettati.includes(medium) && medium !== 'person') return false;
                    }
                }
                if (isKidsMode && isItemInappropriateForKids(item)) {
                    return false;
                }
                if (!isManuale && isSubjectCatalog && (animeSelector === 'exclude' || animeSelector === 'only')) {
                    const isAnime = isItemAnime(item);
                    if (animeSelector === 'exclude' && isAnime) return false;
                    if (animeSelector === 'only' && !isAnime) return false;
                }
                if (!isManuale && isAnimeCatalog && !isItemAnime(item)) {
                    return false;
                }
                return true;
            }

            // La pagina è quella di sempre (20). La fonte pagina di suo alla stessa misura
            // (TMDB: 20), e una pagina più corta vuol dire fonte esaurita: si smette senza una
            // fetch in più. Se `CATALOG_PAGE_SIZE` viene alzato, si continua a leggere la fonte.
            const TARGET_PAGE_SIZE = CATALOG_PAGE_SIZE;
            const PAGINA_SORGENTE = 20;
            const MAX_PAGES = Math.ceil(TARGET_PAGE_SIZE / PAGINA_SORGENTE) + 3;
            const seenIds = new Set();
            const deduplicatedResults = [];

            if (!hasPostFetchFilter) {
                // Percorso deterministico invariato per richieste ordinarie (senza kids / selettori anime)
                let results = await CatalogRouter.routeCatalogRequest(routerArgs, userConfig, tmdbClient, tmdbApiKey, activeProfileSettings, tmdbFetchOptions, catalogMeta);
                results = (results || []).map(item => {
                    normalizeAnimeMarker(item);
                    return item;
                });
                // I cataloghi manuali possono mescolare film e serie scelti a mano con chiavi
                // tipizzate: il filtro sul medium del manifest taglierebbe metà lista.
                if (!isManuale && (type === 'movie' || type === 'series')) {
                    results = results.filter(i => {
                        const medium = i.media_type || (i.type === 'series' ? 'tv' : i.type);
                        if (medium) {
                            const expectedType = type === 'series' ? 'tv' : 'movie';
                            const accettati = expectedType === 'tv' ? ['tv', 'series'] : ['movie'];
                            return accettati.includes(medium) || medium === 'person';
                        }
                        return true;
                    });
                }
                for (const item of results) {
                    const uniqueKey = item.id || (item.rawTMDB && item.rawTMDB.id);
                    if (uniqueKey) {
                        if (!seenIds.has(uniqueKey)) {
                            seenIds.add(uniqueKey);
                            deduplicatedResults.push(item);
                        }
                    } else {
                        deduplicatedResults.push(item);
                    }
                }
            } else {
                // I filtri agiscono PRIMA del taglio: paginazione a monte finché la pagina non è piena o la fonte è esausta
                let currentSkip = skip;
                let pagesFetched = 0;

                while (deduplicatedResults.length < TARGET_PAGE_SIZE && pagesFetched < MAX_PAGES) {
                    pagesFetched++;
                    const pageArgs = { ...args, extra: { ...extra, skip: currentSkip, hostUrl } };
                    let batch = await CatalogRouter.routeCatalogRequest(pageArgs, userConfig, tmdbClient, tmdbApiKey, activeProfileSettings, tmdbFetchOptions, catalogMeta);
                    if (!Array.isArray(batch) || batch.length === 0) break;

                    for (const rawItem of batch) {
                        normalizeAnimeMarker(rawItem);
                        if (matchesFilters(rawItem)) {
                            const uniqueKey = rawItem.id || (rawItem.rawTMDB && rawItem.rawTMDB.id);
                            if (uniqueKey) {
                                if (!seenIds.has(uniqueKey)) {
                                    seenIds.add(uniqueKey);
                                    deduplicatedResults.push(rawItem);
                                }
                            } else {
                                deduplicatedResults.push(rawItem);
                            }
                            if (deduplicatedResults.length >= TARGET_PAGE_SIZE) break;
                        }
                    }

                    if (deduplicatedResults.length >= TARGET_PAGE_SIZE) break;
                    if (batch.length < PAGINA_SORGENTE) break;
                    currentSkip += batch.length;
                }
            }

            if (deduplicatedResults.length === 0) {
                return { metas: [] };
            }

            let finalResults = deduplicatedResults.slice(0, TARGET_PAGE_SIZE);

            // 3. IDRATAZIONE BADGE EPISODI DALLA CACHE
            const shouldBadge = type === 'series' && (catalogMeta?.showEpisodeBadge === true || EPISODE_CATALOG_IDS.has(baseId));
            if (shouldBadge) {
                await hydrateEpisodeBadgesFromCache(finalResults, tmdbApiKey);
            }

            // 4. FORMATTAZIONE (STREMIO)
            const isLandscape = activeProfileSettings.isLandscapeEnabled || catalogMeta?.isLandscape || false;
            const formattedData = formatStremioCatalog(
                finalResults,
                baseId,
                type,
                userConfig,
                isLandscape,
                hostUrl,
                catalogMeta
            );

            builtMetas = formattedData?.metas?.length || 0;
            return formattedData;
        } catch (e) {
            console.error(`[CATALOG] Error in catalog generation pipeline:`, e);
            throw e;
        } finally {
            logCatalogTiming({
                id,
                catalog: baseId,
                cache: 'build',
                ms: Date.now() - buildStartedAt,
                titles: builtMetas
            });
        }
    };

    const isWatchlistCatalog = typeof id === 'string' && id.startsWith('yaca_watchlist');
    const isDailyWindow = isDailyWindowCatalog(id);
    const isAiringStateCatalogId = isAiringStateCatalog(baseId, catalogMeta);

    // Un solo posto decide il TTL effettivo. Le finestre strette non sono un dettaglio di cache:
    // un catalogo che si muove (watchlist) o che cambia ogni giorno (daily window, simulcast) non
    // deve restare fermo 14 giorni come i cataloghi stabili.
    const TTL_WATCHLIST = 2 * 60 * 1000;          // la libreria dell'utente si muove a ogni visione
    const TTL_DAILY_WINDOW = 36 * 60 * 60 * 1000; // "novità": cambia ogni giorno
    const TTL_SIMULCAST = 20 * 60 * 1000;         // episodi: la fonte si aggiorna ogni 15 minuti
    let ttlEffettivo = ttl;
    if (isWatchlistCatalog) ttlEffettivo = Math.min(ttlEffettivo, TTL_WATCHLIST);
    if (isDailyWindow) ttlEffettivo = Math.min(ttlEffettivo, TTL_DAILY_WINDOW);
    if (isAiringStateCatalogId) ttlEffettivo = Math.min(ttlEffettivo, TTL_SIMULCAST);
    catalogDesc.ttl = ttlEffettivo;

    const requestStartedAt = Date.now();
    // Se il grafo non ha risposto, la chiave di una riga hero sarebbe SENZA le sue versioni:
    // usarla — in lettura o in scrittura — riapre il baco del ticket 55, cioè una riga vecchia
    // servita per 14 giorni sotto una chiave che non sa distinguere le ricette. Un guasto
    // transitorio non si memorizza (decisione 14): si ricalcola, e si torna in cache da soli
    // appena il grafo risponde.
    const versioniGrafoIgnote = isHero && !(graphVersions && graphVersions.artefatto && graphVersions.ricetta);
    let responseData;
    const isUncached = Boolean(extra?.search || baseId === 'yaca_search_history' || versioniGrafoIgnote);
    if (isUncached) {
        responseData = await fetchCatalog();
    } else if (extra?.warmupMode) {
        responseData = await cache.leggi(catalogDesc, fetchCatalog);
    } else {
        responseData = await cache.leggi(catalogDesc, fetchCatalog);
    }

    if (!isUncached && responseData && userConfig?.userId && typeof cache.registraChiaveCatalogoUtente === 'function') {
        const derived = cache.deriva(catalogDesc);
        await cache.registraChiaveCatalogoUtente(userConfig.userId, derived.chiave, ttlEffettivo);
    }

    if (builds === 0 && !versioniGrafoIgnote) {
        logCatalogTiming({
            id,
            catalog: baseId,
            cache: 'hit',
            ms: Date.now() - requestStartedAt,
            titles: responseData?.metas?.length || 0
        });
    }

    if (!responseData) {
        return { metas: [] };
    }

    const conBadge = await applyPostCacheBadges(
        responseData,
        userConfig,
        hostUrl,
        catalogMeta,
        type,
        baseId
    );

    return allineaIdFilm(conBadge);
}

module.exports = {
    catalogHandler,
    BADGE_CATALOG_VERSION,
    allineaIdFilm,
    canonicalCatalogDefinition,
    resolveCatalogDefinition,
    applyPostCacheBadges
};
