# Brief — giro 2: i sette fix trovati dalla code review

## Goal (una frase)

Chiudere i ticket **07-13** di `.scratch/tema-prima/issues/`, cioè i difetti che la code review ha
trovato nel giro 1, e portare il motore a una versione che sul profilo vero del proprietario regge e
sui 40 profili sintetici può essere giudicata in cieco.

## Dove sta il lavoro

Repo `C:/Users/gabri/APP/YACA` (Windows, `bash`, Python **`py -3`**). Tutto il lavoro del giro 1 è
**non committato** nel working tree: costruisci sopra, non annullare niente (`git status` per vederlo).

Leggi, in quest'ordine, **prima** di toccare il codice:

1. `.scratch/tema-prima/map.md` — il difetto misurato e la destination, ora con l'esito del giro 1.
2. I **sei** report del giro 1:
   - `.scratch/tema-prima/issues/01-*.md` … `06-*.md` — cosa era stato chiesto (status: resolved);
   - `C:/Users/gabri/.herdr/slaves/reports/384dc0e5-339a-4ebf-bef3-0a5dea471c88.md` — **il report dello
     slave, con TRE numeri falsi** (segnalati dalla review A: il 38,6% del ticket 03 è 82,2%; «0 nomi
     diversi dal tema» sono 2; «61 voci» di mappa sono 58). Leggilo sapendo questo.
   - `C:/Users/gabri/.herdr/slaves/reports/1c71a788-1358-4d14-adc0-a6562873f8ff.md` — **review A**
     (numeri e accettazioni).
   - `C:/Users/gabri/.herdr/slaves/reports/09a54176-eb1a-436a-819b-c79b1889b7d8.md` — **review B**
     (codice, con file:riga per ogni finding).
3. I sette ticket nuovi **07 … 13** in `.scratch/tema-prima/issues/` (status: open): sono il tuo lavoro.
4. `services/graph/interessi.py` (`scaffali`, `clusters`, `_tema_dai_membri`, `_maschera_keyword_rare`,
   `_prova_catalogo_moltiplicatore`, `_riordina_per_tema`), `tassonomia.py`
   (`assegna_etichetta_cluster`, `nomina_da_saga`), `etichette_kw.py`, `parametri.py`.

## Ordine di esecuzione (dipendenze dichiarate nei ticket)

```
12 (pulizia, indipendente) ─┐
10 (igiene mappa, indipendente) ─┤
07 (un solo tema per riga) ─────┴─► 09 (flag) ─► 08 (verifica + pavimento) ─► 11 (superficie) ─► 13 (banco)
```

Il **07 è il cuore**: finché il tema è tre cose diverse, gli altri ticket curano sintomi. Non passare
oltre il 07 se il profilo vero non torna a ≥ 6 righe di film.

## Le due decisioni già prese (non chiederle)

- **09 — leva di rollback**: opzione (a), il flag `RIGHE_DA_TEMA` spegne **veto e guardia**, mai il
  diritto al nome. Con `False` le righe tornano a quelle di prima ma i nomi restano dove il tema c'è.
- **11 — nomi saga**: **nome secco del franchise** («Saw»), esposto come `NAMING_SAGA_PREFISSO = ""`
  così la decisione resta un parametro. 15 righe-saga oggi si chiamano «Altri come X», identico al
  formato dell'astensione, e 5 su 15 sfondano i 32 caratteri: entrambe le cose devono sparire.

## Configurazione di misura (i nomi veri, non quelli del brief di ieri)

**Ieri alcune env erano sbagliate** (review B, D10): il codice legge `ASSI_CANONE_PATH` e
`KW_TFIDF_DIR`, **non** `YACA_ASSI_CANONE_PATH` / `YACA_KW_TFIDF_DIR` (quelle sono no-op).

```bash
export YACA_TRANSIZIONE_PATH=services/graph/data/v46-transizione/pota100-lineare.npz
export YACA_VICINI_PATH=services/graph/data/v46-vicini100/vicini-top100.npz
export ASSI_CANONE_PATH=services/graph/data/assi-canone.npz
export KW_TFIDF_DIR=services/graph/data/kw-tfidf
```

