# Modulo Profilo e Modulo Configurazione: Profili-persone, Identità e Chiavi

Questo documento descrive i domini **Profilo** ([src/profile/](../src/profile/)) e
**Configurazione Utente** ([src/configurazione/](../src/configurazione/)) per chi lavora su
autenticazione, chiavi API, contesto di richiesta, profili, Esplora e freschezza dei dati
utente. Spiega i confini fra i tre moduli (`library`, `profile`, `configurazione`), la
risoluzione del contesto a tre chiavi, il modello **profili-persone** (più profili per
account, tipo `generale | anime | bambini`) e la risoluzione di chiavi API e credenziali
Trakt.

> **Superata il 23/12/2026** dal ticket 01 della mappa `cura-e-api`: i profili tornano
> persone — più profili per account, di tipo `generale | anime | bambini` (ticket 01–06:
> flag `MODI_ABILITATI`, `src/profile/modo.js`, `src/profile/attivazioneModi.js`, le rotte
> `/api/profilo/modi` e `config.cataloghi[modo]` **non esistono più**; db pulito, nessuna
> migrazione). Il modello «cinque modalità» (`generale, film, serie, anime, bambini`) è
> descritto sotto solo come storia: il modello che vale è il §3.

---

## 1. Confini tra i moduli e proprietà dei documenti

L'architettura separa i dati dell'utente in tre domini distinti, ciascuno con una porta
pubblica esplicita:

| Modulo | Cosa possiede | Porta pubblica | Modelli posseduti | Vietato importare da fuori |
|---|---|---|---|---|
| **Libreria** ([`src/library/`](../src/library/)) | Fatti oggettivi (watchlist, cronologia, voti/segnali, ordine manuale, stato conversione TMDB) | [`src/library/index.js`](../src/library/index.js) | [`WatchHistory`](../src/library/models/WatchHistory.js), [`UserLibraryItem`](../src/library/models/UserLibraryItem.js), [`UserLibraryOrder`](../src/library/models/UserLibraryOrder.js) | I modelli in `src/library/models/` e i sottomoduli interni (vedi [LIBRARY_MODULE.md](LIBRARY_MODULE.md)) |
| **Profilo** ([`src/profile/`](../src/profile/)) | Contesto unico, profili-persone e loro anagrafica, tipo e leve derivate, Esplora e cataloghi attivi **per profilo**, cursori del profilo, UI state, deduzioni legacy (`TasteProfile`, staleness, scoring), impressioni | [`src/profile/index.js`](../src/profile/index.js) | [`ProfileUiState`](../src/profile/models/ProfileUiState.js); governa `AddonConfig.profiles[]` e `TasteProfile` | `ProfileUiState` (0 import esterni verificati); i consumatori dovrebbero passare dalle porte dichiarate |
| **Configurazione** ([`src/configurazione/`](../src/configurazione/)) | Identità account (`userId`, `addonUuid`), chiavi API, motivi di degrado, credenziali e stato Trakt | [`src/configurazione/index.js`](../src/configurazione/index.js) | [`UserAccount`](../src/models/UserAccount.js) | `src/models/UserAccount.js`, `door.js`, `chiavi.js`, letture dirette di `process.env.*_API_KEY` |

### 1.1 Regole di proprietà verificate da test (`tests/proprietaDocumenti.test.js`)

Il test statico [`tests/proprietaDocumenti.test.js`](../tests/proprietaDocumenti.test.js) controlla l'intero albero `src/` imponendo tre vincoli:

