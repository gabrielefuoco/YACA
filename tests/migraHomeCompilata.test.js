/**
 * Handoff v7 — migrazione `istantanee` → `homecompilate` (scripts/migra-home-compilata.js).
 *
 * Cosa MISURA questo file:
 * - da N compilazioni dello stesso profilo resta UN solo documento di home: quello con
 *   `viva: true` ed `esito: 'ok'` (la home servita), altrimenti l'`ok` più recente;
 * - `ultimoTentativo` è l'ultima compilazione in assoluto (anche fallita), così `/state`
 *   può dire che l'ultimo tentativo è andato male;
 * - profilo con sole compilazioni fallite ⇒ nessuna home (`compilataIl: null`, `righe: []`)
 *   ma `ultimoTentativo.esito: 'errore'`;
 * - dry-run non scrive nulla; `apply` scrive la home e **elimina** la vecchia collezione;
 * - idempotenza: se la home esiste già con `compilataIl` non viene sovrascritta; se la
 *   vecchia collezione non c'è più, la migrazione è un no-op.
 */
const { scegli, documentoNuovo, parseArgs, migra, VECCHIA } = require('../scripts/migra-home-compilata');

// Clone che conserva i Date (Mongo restituisce Date veri, non stringhe ISO).
function clone(v) {
    if (v === undefined) return v;
    if (v === null || typeof v !== 'object') return v;
    if (v instanceof Date) return new Date(v.getTime());
    if (Array.isArray(v)) return v.map(clone);
    return Object.fromEntries(Object.entries(v).map(([k, val]) => [k, clone(val)]));
}

function creaDbFinta({ vecchi = [], nuovi = [], esisteVecchia = true } = {}) {
    const stato = { vecchi: vecchi.map(clone), nuovi: nuovi.map(clone), esiste: esisteVecchia };
    const vecchia = {
        find: () => ({ toArray: async () => stato.vecchi.map(clone) }),
        drop: jest.fn(async () => { stato.vecchi.length = 0; stato.esiste = false; }),
        deleteMany: jest.fn(async () => { const n = stato.vecchi.length; stato.vecchi.length = 0; return { deletedCount: n }; })
    };
    const nuova = {
        findOne: async (filtro) => {
            const trovato = stato.nuovi.find(d => d.owner === filtro.owner && d.profilo === filtro.profilo);
            return trovato ? clone(trovato) : null;
        },
        updateOne: jest.fn(async (filtro, update) => {
            const idx = stato.nuovi.findIndex(d => d.owner === filtro.owner && d.profilo === filtro.profilo);
            if (idx >= 0) stato.nuovi[idx] = { ...stato.nuovi[idx], ...clone(update.$set) };
            else stato.nuovi.push({ ...clone(filtro), ...clone(update.$set) });
        })
    };
    const db = {
        collection: (nome) => (nome === VECCHIA ? vecchia : nuova),
        listCollections: () => ({ toArray: async () => (stato.esiste ? [{ name: VECCHIA }] : []) })
    };
    return { db, stato, vecchia, nuova };
}

function vecchiaCompilazione(extra) {
    return {
        owner: 'u1',
        profilo: 'p1',
        id: `ist_${extra.creataIl}`,
        durataMs: 100,
        esito: 'ok',
        errore: null,
        versioni: { artefatto: 'art-1', ricetta: 'ric-1' },
        righe: [{ rowId: 'r_1', nome: 'Riga', ordine: 1, medium: 'movie', semi: [1], titoli: [] }],
        duplicatiRimossi: 0,
        migrazioniRighe: null,
        viva: false,
        ...extra,
        creataIl: new Date(extra.creataIl)
    };
}

const logSilenzioso = () => {};

describe('Handoff v7 — scelta della home corrente', () => {
    test('preferisce la viva ok, altrimenti la ok più recente', () => {
        const viva = vecchiaCompilazione({ creataIl: '2026-12-01T00:00:00.000Z', viva: true });
        const recente = vecchiaCompilazione({ creataIl: '2026-12-03T00:00:00.000Z' });
        const scelto = scegli([recente, viva]);
        expect(scelto.home.creataIl.toISOString()).toBe('2026-12-01T00:00:00.000Z');
        expect(scelto.ultima.creataIl.toISOString()).toBe('2026-12-03T00:00:00.000Z');

        const senzaViva = scegli([
            vecchiaCompilazione({ creataIl: '2026-12-01T00:00:00.000Z' }),
            vecchiaCompilazione({ creataIl: '2026-12-04T00:00:00.000Z' })
        ]);
        expect(senzaViva.home.creataIl.toISOString()).toBe('2026-12-04T00:00:00.000Z');
    });

    test('documentoNuovo: home + ultimoTentativo (anche fallito); sole fallite ⇒ compilataIl null', () => {
        const ok = vecchiaCompilazione({ creataIl: '2026-12-01T00:00:00.000Z', viva: true });
        const ko = vecchiaCompilazione({
            creataIl: '2026-12-02T00:00:00.000Z',
            esito: 'errore',
            errore: { code: 'motore_giu', message: 'giù' },
            righe: []
        });
        const { home, ultima } = scegli([ok, ko]);
        const doc = documentoNuovo({ owner: 'u1', profilo: 'p1', home, ultima });
        expect(doc.compilataIl.toISOString()).toBe('2026-12-01T00:00:00.000Z');
        expect(doc.righe).toHaveLength(1);
        expect(doc.ultimoTentativo).toMatchObject({ esito: 'errore', errore: { code: 'motore_giu' } });
        expect(doc.ultimoTentativo.il.toISOString()).toBe('2026-12-02T00:00:00.000Z');
        expect(doc).not.toHaveProperty('viva');
        expect(doc).not.toHaveProperty('id');

        const soloKo = scegli([ko]);
        const senzaHome = documentoNuovo({ owner: 'u1', profilo: 'p1', ...soloKo });
        expect(senzaHome.compilataIl).toBeNull();
        expect(senzaHome.righe).toEqual([]);
        expect(senzaHome.ultimoTentativo.esito).toBe('errore');
    });

    test('parseArgs: dry-run di default, --apply esplicito', () => {
        expect(parseArgs([])).toEqual({ apply: false, help: false });
        expect(parseArgs(['--apply'])).toEqual({ apply: true, help: false });
        expect(parseArgs(['-h']).help).toBe(true);
    });
});

