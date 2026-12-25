// src/catalog/presets/classici.js
//
// Cataloghi tematici del gruppo «classici»: qui si aggiungono le voci, in coda al file.
// Formato: identico a un elemento di rawPresets in src/catalog/presets.js
// (query in stile TMDB, tradotta da buildPresetFromFilters in SQL).

module.exports = [
    // =============================================
    // --- 🕰️ CLASSICI ETERNI ---
    // =============================================
    {
        id: 'preset_classici_noir',
        name: 'Film noir',
        emoji: '🕶️',
        category: '🕰️ Classici Eterni',
        type: 'movie',
        presentation_strategy: 'popularity',
        queries: [{
            strategy: 'discovery',
            with_keywords: '9807',
            without_genres: '99|16',
            without_keywords: '210024',
            'primary_release_date.lte': '1989-12-31',
            'vote_average.gte': 6.0,
            'vote_count.gte': 50,
            sort_by: 'vote_average.desc'
        }]
    },
    {
        id: 'preset_classici_muti',
        name: 'Film muti',
        emoji: '🎞️',
        category: '🕰️ Classici Eterni',
        type: 'movie',
        presentation_strategy: 'popularity',
        queries: [{
            strategy: 'discovery',
            with_keywords: '154802',
            without_genres: '99|16',
            without_keywords: '210024',
            'primary_release_date.lte': '1939-12-31',
            'vote_count.gte': 30,
            sort_by: 'vote_average.desc'
        }]
    },
    {
        id: 'preset_classici_commedie',
        name: 'Commedie classiche',
        emoji: '🎩',
        category: '🕰️ Classici Eterni',
        type: 'movie',
        presentation_strategy: 'popularity',
        queries: [{
            strategy: 'discovery',
            with_genres: 35,
            without_genres: '16|99',
            without_keywords: '210024',
            'primary_release_date.lte': '1989-12-31',
            'vote_average.gte': 6.8,
            'vote_count.gte': 200,
            sort_by: 'vote_average.desc'
        }]
    },
    {
        id: 'preset_classici_thriller',
        name: 'Thriller classici',
        emoji: '🔪',
        category: '🕰️ Classici Eterni',
        type: 'movie',
        presentation_strategy: 'popularity',
        queries: [{
            strategy: 'discovery',
            with_genres: 53,
            without_genres: '16|99',
            without_keywords: '210024',
            'primary_release_date.lte': '1989-12-31',
            'vote_average.gte': 6.8,
            'vote_count.gte': 150,
            sort_by: 'vote_average.desc'
        }]
    },
    {
        id: 'preset_classici_scifi_fantasy',
        name: 'Fantascienza e fantasy classici',
        emoji: '🚀',
        category: '🕰️ Classici Eterni',
        type: 'movie',
        presentation_strategy: 'popularity',
        descrizione: 'Classici (fino al 1989) di fantascienza o fantasy: voto ≥ 7.2 e almeno 800 voti, senza animazione, documentari e commedie.',
        queries: [{
            strategy: 'discovery',
            with_genres: '878|14',
            without_genres: '16|99|10749',
            without_keywords: '210024',
            'primary_release_date.lte': '1989-12-31',
            'vote_average.gte': 7.2,
            'vote_count.gte': 800,
            sort_by: 'vote_average.desc'
        }]
    },
    {
        id: 'preset_classici_guerra',
        name: 'Film di guerra classici',
        emoji: '🎖️',
        category: '🕰️ Classici Eterni',
        type: 'movie',
        presentation_strategy: 'popularity',
        queries: [{
            strategy: 'discovery',
            with_genres: 10752,
            without_genres: '16|99',
            without_keywords: '210024',
            'primary_release_date.lte': '1989-12-31',
            'vote_average.gte': 6.8,
            'vote_count.gte': 100,
            sort_by: 'vote_average.desc'
        }]
    },
    {
        id: 'preset_classici_western',
        name: 'Western classici',
        emoji: '🏜️',
        category: '🕰️ Classici Eterni',
        type: 'movie',
        presentation_strategy: 'popularity',
        queries: [{
            strategy: 'discovery',
            with_genres: 37,
            without_genres: '16|99',
            without_keywords: '210024',
            'primary_release_date.lte': '1989-12-31',
            'vote_average.gte': 6.5,
            'vote_count.gte': 100,
            sort_by: 'vote_average.desc'
        }]
    },
    {
        id: 'preset_epoca_film',
        name: 'Epoca e costume (Film)',
        emoji: '🏛️',
        category: '🕰️ Classici Eterni',
        type: 'movie',
        presentation_strategy: 'popularity',
        queries: [{
            strategy: 'discovery',
            with_keywords: '15060|195013|251613|248451',
            without_genres: '99|16',
            without_keywords: '210024',
            'vote_count.gte': 50,
            sort_by: 'popularity.desc'
        }]
    },
    {
        id: 'preset_epoca_serie',
        name: 'Epoca e costume (Serie)',
        emoji: '👑',
        category: '🕰️ Classici Eterni',
        type: 'series',
        presentation_strategy: 'popularity',
        queries: [{
            strategy: 'discovery',
            with_keywords: '15060|195013|251613|248451',
            without_genres: '99|16',
            without_keywords: '210024',
            'vote_count.gte': 20,
            sort_by: 'popularity.desc'
        }]
    },

    // =============================================
    // --- 📚 TRATTI DA LIBRI ---
    // =============================================
    {
        id: 'preset_libri_film',
        name: 'Tratti da libri (Film)',
        emoji: '📖',
        category: '📚 Tratti da Libri',
        type: 'movie',
        presentation_strategy: 'popularity',
        queries: [{
            strategy: 'discovery',
            // Sorelle del grafo (sorelle-affini.json), scelte a mano: based on young adult novel, based on web novel, based on children's book.
            with_keywords: '818|246466|318933|15101',
            without_genres: '99',
            without_keywords: '210024',
            'vote_count.gte': 200,
            sort_by: 'popularity.desc'
        }]
    },
    {
        id: 'preset_libri_serie',
        name: 'Tratti da libri (Serie)',
        emoji: '📚',
        category: '📚 Tratti da Libri',
        type: 'series',
        presentation_strategy: 'popularity',
        queries: [{
            strategy: 'discovery',
            with_keywords: '818',
            without_genres: '99',
            without_keywords: '210024',
            'vote_count.gte': 50,
            sort_by: 'popularity.desc'
        }]
    },
    {
        id: 'preset_libri_bambini',
        name: 'Tratti da libri per bambini',
        emoji: '🧸',
        category: '📚 Tratti da Libri',
        type: 'movie',
        presentation_strategy: 'popularity',
        queries: [{
            strategy: 'discovery',
            with_keywords: '15101',
            without_genres: '99',
            without_keywords: '210024',
            'vote_count.gte': 30,
            sort_by: 'popularity.desc'
        }]
    },
    {
        id: 'preset_libri_ya',
        name: 'Tratti da young adult',
        emoji: '🎒',
        category: '📚 Tratti da Libri',
        type: 'movie',
        presentation_strategy: 'popularity',
        queries: [{
            strategy: 'discovery',
            with_keywords: '246466',
            without_genres: '99',
            without_keywords: '210024',
            'vote_count.gte': 50,
            sort_by: 'popularity.desc'
        }]
    }
];
