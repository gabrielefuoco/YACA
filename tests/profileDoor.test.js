const mongoose = require('mongoose');
const {
    selettoriEffettivi,
    profiloDi,
    profiliDi,
    contestoDi,
    risolviProfiloAttivo,
} = require('../src/profile');

jest.mock('../src/models/UserAccount');
jest.mock('../src/models/AddonConfig');
const UserAccount = require('../src/models/UserAccount');
const AddonConfig = require('../src/models/AddonConfig');

describe('Profile Module Door (Ticket 21)', () => {
    beforeEach(() => {
        jest.clearAllMocks();
    });

    describe('selettoriEffettivi (pure function)', () => {
        it('returns neutral anime policy and default selectors for empty profile and request', () => {
            const result = selettoriEffettivi(null, null);
            expect(result).toEqual({
                anime: 'neutral'
            });
        });

        it('direct request selectors override profile settings', () => {
            const profile = {
                settings: {
                    typeSelectors: { anime: 'exclude', movie: true }
                }
            };
            const request = {
                typeSelectors: { anime: 'only', series: true }
            };
            const result = selettoriEffettivi(profile, request);
            expect(result).toEqual({
                anime: 'only',
                movie: true,
                series: true
            });
        });

        it('forces anime policy to neutral when kidsMode is active and no manual anime selector is set', () => {
            const profile = {
                settings: {
                    kidsMode: true
                },
                compiledVectors: {
                    V_final: { 'g:16': 5, 'g:18': 95 } // would be exclude in adult mode
                }
            };
            const result = selettoriEffettivi(profile, {});
            expect(result.anime).toBe('neutral');

            const profileAdult = {
                settings: {},
                compiledVectors: {
                    V_final: { 'g:16': 5, 'g:18': 95 }
                }
            };
            const reqKids = { kidsMode: true };
            const resultKids = selettoriEffettivi(profileAdult, reqKids);
            expect(resultKids.anime).toBe('neutral');
        });

        it('defaults anime policy to neutral when no manual selector exists', () => {
            const profileWithoutSelector = {
                settings: {}
            };
            expect(selettoriEffettivi(profileWithoutSelector, null).anime).toBe('neutral');
        });
    });

    describe('profiloDi (raw profile)', () => {
        it('returns raw profile without modifying or calculating effective fields', async () => {
            UserAccount.findOne.mockReturnValue({
                lean: jest.fn().mockResolvedValue({ userId: 'u1', addonUuid: 'uuid-1' })
            });
            AddonConfig.findOne.mockReturnValue({
                lean: jest.fn().mockResolvedValue({
                    uuid: 'uuid-1',
                    profiles: [
                        { id: 'global', name: 'Generale', settings: { kidsMode: false, typeSelectors: { anime: 'only' } } },
                        { id: 'kids', name: 'Bambini', settings: { kidsMode: true } }
                    ]
                })
            });

            const raw = await profiloDi({ userId: 'u1', profileId: 'kids' });
            expect(raw.id).toBe('kids');
            expect(raw.name).toBe('Bambini');
            expect(raw.settings.kidsMode).toBe(true);
            // It is raw: selettoriEffettivi is NOT computed inside profiloDi
            expect(raw.selettoriEffettivi).toBeUndefined();
        });

        it('ricade sul profilo di ripiego se l\'account non ha profili', async () => {
            UserAccount.findOne.mockReturnValue({
                lean: jest.fn().mockResolvedValue({ userId: 'u1', addonUuid: 'uuid-1' })
            });
            AddonConfig.findOne.mockReturnValue({
                lean: jest.fn().mockResolvedValue({
                    uuid: 'uuid-1',
                    profiles: []
                })
            });

            const raw = await profiloDi({ userId: 'u1', profileId: 'non-existent' });
            expect(typeof raw.id).toBe('string');
            expect(raw.id).not.toBe('global');
            expect(raw.name).toBe('Generale');
            expect(raw.tipo).toBe('generale');
        });
    });

    describe('contestoDi ({ userId, profileId?, richiesta? })', () => {
        it('produce il contesto completo: tipo, leve e cursori del profilo', async () => {
            UserAccount.findOne.mockReturnValue({
                lean: jest.fn().mockResolvedValue({ userId: 'u1', addonUuid: 'uuid-abc' })
            });
            AddonConfig.findOne.mockReturnValue({
                lean: jest.fn().mockResolvedValue({
                    uuid: 'uuid-abc',
                    config: { activeProfileId: 'cinema' },
                    profiles: [
                        {
                            id: 'cinema',
                            name: 'Cinema',
                            tipo: 'anime',
                            sliders: { tonalita: 0.8, notorieta: -0.5 },
                            settings: { onlyIta: false }
                        }
                    ]
                })
            });

            const ctx = await contestoDi({ userId: 'u1' });
            expect(ctx).toMatchObject({
                userId: 'u1',
                profileId: 'cinema',
                addonUuid: 'uuid-abc',
                tipo: 'anime',
                kidsMode: false
            });
            expect(ctx.leve).toEqual({ medium: null, anime: 'only', kids: false, isolaSemi: false });
            expect(ctx.selettoriEffettivi).toEqual({ film: true, serie: true, anime: 'only' });
            // I cursori sono del profilo, esposti come opzioni del grafo (un nome solo in uscita).
            expect(ctx.sliders).toEqual({ cozy: 0.8, canone: -0.5 });
        });

        it('le leve vengono dal TIPO: la richiesta non può sovrascriverle', async () => {
            UserAccount.findOne.mockReturnValue({
                lean: jest.fn().mockResolvedValue({ userId: 'u1', addonUuid: 'uuid-abc' })
            });
            AddonConfig.findOne.mockReturnValue({
                lean: jest.fn().mockResolvedValue({
                    uuid: 'uuid-abc',
                    profiles: [
                        {
                            id: 'p-bambini',
                            name: 'Bambini',
                            tipo: 'bambini',
                            sliders: { tonalita: 0, notorieta: 0 }
                        }
                    ]
                })
            });

            const ctx = await contestoDi({
                userId: 'u1',
                profileId: 'p-bambini',
                richiesta: { kidsMode: false, typeSelectors: { anime: 'only' } }
            });

            expect(ctx.tipo).toBe('bambini');
            expect(ctx.kidsMode).toBe(true);
            expect(ctx.selettoriEffettivi).toEqual({ film: true, serie: true, anime: 'neutral' });
        });
    });

    describe('Invariant «almeno uno» & commands', () => {
        it('profiliDi garantisce almeno un profilo (di ripiego) quando l\'account non ne ha', async () => {
            UserAccount.findOne.mockReturnValue({
                lean: jest.fn().mockResolvedValue({ userId: 'u1', addonUuid: 'uuid-1' })
            });
            AddonConfig.findOne.mockReturnValue({
                lean: jest.fn().mockResolvedValue({
                    uuid: 'uuid-1',
                    profiles: []
                })
            });

            const list = await profiliDi('u1');
            expect(list.length).toBeGreaterThanOrEqual(1);
            expect(list[0].id).not.toBe('global');
            expect(list[0].name).toBe('Generale');
        });

        it('risolviProfiloAttivo: requested → activeProfileId → primo, con un ripiego stabile', () => {
            expect(typeof risolviProfiloAttivo()).toBe('string');
            expect(risolviProfiloAttivo()).toBe(risolviProfiloAttivo({}));
            expect(risolviProfiloAttivo()).not.toBe('global');
            expect(risolviProfiloAttivo({ activeProfileId: 'custom-1' })).toBe('custom-1');
            expect(risolviProfiloAttivo({
                addonConfig: { config: { activeProfileId: 'from-config' } }
            })).toBe('from-config');
            expect(risolviProfiloAttivo({
                addonConfig: { profiles: [{ id: 'first-prof' }] }
            })).toBe('first-prof');
        });

    });
});
