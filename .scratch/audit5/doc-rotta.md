# Audit 5 — Riferimenti rotti nella documentazione

Verifica eseguita su tutti i file Markdown in `docs/` (inclusa `docs/todo/`), `README.md` e `README.it.md`, confrontando ogni percorso (`../src/...`, `src/...`, `services/...`, `scripts/...`, `ops/...`, `frontend/...`, `tests/...`) contro il filesystem e ogni rotta HTTP (`/api/...`, `POST /raccomanda`) contro `index.js`, `src/` e `services/graph/servizio.py`.

## Riferimenti corretti o rimossi

| doc:line | reference | was | became |
|---|---|---|---|
| `README.md:21` | `Mistral key` | Natural-language router requiring a Mistral key | Deterministic syntax parser (`src/ricerca/`), no Mistral key |
| `README.md:61` | `POST /raccomanda` | `POST /raccomanda` serving metrics row (removed 26/11/2026) | Replaced with `POST /vicini` (`0.02 ms` 1 seed / `0.8 ms` 3 seeds) |
| `README.md:80,93` | `1024 MB` (`tmdb-daemon`) | `tmdb-daemon · 1024 MB` | `2048 MB` (aligned with `docker-compose.yml`) |
| `README.md:183` | `MISTRAL_API_KEY` | Env var table row | Deleted row (removed from codebase) |
| `README.md:190` | `CORS_ALLOWED_ORIGINS` | Env var table row | Deleted row (unread in `index.js`/`src/`) |
| `README.it.md:21` | `chiave Mistral` | Router linguaggio naturale con chiave Mistral | Parser deterministico della sintassi |
| `README.it.md:61` | `POST /raccomanda` | Riga `POST /raccomanda` (rimossa 26/11/2026) | Sostituita con `POST /vicini` (`0,02 ms` / `0,8 ms`) |
| `README.it.md:80,93` | `1024 MB` (`tmdb-daemon`) | `tmdb-daemon · 1024 MB` | `2048 MB` |
| `README.it.md:183` | `MISTRAL_API_KEY` | Riga tabella env | Riga eliminata |
| `README.it.md:190` | `CORS_ALLOWED_ORIGINS` | Riga tabella env | Riga eliminata |
| `docs/AI_ENGINE.md:23-26` | `../src/engines/hybrid/catalogStrategies.js` | `[!NOTE]` su *True Blend*/*Smart AND*/*Top Genres* e `catalogStrategies.js` (rimossi) | Blocco eliminato |
| `docs/ALGORITHMS.md:8-12` | `src/profile/dnaEngine.js`, `src/engines/hybrid/scoringEngine.js`, `src/engines/hybrid/catalogStrategies.js` | Link ai moduli eliminati (`41c3e36e`, `b795bff7`, `37a5b55b`) | Sostituiti con `src/profile/vectorElements.js`, `src/pool/index.js`, `src/pool/composer.js`, `src/pool/impressioni.js`, `src/profile/impressions.js` |
| `docs/ALGORITHMS.md:25-62` | `src/profile/dnaEngine.js`, `src/db/duckDbStore.js:361`, `/api/profiles/:id/dna`, `tests/dnaScalesInvariant.test.js` | Sezione §1 sul calcolo DNA, `globalDfCache`, endpoint DNA e formule `V_static`/`V_active`/`computeFinalDNA` | Sostituiti con nota sulla rimozione (09/11/2026), `ProfileScorer.js`, `sanitizeDnaVector` (`src/indice/keywordIds.js`), `ProfileBuilder.js` e `src/library/seeds.js` |
| `docs/ALGORITHMS.md:70` | `scoringEngine.js`, `catalogStrategies.js#L791` | Nota su dove vive la pipeline Two-Tier | Aggiornata a `ProfileScorer.js` (`src/indice/candidati.js`) e `src/profile/vectorElements.js` |
| `docs/ALGORITHMS.md:88` | `catalogStrategies.js#L239-L277` (`finalizeHeroQualityCandidates`) | Taglio per strategia | Nota sulla rimozione di `catalogStrategies.js` e uso dei limiti per percorso |
| `docs/ALGORITHMS.md:112` | `../tests/diag.recommender.h1.lightMeta.test.js` | Link al test rimosso (`9f9efa6f`) | Frase eliminata |
| `docs/ALGORITHMS.md:152-156` | `dataFetchers.js#L384-L389` (`calculateImpressionPenalty`) | Vecchia formula lineare e modulo eliminato (`40425472`) | Sostituiti con `leggiImpressioniRecenti` (`src/profile/impressions.js`) e `applicaDecadimento` (`src/pool/impressioni.js`, `0.85^D`) |
| `docs/ALGORITHMS.md:190` | `catalogStrategies.js#L239-L277` | Refill hero via `finalizeHeroQualityCandidates()` | Sostituito con nota su `src/pool/index.js` + `services/graph/` |
| `docs/ALGORITHMS.md:221-222` | `hybridRecommendations.js#L73-L84,#L156-L172` | Disgiunzione hero e schema cache v6/v2 | Aggiornati a `src/pool/index.js#L248-L282` (`HERO_CACHE_SCHEMA_VERSION = 8`, `v17`) e `src/stremio/hybridServing.js` |
| `docs/ALGORITHMS.md:229` | `hybridRecommendations.js#L183,#L392-L396` | Trappola fallback in cache | Aggiornata a `src/pool/index.js` (`graphCallFailed` TTL 60s), `src/pool/composer.js` e `src/stremio/hybridServing.js` |
| `docs/ALGORITHMS.md:231` | `../src/engines/keywords/HierarchicalGraph.js#L195-L199` | Vecchio path di `HierarchicalGraph.js` | Aggiornato a `../src/indice/HierarchicalGraph.js#L188-L237` |
| `docs/ALGORITHMS.md:263` | `catalogStrategies.js#L1269-L1273` | Moltiplicatore anime sulle strategie | Aggiornato a `../src/profile/ProfileScorer.js#L257-L285` |
| `docs/ALGORITHMS.md:280-281` | `catalogStrategies.js#L686-L691,#L58` | Quattro innesti anime sulle vecchie strategie | Sostituiti con `src/pool/index.js` e `ProfileScorer.js#L433-L541` |
| `docs/CATALOG_LOGIC.md:37` | `../src/handlers/catalogHandler.js` | Vecchio path handler (`d48627a2`) | `../src/stremio/catalogHandler.js` |
| `docs/CATALOG_LOGIC.md:81` | `scripts/qa/verifyTypeSelectors.js` | Comando CLI di verifica su script rimosso (`87b8c67b`) | Sostituito con `npx jest tests/catalogKindAndSelectors.test.js` |
| `docs/CATALOG_LOGIC.md:144` | `src/data/animeAiringState.js` | Vecchio path lettore airing (`48fa30a4`) | `../src/anime/airing.js` |
| `docs/DEPLOYMENT_HOME_SERVER.md:12,18` | `MISTRAL_API_KEY` | Checklist segreti e warning | Rimossa `MISTRAL_API_KEY` |
| `docs/DEPLOYMENT_HOME_SERVER.md:102-115` | `services/graph/uscite.py`, `services/graph/data/uscite-collocate.npz` | Costruttore offline V10 rimosso (`9e6085b2`/`5c3a2d28`) | Sostituito con `services/graph/runtime/prepara.py` e `services/graph/assi.py` |
| `docs/DUCKDB_ARCHITECTURE.md:86` | `scripts/qa/measure-cjk-titles.js` | Riferimento a script QA rimosso (`87b8c67b`) | Rimossa la parentesi sullo script |
| `docs/EPISODE_BADGES.md:143` | `src/data/animeAiringState.js` | Vecchio path lettore airing | `src/anime/airing.js` |
| `docs/FRONTEND.md:33-42,87,94-96,150-197` | `ProfileManager.tsx`, `DnaAndAiPanel.tsx`, `DnaBarChart.tsx`, `manualDNA`, `/api/stremio-addon-update`, `/api/profiles/:id/analytics` | Diagramma, hook e sezioni su UI DNA/profili/ispettore rimossi (`0dd14538`, `41c3e36e`) | Aggiornati ai pannelli reali (`ActiveCatalogsPanel.tsx`, `ExplorePanel.tsx`, `CreatorPanel.tsx`, `UserLibraryPanel.tsx`, `CatalogLivePreview.tsx`), `useModoCatalogs.ts`, rotte `/api/profilo/*`, `/api/configurazione/*`, `/api/ricerca` e sezioni su modalità, cursori e creator |
| `docs/INDEX.md:19` | `src/erdb/` (e elenco shim `src/cache/`, `src/db/`) | Esempi vecchi percorsi shim | Sostituito con «percorsi storici rimossi» |
| `docs/INDEX.md:107` | `DnaBarChart.tsx` | Descrizione `FRONTEND.md` | Sostituita con modalità, cataloghi, creator e libreria |
| `docs/INDEX.md:152,160` | `MISTRAL_API_KEY`, `CORS_ALLOWED_ORIGINS` | Righe tabella variabili d'ambiente | Righe eliminate |
| `docs/INDEX.md:156` | `src/pool/graphClient.js` | Vecchio path `graphClient.js` | `src/clients/graphClient.js` |
| `docs/INDEX.md:171` | `src/data/bolle.json` | Nota «verrà eliminato nel Ticket 09» | Voce eliminata (file già rimosso) |
| `docs/INTEGRATIONS.md:14` | `../src/utils/stremioAddon.js` | Vecchio path (`e30376c4`) | `../src/stremio/collection.js` |
| `docs/INTEGRATIONS.md:106` | `../src/engines/hybridRecommendations.js` | Vecchio path (`8cd522a1`) | `../src/stremio/hybridServing.js` |
| `docs/KITSU_MAPPING.md:45` | `src/handlers/metaHandler.js` | Vecchio path (`da471723`) | `src/stremio/meta.js` |
| `docs/LIBRARY_MODULE.md:25` | `../src/library/context.js#L23` | Shim rimosso (`d52f3739`) | `../src/library/index.js#L55` (delega a `../src/profile/context.js`) |
| `docs/LIBRARY_MODULE.md:121` | `src/cache/posterDaEvento.js` | Vecchio path (`d52f3739`) | `src/posters/posterDaEvento.js` |
| `docs/PRESETS_DATE.md:190,209` | `src/handlers/catalogHandler.js:138-164`, `:445-447` | Vecchi path e righe | `src/catalog/catalogDefinition.js:11-33,86-140` e `src/stremio/catalogHandler.js:116-129` |
| `docs/RECOMMENDATION_GRAPH.md:39` | `services/graph/motore.py`, `bubbles.py` | Moduli V10 archiviati/rimossi nel diagramma | `services/graph/runtime/engine.py`, `interessi.py`, `camminata.py` |
| `docs/RECOMMENDATION_GRAPH.md:161,205` | `graphClient.raccomanda` | Metodo rimosso col v1 | `graphClient.scaffali` |
| `docs/RECOMMENDATION_GRAPH.md:230-231` | `/api/dashboard`, `/api/dashboard/save`, `/api/mondi` | Rotte di bozza mai esposte | Rotte effettive `/api/profilo/*`, `/api/configurazione/*`, `/api/ricerca`, `/api/auth/*` |
| `docs/RECOMMENDATION_GRAPH.md:247` | `./src/catalog/registry` | Path senza estensione `.js` | `./src/catalog/registry.js` |
| `docs/RECOMMENDATION_GRAPH.md:258,259` | `/api/mondi`, `/api/bolle` | Rotte rimosse (`e791091d`) | Frasi sulle rotte morte eliminate |
| `docs/STREMIO_INTERNALS.md:72` | `../src/handlers/metaHandler.js` | Vecchio path | `../src/stremio/meta.js` |
| `docs/STREMIO_INTERNALS.md:105` | `../src/utils/stremioAddon.js#L124` | Vecchio path | `../src/stremio/collection.js#L121` |
| `docs/STREMIO_INTERNALS.md:131` | `stremio.js#L365`..`:341` (400 su handle ignoto) | Numeri di riga e 400 superati | Aggiornato al comportamento reale in `../src/api/stremio.js` (200 con root manifest / payload vuoti) |
| `docs/TESTING_UTILITIES.md:39-70` | `dnaExtractor.test.js`, `catalogStrategies.test.js`, `dnaCharacterization.test.js`, `dnaEngineExtraction.test.js`, `dnaScalesInvariant.test.js`, `diag.recommender.{h1,h2,h6,h9,h11}` | Suite di test rimosse | Voci rimosse; restano `h5.pagination` e `h8.determinism` |
| `docs/TESTING_UTILITIES.md:96` | `src/cache/codaEventi.js` | Vecchio path | `src/posters/codaEventi.js` |
| `docs/TIMER_DOPPIAGGI.md:128` | `src/cache/codaEventi.js` | Vecchio path | `src/posters/codaEventi.js` |
| `docs/TIMER_POSTER.md:11` | `src/cache/codaEventi.js` | Vecchio path | `src/posters/codaEventi.js` |
| `docs/todo/4_tmdb_dump_riavvii_e_backup.md:8` | `src/utils/tmdbDumpDaemon.js:54-58` | Vecchio path | `services/tmdb-daemon/tmdbDumpDaemon.js:171` |
| `docs/todo/7_colonna_titoli_alternativi.md:44` | `src/utils/tmdbDumpDaemon.js` | Vecchio path | `services/tmdb-daemon/tmdbDumpDaemon.js` |
| `docs/todo/8_seed_cronologia_decadimento.md:9` | `src/engines/hybrid/catalogStrategies.js:82` | Vecchio path di `SEED_SIGNAL_LIMITS` | `src/library/seeds.js:14` |

