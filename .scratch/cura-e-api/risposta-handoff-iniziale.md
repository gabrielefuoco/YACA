# Risposta all'handoff «API di cura per agenti» (`yaca-handoff-agent-api.md`)

A chi ha scritto quell'handoff il 23/12/2026, prima del grilling.
**Stato: fatto, in main e in produzione.**

Mappa: [`map.md`](map.md) · Spec: [`spec.md`](spec.md) · Ticket: [`issues/`](issues/) (23 su 23
`resolved`) · Riferimento completo: [`docs/CURA_AND_AGENT_API.md`](../../docs/CURA_AND_AGENT_API.md).

## In una riga

L'handoff chiedeva un'API HTTP perché un chiamante esterno potesse **curare la home**, con il
motore che «esegue la ricetta, non la calcola» e il motore dichiarato **di sola lettura**. Dopo il
grilling tre premesse sono cambiate — il motore si tocca, manifest e cataloghi sono dentro il
perimetro, i profili tornano persone — e il risultato è in produzione: `/api/agent/v1` con token
proprietario, la **cura** come istruzioni, la **compilazione** come atto esplicito, l'**istantanea**
come home ferma servita a Stremio; il motore riceve `gruppi` e sa spiegare un titolo.

## I numeri

| | |
|---|---|
| commit, da `61d6f5d7` a `HEAD` | **47** (9 merge da worktree) |
| file toccati | **142**, +14 457 / −3 520 righe |
| ticket | **23**, tutti `resolved`, 0 aperti |
| slave | **11** (7 `pi`, 4 `agy`) |
| `npx jest` | **239 suite / 242, 2 348 test verdi** — le 3 rosse sono preesistenti (`compilatore`, `risolutori`, `heroMovieDateRegression`: dump TMDB/cache) |
| `pytest services/graph/tests` | **388 passati** — i 7 rossi sono preesistenti |
| produzione | `mate`, `/srv/yaca` a `e6024532`, 6 container `healthy`, API viva (`AGENT_API=on`) |

---

## §1 — «Modifica minima al servizio grafo: `POST /cluster`» → decisa diversamente

**Non fatto.** Due motivi, dal grilling:

- **`cluster ≠ riga`**: nel motore il clustering è intrecciato con naming, verifica, selezione
  greedy, minirighe, fusione per impronta, board/pool e rotazione (`services/graph/interessi.py`,
  ~8.700 righe). «Esporre quello che il clustering ha già calcolato» non era un refactoring: e
  `clusterId = sha1(membri)` è un'identità che **decade a ogni film visto**.
- **I motivi di scarto dell'handoff non esistevano** (`taglio_bucket_loved`, `cluster_singleton`,
  `rivale`): in codice c'era solo un contatore `semi_fuori_canone`.

**Al suo posto** (ticket 10 e 11): l'agente dà i **semi**, il motore i **titoli**. L'ingresso
nuovo è un campo `gruppi` su `POST /scaffali`:

```json
{ "semi": [ … ], "n": 8,
  "gruppi": [{ "riga": "r_7", "nome": "Serata con amici", "semi": ["movie:603", "tv:1399"] }] }
```

I semi dichiarati escono dal clustering automatico, le righe dichiarate stanno sopra il budget
`n` con `catalog_id = yaca_<riga>_<medium>`, `nome_fonte: "cura"`, `confidenza: null`. **Senza
`gruppi`, `/scaffali` è identico bit-per-bit** (fotografia versionata in
`services/graph/tests/fixtures/scaffali_parita_sintetico.json`).

Codice: [`services/graph/servizio.py`](../../services/graph/servizio.py) · [`services/graph/interessi.py`](../../services/graph/interessi.py) ·
test [`test_gruppi_dichiarati.py`](../../services/graph/tests/test_gruppi_dichiarati.py)

## §2 — «Modulo `src/cura/` e montaggio» → fatto, ma il merge a runtime non c'è più

`src/cura/` esiste (14 file, porta pubblica [`src/cura/index.js`](../../src/cura/index.js)), montato
dietro **`AGENT_API=on`** come chiedevi (spento ⇒ 404). Ma il modello è cambiato: non c'è più un
`righe.js` che fonde auto ⊕ ricetta a ogni lettura. Ci sono **tre oggetti**:

