/**
 * Ticket 05 — chiavi, cache e storia sono PER PROFILO.
 *
 * - `chiaveCacheScaffali` è l'id del profilo (nessun suffisso `::modo`);
 * - `buildShelfCacheKey` non ha `modo`; l'id dell'istantanea entra solo quando esiste;
 * - `TasteProfile` e la cronologia vivono per (owner, profilo);
 * - due profili dello stesso account non si scambiano le righe;
 * - la sincronizzazione Stremio fa fan-out su tutti i profili dell'account.
 */

const { buildShelfCacheKey, chiaveCacheScaffali, CHIAVE_VERSIONE } = require('../src/cache/shelfKey');
const { contestoCronologia } = require('../src/library/reader');
const { buildManifest } = require('../src/stremio');
const ProfileBuilder = require('../src/profile/ProfileBuilder');
const AddonConfig = require('../src/models/AddonConfig');
const UserAccount = require('../src/models/UserAccount');

const semi = [
    { key: 'movie:603', plays: 2, eta_giorni: 10, medium: 'movie' },
    { key: 'tv:1396', plays: 1, eta_giorni: 4, medium: 'series' }
];
const versioni = { artefatto: 'a1', ricetta: 'r1' };

describe('La chiave degli scaffali è il profilo', () => {
    it('nessun suffisso di modalità: due profili hanno chiavi diverse, lo stesso profilo la stessa', () => {
        expect(chiaveCacheScaffali('pA')).toBe('pA');
        expect(chiaveCacheScaffali('pA')).toBe(chiaveCacheScaffali('pA'));
        expect(chiaveCacheScaffali('pA')).not.toBe(chiaveCacheScaffali('pB'));
        expect(chiaveCacheScaffali('pA')).not.toContain('::');
    });

    it('senza profilo la chiave non esiste (null), non un profilo inventato', () => {
        expect(chiaveCacheScaffali(null)).toBeNull();
        expect(chiaveCacheScaffali(undefined)).toBeNull();
        expect(chiaveCacheScaffali('')).toBeNull();
    });

    it('buildShelfCacheKey non ha il campo `modo`: la modalità non esiste più', () => {
        const base = buildShelfCacheKey({ semi, medium: 'movie', opzioni: { cozy: 0.3 }, cap: 60, n: 16, versioni });
        const conModo = buildShelfCacheKey({ semi, medium: 'movie', opzioni: { cozy: 0.3 }, cap: 60, n: 16, versioni, modo: 'film' });

        expect(conModo).toBe(base);
        expect(typeof base).toBe('string');
        expect(base).toMatch(/^[a-f0-9]{64}$/);
    });

    it('l\'id dell\'istantanea entra nella chiave solo quando esiste (ticket 16)', () => {
        const senza = buildShelfCacheKey({ semi, medium: 'movie', opzioni: null, cap: 60, n: 16, versioni });
        const vuota = buildShelfCacheKey({ semi, medium: 'movie', opzioni: null, cap: 60, n: 16, versioni, istantanea: null });
        const conUna = buildShelfCacheKey({ semi, medium: 'movie', opzioni: null, cap: 60, n: 16, versioni, istantanea: 'ist_1' });
        const conAltra = buildShelfCacheKey({ semi, medium: 'movie', opzioni: null, cap: 60, n: 16, versioni, istantanea: 'ist_2' });

        expect(vuota).toBe(senza);
        expect(conUna).not.toBe(senza);
        expect(conUna).not.toBe(conAltra);
        expect(CHIAVE_VERSIONE).toBe(3);
    });
});

describe('La cronologia torna al profilo', () => {
    it('contestoCronologia restituisce l\'id del profilo, non collassa su global', () => {
        expect(contestoCronologia('pA1')).toBe('pA1');
        expect(contestoCronologia('pA2')).toBe('pA2');
        expect(contestoCronologia('pA1')).not.toBe(contestoCronologia('pA2'));
        expect(contestoCronologia('pA1')).not.toBe('global');
    });

    it('senza profilo resta la chiave di ultima istanza, senza inventare un profilo', () => {
        expect(contestoCronologia(null)).toBe('global');
    });
});

