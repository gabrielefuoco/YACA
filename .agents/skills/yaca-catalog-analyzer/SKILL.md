---
name: yaca-catalog-analyzer
description: Skill per analizzare i cataloghi di YACA, validarne i contenuti, scovare anomalie e mantenere puliti i metadati. Include strumenti di QA statico/offline su DuckDB e Parquet.
---

# YACA Catalog Analyzer

Questa skill trasforma l'agente in un QA Engineer esperto nella gestione dei cataloghi dinamici di YACA (Stremio + DuckDB + Parquet + Kitsu + grafo raccomandazioni). Utilizzala quando l'utente riscontra cataloghi sporchi, vuoti, non pertinenti o problemi di mapping/metadati.

## Modalità Operativa (Investigazione)

1. **Richiesta Edge Cases**: Se l'utente riscontra un problema generico (es. «ci sono cloni», «manca ITA»), chiedi ID specifici o titoli di esempio. Confronta sempre il dato raw (DuckDB/Parquet o `ita_annotations.jsonl`) con l'output formattato di `StremioFormatter.js`.
2. **Usa gli Strumenti Reali in `scripts/qa/`**: non inventare cause; esegui gli script esistenti.

### Strumento A: Audit Offline dei Preset (DuckDB su Parquet)
```bash
node scripts/qa/catalog-audit.js [--gate]
```
Verifica qualità, overlap (J@40) e drift dei preset sul dump locale DuckDB/Parquet. L'output finisce in `.scratch/motore-raccomandazioni/runs/audit/<data>/`.

### Strumento B: Estrazione Top-N dei Preset
```bash
node scripts/qa/top50-dump.js [--out <dir>] [--audit <json>] [--limit 50]
```
Estrae la top-N dei preset tramite `src/indice/duckDbProvider.js` per controllo manuale (`scripts/qa/runs/` / `.scratch/qc-cataloghi/runs/`).

### Strumento C: Verifica Lessico e Simulazione End-to-End
```bash
node scripts/qa/check-lessico.js [--cerca <parola>]
node scripts/qa/simulate.js <profiles|fetch|review|compare|teardown>
node scripts/qa/preflight-deploy.js
```

## Regole Architetturali da Non Rompere

- **Filtri SQL Nativi (DuckDB)**: la generazione dei cataloghi passa da query SQL su DuckDB (`src/indice/duckDbProvider.js`), costruite con la DSL `F`/`S` in `preset.where` (`src/indice/filters.js`). Non scrivere query string TMDB obsolete.
- **Mapping Anime (TMDB ↔ Kitsu)**: duplicati, stagioni sbagliate o episodi sballati vanno verificati in `src/anime/mapping.js` (`animeMappingStore`, artefatto `anime-mappings.json`) e `src/anime/identita.js` (`_isAnime`). Il vecchio `TmdbToKitsuMapper.js` non esiste più.
- **Payload `StremioFormatter.js`**: i cataloghi vivono in cache Redis L2. **Non usare MAI** lo spread `...item` in `sanitizeCatalogMeta`; i campi pesanti (`videos`, `links`, `trailers`, `trailerStreams`, `released`, `runtime`) entrano **solo** con `options.isMetaDetail === true`.
- **Arte e ` · ITA`**: l'arte passa esclusivamente dal motore a URL pattern `src/stremio/artPatterns.js` (`artConfig` globale dell'account; fallback a TMDB se manca un placeholder obbligatorio). L'indicazione `ITA` sta nel **nome** (` · ITA`, idempotente via `formattaNomeIta`); non esistono più badge disegnati sul poster né ERDB.
- **Invalidazione Cache**: per svuotare la cache da test/admin usare `POST /api/admin/system/flush` (o `scripts/push-diff-in-coda.js --file <diff>` per il diff doppiaggi su `tmdb_catalog:*`). Il vecchio `scripts/clear_caches.js` non esiste più.
- **Cataloghi Matchmaker (Legacy)**: i cataloghi custom `custom_matchmaker_*` restano liste statiche `manual_list` (DuckDB `WHERE id IN (...)`) senza dipendenze dal motore estratto.

## Scripts Disponibili (Toolbelt Reale)

### `scripts/qa/`
- `catalog-audit.js`: audit offline su Parquet/DuckDB (qualità, overlap, drift).
- `top50-dump.js`: dump top-N dei preset per controllo manuale.
- `check-lessico.js`: verifica che le keyword in `src/ricerca/lessico_it.js` esistano in `catalog.duckdb`.
- `simulate.js`: harness end-to-end su profili sintetici `sim_*` (dettagli in `scripts/qa/README.md`).
- `preflight-deploy.js`: guardiano pre-deploy (compose, volumi, writer `tmdb-daemon`, connessione Mongo).

### `scripts/`
- `convert_to_parquet.js`: rigenera `movies.parquet` e `tv.parquet` (ZSTD) dai dump TMDB.
- `build-people-index.js`: costruisce `people.db` (SQLite FTS5) dai parquet.
- `build-sorelle-affini.js`: rigenera `src/data/sorelle-affini.json`.
- `push-diff-in-coda.js`: invalida in Redis le chiavi `tmdb_catalog:*` colpite da `ita_annotations.diff.json`.
- `seed_learned_names.js`: popola `learned_names` dai dettagli TMDB in Redis.
- `backfill-airing-anime.js`: inserisce nel dump i titoli simulcast di `anime_airing_state` sotto soglia `< 10` voti.