1. **Proprietà esclusiva di `UserAccount`** ([`tests/proprietaDocumenti.test.js:40-70`](../tests/proprietaDocumenti.test.js#L40-L70)): nessun file fuori da `src/configurazione/door.js` e `src/models/UserAccount.js` può importare `models/UserAccount`. Tutti gli accessi passano da [`src/configurazione/index.js`](../src/configurazione/index.js).
2. **Nessuna lettura diretta di `process.env.*_API_KEY`** ([`tests/proprietaDocumenti.test.js:154-176`](../tests/proprietaDocumenti.test.js#L154-L176)): l'unico punto autorizzato a leggere chiavi API dall'ambiente è [`src/configurazione/chiavi.js`](../src/configurazione/chiavi.js).
3. **Allowlist su `AddonConfig.profiles[]`** ([`tests/proprietaDocumenti.test.js:72-152`](../tests/proprietaDocumenti.test.js#L72-L152)): gli accessi a `.profiles` di `AddonConfig`/`userConfig` fuori da `src/profile/` sono limitati all'allowlist esplicita (`src/models/`, `src/api/`, `src/stremio/`, `src/infra/helpers.js`, `src/library/reader.js` per il fallback `libraryOrder`, `src/pool/index.js` per `selectedPresets`).

### 1.2 Modelli condivisi in `src/models/`

- **Modelli condivisi in `src/models/`**: [`AddonConfig.js`](../src/models/AddonConfig.js), [`UserAccount.js`](../src/models/UserAccount.js), [`UserConfig.js`](../src/models/UserConfig.js), [`TasteProfile.js`](../src/models/TasteProfile.js), [`ImdbToTmdbMapping.js`](../src/models/ImdbToTmdbMapping.js), [`RecommendationImpression.js`](../src/models/RecommendationImpression.js), [`SystemLog.js`](../src/models/SystemLog.js) e [`UserCredentials.js`](../src/models/UserCredentials.js).

| Modello | Collezione Mongo | Campi chiave | Indici |
|---|---|---|---|
| [`AddonConfig`](../src/models/AddonConfig.js#L66) | `addonconfigs` | `uuid`; `profiles[].id/name/emoji/tipo/catalogs/sliders/settings` ([`:70-117`](../src/models/AddonConfig.js#L70-L117)); `config.activeProfileId/language/region/manifestFingerprint/pendingStremioResync` ([`:119-120`](../src/models/AddonConfig.js#L119-L120)) | `uuid: 1` (`unique: true`, [`:66`](../src/models/AddonConfig.js#L66)) |
| [`UserAccount`](../src/models/UserAccount.js#L17) | `useraccounts` | `userId`, `email`, `addonUuid`, `apiKeys` (`stremio`, `tmdb`), blocco `trakt` | `userId: 1` (`unique`, [`:17`](../src/models/UserAccount.js#L17)), `email: 1` (`unique`, [`:18`](../src/models/UserAccount.js#L18)), `addonUuid` ([`:21-26`](../src/models/UserAccount.js#L21-L26)) |
| [`UserCredentials`](../src/models/UserCredentials.js#L11) | `usercredentials` | `userId`, `passwordHash` ([`:11-12`](../src/models/UserCredentials.js#L11-L12)) | `userId: 1` (`unique`) |
| [`TasteProfile`](../src/models/TasteProfile.js#L12) | `tasteprofiles` | `owner`, `context` (id del profilo), `compiledVectors`, `syncStatus`, `lastUpdated` ([`:42-45`](../src/models/TasteProfile.js#L42-L45)) | `{ owner: 1, context: 1 }` (`unique`, [`:51`](../src/models/TasteProfile.js#L51)) |
| [`ImdbToTmdbMapping`](../src/models/ImdbToTmdbMapping.js) | `imdbtotmdbmappings` | `imdbId`, `tmdbId`, `type` | `imdbId: 1` (`unique`) |
| [`RecommendationImpression`](../src/models/RecommendationImpression.js#L30) | `recommendationimpressions` | `owner`, `profileId`, `catalogId`, `tmdbId`, `seenDates` | `{ owner: 1, profileId: 1, catalogId: 1, tmdbId: 1 }` (`unique`, [`:30`](../src/models/RecommendationImpression.js#L30)) |
| [`UserConfig`](../src/models/UserConfig.js#L36) | *(nessuna collezione propria)* | Facade *Two-Table Split* (`UserAccount` + `AddonConfig`), OCC su `configVersion` (`MAX_RETRIES = 3`, [`:37`](../src/models/UserConfig.js#L37)), lettura in `resolveUserConfig` ([`:325`](../src/models/UserConfig.js#L325)) | Delegati a `UserAccount` e `AddonConfig` |
| [`ProfileUiState`](../src/profile/models/ProfileUiState.js#L10) | `profileuistates` | `addonUuid`, `profileId`, `selectedPresets`, `catalogOrder`, `newPrompts`, `heroPresetsInitialized` ([`:11-17`](../src/profile/models/ProfileUiState.js#L11-L17)) | `{ addonUuid: 1, profileId: 1 }` (`unique`, [`:22`](../src/profile/models/ProfileUiState.js#L22)) |

> [!NOTE]
> `UserCredentials` non è importato da alcun modulo in `src/`: il login applicativo delega
> a Stremio (`POST /api/login` in [`src/api/auth/index.js:89`](../src/api/auth/index.js#L89)),
> quindi `UserCredentials` e `UserAccount.passwordHash` sono residui di schema non letti a
> runtime.

- **Sottomoduli di `src/profile/` importati direttamente da fuori** (la porta
  [`src/profile/index.js`](../src/profile/index.js) non ri-esporta ancora tutto):
  - `../profile/anagrafica` da [`src/api/profilo.js:101-181`](../src/api/profilo.js#L101-L181) (anagrafica profili);
  - `../profile/cataloghiEsplora` da [`src/api/profilo.js:236-279`](../src/api/profilo.js#L236-L279) (Esplora e cataloghi attivi);
  - `../profile/tipo` da [`src/api/configure/profileProcessor.js:4`](../src/api/configure/profileProcessor.js#L4), [`src/models/UserConfig.js:16`](../src/models/UserConfig.js#L16), [`src/pool/index.js:29`](../src/pool/index.js#L29), [`src/cura/contesto.js:13`](../src/cura/contesto.js#L13), [`src/stremio/fingerprint.js:2`](../src/stremio/fingerprint.js#L2), [`src/stremio/manifest.js:129`](../src/stremio/manifest.js#L129), [`src/stremio/shelvesResolver.js:28`](../src/stremio/shelvesResolver.js#L28), [`src/stremio/catalogHandler.js:140`](../src/stremio/catalogHandler.js#L140) (leve del tipo);
  - `../profile/door` da [`src/api/auth/index.js:133`](../src/api/auth/index.js#L133), [`src/api/configure/index.js:36`](../src/api/configure/index.js#L36), [`src/models/UserConfig.js:17`](../src/models/UserConfig.js#L17), [`src/pool/index.js:30`](../src/pool/index.js#L30), [`src/cura/compila.js:25`](../src/cura/compila.js#L25) (profilo di partenza, profilo attivo, cursori);
  - `../profile/cataloghiDefault` da [`src/stremio/manifest.js:8`](../src/stremio/manifest.js#L8) e [`src/stremio/fingerprint.js:3`](../src/stremio/fingerprint.js#L3);
  - `../profile/impressions` da [`src/pool/impressioni.js:27`](../src/pool/impressioni.js#L27);
  - `../profile/context` da [`src/library/index.js:54`](../src/library/index.js#L54) e [`src/stremio/hybridServing.js:33`](../src/stremio/hybridServing.js#L33) (anche se `contestoDi` è esposto dalla porta);
  - `../profile/ProfileBuilder` da [`src/library/index.js:101`](../src/library/index.js#L101) e [`src/library/syncRecommendations.js:230`](../src/library/syncRecommendations.js#L230); `../profile/profileStaleness` da [`src/library/syncRecommendations.js:8`](../src/library/syncRecommendations.js#L8).

---

## 2. Il contesto unico a tre chiavi e la porta del profilo

Il modulo Profilo risolve **una volta sola al bordo della richiesta** l'oggetto di contesto
che scende verso pool, `catalogHandler` e costruzione delle chiavi di cache, impedendo che
la chiave di cache e il contenuto servito divergano.

```
[Richiesta Stremio / Anteprima / rotta di dominio]
        |
        v  (bordo: api/stremio.js:126-127, api/configurazione.js:60-65, stremio/hybridServing.js:40)
  contestoDi({ userId, profileId?, addonUuid?, richiesta?, user? })
        |
        +---> risolvi addonUuid / userId via configurazione (accountDi / accountPerAddonUuid)
        +---> profiloDi() -> profilo grezzo (id opaco nanoid; invariante: almeno uno)
        +---> tipoDiProfilo(profilo) -> derivaLeve(tipo) -> selettoriDaLeve(leve)
        |
        v
  { userId, profileId, addonUuid, tipo, leve, isolaSemi, selettoriEffettivi, kidsMode, [onlyIta], sliders }
```

Implementato in [`src/profile/context.js:36-103`](../src/profile/context.js#L36-L103):

1. **Coordinate `{ userId, profileId, addonUuid }`**: se manca `addonUuid` ma è presente
   `userId`, interroga `accountDi(userId)`; se manca `userId` ma è presente `addonUuid`,
   interroga `accountPerAddonUuid(addonUuid)`. Gli errori DB sono assorbiti.
2. **Profilo grezzo (`profiloDi`)** ([`src/profile/door.js:342-374`](../src/profile/door.js#L342-L374)):
   - se manca l'uuid, o la query su `AddonConfig` fallisce, o `profiles` è vuoto, restituisce
     il profilo di ripiego (`PROFILO_DI_RIPIEGO_ID`, [`src/profile/door.js:28`](../src/profile/door.js#L28) e [`defaultGlobalProfile`](../src/profile/door.js#L50-L52));
   - `profiliDi(userId)` ([`src/profile/door.js:312-340`](../src/profile/door.js#L312-L340))
     garantisce l'invariante «almeno uno»: mai un array vuoto.
3. **Profilo attivo (`risolviProfiloAttivo`)** ([`src/profile/door.js:62-88`](../src/profile/door.js#L62-L88), alias `resolveActiveProfileId`): precedenza `requested (se è dell'account) → activeProfileId → profiles[0].id → ripiego`. Non dipende da nessun flag: le cinque modalità non esistono più.
4. **Leve, `kidsMode`, `onlyIta`, `sliders`**:
   - il **tipo** è un dato del profilo ([`src/profile/tipo.js:82-90`](../src/profile/tipo.js#L82-L90)): `derivaLeve(tipo)`
     ([`src/profile/tipo.js:66-77`](../src/profile/tipo.js#L66-L77)) produce le leve;
     la richiesta **non** può sovrascriverle (un `kidsMode` di query sarebbe una seconda
     fonte di verità). `selettoriDaLeve` ([`src/profile/tipo.js:105-112`](../src/profile/tipo.js#L105-L112))
     proietta le leve nella forma attesa dai consumatori (`film`, `serie`, `anime`);
   - `selettoriEffettivi(profilo, richiesta)` ([`src/profile/selettoriEffettivi.js:25-62`](../src/profile/selettoriEffettivi.js#L25-L62))
     resta come funzione pura per i percorsi che leggono ancora `settings.typeSelectors`
     (il contesto vivo non la usa più: proietta le leve del tipo);
   - in uscita c'è un solo nome per i cursori, `sliders` (la richiesta ha precedenza per
     l'anteprima; altrimenti `opzioniGrafo` del profilo, [`src/profile/door.js:155-170`](../src/profile/door.js#L155-L170)).
5. **Stato UI del profilo (`ProfileUiState`)**: [`leggiUiState`](../src/profile/door.js#L172) e
   [`salvaUiState`](../src/profile/door.js#L238) gestiscono `selectedPresets`, `catalogOrder`,
   `newPrompts`, `heroPresetsInitialized` sul modello
   [`ProfileUiState`](../src/profile/models/ProfileUiState.js) (chiave `{ addonUuid, profileId }`),
   con fallback di lettura su `AddonConfig.profiles.$.raw_ui_state`. `ignoraPresetLegacy`
   ([`src/profile/context.js:114-115`](../src/profile/context.js#L114-L115)) filtra i vecchi
   ID hero ritirati (`LEGACY_HERO_IDS`).

> [!IMPORTANT]
> **Risoluzione al bordo**: [`src/api/stremio.js:126-127`](../src/api/stremio.js#L126-L127),
> [`src/api/configurazione.js:60-65`](../src/api/configurazione.js#L60-L65) e
> [`src/stremio/hybridServing.js:40`](../src/stremio/hybridServing.js#L40) invocano `contestoDi`
> all'ingresso. Il `profileId` passato è quello richiesto (o l'attivo); nessuna scorciatoia
> sulle modalità.

---

## 3. I profili sono persone (modello in vigore)

**Superata il 23/12/2026** (ticket 01–06 della mappa `cura-e-api`): «un account con cinque
modalità mutuamente esclusive» non è più il modello. Il flag `MODI_ABILITATI`, il file
`src/profile/modo.js`, `src/profile/attivazioneModi.js`, le rotte `/api/profilo/modi*` e
`config.cataloghi[modo]` sono stati rimossi; il db si pulisce (script una tantum, nessuna
migrazione).

Il modello che vale:

- **Più profili per account**, ognuno con un `id` opaco (`nanoid`) e un **tipo**:
  `generale | anime | bambini` ([`src/profile/tipo.js:23`](../src/profile/tipo.js#L23)).
  `film` e `serie` **non sono più caselle**: il tipo `generale` serve entrambi i medium.
- **Il tipo è la sorgente delle leve** ([`LEVE_PER_TIPO`, `src/profile/tipo.js:44-48`](../src/profile/tipo.js#L44-L48)):
  i booleani (`kids`, politica `anime`, `isolaSemi`) sono **uscite** di `derivaLeve(tipo)`,
  non ingressi del client.

| Tipo | `medium` | `anime` | `kids` | `isolaSemi` | Effetto sui semi (ingresso) | Effetto sui candidati (uscita) |
|---|---|---|---|---|---|---|
| `generale` | `null` | `'neutral'` | `false` | `false` | Tutta la storia (film e serie insieme) | Tutto |
| `anime` | `null` | `'only'` | `false` | `false` | Tutta la storia (anche semi non-anime) | Solo candidati anime |
| `bambini` | `null` | `'neutral'` | `true` | `true` | **Solo la storia del profilo** (la libreria dell'account non si legge) + blacklist bambini | Filtro kids su titoli e candidati |

> `anime` restringe l'uscita; `bambini` isola anche l'ingresso (`isolaSemi`): «non è gusto, è
> sicurezza» — la storia del genitore non deve nemmeno entrare nel calcolo.

- **Il tipo si può cambiare** (`cambiaTipoProfilo`, [`src/profile/anagrafica.js:232-266`](../src/profile/anagrafica.js#L232-L266)):
  cambiarlo **butta l'istantanea viva**, la cura resta.
- **Anagrafica** ([`src/profile/anagrafica.js`](../src/profile/anagrafica.js)):
  `elencaProfili` ([`:160`](../src/profile/anagrafica.js#L160)), `creaProfilo`
  ([`:173`](../src/profile/anagrafica.js#L173)), `rinominaProfilo` ([`:201`](../src/profile/anagrafica.js#L201)),
  `cambiaTipoProfilo` ([`:232`](../src/profile/anagrafica.js#L232)), `eliminaProfilo`
  ([`:267`](../src/profile/anagrafica.js#L267)), `attivaProfilo` ([`:313`](../src/profile/anagrafica.js#L313)).
  - Ogni funzione riceve `userId` (dalla sessione) e un `profileId` che verifica appartenere
    all'account ([`profiloDellAccount`, `:106`](../src/profile/anagrafica.js#L106)).
  - **Un account nuovo nasce con un profilo «Generale»**, tipo `generale`, attivo
    ([`profiloDiPartenza`, `src/profile/door.js:37-48`](../src/profile/door.js#L37-L48) e
    [`profiloDiPartenza` in `src/api/configure`](../src/api/configure/index.js#L36) per la creazione account).
  - **L'ultimo profilo non si elimina**; almeno uno per account (`assicuraProfiloInConfig`,
    [`src/profile/door.js:296-302`](../src/profile/door.js#L296-L302)).
  - Il nome è lungo al massimo **40** caratteri (`NOME_MAX`, [`src/profile/anagrafica.js:35`](../src/profile/anagrafica.js#L35)).
  - Ogni scrittura che cambia il manifest (`salvaProfili`, [`src/profile/anagrafica.js:117-150`](../src/profile/anagrafica.js#L117-L150))
    ricalcola `manifestFingerprint`, alza `configVersion` e imposta `pendingStremioResync`.
  - Le rotte: `GET /api/profilo/profili`, `POST /api/profilo/profili`,
    `PATCH /api/profilo/profili/:id`, `DELETE /api/profilo/profili/:id`,
    `POST /api/profilo/profili/:id/attiva` ([`src/api/profilo.js:99-193`](../src/api/profilo.js#L99-L193)).
- **Un addon solo per account**: l'URL non cambia; il **profilo attivo** (`config.activeProfileId`)
  decide cosa Stremio serve (con la nota di ritardo: il client tiene il manifest in cache).
- **La storia è per profilo**: `contestoCronologia(profileId)` = l'id del profilo
  ([`src/library/reader.js:27-29`](../src/library/reader.js#L27-L29)); la sincronizzazione
  Stremio scrive **a tutti i profili** dell'account (fan-out, `_contestiStremio` in
  [`src/profile/ProfileBuilder.js:373-388`](../src/profile/ProfileBuilder.js#L373-L388)), con
  un documento per `(titolo, profilo)` e contatori `$max`. Trakt è fuori dal progetto.
- **Cataloghi attivi e cursori sono del profilo**: `profile.catalogs` (chiave assente = seed
  di default, array vuoto = niente attivo) e `profile.sliders` (`tonalita`, `notorieta`).
- **Per l'API il profilo è una scatola chiusa**: arriva un `profileId` e la proprietà si
  verifica contro l'account (vedi [CURA_AND_AGENT_API.md](CURA_AND_AGENT_API.md)).

### 3.1 Cosa è rimasto del modello a cinque modalità (superato)

Superata il 23/12/2026 (ticket 02 della mappa `cura-e-api`): `MODI_ABILITATI`, `MODI =
['generale', 'film', 'serie', 'anime', 'bambini']`, `config.activeModo`, `config.cataloghi[modo]`,
`conformeAlModo` e `materializzaModi` **non esistono più**. Al loro posto: `tipo` sul profilo,
`derivaLeve`/`conformeAlTipo` in [`src/profile/tipo.js`](../src/profile/tipo.js), `profile.catalogs`
sul profilo. La tabella `LEVE_PER_TIPO` ([`src/profile/tipo.js:44-48`](../src/profile/tipo.js#L44-L48))
è l'unico posto dove il tipo diventa leve.

---

## 4. Esplora e attivazione dei cataloghi (`cataloghiEsplora.js`)

[`src/profile/cataloghiEsplora.js`](../src/profile/cataloghiEsplora.js) è il lato server di
Esplora e dei Cataloghi attivi, esposto dalle rotte autenticate `GET /api/profilo/cataloghi`,
`POST /api/profilo/cataloghi/attiva` e `POST /api/profilo/cataloghi/ordine`
([`src/api/profilo.js:234-298`](../src/api/profilo.js#L234-L298)). Il profilo è scelto con
`?profileId=` (assente = profilo attivo): ogni profilo ha i suoi cataloghi.

### 4.1 Perché Esplora è il luogo unico di attivazione
Centralizzando attivazione e ordinamento in `profile.catalogs`, Esplora, i Cataloghi attivi
della dashboard, il manifest di Stremio e la composizione degli scaffali leggono la stessa
fonte di verità. Per i suggerimenti dinamici, `contestoEsplora(userConfig, profileId)`
([`src/profile/cataloghiEsplora.js:145-189`](../src/profile/cataloghiEsplora.js#L145-L189))
chiama esattamente `resolveProfileShelves` (lo stesso resolver del manifest) protetto da un
**timeout di 1 secondo**: se il grafo è lento, Esplora apre subito watchlist, creazioni e
preset senza bloccare l'interfaccia.

### 4.2 Contratto esposto e regole di servibilità
1. **Elenco (`elencaEsplora(userConfig, profileId)`)** ([`src/profile/cataloghiEsplora.js:266-313`](../src/profile/cataloghiEsplora.js#L266-L313)):
   - restituisce `{ profiloId, tipo, gruppi, configVersion }`; i gruppi vuoti vengono **omessi**;
   - ordine dei gruppi: `suggerimenti` (scaffali dal grafo), `watchlist` (`WATCHLIST_CATALOGS`),
     `creazioni`, `tutti` (preset da `getPresets()` ordinati per `ORDINE_TIPI = ['film', 'serie', 'anime', 'bambini']`,
     [`src/profile/cataloghiEsplora.js:42`](../src/profile/cataloghiEsplora.js#L42), poi nome);
   - forma di ogni voce (`voceDi`, [`src/profile/cataloghiEsplora.js:222-250`](../src/profile/cataloghiEsplora.js#L222-L250)):
     `{ id, nome, tipo, media, stremioType, fonte, attivo, ordine }`;
   - servibilità (`servibileNelProfilo`, [`src/profile/cataloghiEsplora.js:103-113`](../src/profile/cataloghiEsplora.js#L103-L113)):
     conformità al tipo (`anime`) e, in tipo `bambini`, `grafo` e `watchlist` restano servibili
     perché filtrati al serving, mentre preset e creazioni sono ammessi solo se `ePerBambini`
     ([`:72-84`](../src/profile/cataloghiEsplora.js#L72-L84));
   - il seed di default e le voci attive effettive stanno in
     [`src/profile/cataloghiDefault.js`](../src/profile/cataloghiDefault.js)
     (`cataloghiDefaultDelProfilo` [`:82`](../src/profile/cataloghiDefault.js#L82),
     `statoCataloghiProfilo` [`:120`](../src/profile/cataloghiDefault.js#L120)).

> [!IMPORTANT]
> **Trappola `tipo` vs `media` vs `stremioType`** ([`src/profile/cataloghiEsplora.js:209-250`](../src/profile/cataloghiEsplora.js#L209-L250)): `tipo` indica il gruppo UI (`film` / `serie` / `anime` / `bambini`), ma `anime` non è un medium. Uno scaffale anime di serie ha `tipo: 'anime'`, `media: 'series'` e `stremioType: 'series'`. Solo i cataloghi `watchlist` di tipo `anime` dichiarano `stremioType: 'anime'`.

2. **Attivazione / disattivazione (`attivaCatalogo`)** ([`src/profile/cataloghiEsplora.js:407-458`](../src/profile/cataloghiEsplora.js#L407-L458)):
   - idempotente: se lo stato non cambia non riscrive su DB e non bumpa `configVersion`;
   - i nuovi cataloghi attivati vengono accodati in fondo;
   - errori 400 dichiarati: `catalogo_non_valido`, `catalogo_non_servibile`;
     `404 non_trovato` per un `profileId` che non è dell'account.
3. **Riordino (`riordinaCataloghi`)** ([`src/profile/cataloghiEsplora.js:460-500`](../src/profile/cataloghiEsplora.js#L460-L500)):
   - `ids` deve essere la permutazione esatta degli attivi del profilo (errori 400:
     `ordine_non_valido`, `ordine_duplicato`, `catalogo_non_attivo`, `ordine_incompleto`).
4. **Invalidazione manifest selettiva (`salvaCataloghi`)** ([`src/profile/cataloghiEsplora.js:339-405`](../src/profile/cataloghiEsplora.js#L339-L405)):
   - ricalcola `manifestFingerprint`, bumpa `configVersion` e imposta `pendingStremioResync: true`
     **solo** se il profilo toccato è quello attivo; modificare un altro profilo scrive i suoi
     cataloghi senza invalidare il manifest corrente.

---

## 5. Identità, chiavi API e stato Trakt (`src/configurazione/`, `UserAccount.js`)

Il modulo Configurazione ([`src/configurazione/index.js`](../src/configurazione/index.js)) isola l'accesso a [`UserAccount`](../src/models/UserAccount.js) e governa chiavi API e blocco credenziali Trakt.

### 5.1 Modello Two-Table Split (`UserAccount` + `AddonConfig`)
- [`UserAccount`](../src/models/UserAccount.js) conserva `userId`, `email`, `addonUuid` (UUID v4), `apiKeys` (`stremio`, `tmdb`, più i campi legacy `trakt*`) e il blocco unificato `trakt`.
- [`AddonConfig`](../src/models/AddonConfig.js) è anonimo (indicizzato per `uuid` = `UserAccount.addonUuid`, senza `userId`). Il livello account tiene lingua, regione, `activeProfileId` e chiavi d'account (`AddonConfig.config`, [`:119-125`](../src/models/AddonConfig.js#L119-L125)).
- [`UserConfig`](../src/models/UserConfig.js) esegue il join in lettura (`resolveUserConfig`, [`:325`](../src/models/UserConfig.js#L325)) e il salvataggio coordinato in scrittura (`saveUser`, [`:36`](../src/models/UserConfig.js#L36), con Optimistic Concurrency Control su `config.configVersion`, max 3 tentativi).

### 5.2 Risoluzione delle chiavi e degrado (`chiavi.js`)
Definita in [`src/configurazione/chiavi.js`](../src/configurazione/chiavi.js):
- **Servizi ammessi (`SERVIZI`)** ([`:13-17`](../src/configurazione/chiavi.js#L13-L17)): `'tmdb'`, `'stremio'`, `'trakt'`.
- **`chiaveEffettiva(...)`** ([`:86-121`](../src/configurazione/chiavi.js#L86-L121)): funzione pura con precedenza `richiesta → account.apiKeys[servizio] → env.TMDB_API_KEY (solo tmdb) → null`.
- **`chiaveGlobale(servizio)`** ([`:62-69`](../src/configurazione/chiavi.js#L62-L69)): `process.env.TMDB_API_KEY || null` per `'tmdb'`, `null` per gli altri; usata dai lavori offline/batch.
- **Degrado quando la chiave manca**: `DIPENDENZE_SERVIZI` ([`:23-30`](../src/configurazione/chiavi.js#L23-L30)), `motivoAssenzaChiave` ([`:39`](../src/configurazione/chiavi.js#L39)) e `motivoDegradoFeature` ([`:50`](../src/configurazione/chiavi.js#L50)) producono stringhe standardizzate come `'chiave_tmdb_assente'`.

### 5.3 Porta account e gestione Trakt (`door.js`)
[`src/configurazione/door.js`](../src/configurazione/door.js) espone:
- letture account: `accountDi` ([`:51`](../src/configurazione/door.js#L51)), `accountPerAddonUuid` ([`:70`](../src/configurazione/door.js#L70)), `contaAccount` ([`:80`](../src/configurazione/door.js#L80)), `trovaAccountPerEmailOAuthKey` ([`:97`](../src/configurazione/door.js#L97));
- credenziali e stato Trakt: `traktDi` ([`:120`](../src/configurazione/door.js#L120)), `segnaTraktInRinnovo` ([`:152`](../src/configurazione/door.js#L152)), `segnaTraktOk` ([`:173`](../src/configurazione/door.js#L173)), `segnaTraktDaRiautorizzare` ([`:221`](../src/configurazione/door.js#L221)), `segnaTraktDegradato` ([`:246`](../src/configurazione/door.js#L246)), `salvaTraktCredenziali` ([`:271`](../src/configurazione/door.js#L271)), `segnaTraktNonConfigurato` ([`:288`](../src/configurazione/door.js#L288)), `disconnettiTrakt` ([`:307`](../src/configurazione/door.js#L307)). Il client [`src/clients/trakt.js`](../src/clients/trakt.js) non scrive mai direttamente su MongoDB.

---

## 6. Freschezza del profilo (`profileStaleness`), `ProfileBuilder` e impressioni

### 6.1 Quando un profilo è da ricalcolare e chi lo fa
La regola pura vive in [`src/profile/profileStaleness.js`](../src/profile/profileStaleness.js):
- **Intervalli**: `PROFILE_SYNC_INTERVAL_MS = 12h` ([`:18`](../src/profile/profileStaleness.js#L18)), `STREMMIO_SYNC_INTERVAL_MS = 8h` ([`:21`](../src/profile/profileStaleness.js#L21)).
- **Regola**: `isProfileSyncDue` ([`:29`](../src/profile/profileStaleness.js#L29)) e
  `isStremioSyncDue` ([`:54`](../src/profile/profileStaleness.js#L54)) sono vere se il
  timestamp è assente/invalido o se l'età è **strettamente maggiore** della soglia; `now` non
  valido ⇒ `false`.

**Catena effettiva di controllo e ricalcolo**:
1. **Trigger in lettura catalogo** ([`src/stremio/hybridServing.js:84-90`](../src/stremio/hybridServing.js#L84-L90)): se il `TasteProfile` del profilo esiste ed è scaduto, avvia in background `syncIncrementalRecommendations`.
2. **Sync incrementale** ([`src/library/syncRecommendations.js`](../src/library/syncRecommendations.js)): se `isStremioSyncDueForUser` è vero esegue `syncAllStremioData` → `ingestStremioData`; scarica le ultime visioni/rating da Trakt e li passa a [`ProfileBuilder.syncUserHistory`](../src/profile/ProfileBuilder.js#L194); aggiorna `TasteProfile.lastUpdated`.
3. **Sync manuale da API** ([`src/api/profilo.js:592`](../src/api/profilo.js#L592), `POST /api/profilo/sincronizzazione`): avvia in background `syncAllStremioData` e `LibraryConverterService.convertAll`.

### 6.2 `ProfileBuilder` e le regole di non-invenzione su `WatchHistory`
[`src/profile/ProfileBuilder.js`](../src/profile/ProfileBuilder.js) gestisce la scrittura della cronologia (`syncUserHistory` da Trakt, [`syncStremioData`](../src/profile/ProfileBuilder.js#L389) da Stremio) e l'aggiornamento di `syncStatus` (`_updateSyncStatus`, [`:155`](../src/profile/ProfileBuilder.js#L155)):
- **Fan-out e storia per profilo** (ticket 01, 05): `syncStremioData` scrive a **tutti i
  profili** dell'account (`_contestiStremio`, [`:373-388`](../src/profile/ProfileBuilder.js#L373-L388)),
  un documento per `(titolo, profilo)` con `context = profileId`
  (`contestoCronologia`, [`src/library/reader.js:27-29`](../src/library/reader.js#L27-L29)) e
  contatori `$max`. La vecchia «copia unica in `global` con `MODI_ABILITATI=1`» è **superata**
  (ticket 05 della mappa `cura-e-api`).
- **Unione dei segnali con una scala sola**: `mergeSignalWithPrecedence`
  ([`:87-131`](../src/profile/ProfileBuilder.js#L87-L131)) usa `PRECEDENZA_SEGNALE` importata
  da [`src/library`](../src/library/signals.js#L37-L43) (ticket 22: la scala vive nella
  libreria, che possiede i fatti). Vince il segnale più forte dentro la stessa sorgente; una
  sorgente non tocca i segnali di un'altra.
- **Nessuna data inventata e nessun `$inc` infinito** ([`tests/proprietaDocumenti.test.js:192-214`](../tests/proprietaDocumenti.test.js#L192-L214)): `datiVisioneDaStremio` ([`:357`](../src/profile/ProfileBuilder.js#L357)) legge `state.lastWatched` e `state.timesWatched` dichiarati da Stremio; in assenza di data vera `lastWatchedAt` viene impostato a `new Date()` solo alla prima creazione del documento, e `dataVisioneAffidabile` ([`:20-26`](../src/profile/ProfileBuilder.js#L20-L26)) riconosce quell'istante come inserimento; `episodesWatched` usa `$max`.

### 6.3 Impressioni e contesto di fatto (`impressions.js`, `profileContext.js`, `vectorElements.js`)
- [`src/profile/impressions.js`](../src/profile/impressions.js): `recordRecommendationImpressions` ([`:39`](../src/profile/impressions.js#L39)) scrive su `RecommendationImpression` alla prima pagina; `leggiImpressioniRecenti` ([`:115`](../src/profile/impressions.js#L115)) aggrega i giorni distinti nella finestra `IMPRESSIONI_FINESTRA_GIORNI = 14` ([`:17`](../src/profile/impressions.js#L17)) con memo in RAM di 60 s ([`:20`](../src/profile/impressions.js#L20)) per il decadimento calcolato in `src/pool/impressioni.js`.
- [`src/profile/profileContext.js`](../src/profile/profileContext.js) (`fetchProfileContext`, `getTasteProfile`, `touchTasteProfile`) e [`src/profile/vectorElements.js`](../src/profile/vectorElements.js) completano la porta di lettura delle deduzioni di profilo (per la matematica dello scoring vedi [ALGORITHMS.md](ALGORITHMS.md)).
