# Analisi dei 17 bug — `.scratch/docs-refresh/bug.md`

**Metodo.** Ripartito da `bug.md` (fatti già verificati dal master), ricontrollato ogni riga sul codice e
sul `git log`. Nessuna modifica al codice: i comandi eseguiti sono `py -m pytest` (lettura), `git log`/`git show`,
`grep`, `node -e` con `process.exit(0)`.

Comandi eseguiti e loro esito reale:

| comando | esito |
|---|---|
| `py -m pytest --collect-only` (radice) | **116 raccolti, 3 errori** — `Interrupted: 3 errors during collection` |
| `py -m pytest tests --collect-only` | **0 raccolti, 3 errori** (bug.md dice «116 raccolti»: i 116 sono di `services/graph/tests`, non di `tests/`) |
| `py -m pytest services/graph/tests -q` | **111 passed, 5 skipped in 76 s** |
| `node -e 'require("./src/ricerca/pianificatore").analizza(...)'` | confermato E2 (vedi) |
| `git log --follow`, `git log -S` | date e commit di rimozione (vedi gruppo A) |

---

# Gruppo A — la suite pytest rotta

## Il fatto che cambia la diagnosi: `tests/` non contiene nient'altro

`tests/` ha esattamente tre file `.py` (`test_contratto_servizio.py`, `test_graph_pipeline.py`,
`test_micro_graph.py`) e nessun altro. Quindi `py -m pytest tests` **non raccoglie un solo test**: o
raccoglie zero (se i tre file si importano) o va in `Interrupted`. La suite utile è l'altra,
`services/graph/tests/` (8 file, 116 casi), che da sola passa.

`pytest.ini` ha `pythonpath = services` e **nessun `testpaths`**: chi lancia `pytest` dalla radice
prende gli 8 file buoni *più* i tre rotti, e con `Interrupted` non arriva a eseguire **nessuno** dei
116. È il motivo per cui il costo di A non è «tre test mancanti» ma «la suite Python non parte».

---

## A1 — `tests/test_contratto_servizio.py:23` — `ImportError: esegui_richiesta`

**1. Verdetto: CONFERMATO** (test vecchio su API deliberatamente rimossa).

**2. Causa radice.** `tests/test_contratto_servizio.py:23` — `from graph.servizio import crea_server, esegui_richiesta`.
Il simbolo non esiste più: `services/graph/servizio.py` espone `esegui_vicini` (`:434`) e `esegui_scaffali`
(`:536`), e il docstring del modulo lo dice a chiare lettere —
`services/graph/servizio.py:8`: *«`POST /raccomanda` e il suo alias `POST /` (contratto v1) sono [rimossi]»*.
La rotta non c'è più nemmeno nel router: `ServizioHandler.do_POST` gestisce solo `/vicini` (`:968`) e
`/scaffali` (`:989`), tutto il resto è 404 (`:1010-1012`).

