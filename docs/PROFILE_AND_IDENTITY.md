# Modulo Profilo e Modulo Configurazione: Modalità, Identità e Chiavi

Questo documento descrive i domini **Profilo** ([src/profile/](../src/profile/)) e **Configurazione Utente** ([src/configurazione/](../src/configurazione/)) per chi lavora su autenticazione, chiavi API, contesto di richiesta, modalità di profilo, Esplora e freschezza dei dati utente. Spiega i confini fra i tre moduli (`library`, `profile`, `configurazione`), la risoluzione del contesto a tre chiavi, le cinque modalità e la risoluzione di chiavi API e credenziali Trakt.

---

## 1. Confini tra i moduli e proprietà dei documenti

L'architettura separa i dati dell'utente in tre domini distinti, ciascuno con una porta pubblica esplicita:

| Modulo | Cosa possiede | Porta pubblica | Modelli posseduti | Vietato importare da fuori |
|---|---|---|---|---|
| **Libreria** ([`src/library/`](../src/library/)) | Fatti oggettivi (watchlist, cronologia, voti/segnali, ordine manuale, stato conversione TMDB) | [`src/library/index.js`](../src/library/index.js) | [`WatchHistory`](../src/library/models/WatchHistory.js), [`UserLibraryItem`](../src/library/models/UserLibraryItem.js), [`UserLibraryOrder`](../src/library/models/UserLibraryOrder.js) | I modelli in `src/library/models/` e i sottomoduli interni (vedi [LIBRARY_MODULE.md](LIBRARY_MODULE.md)) |
| **Profilo** ([`src/profile/`](../src/profile/)) | Contesto unico, modalità e leve, Esplora e cataloghi attivi per modo, UI state, deduzioni legacy (`TasteProfile`, staleness, scoring), impressioni | [`src/profile/index.js`](../src/profile/index.js) | [`ProfileUiState`](../src/profile/models/ProfileUiState.js); governa `AddonConfig.profiles[]` e `TasteProfile` | `ProfileUiState` (0 import esterni verificati); i consumatori dovrebbero passare dalle porte dichiarate |
| **Configurazione** ([`src/configurazione/`](../src/configurazione/)) | Identità account (`userId`, `addonUuid`), chiavi API, motivi di degrado, credenziali e stato Trakt | [`src/configurazione/index.js`](../src/configurazione/index.js) | [`UserAccount`](../src/models/UserAccount.js) | `src/models/UserAccount.js`, `door.js`, `chiavi.js`, letture dirette di `process.env.*_API_KEY` |

### 1.1 Regole di proprietà verificate da test (`tests/proprietaDocumenti.test.js`)

Il test statico [`tests/proprietaDocumenti.test.js`](../tests/proprietaDocumenti.test.js) controlla l'intero albero `src/` imponendo tre vincoli:

