Status: resolved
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

## Esito

Fatto. `/seeds` dichiara per ogni seme la sua **sorgente** (`agent` | `stremio` | `manuale`),
presa dal segnale più forte — lo stesso che dà tipo e peso. `/state` resta com'è (forma chiusa
del ticket 09). La scala di precedenza è definita **una volta sola** in `src/library/signals.js`
e `ProfileBuilder` la importa.

- **La catena**: `semiDi` (`src/library/seeds.js`) calcola una mappa `sorgenti` allineata a
  `tipi` (per ogni bucket, la sorgente del segnale che ha vinto l'istante; il seme prende quella
  del tipo vincente, cioè del segnale più forte); `etichettaSorgente` (`src/library/signals.js`,
  esportata da `src/library`) traduce il `source` nel vocabolario pubblico; `raccoltaSemi`
  (`src/cura/semi.js`) porta `sorgente` nella voce e, quando lo stesso id esiste nei due medium,
  la fa viaggiare col tipo vincente; `leggiSemi` (`src/cura/letture.js`) la espone.
- **Decisioni prese (dove il ticket taceva)**:
  - le etichette sono un vocabolario chiuso di tre: `source: 'agent'` ⇒ `agent`, `'stremio'` (o
    `stremio…`) ⇒ `stremio`; **tutto il resto** (`'manual'`, `'trakt'` dei documenti vecchi,
    `source` assente) ⇒ `manuale`. Meglio un'etichetta di ripiego vera che attribuire a Stremio un
    fatto che non è suo;
  - i semi letti dalla **libreria dell'account** (`UserLibraryItem`, visioni e watchlist) sono
    `stremio`: è Stremio a dichiararli;
  - a parità di istante dentro un bucket resta la sorgente già registrata (stesso criterio di
    `keepMostRecentSeed`);
  - `manuale` è anche il ripiego di `raccoltaSemi` per un chiamante che non dichiara `sorgenti`.
- **Una scala sola**: `PRECEDENZA_SEGNALE` è definita solo in `src/library/signals.js:37-43` ed
  esportata da `src/library`; `ProfileBuilder` la importa (`src/profile/ProfileBuilder.js:1-6`) e
  `STREMIO_SIGNAL_PRECEDENCE` non esiste più. Anche le due copie `FORZA_TIPO` (`src/cura/semi.js`,
  `src/library/seeds.js`) leggono la stessa scala: stesso ordine relativo, comportamento identico.
- **Test**: `tests/agentSegnaliTicket18.test.js`, describe «Ticket 22» — etichetta `agent` per un
  seme scritto dall'agente, `stremio` per uno di Stremio; la sorgente segue il segnale più forte
  (`liked` agente vs `watched` Stremio ⇒ `agent`; `watched` agente vs `loved` Stremio ⇒
  `stremio`); `manual`/sconosciuta ⇒ `manuale`; la scala è definita in un file solo
  (`src/library/signals.js`) e `STREMIO_SIGNAL_PRECEDENCE` non compare in `src/`. Aggiornato
  `tests/curaModulo.test.js` (`/seeds` con `sorgente`, mock con `sorgenti`).
- **Verifica**: `grep -rn "STREMIO_SIGNAL_PRECEDENCE" src` vuoto; `grep -rn "^const
  PRECEDENZA_SEGNALE" src` una riga sola; `npx jest` verde a meno delle 6 suite rosse d'ambiente.
