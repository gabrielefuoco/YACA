# Architettura Frontend (Next.js & React SPA)

L'interfaccia utente di YACA (Yet Another Catalog Addon) è progettata come una Single Page Application (SPA) reattiva, moderna e focalizzata sull'ottimizzazione dell'esperienza utente. È sviluppata utilizzando **React 19**, **Next.js 16 (in modalità static export)** e **Tailwind CSS v4** per lo stile.

---

## 🏗️ Architettura Generale

Il frontend è strutturato per essere compilato in modalità statica (`output: 'export'` definito in [next.config.ts](../frontend/next.config.ts)). Gli asset generati nella cartella `frontend/out` vengono serviti direttamente dal server Express del backend Node.js (`express.static(path.join(__dirname, 'frontend', 'out'))`).

Questa non è una scelta di ripiego né un residuo storico, ma una **decisione architetturale consapevole di confine** (Ticket 17):
1. **Autenticazione same-origin**: il cookie di sessione (`yaca_session`) è `HttpOnly` e opera sulla stessa identica origine di backend e addon Stremio, azzerando qualsiasi attrito di cookie cross-site, header CORS o proxy intermedi.
2. **Ciclo di vita e deploy atomico**: la CI produce una singola immagine Docker unificata; non sussiste disallineamento di versioni o orchestrazione multi-immagine in produzione (Watchtower aggiorna un solo servizio `app`).
3. **Overhead statico trascurabile**: l'export statico è leggero e servito con header di cache HTTP ottimali; il carico sul processo Node.js è praticamente nullo.

La comunicazione con il backend avviene esclusivamente tramite API REST esposte sullo stesso host.

### Diagramma dei Flussi e dei Componenti

Il seguente diagramma illustra l'architettura dei componenti e il flusso di sincronizzazione dei dati:

```mermaid
graph TD
    subgraph UI ["Interfaccia Utente (SPA Next.js)"]
        Home["Home (app/page.tsx)"]
        DashPage["DashboardPage"]
        SetPage["SettingsPage"]
        
        Home --> DashPage
        Home --> SetPage
        
        subgraph Dashboard ["Pannelli della Dashboard"]
            ACP["ActiveCatalogsPanel.tsx"]
            EXP["ExplorePanel.tsx"]
            CRP["CreatorPanel.tsx"]
            ULP["UserLibraryPanel.tsx"]
            CLP["CatalogLivePreview.tsx"]
            
            DashPage --> ACP
            DashPage --> EXP
            DashPage --> CRP
            DashPage --> ULP
            CRP --> CLP
        end
    end

    subgraph Hooks ["Custom Hooks (State Management)"]
        useAuth["useAuth (Sessione & Cookie)"]
        useProfiles["useProfiles (Profili & Cataloghi)"]
        usePresets["usePresets (Preset & Categorie)"]
        useModo["useModoCatalogs (Modalità & Cataloghi)"]
        
        Home --> useAuth
        Home --> useProfiles
        Home --> useModo
        DashPage --> usePresets
    end

    subgraph API_Client ["API Client (lib/api.ts)"]
        apiCall["fetch() con CSRF & Credentials"]
    end

    subgraph Backend ["Backend Node.js / Express"]
        apiAuth["/api/auth/* (Verifica Sessione)"]
        apiProfilo["/api/profilo/* (Modi, Cataloghi, Libreria)"]
        apiConfig["/api/configurazione/* (Salvataggio, Anteprima & Sync Stremio)"]
        apiRicerca["/api/ricerca (Ricerca Unificata)"]
    end

    useAuth --> apiCall
    useProfiles --> apiCall
    useModo --> apiCall
    CRP --> apiCall
    
    apiCall --> Backend
    
    Backend --> DB[(MongoDB Atlas)]
    Backend --> Stremio["Stremio (Addon API)"]
```

---

## 📁 Struttura della Cartella `frontend/src/`

La codebase del frontend è organizzata in modo modulare nella cartella [frontend/src/](../frontend/src/):