## Riferimenti lasciati intenzionalmente e motivo

- `docs/storico-script.md:8-28` (`scripts/*.js`, 20 occorrenze): è l'inventario storico esplicito degli script rimossi con il relativo SHA di recupero (`git show <sha>:<path>`); riscriverli annullerebbe lo scopo del file.
- `docs/CHANGELOG.md:34,62` (`src/profile/dnaEngine.js`, `scripts/fetch_catalogs.js`): voci datate di changelog (`[Ottobre 2026]` e `[Luglio 2026]`) lasciate come registro storico del momento in cui furono introdotte.
- Note storiche di rimozione esplicita in documenti vivi:
  - `docs/DUCKDB_ARCHITECTURE.md:34,69,97` (`src/db/queryBuilder.js`, `scripts/sync_entities.js`, `src/utils/legacyTmdbAdapter.js`) — già dichiarati rimossi nel testo.
  - `docs/KITSU_MAPPING.md:89` (`src/clients/kitsu.js`) — sezione §4 già marcata obsoleta e file dichiarato rimosso.
  - `docs/LIBRARY_MODULE.md:20` (`src/models/WatchHistory.js`, `src/db/models/UserLibraryItem.js`, `src/utils/libraryIdentity.js`) — già dichiarati eliminati nel Ticket 16.
  - `docs/PRESETS.md:65,68,71` (`scripts/sync_entities.js`, `src/data/entities.json`) — sezione §2 già marcata «script non più nel repo».
  - `docs/RECOMMENDATION_GRAPH.md:230` (`/api/tmdb/*`, `/api/sync/*`, `/api/clear-cache`) — citati solo come chiamate già dismesse dal client.
- Riferimenti esterni o sintassi shell:
  - `docs/STREMIO_INTERNALS.md:91,105` (`stremio-core/src/constants.rs`, `stremio-addon-sdk/src/builder.js`, `/api/addonCollectionSet`) — percorsi e API esterne dell'ecosistema Stremio, non file del repo YACA.
  - `docs/todo/4_tmdb_dump_riavvii_e_backup.md:27` (`ops/yaca-backup.{service,timer}`) — brace expansion bash per due file reali (`ops/yaca-backup.service` e `ops/yaca-backup.timer`).
