# Protocollo di misura doppio — giro 7 (ticket 30, punto 4)

**Perché esiste.** Il giro 6 ha giudicato in cieco l'**intero pool** (11-31 righe per profilo,
mediana 19) invece delle **6+6** righe che l'utente vede davvero in Home. I due valutatori rimasti
critici hanno citato proprio il volume e le ripetizioni dentro schermate da 20-30 righe. Il pool è
il metro di confronto con i giri 1-6; la board 6+6 è il numero di prodotto. Da qui in poi si
misurano **entrambi**, nello stesso passaggio.

## Cosa si sottopone ai valutatori (5 valutatori × 8 profili, 40 profili: 10 congrui, 10 misti, 20 random)

Per ogni profilo, **nello stesso passaggio e nello stesso ordine**:

1. **prima le ≤ 12 righe servite** — la **board 6+6 del giorno fissato** (es. `board_giorno =
   2026-12-15`, 6 film + 6 serie): è il numero di **prodotto**;
2. **poi le rimanenti righe del pool** (~7-19 righe per profilo) — la coda del pool verificato.

Il valutatore giudica ogni riga BUONA / VAGA / SBAGLIATA con la stessa scheda; il ordine (board
prima, coda poi) è dichiarato nella scheda.

## I due numeri

| numero | cos'è | gate |
|---|---|---|
| **pool** | tutte le righe giudicate (board + coda) | **KPI del giro**, comparabile con g1-g6: **BUONE ≥ 70%**, **SBAGLIATE ≤ 6%** |
| **board 6+6** | solo le prime ≤ 12 righe servite del giorno | numero di **prodotto**, riportato accanto (atteso ≈ pool + 4/6 punti: la board è scelta per qualità del nome e purezza) |

## Metriche automatiche che accompagnano il cieco (costo 0)

- **`Purity@12`** — quota di titoli TRUE sui primi 12 serviti (`conferme_del_nome` per titolo, la
  stessa funzione della produzione e dell'audit): media e minimo, e `tail_leak` = righe con almeno
  un FALSE esplicito nei primi 12. Bersaglio: media ≥ 92%, min ≥ 75%, `tail_leak` 0.
  Comando: `py -3 .scratch/tema-prima/audit.py --dump <dump>.json` (sezione «giro 7»).
- **`overlap@12`** — titoli condivisi nei primi 12 fra due righe del pool (0 coppie con overlap > 2)
  e fra due righe della stessa board (0 condivisi nei primi 5, ≤ 1 nei primi 12).
  Comando: `py -3 .scratch/tema-prima/cruscotto.py --dump <dump>.json --json <out>.json`.
- **`P_eff` per medium** — `Σ 1/(1 + Σ RBO@20)`: dimensione effettiva del pool, anti-cloni.
  Stesso comando del cruscotto (blocchi `p_eff_per_medium` e `p_eff_per_profilo`).
- **errori di decennio** — 0 titoli fuori dall'intervallo dichiarato dal qualificatore, sui primi 12
  di ogni riga qualificata (audit, sezione «giro 7»).
- **freschezza 7 giorni** — righe nuove al giorno e collisioni (cruscotto, `simulazione_7_giorni`).

## Ordine di lettura (per non confondere i due piani)

1. gate automatici (Purity@12, overlap, decennio, latenza, pool, `P_eff`) — se uno non passa, si
   scrive il numero e **non si lancia il cieco**;
2. cieco: si riportano **pool** (KPI di confronto) e **board 6+6** (numero di prodotto).

Le viste dichiarate (*Perle nascoste per te*, *Uscite recenti per te*, *I classici del tuo gusto*)
**non esistono**: se il pool è corto, la board è corta. Decisione del proprietario, già presa.
