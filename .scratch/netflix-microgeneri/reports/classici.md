# Report cataloghi — `classici.js` (`🕰️ Classici Eterni` & `📚 Tratti da Libri`)

## 1. 🕰️ Classici Eterni — Classici per genere

### Film noir — `preset_classici_noir` (movie)
- Filtro: `with_keywords: '9807'`, `without_genres: '99|16'`, `without_keywords: '210024'`, `primary_release_date.lte: '1989-12-31'`, `vote_average.gte: 6.0`, `vote_count.gte: 50`, `sort_by: 'vote_average.desc'`
- Totale: **226**
- Campione (quality): Viale del tramonto 1950 · Casablanca 1943 · La donna che visse due volte 1958 · Anatomia di un rapimento 1963 · M - Il mostro di Düsseldorf 1931 · La fiamma del peccato 1944 · Il terzo uomo 1949 · Rebecca - La prima moglie 1940 · La morte corre sul fiume 1955 · Notorious - L'amante perduta 1946 · Il mistero del falco 1941 · L'infernale Quinlan 1958 · L'altro uomo 1951 · L'asso nella manica 1951 · Rapina a mano armata 1956
- Scartati:
  - `9807` senza cutoff temporale (`vote_count>=50`): 237, ma in popolarità entrava *Her Private Hell* (2026, 5.4/109v).
  - `9807|155451|155845` (`british noir`, `french noir`) pre-1990 `vote_count>=50`: 253, ma `155845` tirava dentro *Fino all'ultimo respiro* (1960, Nouvelle Vague).
  - `vote_count>=20` pre-1990: 461, ma troppo dispersivo rispetto ai 226 classici solidi di `vote_count>=50, vote_average>=6.0`.
- Note: si distingue da `preset_neo_noir` (tutti gli anni, generi `80|9648`, keyword `207268|9807`) perché copre l'era classica pre-1990 indipendentemente dal genere secondario (include *Casablanca*, *Viale del tramonto*, *Notorious*).

### Film muti — `preset_classici_muti` (movie)
- Filtro: `with_keywords: '154802'`, `without_genres: '99|16'`, `without_keywords: '210024'`, `primary_release_date.lte: '1939-12-31'`, `vote_count.gte: 30`, `sort_by: 'vote_average.desc'`
- Totale: **374**
- Campione (quality): Tempi moderni 1936 · Luci della città 1931 · Metropolis 1927 · Il monello 1921 · La febbre dell'oro 1925 · La Palla N.13 1924 · Viaggio nella Luna 1902 · Il gabinetto del Dr. Caligari 1920 · La passione di Giovanna d'Arco 1928 · Come vinsi la guerra 1926 · Nosferatu, il vampiro 1922 · Il circo 1928 · Aurora 1927 · La corazzata Potëmkin 1925 · Faust 1926
- Scartati:
  - `154802` senza cutoff temporale (`vote_count>=50`): 319, ma in popolarità entravano *Minions & Monsters* (2026), *Il mio amico Robot* (2023) e *The Artist* (2011).
  - `154802` pre-1990 senza escludere Animazione (`16`): 508 (`vote_count>=20`), ma entravano corti animati (*Trolley Troubles* 1927, *All Wet* 1927).
  - `154802` pre-1990 `vote_count>=30` senza `<= 1939`: 388, ma includeva *Vase de Noces* (1975, 5.4) e la parodia *L'ultima follia di Mel Brooks* (1976).
  - `with_runtime.gte: 40` pre-1990 (`vote_count>=30`): 179, scartato perché tagliava capolavori storici del muto come *Viaggio nella Luna* (1902, 14m) e *Assalto al treno* (1903, 12m).

