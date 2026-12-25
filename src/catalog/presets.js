// src/catalog/presets.js

const { F } = require('../indice/filters');
const { buildPresetFromFilters } = require('../indice');
const { defineCatalog } = require('./definition');

// Lista dei Cataloghi Pre-Configurati con query API TMDB "Hardcoded"
// Questo permette di bypassare l'AI per cataloghi perfetti e verificati.

const TMDB_GENRES = {
    MOVIE: { Action: 28, Adventure: 12, Animation: 16, Comedy: 35, Crime: 80, Documentary: 99, Drama: 18, Family: 10751, Fantasy: 14, History: 36, Horror: 27, Music: 10402, Mystery: 9648, Romance: 10749, SciFi: 878, Thriller: 53, War: 10752, Western: 37 },
    TV: { ActionAdventure: 10759, Animation: 16, Comedy: 35, Crime: 80, Documentary: 99, Drama: 18, Family: 10762, Kids: 10762, Mystery: 9648, News: 10763, Reality: 10764, SciFiFantasy: 10765, Soap: 10766, Talk: 10767, WarPolitics: 10768, Western: 37 }
};

const TMDB_COMPANIES = {
    Pixar: 3, Ghibli: 10342, Marvel: 420, DC: '429|9993|128064|184898', A24: 41077, Blumhouse: 3172, Disney: 2, DreamWorks: 521, Illumination: 3166, Lucasfilm: 1,
    // Produzione HBO/Max: HBO, HBO Films, HBO Documentary Films, HBO/Cinemax Documentary, le tre schede HBO Max presenti su TMDB.
    HBOFamily: '3268|7429|14914|11489|158691|306613|187379'
};

// Le collection TMDB dell'MCU sono divise per franchise. La keyword MCU
// agisce da controllo trasversale: alcune collection (es. Deadpool) includono
// anche pellicole pre-MCU e non sono sufficienti da sole.
const TMDB_COLLECTIONS = {
    MCU: [86311, 531241, 529892, 448150, 131292, 131295, 623911, 618529, 284433, 131296, 422834]
};

const TMDB_KEYWORDS = {
    MCU: 180547
};

const TMDB_PEOPLE = {
    Nolan: 525, Tarantino: 138, Spielberg: 488, Scorsese: 1032, Kubrick: 240, Villeneuve: 137427, Fincher: 7467,
    Lynch: 5602, DelToro: 10828, Peele: 291263, Eastwood: 190, Cameron: 2710, Bay: 865, Carpenter: 11770,
    Hitchcock: 2636, Scott: 578, Miyazaki: 608, Burton: 510, Jackson: 108, WesAnderson: 5655,
    DiCaprio: 6193, Cruise: 500, Reeves: 6384, BradPitt: 287, DeNiro: 380, JohnnyDepp: 85, Denzel: 5292, NicolasCage: 2963
};

const TMDB_NETWORKS = {
    HBO: 49, Netflix: 213, Amazon: 1024, DisneyPlus: 2739, AppleTV: 2552, Sky: 125,
    // HBO + HBO Max: il catalogo serie del brand, per produzione (network), non per disponibilità.
    HBOMax: '49|3186'
};

/**
 * I preset si costruiscono una volta al giorno.
 *
 * Sono un letterale di ~250 righe con quattro date calcolate (oggi, due mesi fa, sei mesi fa, 45
 * giorni fa) e vengono chiesti a ogni richiesta di catalogo: manifest, risoluzione dell'id,
 * definizione del catalogo, `catalogKind`. Ricostruirli ogni volta significa rifare il map e i
 * sort ricorsivi per un risultato che cambia solo allo scoccare della mezzanotte.
 *
 * La forma restituita è condivisa: nessun chiamante la muta (verificato con rg), tutti la leggono.
 */
let _cachePresets = { giorno: null, valore: null };

const getPresets = () => {
    const giorno = new Date().toISOString().split('T')[0];
    if (_cachePresets.giorno === giorno) return _cachePresets.valore;
    const valore = _costruisciPresets();
    _cachePresets = { giorno, valore };
    return valore;
};

