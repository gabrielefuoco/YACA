/**
 * src/cura/compila.js
 *
 * La compilazione (ticket 14): l'unico atto che chiama il motore e mette online una home.
 *
 * Perché sincrona: l'agente deve sapere subito se la home nuova esiste; una coda
 * asincrona aggiungerebbe uno stato «in attesa» che nessuno sa leggere. Il tetto di tempo
 * è dichiarato in `limiti.js`; oltre, `motore_giu`.
 *
 * Perché una alla volta per profilo: due compilazioni sovrapposte scriverebbero due
 * istantanee e l'ultima vincerebbe per caso. Il lock è in memoria (un processo solo) e
 * risponde `409 compilazione_in_corso`.
 *
 * Perché una compilazione fallita scrive comunque un documento `esito: 'errore'`: `/state`
 * deve poter dire che l'ultimo tentativo è fallito (ticket 09 §5). La viva precedente non
 * si tocca: si scrive solo dopo che il motore ha risposto bene, e l'eventuale errore di
 * scrittura compensa ripristinando la precedente.
 */
const { nanoid } = require('nanoid');
const graphClient = require('../clients/graphClient');
const Cura = require('./models/Cura');
const Istantanea = require('./models/Istantanea');
const { LIMITI } = require('./limiti');
const { SCAFFALI_PER_MODALITA } = require('../cache/shelfKey');
const { opzioniGrafo } = require('../profile/door');
const { risolviProfiloDiAccount } = require('./contesto');
const {
    raccoltaSemi,
    semiPerMotore,
    risolviRiferimentiSemi,
    mappaSemiDaRighe,
    chiaveDaMedium,
    semiRimozioneTollerati
} = require('./semi');
const { raccogliSemiDalleOperazioni } = require('./operazioni');
const { risolviCura } = require('./risoluzione');
const {
    costruisciRighe,
    applicaDedupEMetriche,
    metricheDiRigaConRipiego,
    riconciliaRigheDettaglio,
    migraOperazioni,
    trovaRigheOrfane,
    calcolaDiffRigheMotore,
    trovaRigheMotoreNonRispettate,
    rigaPubblica
} = require('./istantanea');
const { isoData, versioniDi } = require('./versioni');
const {
    ErroreCura,
    nonTrovato,
    richiestaNonValida,
    compilazioneInCorso,
    nonDisponibile
} = require('./errori');

// Il lock per profilo: `owner::profilo` → compilazione in corso. In un processo solo è
// sufficiente; l'indice parziale unico sulla viva resta la rete nel database.
const compilazioniInCorso = new Set();

async function leggiViva(owner, profilo) {
    return Istantanea.findOne({ owner, profilo, viva: true }).lean();
}

async function leggiIstantanee(owner, profilo) {
    const trovate = await Istantanea.find({ owner, profilo }).lean();
    return (Array.isArray(trovate) ? trovate : [])
        .slice()
        .sort((a, b) => new Date(b.creataIl || 0).getTime() - new Date(a.creataIl || 0).getTime());
}

function normalizzaVersioni(versioni) {
    const v = versioni || {};
    return {
        artefatto: v.artefatto ?? null,
        ricetta: v.ricetta ?? null
    };
}

function opzioniMotore(profilo) {
    const opzioni = { ...(opzioniGrafo(profilo.grezzo) || {}) };
    const leve = profilo.leve || {};
    const filtri = {};
    if (leve.anime && leve.anime !== 'neutral') filtri.anime = leve.anime;
    if (leve.kids) filtri.kids = true;
    if (Object.keys(filtri).length > 0) opzioni.filtri = filtri;
    if (leve.kids) opzioni.kids = true;
    return opzioni;
}

