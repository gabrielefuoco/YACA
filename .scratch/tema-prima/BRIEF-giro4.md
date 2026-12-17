# Brief — ticket 21: la firma strutturale (regista, studio)

## Goal

Chiudere il **ticket 21**: una voce di tassonomia deve poter essere provata da un **fatto strutturale**
(regista, studio), non solo da una keyword TMDB — perché TMDB non tagga Ghibli come animazione
d'autore, e la riga dei film d'animazione del proprietario si chiama «Anime» invece di *Animazione
d'autore* solo per questo.

## Dove

Repo `C:/Users/gabri/APP/YACA` (Windows, `bash`, **`py -3`**). Working tree **non committato**: tre giri
di lavoro sono già dentro (giro 1 + 2 + 3). Costruisci sopra, non annullare niente.

Leggi: il ticket `.scratch/tema-prima/issues/21-la-firma-strutturale-regista-e-studio.md`, il report
del giro 3 (`~/.herdr/slaves/reports/ca284c62-*.md`, in particolare §1 ticket 16 e §3 il profilo
reale), e la sezione «firma strutturale» di `C:/Users/gabri/AppData/Local/Temp/yaca-handoff/HANDOFF.md`
(§5.5 e §7.2 punto 3).

## Env (le `YACA_*` sono no-op)

```bash
export YACA_TRANSIZIONE_PATH=services/graph/data/v46-transizione/pota100-lineare.npz
export YACA_VICINI_PATH=services/graph/data/v46-vicini100/vicini-top100.npz
export ASSI_CANONE_PATH=services/graph/data/assi-canone.npz
export KW_TFIDF_DIR=services/graph/data/kw-tfidf
```

Strumenti: `.scratch/tema-prima/{audit,audit_reale,misura,reale_vero,genera_dossier}.py`, i dump
`dump-giro3d.json` (stato attuale) e `reale-giro3.json` (profilo vero).

## Il fatto che devi usare (non inventare)

Il canone ha `DIR` (regista, id TMDB) e `ANNO`, `COLL`. I **registi sono già lì**: non serve un nuovo
artefatto per loro. Il sidecar serve solo per gli **studi** (`production_companies`), che nel canone
non ci sono: `services/graph/data/tmdb-studi.json`, prodotto da
`services/graph/upstream/estrai-studi.py` dai parquet TMDB in `.cache/tmdb` (guarda come fa
`upstream/estrai-lingue-paesi.py`, che ha già risolto lo stesso problema per lingua/paese).

Gli id dei registi vanno **letti dal canone** (risolvi per nome dai titoli, non scriverli a memoria):
l'esempio verificato è Miyazaki `608`, Takahata `628`, Kon `40333` — ma verificali tu su quei titoli.

## Ordine

1. Estendi `TaxonomyEntry` con `directors`/`companies` e il predicato a disgiunzione tipizzata
   (struttura obbligatoria AND (keyword OR regista OR studio)).
2. Estendi la **verifica del nome** (`confermato`) e la tabella congelata dell'audit, **senza** leggere
   `sh.tema`.
3. Sidecar studi + script.
4. Lista curata **piccola**: *Animazione d'autore* per prima, poi al massimo altre 4-5 voci, ognuna con
   la copertura misurata. Nessuna voce senza evidenza.
5. Misura: profilo vero, banco, audit, suite.

## Gate (bloccante)

- Profilo vero, film: **3 righe nominate su 6** (oggi 2) e la riga dei film d'animazione si chiama
  *Animazione d'autore* (o `Anime · Animazione d'autore`), confermata **≥3/5** col canale strutturale.
- Banco: `HeadPrecision@5 ≥3/5` (minimo fra le parti, audit del ticket 20) **≥ 90%** e righe servite
  **≥ 700**. Se il canale strutturale allarga le voci e la precisione scende sotto 90%, la lista curata
  va ridotta: **il fatto vince sulla copertura**.
- `py -3 -m pytest -q` → 227 verdi / 2 rossi preesistenti
  (`tests/test_graph_pipeline.py::test_i_metadati_riproducono_i_numeri_noti`,
  `services/graph/tests/test_interessi.py::test_premerge_saghe_senza_coesione_unisce_capitoli_separati`)
  / 5 saltati. Non toccare i due rossi.

Se il gate non passa, **scrivi il numero vero** e cosa hai provato. Non allentare la verifica per far
uscire il nome.

## Regole

- Ogni numero con il comando accanto. Nessun test adeguato all'esito.
- **Nessun commit, push, deploy, SSH.** La tornata in cieco la lancia il master.
- Nessuna dipendenza nuova, nessun LLM, CPU, determinismo (due run con `PYTHONHASHSEED` diversi →
  dump identico).
- Non toccare: grafo `W`, `engine.raccomanda_multi`, `U(r)`, le mini-righe come meccanismo.

## Cosa riportare

1. Cosa hai cambiato (file + funzioni) e **gli id dei registi risolti dal canone** (con il comando).
2. Le voci curate nuove: per ognuna copertura in testa su quanti profili.
3. Gate: profilo vero riga per riga (nome, fonte, primi 6 titoli, conferme per parte), banco
   prima/dopo, suite.
4. `git diff --stat`, artefatti nuovi (percorso, byte, sha256).
5. Rischi aperti e cosa non ha funzionato.
