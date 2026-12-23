/**
 * Esplora e Cataloghi attivi, lato server (ticket 05/06) — modello a PROFILI.
 *
 * Fissa le regole decise: un catalogo compare solo dove è servibile (per il TIPO del
 * profilo), i gruppi vuoti spariscono, l'attivazione è idempotente e in coda, l'ordine
 * rifiuta id estranei/duplicati/mancanti, e ogni scrittura che tocca il profilo attivo
 * invalida il manifest.
 */

jest.mock('../src/stremio/shelvesResolver', () => ({
    resolveProfileShelves: jest.fn()
}));

const { resolveProfileShelves } = require('../src/stremio/shelvesResolver');
const AddonConfig = require('../src/models/AddonConfig');
const {
    elencaEsplora,
    attivaCatalogo,
    riordinaCataloghi,
    tipoDi,
    servibileNelProfilo
} = require('../src/profile/cataloghiEsplora');
const { derivaLeve } = require('../src/profile/tipo');
const { buildManifestFingerprint } = require('../src/stremio/fingerprint');

const SCAFFALI = [
    { catalog_id: 'yaca_mondi_movies', nome: 'I tuoi mondi', medium: 'movie', slot: 1, anime: false },
    { catalog_id: 'yaca_passi_series', nome: 'Passi fuori', medium: 'series', slot: 2, anime: false }
];

function utente({
    tipo = 'generale',
    catalogs = undefined,
    customCatalogs = [],
    profili = null
} = {}) {
    const profilo = {
        id: 'p1',
        name: 'Profilo',
        tipo,
        ...(catalogs !== undefined ? { catalogs } : {})
    };
    return {
        userId: 'u1',
        addonUuid: 'addon-esplora',
        activeProfileId: 'p1',
        configVersion: 'v1',
        manifestFingerprint: 'fp-vecchia',
        profiles: profili || [profilo],
        customCatalogs
    };
}

function voci(...ids) {
    return ids.map((id, ordine) => ({ id, ordine }));
}

beforeEach(() => {
    jest.restoreAllMocks();
    resolveProfileShelves.mockResolvedValue(SCAFFALI);
    jest.spyOn(AddonConfig, 'updateOne').mockResolvedValue({ matchedCount: 1 });
});

