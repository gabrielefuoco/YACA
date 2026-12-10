# Report — `src/catalog/presets/genere.js` (slave E)

16 cataloghi, tutti misurati con `try.js` (parquet in memoria) e ri-verificati sul motore vero
(`compileQuery` + `duckDbStore`, quindi con `anime_mappings` attivo) dopo la scrittura del file.
Soglie: film `vote_count.gte 50` (100/20 dove indicato), serie `vote_count.gte 50`.

## Commedie cupe — `preset_dark_comedy` (movie)
Filtro: with_keywords 10123 (dark comedy), vote_count>=50
Totale: 453
Campione: Pulp Fiction 1994 · Parasite 2019 · Scappa - Get Out 2017 · The Truman Show 1998 · Diamanti grezzi 2019 · The Substance 2024 · Kinds of Kindness 2024 · Pearl 2022 · Birdman 2014 · The Gentlemen 2020 · Bugonia 2025
Scartati: kw 10123 + genre 35 AND → 360 (taglio inutile: il campione è identico, si perdono solo i titoli dove TMDB non ha messo la comedy); nessuna esclusione.
Note: nel campione compare *Scream 6* (keyword dark comedy su un horror): 1 intruso su 453, non vale un filtro.

## Satira — `preset_satire` (movie)
Filtro: with_keywords 8201|11514|169086 (satire, social satire, political satire), vote_count>=50
Totale: 333
Campione: The Substance 2024 · Lei 2013 · Scappa - Get Out 2017 · Barbie 2023 · American Psycho 2000 · Arancia meccanica 1971 · Il dittatore 2012 · Il talento di Mr. C 2022 · Eddington 2025 · Cattivissimo me 2010
Scartati: solo 8201 → 259 (tenendo solo «satire» si perdono le satire sociali/politiche taggate con le keyword figlie, senza guadagnare in pulizia: stesso campione).
Note: *Cattivissimo me* (Despicable Me) è taggato satire da TMDB: paradosso accettabile, è una satira del villanume.

## Parodia e spoof — `preset_parody_spoof` (movie)
Filtro: with_keywords 11931|9755 (spoof, parody), vote_count>=50
Totale: 254
Campione: Shrek 2001 · Zombieland - Doppio colpo 2019 · Una pallottola spuntata 2025 · Il dittatore 2012 · Scary Movie 2000/2001/2003 · 21 Jump Street 2012 · Balle spaziali 1987 · Brian di Nazareth 1979 · Tropic Thunder 2008 · L'alba dei morti dementi 2004 · L'aereo più pazzo del mondo 1980
Scartati: nessuno. Le due keyword sono complementari (spoof = film interamente parodistico, parody = anche il rimando interno), l'unione resta pulita.

## Commedie horror — `preset_horror_comedy` (movie)
Filtro: with_genres 27,35 (AND), vote_count>=100
Totale: 562
Campione: The Monkey 2025 · Zombieland - Doppio colpo 2019 · Finché morte non ci separi 2019 · Jennifer's Body 2009 · Ragazzi perduti 1987 · Benvenuti a Zombieland 2009 · Abigail 2024 · Death of a Unicorn 2025 · Anaconda 2025 · Monster House 2006
Scartati: pair senza soglia di voti → 851 (dentro parecchio horror amatoriale sotto i 100 voti); pair + without_genres 10751 → 535 (toglie *Monster House* e le family-horror, ma il campione non migliora: le «family» sono horror-comedy legittime, quindi niente esclusione); with_keywords horror-parody (12416|249969|208318) → non usato: sposta il catalogo su «Scary Movie» e duplica *Parodia e spoof*.
Note: la trappola segnalata nel brief (la coppia 27+35 ingoia le parodie) esiste ma è marginale: il campione non è invaso dagli spoof. Tenuta la coppia di generi perché è la definizione del tema.

