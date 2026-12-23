# Internals di Stremio e Workaround Tecnici di YACA

Questo documento descrive il contratto HTTP di **YACA** verso i client Stremio, così com'è implementato al 01/12/2026: manifest dinamico, grammatica degli id tipizzati, schede serie e cache `meta_v2`, punti di degrado e sincronizzazione della libreria utente. È destinato a chi mantiene o integra la superficie Stremio (`src/stremio/`, `src/api/stremio.js`) e vuole conoscere i vincoli reali del protocollo prima di toccare rotte, extra o id.

> **Superata il 23/12/2026** dal ticket 02 della mappa `cura-e-api`: il manifest non conosce più le cinque modalità (`MODI_ABILITATI`, `src/profile/modo.js` e `attivazioneModi.js`, `config.cataloghi[modo]`, `config.activeModo`). I cataloghi attivi sono del **profilo** (`profile.catalogs`; chiave assente = seed di default, array vuoto = niente), le leve vengono dal **tipo** (`generale | anime | bambini`, [`src/profile/tipo.js`](../src/profile/tipo.js)), e con una istantanea viva il manifest dichiara le righe dell'istantanea (ticket 16–17: [CURA_AND_AGENT_API.md](CURA_AND_AGENT_API.md), [PROFILE_AND_IDENTITY.md](PROFILE_AND_IDENTITY.md)). Le righe di questo documento che citano `MODI_ABILITATI`, `leggiModoAttivo`, `config.cataloghi[modo]`, `activeModo` o `cataloghiDelModo` vanno lette come storia.

---

## 1. Il manifest dinamico (`src/stremio/manifest.js`)