*   **`app/`**: Contiene il routing e il layout globale di Next.js.
    *   [page.tsx](../frontend/src/app/page.tsx): È il punto di ingresso dell'applicazione (SPA). Gestisce le inizializzazioni, il caricamento del profilo utente e decide se mostrare la schermata di login ([LoginPage.tsx](../frontend/src/components/pages/LoginPage.tsx)) o il pannello di controllo ([DashboardPage.tsx](../frontend/src/components/pages/DashboardPage.tsx)).
*   **`components/`**: Diviso per area funzionale:
    *   `dashboard/`: Pannelli interattivi che compongono la dashboard (`ActiveCatalogsPanel.tsx`, `ExplorePanel.tsx`, `CreatorPanel.tsx`, `UserLibraryPanel.tsx`, `CatalogLivePreview.tsx`). Il pannello **Libreria utente** mostra i titoli salvati, con l'ordine scelto dall'utente (`raw_ui_state.libraryOrder`, lo stesso meccanismo di `catalogOrder`) e l'azione **«Rimuovi titoli visti»**: un'anteprima dichiara quanti titoli saranno toccati, poi la rimozione è un tombstone locale più un push a Stremio. Vedi [ALGORITHMS.md](ALGORITHMS.md) per la parte server.
    *   `layout/`: Componenti strutturali come l'Header e la barra di navigazione a tab.
    *   `modals/`: Finestre di dialogo (es. per l'autenticazione a Trakt, la sincronizzazione della libreria, la modifica di un catalogo dell'utente).
    *   `shared/`: Componenti riutilizzabili (es. poster, badge dei tipi, barre di ricerca con autocompletamento).
    *   `ui/`: Componenti grafici atomici a basso livello (pulsanti, input, dialoghi basati su Radix UI e Shadcn).
*   **`hooks/`**: Custom hooks che incapsulano lo stato applicativo:
    *   [useAuth.ts](../frontend/src/hooks/useAuth.ts): Gestisce le credenziali e la sessione in background tramite cookie.
    *   [useProfiles.ts](../frontend/src/hooks/useProfiles.ts): Centralizza le operazioni sui profili YACA (aggiunta, rimozione, rinomina, ordinamento dei cataloghi).
    *   [usePresets.ts](../frontend/src/hooks/usePresets.ts): Recupera i cataloghi pre-configurati (preset) dal server.
    *   [useModoCatalogs.ts](../frontend/src/hooks/useModoCatalogs.ts): Gestisce il cambio modalità (`generale`, `film`, `serie`, `anime`, `bambini`) e i cataloghi attivi per modalità.
    *   [useBackgroundSync.ts](../frontend/src/hooks/useBackgroundSync.ts): Stub no-op mantenuto per compatibilità; la sincronizzazione in background è interamente governata dal server (`TmdbDumpDaemon` e `POST /api/profilo/sincronizzazione`).
*   **`lib/`**: Contiene utilities e logica riutilizzabile:
    *   [api.ts](../frontend/src/lib/api.ts): Centralizza tutte le chiamate Fetch verso l'API del backend, inclusa la gestione CSRF e delle credenziali.
    *   [constants.ts](../frontend/src/lib/constants.ts): Definisce le chiavi di `localStorage`, i mapping dei generi TMDB e le opzioni globali.
    *   [utils.ts](../frontend/src/lib/utils.ts): Helper per manipolare formati di dati ed eseguire il mapping tra i modelli DB e lo stato UI.

---

## 🔒 Sicurezza e Gestione della Configurazione

### Sessione Cookie-Based e CSRF

La sicurezza dell'applicazione si basa sul principio della **Single Source of Truth** sul server. Nessun token JWT o credenziale sensibile viene salvato nel `localStorage` del client.
1.  **JWT HttpOnly**: L'identità dell'utente è custodita all'interno di un cookie cifrato gestito in modalità `HttpOnly` dal browser.
2.  **Protezione CSRF**: Ad ogni caricamento, il backend rilascia un token CSRF tramite il cookie `yaca_csrf`. Il client API ([api.ts](../frontend/src/lib/api.ts)) legge questo cookie e inietta automaticamente l'header `X-CSRF-Token` in ogni richiesta di scrittura (`POST`).

