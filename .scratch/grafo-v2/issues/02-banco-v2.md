Status: open
Type: task
Blocked by: —

# 02 — Il banco v2: metriche 2D, controlli negativi, profilo corto

## Perché

Il banco attuale (`services/graph/runtime/bench_scaffali.py`) misura **320 posti piatti** su 100 utenti Trakt.
Il senior gli attribuisce quattro punti ciechi, e la storia di questa sessione gli dà ragione: ho scelto
`RARITA_GAMMA = 0,75` sul banco della *camminata* e quello delle *righe* l'ha smentito (22,29% → 20,67%).

I quattro buchi:

1. **nessuno sconto di posizione 2D**: trovare l'oro allo slot 16, posizione 19 vale come allo slot 1,
   posizione 1 — ma su Stremio l'utente vede 5–8 righe e 6–10 locandine;
2. **nessuna misura di ridondanza**: due righe che servono gli stessi 8 film non sono penalizzate;
3. **nessuna calibrazione della popolarità per utente**: la media globale di `slot-testa` nasconde che stiamo
   dando nicchia a chi vuole blockbuster;
4. **nessun controllo negativo di ablazione**: senza `RAND-CLUST` non si sa quanto del recall viene dal
   *clustering* e quanto dalla sola *diffusione PPR*.

## Cosa deve uscire

Un valutatore nuovo, **additivo** (il vecchio resta per confrontabilità), in
`services/graph/runtime/bench_scaffali_v2.py` o come estensione dichiarata del file esistente.

**Metriche** (per utente, poi aggregate; il codice del senior è pronto in §F.18 e va usato come base):

| metrica | cosa dice |
|---|---|
| `recall_320` | recall dedup sui 320 posti — **deve restare confrontabile col 21,54% attuale** |
| `recall_lt` | recall sulla sola fascia `mezzo+coda` |
| `ndcg_2d` | sconto riga × colonna (1/log2(r+2) × 1/log2(c+2)) |
| `efd_20` | Expected Free Discovery: premia un hit **solo se è reale**, pesato per la rarità corretta per età |
| `head_share` | quota di posti in testa — il KPI della popolarità |
| `pop_jsd` | divergenza fra distribuzione di popolarità dei semi dell'utente e del servito |
| `redundancy` | `1 - titoli_unici/titoli_serviti` |
| `mean_cohesion` / `worst_pair_frac` | coesione media delle righe; % di righe con una coppia interna < 0,03 |
| `n_shelves` | righe servite (per il budget dinamico, decisione 4) |
| `saga_max_p90` | p90 del massimo numero di titoli della stessa saga nei primi 20 |

**Controlli negativi obbligatori, in ogni tabella:**
- `POP-ONLY` (classifica globale di popolarità, stessi 320 posti);
- `RAND-CLUST` (stessi semi partizionati a caso, seed fisso, stessa PPR);
- `SHUFFLED-SLOTS` (le stesse righe in ordine casuale).

**Budget dinamico**: il modello degli slot non può più assumere 16 righe fisse (decisione 4). Il confronto va
fatto su **posti effettivamente serviti**, con il massimo comune (`min` fra le configurazioni) per il
confronto principale, e i posti extra riportati a parte. Altrimenti si ricrea la trappola già pagata: più
righe = più posti = più recall senza che nulla sia migliorato.

**Strato «profilo corto»**: seconda valutazione per gli stessi utenti campionando **solo gli ultimi 20–35
titoli** della parte training, tenendo intatto l'oro. Il profilo reale ha 18 film e 29 serie; i profili Trakt
ne hanno 80–400. Senza questo strato si calibra su un regime che l'utente non vive.

**Split Dev/Test**: 50 utenti per scegliere gli iperparametri, 50–150 toccati **una sola volta** per la
decisione finale, con `paired_bootstrap_ci` (il codice è in §F.18).

## Cosa NON deve uscire

- **Nessuna modifica al motore** in questo ticket: solo il valutatore. Se il banco v2 richiede di toccare
  `interessi.py` per esporre le coesioni per riga, va fatto con un parametro opzionale che non cambia il
  comportamento servito (o leggendo `sh.consistenza`, che già esiste).
- Non buttare `bench_scaffali.py`: la baseline `21,54% / 48% / 11,2 righe / saga 20` deve restare riproducibile
  con lo stesso comando.
- Nessuna dipendenza nuova (`sklearn` compreso).

## Come si verifica

```bash
# sul mate, artefatti di produzione, campione Trakt già pronto in /tmp/trakt_banco
docker run --rm -e TRAKT_DIR=/trakt -e UTENTI=100 \
  -v /tmp/trakt_banco:/trakt:ro -v /srv/yaca/services/graph/data:/app/services/graph/data:ro \
  ghcr.io/gabrielefuoco/yaca-graph:latest python -m graph.runtime.bench_scaffali_v2
py -m pytest services/graph/tests -q    # baseline 128 passed, 5 skipped
```

**Criterio di accettazione**: la configurazione attuale (produzione) deve riprodurre `recall_320 ≈ 21,5%` e
`slot-testa ≈ 48%`; se non li riproduce, il valutatore è sbagliato e si corregge **prima** di usarlo. La
tabella deve contenere i tre controlli negativi.

---

## Riferimento Senior

§F.18 (critica del protocollo + codice del valutatore: `EvalMetrics`, `valuta_utente_scaffali`,
`paired_bootstrap_ci`, `_js_divergence`), §F.19 (split Dev/Test, strato profilo corto, il profilo reale come
smoke test), §D.13 (`EFD@K` come metrica di discovery). Nel riepilogo operativo è il passo **(2)**.
