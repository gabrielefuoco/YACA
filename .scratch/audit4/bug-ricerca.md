# Audit Bug Hunt — `src/ricerca/**` e `src/indice/{filters,duckDbProvider}.js`

Riepilogo: **7 blocker**, **12 should-fix**, **1 nit** (20 findings totali, ordinati per severità).

---

### 1. [blocker] `candidatiLocali` ignora `skip` su Tier 2 e `learnedNames` (`skip` oltre la fine ripete la stessa pagina all'infinito)
- **Path:** `src/ricerca/ricercaUnificata.js:48-60` (e `src/ricerca/ricercaUnificata.js:184-196`)
- **Input:** `candidatiLocali({ q: 'inception', type: 'movie', skip: 999999, limit: 20 })` (o `cercaUnificata` con `skip >= totaleLocali` su una query testuale che ha match Tier 2 / nomi appresi).
- **Cosa vede l'utente:** `getDuckDbCatalogFromFilters` riceve `skip`, mentre `searchTier2(q, { type, limit })` e `searchLearnedTitles(q, { type, limit: limiteImparati })` non ricevono alcun `skip`. Superati i risultati locali, `cercaUnificata` restituisce all'infinito gli stessi risultati Tier 2 + nomi appresi a ogni pagina (`skip=40`, `skip=60`, `skip=999999`), e duplica elementi Tier 2 tra la pagina di transizione e la successiva.
- **Comportamento atteso:** Pagina vuota `[]` quando `skip` supera il totale dei risultati disponibili e paginazione coerente sull'elenco fuso.
- **Verifica Node:**
  ```
  skip=999999 count: 6 names: [ 'Tier2 1', 'Tier2 2', 'Tier2 3', 'Tier2 4', 'Tier2 5', 'Learned 1' ]
  ```

### 2. [blocker] Controllo truthy su `0` in `buildPresetFromFilters` elimina silenziosamente i filtri `voto 0-0` e `durata 0-0`
- **Path:** `src/indice/duckDbProvider.js:64-72`
- **Input:** `'voto 0-0'` (`voto <= 0`), `'durata 0-0'` (`durata <= 0`), `'voto 0'`, `'durata 0'`.
- **Cosa vede l'utente:** `compilaIntento` produce `{"vote_average.gte":0,"vote_average.lte":0}` o `{"with_runtime.gte":0,"with_runtime.lte":0}`, ma `if (q['vote_average.lte'])` e `if (q['with_runtime.lte'])` scartano `0` perché falsy. Il `where` risulta `[]` e viene restituito l'intero catalogo popolare (film con voto 8+ e durata > 90 min) invece di `vote_average <= 0` o `[]` (`BETWEEN 1 AND 0`).
- **Comportamento atteso:** Controllare `!== undefined && q[...] !== null` (come alle righe 74-75) così lo `0` raggiunge `F.minScore`/`F.maxScore`/`F.minRuntime`/`F.maxRuntime`.
- **Verifica Node:**
  ```
  voto 0-0 compilato: {"modo":"filtri","filtri":{"vote_average.gte":0,"vote_average.lte":0},"semi":[],"motivi":[]}
  voto 0-0 SQL where: []
  durata 0-0 compilato: {"modo":"filtri","filtri":{"with_runtime.gte":0,"with_runtime.lte":0},"semi":[],"motivi":[]}
  durata 0-0 SQL where: []
  ```

### 3. [blocker] Riparazione `text_search` in `eseguiPiano` scarta tutti gli altri filtri (`anno`, `genere`, `voto`, `eta`, `senza`)
- **Path:** `src/ricerca/compilatore.js:280-290`
- **Input:** `'titolo spiderman anno 1990'` (o qualsiasi `titolo <testo riparabile>` combinato con altri vincoli che danno 0 risultati).
- **Cosa vede l'utente:** La prima query con `{ text_search: 'spiderman', 'primary_release_date.gte': '1990-01-01', ... }` torna `[]`. `eseguiPiano` ripara `'spiderman'` nell'id `557` (*Spider-Man*, 2002) e richiama `cercaLocale({ ids: [557] }, ...)` alla riga 284 **senza** il resto di `piano.filtri`: restituisce *Spider-Man (2002)* per una query che chiedeva `anno 1990`.
- **Comportamento atteso:** Passare `{ ...piano.filtri, ids: [riparato.id] }` (rimuovendo `text_search`) così restano attivi `anno`, `genere`, `voto`, `eta`, `senza`, ecc.
- **Verifica Node:**
  ```
  B calls: [{"text_search":"spiderman","primary_release_date.gte":"1990-01-01","primary_release_date.lte":"1990-12-31"},{"ids":[557]}]
  B result: {"items":[{"id":"tmdb:557","name":"Spider-Man (2002)"}],"motivi":["testo_riparato: spiderman → spider man"]}
  ```