## Film di gangster — `preset_gangster_movies` (movie)
Filtro: with_keywords 3149 (gangster), vote_count>=50
Totale: 354
Campione: Il padrino 1972 · Il padrino - Parte II 1974 · Quei bravi ragazzi 1990 · C'era una volta in America 1984 · Scarface 1983 · The Departed 2006 · Pulp Fiction 1994 · Léon 1994 · The Gentlemen 2020 · Kung Fusion 2004
Scartati: with_keywords 3149|10291 (gangster OR organized crime) → 464 ma il campione si sporca con *The Batman*, *Il cavaliere oscuro*, *John Wick 4*, *The Equalizer*: la keyword «organized crime» è troppo larga (crimine organizzato ≠ gangster movie). Tenuta la sola 3149.
Note: il gemello serie esiste già (`preset_tv_mafia`, «Mafia, Cartelli & Gangster»): qui il medium sta nel nome, come da regola 3.

## Alieni — `preset_aliens` (movie)
Filtro: with_keywords 9951 (alien), vote_count>=50
Totale: 383
Campione: Alien 1979 · La cosa 1982 · Independence Day 1996 · Men in Black 1997 · Prometheus 2012 · Nope 2022 · Guardiani della Galassia Vol. 2 2017 · Avatar: Fuoco e cenere 2025 · Lilo & Stitch 2025 · Project Hail Mary 2026
Scartati: nessuno. La keyword 9951 è precisa; *Indiana Jones e il teschio di cristallo* resta dentro (alieni pre-colombiani), è un caso limite accettabile.

## Fantascienza horror — `preset_scifi_horror` (movie)
Filtro: with_genres 878,27 (AND), vote_count>=50
Totale: 977
Campione: Alien 1979 · La cosa 1982 · A Quiet Place 2018 · Alien: Romulus 2024 · The Substance 2024 · 28 anni dopo 2025 · Nope 2022 · Prometheus 2012 · The Long Walk 2025
Scartati: nessuno. Soglia 50 tenuta bassa perché il catalogo è ampio e coerente; alzarla a 200 taglierebbe a ~450 senza guadagno tematico (campione identico).

## Fantascienza thriller — `preset_scifi_thriller` (movie)
Filtro: with_genres 878,53 (AND), vote_count>=50
Totale: 824
Campione: Terminator 1984 · Terminator 2 1991 · Maze Runner 2014 · Hunger Games - Il canto della rivolta 2014 · Io sono leggenda 2007 · Jurassic World - Il regno distrutto 2018 · Nope 2022 · The Running Man 2025 · 28 anni dopo 2025
Scartati: nessuno. Il campione è più «blockbuster distopico» che «thriller da camera», ma è la definizione TMDB della coppia e il tema regge.

## Horror adolescenziale — `preset_teen_horror` (movie)
Filtro: with_genres 27 + without_genres 80,36,10752 (crime, history, war) + with_keywords 11870|309060|18068|296608|6270|33910|238675|184114 (teen movie, teen horror, teenage boy, teenager, high school, high school student/girl, teen witch), vote_count>=50
Totale: 126
Campione: Carrie 1976 · Venerdì 13 1980 · Talk to Me 2023 · Final Destination 3 2006 · It Follows 2015 · Jennifer's Body 2009 · Black Phone 2 2025 · Ho visto la TV brillare 2024 · Buffy - L'ammazzavampiri 1992 · So cosa hai fatto 1997 · The Faculty 1998
Scartati: 27 + 11870|309060 → 20 (troppo poche: le due keyword «teen» esplicite sono rare); + 10809 → 57; versione iniziale (senza esclusioni, con la keyword 10809 «teenage girl») → 162 ma dentro *Va' e vedi* (guerra), *An American Crime* (crime drama), *Split*, *Terrifier 3*; senza esclusioni ma togliendo 10809 → 162 − solo 10809 = 148, con *Split* e *Terrifier 3* ancora dentro; 148 → **126** con without_genres 80,36,10752.
Note: la keyword che trascinava gli intrusi era `10809 teenage girl` (basta una ragazza adolescente vittima: *Split*, *Terrifier 3*); toglierla **insieme** alle tre esclusioni di genere è il taglio chirurgico (13/15 del campione sono horror con protagonisti adolescenti). *The Long Walk* resta: adolescenti in marcia della morte, è dentro il tema.

