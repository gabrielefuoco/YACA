# La Ricerca

Questo documento descrive come YACA trasforma una richiesta dell'utente (da Stremio, dall'autocomplete web o dal creator di cataloghi) in una pagina di risultati, quali operatori di sintassi esistono, come vengono risolti su indici locali e grafo, e quali rotte rispondono.

> **Superata il 26/11/2026** (mappa `ricerca-senza-llm`): **nessun LLM entra più nel percorso di ricerca o di anteprima cataloghi.** Rimossi il client `src/ai/`, il router Mistral (`src/ricerca/router.js`), `src/ricerca/aiAdapter.js`, `src/ricerca/prompts.js`, `src/stremio/providers/AiQueryNormalizer.js`, le cache `ai_prompt`/`ai_discovery`, il secondo catalogo `yaca_search_ai`, la dipendenza `@mistralai/mistralai` e la chiave `MISTRAL_API_KEY`/`MISTRAL_MODEL` da schema, UI e configurazione. La frase scritta dall'utente è un **programma deterministico**.

Componenti del modulo [src/ricerca/index.js](../src/ricerca/index.js):

* [pianificatore.js](../src/ricerca/pianificatore.js): parser deterministico (`analizza` puro, `risolvi` async con risolutori iniettati, `pianifica` multi-riga).
* [risolutori.js](../src/ricerca/risolutori.js): risolutori reali (`lessico_it` + `sorelle-affini.json`, `people.db`, `semiTitoli`, `watch_providers_it` su DuckDB, `generi.js`).
* [compilatore.js](../src/ricerca/compilatore.js): intenti → filtri dell'indice (`compilaIntento`, `compilaIntenti`, `eseguiPiano`, `eseguiPiani` con consensus e vicini da `POST /vicini`).
* [ricercaUnificata.js](../src/ricerca/ricercaUnificata.js): percorso unico per Stremio (`cercaUnificata`, `ricercaLocale`, `candidatiLocali`).
* [fusione.js](../src/ricerca/fusione.js): fusione e deduplica Tier 1 / Tier 2 / nomi appresi (`mergeLocalWithTier2`, `fondiEOrdina`).
* [door.js](../src/ricerca/door.js): porta dell'autocomplete web (`cerca`).
* [registry.js](../src/ricerca/registry.js): registro delle sei fonti (`findSourceForCatalog`, `findSourcesForSearch`, `serveCatalogoScritto`).
* [semiTitoli.js](../src/ricerca/semiTitoli.js): indice in RAM per la risoluzione dei titoli (`simili` e riparazione testo vuoto).
* [tier2Search.js](../src/ricerca/tier2Search.js), [tier2Enrich.js](../src/ricerca/tier2Enrich.js), [learnedNames.js](../src/ricerca/learnedNames.js): coda lunga FTS5, arricchimento bounded e archivio nomi italiani appresi.

---

## 1. La Sintassi Esplicita (Parser Deterministico)

