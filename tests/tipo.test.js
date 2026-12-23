/**
 * Ticket 03 — le leve dei tre tipi di profilo (`generale | anime | bambini`).
 *
 * `derivaLeve(tipo)` è la sorgente unica: i booleani (kids, politica anime, isolamento
 * dei semi) sono USCITE e non si scrivono a mano. Le decisioni scritte qui:
 * - `generale` include gli anime (come la vecchia modalità generale = tutto);
 * - `anime` restringe l'USCITA, non l'ingresso: i semi restano tutta la storia;
 * - `bambini` isola anche i SEMI (la libreria dell'account non diventa mai un suo seme).
 */

jest.mock('../src/library', () => {
    const actual = jest.requireActual('../src/library');
    return { ...actual, semiDi: jest.fn() };
});

// Le impressioni leggono Mongo: qui si misura la derivazione delle leve, non il decadimento.
jest.mock('../src/pool/impressioni', () => ({
    applicaDecadimento: jest.fn(async ({ assigned }) => ({
        assigned,
        statistiche: { titoli: 0, cataloghi: 0, riposati: 0, spostamenti: 0, giorniMedi: 0, righeNonOrdinate: 0 }
    }))
}));

// Il contesto del profilo (TasteProfile/AddonConfig) è letto dal mock: qui si misura
// la derivazione delle leve, non l'accesso a Mongo.
jest.mock('../src/profile/profileContext', () => ({
    fetchProfileContext: jest.fn().mockResolvedValue({ profile: {}, user: {} }),
    getTasteProfile: jest.fn().mockResolvedValue(null),
    touchTasteProfile: jest.fn().mockResolvedValue(null)
}));

jest.mock('../src/clients/graphClient', () => {
    const actual = jest.requireActual('../src/clients/graphClient');
    return {
        ...actual,
        getGraphHealthVersions: jest.fn().mockResolvedValue({ artefatto: 'a', ricetta: 'r' }),
        getGraphHealthVersionsCached: jest.fn().mockReturnValue({ artefatto: 'a', ricetta: 'r' }),
        scaffali: jest.fn().mockResolvedValue({ scaffali: [] })
    };
});

const cache = require('../src/cache');
const graphClient = require('../src/clients/graphClient');
const library = require('../src/library');
const { getHeroPool } = require('../src/pool');
const {
    TIPI,
    TIPO_DEFAULT,
    derivaLeve,
    isTipoValido,
    normalizzaTipo,
    tipoDiProfilo,
    selettoriDaLeve
} = require('../src/profile/tipo');
const { contestoDi } = require('../src/profile');
const AddonConfig = require('../src/models/AddonConfig');
const UserAccount = require('../src/models/UserAccount');

describe('derivaLeve: la tabella dei tre tipi', () => {
    it.each([
        ['generale', { medium: null, anime: 'neutral', kids: false, isolaSemi: false }],
        ['anime', { medium: null, anime: 'only', kids: false, isolaSemi: false }],
        ['bambini', { medium: null, anime: 'neutral', kids: true, isolaSemi: true }]
    ])('%s -> %j', (tipo, attese) => {
        expect(derivaLeve(tipo)).toEqual(attese);
    });

    it('i tipi sono esattamente tre: film e serie non sono più caselle', () => {
        expect(TIPI).toEqual(['generale', 'anime', 'bambini']);
        expect(isTipoValido('film')).toBe(false);
        expect(isTipoValido('serie')).toBe(false);
        expect(derivaLeve('generale').medium).toBeNull();
    });

    it('rifiuta un tipo sconosciuto invece di indovinare', () => {
        expect(() => derivaLeve('documentari')).toThrow(TypeError);
        expect(() => derivaLeve('film')).toThrow(TypeError);
    });

    it('restituisce una copia: mutare il risultato non cambia la tabella', () => {
        const leve = derivaLeve('anime');
        leve.anime = 'neutral';
        expect(derivaLeve('anime').anime).toBe('only');
    });

    it('un profilo senza tipo (o con un tipo invalido) è `generale`', () => {
        expect(tipoDiProfilo({})).toBe(TIPO_DEFAULT);
        expect(tipoDiProfilo({ tipo: 'film' })).toBe('generale');
        expect(tipoDiProfilo({ tipo: 'Anime' })).toBe('anime');
        expect(normalizzaTipo(' BAMBINI ')).toBe('bambini');
    });

    it('i selettori sono una proiezione delle leve, non una seconda tabella', () => {
        expect(selettoriDaLeve(derivaLeve('generale'))).toEqual({ film: true, serie: true, anime: 'neutral' });
        expect(selettoriDaLeve(derivaLeve('anime'))).toEqual({ film: true, serie: true, anime: 'only' });
        expect(selettoriDaLeve(derivaLeve('bambini'))).toEqual({ film: true, serie: true, anime: 'neutral' });
    });
});

