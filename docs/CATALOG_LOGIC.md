# Gestione della Logica dei Cataloghi e Pipeline dei Dati

Questo documento analizza l'architettura dei cataloghi di **YACA**, descrivendo come le richieste provenienti da Stremio vengono validate, instradate alle sei fonti del registro, filtrate, annotate e memorizzate nella cache. È rivolto a chi interviene sul serving (`src/stremio/`), sulla definizione dei cataloghi (`src/catalog/`) o sulle chiavi di cache (`src/cache/`).

> **Superata il 23/12/2026** dal ticket 02 della mappa `cura-e-api`: il modello a cinque modalità (`MODI_ABILITATI`, `src/profile/modo.js`, `config.cataloghi[modo]`, `modoAttivo`, `conformeAlModo`) è stato **rimosso** — i profili sono persone, di tipo `generale | anime | bambini`, con i cataloghi attivi sul profilo (`profile.catalogs`, [`src/profile/cataloghiDefault.js`](../src/profile/cataloghiDefault.js)) e la conformità decisa da `conformeAlTipo` ([`src/profile/tipo.js`](../src/profile/tipo.js)); la chiave degli scaffali include l'id dell'istantanea viva quando esiste (ticket 16). Le parti di questo documento che citano le modalità vanno lette come storia: il modello in vigore è in [PROFILE_AND_IDENTITY.md](PROFILE_AND_IDENTITY.md).

---

## 1. Ciclo di Vita di una Richiesta di Catalogo

