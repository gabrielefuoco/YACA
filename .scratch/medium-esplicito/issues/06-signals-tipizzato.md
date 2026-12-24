Status: resolved
Type: task
Blocked by: —

# 06 — `/signals` con seme tipizzato

## Perché

`POST /api/agent/v1/signals` risolve il medium dall'indice (prima `movie`, poi `tv`): un segnale su
una serie con `tmdbId` condiviso (`1420`) finisce sul documento del film. Stessa radice del caso
`1420`. Specifica in [`handoff-medium.md`](../handoff-medium.md) §5.4.

## Cosa deve uscire

- `POST /api/agent/v1/signals` accetta anche la forma tipizzata: `tmdbId: "tv:1420"` oppure un
  campo `medium: 'movie' | 'series'` esplicito — con la stessa regola di §4.3 del ticket 03:
  tipizzato **autoritativo** (verifica solo quel medium sull'indice), altrimenti indice `movie`→`tv`
  come oggi.
- Il documento scritto in `WatchHistory` porta il `type` giusto (`tv` per una serie) anche se
  nell'indice esiste un film con lo stesso id (entrambi i medium esistono).
- `DELETE /signals` coerente (stessa risoluzione per il medium, se serve).
- Test: un segnale `tv:1420` crea/aggiorna il documento con `type: 'tv'` anche con un film `1420`
  nell'indice.

## Cosa NON deve uscire

- La **convivenza reale** di due documenti per lo stesso `tmdbId` (indice unico senza `type`):
  resta un ticket a parte, dichiarato nella mappa.
- Nessun `docs/` (ticket 08).

## Come si verifica

`npx jest` verde + il test nuovo.

## Esito

- `src/library/signals.js`: introdotti `validaMediumEsplicito` e `parseSemeSegnale` per accettare sia chiavi tipizzate (`movie:<id>` / `tv:<id>`, minuscolo) sia `medium` esplicito (`movie` | `series` | `tv`); conflitto tra chiave e `medium` o formato errato ⇒ `400 richiesta_non_valida`.
- `mediumDaIndice(tmdbId, typeEsplicito)`: con medium esplicito la verifica sull'indice è autoritativa per quel solo medium (se assente ⇒ `400 richiesta_non_valida` che nomina chiave e medium, senza ripiego sull'altro); senza medium esplicito resta la ricerca `movie` → `tv` come prima.
- `scriviSegnaleAgente`: imposta `set.type = tipoRisolto` anche in aggiornamento se il chiamante ha dichiarato un medium esplicito e il documento esistente aveva un `type` diverso.
- `rimuoviSegnaleAgente`: accetta chiave tipizzata / `medium` esplicito e non cancella un documento di un medium diverso da quello dichiarato.
- `src/api/agent/index.js`: `segnaliPostHandler` e `segnaliDeleteHandler` inoltrano `medium`.
- `WatchHistory.js` non modificato (indice unico `{owner, context, tmdbId}` fuori perimetro).
- Test aggiunti in `tests/agentSegnaliTicket18.test.js` (`1420` presente sia come film sia come serie nell'indice): `tv:1420`, `medium: 'series'` su documento `movie` esistente, chiave inesistente in quel medium (`400`), conflitto / formato errato (`400`), `DELETE` coerente col medium.
- Nessun file in `docs/` toccato (rimandato al ticket 08).
