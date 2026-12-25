const test = require('node:test');
const assert = require('node:assert/strict');

const TmdbDumpClient = require('../tmdbDumpClient');

const { resolveIngestTitle } = TmdbDumpClient;

test('resolveIngestTitle: picks English title for non-Latin titles with an en translation', () => {
    const cases = [
        {
            lang: 'ko',
            isMovie: true,
            data: {
                title: '기생충',
                original_title: '기생충',
                original_language: 'ko',
                translations: {
                    translations: [
                        { iso_639_1: 'en', iso_3166_1: 'US', data: { title: 'Parasite' } }
                    ]
                }
            },
            expected: { title: 'Parasite', title_en: 'Parasite' }
        },
        {
            lang: 'ko (tv)',
            isMovie: false,
            data: {
                name: '오징어 게임',
                original_name: '오징어 게임',
                original_language: 'ko',
                translations: {
                    translations: [
                        { iso_639_1: 'en', iso_3166_1: 'US', data: { name: 'Squid Game' } }
                    ]
                }
            },
            expected: { title: 'Squid Game', title_en: 'Squid Game' }
        },
        {
            lang: 'ru',
            isMovie: true,
            data: {
                title: 'Иди и смотри',
                original_title: 'Иди и смотри',
                original_language: 'ru',
                translations: {
                    translations: [
                        { iso_639_1: 'en', iso_3166_1: 'US', data: { title: 'Come and See' } }
                    ]
                }
            },
            expected: { title: 'Come and See', title_en: 'Come and See' }
        },
        {
            lang: 'hi',
            isMovie: true,
            data: {
                title: 'दंगल',
                original_title: 'दंगल',
                original_language: 'hi',
                translations: {
                    translations: [
                        { iso_639_1: 'en', iso_3166_1: 'US', data: { title: 'Dangal' } }
                    ]
                }
            },
            expected: { title: 'Dangal', title_en: 'Dangal' }
        }
    ];

    for (const tc of cases) {
        const result = resolveIngestTitle(tc.data, tc.isMovie);
        assert.deepEqual(result, tc.expected, `failed for ${tc.lang}`);
    }
});

test('resolveIngestTitle: keeps original title when no en translation exists', () => {
    const cases = [
        {
            isMovie: true,
            data: {
                title: '무명 영화',
                original_title: '무명 영화',
                original_language: 'ko',
                translations: { translations: [] }
            },
            expected: { title: '무명 영화', title_en: null }
        },
        {
            isMovie: false,
            data: {
                name: 'Неизвестный сериал',
                original_name: 'Неизвестный сериал',
                original_language: 'ru',
                translations: {
                    translations: [
                        { iso_639_1: 'fr', iso_3166_1: 'FR', data: { name: 'Série inconnue' } }
                    ]
                }
            },
            expected: { title: 'Неизвестный сериал', title_en: null }
        },
        {
            isMovie: true,
            data: {
                title: 'अज्ञात फिल्म',
                original_title: 'अज्ञात फिल्म',
                original_language: 'hi',
                translations: { translations: [] }
            },
            expected: { title: 'अज्ञात फिल्म', title_en: null }
        }
    ];

    for (const tc of cases) {
        assert.deepEqual(resolveIngestTitle(tc.data, tc.isMovie), tc.expected);
    }
});

test('resolveIngestTitle: preserves Italian-first behaviour and Latin/digit titles', () => {
    const withItTranslation = resolveIngestTitle({
        title: 'Parasite',
        original_title: '기생충',
        original_language: 'ko',
        translations: {
            translations: [
                { iso_639_1: 'it', iso_3166_1: 'IT', data: { title: 'Parasite' } },
                { iso_639_1: 'en', iso_3166_1: 'US', data: { title: 'Parasite (US)' } }
            ]
        }
    }, true);
    assert.deepEqual(withItTranslation, { title: 'Parasite', title_en: 'Parasite (US)' });

    const nativeIt = resolveIngestTitle({
        title: 'La vita è bella',
        original_title: 'La vita è bella',
        original_language: 'it',
        translations: {
            translations: [
                { iso_639_1: 'en', iso_3166_1: 'US', data: { title: 'Life Is Beautiful' } }
            ]
        }
    }, true);
    assert.deepEqual(nativeIt, { title: 'La vita è bella', title_en: 'Life Is Beautiful' });

    const numericTitle = resolveIngestTitle({
        title: '2046',
        original_title: '2046',
        original_language: 'zh',
        translations: {
            translations: [
                { iso_639_1: 'en', iso_3166_1: 'US', data: { title: '2046 EN' } }
            ]
        }
    }, true);
    assert.deepEqual(numericTitle, { title: '2046', title_en: '2046 EN' });
});

// TMDB risponde `runtime: 0` quando la durata non la conosce. Nel dump «non lo so» deve essere
// null, non zero: uno zero è un numero e i filtri sulla durata lo leggono come «zero minuti»
// (`durata < 90` pescava 658 film di durata ignota).
test('buildMovieRow: runtime sconosciuto (0 o assente) diventa null', () => {
    const base = {
        id: 1,
        title: 'Film',
        original_title: 'Film',
        original_language: 'en',
        translations: { translations: [] },
        credits: { crew: [] },
        release_dates: { results: [] }
    };
    assert.equal(TmdbDumpClient.buildMovieRow({ ...base, runtime: 0 }).runtime, null);
    assert.equal(TmdbDumpClient.buildMovieRow({ ...base, runtime: undefined }).runtime, null);
    assert.equal(TmdbDumpClient.buildMovieRow({ ...base, runtime: null }).runtime, null);
    assert.equal(TmdbDumpClient.buildMovieRow({ ...base, runtime: 121 }).runtime, 121);
    assert.equal(TmdbDumpClient.buildMovieRow({ ...base, runtime: '95' }).runtime, 95);
});
