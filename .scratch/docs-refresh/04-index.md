# Brief — `docs-index`

Leggi prima [`COMMON.md`](COMMON.md): contiene le regole di casa e le restrizioni (solo `.md` in `docs/`).

## Obiettivo

Riallineare i due documenti del **motore dei dati e della ricerca**: l'indice DuckDB e la ricerca a
sintassi esplicita. Il modulo `src/indice/` è cambiato il 30/11/2026 e `src/ricerca/` il 30/11/2026;
`docs/DUCKDB_ARCHITECTURE.md` è fermo al 29/11 e `docs/AI_ENGINE.md` al 29/11.

## Documenti che possiedi (e sono gli unici che puoi toccare)

- `docs/DUCKDB_ARCHITECTURE.md` — paradigma SQL-first, DSL `F`/`S`, compilatore, provider, `people.db`,
  Tier 1 / Tier 2, FTS5.
- `docs/AI_ENGINE.md` — la sintassi di ricerca, il parser deterministico, i risolutori, il compilatore verso
  l'indice, i vicini da `POST /vicini`, i cataloghi scritti in sintassi.

## Codice da leggere

```
src/indice/             compiler.js, filters.js, duckDbProvider.js, duckDbStore.js, people.js, tier1Promotion.js,
                        tier1LazyPromotion.js, tier2.js, HierarchicalGraph.js, keywordIds.js, candidati.js, index.js
src/ricerca/            index.js, door.js, compilatore.js, pianificatore.js, risolutori.js, fusione.js,
                        generi.js, eta.js, lessico_it.js, learnedNames.js, registry.js, ricercaUnificata.js,
                        semiTitoli.js, tier2Enrich.js, tier2Search.js
src/data/               (artefatti e dataset: cosa è versionato e cosa no)
scripts/                convert_to_parquet.js, build-people-index.js, seed_learned_names.js, backfill-cjk-titles.js
```

Domande a cui i documenti devono rispondere, oggi:

1. **Chi possiede DuckDB** e con quale lock (`duckDbStore.js`): quanti processi possono aprire il file, cosa
   succede al secondo, che cosa ha cambiato il ticket 54 («il lock del duckdb»).
2. **Il contratto della DSL**: quali primitive esistono davvero in `filters.js` oggi (elencale dal file, non
   dal documento vecchio), e come si compongono `and`/`or` annidati.
3. **FTS5, `people.db`, Tier 1 e Tier 2**: stato attuale, quando scatta la promozione lazy, quali misure
   sono state prese e quando. Le misure vecchie vanno datate; quelle che non sai verificare vanno tolte.
4. **La sintassi di ricerca**: elenco completo e corrente degli operatori, con un esempio per ciascuno, e
   la regola di risoluzione (lessico → `people.db` → grafo). Verifica il parser, non la documentazione
   precedente.
5. **Il percorso di una query**: dal testo alla risposta, con i file in ordine e il punto in cui è stato
   rimosso il modello LLM (l'ultimo giro ha tolto Mistral dalla ricerca: vedi la mappa
   `ricerca-senza-llm`).
6. **Chi risponde davvero**: quali rotte espongono ricerca e indice, e con quale degrado.

## Ticket da leggere (obbligatorio — spiegano il perché)

- `.scratch/ricerca-senza-llm/` — **tutto**, `ricognizione.md` per primo: contiene il fatto che ha cambiato
  la domanda. È la mappa che ha tolto il modello dal percorso.
- `.scratch/confini/issues/` — `19-persistenza-duckdb-su-volume.md`, `22-modulo-ricerca.md`,
  `38-il-router-dell-ai.md`, `42-distribuire-data-e-utils.md`, `48-il-dump-fuori-del-prodotto.md`,
  `53-il-bypass-di-duckdbstore.md`, `54-il-lock-del-duckdb.md`, e anche `43-il-metro-della-qualita.md` /
  `45-metro-seconda-iterazione.md` per il metro di valutazione della ricerca.
- Poi `grep -rln "src/indice\|src/ricerca\|duckDbStore\|people\.db\|compilatore" .scratch/*/issues .scratch/*/ricerche`
  e leggi quel che salta fuori (la mappa `qc-cataloghi` e `netflix-microgeneri` contengono misure di
  ricerca che ti servono).

## Controlli finali

- Se un numero di righe/copertura/tempi non lo puoi rimisurare, **o lo datati come misura storica o lo
  togli**. Non lasciare misure senza data.
- Il documento `DUCKDB_ARCHITECTURE.md` cita un `tmdbToSqlTranslator.js` che potrebbe non esistere più:
  verifica ogni file citato e correggi o marcalo come superato.
- Se trovi un problema fuori dal tuo perimetro, mettilo in `STALE_TROVATI`.

## Report

```
REPORT: <cosa hai aggiornato + i punti chiave (lock, DSL, operatori di sintassi)>
DOCS: DUCKDB_ARCHITECTURE.md, AI_ENGINE.md
CREATI: <o "nessuno">
STALE_TROVATI: <elenco breve>
VERIFICA: <esito git status --porcelain: solo .md? sì/no>
```