Non è una regressione: `git log -S "def esegui_richiesta" -- services/graph/servizio.py` →
`a4daf7a3` *«grafo: via la v1, i vicini dalla matrice (0,8 ms contro 32)»* (27/11/2026), che spiega:
*«POST /raccomanda era il contratto v1 … nessun client lo chiamava»*. La funzione non è finita da
un'altra parte: **è stata cancellata perché il contratto è stato cancellato.** Le prove che il
comportamento v1 non esista più: `grep -rn "da_catalogo" services/` → zero risultati nel codice vivo
(il campo `semi.da_catalogo` era il cuore di quell'API).

**3. Impatto.** Nessuno a runtime: l'API che il test descrive non è più servita. L'impatto è tutto sul
presidio: `py -m pytest` non parte, e i 116 test buoni non girano. Cosa *non* viene più eseguito, test
per test, se il file resta rotto (tutti fermi all'import, riga 23):

- `test_health_in_meno_di_un_millisecondo` (riga 43) — l'unica asserzione di **latenza** `/health` < 10 ms
  del repo, e l'unico controllo esatto su `contratto == 1` + `versioni.artefatto/ricetta` via socket.
- `test_richiesta_esempio_contratto` (70) — payload v1 (`il_tuo_mondo`/`un_passo_fuori`): morto.
- `test_peso_numerico_utilizzabile` (116) — «il peso esplicito vince»: **coperto** altrove
  (`services/graph/tests/test_camminata.py`, `test_runtime.py` pesi canonici).
- `test_tipo_catalogo_accende_flag...` (133) — concetto v1, morto.
- `test_medium_opzionale_restituisce_entrambi` (150) — filtro medium: **coperto** da
  `services/graph/tests/test_vicini.py` (punto 3) e da `test_runtime.py` (filtro medium).
- `test_degrado_storia_fuori_dal_canone` (169) / `test_degrado_storia_vuota` (182) — degrado «fuori canone»:
  **coperto** in `test_vicini.py` (punto 4, `motivi`) e `test_servizio_scaffali.py` (semi vuoti).
- `test_richiesta_malformata_restituisce_400` (192) — **coperto** da `test_servizio_scaffali.py` (punti 3-4).
- `test_motore_assente_restituisce_503` (204) — **coperto** da `test_servizio_scaffali.py` (punto 5).
- `test_chiamata_post_su_rete_http` (211) — riprova HTTP su `/raccomanda`: morto; l'equivalente su
  `/scaffali` è in `test_servizio_scaffali.py` (punto 7).

**4. Fix minimo.** Due strade, e la bilancia pende:

- *(a) Riparare* = riscrivere il file su `esegui_scaffali`/`contract v2`: ~150 righe riscritte su 227, e
  il risultato **duplica** `services/graph/tests/test_servizio_scaffali.py` (che copre già payload,
  400, 503, socket). Costa un file quasi nuovo per zero copertura nuova.
- *(b) Cancellare* il file (~227 righe) e, se la latenza `/health` < 10 ms conta ancora, spostare
  **quella sola asserzione** (righe 43-67) dentro `test_servizio_scaffali.py`, dove il test socket
  `/health` esiste già (`:389-400`).

Raccomandazione: **(b)**, con il travaso della sola asserzione di latenza. Il criterio è il brief —
«il test è vecchio» o «il codice ha perso una funzione che serviva»: qui è la prima, perché la funzione
è stata rimossa con la sua rotta e con la sua semantica (`da_catalogo` non esiste più in nessun file).

**5. Rischio del fix.** Cancellare non tocca il codice servito (il file non è importato da nessuno:
`grep -rn "test_contratto_servizio" --include=*.py --include=*.js --include=*.md` → solo
`docs/TESTING_UTILITIES.md:41,65`). Il rischio è di perdere la latenza `/health` senza accorgersene:
mitigazione = il travaso in (b), e la riga di `docs/TESTING_UTILITIES.md:65` va corretta perché oggi
dichiara che questi test coprono **`/scaffali`** — non è vero, coprono `/raccomanda`.

**6. Test.** Copertura esistente: `services/graph/tests/test_servizio_scaffali.py` (contratto v2, 400,
503, socket, `/health` a `:360`) e `test_vicini.py` (contratto v2, `/health`). Da scrivere: nessuno
nuovo, solo il travaso dell'asserzione di latenza.

---

## A2 — `tests/test_graph_pipeline.py:231` — `ImportError: pipeline`

**1. Verdetto: CONFERMATO** (test vecchio **e** modulo spostato: si ripara a metà prezzo).

**2. Causa radice.** `tests/test_graph_pipeline.py:231` — `from graph import pipeline as PIPE`.
Due cambiamenti sovrapposti:

1. il modulo è **spostato**, non sparito: oggi è `services/graph/build/pipeline.py`
   (commit `76023ec8` *«refactor(assetto): graph in services/»*);
2. il **DAG** che il test esercitava non c'è più: `grep -n "piano\|PASSO\|stato_di\|_file_di"
   services/graph/build/pipeline.py` → nessun risultato. `git log -S "def piano"` →
   `9e6085b2` *«Archive the V10 engine instead of carrying it»*: `piano`, `PASSO`, `stato_di`, `_file_di`
   sono stati archiviati con V10, e l'archivio è stato cancellato il 28/11/2026 da `5c3a2d28`
   (*«zero import esterni verificati con grep prima di cancellare»*). Il file vivo ha `preflight`,
   `build`, `snapshot_inputs`, `verify_frozen_source_types`: un'altra cosa.

Quindi il file è **per due terzi vivo**: le sezioni 1-4 (righe 33-227: equivalenza delle nove varianti
in `camminata.ppr`, artefatto `bolle.json`, metadati del canone, contratti di `canon`, unicità delle
costanti in `parametri`) importano solo `graph.camminata`, `graph.canon`, `graph.parametri`, e girano.

**3. Impatto.** Oggi: la suite Python non parte (attesa all'import, prima di tutto il resto del file).
Se il file restasse rotto, si perde in particolare
`test_ppr_riproduce_le_varianti_degli_arbitri` (45): è l'unica prova del refactor «nove varianti di
diffusione → una sola funzione» — `services/graph/tests/` non ha niente di equivalente (nessun
`ppr` in `test_camminata.py`, che prova solo `pesi_semi`). Si perdono anche i quattro contratti di
`canon` (177-227) e il controllo che i parametri abbiano una sola fonte (220).

**4. Fix minimo.** **Riparare, e solo in parte:** cancellare la sezione 5 (righe 229-292, cinque test,
`_catena_finta` compresa) e il suo import alla riga 231. Restano 11 test su 16, tutti eseguibili, e il
file torna verde. Non c'è niente da riscrivere: il DAG non esiste, e la sua promessa («propagazione per
file», «uscita riscritta fuori da qui») oggi è affidata a `build/pipeline.py:145
verify_frozen_source_types` + `recipes/V45.lock.json`, che nessun test copre — ma scriverlo è un'altra
voce, non una riparazione.

Perché non «spostare l'import a `graph.build.pipeline`»: perché `PIPE.piano` non esiste più, quindi
spostare l'import produrrebbe un `AttributeError` al primo test invece di un `ImportError` — stesso
esito, errore più tardi.

**5. Rischio del fix.** Basso e localizzato: si toglie codice che non può girare. Rischio vero = credere
di aver «riparato la pipeline» mentre si è solo cancellata la sua prova. Se `build/pipeline.py` si
rompe, oggi nessun test lo dice (lo sapeva solo `test_il_dag_vero_e_in_ordine_topologico`, che però
testava il DAG archiviato, non questo file). Da verificare dopo il taglio: `py -m pytest
tests/test_graph_pipeline.py -q` deve dare 11 passed con eventuali skip (i test su `bolle.json` e sui
metadati hanno già il `pytest.skip` per gli artefatti assenti, righe 108-118 e 163-168).

**6. Test.** Da tenere: sezioni 1-4. Da scrivere, se interessa ancora la build: un test su
`pipeline.verify_frozen_source_types`/`preflight` con una tabella finta (il vecchio `_catena_finta` è un
buon modello, va solo riadattato alla forma attuale di `PASSO`… che non c'è più: quindi va rifatto da
zero, e va deciso se vale).

---

## A3 — `tests/test_micro_graph.py:22` — `ImportError: bubbles`

**1. Verdetto: CONFERMATO** (test su algoritmi cancellati deliberatamente).

**2. Causa radice.** `tests/test_micro_graph.py:22` — `from graph import bubbles as B`.
`services/graph/bubbles.py` non esiste: `git log --diff-filter=D --name-only -- "*bubbles*"` →
`5c3a2d28` cancellava `services/graph/_archivio-v10/bubbles.py` (644 righe). `grep -rn
"def costruisci_2\|def chiusura_triangolare\|def partizione\|def potatura_nucleo" services/` → **zero**
risultati nel codice vivo. Non è uno spostamento: la catena algoritmo è stata sostituita da altro
(`build/mixer.py` per la miscela, `build/chiudi.py:98 fattore` per la chiusura), e la partizione Leiden
non ha più un modulo (l'artefatto si consuma, non si rigenera: `build/data.py:26-49` — «se la partizione
non c'è, bolle disattivate»).

**3. Impatto.** Zero a runtime. Il presidio che si perde è dichiarato nel docstring del test stesso
(righe 1-18): la micro-fixture da 100 titoli in 5 comunità plantate, che verifica che la catena
**ritrovi** le comunità — non che «non crasha». Nessun test di `services/graph/tests/` fa niente del
genere (sintetico + verità plantata + purezza ≥ 0.85). Ma è una prova su codice che non esiste più:
non protegge nulla.

**4. Fix minimo.** **Cancellare il file** (133 righe, 4 test). Non esiste una riparazione onesta: per
farlo passare bisognerebbe reimplementare `costruisci_2`/`chiusura_triangolare`/`partizione`/
`potatura_nucleo`, cioè resuscitare V10 — che è la cosa che `5c3a2d28` ha scelto di non avere
nell'immagine né nel repo. Se si volesse *davvero* riprendere quella prova, il posto sarebbe un test su
`mixer`/`chiudi` dentro la build (che non è nel container: `services/graph/.dockerignore` esclude
`build/`), non un test root.

**5. Rischio del fix.** Nullo sul codice (il file non importa niente di vivo, nessuno lo importa).
L'unico rischio è di aver letto la cancellazione come «hanno perso una funzione che serviva»: le prove
contrarie sono due — la partizione V45 è già un artefatto dichiarato in `provenance` (la guardia
`canon.assert_partizione`, `canon.py:352-383`, rifiuta un artefatto senza partizione coerente), e la
catena nuova è provata in `services/graph/tests/test_interessi.py` sui cluster sintetici.

**6. Test.** Nessun equivalente da conservare: `test_interessi.py` copre il *matching* tassonomico sui
cluster, non la partizione. Nessun test da scrivere **finché non esiste un codice di partizione vivo**.

---

## Gruppo A — risposta secca alla domanda del brief

| id | che cosa testava | quando è rimasto indietro | la funzione dove è finita | copertura equivalente oggi | raccomandazione |
|---|---|---|---|---|---|
| A1 | contratto HTTP **v1** (`POST /raccomanda`, `esegui_richiesta`) + latenza `/health` | `a4daf7a3` (27/11/2026) | cancellata con la rotta v1, sostituita da `/vicini` e `/scaffali` | sì, tranne la **latenza `/health`** | **cancellare**, travasando la sola asserzione di latenza |
| A2 | equivalenza di `camminata.ppr` + artefatto `bolle.json` + contratti `canon` + **DAG della build** | `76023ec8` (modulo spostato) e `9e6085b2` (DAG archiviato) | `ppr`/`canon` vivi; il DAG **non** è più nel repo | sì per pesi/medium/400/503; **no** per l'equivalenza delle nove varianti | **riparare**: tagliare la sola sezione 5 (righe 229-292) |
| A3 | micro-fixture: miscela → chiusura → partizione → potatura ritrova 5 comunità | `5c3a2d28` (28/11/2026) | cancellata (V10 fuori dall'immagine) | no, ma su codice che non esiste | **cancellare** |

---

# Gruppo B — frontend

## B1 — `frontend/src/lib/api.ts:105-106` — `authGuest` chiama una rotta che non esiste

**1. Verdetto: CONFERMATO** (codice morto: nessun chiamante).

**2. Causa radice.** `frontend/src/lib/api.ts:105-106`
(`authGuest: () => post('/api/auth/guest')`). Il backend non ha quella rotta: le rotte di
autenticazione montate sono otto e sono elencate in `index.js:162-169` (`login`, `me`, `logout`,
`stremio`, `trakt` disconnect/health/code/token); `grep -rn "guest" index.js src/api/` → **nessun
risultato**. Grep dei call site (`grep -rn "authGuest" frontend/src index.js src/`) → **solo la
definizione**. Nessun componente, nessun hook, nessun test.

**3. Impatto.** Oggi **nulla**: nessuno la chiama. Se qualcuno la chiamasse, non otterrebbe un errore
di dominio ma il 404 di Express (`app.use('/', stremioRoutes)` non la intercetta) — cioè un rifiuto
HTML, non JSON, che `handleResponse` (`api.ts:26-49`) trasformerebbe in `Error("HTTP 404: Not Found")`.

**4. Fix minimo.** Cancellare due righe (`api.ts:105-106`). Alternativa più grande — costruire la
modalità ospite lato server — è un'altra feature, non un fix.

**5. Rischio del fix.** Praticamente nullo; l'unico modo di rompere qualcosa è che esista un chiamante
dinamico (es. `api[lunghezza variabile]`): `grep -rn "api\b.*\[" frontend/src` non trova accessi
dinamici al dispatcher `api`. Come accorgersene: `npx jest tests/clientDomainGuard.test.js` (che vieta
rotte infrastrutturali nel client) e il type-check del frontend (non eseguibile qui per divieto di
`tsc`).

**6. Test.** Non c'è copertura. Test da scrivere, se si vuole che non torni: uno sul `clientDomainGuard`
stile esistente che verifichi che **ogni** chiave di `api` mappi su una rotta realmente montata in
`index.js` — è il test che avrebbe preso B1 e B2 insieme.

---

## B2 — `frontend/src/app/page.tsx:161` — `if (err.message === "Unauthorized")` non è mai vero

**1. Verdetto: CONFERMATO** (ramo irraggiungibile).

**2. Causa radice.** `frontend/src/app/page.tsx:161`. Il messaggio che il client riceve quando la
sessione manca è costruito in due punti:

- backend: `src/api/middleware/sessione.js:46-53` — `res.status(401).json({ error: { code:
  'non_autenticato', message: 'Sessione assente o scaduta.' } })`;
- client: `frontend/src/lib/api.ts:33-39` — quando `errData.error` è un oggetto, `errorMsg =
  errData.error.message`, `errorCode = errData.error.code`. Quindi `err.message` vale
  **`'Sessione assente o scaduta.'`** e `err.code` vale `'non_autenticato'`.

`grep -rn "Unauthorized"` in tutto il repo: due commenti, una stringa diversa
(`src/api/tmdb.js:117`, `'Chiave TMDB non valida (401 Unauthorized)'`, che è un campo `error` di un
altro payload) e questa riga. Nessun percorso produce `message === "Unauthorized"`. Anche l'unico caso
in cui la parola comparirebbe — corpo non JSON, `api.ts:28` → `` `HTTP 401: ${res.statusText}` `` —
produce `"HTTP 401: Unauthorized"`, che con `===` non combacia.

**3. Impatto.** `api.getProfile()` è l'unica chiamata dell'avvio (`page.tsx:137`) e la rotta
`GET /api/profilo` è protetta (`src/api/profilo.js:5` `router.use(richiedeSessione)`). Quindi:

- con sessione scaduta/cookie assente il ramo `if` **non entra mai**;
- si salta `localStorage.removeItem(USER_ID)` e `setUserId(null)`: **l'identità vecchia resta in
  localStorage** e nello stato, mentre `setInitialProfiles(createDefaultProfiles())` riporta l'utente a
  un profilo finto. Il risultato è uno stato misto: userId di un utente non più autenticato + profili
  di default, e nessun modo di distinguerlo da un utente vero con profili vuoti.

**4. Fix minimo.** Una riga: `frontend/src/app/page.tsx:161` → `if ((err as any).status === 401)`. Il
`status` esiste già su ogni errore (`api.ts:41-43`, `(error as any).status = res.status`). Perché non
confrontare il messaggio: il messaggio è testo di prodotto (`'Sessione assente o scaduta.'`), e il
codice stabile esiste apposta (`errorCode`, `'non_autenticato'`, `api.ts:38`) — se si vuole essere
ancora più precisi, `if ((err as any).code === 'non_autenticato' || (err as any).status === 401)`.
Il confronto per `status` è il più piccolo e non dipende dal testo.

**5. Rischio del fix.** Basso, ma il ramo oggi morto diventa vivo: su 401 l'utente perde `USER_ID` da
localStorage. Se un giorno un 401 arrivasse per una ragione diversa da «sessione assente» (es. una
singola rotta che risponde 401 per un token Trakt), si cancellerebbe l'identità a torto — oggi non
succede (`getProfile` è l'unica chiamata nel `.catch`, ed è `richiedeSessione`). Come accorgersene:
provando l'app con cookie `yaca_session` cancellato e verificando che si finisca su `LoginPage` con
localStorage pulito.

**6. Test.** Nessuna copertura: `tests/clientDomainGuard.test.js` controlla rotte e `?userId=`, non
questo. Test da scrivere: uno unitario su `handleResponse` (importando `api.ts` con `fetch` mockato) che
dica «un 401 con `{error:{code,message}}` produce `err.status === 401` e `err.code ===
'non_autenticato'`»: è il contratto su cui il fix si appoggia.

---

## B3 — 16 occorrenze di `text-[10px]`/`text-[11px]` in 6 file

**1. Verdetto: DA DECIDERE** (non è un bug: è una scelta di densità, con un'unica nota tecnica vera).

**2. Causa radice.** Le occorrenze, con il contesto (lette tutte):

| file:riga | che cosa è |
|---|---|
| `DashboardPage.tsx:361`, `:383` | etichette dei due estremi dello slider («Cupa / Tesa · Equilibrata · Leggera / Cozy») |
| `DashboardPage.tsx:541`, `:564` | le stesse etichette, superficie «Gusti» |
| `SettingsPage.tsx:452`, `:475` | le stesse etichette, terza copia della stessa UI |
| `DashboardPage.tsx:271` | pillola di stato `font-black uppercase` (badge) |
| `DashboardPage.tsx:425`, `:431` | lista e paragrafo esplicativo dentro un pannello diagnostico |
| `CreatorPanel.tsx:644`, `:660` | blocco tecnico `font-mono` (diagnostica AI, elenco `motivi`) |
| `CatalogItem.tsx:333`, `:352` | intestazione di sezione e metadati in `font-mono` |
| `PosterRow.tsx:81` | didascalia «I contenuti si aggiorneranno con la tua attività» |
| `TabNav.tsx:21`, `:33` | `text-[11px] sm:text-sm` — **responsive**: 11 px solo sotto `sm` |

14 su 16 sono testo secondario compatto per scelta (scala dello slider, badge, mono di diagnostica);
2 sono già responsive. Nessuna occorrenza è testo di lettura primaria.

**3. Impatto.** Nessun difetto funzionale. Due note vere: (a) le etichette degli estremi dello slider a
10 px, in `uppercase` e su mobile, sono il punto più tirato — è l'unico posto in cui la densità
compromette la lettura, perché quelle parole sono *istruzioni* («Cupa/Tesa», «Popolari/Mainstream»);
(b) sono px, non `rem`: non scalano con la dimensione del carattere impostata nel browser — è l'unico
rilievo oggettivo (WCAG non fissa un minimo, quindi non è una violazione).

**4. Fix minimo.** Se si decide che è un problema: `text-[10px]` → `text-[11px]` solo nelle due coppie
della scala (`DashboardPage.tsx:361,383`, `SettingsPage.tsx:452,475`); in alternativa px → `rem`
(`text-[0.6875rem]`) per rispettare lo zoom del testo. Se si decide che è densità voluta: niente.

**5. Rischio del fix.** Solo estetico: a 11 px le tre etichette possono non stare su una riga a 360 px
(`justify-between` senza `truncate`), e andrebbero a capo disallineandosi dagli estremi dello slider.

**6. Test.** Non testabile in modo utile (è CSS). L'unico presidio sensato sarebbe uno snapshot
visivo, che il repo non ha.

---

## B4 — due scrittori dello stesso slider

**1. Verdetto: CONFERMATO** (due scrittori, con `lost update` dimostrabile).

**2. Causa radice.** Gli scrittori sono **due**, e il secondo non sa del primo:

- **Scrittore A** — `frontend/src/components/pages/DashboardPage.tsx:129-146` e
  `frontend/src/components/pages/SettingsPage.tsx:80-97`: stato locale (`setTonalita/setNotorieta`) +
  debounce 500 ms + `api.configure({ sliders: {...} })`, cioè `POST /api/configurazione` con il solo
  campo `sliders`. Il server lo scrive in `settings.sliders` del profilo attivo
  (`src/api/configurazione.js:90`, `.../configure/profileProcessor.js:59-61`).
- **Scrittore B** — `frontend/src/app/page.tsx:211-240` («DB Sync — **UN SOLO SCRITTORE** (ticket 12)»):
  effetto con debounce 500 ms su `profiles` che manda `profilesToApiPayload(profiles)`
  (`frontend/src/lib/utils.ts:109,121,129` → `sliders` **dentro** il payload) + `flushConfigure`
  (`page.tsx:237-244`) usato da «Installa in Stremio» (`SettingsPage.tsx:119`,
  `onUpdateProfile(activeProfileId, { settings: {...settings} })` — cioè i `settings` che il client ha
  in memoria).

La sequenza che produce la doppia scrittura:

1. l'utente trascina lo slider in «Gusti» → dopo 500 ms **A** scrive `sliders` nuovi sul server;
2. **il client non ricarica `profiles`**: A aggiorna solo `configVersion` (`DashboardPage.tsx:139-141`,
   `page.tsx:551`), e nessun effetto rifà `getProfile` al cambio di `configVersion` (l'effetto di
   caricamento ha dipendenze `[isLoaded, setTraktToken, setTraktRefreshToken, pathname]`,
   `page.tsx:171`). Quindi `profiles[active].settings.sliders` in memoria resta il valore **vecchio**;
3. una qualsiasi altra modifica (toggle di un catalogo, rinomina, «Installa in Stremio») fa scattare
   **B**, che rimanda il payload intero con i `sliders` **vecchi** → il server sovrascrive quelli nuovi.

Effetti collaterali della stessa architettura: lo stato locale di A non si risincronizza mai dalle
props (solo `useState` iniziale, `DashboardPage.tsx:100-101`, `SettingsPage.tsx:76-77`), quindi dopo il
punto 3 la UI mostra un valore e il server ne ha un altro; e i timer non vengono cancellati allo
smontaggio (nessun cleanup: cambiando tab entro 500 ms la POST parte comunque).

**3. Impatto.** Lo slider «torna indietro» da solo: l'utente lo porta a 0,6, poi tocca un catalogo, e
dopo un reload il cursore è di nuovo a 0,4 — senza nessun messaggio. È il tipo di difetto che si
attribuisce al «motore che non capisce i gusti».

**4. Fix minimo.** Far passare A dal writer unico: nelle due copie di `handleSliderChange` sostituire il
blocco `api.configure({sliders})` (18 righe in `DashboardPage.tsx:128-146`, 18 in
`SettingsPage.tsx:79-97`) con `onUpdateProfile(activeProfileId, { settings: { ...settings, sliders:
{ tonalita, notorieta } } })` — la prop `onUpdateProfile` **esiste già** in entrambi i componenti
(`DashboardPage.tsx:37,80`, `SettingsPage.tsx:26,49`), e il debounce lo fa già `page.tsx:245-264`. Si
cancellano due `useRef`+`setTimeout` e un endpoint scrittore.

Perché questa e non «far ricaricare i profili dopo A»: quella sarebbe una seconda rete di sicurezza per
un secondo scrittore; il difetto è che i due scrittori esistono.

**5. Rischio del fix.** Due, entrambi concreti:

- l'effetto di `page.tsx:245-246` esce presto se `!userId || !stremioAuth`: con questa modifica i
  cursori **smetterebbero di salvarsi** per un account senza login Stremio (prima A funzionava comunque).
  Va verificato (o va tolta quella condizione per questo percorso) prima di togliere A;
- `updateProfile` (`frontend/src/hooks/useProfiles.ts:151-167`) **fonde** `settings` solo per il profilo
  `global`; per gli altri fa `{...p, ...updates}`, quindi `settings` va passato **intero** (`{...settings,
  sliders}`) o si perdono `onlyIta`/`kidsMode`.

Come accorgersene: trascinare lo slider, poi toccare un catalogo, poi ricaricare — il valore deve restare.

**6. Test.** Nessuna copertura: i test frontend sono assenti (`package.json` → jest su `tests/`, con
`frontend/src` importato solo da tre test, nessuno dei quali tocca `api.configure`). Test da scrivere:
uno su `profilesToApiPayload` + un test di componente che verifichi che **una sola** POST parta dopo un
drag (mock di `fetch`, `jest.useFakeTimers()`).

---

# Gruppo C — messaggi operativi

## C1 — `ops/yaca-doppiaggi.sh:7` — «79 pagine» invece di 87

**1. Verdetto: CONFERMATO.**

**2. Causa radice.** `ops/yaca-doppiaggi.sh:7` (*«scraping degli indici … (79 pagine)»*) contro
`services/doppiaggi-source/src/indici.js:24-46`, dove `KNOWN_PAGES` somma **87** voci
(film 27 + telefilm 25 + anim 32 + soap 3 = 87; il commento a `indici.js:23` lo dice: «87 pagine
totali»). Verificato contando le `Array.from` (24+24+24+6 = 78, + 9 pagine singole = 87).

**3. Impatto.** Chi legge il commento per stimare durata/rate-limit dello scraping sbaglia del 10% e,
soprattutto, chi lo usa per verificare «ho scaricato tutto» chiuderà a 79 convinto di aver finito.

**4. Fix minimo.** Una riga: `ops/yaca-doppiaggi.sh:7` → «87 pagine». Meglio ancora: togliere il numero
e lasciare il rimando a `KNOWN_PAGES` (un numero in un commento invecchia, una costante no).

**5. Rischio del fix.** Nessuno (solo un commento). Rischio dell'inazione: nessuno tecnico.

**6. Test.** Nessun test copre i commenti. Se si vuole un presidio: `node -e` non serve — basterebbe che
il numero non ci sia.

## C2 — `src/posters/drenaCodaPoster.js:56` — `systemctl status yaca-drena`, unità inesistente

**1. Verdetto: CONFERMATO.**

**2. Causa radice.** `src/posters/drenaCodaPoster.js:56` (*«`systemctl status yaca-drena` per vedere il
journal, `journalctl -u yaca-drena`»*). Le unità in `ops/` sono `yaca-poster-eventi.service` +
`.timer` (e `yaca-poster-gc`, `yaca-doppiaggi`, `yaca-backup`, `yaca-dump-backup`,
`yaca-anime-source-watchdog`): **`yaca-drena` non esiste**. La unit giusta è citata altrove nello stesso
file (`:52`, `EnvironmentFile=/srv/yaca/.env`) e in `ops/yaca-poster-eventi.service:36`.

**3. Impatto.** Il messaggio esce quando manca `ERDB_LOCAL_BASE`, cioè nel caso in cui l'operatore ha
*già* sbagliato configurazione. Il comando suggerito risponde `Unit yaca-drena.service could not be
found`: due errori invece di uno, e la diagnosi si ferma.

**4. Fix minimo.** Una riga, `src/posters/drenaCodaPoster.js:56` → `yaca-poster-eventi` in entrambi i
comandi (`systemctl status` e `journalctl -u`). Attenzione: è una unit `oneshot` con timer, quindi il
journal del *servizio* ha i giri passati — `journalctl -u yaca-poster-eventi` è corretto.

**5. Rischio del fix.** Nessuno. (Nota: cambiare il testo non cambia il comportamento exit 1.)

**6. Test.** Nessuna copertura del testo dei messaggi (`tests/` ha `codaEventi.test.js` e simili ma non
asserisce questo). Test da scrivere: inutile; se si vuole, un `grep` in CI che vieti `yaca-drena`.

## C3 — `ops/yaca-poster-eventi.service:35` — «timer da 5 minuti», è da 10

**1. Verdetto: CONFERMATO.**

**2. Causa radice.** `ops/yaca-poster-eventi.service:34` (*«il timer e' da 5 minuti»*) contro
`ops/yaca-poster-eventi.timer:8` — `OnCalendar=*-*-* *:00,10,20,30,40,50:00` (ogni 10 minuti; lo dice
anche il `Description` del timer, riga 2). Il commento è divergente dal file gemello: il rischio è che
qualcuno «aggiusti» il timer a 5 minuti per far tornare il commento.

**3. Impatto.** Un operatore che dimensiona `flock`/watchdog su un giro ogni 5 minuti sottostima
l'intervallo reale fra due giri; e chi legge il commento crede che due drenaggi possano sovrapporsi il
doppio di quanto non facciano.

**4. Fix minimo.** Una riga: `ops/yaca-poster-eventi.service:34` → «il timer e' da 10 minuti», oppure
togliere il numero e lasciare il riferimento al `.timer` (come già fa `Documentation=`).

**5. Rischio del fix.** Nessuno (contenuto di commento in una unit: non incide su systemd).

**6. Test.** Nessuno. Verifica manuale: `systemctl list-timers yaca-poster-eventi.timer`.

## C4 — `ops/server.env.example` — manca `ERDB_LOCAL_BASE`, avanza roba che nessuno legge

**1. Verdetto: CONFERMATO.**

**2. Causa radice.** Due fatti, entrambi verificati:

- `ERDB_LOCAL_BASE` è **letto** dal codice — `src/api/staticPosters.js:195`
  (`process.env.ERDB_LOCAL_BASE`), `src/posters/drenaCodaPoster.js:77` (`env.ERDB_LOCAL_BASE`) — e
  **passato** dalla unit (`ops/yaca-poster-eventi.service:36`, `-e ERDB_LOCAL_BASE=${ERDB_LOCAL_BASE}`),
  ma **non è in `ops/server.env.example`** (`grep -n ERDB_LOCAL_BASE ops/server.env.example` → niente;
  il file finisce a `:117` con `ERDB_CACHE_DIR`).
- `TORRENTIO_URL`, `PROXY_ADDON_URL`, `R2_ACCOUNT_ID`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY`,
  `R2_BUCKET` sono elencati (`:85,88,105-109`) e **nessun file li legge**: `grep -rn
  "TORRENTIO_URL\|PROXY_ADDON_URL" --include=*.js --include=*.sh --include=*.yml --include=*.service .`
  → zero risultati; per gli `R2_*` il codice legge solo `R2_DESTINATION` (usato dai due script bash via
  `rclone`), gli altri sono credenziali di `rclone.conf`.

**3. Impatto.** È il caso peggiore fra i quattro C: l'operatore che installa da `server.env.example`
ottiene un'istanza in cui **`/erdb-poster/<file>` e il drenatore non funzionano** (senza base ERDB ogni
poster è un 404, e il drenatore consuma i suoi 5 tentativi per evento — è scritto nel messaggio a
`drenaCodaPoster.js:49-54`), e in compenso riempie sei variabili che non fanno niente. Il `.env` è la
fonte di verità per `ops/yaca-poster-eventi.service:31` (`EnvironmentFile=-/srv/yaca/.env`).

**4. Fix minimo.** In `ops/server.env.example`: aggiungere una sezione con `ERDB_LOCAL_BASE` (con il
commento «la base COMPRENDE il token», come già dice `drenaCodaPoster.js:50-51`) e spostare i sei non
letti sotto la sezione esistente «VARIABILI DEPRECATE / NON PIÙ NECESSARIE» (`:112-117`).

**5. Rischio del fix.** Basso, ma `ERDB_LOCAL_BASE` contiene un token: va messo **vuoto** nell'example
(`ERDB_LOCAL_BASE=http://<host>:<porta>/<Tk-token>`) e documentato «segreto, chmod 600», come il file già
dice a riga 6.

**6. Test.** Nessun test verifica la coerenza `.env.example` ↔ `process.env.*`. Test da scrivere (utile,
economico): leggere `ops/server.env.example`, estrarre le chiavi, e confrontarle con l'insieme di
`process.env.<NOME>` trovato da un grep in `src/` + `index.js`: rosso su entrambe le direzioni
(mancante e orfana).

---

# Gruppo D — commenti e nomi che mentono

## D1 — `services/graph/runtime/engine.py:159` — il docstring dice v46, il codice carica v45

**1. Verdetto: CONFERMATO** (docstring sbagliato; **il codice è quello giusto**).

**2. Causa radice.** `services/graph/runtime/engine.py:159`: *«Se None, carica il default congelato:
`services/graph/data/v46/v46-triangolo.npz`»*; la riga **171** costruisce
`... / "data" / "v45" / "v45-triangolo.npz"`. Il test che fissa il comportamento è d'accordo col codice,
non col docstring: `services/graph/tests/test_runtime.py:48` — `assert engine.percorso.endswith("v45-triangolo.npz")`,
che passa (111 passed).

**3. Impatto.** Nessun difetto a runtime: il servizio non usa `Engine.carica`, usa
`Engine.carica_transizione` (`servizio.py:159-171`, che risolve `data/v46-transizione/`). Ma chi legge il
docstring per capire «quale grafo servo» si risponde V46, e chi deve rifare l'artefatto rigenera quello
sbagliato.

**4. Fix minimo.** Una riga di docstring: `engine.py:159` → `services/graph/data/v45/v45-triangolo.npz`.
Perché non l'altra strada (cambiare il codice a v46): cambierebbe cosa carica `Engine.carica` — romperebbe
`test_runtime.py:48` (e l'asserzione su `n == 76497`, se V46 ha un canone diverso) per allineare un
commento. Il fix deve essere il più piccolo, e il verso giusto è «il docstring descrive il codice».

**5. Rischio del fix.** Nullo. Rischio residuo: che v45/v46 confusi non siano solo un refuso ma la
traccia di una migrazione a metà — da chiarire a parte (`V46.md` dice «V46 promosso», e la transizione
servita è v46: la convivenza v45/v46 in `data/` è voluta ma va documentata una volta, non dedotta).

**6. Test.** `services/graph/tests/test_runtime.py:48` copre già il percorso. Test da scrivere: uno che
legga il docstring? No. Basta la correzione.

## D2 — `src/clients/tmdbBudget.js:55` — commento su un file cancellato

**1. Verdetto: CONFERMATO.**

**2. Causa radice.** `src/clients/tmdbBudget.js:55` — `SEARCH_NORMALIZER_RAM: 6 * 60 * 60 * 1000, // 6 ore
(AiQueryNormalizer resolutionCache)`. `src/stremio/providers/AiQueryNormalizer.js` **non esiste**:
`git log --all --diff-filter=D --name-only -- "*AiQueryNormalizer*"` → `5b05c8d4` *«mistral: rimosso dal
prodotto (ricerca e cataloghi non chiedono piu' un modello)»*. La costante è letta **solo** da
`tests/tmdbBudget.test.js:38` (che ne asserisce il valore): nessun consumatore vivo.

**3. Impatto.** Chi cerca `AiQueryNormalizer` dal commento non lo trova, e chi crede che quella TTL serva
a qualcosa non scopre che è un residuo. Il valore è pinnato da un test, quindi non è «morta per caso»:
è morta e qualcuno la tiene in vita.

**4. Fix minimo.** Due modifiche coerenti, minimo 2 righe: togliere il riferimento in
`tmdbBudget.js:55` (e, se si vuole essere onesti fino in fondo, togliere `SEARCH_NORMALIZER_RAM` da
`DECLARED_TTLS` e la sua asserzione in `tests/tmdbBudget.test.js:38`).

**5. Rischio del fix.** Nullo se la chiave non è letta altrove — verificato: `grep -rn
"SEARCH_NORMALIZER_RAM" --include=*.js .` dà solo `tmdbBudget.js:55` e il test. Se si toglie solo il
commento, resta una TTL orfana: meglio dichiararlo con un `// ponytail:` come fa il resto del repo.

**6. Test.** `tests/tmdbBudget.test.js:38` (che oggi *protegge* il residuo). Andrebbe rovesciato:
asserire che ogni chiave di `DECLARED_TTLS` sia letta da almeno un file di `src/`.

## D3 — `src/ricerca/registry.js:298`, `src/ricerca/ricercaUnificata.js:125` — commenti su `yaca_search_ai`

**1. Verdetto: CONFERMATO.**

**2. Causa radice.** `src/ricerca/registry.js:298-299` (*«`yaca_search_ai` e `yaca_search_standard`
passano dalla stessa funzione»*) e `src/ricerca/ricercaUnificata.js:125` (*«un solo percorso per
`yaca_search_standard` e `yaca_search_ai`»*). `yaca_search_ai` **non esiste più**: `grep -rn
"yaca_search_ai" src/` → solo quei due commenti. Il catalogo vivo è `yaca_search_standard`
(`src/stremio/manifest.js:207-208`, `src/catalog/catalogKind.js:21`), e il codice attorno al commento
usa `baseId !== 'yaca_search_standard'` (`registry.js:289`).

**3. Impatto.** Chi legge il commento cerca un secondo catalogo di ricerca che non c'è, e non capisce
che la «unificazione» è già avvenuta e che il superstite è uno solo.

**4. Fix minimo.** Due commenti, una riga ciascuno: togliere `yaca_search_ai` e dire «un solo catalogo
(`yaca_search_standard`), un solo percorso».

**5. Rischio del fix.** Nessuno.

**6. Test.** `tests/ricercaUnificata.test.js` copre il comportamento. Un test che vieti id di catalogo
inesistenti nei commenti è sproporzionato; se si vuole, è lo stesso grep-in-CI di C2.

## D4 — `tests/catalogTypeAndValidation.test.js:351` — «12 cataloghi hero», sono 20

**1. Verdetto: CONFERMATO.**

**2. Causa radice.** `tests/catalogTypeAndValidation.test.js:351` — nome del test *«Tutti i 12 cataloghi
hero di sistema superano la validazione»*. `HERO_SYSTEM_CATALOGS` ha **20** elementi (misurato:
`node -e 'require("./src/catalog/registry").HERO_SYSTEM_CATALOGS.length'` → 20; definito a
`src/catalog/registry.js:285`).

**3. Impatto.** Il test **passa** (itera sulla costante), quindi il numero nel nome non falsa l'esito: falsa
la lettura. Chi conta i cataloghi hero dal nome del test ne conta 8 di meno, e chi aggiunge un hero non
sa che questo test lo copre già.

**4. Fix minimo.** Il nome non deve contenere un numero: `'Tutti i cataloghi hero di sistema superano la
validazione'`, e se il conteggio conta davvero, asserirlo **dalla costante**:
`expect(HERO_SYSTEM_CATALOGS.length).toBeGreaterThan(0)` (o `toBe(20)` se il numero è un contratto — ma
allora va anche in un posto che non sia un titolo di test).

**5. Rischio del fix.** Basso: cambiare il nome di un test può rompere un filtro `-t`/`--testNamePattern`
usato a mano o in CI — verificato: nessun workflow (`.github/workflows/` = `deploy*.yml`) filtra per nome.

**6. Test.** È il test stesso. La variante da scrivere, se il numero è un contratto: un'asserzione
esplicita (e un commento che dica perché 20).

---

# Gruppo E — logica

## E1 — `src/profile/selettoriEffettivi.js:38-43` — `isKidsMode` calcolato e non restituito

**1. Verdetto: FALSO POSITIVO** (non c'è nessun lettore: è un calcolo inutile, non un bug).

**2. Causa radice.** `src/profile/selettoriEffettivi.js:38-43` calcola `const isKidsMode = Boolean(...)`;
l'oggetto ritornato alle righe **59-63** è `{ ...profileSelectors, ...requestSelectors, anime: animePolicy }`
— `isKidsMode` **non esce**. Ma nessuno lo aspetta: `grep -rn "selettoriEffettivi" src/ frontend/src
index.js` dà 6 consumatori e **nessuno** legge `.isKidsMode` da quell'oggetto:

| consumatore | cosa legge |
|---|---|
| `src/profile/context.js:112-121` | usa il risultato come `ctx.selettoriEffettivi` e calcola `kidsMode` **per conto suo**, righe 88-95 (duplicando la precedenza) |
| `src/indice/candidati.js:201-202` | `effectiveSelectors.anime` e **`ctx.kidsMode`** (campo separato del contesto) |
| `src/stremio/hybridServing.js:45-46` | `ctx.kidsMode` + `ctx.selettoriEffettivi` (solo `anime`) |
| `src/pool/index.js:599-600` | `context.selettoriEffettivi` → `typeSelectors` |
| `src/stremio/catalogHandler.js:86,176` | `context.selettoriEffettivi` + `activeProfileSettings.kidsMode` |
| `src/ricerca/door.js:53` | solo documentazione |

**3. Impatto.** Nessuno: il `kidsMode` che conta viaggia in `ctx.kidsMode`, calcolato due volte (in
`context.js:88-95` e dentro `selettoriEffettivi`). Il costo è la duplicazione della regola di precedenza:
due posti da tenere allineati, e niente che lo dica se divergono.

**4. Fix minimo.** Cancellare le righe 38-43 (il `const isKidsMode`), non aggiungerlo al ritorno. Perché
non restituirlo: (a) nessuno lo legge, quindi non serve; (b) `tests/profileDoor.test.js:23` e `:38`
asseriscono l'oggetto con `toEqual` **esatto** (`{anime:'neutral'}`, `{anime:'only', movie:true,
series:true}`): aggiungere una chiave fa fallire due test per un campo che nessuno usa; (c) restituirlo
*e* lasciare `context.js` che lo ricalcola creerebbe due verità sullo stesso dato — che è il difetto che
si vuole evitare. Se invece si preferisce una verità sola, il fix è più grande: `context.js:88-95`
dovrebbe leggere `resolvedSelectors.kidsMode` e `selettoriEffettivi` dovrebbe restituirlo — 2 file, 3 test
da aggiornare, e va deciso prima (perché `context.js` include `leve.kids` della modalità, che
`selettoriEffettivi` non conosce: le due regole **non sono** equivalenti).

**5. Rischio del fix.** Cancellare il `const` è a rischio zero (nessun effetto osservabile). Il rischio
vero è l'opposto: «ripararlo» restituendolo. Come accorgersene: `npx jest tests/profileDoor.test.js` deve
restare verde in entrambi i casi solo nel primo.

**6. Test.** `tests/profileDoor.test.js` (righe 20-73) copre la funzione e **fissa la forma esatta**
dell'oggetto: è già il test giusto, e dice che `isKidsMode` non deve uscire.

## E2 — `src/ricerca/pianificatore.js:84-86` — `voto = 8` finisce in `numero_non_valido`

**1. Verdetto: DA DECIDERE** (il difetto è reale; il fix implica una scelta di semantica).

**2. Causa radice.** `src/ricerca/pianificatore.js:84-86`:

```js
const COMPARATORE           = /^(<=|>=|<|>|≤|≥|=)$/;
const COMPARATORE_CON_NUMERO = /^(<=|>=|<|>|≤|≥|=)[-+.,0-9]+$/;
const PREFISSO_COMPARATORE   = /^(<=|>=|<|>|≤|≥)([-+]?[0-9]*[.,]?[0-9]+)$/;   // ← niente `=`
```

`=` è accettato dal tokenizzatore (`:425-426`, che lo accumula nel buffer del valore) e poi rifiutato
dall'interprete (`:233` non combacia → `:243` `COMPARATORE.test('= 8')`/`COMPARATORE_CON_NUMERO` falso
per lo spazio → cade a `:268` `numeroDa('= 8')` = `null` → `numero_non_valido`).

Verificato eseguendo il parser (non dedotto):

```
"voto = 8"   -> motivi: ["voto_numero_non_valido: = 8"], voto: null
"voto =8"    -> motivi: ["voto_numero_non_valido: =8"],  voto: null
"voto = 8.5" -> motivi: ["voto_numero_non_valido: = 8.5"], voto: null
"durata = 90"-> motivi: ["durata_numero_non_valido: = 90"], durata: null
"voto >= 8"  -> voto: [8, null], motivi: []
"voto 8"     -> voto: [8, null], motivi: []
"voto=8"     -> nessun operatore riconosciuto: diventa ricerca testuale "voto=8"
```

**3. Impatto.** `voto = 8` è una frase che un utente scrive (il `=` è la forma più comune per «uguale»),
e in **tutte** le sue varianti il filtro viene **buttato via in silenzio** e sostituito da un motivo
tecnico mostrato in UI: `CreatorPanel.tsx:659-661` stampa i `motivi` in un elenco ambra
(«· voto_numero_non_valido: = 8»). Il risultato è: la ricerca funziona ma senza il filtro che l'utente
credeva di aver messo — il difetto tipico «non dà errore, dà risultati sbagliati». Nota separata, stesso
file: `voto=8` (senza spazi) non viene nemmeno riconosciuto come operatore e diventa una ricerca
sul titolo, che è peggio (nessun motivo).

**4. Fix minimo.** Due strade, e vanno pesate perché `=` **non** significa `>=`:

- **(a) una lettera**: aggiungere `=` a `PREFISSO_COMPARATORE` (riga 86). `voto = 8` diventa
  `[8, null]`, cioè *almeno* 8 (il ramo `:238-240` manda `=` nel caso `[numero, null]`, come `>`).
  Costo: 1 carattere, 0 test rotti. Prezzo: si dice all'utente una cosa diversa da quella che ha chiesto
  — ma è lo stesso compromesso già accettato nel file per `>` (commento `:238-239`: *«`>` e `>=`
  coincidono qui: i filtri dell'indice conoscono solo gte/lte»*).
- **(b) una riga in più, semanticamente onesta**: aggiungere `=` alla regex **e** gestirlo nel ramo:
  `return { intervallo: verso === '=' ? [numero, numero] : (...), motivo: null }`. L'indice sa
  esprimere l'uguaglianza: `src/ricerca/compilatore.js:85-88` mappa `[min,max]` su
  `vote_average.gte` + `vote_average.lte`, quindi `[8,8]` è «esattamente 8» senza inventare niente.

Raccomandazione: **(b)** — costa una riga e non mente. Perché non «togliere `=` alle altre due»:
`=` in `COMPARATORE` è **portante**, non decorativo — è ciò che fa sì che il tokenizzatore (`:425`)
consumi l'`=` dentro il valore invece di lasciarlo come testo libero. Togliendolo, `voto = 8` diventerebbe
`voto: [8, null]` **più** il motivo `ignorato: =`: due modifiche a due regex per un risultato più
confuso, e si perderebbe il rifiuto esplicito di `voto = 7-9` (che oggi è un `numero_non_valido`
deliberato, commento `:242`).

**5. Rischio del fix.** Basso ma non nullo: con `=` mappato su `[8,8]`, `vote_average` è un float
(`8.0`) e l'uguaglianza esatta dipende dal confronto dell'indice (`gte`+`lte` su `8` esclude
`8.1`, che è il comportamento corretto ma potrebbe svuotare i risultati dove l'utente si aspettava
«8 e rotti»). Come accorgersene: `tests/pianificatore.test.js` — i casi a riga 143-176 vanno estesi con
`analizza('voto = 8')` → `[8, 8]`; se si sceglie (a), `[8, null]`, e va scritto nel nome del test che
`=` significa «almeno» (altrimenti fra sei mesi è un altro commento che mente).

**6. Test.** `tests/pianificatore.test.js:143-176` copre `<`, `<=`, `≤`, `>`, `>=`, `≥`, gli intervalli
aperti e i casi invalidi — **non** copre `=`. Test da scrivere: tre righe nello stesso `it`:
`analizza('voto = 8')`, `analizza('voto =8')`, `analizza('durata = 90')`.

---

# Gruppo F — rotte legacy (solo fotografia)

Nessuna proposta di rimozione: è una decisione di prodotto.

| rotta | dove è montata | raggiungibile oggi? | chi la chiama |
|---|---|---|---|
| `GET /api/tmdb/search/{multi,keyword,person,genre}` | `src/api/tmdb.js:8-99`, montato `index.js:181` (`app.use('/api', tmdbRoutes)`) | **sì** | **nessuno**: `frontend/src/lib/api.ts:5` vieta esplicitamente `/api/tmdb/*` nel client, e `grep` in `frontend/src` non trova chiamate. `docs/FRONTEND.md:244` la elenca già fra le «esposte ma non chiamate» |
| `POST /api/validate-tmdb-key` | `src/api/tmdb.js:102`, stesso mount | **sì** | **nessuno** dal client (`api.ts` usa `/api/configurazione/verifica`, `docs/FRONTEND.md:193-197`) |
| `GET /api/presets` | `index.js:184-196` (rotta inline, non un router) | **sì** | **nessuno**: il client usa `GET /api/configurazione/preset` (`api.ts:139-140`, `usePresets.ts:14`). `docs/FRONTEND.md:244` la elenca |
| `POST /trakt/device/code`, `POST /trakt/device/token` | `src/api/stremio.js:41-57`, `:59-90`, montate su `/` (`index.js:110`) | **sì** | **nessuno**: il flusso nuovo è `/api/auth/trakt/{code,token}` (`index.js:168-169`, `api.ts:111-116`). `docs/INTEGRATIONS.md:64` marca il vecchio come «superata il 17/10/2026» ma è **ancora vivo** — la marcatura è ottimistica, come dice bug.md |
| `GET /:userHandle/stream/:type/:id.json` (+ variante `/:configVersion/`) | `src/api/stremio.js:252-254`, stesso mount `/` | **sì**, risponde `200 {"streams": []}` | **nessuno dal manifest attuale**: `src/stremio/manifest.js:295-298` dichiara `resources: ['catalog','meta']`, quindi Stremio non chiede `stream`. Ma un'installazione **già presente** in un client Stremio ha in cache il manifest vecchio (`VERSIONE_MANIFEST = '1.4.0'`, `manifest.js:38`, e il commento `:32-37` spiega che Stremio usa la cache finché la versione non cambia): per quegli utenti la rotta **viene ancora chiamata** |

Sintesi della fotografia: quattro famiglie su cinque non hanno chiamanti nel repo; l'unica che può avere
traffico reale è `/stream/:type/:id.json`, e solo da manifest in cache su client di utenti già installati.
Nessuna di queste rotte è dichiarata nel manifest corrente.

---

# Rilievi collaterali (trovati durante la verifica, non presenti in `bug.md`)

1. **`py -m pytest tests` raccoglie zero test**, non 116: i 116 sono `services/graph/tests/`, che si
   raccolgono solo perché `pytest` dalla radice non ha `testpaths` e quindi scandisce anche `services/`.
   Conseguenza: `pytest tests/` non è una scorciatoia, è una suite vuota — e `docs/TESTING_UTILITIES.md:14,28`
   la propone come comando.
2. **`docs/TESTING_UTILITIES.md:65`** dichiara che `test_contratto_servizio.py` copre `/scaffali`: falso, copre
   `/raccomanda` (v1). La doc descrive la riparazione che non è mai stata fatta.
3. **`docs/TESTING_UTILITIES.md:20`** è già a conoscenza di A3 («`tests/test_micro_graph.py:22` importa
   ancora `graph.bubbles` (spostato in `_archivio-v10`)»): la nota è invecchiata lei stessa, perché
   l'archivio **non esiste più** (`5c3a2d28`).
4. **Nessun CI esegue pytest**: `.github/workflows/` contiene solo `deploy*.yml`. Ecco perché tre
   `ImportError` sono sopravvissuti dal 27/11 senza che nessuno lo sapesse.
5. **B4 ha una terza copia degli stessi slider**: `DashboardPage.tsx:361/383` (superficie modalità) e
   `:541/564` (superficie «Gusti») sono lo stesso controllo due volte nello stesso file, oltre alla copia
   in `SettingsPage.tsx`. Tre UI, due scrittori, una sola verità sul server.

---

REPORT: 14 confermati, 1 falso positivo, 2 da decidere — Gruppo A: A1 cancellare, A2 riparare (tagliare la sola sezione 5, righe 229-292), A3 cancellare; in tutti e tre i casi il codice che il test descriveva è stato rimosso deliberatamente (`a4daf7a3`, `9e6085b2`, `5c3a2d28`), non è una regressione.
QUALI: A1=CONFERMATO, A2=CONFERMATO, A3=CONFERMATO, B1=CONFERMATO, B2=CONFERMATO, B3=DA DECIDERE, B4=CONFERMATO, C1=CONFERMATO, C2=CONFERMATO, C3=CONFERMATO, C4=CONFERMATO, D1=CONFERMATO, D2=CONFERMATO, D3=CONFERMATO, D4=CONFERMATO, E1=FALSO POSITIVO, E2=DA DECIDERE
