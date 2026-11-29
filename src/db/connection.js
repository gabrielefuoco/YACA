const mongoose = require('mongoose');

/**
 * Connessione a MongoDB: si riprova, non si muore.
 *
 * **Perché (29/11/2026).** `connectDB` faceva `process.exit(1)` se Atlas non rispondeva. Il DNS
 * SRV di Atlas ogni tanto risponde `ESERVFAIL` (successo davvero: dieci riavvii in un'ora), e ogni
 * volta l'app **usciva** e Docker la riavviava: per un minuto il sito non aveva profilo né
 * cataloghi — l'utente vedeva la dashboard vuota e lenta. Un catalogo Stremio però non ha bisogno
 * di Mongo (legge l'indice locale): l'app deve restare in piedi e servire quello che può.
 *
 * Ora si riprova con attesa crescente (5s, 10s, 20s, … fino a 60s). Il primo tentativo non è
 * bloccante: `index.js` chiama `connectDB()` senza `await`, quindi il server ascolta comunque.
 *
 * `serverSelectionTimeoutMS` 4s e `bufferTimeoutMS` 3s: quando Mongo non c'è, una rotta che lo
 * usa risponde **in fretta** con un errore, invece di restare appesa dieci secondi (era l'altra
 * metà della lentezza percepita).
 */
const ATTESA_MIN_MS = 5000;
const ATTESA_MAX_MS = 60000;

let attesaMs = ATTESA_MIN_MS;
let statoPrecedente = null;
let riprovaProgrammata = false;

function programmaRiprova() {
    if (riprovaProgrammata) return;
    riprovaProgrammata = true;
    const attesa = attesaMs;
    attesaMs = Math.min(attesaMs * 2, ATTESA_MAX_MS);
    setTimeout(() => {
        riprovaProgrammata = false;
        connectDB();
    }, attesa).unref?.();
}

const connectDB = async () => {
    try {
        const conn = await mongoose.connect(process.env.MONGODB_URI, {
            serverSelectionTimeoutMS: 4000
        });
        if (statoPrecedente !== 'connesso') {
            console.log(`MongoDB Connected: ${conn.connection.host}`);
            statoPrecedente = 'connesso';
        }
        attesaMs = ATTESA_MIN_MS;
        const { ensureLibraryIndexesSafe } = require('../library');
        ensureLibraryIndexesSafe().catch(() => {});
        return conn;
    } catch (error) {
        // Un log per transizione, non uno ogni cinque secondi.
        if (statoPrecedente !== 'irraggiungibile') {
            console.error(`[Mongo] non raggiungibile (${error.message}). Riprovo in background; l'app continua a servire i cataloghi dall'indice locale.`);
            statoPrecedente = 'irraggiungibile';
        }
        programmaRiprova();
        return null;
    }
};

// Le operazioni in attesa non devono restare appese dieci secondi quando il DB non c'è.
mongoose.set('bufferTimeoutMS', 3000);

module.exports = connectDB;
