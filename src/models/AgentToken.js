const mongoose = require('mongoose');

/**
 * AgentToken — il token proprietario che un'app esterna usa al posto della sessione a cookie.
 *
 * **Perché esiste (ticket 07).** La chiave Stremio dell'account è il passe-partout di Stremio:
 * YACA la usa per scrivere (sync, libreria, addon collection) e non si revoca per singola app.
 * L'app esterna fa il login Stremio per conto suo, manda la chiave **una volta sola** a
 * `POST /api/agent/v1/auth`, e da lì in poi usa un token emesso da YACA, revocabile.
 *
 * **Cosa non entra mai nel db.** Il token in chiaro: si conserva solo `sha256(token)`.
 * La ricerca all'ingresso è quindi un lookup esatto sull'hash, e un dump del db non contiene
 * credenziali usabili.
 */
const agentTokenSchema = new mongoose.Schema({
    // sha256 esadecimale del token in chiaro: indice unico perché è la chiave di ricerca.
    tokenHash: { type: String, required: true, unique: true, index: true },
    // L'account YACA proprietario del token: è l'unica identità che il Bearer può produrre.
    userId: { type: String, required: true, index: true },
    // Etichetta libera scelta dall'app (es. «agente casa»), solo per riconoscere il token.
    label: { type: String, default: null },
    createdAt: { type: Date, default: Date.now },
    // Aggiornato a bassa frequenza (60 s) da `richiedeSessione` quando il token viene usato.
    lastUsedAt: { type: Date, default: null },
    // Revoca soft: il documento resta per audit, ma il middleware lo rifiuta.
    revokedAt: { type: Date, default: null }
}, {
    collection: 'agenttokens',
    versionKey: false
});

module.exports = mongoose.models.AgentToken || mongoose.model('AgentToken', agentTokenSchema);
