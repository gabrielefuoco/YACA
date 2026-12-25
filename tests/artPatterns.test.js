/**
 * tests/artPatterns.test.js
 *
 * Test unitari del motore URL pattern arte (ticket 01, Q14–Q18, Q21, Q22).
 */

const {
    ART_PRESETS,
    normalizeArtConfig,
    mergeArtConfig,
    resolvePattern,
    extractArtIds,
    buildArtVariables,
    resolveArtForMeta
} = require('../src/stremio/artPatterns');
const { sanitizeCatalogMeta } = require('../src/stremio/formatters/StremioFormatter');

const RAW_POSTER = 'https://image.tmdb.org/t/p/w500/27205.jpg';
const RAW_BG = 'https://image.tmdb.org/t/p/original/bg.jpg';
const RAW_LOGO = 'https://image.tmdb.org/t/p/w500/logo.png';
const RAW_STILL = 'https://image.tmdb.org/t/p/w500/still 1&a=b.jpg';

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
    rv: '370ace94fb'
};

describe('artPatterns: grammatica resolvePattern', () => {
    test('placeholder obbligatorio mancante ⇒ scarta intera URL (ritorna null)', () => {
        expect(resolvePattern('https://img.example/{tmdb_id}.jpg', {})).toBeNull();
        expect(resolvePattern('https://img.example/{tmdb_id}.jpg', { tmdb_id: '' })).toBeNull();
        expect(resolvePattern('https://img.example/{tmdb_id}/{unknown}.jpg', { tmdb_id: '27205' })).toBeNull();
    });

    test('placeholder opzionale {x?} ⇒ si svuota senza scartare la URL', () => {
        expect(resolvePattern('https://img.example/{tmdb_id}.jpg?rv={rv?}', { tmdb_id: '27205' }))
            .toBe('https://img.example/27205.jpg?rv=');
        expect(resolvePattern('https://img.example/{tmdb_id}.jpg?rv={rv?}', { tmdb_id: '27205', rv: 'abc123' }))
            .toBe('https://img.example/27205.jpg?rv=abc123');
    });

    test('fallback {a|b}: sceglie il primo disponibile; se mancano tutti scarta la URL', () => {
        const pattern = 'https://img.example/{tmdb_id|imdb_id}.jpg';
        expect(resolvePattern(pattern, { tmdb_id: '27205', imdb_id: 'tt1375666' }))
            .toBe('https://img.example/27205.jpg');
        expect(resolvePattern(pattern, { tmdb_id: '', imdb_id: 'tt1375666' }))
            .toBe('https://img.example/tt1375666.jpg');
        expect(resolvePattern(pattern, { tmdb_id: '', imdb_id: '' })).toBeNull();
        expect(resolvePattern('https://img.example/{tmdb_id|imdb_id?}.jpg', {})).toBe('https://img.example/.jpg');
    });

    test('{shape} sostituisce poster | landscape | square', () => {
        const pattern = 'https://img.example/{shape}/{tmdb_id}.jpg';
        expect(resolvePattern(pattern, { shape: 'poster', tmdb_id: '27205' })).toBe('https://img.example/poster/27205.jpg');
        expect(resolvePattern(pattern, { shape: 'landscape', tmdb_id: '27205' })).toBe('https://img.example/landscape/27205.jpg');
        expect(resolvePattern(pattern, { shape: 'square', tmdb_id: '27205' })).toBe('https://img.example/square/27205.jpg');
    });

    test('encoding: {title} e {thumbnail} vengono url-encodati; gli ID no', () => {
        const url = resolvePattern(
            'https://img.example/{id}/{imdb_id}?title={title}&still={thumbnail}',
            {
                id: 'tmdb:27205',
                imdb_id: 'tt1375666',
                title: 'C\'era una volta: 100%!',
                thumbnail: RAW_STILL
            }
        );
        expect(url).toBe(
            `https://img.example/tmdb:27205/tt1375666?title=${encodeURIComponent('C\'era una volta: 100%!')}&still=${encodeURIComponent(RAW_STILL)}`
        );
        expect(url).toContain('/tmdb:27205/tt1375666?');
    });

    test('pattern vuoto o non stringa ⇒ null', () => {
        expect(resolvePattern('', { tmdb_id: '1' })).toBeNull();
        expect(resolvePattern('   ', { tmdb_id: '1' })).toBeNull();
        expect(resolvePattern(null, { tmdb_id: '1' })).toBeNull();
    });
});

