# Audit Duplicazioni JS (`src/**`, `services/**`)

Audit in sola lettura eseguito il 2026-11-29 su `src/**` e `services/**` (esclusi gli script Python di `services/graph`).
Trovate **20** duplicazioni reali (ordinate per rischio di divergenza/bug), per un totale stimato di **~553 righe risparmiabili**.

---

## 1. [Shape 4] Costanti TTL TMDB & cache ridefinite e divergenti (RISCHIO CRITICO)
- **Dove**:
  - `src/config.js:23-32` (`CACHE_TTL_MS = 14d`, `SERIES_META_CACHE_TTL_MS = 6h`, `SERIES_META_SWR_MS = 30m`, `RECOMMENDATIONS_CACHE_TTL_MS = 7d`; NON esporta `MOVIE_DETAILS_TTL_MS`, `SERIES_ONGOING_TTL_MS`, `SERIES_FINISHED_TTL_MS`)
  - `src/clients/tmdbBudget.js:18-24,40-61` (`MOVIE_DETAILS_TTL_MS = 30d`, `SERIES_ONGOING_TTL_MS = 7d`, `SERIES_FINISHED_TTL_MS = 60d`, fallback `SERIES_META_CACHE_TTL_MS = 24h`, `SERIES_META_SWR_MS = 12h`)
  - `src/clients/tmdb.js:8-13,88,771,819-826` (importa `MOVIE_DETAILS_TTL_MS`, `SERIES_FINISHED_TTL_MS`, `SERIES_ONGOING_TTL_MS` da `../config`)
  - `src/cache/index.js:82,131,181,218-220` (`7d`, `14d`, `6h` hardcoded)
  - `src/cache/cacheInstances.js:4-19,31-35` (`14 * ONE_DAY_MS`, `ONE_DAY_MS`, `2 * ONE_HOUR_MS`)
  - `src/stremio/meta.js:389` (`type === 'movie' ? (14 * 24 * 60 * 60 * 1000) : (6 * 60 * 60 * 1000)`)
- **Differenze / Rischio**:
  - `src/clients/tmdb.js:8-13` importa `MOVIE_DETAILS_TTL_MS`, `SERIES_FINISHED_TTL_MS`, `SERIES_ONGOING_TTL_MS` da `src/config.js`, dove **non esistono**: valgono `undefined`. Così `tmdbDetailsCache` (`tmdb.js:771`) riceve `redisTtlMs: undefined` e `tmdbDetailsCache.set(cacheKey, data, ttl)` (`tmdb.js:819-826`) passa `ttl = undefined`, degradando silenziosamente al default di `CacheManager` invece di 30d/60d/7d.
  - `src/clients/tmdbBudget.js:49-51` dichiara `EPISODES_RAM` come "24 ore" e `EPISODES_SWR` come "12 ore", ma `require('../config')` li sovrascrive silenziosamente a `6h` e `30m`.
- **Sopravvissuto**: `src/config.js` come unica fonte di verità per tutti i TTL (`CACHE_TTL_MS`, `MOVIE_DETAILS_TTL_MS`, `SERIES_ONGOING_TTL_MS`, `SERIES_FINISHED_TTL_MS`, `SERIES_META_CACHE_TTL_MS`, `SERIES_META_SWR_MS`, `RECOMMENDATIONS_CACHE_TTL_MS`); `tmdbBudget.js`, `tmdb.js`, `cache/index.js`, `cacheInstances.js` e `meta.js` importano da lì.
- **Righe risparmiate**: ~24.

---

