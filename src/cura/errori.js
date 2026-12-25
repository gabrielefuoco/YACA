/**
 * src/cura/errori.js
 *
 * Gli errori di dominio del modulo cura. Il contratto HTTP del repo è
 * `{ error: { code, message } }`: qui vive l'unica traduzione fra il modulo e quei codici,
 * così nessuna rotta inventa uno stato o un codice nuovo.
 */
const STATI = Object.freeze({
    non_autenticato: 401,
    non_trovato: 404,
    richiesta_non_valida: 400,
    conflitto_versione: 409,
    compilazione_in_corso: 409,
    motore_giu: 503,
    non_disponibile: 500
});

class ErroreCura extends Error {
    constructor(code, message, details = null) {
        super(message);
        this.name = 'ErroreCura';
        this.code = code;
        this.status = STATI[code] || 500;
        if (details && typeof details === 'object') {
            this.details = details;
        }
    }
}

const nonTrovato = (message = 'Risorsa non trovata.') => new ErroreCura('non_trovato', message);
const richiestaNonValida = (message) => new ErroreCura('richiesta_non_valida', message);
const conflittoVersione = (message = 'La cura è stata modificata nel frattempo.', details = null) => new ErroreCura('conflitto_versione', message, details);
const compilazioneInCorso = (message = 'Una compilazione è già in corso per questo profilo.') => new ErroreCura('compilazione_in_corso', message);
const motoreGiu = (message = 'Il motore non è raggiungibile.') => new ErroreCura('motore_giu', message);
const nonDisponibile = (message = 'Servizio non disponibile.') => new ErroreCura('non_disponibile', message);

module.exports = {
    STATI,
    ErroreCura,
    nonTrovato,
    richiestaNonValida,
    conflittoVersione,
    compilazioneInCorso,
    motoreGiu,
    nonDisponibile
};
