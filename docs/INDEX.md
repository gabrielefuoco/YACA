# Indice Generale della Documentazione (YACA)

Benvenuto nella documentazione tecnica di **YACA (Yet Another Catalog Addon)**. Questo indice offre la mappa completa dei moduli del sistema, collega tutti i documenti di approfondimento presenti in `docs/` e censisce le variabili d'ambiente e gli artefatti effettivamente letti dal codice. È destinato a chi sviluppa, revisiona o gestisce l'applicazione.

---

## 🏛️ Architettura Generale di YACA

YACA è un addon Stremio stateful costruito attorno a moduli con confini espliciti e porte canoniche:

- **Applicazione Express & SPA (`index.js`, `src/api/`, `frontend/out/`)**: server Node.js (`PORT` default `7000` in [`index.js:58`](../index.js#L58), `7860` in Docker/Compose) che serve le rotte Stremio, la superficie di dominio (`/api/auth/*`, `/api/profilo/*`, `/api/configurazione/*`, `/api/ricerca`) e l'export statico Next.js compilato nello stadio `frontend-build` del [`Dockerfile`](../Dockerfile#L18-L28).
- **Stremio Protocol & Serving (`src/stremio/`)**: manifest dinamico (`1.4.0`), `catalogHandler`, `CatalogRouter`, `metaHandler` (`meta_v2`), `badges` (episodi + `ITA`), `hybridServing`, `shelvesResolver`, `idratazione`, `reconciler`, `collection` e provider (`AiDiscoveryProvider`, `AiringStateProvider`, `TraktProvider`, `WatchlistProvider`).
- **Tipo Catalogo & Preset (`src/catalog/`)**: modello dichiarativo unico (`definition.js`), **20** definizioni hero di sistema (`registry.js`), **254** preset curati (`presets.js` + `presets/*.js`), validazione (`validation.js` × `capabilities.js`), `catalogSorting.js`, `catalogKind.js`, `kidsModeFilters.js`, `itaAnnotations.js`, `contentId.js`, `previewContract.js`.
- **Indice Analitico & DSL (`src/indice/`)**: database locale DuckDB (`catalog.duckdb` da Parquet ZSTD), `people.db`, SQLite FTS5 Tier 2 (`tier2.js`), promozione Tier 2 → Tier 1, DSL `filters.js` (`F`/`S`), `compiler.js`, `duckDbProvider.js`, `candidati.js` e `HierarchicalGraph.js`.
- **Ricerca Deterministica (`src/ricerca/`)**: parser deterministico senza LLM (`pianificatore.js` a 16 operatori), risolutori (`risolutori.js`, `lessico_it.js`, `semiTitoli.js`, `generi.js`, `eta.js`), `compilatore.js` (inclusi i vicini via `POST /vicini`), `ricercaUnificata.js` (Tier 1 + Tier 2 FTS5 + `learnedNames.js`), `door.js` e il registro delle 6 fonti (`registry.js`).
- **Motore Grafo delle Raccomandazioni (`services/graph/`, Python `:7862`)**: servizio HTTP persistente (`GET /health`, `POST /scaffali`, `POST /vicini`) che serve il grafo **V46** di default (con artefatti **V45** pronti per rollback) caricando `transizione-pota16.npz`, `vicini-top100.npz`, `assi-canone.npz`, tassonomia TF-IDF e blacklist bambini.
- **Modulo Pool (`src/pool/`)**: porta unica `getHeroPool` ([`src/pool/index.js`](../src/pool/index.js)), composizione dei candidati (`composer.js`), espansione dei semi fuori canone via sidecar `collocati.json` (`semiNuovi.js`) e decadimento delle impressioni (`impressioni.js`).
- **Modulo Libreria (`src/library/`)**: possiede i fatti oggettivi dell'utente sui tre modelli (`WatchHistory`, `UserLibraryItem`, `UserLibraryOrder`), la porta di lettura (`semiDi`, `leggiWatchlist`, `storiaDi`, `identity.js`) e l'ingestione con macchina a stati a 5 stati (`QUEUED`, `CONVERTED`, `PARKED`, `EXCLUDED_REMOVED`, `EXCLUDED_DUPLICATE`).
- **Modulo Profilo (`src/profile/`)**: contesto unico a tre chiavi (`contestoDi`), **profili-persone** (più profili per account, di tipo `generale | anime | bambini`, con anagrafica: crea, rinomina, cambia tipo, elimina, attiva — [`src/profile/anagrafica.js`](../src/profile/anagrafica.js)), leve derivate dal tipo (`src/profile/tipo.js`), Esplora (`cataloghiEsplora.js`), `ProfileUiState`, impressioni (`impressions.js`), staleness (`profileStaleness.js`) e `ProfileBuilder`/`ProfileScorer`. Il vecchio modello a cinque modalità con `MODI_ABILITATI` **non esiste più** (ticket 01–06 della mappa `cura-e-api`).
- **Modulo Cura e API dell'agente (`src/cura/`, `src/api/agent/`)**: la cura (istruzioni dell'agente sulla home), la compilazione sincrona, l'istantanea viva con i titoli dentro, le rotte `/api/agent/v1` con token proprietario e Bearer (`AGENT_API=on`). Regole e contratto in [CURA_AND_AGENT_API.md](CURA_AND_AGENT_API.md).
- **Modulo Configurazione (`src/configurazione/`)**: proprietario esclusivo di [`UserAccount`](../src/models/UserAccount.js) via `door.js`, credenziali/stato Trakt e risoluzione pura delle chiavi (`chiaveEffettiva`, `chiaveGlobale`) con motivi di degrado espliciti.
- **Modulo Anime (`src/anime/`)**: porta unica [`src/anime/index.js`](../src/anime/index.js) con store a tre stati `'si' | 'non-lo-so' | 'no'` su `anime-mappings.json` (`mapping.js`), identità `_isAnime` (`identita.js`), policy (`politica.js`) e simulcast `anime_airing_state` (`airing.js`).
- **Modulo Poster (`src/posters/`) & Client/Cache/Infra (`src/clients/`, `src/cache/`, `src/infra/`, `src/db/`, `src/models/`)**: serving e rendering on-miss `/erdb-poster/:file` con ERDB, coda eventi Redis (`codaEventi.js`), drenatore (`drenaCodaPoster.js`) e GC (`gcPosterCache.js`); adattatori TMDB, Trakt, `idMapping`, `graphClient`; caching L1/L2 (`CacheManager`, Redis) senza SWR; modelli Mongoose unificati in [`src/models/`](../src/models/) (salvo i modelli di dominio dentro `src/library/models/` e `src/profile/models/`) e connessione DB in [`src/db/`](../src/db/).

> [!IMPORTANT]
> **Regola dei Moduli e Confini (Ticket 26, 28 & Ticket 36, mappa `confini`)**: i consumatori passano dalle porte canoniche dei moduli (`src/configurazione/`, `src/library/`, `src/indice/`, `src/posters/`, `src/pool/`, `src/ricerca/`, `src/profile/`, `src/anime/`, `src/clients/`, `src/cache/`) senza reintrodurre shim intermedi. Tutte le entità Mongoose condivise risiedono in `src/models/` (mentre `src/library/models/` e `src/profile/models/` restano incapsulati nei rispettivi domini) e `src/db/` gestisce solo l'infrastruttura di connessione.

### Mappa Architetturale

```mermaid
graph TD
    Stremio["Client Stremio"] <-->|Manifest / Catalog / Meta| App["Backend YACA (index.js + src/api/, :7860)"]
    Utente["Utente (SPA Next.js export in frontend/out)"] <-->|Cookie JWT yaca_session / API dominio| App

    App --> StremioMod["src/stremio/ (Manifest, Handler, Router, Meta, Badges)"]
    StremioMod --> CatalogMod["src/catalog/ (Tipo, 254 Preset, 20 Hero, Validazione)"]
    StremioMod --> RicercaMod["src/ricerca/ (Parser 16 op., Registry 6 fonti, Tier 2)"]
    StremioMod --> PoolMod["src/pool/ (getHeroPool, righeDelGrafo, semiNuovi)"]

    RicercaMod --> IndiceMod["src/indice/ (DuckDB, FTS5 Tier 2, people.db, DSL)"]
    PoolMod --> IndiceMod
    CatalogMod --> IndiceMod

    PoolMod -->|POST /scaffali & GET /health| GraphSvc["Servizio Grafo Python (services/graph/, :7862)"]
    RicercaMod -->|POST /vicini| GraphSvc
    GraphSvc <--> GraphVol[("Volume /srv/yaca/services/graph/data :ro (V46)")]

    PoolMod -->|semiDi| LibMod["src/library/ (Fatti, Watchlist, Ingestione)"]
    StremioMod --> LibMod
    StremioMod --> ProfMod["src/profile/ (contestoDi, profili-persone, Esplora, Impressioni)"]
    App --> CuraMod["src/cura/ + src/api/agent/ (cura, compilazione, istantanea, /api/agent/v1)"]
    CuraMod --> GraphSvc
    CuraMod --> ProfMod
    ProfMod --> ConfMod["src/configurazione/ (UserAccount, Chiavi, Trakt)"]
    App --> ConfMod

    StremioMod --> AnimeMod["src/anime/ (Mapping Kitsu, _isAnime, Simulcast)"]
    StremioMod --> PosterMod["src/posters/ (/erdb-poster, codaEventi, Drenatore, GC)"]
    StremioMod --> CacheMod["src/cache/ (CacheManager L1 LRU + L2 Redis)"]
    App --> ClientsMod["src/clients/ (TMDB, Trakt, idMapping, graphClient)"]

    LibMod <--> Mongo[("MongoDB Atlas")]
    ProfMod <--> Mongo
    ConfMod <--> Mongo
    CacheMod <--> Redis[("Redis L2")]
    PosterMod <--> Redis
    PosterMod <--> ERDB["ERDB locale"]
    ClientsMod <--> TMDB["TMDB & Trakt API"]

    Daemon["services/tmdb-daemon/"] -->|Staging + Swap atomico| IndiceMod
    AnimeSrc["services/anime-source/"] -->|anime-mappings.json + Mongo| AnimeMod
    Doppiaggi["services/doppiaggi-source/ (systemd)"] -->|ita_annotations.jsonl + diff| PosterMod
```

---

## 🗺️ Mappa dei Documenti

Tutti i documenti presenti in `docs/`, raggruppati per area:

### 1. 🚀 Deployment e Operazioni
* **[DEPLOYMENT_HOME_SERVER.md](DEPLOYMENT_HOME_SERVER.md)**
  * *Descrizione*: Runbook completo per il deploy in self-hosting su Home Server (`mate`) con 6 container Docker Compose, immagini GHCR (`yaca`, `yaca-graph`, `yaca-anime-source`), esportazione statica del frontend dentro l'immagine, esposizione via Tailscale Funnel, 7 timer systemd in `ops/` e backup verso R2.
* **[TIMER_DOPPIAGGI.md](TIMER_DOPPIAGGI.md)**
  * *Descrizione*: Funzionamento, installazione e verifica del timer systemd `yaca-doppiaggi` (`services/doppiaggi-source`) per lo scraping di 87 pagine indice di *Il Mondo dei Doppiatori*, fusione con `anime_airing_state`, scrittura atomica di `ita_annotations.jsonl` e invio diff in coda poster.
* **[TIMER_POSTER.md](TIMER_POSTER.md)**
  * *Descrizione*: Architettura dei due timer systemd dedicati ai poster (`yaca-poster-eventi` e `yaca-poster-gc`), coda eventi Redis `codaEventi.js`, drenatore on-miss verso ERDB, contratto del volume `yaca_erdb_cache` e Garbage Collector.

### 2. 🌐 Motore Grafo delle Raccomandazioni & Modulo Pool
* **[ENGINE.md](ENGINE.md)**
  * *Descrizione*: Come e perché funziona il motore di raccomandazione: canone fisso a 76.497 titoli, ricetta RRF a 14 canali (`V45.lock.json`), convivenza tra base congelata V45 e grafo servito V46, studente denso e collocatore offline (`collocati.json`), potatura top-16 e parametri di segnale/diffusione.
* **[RECOMMENDATION_GRAPH.md](RECOMMENDATION_GRAPH.md)**
  * *Descrizione*: Architettura runtime del servizio Python `services/graph/` (`:7862`), contratto HTTP v2 (`GET /health`, `POST /scaffali`, `POST /vicini`), integrazione in Node (`graphClient.js`, `shelvesResolver.js`, `src/pool/`), degrado e trappole pagate.
* **[ALGORITHMS.md](ALGORITHMS.md)**
  * *Descrizione*: Pipeline di composizione del modulo Pool (`src/pool/`: `getHeroPool`, `assignHeroPools`, `righeDelGrafo`, `espandiSemi`, `applicaDecadimento`), stato di ritiro del vecchio stack (`dnaEngine`, `globalDfCache`, `HERO_STRATEGIES`, strategie storiche), scorer VSM superstite (`ProfileScorer`) e consenso multi-lista (`resultMerger`).

### 3. 📚 Dominio Libreria, Profilo & Identità
* **[LIBRARY_MODULE.md](LIBRARY_MODULE.md)**
  * *Descrizione*: Architettura del dominio Libreria (`src/library/`): separazione «la libreria fornisce fatti, il profilo deduce», porta di lettura (`semiDi`, `leggiWatchlist`, `storiaDi`, `identity.js`), 3 modelli isolati (`WatchHistory`, `UserLibraryItem`, `UserLibraryOrder`), contesto a tre chiavi, write path unificato e macchina a stati a 5 stati.
* **[PROFILE_AND_IDENTITY.md](PROFILE_AND_IDENTITY.md)**
  * *Descrizione*: Architettura dei domini Profilo (`src/profile/`) e Configurazione (`src/configurazione/`): proprietà esclusiva di `UserAccount` e test statici (`proprietaDocumenti.test.js`), contesto `contestoDi`, **profili-persone** (più profili per account, tipi `generale | anime | bambini`, anagrafica e leve derivate dal tipo), Esplora (`cataloghiEsplora.js`), risoluzione pura delle chiavi (`chiaveEffettiva`/`chiaveGlobale`), staleness e impressioni. Il modello a cinque modalità (`MODI_ABILITATI`) è marcato **superato** nel documento.
* **[CURA_AND_AGENT_API.md](CURA_AND_AGENT_API.md)**
  * *Descrizione*: Riferimento completo della mappa `cura-e-api` (ticket 01–23): quickstart `curl` e variabili (`AGENT_API=on`, `GRAPH_SERVICE_URL`), modello cura / compilazione / istantanea e profili-persone, tutte le rotte `/api/agent/v1` (incluse `/explain` e `/neighbors`), forma estesa di `/state`, lista chiusa delle 10 operazioni e macro, comportamento in Stremio, limiti dichiarati, errori, contratto del motore (`gruppi` su `POST /scaffali` e `POST /spiegazione`) e cosa resta fuori perimetro.

### 4. 🦆 Motore Dati, Ricerca & Frontend
* **[DUCKDB_ARCHITECTURE.md](DUCKDB_ARCHITECTURE.md)**
  * *Descrizione*: Architettura SQL-first del Modulo Indice (`src/indice/`): database persistente DuckDB su Parquet ZSTD, concorrenza e swap atomico col `tmdb-daemon`, contratto della DSL `F`/`S`, compilatore parametrizzato, indice `people.db` e SQLite FTS5 Tier 2.
* **[AI_ENGINE.md](AI_ENGINE.md)**
  * *Descrizione*: La ricerca deterministica senza LLM in `src/ricerca/`: parser a 16 operatori, regole sintattiche, risolutori (lessico italiano `lessico_it.js`, `sorelle-affini.json`, `people.db`, `semiTitoli`, `watch_providers_it`), compilatore verso DuckDB / `POST /vicini`, ricerca unificata Tier 1 + Tier 2 e cataloghi scritti in sintassi.
* **[FRONTEND.md](FRONTEND.md)**
  * *Descrizione*: Architettura della SPA Next.js 16 + React 19 + Tailwind v4 (`frontend/src/`), export statico servito da Express, regola «il client nomina solo il dominio» (`api.ts`), sessione cookie `yaca_session` (nota sullo stato reale del CSRF non attivo lato server), profili e cursori, creator, libreria touch e comportamenti di degrado. La sezione sulle cinque modalità è **superata** (i profili sono persone, con tipo).

### 5. 🔀 Cataloghi, Preset & Protocollo Stremio
* **[CATALOG_LOGIC.md](CATALOG_LOGIC.md)**
  * *Descrizione*: Ciclo di vita di una richiesta `/catalog` in `catalogHandler` e `CatalogRouter`, registro unico delle 6 fonti, ricerca unificata Tier 1/Tier 2, filtro `onlyIta` / `SORT_ITA` pre-`LIMIT`, boundary `_isAnime`, Kids Mode fail-closed, paginazione a monte, caching L2 Redis senza SWR e badge post-cache `ITA`.
* **[STREMIO_INTERNALS.md](STREMIO_INTERNALS.md)**
  * *Descrizione*: Contratto HTTP verso Stremio: manifest dinamico (`1.4.0`), regola dei tre selettori inline, riconciliazione all'avvio, tetto 8 KB, grammatica degli ID tipizzati (`tmdb:tv:`, `tt`, `kitsu:`), schede serie e cache `meta_v2`, paginazione `20` vs `100`, tabella dei degradi `200` e regole sulla libreria utente.
* **[KITSU_MAPPING.md](KITSU_MAPPING.md)**
  * *Descrizione*: Confini del modulo Anime (`src/anime/`), store a tre stati (`'si' | 'non-lo-so' | 'no'`) da `anime-mappings.json`, euristica TMDB e marcatore `_isAnime`, tabella DuckDB `anime_mappings`, filtro `F.animeOf`, consensus voting episodico su Kitsu, poster ERDB Kitsu e dismissione di `src/clients/kitsu.js`.
* **[EPISODE_BADGES.md](EPISODE_BADGES.md)**
  * *Descrizione*: Generazione dei badge episodio/stagione (`getEpisodeBadgeText`, `tlBadge`) e disponibilità italiana (`ITA`), `BADGE_CATALOG_VERSION = 24`, serving statico e on-miss `/erdb-poster/:file`, coda Redis, drenatore, GC e simulcast `anime_airing_state`.
* **[PRESETS.md](PRESETS.md)**
  * *Descrizione*: Sistema dei **254** preset curati e **20** hero di sistema (`defineCatalog`), distribuzione per tipo/provider/categoria, traduzione SQL-first (`buildPresetFromFilters`), validazione (`validation.js` × `capabilities.js`), contratto dell'anteprima (`previewContract.js`), `catalogSorting.js` e rimozione di `profileTemplates`.
* **[PRESETS_DATE.md](PRESETS_DATE.md)**
  * *Descrizione*: Analisi dei **7** preset giornalieri (più `preset_top_current_year` annuale), costruzione giornaliera in `getPresets()`, ingresso delle date nella `WHERE` SQL e in `canonicalCatalogDefinition()`, e TTL dedicato di 36 ore (`DAILY_WINDOW_CATALOG_IDS`).

### 6. 🔄 Integrazioni Esterne
* **[INTEGRATIONS.md](INTEGRATIONS.md)**
  * *Descrizione*: Integrazione OAuth Device Code Flow con **Trakt.tv** (`/api/auth/trakt/*`), protezione single-use dei token (`smartTraktRefresh`, doppio lock DB/RAM, classificazione errori), heartbeat, sync bidirezionale Stremio ↔ Trakt ↔ `WatchHistory` (`ProfileBuilder`), e 9 cataloghi `TraktProvider`.

### 7. 🧪 Testing, Utility, Storico & Pianificazione
* **[TESTING_UTILITIES.md](TESTING_UTILITIES.md)**
  * *Descrizione*: Inventario delle **263** suite di test su Jest (`225`), Pytest (`3 + 8`) e `node:test` (`13 + 10 + 4`), guardie statiche di confine (`proprietaDocumenti`, `clientDomainGuard`, `domainSurface`, `porteIndiceAndClients`, `posterNameConcordance`), script QA (`scripts/qa/`) e script amministrativi attivi.
* **[storico-script.md](storico-script.md)**
  * *Descrizione*: Registro storico dei 19 script rimossi da `scripts/` (Ticket 06, 17/10/2026) con data, scopo e SHA di recupero (`git show <sha>:<path>`).
* **[CHANGELOG.md](CHANGELOG.md)**
  * *Descrizione*: Cronologia degli interventi e delle modifiche architetturali di YACA.
* **`docs/todo/`** — Spec di backlog e note di progettazione non ancora eseguite (per evitare di scambiare idee future per codice attivo):
  * [1_stremio_manifest_size_limit.md](todo/1_stremio_manifest_size_limit.md) · [2_dynamic_topos_catalogs.md](todo/2_dynamic_topos_catalogs.md) · [3_kids_filter_and_nsfw.md](todo/3_kids_filter_and_nsfw.md) ([extracted_nsfw_keywords.json](todo/extracted_nsfw_keywords.json)) · [4_tmdb_dump_riavvii_e_backup.md](todo/4_tmdb_dump_riavvii_e_backup.md) · [5_modalita_solo_ita.md](todo/5_modalita_solo_ita.md) · [6_ricerca_titoli_alternativi.md](todo/6_ricerca_titoli_alternativi.md) · [7_colonna_titoli_alternativi.md](todo/7_colonna_titoli_alternativi.md) · [8_seed_cronologia_decadimento.md](todo/8_seed_cronologia_decadimento.md) · [9_assi_del_profilo.md](todo/9_assi_del_profilo.md).

---

## 🔑 Tabella delle Variabili d'Ambiente Utilizzate

Elenco completo delle variabili lette dal codice applicativo (`src/`, `index.js`, verificato con `rg "process\.env"`), più le variabili infrastrutturali usate dal compose/servizi.

### Applicazione Node.js (`src/` e `index.js`)

| **Variabile** | **Obbligatoria** | **Dove viene letta e ruolo** |
|---|---|---|
| `MONGODB_URI` | **Sì** | [`src/db/connection.js:39`](../src/db/connection.js#L39), [`src/infra/mongoConnect.js:43`](../src/infra/mongoConnect.js#L43) — connessione a MongoDB. |
| `TMDB_API_KEY` | **Sì*** | [`src/configurazione/chiavi.js:66,113`](../src/configurazione/chiavi.js#L66) (unico punto ammesso in `src/`): fallback globale per metadati TMDB. Se assente sul server, può essere fornita per account/richiesta. |
| `REDIS_URL` | No | [`src/cache/redisClient.js:19`](../src/cache/redisClient.js#L19) — URL Redis per cache L2 e coda eventi poster (default `redis://127.0.0.1:6379`, in Compose `redis://redis:6379`). |
| `JWT_SECRET` | No (consigliata) | [`src/api/auth/index.js:55`](../src/api/auth/index.js#L55) — firma JWT sessione `yaca_session` (senza valore, genera segreto casuale per processo). |
| `ADMIN_PASS` | No | [`src/api/middleware/adminAuth.js:2`](../src/api/middleware/adminAuth.js#L2) — protezione endpoint `/api/admin/*`. |
| `HOST_URL` | **Sì** (in prod) | [`index.js:225`](../index.js#L225), [`src/infra/helpers.js:92`](../src/infra/helpers.js#L92), [`src/stremio/collection.js:50`](../src/stremio/collection.js#L50), [`src/stremio/reconciler.js:83`](../src/stremio/reconciler.js#L83), [`WatchlistProvider.js:239`](../src/stremio/providers/WatchlistProvider.js#L239), [`LibrarySyncService.js:248,292`](../src/library/ingestion/LibrarySyncService.js#L248) — URL pubblico dell'addon per manifest e poster. |
| `BASE_URL` | No | [`src/api/profilo.js:350,559`](../src/api/profilo.js#L350), [`LibraryConverterService.js:230`](../src/library/ingestion/LibraryConverterService.js#L230) — fallback locale per URL poster rispetto a `req` / `HOST_URL`. |
| `FRONTEND_URL` | No | [`src/api/stremio.js:261`](../src/api/stremio.js#L261) — destinazione del redirect 302 da `GET /:userHandle/configure`. |
| `PORT` | No | [`index.js:58`](../index.js#L58) — porta HTTP Express (default `7000`; impostata a `7860` in `Dockerfile` e `docker-compose.yml`). |
| `NODE_ENV` | No | [`src/cache/redisClient.js:6,37`](../src/cache/redisClient.js#L6), [`errorMiddleware.js:29`](../src/api/middleware/errorMiddleware.js#L29), [`impressions.js:63`](../src/profile/impressions.js#L63) — comportamento `production` / `development` / `test`. |
| `AGENT_API` | No | [`src/api/agent/index.js:37-39`](../src/api/agent/index.js#L37-L39), [`index.js:178`](../index.js#L178) — se `'on'`, monta le rotte `/api/agent/v1` (l'API dell'agente esterno, [CURA_AND_AGENT_API.md](CURA_AND_AGENT_API.md)); spento, ogni rotta risponde 404. |
| `GRAPH_SERVICE_URL` | No | [`src/clients/graphClient.js:19`](../src/clients/graphClient.js#L19) — URL servizio grafo Python (default `http://graph:7862`). |
| `TRAKT_CLIENT_ID` / `TRAKT_CLIENT_SECRET` | No | [`src/api/auth/index.js:328,360-361`](../src/api/auth/index.js#L328), [`src/api/stremio.js:42,61-62`](../src/api/stremio.js#L42), [`src/clients/trakt.js:21,45-46,277,471`](../src/clients/trakt.js#L21), [`src/library/traktFetchers.js:20,57`](../src/library/traktFetchers.js#L20) — OAuth Device Flow e cataloghi Trakt. |
| `CATALOG_PAGE_SIZE` | No | [`src/config.js:14`](../src/config.js#L14) — dimensione pagina cataloghi (default `20`). |
| `DISABLE_MANIFEST_RECONCILE` | No | [`index.js:231`](../index.js#L231) — se `'1'`, disattiva `reconcileManifests()` all'avvio. |
| `TMDB_DUMP_DIR` | No | [`src/indice/duckDbStore.js:18`](../src/indice/duckDbStore.js#L18), [`people.js:53`](../src/indice/people.js#L53), [`tier1Promotion.js:98`](../src/indice/tier1Promotion.js#L98), [`tier2.js:10`](../src/indice/tier2.js#L10), [`learnedNames.js:52`](../src/ricerca/learnedNames.js#L52), [`mapping.js:34`](../src/anime/mapping.js#L34), [`itaAnnotations.js:42`](../src/catalog/itaAnnotations.js#L42) — directory dei dump locali (default `/data/tmdb` o `.cache/tmdb`). |
| `DUCKDB_PATH` / `DUCKDB_STAGING_PATH` | No | [`src/indice/duckDbStore.js:27,38`](../src/indice/duckDbStore.js#L27) — path DB persistente (`:memory:` nei test) e staging. |
| `DUCKDB_CHECK_INTERVAL_MS` / `DUCKDB_LOCK_MAX_RETRIES` / `DUCKDB_LOCK_RETRY_DELAY_MS` | No | [`src/indice/duckDbStore.js:55,353-354`](../src/indice/duckDbStore.js#L55) — intervallo controllo inode (default `10000` ms) e retry lock (`3`, `2000` ms). |
| `PEOPLE_DB` / `LEARNED_NAMES_DB` | No | [`src/indice/people.js:59`](../src/indice/people.js#L59), [`src/ricerca/learnedNames.js:59`](../src/ricerca/learnedNames.js#L59) — override path DB SQLite persone e nomi italiani appresi. |
| `ANIME_MAPPING_DIR` / `ANIME_MAPPING_PATH` / `ANIME_MAPPINGS_PATH` | No | [`src/anime/mapping.js:33,40-41`](../src/anime/mapping.js#L33) — directory o path esplicito di `anime-mappings.json` (in Compose `/data/anime-source/anime-mappings.json`). |
| `ITA_ANNOTATIONS_DIR` / `ITA_ANNOTATIONS_PATH` | No | [`src/catalog/itaAnnotations.js:41,48`](../src/catalog/itaAnnotations.js#L41) — directory o file esplicito di `ita_annotations.jsonl`. |
| `ERDB_LOCAL_BASE` / `ERDB_CACHE_DIR` | No | [`src/api/staticPosters.js:9,195`](../src/api/staticPosters.js#L9), [`src/posters/drenaCodaPoster.js:25`](../src/posters/drenaCodaPoster.js#L25), [`gcPosterCache.js:126`](../src/posters/gcPosterCache.js#L126), [`posterIndex.js:35`](../src/posters/posterIndex.js#L35), [`sorgenti.js:11,93`](../src/posters/sorgenti.js#L11) — base URL ERDB locale e cartella cache `/data/erdb-cache`. |
| `ERDB_CONFIG` | No (legacy) | [`index.js:193`](../index.js#L193), [`src/api/configurazione.js:352`](../src/api/configurazione.js#L352), [`src/api/profilo.js:84`](../src/api/profilo.js#L84) — esposta solo come booleano `hasGlobalErdb` nelle risposte preset/profilo. |
| `YACA_COLLOCATI_PATH` | No | [`src/pool/semiNuovi.js:30`](../src/pool/semiNuovi.js#L30) — override path del sidecar `collocati.json`. |
| `RICERCA_ESPANSIONE` / `RICERCA_ESPANSIONE_MAX` / `RICERCA_GRAFO_TIMEOUT_MS` | No | [`src/ricerca/risolutori.js:39-40`](../src/ricerca/risolutori.js#L39), [`src/ricerca/compilatore.js:160`](../src/ricerca/compilatore.js#L160) — controllo espansione keyword (default `1` / `4`) e timeout `POST /vicini` (default `4000` ms). |
| `TMDB_CAP_LIMIT` / `TMDB_CAP_WINDOW_MS` | No | [`src/clients/tmdbBudget.js:115-117`](../src/clients/tmdbBudget.js#L115) — cap opzionale chiamate TMDB per finestra (disabilitato se `TMDB_CAP_LIMIT` assente). |
| `SYSTEM_LOG` | No | [`src/infra/logger.js:5`](../src/infra/logger.js#L5) — se `'mongo'`, scrive i log su `SystemLog`. |

### Compose e Servizi (`docker-compose.yml` / `services/graph`)

- **Tag immagini Compose**: `YACA_TAG`, `GRAPH_TAG`, `ANIME_SOURCE_TAG` ([`docker-compose.yml:23,79,108,135`](../docker-compose.yml#L23)).
- **Servizio Grafo (`yaca-graph`)**: `YACA_TRANSIZIONE_PATH`, `YACA_VICINI_PATH`, `ASSI_CANONE_PATH`, `KW_TFIDF_DIR` ([`docker-compose.yml:85-88`](../docker-compose.yml#L85)), più i fallback legacy `V45_TRANSIZIONE_PATH` / `V45_VICINI_PATH` in [`services/graph/servizio.py:104-109`](../services/graph/servizio.py#L104).

> [!NOTE]
> Le variabili `MISTRAL_API_KEY`, `CORS_ALLOWED_ORIGINS`, `TORRENTIO_URL`, `PROXY_ADDON_URL`, `R2_ACCOUNT_ID`/`R2_ACCESS_KEY_ID`/`R2_SECRET_ACCESS_KEY`/`R2_BUCKET` e `GRAPH_URL` **non sono lette** dal codice in `src/` né da `index.js`.

---

## 📦 Artefatti di Produzione e Stato

- **Artefatti del Grafo (`services/graph/data/`)**: non tracciati in git, montati read-only sul `mate` da `/srv/yaca/services/graph/data`. Il runtime serve **V46** (`v46-transizione/transizione-pota16.npz`, `v46-vicini100/vicini-top100.npz`, `assi-canone.npz`, `kw-tfidf/`, `keyword-bambini/blacklist.json`), mantenendo `v45-*` su disco per rollback; il sidecar `collocatore/collocati.json` è montato `:ro` dentro `yaca-app` ([`docker-compose.yml:55`](../docker-compose.yml#L55)).
- **[`src/data/hierarchical_graph.json`](../src/data/hierarchical_graph.json)** (~1,0 MB) e **[`src/data/sorelle-affini.json`](../src/data/sorelle-affini.json)**: artefatti versionati nei sorgenti (`src/data/`), letti rispettivamente da [`src/indice/HierarchicalGraph.js`](../src/indice/HierarchicalGraph.js) (+ `services/graph/upstream/spazi-trakt.py`) e da [`src/ricerca/risolutori.js`](../src/ricerca/risolutori.js). Il vecchio `src/data/bolle.json` non esiste più nel repository.
- **`.scratch/`**: cartella delle mappe di lavoro e dei ticket, **tracciata e versionata in git** dal 06/10/2026 per conservare misure, diagnosi e decisioni storiche ([`.scratch/README.md`](../.scratch/README.md)).

---

## Come si mantengono questi documenti

Le **mappe di lavoro** stanno in `.scratch/<mappa>/` (una mappa + i suoi ticket) e viaggiano nel clone git con misure, vicoli ciechi e decisioni storiche. Quando una mappa si chiude, nei documenti di `docs/` confluiscono soltanto:
- le **regole** che valgono ancora (formati, contratti, convenzioni);
- le **misure** datate che motivano una scelta;
- i **vincoli** scoperti per forza (le trappole già pagate).

**Il codice vince sempre**: la mappa è la storia del *perché*, mentre `docs/` descrive il codice **com'è adesso**. Le decisioni superate si marcano con data, ticket e motivo (`> **Superata il <data>** dal ticket <N> della mappa <nome>: <perché>.`) invece di lasciare affermazioni stantie senza avviso, e ogni riferimento `file:riga` va verificato sul sorgente corrente prima di chiudere una revisione.
