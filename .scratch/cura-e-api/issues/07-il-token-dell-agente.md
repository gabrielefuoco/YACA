Status: open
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