Il manifest è generato dinamicamente senza SDK esterno (Express nativo in [src/api/stremio.js:95-123](../src/api/stremio.js#L95-L123)) tramite `buildRootManifest` e `buildManifest` in [src/stremio/manifest.js:99-309](../src/stremio/manifest.js#L99-L309).

| Campo | Valore attuale (01/12/2026) | Sorgente |
|---|---|---|
| `id` | `org.stremio.yaca.catalog` | [manifest.js:290](../src/stremio/manifest.js#L290) |
| `version` | `1.4.0` (oppure `1.4.0+<configVersion>` con `-` al posto di `_`) | [manifest.js:38,120-121](../src/stremio/manifest.js#L38) |
| `resources` | `['catalog', 'meta']` (`[]` sul root manifest) | [manifest.js:295-298](../src/stremio/manifest.js#L295-L298) |
| `types` | `['movie', 'series', 'anime', 'other']` (`[]` sul root manifest) | [manifest.js:299](../src/stremio/manifest.js#L299) |
| `idPrefixes` | `['tt', 'tmdb:', 'kitsu:']` | [manifest.js:301](../src/stremio/manifest.js#L301) |
| `behaviorHints` | `{ configurable: true, configurationRequired: false }` (`true` sul root manifest) | [manifest.js:110-113,302-305](../src/stremio/manifest.js#L302-L305) |

### 1.0 Tabella delle rotte HTTP montate (`src/api/stremio.js`, `src/api/staticPosters.js`, `index.js`)

Tutte le rotte Stremio sono montate su `/` in [index.js:110](../index.js#L110) (`stremioRoutes`) e [index.js:107](../index.js#L107) (`registerStaticPostersRoute`):

| Metodo | Path | Risposta / Comportamento | Codici di errore / degrado | Sorgente |
|---|---|---|---|---|
| `GET` | `/manifest.json` | JSON `buildRootManifest(hostUrl)` (`configurationRequired: true`) | — | [stremio.js:95-100](../src/api/stremio.js#L95-L100) |
| `GET` | `/:userHandle/manifest.json`<br>`/:userHandle/:configVersion/manifest.json` | JSON `buildManifest(...)` con `Cache-Control: no-cache, no-store, must-revalidate` | `!userConfig` → `200` `buildRootManifest`; eccezione in `resolveProfileShelves`/`buildManifest` → `500` `{ error }` | [stremio.js:103-123](../src/api/stremio.js#L103-L123) |
| `GET` | `/:userHandle/catalog/:type/:id.json`<br>`/:userHandle/catalog/:type/:id/:extra.json`<br>`/:userHandle/:configVersion/catalog/:type/:id.json`<br>`/:userHandle/:configVersion/catalog/:type/:id/:extra.json` | JSON `{ metas: [...] }` con `Cache-Control: max-age=60, public` | Errore DB su `resolveUserConfig`, `!userConfig` o eccezione runtime → `200` `{ metas: [] }` | [stremio.js:128-197](../src/api/stremio.js#L128-L197) |
| `GET` | `/:userHandle/meta/:type/:id.json`<br>`/:userHandle/:configVersion/meta/:type/:id.json` | JSON `{ meta: ... }` con `Cache-Control: max-age=86400\|1800\|60, public` | Errore DB, `!userConfig`, id invalido/incompatibile o eccezione → `200` `{ meta: null }` | [stremio.js:200-249](../src/api/stremio.js#L200-L249) |
| `GET` | `/:userHandle/stream/:type/:id.json`<br>`/:userHandle/:configVersion/stream/:type/:id.json` | **Legacy ancora raggiungibile**: `200` `{ streams: [] }`; resta per i manifest in cache sui client già installati (il manifest corrente non dichiara `stream`) | — | [stremio.js:252-260](../src/api/stremio.js#L252-L260) |
| `GET` | `/:userHandle/configure` | Redirect `302` a `FRONTEND_URL` (se `/` o `http:`/`https:` valido) oppure `/` | — | [stremio.js:260-275](../src/api/stremio.js#L260-L275) |
| `GET` | `/images/poster/:type/:id/:episode`<br>`/images/poster/:type/:id/:episode/:cacheBuster` | **Legacy ancora raggiungibile**: redirect `302` verso `/erdb-poster/...` (`urlPosterDaRottaLegacy`) | Id non riconoscibile → `404` `'Poster non disponibile'` | [stremio.js:281-298](../src/api/stremio.js#L281-L298) |
| `GET` | `/images/fallback` | Redirect `302` a `query.url` (HEAD 8 s, cache `erdb_head`) o `query.fallback` | `url` assente/404/timeout e `fallback` assente → `200` PNG 1×1 (`max-age=300`) | [stremio.js:287-317](../src/api/stremio.js#L287-L317) |
| `GET` | `/erdb-poster/health` | Stato volume ERDB JSON (`Cache-Control: no-cache`) | `!stato.ok` → `503` | [staticPosters.js:239-244](../src/api/staticPosters.js#L239-L244) |
| `GET` | `/erdb-poster/versioni` | `{ ok, contratto, versioni, volume }` (`Cache-Control: no-cache`) | `!stato.ok` → `503` | [staticPosters.js:246-256](../src/api/staticPosters.js#L246-L256) |
| `GET` | `/erdb-poster/:file` | File `.jpg`/`.jpeg`/`.webp` (`Cache-Control: public, max-age=86400`), con rendering on-miss ERDB | Nome/estensione/path non validi o miss senza `fallback` ammesso → `404` (`max-age=300`); con `fallback` in `FALLBACK_HOSTS` → `302` | [staticPosters.js:258-309](../src/api/staticPosters.js#L258-L309) |

### 1.0b Costanti di `src/stremio/manifest.js` e campi per profilo

- **Costanti dichiarate in [src/stremio/manifest.js](../src/stremio/manifest.js)**:
  - `WATCHLIST_IDS`: `Set(['yaca_watchlist_movies', 'yaca_watchlist_series', 'yaca_watchlist_anime'])` ([manifest.js:10](../src/stremio/manifest.js#L10)).
  - `defaultExtra`: `[{ name: 'skip' }]` ([manifest.js:13](../src/stremio/manifest.js#L13)).
  - `LINGUA_OPTIONS`: `['Tutte', 'Solo italiano']` ([manifest.js:20](../src/stremio/manifest.js#L20)).
  - `presetExtra`: forma costruita da `buildPresetExtra(type)` ([manifest.js:18-27](../src/stremio/manifest.js#L18-L27)): per i film `sortBy` con `SORT_OPTIONS_ITA` (`['Popolarità','Voto Medio','Data di Uscita','Incassi','Solo in italiano']`); per le serie `SORT_OPTIONS_ITA_SERIES` senza «Incassi» (`['Popolarità','Voto Medio','Data di Uscita','Solo in italiano']`), poi `lingua` con `LINGUA_OPTIONS` e `skip`.
  - `searchExtra`: `[{ name: 'search', isRequired: true }, { name: 'skip' }]` ([manifest.js:28](../src/stremio/manifest.js#L28)).
  - `VERSIONE_MANIFEST`: `'1.4.0'` ([manifest.js:38](../src/stremio/manifest.js#L38)).
  - `WATCHLIST_CATALOGS`: array congelato delle 3 righe watchlist ([manifest.js:46-53](../src/stremio/manifest.js#L46-L53)).
- **Campi del manifest che variano per profilo / `userConfig` in `buildManifest`** ([manifest.js:119-309](../src/stremio/manifest.js#L119-L309)):
  - `version`: `'1.4.0+<configVersion>'` (con `_` sostituiti da `-`) se `userConfig.configVersion` è presente, altrimenti `'1.4.0'` ([manifest.js:120-121,291](../src/stremio/manifest.js#L120-L121)).
  - `configurationURL`: `${hostUrl}/${configHandle}/configure` dove `configHandle = userHandle || userConfig?.userHandle || userConfig?.addonUuid || 'unknown'` ([manifest.js:288,307](../src/stremio/manifest.js#L288)).
  - `catalogs`: dipende da `activeProfileId` (`risolviProfiloAttivo`), dalle modalità attive (`MODI_ABILITATI=1` → `leggiModoAttivo` + `derivaLeve` + `statoCataloghiModo`), da `typeSelectors`, `shelvesList`, `shelvesOnly`; con `MODI_ABILITATI=1` la lista attiva viene da `config.cataloghi[modo]` (whitelist; chiave assente = seed di default, array vuoto = niente), con il flag spento resta il percorso legacy (`selectedPresets`/`profile.catalogs`/`customCatalogs`) ([manifest.js:132-360](../src/stremio/manifest.js#L132-L360), [cataloghiDefault.js](../src/profile/cataloghiDefault.js)).

### 1.1 Composizione per profilo e per modalità

`buildManifest(userConfig, hostUrl, userHandle, options)` costruisce `catalogs` in questo ordine:

1. **Ricerca unificata** (2 voci, omesse se `shelvesOnly`): `yaca_search_standard` per `movie` e `series` con `searchExtra = [{ name: 'search', isRequired: true }, { name: 'skip' }]` ([manifest.js:28,207-208](../src/stremio/manifest.js#L207-L208)). La ricerca è una sola: `yaca_search_ai` non viene più dichiarata nel manifest e la fusione locale/AI avviene dietro `cercaUnificata` ([src/ricerca/registry.js:123-132](../src/ricerca/registry.js#L123-L132)).
2. **Watchlist personale** (fino a 3 voci, `WATCHLIST_CATALOGS` in [manifest.js:46-53](../src/stremio/manifest.js#L46-L53)):
   - `yaca_watchlist_movies` (`type: 'movie'`)
   - `yaca_watchlist_series` (`type: 'series'`)
   - `yaca_watchlist_anime` (`type: 'series'`) — dichiara `type: 'series'` e non `'anime'`: in Stremio dichiarare `type: 'anime'` sulla watchlist faceva ricadere l'apertura su `movie` e apriva un'altra opera in caso di collisione numerica TMDB.
   - Le tre righe rispettano il selettore `anime`/medium della modalità (`servibileWatchlist` in [cataloghiDefault.js](../src/profile/cataloghiDefault.js)). Con `MODI_ABILITATI=1` sono voci normali della whitelist `config.cataloghi[modo]`: seminate in testa e accese quando la chiave è assente, disattivabili e riordinabili; non sono più aggiunte incondizionatamente al manifest.
3. **Righe hero / scaffali dinamici** ([shelvesResolver.js:80-263](../src/stremio/shelvesResolver.js#L80-L263), `catalogDefinitionsFromShelves` in [src/catalog/registry.js:311-328](../src/catalog/registry.js#L311-L328)): con `MODI_ABILITATI=1` il manifest dichiara **solo** gli id presenti in `config.cataloghi[modo]` (o il seed di default quando la chiave è assente: watchlist + scaffali correnti per slot + preset legacy mappabili), nell'ordine utente, dopo le due ricerche fisse. Non esiste più il filtro su `selectedPresets` né il fallback «mostra tutte le righe» in modalità: uno scaffale ruotato dal grafo che non è nella lista non compare. `shelvesResolver.js` continua a filtrare gli scaffali `anime` quando la modalità esclude gli anime (`filtraScaffaliPerModo`, [shelvesResolver.js:43-48](../src/stremio/shelvesResolver.js#L43-L48)).
4. **Preset / cataloghi / creazioni**: con `MODI_ABILITATI=1` il ciclo della whitelist risolve ogni id (watchlist, scaffale, preset, profilo, custom) via `resolveCatalogDefinition` e lo dichiara solo se conforme alla modalità; l'ordine è quello di `cataloghi[modo].ordine` dopo le due ricerche. Con il flag spento restano il percorso legacy (`profile.catalogs`, poi `customCatalogs`).

> [!NOTE]
> **Come ci si è arrivati — storia della versione manifest (`1.0.4` → `1.4.0`)**:
> Stremio conserva il manifest finché la stringa `version` (o l'URL di installazione) non cambia.
> - **27/11/2026 (`1.0.4` → `1.1.0`)**: aggiunto `skip` a `searchExtra`, ma finché la versione restava `1.0.4` Stremio non chiedeva la seconda pagina di ricerca.
> - **29/11/2026 (`1.1.0` → `1.2.0`, commit `aafaede6`)**: la watchlist è stata legata al selettore anime; senza bump della versione i client servivano la riga film vuota dentro la tab serie dalla propria cache locale.
> - **30/11/2026 (`1.2.0` → `1.3.0`, commit `6da47538`)**: aggiunto l'extra `lingua` (`['Tutte', 'Solo italiano']`) a `presetExtra`.
> - **01/12/2026 (`1.3.0` → `1.4.0`, commit `f21ee184`)**: aggiunta la voce `'Solo in italiano'` (`SORT_ITA`) anche dentro `sortBy` (`SORT_OPTIONS_ITA`) e inclusa la forma degli extra nella firma del manifest.

### 1.2 Selettori `extra`, regola dei tre menu inline e filtro ITA per riga

Ogni catalogo dichiarabile ha uno di questi tre `extra` ([manifest.js:13-28,70-88](../src/stremio/manifest.js#L13-L28)):

- `defaultExtra`: `[{ name: 'skip' }]` — usato su watchlist, hero e cataloghi non ordinabili (`sortable === false` o `_provider` `airing_state` / `anilist_simulcast`), inclusi `preset_anime_simulcast` e `preset_new_series_eps`.
- `searchExtra`: `[{ name: 'search', isRequired: true }, { name: 'skip' }]`.
- `presetExtra` (dipendente dal tipo di catalogo, [manifest.js:18-27](../src/stremio/manifest.js#L18-L27)):
  1. `sortBy`: film = `SORT_OPTIONS_ITA` = `['Popolarità', 'Voto Medio', 'Data di Uscita', 'Incassi', 'Solo in italiano']`; serie = `SORT_OPTIONS_ITA_SERIES` = stesse voci **senza** «Incassi» (`tv` non ha la colonna `revenue`, quindi il menu non la promette);
  2. `lingua` (`options: ['Tutte', 'Solo italiano']`, [manifest.js:20-25](../src/stremio/manifest.js#L20-L25));
  3. `skip`.

In `stremio-web` (`src/routes/Discover/styles.less`) la regola CSS `.select-input:nth-child(n+4) { display: none; }` nasconde dal quarto selettore in poi. Con `[Tipo, Catalogo, ...extra]`, i tre posti inline visibili sono **Tipo, Catalogo e `sortBy`**, mentre `lingua` finisce dietro l'icona a imbuto («Filtri»). Per questo la scelta «Solo in italiano» vive in **entrambi** i menu (`sortBy` e `lingua`): in ingresso a `catalogHandler` ([src/stremio/catalogHandler.js:54-99](../src/stremio/catalogHandler.js#L54-L99)) entrambe le porte accendono `onlyIta: true` per la richiesta corrente e normalizzano l'extra — via `lingua`, `sortBy: 'popularity.desc'` **canonico** se non c'è un altro ordinamento esplicito. In tal modo `sortBy=Solo in italiano` e `lingua=Solo italiano` producono la stessa chiave di cache. [src/api/stremio.js:166-173](../src/api/stremio.js#L166-L173) evita di tradurre `SORT_ITA` con `getSortByValue` prima che `catalogHandler` lo consumi.

### 1.3 Riconciliazione all'avvio, `userHandle` e tetto di 8 KB

- **Riconciliazione e firma (`fingerprint.js`, `reconciler.js`)**: Stremio ricarica il manifest solo se cambia l'URL `/{userId}/{configVersion}/manifest.json` (`configVersion` = `nanoid(8)`, [src/api/configure/index.js:152](../src/api/configure/index.js#L152)). All'avvio `reconcileManifests()` ([src/stremio/reconciler.js:20-126](../src/stremio/reconciler.js#L20-L126)) confronta `buildManifestFingerprint` ([src/stremio/fingerprint.js:227-277](../src/stremio/fingerprint.js#L227-L277)) con `manifestFingerprint` salvato: se differisce, rigenera `configVersion`, imposta `pendingStremioResync = true` e chiama `updateStremioAddonCollection` ([src/stremio/collection.js:61-131](../src/stremio/collection.js#L61-L131)). Si disattiva con `DISABLE_MANIFEST_RECONCILE=1` ([index.js:231-236](../index.js#L231-L236)).
- **[`buildManifestDefinitionsSignature`](../src/stremio/fingerprint.js#L196-L216)**: include i cataloghi restituiti da `buildManifest({})` (con i relativi `extra`), i preset di `presets.js` e la sonda [`getPresetExtraShape()`](../src/stremio/fingerprint.js#L184-L194). Con `MODI_ABILITATI=1`, l'impronta include anche `activeModo` e `cataloghiDelModo` ([fingerprint.js:266-273](../src/stremio/fingerprint.js#L266-L273)). Segreti, pesi e filtri SQL restano esclusi.
- **Build in-process del manifest ([collection.js:85-107](../src/stremio/collection.js#L85-L107))**: `updateStremioAddonCollection` costruisce il manifest in-process invece di scaricarlo dalla `manifestUrl` pubblica (all'interno del container l'hostname pubblico Tailscale non risolve via DNS e il fetch falliva), poi invia `POST /api/addonCollectionSet` ad `api.stremio.com`.
- **Chi è `userHandle` (Two-Table Split)**: ogni rotta `/:userHandle/...` passa per `UserConfig.resolveUserConfig(handle)` ([src/models/UserConfig.js:313-339](../src/models/UserConfig.js#L313-L339)), che cerca prima `AddonConfig` per `addonUuid` (tabella anonima) e in fallback `UserAccount` per `userId` (credenziali private). Le query su `AddonConfig` e `UserAccount` nel ramo UUID partono in parallelo (`Promise.all`).
- **Redirect configurazione**: `GET /:userHandle/configure` ([src/api/stremio.js:260-275](../src/api/stremio.js#L260-L275)) reindirizza con 302 a `FRONTEND_URL` (validando protocollo `http`/`https` o path relativo `/`) per non esporre l'handle nei referral.
- **Tetto di 8 KB**: il backend Stremio (`POST /api/addonCollectionSet`) rifiuta i manifest oltre **8.192 byte** (`{"error":"Max descriptor size reached"}`), senza alcun guard preventivo in YACA. Misure di riferimento sul manifest simulato al **20/09/2026** (`JSON.stringify` + `Buffer.byteLength` quando `presetExtra` aveva solo `sortBy` e `skip`, e base fissa di 16 cataloghi):
  - boilerplate 0 cataloghi: **654 B**; catalogo base con solo `skip`: **~95 B**; catalogo preset con `sortBy` + `skip`: **~204 B**;
  - **27 preset** (43 cataloghi): **8.181 B** (sotto 8.192); **28 preset** (44 cataloghi): **8.382 B** (oltre il tetto).
  - Dal 30/11–01/12/2026 `presetExtra` include anche `lingua` (`+73 B`/preset indicato in [manifest.js:14](../src/stremio/manifest.js#L14)) e `SORT_ITA` (`+19 B`/preset misurato nel commit `f21ee184`: 17 preset → 6,0 KB), quindi il margine massimo di preset è più basso (~20–24 preset a seconda delle righe hero attive; soglia esatta post-1.4.0 da rimisurare).
- **Ordinamento delle creazioni**: `serveCatalogoScritto` passa `ctx.sortBy` a `eseguiPiani`; un `sortBy` esplicito di Stremio sovrascrive l'`ordina` del testo. Su più blocchi la finestra viene fusa e riordinata con `sortItemsBySort` (consensus+popolarità solo quando nessun `sortBy` è scelto). Anche `executeUniversalPipeline` applica lo stesso ordinamento finale quando riceve `sortBy`.

### 1.4 Profili, `anime` e `other`

- Il cambio profilo/modalità non si effettua dal client Stremio: va fatto dalla dashboard web (`POST /api/configurazione` o `POST /api/profilo/modi/attiva`).
- `manifest.types` dichiara `['movie', 'series', 'anime', 'other']` ([manifest.js:299](../src/stremio/manifest.js#L299)). Poiché Cinemeta risponde solo a `movie` e `series`, per `anime` e `other` i metadati devono arrivare da YACA, e gli stream dagli addon esterni usano prefissi `tt` o `kitsu:` (non `tmdb:`).

---

## 2. Grammatica degli ID tipizzati e allineamento

Su TMDB film e serie usano due namespace numerici indipendenti che si sovrappongono: **5.972** id numerici risultano presenti in entrambe le tabelle `movies` e `tv` sul dump locale verificato il 29/11/2026 (es. `46296` è *Spartacus* in `tv` e *Simon & Malou* in `movies`; `1396` è *Breaking Bad* in `tv` e *Lo specchio* in `movies`). Inoltre Stremio tratta `tmdb:<id>` privo di tipo come film: servire `tmdb:46296` su `yaca_watchlist_series` apriva il film sbagliato o una scheda vuota per i titoli presenti solo in `tv`.

### 2.1 Forme degli ID usate da YACA

| Forma | Dove si usa | Note |
|---|---|---|
| `tt<cifre>` | Card film allineate (`allineaIdFilm`), episodi serie (`alignVideoIdsToRequestedForm`), watchlist IMDb, Trakt | Preferito dagli addon streaming (es. Torrentio). |
| `tmdb:tv:<id>` / `tmdb:movie:<id>` | Watchlist serie/anime ([WatchlistProvider.js:52-63](../src/stremio/providers/WatchlistProvider.js#L52-L63)), chiavi ERDB ([StremioFormatter.js:133-141](../src/stremio/formatters/StremioFormatter.js#L133-L141)) | `tmdb:series:<id>` in ingresso viene normalizzato a `tmdb:tv:<id>`. |
| `tmdb:<id>` | Cataloghi DuckDB / discovery, watchlist film non-anime | Forma legacy non tipizzata; per le serie in watchlist viene promossa a `tmdb:tv:<id>`. |
| `kitsu:<id>` / `kitsu:<id>:<ep>` | Card/schede anime in simulcast e episodi anime ([meta.js:144,159](../src/stremio/meta.js#L144)) | Escluso dalla riscrittura IMDb. |
| `<id>_ita_offset` | Card doppiata nel catalogo simulcast anime ([airing.js:804](../src/anime/airing.js#L804)) | Suffisso di presentazione: va rimosso prima di qualsiasi lookup. |
| `tt<id>:<S>:<E>` / `tmdb:<id>:<S>:<E>` | `meta.videos[].id` delle serie non-anime ([meta.js:181-214](../src/stremio/meta.js#L181-L214), [tmdb.js:436](../src/clients/tmdb.js#L436)) | `tt…:S:E` quando `imdb_id` è noto (da DuckDB `resolveTmdbToImdb` o `clients/tmdb.resolveImdbId`), altrimenti `tmdb:<id>:<S>:<E>`. |

### 2.2 Chi scrive e chi legge gli ID

**Chi li scrive:**
- [WatchlistProvider.js:52-63,219-231](../src/stremio/providers/WatchlistProvider.js#L52-L63): `typedWatchlistMetaId(item, stremioType)` emette `tmdb:tv:<id>` per `stremioType === 'series'` (e `tmdb:movie:<id>` per film anime); `tipoStremioDi(item)` risolve il medium di item `type: 'anime'` tramite prefisso esplicito → `anime/mapping` → lookup DuckDB `resolveAnimeItemsFromDump` → fallback `'series'`, senza mai restituire `type: 'anime'` verso Stremio.
- [StremioFormatter.js:102-150](../src/stremio/formatters/StremioFormatter.js#L102-L150): `getErdbId` produce `tmdb:movie:<id>`, `tmdb:tv:<id>`, `kitsu:<id>` o `tt…` per i file poster ERDB.
- [src/stremio/meta.js:541-554](../src/stremio/meta.js#L541-L554): `allineaIdFilm` allinea in uscita dal catalogo gli id dei **soli film** (`type === 'movie'`) verso `_imdbId` (`tt…`, preservando `_ita_offset`).
- [src/stremio/meta.js:181-236](../src/stremio/meta.js#L181-L236): `resolveImdbIdPerEpisodi` + `alignVideoIdsToRequestedForm` riscrivono `meta.videos[].id` delle serie non-anime in `tt…:S:E` lasciando invariato `meta.id` (Stremio lega libreria e stato «visto» a `meta.id`).
- [src/library/identity.js:45-57](../src/library/identity.js#L45-L57): `normalizeLibraryId` normalizza gli id salvati in `UserLibraryItem` (`tt…`, `tmdb:<id>`, `kitsu:<id>` senza `:tv:`/`:movie:`), mentre `resolveCanonicalKeys` disambigua la tabella DuckDB tramite `resolveItemMediaType`.
- [src/clients/idMapping.js:9-90](../src/clients/idMapping.js#L9-L90): `translateImdbToTmdb(imdbId, apiKey)` traduce `tt…` → `{ id: 'tmdb:<id>', type }` consultando RAM → `indice.resolveImdbIds` → `ImdbToTmdbMapping` → `/find/{imdbId}` TMDB.

**Chi li legge:**
- [src/catalog/contentId.js:1-37](../src/catalog/contentId.js#L1-L37): `normalizeContentId` e `getBaseId` (vedi callout sotto).
- [src/stremio/meta.js:425-448](../src/stremio/meta.js#L425-L448): `metaHandler` accetta `^tmdb:(?:(movie|tv|series):)?(\d+)$`, verifica che l'eventuale `idMedium` sia compatibile con `type` (altrimenti logga `motivo=tipo_id_incompatibile` e risponde `{ meta: null }`), poi chiama `normalizzaTmdbId` per lavorare con l'id numerico nudo e in `buildResponseMeta` ([meta.js:303](../src/stremio/meta.js#L303)) ripristina `risposta.id = originalId`.
- [src/stremio/badges.js:27-60](../src/stremio/badges.js#L27-L60): `annotationKeyFor` legge `tmdb:movie:<id>`, `tmdb:tv:<id>`, `tmdb:series:<id>`, `tmdb:<id>`, `tt…` e `kitsu:…` per il lookup in `itaAnnotations`.
- [src/anime/identita.js:186-204](../src/anime/identita.js#L186-L204) (`extractAnimeTmdbId`) e [src/anime/airing.js:540-560](../src/anime/airing.js#L540-L560) (`findDocument`): estraggono l'id numerico da entrambe le forme (`tmdb:<id>` e `tmdb:<tipo>:<id>`) dopo aver tolto `_ita_offset`.

### 2.3 Specifica grammaticale e normalizzazione (`contentId.js`, `meta.js`)

Produzioni accettate in ingresso da `metaHandler` ([src/stremio/meta.js:413,425-448](../src/stremio/meta.js#L413)) dopo rimozione dell'eventuale suffisso `_ita_offset`:

```text
id          := imdb-id | tmdb-id | kitsu-id
imdb-id     := "tt" <cifre>+
tmdb-id     := "tmdb:" [ ("movie" | "tv" | "series") ":" ] <cifre>+   (case-insensitive su tipo)
kitsu-id    := "kitsu:" <cifre>+ [ ":" <segmenti> ]
```

- **Esempi validi per `metaHandler`**: `tt1442449`, `tmdb:46296`, `tmdb:tv:46296`, `tmdb:series:46296` (su `type='series'`), `tmdb:movie:27205` (su `type='movie'`), `kitsu:142`, `kitsu:142_ita_offset`.
- **Esempi non validi / scartati in `metaHandler`**:
  - `tmdb:movie:46296` richiesto con `type='series'` oppure `tmdb:tv:27205` con `type='movie'` → logga `motivo=tipo_id_incompatibile` e ritorna `{ meta: null }` ([meta.js:430-433](../src/stremio/meta.js#L430-L433));
  - `tmdb:abc` → `normalizzaTmdbId` ([meta.js:346-350](../src/stremio/meta.js#L346-L350)) restituisce `null` → logga `motivo=tmdb_id_non_valido` e ritorna `{ meta: null }` ([meta.js:513-515](../src/stremio/meta.js#L513-L515));
  - `anilist:21` o `yaca:123` → logga `motivo=prefisso_id_non_riconosciuto` e ritorna `{ meta: null }` ([meta.js:516-518](../src/stremio/meta.js#L516-L518)).
- **Funzioni di normalizzazione in [src/catalog/contentId.js:1-37](../src/catalog/contentId.js#L1-L37)**:
  - `normalizeContentId(id)` ([contentId.js:1-19](../src/catalog/contentId.js#L1-L19)): per prefissi `tmdb:`, `kitsu:`, `anilist:` (case-insensitive) estrae il primo segmento puramente numerico `^\d+$` dopo il prefisso (fallback all'ultimo segmento se assente); per altri prefissi (`tt123`, `yaca:signature:movie:tt123`) restituisce l'ultimo segmento dopo `:`. Esempi: `'tmdb:123:1:5'` → `'123'`, `'tmdb:tv:1396'` → `'1396'`, `'yaca:signature:movie:tt123'` → `'tt123'`.
  - `getBaseId(id)` ([contentId.js:21-37](../src/catalog/contentId.js#L21-L37)): per stringhe con prefisso `tmdb:`, `kitsu:` o `anilist:` preserva il secondo segmento alfabetico `^[a-z]+$` in minuscolo se presente (`'tmdb:tv:1396'` → `'tmdb:tv:1396'`), mentre riduce gli id episodio senza tipo al solo titolo (`'tmdb:123:1:5'` → `'tmdb:123'`); per gli altri id (`tt…`) restituisce la stringa invariata.

> [!IMPORTANT]
> **Doppia trappola del 29/11/2026 su `src/catalog/contentId.js` (commit `62cd5238` e `1dd51fd7`)**:
> 1. **Un id episodio non è il numero dell'episodio**: in precedenza `normalizeContentId` prendeva l'ultimo segmento dopo `:`. Su `tmdb:123:1:5` restituiva `'5'` (il numero dell'episodio) invece di `'123'`, facendo collidere l'episodio con qualunque film o serie avente id `5` in pool, impressioni e seed. **Regola attuale**: per i prefissi `tmdb:`, `kitsu:`, `anilist:` restituisce il **primo segmento numerico** dopo il prefisso (`normalizeContentId('tmdb:123:1:5') === '123'`, `normalizeContentId('tmdb:tv:1396') === '1396'`); per `yaca:…:tt123` e gli altri prefissi resta l'ultimo segmento ([contentId.js:13-18](../src/catalog/contentId.js#L13-L18)).
> 2. **La base di un id tipizzato tiene il tipo**: dopo il primo fix, `getBaseId('tmdb:tv:1396')` restituiva `'tmdb:1396'`, uguale alla chiave di un film con lo stesso numero, causando fusioni tra film e serie nel merger dei consensi. **Regola attuale**: `getBaseId` preserva il tipo se presente subito dopo il prefisso (`getBaseId('tmdb:tv:1396') === 'tmdb:tv:1396'`), lascia invariato `tmdb:1396`, e riduce gli id con stagione/episodio al titolo senza tipo (`getBaseId('tmdb:123:1:5') === 'tmdb:123'`) ([contentId.js:21-37](../src/catalog/contentId.js#L21-L37)).

---

## 3. Meta delle serie, episodi e cache `meta_v2`

### 3.1 Perché le serie perdevano gli episodi (29/11/2026)

Il 29/11/2026 tutte le serie richieste tramite id IMDb (come `tt1442449`, *Spartacus*) o dal percorso indice locale uscivano da `/meta/series/...` con `videos: []`, venendo disegnate da Stremio come film (diagnosi in [.scratch/serie-senza-episodi/diagnosi.md](../.scratch/serie-senza-episodi/diagnosi.md), risolta in `c1f7d26a`). Le cause erano tre:

1. `translateImdbToTmdb` restituiva `'tmdb:46296'` dal dump DuckDB e `'46296'` da MongoDB/TMDB. `getTmdbMetaDetails` toglieva `'tmdb:'` (quindi scaricava gli episodi), ma subito dopo `resolveAnimeEpisodes` chiamava `fetchTmdbEpisodes` con `'tmdb:46296'`: la URL diventava `/tv/tmdb:46296` → **404** → `[]`, che **sovrascriveva** `meta.videos` già popolato.
2. La scheda con `videos: []` veniva salvata in cache per 6 ore e servita come `fresh` (saltando log ed enrichment).
3. Il commit intermedio `45f8a649` aveva spostato il nome cache a `meta_v2`, ma `meta_v2` non era gestito in `deriva()` ([src/cache/index.js](../src/cache/index.js)) e finiva nel ramo `default` sotto chiave MD5 opaca in `default_cache` invece che in `final_meta_cache`.

### 3.2 Flusso attuale e chiave di cache `meta_v2`

Oggi il flusso in [src/stremio/meta.js:410-536](../src/stremio/meta.js#L410-L536) e [src/cache/index.js:235-243](../src/cache/index.js#L235-L243) applica queste garanzie:

1. **Normalizzazione unica dell'id TMDB**: subito dopo la risoluzione da `tmdb:`, `tt` o `kitsu:`, `normalizzaTmdbId(tmdbId)` ([meta.js:346-350](../src/stremio/meta.js#L346-L350)) estrae l'id numerico nudo (o `null`). In difesa in profondità, anche `fetchTmdbEpisodes` ([src/clients/tmdb.js:364-370](../src/clients/tmdb.js#L364-L370)) converte `BigInt`, rimuove `tmdb:` e restituisce `[]` su id non numerici.
2. **Namespace e chiave di cache `meta_v2`**:
   - Namespace dichiarato in `metaHandler`: `nome: 'meta_v2'` ([meta.js:450-457](../src/stremio/meta.js#L450-L457)).
   - Istanza cache: `finalMetaCache` (`CacheManager('final_meta_cache', { ramMax: 300, ramTtlMs: 3600000 })`, [src/cache/index.js:7,30-33](../src/cache/index.js#L7)).
   - Chiave leggibile derivata da `deriva()` ([src/cache/index.js:235-243](../src/cache/index.js#L235-L243)): **`meta_v2_<id>_<mediaType>`** (es. `meta_v2_46296_series`), con prefisso `tmdb:` rimosso prima della composizione così forme diverse non duplicano la voce.
   - TTL di default: **14 giorni** (`movie`), **6 ore** (`series`). Prima di scrivere vengono rimossi i campi transitori `_keywordNames`, `_numberOfSeasons`, `_originalLanguage` ([meta.js:503-505](../src/stremio/meta.js#L503-L505)).
3. **Arricchimento e self-healing delle serie**:
   - Una voce `fresh` di `type === 'series'` priva di episodi (`!haEpisodi(cachedMeta)`) viene invalidata al volo (`cacheStatus = 'miss'`, log `motivo=cache_senza_episodi`, [meta.js:464-470](../src/stremio/meta.js#L464-L470)) e ricostruita.
   - `arricchisciEpisodiSerie` ([meta.js:377-405](../src/stremio/meta.js#L377-L405)) interroga `getTmdbMetaDetails` e chiama `resolveAnimeEpisodes` **solo se** `videos` è ancora vuoto e `_numberOfSeasons` è valorizzato; `resolveAnimeEpisodes` ([meta.js:357-370](../src/stremio/meta.js#L357-L370)) non sovrascrive mai una griglia già presente. Se gli episodi restano vuoti, restituisce un `motivo` esplicito (`anime_episodi_da_kitsu`, `tmdb_senza_episodi`, `tmdb_errore: …`, `indice_senza_stagioni`, `anime_mappatura_kitsu_vuota`, `episodi_non_recuperati`).
   - Se una serie resta senza episodi dopo il calcolo, viene salvata in `meta_v2` con `TTL_SCHEDA_SENZA_EPISODI_MS = 60 * 1000` (60 s, [meta.js:27,507-508](../src/stremio/meta.js#L27)) e la rotta `/meta/` emette `Cache-Control: max-age=60, public` (altrimenti `1800` per serie con episodi, `86400` per film, [src/api/stremio.js:238-243](../src/api/stremio.js#L238-L243)).
4. **Immutabilità e adattamento per-request (`buildResponseMeta`, [meta.js:286-308](../src/stremio/meta.js#L286-L308))**: clona la voce di cache, normalizza `_isAnime`, ripristina `id = originalId`, allinea gli id episodio delle serie non-anime a `tt…:S:E` (`alignVideoIdsToRequestedForm`), rimuove `defaultVideoId` sulle serie non-anime e sposta gli speciali (`season === 0`) in coda (`preparaListaEpisodi`, [meta.js:257-281](../src/stremio/meta.js#L257-L281)).

---

## 4. Mapping anime, stream e badge ITA (rimandi)

- **Mapping Kitsu↔TMDB e marcatore `_isAnime`**: vedi [KITSU_MAPPING.md](KITSU_MAPPING.md). In sintesi, `isAnimeContent` ([src/anime/identita.js:127-181](../src/anime/identita.js#L127-L181)) usa lo store a tre stati (`'si' | 'non-lo-so' | 'no'`) prodotto dall'artefatto `anime-mappings.json` (`services/anime-source`) e applica l'euristica solo su `'non-lo-so'`; `applyKitsuMappingToMeta` ([src/stremio/meta.js:134-176](../src/stremio/meta.js#L134-L176)) converte gli episodi anime in `kitsu:{kitsuId}:{kitsuEpisode}` e imposta `behaviorHints.defaultVideoId = kitsu:{kitsuId}` sui film anime.
- **Badge episodi e ITA**: vedi [EPISODE_BADGES.md](EPISODE_BADGES.md) e [CATALOG_LOGIC.md](CATALOG_LOGIC.md#5-il-sistema-dei-badge-ita-anime--stato-episodi). `catalogHandler` applica `applyPostCacheBadges` ([src/stremio/badges.js:80-180](../src/stremio/badges.js#L80-L180)) leggendo lo snapshot in RAM di `ita_annotations.jsonl` (`src/catalog/itaAnnotations.js`, TTL 60 s) e per la rotta `/meta/` passa `itaCacheBadge: await isMetaDubbed(response.meta, type)` ([src/api/stremio.js:234](../src/api/stremio.js#L234)) così la scheda recupera il poster composto `_ITA` dalla cache statica.

> [!NOTE]
> **Proxy dei flussi rimosso (01/10/2026)**: YACA non funge più da proxy stream e il vecchio `streamHandler.js` non esiste più nel repository. Resta solo la rotta di compatibilità `/:userHandle/stream/:type/:id.json` (e variante con `:configVersion`) in [src/api/stremio.js:252-254](../src/api/stremio.js#L252-L254) che risponde `200` `{ streams: [] }`.

---

## 5. Paginazione, cache e punti di degrado

### 5.1 Paginazione (`20` vs `100`) e Lookahead

- La pagina canonica di `stremio-core` è **100** (`CATALOG_PAGE_SIZE` in `stremio-core/src/constants.rs`, verificato 20/09/2026): una risposta con meno di 100 item indica al client che il catalogo è finito.
- YACA serve **20** item per pagina (`CATALOG_PAGE_SIZE = 20` in [src/config.js:14](../src/config.js#L14), `WATCHLIST_PAGE_SIZE = 20` in [src/library/reader.js:13](../src/library/reader.js#L13), `PAGE_SIZE = 20` in [AiDiscoveryProvider.js:25](../src/stremio/providers/AiDiscoveryProvider.js#L25) e [AiringStateProvider.js:22](../src/stremio/providers/AiringStateProvider.js#L22)). Su `duckDbSourceEntry` ([src/ricerca/registry.js:143-162](../src/ricerca/registry.js#L143-L162)), i preset usano limit `20` mentre i cataloghi DuckDB non-preset (con `where`) usano limit **`100`**.
- Nel serving con `skip`: [src/api/stremio.js:156-157](../src/api/stremio.js#L156-L157) azzera valori negativi di `skip` (che causerebbero `OFFSET` negativi in DuckDB). In [AiDiscoveryProvider.js:196-243](../src/stremio/providers/AiDiscoveryProvider.js#L196-L243), le query multiple usano una finestra di `Math.max(LOOKAHEAD_PAGES * PAGE_SIZE, skip + PAGE_SIZE)` (`LOOKAHEAD_PAGES = 3`) prima del consensus scoring, e `catalogHandler` ([catalogHandler.js:250-281](../src/stremio/catalogHandler.js#L250-L281)) esegue il prefetch a monte prima del taglio a `20` quando sono attivi `kidsMode`, selettore `anime` o cataloghi anime.

### 5.2 Caching L1/L2 (nessuno SWR) e `Cache-Control`

`CacheManager` ([src/cache/CacheManager.js:66-70](../src/cache/CacheManager.js#L66-L70)) adotta un **TTL unico** per voce (L1 RAM + L2 Redis): non esiste più alcuna finestra `stale-while-revalidate` né `stale-if-error` (né lato server né negli header HTTP). I TTL in `catalogHandler` ([catalogHandler.js:165,332-339](../src/stremio/catalogHandler.js#L332-L339)) sono: `14 giorni` default, `36 ore` daily window, `20 minuti` simulcast, `2 minuti` watchlist; le risposte di ricerca e gli hero senza `graphVersions` non entrano in cache.

Header HTTP emessi da [src/api/stremio.js](../src/api/stremio.js):
- Manifest dinamico: `Cache-Control: no-cache, no-store, must-revalidate` ([L110, L113](../src/api/stremio.js#L110)).
- Catalogo: `Cache-Control: max-age=60, public` ([L191](../src/api/stremio.js#L191)).
- Meta: `max-age=86400, public` (`movie`), `max-age=1800, public` (`series` con episodi), `max-age=60, public` (`series` priva di episodi o `{ meta: null }`) ([L238-243](../src/api/stremio.js#L238-L243)).

### 5.3 Tabella dei degradi dichiarati

Il protocollo Stremio interpreta `4xx`/`5xx` come *addon rotto* e mostra un banner di errore disattivando l'addon. Tutti i punti di ingresso degradano quindi su risposte `200` valide o fallback innocui:

| Condizione / Guasto | Dove | Comportamento e risposta |
|---|---|---|
| Handle sconosciuto su `/:userHandle/manifest.json` | [src/api/stremio.js:104-112](../src/api/stremio.js#L104-L112) | HTTP `200` JSON `buildRootManifest(hostUrl)` (`configurationRequired: true`) |
| `resolveUserConfig` lancia (DB giù) o torna `null` su `/catalog` | [src/api/stremio.js:138-146](../src/api/stremio.js#L138-L146) | HTTP `200` `{ metas: [] }` (mai `500`) |
| Eccezione runtime in `catalogHandler` o catalogo non conforme | [src/api/stremio.js:193-196](../src/api/stremio.js#L193-L196), [catalogHandler.js:122-137](../src/stremio/catalogHandler.js#L122-L137) | HTTP `200` `{ metas: [] }` |
| `resolveUserConfig` lancia / `null`, id non valido o incompatibile (`tipo_id_incompatibile`) su `/meta` | [src/api/stremio.js:203-212,245-248](../src/api/stremio.js#L203-L212), [meta.js:428-433,513-535](../src/stremio/meta.js#L428-L433) | HTTP `200` `{ meta: null }` + `motivo=` nei log |
| Richiesta `/stream` residua da manifest vecchi | [src/api/stremio.js:252-254](../src/api/stremio.js#L252-L254) | HTTP `200` `{ streams: [] }` |
| MongoDB irraggiungibile all'avvio o a runtime | [src/db/connection.js:26-62](../src/db/connection.js#L26-L62) | Nessun `process.exit(1)`; Express resta attivo e serve l'indice locale; retry esponenziale `5s → 60s`, `serverSelectionTimeoutMS: 4000`, `bufferTimeoutMS: 3000` |
| Grafo Python offline / cold start | [shelvesResolver.js:220-262](../src/stremio/shelvesResolver.js#L220-L262), [catalogHandler.js:140-148,347-357](../src/stremio/catalogHandler.js#L347-L357) | `resolveProfileShelves` ritorna `[]`; se `graphVersions` manca su una riga hero, `catalogHandler` salta la cache (`versioniGrafoIgnote`) per non avvelenarla 14 giorni |
| Risposta vuota o `null` salvata in cache (`metas: []`, `scaffali: []`, ecc.) | [CacheManager.js:19-54,159](../src/cache/CacheManager.js#L19-L54) | TTL ridotto a `EMPTY_PAYLOAD_TTL_MS = 60 * 1000` (60 s) invece del TTL pieno |
| Poster ERDB 404 / timeout su `/erdb-poster/:file` | [src/api/staticPosters.js:67,144-164,280-303](../src/api/staticPosters.js#L280-L303) | Timeout ERDB 5 s → evento accodato su Redis (`poster_events`), redirect 302 a `fallback` ammesso (`FALLBACK_HOSTS`) o 404 `max-age=300` |
| `/images/fallback` senza URL valida o 404 | [src/api/stremio.js:287-317](../src/api/stremio.js#L287-L317) | Redirect 302 a `fallback` oppure PNG trasparente 1×1 `200` (`max-age=300`), mai `4xx`/`5xx` |
| `ita_annotations.jsonl` assente o `anime_mappings` / `anime_airing_state` non pronti | [itaAnnotations.js:105-124](../src/catalog/itaAnnotations.js#L105-L124), [mapping.js:116-127](../src/anime/mapping.js#L116-L127), [airing.js:53,292-308](../src/anime/airing.js#L292-L308) | `itaAnnotations` → snapshot vuoto (`emptyAndRetry`, badge spenti); `animeMappingStore` / `animeAiringState` → `keepLastKnown`; `homeReleases` oltre `HOME_MAX_AGE_DAYS = 3` giorni → escluso dal simulcast |

---

## 6. Ottimizzazione payload: Cataloghi vs Dettagli Meta (BSON Constraint)

In passato lo spread di oggetti TMDB raw dentro le card di catalogo portava i documenti della cache `catalogRequestCache` verso il limite BSON di 16 MB e sprecava RAM. `sanitizeCatalogMeta` ([src/stremio/formatters/StremioFormatter.js:250-491](../src/stremio/formatters/StremioFormatter.js#L250-L491)) separa i due percorsi tramite il flag `options.isMetaDetail`:

- **Cataloghi** (`isMetaDetail` falso/assente): strict-mapping dei soli campi della card (`id`, `type`, `name`, `poster`, `posterShape`, `background`, `logo`, `description`, `releaseInfo`, `imdbRating`, `genre_ids`, `genres`, `cast`, `director`, `original_language`, `_isAnime`, `_rawName`, `_rawPoster` e pochi marker interni). `videos`, `links`, `trailers`, `behaviorHints` sono esclusi.
- **Dettagli Meta** (`isMetaDetail: true` passato da [src/api/stremio.js:229](../src/api/stremio.js#L229)): include `trailers`, `videos`, `behaviorHints`, `links`, `runtime`, `certification`, `website`, `writer`, `inTheaters`.

---

## 7. Variabili d'ambiente coinvolte

- `HOST_URL`: URL pubblico dell'addon (manifest URL, `configurationURL`, rewrite host legacy poster).
- `FRONTEND_URL`: destinazione del redirect 302 da `/:userHandle/configure`.
- `TMDB_API_KEY`: chiave globale di fallback per dettagli meta, episodi e traduzioni `tt…` (risolta via `chiaveEffettiva` in `src/configurazione`).
- `DISABLE_MANIFEST_RECONCILE`: impostato a `'1'` disattiva `reconcileManifests()` all'avvio ([index.js:231](../index.js#L231)).
- `CATALOG_PAGE_SIZE`: override opzionale della dimensione pagina dei cataloghi (default `20`, [src/config.js:14](../src/config.js#L14)).
- ~~`MODI_ABILITATI`~~: **rimossa il 23/12/2026** (ticket 02 della mappa `cura-e-api`). Accendeva le 5 modalità al posto dei profili-persone; oggi il tipo del profilo (`generale | anime | bambini`) è un dato del profilo (`AddonConfig.profiles[].tipo`).
- `ERDB_CACHE_DIR` / `ERDB_LOCAL_BASE`: cartella e base dell'istanza ERDB locale per `/erdb-poster/:file` ([src/api/staticPosters.js:9,195](../src/api/staticPosters.js#L9)).
- `ERDB_CONFIG`: segnalata come presenza globale su `/api/configurazione/preset` e `/api/profilo` (`hasGlobalErdb`, [configurazione.js:352](../src/api/configurazione.js#L352), [profilo.js:84](../src/api/profilo.js#L84)), non più usata per disegnare i poster nel formatter. La rotta `GET /api/presets` che la esponeva è stata rimossa il 04/12/2026.

---

## 8. La libreria utente (datastore Stremio)

La libreria di Stremio vive nel datastore dell'utente e YACA ne mantiene una copia locale in `UserLibraryItem`, usata come segnale di gusto e per la dashboard. Le regole di dominio evitano che le due scritture (Stremio ↔ MongoDB) si contraddicano:

### 8.1 L'identità: il DB è la legge sul tipo

Un titolo non può esistere contemporaneamente come film, serie e anime. Il tipo canonico è risolto da [libraryMediaTypeResolution.js](../src/library/ingestion/libraryMediaTypeResolution.js) (`resolveItemMediaType` / `resolveMediaTypeFromDb`), che **non indovina mai**: se un id numerico compare sia in `movies` sia in `tv`, ritorna `null` e traccia l'anomalia in `unresolvedTypeLog` (tetto 500 voci).

L'indice univoco su `UserLibraryItem` è `{ addonUuid, itemId }`: i duplicati logici nascono da `itemId` diversi per la stessa opera (`tt…`, `tmdb:…`, `kitsu:…`). `planDuplicateMarks` / `applyDuplicateMarks` ([src/library/identity.js:213-386](../src/library/identity.js#L213-L386)) e `LibrarySyncService.compareLibraryItemsForPrimary` ([LibrarySyncService.js:318-357](../src/library/ingestion/LibrarySyncService.js#L318-L357)) eleggono in modo idempotente un primario: non-rimosso → mappato → identificatore IMDb/canonico → più recente (`_ctime`/`_mtime`) → `itemId` lessicografico. I secondari ricevono `duplicateOf` senza aggiornare `_mtime` (per non far saltellare il primario al sync successivo) e vengono esclusi da `leggiWatchlist`. `POST /api/profilo/libreria` ([src/api/profilo.js:289-364](../src/api/profilo.js#L289-L364)) usa `LibrarySyncService.normalizeSyncItemId` e preserva `_ctime`.

### 8.2 Il riordino: `_ctime` non serve, `_mtime` è pericoloso

Verificato sul sorgente di **Stremio Core**: `_ctime` è persistito ma nessun client ordina per `_ctime`, mentre `_mtime` è `DateTime` obbligatorio usato dal merge (`if new.mtime > old.mtime`) e dall'ordinamento «Recenti». Retrodatare `_mtime` per imporre un ordine rompe il merge multi-device e si azzera al primo titolo riprodotto. L'ordine personalizzato della libreria vive in `UserLibraryOrder` (e nello specchio di transizione `raw_ui_state.libraryOrder` gestito da `salvaOrdineLibreria` via `PUT /api/profilo/libreria/ordine`, [src/api/profilo.js:417-452](../src/api/profilo.js#L417-L452)), senza toccare i timestamp Stremio degli item.

### 8.3 «Rimuovi titoli visti»

È un'azione nella dashboard (`GET|POST /api/profilo/libreria/visti` → `previewWatchedLibrary` / `removeWatchedLibrary` in [libraryWatchedService.js](../src/library/ingestion/libraryWatchedService.js)), non un filtro dei cataloghi. La fonte di «visto» è **solo lo stato Stremio** (`state.timesWatched > 0` oppure `state.flaggedWatched === 1`), così le serie in corso mantengono il *Continue Watching* finché non sono completate o marcate a mano; `WatchHistory` non viene toccata.

La rimozione scrive un **tombstone** (`removed: true` con `_mtime` fresco maggiore di `max(now, max(_mtime) + 1)`) sia in MongoDB sia su Stremio (`/api/datastorePut` a blocchi di 100), includendo i record `duplicateOf` legati allo stesso titolo. Anteprima ed esecuzione condividono la stessa funzione di filtro.

### 8.4 Le copertine al sync

Per gli item già convertiti o con badge, Stremio conserva l'URL costruito da YACA e il sync lo ricopia. [LibrarySyncService.js:528-536](../src/library/ingestion/LibrarySyncService.js#L528-L536) applica in ordine sulle `bulkOps`:

1. `preserveExistingPosters` (evita che un miss di risoluzione azzeri con `null` una copertina valida già salvata);
2. `normalizeSyncPosterHosts` (`normalizeLegacyPosterHost`, riporta all'host corrente eventuali URL di host ritirati come `gabriele-fuoco-yaca.hf.space` o `mate.taild24589.ts.net`);
3. `refreshSyncPosters` (`refreshLibraryPoster` in [src/posters/libraryPosterRefresh.js:205-211](../src/posters/libraryPosterRefresh.js#L205-L211), aggiorna la versione nel percorso, svolge fino a 3 livelli le sorgenti annidate `original`/`fallback` e ricalcola il nome file dei composti `/erdb-poster/<file>` tramite `posterFileName` rimuovendo eventuali parametri `?t=` legacy). È idempotente e gira su tutti gli item in arrivo, inclusi i `mapped: true`.
