# Sistema di Preset Curati e Tipo Catalogo

Questo documento descrive la struttura, l'inventario, la validazione, l'ordinamento e gli strumenti QA dei **preset curati** di YACA in `src/catalog/`. È rivolto a chi aggiunge o modifica preset, tocca i controlli di validazione/anteprima o aggiorna le regole di ordinamento e conformità.

> **Superata il 23/12/2026** dal ticket 02 della mappa `cura-e-api`: la conformità di un preset non passa più dalle «leve di modalità» (`MODI_ABILITATI=1`, `src/profile/modo.js`, rimosso). Vale la conformità al **tipo del profilo** (`generale | anime | bambini`): `conformeAlTipo` in [`src/profile/tipo.js`](../src/profile/tipo.js) e `isCatalogConformant` in [`src/catalog/catalogKind.js`](../src/catalog/catalogKind.js).

---

## 1. Inventario e Tipo Catalogo (`src/catalog/`)

Il modulo [src/catalog/index.js](../src/catalog/index.js) possiede il **tipo dichiarativo** unificato ([definition.js](../src/catalog/definition.js)), i **due dataset** (i 20 hero di sistema in [registry.js](../src/catalog/registry.js) e i **254 preset** utente), la **validazione** ([validation.js](../src/catalog/validation.js) × [capabilities.js](../src/catalog/capabilities.js)) e il **contratto d'anteprima** ([previewContract.js](../src/catalog/previewContract.js)).

### 1.1 Conteggio e Distribuzione dei Preset (misurato il 04/12/2026)

Verifica eseguita con `rg -c "id:\s*'preset_"` su `src/catalog/presets.js` e `src/catalog/presets/*.js` e ispezione di `getPresets()`:

