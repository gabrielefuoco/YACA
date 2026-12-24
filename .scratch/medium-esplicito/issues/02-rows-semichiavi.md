Status: open
Type: task
Blocked by: —

# 02 — `/rows` con `semiChiavi`

## Perché

Le chiavi canoniche dei semi di una riga esistono già nell'istantanea (`semiChiavi`) ma
`rigaPubblica` le nasconde: un cliente non può chiedere una modifica di una riga mista film+serie
senza perdere il medium. Specifica in [`handoff-medium.md`](../handoff-medium.md) §3.

## Cosa deve uscire

- `rigaPubblica` (`src/cura/istantanea.js`) pubblica `semiChiavi: string[]`, **sempre presente**,
  stessa lunghezza e ordine di `semi`: `tmdbIdDaChiave(semiChiavi[i]) === semi[i]`.
- Compare così anche nelle risposte di `POST /compile` e `POST /istantanee/:id/attiva` (stessa
  funzione).
- Ripiego dichiarato per istantanee vecchie senza `semiChiavi`: `chiaveDaMedium(riga.medium, id)`
  per ciascun `semi` (stessa regola di `mappaSemiDaRighe`).
- `titoli[].key` resta tipizzata come oggi.
- Test: vedi handoff §6.2 punto 2.

## Cosa NON deve uscire

- Nessun `docs/` (ticket 08). `GET /istantanee` resta solo conteggi.

## Come si verifica

Test: `semiChiavi.length === semi.length` e allineamento per ogni indice; riga con seme film e seme
serie (`["movie:603","tv:1420"]`); istantanea vecchia senza `semiChiavi` ⇒ ripiego.