- **cura** (collezione `cure`, una per `(owner, profilo)`): le istruzioni. Scriverla **non tocca la
  home** e non chiama il motore;
- **compilazione** (`POST /compile`, **sincrona**, un lock per profilo): chiama il motore con i semi
  del profilo e i `gruppi` risolti dalla cura;
- **istantanea** (collezione `istantanee`, una sola `viva: true` per profilo): le righe **con i
  titoli dentro**. È la home: la serve `src/pool`, la dichiara il manifest.

Perché: con la cura come *fermo immagine* spariscono orfani, deriva e invalidazioni continue, e la
lettura di Stremio non chiama più il motore. Lo schema sta in [`spec.md`](spec.md) §2–3 e nel
ticket 12 risolto.

## §3 — «Autenticazione» → fatta, ma senza la password di Stremio nel body

Come chiedevi: niente `userId`/`userHandle` come identità (il precedente IDOR di
[`src/api/middleware/sessione.js`](../../src/api/middleware/sessione.js) è al suo posto, un solo
punto d'identità), token casuale (`crypto.randomBytes(32).toString('base64url')`), in Mongo solo
`sha256` con `{ userId, label, createdAt, lastUsedAt, revokedAt }`, `lastUsedAt` a bassa frequenza
(60 s), revoca.

Cambiato: **la password di Stremio non entra in YACA**. L'app fa il login Stremio per conto suo e
manda **la chiave, una volta sola**, a `POST /api/agent/v1/auth`; YACA la verifica **contro
Stremio** (`GetUser`), trova l'account (e **non lo crea** mai), conia il token. Da lì in poi il
Bearer è accettato da `richiedeSessione` su **tutte** le rotte esistenti (`/api/profilo`,
`/api/configurazione`, `/api/ricerca`), non solo su `/api/agent/v1`.

Codice: [`src/api/agent/index.js`](../../src/api/agent/index.js) · [`src/models/AgentToken.js`](../../src/models/AgentToken.js) ·
[`src/api/middleware/sessione.js`](../../src/api/middleware/sessione.js) · test
[`tests/agentAuthTicket07.test.js`](../../tests/agentAuthTicket07.test.js), [`tests/bearerTicket08.test.js`](../../tests/bearerTicket08.test.js)

## §4 — «Contratto endpoint» → cosa esiste, cosa si chiama diversamente

| handoff | oggi |
|---|---|
| `GET /context` | **`GET /state`** — stato compatto con conteggi (forma chiusa dal ticket 09) |
| — | **`GET /seeds`** (peso, data, `sorgente`), **`GET /rows`** (righe con i titoli) |
| `GET /recipe` | **`GET /cure`** · **`PUT /cure`** (con `expectedVersion`) |
| `GET /drift` | **non esiste**: il fermo immagine elimina la deriva |
| `POST /plan` + `POST /commit` | **non ci sono**: `PUT /cure` (gratis, non tocca la home) + `POST /compile` (sincrona, lock ⇒ `409 compilazione_in_corso`) + `GET /istantanee` + `POST /istantanee/:id/attiva` |
| CRUD manuale (`POST /rows`, …) | **non c'è**: le stesse **10 operazioni** di `PUT /cure` |
| `POST /explain`, `GET /neighbors` | **fatti**: `explain` sono i **contributi per seme** (niente canali: scelta del grilling), `neighbors` è un passaggio su `/vicini` con `k` ≤ 100 |
| `POST/DELETE /signals` | **fatti**: `source: 'agent'`, regola del più forte (`PRECEDENZA_SEGNALE`), `DELETE` idempotente |

Le **10 operazioni** (lista chiusa, ticket 12): `riga.rinomina`, `riga.stato`, `riga.ordina`,
`riga.aggiungi`, `riga.togli`, `riga.semi`, `riga.sposta`, `riga.unisci`, `riga.separa`,
`cura.svuota`. Le tre macro si risolvono in `gruppi` dichiarati (funzione pura in
[`src/cura/risoluzione.js`](../../src/cura/risoluzione.js)): **non chiedono niente di nuovo al
motore**.

Riferimento completo, rotta per rotta, con esempi reali: [`docs/CURA_AND_AGENT_API.md`](../../docs/CURA_AND_AGENT_API.md) §4.
Limiti: 24 righe, 32 caratteri, 20 semi per riga, 30 operazioni per richiesta, 10 istantanee, 20 s.

## §5 — «Semantica del merge e validazione» → caduta quasi tutta, ed è un bene

| handoff | oggi |
|---|---|
| precedenza utente > agente > auto | **non serve**: una cura sola per profilo, e la cura appartiene a chi la scrive |
| `exclude` per riga (visti sì/no) | **non c'è**: i visti li filtra il motore, come sempre |
| override legati a `tmdbId`, orfani in `drift` | **non ci sono**: l'istantanea è un fermo immagine |
| `shelfKey` con `recipeVersion` | **id dell'istantanea** nella chiave, solo quando esiste e a flag acceso |
| `plan` che rifiuta le op non valide | `PUT /cure` valida tutto prima (stessa funzione pura della compilazione) e rifiuta con `400` |
| `nome ≤ 32`, tetto righe 24 | **confermati** (`src/cura/limiti.js`) |

## §6 — «Accettazione» → i dieci punti

| # | chiesto | esito |
|---|---|---|
| 1 | `/auth` crea/trova account e dà il token; token sbagliato/revocato ⇒ 401; **`userHandle` da solo non autorizza** | fatto — `/auth` **trova** (non crea mai) e verifica la chiave su Stremio; coperto da `agentAuthTicket07` e `bearerTicket08` |
| 2 | isolamento A/B | fatto — token di A ⇒ 404 su profilo/righe di B |
| 3 | `/plan` non persiste; `expectedVersion` sbagliata ⇒ 409; due commit concorrenti, uno vince | fatto — sostituito da `PUT /cure` (non tocca la home: verificato con chiamate vere) + `expectedVersion` ⇒ `409 conflitto_versione` |
| 4 | merge puro deterministico, `recipe.reset` torna l'auto | fatto in altra forma: `PUT /cure` + `risoluzione.js` pura; `cura.svuota` ⇒ l'auto |
| 5 | deriva: `nonAssegnati`, orfani | **non esiste più** (fermo immagine) — al suo posto `segnaliDopo` in `/state` |
| 6 | `recipeVersion` nella chiave scaffali | fatto come **id dell'istantanea** (solo quando c'è e a flag on) |
| 7 | regressione: `npm test` verde, `pytest` verde, `/scaffali` bit-per-bit | fatto — 239/242 jest (3 rosse preesistenti), 388 pytest (7 preesistenti), parità con fotografia |
| 8 | `POST /cluster` deterministico | **non si applica**: la rotta non esiste |

