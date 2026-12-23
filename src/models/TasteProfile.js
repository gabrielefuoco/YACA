const mongoose = require('mongoose');

const tasteProfileSchema = new mongoose.Schema({
    owner: {
        type: String,
        required: true,
        index: true
    },
    // Contesto = id del PROFILO (ticket 01 §5): un gusto per (owner, profilo).
    // Nessun default: l'id speciale `global` non esiste più, e un default lo
    // farebbe rinascere a ogni scrittura che dimentica il contesto.
    context: {
        type: String,
        required: true,
        index: true
    },
    // Compiled Vectors (pre-computed by frontend vectorEngine)
    compiledVectors: {
        V_static: { type: mongoose.Schema.Types.Mixed, default: {} },
        V_active: { type: mongoose.Schema.Types.Mixed, default: {} },
        V_final: { type: mongoose.Schema.Types.Mixed, default: {} },
        V_clusters: { type: mongoose.Schema.Types.Mixed, default: [] },
        lastComputed: { type: Date }
    },
    // ID to human-readable Name mapping
    idNames: {
        type: Map,
        of: String,
        default: {}
    },
    // Sync & Onboarding
    syncStatus: {
        isSyncing: { type: Boolean, default: false },
        total: { type: Number, default: 0 },
        current: { type: Number, default: 0 },
        lastSync: { type: Date }
    },
    onboardingCompleted: { 
        type: Boolean, 
        default: false 
    },
    lastUpdated: {
        type: Date,
        default: Date.now
    }
}, {
    timestamps: true
});

// Indice unico composto per utente + contesto
tasteProfileSchema.index({ owner: 1, context: 1 }, { unique: true });

const TasteProfile = mongoose.models.TasteProfile || mongoose.model('TasteProfile', tasteProfileSchema);

module.exports = TasteProfile;
