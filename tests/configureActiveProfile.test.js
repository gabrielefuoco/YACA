/**
 * Regressione: un salvataggio con un `activeProfileId` non più esistente non deve
 * degradare silenziosamente a un profilo qualunque (è quello che ha fatto sparire i
 * cataloghi a un utente reale). L'id speciale `global` non esiste più: senza profili
 * si risponde con l'id di ripiego stabile del processo (ticket 01 §3).
 */
const { resolveActiveProfileId } = require('../src/api/configure/index.js');
const { PROFILO_DI_RIPIEGO_ID } = require('../src/profile/door');

const profiles = [{ id: 'p1' }, { id: 'aaa111' }, { id: 'bbb222' }];

describe('Scelta del profilo attivo al salvataggio', () => {
    test('usa il profilo richiesto quando esiste', () => {
        expect(resolveActiveProfileId({ requested: 'bbb222', profiles, previous: 'aaa111' })).toBe('bbb222');
    });

    test('se il profilo richiesto non esiste più conserva quello salvato (mai un altro a caso)', () => {
        expect(resolveActiveProfileId({ requested: 'zzz999', profiles, previous: 'aaa111' })).toBe('aaa111');
    });

    test('se anche il profilo salvato non esiste usa il primo profilo disponibile', () => {
        expect(resolveActiveProfileId({ requested: 'zzz999', profiles, previous: 'yyy888' })).toBe('p1');
        expect(resolveActiveProfileId({ requested: null, profiles: [{ id: 'x1' }, { id: 'x2' }] })).toBe('x1');
    });

    test('senza profili ricade sull\'id di ripiego, senza lanciare', () => {
        expect(resolveActiveProfileId({})).toBe(PROFILO_DI_RIPIEGO_ID);
        expect(resolveActiveProfileId()).toBe(PROFILO_DI_RIPIEGO_ID);
        expect(typeof PROFILO_DI_RIPIEGO_ID).toBe('string');
        expect(PROFILO_DI_RIPIEGO_ID).not.toBe('global');
    });
});
