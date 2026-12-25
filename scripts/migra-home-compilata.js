#!/usr/bin/env node

/**
 * migra-home-compilata.js — handoff v7 (rimozione delle istantanee di profilo).
 *
 * Porta la vecchia collezione `istantanee` (storico compilazioni con flag `viva`) alla
 * nuova `homecompilate` (UN documento per profilo, la home corrente) e poi **elimina**
 * la collezione `istantanee`: le compilazioni vecchie non servono più.
 *
 * Regola di scelta della home corrente per profilo (la stessa che aveva `istantaneaViva`):
 *   1. il documento con `viva: true` ed `esito: 'ok'` (la home servita a Stremio);
 *   2. altrimenti la compilazione `esito: 'ok'` più recente (per `creataIl`);
 *   3. se non esiste nessuna compilazione riuscita, nessuna home (`compilataIl: null`,
 *      `righe: []`), ma si conserva `ultimoTentativo` dell'ultima fallita.
 * `ultimoTentativo` diventa l'ultima compilazione in assoluto (riuscita o fallita): dice se
 * l'ultimo tentativo è andato male, come faceva `/state.compilata`.
 *
 * Idempotente: se per un profilo esiste già una `homecompilate` con `compilataIl` non la
 * tocca (le nuovi compilazioni fatte dopo la migrazione non vengono sovrascritte).
 * Non tocca cura, segnali, profili né alcuna collezione oltre `istantanee` → `homecompilate`.
 *
 * Utilizzo:
 *   node scripts/migra-home-compilata.js            # dry-run (default): stampa e non scrive
 *   node scripts/migra-home-compilata.js --apply    # esegue migrazione e pulizia
 */

require('dotenv').config();
const mongoose = require('mongoose');
const { connectMongo } = require('../src/infra/mongoConnect');

const VECCHIA = 'istantanee';
const NUOVA = 'homecompilate';

function parseArgs(argv = process.argv.slice(2)) {
    return { apply: argv.includes('--apply'), help: argv.includes('--help') || argv.includes('-h') };
}

function dataDi(valore) {
    if (!valore) return null;
    const d = valore instanceof Date ? valore : new Date(valore);
    return Number.isNaN(d.getTime()) ? null : d;
}

function tempoDi(valore) {
    const d = dataDi(valore);
    return d ? d.getTime() : 0;
}

/** Sceglie la home corrente e l'ultimo tentativo di un gruppo di vecchie compilazioni. */
function scegli(gruppo) {
    const ordinate = gruppo.slice().sort((a, b) => tempoDi(b.creataIl) - tempoDi(a.creataIl));
    const vivaOk = ordinate.find(d => d.viva === true && d.esito === 'ok');
    const ok = vivaOk || ordinate.find(d => d.esito === 'ok') || null;
    const ultima = ordinate[0] || null;
    return { home: ok, ultima };
}

function documentoNuovo({ owner, profilo, home, ultima }) {
    const doc = {
        owner: String(owner),
        profilo: String(profilo),
        compilataIl: home ? dataDi(home.creataIl) : null,
        durataMs: Number(home?.durataMs) || 0,
        versioni: {
            artefatto: home?.versioni?.artefatto ?? ultima?.versioni?.artefatto ?? null,
            ricetta: home?.versioni?.ricetta ?? ultima?.versioni?.ricetta ?? null
        },
        righe: Array.isArray(home?.righe) ? home.righe : [],
        duplicatiRimossi: Number(home?.duplicatiRimossi) || 0,
        migrazioniRighe: home?.migrazioniRighe ?? null,
        ultimoTentativo: ultima
            ? {
                il: dataDi(ultima.creataIl) || null,
                durataMs: Number(ultima.durataMs) || 0,
                esito: ultima.esito === 'errore' ? 'errore' : 'ok',
                errore: ultima.esito === 'errore' ? (ultima.errore || null) : null
            }
            : { il: null, durataMs: 0, esito: 'ok', errore: null }
    };
    return doc;
}

/**
 * Migra le collezioni date (interfaccia minima: \`collection()\`, \`listCollections()\`).
 * Restituisce i conteggi; con \`apply: false\` non scrive nulla (dry-run).
 */
