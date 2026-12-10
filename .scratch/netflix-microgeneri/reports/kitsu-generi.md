# Tassonomia Generi Anime: Mapping Kitsu → TMDB Keywords

Mappatura completa dei **62 generi Kitsu** (`https://kitsu.io/api/edge/genres`) su keyword TMDB verificate in `keywords.json`, misurata sul motore reale YACA (`compileQuery` + `duckDbStore` con `catalog.duckdb` / `anime_mappings`, filtro base `with_original_language: "ja"`, `with_genres: 16`, `adult = false`).

## Contesto e regole di misura
- **Universo misurato**: `1.046` serie (`vote_count >= 50`), `1.870` serie (`vote_count >= 20`), `715` film (`vote_count >= 50`) su `ja + genere 16` nel motore reale.
- **Limiti strutturali TMDB**: la tabella `tv` non ha i generi Horror, Thriller, Romance, War, né Sci-Fi e Fantasy separati (`10765` è "Sci-Fi & Fantasy" unito). Ogni separazione avviene esclusivamente per keyword.
- **Soglie**: minimo **60 titoli** per scaffale (target **150+**). Ogni genere è stato misurato sia a `vote_count >= 50` (serie e film) sia a `vote_count >= 20` (soglia serie di YACA in `brief.md`), riportando sempre conteggio *include-only* → *include+exclude* (delta).
- **Keyword contenitore vietate in inclusione**: `anime` (`210024`), `japan` (`233`), `school` (`10873`), `comedy` (`322268`), `love` (`9673`).

## Copertura dei preset anime esistenti in YACA

| Preset YACA | Tipo | Generi Kitsu già coperti / sovrapposti |
|---|---|---|
| `preset_pop_anime` | series | Catalogo generale anime (`vote_count >= 100`) |
| `preset_anime_action` | series | **Action**, **Adventure** (via genere `16,10759` Action & Adventure) |
| `preset_anime_shonen` | series | **Martial Arts** (`779`), **Super Power** (`33637`), **Action** (battle shōnen) |
| `preset_anime_seinen` | series | **Mature** (target adulto `195668`) |
| `preset_anime_shoujo` | series | **Romance** (sottoinsieme shōjo `206437`) |
| `preset_anime_slice_of_life` | series | **Slice of Life** (`9914`, senza `10759|80` e `6075`) |
| `preset_anime_mecha` | series | **Mecha** (`10046`) |
| `preset_anime_isekai` | series | **Isekai** (`237451`, più fantasy isekai) |
| `preset_anime_dark` | series | **Psychological** (`272553`), **Gore** / **Tragedy** (toni dark fantasy/psicologici) |
| `preset_anime_sports` | series | **Sports** (`6075`, `vote_count >= 15`) |
| `preset_anime_comedy` | series | **Comedy** (`16,35` senza `18,10759`) |
| `preset_anime_drama` | series | **Drama** (`16,18` senza `35,10759`, `vote_count >= 30`) |
| `preset_anime_classic` | series | Filtro decennio '80/'90 (non genere) |
| `preset_anime_00s` | series | Filtro decennio '00 (non genere) |
| `preset_anime_movies_top` | movie | Top film anime (`vote_count >= 200`) |
| `preset_anime_movies_romance` | movie | **Romance** (lato film: genere `16,10749` senza `28|10752`) |
| `preset_anime_kids_series` / `_movies` | series/movie | **Kids** (target demografico `10762`/`10751`) |
| `preset_ghibli` | movie | Studio Ghibli (non genere) |
| `preset_donghua` | series | Animazione cinese (`lang: zh`, non anime giapponese) |

---

## Schede per genere Kitsu (62/62)

### Action (Kitsu #1 · categoria: Elements)
- **Verdetto**: `duplicate of preset_anime_action`
- **Include**: 14643 `battle`, 14955 `fighting`, 1721 `fight`, 18543 `combat`, 12371 `gunfight`, 1400 `swordplay`, 779 `martial arts`, 156159 `martial arts tournament`, 188955 `hand to hand combat`
- **Exclude**: 198385 `hentai` (Contenuto pornografico esplicito (hentai) fuori target); 155477 `softcore` (Contenuto softcore non pertinente allo scaffale); 256466 `erotic` (Contenuto erotico non pertinente allo scaffale); 195669 `ecchi` (Fanservice/ecchi escluso per mantenere pulito il campione); 9755 `parody` (Parodie escluse per non mescolare titoli comici/satirici in generi seri); 194008 `edited from tv series` (Montaggi cinematografici da serie TV (recap) esclusi per evitare duplicati); 12197 `compilation` (Compilation/riassunti esclusi); 274909 `recap` (Episodi o film recap esclusi); 15285 `spin off` (Spin-off esclusi per privilegiare le serie principali)
- **Totali misurati** (include-only → include+exclude, delta):
  - Serie `vote_count >= 50`: **148 → 111** (-37)
  - Serie `vote_count >= 20`: **210 → 162** (-48)
  - Film `vote_count >= 50`: **78 → 76** (-2)
- **Campione Serie (top 15)**: One Piece (1999) · Demon Slayer: Kimetsu no Yaiba (2019) · My Hero Academia (2016) · Naruto Shippuden (2007) · Jujutsu Kaisen (2020) · Hunter x Hunter (2011) · Solo Leveling (2024) · Naruto (2002) · InuYasha (2000) · Dragon Ball Z (1989) · Chainsaw Man (2022) · Black Clover (2017) · Le bizzarre avventure di JoJo (2012) · Frieren - Oltre la Fine del Viaggio (2023) · Bleach (2004)
- **Campione Film (top 10)**: Princess Mononoke (1997) · Demon Slayer - Il treno Mugen (2020) · Jujutsu Kaisen 0 - Il film (2021) · Dragon Ball Super - Broly (2018) · My Hero Academia: Heroes Rising (2019) · Dragon Ball Super - Super Hero (2022) · Evangelion: 3.0+1.0 Thrice Upon A Time (2021) · My Hero Academia: The Movie - Two Heroes (2018) · The Last: Naruto the Movie (2014) · Sword Art Online: Ordinal Scale (2017)
- **Analisi**: Mappato su keyword di combattimento/azione reali evitando 'action' generica (322496, solo 3 TV) e 'super power' (33637, che sporca i film con Totoro). In YACA le serie sono già coperte da preset_anime_action (genere 16,10759) e preset_anime_shonen.

### Adventure (Kitsu #2 · categoria: Elements)
- **Verdetto**: `duplicate of preset_anime_action`
- **Include**: 322942 `adventure`, 175428 `adventurer`, 207372 `quest`, 189092 `journey`, 9935 `travel`
- **Exclude**: 198385 `hentai` (Contenuto pornografico esplicito (hentai) fuori target); 155477 `softcore` (Contenuto softcore non pertinente allo scaffale); 256466 `erotic` (Contenuto erotico non pertinente allo scaffale); 195669 `ecchi` (Fanservice/ecchi escluso per mantenere pulito il campione); 9755 `parody` (Parodie escluse per non mescolare titoli comici/satirici in generi seri); 194008 `edited from tv series` (Montaggi cinematografici da serie TV (recap) esclusi per evitare duplicati); 12197 `compilation` (Compilation/riassunti esclusi); 274909 `recap` (Episodi o film recap esclusi); 15285 `spin off` (Spin-off esclusi per privilegiare le serie principali)
- **Totali misurati** (include-only → include+exclude, delta):
  - Serie `vote_count >= 50`: **159 → 140** (-19)
  - Serie `vote_count >= 20`: **191 → 165** (-26)
  - Film `vote_count >= 50`: **73 → 69** (-4)
- **Campione Serie (top 15)**: One Piece (1999) · Naruto Shippuden (2007) · Fullmetal Alchemist: Brotherhood (2009) · Hunter x Hunter (2011) · Naruto (2002) · InuYasha (2000) · Dragon Ball Z (1989) · Black Clover (2017) · Le bizzarre avventure di JoJo (2012) · Frieren - Oltre la Fine del Viaggio (2023) · Bleach (2004) · The Rising of the Shield Hero (2019) · Dragon Ball Super (2015) · Dororo (2019) · Banana Fish (2018)
- **Campione Film (top 10)**: Il castello errante di Howl (2004) · Princess Mononoke (1997) · Il castello nel cielo (1986) · Dragon Ball Super - Broly (2018) · Nausicaä della Valle del vento (1984) · Kiki - Consegne a domicilio (1989) · Porco Rosso (1992) · Ponyo sulla scogliera (2008) · Suzume (2022) · The Boy and the Beast (2015)
- **Analisi**: Forte copertura su TMDB grazie a 'adventure' (322942), ma in TMDB TV il genere 10759 è 'Action & Adventure' combinato: in YACA si sovrappone a preset_anime_action e preset_anime_isekai.

### Comedy (Kitsu #3 · categoria: Elements)
- **Verdetto**: `duplicate of preset_anime_comedy`
- **Include**: 9253 `slapstick comedy`, 10123 `dark comedy`, 9799 `romcom`, 294012 `love comedy`, 155722 `teen comedy`, 210605 `workplace comedy`, 4553 `black humor`, 210710 `absurdist`, 345821 `surreal comedy`
- **Exclude**: 198385 `hentai` (Contenuto pornografico esplicito (hentai) fuori target); 155477 `softcore` (Contenuto softcore non pertinente allo scaffale); 256466 `erotic` (Contenuto erotico non pertinente allo scaffale); 195669 `ecchi` (Fanservice/ecchi escluso per mantenere pulito il campione); 194008 `edited from tv series` (Montaggi cinematografici da serie TV (recap) esclusi per evitare duplicati); 12197 `compilation` (Compilation/riassunti esclusi); 274909 `recap` (Episodi o film recap esclusi); 15285 `spin off` (Spin-off esclusi per privilegiare le serie principali)
- **Totali misurati** (include-only → include+exclude, delta):
  - Serie `vote_count >= 50`: **96 → 74** (-22)
  - Serie `vote_count >= 20`: **156 → 120** (-36)
  - Film `vote_count >= 50`: **4 → 4** (0)
- **Campione Serie (top 15)**: Ranma ½ (1989) · Konosuba! - This Wonderful World (2016) · Horimiya (2021) · DAN DA DAN (2024) · Kaguya-sama: Love is War (2019) · Rent-a-Girlfriend (2020) · Maid-sama! - La doppia vita di Misaki (2010) · Don't Toy with Me, Miss Nagatoro (2021) · Toradora! (2008) · My Love Story!! (2015) · Teasing Master Takagi-san (2018) · My Little Monster (2012) · Kiss Him, Not Me (2016) · Nisekoi (2014) · Angel Beats! (2010)
- **Campione Film (top 4)**: Teasing Master Takagi-san: The Movie (2022) · Kaguya-sama: Love Is War -The First Kiss That Never Ends- (2022) · Dead Leaves (2004) · JUNK HEAD (2021)
- **Analisi**: Evitata la keyword contenitore 'comedy' (322268); mappati solo sottogeneri comici specifici. In YACA esiste già preset_anime_comedy (genere 16,35 senza 18,10759).

### Drama (Kitsu #4 · categoria: Elements)
- **Verdetto**: `duplicate of preset_anime_drama`
- **Include**: 10614 `tragedy`, 190142 `angst`, 311315 `dramatic`, 309029 `psychological drama`, 193400 `teen drama`, 325835 `melodramatic`, 304976 `romantic drama`
- **Exclude**: 198385 `hentai` (Contenuto pornografico esplicito (hentai) fuori target); 155477 `softcore` (Contenuto softcore non pertinente allo scaffale); 256466 `erotic` (Contenuto erotico non pertinente allo scaffale); 195669 `ecchi` (Fanservice/ecchi escluso per mantenere pulito il campione); 9755 `parody` (Parodie escluse per non mescolare titoli comici/satirici in generi seri); 194008 `edited from tv series` (Montaggi cinematografici da serie TV (recap) esclusi per evitare duplicati); 12197 `compilation` (Compilation/riassunti esclusi); 274909 `recap` (Episodi o film recap esclusi); 15285 `spin off` (Spin-off esclusi per privilegiare le serie principali)
- **Totali misurati** (include-only → include+exclude, delta):
  - Serie `vote_count >= 50`: **96 → 84** (-12)
  - Serie `vote_count >= 20`: **131 → 114** (-17)
  - Film `vote_count >= 50`: **29 → 24** (-5)
- **Campione Serie (top 15)**: L'attacco dei giganti (2013) · Demon Slayer: Kimetsu no Yaiba (2019) · Jujutsu Kaisen (2020) · Hunter x Hunter (2011) · Naruto (2002) · Chainsaw Man (2022) · Cowboy Bebop (1998) · Dororo (2019) · Bugie d'aprile (2014) · Erased (2016) · Tokyo Ghoul (2014) · Banana Fish (2018) · Violet Evergarden (2018) · Kiseiju - L'ospite indesiderato (2014) · Steins;Gate (2011)
- **Campione Film (top 10)**: Your Name. (2016) · Perfect Blue (1998) · Demon Slayer - Il treno Mugen (2020) · Chainsaw Man: La storia di Reze (2025) · Voglio mangiare il tuo pancreas (2018) · Jujutsu Kaisen 0 - Il film (2021) · La ragazza che saltava nel tempo (2006) · Maquia - Adorniamo il mattino degli addii con i fiori promessi (2018) · Rascal Does Not Dream of a Dreaming Girl (2019) · Evangelion: 2.22 You Can (Not) Advance (2009)
- **Analisi**: Evitata 'drama' generica (316421, 0 anime). Le keyword drammatiche pescano molti battle shōnen (AoT, Demon Slayer, JJK); in YACA esiste già preset_anime_drama (genere 16,18 senza 35,10759).

### Sci-Fi (Kitsu #5 · categoria: n/a)
- **Verdetto**: `shelf`
- **Include**: 12190 `cyberpunk`, 9882 `space`, 161176 `space opera`, 3801 `space travel`, 3388 `space colony`, 2902 `space battle`, 196483 `space pirate`, 252634 `outer space`, 252937 `spaceship`, 14909 `alien invasion`, 310 `artificial intelligence (a.i.)`, 803 `android`, 679 `cyborg`, 298591 `military sci-fi`, 384393 `sci fi`, 9685 `futuristic`, 2964 `future`, 209853 `cybercrime`, 10046 `mecha`
- **Exclude**: 198385 `hentai` (Contenuto pornografico esplicito (hentai) fuori target); 155477 `softcore` (Contenuto softcore non pertinente allo scaffale); 256466 `erotic` (Contenuto erotico non pertinente allo scaffale); 195669 `ecchi` (Fanservice/ecchi escluso per mantenere pulito il campione); 9755 `parody` (Parodie escluse per non mescolare titoli comici/satirici in generi seri); 194008 `edited from tv series` (Montaggi cinematografici da serie TV (recap) esclusi per evitare duplicati); 12197 `compilation` (Compilation/riassunti esclusi); 274909 `recap` (Episodi o film recap esclusi); 15285 `spin off` (Spin-off esclusi per privilegiare le serie principali)
- **Totali misurati** (include-only → include+exclude, delta):
  - Serie `vote_count >= 50`: **119 → 100** (-19)
  - Serie `vote_count >= 20`: **208 → 181** (-27)
  - Film `vote_count >= 50`: **105 → 88** (-17)
- **Campione Serie (top 15)**: Neon Genesis Evangelion (1995) · Dragon Ball Z (1989) · DARLING in the FRANXX (2018) · Cowboy Bebop (1998) · Dragon Ball Super (2015) · Sword Art Online (2012) · Code Geass: Lelouch of the Rebellion (2006) · Made in Abyss (2017) · Serial Experiments Lain (1998) · Sfondamento dei cieli Gurren Lagann (2007) · Zoids (1999) · Dragon Ball GT (1996) · Ghost in the Shell: Stand Alone Complex (2002) · Mazinga Z (1972) · Una porta socchiusa ai confini del sole (1994)
- **Campione Film (top 10)**: Neon Genesis Evangelion: The End of Evangelion (1997) · Akira (1988) · Dragon Ball Super - Broly (2018) · Ghost in the Shell (1995) · Nausicaä della Valle del vento (1984) · Dragon Ball Super - Super Hero (2022) · Evangelion: 3.0+1.0 Thrice Upon A Time (2021) · Evangelion: 2.22 You Can (Not) Advance (2009) · Vampire Hunter D - Bloodlust (2001) · Evangelion: 1.11 You Are (Not) Alone (2007)
- **Analisi**: TMDB TV unifica Sci-Fi e Fantasy nel genere 10765, quindi la fantascienza va isolata via keyword. Escluse 'steampunk' (10028), 'time travel' (4379), 'virtual reality' (4563) e 'dystopia' (4565) perché contaminano il campione con fantasy/romance (Your Name, Howl, AoT, HxH). Include 'mecha' (10046, che ha però preset_anime_mecha dedicato).

### Space (Kitsu #6 · categoria: Setting)
- **Verdetto**: `skip`
- **Include**: 9882 `space`, 3801 `space travel`, 161176 `space opera`, 3388 `space colony`, 2902 `space battle`, 196483 `space pirate`, 252634 `outer space`, 252937 `spaceship`
- **Exclude**: 198385 `hentai` (Contenuto pornografico esplicito (hentai) fuori target); 155477 `softcore` (Contenuto softcore non pertinente allo scaffale); 256466 `erotic` (Contenuto erotico non pertinente allo scaffale); 9755 `parody` (Parodie escluse per non mescolare titoli comici/satirici in generi seri); 194008 `edited from tv series` (Montaggi cinematografici da serie TV (recap) esclusi per evitare duplicati); 12197 `compilation` (Compilation/riassunti esclusi); 274909 `recap` (Episodi o film recap esclusi); 15285 `spin off` (Spin-off esclusi per privilegiare le serie principali)
- **Totali misurati** (include-only → include+exclude, delta):
  - Serie `vote_count >= 50`: **29 → 26** (-3)
  - Serie `vote_count >= 20`: **45 → 41** (-4)
  - Film `vote_count >= 50`: **19 → 17** (-2)
- **Campione Serie (top 15)**: Cowboy Bebop (1998) · Dragon Ball Super (2015) · Sfondamento dei cieli Gurren Lagann (2007) · Dragon Ball GT (1996) · Space Adventure Cobra (1982) · Dragonaut: The Resonance (2007) · Edens Zero (2021) · Legend of the Galactic Heroes (1988) · Capitan Futuro (1978) · Mobile Suit Gundam Wing (1995) · Astra Lost in Space (2019) · Aldnoah.Zero (2014) · Knights of Sidonia (2014) · Planetes (2003) · Mobile Suit Gundam (1979)
- **Campione Film (top 10)**: Dragon Ball Super - Broly (2018) · Memories (1995) · Dragon Ball Z - Il Super Saiyan della leggenda (1993) · Dragon Ball Z - La minaccia del demone malvagio (1993) · Sailor Moon S: The Movie - Il cristallo del cuore (1994) · Mobile Suit Gundam Hathaway (2021) · Doraemon: Il film - Nobita e le cronache dell'esplorazione della Luna (2019) · Mobile Suit Gundam: Il contrattacco di Char (1988) · Le Ali di Honneamise (1987) · Mobile Suit Gundam: The Origin I - Blue-Eyed Casval (2015)
- **Analisi**: Campione pulito (Cowboy Bebop, Gurren Lagann, Legend of the Galactic Heroes, Planetes, Gundam), ma sotto la soglia minima di 60 titoli per singolo medium.

