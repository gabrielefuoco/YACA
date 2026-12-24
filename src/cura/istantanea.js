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
        // Una riga del motore i cui semi sono stati modificati con `riga.semiMotore` torna
        // dal motore come gruppo dichiarato (`yaca_<rowId>_<medium>`). Manteniamo `catalog_id`
        // uguale a `rowId` così resta riconosciuto da `isHeroCatalogId` (manifest/catalogHandler)
        // e non produce migrazioni spurie alla riconciliazione.
        const catalogIdFinale = (dichiarata
            && origine === 'motore'
            && /^yaca_(?:\d+|[a-f0-9]{10})_(movie|series)$/.test(rowId))
            ? rowId
            : catalogId;

        grezze.push({
            rowId,
            catalog_id: catalogIdFinale,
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

/**
 * Chiave canonica di un titolo (`movie:<id>` / `tv:<id>`) per deduplica e conteggi.
 */
function chiaveTitolo(titolo, mediumFallback = 'movie') {
    if (!titolo || typeof titolo !== 'object') return null;
    if (typeof titolo.key === 'string' && titolo.key.includes(':')) return titolo.key;
    const id = Number(titolo.tmdbId ?? titolo.id);
    if (!Number.isFinite(id) || id <= 0) return null;
    return chiaveDaMedium(titolo.medium || mediumFallback, id);
}

/**
 * Calcola le metriche di una singola riga sui titoli finali.
 * `duplicatiConRighePrecedenti` conta quanti titoli della riga comparivano già in righe
 * con `ordine` minore (prima della rimozione se `dedupRighe` è attivo).
 */
function calcolaMetricheRiga(titoli, {
    chiaviVisteProfilo = null,
    duplicatiConRighePrecedenti = 0,
    mediumFallback = 'movie'
} = {}) {
    const lista = Array.isArray(titoli) ? titoli : [];
    let giaVisti = 0;
    let punteggioMin = null;
    let punteggioMax = null;

    for (const titolo of lista) {
        if (chiaviVisteProfilo) {
            const chiave = chiaveTitolo(titolo, mediumFallback);
            if (chiave && chiaviVisteProfilo.has(chiave)) giaVisti += 1;
        }
        const p = Number(titolo?.punteggio);
        if (titolo?.punteggio !== undefined && titolo?.punteggio !== null && Number.isFinite(p)) {
            punteggioMin = punteggioMin === null ? p : Math.min(punteggioMin, p);
            punteggioMax = punteggioMax === null ? p : Math.max(punteggioMax, p);
        }
    }

    return {
        titoli: lista.length,
        giaVisti,
        duplicatiConRighePrecedenti,
        punteggioMin,
        punteggioMax
    };
}

/**
 * Calcola le metriche per ogni riga (nell'`ordine` corrente) e, se `dedupRighe` è attivo,
 * rimuove da ogni riga i titoli già apparsi in una riga più prioritaria senza lasciare buchi.
 * Se una riga si svuota dopo la deduplica, viene omessa e `ordine` viene rinumerato 1..k.
 *
 * @param {Array<object>} righe
 * @param {{dedupRighe?: boolean, chiaviVisteProfilo?: Set<string>|null}} [opzioni]
 * @returns {{righe: Array<object>, duplicatiRimossi: number}}
 */
function applicaDedupEMetriche(righe, { dedupRighe = false, chiaviVisteProfilo = null } = {}) {
    const lista = Array.isArray(righe) ? righe : [];
    const vistiInPrecedenti = new Set();
    const out = [];
    let duplicatiRimossi = 0;

    for (const riga of lista) {
        if (!riga || typeof riga !== 'object') continue;
        const titoliOriginali = Array.isArray(riga.titoli) ? riga.titoli : [];
        let dupRiga = 0;
        const titoliFiltrati = [];

        for (const titolo of titoliOriginali) {
            const chiave = chiaveTitolo(titolo, riga.medium);
            if (chiave && vistiInPrecedenti.has(chiave)) {
                dupRiga += 1;
                if (dedupRighe) {
                    duplicatiRimossi += 1;
                    continue;
                }
            }
            titoliFiltrati.push(titolo);
        }

        // Aggiunge i titoli presenti in questa riga all'insieme visto per le righe successive.
        for (const titolo of titoliFiltrati) {
            const chiave = chiaveTitolo(titolo, riga.medium);
            if (chiave) vistiInPrecedenti.add(chiave);
        }

        if (dedupRighe && titoliFiltrati.length === 0) {
            continue;
        }

        const metriche = calcolaMetricheRiga(titoliFiltrati, {
            chiaviVisteProfilo,
            duplicatiConRighePrecedenti: dupRiga,
            mediumFallback: riga.medium
        });

        out.push({
            ...riga,
            titoli: titoliFiltrati,
            metriche
        });
    }

    out.forEach((r, i) => { r.ordine = i + 1; });
    return { righe: out, duplicatiRimossi };
}

/**
 * Normalizza le metriche di una riga per le letture: se l'istantanea è vecchia e non ha
 * `metriche` salvate, le ricalcola sui titoli presenti (`giaVisti: 0` come ripiego dichiarato,
 * perché la cronologia del profilo al momento della vecchia compilazione non è storicizzata).
 */
function metricheDiRigaConRipiego(riga, vistiInPrecedenti = null) {
    if (riga?.metriche && typeof riga.metriche === 'object' && Number.isFinite(Number(riga.metriche.titoli))) {
        return {
            titoli: Number(riga.metriche.titoli),
            giaVisti: Number(riga.metriche.giaVisti) || 0,
            duplicatiConRighePrecedenti: Number(riga.metriche.duplicatiConRighePrecedenti) || 0,
            punteggioMin: riga.metriche.punteggioMin ?? null,
            punteggioMax: riga.metriche.punteggioMax ?? null
        };
    }
    const titoli = Array.isArray(riga?.titoli) ? riga.titoli : [];
    let dup = 0;
    if (vistiInPrecedenti) {
        for (const t of titoli) {
            const c = chiaveTitolo(t, riga?.medium);
            if (c && vistiInPrecedenti.has(c)) dup += 1;
        }
        for (const t of titoli) {
            const c = chiaveTitolo(t, riga?.medium);
            if (c) vistiInPrecedenti.add(c);
        }
    }
    return calcolaMetricheRiga(titoli, {
        duplicatiConRighePrecedenti: dup,
        mediumFallback: riga?.medium
    });
}

/** La forma pubblica di una riga, con `semiChiavi` sempre allineate a `semi`. */
function rigaPubblica(riga) {
    const semi = Array.isArray(riga.semi) ? riga.semi : [];
    const semiChiavi = Array.isArray(riga.semiChiavi) && riga.semiChiavi.length === semi.length
        ? riga.semiChiavi
        : semi.map(id => chiaveDaMedium(riga.medium, id));
    const metriche = metricheDiRigaConRipiego(riga);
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
        titoli: Array.isArray(riga.titoli) ? riga.titoli : [],
        metriche
    };
}

module.exports = {
    trovaRigaDichiarata,
    chiaviDaShelf,
    chiaveTitolo,
    calcolaMetricheRiga,
    applicaDedupEMetriche,
    metricheDiRigaConRipiego,
    costruisciRighe,
    riconciliaRighe,
    migraOperazioni,
    trovaRigheOrfane,
    rigaPubblica
};
