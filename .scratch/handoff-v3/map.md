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
| 6 (coda) | **emerso dalla verifica viva**: `movie:1420` e `tv:1420` convivono in `WatchHistory` ma `raccoltaSemi` li fonde ancora per `tmdbId` → `/seeds` ne perde uno | [10](issues/10-semi-due-medium-stesso-id.md) |

## Not yet specified

- Niente: tutti i punti dell'handoff sono decisi. Il ticket 10 è la coda del §6 emersa dalla
  verifica viva del 24/12.

## Out of scope

- Frontend, LLM in YACA, dipendenze nuove.
- I ticket `film-v3/issues/01..12` dell'altro repo (tool dell'agente: fail-closed lato client,
  risposte compatte, batch, paginazione): vivono là, non qui. Qui solo ciò che tocca YACA.
- Rifacimento del `catalog_id` dei preset (`yaca_<preset>_movies`): non sono righe del motore.

## Esito (24/12/2026)

Tutti i ticket 01–07 e 09 sono chiusi e in `main`:

| Ticket | Esito | Commit in `main` |
|---|---|---|
| [01](issues/01-rowid-stabili.md) | `catalog_id` / `rowId` `yaca_<sha1(semi ordinati)[:10]>_<medium>`, `seme_forte`, riconciliazione Jaccard ≥ 0.5, `migrazioniRighe` / `righeOrfane`, `400` espliciti, guardia blueprint storica preservata | `c1b36b88`, `355415d0`, `5463bf71`, `756195c0` |
| [02](issues/02-catalogo-manuale.md) | `GET/POST/PATCH/DELETE /api/agent/v1/cataloghi-manuali` con chiavi tipizzate e `creazione_<nanoid(10)>`; anteprima `404`/`400` | `98dafab7`, `427c908f`, `809ce121`, `e4cd4ff8` |
| [03](issues/03-dedup-e-metriche.md) | `opzioni: { dedupRighe: true }`, `duplicatiRimossi`, `metriche` per riga in `/compile`, `/istantanee`, `/attiva`, `/rows` | `d06b110c`, `ced285be` |
| [04](issues/04-semi-riga-motore.md) | Nuova operazione `riga.semiMotore` (11ª) con soli semi tipizzati su righe del motore | `d06b110c`, `ced285be` |
| [05](issues/05-duplica-profilo.md) | `POST /api/profilo/profili/:profileId/duplica` (`ereditaSemiDa`), verifica `PATCH tipo` sul profilo attivo con guardia idempotente | `be3146a5`, `660f6fe1` |
| [06](issues/06-watchhistory-per-medium.md) | Indice unico `WatchHistory` `{ owner, context, tmdbId, type }`, `chiaveCronologia`, migrazione fail-closed `scripts/migra-watchhistory-indice-medium.js` | `85303d53`, `022e66cc`, `219b6f41` |
| [07](issues/07-segnali-ambiguo-400.md) | `POST/DELETE /api/agent/v1/signals` con id numerico ambiguo → `400 richiesta_non_valida` | `85303d53`, `022e66cc`, `219b6f41` |
| [09](issues/09-docs-e-chiusura.md) | Aggiornati `docs/CURA_AND_AGENT_API.md`, `docs/CHANGELOG.md` e questa mappa; verificati link relativi, `file:riga` e presenza dei nuovi campi | *(commit corrente)* |

- **Verifica**: controllo automatico link relativi e `file:riga` su `docs/CURA_AND_AGENT_API.md` e `docs/INDEX.md` (`bad=0`); grep di tutti i nomi di campo nuovi presenti nel documento.
- **Nota operativa**: dopo il deploy in produzione eseguire `node scripts/migra-watchhistory-indice-medium.js` (dry-run) e poi `--apply` per migrare l'indice di `WatchHistory`.
- **Cosa resta fuori**: nulla per questa mappa.
