Status: resolved
Type: task
Blocked by: 10

# 11 — La parità bit-per-bit di `/scaffali`

## Perché

Il motore è stato tarato in venti giri (`tema_prima_giro2..23`, impronta, fixture di parità).
Aggiungere un ingresso nuovo significa toccare `esegui_scaffali` (`services/graph/servizio.py`) e
`interessi.scaffali` (8.668 righe): il rischio è che, estraendo la funzione pura del clustering,
cambi l'ordine dei rami o dei float, e le righe di oggi diventino altre. Il requisito «tutti i
test esistenti restano verdi» qui vale alla lettera.

## Cosa deve uscire

- La funzione pura del clustering **estratta** da `esegui_scaffali`, riusata da `/scaffali` e dal
  nuovo ingresso: nessuna copia.
- Test di parità: stessi ingressi di oggi ⇒ `/scaffali` identico **bit-per-bit** (confronto
  profondo del JSON).
- I test esistenti del motore restano verdi, compresi quelli di latenza (<1,5 s) e di memoria
  (<400 MB di RSS): il nuovo ingresso non deve allungare il giro senza gruppi.
- Un test per il caso con gruppi dichiarati: la riga nasce verificata, senza titoli in due righe.

## Cosa NON deve uscire

- Cambiamenti di taratura, soglie, pesi o nomi: non è questo il ticket.

## Come si verifica

`pytest services/graph/tests` verde; la fixture di parità confrontata prima/dopo; il JSON di
`/scaffali` su un profilo di prova è identico byte per byte.

## Esito

### Cosa è stato fatto

Il ticket 10 ha scelto **la stessa rotta** (campo `gruppi` di `POST /scaffali`), quindi non c'è un
secondo ingresso: la funzione del clustering è **una** e la chiamano tutti e due i casi.

| file | cosa |
|---|---|
| `services/graph/interessi.py` | `scaffali` diventa il guscio pubblico (con `gruppi`); il corpo di 3.500 righe di oggi si chiama `_scaffali_automatici` ed è **la funzione pura del clustering estratta**. Nuove: `_risolvi_semi` (semi → righe di canone, estratta dal corpo), `_semi_riga_da` (vettore di restart coi pesi, estratta dalla closure), `_cap_riga` (i due cap di una riga), `_righe_dichiarate` (le righe del chiamante), `_assegna_titoli_esclusivi` (un titolo in una riga sola), `_medium_di_gruppo`. `Shelf.confidenza` diventa `float \| None`. |
| `services/graph/servizio.py` | `valida_gruppi` (funzione **pura**, nessun motore: gruppi normalizzati o messaggio di 400), chiamata in `esegui_scaffali` prima di ogni scorciatoia; `gruppi=` passato a `I.scaffali`; `confidenza` serializzata `null` quando è `None`. |
| `services/graph/tests/test_gruppi_dichiarati.py` | 23 test: parità, riga dichiarata, esclusività, budget `n`, casi limite, 400, `valida_gruppi` pura. |
| `services/graph/tests/fixtures/scaffali_parita_sintetico.json` | la fotografia del JSON di `/scaffali` **presa prima di toccare il motore** (fixture sintetico, `n=8`). |

Nel giro senza `gruppi` il guscio fa una cosa sola: `_scaffali_automatici(...)`, senza rami nuovi.

### Prova di parità

Nove richieste (fixture sintetico): `n=8`, `medium=movie`, `medium=series n=4`, `tono/complessita`,
`kids`, `esclusi`, `filtri.anime=only`, `board_giorno`, `gruppi: []`. JSON salvato prima e dopo:
**tutti e nove identici byte per byte** (11.380 byte per il caso base). La fotografia del caso base
è versionata e il test `test_senza_gruppi_il_json_e_identico_alla_fotografia_di_oggi` la confronta
a ogni giro; `test_gruppi_assente_vuoto_o_null_non_spostano_un_byte` copre `[]` e `null`.

### Pytest

