# Brief — `docs-pool`

Leggi prima [`COMMON.md`](COMMON.md): contiene le regole di casa e le restrizioni (solo `.md` in `docs/`).

## Obiettivo

Riallineare `docs/ALGORITHMS.md` al **percorso che produce le liste** oggi: il modulo Pool, lo scoring VSM
sopravvissuto, la fusione dei canali, le impressioni e il decadimento. È il documento che più rischia di
descrivere il «vecchio stack» già rimosso: il DNA engine è stato tolto il 09/11/2026, la catena ibrida è
stata sostituita, e `src/pool/` è cambiato il 27/11.

## Documento che possiedi (ed è l'unico che puoi toccare)

- `docs/ALGORITHMS.md`

## Codice da leggere

```
src/pool/                  index.js, composer.js, impressioni.js, semiNuovi.js
src/profile/ProfileScorer.js        (lo scorer VSM: documenta la formula, non il modulo Profilo)
src/profile/impressions.js          (solo la parte di decadimento)
src/infra/resultMerger.js           (consensus scoring su liste multiple)
src/anime/politica.js               (moltiplicatori anime nello score)
src/anime/identita.js               (regola canonica del marker: incide sul pool)
src/indice/keywordIds.js            (sanitizeDnaVector: normalizzazione del vettore)
src/stremio/shelvesResolver.js      (chi consuma le righe del pool — solo lettura, non è tuo)
```

Domande a cui il documento deve rispondere, oggi:

1. **La pipeline di composizione**: da `getHeroPool` a una riga servita, con i file in ordine. Assegnazione
   pairwise mutuamente esclusiva, inserimento additivo delle righe del grafo, cap di diversità.
2. **Che cosa è vivo e che cosa è morto**: DNA engine, `globalDfCache`, seed stacking, true blend, hidden
   gems. Per ciascuno: esiste ancora? Se no, dillo in un callout datato con il ticket che l'ha rimosso.
3. **La formula di score** attuale (`ProfileScorer.js`): componenti, peso bayesiano, normalizzazione,
   comportamento su profilo freddo (`V_final = {}`). Con le righe citate.
4. **Le impressioni**: dove si scrivono, come si leggono, con quale finestra e quale decadimento, e perché
   (`src/pool/impressioni.js` vs `src/profile/impressions.js`: chiarisci la divisione, che è un punto in cui
   è facile sbagliarsi).
5. **Le voci del menu e le righe**: quali strategie hero esistono oggi, e quale è l'unica davvero attiva.
6. **Le misure**: se nel documento ci sono numeri, datali o rimuovili.

## Ticket da leggere (obbligatorio — spiegano il perché)

- `.scratch/righe-vive/` — **tutto** (24 issue, ~4.900 righe): «come navighiamo il grafo e cosa diamo
  all'utente». È il racconto che ha prodotto il percorso di servizio attuale. Leggi `map.md` per primo.
- `.scratch/suggerimenti/` — tutto (41 issue): il meccanismo dei suggerimenti, dieci decisioni con misure.
- `.scratch/uscire-dal-plateau/` — tutto: vicini con ragioni varie e leggibili.
- `.scratch/v45-raccomandazioni-yaca/` — tutto: il recommender sparse per tutte le superfici.
- `.scratch/ml-collaborativo/` — `map.md` + le issue rilevanti (teacher MovieLens → student).
- `.scratch/inserimento/` — come entra nel grafo un titolo appena uscito.
- `.scratch/pulizia-bolle/`, `.scratch/banco-casi/`, `.scratch/simulazione-profili/` — banchi di prova:
  servono a capire quali numeri erano dubbi.
- `.scratch/confini/issues/` — `02-modulo-pool.md`, `10-il-server-assorbe-l-orchestrazione.md`,
  `12-modulo-pool.md`, `39-cosa-del-vecchio-stack-serve-al-nuovo.md`,
  `41-il-sostituto-della-catena-ibrida.md`, `50-il-servire-dei-metadati-nel-feed.md`,
  `55-la-riga-il-tuo-mondo-51-contro-11.md`.

## Nota di perimetro — attenzione

`docs/ALGORITHMS.md` oggi descrive anche il servizio Python (`services/graph/`), che è posseduto da
`docs-graph` (`RECOMMENDATION_GRAPH.md`, `ENGINE.md`). **Non toccare quei due file.** Nel tuo documento:
tieni la parte che riguarda il codice Node (`src/pool`, `src/profile/ProfileScorer`, `src/infra/resultMerger`)
e, dove serve il grafo, **linka** `RECOMMENDATION_GRAPH.md` invece di riscriverne il contratto. Metti in
`STALE_TROVATI` le sezioni di `ALGORITHMS.md` che descrivono il servizio Python e che secondo te vanno
spostate o ridotte a link.

## Report

```
REPORT: <cosa hai aggiornato + cosa hai dichiarato morto/vivo>
DOCS: ALGORITHMS.md
CREATI: <o "nessuno">
STALE_TROVATI: <elenco breve, incluse le sezioni che appartengono al servizio Python>
VERIFICA: <esito git status --porcelain: solo .md? sì/no>
```