describe('Handoff v7 — migrazione delle collezioni', () => {
    test('dry-run: conta e non scrive nulla', async () => {
        const vecchi = [
            vecchiaCompilazione({ creataIl: '2026-12-01T00:00:00.000Z', viva: true }),
            vecchiaCompilazione({ creataIl: '2026-12-02T00:00:00.000Z' }),
            vecchiaCompilazione({ creataIl: '2026-12-03T00:00:00.000Z' })
        ];
        const { db, stato, nuova, vecchia } = creaDbFinta({ vecchi });

        const conteggi = await migra({ db, apply: false, log: logSilenzioso });

        expect(conteggi).toMatchObject({ profili: 1, documenti: 3, scritte: 1, collezioneEliminata: false });
        expect(nuova.updateOne).not.toHaveBeenCalled();
        expect(vecchia.drop).not.toHaveBeenCalled();
        expect(stato.nuovi).toHaveLength(0);
        expect(stato.vecchi).toHaveLength(3);
    });

    test('apply: da N compilazioni a UNA home per profilo, e la vecchia collezione sparisce', async () => {
        const vecchi = [
            vecchiaCompilazione({ creataIl: '2026-12-01T00:00:00.000Z', viva: true }),
            vecchiaCompilazione({ creataIl: '2026-12-02T00:00:00.000Z' }),
            vecchiaCompilazione({ creataIl: '2026-12-03T00:00:00.000Z', esito: 'errore', errore: { code: 'motore_giu', message: 'giù' }, righe: [] }),
            vecchiaCompilazione({ owner: 'u2', profilo: 'p9', creataIl: '2026-12-01T00:00:00.000Z', viva: true })
        ];
        const { db, stato, vecchia } = creaDbFinta({ vecchi });

        const conteggi = await migra({ db, apply: true, log: logSilenzioso });

        expect(conteggi).toMatchObject({ profili: 2, documenti: 4, scritte: 2, collezioneEliminata: true });
        expect(stato.nuovi).toHaveLength(2);

        const home = stato.nuovi.find(d => d.owner === 'u1' && d.profilo === 'p1');
        expect(home.compilataIl.toISOString()).toBe('2026-12-01T00:00:00.000Z');
        expect(home.righe).toHaveLength(1);
        expect(home.ultimoTentativo.esito).toBe('errore');
        expect(home).not.toHaveProperty('viva');
        expect(home).not.toHaveProperty('id');

        expect(vecchia.drop).toHaveBeenCalledTimes(1);
        expect(stato.vecchi).toHaveLength(0);
    });

    test('idempotente: una home già migrata non si sovrascrive; seconda esecuzione = no-op', async () => {
        const vecchi = [vecchiaCompilazione({ creataIl: '2026-12-01T00:00:00.000Z', viva: true })];
        const giaMigrata = {
            owner: 'u1',
            profilo: 'p1',
            compilataIl: new Date('2026-12-20T00:00:00.000Z'),
            righe: [{ rowId: 'r_nuova', nome: 'Nuova', ordine: 1 }]
        };
        const { db, stato, nuova, vecchia } = creaDbFinta({ vecchi, nuovi: [giaMigrata] });

        const conteggi = await migra({ db, apply: true, log: logSilenzioso });
        expect(conteggi).toMatchObject({ scritte: 0, giaMigrati: 1, collezioneEliminata: true });
        expect(nuova.updateOne).not.toHaveBeenCalled();
        expect(stato.nuovi[0].compilataIl.toISOString()).toBe('2026-12-20T00:00:00.000Z');
        expect(stato.nuovi[0].righe[0].rowId).toBe('r_nuova');
        expect(vecchia.drop).toHaveBeenCalledTimes(1);

        // Seconda esecuzione: la vecchia collezione non esiste più.
        const seconda = await migra({ db, apply: true, log: logSilenzioso });
        expect(seconda).toMatchObject({ profili: 0, scritte: 0, collezioneEliminata: false });
        expect(stato.nuovi).toHaveLength(1);
    });
});
