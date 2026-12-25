/**
 * Modulo Libreria (Ticket 15 & Ticket 16)
 *
 * Confine di dominio per la libreria dell'utente (watchlist, storico, like, love, ingestione).
 *
 * Regole fondamentali del modulo:
 * 1. "La libreria fornisce fatti, il profilo deduce": i fatti su visioni, liste e
 *    identità dei titoli appartengono alla libreria. Pesi DNA e TasteProfile al profilo.
 * 2. "Se serve a decidere cosa mostrare, non è della libreria".
 * 3. "Un profilo mai sincronizzato resta freddo": se non vi è alcuna cronologia reale
 *    per il profilo, la libreria d'account non viene interrogata per i semi.
 * 4. "Il contesto della libreria è tre chiavi: { userId, profileId, addonUuid }":
 *    isolato nel resolver unico resolveLibraryContext (Emendamento 3).
 * 5. "La macchina a stati della conversione è dichiarata formalmente in conversionStateMachine" (Ticket 16).
 */

const {
    semiDi,
    collectRealSeeds,
    profiloHaCronologiaReale,
    risolviAddonUuid,
    SEED_SIGNAL_WEIGHTS,
    SEED_SIGNAL_LIMITS,
    SEED_RECENTI_QUANTI,
    toSeedMediaType,
    normalizeSeedId,
    getSeedTimestamp,
    keepMostRecentSeed,
    visioniDaItemsLibreria
} = require('./seeds');

const {
    WATCHLIST_PAGE_SIZE,
    leggiWatchlist,
    leggiTitolo,
    trovaItemLibreria,
    trovaItemLibreriaCanonico,
    salvaItemLibreria,
    marcaRimossoLibreria,
    leggiLibreria,
    contaDaConvertire,
    storiaDi,
    cronologiaDi,
    backfillCronologia,
    trovaCronologiaPerIds,
    scriviBatchCronologia,
    chiaveCronologia,
    leggiItemPerStudi,
    leggiLibreriaPerProfilo,
    ensureLibraryIndexesSafe,
    leggiOrdineLibreria,
    salvaOrdineLibreria
} = require('./reader');

const identity = require('./identity');
const { contestoDi } = require('../profile/context');
// I segnali scritti dall'agente (ticket 18): la libreria è la proprietaria dei fatti, e
// `WatchHistory` si tocca solo da qui.
const segnali = require('./signals');
// Lo stato di visione di Stremio è un fatto della libreria: si legge qui, in un posto
// solo (`state`, con fallback ai campi vecchi), e lo usano semi e riconciliazione.
const stremioState = require('./stremioState');
const diagnostica = require('./diagnostica');

async function resolveLibraryContext(input = {}) {
    const ctx = await contestoDi(input);
    return {
        userId: ctx.userId,
        profileId: ctx.profileId,
        addonUuid: ctx.addonUuid
    };
}

// Ingestion services & state machine (Ticket 16)
const LibrarySyncService = require('./ingestion/LibrarySyncService');
const LibraryConverterService = require('./ingestion/LibraryConverterService');
const libraryWatchedService = require('./ingestion/libraryWatchedService');
const libraryMediaTypeResolution = require('./ingestion/libraryMediaTypeResolution');
const libraryIdentityResolution = require('./ingestion/libraryIdentityResolution');
const conversionStateMachine = require('./ingestion/conversionStateMachine');
const libraryConversionAdmission = require('./ingestion/libraryConversionAdmission');
const libraryConversionOutcome = require('./ingestion/libraryConversionOutcome');

// Estrazione fatti Trakt e sincronizzazione raccomandazioni (Ticket 41 - Fetta 1)
const traktFetchers = require('./traktFetchers');
const syncRecommendations = require('./syncRecommendations');

/**
 * Write path unificato per la sincronizzazione dei dati Stremio nella libreria e cronologia (Ticket 16, Emendamento 2).
 *
 * Riceve i dati scaricati da Stremio (liked, loved, library) e li registra nella cronologia (WatchHistory)
 * e nella libreria dell'account (UserLibraryItem), isolando l'accesso attraverso il contesto { userId, profileId, addonUuid }.
 *
 * @param {{userId: string, profileId?: string, addonUuid?: string, stremioData: object}} params
 * @returns {Promise<{success: boolean, context?: object, error?: string}>}
 */
