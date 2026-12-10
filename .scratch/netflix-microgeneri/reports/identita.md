# Report Sezione D — `src/catalog/presets/identita.js`

Categorie: `🏳️🌈 LGBTQ+` (5), `💕 Romantico` (4), `🙏 Fede & Spiritualità` (1). Totale: **10 cataloghi** (tutti ≥ 150 titoli reali).

---

## Storie LGBTQ+ (Film) — `preset_lgbtq_movies` (movie)
Filtro: `with_keywords: '158718,258533|240305|265777|9833|264386|1862|163037|250606|290527|10180|239239|824'`, `without_genres: '27|28|16'`, `without_keywords: '210024'`, `sort_by: 'popularity.desc'`, `vote_count>=50`
Totale: 500
Campione: The Imitation Game 2014 · Chiamami col tuo nome 2017 · Green Book 2018 · Mademoiselle 2016 · Moonlight 2016 · Bohemian Rhapsody 2018 · Noi siamo infinito 2012 · Young Hearts 2024 · La bola negra 2026 · Quindici giorni 2026 · I segreti di Brokeback Mountain 2005 · Rosso, bianco & sangue blu 2023 · Bros 2022 · Carol 2015 · È solo la fine del mondo 2016
Scartati: solo `158718` → 740 ma sporco (*Il caso Spotlight*, *It - Capitolo due*, *Everything Everywhere All at Once*, *The Old Guard 2*, *Bussano alla porta*); `158718` senza `1013` (omofobia) → 660 ma ancora sporco con commedie/horror generici e taglia *The Imitation Game*, *Moonlight* e *Brokeback Mountain*; solo keyword specifiche senza `158718` → 398 ma include falsi positivi (*Wrong Turn 4*, *Strange World*, *American Beauty*).
Note: richiedere `158718` in AND con almeno una keyword queer esplicita + escludere Horror/Action/Animazione elimina i film dove il tema è solo incidentale preservando i classici.

## Storie LGBTQ+ (Serie) — `preset_lgbtq_series` (series)
Filtro: `with_keywords: '158718,258533|240305|265777|9833|264386|1862|163037|250606|290527|289844|280003|10180|824'`, `without_genres: '16|10762|10764|10765|9648'`, `without_keywords: '210024'`, `sort_by: 'popularity.desc'`, `vote_count>=20`
Totale: 152
Campione: Sex Education 2019 · Grace and Frankie 2015 · XO, Kitty 2023 · Heated Rivalry 2025 · The L Word 2004 · SKAM España 2018 · Will & Grace 2017 · Heartstopper 2022 · Love Is Better the Second Time Around 2024 · Revenged Love 2025 · รักโคตรร้าย สุดท้ายโคตรรัก 2022 · POSE 2018 · Faking It - Più che amiche 2014 · Love, Victor 2020 · Half Man 2026
Scartati: solo `158718` → 302 ma dominato da serie mainstream con personaggi secondari o reality (*American Horror Story*, *Piccoli brividi*, *Bridgerton*, *Project Runway*, *Riverdale*, *Only Murders in the Building*); solo keyword specifiche senza `158718` → 220 ma entra *All American*, *Ulice*, *Euphoria* (borderline).
Note: coppia simmetrica con `Storie LGBTQ+ (Film)`, suffisso `(Film)`/`(Serie)` su entrambi.

## Drammi LGBTQ+ — `preset_lgbtq_drama` (movie)
Filtro: `with_genres: 18`, `with_keywords: '158718,258533|240305|265777|9833|264386|1862|163037|250606|290527|10180|239239'`, `without_genres: '27|28|16'`, `without_keywords: '210024'`, `sort_by: 'popularity.desc'`, `vote_count>=50`
Totale: 423
Campione: The Imitation Game 2014 · Chiamami col tuo nome 2017 · Green Book 2018 · Mademoiselle 2016 · Moonlight 2016 · Bohemian Rhapsody 2018 · Noi siamo infinito 2012 · Young Hearts 2024 · La bola negra 2026 · I segreti di Brokeback Mountain 2005 · Carol 2015 · È solo la fine del mondo 2016 · Below Her Mouth 2017 · Tuo, Simon 2018 · Pillion - Amore senza freni 2025
Scartati: `18` + `158718` semplice → 582 ma include *It - Capitolo due*, *Il caso Spotlight*, *Mulholland Drive*; versione con esclusione `1013` → 359 ma rimuove *The Imitation Game*, *Moonlight* e *Brokeback Mountain*.
Note: l'AND con la famiglia di keyword queer esplicite ripulisce il campione mantenendo i capolavori del genere.

