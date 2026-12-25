# Risposta all'handoff v5 — dopo il test sul pannello (profilo «Film e serie»)

A chi ha scritto [`handoff-v5.md`](handoff-v5.md) (25/12/2026).
**Stato: fatto, in main e in produzione.**
Mappa: [`map.md`](map.md) · Ticket: [`issues/`](issues/) (6 su 6 `resolved`) ·
Riferimento: [`docs/CURA_AND_AGENT_API.md`](../../docs/CURA_AND_AGENT_API.md) ·
Changelog: [`docs/CHANGELOG.md`](../../docs/CHANGELOG.md).

## Punto per punto

| § | chiesto | esito | ticket |
|---|---|---|---|
| 1a + 3 | anteprima di una riga spenta; `anime` nelle card; `anteprimabile` | `POST /api/configurazione/anteprima` accetta `id` **o `rowId`**: riga spenta (non nel manifest) o catalogo manuale disattivato **con titoli salvati** → **200** con **`spenta: true`** al top level e le card dai `titoli` dell'istantanea (cap 20, arricchite dalla cache metadati, zero TMDB), ogni card con **`anime: boolean`**; riga spenta **senza titoli** → **`409 riga_spenta`** (non più `404 catalogo_sconosciuto`); tipo incoerente resta 400. `GET /rows` → **`anteprimabile: boolean`** per riga | 01 |
| 1b | eliminare/nascondere una riga motore spenta, in modo reversibile | nuova **12ª operazione** `riga.nascondi { rowId, nascosto?: boolean }` (default `true`): solo righe `origine: motore` e solo se `spenta` (altrimenti 400 azionabile); persiste `Cura.nascoste` + `nascosta: true` sull'istantanea; esclusa da `GET /rows`, `/state.righe`, manifest (`righeServibili`) e `POST /compile.righe`; `/compile` la dichiara in **`righeMotore.nascoste`** e non la riammette se il cluster torna con lo stesso `rowId`; reversibile con `nascosto:false`, `PATCH rimuovi [{op,rowId}]`, `PUT` senza l'op o `cura.svuota`; idempotente; conta nel limite di 60 op; la garanzia v4 (riga spenta non torna accesa da sola) resta | 02 |
| 2 | libreria: override/rimozione item, `risoluzioniSospette`, `titolo-ambiguo` | **`POST /api/profilo/libreria/:itemId/override`** `{ profileId?, medium?, tmdbId?, a?, motivo? }` (cookie **o Bearer**) → `{ success, profileId, da, a, motivo, il }`, salva una `ProfileSeedRule` `kind: 'override'` senza mutare il documento Stremio; `GET /api/profilo/libreria` mostra `rawItemId`, `override { da, a, motivo, il }`, `risoluzione { ok: true, override: true }`. **`DELETE /api/profilo/libreria/:itemId`** (id raw o chiave canonica `movie:<id>`/`tv:<id>`) → `{ success, chiave? }`: soft-delete `removed: true` + `ignoraSeme` `motivo:'rimosso-da-libreria'`, esce da `/libreria` e da `/seeds`/`/state`. **`risoluzioniSospette`** in `/state`: `[{ itemId, rawItemId, titolo, motivo, chiaveSuggerita?, alternative?, ignorato? }]`. Ingest: `LibrarySyncService.rilevaTitoliAmbigui` → `risoluzione: { ok:false, motivo:'titolo-ambiguo', alternative:[{itemId,tmdbId,medium,name,year}] }`. `ignora_seme` **non** toglie l'item dalla libreria: lo cita `risoluzioniSospette` con `ignorato: true` | 03 |
| 3 | dettagli dei titoli serviti, non solo dei semi | `GET /rows?dettagli=1` → **`titoliDettagli: [{ chiave, tmdbId, medium, titolo, anno, generi, voto, anime }]`** + **`titoliTotale`**, con un'unica lettura della cache condivisa (`leggiMetaSemiBatch`) per tutte le righe (zero TMDB); titolo senza chiave valida → voce con campi `null`/`generi: []`/`anime: false`, mai errore. `anime` anche nelle card dell'anteprima | 04 |
| 4 | minori | `/rows` di riga `spenta` espone comunque `titoli` e `semiChiavi` (confermato con test); `GET /istantanee` → ogni riga porta **`stato`** e **`origine`** come `/rows` | 05 |
| — | documentazione | `docs/CURA_AND_AGENT_API.md` (12 op, §4.5 `rows`, §4.8 `righeMotore.nascoste`, §4.9 `istantanee`, §4.16 libreria, §5 `risoluzioniSospette`, §6 `riga.nascondi`, §8.2 anteprima, §10 `riga_spenta`, §12 file nuovi), `CHANGELOG.md`, questa mappa | 06 |

