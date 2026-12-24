# Handoff YACA: `medium` esplicito su semi, righe e cure

> **Stato**: specifica operativa per gli agenti che lavorano nel repository YACA.
> **Perimetro**: solo YACA (`src/cura/`, `src/library/`, `src/api/agent/`, `src/stremio/`,
> `src/indice/`, `services/graph/`, `docs/CURA_AND_AGENT_API.md`). Nessun LLM in YACA.
> Nessuna modifica richiesta al contratto di `POST /scaffali` senza `gruppi`.
> **Origine**: test utente del 24/12/2026 su un profilo reale con semi film e serie mescolati
> (sezione 1) e handoff precedente
> [`.scratch/yaca-film/handoff-compile-cataloghi-attivi.md`](../yaca-film/handoff-compile-cataloghi-attivi.md).

---

## 1. Obiettivo e caso reale

**In una riga**: oggi l'API dell'agente perde il *medium* dei semi (`movie` / `series`), quindi
un seme serie e un seme film con lo stesso `tmdbId` sono indistinguibili su `/seeds`, su `/rows`
e nelle operazioni della cura; serve esporre `medium` su `/seeds`, `semiChiavi` su `/rows` e
accettare semi tipizzati (`tv:1420`, `movie:603`) nelle operazioni della cura.

**Il caso reale** (TMDB condivide gli id numerici fra film e serie):

| `tmdbId` | come **film** | come **serie** |
|---|---|---|
| `1420` | *Breakfast on Pluto* | *New Girl* |
| `295778` | *WWE: The Best of Raw & Smackdown 2011* | *Scrubs* |

Nel test utente del 24/12/2026 il `tmdbId: 1420` di un segnale su una **serie** è stato risolto
come il **film** *Breakfast on Pluto*, e `324502` come un film invece della serie — perché i
semi arrivavano senza `medium` e il cliente doveva indovinare. Lo stesso rischio esiste dentro
YACA, in tre punti verificati nel codice:

- `src/cura/semi.js:26-99` (`raccoltaSemi`): i semi dei due medium sono fusi in una mappa
  indicizzata dal **solo `tmdbId`** (`uniti.set(String(tmdbId), …)`), e nel ramo di fusione
  (`:84-95`) `medium` resta quello del **primo** medio letto (`'movie'`), anche quando il
  segnale più forte è di una serie;
- `src/cura/letture.js:166-172` (`GET /seeds`): l'oggetto `semi[]` restituito non contiene
  `medium` (né la chiave tipizzata);
- `src/cura/istantanea.js:123-137` (`rigaPubblica`): `semiChiavi` è salvato nell'istantanea
  (`istantanea.js:72-75,91`) ma **non** viene pubblicato da `/rows`.

---

## 2. Seeds con `medium` — `GET /api/agent/v1/seeds`

### 2.1 Forma attesa (retrocompatibile: solo campi aggiunti)

```json
{
  "versioni": { "artefatto": "a1b2c3d4", "ricetta": "e5f60718", "istantanea": "ist_9z8y7x" },
  "semi": [
    {
      "tmdbId": 1420,
      "medium": "series",
      "chiave": "tv:1420",
      "titolo": "New Girl",
      "tipo": "loved",
      "sorgente": "agent",
      "peso": 4,
      "at": "2026-12-20T18:30:00.000Z"
    }
  ]
}
```

| Campo | Tipo | Regola |
|---|---|---|
| `semi[].medium` | `"movie"` \| `"series"` | **nuovo, sempre presente**. Deriva dal tipo del documento di cronologia che ha prodotto il segnale vincente: `WatchHistory.type` (`src/library/models/WatchHistory.js:19`, enum `movie\|tv`) normalizzato con `toSeedMediaType` (`src/library/seeds.js:25-27`: `tv`/`series`/`anime` → `series`; tutto il resto → `movie`). |
| `semi[].chiave` | `"movie:<id>"` \| `"tv:<id>"` | **nuovo, sempre presente**, coerente con `medium` (`chiaveDaMedium`, `src/cura/semi.js:115-118`). È la stessa chiave usata da `semiChiavi` su `/rows`, da `gruppi.semi` verso il motore e dalle operazioni della cura tipizzate (§4). |
| Altri campi | invariati | `tmdbId`, `titolo`, `tipo`, `sorgente`, `peso`, `at` come oggi (docs §4.4). |

**Ordinamento**: invariato (forza del segnale `PRECEDENZA_SEGNALE`, poi `peso`, poi `at`
decrescenti; `src/cura/letture.js:151-155`).

### 2.2 Da dove viene il `medium` (punto esatto da correggere)

- `src/library/seeds.js:384`: `semiDi` filtra i documenti per `toSeedMediaType(doc.type) === targetType`.
  Chiamato due volte in `raccoltaSemi` (`src/cura/semi.js:30`, ciclo `for (const medium of ['movie','series'])`),
  quindi **il medium di ogni seme è noto al chiamante** ma non viene salvato nella voce fusa.
- Correzione minima: nel ramo di fusione `src/cura/semi.js:84-95`, aggiornare anche il medium
  vincente (`medium: vinceIlNuovo ? medium : esistente.medium`) e aggiungere `chiave` alla voce;
  in `leggiSemi` (`src/cura/letture.js:156-172`) pubblicare `medium` e `chiave`.
- `titolo` continua a leggersi da `indice.getById(voce.tmdbId, voce.medium === 'series' ? 'tv' : 'movie')`
  (`letture.js:160`), che già usa il medium della voce.

### 2.3 Casi limite (decisioni esplicite)

