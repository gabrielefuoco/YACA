const AddonConfig = require('../src/models/AddonConfig');

describe('AddonConfig catalog schema', () => {
    it('accetta i cataloghi attivi del profilo (id + ordine) e rifiuta gli id duplicati', () => {
        const doc = new AddonConfig({
            uuid: 'test-uuid',
            profiles: [{
                id: 'p1',
                name: 'Profilo Test',
                tipo: 'generale',
                catalogs: [
                    { id: 'preset_pop_movies', ordine: 0 },
                    { id: 'yaca_watchlist_movies', ordine: 1 }
                ]
            }]
        });

        expect(doc.validateSync()).toBeUndefined();

        const catalogs = doc.toObject().profiles[0].catalogs;
        expect(catalogs).toHaveLength(2);
        expect(catalogs[0]).toMatchObject({ id: 'preset_pop_movies', ordine: 0 });
        expect(catalogs[1]).toMatchObject({ id: 'yaca_watchlist_movies', ordine: 1 });

        const doppio = new AddonConfig({
            uuid: 'test-uuid-doppio',
            profiles: [{
                id: 'p1',
                name: 'Profilo Test',
                catalogs: [{ id: 'x' }, { id: 'x' }]
            }]
        });
        expect(doppio.validateSync()).toBeDefined();
    });

    it('il tipo del profilo ammette solo i tre valori del ticket 01', () => {
        const valido = new AddonConfig({
            uuid: 'test-uuid-tipo',
            profiles: [{ id: 'p1', name: 'P', tipo: 'bambini' }]
        });
        expect(valido.validateSync()).toBeUndefined();

        const invalido = new AddonConfig({
            uuid: 'test-uuid-tipo-invalido',
            profiles: [{ id: 'p1', name: 'P', tipo: 'film' }]
        });
        expect(invalido.validateSync()).toBeDefined();
    });

    it('senza `catalogs` il campo resta assente: assente = seed di default, vuoto = niente attivo', () => {
        const doc = new AddonConfig({
            uuid: 'test-uuid-assente',
            profiles: [{ id: 'p1', name: 'P' }]
        });
        expect(doc.validateSync()).toBeUndefined();
        expect(doc.toObject().profiles[0].catalogs).toBeUndefined();
    });
});
