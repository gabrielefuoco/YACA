# Integrazioni Esterne e Flussi di Sincronizzazione (Trakt.tv)

Questo documento descrive l'integrazione tra **YACA** e **Trakt.tv**: autenticazione OAuth Device Code, gestione e rinnovo dei token single-use con failover, sincronizzazione verso la libreria e cataloghi Trakt. È pensato per chi opera sui moduli di autenticazione, libreria o client Trakt (`src/clients/trakt.js`, `src/api/auth/index.js`, `src/library/traktFetchers.js`, `src/library/syncRecommendations.js`).

> **Superata il 23/12/2026** dal ticket 05 della mappa `cura-e-api`: la cronologia è **per profilo** (`context = profileId`) e la sincronizzazione Stremio fa **fan-out** su tutti i profili dell'account. La riga di §6 che citava `'global'` con `MODI_ABILITATI=1` va letta come storia; il modello in vigore è in [PROFILE_AND_IDENTITY.md](PROFILE_AND_IDENTITY.md) e [LIBRARY_MODULE.md](LIBRARY_MODULE.md).

---

## 1. Componenti principali

* [src/clients/trakt.js](../src/clients/trakt.js): client HTTP (`traktClient`), refresh con lock e classificazione errori (`smartTraktRefresh`, `classifyRefreshError`), heartbeat diagnostico (`checkTraktHeartbeat`), recupero e arricchimento cataloghi Trakt (`fetchTraktCatalog`) e push valutazioni (`syncTraktRatings`).
* [src/api/auth/index.js](../src/api/auth/index.js): endpoint autenticati usati dalla dashboard (`/api/auth/trakt/*`) con salvataggio server-side dei token su `UserAccount`.
* [src/configurazione/door.js](../src/configurazione/door.js): unico proprietario di `UserAccount` per lettura credenziali/stato (`traktDi`) e transizioni di stato (`salvaTraktCredenziali`, `segnaTraktInRinnovo`, `segnaTraktOk`, `segnaTraktDaRiautorizzare`, `segnaTraktDegradato`, `segnaTraktNonConfigurato`, `disconnettiTrakt`).
* [src/library/traktFetchers.js](../src/library/traktFetchers.js): fetcher dei fatti utente (`safeTraktFetchDetailed`, `fetchRecentHistory`, `fetchRecentRatings`).
* [src/library/syncRecommendations.js](../src/library/syncRecommendations.js): orchestrazione della sincronizzazione incrementale (`syncIncrementalRecommendations`) verso [src/profile/ProfileBuilder.js](../src/profile/ProfileBuilder.js).
* [src/stremio/collection.js](../src/stremio/collection.js): sincronizzazione Stremio → YACA e push valutazioni Stremio → Trakt (`syncAllStremioData`, `pushToTrakt`, `updateSyncTimestamp`).
* [src/stremio/providers/TraktProvider.js](../src/stremio/providers/TraktProvider.js): esposizione dei 9 cataloghi `trakt_*` attraverso il registro delle fonti (`src/ricerca/registry.js`).

---

## 2. Flusso di Autenticazione: Device Code Flow (RFC 8628)

Per supportare client TV/mobile senza callback OAuth2 interattive, YACA implementa il **Trakt Device Code Authentication Flow**. A differenza della prima versione documentata in passato, i token OAuth **non vengono mai restituiti al browser**: il polling salva le credenziali direttamente su `UserAccount` lato server.

```mermaid
sequenceDiagram
    autonumber
    actor Utente
    participant FE as Frontend Dashboard
    participant BE as Backend YACA (/api/auth/trakt)
    participant Trakt as Trakt.tv API

    Utente->>FE: Clicca "Connetti Trakt"
    FE->>BE: POST /api/auth/trakt/code (sessione JWT)
    BE->>Trakt: POST /oauth/device/code (TRAKT_CLIENT_ID)
    Trakt-->>BE: user_code, device_code, verification_url, interval, expires_in
    BE-->>FE: Restituisce codici di attivazione e URL
    FE->>Utente: Mostra user_code e link trakt.tv/activate

    loop Polling dal frontend
        FE->>BE: POST /api/auth/trakt/token { device_code }
        BE->>Trakt: POST /oauth/device/token (code, client_id, client_secret)
        alt In attesa (HTTP 400 / 429)
            Trakt-->>BE: Pending / Slow Down
            BE-->>FE: { pending: true }
        else Scaduto (404 / 410) o Negato (409)
            Trakt-->>BE: Errore autorizzazione
            BE-->>FE: HTTP 400 / 403 { error: { code, message } }
        else Autorizzato (HTTP 200)
            Trakt-->>BE: access_token, refresh_token, expires_in
            BE->>BE: salvaTraktCredenziali(userId, ...) su UserAccount
            BE-->>FE: { success: true, connected: true }
        end
    end
```

