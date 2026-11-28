/**
 * L'indice dei token in `semiTitoli.js`: stessi risultati, e il lavoro fatto è quello dei candidati.
 *
 * Due contratti:
 *   1. **la tabella dei 32 casi** di `.scratch/ricerca-senza-llm/probe-semi.js` (query scritta →
 *      titolo atteso) si risolve come prima, con l'indice dei token al posto dello scorrimento;
 *   2. il lavoro è **limitato**: `indice.scansioni` conta quante voci sono state esaminate, e per
 *      «padrino» sono poche decine su 120.000 titoli. Una query senza parole nell'indice non
 *      esamina niente.
 */

const { creaIndiceSemi, cercaSeme } = require('../src/ricerca/semiTitoli');
const { normalizza } = require('../src/infra/testo');

/** Un catalogo di film che contiene tutto ciò che serve ai 32 casi del probe. */
const FILM = [
    { id: 157336, titolo: 'Interstellar', voti: 41497 },
    { id: 268, titolo: 'Batman', voti: 11000 },
    { id: 40, titolo: 'Batman - Il film', titoloOriginale: 'Batman: The Movie', voti: 900 },
    { id: 603, titolo: 'Matrix', voti: 26000 },
    { id: 348, titolo: 'Alien', voti: 14000 },
    { id: 20914, titolo: 'Amici miei', voti: 1200 },
    { id: 155, titolo: 'Il cavaliere oscuro', titoloOriginale: 'The Dark Knight', voti: 33000 },
    { id: 49026, titolo: 'Il cavaliere oscuro - Il ritorno', titoloOriginale: 'The Dark Knight Rises', voti: 31000 },
    { id: 238, titolo: 'Il padrino', titoloOriginale: 'The Godfather', voti: 20000 },
    { id: 240, titolo: 'Il padrino - Parte II', titoloOriginale: 'The Godfather Part II', voti: 12000 },
    { id: 120, titolo: 'Il Signore degli Anelli - La Compagnia dell\u2019Anello', titoloOriginale: 'The Lord of the Rings: The Fellowship of the Ring', voti: 23000 },
    { id: 121, titolo: 'Il Signore degli Anelli - Le due torri', titoloOriginale: 'The Lord of the Rings: The Two Towers', voti: 21000 },
    { id: 1368337, titolo: 'Odissea', voti: 40 },
    { id: 62, titolo: '2001: Odissea nello spazio', titoloOriginale: '2001: A Space Odyssey', voti: 13000 },
    { id: 11, titolo: 'Guerre stellari', titoloOriginale: 'Star Wars', voti: 19000 },
    { id: 105, titolo: 'Ritorno al futuro', titoloOriginale: 'Back to the Future', voti: 24000 },
    { id: 1321663, titolo: 'Inter. Due Stelle sul Cuore', voti: 3 },
    { id: 557, titolo: 'Spider-Man', voti: 21538 },
    { id: 634649, titolo: 'Spider-Man: No Way Home', voti: 24500 },
    { id: 194, titolo: 'Il favoloso mondo di Amélie', titoloOriginale: 'Le Fabuleux Destin d\u2019Amélie Poulain', voti: 12735 },
    { id: 447404, titolo: 'Pokémon: Detective Pikachu', titoloOriginale: 'Pokémon Detective Pikachu', voti: 8000 },
    { id: 70160, titolo: 'Hunger Games', titoloOriginale: 'The Hunger Games', voti: 23851 },
    { id: 101299, titolo: 'Hunger Games: La ragazza di fuoco', titoloOriginale: 'The Hunger Games: Catching Fire', voti: 18895 }
];

const SERIE = [
    { id: 1399, titolo: 'Il Trono di Spade', titoloOriginale: 'Game of Thrones', voti: 24000 },
    { id: 71446, titolo: 'La casa di carta', titoloOriginale: 'La casa de papel', voti: 18000 },
    { id: 1396, titolo: 'Breaking Bad', voti: 26000 },
    { id: 66732, titolo: 'Stranger Things', voti: 25000 }
];