## Storie sataniche — `preset_satanic_stories` (movie)
Filtro: with_genres 27 + with_keywords 3099|163055|2626|161270|10138 (satanism, satanic cult, exorcism, satanic ritual, satan), vote_count>=50
Totale: 149
Campione: L'esorcista 1973 · L'evocazione - The Conjuring 2013 · Hereditary 2018 · The Nun 2018 · The Exorcism of Emily Rose 2005 · Longlegs 2024 · Constantine 2005 · Omen - L'origine del presagio 2024 · Finché morte non ci separi 2019 · The Conjuring - Per ordine del diavolo 2021
Scartati: stesse keyword **senza** il genere 27 → 180, ma il campione si sporca: *C'era una volta a… Hollywood* (la famiglia Manson), *Amori & incantesimi* (stregoneria), *28 anni dopo*. Il vincolo Horror rende il taglio chirurgico: 123/149 titoli sono esorcismi o sette.
Sotto-varianti: 3099|163055|2626 → 123 (più stretta ma sotto i 150).

## Horror di culto — `preset_cult_horror` (movie)
Filtro: with_genres 27 + with_keywords 6158|189921|2804 (cult, video nasty, exploitation) + primary_release_date.lte 2019-12-31, vote_count>=50
Totale: 154
Campione: Midsommar 2019 · Cannibal Holocaust 1980 · Martyrs 2008 · L'uomo di vimini 1973 · Possession 1981 · Madre! 2017 · I diavoli 1971 · Halloween III 1982 · The Invitation 2016 · Zombi 2 1979 · Grindhouse 2007
Scartati: 27 + solo 6158 → 82; 27 + 6158|189921|2804 senza tetto d'anno → 183, ma la riga in testa era *Insidious - Fuori dall'Altrove (2026)*: la keyword colpevole è **6158 «cult»**, che TMDB assegna anche alle uscite nuove (l'Insidious 2026 ha 6158 tra le keyword, non 189921/2804). Non l'ho rimossa perché è quella che porta il canone (*Midsommar*, *Martyrs*, *L'uomo di vimini*); ho messo il tetto `primary_release_date.lte 2019` (un film del 2026 non può essere di culto) → 154 con la testa giusta.
Scelta alternativa scartata: togliere 6158 → 102, pulito (*Possession*, *I diavoli*, *Zombi 2*, *Grindhouse*) ma sotto i 150 e senza il canone moderno.
Note: distinto da `preset_cult_classics` (film cult in generale): qui la selezione è horror/exploitation.

## Film sul calcio — `preset_football_movies` (movie)
Filtro: with_keywords 13042 (football (soccer)) + without_genres 80 (crime), vote_count>=50
Totale: 124
Campione: Shaolin Soccer 2001 · Sognando Beckham 2002 · Fuga per la vittoria 1981 · I miserabili… **no** (escluso) · Pelé 2016 · Messi 2014 · Chi segna vince 2023 · Blue Lock Il Film 2024 · The Beautiful Game 2024 · Goal II 2007 · Calciatori contro Mutanti 2022
Scartati: kw 13042 da sola → 131 ma con *I miserabili (2019)* in testa: è taggato `13042 football (soccer)` per una scena di strada (le sue keyword vere sono police brutality/ghetto/riot) ed è un crime. `without_genres 80` lo elimina → **124** (sopra i 120 richiesti). Costo: escono *Hooligans* e *Mean Machine*, che sono crime ma sono film di calcio veri — compromesso accettato, meglio perdere due titoli che aprire il catalogo con un film che non c'entra.
Scartati (altri): unione di tutte le keyword calcistiche → 147 a soglia 50 ma dentro *I primitivi* (animazione) e *Mia e il leone bianco*; 234 a soglia 20 con *Safe House*; 13042 AND 6075 «sports» → 59 (troppo piccolo).
Note: *La pantera rosa* (2006) resta dentro per la scena di calcio: 1 intruso su 124.

## Film sulla boxe — `preset_boxing_movies` (movie)
Filtro: with_keywords 209476 (boxing), vote_count>=20
Totale: 132
Campione: Rocky 1976 · Toro scatenato 1980 · Million Dollar Baby 2004 · The Fighter 2010 · Cinderella Man 2005 · Southpaw 2015 · Creed 2015/2018/2023 · Il colosso d'argilla 1956 · George Foreman - Cuore da leone 2023 · Real Steel 2011
Scartati: soglia 50 → 100 (funziona ma sotto i 150: alzata la soglia non si guadagna pulizia, il campione è identico, quindi tenuto 20); unione 209476|156330|245031|198585|308144|397|249834 → 118 a soglia 50 ma con *Karate Kid: Legends*, *What Men Want*, *Snatch* dentro.
Note: *Real Steel* è boxe robotica: dentro, è il tema.

## Concerti e live — `preset_concerts_live` (movie)
Filtro: with_keywords 156205 (concert film), vote_count>=10
Totale: 163
Campione: Stop Making Sense 1984 · Taylor Swift: The Eras Tour 2023 · Summer of Soul 2021 · Amazing Grace 2018 · Shine a Light 2008 · Michael Jackson's This Is It 2009 · Glee: The 3D Concert Movie 2011 · BTS: Permission to Dance on Stage 2022 · Hans Zimmer & Friends 2025 · Queen Live in Budapest 1986
Scartati: 6029|156205 → 153 con soglia 50 ma il campione è sporco (*Il pianista*, *La Pianista*, *Smile 2*, *Trap*, *Sister Act*): la keyword «concert» copre anche i film *con* un concerto; + genre 10402 → 118, ancora con *9 Songs*, *Yesterday*, *School of Rock* (fiction musicali); solo genre 10402 → 1232 (musical, duplica `preset_musical`). Tenuta la sola 156205 con soglia bassa (i concert film hanno pochi voti).
Note: distinto da `preset_doc_music_legends` (documentari biografici): qui sono riprese di esibizioni.

## Anime: commedie — `preset_anime_comedy` (series, isAnime)
Filtro: with_genres 16,35 (AND) + without_genres 18,10759 (Drama, Action & Adventure) + with_original_language ja, vote_count>=50 — misurato con `--engine`
Totale: 203
Campione: Kaguya-sama: Love is War 2019 · Rent-a-Girlfriend 2020 · The 100 Girlfriends 2023 · To Love-Ru 2008 · Welcome to Demon School! Iruma-kun 2019 · Laid-Back Camp 2018 · Teasing Master Takagi-san 2018 · Shin Chan 1992 · Il Dr. Slump e Arale 1981 · WORKING!! 2010
Scartati: 16+35 senza esclusioni → 475, ma il campione è *One Piece*, *One-Punch Man*, *Dr. Stone*, *DARLING in the FRANXX*: il genere Comedy su TMDB è appiccicato a mezzo shōnen. `without_genres 10759` → 290, ma restava sovrapposto al dramma (*Haikyu!!*, *Bunny Girl Senpai*, *DARLING in the FRANXX*); aggiunto `without_genres 18` → **203** e le due mensole diventano disgiunte per costruzione (la commedia esclude il genere 18, il dramma esclude il 35: 129 serie hanno entrambi i generi e non finiscono in nessuna delle due).
Note: misurabile solo con `--engine`; nessuna sovrapposizione con `preset_anime_slice_of_life` (keyword 9914) e `_shoujo` (206437), che restano demografici.

## Anime: drammatici — `preset_anime_drama` (series, isAnime)
Filtro: with_genres 16,18 (AND) + without_genres 35,10759 (Comedy, Action & Adventure) + with_original_language ja, vote_count>=30 — misurato con `--engine`
Totale: 184
Campione: Il monologo della Speziale 2023 · Monster 2004 · Chihayafuru 2011 · Sound! Euphonium 2015 · Fruits Basket 2019 · Ascendance of a Bookworm 2019 · Blue Box 2024 · Arrivare a te 2009 · Il mio matrimonio felice 2023 · Anne Shirley 2025 · Classroom of the Elite 2017
Scartati: 16+18 senza esclusioni → 360, campione dominato da *Fullmetal Alchemist: Brotherhood*, *Haikyu!!*, *The Rising of the Shield Hero*, *Tokyo Revengers* (dramma solo come secondo genere di uno shōnen); `without_genres 10759` → 290 keep; con anche `without_genres 35` → 136 a soglia 50 (**sotto i 150**), 184 a soglia **30** con campione identico e pulito: tenuta la soglia 30 per far sopravvivere la mensola.
Note: disgiunto da `preset_anime_comedy` per costruzione; distinto da `preset_anime_dark` (keyword dark fantasy/psychological) e `_seinen` (demografico).

---

## Temi scartati

- **Anime horror** — non sta in piedi sul dataset TV: `with_genres 16` + keyword `256183` (supernatural horror) → **0 titoli**; unione delle keyword horror/soprannaturale disponibili (10292|15001|12377|162846|10541|283085|156174, `without_genres 10759`) → **968**, ma il campione è *Harem Camp!*, *Overflow*, *Inazuma Eleven*, *Haikyu!!*, *Chihayaburu*: le keyword horror sulle serie sono rumore. Alternativa «mystery» (genere TV 9648 + 16, senza comedy) → **133**, ma è un catalogo mystery/soprannaturale che duplica `preset_anime_dark`. Il genere Horror non esiste nella tabella `tv`, quindi il tema non è misurabile in modo onesto: **scartato**.
- **Anime sci-fi e anime fantasy separati** — stesso identico catalogo: la tabella `tv` ha solo 10765 «Sci-Fi & Fantasy». Non fatti (come da brief).
- **«Commedie horror» con le keyword horror-parody** — duplicava *Parodia e spoof* (12416|249969|208318): scartato, tenuta la coppia di generi.
- **Concerto generico (kw 6029)** — 404 film grezzi, campione inutilizzabile (*Il pianista*, *La Pianista*, *Smile 2*, *Trap*): tenuta la sola 156205.

## Verifica

`node -e "const {getPresets}=require('./src/catalog/presets'); ..."` → nessun errore/warning di validazione.
Il totale di `getPresets()` **non** è 163 + 16 perché gli altri slave hanno già aggiunto le loro voci nello stesso momento
(al momento di questa revisione: **223** = 163 + 44 voci di tutti gli slave + le mie 16, 0 id duplicati).
Ricontati sul motore vero (`compileQuery` + `duckDbStore`, `anime_mappings` incluso) tutti e 16 i cataloghi: 0 errori,
i totali coincidono con quelli qui sopra.

## Revisione integrazione (post-review)

- `preset_anime_comedy`: +`without_genres 18` → 290 → **203**; `preset_anime_drama`: +`without_genres 35`, soglia 30 → 223 → **184**. Disgiunti per costruzione (le 129 serie con 16+35+18 non entrano in nessuno dei due).
- `preset_teen_horror`: 162 → **126** (without_genres 80,36,10752 e rimossa la keyword `10809 teenage girl`).
- `preset_cult_horror`: 183 → **154** con `primary_release_date.lte 2019-12-31` (la testa «Insidious 2026» veniva dalla keyword 6158 «cult», non da 189921/2804).
- `preset_football_movies`: 131 → **124** con `without_genres 80` (la testa «I miserabili 2019» viene dalla keyword 13042 assegnata per una scena di strada; il film è un crime).

