# Microgeneri Netflix come lessico e come mappa dei buchi

Status: claimed
Type: research

## Decisioni prese (2026-11-29)

| tema | decisione |
|---|---|
| Medium nel nome | **solo nelle coppie film/serie**, con il suffisso su entrambi i membri: «Vampiri (Film)» / «Vampiri (Serie)». Un catalogo che vive in un solo medium non lo dichiara. |
| Registro | **sentence case** («Commedie romantiche»), italiano, inglese solo per i nomi propri di genere. |
| Nomi Netflix | non si copiano: sono tradotti e in parte inventati. Valgono solo come **mappa dei temi**. |
| Nuovi cataloghi | **tutti insieme**, assegnati a 5 stream (`brief.md`), ognuno in un file proprio sotto `src/catalog/presets/`. |
| Attivazione | entrano in **Esplora disattivati di default**; si aggiungono le pillole di categoria che li accolgono. |
| `profileTemplates` | **era codice stale**: nessun componente lo renderizzava. Epurato (ticket 04). |

## Destination

Usare la lista dei microgeneri Netflix (`~/Documents/Second_Brain/cataloghi.md`) per due cose distinte, e **non** per una terza:

1. **Lessico** — prendere il *registro* (nomi corti, italiani, senza etichette di comodo) e applicarlo ai preset di YACA, **non** i nomi: 140 rinominati, medium dichiarato solo nelle coppie film/serie.
2. **Mappa dei buchi** — i cataloghi che Netflix ha e noi no, tenendo solo quelli che il catalogo TMDB locale riempie davvero (misurato, non stimato).
3. **Non** clonare Netflix: la sua lista è un dump di *alt-genres* commerciali, non una tassonomia. 244 voci, 215 distinte, 29 duplicati.

Risultato: **231 preset** (163 + 61 nuovi − 1 eliminato), convenzioni verificate da `data/audit.js` («Nessun problema»), `npx jest` verde su tutto tranne `heroMovieDateRegression` (timeout preesistente) — l'unica rossa che resta (`heroMovieDateRegression`, un timeout) è **preesistente**, verificata mettendo da parte le mie modifiche. Nessun catalogo nuovo è attivo di default.

---

## Cosa è stato confrontato

| | Netflix (`cataloghi.md`) | YACA (`src/catalog/presets.js`) |
|---|---|---|
| Unità | microgeneri / mood | preset curati |
| Numero | 244 voci in 21 sezioni (215 distinte) | 163 preset in 13 categorie |
| ID | assenti (solo nomi italiani) | `preset_*`, con emoji, categoria, tipo |
| Nome tipico | «Strappalacrime», «Pezzi d'epoca», «Falsi documentari» | «Regia: Christopher Nolan», «Disney Pixar», «Anime: Mecha & Robot» |
| Asse portante | **gancio emotivo** (uno stesso titolo vive in 5 scaffali) | **autore/brand + macro-genere** |

Misure fatte sul parquet locale (`.cache/tmdb/`): 97.847 film, 19.649 serie, 38.329 keyword distinte. Gli script sono in `data/` (`tally.js` → `keywords.json`, `feasibility*.js`, `audit_nomi.js`). Le soglie usate sono quelle dei preset: `vote_count ≥ 50` per i film, `≥ 20` per le serie; la soglia di sopravvivenza di un catalogo è 60 elementi.

### Le tre cose che il confronto dice

- **Siamo più ricchi di Netflix su**: autori e registi (23 preset), anime (17), brand e piattaforme (12), sottogeneri documentaristici. Netflix non ha un solo scaffale «regista».
- **Siamo scoperti su**: stagioni (Natale, Halloween), paesi (Netflix ha 37 scaffali «Film stranieri», noi 6), LGBTQ+, cinema tratto da libri, «pezzi d'epoca», mood comici.
- **Il nostro lessico è incoerente** esattamente dove Netflix è disciplinato: metà prefissi in italiano («Regia:», «Docuserie:»), metà in inglese («Starring:», «Feel-Good»), 37 nomi con parentesi esplicativa, due preset che si chiamano quasi uguale («Disney Pixar» / «Disney & Pixar»).

---

## Proposta 1 — Lessico (fatto: 140 nomi su 163)

Regola unica, ricavata dal registro Netflix ma **non** dai suoi nomi:

