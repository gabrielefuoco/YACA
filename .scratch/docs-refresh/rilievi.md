# Rilievi raccolti dagli slave di stesura

Cose che gli slave hanno visto ma **non** potevano correggere (fuori dal loro perimetro: codice, `README`,
documenti di un altro slave). I due revisori leggono questo file e lo usano come lista di sospetti da
verificare. Un rilievo non è una verità: va confermato sul codice prima di finire in un documento.

## Da `docs-frontend` (01/12/2026)

| # | Rilievo | Chi lo verifica |
|---|---|---|
| F1 | `docs/INDEX.md:107` cita una «protezione CSRF»: nel backend non esiste alcun `yaca_csrf` né la validazione di `X-CSRF-Token`. **Confermato dal master**: `grep -rn "csrf" src/ index.js` → nessun risultato. | `docs-review-1` (possiede `INDEX.md`) |
| F2 | `index.js:181,184` e `src/api/stremio.js:41-90` montano ancora rotte legacy (`/api/tmdb/*`, `/api/validate-tmdb-key`, `/api/presets`, `/trakt/device/*`): se sono raggiungibili, vanno documentate o dichiarate morte. | `docs-review-2` (verifica + segnala) |
| F3 | `frontend/src/lib/api.ts:106` chiama `/api/auth/guest`, che non esiste lato backend. | codice → `STALE_TROVATI` |
| F4 | `frontend/src/app/page.tsx:161` confronta `err.message === "Unauthorized"` ma `sessione.js` restituisce «Sessione assente o scaduta.» | codice → `STALE_TROVATI` |
| F5 | 16 occorrenze di `text-[10px]`/`text-[11px]` in 6 file UI, e doppio scrittore dello slider in `DashboardPage.tsx`/`SettingsPage.tsx`. | codice → `STALE_TROVATI` |

## Verificati dal master (non fidarsi: sono già confermati sul codice)