Il parser ([pianificatore.js:43-65](../src/ricerca/pianificatore.js#L43-L65)) riconosce gli operatori come **parole-prefisso** esatte (niente fuzzy sugli operatori per evitare collisioni come `tema`/`team`, niente due punti). Una riga produce un intento; più righe (nel creator di cataloghi) producono più intenti fusi col consensus. Le virgole separano i valori per gli operatori di tipo `lista` (in OR, tranne `simili` che sono semi della stessa diffusione).

### Elenco completo degli operatori ([`OPERATORI`](../src/ricerca/pianificatore.js#L43-L65))

| Operatore (e forme accettate) | Tipo | Valori ammessi | Esempio |
| :--- | :--- | :--- | :--- |
| `simili` (`simile`) | `lista` | Uno o più titoli (risolti da `semiTitoli`) | `simili interstellar, arrival` |
| `titolo` | `valore` | Testo libero sul titolo (combinabile con altri filtri) | `titolo batman anno 1989` |
| `generi` (`genere`) | `lista` | I 19 generi TMDB (o sinonimi italiani) | `generi horror, commedia` |
| `tema` (`temi`) | `lista` | Genere (provato per primo) o keyword (IT/EN) | `tema horror, navi, natalizi` |
| `cast` (`attore`, `attori`) | `lista` | Una o più persone (qualsiasi ruolo in `people.db`) | `cast leonardo dicaprio` |
| `regista` (`registi`, `autore`, `creatore`, `crew`) | `lista` | Film: `director`; Serie: `creator` (ripiego `director`) | `regista nolan, villeneuve` |
| `anno` (`anni`) | `valore` (numerico) | `1997` · `1990-2000` · `1990 2000` · `80` · `'80` · `80s` · `80-90` · `1980-89` | `anno 1980-1989` |
| `voto` (`voti`) | `numero` | `7+` · `7-9` · `-4` · `4-` · `7` · `7.5+` · `< 7` · `> 7` · `<= 6` · `≥ 8` | `voto 7+` |
| `durata` | `numero` | Minuti: `90-120` · `90-` · `-150` · `< 90` · `> 150` · `≤ 90` | `durata 90-150` |
| `eta` (`certificazione`) | `valore` | Fasce (`G`, `PG`, `PG-13`, `R`, `T`, `VM14`, `VM18`, `6+`, `14+`, `18+`, `NC-17`) o età/intervalli (`6`, `0-6`, `6-14`) | `eta PG-13` · `eta 0-6` |
| `senza` (`escludi`) | `lista` | Esclusione di `genere` o `tema` (ricorda il tipo tra virgole; se parola è un genere, esclude il genere) | `senza genere horror, commedia senza tema splatter` |
| `su` (`piattaforma`, `provider`, `servizio`) | `valore` | Nome piattaforma streaming (catalogo IT) | `su netflix` |
| `lingua` | `valore` | Nome italiano ([`LINGUE`](../src/ricerca/pianificatore.js#L98-L114)) o codice ISO 639-1 | `lingua giapponese` · `lingua ja` |
| `paese` (`nazione`) | `valore` | Nome italiano ([`PAESI`](../src/ricerca/pianificatore.js#L117-L133)) o codice ISO 3166-1 | `paese giappone` · `paese JP` |
| `anime` | `flag` | Nessun valore: attiva il filtro anime (`F.animeOf`) | `anime tema isekai` |
| `ordina` (`ordine`) | `valore` | `popolarita`/`popolare` · `voto`/`voti` · `data`/`recente`/`uscita` · `incasso` | `ordina voto` |

### Regole sintattiche e semantiche

- **Nessun operatore = ricerca testuale sul titolo**: una stringa senza operatori (es. `batman`) attiva `modo: 'testo'` ([pianificatore.js:438-440](../src/ricerca/pianificatore.js#L438-L440), [compilatore.js:151-152](../src/ricerca/compilatore.js#L151-L152)).
- **Testo residuo con operatori**: tutto ciò che non appartiene a nessun operatore viene scartato e segnalato nei `motivi` (`ignorato: <testo>`) ([pianificatore.js:441-443](../src/ricerca/pianificatore.js#L441-L443)). Gli operatori numerici (`anno`, `voto`, `durata`) accettano solo token compatibili e non inghiottono parole successive ([pianificatore.js:420-431](../src/ricerca/pianificatore.js#L420-L431)).
- **Intervalli `anno` e `voto`/`durata`**: [`interpretaAnno`](../src/ricerca/pianificatore.js#L181-L211) richiede cifre complete o a 2 cifre (anni `< 30` diventano `20xx`, `>= 30` `19xx`); forme aperte come `1990-` o `-1999` non sono ammesse (`anno_non_valido`), a differenza di `voto`/`durata` dove [`interpretaIntervallo`](../src/ricerca/pianificatore.js#L227-L269) accetta estremi aperti (`90-`, `-120`) e comparatori (`<`, `<=`, `≤`, `>`, `>=`, `≥`, `=`). Poiché l'indice conosce solo `>=` e `<=`, `>` coincide con `>=` e `<` con `<=`.
- **Virgole e match più lungo**: per gli operatori di tipo `lista`, [`risolviLista`](../src/ricerca/pianificatore.js#L505-L535) prova prima l'unione più lunga dei frammenti separati da virgola e scende, così un titolo con virgola come *Amici miei, atto II* resta unito anziché fermarsi su *Amici miei*.
- **Operatori singoli (`tipo: 'valore'`)**: `su`, `lingua`, `paese`, `eta`, `ordina`, `anno`, `titolo` tengono un singolo valore per intento; una ripetizione (o una virgola su `su`) emette `operatore_ripetuto: <chiave>` ([pianificatore.js:360-363](../src/ricerca/pianificatore.js#L360-L363)).
- **Età a fasce**: [`interpretaEta`](../src/ricerca/eta.js#L35-L56) mappa numeri e intervalli numerici sulla fascia canonica più stretta (`0-6` → `6+`, `12` → `pg-13`) per confrontare correttamente i diversi sistemi di classificazione nel dump.
- **Generi nelle serie**: Horror (`27`), Thriller (`53`), Musica (`10402`) e Film TV (`10770`) sono marcati `soloFilm` in [`GENERI_TMDB`](../src/ricerca/generi.js#L16-L45) perché TMDB non li usa sulle serie TV; nelle ricerche `series` ripiegano sulla keyword omonima, dichiarando `genere_degradato_a_tema` se chiesti con `generi` ([pianificatore.js:593-606](../src/ricerca/pianificatore.js#L593-L606)).
- **Chiavi canoniche in `OPERATORI`** ([pianificatore.js:43-65](../src/ricerca/pianificatore.js#L43-L65)): nell'intento intermedio (`grezzo`), i 16 operatori corrispondono alle chiavi `simile_a` (`lista`), `persone` (`lista`), `tema` (`lista`), `generi` (`lista`), `anno` (`tipo: 'valore'`, con guardia token `OPERATORI_NUMERICI.anno` a `:72`), `anime` (`flag`), `provider` (`valore`), `lingua` (`valore`), `paese` (`valore`), `testo` (`valore`), `crew` (`lista`), `voto` (`numero`), `durata` (`numero`), `eta` (`valore`), `senza` (`lista`), `ordina` (`valore`).

> [!NOTE]
> **Trappola sul comparatore `=` in `pianificatore.js`**: in tokenizzazione (`analizza`), [`COMPARATORE`](../src/ricerca/pianificatore.js#L84) e [`COMPARATORE_CON_NUMERO`](../src/ricerca/pianificatore.js#L85) riconoscono `<=`, `>=`, `<`, `>`, `≤`, `≥` **e `=`** accumulandoli nel buffer (`:426`). Tuttavia, in [`interpretaIntervallo`](../src/ricerca/pianificatore.js#L227-L269), [`PREFISSO_COMPARATORE`](../src/ricerca/pianificatore.js#L86) (`/^(<=|>=|<|>|≤|≥)([-+]?[0-9]*[.,]?[0-9]+)$/`) **non** include `=`: di conseguenza `voto = 7` o `voto =7` cade nel controllo delle righe `:243-245` e viene rifiutato con `voto_numero_non_valido`. Solo `<`, `<=`, `≤`, `>`, `>=`, `≥` sono accettati da `interpretaIntervallo` (`:240`).

---

## 2. Regole di Risoluzione (Lessico → `people.db` → Grafo → Titoli)

Tutti i risolutori in [src/ricerca/risolutori.js](../src/ricerca/risolutori.js) caricano le risorse pigramente alla prima chiamata e non sollevano eccezioni.

1. **Generi ([`generi.js`](../src/ricerca/generi.js))**: dizionario dei 19 generi TMDB con sinonimi italiani e mapping `idTv` per le serie; ammette un refuso a distanza Levenshtein `<= 1` per parole di almeno 4 lettere.
2. **Concetti (`tema`, [`risolviConcetto`](../src/ricerca/risolutori.js#L196-L228))**:
   1. **Lessico italiano esatto** ([`lessico_it.js`](../src/ricerca/lessico_it.js): 193 voci curate italiano → keyword inglese, verificabili contro il dump con [scripts/qa/check-lessico.js](../scripts/qa/check-lessico.js));
   2. **Refuso sul lessico italiano** (Levenshtein `<= 1` sotto 8 caratteri, `<= 2` da 8 caratteri in su: [`sogliaPer`](../src/ricerca/risolutori.js#L49-L54));
   3. **Nome di keyword inglese esatto/normalizzato** (`keywordIds.keywordIdForName`, mappa costruita da DuckDB in `buildDfCache`);
   4. **Refuso sul nome inglese** ([`keywordPerRefuso`](../src/ricerca/risolutori.js#L110-L124) su indice di prefissi 2–3 caratteri in RAM).
   > [!IMPORTANT]
   > **Perché il lessico italiano viene prima della keyword esatta**: TMDB contiene anche keyword sporche o in italiano con pochissimi titoli (es. `natale` id `327871` o il refuso `horor`). Mettere il nome esatto prima del lessico farebbe filtrare quelle keyword restituendo zero risultati invece di `christmas` / `horror` ([risolutori.js:200-216](../src/ricerca/risolutori.js#L200-L216)).
   - **Espansione con il grafo ([`espandiConcetto`](../src/ricerca/risolutori.js#L163-L177))**: sull'ancora risolta, legge l'artefatto precalcolato [src/data/sorelle-affini.json](../src/data/sorelle-affini.json) (costruito offline da [scripts/build-sorelle-affini.js](../scripts/build-sorelle-affini.js) incrociando `catalog.duckdb` e i cluster L1 di [src/data/hierarchical_graph.json](../src/data/hierarchical_graph.json): tiene solo sorelle con `>= 15%` di sovrapposizione e `>= 3` titoli in comune). Aggiunge fino a `RICERCA_ESPANSIONE_MAX` sorelle (default `4`; `RICERCA_ESPANSIONE=0` la spegne). Ciò che non è nell'artefatto non viene espanso.
3. **Persone (`cast`, `regista`, [`risolviPersona`](../src/ricerca/risolutori.js#L258-L265) / [`risolviCrew`](../src/ricerca/risolutori.js#L277-L280))**: interroga `people.db` via `PeopleSearchClient.search(..., { limit: 1, minTitoli: 2 })`. Restituisce **una sola persona** (la più popolare) per evitare che omonimi o doppiatori inquinino i risultati. `regista` filtra `director` sui film, e `creator` (con ripiego su `director`) sulle serie.
4. **Titoli (`simili` e riparazione testo, [`semiTitoli.js`](../src/ricerca/semiTitoli.js))**: carica in RAM `id`, titolo, titolo originale e `vote_count` da `movies`/`tv` tramite `indice.queryRaw` (e invalida la cache automaticamente se cambia `indice.identita()` dopo uno swap del daemon: [semiTitoli.js:417-430](../src/ricerca/semiTitoli.js#L417-L430)). Risolve in tre passaggi: match a confine di parola (`tokenIndice` + prefissi), titolo scritto attaccato (`compatti`, >= 6 char), refuso Levenshtein (>= 5 char). Vince il titolo con più `vote_count`, oppure il match esatto se raggiunge almeno il 5% (`QUOTA_ESATTO = 0.05`) dei voti del più visto ([semiTitoli.js:395-404](../src/ricerca/semiTitoli.js#L395-L404)).
5. **Provider (`su`, [`mappaProvider`](../src/ricerca/risolutori.js#L317-L339))**: interroga una volta `watch_providers_it` (`$.flatrate`) in DuckDB; `scegliProvider` matcha per nome esatto, prefisso o inclusione (fino a 3 ID per coprire varianti come *Amazon Prime Video*).

### Dove si decide l'ordine di risoluzione (`file:riga`)

- **Ordine fra operatori in `risolvi`** ([pianificatore.js:575-649](../src/ricerca/pianificatore.js#L575-L649)): `lingua` / `paese` (`:575-582`) → `provider` (`:583-586`) → `generi` (`genereRisolto` poi fallback `risolutori.concetto` con `genere_degradato_a_tema`, `:593-606`) → `tema` (`genereRisolto` per primo a `:609`, poi `risolutori.concetto` a `:614`) → `persone`, `crew`, `simile_a` via `risolviLista` (`:623-625`) → `senza` (`:628-649`, dove `interpretaSenza` a `:293` promuove a `genere` una voce senza prefisso riconosciuta da `genereDaNome`).
- **Ordine interno a `risolviConcetto`** ([risolutori.js:196-228](../src/ricerca/risolutori.js#L196-L228)): `concettiDaNome` esatto su `lessico_it` (`:204-205`) → fuzzy su `chiaviLessico()` (`:211-216`, `sogliaPer` a `:49-54`) → `keywordIdForName` esatto (`:218-219`) → `keywordPerRefuso` su indice prefissi 3/2 caratteri (`:110-124,221-225`); ogni ramo passa l'ancora a `espandiConcetto` (`:163-177`) su `sorelle-affini.json`.
- **Ordine interno a `people.db` (`risolviPersona` / `risolviCrew`)**: [`risolviPersona`](../src/ricerca/risolutori.js#L258-L265) chiama `PeopleSearchClient.search(valore, { limit: 1, ruolo, minTitoli: 2 })`; [`risolviCrew`](../src/ricerca/risolutori.js#L277-L280) per `series` prova prima `ruolo: 'creator'` e ripiega su `ruolo: 'director'` (`:279`). In [`PeopleSearchClient.search`](../src/indice/people.js#L405-L435) si esegue prima FTS5 (`:418-420`), poi `_ricercaFuzzy` su `people_words` se FTS5 dà 0 righe (`:426-428`), poi `_aggrega` (`:430`) e infine il filtro `titoli >= minTitoli` (`:434`).
- **Ordine interno a `semiTitoli.cercaSeme`** ([semiTitoli.js:359-405](../src/ricerca/semiTitoli.js#L359-L405)): match per token+prefissi (`:359`) → match compatto senza spazi (`MIN_UNITE = 6`, `:361-384`) → correzione Levenshtein (`correggiQuery`, `:386-391`); sceglie per `vote_count` massimo o match esatto con `>= 0.05` (`QUOTA_ESATTO`) dei voti del primo (`:395-401`).

---

## 3. Il Percorso Unico di una Query

```mermaid
graph TD
    A["Richiesta Stremio: yaca_search_standard (+ skip)"] --> B["CatalogHandler (bypassa cache) → CatalogRouter → cercaUnificata"]
    B --> C["pianifica(): parser + risolutori → intenti[] + motivi[]"]
    C --> D["compilaIntenti(): filtri indice + modo"]
    D -->|"1 intento, solo testo"| E["ricercaLocale(): DuckDB FTS (Tier 1) + FTS5 (Tier 2, skip=0) + learned_names (skip=0)"]
    E -->|"0 risultati a skip=0"| E2["Riparazione via semiTitoli → id esatto"]
    E --> F["enrichTier2Items (max 5 concorrenti, 3500 ms) + learnNames"]
    D -->|"filtri (discovery)"| G["getDuckDbCatalogFromFilters (DuckDB SQL)"]
    D -->|"semi (simili X)"| H["POST /vicini (matrice vicini-top100.npz, cap 100) → idratazione DuckDB"]
    H -->|"grafo giù / vuoto"| H2["Ripiego colonna recommendations (+ consensus se multi-seme)"]
    D -->|"più righe (multi-intento)"| I["Esecuzione parallela finestra 0..skip+cap + applyConsensusScoring"]
    F --> J["Pagina Stremio (CATALOG_PAGE_SIZE, default 20)"]
    G --> J
    H --> J
    H2 --> J
    I --> J
```

### Dettagli esecutivi

- **Modo `testo`** ([`ricercaLocale`](../src/ricerca/ricercaUnificata.js#L86-L109), [`candidatiLocali`](../src/ricerca/ricercaUnificata.js#L33-L80)):
  1. Interroga DuckDB Tier 1 (`{ _search: q }`), SQLite FTS5 Tier 2 (solo a `skip === 0`) e `learned_names.db` (solo a `skip === 0`).
  2. Fonde e deduplica per ID TMDB tramite [`mergeLocalWithTier2`](../src/ricerca/fusione.js#L42-L63): i locali vincono sempre e mantengono il proprio ordine BM25; i Tier 2 arrivano con `_tier2: true`, seguiti dai nomi appresi.
  3. Se a `skip === 0` il risultato è vuoto, [`semiTitoli.risolviSemeDettagliato`](../src/ricerca/semiTitoli.js#L462-L471) tenta di riparare grafie imprecise (es. *spiderman*, *batmn*) e pesca il titolo per ID.
  4. [`enrichTier2Items`](../src/ricerca/tier2Enrich.js#L172-L222) arricchisce in-place i soli item `_tier2: true` chiamando `getTmdbMetaDetails(..., { skipEpisodes: true })` (concorrenza 5, budget `3500` ms) e salva fire-and-forget i titoli italiani in [`learnedNames.js`](../src/ricerca/learnedNames.js) (`learned_names.db`, tetto `20.000` righe, potatura a `18.000`).
- **Modo `filtri`** ([`eseguiPiano`](../src/ricerca/compilatore.js#L249-L298)): compila l'intento in filtri dell'indice senza filtri impliciti nascosti (nessun `vote_count >= 75` né whitelist di lingue). Se è presente `text_search` insieme ad altri filtri e la pagina 0 è vuota, ripara il solo `text_search` via `semiTitoli` mantenendo intatti gli altri vincoli e dichiara `testo_riparato: ...` ([compilatore.js:280-294](../src/ricerca/compilatore.js#L280-L294)).
- **Modo `semi` (`simili X`)** ([`semiDaGrafo`](../src/ricerca/compilatore.js#L188-L233), [`eseguiSemi`](../src/ricerca/compilatore.js#L308-L329)):
  - Invia tutti i semi (fino a 5) in una singola chiamata `POST /vicini` ([services/graph/servizio.py:434-520](../services/graph/servizio.py#L434-L520)) con `cap: 100` e timeout `RICERCA_GRAFO_TIMEOUT_MS` (default `4000` ms). Il servizio legge `vicini-top100.npz` (normalizzato per riga: ogni seme versa `1,0` di massa; *misura del 26/11/2026*: ~0,02 ms per 1 seme, ~0,8 ms per 3 semi).
  - Gli ID restituiti vengono idratati da DuckDB (`tmdbIds`, `uniqueById: true`, conservando tutti gli altri filtri dell'intento) e riordinati **secondo il punteggio del grafo**.
  - Se il grafo è irraggiungibile o non restituisce vicini validi nel dump, ripiega sulla colonna `recommendations` del parquet (e su `applyConsensusScoring` con più semi), emettendo il motivo `simile:grafo` o `simile:colonna`.
- **Multi-intento** ([`eseguiPiani`](../src/ricerca/compilatore.js#L359-L383)): esegue ogni riga sempre da `skip = 0` fino a `skip + cap`, poi fonde con `applyConsensusScoring` e taglia `[skip, skip + cap)`.

### Limiti, comportamento oltre soglia e chi applica lo `skip`

| Percorso / Modo (`file:riga`) | Limite / Cap | Cosa succede oltre | Chi applica `skip` |
|---|---|---|---|
| Stremio `testo` ([`ricercaUnificata.js:33-80,188-200`](../src/ricerca/ricercaUnificata.js#L33-L80)) | `PRESET_PAGE_SIZE = CATALOG_PAGE_SIZE` (default `20`, `:26`); Tier 2 `TIER2_PAGE_SIZE = 20` ([`tier2Search.js:30`](../src/ricerca/tier2Search.js#L30)); nomi appresi `LEARNED_PAGE_SIZE = 5` ([`tier2Search.js:34`](../src/ricerca/tier2Search.js#L34)) | `cercaUnificata` taglia a `PRESET_PAGE_SIZE` (`:200`); Tier 2, `learned_names` e riparazione `semiTitoli` girano **solo a `skip === 0`** (`:60-64`); per `skip > 0` rispondono solo i locali Tier 1 | DuckDB via `LIMIT ? OFFSET ?` ([`compiler.js:87`](../src/indice/compiler.js#L87)); `ricercaUnificata` azzera Tier 2/learned se `skip > 0` (`:60-61`) |
| Stremio `filtri` ([`compilatore.js:269-294`](../src/ricerca/compilatore.js#L269-L294)) | `cap` (da `cercaUnificata`: `PRESET_PAGE_SIZE`, default `20`) | Nessuna paginazione extra; riparazione `semiTitoli` sul solo `text_search` attiva **solo a `skip === 0`** (`:270`) | DuckDB via `LIMIT ? OFFSET ?` ([`compiler.js:134`](../src/indice/compiler.js#L134)) |
| Stremio `semi` via grafo ([`compilatore.js:188-233`](../src/ricerca/compilatore.js#L188-L233)) | Massimo **5 semi** (`:190`); `SEMI_CAP = 100` vicini da `POST /vicini` (`:167,199`) | Oltre i `100` vicini (o oltre l'ultimo vicino rimasto dopo i filtri) `ordinati.slice(skip, skip + cap)` restituisce `[]`; se `ordinati.length === 0` (`:230`) `semiDaGrafo` torna `null` e ripiega su `recommendations` | `semiDaGrafo` in JS con `ordinati.slice(skip, skip + cap)` (`:232`) dopo aver idratato `0..skip+cap` (e l'eventuale coda fino a `100` se i filtri tagliano) |
| Stremio `semi` ripiego colonna ([`compilatore.js:312-328`](../src/ricerca/compilatore.js#L312-L328)) | Massimo **5 semi** (`:312`); risultato tagliato a `cap` (`:328`) | Con 1 seme ritorna la pagina di DuckDB (`:319`); con `> 1` semi fonde le liste col consensus e taglia `fusi.slice(0, cap)` (`:328`) | DuckDB su ciascuna chiamata `cerca(..., skip, cap)` (`:316`) |
| Multi-intento ([`compilatore.js:359-383`](../src/ricerca/compilatore.js#L359-L383)) | Finestra `skip + cap` per ogni piano (`:372`) | Esegue ogni piano da `0` a `skip + cap`, fonde con `applyConsensusScoring` e taglia `[skip, skip + cap)` (`:382`) | `eseguiPiani` in JS (`:382`), forzando `skip: 0` verso i singoli piani (`:373`) |
| Post-fetch filter ([`catalogHandler.js:215-287`](../src/stremio/catalogHandler.js#L215-L287)) | `TARGET_PAGE_SIZE = CATALOG_PAGE_SIZE` (`:215`); `MAX_PAGES = Math.ceil(TARGET_PAGE_SIZE / 20) + 3` (`4` pagine con default `20`, `:217`) | Se `hasPostFetchFilter` è attivo (`kidsMode`, `animeSelector` `exclude`/`only`, `isAnimeCatalog`), cicla al massimo `MAX_PAGES` o fino a `batch.length < 20` (`:278`) e taglia a `TARGET_PAGE_SIZE` (`:287`) | `catalogHandler` avanza `currentSkip += batch.length` (`:279`) partendo da `skip` (`:252`) |
| Autocomplete web `door.cerca` ([`door.js:76,227`](../src/ricerca/door.js#L76)) | Default `cap = 20`, clamp `[1, 100]` (`:76`) | Nessuna paginazione; taglia `finalItems.slice(0, limit)` (`:227`) dopo `kidsMode` (`:214-220`) | Nessuno (`door.cerca` non accetta `skip`) |

---

## 4. Cache e Cataloghi Scritti

- **Nessuna cache di risultati per la ricerca**: [`catalogHandler.js:349-350`](../src/stremio/catalogHandler.js#L349-L350) bypassa `cache.leggi` quando `extra?.search` è valorizzato. Restano le cache L1/L2 dei metadati TMDB (`tmdb_details_raw`, usata dall'arricchimento Tier 2) e la cache dei cataloghi non di ricerca.
- **Cataloghi scritti in sintassi** ([AddonConfig.js:26-29](../src/models/AddonConfig.js#L26-L29), [registry.js:65-98,311-338](../src/ricerca/registry.js#L65-L98)): i cataloghi personalizzati salvano `testo` (forma leggibile) e `intenti` (snapshot compilato); al serving `aiDiscoverySourceEntry` delega a `serveCatalogoScritto` usando lo stesso `compilaIntenti`/`eseguiPiani` della ricerca.
- **Retrocompatibilità**: i cataloghi salvati prima del 26/11/2026 (formato `queries`) e le liste manuali (`manual_list`) continuano a essere serviti tramite `executeUniversalPipeline` in [AiDiscoveryProvider.js](../src/stremio/providers/AiDiscoveryProvider.js#L129-L246) (che mantiene il nome file storico ma non contiene più chiamate AI).

---

## 5. Rotte Esposte e Degrado Dichiarato

| Canale / Rotta | File:riga | Cosa espone | Degrado |
| :--- | :--- | :--- | :--- |
| **Stremio Addon** (`GET /:userHandle/catalog/:type/:id/:extra.json`) | [src/api/stremio.js:128-197](../src/api/stremio.js#L128-L197) | Catalogo unico `yaca_search_standard` (`YACA: Ricerca (tema · cast · anno · simili)`, movie/series, con `search` e `skip`: [manifest.js:28,207-208](../src/stremio/manifest.js#L28)) e cataloghi preset/custom/scritto | Risponde sempre HTTP 200 `{ metas }` (lista vuota su query vuota, nessuna condizione o errore DB). Pagina di default `CATALOG_PAGE_SIZE` = **20** ([src/config.js:14](../src/config.js#L14)) |
| **Autocomplete Web** (`GET /api/ricerca?tipo=...&q=...`) | [src/api/ricerca.js:20-57](../src/api/ricerca.js#L20-L57) → [door.js:59-237](../src/ricerca/door.js#L59-L237) | Ricerca tipizzata (`titolo`, `genere`, `keyword`, `persona`) dietro sessione | `400` se `tipo` mancante/invalido; `503` se `keyword`/`persona` senza `TMDB_API_KEY` globale; `titolo` fonde indice locale + TMDB `/search/multi` (kidsMode applicato prima del taglio); `genere` ripiega sui 19 generi locali; `door.cerca` non solleva mai e traccia `motivi[]` |
| **Anteprima Creator** (`POST /api/configurazione/anteprima`) | [src/api/configurazione.js:46-198](../src/api/configurazione.js#L46-L198) → [compilaTesto](../src/ricerca/index.js#L89-L106) | Compila `testo` in `{ name, type, testo, intenti, queries, motivi, items, cards, total }` dietro sessione (nessuna chiave Mistral richiesta) | `400` se testo vuoto; altrimenti risponde sempre con le card disponibili e i `motivi` esposti in UI |
| **Proxy TMDB Autocomplete (legacy)** (`GET /api/tmdb/search/{multi,keyword,person,genre}`) | [src/api/tmdb.js:8-99](../src/api/tmdb.js#L8-L99) · [index.js:181](../index.js#L181) | Ricerche dirette su TMDB con `TMDB_API_KEY` globale (sostituita nel frontend da `/api/ricerca?tipo=...`, ancora montata senza chiamanti attivi) | `500` se chiave mancante o errore TMDB |

### Tabella di degrado del percorso deterministico

Nessuna funzione di `pianifica`, `compilaIntenti`, `eseguiPiani`, `cercaUnificata` o `door.cerca` solleva eccezioni:

| Condizione / Guasto | Comportamento e `motivi[]` |
| :--- | :--- |
| Query vuota o priva di vincoli | `items: []`, `query_vuota` o `nessuna_condizione` |
| Testo libero insieme a operatori | Testo residuo scartato, `ignorato: <testo>` |
| Valore non risolto (`tema`, `genere`, `cast`, `regista`, `simili`, `provider`, `lingua`, `paese`, `ordina`) | Valore scartato; il resto della query resta valido e il motivo viene registrato (`tema_non_riconosciuto: X`, `regista_non_risolto: X`, `titolo_non_risolto: X`, …) |
| Anno / voto / durata / età non validi o valore mancante | Vincolo ignorato con motivo (`anno_non_valido: X`, `voto_numero_non_valido: X`, `eta_non_valida: X`, `valore_mancante: X`) |
| Genere inesistente sulle serie TV (`generi horror`) | Ripiega sulla keyword omonima, `genere_degradato_a_tema: <valore>` |
| Indice `people.db` assente o illeggibile | `risolviPersona`/`risolviCrew` torna `null` → `persona_non_risolto` / `regista_non_risolto` |
| Indice FTS5 Tier 2 o `learned_names.db` assenti | La ricerca testuale continua sui soli titoli DuckDB Tier 1 (log una volta sola) |
| Arricchimento Tier 2 lento (> 3500 ms) | Restituisce i titoli già pronti e lascia gli altri grezzi (si completano in cache al giro dopo) |
| Servizio grafo (`/vicini`) giù o semi fuori canone | Ripiega su colonna `recommendations` del parquet (`simile:colonna` al posto di `simile:grafo`) |
| DuckDB non pronto o errore indice | Lista vuota + `errore_indice` |

---

## 6. Variabili d'Ambiente Rilevanti

| Variabile | Scopo | Default / Note |
| :--- | :--- | :--- |
| `CATALOG_PAGE_SIZE` | Numero di titoli per pagina di catalogo e ricerca | `20` ([src/config.js:14](../src/config.js#L14)) |
| `RICERCA_GRAFO_TIMEOUT_MS` | Timeout chiamata `POST /vicini` al servizio grafo | `4000` ms ([compilatore.js:160](../src/ricerca/compilatore.js#L160)) |
| `RICERCA_ESPANSIONE` / `RICERCA_ESPANSIONE_MAX` | Espansione dei temi con `sorelle-affini.json` | Attiva (`1`), max `4` sorelle (`0` la spegne) ([risolutori.js:38-42](../src/ricerca/risolutori.js#L38-L42)) |
| `TMDB_API_KEY` | Metadati/arricchimento Tier 2 e autocomplete TMDB | Residuale per la ricerca locale |
| `DUCKDB_PATH` / `DUCKDB_STAGING_PATH` / `DUCKDB_CHECK_INTERVAL_MS` | Percorso DB DuckDB, staging `.new` e intervallo stat per riapertura post-swap | Default in `TMDB_DUMP_DIR`, check `10000` ms ([duckDbStore.js:27-56](../src/indice/duckDbStore.js#L27-L56)) |
| `PEOPLE_DB` / `LEARNED_NAMES_DB` | Override percorsi `people.db` e `learned_names.db` | Default accanto ai parquet in `TMDB_DUMP_DIR` |
| `MISTRAL_API_KEY` / `MISTRAL_MODEL` | **Non più usate** | Rimosse insieme al percorso LLM (26/11/2026) |
