#!/usr/bin/env node

/**
 * migra-watchhistory-indice-medium.js — migrazione indice unico di `WatchHistory` (ticket 06).
 *
 * PERCHÉ ESISTE. L'indice unico era `{ owner: 1, context: 1, tmdbId: 1 }` senza `type`:
 * film e serie con lo stesso `tmdbId` (es. `movie:1420` e `tv:1420`) non potevano coesistere
 * nella cronologia dello stesso profilo. Il nuovo indice unico è
 * `{ owner: 1, context: 1, tmdbId: 1, type: 1 }`.
 *
 * ORDINE DI SICUREZZA:
 *   1. Verifica che nessun documento abbia `type` mancante o invalido (solo `movie` | `tv`).
 *   2. Verifica che non esistano duplicati per `{ owner, context, tmdbId, type }`.
 *   3. Crea prima il nuovo indice unico e solo dopo rimuove il vecchio: nessuna finestra
 *      senza vincolo di unicità.
 *
 * USO:
 *   node scripts/migra-watchhistory-indice-medium.js            # dry-run: verifica e conta
 *   node scripts/migra-watchhistory-indice-medium.js --apply    # esegue la migrazione
 */

require('dotenv').config();
const mongoose = require('mongoose');
const { connectMongo } = require('../src/infra/mongoConnect');

const NOME_COLLEZIONE = 'watchhistories';
const VECCHIO_INDICE_KEY = Object.freeze({ owner: 1, context: 1, tmdbId: 1 });
const NUOVO_INDICE_KEY = Object.freeze({ owner: 1, context: 1, tmdbId: 1, type: 1 });

function stessaChiave(a, b) {
    if (!a || !b) return false;
    const chiaviA = Object.keys(a);
    const chiaviB = Object.keys(b);
    if (chiaviA.length !== chiaviB.length) return false;
    return chiaviA.every((k, i) => k === chiaviB[i] && a[k] === b[k]);
}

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
migra-watchhistory-indice-medium.js — migrazione indice unico di ${NOME_COLLEZIONE}.

  --apply   esegue davvero (senza, è un dry-run: verifica e conta soltanto)
  -h, --help

Sostituisce l'indice unico { owner, context, tmdbId }
con il nuovo indice unico { owner, context, tmdbId, type }.
`);
}

/**
 * Verifica i documenti di `watchhistories` e, con `apply: true`, crea il nuovo indice
 * unico e rimuove il vecchio. Fail-closed: si ferma senza toccare gli indici se trova
 * documenti senza `type` valido o duplicati sul nuovo indice.
 */
async function migraIndiceWatchHistory({ apply = false, db = mongoose.connection.db } = {}) {
    const col = db.collection(NOME_COLLEZIONE);

    const totalePrima = await col.countDocuments();
    const senzaType = await col.countDocuments({ type: { $nin: ['movie', 'tv'] } });
    const duplicati = await col.aggregate([
        {
            $group: {
                _id: { owner: '$owner', context: '$context', tmdbId: '$tmdbId', type: '$type' },
                count: { $sum: 1 }
            }
        },
        { $match: { count: { $gt: 1 } } },
        { $limit: 20 }
    ]).toArray();

    const indiciPrima = await col.indexes();
    const vecchio = indiciPrima.find(idx => idx.unique && stessaChiave(idx.key, VECCHIO_INDICE_KEY)) || null;
    const nuovo = indiciPrima.find(idx => idx.unique && stessaChiave(idx.key, NUOVO_INDICE_KEY)) || null;

    const esito = {
        apply,
        collezione: NOME_COLLEZIONE,
        totalePrima,
        totaleDopo: totalePrima,
        senzaType,
        duplicati,
        vecchioPresente: Boolean(vecchio),
        vecchioNome: vecchio ? vecchio.name : null,
        nuovoPresente: Boolean(nuovo),
        nuovoNome: nuovo ? nuovo.name : null,
        creatoNuovo: false,
        rimossoVecchio: false
    };

    if (!apply) return esito;

    if (senzaType > 0) {
        throw new Error(`Migrazione interrotta: ${senzaType} documenti senza type valido ('movie' | 'tv').`);
    }
    if (duplicati.length > 0) {
        throw new Error(`Migrazione interrotta: trovati ${duplicati.length} gruppi duplicati per { owner, context, tmdbId, type }.`);
    }

    if (!nuovo) {
        const nomeCreato = await col.createIndex(NUOVO_INDICE_KEY, { unique: true });
        esito.creatoNuovo = true;
        esito.nuovoNome = typeof nomeCreato === 'string' ? nomeCreato : esito.nuovoNome;
        esito.nuovoPresente = true;
    }

    if (vecchio) {
        await col.dropIndex(vecchio.name);
        esito.rimossoVecchio = true;
    }

    esito.totaleDopo = await col.countDocuments();
    return esito;
}

function stampa(esito) {
    console.log(`\nMigrazione indice ${esito.collezione} — ${esito.apply ? 'ESECUZIONE' : 'dry-run'}`);
    console.log(`  documenti prima: ${esito.totalePrima}  dopo: ${esito.totaleDopo}`);
    console.log(`  senza type valido: ${esito.senzaType}`);
    console.log(`  duplicati {owner,context,tmdbId,type}: ${esito.duplicati.length}`);
    console.log(`  vecchio indice {owner,context,tmdbId}: ${esito.vecchioPresente ? esito.vecchioNome : 'assente'}${esito.rimossoVecchio ? ' → RIMOSSO' : ''}`);
    console.log(`  nuovo indice {owner,context,tmdbId,type}: ${esito.nuovoPresente ? (esito.nuovoNome || 'presente') : 'assente'}${esito.creatoNuovo ? ' → CREATO' : ''}`);
    if (!esito.apply) {
        console.log('\nNessuna scrittura: rilancia con --apply per eseguire.\n');
    } else {
        console.log('\nFatto.\n');
    }
}

async function main() {
    const opzioni = parseArgs();
    if (opzioni.help) {
        aiuto();
        return;
    }
    await connectMongo();
    const esito = await migraIndiceWatchHistory({ apply: opzioni.apply });
    stampa(esito);
    await mongoose.disconnect();
}

if (require.main === module) {
    main().catch((err) => {
        console.error('[migra-watchhistory-indice-medium] errore:', err.message);
        process.exitCode = 1;
    });
}

module.exports = {
    NOME_COLLEZIONE,
    VECCHIO_INDICE_KEY,
    NUOVO_INDICE_KEY,
    parseArgs,
    migraIndiceWatchHistory
};