async function ingestStremioData({ userId, profileId = 'global', addonUuid, stremioData } = {}) {
    const context = await resolveLibraryContext({ userId, profileId, addonUuid });
    if (!context.userId || !stremioData) {
        return { success: false, error: 'Parametri insufficienti per ingestStremioData' };
    }

    // 1. Ingestione cronologia (WatchHistory + fan-out + ricalcolo DNA)
    const ProfileBuilder = require('../profile/ProfileBuilder');
    await ProfileBuilder.syncStremioData(context.userId, stremioData, context.profileId);

    // 2. Se abbiamo addonUuid e stremioData.library, aggiorna anche la libreria UserLibraryItem
    if (context.addonUuid && Array.isArray(stremioData.library) && stremioData.library.length > 0) {
        await LibrarySyncService.syncLibraryForUser(context.userId).catch(err => {
            console.warn('[LibraryModule] syncLibraryForUser durante ingestStremioData non-fatale:', err.message);
        });
    }

    return { success: true, context };
}

module.exports = {
    // Porta di lettura semi pesati
    semiDi,
    collectRealSeeds,
    profiloHaCronologiaReale,
    risolviAddonUuid,
    SEED_SIGNAL_WEIGHTS,
    SEED_SIGNAL_LIMITS,
    SEED_RECENTI_QUANTI,
    toSeedMediaType,
    normalizeSeedId,
    getSeedTimestamp,
    keepMostRecentSeed,
    visioniDaItemsLibreria,

    // Stato di visione Stremio (fonte unica)
    leggiStatoStremio: (...args) => stremioState.leggiStatoStremio(...args),
    eVisioneStremio: (...args) => stremioState.eVisioneStremio(...args),
    eVisioneCompletata: (...args) => stremioState.eVisioneCompletata(...args),
    stremioState,

    // Porta di lettura e gestione libreria / watchlist / cronologia
    WATCHLIST_PAGE_SIZE,
    leggiWatchlist,
    leggiTitolo,
    trovaItemLibreria,
    trovaItemLibreriaCanonico,
    salvaItemLibreria,
    marcaRimossoLibreria,
    leggiLibreria,
    contaDaConvertire,
    storiaDi,
    cronologiaDi,
    backfillCronologia,
    trovaCronologiaPerIds,
    scriviBatchCronologia,
    chiaveCronologia,
    leggiItemPerStudi,
    leggiLibreriaPerProfilo,
    ensureLibraryIndexesSafe,
    leggiOrdineLibreria,
    salvaOrdineLibreria,

    // Regole d'identità di dominio (delega dinamica a identity per preservare spy/mock)
    normalizeLibraryId: (...args) => identity.normalizeLibraryId(...args),
    normalizeTitle: (...args) => identity.normalizeTitle(...args),
    normalizeLegacyPosterHost: (...args) => identity.normalizeLegacyPosterHost(...args),
    resolveCanonicalKeys: (...args) => identity.resolveCanonicalKeys(...args),
    planDuplicateMarks: (...args) => identity.planDuplicateMarks(...args),
    applyDuplicateMarks: (...args) => identity.applyDuplicateMarks(...args),
    get LEGACY_APP_HOSTS() { return identity.LEGACY_APP_HOSTS; },
    identity,

    // Scrittore Stremio fuori da qualsiasi lista (Ticket 16, Emendamento 2)
    ingestStremioData,

    // Segnali dell'agente: scrittura etichettata `source: 'agent'` e rimozione mirata (ticket 18)
    SORGENTE_AGENTE: segnali.SORGENTE_AGENTE,
    TIPI_SEGNALE_AGENTE: segnali.TIPI_SEGNALE_AGENTE,
    PRECEDENZA_SEGNALE: segnali.PRECEDENZA_SEGNALE,
    SORGENTI_PUBBLICHE: segnali.SORGENTI_PUBBLICHE,
    etichettaSorgente: segnali.etichettaSorgente,
    ErroreSegnale: segnali.ErroreSegnale,
    scriviSegnaleAgente: segnali.scriviSegnaleAgente,
    rimuoviSegnaleAgente: segnali.rimuoviSegnaleAgente,
    leggiRegoleSemi: segnali.leggiRegoleSemi,
    ignoraSeme: segnali.ignoraSeme,
    rimuoviIgnoraSeme: segnali.rimuoviIgnoraSeme,
    overrideSeme: segnali.overrideSeme,

    // Diagnostica libreria condivisa tra GET /api/profilo/libreria e /api/agent/v1/state
    normalizzaVoceLibreria: diagnostica.normalizzaVoceLibreria,
    applicaOverrideLibreria: diagnostica.applicaOverrideLibreria,
    arricchisciConTipoIncoerente: diagnostica.arricchisciConTipoIncoerente,
    rilevaTitoliAmbigui: diagnostica.rilevaTitoliAmbigui,
    risoluzioniSospette: diagnostica.calcolaRisoluzioniSospette,

    // Estrazione fatti Trakt e sincronizzazione raccomandazioni (Ticket 41 - Fetta 1)
    safeTraktFetchDetailed: (...args) => traktFetchers.safeTraktFetchDetailed(...args),
    safeTraktFetch: (...args) => traktFetchers.safeTraktFetch(...args),
    fetchRecentHistory: (...args) => traktFetchers.fetchRecentHistory(...args),
    fetchRecentRatings: (...args) => traktFetchers.fetchRecentRatings(...args),
    traktFetchers,
    isStremioSyncDueForUser: syncRecommendations.isStremioSyncDueForUser,
    syncIncrementalRecommendations: syncRecommendations.syncIncrementalRecommendations,
    syncRecommendations,

    // Servizi di Ingestione (Ticket 16)
    LibrarySyncService,
    LibraryConverterService,
    syncLibraryForUser: (...args) => LibrarySyncService.syncLibraryForUser(...args),
    convertAll: (...args) => LibraryConverterService.convertAll(...args),
    previewWatchedLibrary: (...args) => libraryWatchedService.previewWatchedLibrary(...args),
    removeWatchedLibrary: (...args) => libraryWatchedService.removeWatchedLibrary(...args),
    findWatchedItems: (...args) => libraryWatchedService.findWatchedItems(...args),
    resolveItemMediaType: (...args) => libraryMediaTypeResolution.resolveItemMediaType(...args),
    resolveTmdbIdentity: (...args) => libraryIdentityResolution.resolveTmdbIdentity(...args),

    // Macchina a stati di conversione dichiarata (Ticket 16)
    CONVERSION_STATES: conversionStateMachine.CONVERSION_STATES,
    MAX_CONVERSION_ATTEMPTS: conversionStateMachine.MAX_CONVERSION_ATTEMPTS,
    PARKED_REASONS: conversionStateMachine.PARKED_REASONS,
    getConversionState: conversionStateMachine.getConversionState,
    isParked: conversionStateMachine.isParked,
    readConversionAttempts: conversionStateMachine.readConversionAttempts,
    isEligibleForConversion: conversionStateMachine.isEligibleForConversion,
    applyConversionAttempt: conversionStateMachine.applyConversionAttempt,
    unparkItem: conversionStateMachine.unparkItem,
    summarizeParkedRun: conversionStateMachine.summarizeParkedRun,
    evaluateConversionAdmission: libraryConversionAdmission.evaluateConversionAdmission,
    selectConvertibleItems: libraryConversionAdmission.selectConvertibleItems,
    decideConversionOutcome: libraryConversionOutcome.decideConversionOutcome,
    applyConversionOutcome: libraryConversionOutcome.applyConversionOutcome,
    buildConversionState: libraryConversionOutcome.buildConversionState,
    summarizeUnresolvedRun: libraryConversionOutcome.summarizeUnresolvedRun,
    conversionStateMachine,

    // Ingestion namespace completo
    ingestion: {
        LibrarySyncService,
        LibraryConverterService,
        libraryWatchedService,
        libraryMediaTypeResolution,
        libraryIdentityResolution,
        conversionStateMachine,
        libraryConversionAdmission,
        libraryConversionOutcome
    }
};
