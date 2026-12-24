Status: resolved
Type: task
Blocked by: —

# 04 — Meta Tier 1 completo: `genres`, `runtime`, `trailers` + bump cache

## Perché

La scheda meta dal percorso Tier 1 (DuckDB) risponde `generi: []`, `durata: null`, `trailer: null`
mentre il ripiego TMDB API è completo: i dati ci sono nel parquet ma `getDuckDbMetaDetails` non li
copia su `metaObj`. Specifica in [`handoff-medium.md`](../handoff-medium.md) §5.1.

## Cosa deve uscire

- In `getDuckDbMetaDetails` (`src/indice/duckDbProvider.js`, dentro `metaObj`):
  - `genres`: **nomi** dei generi (`parsedGenres` → `name`), come il ramo TMDB API;
  - `runtime`: per i film `` `${Number(item.runtime)}m` `` se `> 0` (come `metaRuntime` in
    `src/clients/tmdb.js`); per le serie: ometterlo (oppure `episode_run_time` se esiste — decide
    chi implementa, purché sia dichiarato);
  - `trailers`: se `item.trailer_key` → `[{ source: item.trailer_key, type: 'Trailer' }]`.
- **Bump della cache** in `src/stremio/meta.js`: namespace `meta_v2` → `meta_v3` (senza, le schede
  già in cache restano vuote fino a scadenza).
- Non toccare il ramo TMDB API né il comportamento con `AGENT_API` spento.
- Test: `getDuckDbMetaDetails` con riga finta (`genres` JSON con `{id,name}`, `runtime: 139`,
  `trailer_key`) → `genres` nomi, `runtime: "139m"`, `trailers: [{source, type:'Trailer'}]`; e la
  cache fredda che usa `meta_v3`.

## Cosa NON deve uscire

- Nessun `docs/` (il documento §8 si aggiorna nel ticket 08).

## Come si verifica

`npx jest` verde + i test nuovi; `/meta/movie/tmdb:movie:329865.json` (con l'app) espone i tre campi.

## Esito

- `src/indice/duckDbProvider.js` (`getDuckDbMetaDetails`): valorizzati su `metaObj` `genres` (nomi filtrati da `parsedGenres`), `runtime` (per i soli film, `` `${runtimeMin}m` `` con `sanitizeBigInt(item.runtime) > 0`; omesso per le serie perché la colonna nel parquet è la durata del singolo episodio/film e non la durata complessiva) e `trailers` (`[{ source: item.trailer_key, type: 'Trailer' }]` quando `item.trailer_key` è presente).
- `src/stremio/meta.js`: bump namespace cache `meta_v2` → `meta_v3`.
- `src/cache/index.js`: registrato `meta_v3` come nome di prima classe accanto a `meta_v2` (stessa istanza `finalMetaCache` e chiave leggibile `meta_v3_<id>_<mediaType>`), evitando la ricaduta nel ramo `default` con hash md5.
- Aggiornati alla nuova chiave `meta_v3_*`: `tests/metaHandlerCacheImmutability.test.js`, `tests/metaHandlerEpisodeIds.test.js`, `tests/metaHandlerSeriesVideoOrder.test.js`, e aggiunto caso `meta_v3` in `tests/metaCacheNome.test.js`.
- Ramo TMDB API e comportamento con `AGENT_API` spento invariati.
- Test aggiunto: `tests/metaTier1Campi.test.js` (film con `genres` JSON / `runtime` / `trailer_key`, film con `runtime` `BigInt` senza trailer, serie con `runtime` omesso, e `metaHandler` con cache fredda che interroga `meta_v3`).
- Nessun file in `docs/` toccato (rimandato al ticket 08).