```javascript
// Estrazione del CSRF Token dal cookie e iniezione automatica
function getCsrfTokenFromCookie() {
  if (typeof document === 'undefined') return null;
  const match = document.cookie.match(/(?:^|;\s*)yaca_csrf=([^;]+)/);
  return match ? decodeURIComponent(match[1]) : null;
}

async function post(url: string, body?: object) {
  const csrfToken = getCsrfTokenFromCookie();
  const headers = csrfToken
    ? { ...JSON_HEADERS, 'X-CSRF-Token': csrfToken }
    : JSON_HEADERS;
  const res = await fetch(url, {
    method: 'POST',
    headers,
    credentials: 'include',
    body: body ? JSON.stringify(body) : undefined,
  });
  return res.json();
}
```

### Flusso di Sincronizzazione ed Economia delle Richieste

Il salvataggio delle impostazioni dell'utente avviene in due fasi separate e asincrone:

1.  **Database Auto-Save (Immediato)**: Ogni qualvolta l'utente cambia un preset, sposta o rinomina un catalogo, il frontend invoca immediatamente `/api/configurazione` per salvare lo stato aggiornato su MongoDB. Questo garantisce che nessuna modifica vada persa.
2.  **Stremio Addon Update (Debouncato e Incrementale)**: La notifica a Stremio di aggiornare il manifest dell'addon installato viene ritardata (debounced) per evitare di intasare le API Stremio.
    *   *Delay Base*: **20 secondi**.
    *   *Fattore di Accumulo*: Ogni modifica consecutiva effettuata dall'utente prima dello scadere del timer incrementa il delay di **1 secondo** (20s + 1s × N). Questo previene chiamate multiple se l'utente sta riordinando rapidamente una lista.

---

## 🎛️ Modalità dell'Account, Cursori e Creator

### Modalità dell'Account
Al posto dei vecchi pannelli di gestione profili e grafici DNA (tutti rimossi), [DashboardPage.tsx](../frontend/src/components/pages/DashboardPage.tsx) è organizzata intorno alle **cinque modalità dell'account** gestite tramite `/api/profilo/modi*`:
*   **`generale` (`🏠`)**: tutti i tipi di contenuto (film, serie, anime).
*   **`film` (`🎬`)**: solo film.
*   **`serie` (`📺`)**: solo serie TV.
*   **`anime` (`🏮`)**: solo anime (film e serie anime).
*   **`bambini` (`🧸`)**: attiva il filtro Kids Mode, censurando contenuti non adatti a un pubblico giovane.

Ogni modalità conserva i propri cataloghi attivi e il relativo ordine ([ActiveCatalogsPanel.tsx](../frontend/src/components/dashboard/ActiveCatalogsPanel.tsx), [ExplorePanel.tsx](../frontend/src/components/dashboard/ExplorePanel.tsx)).

### Cursori del Motore (`tonalita` e `notorieta`)
La dashboard e [SettingsPage.tsx](../frontend/src/components/pages/SettingsPage.tsx) espongono i due cursori unici per l'account (`tonalita` e `notorieta`), salvati in automatico via `POST /api/configurazione` con debounce di 500 ms.

### Creator e Anteprima Live
*   [CreatorPanel.tsx](../frontend/src/components/dashboard/CreatorPanel.tsx): consente di creare o modificare cataloghi personalizzati (sia da query/sintassi sia come liste manuali), usando [AutocompleteSearch.tsx](../frontend/src/components/shared/AutocompleteSearch.tsx) su `/api/ricerca?tipo=...`.
*   [CatalogLivePreview.tsx](../frontend/src/components/dashboard/CatalogLivePreview.tsx): interroga `POST /api/configurazione/anteprima` per mostrare le prime card risultanti e i relativi motivi/filtri prima del salvataggio.
