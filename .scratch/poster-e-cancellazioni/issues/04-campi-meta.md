Status: resolved
Type: task
Blocked by: —

# 04 — I campi della scheda che Stremio legge

## Perché

AIO serve la scheda meglio di YACA su sette punti che Stremio **legge davvero** (verificato su
`stremio-core`, `types/resource/meta_item.rs`). Non è codice nuovo: sono campi che nascono da
dati che il dump ha già. Decisioni Q1–Q7 in [`../decisioni.md`](../decisioni.md).

## Cosa deve uscire

1. **`releaseInfo` a intervallo per le serie** (Q1): `2021-2023` se finita, `2021-` se in
   corso, `2021` se inizio e fine coincidono. Dati: `first_air_date`, `last_air_date`,
   `status`, `in_production`. Il frontend fa `substring(0,4)`: il prefisso resta l'anno.
2. **`released` top-level sul meta** (Q2): data di prima uscita (film: `release_date`; serie:
   `first_air_date`), ISO. Oggi c'è solo sui video.
3. **`released` dei video con fuso + orario** (Q3): paese d'origine → fuso (tabella paese→fuso,
   default 20:00 locale, altrimenti mezzogiorno UTC), invece di `new Date(air_date)` =
   mezzanotte UTC (`src/clients/tmdb.js:438`). Stremio ne ricava "già andato in onda".
4. **`links` sul percorso Tier-1 (DuckDB)** (Q4): generi, cast, regia, sceneggiatura,
   keywords, reti, saga (`collection_name`), link IMDb (`imdb_id`) — come il ramo TMDB-API
   (`src/clients/tmdb.js:269-338`), ma da `mapDuckDbRowToMeta`. Homepage e social non sono
   nel dump: restano su Tier-2.
5. **`hasScheduledVideos` calcolato** (Q5): `true` solo per serie in corso
   (`status`/`in_production`), non più fisso per tutte (`duckDbProvider.js:513`,
   `tmdb.js:238`).
6. **`runtime` per le serie** (Q6): il dump ha `runtime` (durata episodio), oggi è omesso.
7. **`trailerStreams`** (Q7): derivato da `trailers` (`{name, ytId}`), a lettura o nel
   payload; i nomi esistono solo su Tier-2 (il dump ha un solo `trailer_key`).

## Cosa NON deve uscire

- Niente attribuzione TMDB nella descrizione (Q9: resta nella configure).
- Niente `imdbRating` vero (Q8 rimandato) e niente proiezione a lettura del voto.
- Niente campi per Jellyfin/AIOStreams (`ids`, `app_extras`, `people`, `seasons`,
  `available`) — Q28.
- Niente `links` con homepage/social sul Tier-1, niente multi-provider.

## Come si verifica

- Test unitari: `releaseInfo` (finita / in corso / anno singolo); fuso e orario di
  `released` (un episodio che va in onda stasera alle 21 in Italia non risulta uscito alle
  01:00); `hasScheduledVideos` true/false; `links` costruiti sul Tier-1; `runtime` serie.
- Prova viva: scheda di un film Tier-1 e di una serie in corso → campi presenti e
  `links` cliccabili (non più quelli sintetizzati da Stremio verso Cinemeta).
- Reazione di regressione: le card di catalogo non cambiano (i campi nuovi sono solo su
  `isMetaDetail`).

## Esito

Implementati tutti i 7 campi richiesti dal ticket (Q1–Q7), senza toccare `docs/`, CHANGELOG,
struttura/TTL della cache, identità anime o dipendenze:

- **Q1 (`releaseInfo` a intervallo per le serie)**: `computeSeriesReleaseInfo` in
  `src/infra/metaFields.js` (`2021-2023` se finita, `2021-` se in corso, `2021` se inizio e
  fine coincidono o stato assente); usato in `toStremioMetaItem` (corretto anche il controllo
  `type === 'tv'` che ignorava `'series'`), `mapDuckDbRowToMeta` e `getDuckDbMetaDetails`.
