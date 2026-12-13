# Changelog & Recenti Novità

Questo documento tiene traccia delle modifiche, dei miglioramenti algoritmici e delle fix applicate all'addon YACA.

## [Novembre – Dicembre 2026]

### Naming: nomi veri, e il motore 7-8× più veloce (13/12/2026)

Due lavori, misurati sul profilo reale (476 semi) e dentro il container di produzione.

**Velocità — 22,2 s / 20,9 s → 3,5 s / 2,6 s per `POST /scaffali` (cap 100, artefatti V46, 3 run).** Il 96% del tempo era un
doppio ciclo Python in `interessi.clusters` (la «prova di catalogo»): 113.050 coppie di semi, ognuna con una
moltiplicazione sparsa, per applicare una regola che riguarda solo le coppie con un arco (3.348). Riscritto
sugli archi e sui triangoli alti, **bit-identico** (verificato riga per riga: nomi, titoli e punteggi
identici al JSON precedente). Poi il ponte dell'antihub (altro O(n²) → per intermediario, bit-identico) e la
cache di `canon.metadati()` (era chiamata **39 volte per richiesta** e rileggeva l'artefatto ogni volta).
Test: 204 verdi, 2 rossi preesistenti.

**Verifica di determinismo.** Tre processi indipendenti (uno su Windows con Python 3.13 e numpy 2.3.1,
due nel container Debian con Python 3.11 e numpy 2.4.6), stesso profilo e stessi artefatti V46: il dump
completo — 14+14 righe, nomi, fonti, confidenze, tutti i 100 titoli per riga e i punteggi a 9 decimali —
esce **byte-identico** (`sha256` uguale). Attenzione al tranello che mi aveva fatto concludere il
contrario: con `docker run` senza le variabili del compose il servizio ripiega sui default `V45_*` del
Dockerfile, quindi si confrontano due configurazioni diverse, non due piattaforme.

**Naming — quattro fonti con una classifica sola.** Le regole non hanno più un ordine fisso: si sceglie per
copertura dei titoli in testa, poi specificità. Aggiunta la regola **saga** (collezione TMDB dei semi, con
almeno un titolo servito della stessa saga: la riga *Saw* si chiama «Saw» e non «Perché hai visto Saw III -
L'enigma senzafine, Saw II - …», 76 caratteri). La Regola 2 non può più nominare con i soli semi una riga
che i titoli non sostengono («Thriller di spionaggio» su *My Spy*), richiede due keyword distinte e una
`firma` per le voci che affermano qualcosa di specifico (`Poliziesco britannico` senza `scotland yard` non
esiste più: usciva su *Better Call Saul* e *Chernobyl*). Stile unico: 19 voci riscritte, separatore ` · `,
niente `&`, fallback corti e variabili («Altri come X»).

**L'ordine della home lo decide il punteggio, non il nome.** `U(r)` perde il termine `+0,10·1[nominata]` e
le due passate `nominate` / `senza nome` diventano una sola: prima un'etichetta scavalcava una riga più forte
e più recente. La recenza resta nel punteggio (`0,20·exp(−min_eta/45)`), e i tre pesi sono rinormalizzati a
somma 1 per lasciare invariato il confronto con `MMR_GAMMA`.

**Due bug di dati chiusi.** `_carica_tmdb_extra` leggeva `.cache/tmdb` con percorso **relativo alla CWD**
(presente sul portatile, assente nel container): le stesse righe avevano nomi diversi in locale e in
produzione, e le voci geografiche non potevano vincere in produzione. In più `production_countries` è una
lista di **codici** (`["GB","US"]`) e il codice ci cercava un dizionario: il paese era sempre `None`. Ora
l'evidenza sta in un artefatto del modulo (`graph/data/tmdb-lingue.json`, prodotto da
`upstream/estrai-lingue-paesi.py`) e il campo `countries` della tassonomia, dichiarato dal Ticket 07 e mai
applicato, viene finalmente filtrato.


### La mappa `grafo-v2`: righe coese, nomi veri, popolarità calibrata (09/12/2026)

Nove ticket in un giorno, ognuno con una misura e un verdetto in `.scratch/grafo-v2/esperimenti.md`
(13 esperimenti registrati). Effetto complessivo sul banco degli scaffali (100 utenti Trakt, split 70/30,
320 posti, artefatti di produzione): **recall a parità di posti 19,96% → 22,80%**, `ndcg_2d` 0,1423 → 0,1573,
slot-testa 35,7% → **41,2%** (il futuro reale degli utenti è 44,8%), `pop_jsd` dimezzato, coesione media
0,183 → **0,342**, righe con una coppia interna estranea **68,5% → 6,3%**.

- **Correlation Clustering al posto di micro+macro+floor**: `cluster_correlation` (θ=0,14, MILP esatto ≤16,
  guardia di coesione 0,16/0,14/0,22) e **pre-merge sulle saghe** (due capitoli della stessa `collection_id`
  stanno insieme per definizione). Via `macro_merge`, `unnameable rule`, floor adattivo.
- **Mini-righe** per i semi `loved`/`liked` che restano isolati (max 3, `cap = 20`, in coda, dentro `n`): un
  `library` isolato non ne genera — una lista di desideri non è un gusto. Riporta in home `Oppenheimer`,
  `Chien 51` e `Avatar — La leggenda di Aang`.
- **Selezione submodulare** (`select_shelves_greedy`: copertura pesata + qualità − ridondanza) con **budget
  dinamico** a guadagno marginale, **ordinamento Utility-MMR** e **dedupe/accorpamento con RBO** al posto del
  Jaccard sui top-10 grezzi (accorpamento di sola attribuzione: la riga ospite non cambia).
- **Nomi a tre regole**: keyword condivise sulla **testa** (8 titoli, mappa curata di 59 etichette italiane) →
  tassonomia con **test binomiale** → astensione. `TASSONOMIA_MIN_MEMBRI` scende a 2 come guardia.
- **Rarità corretta per età** (coorti di `vote_count`) e **popolarità calibrata per utente** (Dirichlet +
  divergenza JS dentro un gate di 80 candidati): il γ globale unico era sbagliato, puniva i mainstream.
- **Cap della watchlist** per cluster (`PESO_LIBRARY = 0,5`, `WATCHLIST_QUOTA_MAX = 0,25`): la massa `library`
  di una riga mista scende dal 56,1% al 27,0%.
- **Fixture pytest offline** (`tests/fixtures/profilo_sintetico.json`): 31 skip per cache Trakt mancante → 0.
  Suite: **154 passed, 6 skipped**.
- **Node**: `medium: null` non collassa più a `series` (il ramo delle controparti era codice morto), la cache
  RAM degli scaffali è chiavata su `(profilo, medium, artefatto, ricetta)`, e `POST /scaffali` dichiara
  `versioni` come già facevano `/health` e `/vicini`.
- **Trappole nuove, pagate**: mai **junction** dentro un worktree da integrare (git le segue e svuota i
  bersagli: persi 1,3 GB di cache Trakt e il `collocatore` locale); `getattr(P, "X", d) or d` non rappresenta
  lo `0`; `semi_coperti` contava righe poi svuotate dai filtri; un parametro non è «attivo» perché è nel
  codice — si misura quante volte scatta (`DIVERSITA_REGISTA_MAX`).
- **Resta aperto**: la riga `Animazione d'autore` viene calcolata e **svuotata** dal filtro `anime: "exclude"`
  del modo `film` (i film d'animazione sono marcati `ANIME`): è una decisione di prodotto, tre opzioni nel
  quaderno. E `RESIDUI_*` va rimosso quando il clustering coprirà da solo gli interessi piccoli (04b).

### Il punteggio servito smette di essere solo massa (08/12/2026)

- **Rarità e qualità nel punteggio**: `Engine.raccomanda`/`raccomanda_multi` moltiplicano la massa PPR per `SI(i)**RARITA_GAMMA · Q(i)**RARITA_QUALITA_DELTA` (`SI` = auto-informazione di `canon.py`, `Q` = bayesiano di V10). Prima il punteggio era **solo massa** (`punteggio = float(cand[idx])`): nessun termine distingueva «assorbe massa perché è ovunque» da «assorbe massa perché è il tuo gusto». I semi restano esenti dalla modulazione (il loro punteggio è un diagnostico, non una raccomandazione).
- **Cap anti-monopolio riaccesi**: `DIVERSITA_SAGA_MAX=1` e `DIVERSITA_REGISTA_MAX=2` erano dichiarati in `parametri.py` e consumati solo da `motore.py`, archiviato con la V10 — nel percorso V46 servito erano **inerti**, e una riga reale conteneva sette Harry Potter di fila (misurato: p90 3, massimo 20 titoli della stessa saga nei primi 20). Ora `interessi._diversifica_titoli` li applica dopo la camminata, con `DIVERSITA_CANDIDATI_EXTRA=40` di margine perché il cap non accorci la riga.
- **`PESO_TIPO` non è più morto**: `interessi.py` passava un `peso` esplicito (`min(plays,3)` / `1+2·frazione`) che scavalcava `pesi_semi`, quindi `loved=3 / liked=2 / library=1` non aveva effetto e **tutti i film pesavano 1,00**. Ora viaggia il `tipo` e la formula si applica: sul profilo di prova il maggior contributore di una riga era un film in watchlist da 2.217 voti.
- **Passata residua**: i semi che non entrano in nessun cluster servito vengono ri-clusterizzati con `RESIDUI_FLOOR=2`; se i loro **titoli restituiti** somigliano ≥40% a una riga già scelta i semi vengono accorpati (`RESIDUI_JACCARD_ACCORPA`), altrimenti diventa una riga (`RESIDUI_MAX_RIGHE=6`, dentro il budget `n`). Misurato: copertura dei semi 58% → 93%, righe 11,2 → 13,4, recall 19,06% → 22,29%.
- **Nomi onesti**: `TASSONOMIA_MIN_MEMBRI=3` — sotto tre membri il cluster non riceve un nome tassonomico ma il fallback «Perché hai visto X e Y». Il criterio della tassonomia è una copertura **maggioritaria**, e su due membri una keyword di un solo titolo fa il 50%: così `{Robin Hood, Alex Cross}` diventava «Docufiction true crime» e `{House of the Dragon, Wonder Man}` «Sitcom animate».
- **Banco degli scaffali** (`runtime/bench_scaffali.py`): il repo misurava la camminata ma non le righe servite, quindi ogni scelta a livello di riga era infalsificabile. Il banco (100 utenti, split 70/30, 320 posti per utente, a parità di posti) ha **bocciato due parametri su tre**: `PROFILO_PESO` 0,30 → **0** (alzarlo costa recall e rende il servito *più* popolare) e `RARITA_GAMMA` 0,75 → **0,50** (a 0,75 il prezzo triplica senza guadagno). `DIVERSITA_*` e `RESIDUI_*` invece guadagnano.
- **Slot rinumerati dopo l'omissione** (`servizio.py`): un profilo a cui i filtri svuotavano le prime righe riceveva «slot 3, 4, 5» senza 1 e 2.

### Fix dalla verifica dei bug del refresh documentazione (04/12/2026)

- **La suite Pytest torna eseguibile**: `tests/test_contratto_servizio.py` è stato riscritto sulle rotte vive (`/health`, `/scaffali`, `/vicini`) perché testava il contratto v1 `POST /raccomanda` (rimosso in `a4daf7a3`); `tests/test_graph_pipeline.py` perde solo la sezione 5 (il DAG archiviato in `9e6085b2`) e vede aggiornati i numeri del canone V46 e il test del ciclo di diffusione; `tests/test_micro_graph.py` è stato cancellato (`graph.bubbles` non esiste più, `5c3a2d28`). `pytest.ini` dichiara `testpaths = tests services/graph/tests`, così `pytest` dalla radice non scandisce più tutto il repo. `py -m pytest -q`: **129 passed, 5 skipped**.
- **Rotte legacy rimosse**: `GET /api/tmdb/search/*`, `POST /api/validate-tmdb-key` (`src/api/tmdb.js`, cancellato), `GET /api/presets` (rotta inline in `index.js`) e `POST /trakt/device/{code,token}` (`src/api/stremio.js`) non avevano chiamanti; la decisione è fissata da `tests/legacyRoutes.test.js` (404). `/:userHandle/stream/:type/:id.json` **resta**: serve i manifest in cache sui client Stremio già installati.
- **Ricerca: `voto = 8` non si perde più**: `=` entra in `PREFISSO_COMPARATORE` e diventa l'intervallo esatto `[8, 8]` (`vote_average.gte` + `.lte`), invece di finire in `numero_non_valido` e sparire in silenzio. `voto = 7-9` resta un errore dichiarato.
- **Messaggi e commenti allineati al codice**: «87 pagine» in `ops/yaca-doppiaggi.sh`, unità `yaca-poster-eventi` nel messaggio di `drenaCodaPoster.js`, timer da 10 minuti nella unit, `ERDB_LOCAL_BASE` in `ops/server.env.example` (via `TORRENTIO_URL`, `PROXY_ADDON_URL` e le chiavi `R2_*` non lette da nessuno), docstring V45 di `Engine.carica`, commenti su `AiQueryNormalizer` e `yaca_search_ai`, nome del test dei cataloghi hero.

### Filtro «Solo in italiano» per profilo e per riga (30/11 – 01/12/2026)

- **Menu ordinamenti e extra `lingua`** (`6da47538`, `f21ee184`, `70132f82`): aggiunto il filtro «Solo in italiano» sia per profilo (`onlyIta`) sia per riga tramite il menu `lingua` (`1.3.0`) e la voce `'Solo in italiano'` dentro `sortBy` (`1.4.0`, lasciata intatta da `src/api/stremio.js` fino a `catalogHandler`).
- **Doppiaggi e preset tematici** (`0d81d46f`, `8f5dd08c`): estesa la zona animazione dell'indice Antonio Genna, uniformata l'etichetta `ita` e portati i preset tematici a **254** con nomi normalizzati.

### Watchlist, ID tipizzati e schede serie `meta_v2` (29/11/2026)

- **Episodi delle serie e cache `meta_v2`** (`41a3ae21`, `45f8a649`, `c052708d`, `c1f7d26a`): risolto il caso delle serie che perdevano gli episodi (id TMDB passato in due forme tra IMDb lookup, indice locale e fetch episodi); introdotto il namespace `meta_v2` per separare le nuove schede e il log esplicito del motivo quando una serie resta senza episodi.
- **ID tipizzati e watchlist anime** (`62cd5238`, `1dd51fd7`, `91344951`, `fa9d7e62`, `aafaede6`, `e275e662`): `normalizeContentId` non estrae più il numero episodio su `tmdb:id:S:E` e `getBaseId` preserva il tipo su `tmdb:tv:...`; la watchlist emette ID tipizzati (`tmdb:tv:...`), rispetta il selettore anime nel manifest (`1.2.0`) e mantiene visibili gli item anime senza mappatura.
- **Resilienza e correzioni** (`a6b47089`, `acf5802e`, `5bbb46f7`, `6d71ac43`, `c11677bd`, `27ee429a`, `8c8e4f87`): Express non si blocca all'avvio se MongoDB non risponde; configurazione Stremio non risolvibile restituisce HTTP `200` vuoto; ripristinato `frontendIndexPath` nel catch-all; `senza horror` esclude il genere anche sulle serie; rimosse cinque rotte morte dopo la misura delle latenze.

### Prestazioni, sicurezza e pulizia dello sfondo (28/11/2026)

- **Prestazioni** (`0dd14538`, `7e3d23bb`, `28d0cf9e`, `3c063e13`, `069aec49`): `getPresets()` costruito una volta al giorno; fallback linguistico in cache e memo delle impressioni ripristinata; eliminata la `statSync` per titolo sostituita da `posterIndex`; ridotte le letture in `semiDaGrafo` e `idratazione.js` (`A2`, `A3`; `A5` ritirato); risoluzione titoli in `semiTitoli` tramite indice per token (`A4`).
- **Sicurezza e daemon** (`ef4fdcc5`, `4daad4a4`, `5a957185`, `86187894`, `051cf1b9`): eliminato `tier2_titles.parquet`; `tmdb-daemon` lavora esclusivamente su staging (`rebuildAndSwap`) con guardia di rientro per non uccidere il processo; chiuse rotte pubbliche/morte esposte a IDOR.
- **Pulizia e backfill durata** (`84ddc330`, `526400ae`, `87b8c67b`, `5c3a2d28`, `edd9c21e`): rimossi ~30 one-shot da `scripts/`, rotte admin/ops orfane, due componenti frontend morti, 483 righe morte del blocco B e i rami di build dall'immagine `yaca-graph`; backfill `runtime: 0` completato (`653 → 0` film con durata 0).

### Ricerca deterministica senza LLM e correzioni sintassi (27/11/2026)

- **Via Mistral dal prodotto** (`c735b862`, `0cada262`, `a4daf7a3`, `e47b5dd8`, `5b05c8d4`): parser deterministico a 16 operatori, indice `people.db`, `POST /vicini` dalla matrice precalcolata e salvataggio dei cataloghi in sintassi; rimossi `src/ai/`, `yaca_search_ai`, `@mistralai/mistralai` e le relative chiavi/UI.
- **Correzioni della verifica generale** (`efa448e8`, `f8a3a639`, `605cf946`, `e48d28af`, `8d349093`, `cffe15ab`, `4ca808fc`, `d22dde39`, `8116fe23`): comparatori `<`/`>` su `voto` e `durata`, `parseExtra` sicuro su `%` malformato, ripiego su keyword per generi solo-film sulle serie, `eta 0-6`, alias `provider`/`crew`, manifest radice `200` per handle inesistente, `skip` nella ricerca (`1.1.0`) ed esclusione di `runtime = 0` dai filtri di durata massima.

### Ingestione, AnimeUnity, cache e grafo (01/11 – 26/11/2026)

- **Hardening ingestione, cache e AnimeUnity** (`15–26/11`): riscritto lo scraper AnimeUnity sulla nuova API JSON (`43f64577`, `44d2861f`) con watchdog systemd (`267bda95`); generalizzata la policy titoli ai titoli non latini (`ae0bebdf`, `7ee74ab7`); TTL corto (`60 s`) per risposte vuote/`null` su tutti i cataloghi (`98b71a9d`, `7caaf54b`); rimossi SWR morto e live sync ITA in DuckDB (`cb85a75c`, `2df65547`, `32a43a2a`); introdotti spool `promoted_*.jsonl`, sidecar `.resolved-identities.json` (`d693855e`), GC poster (`264ae752`) e invalidazione da token sorgente (`f33535b1`).
- **Grafo V46, 5 modalità e rimozione DNA/V10** (`05–15/11`): promosso V46 ricostruibile (`97c841a5`, 11/11) accanto alla base congelata V45 (`02707a30`), rimosso il runtime V10/endpoint v1 (`453a30bb`), aggiunto il collocatore fuori canone (`collocati.json`, `be488502`), introdotte le 5 modalità (`MODI_ABILITATI`, `e8fcc5cb`) e rimossi `dnaEngine` / `globalDfCache` (`41c3e36e`, 09/11).

## [Ottobre 2026]

### Titoli: la policy IT → EN → originale

Il dump interroga TMDB con `language: 'it-IT'` e **nessun fallback**: quando la traduzione italiana non esiste, TMDB restituisce l'originale — che per un anime è la stringa giapponese — e quel valore finiva tal quale nella card. Misurato: **716 serie su 3.177** e **1.845 film su 4.351** con caratteri CJK nel titolo mostrato.

Ora le richieste includono `translations` in `append_to_response` (nessuna chiamata in più), `resolveIngestTitle` applica **italiano → inglese → originale**, e il record porta anche le colonne `title_en`/`name_en`. `duckDbStore` esegue `ALTER TABLE ... ADD COLUMN IF NOT EXISTS` all'avvio, così i parquet esistenti (senza le colonne) si caricano senza errori. Backfill eseguito in produzione: **757 titoli** sanati; le serie visibili con CJK passano da **481 a 1**, i film da **32 a 0**. Il residuo sono titoli per cui TMDB non ha alcuna traduzione inglese e che non affiorano in vetrina.

### Hero: quattro leve, e il profilo anime comanda

Un profilo con DNA anime riceveva **~10% di anime** nei hero — la stessa quota di un profilo dichiaratamente non-anime. Le cause erano quattro e sono state tolte tutte, a costo zero di chiamate TMDB: nessuna clausola anime nel canale Generi Primari sotto `favored` (fino a 400 blockbuster nel pool), tutti gli anime su un unico `strand:anime` con cap rigido a 3, il moltiplicatore `favored` asimmetrico (anime ×1.15, non-anime **×1.00**), e due fallback che ricevevano i selettori grezzi invece di quelli effettivi. Ora: sotto-filoni `strand:anime:<genere>` con cap dedicato, non-anime a **×0.85**, fallback corretti. **Quota anime in pagina 1: dal 15% al 100%.**

Insieme: gli **8 hero sono `agnostic`** sulla dimensione anime (il gate smetteva di escluderli sotto *Solo Anime* mentre la macchina a valle — già scritta e testata — non girava mai), e i selettori **Solo Film / Solo Serie** sono stati **rimossi** (0 profili li usavano, ridondanti con i preset mono-tipo).

### Poster: la composizione esce dal processo

YACA non disegna più i badge con `sharp`: la composizione la fa **ERDB**, e la rotta `/erdb-poster/:file` la rende **al volo** al primo miss, scrivendola in cache; se ERDB non risponde, l'evento va in coda e il drenatore riprova ogni 10 minuti. La rotta legacy `/images/poster/...` è diventata un **trampolino 302** per i client che hanno già in cache gli URL vecchi.

La **versione sta nel nome del file** ed è derivata dal contenuto (disegno + id + badge): la URL identifica esattamente un'immagine, senza mappe in memoria da ricordare dopo un riavvio. Il nome lo costruisce **una funzione sola**, condivisa da app e dump offline — così i due lati non possono divergere (la guardia è `tests/posterNameConcordance.test.js`). Rimosse `BadgeDiskCache`, `sharp` e `text-to-svg` (dipendenze e lock compresi).

### Libreria: identità, riordino, visti

- **Identità canonica**: il DB è la legge sul tipo; un titolo che compare come film *e* serie *e* anime è un **bug**, non una scelta di UI. Regola di elezione del primario esplicita (non-rimosso → mappato → identificatore → più recente → `itemId`), `duplicateOf` conseguente, `POST /library` allineato alla normalizzazione del sync (e non sovrascrive più `_ctime`).
- **Riordino**: verificato sul sorgente di Stremio Core che **nessun client ordina per `_ctime`**, mentre `_mtime` è la chiave del merge multi-device — retrodatarlo era la parte dannosa. L'ordine vive ora in `raw_ui_state.libraryOrder`, come `catalogOrder` fa per i cataloghi. I `package-lock` non elencano più `sharp`/`text-to-svg`.
- **«Rimuovi titoli visti»**: azione nella Libreria, non filtro. Fonte: solo lo stato di Stremio; le serie si considerano viste solo se completate o marcate a mano. La rimozione è un tombstone con `_mtime` fresco (deve **vincere** col timestamp, non retrodatarlo), e `WatchHistory` non viene mai toccata.
- **Poster della libreria**: il riallineamento avviene al sync, anche per gli item già `mapped` — il poster memorizzato per gli item composti è un **URL costruito da YACA**, quindi copiarlo da Stremio non aggiornava nulla: va ricalcolato.

### DNA: il motore in un modulo, e un difetto corretto

Il motore matematico vive in **`src/profile/dnaEngine.js`** (puro: niente Mongo, DuckDB o HTTP), con i vecchi percorsi diventati thin-shim. `globalDfCache` resta la stessa istanza — è la trappola silenziosa: se il modulo ne creasse una propria, la rarità ricadrebbe sui fallback **senza errori né log**. Corretto un difetto vero: `V_active` veniva persistito in **due scale diverse** a seconda di chi scriveva il profilo (saturazione per chiave ≈ 1472, oppure somma 100); ora entrambi i percorsi usano `computeActiveDNA`, con `V_final` invariato.

### Ordinamenti: un vocabolario, e i tie-breaker protetti

La traduzione degli ordinamenti vive in un modulo solo (`src/catalog/catalogSorting.js`) con i default dichiarati per famiglia. `CatalogRouter` non pialla più i tie-breaker secondari del preset quando riceve un `sortBy` dall'utente. Il **DNA resta un reranker interno**: nessuna voce «Per te» nel vocabolario.

### Pulizia: −830 righe, e meno copie

- **Merge fra cataloghi e interleave rimossi** (misurato: 0 cataloghi su 73 li usavano), con l'edit dei preset: resta la **duplicazione**, che è il flusso corretto. `MergeModal` cancellato.
- **`isItemAnime` da 4 definizioni a 1**; le due cache scritte a mano passano a `LRUCache`, che era già nel repo.
- Rimosso il dead code provato (`buildCatalogContentKey`, `compareContentIds`, 8 re-export orfani, 11 costanti mai lette).

### Cache: bump necessari

`BADGE_CATALOG_VERSION` 23 → 24 e `HERO_CACHE_KEY_VERSION` v1 → v2: senza, titoli e hero sarebbero rimasti quelli vecchi per il TTL (14 e 7 giorni) e le correzioni sarebbero sembrate inutili. `HERO_CACHE_SCHEMA_VERSION` non è stato toccato: valida la forma del payload, non il contenuto.

### Documentazione

Allineati `CATALOG_LOGIC`, `ALGORITHMS`, `PRESETS`, `STREMIO_INTERNALS`, `FRONTEND`, `DUCKDB_ARCHITECTURE`, `TESTING_UTILITIES`, `EPISODE_BADGES`, `INDEX`. Scritta la convenzione: **il codice è la verità, i documenti lo seguono**; una decisione superata si annota nella mappa dove è stata presa; i documenti si allineano a **codice fermo**.

## [Luglio 2026]

### Fix e Miglioramenti Algoritmici
- **Gestione Episodi Fantasma su Kitsu**: Ottimizzata la logica di generazione dei badge degli episodi. YACA ora gestisce perfettamente gli *episodi fantasma* (episodi listati ma non ancora trasmessi) di Kitsu. La data di messa in onda (airdate) viene fedelmente importata dai metadati di TMDB. Questo previene il calcolo errato degli episodi "già usciti" per le serie divise in cour o per i rilasci futuri (es. ha corretto il badge di "Ascendance of a Bookworm S4" da Ep 60/24 a Ep 12).
- **Badge Kitsu e Offset TMDB**: Il parsing dei titoli (es. "Season 4") è stato migliorato per evitare di forzare la dicitura "Parte X" quando diverge. Sono stati unificati i criteri che preferiscono il contatore locale di Kitsu, evitando conflitti tra l'indice globale di TMDB e le stagioni indipendenti di Kitsu.

### Utility e Manutenzione
- **Pulizia Repository**: Eliminati file temporanei, vecchi script di evalutazione manuale (`scratch*.js`, `test_*.js` isolati, vecchi dump JSON e vecchi JPG di test dei poster). I file ancora validi e le utility operative sono stati centralizzati all'interno della cartella `scripts/`.
- **Script Unificato (`fetch_catalogs.js`)**: Creato lo script centralizzato `scripts/fetch_catalogs.js` che unisce le funzionalità di `fetch_state.js` e `fetch_all_catalogs.js`. Permette di scaricare e analizzare lo stato dei cataloghi in formato JSON, o testualmente tramite l'aggiunta del flag `--text`. Integrato ufficialmente in `docs/TESTING_UTILITIES.md`.
