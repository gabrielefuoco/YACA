/**
 * src/ricerca/semiTitoli.js
 *
 * IL SEME DI `simili`: dal titolo scritto all'id, in RAM.
 *
 * Perché non la ricerca testuale dell'indice: l'FTS risponde «quali righe contengono queste parole
 * come prefissi», non «quale titolo intendeva». Misurato su 32 casi reali (vedi
 * `.scratch/ricerca-senza-llm/probe-semi.js`), il percorso FTS + regola del prefisso esatto ne
 * azzeccava 15 su 32: cadeva su ogni modo normale di scrivere un titolo — l'articolo omesso
 * («padrino»), il titolo italiano quando si scrive quello originale («dark knight»), le parole
 * attaccate («spiderman»), gli accenti («amelie»), e i nomi corti («inter» → *Inter. Due Stelle sul
 * Cuore* invece di *Interstellar*).
 *
 * Qui i titoli si caricano una volta (118k righe, ~250 ms) e restano in RAM normalizzati:
 * minuscole, senza accenti, punteggiatura ridotta a spazio. Nella stessa passata si costruiscono
 * due mappe (parola → titoli, e primi sei caratteri attaccati → titoli), così una ricerca guarda
 * qualche decina di candidati invece di scorrere tutti i titoli: erano ~9 ms a risoluzione, e
 * ~0,2 ms. La risoluzione è una regola sola, spiegabile a voce:
 *
 *   vince il titolo **più visto** fra quelli che contengono quello che hai scritto alla parola
 *   intera; se uno si chiama **esattamente** così, vince lui — a meno che sia un titolo che
 *   nessuno ha visto (meno del 5% del più visto che lo contiene).
 *
 * Così «cavaliere oscuro» trova *Il cavaliere oscuro* e non il seguito, «godfather» trova *The
 * Godfather* e non l'omonimo sconosciuto, «batman» trova *Batman* e non *Batman Begins*.
 *
 * Il refuso si accetta, ma solo come **ultima spiaggia** e con una misura: fino a un carattere
 * sotto le sette lettere, due da sette in su (parole corte con due errori sono un'altra parola).
 * Si applica quando nient'altro ha risposto, e solo se esiste una parola dell'indice che ci
 * somiglia davvero: `batmn` → *Batman*, `interstelar` → *Interstellar*.
 */
const { normalizza, distanza } = require('../infra/testo');

/** Sotto i tre caratteri ogni titolo che contiene quelle lettere va bene: non è una risposta. */
const MIN_LUNGHEZZA = 3;

/** Il passaggio «titolo scritto attaccato» alloca una stringa per riga: si fa solo se serve. */
const MIN_UNITE = 6;

/**
 * Le parole dei titoli si indicizzano intere, e in più si tengono le chiavi ordinate: chi cerca
 * un **prefisso** (`inter` → *Interstellar*) prende l'intervallo di chiavi che comincia così, e
 * non l'intero indice. Le parole di due lettere non entrano: sarebbero quasi ovunque.
 */

/** Intersezione di due liste di indici ordinati (le costruiamo in ordine crescente). */
function interseca(a, b) {
    const uscita = [];
    let i = 0;
    let j = 0;
    while (i < a.length && j < b.length) {
        const x = a[i];
        const y = b[j];
        if (x === y) {
            uscita.push(x);
            i += 1;
            j += 1;
        } else if (x < y) {
            i += 1;
        } else {
            j += 1;
        }
    }
    return uscita;
}

/** Unione di due liste di indici ordinati, senza doppioni. */
function unisci(a, b) {
    const uscita = [];
    let i = 0;
    let j = 0;
    while (i < a.length && j < b.length) {
        const x = a[i];
        const y = b[j];
        if (x === y) {
            uscita.push(x);
            i += 1;
            j += 1;
        } else if (x < y) {
            uscita.push(x);
            i += 1;
        } else {
            uscita.push(y);
            j += 1;
        }
    }
    while (i < a.length) uscita.push(a[i++]);
    while (j < b.length) uscita.push(b[j++]);
    return uscita;
}

/**
 * Quanto deve contare un titolo esatto per vincere sul più visto che lo contiene. Sotto questa
 * quota è un titolo che nessuno ha visto (l'omonimo *Godfather* del 1997 contro *The Godfather*):
 * chi scrive una parola sola non intende quello.
 */
