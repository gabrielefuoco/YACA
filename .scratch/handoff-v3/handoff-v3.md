# Handoff YACA v3 — dopo il primo test utente reale (24/12/2026)

> **Perimetro**: solo YACA (`src/cura/`, `src/api/`, `src/profile/`, `src/library/`, `src/stremio/`, `src/indice/`, `src/configurazione/`, `services/graph/`, `docs/`). Nessun LLM in YACA. Nessun dettaglio FuegoLAB.
> **Origine**: report del primo test utente reale dell'agente (`report-test-agente-yaca-2026-12-24.md`), 69 semi, 3 profili, 30+ righe agente, 15 attivazioni cataloghi. I punti sono in ordine di valore.

---

## 1. `rowId` stabili per le righe del motore (impatto ALTO)

**Problema osservato**: l'id di una riga del motore è `yaca_<tmdbId>_<medium>` dove `<tmdbId>` è il seme rappresentativo del cluster. Dopo un voto il seme forte cambia e l'id cambia: «Sitcom» era `yaca_1420_series`, dopo un voto è diventata `yaca_1100_series`.

**Effetto**: le operazioni della cura che citano il vecchio id (`riga.ordina`, `riga.stato`, `riga.rinomina`) restano salvate ma non trovano più nulla: `riga.ordina` con un id mancante **non dà errore** e la riga scivola in fondo; l'agente se ne accorge solo rileggendo `righe`.

**Richiesta**:
1. `rowId` (e `catalog_id` del manifest Stremio) **stabile** finché il cluster esiste: derivato da un'impronta dell'**insieme ordinato dei semi** del cluster (es. `yaca_<sha1(semi ordinati)[:10]>_<medium>`), non dal seme rappresentativo. Il seme rappresentativo può restare un metadato (`seme_forte`) senza entrare nell'id.
2. **Riconciliazione** quando il cluster cambia (semi diversi → id nuovo): la compilazione restituisce una mappa `id_vecchio → id_nuovo` per i cluster riconosciuti (es. sovrapposizione di semi ≥ soglia) e le operazioni della cura salvate con l'id vecchio vengono **migrate** o dichiarate (`400` con motivo) — mai ignorate in silenzio.
3. `riga.ordina`/`stato`/`rinomina` con un `rowId` sconosciuto nell'istantanea viva → `400 richiesta_non_valida` con messaggio che nomina l'id e suggerisce di rileggere `righe` (niente «scivola in fondo»).
4. Compatibilità: i vecchi `catalog_id` `yaca_<tmdbId>_<medium>` continuano a essere letti (almeno per le istantanee esistenti) o migrati alla prima compilazione.

**Verifica**: due compilazioni con gli stessi semi → stessi id; un voto che cambia il seme forte di un cluster → id invariato; un'operazione con id inesistente → 400; test in `tests/` (cura + manifest).

---

## 2. Catalogo manuale («creazione» con lista di titoli scelta a mano) via API

**Richiesta**: una API agente per creare e gestire un **catalogo manuale** (una «creazione» di Esplora) con una lista di titoli scelti a mano, indipendente dalla cura.

**⚠️ Attenzione agli id (il punto critico)**: TMDB condivide gli id numerici tra film e serie (`1420` = *Breakfast on Pluto* **e** *New Girl*; `295778` = *WWE…* **e** *Scrubs*). Gli elementi della lista **non devono mai essere numeri nudi**: solo chiavi tipizzate canoniche `movie:<id>` / `tv:<id>` (le stesse di `semiChiavi`), oppure `{ tmdbId, medium }`; il medium è obbligatorio e la chiave comanda.

**Forma proposta** (da adattare allo stile di YACA, ma il contratto sugli id è vincolante):
- `POST /api/agent/v1/cataloghi-manuali` — body `{ profileId?, nome, tipo: "movie"|"series"|"anime"|"bambini", titoli: ["movie:603", "tv:1420", …] }` → crea una creazione attiva o attivabile; risposta `{ id, nome, tipo, titoli, … }`.
  - `titoli`: lista non vuota, max ragionevole (es. 200), chiavi tipizzate obbligatorie; chiave malformata → `400`; chiave inesistente nell'indice per quel medium → `400` con il nome della chiave; duplicati (stessa identità canonica) → `400`.
  - `id` del catalogo: stabile e leggibile (es. `creazione_<nanoid>`), restituito e riutilizzabile in `cataloghi/attiva`, `configurazione/anteprima`, `riga.aggiungi`? no — il catalogo manuale **non** è una riga della cura.
- `GET /api/agent/v1/cataloghi-manuali?profileId=` — elenco (id, nome, tipo, titoli, attivo).
- `PATCH /api/agent/v1/cataloghi-manuali/:id` — `{ nome?, titoli?, tipo? }` (stesse validazioni sugli id).
- `DELETE /api/agent/v1/cataloghi-manuali/:id` — rimuove la creazione (e la disattiva).
**Comportamento richiesto**:
- La creazione compare in Esplora nel gruppo `creazioni` ed è attivabile con `/api/profilo/cataloghi/attiva` come oggi; il manifest Stremio la serve come catalogo `movie`/`series` con i soli titoli scelti (ordine preservato), senza passare dal motore.
- `POST /api/configurazione/anteprima` con l'`id` del catalogo deve restituire le card dei titoli scelti.
- Compatibile con i tipi di profilo (le regole di servibilità di Esplora valgono come per le altre creazioni).
- Documentazione in `docs/CURA_AND_AGENT_API.md` con esempi di id tipizzati e test (creazione, modifica, errore su id nudo/ambiguo, titolo inesistente, attivazione + manifest).

