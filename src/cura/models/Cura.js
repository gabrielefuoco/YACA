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
    // La versione cresce di uno a ogni scrittura utente (PUT/PATCH) riuscita: è il testimone
    // del conflitto. La migrazione automatica degli id motore non la incrementa.
    versione: { type: Number, default: 0 },
    // Contatore separato per le riconciliazioni automatiche degli id motore in compilazione.
    revisioneMigrazione: { type: Number, default: 0 },
    // Dettaglio dell'ultima migrazione automatica: { il, da, a }.
    migrazione: { type: mongoose.Schema.Types.Mixed, default: null },
    // Autore e data dell'ultima scrittura utente (PUT/PATCH): { origine, il }.
    ultimaScrittura: { type: mongoose.Schema.Types.Mixed, default: null },
    // Storico breve (ultime 50 voci, dentro il documento per atomicità e zero collezioni in più):
    // [{ versione, revisioneMigrazione?, origine, il, soloId, operazioniCambiate }].
    storico: { type: [mongoose.Schema.Types.Mixed], default: [] },
    // La lista chiusa di operazioni (ticket 12), già validata e normalizzata.
    operazioni: { type: [mongoose.Schema.Types.Mixed], default: [] },
    // Righe del motore nascoste dall'utente (handoff v5, `riga.nascondi`): persistite per
    // sopravvivere a ricompilazioni, riavvii e PATCH; reversibili con `nascosto: false` o `cura.svuota`.
    nascoste: { type: [String], default: [] },
    aggiornataIl: { type: Date, default: null }
}, {
    collection: 'cure',
    versionKey: false
});

curaSchema.index({ owner: 1, profilo: 1 }, { unique: true });

module.exports = mongoose.models.Cura || mongoose.model('Cura', curaSchema);