### Mystery (Kitsu #7 · categoria: Elements)
- **Verdetto**: `shelf`
- **Include**: 316332 `mystery`, 703 `detective`, 207046 `murder mystery`, 5340 `investigation`, 258549 `psychological mystery`, 158927 `police investigation`, 189402 `crime investigation`
- **Exclude**: 198385 `hentai` (Contenuto pornografico esplicito (hentai) fuori target); 155477 `softcore` (Contenuto softcore non pertinente allo scaffale); 256466 `erotic` (Contenuto erotico non pertinente allo scaffale); 195669 `ecchi` (Fanservice/ecchi escluso per mantenere pulito il campione); 9755 `parody` (Parodie escluse per non mescolare titoli comici/satirici in generi seri); 194008 `edited from tv series` (Montaggi cinematografici da serie TV (recap) esclusi per evitare duplicati); 12197 `compilation` (Compilation/riassunti esclusi); 274909 `recap` (Episodi o film recap esclusi); 15285 `spin off` (Spin-off esclusi per privilegiare le serie principali)
- **Totali misurati** (include-only → include+exclude, delta):
  - Serie `vote_count >= 50`: **48 → 44** (-4)
  - Serie `vote_count >= 20`: **75 → 68** (-7)
  - Film `vote_count >= 50`: **38 → 36** (-2)
- **Campione Serie (top 15)**: L'attacco dei giganti (2013) · Death Note (2006) · Erased (2016) · Tokyo Ghoul (2014) · Kiseiju - L'ospite indesiderato (2014) · Il monologo della Speziale (2023) · Detective Conan (1996) · Bungou Stray Dogs (2016) · Ghost in the Shell: Stand Alone Complex (2002) · Hyouka (2012) · Moriarty the Patriot (2020) · Hell Girl (2005) · Terror in Resonance - L’eco del terrore (2014) · Paranoia Agent (2004) · Psycho-Pass (2012)
- **Campione Film (top 10)**: Detective Conan - Il fantasma di Baker Street (2002) · Detective Conan - Fino alla fine del tempo (1997) · Lupin III - The First (2019) · Detective Conan - Solo nei suoi occhi (2000) · Detective Conan - Trappola di cristallo (2001) · Detective Conan - L'ultimo mago del secolo (1999) · Black Butler: Book of Murder (2014) · Detective Conan - L'asso di picche (1998) · Psycho-Pass 3: Primo Ispettore (2020) · Detective Conan - ...e le stelle stanno a guardare (2009)
- **Analisi**: Buon campione investigativo/mistero (Death Note, Erased, Speziale, Detective Conan, Hyouka, Paranoia Agent, Psycho-Pass); supera 60 titoli TV solo a soglia vote_count>=20 (e include AoT per tag secondario 'mystery').

### Magic (Kitsu #8 · categoria: Elements)
- **Verdetto**: `shelf`
- **Include**: 2343 `magic`, 292887 `magical girl`, 291549 `magic school`, 616 `witch`, 177912 `wizard`, 15252 `magical object`, 195269 `magical creature`
- **Exclude**: 198385 `hentai` (Contenuto pornografico esplicito (hentai) fuori target); 155477 `softcore` (Contenuto softcore non pertinente allo scaffale); 256466 `erotic` (Contenuto erotico non pertinente allo scaffale); 195669 `ecchi` (Fanservice/ecchi escluso per mantenere pulito il campione); 9755 `parody` (Parodie escluse per non mescolare titoli comici/satirici in generi seri); 194008 `edited from tv series` (Montaggi cinematografici da serie TV (recap) esclusi per evitare duplicati); 12197 `compilation` (Compilation/riassunti esclusi); 274909 `recap` (Episodi o film recap esclusi); 15285 `spin off` (Spin-off esclusi per privilegiare le serie principali); 237451 `isekai` (Isekai escluso per evitare sovrapposizione con preset_anime_isekai)
- **Totali misurati** (include-only → include+exclude, delta):
  - Serie `vote_count >= 50`: **214 → 114** (-100)
  - Serie `vote_count >= 20`: **334 → 194** (-140)
  - Film `vote_count >= 50`: **67 → 52** (-15)
- **Campione Serie (top 15)**: Demon Slayer: Kimetsu no Yaiba (2019) · Solo Leveling (2024) · Black Clover (2017) · Le bizzarre avventure di JoJo (2012) · Frieren - Oltre la Fine del Viaggio (2023) · Kamisama Kiss (2012) · Pesca la tua carta Sakura (1998) · Overlord (2015) · Sailor Moon (1992) · The Misfit of Demon King Academy (2020) · Yu-Gi-Oh-Duel Monsters (2000) · Miss Kobayashi's Dragon Maid (2017) · Akashic Records of Bastard Magical Instructor (2017) · Charlotte (2015) · Dragon Ball DAIMA (2024)
- **Campione Film (top 10)**: La città incantata (2001) · Il castello errante di Howl (2004) · Demon Slayer - Il treno Mugen (2020) · Il mio vicino Totoro (1988) · Il castello nel cielo (1986) · Weathering with You (2019) · Kiki - Consegne a domicilio (1989) · Suzume (2022) · Black Clover: La spada dell'Imperatore magico (2023) · No Game No Life: Zero (2017)
- **Analisi**: Numeri alti (114+ TV / 52+ film), ma si sovrappone fortemente a Fantasy e Battle Shōnen (Demon Slayer, Solo Leveling, Black Clover, Frieren).

### Supernatural (Kitsu #9 · categoria: Elements)
- **Verdetto**: `shelf`
- **Include**: 6152 `supernatural`, 196509 `youkai`, 15001 `demon`, 162846 `ghost`, 3133 `vampire`, 13153 `spirit`, 251513 `supernatural power`, 290492 `supernatural ability`
- **Exclude**: 198385 `hentai` (Contenuto pornografico esplicito (hentai) fuori target); 155477 `softcore` (Contenuto softcore non pertinente allo scaffale); 256466 `erotic` (Contenuto erotico non pertinente allo scaffale); 195669 `ecchi` (Fanservice/ecchi escluso per mantenere pulito il campione); 9755 `parody` (Parodie escluse per non mescolare titoli comici/satirici in generi seri); 194008 `edited from tv series` (Montaggi cinematografici da serie TV (recap) esclusi per evitare duplicati); 12197 `compilation` (Compilation/riassunti esclusi); 274909 `recap` (Episodi o film recap esclusi); 15285 `spin off` (Spin-off esclusi per privilegiare le serie principali); 237451 `isekai` (Isekai escluso per evitare sovrapposizione con preset_anime_isekai)
- **Totali misurati** (include-only → include+exclude, delta):
  - Serie `vote_count >= 50`: **238 → 172** (-66)
  - Serie `vote_count >= 20`: **370 → 277** (-93)
  - Film `vote_count >= 50`: **107 → 87** (-20)
- **Campione Serie (top 15)**: Demon Slayer: Kimetsu no Yaiba (2019) · Death Note (2006) · Jujutsu Kaisen (2020) · Fullmetal Alchemist: Brotherhood (2009) · Chainsaw Man (2022) · Le bizzarre avventure di JoJo (2012) · Bleach (2004) · Dororo (2019) · Rascal Does Not Dream of Bunny Girl Senpai (2018) · Mob Psycho 100 (2016) · Kamisama Kiss (2012) · Erased (2016) · Tokyo Ghoul (2014) · DAN DA DAN (2024) · Overlord (2015)
- **Campione Film (top 10)**: La città incantata (2001) · Demon Slayer: Il Castello dell'Infinito - Parte 1 (2025) · Your Name. (2016) · Il castello errante di Howl (2004) · Princess Mononoke (1997) · Demon Slayer - Il treno Mugen (2020) · Jujutsu Kaisen 0 - Il film (2021) · Weathering with You (2019) · Rascal Does Not Dream of a Dreaming Girl (2019) · Ninja Scroll (1993)
- **Analisi**: Scaffale molto ricco sia in serie che in film (Demon Slayer, Death Note, Jujutsu Kaisen, Chainsaw Man, Mob Psycho 100, Spirited Away, Your Name), distinto da preset_anime_dark e preset_anime_isekai.

### Police (Kitsu #10 · categoria: n/a)
- **Verdetto**: `skip`
- **Include**: 6149 `police`, 158927 `police investigation`, 15090 `police officer`, 15167 `police detective`, 237369 `police pursuit`, 222364 `a.d. police`
- **Exclude**: 198385 `hentai` (Contenuto pornografico esplicito (hentai) fuori target); 155477 `softcore` (Contenuto softcore non pertinente allo scaffale); 256466 `erotic` (Contenuto erotico non pertinente allo scaffale); 195669 `ecchi` (Fanservice/ecchi escluso per mantenere pulito il campione); 9755 `parody` (Parodie escluse per non mescolare titoli comici/satirici in generi seri); 194008 `edited from tv series` (Montaggi cinematografici da serie TV (recap) esclusi per evitare duplicati); 12197 `compilation` (Compilation/riassunti esclusi); 274909 `recap` (Episodi o film recap esclusi); 15285 `spin off` (Spin-off esclusi per privilegiare le serie principali)
- **Totali misurati** (include-only → include+exclude, delta):
  - Serie `vote_count >= 50`: **19 → 19** (0)
  - Serie `vote_count >= 20`: **42 → 39** (-3)
  - Film `vote_count >= 50`: **17 → 17** (0)
- **Campione Serie (top 15)**: Death Note (2006) · Monster (2004) · Hellsing Ultimate (2006) · Ghost in the Shell: Stand Alone Complex (2002) · Hellsing (2001) · Terror in Resonance - L’eco del terrore (2014) · Paranoia Agent (2004) · Psycho-Pass (2012) · B: The Beginning (2018) · THE GHOST IN THE SHELL (2026) · BLACK TORCH (2026) · GANGSTA. (2015) · ACCA - L'ispettorato delle 13 province (2017) · The Millionaire Detective - Balance: UNLIMITED (2020) · Bubblegum Crisis (1987)
- **Campione Film (top 10)**: Detective Conan - Solo nei suoi occhi (2000) · Patlabor 2 - The Movie (1993) · Psycho-Pass 3: Primo Ispettore (2020) · Detective Conan - ...e le stelle stanno a guardare (2009) · Ghost in the Shell Arise - Border 1: Ghost Pain (2013) · Ghost in the Shell Arise - Border 2: Ghost Whisper (2013) · Patlabor - The Movie (1989) · Lupin Terzo vs. Detective Conan: Il film (2013) · Psycho-Pass: Sinners of the System - Case.3 On the Other Side of Love and Hate (2019) · Psycho-Pass: Sinners of the System - Case.2 First Guardian (2019)
- **Analisi**: Campione coerente (Ghost in the Shell, Psycho-Pass, Death Note, Conan, Patlabor), ma sotto la soglia minima di 60 titoli.

### Fantasy (Kitsu #11 · categoria: Elements)
- **Verdetto**: `shelf`
- **Include**: 170362 `fantasy world`, 293198 `fantasy`, 177895 `dark fantasy`, 298549 `urban fantasy`, 211227 `high fantasy`, 234213 `sword and sorcery`, 298517 `science fantasy`, 311921 `portal fantasy`
- **Exclude**: 198385 `hentai` (Contenuto pornografico esplicito (hentai) fuori target); 155477 `softcore` (Contenuto softcore non pertinente allo scaffale); 256466 `erotic` (Contenuto erotico non pertinente allo scaffale); 195669 `ecchi` (Fanservice/ecchi escluso per mantenere pulito il campione); 9755 `parody` (Parodie escluse per non mescolare titoli comici/satirici in generi seri); 194008 `edited from tv series` (Montaggi cinematografici da serie TV (recap) esclusi per evitare duplicati); 12197 `compilation` (Compilation/riassunti esclusi); 274909 `recap` (Episodi o film recap esclusi); 15285 `spin off` (Spin-off esclusi per privilegiare le serie principali); 237451 `isekai` (Isekai escluso perché già coperto da preset_anime_isekai)
- **Totali misurati** (include-only → include+exclude, delta):
  - Serie `vote_count >= 50`: **213 → 137** (-76)
  - Serie `vote_count >= 20`: **291 → 192** (-99)
  - Film `vote_count >= 50`: **36 → 29** (-7)
- **Campione Serie (top 15)**: One Piece (1999) · L'attacco dei giganti (2013) · Demon Slayer: Kimetsu no Yaiba (2019) · Naruto Shippuden (2007) · Jujutsu Kaisen (2020) · Fullmetal Alchemist: Brotherhood (2009) · Hunter x Hunter (2011) · Solo Leveling (2024) · Naruto (2002) · Dragon Ball Z (1989) · Chainsaw Man (2022) · Black Clover (2017) · Frieren - Oltre la Fine del Viaggio (2023) · Bleach (2004) · Dororo (2019)
- **Campione Film (top 10)**: Your Name. (2016) · Il castello errante di Howl (2004) · Princess Mononoke (1997) · Demon Slayer - Il treno Mugen (2020) · La storia della principessa splendente (2013) · Maquia - Adorniamo il mattino degli addii con i fiori promessi (2018) · Ninja Scroll (1993) · No Game No Life: Zero (2017) · Made in Abyss: Dawn of the Deep Soul (2020) · Sword Art Online The Movie: Progressive - Aria of a Starless Night (2021)
- **Analisi**: TMDB TV 10765 fonde Sci-Fi e Fantasy: separato via keyword escludendo gli isekai (preset_anime_isekai). Campione molto valido ma parzialmente sovrapposto a preset_anime_shonen.

### Sports (Kitsu #13 · categoria: Themes)
- **Verdetto**: `duplicate of preset_anime_sports`
- **Include**: 6075 `sports`, 8635 `high school sports`, 300423 `team sports`, 192790 `combat sports`, 1480 `baseball`, 13042 `football (soccer)`, 6496 `basketball`, 5605 `volleyball`, 1488 `tennis`, 209476 `boxing`
- **Exclude**: 198385 `hentai` (Contenuto pornografico esplicito (hentai) fuori target); 155477 `softcore` (Contenuto softcore non pertinente allo scaffale); 256466 `erotic` (Contenuto erotico non pertinente allo scaffale); 195669 `ecchi` (Fanservice/ecchi escluso per mantenere pulito il campione); 194008 `edited from tv series` (Montaggi cinematografici da serie TV (recap) esclusi per evitare duplicati); 12197 `compilation` (Compilation/riassunti esclusi); 274909 `recap` (Episodi o film recap esclusi); 15285 `spin off` (Spin-off esclusi per privilegiare le serie principali); 287664 `idol` (Idol escluso (già in preset_anime_sports per evitare contaminazione idol))
- **Totali misurati** (include-only → include+exclude, delta):
  - Serie `vote_count >= 50`: **37 → 31** (-6)
  - Serie `vote_count >= 20`: **70 → 64** (-6)
  - Film `vote_count >= 50`: **13 → 11** (-2)
- **Campione Serie (top 15)**: Haikyu!! L'asso del volley (2014) · Hajime no Ippo (2000) · Slam Dunk (1993) · Yuri!! on Ice (2016) · Kuroko's Basket (2012) · BLUE LOCK (2022) · Captain Tsubasa (2018) · SK8 the Infinity (2021) · Holly e Benji, due fuoriclasse (1983) · Free! (2013) · Inazuma Eleven (2008) · Ahiru no Sora (2019) · Eyeshield 21 (2005) · Holly e Benji Forever (2001) · Il principe del tennis (2001)
- **Campione Film (top 10)**: The First Slam Dunk (2022) · HAIKYU!! Battaglia all'ultimo Rifiuto (2024) · Blue Lock Il Film - Episodio Nagi (2024) · Kuroko's Basketball: Last game (2017) · Inazuma Eleven - Il Film - L'attacco della squadra più forte - Gli Ogre (2010) · Holly & Benji: La Grande Sfida Europea (1985) · Holly e Benji: La grande sfida mondiale: Jr World Cup! (1986) · Fighting Spirit - Mashiba vs. Kimura (2003) · Fighting Spirit: Champion Road (2003) · High☆Speed!: Free! Starting Days (2015)
- **Analisi**: Già coperto da preset_anime_sports (keyword 6075, vote_count>=15). Campione pulito (Haikyu!!, Slam Dunk, Hajime no Ippo, Blue Lock, Yuri!! on Ice).

