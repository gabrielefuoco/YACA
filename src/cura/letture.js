/**
 * src/cura/letture.js
 *
 * Le tre letture dell'agente (ticket 21): `/state`, `/seeds`, `/rows`.
 *
 * Perché nessuna chiamata al motore: una volta compilata, la home è un documento fermo.
 * Lo stato si legge da Mongo e dalla porta della libreria; i titoli dei semi si chiedono
 * all'indice esistente (`getById`), non con una query nuova a DuckDB. Senza istantanea
 * viva `/state` lo dice (`compilata: null`, `righe: []`) invece di inventare una home.
 */
const Cura = require('./models/Cura');
const Istantanea = require('./models/Istantanea');
const library = require('../library');
const { risolviProfiloDiAccount } = require('./contesto');
const { raccoltaSemi, conteggiSemi, chiaveDaMedium } = require('./semi');
const { rigaPubblica } = require('./istantanea');
const { isoData, versioniDi } = require('./versioni');

async function leggiViva(owner, profilo) {
    return Istantanea.findOne({ owner, profilo, viva: true }).lean();
}

async function leggiTutte(owner, profilo) {
    const trovate = await Istantanea.find({ owner, profilo }).lean();
    return (Array.isArray(trovate) ? trovate : [])
        .slice()
        .sort((a, b) => new Date(b.creataIl || 0).getTime() - new Date(a.creataIl || 0).getTime());
}

/**
 * Quanti segnali sono arrivati DOPO l'istante dato. I segnali si leggono dalla porta della
 * libreria (la storia è sua): nessun accesso a modelli di altri domini da qui.
 */
async function contaSegnaliDopo({ userId, profilo, istante }) {
    try {
        const docs = await library.cronologiaDi({ userId, profileId: profilo.id });
        const soglia = new Date(istante).getTime();
        if (!Number.isFinite(soglia)) return 0;
        const getTs = typeof library.getSeedTimestamp === 'function'
            ? library.getSeedTimestamp
            : (v) => {
                const t = v instanceof Date ? v.getTime() : Date.parse(String(v));
                return Number.isFinite(t) ? t : 0;
            };
        let quanti = 0;
        for (const doc of Array.isArray(docs) ? docs : []) {
            const segnali = Array.isArray(doc?.signals) ? doc.signals : null;
            if (segnali && segnali.length > 0) {
                for (const segnale of segnali) {
                    let at = getTs(segnale?.at);
                    if (!at && typeof segnale?.daysAgo === 'number') {
                        at = Date.now() - segnale.daysAgo * 86400000;
                    }
                    if (at > soglia) quanti += 1;
                }
            } else {
                const at = getTs(doc?.lastWatchedAt, doc?.createdAt);
                if (at > soglia) quanti += 1;
            }
        }
        return quanti;
    } catch (_err) {
        return 0;
    }
}

/**
 * GET /state — la forma esatta del ticket 09: profilo, conteggi semi per segnale più
 * forte, righe dell'istantanea viva, cura in atto, ultima compilazione, segnali dopo.
 */