## Verifica viva (db di prova, app + motore locali, sessione firmata)

- **Riga motore spenta**: `PUT` `riga.stato {acceso:false}` su `Neo-noir` (`yaca_f8f852286e_movie`) →
  `/rows`: `stato: "spenta"`, `titoli: 19`, `anteprimabile: true`; `POST /api/configurazione/anteprima`
  → **200, `spenta: true`, 19 card**, card con `anime`.
- **`riga.nascondi`** (`PATCH /cure`): riga fuori da `/rows` (4→3); `POST /compile` →
  `righeMotore { aggiunte: [], rimosse: [], riattivate: [], spente: [], nascoste: [{ rowId, nome: "Neo-noir" }] }`;
  `rimuovi: [{op:'riga.nascondi', rowId}]` → la riga torna in `/rows` con `stato: "spenta"`.
- **`/rows?dettagli=1`**: `titoliTotale: 27`, `titoliDettagli: 27` — es.
  `{ chiave:"movie:863", titolo:"Toy Story 2…", anno:1999, generi:["Animation","Comedy","Family"], voto:7.6, anime:false }`.
- **`/istantanee`**: righe con `stato: "accesa"`, `origine: "motore"`.
- **Libreria**: `risoluzioniSospette` in `/state` con `tv:12477 Fourth Reading` (`id-non-risolto`) e
  *Scrubs* `tv:295778`/`tv:4556` (`titolo-ambiguo`, `alternative`); `POST …/override` su `tv:12477`
  `{medium:'movie', tmdbId:12477}` → `{da:"tv:12477", a:"movie:12477"}` e in `/seeds`
  **`tv:12477` → `movie:12477`**; `DELETE /api/profilo/libreria/movie:1420` → **200**
  `{ success: true, chiave: "movie:1420" }`, fuori da `/libreria` e `/seeds`, in `ignorati`;
  `profileId` altrui → 404.
- **Bug trovato dal vivo e corretto** (`e7bfa33e`): `DELETE` con chiave canonica dava **500**
  (`Cast to ObjectId failed for value "movie:1420"`) perché `trovaItemLibreria` passava `_id` a
  Mongoose; ora `_id` entra nel filtro solo se l'id è un ObjectId a 24 hex. Test nuovo
  `tests/trovaItemLibreriaChiaveCanonica.test.js`.

## Verifica automatica

- `npx jest`: **253 suite verdi / 256, 2481 test** — rossi solo i preesistenti (`compilatore`,
  `risolutori`, `heroMovieDateRegression`, dump TMDB).
- Test nuovi: `tests/v5RigheEAnteprima.test.js` (16), `tests/v5LibreriaOverrideSospette.test.js` (6),
  `tests/trovaItemLibreriaChiaveCanonica.test.js` (2); aggiornati `lineageEAddendumV4`,
  `curaModulo`.

## Deploy

Push su `main` (a `bf231588`) → Actions `Build & Deploy to GHCR` verde (1m17s) → sul mate `git pull`
+ `docker compose pull` + `up -d --no-build`. Verificato in produzione:
- `GET /api/agent/v1/state` → profilo «Film e serie», 18 righe, `risoluzioniSospette: 1`;
- `GET /api/agent/v1/rows` → 18 righe, 4 spente, **tutte `anteprimabile: true`**;
- il caso esatto dell'handoff: `POST /api/configurazione/anteprima { id: "yaca_5ce9573d88_series" }` →
  **200, `spenta: true`, 20 card**, prima card `anime: true` (non più `404 Catalogo sconosciuto`).

## Cosa resta

Niente di aperto sui punti dell'handoff. Nota: l'override di libreria riusa `ProfileSeedRule`
(`kind: 'override'`) — stessa tabella degli override dei semi, quindi reversibile cancellando la
regola; la rimozione con `DELETE` invece scrive un `ignora` (`rimosso-da-libreria`), che si annulla
con `DELETE /api/agent/v1/signals/ignora?chiave=<chiave>`.
