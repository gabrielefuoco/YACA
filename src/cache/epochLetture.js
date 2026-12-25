/**
 * src/cache/epochLetture.js
 *
 * Epoch delle letture dell'agente (handoff v8 §10): le risposte `/state` e `/seeds` sono
 * memoizzate per pochi secondi; ogni scrittura che può cambiarle (cura, compilazione,
 * segnali, override/rimozioni di libreria, cataloghi, profili) chiama `bumpEpochLetture()`
 * e la chiave della cache cambia all'istante — nessuna attesa del TTL.
 *
 * Modulo senza dipendenze: lo possono chiamare cura, libreria e API senza incroci di porte.
 */
let epoch = 0;

function leggiEpochLetture() {
    return epoch;
}

function bumpEpochLetture() {
    epoch += 1;
    return epoch;
}

/** Solo per i test. */
function azzeraEpochLetture() {
    epoch = 0;
}

module.exports = { leggiEpochLetture, bumpEpochLetture, azzeraEpochLetture };
