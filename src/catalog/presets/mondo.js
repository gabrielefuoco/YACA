// src/catalog/presets/mondo.js
//
// Cataloghi tematici del gruppo «mondo»: qui si aggiungono le voci, in coda al file.
// Formato: identico a un elemento di rawPresets in src/catalog/presets.js
// (query in stile TMDB, tradotta da buildPresetFromFilters in SQL).
//
// Nota comune a tutte le voci: `production_countries` contiene le coproduzioni,
// quindi ogni catalogo nazionale esclude gli USA (`without_origin_country`) e,
// dove serve, filtra anche la lingua originale. Misure e campioni sono in
// `.scratch/netflix-microgeneri/reports/mondo.md`.

module.exports = [
    // --- Europa ---
    {
        id: 'preset_cinema_british',
        name: 'Cinema britannico',
        emoji: '🎩',
        category: '🌍 Cinema dal Mondo',
        type: 'movie',
        presentation_strategy: 'popularity',
        queries: [{
            strategy: 'discovery',
            with_origin_country: 'GB',
            with_original_language: 'en',
            without_origin_country: 'US',
            sort_by: 'popularity.desc',
            'vote_count.gte': 100
        }]
    },
    {
        id: 'preset_cinema_spagnolo',
        name: 'Cinema spagnolo',
        emoji: '🐂',
        category: '🌍 Cinema dal Mondo',
        type: 'movie',
        presentation_strategy: 'popularity',
        queries: [{
            strategy: 'discovery',
            with_origin_country: 'ES',
            with_original_language: 'es',
            without_origin_country: 'US',
            sort_by: 'popularity.desc',
            'vote_count.gte': 100
        }]
    },
    {
        id: 'preset_cinema_nordico',
        name: 'Cinema nordico',
        emoji: '🌲',
        category: '🌍 Cinema dal Mondo',
        type: 'movie',
        presentation_strategy: 'popularity',
        queries: [{
            strategy: 'discovery',
            with_origin_country: 'SE|NO|DK|FI|IS',
            without_origin_country: 'US',
            sort_by: 'popularity.desc',
            'vote_count.gte': 50
        }]
    },
    {
        id: 'preset_cinema_est_europeo',
        name: 'Cinema est-europeo',
        emoji: '🍂',
        category: '🌍 Cinema dal Mondo',
        type: 'movie',
        presentation_strategy: 'popularity',
        queries: [{
            strategy: 'discovery',
            with_origin_country: 'PL|CZ|HU|RO',
            with_original_language: 'pl|cs|hu|ro',
            without_origin_country: 'US',
            sort_by: 'popularity.desc',
            'vote_count.gte': 50
        }]
    },
    {
        id: 'preset_cinema_russo',
        name: 'Cinema russo e sovietico',
        emoji: '🪆',
        category: '🌍 Cinema dal Mondo',
        type: 'movie',
        presentation_strategy: 'popularity',
        queries: [{
            strategy: 'discovery',
            with_origin_country: 'RU|SU',
            with_original_language: 'ru',
            without_origin_country: 'US',
            sort_by: 'popularity.desc',
            'vote_count.gte': 50
        }]
    },

    // --- Asia ---
    {
        id: 'preset_cinema_giapponese',
        name: 'Cinema giapponese',
        emoji: '🎋',
        category: '🌍 Cinema dal Mondo',
        type: 'movie',
        presentation_strategy: 'popularity',
        queries: [{
            strategy: 'discovery',
            with_original_language: 'ja',
            without_genres: '16',
            without_keywords: '210024',
            sort_by: 'popularity.desc',
            'vote_count.gte': 100
        }]
    },
    {
        id: 'preset_cinema_cinese',
        name: 'Cinema cinese',
        emoji: '🀄',
        category: '🌍 Cinema dal Mondo',
        type: 'movie',
        presentation_strategy: 'popularity',
        queries: [{
            strategy: 'discovery',
            with_origin_country: 'CN',
            without_origin_country: 'US|HK',
            without_original_language: 'en',
            without_genres: '16',
            without_keywords: '210024',
            sort_by: 'popularity.desc',
            'vote_count.gte': 50
        }]
    },
    {
        id: 'preset_cinema_hong_kong',
        name: 'Cinema di Hong Kong',
        emoji: '🥋',
        category: '🌍 Cinema dal Mondo',
        type: 'movie',
        presentation_strategy: 'popularity',
        queries: [{
            strategy: 'discovery',
            with_origin_country: 'HK',
            without_origin_country: 'US',
            without_original_language: 'en',
            without_genres: '16',
            without_keywords: '210024',
            sort_by: 'popularity.desc',
            'vote_count.gte': 50
        }]
    },
    {
        id: 'preset_cinema_indiano_regionale',
        name: 'Cinema indiano regionale',
        emoji: '🥁',
        category: '🌍 Cinema dal Mondo',
        type: 'movie',
        presentation_strategy: 'popularity',
        queries: [{
            strategy: 'discovery',
            with_origin_country: 'IN',
            with_original_language: 'ta|te|ml|bn|kn|mr|pa|gu',
            sort_by: 'popularity.desc',
            'vote_count.gte': 50
        }]
    },
    {
        id: 'preset_cinema_mediorientale',
        name: 'Cinema mediorientale',
        emoji: '🕌',
        category: '🌍 Cinema dal Mondo',
        type: 'movie',
        presentation_strategy: 'popularity',
        queries: [{
            strategy: 'discovery',
            with_origin_country: 'EG|SA|AE|LB|IL|IR|TR',
            with_original_language: 'ar|he|fa|tr',
            without_origin_country: 'US',
            sort_by: 'popularity.desc',
            'vote_count.gte': 50
        }]
    },

    // --- Resto del mondo ---
    {
        id: 'preset_cinema_latinoamericano',
        name: 'Cinema latinoamericano',
        emoji: '💃',
        category: '🌍 Cinema dal Mondo',
        type: 'movie',
        presentation_strategy: 'popularity',
        queries: [{
            strategy: 'discovery',
            with_origin_country: 'MX|AR|BR|CO|CL',
            with_original_language: 'es|pt',
            without_origin_country: 'US',
            sort_by: 'popularity.desc',
            'vote_count.gte': 50
        }]
    },
    {
        id: 'preset_cinema_canadese',
        name: 'Cinema canadese',
        emoji: '🍁',
        category: '🌍 Cinema dal Mondo',
        type: 'movie',
        presentation_strategy: 'popularity',
        queries: [{
            strategy: 'discovery',
            with_origin_country: 'CA',
            without_origin_country: 'US',
            sort_by: 'popularity.desc',
            'vote_count.gte': 100
        }]
    },
    {
        id: 'preset_cinema_australiano',
        name: 'Cinema australiano',
        emoji: '🦘',
        category: '🌍 Cinema dal Mondo',
        type: 'movie',
        presentation_strategy: 'popularity',
        queries: [{
            strategy: 'discovery',
            with_origin_country: 'AU',
            without_origin_country: 'US',
            sort_by: 'popularity.desc',
            'vote_count.gte': 100
        }]
    }
];
