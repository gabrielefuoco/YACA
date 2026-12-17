Status: resolved (giro 1, run 384dc0e5)
Type: task
Blocked-by: 02

# 04 — Il nome è il tema: una sola regola al posto di tre che competono

`assegna_etichetta_cluster` oggi confronta tre congetture a posteriori (saga, keyword, tassonomia)
sui titoli serviti con la classifica `(copertura, specificità, confidenza)`, più il test binomiale
Bonferroni/Fisher di `nomina_cluster_calibrato`. Con il tema del cluster noto (ticket 02) il nome non è
una congettura: **è il tema**, tradotto dalla mappa (ticket 01).

## Cosa fare

Nuovo ordine in `assegna_etichetta_cluster`:

1. **saga** resta prima, invariata (una collezione esatta è più forte di ogni keyword).
2. **tema**: se il cluster ha ≥ 1 tema (keyword rara condivisa dai semi, dal ticket 02), il nome è
   `ETICHETTE_KW[tema]`; con più temi si sceglie per (numero di semi che lo contengono, idf) e il
   composto `A · B` (ordine alfabetico, `_composto`) solo se entrambi coprono ≥ 2 semi e la riga sta
   nei 32 caratteri.
3. **arricchimento tassonomico**: se una voce di `TASSONOMIA_36` passa il suo test **sui semi** e la
   sua `firma`/keyword include il tema, può **sostituire** l'etichetta (→ «Anime shōnen» invece di
   «Shōnen»); altrimenti non concorre. La tassonomia non nomina più da sola una riga senza tema.
4. **fallback** `"Perché hai visto X"` / `"Altri come X"` **solo** per righe senza tema, che dal ticket
   05 non vengono servite: in pratica restano le mini-righe.

`nomina_da_keyword_stabile` e `nomina_cluster_calibrato` si riducono al caso 3 (arricchimento) o si
ritirano se non serve più nessuno dei due. Le soglie `NAMING_KW_*`, `TASSONOMIA_COPERTURA_TITOLI_MIN`,
`TASSONOMIA_IDF_*` vengono rimosse se non lette.

## Accettazione

- Righe nominate con nome diverso dal tema condiviso dai semi: 0 (controllo automatico sul banco).
- Nessun nome duplicato per profilo (la deduplica `nomi_gia_usati` resta).
- I test di `tassonomia.py` che descrivono la classifica a tre fonti vengono riscritti o rimossi
  **nominativamente** in Esito; nessun test cancellato senza che sia elencato.
- REOZrGNRr3: nessun nome attuale buono cambia (*Anime shōnen*, *Isekai · Magia*, *Dark fantasy*,
  *Fantascienza post-apocalittica*, *Magia*).

## File

`services/graph/tassonomia.py` (`assegna_etichetta_cluster`, `nomina_cluster_calibrato`),
`interessi.py` (`_build_cluster_evidence` porta `tema` in evidenza), test in `services/graph/tests`.