Quando il client Stremio richiede un catalogo (homepage, Discover o ricerca), la richiesta attraversa la pipeline orchestrata da [stremio.js](../src/api/stremio.js#L128-L197) e [catalogHandler.js](../src/stremio/catalogHandler.js#L69-L383):

```mermaid
graph TD
    A[Stremio Client] -->|GET /catalog| B[stremio.js]
    B -->|"Normalizza skip & sortBy (preserva SORT_ITA)"| C[catalogHandler.js]
    C -->|"Consuma SORT_ITA + resolveCatalogDefinition"| D{Conformità modo / selettori}
    D -->|Non conforme| E["{ metas: [] }"]
    D -->|Conforme| F["buildCatalogDesc → cache.leggi (L2 Redis)"]
    F -->|Fresh| G[Ritorna Dati Cache]
    F -->|Miss / Scaduto / Bypass| H[Fetch Pipeline]

    subgraph Fetch Pipeline
        H -->|Route Request| I[CatalogRouter.js]
        I -->|"findSourceForCatalog (6 fonti)"| J[Fonte competente]
        J -->|"Boundary Anime: normalizeAnimeMarker → _isAnime"| K["Filtro post-fetch + paginazione a monte (MAX_PAGES)"]
        K -->|Badge Episodi| L[MetadataHydrator.js]
        L -->|Formatta| N[StremioFormatter.js]
    end

    N -->|Salva L2 Cache| G
    G -->|"applyPostCacheBadges (ITA/Airing) + allineaIdFilm"| A
```

### Dettaglio dei Passaggi:

#### Tabella delle fasi della pipeline

| Fase | Modulo e righe | Cosa fa | Punto rispetto alla cache |
|---|---|---|---|
| 1. Ingresso HTTP | [src/api/stremio.js:128-197](../src/api/stremio.js#L128-L197) | Estrae `type`, `id`, `extra` (`parseExtra` + `req.query`), forza `skip >= 0`, preserva `SORT_ITA`, risolve `userConfig.context` | Prima della cache |
| 2. Normalizzazione e definizione | [catalogHandler.js:54-117](../src/stremio/catalogHandler.js#L54-L117) | Piegatura `lingua`/`SORT_ITA` su `onlyIta: true`, normalizzazione dell'extra (`lingua` via, `sortBy: 'popularity.desc'` canonico), chiamata `resolveCatalogDefinition` | Prima della cache |
| 3. Guardie conformità | [catalogHandler.js:135-155](../src/stremio/catalogHandler.js#L135-L155) | Verifica la conformità al tipo del profilo (`conformeAlTipo`, ticket 02 della mappa `cura-e-api`) e `isCatalogConformant`; su esito negativo esce con `{ metas: [] }` | Prima della cache (non scrive) |
| 4. Lettura cache / bypass | [catalogHandler.js:139-165,325-357](../src/stremio/catalogHandler.js#L139-L165) | Costruisce `catalogDesc` (con `graphVersions` sugli hero), calcola `ttlEffettivo` e legge `cache.leggi` (`catalogRequestCache`). Ricerche e hero con `versioniGrafoIgnote` bypassano la cache | **Scatta la cache L2 (`tmdb_catalog`)** |
| 5. Dispatch alla fonte | [CatalogRouter.js:20-63](../src/stremio/CatalogRouter.js#L20-L63), [src/ricerca/registry.js:359-406](../src/ricerca/registry.js#L359-L406) | `findSourceForCatalog` seleziona la prima fonte applicabile in `CATALOG_EVALUATION_ORDER` ed esegue `source.serveCatalog` | Dentro `fetchCatalog` (solo su miss/bypass) |
| 6. Filtri post-fetch e loop `skip` | [catalogHandler.js:176-287](../src/stremio/catalogHandler.js#L176-L287) | Applica `normalizeAnimeMarker`, filtro medium, `kidsMode` e selettori anime (con loop fino a `MAX_PAGES` se `hasPostFetchFilter`), deduplica e taglia `[0, 20]` | Dentro `fetchCatalog` (prima della scrittura) |
| 7. Idratazione e formato | [catalogHandler.js:289-310](../src/stremio/catalogHandler.js#L289-L310) | `hydrateEpisodeBadgesFromCache` (se `shouldBadge`), `formatStremioCatalog` → poi `CacheManager.set` scrive su Redis. L'ordine è già deciso dalla sorgente (SQL `ORDER BY` / provider), prima di `LIMIT/OFFSET` | Dentro `fetchCatalog` → **Scrittura cache L2** |
| 8. Post-cache e allineamento | [catalogHandler.js:373-382](../src/stremio/catalogHandler.js#L373-L382), [badges.js:80-180](../src/stremio/badges.js#L80-L180), [meta.js:541-554](../src/stremio/meta.js#L541-L554) | `applyPostCacheBadges` applica badge `ITA` e `airing_state` da snapshot in RAM; `allineaIdFilm` converte gli id film verso `_imdbId` (`tt…`) | **Dopo la lettura/scrittura cache** |

1. **Routing Iniziale ([stremio.js](../src/api/stremio.js#L128-L197))**: L'endpoint `/catalog/:type/:id(.json|/:extra.json)` estrae `type`, `id` ed `extra`, forza `skip >= 0` e traduce `extra.sortBy` tramite `getSortByValue(sortBy, type)` — **lasciando passare intatta** la voce `'Solo in italiano'` (`SORT_ITA`) affinché `catalogHandler` possa riconoscerla ([stremio.js:172](../src/api/stremio.js#L172)). Costruisce quindi `userConfig.context` tramite `contestoDi`.
2. **Normalizzazione `SORT_ITA` & Impostazioni ([catalogHandler.js](../src/stremio/catalogHandler.js#L54-L99))**: `linguaSoloIta(extra)` e `sortSoloIta(extra)` convergono su `activeProfileSettings.onlyIta = true` per la singola richiesta. `catalogHandler` consuma `'Solo in italiano'` e normalizza l'extra: via `lingua`, `sortBy: 'popularity.desc'` canonico (salvo un altro ordinamento esplicito), così SQL non riceve `ORDER BY "Solo in italiano"` e `sortBy=Solo in italiano` / `lingua=Solo italiano` producono la stessa chiave di cache.
3. **Risoluzione della Definizione ([catalogDefinition.js](../src/catalog/catalogDefinition.js#L39-L76))**: `resolveCatalogDefinition(id, userConfig, baseId)` cerca in ordine nei preset di codice (`getPresets()`), nei cataloghi del profilo attivo, in `customCatalogs` e negli scaffali dinamici del grafo (`shelvesList`).
4. **Guardie di Conformità ([catalogHandler.js](../src/stremio/catalogHandler.js#L122-L137))**:
   - Se il profilo ha un tipo che restringe l'uscita (per esempio `anime`), verifica la conformità al tipo (`conformeAlTipo`) sulle leve del profilo. *(La riga originale citava `conformeAlModo` con `MODI_ABILITATI=1`: superata il 23/12/2026, ticket 02 della mappa `cura-e-api`.)*
   - Verifica `isCatalogConformant(targetCatalog, activeProfileSettings?.typeSelectors)`.
   - Un catalogo non conforme restituisce immediatamente `{ metas: [] }` (nessun errore 4xx/5xx durante la finestra in cui Stremio conserva il manifest precedente).
5. **Chiave di Cache & Lettura ([catalogDefinition.js](../src/catalog/catalogDefinition.js#L86-L141), [cache/index.js](../src/cache/index.js#L189-L225))**:
   - Per le righe hero/scaffali, `catalogHandler` recupera prima `graphClient.getGraphHealthVersions()`. Se `artefatto` o `ricetta` mancano (`versioniGrafoIgnote`), la cache viene **bypassata** sia in lettura sia in scrittura ([catalogHandler.js:347-353](../src/stremio/catalogHandler.js#L347-L353)) per evitare di memorizzare righe senza impronta di ricetta.
   - Le ricerche (`extra?.search` o `yaca_search_history`) bypassano la cache di pagina.
   - Negli altri casi `cache.leggi(catalogDesc, fetchCatalog)` usa `catalogRequestCache` (L2 Redis; L1 RAM disabilitata via `ramMax: 0`, vedi §4). Nessuna finestra stale-while-revalidate: una voce scaduta è un miss.
6. **Risoluzione della Fonte ([CatalogRouter.js](../src/stremio/CatalogRouter.js#L20-L63), [src/ricerca/registry.js](../src/ricerca/registry.js#L359-L406))**: `CatalogRouter.routeCatalogRequest` interroga `findSourceForCatalog(requestContext)` scorrendo `CATALOG_EVALUATION_ORDER` fra le sei fonti contrattualizzate (`duckdb` per ricerca, `hybrid`, `trakt`, `watchlist`, `airing_state`, `duckdb` per preset/`where`, `ai_discovery`).
   - Sul percorso SQL (`duckDbSourceEntry.serveCatalog`, [src/ricerca/registry.js:135-162](../src/ricerca/registry.js#L135-L162)), `applySortWithTieBreakers` preserva i tie-breaker del preset, e se `onlyIta` è attivo viene appeso `F.onlyIta()` alla `where` **prima di `LIMIT`**.
7. **Filtri Post-Fetch, Boundary Anime e Paginazione a Monte ([catalogHandler.js](../src/stremio/catalogHandler.js#L176-L287))**:
   - Ogni item passa da `normalizeAnimeMarker` ([src/anime/identita.js:246-288](../src/anime/identita.js#L246-L288)), che espone `_isAnime` (default `false` via `ANIME_MARKER_DEFAULT`, mai `undefined`).
   - **Kids Mode** ([kidsModeFilters.js](../src/catalog/kidsModeFilters.js#L69-L117)): hard filter sia a monte sulle query DuckDB (`applyKidsMode` in [duckDbProvider.js:18](../src/indice/duckDbProvider.js#L18)) sia post-fetch (`isItemInappropriateForKids`). Esclude i generi horror (27), thriller (53) e crime (80), **23 keyword adulte**, le certificazioni `TV-MA`/`NC-17`/`R`/`X` e le fasce `14`–`19`, ed è **fail-closed** (scarta item privi sia di generi sia di keyword).
   - **Selettori di tipo & `isAnimeCatalog`**: con `anime: 'exclude'` escono gli item `isItemAnime(item)`, con `'only'` (o su preset `isAnime: true`) restano i soli anime.
   - **Paginazione a monte**: quando `hasPostFetchFilter` è attivo (Kids Mode, selettore anime su cataloghi soggetti o `isAnimeCatalog`), `catalogHandler` itera su `CatalogRouter.routeCatalogRequest` fino a riempire `CATALOG_PAGE_SIZE` (20) o esaurire la fonte, con tetto `MAX_PAGES = Math.ceil(TARGET_PAGE_SIZE / 20) + 3` ([catalogHandler.js:215-281](../src/stremio/catalogHandler.js#L215-L281)).
8. **Idratazione, Formattazione & Badge Post-Cache**:
   - Prima della scrittura in cache: `hydrateEpisodeBadgesFromCache` ([MetadataHydrator.js:7](../src/stremio/processors/MetadataHydrator.js#L7)) e `formatStremioCatalog` ([StremioFormatter.js:497](../src/stremio/formatters/StremioFormatter.js#L497)). Non c'è più alcun riordino post-slice: `preset_new_series_eps` ordina in SQL su `last_air_date` nella sorgente.
   - **Dopo** la lettura/scrittura di cache: `applyPostCacheBadges` ([badges.js:80-180](../src/stremio/badges.js#L80-L180)) applica i badge `ITA` e `airing_state` leggendo gli snapshot freschi in RAM (così la cache di pagina a 14 giorni non congela i badge), e `allineaIdFilm` ([meta.js:541-554](../src/stremio/meta.js#L541-L554)) allinea gli id dei film a IMDb quando disponibile.

### 1.1 Il selettore `Solo Anime` / `No Anime`

Un profilo può restringere i **cataloghi di suggerimento** sulla dimensione anime in base al proprio **tipo** (`generale | anime | bambini`: `anime` restringe l'uscita, `bambini` filtra e isola i semi), tramite `conformeAlTipo` ([`src/profile/tipo.js`](../src/profile/tipo.js)). **Campo assente = nessun vincolo**. *(La versione precedente di questa riga citava `profile.settings.typeSelectors` e le leve della «modalità attiva» con `MODI_ABILITATI=1`: superata il 23/12/2026, ticket 02 della mappa `cura-e-api`.)*

> [!NOTE]
> I selettori `Solo Film` / `Solo Serie` **non esistono più** (ticket 16 di `confini`). I **254 preset** curati (misurato il 04/12/2026) sono già tutti mono-tipo (`155` film, `99` serie). In [catalogKind.js:170-202](../src/catalog/catalogKind.js#L170-L202) `isCatalogConformant` valuta esclusivamente `typeSelectors.anime`. Lo stesso vale per il tipo del profilo: `conformeAlTipo` ([`src/profile/tipo.js`](../src/profile/tipo.js)) applica la conformità anime e, se le leve fissassero un medium, il medium.

L'identità di un catalogo (`kind = { mediaSet, anime: 'yes' | 'no' | 'mixed' | 'agnostic' }`) è calcolata da [catalogKind.js](../src/catalog/catalogKind.js#L67-L147):
- `yaca_search_standard` e `yaca_watchlist_*`: censiti in `FIXED_CATALOGS_REGISTRY` con `alwaysVisible: true` ([catalogKind.js:19-34](../src/catalog/catalogKind.js#L19-L34)). Nel manifest ([manifest.js:169-174, 211-220](../src/stremio/manifest.js#L169-L174)) la **watchlist** segue comunque il selettore `anime` (`yaca_watchlist_anime` su `only`, esclusa su `exclude`).
- **Righe hero e scaffali dinamici del grafo**: le 20 definizioni di sistema in `HERO_SYSTEM_CATALOGS` (10 famiglie × 2 medium, [registry.js:21-286](../src/catalog/registry.js#L21-L286)) e gli scaffali dinamici `yaca_<id>_<movie|series>` ([registry.js:311-334](../src/catalog/registry.js#L311-L334)) hanno tutti `anime: 'agnostic'`: il kind non li esclude mai dal manifest, e il filtraggio avviene a valle per singolo item.
- **Preset e custom**: `type` + `isAnime` (`'yes'` o `'no'`).

Tre confini operativi:
- **Suggerimenti vs strumenti**: preset, hero/scaffali e custom subiscono i filtri di contenuto; `yaca_search_standard` (la ricerca è unificata — `yaca_search_ai` è stato rimosso) e la watchlist non entrano nel filtro `onlyIta` né nei filtri anime di `catalogHandler`.
- **Dashboard**: i cataloghi non conformi già selezionati non vengono cancellati dal salvataggio del profilo.
- **Dedup namespace-aware**: `hideWatched` e i vecchi refill multi-pagina dei provider non esistono più; per la deduplicazione tra sorgenti si usa `getBaseId` in [contentId.js:21-37](../src/catalog/contentId.js#L21-L37) (`tmdb:tv:1396` ≠ `tmdb:1396`, `kitsu:1100` ≠ `tmdb:1100`), mentre `normalizeContentId` ([contentId.js:1-19](../src/catalog/contentId.js#L1-L19)) estrae il primo segmento numerico per `tmdb:`/`kitsu:`/`anilist:` evitando che `tmdb:123:1:5` collida con l'id `5`.

### 1.2 Gestione di `skip` e ordine rispetto ai filtri

- **Parsing e clamping**: [src/api/stremio.js:148-157](../src/api/stremio.js#L148-L157) parsa `extra` tramite `parseExtra` ([src/infra/helpers.js:11-30](../src/infra/helpers.js#L11-L30)), unisce `req.query`, converte `extra.skip` con `parseInt(..., 10)` e azzera ogni valore non finito o `<= 0` (`extra.skip = Number.isFinite(skipRichiesto) && skipRichiesto > 0 ? skipRichiesto : 0`). Non esiste un parametro o helper chiamato `skipExtra` in `src/`.
- **Cache per pagina**: `skip` entra in `generateRequestHash` ([requestHash.js:16](../src/cache/requestHash.js#L16)), quindi ogni offset di pagina ha la propria voce in `catalogRequestCache`.
- **Senza filtri post-fetch (`!hasPostFetchFilter`, [catalogHandler.js:221-249](../src/stremio/catalogHandler.js#L221-L249))**: `skip` viene passato direttamente al provider selezionato da `CatalogRouter`:
  - `duckdb`: `OFFSET` SQL dopo la clausola `where` (che include già `onlyIta` da [registry.js:146-156](../src/ricerca/registry.js#L146-L156) e `applyKidsMode` in `duckDbProvider.js`);
  - `hybrid`: `idrataEImpaginaCandidati({ skip, limit: ITEMS_PER_PAGE })` ([hybridServing.js:144-156](../src/stremio/hybridServing.js#L144-L156));
  - `airing_state`: `valid.slice(offset, offset + 20)` dopo l'idratazione e il riordino ([AiringStateProvider.js:82-85](../src/stremio/providers/AiringStateProvider.js#L82-L85));
  - `watchlist`: `leggiWatchlist({ skip, limit: 20 })` ([WatchlistProvider.js:260-265](../src/stremio/providers/WatchlistProvider.js#L260-L265));
  - `ai_discovery` multi-query: calcola `fetchLimit = Math.max(LOOKAHEAD_PAGES * PAGE_SIZE, skip + PAGE_SIZE)`, esegue `applyConsensusScoring` e taglia `finalItems.slice(skip, skip + 20)` ([AiDiscoveryProvider.js:196-243](../src/stremio/providers/AiDiscoveryProvider.js#L196-L243)).
- **Con filtri post-fetch (`hasPostFetchFilter` attivo: `kidsMode`, selettore anime su cataloghi soggetti o `isAnimeCatalog`, [catalogHandler.js:186,250-287](../src/stremio/catalogHandler.js#L186))**: `catalogHandler` parte da `currentSkip = skip`, esegue fino a `MAX_PAGES = Math.ceil(TARGET_PAGE_SIZE / 20) + 3` iterazioni (4 iterazioni con `CATALOG_PAGE_SIZE = 20`), applica `normalizeAnimeMarker` e `matchesFilters` su ciascun batch **prima** di contare verso `TARGET_PAGE_SIZE` e incrementa `currentSkip += batch.length` (fermandosi se `batch.length < 20`). Fanno eccezione le watchlist con `kidsMode`: [WatchlistProvider.js:277-309](../src/stremio/providers/WatchlistProvider.js#L277-L309) legge da MongoDB partendo da `currentMongoSkip = 0` fino a `MAX_WATCHLIST_PAGES = 5` (100 item) o `skip + 20` item idonei, poi taglia `[safeSkip, safeSkip + 20]`.

> [!WARNING]
> **Come una nuova impostazione di profilo arriva al backend — e perché non dà errori.** `settings.typeSelectors`, `settings.onlyIta` e qualunque `settings.*` futuro attraversano due mappe *allow-list* scritte a mano in [frontend/src/lib/utils.ts](../frontend/src/lib/utils.ts#L107-L236): `profilesToApiPayload()` in scrittura (righe 107–133) e `mapBackendProfile()` in lettura (righe 143–236). Un campo assente da una delle due **non solleva nulla**: il backend non lo vede.

---

## 2. La Universal Pipeline (query multiple e consenso)

Per i cataloghi multi-query (AI discovery legacy o liste combinate), la Universal Pipeline vive in [AiDiscoveryProvider.js](../src/stremio/providers/AiDiscoveryProvider.js#L129-L246) e aggrega i risultati con `applyConsensusScoring` in [resultMerger.js](../src/infra/resultMerger.js#L73-L102):

```mermaid
graph TD
    A[Universal Pipeline] --> B["Query in parallelo (DuckDB, fetchLimit = max(60, skip+20))"]
    B --> C["applyConsensusScoring (dedup via getBaseId)"]
    C --> D["Sort: consensusBonus DESC, popularity DESC"]
    D --> E["Slice [skip, skip + 20]"]
```

> [!NOTE]
> **L'interleaving e il merge fra cataloghi non esistono più** (ticket 32 di `confini`). Con loro se ne sono andati `interleaveMultipleResults`, `MergeModal` e la modifica diretta dei preset (resta la duplicazione).

### Strategia Consensus Scoring

In `applyConsensusScoring` ([resultMerger.js:73-102](../src/infra/resultMerger.js#L73-L102)):
- Ogni item viene deduplicato con `getBaseId(item.id)` tracciando in quante query compare (`consensusCount`).
- Il bonus è quadratico:
  $$\text{consensusBonus} = \text{consensusCount} > 1 \;?\; (\text{consensusCount}^2 - 1) : 0$$
- In [AiDiscoveryProvider.js:236-240](../src/stremio/providers/AiDiscoveryProvider.js#L236-L240), i candidati fusi vengono ordinati per **`consensusBonus` decrescente** e, a parità di bonus, per **`popularity` decrescente**, quindi tagliati alla finestra `[skip, skip + 20]`.

---

## 3. Fonti e Catalog Providers (`src/ricerca/registry.js`)

Il router non importa direttamente i provider: consulta il registro unico in [src/ricerca/registry.js](../src/ricerca/registry.js#L349-L406), che contrattualizza le sei fonti in `CATALOG_EVALUATION_ORDER`:

1. **`duckdb`** ([src/indice/duckDbProvider.js](../src/indice/duckDbProvider.js) + [src/indice/compiler.js](../src/indice/compiler.js)): motore SQL analitico locale sui Parquet TMDB (`movies.parquet`, `tv.parquet`) per i **253** preset DuckDB (251 `discovery` + 2 `list` curate a mano) e per la ricerca unificata (`yaca_search_standard`). (Non esiste più un file `src/stremio/providers/DuckDbProvider.js`.)
2. **`hybrid`** ([src/stremio/hybridServing.js](../src/stremio/hybridServing.js)): orchestra i cataloghi hero / scaffali dinamici del grafo (servito **V46**, ricetta base **V45**) tramite `src/pool/composer.js` e idratazione locale. (Non esiste un file `HybridProvider.js`.)
3. **`trakt`** ([src/stremio/providers/TraktProvider.js](../src/stremio/providers/TraktProvider.js)): liste community/utente `trakt_*`.
4. **`watchlist`** ([src/stremio/providers/WatchlistProvider.js](../src/stremio/providers/WatchlistProvider.js)): libreria personale dell'account (`yaca_watchlist_movies|series|anime`) letta da MongoDB e arricchita da DuckDB quando serve (es. `kidsMode`).
5. **`airing_state`** ([src/stremio/providers/AiringStateProvider.js](../src/stremio/providers/AiringStateProvider.js)): alimenta `preset_anime_simulcast` leggendo lo stato `homeReleases` prodotto dal modulo esterno `services/anime-source` in `anime_airing_state` ([src/anime/airing.js](../src/anime/airing.js#L37-L53): finestra di **14 giorni**, freshness `HOME_MAX_AGE_DAYS = 3`, cache L1 in RAM con TTL **60 s**). Idrata i metadati da DuckDB in batch (`id IN (...)`), riordina per data di uscita dell'episodio (non preservata da DuckDB), assegna `kitsu:{id}` quando risolvibile e pagina a blocchi da 20. TTL in cache di catalogo: **20 minuti** (`TTL_SIMULCAST` in [catalogHandler.js:334](../src/stremio/catalogHandler.js#L334)).
6. **`ai_discovery`** ([src/stremio/providers/AiDiscoveryProvider.js](../src/stremio/providers/AiDiscoveryProvider.js)): gestisce i cataloghi custom scritti in sintassi (`testo` / `intenti` via `serveCatalogoScritto` in [src/ricerca/registry.js:65-98](../src/ricerca/registry.js#L65-L98)), le liste `manual_list` (inclusi i vecchi `custom_matchmaker_*`) con fast-path batch `id IN (...)` su DuckDB e la Universal Pipeline descritta in §2.

> [!NOTE]
> `TmdbProvider.js` (rimosso il 20/07/2026, `01440ea`) e `KitsuProvider.js` (rimosso il 09/07/2026, `a028ff6`) non esistono più.

### Ricerca unificata su due livelli (`yaca_search_standard`)

La ricerca testuale è servita da [src/ricerca/ricercaUnificata.js](../src/ricerca/ricercaUnificata.js#L137-L201):
- Se la query produce un piano a sintassi esplicita (cast, anno, tema, simili), viene eseguita direttamente da `eseguiPiani`.
- Se il piano è solo testuale (`soloTesto`), fonde i **titoli locali** DuckDB (Tier 1: ~117k titoli con titolo italiano e poster pronti) con l'indice FTS5 del **Tier 2** (1.485.129 titoli dell'export TMDB in [tier2Search.js:4-6](../src/ricerca/tier2Search.js#L4-L6)) e i nomi italiani appresi (`learnedNames.js`). In caso di ID in comune vince il locale; se l'indice Tier 2 manca la ricerca degrada silenziosamente al Tier 1.
- I titoli Tier 2 nascono grezzi (`_tier2: true`) e vengono arricchiti solo per la pagina restituita da [tier2Enrich.js](../src/ricerca/tier2Enrich.js#L34-L38) riusando `getTmdbMetaDetails` ([src/clients/tmdb.js:525](../src/clients/tmdb.js#L525)), con concorrenza massima **5** (`ENRICH_CONCURRENCY`) e budget **3,5 s** (`ENRICH_BUDGET_MS`), senza mai sollevare eccezioni né fare chiamate di rete se nella pagina non ci sono risultati Tier 2.

---

## 4. Architettura del Caching L1/L2 e Chiave di Richiesta

Il caching è centralizzato in [src/cache/index.js](../src/cache/index.js), [CacheManager.js](../src/cache/CacheManager.js) e [cacheInstances.js](../src/cache/cacheInstances.js):

| Istanza (`namespace`) | Uso | L1 (RAM `LRUCache`) | L2 (Redis) |
|---|---|---|---|
| `catalogRequestCache` (`tmdb_catalog`) | Pagine catalogo (`catalog_page`) | **Disabilitata** (`ramMax: 0`) | **14 giorni** default; **36 h** daily window; **20 min** simulcast; **2 min** watchlist |
| `shelvesCache` (`shelves`) | Risposte `POST /scaffali` | `ramMax: 200`, **2 ore** | **24 ore** |
| `hybridRecommendationsCache` (`recommendation_cache`) | Liste/gruppi hero | `ramMax: 30`, **7 giorni** | **7 giorni** |
| `finalMetaCache` (`final_meta_cache`) | Schede dettaglio (`meta`) | `ramMax: 300`, **1 ora** | **14 giorni** (film) / **6 ore** (serie) |
| `defaultCache` (`default_cache`) | Fallback per `nome` non mappati (`src/cache/index.js:8,34-36`) | `ramMax: 100`, **5 min** | **24 ore** (default `deriva`, [index.js:246](../src/cache/index.js#L246)) |

> [!NOTE]
> Altre istanze `CacheManager` vivono fuori da `src/cache/`: `tmdb_id_name` (1 h), `tmdb_imdb_id` (7 gg), `tmdb_episodes` (`SERIES_META_CACHE_TTL_MS`), `tmdb_details_raw` (`MOVIE_DETAILS_TTL_MS` / 24 h L1) in [src/clients/tmdb.js:83-85,774](../src/clients/tmdb.js#L83-L85), ed `erdb_head` (24 h positivo / 6 h negativo) in [src/api/stremio.js:302-303,329](../src/api/stremio.js#L329).

### 4.0 Tabella completa di derivazione chiavi in `src/cache/index.js` (`deriva`)

| `nome` (alias) | Istanza (`namespace`) | Campi nella chiave | TTL default | Sorgente |
|---|---|---|---|---|
| `heroes`, `hero` | `recommendation_cache` | `utente`, `profilo` (`'global'`), `vNorm` (default `v14`), `artefatto`, `ricetta`, `media`, `kids`, `selettori.anime`, `slider.{tonalita,notorieta}` (se `!== 0`), hash MD5 (8 hex) di `shelves` (`catalog_id:nome`) | **7 giorni** | [index.js:91-138](../src/cache/index.js#L91-L138) |
| `recommendations`, `recommendation` | `recommendation_cache` | `utente`, `profilo`, `catalogo`, `vNorm` (default `v14`), `artefatto`, `ricetta`, `media`, `kids`, `selettori.anime`, `slider.{tonalita,notorieta}`, hash MD5 (8 hex) di `shelves` | **7 giorni** | [index.js:140-187](../src/cache/index.js#L140-L187) |
| `catalog_page`, `catalog`, `tmdb_catalog` | `tmdb_catalog` | SHA-256 di `{ v: "1.0.4", endpoint: id, type, skip, extra, directFilters, kidsMode, typeSelectors, catalogDef, user/profile (solo se !condiviso), landscape, slider, onlyIta, badgeV, artefatto, ricetta }` | **14 giorni** | [index.js:189-225](../src/cache/index.js#L189-L225), [requestHash.js:14-38](../src/cache/requestHash.js#L14-L38) |
| `meta`, `final_meta` | `final_meta_cache` | `meta_<rawId>_<mediaType>` | **14 gg** (`movie`) / **6 h** (`series`) | [index.js:40-47,227-233](../src/cache/index.js#L227-L233) |
| `meta_v2` | `final_meta_cache` | `meta_v2_<id>_<mediaType>` (con `tmdb:` rimosso da `rawId`) | **14 gg** (`movie`) / **6 h** (`series`); 60 s se serie senza episodi ([meta.js:508](../src/stremio/meta.js#L508)) | [index.js:235-243](../src/cache/index.js#L235-L243) |
| qualunque altro `nome` | `default_cache` | `${nome}[:v${vRaw}][:md5_12(invalida)][:md5_12(varia)]` | **24 ore** | [index.js:245-253](../src/cache/index.js#L245-L253) |

> [!IMPORTANT]
> **L1 disabilitata su `catalogRequestCache` e L2 solo Redis.** In [cacheInstances.js:15-19](../src/cache/cacheInstances.js#L15-L19), `catalogRequestCache` imposta `ramMax: 0` (in [LRUCache.js:13, 29](../src/infra/LRUCache.js#L13) `max <= 0` rende `get` e `set` dei no-op, mantenendo però attiva `activePromises` in RAM contro il thundering herd). La L2 usa esclusivamente Redis (la vecchia cache Mongo `CacheEntry` è dismessa).

### 4.1 Composizione della Chiave di Richiesta (`catalog_page`)

I chiamanti non costruiscono chiavi stringa: passano una descrizione a `cache.leggi` / `cache.deriva` ([src/cache/index.js:66-225](../src/cache/index.js#L66-L225)). Per una richiesta di catalogo, `buildCatalogDesc` ([catalogDefinition.js:86-141](../src/catalog/catalogDefinition.js#L86-L141)) alimenta `generateRequestHash(id, params, skip, type)` ([requestHash.js:14-38](../src/cache/requestHash.js#L14-L38)), che fissa `v: "1.0.4"`, `endpoint: id`, `type`, `skip: skip || 0`, ordina le chiavi e calcola uno **SHA-256**.

Componenti di `params` ([src/cache/index.js:207-221](../src/cache/index.js#L207-L221)):
- **Identità richiesta**: `type`, `extra` (inclusi `sortBy` normalizzato e `lingua`), `directFilters`.
- **Contesto profilo**: `kidsMode`, `typeSelectors`, `landscape`, `slider` (se presenti) e `onlyIta: true` (solo quando attivo, così le chiavi esistenti con `onlyIta` spento restano invariate).
- **Scoping utente**: `user` e `profile` entrano **solo se `condiviso === false`**; per i preset canonici censiti da `getPresetIds()` (`condiviso: true`), `utente` e `profilo` sono `null`/omessi e la voce è condivisa tra tutti gli utenti.
- **Invalidazione canonica (`dipendenze.invalida`)**:
  - `badgeV` (`BADGE_CATALOG_VERSION = 24`, [catalogDefinition.js:9](../src/catalog/catalogDefinition.js#L9));
  - `catalogDef`: output di `canonicalCatalogDefinition(catalogMeta)` ([catalogDefinition.js:16-33](../src/catalog/catalogDefinition.js#L16-L33)), che serializza ricorsivamente a chiavi ordinate **l'intero oggetto catalogo** (esclusi solo `_id` e `__v`) — quindi qualsiasi modifica a `name`, `type`, `isAnime`, `where`, `orderBy`, `queries` (comprese le date risolte), `_provider`, `showEpisodeBadge` o `weights` genera una nuova impronta e invalida la cache;
  - `artefatto` e `ricetta` (`graphVersions`, solo per righe hero/scaffali).

Per la chiave delle chiamate `POST /scaffali` al grafo, `buildShelfCacheKey` ([shelfKey.js:88-104](../src/cache/shelfKey.js#L88-L104)) include `CHIAVE_VERSIONE`, `artefatto|ricetta`, `med`, `cap`, `n`, l'id dell'istantanea viva (`ist`, solo quando esiste — ticket 16), `opt` (`tono`, `complessita`, `canone`, `kids`) e `semi` normalizzati/ordinati (`k`, `p`, `e`, `m`); il flag derivato `anime` dello scaffale è escluso per evitare ridondanze. La cache in RAM per profilo usa `chiaveCacheScaffali` ([shelfKey.js:123-127](../src/cache/shelfKey.js#L123-L127)).

### 4.2 Meccanismi di Protezione

1. **Nessuno SWR**: ogni voce ha un solo TTL (`CACHE_TTL_MS` 14 giorni di default, ridotto da `Math.min` in [catalogHandler.js:332-338](../src/stremio/catalogHandler.js#L332-L338) a **36 h** per `isDailyWindow`, **20 min** per `airing_state` e **2 min** per `watchlist`).
2. **TTL corto per payload vuoti o `null` (`EMPTY_PAYLOAD_TTL_MS = 60 * 1000`)**: in [CacheManager.js:19, 31-54](../src/cache/CacheManager.js#L19), `ttlPerPayload` intercetta risultati vuoti (`metas: []`, `scaffali: []`, `null`) sia in `getOrFetch` sia in `set`, limitando il TTL a **60 secondi** per evitare di congelare guasti transitori per 14 giorni (salvo `opzioni.conservaNegativo` usato dalle cache anti-budget TMDB).
3. **Thundering Herd**: `this.activePromises` in RAM ([CacheManager.js:80, 145-172](../src/cache/CacheManager.js#L80)) aggrega le richieste concorrenti sulla stessa chiave.
4. **TTL Jitter ($\pm 5\%$)**: applicato in scrittura su Redis (`EXPIRE`/`PX`, [CacheManager.js:200-209](../src/cache/CacheManager.js#L200-L209)).
5. **Negative Caching**: i `null` persistiti usano il marcatore `'__NULL__'` ([CacheManager.js:4, 191](../src/cache/CacheManager.js#L4)).

---

## 5. Il Sistema dei Badge ITA e il Filtro «Solo in italiano»

Il segnale italiano ha un'unica sorgente di verità, il file `ita_annotations.jsonl` prodotto dal timer systemd `yaca-doppiaggi.timer` tramite `services/doppiaggi-source` (*Il Mondo dei Doppiatori* + anime doppiati da `anime_airing_state`), ed entra nel sistema in due punti complementari:

1. **Badge post-cache (`src/catalog/itaAnnotations.js` + `src/stremio/badges.js`)**:
   - [itaAnnotations.js](../src/catalog/itaAnnotations.js#L6-L17) legge uno **snapshot in RAM** con TTL **60 s** (`CACHE_TTL_MS`, via `snapshotDaArtefatto`) e chiave `(tipo, tmdb id)` (`movie` | `tv`, perché `5.933` id TMDB misurati il 04/10/2026 e `5.972` sul dump del 29/11/2026 esistono in entrambe le tabelle).
   - Semantica a tre stati: `true` (disponibile in italiano: doppiato o `original_language = 'it'`), `null` (indecisione da omonimia irrisolta), assente = `false`. Il badge `ITA` scatta solo per `true` (`isDubbed`); se il file manca, lo snapshot è vuoto e i badge si spengono senza eccezioni.
   - **Fallback `movie → tv` per film anime** ([itaAnnotations.js:167-178](../src/catalog/itaAnnotations.js#L167-L178), [badges.js:139-147](../src/stremio/badges.js#L139-L147)): scatta **solo** con `allowTypeFallback: true` quando `animeAiringState.isDubbedFilmDocForCard` prova che il titolo è un film anime doppiato, riparando i film anime annotati come `tv` dal writer senza toccare i film non-anime.
   - Nel catalogo novità (`preset_anime_simulcast`), le card sub (`EP n`) e il clone `_ita_offset` (`ITA n`) restano guidati da `anime_airing_state` → `homeReleases`; fuori da lì ogni anime porta un badge `ITA` secco (`_itaOnlyBadge: true`).
2. **Filtro `onlyIta` / «Solo in italiano» (SQL pre-`LIMIT`)**:
   - In [scripts/convert_to_parquet.js:73](../scripts/convert_to_parquet.js#L73) il merge nel parquet usa **`CASE` e mai `COALESCE`** per preservare `null`; in DuckDB `syncItaAnnotationsLive` ([src/indice/duckDbStore.js](../src/indice/duckDbStore.js)) riallinea la colonna `ita` leggendo `ita_annotations.jsonl` a caldo (con `CHECKPOINT` dopo gli `UPDATE`).
   - `F.onlyIta(strict = false)` in [filters.js:98-100](../src/indice/filters.js#L98-L100) genera `("ita" IS NOT FALSE OR "original_language" = 'it')` (o `"ita" IS TRUE OR ...` con `strict = true`), includendo sempre i titoli di lingua originale italiana anche se l'artefatto è vecchio o assente.
   - Il filtro si attiva sia **per profilo** (`profile.settings.onlyIta`, [profileProcessor.js:58](../src/api/configure/profileProcessor.js#L58)), sia **per riga** dal manifest tramite le due porte equivalenti in `presetExtra`: il menu `lingua` (`'Solo italiano'`) e la voce `SORT_ITA` (`'Solo in italiano'`) dentro `sortBy`. Entrambe vengono piegate su `onlyIta: true` + `sortBy: 'popularity.desc'` canonico in `catalogHandler` e applicate nella `where` SQL prima di `LIMIT` ([src/ricerca/registry.js:146-156](../src/ricerca/registry.js#L146-L156)). Hero, watchlist e ricerca restano esclusi dal filtro.

---

## 6. Variabili d'Ambiente Rilevanti

* `MONGODB_URI`: Stringa di connessione a MongoDB Atlas per profili, configurazioni account, libreria e `anime_airing_state`.
* `REDIS_URL`: URL di connessione a Redis per il caching L2 distribuito (default: `redis://127.0.0.1:6379`, [redisClient.js:19](../src/cache/redisClient.js#L19)).
* `TMDB_API_KEY`: Chiave TMDB usata per l'arricchimento dei dettagli (`getTmdbMetaDetails`) e fallback di risoluzione titolo.
* `TMDB_DUMP_DIR` / `ITA_ANNOTATIONS_DIR` / `ITA_ANNOTATIONS_PATH`: Percorsi dei parquet locali e del file `ita_annotations.jsonl` (default `/data/tmdb` o `.cache/tmdb`, [itaAnnotations.js:40-49](../src/catalog/itaAnnotations.js#L40-L49)).
* ~~`MODI_ABILITATI`~~: **rimossa il 23/12/2026** (ticket 02 della mappa `cura-e-api`). Accendeva il modello delle cinque modalità (`generale`, `film`, `serie`, `anime`, `bambini`); oggi il tipo del profilo (`generale | anime | bambini`) è un dato del profilo (`AddonConfig.profiles[].tipo`).
* `CATALOG_PAGE_SIZE`: Dimensione pagina dei cataloghi (default `20`, [src/config.js:14](../src/config.js#L14)).
