/**
 * src/cura/cura.js
 *
 * Leggere e scrivere la cura (ticket 13).
 *
 * Perché scrivere la cura NON tocca la home: la cura sono istruzioni, non un'azione. Qui
 * non si chiama il motore e non si scrive la home compilata; l'unica lettura esterna è
 * l'indice per verificare che i semi nominati esistano (e la home corrente per sapere
 * quali righe del motore la cura può nominare). La compilazione è un atto separato.
 */
const Cura = require('./models/Cura');
const HomeCompilata = require('./models/HomeCompilata');
const { risolviProfiloDiAccount } = require('./contesto');
const {
    validaOperazioniStruttura,
    raccogliSemiDalleOperazioni,
    compattaOperazioniInLettura
} = require('./operazioni');
const {
    raccoltaSemi,
    risolviRiferimentiSemi,
    mappaSemiDaRighe,
    chiaveDaMedium,
    semiRimozioneTollerati
} = require('./semi');
const {
    risolviCura,
    validaRisultatoRisoluzione,
    estraiSemiMotoreAccettati
} = require('./risoluzione');
const { conflittoVersione, richiestaNonValida } = require('./errori');
const { isoData, versioniDi } = require('./versioni');
const { bumpEpochLetture } = require('../cache/epochLetture');

async function leggiViva(owner, profilo) {
    const doc = await HomeCompilata.findOne({ owner, profilo }).lean();
    return doc && doc.compilataIl ? doc : null;
}

async function leggiCuraDoc(owner, profilo) {
    return Cura.findOne({ owner, profilo }).lean();
}

/**
 * Assorbe le operazioni ridondanti della cura (handoff v8 §6):
 *  - `riga.nascondi { nascosto: true }` implica la riga spenta: se la riga della home
 *    corrente è già spenta, la `riga.stato acceso: false` per lo stesso rowId è ridondante
 *    e si toglie (se la riga è ancora accesa si tiene: la serve alla validazione «spegni
 *    prima con riga.stato»);
 *  - `riga.nascondi { nascosto: false }` (ripristino) è l'assenza dell'op: si toglie.
 */
function compattaOperazioniRidondanti(operazioni = [], righeVive = []) {
    if (!Array.isArray(operazioni) || operazioni.length === 0) return Array.isArray(operazioni) ? operazioni : [];
    const ultimoNascondi = new Map();
    for (const op of operazioni) {
        if (op && op.op === 'riga.nascondi' && typeof op.rowId === 'string') {
            ultimoNascondi.set(op.rowId, op.nascosto !== false);
        }
    }
    const nascosti = new Set([...ultimoNascondi.entries()].filter(([, v]) => v).map(([k]) => k));
    const spenteInHome = new Set((Array.isArray(righeVive) ? righeVive : [])
        .filter(r => r && r.stato === 'spenta')
        .map(r => String(r.rowId)));
    return operazioni.filter(op => {
        if (!op || typeof op !== 'object') return true;
        if (op.op === 'riga.nascondi' && op.nascosto === false) return false;
        if (op.op === 'riga.stato' && op.acceso === false && nascosti.has(op.rowId) && spenteInHome.has(String(op.rowId))) return false;
        return true;
    });
}

const STORICO_MAX_VOCI = 50;
const ORIGINI_AMMESSE = new Set(['agente', 'pannello', 'migrazione', 'sistema']);

function normalizzaOrigine(origine) {
    return typeof origine === 'string' && ORIGINI_AMMESSE.has(origine) ? origine : 'agente';
}

/**
 * Conta quante operazioni differiscono tra la lista precedente e la nuova (differenza
 * simmetrica su multiset canonicalizzato).
 */
function contaOperazioniCambiate(vecchie, nuove) {
    const conta = (lista) => {
        const mappa = new Map();
        for (const op of Array.isArray(lista) ? lista : []) {
            const k = JSON.stringify(op);
            mappa.set(k, (mappa.get(k) || 0) + 1);
        }
        return mappa;
    };
    const m1 = conta(vecchie);
    const m2 = conta(nuove);
    const chiavi = new Set([...m1.keys(), ...m2.keys()]);
    let diff = 0;
    for (const k of chiavi) {
        diff += Math.abs((m1.get(k) || 0) - (m2.get(k) || 0));
    }
    return diff;
}

