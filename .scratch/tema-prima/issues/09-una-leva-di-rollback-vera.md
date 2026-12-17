Status: open
Type: task
Blocked-by: 07

# 09 — Una leva di rollback vera: spegnere il tema non spegne i nomi

## Perché

`CLUSTERING_PROVA_TEMA = False` oggi **azzera i nomi**: misurato 24 righe servite, **0 nominate**. La vecchia classifica a tre fonti non è spenta, è stata cancellata; il commento in `interessi.py` («la degradazione dichiarata è quella di prima») è falso. In produzione, se il tema sbaglia, l'unico rimedio è il revert dell'intero commit.

## Cosa fare

Un solo interruttore, `RIGHE_DA_TEMA` (default `True`), che governa **veto e guardia**, mai il diritto di avere un nome:

| | `True` (default) | `False` |
|---|---|---|
| clustering | coppie ammesse solo con tema in mappa condiviso | come prima del ticket 02 (solo grafo + moltiplicatore) |
| guardia sulla testa | attiva (ticket 08) | spenta |
| nome | dal tema della riga (07) | **dal tema della riga se esiste**, altrimenti `"Perché hai visto X"` |
| righe senza tema | non servite (con il ripescaggio del 08) | servite con il fallback |

Non si ripristina la classifica a tre fonti (sarebbero due sistemi di naming da tenere allineati). La degradazione dichiarata è **"le righe tornano a essere quelle di prima, con i nomi di prima dove il tema non c'è"** — non "zero nomi".

Aggiornare il docstring e il commento citati; rimuovere `CLUSTERING_PROVA_TEMA` o tenerlo come alias deprecato di `RIGHE_DA_TEMA` per una release.

## Accettazione

- `RIGHE_DA_TEMA=False` sul banco: righe servite ≥ quelle del baseline (942 ± 5%), righe nominate ≥ 40% (baseline 44,7%), **nessun profilo con 0 nominate**.
- `RIGHE_DA_TEMA=True`: identico al dump del ticket 08 (byte-identico a meno di `ms`).
- Test `test_il_flag_spegne_il_veto_non_i_nomi`.

## Decisione del proprietario da confermare

La review proponeva due alternative: (a) questa, (b) dichiarare che il rollback è il revert. Raccomando (a): costa una decina di righe e copre il caso realistico («il tema su questo profilo sta sbagliando») senza tornare indietro di tutto.