describe('Due profili dello stesso account non si scambiano le righe', () => {
    it('il manifest del profilo attivo dichiara i SUOI cataloghi, non quelli dell\'altro', () => {
        const config = {
            activeProfileId: 'pA1',
            profiles: [
                { id: 'pA1', name: 'Generale', tipo: 'generale', catalogs: [{ id: 'preset_pop_movies', ordine: 0 }] },
                { id: 'pA2', name: 'Anime', tipo: 'anime', catalogs: [{ id: 'yaca_watchlist_anime', ordine: 0 }] }
            ],
            customCatalogs: []
        };

        const idsA = buildManifest(config, 'http://x', 'u', { shelves: [] }).catalogs.map(c => c.id);
        expect(idsA).toContain('preset_pop_movies');
        expect(idsA).not.toContain('yaca_watchlist_anime');

        const idsB = buildManifest({ ...config, activeProfileId: 'pA2' }, 'http://x', 'u', { shelves: [] })
            .catalogs.map(c => c.id);
        expect(idsB).toContain('yaca_watchlist_anime');
        expect(idsB).not.toContain('preset_pop_movies');
    });

    it('la cache RAM degli scaffali è per profilo: due profili, due voci', () => {
        const { setCachedProfileShelves, getCachedProfileShelves, clearCachedProfileShelves } = require('../src/pool');
        // Le versioni del grafo sono parte della chiave della cache RAM: senza, la lettura
        // fa bypass (per progetto).
        jest.spyOn(require('../src/clients/graphClient'), 'getGraphHealthVersionsCached')
            .mockReturnValue({ artefatto: 'a', ricetta: 'r' });
        clearCachedProfileShelves();

        setCachedProfileShelves('pA1', [{ catalog_id: 'yaca_1_movie', medium: 'movie' }], 'movie');
        setCachedProfileShelves('pA2', [{ catalog_id: 'yaca_2_movie', medium: 'movie' }], 'movie');

        expect(getCachedProfileShelves('pA1', 'movie')[0].catalog_id).toBe('yaca_1_movie');
        expect(getCachedProfileShelves('pA2', 'movie')[0].catalog_id).toBe('yaca_2_movie');
        clearCachedProfileShelves();
    });
});

describe('La sincronizzazione Stremio fa fan-out su tutti i profili', () => {
    beforeEach(() => {
        jest.restoreAllMocks();
        jest.spyOn(UserAccount, 'findOne').mockReturnValue({
            lean: jest.fn().mockResolvedValue({ userId: 'utente-A', addonUuid: 'addon-A' })
        });
        jest.spyOn(AddonConfig, 'findOne').mockReturnValue({
            lean: jest.fn().mockResolvedValue({
                uuid: 'addon-A',
                profiles: [
                    { id: 'pA1', name: 'Generale', tipo: 'generale' },
                    { id: 'pA2', name: 'Bambini', tipo: 'bambini' },
                    { id: 'pA3', name: 'Anime', tipo: 'anime' }
                ]
            })
        });
    });

    it('i contesti di scrittura sono tutti i profili dell\'account', async () => {
        const contesti = await ProfileBuilder._contestiStremio('utente-A', 'pA1');
        expect(contesti).toEqual(['pA1', 'pA2', 'pA3']);
    });

    it('se l\'account non è leggibile resta il profilo richiesto', async () => {
        jest.spyOn(AddonConfig, 'findOne').mockReturnValue({
            lean: jest.fn().mockResolvedValue(null)
        });
        const contesti = await ProfileBuilder._contestiStremio('utente-A', 'pA1');
        expect(contesti).toEqual(['pA1']);
    });
});
