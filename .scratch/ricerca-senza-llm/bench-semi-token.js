/**
 * Prima/dopo l'indice dei token in `semiTitoli.js`: stessi risultati, meno scansioni.
 *
 * Il dump vero (`.cache/tmdb/catalog.duckdb`) è tenuto aperto dal daemon (PID 22924), quindi il
 * corpus si legge dai parquet sorgente con una connessione in memoria: stesse righe, stesse
 * dimensioni (97.847 film, 19.649 serie).
 *
 *   node .scratch/ricerca-senza-llm/bench-semi-token.js
 */
const path = require('path');
const duckdb = require('duckdb');
const { creaIndiceSemi, cercaSeme } = require('../../src/ricerca/semiTitoli');
const { normalizza } = require('../../src/infra/testo');

const CASI = [
    ['interstellar', 'movie'], ['batman', 'movie'], ['matrix', 'movie'], ['alien', 'movie'],
    ['amici miei', 'movie'], ['il cavaliere oscuro', 'movie'],
    ['cavaliere oscuro', 'movie'], ['padrino', 'movie'], ['signore degli anelli', 'movie'],
    ['odissea', 'movie'], ['guerre stellari', 'movie'], ['ritorno al futuro', 'movie'],
    ['trono di spade', 'series'], ['casa di carta', 'series'],
    ['dark knight', 'movie'], ['godfather', 'movie'], ['back to the future', 'movie'],
    ['lord of the rings', 'movie'],
    ['spiderman', 'movie'], ['spiderman no way home', 'movie'], ['spider man', 'movie'],
    ['amelie', 'movie'], ['pokemon', 'movie'],
    ['hunger game', 'movie'], ['inter', 'movie'], ['trono', 'series'],
    ['breaking bad', 'series'], ['stranger things', 'series'], ['il trono di spade', 'series'],
    ['interstelar', 'movie'], ['batmn', 'movie'], ['padrimo', 'movie']
];

// --- la versione di prima, ricopiata: serve solo a confrontare i risultati ---
function creaIndiceVecchio(righe) {
    const ids = [], voti = [], norme = [], cercabili = [];
    for (const riga of Array.isArray(righe) ? righe : []) {
        const id = Number(riga && riga.id);
        if (!Number.isFinite(id) || id <= 0) continue;
        const votiTitolo = Number(riga.voti) || 0;
        const nomi = new Set([normalizza(riga.titolo), normalizza(riga.titoloOriginale)]);
        nomi.delete('');
        for (const norm of nomi) {
            ids.push(id); voti.push(votiTitolo); norme.push(norm); cercabili.push(` ${norm}`);
        }
    }
    return { ids, voti, norme, cercabili };
}

const MIN_LUNGHEZZA = 3, MIN_UNITE = 6, QUOTA_ESATTO = 0.05, MIN_REFUSO = 5;
const refusiAmmessi = (p) => (p.length >= 7 ? 2 : 1);
const { distanza } = require('../../src/infra/testo');

