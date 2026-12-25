const mongoose = require('mongoose');

/**
 * StremioSnapshot — fotografia locale dell'account Stremio prima di una scrittura (handoff v6).
 *
 * **Perché esiste.** Le API `api.strem.io` sono non ufficiali e non transazionali: una
 * `AddonCollectionSet` o una `DatastorePut` sbagliata riscrive l'account e non si annulla.
 * Prima di ogni scrittura si salva qui lo stato precedente, con data e causa, così il
 * ripristino è una lettura locale e non una speranza.
 *
 * **Cosa non esce mai.** `dati` contiene la collezione addon grezza (quindi `transportUrl`
 * con i token di Debrid/Trakt/config) o gli item `libraryItem` completi. Le risposte delle
 * API la rileggono solo per ripristinare: verso l'agente si espone il `riepilogo` sanificato
 * (`id`, `tipo`, `causa`, `creatoIl`, conteggi), mai `dati`.
 */
const stremioSnapshotSchema = new mongoose.Schema({
    // Id opaco (`snap_...`) citato dalle API e dai ripristini.
    id: { type: String, required: true, unique: true, index: true },
    owner: { type: String, required: true, index: true },
    // `addon` = collezione dell'account; `addon-profilo` = addon di un sotto-profilo
    // (Stremio Supporters); `libreria` = datastore `libraryItem`.
    tipo: { type: String, enum: ['addon', 'addon-profilo', 'libreria'], required: true },
    // Sotto-profilo Stremio (o profilo YACA) a cui lo snapshot si riferisce, se pertinente.
    scope: { type: String, default: null },
    causa: { type: String, default: null },
    creatoIl: { type: Date, default: Date.now },
    riepilogo: { type: mongoose.Schema.Types.Mixed, default: null },
    // Stato grezzo ripristinabile. MAI esposto dalle API.
    dati: { type: mongoose.Schema.Types.Mixed, default: null }
}, {
    collection: 'stremiosnapshots',
    versionKey: false
});

stremioSnapshotSchema.index({ owner: 1, tipo: 1, creatoIl: -1 });

module.exports = mongoose.models.StremioSnapshot || mongoose.model('StremioSnapshot', stremioSnapshotSchema);