describe('GET: gruppi per profilo', () => {
    it('in un profilo Bambini una creazione non curata non c\'è; in Generale sì', async () => {
        const creazione = [{ id: 'crea-film', name: 'La mia creazione', type: 'movie' }];

        const generale = await elencaEsplora(utente({ tipo: 'generale', customCatalogs: creazione }));
        expect(generale.gruppi.creazioni.map(v => v.id)).toEqual(['crea-film']);
        expect(generale.gruppi.creazioni[0]).toMatchObject({ tipo: 'film', fonte: 'creazione', attivo: false, ordine: null });

        const bambini = await elencaEsplora(utente({ tipo: 'bambini', customCatalogs: creazione }));
        expect(bambini.gruppi).not.toHaveProperty('creazioni');
    });

    it('i suggerimenti sono le righe del resolver del manifest, già ordinate per slot', async () => {
        const risposta = await elencaEsplora(utente());

        expect(resolveProfileShelves).toHaveBeenCalled();
        expect(risposta.gruppi.suggerimenti.map(v => v.id)).toEqual(['yaca_mondi_movies', 'yaca_passi_series']);
        expect(risposta.gruppi.suggerimenti[0]).toMatchObject({ fonte: 'grafo', tipo: 'film' });
        expect(risposta.gruppi.suggerimenti[1]).toMatchObject({ fonte: 'grafo', tipo: 'serie' });
    });

    it('un gruppo senza niente dentro è OMESSO, non restituito come []', async () => {
        resolveProfileShelves.mockResolvedValue([]);
        const risposta = await elencaEsplora(utente());

        expect(risposta.gruppi).not.toHaveProperty('suggerimenti');
        expect(risposta.gruppi).not.toHaveProperty('creazioni');
        expect(Object.values(risposta.gruppi).every(g => Array.isArray(g) && g.length > 0)).toBe(true);
        expect(risposta.profiloId).toBe('p1');
        expect(risposta.tipo).toBe('generale');
    });

    it('la watchlist segue il tipo: in Anime solo quella anime, in Generale tutte e tre', async () => {
        const generale = await elencaEsplora(utente({ tipo: 'generale' }));
        expect(generale.gruppi.watchlist.map(v => v.id)).toEqual([
            'yaca_watchlist_movies',
            'yaca_watchlist_series',
            'yaca_watchlist_anime'
        ]);

        const anime = await elencaEsplora(utente({ tipo: 'anime' }));
        expect(anime.gruppi.watchlist.map(v => v.id)).toEqual(['yaca_watchlist_anime']);
    });

    it('in Bambini restano le righe della persona e i cataloghi curati', async () => {
        const risposta = await elencaEsplora(utente({ tipo: 'bambini' }));

        expect(risposta.gruppi.suggerimenti).toBeDefined();
        expect(risposta.gruppi.watchlist).toBeDefined();
        // «Tutti» in Bambini contiene solo preset curati per l'infanzia.
        expect(risposta.gruppi.tutti.length).toBeGreaterThan(0);
        expect(risposta.gruppi.tutti.every(v => v.tipo === 'bambini' || v.tipo === 'anime')).toBe(true);
    });

    it('i tipi sono quelli dei badge: film, serie, anime, bambini', () => {
        const presetMap = new Map(require('../src/catalog/presets').getPresets().map(p => [p.id, p]));
        expect(tipoDi(presetMap.get('preset_pop_movies'), presetMap)).toBe('film');
        expect(tipoDi(presetMap.get('preset_pop_series'), presetMap)).toBe('serie');
        expect(tipoDi(presetMap.get('preset_pop_anime'), presetMap)).toBe('anime');
        expect(tipoDi(presetMap.get('preset_pixar'), presetMap)).toBe('bambini');
        expect(tipoDi({ id: 'yaca_watchlist_anime', type: 'anime' }, presetMap)).toBe('anime');
        expect(tipoDi({ id: 'yaca_watchlist_series', type: 'series' }, presetMap)).toBe('serie');
    });

    it('la servibilità in Bambini passa dalla curatela, non da un lasciapassare', () => {
        const presetMap = new Map(require('../src/catalog/presets').getPresets().map(p => [p.id, p]));
        const leveBambini = derivaLeve('bambini');
        expect(servibileNelProfilo({ id: 'crea-film', name: 'X', type: 'movie' }, 'creazione', leveBambini, presetMap)).toBe(false);
        expect(servibileNelProfilo(presetMap.get('preset_pixar'), 'preset', leveBambini, presetMap)).toBe(true);
        expect(servibileNelProfilo({ id: 'yaca_watchlist_movies', type: 'movie' }, 'watchlist', leveBambini, presetMap)).toBe(true);
    });

    it('gli attivi arrivano con attivo:true e il loro ordine', async () => {
        const risposta = await elencaEsplora(utente({
            catalogs: voci('preset_pop_movies', 'preset_top_rated_movies')
        }));

        const attivi = risposta.gruppi.tutti.filter(v => v.attivo)
            .sort((a, b) => a.ordine - b.ordine);
        expect(attivi.map(v => [v.id, v.ordine])).toEqual([
            ['preset_pop_movies', 0],
            ['preset_top_rated_movies', 1]
        ]);
    });

    it('un profileId che non è dell\'account è 404, non un default silenzioso', async () => {
        await expect(elencaEsplora(utente(), 'profilo-di-un-altro'))
            .rejects.toMatchObject({ status: 404, code: 'non_trovato' });
    });
});

describe('Il profilo bersaglio: si può guardare un altro profilo dello stesso account', () => {
    const dueProfili = () => utente({
        profili: [
            { id: 'p1', name: 'Generale', tipo: 'generale' },
            { id: 'p2', name: 'Bambini', tipo: 'bambini' }
        ]
    });

    it('elenca i cataloghi del profilo richiesto, non di quello attivo', async () => {
        const risultato = await elencaEsplora(dueProfili(), 'p2');
        expect(risultato.profiloId).toBe('p2');
        expect(risultato.tipo).toBe('bambini');
        expect(resolveProfileShelves).toHaveBeenCalledWith(
            expect.objectContaining({ profileId: 'p2' })
        );
    });
});

