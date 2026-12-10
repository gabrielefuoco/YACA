# Report: Interruttore per profilo «Solo contenuti in italiano»

## Punto di iniezione del filtro

- `src/ricerca/registry.js:143-154` (dentro `duckDbSourceEntry.serveCatalog(ctx)`, Scenario 2 — SQL diretto da preset/where, subito prima di `getDuckDbCatalogFromPreset`).
- Quando `isPresetCatalog` è vero (`ctx.baseId.startsWith('preset_') || String(ctx.effectiveMeta?.id || '').startsWith('preset_')`) e `ctx.activeProfileSettings?.onlyIta` è attivo, viene clonato `presetToRun` aggiungendo `F.onlyIta()` (`"ita" IS NOT FALSE`) in `presetToRun.where` prima della compilazione in `compileQuery` (`LIMIT ? OFFSET ?`).

## Campo del profilo

- Nome campo: `profiles[].settings.onlyIta` (booleano, default `false`).
- Dichiarato nello schema Mongoose `src/models/AddonConfig.js:105` (`onlyIta: { type: Boolean, default: false }`).
- Normalizzato e propagato in:
  - `src/api/configure/profileProcessor.js:17,58`
  - `src/profile/door.js:31` (`defaultGlobalProfile`)
  - `src/profile/context.js:95-97,124` (`contestoDi`)
  - `src/stremio/catalogHandler.js:60,65`
  - `src/catalog/catalogDefinition.js:129` e `src/cache/index.js:217` (chiave cache separata solo quando `onlyIta` è `true`; identica quando è `false`)
  - `frontend/src/types/index.ts`, `frontend/src/hooks/useProfiles.ts`, `frontend/src/app/page.tsx`, `frontend/src/lib/utils.ts`

## Cosa mostra la UI

- In `frontend/src/components/pages/DashboardPage.tsx:383-428`, sotto «Cursori Raccomandazione» nel pannello della modalità/profilo:
  - Checkbox **«Solo contenuti in italiano»** (`#only-ita-toggle`).
  - Spiegazione su una riga: *«Filtra i cataloghi sui titoli disponibili in italiano; vale per i cataloghi, non per le righe suggerite.»*
  - Nota richiudibile (`<details>`) con avviso sui cataloghi che scendono sotto i 20 titoli con il filtro attivo:
    - **K-drama: romantici** — 9 su 222
    - **Bollywood & cinema indiano** — 12 su 604
    - **Docuserie** (es. true crime) — 0-1 su 64
    - **Nordic noir** — 28 su 112 (vicino alla soglia)
  - Nota esplicita di esclusione per righe suggerite (Hero), watchlist, ricerca e anime simulcast.

## Cosa NON viene filtrato e perché

- **Hero** (`hybridSourceEntry`), **watchlist** (`watchlistSourceEntry`), **ricerca** (`ctx.search` in `duckDbSourceEntry` / `aiDiscoverySourceEntry`), **anime simulcast** (`airingStateSourceEntry`) e **cataloghi custom** (`!isPresetCatalog`) non vengono filtrati: non passano dal ramo preset parquet e richiederebbero lo snapshot runtime `ita_annotations.jsonl` (assente su questa macchina).

## Test eseguiti e risultati

1. `npx jest tests/profileOnlyIta.test.js` — **PASS** (7/7 test verdi):
   - Switch ON su preset → `compileQuery` produce `"ita" IS NOT FALSE` prima di `LIMIT ? OFFSET ?` e include `ita=true` e `ita=NULL` escludendo `ita=false`.
   - Switch OFF su preset → nessuna clausola `"ita"`.
   - Hero, watchlist, simulcast e cataloghi custom non vengono filtrati con `onlyIta: true`.
   - Default `false` e persistenza su `AddonConfig`, `processProfiles`, `contestoDi`.
   - Cache key separata con `onlyIta: true`, identica con `onlyIta: false`.
   - `catalogHandler` propaga `profile.settings.onlyIta` fino a `compileQuery`.
   - `buildManifestFingerprint` e `buildManifest` invariati con `onlyIta: false`.
2. `npx jest tests/preset tests/catalog tests/cataloghi tests/configurazione tests/modi tests/modiWiring tests/profiles tests/profileOnlyIta.test.js`:
   - **22 suite verdi, 267 test verdi** (inclusi tutti i test di `validateCatalogDefinition` sui 254 preset).
   - **2 suite / 4 test falliti pre-esistenti** (`tests/modi.test.js` e `tests/modiWiring.test.js` sul confronto con `tests/fixtures/modi_senza_modo_baseline.json`): `buildManifestFingerprint(baseline.config)` restituisce `23cba58c...` invece di `8e340cf3...` già prima delle modifiche di questo task a causa di modifiche non committate presenti nel working tree su `src/catalog/presets.js` / `src/catalog/presets/` e `tests/fixtures/modi_senza_modo_baseline.json`.
3. `cd frontend; ./node_modules/.bin/tsc --noEmit` — **PASS** (uscita 0, nessun errore TypeScript).

## Cose che avrei voluto cambiare ma non ho toccato (e perché)

- **`F.onlyIta()` in `src/indice/filters.js`**: come documentato in `.scratch/media-ita/spec.md`, per i cataloghi in lingua originale italiana (es. *Cinema italiano*, *Commedie italiane*) un filtro solo su `"ita" IS NOT FALSE` taglia i film italiani non presenti nell'indice dei doppiaggi; servirebbe `("ita" IS NOT FALSE OR "original_language" = 'it')`. Non toccato perché `src/indice/filters.js` è tra i file vietati dai vincoli del task e il brief richiede esplicitamente di riusare `F.onlyIta()` così com'è.
- **`src/indice/duckDbProvider.js` (`getDuckDbCatalogFromPreset`)**: sarebbe stato naturale aggiungere un'opzione `onlyIta` accanto a `kidsMode` in `applyKidsModeToPreset`; non toccato perché `src/indice/duckDbProvider.js` è tra i file vietati e perché `tests/presetPagination.test.js` asserisce il quarto argomento esatto `{ kidsMode: false }`.
- **`tests/fixtures/modi_senza_modo_baseline.json`**: non toccato per vincolo esplicito di non aggiornare la baseline.
