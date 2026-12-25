# YACA — Recap: dai poster a URL pattern alle cancellazioni (25/12/2026)

Mappa di lavoro: `.scratch/poster-e-cancellazioni/` (repo YACA) · 10 ticket, tutti `resolved`.
Fonti: `decisioni.md` (30 risposte), `audit-cancellazioni.md` (audit slave `morti-audit`).

---

## 1. Da dove nasce

- Confronto YACA ↔ AIOMetadata sul **serving dei metadati**: verificato su `stremio-core`
  (`meta_item.rs`) quali campi Stremio legge davvero.
- Scoperta: il nostro container ERDB (`erdb-mate`, `erdb-patch:0.7.5`, Next.js+sharp)
  disegnava **tutti** i poster (pillole di rating + badge ITA di testo). Con i **Poster URL
  pattern** di AIO quella dipendenza sparisce.
- 30 decisioni prese con questionario (copiare AIO / tenere YACA / combinare) + 7 chiarimenti.
- Audit "solo cancellazioni" con slave agy: 1.014 righe tracciate cancellabili (373 a rischio
  basso, 641 a rischio medio) + ~405 KB di artefatti locali.

## 2. Cosa è entrato (10 ticket, per commit)

| # | commit | cosa | numeri |
|---|---|---|---|
| 01 | `8fa5e4db` | **Motore di URL pattern arte** — `src/stremio/artPatterns.js` (550 r.): grammatica `{x}`, `{x?}`, `{a\|b}`, `{shape}`, 20+ placeholder, 5 pattern (poster, background, landscape, logo, miniatura), preset Pictorium (default, `fmt=jpeg`), RPDB, TOP; regola «placeholder obbligatorio senza valore ⇒ arte normale»; `artConfig` **globale sull'account** (`UserAccount`/`UserConfig`, `POST /api/configurazione`, `GET /api/profilo`) + UI `ArtProviderSettings.tsx`; `resolveArtForMeta` in `sanitizeCatalogMeta`; `landscapePoster`; `{blur}`; 16 test | +550 r. |
| 02 | `b91325ee` | **ITA nel nome** — suffisso ` · ITA` idempotente (`formattaNomeIta`), via `badgeText`/`tlBadge`/`_forceBadgeText`/`itaCacheBadge`; `badges.js` semplificato; **bug fix** in `LibraryConverterService` (`_itaBadge: true` forzato su ogni titolo convertito); `push-diff-in-coda.js` + passo 8 di `yaca-doppiaggi.sh` **riconvertiti**: non più coda poster ma invalidazione Redis dei cataloghi | 12 suite legacy aggiornate |
| 03 | `941448d3` | **Eviscerazione ERDB** — via `src/posters/*` (10 moduli), `staticPosters.js`, `posterBadgeVersion` + font Noto, `scripts/erdb-builder/`, 2 unit systemd, `ops/erdb-legion/`, 16 suite orfane, export legacy in formatter, rotta legacy `/images/poster`, `hasGlobalErdb`/`erdbConfig`, volume dal compose, check in `ingestionStatus` | **59 file, +40 / −9.397** |
| 04 | `42783b30` | **Campi meta** — `src/infra/metaFields.js`: `releaseInfo` a intervallo (`2021-2023`/`2021-`), `released` top-level, `released` dei video **con fuso paese + 20:00 (DST incluso via `Intl`)**, `links` sul Tier-1 (generi, cast, regia, sceneggiatura, keywords, reti, saga, IMDb), `hasScheduledVideos` calcolato, `runtime` serie, `trailerStreams`; 20 test (`metaCampiStremio.test.js`) | Tier-1 + Tier-2 |
| 05 | `5acf4691` | **Cache** — serve-stale su errore (`staleFactor=2`, `getOrFetch` serve `staleValue` solo se il fetch fallisce, `_stale` rimosso dalla risposta, vale anche per il degrado silenzioso a `null` di `meta_v3`); invalidazione **selettiva per account** al salvataggio di `artConfig` (`invalidateUserKeys`, Set Redis); niente hash nella chiave | +10 test |
| 06 | `0c22b08e` | **Libreria** — `libraryPosterRefresh.js` 211 → ~130 r.: le copertine si **ricalcolano dal pattern al sync**; log `[LibrarySync] Copertine YACA riscritte dal pattern: N/M` | |
| 07 | `eabb6ea0` | **Cancellazioni a basso rischio** — 29 file: `inputSanitizer.js`, `badge.tsx`, `public/fiamma_yaca.png`, CSRF mai implementato (`yaca_csrf`/`X-CSRF-Token`), `generateMergedName`, 6 metodi morti di `api.ts`, `/api/configurazione/nome`, 13 import morti di `stremio.js`, env deprecate, ecc. | **254 r. nette + 180 KB** |
| 08 | `211fddc0` | **Script una-tantum e route** — via `backfill-cjk-titles.js`, `migra-watchhistory-indice-medium.js` + test, `backfill-runtime-ignoto.js`, `/api/configurazione/verifica` + `validateTmdbKey`, ramo morto in `pool/index.js` («RAMO MORTO»), `/api/cron/warmup` | **829 r. nette** |
| 09 | `4efaaf12` | **Docs** — `STREMIO_INTERNALS`, `EPISODE_BADGES` riscritto corto, `TIMER_POSTER.md` via, `DEPLOYMENT_HOME_SERVER`, `FRONTEND`, `INDEX`, `DUCKDB_ARCHITECTURE`, `TESTING_UTILITIES`, `CURA_AND_AGENT_API`, `CATALOG_LOGIC`, `KITSU_MAPPING`, `LIBRARY_MODULE`, `TIMER_DOPPIAGGI`, i due README, `docs/CHANGELOG.md`, skill `yaca-catalog-analyzer` | 14 file, +158 / −463 |
| 10 | `b074d3de` | **Residui** — `airing.js`: via `_forceBadgeText` (`EP n`/`ITA n`, persi); via `scripts/tabula-rasa-profili.js` + test (reset già eseguito) | |