### Commedie classiche — `preset_classici_commedie` (movie)
- Filtro: `with_genres: 35`, `without_genres: '16|99'`, `without_keywords: '210024'`, `primary_release_date.lte: '1989-12-31'`, `vote_average.gte: 6.8`, `vote_count.gte: 200`, `sort_by: 'vote_average.desc'`
- Totale: **453**
- Campione (quality): Ritorno al futuro 1985 · Tempi moderni 1936 · Il grande dittatore 1940 · Il dottor Stranamore 1964 · L'appartamento 1960 · Luci della città 1931 · Cantando sotto la pioggia 1952 · A qualcuno piace caldo 1959 · Il monello 1921 · La stangata 1973 · La dolce vita 1960 · Frankenstein Junior 1974 · Ritorno al futuro - Parte II 1989 · La febbre dell'oro 1925 · Monty Python e il Sacro Graal 1975
- Campione (popularity): Ritorno al futuro 1985 · La storia fantastica 1987 · Ritorno al futuro - Parte II 1989 · Beetlejuice - Spiritello porcello 1988 · Il dottor Stranamore 1964 · Ragazzi perduti 1987 · Beverly Hills Cop 1984 · Harry, ti presento Sally... 1989 · Balle spaziali 1987 · I Goonies 1985 · Ma che siamo tutti matti? 1980 · Brian di Nazareth 1979 · Il laureato 1967 · L'aereo più pazzo del mondo 1980 · Ghostbusters 1984
- Scartati:
  - `genre 35 + < 1990` con solo `vote_count>=100`: 1.555, ma in popolarità entravano *Who's That Girl* (1987, 5.5) e *L'iniziazione* (1986, 6.2), oltre a *Lilli e il vagabondo* (animazione).
  - `vote_count>=200` senza `vote_average.gte`: 869, ma restavano *Who's That Girl* (5.5) e *L'iniziazione* (6.2).
  - `vote_average>=6.5, vote_count>=200`: 579, ma restava *La donna esplosiva* (6.5); la soglia `6.8` rende lo scaffale pulito in entrambi gli ordinamenti.

### Thriller classici — `preset_classici_thriller` (movie)
- Filtro: `with_genres: 53`, `without_genres: '16|99'`, `without_keywords: '210024'`, `primary_release_date.lte: '1989-12-31'`, `vote_average.gte: 6.8`, `vote_count.gte: 150`, `sort_by: 'vote_average.desc'`
- Totale: **322**
- Campione (quality): Psyco 1960 · La finestra sul cortile 1954 · Shining 1980 · La donna che visse due volte 1958 · Anatomia di un rapimento 1963 · Aliens - Scontro finale 1986 · Blade Runner 1982 · M - Il mostro di Düsseldorf 1931 · Intrigo internazionale 1959 · La fiamma del peccato 1944 · Il delitto perfetto 1954 · La sfida del samurai 1961 · Chinatown 1974 · Trappola di cristallo 1988 · I segreti di Twin Peaks 1989
- Campione (popularity): Terminator 1984 · Trappola di cristallo 1988 · Halloween 1978 · Attrazione fatale 1987 · Carrie 1976 · Psyco 1960 · Vite vendute 1953 · Shining 1980 · Predator 1987 · Aliens 1986 · Blade Runner 1982 · Lo squalo 1975 · La donna che visse due volte 1958 · Arma letale 2 1989 · Rambo 1982
- Scartati:
  - `vote_count>=100` senza `vote_average.gte`: 844, ma entravano titoli mediocri come *Moonraker* (1979, 6.2).
  - `vote_count>=200, vote_average>=6.5`: 367; `vote_count>=150, vote_average>=6.8` (322) elimina i sequel deboli mantenendo più classici pre-'70 con 150-199 voti.

