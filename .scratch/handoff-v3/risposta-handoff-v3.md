# Risposta all'handoff v3 — dopo il primo test utente reale

A chi ha scritto [`handoff-v3.md`](handoff-v3.md) (24/12/2026).
**Stato: fatto, in main e in produzione.**
Mappa: [`map.md`](map.md) · Ticket: [`issues/`](issues/) (10 su 10 `resolved`) ·
Riferimento: [`docs/CURA_AND_AGENT_API.md`](../../docs/CURA_AND_AGENT_API.md) ·
Changelog: [`docs/CHANGELOG.md`](../../docs/CHANGELOG.md).

## Punto per punto

| § | chiesto | esito | ticket |
|---|---|---|---|
| 1 | `rowId` stabili + riconciliazione + 400 su id ignoto + compat | `catalog_id` = `yaca_<sha1(semi ordinati)[:10]>_<medium>`, `seme_forte` come metadato; `riconciliaRighe` (Jaccard ≥ 0.5, 1-a-1 per medium) migra le ops salvate (`versione+1`) e la risposta di `/compile` porta `migrazioniRighe` e `righeOrfane`; `400` con «Rileggi GET /rows e riprova.»; vecchi id leggibili (`isHeroCatalogId`) e migrati alla prima compilazione | 01 |
| 2 | catalogo manuale via API (id tipizzati obbligatori) | `GET/POST/PATCH/DELETE /api/agent/v1/cataloghi-manuali`; solo `movie:<id>`/`tv:<id>` (o `{tmdbId, medium}`), mai numeri nudi; `creazione_<nanoid(10)>`; in Esplora gruppo `creazioni`, manifest lo serve **nell'ordine dato** senza motore, anteprima ok | 02 |
| 3 | dedup tra righe + metriche | `POST /compile` con `opzioni: { dedupRighe: true }` (default `false`): un titolo una volta, nella riga più prioritaria; `metriche` per riga `{titoli, giaVisti, duplicatiConRighePrecedenti, punteggioMin, punteggioMax}` + `duplicatiRimossi`, anche in `/istantanee` e `/istantanee/:id/attiva` | 03 |
| 4 | modificare i semi di una riga del motore | nuova op `riga.semiMotore { rowId, aggiungi?, togli? }` (11ª della lista chiusa), solo chiavi tipizzate, 1..20, non svuota; la riga resta `origine: 'motore'`, `catalog_id` = `rowId` | 04 |
| 5 | duplica profilo con eredità semi | `POST /api/profilo/profili/:profileId/duplica` `{ nome, ereditaSemiDa?, tipo?, emoji? }`: copia i `WatchHistory` del sorgente (non watchlist — è dell'account — né cura/istantanee); nome duplicato → 400; `PATCH {tipo}` sul profilo attivo verificato (butta le istantanee, la cura resta; idempotente) | 05 |
| 6 | indice `WatchHistory` per medium | indice unico `{ owner, context, tmdbId, type }` + migrazione `scripts/migra-watchhistory-indice-medium.js` (dry-run/`--apply`, fail-closed) | 06 |
| 7 | `signals` con `tmdbId` numerico ambiguo → 400 | `400 richiesta_non_valida` «id ambiguo: … usa `tv:<id>` o `movie:<id>` (o il campo `medium`)»; id non ambigui come prima; `DELETE` coerente | 07 |
| 8 | minori | anteprima: id sconosciuto → `404 non_trovato`, `type` incoerente → `400`; `metriche` in `/istantanee`; `PATCH tipo` verificato | 02, 03, 05 |
| — | documentazione | `docs/CURA_AND_AGENT_API.md` (nuove §3, §4.14 cataloghi manuali, §8.2 anteprima, §6 con le 11 op e i nuovi rowId), `CHANGELOG.md`, questa mappa | 09 |

## Cosa è emerso strada facendo

- **3 regressioni del punto 1** (trovate con la baseline `pytest` prima/dopo): con l'hash la guardia
  `_cat_visti` dei blueprint non collideva più come prima → entrava una riga in più, il budget si
  spostava e cadevano 3 invarianti (un titolo FALSE servito nella riga Pixar, «Medical drama» e
  una riga in meno in `giro19`). Riparate separando la **chiave di guardia storica** dal
  `catalog_id` hashato (`756195c0`): la selezione è quella di prima, gli id sono stabili.
- **Ticket 10** (coda del §6, dalla verifica viva): `movie:1420` e `tv:1420` coesistevano in
  `WatchHistory` ma `raccoltaSemi` li fondeva ancora per `tmdbId` numerico → `/seeds` ne mostrava
  uno. Ora la mappa è per **chiave canonica** (`movie:<id>`/`tv:<id>`): convivono in `/seeds`, nei
  conteggi di `/state` e nel payload al motore; il `1420` numerico in cura resta `400` «Seme
  ambiguo».

## Verifica

- `npx jest`: 244 suite verdi / 248 — i 3 rossi sono i preesistenti (`compilatore`, `risolutori`,
  `heroMovieDateRegression`, dump TMDB).
- `py -m pytest services/graph/tests -q`: 393 passati — i 7 rossi sono i preesistenti.
- **Prova viva** (db di prova, app + motore locali): rowId hashati; `dedupRighe` → `duplicatiRimossi: 1`
  e metriche; `riga.semiMotore`; `400` su id ignoto; catalogo manuale servito Matrix → New Girl;
  `movie:1420` + `tv:1420` entrambi in `/seeds`; segnale `1420` → 400; duplica profilo e PATCH tipo.

## Deploy

Push su `main` → Actions (`Build & Deploy to GHCR` e `Build & Deploy Graph to GHCR`) → sul mate
`git pull` + `docker compose pull` + `up -d --no-build`, container `healthy`.

**Migrazione in produzione** eseguita: dry-run pulito (24 documenti, 0 senza `type`, 0 duplicati) →
`--apply` (vecchio indice `{owner, context, tmdbId}` rimosso, nuovo `{owner, context, tmdbId, type}`
creato).

In produzione: `/seeds` del profilo `Generale` → 70 semi con `medium` e `chiave`; `/state` 70;
`/rows` 9 righe con `metriche`. Il profilo attivo è ora `Film e serie` (0 cronologia, creato
dall'agente): `/seeds` senza `profileId` dà 0, ed è corretto. Le righe del motore nell'istantanea
viva hanno ancora id **legacy** (`yaca_60846_series`): passano all'hash alla prossima compilazione
(riconciliazione Jaccard 1.0 → `migrazioniRighe`).

## Cosa resta

Niente di aperto: i due punti che l'handoff medium lasciava fuori — **`rowId` stabile** e **indice
`WatchHistory` per medium** — sono chiusi qui (ticket 01 e 06).