function formattaMigrazione(doc) {
    if (!doc?.migrazione || typeof doc.migrazione !== 'object') return null;
    return {
        il: isoData(doc.migrazione.il),
        da: Number(doc.migrazione.da) || 0,
        a: Number(doc.migrazione.a) || 0
    };
}

function formattaUltimaScrittura(doc) {
    if (!doc?.ultimaScrittura || typeof doc.ultimaScrittura !== 'object') return null;
    return {
        origine: doc.ultimaScrittura.origine || 'sistema',
        il: isoData(doc.ultimaScrittura.il)
    };
}

function costruisciDettagliConflitto(doc) {
    const versioneAttuale = Number(doc?.versione) || 0;
    const storico = Array.isArray(doc?.storico) ? doc.storico : [];
    const ultimaVoce = storico.length > 0 ? storico[storico.length - 1] : null;
    const origine = ultimaVoce?.origine
        || doc?.ultimaScrittura?.origine
        || (doc?.migrazione ? 'migrazione' : 'sistema');
    const soloId = ultimaVoce ? Boolean(ultimaVoce.soloId) : false;
    return {
        versioneAttuale,
        origine,
        aggiornataIl: doc ? isoData(doc.aggiornataIl) : null,
        soloId,
        operazioniCambiate: !soloId
    };
}

function formattaRispostaCura({ doc, viva, profilo, operazioniFallback = [], versioneFallback = 0, aggiornataFallback = null }) {
    return {
        versioni: versioniDi({ living: viva }),
        profileId: profilo.id,
        versione: doc ? Number(doc.versione) || 0 : versioneFallback,
        migrazione: formattaMigrazione(doc),
        ultimaScrittura: formattaUltimaScrittura(doc),
        operazioni: doc && Array.isArray(doc.operazioni)
            ? compattaOperazioniInLettura(doc.operazioni)
            : compattaOperazioniInLettura(operazioniFallback),
        aggiornataIl: doc ? isoData(doc.aggiornataIl) : (aggiornataFallback ? isoData(aggiornataFallback) : null)
    };
}

/**
 * Valida `expectedVersion` (intero >= 0 se presente) e restituisce `null` se omesso.
 */
function parseExpectedVersion(expectedVersion) {
    if (expectedVersion === undefined || expectedVersion === null) return null;
    if (typeof expectedVersion !== 'number' || !Number.isInteger(expectedVersion) || expectedVersion < 0) {
        throw richiestaNonValida('Il campo `expectedVersion` deve essere un intero non negativo.');
    }
    return expectedVersion;
}

/**
 * Applica un delta `{ aggiungi?, aggiorna?, rimuovi?, ordina? }` a una copia delle
 * operazioni correnti della cura.
 */
