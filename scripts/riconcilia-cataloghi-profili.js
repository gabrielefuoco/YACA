#!/usr/bin/env node

/**
 * riconcilia-cataloghi-profili.js — handoff v9 §3.
 *
 * Applica `riconciliaCataloghiProfilo` a TUTTI i profili con `profile.catalogs` esplicito,
 * usando le righe della home corrente (`homecompilate`) come verità: toglie gli id riga
 * rimasti orfani (es. profili non ricompilati dopo un cambio id), aggiunge le righe correnti
 * non attive (salvo quelle spente esplicitamente dall'utente, `cataloghiDisattivati`).
 * Non ricompila la home e non tocca cura, segnali o libreria.
 *
 * Utilizzo (nel container, con l'app accesa):
 *   node scripts/riconcilia-cataloghi-profili.js            # dry-run (default)
 *   node scripts/riconcilia-cataloghi-profili.js --apply
 */

require('dotenv').config();

// Nessuna dipendenza da DuckDB: il modulo dei cataloghi importa il pool, che a sua volta
// tocca l'indice. Qui l'indice non serve (solo AddonConfig + homecompilate).
const Module = require('module');
const origLoad = Module._load;
Module._load = function (request, parent, isMain) {
    if (/(^|\/)indice(\/index)?$/.test(request) || request === '../indice' || request === '../../indice') {
        return { getById: async () => null, getByIds: async () => new Map() };
    }
    return origLoad.apply(this, arguments);
};

const mongoose = require('mongoose');
const { connectMongo } = require('../src/infra/mongoConnect');

function parseArgs(argv = process.argv.slice(2)) {
    return { apply: argv.includes('--apply'), help: argv.includes('--help') || argv.includes('-h') };
}

async function main() {
    const { apply, help } = parseArgs();
    if (help) {
        console.log('Uso: node scripts/riconcilia-cataloghi-profili.js [--apply]');
        return 0;
    }
    await connectMongo();
    const db = mongoose.connection.db;
    const { riconciliaCataloghiProfilo } = require('../src/profile/cataloghiEsplora');
    const docs = await db.collection('addonconfigs').find({}).toArray();

    let profiliEsaminati = 0;
    let profiliCambiati = 0;
    for (const doc of docs) {
        const profili = Array.isArray(doc.profiles) ? doc.profiles : [];
        const account = await db.collection('useraccounts').findOne({ addonUuid: doc.uuid });
        const owner = account?.userId || null;
        for (const profilo of profili) {
            if (!profilo || !Array.isArray(profilo.catalogs)) continue;
            profiliEsaminati += 1;
            const home = owner
                ? await db.collection('homecompilate').findOne({ owner: String(owner), profilo: String(profilo.id) })
                : null;
            const righe = Array.isArray(home?.righe) ? home.righe : [];
            const esito = await riconciliaCataloghiProfilo({
                userId: owner,
                addonUuid: doc.uuid,
                profiloId: profilo.id,
                righePrima: righe,
                righeDopo: righe,
                dryRun: apply !== true
            });
            if (esito && esito.cambiato) {
                profiliCambiati += 1;
                console.log('[riconcilia]', doc.uuid, profilo.id, '→ aggiunti:', JSON.stringify(esito.aggiunti || []),
                    'rimossi:', JSON.stringify(esito.rimossi || []), apply ? '' : '(dry-run)');
            }
        }
    }
    console.log('[riconcilia] profili esaminati:', profiliEsaminati, '· con modifiche:', profiliCambiati,
        apply ? '· applicate' : '· DRY-RUN: nessuna scrittura (rilancia con --apply)');
    return 0;
}

if (require.main === module) {
    main()
        .then(codice => process.exit(codice))
        .catch(err => { console.error('[riconcilia] ERRORE:', err?.message || err); process.exit(1); });
}

module.exports = { parseArgs };