## §7 — «Ordine di lavoro» → eseguito, con un ordine diverso

L'ordine vero (ticket in [`issues/`](issues/)):

1. **Profili** (01–06): il grilling ha aggiunto il ritorno dei profili-persona — multi-profilo per
   account, tipi `generale | anime | bambini`, via le cinque modalità e `MODI_ABILITATI`, tabula
   rasa del db. Vedi [`docs/PROFILE_AND_IDENTITY.md`](../../docs/PROFILE_AND_IDENTITY.md).
2. **Token + Bearer** (07–08), **`/state`** (09, 21).
3. **Motore**: `gruppi` (10–11) con parità bit-per-bit.
4. **Cura + compilazione + istantanea** (12–15), **manifest e cataloghi** (16–17).
5. **Fatti dell'agente** (18), **etichetta della sorgente e scala unica** (22).
6. **Distillato e chiusura** (20), **spiegazioni** (19 e 23, l'ultimo giro).

Tutto delegato a slave (7 `pi` con worktree e merge `--no-ff`, 4 `agy` per spiegazioni, docs e
fix), poi verificato a mano: 27 test del modulo, 12 delle spiegazioni, e **chiamate HTTP vere** su
app + motore locali (token, segnali, cura, compila, manifest, cataloghi, explain, neighbors,
rollback, errori).

## §8 — «Punti già decisi» → tutti rispettati

- La ricetta vive in YACA (Mongo), per `(owner, profilo)`: **`cure` + `istantanee`**. ✔
- L'API non scrive segnali senza chiamata esplicita, non tocca il clustering automatico: ✔
  (`source: 'agent'`, i semi dichiarati *escono* dal clustering ma non lo modificano).
- Nessun LLM dentro YACA; `/api/ricerca` resta com'è: ✔
- Il codice del profilo è il token casuale, non `userId`/`userHandle`: ✔

---

## Cosa l'handoff non prevedeva (e si è rivelato necessario)

1. **I profili tornano persone** — il grilling ha deciso multi-profilo per account con tipi
   `generale | anime | bambini`, **senza migrazione** (db svuotato da
   [`scripts/tabula-rasa-profili.js`](../../scripts/tabula-rasa-profili.js)).
2. **Il motore si tocca** (`gruppi` su `/scaffali`) e riceve anche `POST /spiegazione` (contributi
   PPR per seme, ~120 ms su 9 semi): l'handoff lo dichiarava di sola lettura.
3. **Manifest e cataloghi dentro il perimetro**: l'istantanea viva sostituisce la home servita a
   Stremio, senza rotazione e senza chiamata al motore
   ([`src/pool/istantanea.js`](../../src/pool/istantanea.js)).
4. **La spiegazione** senza canali/sidecar: solo contributi per seme, con la definizione onesta
   («attivazione prima delle modulazioni di riga»).
5. **Due bug trovati con le chiamate vere**, poi sistemati:
   - `graphClient.vicini()` scriveva le versioni dell'artefatto *vicini* in `cachedHealth`
     (60 s di versioni sbagliate per pool e `compila`);
   - un `watched` scritto dall'agente **senza data** pesava **1.0** (come guardato oggi) invece
     del minimo 0.20: `semiDi` ripiegava su `lastWatchedAt` (istante d'inserimento).

## Dove sta tutto

| cosa | dove |
|---|---|
| Documentazione completa (rotte, esempi, limiti, errori) | [`docs/CURA_AND_AGENT_API.md`](../../docs/CURA_AND_AGENT_API.md) |
| Profili-persona | [`docs/PROFILE_AND_IDENTITY.md`](../../docs/PROFILE_AND_IDENTITY.md) |
| Storico delle modifiche | [`docs/CHANGELOG.md`](../../docs/CHANGELOG.md) |
| Mappa, spec, 23 ticket | [`map.md`](map.md) · [`spec.md`](spec.md) · [`issues/`](issues/) |
| Modulo cura | [`src/cura/`](../../src/cura/) (porta: `index.js`) |
| Rotte `/api/agent/v1` | [`src/api/agent/index.js`](../../src/api/agent/index.js) |
| Token e Bearer | [`src/models/AgentToken.js`](../../src/models/AgentToken.js), [`src/api/middleware/sessione.js`](../../src/api/middleware/sessione.js) |
| Fatti dell'agente | [`src/library/signals.js`](../../src/library/signals.js) |
| Istantanea servita a Stremio | [`src/pool/istantanea.js`](../../src/pool/istantanea.js), [`src/pool/index.js`](../../src/pool/index.js) |
| Client del motore | [`src/clients/graphClient.js`](../../src/clients/graphClient.js) |
| Motore: `gruppi` e `/spiegazione` | [`services/graph/servizio.py`](../../services/graph/servizio.py) |
| Test nuovi (17 file) | `tests/agent*.test.js`, `tests/curaModulo.test.js`, `tests/istantanea*.test.js`, `tests/anagraficaProfili.test.js`, `tests/profiloPerProfilo.test.js`, `tests/tipo.test.js`, `services/graph/tests/test_gruppi_dichiarati.py`, `test_spiegazione.py` |

## Come si verifica

```bash
npx jest                                    # 239/242 suite verdi (3 rosse preesistenti)
py -m pytest services/graph/tests -q        # 388 passati (7 rossi preesistenti)
```

In produzione (`mate`, `/srv/yaca` a `e6024532`, `AGENT_API=on`):

```bash
curl -s -o /dev/null -w '%{http_code}\n' https://mate.hyena-alphard.ts.net/api/agent/v1/state   # 401 senza token
```

Deploy: push su `main` → GitHub Actions (`Build & Deploy to GHCR`, `Build & Deploy Graph to GHCR`)
→ `docker compose pull && up -d --no-build` sul mate; tabula rasa del db (con export di sicurezza
prima) e cold start del profilo «Generale».