function classificaErroreMotore(err) {
    const status = err?.response?.status;
    const codice = err?.code;
    const messaggio = String(err?.message || '');
    if (codice === 'ECONNABORTED' || /timeout/i.test(messaggio)) {
        return {
            code: 'motore_giu',
            message: `Il motore non ha risposto entro ${LIMITI.TEMPO_MASSIMO_COMPILAZIONE_MS} ms.`
        };
    }
    if (status === 503 || (Number.isFinite(status) && status >= 500)
        || ['ECONNREFUSED', 'ENOTFOUND', 'EAI_AGAIN', 'ECONNRESET', 'ETIMEDOUT'].includes(codice)) {
        return { code: 'motore_giu', message: 'Il motore non è raggiungibile o è in errore.' };
    }
    return { code: 'non_disponibile', message: 'Il motore ha rifiutato la compilazione.' };
}

async function registraFallimento({ userId, profiloId, durataMs, errore }) {
    const vivi = graphClient.getGraphHealthVersionsCached
        ? graphClient.getGraphHealthVersionsCached()
        : null;
    try {
        await Istantanea.create({
            owner: userId,
            profilo: profiloId,
            id: `ist_${nanoid(10)}`,
            creataIl: new Date(),
            durataMs,
            esito: 'errore',
            errore,
            versioni: normalizzaVersioni(vivi),
            righe: [],
            viva: false
        });
    } catch (err) {
        console.warn('[Cura] Impossibile registrare la compilazione fallita:', err.message);
    }
}

async function mettiViva({ owner, profilo, nuovaId, vecchiaId }) {
    try {
        if (vecchiaId && vecchiaId !== nuovaId) {
            await Istantanea.updateMany(
                { owner, profilo, viva: true, id: { $ne: nuovaId } },
                { $set: { viva: false } }
            );
        }
        await Istantanea.updateOne(
            { owner, profilo, id: nuovaId },
            { $set: { viva: true } }
        );
    } catch (_err) {
        // Compensazione: nessuna scrittura a metà. La precedente torna viva, la nuova no.
        try {
            await Istantanea.updateOne({ owner, profilo, id: nuovaId }, { $set: { viva: false } });
            if (vecchiaId) {
                await Istantanea.updateOne({ owner, profilo, id: vecchiaId }, { $set: { viva: true } });
            }
        } catch (_err) { /* la rete resta l'indice parziale unico sulla viva */ }
        throw nonDisponibile("Impossibile mettere online l'istantanea.");
    }
}

async function potaIstantanee({ owner, profilo, vivaId }) {
    const tutte = await leggiIstantanee(owner, profilo);
    const tenere = new Set(tutte.slice(0, LIMITI.ISTANTANEE_CONSERVATE).map(s => s.id));
    if (vivaId) tenere.add(vivaId);
    const daButtare = tutte.filter(s => !tenere.has(s.id)).map(s => s.id);
    if (daButtare.length > 0 && typeof Istantanea.deleteMany === 'function') {
        await Istantanea.deleteMany({ owner, profilo, id: { $in: daButtare } });
    }
}

function validaOpzioniCompilazione(opzioni) {
    if (opzioni === undefined || opzioni === null) {
        return { dedupRighe: false };
    }
    if (typeof opzioni !== 'object' || Array.isArray(opzioni)) {
        throw richiestaNonValida('Il campo `opzioni` deve essere un oggetto.');
    }
    const ammesse = ['dedupRighe'];
    const sconosciute = Object.keys(opzioni).filter(k => !ammesse.includes(k));
    if (sconosciute.length > 0) {
        throw richiestaNonValida(`Opzione di compilazione sconosciuta: \`${sconosciute[0]}\`.`);
    }
    if (opzioni.dedupRighe !== undefined && typeof opzioni.dedupRighe !== 'boolean') {
        throw richiestaNonValida('Il campo `opzioni.dedupRighe` deve essere booleano (true/false).');
    }
    return { dedupRighe: Boolean(opzioni.dedupRighe) };
}

/**
 * POST /compile — compila la cura e mette online la nuova istantanea.
 */
