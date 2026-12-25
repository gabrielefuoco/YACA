/**
 * tests/libraryPosterRefresh.test.js
 *
 * Riscrittura al sync delle copertine costruite da YACA (`/erdb-poster/...` e
 * `/images/poster/...`) usando il pattern arte corrente dell'account (ticket 06, Q25).
 * I poster esterni (TMDB, Kitsu, URL dell'utente) restano invariati.
 */

const {
    refreshLibraryPoster,
    isYacaPosterUrl,
    extractItemFromYacaUrl
} = require('../src/posters/libraryPosterRefresh');
const { ART_PRESETS } = require('../src/stremio/artPatterns');

const HOST = 'https://yaca.test';
const TMDB = 'https://image.tmdb.org/t/p/w500/kwXG1DSpciHsBvcBojqMqGkU7pe.jpg';

const PICTORIUM_CONFIG = {
    preset: 'pictorium',
    patterns: { ...ART_PRESETS.pictorium.patterns },
    keys: {
        pictorium_u: 'utente-1',
        pictorium_key: 'pk-secret',
        rpdb_key: '',
        top_key: ''
    },
    language: 'it-IT',
    blur: 'false',
    rv: 'rev1'
};

describe('isYacaPosterUrl', () => {
    test('riconosce URL /erdb-poster/ e /images/poster/ (assoluti e relativi)', () => {
        expect(isYacaPosterUrl(`${HOST}/erdb-poster/tmdb-movie-27205-460b8042_ITA.jpg`)).toBe(true);
        expect(isYacaPosterUrl('/erdb-poster/kitsu-142_ITA.jpg')).toBe(true);
        expect(isYacaPosterUrl(`${HOST}/images/poster/movie/tt0095327/ITA/23?t=1`)).toBe(true);
        expect(isYacaPosterUrl('/images/poster/series/tmdb:1396/EP%201')).toBe(true);
    });

    test('ignora poster esterni e valori vuoti/invalidi', () => {
        expect(isYacaPosterUrl(TMDB)).toBe(false);
        expect(isYacaPosterUrl('https://media.kitsu.io/anime/cover/1.jpg')).toBe(false);
        expect(isYacaPosterUrl('https://example.com/custom-poster.png')).toBe(false);
        expect(isYacaPosterUrl('')).toBe(false);
        expect(isYacaPosterUrl(null)).toBe(false);
        expect(isYacaPosterUrl(undefined)).toBe(false);
    });
});

describe('extractItemFromYacaUrl', () => {
    test('estrae tmdb/kitsu/imdb da /erdb-poster/<file>', () => {
        expect(extractItemFromYacaUrl(new URL(`${HOST}/erdb-poster/tmdb-movie-27205-460b8042_ITA.jpg`)))
            .toEqual({ id: 'tmdb:27205', tmdbId: '27205', type: 'movie' });
        expect(extractItemFromYacaUrl(new URL(`${HOST}/erdb-poster/tmdb-tv-1396.jpg`)))
            .toEqual({ id: 'tmdb:1396', tmdbId: '1396', type: 'series' });
        expect(extractItemFromYacaUrl(new URL(`${HOST}/erdb-poster/kitsu-142_ITA.jpg`)))
            .toEqual({ id: 'kitsu:142', type: 'anime' });
        expect(extractItemFromYacaUrl(new URL(`${HOST}/erdb-poster/tt1375666-abc12345.jpg`)))
            .toEqual({ id: 'tt1375666' });
    });

    test('estrae tipo e id da /images/poster/<tipo>/<id>/...', () => {
        expect(extractItemFromYacaUrl(new URL(`${HOST}/images/poster/movie/tt0095327/ITA/23`)))
            .toEqual({ id: 'tt0095327', type: 'movie' });
        expect(extractItemFromYacaUrl(new URL(`${HOST}/images/poster/anime/kitsu%3A142/ITA/21`)))
            .toEqual({ id: 'kitsu:142', type: 'anime' });
    });

    test('rifiuta path traversal su /erdb-poster/', () => {
        expect(extractItemFromYacaUrl(new URL(`${HOST}/erdb-poster/..%2Fsegreti.jpg`)))
            .toEqual({});
    });
});