### 4. [blocker] Operatore fallito/non risolto scartato in silenzio quando combinato con un altro operatore valido
- **Path:** `src/ricerca/pianificatore.js:560-674`, `src/ricerca/compilatore.js:138-152`, `src/ricerca/ricercaUnificata.js:145-180`
- **Input:** `'simili filmche_nonesiste_xyz anno 2020'` (oppure `'genere finto anno 2020'`, `'cast nessuno999 anno 2020'`, `'su finto anno 2020'`).
- **Cosa vede l'utente:** `pianifica` lascia `intento.simile_a = []` e mette `titolo_non_risolto` in `motivi`. Poiché `anno` è valorizzato, `haCondizioni` è `true` e `compilaIntento` passa a `modo: 'filtri'` col solo filtro `anno 2020`. `cercaUnificata` logga `motivi` su console e restituisce a Stremio solo `items[]`: l'utente vede tutti i film popolari del 2020 invece di una pagina vuota o errore.
- **Comportamento atteso:** Un vincolo esplicito fallito (soprattutto `simili`, `cast`, `regista`, `genere`, `tema`, `provider`, valori invalidi) non deve allargare silenziosamente la ricerca al resto dei filtri.
- **Verifica Node:**
  ```
  pianifica: {"intenti":[{"generi":[],"anno":[2020,2020],...,"simile_a":[],...}],"motivi":["titolo_non_risolto: filmche_nonesiste_xyz"]}
  compilato: {"modo":"filtri","filtri":{"primary_release_date.gte":"2020-01-01","primary_release_date.lte":"2020-12-31"},"semi":[],"motivi":[]}
  ```

### 5. [blocker] Separazione globale delle virgole corrompe i decimali italiani (`voto 7,5` -> `>= 5`) e tronca `titolo` con virgole
- **Path:** `src/ricerca/pianificatore.js:353`, `src/ricerca/pianificatore.js:228`, `src/ricerca/pianificatore.js:58`
- **Input:** `'voto 7,5'`, `'durata 90,5'`, `'titolo Amici miei, atto II'`.
- **Cosa vede l'utente:** `originale.replace(/,/g, ' , ')` spezza `7,5` in `['7', ',', '5']`: `grezzo.voto` prima diventa `'7'`, poi viene sovrascritto da `'5'` (`operatore_ripetuto: voto`), restituendo `voto >= 5` invece di `>= 7.5` (rendendo irraggiungibile `.replace(/,/g, '.')` in `interpretaIntervallo`). Analogamente `titolo Amici miei, atto II` sovrascrive `'Amici miei'` con `'atto II'`.
- **Comportamento atteso:** Non spezzare `,` dentro numeri decimali (`\d,\d`) né dentro `titolo` (`tipo: 'valore'`).
- **Verifica Node:**
  ```
  --- 1. voto 7,5 ---
  {"grezzo":{...,"voto":[5,null],...},"testo":null,"motivi":["operatore_ripetuto: voto"]}
  --- 8. titolo Amici miei, atto II ---
  {"grezzo":{...,"testo":"atto II",...},"testo":null,"motivi":["operatore_ripetuto: testo"]}
  ```

### 6. [blocker] `semiDaGrafo`: concatenazione stringa su `skip + cap` (`"20" + 20 = "2020"`) e `slice` negativo
- **Path:** `src/ricerca/compilatore.js:210`, `src/ricerca/compilatore.js:232`
- **Input:** `eseguiPiano` (`modo: 'semi'`) con `skip = '20'`, `cap = 20` su 100 vicini (quando entra il ramo `tailIds`), oppure `skip = -5`.
- **Cosa vede l'utente:** Alla riga 232 `ordinati.slice(skip, skip + cap)` usa `skip` non convertito a numero: `'20' + 20` diventa `'2020'`, restituendo **79 risultati** invece di `cap = 20`. Con `skip = -5`, `slice(-5, 15)` restituisce la coda dell'array invece di `[]` o offset 0.
- **Comportamento atteso:** Normalizzare `skip = Math.max(0, Math.floor(Number(skip) || 0))` e `cap = Math.max(0, Math.floor(Number(cap) || 0))` prima di `slice`.
- **Verifica Node:**
  ```
  C skip="20" cap=20 returned count: 79 first/last: tmdb:22 tmdb:100
  ```

