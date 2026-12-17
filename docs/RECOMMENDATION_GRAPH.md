# Motore delle Raccomandazioni: Servizio, Contratto HTTP e Confini

Questo documento descrive per chi sviluppa o gestisce YACA l'architettura runtime del servizio delle raccomandazioni in Python, il contratto HTTP reale tra applicazione Node e servizio grafo, gli artefatti serviti, le regole di degrado, le misure storiche di runtime e le trappole già pagate. Per il *perché* matematico della ricetta, i pesi dei canali e i parametri misurati vedi [`ENGINE.md`](ENGINE.md); per il comportamento interno di `src/pool/` (impressioni, decadimento, filtraggio e idratazione) vedi [`ALGORITHMS.md`](ALGORITHMS.md).

---

## 🏛️ 1. Architettura dei Confini

Nell'ecosistema YACA convivono due mondi distinti che usano la parola «grafo», più un lato storico denso archiviato. Confonderli porta a cercare gli endpoint o i file nel posto sbagliato:

1. **Servizio HTTP runtime delle raccomandazioni (`yaca-graph`)** — [`services/graph/servizio.py`](../services/graph/servizio.py), porta `7862`, `mem_limit: 512m` in [`docker-compose.yml:73-100`](../docker-compose.yml#L73-L100): espone `GET /health`, `POST /scaffali` (contratto v2) e `POST /vicini` (contratto v2). Carica in sola lettura gli artefatti preparati da `/srv/yaca/services/graph/data:/app/services/graph/data:ro` ([`docker-compose.yml:92`](../docker-compose.yml#L92)). In produzione punta di default a **V46** via `YACA_TRANSIZIONE_PATH` e `YACA_VICINI_PATH` ([`docker-compose.yml:85-86`](../docker-compose.yml#L85-L86); stessi default in [`servizio.py:126-140`](../services/graph/servizio.py#L126-L140)), mantenendo i file V45 su disco e il fallback sulle variabili `V45_*` per rollback immediato ([`servizio.py:104-109`](../services/graph/servizio.py#L104-L109), [`Dockerfile:15-18`](../services/graph/Dockerfile#L15-L18)).
2. **Costruttore offline del grafo gerarchico delle keyword (`services/keyword-graph`)** — [`services/keyword-graph/build_graph.py`](../services/keyword-graph/build_graph.py): tool manuale una-tantum (correttamente assente da `docker-compose.yml`, vedi [`services/keyword-graph/README.md:6-8`](../services/keyword-graph/README.md#L6-L8)) che genera [`src/data/hierarchical_graph.json`](../src/data/hierarchical_graph.json) (`build_graph.py:520`; struttura a 7 chiavi e versione `"2.3"` / 6.125 keyword attestate in [`services/keyword-graph/README.md:23-32`](../services/keyword-graph/README.md#L23-L32), mentre il template in [`build_graph.py:502`](../services/keyword-graph/build_graph.py#L502) riporta ancora `"2.0"`). È consumato a runtime da Node per la navigazione gerarchica delle keyword (`src/indice/HierarchicalGraph.js`) e offline dall'ingestione Trakt (`services/graph/upstream/spazi-trakt.py:128`). Il vecchio `graph_data.json` è stato rimosso il 23/07/2026 (`README.md:34-35`).
3. **Studente denso e collocatore fuori canone (`services/graph_dense/` e `data/collocatore/`)** — [`services/graph_dense/`](../services/graph_dense/) contiene oggi cache di embedding storici e uno shim legacy (`build_graph.py` che delega a `graph.build.pipeline`), mentre i moduli di training sperimentali sono archiviati in `.scratch/graph_dense-archive/` ([`services/graph_dense/README.md:1-24`](../services/graph_dense/README.md#L1-L24)). Sul grafo vivo il modello denso agisce in due punti: offline alimenta l'arco `RRFST` nella fusione del triangolo, e per i titoli usciti dopo il freeze del canone a 76.497 nodi produce il sidecar JSON [`collocati.json`](../services/graph/data/collocatore/collocati.json), montato `:ro` in `yaca-app` ([`docker-compose.yml:55`](../docker-compose.yml#L55)) e letto da [`src/pool/semiNuovi.js`](../src/pool/semiNuovi.js) per espandere i semi sconosciuti prima della chiamata al servizio Python.

> **Superata il 26/11/2026** (chiusura contratto v1 e rimozione runtime V10, [services/graph/README.md:22](../services/graph/README.md#L22)): `POST /raccomanda`, `POST /`, il modulo `motore.py` (spostato in `services/graph/_archivio-v10/`), il modello a 10 famiglie hero fisse (`HERO_STRATEGIES`) e il design a bolle `il_tuo_mondo`/`un_passo_fuori` non fanno più parte del servizio runtime.

```
┌────────────────────────────────────────────────────────────────────────────┐
│                   APPLICAZIONE NODE.JS (yaca-app)                          │
│                                                                            │
│  src/stremio/shelvesResolver.js & src/pool/index.js (righeDelGrafo)        │
│    ├─ espandiSemi (src/pool/semiNuovi.js <- collocati.json :ro)            │
│    ├─ cache scaffali RAM+Redis (shelvesCache, CHIAVE_VERSIONE=2)          │
│    └─ catalogDefinitionsFromShelves (src/catalog/registry.js)              │
│                                                                            │
│  src/ricerca/compilatore.js (semiDaGrafo)                                  │
│                                                                            │
│  src/clients/graphClient.js (timeout 10 s, cache /health 60 s)             │
│    ├─ sanitizeScaffaliSeed (whitelist ALLOWED_SEED_KEYS)                   │
│    ├─ POST /scaffali  ───────┐                                             │
│    ├─ POST /vicini    ───────┼───────┐                                     │
│    └─ GET  /health    ───────┼───────┼──────┐                              │
└──────────────────────────────┼───────┼──────┼──────────────────────────────┘
                               ▼       ▼      ▼
┌────────────────────────────────────────────────────────────────────────────┐
│                SERVIZIO PYTHON (yaca-graph :7862, mem_limit: 512m)         │
│                services/graph/servizio.py                                  │
│                                                                            │
│  ┌──────────────────────────────────────────────────────────────────────┐  │
│  │ MOTORE V46 SERVITO (rollback immediato a V45 via env)                │  │
│  │  • runtime/engine.py  : Engine.carica_transizione (PPR su ~1,6M archi)│  │
│  │  • interessi.py       : clustering personale 12 passaggi + policy P2 │  │
│  │  • tassonomia.py      : 36 etichette TF-IDF / fallback "Perché..."   │  │
│  │  • assi.py            : filtro moltiplicativo tono / complessità     │  │
│  │  • kids.py            : blacklist 400 keyword TMDB                   │  │
│  └──────────────────────────────────────────────────────────────────────┘  │
│                                      ▲                                     │
│                                      │ lettura startup / lazy (:ro)        │
│  /app/services/graph/data/ (bind mount da /srv/yaca/services/graph/data)   │
│    ├─ v46-transizione/transizione-pota16.npz  (9,5 MB)                     │
│    ├─ v46-vicini100/vicini-top100.npz         (43 MB)                      │
│    ├─ assi-canone.npz                         (~94 KB)                     │
│    ├─ kw-tfidf/                               (vocabolario + TF-IDF)       │
│    ├─ keyword-bambini/blacklist.json          (400 keyword)                │
│    └─ metadati-canone.npz                     (VOT, VAVE, POP, ANNO, ...)  │
└────────────────────────────────────────────────────────────────────────────┘
```

### Perché `build/`, `recipes/` e `data/` restano fuori dal container runtime

In [`docker-compose.yml:74-79`](../docker-compose.yml#L74-L79) `yaca-graph` usa esclusivamente un'immagine preconfezionata (`image: ghcr.io/...`, nessun blocco `build:` nel compose) e `.dockerignore` esclude `build/`, `recipes/` e `data/` ([`services/graph/README.md:125`](../services/graph/README.md#L125)). Il server di produzione non possiede il codice costruttore né le dipendenze di training (PyTorch, transformers, Qwen), non esegue mai build del grafo o addestramenti dello studente e legge gli artefatti preparati da un mount read-only.

---

## 📡 2. Il Contratto HTTP del Servizio (`services/graph/servizio.py`)

Il servizio HTTP in [`services/graph/servizio.py:939-1013`](../services/graph/servizio.py#L939-L1013) espone **tre** rotte vive. Qualsiasi altra rotta GET o POST (incluse le storiche `POST /raccomanda` e `POST /`, rimosse il **26/11/2026**) risponde HTTP `404` con `{"ok":false,"errore":"not found"}`.

### A. `GET /health` ([`servizio.py:950-960`](../services/graph/servizio.py#L950-L960))

Costruita da [`costruisci_health_payload`](../services/graph/servizio.py#L340-L361) e [`stato_artefatti`](../services/graph/servizio.py#L249-L337): restituisce **HTTP 200** se `artefatti.transizione.loaded == true`, altrimenti **HTTP 503** ([`servizio.py:344, 952`](../services/graph/servizio.py#L344)). Origine di ciascun campo:
- `ok`: booleano (`artefatti.transizione.loaded`, [`servizio.py:344`](../services/graph/servizio.py#L344));
- `contratto`: intero fisso `1` ([`servizio.py:354`](../services/graph/servizio.py#L354));
- `versioni.artefatto`: `engine.artefatto` da [`provenance.chiave_cache(path, pota=pota)`](../services/graph/provenance.py#L111-L122) ([`engine.py:274`](../services/graph/runtime/engine.py#L274)), oppure `null` se il motore non è caricato ([`servizio.py:346-350`](../services/graph/servizio.py#L346-L350));
- `versioni.ricetta`: [`parametri.impronta()`](../services/graph/parametri.py#L467-L478) (primi 16 hex dello SHA-256 di `SCHEDA`, [`servizio.py:357`](../services/graph/servizio.py#L357));
- `artefatti`: 6 voci (`transizione`, `vicini`, `assi`, `tassonomia`, `blacklist`, `grafo_v45`), ognuna con `present`, `path`, `sha` (primi 16 hex di `_provenance.sha256` o `sha256_file` da [`_estrai_sha_da_npz`](../services/graph/servizio.py#L231-L246); per `blacklist` da [`estrai_sha_blacklist`](../services/graph/kids.py#L82-L107)), `provenance` (uguale a `sha`) e `loaded`; `tassonomia` espone anche `vocab_path` ([`servizio.py:320`](../services/graph/servizio.py#L320)), `grafo_v45` ha `loaded: false` fisso e `note` ([`:329-336`](../services/graph/servizio.py#L329-L336));
- `scarti_semi`: copia di `_SCARTI_GIORNO` (`{ giorno, film, serie, totale }`, [`servizio.py:62-76, 360`](../services/graph/servizio.py#L62-L76)), azzerato al cambio data UTC in `_registra_scarti`.

```json
{
  "ok": true,
  "contratto": 1,
  "versioni": { "artefatto": "transizione-pota16.npz", "ricetta": "1a2b3c4d5e6f7890" },
  "artefatti": {
    "transizione": { "present": true, "path": "...", "sha": "...", "provenance": "...", "loaded": true },
    "vicini":      { "present": true, "path": "...", "sha": "...", "provenance": "...", "loaded": true },
    "assi":        { "present": true, "path": "...", "sha": "...", "provenance": "...", "loaded": true },
    "tassonomia":  { "present": true, "path": "...", "sha": "...", "provenance": "...", "loaded": true, "vocab_path": "..." },
    "blacklist":   { "present": true, "path": "...", "sha": "...", "provenance": "...", "loaded": true },
    "grafo_v45":   { "present": false, "path": "...", "sha": null,  "provenance": null,  "loaded": false,
                     "note": "non letto a runtime (sostituito da transizione-pota16.npz e vicini-top100.npz)" }
  },
  "scarti_semi": { "giorno": "2026-11-28", "film": 0, "serie": 0, "totale": 0 }
}
```

### B. `POST /scaffali` ([`servizio.py:989-1008`](../services/graph/servizio.py#L989-L1008), [`esegui_scaffali`](../services/graph/servizio.py#L536-L936))

È il motore vivo della home/feed personalizzato (contratto versione `2`). **La pipeline è cambiata il
09/12/2026** (mappa `grafo-v2`): non è più quella a 12 passaggi con `micro_tau`, `macro_merge` e floor
adattivo. Ora è, nell'ordine:

**1. Affinità e clustering.** `calcola_sim_affinity` costruisce la matrice densa dei semi (coseno sulle borse
dei top-100 vicini in `vicini-top100.npz`), poi `cluster_correlation` fa **Correlation Clustering**:
componenti connesse del grafo positivo `G+ = {S ≥ CLUSTERING_THETA}` (0,14), MILP esatto
(`scipy.optimize.milp`) sulle componenti fino a `CLUSTERING_MILP_MAX_COMP` (16), greedy + local search
sopra, e `_enforce_min_pair` per spezzare i cluster con una coppia estranea. Il motivo è misurato: con
average linkage a 0,02 tutto diventava **una catena** — `{American History X, Léon}` (0,443) e
`{Harry Potter, LotR}` (0,200) saldati da anelli a 0,04, una riga con una coppia interna a **0,000**.

**2. Guardia di ammissione.** Un cluster è un interesse solo se `coesione ≥ CLUSTERING_COESIONE_COPPIA_MIN`
(0,16) per le coppie, `≥ CLUSTERING_COESIONE_MIN` (0,14) per `|C| ≥ 3`, e `≥ CLUSTERING_COESIONE_SOLO_LIBRARY`
(0,22) se è fatto **solo** di watchlist. **Eccezione dichiarata**: due semi con la stessa `collection_id`
stanno insieme senza chiedere permesso alla coesione (pre-merge sulle saghe) — due capitoli della stessa
saga sono lo stesso interesse per definizione.

**3. Passata residua.** I semi che non entrano in nessun cluster servito si ri-clusterizzano con
`RESIDUI_FLOOR = 2`; se i loro titoli somigliano (Jaccard sui primi 20 ≥ `RESIDUI_JACCARD_ACCORPA`) a una
riga già scelta vengono **accorpati**, altrimenti diventano una riga. Resta perché è l'unico meccanismo che
oggi copre gli interessi piccoli, ma il suo obiettivo è sparire quando il clustering li coprirà da solo.

**4. Mini-righe per i segnali forti isolati.** Un seme `loved` o `liked` che resta fuori da ogni cluster
genera una riga propria da `MINIRIGHE_CAP = 20` titoli («Perché hai amato X» / «Perché ti è piaciuto X»), al
massimo `MINIRIGHE_MAX = 3`, in coda e dentro il budget `n`. Un isolato di sola `library` **non** genera
riga: una lista di desideri non è un gusto.

**5. Selezione.** Greedy submodulare (`select_shelves_greedy`): obiettivo
`Σ_s w_s·min(1, Σ_r a_sr) + λ_q·Σ q_r − λ_ov·Σ RBO(r,r')` con `q_r = coesione^α·(1+β·1[ha un loved/liked])`,
vincoli rigidi (max 1 riga per etichetta, max 1 per collection dominante, `RBO ≥ ACCORPA_RBO_HARD` ⇒
incompatibili) e **budget dinamico**: una riga entra solo se il guadagno marginale supera
`SELEZIONE_TAU_STOP`.

**6. Accorpamento e dedupe con RBO.** Al posto del Jaccard sui top-10 grezzi: **RBO `p = 0,85`** sui top-20
**già passati da `_diversifica_titoli`**. Sopra `ACCORPA_RBO_HARD` (0,45) le due righe non si servono
entrambe; sopra `ACCORPA_RBO_FUSIONE` (0,40) i semi della minore si accorpano alla maggiore **di sola
attribuzione** (peso 0 nel restart: la riga ospite non cambia titoli), un solo round, senza transitività.

**7. Ordinamento degli slot (Utility-MMR).** `U(r) = (0.40·W_sig_norm + 0.30·coesione +
0.20·exp(−min_eta/45)) / 0,90`, poi MMR con `MMR_GAMMA` rispetto agli ultimi 2 slot piazzati, in **una sola
passata** su tutte le righe non-mini. Il nome **non** è un termine del punteggio e non fa più blocco: fino al
13/12/2026 c'era un `+0,10·1[nominata]` e le righe si ordinavano in due gruppi separati (nominate prima,
senza nome dopo), così un'etichetta scavalcava una riga più forte e più recente. I tre pesi sono rimasti
quelli dichiarati e sono rinormalizzati a somma 1 dopo la rimozione del quarto termine, per non cambiare il
confronto con la penalità di ridondanza. Le mini-righe restano in coda.

**8. Nomi: il nome è il TEMA della riga, e la testa lo conferma** (`tassonomia.assegna_etichetta_cluster`,
ticket 04/07/08/11 di `tema-prima`). L'ordine è una **priorità**, non una classifica: una riga di un cluster
esce solo se il tema che le dà il nome si vede nei titoli che mostra.

- **Cos'è il tema** (`interessi.tema_riga`): le keyword **condivise da almeno metà dei semi** della riga
  **nel suo medium** (minimo 2) che hanno un'**etichetta in `ETICHETTE_KW`** — 365 voci italiane in
  `services/graph/etichette_kw.py` — e, per il nome, che compaiono in **almeno uno dei primi 5 titoli
  serviti**. L'ordine dei candidati è: più semi la portano, poi più rara (IDF), poi la parola. Il primo è il
  **tema principale**. La stessa funzione governa il veto sulle coppie, il nome, la guardia e il riordino
  dei titoli: prima erano tre definizioni diverse di «tema», ed è il motivo per cui una riga di sole serie
  poteva chiamarsi «Internet» per colpa dei due film del suo cluster.
- **Regola `saga`** (prima di tutto, ed esente dalla verifica perché è un fatto): la collezione TMDB del
  franchise, se almeno `SAGA_SEMI_MIN` (2) semi stanno nella stessa collezione per ≥ `SAGA_QUOTA_SEMI` (60%)
  **e** almeno `SAGA_RIGA_MIN_TITOLI` (6) dei primi 12 titoli serviti sono di quella collezione (ticket 14).
  Il nome è il **nome secco** del franchise (`Saw`), ricavato dalla testa comune dei titoli
  (`Saw III - …` / `Saw II - …` → `Saw`) perché `collection_name` non è negli artefatti;
  `NAMING_SAGA_PREFISSO` (vuoto) tiene la decisione come parametro. Con la sola quota sui semi 34 righe su
  40 si chiamavano col nome del franchise e ne mostravano 0-1 titoli: il canone ha 3.894 collezioni, mediana
  **2** titoli, e solo il 4% ne ha 6 o più. La riga che è davvero una saga è anche esente da
  `DIVERSITA_SAGA_MAX` (il cap per **quella** collezione sale a `min(len(collezione), cap)`, via
  `_coll_esente`): un nome che promette la collezione deve poterla mostrare.
- **Il nome è il tema**, tradotto dalla mappa; con due temi si forma il composto `A · B` (` · `, ordine
  alfabetico) solo se il secondo copre ≥ 2 semi, le due etichette non dicono la stessa cosa
  (`etichette_troppo_vicine`), il nome ci sta in `NAMING_MAX_CHARS` (32) **e la testa conferma anche la
  seconda parte** (≥ `RIGA_TESTA_MIN` dei primi 5 titoli): un composto è vero solo se lo sono entrambe le
  parti. La deduplica `nomi_gia_usati` scende al tema successivo invece di ripetere un nome, e solo fra le
  etichette che la testa conferma: se nessuna lo è, la riga non ha nome (e non viene servita, salvo
  ripescaggio).
- **Il formato è un prefisso, non un concorrente** (ticket 16): le keyword di `ROLE_FORMATO` (`anime`, `dal
  manga`, `dalle light novel`, `animazione 3D`, `documentario`…) non partecipano alla gara dei nomi — sono
  vere su tutta la riga e con IDF 2,97 battevano sempre un tema di contenuto. Se la testa è anime per ≥
  `FORMATO_PREFISSO_QUOTA` (80%), il formato torna come prefisso `Anime · <Tema>` (via
  `nome_con_prefisso_formato`), mai in modo anime, mai sopra i 32 caratteri, mai se il tema dichiara già
  l'origine (`Isekai`, `Shōnen`, `Mecha` — `ANIME_IMPLICITO`).
- **Righe a un seme** (ticket 17): `tema_riga(min_seed_hits=1)` ammette il concetto del seme (keyword in
  mappa, non di formato, il più specifico per IDF) e la guardia lo verifica come tutti gli altri: se non è
  in ≥ 3 dei primi 5 titoli, la riga resta senza nome. Prima una riga a un seme non poteva avere un tema per
  costruzione («Léon» → «Altri come Léon»); oggi → *Neo-noir*.
- **Arricchimento tassonomico**: una voce di `TASSONOMIA_36` che passa il suo test calibrato **e** la cui
  `keywords`/`firma` contiene il tema può sostituire l'etichetta («Anime shōnen» invece di «Shōnen»). Se non
  contiene il tema, non concorre: la tassonomia non nomina più una riga da sola.
- **La firma strutturale** (ticket 21): una voce di `TASSONOMIA_36` può portare `directors` (TMDB person id,
  come `DIR` nel canone) e `companies` (id del sidecar `graph/data/tmdb-studi.json`), e il predicato diventa
  una **disgiunzione tipizzata**: struttura obbligatoria (medium/anime/adulto/lingua/paese) **e** almeno una
  prova fra keyword/`firma` (≥ `min_confidence`), regista in lista, studio in lista. Serve perché TMDB non
  tagga i film Ghibli come `hand drawn animation`: *Animazione d'autore* non era verificabile su
  Totoro/Mononoke/Airone, e la riga si chiamava «Anime». `conferme_strutturali` conta il fatto sulla testa
  con la stessa maggioranza (`confermato`, 3 su 5) e lo stesso predicato ternario del canale keyword, e la
  nomina usa la stessa precedenza della guardia: il fatto prende il comando solo se il nome che resta è un
  **formato** o non c'è, mai sopra un tema di contenuto confermato. Le voci con una prova strutturale sono
  **due**, e sono quelle con copertura misurata (`Animazione d'autore`, `Blockbuster d'azione`): la lista è
  corta perché è misurata (`.scratch/tema-prima/copertura_strutturale.py`), non per prudenza.
- **La guardia a gradini**: una riga esce solo se **il nome che userà** (la keyword che dà l'etichetta, o
  entrambe le parti del composto) è in ≥ `RIGA_TESTA_MIN` (3) dei primi `RIGA_TESTA_N` (5) titoli. Prima la
  maschera copriva tutte le keyword del tema e il nome ne usava una: «Videogiochi» passava perché `anime`
  stava in 5/5. La verifica gira **dopo** la nomina finale (ticket 08), e le righe che non la passano non si
  buttano: se il profilo resta sotto `RIGHE_PAVIMENTO` (12) si riammettono in ordine di conferme decrescenti,
  prima 2 su 5 e poi 1 su 5, **fino al pavimento** — meglio una riga debole che un buco. Sono l'unica
  eccezione dichiarata al contratto del nome, e la misura le conta a parte (`--dettaglio` dell'audit).
- **Il metodo di misura è un contratto, non una funzione interna** (ticket 20):
  `.scratch/tema-prima/audit.py` prende il **testo del nome** come lo legge l'utente, lo spezza in parti, e
  per ognuna risolve il predicato sui **metadati grezzi** (keyword della matrice, collezione TMDB) usando una
  tabella congelata (`audit-predicati.json`, generata da `--congela`). Mai `sh.tema`, mai il contrario di
  `ETICHETTE_KW`. Il predicato è **ternario** (`TRUE`/`UNKNOWN`/`FALSE`: un titolo senza keyword non è una
  negazione, e max 2 UNKNOWN nei primi 5), il composto vale il **minimo** fra le parti, e i due numeri
  storici sono stampati entrambi («unione delle keyword» = 91,3% e «la keyword che dà il nome» = 79,0% sul
  dump del giro 2).
- **Le due regole della tassonomia** (invariate): test binomiale (`TASSONOMIA_ALPHA_FWER` corretto per il
  numero di voci, margine `TASSONOMIA_MARGINE_MIN`, confidenza `≥ TASSONOMIA_CONF_MIN`), prior `p_e` calcolato
  per voce e medium; i titoli serviti sono evidenza (Fisher con i semi) e le voci che affermano qualcosa di
  specifico dichiarano la loro `firma` (`Cyberpunk` → `cyberpunk`/`cyborg`/`transhumanism`; `Animazione per
  adulti` → `adult animation`; `Poliziesco britannico` → `scotland yard`, più `countries = {GB}`).
- **Regola 1 ritirata** (ticket 04/12): non c'è più una «keyword condivisa» che nomina da sola — il tema la
  sostituisce. `nomina_da_keyword_stabile`, `nomina_da_keyword`, `precalcola_bg_keyword_per_fascia` e i
  cinque `NAMING_KW_*` sono stati rimossi (nessun chiamante di produzione).
- **Astensione e stile**: fallback «Perché hai visto X» / «Altri come X» (formula scelta da un CRC32 dei
  semi, `NAMING_FALLBACK_MAX_CHARS` 48, scendendo da 3 a 1 titolo) **solo** per le righe senza tema, che non
  vengono servite. Italiano, iniziale maiuscola, separatore unico `NAMING_SEPARATORE` (` · `), niente `&`,
  ≤ `NAMING_MAX_CHARS`.
- **La leva di rollback** (ticket 09): `RIGHE_DA_TEMA = False` spegne **veto e guardia**, mai il diritto al
  nome. Le righe tornano a essere quelle del solo grafo + moltiplicatore, e si chiamano col tema dove il tema
  c'è, altrimenti «Perché hai visto X». `CLUSTERING_PROVA_TEMA` resta un alias deprecato per una release.

**9. Punteggio.** Per ogni candidato (`runtime/engine.py`, `_applica_modulazione`):

```
score(i | riga) = r_i · SI_age(i)^RARITA_GAMMA · Q(i)^RARITA_QUALITA_DELTA
```

- `SI_age` è la rarità **corretta per età** (`_rarita_da_eta`): z-score di `log1p(VOT)` dentro la coorte
  d'età (anno per anno negli ultimi 10, poi a passi di 5, fallback globale sotto 30 titoli), mappato in
  `[0,35; 1]`. Serve perché `vote_count` grezzo confonde **età** e nicchia: un film del 2026 con 1.200 voti
  non è raro, ha avuto pochi mesi (`RARITA_GAMMA = 0,30`, da rimisurare).
- `Q` è il bayesiano di V10 ma **asimmetrico**: nessun boost sopra 7,0 e penalizzazione netta sotto 6,2.
- **Popolarità calibrata per utente** (`CALIBRAZIONE_*`): nel re-ranking del top-k dentro un gate di
  `CALIBRAZIONE_GATE = 80` candidati, greedy che massimizza rilevanza meno divergenza JS fra la
  distribuzione di fasce della riga e `p_u(f)` del profilo (Dirichlet `k = 5`) spostata di
  `CALIBRAZIONE_SHIFT_TESTA = −0,10`. Misurato: `slot-testa` 41,2% contro il **44,8%** che gli utenti
  guardano davvero. Un γ unico per tutti era sbagliato: puniva i mainstream e sotto-calibrava la nicchia.
- I **semi** restano esenti da ogni modulazione: il loro punteggio è un diagnostico.

**10. Cap anti-monopolio** (`interessi._diversifica_titoli`): `DIVERSITA_SAGA_MAX = 1` sui primi
`DIVERSITA_SLOT_MAX = 20` slot, con `DIVERSITA_CANDIDATI_EXTRA = 40` di margine. Misurato: il massimo di
titoli della stessa saga nei primi 20 scende da **20 a 2**. `DIVERSITA_REGISTA_MAX = 2` è **quasi inerte** e
dichiarato tale: `DIR` è popolato al 91,2% ed è corretto, ma nessuna riga reale contiene più di 2 titoli dello
stesso regista (le righe nascono dall'unione di più semi).

**Payload atteso (`application/json`)**:
```json
{
  "semi": [
    { "key": "movie:603", "plays": 2, "eta_giorni": 12, "tipo": "loved" },
    { "tmdbId": 1396, "medium": "series", "plays": 1, "frazione": 0.85, "watched": true }
  ],
  "medium": "movie",
  "n": 16,
  "cap": 60,
  "esclusi": ["movie:155", 27205],
  "tono": 0.0,
  "complessita": 0.0,
  "kids": false,
  "opzioni": {
    "tono": 0.0,
    "complessita": 0.0,
    "filtri": { "anime": "exclude", "kids": false }
  }
}
```

- **Validazione rigorosa dei semi (`ALLOWED_SEED_KEYS`, [`servizio.py:120-123, 678-699`](../services/graph/servizio.py#L120-L123))**: sono ammesse esclusivamente le chiavi `key`, `tmdbId`, `tmdb_id`, `medium`, `plays`, `frazione`, `tipo`, `tipi`, `eta_giorni`, `watched`, `library_only`. Qualsiasi chiave extra (es. `peso`, `recente`, `da_titolo_nuovo`) causa **HTTP 400** esplicito. `key` richiede prefisso `movie:<id>` o `tv:<id>`; se manca `key`, `medium` è obbligatorio con `tmdbId`.
- **`n` e `cap`**: in Python `n` default è `8` ([`servizio.py:556`](../services/graph/servizio.py#L556)), `cap` default è `60` ([`:566`](../services/graph/servizio.py#L566)); Node invia `n = 16` (`SCAFFALI_PER_MODALITA` in [`src/cache/shelfKey.js:32`](../src/cache/shelfKey.js#L32)), mentre il tetto rigido di sicurezza del motore è `MAX_SCAFFALI_SERVITI = 24` ([`interessi.py:58`](../services/graph/interessi.py#L58)).
- **Filtri `kids` e `anime`**: accettati a root o dentro `opzioni` / `opzioni.filtri` ([`servizio.py:650-662`](../services/graph/servizio.py#L650-L662)). Applicati sui candidati **prima** di restituire gli scaffali: eventuali righe rimaste senza `titoli` vengono omesse invece di essere dichiarate vuote ([`:882-902`](../services/graph/servizio.py#L882-L902)).

**Specifica campi in ingresso e codici di errore (`POST /scaffali`)**:

| Campo | Obbligatorio | Ammesso / Default | Rifiuto / Limite (`servizio.py`) |
|---|---|---|---|
| `semi` | **Sì** | `list` di oggetti con sole chiavi in `ALLOWED_SEED_KEYS` (`:120-123`); `[]` → `200` vuoto (`:665-675`) | Assente o non lista → `400` (`:545-547`); chiave extra o `key`/`tmdbId`/`plays`/`frazione`/`eta_giorni`/`watched`/`library_only`/`tipo`/`tipi` invalidi → `400` (`:680-767`); nessun limite sul numero di semi |
| `medium` | No | `"movie"`, `"series"`, `"tv"` (`"tv"` → `"series"`) | Altri valori → `400` (`:549-554`) |
| `n` | No | Intero `>= 1` (default `8`, `:556`) | Booleano, `< 1`, non numerico → `400` (`:557-564`); output troncato a `MAX_SCAFFALI_SERVITI = 24` ([`interessi.py:1293`](../services/graph/interessi.py#L1293)) |
| `cap` | No | Intero `>= 1` (default `60`, `:566`) | Booleano, `< 1`, non numerico → `400` (`:567-574`); nessun clamp superiore in `servizio.py` |
| `esclusi` | No | `list` di `str \| int` (gli interi espandono `movie:<id>` e `tv:<id>`, `:802-809`) | Non lista o elementi non `str \| int` → `400` (`:577-582`) |
| `tono` / `cozy` | No | Numero in `[-1.0, 1.0]` (default `0.0`, letto in root o `opzioni`) | Booleano, `NaN`, fuori range → `400` (`:584-599`) |
| `complessita` | No | Numero in `[-1.0, 1.0]` (default `0.0`, letto in root o `opzioni`) | Booleano, `NaN`, fuori range → `400` (`:600-613`) |
| `kids` | No | `bool` o `"true"`/`"1"`/`"yes"` (default `false`, root/`opzioni`/`filtri`) | Altri valori trattati come `false` (`:80-97, 650`) |
| `anime` | No | `"only"` \| `"exclude"` (root/`opzioni.filtri`/`filtri`) | Altri valori ignorati come `None` (`:652-659`) |

Codici di risposta `POST /scaffali`: **`200`** successo ([`:666, 936`](../services/graph/servizio.py#L936)), **`400`** JSON malformato ([`:994-999`](../services/graph/servizio.py#L994-L999)) o validazione payload/semi ([`:542-767`](../services/graph/servizio.py#L542-L767)), **`503`** artefatti mancanti/non caricati (`transizione` `:616-625`, `vicini` `:628-637`, `assi` `:640-648`, `blacklist` con `kids=true` `:660-662`), **`500`** eccezione interna di `interessi.scaffali` ([`:826-827`](../services/graph/servizio.py#L826-L827)).

**Risposta HTTP 200**:
```json
{
  "ok": true,
  "contratto_versione": 2,
  "scaffali": [
    {
      "catalog_id": "yaca_...",
      "nome": "Thriller psicologici",
      "nome_display": "...",
      "nome_fonte": "tassonomia",
      "confidenza": 0.782,
      "medium": "movie",
      "anime": false,
      "slot": 1,
      "semi_rappresentativi": [{ "titolo": "...", "anno": 2010, "tmdbId": 11324, "plays": 2.0, "eta_giorni": 12.0 }],
      "semi_membri": [{ "titolo": "...", "anno": 2010, "tmdbId": 11324, "medium": "movie" }],
      "titoli": [{ "key": "movie:27205", "tmdbId": 27205, "medium": "movie", "punteggio": 0.041234, "anime": false }]
    }
  ],
  "statistiche": { "semi_totali": 476, "semi_coperti": 389, "righe": 16 },
  "diagnostica": { "semi_fuori_canone": 2, "semi_scartati": ["movie:1234567"] }
}
```
La chiave `diagnostica` compare **solo** se almeno un seme era fuori canone (al più i primi 20 in `semi_scartati`, [`servizio.py:928-935`](../services/graph/servizio.py#L928-L935)). Se `semi` in ingresso è `[]`, risponde `200` con `scaffali: []` ([`:665-675`](../services/graph/servizio.py#L665-L675)).

### C. `POST /vicini` ([`servizio.py:968-987`](../services/graph/servizio.py#L968-L987), [`esegui_vicini`](../services/graph/servizio.py#L434-L533))

Sostituisce il vecchio uso di `POST /raccomanda` per la ricerca *«simile a»*. **Non esegue PageRank**: legge direttamente le righe dei semi dalla matrice precalcolata `vicini-top100.npz`, normalizzando ciascun seme per la propria somma di riga `_W_AFF_DEG` (`1,0` di massa per seme, [`servizio.py:493-503`](../services/graph/servizio.py#L493-L503)), somma gli score, azzera i semi stessi e filtra sul `medium` richiesto.

- **Payload**: `{ "semi": [ { "tmdbId": 603, "medium": "movie" } ], "medium": "movie" | "series" | "tv", "cap": 60 }` (`cap` clamped a max `200`, [`servizio.py:463`](../services/graph/servizio.py#L463); `semi` deve essere una lista non vuota, altrimenti `400`).
  - `semi` (obbligatorio, `list` non vuota, nessun limite massimo sul numero di semi, [`servizio.py:447-449`](../services/graph/servizio.py#L447-L449)): a differenza di `POST /scaffali`, **non** applica `ALLOWED_SEED_KEYS` e accetta stringhe `"movie:<id>"`/`"tv:<id>"` oppure oggetti `{ key }` / `{ tmdbId|tmdb_id, medium|tipo }` (con fallback al `medium` della richiesta o `"movie"`, [`_chiave_seme`](../services/graph/servizio.py#L405-L431)).
  - `medium` (opzionale, `"movie" | "series" | "tv"`, altro → `400`, [`:451-455`](../services/graph/servizio.py#L451-L455)) e `cap` (opzionale, default `60`, intero `>= 1` altrimenti `400`, clamped a `200` con `min(cap, 200)`, [`:457-463`](../services/graph/servizio.py#L457-L463)).
  - Codici di errore: **`400`** JSON malformato ([`:974-978`](../services/graph/servizio.py#L974-L978)) o campi invalidi ([`:444-462`](../services/graph/servizio.py#L444-L462)); **`503`** artefatto `vicini-top100.npz` mancante ([`:468-469`](../services/graph/servizio.py#L468-L469)).
- **Risposta HTTP 200**: `{ "contratto": 2, "versioni": { ... }, "semi": { "n": 1, "scartati": 0 }, "vicini": [ { "tmdbId": 604, "medium": "movie", "punteggio": 0.123456 } ], "motivi": [] }`. Se nessun seme è nel canone risponde `200` con `vicini: []` e `motivi: ["semi fuori dal canone"]` ([`servizio.py:484-491`](../services/graph/servizio.py#L484-L491)).

### Chi usa cosa nell'applicazione Node

| Rotta | Chiamante lato Node | Client / Scopo |
|---|---|---|
| `POST /scaffali` | [`src/stremio/shelvesResolver.js`](../src/stremio/shelvesResolver.js), [`src/pool/index.js:481-515`](../src/pool/index.js#L481-L515) | [`graphClient.scaffali`](../src/clients/graphClient.js#L167-L226): genera gli scaffali dinamici del profilo (richiede `n = 16` per modalità) |
| `POST /vicini` | [`src/ricerca/compilatore.js:188-233`](../src/ricerca/compilatore.js#L188-L233) (`semiDaGrafo`) | [`graphClient.vicini`](../src/clients/graphClient.js#L84-L117): recupera fino a 100 vicini da idratare preservando l'ordine del grafo |
| `GET /health` | [`graphClient.getGraphHealthVersions`](../src/clients/graphClient.js#L41-L65), Docker `HEALTHCHECK` ([`docker-compose.yml:95-99`](../docker-compose.yml#L95-L99)) | Legge `versioni` (`artefatto`, `ricetta`) per invalidare cache scaffali/pool e verifica lo stato `ok` |

---

## ⚡ 3. Artefatti Runtime, Misure Reali e Deploy Docker

### Inventario degli artefatti montati in `/srv/yaca/services/graph/data:ro`

| Artefatto | Path servito di default (V46) | Dimensione su disco | RAM impegnata | Rigenerazione offline |
|---|---|---|---|---|
| **Transizione potata** | `data/v46-transizione/transizione-pota16.npz` ([`V46.md:51`](../services/graph/V46.md#L51)) | **9,5 MB** (V45: ~10 MB) | **~34 MB** (V45, [`README.md:32,115`](../services/graph/README.md#L32)) | `PYTHONPATH=services py -m graph.runtime.prepara --pota 16` (verso `v46-*`) |
| **Top-100 vicini** | `data/v46-vicini100/vicini-top100.npz` ([`V46.md:50`](../services/graph/V46.md#L50)) | **43 MB** (V45: 43,5–45 MB) | **~65–71 MB** (V45, [`README.md:32,116`](../services/graph/README.md#L32)) | `PYTHONPATH=services py -m graph.runtime.prepara --target vicini` |
| **Assi Tono / Complessità** | `data/assi-canone.npz` ([`README.md:94`](../services/graph/README.md#L94)) | **~94 KB** | **~0,6 MB** (612 KB) | `PYTHONPATH=services py -m graph.assi --build` |
| **Tassonomia keyword** | `data/kw-tfidf/` ([`servizio.py:281`](../services/graph/servizio.py#L281)) | n.d. (non annotato) | lazy al boot | pipeline offline TF-IDF |
| **Blacklist bambini** | `data/keyword-bambini/blacklist.json` ([`servizio.py:287`](../services/graph/servizio.py#L287)) | 400 keyword | vettore `kids_ok` (76.497 bool) | modulo [`kids.py`](../services/graph/kids.py) |
| **Metadati canone** | `data/metadati-canone.npz` ([`parametri.py:226`](../services/graph/parametri.py#L226)) | n.d. (non annotato) | caricato con `canon` / `Engine` | schema v2 (`VOT, VAVE, POP, ANNO, NEP, COZY, IMP, COLL, DIR`) |
| **Sidecar collocatore** | `data/collocatore/collocati.json` ([`docker-compose.yml:55`](../docker-compose.yml#L55)) | JSON compatto | letto da **`yaca-app`** (`semiNuovi.js`) | `collocatore` su titoli nuovi fuori canone |
| **Studi (case di produzione) per titolo** | `data/tmdb-studi.json` ([`interessi.py:_build_cluster_evidence`](../services/graph/interessi.py), [`canon.py:studi`](../services/graph/canon.py)) | ~2,25 MB (76.433 voci) | ~20 MB (dict Python, una volta) | `PYTHONPATH=services py -3 services/graph/upstream/estrai-studi.py` |
| **Lingua e paese per titolo** | `data/tmdb-lingue.json` ([`interessi.py:_carica_tmdb_extra`](../services/graph/interessi.py)) | ~1,9 MB | ~8 MB (dict Python) | `PYTHONPATH=services py -3 services/graph/upstream/estrai-lingue-paesi.py` |

> [!NOTE]
> `data/v45-transizione/` e `data/v45-vicini100/` restano sul disco del server accanto a `v46-*`: il rollback da V46 a V45 si fa cambiando `YACA_TRANSIZIONE_PATH` e `YACA_VICINI_PATH` senza ricostruire nulla ([`V46.md:56-66`](../services/graph/V46.md#L56-L66)). Non rimuovere `v45-*` o `v46-*` nei rollback applicativi ([`README.md:131`](../services/graph/README.md#L131)).

### Riferimento secco: V46 (servito) vs V45 (congelato / rollback)

| Dove sta cosa | V46 (servito di default) | V45 (congelato / rollback) | Prova (`file:riga`) |
|---|---|---|---|
| **Transizione servita** | `services/graph/data/v46-transizione/transizione-pota16.npz` | `services/graph/data/v45-transizione/transizione-pota16.npz` | [`docker-compose.yml:85`](../docker-compose.yml#L85), [`servizio.py:130-131`](../services/graph/servizio.py#L130-L131), [`engine.py:230-234`](../services/graph/runtime/engine.py#L230-L234), [`Dockerfile:15`](../services/graph/Dockerfile#L15) |
| **Vicini top-100** | `services/graph/data/v46-vicini100/vicini-top100.npz` | `services/graph/data/v45-vicini100/vicini-top100.npz` | [`docker-compose.yml:86`](../docker-compose.yml#L86), [`servizio.py:138-139`](../services/graph/servizio.py#L138-L139), [`interessi.py:163-164`](../services/graph/interessi.py#L163-L164), [`Dockerfile:16`](../services/graph/Dockerfile#L16) |
| **Triangolo sorgente** | `services/graph/data/v46/v46-triangolo.npz` (280 MB, 52.048.242 archi) | `services/graph/data/v45/v45-triangolo.npz` (50.660.592 archi) | [`V46.md:28-29, 49`](../services/graph/V46.md#L28-L29), [`V45.md:40`](../services/graph/V45.md#L40), [`servizio.py:276`](../services/graph/servizio.py#L276) |
| **Lock e pesi** | Pesi condivisi da `v45/pesi.json` (`8,4`); nessun file `.lock.json` V46 | `services/graph/recipes/V45.lock.json` + `data/v45/pesi.json` | [`V46.md:28`](../services/graph/V46.md#L28), [`V45.lock.json:1-61`](../services/graph/recipes/V45.lock.json#L1-L61), [`pesi.json:1-16`](../services/graph/data/v45/pesi.json#L1-L16), [`pipeline.py:30`](../services/graph/build/pipeline.py#L30) |
| **Guardia e rollback** | Default del codice e del compose | Impostare `YACA_TRANSIZIONE_PATH` e `YACA_VICINI_PATH` sui path `v45-*` (fallback `V45_*`); `data/v45/` non scrivibile da `prepara.py` | [`servizio.py:106-109, 135`](../services/graph/servizio.py#L106-L109), [`V46.md:56-63`](../services/graph/V46.md#L56-L63), [`prepara.py:70-76`](../services/graph/runtime/prepara.py#L70-L76), [`interessi.py:151-157`](../services/graph/interessi.py#L151-L157) |

### Misure reali di memoria e latenza (storiche datate per epoca)

- **V45 standalone `servizio.py` su profilo reale `warnok` (476 semi, 30 richieste sequenziali, post-rimozione V10 del 26/11/2026, riportate in [`services/graph/README.md:31-38`](../services/graph/README.md#L31-L38))**:
  - **RSS a riposo**: **299,1 MiB** · **Peak RSS working set**: **323,41 MiB**.
  - **Margine container (`mem_limit: 512m`)**: **188,59 MiB** di headroom (e **76,59 MiB** sotto la soglia di guardia di 400 MB).
  - **`POST /scaffali` warm**: **p50 = 1,525 s**, **p95 = 1,698 s** (target $\le 3,0\text{ s}$).
  - **`POST /vicini`**: **0,02 ms** con 1 seme, **0,8 ms** con 3 semi ([`README.md:37`](../services/graph/README.md#L37)), **~1 ms** con 20 semi ([`servizio.py:442`](../services/graph/servizio.py#L442)).
- **Misura psutil con i tre artefatti caricati (V45 pre-V46, novembre 2026, [`services/graph/README.md:133-136`](../services/graph/README.md#L133-L136))**:
  - **Server pronto a riposo**: **216,95 MB** RSS · **Clustering completo `scaffali()` su `warnok` (476 semi, 16 righe)**: **293,51 MB** peak RSS (**218,49 MB** di margine in 512 MiB; **106,49 MB** sotto 400 MB).
  - **Singoli componenti precalcolati (`prepara.py`, V45, [`README.md:65,73,89`](../services/graph/README.md#L65))**: `Engine.carica_transizione` pesa **190,7 MiB** peak (**1,05 s** avvio, **134 ms** / p95 **147 ms** su PageRank completo); `carica_matrice_affinita` **~418 ms / ~62 MB RAM**, laddove simmetrizzare il triangolo V45 grezzo a runtime toccava **1.007,6 MB** (clustering, OOM immediato in 512 MiB) o **~1.435 MiB** (`transizione`, `pota=16`: 1.434,9 MiB).
- **Storico V10 (17/10/2026, ora rimosso)**: il servizio V10 su 66.259 titoli / 3.497 bolle pesava **~128,4 MB** RAM con avvio **~2,05 s** ([`ENGINE.md`](ENGINE.md)).

---

## 🛡️ 4. Regole di Degrado ed Errori

| Condizione | Comportamento servizio Python (`servizio.py`) | Comportamento client Node (`graphClient.js` / chiamanti) |
|---|---|---|
| **Artefatto critico mancante (`transizione`, `vicini`, `assi`, `blacklist` con `kids=true`)** | Warning su `stderr` allo startup ([`servizio.py:364-391`](../services/graph/servizio.py#L364-L391)); `GET /health` -> **503** se manca `transizione`; `POST /scaffali` -> **503** con file mancante e comando di rigenerazione ([`:616-662`](../services/graph/servizio.py#L616-L662)) | [`shelvesResolver.js:220-262`](../src/stremio/shelvesResolver.js#L220-L262) degrada a `[]`; `pool` marca `graphCallFailed` con cache breve 60 s; [`compilatore.js:308-329`](../src/ricerca/compilatore.js#L308-L329) ripiega su query colonna |
| **`kw-tfidf` mancante (`tassonomia`)** | Warning a startup; `/scaffali` resta operativo (**200**) usando il fallback «Perché hai visto …» | Trasparente |
| **JSON malformato o chiave seme non ammessa** | **HTTP 400** esplicito con messaggio diagnostico ([`servizio.py:444-463, 542-613, 678-730`](../services/graph/servizio.py#L444-L463)) | `sanitizeScaffaliSeed` filtra preventivamente le chiavi sconosciute ([`graphClient.js:124-154`](../src/clients/graphClient.js#L124-L154)) |
| **Semi vuoti o tutti fuori canone** | `/scaffali` con `semi: []` -> **200** `scaffali: []` ([`:665`](../services/graph/servizio.py#L665)); `/vicini` fuori canone -> **200** `vicini: []`, `motivi: ["semi fuori dal canone"]` ([`:484`](../services/graph/servizio.py#L484)). **Mai** fallback popolare dal grafo | `semiNuovi.js` espande prima via sidecar `collocati.json` i titoli nuovi; se vuoto, nessun catalogo personale generato |
| **Timeout / servizio irraggiungibile** | `yaca-graph` isolato nel proprio container | `GRAPH_TIMEOUT_MS = 10000` (10 s) su `POST /scaffali` e `POST /vicini`; `2000 ms` su `GET /health` con cache RAM `60 s` ([`graphClient.js:20-21, 41`](../src/clients/graphClient.js#L20-L21)) |

---

## 🏊 5. Confine di Integrazione con Node (`graphClient.js`, `src/pool/`, `semiNuovi.js`)

Questa sezione copre **solo il confine di comunicazione** tra Node.js e il servizio Python. Le logiche interne di `src/pool/` (scoring profilo, impressioni, decadimento visto, idratazione e anime policy) sono documentate in [`ALGORITHMS.md`](ALGORITHMS.md).

- **Scaffali dinamici (`righeDelGrafo` e `shelvesResolver`)**: in [`src/pool/index.js:378`](../src/pool/index.js#L378) `righeDelGrafo` e [`buildSharedHeroCatalogs`](../src/pool/index.js#L590) interrogano `POST /scaffali` tramite `graphClient.scaffali` con `n = SCAFFALI_PER_MODALITA` (`16`, [`src/cache/shelfKey.js:32`](../src/cache/shelfKey.js#L32)) e salvano il risultato in `shelvesCache` (RAM + Redis) usando [`buildShelfCacheKey`](../src/cache/shelfKey.js#L82). [`src/stremio/shelvesResolver.js`](../src/stremio/shelvesResolver.js) fonde i risultati di film e serie e alimenta [`catalogDefinitionsFromShelves`](../src/catalog/registry.js#L311-L328) per il manifest di Stremio.
- **Sanitizzazione dei semi (`sanitizeScaffaliSeed`)**: [`graphClient.js:124-154`](../src/clients/graphClient.js#L124-L154) filtra ogni oggetto seme sulla whitelist `ALLOWED_SCAFFALI_SEED_KEYS` (`key`, `tmdbId`, `tmdb_id`, `medium`, `plays`, `frazione`, `tipo`, `tipi`, `eta_giorni`, `watched`, `library_only`), converte `tv -> series` e soprattutto **non inventa** `eta_giorni` se la sorgente non lo dichiara (il vecchio bug usava l'indice del seme facendo sembrare «visto oggi» un film di anni fa).
- **Espansione semi fuori canone (`espandiSemi`)**: prima di interrogare il servizio Python, [`src/pool/index.js:475-480`](../src/pool/index.js#L475-L480) invoca [`espandiSemi`](../src/pool/semiNuovi.js#L71-L102), che legge [`collocati.json`](../services/graph/data/collocatore/collocati.json) (riletto solo a cambio `mtime`) e sostituisce ogni seme sconosciuto al canone con i suoi 16 vicini nel canone distribuendone il peso (`pesoBase * v.peso / totale`). La chiave interna `da_titolo_nuovo` viene poi rimossa da `sanitizeScaffaliSeed` prima del `POST /scaffali` per rispettare `ALLOWED_SEED_KEYS`.
- **Contenuto storico spostato/superato**: le vecchie 10 famiglie editoriali fisse (`il_tuo_mondo`, `un_passo_fuori`, `uscite_nuove`, `nicchia_di_qualita`, `classici_imperdibili`, `punti_incontro`, `ultime_visioni`, `micro_cluster`, `mondo`), le specifiche statiche di [`getHeroPoolSpec`](../src/catalog/registry.js#L399) e `uscite-collocate.npz` (mai deployato) sono state superate dall'architettura a scaffali dinamici V45/V46.

---

## 🪤 6. Le Trappole Già Pagate

> [!IMPORTANT]
> **1. Chiave cache stale (`v17`, `CHIAVE_VERSIONE = 2`) e veleno a 7 giorni**
> Ancora critica, con versioni aggiornate rispetto alle stesure storiche (`v13`/`v15`): oggi `HERO_CACHE_KEY_VERSION` è `'v17'` ([`src/pool/index.js:39`](../src/pool/index.js#L39), schema `8` a riga `141`) e `shelvesCache` usa `CHIAVE_VERSIONE = 2` ([`src/cache/shelfKey.js:41`](../src/cache/shelfKey.js#L41)), combinata con le `versioni` (`artefatto`, `ricetta`) di `GET /health`. Senza bump di versione o `artefatto`/`ricetta` nella chiave, Redis serve payload obsoleti fino al TTL nominale di 7 giorni (`RECOMMENDATIONS_CACHE_TTL_MS` in [`src/config.js:32`](../src/config.js#L32)). Inoltre su guasto del grafo (`group.graphCallFailed`), [`src/pool/index.js:718-722`](../src/pool/index.js#L718-L722) abbrevia obbligatoriamente il TTL a **60 s** per evitare il «veleno a 7 giorni» da cataloghi vuoti.

> [!IMPORTANT]
> **2. Il `cap` va applicato DOPO i filtri (lato Node e lato Python)**
> Verificata su entrambi i confini: in Node [`idrataEImpaginaCandidati`](../src/stremio/idratazione.js#L172-L186) idrata a batch e conta gli elementi *dopo* [`cardSurvivesFilters`](../src/stremio/idratazione.js#L142) (`kidsMode`, `anime`) per non troncare prima e restituire scaffali corti o vuoti; in Python `Engine.raccomanda` applica `medium`, `esclusi`, `anime` e `kids` **prima** dell'`argpartition` top-k ([`engine.py:714-758`](../services/graph/runtime/engine.py#L714-L758)), e `esegui_scaffali` rifiltra `kids`/`anime`, allega `anime` su ciascun titolo ([`servizio.py:875`](../services/graph/servizio.py#L875)) ed elimina gli scaffali svuotati ([`servizio.py:882-902`](../services/graph/servizio.py#L882-L902)).

> [!IMPORTANT]
> **3. `node -e` che resta appeso indefinitamente**
> Tuttora vera: fare `require()` di moduli del prodotto (`src/pool`, `src/cache`, Mongoose/Redis) apre socket persistenti nell'event loop Node. Eseguire eventuali one-liner sempre con `timeout` e chiudendo esplicitamente con `process.exit(0)`.

> [!IMPORTANT]
> **4. Caricamento del triangolo grezzo in `yaca-graph` (OOM in 512 MiB)**
> Il container ha `mem_limit: 512m` ([`docker-compose.yml:82`](../docker-compose.yml#L82)), mentre caricare e simmetrizzare `v45-triangolo.npz` tocca **1.007,6 MB** sul clustering e **~1.435 MiB** sulla transizione ([`services/graph/README.md:49-50,73`](../services/graph/README.md#L49-L50)). Per invariante architetturale [`carica_matrice_affinita`](../services/graph/interessi.py#L146-L157) solleva esplicitamente `ValueError` se riceve il path di `v45-triangolo.npz`, accettando solo l'artefatto precalcolato `vicini-top100.npz`.

> [!IMPORTANT]
> **5. Disallineamento `tv` / `series` / `tmdb:<id>` e chiavi extra sui semi**
> Il canone Python codifica le serie come `tv:<id>` ([`servizio.py:405-430`](../services/graph/servizio.py#L405-L430)), mentre Node/Stremio usa `"series"` (`"tv"` nelle annotazioni di [`src/stremio/badges.js:27-40`](../src/stremio/badges.js#L27-L40) e [`mapDuckDbRowToMeta`](../src/indice/duckDbProvider.js#L283-L295) con `id`). `servizio.py` e `graphClient.js` convertono sempre `"tv" <-> "series"`; attenzione anche alle chiavi dei semi verso `POST /scaffali`, perché qualsiasi chiave non in `ALLOWED_SEED_KEYS` fallisce con HTTP `400`.
