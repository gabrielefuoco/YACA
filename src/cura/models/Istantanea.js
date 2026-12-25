/**
 * src/cura/models/Istantanea.js
 *
 * Una compilazione della cura: le righe CON I TITOLI DENTRO, cioè la home.
 *
 * Perché `viva` con un indice parziale unico: una sola istantanea viva per profilo è
 * un'invariante del prodotto, non una convenzione del codice. L'indice parziale
 * (`viva: true`) fa fallire al database la seconda viva invece di lasciarla passare
 * silenziosamente. Le compilazioni fallite restano come documento con `esito: 'errore'`
 * (senza titoli): sono la memoria dell'ultimo tentativo, non la home.
 *
 * Le righe tengono i semi (`semi`: tmdbId) e le chiavi di canone (`semiChiavi`, uso interno):
 * le macro della cura (`sposta`, `unisci`, `separa`) devono poter risolvere i semi della
 * riga senza richiamare il motore.
 */
const mongoose = require('mongoose');

const rigaSchema = new mongoose.Schema({
    rowId: { type: String, required: true },
    catalog_id: { type: String, default: null },
    nome: { type: String, default: '' },
    ordine: { type: Number, default: 0 },
    origine: { type: String, enum: ['motore', 'agente'], default: 'motore' },
    stato: { type: String, enum: ['accesa', 'spenta'], default: 'accesa' },
    nascosta: { type: Boolean, default: false },
    medium: { type: String, default: 'movie' },
    semi: { type: [Number], default: [] },
    // Chiavi di canone (`movie:603`, `tv:1399`) allineate a `semi`: servizio interno delle macro.
    semiChiavi: { type: [String], default: [] },
    titoli: { type: [mongoose.Schema.Types.Mixed], default: [] },
    // Metriche di sovrapposizione/punteggi calcolate in compilazione (ticket 03).
    metriche: { type: mongoose.Schema.Types.Mixed, default: null }
}, { _id: false });

const istantaneaSchema = new mongoose.Schema({
    owner: { type: String, required: true, index: true },
    profilo: { type: String, required: true, index: true },
    // Id opaco dell'istantanea (`ist_...`), quello che il manifest e la cura citano.
    id: { type: String, required: true, unique: true },
    creataIl: { type: Date, default: Date.now },
    durataMs: { type: Number, default: 0 },
    esito: { type: String, enum: ['ok', 'errore'], default: 'ok' },
    errore: { type: mongoose.Schema.Types.Mixed, default: null },
    versioni: {
        artefatto: { type: String, default: null },
        ricetta: { type: String, default: null }
    },
    righe: { type: [rigaSchema], default: [] },
    duplicatiRimossi: { type: Number, default: 0 },
    migrazioniRighe: { type: mongoose.Schema.Types.Mixed, default: null },
    viva: { type: Boolean, default: false }
}, {
    collection: 'istantanee',
    versionKey: false
});

// Una sola viva per profilo: l'indice parziale è l'invariante scritta nel database.
istantaneaSchema.index(
    { owner: 1, profilo: 1 },
    { unique: true, partialFilterExpression: { viva: true } }
);
istantaneaSchema.index({ owner: 1, profilo: 1, creataIl: -1 });

module.exports = mongoose.models.Istantanea || mongoose.model('Istantanea', istantaneaSchema);
