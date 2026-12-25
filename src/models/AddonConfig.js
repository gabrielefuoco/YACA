const mongoose = require('mongoose');

/**
 * AddonConfig: The read-only, 100% anonymous profile for Stremio.
 * Exposes addon configuration to Stremio safely.
 * If this URL is shared, no sensitive data is compromised.
 *
 * IMPORTANT: This document is completely decoupled from user identity.
 * The relationship is strictly unidirectional:
 *   - UserAccount "knows" which UUID it owns (addonUuid).
 *   - AddonConfig only knows its own uuid.
 * When the backend needs to join, it queries:
 *   AddonConfig.findOne({ uuid: userAccount.addonUuid })
 *
 * Primary Key: uuid (corresponds to addonUuid in UserAccount).
 */

// Explicit subdocument schema for catalog objects (created by profileProcessor).
const catalogSchema = new mongoose.Schema({
    id: { type: String, required: true },
    name: String,
    type: String,
    source: String,
    filters: mongoose.Schema.Types.Mixed,
    queries: [mongoose.Schema.Types.Mixed],
    // La sintassi della ricerca (fetta 6): forma canonica del catalogo.
    testo: String,
    // Snapshot compilato di `testo`; si rilegge da qui e si ri-parsa solo se manca.
    intenti: [mongoose.Schema.Types.Mixed],
    raw_prompt: String,
    emoji: String,
    isAnime: Boolean,
    // Lista esplicita di titoli per i cataloghi manuali (API agente): chiavi tipizzate
    // canoniche (`movie:<id>` / `tv:<id>`), nell'ordine scelto dall'utente.
    titoli: { type: [String], default: undefined },
    // Solo per cataloghi manuali marcati `tipo: "bambini"` (usato da Esplora / servibilità).
    isKids: Boolean
}, { _id: false });

/**
 * I tre tipi del profilo (ticket 01 §2, ticket 03). Il modello non importa
 * `src/profile/tipo.js` per non invertire la dipendenza modello -> profilo:
 * l'elenco qui è la dichiarazione di persistenza, la derivazione delle leve
 * (`derivaLeve`) vive nel profilo.
 */
const TIPI = ['generale', 'anime', 'bambini'];

/**
 * Voce dei cataloghi attivi di un profilo (ticket 01): l'ID del catalogo e la sua
 * posizione nell'ordine. La definizione del catalogo non si duplica qui: vive nei
 * preset, negli scaffali del grafo o fra le creazioni dell'account.
 */
const voceCatalogoSchema = new mongoose.Schema({
    id: { type: String, required: true },
    ordine: { type: Number, default: 0 }
}, { _id: false });

/**
 * DNA: stessi campi sia sul profilo legacy sia a livello account (ticket 02).
 * La funzione evita di condividere lo stesso oggetto schema fra i due path.
 */
function dnaFields() {
    return {
        genres: { type: Map, of: Number },
        keywords: { type: Map, of: Number },
        networks: { type: Map, of: Number }
    };
}

const addonConfigSchema = new mongoose.Schema({
    uuid: { type: String, required: true, unique: true, index: true },
    // REMOVED: userId — this document must remain 100% anonymous.
    // The join is done via UserAccount.addonUuid → AddonConfig.uuid.

    profiles: [{
        id: { type: String, required: true },
        name: { type: String, required: true },
        /** Emoji scelta dall'utente, separata dal nome: sopravvive al rename. */
        emoji: String,
        /**
         * Il tipo del profilo (ticket 01 §2): sorgente unica delle leve. È
         * modificabile: cambiarlo svuota la home corrente, la cura resta.
         */
        tipo: { type: String, enum: TIPI, default: 'generale' },
        /**
         * I cataloghi attivi del profilo, con il loro ordine (ticket 01).
         * Chiave assente = seed di default, array vuoto = niente attivo: la
         * distinzione è portante, quindi il campo NON ha un default.
         */
        catalogs: {
            type: [voceCatalogoSchema],
            // Niente default: un array vuoto automatico cancellerebbe la differenza fra
            // «assente» (seed di default) e «vuoto» (nessun catalogo attivo).
            default: undefined,
            validate: {
                validator: function (v) {
                    if (!v || !Array.isArray(v)) return true;
                    const ids = v.map(c => c.id).filter(Boolean);
                    const uniqueIds = new Set(ids);
                    return ids.length === uniqueIds.size;
                },
                message: 'I cataloghi all\'interno di un profilo devono avere ID univoci.'
            }
        },
        /** Cursori del profilo (ticket 01): due assi, uno per profilo. */
        sliders: {
            tonalita: Number,
            notorieta: Number
        },
        settings: {
            onlyIta: { type: Boolean, default: false },
            manualDNA: [mongoose.Schema.Types.Mixed],
            suggestedDNA: [mongoose.Schema.Types.Mixed],
            // Scritto da updateSyncTimestamp: senza la dichiarazione, strict lo scarta.
            lastSync: Date
        },
        raw_ui_state: mongoose.Schema.Types.Mixed, // Ok to leave Mixed for frontend UI state

        // DNA: Inferred taste traits from ProfileBuilder.
        // Uses Map<String, Number> so Mongoose validates that all scores are numeric.
        dna: dnaFields()
    }],
    customCatalogs: [catalogSchema],
    config: {
        activeProfileId: String,
        /** Lingua, regione e chiavi d'account (ticket 01 §3): dell'account, non del profilo. */
        language: String,
        region: String,
        includeAdult: Boolean,
        tmdbKey: String,
        fastPresetRefresh: Boolean,
        configVersion: String,
        manifestFingerprint: String,
        pendingStremioResync: { type: Boolean, default: false },
        // Bookkeeping del sync Stremio scritto da updateSyncTimestamp (ora in src/stremio/collection.js):
        // se non sono dichiarati qui, mongoose in strict li elimina dall'update, che resta vuoto,
        // e MongoDB rifiuta l'arrayFilters di `profiles.$[elem]` facendo fallire tutto il sync.
        lastStremioSync: Date,
        nextSyncInterval: Number,
        // Ultima richiesta del manifest da parte di un client Stremio (handoff v8 §4):
        // serve a diagnosticare la cache del client (data + user-agent, nessun URL).
        ultimoFetchManifest: {
            il: Date,
            userAgent: String
        }
    },
    /**
     * Storico leggero delle modifiche ai cataloghi attivi (handoff v8 §7): attivazioni,
     * riordini, riconciliazioni e creazioni. Non è uno snapshot: solo { il, configVersion,
     * origine, profilo, cambi }.
     */
    /**
     * Id di catalogo spenti esplicitamente dall'utente (handoff v8 §1): la riconciliazione
     * alla compilazione non li riattiva. `attivaCatalogo` li aggiorna.
     */
    cataloghiDisattivati: [String],
    cataloghiStorico: [{
        il: Date,
        configVersion: String,
        origine: String,
        profilo: String,
        cambi: { type: [mongoose.Schema.Types.Mixed], default: [] }
    }],
    /**
     * DNA dell'account (ticket 02): uno solo, calcolato su tutta la storia.
     * Stessa forma del DNA che i profili portavano prima. Nessun consumatore lo
     * legge ancora; `calcolaDnaAccount` è in dry-run per default.
     */
    dna: dnaFields(),
    syncStatus: {
        isSyncing: { type: Boolean, default: false },
        total: { type: Number, default: 0 },
        current: { type: Number, default: 0 },
        lastSync: Date,
        lastLibrarySync: Date
    }
}, { timestamps: true });

module.exports = mongoose.models.AddonConfig || mongoose.model('AddonConfig', addonConfigSchema);