async function compila({ userId, profileId, opzioni: opzioniRichiesta } = {}) {
    const opzioniCompilazione = validaOpzioniCompilazione(opzioniRichiesta);
    const { profilo } = await risolviProfiloDiAccount({ userId, profileId });
    const chiaveLock = `${userId}::${profilo.id}`;
    if (compilazioniInCorso.has(chiaveLock)) {
        throw compilazioneInCorso();
    }
    compilazioniInCorso.add(chiaveLock);
    const inizio = Date.now();

    try {
        const [curaDoc, viva] = await Promise.all([
            Cura.findOne({ owner: userId, profilo: profilo.id }).lean(),
            leggiViva(userId, profilo.id)
        ]);
        const operazioni = Array.isArray(curaDoc?.operazioni) ? curaDoc.operazioni : [];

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
        const semiTollerati = semiRimozioneTollerati(operazioni, viva?.righe || []);
        const { mappa: daIndice, chiaviNumeriche } = await risolviRiferimentiSemi(
            raccogliSemiDalleOperazioni(operazioni),
            chiaviProfilo,
            { semiTollerati }
        );
        const mappaSemi = new Map(chiaviProfilo);
        for (const [chiave, voce] of daIndice.entries()) {
            if (!mappaSemi.has(chiave)) mappaSemi.set(chiave, voce);
        }

        let risolto;
        try {
            risolto = risolviCura({
                operazioni,
                righeVive: viva?.righe || [],
                mappaSemi,
                chiaviNumeriche,
                idempotenteSemiMotore: true
            });
        } catch (err) {
            if (err instanceof ErroreCura) throw err;
            throw richiestaNonValida(`Cura non risolvibile: ${err.message}`);
        }

        // La lista `semi` del motore è quella del profilo PIÙ i semi di curiosità dichiarati
        // dalla cura: una riga dichiarata deve poter citare anche un titolo non visto.
        const semiEngine = semiPerMotore(raccolta);
        const visti = new Set(semiEngine.map(s => s.key));
        for (const gruppo of risolto.gruppi) {
            for (const chiave of gruppo.semi) {
                if (visti.has(chiave)) continue;
                const tmdbId = Number(chiave.split(':')[1]);
                const medium = chiave.startsWith('tv:') ? 'series' : 'movie';
                semiEngine.push({ key: chiave, tmdbId, medium, plays: 1, tipo: 'watched' });
                visti.add(chiave);
            }
        }

        const numeroDichiarate = risolto.gruppi.length;
        // Le dichiarate stanno SOPRA il budget `n` (ticket 10): il budget si stringe per
        // rispettare il tetto delle 24 righe del profilo (ticket 15).
        const budgetAutomatiche = Math.max(
            1,
            Math.min(SCAFFALI_PER_MODALITA, LIMITI.RIGHE_PER_PROFILO - numeroDichiarate)
        );
        const payload = {
            semi: semiEngine,
            cap: 60,
            n: budgetAutomatiche
        };
        const opzioni = opzioniMotore(profilo);
        if (Object.keys(opzioni).length > 0) payload.opzioni = opzioni;
        if (numeroDichiarate > 0) {
            payload.gruppi = risolto.gruppi.map(g => ({
                riga: g.riga,
                nome: g.nome,
                semi: g.semi
            }));
        }

        let risposta;
        try {
            risposta = await graphClient.scaffali(payload, {
                timeout: LIMITI.TEMPO_MASSIMO_COMPILAZIONE_MS
            });
        } catch (err) {
            const classificato = classificaErroreMotore(err);
            await registraFallimento({
                userId,
                profiloId: profilo.id,
                durataMs: Date.now() - inizio,
                errore: classificato
            });
            throw new ErroreCura(classificato.code, classificato.message);
        }

        if (!risposta || !Array.isArray(risposta.scaffali)) {
            const errore = {
                code: 'non_disponibile',
                message: 'Il motore ha risposto senza scaffali.'
            };
            await registraFallimento({
                userId,
                profiloId: profilo.id,
                durataMs: Date.now() - inizio,
                errore
            });
            throw new ErroreCura(errore.code, errore.message);
        }

        const righe = costruisciRighe(risposta.scaffali, risolto);
        const { mappa: migrazioniRighe, motivi: motiviMigrazione } = riconciliaRigheDettaglio(
            viva?.righe || [],
            righe
        );
        const haMigrazioni = Object.keys(migrazioniRighe).length > 0;
        let operazioniFinali = operazioni;
        if (haMigrazioni && operazioni.length > 0) {
            const esitoMigrazione = migraOperazioni(operazioni, migrazioniRighe);
            if (esitoMigrazione.migrate) {
                operazioniFinali = esitoMigrazione.operazioni;
                // Persiste la cura migrata senza incrementare `versione`: la riconciliazione
                // automatica aggiorna solo `revisioneMigrazione` e `migrazione` così
                // `expectedVersion` del client resta valida (handoff v4 §2).
                if (typeof Cura.findOneAndUpdate === 'function') {
                    const revPrima = Number(curaDoc?.revisioneMigrazione) || 0;
                    const revDopo = revPrima + 1;
                    const migrataIl = new Date();
                    let opMigrateCount = 0;
                    for (let i = 0; i < operazioni.length; i += 1) {
                        if (JSON.stringify(operazioni[i]) !== JSON.stringify(operazioniFinali[i])) {
                            opMigrateCount += 1;
                        }
                    }
                    const voceStorico = {
                        versione: Number(curaDoc?.versione) || 0,
                        revisioneMigrazione: revDopo,
                        origine: 'migrazione',
                        il: migrataIl,
                        soloId: true,
                        operazioniCambiate: opMigrateCount
                    };
                    await Cura.findOneAndUpdate(
                        { owner: userId, profilo: profilo.id },
                        {
                            $set: {
                                operazioni: operazioniFinali,
                                aggiornataIl: migrataIl,
                                migrazione: {
                                    il: migrataIl,
                                    da: revPrima,
                                    a: revDopo
                                }
                            },
                            $inc: { revisioneMigrazione: 1 },
                            $push: {
                                storico: { $each: [voceStorico], $slice: -50 }
                            }
                        },
                        { new: true }
                    );
                }
            }
        }

        // Persistenza dell'intento utente sui cluster rigenerati: stato, nome e posizione
        // vengono ereditati subito in questa stessa compilazione (una riga spenta non torna
        // accesa da sola anche se l'overlap era sotto la soglia Jaccard 0.5).
        if (haMigrazioni) {
            const vecchiePerId = new Map((viva?.righe || []).map(r => [String(r.rowId), r]));
            const nuovePerId = new Map(righe.map(r => [String(r.rowId), r]));
            const statoEsplicito = new Map();
            const nascostoEsplicito = new Map();
            const nomeEsplicito = new Map();
            for (const op of operazioniFinali) {
                if (!op || typeof op !== 'object') continue;
                if (op.op === 'riga.stato' && typeof op.rowId === 'string') {
                    statoEsplicito.set(op.rowId, Boolean(op.acceso));
                } else if (op.op === 'riga.togli' && typeof op.rowId === 'string') {
                    statoEsplicito.set(op.rowId, false);
                } else if (op.op === 'riga.nascondi' && typeof op.rowId === 'string') {
                    nascostoEsplicito.set(op.rowId, op.nascosto !== false);
                } else if (op.op === 'riga.rinomina' && typeof op.rowId === 'string' && typeof op.nome === 'string') {
                    nomeEsplicito.set(op.rowId, op.nome);
                }
            }
            for (const [oldId, newId] of Object.entries(migrazioniRighe)) {
                const vecchia = vecchiePerId.get(String(oldId));
                const nuova = nuovePerId.get(String(newId));
                if (!vecchia || !nuova) continue;
                if (nascostoEsplicito.has(String(newId))) {
                    if (nascostoEsplicito.get(String(newId))) {
                        nuova.nascosta = true;
                        nuova.stato = 'spenta';
                    } else {
                        delete nuova.nascosta;
                    }
                } else if (vecchia.nascosta) {
                    nuova.nascosta = true;
                    nuova.stato = 'spenta';
                } else if (statoEsplicito.has(String(newId))) {
                    nuova.stato = statoEsplicito.get(String(newId)) ? 'accesa' : 'spenta';
                } else if (vecchia.stato === 'spenta') {
                    nuova.stato = 'spenta';
                }
                if (nomeEsplicito.has(String(newId))) {
                    nuova.nome = nomeEsplicito.get(String(newId));
                }
            }
            // Se un id migrato compariva in `riga.ordina`, riallinea subito l'ordine dell'istantanea.
            const opOrdina = operazioniFinali.find(o => o && o.op === 'riga.ordina' && Array.isArray(o.ids));
            if (opOrdina && opOrdina.ids.length > 0) {
                const ordinate = [];
                const usate = new Set();
                for (const oid of opOrdina.ids) {
                    const r = nuovePerId.get(String(oid));
                    if (r && !usate.has(String(oid))) {
                        ordinate.push(r);
                        usate.add(String(oid));
                    }
                }
                for (const r of righe) {
                    if (!usate.has(String(r.rowId))) ordinate.push(r);
                }
                righe.length = 0;
                righe.push(...ordinate);
                righe.forEach((r, i) => { r.ordine = i + 1; });
            }
        }

        const righeOrfane = trovaRigheOrfane(operazioniFinali, righe);
        const righeMotoreNonRispettate = trovaRigheMotoreNonRispettate(
            operazioniFinali,
            viva?.righe || [],
            righe,
            migrazioniRighe
        );
        const chiaviVisteProfilo = new Set();
        for (const voce of raccolta.values()) {
            chiaviVisteProfilo.add(voce.chiave || chiaveDaMedium(voce.medium, voce.tmdbId));
        }
        const { righe: righeFinali, duplicatiRimossi } = applicaDedupEMetriche(righe, {
            dedupRighe: opzioniCompilazione.dedupRighe,
            chiaviVisteProfilo
        });
        const { righeMotore, righeCambiate } = calcolaDiffRigheMotore(
            viva?.righe || [],
            righeFinali,
            migrazioniRighe,
            motiviMigrazione
        );
        const versioni = normalizzaVersioni(risposta.versioni);
        const id = `ist_${nanoid(10)}`;
        const creataIl = new Date();
        const durataMs = Date.now() - inizio;

        // Prima il documento (non vivo), poi lo scambio: se lo scambio fallisce la
        // precedente resta viva e la nuova non viene mai online.
        await Istantanea.create({
            owner: userId,
            profilo: profilo.id,
            id,
            creataIl,
            durataMs,
            esito: 'ok',
            errore: null,
            versioni,
            righe: righeFinali,
            duplicatiRimossi,
            migrazioniRighe: haMigrazioni ? migrazioniRighe : null,
            viva: false
        });
        await mettiViva({
            owner: userId,
            profilo: profilo.id,
            nuovaId: id,
            vecchiaId: viva?.id || null
        });
        await potaIstantanee({ owner: userId, profilo: profilo.id, vivaId: id }).catch(() => {});

        return {
            versioni: { ...versioni, istantanea: id },
            id,
            creataIl: isoData(creataIl),
            durataMs,
            duplicatiRimossi,
            righe: righeFinali.filter(r => !r.nascosta).map(rigaPubblica),
            righeMotore,
            ...(righeCambiate.length > 0 ? { righeCambiate } : {}),
            ...(haMigrazioni ? { migrazioniRighe } : {}),
            ...(righeMotoreNonRispettate.length > 0 ? { righeMotoreNonRispettate } : {}),
            ...(righeOrfane.length > 0 ? { righeOrfane } : {})
        };
    } finally {
        compilazioniInCorso.delete(chiaveLock);
    }
}

