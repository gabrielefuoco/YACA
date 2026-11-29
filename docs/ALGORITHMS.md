# Algoritmi di Scoring e Merging

Questo documento illustra nel dettaglio gli algoritmi, i modelli matematici e le logiche di fusione implementate in YACA per la generazione e la personalizzazione dei cataloghi.

Le logiche di calcolo e raccomandazione si trovano principalmente in:
*   [src/profile/ProfileScorer.js](../src/profile/ProfileScorer.js): Core engine di scoring per l'affinità dei contenuti (vettoriale, bayesiano e cap di diversità).
*   [src/profile/ProfileBuilder.js](../src/profile/ProfileBuilder.js): Sincronizzazione della cronologia (`WatchHistory`) e stato di sync dei profili.
*   [src/profile/vectorElements.js](../src/profile/vectorElements.js): Estrazione dei top-N generi/keyword da `TasteProfile.compiledVectors.V_final`.
*   [src/pool/index.js](../src/pool/index.js) e [src/pool/composer.js](../src/pool/composer.js): Composizione dei pool hero tramite il servizio a grafo (`services/graph/`) e fallback popolari (i vecchi moduli `engines/` e `dnaEngine` sono stati rimossi).
*   [src/pool/impressioni.js](../src/pool/impressioni.js) e [src/profile/impressions.js](../src/profile/impressions.js): Lettura delle impressioni recenti e decadimento dei titoli già mostrati.
*   [src/infra/resultMerger.js](../src/infra/resultMerger.js): Consensus Scoring per liste multiple (`applyConsensusScoring`).
*   [src/anime/politica.js](../src/anime/politica.js): Risoluzione della politica anime e relativi moltiplicatori di score.
*   [src/anime/identita.js](../src/anime/identita.js): Regola canonica di identità anime (unico default del marker `_isAnime`).
*   [src/indice/compiler.js](../src/indice/compiler.js): Compilazione delle query DuckDB: paginazione deterministica, ordinamenti e FTS.
*   [src/stremio/CatalogRouter.js](../src/stremio/CatalogRouter.js): Instradamento dei cataloghi e dimensione delle pagine.

---

## 1. Taste Profile & DNA Vettoriale

YACA modella l'identità cinematografica dell'utente usando un approccio basato sul **Vector Space Model (VSM)**. Le preferenze dell'utente sono rappresentate da un vettore multidimensionale i cui elementi sono coppie chiavi-valore del tipo `prefisso:valore` (es. `g:28` per il genere Action, `k:12984` per la keyword *time travel*, `o:JP` per il Giappone, `L2:t_272` per un topos del grafo gerarchico).

> [!NOTE]
> **Rimozione del motore DNA (09/11/2026)**: il calcolo e l'estrazione del DNA (`dnaEngine`, `globalDfCache`, endpoint DNA e pannelli UI) sono stati rimossi dal codice perché le raccomandazioni del feed nascono dai semi della cronologia diffusi sul grafo (`services/graph/`).
>
> Resta attivo lo **scorer VSM** in [src/profile/ProfileScorer.js](../src/profile/ProfileScorer.js) (usato su candidati con `TasteProfile.compiledVectors.V_final` quando presenti; su un profilo freddo `V_final` è `{}` e lo score ricade sulla qualità bayesiana) insieme a `sanitizeDnaVector` in [src/indice/keywordIds.js](../src/indice/keywordIds.js), che normalizza un vettore a somma 100 e scarta le chiavi persona (`d:`, `a:`).

