// src/catalog/presets/identita.js
//
// Cataloghi tematici del gruppo «identita»: qui si aggiungono le voci, in coda al file.
// Formato: identico a un elemento di rawPresets in src/catalog/presets.js
// (query in stile TMDB, tradotta da buildPresetFromFilters in SQL).

module.exports = [
    // =============================================
    // --- 🏳️🌈 LGBTQ+ ---
    // =============================================
    {
        id: 'preset_lgbtq_movies',
        name: 'Storie LGBTQ+ (Film)',
        emoji: '🌈',
        category: '🏳️🌈 LGBTQ+',
        type: 'movie',
        presentation_strategy: 'popularity',
        queries: [{
            strategy: 'discovery',
            with_keywords: '158718,258533|240305|265777|9833|264386|1862|163037|250606|290527|10180|239239|824',
            without_genres: '27|28|16',
            without_keywords: '210024',
            sort_by: 'popularity.desc',
            'vote_count.gte': 50
        }]
    },
    {
        id: 'preset_lgbtq_series',
        name: 'Storie LGBTQ+ (Serie)',
        emoji: '🌈',
        category: '🏳️🌈 LGBTQ+',
        type: 'series',
        presentation_strategy: 'popularity',
        queries: [{
            strategy: 'discovery',
            with_keywords: '158718,258533|240305|265777|9833|264386|1862|163037|250606|290527|289844|280003|10180|824',
            without_genres: '16|10762|10764|10765|9648',
            without_keywords: '210024',
            sort_by: 'popularity.desc',
            'vote_count.gte': 20
        }]
    },
    {
        id: 'preset_lgbtq_drama',
        name: 'Drammi LGBTQ+',
        emoji: '🎭',
        category: '🏳️🌈 LGBTQ+',
        type: 'movie',
        presentation_strategy: 'popularity',
        queries: [{
            strategy: 'discovery',
            with_genres: 18,
            with_keywords: '158718,258533|240305|265777|9833|264386|1862|163037|250606|290527|10180|239239',
            without_genres: '27|28|16',
            without_keywords: '210024',
            sort_by: 'popularity.desc',
            'vote_count.gte': 50
        }]
    },
    {
        id: 'preset_lgbtq_comedy',
        name: 'Commedie LGBTQ+',
        emoji: '😄',
        category: '🏳️🌈 LGBTQ+',
        type: 'movie',
        presentation_strategy: 'popularity',
        queries: [{
            strategy: 'discovery',
            with_genres: 35,
            with_keywords: '158718,1862|240305|265777|9833|163037|264386|250606|290527|824|15130|289844|280003|324058|41515|4569',
            without_genres: '27|28|16|53',
            without_keywords: '210024',
            sort_by: 'popularity.desc',
            'vote_count.gte': 30
        }]
    },
    {
        id: 'preset_lgbtq_romance',
        name: 'Romantici LGBTQ+',
        emoji: '💘',
        category: '🏳️🌈 LGBTQ+',
        type: 'movie',
        presentation_strategy: 'popularity',
        queries: [{
            strategy: 'discovery',
            with_genres: 10749,
            with_keywords: '158718,258533|240305|265777|9833|264386|1862|163037|250606|290527|10180|239239',
            without_genres: '27|28|16',
            without_keywords: '210024',
            sort_by: 'popularity.desc',
            'vote_count.gte': 50
        }]
    },

    // =============================================
    // --- 💕 Romantico ---
    // =============================================
    {
        id: 'preset_romantic_drama_series',
        name: 'Drammi romantici',
        emoji: '💔',
        category: '💕 Romantico',
        type: 'series',
        presentation_strategy: 'popularity',
        queries: [{
            strategy: 'discovery',
            with_genres: 18,
            // Sorelle del grafo (sorelle-affini.json), scelte a mano: angst, psychological romance, gay romance, boys' love (bl).
            with_keywords: '9840|190142|362233|240305|289844',
            without_genres: '16|10762|10764|10766|80|10759|9648|35|10765',
            without_keywords: '210024',
            sort_by: 'popularity.desc',
            'vote_count.gte': 20
        }]
    },
    {
        id: 'preset_romantic_spicy',
        name: 'Romantici piccanti',
        emoji: '🔥',
        category: '💕 Romantico',
        type: 'movie',
        presentation_strategy: 'popularity',
        queries: [{
            strategy: 'discovery',
            with_genres: 10749,
            with_keywords: '190370|1664|256466|158713|207767|9835|459|238059',
            without_genres: '16|99',
            without_keywords: '210024',
            sort_by: 'popularity.desc',
            'vote_count.gte': 30
        }]
    },
    {
        id: 'preset_romantic_foreign',
        name: 'Romantici stranieri',
        emoji: '🌍',
        category: '💕 Romantico',
        type: 'movie',
        presentation_strategy: 'popularity',
        queries: [{
            strategy: 'discovery',
            with_genres: 10749,
            without_original_language: 'en',
            without_genres: 16,
            without_keywords: '210024',
            sort_by: 'popularity.desc',
            'vote_count.gte': 100
        }]
    },
    {
        id: 'preset_romantic_forbidden',
        name: 'Amori proibiti e triangoli',
        emoji: '🥀',
        category: '💕 Romantico',
        type: 'movie',
        presentation_strategy: 'popularity',
        queries: [{
            strategy: 'discovery',
            with_genres: 10749,
            with_keywords: '3691|128|10048',
            without_genres: '16|10751',
            without_keywords: '210024',
            sort_by: 'popularity.desc',
            'vote_count.gte': 50
        }]
    },

    // =============================================
    // --- 🙏 Fede & Spiritualità ---
    // =============================================
    {
        id: 'preset_faith_spirituality',
        name: 'Fede e spiritualità',
        emoji: '🙏',
        category: '🙏 Fede & Spiritualità',
        type: 'movie',
        presentation_strategy: 'popularity',
        queries: [{
            strategy: 'discovery',
            with_keywords: '253695|273060|6150|230097|6157|440|41592|10706|3036|15302|188',
            without_genres: '27|53|28|80|878|14|16|35',
            without_keywords: '210024',
            sort_by: 'popularity.desc',
            'vote_count.gte': 50
        }]
    }
];
