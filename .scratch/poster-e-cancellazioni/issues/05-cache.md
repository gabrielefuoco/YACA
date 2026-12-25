Status: resolved
Type: task
Blocked by: 01

# 05 — Cache: serve-stale su errore e invalidazione al salvataggio

## Perché

Due buchi di robustezza oggi: (a) con `tmdbBudget` che degrada in silenzio, un errore dà
`{meta: null}` e l'utente vede una scheda vuota — AIO serve l'ultima copia buona; (b) il
payload di catalogo (14 giorni) contiene le URL dei poster già risolte: cambiare il pattern e
non invalidare lascia le URL vecchie per due settimane (Q24). Decisioni Q12 e Q24.

## Cosa deve uscire

1. **Serve-stale su errore** (Q12): la chiave in cache conserva la voce oltre la scadenza
   (TTL Redis esteso di un fattore k — es. 2×), la lettura oltre `t + ttl` la tratta come
   scaduta ma **la serve solo quando il fetch fallisce** (o quando si sarebbe risposto
   `{meta: null}`). Marcatore interno rimosso prima della risposta. Sta dentro
   `CacheManager.getOrFetch` + il percorso meta; l'envelope `{v, t, ttl}` c'è già.
2. **Invalidazione al salvataggio della config arte** (Q24): salvare i pattern (ticket 01)
   invalida le pagine di catalogo in cache dell'account — nessun hash del pattern nella
   chiave di cache.
3. Test: errore di fetch con voce scaduta presente ⇒ risposta con la voce scaduta (nessuna
   scheda vuota); voce scaduta senza errore ⇒ si rifà; salvataggio della config arte ⇒ la
   pagina di catalogo successiva usa le URL nuove.

## Cosa NON deve uscire

- **Nessun cambio di struttura della cache** (Q13/Q30): resta il blob unico per
  (tmdbId, tipo), nessuna cache a componenti, nessun `videos` separato.
- Nessun cambio ai TTL dichiarati dei cataloghi e delle schede.
- Nessuna proiezione a lettura del voto IMDb (Q8 rimandato).

## Come si verifica

- `npx jest` verde con i test nuovi su `CacheManager` (Redis finto).
- Prova viva: si simula un errore TMDB sulla scheda già in cache ⇒ la scheda risponde; si
  salva un pattern nuovo ⇒ il catalogo rilegge con le URL nuove senza svuotare Redis a mano.

## Esito

Implementati serve-stale su errore (Q12) e invalidazione per account al salvataggio della
configurazione arte (Q24), lasciando invariata la struttura a blob unico delle schede (Q13/Q30)
e i TTL dichiarati.

- **Serve-stale (`src/cache/CacheManager.js`, `src/cache/index.js`, `src/stremio/meta.js`)**:
  - `CacheManager` estende la ritenzione in Redis (`PX`) e in L1 di un fattore `staleFactor`
    (default `2`) solo per i payload non vuoti/non negativi, mantenendo invariato `envelope.ttl`.
  - `getWithStatus(key)` senza opzioni conserva il contratto esistente (`miss`/`undefined` oltre
    `t + ttl`). Con `{ includeStale: true }`, restituisce anche `staleValue` (con eventuale
    marcatore interno `_stale` rimosso senza mutare l'oggetto originale).
  - `getOrFetch` legge con `{ includeStale: true }`: senza errori rifà il fetch e aggiorna la
    cache; se `fetchFn` lancia eccezione serve `staleValue` senza sovrascrivere la cache.
  - `metaHandler` (`meta_v3`) legge via `cache.leggi(metaDesc, null, { includeStale: true })` e
    usa la copia scaduta sia su eccezione di fetch sia su degrado silenzioso a `null`
    (invece di rispondere `{ meta: null }`). `buildResponseMeta` elimina un eventuale `_stale`.
- **Invalidazione al salvataggio `artConfig` (`src/cache/redisClient.js`, `src/cache/CacheManager.js`, `src/cache/index.js`, `src/stremio/catalogHandler.js`, `src/api/configure/index.js`)**:
  - Nessun hash dei pattern nella chiave di cache `catalog_page`.
  - `catalogHandler` registra la chiave di catalogo per l'utente (Set Redis `tmdb_catalog:_user_keys:<userId>` + mirror in memoria) su richieste non di ricerca/non incerte.
  - `POST /api/configurazione` confronta `normalizeArtConfig(existingUser?.artConfig)` e
    `normalizeArtConfig(userDoc?.artConfig || updateData.artConfig)`: se cambia, chiama
    `cache.invalidaCataloghiUtente(userDoc.userId)` (solo le chiavi dell'account).
- **Test nuovi**: `tests/cacheServeStaleAndArtInvalidation.test.js` (10/10 verdi).
- **Verifica**: Jest `253 passed, 1 skipped, 6 failed` (gli stessi 6 rossi preesistenti della
  baseline; +1 suite e +10 test verdi). ESLint: 0 errori sui file modificati/nuovi (58 errori
  preesistenti nel resto del repo).
