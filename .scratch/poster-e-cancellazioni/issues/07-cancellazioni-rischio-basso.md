Status: open
Type: task
Blocked by: —

# 07 — Cancellazioni a rischio basso (373 righe)

## Perché

Dall'audit [`../audit-cancellazioni.md`](../audit-cancellazioni.md): 24 voci che si possono
cancellare subito, ognuna con l'evidenza verificata (0 require, 0 chiamanti, `no-unused-vars`).
Nessuna riscrittura: solo cancellazioni e, dove serve, una riga di import in meno.

## Cosa deve uscire

Nell'ordine del report (righe) — spuntare man mano:

- [ ] `scripts/tabula-rasa-profili.js:1-126` — 126L · script distruttivo una-tantum del vecchio
  modello «modalità» (confermare che il reset sia già stato eseguito sul server)
- [ ] `src/api/middleware/inputSanitizer.js:1-40` + `index.js:26` — 42L · middleware morto
- [ ] `frontend/src/components/ui/badge.tsx:1-34` — 34L · componente orfano (0 import)
- [ ] `index.js:68-92` + `public/fiamma_yaca.png` — 25L + 180 KB · route `/logo_yaca.png`
  (file inesistente) e `/fiamma_yaca.png`; il PNG è byte-identico a `frontend/public/…`
- [ ] `frontend/src/lib/api.ts` lettura `yaca_csrf` / `X-CSRF-Token` — 17L · mai emessi dal
  backend
- [ ] `POST /api/configurazione/nome` (`src/api/configurazione.js:591-603`) +
  `api.generateMergedName` (`frontend/src/lib/api.ts:151-152`) — 15L · 0 chiamanti
- [ ] `frontend/src/lib/api.ts` 6 metodi morti: `authGuest` (chiama `/api/auth/guest`,
  rotta inesistente), `checkUser`, `getProfileAnalytics`, `getSyncStatus`, `clearCache`,
  `searchTmdbGenres` — 12L
- [ ] `src/stremio/providers/AiDiscoveryProvider.js` import/helper morti
  (`createTmdbClient`, `hydrateResultsFromLocalDetailsCache`, `G`, `getTmdbVoteScore`,
  `withGenres`) — 12L
- [ ] `ops/server.env.example:111-122` blocco «VARIABILI DEPRECATE» — 12L
- [ ] `src/api/stremio.js` 13 import/binding inutilizzati — 11L
- [ ] `src/pool/index.js` import/costanti inutilizzate — 10L
- [ ] `src/stremio/formatters/StremioFormatter.js:503-511` blocco diagnostico commentato
  (`const sample = results[0]`) — 9L
- [ ] `src/profile/selettoriEffettivi.js:37-43` `isKidsMode` mai letta — 7L
- [ ] `scripts/qa/catalog-audit.js:24,57-61,1140` import/helper morti — 7L
- [ ] `secrets.env.example:35-42` righe commentate obsolete — 7L
- [ ] `src/posters/libraryPosterRefresh.js:30-31,117-120` import/locali morti — 6L
  *(se il ticket 06 lo riscrive prima, decade)*
- [ ] costanti/import morti: `cacheInstances.js:7`, `presets.js:3`, `validation.js:14`,
  `candidati.js:22`, `conversionStateMachine.js:80` — 5L
- [ ] `src/api/stremio.js:203-207` commento stantio «Sync Status Polling endpoint» — 4L
- [ ] `src/api/configure/index.js:35`, `profileProcessor.js:3`, `src/api/profilo.js:777`
  import/variabili morti — 3L
- [ ] `src/clients/tmdb.js:6-7,9` import morti (`PAGES_PER_REQUEST`, `ITEMS_PER_PAGE`,
  `SERIES_META_SWR_MS`) — 3L
- [ ] `src/stremio/catalogHandler.js:16,28,34` import morti — 3L
- [ ] `.env.example:21,30-31` variabili commentate mai lette — 3L
- [ ] `index.js:13,26` import morti (`UserConfig`, `inputSanitizer`) — 2L
- [ ] `eslint.config.js:54` ignore `offline_graph_builder/**` (cartella inesistente) — 0L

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
