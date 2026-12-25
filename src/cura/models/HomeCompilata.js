/**
 * src/cura/models/HomeCompilata.js
 *
 * LA HOME CORRENTE di un profilo: le righe CON I TITOLI DENTRO, cioè quello che Stremio
 * serve. Un solo documento per `(owner, profilo)` — l'indice unico è l'invariante scritta
 * nel database — sovrascritto a ogni `POST /compile` (handoff v7: le istantanee di profilo
 * con storico e rollback non esistono più; YACA è l'unica fonte di verità).
 *
 * Perché `ultimoTentativo` accanto alla home: se una compilazione fallisce, la home buona
 * precedente NON si butta (Stremio continua a servire quella) ma `/state` deve poter dire
 * che l'ultimo tentativo è andato male. `compilataIl` è la data della home corrente
 * (`null` = nessuna home: mai compilata, o svuotata da un cambio di tipo/rivalsa).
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
    // Metriche di sovrapposizione/punteggi calcolate in compilazione.
    metriche: { type: mongoose.Schema.Types.Mixed, default: null }
}, { _id: false });

const homeCompilataSchema = new mongoose.Schema({
    owner: { type: String, required: true, index: true },
    profilo: { type: String, required: true, index: true },
    // Data della home corrente. `null` = nessuna home compilata (o svuotata).
    compilataIl: { type: Date, default: null },
    durataMs: { type: Number, default: 0 },
    versioni: {
        artefatto: { type: String, default: null },
        ricetta: { type: String, default: null }
    },
    righe: { type: [rigaSchema], default: [] },
    duplicatiRimossi: { type: Number, default: 0 },
    migrazioniRighe: { type: mongoose.Schema.Types.Mixed, default: null },
    // Ultimo tentativo di compilazione (anche fallito): `esito: 'errore'` non azzera la home.
    ultimoTentativo: {
        il: { type: Date, default: null },
        durataMs: { type: Number, default: 0 },
        esito: { type: String, enum: ['ok', 'errore'], default: 'ok' },
        errore: { type: mongoose.Schema.Types.Mixed, default: null }
    }
}, {
    collection: 'homecompilate',
    versionKey: false
});

// Una sola home per profilo: l'indice unico è l'invariante scritta nel database.
homeCompilataSchema.index({ owner: 1, profilo: 1 }, { unique: true });

module.exports = mongoose.models.HomeCompilata || mongoose.model('HomeCompilata', homeCompilataSchema);
