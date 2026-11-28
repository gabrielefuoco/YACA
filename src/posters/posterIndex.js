/**
 * src/posters/posterIndex.js
 *
 * L'elenco in RAM dei poster composti che esistono davvero nella cache.
 *
 * **Perché esiste.** `esistePosterInCache` in `StremioFormatter` decide, per ogni titolo, se
 * sostituire l'URL TMDB con il poster composto locale (`/erdb-poster/<file>`). Lo faceva con una
 * `fs.statSync` per titolo: venti syscall bloccanti a pagina, misurate 49 sull'intera pagina. Ma
 * l'insieme dei file cambia solo quando il drenatore ne scrive uno o il GC ne cancella uno, non
 * fra una richiesta e l'altra.
 *
 * **Il patto.** Chi scrive un file chiama `aggiungi`, chi lo cancella chiama `rimuovi`; al primo
 * uso (o al boot) una `readdir` riempie l'insieme. Finché l'insieme non è carico, `esiste` ricade
 * sulla `statSync` di prima: il comportamento non cambia nemmeno per un istante.
 *
 * **Un membro sbagliato non fa danni visibili**: se un file sparisce senza che l'insieme lo sappia,
 * `esiste` risponde true, il formatter mette l'URL composto, e la rotta `/erdb-poster/<file>`
 * risponde 404 — cioè esattamente quello che succede oggi con un file mancante.
 */

const fs = require('fs');
const path = require('path');

let nomi = null;              // Set<string> quando caricato, null prima
let caricamento = null;       // Promise in corso, per non fare due readdir
let cartellaDelSet = null;    // a quale cartella appartiene `nomi`

/**
 * La cartella si rilegge a ogni domanda, non si memorizza: i test la cambiano (`ERDB_CACHE_DIR`)
 * e un processo che la fissasse al primo uso continuerebbe a guardare quella di prima — con
 * l'elenco sbagliato, che e' peggio di nessun elenco.
 */
function getCacheDir() {
    const { getCacheDir: leggi } = require('../api/staticPosters');
    return typeof leggi === 'function' ? leggi() : (process.env.ERDB_CACHE_DIR || '/data/erdb-cache');
}

/** Carica l'insieme se non è ancora stato caricato. Non solleva mai: cartella assente = insieme vuoto. */
async function caricaSeNecessario() {
    const cartella = getCacheDir();
    if (nomi && cartellaDelSet === cartella) return nomi;
    if (caricamento && cartellaDelSet === cartella) return caricamento;
    if (cartellaDelSet !== cartella) nomi = null;
    cartellaDelSet = cartella;
    caricamento = (async () => {
        const insieme = new Set();
        try {
            const voci = await fs.promises.readdir(cartella);
            for (const voce of voci) {
                if (voce && !voce.startsWith('.')) insieme.add(voce);
            }
        } catch (_err) {
            // Cartella non montata o illeggibile: insieme vuoto, si ricade sulla statSync.
        }
        nomi = insieme;
        caricamento = null;
        return nomi;
    })();
    return caricamento;
}

/** L'insieme è pronto? (i test e il boot lo chiedono; chi serve no) */
function caricato() {
    return nomi !== null;
}

/** Esiste questo file nella cache? Se l'insieme non è carico, si comporta come prima. */
function esiste(nome) {
    const cartella = getCacheDir();
    if (nomi && cartellaDelSet === cartella) return nomi.has(nome);
    try {
        const stat = fs.statSync(path.join(cartella, nome));
        return stat.isFile() && stat.size > 0;
    } catch (_err) {
        return false;
    }
}

/** Il drenatore ha scritto un poster composto. */
function aggiungi(nome) {
    if (nomi && nome) nomi.add(nome);
}

/** Il GC ha cancellato un poster. */
function rimuovi(nome) {
    if (nomi && nome) nomi.delete(nome);
}

/** Ricostruisce l'insieme (test, o dopo una pulizia massiva). */
async function ricarica() {
    nomi = null;
    return caricaSeNecessario();
}

/** Per i test: torna allo stato "non caricato" e dimentica la cartella. */
function azzera() {
    nomi = null;
    caricamento = null;
    cartellaDelSet = null;
}

module.exports = { caricaSeNecessario, caricato, esiste, aggiungi, rimuovi, ricarica, azzera };
