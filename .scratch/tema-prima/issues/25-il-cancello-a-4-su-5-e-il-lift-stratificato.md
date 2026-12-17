Status: open
Type: task

# 25 — Il cancello a 4/5, il lift stratificato, l'arricchimento locale

## Perché (misurato)

Il divario fra la nostra verifica (91,5%) e il giudizio umano (28,3% buone) ha una spiegazione
aritmetica: **una riga che passa 3/5 ha 2 intrusi su 5 nella prima schermata**. Distribuzione reale
sulle 541 righe di cluster con nome (`dump-giro5.json`, tabella congelata):

| conferme (minimo fra le parti) | righe | quota |
|---|---|---|
| 5/5 | 202 | 37,3% |
| 4/5 | 132 | 24,4% |
| **3/5** | **162** | **29,9%** |
| ≤2/5 | 45 | 8,3% |

**≥4/5 = 61,7%** (334 righe). Alzare il cancello costa ~200 righe: è il prezzo della verità, e va
dichiarato (il pool sarà più piccolo finché il ticket 26 non lo ricostruisce).

Secondo difetto: il **lift globale** mescola quattro popolazioni disgiunte (film/serie × anime/live).
`magic` ha lift globale basso perché unisce *Harry Potter*, *Magi* e *Totoro*, che il grafo non
collega; dentro lo strato giusto sale. Per questo il gate del giro 5 ha ucciso `magia`, `dal manga`,
`romantico`, `detective` — nomi che il proprietario vuole.

## Cosa fare

1. **Cancello** (`GateConfig`-equivalente in `tassonomia`/`interessi`): `RIGA_TESTA_MIN = 4` su 5
   (`RIGA_TESTA_N = 5`), con l'eccezione già dichiarata: 1 `UNKNOWN` ammesso se i restanti sono tutti
   TRUE; precisione ≥ 0,75 sui valutabili; max 1 UNKNOWN nei primi 5.
2. **Lift stratificato**: rigenerare `lift-etichette.json` con **quattro strati**
   `(movie|series) × (anime|live)`, e usare il lift **dello strato della riga**. Soglie: contenuto
   ≥ 5,0; ambientazione ≥ 15,0 (invariato). Il valore globale resta come fallback dichiarato.
3. **Arricchimento locale**: un tag può nominare solo se, nella testa, la sua prevalenza è ≥ 3× la
   prevalenza dello stesso tag nello strato (è il test che uccide i decenni e tiene `magia`).
4. **Non toccare** la generazione: questo ticket alza solo l'asticella.

## Accettazione

- Righe servite con nome a < 4/5: **0**.
- `magia`, `dal manga`, `romantico`, `detective` tornano **nominabili** quando lo strato lo sostiene
  (verifica: sul profilo vero il numero di concetti ammessi con lift stratificato ≥ 5 è ≥ quello del
  lift globale, e i decenni restano esclusi in tutti e quattro gli strati).
- Il crollo è misurato e dichiarato: banco da 545 nomi a un numero fra 300 e 360 (la stima è 334).
- `test_il_cancello_rifiuta_tre_su_cinque`, `test_lift_stratificato_salva_magia_e_uccide_anni_quaranta`.
- **Questo ticket non si consegna da solo**: la sua accettazione finale è "misurato e dichiarato",
  lo stato servibile arriva col 26.

## File

`services/graph/upstream/lift-etichette.py` (4 strati), `services/graph/data/lift-etichette.json`,
`services/graph/tassonomia.py`, `services/graph/interessi.py`, `parametri.py`.
