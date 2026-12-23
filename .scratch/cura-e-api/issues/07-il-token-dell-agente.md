Status: resolved
Type: task
Blocked by: —

# 07 — Il token dell'agente: `/auth` una volta, poi solo il token

## Perché

L'app esterna deve poter chiamare YACA senza la sessione a cookie del frontend. La chiave di
Stremio (`account.apiKeys.stremio`) **non** può essere la credenziale: è il passe-partout
dell'account Stremio, la usa YACA per scrivere (sync, libreria, addon collection) e non si
revoca per app. La password di Stremio non deve mai entrare in YACA. Quindi: l'app fa il login
Stremio per conto suo e manda la chiave **una volta sola**; YACA la verifica e conia un **token
suo**.

## Cosa deve uscire

- Collezione `agenttokens`: `sha256(token)`, `{ userId, label, createdAt, lastUsedAt, revokedAt }`,
  indice sull'hash.
- `POST /api/agent/v1/auth` — body `{ stremioAuthKey, label? }`:
  - **verifica la chiave contro Stremio** (non si fida della stringa);
  - trova l'account (`trovaAccountPerEmailOAuthKey` o equivalente);
  - **non crea account** su una chiave inventata;
  - restituisce `{ token, userId, profiles, activeProfileId }` (il token in chiaro è solo qui).
- `POST /api/agent/v1/auth/revoke` — revoca il token corrente.
- `lastUsedAt` aggiornato a bassa frequenza (60 s).
- Rate limit sulle rotte di auth (`express-rate-limit` c'è già).
- Errori nel formato del repo: `{ error: { code, message } }`.
- Flag `AGENT_API=on`: spento ⇒ 404, come oggi.

## Cosa NON deve uscire

- Nessuna rotta che accetta `userId`/`userHandle` come identità.
- Nessuna password di Stremio in un body.
- Nessun token in chiaro salvato a db.

## Come si verifica

Test: chiave valida ⇒ token; chiave inventata ⇒ rifiuto e nessun account creato; token revocato
⇒ 401; token di A non apre i dati di B.

## Esito

Fatto. Collezione `agenttokens` (`src/models/AgentToken.js`): `tokenHash` = sha256 esadecimale del
Bearer (indice unico), `userId`, `label`, `createdAt`, `lastUsedAt`, `revokedAt`; il token in chiaro
non tocca il db.

Rotte in `src/api/agent/index.js`, montate in `index.js` sotto `/api/agent/v1` solo con
`AGENT_API=on` (spento ⇒ router non montato e 404; il router ha anche una guardia che risponde 404
`non_trovato` se montato con flag spento).

- `POST /api/agent/v1/auth`: body `{ stremioAuthKey, label? }`. Verifica la chiave contro Stremio
  con `POST /api/getUser` (`GetUser`), cerca l'account con `trovaAccountPerEmailOAuthKey`
  (email/chiave restituite da Stremio) e **non crea account** né token se la chiave è rifiutata o
  non esiste un account YACA. Restituisce `{ token, userId, profiles, activeProfileId }`; token =
  `crypto.randomBytes(32).toString('base64url')`.
- `POST /api/agent/v1/auth/revoke`: richiede il Bearer corrente, revoca solo quel token
  (`revokedAt = now`); con un cookie di sessione risponde 401 `non_autenticato` perché non c'è un
  token agente da revocare.
- `lastUsedAt` aggiornato a bassa frequenza (60 s) dal middleware del Bearer (ticket 08).
- Rate limit dedicato (20 tentativi / 15 min) su entrambe le rotte di auth, formato errore
  `{ error: { code, message } }`.
- Decisioni semplici non fissate dal ticket: `label` massima 80 caratteri (400
  `richiesta_non_valida`), `stremioAuthKey` massima 1024; Stremio irraggiungibile ⇒ 503
  `motore_giu`; chiave/account non validi ⇒ 401 `non_autenticato`; flag spento ⇒ 404 `non_trovato`.
- Test: `tests/agentAuthTicket07.test.js` (chiave valida, inventata, senza account, rete giù,
  flag spento, revoca e token revocato).
