# Architettura Frontend (SPA Next.js)

Questo documento descrive l'interfaccia web di YACA com'è implementata in [`frontend/`](../frontend/), come comunica con il backend Express, come viene compilata ed esposta in produzione, e come si comporta quando il backend rallenta o degrada. È rivolto a chi deve modificare la UI, toccare le API consumate dal client o diagnosticare problemi di sessione, salvataggio e deploy.

> **Aggiornato il 23/12/2026**: il frontend è stato migrato dal vecchio modello a cinque modalità al modello a **profili-persona** con `tipo: 'generale' | 'anime' | 'bambini'` (`/api/profilo/profili*`, `/api/profilo/cataloghi?profileId=`) e integrato con il router opzionale **`/api/agent/v1`** (pannello **Cura & Istantanee**, nascosto automaticamente se `AGENT_API` è spento e le rotte rispondono `404`). Il modello di identità in vigore è in [PROFILE_AND_IDENTITY.md](PROFILE_AND_IDENTITY.md); le rotte dell'agente sono in [CURA_AND_AGENT_API.md](CURA_AND_AGENT_API.md).

## 1. Stack, versioni reali e sistema visivo

Le dipendenze effettive dichiarate in [`frontend/package.json`](../frontend/package.json#L11-L35) (verificate il 04/12/2026) sono:

| Componente | Versione (`package.json`) | Ruolo e configurazione |
|---|---|---|
| Next.js | `16.1.6` | Framework SPA con export statico (`output: 'export'`, `trailingSlash: true`, `images: { unoptimized: true }` in [`next.config.ts`](../frontend/next.config.ts#L3-L7)) |
| React / React DOM | `19.2.3` | Runtime UI lato client (`'use client'` sulle superfici interattive) |
| TypeScript | `^5` | Compilazione strict con alias `@/* -> ./src/*` ([`tsconfig.json`](../frontend/tsconfig.json#L2-L24)) |
| Tailwind CSS / PostCSS | `^4` | Foglio di stile unico in [`globals.css`](../frontend/src/app/globals.css#L1-L53) tramite [`postcss.config.mjs`](../frontend/postcss.config.mjs#L1-L7) |
| Radix UI + Shadcn (`new-york`) | `@radix-ui/react-dialog` `^1.1.15`, `label` `^2.1.8`, `select` `^2.2.6`, `slider` `^1.3.6`, `slot` `^1.2.4`, `switch` `^1.2.6` | Primitive accessibili in [`components/ui/`](../frontend/src/components/ui/) (`cva` `^0.7.1`, `clsx` `^2.1.1`, `tailwind-merge` `^3.5.0`, [`components.json`](../frontend/components.json#L1-L23)) |
| Lucide Icons | `^0.575.0` | **Unica** libreria di icone del frontend |

### Palette, classi vetro e sfondo

Il tema è esclusivamente chiaro su base crema (`--color-background: #EED9B9`, `--color-foreground: #5E0006`), registrato dentro `@theme inline` in [`globals.css`](../frontend/src/app/globals.css#L10-L53) affinché Tailwind v4 generi utility come `bg-background` e `text-foreground` (prima di aggiungerli al blocco `@theme inline`, l'header risultava trasparente allo scroll; oggi [`Header.tsx`](../frontend/src/components/layout/Header.tsx#L6) usa comunque `bg-[#F5E2C3]/70` esplicito).

- **Classi vetro** ([`globals.css`](../frontend/src/app/globals.css#L105-L132)): `.glass-panel` e `.glass-card` hanno `border-radius: 1rem` e stanno fuori da `@layer`, quindi prevalgono su utility di bordo/sfondo confliggenti. L'effetto hover `.glass-card:hover` è confinato in `@media (hover: hover) and (pointer: fine)` per evitare che sui dispositivi touch la card resti sollevata dopo il tocco.
- **Icone**: Material Symbols Outlined è stato rimosso (evitando il layout shift delle ligature prima del caricamento del font); resta solo `lucide-react`.
- **Sfondo animato** ([`AnimatedBackground.tsx`](../frontend/src/components/ui/AnimatedBackground.tsx#L63-L183)): shader WebGL a 30 fps massimi (`MIN_FRAME_MS = 33`), si sospende su `document.hidden`, disegna un solo fotogramma con `prefers-reduced-motion: reduce` e degrada al `#EED9B9` del `<body>` se WebGL non è disponibile.

---

## 2. Export statico e servizio da Express

`frontend/out` viene compilato con `npm run build` (`next build` con `output: 'export'`) e servito direttamente dal processo Node/Express principale:

1. **Asset statici**: [`index.js`](../index.js#L104) monta `express.static(path.join(__dirname, 'frontend', 'out'), staticOptions)`. Le immagini di brand `/fiamma_yaca.png` e `/logo_yaca.png` hanno anche route dedicate con fallback in [`index.js`](../index.js#L69-L93).
2. **Catch-all SPA**: [`index.js`](../index.js#L200-L210) intercetta ogni `GET` che non inizia con `/api`, `/manifest.json` e non termina con estensione statica, inviando `frontend/out/index.html` (permette anche gli URL con prefisso utente come `/<userId>/configure`). Se `frontend/out/index.html` manca o è vuoto, risponde HTTP `404` HTML senza far cadere l'addon Stremio né generare 500.

> [!NOTE]
> **Perché lo stesso processo (Decisione 17, mappa `confini`, 17/10/2026)**: servire client e addon Stremio dalla stessa origine azzera i problemi CORS e consente al cookie `yaca_session` (`HttpOnly`) di restare same-origin, con un solo container e senza reverse proxy aggiuntivi. Lo script `"start": "next start"` in [`frontend/package.json`](../frontend/package.json#L8) è usato solo se si avvia Next localmente con `.next`, mai in produzione.

> **Superata il 20/10/2026** dal ticket 24 ([`Dockerfile`](../Dockerfile#L13-L28), [`DEPLOYMENT_HOME_SERVER.md`](DEPLOYMENT_HOME_SERVER.md#L24-L52)): il ticket 56 (`19/10/2026`) aveva portato la compilazione dell'export fuori dall'immagine principale (workflow separato + script host `ops/frontend-aggiorna.sh` + bind mount su `/app/frontend/out`) per evitare che modifiche al frontend ricostruissero e riavviassero l'addon. Il 20/10/2026 i due artefatti sono risultati disallineati (container aggiornato ma JS vecchio servito dal mount); la compilazione è quindi rientrata nello stadio `frontend-build` del [`Dockerfile`](../Dockerfile#L18-L28), che scrive `out/version.json` con lo SHA del build esposto da `GET /health` ([`index.js`](../index.js#L116-L144)).

---

## 3. Struttura di `frontend/src/`

Albero completo e commentato dei sorgenti in [`frontend/src/`](../frontend/src/):

```text
frontend/src/
├── app/
│   ├── globals.css                 # Token Tailwind v4 (@theme inline), scrollbar utilities, .glass-panel/.glass-card
│   ├── layout.tsx                  # Root layout HTML lang="it", viewport cover, AnimatedBackground
│   └── page.tsx                    # Entry SPA: bootstrap auth/profilo, auto-save 500 ms, delayed sync Stremio 20 s
├── components/
│   ├── pages/
│   │   ├── LoginPage.tsx           # Wizard 2 step: login Stremio (/api/auth/login) + connessione opzionale Trakt
│   │   ├── DashboardPage.tsx       # Selettore profili-persona (crea/rinomina/cambia tipo/elimina/attiva), switch onlyIta, slider Tonalità/Notorietà, tab Attivi/Esplora/Cura e viste Gusti/Creatore/Libreria
│   │   └── SettingsPage.tsx        # Pannello Impostazioni (Installa in Stremio, Account, Trakt, Logout) + pillole condivise
│   ├── layout/
│   │   ├── Header.tsx              # Barra sticky superiore con logo e slot navigazione
│   │   └── TabNav.tsx              # Navigazione primaria tra area Dashboard e area Impostazioni
│   ├── dashboard/
│   │   ├── ActiveCatalogsPanel.tsx # Lista ordinabile dei cataloghi attivi (drag su desktop, frecce su mobile, skeleton loading)
│   │   ├── ExplorePanel.tsx        # 19 pillole di categoria + gruppi dinamici (Raccomandazioni, Creazioni, Tutti, Anime) + ricerca interna
│   │   ├── CuraPanel.tsx           # Pannello Cura & Istantanee su /api/agent/v1 (righe vive, istruzioni, storico, compila, ripristina; nascosto se 404)
│   │   ├── CreatorPanel.tsx        # Costruttore cataloghi: sintassi deterministica (LEGENDA), discovery, simili, lista manuale
│   │   ├── UserLibraryPanel.tsx    # Griglia libreria: aggiunta TMDB, selezione multipla, «Rimuovi visti», modalità «Ordina», «⋯» ActionSheet
│   │   ├── CatalogLivePreview.tsx  # Anteprima live su POST /api/configurazione/anteprima (fino a 20 poster con % Match)
│   │   └── DashboardSkeleton.tsx   # Scheletro responsive di caricamento allineato al layout a regime
│   ├── modals/
│   │   ├── EditCatalogModal.tsx    # Dialog fullscreen mobile / 95vw desktop con CreatorPanel in modifica
│   │   ├── SyncLibraryModal.tsx    # Conferma conversione libreria verso formati arricchiti YACA/ERDB
│   │   └── TraktAuthModal.tsx      # OAuth Device Flow Trakt (/api/auth/trakt/code + polling /token)
│   ├── shared/
│   │   ├── CatalogItem.tsx         # Card catalogo unificata tra Cataloghi Attivi ed Esplora + dialog spiegazione semi grafo
│   │   ├── PosterCard.tsx          # Primitiva poster 2:3 (size sm/md/fluid, titlePlacement none|below, slot actions in alto a destra)
│   │   ├── PosterImage.tsx         # <img> lazy con fallback legato a failedSrc (riprova automaticamente se src cambia)
│   │   ├── PosterRow.tsx           # Carosello lazy (IntersectionObserver) dei poster di anteprima per CatalogItem/Creator
│   │   └── AutocompleteSearch.tsx  # Ricerca TMDB debouncata 400 ms (verticale per tag/persone, orizzontale con «+» per titoli)
│   └── ui/
│       ├── action-sheet.tsx        # Menu azioni touch (48 px/riga) costruito in portal su Dialog
│       ├── AnimatedBackground.tsx  # Canvas WebGL shader crema/terracotta con fallback statico
│       └── badge.tsx, button.tsx, dialog.tsx, input.tsx, label.tsx, select.tsx, skeleton.tsx, slider.tsx, switch.tsx
├── hooks/
│   ├── useAuth.ts                  # Verifica sessione /api/auth/me; mantiene stato stremioAuth/traktToken senza token in localStorage
│   ├── useConfig.ts                # Segnale di mount lato client (isLoaded)
│   ├── useProfiles.ts              # Stato profili, preset selezionati, ordine cataloghi/libreria, helper refreshSync
│   ├── useProfileCatalogs.ts       # Stato profili-persona (/api/profilo/profili*) e cataloghi Esplora/Attivi (?profileId=) con aggiornamenti ottimistici e rollback
│   ├── useCura.ts                  # Lettura stato/righe/cure/istantanee e azioni compila/ripristina su /api/agent/v1 (silenzioso su 404)
│   ├── usePresets.ts               # Carica GET /api/configurazione/preset ed estrae le categorie
│   ├── useFinePointer.ts           # Media query (hover: hover) and (pointer: fine) per abilitare drag HTML5 solo con mouse
│   └── useBackgroundSync.ts        # Stub no-op: la sync in background è gestita dal server
├── lib/
│   ├── api.ts                      # Unico gateway HTTP del client: cookie (credentials: 'include'), parsing errori, invio opzionale di X-CSRF-Token (non attivo lato server)
│   ├── constants.ts                # HERO_PRESET_IDS, DEFAULT_PRESET_IDS, opzioni ordinamento/generi/lingue, chiavi storage
│   ├── catalogKind.ts              # Calcolo mediaSet/anime e conformità ai selettori di tipo
│   ├── catalogPresentation.ts      # Adapter catalogoVoceToCard() e mappe tipi/fonti UI
│   ├── libraryCanonical.ts         # Chiave canonica anti-collisione (imdb / tmdb:movie|tv / kitsu) per deduplica libreria
│   ├── shelfPresentation.ts        # Formattazione badge scaffali (Film/Serie/Anime) e lista semi attivatori
│   └── utils.ts                    # cn(), generateId(), mapBackendProfile(), profilesToApiPayload(), countCatalogFilters()
└── types/
    └── index.ts                    # Tipi TS condivisi (Profile, Catalog, CatalogCardData, ModoInfo, CatalogoEsploraVoce, ecc.)
```

### Flusso dati e stato

```mermaid
graph TD
    subgraph UI ["SPA Next.js (frontend/src/)"]
        Home["Home (app/page.tsx)"]
        Login["LoginPage"]
        Dash["DashboardPage"]
        Sett["SettingsPage"]
        Home --> Login
        Home --> Dash
        Home --> Sett

        subgraph Panels ["Pannelli e Modali"]
            ACP["ActiveCatalogsPanel"]
            EXP["ExplorePanel"]
            CRP["CreatorPanel"]
            ULP["UserLibraryPanel"]
            CLP["CatalogLivePreview"]
            MOD["EditCatalog / SyncLibrary / TraktAuth"]
            Dash --> ACP
            Dash --> EXP
            Dash --> CRP
            Dash --> ULP
            Dash --> MOD
            Sett --> CRP
            Sett --> ULP
            Sett --> MOD
            Sett --> CLP
            Dash --> CLP
        end
    end

    subgraph Hooks ["Hooks di Stato"]
        useAuth["useAuth"]
        useProfiles["useProfiles"]
        useModo["useModoCatalogs"]
        usePresets["usePresets"]
        Home --> useAuth
        Home --> useProfiles
        Home --> useModo
        Home --> usePresets
        EXP --> usePresets
    end

    subgraph Gateway ["API Client (lib/api.ts)"]
        apiCall["fetch(..., { credentials: 'include' })"]
    end

    subgraph Backend ["Backend Node.js / Express"]
        BAuth["/api/auth/*"]
        BProf["/api/profilo/*"]
        BConf["/api/configurazione/*"]
        BRic["/api/ricerca"]
    end

    useAuth --> apiCall
    useProfiles --> apiCall
    useModo --> apiCall
    usePresets --> apiCall
    CRP --> apiCall
    ULP --> apiCall
    CLP --> apiCall
    Dash --> apiCall
    Sett --> apiCall

    apiCall --> BAuth
    apiCall --> BProf
    apiCall --> BConf
    apiCall --> BRic
```

---

## 4. Contratto con il backend: superficie di dominio e sessione

### La regola «il client nomina solo il dominio»

Fissata nei ticket 03 e 11 della mappa `confini` ([`frontend/README.md`](../frontend/README.md#L3-L11), [`api.ts`](../frontend/src/lib/api.ts#L1-L13)) e presidiata dal test automatico [`tests/clientDomainGuard.test.js`](../tests/clientDomainGuard.test.js#L10-L98):

- **Nessun file in `frontend/src/` può nominare rotte infrastrutturali** né passare `userId` come parametro di query (`[?&]userId=`).
- **Tutte** le chiamate HTTP passano per [`frontend/src/lib/api.ts`](../frontend/src/lib/api.ts). Verifica statica su `frontend/src/`: nessun altro componente o hook esegue `fetch()` diretti.

| Esempio giusto (superficie di dominio) | Esempio vietato (infrastruttura / IDOR) | Chi usa la rotta di dominio |
|---|---|---|
| `GET /api/profilo` | `GET /api/user/:userId`, `POST /api/check-user` | [`app/page.tsx`](../frontend/src/app/page.tsx#L100), [`api.ts`](../frontend/src/lib/api.ts#L141-L156) |
| `GET /api/profilo/profili`, `POST /api/profilo/profili`, `PATCH\|DELETE .../profili/:profileId`, `POST .../profili/:profileId/attiva` | `GET /api/profilo/modi`, `POST /api/profilo/modi/attiva` (rimosse) | [`useProfileCatalogs.ts`](../frontend/src/hooks/useProfileCatalogs.ts) |
| `GET /api/profilo/cataloghi?profileId=...`, `POST .../cataloghi/{attiva,ordine}` | `GET /api/profilo/cataloghi?modo=...` | [`useProfileCatalogs.ts`](../frontend/src/hooks/useProfileCatalogs.ts) |
| `GET /api/agent/v1/{state,rows,cure,istantanee}`, `POST .../compile`, `POST .../istantanee/:id/attiva` | — | [`useCura.ts`](../frontend/src/hooks/useCura.ts), [`CuraPanel.tsx`](../frontend/src/components/dashboard/CuraPanel.tsx) |
| `GET\|POST /api/profilo/libreria`, `DELETE .../libreria/:id`, `PUT .../libreria/ordine`, `GET\|POST .../libreria/visti` | `GET\|POST\|DELETE /api/profiles/:id/library*` | [`UserLibraryPanel.tsx`](../frontend/src/components/dashboard/UserLibraryPanel.tsx#L51-L175) |
| `GET\|POST /api/profilo/sincronizzazione` | `POST /api/sync/global-queue`, `/api/sync/enrich`, `/api/profiles/:id/sync-vectors`, `/api/profiles/:id/convert-library` | [`useProfiles.ts`](../frontend/src/hooks/useProfiles.ts#L335), [`UserLibraryPanel.tsx`](../frontend/src/components/dashboard/UserLibraryPanel.tsx#L68) |
| `POST /api/profilo/aggiorna` | `POST /api/clear-cache` | [`api.ts`](../frontend/src/lib/api.ts#L161-L162) |
| `POST /api/configurazione` | `POST /api/configure`, `POST /api/stremio-addon-update` | [`app/page.tsx`](../frontend/src/app/page.tsx#L219-L291), [`DashboardPage.tsx`](../frontend/src/components/pages/DashboardPage.tsx#L136), [`SettingsPage.tsx`](../frontend/src/components/pages/SettingsPage.tsx#L87) |
| `POST /api/configurazione/anteprima` | `POST /api/preview-catalog`, `POST /api/tmdb/batch-{details,keywords}` | [`CatalogLivePreview.tsx`](../frontend/src/components/dashboard/CatalogLivePreview.tsx#L38), [`PosterRow.tsx`](../frontend/src/components/shared/PosterRow.tsx#L36), [`CreatorPanel.tsx`](../frontend/src/components/dashboard/CreatorPanel.tsx#L285) |
| `GET /api/configurazione/preset` | `GET /api/presets` | [`usePresets.ts`](../frontend/src/hooks/usePresets.ts#L14) |
| `POST /api/configurazione/verifica`, `POST /api/configurazione/nome` | `POST /api/validate-tmdb-key`, `POST /api/ai/generate-merged-name` | [`api.ts`](../frontend/src/lib/api.ts#L135-L138) |
| `GET /api/ricerca?tipo=titolo\|genere\|keyword\|persona&q=...` | `GET /api/tmdb/search/{multi,genre,keyword,person}` | [`UserLibraryPanel.tsx`](../frontend/src/components/dashboard/UserLibraryPanel.tsx#L367), [`CreatorPanel.tsx`](../frontend/src/components/dashboard/CreatorPanel.tsx#L694-L981) |
| `POST /api/auth/{login,logout,stremio}`, `GET /api/auth/me`, `POST /api/auth/trakt/{code,token}`, `DELETE /api/auth/trakt` | `POST /api/stremio-auth`, `POST /trakt/device/{code,token}` | [`LoginPage.tsx`](../frontend/src/components/pages/LoginPage.tsx#L47), [`useAuth.ts`](../frontend/src/hooks/useAuth.ts#L19-L55), [`TraktAuthModal.tsx`](../frontend/src/components/modals/TraktAuthModal.tsx#L42-L86) |

*Nota*: `api.authGuest()` in [`api.ts`](../frontend/src/lib/api.ts#L105-L106) chiama `POST /api/auth/guest`, ma la rotta non è esposta in [`index.js`](../index.js) né utilizzata in [`LoginPage.tsx`](../frontend/src/components/pages/LoginPage.tsx). Le rotte operatore `/api/admin/*` ([`src/api/admin.js`](../src/api/admin.js)) e le rotte del protocollo Stremio (`/manifest.json`, `/:userHandle/...`) non sono chiamate dal client; l'interfaccia web `/admin` è stata eliminata.

### Tabella completa `frontend/src/lib/api.ts` → Backend

Tutte le 36 funzioni esportate da `api` in [`frontend/src/lib/api.ts:101-198`](../frontend/src/lib/api.ts#L101-L198) con la corrispondente rotta Express:

| Funzione client (`api.ts`) | Rotta chiamante (client) | Rotta backend montata | Handler / Sorgente |
|---|---|---|---|
| `authLogin` ([L103-104](../frontend/src/lib/api.ts#L103)) | `POST /api/auth/login` | `POST /api/auth/login` | [index.js:162](../index.js#L162) → `loginHandler` ([auth/index.js:80](../src/api/auth/index.js#L80)) |
| `authGuest` ([L105-106](../frontend/src/lib/api.ts#L105)) | `POST /api/auth/guest` | **NESSUNA CORRISPONDENZA** | Assente in [`index.js`](../index.js) e `src/api/auth/index.js` (non usata in `frontend/src/`) |
| `authMe` ([L107-111](../frontend/src/lib/api.ts#L107)) | `GET /api/auth/me` | `GET /api/auth/me` | [index.js:163](../index.js#L163) → `meHandler` ([auth/index.js:172](../src/api/auth/index.js#L172)) |
| `authLogout` ([L112](../frontend/src/lib/api.ts#L112)) | `POST /api/auth/logout` | `POST /api/auth/logout` | [index.js:164](../index.js#L164) → `logoutHandler` ([auth/index.js:226](../src/api/auth/index.js#L226)) |
| `stremioAuth` ([L113-114](../frontend/src/lib/api.ts#L113)) | `POST /api/auth/stremio` | `POST /api/auth/stremio` | [index.js:165](../index.js#L165) → `stremioAuthHandler` ([auth/index.js:291](../src/api/auth/index.js#L291)) |
| `traktDeviceCode` ([L115-116](../frontend/src/lib/api.ts#L115)) | `POST /api/auth/trakt/code` | `POST /api/auth/trakt/code` | [index.js:168](../index.js#L168) → `traktCodeHandler` ([auth/index.js:327](../src/api/auth/index.js#L327)) |
| `traktDeviceToken` ([L117-118](../frontend/src/lib/api.ts#L117)) | `POST /api/auth/trakt/token` | `POST /api/auth/trakt/token` | [index.js:169](../index.js#L169) → `traktTokenHandler` ([auth/index.js:358](../src/api/auth/index.js#L358)) |
| `disconnectTrakt` ([L119-120](../frontend/src/lib/api.ts#L119)) | `DELETE /api/auth/trakt` | `DELETE /api/auth/trakt` | [index.js:166](../index.js#L166) → `traktDisconnectHandler` ([auth/index.js:236](../src/api/auth/index.js#L236)) |
| `getPresets` ([L123-124](../frontend/src/lib/api.ts#L123)) | `GET /api/configurazione/preset` | `GET /api/configurazione/preset` | [index.js:174](../index.js#L174) → [configurazione.js:342](../src/api/configurazione.js#L342) |
| `previewCatalog` ([L125-128](../frontend/src/lib/api.ts#L125)) | `POST /api/configurazione/anteprima` | `POST /api/configurazione/anteprima` | [index.js:174](../index.js#L174) → [configurazione.js:46](../src/api/configurazione.js#L46) |
| `configure` ([L129-132](../frontend/src/lib/api.ts#L129)) | `POST /api/configurazione` | `POST /api/configurazione` | [index.js:174](../index.js#L174) → [configurazione.js:27](../src/api/configurazione.js#L27) |
| `stremioAddonUpdate` ([L133-134](../frontend/src/lib/api.ts#L133)) | `POST /api/configurazione` | `POST /api/configurazione` | [index.js:174](../index.js#L174) → [configurazione.js:27](../src/api/configurazione.js#L27) |
| `validateTmdbKey` ([L135-136](../frontend/src/lib/api.ts#L135)) | `POST /api/configurazione/verifica` | `POST /api/configurazione/verifica` | [index.js:174](../index.js#L174) → [configurazione.js:296](../src/api/configurazione.js#L296) |
| `generateMergedName` ([L137-138](../frontend/src/lib/api.ts#L137)) | `POST /api/configurazione/nome` | `POST /api/configurazione/nome` | [index.js:174](../index.js#L174) → [configurazione.js:366](../src/api/configurazione.js#L366) |
| `getProfile` | `GET /api/profilo` | `GET /api/profilo` | [index.js](../index.js) → [profilo.js](../src/api/profilo.js) |
| `getProfili` | `GET /api/profilo/profili` | `GET /api/profilo/profili` | [profilo.js](../src/api/profilo.js) → `elencaProfili` ([anagrafica.js](../src/profile/anagrafica.js)) |
| `creaProfilo` | `POST /api/profilo/profili` | `POST /api/profilo/profili` | [profilo.js](../src/api/profilo.js) → `creaProfilo` ([anagrafica.js](../src/profile/anagrafica.js)) |
| `aggiornaProfilo` | `PATCH /api/profilo/profili/:profileId` | `PATCH /api/profilo/profili/:profileId` | [profilo.js](../src/api/profilo.js) → `rinominaProfilo` / `cambiaTipoProfilo` ([anagrafica.js](../src/profile/anagrafica.js)) |
| `eliminaProfilo` | `DELETE /api/profilo/profili/:profileId` | `DELETE /api/profilo/profili/:profileId` | [profilo.js](../src/api/profilo.js) → `eliminaProfilo` ([anagrafica.js](../src/profile/anagrafica.js)) |
| `attivaProfilo` | `POST /api/profilo/profili/:profileId/attiva` | `POST /api/profilo/profili/:profileId/attiva` | [profilo.js](../src/api/profilo.js) → `attivaProfilo` ([anagrafica.js](../src/profile/anagrafica.js)) |
| `getCataloghi` | `GET /api/profilo/cataloghi?profileId=...` | `GET /api/profilo/cataloghi` | [profilo.js](../src/api/profilo.js) → `elencaEsplora` ([cataloghiEsplora.js](../src/profile/cataloghiEsplora.js)) |
| `attivaCatalogo` | `POST /api/profilo/cataloghi/attiva` (`{ id, attivo, profileId }`) | `POST /api/profilo/cataloghi/attiva` | [profilo.js](../src/api/profilo.js) → `attivaCatalogo` |
| `riordinaCataloghi` | `POST /api/profilo/cataloghi/ordine` (`{ ids, profileId }`) | `POST /api/profilo/cataloghi/ordine` | [profilo.js](../src/api/profilo.js) → `riordinaCataloghi` |
| `agentGetState` | `GET /api/agent/v1/state[?profileId=...]` | `GET /api/agent/v1/state` | [agent/index.js](../src/api/agent/index.js) → `cura.leggiStato` |
| `agentGetRows` | `GET /api/agent/v1/rows[?profileId=...]` | `GET /api/agent/v1/rows` | [agent/index.js](../src/api/agent/index.js) → `cura.leggiRighe` |
| `agentGetCure` | `GET /api/agent/v1/cure[?profileId=...]` | `GET /api/agent/v1/cure` | [agent/index.js](../src/api/agent/index.js) → `cura.leggiCura` |
| `agentGetIstantanee` | `GET /api/agent/v1/istantanee[?profileId=...]` | `GET /api/agent/v1/istantanee` | [agent/index.js](../src/api/agent/index.js) → `cura.elencaIstantanee` |
| `agentCompile` | `POST /api/agent/v1/compile` (`{ profileId }`) | `POST /api/agent/v1/compile` | [agent/index.js](../src/api/agent/index.js) → `cura.compila` |
| `agentAttivaIstantanea` | `POST /api/agent/v1/istantanee/:id/attiva` (`{ profileId }`) | `POST /api/agent/v1/istantanee/:id/attiva` | [agent/index.js](../src/api/agent/index.js) → `cura.tornaAIstantanea` |
| `checkUser` ([L153-154](../frontend/src/lib/api.ts#L153)) | `GET /api/profilo` | `GET /api/profilo` | [index.js:173](../index.js#L173) → [profilo.js:33](../src/api/profilo.js#L33) |
| `getProfileAnalytics` ([L155-156](../frontend/src/lib/api.ts#L155)) | `GET /api/profilo[?profileId=...]` | `GET /api/profilo` | [index.js:173](../index.js#L173) → [profilo.js:33](../src/api/profilo.js#L33) |
| `getSyncStatus` ([L157-158](../frontend/src/lib/api.ts#L157)) | `GET /api/profilo/sincronizzazione?profileId=...` | `GET /api/profilo/sincronizzazione` | [index.js:173](../index.js#L173) → [profilo.js:512](../src/api/profilo.js#L512) |
| `refreshSync` ([L159-160](../frontend/src/lib/api.ts#L159)) | `POST /api/profilo/sincronizzazione` | `POST /api/profilo/sincronizzazione` | [index.js:173](../index.js#L173) → [profilo.js:539](../src/api/profilo.js#L539) |
| `clearCache` ([L161-162](../frontend/src/lib/api.ts#L161)) | `POST /api/profilo/aggiorna` | `POST /api/profilo/aggiorna` | [index.js:173](../index.js#L173) → [profilo.js:585](../src/api/profilo.js#L585) |
| `getLibrary` ([L164-165](../frontend/src/lib/api.ts#L164)) | `GET /api/profilo/libreria` | `GET /api/profilo/libreria` | [index.js:173](../index.js#L173) → [profilo.js:252](../src/api/profilo.js#L252) |
| `addToLibrary` ([L166-170](../frontend/src/lib/api.ts#L166)) | `POST /api/profilo/libreria` | `POST /api/profilo/libreria` | [index.js:173](../index.js#L173) → [profilo.js:289](../src/api/profilo.js#L289) |
| `removeFromLibrary` ([L171-175](../frontend/src/lib/api.ts#L171)) | `DELETE /api/profilo/libreria/:itemId` | `DELETE /api/profilo/libreria/:itemId` | [index.js:173](../index.js#L173) → [profilo.js:370](../src/api/profilo.js#L370) |
| `reorderLibrary` ([L176-181](../frontend/src/lib/api.ts#L176)) | `PUT /api/profilo/libreria/ordine` | `PUT /api/profilo/libreria/ordine` | [index.js:173](../index.js#L173) → [profilo.js:417](../src/api/profilo.js#L417) |
| `getWatchedLibraryPreview` ([L182-183](../frontend/src/lib/api.ts#L182)) | `GET /api/profilo/libreria/visti` | `GET /api/profilo/libreria/visti` | [index.js:173](../index.js#L173) → [profilo.js:458](../src/api/profilo.js#L458) |
| `removeWatchedLibrary` ([L184-185](../frontend/src/lib/api.ts#L184)) | `POST /api/profilo/libreria/visti` | `POST /api/profilo/libreria/visti` | [index.js:173](../index.js#L173) → [profilo.js:485](../src/api/profilo.js#L485) |
| `convertLibrary` ([L186-187](../frontend/src/lib/api.ts#L186)) | `POST /api/profilo/sincronizzazione` | `POST /api/profilo/sincronizzazione` | [index.js:173](../index.js#L173) → [profilo.js:539](../src/api/profilo.js#L539) |
| `searchTmdbKeywords` ([L190-191](../frontend/src/lib/api.ts#L190)) | `GET /api/ricerca?tipo=keyword&q=...` | `GET /api/ricerca` | [index.js:175](../index.js#L175) → [ricerca.js:20](../src/api/ricerca.js#L20) |
| `searchTmdbGenres` ([L192-193](../frontend/src/lib/api.ts#L192)) | `GET /api/ricerca?tipo=genere&q=...` | `GET /api/ricerca` | [index.js:175](../index.js#L175) → [ricerca.js:20](../src/api/ricerca.js#L20) |
| `searchTmdbPeople` ([L194-195](../frontend/src/lib/api.ts#L194)) | `GET /api/ricerca?tipo=persona&q=...` | `GET /api/ricerca` | [index.js:175](../index.js#L175) → [ricerca.js:20](../src/api/ricerca.js#L20) |
| `searchTmdbMulti` ([L196-197](../frontend/src/lib/api.ts#L196)) | `GET /api/ricerca?tipo=titolo&q=...` | `GET /api/ricerca` | [index.js:175](../index.js#L175) → [ricerca.js:20](../src/api/ricerca.js#L20) |

Rotte `/api/*` esposte dal backend ma non chiamate da `api.ts`: `GET /api/auth/trakt` ([index.js:164](../index.js#L164)), `GET /api/cron/warmup` ([index.js:145](../index.js#L145)) e le rotte operatore `src/api/admin.js` ([index.js:180](../index.js#L180)). Il 04/12/2026 sono state rimosse `GET /api/presets` e le rotte legacy di `src/api/tmdb.js`: nessun chiamante, e `tests/legacyRoutes.test.js` ne fissa il `404`.

### Contratto di sessione, errore e CSRF

1. **Cookie JWT `HttpOnly`**: al login (`POST /api/auth/login`), [`loginHandler`](../src/api/auth/index.js#L80-L164) autentica su Stremio, firma un JWT con scadenza `7d` e imposta il cookie `yaca_session` (`httpOnly: true`, `secure: true`, `sameSite: 'none'` per supportare contesti iframe/Stremio Web, [`src/api/auth/index.js`](../src/api/auth/index.js#L35-L45)). Tutte le chiamate in [`api.ts`](../frontend/src/lib/api.ts#L59-L97) inviano `credentials: 'include'`.
2. **Identità lato server**: [`richiedeSessione`](../src/api/middleware/sessione.js#L40-L52) estrae `userId` esclusivamente dal cookie e lo assegna a `req.utenteId`; nessuna rotta di dominio si fida di un `userId` mandato dal client.
3. **Nessun token sensibile in `localStorage`**: [`useAuth.ts`](../frontend/src/hooks/useAuth.ts#L6-L38) non legge né scrive token in `localStorage`. Al reload via `GET /api/auth/me`, `stremioAuth.authKey` resta `''` e `traktToken` assume la sentinella `'connected'` se Trakt è collegato. `localStorage` conserva solo `yaca_user_id`, `yaca_editing_profile_id` e `yaca_my_lists` ([`constants.ts`](../frontend/src/lib/constants.ts#L81-L89)).
4. **Forma unica dell'errore**: le rotte di dominio rispondono con `{ error: { code, message } }` ([`sessione.js`](../src/api/middleware/sessione.js#L55-L62)). [`handleResponse`](../frontend/src/lib/api.ts#L23-L52) estrae `errData.error.message` e imposta `error.code` e `error.status` sull'eccezione (mantenendo fallback se arriva `{ error: string }`, come da [`src/api/configure/index.js`](../src/api/configure/index.js#L178-L182)).

> [!IMPORTANT]
> **Stato reale del CSRF**: [`frontend/src/lib/api.ts`](../frontend/src/lib/api.ts#L17-L21) legge un eventuale cookie `yaca_csrf` e inietta `X-CSRF-Token` nelle richieste `POST`, `PUT` e `DELETE`. Lato backend attuale ([`index.js`](../index.js), [`src/api/auth/index.js`](../src/api/auth/index.js), [`src/api/middleware/sessione.js`](../src/api/middleware/sessione.js)), il server **non emette** il cookie `yaca_csrf` né **valida** `X-CSRF-Token`: la protezione contro accessi cross-user si basa sulla sessione `yaca_session` letta via `cookieParser()` e sul rate limiting (`authLimiter`: 20 req/15 min; `domainLimiter`: 120 req/min in [`index.js`](../index.js#L153-L175)).

---

## 5. Profili-persona, Cura (`/api/agent/v1`), cursori, creator e contratti UI

### Profili-persona e tipi

[`DashboardPage.tsx`](../frontend/src/components/pages/DashboardPage.tsx) e [`useProfileCatalogs.ts`](../frontend/src/hooks/useProfileCatalogs.ts) gestiscono i **profili come persone** tramite `/api/profilo/profili*` e `/api/profilo/cataloghi*`:

- Ogni profilo ha `id`, `name` (in scrittura il body accetta `nome`), `emoji`, `tipo: 'generale' | 'anime' | 'bambini'`, `sliders`, `settings` e `attivo`.
- **Operazioni dalla UI**:
  - **Crea** (`POST /api/profilo/profili`): dialog con nome, emoji (selettore rapido o testo libero) e tipo.
  - **Modifica** (`PATCH /api/profilo/profili/:profileId`): rinomina, cambia emoji o cambia `tipo`. Se cambia `tipo`, il dialog mostra un avviso esplicito: le istantanee curate del profilo vengono eliminate, mentre le istruzioni di cura restano.
  - **Elimina** (`DELETE /api/profilo/profili/:profileId`): disabilitato sull'ultimo profilo rimasto; eliminando il profilo attivo la selezione passa al primo rimasto.
  - **Attiva** (`POST /api/profilo/profili/:profileId/attiva`): rende il profilo quello servito da Stremio.
- I cataloghi attivi e di Esplora sono interrogati per profilo (`?profileId=`), con aggiornamenti ottimistici locali e ricarica silenziosa (`fetchCataloghi(profileId, { silenzioso: true })`).

### Pannello Cura & Istantanee (`/api/agent/v1`)

[`useCura.ts`](../frontend/src/hooks/useCura.ts) e [`CuraPanel.tsx`](../frontend/src/components/dashboard/CuraPanel.tsx) integrano le rotte di `/api/agent/v1` autenticandosi con lo stesso cookie di sessione `yaca_session` (`richiedeSessione` accetta sia cookie che Bearer):

- La scheda **Cura** nella barra interna del profilo compare **solo se `GET /api/agent/v1/state` risponde OK**. Se `AGENT_API` è spento e le rotte rispondono `404`, la scheda si nasconde silenziosamente senza errori in pagina.
- Mostra: stato compatto (`versione` cura, numero operazioni, ultima compilazione con esito e durata, badge `+N segnali nuovi` se `segnaliDopo > 0`), elenco delle righe dell'istantanea viva (`GET /api/agent/v1/rows`, espandibile sui primi 20 titoli), istruzioni di cura (`GET /api/agent/v1/cure`), e storico istantanee (`GET /api/agent/v1/istantanee`, con badge `Viva`/`OK`/`Errore`).
- Azioni disponibili: **«Compila cura»** (`POST /api/agent/v1/compile`), **«Aggiorna»**, e **«Ripristina»** (`POST /api/agent/v1/istantanee/:id/attiva`) sulle istantanee `ok` non vive.

### Le cinque modalità dell'account (storico)

> **Superata il 23/12/2026** dal ticket 02 della mappa `cura-e-api` e dalla migrazione frontend del 23/12/2026: le cinque modalità (`generale`, `film`, `serie`, `anime`, `bambini`), le rotte `/api/profilo/modi*`, `useModoCatalogs.ts` e il parametro `?modo=` sono stati rimossi sia dal backend sia dal frontend. Il modello in vigore è §«Profili-persona e tipi» qui sopra e [PROFILE_AND_IDENTITY.md](PROFILE_AND_IDENTITY.md).

### Cursori di raccomandazione (`tonalita` e `notorieta`)

Sia [`DashboardPage.tsx`](../frontend/src/components/pages/DashboardPage.tsx#L98-L146) (nella sezione modalità e nella tab `gusti`) sia [`SettingsPage.tsx`](../frontend/src/components/pages/SettingsPage.tsx#L75-L97) espongono due cursori a livello di account (`tonalita` da cupa/tesa a leggera/cozy e `notorieta` da nicchia/cult a mainstream, range `-1..+1`, passo `0.1`). Nella tab `gusti`, [`CatalogLivePreview.tsx`](../frontend/src/components/dashboard/CatalogLivePreview.tsx) interroga `POST /api/configurazione/anteprima` quantizzando i valori a `0.1` e mostrando fino a 20 card con il badge `% Match`.

### Creator, anteprima e locandine

- **Costruttore cataloghi** ([`CreatorPanel.tsx`](../frontend/src/components/dashboard/CreatorPanel.tsx)): supporta le strategie `ai` (*Scrivi in sintassi*, con `LEGENDA` cliccabile a `:22-39` e parsing deterministico lato server su `POST /api/configurazione/anteprima`), `discovery`, `similar` e `manual_list` (con ricerca TMDB via [`AutocompleteSearch.tsx`](../frontend/src/components/shared/AutocompleteSearch.tsx) su `/api/ricerca?tipo=titolo`). Al salvataggio (`handleSave`, `:431-497`), le liste manuali restano `queries`, mentre gli altri blocchi vengono serializzati in `testo` (una riga per blocco tramite `testoDaBlocco`, `:369-395`).
- **Esplora** ([`ExplorePanel.tsx`](../frontend/src/components/dashboard/ExplorePanel.tsx#L11-L65)): costruisce pillole dinamiche (`Raccomandazioni`, `Le mie creazioni`, `Tutti`, le 19 categorie `ESPLORA_CATEGORIES` e la separazione `Film anime` / `Serie anime`) normalizzando case e spazi con `cleanCategory()`, e rende i cataloghi con lo stesso componente [`CatalogItem.tsx`](../frontend/src/components/shared/CatalogItem.tsx) usato in `ActiveCatalogsPanel` tramite [`catalogoVoceToCard`](../frontend/src/lib/catalogPresentation.ts#L34-L65).
- **Contratto locandine e touch** (decisioni D2-D4 e D8 di `.scratch/frontend-verifica/map.md`):
  - Nessun velo cliccabile o titolo sovrapposto sopra l'immagine: [`PosterCard.tsx`](../frontend/src/components/shared/PosterCard.tsx#L52-L112) espone `titlePlacement: 'none' | 'below'` (`none` in [`PosterRow.tsx`](../frontend/src/components/shared/PosterRow.tsx) e [`CatalogLivePreview.tsx`](../frontend/src/components/dashboard/CatalogLivePreview.tsx) perché i poster ERDB portano già titolo e badge; `below` in [`UserLibraryPanel.tsx`](../frontend/src/components/dashboard/UserLibraryPanel.tsx), [`AutocompleteSearch.tsx`](../frontend/src/components/shared/AutocompleteSearch.tsx) e liste manuali del `CreatorPanel`).
  - Il tap sulla locandina è inerte fuori dalla modalità selezione; le azioni esplicite stanno nello slot `actions` in alto a destra (`44×44 px`), aprendo [`ActionSheet`](../frontend/src/components/ui/action-sheet.tsx) su `Dialog` in libreria.
  - Il drag HTML5 (`draggable`) è abilitato solo con mouse tramite [`useFinePointer()`](../frontend/src/hooks/useFinePointer.ts) in [`CatalogItem.tsx`](../frontend/src/components/shared/CatalogItem.tsx#L99) e [`UserLibraryPanel.tsx`](../frontend/src/components/dashboard/UserLibraryPanel.tsx#L408); su touch il riordino passa dalle frecce su/giù (`CatalogItem`) o dalla modalità «Ordina» con frecce ←/→ (`UserLibraryPanel`).
- **Libreria utente** ([`UserLibraryPanel.tsx`](../frontend/src/components/dashboard/UserLibraryPanel.tsx)): deduplica difensiva tramite [`getCanonicalLibraryKey`](../frontend/src/lib/libraryCanonical.ts#L10-L39), ordine personalizzato persistito via `PUT /api/profilo/libreria/ordine` (`raw_ui_state.libraryOrder`), e rimozione dei titoli visti in due passi (`GET /api/profilo/libreria/visti` per il conteggio di anteprima con conferma esplicita, poi `POST /api/profilo/libreria/visti`).

---

## 6. Scrittura della configurazione, debouncing e sincronizzazione Stremio

Nel client convivono due flussi di salvataggio e propagazione verso Stremio:

1. **Auto-save della configurazione profili** ([`app/page.tsx`](../frontend/src/app/page.tsx#L211-L265)): ogni variazione di `profiles`, `activeProfileId`, `traktToken` o `traktRefreshToken` (dopo il caricamento iniziale e in presenza di `userId` e `stremioAuth`) programma una chiamata a `api.configure(...)` (`POST /api/configurazione`) con **debounce di 500 ms** (`configureTimerRef`). Il pulsante **«Installa in Stremio»** in [`SettingsPage.tsx`](../frontend/src/components/pages/SettingsPage.tsx#L114-L153) invoca `onFlushConfig()` (`flushConfigure`, [`app/page.tsx`](../frontend/src/app/page.tsx#L237-L243)) per svuotare subito l'eventuale timer pendente prima di costruire l'URL `stremio://.../manifest.json`.
2. **Aggiornamento debounced dell'addon su Stremio** ([`app/page.tsx`](../frontend/src/app/page.tsx#L267-L308)): è ancora presente l'effetto che ritarda la chiamata `api.stremioAddonUpdate(stremioAuth.authKey, manifestUrl)` (`POST /api/configurazione`):
   - **Delay base**: `20.000 ms` (**20 s**).
   - **Accumulo**: ogni ulteriore cambio prima dello scadere del timer annulla il timer precedente e incrementa il ritardo di `1.000 ms` (`20s + 1s × N`). Al completamento, il contatore torna a `0` e il delay a `20 s`.

> [!IMPORTANT]
> **Due note verificate sul codice (differenze rispetto ai vecchi ticket)**:
> 1. **Quando scatta il debounce di 20 s**: l'effetto in [`app/page.tsx`](../frontend/src/app/page.tsx#L273) esce subito se `!stremioAuth?.authKey`. Quando la sessione è ripristinata dal cookie al reload (`GET /api/auth/me`), [`useAuth.ts`](../frontend/src/hooks/useAuth.ts#L22-L25) lascia `authKey: ''` per non esporre la chiave al browser; in quel caso l'effetto client di 20 s non si attiva, ma il server esegue comunque l'aggiornamento verso Stremio (`updateStremioAddonCollection`) dentro [`src/api/configure/index.js`](../src/api/configure/index.js#L157-L162) quando `manifestChanged` è vero, e in modo immediato (fire-and-forget) su `/api/profilo/modi/attiva` e `/api/profilo/cataloghi/{attiva,ordine}` tramite `propagaAStremio` ([`src/api/profilo.js`](../src/api/profilo.js#L155-L167)).
> 2. **Scrittore separato per i cursori**: a differenza di quanto previsto dal ticket 12 di `frontend-verifica` (`onValueCommit` verso l'unico scrittore in `page.tsx`), i due slider `tonalita` e `notorieta` in [`DashboardPage.tsx`](../frontend/src/components/pages/DashboardPage.tsx#L129-L146) e [`SettingsPage.tsx`](../frontend/src/components/pages/SettingsPage.tsx#L80-L97) chiamano direttamente `api.configure({ sliders })` su `onValueChange` con un proprio debounce locale di **500 ms**.

---

## 7. Degrado: cosa vede l'utente se qualcosa non risponde o non è pronto

| Situazione | Comportamento reale nel codice | Cosa vede l'utente |
|---|---|---|
| **Bootstrap sessione/profilo in corso** | [`app/page.tsx`](../frontend/src/app/page.tsx#L499-L508) controlla `!isLoaded \|\| !authLoaded \|\| !configDecoded \|\| isInitializing` | `<Header />` e [`<DashboardSkeleton />`](../frontend/src/components/dashboard/DashboardSkeleton.tsx) |
| **Cataloghi ancora in arrivo («non ancora» ≠ «zero cataloghi»)** | Commit `6d71ac43` (29/11/2026): [`useModoCatalogs.ts`](../frontend/src/hooks/useModoCatalogs.ts#L29-L37) imposta `cataloghiLoading = true` sui caricamenti non silenziosi; [`ActiveCatalogsPanel.tsx`](../frontend/src/components/dashboard/ActiveCatalogsPanel.tsx#L87-L92) e [`ExplorePanel.tsx`](../frontend/src/components/dashboard/ExplorePanel.tsx#L327-L330) ricevono `loading`; lato server [`src/api/profilo.js`](../src/api/profilo.js#L65-L73) non attende il grafo se gli scaffali non sono in cache | In *Cataloghi Attivi*: **3 righe skeleton animate** al posto di *«Nessun catalogo attivo nella modalità selezionata»*. In *Esplora*: spinner `Loader2` se la lista filtrata è ancora vuota. Sui refresh silenziosi post-toggle/riordino la lista ottimistica resta visibile |
| **Sessione assente o scaduta (`/api/auth/me` 401 o errore)** | [`api.ts`](../frontend/src/lib/api.ts#L108-L111) ritorna `{ authenticated: false }`; [`app/page.tsx`](../frontend/src/app/page.tsx#L116-L122) ripiega su `createDefaultProfiles()` | Schermata [`LoginPage`](../frontend/src/components/pages/LoginPage.tsx) (`!isLoggedIn`) |
| **Backend non risponde su `GET /api/profilo` o `GET /api/configurazione/preset`** | [`app/page.tsx`](../frontend/src/app/page.tsx#L159-L166) fa fallback a `createDefaultProfiles()`; [`usePresets.ts`](../frontend/src/hooks/usePresets.ts#L19) imposta `error` locale e `presets = []` | La dashboard si apre con profilo locale di default (`Generale`); in *Esplora* mancano le pillole di categoria preset ma restano i gruppi restituiti dall'API |
| **Errore su `/api/profilo/profili` o `/api/profilo/cataloghi`** | [`useProfileCatalogs.ts`](../frontend/src/hooks/useProfileCatalogs.ts) logga `console.warn` / rilancia l'errore alle modali CRUD; su errore in mutazione cataloghi ricarica dal server | Le modali Crea/Modifica/Elimina mostrano il messaggio di errore del dominio; i toggle/riordini eseguono rollback |
| **`AGENT_API` spento (`404` su `/api/agent/v1/*`)** | [`useCura.ts`](../frontend/src/hooks/useCura.ts) imposta `available = false` e azzera `error` quando `err.status === 404` | La scheda **Cura** non viene mostrata; nessun errore o warning in pagina, il resto della dashboard funziona normalmente |
| **Errore su `PUT /api/profilo/libreria/ordine`** | [`UserLibraryPanel.tsx`](../frontend/src/components/dashboard/UserLibraryPanel.tsx#L176-L188) ripristina `items`, `libraryOrder` e `profile.raw_ui_state.libraryOrder` precedenti | La griglia libreria torna all'ordine precedente il drag/spostamento |
| **Errore anteprima (`POST /api/configurazione/anteprima`)** | [`PosterRow.tsx`](../frontend/src/components/shared/PosterRow.tsx#L38-L45); [`CatalogLivePreview.tsx`](../frontend/src/components/dashboard/CatalogLivePreview.tsx#L53-L60) (ignora `AbortError`) | In `PosterRow`: box *«Nessun titolo disponibile in anteprima al momento»*. In `CatalogLivePreview`: *«Impossibile caricare la preview»* |
| **Poster mancante o 404/URL rotto** | [`PosterImage.tsx`](../frontend/src/components/shared/PosterImage.tsx#L33-L45) lega l'errore a `failedSrc === src` | Box placeholder con icona `ImageOff` (e titolo se `showFallbackTitle` è true); ritenta automaticamente se `src` cambia |
| **Salvataggio configurazione o sync Stremio fallito** | Auto-save ([`app/page.tsx`](../frontend/src/app/page.tsx#L229-L231)) e slider loggano in `console.warn`; delayed Stremio update (`:297-300`) azzera `addonUpdateTimerRef` per riprovare al prossimo cambio; [`SettingsPage.tsx`](../frontend/src/components/pages/SettingsPage.tsx#L140-L152) mostra banner errore su fallimento flush/rete e ignora errori silenziosi del push automatico | Nessun banner bloccante per l'auto-save in background; in *Impostazioni* restano visibili il box *«Addon già configurato»* / *«Configurazione installata»* con i pulsanti **Copia link** e **Installa su Stremio** (`stremio://...`) per forzare il push manuale |
| **`frontend/out/index.html` assente o volume vuoto** | [`index.js`](../index.js#L201-L210) verifica `fs.existsSync(frontendIndexPath)` | Pagina HTML `404` pulita; l'addon Stremio (`/manifest.json`, `/catalog/*`) e le API `/api/*` continuano a funzionare |