async function migra({ db, apply = false, log = console.log }) {
    const vecchia = db.collection(VECCHIA);
    const nuova = db.collection(NUOVA);

    let esisteVecchia = true;
    if (typeof db.listCollections === 'function') {
        const elenco = await db.listCollections({ name: VECCHIA }, { nameOnly: true }).toArray();
        esisteVecchia = elenco.length > 0;
    }
    if (!esisteVecchia) {
        log(`[migra-home-compilata] Collezione \`${VECCHIA}\` assente: niente da migrare (idempotente).`);
        return { profili: 0, documenti: 0, scritte: 0, giaMigrati: 0, senzaHome: 0, righe: 0, collezioneEliminata: false };
    }

    const documenti = await vecchia.find({}).toArray();
    const gruppi = new Map();
    for (const doc of documenti) {
        const chiave = `${doc.owner}::${doc.profilo}`;
        if (!gruppi.has(chiave)) gruppi.set(chiave, []);
        gruppi.get(chiave).push(doc);
    }

    let scritte = 0;
    let giaMigrati = 0;
    let senzaHome = 0;
    let righeTotali = 0;

    for (const [chiave, gruppo] of gruppi.entries()) {
        const { owner, profilo } = gruppo[0];
        const { home, ultima } = scegli(gruppo);
        const nuovo = documentoNuovo({ owner, profilo, home, ultima });
        righeTotali += nuovo.righe.length;
        if (!home) senzaHome += 1;

        const esistente = await nuova.findOne({ owner: nuovo.owner, profilo: nuovo.profilo });
        if (esistente && esistente.compilataIl) {
            giaMigrati += 1;
            log(`[migra-home-compilata] ${chiave}: già migrato (home presente), salto — vecchi documenti: ${gruppo.length}`);
            continue;
        }
        scritte += 1;
        log(`[migra-home-compilata] ${chiave}: ${gruppo.length} compilazioni → 1 home (${nuovo.righe.length} righe, compilataIl ${nuovo.compilataIl ? nuovo.compilataIl.toISOString() : 'null'}, ultimo tentativo ${nuovo.ultimoTentativo.esito})`);

        if (apply) {
            await nuova.updateOne(
                { owner: nuovo.owner, profilo: nuovo.profilo },
                { $set: nuovo },
                { upsert: true }
            );
        }
    }

    const conteggi = {
        profili: gruppi.size,
        documenti: documenti.length,
        scritte,
        giaMigrati,
        senzaHome,
        righe: righeTotali,
        collezioneEliminata: false
    };
    log(`[migra-home-compilata] profili: ${gruppi.size} · documenti vecchi: ${documenti.length} · da scrivere: ${scritte} · già migrati: ${giaMigrati} · senza home: ${senzaHome} · righe totali: ${righeTotali}`);

    if (!apply) {
        log('[migra-home-compilata] DRY-RUN: nessuna scrittura. Rilancia con --apply per eseguire.');
        return conteggi;
    }

    // Pulizia: lo storico compilazioni non esiste più (handoff v7). `drop` rimuove anche gli
    // indici pensati per lo storico (`viva`).
    if (typeof vecchia.drop === 'function') {
        await vecchia.drop().catch(async () => {
            if (typeof vecchia.deleteMany === 'function') await vecchia.deleteMany({});
        });
    } else if (typeof vecchia.deleteMany === 'function') {
        await vecchia.deleteMany({});
    }
    conteggi.collezioneEliminata = true;
    log(`[migra-home-compilata] Collezione \`${VECCHIA}\` eliminata. Migrazione completata.`);
    return conteggi;
}

async function main() {
    const { apply, help } = parseArgs();
    if (help) {
        console.log('Uso: node scripts/migra-home-compilata.js [--apply]');
        return 0;
    }
    await connectMongo();
    await migra({ db: mongoose.connection.db, apply });
    return 0;
}

if (require.main === module) {
    main()
        .then(codice => process.exit(codice))
        .catch(err => {
            console.error('[migra-home-compilata] ERRORE:', err?.message || err);
            process.exit(1);
        });
}

module.exports = { scegli, documentoNuovo, parseArgs, migra, VECCHIA, NUOVA };
