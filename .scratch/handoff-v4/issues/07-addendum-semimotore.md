Status: open
Type: task
Blocked by: —

# 07 — Addendum `riga.semiMotore` e `righeOrfane`

## Perché

Tre difetti trovati dal collaudo v4 sul campo (profilo temporaneo). Specifica:
[`../handoff-v4.md`](../handoff-v4.md) «Addendum».

## Cosa deve uscire

1. **`riga.semiMotore.togli` di un seme che non risolve nell'indice**: oggi `togli: ["movie:79788"]`
   (Watchmen serie risolto come film) è rifiutato con «Seme sconosciuto: movie:79788 non esiste
   nell'indice come film» → impossibile togliere il seme rotto. Deve **accettare la rimozione di un
   seme presente nella riga** anche se non risolve nell'indice.
2. **`riga.semiMotore` non idempotente + `togli: []`**: dopo `aggiungi`, `GET /cure` restituisce
   `{ op: "riga.semiMotore", aggiungi: [...], togli: [] }`; un `PUT` successivo fallisce per `togli`
   vuoto e, omettendolo, per «Il seme movie:155 è già nella riga "Supereroi"» (validato **prima** di
   `expectedVersion`, quindi 409 invece di niente). Omettere gli array vuoti in `GET /cure` e
   rendere **idempotente** la ri-validazione di `riga.semiMotore` (aggiungere un seme già presente o
   togliere uno assente non è un errore nella ri-validazione di una cura già accettata).
3. **`righeOrfane` include righe agente rimosse**: `r_...` tolto con `riga.togli` compare in
   `righeOrfane` alla compilazione — escludere le righe agente rimosse esplicitamente.
4. Test per tutti e tre.

## Cosa NON deve uscire

- Nessun `docs/` (ticket 08). Niente motore.

## Come si verifica

`npx jest` verde + test nuovi.