- **Q2 (`released` top-level sul meta)**: `computeMetaReleased` (ISO da `release_date` per i
  film e `first_air_date` per le serie), esposto in `toStremioMetaItem`, `mapDuckDbRowToMeta`,
  `getDuckDbMetaDetails` e inoltrato in `StremioFormatter.sanitizeCatalogMeta` solo con
  `isMetaDetail: true`.
- **Q3 (`released` degli episodi con fuso + orario)**: `computeEpisodeReleased` con tabella
  ISO-2 → fuso IANA e conversione `Intl.DateTimeFormat` alle 20:00 locali (con doppio pass
  per il cambio ora legale/solare); fallback mezzogiorno UTC se il paese manca o non è in
  tabella. Collegato in `toStremioMetaItem` (`last_episode_to_air`), `fetchTmdbEpisodes` e
  `getTmdbMetaDetails`.
- **Q4 (`links` sul percorso Tier-1 DuckDB)**: `buildMetaLinks` con generi, regia/creatori
  (max 3), sceneggiatura (max 3), cast (max 5), keywords/temi (max 5), saga
  (`collection_name`), reti (serie) e `imdb_id` (`ID Esterni`); niente homepage né social.
  Calcolato in `getDuckDbMetaDetails` e in modo **lazy** su `mapDuckDbRowToMeta` (mantiene
  invariati i 2 `JSON.parse` eager sulle card di catalogo).
- **Q5 (`hasScheduledVideos` calcolato)**: `computeHasScheduledVideos` (`true` solo per serie
  in corso, `false` per `Ended`/`Canceled`/`Cancelled` o stato assente) in `tmdb.js` e
  `duckDbProvider.js`.
- **Q6 (`runtime` per le serie)**: rimossa la guardia `isMovie` in `getDuckDbMetaDetails` così
  il campo `runtime` (`"${min}m"`) è esposto anche per le serie Tier-1.
- **Q7 (`trailerStreams`)**: `deriveTrailerStreams` (`[{ name, ytId }]`); emesso con i nomi
  originali TMDB su Tier-2, con fallback `'Trailer'` su Tier-1 e derivato a lettura in
  `StremioFormatter.sanitizeCatalogMeta` (`isMetaDetail: true`) anche per entry già in cache.

### File toccati

- `src/infra/metaFields.js` (nuovo)
- `src/clients/tmdb.js`
- `src/indice/duckDbProvider.js`
- `src/stremio/formatters/StremioFormatter.js`
- `tests/metaCampiStremio.test.js` (nuovo, 20 test)
- `tests/metaTier1Campi.test.js` (aggiornata aspettativa Q6 `runtime` serie: `'22m'`)
- `.scratch/poster-e-cancellazioni/issues/04-campi-meta.md`

### Verifica

- **Baseline Jest** (eseguito via `NODE_PATH=C:\Users\gabri\APP\YACA\node_modules`, poiché il
  worktree non ha `node_modules` locale): `6 failed, 1 skipped, 249 passed, 255 of 256 total`
  (`13 failed, 26 skipped, 2450 passed, 2489 total`).
  Suite rosse preesistenti (6): `activeProfileHydration`, `animeOverridesCertify`,
  `candidateProvider`, `donghuaCatalog`, `duckDbAndMatchmaker`, `presetBurtonOrdering`.
- **Jest dopo la modifica**: `6 failed, 1 skipped, 250 passed, 256 of 257 total`
  (`13 failed, 26 skipped, 2470 passed, 2509 total`) — **stesse identiche 6 suite rosse
  preesistenti**, +20 test verdi nuovi, zero regressioni (inclusi `semiDaGrafoEfficiency` e
  `heroMovieDateRegression`).
- **ESLint** sui 6 file JS toccati: `0 errors, 22 warnings` (tutti i warning sono preesistenti;
  0 errori e 0 warning su `metaFields.js`, `metaCampiStremio.test.js` e `metaTier1Campi.test.js`).
- **Verifica viva**: non eseguibile in questo worktree locale senza dump parquet / chiavi API;
  coperta dai test unitari e lasciata alla verifica post-deploy.