const _costruisciPresets = () => {
    const today = new Date();
    const todayStr = today.toISOString().split('T')[0];

    const dMovies = new Date();
    dMovies.setMonth(dMovies.getMonth() - 2);
    const twoMonthsAgoStr = dMovies.toISOString().split('T')[0];

    const dSeries = new Date();
    dSeries.setMonth(dSeries.getMonth() - 6);
    const sixMonthsAgoStr = dSeries.toISOString().split('T')[0];

    const dWeek = new Date();
    dWeek.setDate(dWeek.getDate() - 45);
    const recentEpisodesWindowStr = dWeek.toISOString().split('T')[0];

    const rawPresets = [
        // =============================================
        // --- 🔥 TOP, TREND & TRAKT ---
        // =============================================
        { id: 'preset_pop_movies', name: 'Popolari (Film)', emoji: '🌟', category: "🔥 Top & Trend", type: 'movie', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', sort_by: 'popularity.desc', 'vote_count.gte': 100 }] },
        { id: 'preset_pop_series', name: 'Popolari (Serie)', emoji: '🌟', category: "🔥 Top & Trend", type: 'series', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', sort_by: 'popularity.desc', 'vote_count.gte': 50, without_keywords: '210024' }] },
        { id: 'preset_top_rated_movies', name: 'I più votati di sempre (Film)', emoji: '🏆', category: "🔥 Top & Trend", type: 'movie', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', sort_by: 'vote_average.desc', 'vote_count.gte': 1000 }] },
        { id: 'preset_top_rated_series', name: 'Le più votate di sempre (Serie)', emoji: '🏆', category: "🔥 Top & Trend", type: 'series', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', sort_by: 'vote_average.desc', 'vote_count.gte': 500, without_keywords: '210024' }] },
        { id: 'preset_new_movies', name: 'Nuove uscite (Film)', emoji: '🆕', category: "🔥 Top & Trend", type: 'movie', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', 'primary_release_date.lte': todayStr, 'primary_release_date.gte': twoMonthsAgoStr, sort_by: 'popularity.desc' }] },
        { id: 'preset_new_series', name: 'Nuove uscite (Serie)', emoji: '🆕', category: "🔥 Top & Trend", type: 'series', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', 'first_air_date.lte': todayStr, 'first_air_date.gte': sixMonthsAgoStr, sort_by: 'popularity.desc', without_keywords: '210024' }] },
        { id: 'preset_new_series_eps', name: 'Episodi recenti', emoji: '🆕', category: "🔥 Top & Trend", type: 'series', presentation_strategy: 'popularity', showEpisodeBadge: true, sortable: false, orderBy: '"last_air_date" DESC NULLS LAST', queries: [{ strategy: 'discovery', 'air_date.lte': todayStr, 'air_date.gte': recentEpisodesWindowStr, sort_by: 'popularity.desc', without_keywords: '210024' }] },
        // Soglia abbassata da 100 a 50: gli anime con 50-99 voti restavano fuori da ogni catalogo (825 orfani).
        { id: 'preset_pop_anime', isAnime: true, name: 'Anime popolari', emoji: '🌟', category: "🏮 Solo Anime", type: 'series', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_original_language: 'ja', with_genres: TMDB_GENRES.TV.Animation, sort_by: 'popularity.desc', 'vote_count.gte': 50, without_keywords: '198385,353318,214564,360629,284535,256466,356759' }] },

        // =============================================
        // --- 🎬 CINEMA, REGISTI & AUTORI ---
        // =============================================
        // Ordinamento per vote_average.desc con vote_count.gte: 100: i primi titoli sono
        // capolavori storici indiscussi (Schindler's List, Il cavaliere oscuro, Interstellar,
        // Twin Peaks, Pulp Fiction) senza le derive di popolarità temporanea (es. Disclosure Day).
        // Soglia 100 preserva inoltre le prime opere d'autore di Villeneuve e Lynch (pool 205).
        { id: 'preset_grandi_registi', name: 'I grandi registi', emoji: '🎬', category: "🎬 Cinema d'Autore & Registi", type: 'movie', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_crew: `${TMDB_PEOPLE.Nolan}|${TMDB_PEOPLE.Tarantino}|${TMDB_PEOPLE.Spielberg}|${TMDB_PEOPLE.Scorsese}|${TMDB_PEOPLE.Kubrick}|${TMDB_PEOPLE.Villeneuve}|${TMDB_PEOPLE.Fincher}|${TMDB_PEOPLE.Burton}|${TMDB_PEOPLE.WesAnderson}|${TMDB_PEOPLE.Lynch}|${TMDB_PEOPLE.Scott}`, without_genres: TMDB_GENRES.MOVIE.Documentary, 'with_runtime.gte': 60, sort_by: 'vote_average.desc', 'vote_count.gte': 100 }] },
        { id: 'preset_nolan', name: 'Regia: Christopher Nolan', emoji: '⏳', category: "🎬 Cinema d'Autore & Registi", type: 'movie', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_crew: TMDB_PEOPLE.Nolan, sort_by: 'vote_average.desc', 'vote_count.gte': 200 }] },
        { id: 'preset_tarantino', name: 'Regia: Quentin Tarantino', emoji: '🩸', category: "🎬 Cinema d'Autore & Registi", type: 'movie', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_crew: TMDB_PEOPLE.Tarantino, without_genres: TMDB_GENRES.MOVIE.Documentary, 'with_runtime.gte': 60, sort_by: 'vote_average.desc', 'vote_count.gte': 200 }] },
        { id: 'preset_scorsese', name: 'Regia: Martin Scorsese', emoji: '🔫', category: "🎬 Cinema d'Autore & Registi", type: 'movie', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_crew: TMDB_PEOPLE.Scorsese, sort_by: 'vote_average.desc', 'vote_count.gte': 200 }] },
        { id: 'preset_spielberg', name: 'Regia: Steven Spielberg', emoji: '🦖', category: "🎬 Cinema d'Autore & Registi", type: 'movie', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_crew: TMDB_PEOPLE.Spielberg, sort_by: 'revenue.desc', 'vote_count.gte': 20 }] },
        { id: 'preset_kubrick', name: 'Regia: Stanley Kubrick', emoji: '👁️', category: "🎬 Cinema d'Autore & Registi", type: 'movie', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_crew: TMDB_PEOPLE.Kubrick, without_genres: TMDB_GENRES.MOVIE.Documentary, 'with_runtime.gte': 60, sort_by: 'vote_average.desc', 'vote_count.gte': 100 }] },
        { id: 'preset_villeneuve', name: 'Regia: Denis Villeneuve', emoji: '🏜️', category: "🎬 Cinema d'Autore & Registi", type: 'movie', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_crew: TMDB_PEOPLE.Villeneuve, sort_by: 'vote_average.desc', 'vote_count.gte': 200 }] },
        { id: 'preset_fincher', name: 'Regia: David Fincher', emoji: '🔦', category: "🎬 Cinema d'Autore & Registi", type: 'movie', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_crew: TMDB_PEOPLE.Fincher, sort_by: 'vote_average.desc', 'vote_count.gte': 200 }] },
        { id: 'preset_burton', name: 'Regia: Tim Burton', emoji: '✂️', category: "🎬 Cinema d'Autore & Registi", type: 'movie', presentation_strategy: 'popularity', orderBy: '"popularity" DESC NULLS LAST, "vote_count" DESC, "id" ASC', queries: [{ strategy: 'discovery', with_crew: TMDB_PEOPLE.Burton, sort_by: 'popularity.desc', 'vote_count.gte': 20 }] },
        { id: 'preset_wesanderson', name: 'Regia: Wes Anderson', emoji: '🎨', category: "🎬 Cinema d'Autore & Registi", type: 'movie', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_crew: TMDB_PEOPLE.WesAnderson, without_genres: TMDB_GENRES.MOVIE.Documentary, 'with_runtime.gte': 60, sort_by: 'vote_average.desc', 'vote_count.gte': 200 }] },
        { id: 'preset_lynch', name: 'Regia: David Lynch', emoji: '☕', category: "🎬 Cinema d'Autore & Registi", type: 'movie', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_crew: TMDB_PEOPLE.Lynch, without_genres: TMDB_GENRES.MOVIE.Documentary, 'with_runtime.gte': 60, sort_by: 'vote_average.desc', 'vote_count.gte': 100 }] },
        { id: 'preset_scott', name: 'Regia: Ridley Scott', emoji: '👽', category: "🎬 Cinema d'Autore & Registi", type: 'movie', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_crew: TMDB_PEOPLE.Scott, without_genres: TMDB_GENRES.MOVIE.Documentary, 'with_runtime.gte': 60, sort_by: 'popularity.desc', 'vote_count.gte': 20 }] },

        // =============================================
        // --- 🎬 CINEMA, REGISTI & AUTORI (Attori) ---
        // =============================================
        { id: 'preset_actor_dicaprio', name: 'Con Leonardo DiCaprio', emoji: '⭐', category: "🎬 Cinema d'Autore & Registi", type: 'movie', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_cast: TMDB_PEOPLE.DiCaprio, without_genres: TMDB_GENRES.MOVIE.Documentary, 'with_runtime.gte': 60, sort_by: 'vote_average.desc', 'vote_count.gte': 200 }] },
        { id: 'preset_actor_cruise', name: 'Con Tom Cruise', emoji: '⭐', category: "🎬 Cinema d'Autore & Registi", type: 'movie', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_cast: TMDB_PEOPLE.Cruise, without_genres: TMDB_GENRES.MOVIE.Documentary, 'with_runtime.gte': 60, sort_by: 'popularity.desc', 'vote_count.gte': 20 }] },
        { id: 'preset_actor_reeves', name: 'Con Keanu Reeves', emoji: '⭐', category: "🎬 Cinema d'Autore & Registi", type: 'movie', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_cast: TMDB_PEOPLE.Reeves, without_genres: TMDB_GENRES.MOVIE.Documentary, 'with_runtime.gte': 60, sort_by: 'popularity.desc', 'vote_count.gte': 20 }] },
        { id: 'preset_brad_pitt', name: 'Con Brad Pitt', emoji: '👊', category: "🎬 Cinema d'Autore & Registi", type: 'movie', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_cast: TMDB_PEOPLE.BradPitt, sort_by: 'vote_average.desc', 'vote_count.gte': 200 }] },
        { id: 'preset_de_niro', name: 'Con Robert De Niro', emoji: '🚕', category: "🎬 Cinema d'Autore & Registi", type: 'movie', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_cast: TMDB_PEOPLE.DeNiro, without_genres: TMDB_GENRES.MOVIE.Documentary, 'with_runtime.gte': 60, sort_by: 'vote_average.desc', 'vote_count.gte': 200 }] },
        { id: 'preset_johnny_depp', name: 'Con Johnny Depp', emoji: '🏴‍☠️', category: "🎬 Cinema d'Autore & Registi", type: 'movie', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_cast: TMDB_PEOPLE.JohnnyDepp, without_genres: TMDB_GENRES.MOVIE.Documentary, 'with_runtime.gte': 60, sort_by: 'popularity.desc', 'vote_count.gte': 20 }] },
        { id: 'preset_denzel', name: 'Con Denzel Washington', emoji: '👮', category: "🎬 Cinema d'Autore & Registi", type: 'movie', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_cast: TMDB_PEOPLE.Denzel, sort_by: 'vote_average.desc', 'vote_count.gte': 200 }] },
        { id: 'preset_nicolas_cage', name: 'La follia di Nicolas Cage', emoji: '🔥', category: "🎬 Cinema d'Autore & Registi", type: 'movie', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_cast: TMDB_PEOPLE.NicolasCage, without_genres: TMDB_GENRES.MOVIE.Documentary, 'with_runtime.gte': 60, sort_by: 'popularity.desc', 'vote_count.gte': 20 }] },

        // =============================================
        // --- 🎬 CINEMA, REGISTI & AUTORI (Studios) ---
        // =============================================
        { id: 'preset_ghibli', isAnime: true, name: 'Studio Ghibli', emoji: '🍃', category: "🏮 Solo Anime", type: 'movie', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_companies: TMDB_COMPANIES.Ghibli, with_original_language: 'ja', sort_by: 'vote_average.desc', 'vote_count.gte': 200 }] },
        { id: 'preset_pixar', name: 'Pixar', emoji: '🧸', category: "👨‍👩‍👧‍👦 Bambini & Famiglia", type: 'movie', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_companies: TMDB_COMPANIES.Pixar, sort_by: 'vote_average.desc', 'vote_count.gte': 200 }] },
        { id: 'preset_a24', name: 'A24: cinema indipendente', emoji: '💎', category: "🎬 Cinema d'Autore & Registi", type: 'movie', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_companies: TMDB_COMPANIES.A24, sort_by: 'vote_average.desc', 'vote_count.gte': 100 }] },
        { id: 'preset_marvel', name: 'Marvel Cinematic Universe', emoji: '🦸', category: "🐉 Fantascienza & Fantasy", type: 'movie', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_collections: TMDB_COLLECTIONS.MCU.join('|'), with_keywords: TMDB_KEYWORDS.MCU, sort_by: 'revenue.desc', 'vote_count.gte': 20 }] },
        { id: 'preset_dc', name: 'DC Comics', emoji: '🦇', category: "🐉 Fantascienza & Fantasy", type: 'movie', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_companies: TMDB_COMPANIES.DC, sort_by: 'popularity.desc', 'vote_count.gte': 20 }] },
        { id: 'preset_blumhouse', name: 'Blumhouse: horror', emoji: '🔪', category: "👻 Brivido & Paura", type: 'movie', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_companies: TMDB_COMPANIES.Blumhouse, sort_by: 'popularity.desc', 'vote_count.gte': 20 }] },
        { id: 'preset_dreamworks', name: 'DreamWorks: animazione', emoji: '🐉', category: "👨‍👩‍👧‍👦 Bambini & Famiglia", type: 'movie', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_companies: TMDB_COMPANIES.DreamWorks, sort_by: 'vote_average.desc', 'vote_count.gte': 200 }] },
        { id: 'preset_disney_animation', name: 'Disney: classici animati', emoji: '🏰', category: "👨‍👩‍👧‍👦 Bambini & Famiglia", type: 'movie', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_companies: TMDB_COMPANIES.Disney, with_genres: TMDB_GENRES.MOVIE.Animation, sort_by: 'vote_average.desc', 'vote_count.gte': 200 }] },

        // =============================================
        // --- 🏮 ANIME & ASIA ---
        // =============================================
        { id: 'preset_kdrama_romance', name: 'K-drama: romantici', emoji: '🫰', category: "🌏 K-Drama, Dizi & Asia", type: 'series', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_original_language: 'ko', with_genres: '35,18', with_keywords: '9840', sort_by: 'popularity.desc', 'vote_count.gte': 5, without_keywords: '210024' }] },
        { id: 'preset_kdrama_thriller', name: 'K-drama: thriller & mistero', emoji: '🫰', category: "🌏 K-Drama, Dizi & Asia", type: 'series', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_original_language: 'ko', with_genres: '80,9648', sort_by: 'popularity.desc', 'vote_count.gte': 5, without_keywords: '210024' }] },
        { id: 'preset_asian_action', name: 'Azione asiatica', emoji: '🥋', category: "🌏 K-Drama, Dizi & Asia", type: 'movie', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_original_language: 'ja|ko|zh', with_origin_country: 'JP|KR|HK', without_tmdbIds: '1305781|12289|1357305', with_genres: '28', with_keywords: '779|780|1462|1794', without_genres: 16, without_keywords: '210024', sort_by: 'popularity.desc', 'vote_count.gte': 10 }] },
        { id: 'preset_cinema_coreano', name: 'Cinema coreano', emoji: '🇰🇷', category: "🌏 K-Drama, Dizi & Asia", type: 'movie', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_original_language: 'ko', sort_by: 'vote_average.desc', 'vote_count.gte': 200 }] },

        // =============================================
        // --- 🎬 CINEMA, REGISTI & AUTORI (Internazionale) ---
        // =============================================
        { id: 'preset_nordic_noir', name: 'Nordic noir', emoji: '❄️', category: "🕵️ Crimine, Mistero & Thriller", type: 'series', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_original_language: 'sv|da|no', with_genres: TMDB_GENRES.TV.Crime, sort_by: 'popularity.desc', 'vote_count.gte': 10, without_keywords: '210024' }] },
        { id: 'preset_spanish_thriller', name: 'Thriller spagnoli', emoji: '🇪🇸', category: "🕵️ Crimine, Mistero & Thriller", type: 'movie', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_original_language: 'es', with_genres: TMDB_GENRES.MOVIE.Thriller, sort_by: 'vote_average.desc', 'vote_count.gte': 100 }] },
        { id: 'preset_british_crime', name: 'Gialli & crime inglesi', emoji: '🇬🇧', category: "🕵️ Crimine, Mistero & Thriller", type: 'series', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_origin_country: 'GB', with_original_language: 'en', with_genres: `${TMDB_GENRES.TV.Crime}|${TMDB_GENRES.TV.Mystery}`, with_keywords: '703|15167|12570|207046|161982|180668|157241|189402|10051', sort_by: 'popularity.desc', 'vote_count.gte': 20, without_keywords: '210024|1329|1680|1812|276|478|5746|4227|242|1192' }] },
        { id: 'preset_bollywood', name: 'Bollywood & cinema indiano', emoji: '🇮🇳', category: "🌏 K-Drama, Dizi & Asia", type: 'movie', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_original_language: 'hi', with_origin_country: 'IN', sort_by: 'popularity.desc', 'vote_count.gte': 50 }] },
        { id: 'preset_french_cinema', name: 'Cinema francese d\'autore', category: "🎬 Cinema d'Autore & Registi", type: 'movie', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_original_language: 'fr', sort_by: 'vote_average.desc', 'vote_average.gte': 7.0, 'vote_count.gte': 100 }] },
        { id: 'preset_italian_cinema', name: 'Cinema italiano', emoji: '🇮🇹', category: "🎬 Cinema d'Autore & Registi", type: 'movie', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_original_language: 'it', sort_by: 'vote_average.desc', 'vote_count.gte': 200 }] },
        { id: 'preset_german_dark', name: 'Serie tedesche', emoji: '🇩🇪', category: "🕵️ Crimine, Mistero & Thriller", type: 'series', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_original_language: 'de', with_genres: `${TMDB_GENRES.TV.Crime}|${TMDB_GENRES.TV.Mystery}`, without_genres: `${TMDB_GENRES.TV.Soap}|${TMDB_GENRES.TV.Comedy}|${TMDB_GENRES.TV.Kids}|10751`, without_keywords: '9840|11001|208349|11612|13005', sort_by: 'popularity.desc', 'vote_count.gte': 10 }] },

        // =============================================
        // --- 🎭 GENERI & TEMATICHE (Epoche) ---
        // =============================================
        { id: 'preset_80s_movies', name: 'Cult anni \'80', category: "🔥 Top & Trend", type: 'movie', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', 'primary_release_date.gte': '1980-01-01', 'primary_release_date.lte': '1989-12-31', sort_by: 'vote_average.desc', 'vote_count.gte': 200 }] },
        { id: 'preset_90s_movies', name: 'Classici anni \'90', category: "🔥 Top & Trend", type: 'movie', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', 'primary_release_date.gte': '1990-01-01', 'primary_release_date.lte': '1999-12-31', sort_by: 'vote_average.desc', 'vote_count.gte': 200 }] },
        { id: 'preset_00s_movies', name: 'Classici anni 2000', emoji: '💿', category: "🔥 Top & Trend", type: 'movie', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', 'primary_release_date.gte': '2000-01-01', 'primary_release_date.lte': '2009-12-31', sort_by: 'vote_average.desc', 'vote_count.gte': 200 }] },
        { id: 'preset_oscar_winners', name: 'Acclamati dalla critica', emoji: '📰', category: "🔥 Top & Trend", type: 'movie', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', sort_by: 'popularity.desc', 'vote_average.gte': 7.8, 'vote_count.gte': 1000 }] },
        { id: 'preset_cult_classics', name: 'Film di culto', emoji: '🙌', category: "🔥 Top & Trend", type: 'movie', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_keywords: '6158|155493|11532', sort_by: 'vote_average.desc', 'vote_average.gte': 6.2, 'vote_count.gte': 300 }] },
        { id: 'preset_blockbusters', name: 'Campioni d\'incasso', category: "🔥 Top & Trend", type: 'movie', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', sort_by: 'revenue.desc', 'vote_count.gte': 20, 'revenue.gte': 1000000 }] },

        // =============================================
        // --- 🎭 GENERI & TEMATICHE (Mood) ---
        // =============================================
        { id: 'preset_mindfuck', name: 'Mindfuck & colpi di scena (Film)', emoji: '🤯', category: "🕵️ Crimine, Mistero & Thriller", type: 'movie', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_genres: '9648|53|878', with_keywords: '275311|174089|169411|6262|243230|10854', without_genres: 16, without_keywords: '9715|180547', 'vote_average.gte': 6.0, sort_by: 'popularity.desc', 'vote_count.gte': 50 }] },
        { id: 'preset_mindfuck_series', name: 'Mindfuck & colpi di scena (Serie)', emoji: '🤯', category: "🐉 Fantascienza & Fantasy", type: 'series', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_genres: `${TMDB_GENRES.TV.SciFiFantasy}|${TMDB_GENRES.TV.Mystery}`, with_keywords: '275311|174089|169411|10854|232878|2423|175629|12565|309029', without_genres: `${TMDB_GENRES.TV.Soap}|${TMDB_GENRES.TV.Kids}|10751|16`, without_keywords: '210024|193400|9715|180547|243230|186760|4379', sort_by: 'popularity.desc', 'vote_count.gte': 20 }] },
        { id: 'preset_feel_good', name: 'Buonumore', emoji: '😊', category: "🍿 Serata Leggera & Risate", type: 'movie', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_genres: '35,10751', without_genres: '18,27', sort_by: 'vote_average.desc', 'vote_average.gte': 6.5, 'vote_count.gte': 200 }] },
        { id: 'preset_pure_comedy', name: 'Commedie pure', emoji: '😂', category: "🍿 Serata Leggera & Risate", type: 'movie', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_genres: TMDB_GENRES.MOVIE.Comedy, without_genres: `${TMDB_GENRES.MOVIE.Drama},${TMDB_GENRES.MOVIE.Romance},${TMDB_GENRES.MOVIE.Horror},${TMDB_GENRES.MOVIE.Thriller},${TMDB_GENRES.MOVIE.Crime}`, sort_by: 'popularity.desc', 'vote_count.gte': 20 }] },
        { id: 'preset_horror_all', name: 'Horror: i migliori', emoji: '👻', category: "👻 Brivido & Paura", type: 'movie', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_genres: TMDB_GENRES.MOVIE.Horror, without_keywords: '210024', sort_by: 'vote_average.desc', 'vote_count.gte': 200, 'vote_average.gte': 6.5 }] },
        { id: 'preset_scary_horror', name: 'Horror atmosferico & soprannaturale', emoji: '👻', category: "👻 Brivido & Paura", type: 'movie', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_genres: TMDB_GENRES.MOVIE.Horror, with_keywords: '3335|9706|6152|10224', sort_by: 'vote_average.desc', 'vote_count.gte': 200 }] },
        { id: 'preset_slasher_gore', name: 'Slasher & splatter', emoji: '🪓', category: "👻 Brivido & Paura", type: 'movie', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_genres: TMDB_GENRES.MOVIE.Horror, with_keywords: '12339|10714|10292|14546', sort_by: 'popularity.desc', 'vote_count.gte': 50, without_keywords: '12377|3133' }] },
        { id: 'preset_whodunit', name: 'Whodunit & indagini (Film)', emoji: '🔎', category: "🕵️ Crimine, Mistero & Thriller", type: 'movie', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_genres: `${TMDB_GENRES.MOVIE.Mystery}|${TMDB_GENRES.MOVIE.Crime}`, without_genres: TMDB_GENRES.MOVIE.Western, with_keywords: '12570|207046', without_keywords: '12339|305666', sort_by: 'popularity.desc', 'vote_count.gte': 50 }] },
        { id: 'preset_whodunit_series', name: 'Whodunit & indagini (Serie)', emoji: '🔎', category: "🕵️ Crimine, Mistero & Thriller", type: 'series', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_genres: `${TMDB_GENRES.TV.Mystery}|${TMDB_GENRES.TV.Crime}`, without_genres: TMDB_GENRES.TV.Soap, with_keywords: '12570|207046', sort_by: 'popularity.desc', 'vote_count.gte': 15, without_keywords: '210024|199262|194610' }] },
        { id: 'preset_apocalypse_survival', name: 'Apocalisse & sopravvivenza', emoji: '🏕️', category: "👻 Brivido & Paura", type: 'movie', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_keywords: '10349|12332|10150|359337|4565', sort_by: 'popularity.desc', 'vote_count.gte': 50, without_keywords: '12377' }] },
        // Nei cataloghi di genere si usa solo l'esclusione dell'animazione: la whitelist di lingua
        // serve nei cataloghi mainstream/generici, mentre nelle nicchie il live-action asiatico è in promessa.
        { id: 'preset_cyberpunk', name: 'Cyberpunk & distopia (Film)', emoji: '🤖', category: "🐉 Fantascienza & Fantasy", type: 'movie', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_genres: TMDB_GENRES.MOVIE.SciFi, without_genres: 16, with_keywords: '12190|309101|178712|2137|180440|156338|318169|220486|231350|244840|162127|162130', without_keywords: '161176|3801|210024', sort_by: 'vote_average.desc', 'vote_count.gte': 100 }] },
        { id: 'preset_sad_romance', name: 'Strappalacrime', category: "🍿 Serata Leggera & Risate", type: 'movie', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_genres: `${TMDB_GENRES.MOVIE.Drama},${TMDB_GENRES.MOVIE.Romance}`, without_keywords: '210024', sort_by: 'vote_average.desc', 'vote_count.gte': 200, 'vote_average.gte': 7.0 }] },
        { id: 'preset_heist', name: 'Rapine & colpi grossi', emoji: '💰', category: "💥 Adrenalina & Avventura", type: 'movie', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_genres: `${TMDB_GENRES.MOVIE.Crime}|${TMDB_GENRES.MOVIE.Action}`, with_keywords: '10051', without_genres: 10751, without_keywords: '9715|180547', sort_by: 'vote_average.desc', 'vote_count.gte': 200 }] },
        // Sorelle del grafo (sorelle-affini.json), scelte a mano: biographical, biographical drama, semi-biographical.
        { id: 'preset_true_story', name: 'Biopic & storie vere', emoji: '📖', category: "🌍 Documentari & Storie Vere", type: 'movie', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_keywords: '5565|159289|345513|340972|234765', sort_by: 'vote_average.desc', 'vote_average.gte': 7.0, 'vote_count.gte': 200 }] },
        { id: 'preset_videogame_movies', name: 'Tratti da videogiochi (Film)', emoji: '🎮', category: "🔥 Altri Cataloghi", type: 'movie', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_keywords: '41645', sort_by: 'popularity.desc', 'vote_count.gte': 50 }] },
        { id: 'preset_stand_up', name: 'Stand-up comedy', emoji: '🎤', category: "🍿 Serata Leggera & Risate", type: 'movie', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_keywords: '9716', with_genres: TMDB_GENRES.MOVIE.Comedy, without_genres: `${TMDB_GENRES.MOVIE.Drama},${TMDB_GENRES.MOVIE.Documentary}`, sort_by: 'popularity.desc', 'vote_count.gte': 50 }] },
        { id: 'preset_musical', name: 'Musical', emoji: '🎵', category: "🍿 Serata Leggera & Risate", type: 'movie', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_genres: TMDB_GENRES.MOVIE.Music, with_keywords: '4344', without_keywords: '5699|5565', sort_by: 'vote_average.desc', 'vote_count.gte': 200 }] },
        { id: 'preset_war_movies', name: 'Film di guerra', emoji: '🪖', category: "💥 Adrenalina & Avventura", type: 'movie', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_genres: TMDB_GENRES.MOVIE.War, sort_by: 'vote_average.desc', 'vote_count.gte': 200 }] },
        { id: 'preset_western', name: 'Western', emoji: '🤠', category: "💥 Adrenalina & Avventura", type: 'movie', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_genres: TMDB_GENRES.MOVIE.Western, sort_by: 'vote_average.desc', 'vote_count.gte': 200 }] },

        // =============================================
        // --- 🎭 GENERI & TEMATICHE (Sottogeneri) ---
        // =============================================
        { id: 'preset_epic_historical', name: 'Kolossal & epopee storiche', emoji: '⚔️', category: "🔥 Altri Cataloghi", type: 'movie', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_genres: TMDB_GENRES.MOVIE.History, without_genres: TMDB_GENRES.MOVIE.Animation, with_keywords: '278700|188270|348322|374524|12995', without_keywords: '210024|917|918|195240|6148|214780|222517|1432|229169|840|5096|189411|252806|7567', sort_by: 'vote_average.desc', 'vote_count.gte': 20 }], weights: { tmdb: 1.5, trakt: 0.5 } },
        // Sorelle del grafo (sorelle-affini.json), scelte a mano: american spy, russian spy, british spy, female spy, kgb, espionage, spy thriller.
        { id: 'preset_spy_action', name: 'Spionaggio & agenti segreti', emoji: '🕵️', category: "💥 Adrenalina & Avventura", type: 'movie', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_genres: `${TMDB_GENRES.MOVIE.Action}|${TMDB_GENRES.MOVIE.Thriller}`, with_keywords: '470|4289|197822|190654|14618|18117|3278|5265|217282', sort_by: 'revenue.desc', 'vote_count.gte': 100 }] },
        { id: 'preset_neo_noir', name: 'Neo-noir & detective oscuri (Film)', emoji: '🚬', category: "🕵️ Crimine, Mistero & Thriller", type: 'movie', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_genres: `${TMDB_GENRES.MOVIE.Crime}|${TMDB_GENRES.MOVIE.Mystery}`, with_keywords: '207268|9807', sort_by: 'popularity.desc', 'vote_count.gte': 50 }] },
        { id: 'preset_neo_noir_series', name: 'Neo-noir & detective oscuri (Serie)', emoji: '🚬', category: "🕵️ Crimine, Mistero & Thriller", type: 'series', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_genres: `${TMDB_GENRES.TV.Crime}|${TMDB_GENRES.TV.Drama}`, with_keywords: '207268', without_genres: TMDB_GENRES.TV.Animation, sort_by: 'popularity.desc', 'vote_count.gte': 15, without_keywords: '210024' }] },
        // Sorelle del grafo (sorelle-affini.json), scelte a mano: outer space, space travel, space mission, nasa, space shuttle.
        { id: 'preset_space_hard_scifi', name: 'Spazio profondo & odissee cosmiche', emoji: '🚀', category: "🐉 Fantascienza & Fantasy", type: 'movie', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_genres: TMDB_GENRES.MOVIE.SciFi, with_keywords: '191132|1612|156039|14626|3388|256156|293350|252634|3801|4040|1432|161289', without_genres: '16|14|35|10751|10770', without_keywords: '9715|180547', sort_by: 'vote_average.desc', 'vote_average.gte': 6.0, 'vote_count.gte': 100 }], weights: { tmdb: 1.2, trakt: 0.8 } },
        { id: 'preset_disaster_movies', name: 'Film catastrofici', emoji: '🌋', category: "💥 Adrenalina & Avventura", type: 'movie', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_genres: `${TMDB_GENRES.MOVIE.Action}|${TMDB_GENRES.MOVIE.SciFi}`, with_keywords: '10617|5096|189411', sort_by: 'popularity.desc', 'vote_count.gte': 5 }] },
        { id: 'preset_martial_arts', name: 'Arti marziali & kung fu', emoji: '🥋', category: "💥 Adrenalina & Avventura", type: 'movie', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_genres: TMDB_GENRES.MOVIE.Action, with_keywords: '779', without_keywords: '210024', sort_by: 'vote_average.desc', 'vote_count.gte': 200 }] },
        { id: 'preset_time_travel_movies', name: 'Viaggi nel tempo (Film)', emoji: '⏱️', category: "🐉 Fantascienza & Fantasy", type: 'movie', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_genres: TMDB_GENRES.MOVIE.SciFi, without_genres: 16, with_keywords: '4379', without_keywords: '210024', sort_by: 'vote_average.desc', 'vote_count.gte': 200 }] },

        // =============================================
        // --- 📺 SERIE TV & DOCU (Tematiche) ---
        // =============================================
        { id: 'preset_tv_mafia', name: 'Mafia, cartelli & gangster', emoji: '🕴️', category: "🕵️ Crimine, Mistero & Thriller", type: 'series', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_genres: `${TMDB_GENRES.TV.Crime}|${TMDB_GENRES.TV.Drama}`, with_keywords: '10291|10391|1794|33421|18026|3149', sort_by: 'popularity.desc', 'vote_count.gte': 10, without_keywords: '210024' }] },
        { id: 'preset_tv_high_fantasy', name: 'Fantasy epico', emoji: '🧙', category: "🐉 Fantascienza & Fantasy", type: 'series', presentation_strategy: 'popularity', descrizione: 'Serie fantasy epiche occidentali (alta qualità: voto ≥ 7, pubblico ampio), senza animazione e produce asiatiche.', queries: [{ strategy: 'discovery', with_genres: TMDB_GENRES.TV.SciFiFantasy, without_genres: `${TMDB_GENRES.TV.Kids},10751,16`, with_keywords: '170362|211227|188270|604|234213|12554', without_keywords: '210024|298549|3133|616|9715|180547|250593|15032|315058|9706', without_original_language: 'zh|ko|ja', 'vote_average.gte': 7.0, 'vote_count.gte': 200, sort_by: 'vote_average.desc' }] },
        { id: 'preset_tv_dystopia', name: 'Futuri distopici', emoji: '🏆', category: "🐉 Fantascienza & Fantasy", type: 'series', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_genres: TMDB_GENRES.TV.SciFiFantasy, with_keywords: '4565|12190|178712|244840|179823|325774|194801', without_genres: `${TMDB_GENRES.TV.Kids}|${TMDB_GENRES.TV.Comedy}|16|10751`, sort_by: 'popularity.desc', 'vote_count.gte': 10, without_keywords: '161176|3801|207826|293198|4379|2321|220571|210024' }] },
        { id: 'preset_tv_politics', name: 'Intrighi politici & potere', emoji: '🏛️', category: "🕵️ Crimine, Mistero & Thriller", type: 'series', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_genres: `${TMDB_GENRES.TV.WarPolitics}|${TMDB_GENRES.TV.Drama}`, without_genres: `${TMDB_GENRES.TV.Kids}|10751|${TMDB_GENRES.TV.Soap}|${TMDB_GENRES.TV.Comedy}`, with_keywords: '6078|6086|188277|298528', without_keywords: '10410|34038|210024', sort_by: 'popularity.desc', 'vote_count.gte': 10 }] },
        // 9715 mantiene il vincolo supereroe; segnali dark mirati (antihero, dark, vigilante,
        // gore, adult animation, asylum, organized crime, neo-noir, dark comedy). Esclusi Western,
        // videogiochi (41645), Zorro/far west (232481, 155573), con voto minimo 6.0 (fuori trash).
        // Animazione adulta preservata (Batman TAS, Invincible, Spawn, The Maxx).
        { id: 'preset_tv_superheroes_dark', name: 'Supereroi oscuri', emoji: '🦸‍♂️', category: "🐉 Fantascienza & Fantasy", type: 'series', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_genres: `${TMDB_GENRES.TV.ActionAdventure}|${TMDB_GENRES.TV.Crime}|${TMDB_GENRES.TV.Drama}|${TMDB_GENRES.TV.SciFiFantasy}|${TMDB_GENRES.TV.Mystery}`, without_genres: `${TMDB_GENRES.TV.Kids},${TMDB_GENRES.TV.Comedy},${TMDB_GENRES.TV.Western}`, with_keywords: '9715,2095|259094|7002|193551|158456|155587|210162|286125|315058|283085|288394|177895|10292|161919|2884|10291|207268|10123', without_keywords: '210024|41645|232481|155573|246968|157186|169411', 'vote_average.gte': 6.0, sort_by: 'popularity.desc', 'vote_count.gte': 20 }] },
        { id: 'preset_tv_horror', name: 'Serie horror & soprannaturali', emoji: '👻', category: "👻 Brivido & Paura", type: 'series', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_genres: TMDB_GENRES.TV.Drama, with_keywords: '6152|3335', sort_by: 'vote_average.desc', 'vote_count.gte': 100, without_keywords: '210024' }] },

        // =============================================
        // --- 📺 SERIE TV & DOCU (Formati) ---
        // =============================================
        { id: 'preset_nature_docs', name: 'Documentari: natura & animali', emoji: '🌿', category: "🌍 Documentari & Storie Vere", type: 'movie', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_genres: TMDB_GENRES.MOVIE.Documentary, with_keywords: '18330|18165|9902|221355|284176', sort_by: 'vote_average.desc', 'vote_count.gte': 30 }] },
        { id: 'preset_nature_series_docs', name: 'Docuserie: natura & animali', emoji: '🌿', category: "🌍 Documentari & Storie Vere", type: 'series', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_genres: TMDB_GENRES.TV.Documentary, with_keywords: '18330|18165|9902|221355|284176', sort_by: 'popularity.desc', 'vote_count.gte': 30, without_keywords: '210024' }] },
        { id: 'preset_space_docs', name: 'Documentari: cosmo & spazio', emoji: '🚀', category: "🌍 Documentari & Storie Vere", type: 'movie', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_genres: TMDB_GENRES.MOVIE.Documentary, with_keywords: '191132|191092|4040|14626|41608|226240|329711|10222|162429', sort_by: 'popularity.desc', 'vote_count.gte': 10 }] },
        // Sorelle del grafo (sorelle-affini.json), scelte a mano: ocean, atlantic ocean, scuba diving, diver, diving.
        { id: 'preset_sea_movie_docs', name: 'Documentari: abissi & oceani', emoji: '🌊', category: "🌍 Documentari & Storie Vere", type: 'movie', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_genres: TMDB_GENRES.MOVIE.Documentary, with_keywords: '658|240494|4676|15066|155529|15097|14785|240075|232412|3343|2769|367878|195857|270|1913|10503|33782|269', sort_by: 'popularity.desc', 'vote_count.gte': 10 }] },
        { id: 'preset_sea_series_docs', name: 'Docuserie: abissi & oceani', emoji: '🌊', category: "🌍 Documentari & Storie Vere", type: 'series', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_genres: TMDB_GENRES.TV.Documentary, with_keywords: '270|240494|4676|15066|155529|15097|14785|240075|232412|2769|367878|195857', sort_by: 'popularity.desc', 'vote_count.gte': 5, without_keywords: '210024' }] },
        { id: 'preset_true_crime', name: 'Docuserie: true crime', emoji: '🚨', category: "🌍 Documentari & Storie Vere", type: 'series', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_genres: TMDB_GENRES.TV.Documentary, with_keywords: '33722', sort_by: 'popularity.desc', 'vote_count.gte': 50, without_keywords: '210024' }] },
        { id: 'preset_sports_docs', name: 'Docuserie: sport & atleti', emoji: '🌍', category: "🌍 Documentari & Storie Vere", type: 'series', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_genres: TMDB_GENRES.TV.Documentary, with_keywords: '6075|159290|274126', sort_by: 'popularity.desc', 'vote_count.gte': 5, without_keywords: '210024' }] },
        { id: 'preset_doc_music_legends', name: 'Leggende della musica', emoji: '🎸', category: "🌍 Documentari & Storie Vere", type: 'movie', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_genres: `${TMDB_GENRES.MOVIE.Documentary},${TMDB_GENRES.MOVIE.Music}`, with_keywords: '345747|5565|156137|6579', sort_by: 'vote_average.desc', 'vote_count.gte': 30 }] },
        { id: 'preset_doc_food_travel', name: 'Docuserie: cibo & viaggi', emoji: '🍔', category: "🌍 Documentari & Storie Vere", type: 'series', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_genres: TMDB_GENRES.TV.Documentary, with_keywords: '1918|9935|10637|233721', sort_by: 'popularity.desc', 'vote_count.gte': 5, without_keywords: '210024' }] },
        { id: 'preset_doc_history_war', name: 'Docuserie: storia & guerre mondiali', emoji: '🪖', category: "🌍 Documentari & Storie Vere", type: 'series', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_genres: TMDB_GENRES.TV.Documentary, with_keywords: '1956|2504|258077|221689|282633', sort_by: 'popularity.desc', 'vote_count.gte': 10, without_keywords: '210024' }] },
        { id: 'preset_doc_tech_future', name: 'Documentari: tecnologia & futuro', emoji: '💻', category: "🌍 Documentari & Storie Vere", type: 'movie', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_genres: TMDB_GENRES.MOVIE.Documentary, with_keywords: '1576|310|11615|4377|14544|2157|220336|275292|287817|176834|209853|210275|237481|244256|316666', sort_by: 'popularity.desc', 'vote_count.gte': 15 }] },
        { id: 'preset_big_sagas', name: 'Le grandi saghe', emoji: '💍', category: "💥 Adrenalina & Avventura", type: 'movie', presentation_strategy: 'popularity', descrizione: 'Franchise d\'avventura (niente supereroi né animazione), voto medio ≥ 6.8 e pubblico ampio.', queries: [{ strategy: 'discovery', with_keywords: '306278|161176|9663', without_companies: '420|429|9993|128064|184898', without_genres: '16|99', 'vote_average.gte': 6.8, 'vote_count.gte': 400, sort_by: 'vote_average.desc' }] },

        // =============================================
        // --- 🎭 GENERI & TEMATICHE (Formati) ---
        // =============================================
        { id: 'preset_miniseries', name: 'Miniserie di qualità', emoji: '📺', category: "🕵️ Crimine, Mistero & Thriller", type: 'series', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_genres: TMDB_GENRES.TV.Drama, with_keywords: '11162', with_status: 'Ended', 'number_of_seasons.lte': 1, 'number_of_episodes.lte': 10, sort_by: 'vote_average.desc', 'vote_count.gte': 100, without_keywords: '210024|324571' }] },
        { id: 'preset_anthology', name: 'Serie antologiche', emoji: '📦', category: "🕵️ Crimine, Mistero & Thriller", type: 'series', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_keywords: '9706|250593|362620', without_genres: TMDB_GENRES.TV.Soap, sort_by: 'popularity.desc', 'vote_count.gte': 50, without_keywords: '210024|1157' }] },
        { id: 'preset_sketch_comedy', name: 'Sketch comedy', emoji: '😂', category: "🍿 Serata Leggera & Risate", type: 'series', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_genres: TMDB_GENRES.TV.Comedy, with_keywords: '156203', sort_by: 'popularity.desc', 'vote_count.gte': 5, without_keywords: '210024' }] },

        // =============================================
        // --- 📺 SERIE TV & DOCU ---
        // =============================================
        { id: 'preset_sitcoms', name: 'Sitcom americane', emoji: '🛋️', category: "🍿 Serata Leggera & Risate", type: 'series', presentation_strategy: 'popularity', descrizione: 'Commedie americane live-action (esclusi cartoni e produzioni non USA), voto ≥ 6.5.', queries: [{ strategy: 'discovery', with_genres: TMDB_GENRES.TV.Comedy, with_keywords: '9840|193171|9713', with_origin_country: 'US', without_genres: '16', sort_by: 'popularity.desc', 'vote_count.gte': 100, 'vote_average.gte': 6.5, without_keywords: '210024' }] },
        { id: 'preset_medical_drama', name: 'Medical drama', emoji: '🩺', category: "🍿 Serata Leggera & Risate", type: 'series', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_genres: TMDB_GENRES.TV.Drama, with_keywords: '208788', sort_by: 'popularity.desc', 'vote_count.gte': 20, without_keywords: '210024' }] },
        { id: 'preset_crime_procedural', name: 'Procedurali', emoji: '🚨', category: "🕵️ Crimine, Mistero & Thriller", type: 'series', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_genres: TMDB_GENRES.TV.Crime, with_keywords: '268067|15167|180668|189402', sort_by: 'popularity.desc', 'vote_count.gte': 20, without_keywords: '210024' }] },
        { id: 'preset_teen_drama', name: 'Teen drama & coming of age', emoji: '🎒', category: "🍿 Serata Leggera & Risate", type: 'series', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_genres: TMDB_GENRES.TV.Drama, without_genres: '35', with_keywords: '193400|155722|6270|296608|11870|33910', sort_by: 'popularity.desc', 'vote_count.gte': 20, without_keywords: '210024|268067' }] },
        { id: 'preset_time_travel', name: 'Viaggi nel tempo (Serie)', emoji: '⏱️', category: "🐉 Fantascienza & Fantasy", type: 'series', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_genres: TMDB_GENRES.TV.SciFiFantasy, with_keywords: '4379', sort_by: 'vote_average.desc', 'vote_count.gte': 100, without_keywords: '210024' }] },
        { id: 'preset_legal_drama', name: 'Legal drama & tribunali', emoji: '⚖️', category: "🕵️ Crimine, Mistero & Thriller", type: 'series', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_genres: TMDB_GENRES.TV.Drama, with_keywords: '222517|33519', sort_by: 'popularity.desc', 'vote_count.gte': 20, without_keywords: '210024' }] },
        { id: 'preset_tv_thriller', name: 'Thriller & suspense', emoji: '😱', category: "🕵️ Crimine, Mistero & Thriller", type: 'series', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_genres: `${TMDB_GENRES.TV.Mystery}|${TMDB_GENRES.TV.Crime}`, without_genres: `${TMDB_GENRES.TV.Soap}|${TMDB_GENRES.TV.Comedy}|${TMDB_GENRES.TV.Kids}|10751`, with_keywords: '316362|288394|12565', without_keywords: '9840|208349|11001|11612|13005|210024', sort_by: 'popularity.desc', 'vote_count.gte': 100 }] },

        // =============================================
        // --- 🏮 ANIME & ASIA (Sottogeneri via Kitsu) ---
        // =============================================
        { id: 'preset_anime_simulcast', isAnime: true, name: 'Simulcast (nuovi episodi)', emoji: '📺', category: "🏮 Solo Anime", type: 'series', presentation_strategy: 'popularity', showEpisodeBadge: true, _provider: 'airing_state', sortable: false, queries: [{ provider: 'airing_state', strategy: 'recent_episodes' }] },
        { id: 'preset_anime_shonen', isAnime: true, name: 'Anime: battle shōnen', emoji: '🔥', category: "🏮 Solo Anime", type: 'series', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_genres: TMDB_GENRES.TV.Animation, with_keywords: '14643|779|33637|180734', without_keywords: '6075|9840|9914|190370', with_original_language: 'ja', sort_by: 'popularity.desc', 'vote_count.gte': 50, permissive_recent: true }] },
        { id: 'preset_anime_seinen', isAnime: true, name: 'Anime: seinen', emoji: '🍷', category: "🏮 Solo Anime", type: 'series', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_genres: TMDB_GENRES.TV.Animation, with_keywords: '195668', without_keywords: '206437|207826|307891|7289|317537', with_original_language: 'ja', sort_by: 'vote_average.desc', 'vote_count.gte': 50 }] },
        { id: 'preset_anime_shoujo', isAnime: true, name: 'Anime: shōjo', emoji: '🌸', category: "🏮 Solo Anime", type: 'series', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_genres: TMDB_GENRES.TV.Animation, with_keywords: '206437', with_original_language: 'ja', sort_by: 'popularity.desc', 'vote_count.gte': 50, permissive_recent: true }] },
        { id: 'preset_anime_slice_of_life', isAnime: true, name: 'Anime: slice of life', emoji: '☕', category: "🏮 Solo Anime", type: 'series', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_genres: TMDB_GENRES.TV.Animation, without_genres: `${TMDB_GENRES.TV.ActionAdventure}|${TMDB_GENRES.TV.Crime}`, with_keywords: '9914', without_keywords: '6075', with_original_language: 'ja', sort_by: 'vote_average.desc', 'vote_count.gte': 50 }] },
        { id: 'preset_anime_mecha', isAnime: true, name: 'Anime: mecha & robot', emoji: '🤖', category: "🏮 Solo Anime", type: 'series', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_genres: TMDB_GENRES.TV.Animation, with_keywords: '10046', without_keywords: '235790|10541|347667', with_original_language: 'ja', sort_by: 'popularity.desc', 'vote_count.gte': 50, permissive_recent: true }] },
        { id: 'preset_anime_isekai', isAnime: true, name: 'Anime: isekai & fantasy', emoji: '🌀', category: "🏮 Solo Anime", type: 'series', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_genres: TMDB_GENRES.TV.Animation, with_keywords: '237451', with_original_language: 'ja', sort_by: 'popularity.desc', 'vote_count.gte': 50, permissive_recent: true }] },
        { id: 'preset_anime_dark', isAnime: true, name: 'Anime: dark & psicologico', emoji: '💀', category: "🏮 Solo Anime", type: 'series', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_genres: TMDB_GENRES.TV.Animation, with_keywords: '177895|272553', with_original_language: 'ja', sort_by: 'vote_average.desc', 'vote_count.gte': 50 }] },
        { id: 'preset_anime_action', isAnime: true, name: 'Anime: azione & combattimento', emoji: '💥', category: "🏮 Solo Anime", type: 'series', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_genres: `${TMDB_GENRES.TV.Animation},${TMDB_GENRES.TV.ActionAdventure}`, with_original_language: 'ja', sort_by: 'popularity.desc', 'vote_count.gte': 100, without_keywords: '198385,353318,214564,360629,284535,256466,356759' }] },
        { id: 'preset_anime_sports', isAnime: true, name: 'Anime: sport & competizione', emoji: '🏐', category: "🏮 Solo Anime", type: 'series', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_genres: TMDB_GENRES.TV.Animation, with_keywords: '6075', without_keywords: '287664|15111', with_original_language: 'ja', sort_by: 'vote_average.desc', 'vote_count.gte': 15 }] },
        { id: 'preset_donghua', name: 'Donghua', emoji: '🇨🇳', category: "🏮 Solo Anime", type: 'series', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_genres: TMDB_GENRES.TV.Animation, with_original_language: 'zh', sort_by: 'popularity.desc' }] },

        // =============================================
        // --- 🏮 ANIME & ASIA (Classici & Film via Kitsu) ---
        // =============================================
        { id: 'preset_anime_classic', isAnime: true, name: 'Anime classici (\'80/\'90)', category: "🏮 Solo Anime", type: 'series', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_genres: TMDB_GENRES.TV.Animation, with_original_language: 'ja', 'first_air_date.gte': '1980-01-01', 'first_air_date.lte': '1999-12-31', sort_by: 'vote_average.desc', 'vote_count.gte': 50 }] },
        { id: 'preset_anime_00s', isAnime: true, name: 'Anime anni 2000', emoji: '💿', category: "🏮 Solo Anime", type: 'series', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_genres: TMDB_GENRES.TV.Animation, with_original_language: 'ja', 'first_air_date.gte': '2000-01-01', 'first_air_date.lte': '2009-12-31', sort_by: 'vote_average.desc', 'vote_count.gte': 50 }] },
        { id: 'preset_anime_movies_top', isAnime: true, name: 'Capolavori anime', emoji: '🏆', category: "🏮 Solo Anime", type: 'movie', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_genres: TMDB_GENRES.MOVIE.Animation, with_original_language: 'ja', sort_by: 'vote_average.desc', 'vote_count.gte': 200 }] },
        { id: 'preset_anime_movies_romance', isAnime: true, name: 'Film anime romantici', emoji: '🎥', category: "🏮 Solo Anime", type: 'movie', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_genres: `${TMDB_GENRES.MOVIE.Animation},${TMDB_GENRES.MOVIE.Romance}`, without_genres: `${TMDB_GENRES.MOVIE.Action},${TMDB_GENRES.MOVIE.War}`, with_original_language: 'ja', sort_by: 'popularity.desc', 'vote_count.gte': 50 }] },

        // =============================================
        // --- 📺 SERIE TV & DOCU (Networks) ---
        // =============================================
        { id: 'preset_netflix', name: 'Originali Netflix', emoji: 'N', category: "📺 Network & Piattaforme", type: 'series', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_networks: TMDB_NETWORKS.Netflix, sort_by: 'popularity.desc', 'vote_count.gte': 20, without_keywords: '210024' }] },
        { id: 'preset_amazon', name: 'Prime Video (Serie)', emoji: 'A', category: "📺 Network & Piattaforme", type: 'series', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_networks: TMDB_NETWORKS.Amazon, sort_by: 'popularity.desc', 'vote_count.gte': 5, without_keywords: '210024' }] },
        { id: 'preset_disney_plus', name: 'Disney+ (Serie)', emoji: '🏰', category: "📺 Network & Piattaforme", type: 'series', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_networks: TMDB_NETWORKS.DisneyPlus, sort_by: 'popularity.desc', 'vote_count.gte': 5, without_keywords: '210024' }] },
        { id: 'preset_apple_tv', name: 'Apple TV+', emoji: '🍎', category: "📺 Network & Piattaforme", type: 'series', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_networks: TMDB_NETWORKS.AppleTV, sort_by: 'vote_average.desc', 'vote_count.gte': 100, without_keywords: '210024' }] },
        // =============================================
        // --- ➕ NUOVI CATALOGHI ---
        // =============================================
        { id: 'preset_a24_horror', name: 'A24: horror & thriller', emoji: '💎', category: "👻 Brivido & Paura", type: 'movie', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_companies: TMDB_COMPANIES.A24, with_genres: `${TMDB_GENRES.MOVIE.Horror}|${TMDB_GENRES.MOVIE.Thriller}`, sort_by: 'popularity.desc', 'vote_count.gte': 10 }] },
        { id: 'preset_vampires_werewolves', name: 'Vampiri & lupi mannari', emoji: '🧛', category: "👻 Brivido & Paura", type: 'movie', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_keywords: '3133|228001', sort_by: 'popularity.desc', 'vote_count.gte': 50 }] },
        { id: 'preset_cyberpunk_series', name: 'Cyberpunk & distopia (Serie)', emoji: '🤖', category: "🐉 Fantascienza & Fantasy", type: 'series', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_genres: TMDB_GENRES.TV.SciFiFantasy, with_keywords: '12190|4563|4565|180440|244840|318169|162127', without_keywords: '161176|3801|9882|207826|293198|210024|12377|2106|156836|12026|3133|50009|14626|315058', without_genres: `${TMDB_GENRES.TV.Kids},10751,16`, 'vote_average.gte': 5.5, sort_by: 'popularity.desc', 'vote_count.gte': 20 }] },
        { id: 'preset_top_current_year', name: 'Il meglio dell\'anno', category: "🔥 Top & Trend", type: 'movie', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', primary_release_year: today.getFullYear(), sort_by: 'vote_average.desc', 'vote_count.gte': 100 }] },
        // =============================================
        // --- ➕ NUOVI CATALOGHI (Mainstream & Thematic) ---
        // =============================================
        { id: 'preset_romcom', name: 'Commedie romantiche', emoji: '🎬', category: "🍿 Serata Leggera & Risate", type: 'movie', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_genres: '35,10749', sort_by: 'popularity.desc', 'vote_count.gte': 100 }] },
        { id: 'preset_action_blockbusters', name: 'Blockbuster d\'azione', emoji: '🍿', category: "💥 Adrenalina & Avventura", type: 'movie', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_genres: TMDB_GENRES.MOVIE.Action, with_keywords: '830|10051|4565|1701', without_genres: 16, sort_by: 'revenue.desc', 'vote_count.gte': 100 }] },
        { id: 'preset_psych_thriller', name: 'Thriller psicologici', emoji: '😱', category: "🕵️ Crimine, Mistero & Thriller", type: 'movie', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_genres: 53, with_keywords: '12565|157053|10854', without_keywords: '210024|10292', sort_by: 'popularity.desc', 'vote_count.gte': 100 }] },
        { id: 'preset_reality_shows', name: 'Reality show & competizioni', emoji: '🎬', category: "🌍 Documentari & Storie Vere", type: 'series', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_genres: TMDB_GENRES.TV.Reality, without_genres: `${TMDB_GENRES.TV.Talk}|${TMDB_GENRES.TV.News}`, without_keywords: '210024|3741|309570|310912|204045|198299|193164|242216', sort_by: 'popularity.desc', 'vote_count.gte': 50 }] },
        { id: 'preset_fantasy_magic', name: 'Grandi saghe fantasy & magia', emoji: '🧙', category: "🐉 Fantascienza & Fantasy", type: 'movie', presentation_strategy: 'popularity', descrizione: 'Film fantasia/avventura con magia (senza animazione né supereroi), voto ≥ 6.5 e pubblico ampio.', queries: [{ strategy: 'discovery', with_genres: '14,12', with_keywords: '6092|3205|2343|156174|179411', without_keywords: '210024', without_companies: '420|429|9993|128064|184898', without_genres: '16|99', 'vote_average.gte': 6.5, 'vote_count.gte': 500, sort_by: 'vote_average.desc' }] },
        
        { id: 'preset_italian_comedy', name: 'Commedie italiane', emoji: '🇮🇹', category: "🍿 Serata Leggera & Risate", type: 'movie', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_original_language: 'it', with_genres: 35, 'vote_average.gte': 6.0, 'vote_count.gte': 40, sort_by: 'popularity.desc', without_original_language: 'ko|zh|th|hi|te|ta' }] },
        { id: 'preset_turkish_dizi', name: 'Serie turche', emoji: '🎬', category: "🌏 K-Drama, Dizi & Asia", type: 'series', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_original_language: 'tr', with_genres: '18|10766', sort_by: 'popularity.desc', 'vote_count.gte': 5, without_keywords: '210024' }] },
        { id: 'preset_teen_drama_comedy', name: 'Commedie teen & high school', emoji: '😂', category: "🍿 Serata Leggera & Risate", type: 'series', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_genres: TMDB_GENRES.TV.Comedy, with_keywords: '193400|155722|6270|296608|11870|33910', sort_by: 'popularity.desc', 'vote_count.gte': 20, without_keywords: '210024' }] },
        // TMDB non ha un genere TV Horror/Thriller separato: 9648 è il bucket
        // Mystery & Thriller. Le keyword sono tutte specifiche di zombie/infezione;
        // gli esclusi scartano segnali concorrenti (urban fantasy, cyborg, time
        // travel, vulcanico) che avevano fatto entrare i falsi positivi segnalati.
        { id: 'preset_zombies', name: 'Zombie & infezioni (Serie)', emoji: '🧟', category: "👻 Brivido & Paura", type: 'series', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_keywords: '12377|9744|186565|50009', with_genres: `${TMDB_GENRES.TV.SciFiFantasy}|${TMDB_GENRES.TV.Mystery}`, without_keywords: '210024|298549|679|4379|3347', sort_by: 'popularity.desc', 'vote_count.gte': 10 }] },
        { id: 'preset_zombies_movies', name: 'Zombie & infezioni (Film)', emoji: '🧟', category: "👻 Brivido & Paura", type: 'movie', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_keywords: '12377|4884|9744|186565|360949', with_genres: '27|878', without_keywords: '210024', sort_by: 'popularity.desc', 'vote_count.gte': 50 }] },
        // Sorelle del grafo (sorelle-affini.json), scelte a mano: treasure, treasure hunter, excavation, archeology.
        { id: 'preset_treasure_hunters', name: 'Cacciatori di tesori & avventurieri', emoji: '🎬', category: "💥 Adrenalina & Avventura", type: 'movie', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_genres: TMDB_GENRES.MOVIE.Adventure, with_keywords: '6956|41586|11088|169953|10622|221660|9854|175428|1454|215470|9032|184134', without_genres: '16|99|878', without_keywords: '210024|9715|180547', 'vote_average.gte': 5.8, sort_by: 'popularity.desc', 'vote_count.gte': 20 }] },

        { id: 'preset_adult_animation', name: 'Animazione per adulti', emoji: '🎬', category: "🔥 Altri Cataloghi", type: 'series', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_genres: '16,35', with_keywords: '161919', sort_by: 'popularity.desc', 'vote_count.gte': 50, without_keywords: '210024' }] },
        { id: 'preset_giant_monsters', name: 'Mostri & creature', emoji: '🦖', category: "👻 Brivido & Paura", type: 'movie', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_keywords: '11100', without_genres: 16, without_keywords: '210024', sort_by: 'popularity.desc', 'vote_count.gte': 50 }] },
        { id: 'preset_slapstick_comedy', name: 'Commedie demenziali', emoji: '😂', category: "🍿 Serata Leggera & Risate", type: 'movie', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_genres: 35, with_keywords: '364753|9253|11931|9755', sort_by: 'popularity.desc', 'vote_count.gte': 100 }] },
        { id: 'preset_extreme_survival', name: 'Sopravvivenza estrema', emoji: '🏕️', category: "💥 Adrenalina & Avventura", type: 'movie', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_keywords: '10349', without_genres: 16, without_keywords: '210024', sort_by: 'vote_average.desc', 'vote_count.gte': 200 }] },
        { id: 'preset_sports_underdog', name: 'Drammi sportivi', emoji: '⚽', category: "💥 Adrenalina & Avventura", type: 'movie', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_keywords: '6075', with_genres: TMDB_GENRES.MOVIE.Drama, sort_by: 'vote_average.desc', 'vote_count.gte': 20 }] },

        // =============================================
        // --- 📺 NETWORKS & PIATTAFORME ---
        // =============================================
        { id: 'preset_netflix_movies', name: 'Film su Netflix', emoji: 'N', category: "📺 Network & Piattaforme", type: 'movie', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_watch_providers: 8, watch_region: 'IT', without_keywords: '210024', sort_by: 'popularity.desc', 'vote_count.gte': 50 }] },
        { id: 'preset_amazon_movies', name: 'Prime Video (Film)', emoji: 'A', category: "📺 Network & Piattaforme", type: 'movie', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_watch_providers: 119, watch_region: 'IT', sort_by: 'popularity.desc', 'vote_count.gte': 50 }] },
        { id: 'preset_disney_movies', name: 'Disney+ (Film)', emoji: '🏰', category: "📺 Network & Piattaforme", type: 'movie', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_watch_providers: 337, watch_region: 'IT', sort_by: 'popularity.desc', 'vote_count.gte': 50 }] },
        { id: 'preset_hbo_max_movies', name: 'HBO & Max (Film)', emoji: '📺', category: "📺 Network & Piattaforme", type: 'movie', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_companies: TMDB_COMPANIES.HBOFamily, sort_by: 'popularity.desc', 'vote_count.gte': 50 }] },
        
        { id: 'preset_hbo_max_series', name: 'HBO & Max (Serie)', emoji: '📺', category: "📺 Network & Piattaforme", type: 'series', presentation_strategy: 'popularity', descrizione: 'Serie HBO/Max di finzione (esclusi kids, animazione, talk, reality, news), voto ≥ 6.8.', queries: [{ strategy: 'discovery', with_networks: TMDB_NETWORKS.HBOMax, sort_by: 'popularity.desc', without_genres: '10762|16|10767|10764|10763', 'vote_average.gte': 6.8, 'vote_count.gte': 80, without_keywords: '210024' }] },
        { id: 'preset_hulu_series', name: 'Serie su Hulu', emoji: '🟩', category: "📺 Network & Piattaforme", type: 'series', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_networks: 453, sort_by: 'popularity.desc', 'vote_count.gte': 20, without_keywords: '210024' }] },
        { id: 'preset_paramount_series', name: 'Serie su Paramount+', emoji: '🏔️', category: "📺 Network & Piattaforme", type: 'series', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_networks: 4330, sort_by: 'popularity.desc', 'vote_count.gte': 20, without_keywords: '210024' }] },
        // =============================================
        // --- ➕ NUOVI CATALOGHI (Bambini & Famiglia) ---
        // =============================================
        { id: 'preset_family_movies_live', name: 'Film per famiglie', emoji: '👨‍👩‍👧‍👦', category: '👨‍👩‍👧‍👦 Bambini & Famiglia', type: 'movie', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_genres: 10751, without_genres: 16, without_keywords: '210024', sort_by: 'popularity.desc', 'vote_count.gte': 50 }] },
        { id: 'preset_kids_series', name: 'Cartoni & serie per bambini', emoji: '🧸', category: '👨‍👩‍👧‍👦 Bambini & Famiglia', type: 'series', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_genres: 10762, without_keywords: '210024', sort_by: 'popularity.desc', 'vote_count.gte': 10 }] },
        { id: 'preset_teen_preteen_tv', name: 'Teen & pre-teen', emoji: '🎒', category: '👨‍👩‍👧‍👦 Bambini & Famiglia', type: 'series', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_genres: 10762, without_genres: 16, without_keywords: '210024|18257|6300|11691|197692|287233|254384|251337|194854|234074|303628|297537|303942|259709', sort_by: 'popularity.desc', 'vote_count.gte': 50 }] },
        { id: 'preset_fairy_tales', name: 'Fiabe, castelli & principesse', emoji: '🧚', category: '👨‍👩‍👧‍👦 Bambini & Famiglia', type: 'movie', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_genres: 10751, with_keywords: '3205|179411', without_keywords: '210024', sort_by: 'popularity.desc', 'vote_count.gte': 50 }] },
        { id: 'preset_animal_protagonists', name: 'Animali protagonisti', emoji: '🐾', category: '👨‍👩‍👧‍👦 Bambini & Famiglia', type: 'movie', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_genres: 10751, without_genres: TMDB_GENRES.MOVIE.Horror, with_keywords: '269765|18165|34134|2857', without_keywords: '210024', sort_by: 'popularity.desc', 'vote_count.gte': 20 }] },
        { id: 'preset_piccolissimi', name: 'Piccolissimi (0-3)', emoji: '🧸', category: '👨‍👩‍👧‍👦 Bambini & Famiglia', type: 'series', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_genres: 10762, with_keywords: '197692|287233|18257|254384|6300|11691|251337|297537|303942|259709|303628', without_keywords: '210024', sort_by: 'popularity.desc', 'vote_count.gte': 10 }] },
        { id: 'preset_anime_kids_series', isAnime: true, name: 'Anime per bambini (Serie)', emoji: '🧸', category: '👨‍👩‍👧‍👦 Bambini & Famiglia', type: 'series', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_genres: `${TMDB_GENRES.TV.Animation},${TMDB_GENRES.TV.Kids}`, with_original_language: 'ja', sort_by: 'popularity.desc', 'vote_count.gte': 10 }] },
        { id: 'preset_anime_kids_movies', isAnime: true, name: 'Anime per bambini (Film)', emoji: '🧸', category: '👨‍👩‍👧‍👦 Bambini & Famiglia', type: 'movie', presentation_strategy: 'popularity', queries: [{ strategy: 'discovery', with_genres: `${TMDB_GENRES.MOVIE.Animation},${TMDB_GENRES.MOVIE.Family}`, without_genres: `${TMDB_GENRES.MOVIE.Horror}|${TMDB_GENRES.MOVIE.Thriller}|${TMDB_GENRES.MOVIE.Crime}|${TMDB_GENRES.MOVIE.War}`, with_original_language: 'ja', sort_by: 'popularity.desc', 'vote_count.gte': 10 }] },

        // =============================================
        // --- Cataloghi tematici: un file per tema (src/catalog/presets/) ---
        // Stessa forma di un elemento qui sopra: le voci arrivano prima della
        // traduzione in SQL, quindi `defineCatalog` e i controlli valgono anche per loro.
        // =============================================
        ...require('./presets/mondo'),
        ...require('./presets/stagioni'),
        ...require('./presets/classici'),
        ...require('./presets/identita'),
        ...require('./presets/genere'),
    ];

    return rawPresets.map(p => {
        let presetData = p;
        if (p._provider === 'airing_state' || p.queries?.[0]?.provider === 'airing_state' || p.id === 'preset_anime_simulcast') {
            presetData = {
                ...p,
                _provider: 'airing_state',
                sortable: false
            };
        } else if (!p.where) {
            const q0 = p.queries?.[0];
            const duck = buildPresetFromFilters(q0, p.type);
            let where = duck.where;
            if (q0?.with_crew && String(q0.with_crew).includes('|')) {
                // F.crew in DuckDbProvider non splitta su '|': espandiamo i singoli ID con F.crew uniti da OR
                const crewIds = String(q0.with_crew).split('|').map(Number).filter(n => Number.isFinite(n) && n > 0);
                const invalidClause = F.crew(q0.with_crew);
                const validClause = `(${crewIds.map(id => F.crew(id)).join(' OR ')})`;
                where = where.map(w => w === invalidClause ? validClause : w);
            }
            presetData = {
                ...p,
                where,
                orderBy: p.orderBy || duck.orderBy,
                sortable: p.sortable !== undefined ? p.sortable : true
            };
        }
        return defineCatalog(presetData);
    });
};

module.exports = { getPresets, TMDB_PEOPLE };
