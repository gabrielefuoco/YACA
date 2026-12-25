/**
 * Handoff v8 — funzioni chiave (test unitari, niente rete):
 * - §1 riconciliazione cataloghi del profilo (orfani tolti, righe nuove aggiunte, ordine e
 *   scelte preservate, righe spente/nascoste non aggiunte, riga spenta dall'utente non
 *   riattivata, nessun tocco quando `profile.catalogs` è assente);
 * - §6 assorbimento operazioni ridondanti (riga.nascondi implica spenta; ripristino = assenza);
 * - §8 gravità dei motivi di risoluzione (`errore` vs `provenienza`, `richiedeIntervento`);
 * - §9 id normalizzato nelle card dell'anteprima;
 * - §3 preset rivisti: descrizione presente e regola compilabile (senza_companies inclusa).
 */
const fs = require('fs');
const path = require('path');

jest.mock('../src/models/AddonConfig', () => ({
    findOne: jest.fn(),
    updateOne: jest.fn()
}));

const AddonConfig = require('../src/models/AddonConfig');
const { riconciliaCataloghiProfilo, calcolaCambiCataloghi } = require('../src/profile/cataloghiEsplora');
const { compattaOperazioniRidondanti } = require('../src/cura/cura');
const { gravitaDiMotivo, normalizzaVoceLibreria } = require('../src/library/diagnostica');
const { formatPreviewResponse } = require('../src/catalog/previewContract');
const { getPresets } = require('../src/catalog/presets');
const { buildPresetFromFilters } = require('../src/indice/duckDbProvider');

function addonDoc(profiles, extra = {}) {
    return {
        uuid: 'u1',
        profiles,
        customCatalogs: [],
        config: { activeProfileId: 'p1', configVersion: 'v1', manifestFingerprint: 'fp' },
        ...extra
    };
}

beforeEach(() => {
    jest.clearAllMocks();
    AddonConfig.findOne.mockImplementation(() => ({ lean: async () => global.__doc }));
    AddonConfig.updateOne.mockResolvedValue({ modifiedCount: 1 });
});

afterEach(() => { delete global.__doc; });

