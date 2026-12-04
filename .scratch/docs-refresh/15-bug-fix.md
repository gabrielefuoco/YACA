# Brief — `bug-fix` (pi)

Applicare i fix dei bug confermati. Perimetro **deciso dall'utente**: gruppi **A**, **C**, **D**, **E**,
**F**. Il gruppo **B (frontend) è ESCLUSO**: non toccare nulla sotto `frontend/`.

## Input (leggili, non improvvisare)

- [`.scratch/docs-refresh/bug.md`](bug.md) — 17 bug con le prove del master
- [`.scratch/docs-refresh/bug-analysis.md`](bug-analysis.md) — **l'analisi è la tua specifica**: per ogni bug
  ci sono causa radice, fix minimo, rischio e test. Segui quella, non la tua idea di fix.

## Regole

- Lavori **in place su `main`**, la documentazione è già committata (`fb21e9a9`): il tuo diff deve contenere
  **solo** il fix, quindi niente riformattazioni, niente refactor opportunistici.
- **Vietato** toccare `frontend/` (gruppo B fuori perimetro). Se un fix richiede una modifica al frontend,
  fermati e scrivilo nel report.
- **Vietato** `git add`, `git commit`, `git checkout`, `git reset`, `git stash`. Lascia il diff nel working
  tree: committa il master dopo aver verificato.
- **Vietato** `npm install`, `npm run build`, `tsc`, avviare server o container. Puoi e devi eseguire:
  - `npx jest tests/<file>.test.js` (un file per volta, mai la suite intera)
  - `py -m pytest services/graph/tests -q`
  - `py -m pytest tests -q`
- Ogni volta che dichiari «verificato», **incolla l'output vero**. Non «i test passano»: il comando e le
  ultime righe.

## Cosa fare, per gruppo

### A — i tre file pytest (il pezzo con più valore)

Secondo l'analisi:

| id | azione | nota |
|---|---|---|
| A1 `tests/test_contratto_servizio.py` | **cancellare**, travasando prima la sola asserzione di latenza di `/health` (< 1 ms) in un test che usi le rotte **vive** (`/health`, `/scaffali`, `/vicini`) | testava il contratto v1 (`POST /raccomanda`), rimosso in `a4daf7a3` |
| A2 `tests/test_graph_pipeline.py` | **riparare**: tagliare la sola sezione 5 (righe 229-292, il DAG della build archiviato in `9e6085b2`) e far tornare verde il resto | |
| A3 `tests/test_micro_graph.py` | **cancellare** | descriveva `graph.bubbles`, uscito dall'immagine in `5c3a2d28`; l'archivio `_archivio-v10` non esiste più |

Se nel cancellare A1 perdi una copertura che secondo te vale (latenza `/health`), ricrea quella singola
asserzione in `tests/test_contratto_servizio.py` riscritto sulle rotte vive — **non** lasciare il file rotto.

Dopo il fix: `py -m pytest tests -q` deve finire con **0 errori**. Oggi stampa `3 errors` e raccoglie
**zero** test (verificato).

Valuta anche `pytest.ini`: oggi non ha `testpaths`, quindi `pytest` scandisce tutto il repo e la doc
propone `pytest tests/` come scorciatoia che non esiste. Se aggiungi `testpaths = tests services/graph/tests`
il default diventa coerente con la documentazione. Fallo **solo** se `py -m pytest -q` poi passa davvero.

### C — messaggi operativi (solo testo, zero comportamento)

| id | file | cosa correggere |
|---|---|---|
| C1 | `ops/yaca-doppiaggi.sh:7` | «79 pagine» → **87** (da `KNOWN_PAGES`, `services/doppiaggi-source/src/indici.js:24-46`) |
| C2 | `src/posters/drenaCodaPoster.js:56` | `yaca-drena` → **`yaca-poster-eventi`** (entrambe le occorrenze nel messaggio) |
| C3 | `ops/yaca-poster-eventi.service:35` | «timer da 5 minuti» → **10** (`ops/yaca-poster-eventi.timer:8`) |
| C4 | `ops/server.env.example` | **aggiungere `ERDB_LOCAL_BASE`** (letta da `src/api/staticPosters.js:195` e `src/posters/drenaCodaPoster.js:77`, passata dalla unit) con un commento che spieghi che comprende il token; **togliere** `TORRENTIO_URL`, `PROXY_ADDON_URL`, `R2_*` che nessun file legge — **dopo averlo riverificato tu** con un grep su tutto il repo (escluso `.scratch/`) |

Su C4: se una di quelle variabili è letta da uno script in `ops/`, da `scripts/` o da un `.yml`, **non
toglierla**, e dillo nel report.

### D — docstring e commenti che mentono

| id | file | cosa |
|---|---|---|
| D1 | `services/graph/runtime/engine.py:159` | il docstring dice `data/v46/v46-triangolo.npz`, la riga 171 carica `data/v45/v45-triangolo.npz`. **Correggi il docstring**, non il codice: il runtime usa `carica_transizione()` e il default di `carica()` è V45. Se sei incerto su quale sia l'intento, scrivi quello che il codice fa e perché |
| D2 | `src/clients/tmdbBudget.js:55` | il commento nomina `AiQueryNormalizer`, rimosso il 26/11/2026: aggiornalo a cosa usa davvero quella cache |
| D3 | `src/ricerca/registry.js:298`, `src/ricerca/ricercaUnificata.js:125` | commenti che nominano `yaca_search_ai`, rimosso: riformula senza citare un catalogo che non esiste |
| D4 | `tests/catalogTypeAndValidation.test.js:351` | nome del test: «12 cataloghi hero» → **20** (verificato: `HERO_SYSTEM_CATALOGS` = 20) |

