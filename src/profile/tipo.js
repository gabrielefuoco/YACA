/**
 * src/profile/tipo.js
 *
 * Il tipo del profilo e le leve che ne discendono (ticket 01 §2, ticket 03).
 *
 * `tipo: 'generale' | 'anime' | 'bambini'` è un DATO del profilo, non un interruttore
 * d'ambiente: il flag che accendeva le cinque modalità (`film`/`serie` comprese) e il
 * suo cablaggio non esistono più (ticket 02). `derivaLeve(tipo)` è l'unica funzione che traduce il tipo nelle leve
 * tecniche: i booleani (`kids`, politica anime, medium) sono USCITE, non ingressi, e
 * nessun consumatore li scrive a mano.
 *
 * Decisione scritta (ticket 03, dove il ticket taceva): il tipo `generale` include gli
 * anime (`anime: 'neutral'`, come la vecchia modalità `generale` = tutto). Servono
 * entrambi i medium insieme, come faceva YACA prima delle modalità; chi vuole solo
 * anime sceglie il tipo `anime`.
 *
 * `anime` restringe l'USCITA, non l'ingresso: i semi restano tutta la storia (decisione
 * del ticket 11 di `profili-e-identita`). `bambini` invece isola anche i SEMI
 * (`isolaSemi: true`): non è gusto, è sicurezza — la storia horror del genitore non
 * deve nemmeno entrare nel calcolo.
 */

const TIPI = Object.freeze(['generale', 'anime', 'bambini']);
const TIPI_SET = new Set(TIPI);

/** Il tipo di partenza di ogni account nuovo (ticket 01 §3: un profilo «Generale»). */
const TIPO_DEFAULT = 'generale';

/** Nome di partenza del profilo: l'unica cosa personalizzabile è il nome (ed emoji). */
const NOMI_TIPI = Object.freeze({
    generale: 'Generale',
    anime: 'Anime',
    bambini: 'Bambini'
});

/**
 * Tabella delle leve, congelata: chi legge non può mutarla, e `derivaLeve` restituisce
 * sempre una copia.
 *
 * - `medium` è sempre `null`: il tipo non è un medium (film e serie convivono in tutti e tre).
 * - `isolaSemi` distingue il tipo che filtra l'INGRESSO (`bambini`) da quelli che
 *   filtrano solo l'uscita.
 */
const LEVE_PER_TIPO = Object.freeze({
    generale: Object.freeze({ medium: null, anime: 'neutral', kids: false, isolaSemi: false }),
    anime: Object.freeze({ medium: null, anime: 'only', kids: false, isolaSemi: false }),
    bambini: Object.freeze({ medium: null, anime: 'neutral', kids: true, isolaSemi: true })
});

function normalizzaTipo(tipo) {
    return typeof tipo === 'string' ? tipo.trim().toLowerCase() : tipo;
}

function isTipoValido(tipo) {
    const normalizzato = normalizzaTipo(tipo);
    return typeof normalizzato === 'string' && TIPI_SET.has(normalizzato);
}

/**
 * Traduce il tipo nelle sue leve tecniche. Restituisce una copia.
 *
 * @param {'generale'|'anime'|'bambini'} tipo
 * @returns {{medium: null, anime: 'neutral'|'only'|'exclude', kids: boolean, isolaSemi: boolean}}
 * @throws {TypeError} se il tipo non è uno dei tre
 */
function derivaLeve(tipo) {
    const normalizzato = normalizzaTipo(tipo);
    const leve = LEVE_PER_TIPO[normalizzato];
    if (!leve) {
        throw new TypeError(`Tipo di profilo non valido: ${tipo}. Valori ammessi: ${TIPI.join(', ')}.`);
    }
    return { ...leve };
}

/**
 * Il tipo di un profilo, con l'unico ripiego ammesso: un profilo senza `tipo` (o con un
 * valore non valido) è `generale`. Chi legge non deve inventarsi un default diverso.
 *
 * @param {object|null} profilo
 * @returns {'generale'|'anime'|'bambini'}
 */
function tipoDiProfilo(profilo) {
    const tipo = normalizzaTipo(profilo?.tipo);
    return isTipoValido(tipo) ? tipo : TIPO_DEFAULT;
}

/**
 * Le leve di un profilo, derivate dal suo tipo.
 *
 * @param {object|null} profilo
 * @returns {{medium: null, anime: string, kids: boolean, isolaSemi: boolean}}
 */
function leveDiProfilo(profilo) {
    return derivaLeve(tipoDiProfilo(profilo));
}

/**
 * Proietta le leve nella forma che i consumatori storici leggono
 * (`typeSelectors.film/serie/anime`). Le leve restano la verità: questo è solo un
 * adattatore, non una seconda tabella.
 *
 * @param {{medium: 'movie'|'series'|null, anime: string}} leve
 * @returns {{film: boolean, serie: boolean, anime: string}}
 */
function selettoriDaLeve(leve) {
    const medium = leve?.medium === 'movie' || leve?.medium === 'series' ? leve.medium : null;
    return {
        film: medium === null || medium === 'movie',
        serie: medium === null || medium === 'series',
        anime: leve?.anime || 'neutral'
    };
}

/**
 * Un catalogo è servibile con queste leve? La regola è la conformità anime già
 * esistente (`isCatalogConformant`); il medium, se un giorno le leve lo fissassero,
 * filtra come prima.
 *
 * @param {object|string|null} catalog
 * @param {{medium: 'movie'|'series'|null, anime: string, kids: boolean}|null} leve
 * @returns {boolean}
 */
function conformeAlTipo(catalog, leve) {
    if (!leve) return true;
    // require pigro: `catalogKind` tira il registro e la cache, e questo modulo deve
    // restare caricabile da solo (lo importa la porta del profilo).
    const { isCatalogConformant, getCatalogKind } = require('../catalog/catalogKind');
    if (!isCatalogConformant(catalog, { anime: leve.anime })) return false;
    if (!leve.medium) return true;

    const voluto = leve.medium === 'movie' ? 'film' : 'serie';
    try {
        const kind = getCatalogKind(catalog);
        return Array.isArray(kind?.mediaSet) && kind.mediaSet.includes(voluto);
    } catch (_err) {
        return false;
    }
}

module.exports = {
    TIPI,
    TIPO_DEFAULT,
    NOMI_TIPI,
    LEVE_PER_TIPO,
    normalizzaTipo,
    isTipoValido,
    derivaLeve,
    tipoDiProfilo,
    leveDiProfilo,
    selettoriDaLeve,
    conformeAlTipo
};