### Romance (Kitsu #14 · categoria: Elements)
- **Verdetto**: `shelf`
- **Include**: 9840 `romance`, 269719 `high school romance`, 188237 `teenage romance`, 212760 `interspecies romance`, 212796 `workplace romance`, 294012 `love comedy`, 304976 `romantic drama`, 157303 `first love`
- **Exclude**: 198385 `hentai` (Contenuto pornografico esplicito (hentai) fuori target); 155477 `softcore` (Contenuto softcore non pertinente allo scaffale); 256466 `erotic` (Contenuto erotico non pertinente allo scaffale); 195669 `ecchi` (Fanservice/ecchi escluso per mantenere pulito il campione); 9194 `harem` (Harem escluso per evitare commedie harem/fanservice); 289844 `boys' love (bl)` (Boys' Love (BL)/Yaoi escluso dallo scaffale romance generalista); 214564 `yuri` (Yuri escluso dallo scaffale romance generalista); 280003 `girls' love (gl)` (Girls' Love (GL) escluso dallo scaffale romance generalista); 207469 `shoujo-ai` (Shoujo-ai escluso dallo scaffale romance generalista); 194008 `edited from tv series` (Montaggi cinematografici da serie TV (recap) esclusi per evitare duplicati); 12197 `compilation` (Compilation/riassunti esclusi); 274909 `recap` (Episodi o film recap esclusi); 15285 `spin off` (Spin-off esclusi per privilegiare le serie principali)
- **Totali misurati** (include-only → include+exclude, delta):
  - Serie `vote_count >= 50`: **319 → 194** (-125)
  - Serie `vote_count >= 20`: **510 → 311** (-199)
  - Film `vote_count >= 50`: **40 → 32** (-8)
- **Campione Serie (top 15)**: InuYasha (2000) · DARLING in the FRANXX (2018) · The Rising of the Shield Hero (2019) · TONIKAWA: Over the Moon for You (2020) · Rascal Does Not Dream of Bunny Girl Senpai (2018) · Bugie d'aprile (2014) · Kamisama Kiss (2012) · Horimiya (2021) · BEASTARS (2019) · Tokyo Revengers (2021) · Violet Evergarden (2018) · Kiseiju - L'ospite indesiderato (2014) · Steins;Gate (2011) · Pesca la tua carta Sakura (1998) · Toilet-bound Hanako-kun (2020)
- **Campione Film (top 10)**: Your Name. (2016) · Weathering with You (2019) · La ragazza che saltava nel tempo (2006) · In questo angolo di mondo (2016) · La collina dei papaveri (2011) · The First Slam Dunk (2022) · Pioggia di ricordi (1991) · Sword Art Online The Movie: Progressive - Aria of a Starless Night (2021) · Card Captor Sakura: The Movie 2 - La carta sigillata (2000) · Pretty Guardian Sailor Moon Eternal: Il film - Parte 2 (2021)
- **Analisi**: I film sono già coperti da preset_anime_movies_romance (genere 16,10749) e gli shōjo da preset_anime_shoujo (206437). Per le serie TV generali raggiunge 190+ titoli a soglia 50, ma senza escludere il genere 10759 restano dentro titoli action con sottotrama sentimentale (InuYasha, Shield Hero).

### Cars (Kitsu #15 · categoria: n/a)
- **Verdetto**: `skip`
- **Include**: 286354 `cars`, 830 `car race`, 10931 `drifting`, 9666 `street race`, 298953 `car racing`
- **Exclude**: 198385 `hentai` (Contenuto pornografico esplicito (hentai) fuori target); 155477 `softcore` (Contenuto softcore non pertinente allo scaffale); 256466 `erotic` (Contenuto erotico non pertinente allo scaffale); 194008 `edited from tv series` (Montaggi cinematografici da serie TV (recap) esclusi per evitare duplicati); 12197 `compilation` (Compilation/riassunti esclusi); 274909 `recap` (Episodi o film recap esclusi); 15285 `spin off` (Spin-off esclusi per privilegiare le serie principali)
- **Totali misurati** (include-only → include+exclude, delta):
  - Serie `vote_count >= 50`: **3 → 3** (0)
  - Serie `vote_count >= 20`: **5 → 5** (0)
  - Film `vote_count >= 50`: **5 → 5** (0)
- **Campione Serie (top 15)**: Initial D (1998) · Superauto Mach 5 (1967) · MF GHOST (2023) · Appare-Ranman! (2020) · The Millionaire Detective - Balance: UNLIMITED (2020)
- **Campione Film (top 5)**: New Initial D the Movie - Legend 2: Racer (2015) · New Initial D the Movie - Legend 1: Awakening (2014) · Utena la fillette révolutionnaire - The movie: apocalisse adolescenziale (1999) · New Initial D the Movie - Legend 3: Dream (2016) · Initial D: Third Stage (2001)
- **Analisi**: Solo ~3-5 titoli (Initial D, Speed Racer); molto sotto la soglia minima di 60.

### Slice of Life (Kitsu #16 · categoria: Themes)
- **Verdetto**: `duplicate of preset_anime_slice_of_life`
- **Include**: 9914 `slice of life`, 291483 `iyashikei`
- **Exclude**: 198385 `hentai` (Contenuto pornografico esplicito (hentai) fuori target); 155477 `softcore` (Contenuto softcore non pertinente allo scaffale); 256466 `erotic` (Contenuto erotico non pertinente allo scaffale); 195669 `ecchi` (Fanservice/ecchi escluso per mantenere pulito il campione); 194008 `edited from tv series` (Montaggi cinematografici da serie TV (recap) esclusi per evitare duplicati); 12197 `compilation` (Compilation/riassunti esclusi); 274909 `recap` (Episodi o film recap esclusi); 15285 `spin off` (Spin-off esclusi per privilegiare le serie principali); 6075 `sports` (Sport esclusi per evitare sovrapposizione con preset_anime_sports); 14643 `battle` (Battle escluso per tenere il tono quotidiano)
- **Totali misurati** (include-only → include+exclude, delta):
  - Serie `vote_count >= 50`: **224 → 181** (-43)
  - Serie `vote_count >= 20`: **428 → 351** (-77)
  - Film `vote_count >= 50`: **45 → 42** (-3)
- **Campione Serie (top 15)**: SPY×FAMILY (2022) · Frieren - Oltre la Fine del Viaggio (2023) · TONIKAWA: Over the Moon for You (2020) · Mob Psycho 100 (2016) · Horimiya (2021) · BEASTARS (2019) · Violet Evergarden (2018) · Given (2019) · Rent-a-Girlfriend (2020) · The Quintessential Quintuplets (2019) · Miss Kobayashi's Dragon Maid (2017) · Golden Time (2013) · Don't Toy with Me, Miss Nagatoro (2021) · 3D Kanojo Real Girl (2018) · My Two-Faced Little Sister (2015)
- **Campione Film (top 10)**: Weathering with You (2019) · Josée, la tigre e i pesci (2020) · Miyo - Un amore felino (2020) · La ragazza che saltava nel tempo (2006) · Violet Evergarden - Il film (2020) · Classmates (2016) · The Quintessential Quintuplets Movie (2022) · Given The Movie (2020) · Violet Evergarden: Eternity and the Auto Memory Doll (2019) · Belle (2021)
- **Analisi**: Già coperto da preset_anime_slice_of_life (keyword 9914, without_genres 10759|80, without_keywords 6075).

### Racing (Kitsu #17 · categoria: n/a)
- **Verdetto**: `skip`
- **Include**: 10039 `racing`, 830 `car race`, 10931 `drifting`, 242128 `motorsport`, 9666 `street race`, 298953 `car racing`
- **Exclude**: 198385 `hentai` (Contenuto pornografico esplicito (hentai) fuori target); 155477 `softcore` (Contenuto softcore non pertinente allo scaffale); 256466 `erotic` (Contenuto erotico non pertinente allo scaffale); 194008 `edited from tv series` (Montaggi cinematografici da serie TV (recap) esclusi per evitare duplicati); 12197 `compilation` (Compilation/riassunti esclusi); 274909 `recap` (Episodi o film recap esclusi); 15285 `spin off` (Spin-off esclusi per privilegiare le serie principali)
- **Totali misurati** (include-only → include+exclude, delta):
  - Serie `vote_count >= 50`: **3 → 3** (0)
  - Serie `vote_count >= 20`: **5 → 5** (0)
  - Film `vote_count >= 50`: **4 → 4** (0)
- **Campione Serie (top 15)**: Initial D (1998) · Superauto Mach 5 (1967) · Oban Star-Racers (2006) · MF GHOST (2023) · Appare-Ranman! (2020)
- **Campione Film (top 4)**: New Initial D the Movie - Legend 2: Racer (2015) · New Initial D the Movie - Legend 1: Awakening (2014) · New Initial D the Movie - Legend 3: Dream (2016) · Initial D: Third Stage (2001)
- **Analisi**: Solo ~3-5 titoli (Initial D, Speed Racer, Oban Star-Racers); sotto soglia minima.

### Horror (Kitsu #19 · categoria: Elements)
- **Verdetto**: `skip`
- **Include**: 315058 `horror`, 283085 `body horror`, 295907 `psychological horror`, 256183 `supernatural horror`, 50009 `survival horror`, 215959 `cosmic horror`, 227581 `animated horror`, 250593 `horror anthology`, 12377 `zombie`
- **Exclude**: 198385 `hentai` (Contenuto pornografico esplicito (hentai) fuori target); 155477 `softcore` (Contenuto softcore non pertinente allo scaffale); 256466 `erotic` (Contenuto erotico non pertinente allo scaffale); 195669 `ecchi` (Fanservice/ecchi escluso per mantenere pulito il campione); 9755 `parody` (Parodie escluse per non mescolare titoli comici/satirici in generi seri); 194008 `edited from tv series` (Montaggi cinematografici da serie TV (recap) esclusi per evitare duplicati); 12197 `compilation` (Compilation/riassunti esclusi); 274909 `recap` (Episodi o film recap esclusi); 15285 `spin off` (Spin-off esclusi per privilegiare le serie principali); 207826 `shounen` (Shounen escluso per eliminare falsi positivi battle shōnen come JoJo/Akame ga Kill)
- **Totali misurati** (include-only → include+exclude, delta):
  - Serie `vote_count >= 50`: **62 → 43** (-19)
  - Serie `vote_count >= 20`: **87 → 61** (-26)
  - Film `vote_count >= 50`: **24 → 20** (-4)
- **Campione Serie (top 15)**: Tokyo Ghoul (2014) · Kiseiju - L'ospite indesiderato (2014) · Berserk (1997) · Another (2012) · Hellsing Ultimate (2006) · Serial Experiments Lain (1998) · Dorohedoro (2020) · Hellsing (2001) · Devilman Crybaby (2018) · RESIDENT EVIL: Infinite Darkness (2021) · Hell Girl (2005) · Ajin (2016) · Angels of Death (2018) · Junji Ito Collection (2018) · Berserk: The Golden Age Arc – Memorial Edition (2022)
- **Campione Film (top 10)**: Perfect Blue (1998) · Ninja Scroll (1993) · Vampire Hunter D - Bloodlust (2001) · Berserk: L'epoca d'oro - Capitolo III: L'avvento (2013) · Gantz: O (2016) · Memories (1995) · Resident Evil - L'isola della morte (2023) · Resident Evil - Vendetta (2017) · Resident Evil - Damnation (2012) · Kabaneri of the Iron Fortress: The Battle of Unato (2019)
- **Analisi**: TMDB TV non ha il genere Horror. Usando solo keyword horror reali (senza 'demon'/'curse') ed escludendo 'shounen' il campione è pulito (Tokyo Ghoul, Parasyte, Berserk, Another, Hellsing, Lain, Devilman Crybaby, Junji Ito), ma raggiunge appena ~61 serie a soglia 20 (~43 a soglia 50): molto risicato.

### Psychological (Kitsu #20 · categoria: Elements)
- **Verdetto**: `duplicate of preset_anime_dark`
- **Include**: 272553 `psychological`, 12565 `psychological thriller`, 309029 `psychological drama`, 295907 `psychological horror`, 258549 `psychological mystery`, 319638 `psychological trauma`
- **Exclude**: 198385 `hentai` (Contenuto pornografico esplicito (hentai) fuori target); 155477 `softcore` (Contenuto softcore non pertinente allo scaffale); 256466 `erotic` (Contenuto erotico non pertinente allo scaffale); 195669 `ecchi` (Fanservice/ecchi escluso per mantenere pulito il campione); 9755 `parody` (Parodie escluse per non mescolare titoli comici/satirici in generi seri); 194008 `edited from tv series` (Montaggi cinematografici da serie TV (recap) esclusi per evitare duplicati); 12197 `compilation` (Compilation/riassunti esclusi); 274909 `recap` (Episodi o film recap esclusi); 15285 `spin off` (Spin-off esclusi per privilegiare le serie principali)
- **Totali misurati** (include-only → include+exclude, delta):
  - Serie `vote_count >= 50`: **83 → 72** (-11)
  - Serie `vote_count >= 20`: **112 → 101** (-11)
  - Film `vote_count >= 50`: **23 → 20** (-3)
- **Campione Serie (top 15)**: Death Note (2006) · Neon Genesis Evangelion (1995) · Cowboy Bebop (1998) · Erased (2016) · Tokyo Ghoul (2014) · Banana Fish (2018) · BEASTARS (2019) · Kiseiju - L'ospite indesiderato (2014) · Steins;Gate (2011) · The Promised Neverland (2019) · Kakegurui (2017) · Classroom of the Elite (2017) · Serial Experiments Lain (1998) · Death Parade (2015) · Takopi's Original Sin (2025)
- **Campione Film (top 10)**: Perfect Blue (1998) · Quando c'era Marnie (2014) · La ragazza che saltava nel tempo (2006) · La scomparsa di Haruhi Suzumiya (2010) · Memories (1995) · Mind Game (2004) · Tekkonkinkreet - Soli contro tutti (2006) · 100 metri - Hyakuemu (2025) · Puella Magi Madoka Magica Parte 1: L'inizio della storia (2012) · Utena la fillette révolutionnaire - The movie: apocalisse adolescenziale (1999)
- **Analisi**: Già coperto da preset_anime_dark (177895 dark fantasy | 272553 psychological).

### Thriller (Kitsu #21 · categoria: Elements)
- **Verdetto**: `skip`
- **Include**: 316362 `thriller`, 12565 `psychological thriller`, 218132 `cyber thriller`, 209817 `political thriller`, 298530 `conspiracy thriller`, 252204 `revenge thriller`, 302132 `action thriller`
- **Exclude**: 198385 `hentai` (Contenuto pornografico esplicito (hentai) fuori target); 155477 `softcore` (Contenuto softcore non pertinente allo scaffale); 256466 `erotic` (Contenuto erotico non pertinente allo scaffale); 195669 `ecchi` (Fanservice/ecchi escluso per mantenere pulito il campione); 9755 `parody` (Parodie escluse per non mescolare titoli comici/satirici in generi seri); 194008 `edited from tv series` (Montaggi cinematografici da serie TV (recap) esclusi per evitare duplicati); 12197 `compilation` (Compilation/riassunti esclusi); 274909 `recap` (Episodi o film recap esclusi); 15285 `spin off` (Spin-off esclusi per privilegiare le serie principali)
- **Totali misurati** (include-only → include+exclude, delta):
  - Serie `vote_count >= 50`: **20 → 17** (-3)
  - Serie `vote_count >= 20`: **25 → 22** (-3)
  - Film `vote_count >= 50`: **12 → 9** (-3)
- **Campione Serie (top 15)**: Death Note (2006) · Kiseiju - L'ospite indesiderato (2014) · The Promised Neverland (2019) · Ajin (2016) · Diario del Futuro (2011) · Platinum End (2021) · Higurashi no naku koro ni (2006) · L'estate in cui Hikaru è morto (2025) · My Gift Lvl 9999 Unlimited Gacha: Backstabbed in a Backwater Dungeon, I'm Out for Revenge! (2025) · Talentless Nana (2020) · Darwin's Game (2020) · Mission: Yozakura Family (2024) · ID:Invaded (2020) · Junji Ito Maniac (2023) · Ghost in the Shell: Arise (2015)
- **Campione Film (top 9)**: Perfect Blue (1998) · Puella Magi Madoka Magica Parte 1: L'inizio della storia (2012) · Detective Conan - ...e le stelle stanno a guardare (2009) · Lupin the IIIrd - La menzogna di Fujiko Mine (2019) · Detective Conan - La musica della paura (2008) · Harmony (2015) · Eden of the East Movie I: The King of Eden (2009) · Eden of the East Movie II: Paradise Lost (2010) · Altered Carbon: Resleeved (2020)
- **Analisi**: TMDB TV non ha il genere Thriller. Evitata 'suspense' (288394) che sporca con battle shōnen (AoT). Senza suspense restano solo ~17-22 serie TV: troppo piccolo.

### Martial Arts (Kitsu #22 · categoria: Elements)
- **Verdetto**: `duplicate of preset_anime_shonen`
- **Include**: 779 `martial arts`, 156159 `martial arts tournament`, 14731 `martial arts master`, 156162 `martial arts training`, 9917 `mixed martial arts (mma)`, 780 `kung fu`
- **Exclude**: 198385 `hentai` (Contenuto pornografico esplicito (hentai) fuori target); 155477 `softcore` (Contenuto softcore non pertinente allo scaffale); 256466 `erotic` (Contenuto erotico non pertinente allo scaffale); 195669 `ecchi` (Fanservice/ecchi escluso per mantenere pulito il campione); 9755 `parody` (Parodie escluse per non mescolare titoli comici/satirici in generi seri); 194008 `edited from tv series` (Montaggi cinematografici da serie TV (recap) esclusi per evitare duplicati); 12197 `compilation` (Compilation/riassunti esclusi); 274909 `recap` (Episodi o film recap esclusi); 15285 `spin off` (Spin-off esclusi per privilegiare le serie principali)
- **Totali misurati** (include-only → include+exclude, delta):
  - Serie `vote_count >= 50`: **52 → 39** (-13)
  - Serie `vote_count >= 20`: **71 → 53** (-18)
  - Film `vote_count >= 50`: **38 → 36** (-2)
- **Campione Serie (top 15)**: Naruto Shippuden (2007) · Jujutsu Kaisen (2020) · Hunter x Hunter (2011) · Naruto (2002) · InuYasha (2000) · Dragon Ball Z (1989) · Ranma ½ (1989) · Le bizzarre avventure di JoJo (2012) · Bleach (2004) · Dragon Ball (1986) · Dragon Ball Super (2015) · KENGAN ASHURA (2019) · BAKI (2018) · Yu degli spettri (1992) · Dragon Ball DAIMA (2024)
- **Campione Film (top 10)**: Dragon Ball Super - Broly (2018) · Dragon Ball Super - Super Hero (2022) · The Last: Naruto the Movie (2014) · Dragon Ball Z - Il diabolico guerriero degli inferi (1995) · Baki Hanma VS Kengan Ashura (2024) · Dragon Ball Z - Il Super Saiyan della leggenda (1993) · Dragon Ball Z - L'eroe del pianeta Conuts (1995) · Naruto: Il film - La primavera nel Paese della Neve (2004) · Dragon Ball - Il cammino dell'eroe (1996) · Dragon Ball Z - La minaccia del demone malvagio (1993)
- **Analisi**: Sotto soglia 60 per singolo medium (~39-53 TV, 36 film) e la keyword principale 779 è già inclusa in preset_anime_shonen.

### Super Power (Kitsu #23 · categoria: Elements)
- **Verdetto**: `duplicate of preset_anime_shonen`
- **Include**: 33637 `super power`, 9815 `psychic power`, 251513 `supernatural power`, 290492 `supernatural ability`
- **Exclude**: 198385 `hentai` (Contenuto pornografico esplicito (hentai) fuori target); 155477 `softcore` (Contenuto softcore non pertinente allo scaffale); 256466 `erotic` (Contenuto erotico non pertinente allo scaffale); 195669 `ecchi` (Fanservice/ecchi escluso per mantenere pulito il campione); 9755 `parody` (Parodie escluse per non mescolare titoli comici/satirici in generi seri); 194008 `edited from tv series` (Montaggi cinematografici da serie TV (recap) esclusi per evitare duplicati); 12197 `compilation` (Compilation/riassunti esclusi); 274909 `recap` (Episodi o film recap esclusi); 15285 `spin off` (Spin-off esclusi per privilegiare le serie principali)
- **Totali misurati** (include-only → include+exclude, delta):
  - Serie `vote_count >= 50`: **106 → 78** (-28)
  - Serie `vote_count >= 20`: **145 → 108** (-37)
  - Film `vote_count >= 50`: **37 → 35** (-2)
- **Campione Serie (top 15)**: One Piece (1999) · L'attacco dei giganti (2013) · My Hero Academia (2016) · Jujutsu Kaisen (2020) · Hunter x Hunter (2011) · Solo Leveling (2024) · Naruto (2002) · InuYasha (2000) · Dragon Ball Z (1989) · Le bizzarre avventure di JoJo (2012) · Bleach (2004) · Dragon Ball (1986) · Record of Ragnarok (2021) · Mob Psycho 100 (2016) · Tokyo Ghoul (2014)
- **Campione Film (top 10)**: Il mio vicino Totoro (1988) · Weathering with You (2019) · My Hero Academia: Heroes Rising (2019) · My Hero Academia: The Movie - Two Heroes (2018) · Black Clover: La spada dell'Imperatore magico (2023) · One Piece Stampede - Il film (2019) · The Seven Deadly Sins the Movie: Prisoners of the Sky (2018) · My Hero Academia: The Movie - World Heroes' Mission (2021) · One Piece Film: Z (2012) · Bungo Stray Dogs: Dead Apple (2018)
- **Analisi**: La keyword principale 33637 ('super power') è già uno dei pilastri di preset_anime_shonen (14643|779|33637|180734), e nei film sporca con Totoro.

### School (Kitsu #24 · categoria: n/a)
- **Verdetto**: `skip`
- **Include**: `[]` (nessuna mappatura)
- **Exclude**: `[]`
- **Misura**: 0 (non mappabile / contenitore)
- **Nota**: Setting/contenitore, non un genere: 'school' (10873) da sola è vietata, e anche combinando 'school life'/'japanese high school'/'school club' il campione mescola battle shōnen, sport, horror e commedie (MHA, JJK, Haikyu!!, Bleach).

### Ecchi (Kitsu #25 · categoria: Elements)
- **Verdetto**: `shelf`
- **Include**: 195669 `ecchi`
- **Exclude**: 198385 `hentai` (Contenuto pornografico esplicito (hentai) escluso); 194008 `edited from tv series` (Montaggi cinematografici da serie TV (recap) esclusi per evitare duplicati); 12197 `compilation` (Compilation/riassunti esclusi); 274909 `recap` (Episodi o film recap esclusi); 15285 `spin off` (Spin-off esclusi per privilegiare le serie principali)
- **Totali misurati** (include-only → include+exclude, delta):
  - Serie `vote_count >= 50`: **154 → 152** (-2)
  - Serie `vote_count >= 20`: **244 → 238** (-6)
  - Film `vote_count >= 50`: **16 → 15** (-1)
- **Campione Serie (top 15)**: The Seven Deadly Sins (2014) · High School D×D (2012) · Mushoku Tensei: Jobless Reincarnation (2021) · Elfen Lied (2004) · My Dress-Up Darling (2022) · Food Wars!: Shokugeki no Soma (2015) · Redo of Healer (2021) · Uzaki-chan wants to hang out! (2020) · Why the hell are you here, Teacher!? (2019) · Plunderer (2020) · Highschool of the Dead (2010) · High-Rise Invasion (2021) · Kenichi (2006) · Gleipnir (2020) · Prison School (2015)
- **Campione Film (top 10)**: Kizumonogatari Part 3: Reiketsu (2017) · Kizumonogatari Part 2: Nekketsu (2016) · Kizumonogatari Part 1: Tekketsu (2016) · Highschool of the Dead - I morti viventi alla deriva (2011) · Ranma ½: La sposa dell'isola delle illusioni (1992) · Fairy Tail The Movie: Phoenix Priestess (2012) · Asa Made Jugyou Chu! (2012) · Trinity Seven: Heaven's Library & Crimson Lord (2019) · The Testament of Sister New Devil: Departures (2018) · Date A Live: Mayuri Judgment (2015)
- **Analisi**: Match esatto su keyword 195669 ('ecchi') con 150+ serie a soglia 50 (230+ a soglia 20); valutare solo policy editoriale/NSFW dell'addon.

### Vampire (Kitsu #26 · categoria: Elements)
- **Verdetto**: `skip`
- **Include**: 3133 `vampire`, 9259 `vampire hunter (slayer)`, 9668 `child vampire`, 241662 `human vampire relationship`, 342966 `vampire hunter`
- **Exclude**: 198385 `hentai` (Contenuto pornografico esplicito (hentai) fuori target); 155477 `softcore` (Contenuto softcore non pertinente allo scaffale); 256466 `erotic` (Contenuto erotico non pertinente allo scaffale); 195669 `ecchi` (Fanservice/ecchi escluso per mantenere pulito il campione); 194008 `edited from tv series` (Montaggi cinematografici da serie TV (recap) esclusi per evitare duplicati); 12197 `compilation` (Compilation/riassunti esclusi); 274909 `recap` (Episodi o film recap esclusi); 15285 `spin off` (Spin-off esclusi per privilegiare le serie principali)
- **Totali misurati** (include-only → include+exclude, delta):
  - Serie `vote_count >= 50`: **29 → 23** (-6)
  - Serie `vote_count >= 20`: **41 → 34** (-7)
  - Film `vote_count >= 50`: **8 → 5** (-3)
- **Campione Serie (top 15)**: Le bizzarre avventure di JoJo (2012) · Hellsing Ultimate (2006) · Arifureta - Il più forte del mondo con un mestiere comune (2019) · Noblesse (2020) · Monogatari (2009) · Hellsing (2001) · Vampire Knight (2008) · Seraph of the End (2015) · The Case Study of Vanitas (2021) · Blood+ (2005) · Shiki (2010) · Servamp (2016) · Devils' Line (2018) · Call of the Night - il richiamo della notte (2022) · Undead Murder Farce (2023)
- **Campione Film (top 5)**: Vampire Hunter D - Bloodlust (2001) · Blood-C: The Last Dark (2012) · BLOOD THE LAST VAMPIRE (2000) · Dragon Ball - La bella addormentata a Castel Demonio (1987) · Vampire Hunter D (1985)
- **Analisi**: Campione coerente (Hellsing, Monogatari, Vanitas, Shiki, Vampire Hunter D), ma sotto soglia minima (~23-34 TV, 5 film).

### Historical (Kitsu #27 · categoria: Setting)
- **Verdetto**: `shelf`
- **Include**: 15126 `historical`, 190446 `edo period`, 194424 `sengoku period`, 230462 `meiji period`, 312229 `bakumatsu`, 198754 `feudal japan`, 12995 `historical fiction`, 15060 `period drama`, 298506 `historical fantasy`
- **Exclude**: 198385 `hentai` (Contenuto pornografico esplicito (hentai) fuori target); 155477 `softcore` (Contenuto softcore non pertinente allo scaffale); 256466 `erotic` (Contenuto erotico non pertinente allo scaffale); 195669 `ecchi` (Fanservice/ecchi escluso per mantenere pulito il campione); 9755 `parody` (Parodie escluse per non mescolare titoli comici/satirici in generi seri); 194008 `edited from tv series` (Montaggi cinematografici da serie TV (recap) esclusi per evitare duplicati); 12197 `compilation` (Compilation/riassunti esclusi); 274909 `recap` (Episodi o film recap esclusi); 15285 `spin off` (Spin-off esclusi per privilegiare le serie principali)
- **Totali misurati** (include-only → include+exclude, delta):
  - Serie `vote_count >= 50`: **44 → 40** (-4)
  - Serie `vote_count >= 20`: **77 → 72** (-5)
  - Film `vote_count >= 50`: **18 → 17** (-1)
- **Campione Serie (top 15)**: InuYasha (2000) · Record of Ragnarok (2021) · Dororo (2019) · Vinland Saga (2019) · Il monologo della Speziale (2023) · Kenshin samurai vagabondo (1996) · Hell's Paradise (2023) · Akatsuki no Yona (2014) · The Case Study of Vanitas (2021) · Il mio matrimonio felice (2023) · Moriarty the Patriot (2020) · Lady Oscar (1979) · Mushishi (2005) · Black Butler (2008) · Rurouni Kenshin (2023)
- **Campione Film (top 10)**: Princess Mononoke (1997) · Demon Slayer - Il treno Mugen (2020) · La storia della principessa splendente (2013) · Si alza il vento (2013) · Millennium Actress (2002) · La collina dei papaveri (2011) · Sword of the Stranger (2007) · Fullmetal Alchemist: The Movie - Il conquistatore di Shamballa (2005) · Inu-Oh (2022) · Buddha: The Great Departure (2011)
- **Analisi**: Campione pulito (Dororo, Vinland Saga, Speziale, Kenshin, Hell's Paradise, Lady Oscar, Mushishi); a soglia 50 ha ~40 serie, a soglia 20 raggiunge ~72 serie.

### Military (Kitsu #28 · categoria: Themes)
- **Verdetto**: `shelf`
- **Include**: 162365 `military`, 298591 `military sci-fi`, 5947 `military service`, 158987 `post war`, 4409 `military base`, 191316 `military unit`, 202396 `military operation`, 190337 `child soldier`, 1956 `world war ii`
- **Exclude**: 198385 `hentai` (Contenuto pornografico esplicito (hentai) fuori target); 155477 `softcore` (Contenuto softcore non pertinente allo scaffale); 256466 `erotic` (Contenuto erotico non pertinente allo scaffale); 195669 `ecchi` (Fanservice/ecchi escluso per mantenere pulito il campione); 9755 `parody` (Parodie escluse per non mescolare titoli comici/satirici in generi seri); 194008 `edited from tv series` (Montaggi cinematografici da serie TV (recap) esclusi per evitare duplicati); 12197 `compilation` (Compilation/riassunti esclusi); 274909 `recap` (Episodi o film recap esclusi); 15285 `spin off` (Spin-off esclusi per privilegiare le serie principali)
- **Totali misurati** (include-only → include+exclude, delta):
  - Serie `vote_count >= 50`: **55 → 50** (-5)
  - Serie `vote_count >= 20`: **70 → 63** (-7)
  - Film `vote_count >= 50`: **37 → 26** (-11)
- **Campione Serie (top 15)**: L'attacco dei giganti (2013) · Fullmetal Alchemist: Brotherhood (2009) · Violet Evergarden (2018) · Code Geass: Lelouch of the Rebellion (2006) · Akame ga Kill! (2014) · Kaiju No. 8 (2024) · Hellsing Ultimate (2006) · Fullmetal Alchemist (2003) · Sfondamento dei cieli Gurren Lagann (2007) · Saga of Tanya the Evil (2017) · The Wiseman's Grandchild (2019) · Blood+ (2005) · 86 Eighty Six (2021) · Our Last Crusade or the Rise of a New World (2020) · Lady Oscar (1979)
- **Campione Film (top 10)**: La tomba delle lucciole (1988) · Si alza il vento (2013) · Maquia - Adorniamo il mattino degli addii con i fiori promessi (2018) · Violet Evergarden - Il film (2020) · Evangelion: 2.22 You Can (Not) Advance (2009) · Violet Evergarden: Eternity and the Auto Memory Doll (2019) · In questo angolo di mondo (2016) · Evangelion: 1.11 You Are (Not) Alone (2007) · Il ragazzo e l'airone (2023) · Saga of Tanya the Evil Movie (2019)
- **Analisi**: Evitata 'war' (273967) che trascina Dragon Ball e Dr. Stone. Campione molto pulito (AoT, FMA, Violet Evergarden, Code Geass, Tanya, 86, La tomba delle lucciole); a soglia 50 è ~50 serie, a soglia 20 raggiunge ~63.

### Dementia (Kitsu #29 · categoria: Elements)
- **Verdetto**: `skip`
- **Include**: 9887 `surrealism`, 3307 `surreal`, 15216 `avant-garde`, 292792 `experimental surrealism`
- **Exclude**: 198385 `hentai` (Contenuto pornografico esplicito (hentai) fuori target); 155477 `softcore` (Contenuto softcore non pertinente allo scaffale); 256466 `erotic` (Contenuto erotico non pertinente allo scaffale); 194008 `edited from tv series` (Montaggi cinematografici da serie TV (recap) esclusi per evitare duplicati); 12197 `compilation` (Compilation/riassunti esclusi); 274909 `recap` (Episodi o film recap esclusi); 15285 `spin off` (Spin-off esclusi per privilegiare le serie principali)
- **Totali misurati** (include-only → include+exclude, delta):
  - Serie `vote_count >= 50`: **9 → 8** (-1)
  - Serie `vote_count >= 20`: **13 → 12** (-1)
  - Film `vote_count >= 50`: **17 → 14** (-3)
- **Campione Serie (top 15)**: Puella Magi Madoka Magica (2011) · Asobi Asobase - workshop of fun - (2018) · Il Dr. Slump e Arale (1981) · Penguindrum (2011) · La rivoluzione di Utena (1997) · Girls☆Musical Revue Starlight (2018) · ID:Invaded (2020) · Time Of EVE (2008) · Strawberry Marshmallow (2005) · 或る旅人の日記 (2003) · Flip Flappers (2016) · Sarazanmai (2019)
- **Campione Film (top 10)**: Neon Genesis Evangelion: The End of Evangelion (1997) · Weathering with You (2019) · Evangelion: 3.0+1.0 Thrice Upon A Time (2021) · La ragazza che saltava nel tempo (2006) · Millennium Actress (2002) · Puella Magi Madoka Magica: Parte 3 - La storia della ribellione (2013) · Patema Sottosopra (2013) · Evangelion: 3.33 You Can (Not) Redo (2012) · Card Captor Sakura - The Movie (1999) · Puella Magi Madoka Magica Parte 1: L'inizio della storia (2012)
- **Analisi**: In TMDB 'dementia' (2689) significa demenza senile/Alzheimer, non il genere anime avanguardista/psichedelico di Kitsu. Mappato su surrealism/avant-garde, ma resta troppo piccolo (~8-12 TV, ~15 film) e sporcato da Dr. Slump/Weathering with You.

### Mecha (Kitsu #30 · categoria: Elements)
- **Verdetto**: `duplicate of preset_anime_mecha`
- **Include**: 10046 `mecha`, 10891 `giant robot`, 211628 `real robot`, 211713 `super robot`, 11272 `piloted robot`, 288168 `gundam`, 207473 `cyber & mecha`
- **Exclude**: 198385 `hentai` (Contenuto pornografico esplicito (hentai) fuori target); 155477 `softcore` (Contenuto softcore non pertinente allo scaffale); 256466 `erotic` (Contenuto erotico non pertinente allo scaffale); 9755 `parody` (Parodie escluse per non mescolare titoli comici/satirici in generi seri); 194008 `edited from tv series` (Montaggi cinematografici da serie TV (recap) esclusi per evitare duplicati); 12197 `compilation` (Compilation/riassunti esclusi); 274909 `recap` (Episodi o film recap esclusi); 15285 `spin off` (Spin-off esclusi per privilegiare le serie principali); 235790 `japanese high school` (Esclusione ereditata da preset_anime_mecha); 10541 `curse` (Esclusione ereditata da preset_anime_mecha); 347667 `otome game` (Otome game escluso come in preset_anime_mecha)
- **Totali misurati** (include-only → include+exclude, delta):
  - Serie `vote_count >= 50`: **56 → 52** (-4)
  - Serie `vote_count >= 20`: **112 → 106** (-6)
  - Film `vote_count >= 50`: **44 → 32** (-12)
- **Campione Serie (top 15)**: Neon Genesis Evangelion (1995) · DARLING in the FRANXX (2018) · Code Geass: Lelouch of the Rebellion (2006) · Sfondamento dei cieli Gurren Lagann (2007) · Zoids (1999) · Mazinga Z (1972) · Una porta socchiusa ai confini del sole (1994) · 86 Eighty Six (2021) · Medarot (1999) · Ergo Proxy (2006) · I cieli di Escaflowne (1996) · PLUTO (2023) · Il Grande Mazinga (1974) · Dragonaut: The Resonance (2007) · Tekkaman Blade (1992)
- **Campione Film (top 10)**: Neon Genesis Evangelion: The End of Evangelion (1997) · Evangelion: 3.0+1.0 Thrice Upon A Time (2021) · Evangelion: 2.22 You Can (Not) Advance (2009) · Evangelion: 1.11 You Are (Not) Alone (2007) · Evangelion: 3.33 You Can (Not) Redo (2012) · Metropolis (2001) · Patlabor 2 - The Movie (1993) · Mobile Suit Gundam Hathaway (2021) · Mazinga Z: Infinity (2017) · Promare (2019)
- **Analisi**: Già coperto da preset_anime_mecha (keyword 10046, without_keywords 235790|10541|347667).

### Demons (Kitsu #31 · categoria: n/a)
- **Verdetto**: `shelf`
- **Include**: 15001 `demon`, 308000 `demon lord`, 186425 `demon hunter`, 279745 `demon slayer`, 161261 `demonic possession`
- **Exclude**: 198385 `hentai` (Contenuto pornografico esplicito (hentai) fuori target); 155477 `softcore` (Contenuto softcore non pertinente allo scaffale); 256466 `erotic` (Contenuto erotico non pertinente allo scaffale); 195669 `ecchi` (Fanservice/ecchi escluso per mantenere pulito il campione); 9755 `parody` (Parodie escluse per non mescolare titoli comici/satirici in generi seri); 194008 `edited from tv series` (Montaggi cinematografici da serie TV (recap) esclusi per evitare duplicati); 12197 `compilation` (Compilation/riassunti esclusi); 274909 `recap` (Episodi o film recap esclusi); 15285 `spin off` (Spin-off esclusi per privilegiare le serie principali)
- **Totali misurati** (include-only → include+exclude, delta):
  - Serie `vote_count >= 50`: **88 → 65** (-23)
  - Serie `vote_count >= 20`: **125 → 91** (-34)
  - Film `vote_count >= 50`: **38 → 30** (-8)
- **Campione Serie (top 15)**: Demon Slayer: Kimetsu no Yaiba (2019) · Jujutsu Kaisen (2020) · InuYasha (2000) · Chainsaw Man (2022) · Dororo (2019) · Kamisama Kiss (2012) · The Promised Neverland (2019) · Berserk (1997) · That Time I Got Reincarnated as a Slime (2018) · The Misfit of Demon King Academy (2020) · Yu degli spettri (1992) · Dragon Ball DAIMA (2024) · Sailor Moon Crystal (2014) · Twin Star Exorcists (2016) · Goblin Slayer (2018)
- **Campione Film (top 10)**: Demon Slayer: Il Castello dell'Infinito - Parte 1 (2025) · Il castello errante di Howl (2004) · Princess Mononoke (1997) · Demon Slayer - Il treno Mugen (2020) · Jujutsu Kaisen 0 - Il film (2021) · Ninja Scroll (1993) · Black Clover: La spada dell'Imperatore magico (2023) · Dragon Ball Z - Il diabolico guerriero degli inferi (1995) · The Seven Deadly Sins the Movie: Prisoners of the Sky (2018) · Naruto Shippuden: Il film - L'esercito fantasma (2007)
- **Analisi**: Supera 60 titoli TV (Demon Slayer, JJK, InuYasha, Chainsaw Man, Dororo), ma si sovrappone quasi interamente a Supernatural e preset_anime_shonen.

### Samurai (Kitsu #32 · categoria: Elements)
- **Verdetto**: `skip`
- **Include**: 1462 `samurai`, 194424 `sengoku period`, 312229 `bakumatsu`
- **Exclude**: 198385 `hentai` (Contenuto pornografico esplicito (hentai) fuori target); 155477 `softcore` (Contenuto softcore non pertinente allo scaffale); 256466 `erotic` (Contenuto erotico non pertinente allo scaffale); 195669 `ecchi` (Fanservice/ecchi escluso per mantenere pulito il campione); 9755 `parody` (Parodie escluse per non mescolare titoli comici/satirici in generi seri); 194008 `edited from tv series` (Montaggi cinematografici da serie TV (recap) esclusi per evitare duplicati); 12197 `compilation` (Compilation/riassunti esclusi); 274909 `recap` (Episodi o film recap esclusi); 15285 `spin off` (Spin-off esclusi per privilegiare le serie principali)
- **Totali misurati** (include-only → include+exclude, delta):
  - Serie `vote_count >= 50`: **16 → 13** (-3)
  - Serie `vote_count >= 20`: **36 → 32** (-4)
  - Film `vote_count >= 50`: **11 → 10** (-1)
- **Campione Serie (top 15)**: Dororo (2019) · Kenshin samurai vagabondo (1996) · Samurai Champloo (2004) · Rurouni Kenshin (2023) · Lupin III (1971) · Yasuke (2021) · Kabaneri of the Iron Fortress (2016) · Drifters (2016) · Orient (2022) · The Elusive Samurai (2024) · Blade of the Immortal (2019) · I cinque samurai (1988) · Onihei (2017) · 銀魂 THE SEMI-FINAL (2021) · Demon Hunter - Le memorie del mezzo demone (2025)
- **Campione Film (top 10)**: Millennium Actress (2002) · Lupin III - Il castello di Cagliostro (1979) · Sword of the Stranger (2007) · Gintama The Movie: Capitolo Finale - Tuttofare per sempre (2013) · Lupin the IIIrd - Uno schizzo di sangue per Goemon Ishikawa (2017) · Gintama The Movie: A new translation - Capitolo di Benizakura (2010) · MONSTERS - Centotré emozioni... Inferno del drago volante (2024) · Kenshin Samurai Vagabondo - Requiem per gli Ishin-Shishi (1997) · Kabaneri of the Iron Fortress: The Battle of Unato (2019) · Bright - Samurai Soul (2021)
- **Analisi**: Campione pulito (Dororo, Kenshin, Samurai Champloo, Blade of the Immortal, Sword of the Stranger), ma sotto la soglia minima di 60 titoli (~13-32 TV, 10 film).

### Harem (Kitsu #34 · categoria: Elements)
- **Verdetto**: `shelf`
- **Include**: 9194 `harem`, 238374 `reverse harem`, 286323 `male harem`
- **Exclude**: 198385 `hentai` (Contenuto pornografico esplicito (hentai) fuori target); 155477 `softcore` (Contenuto softcore non pertinente allo scaffale); 256466 `erotic` (Contenuto erotico non pertinente allo scaffale); 194008 `edited from tv series` (Montaggi cinematografici da serie TV (recap) esclusi per evitare duplicati); 12197 `compilation` (Compilation/riassunti esclusi); 274909 `recap` (Episodi o film recap esclusi); 15285 `spin off` (Spin-off esclusi per privilegiare le serie principali)
- **Totali misurati** (include-only → include+exclude, delta):
  - Serie `vote_count >= 50`: **127 → 123** (-4)
  - Serie `vote_count >= 20`: **189 → 183** (-6)
  - Film `vote_count >= 50`: **6 → 6** (0)
- **Campione Serie (top 15)**: High School D×D (2012) · Ranma ½ (1989) · Redo of Healer (2021) · Rent-a-Girlfriend (2020) · The Quintessential Quintuplets (2019) · Arifureta - Il più forte del mondo con un mestiere comune (2019) · The Familiar of Zero (2006) · TSUKIMICHI -Moonlit Fantasy- (2021) · Date A Live (2013) · Clannad (2007) · My First Girlfriend is a Gal (2017) · To Love-Ru (2008) · Domestic Girlfriend (2019) · ORESUKI Are you the only one who loves me? (2019) · Kiss Him, Not Me (2016)
- **Campione Film (top 6)**: The Quintessential Quintuplets Movie (2022) · DanMachi - La freccia di Orione (2019) · Trinity Seven: Heaven's Library & Crimson Lord (2019) · Date A Live: Mayuri Judgment (2015) · Trinity Seven: Eternity Library & Alchemic Girl (2017) · Heaven's Lost Property the Movie: The Angeloid of Clockwork (2011)
- **Analisi**: Sottogenere anime distintivo con 120+ serie a soglia 50 (180+ a soglia 20) e campione coerente (High School DxD, Ranma 1/2, Quintessential Quintuplets, Date A Live, To Love-Ru).

### Music (Kitsu #35 · categoria: Themes)
- **Verdetto**: `skip`
- **Include**: 283297 `music`, 5783 `classical music`, 4048 `musician`, 4344 `musical`, 287664 `idol`, 251523 `idol group`, 18001 `rock band`, 311916 `band`, 164060 `girl band`, 11700 `rock music`, 210543 `traditional music`, 6383 `music competition`, 6031 `music instrument`, 159868 `playing piano`, 953 `guitar`, 290799 `idol anime`
- **Exclude**: 198385 `hentai` (Contenuto pornografico esplicito (hentai) fuori target); 155477 `softcore` (Contenuto softcore non pertinente allo scaffale); 256466 `erotic` (Contenuto erotico non pertinente allo scaffale); 195669 `ecchi` (Fanservice/ecchi escluso per mantenere pulito il campione); 194008 `edited from tv series` (Montaggi cinematografici da serie TV (recap) esclusi per evitare duplicati); 12197 `compilation` (Compilation/riassunti esclusi); 274909 `recap` (Episodi o film recap esclusi); 15285 `spin off` (Spin-off esclusi per privilegiare le serie principali)
- **Totali misurati** (include-only → include+exclude, delta):
  - Serie `vote_count >= 50`: **21 → 20** (-1)
  - Serie `vote_count >= 20`: **46 → 42** (-4)
  - Film `vote_count >= 50`: **16 → 16** (0)
- **Campione Serie (top 15)**: Bugie d'aprile (2014) · Given (2019) · 【OSHI NO KO】 () · Nana (2006) · BOCCHI THE ROCK! (2022) · FLCL (2000) · K-On! (2009) · Zombie Land SAGA (2018) · Remi - Le sue avventure (1977) · Sound! Euphonium (2015) · Guilty Crown (2011) · Girls☆Musical Revue Starlight (2018) · Kids on the Slope (2012) · Fortezza superdimensionale Macross (1982) · Beck: Mongolian Chop Squad (2004)
- **Campione Film (top 10)**: Given The Movie (2020) · Belle (2021) · One Piece Film - Red (2022) · Cosmic Princess Kaguya! (2026) · K-On! Movie (2011) · Inu-Oh (2022) · BLUE GIANT (2023) · COLORFUL STAGE! The Movie: A Miku Who Can't Sing (2025) · Rascal Does Not Dream of a Sister Venturing Out (2023) · Love Live! The School Idol Movie (2015)
- **Analisi**: Campione pulitissimo (Bugie d'aprile, Given, Oshi no Ko, Nana, Bocchi the Rock, K-On!, Sound! Euphonium, Love Live), ma sotto soglia 60 per singolo medium (~20-42 TV, 16 film).

### Parody (Kitsu #36 · categoria: Elements)
- **Verdetto**: `shelf`
- **Include**: 9755 `parody`, 355341 `genre parody`, 320517 `sci-fi parody`
- **Exclude**: 198385 `hentai` (Contenuto pornografico esplicito (hentai) fuori target); 155477 `softcore` (Contenuto softcore non pertinente allo scaffale); 256466 `erotic` (Contenuto erotico non pertinente allo scaffale); 194008 `edited from tv series` (Montaggi cinematografici da serie TV (recap) esclusi per evitare duplicati); 12197 `compilation` (Compilation/riassunti esclusi); 274909 `recap` (Episodi o film recap esclusi); 15285 `spin off` (Spin-off esclusi per privilegiare le serie principali)
- **Totali misurati** (include-only → include+exclude, delta):
  - Serie `vote_count >= 50`: **45 → 42** (-3)
  - Serie `vote_count >= 20`: **84 → 80** (-4)
  - Film `vote_count >= 50`: **4 → 4** (0)
- **Campione Serie (top 15)**: One-Punch Man (2015) · Konosuba! - This Wonderful World (2016) · MASHLE: MAGIC AND MUSCLES (2023) · Kill la Kill (2013) · No Game No Life (2014) · The Disastrous Life of Saiki K. (2016) · Sakamoto Days (2025) · FLCL (2000) · The Eminence in Shadow (2022) · Cautious Hero: The Hero Is Overpowered but Overly Cautious (2019) · Gintama (2006) · Nichijou My Ordinary Life (2011) · Daily Lives of High School Boys (2012) · Zombie Land SAGA (2018) · Sleepy Princess in the Demon Castle (2020)
- **Campione Film (top 4)**: KonoSuba - La leggenda di Crimson (2019) · Gintama: The Very Final (2021) · Saint Young Men (2013) · Kamen Rider SD: Strange?! Kumo Otoko (1993)
- **Analisi**: Campione comico/parodistico perfetto (One-Punch Man, Konosuba, Mashle, Kill la Kill, Saiki K., Gintama, Nichijou): 42 serie a soglia 50, ~80 a soglia 20.

### Shoujo Ai (Kitsu #37 · categoria: Elements)
- **Verdetto**: `skip`
- **Include**: 280003 `girls' love (gl)`, 214564 `yuri`, 207469 `shoujo-ai`
- **Exclude**: 198385 `hentai` (Contenuto pornografico esplicito (hentai) fuori target); 155477 `softcore` (Contenuto softcore non pertinente allo scaffale); 256466 `erotic` (Contenuto erotico non pertinente allo scaffale); 194008 `edited from tv series` (Montaggi cinematografici da serie TV (recap) esclusi per evitare duplicati); 12197 `compilation` (Compilation/riassunti esclusi); 274909 `recap` (Episodi o film recap esclusi); 15285 `spin off` (Spin-off esclusi per privilegiare le serie principali)
- **Totali misurati** (include-only → include+exclude, delta):
  - Serie `vote_count >= 50`: **20 → 17** (-3)
  - Serie `vote_count >= 20`: **53 → 47** (-6)
  - Film `vote_count >= 50`: **6 → 5** (-1)
- **Campione Serie (top 15)**: Lycoris Recoil (2022) · Gushing Over Magical Girls (2024) · YuruYuri: Happy Go Lily (2011) · Bloom into You (2018) · La rivoluzione di Utena (1997) · WataNare - Non esiste che ci mettiamo insieme… oppure sì? (2025) · Girls☆Musical Revue Starlight (2018) · Akuma no Riddle (2014) · Happy Sugar Life (2018) · Devil Lady (1998) · Mobile Suit Gundam: the Witch from Mercury (2022) · The Magical Revolution of the Reincarnated Princess and the Genius Young Lady (2023) · Izetta: The Last Witch (2016) · Vampire in the Garden (2022) · I'm in Love with the Villainess (2023)
- **Campione Film (top 5)**: Miss Kobayashi's Dragon Maid: A lonely dragon wants to be loved (2025) · Hana e Alice - Il caso di omicidio (2015) · Utena la fillette révolutionnaire - The movie: apocalisse adolescenziale (1999) · Kase-san and Morning Glories (2018) · Fragtime (2019)
- **Analisi**: Su TMDB coincide con Yuri / Girls' Love (GL); campione pulito (Bloom into You, Utena, YuruYuri, Gundam Witch from Mercury), ma sotto soglia 60 (~18-48 TV, 5 film).

### Game (Kitsu #38 · categoria: n/a)
- **Verdetto**: `shelf`
- **Include**: 18249 `game`, 282 `video game`, 236580 `mmorpg`, 1317 `card game`, 224987 `trading card game`, 295702 `death game`, 10439 `gamer`, 347667 `otome game`, 239067 `shogi`, 155633 `mahjong`
- **Exclude**: 198385 `hentai` (Contenuto pornografico esplicito (hentai) fuori target); 155477 `softcore` (Contenuto softcore non pertinente allo scaffale); 256466 `erotic` (Contenuto erotico non pertinente allo scaffale); 195669 `ecchi` (Fanservice/ecchi escluso per mantenere pulito il campione); 194008 `edited from tv series` (Montaggi cinematografici da serie TV (recap) esclusi per evitare duplicati); 12197 `compilation` (Compilation/riassunti esclusi); 274909 `recap` (Episodi o film recap esclusi); 15285 `spin off` (Spin-off esclusi per privilegiare le serie principali)
- **Totali misurati** (include-only → include+exclude, delta):
  - Serie `vote_count >= 50`: **43 → 34** (-9)
  - Serie `vote_count >= 20`: **72 → 62** (-10)
  - Film `vote_count >= 50`: **13 → 13** (0)
- **Campione Serie (top 15)**: Overlord (2015) · Sword Art Online (2012) · Yu-Gi-Oh-Duel Monsters (2000) · Death Parade (2015) · Fate/stay night: Unlimited Blade Works (2014) · Shangri-La Frontier (2023) · Yu-Gi-Oh! GX (2004) · Diario del Futuro (2011) · My Love Story With Yamada-kun at Lv999 (2023) · Yu-Gi-Oh! 5D's (2008) · Hi Score Girl (2018) · Death March to the Parallel World Rhapsody (2018) · GAMERS! (2017) · Recovery of an MMO Junkie (2017) · Un marzo da leoni (2016)
- **Campione Film (top 10)**: Sword Art Online: Ordinal Scale (2017) · No Game No Life: Zero (2017) · Summer Wars (2009) · Sword Art Online The Movie: Progressive - Aria of a Starless Night (2021) · Yu-Gi-Oh!: The Dark Side of Dimensions (2016) · Gantz: O (2016) · Detective Conan - Il fantasma di Baker Street (2002) · Overlord: Il film - Capitolo del Santo Regno (2024) · Sword Art Online The Movie: Progressive - Scherzo of Deep Night (2022) · Hello World (2019)
- **Analisi**: Mappato su giochi/carte/VRMMO/death-game (esclusa 'based on video game' 41645 che è una fonte). Campione buono (SAO, Yu-Gi-Oh, Death Parade, Shangri-La Frontier, Mirai Nikki), ~34 serie a soglia 50 e ~62 a soglia 20 (al limite).

### Shounen Ai (Kitsu #39 · categoria: Elements)
- **Verdetto**: `skip`
- **Include**: 289844 `boys' love (bl)`, 240305 `gay romance`
- **Exclude**: 198385 `hentai` (Contenuto pornografico esplicito (hentai) fuori target); 155477 `softcore` (Contenuto softcore non pertinente allo scaffale); 256466 `erotic` (Contenuto erotico non pertinente allo scaffale); 194008 `edited from tv series` (Montaggi cinematografici da serie TV (recap) esclusi per evitare duplicati); 12197 `compilation` (Compilation/riassunti esclusi); 274909 `recap` (Episodi o film recap esclusi); 15285 `spin off` (Spin-off esclusi per privilegiare le serie principali)
- **Totali misurati** (include-only → include+exclude, delta):
  - Serie `vote_count >= 50`: **6 → 6** (0)
  - Serie `vote_count >= 20`: **24 → 17** (-7)
  - Film `vote_count >= 50`: **6 → 6** (0)
- **Campione Serie (top 15)**: Given (2019) · Yuri!! on Ice (2016) · Go for It, Nakamura-kun!! (2026) · Sasaki to Miyano (2022) · L'estate in cui Hikaru è morto (2025) · Isekai Office Worker: The Other World's Books Depend on the Bean Counter (2026) · Tadaima, Okaeri (2024) · Cherry Magic! Thirty Years of Virginity Can Make You a Wizard?! (2024) · Twilight Out of Focus (2024) · No. 6 (2011) · Baban Baban Ban Vampire (2025) · Hitorijime My Hero (2017) · The Night Beyond the Tricornered Window (2021) · Sarazanmai (2019) · DRAMAtical Murder (2014)
- **Campione Film (top 6)**: Classmates (2016) · Given The Movie (2020) · Umibe no Étranger (2020) · Evangelion: 3.33 You Can (Not) Redo (2012) · Mask Danshi wa Koishitakunai noni (2023) · Sasaki and Miyano: Graduation (2023)
- **Analisi**: Su TMDB coincide con Yaoi / Boys' Love (BL); campione pulito (Given, Yuri!! on Ice, Sasaki to Miyano, Classmates), ma molto sotto soglia 60 (~6-23 TV, 6 film).

### Kids (Kitsu #40 · categoria: Target Demographics)
- **Verdetto**: `duplicate of preset_anime_kids_series`
- **Include**: `[]` (nessuna mappatura)
- **Exclude**: `[]`
- **Misura**: 0 (non mappabile / contenitore)
- **Nota**: Target demografico, non un genere. Già coperto da preset_anime_kids_series (genere 16,10762) e preset_anime_kids_movies (genere 16,10751). La keyword TMDB 'kids' (208349) ha solo 2 serie anime a soglia 50 e tagga falsi positivi come 86 Eighty Six.

### Hentai (Kitsu #41 · categoria: n/a)
- **Verdetto**: `skip`
- **Include**: 198385 `hentai`
- **Exclude**: nessuna
- **Totali misurati** (include-only → include+exclude, delta):
  - Serie `vote_count >= 50`: **1 → 1** (0)
  - Serie `vote_count >= 20`: **5 → 5** (0)
  - Film `vote_count >= 50`: **3 → 3** (0)
- **Campione Serie (top 15)**: Overflow (2020) · Joshiochi! A Girl Fell from the 2nd Floor (2018) · Harem Camp! (2022) · Kuro Gal ni Natta kara Shinyuu to Yattemita. (2021) · Secret Mission - Undercover Agents Never Back Down! (2023)
- **Campione Film (top 3)**: Belladonna (1973) · Mezzo Forte (2000) · Urotsukidōji I - La leggenda del Chojin (1989)
- **Analisi**: Il motore YACA filtra sempre adult=false in compileQuery: restano 1 serie a soglia 50 e 3 film. Non costruibile né desiderabile come scaffale pubblico.

### Yuri (Kitsu #42 · categoria: n/a)
- **Verdetto**: `skip`
- **Include**: 214564 `yuri`, 280003 `girls' love (gl)`, 207469 `shoujo-ai`
- **Exclude**: 198385 `hentai` (Contenuto pornografico esplicito (hentai) fuori target); 155477 `softcore` (Contenuto softcore non pertinente allo scaffale); 256466 `erotic` (Contenuto erotico non pertinente allo scaffale); 194008 `edited from tv series` (Montaggi cinematografici da serie TV (recap) esclusi per evitare duplicati); 12197 `compilation` (Compilation/riassunti esclusi); 274909 `recap` (Episodi o film recap esclusi); 15285 `spin off` (Spin-off esclusi per privilegiare le serie principali)
- **Totali misurati** (include-only → include+exclude, delta):
  - Serie `vote_count >= 50`: **20 → 17** (-3)
  - Serie `vote_count >= 20`: **53 → 47** (-6)
  - Film `vote_count >= 50`: **6 → 5** (-1)
- **Campione Serie (top 15)**: Lycoris Recoil (2022) · Gushing Over Magical Girls (2024) · YuruYuri: Happy Go Lily (2011) · Bloom into You (2018) · La rivoluzione di Utena (1997) · WataNare - Non esiste che ci mettiamo insieme… oppure sì? (2025) · Girls☆Musical Revue Starlight (2018) · Akuma no Riddle (2014) · Happy Sugar Life (2018) · Devil Lady (1998) · Mobile Suit Gundam: the Witch from Mercury (2022) · The Magical Revolution of the Reincarnated Princess and the Genius Young Lady (2023) · Izetta: The Last Witch (2016) · Vampire in the Garden (2022) · I'm in Love with the Villainess (2023)
- **Campione Film (top 5)**: Miss Kobayashi's Dragon Maid: A lonely dragon wants to be loved (2025) · Hana e Alice - Il caso di omicidio (2015) · Utena la fillette révolutionnaire - The movie: apocalisse adolescenziale (1999) · Kase-san and Morning Glories (2018) · Fragtime (2019)
- **Analisi**: Su TMDB coincide interamente con Shoujo Ai / Girls' Love (GL); sotto soglia minima (~18-48 TV, 5 film).

### Yaoi (Kitsu #43 · categoria: Yaoi)
- **Verdetto**: `skip`
- **Include**: 289844 `boys' love (bl)`, 240305 `gay romance`, 10180 `male homosexuality`
- **Exclude**: 198385 `hentai` (Contenuto pornografico esplicito (hentai) fuori target); 155477 `softcore` (Contenuto softcore non pertinente allo scaffale); 256466 `erotic` (Contenuto erotico non pertinente allo scaffale); 194008 `edited from tv series` (Montaggi cinematografici da serie TV (recap) esclusi per evitare duplicati); 12197 `compilation` (Compilation/riassunti esclusi); 274909 `recap` (Episodi o film recap esclusi); 15285 `spin off` (Spin-off esclusi per privilegiare le serie principali)
- **Totali misurati** (include-only → include+exclude, delta):
  - Serie `vote_count >= 50`: **6 → 6** (0)
  - Serie `vote_count >= 20`: **24 → 17** (-7)
  - Film `vote_count >= 50`: **6 → 6** (0)
- **Campione Serie (top 15)**: Given (2019) · Yuri!! on Ice (2016) · Go for It, Nakamura-kun!! (2026) · Sasaki to Miyano (2022) · L'estate in cui Hikaru è morto (2025) · Isekai Office Worker: The Other World's Books Depend on the Bean Counter (2026) · Tadaima, Okaeri (2024) · Cherry Magic! Thirty Years of Virginity Can Make You a Wizard?! (2024) · Twilight Out of Focus (2024) · No. 6 (2011) · Baban Baban Ban Vampire (2025) · Hitorijime My Hero (2017) · The Night Beyond the Tricornered Window (2021) · Sarazanmai (2019) · DRAMAtical Murder (2014)
- **Campione Film (top 6)**: Classmates (2016) · Given The Movie (2020) · Umibe no Étranger (2020) · Evangelion: 3.33 You Can (Not) Redo (2012) · Mask Danshi wa Koishitakunai noni (2023) · Sasaki and Miyano: Graduation (2023)
- **Analisi**: Su TMDB coincide con Shounen Ai / Boys' Love (BL); molto sotto soglia minima (~6-23 TV, 6 film).

### Anime Influenced (Kitsu #44 · categoria: Elements)
- **Verdetto**: `skip`
- **Include**: `[]` (nessuna mappatura)
- **Exclude**: `[]`
- **Misura**: 0 (non mappabile / contenitore)
- **Nota**: Per definizione indica animazione non giapponese in stile anime (Castlevania, Avatar, Arcane): nel sottoinsieme anime giapponese (lang=ja, genre=16) vale 0 titoli.

### Gender Bender (Kitsu #45 · categoria: Themes)
- **Verdetto**: `skip`
- **Include**: 274334 `gender bender`, 12090 `cross dressing`
- **Exclude**: 198385 `hentai` (Contenuto pornografico esplicito (hentai) escluso); 194008 `edited from tv series` (Montaggi cinematografici da serie TV (recap) esclusi per evitare duplicati); 12197 `compilation` (Compilation/riassunti esclusi); 274909 `recap` (Episodi o film recap esclusi); 15285 `spin off` (Spin-off esclusi per privilegiare le serie principali)
- **Totali misurati** (include-only → include+exclude, delta):
  - Serie `vote_count >= 50`: **8 → 8** (0)
  - Serie `vote_count >= 20`: **25 → 24** (-1)
  - Film `vote_count >= 50`: **2 → 2** (0)
- **Campione Serie (top 15)**: Maid-sama! - La doppia vita di Misaki (2010) · Welcome to Demon School! Iruma-kun (2019) · Host Club - Amore in affitto (2006) · Lady Oscar (1979) · La rivoluzione di Utena (1997) · The Weakest Tamer Began a Journey to Pick Up Trash (2024) · Paradise Kiss (2005) · Hana-Kimi (2026) · Blue Spring × Machine Gun (2015) · Princess Jellyfish (2010) · Hakata Tonkotsu Ramens (2018) · Senpai Is an Otokonoko (2024) · A Wild Last Boss Appeared! (2025) · Sarazanmai (2019) · Pretty Boy Detective Club (2021)
- **Campione Film (top 2)**: Asa Made Jugyou Chu! (2012) · Utena la fillette révolutionnaire - The movie: apocalisse adolescenziale (1999)
- **Analisi**: Micro-tema con soli ~8 titoli a soglia 50 (~24 a soglia 20); molto sotto la soglia minima.

### Doujinshi (Kitsu #46 · categoria: n/a)
- **Verdetto**: `skip`
- **Include**: `[]` (nessuna mappatura)
- **Exclude**: `[]`
- **Misura**: 0 (non mappabile / contenitore)
- **Nota**: Nessuna keyword equivalente esiste in TMDB (è un formato editoriale fan-made/autoprodotto, non un genere filmico/televisivo).

### Mahou Shoujo (Kitsu #47 · categoria: n/a)
- **Verdetto**: `skip`
- **Include**: 292887 `magical girl`, 192611 `precure`
- **Exclude**: 198385 `hentai` (Contenuto pornografico esplicito (hentai) fuori target); 155477 `softcore` (Contenuto softcore non pertinente allo scaffale); 256466 `erotic` (Contenuto erotico non pertinente allo scaffale); 195669 `ecchi` (Fanservice/ecchi escluso per mantenere pulito il campione); 9755 `parody` (Parodie escluse per non mescolare titoli comici/satirici in generi seri); 194008 `edited from tv series` (Montaggi cinematografici da serie TV (recap) esclusi per evitare duplicati); 12197 `compilation` (Compilation/riassunti esclusi); 274909 `recap` (Episodi o film recap esclusi); 15285 `spin off` (Spin-off esclusi per privilegiare le serie principali)
- **Totali misurati** (include-only → include+exclude, delta):
  - Serie `vote_count >= 50`: **18 → 12** (-6)
  - Serie `vote_count >= 20`: **32 → 21** (-11)
  - Film `vote_count >= 50`: **11 → 10** (-1)
- **Campione Serie (top 15)**: Pesca la tua carta Sakura (1998) · Sailor Moon (1992) · Sailor Moon Crystal (2014) · Puella Magi Madoka Magica (2011) · PPG Z - Superchicche alla riscossa (2006) · Magical Girl Site (2018) · Magica Doremì (1999) · Witch Craft Works (2014) · La rivoluzione di Utena (1997) · Mew Mew - Amiche vincenti (2002) · Girls☆Musical Revue Starlight (2018) · Mermaid Melody - Principesse sirene (2003) · Jeanne, la ladra del vento divino (1999) · Glitter Force (2012) · Pretty Cure (2004)
- **Campione Film (top 10)**: Card Captor Sakura: The Movie 2 - La carta sigillata (2000) · Pretty Guardian Sailor Moon Eternal: Il film - Parte 2 (2021) · Pretty Guardian Sailor Moon Eternal: Il film - Parte 1 (2021) · Puella Magi Madoka Magica: Parte 3 - La storia della ribellione (2013) · Sailor Moon R: The Movie - La promessa della rosa (1993) · Sailor Moon SS: The Movie - Il mistero dei sogni (1995) · Card Captor Sakura - The Movie (1999) · Sailor Moon S: The Movie - Il cristallo del cuore (1994) · Pretty Guardian Sailor Moon Cosmos: Il film - Parte 2 (2023) · Pretty Guardian Sailor Moon Cosmos: Il film - Parte 1 (2023)
- **Analisi**: Campione purissimo (Cardcaptor Sakura, Sailor Moon, Madoka Magica, Magica Doremì, Utena), ma sotto soglia minima (~12-21 TV, 10 film).

### Mahou Shounen (Kitsu #48 · categoria: n/a)
- **Verdetto**: `skip`
- **Include**: `[]` (nessuna mappatura)
- **Exclude**: `[]`
- **Misura**: 0 (non mappabile / contenitore)
- **Nota**: Nessuna keyword equivalente esiste in TMDB (sottogenere troppo di nicchia).

### Gore (Kitsu #49 · categoria: n/a)
- **Verdetto**: `skip`
- **Include**: 10292 `gore`, 183435 `bloodbath`, 13006 `torture`, 11181 `decapitation`, 284439 `blood`
- **Exclude**: 198385 `hentai` (Contenuto pornografico esplicito (hentai) fuori target); 155477 `softcore` (Contenuto softcore non pertinente allo scaffale); 256466 `erotic` (Contenuto erotico non pertinente allo scaffale); 195669 `ecchi` (Fanservice/ecchi escluso per mantenere pulito il campione); 9755 `parody` (Parodie escluse per non mescolare titoli comici/satirici in generi seri); 194008 `edited from tv series` (Montaggi cinematografici da serie TV (recap) esclusi per evitare duplicati); 12197 `compilation` (Compilation/riassunti esclusi); 274909 `recap` (Episodi o film recap esclusi); 15285 `spin off` (Spin-off esclusi per privilegiare le serie principali)
- **Totali misurati** (include-only → include+exclude, delta):
  - Serie `vote_count >= 50`: **53 → 41** (-12)
  - Serie `vote_count >= 20`: **58 → 45** (-13)
  - Film `vote_count >= 50`: **28 → 18** (-10)
- **Campione Serie (top 15)**: L'attacco dei giganti (2013) · Hunter x Hunter (2011) · Chainsaw Man (2022) · Dororo (2019) · Tokyo Ghoul (2014) · Vinland Saga (2019) · Kiseiju - L'ospite indesiderato (2014) · Berserk (1997) · That Time I Got Reincarnated as a Slime (2018) · KENGAN ASHURA (2019) · Another (2012) · Akame ga Kill! (2014) · Kaiju No. 8 (2024) · Hellsing Ultimate (2006) · Made in Abyss (2017)
- **Campione Film (top 10)**: Princess Mononoke (1997) · Demon Slayer - Il treno Mugen (2020) · Chainsaw Man: La storia di Reze (2025) · Vampire Hunter D - Bloodlust (2001) · Made in Abyss: Dawn of the Deep Soul (2020) · Berserk: L'epoca d'oro - Capitolo II: La conquista di Doldrey (2012) · Berserk: L'epoca d'oro - Capitolo I: L'uovo del re dominatore (2012) · Black Butler: Book of the Atlantic (2017) · Resident Evil - Damnation (2012) · Blood-C: The Last Dark (2012)
- **Analisi**: Sotto soglia minima (~41-45 TV, 18 film) e largamente sovrapposto a preset_anime_dark e battle shōnen violenti (AoT, Chainsaw Man, Tokyo Ghoul).

### Law (Kitsu #50 · categoria: n/a)
- **Verdetto**: `skip`
- **Include**: 284631 `law`, 10909 `lawyer`, 181145 `woman lawyer`, 33519 `courtroom`, 222517 `legal drama`
- **Exclude**: 198385 `hentai` (Contenuto pornografico esplicito (hentai) fuori target); 155477 `softcore` (Contenuto softcore non pertinente allo scaffale); 256466 `erotic` (Contenuto erotico non pertinente allo scaffale); 194008 `edited from tv series` (Montaggi cinematografici da serie TV (recap) esclusi per evitare duplicati); 12197 `compilation` (Compilation/riassunti esclusi); 274909 `recap` (Episodi o film recap esclusi); 15285 `spin off` (Spin-off esclusi per privilegiare le serie principali)
- **Totali misurati** (include-only → include+exclude, delta):
  - Serie `vote_count >= 50`: **1 → 1** (0)
  - Serie `vote_count >= 20`: **2 → 2** (0)
  - Film `vote_count >= 50`: **1 → 1** (0)
- **Campione Serie (top 15)**: Ace Attorney (2016) · Tiger & Bunny (2011)
- **Campione Film (top 1)**: Case Closed: Zero the Enforcer (2018)
- **Analisi**: Solo ~1-2 titoli anime in tutto il dataset TMDB: impossibile costruire uno scaffale.

### Cooking (Kitsu #51 · categoria: Themes)
- **Verdetto**: `skip`
- **Include**: 1918 `cooking`, 222083 `cooking competition`, 209125 `gourmet`, 1946 `restaurant`
- **Exclude**: 198385 `hentai` (Contenuto pornografico esplicito (hentai) fuori target); 155477 `softcore` (Contenuto softcore non pertinente allo scaffale); 256466 `erotic` (Contenuto erotico non pertinente allo scaffale); 195669 `ecchi` (Fanservice/ecchi escluso per mantenere pulito il campione); 194008 `edited from tv series` (Montaggi cinematografici da serie TV (recap) esclusi per evitare duplicati); 12197 `compilation` (Compilation/riassunti esclusi); 274909 `recap` (Episodi o film recap esclusi); 15285 `spin off` (Spin-off esclusi per privilegiare le serie principali)
- **Totali misurati** (include-only → include+exclude, delta):
  - Serie `vote_count >= 50`: **12 → 10** (-2)
  - Serie `vote_count >= 20`: **24 → 20** (-4)
  - Film `vote_count >= 50`: **1 → 1** (0)
- **Campione Serie (top 15)**: Dungeon Food (2024) · Campfire Cooking in Another World with my Absurd Skill (2023) · Kakuriyo Bed & Breakfast for Spirits (2018) · Laid-Back Camp (2018) · WORKING!! (2010) · Pass the Monster Meat, Milady! (2025) · Tamako Market (2013) · Tiny Little Life in the Woods (2018) · Restaurant to Another World (2017) · Sweetness & Lightning (2016) · If It's for My Daughter, I'd Even Defeat a Demon Lord (2019) · Cooking Master Boy (1997) · Dopo la pioggia (2018) · Kuma Kuma Kuma Bear (2020) · Welcome to the Outcast's Restaurant! (2025)
- **Campione Film (top 1)**: Dream 9 Toriko & One Piece & Dragon Ball Z Super Collaboration Special (2013)
- **Analisi**: Sottoinsieme di Food; solo ~10-20 serie TV e 1 film. Troppo piccolo.

### Mature (Kitsu #52 · categoria: n/a)
- **Verdetto**: `skip`
- **Include**: `[]` (nessuna mappatura)
- **Exclude**: `[]`
- **Misura**: 0 (non mappabile / contenitore)
- **Nota**: Etichetta di fascia d'età/rating, non un genere. 'mature' (155587) ha 1 titolo TV; il pubblico adulto anime è già coperto da preset_anime_seinen e preset_anime_dark.

### Medical (Kitsu #53 · categoria: n/a)
- **Verdetto**: `skip`
- **Include**: 258786 `medical`, 208788 `medical drama`, 13005 `doctor`, 11612 `hospital`, 180507 `medic`
- **Exclude**: 198385 `hentai` (Contenuto pornografico esplicito (hentai) fuori target); 155477 `softcore` (Contenuto softcore non pertinente allo scaffale); 256466 `erotic` (Contenuto erotico non pertinente allo scaffale); 195669 `ecchi` (Fanservice/ecchi escluso per mantenere pulito il campione); 194008 `edited from tv series` (Montaggi cinematografici da serie TV (recap) esclusi per evitare duplicati); 12197 `compilation` (Compilation/riassunti esclusi); 274909 `recap` (Episodi o film recap esclusi); 15285 `spin off` (Spin-off esclusi per privilegiare le serie principali)
- **Totali misurati** (include-only → include+exclude, delta):
  - Serie `vote_count >= 50`: **5 → 5** (0)
  - Serie `vote_count >= 20`: **8 → 7** (-1)
  - Film `vote_count >= 50`: **5 → 5** (0)
- **Campione Serie (top 15)**: Il monologo della Speziale (2023) · Monster (2004) · Another (2012) · Young Black Jack (2015) · The Brilliant Healer's New Life in the Shadows (2025) · Doctor Elise: The Royal Lady with the Lamp (2024) · Ameku M.D.: Doctor Detective (2025)
- **Campione Film (top 5)**: Il mio vicino Totoro (1988) · Voglio mangiare il tuo pancreas (2018) · Naruto Shippuden: Il film - Il maestro e il discepolo (2008) · One Piece - Il miracolo dei ciliegi in fiore (2008) · Black Jack - La sindrome di Moira (1996)
- **Analisi**: Solo ~5-7 serie e 5 film (Speziale, Monster, Black Jack); molto sotto soglia minima.

### Political (Kitsu #54 · categoria: n/a)
- **Verdetto**: `skip`
- **Include**: 6078 `politics`, 41282 `political intrigue `, 264792 `political`, 209817 `political thriller`, 298532 `political conspiracy`, 181659 `political corruption`
- **Exclude**: 198385 `hentai` (Contenuto pornografico esplicito (hentai) fuori target); 155477 `softcore` (Contenuto softcore non pertinente allo scaffale); 256466 `erotic` (Contenuto erotico non pertinente allo scaffale); 195669 `ecchi` (Fanservice/ecchi escluso per mantenere pulito il campione); 194008 `edited from tv series` (Montaggi cinematografici da serie TV (recap) esclusi per evitare duplicati); 12197 `compilation` (Compilation/riassunti esclusi); 274909 `recap` (Episodi o film recap esclusi); 15285 `spin off` (Spin-off esclusi per privilegiare le serie principali)
- **Totali misurati** (include-only → include+exclude, delta):
  - Serie `vote_count >= 50`: **23 → 22** (-1)
  - Serie `vote_count >= 20`: **29 → 28** (-1)
  - Film `vote_count >= 50`: **8 → 8** (0)
- **Campione Serie (top 15)**: L'attacco dei giganti (2013) · Fullmetal Alchemist: Brotherhood (2009) · Il monologo della Speziale (2023) · Code Geass: Lelouch of the Rebellion (2006) · Akame ga Kill! (2014) · Fullmetal Alchemist (2003) · Saga of Tanya the Evil (2017) · Akatsuki no Yona (2014) · Devilman Crybaby (2018) · Lady Oscar (1979) · Rurouni Kenshin (2023) · Legend of the Galactic Heroes (1988) · Nippon Sangoku - I tre regni del Giappone (2026) · Gate (2015) · Aldnoah.Zero (2014)
- **Campione Film (top 8)**: Saga of Tanya the Evil Movie (2019) · Overlord: Il film - Capitolo del Santo Regno (2024) · Le rose di Versailles - Lady Oscar (2025) · Le Ali di Honneamise (1987) · Eden of the East Movie I: The King of Eden (2009) · Eden of the East Movie II: Paradise Lost (2010) · Kingsglaive: Final Fantasy XV (2016) · Ghost in the Shell: The Rising (2015)
- **Analisi**: Campione valido (AoT, FMA, Code Geass, Tanya, Legend of the Galactic Heroes, ACCA), ma sotto soglia 60 (~22-28 TV, 8 film).

### Tokusatsu (Kitsu #55 · categoria: n/a)
- **Verdetto**: `skip`
- **Include**: 317204 `tokusatsu`, 291531 `henshin heroes`, 283145 `sentai`, 281450 `ultraman`
- **Exclude**: 198385 `hentai` (Contenuto pornografico esplicito (hentai) fuori target); 155477 `softcore` (Contenuto softcore non pertinente allo scaffale); 256466 `erotic` (Contenuto erotico non pertinente allo scaffale); 194008 `edited from tv series` (Montaggi cinematografici da serie TV (recap) esclusi per evitare duplicati); 12197 `compilation` (Compilation/riassunti esclusi); 274909 `recap` (Episodi o film recap esclusi); 15285 `spin off` (Spin-off esclusi per privilegiare le serie principali)
- **Totali misurati** (include-only → include+exclude, delta):
  - Serie `vote_count >= 50`: **16 → 16** (0)
  - Serie `vote_count >= 20`: **26 → 26** (0)
  - Film `vote_count >= 50`: **0 → 0** (0)
- **Campione Serie (top 15)**: Sailor Moon (1992) · Sailor Moon Crystal (2014) · Kill la Kill (2013) · Puella Magi Madoka Magica (2011) · Gushing Over Magical Girls (2024) · Tekkaman Blade (1992) · Gatchaman - La Battaglia dei pianeti (1972) · Am I Actually the Strongest? (2023) · Ore Twintail ni Narimasu (2014) · SSSS.GRIDMAN (2018) · SSSS.DYNAZENON (2021) · Ultraman (2019) · Love After World Domination (2022) · Squalificati - Ranger Reject (2024) · Bubblegum Crisis (1987)
- **Analisi**: Genere prevalentemente live-action: in animazione giapponese conta solo ~16-26 serie e mescola Magical Girl per la keyword condivisa 'henshin heroes' (291531).

### Youth (Kitsu #56 · categoria: n/a)
- **Verdetto**: `skip`
- **Include**: `[]` (nessuna mappatura)
- **Exclude**: `[]`
- **Misura**: 0 (non mappabile / contenitore)
- **Nota**: Etichetta anagrafica/contenitore, non un genere: anche usando 'coming of age'/'youth'/'delinquent' mescola indiscriminatamente Demon Slayer, Hunter x Hunter, Black Clover e shōjo.

### Workplace (Kitsu #57 · categoria: n/a)
- **Verdetto**: `skip`
- **Include**: 6282 `workplace`, 3640 `work`, 285339 `japanese workplace`, 210605 `workplace comedy`, 212796 `workplace romance`, 299673 `office lady (ol)`, 323554 `salaryman`, 1438 `office`, 268806 `office worker`
- **Exclude**: 198385 `hentai` (Contenuto pornografico esplicito (hentai) fuori target); 155477 `softcore` (Contenuto softcore non pertinente allo scaffale); 256466 `erotic` (Contenuto erotico non pertinente allo scaffale); 195669 `ecchi` (Fanservice/ecchi escluso per mantenere pulito il campione); 194008 `edited from tv series` (Montaggi cinematografici da serie TV (recap) esclusi per evitare duplicati); 12197 `compilation` (Compilation/riassunti esclusi); 274909 `recap` (Episodi o film recap esclusi); 15285 `spin off` (Spin-off esclusi per privilegiare le serie principali)
- **Totali misurati** (include-only → include+exclude, delta):
  - Serie `vote_count >= 50`: **25 → 23** (-2)
  - Serie `vote_count >= 20`: **53 → 46** (-7)
  - Film `vote_count >= 50`: **3 → 3** (0)
- **Campione Serie (top 15)**: Il monologo della Speziale (2023) · Miss Kobayashi's Dragon Maid (2017) · Higehiro: After Being Rejected, I Shaved and Took in a High School Runaway (2021) · Blend · S (2017) · Ascendance of a Bookworm (2019) · Smoking Behind the Supermarket with You (2026) · Wotakoi - L'amore è complicato per gli otaku (2018) · Snow White with the Red Hair (2015) · Spice and Wolf (2008) · Aggretsuko (2018) · Spice and Wolf: MERCHANT MEETS THE WISE WOLF (2024) · SHIROBAKO (2014) · WORKING!! (2010) · I Can't Understand What My Husband Is Saying (2014) · Amagi Brilliant Park (2014)
- **Campione Film (top 3)**: Violet Evergarden: Eternity and the Auto Memory Doll (2019) · Someone's Gaze (2013) · Pompo, la cinefila (2021)
- **Analisi**: Campione molto coerente (Speziale, Dragon Maid, Wotakoi, Aggretsuko, Shirobako, Working!!, Spice and Wolf), ma sotto soglia 60 (~23-46 TV, 3 film).

### Crime (Kitsu #58 · categoria: Themes)
- **Verdetto**: `skip`
- **Include**: 323114 `crime`, 10291 `organized crime`, 10391 `mafia`, 1794 `yakuza`, 209853 `cybercrime`, 189402 `crime investigation`, 10726 `gang`, 9826 `murder`, 158992 `gentleman thief`, 9727 `thief`
- **Exclude**: 198385 `hentai` (Contenuto pornografico esplicito (hentai) fuori target); 155477 `softcore` (Contenuto softcore non pertinente allo scaffale); 256466 `erotic` (Contenuto erotico non pertinente allo scaffale); 195669 `ecchi` (Fanservice/ecchi escluso per mantenere pulito il campione); 9755 `parody` (Parodie escluse per non mescolare titoli comici/satirici in generi seri); 194008 `edited from tv series` (Montaggi cinematografici da serie TV (recap) esclusi per evitare duplicati); 12197 `compilation` (Compilation/riassunti esclusi); 274909 `recap` (Episodi o film recap esclusi); 15285 `spin off` (Spin-off esclusi per privilegiare le serie principali)
- **Totali misurati** (include-only → include+exclude, delta):
  - Serie `vote_count >= 50`: **49 → 45** (-4)
  - Serie `vote_count >= 20`: **70 → 64** (-6)
  - Film `vote_count >= 50`: **44 → 40** (-4)
- **Campione Serie (top 15)**: Death Note (2006) · Hunter x Hunter (2011) · Erased (2016) · Tokyo Ghoul (2014) · Banana Fish (2018) · The Promised Neverland (2019) · Akame ga Kill! (2014) · La via del grembiule - Lo yakuza casalingo (2021) · Bungou Stray Dogs (2016) · Ghost in the Shell: Stand Alone Complex (2002) · Death Parade (2015) · Black Lagoon (2006) · Nisekoi (2014) · Hunter x Hunter (1999) · Moriarty the Patriot (2020)
- **Campione Film (top 10)**: Lupin III - Il castello di Cagliostro (1979) · Summer Wars (2009) · Redline (2009) · Ghost in the Shell: L'attacco dei cyborg (2004) · Bungo Stray Dogs: Dead Apple (2018) · Ghost in the Shell 2.0 (2008) · Tekkonkinkreet - Soli contro tutti (2006) · Lupin the IIIrd - Uno schizzo di sangue per Goemon Ishikawa (2017) · Ghost in the Shell: Stand Alone Complex - Solid State Society (2007) · Lupin III - The First (2019)
- **Analisi**: Include 'murder' (9826) e 'thief' (9727) per arrivare a ~64 TV a soglia 20, ma sporca il campione con Hunter x Hunter, Nisekoi e Summer Wars. Senza queste keyword scende sotto 50.

### Zombies (Kitsu #59 · categoria: n/a)
- **Verdetto**: `skip`
- **Include**: 12377 `zombie`, 186565 `zombie apocalypse`
- **Exclude**: 198385 `hentai` (Contenuto pornografico esplicito (hentai) fuori target); 155477 `softcore` (Contenuto softcore non pertinente allo scaffale); 256466 `erotic` (Contenuto erotico non pertinente allo scaffale); 195669 `ecchi` (Fanservice/ecchi escluso per mantenere pulito il campione); 9755 `parody` (Parodie escluse per non mescolare titoli comici/satirici in generi seri); 194008 `edited from tv series` (Montaggi cinematografici da serie TV (recap) esclusi per evitare duplicati); 12197 `compilation` (Compilation/riassunti esclusi); 274909 `recap` (Episodi o film recap esclusi); 15285 `spin off` (Spin-off esclusi per privilegiare le serie principali)
- **Totali misurati** (include-only → include+exclude, delta):
  - Serie `vote_count >= 50`: **12 → 8** (-4)
  - Serie `vote_count >= 20`: **14 → 9** (-5)
  - Film `vote_count >= 50`: **7 → 6** (-1)
- **Campione Serie (top 15)**: Hellsing Ultimate (2006) · Hellsing (2001) · RESIDENT EVIL: Infinite Darkness (2021) · Gakkougurashi! (2015) · Zom 100: Bucket List of the Dead (2023) · Onimusha (2023) · Kabaneri of the Iron Fortress (2016) · Blood Blockade Battlefront (2015) · Sarazanmai (2019)
- **Campione Film (top 6)**: Resident Evil - L'isola della morte (2023) · Black Butler: Book of the Atlantic (2017) · Resident Evil - Vendetta (2017) · Resident Evil - Damnation (2012) · Kabaneri of the Iron Fortress: The Battle of Unato (2019) · Resident Evil: Degeneration (2008)
- **Analisi**: Solo ~8-9 serie e 6 film (Hellsing, Kabaneri, Zom 100, Resident Evil): sotto soglia minima.

### Documentary (Kitsu #60 · categoria: n/a)
- **Verdetto**: `skip`
- **Include**: `[]` (nessuna mappatura)
- **Exclude**: `[]`
- **Misura**: 0 (non mappabile / contenitore)
- **Nota**: Zero anime con keyword 'documentary' (282080) nel dataset TMDB: il documentario è un formato non-fiction estraneo al catalogo anime.

### Family (Kitsu #61 · categoria: Themes)
- **Verdetto**: `skip`
- **Include**: 18035 `family`, 235636 `family life`, 248927 `found family`, 10235 `family relationships`, 10041 `dysfunctional family`, 188849 `japanese family`, 328555 `family bonds`
- **Exclude**: 198385 `hentai` (Contenuto pornografico esplicito (hentai) fuori target); 155477 `softcore` (Contenuto softcore non pertinente allo scaffale); 256466 `erotic` (Contenuto erotico non pertinente allo scaffale); 195669 `ecchi` (Fanservice/ecchi escluso per mantenere pulito il campione); 194008 `edited from tv series` (Montaggi cinematografici da serie TV (recap) esclusi per evitare duplicati); 12197 `compilation` (Compilation/riassunti esclusi); 274909 `recap` (Episodi o film recap esclusi); 15285 `spin off` (Spin-off esclusi per privilegiare le serie principali)
- **Totali misurati** (include-only → include+exclude, delta):
  - Serie `vote_count >= 50`: **33 → 30** (-3)
  - Serie `vote_count >= 20`: **56 → 52** (-4)
  - Film `vote_count >= 50`: **15 → 15** (0)
- **Campione Serie (top 15)**: SPY×FAMILY (2022) · DARLING in the FRANXX (2018) · The Rising of the Shield Hero (2019) · Erased (2016) · Miss Kobayashi's Dragon Maid (2017) · Clannad (2007) · Takopi's Original Sin (2025) · Welcome to Demon School! Iruma-kun (2019) · Sakamoto Days (2025) · Il mio matrimonio felice (2023) · Usagi Drop (2011) · Fruits Basket (2019) · Moominland, un mondo di serenità (1990) · Un marzo da leoni (2016) · Kakushigoto (2020)
- **Campione Film (top 10)**: Demon Slayer - Il treno Mugen (2020) · Ponyo sulla scogliera (2008) · Maquia - Adorniamo il mattino degli addii con i fiori promessi (2018) · In questo angolo di mondo (2016) · Pioggia di ricordi (1991) · Miss Kobayashi's Dragon Maid: A lonely dragon wants to be loved (2025) · Una lettera per Momo (2012) · SPY x FAMILY CODE: White (2023) · Mirai (2018) · I miei vicini Yamada (1999)
- **Analisi**: Sotto soglia 60 (~30-52 TV, 15 film) e contaminato da titoli drammatici/dark tramite 'dysfunctional family' e 'found family' (DARLING in the FRANXX, Takopi's Original Sin).

### Food (Kitsu #62 · categoria: n/a)
- **Verdetto**: `skip`
- **Include**: 10637 `food`, 1918 `cooking`, 209125 `gourmet`, 1946 `restaurant`, 222083 `cooking competition`, 157748 `fast food`, 280027 `food culture`
- **Exclude**: 198385 `hentai` (Contenuto pornografico esplicito (hentai) fuori target); 155477 `softcore` (Contenuto softcore non pertinente allo scaffale); 256466 `erotic` (Contenuto erotico non pertinente allo scaffale); 195669 `ecchi` (Fanservice/ecchi escluso per mantenere pulito il campione); 194008 `edited from tv series` (Montaggi cinematografici da serie TV (recap) esclusi per evitare duplicati); 12197 `compilation` (Compilation/riassunti esclusi); 274909 `recap` (Episodi o film recap esclusi); 15285 `spin off` (Spin-off esclusi per privilegiare le serie principali)
- **Totali misurati** (include-only → include+exclude, delta):
  - Serie `vote_count >= 50`: **15 → 13** (-2)
  - Serie `vote_count >= 20`: **32 → 28** (-4)
  - Film `vote_count >= 50`: **1 → 1** (0)
- **Campione Serie (top 15)**: Dungeon Food (2024) · Campfire Cooking in Another World with my Absurd Skill (2023) · Kakuriyo Bed & Breakfast for Spirits (2018) · Laid-Back Camp (2018) · A Realist Hero's Kingdom Restoration Chronicle (2021) · The Devil is a Part-Timer! (2013) · WORKING!! (2010) · Pass the Monster Meat, Milady! (2025) · Tamako Market (2013) · Tiny Little Life in the Woods (2018) · Restaurant to Another World (2017) · Sweetness & Lightning (2016) · mono (2025) · If It's for My Daughter, I'd Even Defeat a Demon Lord (2019) · Toriko (2011)
- **Campione Film (top 1)**: Dream 9 Toriko & One Piece & Dragon Ball Z Super Collaboration Special (2013)
- **Analisi**: Campione pulito (Dungeon Food, Campfire Cooking, Laid-Back Camp, Restaurant to Another World), ma solo ~13-28 TV e 1 film: troppo piccolo.

### Friendship (Kitsu #63 · categoria: Themes)
- **Verdetto**: `skip`
- **Include**: `[]` (nessuna mappatura)
- **Exclude**: `[]`
- **Misura**: 0 (non mappabile / contenitore)
- **Nota**: Tema trasversale/trope di quasi tutti gli shōnen e slice of life, non un genere: mapparlo su 'friendship' (6054) produce un clone di preset_anime_shonen (One Piece, HxH, DBZ, Bleach).

### Tragedy (Kitsu #64 · categoria: n/a)
- **Verdetto**: `skip`
- **Include**: 10614 `tragedy`, 160234 `family tragedy`
- **Exclude**: 198385 `hentai` (Contenuto pornografico esplicito (hentai) fuori target); 155477 `softcore` (Contenuto softcore non pertinente allo scaffale); 256466 `erotic` (Contenuto erotico non pertinente allo scaffale); 195669 `ecchi` (Fanservice/ecchi escluso per mantenere pulito il campione); 9755 `parody` (Parodie escluse per non mescolare titoli comici/satirici in generi seri); 194008 `edited from tv series` (Montaggi cinematografici da serie TV (recap) esclusi per evitare duplicati); 12197 `compilation` (Compilation/riassunti esclusi); 274909 `recap` (Episodi o film recap esclusi); 15285 `spin off` (Spin-off esclusi per privilegiare le serie principali)
- **Totali misurati** (include-only → include+exclude, delta):
  - Serie `vote_count >= 50`: **75 → 65** (-10)
  - Serie `vote_count >= 20`: **95 → 83** (-12)
  - Film `vote_count >= 50`: **23 → 18** (-5)
- **Campione Serie (top 15)**: L'attacco dei giganti (2013) · Demon Slayer: Kimetsu no Yaiba (2019) · Jujutsu Kaisen (2020) · Hunter x Hunter (2011) · Bugie d'aprile (2014) · Tokyo Ghoul (2014) · Banana Fish (2018) · Violet Evergarden (2018) · Kiseiju - L'ospite indesiderato (2014) · Steins;Gate (2011) · The Promised Neverland (2019) · Given (2019) · Another (2012) · Akame ga Kill! (2014) · Fullmetal Alchemist (2003)
- **Campione Film (top 10)**: Your Name. (2016) · Demon Slayer - Il treno Mugen (2020) · Chainsaw Man: La storia di Reze (2025) · Voglio mangiare il tuo pancreas (2018) · Jujutsu Kaisen 0 - Il film (2021) · Maquia - Adorniamo il mattino degli addii con i fiori promessi (2018) · Rascal Does Not Dream of a Dreaming Girl (2019) · Evangelion: 2.22 You Can (Not) Advance (2009) · Given The Movie (2020) · Ninja Scroll (1993)
- **Analisi**: Tag tonale che pesca soprattutto dark shōnen e drammi (AoT, Demon Slayer, JJK, Your Lie in April, Banana Fish); si sovrappone a preset_anime_drama e preset_anime_dark.

### Isekai (Kitsu #65 · categoria: Setting)
- **Verdetto**: `duplicate of preset_anime_isekai`
- **Include**: 237451 `isekai`, 291482 `reverse isekai`, 33465 `parallel world`, 227624 `other world`
- **Exclude**: 198385 `hentai` (Contenuto pornografico esplicito (hentai) fuori target); 155477 `softcore` (Contenuto softcore non pertinente allo scaffale); 256466 `erotic` (Contenuto erotico non pertinente allo scaffale); 195669 `ecchi` (Fanservice/ecchi escluso per mantenere pulito il campione); 9755 `parody` (Parodie escluse per non mescolare titoli comici/satirici in generi seri); 194008 `edited from tv series` (Montaggi cinematografici da serie TV (recap) esclusi per evitare duplicati); 12197 `compilation` (Compilation/riassunti esclusi); 274909 `recap` (Episodi o film recap esclusi); 15285 `spin off` (Spin-off esclusi per privilegiare le serie principali)
- **Totali misurati** (include-only → include+exclude, delta):
  - Serie `vote_count >= 50`: **119 → 98** (-21)
  - Serie `vote_count >= 20`: **173 → 143** (-30)
  - Film `vote_count >= 50`: **24 → 22** (-2)
- **Campione Serie (top 15)**: InuYasha (2000) · The Rising of the Shield Hero (2019) · Sword Art Online (2012) · That Time I Got Reincarnated as a Slime (2018) · Miss Kobayashi's Dragon Maid (2017) · Arifureta - Il più forte del mondo con un mestiere comune (2019) · The Familiar of Zero (2006) · Digimon: Digital Monsters (1999) · Re:ZERO -Starting Life in Another World- (2016) · Digimon Tamers (2001) · TSUKIMICHI -Moonlit Fantasy- (2021) · Saga of Tanya the Evil (2017) · Welcome to Demon School! Iruma-kun (2019) · Campfire Cooking in Another World with my Absurd Skill (2023) · I Got a Cheat Skill in Another World and Became Unrivaled in The Real World, Too (2023)
- **Campione Film (top 10)**: La città incantata (2001) · Paprika - Sognando un sogno (2006) · Miyo - Un amore felino (2020) · Il ragazzo e l'airone (2023) · The Seven Deadly Sins the Movie: Prisoners of the Sky (2018) · Saga of Tanya the Evil Movie (2019) · Overlord: Il film - Capitolo del Santo Regno (2024) · That Time I Got Reincarnated as a Slime the Movie: Scarlet Bond (2022) · Miss Kobayashi's Dragon Maid: A lonely dragon wants to be loved (2025) · Re:ZERO -Starting Life in Another World- Memory Snow (2018)
- **Analisi**: Già coperto da preset_anime_isekai (keyword 237451). L'aggiunta di 'parallel world'/'other world' espande leggermente rispetto al solo 237451 (InuYasha, Digimon).

---

## Tabella riepilogativa

| Kitsu genre | Include keywords | Excludes | Total (TV@50 / TV@20 / Film@50) | Verdict |
|---|---|---|---|---|
| Action | 14643:battle, 14955:fighting, 1721:fight, 18543:combat, 12371:gunfight, 1400:swordplay, 779:martial arts, 156159:martial arts tournament, 188955:hand to hand combat | 198385:hentai, 155477:softcore, 256466:erotic, 195669:ecchi, 9755:parody, 194008:edited from tv series, 12197:compilation, 274909:recap, 15285:spin off | 111 / 162 / 76 | `duplicate of preset_anime_action` |
| Adventure | 322942:adventure, 175428:adventurer, 207372:quest, 189092:journey, 9935:travel | 198385:hentai, 155477:softcore, 256466:erotic, 195669:ecchi, 9755:parody, 194008:edited from tv series, 12197:compilation, 274909:recap, 15285:spin off | 140 / 165 / 69 | `duplicate of preset_anime_action` |
| Comedy | 9253:slapstick comedy, 10123:dark comedy, 9799:romcom, 294012:love comedy, 155722:teen comedy, 210605:workplace comedy, 4553:black humor, 210710:absurdist, 345821:surreal comedy | 198385:hentai, 155477:softcore, 256466:erotic, 195669:ecchi, 194008:edited from tv series, 12197:compilation, 274909:recap, 15285:spin off | 74 / 120 / 4 | `duplicate of preset_anime_comedy` |
| Drama | 10614:tragedy, 190142:angst, 311315:dramatic, 309029:psychological drama, 193400:teen drama, 325835:melodramatic, 304976:romantic drama | 198385:hentai, 155477:softcore, 256466:erotic, 195669:ecchi, 9755:parody, 194008:edited from tv series, 12197:compilation, 274909:recap, 15285:spin off | 84 / 114 / 24 | `duplicate of preset_anime_drama` |
| Sci-Fi | 12190:cyberpunk, 9882:space, 161176:space opera, 3801:space travel, 3388:space colony, 2902:space battle, 196483:space pirate, 252634:outer space, 252937:spaceship, 14909:alien invasion, 310:artificial intelligence (a.i.), 803:android, 679:cyborg, 298591:military sci-fi, 384393:sci fi, 9685:futuristic, 2964:future, 209853:cybercrime, 10046:mecha | 198385:hentai, 155477:softcore, 256466:erotic, 195669:ecchi, 9755:parody, 194008:edited from tv series, 12197:compilation, 274909:recap, 15285:spin off | 100 / 181 / 88 | `shelf` |
| Space | 9882:space, 3801:space travel, 161176:space opera, 3388:space colony, 2902:space battle, 196483:space pirate, 252634:outer space, 252937:spaceship | 198385:hentai, 155477:softcore, 256466:erotic, 9755:parody, 194008:edited from tv series, 12197:compilation, 274909:recap, 15285:spin off | 26 / 41 / 17 | `skip` |
| Mystery | 316332:mystery, 703:detective, 207046:murder mystery, 5340:investigation, 258549:psychological mystery, 158927:police investigation, 189402:crime investigation | 198385:hentai, 155477:softcore, 256466:erotic, 195669:ecchi, 9755:parody, 194008:edited from tv series, 12197:compilation, 274909:recap, 15285:spin off | 44 / 68 / 36 | `shelf` |
| Magic | 2343:magic, 292887:magical girl, 291549:magic school, 616:witch, 177912:wizard, 15252:magical object, 195269:magical creature | 198385:hentai, 155477:softcore, 256466:erotic, 195669:ecchi, 9755:parody, 194008:edited from tv series, 12197:compilation, 274909:recap, 15285:spin off, 237451:isekai | 114 / 194 / 52 | `shelf` |
| Supernatural | 6152:supernatural, 196509:youkai, 15001:demon, 162846:ghost, 3133:vampire, 13153:spirit, 251513:supernatural power, 290492:supernatural ability | 198385:hentai, 155477:softcore, 256466:erotic, 195669:ecchi, 9755:parody, 194008:edited from tv series, 12197:compilation, 274909:recap, 15285:spin off, 237451:isekai | 172 / 277 / 87 | `shelf` |
| Police | 6149:police, 158927:police investigation, 15090:police officer, 15167:police detective, 237369:police pursuit, 222364:a.d. police | 198385:hentai, 155477:softcore, 256466:erotic, 195669:ecchi, 9755:parody, 194008:edited from tv series, 12197:compilation, 274909:recap, 15285:spin off | 19 / 39 / 17 | `skip` |
| Fantasy | 170362:fantasy world, 293198:fantasy, 177895:dark fantasy, 298549:urban fantasy, 211227:high fantasy, 234213:sword and sorcery, 298517:science fantasy, 311921:portal fantasy | 198385:hentai, 155477:softcore, 256466:erotic, 195669:ecchi, 9755:parody, 194008:edited from tv series, 12197:compilation, 274909:recap, 15285:spin off, 237451:isekai | 137 / 192 / 29 | `shelf` |
| Sports | 6075:sports, 8635:high school sports, 300423:team sports, 192790:combat sports, 1480:baseball, 13042:football (soccer), 6496:basketball, 5605:volleyball, 1488:tennis, 209476:boxing | 198385:hentai, 155477:softcore, 256466:erotic, 195669:ecchi, 194008:edited from tv series, 12197:compilation, 274909:recap, 15285:spin off, 287664:idol | 31 / 64 / 11 | `duplicate of preset_anime_sports` |
| Romance | 9840:romance, 269719:high school romance, 188237:teenage romance, 212760:interspecies romance, 212796:workplace romance, 294012:love comedy, 304976:romantic drama, 157303:first love | 198385:hentai, 155477:softcore, 256466:erotic, 195669:ecchi, 9194:harem, 289844:boys' love (bl), 214564:yuri, 280003:girls' love (gl), 207469:shoujo-ai, 194008:edited from tv series, 12197:compilation, 274909:recap, 15285:spin off | 194 / 311 / 32 | `shelf` |
| Cars | 286354:cars, 830:car race, 10931:drifting, 9666:street race, 298953:car racing | 198385:hentai, 155477:softcore, 256466:erotic, 194008:edited from tv series, 12197:compilation, 274909:recap, 15285:spin off | 3 / 5 / 5 | `skip` |
| Slice of Life | 9914:slice of life, 291483:iyashikei | 198385:hentai, 155477:softcore, 256466:erotic, 195669:ecchi, 194008:edited from tv series, 12197:compilation, 274909:recap, 15285:spin off, 6075:sports, 14643:battle | 181 / 351 / 42 | `duplicate of preset_anime_slice_of_life` |
| Racing | 10039:racing, 830:car race, 10931:drifting, 242128:motorsport, 9666:street race, 298953:car racing | 198385:hentai, 155477:softcore, 256466:erotic, 194008:edited from tv series, 12197:compilation, 274909:recap, 15285:spin off | 3 / 5 / 4 | `skip` |
| Horror | 315058:horror, 283085:body horror, 295907:psychological horror, 256183:supernatural horror, 50009:survival horror, 215959:cosmic horror, 227581:animated horror, 250593:horror anthology, 12377:zombie | 198385:hentai, 155477:softcore, 256466:erotic, 195669:ecchi, 9755:parody, 194008:edited from tv series, 12197:compilation, 274909:recap, 15285:spin off, 207826:shounen | 43 / 61 / 20 | `skip` |
| Psychological | 272553:psychological, 12565:psychological thriller, 309029:psychological drama, 295907:psychological horror, 258549:psychological mystery, 319638:psychological trauma | 198385:hentai, 155477:softcore, 256466:erotic, 195669:ecchi, 9755:parody, 194008:edited from tv series, 12197:compilation, 274909:recap, 15285:spin off | 72 / 101 / 20 | `duplicate of preset_anime_dark` |
| Thriller | 316362:thriller, 12565:psychological thriller, 218132:cyber thriller, 209817:political thriller, 298530:conspiracy thriller, 252204:revenge thriller, 302132:action thriller | 198385:hentai, 155477:softcore, 256466:erotic, 195669:ecchi, 9755:parody, 194008:edited from tv series, 12197:compilation, 274909:recap, 15285:spin off | 17 / 22 / 9 | `skip` |
| Martial Arts | 779:martial arts, 156159:martial arts tournament, 14731:martial arts master, 156162:martial arts training, 9917:mixed martial arts (mma), 780:kung fu | 198385:hentai, 155477:softcore, 256466:erotic, 195669:ecchi, 9755:parody, 194008:edited from tv series, 12197:compilation, 274909:recap, 15285:spin off | 39 / 53 / 36 | `duplicate of preset_anime_shonen` |
| Super Power | 33637:super power, 9815:psychic power, 251513:supernatural power, 290492:supernatural ability | 198385:hentai, 155477:softcore, 256466:erotic, 195669:ecchi, 9755:parody, 194008:edited from tv series, 12197:compilation, 274909:recap, 15285:spin off | 78 / 108 / 35 | `duplicate of preset_anime_shonen` |
| School | — | — | 0 / 0 / 0 | `skip` |
| Ecchi | 195669:ecchi | 198385:hentai, 194008:edited from tv series, 12197:compilation, 274909:recap, 15285:spin off | 152 / 238 / 15 | `shelf` |
| Vampire | 3133:vampire, 9259:vampire hunter (slayer), 9668:child vampire, 241662:human vampire relationship, 342966:vampire hunter | 198385:hentai, 155477:softcore, 256466:erotic, 195669:ecchi, 194008:edited from tv series, 12197:compilation, 274909:recap, 15285:spin off | 23 / 34 / 5 | `skip` |
| Historical | 15126:historical, 190446:edo period, 194424:sengoku period, 230462:meiji period, 312229:bakumatsu, 198754:feudal japan, 12995:historical fiction, 15060:period drama, 298506:historical fantasy | 198385:hentai, 155477:softcore, 256466:erotic, 195669:ecchi, 9755:parody, 194008:edited from tv series, 12197:compilation, 274909:recap, 15285:spin off | 40 / 72 / 17 | `shelf` |
| Military | 162365:military, 298591:military sci-fi, 5947:military service, 158987:post war, 4409:military base, 191316:military unit, 202396:military operation, 190337:child soldier, 1956:world war ii | 198385:hentai, 155477:softcore, 256466:erotic, 195669:ecchi, 9755:parody, 194008:edited from tv series, 12197:compilation, 274909:recap, 15285:spin off | 50 / 63 / 26 | `shelf` |
| Dementia | 9887:surrealism, 3307:surreal, 15216:avant-garde, 292792:experimental surrealism | 198385:hentai, 155477:softcore, 256466:erotic, 194008:edited from tv series, 12197:compilation, 274909:recap, 15285:spin off | 8 / 12 / 14 | `skip` |
| Mecha | 10046:mecha, 10891:giant robot, 211628:real robot, 211713:super robot, 11272:piloted robot, 288168:gundam, 207473:cyber & mecha | 198385:hentai, 155477:softcore, 256466:erotic, 9755:parody, 194008:edited from tv series, 12197:compilation, 274909:recap, 15285:spin off, 235790:japanese high school, 10541:curse, 347667:otome game | 52 / 106 / 32 | `duplicate of preset_anime_mecha` |
| Demons | 15001:demon, 308000:demon lord, 186425:demon hunter, 279745:demon slayer, 161261:demonic possession | 198385:hentai, 155477:softcore, 256466:erotic, 195669:ecchi, 9755:parody, 194008:edited from tv series, 12197:compilation, 274909:recap, 15285:spin off | 65 / 91 / 30 | `shelf` |
| Samurai | 1462:samurai, 194424:sengoku period, 312229:bakumatsu | 198385:hentai, 155477:softcore, 256466:erotic, 195669:ecchi, 9755:parody, 194008:edited from tv series, 12197:compilation, 274909:recap, 15285:spin off | 13 / 32 / 10 | `skip` |
| Harem | 9194:harem, 238374:reverse harem, 286323:male harem | 198385:hentai, 155477:softcore, 256466:erotic, 194008:edited from tv series, 12197:compilation, 274909:recap, 15285:spin off | 123 / 183 / 6 | `shelf` |
| Music | 283297:music, 5783:classical music, 4048:musician, 4344:musical, 287664:idol, 251523:idol group, 18001:rock band, 311916:band, 164060:girl band, 11700:rock music, 210543:traditional music, 6383:music competition, 6031:music instrument, 159868:playing piano, 953:guitar, 290799:idol anime | 198385:hentai, 155477:softcore, 256466:erotic, 195669:ecchi, 194008:edited from tv series, 12197:compilation, 274909:recap, 15285:spin off | 20 / 42 / 16 | `skip` |
| Parody | 9755:parody, 355341:genre parody, 320517:sci-fi parody | 198385:hentai, 155477:softcore, 256466:erotic, 194008:edited from tv series, 12197:compilation, 274909:recap, 15285:spin off | 42 / 80 / 4 | `shelf` |
| Shoujo Ai | 280003:girls' love (gl), 214564:yuri, 207469:shoujo-ai | 198385:hentai, 155477:softcore, 256466:erotic, 194008:edited from tv series, 12197:compilation, 274909:recap, 15285:spin off | 17 / 47 / 5 | `skip` |
| Game | 18249:game, 282:video game, 236580:mmorpg, 1317:card game, 224987:trading card game, 295702:death game, 10439:gamer, 347667:otome game, 239067:shogi, 155633:mahjong | 198385:hentai, 155477:softcore, 256466:erotic, 195669:ecchi, 194008:edited from tv series, 12197:compilation, 274909:recap, 15285:spin off | 34 / 62 / 13 | `shelf` |
| Shounen Ai | 289844:boys' love (bl), 240305:gay romance | 198385:hentai, 155477:softcore, 256466:erotic, 194008:edited from tv series, 12197:compilation, 274909:recap, 15285:spin off | 6 / 17 / 6 | `skip` |
| Kids | — | — | 0 / 0 / 0 | `duplicate of preset_anime_kids_series` |
| Hentai | 198385:hentai | — | 1 / 5 / 3 | `skip` |
| Yuri | 214564:yuri, 280003:girls' love (gl), 207469:shoujo-ai | 198385:hentai, 155477:softcore, 256466:erotic, 194008:edited from tv series, 12197:compilation, 274909:recap, 15285:spin off | 17 / 47 / 5 | `skip` |
| Yaoi | 289844:boys' love (bl), 240305:gay romance, 10180:male homosexuality | 198385:hentai, 155477:softcore, 256466:erotic, 194008:edited from tv series, 12197:compilation, 274909:recap, 15285:spin off | 6 / 17 / 6 | `skip` |
| Anime Influenced | — | — | 0 / 0 / 0 | `skip` |
| Gender Bender | 274334:gender bender, 12090:cross dressing | 198385:hentai, 194008:edited from tv series, 12197:compilation, 274909:recap, 15285:spin off | 8 / 24 / 2 | `skip` |
| Doujinshi | — | — | 0 / 0 / 0 | `skip` |
| Mahou Shoujo | 292887:magical girl, 192611:precure | 198385:hentai, 155477:softcore, 256466:erotic, 195669:ecchi, 9755:parody, 194008:edited from tv series, 12197:compilation, 274909:recap, 15285:spin off | 12 / 21 / 10 | `skip` |
| Mahou Shounen | — | — | 0 / 0 / 0 | `skip` |
| Gore | 10292:gore, 183435:bloodbath, 13006:torture, 11181:decapitation, 284439:blood | 198385:hentai, 155477:softcore, 256466:erotic, 195669:ecchi, 9755:parody, 194008:edited from tv series, 12197:compilation, 274909:recap, 15285:spin off | 41 / 45 / 18 | `skip` |
| Law | 284631:law, 10909:lawyer, 181145:woman lawyer, 33519:courtroom, 222517:legal drama | 198385:hentai, 155477:softcore, 256466:erotic, 194008:edited from tv series, 12197:compilation, 274909:recap, 15285:spin off | 1 / 2 / 1 | `skip` |
| Cooking | 1918:cooking, 222083:cooking competition, 209125:gourmet, 1946:restaurant | 198385:hentai, 155477:softcore, 256466:erotic, 195669:ecchi, 194008:edited from tv series, 12197:compilation, 274909:recap, 15285:spin off | 10 / 20 / 1 | `skip` |
| Mature | — | — | 0 / 0 / 0 | `skip` |
| Medical | 258786:medical, 208788:medical drama, 13005:doctor, 11612:hospital, 180507:medic | 198385:hentai, 155477:softcore, 256466:erotic, 195669:ecchi, 194008:edited from tv series, 12197:compilation, 274909:recap, 15285:spin off | 5 / 7 / 5 | `skip` |
| Political | 6078:politics, 41282:political intrigue , 264792:political, 209817:political thriller, 298532:political conspiracy, 181659:political corruption | 198385:hentai, 155477:softcore, 256466:erotic, 195669:ecchi, 194008:edited from tv series, 12197:compilation, 274909:recap, 15285:spin off | 22 / 28 / 8 | `skip` |
| Tokusatsu | 317204:tokusatsu, 291531:henshin heroes, 283145:sentai, 281450:ultraman | 198385:hentai, 155477:softcore, 256466:erotic, 194008:edited from tv series, 12197:compilation, 274909:recap, 15285:spin off | 16 / 26 / 0 | `skip` |
| Youth | — | — | 0 / 0 / 0 | `skip` |
| Workplace | 6282:workplace, 3640:work, 285339:japanese workplace, 210605:workplace comedy, 212796:workplace romance, 299673:office lady (ol), 323554:salaryman, 1438:office, 268806:office worker | 198385:hentai, 155477:softcore, 256466:erotic, 195669:ecchi, 194008:edited from tv series, 12197:compilation, 274909:recap, 15285:spin off | 23 / 46 / 3 | `skip` |
| Crime | 323114:crime, 10291:organized crime, 10391:mafia, 1794:yakuza, 209853:cybercrime, 189402:crime investigation, 10726:gang, 9826:murder, 158992:gentleman thief, 9727:thief | 198385:hentai, 155477:softcore, 256466:erotic, 195669:ecchi, 9755:parody, 194008:edited from tv series, 12197:compilation, 274909:recap, 15285:spin off | 45 / 64 / 40 | `skip` |
| Zombies | 12377:zombie, 186565:zombie apocalypse | 198385:hentai, 155477:softcore, 256466:erotic, 195669:ecchi, 9755:parody, 194008:edited from tv series, 12197:compilation, 274909:recap, 15285:spin off | 8 / 9 / 6 | `skip` |
| Documentary | — | — | 0 / 0 / 0 | `skip` |
| Family | 18035:family, 235636:family life, 248927:found family, 10235:family relationships, 10041:dysfunctional family, 188849:japanese family, 328555:family bonds | 198385:hentai, 155477:softcore, 256466:erotic, 195669:ecchi, 194008:edited from tv series, 12197:compilation, 274909:recap, 15285:spin off | 30 / 52 / 15 | `skip` |
| Food | 10637:food, 1918:cooking, 209125:gourmet, 1946:restaurant, 222083:cooking competition, 157748:fast food, 280027:food culture | 198385:hentai, 155477:softcore, 256466:erotic, 195669:ecchi, 194008:edited from tv series, 12197:compilation, 274909:recap, 15285:spin off | 13 / 28 / 1 | `skip` |
| Friendship | — | — | 0 / 0 / 0 | `skip` |
| Tragedy | 10614:tragedy, 160234:family tragedy | 198385:hentai, 155477:softcore, 256466:erotic, 195669:ecchi, 9755:parody, 194008:edited from tv series, 12197:compilation, 274909:recap, 15285:spin off | 65 / 83 / 18 | `skip` |
| Isekai | 237451:isekai, 291482:reverse isekai, 33465:parallel world, 227624:other world | 198385:hentai, 155477:softcore, 256466:erotic, 195669:ecchi, 9755:parody, 194008:edited from tv series, 12197:compilation, 274909:recap, 15285:spin off | 98 / 143 / 22 | `duplicate of preset_anime_isekai` |
