Status: resolved
Type: task
Blocked by: —

# 01 — `/seeds` con `medium` e `chiave`

## Perché

`GET /api/agent/v1/seeds` perde il medium: un seme serie e un seme film con lo stesso `tmdbId`
(TMDB condivide gli id) sono indistinguibili. Specifica completa in
[`handoff-medium.md`](../handoff-medium.md) §2.

## Cosa deve uscire

- `GET /api/agent/v1/seeds`: **ogni** voce di `semi` porta due campi nuovi, sempre presenti:
  - `medium`: `"movie"` | `"series"`, dal tipo del documento di cronologia che ha prodotto il
    segnale vincente (`WatchHistory.type` via `toSeedMediaType`);
  - `chiave`: `"movie:<id>"` | `"tv:<id>"` coerente con `medium` (`chiaveDaMedium`).
- Nel ramo di fusione di `raccoltaSemi` (`src/cura/semi.js`), il `medium` deve seguire il
  **segnale vincente** (tipo più forte, poi `peso`, poi `at`), mai il primo medium letto.
- Retrocompatibile: nessun campo preesistente cambia nome, tipo o ordinamento. Una sola voce per
  `tmdbId` (com'è oggi); documento senza `type` ⇒ `movie` (ripiego dichiarato).
- Test dedicati (vedi handoff §6.2 punto 1).

## Cosa NON deve uscire

- Nessuna seconda voce per lo stesso `tmdbId` (cambierebbe i conteggi di `/state`).
- Nessun `docs/` (il documento si aggiorna nel ticket 08).

## Come si verifica

`npx jest` verde (le 3 suite rosse preesistenti a parte); test nuovi su `GET /seeds` (medium e
chiave su ogni voce, coerenza chiave↔medium) e sul ramo di fusione (vince il segnale più forte).

## Esito

- `src/cura/semi.js` (`raccoltaSemi`): aggiunta `chiave` (`movie:<id>`/`tv:<id>`) a ogni voce; nel ramo di fusione cross-medium la vittoria confronta in ordine `PRECEDENZA_SEGNALE`, `peso`, `at`, e `medium`/`chiave`/`sorgente` seguono il segnale vincente.
- `src/cura/letture.js` (`leggiSemi`): ogni voce di `semi[]` in `GET /api/agent/v1/seeds` pubblica `medium` e `chiave`, senza modificare i campi esistenti né l'ordinamento.
- Test: `tests/semiMedium.test.js` e `tests/curaModulo.test.js` verificano fusione, tie-break per peso/data, normalizzazione legacy (`toSeedMediaType`), presenza e coerenza di `medium`/`chiave`.
