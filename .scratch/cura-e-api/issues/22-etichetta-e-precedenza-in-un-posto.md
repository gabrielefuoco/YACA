Status: open
Type: task
Blocked by: 18, 21

# 22 — L'etichetta «scritto dall'agente» nelle letture, e una sola scala di precedenza

## Perché

Il ticket 18 è risolto ma lascia due cose vere, annotate nel suo report:

1. `/seeds` e `/state` non dicono **da dove viene** un seme: l'etichetta «scritto dall'agente»
   esiste in `cronologiaDi` (`signals[].source === 'agent'`) ma non nelle letture dell'agente —
   quindi l'agente non può vedere cosa ha scritto lui. La decisione del grilling è che ogni
   scrittura dell'agente **si veda** come tale.
2. `PRECEDENZA_SEGNALE` in `src/library/signals.js` rispecchia `STREMIO_SIGNAL_PRECEDENCE` in
   `src/profile/ProfileBuilder.js` (che non la esporta): due copie della stessa scala.

## Cosa deve uscire

- `GET /api/agent/v1/seeds`: ogni seme porta la sua **sorgente** (`agent` | `stremio` | `manuale`),
  presa dal segnale più forte (lo stesso che dà il tipo e il peso). `/state` può restare com'è,
  oppure aggiungere il conteggio per sorgente accanto a quello per segnale — decide chi
  implementa, purché la forma di `/state` del ticket 09 non si rompa.
- **Una scala sola**: la precedenza dei segnali si definisce in un posto (la esporta `src/library`,
  che è la proprietaria dei fatti; `ProfileBuilder` la importa) — `grep` che ne trovi una.
- Test: un seme scritto dall'agente si legge con la sua etichetta; un seme di Stremio con la
  sua; la scala è definita una volta sola.

## Cosa NON deve uscire

- Una seconda forma di `/state` o un campo doppio (italiano + inglese).
- Nessun cambio alla regola del più forte: si unifica la **definizione**, non il comportamento.

## Come si verifica

`npx jest` verde (le suite rosse d'ambiente a parte); test nuovi su etichetta e unicità della
scala.