### 7. [blocker] Valori `NaN` / non numerici non validati raggiungono i parametri e la stringa SQL DuckDB
- **Path:** `src/indice/compiler.js:88-89, 129`; `src/indice/duckDbProvider.js:64-72, 100-156`; `src/indice/filters.js:2, 20, 68, 95-104, 139`
- **Input:** `compileQuery(preset, 'abc', 20)`; `buildPresetFromFilters({ with_genres: 'Action' })`; `buildPresetFromFilters({ with_cast: '123|abc' })`; `buildPresetFromFilters({ 'vote_average.gte': 'abc' })`.
- **Cosa vede l'utente:** `compileQuery` passa `NaN` come parametro `OFFSET ?`; `duckDbProvider` interpola `NaN` direttamente nella SQL (`"genres" LIKE '%"id":NaN,%'`, `"cast" LIKE '%"id":NaN,%'`) o stringhe non quotate (`"vote_average" >= abc`). DuckDB fallisce e `duckDbProvider.js:397` cattura l'errore restituendo silenziosamente `[]` senza `motivo`.
- **Comportamento atteso:** Validare `Number.isFinite` / interi positivi per `skip`, `limit`, ID e soglie numeriche prima di generare SQL.
- **Verifica Node:**
  ```
  with_genres Action: ["((\"genres\" LIKE '%\"id\":NaN,%' OR \"genres\" LIKE '%\"id\":NaN}%' OR \"genres\" LIKE '%\"id\": NaN,%' OR \"genres\" LIKE '%\"id\": NaN}%'))"]
  with_cast 123|abc: ["((\"cast\" LIKE '%\"id\":123,%' ... OR (\"cast\" LIKE '%\"id\":NaN,%' ...))"]
  compileQuery('abc', 20) params[1] isNaN: true
  ```

---

### 8. [should-fix] `compileQuery` ignora sempre `preset.orderBy` quando è presente `_fts` (`titolo X ordina voto`)
- **Path:** `src/indice/compiler.js:92`
- **Input:** `'titolo batman ordina voto'` (o `ordina data`, `ordina incasso`).
- **Cosa vede l'utente:** `compilatore` produce `modo: 'filtri'` con `text_search: 'batman'` e `sort_by: 'vote_average.desc'`; `duckDbProvider` calcola `preset.orderBy = '"vote_average" DESC, "vote_count" DESC'`, ma `compileQuery` con `ftsClause` forza `ORDER BY exactTitle ASC, match_bm25 DESC, id ASC`, ignorando `ordina` senza alcun `motivo`.
- **Comportamento atteso:** Rispettare `preset.orderBy` quando `sort_by` è richiesto esplicitamente, o dichiarare un `motivo` di incompatibilità.
- **Verifica Node:**
  ```
  preset.orderBy: "vote_average" DESC, "vote_count" DESC
  compiled SQL: SELECT * FROM movies WHERE ... ORDER BY CASE WHEN ... THEN 0 ELSE 1 END ASC, fts_main_movies.match_bm25(id, ?) DESC, id ASC LIMIT ? OFFSET ?
  ```

### 9. [should-fix] `semiDaGrafo`, `eseguiSemi` (multi-seme) ed `eseguiPiani` (multi-riga) ignorano `ordina`
- **Path:** `src/ricerca/compilatore.js:222`, `src/ricerca/compilatore.js:319-323`, `src/ricerca/compilatore.js:373-377`
- **Input:** `'simili interstellar ordina voto'`, `'simili interstellar, inception ordina data'`, oppure multi-riga `'genere horror ordina voto\ntema zombie ordina voto'`.
- **Cosa vede l'utente:** In `semiDaGrafo`, la riga 222 riordina secondo `headIds` (ordine del grafo) buttando l'ordinamento SQL; in `eseguiSemi` multi-seme ed `eseguiPiani`, `fusi.sort(...)` forza `consensusBonus` poi `popularity`, ignorando `sort_by` senza `motivo`. (Inoltre `eseguiSemi` multi-seme applica `skip` prima del consensus alle righe 311-312, ripetendo il difetto H5).
- **Comportamento atteso:** Applicare `sort_by` quando richiesto o emettere un `motivo` esplicito.

