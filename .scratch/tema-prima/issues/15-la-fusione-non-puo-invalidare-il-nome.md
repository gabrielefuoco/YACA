Status: open
Type: task

# 15 — La fusione per impronta non può invalidare il nome

## Perché

`FUSIONE_IMPRONTA` gira **dopo** la verifica sulla testa e **dopo** la nomina finale; rifà la PPR
sull'unione dei semi e sostituisce `titoli`/`size`, ma **non aggiorna** `tema`, `nome`, `_conferme`,
`_riordina_per_tema` e nemmeno `semi_membri`. Misurato (review 2B): **2 righe su 720 con nome a 0/5**
(«Apocalisse zombie · Suspense» sopra cinque anime), **51 righe su 510 con nome < 3/5** (11 delle quali
fuse), **80 righe su 720 con `semi_membri` incoerente** con `size` — e `semi_membri` è mostrato
all'utente nel popup.

## Cosa fare

Dopo `_sa.titoli = _tit` e `_sa.seeds_indices = _semi_u`:

1. ricalcolare `_sa.tema = tema_riga(...)` sui nuovi titoli;
2. ricalcolare `_sa.nome` con `assegna_etichetta_cluster(evidenza con il nuovo tema e i nuovi titoli)`
   (con `nomi_gia_usati` aggiornato di conseguenza);
3. ricalcolare `_conferme` e riapplicare la verifica: se la riga fusa non passa, **non fondere** (le due
   righe restano com'erano);
4. aggiornare `_sa.semi_membri` dai semi uniti;
5. riapplicare `_riordina_per_tema` sui titoli fusi.

In alternativa, più economico e accettabile: **non fondere** righe con temi disgiunti. Ma la fusione
deve restare un'operazione che non può produrre una riga con nome non confermato.

## Accettazione

- Sul banco: righe con nome confermato < 3/5 dopo la fusione: **0**; righe con `len(semi_membri) != size`:
  **0**; righe con `_conferme == 0` e `nome_fonte ∈ FONTI_NOMINATE` non-saga: **0**.
- `test_la_fusione_ricalcola_il_nome_e_i_semi` (riga fusa con tema, nome e semi ricalcolati).
- Nessuna regressione sul numero di righe servite (720 ± 2%).

## File

`services/graph/interessi.py` (blocco `FUSIONE_IMPRONTA` in `scaffali`).