## 2. [Shape 1] Estrazione ID TMDB numerico da `tmdb:` / `tmdb:tv:` / `tmdb:movie:` / `tmdb:<id>:s:e`
- **Dove**:
  - `src/catalog/contentId.js:1-8` (`normalizeContentId`: `parts[parts.length - 1].trim()`)
  - `src/anime/mapping.js:593-597` (`_tmdbIdPuro`: `.replace(/^tmdb:(tv:|movie:)?/i, '').split(':')[0].trim()`)
  - `src/library/ingestion/libraryMediaTypeResolution.js:117,185,237` (stessa regex ripetuta 3 volte nello stesso file)
  - `src/clients/tmdb.js:523,779` (`id.replace('tmdb:', '').trim()`)
  - `src/stremio/meta.js:374` (`id.replace('tmdb:', '')`)
  - `src/profile/ProfileBuilder.js:326,334` (`replace('tmdb:', '')` / `parseInt(rawId.replace(/^tmdb:/, ''), 10)`)
  - `src/ricerca/tier2Search.js:80-86` (`toTmdbId`), `src/ricerca/tier2Enrich.js:114-120` (`tier2TmdbId`), `src/ricerca/risolutori.js:286-290` (`numeroId`), `src/ricerca/compilatore.js:170-174` (`idNumerico`), `src/ricerca/learnedNames.js:284`
  - `src/indice/duckDbProvider.js:189,197`, `src/indice/compiler.js:98`, `src/indice/duckDbStore.js:699-702,913`, `src/indice/index.js:168`, `src/indice/tier1Promotion.js:112-116` (`normalizeId`)
  - `src/stremio/providers/AiDiscoveryProvider.js:79`, `src/stremio/providers/AiringStateProvider.js:60`, `src/stremio/hybridServing.js:154`, `src/profile/ProfileScorer.js:53-55`
- **Differenze / Rischio**:
  - `contentId.js:normalizeContentId` prende l'**ultimo** segmento dopo `:` (`parts[parts.length - 1]`), quindi per `'tmdb:123:1:5'` restituisce `'5'` (il numero di episodio!), mentre `_tmdbIdPuro` toglie `^tmdb:(tv:|movie:)?` e prende `[0]` (`'123'`).
  - `tmdb.js:523,779`, `meta.js:374`, `duckDbProvider.js:189` e i 5 helper di `ricerca/*` rimuovono solo `tmdb:`: falliscono (`NaN` / `null`) davanti a ID tipizzati `tmdb:movie:123` o `tmdb:tv:1396`.
  - `tier1Promotion.js:normalizeId` accetta solo cifre nude e rifiuta `'tmdb:123'`.
- **Sopravvissuto**: `extractNumericTmdbId(raw)` + `extractTmdbIdFromItem(item)` in `src/catalog/contentId.js` (basati sulla logica `_tmdbIdPuro` + `Number.isSafeInteger(n) && n > 0`), lasciando `normalizeContentId` solo ai formati `yaca:signature:...` se ancora necessario.
- **Righe risparmiate**: ~55.

---

## 3. [Shape 2] Risoluzione e normalizzazione media type (`movie` vs `tv`/`series`/`anime`)
- **Dove**:
  - `src/library/ingestion/libraryMediaTypeResolution.js:80-151` (`resolveItemMediaType`: ritorna `'movie' | 'tv' | null`, non indovina mai su `anime`)
  - `src/stremio/providers/WatchlistProvider.js:110-122` (confronta titolo in `movies` vs `tv` e poi forza `tipo = 'series'` se non risolto)
  - `src/anime/identita.js:293-299` (`normalizeTipoAnime`: `'tv' | 'series' | 'anime'` -> `'tv'`)
  - `src/library/seeds.js:21-23` (`toSeedMediaType`: `'tv' | 'series' | 'anime'` -> `'tv'`, resto `'movie'`)
  - `src/indice/tier1Promotion.js:104-109` (`normalizeTipo`: accetta `'movies'|'film'|'tvs'|'tv_series'|'serie'`, lancia errore su `'series'`)
  - `src/indice/tier1LazyPromotion.js:44-48` (`tipoFromMeta`: traduce `'series'` -> `'tv'` per aggirare `normalizeTipo`)
  - `src/ricerca/tier2Search.js:75-77`, `src/catalog/definition.js:40`, `src/catalog/previewContract.js:90`, `src/catalog/registry.js:316,367-368`, `src/catalog/catalogDefinition.js:69`, `src/catalog/catalogSorting.js:140`, `src/stremio/manifest.js:75-82`
