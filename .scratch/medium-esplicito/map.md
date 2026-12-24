# Mappa — `medium` esplicito su semi, righe e cure

## Destination

L'API dell'agente smette di perdere il **medium** dei semi (`movie` / `series`): ogni seme di
`/seeds` porta `medium` e `chiave` tipizzata; `/rows` pubblica `semiChiavi`; le operazioni della
cura accettano semi tipizzati (`tv:1420`, `movie:603`) con una regola di risoluzione dichiarata;
più le tre voci §5 dell'handoff (meta Tier 1 completo, `/auth` con `attivo`, `/signals` tipizzato).
Il tutto senza rompere il contratto del motore.

Fonte: [`handoff-medium.md`](handoff-medium.md) (specifica operativa dell'altro repo, 24/12/2026).
Copia locale nel repo così i worktree la vedono.

## Notes

- Il caso reale: TMDB condivide gli id numerici fra film e serie (`1420` = *Breakfast on Pluto*
  film / *New Girl* serie). Oggi il `1420` di una serie viene risolto come il film.
- **Nessuna modifica al contratto di `POST /scaffali`**: `gruppi.semi` sono già chiavi
  canoniche `movie:`/`tv:`; il motore è già tipizzato. Lato Python al più un test opzionale.
- **Docs**: `docs/CURA_AND_AGENT_API.md` (§4.1, §4.4, §4.5, §4.7, §6, §8, §11.1) e
  `docs/CHANGELOG.md` si aggiornano nel **ticket 08** — i ticket di codice non toccano `docs/`
  (due worktree in parallelo sullo stesso file = conflitto).
- **§5.2 `rowId` del motore**: si tiene il **400 dichiarato** (decisione suggerita dall'handoff),
  si documenta e si mette un test; l'identità stabile del `rowId` resta un lavoro a parte.
- Italiano; commenti che spieghino il PERCHÉ; zero dipendenze nuove; nessun LLM in YACA.

## Le voci dell'handoff → ticket

| § | cosa | ticket |
|---|---|---|
| §2 | `/seeds` con `medium` e `chiave` | [01](issues/01-seeds-medium-e-chiave.md) |
| §3 | `/rows` con `semiChiavi` | [02](issues/02-rows-semichiavi.md) |
| §4 | Semi tipizzati nella cura (precedenza, ambiguità, duplicati, `idSepara`) | [03](issues/03-cura-semi-tipizzati.md) |
| §5.1 | Meta Tier 1: `genres`, `runtime`, `trailers` + bump cache `meta_v3` | [04](issues/04-meta-tier1-completo.md) |
| §5.3 | `/auth` con `profiles[].attivo` e `tipo` normalizzato | [05](issues/05-auth-profili-attivo.md) |
| §5.4 | `/signals` con seme tipizzato | [06](issues/06-signals-tipizzato.md) |
| §5.2 | `rowId` del motore: 400 dichiarato + test + nota | [07](issues/07-rowid-motore-400-dichiarato.md) |
| — | Documentazione, changelog, chiusura | [08](issues/08-docs-e-chiusura.md) |

## Not yet specified

- L'identità **stabile** del `rowId` del motore (impronta ordinata del set di semi del cluster):
  richiede cambiare `catalog_id` lato Python e la riconciliazione col manifest Stremio — fuori da
  questa mappa, si decide a parte.
- La **convivenza reale** di `movie:<id>` e `tv:<id>` nella cronologia dello stesso profilo
  (indice unico `{owner, context, tmdbId}` senza `type`): richiede una migrazione dell'indice —
  fuori da questa mappa.

## Out of scope

- `services/graph/` (il motore è già tipizzato; nessuna modifica di contratto).
- Frontend, LLM in YACA, dipendenze nuove.
- La migrazione dell'indice di `WatchHistory` e il `catalog_id` stabile del motore.
