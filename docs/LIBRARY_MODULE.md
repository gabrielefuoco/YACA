# Modulo Libreria: Fatti, Porta di Lettura e Macchina a Stati di Ingestione

Questo documento descrive il dominio della **Libreria dell'Utente** ([src/library/](../src/library/)) per chi mantiene l'ingestione da Stremio/Trakt, l'estrazione dei semi per le raccomandazioni e la watchlist. Spiega i confini con i moduli Profilo e Configurazione, le firme della porta di lettura e la macchina a stati della conversione TMDB.

> **Superata il 23/12/2026** dal ticket 05 della mappa `cura-e-api`: la cronologia è **per profilo** (`context = profileId`), non più una copia sola in `'global'`; la sincronizzazione Stremio scrive a tutti i profili dell'account (fan-out). La riga di §4 sulla «cronologia unica con le modalità» va letta come storia; il modello in vigore è in [PROFILE_AND_IDENTITY.md](PROFILE_AND_IDENTITY.md).

---

## 🏛️ 1. Principi e Confini del Dominio

### 1.1 La Regola d'Oro: "La libreria fornisce fatti, il profilo deduce"
- **I fatti appartengono alla libreria**: la lista dei titoli in watchlist, lo storico delle visioni (`WatchHistory`), il tipo di segnale (`loved`, `liked`, `watched`, `library`, `negative`), l'istante reale di visione, l'ordine manuale e lo stato di conversione verso TMDB appartengono al dominio **Libreria**.
- **Le deduzioni appartengono al profilo**: il contesto di richiesta, le modalità, i selettori effettivi, lo stato di staleness, le impressioni e lo scoring su `TasteProfile` appartengono al modulo **Profilo** ([src/profile/](../src/profile/)).
- **La regola aurea di violazione**: *«Se serve a decidere cosa mostrare, non è della libreria»*. La libreria non filtra per modalità né conosce le regole di composizione o formattazione per Stremio.

> **Superata il 11/2026** dal ticket 12 della mappa `profili-e-identita`: il calcolo e i vettori del DNA (`dnaEngine`, `dnaAccount`, peso `dna` nei semi) sono stati rimossi dal codice. Restano i documenti `TasteProfile` e il modulo `ProfileScorer` per i percorsi di scoring esistenti (vedi [ALGORITHMS.md](ALGORITHMS.md)).

### 1.2 Porta Pubblica e Isolamento dei Modelli di Persistenza
L'unica porta pubblica del modulo è [`src/library/index.js`](../src/library/index.js). I tre modelli Mongoose del dominio risiedono esclusivamente in [`src/library/models/`](../src/library/models/):
- [`src/library/models/WatchHistory.js`](../src/library/models/WatchHistory.js): cronologia delle visioni e segnali (`watched`, `liked`, `loved`, `negative`, `library`), indicizzata in modo univoco per `{ owner, context, tmdbId }`.
- [`src/library/models/UserLibraryItem.js`](../src/library/models/UserLibraryItem.js): voci della libreria Stremio a livello account (`{ addonUuid, itemId }` univoco), comprensive dei campi di conversione (`mapped`, `tmdbId`, `duplicateOf`, `conversionAttempts`, `parkedAt`, `parkedReason`).
- [`src/library/models/UserLibraryOrder.js`](../src/library/models/UserLibraryOrder.js): ordine manuale dei titoli della libreria per `{ addonUuid, profileId }`, estratto da `AddonConfig.profiles.$.raw_ui_state.libraryOrder`.

