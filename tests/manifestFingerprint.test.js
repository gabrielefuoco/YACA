const { buildManifestFingerprint } = require('../src/stremio');

function makeConfig() {
    return {
        activeProfileId: 'profile-a',
        profiles: [
            {
                id: 'global',
                name: 'Generale',
                catalogs: [],
                raw_ui_state: { selectedPresets: [], catalogOrder: [] },
                settings: {
                    typeSelectors: { film: false, serie: false, anime: null },
                    kidsMode: false
                }
            },
            {
                id: 'profile-a',
                name: 'Profilo A',
                catalogs: [
                    { id: 'movie-one', name: 'Film uno', type: 'movie', isAnime: false },
                    { id: 'series-one', name: 'Serie uno', type: 'series', isAnime: false }
                ],
                raw_ui_state: {
                    selectedPresets: ['yaca_mondi_movies'],
                    catalogOrder: ['movie-one', 'series-one']
                },
                settings: {
                    typeSelectors: { film: true, serie: true, anime: null },
                    kidsMode: false
                },
                dna: { genres: { drama: 10 } }
            },
            {
                id: 'profile-b',
                name: 'Profilo B',
                catalogs: [{ id: 'anime-one', name: 'Anime uno', type: 'anime', isAnime: true }],
                raw_ui_state: { selectedPresets: [], catalogOrder: ['anime-one'] },
                settings: {
                    typeSelectors: { film: false, serie: false, anime: 'only' },
                    kidsMode: true
                }
            }
        ],
        customCatalogs: [
            { id: 'custom-one', name: 'Custom uno', type: 'movie' }
        ]
    };
}

describe('buildManifestFingerprint', () => {
    it('is stable for identical configurations and independent of object key order', () => {
        const first = makeConfig();
        const second = makeConfig();
        second.profiles[1].settings.typeSelectors = {
            anime: null,
            serie: true,
            film: true
        };

        expect(buildManifestFingerprint(first)).toBe(buildManifestFingerprint(second));
        expect(buildManifestFingerprint(first)).toMatch(/^[a-f0-9]{64}$/);
    });

    it('ignores secrets, versions, DNA, weights, prompts and catalog query filters', () => {
        const base = makeConfig();
        const changed = makeConfig();
        changed.configVersion = 'another-url-version';
        changed.apiKeys = { tmdb: 'new-key', stremio: 'new-auth-key' };
        changed.profiles[1].dna = { genres: { comedy: 99 } };
        changed.profiles[1].settings.weights = { relevance: 999 };
        changed.profiles[1].raw_ui_state.newPrompts = ['un prompt nuovo'];
        changed.profiles[1].catalogs[0].filters = { genres: [99] };
        changed.profiles[1].catalogs[0].queries = [{ with_genres: '18' }];

        expect(buildManifestFingerprint(changed)).toBe(buildManifestFingerprint(base));
    });

    test.each([
        ['catalog selection', config => config.profiles[1].catalogs.push({
            id: 'movie-two', name: 'Film due', type: 'movie'
        })],
        ['catalog ordering', config => { config.profiles[1].catalogs.reverse(); }],
        ['type selectors', config => {
            config.profiles[1].settings.typeSelectors.anime = 'exclude';
        }],
        ['kidsMode', config => { config.profiles[1].settings.kidsMode = true; }],
        ['active profile', config => { config.activeProfileId = 'profile-b'; }],
        ['custom catalogs', config => config.customCatalogs.push({
            id: 'custom-two', name: 'Custom due', type: 'series'
        })],
        ['shelf addition', config => {
            config.profiles[1].shelves = [{ catalog_id: 'yaca_1401_series', nome: 'Western' }];
        }]
    ])('changes when the manifest input changes: %s', (_label, mutate) => {
        const base = makeConfig();
        const changed = makeConfig();
        mutate(changed);

        expect(buildManifestFingerprint(changed)).not.toBe(buildManifestFingerprint(base));
    });

    it('changes when a profile shelf name or id changes', () => {
        const base = makeConfig();
        base.profiles[1].shelves = [
            { catalog_id: 'yaca_1401_series', nome: 'Western contemporaneo' }
        ];
        const changed = makeConfig();
        changed.profiles[1].shelves = [
            { catalog_id: 'yaca_1401_series', nome: 'Frontiera americana' }
        ];

        expect(buildManifestFingerprint(changed)).not.toBe(buildManifestFingerprint(base));
    });

    it('changes when an option of the catalog menus changes (sortBy / lingua)', () => {
        // La sonda sugli extra dei preset: senza, aggiungere una voce a `sortBy` o a `lingua`
        // non muove la firma, `configVersion` resta fermo e Stremio non ricarica il manifest.
        const original = jest.requireActual('../src/stremio/manifest');
        const base = buildManifestFingerprint(makeConfig());

        jest.isolateModules(() => {
            jest.doMock('../src/stremio/manifest', () => ({
                ...original,
                getCatalogExtra: () => [
                    { name: 'sortBy', isRequired: false, options: ['Popolarità', 'Solo in italiano'] },
                    { name: 'lingua', isRequired: false, options: ['Tutte', 'Solo italiano'] },
                    { name: 'skip' }
                ]
            }));
            const { buildManifestFingerprint: isolated } = require('../src/stremio/fingerprint');
            expect(isolated(makeConfig())).not.toBe(base);
        });

        jest.dontMock('../src/stremio/manifest');
    });
});