describe('refreshLibraryPoster — riscrittura al sync dal pattern corrente', () => {
    test('URL /erdb-poster/... con pattern Pictorium ⇒ riscritta con URL del pattern', () => {
        const vecchio = `${HOST}/erdb-poster/tmdb-movie-27205-460b8042_ITA.jpg`;
        const nuovo = refreshLibraryPoster(vecchio, {
            item: { itemId: 'tt1375666', tmdbId: 27205, type: 'movie', name: 'Inception' },
            artConfig: PICTORIUM_CONFIG
        });
        expect(nuovo).toBe(
            'https://pictorium.elfhosted.com/api/poster/movie/27205?u=utente-1&api_key=pk-secret&rv=rev1&fmt=jpeg'
        );
    });

    test('URL /erdb-poster/... senza item passato ⇒ ricava id/tipo dal nome file', () => {
        const vecchio = `${HOST}/erdb-poster/tmdb-tv-1396-deadbeef.jpg`;
        const nuovo = refreshLibraryPoster(vecchio, { artConfig: PICTORIUM_CONFIG });
        expect(nuovo).toBe(
            'https://pictorium.elfhosted.com/api/poster/tv/1396?u=utente-1&api_key=pk-secret&rv=rev1&fmt=jpeg'
        );
    });

    test('URL legacy /images/poster/... ⇒ riscritta con URL del pattern', () => {
        const vecchio = `${HOST}/images/poster/movie/tt1375666/ITA/23?original=https%3A%2F%2Fx&fallback=https%3A%2F%2Fy`;
        const nuovo = refreshLibraryPoster(vecchio, {
            item: { itemId: 'tt1375666', tmdbId: 27205, type: 'movie' },
            artConfig: PICTORIUM_CONFIG
        });
        expect(nuovo).toBe(
            'https://pictorium.elfhosted.com/api/poster/movie/27205?u=utente-1&api_key=pk-secret&rv=rev1&fmt=jpeg'
        );
    });

    test('URL /erdb-poster/... senza imdb_id usa il fallback {tmdb_id|imdb_id} o lascia invariato se obbligatorio manca', () => {
        const vecchio = `${HOST}/erdb-poster/kitsu-142_ITA.jpg`;
        const rpdbCfg = {
            patterns: { ...ART_PRESETS.rpdb.patterns },
            keys: { rpdb_key: 'rpdb-k' }
        };
        // RPDB richiede {imdb_id}: senza imdb_id la URL non viene inventata, resta invariata.
        expect(refreshLibraryPoster(vecchio, {
            item: { itemId: 'kitsu:142', type: 'anime' },
            artConfig: rpdbCfg
        })).toBe(vecchio);
    });

    test('senza pattern configurato (o senza chiave richiesta) l\'URL resta invariata', () => {
        const vecchio = `${HOST}/erdb-poster/tmdb-movie-27205.jpg`;
        expect(refreshLibraryPoster(vecchio)).toBe(vecchio);
        expect(refreshLibraryPoster(vecchio, { artConfig: null })).toBe(vecchio);
        expect(refreshLibraryPoster(vecchio, {
            artConfig: { ...PICTORIUM_CONFIG, keys: { ...PICTORIUM_CONFIG.keys, pictorium_key: '' } }
        })).toBe(vecchio);
    });

    test('poster esterni (TMDB, Kitsu, custom) restano identici anche con pattern configurato', () => {
        const esterni = [
            TMDB,
            'https://media.kitsu.io/anime/cover/1.jpg',
            'https://example.com/custom-poster.png',
            '',
            '   ',
            null
        ];
        for (const poster of esterni) {
            expect(refreshLibraryPoster(poster, { artConfig: PICTORIUM_CONFIG })).toBe(poster);
        }
    });
});
