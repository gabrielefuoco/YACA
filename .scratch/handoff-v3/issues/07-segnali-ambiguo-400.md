Status: open
Type: task
Blocked by: —

# 07 — Segnali: `tmdbId` numerico ambiguo → 400 dichiarato

## Perché

`POST /api/agent/v1/signals` con `tmdbId: 1420` numerico sceglie `movie` e scrive il «piaciuto»
su *Breakfast on Pluto* invece che su *New Girl*. Dopo il fix del client il rischio è residuo ma
la regola va resa esplicita. Specifica: [`../handoff-v3.md`](../handoff-v3.md) §7.

## Cosa deve uscire

- Se `tmdbId` è un numero nudo (o stringa di cifre) **e** l'id esiste **sia** come film sia come
  serie nell'indice → `400 richiesta_non_valida` con messaggio
  「id ambiguo: usa `tv:<id>` o `movie:<id>` (o il campo `medium`)」; un id **non ambiguo**
  continua a funzionare come oggi (indice movie→tv).
- Stessa regola per `DELETE /api/agent/v1/signals`.
- La forma tipizzata (`"tv:1420"`) o `medium` esplicito restano autoritativi (come da ticket 06
  dell'handoff medium).
- Test: `1420` numerico con entrambi in indice → 400; `1420` con solo film in indice → ok;
  `"tv:1420"` → ok; `DELETE` coerente.

## Cosa NON deve uscire

- Nessun `docs/` (ticket 09). `WatchHistory`/indice è del ticket 06 (qui solo la regola del
  segnale: se lavori in parallelo al 06 non toccare l'indice).

## Come si verifica

`npx jest` verde + test nuovi.
