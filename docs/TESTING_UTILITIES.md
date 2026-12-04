# Suite di Test e Utility di Amministrazione (YACA)

Questo documento descrive in dettaglio l'architettura dei test, le procedure di validazione automatica dei cataloghi e dei preset, e gli strumenti amministrativi per la manutenzione e il debug della piattaforma YACA (Yet Another Catalog Addon).

---

## 1. Suite di Test: Jest, Pytest e `node:test`

L'inventario verificato il 04/12/2026 conta **263 file di test** distribuiti su tre runner:

| Runner | Percorso | Suite | Comando esatto | Configurazione |
|---|---|---|---|---|
| **Jest** (app core) | [`tests/*.test.js`](../tests) | **225** | `npm test` (o `npx jest`) | [`package.json:12-24`](../package.json#L12-L24), [`tests/setupEnv.js`](../tests/setupEnv.js) (`DUCKDB_PATH=:memory:`) |
| **Pytest** (root + grafo) | [`tests/test_*.py`](../tests), [`services/graph/tests/`](../services/graph/tests) | **2 + 8** | `pytest` (entrambe: `testpaths`) / `pytest services/graph/tests/` | [`pytest.ini`](../pytest.ini) (`pythonpath = services`, `testpaths = tests services/graph/tests`) |
| **`node:test`** (`anime-source`) | [`services/anime-source/tests/`](../services/anime-source/tests) | **13** | `node --test services/anime-source/tests/` | Esclusi da Jest via `testPathIgnorePatterns: ["services"]` |
| **`node:test`** (`doppiaggi-source`) | [`services/doppiaggi-source/tests/`](../services/doppiaggi-source/tests) | **10** | `node --test services/doppiaggi-source/tests/` | Esclusi da Jest |
| **`node:test`** (`tmdb-daemon`) | [`services/tmdb-daemon/tests/`](../services/tmdb-daemon/tests) | **4** | `node --test services/tmdb-daemon/tests/` | Esclusi da Jest |

> [!NOTE]
> **`tests/setupEnv.js` e isolamento DuckDB**: [`tests/setupEnv.js:16-18`](../tests/setupEnv.js#L16-L18) imposta `DUCKDB_PATH = ':memory:'` in `setupFiles` di Jest. Su Windows, eseguire worker paralleli sullo stesso `catalog.duckdb` generava errori `EPERM` e collisioni I/O; in `:memory:` ogni worker legge i parquet in RAM in isolamento totale.

### Comandi esatti (singolo file, suite, servizi, lint)

| Scopo | Comando esatto | Fonte |
|---|---|---|
| Intera suite app Jest (**225** file `tests/*.test.js`) | `npm test` oppure `npx jest` | [`package.json:9, 12-24`](../package.json#L9) |
| Singolo file Jest (o filtro pattern) | `npx jest tests/<nome>.test.js` · es. `npx jest tests/helpers.test.js` · filtro `npx jest tests/diag.recommender` | [`package.json:12-24`](../package.json#L12-L24) |
| Suite Pytest grafo (**8** file) / root (**2** file) / intero repo | `pytest services/graph/tests/` · `pytest tests/` · `pytest` (scandisce entrambe: `pytest.ini` imposta `testpaths = tests services/graph/tests` e `pythonpath = services`) | [`pytest.ini:1-3`](../pytest.ini#L1-L3) |
| Singolo file Pytest | `pytest services/graph/tests/<file>.py` oppure `pytest tests/<file>.py` (o `PYTHONPATH=services python -m pytest ...`) | [`pytest.ini:1-2`](../pytest.ini#L1-L2) |
| Suite `node:test` per servizio (**13** + **10** + **4** file, esclusi da Jest via `testPathIgnorePatterns: ["/node_modules/", "services"]`) | `node --test services/anime-source/tests/` · `node --test services/doppiaggi-source/tests/` · `node --test services/tmdb-daemon/tests/` | [`package.json:13-16`](../package.json#L13-L16) |
| Singolo file `node:test` di servizio | `node --test services/<servizio>/tests/<file>.test.js` | [`package.json:13-16`](../package.json#L13-L16) |
| Lint JavaScript | `npm run lint` (`eslint .`) | [`package.json:10`](../package.json#L10) |

### Mappa completa area → suite (verificata sui file reali del repository)

| Area / Modulo | Suite di test (`tests/` e `services/*/tests/`) |
|---|---|
| **Infrastruttura, cache, HTTP, sicurezza & confini** (`src/cache/`, `src/infra/`, `src/api/`, `src/configurazione/`) | `LRUCache.test.js`, `atomicWrite.test.js`, `backupDumpRetry.test.js`, `bugBloccanti.test.js`, `cacheManagerSkipIf.test.js`, `cacheModule.test.js`, `catalogCacheKey.test.js`, `catalogCacheKeys.test.js`, `clientDomainGuard.test.js`, `configurazione.test.js`, `configVersionBump.test.js`, `dbConnectionNoExit.test.js`, `domainSurface.test.js`, `errorMiddleware.test.js`, `helpers.test.js`, `ingestionStatus.test.js`, `keyDeletion.test.js`, `mongoConnectRetry.test.js`, `paginationHelper.test.js`, `porteIndiceAndClients.test.js`, `proprietaDocumenti.test.js`, `requestHash.test.js`, `resilienceAuditFixes.test.js`, `retry.test.js`, `robustness.test.js`, `utilityPagination.test.js` |
| **Profilo, VSM, modalità & Trakt** (`src/profile/`, `src/clients/trakt.js`, `src/models/`) | `activeProfileHydration.test.js`, `addonConfigCatalogSchema.test.js`, `addonConfigSyncFields.test.js`, `configureActiveProfile.test.js`, `configureConfigVersionSync.test.js`, `configureGlobalProfile.test.js`, `dnaKeywordIdentity.test.js`, `hybridRatingsSync.test.js`, `modi.test.js`, `modiApi.test.js`, `modiPool.test.js`, `modiWiring.test.js`, `profileBuilder.test.js`, `profileDoor.test.js`, `profileDuplicates.test.js`, `profileOnlyIta.test.js`, `profilePersistence.test.js`, `profiles.test.js`, `profileScorerCoreBias.test.js`, `profileScorerVSM.test.js`, `profileStaleness.test.js`, `scoringEngine.test.js`, `ticket15.dnaFixes.test.js`, `ticket24KeywordDna.test.js`, `traktAutoRefresh.test.js`, `traktDisconnect.test.js`, `traktHardening.test.js`, `traktIntegration.test.js`, `userConfig.test.js`, `userConfigResolveQueries.test.js`, `userModelImportPath.test.js` |
| **Grafo, scaffali, pool, impressioni & slider** (`src/pool/`, `src/clients/graphClient.js`, `src/cache/shelfKey.js`) | `filtriAMonte.test.js`, `filtriPrimaDelTaglio.test.js`, `graphClientPoolIntegration.test.js`, `graphRowsInvariant.test.js`, `heroCacheKeyNoVersion.test.js`, `heroMovieDateRegression.test.js`, `heroPoolAnimeExcludeCap.test.js`, `heroStrandDiversity.test.js`, `hybridRecommendations.test.js`, `hybridRecommendationsModuleResolution.test.js`, `impressioniDecadimento.test.js`, `impressioniTaratura.test.js`, `semiNuovi.test.js`, `semiRecenzaFonteVera.test.js`, `shelfCacheKey.test.js`, `shelfCatalogsIntegration.test.js`, `shelfLivePreview.test.js`, `shelvesResolverCacheAndModes.test.js`, `sliderDebounce.test.js`, `sliderWiringAndModulation.test.js`, `ticket55MondiCacheInvalidation.test.js`, `tipoDelSemeDichiarato.test.js`, `ultimeVisioniRecenza.test.js` |
| **Servizio grafo Python** (`services/graph/`, `tests/test_*.py`) | Root Pytest (2): `test_contratto_servizio.py`, `test_graph_pipeline.py`. Grafo Pytest (`services/graph/tests/`, 8): `test_assi_retrieval.py`, `test_build_cli.py`, `test_camminata.py`, `test_interessi.py`, `test_kids.py`, `test_runtime.py`, `test_servizio_scaffali.py`, `test_vicini.py` |
| **Indice DuckDB, Tier 2, ricerca & QA** (`src/indice/`, `src/ricerca/`, `scripts/qa/`) | `candidateProvider.test.js`, `compilatore.test.js`, `dataFetchers.test.js`, `diag.recommender.h5.pagination.test.js`, `diag.recommender.h8.determinism.test.js`, `duckDbAndMatchmaker.test.js`, `duckDbPresetsValidation.test.js`, `duckDbReopen.test.js`, `duckDbTmdbToImdb.test.js`, `dumpHygiene.test.js`, `indice.test.js`, `learnedNames.test.js`, `peopleIndex.test.js`, `pianificatore.test.js`, `qaHarnessCatalogFiles.test.js`, `resultMerger.test.js`, `retireTmdbScoringData.test.js`, `ricercaDoor.test.js`, `ricercaUnificata.test.js`, `risolutori.test.js`, `risolviCrew.test.js`, `searchLearnedNames.test.js`, `searchTier2Merge.test.js`, `seedLearnedNames.test.js`, `semiDaGrafoEfficiency.test.js`, `semiTitoli.test.js`, `semiTitoliTokenIndex.test.js`, `sorelleAffini.test.js`, `sorting.test.js`, `tier1Promotion.test.js`, `tier2Index.test.js`, `tier2LearnedNamesEnrich.test.js`, `tier2SearchEnrich.test.js` |
| **Stremio protocol, cataloghi, preset & meta** (`src/stremio/`, `src/catalog/`, `src/config/`) | `cataloghiApi.test.js`, `cataloghiEsplora.test.js`, `catalogHygiene.test.js`, `catalogKindAndSelectors.test.js`, `catalogTypeAndValidation.test.js`, `contentIdNormalize.test.js`, `creatorAnimeOnly.test.js`, `creatorPanelAiMapping.test.js`, `feedProtocolAndCatalogs.test.js`, `filtroDurataIgnota.test.js`, `heroAnimeFavoredSeam.test.js`, `idratazioneNoLocalSleep.test.js`, `imagesFallbackRoute.test.js`, `linguaExtra.test.js`, `manifestFingerprint.test.js`, `manifestReconciler.test.js`, `manifestShelves.test.js`, `manifestUtenteInesistente.test.js`, `metaCacheNome.test.js`, `metaHandlerCacheImmutability.test.js`, `metaHandlerDumpImdbId.test.js`, `metaHandlerEpisodeIds.test.js`, `metaHandlerImdbIdNoNetwork.test.js`, `metaHandlerSeriesVideoOrder.test.js`, `metaHandlerTier1Promotion.test.js`, `metaRouteCacheControl.test.js`, `metaSerieEpisodi.test.js`, `presetAsianActionRegion.test.js`, `presetBurtonOrdering.test.js`, `presetMiniseriesFormat.test.js`, `presetPagination.test.js`, `presetPeopleIds.test.js`, `presetsSorting.test.js`, `sottosogliaVisibility.test.js`, `stremioAddonResync.test.js`, `stremioConfigThrow.test.js`, `stremioProtocolFixes.test.js`, `stremioSync.test.js`, `stremioSyncCadence.test.js`, `ticket14CatalogFixes.test.js`, `ticket14TitlePolicy.test.js`, `utilityKidsWatchlist.test.js`, `watchProviderRegion.test.js` |
| **Libreria utente & sync** (`src/library/`) | `allineaIdFilm.test.js`, `conversionStateMachine.test.js`, `dedupNamespaceAware.test.js`, `eta.test.js`, `libraryConversionAdmission.test.js`, `libraryConversionOutcome.test.js`, `libraryConversionRetry.test.js`, `libraryConverterNamespace.test.js`, `libraryIdentity.test.js`, `libraryIdentityDuplicatesTicket19.test.js`, `libraryIdentityResolution.test.js`, `libraryMediaTypeResolution.test.js`, `libraryPosterRefresh.test.js`, `libraryReorder.test.js`, `librarySyncPosterRefresh.test.js`, `libraryWatchedEndpoint.test.js`, `libraryWatchedService.test.js`, `userLibraryDedup.test.js`, `watchlistTipoAndTypedId.test.js` |
| **Anime, doppiaggi, poster & TMDB daemon** (`src/anime/`, `src/posters/`, `src/catalog/itaAnnotations.js`, `services/{anime-source,doppiaggi-source,tmdb-daemon}/`) | Jest (`tests/`): `animeAiringCatalogBadges.test.js`, `animeAiringState.test.js`, `animeAllCatalogsDubbedBadge.test.js`, `animeBadgePolicy.test.js`, `animeContentFilter.test.js`, `animeIdentity.test.js`, `animeIdentityHandler.test.js`, `animeMappingMultiTmdbIds.test.js`, `animeMappingParity.test.js`, `animeMappingResolveKitsu.test.js`, `animeMarkerNormalization.test.js`, `animeModule.test.js`, `animeOverridesCertify.test.js`, `animePolicy.test.js`, `animeSimulcastCardBadge.test.js`, `animeSimulcastHomeSource.test.js`, `catalogBadgeNonAnime.test.js`, `codaEventi.test.js`, `daemonLavoraSuStaging.test.js`, `donghuaCatalog.test.js`, `drenaCodaPoster.test.js`, `drenaPoster.test.js`, `erdbBuilder.test.js`, `erdbList.test.js`, `erdbListAnime.test.js`, `formatterPosterCacheStatica.test.js`, `gcPosterCache.test.js`, `itaAnnotations.test.js`, `itaAnnotationsSingleFlight.test.js`, `itaBadgeOriginaleItaliano.test.js`, `itaFallbackTipoAnimeBadge.test.js`, `itaParquetMerge.test.js`, `itaSqlFilter.test.js`, `legacyKitsuCatalogSanitizer.test.js`, `moduloPoster.test.js`, `posterDaEvento.test.js`, `posterIndex.test.js`, `posterInvalidazioneSorgente.test.js`, `posterNameConcordance.test.js`, `posterRottaArchitettura.test.js`, `posterVolumeContract.test.js`, `pushDiffInCoda.test.js`, `schedaPosterCacheIta.test.js`, `schedaSenzaErdb.test.js`, `staticPosters.test.js`, `staticPostersCoda.test.js`, `tmdbBudget.test.js`, `tmdbDumpStatus.test.js`, `tmdbEpisodesFormattingNoSleep.test.js`, `tmdbIngestPolicy.test.js`, `tmdbMetaFallbackCache.test.js`. · `services/anime-source/tests/` (13 `node:test`): `aggregate`, `animeunity`, `cli-aired-at`, `discovery`, `home-releases`, `identity`, `mappingIndex`, `mediaType`, `overrides`, `redirect`, `store`, `tmdbFallback`, `tvdbBridge`. · `services/doppiaggi-source/tests/` (10 `node:test`): `anime`, `annotations`, `cli`, `diff`, `giro`, `indici`, `match`, `parse`, `resolver`, `writer`. · `services/tmdb-daemon/tests/` (4 `node:test`): `resolveIngestTitle`, `tier1Spool`, `tmdbDumpOutcome`, `visibilityThresholds` |

### Copertura per area (`tests/`)
- **Infrastruttura, cache & resilient I/O**: [`LRUCache.test.js`](../tests/LRUCache.test.js), [`atomicWrite.test.js`](../tests/atomicWrite.test.js), [`retry.test.js`](../tests/retry.test.js), [`mongoConnectRetry.test.js`](../tests/mongoConnectRetry.test.js), [`cacheModule.test.js`](../tests/cacheModule.test.js), [`ingestionStatus.test.js`](../tests/ingestionStatus.test.js).
- **Profilo, VSM & Pool**: [`hybridRecommendations.test.js`](../tests/hybridRecommendations.test.js), [`profileScorerVSM.test.js`](../tests/profileScorerVSM.test.js), [`profileScorerCoreBias.test.js`](../tests/profileScorerCoreBias.test.js), [`addonConfigCatalogSchema.test.js`](../tests/addonConfigCatalogSchema.test.js), [`modi.test.js`](../tests/modi.test.js), [`modiPool.test.js`](../tests/modiPool.test.js).
- **Indice DuckDB, Ricerca & Tier 2**: [`indice.test.js`](../tests/indice.test.js), [`duckDbAndMatchmaker.test.js`](../tests/duckDbAndMatchmaker.test.js), [`retireTmdbScoringData.test.js`](../tests/retireTmdbScoringData.test.js), [`ricercaUnificata.test.js`](../tests/ricercaUnificata.test.js), [`peopleIndex.test.js`](../tests/peopleIndex.test.js), [`tier2Index.test.js`](../tests/tier2Index.test.js).
- **Anime, Doppiaggi & Poster**: [`animeModule.test.js`](../tests/animeModule.test.js), [`itaAnnotations.test.js`](../tests/itaAnnotations.test.js), [`drenaCodaPoster.test.js`](../tests/drenaCodaPoster.test.js), [`gcPosterCache.test.js`](../tests/gcPosterCache.test.js), [`erdbBuilder.test.js`](../tests/erdbBuilder.test.js).

### Test di guardia sui confini dei moduli

Queste suite verificano invarianti architetturali e di proprietà (non solo il comportamento di singole funzioni):

| Suite | Confine / Invariante che difende |
|---|---|
| [`proprietaDocumenti.test.js`](../tests/proprietaDocumenti.test.js) | `UserAccount` importabile solo da `src/configurazione/`; allowlist esplicita per `AddonConfig.profiles[]`; nessuna lettura diretta di `process.env.*_API_KEY` fuori da `src/configurazione/`. |
| [`clientDomainGuard.test.js`](../tests/clientDomainGuard.test.js) | Nessuna rotta infrastrutturale proibita (`/api/tmdb`, `/api/sync`, `/api/profiles`, ecc.) e nessun `?userId=` in `frontend/src/`. |
| [`domainSurface.test.js`](../tests/domainSurface.test.js) | Contratto delle rotte di dominio (`{ error: { code, message } }`), sessione obbligatoria, protezione anti-IDOR. |
| [`porteIndiceAndClients.test.js`](../tests/porteIndiceAndClients.test.js) | Superficie pubblica delle porte `src/indice/` e `src/clients/` (`queryRaw`, `parquetStats` senza path interni, `graphClient`). |
| [`posterNameConcordance.test.js`](../tests/posterNameConcordance.test.js) | **App e dump offline costruiscono lo stesso nome poster** (`urlPosterComposto` vs `scripts/erdb-builder/build.js`). |
| [`posterVolumeContract.test.js`](../tests/posterVolumeContract.test.js) · [`posterRottaArchitettura.test.js`](../tests/posterRottaArchitettura.test.js) · [`moduloPoster.test.js`](../tests/moduloPoster.test.js) | Contratto `versioni.json`, rotta `/erdb-poster/*` (trampolino 302, on-miss, ricomposizione dopo riavvio) e superficie di `src/posters/`. |
| [`test_contratto_servizio.py`](../tests/test_contratto_servizio.py) · [`test_graph_pipeline.py`](../tests/test_graph_pipeline.py) | Contratto HTTP `graph:7862` sulle rotte vive (`/health`, `/scaffali`, `/vicini`, 400 e 404 su socket; `/health` con una soglia di latenza larga, non da certificato) ed equivalenza `camminata.ppr`. |
| [`userLibraryDedup.test.js`](../tests/userLibraryDedup.test.js) · [`libraryIdentityDuplicatesTicket19.test.js`](../tests/libraryIdentityDuplicatesTicket19.test.js) | Deduplica libreria prima del sync e astensione `AMBIGUOUS_TYPE` sul tipo ambiguo. |

**Altre suite di invarianti (tornata 06/10/2026)**:

| Suite | Invariante che difende |
|---|---|
| `libraryPosterRefresh.test.js` · `librarySyncPosterRefresh.test.js` | Riallineamento copertina al sync, risoluzione annidamenti e idempotenza. |
| `libraryWatchedService.test.js` · `libraryWatchedEndpoint.test.js` | Anteprima ed esecuzione contano la stessa cosa; tombstone con `_mtime` fresco. |
| `libraryReorder.test.js` | Il riordino scrive `libraryOrder` senza toccare `_ctime`/`_mtime` e senza push a Stremio. |
| `heroAnimeFavoredSeam.test.js` | Le quattro leve anime dei hero (quota attesa ≥ 80% in pagina 1). |
| `ticket14TitlePolicy.test.js` | Policy `IT → EN → JA` in ingestione e lettura dei parquet vecchi senza le colonne nuove. |

### La suite di contratto `diag.recommender.*`

Due file con prefisso `diag.recommender.` ([tests/](../tests)) sopravvivono dalla diagnosi statica del 20/09/2026 (gli altri sono stati rimossi con il vecchio motore DNA e le strategie ibride):

| File | Invariante che fissa |
|---|---|
| `diag.recommender.h5.pagination.test.js` | `skip=0` e `skip=20` restituiscono insiemi di ID **disgiunti** sulle pipeline multi-query: le pagine non si ripetono e non si saltano. |
| `diag.recommender.h8.determinism.test.js` | Due chiamate a `getKeywordsForNodes` sullo stesso nodo (>30 keyword) restituiscono lo stesso set. |

Esecuzione: `npx jest tests/diag.recommender`.

---

## 2. Strumenti QA, Audit e Preflight (`scripts/qa/`)

La cartella [`scripts/qa/`](../scripts/qa) raccoglie gli strumenti attivi di validazione (10 file JS + `README.md` + `profiles.spec.json`; i risultati delle run finiscono sotto `.scratch/`, dove `runs/`, `*.parquet`, `*.db` sono esclusi da [`.gitignore:143-149`](../.gitignore#L143-L149) e [`222-225`](../.gitignore#L222-L225)):

| Strumento | Invocazione | Cosa fa e dove scrive |
|---|---|---|
| [`preflight-deploy.js`](../scripts/qa/preflight-deploy.js) | `node scripts/qa/preflight-deploy.js` | Guardiano pre-deploy: verifica compose, volume anime, unicità writer `tmdb-daemon`, unit poster e `connectMongo` (esce `1` su fallimento). |
| [`catalog-audit.js`](../scripts/qa/catalog-audit.js) | `node scripts/qa/catalog-audit.js [--gate]` | Audit offline su Parquet via DuckDB (qualità, overlap J@40, drift). Output in `.scratch/motore-raccomandazioni/runs/audit/<data>/`. |
| [`top50-dump.js`](../scripts/qa/top50-dump.js) | `node scripts/qa/top50-dump.js [--out <dir>] [--audit <json>] [--limit 50]` | Estrae la top-N dei preset tramite `DuckDbProvider` per QC manuale; scrive in `.scratch/qc-cataloghi/runs/`. |
| [`check-lessico.js`](../scripts/qa/check-lessico.js) | `node scripts/qa/check-lessico.js [--cerca <parola>]` | Verifica che ogni keyword di `src/ricerca/lessico_it.js` esista in `catalog.duckdb`. |
| [`simulate.js`](../scripts/qa/simulate.js) | `node scripts/qa/simulate.js <profiles\|fetch\|review\|compare\|teardown>` | Harness end-to-end su profili sintetici `sim_*` (usa [`profiles.spec.json`](../scripts/qa/profiles.spec.json) e i 5 moduli in `scripts/qa/lib/`: `atlas.js`, `common.js`, `compare.js`, `fetch.js`, `review.js`). Dettagli in [`scripts/qa/README.md`](../scripts/qa/README.md); output in `.scratch/simulazione-profili/runs/`. |

*(Gli script rimossi `test_relevance_all_presets.js`, `analyze_presets.js` e le vecchie sonde `probe-ticket-*.py`/`.js` non esistono più dal 28/11/2026; l'ispezione cache avviene via `GET /api/admin/metrics`, `GET /api/admin/ingestion-status` e `POST /api/admin/system/flush`.)*

---

## 3. Script Attivi in `scripts/` e Artefatti Generati

Oltre a `scripts/qa/`, in [`scripts/`](../scripts) sono attivi **11 script** (8 nella radice, 3 in `scripts/erdb-builder/`). In base al tipo di artefatto prodotto e alle regole di [`.gitignore`](../.gitignore):

### A. Generatori di artefatti **versionati** in git
- [`build-sorelle-affini.js`](../scripts/build-sorelle-affini.js) (`node scripts/build-sorelle-affini.js [--prova]`): legge `catalog.duckdb` e [`src/data/hierarchical_graph.json`](../src/data/hierarchical_graph.json) (prodotto a sua volta da [`services/keyword-graph/build_graph.py`](../services/keyword-graph/build_graph.py)) per scrivere **`src/data/sorelle-affini.json`**, file tracciato in git e caricato a runtime dalla ricerca.

### B. Pipeline dati, daemon e backfill (artefatti **non versionati**: `*.parquet`, `*.jsonl`, `.cache/`)
- [`convert_to_parquet.js`](../scripts/convert_to_parquet.js) (`node scripts/convert_to_parquet.js [--data-dir <dir>] [--type movies|tv|all]`): converte `master_*.jsonl` (+ `promoted_*.jsonl` + `ita_annotations.jsonl`) nei file `movies.parquet` e `tv.parquet` (Apache Parquet ZSTD). Invocato dal container `tmdb-daemon`.
- [`build-people-index.js`](../scripts/build-people-index.js) (`node scripts/build-people-index.js [--data-dir <dir>] [--db <file>]`): costruisce l'indice SQLite FTS5 `people.db` dai parquet (invocabile anche a mano; il daemon chiama `buildPeopleIndex()` direttamente).
- [`push-diff-in-coda.js`](../scripts/push-diff-in-coda.js) (`node scripts/push-diff-in-coda.js [--file <path>] [--dry-run] [--attesa-redis <ms>]`): legge `ita_annotations.diff.json` e spinge gli eventi di cambio doppiaggio in [`src/posters/codaEventi.js`](../src/posters/codaEventi.js). Invocato da `ops/yaca-doppiaggi.sh`; idempotente via `HSETNX`, esce `0` su file assente e `1` su perdita eventi.
- [`seed_learned_names.js`](../scripts/seed_learned_names.js) (`node scripts/seed_learned_names.js [--dry-run] [--attesa-redis <ms>]`): popola la tabella `learned_names` dai dettagli TMDB già presenti in Redis (`tmdb_details_raw:{full:,}v2:*`).
- [`backfill-airing-anime.js`](../scripts/backfill-airing-anime.js) (`node scripts/backfill-airing-anime.js [--ids=...] [--from-file=...] [--all] [--dry-run]`): inserisce in `master_*.jsonl` + `.parquet` i titoli simulcast di `anime_airing_state` sotto la soglia `< 10` voti.
- [`backfill-cjk-titles.js`](../scripts/backfill-cjk-titles.js) (`node scripts/backfill-cjk-titles.js [--visible-only|--all] [--dry-run]`): backfill dei titoli con caratteri CJK secondo la policy `IT → EN → JA` (esporta anche `findCompromisedIds`, usato nei test del daemon).
- [`backfill-runtime-ignoto.js`](../scripts/backfill-runtime-ignoto.js) (`node scripts/backfill-runtime-ignoto.js [--secco|--dry-run] [--limite N]`): rilegge da TMDB i film con `runtime = 0` e li aggiorna a `null` o durata reale tramite `TmdbDumpStore.upsert` (eseguito il 28/11/2026 sui 653 film pre-fix).

### C. Builder poster ERDB offline (`scripts/erdb-builder/`, artefatti **non versionati**)
- [`scripts/erdb-builder/dump-list.js`](../scripts/erdb-builder/dump-list.js) (`node scripts/erdb-builder/dump-list.js --parquet /data/tmdb --out titoli.jsonl`): genera la lista JSONL film/serie dai parquet.
- [`scripts/erdb-builder/dump-list-anime.js`](../scripts/erdb-builder/dump-list-anime.js) (`node scripts/erdb-builder/dump-list-anime.js --fribb fribb-mini.json --out anime.jsonl`): genera la lista JSONL Kitsu per gli anime.
- [`scripts/erdb-builder/build.js`](../scripts/erdb-builder/build.js) (`node scripts/erdb-builder/build.js --list <file> --base <url> --out <dir>`): wrapper CLI verso [`src/posters/erdb/build.js`](../src/posters/erdb/build.js); produce i JPEG composti, `versioni.json`, `sorgenti.json` e `report.json`. (I file `.jsonl` di ingresso sono esclusi da `*.jsonl` in `.gitignore`.)

### Perché la libreria ha avuto documenti senza `itemId` (e cosa ne è stato fatto)

Lo script di migrazione una tantum è stato rimosso dopo essere stato applicato; la regola che ha
lasciato, invece, vale ancora.

Misurato sulla libreria di produzione il **20/09/2026** (368 item): **169 documenti legacy** senza `itemId` (la loro chiave è `_id`) e **70 titoli presenti due volte**. La causa è una sola: il sync fa upsert con filtro `{ addonUuid, itemId }`, quindi per un titolo che esiste **solo** come documento legacy il filtro non trova nulla e **crea un secondo documento**. Lo stesso difetto spiega perché l'indice unico `{ addonUuid, itemId }` dichiarato nel modello non era mai entrato in funzione: non può essere creato finché esistono più documenti con `itemId` nullo per lo stesso `addonUuid`.

Le quattro regole che tengono la libreria sane, e che vale la pena non reintrodurre:

1. **Il dedup gira prima di tutto** che tocca la libreria — prima di ogni sync (Stremio e Trakt) e prima della conversione: `deduplicateUserLibrary(addonUuid)` ([LibrarySyncService.js](../src/library/ingestion/LibrarySyncService.js)) assegna `itemId = _id` ai legacy e cancella i duplicati tenendo il documento più ricco (ordine `removed` asc, `mapped` desc, `_mtime` desc: senza `removed` in testa si rischierebbe di tenere un item che l'utente ha rimosso). Passa dalla collection grezza, non dal modello: i `_id` legacy sono stringhe e mongoose le casterebbe a ObjectId, scrivendo **in silenzio** nel nulla.
2. **Un indice unico che non si può creare non deve fermare l'avvio**: `ensureIndexesSafe()` ([UserLibraryItem.js:46-52](../src/library/models/UserLibraryItem.js#L46-L52)) tenta `init()` e, se fallisce, avvisa e prosegue. Il server parte anche con la libreria sporca.
3. **Una copertina buona non si sovrascrive con `null`**: `preserveExistingPosters` ([LibrarySyncService.js:102-140](../src/library/ingestion/LibrarySyncService.js#L102-L140)) agisce sulle ops già costruite e, quando la risoluzione non ha prodotto nulla, ripristina la copertina già in archivio. Verificato il 20/09/2026: gli URL salvati **caricavano tutti** (host per host: 200/206), quindi il placeholder non nasce da URL morti — nasce da una perdita di copertina nel percorso di scrittura.
4. **La copertina si risolve dalla fonte più economica**: [posterResolver.js](../src/posters/posterResolver.js) prova copertina già presente → `tmdbId` ricavato dall'`itemId` o dalla mappa IMDb→TMDB (senza rete) → parquet locale → API TMDB.

Contratto: [userLibraryDedup.test.js](../tests/userLibraryDedup.test.js). Finché il dedup non è stato eseguito sui dati reali, l'indice unico non esiste e il rischio duplicati è ancora aperto.

---

## 4. Ambiente locale: worktree, dipendenze condivise e giunzioni

Su questa macchina le dipendenze del backend **non** sono installate dentro il repo: stanno in una cartella condivisa, e il repo e i worktree ci puntano con **giunzioni** NTFS.

```
C:\Users\gabri\APP\.yaca-nm\node_modules   <- le dipendenze vere (~441 pacchetti)
C:\Users\gabri\APP\YACA\node_modules       -> junction alla cartella sopra
<worktree>\node_modules                     -> junction a YACA\node_modules   (catena a due livelli)
<worktree>\.cache                           -> junction a YACA\.cache
```

Il frontend è diverso: `frontend/node_modules` è un **install vero** (~400 pacchetti), non una giunzione.

### La regola

**Prima di qualunque cancellazione ricorsiva** (`rmdir /s`, `Remove-Item -Recurse`, `git worktree remove`) togli la giunzione **e verifica che sia sparita**:

```bash
fsutil reparsepoint delete "C:\percorso\del\worktree\node_modules"
cmd //c "dir /AL C:\percorso\del\worktree"     # non deve piu' stampare JUNCTION
```

`fsutil reparsepoint delete` rimuove **il collegamento**, non il bersaglio: è l'unico comando sicuro. `rmdir`, `Remove-Item -Recurse` e `git worktree remove` **seguono** la giunzione e cancellano la cartella condivisa.

**Non silenziare mai l'output di `fsutil`** (`>/dev/null`): è così che il 04/10/2026 il comando è fallito in silenzio e il passo successivo ha svuotato `.yaca-nm/node_modules`, `YACA/node_modules` e `frontend/node_modules` in un colpo solo — la quarta volta. La regola che conta non è il comando: è **verificare ogni passo distruttivo prima di fare il successivo**.

### Nota per chi usa Git Bash

`ls` e `find` di Git Bash **non attraversano** le giunzioni: una cartella piena può sembrare vuota. Per vedere la verità: `cmd //c "dir /AL <cartella>"`.

### La procedura che funziona per rimuovere un worktree (imparata male, il 04/10/2026)

Rimuovere un worktree ha distrutto le dipendenze condivise **tre volte in un pomeriggio**. Questa è la sequenza che non lo fa, e i motivi per cui le altre non funzionano.

**1. Le giunzioni sono in più punti.** Non solo `<worktree>/node_modules`: ogni worktree ne ha una anche in `frontend/node_modules`, e i worktree dei servizi possono averne nelle loro cartelle. Vanno cercate **tutte**.

**2. Il test va fatto senza silenziare, e deve accettare qualsiasi reparse point.**

```bash
cd /c/Users/gabri/APP/.YACA.worktrees/<worktree>
cmd //c "dir /AL"            # in RELATIVO: nessun percorso da escapare
cmd //c "dir /AL" | grep -icE "junction|symlink"
```

Due trappole che mi hanno morso: `fsutil reparsepoint query` **silenziato** (`>/dev/null 2>&1`) non dice niente quando fallisce, e un test che cerca il tag `0xa0000003` **non vede i symlink** (tag diverso) — e un symlink si cancella esattamente come una giunzione. Il segnale giusto è: **il comando riesce = è un reparse point**, qualunque sia il tag.

**3. I percorsi Windows assoluti passati da bash non si scrivono a mano.** Ogni `\` in più o in meno cambia il risultato **in silenzio** (mi è successo quattro volte in un'ora: `C:\\Users` vs `C:\Users`, e `printf` che legge `\U` come escape unicode). E `dir C:/Users/...` legge `/Users` come una **opzione** e restituisce il vuoto. Per questo: **percorsi relativi**, entrando nella cartella.

**4. Il collegamento si toglie con `rmdir`, senza `/s`.**

```bash
cd <worktree> && cmd //c "rmdir node_modules"   # toglie il LINK
```

Senza `/s` `rmdir` toglie il collegamento e **rifiuta** di cancellare una cartella vera non vuota: la sicurezza sta nel comando, non nell'attenzione di chi lo lancia.

**5. Il cancello, prima e dopo ogni rimozione.**

```bash
ls /c/Users/gabri/APP/.yaca-nm/node_modules | wc -l        # atteso 441
ls /c/Users/gabri/APP/YACA/frontend/node_modules | wc -l   # atteso ~302
```

È l'unica verifica che non mente, ed è quella che ha fermato il danno tre volte su tre.

**6. `npm ci` svuota prima di installare.** Se fallisce a metà, le dipendenze stanno **peggio** di prima (oggi: 441 → 335 → 5 → 0, un gradino per tentativo). Il blocco tipico è un **file in uso**: oggi era `duckdb.node`, tenuto da un `node.exe` che eseguiva uno script in `%TEMP%` lasciato da uno slave. Prima di ripristinare, controlla chi lo tiene e **uccidilo per PID** (mai per nome immagine), poi `npm ci`.

```bash
# chi tiene un file, per processo (senza filtrare per nome nella propria riga di comando)
powershell.exe -NoProfile -Command "Get-Process -Name node | ForEach-Object { \$p=\$_; try { \$m=\$p.Modules | Where-Object { \$_.FileName -like '*duckdb*' }; if (\$m) { 'PID ' + \$p.Id } } catch {} }"
```

**7. Le cartelle degli slave restano occupate.** Dopo la rimozione della giunzione, `rm -rf` risponde *"Device or resource busy"*: non è un processo node, è il **pannello del terminale** dello slave che ha quella cartella come directory corrente. Non si liberano finché la sessione non chiude — e le toglie il teardown della sessione. A quel punto la rimozione è sicura, perché le giunzioni non ci sono più.

### Se le dipendenze spariscono

```bash
# backend: la cartella condivisa non ha un package.json proprio, va copiato
cp YACA/package.json YACA/package-lock.json .yaca-nm/
cd .yaca-nm && npm ci --no-audit --no-fund        # ~40 s, 441 voci

# frontend: install vero
cd YACA/frontend && npm ci --no-audit --no-fund   # ~20 s, ~300 voci
```

Dopo il ripristino, `npx jest tests/helpers.test.js` deve dare **10/10**: se dice `Cannot find module`, la copia non è finita.
