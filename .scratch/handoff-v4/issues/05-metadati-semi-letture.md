Status: resolved
Type: task
Blocked by: —

# 05 — Metadati dei semi nelle letture (`generi`, `anno`, `voto`, `anime`)

## Perché

Per l'audit semantico l'agente ha fatto ~53 chiamate `dettaglio_titolo` (una per seme) perché
`/seeds` e `/rows` non portano generi/anno: il controllo «seme coerente col nome della riga»
(Chernobyl dentro *Fantasy · serie*) resta manuale. Specifica:
[`../handoff-v4.md`](../handoff-v4.md) §5.

## Cosa deve uscire

- `GET /api/agent/v1/seeds` e `GET /api/agent/v1/rows` (per ogni seme di ogni riga) espongono i
  metadati già disponibili dalla meta Tier 1: `generi` (array), `anno`, `voto`, e `anime: boolean`
  se esiste.
- Se pesasse troppo: esporli con `?dettagli=1` / `arricchisci=semi` e/o un endpoint batch
  `POST /api/agent/v1/semi/dettagli { chiavi: [...] }` (max 100) — decidi la forma, dichiarala e
  mettila nel report per il ticket 08.
- Con cache (non 53 chiamate all'indice per una risposta).
- Test: `/seeds?dettagli=1` con `generi`/`anno`; `/rows` coi metadati dei semi; il batch; forma
  retrocompatibile senza parametro.

## Cosa NON deve uscire

- Nessun `docs/` (ticket 08). Nessuna chiamata di rete a TMDB: i dati sono quelli dell'indice.

## Come si verifica

`npx jest` verde + test nuovi; prova viva.

## Esito

Implementato sul branch `activity/v4-semi-my2whpmn`:
- Cache in memoria TTL 5 min (max 2000 chiavi, invalidata su cambio `indice.identita()`) in `src/cura/letture.js` (`leggiMetaSemiBatch`, `svuotaCacheMetaSemi`), basata solo sull'indice locale (`indice.getById`), zero chiamate TMDB.
- Forma scelta (retrocompatibile, per ticket 08):
  - `GET /api/agent/v1/seeds` senza parametro invariato; con `?dettagli=1` (o `?arricchisci=semi`) ogni seme include `generi`, `anno`, `voto`, `anime`.
  - `GET /api/agent/v1/rows` senza parametro invariato; con `?dettagli=1` (o `?arricchisci=semi`) ogni riga include `semiDettagli: [{ chiave, tmdbId, medium, titolo, generi, anno, voto, anime }]` con lookup deduplicati in cache tra righe.
  - Nuovo endpoint batch `POST /api/agent/v1/semi/dettagli { chiavi: [...] }` (max 100 chiavi canoniche `movie:<id>`/`tv:<id>`), risposta `{ dettagli: [{ chiave, tmdbId, medium, titolo, generi, anno, voto, anime, trovato }] }`.
- Esportati `leggiDettagliSemi`, `leggiMetaSemiBatch`, `svuotaCacheMetaSemi` da `src/cura/index.js`.
- Test nuovi in `tests/v4MetadatiSemiLetture.test.js`.

