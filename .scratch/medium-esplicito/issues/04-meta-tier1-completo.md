Status: open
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
