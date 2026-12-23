# Algoritmi di Composizione, Scoring e Merging

Questo documento descrive per chi lavora sul backend Node.js di YACA come nascono e vengono servite le liste personalizzate e i cataloghi: la pipeline del modulo Pool (`src/pool/`), ciò che è vivo e ciò che è stato ritirato dal vecchio stack, le formule superstiti dello scorer VSM (`ProfileScorer`), la lettura e il decadimento delle impressioni, la fusione multi-lista e i vincoli di paginazione e identità anime. Per la meccanica interna del servizio Python (`services/graph/`: grafo V46 su base V45, PageRank personalizzato, clustering personale e costruzione degli scaffali) si rimanda a [RECOMMENDATION_GRAPH.md](RECOMMENDATION_GRAPH.md) e [ENGINE.md](ENGINE.md).

> **Superata il 23/12/2026** dal ticket 02 della mappa `cura-e-api`: il modello a cinque modalità (`MODI_ABILITATI`, `src/profile/modo.js`, `src/profile/attivazioneModi.js`, `config.activeModo`, `conformeAlModo`, `filtraScaffaliPerModo`) è stato **rimosso** — i profili sono persone, di tipo `generale | anime | bambini`, e le leve sono uscite di `derivaLeve(tipo)` ([`src/profile/tipo.js`](../src/profile/tipo.js)). In questo documento i punti che citano `MODI_ABILITATI`, `modo.js` o le modalità (§2.2, §7.2, §7.3 e l'elenco dei moduli qui sotto) vanno letti come storia: il modello in vigore è in [PROFILE_AND_IDENTITY.md](PROFILE_AND_IDENTITY.md).

I moduli Node.js coinvolti sono:
*   [src/pool/index.js](../src/pool/index.js): Porta unica `getHeroPool`, costruzione e cache di gruppo delle righe del feed, chiamata al servizio grafo (`POST /scaffali`) e innesco del decadimento.
*   [src/pool/composer.js](../src/pool/composer.js): Composizione dei candidati (`composeCandidateIds`), esecuzione dei preset diretti (`buildDirectPresetCatalog`) e fallback popolare (`fetchPopularFallbackIds`).
*   [src/pool/semiNuovi.js](../src/pool/semiNuovi.js): Espansione locale dei semi fuori canone tramite il sidecar del collocatore (`espandiSemi`).
*   [src/pool/impressioni.js](../src/pool/impressioni.js): Politica di presentazione post-cache: decadimento `0.85^giorni`, reset dopo 4 giorni di assenza e `alpha` giornaliero (`applicaDecadimento`).
*   [src/profile/impressions.js](../src/profile/impressions.js): Scrittura asincrona su MongoDB delle impressioni di pagina 1 (`recordRecommendationImpressions`) e lettura aggregata su finestra mobile di 14 giorni (`leggiImpressioniRecenti`).
*   [src/profile/ProfileScorer.js](../src/profile/ProfileScorer.js): Scorer VSM a due tier (`calculateLightScore`, `calculateItemMatch`), rating bayesiano IMDb e cap di diversità (`applyDiversityCaps`).
*   [src/profile/ProfileBuilder.js](../src/profile/ProfileBuilder.js): Sincronizzazione della cronologia (`WatchHistory`) e stato di sync dei profili.
*   [src/profile/vectorElements.js](../src/profile/vectorElements.js): Estrazione dei top-N generi e keyword da `TasteProfile.compiledVectors.V_final` per i consumatori AI/discovery.
*   `src/profile/modo.js` (rimosso il 23/12/2026, ticket 02 della mappa `cura-e-api`): definiva le 5 modalità (`generale`, `film`, `serie`, `anime`, `bambini`) e `derivaLeve` sotto `MODI_ABILITATI`. Oggi il tipo del profilo e le sue leve stanno in [src/profile/tipo.js](../src/profile/tipo.js).
*   [src/stremio/hybridServing.js](../src/stremio/hybridServing.js), [src/stremio/shelvesResolver.js](../src/stremio/shelvesResolver.js) e [src/stremio/idratazione.js](../src/stremio/idratazione.js): Serving delle righe personalizzate, risoluzione degli scaffali dinamici per il manifest, idratazione e filtraggio pre-taglio.
*   [src/infra/resultMerger.js](../src/infra/resultMerger.js): Consensus scoring per liste multiple (`applyConsensusScoring`) e normalizzazione dello schema catalogo (`normalizeToUniversalSchema`).
*   [src/anime/politica.js](../src/anime/politica.js) e [src/anime/identita.js](../src/anime/identita.js): Regola canonica di identità anime (`_isAnime`), risoluzione della policy e moltiplicatori di score.
*   [src/indice/compiler.js](../src/indice/compiler.js), [src/indice/filters.js](../src/indice/filters.js) e [src/indice/candidati.js](../src/indice/candidati.js): Compilazione deterministica delle query DuckDB (FTS, ordinamenti) e fornitore locale dei candidati spiegati per gusto.

---

## 1. Che Cosa è Vivo e Che Cosa è Morto

La generazione delle raccomandazioni nel feed non usa più né l'estrazione DNA su vettori di profilo né le strategie ibride storiche. Ogni meccanismo del vecchio stack ha oggi uno stato netto:

> **Superata il 09/11/2026** (commit `41c3e36e`, *Delete the DNA*): **`dnaEngine.js` e `globalDfCache` sono morti.** L'estrazione e la compilazione automatica dei vettori (`extractStaticDNAFromQueries`, `computeActiveDNA`, `computeFinalDNA`, `src/profile/dfCache.js` e la callback DF da `duckDbStore`) sono state rimosse perché il feed si alimenta dai semi reali della cronologia diffusi sul grafo (`services/graph/`). Restano nello schema Mongoose di [TasteProfile.js](../src/models/TasteProfile.js#L17-L23) i campi `V_static`, `V_active`, `V_final` e `V_clusters` (non più compilati da [ProfileBuilder.js](../src/profile/ProfileBuilder.js)), oltre allo scorer VSM in [ProfileScorer.js](../src/profile/ProfileScorer.js) (su profili freddi o privi di `V_final` il match ricade sulla qualità bayesiana) e a `sanitizeDnaVector` in [keywordIds.js](../src/indice/keywordIds.js#L129-L155).

> **Superata il 18/10/2026** dal ticket 46 di `.scratch/confini/` (commit `37a5b55b`): **Seed stacking (`yaca_seed_network_*` / `seed_network`) e True Blend (`yaca_true_blend_*` / `true_blend`) sono morti.** Entrambe le strategie e l'intero `catalogStrategies.js` (1.598 righe) sono stati eliminati. L'espansione dei semi avviene sul grafo V46 su base V45 ([RECOMMENDATION_GRAPH.md](RECOMMENDATION_GRAPH.md)), affiancata lato Node dalla sola espansione dei semi *fuori canone* in [src/pool/semiNuovi.js](../src/pool/semiNuovi.js) (ticket 22 di `.scratch/profili-e-identita/`, 11/11/2026). Di True Blend sopravvive soltanto il consensus scoring in [src/infra/resultMerger.js](../src/infra/resultMerger.js), oggi usato dalla ricerca unificata e da `AiDiscoveryProvider`.

> **Superata il 18/10/2026** dal ticket 46 di `.scratch/confini/`: **Hidden Gems (`yaca_hidden_gems_*` / `hiddenGems`) è morto come catalogo hero, ma resta vivo come fornitore locale dell'indice.** Come riga del feed Stremio è stato ritirato insieme a `catalogStrategies.js`; la logica di nicchia sul feed è passata al servizio a grafo. Rimane invece attivo il fornitore spiegato [src/indice/candidati.js](../src/indice/candidati.js#L177-L374) (`strategia = 'hidden_gems'`, introdotto dal ticket 41 fetta 1 di `.scratch/confini/`) insieme ai rami `hidden_gems`/`niche` e `isHiddenGemAlignedWithProfile` in [ProfileScorer.js](../src/profile/ProfileScorer.js#L399-L405) (`:561-599`).

> **Superata il 10/11/2026** (commit `f04f6248`) e dal cutover V45 (`v45-raccomandazioni-yaca` ticket 08–10) + **27/11/2026** (`a4daf7a3`): **l'array `HERO_STRATEGIES` e l'endpoint `POST /raccomanda` (v1) non esistono più.** `righeDelGrafo` ([src/pool/index.js:378](../src/pool/index.js#L378)) è una funzione diretta chiamata una sola volta, che interroga `POST /scaffali` per generare **scaffali dinamici** per profilo (`yaca_<tmdbId>_<medium>`); il vecchio mapping sulle 10 famiglie hero statiche resta dormiente in `buildSharedHeroCatalogs` solo per compatibilità con i test storici ([src/pool/index.js:41-42](../src/pool/index.js#L41-L42)).

---

## 2. Pipeline di Composizione del Pool (da `getHeroPool` alla Riga Servita)

Il percorso che trasforma una richiesta Stremio in una pagina servita segue una catena fissa e separata per responsabilità:

```mermaid
graph TD
    A["catalogHandler.js -> CatalogRouter.js"] --> B["ricerca/registry.js (hybridSourceEntry)"]
    B --> C["hybridServing.js: serveHybridCatalog"]
    C --> D["pool/composer.js: composeCandidateIds"]
    D -->|isHeroCatalogId| E["pool/index.js: getHeroPool"]
    E -->|cache miss heroes v17| F["buildSharedHeroCatalogs"]
    F --> G["assignHeroPools (pairwise esclusiva, HERO_PRIORITY)"]
    F --> H["righeDelGrafo (additiva)"]
    H --> H1["library/seeds.js: semiDi -> convertiSemiPerGrafo"]
    H1 --> H2["pool/semiNuovi.js: espandiSemi (sidecar collocati.json)"]
    H2 --> H3["shelvesCache -> graphClient.scaffali (POST /scaffali)"]
    H3 --> I["assigned[shelf.catalog_id] + RAM shelf cache"]
    E -->|post-cache| J["pool/impressioni.js: applicaDecadimento"]
    J --> K["idratazione.js: idrataEImpaginaCandidati + cardSurvivesFilters"]
    K -->|< 20 card| L["composer.js: fetchPopularFallbackIds"]
    K --> M["skip === 0 -> profile/impressions.js: registraImpressioni"]
```

### 2.1 Ordine dei passi da `getHeroPool` alla risposta HTTP

1. **Ingresso e instradamento**: [catalogHandler.js:69](../src/stremio/catalogHandler.js#L69) verifica conformità di modalità (`conformeAlModo`, [catalogHandler.js:122-130](../src/stremio/catalogHandler.js#L122-L130)) e selettori (`isCatalogConformant`, `:135-137`), recupera le versioni del grafo (`getGraphHealthVersions`, `:141-148`) per invalidare la cache di pagina `catalog_page`, e delega a [CatalogRouter.js:20](../src/stremio/CatalogRouter.js#L20). Qui [ricerca/registry.js:186-219](../src/ricerca/registry.js#L186-L219) instrada i cataloghi hero e gli scaffali dinamici (`isHeroCatalogId`) a `getEngineHybridCatalog` / `serveHybridCatalog` ([hybridServing.js:188,23](../src/stremio/hybridServing.js#L188)).
2. **Compositore (`composeCandidateIds`)**: [src/pool/composer.js:231-275](../src/pool/composer.js#L231-L275) distingue due soli percorsi:
   * Se `isHeroCatalogId(catalogId)` è vero ([src/catalog/registry.js:330-334](../src/catalog/registry.js#L330-L334): corrisponde sia a `/^yaca_\d+_(movie|series|movies)$/` degli scaffali dinamici del grafo sia ai prefissi statici `HERO_PREFIXES`), chiama `getHeroPool` ([src/pool/index.js:755](../src/pool/index.js#L755)).
   * Se è un preset diretto (`matchedPreset`), esegue `buildDirectPresetCatalog` ([composer.js:184-226](../src/pool/composer.js#L184-L226)), paginando fino a 3 lotti da 40 su DuckDB (`slice(0, 100)`).
3. **Porta unica del Pool (`getHeroPool`)**: [src/pool/index.js:755-840](../src/pool/index.js#L755-L840) risolve le leve dell'eventuale modalità attiva (`modoDelPool`, `:167-172`), i cursori (`slidersDelPool`, `:178-183`) e le versioni correnti di artefatto e ricetta del grafo (`GET /health`). Le richieste concorrenti per la stessa chiave di gruppo condividono un'unica promise tramite `activeHeroGroupBuilds` (`:709-732`).
4. **Assegnazione pairwise mutuamente esclusiva (`assignHeroPools`)**: dentro `buildSharedHeroCatalogs` ([src/pool/index.js:590-674](../src/pool/index.js#L590-L674)), vengono inizializzati array vuoti per le 10 famiglie storiche in ordine di `HERO_PRIORITY` ([src/pool/index.js:30](../src/pool/index.js#L30), da [`getHeroPoolSpec`](../src/catalog/registry.js#L399-L430)) e passati ad `assignHeroPools` ([src/pool/index.js:248-267](../src/pool/index.js#L248-L267)). Questa funzione usa un `Set` `claimedIds` affinché ogni `id` sia assegnato a **un solo** catalogo esclusivo, normalizza ogni voce con `ensurePoolItem` (`:219-243`) e taglia a `HERO_MAX_ITEMS_PER_CATALOG = 100` (`:143`). Nel codice attuale `pools` entra vuoto (`:641-646`): il mapping delle 10 famiglie editoriali storiche rimane dormiente per compatibilità coi test.
5. **Inserimento additivo delle righe del grafo (`righeDelGrafo`)**: eseguita subito dopo `assignHeroPools` ([src/pool/index.js:378-579](../src/pool/index.js#L378-L579)), inserisce le liste del grafo in `assigned` **senza passare da `claimedIds`**:
   * Legge i semi reali da `semiDi` ([src/library/seeds.js:103](../src/library/seeds.js#L103)) e li converte con `convertiSemiPerGrafo` ([src/pool/index.js:302-364](../src/pool/index.js#L302-L364)), inviando `tipo` (`loved`/`liked`/`watched`/`library`), `plays` e `eta_giorni` (solo se affidabile) **senza** `peso` numerico, così il motore Python applica `PESO_TIPO`, curva serie e tetti film ([ENGINE.md](ENGINE.md#3-i-segnali)).
   * Salva `sharedState.seedIds` (`:435`) per impedire che il decadimento delle impressioni colpisca titoli già noti all'utente.
   * Espande eventuali semi fuori canone con `espandiSemi` ([src/pool/semiNuovi.js:71-102](../src/pool/semiNuovi.js#L71-L102)), leggendo il sidecar `services/graph/data/collocatore/collocati.json` (`caricaVoci`, `:37-59`, riletto solo al cambio di `mtimeMs`): ogni seme assente dal canone viene sostituito dai suoi vicini distribuendo il peso `plays * (w / somma(w))` e preservando `tipo` ed `eta_giorni`.
   * Interroga `graphClient.scaffali` (`POST /scaffali`) attraverso `shelvesCache` con chiave SHA-256 `buildShelfCacheKey` ([src/cache/shelfKey.js:82-98](../src/cache/shelfKey.js#L82-L98), `SCAFFALI_PER_MODALITA = 16`, `CHIAVE_VERSIONE = 2`).
   * Popola `assigned[shelf.catalog_id] = itemsDi(shelf)` (`:518-521`), imponendo `ensurePoolItem` e propagando il marcatore `_isAnime` se presente (`:456`). Gli scaffali rimasti con 0 titoli vengono omessi dal sommario `sharedState.shelves` (`:527-533`) per non dichiarare cataloghi vuoti. Aggiorna infine la cache RAM `cachedProfileShelves` sotto `chiaveCacheScaffali` (`:553-557`, [src/cache/shelfKey.js:113-123](../src/cache/shelfKey.js#L113-L123)).
6. **Decadimento post-cache (`applicaDecadimento`)**: al ritorno da `getSharedHeroCatalogs`, `getHeroPool` riordina le righe tramite [src/pool/impressioni.js:135](../src/pool/impressioni.js#L135) (§4) senza mutare gli array in cache.
7. **Idratazione, filtri post-fetch, fallback e impressioni**: in [src/stremio/hybridServing.js:136-182](../src/stremio/hybridServing.js#L136-L182):
   * Se `skip >= recommendationIds.length` restituisce `[]` (`:144-146`), evitando di appendere una coda popolare infinita oltre la fine della lista.
   * Chiama `idrataEImpaginaCandidati` ([src/stremio/idratazione.js:153-220](../src/stremio/idratazione.js#L153-L220)), che idrata i candidati da DuckDB (`getDuckDbMetaDetails`) o TMDB e applica `cardSurvivesFilters` (`kidsMode`, `anime: 'only'|'exclude'`, `:142-148`) **prima** del taglio `skip..skip+limit` (`ITEMS_PER_PAGE = 20`).
   * Se `pageResults.length < ITEMS_PER_PAGE`, integra i posti mancanti con `fetchPopularFallbackIds` ([src/pool/composer.js:153-170](../src/pool/composer.js#L153-L170)), che ordina per popolarità/voto/id e impone un cap di diversità sul fallback tramite `mapStableFallbackIds` (`:122-151`: al massimo **1 titolo per `collection_id`** e **1 titolo per regista**).
   * Se `skip === 0 && pageResults.length > 0`, registra le impressioni (`:178-180`).
8. **Risoluzione degli scaffali per il manifest**: [src/stremio/shelvesResolver.js:80-263](../src/stremio/shelvesResolver.js#L80-L263) fornisce gli scaffali dinamici al manifest e alla dashboard, leggendo per `(profilo, medium)` la cache RAM `getCachedProfileShelves` o chiamando la stessa catena `semiDi -> convertiSemiPerGrafo -> shelvesCache`, fondendo film e serie con `slot` progressivi (`mergeShelves`, `:50-66`) e rimuovendo gli scaffali anime quando la modalità li esclude (`filtraScaffaliPerModo`, `:43-48`).

> [!IMPORTANT]
> **Invariante del Pool: mai stringhe scalari.** `ensurePoolItem` ([src/pool/index.js:219-243](../src/pool/index.js#L219-L243)) garantisce che ogni elemento nel pool sia un oggetto `{ id, tmdbId, type, media_type, toString() }`. In TMDB gli ID numerici di film e serie collidono sullo stesso spazio di interi: senza `media_type`/`type` esplicito, l'idratazione cercherebbe le serie nella tabella film.

### 2.2 Voci del menu e strategie oggi

*   **Strategia nel pool**: non esiste più un registro multi-strategia (`true_blend`, `seed_network`, `hidden_gems`, `trakt_filtered` rimosse nel ticket 46; `HERO_STRATEGIES` rimosso il 10/11/2026). L'unica sorgente viva per i cataloghi personalizzati del feed è **`righeDelGrafo`** ([src/pool/index.js:378](../src/pool/index.js#L378)) tramite `POST /scaffali` sul servizio Python.
*   **Cataloghi di sistema e dinamici**: [src/catalog/registry.js:21-252](../src/catalog/registry.js#L21-L252) mantiene le 10 famiglie hero storiche (`mondi`, `passo_fuori`, `uscite_nuove`, `nicchia_di_qualita`, `classici`, `ultime_visioni`, `punti_incontro`, `micro_cluster_1..3` × 2 medium) per `HERO_PRIORITY` e compatibilità, mentre gli scaffali serviti a runtime dal motore V46 (base V45) hanno ID `yaca_<tmdbId>_<medium>`.
*   **Modalità del menu (`MODI_ABILITATI=1`)** — *superata il 23/12/2026 (ticket 02 della mappa `cura-e-api`)*: `src/profile/modo.js` (rimosso) definiva 5 modalità fisse — `generale`, `film`, `serie`, `anime`, `bambini` — che determinavano le leve di `getHeroPool`, `shelvesResolver` e `catalogHandler`. Oggi le leve vengono dal **tipo del profilo** (`generale | anime | bambini`, [src/profile/tipo.js](../src/profile/tipo.js)) e il tipo `generale` serve entrambi i medium. Resta vero che i cursori che entrano nella chiave di cache sono due: `tonalita` (alias `cozy`) e `notorieta` (alias `canone`).

### 2.3 Chiavi di cache del Pool e trappole pagate

La chiave di gruppo in [src/pool/index.js:185-210](../src/pool/index.js#L185-L210) (`buildSharedHeroCacheKey`) e `:676-707` (`toHeroDesc`) delega a `cache.deriva` ([src/cache/index.js:91-138](../src/cache/index.js#L91-L138)), producendo:
```
{utente}_{profilo}_heroes_v17[_art_{artefatto}[_ric_{ricetta}]]_{media}[_kids][_a_{anime}][_sl_{tonalita}_{notorieta}][_sh_{hash8}]
```
*   **Validazione all'ingresso (`isSharedHeroCacheEntry`)**: [src/pool/index.js:269-282](../src/pool/index.js#L269-L282) verifica `schemaVersion === 8` (`HERO_CACHE_SCHEMA_VERSION`, `:141`), `mediaType` coerente e la presenza dell'array `seedIds` (necessario per escludere i visti dal decadimento). `HERO_CACHE_KEY_VERSION = 'v17'` (`:39`).
*   **Assenza intenzionale di `configVersion`**: inserirlo orfanava l'intera cache a ogni salvataggio — misurato in produzione il 02/10/2026: 18 chiavi su 23 orfane, con la stessa terna ricostruita 9 volte in 21–42 s ciascuna.
*   **Guasto del grafo vs fallback non-hero**: nel gruppo hero, se `righeDelGrafo` fallisce (`graphCallFailed = true`), [src/pool/index.js:718-721](../src/pool/index.js#L718-L721) riduce il TTL di cache da 7 giorni a **60 secondi**; inoltre [catalogHandler.js:347-352](../src/stremio/catalogHandler.js#L347-L352) salta la cache `catalog_page` quando mancano le versioni del grafo (`versioniGrafoIgnote`). Nel percorso *non-hero* di [hybridServing.js:128-133](../src/stremio/hybridServing.js#L128-L133), invece, un fallback popolare può ancora essere salvato nella cache `recommendations` con TTL di 7 giorni (`RECOMMENDATIONS_CACHE_TTL_MS` in [src/config.js:32](../src/config.js#L32)).

---

## 3. Scoring VSM Sopravvissuto (`ProfileScorer.js`) e Rating Bayesiano

Lo scorer VSM in [src/profile/ProfileScorer.js](../src/profile/ProfileScorer.js) resta nel codice con due livelli (`calculateLightScore` e `calculateItemMatch`) più i cap di diversità. Nel runtime attuale:
*   `calculateLightScore` non ha chiamanti vivi in `src/` (è coperto solo dai test unitari).
*   `calculateItemMatch`, `isHiddenGemAlignedWithProfile` e `applyDiversityCaps` sono invocati da [src/indice/candidati.js:295-352](../src/indice/candidati.js#L295-L352) sui candidati estratti da DuckDB (mentre il feed hero usa i punteggi restituiti dal grafo Python).

### 3.1 Tier 1: Light Scoring (`calculateLightScore`)

Implementato in [ProfileScorer.js:311-410](../src/profile/ProfileScorer.js#L311-L410) su dati leggeri (`genre_ids`, `keywords` opzionali, `vote_average`, `vote_count`). Se `kidsMode && isItemInappropriateForKids(lightData)` restituisce immediatamente **`-9999`** (`:313-314`):
*   **Formula standard** (`:408-409`): `((genreScore * 0.7) + (bayesianScore * 0.3)) * genreAlignmentMultiplier`, troncato a $[0, 10]$ (`clampScore`, `:20-22`), con `genreScore >= 0` e `bayesianScore` calcolato con `m = 300`, `C = 6.5` (`:393-397`).
*   **Formula `hidden_gems` / `niche`** (`:399-405`): `(((thematicScore * 0.8) + (nicheVoteBonus * 0.2)) * credibilityMultiplier) * genreAlignmentMultiplier`, dove `thematicScore = genreScore + (keywordScore * 0.35) + nicheGenreBonus`:
    *   `nicheGenreBonus` (`:5,378-380`): $+0.75$ **per ciascun genere** presente in `NICHE_GENRE_IDS = {'99', '10402', '36', '37', '10770'}` (cumulativo).
    *   `credibilityMultiplier` (`:400`): vale $0.15$ se $0 < v < 20$, altrimenti $1$.
    *   `calculateNicheVoteBonus(v)` (`:294-309`): $0$ per $v < 20$; rampa lineare inversa da $+2.5$ (a $20$ voti) a $+1.0$ (a $500$ voti); decadimento lineare da $+1.0$ a $0$ tra $501$ e $2000$ voti; $0$ oltre $2000$.
*   **Alien Ratio Tier 1** (`:324-329,382-390`): un genere dell'item con affinità `< 0.02` nel vettore è contato come alieno; con $\ge 50\%$ di generi alieni `genreAlignmentMultiplier = 0.5`, con $\ge 30\%$ vale `0.75` (senza attenuazione tematica).

### 3.2 Tier 2: Full Scoring (`calculateBaseItemMatch` e `calculateItemMatch`)

Implementato in `calculateBaseItemMatch` ([ProfileScorer.js:133-255](../src/profile/ProfileScorer.js#L133-L255)) e `calculateItemMatch` (`:269-285`; se `kidsMode && isItemInappropriateForKids(tmdbData)` restituisce **`-9999`** a `:135-136`):

1.  **Sanitizzazione e memoizzazione del vettore** (`:30-39,141-144`): `sanitizeDnaVector` ([keywordIds.js:129-155](../src/indice/keywordIds.js#L129-L155)) scarta le chiavi persona (`a:`, `d:`) e le 4 keyword TMDB ritirate (`RETIRED_TMDB_KEYWORD_IDS`, `:6-11`), rinormalizzando a somma $100$ se ha rimosso voci; il risultato è memoizzato in un `WeakMap` per identità d'oggetto (`sanitizeCache`).
2.  **Vettorizzazione gerarchica e curva logaritmica** (`:158-179`): `HierarchicalGraph.vectorizeKeywords` proietta le keyword su `L1`/`L2`/`L3`; i generi usano il cross-mapping TV↔Film (`getEquivalentGenreIds`, `:62-80`). La somma grezza $S$ (`_computeThematicScoreForVector`, `:116-131`: somma di `getVectorScore(v, 'g', gid)` sui generi dell'item più `sum(v[nodeKey] * movieNodeWeight)` su `hVector`) viene compressa nell'intervallo $[0, 10)$ con:
    $$S_{\text{scored}} = 10.0 \cdot \left(1 - e^{-S / 20.0}\right)$$
    Se sono presenti `V_clusters` (`:165-175`), `scaledThematicScore` è il massimo di `scaled * (mass / maxMass)` fra i cluster (con peso `1` se `maxMass <= 0`, `:172`).
3.  **Alien Ratio con attenuazione tematica** (`:182-202`): se `V_final` contiene almeno una chiave `g:`, l'`effectiveAlienRatio` viene attenuato in base a `scaledThematicScore` ($\ge 6.0 \rightarrow \times 0.1$; $\ge 4.0 \rightarrow \times 0.3$; $\ge 2.5 \rightarrow \times 0.6$) prima di applicare le soglie $\ge 0.5 \rightarrow 0.5$ e $\ge 0.3 \rightarrow 0.75$.
4.  **Nessun asse autoriale** (`:204-209`): cast e registi non partecipano più al punteggio VSM. (Non esiste nemmeno `computeDnaMultiplier`: i filtri DNA manuali non moltiplicano più questo percorso.)
5.  **Comportamento su profilo freddo (`V_final = {}`)** (`:210-211,225-240`): se `V_final` è vuoto dopo la sanitizzazione, `hasProfileSignal` è `false` e `profileMatch = null`. In quel caso `matchRatio = 0`, `effectiveTraktWeight = 0` (`:232`, evitando che `traktWeight` agisca da peso morto dimezzando il voto) e **`finalScore = bayesianScore`** (`:236-237`).
6.  **Peso bayesiano dinamico** (`:138-139,226-240`): con default `tmdbWeight = 1.0`, `traktWeight = 1.0` (`:138-139`), quando `profileMatch !== null` (`matchRatio` $\in [0, 0.9]$ a `:226`):
    $$\text{dynamicTmdbWeight} = \text{tmdbWeight} \cdot \left(1 - \min\left(\frac{\text{profileMatch}}{10.0},\; 0.9\right)\right)$$
    $$\text{finalScore} = \frac{\text{profileMatch} \cdot \text{traktWeight} + \text{bayesianScore} \cdot \text{dynamicTmdbWeight}}{\text{traktWeight} + \text{dynamicTmdbWeight}}$$
7.  **Hidden Gem Boost e penalità di genere** (`:244-254`): se `voteCount < 1000` e `profileMatch >= 4.0`, applica `indieBonus = 1.0 + 0.25 * (1 - voteCount / 1000)` $\in (1.0, 1.25]$; poi moltiplica per `genreAlignmentMultiplier` ($\in \{0.5, 0.75, 1.0\}$) e tronca a $[0, 10]$ (`clampScore`, `:20-22,253`).
8.  **Fusione sotto-profilo/globale e moltiplicatore anime** (`:269-285`): se `context.globalProfile` è presente, fonde $0.8 \cdot \text{profileScore} + 0.2 \cdot \text{globalScore}$ (`ACTIVE_PROFILE_WEIGHT = 0.8`, `GLOBAL_PROFILE_WEIGHT = 0.2`, `:3-4,278`), poi moltiplica per `computeAnimeMultiplier` (`:257-260,281-282`) e tronca a $[0, 10]$ (`:284`).

### 3.3 Rating Bayesiano (Node vs SQL DuckDB)

In `ProfileScorer.js` (`:215-219`, `:393-397`) la formula IMDb usa i parametri di [src/config.js:36-37](../src/config.js#L36-L37) (`BAYESIAN_MIN_VOTES = 300`, `BAYESIAN_MEAN_VOTE = 6.5`):
$$WR = \left(\frac{v}{v+m} \cdot R\right) + \left(\frac{m}{v+m} \cdot C\right)$$

> [!NOTE]
> **DuckDB usa due espressioni SQL distinte in [src/indice/filters.js](../src/indice/filters.js#L176-L195):** `S.BAYESIAN` (`:176,193`) è `vote_average * LOG10(vote_count)` (ordinamento monotono senza sanzione verso la media), mentre `S.QUALITY` (`:180,195`) è una media bayesiana con **$m = 500$ e $C = 6.8$** (diversi da Node) e tie-breaker di popolarità.

| Contesto | Simbolo / Costante | Formula esatta | File e righe |
|---|---|---|---|
| **Node (`ProfileScorer`)** | `BAYESIAN_MIN_VOTES`, `BAYESIAN_MEAN_VOTE` | $\frac{v}{v+300} R + \frac{300}{v+300} \cdot 6.5$ | [`src/config.js:36-37`](../src/config.js#L36-L37), [`ProfileScorer.js:215-219,393-397`](../src/profile/ProfileScorer.js#L215-L219) |
| **Python (`graph`)** | `BAYESIAN_M`, `BAYESIAN_C` | Stessa IMDb con $m=300.0$, $C=6.5$ | [`services/graph/parametri.py:205-209`](../services/graph/parametri.py#L205-L209), [`canon.py:584-585`](../services/graph/canon.py#L584-L585) |
| **DuckDB SQL (`QUALITY`)** | `SortExpr.quality` / `S.QUALITY` | `(vote_average * vote_count + 500.0 * 6.8) / (vote_count + 500.0) DESC NULLS LAST, popularity DESC NULLS LAST` | [`src/indice/filters.js:180,195`](../src/indice/filters.js#L180) |
| **DuckDB SQL (`BAYESIAN`)** | `SortExpr.bayesian` / `S.BAYESIAN` | `("vote_average" * LOG10("vote_count")) DESC NULLS LAST` (nessun $m, C$) | [`src/indice/filters.js:176,193`](../src/indice/filters.js#L176) |

### 3.4 Diversity Caps (`applyDiversityCaps`)

`ProfileScorer.applyDiversityCaps(items, caps)` ([ProfileScorer.js:497-552](../src/profile/ProfileScorer.js#L497-L552)) filtra in coda ai risultati (senza refill) limitando genere, regista e filone narrativo (`getItemNarrativeStrand`, `:419-489`):
*   **Default** (`:497`): `{ genre: 10, director: 3, strand: 3 }` (usati in [src/indice/candidati.js:346-352](../src/indice/candidati.js#L346-L352) con aggiunta di `highMatchGenreCap: 10` e `family: kidsMode ? null : 2`).
*   **Generi ombrello** (`:524-525`): Dramma (`18`) e TV Movie (`10770`) vengono ignorati dal cap genere se l'item possiede almeno un genere specifico.
*   **Rilassamento su match alto** (`:501-502,527-528`): per `score >= highMatchThreshold` (default `3.8`), il cap genere sale a `highMatchGenreCap`.
*   **Sotto-filoni anime e cap Famiglia** (`:503,506,532-541`): `strand:anime:<genere>` usa `animeStrandCap` (default `strandCap`); il genere `10751` (Famiglia) accetta `caps.family`.

> **Superata il 18/10/2026** dal ticket 46 di `.scratch/confini/`: `HERO_DIVERSITY_CAPS` (3/1/3 + cap collezione 1) è stato rimosso insieme a `catalogStrategies.js`. Sulle righe del feed del servizio grafo la diversificazione di saga, regista e overlap avviene lato Python dentro `services/graph/` ([RECOMMENDATION_GRAPH.md](RECOMMENDATION_GRAPH.md)), mentre il fallback popolare in Node applica max 1 per collezione e 1 per regista in [composer.js:122-151](../src/pool/composer.js#L122-L151).

---

## 4. Impressioni, Finestra e Decadimento

La gestione delle impressioni è divisa nettamente tra **fatti su DB** (modulo Profilo) e **politica di rotazione delle righe** (modulo Pool):

| Aspetto | [src/profile/impressions.js](../src/profile/impressions.js) | [src/pool/impressioni.js](../src/pool/impressioni.js) |
|---|---|---|
| **Responsabilità** | Persistenza MongoDB + aggregazione pura su finestra | Calcolo serie in corso, decadimento, reset e alpha del giorno |
| **Chiamante** | `serveHybridCatalog` ([hybridServing.js:179](../src/stremio/hybridServing.js#L179)) e `applicaDecadimento` | `getHeroPool` ([pool/index.js:815](../src/pool/index.js#L815)) a valle della cache |
| **Parametri chiave** | `IMPRESSIONI_FINESTRA_GIORNI = 14`, `IMPRESSIONI_MEMO_MS = 60000` | `DECADIMENTO_GIORNI_MINIMI = 3`, `0.85`, `RESET = 4`, `ALPHA = 0.05` |

### 4.1 Dove si scrivono e come si leggono (`src/profile/impressions.js`)

1.  **Scrittura**: `recordRecommendationImpressions` (`:39-70`, esportata anche come `registraImpressioni`) viene invocata solo alla prima pagina (`skip === 0 && pageResults.length > 0`). In produzione (`NODE_ENV !== 'test'` e Mongoose connesso) esegue in `setImmediate` un `bulkWrite` su `RecommendationImpression` ([`src/models/RecommendationImpression.js:3-30`](../src/models/RecommendationImpression.js#L3-L30), indice unico `{ owner: 1, profileId: 1, catalogId: 1, tmdbId: 1 }` a `:30`) aggiungendo la data UTC odierna (`YYYY-MM-DD`, `giornoUTC`) in `$addToSet: { seenDates }` per `(owner, profileId || 'global', catalogId, tmdbId)`.
2.  **Lettura**: `leggiImpressioniRecenti({ userId, profileId, catalogIds, giorni = 14, memo = false })` (`:115-184`) interroga `RecommendationImpression` con `seenDates >= soglia` sulla finestra di `14` giornate UTC e delega ad `aggregaImpressioni` (`:81-101`), che restituisce per ogni `(catalogId, tmdbId)` `{ giorni, ultimo, date }` contando i **giorni distinti**.
3.  **Memo di 60 s sulla Promise**: `composer.js` invoca `getHeroPool` per ogni catalogo della schermata; con `memo: true` viene memorizzata la **Promise** per `60 s` (`IMPRESSIONI_MEMO_MS`, tetto LRU/FIFO `IMPRESSIONI_MEMO_MAX = 500`, `:20-24,131-141,173-183`) così richieste concorrenti generano una sola query Mongo. Se Mongoose non è connesso o `catalogIds` è `[]`, la lettura restituisce subito una `Map` vuota senza mettere query in buffer.

### 4.2 Decadimento, reset e alpha del giorno (`src/pool/impressioni.js`)

In `applicaDecadimento` ([src/pool/impressioni.js:135-244](../src/pool/impressioni.js#L135-L244)):
*   **Serie in corso e reset** (`serieInCorso`, `:93-107`): conta i giorni consecutivi (con buchi $< 4$ giorni) fino a `oggi` (`YYYY-MM-DD`). Se `giorniFra(ultimo, oggi) >= 4` (`DECADIMENTO_RESET_GIORNI_FUORI = 4`, `:39`) — oppure `ultimo` è nel futuro — la serie è `0` e `ancoraInHome` è `false`: il decadimento si azzera. La soglia di 4 giorni è stata tarata su sonda sintetica da 10 giornate il 20/10/2026 (ticket 21 di `.scratch/righe-vive/`: rispetto a 2 giorni riduce i rientri a pendolo da 92 a 53 e mantiene 10,7–13/20 titoli da ieri).
*   **Formula di decadimento** (`:31-41, 191, 200-202`): per i titoli **mai visti** (`!vistiSet.has(id)` rispetto a `sharedGroup.seedIds`) con `serieInCorso >= 3` (`DECADIMENTO_GIORNI_MINIMI = 3`, `:31`) e `ancoraInHome === true` (`0 <= giorniFuori < 4`), `applicaDecadimento` calcola con `DECADIMENTO_FATTORE = 0.85` (`:33`) e `DECADIMENTO_ALPHA_BANDA = 0.05` (`:41`):
    $$\text{punteggio\_effettivo} = \begin{cases} \text{punteggio} \cdot 0.85^{\text{giorni}} \cdot \alpha_{\text{giorno}}(\text{id}) & \text{se } \text{decade} = \text{true} \\ \text{punteggio} \cdot \alpha_{\text{giorno}}(\text{id}) & \text{altrimenti} \end{cases}$$
*   **Alpha del giorno deterministico** (`alphaDelGiorno`, `:75-86`, `casualeDelGiorno`, `:52-68`): moltiplica ogni titolo della riga per $\alpha = 1 + 0.05 \cdot (2 u - 1) \in [0.95, 1.05)$ (`:83`), dove $u \in [0, 1)$ deriva da un hash FNV-1a a 32 bit su `${giorno}|${id}` con finalizer avalanche Murmur3 (aggiunto il 20/10/2026 dopo aver misurato una correlazione di 0,953 tra ID vicini senza avalanche, scesa a 0,009 con il finalizer). Stesso giorno UTC $\rightarrow$ stesso ordine; giorno seguente $\rightarrow$ ordine diverso.
*   **Invarianti**: nessun titolo viene rimosso; gli array in cache non vengono mutati (`punteggio_grafo` viene preservato su una seconda passata, `:215`); se anche un solo titolo della riga non ha `punteggio` numerico finito (`!rigaOrdinabile`, `:173,226-232`), la riga non viene riordinata.

---

## 5. Fusione di Liste Multiple (`resultMerger.js`)

Quando una ricerca o un catalogo multi-query combina più liste di risultati, [src/infra/resultMerger.js](../src/infra/resultMerger.js) applica il consensus scoring:

*   **`applyConsensusScoring(queryResults)`** (`:73-102`): deduplica gli item tramite `getBaseId(item.id)`, conta in quante liste distinte compare ciascun titolo (`consensusCount`, usando un `Set` di `queryIndexes`) e assegna un bonus quadratico:
    $$\text{consensusBonus} = \begin{cases} C^2 - 1 & \text{se } C > 1 \\ 0 & \text{altrimenti} \end{cases}$$
    Un titolo presente in 3 liste riceve $+8.0$.
*   **Consumatori attivi**: [src/ricerca/compilatore.js:321,375](../src/ricerca/compilatore.js#L321) (ricerca multi-seme / multi-piano, che valuta sempre una finestra `0 .. skip + cap` prima del taglio finale per preservare la coerenza tra pagine) e [src/stremio/providers/AiDiscoveryProvider.js:234](../src/stremio/providers/AiDiscoveryProvider.js#L234).
*   **`normalizeToUniversalSchema`** (`:7-67`): normalizza vecchi formati `{ filters }` o `{ queries }` nella forma comune `{ queries, presentation_strategy, weights }`, propagando `isAnime: true`.

> [!NOTE]
> **L'interleaving alternato non esiste più** (ticket 32 di `.scratch/confini/`): `interleaveMultipleResults` è stato rimosso con il merge dei cataloghi. Le liste multiple si combinano solo con `applyConsensusScoring`.

---

## 6. Contratti di Paginazione, Determinismo DuckDB e Ricerca

Queste regole garantiscono risposte deterministiche a parità di richieste sui percorsi tabellari DuckDB:

### 6.1 Dimensione della pagina
`PRESET_PAGE_SIZE = 20` ([src/stremio/CatalogRouter.js:15](../src/stremio/CatalogRouter.js#L15)) e `CATALOG_PAGE_SIZE = 20` / `ITEMS_PER_PAGE = 20` ([src/config.js:8,14](../src/config.js#L8-L14)) fissano a 20 la pagina di YACA (preset, hero/scaffali, ricerca, watchlist, simulcast). Nel routing DuckDB ([src/ricerca/registry.js:160](../src/ricerca/registry.js#L160)) i cataloghi `preset_*` passano `limit = 20`, mentre le altre sorgenti SQL passano `100`. La conseguenza lato client Stremio (che si aspetta 100 item) è descritta in [STREMIO_INTERNALS.md §5.1](STREMIO_INTERNALS.md#L152).

### 6.2 Ordinamento deterministico (`compileQuery`) e filtri SQL
`compileQuery` ([src/indice/compiler.js:25-138](../src/indice/compiler.js#L25-L138)) impone tre invarianti su ogni query standard:
*   Parte sempre da `adult = false` (`:29`).
*   Appende `, id ASC` a qualsiasi `orderBy` che non lo contenga già (`stableOrder`, `:128`) per evitare instabilità tra pagine successive.
*   Se `preset.uniqueById` è attivo, deduplica con `row_number() OVER (PARTITION BY id)` (`:131-135`).

### 6.3 Ricerca testuale (FTS) e grafo delle keyword deterministico
*   **FTS DuckDB** ([src/indice/compiler.js:55-94](../src/indice/compiler.js#L55-L94)): usa `match_bm25(id, ?) IS NOT NULL` più la presenza di ogni termine (`ILIKE`) su titolo e titolo originale (`1=0` se assenza di termini validi) e ordina con boost esplicito sul titolo esatto (`ORDER BY exactTitle ASC, match_bm25(...) DESC, id ASC`).
*   **`getKeywordsForNodes`** ([src/indice/HierarchicalGraph.js:188-237](../src/indice/HierarchicalGraph.js#L188-L237)): raccoglie le keyword dei figli L1 fino a `L5` e, se superano 30, le ordina alfabeticamente (`localeCompare`) prima di tagliare a 30 (`:228-231`). Questo rimuove il campionamento casuale precedente (misurato il 20/09/2026 in H8 su 25 dei 469 nodi L2, fino a 57 keyword per nodo), garantendo il contratto di [diag.recommender.h8.determinism.test.js](../tests/diag.recommender.h8.determinism.test.js).

> [!NOTE]
> **Idratazione metadati DuckDB (`mapDuckDbRowToMeta`)**: [src/indice/duckDbProvider.js:283-378](../src/indice/duckDbProvider.js#L283-L378) popola `keywords`, `vote_count` e `vote_average` direttamente e definisce `credits` come proprietà lazy (`:321-333`). Quando il Tier 2 di `ProfileScorer` era alimentato da questo mapper (lezione misurata il 20/09/2026 su `movies.parquet`), omettere `keywords`, `credits` o `vote_count` azzerava la quota tematica e schiacciava il bayesiano verso `C`; oggi `src/indice/candidati.js` usa il proprio parser completo `parseRowData` (`:105-168`), mentre `mapDuckDbRowToMeta` alimenta `idratazione.js`.

---

## 7. Identità e Politica Anime

Due livelli distinti: *identità* (che cosa è un anime) e *politica* (come filtrare o pesare gli anime).

### 7.1 Identità canonica (`src/anime/identita.js`)
La regola canonica vive in `isAnimeContent` ([src/anime/identita.js:127-181](../src/anime/identita.js#L127-L181)) e `normalizeAnimeMarker` (`:246-288`):
1.  Se `_isAnime` booleano è già presente sull'item (`:248`), viene propagato senza ricalcolo (ed è il motivo per cui `itemsDi` in [src/pool/index.js:456](../src/pool/index.js#L456) lo allega ai titoli del grafo).
2.  Lo store `animeMapping` risponde con tre stati (`'si'`, `'no'`, `'non-lo-so'`, `:141-150`): `'si'` e `'no'` fermano l'euristica; solo su `'non-lo-so'` decide l'euristica TMDB (`hasAnimationGenre` `16` **e** (`original_language === 'ja'` **oppure** keyword contenente `'anime'` escludendo `anime-inspired` / `influenced` / `style`, `:58-62,164-179`)).
3.  `ANIME_MARKER_DEFAULT = false` (`:18`): senza prove non si abilita alcun marcatore anime.

> [!NOTE]
> **Predicato SQL più stretto (`F.animeOf`)**: [src/indice/filters.js:159-165](../src/indice/filters.js#L159-L165) usa `"id" IN (SELECT "tmdb_id" FROM anime_mappings WHERE tipo = '<t>') OR (list_contains(..., 16) AND "original_language" = 'ja')` senza valutare le keyword in SQL, per evitare falsi positivi.

### 7.2 Politica anime e moltiplicatori (`src/anime/politica.js`)
`resolveAnimePolicy(profile, typeSelectors)` ([src/anime/politica.js:83-99](../src/anime/politica.js#L83-L99)) risolve in quest'ordine:
1.  `typeSelectors.anime`, se valorizzato (`only`, `favored`, `neutral`, `exclude`).
2.  Se `MODI_ABILITATI=1` (`modiAbilitati()`, `:90-93`), restituisce `neutral` ignorando i vecchi `profile.settings.typeSelectors` (le leve effettive arrivano a monte da `derivaLeve(modo)` in `modoDelPool` / `contestoDi`). — *Ramo superato il 23/12/2026 (ticket 02 della mappa `cura-e-api`): `MODI_ABILITATI` non esiste più; le leve arrivano dal tipo del profilo (`derivaLeve`, [src/profile/tipo.js](../src/profile/tipo.js)).*
3.  Altrimenti legge `profile?.settings?.typeSelectors?.anime || profile?.typeSelectors?.anime` (`:94-97`), oppure ricade su `neutral` (`:98`).

> **Superata il 09/11/2026** (commit `41c3e36e`): la deduzione automatica della politica anime dalla quota di `g:16` in `V_final` (`getProfileAnimationQuota` / `getPolicyFromQuota`, rimaste in [politica.js:21-72](../src/anime/politica.js#L21-L72)) **non viene più chiamata** da `resolveAnimePolicy`.

In `ProfileScorer.calculateItemMatch` (`:281-282`), `computeAnimeScoreMultiplier` ([src/anime/politica.js:139-151](../src/anime/politica.js#L139-L151)) applica i moltiplicatori:

| Politica | × su anime | × su non-anime |
|---|---|---|
| `only` | 1.25 | 0.40 |
| `favored` | 1.15 | **0.85** |
| `neutral` | 1.00 | 1.00 |
| `exclude` | 0.40 | 1.00 |

> [!IMPORTANT]
> Sotto `favored` il non-anime scende a **0.85** (ticket 17 di `.scratch/confini/`). Prima restava a 1.00 e il vantaggio del +15% veniva assorbito da qualità bayesiana e cap di diversità (misurato nell'ottobre 2026 sui dati locali pre-migrazione al grafo: con l'allineamento di `favored`, la quota anime in pagina 1 su un profilo anime passava dal ~10–15% fino al 100%).

### 7.3 Conformità dei cataloghi e governo del pool
*   **Cataloghi e selettori**: `isCatalogConformant` ([src/catalog/catalogKind.js:163-202](../src/catalog/catalogKind.js#L163-L202)) esclude i cataloghi incompatibili con `typeSelectors.anime`; le righe hero e gli scaffali dinamici V45 sono `anime: 'agnostic'` (`:100-107`) perché il filtro avviene sui titoli. I selettori `Solo Film` / `Solo Serie` non sono più letti da `isCatalogConformant` (`:152-154`). *Superata il 23/12/2026 (ticket 02 della mappa `cura-e-api`)*: la conformità per tipo (anime) e medium è applicata da `conformeAlTipo` ([`src/profile/tipo.js`](../src/profile/tipo.js)) in `catalogHandler` e `shelvesResolver`; `conformeAlModo` e `filtraScaffaliPerModo` non esistono più.
*   **Nel Pool (`src/pool/index.js`)**: `convertiSemiPerGrafo` (`:311-315`) e il loop Trakt (`:414-415`) escludono i semi anime solo quando `animePolicy === 'exclude'` (sotto `'only'` tutta la storia entra tra i semi, ticket 11), e `righeDelGrafo` inoltra `opzioni.filtri = { anime, kids }` a `POST /scaffali` (`:463-471`) perché il servizio Python filtri a monte del taglio `cap`.