- **Totale preset curati**: **254** (prefisso `preset_`):
  - [src/catalog/presets.js](../src/catalog/presets.js): **162** preset di base.
  - `src/catalog/presets/` (5 file tematici agganciati via spread prima di `defineCatalog`, [presets.js:349-353](../src/catalog/presets.js#L349-L353)): **92** preset:
    - [genere.js](../src/catalog/presets/genere.js): **48**
    - [mondo.js](../src/catalog/presets/mondo.js): **13**
    - [classici.js](../src/catalog/presets/classici.js): **13**
    - [identita.js](../src/catalog/presets/identita.js): **10**
    - [stagioni.js](../src/catalog/presets/stagioni.js): **8**
- **Distribuzione per tipo (`type` / `mediaSet`)**:
  - `movie` (`['film']`): **155**
  - `series` (`['serie']`): **99**
  - `both` (misto): **0** (tutti i preset curati sono mono-tipo)
- **Distribuzione per asse anime (`isAnime` / `anime`)**:
  - `anime: 'yes'` (`isAnime: true`): **49** (47 nella categoria `🏮 Solo Anime`, più `preset_anime_kids_movies` e `preset_anime_kids_series` in `👨‍👩‍👧‍👦 Bambini & Famiglia`)
  - `anime: 'no'`: **205** (include `preset_donghua`, che sta nella categoria `🏮 Solo Anime` ma ha lingua originale `zh` e `isAnime` assente, quindi `anime: 'no'`)
- **Distribuzione per provider (`_provider`)**:
  - `duckdb`: **253** (251 `strategy: 'discovery'` tradotte da `buildPresetFromFilters`, più **2** liste curate a mano `strategy: 'list'` con `ids` espliciti in [genere.js:780-832](../src/catalog/presets/genere.js#L780-L832): `preset_anime_tearjerkers_series` e `preset_anime_tearjerkers_movies`)
  - `airing_state`: **1** (`preset_anime_simulcast`, non ordinabile dall'utente)
- **Distribuzione per categoria (20 categorie)** e finestra di cache:
  - Categoria `👨‍👩‍👧‍👦 Bambini & Famiglia`: **11** preset (7 film di cui 1 anime; 4 serie di cui 1 anime).
  - Categoria `🏮 Solo Anime`: **48** preset (nel frontend Esplora viene divisa in *Film anime* e *Serie anime*).
  - Le altre 18 categorie: `🎬 Cinema d'Autore & Registi` (23), `🕵️ Crimine, Mistero & Thriller` (18), `🍿 Serata Leggera & Risate` (17), `🐉 Fantascienza & Fantasy` (15), `🔥 Top & Trend` (14), `👻 Brivido & Paura` (14), `🌍 Documentari & Storie Vere` (14), `💥 Adrenalina & Avventura` (13), `🌍 Cinema dal Mondo` (13), `📺 Network & Piattaforme` (11), `🕰️ Classici Eterni` (9), `🎄 Natale & Halloween` (8), `🌏 K-Drama, Dizi & Asia` (6), `🔥 Altri Cataloghi` (6), `🏳️‍🌈 LGBTQ+` (5), `📚 Tratti da Libri` (4), `💕 Romantico` (4), `🙏 Fede & Spiritualità` (1).
  - **Nessun campo `cacheTag` sui preset**: la finestra corta di cache è dichiarata in `DAILY_WINDOW_CATALOG_IDS` ([registry.js:435-447](../src/catalog/registry.js#L435-L447), 7 preset → TTL 36 h in `catalogHandler`) e da `_provider === 'airing_state'` (1 preset → TTL 20 min).

`getPresets()` ([presets.js:55-63](../src/catalog/presets.js#L55-L63)) costruisce l'array **una volta al giorno** (cache in RAM `_cachePresets` per data UTC `YYYY-MM-DD`) e normalizza ogni voce con `defineCatalog` ([definition.js:82-214](../src/catalog/definition.js#L82-L214)).

### 1.2 Forma Dichiarativa (`defineCatalog`) e Naming

```javascript
// Forma sorgente in presets.js / presets/*.js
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
}
```

`defineCatalog` ([definition.js:82-214](../src/catalog/definition.js#L82-L214)) produce la forma canonica (`id`, `name`, `emoji`, `mediaSet`, `anime`, `filters`, `sort`, `system`) mantenendo le proprietà piatte retrocompatibili (`type`, `isAnime`, `category`, `queries`, `where`, `orderBy`, `sortable`, `_provider`, `showEpisodeBadge`, `weights`).

#### Schema di un preset: campi obbligatori, ammessi e validati

| Campo | Obbligatorio | Normalizzazione (`defineCatalog`) | Validazione (`validateCatalogDefinition`) |
|---|---|---|---|
| `id` | **Sì** | `String(rawDef.id \|\| '').trim()` ([definition.js:87](../src/catalog/definition.js#L87)) | Non vuoto e regex `/^[a-zA-Z0-9_\-.:]+$/` ([validation.js:73-78](../src/catalog/validation.js#L73-L78)) |
| `name` | **Sì** | `String(rawDef.name \|\| '').trim()` ([definition.js:88](../src/catalog/definition.js#L88)) | Non vuoto e `<= 100` caratteri (`MAX_NAME_LENGTH`, [validation.js:81-86](../src/catalog/validation.js#L81-L86)) |
| `mediaSet` / `type` | **Sì** (almeno uno) | `normalizeMediaSet`: `'movie'`→`['film']`, `'series'`/`'tv'`→`['serie']`, `'both'`→`['film','serie']` ([definition.js:29-43,92-93](../src/catalog/definition.js#L29-L43)) | Non vuoto, valori in `['film', 'serie']` e supportati da `sourceCaps.canServeMediaSet` ([validation.js:89-97,156-162](../src/catalog/validation.js#L89-L97)) |
| `anime` / `isAnime` | No (default `'no'`) | `normalizeAnimeAxis`: boolean→`'yes'`/`'no'`, stringa in `['yes','no','mixed','agnostic']` ([definition.js:65-74,96-100](../src/catalog/definition.js#L65-L74)) | In `ALLOWED_ANIME_AXIS` e compatibile con `sourceCaps.canServeAnime` ([validation.js:100-105,165-171](../src/catalog/validation.js#L100-L105)) |
| `emoji` | No (default `'📁'`) | `rawDef.emoji ? String(rawDef.emoji).trim() : '📁'` ([definition.js:89](../src/catalog/definition.js#L89)) | — |
| `category` | No (default `'Generale'`) | `rawSystem.category \|\| rawDef.category \|\| 'Generale'` ([definition.js:162](../src/catalog/definition.js#L162)) | — |
| `queries` | No (default `[]`) | Array dei blocchi query ([definition.js:104-112](../src/catalog/definition.js#L104-L112)); in `presets.js:364-380` `queries[0]` genera `where` e `orderBy` se `where` manca | Controllo su tutti i blocchi: `vote_count.gte >= 0`, `0 <= vote_average.gte <= 10`, e ogni chiave filtro ammessa da `sourceCaps.canServeFilter` ([validation.js:115-134,187-199](../src/catalog/validation.js#L115-L134)) |
| `sort` / `sort_by` / `orderBy` / `sortable` / `presentation_strategy` | No | Default per provider: `popularity.desc` (`duckdb`), `lastAiredAt` (`airing_state`), `affinity_score` (`hybrid`), `_mtime DESC` (`watchlist`); `sortable` default `!isSystem && provider !== 'airing_state'`, salvo `sortable: false` esplicito nel preset (es. `preset_new_series_eps`) ([definition.js:135-148](../src/catalog/definition.js#L135-L148)) | Warning `WARN_UNKNOWN_SORT` se `sort.by` non è riconosciuto; errore `ERR_SOURCE_CANNOT_SERVE_SORT` se rifiutato da `sourceCaps.canServeSort` ([validation.js:108-111,174-183](../src/catalog/validation.js#L108-L111)) |
| `_provider` / `provider` | No (default `'duckdb'`) | Risolto da `system.provider \|\| provider \|\| _provider \|\| queries[0]?.provider`, `'airing_state'` su `preset_anime_simulcast` ([definition.js:132](../src/catalog/definition.js#L132)) | Verificato contro `SOURCES_REGISTRY` tramite `resolveTargetSource` ([validation.js:35-49,143-153](../src/catalog/validation.js#L35-L49)) |
| `showEpisodeBadge`, `weights` | No | Propagati sulla definizione se presenti ([definition.js:209-210](../src/catalog/definition.js#L209-L210)) | — (`showEpisodeBadge` è nella whitelist `DUCKDB_SUPPORTED_FILTERS` e `airingStateSource`) |

- **Chiavi ammesse dentro `queries[]` per la fonte `duckdb` (`DUCKDB_SUPPORTED_FILTERS`, [capabilities.js:76-128](../src/catalog/capabilities.js#L76-L128))**: `strategy`, `sort_by`, `provider`, `isAnime`, `notAnime`, `ids`, `with_genres`, `without_genres`, `with_keywords`, `without_keywords`, `with_crew`, `with_cast`, `with_companies`, `with_networks`, `with_original_language`, `without_original_language`, `with_origin_country`, `without_origin_country`, `without_tmdbIds`, `primary_release_year`, `first_air_date_year`, `primary_release_date.gte`, `primary_release_date.lte`, `first_air_date.gte`, `first_air_date.lte`, `air_date.gte`, `air_date.lte`, `vote_count.gte`, `vote_count.lte`, `revenue.gte`, `vote_average.gte`, `vote_average.lte`, `with_runtime.gte`, `with_runtime.lte`, `number_of_seasons.lte`, `number_of_episodes.lte`, `onlyIta`, `isDubbed`, `status`, `with_status`, `recent_since`, `permissive_recent`, `watch_providers`, `with_watch_providers`, `watch_region`, `with_collections`, `showEpisodeBadge`. (Nota: `validateCatalogDefinition` esclude dal check `canServeFilter` le chiavi `strategy`, `sort_by`, `provider`, `queries`, `where` in [validation.js:189](../src/catalog/validation.js#L189).)

**Regole di naming e pillole Esplora** (applicate il 30/11/2026 con commit `8f5dd08c`, `.scratch/netflix-microgeneri/issues/01-lessico-dei-nomi.md` e `03-pillole-esplora.md`):
- **Nomi dei preset**: *sentence case*, italiano (inglese solo per nomi propri di genere come `Mindfuck`, `Nordic noir`, `Donghua`, `Slasher`), prefisso unificato `Con X` al posto di `Starring: X`, e suffisso `(Film)` / `(Serie)` **solo nelle coppie film/serie**, su entrambi i membri.
- **Pillole e normalizzazione nel frontend**: il backend (`src/profile/cataloghiEsplora.js`) restituisce `gruppi.tutti` come lista piatta; le pillole vivono in `ESPLORA_CATEGORIES` (passato da 12 a **19** voci in [ExplorePanel.tsx:11-31](../frontend/src/components/dashboard/ExplorePanel.tsx#L11-L31)). Per evitare che una differenza di maiuscole o spazi fra `preset.category` e `ESPLORA_CATEGORIES` nasconda silenziosamente un catalogo fuori da «Tutti», `cleanCategory()` ([ExplorePanel.tsx:55-65](../frontend/src/components/dashboard/ExplorePanel.tsx#L55-L65)) rimuove caratteri invisibili, fa `trim()`, collassa gli spazi e porta tutto in minuscolo (mantenendo però l'emoji significativa perché due categorie usano `🔥`). `🏮 Solo Anime` resta esclusa da `ESPLORA_CATEGORIES` e viene divisa dinamicamente in *Film anime* / *Serie anime* ([ExplorePanel.tsx:144-193](../frontend/src/components/dashboard/ExplorePanel.tsx#L144-L193)).

### 1.3 Architettura SQL-First e DSL (`filters.js`)

Per i 253 preset DuckDB senza `where` esplicito, `_costruisciPresets()` invoca `buildPresetFromFilters(q0, p.type)` ([src/indice/duckDbProvider.js:16-228](../src/indice/duckDbProvider.js#L16-L228)), che traduce `queries[0]` nella clausola `where` tramite la DSL `F` e `S` esposta in [src/indice/filters.js](../src/indice/filters.js). Se un preset dichiara più ID in `with_crew` separati da `|`, [presets.js:368-374](../src/catalog/presets.js#L368-L374) li espande in `OR` di `F.crew(id)`.

Regole chiave della traduzione (`buildPresetFromFilters` + `F`):
- **AND/OR su generi e keyword**: in `with_genres`, `|` genera `OR` (`F.genre`) e `,` genera `AND` (`F.allGenres`). In `with_keywords`, `,` separa gruppi in `AND` e `|` le alternative `OR` dentro ciascun gruppo ([duckDbProvider.js:113-138](../src/indice/duckDbProvider.js#L113-L138)).
- **Filtri aggiunti per i preset tematici e ITA**:
  - `without_origin_country` → `F.notCountry` ([filters.js:89](../src/indice/filters.js#L89)): esclude le coproduzioni USA dai cataloghi nazionali;
  - `revenue.gte` → `F.minRevenue` ([filters.js:107](../src/indice/filters.js#L107), solo film);
  - `ids` → `F.ids` ([filters.js:74-77](../src/indice/filters.js#L74-L77)): usato dalle liste curate a mano (`strategy: 'list'`);
  - `onlyIta` / `isDubbed` → `F.onlyIta` ([filters.js:98-100](../src/indice/filters.js#L98-L100));
  - `isAnime` / `notAnime` → `F.animeOf(tipo)` ([filters.js:159-165](../src/indice/filters.js#L159-L165)): ricorda che `preset.isAnime` alla radice **non** produce SQL; l'SQL `animeOf` scatta solo se `isAnime` è dentro `queries[0]` (es. `preset_anime_west` in [genere.js:200-203](../src/catalog/presets/genere.js#L200-L203)).
- **`with_crew` solo per film**: la tabella `tv` del parquet non ha `directors` né `writers` (ha `created_by`), quindi [duckDbProvider.js:148-154](../src/indice/duckDbProvider.js#L148-L154) mantiene `with_crew` sotto `!isTv` e supporta `with_created_by` per le serie.

---

## 2. Validazione (`validation.js`, `capabilities.js`) e Contratto d'Anteprima (`previewContract.js`)

### 2.1 Validazione: Lingua × Capacità Dichiarate delle Fonti

[validation.js](../src/catalog/validation.js) valida una definizione **senza importare i provider** incrociando due dichiarazioni:
1. **Regole della lingua (`LANGUAGE_RULES`, [validation.js:22-26, 70-139](../src/catalog/validation.js#L22-L26))**:
   - `id` obbligatorio, regex `/^[a-zA-Z0-9_\-.:]+$/`;
   - `name` obbligatorio, lunghezza massima **100** caratteri (`MAX_NAME_LENGTH`);
   - `mediaSet` non vuoto con soli valori in `['film', 'serie']`;
   - `anime` (o `isAnime` mappato a `'yes'`/`'no'`) in `['yes', 'no', 'mixed', 'agnostic']`;
   - controllo su **tutti** i blocchi di `queries[]` (non solo il primo): `vote_count.gte >= 0` e `0 <= vote_average.gte <= 10`; warning se `sort.by` non è standard.
2. **Intersezione con le capacità della fonte ([capabilities.js](../src/catalog/capabilities.js#L28-L240))**: `resolveTargetSource(def, overrideSourceId)` ([validation.js:35-49](../src/catalog/validation.js#L35-L49)) individua la fonte (`duckdb`, `airing_state`, `hybrid`, `watchlist`, `trakt`, `ai_discovery`), poi `validateCatalogDefinition` verifica `canServeMediaSet`, `canServeAnime`, `canServeSort` e — su tutti i blocchi `queries[]` — che ogni filtro dichiarato sia ammesso da `canServeFilter` ([validation.js:155-199](../src/catalog/validation.js#L155-L199)).

**Chi esegue `validateCatalogDefinition`**:
- **A runtime al salvataggio**: `validaDefinizioniCatalogo` in [src/api/configure/index.js:17-34](../src/api/configure/index.js#L17-L34) valida `customCatalogs` prima della scrittura su DB, rispondendo HTTP `400` con gli errori per catalogo (i preset di codice non passano da lì al salvataggio perché usano SQL nativo già compilato).
- **Nei test di invariante**: [tests/catalogTypeAndValidation.test.js:351-370](../tests/catalogTypeAndValidation.test.js#L351-L370) e [tests/duckDbPresetsValidation.test.js:14-44](../tests/duckDbPresetsValidation.test.js#L14-L44) verificano tutti i **20** hero di sistema (anche se la descrizione testuale del test alla riga 351 riporta ancora «12») e tutti i **254** preset (compresa la compilazione SQL ed esecuzione su DuckDB in-memory).

### 2.2 Contratto dell'Anteprima (`previewContract.js`)

[previewContract.js](../src/catalog/previewContract.js#L17-L96) fissa la forma della risposta di anteprima (`formatPreviewResponse`):
- **Cap fisso a 20 card** (`PREVIEW_CAP = 20`), esposte sia in `cards` sia in `items`;
- **Card standardizzata**: `id`, `titolo`/`title`, `poster`, `anno`/`year`, `badgeIta`, `durata`/`duration`, `voto`, `type`;
- **Diagnosi normalizzata**: `{ candidati, entrati, tagliati }` con le sei chiavi di `DEFAULT_TAGLIATI_SHAPE` (`ita`, `kids`, `genere`, `gia_visto`, `qualita`, `collezioni`).

**Chi esegue `formatPreviewResponse`**: `POST /api/configurazione/anteprima` in [src/api/configurazione.js:133, 277](../src/api/configurazione.js#L133) (sia per l'anteprima rapida per `id` sia per il ramo `filters`/legacy). Fa eccezione il ramo `testo`/`prompt` del creator a sintassi ([src/api/configurazione.js:185-198](../src/api/configurazione.js#L185-L198)), che restituisce una forma propria con `intenti`, `queries`, `motivi` e `type: 'movie' | 'series'`.

### 2.3 Sync Offline delle Entità (`sync_entities.js`) — rimosso

> [!CAUTION]
> **Né il generatore né il file statico esistono più**: `scripts/sync_entities.js` è stato rimosso il **2026-08-15** (`45bd78f`) e `src/data/entities.json` il **28/11/2026**, quando è stata tolta la lettura all'avvio di `filters.js`. ID e nomi arrivano direttamente dal dump.

---

## 3. Risoluzione dei Cataloghi e Script QA CLI

Il flusso di un preset DuckDB è interamente locale: `CatalogRouter` ([src/stremio/CatalogRouter.js](../src/stremio/CatalogRouter.js)) seleziona `duckDbSourceEntry` da [src/ricerca/registry.js](../src/ricerca/registry.js#L105-L163), che invoca `getDuckDbCatalogFromPreset` ([src/indice/duckDbProvider.js](../src/indice/duckDbProvider.js)) e `compileQuery` ([src/indice/compiler.js](../src/indice/compiler.js)).

### Strumenti QA offline e live (`scripts/qa/`)

- [scripts/qa/catalog-audit.js](../scripts/qa/catalog-audit.js): audit offline deterministico sui Parquet locali via DuckDB. Verifica drift fra `queries[0]` e `where`/`orderBy`, keyword morte/ridondanti/a bassa resa marginale (`< 5%`), divergenza semantica genere↔keyword, violazioni `WHERE`, igiene metadati e overlap `J@40`.
- [scripts/qa/top50-dump.js](../scripts/qa/top50-dump.js): estrae la top-N (default 50) di ogni preset SQL usando la stessa query e `orderBy` di produzione, producendo JSON per catalogo, tabelle Markdown per categoria e `overlap.json`.
- [scripts/qa/simulate.js](../scripts/qa/simulate.js): harness end-to-end per profili sintetici `sim_*` su server live (`profiles`, `fetch`, `review`, `compare`, `teardown`).
- [scripts/qa/check-lessico.js](../scripts/qa/check-lessico.js): controlla contro `catalog.duckdb` (`keywordIds`) che ogni valore in `LESSICO_IT` esista realmente nel dump TMDB.

---

## 4. Ordinamento, `catalogSorting.js` e «Solo in italiano»

La traduzione e i default per famiglia vivono in un solo modulo: [src/catalog/catalogSorting.js](../src/catalog/catalogSorting.js):
- `FAMILY_SORT_DEFAULTS` ([catalogSorting.js:37-64](../src/catalog/catalogSorting.js#L37-L64)): `discovery` (`popularity.desc`, `sortable: true`), `simulcast` (`lastAiredAt`, `sortable: false`), `watchlist` (`_mtime DESC`, `sortable: false`), `hero` (`affinity_score`, `sortable: false`).
- `applySortWithTieBreakers` ([catalogSorting.js:338-374](../src/catalog/catalogSorting.js#L338-L374)): quando l'utente sceglie un ordinamento in Stremio, preserva i tie-breaker secondari dichiarati dal preset (es. `preset_burton` a [presets.js:110](../src/catalog/presets.js#L110)) evitando di duplicare colonne già presenti nella clausola primaria.
- `SORT_OPTIONS` / `SORT_OPTIONS_SERIES` vs `SORT_OPTIONS_ITA` / `SORT_OPTIONS_ITA_SERIES` ([catalogSorting.js:70-90](../src/catalog/catalogSorting.js#L70-L90)): ai quattro ordinamenti veri (`'Popolarità'`, `'Voto Medio'`, `'Data di Uscita'`, `'Incassi'`) si aggiunge `SORT_ITA = 'Solo in italiano'`. Per le **serie** «Incassi» non è esposto (`tv` non ha `revenue`): il menu è `SORT_OPTIONS_ITA_SERIES` senza quella voce.
- `sortItemsBySort` ([catalogSorting.js](../src/catalog/catalogSorting.js)): ordinamento in memoria con lo stesso vocabolario, usato dalle creazioni multi-blocco e dal percorso `semi` quando c'è un `sortBy` esplicito.
- `preset_new_series_eps` («Episodi recenti») ha `sortable: false` e `orderBy: '"last_air_date" DESC NULLS LAST'`: l'ordine globale è in SQL prima di `LIMIT/OFFSET` (colonna `last_air_date`, aggiunta anche allo schema di fallback DuckDB); non c'è più alcun `applyCatalogSpecialOrdering` post-slice.

> [!NOTE]
> **Perché `'Solo in italiano'` sta nel menu `sortBy` ([catalogSorting.js:78-90](../src/catalog/catalogSorting.js#L78-L90)).** Stremio mostra inline nella barra solo i primi tre selettori del manifest (`Discover/styles.less`: `.select-input:nth-child(n+4) { display: none }`): Tipo, Catalogo e `sortBy`. Il menu `lingua` (`['Tutte', 'Solo italiano']`) è il quarto selettore e finiva nascosto dietro «Filtri». Per questo la stessa scelta è esposta anche in `sortBy`: in [stremio.js:166-173](../src/api/stremio.js#L166-L173) `SORT_ITA` **non** viene tradotta da `getSortByValue`, mentre [catalogHandler.js:73-95](../src/stremio/catalogHandler.js#L73-L95) la consuma in testa, rimuove `lingua` dall'extra e scrive `sortBy: 'popularity.desc'` **canonico** (salvo un altro ordinamento esplicito). Così SQL non riceve `ORDER BY "Solo in italiano"` e le due porte (`sortBy=Solo in italiano` e `lingua=Solo italiano`) producono la stessa chiave di cache.

### 4.1 Tabella di Mappatura `sort_by` → `orderBy` (`translateSort` / `mapSortBy`)

| `sort_by` (TMDB Style) | Tipo | Espressione SQL `orderBy` | Costante DSL `S.*` | Note |
|---|---|---|---|---|
| `popularity.desc` | movie, series | `"popularity" DESC NULLS LAST` | `S.POPULAR` | Default per popolarità |
| `vote_average.desc` | movie, series | `"vote_average" DESC, "vote_count" DESC` | `S.TOP_RATED` | Voto medio con tie-break su voti |
| `revenue.desc` | movie | `"revenue" DESC NULLS LAST` | `S.REVENUE` | Incassi al botteghino |
| `revenue.desc` | series, tv | `"popularity" DESC NULLS LAST` | `S.POPULAR` | Fallback difensivo (la voce non è più nel menu serie) |
| `primary_release_date.desc`<br>`first_air_date.desc`<br>`release_date.desc` | movie | `"release_date" DESC NULLS LAST` | `S.NEWEST_MOVIE` | Nuove uscite film |
| `primary_release_date.desc`<br>`first_air_date.desc`<br>`release_date.desc` | series, tv | `"first_air_date" DESC NULLS LAST` | `S.NEWEST_TV` | Nuove uscite serie |
| `primary_release_date.asc`<br>`first_air_date.asc`<br>`release_date.asc` | movie | `"release_date" ASC NULLS LAST` | — | Uscite storiche film |
| `primary_release_date.asc`<br>`first_air_date.asc`<br>`release_date.asc` | series, tv | `"first_air_date" ASC NULLS LAST` | — | Uscite storiche serie |
| *(null / undefined / vuoto)* | movie, series | `"popularity" DESC NULLS LAST` | `S.POPULAR` | Fallback standard |

### 4.2 Esposizione nel Manifest (`manifest.js`, `VERSIONE_MANIFEST = '1.4.0'`)

- **Preset ordinabili**: `getCatalogExtra(cat)` restituisce l'extra costruito da `buildPresetExtra(type)`: `sortBy` con `SORT_OPTIONS_ITA` (film) o `SORT_OPTIONS_ITA_SERIES` (serie, senza Incassi), `lingua` con `LINGUA_OPTIONS`, `skip`. [profileProcessor.js:84](../src/api/configure/profileProcessor.js#L84) propaga `sortable` nei cataloghi salvati nel profilo.
- **Creazioni (`testo`/`intenti`)**: il menu `sortBy` è esposto e **applicato** da `serveCatalogoScritto` → `eseguiPiani({ sortBy })`; su più blocchi l'ordinamento scelto vince sul consensus (usato solo in assenza di `sortBy`).
- **Non ordinabili (`defaultExtra = [{ name: 'skip' }]`)**: `preset_anime_simulcast` (`sortable: false`, `_provider: 'airing_state'`), `preset_new_series_eps` (`sortable: false`, ordine SQL su `last_air_date`), tutti i cataloghi hero/scaffali del grafo e le tre watchlist.
- **Ricerca (`searchExtra = [{ name: 'search', isRequired: true }, { name: 'skip' }]`)**: `yaca_search_standard` (per `movie` e `series`; `yaca_search_ai` non esiste più).
- **Fingerprint del manifest**: [fingerprint.js:118-143, 184-216](../src/stremio/fingerprint.js#L118-L143) include gli `extra` di base e la sonda `getPresetExtraShape()` nella firma delle definizioni, così ogni modifica a `SORT_OPTIONS_ITA` o `LINGUA_OPTIONS` aggiorna `configVersion`.

---

## 5. I Preset, il Selettore Anime e la Rimozione dei `profileTemplates`

La conformità di un preset al tipo del profilo (via il selettore anime che ne proietta le leve: `only` / `exclude` / `null`; *la versione precedente di questa riga citava «le leve di modalità quando `MODI_ABILITATI=1`»: superata il 23/12/2026, ticket 02 della mappa `cura-e-api`*) è calcolata da `getCatalogKind` e `isCatalogConformant` in [catalogKind.js](../src/catalog/catalogKind.js#L67-L202):
- **Preset**: `type` + `isAnime` (`'yes'` o `'no'`), non dalla `category` (i due preset anime per bambini stanno in `👨‍👩‍👧‍👦 Bambini & Famiglia` ma sono `anime: 'yes'`; `preset_donghua` sta in `🏮 Solo Anime` ma è `anime: 'no'`).
- **20 hero di sistema e scaffali dinamici del grafo**: tutti `anime: 'agnostic'` (sempre conformi al gate del manifest; il contenuto viene filtrato per singolo item a valle).
- **Custom**: `type` dichiarato (`anime` → `anime: 'yes'`).

Dove agisce il vincolo:
1. **Manifest** ([manifest.js:162-176](../src/stremio/manifest.js#L162-L176)): esclude i preset non conformi e applica il selettore anime anche alle tre watchlist.
2. **Guardia backend** ([catalogHandler.js:134-137](../src/stremio/catalogHandler.js#L134-L137)): risponde `{ metas: [] }` a richieste dirette di cataloghi non conformi.
3. **Contenuti con paginazione a monte** ([catalogHandler.js:186-281](../src/stremio/catalogHandler.js#L186-L281)): quando un filtro post-fetch è attivo (`kidsMode`, `animeSelector`, `isAnimeCatalog`), `catalogHandler` pagina a monte fino a `MAX_PAGES` per riempire i 20 item invece di restituire pagine troncate; il marcatore `_isAnime` ha default `false` (`ANIME_MARKER_DEFAULT`, [src/anime/identita.js:18](../src/anime/identita.js#L18)).

> **Superata il 30/11/2026** dal ticket `04` della mappa `netflix-microgeneri` (commit `8f5dd08c`): i `profileTemplates` (`tpl_movies`, `tpl_series`, `tpl_otaku` e i template misti) sono stati **rimossi** da `src/catalog/presets.js`, API e frontend perché erano una catena morta mai renderizzata da nessun componente. I nuovi preset entrano in Esplora spenti di default e i selettori si configurano sul profilo (o tramite le modalità).