### 10. [should-fix] Inconsistenza schema/parser su `provider` (e `lingua`/`paese`): tipizzato `valore` singolo invece che `lista`
- **Path:** `src/ricerca/pianificatore.js:53-55, 307, 583-586` vs `src/ricerca/compilatore.js:127-130` e `src/indice/duckDbProvider.js:77-98, 143-152`
- **Input:** `'su netflix, prime'`, `'lingua italiano, francese'`, `'paese italia, francia'`.
- **Cosa vede l'utente:** Sia `compilatore.js` (`intento.provider.map(String).join('|')`) sia `duckDbProvider.js` supportano liste OR separate da `|`, ma `pianificatore.js` dichiara `provider`, `lingua` e `paese` come `tipo: 'valore'` e `intentoVuoto().provider = null`. La virgola scarta `'netflix'` / `'italiano'` / `'italia'` emettendo `operatore_ripetuto` e filtrando solo il secondo valore.
- **Comportamento atteso:** Dichiarare `provider` (e `lingua`/`paese` se multi-valore OR) con `tipo: 'lista'`.
- **Verifica Node:**
  ```
  su netflix, prime: {"grezzo":{...,"provider":"prime",...},"motivi":["operatore_ripetuto: provider"]}
  lingua italiano, francese: {"grezzo":{...,"lingua":"francese",...},"motivi":["operatore_ripetuto: lingua"]}
  ```

### 11. [should-fix] `ordina` senza valore inghiotte l'operatore successivo (`ordina genere horror` -> vuoto)
- **Path:** `src/ricerca/pianificatore.js:393-397`
- **Input:** `'ordina genere horror'`, `'ordina anno 2020'`.
- **Cosa vede l'utente:** `dentroOrdina && buffer.length === 0` cattura qualsiasi token dopo `ordina`, anche un operatore reale (`genere`, `anno`), poi `ordina` (non numerico) inghiotte anche il resto (`horror`, `2020`). L'intera query fallisce con `ordine_non_riconosciuto: genere horror` + `nessuna_condizione` invece di segnalare `valore_mancante: ordina` ed eseguire `genere horror`.
- **Comportamento atteso:** Accettare un token operatore dentro `ordina` solo se presente in `ORDINI` (es. `voto`, `data`), altrimenti chiudere `ordina` con `valore_mancante: ordina`.
- **Verifica Node:**
  ```
  ordina genere horror: {"grezzo":{...,"generi":[],"ordina":null,...},"motivi":["ordine_non_riconosciuto: genere horror"]}
  ```

### 12. [should-fix] `voto = 7` e `durata = 90` rifiutati nonostante `COMPARATORE` includa `=`
- **Path:** `src/ricerca/pianificatore.js:84-86, 233-245`
- **Input:** `'voto = 7'`, `'voto =7'`, `'durata = 90'`.
- **Cosa vede l'utente:** `COMPARATORE` (riga 84) e `COMPARATORE_CON_NUMERO` (riga 85) accettano `=`, quindi `analizza` accumula `'= 7'`, ma `PREFISSO_COMPARATORE` (riga 86) omette `=` e la riga 243 scarta il valore con `voto_numero_non_valido: = 7`.
- **Comportamento atteso:** Includere `=` in `PREFISSO_COMPARATORE` mappandolo a `[n, n]` oppure rimuovere `=` da `COMPARATORE`.
- **Verifica Node:**
  ```
  voto = 7: {"grezzo":{...,"voto":null,...},"motivi":["voto_numero_non_valido: = 7"]}
  ```

### 13. [should-fix] Confronto stringhe su `anno` non zero-padded (`900-2000`, `0900`), `1980s` errato e `1990 2000` rotto
- **Path:** `src/ricerca/pianificatore.js:185-211, 428`, `src/ricerca/compilatore.js:122-123`, `src/indice/duckDbStore.js:592, 600`
- **Input:** `'anno 900-2000'`, `'anno 0900'`, `'anno 1980s'`, `'anno 1990 2000'`.
- **Cosa vede l'utente:**
  - `release_date` / `first_air_date` sono `VARCHAR` (`duckDbStore.js:592,600`), ma `compilatore.js` formatta `${da}-01-01` senza `padStart(4, '0')`: `'anno 900-2000'` genera `'900-01-01' .. '2000-12-31'`, dove lessicograficamente `'9' > '2'` e `'1995-...' >= '900-01-01'` è falso (0 risultati).
  - `'anno 1980s'` ignora la `s` finale e restituisce `[1980, 1980]` anziché `[1980, 1989]`.
  - `'anno 1990 2000'` (documentato a riga 174 e 185) scarta `2000` alla riga 428 (`ignorato: 2000`) e diventa `[1990, 1990]`.