| # | Rilievo | Chi lo verifica |
|---|---|---|
| M1 | `docs/INDEX.md:21` (`DNA vettoriale` contestuale) e `:47` (nodo `DnaEngine` nella Mermaid) descrivono un motore **rimosso il 09/11/2026**. `docs/AI_ENGINE.md:5` lo dichiara già superato. | `docs-review-1` |
| M2 | **RISOLTO** da `docs-catalog` (verificato dal master). `docs/CATALOG_LOGIC.md:72` e `:119`, `docs/PRESETS.md:142` citavano `yaca_search_ai` e `AiQueryNormalizer.js`: il catalogo **non esiste più** e `src/stremio/providers/AiQueryNormalizer.js` **non esiste** (in `src/` ne restano solo due commenti storici). Ora entrambi i documenti dichiarano la rimozione. `AiDiscoveryProvider.js` invece esiste ed è vivo. | — |
| M3 | `docs/INDEX.md:99` descrive `ALGORITHMS.md` con «Seed Stacking, True Blend, Hidden Gems», che `ALGORITHMS.md` stesso dichiara confinate o morte. | `docs-review-1` |
| M4 | `docs/INDEX.md` non elenca `docs/ENGINE.md` né `docs/PROFILE_AND_IDENTITY.md`, e non ha una voce per i moduli `src/profile/`, `src/models/`, `src/db/`, `src/infra/`, `src/anime/`, `src/posters/`. | `docs-review-1` |
| M5 | `docs/LIBRARY_MODULE.md` ora parla di **3 modelli** (`WatchHistory`, `UserLibraryItem`, `UserLibraryOrder`) e **5 stati** (`QUEUED`, `CONVERTED`, `PARKED`, `EXCLUDED_REMOVED`, `EXCLUDED_DUPLICATE`): confermati entrambi da `src/library/models/` e `conversionStateMachine.js`. Nessuna azione. | — |
| M6 | `docs/AI_ENGINE.md` censisce 16 operatori: confermati in `src/ricerca/pianificatore.js:43-67`. Mistral: `grep -rin mistral src/ index.js` → nessun risultato, la rimozione è completa. | — |
| M7 | **V45 vs V46.** `services/graph/V46.md` dice che dal **11/11/2026** il grafo servito è **V46**, che ricostruisce `RRFST` e `CREWPROP` (in V45 dipendevano da artefatti persi). Il runtime legge `data/v46-*` (`runtime/engine.py:159,222,230`, `runtime/prepara.py:11-13`), ma il lock congelato resta `recipes/V45.lock.json` e `README.md` parla di «build V45». `docs/ENGINE.md` descrive **V45** (studente addestrato su maestro V10). Va chiarito: cos'è servito, cos'è congelato, e quale documento dice quale. | `docs-graph`, poi `docs-review-2` |
| M8 | `docs/RECOMMENDATION_GRAPH.md` (§5.1-5.3, §6, §8) descrive `HERO_STRATEGIES`, 10 famiglie hero statiche, v15 e «bolle». `HERO_STRATEGIES` **non esiste** in `src/` (`grep -rn HERO_STRATEGIES src/` → zero). | `docs-graph` |
| M9 | `docs/ALGORITHMS.md` conferma come **morti**: `dnaEngine`, `globalDfCache` (09/11/2026), `seed_network`, `true_blend`, `hidden_gems` come catalogo hero (18/10/2026 — `src/pool/index.js:9` lo dichiara in testa al file). | — |
| M10 | Il contratto del servizio è **3 rotte** e non più: `GET /health`, `POST /scaffali` (v2), `POST /vicini` (v2). `POST /raccomanda` e l'alias `POST /` rimossi il 26/11/2026 (`services/graph/servizio.py:1-10`). | `docs-graph` |
| M11 | `docs/EPISODE_BADGES.md:58` parla di «8 hero», mentre il codice ne dichiara **20**. Verificare e allineare. | `docs-stremio` (ha il file), poi `docs-review-1` |
| M12 | `docs/INDEX.md:115` descrive `STREMIO_INTERNALS.md` come «*Hybrid Anime Mapping* con recupero flussi dual-query parallelo (Kitsu + IMDb)». Il pattern dual-query non risulta più in `src/stremio/hybridServing.js` (nessun riscontro) e `INDEX.md:21,47` sono le righe M1. La descrizione va riscritta insieme al resto della mappa. | `docs-review-1` |
| M13 | Nota di metodo: `docs-stremio` ha segnalato difetti in `docs/CATALOG_LOGIC.md` (jitter/SWR, `KITSU_ENDPOINT`, `TMDB_API_KEY` duplicata) **mentre `docs-catalog` lo stava riscrivendo**. Verificato dal master sul file nuovo: tutti e tre **non ci sono più**. Le sue righe citate erano quelle della versione vecchia. Un rilievo su un documento non tuo, letto in parallelo, può essere già vecchio: riverificare sempre sul file attuale. | `docs-review-1` (riverifica) |
| M14 | `ops/server.env.example`: manca `ERDB_LOCAL_BASE`; elenca `TORRENTIO_URL`, `PROXY_ADDON_URL`, `R2_*` che nessun file legge. `ops/yaca-doppiaggi.sh:7` commenta «79 pagine» invece di **87**. `src/posters/drenaCodaPoster.js:56` cita il servizio `yaca-drena` invece di `yaca-poster-eventi`. Sono difetti di **codice/ops**, non di documentazione: da correggere a parte. | fuori perimetro → segnalati all'utente |
| M15 | Misure di `docs-ops` verificate dal master: **6** container in `docker-compose.yml`; **87** pagine in `KNOWN_PAGES` (27+25+32+3); **263** suite = 225 Jest + 11 Pytest (3 in `tests/`, 8 in `services/graph/tests/`) + 27 `node:test`; **19/19** SHA storici presenti. Nessuna azione. | — |
