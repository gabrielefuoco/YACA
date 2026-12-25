# Risposta all'handoff v4 — dopo il secondo test utente reale

A chi ha scritto [`handoff-v4.md`](handoff-v4.md) (25/12/2026).
**Stato: fatto, in main e in produzione.**
Mappa: [`map.md`](map.md) · Ticket: [`issues/`](issues/) (8 su 8 `resolved`) ·
Riferimento: [`docs/CURA_AND_AGENT_API.md`](../../docs/CURA_AND_AGENT_API.md) ·
Changelog: [`docs/CHANGELOG.md`](../../docs/CHANGELOG.md).

## Punto per punto

| § | chiesto | esito | ticket |
|---|---|---|---|
| 1 | l'intento utente sul cluster motore non si perde quando rigenera | `riconciliaRigheDettaglio` con matching `jaccard ≥ 0.5 → lineage (sottoinsieme) → nome normalizzato → seme in comune`; `stato`/`nome`/`ordine` si ereditano e si applicano subito — **una riga spenta resta spenta**. In `/compile`: `righeMotore { aggiunte, rimosse, riattivate, spente }`, `righeCambiate` con `azione: "rigenerata"`, `righeMotoreNonRispettate: [{ rowId, nome, statoRichiesto, esito }]`; `riga.togli` su riga motore idempotente; `migrazioniRighe` persistite e in `GET /istantanee` | 01 |
| 2 | la riconciliazione automatica non brucia `versione` | `versione` = solo scritture utente; la migrazione aggiorna `revisioneMigrazione` + `migrazione { il, da, a }` e scrive nello storico con `origine: "migrazione"`, `soloId: true`. `GET /cure` ha `migrazione` e `ultimaScrittura { origine, il }` (`agente` da Bearer, `pannello` da cookie). `409 conflitto_versione` porta `versioneAttuale`, `origine`, `aggiornataIl`, `soloId`, `operazioniCambiate`. Nuova **`GET /api/agent/v1/cure/storico?limit=20`** (max 50) | 02 |
| 3 | ricerca titoli: film **e serie**, forma unica, prestazioni | causa: `duckDbSourceEntry.search` con `tipo=titolo` interrogava **solo `movie`**, e `door.js` univa i meta locali coi risultati grezzi di TMDB `/search/multi` (id nudi, `person`, senza `type`). Ora locale in parallelo movie+series + TMDB `/search/multi` (o `/search/movie`/`/search/tv`), **`medium=movie\|series`** (400 se invalido), forma unica `{ id: "tmdb:<id>", tmdbId, type: "movie"\|"series", name, releaseInfo?, poster?, vote_average? }`, match esatti/prefissi prima, cache `ricerca_titolo` (L1 5′ + Redis) con singleflight, timeout TMDB 4 s | 03 |
| 4 | neutralizzare i semi Stremio sbagliati + diagnostica libreria | nuovo modello `ProfileSeedRule` (`kind: 'ignora' \| 'override'`, indice unico `{owner, context, kind, chiave}`): **`POST/DELETE /api/agent/v1/signals/ignora`**, **`POST /api/agent/v1/signals/override`** (`{da, a}` o `{chiave, medium}`); `raccoltaSemi` applica prima gli override poi esclude gli ignorati; `ignorati` in `GET /seeds` e `GET /state`. `GET /api/profilo/libreria`: `itemId` canonico + `rawItemId`, `tmdbId`, `medium`, `fonte`, `risoluzione { ok, motivo? }` (doppio-prefisso, kitsu-senza-mappa, imdb-non-mappato, id-non-risolto, tipo-incoerente). **Causa di `tv:12477`**: `classifySyncItemType` sovrascriveva `movie` con `anime` → `toSeedMediaType('anime')='tv'`; doppi prefissi `tmdb:movie:<id>` collassati | 04 |
| 5 | metadati dei semi nelle letture | `GET /seeds?dettagli=1` (o `arricchisci=semi`) → `generi`, `anno`, `voto`, `anime` per seme; `GET /rows?dettagli=1` → `semiDettagli: [{ chiave, tmdbId, medium, titolo, generi, anno, voto, anime }]` per riga; nuovo **`POST /api/agent/v1/semi/dettagli`** `{ chiavi: [...] }` (max 100). Cache in memoria 5 min (max 2000 chiavi, invalidata se cambia `indice.identita()`), zero chiamate TMDB | 05 |
| 6 | cura in delta + limite operazioni | **`PATCH /api/agent/v1/cure`** `{ expectedVersion?, aggiungi?, aggiorna?, rimuovi?, ordina?, profileId? }` — delta atomico lato server (ordine: `rimuovi` → `aggiorna` → `aggiungi` → `ordina`), poi validazione e salvataggio con `versione` +1; `PUT /cure` resta sostitutivo. **Limite operazioni 60** (era 30). `riga.aggiungi` + `riga.unisci` nella stessa richiesta funzionano (primo passaggio di `risolviCura`), coperto da test | 06 |
| 7 | minori | `riga.togli` motore idempotente; `righeMotore`/diff in `/compile`; `migrazioniRighe` in `/istantanee` (tutto nel ticket 01) | 01 |
| addendum | `riga.semiMotore` rotto/non idempotente + `righeOrfane` | `togli` di un seme **presente nella riga** ma non risolvibile nell'indice ora è accettato (`movie:79788`); `GET /cure` omette gli array vuoti; la ri-validazione di `riga.semiMotore` in una cura già accettata è **idempotente**; `expectedVersion` controllata **prima** della validazione semantica; `righeOrfane` senza righe agente rimosse con `riga.togli` | 07 |
| — | documentazione | `docs/CURA_AND_AGENT_API.md` (nuove §4.5b, §4.6b, §4.7b, §4.15 ricerca, §4.16 libreria; §4.8 `/compile`; §4.11 segnali; §5 `ignorati`; §6 lineage/addendum; §9 limiti; §10 errori), `CHANGELOG.md`, questa mappa | 08 |

