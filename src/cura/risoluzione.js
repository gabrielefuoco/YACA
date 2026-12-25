/**
 * src/cura/risoluzione.js
 *
 * Dalla cura (lista chiusa di operazioni) ai GRUPPI DICHIARATI per il motore (ticket 10/12)
 * e alle modifiche da applicare alle righe che il motore restituisce.
 *
 * Perché una funzione pura: la stessa risoluzione serve a validare un PUT /cure (senza
 * chiamare il motore) e a compilare (con i semi dell'istantanea viva). Se fossero due
 * implementazioni, la cura accettata in scrittura potrebbe non essere quella compilata.
 *
 * Regola del «modifica, non sostituisce»: le righe del motore restano come sono; la cura
 * ne cambia nome/stato, oppure le tocca con una macro. Le righe dell'agente esistono solo
 * se la cura le dichiara (`riga.aggiungi`): PUT /cure sostituisce le istruzioni, e chi vuole
 * tenere una riga aggiunta la riporta (GET /cure la restituisce già con il suo rowId).
 */
const crypto = require('crypto');
const { LIMITI } = require('./limiti');
const { richiestaNonValida } = require('./errori');
const { chiaveDaMedium, eChiaveTipizzata, mediumDaChiave, tmdbIdDaChiave } = require('./semi');

function eRigaAgente(riga) {
    return riga?.origine === 'agente';
}

function risolviChiaveSeme(semeGrezzo, mappaSemi, chiaviNumeriche, mediumFallback = 'movie') {
    if (eChiaveTipizzata(semeGrezzo)) {
        return semeGrezzo;
    }
    const id = Number(semeGrezzo);
    if (chiaviNumeriche && chiaviNumeriche.has(id)) {
        return chiaviNumeriche.get(id);
    }
    if (mappaSemi) {
        const candidate = [];
        for (const [chiave, voce] of mappaSemi.entries()) {
            if (Number(voce?.tmdbId) === id && eChiaveTipizzata(chiave)) {
                candidate.push(chiave);
            }
        }
        if (candidate.length === 1) return candidate[0];
        if (candidate.length > 1) {
            candidate.sort();
            throw richiestaNonValida(
                `Seme ambiguo: ${id} è sia ${candidate[0]} sia ${candidate[1]}; usa la chiave tipizzata (${candidate[1]}).`
            );
        }
    }
    return chiaveDaMedium(mediumFallback, id);
}

function rigaBaseDaSnapshot(riga, mappaSemi, chiaviNumeriche) {
    const rowId = String(riga.rowId);
    // Identità interna = chiave canonica (`movie:<id>`/`tv:<id>`), valore = tmdbId numerico.
    const semi = new Map();
    const listaSemi = Array.isArray(riga.semi) ? riga.semi : [];
    const listaChiavi = Array.isArray(riga.semiChiavi) ? riga.semiChiavi : [];
    for (let i = 0; i < listaSemi.length; i += 1) {
        const id = Number(listaSemi[i]);
        if (!Number.isFinite(id) || id <= 0) continue;
        const chiave = listaChiavi[i] || risolviChiaveSeme(id, mappaSemi, chiaviNumeriche, riga.medium);
        semi.set(chiave, id);
    }
    return {
        rowId,
        nome: riga.nome || '',
        origine: riga.origine || (rowId.startsWith('r_') ? 'agente' : 'motore'),
        stato: riga.stato === 'spenta' ? 'spenta' : 'accesa',
        nascosta: Boolean(riga.nascosta),
        semi,
        dichiarata: false
    };
}

/**
 * Calcola l'id stabile `r_s<sha1(10)>` di una riga separata.
 * - Soli semi numerici: formula legacy invariata (nessun id storico cambia).
 * - Almeno un seme tipizzato: hash sulle chiavi canoniche ordinate con prefisso `v2|`.
 */
function idSepara(op, chiaviCanoniche = null) {
    const lista = Array.isArray(op?.semi) ? op.semi : [];
    const haTipizzato = lista.some(eChiaveTipizzata);
    let impronta;
    if (haTipizzato) {
        const chiavi = Array.isArray(chiaviCanoniche) && chiaviCanoniche.length === lista.length
            ? chiaviCanoniche
            : lista.map(s => (eChiaveTipizzata(s) ? s : chiaveDaMedium('movie', Number(s))));
        impronta = `v2|${op.rowId}|${op.nome}|${[...chiavi].sort().join(',')}`;
    } else {
        impronta = `${op.rowId}|${op.nome}|${[...lista].map(Number).sort((a, b) => a - b).join(',')}`;
    }
    return `r_s${crypto.createHash('sha1').update(impronta).digest('hex').slice(0, 10)}`;
}