> [!IMPORTANT]
> **Le persone non fanno parte dello score.** Le chiavi `d:` (crew/registi) e `a:` (cast) vengono scartate in lettura da `sanitizeDnaVector()` e [ProfileScorer.js](../src/profile/ProfileScorer.js#L204-L209) dichiara esplicitamente che **non esistono assi autoriali**: vedi §2.

I due vettori previsti nello schema `TasteProfile` ([TasteProfile.js](../src/models/TasteProfile.js)) sono:

### Vettore Statico (`V_static`) e Vettore Attivo (`V_active`)
`V_static`, `V_active` e `V_final` restano nello schema Mongoose `TasteProfile`, ma l'estrazione automatica (`extractStaticDNAFromQueries`, `computeActiveDNA`, `computeFinalDNA`) è stata rimossa insieme a `dnaEngine.js`. [ProfileBuilder.js](../src/profile/ProfileBuilder.js) aggiorna `WatchHistory` e `syncStatus` senza più compilare vettori DNA; il peso dei semi per la raccomandazione vive in [src/library/seeds.js](../src/library/seeds.js) (`semiDi`, decadimento esponenziale con emivita di 60 giorni e floor `0.20`).

> [!NOTE]
> **Profilo freddo**: se `V_final` è vuoto o assente, `ProfileScorer` imposta `profileMatch = null`, azzera `traktWeight` e usa il solo rating bayesiano (§2–§3).

---

## 2. Il Ciclo del Two-Tier Scoring

Per ovviare ai limiti di latenza imposti dalle API esterne di TMDB durante la scansione di centinaia di titoli candidati, YACA realizza lo scoring in due passi di costo molto diverso: un passaggio *in RAM* su tutto il pool, e solo per i sopravvissuti un arricchimento e uno score completo.

> [!IMPORTANT]
> **Dove vive la pipeline.** I due livelli sono metodi di [src/profile/ProfileScorer.js](../src/profile/ProfileScorer.js): `calculateLightScore()` (Tier 1) e `calculateItemMatch()` (Tier 2), consumati da [src/indice/candidati.js](../src/indice/candidati.js). I vecchi moduli `scoringEngine.js` e `catalogStrategies.js` sono stati rimossi (l'estrazione dei top-N elementi vive in [src/profile/vectorElements.js](../src/profile/vectorElements.js)).

```mermaid
graph TD
    A[Pool Iniziale di Candidati DuckDB/Parquet] --> B["Tier 1: calculateLightScore (in RAM)"]
    B --> C[Taglio selettivo sul pool del catalogo]
    C --> E[Arricchimento Istantaneo da Parquet/DuckDB]
    E --> D["Tier 2: calculateItemMatch"]
    D --> F[Curva log tematica + cap di diversità]
    F --> G[Penalità Impressioni]
    G --> H[Ordinamento Finale & Cache Redis L2]
```

### Tier 1: Light Scoring (RAM-Only)
Viene eseguito sul pool totale di candidati recuperati in massa (spesso 200-300 titoli).
*   **Nessuna chiamata API**: usa solo i dati base dell'item (ID, generi, voto e conteggio voti).
*   **Formula generale**: `genreScore * 0.7 + bayesianScore * 0.3`, il tutto moltiplicato per il `genreAlignmentMultiplier` (§2.1) e troncato a $[0, 10]$.
*   **Formula Hidden Gems / niche**: `(thematicScore * 0.8 + nicheVoteBonus * 0.2) * credibilityMultiplier`, dove `thematicScore = genreScore + keywordScore * 0.35 + nicheGenreBonus` ([ProfileScorer.js](../src/profile/ProfileScorer.js#L427-L435)).
*   **Taglio**: non esiste un taglio globale fisso; ogni percorso applica il proprio limite ai candidati (mentre le strategie `catalogStrategies.js` e `finalizeHeroQualityCandidates()` sono state rimosse col passaggio al grafo).

> [!WARNING]
> ~~"Passa solo la metà migliore del pool, con un tetto massimo di 80"~~ — **non corrisponde più al codice**. Non esiste un taglio globale "metà con tetto 80": ogni strategia dichiara il proprio `targetSize` e il proprio set di cap (§5.C). La soglia 80 sopravvive solo come *fetch* di 80 simili per ogni seed, che è un'altra cosa.

#### Calcolo Niche & Hidden Gems nel Tier 1
All'interno dei cataloghi *Hidden Gems* (e in generale quando `catalogContext` è `hidden_gems` o `niche`) l'algoritmo devia per premiare opere di nicchia:
1.  **Niche Genre Bonus**: $0.75$ **per genere** incontrato nell'insieme `NICHE_GENRE_IDS = {99, 10402, 36, 37, 10770}` (Documentario, Musical, Storia, Western, TV Movie) — il bonus è cumulativo sui generi presenti, non un premio unico ([ProfileScorer.js](../src/profile/ProfileScorer.js#L5-L10), `:407-L410`).
2.  **Niche Vote Bonus**: la funzione `calculateNicheVoteBonus()` ([ProfileScorer.js](../src/profile/ProfileScorer.js#L324-L340)) premia una finestra di voti "reale ma di nicchia":
    *   $v < 20$: bonus $0$. Nel percorso *hidden gems* questi titoli vengono inoltre schiacciati da `credibilityMultiplier = 0.15`, cioè sono di fatto **penalizzati**, non solo privi di bonus.
    *   $20 \le v \le 500$: bonus lineare inverso da $+1.0$ (a 500 voti) a $+2.5$ (a 20 voti).
    *   $500 < v \le 2000$: sfumatura lineare da $+1.0$ fino a $0$.
    *   $v > 2000$: bonus $0$.

### 2.1 Alien Ratio (penalità di disallineamento)
Presente in **entrambi** i tier, con soglie diverse. In Tier 1 un genere dell'item è "alieno" se la sua affinità nel vettore è `< 0.02`; la penalità è `$0.5$` con ≥ 50% di generi alieni, `$0.75$` con ≥ 30%. In Tier 2 la stessa misura viene prima **attenuata in funzione del match tematico**: un match ≥ 6.0 moltiplica l'alien ratio per 0.1 (non penalizza quasi più nulla), ≥ 4.0 per 0.3, ≥ 2.5 per 0.6 ([ProfileScorer.js](../src/profile/ProfileScorer.js#L190-L208), `:411-L419`).

### Tier 2: Full Scoring
Viene applicato solo ai sopravvissuti del Tier 1.
1.  **Arricchimento metadati a zero latenza**: Recupera le keyword esatte, crediti (regista e primi 5 attori) e parametri tematici direttamente dal database locale Parquet tramite il motore in-memory **DuckDB** (`DuckDbProvider.js`). Il modello legacy `TmdbScoringData` su MongoDB e le chiamate dirette all'API TMDB per lo scoring sono stati completamente dismessi: il dataset locale offre dati completi a zero chiamate esterne e latenza < 10ms.

> [!WARNING]
> **I light meta di DuckDB vanno *idratati*, non alleggeriti.** `mapDuckDbRowToMeta` ([DuckDbProvider.js](../src/indice/duckDbProvider.js#L223)) è il punto in cui una riga del parquet diventa il `rawTMDB` che il Tier 2 riceve: il Tier 1 regge la selezione, ma il Tier 2 usa `keywords`, `credits` e `vote_count`. Se quei tre campi non vengono copiati il ranking non «peggiora per poco», si distrugge in silenzio: la quota tematica e quella autoriale valgono 0, il bayesiano collassa alla costante `C` (il `vote_average` non entra più) e `voteCount < 1000` è sempre vero, quindi **ogni** titolo — blockbuster compresi — incassa il +25% da indie fino a saturare a 10.
>
> Misurato il 20/09/2026 su `movies.parquet` con un profilo Sci-Fi (topos *time travel*): con i campi completi *Ritorno al futuro* 9.660 e *Spider-Man 3* 8.285; con i light meta **entrambi 10.000**, e il primo piano del catalogo diventa l'ordine di estrazione della query. Il parquet contiene già tutto (`keywords`, `cast`, `directors`, `vote_count`): la perdita era solo nel mapper.
2.  **Calcolo Affinità Completa** (`ProfileScorer.calculateItemMatch`), in quest'ordine:
    *   **Score tematico con curva logaritmica** (soft-cap): la somma grezza dei pesi di generi e keyword viene passata da $S$ a $S_{scored}$ con $$S_{scored} = 10.0 \cdot \left(1 - e^{-S/20}\right)$$, così il punteggio satura verso 10 senza che un solo tema dominante lo faccia esplodere. Se il profilo ha dei **cluster** (`V_clusters`), lo score è il massimo pesato per massa fra i cluster ([ProfileScorer.js](../src/profile/ProfileScorer.js#L190-L208)).
    *   ~~Asi Tematici (98%) + Asi Autoriali (2%)~~ → **non esistono più assi autoriali**: registi e cast non entrano nel DNA (§1) e il codice lo dichiara esplicitamente ([ProfileScorer.js](../src/profile/ProfileScorer.js#L232-L233)). Il genre/keyword è l'unico segnale del profilo.
    *   **Moltiplicatore DNA**: se sono stati impostati filtri DNA manuali e l'item non ne rispetta *nessuno*, il punteggio viene abbattuto a $0.1\times$ (`computeDnaMultiplier`).
    *   **Moltiplicatore anime**: in base alla politica del profilo (§7), da $0.40$ a $1.25$.
    *   **Hidden Gem Boost**: sotto i 1000 voti e con match ≥ 4.0, bonus proporzionale fino a $+25\%$.
    *   **Peso bayesiano dinamico**: più il match è alto, meno conta la qualità globale — `dynamicTmdbWeight = tmdbWeight * (1 - min(match/10, 0.9))`. Se il profilo non ha segnale (`V_final` vuoto), `traktWeight` viene forzato a 0 per non dimezzare il punteggio di un profilo freddo.
3.  **Fusione Sotto-Profilo/Globale**: se l'utente sta usando un sotto-profilo di contesto, lo score finale fonde le preferenze del sotto-profilo con quelle del profilo globale per non perdere la coerenza dei gusti generali dell'utente:
    $$Score_{fuso} = Score_{profilo} \cdot 0.8 + Score_{globale} \cdot 0.2$$
    Il profilo globale è passato esplicitamente in `context.globalProfile`; senza di esso la fusione non avviene e vale il solo score del profilo attivo.

---

## 3. Rating Bayesiano (Formula IMDb)

Sia nel Tier 1 che nel Tier 2, YACA modella l'indice di gradimento globale di un contenuto tramite il **Bayesian Weighted Rating (WR)**, per evitare che film con pochissimi voti ma media alta (es. un voto da 10/10) scavalchino opere ampiamente recensite.

La formula utilizzata è:
$$WR = \left(\frac{v}{v+m} \cdot R\right) + \left(\frac{m}{v+m} \cdot C\right)$$

Dove:
*   $v$ = numero di voti effettivi del contenuto (`vote_count`).
*   $m$ = voti minimi richiesti per l'affidabilità (`BAYESIAN_MIN_VOTES`, impostato a 300 in [src/config.js](../src/config.js)).
*   $R$ = media voto del contenuto (`vote_average`).
*   $C$ = voto medio dell'intero database TMDB (`BAYESIAN_MEAN_VOTE`, impostato a 6.5).

Lo score finale fonde l'affinità calcolata dall'utente con la qualità bayesiana dell'opera secondo i pesi definiti nel profilo (es. `traktWeight` per l'affinità, `tmdbWeight` per la qualità globale).

> [!NOTE]  
> **DuckDB: due formule diverse, non confonderle.** I preset nativi (`DuckDbProvider.js`) non delegano *questa* formula a DuckDB: l'ordinamento `S.BAYESIAN` è un altro prodotto, `vote_average * LOG10(vote_count)`, pensato per ordinare in modo monotono senza sanzione per i titoli poco votati ([filters.js](../src/indice/filters.js#L127), `:144`). La forma a media pesata vera e propria è `S.QUALITY`: $$Q = \frac{R \cdot v + m \cdot C}{v + m} \quad (m = 500,\; C = 6.8)$$ con la popolarità come tie-breaker ([filters.js](../src/indice/filters.js#L131), `:146`). **I due parametri sono diversi da quelli di Node**: $m = 500$ / $C = 6.8$ in SQL contro $m = 300$ / $C = 6.5$ in `src/config.js`. Il commento nel codice spiega la scelta di `QUALITY`: *un 8.9 con 1.100 voti non deve battere un 8.4 con 24.000*. La formula di Node resta quella di IMDb e gira solo sui candidati già filtrati.

---

## 4. Algoritmo di Rotazione e Invecchiamento (Aging Penalty)

Per evitare che i caroselli di raccomandazione del frontend rimangano congelati mostrando sempre gli stessi titoli non guardati, YACA traccia le visualizzazioni passive dei contenuti (impression).

*   Ad ogni caricamento della prima pagina del catalogo, l'addon registra la data odierna per ciascun titolo mostrato nella collezione `RecommendationImpression` (`seenDates`, un array di date univoche per utente + profilo + catalogo).
*   In fase di scoring, viene letto il **numero di giorni distinti** in cui il titolo è apparso a schermo ($D$, non il numero di impression).
*   Se un titolo mai visto è apparso in pagina 1 per almeno 3 giorni ($D \ge 3$) dentro una finestra di 14 giorni, viene applicato un decadimento moltiplicativo sul punteggio:
    $$Penalty = 0.85^D$$
    (con un fattore giornaliero deterministico $\alpha \in [0.95, 1.05]$ e reset del decadimento se il titolo non compare in home da 4 giorni).
*   Il punteggio finale viene moltiplicato per questo fattore, spingendo progressivamente i contenuti vecchi verso il basso per fare spazio a nuove scoperte senza mai cancellarli.

La lettura delle impressioni vive in `leggiImpressioniRecenti` ([src/profile/impressions.js](../src/profile/impressions.js)) e il decadimento è applicato da `applicaDecadimento` ([src/pool/impressioni.js](../src/pool/impressioni.js)) sugli scaffali del grafo a valle della cache delle righe (la vecchia `calculateImpressionPenalty` in `dataFetchers.js` è stata rimossa).

> [!NOTE]
> La penalità è **volutamente dipendente dal tempo** e rende i cataloghi non riproducibili bit-per-bit a distanza di giorni. I test di scoring devono fissare `seenDates` o disattivare la lettura delle impressioni: un test che fallisce solo "domani" è un test sul tempo, non sullo score.

---

## 5. Combinazione delle liste multiple

Quando il sistema esegue una ricerca avanzata composta da query multiple, usa il consensus scoring:

### A. Consensus Scoring (Fattore Consenso)
Quando i risultati provengono da ricerche parallele (es. le 3 vibrazioni del *True Blend*), è molto probabile che alcuni titoli appaiano in più di una lista.
*   YACA applica un bonus di consenso quadratico basato sul numero di liste in cui l'item è presente ($C$):
    $$ConsensusBonus = C^2 - 1$$
*   Un titolo che soddisfa più criteri contemporaneamente viene spinto verso l'alto. Ad esempio, se un titolo appare in 3 liste diverse, riceve un bonus di $+8.0$ sul punteggio finale.

> [!NOTE]
> **L'interleaving alternato non esiste più** (ticket 32): `interleaveMultipleResults` è stato rimosso con il merge dei cataloghi, che era il solo a richiederlo. Le liste multiple oggi si combinano solo con il consensus scoring qui sopra.

### C. Diversity Caps (Tetti di Diversità)
Per evitare che una singola saga (es. tutti i film di Harry Potter) o un singolo genere occupi interamente le prime posizioni delle raccomandazioni, viene eseguito un filtraggio di diversità in coda allo scoring ([ProfileScorer.js](../src/profile/ProfileScorer.js#L519-L566), `applyDiversityCaps`). I titoli eccedenti i limiti vengono rimossi dalla pagina corrente e rimandati a quella successiva.

*   **Genre Cap**: Massimo 10 elementi dello stesso genere.
*   **Director Cap**: Massimo 3 elementi dello stesso regista.
*   **Strand Cap**: Massimo 3 elementi dello stesso **filone narrativo** (`getItemNarrativeStrand`: true-crime-doc, anime, medical drama, police procedural, topos L2/L3 del grafo). Un cap che guarda solo al genere non ferma la monotonia tematica.

Tre dettagli che cambiano il risultato e non sono ovvi:

1.  **I generi "ombrello" non contano.** Dramma (18) e TV Movie (10770) sono onnipresenti in TMDB: se il titolo ha anche un genere specifico, il cap genere viene valutato **solo** su quelli, altrimenti il Dramma bloccherebbe il catalogo alla decima posizione.
2.  **Rilassamento per match alto**: sopra `highMatchThreshold = 3.8` il cap genere sale al valore `highMatchGenreCap` (6 sugli hero). Un titolo che centra il DNA non viene buttato via solo perché è di un genere già visto.
3.  **Gli hero usano cap molto più stretti** dei default (`HERO_DIVERSITY_CAPS = { genre: 3, highMatchGenreCap: 6, director: 1, strand: 3 }`) e aggiungono un **cap di collezione/franchise pari a 1**: al massimo un film per saga. I default 10/3/3 valgono per i cataloghi non-hero.

> [!TIP]
> `applyDiversityCaps` **non riempie**: restituisce solo ciò che passa. Se il cap butta fuori 40 candidati su 100, la lista si accorcia (la vecchia `finalizeHeroQualityCandidates()` in `catalogStrategies.js` è stata rimossa; oggi le righe hero sono composte dal grafo in `services/graph/` tramite [src/pool/index.js](../src/pool/index.js)).

---

## 6. Contratti di Catalogo: Paginazione, Determinismo e Ricerca

Queste regole valgono per ogni catalogo e sono la ragione per cui la stessa richiesta restituisce sempre le stesse righe nello stesso ordine.

### 6.1 Dimensione della pagina
`PRESET_PAGE_SIZE = 20` ([CatalogRouter.js](../src/stremio/CatalogRouter.js#L14)) si applica **solo** ai cataloghi `preset_*`; il percorso DuckDB degli altri passa `100` ([CatalogRouter.js](../src/stremio/CatalogRouter.js#L84)). Non esiste refill: una pagina restituita vale per quello che è. Attenzione che 20 è la misura di YACA anche fuori dai preset — hero (`ITEMS_PER_PAGE`), watchlist, ricerca, simulcast — mentre la pagina canonica del client Stremio è 100 e una risposta più corta gli dice «catalogo finito»: la conseguenza completa è in [STREMIO_INTERNALS.md §3.A](STREMIO_INTERNALS.md#a-paginazione-dinamica-skip-e-lookahead).

### 6.2 Ordinamento deterministico (il tie-breaker `id ASC`)
`buildCatalogQuery()` appende `, id ASC` a **ogni** `ORDER BY` che non lo contiene già ([compiler.js](../src/indice/compiler.js)). Senza quel termine il motore può restituire le righe concludenti in ordine arbitrario: la seconda pagina ripeteva la prima e la terza correggeva la seconda. Il contratto completo dell'ordinamento di un preset è quindi *il suo `orderBy` seguito da `id ASC`*, e va verificato così — per esempio `preset_burton`: `"popularity" DESC NULLS LAST, "vote_count" DESC, "id" ASC`, testato sul **contratto** (popolarità ↓, poi voti ↓, poi id ↑) e non sui titoli specifici, che cambiano a ogni aggiornamento del dump TMDB.

### 6.3 Filtro obbligatorio e dedup
Ogni query parte da `adult = false` ([compiler.js](../src/indice/compiler.js)). I preset che possono restituire righe duplicate dal dump usano `uniqueById`, risolto con `row_number() OVER (PARTITION BY id)` ([compiler.js](../src/indice/compiler.js)).

### 6.4 Ricerca testuale (FTS)
La ricerca DuckDB non è un `LIKE` libero: BM25 fa da candidato veloce, ma ogni termine della query deve comparire nel titolo (`title`/`name` + `original_title`/`original_name`), e **il titolo esatto ha un boost esplicito** come primo criterio di ordinamento:
```sql
ORDER BY <esatto prima di tutto> ASC, match_bm25(...) DESC, id ASC
```
Da qui le due proprietà osservate: il titolo cercato esattamente è **#1**, e una stringa senza senso dà **0 risultati** invece di una pagina di falsi positivi. Una stringa vuota viene cortata a `1=0`.

### 6.5 Gli hero: disgiunzione e cache
Le righe hero del feed condividono una cache di gruppo gestita da [src/pool/index.js](../src/pool/index.js) e servita da [src/stremio/hybridServing.js](../src/stremio/hybridServing.js):
```
{userId}_{context}_heroes_v17_{movie|series}[_kids][_a_{politicaAnime}]
```
Contratti da non violare:

*   **Disgiunzione per priorità**: i candidati vengono assegnati ai blocchi nell'ordine di `HERO_PRIORITY` ([src/pool/index.js](../src/pool/index.js#L248-L267)), ogni ID può essere preso una volta sola. L'ordine dei blocchi è un requisito, non l'ordine delle richieste HTTP.
*   **Validazione all'ingresso dalla cache**: una voce di gruppo in cache viene scartata da `isSharedHeroCacheEntry` se non rispetta la versione di schema o il formato atteso ([src/pool/index.js](../src/pool/index.js#L269-L282)). Oggi `HERO_CACHE_SCHEMA_VERSION = 8` — alzare il numero è l'interruttore manuale per invalidare tutto.
*   **La chiave non contiene `configVersion`**, di proposito. Metterlo significherebbe orfanare l'intera cache hero a ogni salvataggio di configurazione: misurato in produzione il 2026-10-02, 18 chiavi su 23 erano orfane e la stessa terna utente+profilo+tipo veniva ricostruita 9 volte, 21-42 s ciascuna. A proteggere la cache bastano `context`, `kidsMode`, `typeSelectors`, le versioni dell'artefatto/ricetta del grafo e **`HERO_CACHE_KEY_VERSION`** — oggi `v17` in [src/pool/index.js](../src/pool/index.js#L39).
*   **Build concorrente unificata**: due richieste simultanee dello stesso gruppo condividono la stessa promise (`activeHeroGroupBuilds`).
*   **Degrade dichiarato**: se il grafo o il pool non producono righe, il fallback popolare usa `fetchPopularFallbackIds` ([src/pool/composer.js](../src/pool/composer.js)); per i cataloghi non-hero, se il fallback restituisce meno di 10 item il catalogo viene **nascosto** (`metas: []`) invece di servire una lista corta che sembrerebbe una scelta editoriale.

### 6.6 Due trappole che restano (cache e determinismo)

**Il fallback può finire in cache come se fosse una raccomandazione.** Nel gruppo hero, se `graphClient.scaffali` fallisce (`graphCallFailed = true`), [src/pool/index.js](../src/pool/index.js) limita il TTL di cache a 60 secondi; tuttavia nel percorso non-hero ([hybridServing.js](../src/stremio/hybridServing.js)) il fallback popolare può ancora essere scritto nella cache con TTL **7 giorni** (`RECOMMENDATIONS_CACHE_TTL_MS` in [config.js](../src/config.js)) senza finestra SWR. Effetto per l'utente: profilo freddo o DuckDB non pronto ⇒ fallback popolare servito per giorni finché il TTL non scade (visibile nei log con `fallbackUsed=true`).

**Il grafo dei generi non è casuale, e non deve tornarlo.** `getKeywordsForNodes` ([HierarchicalGraph.js](../src/indice/HierarchicalGraph.js#L188-L237)) raccoglie le keyword dei figli L1 e, se sono più di 30, le **ordina alfabeticamente e tiene le prime 30**: deterministico per costruzione. La versione precedente campionava 30 keyword a caso (`sort(random).slice(0,30)`) e lo stesso nodo restituiva set diversi a ogni chiamata — misurato su 25 dei 469 nodi L2, quello con più keyword ne ha 57: pool diverso a ogni cache miss, ranking irreproducibile, cache che non colpisce. Il taglio deterministico è il contratto di [diag.recommender.h8.determinism.test.js](../tests/diag.recommender.h8.determinism.test.js).

> La suite `tests/diag.recommender.*` è nata come contratto rosso-capace della diagnosi del motore (20/09/2026): oggi restano `h5.pagination` e `h8.determinism` (vedi [TESTING_UTILITIES.md §1](TESTING_UTILITIES.md#la-suite-di-contratto-diagrecommender)).

---

## 7. Identità e Politica Anime

Due livelli distinti, spesso confusi: *identità* (che cosa è un anime) e *politica* (che cosa fare con gli anime).

### 7.1 Identità: un solo default
La regola canonica è in [identita.js](../src/anime/identita.js#L1-L16): un contenuto è anime se il suo `tmdbId` è presente in `anime_mappings`, **oppure** ha genere 16 *e* (`original_language === 'ja'` **oppure** una keyword TMDB contiene "anime", escludendo i qualificatori `anime-inspired` / `influenced` / `style` per non catturare produzioni occidentali). `normalizeAnimeMarker()` stabilisce un unico default, `ANIME_MARKER_DEFAULT = false`: **senza prove non si abilita niente** — niente enrichment Kitsu, niente filtri anime, niente badge. Un `_isAnime` già presente nel payload è autorevole e viene solo propagato.

> [!NOTE]
> Il predicato **SQL** usato nei preset è volutamente più stretto e **non** valuta le keyword:
> `id IN anime_mappings OR (genres contiene 16 AND original_language = 'ja')` ([filters.js](../src/indice/filters.js#L110)). È una divergenza deliberata e commentata nel codice (le keyword in SQL produrrebbero falsi positivi), quindi un preset basato su keyword anime può dare un insieme più piccolo del corrispondente `normalizeAnimeMarker()` sugli stessi item. Non è un bug da correggere: è il motivo per cui i due percorsi vanno tenuti distinti.

### 7.2 Politica: risoluzione e moltiplicatori
`resolveAnimePolicy(profile, typeSelectors)` decide in quest'ordine ([politica.js](../src/anime/politica.js#L83-L99)):

1.  **Il tag manuale vince sempre**: `typeSelectors.anime` se valorizzato.
2.  Altrimenti `profile.settings.typeSelectors.anime`.
3.  In **kidsMode** la politica è forzata a `neutral` (i filtri anime non si aggiungono a quelli già severi).
4.  Altrimenti è **dedotta dal DNA**: quota di `g:16` sulla massa totale dei generi di `V_final` — ≥ 60% → `only`, 25-60% → `favored`, 10-25% → `neutral`, < 10% → `exclude`.

| Politica | × su anime | × su non-anime |
|---|---|---|
| `only` | 1.25 | 0.40 |
| `favored` | 1.15 | **0.85** |
| `neutral` | 1.00 | 1.00 |
| `exclude` | 0.40 | 1.00 |

Il moltiplicatore è applicato al punteggio VSM in `ProfileScorer.calculateItemMatch` ([ProfileScorer.js](../src/profile/ProfileScorer.js#L257-L285)).

> [!IMPORTANT]
> Sotto `favored` il non-anime scende a **0.85** (ticket 17). Prima restava a 1.00, quindi la «preferenza» era un vantaggio del 15% che il fattore qualità bayesiano e il cap di diversità cancellavano senza sforzo: misurato, un profilo con DNA anime riceveva ~10% di anime nei hero — la stessa quota di un profilo dichiaratamente non-anime.

### 7.3 I selettori anche come filtro di catalogo
Gli stessi `typeSelectors` filtrano i **cataloghi**, non solo i punteggi: `isCatalogConformant()` ([catalogKind.js](../src/catalog/catalogKind.js#L187-L239)) esclude dal manifest i cataloghi incompatibili con la dimensione anime. Un catalogo non conforme è **assente dal manifest** — nessuna riga vuota in Stremio — mentre la guardia "0 item" vale solo per richieste HTTP dirette. I cataloghi di utility e libreria personale sono sempre visibili per design.

**Gli 8 hero sono `agnostic`** (ticket 15): il kind non li esclude mai, quindi sotto `Solo Anime` compaiono e servono contenuto anime, invece di sparire. Il filtraggio lo fa la `animePolicy` a valle, con la stessa macchina dei preset.

> [!IMPORTANT]
> La dimensione media (`film`/`serie`) **non filtra più**: i selettori `Solo Film` / `Solo Serie` sono stati rimossi (ticket 16). Un profilo salvato con `film: false` o `serie: true` continua a funzionare — i campi restano nello schema e vengono tollerati, ma non vengono letti. L'assenza di `typeSelectors` lascia passare tutto.

### 7.4 Come la politica anime governa i pool dei hero

La politica anime (`resolveAnimePolicy`) continua a governare il filtro dei semi e i parametri passati al grafo in [src/pool/index.js](../src/pool/index.js), oltre ai sotto-filoni anime (`strand:anime:<genere>`) e al cap dedicato `animeStrand` in [ProfileScorer.js](../src/profile/ProfileScorer.js#L433-L541). I vecchi quattro innesti su `catalogStrategies.js` sono stati superati con la rimozione delle strategie ibride legacy; rimane il moltiplicatore simmetrico (§7.2) in `ProfileScorer`.

Effetto misurato sul profilo con DNA anime (prima della migrazione al grafo): la quota anime in pagina 1 passava dal **15% al 100%** (soglia di accettazione ≥ 80%). La misura era stata fatta sui dati locali.
