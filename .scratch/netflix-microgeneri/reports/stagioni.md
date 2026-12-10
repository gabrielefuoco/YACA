# Report stagioni — categoria `🎄 Natale & Halloween`

8 cataloghi aggiunti in [stagioni.js](file:///C:/Users/gabri/APP/YACA/src/catalog/presets/stagioni.js), tutti `type: 'movie'` (nessuna coppia film/serie supera la soglia minima, quindi nessun suffisso di medium nel nome).

---

## Film di Natale — `preset_christmas_movies` (movie)
- **Filtro**: `with_keywords: '207317'`, `without_genres: 99`, `without_keywords: '210024'`, `vote_count.gte: 100`
- **Totale**: 434
- **Campione** (popularity): Nightmare Before Christmas 1993 · Il figlio di Babbo Natale 2011 · Piccole donne 2019 · Batman - Il ritorno 1992 · La vita è meravigliosa 1946 · Mamma, ho allagato la casa 2002 · C'è post@ per te 1998 · Il Grinch 2018 · Uno Rosso 2024 · Love Actually - L'amore davvero 2003 · Polar Express 2004 · Hot Frosty - Una magia di Natale 2024 · The Holdovers - Lezioni di vita 2023 · Mamma, ho riperso l'aereo - Mi sono smarrito a New York 1992 · Mamma, ho preso il morbillo 1997
- **Scartati**:
  - `207317` con `vote_count >= 50` (senza esclusione 99/210024) → 746 (con `without_keywords: '210024'` e `without_genres: 99` → 742): porta dentro troppi film TV minori da 50-99 voti; soglia 100 mantiene 434 titoli ben curati.
  - Aggiunta di `1991|260365` (`santa claus`, `christmas eve`) → 767 a `>= 50`, ma trascina film come *58 minuti per morire - Die Harder* (solo ambientazione alla vigilia).
- **Note**: Esclusi documentari (`99`) e anime (`210024`, che includerebbe *Tokyo Godfathers* e *La scomparsa di Haruhi Suzumiya*). Qualche classico natalizio "di ambientazione" (*Piccole donne*, *Batman - Il ritorno*) resta in coda alta per popolarità, ma l'insieme è solido.

## Commedie di Natale — `preset_christmas_comedies` (movie)
- **Filtro**: `with_genres: 35`, `with_keywords: '207317'`, `without_keywords: '210024'`, `vote_count.gte: 50`
- **Totale**: 415
- **Campione** (popularity): Il figlio di Babbo Natale 2011 · Mamma, ho allagato la casa 2002 · C'è post@ per te 1998 · Il Grinch 2018 · Uno Rosso 2024 · Love Actually - L'amore davvero 2003 · Hot Frosty - Una magia di Natale 2024 · The Holdovers - Lezioni di vita 2023 · Mamma, ho riperso l'aereo - Mi sono smarrito a New York 1992 · Mamma, ho preso il morbillo 1997 · L'amore non va in vacanza 2006 · Oh. What. Fun. 2025 · Una promessa è una promessa 1996 · Una notte violenta e silenziosa 2022 · Una poltrona per due 1983
- **Scartati**: Nessuna variazione necessaria; già `35` + `207317` produce 415 titoli centrati.

## Romantici di Natale — `preset_christmas_romance` (movie)
- **Filtro**: `with_genres: 10749`, `without_genres: '16|27'`, `with_keywords: '207317|272698'`, `without_keywords: '210024'`, `vote_count.gte: 50`
- **Totale**: 293
- **Campione** (popularity): Piccole donne 2019 · C'è post@ per te 1998 · Love Actually - L'amore davvero 2003 · Hot Frosty - Una magia di Natale 2024 · L'amore non va in vacanza 2006 · Carol 2015 · La neve nel cuore 2005 · Jingle Bell Heist - Rapina a Natale 2025 · L'appartamento 1960 · Un amore tutto suo 1995 · Nei panni di una principessa 2018 · Piccole donne 1994 · The Family Man 2000 · Just Friends - Solo amici 2005 · Buon Natal-ex! 2025
- **Scartati**:
  - Solo keyword `272698` (`christmas romance`, `vote_count >= 50`) → 16 titoli (< 60); anche con `284235` (`holiday romance`, `vote_count >= 20`) → 48 titoli (< 60, e include *La collezionista* 1967 / *Tempo d'estate* 1955 per via di "holiday" = vacanza).
  - `207317` AND `9840` (`romance` keyword, `vote_count >= 50`) → 17 titoli (< 60, include *Silent Night, Deadly Night* 2025).
  - `with_genres: '35,10749'` (solo commedie romantiche) → 166 titoli, ma taglia fuori drammi romantici importanti come *Carol* e *Piccole donne* e aumenta la sovrapposizione con *Commedie di Natale*.
- **Note**: Esclusi `16` (Animation) e `27` (Horror) per evitare intrusi come *La bella e la bestia - Un magico Natale* nei romantici live-action.

## Natale in famiglia — `preset_christmas_family` (movie)
- **Filtro**: `with_genres: '10751|16'`, `without_genres: '18|27|10749|53|80'`, `with_keywords: '207317'`, `without_keywords: '210024'`, `vote_count.gte: 50`, `vote_average.gte: 5.5`
- **Totale**: 169
- **Campione** (popularity): Nightmare Before Christmas 1993 · Il Grinch 2018 · Polar Express 2004 · Mamma, ho riperso l'aereo - Mi sono smarrito a New York 1992 · Una promessa è una promessa 1996 · Le 5 leggende 2012 · Klaus - I segreti del Natale 2019 · Il Grinch 2000 · Conciati per le feste 2006 · Diario di una schiappa a Natale - Si salvi chi può! 2023 · Il coniglietto di velluto 2023 · Frozen - Le avventure di Olaf 2017 · Canto di Natale di Topolino 1983 · Lo schiaccianoci e i quattro regni 2018 · Barbie e lo Schiaccianoci 2001
- **Scartati**:
  - Versione precedente `Natale per i più piccoli` (`10751|16`, `without_genres: 27`, senza floor voto) → 285 titoli, ma includeva *La vita è meravigliosa* (dramma adulto sul suicidio) e seguiti scadenti da 4.5–5.3 (*Mamma, ho allagato la casa*, *Mamma, ho preso il morbillo*). Anche stringendo con `without_genres: '18|27|10749'` (192 titoli) restano in testa *Nightmare Before Christmas* e *Mamma, ho perso l'aereo*, adatti a un pubblico famiglia ma non a una promessa specifica «0-5 / più piccoli» (per i piccolissimi esiste già `Piccolissimi (0-3)`).
  - Solo `16` (`without_keywords: '210024'`) → 108 titoli (< 150) e comunque aperto da *Nightmare Before Christmas*.
  - Solo `10751` senza `16` → 177 titoli (escluderebbe *Klaus*, *Polar Express*, *Il figlio di Babbo Natale*, *Frozen - Le avventure di Olaf*).
- **Note**: Rinominato in *Natale in famiglia* (era `preset_christmas_kids`) ed esclusi `18|27|10749|53|80` + soglia `vote_average >= 5.5`: elimina *La vita è meravigliosa* e i sequel minori mantenendo 169 titoli puliti per tutta la famiglia.

## Horror di Natale — `preset_christmas_horror` (movie)
- **Filtro**: `with_genres: 27`, `with_keywords: '207317|186466|175388'`, `without_keywords: '210024'`, `vote_count.gte: 50`
- **Totale**: 73
- **Campione** (popularity): Terrifier 3 2024 · Gremlins 1984 · The Lodge 2020 · Silent Night, Deadly Night 2025 · The Mothman Prophecies - Voci dall'ombra 2002 · Krampus - Natale non è Sempre Natale 2015 · Black Christmas 2019 · Better Watch Out 2017 · Silent Night 2021 · Trasporto eccezionale - Un racconto di Natale 2010 · Relic 2020 · Black Christmas - Un Natale rosso sangue 1974 · Il giorno della bestia 1995 · -2 Livello del terrore 2007 · Christmas Evil - Un Natale macchiato di sangue 1980
- **Scartati**:
  - Aggiunta di `323756` (`holiday horror`) → 116 titoli, ma importa tutta la saga *Halloween*, *Thanksgiving*, *Heart Eyes* (San Valentino), inquinando il tema natalizio.
  - Solo `207317` + `27` senza `186466|175388` → 70 titoli (perde *Black Christmas* 2019 e altri 2 titoli).

## Halloween horror — `preset_halloween_horror` (movie)
- **Filtro**: `with_genres: 27`, `without_genres: '10751|16'`, `with_keywords: '3335'`, `without_keywords: '210024'`, `vote_count.gte: 50`
- **Totale**: 305
- **Campione** (popularity): La bambola assassina 1988 · L'evocazione - The Conjuring 2013 · Halloween - La notte delle streghe 1978 · Oltre i confini del male: Insidious 2 2013 · Venerdì 13 1980 · Scream 7 2026 · The Conjuring - Il caso Enfield 2016 · L'esorcista 1973 · La cosa 1982 · Scream 6 2023 · Psyco 1960 · The Blair Witch Project - Il mistero della strega di Blair 1999 · The Conjuring: Il rito finale 2025 · Frankenstein 2025 · Il mistero di Sleepy Hollow 1999
- **Scartati**: `3335` + `27` senza `without_genres: '10751|16'` → 338 titoli, ma metteva *Coraline* al #1 dell'horror di Halloween; escludere `10751|16` separa nettamente l'horror per adulti dal catalogo famiglie.

## Commedie di Halloween — `preset_halloween_comedies` (movie)
- **Filtro**: `with_genres: 35`, `with_keywords: '3335'`, `without_keywords: '210024'`, `vote_count.gte: 50`
- **Totale**: 167
- **Campione** (popularity): Amori & incantesimi 2 2026 · Amori & incantesimi 1998 · Hotel Transylvania 2012 · Hocus Pocus 1993 · Ghostbusters - Minaccia glaciale 2024 · Monster House 2006 · Beetlejuice Beetlejuice 2024 · Hotel Transylvania 3 - Una vacanza mostruosa 2018 · Beetlejuice - Spiritello porcello 1988 · La casa dei fantasmi 2003 · Hocus Pocus 2 2022 · Hotel Transylvania 2 2015 · Night of the Zoopocalypse 2025 · Scary Movie 3 - Una risata vi seppellirà 2003 · Dark Shadows 2012

## Halloween per famiglie — `preset_halloween_family` (movie)
- **Filtro**: `with_genres: 10751`, `with_keywords: '3335'`, `without_keywords: '210024'`, `vote_count.gte: 50`
- **Totale**: 100
- **Campione** (popularity): Nightmare Before Christmas 1993 · Coraline e la porta magica 2009 · Hotel Transylvania 2012 · Hocus Pocus 1993 · E.T. l'extra-terrestre 1982 · Monster House 2006 · Hotel Transylvania 3 - Una vacanza mostruosa 2018 · La casa dei fantasmi 2003 · Hotel Transylvania 2 2015 · Night of the Zoopocalypse 2025 · Piccoli Brividi 2 - I fantasmi di Halloween 2018 · La famiglia Addams 2019 · Muppets Haunted Mansion: La casa stregata 2021 · Wallace & Gromit - La maledizione del coniglio mannaro 2005 · Casper 1995
- **Scartati**: `with_genres: '10751|16'` → 116 titoli, ma portava dentro *Batman: The Long Halloween, Part One/Two* (animazione PG-13 crime/noir) e *9* (sci-fi post-apocalittico), estranei al catalogo famiglie. Con solo `10751` restano comunque *Nightmare Before Christmas*, *Coraline*, *Hotel Transylvania*, *Monster House*, *Wallace & Gromit*, *ParaNorman* e tutti i *Scooby-Doo* di Halloween.

---

## Temi scartati

- **Film di Halloween (generale)** (`3335`, `without_genres: 99`, `without_keywords: '210024'`, `vote_count >= 100`) → **400 titoli** (448 a `vote_count >= 50`). Scartato su revisione: senza filtro di genere, la keyword `halloween` collassa quasi interamente sull'horror (*La bambola assassina*, *The Conjuring*, *Halloween*, *Venerdì 13*, *Scream*, *L'esorcista*, *La cosa*, *Psyco*), duplicando le prime righe di *Halloween horror*. I tre filoni *Halloween horror* + *Commedie di Halloween* + *Halloween per famiglie* coprono il tema senza ridondanza.
- **Natale in serie TV** (`207317`, `without_keywords: '210024'`, `vote_count >= 20`) → **26 titoli** (anche allargando a `1991|260365|65` sale a 30 con intrusioni tipo *Benidorm*; anche senza alcun filtro voti arriva solo a 42 titoli su TMDB). Sotto la soglia minima di 60 titoli reali.
- **Halloween in serie TV** (`3335`, `without_keywords: '210024'`, `vote_count >= 20`) → **53 titoli** (anche aggiungendo `9694|232795|318653|182794` resta a 53). Sotto la soglia minima di 60 con lo standard `vote_count >= 20`; abbassando a `vote_count >= 10` arriverebbe a 63 titoli, ma raschiando show di cucina/nicchia da 10-15 voti e sovrapponendosi in gran parte a `Serie Horror & Soprannaturali`.
- **Capodanno** (`613` `new year's eve`, `vote_count >= 50`) → **90 titoli** (96 con `252123|5632`). Campione imbarazzante: *The Substance*, *Il padrino - Parte II*, *Forrest Gump*, *Anora*, *Insonnia d'amore*, *Sex and the City*, *Viale del tramonto*, *Harry, ti presento Sally...*, *Snowpiercer* — quasi solo film che contengono una singola scena ambientata a Capodanno, non film sul Capodanno.
- **San Valentino** (`160404` `valentine's day`, `vote_count >= 50`) → **37 titoli** (anche allargando a `160404|251912|366924` con `vote_count >= 20` resta a **47 titoli** < 60). Inoltre il campione è quasi interamente composto da romance generici (*Le pagine della nostra vita*, *Io prima di te*, *La La Land*, *Pretty Woman*, *Notting Hill*).
- **Thanksgiving** (`4543`, `vote_count >= 50`) → **45 titoli** (< 60), e quasi tutti con una sola scena di cena (*Scent of a Woman*, *La febbre dell'oro*, *Tower Heist*).
- **Drammi di Natale** (`207317` + `18`, `without_genres: '35|27|16'`, `vote_count >= 50`) → **114 titoli**, ma il campione pesca falsi positivi di ambientazione non natalizia (*Boiling Point*, *Submergence*, *Conviction*, *Wake in Fright*).
- **Azione & Thriller di Natale** (`207317` + `28|53`, `vote_count >= 50`) → **66 titoli**, campione rumoroso (*L'intruso*, *Boiling Point*, *Storia di Maria*, *Invasion U.S.A.*, *Submergence*).