> [!IMPORTANT]
> **Zero lettori esterni dei modelli**: una verifica statica su `src/` conferma **0 import** di `WatchHistory`, `UserLibraryItem` e `UserLibraryOrder` al di fuori di `src/library/`.
> Esistono però due import diretti di file interni del modulo ancora presenti per ragioni specifiche:
> - [`src/posters/libraryPosterRefresh.js:41`](../src/posters/libraryPosterRefresh.js#L41) importa `normalizeLegacyPosterHost` da `../library/identity` per evitare una dipendenza circolare col sync (`LibrarySyncService.js:8` importa `refreshLibraryPoster`).
> - [`src/profile/ProfileBuilder.js:93`](../src/profile/ProfileBuilder.js#L93) e [`:280`](../src/profile/ProfileBuilder.js#L280) importano `contestoCronologia` direttamente da `../library/reader` (la funzione non è ri-esportata da `src/library/index.js`).

> [!NOTE]
> **Namespace TMDB condivisi su `WatchHistory`**: l'indice unico `{ owner, context, tmdbId }` ([`src/library/models/WatchHistory.js:27`](../src/library/models/WatchHistory.js#L27)) non include il campo `type` (`'movie'` vs `'tv'`). Poiché TMDB assegna gli stessi interi a film e serie indipendentemente, un film e una serie con identico `tmdbId` condividono lo stesso indice su `WatchHistory`.

#### Collezioni Mongo e indici reali (`src/library/models/*.js`)

| Modello (`file:riga`) | Collezione Mongo | Indici dichiarati | Vincoli di unicità |
|---|---|---|---|
| `WatchHistory` ([`WatchHistory.js:32`](../src/library/models/WatchHistory.js#L32)) | `watchhistories` | `owner: 1` ([`:16`](../src/library/models/WatchHistory.js#L16)), `context: 1` ([`:17`](../src/library/models/WatchHistory.js#L17)), `{ owner: 1, context: 1, tmdbId: 1 }` ([`:27`](../src/library/models/WatchHistory.js#L27)), `{ owner: 1, context: 1, lastWatchedAt: -1 }` ([`:30`](../src/library/models/WatchHistory.js#L30)) | Univoco su `{ owner, context, tmdbId }` |
| `UserLibraryItem` ([`UserLibraryItem.js:44`](../src/library/models/UserLibraryItem.js#L44)) | `userlibraryitems` | `addonUuid: 1` ([`:8`](../src/library/models/UserLibraryItem.js#L8)), `tmdbId: 1` ([`:23`](../src/library/models/UserLibraryItem.js#L23)), `{ addonUuid: 1, type: 1, removed: 1, _mtime: -1 }` ([`:40`](../src/library/models/UserLibraryItem.js#L40)), `{ addonUuid: 1, duplicateOf: 1 }` ([`:41`](../src/library/models/UserLibraryItem.js#L41)), `{ addonUuid: 1, itemId: 1 }` ([`:42`](../src/library/models/UserLibraryItem.js#L42)) | Univoco su `{ addonUuid, itemId }` |
| `UserLibraryOrder` ([`UserLibraryOrder.js:19`](../src/library/models/UserLibraryOrder.js#L19)) | `userlibraryorders` | `addonUuid: 1` ([`:10`](../src/library/models/UserLibraryOrder.js#L10)), `{ addonUuid: 1, profileId: 1 }` ([`:17`](../src/library/models/UserLibraryOrder.js#L17)) | Univoco su `{ addonUuid, profileId }` |

- **Cosa succede se l'indice manca o fallisce**: [`UserLibraryItem.ensureIndexesSafe`](../src/library/models/UserLibraryItem.js#L46-L52) (invocata alla connessione MongoDB da [`src/db/connection.js:47-48`](../src/db/connection.js#L47-L48)) esegue `CanonicalUserLibraryItem.init()` dentro un `try/catch` che logga `[UserLibraryItem] Notice on index initialization:` senza sollevare eccezioni. Per evitare che duplicati preesistenti blocchino l'indice univoco o che record legacy con `_id` stringa vengano ignorati dal casting Mongoose, [`LibrarySyncService.deduplicateUserLibrary`](../src/library/ingestion/LibrarySyncService.js#L377-L426) opera sulla collection grezza `UserLibraryItem.collection` prima del `bulkWrite` ([`:478`](../src/library/ingestion/LibrarySyncService.js#L478)) e prima di `convertAll` ([`LibraryConverterService.js:73`](../src/library/ingestion/LibraryConverterService.js#L73)).

### 1.3 Il Contesto della Libreria a Tre Chiavi
Il dominio richiede tre coordinate per leggere e scrivere tutti i dati: `{ userId, profileId, addonUuid }`.
Il resolver [`resolveLibraryContext`](../src/library/index.js#L55-L62) delega interamente a `contestoDi` ([`src/profile/context.js:44`](../src/profile/context.js#L44)):
- Se manca `addonUuid` in ingresso ma c'è `userId` (o viceversa), `contestoDi` interroga `accountDi` / `accountPerAddonUuid` da `src/configurazione`.
- In lettura semi (`risolviAddonUuid`, [`src/library/seeds.js:66-78`](../src/library/seeds.js#L66-L78)), se `addonUuid` non è risolvibile o il DB non risponde, la funzione degrada a `null`: `UserLibraryItem` viene saltata mentre i semi già presenti in `WatchHistory` restano utilizzabili.
- Se MongoDB non è connesso (`readyState !== 1`), `semiDi` ([`src/library/seeds.js:120-122`](../src/library/seeds.js#L120-L122)) restituisce mappe e contatori vuoti senza restare appeso. In fase di avvio applicativo, [`src/db/connection.js:37-62`](../src/db/connection.js#L37-L62) esegue una connessione non bloccante con retry esponenziale (`5s` → `60s`, `bufferTimeoutMS: 3000`) e al successo invoca `ensureLibraryIndexesSafe()`.

---

## 📖 2. La Porta di Lettura e Identità

La porta di lettura è esposta da [`src/library/index.js`](../src/library/index.js) e implementata in [`src/library/reader.js`](../src/library/reader.js), [`src/library/seeds.js`](../src/library/seeds.js) e [`src/library/identity.js`](../src/library/identity.js).

### 2.1 I Semi Pesati (`semiDi`)
La funzione `semiDi` ([`src/library/seeds.js:103-220`](../src/library/seeds.js#L103-L220), alias `collectRealSeeds` alla riga `222`) estrae la storia dell'utente per alimentare il modulo Pool ([`src/pool/index.js:384`](../src/pool/index.js#L384)), il resolver degli scaffali e i candidati dell'indice:

```javascript
const { semiDi } = require('../library');
const { seeds, tipi, counts, ultimaVisione, plays } = await semiDi({
    userId,
    profileId,
    context,
    medium,
    mediaType,
    user
});
```

- **Costanti dichiarate** ([`src/library/seeds.js:13-19`](../src/library/seeds.js#L13-L19)):
  - `SEED_SIGNAL_WEIGHTS = { loved: 4, liked: 3, watched: 2, library: 1, trakt: 3 }`
  - `SEED_SIGNAL_LIMITS = { loved: 20, liked: 15, watched: 15, library: 15 }`
  - `SEED_RECENTI_QUANTI = 15`
  - `SIGNALI_VISIONE = Set(['watched', 'liked', 'loved'])`
- **Calcolo effettivo in `semiDi`** ([`src/library/seeds.js:198-217`](../src/library/seeds.js#L198-L217)):
  - `loved`: peso **4**, limitato ai **20** più recenti.
  - `liked`: peso **3**, limitato ai **15** più recenti.
  - `library`: peso **1**, limitato ai **15** più recenti.
  - `watched`: applica il decadimento temporale esponenziale $\max(0.20,\; 0.5^{\text{giorni}/60})$ e **non applica il taglio** di `SEED_SIGNAL_LIMITS.watched` (`seeds.js:199-207`).
- **Tipo esplicito (`tipi`) e recenza (`ultimaVisione`)**:
  - `tipi: Map<id, tipo>` registra il segnale più forte per ogni titolo secondo la precedenza `loved > liked > library > watched` ([`src/library/seeds.js:192-196`](../src/library/seeds.js#L192-L196)). In questo modo [`convertiSemiPerGrafo`](../src/pool/index.js#L302-L364) non deduce il tipo dal peso numerico e **non** invia `peso` al servizio grafo Python (lasciando applicare `PESO_TIPO` e le curve serie/film lato motore).
  - `ultimaVisione: Map<id, timestampMs>` registra esclusivamente date reali (`signal.at` o `signal.daysAgo`) provenienti da `SIGNALI_VISIONE` (`watched`, `liked`, `loved`), scartando le aggiunte `library`, le date di importazione `createdAt` e i campi sintetici `lastWatchedAt` ([`src/library/seeds.js:153-160`](../src/library/seeds.js#L153-L160)).
  - `plays: Map<id, number>` riporta `episodesWatched || plays || timesWatched || conteggioSegnaliVisione || 1` ([`src/library/seeds.js:162-163`](../src/library/seeds.js#L162-L163)).
- **Forma esatta di `seeds` e `counts` in `semiDi`**:
  - `seeds: Map<string, number>` ([`src/library/seeds.js:187,205,213`](../src/library/seeds.js#L187-L213)): la chiave è l'ID TMDB normalizzato in stringa da `normalizeSeedId` ([`seeds.js:25-30`](../src/library/seeds.js#L25-L30)); il valore è la **somma** dei pesi dei bucket in cui l'ID compare (`loved` `+4`, `liked` `+3`, `library` `+1`, `watched` `+max(0.20, 0.5^(giorni/60))`).
  - `counts: { loved: number, liked: number, watched: number, library: number }` ([`src/library/seeds.js:189,201,211`](../src/library/seeds.js#L189-L211)): per `loved`, `liked` e `library` riporta il numero di elementi **dopo** il taglio `.slice(0, SEED_SIGNAL_LIMITS[type])` (massimi 20, 15, 15); per `watched` riporta tutti gli elementi selezionati senza taglio.
  - Per i documenti `WatchHistory` legacy privi di array `signals` ([`seeds.js:140-146`](../src/library/seeds.js#L140-L146)), `dataAffidabile` scarta `lastWatchedAt` se dista `<= 60000` ms da `createdAt` (ritenuta data di importazione).

### 2.2 Regola del Profilo Mai Sincronizzato e Contesto Unico della Cronologia
- **Profilo freddo** (`profiloHaCronologiaReale`, [`src/library/seeds.js:54-56`](../src/library/seeds.js#L54-L56)): se un profilo non possiede alcun documento in `WatchHistory` (`historyDocs.length === 0`), `UserLibraryItem` (che è per account) **non** viene interrogata. Un profilo secondario appena creato resta freddo finché non registra attività propria.
- **Cronologia per profilo** (`contestoCronologia`, [`src/library/reader.js:27-29`](../src/library/reader.js#L27-L29)): `contestoCronologia(contesto)` restituisce l'id del **profilo** (`context = profileId`), con `'global'` solo come ripiego per un chiamante senza profilo; la sincronizzazione Stremio fa **fan-out** su tutti i profili dell'account (un documento per `(titolo, profilo)`, contatori `$max`), e la storia è letta da `storiaDi`, `trovaCronologiaPerIds`, `semiDi` e `ProfileBuilder`. *(La versione precedente di questa riga diceva che con `MODI_ABILITATI=1` la storia stava in una copia sola sotto `'global'`: superata il 23/12/2026 dal ticket 05 della mappa `cura-e-api`.)*

### 2.3 Lettura Dati, Stato e Ordine della Libreria (`reader.js`)
- `leggiWatchlist` ([`src/library/reader.js:42-76`](../src/library/reader.js#L42-L76)): paginazione deterministica (`WATCHLIST_PAGE_SIZE = 20`) filtrata su `removed: false`, `duplicateOf: null` e ordinata per `_mtime DESC, itemId ASC`. Per `anime` include `type: 'anime'` o prefissi `kitsu:` / `hanime:` / `anilist:`; per `movie` / `series` li esclude.
- `leggiTitolo` ([`src/library/reader.js:86-113`](../src/library/reader.js#L86-L113)): restituisce i metadati di un singolo item (`state`, `rating`, `flaggedWatched`, `timesWatched`, `_ctime`, `_mtime`, `mapped`, `tmdbId`, `duplicateOf`, `conversionAttempts`, `parkedAt`, `parkedReason`).
- `trovaItemLibreria` ([`:118`](../src/library/reader.js#L118)), `salvaItemLibreria` ([`:130`](../src/library/reader.js#L130)), `marcaRimossoLibreria` ([`:137`](../src/library/reader.js#L137)), `leggiLibreria` ([`:151`](../src/library/reader.js#L151)).
- `contaDaConvertire` ([`src/library/reader.js:168-175`](../src/library/reader.js#L168-L175)): conta i documenti su `UserLibraryItem` con `{ addonUuid, mapped: false, removed: false }`.

> [!NOTE]
> Nel codice attuale, `contaDaConvertire` ([`src/library/reader.js:170-174`](../src/library/reader.js#L170-L174)) non filtra `parkedAt: null` né `duplicateOf: null`, a differenza di quanto dichiarato nei commenti di `conversionStateMachine.js:70-71` e della query usata da `LibraryConverterService.js:82-91`.

- `storiaDi` / `cronologiaDi` ([`:180`](../src/library/reader.js#L180)), `backfillCronologia` ([`:202`](../src/library/reader.js#L202)), `trovaCronologiaPerIds` ([`:237`](../src/library/reader.js#L237)), `scriviBatchCronologia` ([`:247`](../src/library/reader.js#L247)), `leggiItemPerStudi` ([`:256`](../src/library/reader.js#L256)), `leggiLibreriaPerProfilo` ([`:275`](../src/library/reader.js#L275)), `ensureLibraryIndexesSafe` ([`:289`](../src/library/reader.js#L289)).
- `leggiOrdineLibreria` ([`src/library/reader.js:306-330`](../src/library/reader.js#L306-L330)) e `salvaOrdineLibreria` ([`src/library/reader.js:341-365`](../src/library/reader.js#L341-L365)): leggono e scrivono `UserLibraryOrder`, mantenendo fallback di lettura e scrittura speculare transizionale sul campo legacy `AddonConfig.profiles.$.raw_ui_state.libraryOrder`.

### 2.4 Identità Canonica e Deduplica (`identity.js`)
[`src/library/identity.js`](../src/library/identity.js) gestisce la normalizzazione e il consolidamento dei duplicati fra ID eterogenei dello stesso titolo (`tt...`, `tmdb:...`, `kitsu:...`):
- `normalizeLibraryId` ([`:45`](../src/library/identity.js#L45)), `normalizeTitle` ([`:60`](../src/library/identity.js#L60)), `normalizeLegacyPosterHost` ([`:73`](../src/library/identity.js#L73), riscrive gli URL dei vecchi host in `LEGACY_APP_HOSTS` verso l'host corrente).
- `resolveCanonicalKeys` ([`:142-205`](../src/library/identity.js#L142-L205)): interroga le tabelle `movies` e `tv` in DuckDB separando i namespace numerici TMDB mediante `resolveItemMediaType`; se il tipo è ignoto accetta un ID TMDB solo se esiste in una sola tabella.
- `planDuplicateMarks` ([`:213-337`](../src/library/identity.js#L213-L337)) e `applyDuplicateMarks` ([`:345-386`](../src/library/identity.js#L345-L386)): eleggono il record primario (preferendo `tt...`, mappato e non rimosso, con tie-break su `_ctime`/`_mtime`) e marcano i secondari con `duplicateOf` **senza** cancellarli (altrimenti il sync Stremio li ricreerebbe) e **senza** aggiornare `_mtime` (per non far saltare il primario tra un sync e l'altro).

### 2.5 Export Pubblici di `src/library/index.js`

Tutti i simboli esportati da [`src/library/index.js:107-205`](../src/library/index.js#L107-L205) (oltre ai sottomoduli namespace `identity`, `traktFetchers`, `syncRecommendations`, `LibrarySyncService`, `LibraryConverterService`, `conversionStateMachine`, `ingestion`):

| Export (`file:riga`) | Argomenti | Ritorno |
|---|---|---|
| `semiDi` / `collectRealSeeds` ([`seeds.js:103,222`](../src/library/seeds.js#L103)) | `{ userId, profileId?, context?, medium?, mediaType?, user? }` | `Promise<{ seeds, tipi, counts, ultimaVisione, plays }>` |
| `profiloHaCronologiaReale` ([`seeds.js:54`](../src/library/seeds.js#L54)) | `(historyDocs)` | `boolean` |
| `risolviAddonUuid` ([`seeds.js:66`](../src/library/seeds.js#L66)) | `{ userId, user }` | `Promise<string \| null>` |
| `toSeedMediaType` ([`seeds.js:21`](../src/library/seeds.js#L21)) | `(type)` | `'tv' \| 'movie'` |
| `normalizeSeedId` ([`seeds.js:25`](../src/library/seeds.js#L25)) | `(rawId)` | `string \| null` |
| `getSeedTimestamp` ([`seeds.js:32`](../src/library/seeds.js#L32)) | `(...values)` | `number` (ms o `0`) |
| `keepMostRecentSeed` ([`seeds.js:41`](../src/library/seeds.js#L41)) | `(map, id, at)` | `void` (aggiorna `map`) |
| `leggiWatchlist` ([`reader.js:42`](../src/library/reader.js#L42)) | `{ addonUuid, catalogId?, type?, skip=0, limit=20 }` | `Promise<Object[]>` |
| `leggiTitolo` ([`reader.js:86`](../src/library/reader.js#L86)) | `{ addonUuid, itemId }` | `Promise<Object \| null>` |
| `trovaItemLibreria` ([`reader.js:118`](../src/library/reader.js#L118)) | `{ addonUuid, itemId }` | `Promise<Document \| null>` |
| `salvaItemLibreria` ([`reader.js:130`](../src/library/reader.js#L130)) | `(doc)` | `Promise<Document>` |
| `marcaRimossoLibreria` ([`reader.js:137`](../src/library/reader.js#L137)) | `{ addonUuid, itemId }` | `Promise<Document \| null>` |
| `leggiLibreria` ([`reader.js:151`](../src/library/reader.js#L151)) | `{ addonUuid, includeDuplicates=false }` | `Promise<Object[]>` |
| `contaDaConvertire` ([`reader.js:168`](../src/library/reader.js#L168)) | `{ addonUuid }` | `Promise<number>` |
| `storiaDi` / `cronologiaDi` ([`reader.js:180,197`](../src/library/reader.js#L180)) | `{ userId, profileId, limit=null }` | `Promise<Object[]>` |
| `backfillCronologia` ([`reader.js:202`](../src/library/reader.js#L202)) | `{ owner, targetContext }` | `Promise<void>` |
| `trovaCronologiaPerIds` ([`reader.js:237`](../src/library/reader.js#L237)) | `{ owner, context, tmdbIds }` | `Promise<Object[]>` |
| `scriviBatchCronologia` ([`reader.js:247`](../src/library/reader.js#L247)) | `(bulkOps)` | `Promise<BulkWriteResult \| null>` |
| `leggiItemPerStudi` ([`reader.js:256`](../src/library/reader.js#L256)) | `(addonUuid)` | `Promise<Object[]>` |
| `leggiLibreriaPerProfilo` ([`reader.js:275`](../src/library/reader.js#L275)) | `{ addonUuid }` | `Promise<Object[]>` |
| `ensureLibraryIndexesSafe` ([`reader.js:289`](../src/library/reader.js#L289)) | `()` | `Promise<void \| undefined>` |
| `leggiOrdineLibreria` ([`reader.js:306`](../src/library/reader.js#L306)) | `{ addonUuid, profileId='global' }` | `Promise<string[]>` |
| `salvaOrdineLibreria` ([`reader.js:341`](../src/library/reader.js#L341)) | `{ addonUuid, profileId='global', itemIds=[] }` | `Promise<string[]>` |
| `normalizeLibraryId` ([`identity.js:45`](../src/library/identity.js#L45)) | `(rawId)` | `string` |
| `normalizeTitle` ([`identity.js:60`](../src/library/identity.js#L60)) | `(raw)` | `string` |
| `normalizeLegacyPosterHost` ([`identity.js:73`](../src/library/identity.js#L73)) | `(poster, currentHost)` | `string` |
| `resolveCanonicalKeys` ([`identity.js:142`](../src/library/identity.js#L142)) | `(items=[])` | `Promise<Map<string, string \| null>>` |
| `planDuplicateMarks` ([`identity.js:213`](../src/library/identity.js#L213)) | `(items=[])` | `Promise<Map<string, string \| null>>` |
| `applyDuplicateMarks` ([`identity.js:345`](../src/library/identity.js#L345)) | `(addonUuid)` | `Promise<{ duplicates: number, cleared: number }>` |
| `ingestStremioData` ([`index.js:87`](../src/library/index.js#L87)) | `{ userId, profileId='global', addonUuid?, stremioData }` | `Promise<{ success: boolean, context?, error? }>` |
| `safeTraktFetchDetailed` ([`traktFetchers.js:19`](../src/library/traktFetchers.js#L19)) | `(endpoint, traktToken, limit=40, userObj=null)` | `Promise<{ items, available, reason }>` |
| `safeTraktFetch` ([`traktFetchers.js:105`](../src/library/traktFetchers.js#L105)) | `(endpoint, traktToken, limit=40, userObj=null)` | `Promise<Object[]>` |
| `fetchRecentHistory` ([`traktFetchers.js:110`](../src/library/traktFetchers.js#L110)) | `(traktToken, mediaType, limit=10, userObj=null)` | `Promise<Object[]>` |
| `fetchRecentRatings` ([`traktFetchers.js:114`](../src/library/traktFetchers.js#L114)) | `(traktToken, mediaType, limit=40, userObj=null)` | `Promise<Object[]>` |
| `isStremioSyncDueForUser` ([`syncRecommendations.js:18`](../src/library/syncRecommendations.js#L18)) | `(userConfig)` | `boolean` |
| `syncIncrementalRecommendations` ([`syncRecommendations.js:34`](../src/library/syncRecommendations.js#L34)) | `(userId, mediaType, traktToken, tmdbApiKey, context='global', userConfig=null)` | `Promise<boolean>` |
| `syncLibraryForUser` ([`LibrarySyncService.js:432`](../src/library/ingestion/LibrarySyncService.js#L432)) | `(userId)` | `Promise<void>` |
| `convertAll` ([`LibraryConverterService.js:63`](../src/library/ingestion/LibraryConverterService.js#L63)) | `(userId, hostUrl)` | `Promise<void>` |
| `previewWatchedLibrary` ([`libraryWatchedService.js:173`](../src/library/ingestion/libraryWatchedService.js#L173)) | `{ addonUuid }` | `Promise<{ count, items, totalRecords }>` |
| `removeWatchedLibrary` ([`libraryWatchedService.js:206`](../src/library/ingestion/libraryWatchedService.js#L206)) | `{ addonUuid, stremioAuthKey? }` | `Promise<{ success, count, removedItemsCount }>` |
| `findWatchedItems` ([`libraryWatchedService.js:115`](../src/library/ingestion/libraryWatchedService.js#L115)) | `(items=[])` | `{ visibleItems, allItemsToRemove, count }` |
| `resolveItemMediaType` ([`libraryMediaTypeResolution.js:73`](../src/library/ingestion/libraryMediaTypeResolution.js#L73)) | `(item, deps={})` | `'tv' \| 'movie' \| null` |
| `resolveTmdbIdentity` ([`libraryIdentityResolution.js:48`](../src/library/ingestion/libraryIdentityResolution.js#L48)) | `(rawId, deps={})` | `Promise<{ resolved, tmdbId, tmdbData, reason }>` |
| `getConversionState` ([`conversionStateMachine.js:133`](../src/library/ingestion/conversionStateMachine.js#L133)) | `(item)` | `'queued' \| 'converted' \| 'parked' \| 'excluded-removed' \| 'excluded-duplicate'` |
| `isParked` / `readConversionAttempts` / `isEligibleForConversion` ([`conversionStateMachine.js:121,108,150`](../src/library/ingestion/conversionStateMachine.js#L108-L152)) | `(item)` | `boolean` / `number` / `boolean` |
| `applyConversionAttempt` ([`conversionStateMachine.js:162`](../src/library/ingestion/conversionStateMachine.js#L162)) | `(item, outcome, options={})` | `{ conversionAttempts, parked, parkedAt, parkedReason, nextState }` |
| `unparkItem` ([`conversionStateMachine.js:203`](../src/library/ingestion/conversionStateMachine.js#L203)) | `(item=null)` | `{ conversionAttempts: 0, parkedAt: null, parkedReason: null }` |
| `summarizeParkedRun` ([`conversionStateMachine.js:217`](../src/library/ingestion/conversionStateMachine.js#L217)) | `(parked=[])` | `string \| null` |
| `evaluateConversionAdmission` / `selectConvertibleItems` ([`libraryConversionAdmission.js:35,64`](../src/library/ingestion/libraryConversionAdmission.js#L35-L66)) | `(item)` / `(items)` | `{ eligible: boolean, reason: string \| null }` / `Array` |
| `decideConversionOutcome` / `applyConversionOutcome` / `buildConversionState` / `summarizeUnresolvedRun` ([`libraryConversionOutcome.js:60,105,121,144`](../src/library/ingestion/libraryConversionOutcome.js#L60-L160)) | `(input)` / `(item, outcome)` / `(results)` / `(unresolved)` | `{ resolved, tmdbId, reason }` / `{ tmdbId, mapped, resolved, reason }` / `{ converted, unresolved }` / `string \| null` |

Costanti esportate in [`src/library/index.js:113-178`](../src/library/index.js#L113-L178): `SEED_SIGNAL_WEIGHTS`, `SEED_SIGNAL_LIMITS`, `SEED_RECENTI_QUANTI`, `WATCHLIST_PAGE_SIZE`, `LEGACY_APP_HOSTS`, `CONVERSION_STATES`, `MAX_CONVERSION_ATTEMPTS`, `PARKED_REASONS`. (Nota: `resolveLibraryContext`, definita a [`src/library/index.js:55-62`](../src/library/index.js#L55-L62), è interna al file e non esportata da `module.exports`).

---

## ⚙️ 3. L'Ingestione e la Macchina a Stati (`src/library/ingestion/`)

L'ingestione governa la sincronizzazione da Stremio e Trakt, la rimozione dei titoli visti e la risoluzione dei record non mappati verso TMDB.

### 3.1 La Macchina a Stati della Conversione (`conversionStateMachine.js`)
Non esiste una coda separata (es. su Redis) per la conversione della libreria: **la coda risiede nei documenti `UserLibraryItem` su MongoDB** in stato `QUEUED`. I lotti vengono prelevati da [`LibraryConverterService.convertAll`](../src/library/ingestion/LibraryConverterService.js#L63-L287) (`BATCH_SIZE = 500`, riga `60`) quando viene attivato da `POST /api/profilo/libreria` ([`src/api/profilo.js:356`](../src/api/profilo.js#L356)) o `POST /api/profilo/sincronizzazione` ([`src/api/profilo.js:570`](../src/api/profilo.js#L570)).

```
                 +-----------------------+
                 |        QUEUED         | <-----------+
                 | (mapped: false,       |             |
                 |  removed: false,      |             |
                 |  duplicateOf: null,   |             | unparkItem()
                 |  parkedAt: null)      |             | (reset dati)
                 +-----------+-----------+             |
                             |                         |
               +-------------+-------------+           |
               |                           |           |
       Risolto con successo        3 fallimenti        |
               |                           |           |
               v                           v           |
     +-------------------+       +-------------------+ |
     |     CONVERTED     |       |      PARKED       | +
     |  (mapped: true,   |       | (attempts >= 3,   |
     |   tmdbId: <id>)   |       |  parkedAt: Date)  |
     +-------------------+       +-------------------+
```

#### Gli Stati Formali (`CONVERSION_STATES`)
Definiti in [`src/library/ingestion/conversionStateMachine.js:89-95`](../src/library/ingestion/conversionStateMachine.js#L89-L95) e valutati in `getConversionState` ([`:133-142`](../src/library/ingestion/conversionStateMachine.js#L133-L142)) nell'ordine seguente:
1. **`CONVERTED`** (`'converted'`): `mapped: true`. Stato terminale positivo; `applyConversionAttempt` azzera tentativi e campi di parcheggio.
2. **`EXCLUDED_REMOVED`** (`'excluded-removed'`): `removed: true`. Titolo rimosso dall'utente (soft-delete).
3. **`EXCLUDED_DUPLICATE`** (`'excluded-duplicate'`): `duplicateOf` valorizzato. Record secondario accorpato al primario.
4. **`PARKED`** (`'parked'`): `mapped: false` e `parkedAt` valorizzato (`isParked(item) === true`). Escluso dai lotti di conversione.
5. **`QUEUED`** (`'queued'`): tutti i requisiti precedenti sono falsi. `isEligibleForConversion(item)` ([`:150-152`](../src/library/ingestion/conversionStateMachine.js#L150-L152)) restituisce `true`.

#### Ammissione, Risoluzione, Tentativi e Parcheggio
- **Ammissione** ([`src/library/ingestion/libraryConversionAdmission.js:35-66`](../src/library/ingestion/libraryConversionAdmission.js#L35-L66)): `evaluateConversionAdmission` applica in forma pura i quattro motivi di esclusione `EXCLUSION_REASONS` (`'already-mapped'`, `'removed'`, `'duplicate'`, `'parked'`). `LibraryConverterService.convertAll` ([`:82-92`](../src/library/ingestion/LibraryConverterService.js#L82-L92)) pre-filtra con query MongoDB `{ addonUuid, mapped: false, removed: false, duplicateOf: null, parkedAt: null }` e poi applica `selectConvertibleItems`.
- **Risoluzione identità** ([`src/library/ingestion/libraryIdentityResolution.js:48-116`](../src/library/ingestion/libraryIdentityResolution.js#L48-L116)): `resolveTmdbIdentity` gestisce `tmdb:...` (`'prefix'`), `tt...` (`'search-hit'` via TMDB `/find`) e `kitsu:...` (`'kitsu-map'` via `animeMappingStore` in RAM). I motivi di mancata risoluzione sono `'not-found'` e `'unsupported'` (es. prefissi non gestiti come `anilist:` o `mal:`).
- **Risoluzione tipo e regola di blocco** ([`src/library/ingestion/libraryMediaTypeResolution.js:73-223`](../src/library/ingestion/libraryMediaTypeResolution.js#L73-L223)): `resolveItemMediaType` determina `'movie'` o `'tv'` da tipo nativo, `identity.mediaType`, prefissi `tmdb:tv:`/`tmdb:movie:` nell'id o nelle immagini, oppure da `animeMappingStore`; **non tira mai a indovinare**. Se `tmdbId` è presente ma `mediaType` è `null`, `LibraryConverterService` ([`:149-153`](../src/library/ingestion/LibraryConverterService.js#L149-L153)) forza l'esito non risolto con motivo `'ambiguous-type'` (`OUTCOME_REASONS.AMBIGUOUS_TYPE`).
- **Esito persistito** ([`src/library/ingestion/libraryConversionOutcome.js:60-112`](../src/library/ingestion/libraryConversionOutcome.js#L60-L112)): `decideConversionOutcome` e `applyConversionOutcome` garantiscono che un item non risolto resti `mapped: false` (eleggibile al giro successivo fino al parcheggio).
- **Tentativi e parcheggio** ([`src/library/ingestion/conversionStateMachine.js:86`](../src/library/ingestion/conversionStateMachine.js#L86), [`:162-194`](../src/library/ingestion/conversionStateMachine.js#L162-L194)): `MAX_CONVERSION_ATTEMPTS = 3`. Al terzo fallimento consecutivo `applyConversionAttempt` imposta `parked: true`, `parkedAt: new Date()`, `parkedReason` (`'not-found'`, `'unsupported'`, `'ambiguous-type'`, oppure `'senza-approfondimenti'` se assente).
- **Ritorno in coda (`unparkItem`)** ([`src/library/ingestion/conversionStateMachine.js:203-209`](../src/library/ingestion/conversionStateMachine.js#L203-L209)): resetta `{ conversionAttempts: 0, parkedAt: null, parkedReason: null }`.
- **Chi legge `parkedAt`**: `isParked` (`conversionStateMachine.js:121`), `evaluateConversionAdmission` (`libraryConversionAdmission.js:51`), `LibraryConverterService.convertAll` (`:90`) e `leggiTitolo` (`reader.js:110`). La facciata [`libraryConversionRetry.js`](../src/library/ingestion/libraryConversionRetry.js) ri-esporta le funzioni di retry da `conversionStateMachine.js`.
- **Costanti operative della coda di conversione, rimozione e fetch Trakt**:
  - `BATCH_SIZE = 500` ([`LibraryConverterService.js:60`](../src/library/ingestion/LibraryConverterService.js#L60)); pausa anti-rate-limit tra item `200` ms ([`LibraryConverterService.js:253`](../src/library/ingestion/LibraryConverterService.js#L253)); timeout push `datastorePut` `15000` ms ([`LibraryConverterService.js:267`](../src/library/ingestion/LibraryConverterService.js#L267)).
  - `MAX_CONVERSION_ATTEMPTS = 3` ([`conversionStateMachine.js:86`](../src/library/ingestion/conversionStateMachine.js#L86)).
  - `STREMIO_PUSH_CHUNK_SIZE = 100` ([`libraryWatchedService.js:37`](../src/library/ingestion/libraryWatchedService.js#L37)); timeout `datastorePut` `15000` ms ([`libraryWatchedService.js:233`](../src/library/ingestion/libraryWatchedService.js#L233)).
  - `PROACTIVE_REFRESH_WINDOW_MS = 60 * 60 * 1000` (1 ora, [`traktFetchers.js:29`](../src/library/traktFetchers.js#L29)); timeout HTTP Trakt `10000` ms ([`traktFetchers.js:61`](../src/library/traktFetchers.js#L61)); `fetchRecentHistory` default `10` ([`traktFetchers.js:110`](../src/library/traktFetchers.js#L110), invocato con `40` da [`syncRecommendations.js:58`](../src/library/syncRecommendations.js#L58)); `fetchRecentRatings` default `40` ([`traktFetchers.js:114`](../src/library/traktFetchers.js#L114)).
  - `WATCHLIST_PAGE_SIZE = 20` ([`reader.js:13`](../src/library/reader.js#L13)).

### 3.2 I Write Path di Ingestione (`ingestStremioData`, `LibrarySyncService`, `libraryWatchedService`, Trakt)
- **`ingestStremioData`** ([`src/library/index.js:87-105`](../src/library/index.js#L87-L105)): punto di ingresso unico per i dati scaricati da Stremio (invocato da [`syncAllStremioData`](../src/stremio/collection.js#L162)):
  1. Risolve `{ userId, profileId, addonUuid }` tramite `resolveLibraryContext`.
  2. Ingerisce `liked`, `loved` e `library` in `WatchHistory` tramite `ProfileBuilder.syncStremioData` ([`src/profile/ProfileBuilder.js:263`](../src/profile/ProfileBuilder.js#L263)).
  3. Se presenti `addonUuid` e `stremioData.library`, invoca `LibrarySyncService.syncLibraryForUser` su `UserLibraryItem`.
- **`LibrarySyncService`** ([`src/library/ingestion/LibrarySyncService.js`](../src/library/ingestion/LibrarySyncService.js)): oltre al sync da Stremio (`syncLibraryForUser`, `:432`), esegue `deduplicateUserLibrary` (`:377`, tramite `UserLibraryItem.collection` grezza per supportare `_id` stringa legacy), `repairStoredItemIds` (`:174`), `preserveExistingPosters` (`:102`), `normalizeSyncPosterHosts` (`:246`), `refreshSyncPosters` (`:285`) e `applyDuplicateMarks`.

> [!NOTE]
> `LibrarySyncService.syncTraktLibraryForUser` ([`src/library/ingestion/LibrarySyncService.js:558-559`](../src/library/ingestion/LibrarySyncService.js#L558-L559)) fa riferimento a `UserAccount` senza che `UserAccount` sia importato nel file (il modulo usa `accountDi` da `../../configurazione` alla riga 1).

- **`libraryWatchedService`** ([`src/library/ingestion/libraryWatchedService.js`](../src/library/ingestion/libraryWatchedService.js)): azione sincrona per rimuovere i titoli visti dalla libreria (`previewWatchedLibrary` a `:173`, `removeWatchedLibrary` a `:206`). Usa solo lo stato Stremio (`state.timesWatched > 0` o `state.flaggedWatched === 1`), segue tutti i record del gruppo `duplicateOf`, applica soft-delete (`removed: true`) + push su Stremio `datastorePut` a blocchi di 100 con `_mtime` monotono crescente (`freshRemovalMtime`), e non tocca `WatchHistory`.
- **Trakt e sync incrementale** ([`src/library/traktFetchers.js`](../src/library/traktFetchers.js), [`src/library/syncRecommendations.js`](../src/library/syncRecommendations.js)): `safeTraktFetchDetailed` esegue fetch con refresh proattivo (entro 1 ora dalla scadenza) e reattivo (`401`/`403`) dei token; `syncIncrementalRecommendations` coordina l'eventuale sync Stremio periodico (`isStremioSyncDueForUser`), legge storia e rating Trakt, aggiorna `WatchHistory` tramite `ProfileBuilder.syncUserHistory` e aggiorna `TasteProfile.lastUpdated` via `touchTasteProfile`.

### 3.3 Rapporto con i Poster e la Coda ERDB
- **Confine dichiarato**: i file di generazione e coda asincrona dei poster (`src/posters/posterDaEvento.js`, `src/posters/drenaPoster.js`, `src/posters/drenaCodaPoster.js`, `scripts/push-diff-in-coda.js`) **non appartengono** al modulo Libreria.
- **Comportamento attuale**: `src/library/` non scrive sulla coda Redis dei poster (verifica statica su `src/library/` con `rg -n "posterDaEvento|drenaPoster|drenaCodaPoster|codaPoster|rpush|lpush|redis" src/library/`: **0 match**). Durante la conversione (`LibraryConverterService.js:207`) e il sync (`LibrarySyncService.js:292,491`), la libreria risolve gli URL tramite [`src/posters/posterResolver.js`](../src/posters/posterResolver.js) e riallinea eventuali URL composti tramite [`src/posters/libraryPosterRefresh.js`](../src/posters/libraryPosterRefresh.js).
