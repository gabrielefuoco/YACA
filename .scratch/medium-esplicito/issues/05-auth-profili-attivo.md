Status: open
Type: task
Blocked by: —

# 05 — `/auth`: `profiles[].attivo` e `tipo` normalizzato

## Perché

`POST /api/agent/v1/auth` restituisce i `profiles` grezzi (senza `attivo` né `tipo` normalizzato),
mentre `GET /api/profilo/profili` sì. Specifica in
[`handoff-medium.md`](../handoff-medium.md) §5.3.

## Cosa deve uscire

- In `authHandler` (`src/api/agent/index.js`): i profili della risposta passano da `vistaProfilo`
  (tipo normalizzato) + `attivo: String(p.id) === String(activeProfileId)` — riusando la logica di
  `elencaProfili` senza rileggere Mongo (l'`addonConfig` è già lì).
- `attivo === true` esattamente per il profilo con `id === activeProfileId`.
- Test in `tests/agentAuthTicket07.test.js` (o nuovo): due profili, attivo il secondo.

## Cosa NON deve uscire

- Nessun `docs/` (l'esempio di §4.1 si aggiorna nel ticket 08).

## Come si verifica

Test: `profiles[].attivo` booleano, `profiles[].tipo` fra `generale|anime|bambini`, uno solo `true`.
