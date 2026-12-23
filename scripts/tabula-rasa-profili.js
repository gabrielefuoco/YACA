#!/usr/bin/env node

/**
 * tabula-rasa-profili.js — la tabula rasa del modello profilo (ticket 06).
 *
 * PERCHÉ ESISTE. Il refactor dei profili (ticket 01–06) cambia la forma dei dati:
 * il profilo non è più una delle cinque modalità, ma una persona con `tipo`
 * (`generale | anime | bambini`), i suoi cataloghi attivi (`profile.catalogs`), i suoi
 * cursori (`profile.sliders`) e la sua storia. Gli id speciali (`global`, `modo_*`)
 * spariscono: gli id sono `nanoid` opachi. Non c'è migrazione: i dati del modello
 * superato si BUTTANO (non ci sono utenti reali, c'è un profilo di prova).
 *
 * COSA SI BUTTA (collezioni del modello per profilo/modalità):
 *   - addonconfigs            profili con `modo`, `config.activeModo`, `config.cataloghi[modo]`,
 *                             `config.sliders`, `profiles[].settings.typeSelectors|kidsMode`,
 *                             `profiles[].catalogs` come DEFINIZIONI
 *   - tasteprofiles           gusto per (owner, context) dove context era un modo o `global`
 *   - watchhistories          cronologia per modo / copia unica in `global`
 *   - profileuistates         stato UI per modo
 *   - userlibraryorders       ordine libreria per profilo/modo
 *   - recommendationimpressions  impressioni con chiave per profilo/modo vecchio
 *
 * COSA RESTA: `useraccounts` (le credenziali: al prossimo login l'account riparte con il
 * profilo «Generale» creato da `UserConfig.saveUser`/`loginHandler`), e la libreria
 * (`userlibraryitems`, `imdbtotmdbmappings`), che è dell'account e non del modo.
 *
 * USO:
 *   node scripts/tabula-rasa-profili.js            # dry-run: conta e basta
 *   node scripts/tabula-rasa-profili.js --apply    # esegue
 */

require('dotenv').config();
const mongoose = require('mongoose');
const { connectMongo } = require('../src/infra/mongoConnect');

const COLLEZIONI_DA_BUTTARE = [
    ['addonconfigs', 'profili con `modo`, cataloghi per modalità, cursori d\'account'],
    ['tasteprofiles', 'gusto per (owner, modo/global)'],
    ['watchhistories', 'cronologia per modo e copia unica `global`'],
    ['profileuistates', 'stato UI per modo'],
    ['userlibraryorders', 'ordine della libreria per profilo/modo'],
    ['recommendationimpressions', 'impressioni con chiave per profilo/modo vecchio']
];

function parseArgs(argv = process.argv.slice(2)) {
    const opzioni = { apply: false, help: false };
    for (const arg of argv) {
        if (arg === '--apply') opzioni.apply = true;
        else if (arg === '-h' || arg === '--help') opzioni.help = true;
    }
    return opzioni;
}

function aiuto() {
    console.log(`
tabula-rasa-profili.js — pulizia una tantum dei dati del modello profilo superato.

  --apply   esegue davvero (senza, è un dry-run: conta soltanto)
  -h, --help

Collezioni svuotate:
${COLLEZIONI_DA_BUTTARE.map(([nome, perche]) => `  - ${nome.padEnd(26)} ${perche}`).join('\n')}

Restano: useraccounts (le credenziali), la libreria e le mappature.
`);
}

/**
 * Conta i documenti delle collezioni da buttare e, con `apply`, le svuota.
 * Restituisce il conteggio prima/dopo per il report di verifica.
 */
async function tabulaRasa({ apply = false, db = mongoose.connection.db } = {}) {
    const esito = { apply, collezioni: [] };
    for (const [nome, perche] of COLLEZIONI_DA_BUTTARE) {
        let prima = 0;
        try {
            prima = await db.collection(nome).countDocuments();
        } catch (err) {
            // Una collezione che non esiste (o non leggibile in questo momento) vale zero:
            // non è un errore, e il conteggio dopo resta zero.
            esito.collezioni.push({ nome, perche, prima: 0, dopo: 0, note: 'assente' });
            continue;
        }
        let dopo = prima;
        if (apply && prima > 0) {
            await db.collection(nome).deleteMany({});
            dopo = await db.collection(nome).countDocuments();
        }
        esito.collezioni.push({ nome, perche, prima, dopo });
    }
    return esito;
}

function stampa(esito) {
    console.log(`\nTabula rasa del modello profilo — ${esito.apply ? 'ESECUZIONE' : 'dry-run'}`);
    for (const c of esito.collezioni) {
        console.log(`  ${c.nome.padEnd(28)} prima: ${String(c.prima).padStart(5)}  dopo: ${String(c.dopo).padStart(5)}  ${c.note || ''}`);
    }
    if (!esito.apply) {
        console.log('\nNessuna scrittura: rilancia con --apply per eseguire.\n');
    } else {
        console.log('\nFatto. Un account che fa login riparte con il profilo «Generale» (ticket 01 §3).\n');
    }
}

async function main() {
    const opzioni = parseArgs();
    if (opzioni.help) {
        aiuto();
        return;
    }
    await connectMongo();
    const esito = await tabulaRasa({ apply: opzioni.apply });
    stampa(esito);
    await mongoose.disconnect();
}

if (require.main === module) {
    main().catch((err) => {
        console.error('[tabula-rasa-profili] errore:', err.message);
        process.exitCode = 1;
    });
}

module.exports = { COLLEZIONI_DA_BUTTARE, parseArgs, tabulaRasa };