const QUOTA_ESATTO = 0.05;

/** Sotto le cinque lettere ogni parola somiglia a troppe altre: il refuso non si tenta. */
const MIN_REFUSO = 5;

/** Un carattere di errore fino a sei lettere, due da sette in su. */
const refusiAmmessi = (parola) => (parola.length >= 7 ? 2 : 1);

/**
 * Le due liste di un titolo: le parole in `tokenIndice`, e in `compatti` i primi `MIN_UNITE`
 * caratteri del titolo senza spazi (`spiderman` → *Spider-Man*). Si usa sia quando l'indice si
 * costruisce sia quando un indice nato prima (un test, una cache vecchia) arriva senza mappe: una
 * passata sola, la prima volta che serve.
 */
function indicizzaTitolo(tokenIndice, compatti, i, norm) {
    for (const parola of norm.split(' ')) {
        if (parola.length < 2) continue;
        const lista = tokenIndice.get(parola);
        // Un titolo che ripete la parola («Batman Batman») entra una volta sola, e le liste restano
        // in ordine crescente: l'intersezione è una fusione lineare.
        if (!lista) tokenIndice.set(parola, [i]);
        else if (lista[lista.length - 1] !== i) lista.push(i);
    }

    const compatto = norm.replace(/ /g, '').slice(0, MIN_UNITE);
    const listaCompatti = compatti.get(compatto);
    if (!listaCompatti) compatti.set(compatto, [i]);
    else listaCompatti.push(i);
}

/** Le mappe dei titoli, costruite una volta sola se l'indice non le ha (indici fatti a mano). */
function indiciTitoli(indice) {
    if (!indice.tokenIndice || !indice.compatti) {
        const tokenIndice = new Map();
        const compatti = new Map();
        for (let i = 0; i < indice.norme.length; i++) indicizzaTitolo(tokenIndice, compatti, i, indice.norme[i]);
        indice.tokenIndice = tokenIndice;
        indice.compatti = compatti;
        indice.chiaviToken = null;
    }
    return indice;
}

/** Le chiavi delle parole in ordine: servono a prendere l'intervallo dei prefissi. */
function chiaviParole(indice) {
    if (!indice.chiaviToken) indice.chiaviToken = Array.from(indice.tokenIndice.keys()).sort();
    return indice.chiaviToken;
}

/** Il primo posto in `chiavi` che non e' minore di `cerca` (ricerca binaria). */
function primoNonMinore(chiavi, cerca) {
    let lo = 0;
    let hi = chiavi.length;
    while (lo < hi) {
        const medio = (lo + hi) >> 1;
        if (chiavi[medio] < cerca) lo = medio + 1;
        else hi = medio;
    }
    return lo;
}

/**
 * L'indice dei semi a partire dalle righe dell'indice: una voce per titolo, e una per il titolo
 * originale quando è diverso (`dark knight` deve trovare *Il cavaliere oscuro*).
 *
 * Nello stesso passaggio si costruiscono i due indici che evitano di scorrere tutti i titoli a
 * ogni ricerca:
 *   - `tokenIndice`: parola → indici dei titoli che la contengono (le parole di una lettera non
 *     entrano: sarebbero in quasi tutti i titoli), più le chiavi ordinate per i prefissi;
 *   - `compatti`: primi `MIN_UNITE` caratteri del titolo senza spazi → indici, per il passaggio
 *     «titolo scritto attaccato».
 *
 * @param {Array<{id: number|string, titolo: string, titoloOriginale?: string, voti?: number}>} righe
 * @returns {{ ids: number[], voti: number[], norme: string[], cercabili: string[],
 *            tokenIndice: Map<string, number[]>, compatti: Map<string, number[]>,
 *            scansioni: number }}
 */