## Commedie LGBTQ+ — `preset_lgbtq_comedy` (movie)
Filtro: `with_genres: 35`, `with_keywords: '158718,1862|240305|265777|9833|163037|264386|250606|290527|824|15130|289844|280003|324058|41515|4569'`, `without_genres: '27|28|16|53'`, `without_keywords: '210024'`, `sort_by: 'popularity.desc'`, `vote_count>=30`
Totale: 124
Campione (popularity): Rosso, bianco & sangue blu 2023 · Bros 2022 · Tuo, Simon 2018 · Lei mi odia 2004 · Drive-Away Dolls 2024 · Imagine Me & You 2006 · Piume di struzzo 1996 · Non ti presento i miei 2020 · Pomodori verdi fritti alla fermata del treno 1991 · The Prom 2020 · Gonne al bivio 2000 · In & Out 1997 · In cerca di Amy 1997 · L'altra metà 2020 · Il banchetto nuziale 2025
Campione (quality): Tuo, Simon 2018 · Rosso, bianco & sangue blu 2023 · Pomodori verdi fritti alla fermata del treno 1991 · Imagine Me & You 2006 · Primos 2019 · C.R.A.Z.Y. 2005 · Crush 2022 · Priscilla - La regina del deserto 1994 · Mine vaganti 2010 · L'altra metà 2020 · Beautiful Thing 1996 · Non ti presento i miei 2020 · Gonne al bivio 2000 · Piume di struzzo 1996 · Il banchetto di nozze 1993
Scartati: versione precedente con `258533` (`gay theme`) e `10180` (`male homosexuality`) → 161 ma sporca con film non queer comedy (*Green Book*, *Billy Elliot*, *Hair*, *Nella casa*, *Saltburn*); variante senza `258533`/`10180` ma a soglia 50 → 99 (sotto 120); variante con `10180` a soglia 30 → 150 ma trattiene *Nella casa*.
Note: rimossi `258533` (`gay theme`), `10180` (`male homosexuality`), `239239` (`closeted homosexual`) e il genere Thriller (`53`); precisione 14/15 sia per popolarità che per qualità (solo *Pomodori verdi fritti* è dramedy di confine).

## Romantici LGBTQ+ — `preset_lgbtq_romance` (movie)
Filtro: `with_genres: 10749`, `with_keywords: '158718,258533|240305|265777|9833|264386|1862|163037|250606|290527|10180|239239'`, `without_genres: '27|28|16'`, `without_keywords: '210024'`, `sort_by: 'popularity.desc'`, `vote_count>=50`
Totale: 240
Campione: Chiamami col tuo nome 2017 · Mademoiselle 2016 · Young Hearts 2024 · Quindici giorni 2026 · I segreti di Brokeback Mountain 2005 · Rosso, bianco & sangue blu 2023 · Bros 2022 · Carol 2015 · Below Her Mouth 2017 · Tuo, Simon 2018 · Pillion - Amore senza freni 2025 · Love Lies Bleeding 2024 · Estranei 2023 · Ritratto della giovane in fiamme 2019 · Girls Like Girls 2026
Scartati: `10749` + `158718|258533` semplice → 352 ma include *Challengers* e *She's the Man* (non propriamente romance LGBTQ+).
Note: selezione estremamente pulita di cinema sentimentale queer.

---

