Status: resolved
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

## Esito

- Aggiornato `mediumDaIndice` in `src/library/signals.js`: se `tmdbId` è un numero nudo (o stringa di sole cifre) senza `medium` esplicito, controlla sia `movie` sia `tv` nell'indice; se entrambi esistono lancia `ErroreSegnale('richiesta_non_valida', "id ambiguo: <id> esiste sia come film sia come serie; usa `tv:<id>` o `movie:<id>` (o il campo `medium`).")` → `400`.
- Regola applicata sia a `scriviSegnaleAgente` (`POST /api/agent/v1/signals`) sia a `rimuoviSegnaleAgente` (`DELETE /api/agent/v1/signals`) prima di qualsiasi lettura/scrittura su `WatchHistory`.
- Chiavi tipizzate (`tv:<id>`/`movie:<id>`) e campo `medium` esplicito restano autoritativi; gli id non ambigui continuano a funzionare come prima.
- Test aggiunti in `tests/agentSegnaliTicket18.test.js` (numero e stringa ambigui → 400 su POST e DELETE; id non ambiguo → 200; chiave tipizzata → 200; DELETE mirato).
