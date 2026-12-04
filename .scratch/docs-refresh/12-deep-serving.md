# Giro 2 — `deep-serving`

Leggi [`GIRO2-COMMON.md`](GIRO2-COMMON.md) (e `COMMON.md`). Regola unica: **nessuna frase senza prova**.
Questo giro aggiunge, non riscrive.

## Documenti che possiedi

- `docs/STREMIO_INTERNALS.md`
- `docs/CATALOG_LOGIC.md`
- `docs/PRESETS.md`
- `docs/PRESETS_DATE.md`
- `docs/EPISODE_BADGES.md`
- `docs/KITSU_MAPPING.md`
- `docs/INTEGRATIONS.md`
- `docs/FRONTEND.md`

Non toccare `INDEX.md` (lo aggiorna il master), né documenti di altri.

## Cosa manca, secondo me — verificalo, non fidarti

**`STREMIO_INTERNALS.md`** — `src/stremio/`, `src/api/stremio.js`, `index.js`
- **Tabella delle rotte HTTP** che l'addon espone davvero: metodo, path, cosa restituisce, codice di
  errore. Verificale una per una con `grep -n` sulle definizioni delle rotte. Le rotte devono essere quelle
  montate **oggi**; se una è legacy ma ancora raggiungibile, va detto che è raggiungibile.
- Il manifest: elenco esatto dei campi che cambiano per profilo, e le **costanti** con la loro riga.
- La grammatica degli id tipizzati come **specifica**: produzioni, esempi validi, esempi non validi,
  e la funzione che normalizza (`normalizeContentId`, `getBaseId`) con `file:riga`.

**`CATALOG_LOGIC.md`** — `src/stremio/catalogHandler.js`, `src/cache/`
- La pipeline come **tabella di fasi** con il file di ciascuna e il punto in cui scatta la cache.
- Le chiavi di cache: per ogni namespace, quali campi entrano nella chiave e il TTL. Da `src/cache/`.
- Il comportamento con `skip`/`skipExtra`: chi li applica, in che ordine rispetto ai filtri.

**`PRESETS.md`** — `src/catalog/presets.js`, `src/catalog/presets/`
- La **forma di un preset**: campi ammessi, quali sono obbligatori, quali sono validati e da quale
  funzione. Oggi il documento conta i preset; chi ne scrive uno nuovo ha bisogno dello schema.
- L'inventario per **famiglia** (i 6 file) con il numero di preset di ciascuna: misuralo ora con un
  comando e riportalo.

**`EPISODE_BADGES.md`** — `src/stremio/badges.js`, `src/anime/airing.js`
- La tabella di precedenza dei badge: dato un titolo con più condizioni, quale badge vince. È la cosa che
  il documento deve togliere di dubbio, con le righe che la decidono.

**`KITSU_MAPPING.md`** — `src/anime/mapping.js`, `services/anime-source/src/mappingIndex.js`
- Lo schema del file di mapping: campi, valori ammessi di `statoAnime`, chi scrive e chi legge.
- Le regole anti-collisione come elenco numerato, ognuna con la riga che la implementa.

**`INTEGRATIONS.md`** — `src/clients/trakt.js`, `src/library/traktFetchers.js`
- Il flusso device code come **macchina a stati**: rotte, cosa si salva e dove (collezione, campo), cosa
  succede se il refresh fallisce, e i timeout reali.

**`FRONTEND.md`** — `frontend/src/`
- La tabella **rotta del client → rotta del backend**: ogni chiamata di `frontend/src/lib/api.ts` con la
  rotta backend corrispondente. Le chiamate **senza corrispondenza** vanno marcate come tali (il giro 1 ne
  ha trovata una: `/api/auth/guest`). Questa tabella è la cosa più utile che il documento può avere.

## Fonti per il *perché*

`.scratch/nuvio-native/`, `.scratch/netflix-microgeneri/`, `.scratch/qc-cataloghi/`,
`.scratch/media-ita/`, `.scratch/confini/issues/` (11, 17, 23, 24, 32, 33, 35, 46, 47, 52, 56, 61),
`.scratch/frontend-verifica/`, `.scratch/frontend-responsive/`.

## Report

```
REPORT: <n. fatti aggiunti per documento + cosa hai rifiutato perché non provabile>
DOCS: <file>
REGISTRO: .scratch/docs-refresh/aggiunte-deep-serving.md — <n> righe
STALE_TROVATI: <elenco breve>
VERIFICA: <git status --porcelain: solo i tuoi .md + il registro? sì/no>
```
