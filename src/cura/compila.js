/**
 * src/cura/compila.js
 *
 * La compilazione (ticket 14, handoff v7): l'unico atto che chiama il motore e scrive la
 * **home corrente** del profilo, sovrascrivendola.
 *
 * Perché sincrona: l'agente deve sapere subito se la home nuova esiste; una coda
 * asincrona aggiungerebbe uno stato «in attesa» che nessuno sa leggere. Il tetto di tempo
 * è dichiarato in `limiti.js`; oltre, `motore_giu`.
 *
 * Perché una alla volta per profilo: due compilazioni sovrapposte scriverebbero due home
 * e l'ultima vincerebbe per caso. Il lock è in memoria (un processo solo) e risponde
 * `409 compilazione_in_corso`.
 *
 * **Niente storico (handoff v7).** Esiste un solo documento per profilo (`HomeCompilata`):
 * ogni `POST /compile` lo sovrascrive. Una compilazione fallita non butta la home buona
 * (Stremio continua a servire quella) ma registra `ultimoTentativo.esito: 'errore'`, così
 * `/state` può dirlo (ticket 09 §5).
 */
const { bumpEpochLetture } = require('../cache/epochLetture');
const graphClient = require('../clients/graphClient');
const Cura = require('./models/Cura');
const HomeCompilata = require('./models/HomeCompilata');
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
const { compattaOperazioniRidondanti } = require('./cura');
const {
    costruisciRighe,
    applicaDedupEMetriche,
    riconciliaRigheDettaglio,
    migraOperazioni,
    trovaRigheOrfane,
    calcolaDiffRigheMotore,
    trovaRigheMotoreNonRispettate,
    rigaPubblica
} = require('./istantanea');
const {
    ErroreCura,
    richiestaNonValida,
    compilazioneInCorso
} = require('./errori');

// Il lock per profilo: `owner::profilo` → compilazione in corso. In un processo solo è
// sufficiente; l'indice unico su (owner, profilo) resta la rete nel database.
const compilazioniInCorso = new Set();

/** La home corrente del profilo, oppure `null` se non è mai stata compilata (o è svuotata). */
async function leggiViva(owner, profilo) {
    const doc = await HomeCompilata.findOne({ owner, profilo }).lean();
    return doc && doc.compilataIl ? doc : null;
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

/**
 * Scrive (o aggiorna) l'unico documento della home del profilo. Se non esiste ancora si
 * crea; se esiste si aggiorna tutto in una volta (nessun buco in cui Stremio non trova home).
 */
async function salvaHome({ owner, profilo, campi }) {
    try {
        const esito = await HomeCompilata.updateOne(
            { owner, profilo },
            { $set: campi }
        );
        if (esito && esito.modifiedCount === 0) {
            const esistente = await HomeCompilata.findOne({ owner, profilo }).lean();
            if (!esistente) {
                await HomeCompilata.create({ owner, profilo, righe: [], ...campi });
            }
        }
    } catch (err) {
        // Corsa fra processi sullo stesso profilo: l'indice unico fa fallire la create, si
        // riprova l'update una volta sola (la home precedente non si perde).
        if (err && err.code === 11000) {
            await HomeCompilata.updateOne({ owner, profilo }, { $set: campi });
            return;
        }
        throw err;
    }
}

/** Registra il tentativo fallito SENZA toccare la home buona precedente. */
async function registraFallimento({ userId, profiloId, durataMs, errore }) {
    const vivi = graphClient.getGraphHealthVersionsCached
        ? graphClient.getGraphHealthVersionsCached()
        : null;
    try {
        await salvaHome({
            owner: userId,
            profilo: profiloId,
            campi: {
                ultimoTentativo: { il: new Date(), durataMs, esito: 'errore', errore },
                versioni: normalizzaVersioni(vivi)
            }
        });
    } catch (err) {
        console.warn('[Cura] Impossibile registrare la compilazione fallita:', err.message);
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

        // Pulizia alla compilazione (handoff v8 §6): le operazioni ridondanti (riga.stato
        // acceso:false su una riga nascosta e già spenta, riga.nascondi nascosto:false) si
        // assorbono qui, senza toccare `versione` (expectedVersion del client resta valida).
        const operazioniCompattate = compattaOperazioniRidondanti(operazioniFinali, righe);
        if (JSON.stringify(operazioniCompattate) !== JSON.stringify(operazioniFinali)) {
            try {
                await Cura.updateOne(
                    { owner: userId, profilo: profilo.id },
                    { $set: { operazioni: operazioniCompattate } }
                );
            } catch (err) {
                console.warn('[Cura] Pulizia operazioni ridondanti fallita:', err.message);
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
        bumpEpochLetture();
        const versioni = normalizzaVersioni(risposta.versioni);
        const durataMs = Date.now() - inizio;

        // Sovrascrive la home corrente del profilo (un solo documento per profilo).
        await salvaHome({
            owner: userId,
            profilo: profilo.id,
            campi: {
                compilataIl: new Date(),
                durataMs,
                versioni,
                righe: righeFinali,
                duplicatiRimossi,
                migrazioniRighe: haMigrazioni ? migrazioniRighe : null,
                ultimoTentativo: { il: new Date(), durataMs, esito: 'ok', errore: null }
            }
        });

        // Riconciliazione dei cataloghi dinamici del profilo (handoff v8 §1): togliere gli id
        // riga non più esistenti, aggiungere le righe nuove accese, preservare le scelte.
        try {
            const { riconciliaCataloghiProfilo } = require('../profile/cataloghiEsplora');
            await riconciliaCataloghiProfilo({
                userId,
                profiloId: profilo.id,
                righePrima: viva?.righe || [],
                righeDopo: righeFinali
            });
        } catch (err) {
            console.warn('[Cura] Riconciliazione cataloghi del profilo fallita:', err.message);
        }

        return {
            versioni,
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

module.exports = {
    compila,
    classificaErroreMotore,
    compilazioniInCorso
};