### 2.1 Endpoint Express registrati

Rotte di dominio montate in [index.js:166-169](../index.js#L166-L169) (tutte protette da `richiedeSessione` via cookie HttpOnly `yaca_session`):

1. `POST /api/auth/trakt/code` ([src/api/auth/index.js:327-351](../src/api/auth/index.js#L327-L351)): richiede `TRAKT_CLIENT_ID`, interroga `/oauth/device/code` e ritorna i codici dispositivo.
2. `POST /api/auth/trakt/token` ([src/api/auth/index.js:358-426](../src/api/auth/index.js#L358-L426)): esegue il polling su `/oauth/device/token` con `TRAKT_CLIENT_ID` e `TRAKT_CLIENT_SECRET`; su `200` calcola `expiresAt` e salva `accessToken`, `refreshToken`, `expiresAt` tramite `salvaTraktCredenziali` ([src/configurazione/door.js:271-280](../src/configurazione/door.js#L271-L280)), restituendo `{ success: true, connected: true }`.
3. `GET /api/auth/trakt` ([src/api/auth/index.js:262-285](../src/api/auth/index.js#L262-L285)): invoca `checkTraktHeartbeat(userId)` e restituisce lo stato di salute aggiornato.
4. `DELETE /api/auth/trakt` ([src/api/auth/index.js:236-256](../src/api/auth/index.js#L236-L256)): invoca `disconnettiTrakt(userId)` (`$unset` su `apiKeys.trakt`, `apiKeys.traktRefreshToken`, `apiKeys.traktExpiresAt`).

> **Superata il 17/10/2026** dal ticket 11 della mappa `confini`: il frontend non chiama più `/trakt/device/code` né `/trakt/device/token` su `src/api/stremio.js` e i token OAuth non transitano verso il client (anche `GET /api/auth/me` in [src/api/auth/index.js:211-213](../src/api/auth/index.js#L211-L213) omette `traktRefreshToken`). Le vecchie rotte `POST /trakt/device/code` e `POST /trakt/device/token` sono state **rimosse** il 04/12/2026 (nessun chiamante nel repo; il flusso vivo è `/api/auth/trakt/*`).

### 2.2 Macchina a stati Device Code, persistenza su `UserAccount` e timeout reali

- **Persistenza su MongoDB (`UserAccount`, [src/models/UserAccount.js:27-66](../src/models/UserAccount.js#L27-L66))**:
  - `salvaTraktCredenziali` ([door.js:271-280](../src/configurazione/door.js#L271-L280)): scrive `apiKeys.trakt`, `apiKeys.traktRefreshToken`, `apiKeys.traktExpiresAt`.
  - Mutatori di stato (`segnaTraktInRinnovo`, `segnaTraktOk`, `segnaTraktDaRiautorizzare`, `segnaTraktDegradato`, `segnaTraktNonConfigurato`, [door.js:152-262,288-299](../src/configurazione/door.js#L152-L262)): scrivono in parallelo su `trakt.status.*` e `traktStatus.*` (enum: `'ok' | 'degraded' | 'requires_reauth' | 'not_configured' | 'unknown'`).
  - `disconnettiTrakt` ([door.js:307-316](../src/configurazione/door.js#L307-L316)): esegue `$unset` su `apiKeys.trakt`, `apiKeys.traktRefreshToken`, `apiKeys.traktExpiresAt`.

| Stato / Fase | Evento / Rotta | Transizione e scrittura DB | Esito verso client / chiamante | Sorgente |
|---|---|---|---|---|
| `unknown` / `not_configured` | `POST /api/auth/trakt/code` | Nessuna scrittura DB; chiede `user_code` e `device_code` a Trakt | Ritorna codici o HTTP `503` (`non_disponibile` / `motore_giu`) | [auth/index.js:327-351](../src/api/auth/index.js#L327-L351) |
| Polling `pending` | `POST /api/auth/trakt/token` con `400` o `429` da Trakt | Nessuna scrittura DB; client (`TraktAuthModal`) riprova ogni **5.000 ms** fino a `expires_in ?? 600` s | HTTP `200` `{ pending: true }` | [auth/index.js:401-402](../src/api/auth/index.js#L401-L402), [TraktAuthModal.tsx:52,80-103](../frontend/src/components/modals/TraktAuthModal.tsx#L52) |
| Polling fallito / negato | `POST /api/auth/trakt/token` con `404`/`410` o `409` | Nessuna scrittura DB | `404`/`410` → HTTP `400`; `409` → HTTP `403`; altri errori → HTTP `503` | [auth/index.js:403-424](../src/api/auth/index.js#L403-L424) |
| Autorizzato | `POST /api/auth/trakt/token` con `200` da Trakt | `salvaTraktCredenziali` su `UserAccount` (`apiKeys.trakt*`) | HTTP `200` `{ success: true, connected: true }` | [auth/index.js:387-398](../src/api/auth/index.js#L387-L398) |
| `refreshInProgress` (lock) | `smartTraktRefresh` (proattivo ≤ **1 h** o reattivo su `401`/`403`) | `segnaTraktInRinnovo` (`refreshInProgress: true`, lock valido **30.000 ms** da `refreshLockedAt`) + `ongoingRefreshes` | Richieste concorrenti in-process attendono la stessa `Promise`; altri processi con lock attivo ritornano `null` | [trakt.js:136-156](../src/clients/trakt.js#L136-L156) |
| Refresh → `ok` | `POST /oauth/token` (`200` con token validi, timeout **10.000 ms**) | `syncTraktTokensToDb` + `segnaTraktOk` (fallback `expires_in`: `7776000` s = **90 gg**) | Riprova la chiamata Trakt con il nuovo `access_token` | [trakt.js:50-68,161-165](../src/clients/trakt.js#L50-L68) |
| Refresh → `degraded` | `ECONNREFUSED`, `ENOTFOUND`, `ENETUNREACH`, `EHOSTUNREACH`, `EAI_AGAIN` o `!err.request && !err.response` | `segnaTraktDegradato(userId, reason)` (`refreshInProgress: false`) | **Ritentabile**: `fetchTraktCatalog` ritorna `[]`, `safeTraktFetchDetailed` ritorna `{ items: [], available: false, reason }` | [trakt.js:173-176,227-240](../src/clients/trakt.js#L173-L176), [traktFetchers.js:99-101](../src/library/traktFetchers.js#L99-L101) |
| Refresh → `requires_reauth` | Timeout (`ECONNABORTED`, `ETIMEDOUT`, `/timeout/i`), HTTP `400`/`401`/`403`/5xx, o risposta senza token | `segnaTraktDaRiautorizzare(userId, reason)` (`refreshInProgress: false`) | **Blocco automatico**: `smartTraktRefresh` (`L130-133`) e `safeTraktFetchDetailed` (`traktFetchers.js:24-26`) abortiscono finché l'utente non riautorizza | [trakt.js:130-133,166-181,213-222,245-249](../src/clients/trakt.js#L130-L133) |
| Disconnesso | `DELETE /api/auth/trakt` o `checkTraktHeartbeat` senza token | `disconnettiTrakt` (`$unset apiKeys.trakt*`) oppure `segnaTraktNonConfigurato` (`'not_configured'`) | HTTP `200` `{ success: true }` o `{ connected: false, status: 'not_configured' }` | [auth/index.js:236-256](../src/api/auth/index.js#L236-L256), [trakt.js:267-270](../src/clients/trakt.js#L267-L270) |

- **Timeout verificati**: polling modale **5.000 ms** ([TraktAuthModal.tsx:103](../frontend/src/components/modals/TraktAuthModal.tsx#L103)); `refreshTraktTokens` **10.000 ms** ([trakt.js:56](../src/clients/trakt.js#L56)); lock DB refresh **30.000 ms** ([trakt.js:138](../src/clients/trakt.js#L138)); `checkTraktHeartbeat` **8.000 ms** ([trakt.js:279](../src/clients/trakt.js#L279)); `safeTraktFetchDetailed` **10.000 ms** ([traktFetchers.js:61](../src/library/traktFetchers.js#L61)); finestra proattiva **1 h** (`60 * 60 * 1000` ms, [trakt.js:479](../src/clients/trakt.js#L479), [traktFetchers.js:29](../src/library/traktFetchers.js#L29)); arricchimento TMDB in `enhanceTraktItem` **5.000 ms** con batch `5` / delay `200 ms` ([trakt.js:361,560](../src/clients/trakt.js#L361)).

---

## 3. Refresh dei token, Single-Use Lock e Failover

Il `refresh_token` di Trakt è **strict single-use**: ogni chiamata a `/oauth/token` invalida il refresh token precedente e un eventuale riuso concorrente o ritentato dopo errore di rete post-invio provoca `invalid_grant: session not found`, compromettendo l'intera sessione utente.

### 3.1 Meccanismo `smartTraktRefresh` (`src/clients/trakt.js`)

Sia `fetchTraktCatalog` ([src/clients/trakt.js:478-532](../src/clients/trakt.js#L478-L532)) sia `safeTraktFetchDetailed` ([src/library/traktFetchers.js:28-102](../src/library/traktFetchers.js#L28-L102)) applicano due trigger:
- **Refresh proattivo**: se `traktExpiresAt` scade entro **1 ora** (`60 * 60 * 1000` ms), il rinnovo parte prima della richiesta dati.
- **Refresh reattivo**: su risposta HTTP `401` o `403`, se è presente `traktRefreshToken` si esegue il refresh e si ritenta una volta la chiamata.

`smartTraktRefresh(userId, refreshToken)` ([src/clients/trakt.js:124-189](../src/clients/trakt.js#L124-L189)) protegge il token monouso con quattro guardie:

1. **Blocco `requires_reauth`**: legge `traktDi(userId)`; se `status.status === 'requires_reauth'`, annulla subito senza toccare Trakt.
2. **Doppio lock (DB + RAM)**: verifica il lock persistito (`refreshInProgress` valido entro **30 s** da `refreshLockedAt`) e la `Map` in-process `ongoingRefreshes`; se un altro refresh è già in corso nello stesso processo, attende la stessa `Promise`. Altrimenti acquisisce il lock persistito con `segnaTraktInRinnovo(userId)`.
3. **Salvataggio atomico su successo**: chiama `refreshTraktTokens` (`POST /oauth/token`, timeout **10 s**, `redirect_uri: 'urn:ietf:wg:oauth:2.0:oob'`), salva la nuova coppia con `syncTraktTokensToDb` → `salvaTraktCredenziali` e imposta `'ok'` con `segnaTraktOk(userId)`.
4. **Classificazione degli errori (`classifyRefreshError`, [src/clients/trakt.js:200-250](../src/clients/trakt.js#L200-L250))**:
   - **Richiesta mai partita** (`ECONNREFUSED`, `ENOTFOUND`, `ENETUNREACH`, `EHOSTUNREACH`, `EAI_AGAIN`, oppure assenza di `err.request` ed `err.response`) → stato `'degraded'` (`segnaTraktDegradato`), **ritentabile**.
   - **Timeout (`ECONNABORTED` / `ETIMEDOUT`) o risposta HTTP negativa (`400`, `401`, `403`, ecc.)** → stato `'requires_reauth'` (`segnaTraktDaRiautorizzare`), perché il token monouso potrebbe essere stato consumato lato Trakt e non va più ritentato automaticamente.

### 3.2 Heartbeat diagnostico (`checkTraktHeartbeat`)

`checkTraktHeartbeat(userId, token)` ([src/clients/trakt.js:260-315](../src/clients/trakt.js#L260-L315)) chiama `GET /sync/last_activities` (timeout **8 s**):
- senza token → `segnaTraktNonConfigurato(userId)` (`'not_configured'`);
- risposta `200` → `segnaTraktOk(userId)` (`'ok'`);
- risposta `401`/`403` → `segnaTraktDaRiautorizzare(userId, errorMsg)` (`'requires_reauth'`);
- altri errori (rete/5xx) → `segnaTraktDegradato(userId, errorMsg)` (`'degraded'`).

> [!NOTE]
> **Persistenza transizionale su `UserAccount`**: il modello [src/models/UserAccount.js:27-66](../src/models/UserAccount.js#L27-L66) espone sia il blocco unificato `trakt.{accessToken, refreshToken, expiresAt, status}` (introdotto nel ticket 26 di `confini`) sia i campi precedenti `apiKeys.trakt*` e `traktStatus`. In [src/configurazione/door.js:120-280](../src/configurazione/door.js#L120-L280), `traktDi` legge `account.trakt` con fallback su `apiKeys`/`traktStatus`, `salvaTraktCredenziali` scrive in `apiKeys.trakt*`, mentre i mutatori di stato (`segnaTraktOk`, `segnaTraktDegradato`, `segnaTraktDaRiautorizzare`, ecc.) aggiornano entrambi i rami.

---

## 4. Sincronizzazione e riconciliazione con la libreria

La sincronizzazione opera in due direzioni con responsabilità distinte:

```mermaid
graph LR
    subgraph Stremio
        Likes[Liked & Loved Items]
        Lib[Library Datastore]
    end

    subgraph YACA
        UL[(UserLibraryItem)]
        WH[(WatchHistory)]
        PB[ProfileBuilder.syncUserHistory]
    end

    subgraph Trakt
        Ratings[Trakt /sync/ratings]
        History[Trakt history & ratings]
    end

    Lib -->|datastoreGet / ingestStremioData| UL
    Likes -->|pushToTrakt: Loved=10, Liked=8| Ratings
    History -->|fetchRecentHistory/Ratings 40| PB
    PB -->|Stremio-first dedup + $max episodesWatched| WH
```

### 4.1 Stremio → YACA e Push Ratings verso Trakt (`collection.js`)

`syncAllStremioData(userId, authKey, profileId)` ([src/stremio/collection.js:133-182](../src/stremio/collection.js#L133-L182)) recupera in parallelo:
- i cataloghi `stremio-liked-{movie,series}` e `stremio-loved-{movie,series}` da `https://likes.stremio.com` (tramite `addonKey` ottenuto da `/getAddonKey`);
- la libreria utente da `https://api.strem.io/api/datastoreGet` (`collection: 'libraryItem'`).

Passa i dati a `ingestStremioData` (`src/library/`) e, solo quando `safeProfileId === 'global'`, chiama `pushToTrakt(safeUserId, stremioData)` ([src/stremio/collection.js:209-234](../src/stremio/collection.js#L209-L234)):
- gli item **Loved** con id IMDb (`tt…`) sono inviati con `rating: 10`;
- gli item **Liked** con id IMDb (`tt…`) non già presenti nei Loved sono inviati con `rating: 8`;
- `syncTraktRatings(traktToken, ratings)` ([src/clients/trakt.js:569-579](../src/clients/trakt.js#L569-L579)) invia il batch a `POST /sync/ratings`.

Al termine, `updateSyncTimestamp` ([src/stremio/collection.js:236-265](../src/stremio/collection.js#L236-L265)) salva su `AddonConfig` `config.lastStremioSync` e `config.nextSyncInterval` (**8 ore ± 2 ore** di jitter casuale tra `-120` e `+120` minuti, usato da `isStremioSyncDue` in [src/profile/profileStaleness.js:54-71](../src/profile/profileStaleness.js#L54-L71)).

### 4.2 Trakt → Libreria / `WatchHistory` (`traktFetchers.js`, `syncRecommendations.js`, `ProfileBuilder.js`)

I fetcher e la riconciliazione incrementale non vivono più in `src/engines/`, ma dentro `src/library/`:

- **Fetcher (`src/library/traktFetchers.js`)**:
  - `safeTraktFetchDetailed(endpoint, traktToken, limit = 40, userObj)` ([traktFetchers.js:19-103](../src/library/traktFetchers.js#L19-L103)) esegue `GET` su `traktClient` con refresh proattivo/reattivo e restituisce `{ items, available, reason }` (`ok`, `empty`, `credentials`, `unauthorized`, `forbidden`, `error`).
  - `fetchRecentHistory(traktToken, mediaType, limit = 10, userObj)` → `/users/me/history/${mediaType}`.
  - `fetchRecentRatings(traktToken, mediaType, limit = 40, userObj)` → `/users/me/ratings/${mediaType}`.
- **Trigger da [`hybridServing.js:71-79`](../src/stremio/hybridServing.js#L71-L79)**:
  - Quando viene servito un catalogo ibrido/hero, se `isProfileSyncDue(profile.lastUpdated, new Date())` è vero (età strettamente maggiore di **12 ore**, `PROFILE_SYNC_INTERVAL_MS` in [src/profile/profileStaleness.js:18](../src/profile/profileStaleness.js#L18)), parte in background `syncIncrementalRecommendations(...)`. Se torna `true`, invalida la voce di cache `recommendations` con `await cache.cancella(recDesc)`.
  - > **Superata il 09/11/2026** (commit `41c3e36e`, rimozione DNA e SWR): la precedente documentazione parlava di «Sincronizzazione Incrementale Stale-SWR» e di ricalcolo dei «vettori del DNA». Oggi `CacheManager` non implementa alcuno *stale-while-revalidate* (ha un solo TTL per voce; il sync parte in background mentre il profilo supera le 12 ore e cancella la chiave solo a fine sync) e il motore DNA vettoriale è stato rimosso.
- **Cosa esegue `syncIncrementalRecommendations` ([src/library/syncRecommendations.js:34-82](../src/library/syncRecommendations.js#L34-L82))**:
  1. Verifica se è dovuto anche il sync Stremio (`isStremioSyncDueForUser`, basato su `lastStremioSync` + `nextSyncInterval` di 8 h ± jitter): se dovuto e l'utente ha `apiKeys.stremio`, invoca `syncAllStremioData`.
  2. Scarica in parallelo **40** elementi di cronologia (`fetchRecentHistory(traktToken, traktType, 40, userConfig)`) e **40** valutazioni (`fetchRecentRatings(traktToken, traktType, 40, userConfig)`).
  3. Se entrambi sono vuoti aggiorna `lastUpdated` via `touchTasteProfile` e ritorna `false`; altrimenti passa la lista combinata a `ProfileBuilder.syncUserHistory(userId, context, combined)`.
- **Cosa scrive `ProfileBuilder.syncUserHistory` ([src/profile/ProfileBuilder.js:87-235](../src/profile/ProfileBuilder.js#L87-L235))**:
  - Scrive in `WatchHistory` (tramite `scriviBatchCronologia`) sul contesto del profilo (`contestoCronologia(profileId)` = l'id del profilo; `'global'` resta solo come ripiego per un chiamante senza profilo). *(La versione precedente di questa riga diceva «un solo contesto, `'global'` quando `MODI_ABILITATI=1`»: superata il 23/12/2026 dal ticket 05 della mappa `cura-e-api`.)*
  - Scarta voci prive di `ids.tmdb`. Mappa le valutazioni Trakt in segnali: `>= 9` → `loved`, `>= 7` → `liked`, `>= 5` → `watched`, `< 5` → `negative`; le voci di cronologia diventano `watched`.
  - **Dedup Stremio-first**: se il documento `WatchHistory` ha già almeno un segnale con `source === 'stremio'` (o prefisso `stremio`), il rating Trakt viene saltato.
  - **Conteggio episodi idempotente**: conta gli episodi distinti presenti nel batch (`season-number`, o `at:<timestamp>` per i film) e aggiorna `episodesWatched` con `$max` (mai `$inc`), così sincronizzazioni ripetute non gonfiano il contatore.

> [!NOTE]
> In [LibrarySyncService.js:558-677](../src/library/ingestion/LibrarySyncService.js#L558-L677) è presente il metodo statico `syncTraktLibraryForUser(userId)` (import di `/sync/watchlist/movies` e `/sync/watchlist/shows` dentro `UserLibraryItem`), che alla data del 01/12/2026 non risulta invocato da nessun chiamante in `src/` (e alla riga 559 referenzia `UserAccount` non importato nel file).

---

## 5. Cataloghi Trakt (`TraktProvider.js`) e Keep-Alive

Il registro delle fonti ([src/ricerca/registry.js:222-237](../src/ricerca/registry.js#L222-L237)) instrada i cataloghi con prefisso `trakt_` o `_provider === 'trakt'` a [src/stremio/providers/TraktProvider.js](../src/stremio/providers/TraktProvider.js), che supporta 9 endpoint (`TRAKT_TYPE_MAP`, righe 5–15):
- personali (richiedono OAuth token): `trakt_watchlist_{movies,series}`, `trakt_recommendations_{movies,series}`, `trakt_history_{movies,series}`, `trakt_favorites_{movies,series}`;
- pubblici: `trakt_popular_shows`.

`fetchTraktCatalog` ([src/clients/trakt.js:470-544](../src/clients/trakt.js#L470-L544)) calcola la pagina (`Math.floor(skip / 20) + 1`), esegue refresh proattivo/reattivo se ha `refreshContext`, deduplica per `ids.tmdb || ids.imdb` e arricchisce ogni elemento con `enhanceTraktItem` (`rateLimitedMapFiltered` con `batchSize: 5, delayMs: 200`): preferisce l'id IMDb `tt…` (fallback `tmdb:<id>`) e interroga TMDB in `it-IT` per poster, backdrop e descrizione mancante.

**Keep-Alive**: YACA espone `GET /api/cron/warmup` in [index.js:148-150](../index.js#L148-L150) per servizi esterni di ping, senza usare scheduler Node interni per il dump TMDB (affidato al demone dedicato).