function applicaDeltaOperazioni(correnti, { aggiungi, aggiorna, rimuovi, ordina } = {}) {
    const prossime = (Array.isArray(correnti) ? correnti : []).map(o => (
        o && typeof o === 'object' ? JSON.parse(JSON.stringify(o)) : o
    ));

    if (rimuovi !== undefined) {
        if (!Array.isArray(rimuovi)) {
            throw richiestaNonValida('Il campo `rimuovi` deve essere una lista di `{ op, rowId }`.');
        }
        for (const voce of rimuovi) {
            if (!voce || typeof voce !== 'object' || typeof voce.op !== 'string' || !voce.op.trim()) {
                throw richiestaNonValida('Ogni elemento di `rimuovi` deve specificare il campo `op`.');
            }
            const opNome = voce.op.trim();
            if (opNome === 'riga.ordina') {
                for (let i = prossime.length - 1; i >= 0; i -= 1) {
                    if (prossime[i]?.op === 'riga.ordina') prossime.splice(i, 1);
                }
                continue;
            }
            if (typeof voce.rowId !== 'string' || !voce.rowId.trim()) {
                throw richiestaNonValida(`Per rimuovere \`${opNome}\` serve il campo \`rowId\`.`);
            }
            const targetId = voce.rowId.trim();
            for (let i = prossime.length - 1; i >= 0; i -= 1) {
                const cur = prossime[i];
                if (cur && cur.op === opNome && String(cur.rowId) === targetId) {
                    prossime.splice(i, 1);
                }
            }
        }
    }

    if (aggiorna !== undefined) {
        if (!Array.isArray(aggiorna)) {
            throw richiestaNonValida('Il campo `aggiorna` deve essere una lista di operazioni.');
        }
        for (const op of aggiorna) {
            if (!op || typeof op !== 'object' || typeof op.op !== 'string') {
                throw richiestaNonValida('Ogni elemento di `aggiorna` deve essere un\'operazione valida.');
            }
            let idx = -1;
            if (op.op === 'riga.ordina') {
                idx = prossime.findIndex(cur => cur && cur.op === 'riga.ordina');
            } else if (op.rowId !== undefined && op.rowId !== null) {
                const targetId = String(op.rowId).trim();
                idx = prossime.findIndex(cur => cur && cur.op === op.op && String(cur.rowId) === targetId);
            } else if (op.op === 'riga.sposta') {
                idx = prossime.findIndex(cur => cur && cur.op === 'riga.sposta' && cur.seme === op.seme && String(cur.da) === String(op.da));
            } else if (op.op === 'riga.unisci') {
                const key = JSON.stringify(op.righe);
                idx = prossime.findIndex(cur => cur && cur.op === 'riga.unisci' && JSON.stringify(cur.righe) === key);
            }
            if (idx >= 0) {
                prossime[idx] = op;
            } else {
                prossime.push(op);
            }
        }
    }

    if (aggiungi !== undefined) {
        if (!Array.isArray(aggiungi)) {
            throw richiestaNonValida('Il campo `aggiungi` deve essere una lista di operazioni.');
        }
        for (const op of aggiungi) {
            prossime.push(op);
        }
    }

    if (ordina !== undefined && ordina !== null) {
        if (!Array.isArray(ordina)) {
            throw richiestaNonValida('Il campo `ordina` deve essere una lista di id di riga.');
        }
        const opOrdina = { op: 'riga.ordina', ids: ordina };
        const idx = prossime.findIndex(cur => cur && cur.op === 'riga.ordina');
        if (idx >= 0) prossime[idx] = opOrdina;
        else prossime.push(opOrdina);
    }

    return prossime;
}

/**
 * Validazione semantica e salvataggio atomico condivisi fra `PUT /cure` e `PATCH /cure`.
 */
