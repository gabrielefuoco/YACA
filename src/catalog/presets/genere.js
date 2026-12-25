// src/catalog/presets/genere.js
//
// Cataloghi tematici del gruppo «genere»: qui si aggiungono le voci, in coda al file.
// Formato: identico a un elemento di rawPresets in src/catalog/presets.js
// (query in stile TMDB, tradotta da buildPresetFromFilters in SQL).
//
// Ogni voce è misurata sul dataset locale (vedi .scratch/netflix-microgeneri/reports/genere.md).
// Convenzioni: `with_genres` con la virgola = AND, con il pipe = OR;
// `with_keywords` con la virgola = AND, con il pipe = OR.

module.exports = [
    // =============================================
    // --- 🍿 SERATA LEGGERA & RISATE ---
    // =============================================
    {
        id: 'preset_dark_comedy',
        name: 'Commedie cupe',
        emoji: '🖤',
        category: '🍿 Serata Leggera & Risate',
        type: 'movie',
        presentation_strategy: 'popularity',
        queries: [{ strategy: 'discovery', with_keywords: '10123', sort_by: 'popularity.desc', 'vote_count.gte': 50 }]
    },
    {
        id: 'preset_satire',
        name: 'Satira',
        emoji: '🎯',
        category: '🍿 Serata Leggera & Risate',
        type: 'movie',
        presentation_strategy: 'popularity',
        // Sorelle del grafo (sorelle-affini.json), scelte a mano: satirical, media satire.
        queries: [{ strategy: 'discovery', with_keywords: '8201|11514|169086|225012|252201', sort_by: 'popularity.desc', 'vote_count.gte': 50 }]
    },
    {
        id: 'preset_parody_spoof',
        name: 'Parodia e spoof',
        emoji: '🤪',
        category: '🍿 Serata Leggera & Risate',
        type: 'movie',
        presentation_strategy: 'popularity',
        queries: [{ strategy: 'discovery', with_keywords: '11931|9755', sort_by: 'popularity.desc', 'vote_count.gte': 50 }]
    },
    {
        id: 'preset_horror_comedy',
        name: 'Commedie horror',
        emoji: '🎃',
        category: '🍿 Serata Leggera & Risate',
        type: 'movie',
        presentation_strategy: 'popularity',
        queries: [{ strategy: 'discovery', with_genres: '27,35', sort_by: 'popularity.desc', 'vote_count.gte': 100 }]
    },

    // =============================================
    // --- 🕵️ CRIMINE, MISTERO & THRILLER ---
    // =============================================
    {
        id: 'preset_gangster_movies',
        name: 'Film di gangster',
        emoji: '💼',
        category: '🕵️ Crimine, Mistero & Thriller',
        type: 'movie',
        presentation_strategy: 'popularity',
        // Sorelle del grafo (sorelle-affini.json), scelte a mano: mafia, mafia boss, mob, mobster, mob boss, crime boss, irish mob, chinese mafia.
        queries: [{ strategy: 'discovery', with_keywords: '3149|10391|6220|231149|11578|166462|9730|8442|5964', sort_by: 'popularity.desc', 'vote_count.gte': 50 }]
    },

    // =============================================
    // --- 🐉 FANTASCIENZA & FANTASY ---
    // =============================================
    {
        id: 'preset_aliens',
        name: 'Alieni',
        emoji: '🛸',
        category: '🐉 Fantascienza & Fantasy',
        type: 'movie',
        presentation_strategy: 'popularity',
        queries: [{ strategy: 'discovery', with_keywords: '9951', sort_by: 'popularity.desc', 'vote_count.gte': 50 }]
    },
    {
        id: 'preset_scifi_horror',
        name: 'Fantascienza horror',
        emoji: '🧫',
        category: '🐉 Fantascienza & Fantasy',
        type: 'movie',
        presentation_strategy: 'popularity',
        queries: [{ strategy: 'discovery', with_genres: '878,27', sort_by: 'popularity.desc', 'vote_count.gte': 50 }]
    },
    {
        id: 'preset_scifi_thriller',
        name: 'Fantascienza thriller',
        emoji: '🛰️',
        category: '🐉 Fantascienza & Fantasy',
        type: 'movie',
        presentation_strategy: 'popularity',
        descrizione: 'Thriller di fantascienza con voto ≥ 6.7 e almeno 500 voti, ordinati per qualità.',
        queries: [{ strategy: 'discovery', with_genres: '878,53', sort_by: 'vote_average.desc', 'vote_average.gte': 6.7, 'vote_count.gte': 500 }]
    },

    // =============================================
    // --- 👻 BRIVIDO & PAURA ---
    // =============================================
    {
        id: 'preset_teen_horror',
        name: 'Horror adolescenziale',
        emoji: '🏫',
        category: '👻 Brivido & Paura',
        type: 'movie',
        presentation_strategy: 'popularity',
        queries: [{ strategy: 'discovery', with_genres: '27', without_genres: '80,36,10752', with_keywords: '11870|309060|18068|296608|6270|33910|238675|184114', sort_by: 'popularity.desc', 'vote_count.gte': 50 }]
    },
    {
        id: 'preset_satanic_stories',
        name: 'Storie sataniche',
        emoji: '😈',
        category: '👻 Brivido & Paura',
        type: 'movie',
        presentation_strategy: 'popularity',
        queries: [{ strategy: 'discovery', with_genres: '27', with_keywords: '3099|163055|2626|161270|10138', sort_by: 'popularity.desc', 'vote_count.gte': 50 }]
    },
    {
        id: 'preset_cult_horror',
        name: 'Horror di culto',
        emoji: '🎞️',
        category: '👻 Brivido & Paura',
        type: 'movie',
        presentation_strategy: 'popularity',
        queries: [{ strategy: 'discovery', with_genres: '27', with_keywords: '6158|189921|2804', 'primary_release_date.lte': '2019-12-31', sort_by: 'popularity.desc', 'vote_count.gte': 50 }]
    },

    // =============================================
    // --- 💥 ADRENALINA & AVVENTURA ---
    // =============================================
    {
        id: 'preset_football_movies',
        name: 'Film sul calcio',
        emoji: '🥅',
        category: '💥 Adrenalina & Avventura',
        type: 'movie',
        presentation_strategy: 'popularity',
        queries: [{ strategy: 'discovery', without_genres: '80', with_keywords: '13042', sort_by: 'popularity.desc', 'vote_count.gte': 50 }]
    },
    {
        id: 'preset_boxing_movies',
        name: 'Film sulla boxe',
        emoji: '🥊',
        category: '💥 Adrenalina & Avventura',
        type: 'movie',
        presentation_strategy: 'popularity',
        // Sorelle del grafo (sorelle-affini.json), scelte a mano: boxer, boxing trainer.
        queries: [{ strategy: 'discovery', with_keywords: '209476|2792|156330', sort_by: 'popularity.desc', 'vote_count.gte': 20 }]
    },

    // =============================================
    // --- 🌍 DOCUMENTARI & STORIE VERE ---
    // =============================================
    {
        id: 'preset_concerts_live',
        name: 'Concerti e live',
        emoji: '🎶',
        category: '🌍 Documentari & Storie Vere',
        type: 'movie',
        presentation_strategy: 'popularity',
        queries: [{ strategy: 'discovery', with_keywords: '156205', sort_by: 'popularity.desc', 'vote_count.gte': 10 }]
    },

    // =============================================
    // --- 🏮 SOLO ANIME ---
    // =============================================
    {
        id: 'preset_anime_comedy',
        isAnime: true,
        name: 'Anime: commedie',
        emoji: '😹',
        category: '🏮 Solo Anime',
        type: 'series',
        presentation_strategy: 'popularity',
        queries: [{ strategy: 'discovery', with_genres: '16,35', without_genres: '18,10759', with_original_language: 'ja', sort_by: 'popularity.desc', 'vote_count.gte': 50 }]
    },
    {
        id: 'preset_anime_drama',
        isAnime: true,
        name: 'Anime: drammatici',
        emoji: '💔',
        category: '🏮 Solo Anime',
        type: 'series',
        presentation_strategy: 'popularity',
        queries: [{ strategy: 'discovery', with_genres: '16,18', without_genres: '35,10759', with_original_language: 'ja', sort_by: 'popularity.desc', 'vote_count.gte': 30 }]
    },

    // --- Anime occidentale: la lingua non basta più a dire "anime" ---
    // Sono in anime_mappings (identità certificata dallo store) ma TMDB li dà non giapponesi:
    // nessun preset anime li prende, perché tutti chiedono with_original_language 'ja'.
    // Il gemello film esiste (42 titoli) ma sta sotto la soglia di 60, quindi non si fa.
    {
        id: 'preset_anime_west',
        name: 'Anime occidentale (Serie)',
        emoji: '🌍',
        category: '🏮 Solo Anime',
        type: 'series',
        presentation_strategy: 'popularity',
        isAnime: true,
        queries: [{
            strategy: 'discovery',
            isAnime: true,
            without_original_language: 'ja',
            // Cyberpunk: Edgerunners (8.5, 2.016 voti) è il primo orfano per qualità: è qui dentro.
            sort_by: 'popularity.desc',
            'vote_count.gte': 20
        }]
    },
    // --- Tratti da videogiochi: il gemello serie che mancava (123 titoli) ---
    {
        id: 'preset_videogame_series',
        name: 'Tratti da videogiochi (Serie)',
        emoji: '🎮',
        category: '🔥 Altri Cataloghi',
        type: 'series',
        presentation_strategy: 'popularity',
        queries: [{
            strategy: 'discovery',
            // Nessuna esclusione anime: 78 dei 123 titoli sono adattamenti anime, e il tema
            // («tratto da un videogioco») resta lo stesso.
            with_keywords: '41645',
            sort_by: 'popularity.desc',
            'vote_count.gte': 20
        }]
    },
    // --- Film sulla musica: i concerti sono un'altra cosa ---
    // Il genere Musica da solo prende 3.281 film, ma metà sono musical e un quarto concerti,
    // che hanno già i loro cataloghi. Restano le storie di musica: biopic, film su band, tour.
    {
        id: 'preset_music_films',
        name: 'Film sulla musica',
        emoji: '🎸',
        category: '🔥 Altri Cataloghi',
        type: 'movie',
        presentation_strategy: 'popularity',
        queries: [{
            strategy: 'discovery',
            with_genres: 10402,
            without_keywords: '4344|156205|210024',
            without_genres: 16,
            sort_by: 'popularity.desc',
            'vote_count.gte': 50
        }]
    },

    // --- Soap & telenovele ---
    // Cluster nato dagli orfani: «telenovela» compariva 61 volte fra i titoli che nessun catalogo
    // prendeva, e il genere Soap (10766) ne ha 385 con un campione pulito: Coronation Street,
    // EastEnders, Malhação, Tempesta d'amore, Goede Tijden. È un formato, non un genere, e nessuna
    // delle nostre categorie lo copre: sta in «Altri» finché non dimostra di meritare una pillola.
    {
        id: 'preset_soap_operas',
        name: 'Soap & telenovele',
        emoji: '🧼',
        category: '🔥 Altri Cataloghi',
        type: 'series',
        presentation_strategy: 'popularity',
        queries: [{
            strategy: 'discovery',
            with_genres: 10766,
            without_keywords: '210024',
            sort_by: 'popularity.desc',
            'vote_count.gte': 20
        }]
    },

    // =============================================
    // --- Anime per genere Kitsu -------------------------------------
    // Tassonomia di Kitsu mappata sulle keyword TMDB (include + exclude motivati).
    // Mappa completa: .scratch/netflix-microgeneri/data/kitsu-mapping.json
    //
    // Le keyword «generiche» che facevano entrare i battle shonen sono state tolte a mano:
    // «cyborg»/«android» (Dragon Ball Z in fantascienza), «future»/«futuristic» (A Certain
    // Magical Index), «artificial intelligence» (Sword Art Online), «supernatural power»
    // (ogni shonen con i poteri). Il fantasy è diventato «magia»: con le keyword del fantasy
    // il campione era Naruto/Pokémon/One Piece, non la nicchia delle streghe.
    // =============================================
    {
        id: 'preset_anime_scifi',
        name: 'Anime: fantascienza',
        emoji: '🚀',
        category: '🏮 Solo Anime',
        type: 'series',
        presentation_strategy: 'popularity',
        isAnime: true,
        queries: [{
            strategy: 'discovery',
            with_original_language: 'ja',
            with_genres: 16,
            // keyword: cyberpunk, space opera, space travel, space colony, space battle, space pirate, outer space, spaceship, alien invasion, military sci-fi, sci fi, cybercrime, mecha
            with_keywords: '12190|161176|3801|3388|2902|196483|252634|252937|14909|298591|384393|209853|10046',
            // oltre alle escluse comuni
            without_keywords: '198385|155477|256466|195669|194008|12197|274909|15285',
            sort_by: 'popularity.desc',
            'vote_count.gte': 20
        }]
    },
    {
        id: 'preset_anime_supernatural',
        name: 'Anime: soprannaturale',
        emoji: '👻',
        category: '🏮 Solo Anime',
        type: 'series',
        presentation_strategy: 'popularity',
        isAnime: true,
        queries: [{
            strategy: 'discovery',
            with_original_language: 'ja',
            with_genres: 16,
            // keyword: youkai, ghost, vampire, spirit, demon
            with_keywords: '196509|162846|3133|13153|15001',
            // oltre alle escluse comuni + isekai, reincarnation
            without_keywords: '198385|155477|256466|195669|194008|12197|274909|15285|237451|5484',
            sort_by: 'popularity.desc',
            'vote_count.gte': 20
        }]
    },
    {
        id: 'preset_anime_magic',
        name: 'Anime: magia',
        emoji: '🪄',
        category: '🏮 Solo Anime',
        type: 'series',
        presentation_strategy: 'popularity',
        isAnime: true,
        queries: [{
            strategy: 'discovery',
            with_original_language: 'ja',
            with_genres: 16,
            // keyword: magic, magic school, witch, wizard, magical girl, magical object, magical creature
            with_keywords: '2343|291549|616|177912|292887|15252|195269',
            // oltre alle escluse comuni + isekai
            without_keywords: '198385|155477|256466|195669|194008|12197|274909|15285|237451',
            sort_by: 'popularity.desc',
            'vote_count.gte': 20
        }]
    },
    {
        id: 'preset_anime_romance',
        name: 'Anime: romantici',
        emoji: '💗',
        category: '🏮 Solo Anime',
        type: 'series',
        presentation_strategy: 'popularity',
        isAnime: true,
        queries: [{
            strategy: 'discovery',
            with_original_language: 'ja',
            with_genres: 16,
            // keyword: romance, high school romance, teenage romance, interspecies romance, workplace romance, love comedy, romantic drama, first love
            with_keywords: '9840|269719|188237|212760|212796|294012|304976|157303',
            // oltre alle escluse comuni + shōjo (206437)
            without_keywords: '198385|155477|256466|195669|194008|12197|274909|15285|206437',
            sort_by: 'popularity.desc',
            'vote_count.gte': 20
        }]
    },
    {
        id: 'preset_anime_ecchi',
        name: 'Anime: ecchi & harem',
        emoji: '🔥',
        category: '🏮 Solo Anime',
        type: 'series',
        presentation_strategy: 'popularity',
        isAnime: true,
        queries: [{
            strategy: 'discovery',
            with_original_language: 'ja',
            with_genres: 16,
            // keyword: ecchi, harem, reverse harem, male harem
            with_keywords: '195669|9194|238374|286323',
            // oltre alle escluse comuni
            without_keywords: '98385|155477|256466|194008|12197|274909|15285',
            sort_by: 'popularity.desc',
            'vote_count.gte': 20
        }]
    },
    {
        id: 'preset_anime_mystery',
        name: 'Anime: mistero',
        emoji: '🔍',
        category: '🏮 Solo Anime',
        type: 'series',
        presentation_strategy: 'popularity',
        isAnime: true,
        queries: [{
            strategy: 'discovery',
            with_original_language: 'ja',
            with_genres: 16,
            // keyword: mystery, detective, murder mystery, investigation, psychological mystery, police investigation, crime investigation
            with_keywords: '316332|703|207046|5340|258549|158927|189402',
            // oltre alle escluse comuni
            without_keywords: '198385|155477|256466|195669|194008|12197|274909|15285',
            sort_by: 'popularity.desc',
            'vote_count.gte': 20
        }]
    },
    {
        id: 'preset_anime_historical',
        name: 'Anime: storico',
        emoji: '🏯',
        category: '🏮 Solo Anime',
        type: 'series',
        presentation_strategy: 'popularity',
        isAnime: true,
        queries: [{
            strategy: 'discovery',
            with_original_language: 'ja',
            with_genres: 16,
            // keyword: historical, edo period, sengoku period, meiji period, bakumatsu, feudal japan, historical fiction, period drama, historical fantasy
            with_keywords: '15126|190446|194424|230462|312229|198754|12995|15060|298506',
            // oltre alle escluse comuni
            without_keywords: '198385|155477|256466|195669|194008|12197|274909|15285',
            sort_by: 'popularity.desc',
            'vote_count.gte': 20
        }]
    },
    {
        id: 'preset_anime_military',
        name: 'Anime: militare',
        emoji: '🎖️',
        category: '🏮 Solo Anime',
        type: 'series',
        presentation_strategy: 'popularity',
        isAnime: true,
        queries: [{
            strategy: 'discovery',
            with_original_language: 'ja',
            with_genres: 16,
            // keyword: military, military sci-fi, military service, post war, military base, military unit, military operation, child soldier, world war ii
            with_keywords: '162365|298591|5947|158987|4409|191316|202396|190337|1956',
            // oltre alle escluse comuni
            without_keywords: '198385|155477|256466|195669|194008|12197|274909|15285',
            sort_by: 'popularity.desc',
            'vote_count.gte': 20
        }]
    },
    {
        id: 'preset_anime_game',
        name: 'Anime: giochi',
        emoji: '🎲',
        category: '🏮 Solo Anime',
        type: 'series',
        presentation_strategy: 'popularity',
        isAnime: true,
        queries: [{
            strategy: 'discovery',
            with_original_language: 'ja',
            with_genres: 16,
            // keyword: game, video game, mmorpg, card game, trading card game, death game, gamer, otome game, shogi, mahjong
            with_keywords: '18249|282|236580|1317|224987|295702|10439|347667|239067|155633',
            // oltre alle escluse comuni
            without_keywords: '198385|155477|256466|195669|194008|12197|274909|15285',
            sort_by: 'popularity.desc',
            'vote_count.gte': 20
        }]
    },
    {
        id: 'preset_anime_parody',
        name: 'Anime: parodia',
        emoji: '🤪',
        category: '🏮 Solo Anime',
        type: 'series',
        presentation_strategy: 'popularity',
        isAnime: true,
        queries: [{
            strategy: 'discovery',
            with_original_language: 'ja',
            with_genres: 16,
            // keyword: parody, genre parody, sci-fi parody
            with_keywords: '9755|355341|320517',
            // oltre alle escluse comuni
            without_keywords: '198385|155477|256466|195669|194008|12197|274909|15285',
            sort_by: 'popularity.desc',
            'vote_count.gte': 20
        }]
    },
    {
        id: 'preset_anime_horror',
        name: 'Anime: horror',
        emoji: '🧟',
        category: '🏮 Solo Anime',
        type: 'series',
        presentation_strategy: 'popularity',
        isAnime: true,
        queries: [{
            strategy: 'discovery',
            with_original_language: 'ja',
            with_genres: 16,
            // keyword: horror, body horror, psychological horror, supernatural horror, survival horror, cosmic horror, animated horror, horror anthology, zombie
            with_keywords: '315058|283085|295907|256183|50009|215959|227581|250593|12377',
            // oltre alle escluse comuni
            without_keywords: '198385|155477|256466|195669|194008|12197|274909|15285',
            sort_by: 'popularity.desc',
            'vote_count.gte': 20
        }]
    },
    // =============================================,
    // --- Anime: decenni che mancavano, studi, nicchie -----------------,
    // I decenni: avevamo solo gli anni '80/'90 e i 2000 per le serie.,
    // Gli studi: è l'asse che per gli anime conta come «Regia:» per i film.,
    // =============================================,
    {
        id: 'preset_anime_10s',
        name: 'Anime anni 2010',
        emoji: '🎬',
        category: '🏮 Solo Anime',
        type: 'series',
        presentation_strategy: 'popularity',
        isAnime: true,
        queries: [{
            strategy: 'discovery',
            with_original_language: 'ja',
            with_genres: 16,
            'first_air_date.gte': '2010-01-01',
            'first_air_date.lte': '2019-12-31',
            sort_by: 'popularity.desc',
            'vote_count.gte': 20
        }]
    },
    {
        id: 'preset_anime_20s',
        name: 'Anime anni 2020',
        emoji: '🆕',
        category: '🏮 Solo Anime',
        type: 'series',
        presentation_strategy: 'popularity',
        isAnime: true,
        queries: [{
            strategy: 'discovery',
            with_original_language: 'ja',
            with_genres: 16,
            'first_air_date.gte': '2020-01-01',
            'first_air_date.lte': '2029-12-31',
            sort_by: 'popularity.desc',
            'vote_count.gte': 20
        }]
    },
    {
        id: 'preset_anime_movies_10s',
        name: 'Film anime anni 2010',
        emoji: '🎬',
        category: '🏮 Solo Anime',
        type: 'movie',
        presentation_strategy: 'popularity',
        isAnime: true,
        queries: [{
            strategy: 'discovery',
            with_original_language: 'ja',
            with_genres: 16,
            'primary_release_date.gte': '2010-01-01',
            'primary_release_date.lte': '2019-12-31',
            sort_by: 'popularity.desc',
            'vote_count.gte': 50
        }]
    },
    {
        id: 'preset_anime_movies_20s',
        name: 'Film anime anni 2020',
        emoji: '🆕',
        category: '🏮 Solo Anime',
        type: 'movie',
        presentation_strategy: 'popularity',
        isAnime: true,
        queries: [{
            strategy: 'discovery',
            with_original_language: 'ja',
            with_genres: 16,
            'primary_release_date.gte': '2020-01-01',
            'primary_release_date.lte': '2029-12-31',
            sort_by: 'popularity.desc',
            'vote_count.gte': 50
        }]
    },
    {
        id: 'preset_studio_madhouse',
        name: 'Madhouse',
        emoji: '🎬',
        category: '🏮 Solo Anime',
        type: 'series',
        presentation_strategy: 'popularity',
        isAnime: true,
        queries: [{
            strategy: 'discovery',
            with_original_language: 'ja',
            with_genres: 16,
            with_companies: 3464,
            sort_by: 'popularity.desc',
            'vote_count.gte': 20
        }]
    },
    {
        id: 'preset_studio_mappa',
        name: 'MAPPA',
        emoji: '🔥',
        category: '🏮 Solo Anime',
        type: 'series',
        presentation_strategy: 'popularity',
        isAnime: true,
        queries: [{
            strategy: 'discovery',
            with_original_language: 'ja',
            with_genres: 16,
            with_companies: 21444,
            sort_by: 'popularity.desc',
            'vote_count.gte': 20
        }]
    },
    {
        id: 'preset_studio_bones',
        name: 'Bones',
        emoji: '🦴',
        category: '🏮 Solo Anime',
        type: 'series',
        presentation_strategy: 'popularity',
        isAnime: true,
        queries: [{
            strategy: 'discovery',
            with_original_language: 'ja',
            with_genres: 16,
            with_companies: 2849,
            sort_by: 'popularity.desc',
            'vote_count.gte': 20
        }]
    },
    {
        id: 'preset_studio_ufotable',
        name: 'ufotable',
        emoji: '⚔️',
        category: '🏮 Solo Anime',
        type: 'series',
        presentation_strategy: 'popularity',
        isAnime: true,
        queries: [{
            strategy: 'discovery',
            with_original_language: 'ja',
            with_genres: 16,
            with_companies: 5887,
            sort_by: 'popularity.desc',
            'vote_count.gte': 20
        }]
    },
    {
        id: 'preset_studio_kyoani',
        name: 'Kyoto Animation',
        emoji: '💧',
        category: '🏮 Solo Anime',
        type: 'series',
        presentation_strategy: 'popularity',
        isAnime: true,
        queries: [{
            strategy: 'discovery',
            with_original_language: 'ja',
            with_genres: 16,
            with_companies: 5438,
            sort_by: 'popularity.desc',
            'vote_count.gte': 20
        }]
    },
    {
        id: 'preset_studio_wit',
        name: 'WIT Studio',
        emoji: '🗡️',
        category: '🏮 Solo Anime',
        type: 'series',
        presentation_strategy: 'popularity',
        isAnime: true,
        queries: [{
            strategy: 'discovery',
            with_original_language: 'ja',
            with_genres: 16,
            with_companies: 31058,
            sort_by: 'popularity.desc',
            'vote_count.gte': 20
        }]
    },
    {
        id: 'preset_studio_shaft',
        name: 'Shaft',
        emoji: '🌀',
        category: '🏮 Solo Anime',
        type: 'series',
        presentation_strategy: 'popularity',
        isAnime: true,
        queries: [{
            strategy: 'discovery',
            with_original_language: 'ja',
            with_genres: 16,
            with_companies: 6689,
            sort_by: 'popularity.desc',
            'vote_count.gte': 20
        }]
    },
    {
        id: 'preset_studio_trigger',
        name: 'Trigger',
        emoji: '⚡',
        category: '🏮 Solo Anime',
        type: 'series',
        presentation_strategy: 'popularity',
        isAnime: true,
        queries: [{
            strategy: 'discovery',
            with_original_language: 'ja',
            with_genres: 16,
            with_companies: 50908,
            sort_by: 'popularity.desc',
            'vote_count.gte': 20
        }]
    },
    {
        // Le altre nicchie di Kitsu (lacrime, cucina, BL/yuri, samurai) sono state scartate:
        // il campione era sporco — «tragedy» portava JJK e L'attacco dei giganti, «katana»
        // portava Bleach e Blue Exorcist. Con quelle keyword lo scaffale non è un tema, è un caso.
        id: 'preset_anime_mahou_shoujo',
        name: 'Anime: mahou shoujo',
        emoji: '🌙',
        category: '🏮 Solo Anime',
        type: 'series',
        presentation_strategy: 'popularity',
        isAnime: true,
        queries: [{
            strategy: 'discovery',
            with_original_language: 'ja',
            with_genres: 16,
            // magical girl, precure
            with_keywords: '292887|192611',
            sort_by: 'popularity.desc',
            'vote_count.gte': 10
        }]
    },
    {
        id: 'preset_anime_idol',
        name: 'Anime: idol & musica',
        emoji: '🎤',
        category: '🏮 Solo Anime',
        type: 'series',
        presentation_strategy: 'popularity',
        isAnime: true,
        queries: [{
            strategy: 'discovery',
            with_original_language: 'ja',
            with_genres: 16,
            // idol, idol group, idol anime, music, musician, band, rock band, girl band
            with_keywords: '287664|251523|290799|283297|4048|311916|18001|164060',
            without_keywords: '198385|155477|256466|195669|194008|12197|274909|15285',
            sort_by: 'popularity.desc',
            'vote_count.gte': 10
        }]
    },

    // =============================================
    // --- Anime: samurai e lacrime -----------------------------------
    // =============================================
    {
        // Samurai è una keyword pulita: «samurai», «ronin», «shogun». NON «katana» (porta Bleach,
        // InuYasha, Blue Exorcist) e NON i periodi storici (sono già in «Anime: storico»).
        id: 'preset_anime_samurai',
        name: 'Anime: samurai',
        emoji: '🗡️',
        category: '🏮 Solo Anime',
        type: 'series',
        presentation_strategy: 'popularity',
        isAnime: true,
        queries: [{
            strategy: 'discovery',
            with_original_language: 'ja',
            with_genres: 16,
            // samurai, ronin, shogun
            with_keywords: '1462|155198|155242',
            sort_by: 'popularity.desc',
            'vote_count.gte': 20
        }]
    },
    // «Lacrime» non si può fare con le keyword: in TMDB anime «tragedy» sta anche su Jujutsu
    // Kaisen e L'attacco dei giganti, «terminal illness» esiste su un titolo, «grief» su due.
    // Quindi è una lista curata a mano, ferma: non cresce da sola come gli altri cataloghi.
    {
        id: 'preset_anime_tearjerkers_series',
        name: 'Anime: lacrime (Serie)',
        emoji: '😢',
        category: '🏮 Solo Anime',
        type: 'series',
        presentation_strategy: 'popularity',
        isAnime: true,
        queries: [{
            strategy: 'list',
            // Clannad · Violet Evergarden · Banana Fish · Nana · Fruits Basket · Angel Beats! · Plastic Memories · Tokyo Magnitude 8.0 · To Your Eternity · Bugie d'aprile · Arrivare a te
            ids: [
            24835,
            75214,
            80564,
            56568,
            85991,
            42942,
            62450,
            37866,
            97525,
            61663,
            68854
            ],
            sort_by: 'popularity.desc'
        }]
    },
    {
        id: 'preset_anime_tearjerkers_movies',
        name: 'Anime: lacrime (Film)',
        emoji: '😢',
        category: '🏮 Solo Anime',
        type: 'movie',
        presentation_strategy: 'popularity',
        isAnime: true,
        queries: [{
            strategy: 'list',
            // La forma della voce · Voglio mangiare il tuo pancreas · Maquia · Wolf Children · 5 centimetri al secondo · Il giardino delle parole · Your Name. · Weathering with You · Josee, the Tiger and the Fish · Ride Your Wave · Look Back
            ids: [
            378064,
            504253,
            476292,
            110420,
            1359916,
            198375,
            372058,
            568160,
            72443,
            530079,
            1244492
            ],
            sort_by: 'popularity.desc'
        }]
    }
];
