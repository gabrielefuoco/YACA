/**
 * src/cura/istantanea.js (costruzione righe della home)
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
 * Costruisce le righe della home dalla risposta del motore.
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
        const nascosta = Boolean(risolto?.nascoste?.has(rowId));
        const stato = (nascosta || risolto?.stato?.get(rowId) === false) ? 'spenta' : 'accesa';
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
            ...(nascosta ? { nascosta: true } : {}),
            medium: shelf.medium || 'movie',
            semi,
            semiChiavi,
            titoli: Array.isArray(shelf.titoli) ? shelf.titoli : []
        });
    }

    // Il tetto delle 24 righe: il motore torna prima le dichiarate e poi le automatiche,
    // quindi si taglia in coda — una riga senza titoli o in eccesso non entra nella home.
    // Le righe nascoste non consumano slot del tetto visibile.
    const righeVisibili = grezze.filter(r => !r.nascosta).slice(0, LIMITI.RIGHE_PER_PROFILO);
    const righeNascoste = grezze.filter(r => r.nascosta);
    let righe = [...righeVisibili, ...righeNascoste];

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

/** Normalizza il nome di una riga per il confronto case/spazi-insensitive nel lineage. */
function normalizzaNome(nome) {
    return String(nome || '').trim().toLowerCase().replace(/\s+/g, ' ');
}

/**
 * Riconcilia le righe del motore vecchie con quelle nuove restituendo sia la mappa
 * `{ [idVecchio]: idNuovo }` sia il motivo del match per ogni id migrato.
 *
 * Ordine di priorità (matching greedy 1-a-1, stesso medium):
 * 1. `jaccard`: overlap Jaccard >= soglia (default 0.5)
 * 2. `lineage`: un set di semi è contenuto nell'altro (`setV ⊆ setN` o `setN ⊆ setV`)
 * 3. `nome`: stesso nome normalizzato (non vuoto)
 * 4. `seme`: almeno un seme in comune sotto la soglia Jaccard
 *
 * Perché anche sotto 0.5: quando il motore rigenera un cluster con un id hash nuovo
 * (es. dopo nuovi segnali), l'intento dell'utente (`stato`, `nome`, `posizione`) non
 * deve andare perso silenziosamente.
 *
 * @param {Array<object>} righeVecchie
 * @param {Array<object>} righeNuove
 * @param {number} [soglia=0.5]
 * @returns {{mappa: Record<string, string>, motivi: Record<string, string>}}
 */
function riconciliaRigheDettaglio(righeVecchie, righeNuove, soglia = 0.5) {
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
        return { mappa: {}, motivi: {} };
    }

    const coppie = [];
    for (const v of vecchieScomparse) {
        const setV = setSemiCanonici(v);
        const nomeV = normalizzaNome(v.nome);
        const medV = v.medium === 'tv' || v.medium === 'series' ? 'series' : 'movie';
        for (const n of nuoveCandidate) {
            const medN = n.medium === 'tv' || n.medium === 'series' ? 'series' : 'movie';
            if (medV !== medN) continue;
            const setN = setSemiCanonici(n);
            const nomeN = normalizzaNome(n.nome);
            let intersezione = 0;
            for (const s of setV) {
                if (setN.has(s)) intersezione += 1;
            }
            const unione = setV.size + setN.size - intersezione;
            const jaccard = unione > 0 ? intersezione / unione : 0;
            const stessoNome = nomeV !== '' && nomeV === nomeN;
            const eLineage = intersezione > 0 && intersezione === Math.min(setV.size, setN.size);

            let priorita = 0;
            let motivo = null;
            if (jaccard >= soglia && intersezione > 0) {
                priorita = 1;
                motivo = 'jaccard';
            } else if (eLineage) {
                priorita = 2;
                motivo = 'lineage';
            } else if (stessoNome) {
                priorita = 3;
                motivo = 'nome';
            } else if (intersezione > 0) {
                priorita = 4;
                motivo = 'seme';
            }
            if (!motivo) continue;

            coppie.push({
                vecchio: String(v.rowId),
                nuovo: String(n.rowId),
                priorita,
                jaccard,
                intersezione,
                motivo
            });
        }
    }

    coppie.sort((a, b) => {
        if (a.priorita !== b.priorita) return a.priorita - b.priorita;
        if (b.jaccard !== a.jaccard) return b.jaccard - a.jaccard;
        if (b.intersezione !== a.intersezione) return b.intersezione - a.intersezione;
        return a.vecchio.localeCompare(b.vecchio);
    });

    const mappa = {};
    const motivi = {};
    const usatiVecchi = new Set();
    const usatiNuovi = new Set();
    for (const c of coppie) {
        if (usatiVecchi.has(c.vecchio) || usatiNuovi.has(c.nuovo)) continue;
        mappa[c.vecchio] = c.nuovo;
        motivi[c.vecchio] = c.motivo;
        usatiVecchi.add(c.vecchio);
        usatiNuovi.add(c.nuovo);
    }
    return { mappa, motivi };
}