function cercaSemeVecchio(indice, scritto) {
    const query = normalizza(scritto);
    if (!indice || indice.norme.length === 0 || query.length < MIN_LUNGHEZZA) return null;
    const candidati = [];
    const cercabili = indice.cercabili;
    const cerca = (testo) => {
        const ancorata = ` ${testo}`;
        for (let i = 0; i < indice.norme.length; i++) {
            if (cercabili[i].indexOf(ancorata) !== -1) candidati.push({ i, esatto: indice.norme[i] === testo });
        }
    };
    cerca(query);
    if (candidati.length === 0 && query.length >= MIN_UNITE) {
        const unite = query.replace(/ /g, '');
        for (let i = 0; i < indice.norme.length; i++) {
            const unito = indice.norme[i].replace(/ /g, '');
            if (unito.includes(unite)) candidati.push({ i, esatto: unito === unite });
        }
    }
    if (candidati.length === 0) {
        if (!indice.parole) {
            const conteggio = new Map();
            for (const norm of indice.norme) {
                for (const parola of norm.split(' ')) {
                    if (parola) conteggio.set(parola, (conteggio.get(parola) || 0) + 1);
                }
            }
            indice.parole = Array.from(conteggio.entries());
            indice.paroleConosciute = conteggio;
        }
        const correggi = (p) => {
            if (p.length < MIN_REFUSO) return p;
            const memo = indice.refusi || (indice.refusi = new Map());
            if (memo.has(p)) return memo.get(p) || p;
            if (indice.paroleConosciute.has(p)) { memo.set(p, null); return p; }
            const limite = refusiAmmessi(p);
            let migliore = null;
            for (const [cand, frequenza] of indice.parole) {
                if (Math.abs(cand.length - p.length) > limite) continue;
                const d = distanza(p, cand, limite);
                if (d > limite || d === 0) continue;
                if (!migliore || d < migliore.d || (d === migliore.d && frequenza > migliore.frequenza)) migliore = { parola: cand, d, frequenza };
            }
            const esito = migliore ? migliore.parola : null;
            memo.set(p, esito);
            return esito || p;
        };
        let corrette = 0;
        const uscita = query.split(' ').map(p => { const c = correggi(p); if (c !== p) corrette += 1; return c; });
        if (corrette > 0) cerca(uscita.join(' '));
    }
    if (candidati.length === 0) return null;
    let migliore = candidati[0];
    for (const c of candidati) if (indice.voti[c.i] > indice.voti[migliore.i]) migliore = c;
    const esatto = candidati.find(c => c.esatto);
    if (esatto && indice.voti[esatto.i] >= indice.voti[migliore.i] * QUOTA_ESATTO) migliore = esatto;
    const i = migliore.i;
    return { id: indice.ids[i], titolo: indice.norme[i], voti: indice.voti[i] };
}

function leggi(percorso, colonne) {
    return new Promise((ok, ko) => {
        const db = new duckdb.Database(':memory:');
        db.all(`SELECT ${colonne} FROM read_parquet('${percorso}') WHERE id IS NOT NULL`, (e, r) => {
            db.close();
            if (e) return ko(e);
            ok(r);
        });
    });
}

