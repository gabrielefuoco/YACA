/**
 * src/cura/models/Cura.js
 *
 * La cura di un profilo: le istruzioni dell'agente, una per `(owner, profilo)`.
 *
 * Perché una collezione sua e non un campo del profilo: la cura è un documento a sé, con
 * una versione che cresce a ogni scrittura (il conflitto di versione si decide qui), e
 * scriverla non deve toccare né il profilo né la home. Il vincolo unico `(owner, profilo)`
 * è la garanzia che non esistano due cure per lo stesso profilo.
 */
const mongoose = require('mongoose');

const curaSchema = new mongoose.Schema({
    owner: { type: String, required: true, index: true },
    // L'id opaco del profilo (scatola chiusa per l'API).
    profilo: { type: String, required: true, index: true },
    // La versione cresce di uno a ogni PUT riuscito: è il testimone del conflitto.
    versione: { type: Number, default: 0 },
    // La lista chiusa di operazioni (ticket 12), già validata e normalizzata.
    operazioni: { type: [mongoose.Schema.Types.Mixed], default: [] },
    aggiornataIl: { type: Date, default: null }
}, {
    collection: 'cure',
    versionKey: false
});

curaSchema.index({ owner: 1, profilo: 1 }, { unique: true });

module.exports = mongoose.models.Cura || mongoose.model('Cura', curaSchema);
