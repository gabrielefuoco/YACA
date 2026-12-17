Status: open
Type: task
Blocked-by: 42, 43

# 45 — G11-4: assorbimento dei semi orfani a tre stadi, blindato

## Perché (profilo vero: 31/60 semi esclusi, 48,3% copertura)

Sul profilo `REOZrGNRr3` restano fuori **31 semi su 60** (film 7/21, serie 22/39): fra cui 4 `loved`
(Chien 51, NieR:Automata, Robin Hood, Scrubs), 2 `liked` (Oppenheimer, Avatar - La leggenda di Aang) e
`watched` con molte visioni (Overlord 47 play, Scrubs 12, Mushishi 10). Le parole del proprietario:
«i due Avatar, Figli dell'IA, NieR potrebbero contribuire con una riga; Scrubs (entrambi) → medical
drama; Overlord è un isekai, Ranma con gli anime shōnen; sono seed sprecati così». Il giro 10 non
l'ha fatto (ticket 41 bloccato da G40).

## Cosa fare (cascata a 3 stadi, `risp3.txt` §2.4)

- **Stadio A — Assorbimento su righe esistenti**: ogni seme scoperto si testa contro i predicati
  CNF/strutturali delle righe già promosse (o i top-12 della riga nel grafo, purché il seme non sia
  `FALSE`). Se passa → `semi_membri` e, se forte (`loved`/`liked` o plays ≥10), restart PPR. Dopo il
  re-PPR **ri-controllare** `0 FALSE / 0 UNKNOWN nei primi 5`.
- **Stadio B — Bridge-grouping** sulla **`X_struct` tematica** (del ticket 43): ≥2 orfani (uno non
  `library`) con lo stesso concetto specifico, o un orfano forte e uno debole che si raggiungono via
  un concetto condiviso dei loro top-20.
- **Stadio C — 1 seme `loved`/`liked`** con doppio sigillo: concetto `specific` (`lift ≥8`,
  `width_index <0.45`), **vietati paesi, studi e fallback**, seme `TRUE` (mai `UNKNOWN`), cancello più
  stretto (`0 UNKNOWN` nei primi 5, `≥10/12 TRUE` o `≥8/8`), tetto 2 righe per medium, mai `library`.

## Accettazione

- Profilo vero: copertura **29/60 → ≥46/60 (≥77%)**, **≥5 righe film** (oggi 3), **≥3/4 `loved`
  esclusi recuperati**, *Scrubs* → **Medical drama**, *Overlord* assorbito in *Isekai*.
- Banco: copertura ≥ 55%; le righe dello Stadio C **≤3% sbagliate** nel cieco (se no, `lift` minimo
  10 o Stadio C spento tenendo A+B).
- `test_un_orfano_forte_viene_assorbito_in_una_riga_esistente`,
  `test_lo_stadio_c_richiede_il_doppio_sigillo`, `test_stadio_c_vietato_su_paesi_studi_fallback`.

## File

`services/graph/interessi.py`, `tassonomia.py`, `parametri.py` (`ORFANI_*`, `STADIO_C_*`).