1. **Stesso `tmdbId` presente come film e come serie nello stesso profilo.**
   - `WatchHistory` ha indice unico `{ owner, context, tmdbId }` senza `type`
     (`src/library/models/WatchHistory.js:29`) e `semiDi` filtra per `doc.type`: **un solo
     documento per `tmdbId` per profilo**.
   - Conseguenza: `/seeds` restituisce **una sola** voce per `tmdbId` (come oggi: `raccoltaSemi`
     fonde per id numerico). `medium` e `chiave` devono essere quelli del **segnale vincente**
     (tipo più forte, poi `peso`, poi `at`), mai quelli del primo medio letto.
   - Non inventare una seconda voce per lo stesso `tmdbId`: cambierebbe i conteggi di `/state`
     (`conteggiSemi`, `src/cura/semi.js:102-113`). La convivenza vera dei due medium nella
     cronologia è la nota aperta §5.4 (richiede migrazione dell'indice).
2. **Documento di cronologia senza `type` (legacy/manuale).** `toSeedMediaType(undefined)` →
   `'movie'` (`src/library/seeds.js:25-27`): **stesso ripiego di oggi**, dichiarato. Non si
   indovina il medium dall'indice (l'indice può avere *entrambi* i titoli con lo stesso id).
3. **`WatchHistory.type: 'series'` o `'anime'`** (valori legacy): normalizzati a `series`
   (`toSeedMediaType`), `chiave: "tv:<id>"`.
4. **Segnale con `tipo: 'library'` (watchlist) o `'negative'`**: la voce resta come oggi; `medium`
   segue la stessa regola. (`negative` non entra in `conteggiSemi`, `semi.js:102-113`.)
5. **Seme senza titolo nell'indice** (`titolo: null`): `medium` e `chiave` restano quelli della
   cronologia; non si degrada a `null`.

### 2.4 Criteri di accettazione (§2)

- [ ] `GET /api/agent/v1/seeds` include `medium` e `chiave` su **ogni** voce di `semi`.
- [ ] `chiave` è sempre `movie:<tmdbId>` se `medium === "movie"`, `tv:<tmdbId>` se `medium === "series"`.
- [ ] Con lo stesso `tmdbId` presente in cronologia come film e come serie (due profili di prova o
      mock di `library.semiDi`), vince il segnale più forte e `medium`/`chiave` sono i suoi.
- [ ] Nessun campo preesistente cambia nome, tipo o ordinamento.
- [ ] `docs/CURA_AND_AGENT_API.md` §4.4 aggiornato (tabella + esempio JSON).

---

## 3. Rows con `semiChiavi` — `GET /api/agent/v1/rows`

### 3.1 Forma attesa (retrocompatibile: solo campo aggiunto)

```json
{
  "versioni": { "artefatto": "a1b2c3d4", "ricetta": "e5f60718", "istantanea": "ist_9z8y7x" },
  "righe": [
    {
      "rowId": "r_7",
      "catalog_id": "yaca_r_7_movie",
      "nome": "Serata con amici",
      "ordine": 1,
      "origine": "agente",
      "stato": "accesa",
      "medium": "movie",
      "semi": [1420, 603],
      "semiChiavi": ["tv:1420", "movie:603"],
      "titoli": [
        { "key": "movie:863", "tmdbId": 863, "medium": "movie", "punteggio": 0.019593, "anime": false }
      ]
    }
  ]
}
```

| Campo | Tipo | Regola |
|---|---|---|
| `righe[].semi` | number[] | invariato: soli `tmdbId` |
| `righe[].semiChiavi` | string[] | **nuovo, sempre presente**: stesse lunghezza e ordine di `semi`; ogni voce `movie:<id>` \| `tv:<id>` |
| `righe[].titoli[].key` | string | **già tipizzata come oggi** (il motore la restituisce in `movie:`/`tv:`; `services/graph/servizio.py:992-996`) — non si tocca |

### 3.2 Stato del codice

- Le chiavi **esistono già** in ogni istantanea: `costruisciRighe` calcola `semiChiavi`
  (`src/cura/istantanea.js:72-75`) e le salva nella riga (`:91`), sia per le righe della cura
  (`semi: [...gruppo.semi.values()]`, `semiTmdb: [...riga.semi.keys()]`, `src/cura/risoluzione.js:296-302`)
  sia per le righe del motore (`chiaviDaShelf`, `istantanea.js:29-48`).
- L'unico punto che le nasconde è `rigaPubblica` (`src/cura/istantanea.js:123-137`, commento
  «senza il campo interno delle chiavi di canone»): aggiungere
  `semiChiavi: Array.isArray(riga.semiChiavi) ? riga.semiChiavi : []`.
  Il campo compare così anche nelle risposte di `POST /compile` e `POST /istantanee/:id/attiva`
  (stessa `rigaPubblica`, `src/cura/compila.js:293,372`).
- `semiChiavi` e `semi` sono allineati per costruzione: in `risolviCura` la mappa `riga.semi`
  ha chiavi = tmdbId numerici e valori = chiavi canoniche, e `semi`/`semiChiavi` derivano
  dalla stessa mappa nello stesso ordine di inserzione (`risoluzione.js:296-302`).

### 3.3 Casi limite

1. **Istantanea vecchia senza `semiChiavi`** in `righe[]` (documento scritto prima del campo):
   ripiego **dichiarato** `chiaveDaMedium(riga.medium, tmdbId)` per ciascun `semi`, la stessa
   regola usata oggi da `mappaSemiDaRighe` (`src/cura/semi.js:208`) e da `rigaBaseDaSnapshot`
   (`src/cura/risoluzione.js:39`). È esatto per le righe mono-medium; per una riga della cura
   mista film+serie ricompilare (`POST /compile`) rigenera `semiChiavi` esatte.
