Status: open
Type: task
Blocked-by: 28

# 29 — Runtime: finestra 12, decenni esatti, PPR padre per le faccette, latenza < 2,2 s

## Perché

I valutatori vedono **12 titoli**, il cancellò verifica i **primi 5**: le posizioni 6-12 sono libere e si
riempiono di titoli fuori tema. Inoltre il qualificatore `era_2000s` copre `2000-2014` (bug dichiarato
dall'autore del progetto: per un umano «anni 2000» è 2000-2009), e la latenza è **3.040 ms** contro un
budget di 2.500.

## Cosa fare

1. **M1 — filtro hard sulla finestra 12**: nella PPR proiettata i titoli `FALSE` espliciti vanno a
   `-inf` (esclusi) almeno nei primi 20 slot; il cancello verifica i **primi 12** richiedendo
   **≥ 10/12 TRUE**, **≤ 2 UNKNOWN**, **0 FALSE** espliciti. Se dopo il filtro restano < `RIGA_LEN_MIN`
   (default 8) titoli sopra il pavimento (`≥ 1%` del punteggio top-1), la riga **muore** invece di
   riempirsi con la coda sporca.
2. **M3 — decenni esatti**: `'80` (1980-1989), `'90` (1990-1999), `2000` (2000-2009), `2010`
   (2010-2019), `recenti` (≥ 2020) — **niente `2000-2014`** — e maschera rigida su tutti i titoli della
   riga (`ANNO <= 0` escluso dal qualificatore).
3. **M6 — latenza**: (a) per una faccetta riusare il **vettore PPR del concetto padre** e applicarvi la
   maschera di epoca/tono, invece di una nuova colonna PPR; (b) spegnere le colonne del Correlation
   Clustering quando `CONCETTI_RIGHE = True`, tenendo le saghe grandi (collezione ≥ 6 nel canone) e i
   top **36-40** blueprint non ridondanti (pre-filtrati con la mappa di conflitto del ticket 28).
4. **M4 — dedup su finestra 12**: nel pool `overlap@5 <= 1` **e** `overlap@12 <= 2`; nella board
   giornaliera `overlap@5 == 0` **e** `overlap@12 <= 1`; conflitto di concetti (ticket 28-B) rispettato.
5. **M5 — `broad` non esce nudo**: un concetto `broad` (ticket 28-C) può entrare nel pool solo (a)
   composto con un concetto **specifico** co-occorrente verificato ≥ `BROAD_SECONDO_MIN` (9/12) sulla
   finestra 12 — es. `Seinen · Psicologico`, `Shōnen · Arti marziali` — oppure (b) specializzato per
   epoca o tono (`Seinen · cupi`, `Romantico · anni 2000`). Altrimenti **si scarta**.

## Accettazione

- **Purity@12** (quota di titoli TRUE nei primi 12) media **≥ 92%**, minimo ≥ 75%; `tail_leak` (titoli
  FALSE espliciti nei primi 12) **0**.
- **0 errori di decennio**: audit deterministico su `ANNO` dei primi 12 di ogni riga qualificata =
  **12/12** dentro l'intervallo dichiarato.
- **0 doppioni**: righe del pool con `overlap@12 > 2` = 0; board con `overlap@5 > 0` = 0.
- **latenza**: media per chiamata **≤ 2.200 ms** (da 3.040), misurata su 40 profili × 2 medium.
- Pool: mediana per profilo **≥ 18** (non deve crollare con il filtro hard), `P_eff` per profilo ≥ 15.
- Righe servite: 0 righe con nome-frase; 0 righe <4/5.
- `test_la_finestra_12_non_contiene_false`, `test_il_decennio_e_esatto_su_tutta_la_riga`,
  `test_broad_non_esce_nudo`, `test_il_riuso_ppr_padre_da_lo_stesso_ordine_della_colonna_dedicata`.

## File

`services/graph/interessi.py`, `tassonomia.py` (QUALIFICATORI), `parametri.py` (nuove soglie),
`services/graph/servizio.py` (se serve).
