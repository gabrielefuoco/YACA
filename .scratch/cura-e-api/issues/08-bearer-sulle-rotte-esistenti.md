Status: open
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