2. **Riga del motore con `semi_membri` senza `medium`**: il motore lo manda sempre
   (`services/graph/servizio.py:983-990`, default `"movie"`), e `chiaviDaShelf` ripiega sul
   `medium` dello scaffale (`istantanea.js:43-44`); nessun cambiamento.
3. **Righe `half-empty` / senza titoli**: non entrano nell'istantanea (`istantanea.js:50-60`),
   quindi non compaiono in `/rows`; nessun caso nuovo.
4. **`GET /api/agent/v1/istantanee`**: elenca solo conteggi (`compila.js:311-322`); non serve
   esporre lì `semiChiavi` (resta invariato).

### 3.4 Criteri di accettazione (§3)

- [ ] `GET /api/agent/v1/rows` espone `semiChiavi` su ogni riga, con `semiChiavi.length === semi.length`
      e `tmdbIdDaChiave(semiChiavi[i]) === semi[i]` per ogni `i`.
- [ ] Una riga della cura con seme film e seme serie (es. `[603, 1420]` con chiavi
      `["movie:603", "tv:1420"]`) restituisce le due chiavi nell'ordine esatto di `semi`.
- [ ] `titoli[].key` resta tipizzata come prima (`movie:…`/`tv:…`).
- [ ] `docs/CURA_AND_AGENT_API.md` §4.5 aggiornato (tabella + esempio JSON; togliere «senza il
      campo interno `semiChiavi`»).

---

## 4. Operazioni della cura con semi tipizzati — `PUT /api/agent/v1/cure`

### 4.1 Forme accettate

In tutti i campi che oggi portano un seme — `riga.aggiungi.semi[]`, `riga.semi.aggiungi[]`,
`riga.semi.togli[]`, `riga.separa.semi[]`, `riga.sposta.seme` — sono ammessi:

| Forma | Esempio | Semantica |
|---|---|---|
| numero intero (o stringa di cifre) | `1420`, `"1420"` | **retrocompatibile**: risolto come oggi, ma con la precedenza dichiarata in §4.3 |
| chiave tipizzata | `"tv:1420"`, `"movie:603"` | **autoritativa**: il medium è quello scritto, niente ripieghi |

Forma canonica della chiave: `movie:<id>` \| `tv:<id>`, `<id>` cifre decimali; le serie usano
`tv:` (non `series:`), come il canone del motore (`services/graph/servizio.py:491-494`).

Esempio tipizzato:

```json
{
  "expectedVersion": 4,
  "operazioni": [
    { "op": "riga.aggiungi", "rowId": "r_newgirl01", "nome": "Serie comfort", "semi": ["tv:1420", "tv:295778"] },
    { "op": "riga.separa", "rowId": "r_newgirl01", "nome": "Scrubs", "semi": ["tv:295778"] },
    { "op": "riga.semi", "rowId": "r_newgirl01", "aggiungi": ["movie:603"] }
  ]
}
```

