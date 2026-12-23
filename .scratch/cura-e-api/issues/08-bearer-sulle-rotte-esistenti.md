Status: resolved
Type: task
Blocked by: 07

# 08 — Il Bearer entra da `richiedeSessione`: tutto YACA con un token

## Perché

Decisione del grilling: **tutto YACA** all'app esterna, con **una sola implementazione per
comportamento**. Le rotte esistenti (`/api/profilo`, `/api/configurazione`, `/api/ricerca`)
funzionano già: si aggiunge una porta, non si riscrive la logica.

`richiedeSessione` (`src/api/middleware/sessione.js`) prende l'utente dal cookie `yaca_session` e
mette `req.utenteId`. Il Bearer deve passare **dallo stesso posto**.

## Cosa deve uscire

- `richiedeSessione` (o un gemello che lo sostituisce) accetta `Authorization: Bearer <token>`
  oltre al cookie: `sha256` → lookup in `agenttokens` → `req.utenteId`; token assente, revocato,
  scaduto ⇒ 401 `non_autenticato`.
- L'elenco delle rotte che oggi usano `richiedeSessione` (verificato sul sorgente, non a memoria):
  tutte devono rispondere al Bearer come al cookie.
- `req.utenteId` resta **l'unica** sorgente d'identità: nessun `userId` dal client.
- Test: A/B isolation; token revocato ⇒ 401; `userHandle` da solo ⇒ 401; `/api/profilo` risponde
  uguale con cookie e con Bearer.

## Cosa NON deve uscire

- Un secondo middleware parallelo che duplica la logica della sessione.
- Un allentamento del rate limit (`domainLimiter`) per le chiamate con Bearer.

## Come si verifica

Test di dominio su `/api/profilo` con Bearer; `grep -rn "Authorization" src/api` mostra un solo
punto di verifica.

## Esito

Fatto in `src/api/middleware/sessione.js`: `richiedeSessione` accetta cookie `yaca_session` oppure
`Authorization: Bearer <token>`; il Bearer viene hashato (sha256), cercato in `agenttokens` con
`revokedAt: null` e produce lo stesso `req.utenteId` (più `req.agentTokenHash` per la revoca).
Token assente, malformato, sconosciuto o revocato ⇒ 401 `{ error: { code: 'non_autenticato',
message } }`. `lastUsedAt` si aggiorna al massimo ogni 60 s. Nessun secondo middleware, nessun
`userId`/`userHandle` dal client: l'unico punto che legge l'header bearer è `sessione.js`.

Rotte che oggi usano `richiedeSessione` (verificate sul sorgente):

- `/api/profilo` (tutte le rotte del router: `/`, `/modi`, `/modi/attiva`, `/cataloghi`,
  `/cataloghi/attiva`, `/cataloghi/ordine`, `/libreria`, `/libreria/:itemId`,
  `/libreria/ordine`, `/libreria/visti`, `/sincronizzazione`, `/aggiorna`);
- `/api/configurazione` (tutte: `/`, `/anteprima`, `/verifica`, `/preset`, `/nome`);
- `/api/ricerca` (`GET /`);
- `DELETE /api/auth/trakt`, `GET /api/auth/trakt`, `POST /api/auth/trakt/code`,
  `POST /api/auth/trakt/token`.

Tutte passano dallo stesso middleware e quindi accettano il Bearer come il cookie. Il rate limit
`domainLimiter` resta invariato (nessun allentamento per il Bearer).

Test: `tests/bearerTicket08.test.js` (`/api/profilo` uguale con cookie e Bearer, isolamento A/B,
revocato ⇒ 401, `userHandle`/`userId` da soli ⇒ 401, Bearer su `/api/configurazione` e
`/api/ricerca`, frequenza di `lastUsedAt`). `grep -rn "Authorization" src/api` mostra una sola
riga: `req.get('Authorization')` in `sessione.js`; la lettura dell'header è solo lì.