## Verifica viva (db di prova, app + motore locali, sessione firmata)

- **Cluster motore**: compila → `righeMotore.aggiunte` con le righe motore; `PUT` `riga.stato {acceso:false}` su
  `Neo-noir` → `versione 1`; altri segnali → ricompila → `righeMotore: { aggiunte, rimosse,
  spente: [Neo-noir] }` e la riga **resta spenta**; `GET /cure`: `versione` ancora **1**,
  `migrazione: null`, `ultimaScrittura { origine: "pannello" }`.
- **`PATCH /cure` delta**: `aggiungi` di una riga → `versione 2`, operazioni 2 (il resto intatto);
  `GET /cure/storico` → `v2`, `v1`.
- **Ignora**: `POST /signals/ignora {chiave:"movie:603"}` → sparisce da `/seeds`, in `ignorati`
  (`titolo: Matrix`), `/state` totale −1; `DELETE` la riporta.
- **Metadati**: `/seeds?dettagli=1` → `generi/anno/voto/anime` (*Il re leone*: `["Animation",
  "Family", "Drama"]`, 1994, 8.3); senza parametro niente campi; `POST /semi/dettagli` con
  `movie:603` e `tv:1399` → `{ anno, generi, trovato: true }`.
- **Ricerca**: *The Witcher* → `tmdb:71912` **series** in testa, poi Blood Origin, poi i film
  (0,8 s); *Ted Lasso* → `tmdb:97546` series (2,2 s a cache fredda); forma unica.

## Verifica automatica

- `npx jest`: **250 suite verdi / 253, 2458 test** — i 3 rossi sono i preesistenti (`compilatore`,
  `risolutori`, `heroMovieDateRegression`, dump TMDB).
- Test nuovi: `lineageEAddendumV4`, `versioneECuraDeltaV4`, `ricercaTitoliTicket03`,
  `v4SemiIgnoraOverrideLibreria`, `v4MetadatiSemiLetture` (+ `curaModulo`, `rowidStabili`,
  `dedupSemiMotore`, `ricercaDoor` aggiornati).

## Deploy

Push su `main` → Actions `Build & Deploy to GHCR` verde (3m15s) → sul mate `git pull` (a `7e6d6c59`)
+ `docker compose pull` + `up -d --no-build`. `yaca-app` **healthy**. In produzione: `GET /cure` →
`versione 15` (la cura reale, campi nuovi `migrazione`/`ultimaScrittura` presenti); `/api/ricerca?
tipo=titolo&q=The Witcher` → **`tmdb:71912` series** in testa.

## Cosa resta

Niente di aperto sui punti dell'handoff. Nota emersa e non toccata: in `src/indice/compiler.js`
`match_bm25(id, ?)` è calcolato due volte per riga (in `WHERE` e in `ORDER BY`) — da verificare
sui parquet reali con un piano d'esecuzione, non misurato qui.