function creaIndiceSemi(righe) {
    const ids = [];
    const voti = [];
    const norme = [];
    // Il titolo con uno spazio davanti: la ricerca del confine di parola e' un `indexOf` su questa
    // stringa, senza allocare niente per riga a ogni query (erano 200k stringhe per ricerca).
    const cercabili = [];
    const tokenIndice = new Map();
    const compatti = new Map();

    for (const riga of Array.isArray(righe) ? righe : []) {
        const id = Number(riga && riga.id);
        if (!Number.isFinite(id) || id <= 0) continue;
        const votiTitolo = Number(riga.voti) || 0;
        const nomi = new Set([normalizza(riga.titolo), normalizza(riga.titoloOriginale)]);
        nomi.delete('');
        for (const norm of nomi) {
            const i = norme.length;
            ids.push(id);
            voti.push(votiTitolo);
            norme.push(norm);
            cercabili.push(` ${norm}`);
            indicizzaTitolo(tokenIndice, compatti, i, norm);
        }
    }

    return { ids, voti, norme, cercabili, tokenIndice, compatti, scansioni: 0 };
}

/**
 * Gli indici dei titoli che possono contenere la query alla parola intera, o `null` se nessuna
 * parola è indicizzabile (query di una lettera per parola): allora a restringere non c'è niente.
 *
 * Per ogni parola: se la parola è **l'ultima** della query può essere un prefisso (`inter`,
 * `hunger game`), quindi si prendono tutte le chiavi che cominciano così; per le parole in mezzo
 * basta la parola esatta — uno spazio nella query deve cadere su uno spazio del titolo — con la
 * stessa indulgenza sul prefisso se l'esatta non c'è. Poi si intersecano le liste: chi non c'è in
 * una non può esserci nel risultato, e il controllo esatto sull'ancorata si fa su questi pochi.
 */
function candidatiPerParola(indice, testo) {
    const parole = testo.split(' ');
    let insieme = null;
    let utili = 0;
    for (let p = 0; p < parole.length; p++) {
        const parola = parole[p];
        // Le parole di una lettera non sono indicizzate: non restringono, le filtra l'ancorata.
        if (parola.length < 2) continue;
        utili += 1;
        const ultima = p === parole.length - 1;
        let lista = ultima ? null : indice.tokenIndice.get(parola);
        if (!lista) lista = listaPrefisso(indice, parola);
        if (!lista) return [];
        insieme = insieme === null ? lista : interseca(insieme, lista);
        if (insieme.length === 0) return [];
    }
    // Nessuna parola indicizzabile («t j»): l'indice non può restringere, decide l'ancorata.
    return utili === 0 ? null : (insieme || []);
}

/** Le voci di tutte le parole che cominciano per `prefisso` (unione delle loro liste). */
function listaPrefisso(indice, prefisso) {
    const chiavi = chiaviParole(indice);
    let insieme = null;
    for (let k = primoNonMinore(chiavi, prefisso); k < chiavi.length && chiavi[k].startsWith(prefisso); k++) {
        const lista = indice.tokenIndice.get(chiavi[k]);
        insieme = insieme === null ? lista : unisci(insieme, lista);
    }
    return insieme;
}

/**
 * Il vocabolario delle parole dei titoli (parola → quante volte compare), costruito alla prima
 * ricerca con un refuso: chi non sbaglia mai non paga niente.
 */
function vocabolario(indice) {
    if (!indice.parole) {
        const conteggio = new Map();
        for (const norm of indice.norme) {
            for (const parola of norm.split(' ')) {
                if (parola) conteggio.set(parola, (conteggio.get(parola) || 0) + 1);
            }
        }
        indice.parole = Array.from(conteggio.entries());
        indice.paroleConosciute = conteggio;
    }
    return indice.parole;
}

/**
 * La parola dell'indice che somiglia di più a quella scritta, o `null` se nessuna ci arriva.
 * A parità di distanza vince la più frequente: `batmn` → *batman*, non `batmen`.
 */
function correggiParola(indice, parola) {
    if (parola.length < MIN_REFUSO) return null;

    // Se la parola è già nell'indice non c'è niente da correggere: senza questo controllo,
    // «guere stellari» diventava «guerre *stellare*» (la parola buona veniva "corretta" verso un
    // vicino più frequente) e il titolo non si trovava più.
    const memo = indice.refusi || (indice.refusi = new Map());
    if (memo.has(parola)) return memo.get(parola);
    if (indice.paroleConosciute && indice.paroleConosciute.has(parola)) {
        memo.set(parola, null);
        return null;
    }

    const limite = refusiAmmessi(parola);

    let migliore = null;
    for (const [candidata, frequenza] of vocabolario(indice)) {
        if (Math.abs(candidata.length - parola.length) > limite) continue;
        const d = distanza(parola, candidata, limite);
        if (d > limite || d === 0) continue;
        if (!migliore || d < migliore.d || (d === migliore.d && frequenza > migliore.frequenza)) {
            migliore = { parola: candidata, d, frequenza };
        }
    }

    const esito = migliore ? migliore.parola : null;
    memo.set(parola, esito);
    return esito;
}

