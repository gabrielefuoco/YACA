/**
 * `meta_v2` (la cache delle schede) e' un nome di PRIMA CLASSE.
 *
 * Fino al 29/11/2026 non lo era: `deriva()` non aveva un caso per `meta_v2` (il nome era stato
 * cambiato da `meta` senza toccare la cache) e cadeva nel ramo `default` — chiave md5 anonima e
 * istanza generica al posto di quella dedicata alle schede. Il costo si e' visto durante la
 * diagnosi «le serie si aprono come un film»: non si riusciva a dire quale strato servisse la
 * scheda senza episodi, ne' a trovarne la voce in Redis senza calcolarne l'hash a mano.
 */

const { deriva } = require('../src/cache');

describe('cache: il nome meta_v2', () => {
    test('ha una chiave leggibile e l\'istanza dedicata alle schede', () => {
        const d = deriva({
            nome: 'meta_v2',
            dipendenze: { varia: { id: '46296', type: 'series' } },
            ttl: 6 * 60 * 60 * 1000
        });

        expect(d.chiave).toBe('meta_v2_46296_series');
        expect(d.instance.namespace).toBe('final_meta_cache');
        expect(d.ttl).toBe(6 * 60 * 60 * 1000);
    });

    test('id prefissato e nudo non producono due voci per la stessa scheda', () => {
        const nudo = deriva({ nome: 'meta_v2', dipendenze: { varia: { id: '46296', type: 'series' } } });
        const prefissato = deriva({ nome: 'meta_v2', dipendenze: { varia: { id: 'tmdb:46296', type: 'series' } } });

        expect(prefissato.chiave).toBe(nudo.chiave);
    });

    test('il TTL di default distingue film e serie, come per le schede della generazione prima', () => {
        const film = deriva({ nome: 'meta_v2', dipendenze: { varia: { id: '603', type: 'movie' } } });
        const serie = deriva({ nome: 'meta_v2', dipendenze: { varia: { id: '1396', type: 'series' } } });

        expect(film.ttl).toBe(14 * 24 * 60 * 60 * 1000);
        expect(serie.ttl).toBe(6 * 60 * 60 * 1000);
    });

    test('meta_v3 ha chiave leggibile e usa l\'istanza dedicata alle schede', () => {
        const d = deriva({
            nome: 'meta_v3',
            dipendenze: { varia: { id: 'tmdb:329865', type: 'movie' } }
        });

        expect(d.chiave).toBe('meta_v3_329865_movie');
        expect(d.instance.namespace).toBe('final_meta_cache');
        expect(d.ttl).toBe(14 * 24 * 60 * 60 * 1000);
    });

    test('meta e final_meta mantengono la chiave originale invariata', () => {
        const m = deriva({ nome: 'meta', dipendenze: { varia: { id: '46296', type: 'series' } } });
        const fm = deriva({ nome: 'final_meta', dipendenze: { varia: { tmdbId: '603', type: 'movie' } } });

        expect(m.chiave).toBe('meta_46296_series');
        expect(m.ttl).toBe(6 * 60 * 60 * 1000);
        expect(fm.chiave).toBe('meta_603_movie');
        expect(fm.ttl).toBe(14 * 24 * 60 * 60 * 1000);
    });
});
