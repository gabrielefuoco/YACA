const mongoose = require('mongoose');

/**
 * ProfileSeedRule: regole per profilo sui semi (ticket 04 handoff-v4).
 *
 * Perché una collezione a parte invece di mutare WatchHistory o UserLibraryItem:
 * - Un seme ignorato deve restare in cronologia raw (solo escluso dai semi, dai totali,
 *   dalle righe e dal motore), così la regola è reversibile con DELETE.
 * - Un override di medium corregge la risoluzione di un item Stremio sbagliato (es.
 *   tv:12477 -> movie:12477) senza perdere il fatto originale arrivato da Stremio.
 * - La regola è per profilo (`owner` + `context`), come la cronologia e la cura.
 */
const profileSeedRuleSchema = new mongoose.Schema({
    owner: { type: String, required: true, index: true },
    context: { type: String, required: true, index: true },
    kind: { type: String, enum: ['ignora', 'override'], required: true },
    // Chiave canonica interessata (`movie:<id>` / `tv:<id>`). Per `override` è la chiave `da`.
    chiave: { type: String, required: true },
    // Solo per `override`: chiave canonica di destinazione (`movie:<id>` / `tv:<id>`).
    a: { type: String, default: null },
    motivo: { type: String, default: null },
    il: { type: Date, default: Date.now }
}, { timestamps: true });

profileSeedRuleSchema.index({ owner: 1, context: 1, kind: 1, chiave: 1 }, { unique: true });

const CanonicalProfileSeedRule = mongoose.models.ProfileSeedRule
    || mongoose.model('ProfileSeedRule', profileSeedRuleSchema);

CanonicalProfileSeedRule.getModel = () => CanonicalProfileSeedRule;
module.exports = CanonicalProfileSeedRule;