Strumenti già pronti (non riscriverli, semmai estendili):
- `.scratch/tema-prima/misura.py` — dump del banco + tutte le metriche, `--analizza`, `--confronta`;
- `.scratch/tema-prima/run_misura.py` — una corsa con parametri sovrascritti;
- `.scratch/tema-prima/reale_vero.py` — **il profilo vero** (legge `.scratch/payload_reale.json`, 21
  film + 41 serie scaricati dal mate) e stampa nome, fonte, tema, primi 6 titoli;
- `.scratch/tema-prima/genera_dossier.py` — i dossier ciechi;
- `.scratch/tema-prima/dump-{prima,dopo}.json` — i due dump del giro 1.

Baseline (40 profili, `pota100-lineare`): 942 righe, 23,6/profilo, 44,7% con nome, caso A 155, caso D
150, tempo 2,77 s. Stato al termine del giro 1: 562 righe, 14,1/profilo, 13 profili sotto le 12 righe,
33,6% mini-righe.

## Il gate del ticket 13, passo 1 (bloccante)

```bash
py -3 .scratch/tema-prima/reale_vero.py --json .scratch/tema-prima/reale-fix.json
```

Deve dare **≥ 10 righe nominate** (film ≥ 6, serie ≥ 7), nessun nome contraddetto dai titoli, e
nessuna delle righe buone storiche sparita senza un sostituto ragionevole: *Anime shōnen*, *Isekai ·
Magia*, *Dark fantasy*, *Fantascienza post-apocalittica*, *Magia*, *Animazione d'autore*, *Animazione
3D*, *Neo-noir*, *Medical drama*, *Supereroi*, *Sitcom*, *Altri come Avatar*.

Al giro 1 i film erano scesi da 7 a **4** righe: se dopo il 07 non tornano almeno a 6, **fermati e
chiedi** (`slaves ask`) con i numeri in mano invece di forzare.

Poi il passo 2 (i 40 profili + dossier `dopo2`) e **fermati**: la tornata in cieco la lancia il master.

## Regole

- **Nessun commit, nessun push, nessun deploy, nessun SSH.** Il proprietario decide dopo la review.
- **Determinismo**: niente `random`, niente `hash()`, niente `set` iterato dove decide un ordine. Due
  run devono dare lo stesso dump (a meno dei campi di tempo).
- **Ogni numero nel report deve venire da un comando che hai eseguito**, riportato accanto. Il giro 1 è
  stato bocciato per tre numeri non riproducibili: non ripetere.
- Se un'accettazione non è raggiungibile, **scrivi il numero vero** e cosa hai provato: non aggiustare
  il test all'esito (review B ha trovato un test «adeguato» invece che difeso).
- Test target: `py -3 -m pytest -q` → oggi **210 verdi, 2 rossi preesistenti**
  (`tests/test_graph_pipeline.py::test_i_metadati_riproducono_i_numeri_noti`,
  `services/graph/tests/test_interessi.py::test_premerge_saghe_senza_coesione_unisce_capitoli_separati`),
  5 saltati. Non toccare i due rossi; non cancellare test senza elencarli.
- Niente modifiche fuori da `services/graph/`, `frontend/src/` (solo il badge), `docs/`, `.scratch/`.

## Cosa riportare

1. **Per ogni ticket 07-13**: cosa hai cambiato (file + funzioni), numero prima/dopo contro
   l'accettazione, raggiunta o no. Per il 13: profilo vero riga per riga (nome, tema, primi 6 titoli) e
   la tabella delle metriche oggettive con il comando.
2. **I tre numeri del giro 1** che la review A ha smentito: se li hai toccati, dimmi il valore vero.
3. **I test**: quanti verdi/rossi/saltati, l'elenco esatto di quelli aggiunti, riscritti e rimossi.
4. **`git diff --stat`** e i file non tracciati nuovi.
5. **I rischi aperti**: dove la soglia è fragile, cosa probabilmente non reggerà alla tornata in cieco.