async function leggiStato({ userId, profileId } = {}) {
    const { profilo } = await risolviProfiloDiAccount({ userId, profileId });
    const [curaDoc, viva, tutte] = await Promise.all([
        Cura.findOne({ owner: userId, profilo: profilo.id }).lean(),
        leggiViva(userId, profilo.id),
        leggiTutte(userId, profilo.id)
    ]);
    const ultima = tutte[0] || null;

    const mappaSemi = await raccoltaSemi({ userId, profilo });
    const conteggi = conteggiSemi(mappaSemi);

    const righeVive = Array.isArray(viva?.righe) ? viva.righe : [];
    const righe = righeVive
        .slice()
        .sort((a, b) => (Number(a.ordine) || 0) - (Number(b.ordine) || 0))
        .map(r => ({
            rowId: r.rowId,
            nome: r.nome,
            ordine: Number(r.ordine) || 0,
            origine: r.origine,
            semi: Array.isArray(r.semi) ? r.semi.length : 0,
            stato: r.stato === 'spenta' ? 'spenta' : 'accesa'
        }));

    let compilata = null;
    if (ultima) {
        compilata = {
            il: isoData(ultima.creataIl),
            durataMs: Number(ultima.durataMs) || 0,
            esito: ultima.esito || 'ok'
        };
        if (compilata.esito === 'errore' && ultima.errore) {
            compilata.errore = {
                code: ultima.errore.code,
                message: ultima.errore.message
            };
        }
    }

    return {
        versioni: versioniDi({ living: viva, ultima }),
        profilo: {
            id: profilo.id,
            nome: profilo.nome,
            tipo: profilo.tipo,
            attivo: Boolean(profilo.attivo)
        },
        semi: conteggi,
        righe,
        cura: {
            versione: Number(curaDoc?.versione) || 0,
            operazioni: Array.isArray(curaDoc?.operazioni) ? curaDoc.operazioni.length : 0,
            aggiornataIl: isoData(curaDoc?.aggiornataIl)
        },
        compilata,
        segnaliDopo: viva ? await contaSegnaliDopo({ userId, profilo, istante: viva.creataIl }) : 0
    };
}

/**
 * GET /seeds — i semi del profilo con peso, data e provenienza (`agent` | `stremio` |
 * `manuale`), dal segnale più forte; il titolo si legge dall'indice esistente. L'elenco dei
 * membri serve all'agente che deve decidere quali semi mettere in una riga — e la sorgente
 * gli dice quali di questi semi li ha scritti lui (ticket 22).
 */
async function leggiSemi({ userId, profileId } = {}) {
    const { profilo } = await risolviProfiloDiAccount({ userId, profileId });
    const viva = await leggiViva(userId, profilo.id);
    const mappaSemi = await raccoltaSemi({ userId, profilo });

    let indice = null;
    try {
        indice = require('../indice');
    } catch (_err) {
        indice = null;
    }

    const voci = [...mappaSemi.values()].sort((a, b) => {
        const forza = (library.PRECEDENZA_SEGNALE[b.tipo] ?? 0) - (library.PRECEDENZA_SEGNALE[a.tipo] ?? 0);
        if (forza !== 0) return forza;
        if (b.peso !== a.peso) return b.peso - a.peso;
        return (b.at || 0) - (a.at || 0);
    });

    const semi = await Promise.all(voci.map(async voce => {
        let titolo = null;
        if (indice && typeof indice.getById === 'function') {
            try {
                const riga = await indice.getById(voce.tmdbId, voce.medium === 'series' ? 'tv' : 'movie');
                titolo = riga?.title || riga?.name || riga?.original_title || riga?.original_name || null;
            } catch (_err) {
                titolo = null;
            }
        }
        return {
            tmdbId: voce.tmdbId,
            medium: voce.medium,
            chiave: voce.chiave || chiaveDaMedium(voce.medium, voce.tmdbId),
            titolo,
            tipo: voce.tipo,
            sorgente: voce.sorgente,
            peso: Math.round(Number(voce.peso) * 10000) / 10000,
            at: voce.at ? isoData(voce.at) : null
        };
    }));

    return {
        versioni: versioniDi({ living: viva }),
        semi
    };
}

/**
 * GET /rows — le righe dell'istantanea viva con i titoli dentro, nell'ordine dato.
 * Senza istantanea viva: lista vuota, nessun errore.
 */
async function leggiRighe({ userId, profileId } = {}) {
    const { profilo } = await risolviProfiloDiAccount({ userId, profileId });
    const viva = await leggiViva(userId, profilo.id);
    const righe = (Array.isArray(viva?.righe) ? viva.righe : [])
        .slice()
        .sort((a, b) => (Number(a.ordine) || 0) - (Number(b.ordine) || 0))
        .map(rigaPubblica);
    return {
        versioni: versioniDi({ living: viva }),
        righe
    };
}

module.exports = {
    leggiStato,
    leggiSemi,
    leggiRighe,
    contaSegnaliDopo
};