/**
 * GET /istantanee — le compilazioni del profilo (data, esito, durata, righe), dalla più
 * recente. Nessuna chiamata al motore: è Mongo.
 */
async function elencaIstantanee({ userId, profileId } = {}) {
    const { profilo } = await risolviProfiloDiAccount({ userId, profileId });
    const tutte = await leggiIstantanee(userId, profilo.id);
    const viva = tutte.find(s => s.viva) || null;
    return {
        versioni: versioniDi({ living: viva, ultima: tutte[0] || null }),
        profileId: profilo.id,
        istantanee: tutte.map(s => {
            const vistiInPrecedenti = new Set();
            const righeOrdinate = (Array.isArray(s.righe) ? s.righe : [])
                .slice()
                .sort((a, b) => (Number(a?.ordine) || 0) - (Number(b?.ordine) || 0));
            return {
                id: s.id,
                creataIl: isoData(s.creataIl),
                durataMs: Number(s.durataMs) || 0,
                esito: s.esito,
                viva: Boolean(s.viva),
                duplicatiRimossi: Number(s.duplicatiRimossi) || 0,
                ...(s.migrazioniRighe && Object.keys(s.migrazioniRighe).length > 0 ? { migrazioniRighe: s.migrazioniRighe } : {}),
                ...(s.esito === 'errore' && s.errore ? { errore: s.errore } : {}),
                righe: righeOrdinate.map(r => ({
                    rowId: r.rowId,
                    nome: r.nome,
                    ordine: r.ordine,
                    origine: r.origine || 'motore',
                    stato: r.stato === 'spenta' ? 'spenta' : 'accesa',
                    medium: r.medium,
                    semi: Array.isArray(r.semi) ? r.semi.length : 0,
                    titoli: Array.isArray(r.titoli) ? r.titoli.length : 0,
                    metriche: metricheDiRigaConRipiego(r, vistiInPrecedenti)
                }))
            };
        })
    };
}

