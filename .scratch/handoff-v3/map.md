# Mappa — Handoff v3: dopo il primo test utente reale

## Destination

Chiudere gli otto punti dell'handoff v3 dell'altro repo
([`handoff-v3.md`](handoff-v3.md), 24/12/2026, dal primo test utente dell'agente: 69 semi, 3
profili, 30+ righe agente, 15 attivazioni): **`rowId` stabili** per le righe del motore,
**catalogo manuale** via API, **dedup + metriche** nella compilazione, **semi modificabili** su
una riga del motore, **duplica profilo** con eredità dei semi, **indice `WatchHistory` per
medium**, **segnali con id ambiguo → 400**, e i minori (anteprima che non tace, `metriche` in
`/istantanee`, tipo profilo via PATCH verificato).

## Notes

- Fonte: [`handoff-v3.md`](handoff-v3.md) (copia locale, così i worktree la vedono).
- Il motore si tocca **solo** per il punto 1 (`catalog_id` derivato dai semi del cluster invece
  che dal seme rappresentativo) e per i test: nient'altro di `services/graph/`.
- I ticket di codice **non toccano `docs/`**: `docs/CURA_AND_AGENT_API.md`, `CHANGELOG.md` e
  l'Esito della mappa li fa il ticket 09, dopo il merge di tutti.
- Ordine delle ondate: prima i punti indipendenti (01, 02+08a, 05+08b, 06+07), poi **03 + 04**
  (toccano `risoluzione.js`/`compila.js` come il punto 1 → dopo il suo merge), poi **09** docs.

## I punti dell'handoff → ticket

| § | cosa | ticket |
|---|---|---|
| 1 | `rowId` stabili per le righe del motore (+ riconciliazione, 400 sugli id ignoti, compat) | [01](issues/01-rowid-stabili.md) |
| 2 + 8a | catalogo manuale via API; anteprima: id sconosciuto/tipo incoerente → 400/404 | [02](issues/02-catalogo-manuale.md) |
| 3 + 8c | dedup tra righe + metriche per riga (anche in `/istantanee`) | [03](issues/03-dedup-e-metriche.md) |
| 4 | modificare i semi di una riga del motore (`riga.semiMotore`) | [04](issues/04-semi-riga-motore.md) |
| 5 + 8b | duplica profilo con eredità dei semi; PATCH tipo sul profilo attivo verificato | [05](issues/05-duplica-profilo.md) |
| 6 | indice unico `{owner, context, tmdbId, type}` su `WatchHistory` + migrazione | [06](issues/06-watchhistory-per-medium.md) |
| 7 | `POST/DELETE /signals` con `tmdbId` numerico ambiguo → 400 | [07](issues/07-segnali-ambiguo-400.md) |
| — | documentazione, changelog, chiusura | [09](issues/09-docs-e-chiusura.md) |

## Not yet specified

- Niente: tutti i punti dell'handoff sono decisi. Restano solo da fare.

## Out of scope

- Frontend, LLM in YACA, dipendenze nuove.
- I ticket `film-v3/issues/01..12` dell'altro repo (tool dell'agente: fail-closed lato client,
  risposte compatte, batch, paginazione): vivono là, non qui. Qui solo ciò che tocca YACA.
- Rifacimento del `catalog_id` dei preset (`yaca_<preset>_movies`): non sono righe del motore.