describe('Il pool legge le leve dal tipo, mai da booleani scritti a mano', () => {
    const profilo = (tipo) => ({
        activeProfileId: 'p1',
        profiles: [{ id: 'p1', name: tipo, tipo, sliders: { tonalita: 0, notorieta: 0 } }],
        customCatalogs: []
    });

    beforeEach(() => {
        jest.restoreAllMocks();
        // La cache RAM degli scaffali è condivisa fra i test: senza pulirla il secondo
        // leggerebbe le righe del primo.
        require('../src/cache/cacheInstances').shelvesCache.clear();
        require('../src/pool').clearCachedProfileShelves();
        graphClient.scaffali.mockClear();
        library.semiDi.mockClear();
        jest.spyOn(cache, 'leggi').mockResolvedValue({ value: null, status: 'miss' });
        jest.spyOn(cache, 'scrivi').mockResolvedValue(undefined);
        library.semiDi.mockResolvedValue({
            seeds: new Map([[603, 5]]),
            counts: { loved: 1, liked: 0, watched: 0, library: 0 }
        });
        graphClient.scaffali.mockResolvedValue({
            scaffali: [{ catalog_id: 'yaca_mondi_movies', nome: 'I tuoi mondi', medium: 'movie', titoli: [] }]
        });
    });

    it('un profilo `anime` non perde i semi non-anime: restringe l\'uscita, non l\'ingresso', async () => {
        await getHeroPool({
            userId: 'u1',
            context: 'p1',
            mediaType: 'movie',
            userConfig: profilo('anime'),
            // Parametri contraddittori: il tipo è l'unica fonte.
            kidsMode: true,
            typeSelectors: { anime: 'exclude' }
        });

        const opzioni = graphClient.scaffali.mock.calls.at(-1)[1].opzioni;
        expect(opzioni.filtri).toEqual({ anime: 'only', kids: false });
        // I semi arrivano tutti: nessun filtro sui generi dei semi, solo l'uscita è filtrata.
        const semiInviati = graphClient.scaffali.mock.calls.at(-1)[0];
        expect(semiInviati.length).toBeGreaterThan(0);
        expect(semiInviati.every(s => s.anime === undefined)).toBe(true);
        // Il tipo non isola i semi: la lettura della libreria resta attiva.
        expect(library.semiDi.mock.calls.at(-1)[0].isolaSemi).toBe(false);
    });

    it('un profilo `bambini` isola anche i semi: niente libreria dell\'account', async () => {
        await getHeroPool({
            userId: 'u1',
            context: 'p1',
            mediaType: 'movie',
            userConfig: profilo('bambini')
        });

        const opzioni = graphClient.scaffali.mock.calls.at(-1)[1].opzioni;
        expect(opzioni.filtri).toEqual({ anime: null, kids: true });
        expect(opzioni.kids).toBe(true);
        expect(library.semiDi.mock.calls.at(-1)[0].isolaSemi).toBe(true);
    });

    it('un profilo `generale` include gli anime e non isola i semi', async () => {
        await getHeroPool({
            userId: 'u1',
            context: 'p1',
            mediaType: 'movie',
            userConfig: profilo('generale'),
            typeSelectors: { anime: 'only' }
        });

        const opzioni = graphClient.scaffali.mock.calls.at(-1)[1].opzioni;
        expect(opzioni.filtri).toBeUndefined();
        expect(library.semiDi.mock.calls.at(-1)[0].isolaSemi).toBe(false);
    });
});

describe('Il contesto deriva le leve dal tipo e porta l\'isolamento dei semi', () => {
    it('un profilo Bambini espone kidsMode e isolaSemi, senza scomodare la richiesta', async () => {
        jest.spyOn(UserAccount, 'findOne').mockReturnValue({
            lean: jest.fn().mockResolvedValue({ userId: 'u1', addonUuid: 'uuid-b' })
        });
        jest.spyOn(AddonConfig, 'findOne').mockReturnValue({
            lean: jest.fn().mockResolvedValue({
                uuid: 'uuid-b',
                config: { activeProfileId: 'p-b' },
                profiles: [{ id: 'p-b', name: 'Bambini', tipo: 'bambini', sliders: { tonalita: 0, notorieta: 0 } }]
            })
        });

        const ctx = await contestoDi({ userId: 'u1', profileId: 'p-b', richiesta: { kidsMode: false } });

        expect(ctx.tipo).toBe('bambini');
        expect(ctx.kidsMode).toBe(true);
        expect(ctx.isolaSemi).toBe(true);
    });
});