La stessa forma tipizzata vale per `riga.sposta`, es.
`{ "op": "riga.sposta", "seme": "tv:1420", "da": "r_newgirl01", "a": "r_altra0001" }`
(`da` e `a` devono esistere nell'istantanea viva o essere righe aggiunte dalla stessa cura).

### 4.2 Cosa manca oggi nel codice (punti esatti)

1. `src/cura/operazioni.js:77-85` (`validaSeme`): accetta solo numero intero positivo o stringa
   di cifre; `"tv:1420"` oggi è `400 richiesta_non_valida`
   (`«Un seme deve essere un tmdbId intero positivo.»`).
2. `src/cura/operazioni.js:278-292` (`raccogliSemiDalleOperazioni`): fa `Number(s)` → per una
   chiave tipizzata produce `NaN`.
3. `src/cura/semi.js:161-196` (`risolviSemiDaIndice`): mappa indicizzata da `String(tmdbId)` e
   prova **prima `movie`** poi `tv` (`:182-189`): un `1420` numerico diventa `movie:1420` anche
   se in cronologia il 1420 è la serie *New Girl*.
4. `src/cura/risoluzione.js`: **tutte** le mappe dei semi sono indicizzate dal tmdbId numerico
   (`chiavePerSeme` `:25-30`; `rigaBaseDaSnapshot` `:32-49`; `riga.aggiungi` `:114-118`;
   `riga.semi` `:176-199`; `riga.sposta` `:201-219`; `riga.unisci` `:221-232`;
   `riga.separa` `:234-256`). Con chiavi numeriche `movie:1420` e `tv:1420` **collidono** nella
   stessa mappa: uno dei due semi sparisce silenziosamente.
5. `src/cura/semi.js:200-215` (`mappaSemiDaRighe`): indicizzata da `String(tmdbId)`, l'ultimo
   vince → stessa collisione.

### 4.3 Precedenza e risoluzione (regola unica, senza scelte silenziose)

Identità interna di un seme = **chiave canonica** (`movie:<id>` / `tv:<id>`), non il numero.
Tutte le mappe (`mappaSemi`, `riga.semi` in `risoluzione.js`) vanno ri-indicizzate sulla chiave
canonica; `semi` numerico si deriva con `tmdbIdDaChiave` (`src/cura/semi.js:124-129`).

Ordine di risoluzione di un seme **numerico** (invariato per forma, ma dichiarato):

1. **unico seme del profilo con quel `tmdbId`** fra le chiavi note del profilo
   (`mappaSemiDaRighe` + `raccoltaSemi`): si usa quella chiave. Così un `1420` numerico che in
   cronologia è la serie risolve `tv:1420`, non il film;
2. se il profilo ha **entrambe** `movie:<id>` e `tv:<id>` per quel numero:
   `400 richiesta_non_valida`, es.
   `«Seme ambiguo: 1420 è sia movie:1420 sia tv:1420; usa la chiave tipizzata (tv:1420).»`;
3. altrimenti (seme di curiosità non in cronologia): si interroga l'indice come oggi —
   `movie` prima, poi `tv` (`src/cura/semi.js:182-189`);
4. se non esiste in nessuno dei due medium: `400 richiesta_non_valida`
   (`«Seme sconosciuto: 1420 non esiste nell'indice.»`, messaggio attuale).

Per un seme **tipizzato**:

- si verifica **solo** il medium dichiarato: `movie:<id>` → `indice.getById(id, 'movie')`;
  `tv:<id>` → `indice.getById(id, 'tv')` (`src/indice/index.js:167-174`);
- se non esiste in quel medium: `400 richiesta_non_valida`, es.
  `«Seme sconosciuto: tv:1420 non esiste nell'indice come serie.»` — **non** si ripiega
  sull'altro medium e non si degrada a curiosità/`watched` in silenzio;
- se esiste ma non è nelle righe/nel profilo: per `riga.aggiungi`, `riga.semi`, `riga.separa` è
  ammesso come oggi (seme di curiosità, docs §6); per `riga.sposta` deve stare nella riga `da`
  (`src/cura/risoluzione.js:201-219`), altrimenti `400` dichiarato
  (`«Il seme tv:1420 non è nella riga di partenza <da>.»`).

**Duplicati**: il controllo è sulla chiave canonica. `["movie:1420", "tv:1420"]` sono **due**
semi distinti; `["tv:1420", 1420]` con il `1420` che risolve a `tv:1420` è un duplicato →
`400 richiesta_non_valida` (`«Il campo semi contiene il seme duplicato tv:1420.»`), niente
dedup silenzioso.

**`GET /cure` e `PUT /cure` restituiscono le operazioni nella forma inviata** (numeri restano
numeri, chiavi tipizzate restano stringhe `"tv:1420"`), così un cliente esistente continua a
leggere numeri e un cliente nuovo ritrova le proprie chiavi.

**`idSepara`** (`src/cura/risoluzione.js:52-57`): l'id `r_s<sha1(10)>` è memoria storica di una
cura già salvata (altre operazioni della stessa cura lo nominano). Regola:
- operazioni con **soli semi numerici**: si conserva la formula attuale (hash dei tmdbId
  ordinati) → nessun `r_s…` esistente cambia;
- operazioni che contengono **almeno un seme tipizzato**: hash sulle chiavi canoniche ordinate,
  con prefisso di versione (es. `v2|…`) per non collidere con gli id legacy.
  Se un id così calcolato esiste già: `400 richiesta_non_valida` come oggi (`:245-248`).

### 4.4 Lato motore: già tipizzato, verificato

- `POST /scaffali` riceve `semi` con `key` tipizzata e `medium` (`semiPerMotore`,
  `src/cura/semi.js:133-152`; il motore accetta `medium: "movie"|"series"` e normalizza
  `tv`→`series`, `services/graph/servizio.py:797-830`).
- `gruppi.semi` sono **già** chiavi canoniche: `risolviCura` produce
  `gruppi[].semi: [...riga.semi.values()]` (chiavi `movie:`/`tv:`, `risoluzione.js:296-302`) e
  `compila.js:222-227` li invia così; `valida_gruppi` esige chiavi canoniche presenti fra i
  `semi` della richiesta (`services/graph/servizio.py:130-205`). I semi di curiosità non visti
  vengono aggiunti al payload come `{ key, tmdbId, medium, plays: 1, tipo: 'watched' }`
  (`src/cura/compila.js:196-206`).
- **Nessuna modifica al contratto del motore**: con la ri-indicizzazione per chiave canonica di
  §4.3, `gruppi.semi` include correttamente sia `movie:1420` sia `tv:1420` e il motore li tratta
  come due semi distinti (chiavi diverse, `catalog_id` `yaca_<riga>_<medium>` diverso,
  `services/graph/servizio.py:5475-5479`).
- **Attenzione**: anche `semi_membri` del motore porta `medium` (`servizio.py:983-990`) e
  `chiaviDaShelf` lo usa (`istantanea.js:42-44`): nessuna modifica richiesta lato Python.

### 4.5 Casi limite (§4)

1. **`riga.aggiungi` con seme di curiosità tipizzato** (es. `tv:295778` mai visto): ammesso:
   esiste nell'indice come serie, viaggia con `key: "tv:295778"`, `medium: "series"`.
2. **`riga.sposta` con seme tipizzato non presente nella riga `da`**: `400 richiesta_non_valida`
   dichiarato (nessuno spostamento parziale).
3. **`riga.semi` che svuoterebbe la riga** (togliendo sia `movie:…` sia `tv:…`): `400` come oggi
   (`risoluzione.js:195-197`).
4. **Stesso seme in due righe dichiarate**: il controllo passa da `dove.has(chiave)` sulle
   chiavi canoniche (`risoluzione.js:306-315`); `movie:1420` e `tv:1420` in due righe diverse
   sono **due** semi, non un conflitto.
5. **Limite 20 semi per riga** (`LIMITI.SEMI_PER_RIGA_MAX`, `src/cura/risoluzione.js` e
   `operazioni.js:91-95`): conta le chiavi canoniche; invariato.
6. **Riga del motore**: `riga.semi` resta `400` («tocca solo righe dell'agente»,
   `risoluzione.js:176-180`); nessun cambiamento.
7. **Chiave malformata** (`tv:abc`, `series:1420`, `TV:1420`, `1420:tv`): `400 richiesta_non_valida`
   con messaggio esplicito sul formato atteso (`movie:<id>` o `tv:<id>`). Si accetta solo
   minuscolo.
8. **Cura salvata con soli numeri** (nessuna riscrittura): continua a risolversi; l'unico esito
   che può cambiare è il caso 1 di §4.3 (profilo con `tv:1420` e indice con anche `movie:1420`),
   che prima finiva sul film: è la correzione voluta, dichiarata nel changelog della PR.

### 4.6 Criteri di accettazione (§4)

- [ ] `PUT /api/agent/v1/cure` accetta `"tv:1420"` / `"movie:1420"` in `riga.aggiungi.semi`,
      `riga.semi.aggiungi/togli`, `riga.separa.semi`, `riga.sposta.seme`.
- [ ] I numeri continuano a funzionare; la precedenza è quella di §4.3 (profilo → ambiguità 400 →
      indice `movie` poi `tv` → 400 sconosciuto).
- [ ] Una cura con `movie:1420` **e** `tv:1420` nella stessa riga (o in due righe) si salva e si
      compila senza perdere nessuno dei due semi (`gruppi.semi` contiene entrambe le chiavi).
- [ ] Seme tipizzato inesistente in quel medium → `400 richiesta_non_valida` che nomina la chiave
      e il medium, senza ripiego sull'altro medium.
- [ ] Duplicato canonico → `400` dichiarato; mai dedup silenzioso.
- [ ] `GET /cure` restituisce le operazioni nella forma inviata; `r_s…` legacy invariato.
- [ ] `docs/CURA_AND_AGENT_API.md` §6 (tabella operazioni) e §4.7 aggiornati con le due forme.

---

## 5. Note ancora aperte (evidenze dal test utente)

### 5.1 Meta Tier 1 senza `genres`, `runtime`, `trailers` (+ bump cache)

**Evidenza utente**: per *Arrival* (`329865`) e *Sopravvissuto - The Martian* (`286217`), la
scheda meta servita dal percorso Tier 1 (DuckDB) risponde `generi: []`, `durata: null`,
`trailer: null`.

**Stato nel codice** (verificato):

- `src/indice/duckDbProvider.js:416-521` (`getDuckDbMetaDetails`): `metaObj` (`:484-502`) espone
  `description` (`:493`) e `imdbRating` (`:495`), ma **non** `genres`, `runtime`, `trailers`.
  `genre_ids` c'è (`:497`) ma è l'elenco di **id**, non i nomi; `rawTMDB.genres` è popolato
  (`:467`) ma non copiato su `metaObj`; `item.trailer_key` finisce solo dentro
  `rawTMDB.videos.results` (`:478`); `runtime` esiste nel parquet (letto in
  `src/indice/candidati.js:156`, usato dai filtri `src/indice/filters.js:111-115`) ma non
  viene valorizzato su `metaObj`.
- `src/stremio/formatters/StremioFormatter.js:250` (`sanitizeCatalogMeta`): copia `genres` da
  `item.genres` (`:432`) e, solo con `isMetaDetail: true`, `trailers` (`:479`) e `runtime`
  (`:483`) da `item`. `rawTMDB.videos` non viene mai mappato su `trailers`.
- Il percorso di ripiego TMDB API **è completo**: `src/clients/tmdb.js:713-717` imposta
  `genres` (nomi) e `runtime` (`metaRuntime`, `:152-157`), e `:272-278` imposta
  `trailers: [{ source: key, type: 'Trailer' }]`.
- **Cache**: `src/stremio/meta.js:450-457` usa il namespace `nome: 'meta_v2'` con TTL 14 giorni
  per i film (`:456`). Senza bump, le schede già in cache restano prive dei campi fino a
  scadenza.

**Richiesta minima**:

1. In `getDuckDbMetaDetails` (`duckDbProvider.js:484-502`), aggiungere a `metaObj`:
   - `genres: parsedGenres.map(g => (g && typeof g === 'object' ? (g.name || g.id) : g)).filter(Boolean)`
     (stessa forma del ramo TMDB: nomi);
   - `runtime`: per i film, se `Number(item.runtime) > 0` → `` `${Number(item.runtime)}m` ``
     (come `metaRuntime`, `tmdb.js:154-155`); per le serie ometterlo (o, se esiste, come
     `episode_run_time` — decide YACA, purché dichiarato nei docs §8);
   - `trailers`: se `item.trailer_key` → `[{ source: item.trailer_key, type: 'Trailer' }]`.
2. Alzare il namespace della cache in `src/stremio/meta.js:452` (`meta_v2` → `meta_v3`).
3. Non toccare il ramo TMDB API né il comportamento con `AGENT_API` spento.
4. Aggiornare `docs/CURA_AND_AGENT_API.md` §8 (campi della scheda meta) e il test dedicato.

**Criteri di accettazione (§5.1)**:

- [ ] Per un titolo Tier 1 in DuckDB con `genres`, `runtime` e `trailer_key` valorizzati,
      `/meta/...json` espone `genres` (nomi), `runtime` (es. `"139m"`) e `trailers` non vuoti.
- [ ] Una scheda già in cache con `meta_v2` non viene riusata (bump `meta_v3`).
- [ ] Test unitario su `getDuckDbMetaDetails` (riga parquet finta) + test `metaHandler` senza rete.

### 5.2 `rowId` del motore che cambia quando cambia il seme rappresentativo

**Evidenza utente**: dopo nuovi segnali, la riga *Horror · Psicologico* ha cambiato `rowId`; le
operazioni della cura salvate prima (che la nominavano) sono diventate stantie.

**Stato nel codice** (verificato): le righe automatiche del motore hanno
`catalog_id = f"yaca_{top_tmdb_id}_{m_type}"` dove `top_tmdb_id` è il seme rappresentativo del
cluster (`services/graph/interessi.py:4726-4737`; stesso schema a `:4886` e `:8139`,
`:8167`), e `costruisciRighe` usa quel `catalog_id` come `rowId` (`src/cura/istantanea.js:65-70`).
Quando un segnale nuovo cambia il seme rappresentativo, il `catalog_id` cambia: le operazioni
`riga.rinomina` / `riga.stato` / `riga.ordina` / `riga.togli` che nominavano il vecchio
`yaca_<vecchioId>_<medium>` rispondono `400 richiesta_non_valida`
(`«Riga sconosciuta per riga.rinomina: yaca_…_movie.»`, `src/cura/risoluzione.js:137-145`),
mentre l'istantanea viva precedente resta intatta.

**Decisione suggerita (da confermare con il proprietario YACA)**: per ora **tenere il `400`
dichiarato** (nessuna scelta silenziosa) e rendere stabile l'identità della riga in un secondo
momento; il contratto per l'agente è: leggere `GET /rows` (ora con `semiChiavi`) prima di
scrivere la cura, e non conservare `rowId` del motore fra due compilazioni. Se si vuole
un'identità stabile: derivare il `rowId` del motore da un'impronta ordinata del set di semi del
cluster (non dal solo rappresentante) — richiede cambiare `catalog_id` lato Python e la
riconciliazione con il manifest Stremio (i `catalog_id` sono le chiavi servite a Stremio, quindi
la modifica va fatta con migrazione dichiarata).

**Criteri di accettazione (§5.2)**:

- [ ] Documentato in `docs/CURA_AND_AGENT_API.md` §6 (sotto «Cosa succede a `rowId`») che il
      `rowId` di una riga del motore può cambiare fra compilazioni e che le operazioni che lo
      nominano vanno riallineate leggendo `/rows`.
- [ ] Un test verifica che un'operazione che nomina un `rowId` scomparso dia `400` dichiarato e
      **non** tocchi l'istantanea viva.
- [ ] (Solo se si sceglie l'identità stabile) test sul nuovo schema di `catalog_id` +
      compatibilità manifest.

### 5.3 `profiles[].attivo` assente in `POST /api/agent/v1/auth`

**Evidenza utente**: la risposta di `/auth` ha `activeProfileId` al top-level ma i `profiles[]`
non portano `attivo`; `GET /api/profilo/profili` invece sì.

**Stato nel codice** (verificato):

- `src/api/agent/index.js:133-137`: `profiles` è la copia cruda di `addonConfig.profiles` con
  solo `id` normalizzato; `activeProfileId` è calcolato a parte (`:137`). Nessun `attivo`, e
  nessuna normalizzazione del `tipo`.
- `src/profile/anagrafica.js:151-157` (`vistaProfilo`) aggiunge `id` stringa e `tipo`
  normalizzato; `:160-166` (`elencaProfili`) aggiunge `attivo: String(p.id) === String(attivo)`.
  È il percorso di `GET /api/profilo/profili` (`src/api/profilo.js:99-106`).

**Richiesta minima**: in `authHandler` mappare i profili con `vistaProfilo` + `attivo`
(riusando la logica di `elencaProfili`, senza andare su Mongo due volte: `addonConfig` è già
letto), e aggiornare l'esempio in `docs/CURA_AND_AGENT_API.md` §4.1.

**Criteri di accettazione (§5.3)**:

- [ ] `POST /api/agent/v1/auth` restituisce `profiles[].attivo` booleano e `profiles[].tipo`
      normalizzato; `attivo === true` esattamente per il profilo con `id === activeProfileId`.
- [ ] Test in `tests/agentAuthTicket07.test.js` (o nuovo) con due profili e attivo il secondo.

### 5.4 (correlata) `POST/DELETE /api/agent/v1/signals` risolve il medium dall'indice

Non richiesta dal ticket ma stessa radice del caso `1420`, emersa leggendo il codice:

- `WatchHistory` ha indice unico `{ owner, context, tmdbId }` (`src/library/models/WatchHistory.js:29`)
  **senza `type`**: per un `tmdbId` esiste un solo documento per profilo, e il suo `type` è il
  medium dell'unico documento.
- `src/library/signals.js:128-135` (`mediumDaIndice`): prova `getById(tmdbId, 'movie')` e poi
  `'tv'` → per `1420` scrive `type: 'movie'`; la ricerca del documento (`:187`, `:229`) è per
  solo `tmdbId`. Se il documento non esiste ancora (o esiste già come film), un segnale
  dell'agente su una **serie** con id condiviso finisce sul documento del **film**, e `/seeds`
  (anche con §2) riporterebbe `medium: "movie"`.
- **Richiesta minima**: accettare anche su `POST /signals` la forma tipizzata (`"tv:1420"`) o un
  campo `medium` esplicito, con la stessa regola di §4.3 (tipizzato autoritativo, altrimenti
  indice `movie`→`tv` come oggi). La convivenza reale dei due medium nella cronologia richiede
  un indice `{ owner, context, tmdbId, type }` con migrazione: da mettere in un ticket dedicato,
  non in questo.
- **Criteri**: test che un segnale `tv:1420` crei/aggiorni il documento con `type: 'tv'` anche
  se nell'indice esiste un film con id `1420`; docs §4.11 aggiornato.

---

## 6. Come si verifica

### 6.1 Chiamate HTTP concrete (`BASE=http://localhost:7860`, `AGENT_API=on`)

```bash
# 0. Token agente (una volta)
TOKEN=$(curl -sS -X POST "$BASE/api/agent/v1/auth" \
  -H 'Content-Type: application/json' \
  -d '{"stremioAuthKey":"<AUTH_KEY>","label":"verifica-handoff-medium"}' | jq -r '.token')

# 1. Seeds: ogni seme deve avere medium e chiave coerenti (§2)
curl -sS "$BASE/api/agent/v1/seeds" -H "Authorization: Bearer $TOKEN" \
  | jq '.semi[] | {tmdbId, medium, chiave, tipo, peso}'
# atteso: chiave == ("tv:"+tmdbId se medium=="series" altrimenti "movie:"+tmdbId)

# 2. Righe: semiChiavi allineate a semi, titoli[].key già tipizzate (§3)
curl -sS "$BASE/api/agent/v1/rows" -H "Authorization: Bearer $TOKEN" \
  | jq '.righe[] | {rowId, medium, semi, semiChiavi, titoliKey: (.titoli[0].key // null)}'

# 3. Cura con semi tipizzati (§4): aggiungi una riga con una serie e un film
curl -sS -X PUT "$BASE/api/agent/v1/cure" \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"expectedVersion":0,"operazioni":[
        {"op":"riga.aggiungi","rowId":"r_proba0001","nome":"Prova tipizzata","semi":["tv:1420","movie:603"]}
      ]}' | jq .
# atteso 200: versione 1, operazioni con le stringhe tipizzate invariate

# 4. Compila e ricontrolla: la riga agente deve avere semi [1420, 603] e semiChiavi ["tv:1420","movie:603"]
curl -sS -X POST "$BASE/api/agent/v1/compile" -H "Authorization: Bearer $TOKEN" | jq '.righe[] | {rowId, nome, semi, semiChiavi}'

# 5. Casi d'errore dichiarati (tutti 400 richiesta_non_valida)
curl -i -sS -X PUT "$BASE/api/agent/v1/cure" \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"operazioni":[{"op":"riga.aggiungi","rowId":"r_proba0002","nome":"Ignota","semi":["tv:999999999"]}]}'
# atteso: 400, messaggio «Seme sconosciuto: tv:999999999 non esiste nell'indice come serie.»

curl -i -sS -X PUT "$BASE/api/agent/v1/cure" \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"operazioni":[{"op":"riga.aggiungi","rowId":"r_proba0003","nome":"Dup","semi":["tv:1420",1420]}]}'
# Se il profilo ha 1420 come serie: 1420 numerico → tv:1420 → 400 duplicato canonico
# («Il campo semi contiene il seme duplicato tv:1420.»).
# Se il profilo non ha 1420: 1420 numerico → probe indice (movie prima) → 200 con due semi
# distinti (movie:1420 e tv:1420). In nessun caso dedup silenzioso.

curl -i -sS -X PUT "$BASE/api/agent/v1/cure" \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"operazioni":[{"op":"riga.sposta","seme":"tv:1420","da":"yaca_1_movie","a":"r_proba0001"}]}'
# atteso: 400 «Il seme tv:1420 non è nella riga di partenza …» oppure «Riga sconosciuta …»

# 6. Meta Tier 1 (§5.1): attesi genres (nomi), runtime, trailers non vuoti
curl -sS "$BASE/<USER_HANDLE>/meta/movie/tmdb:movie:329865.json" \
  | jq '.meta | {name, genres, runtime, trailers}'

# 7. Auth: profiles[].attivo e tipo normalizzato (§5.3)
curl -sS -X POST "$BASE/api/agent/v1/auth" \
  -H 'Content-Type: application/json' \
  -d '{"stremioAuthKey":"<AUTH_KEY>","label":"verifica-attivo"}' \
  | jq '{activeProfileId, profiles: [.profiles[] | {id, name, tipo, attivo}]}'
```

### 6.2 Test automatici da aggiungere in YACA (`npm test`, jest)

Nel repo i test del modulo cura stanno in `tests/curaModulo.test.js` (server Express vero su
porta effimera, modelli e indice sostituiti con `jest.mock`, vedi `tests/curaModulo.test.js:1-110`).

1. **`tests/semiMedium.test.js`** (o aggiunta a `tests/curaModulo.test.js`):
   - `raccoltaSemi`: due `library.semiDi` mockati — `movie` con `1420` watched (peso basso),
     `series` con `1420` loved → la voce fusa ha `medium: 'series'`, `chiave: 'tv:1420'`, tipo `loved`.
   - `GET /seeds`: ogni voce ha `medium` ∈ {`movie`,`series`} e `chiave` coerente (forma
     `(tv|movie):<tmdbId>`), ordinamento invariato.
   - Documento con `type: 'series'`/`'anime'` legacy → `medium: 'series'`; documento senza
     `type` → `movie` (ripiego dichiarato).
2. **`tests/curaModulo.test.js`** (nuovi `describe`):
   - `riga.aggiungi` con `["tv:1420","movie:603"]`: `PUT /cure` 200, `GET /rows` → `semi: [1420, 603]`,
     `semiChiavi: ["tv:1420","movie:603"]`; dopo `POST /compile`, `graphClient.scaffali` ricevuto
     con `gruppi[0].semi` contenente **entrambe** le chiavi; `semiChiavi` presente in `/rows`,
     `/compile`, `/istantanee/:id/attiva`.
   - `movie:1420` e `tv:1420` nella stessa riga: nessuna collisione (2 semi).
   - Numerico `1420` con profilo che ha `tv:1420`: risolve `tv:1420`; con profilo che ha
     entrambi: `400` «Seme ambiguo»; senza nessuno dei due in profilo: indice `movie` prima.
   - Tipizzato inesistente in quel medium: `400` che nomina `tv:<id>` (e nessun ripiego).
   - Duplicato canonico: `400`.
   - `riga.sposta`/`riga.separa`/`riga.semi` con chiave tipizzata: sposta/estrae/toglie il seme
     giusto anche quando esiste l'omonimo nell'altro medium.
   - `idSepara`: cura con soli numeri mantiene l'id `r_s…` attuale (snapshot di regressione);
     cura con tipizzati produce id stabile e diverso dalla collisione numerica.
   - Cura salvata con soli numeri (payload legacy) continua a passare tutti i test esistenti.
3. **`tests/metaTier1Campi.test.js`**: `getDuckDbMetaDetails` con riga finta (`genres` JSON con
   oggetti `{id,name}`, `runtime: 139`, `trailer_key: 'abc'`) → `meta.genres` nomi, `meta.runtime`
   `"139m"`, `meta.trailers` `[{source:'abc',type:'Trailer'}]`; `metaHandler` con cache fredda e
   `metaDesc.nome === 'meta_v3'`.
4. **`tests/agentAuthTicket07.test.js`**: `profiles[].attivo` true solo per l'attivo; `tipo`
   normalizzato.
5. **`services/graph/tests/test_gruppi_dichiarati.py`**: nessuna modifica attesa (le chiavi
   tipizzate sono già il contratto); opzionale un caso con `movie:1420` e `tv:1420` nello stesso
   gruppo e in gruppi diversi.
6. **Regressioni**: `npm test` completo; `POST /scaffali` senza `gruppi` invariato (parità
   bit-per-bit); con `AGENT_API` spento i test esistenti passano invariati.

### 6.3 Criteri di accettazione complessivi

- [ ] `/api/agent/v1/seeds` espone `medium` (`movie`|`series`) e `chiave` su ogni seme,
      derivati da `WatchHistory.type` del segnale vincente; retrocompatibile.
- [ ] `/api/agent/v1/rows` espone `semiChiavi` allineate a `semi`; `titoli[].key` invariata.
- [ ] `PUT /api/agent/v1/cure` accetta semi tipizzati (`tv:1420`, `movie:603`) **e** numeri in
      `riga.aggiungi`/`riga.semi`/`riga.separa`/`riga.sposta`; precedenza e errori dichiarati
      (§4.3); `movie:1420` e `tv:1420` convivono senza collisioni.
- [ ] `gruppi.semi` inviati al motore restano chiavi canoniche `movie:`/`tv:`; nessuna modifica
      al contratto Python di `POST /scaffali`.
- [ ] `getDuckDbMetaDetails` valorizza `genres`, `runtime`, `trailers`; namespace cache
      `meta_v2` → `meta_v3`.
- [ ] `POST /api/agent/v1/auth` include `profiles[].attivo` e `tipo` normalizzato.
- [ ] Documentazione aggiornata: `docs/CURA_AND_AGENT_API.md` §4.1, §4.4, §4.5, §4.7, §6, §8,
      §11.1; nota sul `rowId` del motore e su `signals` (§5.2, §5.4).
- [ ] Nessun LLM aggiunto in YACA; test esistenti verdi; `AGENT_API` spento invariato.

---

## 7. Indice delle evidenze citate (solo righe verificate)

| Area | File e righe |
|---|---|
| Medium in cronologia | `src/library/models/WatchHistory.js:19,29`; `src/library/seeds.js:25-27,384` |
| Raccolta e fusione semi | `src/cura/semi.js:26-99,84-95,115-129,133-152,161-196,200-215` |
| Letture agente | `src/cura/letture.js:137-179,156-172,186-199` |
| Istantanea pubblica | `src/cura/istantanea.js:29-48,50-120,72-75,91,123-137`; `src/cura/compila.js:196-206,208-227,293,311-322,372` |
| Risoluzione cura | `src/cura/risoluzione.js:25-30,32-49,52-57,65,114-118,137-145,176-219,221-256,296-302,306-315` |
| Validazione operazioni | `src/cura/operazioni.js:77-105,136-274,278-292`; `src/cura/cura.js:79-90` |
| Auth e profili | `src/api/agent/index.js:133-137,152`; `src/profile/anagrafica.js:151-157,160-166`; `src/api/profilo.js:99-106` |
| Segnali agente | `src/library/signals.js:128-135,175-213,187,229` |
| Meta Tier 1 e cache | `src/indice/duckDbProvider.js:416-521,467,478,484-502,497`; `src/stremio/formatters/StremioFormatter.js:250,432,479,483`; `src/stremio/meta.js:450-457`; `src/clients/tmdb.js:152-157,272-278,713-717`; `src/indice/index.js:167-174,183-191`; `src/indice/candidati.js:156`; `src/indice/filters.js:111-115` |
| Motore | `services/graph/servizio.py:130-205,491-494,770-830,970-1000,1027-1047,5475-5479`; `services/graph/interessi.py:4726-4737,4886,8139,8167`; `services/graph/parametri.py:359` |
| Documentazione | `docs/CURA_AND_AGENT_API.md` §4.1 (:264), §4.4 (:338), §4.5 (:386), §4.6 (:434), §4.7 (:467), §4.11 (:641), §6 (:869), §8 (:977), §11.1 (:1058) |
| Test esistenti | `tests/curaModulo.test.js:1-110,201-207,323,370-483`; `tests/agentAuthTicket07.test.js`; `tests/metaHandlerTier1Promotion.test.js`; `services/graph/tests/test_gruppi_dichiarati.py` |