/**
 * POST /istantanee/:id/attiva — torna a una istantanea precedente eleggendola viva.
 * Una chiamata sola, nessun motore: è uno scambio di bandierina. Una compilazione fallita
 * non ha righe e non può tornare online.
 */
async function tornaAIstantanea({ userId, profileId, istantaneaId } = {}) {
    const { profilo } = await risolviProfiloDiAccount({ userId, profileId });
    if (istantaneaId === undefined || istantaneaId === null || String(istantaneaId).trim() === '') {
        throw richiestaNonValida("Manca l'id dell'istantanea da attivare.");
    }
    const idCercato = String(istantaneaId).trim();
    const chiaveLock = `${userId}::${profilo.id}`;
    if (compilazioniInCorso.has(chiaveLock)) {
        throw compilazioneInCorso();
    }
    compilazioniInCorso.add(chiaveLock);
    try {
        const target = await Istantanea.findOne({
            owner: userId,
            profilo: profilo.id,
            id: idCercato
        }).lean();
        if (!target) {
            throw nonTrovato(`Istantanea non trovata: ${idCercato}.`);
        }
        if (target.esito !== 'ok') {
            throw richiestaNonValida('Una compilazione fallita non ha righe da mettere online.');
        }
        const viva = await leggiViva(userId, profilo.id);
        if (viva?.id !== target.id) {
            await mettiViva({
                owner: userId,
                profilo: profilo.id,
                nuovaId: target.id,
                vecchiaId: viva?.id || null
            });
            await potaIstantanee({ owner: userId, profilo: profilo.id, vivaId: target.id }).catch(() => {});
        }
        const righe = [...(target.righe || [])]
            .sort((a, b) => (Number(a.ordine) || 0) - (Number(b.ordine) || 0))
            .map(rigaPubblica);
        return {
            versioni: versioniDi({
                living: { id: target.id, versioni: target.versioni || null }
            }),
            id: target.id,
            creataIl: isoData(target.creataIl),
            durataMs: Number(target.durataMs) || 0,
            duplicatiRimossi: Number(target.duplicatiRimossi) || 0,
            righe
        };
    } finally {
        compilazioniInCorso.delete(chiaveLock);
    }
}

module.exports = {
    compila,
    elencaIstantanee,
    tornaAIstantanea,
    classificaErroreMotore,
    compilazioniInCorso
};