- `py -m pytest services/graph/tests -q`: **359 passed, 7 skipped, 7 failed** (prima: 336 passed,
  7 skipped, **gli stessi 7 failed**). I 7 rossi sono preesistenti sul ramo e non dipendono da
  questo ticket: 5 chiedono `.cache/trakt/users` (non versionata, qui si ripiega sul fixture
  sintetico: `test_tema_prima_giro19/20/21`), 1 chiede l'artefatto `pagerank-globale.npy`
  ricostruibile (`test_tema_prima_giro8`), 1 è `test_premerge_saghe_senza_coesione...`.
- Latenza e memoria (si accendono con `YACA_SLOW=1`): `test_peak_rss_scaffali_warnok_under_400mb`
  **passa**; `test_scaffali_latency_warnok_under_1_5s` è **2,03 s anche prima** della modifica
  (misurato con `git stash`: 2,03 s prima, 2,03 s dopo — stessa macchina, stesso fixture
  sintetico dei 30 semi). Con `gruppi` il giro non si allunga: 0,55 s senza gruppi contro 0,48 s
  con un gruppo, 0,67 s contro 0,70 s con due gruppi (profilo da 39 semi, processo caldo).

### Decisioni prese (dove il contratto taceva)

1. **Il medium della riga dichiarata è quello dei suoi semi** (maggioranza, a parità `movie`). Il
   `medium` della richiesta resta il filtro delle righe automatiche: una riga di serie non
   diventa un catalogo di film perché la richiesta era per i film. `catalog_id` = `yaca_<riga>_<medium>`.
2. **`riga` ripetuta ⇒ 400**: è l'identità del `catalog_id`, due gruppi con lo stesso id sarebbero
   un catalogo solo servito due volte. Due gruppi con lo stesso **nome** restano ammessi (id diversi).
3. **Un seme ripetuto dentro lo stesso gruppo conta una volta** (idempotente); in due gruppi ⇒ 400.
4. **I titoli delle righe dichiarate sono esclusivi in senso stretto**: si tolgono dalle righe
   automatiche (prima loro, nell'ordine dato), e un'automatica a cui restano meno di `L_OTT_MIN`
   (8) titoli si scarta. Il cancello a soglie fra righe automatiche resta quello di sempre
   (`cancello_finale_righe`), non è stato toccato. I titoli tolti non si rimpiazzano.
5. **La riga dichiarata non passa da nomina, guardia sulla testa, cancello dei nomi né dalla
   finestra 12**: il nome l'ha dato il chiamante, la riga nasce dichiarata. I titoli escono
   nell'ordine della camminata con i cap anti-saga/anti-regista di `_diversifica_titoli` (niente
   riordino per tema: il tema qui non c'è).
6. **Semi di un gruppo fuori canone**: non producono titoli, il gruppo si omette e la chiave si
   **nomina** in `diagnostica.semi_fuori_canone` (non si ingoia uno scarto). Se anche `semi` è
   vuota ma `gruppi` nomina una chiave inesistente, la risposta è 400, non un 200 vuoto.
7. **Grana del 400**: `nome` vuoto o oltre `NAMING_MAX_CHARS` (32), `riga` vuota, chiave di gruppo
   non riconosciuta, `semi` di un gruppo vuota o non lista, chiave senza `:`.

### Cosa è rimasto

- Le righe automatiche allungate dalla sottrazione non vengono riempite (né si pescano righe
  oltre il budget per compensare): il contratto dice «fino a `n` righe automatiche», non «sempre
  `n`». Se il banco misurerà un buco, si deciderà lì.
- `board_giorno` (rotazione) vede le righe dichiarate come righe del pool: la compilazione della
  cura chiama `/scaffali` **senza** `board_giorno` (ticket 16), quindi oggi non si incrociano.
- Il client non è stato toccato: `src/catalog/registry.js` accetta già `confidenza: null`
  (ticket 10) e `catalogDefinitionsFromShelves` non fa assunzioni su `nome_fonte`.
- `semi_coperti` conta anche i semi dichiarati (sono coperti dalla loro riga).
