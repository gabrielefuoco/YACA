/**
 * Modulo Profilo (Ticket 21 & Ticket 26)
 *
 * Confine di dominio per il contesto, l'anagrafica profili, le leve del tipo
 * (`generale | anime | bambini`), i cursori del profilo, lo stato UI (ProfileUiState)
 * e le deduzioni (TasteProfile, staleness).
 *
 * Regole fondamentali del modulo:
 * 1. "La libreria fornisce fatti, il profilo deduce" (Decisione 11/16).
 * 2. Invariante «almeno uno»: ogni account ha almeno un profilo, l'ultimo non si
 *    elimina; i consumatori non vedono mai l'assenza.
 * 3. Il profilo è l'unico aggregato che tocca `AddonConfig.profiles[]`.
 * 4. La porta espone il profilo grezzo (`profiloDi`) e il contesto unico (`contestoDi`).
 * 5. Lo stato UI (`raw_ui_state`) è posseduto da questo modulo via `ProfileUiState` (Decisione 2).
 * 6. Le leve sono USCITE di `derivaLeve(tipo)` (`src/profile/tipo.js`).
 */

const {
    selettoriEffettivi
} = require('./selettoriEffettivi');

const {
    contestoDi,
    risolviContesto,
    ignoraPresetLegacy,
    LEGACY_HERO_IDS
} = require('./context');

const {
    PROFILO_DI_RIPIEGO_ID,
    profiloDiPartenza,
    defaultGlobalProfile,
    risolviProfiloAttivo,
    resolveActiveProfileId,
    leggiUiState,
    salvaUiState,
    selectedPresetsDi,
    assicuraProfiloInConfig,
    profiliDi,
    profiloDi,
    leggiSliders,
    scriviSliders,
    opzioniGrafo
} = require('./door');

// Anagrafica dei profili (ticket 04): creare, rinominare, cambiare tipo, eliminare, attivare.
const anagrafica = require('./anagrafica');
// Leve dei tre tipi di profilo (ticket 03).
const tipo = require('./tipo');

// Deduzioni esistenti (ProfileBuilder, ProfileScorer)
const ProfileBuilder = require('./ProfileBuilder');
const ProfileScorer = require('./ProfileScorer');

// Staleness del profilo (Ticket 41 - Fetta 1)
const {
    PROFILE_SYNC_INTERVAL_MS,
    STREMMIO_SYNC_INTERVAL_MS,
    isProfileSyncDue,
    isStremioSyncDue
} = require('./profileStaleness');

// Deduzioni e analisi vettoriale (Ticket 41 - Fetta 1)
const {
    extractVectorByPrefix,
    computeTopElements,
    computeTopGenres,
    computeTopKeywords
} = require('./vectorElements');

// Estrazione contesto del profilo (Ticket 41 - Fetta 1)
const { fetchProfileContext, getTasteProfile, touchTasteProfile } = require('./profileContext');

// Impressioni delle raccomandazioni (Ticket 41 - Step 6)
const { recordRecommendationImpressions, registraImpressioni } = require('./impressions');

// Modalità del profilo (ticket 01).
// Fondamenta additive: nessun consumatore vivo le legge ancora.

module.exports = {
    // La porta del modulo (Ticket 21 & Ticket 26)
    profiliDi,
    profiloDi,
    selettoriEffettivi,
    contestoDi,
    risolviContesto,
    ignoraPresetLegacy,
    LEGACY_HERO_IDS,
    risolviProfiloAttivo,
    resolveActiveProfileId,
    defaultGlobalProfile,
    fetchProfileContext,
    getTasteProfile,
    touchTasteProfile,
    recordRecommendationImpressions,
    registraImpressioni,

    // Staleness e sincronizzazione (Ticket 41)
    PROFILE_SYNC_INTERVAL_MS,
    STREMMIO_SYNC_INTERVAL_MS,
    isProfileSyncDue,
    isStremioSyncDue,

    // Analisi vettoriale e preferenze di gusto (Ticket 41)
    extractVectorByPrefix,
    computeTopElements,
    computeTopGenres,
    computeTopKeywords,

    // Gestione UI State (Ticket 26, Decisione 2)
    leggiUiState,
    salvaUiState,
    selectedPresetsDi,

    // Comandi anagrafica profili (ticket 04)
    vistaProfilo: anagrafica.vistaProfilo,
    elencaProfili: anagrafica.elencaProfili,
    creaProfilo: anagrafica.creaProfilo,
    duplicaProfilo: anagrafica.duplicaProfilo,
    rinominaProfilo: anagrafica.rinominaProfilo,
    cambiaTipoProfilo: anagrafica.cambiaTipoProfilo,
    eliminaProfilo: anagrafica.eliminaProfilo,
    attivaProfilo: anagrafica.attivaProfilo,

    // Deduzioni
    ProfileBuilder,
    ProfileScorer,

    // Tipo del profilo e leve (ticket 03)
    PROFILO_DI_RIPIEGO_ID,
    profiloDiPartenza,
    assicuraProfiloInConfig,
    TIPI: tipo.TIPI,
    TIPO_DEFAULT: tipo.TIPO_DEFAULT,
    NOMI_TIPI: tipo.NOMI_TIPI,
    isTipoValido: tipo.isTipoValido,
    normalizzaTipo: tipo.normalizzaTipo,
    derivaLeve: tipo.derivaLeve,
    tipoDiProfilo: tipo.tipoDiProfilo,
    leveDiProfilo: tipo.leveDiProfilo,
    selettoriDaLeve: tipo.selettoriDaLeve,
    leggiSliders,
    scriviSliders,
    opzioniGrafo
};

