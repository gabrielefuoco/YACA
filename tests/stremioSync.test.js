const { syncAllStremioData } = require('../src/stremio');
const { stremioClient, stremioLikesClient } = require('../src/stremio/client');
const { syncTraktRatings } = require('../src/clients/trakt');
const UserAccount = require('../src/models/UserAccount');
const ProfileBuilder = require('../src/profile/ProfileBuilder');
const AddonConfig = require('../src/models/AddonConfig');
const TasteProfile = require('../src/models/TasteProfile');

jest.mock('../src/stremio/client');
jest.mock('../src/clients/trakt');
jest.mock('../src/models/UserAccount');
jest.mock('../src/models/AddonConfig');
jest.mock('../src/models/TasteProfile');
jest.mock('../src/profile/ProfileBuilder');

describe('Stremio Sync Integration Tests', () => {
    beforeEach(() => {
        jest.clearAllMocks();
    });

    describe('syncAllStremioData and pushToTrakt', () => {
        it('should sync stremio data and push loved/liked items to Trakt with correct ratings', async () => {
            // Mock getting addon key
            stremioLikesClient.get.mockResolvedValue({ data: 'fake_addon_key' });

            // Mock fetching catalogs
            // This is called 4 times for liked/loved movies/series
            stremioLikesClient.get.mockImplementation(async (url) => {
                if (url.includes('loved') && url.includes('movie')) {
                    return { data: { metas: [{ id: 'tt1111111', type: 'movie' }] } };
                }
                if (url.includes('liked') && url.includes('movie')) {
                    return { data: { metas: [{ id: 'tt2222222', type: 'movie' }] } };
                }
                return { data: { metas: [] } }; // Empty for others
            });

            // Mock fetchStremioLibrary
            stremioClient.post.mockResolvedValue({ data: { result: [] } });

            // Mock DB
            UserAccount.findOne.mockReturnValue({
                lean: jest.fn().mockResolvedValue({
                    userId: 'user1',
                    apiKeys: { trakt: 'trakt_token' },
                    addonUuid: 'uuid123'
                })
            });

            AddonConfig.findOne.mockReturnValue({
                lean: jest.fn().mockResolvedValue({
                    uuid: 'uuid123',
                    profiles: [{ id: 'global', name: 'Global' }]
                })
            });

            AddonConfig.findOneAndUpdate.mockResolvedValue({});
            TasteProfile.findOne.mockResolvedValue({ owner: 'user1' });
            
            ProfileBuilder.syncStremioData.mockResolvedValue(true);
            syncTraktRatings.mockResolvedValue();

            const result = await syncAllStremioData('user1', 'auth_key', 'global');

            expect(result.success).toBe(true);
            
            // Verify Trakt sync called with correct ratings
            expect(syncTraktRatings).toHaveBeenCalledWith(
                'trakt_token',
                expect.arrayContaining([
                    expect.objectContaining({ rating: 10, movie: { ids: { imdb: 'tt1111111' } } }),
                    expect.objectContaining({ rating: 8, movie: { ids: { imdb: 'tt2222222' } } })
                ])
            );
        });
    });
});