/**
 * Risolve le operazioni sulle righe dell'istantanea viva.
 *
 * @param {{operazioni: Array<object>, righeVive: Array<object>,
 *   mappaSemi: Map<string, object>, chiaviNumeriche?: Map<number, string>}} input
 * @returns {{svuota: boolean, gruppi: Array<object>, rinomina: Map, stato: Map,
 *   rimosse: Set, ordine: Array<string>, origini: Map, righeIds: Array<string>,
 *   numeroRighe: number, righe: Map}}
 */
function estraiSemiMotoreAccettati(operazioni) {
    const aggiungi = new Map();
    const togli = new Map();
    for (const op of Array.isArray(operazioni) ? operazioni : []) {
        if (!op || op.op !== 'riga.semiMotore' || !op.rowId) continue;
        const id = String(op.rowId);
        if (Array.isArray(op.aggiungi) && op.aggiungi.length > 0) {
            let s = aggiungi.get(id);
            if (!s) { s = new Set(); aggiungi.set(id, s); }
            for (const k of op.aggiungi) if (typeof k === 'string') s.add(k);
        }
        if (Array.isArray(op.togli) && op.togli.length > 0) {
            let s = togli.get(id);
            if (!s) { s = new Set(); togli.set(id, s); }
            for (const k of op.togli) if (typeof k === 'string') s.add(k);
        }
    }
    return { aggiungi, togli };
}

