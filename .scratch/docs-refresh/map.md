# docs-refresh — riallineare `docs/` al codice

**Aperta**: 01/12/2026 · **Natura**: solo documentazione — **nessuna riga di codice**
**Origine**: la documentazione è ferma al 29/11/2026 (l'ultimo giro sistemò 45 riferimenti rotti), mentre
il 30/11 e l'01/12 hanno cambiato `src/api/`, `src/catalog/`, `src/stremio/`, `src/models/`, `src/profile/`,
`src/cache/`, `src/indice/`, `frontend/src/`, `scripts/` e `services/doppiaggi-source/`. Alcuni documenti
descrivono codice che non esiste più; altri non esistono affatto (il modulo Profilo non ha un documento).

## Destination

`docs/` che descrive **il codice com'è adesso**, con riferimenti `file:riga` verificati uno per uno, e con
il *perché* delle decisioni preso dai ticket di `.scratch/` — che restano il posto dove vive il racconto.

## Regole comuni

Stanno in [`COMMON.md`](COMMON.md) e valgono per ogni slave. Chi non le rispetta fa danno: la regola
unica è **si toccano solo file `.md` dentro `docs/`**.

## Ripartizione (8 slave di stesura + 2 di revisione)

| Slave | Documenti posseduti | Codice | Ticket |
|---|---|---|---|
| `docs-catalog` | `CATALOG_LOGIC.md`, `PRESETS.md`, `PRESETS_DATE.md` | `src/catalog/`, `src/cache/` | `netflix-microgeneri`, `qc-cataloghi`, confini 23/24/46/47 |
| `docs-stremio` | `STREMIO_INTERNALS.md`, `INTEGRATIONS.md`, `EPISODE_BADGES.md`, `KITSU_MAPPING.md` | `src/stremio/`, `src/api/`, `src/anime/`, `src/clients/` | `nuvio-native`, `media-ita`, confini 11/32/33/35/52/61 |
| `docs-library` | `LIBRARY_MODULE.md`, `PROFILE_AND_IDENTITY.md` (nuovo) | `src/library/`, `src/profile/`, `src/configurazione/`, `src/models/`, `src/db/` | `profili-e-identita`, `profilo-impostazioni`, `ingestione-hardening`, confini 14/15/16/21/26/36/49/51 |
| `docs-index` | `DUCKDB_ARCHITECTURE.md`, `AI_ENGINE.md` | `src/indice/`, `src/ricerca/` | `ricerca-senza-llm`, confini 19/22/38/42/48/53/54 |
| `docs-graph` | `RECOMMENDATION_GRAPH.md`, `ENGINE.md` | `services/graph/`, `services/graph_dense/`, `services/keyword-graph/`, `src/clients/graphClient.js` | `grafo-servibile`, `distillazione-grafo`, `eterogeneo`, `livello-latente`, `modulo`, `bolle-nitrile`, `coerenza`, `todo-grafo`, `mappa-pesata`, `ocean-prototipo`, `graph_dense-archive`, confini 01/07/08/09/13/18/31/58 |
| `docs-pool` | `ALGORITHMS.md` | `src/pool/`, `src/profile/ProfileScorer.js`, `src/infra/resultMerger.js` | `righe-vive`, `suggerimenti`, `uscire-dal-plateau`, `v45-raccomandazioni-yaca`, `ml-collaborativo`, `inserimento`, `pulizia-bolle`, `banco-casi`, `simulazione-profili`, confini 02/10/12/39/41/50/55 |
| `docs-frontend` | `FRONTEND.md` | `frontend/src/` | `frontend-verifica`, `frontend-responsive`, confini 03/17/27/56 |
| `docs-ops` | `DEPLOYMENT_HOME_SERVER.md`, `TIMER_DOPPIAGGI.md`, `TIMER_POSTER.md`, `TESTING_UTILITIES.md`, `storico-script.md` | `ops/`, `scripts/`, `tests/`, `services/anime-source/`, `services/doppiaggi-source/`, `services/tmdb-daemon/`, `src/posters/`, `src/infra/`, `Dockerfile`, `docker-compose.yml` | confini 05/06/20/25/29/30/34/57 |
| `docs-review-1` | revisione dell'emivita A + `INDEX.md` | — | `confini` (tutti), `audit2..6` |
| `docs-review-2` | revisione dell'emivita B + `CHANGELOG.md` | — | `confini` (tutti), `audit2..6`, `verifica-generale` |

## Fuori ambito

- `docs/todo/*` — sono ticket futuri, non documentazione dello stato attuale.
- `README.md` / `README.it.md` — si allineano a mano dopo, a valle della revisione.
- Qualsiasi file che non sia `.md`: il codice vince, e non si tocca.

## Esito (01/12/2026)

Dieci slave, tutti `exit 0`, nessun file di codice toccato.

- **21 documenti** riscritti o corretti + **1 nuovo** (`PROFILE_AND_IDENTITY.md`): 2.356 inserimenti,
  2.332 rimozioni.
- **1.563 link relativi** verificati dal master con uno script indipendente: **0 rotti, 0 anchor fuori
  range**. I revisori ne avevano dichiarati 1.560 (803 + 757): coincidono.
- **`INDEX.md` rifatto**: elenca tutti i 21 documenti (prima mancava `ENGINE.md`), la Mermaid copre i 22
  moduli reali (prima mancavano `src/profile/`, `src/models/`, `src/db/`, `src/anime/`, `src/posters/`,
  `src/infra/`), e la tabella delle variabili d'ambiente ora distingue ciò che il codice legge da ciò che
  è rimasto in `ops/server.env.example` come residuo (verificato variabile per variabile).
- **Il buco più grande, trovato a metà lavoro**: produzione serve **V46**, non V45 (dal 11/11/2026), con i
  file V45 su disco per rollback. Tre documenti dicevano V45; ora `ENGINE.md`,
  `RECOMMENDATION_GRAPH.md` e `ALGORITHMS.md` dicono lo stesso, e citano `docker-compose.yml:85-86` e
  `servizi.py:126-140`.

### Cosa resta aperto (fuori perimetro: è codice, non documentazione)

Sono in [`rilievi.md`](rilievi.md), colonna «fuori perimetro»: rotte legacy ancora montate
(`/api/tmdb/*`, `/api/presets`, `/trakt/device/*`), `frontend/src/lib/api.ts` che chiama
`/api/auth/guest` inesistente, il confronto su `"Unauthorized"` in `page.tsx:161`, `ops/server.env.example`
disallineato, `ops/yaca-doppiaggi.sh:7` che commenta 79 pagine invece di 87, `src/posters/drenaCodaPoster.js:56`
che nomina un servizio inesistente. `README.md` e `README.it.md` non sono stati toccati: sono fuori ambito
per scelta, e vanno allineati a mano dopo aver deciso cosa fare delle rotte legacy.

## Giro 2 — solo aggiunte vere (01/12/2026)

Tre slave (`deep-engine`, `deep-serving`, `deep-graph-ops`), tutti `exit 0`. Contratto diverso dal giro 1:
**nessuna frase senza prova**, registro obbligatorio in `aggiunte-<slave>.md`, vietato creare documenti,
diritto di non aggiungere.

- **58 fatti aggiunti** (20 + 22 + 16), ognuno con la sua riga di prova nei tre registri.
- `docs/` passa da 4.275 a **4.766 righe** (+491). Link relativi da 1.563 a **2.227, zero rotti**.
- Due documenti dichiarati **già completi e non toccati**: `PRESETS_DATE.md` e `storico-script.md`.

### Correzioni a quanto scritto sopra

- Nel resoconto del giro 1 avevo riportato «2.332 righe tolte»: è la colonna **rimozioni** del diff, che in
  una riscrittura conta anche le righe solo sostituite. Il saldo vero del giro 1 è **+223 righe**
  (4.052 → 4.275). L'unica riduzione sostanziale è `PRESETS_DATE.md` (−194), che era un report di ticket
  travestito da documento.

### Verificato dal master sul giro 2 (campione)

Indici `WatchHistory`; `BATCH_SIZE = 500`, `MAX_CONVERSION_ATTEMPTS = 3`; `selettoriEffettivi` che calcola
`isKidsMode` e **non lo restituisce**; `PREFISSO_COMPARATORE` che non accetta `=` mentre `COMPARATORE` sì;
`DUCKDB_SUPPORTED_FILTERS` = **47** voci (il documento le elenca tutte e 47 una per una: il «44» compariva
solo nel registro interno); **36** voci in `frontend/src/lib/api.ts`; **20** hero di sistema; **254**
preset, **155** film, **49** con `isAnime: true` (la 50ª occorrenza è un filtro dentro `queries[]`, non un
flag di preset); `MAX_SCAFFALI_SERVITI = 24`; `cap` di `/vicini` limitato a `min(cap, 200)`; corto-circuito
kids a `-9999`; formula bayesiana SQL `(vote_average×vote_count + 500×6.8)/(vote_count+500)`.

### Difetto di codice trovato e non corretto (fuori perimetro)

`services/graph/runtime/engine.py:159` dichiara nel docstring che `Engine.carica()` carica
`data/v46/v46-triangolo.npz`; la riga 171 carica `data/v45/v45-triangolo.npz`. Il runtime del servizio non
usa `carica()` ma `carica_transizione()` su `YACA_TRANSIZIONE_PATH` (V46): il docstring è stale, il
comportamento è coerente con quanto documentato.

## Giro 3 — i bug trovati, analisi e fix (01/12/2026)

`agy` ha esaurito i crediti (`RESOURCE_EXHAUSTED`, exit 3): i due slave sono girati su **`pi`**.

- **[`bug.md`](bug.md)** — 17 bug verificati dal master, con prove.
- **[`bug-analysis.md`](bug-analysis.md)** — 14 confermati, 1 falso positivo, 2 da decidere.
- **Fix** applicato per i gruppi A, C, D, E2, F; il gruppo **B (frontend)** escluso per scelta dell'utente.

### Quello che l'analisi ha corretto

1. **`pytest tests` raccoglieva zero test**, non 116: i 116 erano di `services/graph/tests/`, scandito
   perché `pytest.ini` non aveva `testpaths`. La cartella `tests/` Python, per la parte pytest, non
   eseguiva niente. Nessuna CI lo eseguiva (`.github/workflows/` ha solo i `deploy*.yml`), quindi tre
   `ImportError` sono sopravvissuti dal 27/11.
2. **I tre file rotti non erano una regressione**: le funzioni mancanti erano state rimosse *con la loro
   funzionalità* in `a4daf7a3` (contratto v1), `9e6085b2` (DAG archiviato), `5c3a2d28` (V10 fuori
   dall'immagine). A1 riscritto sulle rotte vive, A2 riparato, A3 cancellato.
3. **E1 è un falso positivo**: `isKidsMode` calcolato e non restituito è codice morto, e restituirlo
   romperebbe due `toEqual` in `tests/profileDoor.test.js`. Intoccato.
4. **E2 era peggio**: `voto = 8`, `voto =8`, `durata = 90` finivano in `numero_non_valido` — filtro
   buttato in silenzio, non errore visibile. Ora `=` è mappato su `[n, n]`, che l'indice sa esprimere.

### Verifica del master (non dei report)

- `py -m pytest tests -q` → **18 passed**; `py -m pytest -q` → **129 passed, 5 skipped**
- `npx jest tests/pianificatore.test.js tests/catalogTypeAndValidation.test.js tests/legacyRoutes.test.js`
  → **93 passed**
- **2 suite rosse nella suite intera** (`ingestionStatus.test.js`, `heroMovieDateRegression.test.js`):
  riverificate su HEAD pulito con `git diff`→`git checkout`→run→`git apply`, e **falliscono anche lì**.
  Preesistenti, non causate dal fix. Sono lente e dipendono dal disco (100 s per una).
- **2.221 link nei doc, 0 rotti** dopo aver corretto 4 riferimenti che il fix aveva reso morti
  (`src/api/tmdb.js` citato in `AI_ENGINE.md` e `PROFILE_AND_IDENTITY.md`; due intervalli di riga in
  `STREMIO_INTERNALS.md` oltre la fine del file).
- L'avviso Jest «worker failed to exit gracefully» sparisce con `-w 1`: è
  `tests/legacyRoutes.test.js` che carica l'app intera. Il suo `afterAll` ora chiude ioredis e DuckDB.
