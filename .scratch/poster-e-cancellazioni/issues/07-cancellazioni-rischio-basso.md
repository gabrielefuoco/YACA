Status: resolved
Type: task
Blocked by: —

# 07 — Cancellazioni a rischio basso (373 righe)

## Perché

Dall'audit [`../audit-cancellazioni.md`](../audit-cancellazioni.md): 24 voci che si possono
cancellare subito, ognuna con l'evidenza verificata (0 require, 0 chiamanti, `no-unused-vars`).
Nessuna riscrittura: solo cancellazioni e, dove serve, una riga di import in meno.

## Cosa deve uscire

Nell'ordine del report (righe) — spuntare man mano:

- [x] `scripts/tabula-rasa-profili.js:1-126` — 126L · **risolta dal ticket 10** (cancellata insieme a `tests/tabulaRasaProfili.test.js` dopo conferma che il reset sul server è già stato eseguito)
- [x] `src/api/middleware/inputSanitizer.js:1-40` + `index.js:26` — 42L · middleware morto
- [x] `frontend/src/components/ui/badge.tsx:1-34` — 34L · componente orfano (0 import)
- [x] `index.js:68-92` + `public/fiamma_yaca.png` — 25L + 180 KB · route `/logo_yaca.png`
  (file inesistente) e `/fiamma_yaca.png`; il PNG è byte-identico a `frontend/public/…` (aggiornati anche i link in `README.md` e `README.it.md` a `frontend/public/fiamma_yaca.png`)
- [x] `frontend/src/lib/api.ts` lettura `yaca_csrf` / `X-CSRF-Token` — 17L · mai emessi dal
  backend
- [x] `POST /api/configurazione/nome` (`src/api/configurazione.js:591-603`) +
  `api.generateMergedName` (`frontend/src/lib/api.ts:151-152`) — 15L · 0 chiamanti
- [x] `frontend/src/lib/api.ts` 6 metodi morti: `authGuest` (chiama `/api/auth/guest`,
  rotta inesistente), `checkUser`, `getProfileAnalytics`, `getSyncStatus`, `clearCache`,
  `searchTmdbGenres` — 12L
- [x] `src/stremio/providers/AiDiscoveryProvider.js` import/helper morti
  (`createTmdbClient`, `hydrateResultsFromLocalDetailsCache`, `G`, `getTmdbVoteScore`,
  `withGenres`) — 12L
- [x] `ops/server.env.example:111-122` blocco «VARIABILI DEPRECATE» — 12L
- [x] `src/api/stremio.js` 13 import/binding inutilizzati — 11L
- [x] `src/pool/index.js` import/costanti inutilizzate — 10L
- [x] `src/stremio/formatters/StremioFormatter.js:503-511` blocco diagnostico commentato
  (`const sample = results[0]`) — 9L
- [x] `src/profile/selettoriEffettivi.js:37-43` `isKidsMode` mai letta — 7L
- [x] `scripts/qa/catalog-audit.js:24,57-61,1140` import/helper morti — 7L
- [x] `secrets.env.example:35-42` righe commentate obsolete — 7L
- [x] `src/posters/libraryPosterRefresh.js:30-31,117-120` import/locali morti — 6L
  *(se il ticket 06 lo riscrive prima, decade)*
- [x] costanti/import morti: `cacheInstances.js:7`, `presets.js:3`, `validation.js:14`,
  `candidati.js:22`, `conversionStateMachine.js:80` — 5L
- [x] `src/api/stremio.js:203-207` commento stantio «Sync Status Polling endpoint» — 4L
- [x] `src/api/configure/index.js:35`, `profileProcessor.js:3`, `src/api/profilo.js:777`
  import/variabili morti — 3L
- [x] `src/clients/tmdb.js:6-7,9` import morti (`PAGES_PER_REQUEST`, `ITEMS_PER_PAGE`,
  `SERIES_META_SWR_MS`) — 3L
- [x] `src/stremio/catalogHandler.js:16,28,34` import morti — 3L
- [x] `.env.example:21,30-31` variabili commentate mai lette — 3L
- [x] `index.js:13,26` import morti (`UserConfig`, `inputSanitizer`) — 2L
- [x] `eslint.config.js:54` ignore `offline_graph_builder/**` (cartella inesistente) — 0L

**Igiene locale (non tracciati, fuori dal totale):** cancellare `digest.txt` (115 KB),
`frontend/lint_output.json` (158 KB), `frontend/tsconfig.tsbuildinfo` (109 KB),
`services/graph/log/*.log`, `bash.exe.stackdump`, `grep.exe.stackdump`, `.pytest_cache/`,
`services/graph/_archive-v10/`.

## Cosa NON deve uscire

- Niente di quanto l'audit marca come **usato** (vedi §"non segnalati come orfani" nel report):
  `start.sh`, i CLI in `scripts/` documentati, le route profilo/libreria usate dall'agente.
- Nessuna modifica di comportamento, nessun refactor.

## Come si verifica

- `npm run lint` senza nuovi errori; `npx jest` verde (la suite va aggiornata solo dove un test
  copriva una voce cancellata, es. `api.validateTmdbKey` no — quello è nel ticket 08).
- `cd frontend && npm run build` verde.
- `git grep` delle voci cancellate: 0 risultati nel codice.

## Esito

- **Commit**: `eabb6ea0` — `chore: cancellazioni a basso rischio (audit 25/12)` (29 file, `+21 / -275`, **254 righe nette risparmiate**, più `public/fiamma_yaca.png` da 180.391 B byte-identico a `frontend/public/fiamma_yaca.png`, SHA-256 `F5E128BB20C50E0B733F86F0F1A9E4DBFEAFFED6009CDACBD6EABDF50E51FAEF`).
- **Aggiornamento collaterale necessario**: `README.md:3` e `README.it.md:3` puntavano a `public/fiamma_yaca.png`; aggiornati a `frontend/public/fiamma_yaca.png`. Nessun file in `docs/` toccato (demandato al ticket 09).
- **Voce saltata**:
  - `scripts/tabula-rasa-profili.js` (126L): saltata per conflitto. Diversamente da quanto riportato nell'audit, `tests/tabulaRasaProfili.test.js:10` importa `{ COLLEZIONI_DA_BUTTARE, parseArgs, tabulaRasa }` da `../scripts/tabula-rasa-profili`; inoltre mancava la conferma esplicita che il reset sul server sia già stato eseguito (le conferme del brief coprivano solo il ticket 08).
- **Igiene locale (non tracciati)**: nessuno dei file/cartelle elencati (`digest.txt`, `frontend/lint_output.json`, `frontend/tsconfig.tsbuildinfo`, `services/graph/log/*.log`, `bash.exe.stackdump`, `grep.exe.stackdump`, `.pytest_cache/`, `services/graph/_archive-v10/`) era presente nel worktree pulito.
- **Verifica** (dopo entrambi i ticket 07 + 08):
  - `npx jest`: baseline 5 suite rosse (8 test falliti, 2455 passati) → dopo 5 stesse suite rosse preesistenti (`animeOverridesCertify`, `presetBurtonOrdering`, `donghuaCatalog`, `duckDbAndMatchmaker`, `candidateProvider`), 8 test falliti, 2450 passati (-5 test rimossi intenzionalmente nel ticket 08). Zero regressioni.
  - `npm run lint`: baseline 314 problemi (58 errori, 256 warning) → dopo **262 problemi (58 errori, 204 warning)** (-52 warning, 0 nuovi errori).
  - `cd frontend && npm run build`: **OK** (EXIT 0, compilazione e TypeScript verdi).