### Fantascienza e fantasy classici — `preset_classici_scifi_fantasy` (movie)
- Filtro: `with_genres: '878|14'`, `without_genres: '16|99'`, `without_keywords: '210024'`, `primary_release_date.lte: '1989-12-31'`, `vote_average.gte: 6.5`, `vote_count.gte: 150`, `sort_by: 'vote_average.desc'`
- Totale: **294**
- Campione (quality): L'Impero colpisce ancora 1980 · Ritorno al futuro 1985 · Guerre stellari 1977 · La vita è meravigliosa 1946 · Alien 1979 · Arancia meccanica 1971 · La cosa 1982 · 2001: Odissea nello spazio 1968 · Il settimo sigillo 1957 · Aliens - Scontro finale 1986 · Metropolis 1927 · Blade Runner 1982 · Il ritorno dello Jedi 1983 · Stalker 1979 · Ritorno al futuro - Parte II 1989
- Scartati:
  - `vote_count>=100` senza filtro voto medio e senza escludere `16`: 789, ma includeva *Moonraker* (6.2) e animazione Disney/anime (*Biancaneve*, *Totoro*, *Akira*).
  - `vote_count>=200` senza filtro voto medio: 498 (includeva *Moonraker* 6.2).
  - `vote_count>=150, vote_average>=6.5` con animazione (`16`): 339, scartato perché *Biancaneve e i sette nani* finiva 2° in popolarità rubando spazio al live-action classico.

### Film di guerra classici — `preset_classici_guerra` (movie)
- Filtro: `with_genres: 10752`, `without_genres: '16|99'`, `without_keywords: '210024'`, `primary_release_date.lte: '1989-12-31'`, `vote_average.gte: 6.8`, `vote_count.gte: 100`, `sort_by: 'vote_average.desc'`
- Totale: **170**
- Campione (quality): Apocalypse Now 1979 · Il grande dittatore 1940 · Full Metal Jacket 1987 · Orizzonti di gloria 1957 · Il dottor Stranamore 1964 · Va' e vedi 1985 · U-Boot 96 1981 · Lawrence d'Arabia 1962 · Il cacciatore 1978 · Via col vento 1939 · La grande fuga 1963 · Platoon 1986 · Il ponte sul fiume Kwai 1957 · Come vinsi la guerra 1926 · Tre uomini in fuga 1966
- Scartati:
  - `vote_count>=50` senza filtro voto medio/animazione: 462, ma in popolarità entravano *Fräulein in uniforme* (1973, 5.0), *Africa Addio* (1966, 6.2, mondo-documentario) e *Rambo III* (1988, 6.2), oltre all'anime *La tomba delle lucciole*.
  - `vote_count>=100, vote_average>=6.5`: 207, ma includeva *Rambo 2* (6.7); con `vote_average>=6.8` (170) restano solo veri classici di guerra.