1. **Proprietà esclusiva di `UserAccount`** ([`tests/proprietaDocumenti.test.js:40-70`](../tests/proprietaDocumenti.test.js#L40-L70)): nessun file fuori da `src/configurazione/door.js` e `src/models/UserAccount.js` può importare `models/UserAccount`. Una verifica statica su `src/` conferma **0 import** di `door.js` o `chiavi.js` dall'esterno (tutti passano da [`src/configurazione/index.js`](../src/configurazione/index.js)); l'unico altro accesso a `UserAccount` è l'import relativo `./UserAccount` dentro [`src/models/UserConfig.js:14`](../src/models/UserConfig.js#L14) per il salvataggio/lettura *Two-Table Split*.
2. **Nessuna lettura diretta di `process.env.*_API_KEY`** ([`tests/proprietaDocumenti.test.js:149-170`](../tests/proprietaDocumenti.test.js#L149-L170)): l'unico punto autorizzato a leggere chiavi API dall'ambiente è [`src/configurazione/chiavi.js`](../src/configurazione/chiavi.js) (0 occorrenze fuori da `src/configurazione/`).
3. **Allowlist su `AddonConfig.profiles[]`** ([`tests/proprietaDocumenti.test.js:72-147`](../tests/proprietaDocumenti.test.js#L72-L147)): gli accessi a `.profiles` di `AddonConfig`/`userConfig` fuori da `src/profile/` sono limitati all'allowlist esplicita (`src/models/`, `src/api/`, `src/stremio/`, `src/infra/helpers.js`, `src/library/reader.js` per il fallback `libraryOrder`, `src/pool/index.js` per `selectedPresets`).

### 1.2 Stato reale degli import verso `src/profile/` e modelli in `src/models/`

- **Modelli condivisi in `src/models/`**: [`AddonConfig.js`](../src/models/AddonConfig.js), [`UserAccount.js`](../src/models/UserAccount.js), [`UserConfig.js`](../src/models/UserConfig.js), [`TasteProfile.js`](../src/models/TasteProfile.js), [`ImdbToTmdbMapping.js`](../src/models/ImdbToTmdbMapping.js), [`RecommendationImpression.js`](../src/models/RecommendationImpression.js), [`SystemLog.js`](../src/models/SystemLog.js) e [`UserCredentials.js`](../src/models/UserCredentials.js).

| Modello (`file:riga`) | Collezione Mongo | Campi chiave | Indici |
|---|---|---|---|
| `AddonConfig` ([`AddonConfig.js:173`](../src/models/AddonConfig.js#L173)) | `addonconfigs` | `uuid`, `profiles[].id/modo`, `config.activeProfileId/activeModo/cataloghi/sliders` | `uuid: 1` (`unique: true`, [`:72`](../src/models/AddonConfig.js#L72)) |
| `UserAccount` ([`UserAccount.js:69`](../src/models/UserAccount.js#L69)) | `useraccounts` | `userId`, `email`, `addonUuid`, `apiKeys`, `trakt` | `userId: 1` (`unique`, [`:17`](../src/models/UserAccount.js#L17)), `email: 1` (`unique`, [`:18`](../src/models/UserAccount.js#L18)), `addonUuid: 1` (`unique`, [`:21-26`](../src/models/UserAccount.js#L21-L26)) |
| `UserCredentials` ([`UserCredentials.js:17`](../src/models/UserCredentials.js#L17)) | `usercredentials` | `userId`, `passwordHash` | `userId: 1` (`unique`, [`:11`](../src/models/UserCredentials.js#L11)) |
| `TasteProfile` ([`TasteProfile.js:52`](../src/models/TasteProfile.js#L52)) | `tasteprofiles` | `owner`, `context` (default `'global'`), `compiledVectors`, `syncStatus`, `lastUpdated` | `owner: 1` ([`:7`](../src/models/TasteProfile.js#L7)), `context: 1` ([`:14`](../src/models/TasteProfile.js#L14)), `{ owner: 1, context: 1 }` (`unique`, [`:50`](../src/models/TasteProfile.js#L50)) |
| `ImdbToTmdbMapping` ([`ImdbToTmdbMapping.js:22`](../src/models/ImdbToTmdbMapping.js#L22)) | `imdbtotmdbmappings` | `imdbId`, `tmdbId`, `type` | `imdbId: 1` (`unique`, [`:7-8`](../src/models/ImdbToTmdbMapping.js#L7-L8)) |
| `RecommendationImpression` ([`RecommendationImpression.js:32`](../src/models/RecommendationImpression.js#L32)) | `recommendationimpressions` | `owner`, `profileId`, `catalogId`, `tmdbId`, `seenDates` | `owner: 1` ([`:7`](../src/models/RecommendationImpression.js#L7)), `profileId: 1` ([`:12`](../src/models/RecommendationImpression.js#L12)), `catalogId: 1` ([`:17`](../src/models/RecommendationImpression.js#L17)), `tmdbId: 1` ([`:22`](../src/models/RecommendationImpression.js#L22)), `{ owner: 1, profileId: 1, catalogId: 1, tmdbId: 1 }` (`unique`, [`:30`](../src/models/RecommendationImpression.js#L30)) |
| `SystemLog` ([`SystemLog.js:31`](../src/models/SystemLog.js#L31)) | `systemlogs` | `context`, `message`, `level`, `expiresAt` | `context: 1` ([`:7`](../src/models/SystemLog.js#L7)), `level: 1` ([`:17`](../src/models/SystemLog.js#L17)), `expiresAt` (TTL `expires: 0`, [`:25`](../src/models/SystemLog.js#L25)) |
| `UserConfig` ([`UserConfig.js:17`](../src/models/UserConfig.js#L17)) | *(nessuna collezione propria)* | Facade *Two-Table Split* (`UserAccount` + `AddonConfig`), OCC su `configVersion` (`MAX_RETRIES = 3`, [`:36`](../src/models/UserConfig.js#L36)) | Delegati a `UserAccount` e `AddonConfig` |
| `ProfileUiState` (`src/profile/models/`, [`ProfileUiState.js:23`](../src/profile/models/ProfileUiState.js#L23)) | `profileuistates` | `addonUuid`, `profileId` (default `'global'`), `selectedPresets`, `catalogOrder`, `newPrompts`, `heroPresetsInitialized` | `addonUuid: 1` ([`:11`](../src/profile/models/ProfileUiState.js#L11)), `{ addonUuid: 1, profileId: 1 }` (`unique`, [`:21`](../src/profile/models/ProfileUiState.js#L21)) |

> [!NOTE]
> `UserCredentials` ([`src/models/UserCredentials.js`](../src/models/UserCredentials.js)) non è importato da alcun modulo in `src/`: il login applicativo delega direttamente a Stremio (`POST /api/login` in [`src/api/auth/index.js:89`](../src/api/auth/index.js#L89)), quindi `UserCredentials` e `UserAccount.passwordHash` sono residui di schema non letti a runtime.

- **Sottomoduli di `src/profile/` importati direttamente**: mentre `src/configurazione/` è consumato al 100% dalla sua porta, diversi moduli esterni importano ancora file interni di `src/profile/` (in parte perché simboli come `elencaModi`, `attivaModo`, `elencaEsplora`, `attivaCatalogo`, `riordinaCataloghi`, `leggiImpressioniRecenti`, `modiAbilitati`, `leggiModoAttivo`, `cataloghiDelModo`, `conformeAlModo`, `selettoriDaLeve`, `normalizzaModo` non sono ri-esportati da [`src/profile/index.js`](../src/profile/index.js)):
  - `../profile/modo` da [`src/anime/politica.js:90`](../src/anime/politica.js#L90), [`src/api/configurazione.js:60`](../src/api/configurazione.js#L60), [`src/api/profilo.js:99`](../src/api/profilo.js#L99), [`src/api/stremio.js:180`](../src/api/stremio.js#L180), [`src/cache/shelfKey.js:35`](../src/cache/shelfKey.js#L35), [`src/library/reader.js:27`](../src/library/reader.js#L27), [`src/models/UserConfig.js:16`](../src/models/UserConfig.js#L16), [`src/pool/index.js:28`](../src/pool/index.js#L28), [`src/stremio/catalogHandler.js:124`](../src/stremio/catalogHandler.js#L124), [`src/stremio/fingerprint.js:2`](../src/stremio/fingerprint.js#L2), [`src/stremio/manifest.js:131`](../src/stremio/manifest.js#L131).
  - `../profile/attivazioneModi` e `../profile/cataloghiEsplora` da [`src/api/profilo.js:104-235`](../src/api/profilo.js#L104-L235).
  - `../profile/impressions` da [`src/pool/impressioni.js:27`](../src/pool/impressioni.js#L27).
  - `../profile/context` da [`src/library/index.js:53`](../src/library/index.js#L53) e [`src/stremio/hybridServing.js:32`](../src/stremio/hybridServing.js#L32) (anche se `contestoDi` è esposto da `src/profile/index.js`).
  - `../profile/ProfileBuilder` da [`src/library/index.js:94`](../src/library/index.js#L94) e [`src/library/syncRecommendations.js:71`](../src/library/syncRecommendations.js#L71); `../profile/profileStaleness` da [`src/library/syncRecommendations.js:8`](../src/library/syncRecommendations.js#L8).
- Infine, [`src/profile/index.js:39`](../src/profile/index.js#L39) destruttura `attivaProfilo` da `./door`, ma `door.js` non esporta quel simbolo (i comandi liberi `creaProfilo`/`rinominaProfilo`/`eliminaProfilo` non esistono più con il modello a modalità fisse).

---

## 2. Il contesto unico a tre chiavi e la porta del profilo

Il modulo Profilo risolve **una volta sola al bordo della richiesta** l'oggetto di contesto che scende verso pool, `catalogHandler` e costruzione delle chiavi di cache, impedendo che la chiave di cache e il contenuto servito divergano.

```
[Richiesta Stremio / Anteprima]
        |
        v  (bordo: api/stremio.js, api/configurazione.js, stremio/hybridServing.js)
  contestoDi({ userId, profileId?, addonUuid?, richiesta?, user? })
        |
        +---> risolvi addonUuid / userId via configurazione (accountDi / accountPerAddonUuid)
        +---> profiloDi() -> profilo grezzo (invariante: almeno 'global')
        +---> se MODI_ABILITATI=1: derivaLeve(modoAttivo) + selettoriDaLeve(leve)
        |     altrimenti: selettoriEffettivi(rawProfile, richiesta)
        |
        v
  { userId, profileId, addonUuid, selettoriEffettivi, kidsMode, sliders, [onlyIta], [modo, leve] }
```

### 2.1 Risoluzione di `contestoDi` e comportamento su chiavi mancanti o DB assente
Implementata in [`src/profile/context.js:44-133`](../src/profile/context.js#L44-L133):
1. **Coordinate `{ userId, profileId, addonUuid }`**: se manca `addonUuid` ma è presente `userId`, interroga `accountDi(userId)`; se manca `userId` ma è presente `addonUuid`, interroga `accountPerAddonUuid(addonUuid)`. Eventuali errori DB sono assorbiti (`catch`) lasciando la chiave mancante a `null`.
2. **Profilo grezzo (`profiloDi`)** ([`src/profile/door.js:262-303`](../src/profile/door.js#L262-L303)):
   - Se `uuid` manca o la query su `AddonConfig` fallisce o l'array `profiles` è vuoto, restituisce `defaultGlobalProfile()` (`{ id: 'global', name: 'Generale', catalogs: [], settings: { kidsMode: false, onlyIta: false, typeSelectors: {} }, raw_ui_state: {} }`, [`door.js:24-36`](../src/profile/door.js#L24-L36)).
   - Anche `profiliDi(userId, addonUuid)` ([`door.js:233-253`](../src/profile/door.js#L233-L253)) garantisce l'invariante «almeno uno» restituendo `[defaultGlobalProfile()]` invece di `[]`.
   - Quando `MODI_ABILITATI=1`, `profiloDi` allega `vista.modo = leggiModoAttivo(addonConfig)`.
3. **Profilo attivo (`risolviProfiloAttivo`)** ([`src/profile/door.js:50-81`](../src/profile/door.js#L50-L81), alias `resolveActiveProfileId`): con `MODI_ABILITATI=1` restituisce l'`id` della casella corrispondente a `leggiModoAttivo`; altrimenti segue la precedenza `requested -> activeFromConfig -> profiles[0].id -> 'global'`.
4. **Leve, `kidsMode`, `onlyIta` e `sliders`**:
   - Con `MODI_ABILITATI=1`, `kidsMode` e `selettoriEffettivi` derivano esclusivamente da `derivaLeve(modoAttivo)`: la richiesta non può sovrascriverli ([`context.js:77-94`](../src/profile/context.js#L77-L94)).
   - Con `MODI_ABILITATI` spento, `selettoriEffettivi(profilo, richiesta)` ([`src/profile/selettoriEffettivi.js:25-61`](../src/profile/selettoriEffettivi.js#L25-L61)) riceve `profilo` (legge `profilo.settings?.typeSelectors || profilo.typeSelectors || {}` alla riga `:35` e `kidsMode` alle righe `:41-42`) e `richiesta` (legge `richiesta.typeSelectors` alle righe `:30-32` e `kidsMode`/`isKidsMode` alle righe `:39-40`), restituendo `{ ...profileSelectors, ...requestSelectors, anime: animePolicy }` ([`:56-60`](../src/profile/selettoriEffettivi.js#L56-L60)) con `animePolicy = requestSelectors.anime || profileSelectors.anime || ANIME_POLICY_MODES.NEUTRAL` ([`:46-53`](../src/profile/selettoriEffettivi.js#L46-L53)). *Nota*: `isKidsMode` viene calcolato alle righe `:38-43` ma **non** viene emesso nell'oggetto ritornato da `selettoriEffettivi`; nel contesto unificato `kidsMode` è risolto ed esposto separatamente da `contestoDi` ([`context.js:88-94,122`](../src/profile/context.js#L88-L94)).
   - In uscita viene esposto un solo nome, `sliders` (la richiesta ha precedenza per l'anteprima; altrimenti `opzioniGrafoDi` con fallback sui vecchi campi del profilo).
5. **Stato UI del profilo (`ProfileUiState`)**: [`leggiUiState`](../src/profile/door.js#L108-L164), [`salvaUiState`](../src/profile/door.js#L175-L204) e [`selectedPresetsDi`](../src/profile/door.js#L213-L222) gestiscono `selectedPresets`, `catalogOrder`, `newPrompts` e `heroPresetsInitialized` sul modello [`ProfileUiState`](../src/profile/models/ProfileUiState.js) con fallback di lettura e mirroring transizionale su `AddonConfig.profiles.$.raw_ui_state`. Inoltre `ignoraPresetLegacy` ([`context.js:152-155`](../src/profile/context.js#L152-L155)) filtra i vecchi ID hero ritirati elencati in `LEGACY_HERO_IDS`.

> [!IMPORTANT]
> **Risoluzione al bordo e chiavi di cache**: [`src/api/stremio.js:181-189`](../src/api/stremio.js#L181-L189), [`src/api/configurazione.js:80-87`](../src/api/configurazione.js#L80-L87) e [`src/stremio/hybridServing.js:39-47`](../src/stremio/hybridServing.js#L39-L47) invocano `contestoDi` all'ingresso. In [`src/api/stremio.js:185`](../src/api/stremio.js#L185), con `MODI_ABILITATI=1`, `profileId` passato a `contestoDi` è `undefined` proprio perché vinca la modalità attiva dell'account.

---

## 3. Le cinque modalità di profilo (`modo.js`, `attivazioneModi.js`, `selettoriEffettivi.js`)

Il passaggio da "profili multipli come persone" a "un account con cinque modalità mutuamente esclusive" è governato da [`src/profile/modo.js`](../src/profile/modo.js) e [`src/profile/attivazioneModi.js`](../src/profile/attivazioneModi.js) dietro il feature flag `MODI_ABILITATI`.

- **Lettura dinamica del flag** (`modiAbilitati`, [`src/profile/modo.js:44-48`](../src/profile/modo.js#L44-L48)): vale `true` solo se `process.env.MODI_ABILITATI?.trim() === '1'`. Viene letto a ogni chiamata (non una volta al caricamento del modulo) così i test e i cambi di configurazione non richiedono riavvii.

### 3.1 Le cinque modalità e le leve derivate

Le modalità sono fisse e mutuamente esclusive (`MODI = ['generale', 'film', 'serie', 'anime', 'bambini']`, [`src/profile/modo.js:27`](../src/profile/modo.js#L27)): esiste un solo `config.activeModo` (e il corrispondente `config.activeProfileId`) su `AddonConfig`. Nessuna modalità può essere duplicata o rinominata nel tipo: l'unico campo personalizzabile sulla casella è `emoji` (`NOMI_MODI`, [`modo.js:51-57`](../src/profile/modo.js#L51-L57)).

La funzione pura `derivaLeve(modo)` ([`src/profile/modo.js:106-113`](../src/profile/modo.js#L106-L113)) e `selettoriDaLeve(leve)` ([`modo.js:90-97`](../src/profile/modo.js#L90-L97)) traducono il modo nei parametri tecnici di filtraggio:

| Modalità (`modo`) | Nome (`NOMI_MODI`) | `medium` (`LEVE_PER_MODO`) | `anime` | `kids` | `selettoriDaLeve` | Filtro sui semi del grafo (`src/pool/index.js`) |
|---|---|---|---|---|---|---|
| `generale` | Generale | `null` | `'neutral'` | `false` | `{ film: true, serie: true, anime: 'neutral' }` | Tutta la storia |
| `film` | Film | `'movie'` | `'exclude'` | `false` | `{ film: true, serie: false, anime: 'exclude' }` | Solo film non-anime (`animePolicy === 'exclude'` esclude semi anime) |
| `serie` | Serie | `'series'` | `'exclude'` | `false` | `{ film: false, serie: true, anime: 'exclude' }` | Solo serie non-anime (`animePolicy === 'exclude'` esclude semi anime) |
| `anime` | Anime | `null` | `'only'` | `false` | `{ film: true, serie: true, anime: 'only' }` | Tutta la storia (inclusi non-anime, vedi nota sotto) |
| `bambini` | Bambini | `null` | `'neutral'` | `true` | `{ film: true, serie: true, anime: 'neutral' }` | Storia filtrata per bambini + blacklist/certificazioni |

Definizioni e attivazione/disattivazione per modalità (`MODI` a [`src/profile/modo.js:27`](../src/profile/modo.js#L27), `NOMI_MODI` a [`modo.js:51-57`](../src/profile/modo.js#L51-L57), `LEVE_PER_MODO` a [`modo.js:66-72`](../src/profile/modo.js#L66-L72)):

| Modalità (`file:riga`) | Cosa attiva | Cosa disattiva |
|---|---|---|
| `generale` ([`modo.js:67`](../src/profile/modo.js#L67)) | Tutti i media (`film: true`, `serie: true`), `anime: 'neutral'`, tutti i cataloghi conformi in `config.cataloghi.generale` | Nessun filtro medium/anime/kids |
| `film` ([`modo.js:68`](../src/profile/modo.js#L68)) | Solo film (`medium: 'movie'`), `anime: 'exclude'`, cataloghi con `mediaSet.includes('film')` ([`modo.js:339-342`](../src/profile/modo.js#L339-L342)) | Serie (`serie: false`), titoli e semi anime ([`src/pool/index.js:312`](../src/pool/index.js#L312)) |
| `serie` ([`modo.js:69`](../src/profile/modo.js#L69)) | Solo serie (`medium: 'series'`), `anime: 'exclude'`, cataloghi con `mediaSet.includes('serie')` ([`modo.js:339-342`](../src/profile/modo.js#L339-L342)) | Film (`film: false`), titoli e semi anime ([`src/pool/index.js:312`](../src/pool/index.js#L312)) |
| `anime` ([`modo.js:70`](../src/profile/modo.js#L70)) | Solo cataloghi/candidati anime (`anime: 'only'`), `medium: null` (film + serie) | Cataloghi e candidati non anime ([`modo.js:336`](../src/profile/modo.js#L336)) |
| `bambini` ([`modo.js:71`](../src/profile/modo.js#L71)) | `kids: true` (blacklist 400 keyword + certificazioni), `grafo` e `watchlist` filtrati al serving ([`cataloghiEsplora.js:147`](../src/profile/cataloghiEsplora.js#L147)) | Preset e creazioni privi di `ePerBambini` ([`cataloghiEsplora.js:148`](../src/profile/cataloghiEsplora.js#L148)) |

> [!NOTE]
> **Semi in modalità Anime**: per decisione del ticket 11 (`profili-e-identita`), [`convertiSemiPerGrafo`](../src/pool/index.js#L311-L315) e l'aggiunta Trakt ([`src/pool/index.js:414-415`](../src/pool/index.js#L414-L415)) non scartano i semi non-anime quando `animePolicy === 'only'`: tutta la storia guida la diffusione sul grafo, mentre il filtro `anime: 'only'` restringe i candidati in uscita prima del taglio.

### 3.2 Cosa attivano e disattivano le modalità
- **Materializzazione e immutabilità**: `materializzaModi(addonConfig)` ([`src/profile/modo.js:187-208`](../src/profile/modo.js#L187-L208)) crea pigramente in memoria le caselle mancanti con ID `modo_<modo>` senza toccare i profili legacy già presenti. `applicaImmutabilitaModo` ([`modo.js:453-463`](../src/profile/modo.js#L453-L463)), chiamata da `UserConfig.saveUser` ([`src/models/UserConfig.js:160`](../src/models/UserConfig.js#L160)), impedisce qualsiasi modifica di `modo` su un profilo già persistito ignorando silenziosamente il cambio nel payload di salvataggio.
- **Risoluzione del modo attivo (`leggiModoAttivo`)** ([`src/profile/modo.js:258-277`](../src/profile/modo.js#L258-L277)): `config.activeModo` → `modo` del profilo puntato da `config.activeProfileId` → ponte legacy `modoDaSelettori` ([`:130-139`](../src/profile/modo.js#L130-L139)) → `'generale'`.
- **Conformità dei cataloghi (`conformeAlModo`)** ([`src/profile/modo.js:331-346`](../src/profile/modo.js#L331-L346)): verifica la congiunzione di `isCatalogConformant(catalog, { anime: leve.anime })` e — quando `leve.medium` non è `null` — `kind.mediaSet.includes('film' | 'serie')`. È applicata sia nella costruzione del manifest ([`src/stremio/manifest.js:162-163`](../src/stremio/manifest.js#L162-L163)) sia alla guardia d'ingresso delle richieste catalogo ([`src/stremio/catalogHandler.js:122-130`](../src/stremio/catalogHandler.js#L122-L130): risponde `{ metas: [] }`).
- **Cataloghi attivi per modo (`cataloghiDelModo`)** ([`src/profile/modo.js:304-319`](../src/profile/modo.js#L304-L319)): legge `config.cataloghi[modo]` ordinando per `ordine` crescente con tie-break sull'indice originale, rendendo deterministica l'impronta del manifest.
- **Cursori d'account (`sliders`)**: `leggiSliders`, `scriviSliders`, `slidersDelProfiloAttivo` e `opzioniGrafoDi` ([`src/profile/modo.js:361-438`](../src/profile/modo.js#L361-L438)) spostano `tonalita` e `notorieta` su `config.sliders` a livello account (con fallback di lettura sui vecchi valori del profilo attivo e mappatura verso le chiavi `cozy` / `canone` attese dal servizio grafo).
- **Attivazione e propagazione a Stremio (`attivazioneModi.js`)** ([`src/profile/attivazioneModi.js`](../src/profile/attivazioneModi.js)):
  - `elencaModi(addonConfig)` ([`:85-102`](../src/profile/attivazioneModi.js#L85-L102)) restituisce tutte e 5 le modalità con `nome`, `emoji`, `attivo` e `leve` (anche se non ancora materializzate su DB).
  - `attivaModo({ userId, addonUuid, modo })` ([`:115-173`](../src/profile/attivazioneModi.js#L115-L173)) valida il modo (`validaModo` solleva `ModoNonValidoError` 400 se sconosciuto), materializza le caselle mancanti, imposta `config.activeModo` e `config.activeProfileId`, ricalcola `buildManifestFingerprint` (che con `MODI_ABILITATI=1` include `activeModo` e `cataloghi`, [`src/stremio/fingerprint.js:266-273`](../src/stremio/fingerprint.js#L266-L273)), e se l'impronta cambia genera una nuova `configVersion` e imposta `pendingStremioResync: true`.
  - La rotta `POST /api/profilo/modi/attiva` ([`src/api/profilo.js:125-167`](../src/api/profilo.js#L125-L167)) esegue poi il push fire-and-forget verso Stremio Cloud (`updateStremioAddonCollection`). Poiché Stremio non ha push verso i client aperti, `attivaModo` espone `MESSAGGIO_PROPAGAZIONE` ([`attivazioneModi.js:32-34`](../src/profile/attivazioneModi.js#L32-L34)) avvisando l'utente di ricaricare o riavviare l'app se già aperta.
- **Modello di filtro Bambini**: nessun filtro sui generi; utilizza una lista nera congelata di **400 keyword** (`services/graph/data/keyword-bambini/blacklist.json`: 62 semi + 114 gruppo A + 224 gruppo B, che esclude 9.042 titoli su 76.497, 11,82% — misurato 11/2026) applicata **prima del taglio** nel grafo Python (`services/graph/kids.py`), combinata col filtro certificazioni e contenuto in [`src/catalog/kidsModeFilters.js`](../src/catalog/kidsModeFilters.js).

> **Superata il 09/11/2026** dal ticket 12 di `profili-e-identita` (commit `41c3e36e`): il DNA dell'account (`AddonConfig.dna` e pannello DNA & AI LAB) è stato ritirato. Restano i campi schema di retrocompatibilità in [`src/models/AddonConfig.js:110-124,163`](../src/models/AddonConfig.js#L110-L124) e la preservazione passiva in [`src/models/UserConfig.js:116-121,155,379`](../src/models/UserConfig.js#L116-L121), senza alcun calcolo attivo sul DNA.

---

## 4. Esplora e attivazione dei cataloghi (`cataloghiEsplora.js`)

[`src/profile/cataloghiEsplora.js`](../src/profile/cataloghiEsplora.js) è il lato server di Esplora e dei Cataloghi attivi, esposto dalle rotte autenticate `GET /api/profilo/cataloghi`, `POST /api/profilo/cataloghi/attiva` e `POST /api/profilo/cataloghi/ordine` in [`src/api/profilo.js:183-246`](../src/api/profilo.js#L183-L246) (attive solo con `MODI_ABILITATI=1`).

### 4.1 Perché Esplora è il luogo unico di attivazione
Centralizzando attivazione e ordinamento in `config.cataloghi[modo]`, Esplora, i Cataloghi attivi della dashboard, il manifest di Stremio ([`src/stremio/manifest.js:238`](../src/stremio/manifest.js#L238)) e la composizione degli scaffali leggono la stessa fonte di verità. Per i suggerimenti dinamici, `contestoEsplora` ([`cataloghiEsplora.js:183-209`](../src/profile/cataloghiEsplora.js#L183-L209)) chiama esattamente `resolveProfileShelves` (lo stesso resolver del manifest) protetto da un **timeout di 1 secondo** (`Promise.race` a righe `200-203`): se il grafo è lento, Esplora apre subito watchlist, creazioni e preset senza bloccare l'interfaccia mentre il calcolo continua in background per la cache.

### 4.2 Contratto esposto e regole di servibilità
1. **Elenco (`elencaEsplora(userConfig, modo)`)** ([`src/profile/cataloghiEsplora.js:277-318`](../src/profile/cataloghiEsplora.js#L277-L318)):
   - Restituisce `{ modo, gruppi, configVersion }`. I gruppi vuoti vengono **omessi** dall'oggetto `gruppi` (nessun array vuoto).
   - Ordine dei gruppi: `suggerimenti` (scaffali dal grafo), `watchlist` (`WATCHLIST_CATALOGS`), `creazioni` (`customCatalogs` con `isActive !== false`), `tutti` (preset da `getPresets()` ordinati per `ORDINE_TIPI = ['film', 'serie', 'anime', 'bambini']`, poi nome).
   - Forma di ogni voce (`voceDi`, [`cataloghiEsplora.js:234-262`](../src/profile/cataloghiEsplora.js#L234-L262)): `{ id, nome, tipo, media, stremioType, fonte, attivo, ordine }` (più `nomeFonte`, `confidenza`, `semiRappresentativi`, `semiMembri` quando `fonte === 'grafo'`).
   - Servibilità (`servibileNelModo`, `:136-149`, e `servibileWatchlist`, `:162-173`): verifica `conformeAlModo` (anime + medium) e `mediaDi(definizione)`; in modalità `bambini` (`leve.kids === true`), `grafo` e `watchlist` restano servibili perché filtrati al serving, mentre preset e creazioni sono ammessi solo se `ePerBambini` è vero (flag `kids`/`isKids` o categoria contenente `bambini`).
   - Se risultano ID attivi in `config.cataloghi[modo]` non più elencati (orfani dopo cambio regole), emette un `console.warn` esplicito (`:308-311`).

> [!IMPORTANT]
> **Trappola `tipo` vs `media` vs `stremioType`** ([`src/profile/cataloghiEsplora.js:211-250`](../src/profile/cataloghiEsplora.js#L211-L250)): `tipo` indica il gruppo UI (`film` / `serie` / `anime` / `bambini`), ma `anime` non è un medium. Uno scaffale anime di serie ha `tipo: 'anime'`, `media: 'series'` e `stremioType: 'series'`. Solo i cataloghi `watchlist` di tipo `anime` dichiarano `stremioType: 'anime'`; derivare `stremioType` da `tipo` mandava l'anteprima a chiedere `catalog/anime/...` su scaffali che il manifest dichiara `series`, ottenendo 0 titoli.

2. **Attivazione / disattivazione (`attivaCatalogo`)** ([`src/profile/cataloghiEsplora.js:406-451`](../src/profile/cataloghiEsplora.js#L406-L451)):
   - Idempotente: se lo stato non cambia non riscrive su DB e non bumpa `configVersion`.
   - I nuovi cataloghi attivati vengono accodati in fondo (`ordine: attive.length`).
   - Errori 400 dichiarati: `catalogo_non_valido`, `catalogo_non_servibile`, `modo_non_valido`.
3. **Riordino (`riordinaCataloghi`)** ([`src/profile/cataloghiEsplora.js:460-499`](../src/profile/cataloghiEsplora.js#L460-L499)):
   - Accetta un array `ids` che deve essere la permutazione esatta degli attivi della modalità (errori 400: `ordine_non_valido`, `ordine_duplicato`, `catalogo_non_attivo`, `ordine_incompleto`).
4. **Invalidazione manifest selettiva (`salvaCataloghi`)** ([`src/profile/cataloghiEsplora.js:349-398`](../src/profile/cataloghiEsplora.js#L349-L398)):
   - Ricalcola `manifestFingerprint`, bumpa `configVersion` e imposta `pendingStremioResync: true` **solo** se `modo === modoAttivoStretto(userConfig)`; modificare la lista di una modalità non attiva aggiorna `config.cataloghi.<modo>` senza invalidare il manifest corrente.

---

## 5. Identità, chiavi API e stato Trakt (`src/configurazione/`, `UserAccount.js`)

Il modulo Configurazione ([`src/configurazione/index.js`](../src/configurazione/index.js)) isola l'accesso a [`UserAccount`](../src/models/UserAccount.js) e governa chiavi API e blocco credenziali Trakt.

### 5.1 Modello Two-Table Split (`UserAccount` + `AddonConfig`)
- [`UserAccount`](../src/models/UserAccount.js) conserva `userId`, `email`, `addonUuid` (UUID v4), `apiKeys` (`stremio`, `tmdb`, più i campi legacy `trakt*`) e il blocco unificato `trakt` (`accessToken`, `refreshToken`, `expiresAt`, `status`).
- [`AddonConfig`](../src/models/AddonConfig.js) è anonimo (indicizzato per `uuid` = `UserAccount.addonUuid`, senza `userId`).
- [`UserConfig`](../src/models/UserConfig.js) esegue il join in lettura (`resolveUserConfig`, `:313-339`, con query parallele nel ramo UUID) e il salvataggio coordinato in scrittura (`saveUser`, `:35-304`, con Optimistic Concurrency Control su `config.configVersion`, max 3 tentativi).

### 5.2 Risoluzione delle chiavi e degrado (`chiavi.js`)
Definita in [`src/configurazione/chiavi.js`](../src/configurazione/chiavi.js):
- **Servizi ammessi (`SERVIZI`)** ([`:13-17`](../src/configurazione/chiavi.js#L13-L17)): `'tmdb'`, `'stremio'`, `'trakt'`.
- **`chiaveEffettiva({ account, servizio, richiesta, env })`** ([`:86-121`](../src/configurazione/chiavi.js#L86-L121)): funzione pura con precedenza rigorosa:
  1. `richiesta` (override esplicito per-request, ignorando stringhe vuote, `'null'` o `'undefined'`);
  2. `account.apiKeys[servizio]` (per `'trakt'`, usa come fallback `account.trakt.accessToken`);
  3. `env.TMDB_API_KEY` (solo per `servizio === 'tmdb'`);
  4. `null`.
- **`chiaveGlobale(servizio)`** ([`:62-69`](../src/configurazione/chiavi.js#L62-L69)): restituisce `process.env.TMDB_API_KEY || null` per `'tmdb'`, `null` per gli altri servizi; usata dai lavori offline/batch e dalle rotte di sistema ([`src/api/ricerca.js`](../src/api/ricerca.js), [`src/clients/trakt.js`](../src/clients/trakt.js)). Le rotte legacy `src/api/tmdb.js`, che la usavano, sono state rimosse il 04/12/2026.
- **Degrado quando la chiave manca**: `DIPENDENZE_SERVIZI` ([`:23-30`](../src/configurazione/chiavi.js#L23-L30)), `motivoAssenzaChiave(servizio)` ([`:39-42`](../src/configurazione/chiavi.js#L39-L42)) e `motivoDegradoFeature(feature)` ([`:50-53`](../src/configurazione/chiavi.js#L50-L53)) producono stringhe standardizzate come `'chiave_tmdb_assente'`. Nei consumatori attuali di `chiaveEffettiva`, l'assenza della chiave TMDB solleva un errore esplicito su [`catalogHandler.js:104-106`](../src/stremio/catalogHandler.js#L104-L106), mentre su `LibraryConverterService` / `trakt.js` / `meta.js` disabilita o salta le sole chiamate esterne verso TMDB mantenendo i dati locali. Le 6 feature censite in `DIPENDENZE_SERVIZI` ([`chiavi.js:23-30`](../src/configurazione/chiavi.js#L23-L30)) sono `ricerca_tmdb`, `ricerca_keyword`, `ricerca_persona`, `arricchimento_metadati`, `daemon_dump_tmdb`, `conversione_libreria` (tutte associate a `'tmdb'`); per `'stremio'` e `'trakt'`, `chiaveGlobale` restituisce sempre `null` ([`chiavi.js:62-69`](../src/configurazione/chiavi.js#L62-L69)) e `chiaveEffettiva` restituisce `null` se mancano sia `richiesta` sia il valore in `account` ([`chiavi.js:90-120`](../src/configurazione/chiavi.js#L90-L120)).

### 5.3 Porta account e gestione Trakt (`door.js`)
[`src/configurazione/door.js`](../src/configurazione/door.js) espone:
- Letture account: `accountDi` (`:51`), `accountPerAddonUuid` (`:70`), `contaAccount` (`:80`), `trovaAccountPerEmailOAuthKey` (`:97`).
- Credenziali e stato Trakt: `traktDi` (`:120-144`, legge `account.trakt` con fallback su `apiKeys.trakt*` e `traktStatus`), `segnaTraktInRinnovo` (`:152`), `segnaTraktOk` (`:173`), `segnaTraktDaRiautorizzare` (`:221`), `segnaTraktDegradato` (`:246`), `segnaTraktNonConfigurato` (`:288`), `salvaTraktCredenziali` (`:271`), `disconnettiTrakt` (`:307`). I metodi `segnaTrakt*` scrivono su `trakt.status` mantenendo la scrittura speculare transizionale sui campi `traktStatus` e `apiKeys.trakt*`. Il client [`src/clients/trakt.js`](../src/clients/trakt.js) non scrive mai direttamente su MongoDB.

---

## 6. Freschezza del profilo (`profileStaleness`), `ProfileBuilder` e impressioni

### 6.1 Quando un profilo è da ricalcolare e chi lo fa
La regola pura vive in [`src/profile/profileStaleness.js`](../src/profile/profileStaleness.js):
- **Intervalli**:
  - `PROFILE_SYNC_INTERVAL_MS = 12 * 60 * 60 * 1000` (**12 ore**, [`:18`](../src/profile/profileStaleness.js#L18)).
  - `STREMMIO_SYNC_INTERVAL_MS = 8 * 60 * 60 * 1000` (**8 ore**, default quando manca `nextSyncInterval`, [`:21`](../src/profile/profileStaleness.js#L21)).
- **Regola di confine**: sia `isProfileSyncDue(lastUpdated, now, intervalMs)` ([`:29-40`](../src/profile/profileStaleness.js#L29-L40)) sia `isStremioSyncDue(lastStremioSync, now, nextSyncInterval)` ([`:54-71`](../src/profile/profileStaleness.js#L54-L71)) restituiscono `true` se il timestamp è assente/invalido oppure se l'età è **strettamente maggiore** della soglia (`(nowMs - lastMs) > intervalMs`). Se `now` non è una data valida (`Number.isNaN(nowMs)`), entrambe restituiscono `false` ([`:37,62`](../src/profile/profileStaleness.js#L37)); se `nextSyncInterval` non è un numero finito positivo (`<= 0` o `NaN`), `isStremioSyncDue` ripiega su `STREMMIO_SYNC_INTERVAL_MS` ([`:66-68`](../src/profile/profileStaleness.js#L66-L68)).

**Catena effettiva di controllo e ricalcolo**:
1. **Trigger in lettura catalogo** ([`src/stremio/hybridServing.js:71-79`](../src/stremio/hybridServing.js#L71-L79)): se `TasteProfile` esiste (`getTasteProfile(userId, context)`) ed è scaduto secondo `isProfileSyncDue(profile.lastUpdated, new Date())`, avvia in background (non bloccante per la risposta corrente) [`syncIncrementalRecommendations`](../src/library/syncRecommendations.js#L34-L82).
2. **Sync incrementale (`src/library/syncRecommendations.js`)**:
   - Se `isStremioSyncDueForUser(userConfig)` è vero (`isStremioSyncDue` su `config.lastStremioSync` + `config.nextSyncInterval`), esegue `syncAllStremioData` → `ingestStremioData`.
   - Scarica le ultime visioni e rating da Trakt (`fetchRecentHistory`, `fetchRecentRatings`, limite 40) e li passa a [`ProfileBuilder.syncUserHistory`](../src/profile/ProfileBuilder.js#L87-L235).
   - Aggiorna `TasteProfile.lastUpdated` con [`touchTasteProfile`](../src/profile/profileContext.js#L48-L56) e, se ci sono modifiche (`synced === true`), invalida la voce `recommendations` nella cache ([`hybridServing.js:74-76`](../src/stremio/hybridServing.js#L74-L76)).
3. **Sync manuale da API** ([`src/api/profilo.js:539-578`](../src/api/profilo.js#L539-L578)): `POST /api/profilo/sincronizzazione` imposta `TasteProfile.syncStatus.isSyncing = true` e avvia in background `syncAllStremioData` e `LibraryConverterService.convertAll`.

### 6.2 `ProfileBuilder` e le regole di non-invenzione su `WatchHistory`
[`src/profile/ProfileBuilder.js`](../src/profile/ProfileBuilder.js) gestisce la scrittura della cronologia (`syncUserHistory` da Trakt, `syncStremioData` da Stremio) e l'aggiornamento di `syncStatus` su `TasteProfile` e `AddonConfig` (`_updateSyncStatus`, [`:48-82`](../src/profile/ProfileBuilder.js#L48-L82)):
- **Copia unica**: entrambi i flussi usano `contestoCronologia(context)` ([`:94,281`](../src/profile/ProfileBuilder.js#L94)), scrivendo in `'global'` quando `MODI_ABILITATI=1` invece di moltiplicare le scritture su tutti i profili dell'account.
- **Nessuna data inventata e nessun `$inc` infinito** ([`tests/proprietaDocumenti.test.js:173-232`](../tests/proprietaDocumenti.test.js#L173-L232)): `datiVisioneDaStremio` ([`ProfileBuilder.js:247-258`](../src/profile/ProfileBuilder.js#L247-L258)) legge `state.lastWatched` e `state.timesWatched` dichiarati da Stremio; in assenza di data vera `lastWatchedAt` viene impostato a `new Date()` solo alla prima creazione del documento (`!existing`, [`:406`](../src/profile/ProfileBuilder.js#L406)) e riconosciuto come istante di inserimento da `dataVisioneAffidabile` ([`:18-24`](../src/profile/ProfileBuilder.js#L18-L24)), mentre `episodesWatched` usa `$max` invece di `$inc`.

### 6.3 Impressioni e contesto di fatto (`impressions.js`, `profileContext.js`, `vectorElements.js`)
- [`src/profile/impressions.js`](../src/profile/impressions.js): `recordRecommendationImpressions` / `registraImpressioni` ([`:39-70`](../src/profile/impressions.js#L39-L70)) scrive su `RecommendationImpression` in `setImmediate` alla prima pagina (`skip === 0`, da [`src/stremio/hybridServing.js:179`](../src/stremio/hybridServing.js#L179)). `leggiImpressioniRecenti` ([`:115-184`](../src/profile/impressions.js#L115-L184)) aggrega i giorni distinti nella finestra `IMPRESSIONI_FINESTRA_GIORNI = 14` (con memo in RAM di 60 s per evitare query duplicate fra righe della home) per il decadimento calcolato in `src/pool/impressioni.js`.
- [`src/profile/profileContext.js`](../src/profile/profileContext.js) (`fetchProfileContext`, `getTasteProfile`, `touchTasteProfile`) e [`src/profile/vectorElements.js`](../src/profile/vectorElements.js) (`computeTopGenres`, `computeTopKeywords`, usati dai percorsi legacy/AI discovery) completano la porta di lettura delle deduzioni di profilo (per la parte matematica dello scoring vedi [ALGORITHMS.md](ALGORITHMS.md)).
