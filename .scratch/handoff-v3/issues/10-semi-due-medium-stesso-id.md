Status: resolved
Type: task
Blocked by: —

# 10 — `movie:1420` e `tv:1420` nello stesso profilo: i semi non si schiacciano più in uno

## Perché

Il ticket 06 ha reso l'indice di `WatchHistory` per `(owner, context, tmdbId, type)`: due
documenti per lo stesso `tmdbId` ora **convivono** (verificato: `tv:1420` e `movie:1420` scritti,
due documenti). Ma `/seeds` ne mostra **uno solo**: `raccoltaSemi` (`src/cura/semi.js`) fonde
ancora per `String(tmdbId)` — la coda del handoff v2 §2.3 che la v3 §6 doveva chiudere.

Verifica viva del 24/12: segnali `tv:1420` (loved) + `movie:1420` (watched) + `movie:603` →
`GET /api/agent/v1/seeds` restituisce 2 voci (`tv:1420`, `movie:603`): **`movie:1420` sparisce**.
E il motore riceve un seme solo dei due.

## Cosa deve uscire

- **Chiave di `raccoltaSemi` = chiave canonica** (`movie:<id>` / `tv:<id>`), non `String(tmdbId)`:
  `movie:1420` e `tv:1420` sono **due semi distinti** in tutto il percorso (`/seeds`,
  `conteggiSemi`, `semiPerMotore`, `risolviRiferimentiSemi` / `chiaviProfilo`, `mappaSemiDaRighe`).
  I campi della voce restano `{ tmdbId, medium, chiave, peso, tipo, sorgente, at, plays }`.
- `GET /state` → `semi.totale` e i conteggi per tipo contano **entrambi** (una voce per seme
  canonico).
- Il payload verso il motore (`semi` di `POST /scaffali`, e i `gruppi`) porta **entrambe** le
  chiavi; `risolviRiferimentiSemi` su un numero nudo `1420` con **entrambi** in profilo resta
  `400` «Seme ambiguo» (regola del ticket 03 handoff medium — non si rompe).
- Test: due segnali `movie:1420` + `tv:1420` nello stesso profilo → `/seeds` ha 2 voci con i
  rispettivi `medium`/`chiave`; `/state` li conta; una compilazione manda al motore entrambe le
  chiavi; il seme numerico `1420` resta ambiguo (400).

## Cosa NON deve uscire

- Niente `docs/` (già aggiornato nel 09: se qualcosa cambia nei conteggi, nota per il report).
- Non toccare l'indice (`WatchHistory`) né `signals`.

## Come si verifica

`npx jest` verde (3 rossi preesistenti a parte) + i test nuovi; prova viva: `/seeds` con
`movie:1420` e `tv:1420` entrambi presenti.

## Esito (24/12/2026)

- **`src/cura/semi.js`**: `raccoltaSemi` ora indicizza la mappa unita per chiave canonica
  (`movie:<id>` / `tv:<id>`) invece che per `String(tmdbId)`. Per la lettura dalle mappe
  restituite da `library.semiDi` si continua a usare `chiaveNumerica = String(tmdbId)`, mentre
  in `uniti` `movie:1420` e `tv:1420` restano due voci distinte con i propri `tmdbId`, `medium`,
  `chiave`, `peso`, `tipo`, `sorgente`, `at`, `plays`. Il ramo `else` resta valido se la stessa
  chiave canonica compare più volte nello stesso medium.
- **`conteggiSemi`, `semiPerMotore`, `mappaSemiDaRighe`, `/seeds`, `/state`, `compila`,
  `risolviRiferimentiSemi`**: già basati su `mappaSemi.values()` e chiavi canoniche; il seme
  numerico nudo `1420` con entrambi i medium nel profilo continua a restituire `400` «Seme ambiguo».
- **`tests/semiMedium.test.js`**: aggiornati e ampliati i test per verificare la convivenza di
  `movie:1420` e `tv:1420` in `raccoltaSemi`, `conteggiSemi`, `semiPerMotore`, `mappaSemiDaRighe`,
  `leggiSemi` (`/seeds`), `leggiStato` (`/state`), `compila` (payload `semi` e `gruppi`) e
  l'errore `400` «Seme ambiguo» sul numerico nudo `1420`.
- **Verifica**: `npx jest` → 244/247 suite verdi (2421 test passati, 6 skipped, 1 suite skipped);
  i soli 3 file rossi sono i preesistenti `tests/compilatore.test.js`, `tests/risolutori.test.js`,
  `tests/heroMovieDateRegression.test.js`.
- **Nota docs**: `docs/` non è stato toccato; se la documentazione cita conteggi/comportamento di
  `raccoltaSemi` con lo stesso `tmdbId` su due medium, va allineata in un passaggio dedicato.
