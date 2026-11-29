# Diagnosi: apertura profilo lenta e 0 cataloghi in dashboard (`/`)

Analisi read-only su frontend (`frontend/src/**`) e backend (`src/api/**`, `src/profile/**`, `src/stremio/**`, `src/pool/**`, `src/cache/**`, `src/clients/**`).

---

## 1. Waterfall delle richieste all'apertura della dashboard / profilo

In YACA con modalità attive (`MODI_ABILITATI=1`), ogni modalità (`generale`, `film`, `serie`, `anime`, `bambini`) funge da pannello profilo (`DashboardPage.tsx:243`: *«Pannello della modalità selezionata (aperto come una pagina profilo)»*).

### 1A. Apertura iniziale di `/` (utente con sessione cookie)

| Ordine | Richiesta | Chi la attiva | Scopo | Bloccante? |
|---|---|---|---|---|
| 1 (mount, parallela) | `GET /api/auth/me` | `useAuth` (`frontend/src/hooks/useAuth.ts:18-38`) | Verifica cookie `yaca_session`, imposta `stremioAuth` e `authLoaded` | **Sì (UI)**: `page.tsx:545` mostra `<DashboardSkeleton />` finché `authLoaded === false` |
| 1 (mount, parallela) | `GET /api/configurazione/preset` | `usePresets` (`frontend/src/hooks/usePresets.ts:13-23`, chiamato da `page.tsx:190`) | Carica preset statici e `profileTemplates` | No (ma duplicata quando monta `<ExplorePanel />`: `ExplorePanel.tsx:77`) |
| 1 (mount, parallela) | `GET /api/profilo/modi` | `useModoCatalogs` (`frontend/src/hooks/useModoCatalogs.ts:43, 59-62`) | Legge le 5 modalità e `attivo` (`activeModo`) | **Sì (serializza #2)** (`await fetchModi()` prima di `fetchCataloghi` a line `62-66`). **Non** blocca `<DashboardSkeleton />` |
| 1b (dopo `useConfig`, se manca `userId` in `localStorage`) | `GET /api/auth/me` (duplicata) | `Home` `useEffect` (`frontend/src/app/page.tsx:76, 93`) | Risolve `userId` prima di chiamare `api.getProfile()` | **Sì (UI + serializza `GET /api/profilo`)** |
| 1c (dopo `useConfig` o #1b) | `GET /api/profilo` | `Home` `useEffect` (`frontend/src/app/page.tsx:99, 136`) | Legge `profiles`, `activeProfileId`, `apiKeys`, `configVersion`, `heroCatalogs` (`src/api/profilo.js:33-78`) | **Sì (UI)**: blocca `isInitializing` / `<DashboardSkeleton />` (`page.tsx:545`), **anche per `await resolveProfileShelves(...)` su `heroCatalogs` che `page.tsx` ignora** (`src/api/profilo.js:58-60, 72`) |
| 2 (dopo `GET /api/profilo/modi`) | `GET /api/profilo/cataloghi?modo=<attivo>` | `useModoCatalogs` (`frontend/src/hooks/useModoCatalogs.ts:30, 66`) | Carica `gruppi` (`suggerimenti`, `watchlist`, `creazioni`, `tutti`) con flag `attivo` (`src/profile/cataloghiEsplora.js:271-312`) | **No su skeleton, sì sui cataloghi**: finché non torna, `cataloghiData` è `null` e `ActiveCatalogsPanel` mostra **0 cataloghi** (`DashboardPage.tsx:151, 399, 418-425`) |
| 3 (post-idratazione +500ms) | `POST /api/configurazione` | `Home` auto-save `useEffect` (`frontend/src/app/page.tsx:244-264`) | Salva `profiles` idratati (anche senza modifiche utente) + re-invia `stremioAddonUpdate` dopo 20s (`page.tsx:271-307`) | No |
| 4 (al mount di `<DashboardPage />`) | `POST /api/configurazione/anteprima` (N×) | `PosterRow` (`frontend/src/components/shared/PosterRow.tsx:31-46`) via `IntersectionObserver` | Carica i poster per ogni card catalogo visibile | No, ma compete su MongoDB (`resolveUserConfig` + `contestoDi`) e sul `domainLimiter` (`120 req/60s`, `index.js:172-174`) |

### 1B. Transizione Login -> Dashboard senza full refresh (`LoginPage` -> `DashboardPage`)

| Ordine | Richiesta | Chi la attiva | Scopo | Esito / Bloccante? |
|---|---|---|---|---|
| 0 (al mount su `/`) | `GET /api/profilo/modi` -> `GET /api/profilo/cataloghi?modo=generale` | `useModoCatalogs` (`page.tsx:204`, `useModoCatalogs.ts:59-71`) | Eseguito **una sola volta al mount** anche se non loggati | Entrambe tornano **401**, inghiottite dal `catch` (`useModoCatalogs.ts:34-36, 52-54`). `cataloghiData` resta `null` |
| 1 | `POST /api/auth/login` | `LoginPage` (`LoginPage.tsx:47`) | Autentica Stremio e imposta cookie `yaca_session` | Sì |
| 2 | `POST /api/configurazione` | `handleLoginComplete` (`page.tsx:418`) | Salva configurazione iniziale; poi `setStremioAuth` fa montare `<DashboardPage />` | **Bug**: `useModoCatalogs` **non ha dipendenze su auth/userId**, quindi non ri-esegue fetch -> **0 cataloghi finché non si fa refresh** |

### 1C. Cambio profilo/modalità in `DashboardPage` (senza refresh)

| Ordine | Richiesta | Chi la attiva | Scopo | Bloccante? |
|---|---|---|---|---|
| 1 (click su card modalità) | `GET /api/profilo/cataloghi?modo=<nuovoModo>` | `DashboardPage.tsx:210-211` -> `selectModoTab` (`useModoCatalogs.ts:74-80`) | Carica i cataloghi servibili della modalità selezionata | Nessuna cache client; latenza piena del backend se la modalità è fredda. `ActiveCatalogsPanel` ignora `cataloghiLoading`; nessuna cancellazione (`AbortController`) di richieste precedenti |
| 2 (click su «Attiva») | `POST /api/profilo/modi/attiva` -> `GET /api/profilo/cataloghi?modo=<nuovoModo>` -> `GET /api/profilo/modi` | `DashboardPage.tsx:298` -> `selectModo` (`useModoCatalogs.ts:83-113`) | Attiva la modalità in DB, propaga a Stremio (fire-and-forget), poi **2 GET sequenziali** | Sì (`isSwitchingModo`), doppia serializzazione |

---

## 2. Cause classificate per impatto (con evidenze `file:line`)

### Asse (a): Perché mostra **0 cataloghi**

1. **[CRITICA] `cataloghiData === null` collassato a `[]` e `ActiveCatalogsPanel` cieco allo stato `loading`**
   - `frontend/src/hooks/useModoCatalogs.ts:16-17`: `cataloghiData` parte `null` e `cataloghiLoading` parte `false`.
   - `frontend/src/components/pages/DashboardPage.tsx:150-151`: `if (!cataloghiData?.gruppi) return [];` trasforma il `null` iniziale (o un errore di rete) in `cataloghiAttivi = []`.
   - `frontend/src/components/pages/DashboardPage.tsx:399, 418-426`: mostra `0` nel badge e monta `<ActiveCatalogsPanel catalogs={cataloghiAttivi} ... />` **senza passargli `cataloghiLoading`** (passato solo a `ExplorePanel` a line `432`).
   - `frontend/src/components/dashboard/ActiveCatalogsPanel.tsx:9-16, 80-98`: non ha prop `loading`; appena `catalogs.length === 0`, mostra *"Nessun catalogo attivo nella modalità selezionata"*. Quando `GET /api/profilo/modi` + `GET /api/profilo/cataloghi` finalmente rispondono «dopo un po'», i cataloghi appaiono.

2. **[CRITICA] `useModoCatalogs` eseguito al mount prima del login e mai ri-attivato dopo l'autenticazione («senza full refresh»)**
   - `frontend/src/app/page.tsx:204`: `useModoCatalogs` è montato in `Home` incondizionatamente, anche quando `!isLoggedIn` (`LoginPage` visibile).
   - `frontend/src/hooks/useModoCatalogs.ts:59-71`: il `useEffect` ha dipendenze `[fetchModi, fetchCataloghi]` (entrambe `[]`), quindi gira **una sola volta al mount**, riceve `401` (logga solo `console.warn` a linee `35, 53`), lascia `cataloghiData = null`. Quando `handleLoginComplete` (`page.tsx:381-456`) imposta `stremioAuth` e mostra `DashboardPage` senza reload della pagina, `useModoCatalogs` non ri-fetcha e la dashboard resta a **0 cataloghi** fino a un refresh.

3. **[ALTA] Race condition su `fetchCataloghi` al cambio modalità (nessun `AbortController`, nessun check sulla modalità corrente)**
   - `frontend/src/hooks/useModoCatalogs.ts:24-39, 74-80`: `selectModoTab(nuovoModo)` aggiorna `selectedModo`, ma `fetchCataloghi` non annulla la richiesta precedente e a line `31-33` chiama `setCataloghiData(data)` senza verificare `modoDaCaricare === selectedModoRef.current`. Se la risposta lenta della modalità A (o una modalità con 0 attivi) arriva dopo il passaggio alla modalità B, sovrascrive `cataloghiData` con i dati della modalità sbagliata.
   - Inoltre `DashboardPage.tsx:119-121` (`useEffect(() => setSelectedModo(activeModo), [activeModo])`) può riportare `selectedModo` indietro quando `fetchModi()` termina dopo un click utente.

4. **[MEDIA] Errori API silenziosi in `useModoCatalogs` + stato legittimamente vuoto in `config.cataloghi[modo]`**
   - `useModoCatalogs.ts:34-36`: qualsiasi errore (`401`, `429` da `domainLimiter`, `500`, timeout) lascia `cataloghiData` invariato (`null` al primo load -> 0 cataloghi) senza UI di errore né retry.
   - `src/profile/modo.js:304-319` + `src/profile/cataloghiEsplora.js:200`: se `config.cataloghi[modo]` è vuoto/assente sul documento, tutte le voci hanno `attivo: false` -> `cataloghiAttivi` è `[]`.

---

### Asse (b): Perché è **molto lento**

1. **[CRITICA] `GET /api/profilo` esegue inutilmente `await resolveProfileShelves(...)` bloccando lo skeleton iniziale**
   - `src/api/profilo.js:47-60, 72`: `GET /api/profilo` chiama `getCachedProfileShelves(activeProfId)` e `getCachedProfileShelves(user.userId)` **senza `chiaveCacheScaffali` (`::${modo}`)** (`src/cache/shelfKey.js:113-123`). Con `MODI_ABILITATI=1` la L1 RAM cache è scritta sotto `${id}::${modo}`, quindi questi due lookup fanno **sempre miss**.
   - Di conseguenza `GET /api/profilo` entra in `await resolveProfileShelves({ userConfig: user, profileId: activeProfId })` per costruire `heroCatalogs` (`src/api/profilo.js:72`).
   - `frontend/src/app/page.tsx:136-169, 545`: `isInitializing` resta `true` (mostrando `<DashboardSkeleton />`) finché `GET /api/profilo` non risponde, **ma `page.tsx` non usa minimamente `data.heroCatalogs`**!

2. **[CRITICA] `resolveProfileShelves` a freddo per ogni modalità: 2× `POST /scaffali` (~1.5–4s cad., timeout 10s), doppio medium sprecato in `film`/`serie`, e cache miss su cold start**
   - `src/stremio/shelvesResolver.js:160-238` + `src/cache/shelfKey.js:4, 32, 82-98`:
     - Ogni chiamata a `POST /scaffali` sul servizio Python costa ~1.5–4s (`shelfKey.js:4`, `services/graph/README.md:36`, `SCAFFALI_PER_MODALITA = 16`, `GRAPH_TIMEOUT_MS = 10000` in `src/clients/graphClient.js:20`).
     - Poiché `modo` entra sia in `chiaveCacheScaffali` (`shelfKey.js:122`) sia in `buildShelfCacheKey` (`shelfKey.js:93`), la prima apertura di ciascuna delle 5 modalità manca sia L1 (`cachedProfileShelves`) sia L2 Redis (`shelvesCache`) ed esegue `Promise.all([movie, series])` (`shelvesResolver.js:235-238`).
     - In modalità `film` o `serie` (`src/profile/modo.js:68-69`: `leve.medium` impostato), `resolveProfileShelves` calcola comunque **entrambi** i medium (`movie` e `series`), benché `servibileNelModo` (`src/profile/cataloghiEsplora.js:142-145`) scarti subito l'altro medium.
   - `src/stremio/shelvesResolver.js:113-117, 243-250`: se uno dei due medium ha 0 semi o 0 scaffali (`[]`), **non viene salvato in `cachedProfileShelves`** (`movieShelves.length > 0` / `seriesShelves.length > 0`), quindi `hasCachedMovie && hasCachedSeries` (`:117`) resta `false` per sempre: ogni richiesta successiva ripete le query MongoDB di `semiDi` (`src/library/seeds.js:125, 172`) e la lettura Redis su `shelvesCache`.
   - `src/stremio/shelvesResolver.js:193-195` + `src/clients/graphClient.js:23-34, 216-220`: al primo avvio del processo Node, `cachedHealth.data` è `null`, quindi `getGraphHealthVersionsCached()` restituisce `null` -> `buildShelfCacheKey` calcola `g: ""` (`shelfKey.js:86`), **mancando eventuali chiavi Redis già calde** (che contengono `artefatto|ricetta`) finché non completa la prima `POST /scaffali`!

3. **[ALTA] Waterfall sequenziali nel frontend (`useModoCatalogs` + `page.tsx`) e assenza totale di cache client per modalità**
   - `useModoCatalogs.ts:62-66`: `GET /api/profilo/cataloghi` parte **solo dopo** il completamento di `GET /api/profilo/modi`, anche se `GET /api/profilo/cataloghi` senza `?modo=` risolve già il modo attivo lato server (`src/api/profilo.js:181`, `src/profile/cataloghiEsplora.js:186-187`).
   - `useModoCatalogs.ts:24-39, 74-80`: nessuna cache in memoria lato client (`Map<ModoId, CataloghiEsploraResponse>`): ogni clic tra le modalità rifà da capo `GET /api/profilo/cataloghi`.
   - `useModoCatalogs.ts:102-103`: `selectModo` serializza `POST /api/profilo/modi/attiva` -> `await fetchCataloghi` -> `await fetchModi`.
   - `page.tsx:93-99` (senza `userId` salvato): duplica `GET /api/auth/me` prima di `GET /api/profilo`.
   - `ExplorePanel.tsx:77`: chiama `usePresets()` a ogni apertura di Esplora, duplicando `GET /api/configurazione/preset`.

---

## 3. Perché un refresh (F5) risolve il problema

1. **Lato frontend**: il refresh rimonta `Home` quando il cookie `yaca_session` è ormai presente, quindi `useModoCatalogs` non prende più `401` e popola `cataloghiData`; inoltre azzera eventuali richieste concorrenti/bloccate o stati `null` rimasti dopo errori inghiottiti.
2. **Lato backend (riscaldamento delle cache di modulo/Redis)**: il refresh **non** aggira le cache backend — ne **beneficia**! Al momento del refresh, la prima chiamata lenta ha quasi sempre già terminato e popolato:
   - `cachedProfileShelves` (Map in module-scope in `src/pool/index.js:46`, per `${id}::${modo}`)
   - `shelvesCache` (`CacheManager` in `src/cache/cacheInstances.js:31-35`, L1 RAM 2h + L2 Redis 24h)
   - `cachedHealth` (variabile di modulo in `src/clients/graphClient.js:23`, popolata dalla risposta di `/scaffali` a line `216-220`, così le chiavi `buildShelfCacheKey` includono le versioni reali `artefatto|ricetta`).
   Quindi la richiesta del refresh colpisce cache calde e torna in pochi millisecondi.

---

## 4. Il backend può restituire una lista vuota legittimamente? Segnala «non pronto» vs «vuoto»?

- **Sì, può restituire scaffali/cataloghi vuoti legittimamente, e NO, non distingue «non pronto» da «vuoto»**:
  - `src/stremio/shelvesResolver.js:12, 177-179, 220-223, 255-262`: su cold start (`semi.length === 0`) o errore/timeout del servizio grafo (`GRAPH_TIMEOUT_MS = 10000`), `resolveProfileShelves` cattura tutto e restituisce `[]` silenziosamente senza lanciare eccezioni.
  - `src/cache/CacheManager.js:19, 159-160`: se il grafo risponde `{ scaffali: [] }`, `shelvesCache` memorizza il payload vuoto per `EMPTY_PAYLOAD_TTL_MS = 60_000` (1 minuto).
  - `src/profile/cataloghiEsplora.js:271-312`: `elencaEsplora` omette semplicemente i gruppi vuoti (`if (suggerimenti.length > 0) gruppi.suggerimenti = ...` a line `278`) e risponde **HTTP 200** con `{ modo, gruppi, configVersion }` — **nessun campo di stato** (`ready`, `statoGrafo`, `isSyncing`, `degraded`). Se `config.cataloghi[modo]` è vuoto e `suggerimenti` manca (per grafo giù/cold start o 0 semi), il frontend non ha modo di distinguere «non hai ancora cataloghi attivi / 0 suggerimenti reali» da «il grafo ha fatto timeout o la sincronizzazione è ancora in corso».

---

## 5. Due fix alternativi proposti (nessuna modifica applicata)

### Opzione 1 — Fix solo Frontend (minimale, zero cambi API)

1. **Collegare `useModoCatalogs` allo stato di autenticazione e parallelizzare l'avvio** (`frontend/src/app/page.tsx:204`, `frontend/src/hooks/useModoCatalogs.ts:59-71`):
   - Passare `enabled: isLoggedIn` a `useModoCatalogs` e includerlo nelle dipendenze del `useEffect` iniziale (risolve `401` post-login senza refresh).
   - Avviare `fetchModi()` e `fetchCataloghi()` in parallelo (`Promise.all`) al posto del waterfall sequenziale (`GET /api/profilo/cataloghi` senza `?modo=` usa già la modalità attiva).
2. **Cache client per modalità + `AbortController` + guard anti-race** (`useModoCatalogs.ts:24-39, 74-80`):
   - Mantenere una `Map<ModoId, CataloghiEsploraResponse>` in un `useRef` (aggiornata anche sulle mutazioni ottimistiche): al cambio tab mostrare subito i dati in cache se presenti mentre si rivalida in background (`silenzioso`), o altrimenti mostrare stato di caricamento.
   - Usare `AbortController` per annullare richieste precedenti e verificare `modoDaCaricare === selectedModoRef.current` prima di `setCataloghiData`.
   - Esporre uno stato esplicito `error` / `isReady` invece di lasciare `cataloghiData === null` in silenzio.
3. **Separare «loading» da «0 cataloghi» in `DashboardPage` e `ActiveCatalogsPanel`** (`DashboardPage.tsx:150-151, 399, 418-426`, `ActiveCatalogsPanel.tsx:9-16, 80`):
   - Passare `loading={cataloghiLoading || !cataloghiData || cataloghiData.modo !== selectedModo}` ad `ActiveCatalogsPanel` (e mostrare skeleton/spinner invece di `0` e *"Nessun catalogo attivo nella modalità selezionata"*).
   - Evitare in `DashboardPage.tsx:119-121` di sovrascrivere `selectedModo` con `activeModo` se l'utente ha già cliccato un tab.
   - Rimuovere la chiamata duplicata a `usePresets()` in `ExplorePanel.tsx:77` quando `propsPresets` è già passato, e in `page.tsx:93` riusare lo stato di `useAuth` invece di richiamare `api.authMe()`.

**Trade-off Opzione 1**:
- **Pro**: zero rischio di regressione sui contratti backend/test esistenti; elimina subito i 3 trigger principali dei «0 cataloghi» (flash iniziale, login senza refresh, race condition cambio tab) e il waterfall client `modi -> cataloghi`.
- **Contro**: **non** elimina la lentezza server-side di `GET /api/profilo` (che continua a bloccare `<DashboardSkeleton />` per `resolveProfileShelves`), **non** risolve i cache miss di `shelvesResolver` a freddo/mono-medium, e lascia il frontend incapace di distinguere «grafo non pronto/timeout» da «lista vuota reale».

---

### Opzione 2 — Fix di Contratto Backend (+ adattamento minimo Frontend)

1. **Togliere `resolveProfileShelves` dal path bloccante di `GET /api/profilo`** (`src/api/profilo.js:47-73`):
   - `GET /api/profilo` usa solo `UserConfig.resolveUserConfig` (DB) e legge la cache L1 solo tramite `chiaveCacheScaffali(activeProfId, user)` / `chiaveCacheScaffali(user.userId, user)` **senza** invocare `await resolveProfileShelves(...)` in modo bloccante (oppure omette `heroCatalogs` quando non richiesto da query, visto che `page.tsx` non lo legge). Il bootstrap di `/` scende da secondi a <50ms.
2. **Correggere `resolveProfileShelves` e chiavi cache** (`src/stremio/shelvesResolver.js:113-119, 193-195, 227-250`):
   - Risolvere `graphClient.getGraphHealthVersions()` (async, cached 60s in RAM) prima di `buildShelfCacheKey`, evitando il miss Redis `g: ""` al primo avvio del processo.
   - Se `modoPool?.leve?.medium` è `'movie'` o `'series'` (`film` / `serie`), interrogare **solo** quel medium invece di lanciare sempre 2 chiamate `POST /scaffali`.
   - Memorizzare in `cachedProfileShelves` (con marcatore/TTL breve per risultati vuoti o stato esplicito per-medium) anche il caso «0 semi / 0 scaffali», così un utente solo-film o solo-serie non buca `hasCachedMovie && hasCachedSeries` a ogni richiesta.
3. **Contratto esplicito «pronto vs non pronto / degradato» in `GET /api/profilo/cataloghi`** (`src/profile/cataloghiEsplora.js:271-312`, `src/stremio/shelvesResolver.js`):
   - Estendere la risposta di `elencaEsplora` (retrocompatibile) con `{ modo, gruppi, configVersion, statoGrafo }` dove `statoGrafo` vale `'pronto' | 'vuoto_senza_storia' | 'non_disponibile'` (derivato da `resolveProfileShelves` + eventuale `syncStatus.isSyncing`), e far sì che `DashboardPage` / `ActiveCatalogsPanel` (combinato con la guardia loading/auth/abort lato frontend) mostrino uno stato chiaro di «generazione/riprova» quando `statoGrafo === 'non_disponibile'` invece di «0 cataloghi».

**Trade-off Opzione 2**:
- **Pro**: risolve alla radice **entrambi** gli assi: abbatte la latenza di apertura profilo (elimina il blocco di `GET /api/profilo`, dimezza le chiamate `/scaffali` in `film`/`serie`, evita il cold-start cache miss su `g: ""` e sui profili mono-medium) e fornisce il contratto onesto «non pronto vs vuoto».
- **Contro**: richiede deploy coordinato backend + frontend e verifica dei test di contratto (`tests/cataloghiEsplora.test.js`, `tests/shelvesResolver.test.js`, `tests/domainSurface.test.js`). (Nella pratica, la soluzione ideale è applicare i fix frontend dell'Opzione 1 insieme all'Opzione 2).