- Note: integra `preset_war_movies` (che non ha limite d'anno e richiede 200 voti) dando visibilità ai grandi classici bellici pre-1990 con 100-199 voti.

### Western classici — `preset_classici_western` (movie)
- Filtro: `with_genres: 37`, `without_genres: '16|99'`, `without_keywords: '210024'`, `primary_release_date.lte: '1989-12-31'`, `vote_average.gte: 6.5`, `vote_count.gte: 100`, `sort_by: 'vote_average.desc'`
- Totale: **165**
- Campione (quality): Il buono, il brutto, il cattivo 1966 · C'era una volta il West 1968 · Per qualche dollaro in più 1965 · Per un pugno di dollari 1964 · Il tesoro della Sierra Madre 1948 · L'uomo che uccise Liberty Valance 1962 · Un dollaro d'onore 1959 · Sentieri selvaggi 1956 · Butch Cassidy 1969 · Mezzogiorno di Fuoco 1952 · Giù la testa 1971 · Il mucchio selvaggio 1969 · Ombre rosse 1939 · I magnifici sette 1960 · Lo chiamavano Trinità... 1970
- Scartati:
  - `vote_count>=50` senza `vote_average.gte`: 383; `vote_count>=100` senza `vote_average.gte`: 225.
  - `vote_count>=200` senza `vote_average.gte`: 107 (sotto il target di 150).
  - `vote_count>=100, vote_average>=6.8`: 109 (tagliava classici popolari come *Young Guns* 6.7); `vote_average>=6.5` raggiunge 165 titoli molto puliti.

---

## 2. 🕰️ Classici Eterni — Pezzi d'epoca

### Epoca e costume (Film) — `preset_epoca_film` (movie)
- Filtro: `with_keywords: '15060|195013|251613|248451'`, `without_genres: '99|16'`, `without_keywords: '210024'`, `vote_count.gte: 50`, `sort_by: 'popularity.desc'`
- Totale: **174**
- Campione (popularity): Odissea 2026 · The Brutalist 2024 · Il gladiatore 2000 · Michael 2026 · Killers of the Flower Moon 2023 · Schindler's List 1993 · Hamnet - Nel nome del figlio 2025 · Piccole donne 2019 · Grand Budapest Hotel 2014 · Orgoglio e pregiudizio 2005 · C'era una volta a… Hollywood 2019 · Bastardi senza gloria 2009 · The Great Wall 2016 · “Cime Tempestose” 2026 · Dunkirk 2017
- Scartati:
  - Solo `15060|195013` (`vote_count>=50`): 162 (perdeva alcuni titoli taggati solo `251613` period film o `248451` historical romance).
  - Allargamento con `192772|286194` (`historical drama`, `period piece`): 244, ma `286194` risultava rumoroso sul catalogo gemello TV.
- Note: distinto da `preset_epic_historical` (che filtra `genre History 36` + keyword epiche) includendo drammi letterari e in costume come *Orgoglio e pregiudizio*, *Piccole donne*, *Grand Budapest Hotel*, *Ritratto della giovane in fiamme*, *Barry Lyndon*.

### Epoca e costume (Serie) — `preset_epoca_serie` (series)
- Filtro: `with_keywords: '15060|195013|251613|248451'`, `without_genres: '99|16'`, `without_keywords: '210024'`, `vote_count.gte: 20`, `sort_by: 'popularity.desc'`
- Totale: **267**
- Campione (popularity): Poirot 1989 · Bridgerton 2020 · Peaky Blinders 2013 · I misteri di Murdoch 2008 · Mad Men 2007 · Boardwalk Empire 2010 · La casa nella prateria 1974 · L'amore e la vita - Call the Midwife 2012 · Padre Brown 2013 · La valle dell'Eden 2026 · Downton Abbey 2010 · The Americans 2013 · The Last Kingdom 2015 · La signora del West 1993 · Lezioni di chimica 2023
- Scartati:
  - Solo `15060|195013` con `vote_count>=10`: 363, ma in popolarità entrava la soap recente *Sueños de libertad* (16v).
  - Con `286194|192772` (`period piece`, `historical drama`): 367, ma `286194`/`192772` portavano al #1 in popolarità *American Horror Story* (serie antologica horror).

---

## 3. 📚 Tratti da Libri

### Tratti da libri (Film) — `preset_libri_film` (movie)
- Filtro: `with_keywords: '818'`, `without_genres: '99'`, `without_keywords: '210024'`, `vote_count.gte: 200`, `sort_by: 'popularity.desc'`
- Totale: **1.611**
- Campione (popularity): L'ultima missione: Project Hail Mary 2026 · Il robot selvaggio 2024 · Dune 2021 · Il Signore degli Anelli - Il ritorno del re 2003 · Verity 2026 · The Love Hypothesis: Il teorema dell'amore 2026 · Dune - Parte due 2024 · Oppenheimer 2023 · Coraline e la porta magica 2009 · Chiamami col tuo nome 2017 · Hunger Games: Il canto della rivolta - Parte 1 2014 · Il padrino 1972 · Harry Potter e la pietra filosofale 2001 · Il miglio verde 1999 · Povere creature! 2023
- Scartati:
  - `vote_count>=100`: 2.072, ma nei primi posti di popolarità entravano titoli minori come *Amori & incantesimi 2* (2026, 180v) e *Mammina* (2026, 5.9/120v).

### Tratti da libri (Serie) — `preset_libri_serie` (series)
- Filtro: `with_keywords: '818'`, `without_genres: '99'`, `without_keywords: '210024'`, `vote_count.gte: 50`, `sort_by: 'popularity.desc'`
- Totale: **637**
- Campione (popularity): Reacher 2022 · Carrie 2026 · Slow Horses 2022 · Il Trono di Spade 2011 · American Horror Story 2011 · Perry Mason 1957 · The Vampire Diaries 2009 · Outlander 2014 · Dexter 2006 · House of the Dragon 2022 · Silo 2023 · Poirot 1989 · Piccoli brividi 2023 · House of Cards 2013 · Bridgerton 2020
- Scartati:
  - `vote_count>=20`: 1.015, ma entravano serie con pochi voti come *Scandalo e passione* (2026, 25v).

### Tratti da libri per bambini — `preset_libri_bambini` (movie)
- Filtro: `with_keywords: '15101'`, `without_genres: '99'`, `without_keywords: '210024'`, `vote_count.gte: 30`, `sort_by: 'popularity.desc'`
- Totale: **182**
- Campione (popularity): Il robot selvaggio 2024 · Alice in Wonderland 2010 · Le cronache di Narnia - Il leone, la strega e l'armadio 2005 · Frozen - Il regno di ghiaccio 2013 · Un ponte per Terabithia 2007 · Lorax - Il guardiano della foresta 2012 · Il gatto... e il cappello matto 2003 · Il Grinch 2018 · Ferdinand 2017 · Le cronache di Narnia - Il principe Caspian 2008 · Dragon Trainer - Il mondo nascosto 2019 · Il GGG - Il Grande Gigante Gentile 2016 · Il piccolo principe 2015 · La tela di Carlotta 2006 · Alice attraverso lo specchio 2016
- Scartati:
  - `vote_count>=50`: 154 (valido, ma `vote_count>=30` raggiunge 182 titoli includendo classici familiari europei/animati con 30-49 voti senza sporcare i primi 15).
- Note: animazione (`16`) volutamente mantenuta perché molti adattamenti per bambini sono film animati (solo anime giapponese escluso via `210024`).

### Tratti da young adult — `preset_libri_ya` (movie)
- Filtro: `with_keywords: '246466'`, `without_genres: '99'`, `without_keywords: '210024'`, `vote_count.gte: 50`, `sort_by: 'popularity.desc'`
- Totale: **152**
- Campione (popularity): Hunger Games: Il canto della rivolta - Parte 1 2014 · Harry Potter e la pietra filosofale 2001 · Harry Potter e il prigioniero di Azkaban 2004 · Alice in Wonderland 2010 · Harry Potter e la camera dei segreti 2002 · Harry Potter e il calice di fuoco 2005 · Le cronache di Narnia - Il leone, la strega e l'armadio 2005 · È colpa mia? 2023 · Harry Potter e l'ordine della fenice 2007 · Harry Potter e i Doni della Morte - Parte 2 2011 · Maze Runner - Il labirinto 2014 · Ready Player One 2018 · Harry Potter e i Doni della Morte - Parte 1 2010 · Harry Potter e il principe mezzosangue 2009 · Percy Jackson e gli dei dell'Olimpo - Il ladro di fulmini 2010
- Scartati:
  - `246466|206298` (`young adult`): 198, ma `206298` tirava dentro *Whiplash* (2014), che non è tratto da un romanzo YA.

---

## Temi scartati

- **Tratti da libri per bambini (Serie)** (`with_keywords: '15101'`, `type: 'series'`): **56** titoli con `vote_count.gte: 10` (solo 58 serie in tutto il dataset TMDB). Sotto la soglia minima di 60 titoli: non realizzato. Per questo il catalogo film si chiama `Tratti da libri per bambini` senza suffisso di medium.
- **Tratti da young adult (Serie)** (`with_keywords: '246466'`, `type: 'series'`): **27** titoli con `vote_count.gte: 20` (solo 32 serie in tutto il dataset TMDB). Sotto la soglia minima di 60; allargando alla keyword generica `206298` (`young adult`) si arrivava a 86 serie, ma con intrusi non letterari come *Friends*, *Riverdale* e *Broad City*. Non realizzato; il catalogo film resta `Tratti da young adult` senza suffisso di medium.