describe('§1 riconciliazione cataloghi del profilo', () => {
    const riga = (id, extra = {}) => ({ catalog_id: id, rowId: id, stato: 'accesa', medium: 'movie', titoli: [{ key: 'movie:1' }], ...extra });

    test('toglie gli id riga orfani, aggiunge le righe nuove accese, preserva ordine e scelte', async () => {
        global.__doc = addonDoc([{
            id: 'p1',
            catalogs: [
                { id: 'yaca_watchlist_movies', ordine: 0 },
                { id: 'yaca_r_stantio_series', ordine: 1 },
                { id: 'yaca_preset_pop_movies', ordine: 2 }
            ]
        }]);
        const esito = await riconciliaCataloghiProfilo({
            userId: 'u1',
            addonUuid: 'u1',
            profiloId: 'p1',
            righePrima: [riga('yaca_r_stantio_series')],
            righeDopo: [riga('yaca_r_nuova_movie')]
        });
        expect(esito.cambiato).toBe(true);
        expect(esito.rimossi).toEqual(['yaca_r_stantio_series']);
        expect(esito.aggiunti).toEqual(['yaca_r_nuova_movie']);
        const set = AddonConfig.updateOne.mock.calls[0][1].$set;
        expect(set['profiles.$.catalogs']).toEqual([
            { id: 'yaca_watchlist_movies', ordine: 0 },
            { id: 'yaca_preset_pop_movies', ordine: 1 },
            { id: 'yaca_r_nuova_movie', ordine: 2 }
        ]);
        expect(AddonConfig.updateOne.mock.calls[0][1].$push.cataloghiStorico.$each[0].origine).toBe('compilazione');
    });

    test('una riga spenta dall\'utente (cataloghiDisattivati) non si riattiva; una riga corrente non attiva si aggiunge', async () => {
        global.__doc = addonDoc([{ id: 'p1', catalogs: [{ id: 'yaca_watchlist_movies', ordine: 0 }] }], {
            cataloghiDisattivati: ['yaca_r_vecchia_movie']
        });
        const esito = await riconciliaCataloghiProfilo({
            userId: 'u1',
            addonUuid: 'u1',
            profiloId: 'p1',
            righePrima: [riga('yaca_r_vecchia_movie')],
            righeDopo: [riga('yaca_r_vecchia_movie')]
        });
        expect(esito.cambiato).toBe(false);
        expect(AddonConfig.updateOne).not.toHaveBeenCalled();

        // Stessa riga ma NON disattivata esplicitamente (lista rimasta stantia): si aggiunge.
        global.__doc = addonDoc([{ id: 'p1', catalogs: [{ id: 'yaca_watchlist_movies', ordine: 0 }] }]);
        const riparato = await riconciliaCataloghiProfilo({
            userId: 'u1',
            addonUuid: 'u1',
            profiloId: 'p1',
            righePrima: [riga('yaca_r_vecchia_movie')],
            righeDopo: [riga('yaca_r_vecchia_movie')]
        });
        expect(riparato).toMatchObject({ cambiato: true, aggiunti: ['yaca_r_vecchia_movie'] });
    });

    test('righe spente o nascoste non vengono aggiunte; lista assente = nessun tocco', async () => {
        global.__doc = addonDoc([{ id: 'p1', catalogs: [] }]);
        const esito = await riconciliaCataloghiProfilo({
            userId: 'u1',
            profiloId: 'p1',
            righePrima: [],
            righeDopo: [riga('yaca_r_spenta_movie', { stato: 'spenta' }), riga('yaca_r_nascosta_movie', { nascosta: true })]
        });
        expect(esito.cambiato).toBe(false);

        global.__doc = addonDoc([{ id: 'p1' }]);
        const senzaLista = await riconciliaCataloghiProfilo({ userId: 'u1', addonUuid: 'u1', profiloId: 'p1', righePrima: [], righeDopo: [riga('yaca_r_nuova_movie')] });
        expect(senzaLista).toMatchObject({ cambiato: false, motivo: 'nessuna-lista-esplicita' });
    });

    test('calcolaCambiCataloghi: aggiunte/rimozioni e ordine', () => {
        expect(calcolaCambiCataloghi(['a', 'b'], ['b', 'c'])).toEqual([
            { id: 'c', da: false, a: true },
            { id: 'a', da: true, a: false }
        ]);
        expect(calcolaCambiCataloghi(['a', 'b'], ['b', 'a'])).toEqual([{ id: '_ordine', da: ['a', 'b'], a: ['b', 'a'] }]);
    });
});

describe('§6 assorbimento operazioni ridondanti', () => {
    test('riga.nascondi su riga già spenta assorbe riga.stato acceso:false; se accesa la tiene', () => {
        const ops = [
            { op: 'riga.stato', rowId: 'yaca_x_movie', acceso: false },
            { op: 'riga.nascondi', rowId: 'yaca_x_movie', nascosto: true }
        ];
        expect(compattaOperazioniRidondanti(ops, [{ rowId: 'yaca_x_movie', stato: 'spenta' }]))
            .toEqual([{ op: 'riga.nascondi', rowId: 'yaca_x_movie', nascosto: true }]);
        expect(compattaOperazioniRidondanti(ops, [{ rowId: 'yaca_x_movie', stato: 'accesa' }]))
            .toEqual(ops);
    });

    test('il ripristino (nascosto:false) è l\'assenza dell\'operazione', () => {
        const ops = [
            { op: 'riga.stato', rowId: 'yaca_x_movie', acceso: false },
            { op: 'riga.nascondi', rowId: 'yaca_x_movie', nascosto: false }
        ];
        expect(compattaOperazioniRidondanti(ops, [{ rowId: 'yaca_x_movie', stato: 'spenta' }]))
            .toEqual([{ op: 'riga.stato', rowId: 'yaca_x_movie', acceso: false }]);
    });
});