- **Comportamento atteso:** Zero-padding a 4 cifre (o rifiuto anni < 1000), decennio `[1980, 1989]` per `1980s`, e supporto/rimozione coerente di `YYYY YYYY`.
- **Verifica Node:**
  ```
  anno 900-2000: {"modo":"filtri","filtri":{"primary_release_date.gte":"900-01-01","primary_release_date.lte":"2000-12-31"},...}
  anno 1980s: {"grezzo":{...,"anno":[1980,1980],...},"motivi":[]}
  anno 1990 2000: {"grezzo":{...,"anno":[1990,1990],...},"motivi":["ignorato: 2000"]}
  ```

### 14. [should-fix] Operatori `lista` vuoti e `senza genere` vuoto non emettono `valore_mancante`
- **Path:** `src/ricerca/pianificatore.js:370-373, 286-288`
- **Input:** `'genere anno 2020'`, `'tema genere'`, `'senza genere anno 2020'`, `'simili anno 2020'`.
- **Cosa vede l'utente:** `chiudiValore()` emette `valore_mancante` solo per `tipo === 'valore' || 'numero'`, mai per `lista`; inoltre `interpretaSenza(['genere'])` scarta `'genere'` senza aggiungere alcun motivo. L'utente riceve tutti i film del 2020 con `motivi: []` invece di sapere che `genere`/`senza genere` era vuoto.
- **Comportamento atteso:** Dichiarare `valore_mancante: <chiave>` anche per operatori `lista` vuoti e per `senza genere`/`senza tema` privi di argomento.
- **Verifica Node:**
  ```
  genere anno 2020: {"grezzo":{...,"generi":[],"anno":[2020,2020],...},"motivi":[]}
  senza genere anno 2020: {"grezzo":{...,"senza":[],"anno":[2020,2020],...},"motivi":[]}
  ```

### 15. [should-fix] `eseguiPiani` non valida `skip` negativo (`skip = -5` restituisce coda risultati; `skip = -30` causa `LIMIT` negativo)
- **Path:** `src/ricerca/compilatore.js:360-378`
- **Input:** `eseguiPiani([p1, p2], { skip: -5, cap: 20 })` o `{ skip: -30, cap: 20 }`.
- **Cosa vede l'utente:** `finestra = skip + cap` diventa `15` e `fusi.slice(-5, 15)` restituisce gli ultimi 5 elementi invece dei primi/nessuno; con `skip = -30`, `cap` diventa `-10` e DuckDB riceve `LIMIT -10` fallendo in silenzio.
- **Comportamento atteso:** `const skip = Math.max(0, Math.floor(Number(opzioni.skip) || 0))`.
- **Verifica Node:**
  ```
  D skip=-5 cap=20 returned count: 5 ids: [ 'tmdb:11', 'tmdb:12', 'tmdb:13', 'tmdb:14', 'tmdb:15' ]
  ```

### 16. [should-fix] Percorsi silenziosi di `catch` senza `motivo` (`errore_indice` irraggiungibile e `risolviProvider` muto)
- **Path:** `src/indice/duckDbProvider.js:391-400`, `src/ricerca/compilatore.js:291-293, 312`, `src/ricerca/risolutori.js:370-378`, `src/ricerca/ricercaUnificata.js:48-75`
- **Input:** Errore SQL/DuckDB in `getDuckDbCatalogFromFilters`, errore `mappaProvider()` in `risolviProvider`, o eccezione in `candidatiLocali` / `eseguiSemi`.
- **Cosa vede l'utente:** `duckDbProvider.js:397` cattura qualsiasi eccezione DuckDB e restituisce `[]`, rendendo morto il `catch` di `eseguiPiano` (`compilatore.js:292` `errore_indice`); `risolviProvider` cattura e torna `null` (mostrato come `provider_non_risolto` anziché `risolutore_in_errore`); `candidatiLocali` e `eseguiSemi` (`cerca(...).catch(() => [])`) ingoiano gli errori senza `motivo`.
- **Comportamento atteso:** Distinguere errori tecnici dell'indice/risolutore con un `motivo` esplicito anziché confonderli con "nessun risultato".

