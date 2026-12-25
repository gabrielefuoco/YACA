/**
 * Chiave di cache per la risposta di `POST /scaffali`.
 *
 * PERCHE' ESISTE. Calcolare gli scaffali di un profilo costa ~4 secondi sul grafo V45:
 * sedici righe da sessanta titoli, ognuna con la sua diffusione, piu' le controparti
 * dell'altro medium. Il risultato pero' dipende solo da: quali titoli hai visto (e quanto),
 * i due cursori, il cap, e la versione del grafo. Non dall'ora, non dal dispositivo,
 * non dall'ordine in cui il client manda i semi.
 *
 * Quindi la chiave e' un'impronta di QUELLE cose, e nient'altro:
 *   · i semi normalizzati e ORDINATI (due richieste con gli stessi titoli in ordine diverso
 *     devono dare la stessa chiave, altrimenti la cache non serve a niente — e' lo stesso
 *     motivo per cui `requestHash.js` ordina le chiavi);
 *   · i cursori arrotondati, perche' 0.1 e 0.10000000000000002 sono lo stesso cursore;
 *   · le versioni del grafo (artefatto + ricetta): un grafo nuovo deve invalidare tutto;
 *   · un numero di versione di questa chiave, per poter cambiare la normalizzazione senza
 *     servire per un giorno risposte costruite con la regola vecchia.
 *
 * `eta_giorni` entra nella chiave perche' cambia il ranking di freschezza: cambia una volta
 * al giorno per utente, e questo di fatto limita la validita' della cache a un giorno.
 *
 * Una modalità non entra più nella chiave: le modalità non esistono (ticket 02). Il tipo
 * del profilo (`generale | anime | bambini`) arriva qui GIÀ tradotto in leve dentro
 * `opzioni.filtri`/`opzioni.kids`, quindi due profili di tipo diverso hanno già opzioni
 * diverse. Quando esisterà l'istantanea (ticket 16) il suo id entrerà nella chiave SOLO
 * quando esiste, come faceva `modo`: nessuna invalidazione globale per gli altri.
 *
 * NOTA SUL FLAG `anime`:
 * Il flag booleano `anime` emesso nella risposta di POST /scaffali NON deve entrare nella chiave
 * di cache. `anime` non è un parametro di input né varia indipendentemente dagli altri input:
 * è un dato puramente derivato dalla composizione dei membri dello scaffale e dai metadati del
 * canone (congelati nell'artefatto del grafo). Includerlo nella chiave sarebbe ridondante ed errato.
 */
/**
 * Scaffali base chiesti al grafo. Il tetto di prodotto era 8: 8 lasciava una sola
 * manciata di righe servibili; 16 è la misura del pool di oggi.
 */
const SCAFFALI_PER_MODALITA = 16;

const crypto = require('crypto');

// 2: il grafo non riempie più un'età ignota con l'indice del seme. Alzare la versione è
// l'unico modo di buttare le righe calcolate dal codice vecchio: gli artefatti del grafo
// (che sono gli altri ingredienti della chiave) non sono cambiati, quindi senza questo
// incremento la cache avrebbe continuato a servire scaffali con «oggi» inventato.
// 3: il motore ha cambiato come raggruppa e nomina (tema-prima giri 19-23: 32 concetti,
// soprainsieme, priorità orfani): stessa impronta degli artefatti, righe diverse.
const CHIAVE_VERSIONE = 3;

function normalizzaSemi(semi, mediumRichiesto) {
    return (Array.isArray(semi) ? semi : [])
        .map((s) => {
            const medium = s.medium === 'movie' || s.medium === 'series'
                ? s.medium
                : (mediumRichiesto === 'movie' ? 'movie' : 'series');
            const chiave = s.key || `${medium === 'series' ? 'tv' : 'movie'}:${s.tmdbId}`;
            return {
                k: String(chiave),
                p: Number.isFinite(Number(s.plays)) ? Number(s.plays) : 1,
                e: Math.round(Number.isFinite(Number(s.eta_giorni)) ? Number(s.eta_giorni) : 0),
                m: medium,
            };
        })
        .sort((a, b) => (a.k < b.k ? -1 : a.k > b.k ? 1 : 0));
}

function normalizzaOpzioni(opzioni) {
    if (!opzioni || typeof opzioni !== 'object') return null;
    const out = {};
    for (const chiave of ['tono', 'complessita', 'canone']) {
        const v = Number(opzioni[chiave]);
        if (Number.isFinite(v) && v !== 0) out[chiave] = Math.round(v * 100) / 100;
    }
    const kids = opzioni.kids !== undefined ? Boolean(opzioni.kids) : (opzioni.filtri?.kids !== undefined ? Boolean(opzioni.filtri.kids) : undefined);
    if (kids) out.kids = true;
    return Object.keys(out).length ? out : null;
}

/**
 * Normalizza il token della home corrente (ticket 16, handoff v7): entra nella chiave solo
 * quando esiste davvero, così i profili senza home restano sulla chiave di sempre.
 */
function istantaneaPerChiave(istantanea) {
    if (istantanea === null || istantanea === undefined || istantanea === '') return null;
    return String(istantanea);
}

function buildShelfCacheKey({ semi, medium, opzioni, cap, n, versioni, istantanea } = {}) {
    const istantaneaChiave = istantaneaPerChiave(istantanea);
    const payload = JSON.stringify({
        v: CHIAVE_VERSIONE,
        g: [versioni && versioni.artefatto, versioni && versioni.ricetta].filter(Boolean).join('|'),
        med: medium === 'movie' ? 'movie' : (medium === 'series' || medium === 'tv' ? 'series' : 'all'),
        cap: Number(cap) || 60,
        // Il budget di scaffali entra nella chiave: con 8 e con 16 la risposta è diversa, e senza
        // questo campo la cache restituirebbe le righe della richiesta precedente.
        n: Number(n) || 8,
        // Inserita DOPO `n`: senza istantanea la stringa canonica non cambia.
        ...(istantaneaChiave ? { ist: istantaneaChiave } : {}),
        opt: normalizzaOpzioni(opzioni),
        semi: normalizzaSemi(semi, medium),
    });
    return crypto.createHash('sha256').update(payload).digest('hex');
}

/**
 * La chiave della cache in RAM degli scaffali risolti.
 *
 * La cache è per (profilo, medium): la chiave è l'id del profilo, e basta. Prima ci
 * finiva anche la modalità (`${base}::${modo}`) perché le cinque modalità condividevano
 * lo stesso `userId`; ora ogni profilo ha il suo id opaco, quindi due profili dello
 * stesso account non si scambiano più le righe per costruzione (ticket 05).
 *
 * Ticket 16: quando esiste una home corrente (e solo con `AGENT_API=on`, decide il
 * chiamante) il suo token (`compilataIl`) entra nella chiave. Così una nuova compilazione
 * non riusa le righe vecchie, e i profili senza home restano sulla chiave di sempre:
 * nessuna invalidazione globale per gli altri.
 *
 * @param {string|null} base id del profilo
 * @param {string|{compilataIl?: Date|string}|null} [istantanea] token (o documento) della home corrente
 * @returns {string|null}
 */
function chiaveCacheScaffali(base, istantanea = null) {
    if (!base) return null;
    const idIst = istantanea && typeof istantanea === 'object' ? (istantanea.compilataIl ? new Date(istantanea.compilataIl).toISOString() : null) : istantanea;
    return idIst ? `${String(base)}::${String(idIst)}` : String(base);
}

module.exports = {
    SCAFFALI_PER_MODALITA, buildShelfCacheKey, CHIAVE_VERSIONE, chiaveCacheScaffali };