async function validaESalvaCura({ userId, profilo, esistente, viva, operazioniNormalizzate, attesa, origine }) {
    const versioneAttuale = Number(esistente?.versione) || 0;
    const origineNorm = normalizzaOrigine(origine);

    // I semi già noti del profilo (istantanea viva + cronologia) determinano il medium di
    // un tmdbId numerico; quelli espliciti vanno comunque verificati contro l'indice.
    const chiaviProfilo = mappaSemiDaRighe(viva?.righe || []);
    const raccolta = await raccoltaSemi({ userId, profilo });
    for (const voce of raccolta.values()) {
        const chiave = voce.chiave || chiaveDaMedium(voce.medium, voce.tmdbId);
        if (!chiaviProfilo.has(chiave)) {
            chiaviProfilo.set(chiave, {
                tmdbId: voce.tmdbId,
                medium: voce.medium,
                key: chiave
            });
        }
    }
    const espliciti = raccogliSemiDalleOperazioni(operazioniNormalizzate);
    const semiTollerati = semiRimozioneTollerati(operazioniNormalizzate, viva?.righe || []);
    const { mappa: daIndice, chiaviNumeriche } = await risolviRiferimentiSemi(
        espliciti,
        chiaviProfilo,
        { semiTollerati }
    );
    const mappaSemi = new Map(chiaviProfilo);
    for (const [chiave, voce] of daIndice) mappaSemi.set(chiave, voce);

    // La stessa risoluzione della compilazione: se qui non regge, la cura non si scrive.
    // Per `riga.semiMotore`, una voce già accettata nella cura esistente si ri-valida
    // in modo idempotente (evita falsi 400 dopo che la compilazione ha applicato la modifica).
    const semiMotoreGiaAccettati = estraiSemiMotoreAccettati(esistente?.operazioni || []);
    const risolto = risolviCura({
        operazioni: operazioniNormalizzate,
        righeVive: viva?.righe || [],
        mappaSemi,
        chiaviNumeriche,
        semiMotoreGiaAccettati
    });
    validaRisultatoRisoluzione(risolto);

    const aggiornataIl = new Date();
    const nascoste = risolto?.nascoste ? [...risolto.nascoste] : [];
    // Operazioni ridondanti assorbite prima di salvare (handoff v8 §6).
    const operazioniDaSalvare = compattaOperazioniRidondanti(operazioniNormalizzate, viva?.righe || []);
    const ultimaScrittura = { origine: origineNorm, il: aggiornataIl };
    const voceStorico = {
        versione: versioneAttuale + 1,
        origine: origineNorm,
        il: aggiornataIl,
        soloId: false,
        operazioniCambiate: contaOperazioniCambiate(esistente?.operazioni || [], operazioniNormalizzate)
    };

    let doc;
    try {
        doc = await Cura.findOneAndUpdate(
            { owner: userId, profilo: profilo.id, versione: versioneAttuale },
            {
                $set: {
                    owner: userId,
                    profilo: profilo.id,
                    operazioni: operazioniDaSalvare,
                    nascoste,
                    aggiornataIl,
                    ultimaScrittura
                },
                $inc: { versione: 1 },
                $push: {
                    storico: { $each: [voceStorico], $slice: -STORICO_MAX_VOCI }
                }
            },
            { upsert: true, new: true }
        ).lean();
    } catch (err) {
        // L'indice unico (owner, profilo) è la rete dell'upsert: due scritture insieme, una vince.
        if (err && (err.code === 11000 || err.code === 11001)) {
            const corrente = await leggiCuraDoc(userId, profilo.id);
            const details = costruisciDettagliConflitto(corrente || esistente);
            throw conflittoVersione(
                attesa !== null
                    ? `La cura è alla versione ${details.versioneAttuale}, non ${attesa}: rileggila e riprova.`
                    : 'La cura è stata modificata nel frattempo.',
                details
            );
        }
        throw err;
    }
    if (!doc) {
        const corrente = await leggiCuraDoc(userId, profilo.id);
        const details = costruisciDettagliConflitto(corrente || esistente);
        throw conflittoVersione('La cura è stata modificata nel frattempo.', details);
    }

    // Una scrittura della cura invalida le letture memoizzate (/state, /seeds).
    bumpEpochLetture();
    return formattaRispostaCura({
        doc,
        viva,
        profilo,
        operazioniFallback: operazioniDaSalvare,
        versioneFallback: versioneAttuale + 1,
        aggiornataFallback: aggiornataIl
    });
}

/**
 * GET /cure — la cura del profilo (istruzioni, versione, migrazione, ultima scrittura, data).
 * Senza cura salvata risponde con versione 0 e lista vuota: è lo stato «automatico», non un 404.
 */
async function leggiCura({ userId, profileId } = {}) {
    const { profilo } = await risolviProfiloDiAccount({ userId, profileId });
    const [doc, viva] = await Promise.all([
        leggiCuraDoc(userId, profilo.id),
        leggiViva(userId, profilo.id)
    ]);
    return formattaRispostaCura({ doc, viva, profilo });
}

/**
 * GET /cure/storico?limit=20 — elenco breve delle scritture e migrazioni recenti, dalla più recente.
 */
