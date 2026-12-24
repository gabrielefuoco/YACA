Status: open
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