/** La query con le parole corrette; `null` se nessuna parola è stata corretta. */
function correggiQuery(indice, query) {
    const parole = query.split(' ');
    let corrette = 0;
    const uscita = parole.map(parola => {
        const corretta = correggiParola(indice, parola);
        if (!corretta) return parola;
        corrette += 1;
        return corretta;
    });
    return corrette > 0 ? uscita.join(' ') : null;
}

/**
 * Il titolo che l'utente intendeva, o `null`.
 *
 * Tre passaggi, dal più stretto al più indulgente:
 *   1. il match a **confine di parola** (` padrino` dentro ` il padrino`): un prefisso funziona e
 *      `man` non pesca `batman`; i candidati li dà `tokenIndice`, non lo scorrimento di 118k titoli;
 *   2. il titolo scritto attaccato (`spiderman` → *Spider-Man*), con i candidati di `compatti`:
 *      la chiave sono i primi `MIN_UNITE` caratteri senza spazi, quindi si trova il titolo scritto
 *      attaccato **dall'inizio** («spiderman», «ilpadrino»), non un pezzo attaccato che comincia a
 *      metà titolo («larivolta»);
 *   3. il **refuso** (`batmn` → *batman*), al massimo due caratteri e solo da sette lettere in su.
 *
 * `indice.scansioni` conta le voci esaminate dall'ultima ricerca: serve ai test per difendere il
 * fatto che il lavoro è limitato ai candidati (e non a tutto l'indice).
 *
 * @param {{ids: number[], voti: number[], norme: string[], cercabili?: string[],
 *          tokenIndice?: Map<string, number[]>, compatti?: Map<string, number[]>,
 *          scansioni?: number}} indice
 * @param {string} scritto
 * @returns {{id: number, titolo: string, voti: number}|null}
 */
function cercaSeme(indice, scritto) {
    const query = normalizza(scritto);
    if (!indice || indice.norme.length === 0 || query.length < MIN_LUNGHEZZA) return null;

    indice.scansioni = 0;
    const candidati = [];
    indiciTitoli(indice);
    const cercabili = indice.cercabili || (indice.cercabili = indice.norme.map(norm => ` ${norm}`));
    const cerca = (testo) => {
        const ancorata = ` ${testo}`;
        const vicini = candidatiPerParola(indice, testo);
        if (vicini === null) {
            // Query senza parole indicizzabili (`t j`): resta lo scorrimento di prima, ed è corta.
            for (let i = 0; i < indice.norme.length; i++) {
                indice.scansioni += 1;
                if (cercabili[i].indexOf(ancorata) !== -1) {
                    candidati.push({ i, esatto: indice.norme[i] === testo });
                }
            }
            return;
        }
        for (const i of vicini) {
            indice.scansioni += 1;
            if (cercabili[i].indexOf(ancorata) !== -1) {
                candidati.push({ i, esatto: indice.norme[i] === testo });
            }
        }
    };

    cerca(query);

    if (candidati.length === 0 && query.length >= MIN_UNITE) {
        const unite = query.replace(/ /g, '');
        const esamina = (i) => {
            indice.scansioni += 1;
            const unito = indice.norme[i].replace(/ /g, '');
            // «Attaccato uguale» è esatto: `spiderman` è *Spider-Man*, non *Spider-Man: No Way Home*.
            if (unito.includes(unite)) candidati.push({ i, esatto: unito === unite });
        };
        if (unite.length >= MIN_UNITE) {
            // Solo i candidati con lo stesso prefisso: la scansione lineare qui costava un giro su
            // tutto l'indice (240.000 voci nel test), e il guadagno e' proprio non farlo. Il prezzo
            // e' dichiarato: un pezzo attaccato che comincia a META' titolo («therig» → *Do the
            // Right Thing*) non si trova piu'. Misurato su 2.035 query generate: 2 casi, entrambi
            // di questa forma. Coprirli richiederebbe una chiave per ogni finestra di sei caratteri
            // (~1,2 milioni di voci) o la scansione lineare a ogni miss: nessuno dei due vale due
            // query sintetiche, e chi cerca «horror story» lo scrive con lo spazio (e li' risponde
            // il passaggio per token).
            for (const i of indice.compatti.get(unite.slice(0, MIN_UNITE)) || []) esamina(i);
        } else {
            // Query con spazi ma cortissima («a b c d»): sotto i sei caratteri senza spazi la
            // chiave non esiste, è un caso di coda e si scorre come prima.
            for (let i = 0; i < indice.norme.length; i++) esamina(i);
        }
    }

    if (candidati.length === 0) {
        // Il refuso resta lineare: e' l'ultima spiaggia, gira solo quando niente ha risposto, e
        // correggere una parola richiede comunque di guardare il vocabolario dei titoli.
        const corretta = correggiQuery(indice, query);
        if (corretta) cerca(corretta);
    }

    if (candidati.length === 0) return null;

    // Il più visto, poi il titolo esatto se non è trascurabile.
    let migliore = candidati[0];
    for (const candidato of candidati) {
        if (indice.voti[candidato.i] > indice.voti[migliore.i]) migliore = candidato;
    }
    const esatto = candidati.find(c => c.esatto);
    if (esatto && indice.voti[esatto.i] >= indice.voti[migliore.i] * QUOTA_ESATTO) migliore = esatto;

    const i = migliore.i;
    return { id: indice.ids[i], titolo: indice.norme[i], voti: indice.voti[i] };
}