- **Differenze / Rischio**:
  - `WatchlistProvider.js:120-122` ripiega su `'series'` quando un titolo `anime` non è risolto, in contrasto diretto con `libraryMediaTypeResolution.js:148-150` (che vieta di indovinare perché 5.933 ID TMDB collidono tra `movies` e `tv`).
  - `toSeedMediaType` e `normalizeTipoAnime` mappano `'anime'` -> `'tv'` anche per film anime se arriva `type === 'anime'`.
  - `tier1Promotion.normalizeTipo` accetta sinonimi non standard (`'tvs'`, `'film'`) ma rifiuta `'series'` (costringendo `tipoFromMeta` ad esistere).
- **Sopravvissuto**: Coppia canonica `toTmdbMediaType(raw)` (`'movie' | 'tv' | null`) e `toStremioMediaType(raw)` (`'movie' | 'series'`) in `src/catalog/contentId.js`, mantenendo `resolveItemMediaType` in `libraryMediaTypeResolution.js` per i lookup DB/mapping.
- **Righe risparmiate**: ~35.

---

## 4. [Shape 1] Parsing ID Stremio/Anime (`_ita_offset`, `kitsu:`, `tt...`, `tmdb:`)
- **Dove**:
  - `src/anime/identita.js:186-204` (`extractAnimeTmdbId`)
  - `src/library/ingestion/LibrarySyncService.js:42-54` (`extractTmdbIdFromItem`)
  - `src/anime/airing.js:540-560,727-731` (`findDocument`, `findAiringStateDocument`)
  - `src/posters/posterResolver.js:29-58`
  - `src/stremio/badges.js:27-60` (`annotationKeyFor`)
  - `src/stremio/meta.js:361,372-381`
  - `src/library/identity.js:45-57,93-110` (`normalizeLibraryId`, `extractLookupKeys`)
  - `src/library/ingestion/libraryIdentityResolution.js:48-116` (`resolveTmdbIdentity`)
