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

/**
 * Insieme canonico dei semi (`movie:<id>` / `tv:<id>`) di una riga, usato per riconoscere
 * lo stesso cluster quando il suo `rowId` cambia (o nella migrazione dai vecchi id numerici).
 */
function setSemiCanonici(riga) {
    const out = new Set();
    if (!riga || typeof riga !== 'object') return out;
    const chiavi = Array.isArray(riga.semiChiavi) ? riga.semiChiavi : [];
    const semi = Array.isArray(riga.semi) ? riga.semi : [];
    if (chiavi.length > 0) {
        for (const c of chiavi) {
            if (typeof c === 'string' && c.includes(':')) out.add(c);
        }
    }
    if (out.size === 0 && semi.length > 0) {
        for (const id of semi) {
            const n = Number(id);
            if (Number.isFinite(n) && n > 0) out.add(chiaveDaMedium(riga.medium, n));
        }
    }
    return out;
}

/**
 * Riconcilia le righe del motore vecchie con quelle nuove restituendo una mappa
 * `{ [idVecchio]: idNuovo }` per i cluster riconosciuti tramite overlap Jaccard >= soglia.
 *
 * Perché: se un cluster guadagna o perde un seme (o passa dal vecchio id numerico
 * `yaca_<tmdbId>_<medium>` al nuovo hash `yaca_<sha1[:10]>_<medium>`), la cura salvata
 * può migrare i suoi riferimenti invece di perderli in silenzio.
 *
 * @param {Array<object>} righeVecchie
 * @param {Array<object>} righeNuove
 * @param {number} [soglia=0.5]
 * @returns {Record<string, string>}
 */
function riconciliaRighe(righeVecchie, righeNuove, soglia = 0.5) {
    const vecchie = (Array.isArray(righeVecchie) ? righeVecchie : [])
        .filter(r => r && r.rowId && (r.origine || 'motore') === 'motore');
    const nuove = (Array.isArray(righeNuove) ? righeNuove : [])
        .filter(r => r && r.rowId && (r.origine || 'motore') === 'motore');

    const idsNuoviPresenti = new Set(nuove.map(r => String(r.rowId)));
    const idsVecchiPresenti = new Set(vecchie.map(r => String(r.rowId)));

    // Escludi le righe il cui id esiste già identico da entrambe le parti.
    const vecchieScomparse = vecchie.filter(r => !idsNuoviPresenti.has(String(r.rowId)));
    const nuoveCandidate = nuove.filter(r => !idsVecchiPresenti.has(String(r.rowId)));

    if (vecchieScomparse.length === 0 || nuoveCandidate.length === 0) {
        return {};
    }

    const coppie = [];
    for (const v of vecchieScomparse) {
        const setV = setSemiCanonici(v);
        if (setV.size === 0) continue;
        const medV = v.medium === 'tv' || v.medium === 'series' ? 'series' : 'movie';
        for (const n of nuoveCandidate) {
            const medN = n.medium === 'tv' || n.medium === 'series' ? 'series' : 'movie';
            if (medV !== medN) continue;
            const setN = setSemiCanonici(n);
            if (setN.size === 0) continue;
            let intersezione = 0;
            for (const s of setV) {
                if (setN.has(s)) intersezione += 1;
            }
            if (intersezione === 0) continue;
            const unione = setV.size + setN.size - intersezione;
            const jaccard = unione > 0 ? intersezione / unione : 0;
            if (jaccard >= soglia) {
                coppie.push({
                    vecchio: String(v.rowId),
                    nuovo: String(n.rowId),
                    jaccard,
                    intersezione
                });
            }
        }
    }

    // Matching greedy 1-a-1: prima la similarità Jaccard più alta, poi più semi in comune.
    coppie.sort((a, b) => {
        if (b.jaccard !== a.jaccard) return b.jaccard - a.jaccard;
        if (b.intersezione !== a.intersezione) return b.intersezione - a.intersezione;
        return a.vecchio.localeCompare(b.vecchio);
    });

    const mappa = {};
    const usatiVecchi = new Set();
    const usatiNuovi = new Set();
    for (const c of coppie) {
        if (usatiVecchi.has(c.vecchio) || usatiNuovi.has(c.nuovo)) continue;
        mappa[c.vecchio] = c.nuovo;
        usatiVecchi.add(c.vecchio);
        usatiNuovi.add(c.nuovo);
    }
    return mappa;
}

/**
 * Riscrive i riferimenti `rowId` / `da` / `a` / `righe` / `ids` nelle operazioni della cura
 * usando una mappa `idVecchio -> idNuovo`. Restituisce una copia nuova senza mutare l'input.
 */
function migraOperazioni(operazioni, mappaId) {
    const lista = Array.isArray(operazioni) ? operazioni : [];
    if (!mappaId || typeof mappaId !== 'object' || Object.keys(mappaId).length === 0) {
        return { operazioni: lista, migrate: false };
    }
    const traduci = (id) => (Object.prototype.hasOwnProperty.call(mappaId, id) ? mappaId[id] : id);
    let migrate = false;
    const uscite = lista.map(op => {
        if (!op || typeof op !== 'object') return op;
        const copia = { ...op };
        if (typeof copia.rowId === 'string') {
            const nuovo = traduci(copia.rowId);
            if (nuovo !== copia.rowId) { copia.rowId = nuovo; migrate = true; }
        }
        if (typeof copia.da === 'string') {
            const nuovo = traduci(copia.da);
            if (nuovo !== copia.da) { copia.da = nuovo; migrate = true; }
        }
        if (typeof copia.a === 'string') {
            const nuovo = traduci(copia.a);
            if (nuovo !== copia.a) { copia.a = nuovo; migrate = true; }
        }
        if (Array.isArray(copia.righe)) {
            const nuoveRighe = copia.righe.map(id => {
                const nuovo = traduci(String(id));
                if (nuovo !== String(id)) migrate = true;
                return nuovo;
            });
            copia.righe = nuoveRighe;
        }
        if (Array.isArray(copia.ids)) {
            const visti = new Set();
            const nuoviIds = [];
            for (const id of copia.ids) {
                const nuovo = traduci(String(id));
                if (nuovo !== String(id)) migrate = true;
                if (!visti.has(nuovo)) {
                    visti.add(nuovo);
                    nuoviIds.push(nuovo);
                }
            }
            copia.ids = nuoviIds;
        }
        return copia;
    });
    return { operazioni: uscite, migrate };
}

/** Trova gli id referenziati dalle operazioni della cura che non compaiono in `righe`. */
function trovaRigheOrfane(operazioni, righe) {
    const presenti = new Set((Array.isArray(righe) ? righe : []).map(r => String(r.rowId)));
    const orfane = new Set();
    const controlla = (id) => {
        if (typeof id === 'string' && !presenti.has(id)) orfane.add(id);
    };
    for (const op of Array.isArray(operazioni) ? operazioni : []) {
        if (!op || typeof op !== 'object') continue;
        if (op.op === 'riga.aggiungi') continue;
        controlla(op.rowId);
        controlla(op.da);
        controlla(op.a);
        if (Array.isArray(op.righe)) op.righe.forEach(id => controlla(String(id)));
        if (Array.isArray(op.ids)) op.ids.forEach(id => controlla(String(id)));
    }
    return [...orfane];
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
    riconciliaRighe,
    migraOperazioni,
    trovaRigheOrfane,
    rigaPubblica
};
