// src/catalog/presets/stagioni.js
//
// Cataloghi tematici del gruppo «stagioni»: qui si aggiungono le voci, in coda al file.
// Formato: identico a un elemento di rawPresets in src/catalog/presets.js
// (query in stile TMDB, tradotta da buildPresetFromFilters in SQL).

module.exports = [
    {
        id: 'preset_christmas_movies',
        name: 'Film di Natale',
        emoji: '🎄',
        category: '🎄 Natale & Halloween',
        type: 'movie',
        presentation_strategy: 'popularity',
        queries: [{
            strategy: 'discovery',
            with_keywords: '207317',
            without_genres: 99,
            without_keywords: '210024',
            sort_by: 'popularity.desc',
            'vote_count.gte': 100
        }]
    },
    {
        id: 'preset_christmas_comedies',
        name: 'Commedie di Natale',
        emoji: '🎅',
        category: '🎄 Natale & Halloween',
        type: 'movie',
        presentation_strategy: 'popularity',
        queries: [{
            strategy: 'discovery',
            with_genres: 35,
            with_keywords: '207317',
            without_keywords: '210024',
            sort_by: 'popularity.desc',
            'vote_count.gte': 50
        }]
    },
    {
        id: 'preset_christmas_romance',
        name: 'Romantici di Natale',
        emoji: '💝',
        category: '🎄 Natale & Halloween',
        type: 'movie',
        presentation_strategy: 'popularity',
        queries: [{
            strategy: 'discovery',
            with_genres: 10749,
            without_genres: '16|27',
            with_keywords: '207317|272698',
            without_keywords: '210024',
            sort_by: 'popularity.desc',
            'vote_count.gte': 50
        }]
    },
    {
        id: 'preset_christmas_family',
        name: 'Natale in famiglia',
        emoji: '🧸',
        category: '🎄 Natale & Halloween',
        type: 'movie',
        presentation_strategy: 'popularity',
        queries: [{
            strategy: 'discovery',
            with_genres: '10751|16',
            without_genres: '18|27|10749|53|80',
            with_keywords: '207317',
            without_keywords: '210024',
            sort_by: 'popularity.desc',
            'vote_count.gte': 50,
            'vote_average.gte': 5.5
        }]
    },
    {
        id: 'preset_christmas_horror',
        name: 'Horror di Natale',
        emoji: '🩸',
        category: '🎄 Natale & Halloween',
        type: 'movie',
        presentation_strategy: 'popularity',
        queries: [{
            strategy: 'discovery',
            with_genres: 27,
            with_keywords: '207317|186466|175388',
            without_keywords: '210024',
            sort_by: 'popularity.desc',
            'vote_count.gte': 50
        }]
    },
    {
        id: 'preset_halloween_horror',
        name: 'Halloween horror',
        emoji: '👻',
        category: '🎄 Natale & Halloween',
        type: 'movie',
        presentation_strategy: 'popularity',
        queries: [{
            strategy: 'discovery',
            with_genres: 27,
            without_genres: '10751|16',
            with_keywords: '3335',
            without_keywords: '210024',
            sort_by: 'popularity.desc',
            'vote_count.gte': 50
        }]
    },
    {
        id: 'preset_halloween_comedies',
        name: 'Commedie di Halloween',
        emoji: '🧙',
        category: '🎄 Natale & Halloween',
        type: 'movie',
        presentation_strategy: 'popularity',
        queries: [{
            strategy: 'discovery',
            with_genres: 35,
            with_keywords: '3335',
            without_keywords: '210024',
            sort_by: 'popularity.desc',
            'vote_count.gte': 50
        }]
    },
    {
        id: 'preset_halloween_family',
        name: 'Halloween per famiglie',
        emoji: '🦇',
        category: '🎄 Natale & Halloween',
        type: 'movie',
        presentation_strategy: 'popularity',
        queries: [{
            strategy: 'discovery',
            with_genres: 10751,
            with_keywords: '3335',
            without_keywords: '210024',
            sort_by: 'popularity.desc',
            'vote_count.gte': 50
        }]
    }
];
