Status: resolved
Type: task
Blocked by: —

# 01 — Il cluster motore rigenerato eredita l'intento (stato, nome, posizione)

## Perché

L'id di una riga del motore è l'hash del **set di semi** del cluster: quando la compilazione lo
rigenera con id nuovo, `riconciliaRighe` (Jaccard ≥ 0.5) non lo collega al vecchio e le
`riga.stato { acceso:false }` restano orfane **senza dirlo**. Fatto verificato: 5 righe spente
(v11) sono tornate accese con altri id alla compilazione dopo. Specifica:
[`../handoff-v4.md`](../handoff-v4.md) §1 e §7 (primo, terzo e quarto punto).

## Cosa deve uscire

1. **Persistenza dell'intento sul cluster motore**: quando un cluster rigenera con id nuovo,
   eredita `stato` / `nome` / `posizione` dalla riga precedente anche sotto la soglia 0.5 —
   matching per nome invariato, seme in comune, stesso medium, o lineage (es. il set vecchio è
   contenuto nel nuovo o viceversa). **Una riga spenta non torna accesa da sola.**
2. **`POST /compile`**: se un'op della cura cita un id motore che sparisce alla compilazione senza
   essere riconciliato, non ignorarla in silenzio: campo esplicito
   `righeMotoreNonRispettate: [{ rowId, nome, statoRichiesto, esito }]`.
3. **`POST /compile`**: il diff delle righe motore: `righeMotore: { aggiunte: [...], rimosse:
   [...], riattivate: [...], spente: [...] }` con `{ rowId, nome, motivo? }`; e in `righeCambiate`
   `azione: "rigenerata"` quando l'id cambia per lo stesso cluster.
4. **`riga.togli` su riga motore** (= spegne): idempotente, e non deve rientrare nei punti sopra
   come se fosse un problema.
5. **`GET /istantanee`**: includere `migrazioniRighe` se la compilazione ha riconciliato id.
6. Test: `riga.stato acceso:false` su riga motore → compilazione con segnali che cambiano il
   cluster → la riga resta spenta o viene dichiarata non rispettata; nessun ritorno silenzioso;
   due compilazioni con gli stessi semi → stessi id; un voto che cambia il seme forte → id
   invariato (regressione del ticket 01 v3).

## Cosa NON deve uscire

- Nessun `docs/` (ticket 08). Nessuna modifica a `services/graph/` (se non un minimo
  indispensabile al lineage, da dichiarare). Niente frontend.

## Come si verifica

`npx jest` verde (3 rossi preesistenti a parte) + i test nuovi; prova viva su db prova.

## Esito

- **Lineage (`src/cura/istantanea.js`)**: introdotta `riconciliaRigheDettaglio` (wrapper retrocompatibile `riconciliaRighe`) con matching greedy 1-a-1 sullo stesso medium in ordine di priorità: (1) `jaccard >= 0.5`, (2) `lineage` (set vecchio contenuto nel nuovo o viceversa), (3) `nome` normalizzato invariato, (4) `seme` in comune sotto la soglia 0.5.
- **Persistenza intento (`src/cura/compila.js`)**: dopo `migraOperazioni` riallinea subito `stato`, `nome` e `ordine` sulle righe rigenerate in questa stessa compilazione; una riga `spenta` resta `spenta` se nessuna op imposta `acceso: true`.
- **Diagnostica e diff (`src/cura/istantanea.js`, `src/cura/compila.js`)**: `POST /compile` espone `righeMotore: { aggiunte, rimosse, riattivate, spente }`, `righeCambiate` con `azione: "rigenerata"` e `righeMotoreNonRispettate: [{ rowId, nome, statoRichiesto, esito }]` quando un'op cita una riga motore scomparsa senza riconciliazione. `riga.togli` su riga motore resta idempotente e non viene segnalata come errore se la riga sparisce.
- **`GET /istantanee` (`src/cura/models/Istantanea.js`, `src/cura/compila.js`)**: salva e restituisce `migrazioniRighe` solo sulle istantanee che hanno riconciliato id.
- **Test**: aggiornato `tests/rowidStabili.test.js` al nuovo contratto sotto soglia 0.5 e aggiunti test completi in `tests/lineageEAddendumV4.test.js`. 57/57 verdi nelle 4 suite cura.
