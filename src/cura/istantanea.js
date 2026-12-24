/**
 * src/cura/istantanea.js
 *
 * Dalla risposta del motore alle RIGHE DELL'ISTANTANEA.
 *
 * Perché una funzione pura: la trasformazione (declarate prima, automatiche sotto, nomi e
 * stati della cura applicati, ordine esplicito, tetto delle 24 righe) è la regola del
 * prodotto e si deve poter misurare senza HTTP né database.
 *
 * Le righe dichiarate dalla cura arrivano dal motore con `nome_fonte: 'cura'` e
 * `catalog_id = yaca_<riga>_<medium>`; le automatiche hanno il `catalog_id` del motore,
 * che diventa il loro `rowId` stabile. Una riga senza titoli il motore già non la manda
 * («uno scaffale senza titoli non si dichiara»).
 */
const { LIMITI } = require('./limiti');
const { chiaveDaMedium, tmdbIdDaChiave } = require('./semi');

function trovaRigaDichiarata(catalogId, gruppi) {
    const cid = String(catalogId || '');
    for (const gruppo of gruppi || []) {
        if (cid === `yaca_${gruppo.riga}_movie` || cid === `yaca_${gruppo.riga}_series`) {
            return gruppo.riga;
        }
    }
    const m = /^yaca_(.+)_(movie|series)$/.exec(cid);
    return m ? m[1] : cid;
}

function chiaviDaShelf(shelf) {
    const membri = Array.isArray(shelf?.semi_membri) && shelf.semi_membri.length > 0
        ? shelf.semi_membri
        : (Array.isArray(shelf?.semi_rappresentativi) ? shelf.semi_rappresentativi : []);
    const chiavi = [];
    for (const seme of membri) {
        const tmdbId = Number(seme?.tmdbId ?? seme?.id);
        if (!Number.isFinite(tmdbId) || tmdbId <= 0) continue;
        const mediumSeme = seme?.medium === 'tv' || seme?.medium === 'series' ? 'series' : (seme?.medium === 'movie' ? 'movie' : shelf?.medium);
        chiavi.push(chiaveDaMedium(mediumSeme, tmdbId));
    }
    return chiavi;
}

/**
 * Costruisce le righe dell'istantanea dalla risposta del motore.
 *
 * @param {Array<object>} scaffali le righe di `POST /scaffali`
 * @param {object} risolto l'uscita di `risolviCura`
 * @returns {Array<object>} righe con titoli dentro, ordinate e numerate
 */
function costruisciRighe(scaffali, risolto) {
    const gruppiPerRiga = new Map((risolto?.gruppi || []).map(g => [g.riga, g]));
    const grezze = [];

    for (const shelf of Array.isArray(scaffali) ? scaffali : []) {
        if (!shelf || typeof shelf !== 'object') continue;
        // «Uno scaffale senza titoli non si dichiara»: il motore già lo omette, qui si
        // difende la regola anche se una risposta arrivasse con titoli vuoti.
        if (!Array.isArray(shelf.titoli) || shelf.titoli.length === 0) continue;
        const catalogId = shelf.catalog_id || shelf.id || null;
        const dichiarata = shelf.nome_fonte === 'cura';

        let rowId;
        let gruppo = null;
        if (dichiarata) {
            rowId = trovaRigaDichiarata(catalogId, risolto?.gruppi || []);
            gruppo = gruppiPerRiga.get(rowId) || null;
        } else {
            rowId = String(catalogId || `auto_${grezze.length}`);
        }
        if (risolto?.rimosse?.has(rowId)) continue;

        const semiChiavi = gruppo ? [...gruppo.semi] : chiaviDaShelf(shelf);
        const semi = gruppo
            ? [...gruppo.semiTmdb]
            : semiChiavi.map(tmdbIdDaChiave).filter(n => n !== null);
        const nome = risolto?.rinomina?.get(rowId) || shelf.nome || shelf.nome_display || '';
        const stato = risolto?.stato?.get(rowId) === false ? 'spenta' : 'accesa';
        const origine = (gruppo && gruppo.origine)
            || risolto?.origini?.get(rowId)
            || (dichiarata && rowId.startsWith('r_') ? 'agente' : 'motore');

        grezze.push({
            rowId,
            catalog_id: catalogId,
            nome,
            ordine: 0,
            origine,
            stato,
            medium: shelf.medium || 'movie',
            semi,
            semiChiavi,
            titoli: Array.isArray(shelf.titoli) ? shelf.titoli : []
        });
    }

    // Il tetto delle 24 righe: il motore torna prima le dichiarate e poi le automatiche,
    // quindi si taglia in coda — una riga senza titoli o in eccesso non entra nella home.
    let righe = grezze.slice(0, LIMITI.RIGHE_PER_PROFILO);

    const ordine = Array.isArray(risolto?.ordine) ? risolto.ordine : [];
    if (ordine.length > 0) {
        const perId = new Map(righe.map(r => [r.rowId, r]));
        const ordinate = [];
        const usate = new Set();
        for (const id of ordine) {
            const r = perId.get(id);
            if (r && !usate.has(id)) {
                ordinate.push(r);
                usate.add(id);
            }
        }
        for (const r of righe) {
            if (!usate.has(r.rowId)) ordinate.push(r);
        }
        righe = ordinate;
    }

    righe.forEach((r, i) => { r.ordine = i + 1; });
    return righe;
}

/** La forma pubblica di una riga, con `semiChiavi` sempre allineate a `semi`. */
function rigaPubblica(riga) {
    const semi = Array.isArray(riga.semi) ? riga.semi : [];
    const semiChiavi = Array.isArray(riga.semiChiavi) && riga.semiChiavi.length === semi.length
        ? riga.semiChiavi
        : semi.map(id => chiaveDaMedium(riga.medium, id));
    return {
        rowId: riga.rowId,
        catalog_id: riga.catalog_id,
        nome: riga.nome,
        ordine: riga.ordine,
        origine: riga.origine,
        stato: riga.stato,
        medium: riga.medium,
        semi,
        semiChiavi,
        titoli: Array.isArray(riga.titoli) ? riga.titoli : []
    };
}

module.exports = {
    trovaRigaDichiarata,
    chiaviDaShelf,
    costruisciRighe,
    rigaPubblica
};
