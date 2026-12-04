# Bug trovati durante il refresh della documentazione (01/12/2026)

Ognuno è stato **verificato dal master** sul codice, non dedotto da un documento. Le prove sono qui sotto:
chi indaga deve ripartire da queste, non dalla voce.

## A. Suite Pytest rotta — impatto alto, verificato eseguendo

Comando: `py -m pytest tests -q --collect-only` → **3 errori di collezione, 116 test raccolti**.

| # | File:riga | Errore |
|---|---|---|
| A1 | `tests/test_contratto_servizio.py:23` | `ImportError: cannot import name 'esegui_richiesta' from 'graph.servizio'` |
| A2 | `tests/test_graph_pipeline.py:231` | `ImportError: cannot import name 'pipeline' from 'graph'` |
| A3 | `tests/test_micro_graph.py:22` | `ImportError: cannot import name 'bubbles' from 'graph'` |

`services/graph/bubbles.py` **non esiste** (nessun `bubbles*.py` nel repo). Questi tre file testavano
l'era V10/V45 e sono sopravvissuti al refactor. `pytest.ini` ha `pythonpath = services` e nessun
`testpaths`: chi lancia `pytest` dalla radice prende questi tre errori e non arriva a `services/graph/tests`
(8 file, che da soli si raccolgono).

## B. Frontend

| # | Dove | Fatto verificato |
|---|---|---|
| B1 | `frontend/src/lib/api.ts:105-106` | `authGuest` fa `post('/api/auth/guest')`. `grep -rn "guest" src/api/ index.js` → **nessun risultato**: la rotta non esiste. |
| B2 | `frontend/src/app/page.tsx:161` | `if (err.message === "Unauthorized")` — nessun file in `src/api/` produce la stringa `Unauthorized`. |
| B3 | 6 file, 16 occorrenze | `text-[10px]` / `text-[11px]`: `CreatorPanel.tsx`, `TabNav.tsx`, `DashboardPage.tsx`, `SettingsPage.tsx`, `CatalogItem.tsx`, `PosterRow.tsx` |
| B4 | `DashboardPage.tsx`, `SettingsPage.tsx` | due scrittori dello stesso slider (stato locale + salvataggio): da confermare dove e con quale debounce |

## C. Messaggi operativi che fanno sbagliare chi li segue

| # | Dove | Fatto verificato |
|---|---|---|
| C1 | `ops/yaca-doppiaggi.sh:7` | commento: «79 pagine». `KNOWN_PAGES` in `services/doppiaggi-source/src/indici.js:24-46` ne ha **87** |
| C2 | `src/posters/drenaCodaPoster.js:56` | messaggio d'errore: `systemctl status yaca-drena` / `journalctl -u yaca-drena`. L'unità si chiama **`yaca-poster-eventi`** |
| C3 | `ops/yaca-poster-eventi.service:35` | commento: «Il timer e' da 5 minuti». `ops/yaca-poster-eventi.timer:8` → `OnCalendar=*-*-* *:00,10,20,30,40,50:00`, cioè **ogni 10** |
| C4 | `ops/server.env.example` | **manca `ERDB_LOCAL_BASE`**, che il codice legge in `src/api/staticPosters.js:195` e `src/posters/drenaCodaPoster.js:77` (e la unit la passa con `-e ERDB_LOCAL_BASE=${ERDB_LOCAL_BASE}`). In compenso elenca `TORRENTIO_URL`, `PROXY_ADDON_URL`, `R2_*` che **nessun file legge**. |

## D. Docstring e commenti che mentono al prossimo lettore

| # | Dove | Fatto verificato |
|---|---|---|
| D1 | `services/graph/runtime/engine.py:159` | il docstring dice che il default è `data/v46/v46-triangolo.npz`; la riga **171** carica `data/v45/v45-triangolo.npz` |
| D2 | `src/clients/tmdbBudget.js:55` | commento su `AiQueryNormalizer resolutionCache`; il file è stato rimosso il 26/11/2026 |
| D3 | `src/ricerca/registry.js:298`, `src/ricerca/ricercaUnificata.js:125` | commenti su `yaca_search_ai`, catalogo rimosso |
| D4 | `tests/catalogTypeAndValidation.test.js:351` | nome del test: «Tutti i 12 cataloghi hero». `HERO_SYSTEM_CATALOGS` ne ha **20** |

## E. Logica sospetta — da decidere, non è detto che sia un bug

| # | Dove | Fatto verificato |
|---|---|---|
| E1 | `src/profile/selettoriEffettivi.js:38-61` | calcola `isKidsMode` (righe 38-43) e l'oggetto ritornato è `{ ...profileSelectors, ...requestSelectors, anime }`: **`isKidsMode` non esce**. Chi lo legge da fuori ottiene `undefined`. |
| E2 | `src/ricerca/pianificatore.js:84-86` | `COMPARATORE` e `COMPARATORE_CON_NUMERO` accettano `=`, `PREFISSO_COMPARATORE` no. Quindi `voto = 8` finisce in `numero_non_valido`. |

## F. Rotte legacy ancora montate — decisione di prodotto, non un bug

`/api/tmdb/*` e `POST /api/validate-tmdb-key` (`src/api/tmdb.js`), `GET /api/presets` (`index.js:184-196`),
`POST /trakt/device/{code,token}` (`src/api/stremio.js:41-90`), `/stream/:type/:id.json`. Sono
raggiungibili. `INTEGRATIONS.md` documenta il flusso Trakt nuovo su `/api/auth/trakt/*` e marca il vecchio
come superato: **se il vecchio è ancora vivo, la marcatura è ottimistica**. Non rimuovere nulla senza che
sia stato deciso.
