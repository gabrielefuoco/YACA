/**
 * src/cura/cura.js
 *
 * Leggere e scrivere la cura (ticket 13).
 *
 * Perché scrivere la cura NON tocca la home: la cura sono istruzioni, non un'azione. Qui
 * non si chiama il motore e non si scrive nessuna istantanea; l'unica lettura esterna è
 * l'indice per verificare che i semi nominati esistano (e l'istantanea viva per sapere
 * quali righe del motore la cura può nominare). La compilazione è un atto separato.
 */
const Cura = require('./models/Cura');
const Istantanea = require('./models/Istantanea');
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

async function leggiViva(owner, profilo) {
    return Istantanea.findOne({ owner, profilo, viva: true }).lean();
}

async function leggiCuraDoc(owner, profilo) {
    return Cura.findOne({ owner, profilo }).lean();
}

async function leggiUltima(owner, profilo) {
    const trovate = await Istantanea.find({ owner, profilo }).sort({ creataIl: -1 }).lean();
    return Array.isArray(trovate) && trovate.length > 0 ? trovate[0] : null;
}

/**
 * GET /cure — la cura del profilo (istruzioni, versione, data). Senza cura salvata
 * risponde con versione 0 e lista vuota: è lo stato «automatico», non un 404.
 */
async function leggiCura({ userId, profileId } = {}) {
    const { profilo } = await risolviProfiloDiAccount({ userId, profileId });
    const [doc, viva] = await Promise.all([
        leggiCuraDoc(userId, profilo.id),
        leggiViva(userId, profilo.id)
    ]);
    return {
        versioni: versioniDi({ living: viva }),
        profileId: profilo.id,
        versione: doc ? Number(doc.versione) || 0 : 0,
        operazioni: doc && Array.isArray(doc.operazioni) ? compattaOperazioniInLettura(doc.operazioni) : [],
        aggiornataIl: doc ? isoData(doc.aggiornataIl) : null
    };
}

/**
 * PUT /cure — sostituisce le istruzioni, valida tutto e alza la versione.
 *
 * `expectedVersion` è il testimone del conflitto: se c'è e non è la versione corrente,
 * `409 conflitto_versione`. Senza `expectedVersion` la scrittura è incondizionata (ma
 * comunque atomica sul numero di versione).
 */
async function scriviCura({ userId, profileId, operazioni, expectedVersion } = {}) {
    const { profilo } = await risolviProfiloDiAccount({ userId, profileId });

    const operazioniNormalizzate = validaOperazioniStruttura(operazioni);
    let attesa = null;
    if (expectedVersion !== undefined && expectedVersion !== null) {
        if (typeof expectedVersion !== 'number' || !Number.isInteger(expectedVersion) || expectedVersion < 0) {
            throw richiestaNonValida('Il campo `expectedVersion` deve essere un intero non negativo.');
        }
        attesa = expectedVersion;
    }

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
            `La cura è alla versione ${versioneAttuale}, non ${attesa}: rileggila e riprova.`
        );
    }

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
    let doc;
    try {
        doc = await Cura.findOneAndUpdate(
            { owner: userId, profilo: profilo.id, versione: versioneAttuale },
            {
                $set: {
                    owner: userId,
                    profilo: profilo.id,
                    operazioni: operazioniNormalizzate,
                    aggiornataIl
                },
                $inc: { versione: 1 }
            },
            { upsert: true, new: true }
        ).lean();
    } catch (err) {
        // L'indice unico (owner, profilo) è la rete dell'upsert: due scritture insieme, una vince.
        if (err && (err.code === 11000 || err.code === 11001)) {
            throw conflittoVersione('La cura è stata modificata nel frattempo.');
        }
        throw err;
    }
    if (!doc) {
        throw conflittoVersione('La cura è stata modificata nel frattempo.');
    }

    return {
        versioni: versioniDi({ living: viva }),
        profileId: profilo.id,
        versione: Number(doc.versione) || versioneAttuale + 1,
        operazioni: doc.operazioni || operazioniNormalizzate,
        aggiornataIl: isoData(doc.aggiornataIl || aggiornataIl)
    };
}

module.exports = {
    leggiCura,
    scriviCura,
    leggiViva,
    leggiCuraDoc,
    leggiUltima
};
