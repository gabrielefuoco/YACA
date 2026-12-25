/**
 * src/cura/limiti.js
 *
 * I TETTI DELLA CURA, IN UN POSTO SOLO (ticket 15).
 *
 * Perché un file e non costanti sparse nelle rotte: un tetto duplicato diverge sempre, e
 * l'agente che scrive la cura deve poter prevedere il rifiuto senza indovinare quale copia
 * della regola lo ha respinto. Ogni numero qui è dichiarato accanto al suo nome, e chi
 * valida (in `operazioni.js` e `cura.js`) legge da qui.
 *
 * Le misure vengono da quelle di oggi: il pool di un profilo sta in 18-24 righe, i nomi del
 * motore stanno in 32 caratteri (`services/graph/parametri.py`, `NAMING_MAX_CHARS`). I due
 * numeri nuovi (semi per riga, operazioni per richiesta) sono scelti ragionevolmente:
 * 20 semi sono già una riga-tema larga; 30 modifiche in una richiesta sono un riordino
 * ampio, non una riscrittura.
 */
const LIMITI = Object.freeze({
    // Il tetto del pool di oggi: oltre, la home smette di essere una home.
    RIGHE_PER_PROFILO: 24,
    // La regola scritta in `parametri.py` per i nomi del motore.
    NOME_RIGA_MAX: 32,
    // Una riga con più di 20 semi non è più un tema: è la storia intera.
    SEMI_PER_RIGA_MAX: 20,
    // Tetto alzato da 30 a 60 (handoff v4 §6): con 15-20 righe curate il vecchio margine
    // era quasi nullo anche senza riscritture complete.
    OPERAZIONI_PER_RICHIESTA_MAX: 60,
    // Il tetto di tempo della compilazione sincrona (ticket 14): oltre, il motore è giù.
    TEMPO_MASSIMO_COMPILAZIONE_MS: 20000,
    // Le compilazioni conservate per tornare indietro (più quella viva).
    ISTANTANEE_CONSERVATE: 10
});

module.exports = { LIMITI };