describe('Il tipo con cui si chiede il catalogo', () => {
    // Il manifest dichiara `series` uno scaffale anime di serie: chiedere `anime` all'anteprima
    // significava ricevere zero titoli su uno scaffale che ne ha venti.
    it('uno scaffale del grafo tiene il suo medium, anche col badge anime', async () => {
        resolveProfileShelves.mockResolvedValue([
            { catalog_id: 'yaca_30669_series', nome: 'Anime shonen', medium: 'series', slot: 1, anime: true }
        ]);
        const risultato = await elencaEsplora(utente({ tipo: 'anime' }));
        const voce = Object.values(risultato.gruppi).flat().find(v => v.id === 'yaca_30669_series');
        expect(voce.tipo).toBe('anime');
        expect(voce.stremioType).toBe('series');
    });

    it('la watchlist anime invece è dichiarata anime, come fa il manifest', async () => {
        const risultato = await elencaEsplora(utente({ tipo: 'anime' }));
        const watch = (risultato.gruppi.watchlist || []).filter(v => v.fonte === 'watchlist');
        expect(watch.length).toBeGreaterThan(0);
        for (const voce of watch) {
            expect(voce.stremioType).toBe('anime');
        }
    });
});

describe('POST attiva: idempotenza e coda', () => {
    it('attiva in coda e riscrive profile.catalogs con l\'ordine progressivo', async () => {
        const user = utente({ catalogs: voci('preset_pop_movies') });

        const risultato = await attivaCatalogo({ userConfig: user, id: 'preset_top_rated_movies', attivo: true });

        const set = AddonConfig.updateOne.mock.calls[0][1].$set;
        expect(set['profiles.$.catalogs']).toEqual([
            { id: 'preset_pop_movies', ordine: 0 },
            { id: 'preset_top_rated_movies', ordine: 1 }
        ]);
        expect(risultato.attivo).toBe(true);
        expect(set['config.pendingStremioResync']).toBe(true);
    });

    it('con la lista assente il primo toggle materializza i default e poi applica', async () => {
        const user = utente();

        await attivaCatalogo({ userConfig: user, id: 'yaca_watchlist_movies', attivo: false });

        const set = AddonConfig.updateOne.mock.calls[0][1].$set;
        expect(set['profiles.$.catalogs']).toEqual([
            { id: 'yaca_watchlist_series', ordine: 0 },
            { id: 'yaca_watchlist_anime', ordine: 1 },
            { id: 'yaca_mondi_movies', ordine: 2 },
            { id: 'yaca_passi_series', ordine: 3 }
        ]);
    });

    it('con lista esplicita vuota il toggle scrive solo quell\'id (vuoto = niente)', async () => {
        const user = utente({ catalogs: [] });

        await attivaCatalogo({ userConfig: user, id: 'preset_pop_movies', attivo: true });

        const set = AddonConfig.updateOne.mock.calls[0][1].$set;
        expect(set['profiles.$.catalogs']).toEqual([
            { id: 'preset_pop_movies', ordine: 0 }
        ]);
    });

    it('è idempotente: la seconda attivazione non scrive e non bumpa', async () => {
        const user = utente({ catalogs: voci('preset_pop_movies') });

        const primo = await attivaCatalogo({ userConfig: user, id: 'preset_pop_movies', attivo: true });
        expect(primo.manifestChanged).toBe(false);
        expect(AddonConfig.updateOne).not.toHaveBeenCalled();

        const secondo = await attivaCatalogo({ userConfig: user, id: 'preset_pop_movies', attivo: true });
        expect(secondo.manifestChanged).toBe(false);
        expect(AddonConfig.updateOne).not.toHaveBeenCalled();
    });

    it('disattivare rimuove e ricompatta l\'ordine', async () => {
        const user = utente({
            catalogs: voci('preset_pop_movies', 'preset_top_rated_movies', 'preset_new_movies')
        });

        await attivaCatalogo({ userConfig: user, id: 'preset_top_rated_movies', attivo: false });

        const set = AddonConfig.updateOne.mock.calls[0][1].$set;
        expect(set['profiles.$.catalogs']).toEqual([
            { id: 'preset_pop_movies', ordine: 0 },
            { id: 'preset_new_movies', ordine: 1 }
        ]);
    });

    it('l\'impronta cambia sull\'attivazione (il manifest non resta fermo)', async () => {
        const user = utente();
        const prima = buildManifestFingerprint({
            activeProfileId: user.activeProfileId,
            profiles: user.profiles,
            customCatalogs: []
        });

        const risultato = await attivaCatalogo({ userConfig: user, id: 'preset_pop_movies', attivo: true });

        const set = AddonConfig.updateOne.mock.calls[0][1].$set;
        const dopo = buildManifestFingerprint({
            activeProfileId: user.activeProfileId,
            profiles: [{ ...user.profiles[0], catalogs: set['profiles.$.catalogs'] }],
            customCatalogs: []
        });
        expect(dopo).not.toBe(prima);
        expect(set['config.manifestFingerprint']).toBe(dopo);
        expect(risultato.manifestChanged).toBe(true);
        expect(set['config.configVersion']).not.toBe('v1');
    });

    it('un id sconosciuto è 400 catalogo_non_valido', async () => {
        await expect(attivaCatalogo({ userConfig: utente(), id: 'non_esiste', attivo: true }))
            .rejects.toMatchObject({ status: 400, code: 'catalogo_non_valido' });
        expect(AddonConfig.updateOne).not.toHaveBeenCalled();
    });

    it('un catalogo non servibile nel profilo Bambini è 400, non un default', async () => {
        await expect(attivaCatalogo({ userConfig: utente({ tipo: 'bambini' }), id: 'preset_pop_movies', attivo: true }))
            .rejects.toMatchObject({ status: 400, code: 'catalogo_non_servibile' });
        await expect(attivaCatalogo({
            userConfig: utente({ tipo: 'bambini', customCatalogs: [{ id: 'crea-film', name: 'X', type: 'movie' }] }),
            id: 'crea-film',
            attivo: true
        })).rejects.toMatchObject({ status: 400, code: 'catalogo_non_servibile' });
    });

    it('un `attivo` non booleano è 400 catalogo_non_valido', async () => {
        await expect(attivaCatalogo({ userConfig: utente(), id: 'preset_pop_movies', attivo: 'sì' }))
            .rejects.toMatchObject({ status: 400, code: 'catalogo_non_valido' });
        await expect(attivaCatalogo({ userConfig: utente(), id: 42, attivo: true }))
            .rejects.toMatchObject({ status: 400, code: 'catalogo_non_valido' });
    });
});

