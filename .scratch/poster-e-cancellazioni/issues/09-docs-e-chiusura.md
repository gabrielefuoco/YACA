Status: open
Type: task
Blocked by: 01, 02, 03, 04, 05, 06, 07, 08

# 09 — Documentazione, changelog, chiusura della mappa

## Perché

Ogni ticket lascia il suo pezzo di docs da allineare; la convenzione del repo vuole changelog e
Esito; più lo skill `yaca-catalog-analyzer` che oggi cita script inesistenti.

## Cosa deve uscire

1. **`docs/STREMIO_INTERNALS.md`**: §6 (payload catalogo vs meta) e §7 (variabili d'ambiente)
   aggiornati — via le voci ERDB; i campi nuovi della scheda (`releaseInfo` intervallo,
   `released` con fuso, `links` Tier-1, `hasScheduledVideos`, `runtime`, `trailerStreams`);
   il serve-stale; la scheda del ticket 05.
2. **`docs/EPISODE_BADGES.md`**: riscritto corto (o assorbito) — non c'è più il renderer: l'ITA
   è nel nome, il resto dei badge è perduto.
3. **`docs/TIMER_POSTER.md`**: rimosso (i due timer non esistono più).
4. **`docs/DEPLOYMENT_HOME_SERVER.md`**: via i blocchi ERDB (container `erdb-mate`, volume
   `yaca_erdb_cache`, `ERDB_LOCAL_BASE`/`ERDB_CACHE_DIR`, i controlli `curl /erdb-poster/health`,
   i comandi del drenatore/GC); aggiornare la tabella delle unità.
5. **`docs/FRONTEND.md`**: via le voci cancellate (CSRF, `generateMergedName`, i 6 metodi di
   `api.ts`, `validateTmdbKey`); aggiungere la sezione di configurazione dell'arte.
6. **`docs/DUCKDB_ARCHITECTURE.md`, `docs/TESTING_UTILITIES.md`**: via i riferimenti agli script
   cancellati (07/08).
7. **`CHANGELOG.md`**: voce della mappa (poster a pattern, eviscerazione ERDB, campi meta,
   cancellazioni).
8. **Skill `.agents/skills/yaca-catalog-analyzer/SKILL.md`**: asciugare — cita script che non
   esistono più (`analyze_presets.js`, `test_relevance_all_presets.js`, `fetch_catalogs.js`,
   `clear_caches.js`, `find_user.js`) e `TmdbToKitsuMapper.js` (ora `src/anime/mapping.js`), e
   descrive la generazione cataloghi via TMDB mentre ora è DuckDB.
9. **Esito in ogni ticket** + questo chiude.

## Cosa NON deve uscire

- Niente refactor di docs non toccate dai ticket.
- Niente nuova documentazione di feature non presenti.

## Come si verifica

- `git grep -i erdb docs/`: restano solo citazioni storiche dichiarate tali.
- `git grep` degli script cancellati nei docs: 0.
- Rilettura della mappa: tutti i ticket `resolved` o con il perché.