describe('artPatterns: snapshot preset Pictorium, RPDB, TOP', () => {
    test('snapshot URL Pictorium per poster film (con fmt=jpeg)', () => {
        const film = {
            id: 'tmdb:27205',
            _imdbId: 'tt1375666',
            type: 'movie',
            name: 'Inception',
            poster: RAW_POSTER
        };
        const vars = buildArtVariables({ item: film, artConfig: PICTORIUM_CONFIG, shape: 'poster' });
        const url = resolvePattern(ART_PRESETS.pictorium.patterns.poster, vars);
        expect(url).toBe(
            'https://pictorium.elfhosted.com/api/poster/movie/27205?u=utente-1&api_key=pk-secret&rv=370ace94fb&fmt=jpeg'
        );
    });

    test('snapshot URL Pictorium per miniatura episodio (con blur e still encoded)', () => {
        const serie = { id: 'tmdb:1396', type: 'series', name: 'Breaking Bad', poster: RAW_POSTER };
        const ep = { season: 1, episode: 1, title: 'Pilot', released: '2008-01-20', thumbnail: RAW_STILL };
        const vars = buildArtVariables({
            item: serie,
            video: ep,
            artConfig: { ...PICTORIUM_CONFIG, blur: 'true' },
            shape: 'landscape'
        });
        const url = resolvePattern(ART_PRESETS.pictorium.patterns.thumbnail, vars);
        expect(url).toBe(
            `https://pictorium.elfhosted.com/api/thumbnail/tv/1396/season/1/episode/1?still=${encodeURIComponent(RAW_STILL)}&w=320&badges=both&blur=true&u=utente-1&api_key=pk-secret&rv=370ace94fb&fmt=jpeg`
        );
    });

    test('Pictorium senza chiave ⇒ ritorna null (fallback TMDB)', () => {
        const film = { id: 'tmdb:27205', type: 'movie', name: 'Inception', poster: RAW_POSTER };
        const noKeyCfg = { ...PICTORIUM_CONFIG, keys: { ...PICTORIUM_CONFIG.keys, pictorium_key: '' } };
        const res = resolveArtForMeta(film, { artConfig: noKeyCfg, rawPoster: RAW_POSTER });
        expect(res.poster).toBe(RAW_POSTER);
    });

    test('RPDB e TOP preset risolvono correttamente con imdb_id', () => {
        const film = { id: 'tt1375666', type: 'movie', name: 'Inception', poster: RAW_POSTER };
        const rpdbCfg = {
            patterns: { ...ART_PRESETS.rpdb.patterns },
            keys: { rpdb_key: 'rpdb-k' }
        };
        const topCfg = {
            patterns: { ...ART_PRESETS.top.patterns },
            keys: { top_key: 'top-k' }
        };
        expect(resolveArtForMeta(film, { artConfig: rpdbCfg, rawPoster: RAW_POSTER }).poster)
            .toBe('https://api.ratingposterdb.com/rpdb-k/imdb/poster-default/tt1375666.jpg?fallback=true');
        expect(resolveArtForMeta(film, { artConfig: topCfg, rawPoster: RAW_POSTER }).poster)
            .toBe('https://api.top-streaming.stream/top-k/imdb/poster-default/tt1375666.jpg?fallback=true');
    });
});

describe('artPatterns: estrazione id e merge config', () => {
    test('extractArtIds ricava tutti gli id senza prefissi superflui', () => {
        expect(extractArtIds({
            id: 'kitsu:48269_ita_offset',
            type: 'series',
            tmdbId: 240411,
            imdb_id: 'tt1234567',
            tvdb_id: '999',
            mal_id: '57334',
            anilist_id: '171018',
            anidb_id: '18442'
        })).toEqual({
            id: 'kitsu:48269',
            imdb_id: 'tt1234567',
            tmdb_id: '240411',
            tvdb_id: '999',
            mal_id: '57334',
            kitsu_id: '48269',
            anilist_id: '171018',
            anidb_id: '18442',
            type: 'tv'
        });
    });

    test('mergeArtConfig preserva chiavi non inviate e consente di svuotare un pattern', () => {
        const existing = normalizeArtConfig(PICTORIUM_CONFIG);
        const merged = mergeArtConfig(existing, { patterns: { poster: '' } });
        expect(merged.patterns.poster).toBe('');
        expect(merged.patterns.thumbnail).toBe(existing.patterns.thumbnail);
        expect(merged.keys.pictorium_key).toBe('pk-secret');
    });
});

