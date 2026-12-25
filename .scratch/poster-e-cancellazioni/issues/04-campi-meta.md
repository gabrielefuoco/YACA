Status: open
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