describe('Liste di un profilo non attivo', () => {
    // I cataloghi appartengono al profilo, non all'atto di attivarlo: si guardano e si
    // modificano anche mentre un altro profilo è in uso.
    const dueProfili = (extra = {}) => utente({
        profili: [
            { id: 'p1', name: 'Generale', tipo: 'generale', catalogs: [] },
            { id: 'p2', name: 'Anime', tipo: 'anime', catalogs: [], ...extra }
        ]
    });

    it('attivare in un profilo non attivo scrive le liste ma non risincronizza Stremio', async () => {
        const user = dueProfili({});

        const risultato = await attivaCatalogo({ userConfig: user, id: 'preset_pop_anime', attivo: true, profileId: 'p2' });

        expect(risultato.profiloId).toBe('p2');
        expect(risultato.manifestChanged).toBe(false);
        const [filtro, aggiornamento] = AddonConfig.updateOne.mock.calls[0];
        expect(filtro).toEqual({ uuid: 'addon-esplora', 'profiles.id': 'p2' });
        expect(Object.keys(aggiornamento.$set)).toEqual(['profiles.$.catalogs']);
        expect(aggiornamento.$set['profiles.$.catalogs']).toEqual([
            { id: 'preset_pop_anime', ordine: 0 }
        ]);
        expect(aggiornamento.$set['config.pendingStremioResync']).toBeUndefined();
        expect(aggiornamento.$set['config.configVersion']).toBeUndefined();
    });

    it('il profilo attivo continua invece a invalidare il manifest', async () => {
        const user = dueProfili({ catalogs: voci('preset_pop_anime') });

        const risultato = await attivaCatalogo({ userConfig: user, id: 'preset_pop_anime', attivo: true, profileId: 'p2' });

        expect(risultato.manifestChanged).toBe(false); // già attivo in p2, idempotente
        // e il profilo attivo (p1) invece invalida:
        const user2 = dueProfili({});
        const esito2 = await attivaCatalogo({ userConfig: user2, id: 'preset_pop_movies', attivo: true, profileId: 'p1' });
        expect(esito2.manifestChanged).toBe(true);
        expect(AddonConfig.updateOne.mock.calls[0][1].$set['config.pendingStremioResync']).toBe(true);
    });

    it('il riordino vale per il profilo indicato, non per quello in uso', async () => {
        const user = dueProfili({ catalogs: voci('preset_pop_anime', 'preset_top_rated_anime') });

        const risultato = await riordinaCataloghi({
            userConfig: user,
            ids: ['preset_top_rated_anime', 'preset_pop_anime'],
            profileId: 'p2'
        });

        expect(risultato.profiloId).toBe('p2');
        expect(risultato.manifestChanged).toBe(false);
        expect(AddonConfig.updateOne.mock.calls[0][1].$set['profiles.$.catalogs']).toEqual([
            { id: 'preset_top_rated_anime', ordine: 0 },
            { id: 'preset_pop_anime', ordine: 1 }
        ]);
    });
});