- **Differenze / Rischio**:
  - `extractAnimeTmdbId`, `badges.js:28`, `airing.js:542,727`, `meta.js:361` rimuovono `_ita_offset`, mentre `LibrarySyncService.extractTmdbIdFromItem`, `posterResolver.js:29` e `libraryIdentityResolution.js:50` no.
  - `badges.js:49` e `airing.js:730` estraggono Kitsu ID con `.slice('kitsu:'.length).split(':')[0]` (scartando `:S:E`), mentre `libraryMediaTypeResolution.js:107` e `libraryIdentityResolution.js:81` fanno solo `.slice('kitsu:'.length).trim()` (falliscono se c'è `:1:1`) e `meta.js:379` fa `id.split(':')[1]`.
  - `normalizeLibraryId` gestisce spazi (`tmdb: 12477`) e cifre nude; `resolveTmdbIdentity` ritorna `unsupported` su cifre nude.
- **Sopravvissuto**: `extractAnimeTmdbId` (`src/anime/identita.js`) per estrazione TMDB da item Stremio + un `parseStremioId(rawId)` condiviso in `src/catalog/contentId.js` che normalizza `_ita_offset`, `tmdb:[type:]id`, `kitsu:id`, `tt...`.
- **Righe risparmiate**: ~50.

---

## 5. [Shape 7] Parsing colonne JSON di DuckDB (`genres`, `keywords`, `cast`, `directors`, `writers`, `watch_providers_*`)
- **Dove**:
  - `src/indice/duckDbProvider.js:224-232,275-276,304-319` (`parseJsonField` usato in `mapDuckDbRowToMeta`)
  - `src/indice/duckDbProvider.js:413-436` (7 `try { typeof ... === 'string' ? JSON.parse(...) } catch(e){}` inline dentro `getDuckDbMetaDetails`, nello **stesso file**)
  - `src/indice/candidati.js:105-140` (`parseRowData`: stessa sequenza di `try/JSON.parse` inline)
  - `src/indice/compiler.js:104-108` (`JSON.parse(targetRow[0].recommendations)`)
- **Differenze / Rischio**:
  - `getDuckDbMetaDetails` (`duckDbProvider.js:426,432`) chiama `dirs.map(...)` e `wrs.map(...)` **senza** `Array.isArray(...)` (se la colonna JSON contiene `{}` o un numero, lancia TypeError silenziato dal `catch`, azzerando tutta la crew), mentre `mapDuckDbRowToMeta:312` e `candidati.js:120` controllano `Array.isArray`.
  - `getDuckDbMetaDetails:460-462` sovrascrive `rawTMDB.keywords = { results }` per `tv`, divergendo da `mapDuckDbRowToMeta:299` e `candidati.js:163` (`{ results, keywords }`).
- **Sopravvissuto**: `parseJsonField(raw, fallback)` + un helper `parseDuckDbRowFields(row)` in `src/indice/duckDbProvider.js`, riusato anche da `candidati.js` e `compiler.js`.
- **Righe risparmiate**: ~38.

---

## 6. [Shape 2 / Titoli] Risoluzione titolo visualizzato (`IT -> EN -> ORIG`, guardia CJK)
- **Dove**:
  - `src/indice/duckDbProvider.js:222,251-268` (`resolveDisplayTitle(item, isMovie)` usato in `mapDuckDbRowToMeta`)
  - `src/indice/duckDbProvider.js:409` (`getDuckDbMetaDetails` fa `item.title || item.name || item.original_title || item.original_name || 'Unknown'`)
  - `services/tmdb-daemon/tmdbDumpClient.js:52-129` (`resolveIngestTitle`: `isNotLatin`, `hasItalianTranslation`, `extractEnglishTitle`)
- **Differenze / Rischio**:
  - `mapDuckDbRowToMeta` scarta titoli CJK e ripiega su `title_en` / `name_en`; `getDuckDbMetaDetails` ignora sia `CJK_REGEX` sia `title_en`/`name_en`. Un titolo con `title` giapponese mostra il titolo inglese in catalogo e quello giapponese quando l'utente apre la scheda.
- **Sopravvissuto**: `resolveDisplayTitle(item, isMovie)` dentro `src/indice/duckDbProvider.js` chiamato anche da `getDuckDbMetaDetails`.
- **Righe risparmiate**: ~5 (elimina incoerenza visibile tra catalogo e scheda).

---

## 7. [Shape 1 / ERDB] Costruzione ID ERDB (`tmdb:movie:<id>`, `tmdb:tv:<id>`, `kitsu:<id>`, `tt...`)
- **Dove**:
  - `src/stremio/formatters/StremioFormatter.js:102-150` (`getErdbId(item)`)
  - `src/posters/posterDaEvento.js:100-117` (`erdbIdDaEvento({ tipo, id })`)
- **Differenze / Rischio**:
  - `getErdbId` rimuove `_ita_offset`, dà priorità a `kitsu:`, estrae l'ID numerico da `tmdb:123` e accetta `type === 'series'`.
  - `erdbIdDaEvento` accetta solo `tipo` in `Set(['movie', 'tv'])` (lancia su `'series'`), non gestisce `_ita_offset` e non toglie `tmdb:` (se riceve `'tmdb:27205'`, costruisce `'tmdb:movie:tmdb:27205'`).
- **Sopravvissuto**: `erdbIdDaEvento` esteso in `src/posters/posterDaEvento.js` (o helper condiviso `toErdbId`) importato da `StremioFormatter.js`.
- **Righe risparmiate**: ~18.

---

## 8. [Shape 8] Formati di errore API Express divergenti (`{ error: { code, message } }` vs `{ success: false, error }` vs `{ error }`)
- **Dove**:
  - `src/api/middleware/sessione.js:43-48,55-62` (`erroreDominio`: `{ error: { code, message } }`)
  - `src/api/auth/index.js:283,294-319,330-349,364-377,404-424` (10 risposte `{ error: { code, message } }` scritte a mano invece di usare `erroreDominio`)
  - `src/api/auth/index.js:84,93-96,162,241,248,254,274` (`{ success: false, error: '...' }` nello stesso file, spesso con HTTP 200 su errore di login/connessione)
  - `src/api/middleware/errorMiddleware.js:16-21,33-38` (`{ error: message, status, path, timestamp }`)
  - `src/api/tmdb.js:11,27,33,47,54,70,77,97` (4 check `if (!tmdbKey)` ripetuti + `{ error: '...' }`)
  - `src/api/stremio.js:42,54,63,64,79-87,120` (`{ error: '...' }`, HTTP 200 su Trakt 404/409/410)
  - `src/api/admin.js:36,57,60,72,83`, `src/api/configure/index.js:179,182`, `src/api/middleware/adminAuth.js:6,12`, `src/api/middleware/inputSanitizer.js:10,32`, `src/api/staticPosters.js:55`
- **Differenze / Rischio**:
  - In `src/api/auth/index.js`, `traktHealthHandler` risponde `{ success: false, error: 'Non autorizzato.' }` su 401 (`:274`) ma `{ error: { code, message } }` su 500 (`:283`). Qualsiasi client che legge `err.error?.message` o `err.error` riceve `undefined` o `[object Object]` su metà degli endpoint.
- **Sopravvissuto**: `erroreDominio(res, status, code, message)` in `src/api/middleware/sessione.js` per tutte le API di dominio + un middleware `requireTmdbKey` in `src/api/tmdb.js`.
- **Righe risparmiate**: ~75.

---

## 9. [Shape 6] Estrazione anno da `release_date` / `first_air_date`
- **Dove**:
  - `src/clients/tmdb.js:206-210` (`split('-')[0]` + range `${year}-${endYear}` se `Ended`)
  - `src/indice/duckDbProvider.js:332-333,349` e `468-469,481` (`d instanceof Date ? d.toISOString() : String(d)` -> `.substring(0, 4)`, ripetuto 2 volte)
  - `src/stremio/idratazione.js:83-95` (`rawDate instanceof Date ? (!isNaN(rawDate.getTime()) ? ... : '') : String(rawDate).substring(0, 4)`)
  - `src/library/ingestion/LibraryConverterService.js:223` (`(tmdbData?.release_date || tmdbData?.first_air_date || item.year || '').split('-')[0]`)
  - `src/ricerca/tier2Enrich.js:77-81,101` (`detailYear`: valida `/^\d{4}$/`)
  - `src/ricerca/learnedNames.js:297`, `src/catalog/previewContract.js:50`, `src/api/configurazione.js:178-179` (`slice(0, 4)` / `substring(0, 4)`)
  - `services/doppiaggi-source/src/resolver.js:92-98` (`getReleaseYear`), `services/doppiaggi-source/src/match.js:137-138`, `services/anime-source/src/tmdbFallback.js:253`
- **Differenze / Rischio**:
  - `LibraryConverterService.js:223` chiama `.split('-')[0]` su `tmdbData` che può arrivare da DuckDB (`queryRaw`) con `release_date` di tipo `Date` → `TypeError: .split is not a function` o stringa rotta.
  - `duckDbProvider.js:333,469` chiama `d.toISOString()` senza controllare `!isNaN(d.getTime())` (lancia `RangeError` su `Invalid Date`), a differenza di `idratazione.js:87`.
  - Solo `tier2Enrich.detailYear` e `getReleaseYear` validano le 4 cifre.
- **Sopravvissuto**: Helper `extractReleaseYear(rawOrItem)` in `src/infra/helpers.js` (guardia `Date` valida + `/^\d{4}/`) per `src/`, e riuso di `getReleaseYear` in `services/doppiaggi-source`.
- **Righe risparmiate**: ~28.

---

## 10. [Shape 3] Costruzione URL immagini TMDB (`https://image.tmdb.org/t/p/...`) e scelta logo localizzato
- **Dove** (7 file, 15 occorrenze, 4 taglie: `w500`, `w342`, `w780`, `original`):
  - `src/posters/posterResolver.js:3,24,73,83,103,114` (`TMDB_IMAGE_BASE = 'https://image.tmdb.org/t/p/w500'`)
  - `src/library/ingestion/LibraryConverterService.js:203,222` (`TMDB_IMAGE_BASE` per poster, `original` hardcoded per backdrop)
  - `src/clients/tmdb.js:232,233,347,439` (`w500` poster/logo/still, `original` backdrop)
  - `src/clients/trakt.js:364,367` (`w500` poster, `original` backdrop)
  - `src/indice/duckDbProvider.js:272,273,410,411` (`w500` poster, `original` backdrop)
  - `src/stremio/idratazione.js:79,118,120` (`w500` logo, **`w342`** poster, **`w780`** backdrop)
  - `src/stremio/formatters/StremioFormatter.js:247` (`w500` logo)
  - Scelta logo: `src/clients/tmdb.js:344-348` vs `src/stremio/formatters/StremioFormatter.js:239-248` (`logoTmdbDaRaw`) vs `src/stremio/idratazione.js:75-81` (`prioritizeLocalizedImages`)
- **Differenze / Rischio**:
  - `idratazione.js` emette poster `w342` e backdrop `w780`, mentre tutti gli altri emettono `w500` e `original` per lo stesso formato Stremio Meta.
  - La scelta del logo diverge: `tmdb.js:346` prende `logos[0]` senza controllare `file_path` né preferire `'en'`, `StremioFormatter:244` cerca `it` poi primo con `file_path`, `idratazione:76` usa `prioritizeLocalizedImages` (`it -> en -> null -> altri`).
- **Sopravvissuto**: `tmdbImageUrl(path, size = 'w500')` e `pickBestLogoUrl(logos)` in `src/clients/tmdb.js` (basato su `prioritizeLocalizedImages`).
- **Righe risparmiate**: ~22.

---

## 11. [Shape 4] Cache-key builder per hero/recommendations/scaffali & normalizzazione slider/versioni
- **Dove**:
  - `src/cache/index.js:80-126` (`case 'heroes'`) e `129-176` (`case 'recommendations'` — due rami quasi identici nello stesso `switch`)
  - `src/cache/shelfKey.js:48-123` (`buildShelfCacheKey`, `normalizzaOpzioni`, `chiaveCacheScaffali`)
  - `src/pool/index.js:185-210` (`buildSharedHeroCacheKey`)
- **Differenze / Rischio**:
  - `cache/index.js:105-106` e `157-158` convertono `sl.tonalita` / `sl.notorieta` senza arrotondare (`0.1 + 0.2` genera chiavi diverse!), mentre `shelfKey.js:75` arrotonda (`Math.round(v * 100) / 100`) ed esclude chiavi nulle.
  - Dentro `cache/index.js`, i blocchi `heroes` e `recommendations` duplicano 45 righe identiche per `vNorm`, `gSuffix`, `kidsSuffix`, `animeSuffix`, `sliderSuffix`, `shelvesSuffix`.
- **Sopravvissuto**: Estrarre `buildGraphCacheSuffixes` dentro `src/cache/index.js` riutilizzando la normalizzazione opzioni di `src/cache/shelfKey.js`.
- **Righe risparmiate**: ~45.

---

## 12. [Shape 5] Loop di retry (`withRetry` / `fetchWithRetry` / interceptor 429)
- **Dove**:
  - `src/infra/retry.js:134-173` (`withRetry`)
  - `src/infra/axiosClient.js:25-59` (retry su 429 con `Retry-After` o backoff `1000 * 2^(n-1)`)
  - `services/tmdb-daemon/tmdbDumpClient.js:241-289` (`fetchWithRetry`: 429 con jitter ±20% + retry 5s su errori rete/5xx)
  - `services/graph/fetch/fetch-serializd.js:47-69` (`fetchWithRetry`)
  - `services/graph/fetch/fetch-anilist.js:76-95`
  - `services/anime-source/src/animeunity.js:321-349`
- **Differenze / Rischio**:
  - `fetch-serializd.js:56-57` logga `"Attendo 60s"` ma esegue `await sleep(3000)`!
  - `axiosClient.js` legge `Retry-After` ma non ritenta i 5xx/rete; `tmdbDumpClient.js` ritenta 5xx/rete ma ignora `Retry-After`; `retry.js` è l'unico con backoff configurabile e classificazione errori centralizzata.
- **Sopravvissuto**: `withRetry` in `src/infra/retry.js` per `src/` e `services/tmdb-daemon` (conservando gli hook di `Retry-After` e budget).
- **Righe risparmiate**: ~40.

---

## 13. [Shape 2 / Filtri] Estrazione `keywords` e `genres` TMDB (`results` vs `keywords` vs JSON string)
- **Dove**:
  - `src/anime/identita.js:58-111,206-241` (`hasAnimeKeyword`, `hasAnimationGenre`, `extractAnimeGenreIds`)
  - `src/catalog/kidsModeFilters.js:80-107` (`isItemInappropriateForKids`)
  - `src/profile/ProfileScorer.js:41-47` (`getKeywordItems`)
  - `src/stremio/idratazione.js:103-108`
  - `src/indice/candidati.js:91-95`
  - `src/library/ingestion/LibrarySyncService.js:20-40` (`extractGenreIdsFromItem`)
- **Differenze / Rischio**:
  - `kidsModeFilters.js:83,102` splitta stringhe su `[,|]` ma **non** fa `JSON.parse` su array JSON serializzati `"[...]"` (a differenza di `identita.js:71,99`); `LibrarySyncService:24-37` mappa `'Animation'|'Animazione' -> 16`, gli altri fanno `Number(...)` producendo `NaN`.
- **Sopravvissuto**: Helper `extractGenreIds(item)` e `extractKeywordItems(item)` condivisi in `src/infra/helpers.js` (o `src/indice/duckDbProvider.js`).
- **Righe risparmiate**: ~30.

---

## 14. [Shape 5] Wrapper `_conTimeout` (`Promise.race` + `setTimeout` + `clearTimeout`)
- **Dove**:
  - `src/posters/drenaPoster.js:154-160` (`_conTimeout(richiesta, ms, url)`)
  - `src/posters/drenaCodaPoster.js:207-214` (`_conTimeout(promessa, ms, cosa)`)
- **Differenze / Rischio**:
  - `drenaCodaPoster._conTimeout` ha la guardia `if (!(ms > 0)) return promessa;`, mentre `drenaPoster._conTimeout` no (se chiamato direttamente con `0` scatta subito `setTimeout(..., 0)`) e costruisce un errore `guasto('timeout', ...)` invece di `Error`.
- **Sopravvissuto**: `withTimeout(promise, ms, onTimeoutError)` in `src/infra/helpers.js`.
- **Righe risparmiate**: ~10.

---

## 15. [Shape 6] Finestre mobili temporali (`oggi - 2 mesi` film / `oggi - 6 mesi` serie)
- **Dove**:
  - `src/catalog/presets.js:69-75`
  - `src/indice/duckDbProvider.js:54-62` (`q.permissive_recent`)
- **Differenze / Rischio**:
  - Entrambi calcolano `setMonth(getMonth() - 2)` per film e `- 6` per serie in `YYYY-MM-DD`; una modifica a `presets.js` lascia disallineato il floor recente in `duckDbProvider.js`.
- **Sopravvissuto**: Helper `rollingDateMonthsAgo(months)` / costanti finestra in `src/catalog/presets.js` (o `src/config.js`).
- **Righe risparmiate**: ~8.

---

## 16. [Shape 2] Rilevazione flag `isAnime` su definizioni catalogo / filtri
- **Dove**:
  - `src/stremio/catalogHandler.js:145-151` (`catalogMeta?.isAnime || targetCatalog?.isAnime || catalogMeta?.filters?.isAnime || directFilters?.isAnime || directFilters?.filters?.isAnime`)
  - `src/api/configure/validators.js:121` (`sanitized.isAnime || sanitized.filters?.isAnime`)
  - `src/profile/cataloghiEsplora.js:121` (`kind.anime === 'yes' || definizione.isAnime === true || definizione.anime === true`)
- **Differenze / Rischio**:
  - `cataloghiEsplora.js:121` controlla anche `.anime === true` (usato sugli scaffali dinamici V45), mentre `catalogHandler.js` e `validators.js` controllano solo `.isAnime`.
- **Sopravvissuto**: Helper `isAnimeCatalogDef(def, filters)` in `src/catalog/definition.js` o `src/catalog/catalogKind.js`.
- **Righe risparmiate**: ~10.

---

## 17. [Shape 4] Risoluzione directory `/data/tmdb` & TTL 60s degli snapshot
- **Dove**:
  - `src/anime/mapping.js:30-37` (`CACHE_TTL_MS = 60 * 1000`, `mappingDir()`)
  - `src/catalog/itaAnnotations.js:30-39` (`CACHE_TTL_MS = 60 * 1000`, `annotationsDir()`)
  - `src/anime/airing.js:39` (`CACHE_TTL_MS = 60 * 1000`)
  - `src/indice/tier1Promotion.js:95-101` (`defaultDataDir()`)
  - `src/indice/tier2.js:9-13` (`defaultDataDir()`)
  - `services/tmdb-daemon/tmdbDumpStore.js:14-20`
- **Differenze / Rischio**:
  - Tutte replicano la catena `env -> /data/tmdb -> ../../.cache/tmdb` (con override env specifici per `mapping.js` e `itaAnnotations.js`) e il TTL `60 * 1000` (già default in `snapshotDaArtefatto`).
- **Sopravvissuto**: `resolveTmdbDumpDir(overrideEnvVar)` in `src/infra/helpers.js` + uso del default `ttlMs` di `snapshotDaArtefatto`.
- **Righe risparmiate**: ~22.

---

## 18. [Shape 1 / Sessione] Estrazione e verifica cookie JWT `yaca_session`
- **Dove**:
  - `src/api/middleware/sessione.js:23-37` (`COOKIE = 'yaca_session'`, `utenteDallaSessione(req)`)
  - `src/api/auth/index.js:15,173-180` (`meHandler`)
  - `src/api/auth/index.js:264-271` (`traktHealthHandler`)
- **Differenze / Rischio**:
  - Nella stessa cartella, `traktDisconnectHandler` (`auth/index.js:238`) chiama `utenteDallaSessione(req)`, mentre `traktHealthHandler` e `meHandler` duplicano `req.cookies?.[COOKIE_NAME]` + `jwt.verify(token, getJwtSecret())` inline (e `traktHealthHandler` ignora `req.utenteId`).
- **Sopravvissuto**: `utenteDallaSessione` e `COOKIE` da `src/api/middleware/sessione.js`.
- **Righe risparmiate**: ~14.

---

## 19. [Shape 4] `DEFAULT_CACHE_DIR = '/data/erdb-cache'` & `getCacheDir()`
- **Dove**:
  - `src/api/staticPosters.js:8-11`
  - `src/posters/drenaCodaPoster.js:24-25`
  - `src/posters/sorgenti.js:10-12` (`_dir`)
- **Differenze / Rischio**:
  - `StremioFormatter.js:10` importa `getCacheDir` da `staticPosters.js`, mentre `drenaCodaPoster.js` e `sorgenti.js` lo ridefiniscono localmente (rischio drift del path di default).
- **Sopravvissuto**: `getErdbCacheDir()` esportato da `src/posters/sorgenti.js` (o `volumeContract.js`) e importato da `staticPosters.js` e `drenaCodaPoster.js`.
- **Righe risparmiate**: ~6.

---

## 20. [Shape 5] Helper `sleep(ms)` definito 14+ volte
- **Dove**:
  - `src/infra/rateLimiter.js:6-8` (`sleep`), `src/infra/retry.js:115-118` (`delay`), `src/posters/codaEventi.js:227-229` (`_dormi`), `src/posters/erdb/build.js:248`, `src/indice/tier2.js:19-21` (`wait`), `services/tmdb-daemon/tmdbDumpDaemon.js:39-41`, `services/tmdb-daemon/tmdbDumpClient.js:237-239`, `services/doppiaggi-source/src/indici.js:47`, `services/doppiaggi-source/src/resolver.js:134`, più 8 script in `services/graph/fetch/*.js` (`fetch-anilist.js`, `fetch-serializd.js`, `fetch-trakt-*.js`, `complete-trakt-lists.js`).
- **Differenze / Rischio**:
  - Cosmetica (`setTimeout` promisificato), ma `retry.js:delay` accetta uno `sleep` iniettabile per i test mentre gli altri usano il `setTimeout` globale direttamente.
- **Sopravvissuto**: `sleep(ms)` esportato da `src/infra/helpers.js` per tutti i moduli `src/` e i servizi collegati (`tmdb-daemon`, `doppiaggi-source`).
- **Righe risparmiate**: ~18.
