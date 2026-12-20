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
 * NOTA SUL FLAG `anime`:
 * Il flag booleano `anime` emesso nella risposta di POST /scaffali NON deve entrare nella chiave
 * di cache. `anime` non è un parametro di input né varia indipendentemente dagli altri input:
 * è un dato puramente derivato dalla composizione dei membri dello scaffale e dai metadati del
 * canone (congelati nell'artefatto del grafo). Includerlo nella chiave sarebbe ridondante ed errato.
 */
/**
 * Scaffali base chiesti al grafo per modalità. Il tetto di prodotto era 8: con i modi che filtrano
 * per medium, 8 lasciava una sola manciata di righe servibili per modalità.
 */
const SCAFFALI_PER_MODALITA = 16;

const crypto = require('crypto');
const { modiAbilitati, isModoValido, normalizzaModo, leggiModoAttivo } = require('../profile/modo');

// 2: il grafo non riempie più un'età ignota con l'indice del seme. Alzare la versione è
// l'unico modo di buttare le righe calcolate dal codice vecchio: gli artefatti del grafo
// (che sono gli altri ingredienti della chiave) non sono cambiati, quindi senza questo
// incremento la cache avrebbe continuato a servire scaffali con «oggi» inventato.
// 3: il motore ha cambiato come raggruppa e nomina (tema-prima giri 19-23: 32 concetti,
// soprainsieme, priorità orfani): stessa impronta degli artefatti, righe diverse.
const CHIAVE_VERSIONE = 3;

/**
 * La modalità entra nella chiave solo con `MODI_ABILITATI` acceso e solo se è
 * una delle cinque: due modalità diverse non devono scambiarsi le righe
 * (ticket 11 / spec §9). Con il flag spento la chiave è identica a prima.
 */
function modoPerChiave(modo) {
    if (!modiAbilitati() || !isModoValido(modo)) return null;
    return normalizzaModo(modo);
}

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

function buildShelfCacheKey({ semi, medium, opzioni, cap, n, versioni, modo } = {}) {
    const modoChiave = modoPerChiave(modo);
    const payload = JSON.stringify({
        v: CHIAVE_VERSIONE,
        g: [versioni && versioni.artefatto, versioni && versioni.ricetta].filter(Boolean).join('|'),
        med: medium === 'movie' ? 'movie' : (medium === 'series' || medium === 'tv' ? 'series' : 'all'),
        cap: Number(cap) || 60,
        // Il budget di scaffali entra nella chiave: con 8 e con 16 la risposta è diversa, e senza
        // questo campo la cache restituirebbe le righe della richiesta precedente.
        n: Number(n) || 8,
        // Inserito DOPO `cap`: a flag spento la stringa canonica non cambia.
        ...(modoChiave ? { modo: modoChiave } : {}),
        opt: normalizzaOpzioni(opzioni),
        semi: normalizzaSemi(semi, medium),
    });
    return crypto.createHash('sha256').update(payload).digest('hex');
}

/**
 * La chiave della cache in RAM degli scaffali risolti.
 *
 * La cache è per (profilo, medium) e la modalità NON entrava nella chiave: le cinque
 * modalità condividono lo stesso `userId`, così una modalità rileggeva gli scaffali
 * costruiti da un'altra — cataloghi elencati e poi vuoti al serving. Quando le
 * modalità sono accese la modalità fa parte della chiave; a flag spento la chiave
 * resta esattamente quella di prima.
 *
 * @param {string|null} base id del profilo o dello utente
 * @param {object|null} userConfig configurazione da cui leggere la modalità
 * @returns {string|null}
 */
function chiaveCacheScaffali(base, userConfig) {
    if (!base) return null;
    if (!modiAbilitati()) return String(base);
    let modo = null;
    try {
        modo = modoPerChiave(leggiModoAttivo(userConfig));
    } catch (_err) {
        modo = null;
    }
    return modo ? `${base}::${modo}` : String(base);
}

module.exports = {
    SCAFFALI_PER_MODALITA, buildShelfCacheKey, CHIAVE_VERSIONE, chiaveCacheScaffali };
