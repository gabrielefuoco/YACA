Status: open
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
