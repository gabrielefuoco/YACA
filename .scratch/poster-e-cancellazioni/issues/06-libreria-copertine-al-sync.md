Status: open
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
