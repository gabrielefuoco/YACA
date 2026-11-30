/**
 * tests/itaBadgeOriginaleItaliano.test.js
 *
 * `ita: true` significa «disponibile in italiano»: doppiaggio documentato **oppure** lingua
 * originale italiana. Il badge `ITA` sul poster dice la stessa cosa, quindi vale per entrambi.
 * (Fino al 29/11/2026 questo test pinnava l'opposto: era la semantica «doppiato».)
 */
const { applyPostCacheBadges } = require('../src/stremio/badges');

const snapshot = {
    byKey: new Map([
        ['movie:9001', true], // opera italiana: riga scritta dalla regola original_language='it'
        ['movie:9002', true]  // opera straniera doppiata
    ]),
    count: 2,
    trueCount: 2,
    nullCount: 0
};

const item = (id, lang, title) => ({ id: `tmdb:${id}`, type: 'movie', name: title, original_language: lang });

describe('badge ITA e opere italiane', () => {
    test('un film italiano con ita=true prende il badge', async () => {
        const out = await applyPostCacheBadges(
            { metas: [item(9001, 'it', 'Un film italiano')] },
            { profiles: [{ id: 'p1', settings: {} }], activeProfileId: 'p1', context: {} },
            'http://localhost:7000', null, 'movie', 'preset_test', { itaSnapshot: snapshot }
        );
        expect(out.metas[0]._itaBadge).toBe(true);
    });

    test('un film straniero doppiato prende il badge', async () => {
        const out = await applyPostCacheBadges(
            { metas: [item(9002, 'en', 'A foreign film')] },
            { profiles: [{ id: 'p1', settings: {} }], activeProfileId: 'p1', context: {} },
            'http://localhost:7000', null, 'movie', 'preset_test', { itaSnapshot: snapshot }
        );
        expect(out.metas[0]._itaBadge).toBe(true);
    });

    test('un film senza riga nell\'artefatto non prende il badge', async () => {
        const out = await applyPostCacheBadges(
            { metas: [item(9003, 'en', 'Not in the artifact')] },
            { profiles: [{ id: 'p1', settings: {} }], activeProfileId: 'p1', context: {} },
            'http://localhost:7000', null, 'movie', 'preset_test', { itaSnapshot: snapshot }
        );
        expect(out.metas[0]._itaBadge).toBe(false);
    });
});
