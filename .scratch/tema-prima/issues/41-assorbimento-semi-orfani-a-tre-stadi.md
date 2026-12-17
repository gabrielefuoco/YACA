Status: open
Type: task
Blocked-by: 39, 40

# 41 — G10-4: assorbimento dei semi orfani a tre stadi

## Perché (profilo vero, 43% di semi sprecati)

Sul profilo `REOZrGNRr3`: **14/21 film e 12/39 serie esclusi** (26/60), fra cui 4 `loved`
(Chien 51, NieR:Automata, Robin Hood, Scrubs), 2 `liked` (Oppenheimer, Avatar - La leggenda di
Aang) e `watched` con molte visioni (Overlord 47 play, Scrubs 12, Mushishi 10). Le parole del
proprietario: «*i due Avatar, Figli dell'intelligenza artificiale, NieR potrebbero contribuire con
una riga; Scrubs (entrambi) potrebbero creare una riga per medical drama; Overlord è un isekai,
Ranma dovrebbe stare con gli anime shōnen; sono seed sprecati così*».

Tre popolazioni:
1. **semi che appartengono a righe esistenti ma non vengono assorbiti** (Overlord → Isekai, Ranma →
   Anime shōnen, Mushishi, D.Gray-Man, Avatar - La leggenda di Aang, Watchmen);
2. **coppie forti senza blueprint** (*Scrubs*+*Scrubs Medici* → Medical drama; i due *Avatar*;
   *Chien 51*+*Figli dell'IA*);
3. **singoli `loved`/`liked` isolati** (NieR, Oppenheimer, Robin Hood, Chien 51).

## Cosa fare (cascata a 3 stadi, dal rischio zero)

- **Stadio A — Assorbimento**: dopo aver formato e verificato le righe, ogni seme scoperto viene
  testato contro i predicati CNF/strutturali delle righe già promosse (o i top-12 della riga nel
  grafo, purché il seme non sia `FALSE` sul predicato). Se passa → entra in `semi_membri` e, se
  forte (`loved`/`liked` o plays ≥10), entra nel restart PPR della riga.
- **Stadio B — Raggruppamento via concetti strutturali**: gli orfani rimasti, proiettati su
  `X_struct`, si raggruppano se ≥2 (uno non `library`) condividono un concetto specifico, o se un
  orfano forte e uno debole si raggiungono via un concetto condiviso dei loro top-20.
- **Stadio C — Eccezione chirurgica a 1 seme solo per `loved`** (e `liked`/plays ≥10 se il medium ha
  <6 righe): concetto `specific` dal Width Index, lift ≥8, non broad; seme `TRUE` (mai `UNKNOWN`);
  cancello più stretto (0 FALSE nei 12, 0 UNKNOWN nei 5, ≥10/12 TRUE, massa PPR ≥0,12); tetto 2 righe
  per medium, mai `library`.

## Accettazione

- Profilo vero: copertura semi **34/60 → ≥46/60 (≥77%)**; **≥5 righe film** (erano 3); **≥3/4
  `loved` esclusi** recuperati (Chien 51, NieR, Scrubs, Robin Hood); Overlord assorbito in Isekai.
- Banco: copertura semi **≥60%**; le righe dello Stadio C **≤3% sbagliate** nel cieco (se no, lift
  minimo a 10 o si spegne lo Stadio C tenendo A+B).
- `test_un_orfano_forte_viene_assorbito_in_una_riga_esistente`,
  `test_lo_stadio_c_richiede_il_doppio_sigillo`.

## File

`services/graph/interessi.py`, `tassonomia.py`, `parametri.py` (`ORFANI_*`, `STADIO_C_*`).