function risolviCura({
    operazioni = [],
    righeVive = [],
    mappaSemi = new Map(),
    chiaviNumeriche = null,
    idempotenteSemiMotore = false,
    semiMotoreGiaAccettati = null
} = {}) {
    const ops = Array.isArray(operazioni) ? operazioni : [];
    if (ops.some(o => o.op === 'cura.svuota')) {
        return {
            svuota: true,
            gruppi: [],
            rinomina: new Map(),
            stato: new Map(),
            rimosse: new Set(),
            nascoste: new Set(),
            ordine: [],
            origini: new Map(),
            righeIds: [],
            numeroRighe: 0,
            righe: new Map()
        };
    }

    // Base: le righe del MOTORE dell'istantanea viva, più le righe dell'agente che la cura
    // corrente nomina (per rinominarle, spegnerle, spostarne i semi o toglierle). Una riga
    // dell'agente che la cura non nomina non fa parte delle istruzioni nuove: PUT /cure
    // sostituisce la cura, e `riga.aggiungi` è il modo per dichiararla di nuovo.
    const rowIdAggiunti = new Set(ops
        .filter(o => o.op === 'riga.aggiungi')
        .map(o => String(o.rowId)));
    const rowIdReferenziati = new Set();
    for (const o of ops) {
        if (o.op === 'riga.aggiungi') continue;
        if (o.rowId !== undefined) rowIdReferenziati.add(String(o.rowId));
        if (o.da !== undefined) rowIdReferenziati.add(String(o.da));
        if (o.a !== undefined) rowIdReferenziati.add(String(o.a));
        if (Array.isArray(o.righe)) o.righe.forEach(id => rowIdReferenziati.add(String(id)));
        if (Array.isArray(o.ids)) o.ids.forEach(id => rowIdReferenziati.add(String(id)));
    }
    const righe = new Map();
    for (const riga of Array.isArray(righeVive) ? righeVive : []) {
        if (!riga || riga.rowId === undefined || riga.rowId === null) continue;
        const base = rigaBaseDaSnapshot(riga, mappaSemi, chiaviNumeriche);
        if (eRigaAgente(base)) {
            if (rowIdAggiunti.has(base.rowId) || !rowIdReferenziati.has(base.rowId)) continue;
            base.dichiarata = true;
        }
        righe.set(base.rowId, base);
    }

    // Prima tutte le `riga.aggiungi`: l'ordine nella lista non deve rendere invalido un
    // riferimento a una riga aggiunta dalla stessa cura.
    for (const op of ops) {
        if (op.op !== 'riga.aggiungi') continue;
        const rowId = String(op.rowId);
        const semi = new Map();
        for (const semeGrezzo of op.semi || []) {
            const chiave = risolviChiaveSeme(semeGrezzo, mappaSemi, chiaviNumeriche);
            if (semi.has(chiave)) {
                throw richiestaNonValida(`Il campo semi contiene il seme duplicato ${chiave}.`);
            }
            semi.set(chiave, tmdbIdDaChiave(chiave));
        }
        if (righe.has(rowId)) {
            throw richiestaNonValida(`La riga ${rowId} esiste già: non si può aggiungere due volte.`);
        }
        righe.set(rowId, {
            rowId,
            nome: op.nome,
            origine: 'agente',
            semi,
            dichiarata: true
        });
    }

    const rinomina = new Map();
    const stato = new Map();
    const rimosse = new Set();
    const nascoste = new Set();
    const ordine = [];

    const prendiRiga = (rowId, op) => {
        const riga = righe.get(String(rowId));
        if (!riga) {
            throw richiestaNonValida(
                `Riga sconosciuta per ${op.op}: ${rowId}. Rileggi GET /rows e riprova.`
            );
        }
        return riga;
    };

    for (const op of ops) {
        switch (op.op) {
            case 'riga.aggiungi':
                break; // già fatto nel primo passaggio
            case 'riga.rinomina': {
                const riga = prendiRiga(op.rowId, op);
                riga.nome = op.nome;
                rinomina.set(riga.rowId, op.nome);
                break;
            }
            case 'riga.stato': {
                const riga = prendiRiga(op.rowId, op);
                stato.set(riga.rowId, Boolean(op.acceso));
                break;
            }
            case 'riga.ordina': {
                for (const id of op.ids) prendiRiga(id, op);
                ordine.length = 0;
                ordine.push(...op.ids);
                break;
            }
            case 'riga.togli': {
                const riga = prendiRiga(op.rowId, op);
                if (eRigaAgente(riga)) {
                    righe.delete(riga.rowId);
                    rimosse.add(riga.rowId);
                } else {
                    // Una riga del motore non si cancella: si spegne.
                    stato.set(riga.rowId, false);
                }
                break;
            }
            case 'riga.nascondi': {
                const riga = prendiRiga(op.rowId, op);
                if (eRigaAgente(riga)) {
                    throw richiestaNonValida(
                        `\`riga.nascondi\` vale solo per righe del motore: ${riga.rowId} è dell'agente. Usa \`riga.togli\`.`
                    );
                }
                const statoEffettivo = stato.has(riga.rowId)
                    ? (stato.get(riga.rowId) ? 'accesa' : 'spenta')
                    : (riga.stato === 'spenta' ? 'spenta' : 'accesa');
                if (op.nascosto !== false) {
                    if (statoEffettivo !== 'spenta') {
                        throw richiestaNonValida(
                            `La riga del motore ${riga.rowId} è accesa: spegnila prima con \`riga.stato\` ({ rowId: "${riga.rowId}", acceso: false }) prima di nasconderla.`
                        );
                    }
                    nascoste.add(riga.rowId);
                } else {
                    nascoste.delete(riga.rowId);
                }
                break;
            }
            case 'riga.semi': {
                const riga = prendiRiga(op.rowId, op);
                if (!eRigaAgente(riga)) {
                    throw richiestaNonValida(`\`riga.semi\` tocca solo righe dell'agente: ${riga.rowId} è del motore.`);
                }
                const vistiAggiungi = new Set();
                for (const semeGrezzo of op.aggiungi || []) {
                    const chiave = risolviChiaveSeme(semeGrezzo, mappaSemi, chiaviNumeriche);
                    if (vistiAggiungi.has(chiave)) {
                        throw richiestaNonValida(`Il campo aggiungi contiene il seme duplicato ${chiave}.`);
                    }
                    vistiAggiungi.add(chiave);
                    if (riga.semi.has(chiave)) {
                        throw richiestaNonValida(`Il seme ${chiave} è già nella riga ${riga.rowId}.`);
                    }
                    riga.semi.set(chiave, tmdbIdDaChiave(chiave));
                }
                const vistiTogli = new Set();
                for (const semeGrezzo of op.togli || []) {
                    const chiave = risolviChiaveSeme(semeGrezzo, mappaSemi, chiaviNumeriche);
                    if (vistiTogli.has(chiave)) {
                        throw richiestaNonValida(`Il campo togli contiene il seme duplicato ${chiave}.`);
                    }
                    vistiTogli.add(chiave);
                    if (!riga.semi.has(chiave)) {
                        throw richiestaNonValida(`Il seme ${chiave} non è nella riga ${riga.rowId}.`);
                    }
                    riga.semi.delete(chiave);
                }
                if (riga.semi.size === 0) {
                    throw richiestaNonValida(`La riga ${riga.rowId} resterebbe senza semi.`);
                }
                riga.dichiarata = true;
                break;
            }
            case 'riga.semiMotore': {
                const riga = prendiRiga(op.rowId, op);
                if (eRigaAgente(riga)) {
                    throw richiestaNonValida(
                        `\`riga.semiMotore\` tocca solo righe del motore: ${riga.rowId} è dell'agente. Usa \`riga.semi\`.`
                    );
                }
                const vistiAggiungi = new Set();
                for (const semeGrezzo of op.aggiungi || []) {
                    const chiave = risolviChiaveSeme(semeGrezzo, mappaSemi, chiaviNumeriche);
                    if (vistiAggiungi.has(chiave)) {
                        throw richiestaNonValida(`Il campo aggiungi contiene il seme duplicato ${chiave}.`);
                    }
                    vistiAggiungi.add(chiave);
                    if (riga.semi.has(chiave)) {
                        // In ricompilazione idempotente o se già accettato nella cura salvata,
                        // il seme aggiunto dal turno precedente può essere già nella riga viva.
                        const giaAccettato = Boolean(
                            semiMotoreGiaAccettati?.aggiungi?.get(riga.rowId)?.has(chiave)
                        );
                        if (idempotenteSemiMotore || giaAccettato) continue;
                        throw richiestaNonValida(`Il seme ${chiave} è già nella riga ${riga.rowId}.`);
                    }
                    riga.semi.set(chiave, tmdbIdDaChiave(chiave));
                }
                const vistiTogli = new Set();
                for (const semeGrezzo of op.togli || []) {
                    const chiave = risolviChiaveSeme(semeGrezzo, mappaSemi, chiaviNumeriche);
                    if (vistiTogli.has(chiave)) {
                        throw richiestaNonValida(`Il campo togli contiene il seme duplicato ${chiave}.`);
                    }
                    vistiTogli.add(chiave);
                    if (!riga.semi.has(chiave)) {
                        const giaAccettato = Boolean(
                            semiMotoreGiaAccettati?.togli?.get(riga.rowId)?.has(chiave)
                        );
                        if (idempotenteSemiMotore || giaAccettato) continue;
                        throw richiestaNonValida(`Il seme ${chiave} non è nella riga ${riga.rowId}.`);
                    }
                    riga.semi.delete(chiave);
                }
                if (riga.semi.size === 0) {
                    throw richiestaNonValida(`La riga ${riga.rowId} resterebbe senza semi.`);
                }
                // La riga resta del motore (`origine: 'motore'`), ma viene dichiarata come
                // gruppo al motore affinché usi il nuovo insieme di semi.
                riga.dichiarata = true;
                break;
            }
            case 'riga.sposta': {
                const da = prendiRiga(op.da, op);
                const a = prendiRiga(op.a, op);
                const chiave = risolviChiaveSeme(op.seme, mappaSemi, chiaviNumeriche);
                if (!da.semi.has(chiave)) {
                    throw richiestaNonValida(`Il seme ${chiave} non è nella riga di partenza ${da.rowId}.`);
                }
                if (a.semi.has(chiave)) {
                    throw richiestaNonValida(`Il seme ${chiave} è già nella riga di arrivo ${a.rowId}.`);
                }
                const id = da.semi.get(chiave);
                da.semi.delete(chiave);
                if (da.semi.size === 0) {
                    throw richiestaNonValida(`La riga di partenza ${da.rowId} resterebbe senza semi.`);
                }
                a.semi.set(chiave, id);
                da.dichiarata = true;
                a.dichiarata = true;
                break;
            }
            case 'riga.unisci': {
                const prima = prendiRiga(op.righe[0], op);
                const seconda = prendiRiga(op.righe[1], op);
                for (const [chiave, id] of seconda.semi.entries()) {
                    prima.semi.set(chiave, id);
                }
                prima.nome = op.nome;
                prima.dichiarata = true;
                rinomina.set(prima.rowId, op.nome);
                righe.delete(seconda.rowId);
                rimosse.add(seconda.rowId);
                break;
            }
            case 'riga.separa': {
                const riga = prendiRiga(op.rowId, op);
                const chiaviNuove = [];
                const visti = new Set();
                for (const semeGrezzo of op.semi || []) {
                    const chiave = risolviChiaveSeme(semeGrezzo, mappaSemi, chiaviNumeriche);
                    if (visti.has(chiave)) {
                        throw richiestaNonValida(`Il campo semi contiene il seme duplicato ${chiave}.`);
                    }
                    visti.add(chiave);
                    if (!riga.semi.has(chiave)) {
                        throw richiestaNonValida(`Il seme ${chiave} non è nella riga da separare ${riga.rowId}.`);
                    }
                    chiaviNuove.push(chiave);
                }
                if (chiaviNuove.length >= riga.semi.size) {
                    throw richiestaNonValida(`La riga da separare ${riga.rowId} resterebbe senza semi.`);
                }
                const nuovoId = idSepara(op, chiaviNuove);
                if (righe.has(nuovoId)) {
                    throw richiestaNonValida(`La riga separata ${nuovoId} esiste già.`);
                }
                const semiNuova = new Map();
                for (const chiave of chiaviNuove) {
                    semiNuova.set(chiave, riga.semi.get(chiave));
                    riga.semi.delete(chiave);
                }
                riga.dichiarata = true;
                righe.set(nuovoId, {
                    rowId: nuovoId,
                    nome: op.nome,
                    origine: 'agente',
                    semi: semiNuova,
                    dichiarata: true
                });
                break;
            }
            default:
                throw richiestaNonValida(`Operazione sconosciuta: ${op.op}.`);
        }
    }

    for (const riga of righe.values()) {
        if (!riga.dichiarata) continue;
        if (riga.semi.size === 0) {
            throw richiestaNonValida(`La riga dichiarata ${riga.rowId} non ha semi.`);
        }
        if (riga.semi.size > LIMITI.SEMI_PER_RIGA_MAX) {
            throw richiestaNonValida(
                `La riga ${riga.rowId} supera il limite di ${LIMITI.SEMI_PER_RIGA_MAX} semi per riga.`
            );
        }
    }

    // I gruppi dichiarati: prima quelli che l'ordine esplicito nomina, poi gli altri.
    const dichiarate = [...righe.values()].filter(r => r.dichiarata && !rimosse.has(r.rowId));
    const ordinate = [];
    const usate = new Set();
    for (const id of ordine) {
        const riga = dichiarate.find(r => r.rowId === id);
        if (riga && !usate.has(riga.rowId)) {
            ordinate.push(riga);
            usate.add(riga.rowId);
        }
    }
    for (const riga of dichiarate) {
        if (!usate.has(riga.rowId)) ordinate.push(riga);
    }

    const gruppi = ordinate.map(riga => ({
        riga: riga.rowId,
        nome: riga.nome,
        semi: [...riga.semi.keys()],
        semiTmdb: [...riga.semi.values()],
        origine: riga.origine
    }));

    // Un seme in due righe dichiarate è un errore: il motore lo rifiuterebbe, e la cura
    // deve dirlo prima (ticket 12 §3).
    const dove = new Map();
    for (const gruppo of gruppi) {
        for (const chiave of gruppo.semi) {
            if (dove.has(chiave)) {
                throw richiestaNonValida(
                    `Il seme ${chiave} compare in due righe dichiarate: ${dove.get(chiave)} e ${gruppo.riga}.`
                );
            }
            dove.set(chiave, gruppo.riga);
        }
    }

    const origini = new Map();
    for (const riga of righe.values()) origini.set(riga.rowId, riga.origine);

    return {
        svuota: false,
        gruppi,
        rinomina,
        stato,
        rimosse,
        nascoste,
        ordine,
        origini,
        righeIds: [...righe.keys()],
        numeroRighe: righe.size,
        righe
    };
}

/**
 * I tetti che dipendono dalla risoluzione (non dalla singola operazione): righe totali
 * del profilo e semi per riga dopo un merge. Oltre ⇒ `richiesta_non_valida`, nessuna scrittura.
 */
function validaRisultatoRisoluzione(risolto) {
    if (!risolto || risolto.svuota) return;
    if (risolto.numeroRighe > LIMITI.RIGHE_PER_PROFILO) {
        throw richiestaNonValida(
            `Troppe righe: il limite è ${LIMITI.RIGHE_PER_PROFILO} righe per profilo ` +
            `(la cura ne dichiara ${risolto.numeroRighe}).`
        );
    }
    for (const riga of risolto.righe.values()) {
        if (riga.semi.size > LIMITI.SEMI_PER_RIGA_MAX) {
            throw richiestaNonValida(
                `La riga ${riga.rowId} supera il limite di ${LIMITI.SEMI_PER_RIGA_MAX} semi per riga.`
            );
        }
    }
}

module.exports = {
    risolviCura,
    validaRisultatoRisoluzione,
    estraiSemiMotoreAccettati,
    idSepara,
    mediumDaChiave
};
