Status: open
Type: task
Blocked by: 01, 02, 03, 04, 05, 06, 07, 08, 09

# 10 — Parametri e documentazione congelati con l'IC 95%

## Perché

La regola della repo (`parametri.py`, testa del modulo) è che ogni iperparametro dichiari **stato**
(`MISURATO` / `DICHIARATO` / `INVENTATO`), valore, perché e dove è stato misurato. Dopo questa mappa cambiano
la maggior parte dei parametri del clustering, della popolarità e del serving: se restano a metà, la prossima
sessione riparte dalle intenzioni invece che dai numeri — esattamente il difetto che questa mappa cura.

In più `docs/RECOMMENDATION_GRAPH.md` descrive i 12 passi del clustering che il ticket 03 elimina: dopo il
merge direbbe il falso su `micro_tau`, `macro_merge`, `unnameable rule`, floor e passata residua.

## Cosa deve uscire

**a) `parametri.py`**:
- i parametri **morti** si rimuovono dichiarandolo: `micro_tau`, `macro_tau`, il floor adattivo, `RESIDUI_*`,
  `TASSONOMIA_MIN_MEMBRI` (sceso a 2, resta come guardia), `PROFILO_PESO`/`PROFILO_GATE` (restano a 0 come
  canale cross-medium, con la nota);
- i parametri **nuovi** entrano con stato, valore, **IC 95%** e il banco di riferimento:
  `CLUSTER_THETA` (0,14), `CLUSTER_COH_PAIR` (0,16), `CLUSTER_COH_GROUP` (0,14), `CLUSTER_COH_LIBRARY` (0,22),
  `STAPLE_SPLIT_SOGLIA` (25), `RARITA_GAMMA` (rimisurato su `SI_age`), `RARITA_QUALITA_DELTA`,
  `WATCHLIST_QUOTA_MAX` (0,25), `SELEZIONE_*` (`λ_q`, `λ_ov`, `hard_overlap`, `τ_stop`), `MMR_*`,
  `ACCORPA_*` (`τ_cent`, `RBO p`, `λ_acc`), `NOMINA_*` (`α_fwer`, `min_margin`, `conf_min`);
- ogni voce con la **data** e la frase che spiega **cosa** ha deciso (non «misurato», ma «misurato: 22,29% →
  21,93%, −1,6% relativo»).

**b) `docs/RECOMMENDATION_GRAPH.md`**: la sezione del clustering va riscritta sui passi nuovi (Correlation
Clustering, guardia di coesione, nessun floor, mini-righe, selezione, ordinamento, naming), con i riferimenti
`file:riga` **verificati a mano** (convenzione del 04/10/2026). Le trappole pagate si aggiungono: la catena a
0,02, il floor con incentivo invertito, la statistica che conta righe filtrate, `getattr(...) or default`,
la cache del manifest non chiavata sulle versioni.

**c) `docs/ENGINE.md`**: la formula del punteggio (`SI_age`, `Q` asimmetrico, calibrazione per utente) e il
significato di `PROFILO_PESO = 0`.

**d) `docs/CHANGELOG.md`**: una voce per la mappa, con i numeri prima/dopo del banco v2.

**e) `map.md`**: le decisioni superate si marcano (convenzione del 06/10/2026) — in particolare `RARITA_GAMMA =
0,75` scelto il 09/12 sul banco della camminata e smentito il giorno stesso da quello delle righe.

## Cosa NON deve uscire

- Nessun documento nuovo: il valore del distillato è che sta in poche pagine. Se serve un documento nuovo, la
  domanda giusta è perché il confine non si spiega in uno.
- Non lasciare in `parametri.py` un parametro «per compatibilità» che nessuno legge: si rimuove e si dichiara.
- Non citare misure senza il numero e la data.

## Come si verifica

1. `py -c "import sys;sys.path.insert(0,'services');from graph import parametri as P;print(P.impronta())"` —
   l'impronta è cambiata, e ogni parametro `MISURATO` cita un banco **esistente** nel repo.
2. Per ogni `file:riga` citato nei doc nuovi: il file esiste, la riga esiste, la funzione citata è quella
   (controllo a mano, uno per uno).
3. Un lettore che non ha seguito questa mappa legge `docs/RECOMMENDATION_GRAPH.md` e sa **come si serve una
   riga oggi**, senza aprire `interessi.py`.
4. `py -m pytest services/graph/tests -q` e `py -m pytest tests -q`: i totali incollati.

---

## Riferimento Senior

Riepilogo operativo (§«Registra ogni soglia promossa in `parametri.py` con stato `MISURATO`, valore IC 95% e
commit/banco di riferimento»), §F.19 punto 4, §E.17 (la soglia `p* = 0,80` da documentare), §0 (le sei critiche
che motivano le rimozioni).