async function leggiStoricoCura({ userId, profileId, limit = 20 } = {}) {
    const { profilo } = await risolviProfiloDiAccount({ userId, profileId });
    let limite = 20;
    if (limit !== undefined && limit !== null && String(limit).trim() !== '') {
        const n = Number(limit);
        if (!Number.isInteger(n) || n < 1) {
            throw richiestaNonValida('Il parametro `limit` deve essere un intero positivo.');
        }
        limite = Math.min(n, STORICO_MAX_VOCI);
    }
    const [doc, viva] = await Promise.all([
        leggiCuraDoc(userId, profilo.id),
        leggiViva(userId, profilo.id)
    ]);
    const raw = Array.isArray(doc?.storico) ? doc.storico : [];
    const storico = raw
        .slice(-limite)
        .reverse()
        .map(v => ({
            versione: Number(v?.versione) || 0,
            ...(v?.revisioneMigrazione !== undefined ? { revisioneMigrazione: Number(v.revisioneMigrazione) } : {}),
            origine: v?.origine || 'sistema',
            il: isoData(v?.il),
            soloId: Boolean(v?.soloId),
            operazioniCambiate: Number(v?.operazioniCambiate) || 0
        }));
    return {
        versioni: versioniDi({ living: viva }),
        profileId: profilo.id,
        versione: doc ? Number(doc.versione) || 0 : 0,
        storico
    };
}

/**
 * PUT /cure — sostituisce le istruzioni, valida tutto e alza la versione.
 *
 * `expectedVersion` è il testimone del conflitto: se c'è e non è la versione corrente,
 * `409 conflitto_versione` con i dettagli diagnostici. Senza `expectedVersion` la scrittura
 * è incondizionata (ma comunque atomica sul numero di versione).
 */
async function scriviCura({ userId, profileId, operazioni, expectedVersion, origine = 'agente' } = {}) {
    const { profilo } = await risolviProfiloDiAccount({ userId, profileId });

    const operazioniNormalizzate = validaOperazioniStruttura(operazioni);
    const attesa = parseExpectedVersion(expectedVersion);

    const [esistente, viva] = await Promise.all([
        leggiCuraDoc(userId, profilo.id),
        leggiViva(userId, profilo.id)
    ]);

    // Controllo di `expectedVersion` PRIMA della risoluzione semantica: se la cura è
    // cambiata nel frattempo, il client deve ricevere 409 `conflitto_versione` subito
    // invece di un 400 ingannevole su operazioni già accettate.
    const versioneAttuale = Number(esistente?.versione) || 0;
    if (attesa !== null && attesa !== versioneAttuale) {
        throw conflittoVersione(
            `La cura è alla versione ${versioneAttuale}, non ${attesa}: rileggila e riprova.`,
            costruisciDettagliConflitto(esistente)
        );
    }

    return validaESalvaCura({
        userId,
        profilo,
        esistente,
        viva,
        operazioniNormalizzate,
        attesa,
        origine
    });
}

/**
 * PATCH /cure — applica un delta atomico `{ expectedVersion, aggiungi?, aggiorna?, rimuovi?, ordina? }`
 * alla cura corrente, valida come `PUT` e alza `versione` di 1.
 */
async function patchCura({
    userId,
    profileId,
    expectedVersion,
    aggiungi,
    aggiorna,
    rimuovi,
    ordina,
    origine = 'agente'
} = {}) {
    const { profilo } = await risolviProfiloDiAccount({ userId, profileId });
    const attesa = parseExpectedVersion(expectedVersion);

    const [esistente, viva] = await Promise.all([
        leggiCuraDoc(userId, profilo.id),
        leggiViva(userId, profilo.id)
    ]);

    const versioneAttuale = Number(esistente?.versione) || 0;
    if (attesa !== null && attesa !== versioneAttuale) {
        throw conflittoVersione(
            `La cura è alla versione ${versioneAttuale}, non ${attesa}: rileggila e riprova.`,
            costruisciDettagliConflitto(esistente)
        );
    }

    const unite = applicaDeltaOperazioni(esistente?.operazioni || [], {
        aggiungi,
        aggiorna,
        rimuovi,
        ordina
    });
    const operazioniNormalizzate = validaOperazioniStruttura(unite);

    return validaESalvaCura({
        userId,
        profilo,
        esistente,
        viva,
        operazioniNormalizzate,
        attesa,
        origine
    });
}

module.exports = {
    compattaOperazioniRidondanti,
    leggiCura,
    leggiStoricoCura,
    scriviCura,
    patchCura,
    leggiViva,
    leggiCuraDoc
};
