# Come YACA raccomanda

Questo documento spiega a chi sviluppa YACA *come e perché* funziona il motore di raccomandazione: quali numeri sono stati misurati, quali sono ancora scelte da rivedere, com'è costruito il grafo servito (`V45` congelato e `V46` attivo) e qual è il rapporto con lo studente denso. Per il contratto HTTP e i confini runtime con Node vedi [`RECOMMENDATION_GRAPH.md`](RECOMMENDATION_GRAPH.md).

---

## 1. Il vincolo di partenza

YACA gira nel browser o sull'app di una persona che ha già visto centinaia di titoli — ma il server di produzione (`yaca-graph`) dispone di **`mem_limit: 512m`** ([`docker-compose.yml:82`](../docker-compose.yml#L82)) e non esegue né download, né training, né costruzione del grafo.

Il compromesso adottato separa nettamente **offline** e **runtime**:
- **Offline**: il canone fisso di **76.497 titoli** ([`recipes/V45.lock.json:4`](../services/graph/recipes/V45.lock.json#L4)) viene fuso da 14 fonti eterogenee, potato top-16 in forma stocastica per la camminata (`transizione-pota16.npz`) e ridotto a top-100 non stocastico per il clustering (`vicini-top100.npz`).
- **A runtime (`POST /scaffali` / `POST /vicini`)**: il container carica i tre artefatti compatti (`transizione`, `vicini`, `assi-canone.npz`) più tassonomia TF-IDF e blacklist bambini; sulla cronologia dell'utente raggruppa i filoni di interesse, li nomina e diffonde la preferenza via PageRank personalizzato.

---

## 2. Il grafo: V45 congelato, V46 servito, lock e studente denso

### 2.1 Ricetta e pesi dei 14 canali

Il grafo copre **76.497 nodi** (`movie:<id>` e `tv:<id>`) e fonde **14 tipi di arco** comportamentali e di contenuto tramite **Reciprocal Rank Fusion** con `k = 15`, budget **top-100** per riga, filtri famiglia/titolo, **gate asimmetrico di popolarità** (`pop-gap 2.0`, `pop-slope 1.5`, `gate-k 10`), **damping animazione ×0,2** e **chiusura `log`** ([`services/graph/V45.md:21-23`](../services/graph/V45.md#L21-L23), [`services/graph/V46.md:20-26`](../services/graph/V46.md#L20-L26)).

> [!NOTE]
> **Dove vivono davvero i pesi dei canali**: i pesi dei 14 canali **non** sono definiti in [`services/graph/parametri.py`](../services/graph/parametri.py) (che governa diffusione, semi e vecchie regole di servizio), bensì nella ricetta congelata [`services/graph/recipes/V45.lock.json:5-20`](../services/graph/recipes/V45.lock.json#L5-L20) e in [`services/graph/data/v45/pesi.json:1-16`](../services/graph/data/v45/pesi.json#L1-L16) (somma totale `8,4`, invariata anche in [`V46.md:28`](../services/graph/V46.md#L28)). Rispetto alle stesure precedenti che accorpavano cinque canali sotto «0,15–0,2», il codice distingue **`CONTESTI = 0.2`** dagli altri quattro a **`0.15`**.

| Canale | Natura | Peso (`V45.lock.json:5-20` / `pesi.json:1-16`) | Cosa cattura |
|---|---|---:|---|
| `KWSEM` | Contenuto | **1,4** | Similarità semantica fra keyword TMDB |
| `RESID` | Comportamentale | **1,2** | Residui comportamentali puliti dalla popolarità marginale |
| `DIR` | Contenuto | **1,0** | Stessa regia |
| `LIST` | Comportamentale | **1,0** | Co-presenza nelle liste curate Trakt |
| `RRFST` | Denso distillato | **1,0** | Spazio dello studente denso (V45: `rrfstudent-norrfst`; V46: maestro 6 fonti) |
| `COVISION` | Comportamentale | **0,8** | Co-visione sulle storie utente (`alpha=0,5`, `kappa=3`, `minsup=2`) |
| `COLL` | Contenuto | **0,5** | Stessa collezione / saga TMDB |
| `CAST` | Contenuto | **0,4** | Cast condiviso |
| `PROD` | Contenuto | **0,3** | Casa di produzione |
| `CONTESTI` | Comportamentale | **0,2** | Contesti di visione e liste correlate |
| `CREWPROP` | Contenuto / Persone | **0,15** | V45: centroide studente; V46: camminata sul grafo dai film delle persone |
| `LISTSEM` | Comportamentale | **0,15** | Similarità semantica dei titoli/descrizioni di lista |
| `TRAMA` | Contenuto | **0,15** | Embedding della trama (Qwen3) |
| `TRIBU` | Comportamentale | **0,15** | Tribù di gusto (`seed=20261105`, `k=64`, `top=3`, `mainstream=4`, `beta=0,65`) |

### 2.2 Perché convivono V45 (congelato) e V46 (servito)

- **V45 (base congelata, non più ricostruibile da zero)**: **50.660.592 archi** ([`V45.md:3-44`](../services/graph/V45.md#L3-L44)). È equivalente a V42E dentro il rumore (`dev R@20` **0,026 vs 0,026**, banco curato **0,267 vs 0,267**, overlap top-6 su 100 titoli **80,5%**, `V45.md:31-32`). Tuttavia `rrfstudent-norrfst.npz` e `rrfstudent-v18.npz` sono stati cancellati nella pulizia del ticket 15: per questo V45 non è più rigenerabile da zero ([`tests/test_build_cli.py:15-20`](../services/graph/tests/test_build_cli.py#L15-L20), [`V46.md:3-6`](../services/graph/V46.md#L3-L6)). I suoi artefatti restano intatti su disco per rollback immediato (`prepara.py` vieta di scrivere in `data/v45/`, [`prepara.py:69-76`](../services/graph/runtime/prepara.py#L69-L76)).
- **V46 (grafo servito di default, ricostruibile)**: **52.048.242 archi** ([`V46.md:28-29`](../services/graph/V46.md#L28-L29), default in [`docker-compose.yml:85-86`](../docker-compose.yml#L85-L86) e [`servizio.py:126-140`](../services/graph/servizio.py#L126-L140)). Conserva pesi (`pesi.json`) e ricetta RRF di V45, sostituendo soltanto le due fonti perse: `RRFST` viene riaddestrato sul **maestro comportamentale di oggi** (sei fonti) e `CREWPROP` diventa una **camminata sul grafo** dai film delle persone ([`V46.md:10-16`](../services/graph/V46.md#L10-L16)).
- **Misura V46 vs V45 (`V46.md:31-43`, banco di ritenuta su 813 profili Trakt, storia tagliata al 20%, differenza appaiata)**:
  - **Tutti i bersagli**: `0,1826` (V46) vs `0,1809` (V45), differenza `+0,0017`, IC95 `[-0,0023, +0,0056]` (equivalente entro il rumore).
  - **Solo bersagli freddi (`COVISION <= 2`, 41,2% del canone)**: **`0,0100`** (V46) vs `0,0041` (V45), differenza **`+0,0059`**, IC95 `[+0,0017, +0,0111]` (**12 utenti migliorati, 1 peggiorato**).

| Dove sta cosa | V46 (servito) | V45 (congelato / rollback) | Riferimento (`file:riga`) |
|---|---|---|---|
| Transizione servita | `data/v46-transizione/transizione-pota16.npz` | `data/v45-transizione/transizione-pota16.npz` | [`docker-compose.yml:85`](../docker-compose.yml#L85), [`servizio.py:130-131`](../services/graph/servizio.py#L130-L131), [`engine.py:230-234`](../services/graph/runtime/engine.py#L230-L234), [`Dockerfile:15`](../services/graph/Dockerfile#L15) |
| Vicini top-100 | `data/v46-vicini100/vicini-top100.npz` | `data/v45-vicini100/vicini-top100.npz` | [`docker-compose.yml:86`](../docker-compose.yml#L86), [`servizio.py:138-139`](../services/graph/servizio.py#L138-L139), [`interessi.py:163-164`](../services/graph/interessi.py#L163-L164), [`Dockerfile:16`](../services/graph/Dockerfile#L16) |
| Triangolo sorgente | `data/v46/v46-triangolo.npz` (280 MB, 52.048.242 archi) | `data/v45/v45-triangolo.npz` (50.660.592 archi) | [`V46.md:28-29, 49`](../services/graph/V46.md#L28-L29), [`V45.md:40`](../services/graph/V45.md#L40), [`servizio.py:276`](../services/graph/servizio.py#L276) |
| Lock e pesi | Pesi da `v45/pesi.json` (`8,4`); nessun `.lock.json` V46 | `recipes/V45.lock.json` + `data/v45/pesi.json` | [`V46.md:28`](../services/graph/V46.md#L28), [`V45.lock.json:1-61`](../services/graph/recipes/V45.lock.json#L1-L61), [`pesi.json:1-16`](../services/graph/data/v45/pesi.json#L1-L16), [`pipeline.py:30`](../services/graph/build/pipeline.py#L30) |
| Rollback & freeze | Default del codice e del compose | `YACA_TRANSIZIONE_PATH` / `YACA_VICINI_PATH` sui path `v45-*` (fallback `V45_*`); `prepara.py` vieta scrittura in `data/v45/` | [`servizio.py:106-109, 135`](../services/graph/servizio.py#L106-L109), [`V46.md:56-63`](../services/graph/V46.md#L56-L63), [`prepara.py:70-76`](../services/graph/runtime/prepara.py#L70-L76), [`interessi.py:151-157`](../services/graph/interessi.py#L151-L157) |

### 2.3 Lo studente denso (`services/graph_dense/`) e il collocatore (`collocati.json`)

Nel percorso archiviato `.scratch/livello-latente/` / `.scratch/distillazione-grafo/` il modello denso aspirava a sostituire il grafo; le misure mostrarono che **fuso come canale (`RRFST`) dentro il grafo eterogeneo** batteva la sola camminata densa. Oggi [`services/graph_dense/`](../services/graph_dense/) non ospita più il trainer di produzione (i vecchi esperimenti sono in `.scratch/graph_dense-archive/`, vedi [`services/graph_dense/README.md:1-24`](../services/graph_dense/README.md#L1-L24)), ma contiene cache di dati storici e uno shim legacy (`build_graph.py`).

Nel prodotto attuale lo studente denso lavora in **due punti distinti**:
1. **Canale `RRFST` nella build offline**: entra con peso `1,0` nella fusione RRF (in V46 riaddestrato sul docente comportamentale a sei fonti).
2. **Collocatore per titoli nuovi fuori canone ([`services/graph/data/collocatore/`](../services/graph/data/collocatore/))**: poiché il canone è congelato a 76.497 titoli, un film o una serie usciti ieri verrebbero scartati come semi sconosciuti. Invece di ricostruire i quattro artefatti del canone, lo studente denso (`dim: 512`, `dim_vettore: 2560`, 7 fonti `KWSEM, DIR, COLL, CAST, PROD, CREWPROP, TRAMA` addestrato su `docente-comportamentale.npz`, [`studente-finale.config.json:1-22`](../services/graph/data/collocatore/studente-finale.config.json#L1-L22)) calcola offline i 16 vicini più affini nel canone e li scrive nel sidecar [`collocati.json`](../services/graph/data/collocatore/collocati.json). Il sidecar è montato read-only in `yaca-app` ([`docker-compose.yml:55`](../docker-compose.yml#L55)) e letto da [`src/pool/semiNuovi.js:24, 71`](../src/pool/semiNuovi.js#L24), che espande il seme sconosciuto prima della chiamata `POST /scaffali` distribuendone il peso sui 16 vicini.

### 2.4 Riproducibilità e lock (`services/graph/recipes/V45.lock.json`)

[`recipes/V45.lock.json`](../services/graph/recipes/V45.lock.json) è la fotografia completa usata da [`build/pipeline.py`](../services/graph/build/pipeline.py) (`--check` / `--build`) per verificare che una build V45 non diverga in silenzio. Contiene:
- `version`, `status`, `canon_len` (`76497`), `weights` (14 pesi), `tipi` (14 nomi) e `recipe` (`rrfst`, `tribu_seed`, `tribu_k`, `tribu_top`, `tribu_mainstream`, `tribu_beta`, `tribu_weight`, `covision_topk`) ([`V45.lock.json:1-45`](../services/graph/recipes/V45.lock.json#L1-L45)).
- **3 matrici sorgente congelate** (`CAST`, `DIR`, `PROD`) con hash di file e di matrice: nella ricostruzione grezza i `set` Python cambiavano l'ordine delle somme `float32` spostando i pareggi top-100 su 40 archi di `MIX` ([`V45.md:49-52`](../services/graph/V45.md#L49-L52)).
- **9.696 input cached** (`raw_and_foundation_sha256`), gli hash dei moduli Python del builder (`code_sha256`), gli hash dei 14 tipi pre/post-budget e di `MIX` (`d4767f94...`) / `v45-triangolo.npz` (`b2395aa7...`, [`V45.md:70-73`](../services/graph/V45.md#L70-L73)).

**Cosa succede se una sola impronta non combacia**: [`build/pipeline.py`](../services/graph/build/pipeline.py) interrompe immediatamente l'esecuzione con **`SystemExit`**:
- in `verify_frozen_source_types` se manca o è alterato uno dei tre NPZ congelati ([`:155-159`](../services/graph/build/pipeline.py#L155-L159));
- in `--check` se input cached, `code_sha256` o studente selezionato non corrispondono al lock ([`:467-469`](../services/graph/build/pipeline.py#L467-L469));
- al termine di `--build` se i 14 tipi, `MIX` o il grafo finale differiscono, preservando la directory di output per la diagnosi ([`:396-399`](../services/graph/build/pipeline.py#L396-L399)).

### 2.5 La potatura (`POTA_PER_RIGA = 16`) e il precalcolo offline

Tenere solo i migliori 16 archi per riga prima della normalizzazione riga-stocastica riduce la dimensione e **migliora la qualità della camminata** ([`parametri.py:37-42`](../services/graph/parametri.py#L37-L42), misura storica V10 del 15/10/2026):

| Cosa cambiava con la potatura (V10, 15/10/2026) | Prima (grafo pieno) | Dopo (`POTA_PER_RIGA = 16`) |
|---|---|---|
| Archi conservati | 100% | **12%** |
| Costo di diffusione | 1× | **8,7× più veloce** |
| Massa residua sui compagni di saga | 26,6% | **47,8%** (vs 0,011% casuale) |

In produzione la potatura non può girare a runtime: su V45 caricare e simmetrizzare il triangolo (50,66M archi) tocca **1.434,9 MiB** di picco RSS (`Engine`) e **1.007,6 MB** sul clustering (`interessi`), causando OOM immediato nel container da 512 MiB. [`runtime/prepara.py`](../services/graph/runtime/prepara.py) produce offline `transizione-pota16.npz` (~1,6M archi stocastici, 9,5 MB in V46) e `vicini-top100.npz` (~7,6M archi, 43 MB in V46), mantenendo il server a riposo a **216,95 MB** e il picco di `scaffali` a **293,51 MB**–**323,41 MiB** ([`services/graph/README.md:31-38, 133-136`](../services/graph/README.md#L31-L38)).

---

## 3. I segnali

Un titolo visto non vale quanto un titolo amato, e una serie di cento episodi non vale cento volte un film. Le costanti di base stanno in [`parametri.py:64-94`](../services/graph/parametri.py#L64-L94), le regole di combinazione in [`camminata.py:94-176`](../services/graph/camminata.py#L94-L176) (`calcola_peso_segnale`) e [`runtime/engine.py:614-628`](../services/graph/runtime/engine.py#L614-L628) (`_prepara_semi_vettore`):

- **Film** (`PESO_FILM_MAX = 3.0`): `base = min(plays, 3.0)`. Con cap vecchio a 20, agli utenti di soli film le poche serie assorbivano il 67–85% del peso totale; col limite corretto scendono al **31%** (misura su 253 utenti, [`parametri.py:64-68`](../services/graph/parametri.py#L64-L68)).
- **Serie** (`PESO_SERIE_BASE = 1.0`, `PESO_SERIE_FASCIA = 2.0`): `base = 1 + 2 × frazione_episodi_visti` (intervallo `[1, 3]`). Contano gli episodi completati rispetto al totale, non i play grezzi ([`parametri.py:87-94`](../services/graph/parametri.py#L87-L94)).
- **Tipo di segnale (`PESO_TIPO`) e regole di combinazione (`calcola_peso_segnale`, [`camminata.py:94-176`](../services/graph/camminata.py#L94-L176))**:
  - solo `library` (mai visto): **1,0** — decade non appena esiste un altro segnale;
  - `watched`: `base`;
  - `liked`: `2,0` (oppure `min(5.0, base + 1.0)` se anche `watched`);
  - `loved`: `3,0` (oppure `min(5.0, base + 2.0)` se anche `watched`; `4,0` con `liked`);
  - tetto assoluto di ogni seme in `Engine`: **`5,0`** ([`engine.py:628`](../services/graph/runtime/engine.py#L628)).
  In `POST /scaffali` il clustering e le camminate per filone ricevono il peso `plays`/`frazione` calcolato da [`interessi.py:1027-1036, 1090`](../services/graph/interessi.py#L1027-L1036).

> **Superata il 26/11/2026** (dalla rimozione di `motore.py`, archiviato in `services/graph/_archivio-v10/`): i parametri `RIPESCAGGIO_MAX = 2`, `RIPESCAGGIO_TOP_PCT = 0.15`, `RIPESCAGGIO_VAVE_MIN = 7.0` ([`parametri.py:78-86`](../services/graph/parametri.py#L78-L86)) valevano solo per il ripescaggio dalla watchlist in `motore.py`. Nel motore servito oggi tutti i semi noti entrano in `tutti_esclusi` ([`interessi.py:1059`](../services/graph/interessi.py#L1059)) e non vengono restituiti come raccomandazioni.

---

## 4. La diffusione e i filtri di retrieval

La diffusione è **PageRank personalizzato** sulla transizione potata (`POTA_PER_RIGA = 16`):

- **`ALPHA = 0.60`** ([`parametri.py:43-48`](../services/graph/parametri.py#L43-L48), misurato su 120 utenti): ad ogni passo il 60% della massa torna sui semi. Salire a `0,90` porta solo un +8,5% nel rumore facendo esplodere dal 65% al **91%** la massa dispersa sui titoli già visti; il vecchio `0,15` intuitivo era nettamente peggiore (`20,7×` contro `29,3×`).
- **`ITER = 20` con `PPR_TOL = 1e-5`** ([`parametri.py:49-56`](../services/graph/parametri.py#L49-L56)): l'early stopping L1 in [`camminata.py:227-292`](../services/graph/camminata.py#L227-L292) converge in media in **~10,4 iterazioni** producendo il **100% di identità** sul top-60 dei 10 profili di riferimento rispetto alle 20 iterazioni fisse.
- **Assi Tono e Complessità ([`assi.py`](../services/graph/assi.py), `PENALITA_ASSE_RETRIEVAL = 0.75` in [`parametri.py:341-344`](../services/graph/parametri.py#L341-L344))**: applica al retrieval `exp(-gamma * |slider| * dist)` sopra i valori continui in `[-1, +1]` di `assi-canone.npz` (a slider `0` è identico a no-op; a `±1` rimodula del 50–70% il top-20).
- **Filtri `medium`, `esclusi`, `anime` e `kids` a monte ([`engine.py:714-738`](../services/graph/runtime/engine.py#L714-L738))**: applicati in `Engine.raccomanda` **prima** dell'`argpartition` top-`k`, usando per `kids` i vettori generati dalla blacklist condivisa di 400 keyword in [`kids.py`](../services/graph/kids.py) (allineati al prodotto).

---

## 5. Gli iperparametri (`services/graph/parametri.py`)

Ogni costante di comportamento del motore è registrata nella tabella `SCHEDA` in [`services/graph/parametri.py:34-454`](../services/graph/parametri.py#L34-L454) con uno stato esplicito:

- **`MISURATO`**: fissato da un arbitro/esperimento replicabile (es. `POTA_PER_RIGA = 16`, `ALPHA = 0.60`, `PENALITA_ASSE_RETRIEVAL = 0.75`).
- **`DICHIARATO`**: scelta di prodotto (es. `PESO_FILM_MAX = 3.0`, `PESO_TIPO`, `FREDDO_SOTTO = 3`, `PPR_TOL = 1e-5`).
- **`INVENTATO`**: messo a mano in assenza di misura, da rivedere per primo (`da_rivedere()`, [`parametri.py:462-464`](../services/graph/parametri.py#L462-L464), es. `CATALOGHI_QUANTI = 10`, `CATALOGHI_TOP_PER_CATALOGO = 3`).

La funzione [`parametri.impronta()`](../services/graph/parametri.py#L467-L478) calcola uno SHA-256 troncato a 16 caratteri sulla tabella `SCHEDA` ed è esposta in `GET /health` sotto `versioni.ricetta`, invalidando automaticamente le cache Node quando cambia una soglia. *(Nota: le costanti legacy `TRIANGOLO` e `PARTIZIONE` alle righe `31-32` e gli iperparametri `IL_TUO_MONDO_*` / `MICRO_CLUSTER_*` appartenevano al vecchio runtime V10 `motore.py`, oggi rimosso dal servizio HTTP.)*

### Dove vivono gli iperparametri (fonte unica vs duplicazioni)

| Gruppo di parametri | Dove vive | Fonte autorevole e duplicazioni note |
|---|---|---|
| Diffusione, pesi segnali, `PENALITA_ASSE_RETRIEVAL`, banco, costruzione storica V10 | [`services/graph/parametri.py:34-448`](../services/graph/parametri.py#L34-L448) (`SCHEDA`) | Fonte unica Python per i runtime e per `impronta()`; `PESO_TIPO_FATTORI` in [`camminata.py:89-91`](../services/graph/camminata.py#L89-L91) legge `P.PESO_TIPO` |
| Pesi dei 14 canali (`8,4`), `canon_len = 76497`, `rrfst`, `tribu_*`, `covision_topk` | [`services/graph/recipes/V45.lock.json:1-46`](../services/graph/recipes/V45.lock.json#L1-L46) e [`data/v45/pesi.json:1-16`](../services/graph/data/v45/pesi.json#L1-L16) | I default CLI in [`build/pipeline.py:412-420`](../services/graph/build/pipeline.py#L412-L420) vengono verificati contro `lock["recipe"]` (`:434-444`); i parametri teacher/studente (`TOPK=25`, `EPOCHS=25`, `SEED=20261021`, ecc.) vivono in [`build/config.py:16-45`](../services/graph/build/config.py#L16-L45) |
| Soglie runtime di servizio (`DEFAULT_CAP=60`, `TAU_CONTROPARTE=0.025`, `MAX_SCAFFALI_SERVITI=24`, `TINY_PROFILE_FLOOR=8`, `ANIME_SHELF_THRESHOLD=0.80`) | [`runtime/engine.py:45`](../services/graph/runtime/engine.py#L45), [`interessi.py:57-71`](../services/graph/interessi.py#L57-L71) | Fuori da `SCHEDA` per scelta dichiarata ([`engine.py:48-52`](../services/graph/runtime/engine.py#L48-L52)); `GAMMA_DEFAULT` in [`assi.py:43`](../services/graph/assi.py#L43) legge `P.PENALITA_ASSE_RETRIEVAL` |
| Bayesiano IMDb (`BAYESIAN_M = 300.0`, `BAYESIAN_C = 6.5`) | [`parametri.py:205-209`](../services/graph/parametri.py#L205-L209) (letto da [`canon.py:584-585`](../services/graph/canon.py#L584-L585)) | Il commento in `parametri.py:206, 209` indica come fonte **`src/config.js:36-37`** (`BAYESIAN_MIN_VOTES=300`, `BAYESIAN_MEAN_VOTE=6.5`, v. [`ALGORITHMS.md §3.3`](ALGORITHMS.md#33-rating-bayesiano-node-vs-sql-duckdb)) |
| Flag adulto kids (`ADULTO_GENERI = "27,53,80"`, `ADULTO_KEYWORDS` = 23 ID) | [`parametri.py:318-326`](../services/graph/parametri.py#L318-L326) | Il commento in `parametri.py:317-326` li dichiara gemelli di **`src/catalog/kidsModeFilters.js:7-37`** (`ADULT_GENRE_IDS`, `ADULT_KEYWORD_IDS`) |

---

## 6. Esperimenti finiti in «no»

Questi esperimenti sono stati testati sugli arbitri storici e **bocciati** (`parametri.py`); non vanno reintrodotti senza una nuova misura comparativa:

- **`NIENTE_RECENZA = True`** ([`parametri.py:95-98`](../services/graph/parametri.py#L95-L98)): moltiplicare la recenza per le ri-visioni fa identico ai soli `plays` (`18,12×` vs `18,17×`).
- **`NIENTE_RANGO = True`** ([`parametri.py:99-101`](../services/graph/parametri.py#L99-L101)): decadimenti `1/i` o `1/log` peggiorano sensibilmente rispetto a nessun peso di rango (`15,9×` e `11,2×` contro `18,2×`).
- **`NIENTE_BOOST = True`** ([`parametri.py:102-105`](../services/graph/parametri.py#L102-L105)): aggiungere +10%/+20%/+50% agli ultimi 5–10 titoli è rumore (`17,85` -> `17,9–18,1`). La recenza conta come **selezione** (prendere solo gli ultimi 15 fa `47,5×`), non come moltiplicatore.
- **`SOGLIA_PORTAFOGLIO = None`** ([`parametri.py:57-61`](../services/graph/parametri.py#L57-L61)): non esiste una soglia per stabilire «quanti mondi sono accesi» — una cronologia casuale ne accende di più di una vera (`0,9×` costante). Il numero di righe richieste lo decide chi chiama (`n`).
- **`CATALOGHI_MIN_RIPETIZIONI` vuoto per progetto** ([`parametri.py:112-119`](../services/graph/parametri.py#L112-L119)): sui 11 cataloghi della famiglia «Registi» 0 titoli su 220 compaiono in più cataloghi perché sono curati per essere disgiunti.

---

## 7. Come si valuta, e cosa non si misura

Gli arbitri storici del motore (oggi archiviati in [`services/graph/_archivio-v10/measure/`](../services/graph/_archivio-v10/measure/)) fissano il taglio temporale: **70% più vecchio della storia come seme, 30% più recente come oro da predire**, escludendo profili sotto i **40 titoli nel canone** (`TAGLIO_TEMPORALE = 0.70`, `BANCO_MIN_TITOLI = 40`, [`parametri.py:347-353`](../services/graph/parametri.py#L347-L353)).

Per promuovere una modifica strutturale al grafo oggi si affiancano:
- le metriche di ranking su dev, banco curato e overlap top-6 sui 100 titoli (`V45.md:31-32`);
- il banco di ritenuta appaiato su **813 profili Trakt** al 20% holdout con intervallo di confidenza bootstrap (usato a novembre 2026 per promuovere **V46** sui bersagli freddi, [`V46.md:31-39`](../services/graph/V46.md#L31-L39));
- i banchi specifici di prodotto: **equilibrio** film/serie (253–300 utenti, [`parametri.py:67, 354`](../services/graph/parametri.py#L67)), gate controparti cross-medium (`TAU_CONTROPARTE = 0.025`, [`interessi.py:45-57`](../services/graph/interessi.py#L45-L57)) e validazione manuale qualitativa sui profili di riferimento (`warnok`, `pepsipex`, `carverclan`).

---

## 8. Il servizio: scaffali personalizzati e vicini

L'architettura storica V10 (`motore.py`, micro-cluster piatti, «il tuo mondo» / «un passo fuori», `POST /raccomanda`) è stata sostituita dal servizio V45/V46 su due endpoint operativi (`servizio.py`, rimozione V10 del **26/11/2026**):

1. **`POST /scaffali` ([`interessi.py`](../services/graph/interessi.py) + [`tassonomia.py`](../services/graph/tassonomia.py))**:
   - **Clustering sui filoni personali** usando `vicini-top100.npz` (vietato caricare `v45-triangolo.npz`, guardia esplicita `ValueError` in [`interessi.py:146-157`](../services/graph/interessi.py#L146-L157)).
   - **Separazione rigorosa del medium per riga (policy P2)** e **controparti permissive**: ogni scaffale genera una controparte nell'altro medium solo se `score_top1_controparte / score_top1_primario >= 0.025` (`TAU_CONTROPARTE = 0.025`, [`interessi.py:45-57`](../services/graph/interessi.py#L45-L57)). Scarta aberrazioni (es. *Classici d'autore* -> 2,01%) preservando ponti validi (*Cinecomic* -> *Peacemaker* 4,34%, *Animazione* -> *Dragons* 18,12%).
   - **Profili corti e anime**: sotto `TINY_PROFILE_FLOOR = 8` semi (`carverclan`, cronologie mono-seme) i cluster a 1+ semi omogenei vengono comunque serviti ([`interessi.py:60-64`](../services/graph/interessi.py#L60-L64)); uno scaffale viene marcato `anime: true` se almeno l'**80%** dei membri è anime (`ANIME_SHELF_THRESHOLD = 0.80`, [`interessi.py:66-71`](../services/graph/interessi.py#L66-L71)). Tetto massimo servibile: `MAX_SCAFFALI_SERVITI = 24` ([`interessi.py:58`](../services/graph/interessi.py#L58)).
   - **Etichette a due livelli**: match TF-IDF su `TASSONOMIA_36` (confidenza minima `0,50`) in testa e fallback parlante «Perché hai visto …» in coda.
2. **`POST /vicini` ([`servizio.py:434-533`](../services/graph/servizio.py#L434-L533))**:
   - Legge `vicini-top100.npz` normalizzando ogni riga seme con `_W_AFF_DEG` in modo che ogni seme versi esattamente `1,0` di massa (come PageRank). Su 100 profili Trakt al 20% holdout la normalizzazione di riga migliora recall@60 da `0,0873` a **`0,1114`** (contro `0,0759` del solo PageRank, [`servizio.py:493-503`](../services/graph/servizio.py#L493-L503)), restando a **0,02 ms** (1 seme) / **~1 ms** (20 semi).
3. **Budget memoria e latenze misurate (datate)**:
   - Con **V45 standalone** su `warnok` (476 semi, 30 chiamate sequenziali, post-rimozione V10 del **26/11/2026**, [`services/graph/README.md:31-38`](../services/graph/README.md#L31-L38)): **299,1 MiB** RSS a riposo, **323,41 MiB** peak RSS (**188,59 MiB** di margine nel container da 512 MiB), `/scaffali` **p50 = 1,525 s**, **p95 = 1,698 s**; misura psutil con i 3 artefatti (**novembre 2026**, [`README.md:133-136`](../services/graph/README.md#L133-L136)): **216,95 MB** a riposo, **293,51 MB** peak (**218,49 MB** di margine). *(Misura storica V10 del 17/10/2026 ormai rimossa: 128,4 MB RAM, avvio ~2,05 s.)*

---

## 9. Dove guardare

| Area | File / Directory | Ruolo |
|---|---|---|
| Servizio HTTP | [`services/graph/servizio.py`](../services/graph/servizio.py) | `GET /health`, `POST /scaffali`, `POST /vicini`, validazione e fallback |
| Motore runtime PPR | [`services/graph/runtime/engine.py`](../services/graph/runtime/engine.py) | `Engine.carica_transizione`, preparazione semi, filtri pre-cap |
| Clustering scaffali & P2 | [`services/graph/interessi.py`](../services/graph/interessi.py), [`tassonomia.py`](../services/graph/tassonomia.py) | Filoni personali, policy P2, $\tau=2,5\%$, `TASSONOMIA_36` |
| Assi & Kids | [`services/graph/assi.py`](../services/graph/assi.py), [`kids.py`](../services/graph/kids.py) | Penalità continua `tono`/`complessita`, blacklist 400 keyword |
| Camminata & Iperparametri | [`services/graph/camminata.py`](../services/graph/camminata.py), [`parametri.py`](../services/graph/parametri.py) | `calcola_peso_segnale`, `ppr`, `SCHEDA`, `impronta()` |
| Build & Lock V45 / V46 | [`services/graph/build/pipeline.py`](../services/graph/build/pipeline.py), [`V45.lock.json`](../services/graph/recipes/V45.lock.json), [`V45.md`](../services/graph/V45.md), [`V46.md`](../services/graph/V46.md) | Verifica lock byte-identica V45 e evoluzione ricostruibile V46 |
| Precalcolo & Bench | [`services/graph/runtime/prepara.py`](../services/graph/runtime/prepara.py), [`bench.py`](../services/graph/runtime/bench.py) | Generazione offline `transizione-pota16.npz`, `vicini-top100.npz`, RSS |
| Collocatore & Denso | [`services/graph_dense/README.md`](../services/graph_dense/README.md), [`studente-finale.config.json`](../services/graph/data/collocatore/studente-finale.config.json), [`collocati.json`](../services/graph/data/collocatore/collocati.json) | Legacy cache `graph_dense` ed espansione semi fuori canone via [`semiNuovi.js`](../src/pool/semiNuovi.js) |
| Confine Node | [`src/clients/graphClient.js`](../src/clients/graphClient.js) | `sanitizeScaffaliSeed`, timeout `10 s`, cache `/health` `60 s` |
| Keyword graph (separato) | [`services/keyword-graph/build_graph.py`](../services/keyword-graph/build_graph.py) | Generatore offline di `src/data/hierarchical_graph.json` |
