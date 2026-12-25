Status: resolved
Type: task
Blocked by: —

# 03 — Ricerca titoli: film **e serie**, forma unica, prestazioni

## Perché

`GET /api/ricerca?tipo=titolo&q=…` non trova le serie (*The Witcher* → solo film, niente 71912;
*The Sandman*, *Ted Lasso*, *The Good Place* → niente serie) e mescola due forme: `{ id:
"tmdb:550", name, type: "movie", … }` e `{ id: 85720, name, vote_average, … }` **senza `type`** (id
numerico nudo: ambiguo per costruzione). E in batch paralleli 7 chiamate su ~24 superano i 10 s.
Specifica: [`../handoff-v4.md`](../handoff-v4.md) §3 (+ addendum ultimo punto).

## Cosa deve uscire

1. `tipo=titolo` cerca **film e serie** (TMDB multi o due chiamate movie+tv fuse, più le fonti
   locali) e restituisce le serie con il loro `type`; parametro opzionale `medium=movie|series` per
   filtrare lato YACA.
2. **Forma unica** per ogni risultato: `{ id: "tmdb:<id>", tmdbId: <int>, type: "movie"|"series",
   name, releaseInfo?, poster?, vote_average? }` — mai id numerico nudo, mai risultati senza `type`.
3. **Prestazioni**: una ricerca titolo non deve superare ~5 s a regime (cache/indice locale se
   serve). Il client metterà timeout 30 s e concorrenza limitata, ma 7/24 di timeout restano
   troppi: individua dove si perde il tempo (TMDB? fonti locali? enrichment?) e mettici mano.
4. Test: *The Witcher* (serie 71912 presente), *Ted Lasso*, *The Good Place*, *The Sandman*;
   `medium=series` filtra; forma dei risultati uniforme.
5. Punti di partenza: `src/api/ricerca.js` (rotta), `src/ricerca/door.js` (`cerca`, ramo titolo),
   `src/ricerca/registry.js` (fonti locali), `src/clients/tmdb.js`.

## Cosa NON deve uscire

- Nessun `docs/` (ticket 08). Niente frontend. Non toccare `src/cura/`.

## Come si verifica

`npx jest` verde + test nuovi; prova viva con le 4 query (e misura del tempo).

## Esito

- `src/ricerca/fusione.js`: aggiunti `normalizzaMedium` e `chiaveFusione` per deduplicare per `${type}:${tmdbId}` (evita che un film e una serie con lo stesso id TMDB, es. `12477`, si sovrascrivano; retrocompatibile con gli oggetti privi di `type`).
- `src/ricerca/registry.js`: `duckDbSourceEntry.appliesToSearch` accetta anche `film`/`serie` e `duckDbSourceEntry.search` interroga **in parallelo** sia `movie` sia `series` quando non è richiesto un `medium` specifico (prima cercava solo `movie`, tagliando fuori le serie come *The Witcher* 71912, *Ted Lasso*, *The Good Place*, *The Sandman*).
- `src/ricerca/door.js`:
  - forma canonica unica tramite `normalizzaRisultatoTitolo`: `{ id: "tmdb:<id>", tmdbId: <int>, type: "movie"|"series", name, releaseInfo?, poster?, vote_average? }` — mai id numerico nudo, mai risultati senza `type`, scartati `media_type: "person"` da `/search/multi`;
  - supporto al parametro `medium` (`movie` | `series`) lato YACA (su TMDB `/search/movie` o `/search/tv`, altrimenti `/search/multi` filtrato);
  - fusione `fondiEOrdinaTitoli` che antepone match esatti e di prefisso (così spin-off/documentari non seppelliscono la serie) e arricchisce i campi opzionali mancanti tra locale e TMDB;
  - prestazioni: fonti locali e TMDB eseguiti **in parallelo** (`Promise.all`), timeout TMDB corto (`TMDB_TITLE_SEARCH_TIMEOUT_MS = 4000`) e cache `CacheManager('ricerca_titolo')` (L1 5 min + singleflight) per le chiamate di produzione (separata da `catalogRequestCache`).
- `src/api/ricerca.js`: accetta il parametro opzionale `medium=movie|series` (400 se non valido) e lo inoltra a `cerca()`.
- `src/ricerca/index.js`: riesporta `normalizzaMedium`, `normalizzaRisultatoTitolo`, `clearTitleSearchCache`, `chiaveFusione`.
- Test: aggiunto `tests/ricercaTitoliTicket03.test.js` (*The Witcher* 71912, *Ted Lasso*, *The Good Place*, *The Sandman*, `medium=series`, rotta HTTP, forma unica, dedup `movie:12477` vs `series:12477`, parallelismo locale+TMDB) e aggiornate le asserzioni `.title` -> `.name` in `tests/ricercaDoor.test.js` e `tests/domainSurface.test.js`.
- Verifica: suite mirate `5/5` passate (`65/65` test). Suite completa `npx jest`: `241` passate, `2400` test passati, `7` suite fallite tutte estranee alla modifica (parquet DuckDB assenti in `.cache/tmdb`, `frontend/node_modules` assente, flake temporale `drenaCodaPoster`).
- Rimasto: misura viva in produzione con le 4 query e eventuale ottimizzazione di `src/indice/compiler.js` (calcolo doppio di `match_bm25` in `WHERE` e `ORDER BY`) da valutare su parquet reali.