describe('sanitizeCatalogMeta + artConfig', () => {
    test('pattern vuoto ⇒ poster = TMDB, nessun /erdb-poster', () => {
        const meta = sanitizeCatalogMeta(
            { id: 'tmdb:27205', type: 'movie', name: 'Inception', poster: RAW_POSTER, background: RAW_BG, logo: RAW_LOGO },
            { userConfig: { profiles: [], artConfig: null }, hostUrl: 'http://localhost:7860' }
        );
        expect(meta.poster).toBe(RAW_POSTER);
        expect(meta.background).toBe(RAW_BG);
        expect(meta.logo).toBe(RAW_LOGO);
        expect(meta.landscapePoster).toBeUndefined();
        expect(meta.poster).not.toContain('/erdb-poster');
    });

    test('pattern Pictorium ⇒ poster URL Pictorium + miniature episodi Pictorium', () => {
        const meta = sanitizeCatalogMeta(
            {
                id: 'tmdb:1396',
                type: 'series',
                name: 'Breaking Bad',
                poster: RAW_POSTER,
                background: RAW_BG,
                videos: [{ id: 'tmdb:1396:1:1', season: 1, episode: 1, title: 'Pilot', thumbnail: RAW_STILL }]
            },
            { userConfig: { artConfig: PICTORIUM_CONFIG }, isMetaDetail: true }
        );
        expect(meta.poster).toBe(
            'https://pictorium.elfhosted.com/api/poster/tv/1396?u=utente-1&api_key=pk-secret&rv=370ace94fb&fmt=jpeg'
        );
        expect(meta.videos[0].thumbnail).toBe(
            `https://pictorium.elfhosted.com/api/thumbnail/tv/1396/season/1/episode/1?still=${encodeURIComponent(RAW_STILL)}&w=320&badges=both&blur=false&u=utente-1&api_key=pk-secret&rv=370ace94fb&fmt=jpeg`
        );
    });

    test('landscapePoster viene calcolato da {shape} nel pattern poster o dal pattern landscape', () => {
        const shapeCfg = {
            patterns: {
                poster: 'https://art.example/{shape}/{tmdb_id}.jpg?lang={language_short}',
                landscape: ''
            },
            language: 'it-IT'
        };
        const metaShape = sanitizeCatalogMeta(
            { id: 'tmdb:27205', type: 'movie', name: 'Inception', poster: RAW_POSTER },
            { userConfig: { artConfig: shapeCfg } }
        );
        expect(metaShape.poster).toBe('https://art.example/poster/27205.jpg?lang=it');
        expect(metaShape.landscapePoster).toBe('https://art.example/landscape/27205.jpg?lang=it');

        const landscapeCfg = {
            patterns: {
                poster: 'https://art.example/p/{tmdb_id}.jpg',
                landscape: 'https://art.example/land/{tmdb_id}.jpg'
            }
        };
        const metaLand = sanitizeCatalogMeta(
            { id: 'tmdb:27205', type: 'movie', name: 'Inception', poster: RAW_POSTER },
            { userConfig: { artConfig: landscapeCfg } }
        );
        expect(metaLand.poster).toBe('https://art.example/p/27205.jpg');
        expect(metaLand.landscapePoster).toBe('https://art.example/land/27205.jpg');
    });

    test('placeholder {blur} passato al renderer senza logica locale di blur', () => {
        const blurCfg = {
            patterns: {
                thumbnail: 'https://art.example/thumb/{tmdb_id}/{season}/{episode}?blur={blur}'
            },
            blur: 'true'
        };
        const meta = sanitizeCatalogMeta(
            {
                id: 'tmdb:1396',
                type: 'series',
                name: 'Breaking Bad',
                poster: RAW_POSTER,
                videos: [{ id: 'tmdb:1396:1:2', season: 1, episode: 2, thumbnail: RAW_STILL }]
            },
            { userConfig: { artConfig: blurCfg }, isMetaDetail: true }
        );
        expect(meta.videos[0].thumbnail).toBe('https://art.example/thumb/1396/1/2?blur=true');
    });
});