// ============================================================================
// L'indice dei titoli vivo, caricato una volta per medium
// ============================================================================

let cache = { chiave: null, movie: null, series: null };

/**
 * Identità del database: quando il daemon scambia il file, la copia in RAM è vecchia e si ricarica.
 * Se la porta non la espone, si carica una volta e basta.
 */
function chiaveDatabase(indice) {
    try {
        const identita = typeof indice.identita === 'function' ? indice.identita() : null;
        return identita ? `${identita.mtimeMs}:${identita.size}` : 'statico';
    } catch (_err) {
        return 'statico';
    }
}

async function indiceDelMedium(medium) {
    const indice = require('../indice');
    const chiave = chiaveDatabase(indice);
    if (cache.chiave !== chiave) cache = { chiave, movie: null, series: null };
    if (cache[medium]) return cache[medium];

    const serie = medium === 'series';
    const tabella = serie ? 'tv' : 'movies';
    const righe = await indice.queryRaw(`
        SELECT id,
               ${serie ? 'name' : 'title'} AS titolo,
               ${serie ? 'original_name' : 'original_title'} AS titoloOriginale,
               COALESCE(vote_count, 0) AS voti
        FROM ${tabella}
    `);

    cache[medium] = creaIndiceSemi(righe);
    return cache[medium];
}

/**
 * Il seme per `simili`, nella forma che il parser si aspetta (`[id]`), o `null`.
 *
 * Non solleva: senza indice la ricerca continua senza seme, e il motivo lo dichiara.
 */
async function risolviSeme(scritto, { type = 'movie' } = {}) {
    const scelto = await risolviSemeDettagliato(scritto, { type });
    return scelto ? [scelto.id] : null;
}

/**
 * Come `risolviSeme`, ma restituisce anche il titolo trovato: serve a chi deve dire *cosa* ha
 * riparato (la ricerca testuale lo scrive nei motivi).
 *
 * @returns {Promise<{id: number, titolo: string, voti: number}|null>}
 */
async function risolviSemeDettagliato(scritto, { type = 'movie' } = {}) {
    const medium = type === 'series' ? 'series' : 'movie';
    try {
        const indice = await indiceDelMedium(medium);
        return cercaSeme(indice, scritto);
    } catch (err) {
        console.error('[SemiTitoli] indice dei semi non disponibile:', err.message);
        return null;
    }
}

/** Solo per i test: riparte dall'indice vuoto. */
function svuotaCache() {
    cache = { chiave: null, movie: null, series: null };
}

module.exports = {
    creaIndiceSemi,
    cercaSeme,
    risolviSeme,
    risolviSemeDettagliato,
    svuotaCache
};