1. **Sentence case**, non Title Case («Commedie romantiche», non «Commedie Romantiche»).
2. **Il medium solo nelle coppie film/serie**, e su entrambi i membri: «Mindfuck & colpi di scena (Film)» / «(Serie)». Chi esiste in un solo medium non lo dichiara — lo dice già la scheda Film/Serie di Stremio.
3. **Italiano**, con l'inglese solo dove è il nome proprio della cosa (Mindfuck, Heist, Nordic noir, Donghua, Slasher).
4. Un solo prefisso per famiglia, e in italiano: `Regia:` → e quindi `Con:` (non `Starring:`).
5. Niente etichette di comodo nel nome: `(All Time)`, `(Umore Leggero)`, `(No Dramma)`, `(Vincitori di…)` spiegano un filtro, non un tema.

### Le correzioni che non erano solo cosmetiche

| id | oggi | proposto | perché |
|---|---|---|---|
| `preset_pixar` | Disney Pixar | **Pixar** | duplicato semantico del successivo |
| `preset_disney_animation` | Disney & Pixar | **Disney: classici animati** | oggi i due nomi sono indistinguibili |
| `preset_actor_dicaprio` + 6 | Starring: Leonardo DiCaprio | **Con Leonardo DiCaprio** | metà prefissi inglesi, metà italiani |
| `preset_top_rated_movies` / `_series` | Film Più Votati (All Time) | **I più votati di sempre** | inglesismo + parentesi |
| `preset_sad_romance` | Storie d'Amore Drammatiche | **Strappalacrime** | il termine esiste ed è più corto |
| `preset_sports_underdog` | Storie di Sport & Riscatto | **Drammi sportivi** | dice il genere, non la morale |
| `preset_giant_monsters` | Squali & Mostri Giganti | **Mostri & creature** | copre anche «creature features», non solo squali |
| `preset_feel_good` | Feel-Good (Umore Leggero) | **Buonumore** | |
| `preset_blockbusters` | Blockbusters (Campioni d'Incasso) | **Campioni d'incasso** | |
| `preset_cult_classics` | Film Cult (Venerati dai fan) | **Film di culto** | |
| `preset_heist` | Rapine & Colpi Grossi (Heist) | **Rapine & colpi grossi** | |
| `preset_disaster_movies` | Disaster Movies | **Film catastrofici** | |
| `preset_tv_high_fantasy` | High Fantasy (Spade & Draghi) | **Fantasy epico** | |
| `preset_big_sagas` | Le Grandi Saghe (Franchises) | **Le grandi saghe** | |
| `preset_pure_comedy` | Commedia Pura (No Dramma) | **Commedie pure** | |
| `preset_family_movies_live` | Film per Famiglie (Live) | **Film per famiglie** | «(Live)» è gergo interno |
| `preset_teen_preteen_tv` | Teen & Pre-Teen TV (Live) | **Teen & pre-teen** | |
| `preset_crime_procedural` | Procedurali (Crime) | **Procedurali** | |
| `preset_nordic_noir` | Nordic Noir (Gialli Scandinavi) | **Nordic noir** | |
| `preset_german_dark` | Serie Tedesche (Dark & Thriller) | **Serie tedesche** | |
| `preset_donghua` | Donghua (Animazione Cinese) | **Donghua** | |
| `preset_doc_food_travel` | Cibo, Viaggi & Alta Cucina | **Docuserie: cibo & viaggi** | è l'unica docuserie senza prefisso |
| `preset_80s/90s/00s` | Cult Anni '80 / Classici Anni '90 / I favolosi Anni 2000 | **Cult anni '80 / Classici anni '90 / Classici anni 2000** | tre registri diversi per la stessa famiglia |

### Le due asimmetrie che erano bug, non stile (chiuse)

| coppia | prima | ora |
|---|---|---|
| Zombie | la serie senza suffisso, il film con | «Zombie & infezioni (Film)» / «(Serie)» |
| Disney | «Disney Pixar» + «Disney & Pixar», indistinguibili | «Pixar» / «Disney: classici animati» |

Applicate da `data/apply_rinomina.js` sulla mappa `data/rinomina.js`; i quattro nomi rimasti identici erano già a posto.

---

## Proposta 2 — I 61 cataloghi nuovi (fatti)

Cinque stream in parallelo, ognuno su un file proprio sotto `src/catalog/presets/` agganciato a `presets.js` con uno spread (nessuna collisione fra chi lavora in contemporanea). Brief: `brief.md`. Misure, campioni e candidati scartati: `reports/`.

Tutti entrano in **Esplora spenti**: il manifest di chi si iscrive non cambia.

### 🌍 Cinema dal Mondo — 13 (`mondo.js`)

Britannico 1.310 · latinoamericano 957 · nordico 730 · Hong Kong 523 · canadese 488 · russo e sovietico 456 · spagnolo 414 · giapponese 414 · mediorientale 392 · est-europeo 314 · indiano regionale 247 · cinese 234 · australiano 217.

La difficoltà era una: `production_countries` contiene le coproduzioni, e senza `without_origin_country: 'US'` il «cinema britannico» apriva con *Interstellar* e *Inception*. Ora apre con *Il pianista*, *The Father*, *Trainspotting*.

### 🎄 Natale & Halloween — 8 (`stagioni.js`)

Film di Natale 434 · commedie di Natale 415 · romantici di Natale 293 · Natale in famiglia 169 · horror di Natale 73 · Halloween horror 305 · commedie di Halloween 167 · Halloween per famiglie 100.

`preset_halloween_movies` è stato **eliminato**: senza genere la keyword `halloween` collassava sulla top di «Halloween horror». `preset_christmas_kids` è diventato `preset_christmas_family` («Natale in famiglia») dopo che il campione apriva con *La vita è meravigliosa*.

### 🕰️ Classici Eterni e 📚 Tratti da Libri — 13 (`classici.js`)

Noir 226 · muti 374 · commedie classiche 453 · thriller classici 322 · fantascienza e fantasy classici 294 · guerra classici 170 · western classici 165 · epoca e costume (Film) 174 · (Serie) 267 · tratti da libri (Film) 1.611 · (Serie) 637 · per bambini 182 · young adult 152.

### 🏳️‍🌈 LGBTQ+, 💕 Romantico, 🙏 Fede — 10 (`identita.js`)

Storie LGBTQ+ (Film) 500 · (Serie) 152 · drammi LGBTQ+ 423 · commedie LGBTQ+ 124 · romantici LGBTQ+ 240 · drammi romantici 283 · romantici piccanti 169 · romantici stranieri 1.199 · amori proibiti 254 · fede e spiritualità 184.

Le «commedie LGBTQ+» sono state strette da 161 a 124: prima aprivano con *Green Book*, *Billy Elliot* e *Pomodori verdi fritti*.

### Completamenti di genere — 16 (`genere.js`)

Commedie cupe 453 · satira 333 · parodia e spoof 254 · commedie horror 562 · film di gangster 354 · alieni 383 · fantascienza horror 977 · fantascienza thriller 824 · horror adolescenziale 126 · storie sataniche 149 · horror di culto 154 · film sul calcio 124 · film sulla boxe 132 · concerti e live 163 · anime commedie 203 · anime drammatici 184.

## Cosa è stato scartato, con il numero

| tema | perché |
|---|---|
| Anime horror | genere TV 16 + keyword non regge; le unioni pescavano harem e sport |
| Anime sci-fi / anime fantasy | su TMDB sono lo **stesso** genere TV (10765): sarebbero lo stesso catalogo |
| Africa, Sud-est asiatico | 154 e 260 dopo il floor: esistono, ma non come scaffale popolare |
| Musica (jazz 39, country 27, latina 2), forma fisica 6, sport estremi 39 | sotto soglia |
| Horror marino 27, B-movie horror 17 | sotto soglia |
| Fasce d'età 0-2/2-4/5-7/8-10/11-12 | TMDB non ha l'età, ha la certificazione: al massimo due fasce vere e sono enormi |
| Documentari biografici/storici per film | rimandati: 159 e 112, e i documentari sono già 13 |

## Proposta 3 — Cosa NON copiare da Netflix

| voce Netflix | perché no |
|---|---|
| **Fasce d'età 0-2 / 2-4 / 5-7 / 8-10 / 11-12** | TMDB non ha l'età, ha la certificazione (G, PG, T, VM14). Al massimo due fasce vere (0-6 = G/T: 3.865 film; 7-12 = PG: 5.752) e sono enormi. Teniamo «Piccolissimi» + il kids mode. |
| **Musica** (12 scaffali: jazz, country, latina, concerti urbani…) | dopo il floor: Jazz & blues 39, Country & folk 27, Musica latina 2. Solo «Concerti & live» arriva a 118. |
| **Sport per disciplina** (baseball, basket, BMX, motori) | Baseball 58, Wrestling 58, Basket 81, Sport estremi 39, Forma fisica 6. Solo Calcio 131 e Boxe 100 stanno in piedi. |
| **Horror minori**: abissi marini, B-movie, «demenziali» | 27 / 17 / 50 elementi, e i confini con «Commedie horror» sono arbitrari. |
| **29 duplicati nella lista** («Thriller d'azione» ×2, «Commedie sportive» ×2, «Film sul calcio» ×2…) | prova che è un dump di alt-genres, non una tassonomia: importarla alla lettera importa il rumore. |
| **«Preferiti romantici», «Commedie da seconda serata»** | liste editoriali Netflix, nessun aggancio su TMDB. |
| **Traduzioni sbagliate** | «Caratteristiche dell'anime» = *Anime Features* (film anime), che noi già abbiamo come «Capolavori Anime (Film)»; «Commedie pazzoidi» = *Goofy Comedies*, già coperto da «Commedia Demenziale». |
| **Combinazioni genere×genere** (azione+crimine, azione+militare, dramma+politico…) | generano 40 scaffali che si sovrappongono per il 60%: si scelgono solo quelli con un gancio vero (gangster, heist, sparatutto spia), non tutti. |

---

## Vincoli tecnici (misurati sul campo)

- **Manifest 8 KB**: un preset spento non costa niente. Il default YACA è 7 preset / 3,9 KB; il tetto morde a 28 preset. I 61 nuovi non cambiano il manifest di nessuno.
- **Pillole**: le categorie sono **solo** frontend (`ESPLORA_CATEGORIES` in `ExplorePanel.tsx`). Una `category` fuori da quella lista non rompe niente, ma il catalogo resta invisibile fuori da «Tutti». `data/audit.js` confronta le due liste.
- **TV ≠ film su TMDB**: la tabella `tv` non ha Horror (27), Thriller (53), Romance (10749), War (10752), Sci-Fi (878) come generi. Per le serie valgono le keyword — verificato: «anime horror» via genere dà **0**, via keyword 289.
- **`with_keywords` con la virgola è AND**: `158718,9833|10180` = `158718 AND (9833 OR 10180)`. Non è un errore di sintassi: è il modo per dire «LGBTQ+ **e** uno di questi temi».
- **`without_origin_country`** non esisteva: aggiunta in `filters.js` (`F.notCountry`), `duckDbProvider.js` e `capabilities.js`. Senza il terzo pezzo la validazione rifiutava 11 preset — e il test lo ha detto subito.

## Not yet specified

- **Le categorie sono ancora in Title Case** («🎬 Cinema d'Autore & Registi») mentre i nomi sono in sentence case. È una decisione di registro, non una svista: o si allineano le pillole, o si tiene la gerarchia etichetta/contenuto.
- **`preset_piccolissimi` «Piccolissimi (0-3)»**: la fascia non è verificata sui dati.
- **`preset_sad_romance` (Strappalacrime, film) / `preset_romantic_drama_series` (Drammi romantici, serie)**: due nomi per quasi lo stesso tema. O si fa una coppia suffissata, o uno dei due cambia tema.
- **Ordinamento**: `sort_by` non sa esprimere la media bayesiana. `mapSortBy` ha un vocabolario chiuso (popularity, vote_average, revenue, date) e nessuna voce produce `S.QUALITY`; l'alternativa `orderBy` esplicito è supportata ma nessun preset la usa. Un catalogo di paese ordinato per `vote_average` mette in cima un 9.1 con 12 voti.

## Out of scope

- Recuperare gli **ID numerici** dei generi Netflix (8864, 34399, …): non servono, YACA filtra TMDB, non Netflix.
- Costruire uno scaffale per ogni voce dei 244: vedi Proposta 5.
- Toccare i cataloghi dinamici (`cataloghiEsplora`, hero, watchlist): qui si parla solo di preset curati.