### E — logica

**E1 = falso positivo.** `isKidsMode` in `src/profile/selettoriEffettivi.js:38-43` è calcolato e non
restituito, ma nessuno lo legge da fuori e restituirlo romperebbe due `toEqual` in
`tests/profileDoor.test.js`. **Non toccare.** Se vuoi, aggiungi mezza riga di commento che dica che il
valore è calcolato per uso interno e deliberatamente non esposto — solo se è vero dopo che hai controllato
i call site.

**E2 = da decidere; la decisione è presa: opzione (b) dell'analisi.**

- aggiungere `=` a `PREFISSO_COMPARATORE` (`src/ricerca/pianificatore.js:86`)
- nel ramo che costruisce il risultato, mappare `=` su **`[n, n]`** (non `[n, null]`): l'indice sa
  esprimerlo, `src/ricerca/compilatore.js:85-94` manda `[min,max]` su `vote_average.gte` + `.lte`.
- estendere `tests/pianificatore.test.js` (casi a riga 143-176): `voto = 8` → `[8,8]`, `voto =8` → `[8,8]`,
  `durata = 90` → `[90,90]`, e `voto = 7-9` deve continuare a essere rifiutato con il motivo di oggi.
- **non** toccare `COMPARATORE` e `COMPARATORE_CON_NUMERO`: lì `=` è portante (fa consumare `=` nel valore
  invece di lasciarlo come testo libero).

### F — rotte legacy, con la briglia corta

L'analisi dice: quattro famiglie su cinque non hanno chiamanti nel repo; `/stream/:type/:id.json` **può**
avere traffico reale da manifest in cache su client già installati.

Procedura, obbligatoria in quest'ordine:

1. **Riverifica tu**, con grep su `frontend/src`, `src`, `scripts`, `tests`, che non ci siano chiamanti:
   `GET /api/tmdb/search/*`, `POST /api/validate-tmdb-key`, `GET /api/presets`,
   `POST /trakt/device/{code,token}`.
2. Se **zero chiamanti**: rimuovi. `src/api/tmdb.js` (tutto il file, 5 rotte), il suo `require` e il mount
   in `index.js:33,181`, la rotta inline `GET /api/presets` in `index.js:184-196`, e
   `POST /trakt/device/code|token` in `src/api/stremio.js:41-90`.
3. Se **un chiamante esiste**: non rimuovere niente di quella famiglia, e riportalo.
4. **`/stream/:type/:id.json` non si tocca in nessun caso**, e va aggiunto un commento che dica perché
   resta (manifest in cache).
5. Scrivi **un test** che fissi la decisione: le rotte rimosse rispondono `404`.

Tieni fuori dal diff ogni altra rotte: `/api/profilo/*`, `/api/configurazione/*`, `/api/auth/*` sono vive.

### Documentazione che il fix rende falsa

Il fix cambia cose che `docs/` appena riscritto descrive. Aggiorna **solo** questi punti, in modo minimo:

- `docs/TESTING_UTILITIES.md` — quattro affermazioni false, tutte verificate dall'analisi: la tabella dice
  **3 + 8** file pytest (i 3 root non si raccolgono: dopo il fix saranno 1 o 2, metti il numero vero); la
  riga che propone `pytest tests/` come comando per «intero repo»; la nota a riga ~20 su `graph.bubbles`
  «spostato in `_archivio-v10`» (l'archivio non esiste più); la riga che dice che `test_contratto_servizio.py`
  copre `/scaffali` (copriva `/raccomanda` v1).
- `docs/STREMIO_INTERNALS.md`, `docs/INTEGRATIONS.md`, `docs/CATALOG_LOGIC.md` — se e solo se hanno una
  tabella di rotte che nomina quelle rimosse, aggiorna quelle righe. Per `INTEGRATIONS.md`: il flusso
  `/trakt/device/*` non è più «superato ma vivo», è **rimosso**.
- `docs/CHANGELOG.md` — una voce datata con i fix, nello stile delle esistenti.
- **Non toccare** `INDEX.md`.

## Verifica finale, da incollare nel report

```
py -m pytest tests -q
py -m pytest services/graph/tests -q
npx jest tests/pianificatore.test.js
npx jest tests/catalogTypeAndValidation.test.js
npx jest <test delle rotte legacy che hai scritto>
git status --porcelain
```

## Report

```
REPORT: <una riga: cosa è cambiato e gli output chiave>
FATTI: A1=…, A2=…, A3=…, C1..C4=…, D1..D4=…, E2=…, F=… (esito per ogni id)
TEST: <comandi eseguiti e risultato, in breve>
NON_FATTO: <cosa hai deciso di non fare e perché>
VERIFICA: <git status --porcelain: elenco dei file toccati>
```