/**
 * Wrapper retrocompatibile che restituisce solo `{ [idVecchio]: idNuovo }`.
 */
function riconciliaRighe(righeVecchie, righeNuove, soglia = 0.5) {
    return riconciliaRigheDettaglio(righeVecchie, righeNuove, soglia).mappa;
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

/**
 * Trova gli id referenziati dalle operazioni della cura che non compaiono in `righe`.
 * Esclude le righe dell'agente rimosse esplicitamente con `riga.togli` (scelta intenzionale,
 * non orfana) e `riga.togli` su righe motore già scomparse (idempotente).
 */
function trovaRigheOrfane(operazioni, righe) {
    const ops = Array.isArray(operazioni) ? operazioni : [];
    const presenti = new Set((Array.isArray(righe) ? righe : []).map(r => String(r.rowId)));
    const rimosseEsplicitamente = new Set();
    for (const op of ops) {
        if (op && op.op === 'riga.togli' && typeof op.rowId === 'string') {
            rimosseEsplicitamente.add(op.rowId);
        }
    }
    const orfane = new Set();
    const controlla = (id, opType) => {
        if (typeof id !== 'string' || presenti.has(id)) return;
        if (id.startsWith('r_') && rimosseEsplicitamente.has(id)) return;
        if (opType === 'riga.togli') return;
        orfane.add(id);
    };
    for (const op of ops) {
        if (!op || typeof op !== 'object') continue;
        if (op.op === 'riga.aggiungi') continue;
        controlla(op.rowId, op.op);
        controlla(op.da, op.op);
        controlla(op.a, op.op);
        if (Array.isArray(op.righe)) op.righe.forEach(id => controlla(String(id), op.op));
        if (Array.isArray(op.ids)) op.ids.forEach(id => controlla(String(id), op.op));
    }
    return [...orfane];
}

/**
 * Calcola il diff delle righe del motore fra la home precedente e quella nuova,
 * più le voci `righeCambiate` con `azione: "rigenerata"` per i cluster riconciliati.
 */
function calcolaDiffRigheMotore(righeVecchie, righeNuove, migrazioniRighe = {}, motivi = {}) {
    const vecchie = (Array.isArray(righeVecchie) ? righeVecchie : [])
        .filter(r => r && r.rowId && (r.origine || 'motore') === 'motore');
    const nuove = (Array.isArray(righeNuove) ? righeNuove : [])
        .filter(r => r && r.rowId && (r.origine || 'motore') === 'motore');

    const mapVecchie = new Map(vecchie.map(r => [String(r.rowId), r]));
    const mapNuove = new Map(nuove.map(r => [String(r.rowId), r]));
    const migSource = new Set(Object.keys(migrazioniRighe || {}));
    const migTarget = new Map(Object.entries(migrazioniRighe || {}).map(([oldId, newId]) => [String(newId), String(oldId)]));

    const aggiunte = [];
    const rimosse = [];
    const riattivate = [];
    const spente = [];
    const nascoste = [];
    const righeCambiate = [];

    for (const [oldId, newId] of Object.entries(migrazioniRighe || {})) {
        const v = mapVecchie.get(String(oldId));
        const n = mapNuove.get(String(newId));
        if (!v || !n) continue;
        const motivo = motivi[oldId] || 'riconciliata';
        righeCambiate.push({
            rowId: String(newId),
            oldRowId: String(oldId),
            nome: n.nome || v.nome || '',
            azione: 'rigenerata',
            motivo
        });
        if (n.nascosta) {
            nascoste.push({ rowId: String(newId), nome: n.nome || v.nome || '', motivo });
            continue;
        }
        const statoPrima = v.stato === 'spenta' ? 'spenta' : 'accesa';
        const statoDopo = n.stato === 'spenta' ? 'spenta' : 'accesa';
        if (statoPrima === 'spenta' && statoDopo === 'accesa') {
            riattivate.push({ rowId: String(newId), nome: n.nome || v.nome || '', motivo });
        } else if (statoPrima === 'accesa' && statoDopo === 'spenta') {
            spente.push({ rowId: String(newId), nome: n.nome || v.nome || '', motivo });
        }
    }

    for (const n of nuove) {
        const id = String(n.rowId);
        if (migTarget.has(id)) continue;
        if (n.nascosta) {
            nascoste.push({ rowId: id, nome: n.nome || '' });
            continue;
        }
        const v = mapVecchie.get(id);
        if (!v) {
            aggiunte.push({ rowId: id, nome: n.nome || '' });
        } else {
            const statoPrima = v.stato === 'spenta' ? 'spenta' : 'accesa';
            const statoDopo = n.stato === 'spenta' ? 'spenta' : 'accesa';
            if (statoPrima === 'spenta' && statoDopo === 'accesa') {
                riattivate.push({ rowId: id, nome: n.nome || '' });
            } else if (statoPrima === 'accesa' && statoDopo === 'spenta') {
                spente.push({ rowId: id, nome: n.nome || '' });
            }
        }
    }

    for (const v of vecchie) {
        const id = String(v.rowId);
        if (migSource.has(id) || mapNuove.has(id)) continue;
        rimosse.push({ rowId: id, nome: v.nome || '' });
    }

    return {
        righeMotore: { aggiunte, rimosse, riattivate, spente, nascoste },
        righeCambiate
    };
}

/**
 * Rileva le operazioni della cura che citano una riga del motore scomparsa senza
 * essere riconciliata, così `POST /compile` non le ignora in silenzio.
 * `riga.togli` su una riga motore scomparsa è idempotente e non viene segnalata come errore.
 */
function trovaRigheMotoreNonRispettate(operazioni, righeVecchie, righeNuove, migrazioniRighe = {}) {
    const mapVecchie = new Map((Array.isArray(righeVecchie) ? righeVecchie : [])
        .filter(r => r && r.rowId)
        .map(r => [String(r.rowId), r]));
    const presentiNuove = new Set((Array.isArray(righeNuove) ? righeNuove : [])
        .filter(r => r && r.rowId)
        .map(r => String(r.rowId)));
    const migrate = new Set(Object.keys(migrazioniRighe || {}));

    const opsPerRiga = new Map();
    const registra = (id, op) => {
        if (typeof id !== 'string' || !id) return;
        if (id.startsWith('r_')) return;
        const vecchia = mapVecchie.get(id);
        if (vecchia && vecchia.origine === 'agente') return;
        if (presentiNuove.has(id) || migrate.has(id)) return;
        let list = opsPerRiga.get(id);
        if (!list) { list = []; opsPerRiga.set(id, list); }
        list.push(op);
    };

    for (const op of Array.isArray(operazioni) ? operazioni : []) {
        if (!op || typeof op !== 'object') continue;
        if (op.op === 'riga.aggiungi' || op.op === 'cura.svuota') continue;
        registra(op.rowId, op);
        registra(op.da, op);
        registra(op.a, op);
        if (Array.isArray(op.righe)) op.righe.forEach(id => registra(String(id), op));
        if (Array.isArray(op.ids)) op.ids.forEach(id => registra(String(id), op));
    }

    const nonRispettate = [];
    for (const [rowId, ops] of opsPerRiga.entries()) {
        // Se l'operazione è solo `riga.togli` o `riga.nascondi` e la riga è sparita, è già idempotente.
        if (ops.every(o => o.op === 'riga.togli' || o.op === 'riga.nascondi')) continue;
        const vecchia = mapVecchie.get(rowId);
        const opRinomina = ops.find(o => o.op === 'riga.rinomina');
        const opStato = [...ops].reverse().find(o => o.op === 'riga.stato');
        let statoRichiesto = null;
        if (opStato) {
            statoRichiesto = opStato.acceso ? 'accesa' : 'spenta';
        } else if (ops.some(o => o.op === 'riga.togli')) {
            statoRichiesto = 'spenta';
        }
        nonRispettate.push({
            rowId,
            nome: vecchia?.nome || opRinomina?.nome || null,
            statoRichiesto,
            esito: 'scomparsa_non_riconciliata'
        });
    }
    return nonRispettate;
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
 * Normalizza le metriche di una riga per le letture: se la home è vecchia e non ha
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
    riconciliaRigheDettaglio,
    migraOperazioni,
    trovaRigheOrfane,
    calcolaDiffRigheMotore,
    trovaRigheMotoreNonRispettate,
    rigaPubblica
};
