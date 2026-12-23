const UserConfig = require('../src/models/UserConfig');
const UserAccount = require('../src/models/UserAccount');
const AddonConfig = require('../src/models/AddonConfig');
const { buildManifestFingerprint } = require('../src/stremio');

jest.mock('../src/models/UserAccount');
jest.mock('../src/models/AddonConfig');
jest.mock('nanoid', () => ({
    nanoid: jest.fn(() => 'generated-version')
}));

function makeManifestConfig(overrides = {}) {
    return {
        activeProfileId: 'profile-a',
        profiles: [
            {
                id: 'profile-zero',
                name: 'Generale',
                tipo: 'generale',
                catalogs: [],
                raw_ui_state: { selectedPresets: [], catalogOrder: [] },
                settings: {}
            },
            {
                id: 'profile-a',
                name: 'Profilo A',
                tipo: 'generale',
                catalogs: [{ id: 'movie-one', ordine: 0 }],
                raw_ui_state: { selectedPresets: [], catalogOrder: ['movie-one'] },
                settings: {}
            },
            {
                id: 'profile-b',
                name: 'Profilo B',
                tipo: 'anime',
                catalogs: [{ id: 'anime-one', ordine: 0 }],
                raw_ui_state: { selectedPresets: [], catalogOrder: ['anime-one'] },
                settings: {}
            }
        ],
        customCatalogs: [],
        ...overrides
    };
}

describe('UserConfig manifest configVersion', () => {
    let existingConfig;
    let existingAccount;

    beforeEach(() => {
        jest.clearAllMocks();

        const manifestConfig = makeManifestConfig();
        existingConfig = {
            uuid: 'addon-test',
            profiles: manifestConfig.profiles,
            customCatalogs: manifestConfig.customCatalogs,
            config: {
                activeProfileId: manifestConfig.activeProfileId,
                configVersion: 'version-one',
                manifestFingerprint: buildManifestFingerprint(manifestConfig)
            }
        };
        existingAccount = {
            userId: 'user-test',
            addonUuid: 'addon-test',
            apiKeys: { tmdb: 'old-key' }
        };

        UserAccount.findOne.mockResolvedValue(existingAccount);
        AddonConfig.findOne.mockReturnValue({
            lean: jest.fn().mockResolvedValue(existingConfig)
        });
        UserAccount.findOneAndUpdate.mockImplementation(async (_query, update) => ({
            ...existingAccount,
            apiKeys: {
                ...existingAccount.apiKeys,
                ...Object.fromEntries(
                    Object.entries(update.$set || {})
                        .filter(([key]) => key.startsWith('apiKeys.'))
                        .map(([key, value]) => [key.slice('apiKeys.'.length), value])
                )
            }
        }));
        AddonConfig.findOneAndUpdate.mockImplementation(async (_query, update) => {
            const nextConfig = { ...existingConfig.config };
            for (const [key, value] of Object.entries(update.$set || {})) {
                if (key.startsWith('config.')) nextConfig[key.slice('config.'.length)] = value;
            }
            return {
                ...existingConfig,
                profiles: update.$set?.profiles ?? existingConfig.profiles,
                customCatalogs: update.$set?.customCatalogs ?? existingConfig.customCatalogs,
                config: nextConfig
            };
        });
    });

    it('keeps configVersion for API-key-only saves and establishes a legacy baseline', async () => {
        const legacyFingerprint = existingConfig.config.manifestFingerprint;
        delete existingConfig.config.manifestFingerprint;

        const result = await UserConfig.saveUser({
            userId: 'user-test',
            apiKeys: { tmdb: 'new-key' }
        });

        const configUpdate = AddonConfig.findOneAndUpdate.mock.calls[0][1].$set;
        expect(configUpdate['config.configVersion']).toBe('version-one');
        expect(configUpdate['config.manifestFingerprint']).toBe(legacyFingerprint);
        expect(result.config.configVersion).toBe('version-one');
    });

    it('keeps configVersion when a resave changes only non-manifest data', async () => {
        const incomingProfiles = JSON.parse(JSON.stringify(existingConfig.profiles));
        incomingProfiles[1].raw_ui_state.newPrompts = ['un prompt che il manifest non legge'];
        incomingProfiles[1].dna = { genres: { drama: 999 } };
        incomingProfiles[1].settings.scoringWeights = { action: 999 };
        incomingProfiles[1].sliders = { tonalita: 0.5, notorieta: -0.5 };

        const result = await UserConfig.saveUser({
            userId: 'user-test',
            profiles: incomingProfiles
        });

        const configUpdate = AddonConfig.findOneAndUpdate.mock.calls[0][1].$set;
        expect(configUpdate['config.configVersion']).toBe('version-one');
        expect(result.config.configVersion).toBe('version-one');
    });

    it('creates a new configVersion when the profile type changes', async () => {
        const incomingProfiles = JSON.parse(JSON.stringify(existingConfig.profiles));
        incomingProfiles[1].tipo = 'bambini';

        const result = await UserConfig.saveUser({
            userId: 'user-test',
            profiles: incomingProfiles
        });

        const configUpdate = AddonConfig.findOneAndUpdate.mock.calls[0][1].$set;
        expect(configUpdate['config.configVersion']).toBe('generated-version');
        expect(configUpdate['config.manifestFingerprint']).not.toBe(
            existingConfig.config.manifestFingerprint
        );
        expect(result.config.configVersion).toBe('generated-version');
    });

    it('creates a new configVersion when the active profile changes', async () => {
        const result = await UserConfig.saveUser({
            userId: 'user-test',
            config: { activeProfileId: 'profile-b' }
        });

        expect(AddonConfig.findOneAndUpdate.mock.calls[0][1].$set['config.configVersion'])
            .toBe('generated-version');
        expect(result.config.configVersion).toBe('generated-version');
    });

    it('initializes a version and fingerprint for a new addon config', async () => {
        UserAccount.findOne.mockResolvedValue(null);
        UserAccount.findOneAndUpdate.mockResolvedValue({
            userId: 'new-user',
            addonUuid: 'new-addon',
            apiKeys: {}
        });
        AddonConfig.findOneAndUpdate.mockResolvedValue({
            uuid: 'new-addon',
            profiles: [],
            customCatalogs: [],
            config: {
                activeProfileId: 'profile-nuovo',
                configVersion: 'generated-version',
                manifestFingerprint: 'a'.repeat(64)
            }
        });

        const result = await UserConfig.saveUser({
            userId: 'new-user',
            config: { activeProfileId: 'global' }
        });

        expect(result.config.configVersion).toBe('generated-version');
        expect(result.config.manifestFingerprint).toMatch(/^[a-f0-9]{64}$/);
    });
});
