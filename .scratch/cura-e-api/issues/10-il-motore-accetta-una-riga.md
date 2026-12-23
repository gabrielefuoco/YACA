Status: resolved
Type: grilling
Blocked by: —

# 10 — Il motore accetta «questi semi sono una riga»: che forma ha l'ingresso?

## Question

Decisione del grilling: **l'agente dà i semi, il motore i titoli**. Oggi `/scaffali` prende un
elenco di semi e fa tutto da solo (correlazione, nomi, verifica, assegnazione esclusiva,
rotazione): non sa ricevere «questi cinque semi sono una riga, si chiama così». Serve la **forma**
di quell'ingresso.

Da chiudere:

1. **Dove** — parametro nuovo di `POST /scaffali` (es. `gruppi: [{ nome, semi: [...] }]`) oppure
   rotta nuova (`POST /righe`)? Un solo giro per tutto il pool o una chiamata per riga?
2. **Come si identifica un seme** in un gruppo — `tmdbId` da solo, o la chiave `movie:603` /
   `tv:1399` come nel resto del servizio (`_chiave_seme`)? Il medium?
3. **I semi di un gruppo escono dal clustering automatico**? La riga dichiarata è l'unico posto
   dove vanno, o possono seminare anche altrove?
4. **Il nome** — lo dà il chiamante (32 caratteri, come i nomi del motore) o il motore? Che
   succede a `nome_fonte` e `confidenza`, che il contratto di `/scaffali` si aspetta?
5. **I casi limite** — un seme in due gruppi (chi vince?), un gruppo con un seme solo (esiste?),
   un gruppo che non produce titoli (si omette, come fa oggi il pool?).
6. **L'assegnazione esclusiva** — i titoli delle righe dichiarate partecipano alla stessa
   assegnazione disgiunta del pool (un titolo in una riga sola)? Con che priorità rispetto alle
   righe automatiche?
7. **Il budget `n`** (le 8 righe di oggi) — come convive con le righe dichiarate? Le dichiarate
   stanno sopra, sotto, o dentro il budget?
8. **La parità** — a parità di ingressi di oggi (senza gruppi), `/scaffali` identico **bit-per-bit**.

La risoluzione va scritta qui con il contratto dell'ingresso e un esempio di richiesta/risposta.

## Vincoli già decisi

- Il motore **non conosce** cura, istantanea, agente: riceve semi e gruppi, restituisce righe.
- Nessuna duplicazione della logica di clustering: una funzione pura riusata da `/scaffali` e dal
  nuovo ingresso (ticket 11).
- Test in `services/graph/tests/`.

## Risoluzione

### L'ingresso: un campo `gruppi` su `POST /scaffali`

```json
POST /scaffali
{
  "semi": [
    { "key": "movie:603", "plays": 1 },
    { "key": "movie:9297", "plays": 1 },
    { "key": "movie:1891", "plays": 1 }
  ],
  "medium": "movie",
  "n": 8,
  "gruppi": [
    { "riga": "r_7", "nome": "Serate con amici",
      "semi": ["movie:603", "movie:9297"] }
  ]
}
```

- **Un solo giro**: un pool, una assegnazione esclusiva dei titoli, la parità misurata sulla
  stessa rotta. Senza `gruppi` la richiesta è quella di oggi.
- `riga` è un **id opaco** per il motore (lo produce la cura, ticket 12): serve solo a comporre il
  `catalog_id`.
- `semi` del gruppo sono **chiavi** (`movie:603`, `tv:1399`) che devono esistere in `semi`:
  chiave sconosciuta ⇒ 400. Una lista di semi sola, una sola fonte di pesi.
- I semi di un gruppo **escono dal clustering automatico**: la riga dichiarata è l'unico posto
  dove vanno (niente riga automatica con lo stesso tema).
- **`catalog_id` = `yaca_<riga>_<medium>`**: stabile finché la riga esiste, anche se l'agente
  cambia i semi. Il motore non sa cosa sia `r_7`.
- `nome` lo dà il chiamante (≤ 32 caratteri, come i nomi del motore); `nome_fonte: "cura"`;
  `confidenza: null` (il client la accetta già: `src/catalog/registry.js:323`).
- `semi_membri` / `semi_rappresentativi` della riga dichiarata sono i suoi semi, come per le
  altre.
- **Budget**: le righe dichiarate vengono **prima**, nell'ordine dato, e **non consumano `n`**;
  il motore aggiunge fino a `n` righe automatiche come oggi. Il tetto delle 24 righe lo fa
  rispettare la cura (ticket 15).
- **Slot**: le dichiarate prendono gli slot 1..k, le automatiche seguono.
- **Casi limite**: un seme in due gruppi ⇒ 400; un gruppo con un seme solo ⇒ ammesso; un gruppo
  che non produce titoli ⇒ omesso (come oggi: uno scaffale senza titoli non si dichiara); due
  gruppi con lo stesso nome ⇒ ammessi (gli id sono diversi).
- **Rotazione**: la compilazione chiama `/scaffali` **senza** `board_giorno`; le righe tornate
  sono tutte quelle dell'istantanea (ticket 16).
- **Parità**: senza `gruppi`, `/scaffali` identico bit-per-bit (ticket 11).
