Status: resolved
Type: task
Blocked by: 01

# 06 — Libreria: copertine riscritte al sync

## Perché

La libreria Stremio contiene copertine che YACA le ha scritto al sync: oggi sono URL
`/erdb-poster/<file>` (o `/images/poster/<tipo>/<id>/<episodio>/<versione>?...` legacy). Con
ERDB morto (03) quelle URL non rispondono più. La decisione (Q25) è: **nessun 302 ponte**, si
riscrivono al sync. `src/posters/libraryPosterRefresh.js` (218 righe) fa oggi un lavoro molto
più complicato — versione nel percorso, `mtime` del file, `original`/`fallback` annidati — che
con il pattern non serve più.

## Cosa deve uscire

1. **`libraryPosterRefresh.js` semplificato**: al sync, per un item di libreria la cui
   copertina è un URL costruito da YACA, si **ricalcola la URL dal pattern corrente** (ticket
   01) e la si riscrive; un poster che non è di YACA (TMDB, Kitsu, URL dell'utente) resta
   identico. Via il parsing di versione/`mtime`/`original`/`fallback` e gli import morti.
2. **Copertura del buco**: gli item che non passano dal sync (o che ci passano dopo) tengono
   l'URL vecchia finché non vengono risincronizzati — va dichiarato nei log/diagnostica del
   sync quante copertine sono state riscritte.
3. Test: `tests/libraryPosterRefresh.test.js` aggiornato al nuovo contratto; item con
   `/erdb-poster/...` ⇒ dopo il sync ha l'URL del pattern; item con poster TMDB ⇒ invariato.

## Cosa NON deve uscire

- Nessuna rotta 302 ponte su `/erdb-poster` (Q25).
- Niente modifiche al resto del sync (identità, watch history, stato).

## Come si verifica

- `npx jest tests/libraryPosterRefresh.test.js` verde.
- Prova viva: un item di libreria con copertina `/erdb-poster/...` dopo un giro di sync
  contiene l'URL del pattern e la copertina si carica.

## Esito

Semplificato `src/posters/libraryPosterRefresh.js` e aggiornato `LibrarySyncService.refreshSyncPosters` per riscrivere al sync le copertine YACA legacy (`/erdb-poster/...` e `/images/poster/...`) usando il pattern arte corrente dell'account (`resolveArtForMeta`, ticket 01). Nessuna rotta 302 ponte.

- **`src/posters/libraryPosterRefresh.js`**: rimossi il parsing di versione/`mtime`/`original`/`fallback` e gli import morti (`posterBadgeVersion`, `posterDaEvento`, `erdb/build`, `sorgenti`, `normalizeLegacyPosterHost`). Ora espone `refreshLibraryPoster`, `isYacaPosterUrl`, `extractItemFromYacaUrl`, `STATIC_PREFIX`, `COMPOSED_PREFIX`.
  - Se l'URL è YACA e `artConfig` risolve un pattern valido ⇒ riscrive con l'URL del pattern.
  - Se l'URL è esterna (TMDB, Kitsu, custom) oppure manca un pattern/placeholder obbligatorio ⇒ lascia l'URL invariata.
- **`src/library/ingestion/LibrarySyncService.js`**: `refreshSyncPosters` passa `item: set`, `artConfig` dell'account e `tmdbKey`, e logga `[LibrarySync] Copertine YACA riscritte dal pattern: <riscritte>/<trovate>` (segnalando che le rimanenti restano invariate fino al prossimo sync con pattern valido).
- **Test**: riscritti `tests/libraryPosterRefresh.test.js` e `tests/librarySyncPosterRefresh.test.js` sul nuovo contratto (entrambi verdi).
- **Da verificare dopo il deploy**: giro di sync reale su un account con `artConfig` configurato e copertine `/erdb-poster/...` in libreria.