(async () => {
    const film = await leggi(path.resolve(__dirname, '../../.cache/tmdb/movies.parquet'),
        'id, title AS titolo, original_title AS titoloOriginale, COALESCE(vote_count, 0) AS voti');
    const serie = await leggi(path.resolve(__dirname, '../../.cache/tmdb/tv.parquet'),
        'id, name AS titolo, original_name AS titoloOriginale, COALESCE(vote_count, 0) AS voti');

    const heap = () => { if (global.gc) global.gc(); return process.memoryUsage().heapUsed; };

    let h0 = heap();
    const vecchio = { movie: creaIndiceVecchio(film), series: creaIndiceVecchio(serie) };
    let h1 = heap();
    const nuovo = { movie: creaIndiceSemi(film), series: creaIndiceSemi(serie) };
    let h2 = heap();

    console.log(`corpus: film ${vecchio.movie.norme.length}, serie ${vecchio.series.norme.length}`);
    console.log(`heap: indice vecchio +${((h1 - h0) / 1048576).toFixed(1)} MB, indice nuovo +${((h2 - h1) / 1048576).toFixed(1)} MB`);
    for (const m of ['movie', 'series']) {
        const n = nuovo[m];
        if (n.tokenIndice) {
            const voci = Array.from(n.tokenIndice.values()).reduce((s, l) => s + l.length, 0);
            const cvoci = Array.from(n.compatti.values()).reduce((s, l) => s + l.length, 0);
            console.log(`${m}: token ${n.tokenIndice.size} chiavi / ${voci} voci | compatti ${n.compatti.size} chiavi / ${cvoci} voci`);
        }
    }

    // --- stessi risultati? ---
    let diverse = 0;
    for (const [q, m] of CASI) {
        const a = cercaSemeVecchio(vecchio[m], q);
        const b = cercaSeme(nuovo[m], q);
        const a2 = a ? `${a.id}|${a.titolo}` : '(null)';
        const b2 = b ? `${b.id}|${b.titolo}` : '(null)';
        if (a2 !== b2) { diverse += 1; console.log(`DIVERSO ${q} [${m}]: vecchio ${a2} / nuovo ${b2}`); }
        console.log(`  ${q.padEnd(24)} [${m}] → ${a2}`);
    }
    // query generate dai titoli veri: prefissi e tronchi, per confrontare su larga scala
    let campione = 0;
    const prova = (et, q, m) => {
        if (!q || q.length < 3) return;
        campione += 1;
        const a = cercaSemeVecchio(vecchio[m], q);
        const b = cercaSeme(nuovo[m], q);
        if ((a && `${a.id}|${a.titolo}`) !== (b && `${b.id}|${b.titolo}`)) {
            diverse += 1;
            if (diverse < 15) console.log(`DIVERSO [${et}] ${q}: ${a ? `${a.id}|${a.titolo}` : '(null)'} / ${b ? `${b.id}|${b.titolo}` : '(null)'}`);
        }
    };
    for (const m of ['movie', 'series']) {
        const idx = nuovo[m];
        for (let i = 0; i < idx.norme.length; i += 397) {
            const norm = idx.norme[i];
            if (!norm) continue;
            const parole = norm.split(' ');
            prova('due parole', parole.slice(0, 2).join(' '), m);
            prova('una parola', parole[0], m);
            prova('troncato', parole[0].slice(0, Math.max(3, parole[0].length - 2)), m);
            prova('attaccato', norm.replace(/ /g, ''), m);
            prova('refuso', parole[0].length >= 5 ? parole[0].slice(0, -1) + 'x' : null, m);
            prova('corto', norm.slice(0, 5), m);
        }
    }
    console.log(`risultati: ${diverse} differenze (32 casi + ${campione} query dai titoli veri)`);

    // --- tempi ---
    const misura = (fn, idx, casi) => {
        const t = process.hrtime.bigint();
        for (const [q, m] of casi) fn(idx[m], q);
        return Number(process.hrtime.bigint() - t) / 1e6;
    };
    const conRefuso = CASI.filter(c => ['interstelar', 'batmn', 'padrimo'].includes(c[0]));
    const senzaRefuso = CASI.filter(c => !conRefuso.includes(c));
    misura(cercaSemeVecchio, vecchio, CASI); misura(cercaSeme, nuovo, CASI); // a caldo
    const msVecchio = misura(cercaSemeVecchio, vecchio, CASI);
    const msNuovo = misura(cercaSeme, nuovo, CASI);
    console.log(`32 casi: vecchio ${msVecchio.toFixed(1)} ms (${(msVecchio / CASI.length).toFixed(2)} ms/caso), nuovo ${msNuovo.toFixed(1)} ms (${(msNuovo / CASI.length).toFixed(2)} ms/caso)`);
    const msVecchioNo = misura(cercaSemeVecchio, vecchio, senzaRefuso);
    const msNuovoNo = misura(cercaSeme, nuovo, senzaRefuso);
    console.log(`29 casi senza refuso: vecchio ${msVecchioNo.toFixed(1)} ms (${(msVecchioNo / senzaRefuso.length).toFixed(2)} ms/caso), nuovo ${msNuovoNo.toFixed(1)} ms (${(msNuovoNo / senzaRefuso.length).toFixed(2)} ms/caso)`);
    console.log(`3 casi con refuso: vecchio ${(msVecchio - msVecchioNo).toFixed(1)} ms, nuovo ${(msNuovo - msNuovoNo).toFixed(1)} ms`);

    const scansioni = [];
    for (const [q, m] of CASI) {
        if (nuovo[m].scansioni !== undefined) {
            nuovo[m].scansioni = 0;
            cercaSeme(nuovo[m], q);
            scansioni.push(`${q}=${nuovo[m].scansioni}`);
        }
    }
    if (scansioni.length) console.log(`scansioni per caso: ${scansioni.join(' ')}`);
    // --- memoria delle sole mappe nuove ---
    const primaMappe = heap();
    const misure = [];
    for (const m of ['movie', 'series']) {
        const idx = nuovo[m];
        misure.push(`${m}: ${idx.tokenIndice.size} chiavi di parola, ${idx.compatti.size} chiavi compatte`);
    }
    for (const m of ['movie', 'series']) {
        delete nuovo[m].tokenIndice;
        delete nuovo[m].compatti;
        delete nuovo[m].chiaviToken;
    }
    const dopoMappe = heap();
    console.log(misure.join(' | '));
    console.log(`mappe nuove (parole + compatti + chiavi ordinate): ${((primaMappe - dopoMappe) / 1048576).toFixed(1)} MB per film+serie`);

    process.exit(0);
})().catch(e => { console.error('errore:', e.stack); process.exit(1); });
