/**
 * src/cura/index.js
 *
 * LA PORTA DEL MODULO CURA (ticket 13–15, 21).
 *
 * Perché una porta sola: le rotte `/api/agent/v1` e i test parlano solo con queste
 * funzioni, mai con i modelli Mongo (`models/Cura`, `models/Istantanea`). Dentro il modulo
 * stanno anche i limiti dichiarati (un posto solo, `limiti.js`), la risoluzione delle
 * operazioni in gruppi dichiarati e la compilazione sincrona.
 */
const { LIMITI } = require('./limiti');
const { OPERAZIONI_AMMESSE } = require('./operazioni');
const { ErroreCura } = require('./errori');
const { leggiCura, scriviCura } = require('./cura');
const { compila, elencaIstantanee, tornaAIstantanea } = require('./compila');
const { leggiStato, leggiSemi, leggiRighe } = require('./letture');

module.exports = {
    LIMITI,
    OPERAZIONI_AMMESSE,
    ErroreCura,
    leggiCura,
    scriviCura,
    compila,
    elencaIstantanee,
    tornaAIstantanea,
    leggiStato,
    leggiSemi,
    leggiRighe
};