### 17. [should-fix] Limiti e certificazioni TV mancanti: `eta 18-6`, `eta tv-14`, `voto 10.5`, `anno 2099`
- **Path:** `src/ricerca/eta.js:27-55`, `src/indice/filters.js:11-16`, `src/ricerca/pianificatore.js:181-269`
- **Input:** `'eta 18-6'`, `'eta tv-14'` (`type=series`), `'eta 14+'` (`type=series`), `'voto 10.5'`, `'anno 2099'`.
- **Cosa vede l'utente:**
  - `'eta 18-6'` non controlla `da <= a` e diventa silenziosamente `'6+'`.
  - `ETICHETTE` / `ETA_RANK` mancano dei rating TV (`TV-Y`, `TV-Y7`, `TV-G`, `TV-PG`, `TV-14`, `TV-MA`): `'eta tv-14'` è rifiutato e `'eta 14+'` esclude serie con `content_rating = 'TV-14'`/`'TV-PG'`.
  - `'voto 10.5'` e `'anno 2099'` non emettono alcun `motivo` di fuori-intervallo (a differenza di `eta 99` che emette `eta_non_valida: 99`).
- **Comportamento atteso:** Validare intervalli invertiti su `eta`, mappare le fasce TV su `type=series`, e dichiarare motivi per `voto > 10` e `anno` oltre la finestra sensata.
- **Verifica Node:**
  ```
  eta 18-6: {"eta":"6+","motivo":null}
  eta tv-14: {"eta":null,"motivo":"eta_non_valida: tv-14"}
  voto 10.5: {"grezzo":{...,"voto":[10.5,null],...},"motivi":[]}
  anno 2099: {"grezzo":{...,"anno":[2099,2099],...},"motivi":[]}
  ```

### 18. [should-fix] Controllo `type === 'series'` inconsistente in `risolviCrew`, `semiDaGrafo` e `risolviSemeDettagliato` esclude `type === 'tv'`
- **Path:** `src/ricerca/risolutori.js:277-280`, `src/ricerca/compilatore.js:189`, `src/ricerca/semiTitoli.js:463`
- **Input:** `creaRisolutori({ type: 'tv' })` con `'regista nolan'`, oppure `eseguiPiano` (`modo: 'semi'`) con `type: 'tv'`.
- **Cosa vede l'utente:** Mentre `compilatore.js:55`, `generi.js:56` e `duckDbProvider.js:21` accettano `type === 'series' || type === 'tv'`, questi tre punti testano solo `type === 'series'`. Con `type: 'tv'`, `regista nolan` risolve Christopher Nolan (`director`, 525) ma il compilatore filtra `with_created_by: 525` (0 serie) invece di Jonathan Nolan (`creator`, 527); grafo e semi cercano su `movies` invece di `tv`.
- **Comportamento atteso:** Uniformare `const isTv = type === 'series' || type === 'tv'`.

### 19. [should-fix] `ordina incasso` su `type=series` ripiega silenziosamente su popolarità senza `motivo`
- **Path:** `src/ricerca/compilatore.js:111-116`, `src/catalog/catalogSorting.js:178`
- **Input:** `'ordina incasso'` con `type: 'series'`.
- **Cosa vede l'utente:** La tabella `tv` non ha colonna `revenue` (`src/indice/tier1Promotion.js:55-64`). Il compilatore passa `sort_by: 'revenue.desc'` senza `motivo`, e `catalogSorting.js:178` applica `S.POPULAR` (`popularity DESC`) in silenzio.
- **Comportamento atteso:** Dichiarare un `motivo` (es. `ordine_non_applicabile_serie: incasso`) quando `ordina incasso` viene usato su `series`.

---

### 20. [nit] `semiTitoli`: titoli `< 3` caratteri (`Up`, `It`, `Us`) irrisolvibili e omonimi esatti scelti per ordine di inserimento invece che per popolarità
- **Path:** `src/ricerca/semiTitoli.js:35, 332, 400-401`
- **Input:** `'simili Up'`, `'simili It'`, oppure `'simili Dune'` quando l'indice contiene *Dune* (1984, 2500 voti) prima di *Dune* (2021, 12000 voti).
- **Cosa vede l'utente:** `Up` e `It` restituiscono `null` (`query.length < MIN_LUNGHEZZA`); su omonimi esatti `candidati.find(c => c.esatto)` prende il primo che supera il 5% dei voti del massimo, ignorando un secondo match esatto con molti più voti.
- **Comportamento atteso:** Permettere match esatti anche per titoli di 2 caratteri, e tra più `esatto: true` scegliere quello con più `voti`.
- **Verifica Node:**
  ```
  cercaSeme("Up"): null
  cercaSeme("It"): null
  cercaSeme("Dune"): {"id":3,"titolo":"dune","voti":2500}
  ```