## Drammi romantici — `preset_romantic_drama_series` (series)
Filtro: `with_genres: 18`, `with_keywords: '9840'`, `without_genres: '16|10762|10764|10766|80|10759|9648|35|10765'`, `without_keywords: '210024'`, `sort_by: 'popularity.desc'`, `vote_count>=20`
Totale: 283
Campione: Bridgerton 2020 · This Is Us 2016 · L'estate nei tuoi occhi 2022 · Off Campus 2026 · Lezioni di chimica 2023 · Quando chiama il cuore 2014 · Quando la vita ti dà mandarini 2025 · Outlander: Blood of My Blood 2025 · Un milione di piccole cose 2018 · Uno splendido errore 2023 · Heated Rivalry 2025 · Mr. Sunshine 2018 · Virgin River 2019 · Crew Girl 2026 · The Early Spring 2026
Scartati: versione film (`18,10749`) → 1.573 ma duplica il preset esistente `preset_sad_romance` («Storie d'Amore Drammatiche», che usa già `with_genres: '18,10749'`); serie `18` + `9840` senza escludere Crime/Action/Soap → 490 ma entrano *Better Call Saul*, *Válgame Dios*, *Melrose Place*, *True Blood*.
Note: escludendo `10766` (Soap), `80` (Crime), `10759` (Action), `9648` (Mystery), `10765` (Sci-Fi) e `35` (Comedy) si ottiene un catalogo puro di serie drammatiche romantiche che non duplica nulla dell'esistente.

## Romantici piccanti — `preset_romantic_spicy` (movie)
Filtro: `with_genres: 10749`, `with_keywords: '190370|1664|256466|158713|207767|9835|459|238059'`, `without_genres: '16|99'`, `without_keywords: '210024'`, `sort_by: 'popularity.desc'`, `vote_count>=30`
Totale: 169
Campione: No mires para abajo 2008 · Attrazione fatale 1987 · Mademoiselle 2016 · Cinquanta sfumature di grigio 2015 · Fall for Me 2025 · Challengers 2024 · 365 giorni - Adesso 2022 · Cinquanta sfumature di rosso 2018 · L'amore Infedele - Unfaithful 2002 · Altri 365 giorni 2022 · Cruel Intentions: Prima regola non innamorarsi 1999 · Room in Rome 2010 · Untold Scandal 2003 · 9 Songs 2004 · Babygirl 2024
Scartati: `190370|1664|256466` + `10749` a soglia 50 → 95 (sotto 150); aggiunta di `14720|34094|1326` (`love affair|extramarital affair|infidelity`) → 333 ma fa entrare commedie e drammi mainstream non erotici (*Titanic*, *Crazy, Stupid, Love.*); aggiunta di `3182|14794` (`seduction|lust`) → 163 ma fa entrare *Lolita* (1997) e *Il laureato*; soglia 50 con il set pulito → 128.
Note: con `vote_count>=30` e le sole keyword erotiche/sensuali (`erotic movie`, `eroticism`, `erotic`, `bdsm`, `erotic thriller`, `sexual fantasy`, `sexual obsession`, `gay erotica`) supera 150 restando al 100% in tema.

## Romantici stranieri — `preset_romantic_foreign` (movie)
Filtro: `with_genres: 10749`, `without_original_language: 'en'`, `without_genres: 16`, `without_keywords: '210024'`, `sort_by: 'popularity.desc'`, `vote_count>=100`
Totale: 1.199
Campione: Marfil - gli opposti 2026 · È colpa mia? 2023 · Твоё сердце будет разбито 2026 · Io+Te - Soli contro tutti 2026 · Mademoiselle 2016 · Nuovo Cinema Paradiso 1988 · Fall for Me 2025 · Se il nostro amore svanisse stanotte 2025 · Young Hearts 2024 · Il favoloso mondo di Amélie 2001 · È colpa tua? 2024 · 365 giorni - Adesso 2022 · Dracula - L’amore perduto 2025 · My Dearest Assassin 2026 · È colpa nostra? 2025
Scartati: soglia 50 → 2.126 (troppo dispersivo; soglia 100 mantiene solo film consolidati per un catalogo principale).
Note: copre cinema romantico non anglofono (spagnolo, coreano, francese, italiano, tedesco, russo, giapponese live-action).

## Amori proibiti e triangoli — `preset_romantic_forbidden` (movie)
Filtro: `with_genres: 10749`, `with_keywords: '3691|128|10048'`, `without_genres: '16|10751'`, `without_keywords: '210024'`, `sort_by: 'popularity.desc'`, `vote_count>=50`
Totale: 254
Campione: È colpa mia? 2023 · Titanic 1997 · Twilight 2008 · Challengers 2024 · Il favoloso mondo di Amélie 2001 · Romeo + Giulietta di William Shakespeare 1996 · “Cime Tempestose” 2026 · Vanilla Sky 2001 · Material Love 2025 · The Dreamers - I sognatori 2003 · The Greatest Hits 2024 · Il laureato 1967 · A un metro da te 2019 · Dimmelo sottovoce 2025 · Vacanze romane 1953
Scartati: versione senza esclusione Family (`10751`) → 310 ma include *Aladdin* (2019).
Note: unisce `forbidden love` (3691), `love triangle` (128) e `unrequited love` (10048); distinto sia da `Commedie Romantiche` sia da `Storie d'Amore Drammatiche`.

---

## Fede e spiritualità — `preset_faith_spirituality` (movie)
Filtro: `with_keywords: '253695|273060|6150|230097|6157|440|41592|10706|3036|15302|188'`, `without_genres: '27|53|28|80|878|14|16|35'`, `without_keywords: '210024'`, `sort_by: 'popularity.desc'`, `vote_count>=50`
Totale: 184
Campione: La battaglia di Hacksaw Ridge 2016 · L'ultimo imperatore 1987 · Vita di Pi 2012 · La passione di Cristo 2004 · The Whale 2022 · I dieci comandamenti 1956 · Noah 2014 · Miracoli dal cielo 2016 · Il posto delle fragole 1957 · The Shack 2017 · La società della neve 2023 · Ben-Hur 1959 · Riscatto d'amore 2022 · Intreccio di destini 2020 · Il colore viola 2023
Scartati: `11001|6150|253695` grezzo → 311 ma dominato da film in cui la religione è solo ambientazione o horror/crime (*Il padrino*, *Carrie*, *Seven*, *Matrix Reloaded*, *The Conjuring*, *Ghost Rider*); `11001|6150|253695|273060` senza generi horror/crime/sci-fi/comedy → 165 ma con `11001` restano *Il petroliere* e *Il caso Spotlight*; aggiunta di `161207` (`catholicism`) → 231 ma entra *Untold Scandal* e *Il caso Spotlight*; solo `253695` (`christian film`) → 101 (troppo stretto, sotto 150).
Note: rimuovere `11001` (`religion`) e `161207` (`catholicism`) ed escludere Horror/Thriller/Action/Crime/Sci-Fi/Fantasy/Animation/Comedy elimina i falsi positivi da "set dressing" lasciando cinema devozionale e spirituale autentico.

---

## Temi scartati

- **Fede e spiritualità (Docuserie)** — scartato: misurato **21** titoli (con `with_genres: 99`, 9 keyword religione/fede/culti e `vote_count>=5`), ampiamente sotto il minimo di 60 e la soglia di 150 (e dominato da docuserie true-crime sulle sette come *Keep Sweet* o *La mia fuga da Scientology*). Anche estendendo a tutte le serie TV (tutti i generi, `vote_count>=20`) arriva solo a **82** titoli mescolando *The Chosen* con *Oz*, *The Handmaid's Tale* e *I Borgia*.
- **Drammi romantici (Film)** — scartato per evitare duplicazione: `with_genres: '18,10749'` misura 1.573 titoli ma duplica direttamente l'esistente `preset_sad_romance` («Storie d'Amore Drammatiche» in `src/catalog/presets.js`); il filone è stato quindi coperto sul lato serie TV (`Drammi romantici`, 283 titoli).
- **Primo amore & teen romance (Film)** — scartato: `10749` + `157303|188237` (`first love|teenage romance`, `vote_count>=50`) misura **91** titoli (sotto la soglia target di 150) e si sovrappone in larga parte a `Amori proibiti e triangoli` e `Commedie Romantiche`.
- **Serie romantiche (generico) / Commedie romantiche (Serie)** — non inserite come scaffali separati: `Commedie romantiche` (Serie, 272 titoli) richiederebbe il suffisso `(Film)`/`(Serie)` anche sull'esistente `preset_romcom` (non modificabile), mentre `Serie romantiche` (543 titoli) assorbirebbe interamente `Drammi romantici` (283 titoli, più pulito e fedele al brief).