describe('POST ordine: solo la permutazione esatta degli attivi', () => {
    const user = () => utente({
        catalogs: voci('preset_pop_movies', 'preset_top_rated_movies')
    });

    it('riscrive l\'ordine e invalida il manifest', async () => {
        const risultato = await riordinaCataloghi({
            userConfig: user(),
            ids: ['preset_top_rated_movies', 'preset_pop_movies']
        });

        const set = AddonConfig.updateOne.mock.calls[0][1].$set;
        expect(set['profiles.$.catalogs']).toEqual([
            { id: 'preset_top_rated_movies', ordine: 0 },
            { id: 'preset_pop_movies', ordine: 1 }
        ]);
        expect(risultato.manifestChanged).toBe(true);
        expect(set['config.pendingStremioResync']).toBe(true);
    });

    it('un ordine identico è un no-op', async () => {
        const risultato = await riordinaCataloghi({
            userConfig: user(),
            ids: ['preset_pop_movies', 'preset_top_rated_movies']
        });
        expect(risultato.manifestChanged).toBe(false);
        expect(AddonConfig.updateOne).not.toHaveBeenCalled();
    });

    it('rifiuta id non attivi con 400 catalogo_non_attivo', async () => {
        await expect(riordinaCataloghi({ userConfig: user(), ids: ['preset_pop_movies', 'preset_new_movies'] }))
            .rejects.toMatchObject({ status: 400, code: 'catalogo_non_attivo' });
        expect(AddonConfig.updateOne).not.toHaveBeenCalled();
    });

    it('rifiuta i duplicati con 400 ordine_duplicato', async () => {
        await expect(riordinaCataloghi({
            userConfig: user(),
            ids: ['preset_pop_movies', 'preset_pop_movies']
        })).rejects.toMatchObject({ status: 400, code: 'ordine_duplicato' });
    });

    it('rifiuta un ordine che dimentica un attivo con 400 ordine_incompleto', async () => {
        await expect(riordinaCataloghi({ userConfig: user(), ids: ['preset_pop_movies'] }))
            .rejects.toMatchObject({ status: 400, code: 'ordine_incompleto' });
    });

    it('rifiuta un `ids` non array con 400 ordine_non_valido', async () => {
        await expect(riordinaCataloghi({ userConfig: user(), ids: 'preset_pop_movies' }))
            .rejects.toMatchObject({ status: 400, code: 'ordine_non_valido' });
        await expect(riordinaCataloghi({ userConfig: user(), ids: ['preset_pop_movies', ''] }))
            .rejects.toMatchObject({ status: 400, code: 'ordine_non_valido' });
    });
});

describe('media separato dal tipo (review spec)', () => {
    const { mediaDi } = require('../src/profile/cataloghiEsplora');

    test('un catalogo anime di serie tiene il suo medium', () => {
        const voce = { mediaSet: ['serie'], anime: 'yes' };
        expect(mediaDi(voce)).toBe('series');
    });

    test('un catalogo anime di film tiene il suo medium', () => {
        expect(mediaDi({ mediaSet: ['film'], anime: 'yes' })).toBe('movie');
    });

    test('un contenitore che copre entrambi i media non finge di essere film', () => {
        expect(mediaDi({ mediaSet: ['film', 'serie'], anime: 'yes' })).toBeNull();
    });
});