/** I 32 casi del probe: quello che si scrive, e una sottostringa del titolo che deve uscire. */
const CASI = [
    // nome esatto (deve continuare a funzionare)
    ['interstellar', 'Interstellar', 'movie'],
    ['batman', 'Batman', 'movie'],
    ['matrix', 'Matrix', 'movie'],
    ['alien', 'Alien', 'movie'],
    ['amici miei', 'Amici miei', 'movie'],
    ['il cavaliere oscuro', 'cavaliere oscuro', 'movie'],
    // articolo omesso (il modo piu' comune di scrivere)
    ['cavaliere oscuro', 'cavaliere oscuro', 'movie'],
    ['padrino', 'Padrino', 'movie'],
    ['signore degli anelli', 'Signore degli Anelli', 'movie'],
    ['odissea', 'Odissea', 'movie'],
    ['guerre stellari', 'Guerre stellari', 'movie'],
    ['ritorno al futuro', 'Ritorno al futuro', 'movie'],
    ['trono di spade', 'Trono di Spade', 'series'],
    ['casa di carta', 'Casa di Carta', 'series'],
    // titolo originale inglese dove il titolo italiano e' diverso
    ['dark knight', 'cavaliere oscuro', 'movie'],
    ['godfather', 'Padrino', 'movie'],
    ['back to the future', 'Ritorno al futuro', 'movie'],
    ['lord of the rings', 'Signore degli Anelli', 'movie'],
    // senza spazi / trattino
    ['spiderman', 'Spider-Man', 'movie'],
    ['spiderman no way home', 'Spider-Man: No Way Home', 'movie'],
    ['spider man', 'Spider-Man', 'movie'],
    // accenti
    ['amelie', 'Amélie', 'movie'],
    ['pokemon', 'Pokémon', 'movie'],
    // troncato (deve prendere il piu' visto)
    ['hunger game', 'Hunger Games', 'movie'],
    ['inter', 'Interstellar', 'movie'],
    ['trono', 'Trono di Spade', 'series'],
    // serie contro film
    ['breaking bad', 'Breaking Bad', 'series'],
    ['stranger things', 'Stranger Things', 'series'],
    ['il trono di spade', 'Trono di Spade', 'series'],
    // refusi veri (dichiarati fuori per scelta)
    ['interstelar', 'Interstellar', 'movie'],
    ['batmn', 'Batman', 'movie'],
    ['padrimo', 'Padrino', 'movie']
];

const indici = { movie: creaIndiceSemi(FILM), series: creaIndiceSemi(SERIE) };

/** I nomi (italiano e originale) di un id: il seme può rispondere con l'uno o con l'altro. */
function nomiDi(medium, id) {
    return (medium === 'series' ? SERIE : FILM)
        .filter(riga => riga.id === id)
        .flatMap(riga => [riga.titolo, riga.titoloOriginale])
        .filter(Boolean)
        .map(normalizza);
}

describe('l\'indice dei token non cambia le risposte del seme', () => {
    test.each(CASI)('«%s» → un titolo che contiene «%s» (%s)', (scritto, atteso, medium) => {
        const scelto = cercaSeme(indici[medium], scritto);
        expect(scelto).not.toBeNull();
        const attesoTitolo = normalizza(atteso);
        expect(nomiDi(medium, scelto.id).some(nome => nome.includes(attesoTitolo))).toBe(true);
    });

    test('il titolo esatto continua a vincere sui suoi seguiti', () => {
        expect(cercaSeme(indici.movie, 'batman').id).toBe(268);
        expect(cercaSeme(indici.movie, 'interstellar').id).toBe(157336);
        expect(cercaSeme(indici.movie, 'padrino').id).toBe(238);
        expect(cercaSeme(indici.series, 'trono di spade').id).toBe(1399);
    });

    test('l\'indice è per medium: le serie non pescano nei film', () => {
        expect(cercaSeme(indici.series, 'padrino')).toBeNull();
        expect(cercaSeme(indici.movie, 'breaking bad')).toBeNull();
    });

    test('le due mappe si costruiscono nella stessa passata di norme, e sono coerenti', () => {
        const film = indici.movie;
        expect(film.tokenIndice).toBeInstanceOf(Map);
        expect(film.compatti).toBeInstanceOf(Map);
        // ogni parola indicizzata rimanda a un titolo che la contiene davvero
        for (const [parola, lista] of film.tokenIndice) {
            for (const i of lista) expect(film.norme[i].split(' ')).toContain(parola);
        }
        // ogni chiave compatta è l'inizio del titolo senza spazi
        for (const [chiave, lista] of film.compatti) {
            for (const i of lista) expect(film.norme[i].replace(/ /g, '')).toContain(chiave);
        }
    });
});

describe('il lavoro è limitato ai candidati', () => {
    /** Un indice grande come quello vero: 120.000 titoli, tutti con parole diverse. */
    const GRANDE = (() => {
        const righe = [];
        for (let i = 1; i <= 120000; i += 1) {
            righe.push({ id: i, titolo: `Film numero ${i}`, titoloOriginale: `Movie number ${i}`, voti: i % 97 });
        }
        righe.push({ id: 999001, titolo: 'Il padrino', titoloOriginale: 'The Godfather', voti: 20000 });
        righe.push({ id: 999002, titolo: 'Il padrino - Parte II', titoloOriginale: 'The Godfather Part II', voti: 12000 });
        return creaIndiceSemi(righe);
    })();

    test('«padrino» esamina meno di 5.000 voci su 120.000 titoli', () => {
        const scelto = cercaSeme(GRANDE, 'padrino');
        expect(scelto.id).toBe(999001);
        expect(GRANDE.norme.length).toBeGreaterThan(100000);
        expect(GRANDE.scansioni).toBeLessThan(5000);
    });

    test('una parola che non esiste non fa scorrere niente: nessun candidato, nessuna scansione', () => {
        expect(cercaSeme(GRANDE, 'zzzzzz')).toBeNull();
        expect(GRANDE.scansioni).toBe(0);
    });

    test('il contatore conta l\'ultima ricerca, non la somma di tutte', () => {
        cercaSeme(GRANDE, 'padrino');
        const prime = GRANDE.scansioni;
        cercaSeme(GRANDE, 'zzzzzz');
        expect(GRANDE.scansioni).toBe(0);
        expect(prime).toBeGreaterThan(0);
    });
});

