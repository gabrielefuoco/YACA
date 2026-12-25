Status: resolved
Type: task
Blocked by: 01, 02, 03, 04, 05, 06, 07, 08, 10

# 09 — Documentazione, changelog, chiusura della mappa

## Perché

Ogni ticket lascia il suo pezzo di docs da allineare; la convenzione del repo vuole changelog e
Esito; più lo skill `yaca-catalog-analyzer` che oggi cita script inesistenti.

## Cosa deve uscire

1. **`docs/STREMIO_INTERNALS.md`**: §6 (payload catalogo vs meta) e §7 (variabili d'ambiente)
   aggiornati — via le voci ERDB; i campi nuovi della scheda (`releaseInfo` intervallo,
   `released` con fuso, `links` Tier-1, `hasScheduledVideos`, `runtime`, `trailerStreams`);
   il serve-stale; la scheda del ticket 05; **l'arte a URL pattern**: `artConfig` globale
   dell'account, i 5 pattern, i placeholder, i preset (Pictorium default con `fmt=jpeg`, RPDB,
   TOP), la regola «placeholder obbligatorio senza valore ⇒ arte normale», l'invalidazione
   della cache al salvataggio di `artConfig`; **l'ITA nel nome** (suffisso ` · ITA`, filtro
   ITA che resta) e i badge persi (tlBadge, badge episodio del simulcast);
   `libraryPosterRefresh` che riscrive le copertine dal pattern al sync.
   Se serve, un doc a parte (`docs/ARTE_E_POSTER.md`) per i pattern: a scelta di chi scrive,
   purché indicizzato in `docs/INDEX.md`.
2. **`docs/EPISODE_BADGES.md`**: riscritto corto (o assorbito) — non c'è più il renderer: l'ITA
   è nel nome, il resto dei badge è perduto (tlBadge, badge `EP n`/`ITA n` del simulcast).
3. **`docs/TIMER_POSTER.md`**: rimosso (i due timer non esistono più).
4. **`docs/DEPLOYMENT_HOME_SERVER.md`**: via i blocchi ERDB (container `erdb-mate`, volume
   `yaca_erdb_cache`, `ERDB_LOCAL_BASE`/`ERDB_CACHE_DIR`, i controlli `curl /erdb-poster/health`,
   i comandi del drenatore/GC); aggiornare la tabella delle unità.
5. **`docs/FRONTEND.md`**: via le voci cancellate (CSRF, `generateMergedName`, i 6 metodi di
   `api.ts`, `validateTmdbKey`); aggiungere la sezione di configurazione dell'arte.
6. **`docs/DUCKDB_ARCHITECTURE.md`, `docs/TESTING_UTILITIES.md`, `docs/CURA_AND_AGENT_API.md`**: via
   i riferimenti agli script cancellati (07/08/10): `backfill-cjk-titles.js`,
   `backfill-runtime-ignoto.js`, `migra-watchhistory-indice-medium.js`,
   `tabula-rasa-profili.js`. Restano le citazioni storiche già marcate tali in `CHANGELOG.md`
   (quelle si possono lasciare).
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

## Esito

Documentazione, changelog, skill e stato della mappa allineati al codice dopo i ticket 01–08 e 10.

- **`docs/STREMIO_INTERNALS.md`**: aggiornata tabella rotte §1.0 (rimosse `/erdb-poster/*` e `/images/poster/...`, `erdb_head` → `fallback_head`), §2 (`getErdbId` rimosso), §3.2 (`meta_v3`), §4 (ITA nel nome), §5.2–5.3 (serve-stale su errore `staleFactor = 2`, invalidazione `artConfig` via `cache.invalidaCataloghiUtente`), §6 riscritta (payload catalogo vs meta, campi scheda Q1–Q7 in `src/infra/metaFields.js`, arte a URL pattern `src/stremio/artPatterns.js`, ` · ITA` nel nome e badge persi), §7 (rimosse `ERDB_*`), §8.4 (`libraryPosterRefresh` riscrittura dal pattern al sync).
- **`docs/EPISODE_BADGES.md`**: riscritto corto sullo stato attuale (` · ITA` idempotente nel nome, `itaAnnotations`, `F.onlyIta`, badge grafici e `_forceBadgeText`/`EP n`/`ITA n` persi, clone `_ita_offset` mantenuto).
- **`docs/TIMER_POSTER.md`**: rimosso (`git rm`).
- **`docs/DEPLOYMENT_HOME_SERVER.md`**: rimossi volume `yaca_erdb_cache`, timer `yaca-poster-eventi`/`yaca-poster-gc` (conteggio 7 → 5), `scripts/erdb-builder`, variabili `ERDB_*`, `curl /erdb-poster/health` e sezione installazione timer poster.
- **`docs/FRONTEND.md`**: rimosse voci cancellate (CSRF, `badge.tsx`, `generateMergedName`, `validateTmdbKey`, `authGuest`, `checkUser`, `getProfileAnalytics`, `getSyncStatus`, `clearCache`, `searchTmdbGenres`) e riferimenti ERDB; aggiunta sezione `ArtProviderSettings.tsx`.
- **`docs/DUCKDB_ARCHITECTURE.md`, `docs/TESTING_UTILITIES.md`, `docs/CURA_AND_AGENT_API.md`**: rimossi riferimenti a `backfill-cjk-titles.js`, `backfill-runtime-ignoto.js`, `migra-watchhistory-indice-medium.js`, `tabula-rasa-profili.js`, `scripts/erdb-builder/` e alle 16 suite di test ERDB rimosse; aggiornati `push-diff-in-coda.js` e il conteggio script attivi.
- **Altre docs allineate**: `docs/INDEX.md`, `docs/CATALOG_LOGIC.md`, `docs/KITSU_MAPPING.md`, `docs/LIBRARY_MODULE.md`, `docs/TIMER_DOPPIAGGI.md`, `README.md`, `README.it.md`.
- **`docs/CHANGELOG.md`**: aggiunta la voce della mappa `poster-e-cancellazioni` (ticket 01–10); lasciate intatte le citazioni storiche preesistenti.
- **`.agents/skills/yaca-catalog-analyzer/SKILL.md`**: asciugato sugli strumenti reali in `scripts/qa/` e `scripts/`, `src/anime/mapping.js`, DuckDB SQL, `artPatterns.js` e ` · ITA` nel nome.
- **Mappa**: verificati tutti i ticket 01–10 (`01–06`, `09`, `10` = `resolved`; `07`, `08` = `done`).
- **Verifica**:
  - `git grep -in erdb docs/`: restano solo citazioni storiche dichiarate rimosse/superate, voci di `docs/CHANGELOG.md`, `RatingPosterDB` e il nome file di test `schedaSenzaErdb.test.js`.
  - `git grep` degli script cancellati in `docs/`, `README*.md`, `SKILL.md`: restano solo note storiche/dismissione esplicite e voci in `docs/CHANGELOG.md`.
  - `eslint .`: 242 problemi (54 errori, 188 warning), 0 errori/warning sui file toccati.
  - `jest` completo: baseline `6 failed, 1 skipped, 237 passed (244)` / `13 failed, 26 skipped, 2187 passed (2226)` → dopo `6 failed, 1 skipped, 236 passed (243)` / `13 failed, 26 skipped, 2178 passed (2217)` (-1 suite / -9 test = `tests/tabulaRasaProfili.test.js` rimosso). Stesse 6 suite rosse preesistenti (`activeProfileHydration`, `animeOverridesCertify`, `donghuaCatalog`, `presetBurtonOrdering`, `candidateProvider`, `duckDbAndMatchmaker`).