Conflitto risolto a mano al merge di 01+02 su `main` (`e990f3c2`): `StremioFormatter.js`,
tenute entrambe le parti (04 `trailerStreams` + 01 arte) e prese le rimozioni di 02.

## 3. Numeri finali

- **`git diff 1b346b2b..HEAD`**: 150 file, **+4.438 / −12.865** → **−8.427 righe nette**;
  48 file cancellati, 8 aggiunti, 94 modificati.
- **Test**: 240 suite verdi, 3 rosse — `compilatore`, `risolutori`, `heroMovieDateRegression`,
  **preesistenti** (falliscono anche sul commit di base: dipendono da dump/TMDB key reali).
  2.210 test passati. Le suite totali scendono di 16: erano i test dei moduli cancellati.
- **Risorse liberate**: container 361 MiB RAM, dati 2,8 GB, volume 5,1 GB, 3 immagini da
  1,21 GB (104 MiB reali per una), 2 systemd timer, 1 coda Redis.

## 4. Cosa è cambiato per chi usa YACA

- **Poster** da URL pattern (default vuoto ⇒ TMDB). Per Pictorium: configurazione → arte →
  preset Pictorium + `u`, `api_key`, `rv` (pattern già con `fmt=jpeg`).
- **ITA nel nome** (`Nome · ITA`); il filtro ITA nei cataloghi resta.
- **Badge persi**: `tlBadge` (S3/Pt2), `EP n`/`ITA n` del simulcast, badge ITA sul poster.
  "Stagione X" resta fuori dal nome come prima.
- **Scheda**: `releaseInfo` a intervallo, `released` meta + video con fuso/20:00, `links`
  cliccabili anche su Tier-1, `hasScheduledVideos` calcolato, `runtime` per le serie,
  `trailerStreams`. `imdbRating` resta `vote_average` TMDB (fonte IMDb rimandata).
- **Cache**: serve-stale su errore; salvare la config arte invalida i cataloghi dell'account.
- **Libreria**: copertine riscritte dal pattern al sync.
- **Doppiaggi**: il diff invalida le pagine di catalogo in cache (prima accodava eventi poster).

## 5. Deploy sul mate (25/12/2026)

- Push `7b8d6d6f` → GH Actions 🚀 verde → immagine GHCR aggiornata.
- Mate: `git pull` (7b8d6d6f) + `docker compose pull` + `up -d --no-build`; `yaca-app` e
  `yaca-tmdb-daemon` ricreati; `/health` 200 con `frontend.sha = 7b8d6d6`; mounts senza
  `/data/erdb-cache`.
- Rimossi: timer `yaca-poster-eventi`/`yaca-poster-gc` (unit da `/etc/systemd/system`),
  container `erdb-mate`, `/home/gabri/erdb-test`, volume `yaca_erdb_cache`, le 3 immagini
  ERDB, le righe `ERDB_*` da `/srv/yaca/.env` (backup `.env.bak-pre-erdb-*`).
- Verifiche: `/erdb-poster/x.jpg` → 404, `/images/fallback` → 200, `grep ERDB .env` = 0,
  disco 67 GB liberi su 226, RAM 3,7 GB su 7,7.
- Skill `matebook` aggiornata (ricetta ERDB → nota di rimozione con via di ripristino; via la
  porta 3121; tetti ricalcolati 6,8 → 5,9 GB).

## 6. Cosa resta aperto

1. **Configurare l'`artConfig`** (Pictorium) dalla UI: finché è vuoto i poster sono TMDB.
2. **Bug** `src/library/ingestion/LibrarySyncService.js:601`: `UserAccount is not defined`
   (`no-undef`) → ticket suo.
3. **Rimandato**: fonte del voto IMDb (Q8) — resta `vote_average` TMDB in `imdbRating`.
4. **Sassolino**: pagine preset condivise fra account — `StremioFormatter` conserva
   `_rawPoster` ma non `_rawBackground`/`_rawLogo`.
5. Se un giorno servisse ERDB: patch in git history (< `941448d3`), immagine da ricostruire
   fuori dal server (il mate non compila mai).