---

## 3. Dedup tra righe + metriche per riga nella compilazione

**Problema osservato**: due righe del motore (**anime**) condividono 3 titoli (*Angels of Death*, *Shiki*, *From the New World*); nelle righe create a mano la sovrapposizione è ancora maggiore. Non esiste modo di dire «non ripetere titoli già presenti in una riga precedente» né di vedere l'entità della sovrapposizione.

**Richiesta**:
1. Opzione di compilazione/cura (es. `opzioni: { dedupRighe: true }` o una policy di default): un titolo appare **una sola volta** nella home, nella riga più prioritaria (ordine dichiarato), senza buchi.
2. Nella risposta di `POST /compile` (e `POST /istantanee/:id/attiva`? almeno compile): per ogni riga `metriche: { titoli, giaVisti, duplicatiConRighePrecedenti, punteggioMin, punteggioMax }`, più un riepilogo globale (`duplicatiRimossi: n`).
3. Test: titolo presente in due righe → compare solo nella prima con `dedupRighe: true`; metriche coerenti.

---

## 4. Modificare i semi di una riga del motore

**Problema osservato**: `riga.semi` funziona solo sulle righe dell'agente. Per correggere la sovrapposizione tra due righe motore l'unica strada è stata `riga.separa` o fonderle.

**Richiesta**: un'operazione di cura che modifichi i semi di una riga del motore: aggiungere/togliere semi `semiChiavi` tipizzate (es. `riga.semiMotore { rowId, aggiungi?: [...], togli?: [...] }`) con le stesse validazioni (1..20 semi, una riga non resta senza semi, seme inesistente/duplicato → 400), applicata alla compilazione successiva (la riga resta «del motore», con il nuovo set di semi). Documentazione + test.

---

## 5. Duplica profilo / eredita semi da un altro profilo

**Problema osservato**: i profili nuovi partono con 0 semi; l'agente ha dovuto copiare a mano ~40 semi di curiosità in due cure. Niente `duplica`.

**Richiesta**: `POST /api/profilo/profili/:id/duplica` (o `/api/agent/v1/...`) con body `{ nome, ereditaSemiDa?: profileId }`: crea un profilo nuovo (tipo `generale` salvo richiesta) e, se `ereditaSemiDa` è indicato, copia nel nuovo profilo i **semi** (i segnali/watchlist del profilo sorgente, senza toccare il sorgente né copiare cura/istantanee). Errori chiari se il sorgente non esiste o il nome è duplicato. Documentare cosa viene copiato (solo segnali? anche watchlist?) e i test.

---

## 6. Unicità dei segnali per medium (`WatchHistory`)

**Problema**: l'indice unico è `{ owner, context, tmdbId }` **senza `type`**: film e serie con lo stesso `tmdbId` non possono coesistere in cronologia. Dopo il fix dei medium tipizzati il rischio è concreto (un `tv:1420` e un `movie:1420` nello stesso profilo).

**Richiesta**: indice unico `{ owner, context, tmdbId, type }` con migration (+ verifica che i documenti esistenti non violino l'indice e che `seeds`/`rows` leggano correttamente la coppia), e test.

---

## 7. Segnali: `tmdbId` numerico ambiguo → 400 dichiarato

**Problema osservato**: `POST /api/agent/v1/signals` con `tmdbId: 1420` numerico ha scelto `movie` e scritto il «piaciuto» su *Breakfast on Pluto* invece che su *New Girl* (il client ora manda sempre `tv:1420`/`movie:<id>` o `medium`).

**Richiesta**: se `tmdbId` è un numero nudo e l'id esiste **sia** come film sia come serie → `400 richiesta_non_valida` con messaggio «id ambiguo: usa `tv:<id>` o `movie:<id>`» (o campo `medium`). Un id non ambiguo continua a funzionare. Stessa regola per `DELETE /signals`. (Hardening: dopo il fix del client nessun chiamante legittimo manda numeri ambigui.)

---

## 8. Minori (se il tempo lo permette)

- **`POST /api/configurazione/anteprima`**: con `id` sconosciuto o `type` incoerente (id di riga `series` senza `type: "series"`) risponde oggi `total: 0` silenziosamente → `400`/`404` esplicito con messaggio.
- **Tipo profilo via PATCH** (`/api/profilo/profili/:id { tipo }`): confermare che funziona anche sul profilo attivo e che l'eliminazione delle istantanee sia quella documentata (lo stiamo per usare da un agente).
- **`POST /api/agent/v1/compile`**: aggiungere `metriche` (§3) anche alle istantanee recenti in `GET /istantanee`.

---

## Come si verifica (generale)
- `npx jest` (le solite 3 suite rosse preesistenti) e `py -m pytest services/graph/tests -q` (7 rossi preesistenti).
- Per ogni punto: curl concreti nella sezione o nei test, criteri di accettazione verificati a mano su db di prova + una verifica viva su produzione dopo il deploy (come per l'handoff medium).
