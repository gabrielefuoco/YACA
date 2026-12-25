Status: open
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