describe('§8 gravità delle risoluzioni', () => {
    test('motivi di errore vs provenienza', () => {
        expect(gravitaDiMotivo('tipo-incoerente')).toBe('errore');
        expect(gravitaDiMotivo('doppio-prefisso')).toBe('errore');
        expect(gravitaDiMotivo('titolo-ambiguo')).toBe('errore');
        expect(gravitaDiMotivo('imdb-non-mappato')).toBe('provenienza');
        expect(gravitaDiMotivo('kitsu-senza-mappa')).toBe('provenienza');
        expect(gravitaDiMotivo('id-non-risolto')).toBe('provenienza');
    });

    test('normalizzaVoceLibreria marca gravita e richiedeIntervento', () => {
        const imdb = normalizzaVoceLibreria({ _id: 'tt0000001', type: 'movie', name: 'X' }, 'tt0000001');
        expect(imdb.risoluzione).toEqual({ ok: false, motivo: 'imdb-non-mappato' });
        expect(imdb.gravita).toBe('provenienza');
        expect(imdb.richiedeIntervento).toBe(false);

        const doppio = normalizzaVoceLibreria({ _id: 'tmdb:movie:671', type: 'movie', name: 'X' }, 'tmdb:movie:671');
        expect(doppio.risoluzione.motivo).toBe('doppio-prefisso');
        expect(doppio.gravita).toBe('errore');
        expect(doppio.richiedeIntervento).toBe(true);

        const sano = normalizzaVoceLibreria({ _id: 'tmdb:603', type: 'movie', name: 'Matrix' }, 'tmdb:603');
        expect(sano.risoluzione).toEqual({ ok: true });
        expect(sano.gravita).toBeNull();
        expect(sano.richiedeIntervento).toBe(false);
    });
});

describe('§9 card dell\'anteprima: id normalizzato', () => {
    test('tmdb:tv:79788 e tmdb:movie:603 diventano tmdb:<id>; tt… resta', () => {
        const out = formatPreviewResponse({
            type: 'series',
            cards: [
                { id: 'tmdb:tv:79788', titolo: 'A' },
                { id: 'tmdb:movie:603', titolo: 'B' },
                { id: 'tt0133093', titolo: 'C' }
            ]
        });
        expect(out.cards.map(c => c.id)).toEqual(['tmdb:79788', 'tmdb:603', 'tt0133093']);
    });
});

describe('§3 preset rivisti: descrizione e regole compilabili', () => {
    const RIVISTI = [
        'preset_big_sagas',
        'preset_classici_scifi_fantasy',
        'preset_hbo_max_series',
        'preset_scifi_thriller',
        'preset_tv_high_fantasy',
        'preset_sitcoms',
        'preset_fantasy_magic'
    ];

    test('ogni preset rivisto ha descrizione e una query più selettiva', () => {
        const presets = getPresets();
        for (const id of RIVISTI) {
            const preset = presets.find(p => p.id === id);
            expect(preset).toBeTruthy();
            expect(typeof preset.descrizione).toBe('string');
            expect(preset.descrizione.length).toBeGreaterThan(20);
            const q = preset.queries[0];
            expect(Number(q['vote_average.gte'])).toBeGreaterThanOrEqual(6.5);
            expect(Number(q['vote_count.gte'])).toBeGreaterThanOrEqual(50);
        }
    });

    test('i filtri nuovi (without_companies, without_original_language, with_origin_country) compilano', () => {
        const bigSagas = buildPresetFromFilters(getPresets().find(p => p.id === 'preset_big_sagas').queries[0], 'movie');
        expect(bigSagas.where.join(' ')).toContain('production_companies');
        expect(bigSagas.where.join(' ')).toContain('NOT');
        expect(() => buildPresetFromFilters(getPresets().find(p => p.id === 'preset_tv_high_fantasy').queries[0], 'tv')).not.toThrow();
        expect(() => buildPresetFromFilters(getPresets().find(p => p.id === 'preset_sitcoms').queries[0], 'tv')).not.toThrow();
    });

    test('la documentazione dei preset rivisti esiste in docs/CURA_AND_AGENT_API.md', () => {
        const doc = fs.readFileSync(path.join(__dirname, '..', 'docs', 'CURA_AND_AGENT_API.md'), 'utf8');
        for (const id of RIVISTI) {
            expect(doc).toContain(id);
        }
    });
});
