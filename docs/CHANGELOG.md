# Changelog & Recenti Novità

Questo documento tiene traccia delle modifiche, dei miglioramenti algoritmici e delle fix applicate all'addon YACA.

## [Dicembre 2026]

### Handoff v9-fix: rifiniture dopo v8 (26/12/2026)

- **Frontend (§1)**: rimosso ogni riferimento a `/istantanee` (`CuraPanel` → «Cura & Home» / «Righe della home corrente», `useCura` senza `istantanee`/`restoreIstantanea`, `api.ts` senza `agentGetIstantanee`/`agentAttivaIstantanea`, tipi ripuliti, testi Dashboard aggiornati).
- **`POST /api/profilo/cataloghi/valuta` (§2)**: id TMDB riconosciuti in tutte le forme (spazi, `tmdb:tv:`, numeri nudi, `tmdbId`/`rawTMDB.id`); titoli senza voto esclusi dal denominatore del voto; `quotaAnime` sugli item con informazione nota (`null` se nessuna; watchlist/preset anime tutti anime).
- **Riconciliazione profili (§3)**: `scripts/riconcilia-cataloghi-profili.js` (dry-run default, `--apply`) applica `riconciliaCataloghiProfilo` (nuovo `dryRun`) a tutti i profili con lista esplicita dalla home corrente.
- **Performance (§4)**: `/state` servito dalla cache anche con `?timings=1` (`timings.cache: hit|miss`); `/stremio/libreria` e `/diagnostica` memoizzano le voci arricchite 20 s (epoch scritture).
- **`cura.svuota` (§5)**: stato canonico `operazioni: []` (niente sentinella in `GET /cure`).
- **Poster Pictorium (§6)**: documentato come noto (URL con `api_key` nei payload di dettaglio finché non ci sarà un proxy lato YACA).
- **Non fatto (§7)**: anteprima batch multi-catalogo (opzionale).

### Handoff v8: cataloghi coerenti, watchlist filtrata, preset, manifest e performance (26/12/2026)

- **Cataloghi attivi coerenti (§1)**: `GET /api/profilo/cataloghi` espone `attivi` (id servibili, stessa lista di `attiva`/`ordina` e di `?soloAttivi=1`), `orfani: [{ id, motivo }]`, `fissi` (cataloghi Ricerca sempre nel manifest, `CATALOGHI_FISSI`); alla compilazione `riconciliaCataloghiProfilo` toglie i `yaca_r_*` non più esistenti, aggiunge le righe nuove accese (non quelle spente/nascoste, non quelle spente dall'utente), preserva ordine/watchlist/preset/creazioni.
- **Storico cataloghi (§7)**: `AddonConfig.cataloghiStorico` (ultime 50 voci) + `GET /api/agent/v1/cataloghi/storico?limit=`.
- **Watchlist filtrata per profilo (§2)**: politica anime (`exclude`/`only`), `kids`, `medium` applicati al contenuto della watchlist e ai cataloghi manuali.
- **Preset Esplora (§3)**: rivisti 7 preset segnalati (soglie di voto/voti, esclusioni animazione/Marvel-DC/talk/kids, `with_origin_country`, `without_original_language`) con `descrizione`; nuovo filtro `without_companies` (`F.notCompany`, `capabilities.js`); `POST /api/profilo/cataloghi/valuta` per `votoMedio`/`quotaSotto7`/`quotaAnime`/`esempi`.
- **Manifest (§4)**: `GET /api/agent/v1/stremio/manifest` e `POST /api/agent/v1/stremio/manifest/refresh`; `AddonConfig.config.ultimoFetchManifest` (`il`, `userAgent`) registrato al fetch del manifest.
- **Righe nascoste (§5)**: `GET /api/agent/v1/rows?nascoste=1` include le righe nascoste (`nascosta: true`); `riga.nascondi` è la rimozione reversibile (nessun `riga.elimina`).
- **Cura (§6)**: `compattaOperazioniRidondanti` assorbe `riga.stato acceso:false` quando `riga.nascondi` copre già una riga spenta; il ripristino (`nascosto:false`) è l'assenza dell'op; pulizia anche in compilazione senza toccare `versione`.
- **Gravità risoluzioni (§8)**: `gravita: 'errore'|'provenienza'` e `richiedeIntervento` su ogni voce; nuovo `errori` in `/state`.
- **Minori (§9)**: anteprima senza `type` deduce il tipo dal catalogo noto; id card normalizzato (`tmdb:tv:79788` → `tmdb:79788`).
- **Performance (§10)**: `indice.getByIds` (due query DuckDB al posto di N `getById`) usato da `leggiMetaSemiBatch` e `arricchisciConTipoIncoerente`; `raccoltaSemi` in parallelo; memoizzazione 10 s di `/state` e `/seeds` (60 s per `risoluzioniSospette`) con epoch delle scritture (`src/cache/epochLetture.js`); `GET /state?timings=1`.
- Test: `tests/v8Handoff.test.js` (riconciliazione, assorbimento, gravità, card id, preset validi con descrizione e filtri compilabili); aggiornati `cataloghiEsplora`, `cataloghiManuali`, `curaModulo`. Doc: [CURA_AND_AGENT_API.md §4.18](CURA_AND_AGENT_API.md).

### Handoff v7: rimosse le istantanee di profilo — YACA unica fonte di verità (26/12/2026)

Le istantanee di profilo (storico compilazioni + rollback) non esistono più: la home del profilo è **un solo documento corrente**, sovrascritto a ogni `POST /compile` (`.scratch/film-v7/handoff-yaca-v7.md`).

- **Modello**: nuovo [`src/cura/models/HomeCompilata.js`](../src/cura/models/HomeCompilata.js) (collezione `homecompilate`, indice unico `{ owner, profilo }`): `compilataIl`, `righe`, `duplicatiRimossi`, `migrazioniRighe`, `versioni`, `ultimoTentativo: { il, durataMs, esito, errore }`. Rimossi `src/cura/models/Istantanea.js`, il flag `viva`, l'id opaco `ist_…` e `LIMITI.ISTANTANEE_CONSERVATE`.
- **Compilazione (`src/cura/compila.js`)**: `POST /compile` sovrascrive la home corrente; in caso di fallimento la home buona resta e si aggiorna solo `ultimoTentativo` (`/state.compilata` riporta `esito: 'errore'` + `errore`). Rimossi `elencaIstantanee`, `tornaAIstantanea`, `mettiViva`, `potaIstantanee`; la risposta non ha più `id` né `creataIl` né `versioni.istantanea` (restano `durataMs`, righe, diff, metriche, migrazioni).
- **Rotte rimosse**: `GET /api/agent/v1/istantanee` e `POST /api/agent/v1/istantanee/:id/attiva` → `404`. `versioni` in ogni risposta è `{ artefatto, ricetta }` (porta: `homeCorrente`, non più `istantaneaViva`).
- **Pool/Stremio**: `src/pool/istantanea.js` legge la home corrente (`leggiHomeCorrente`); il token di cache è `compilataIl` in ISO (`tokenHome`), solo nelle chiavi interne, mai nelle risposte. Comportamento di serving invariato.
- **Profili**: `PATCH /api/profilo/profili/:id { tipo }` svuota la home corrente (documento `HomeCompilata` eliminato) lasciando la cura, e risponde con `homeSvuotata: boolean`; `eliminaProfilo` cancella `HomeCompilata`; `duplicaProfilo` non copia nulla di tutto ci�.
- **Migrazione** (`scripts/migra-home-compilata.js`, dry-run di default, `--apply` per eseguire): per ogni profilo sceglie la home corrente (la `viva` `ok`, altrimenti la `ok` più recente; `ultimoTentativo` = ultima compilazione in assoluto), scrive un documento in `homecompilate` e **elimina** la collezione `istantanee`. Idempotente (non sovrascrive una home già presente con `compilataIl`).
- **Test**: `tests/migraHomeCompilata.test.js` nuovo; aggiornati `curaModulo`, `dedupSemiMotore`, `lineageEAddendumV4`, `rowidStabili`, `v4MetadatiSemiLetture`, `v5RigheEAnteprima`, `istantaneaHomePool`, `istantaneaManifestCatalogo`, `agentSpiegazioniTicket23`, `anagraficaProfili` (compile sovrascrive, `/istantanee` 404, cambio tipo svuota la home, migrazione a una sola home per profilo). Documentazione in [CURA_AND_AGENT_API.md](CURA_AND_AGENT_API.md) (§2, §4.8, §4.9–4.10 rimosse, §5, §6, §7, §8, §9, §10, §12).

### Handoff v6-fix: bug del collaudo FuegoLAB in produzione (26/12/2026)

Corretti i 4 punti del collaudo v6 (`.scratch/film-v6/handoff-yaca-v6-fix.md`) più la nota su `hasStremio`:

- **Libreria Stremio vuota in produzione (ALTO)**: `datastoreGet` ora manda **`all: true`**. Senza, Stremio restituiva tuple `[id, _mtime]` (240 elementi senza `_id`/`type` ⇒ `totale: 0`); con `all: true` tornano i documenti interi (240, di cui 161 tombstones). Gestite entrambe le forme di `result` (array o `{ library: [...] }`) (`src/stremio/accountApi.js`). Coerenza diagnostica: `sospetti`/`orfani`/`perMotivo` e `?soloSospetti=1` contano solo gli **item attivi** (sull'account reale i tombstones non mappati facevano superare i sospetti agli attivi: 180 vs 79).
- **`mtime` nel futuro (MEDIO)**: `datastoreMeta` reale è un array di tuple `[id, mtimeMs]`; `estraiMtime` ora legge le tuple, riconosce l'unità dalla grandezza (ns/µs/ms/s) e accetta solo date plausibili (2000 → anno prossimo), altrimenti `null` — mai più `9965-01-01` (`src/stremio/libreriaStremio.js`).
- **`profili: []` su account free (MEDIO)**: `premiumPrefs.userProfiles` è una mappa `id → { name, hasPin, avatar }` (non un array); `normalizzaProfili` legge entrambe le forme e restituisce sempre almeno il Master di fallback (`id: 'master'`) (`src/stremio/profiliStremio.js`).
- **Id sotto-profilo inventati accettati (MEDIO)**: `stremioProfiloId` inesistente o non verificabile ⇒ `404 non_trovato` su `PUT /profilo/profili/:profileId/stremio`, `GET/PUT /stremio/profili/:id/addon` e clone addon (`verificaProfiloStremio`).
- **`hasStremio`**: nessuna modifica di codice — `409 stremio_non_collegato` dipende da `apiKeys.stremio`, non dal flag; test esplicito con `hasStremio: false` e `apiKeys.stremio` presente.
- Test aggiornati/aggiunti in `tests/stremioV6Libreria.test.js` (datastoreGet `all:true` + `result.library`, `estraiMtime` con tuple e date assurde), `tests/stremioV6Profili.test.js` (mappa `userProfiles`, Master di fallback, 404 su id inventati) e `tests/stremioV6Addon.test.js` (`hasStremio` vs `apiKeys.stremio`).

### Handoff v6: API account Stremio — addon, libreria Datastore, sotto-profili (26/12/2026)

Implementata l'API YACA v6 (`.scratch/film-v6/handoff-yaca-v6.md` §1–§3), che sblocca i ticket 01–04 della mappa `film-v6`:

- **Porta unica verso `api.strem.io` (`src/stremio/accountApi.js`)**: `addonCollectionGet/Set`, `datastoreGet/Put/Meta`, `getUser`, `premiumPrefs/*`; timeout 30 s, retry solo sulle letture idempotenti, errori di dominio leggibili (`502 stremio_credenziale_rifiutata` su 400/401/403, `502 stremio_non_disponibile` su rete/timeout) senza mai `authKey` o `transportUrl` nei messaggi.
- **§1 Addon Stremio (`src/stremio/gestioneAddon.js`, rotte `/api/agent/v1/stremio/addon*`)**: elenco **sanificato** (`id`, `nome`, `versione`, `host`, `haConfig`, `abilitato`, `ordine`, `flags`) + stato YACA (`versioneInstallata`/`versioneUltima`/`aggiornabile`); `installa/aggiorna` YACA con manifest costruito in-process e posizione/URL preservate; install da URL con validazione manifest e guardia SSRF (`isAllowedUrl`, solo http/https, `/manifest.json`), dedupe per `transportUrl`, `dryRun`; `aggiorna` manifest con `daVersione/aVersione`; `PATCH` abilita/disabilita (`flags.disabled`) e riordino; `DELETE` con **shrink guard** (`409 addon_collezione_sospetta` se azzera o dimezza la collezione, `force` per superarla); `collezione-ripara` per `addons: null` solo su `conferma: true`; `salute` (manifest raggiungibili, versione remota, aggiornabile); snapshot/ripristino. Ultima collezione buona tenuta in memoria: lettura vuota/403 transitoria non viene scambiata per «collezione vuota», viene ripristinata su Stremio e blocca le scritture.
- **§2 Libreria Stremio via Datastore (`src/stremio/libreriaStremio.js`, rotte `/api/agent/v1/stremio/libreria*`)**: elenco sanificato con `state` (`removed`/`watched`/`inLibrary`), diagnostica riusata da `src/library/diagnostica.js` (`doppio-prefisso`, `tipo-incoerente` con `chiaveSuggerita`, `titolo-ambiguo`, `id-non-risolto`, …), override/ignorati del profilo, filtro `soloSospetti`, paginazione e `diagnostica` con conteggi; `correggi` (`medium`/`tmdbId`) scrive l'item corretto con `DatastorePut` (caso di riferimento `tv:12477` → `movie:12477`) e aggiorna la mappatura locale; `rimuovi` con tombstone `removed: true` e `_ctime`/`_mtime` ISO validi (mai delete fisico) + `ignoraSeme`; `ripara` (date mancanti/corrotte, tombstone senza date, `duration`, `state.season/episode/timeOffset/timeAsPercentage`) con `dryRun`; snapshot/ripristino; `meta` (`datastoreMeta` + `lastStremioSync`).
- **§3 Sotto-profili Stremio (`src/stremio/profiliStremio.js`, feature-detect Supporters)**: `GET /stremio/profili` (`supportati`, `premium`, `profili` con `pin` solo booleano, `collegamenti`), addon per sotto-profilo (sanificati, stessi guardrail/snapshot `addon-profilo`), collegamento profilo YACA ↔ sotto-profilo Stremio (`PUT /api/agent/v1/profilo/profili/:profileId/stremio`, `AddonConfig.profiles[].stremioProfiloId`), clone addon su `duplica` (`stremioProfiloDestinazione`, `append`/`overwrite`). Su account free (solo «Master Profile») tutto risponde `supportati: false` senza errori. `premiumPrefs/*` resta non verificato su account Supporters: forma inattesa ⇒ fallback pulito.
- **Snapshot locali (`src/models/StremioSnapshot.js`, `src/stremio/snapshotStremio.js`)**: prima di ogni scrittura Stremio, con `causa` e `riepilogo` sanificato; `dati` grezzi solo per il ripristino, mai esposti.
- **Test**: `tests/stremioV6Addon.test.js`, `tests/stremioV6Libreria.test.js`, `tests/stremioV6Profili.test.js` (fake backend Stremio in memoria, nessuna chiamata reale). Documentazione in [CURA_AND_AGENT_API.md §4.17](CURA_AND_AGENT_API.md).

### Poster a URL pattern, eviscerazione ERDB, campi meta, cache e cancellazioni (25/12/2026)

Chiusa la mappa `.scratch/poster-e-cancellazioni` (ticket 01–10):

- **Motore di URL pattern arte (ticket 01, Q14–Q18, Q21, Q22)**: nuovo `src/stremio/artPatterns.js` con configurazione **globale sull'account** (`UserAccount.artConfig`), 5 slot (`poster`, `background`, `landscape` → `landscapePoster`, `logo`, `thumbnail`), preset (`pictorium` default con `&fmt=jpeg`, `rpdb`, `top`), placeholder `{x}`, `{x?}`, `{a|b}`, `{shape}`, `{blur}` e regola «placeholder obbligatorio senza valore ⇒ scarta URL ⇒ arte TMDB». UI in `frontend/src/components/settings/ArtProviderSettings.tsx` (`8fa5e4db`).
- **` · ITA` nel nome e via i badge sul poster (ticket 02, Q19–Q20)**: `formattaNomeIta` / `pulisciNomeBase` in `StremioFormatter.js` aggiungono in modo idempotente ` · ITA` al nome (filtro `F.onlyIta` invariato); rimossi `badgeText`, `tlBadge`, `_itaOnlyBadge`, `itaCacheBadge`, `getEpisodeBadgeText`, `shouldApplyEpisodeBadge`. `scripts/push-diff-in-coda.js` riconvertito a invalidare in Redis le pagine `tmdb_catalog:*` colpite da `ita_annotations.diff.json` (`b91325ee`).
- **Eviscerazione ERDB (ticket 03, Q14, Q25)**: rimossi `src/api/staticPosters.js`, `src/posters/{erdb/build,drenaCodaPoster,drenaPoster,gcPosterCache,codaEventi,posterDaEvento,posterIndex,sorgenti,volumeContract,index}.js`, `posterBadgeVersion.js`, `src/assets/fonts/noto-sans.ttf`, `scripts/erdb-builder/`, `ops/yaca-poster-eventi.*`, `ops/yaca-poster-gc.*`, `ops/erdb-legion/`, volume `yaca_erdb_cache` in `docker-compose.yml`, variabili `ERDB_*`, flag `hasGlobalErdb`, rotta legacy `/images/poster/...`, 16 suite di test dedicate (`941448d3`). Nessuna rotta 302 ponte.
- **Campi scheda meta (ticket 04, Q1–Q7)**: nuovo helper condiviso `src/infra/metaFields.js` per `releaseInfo` a intervallo (`2021-2023` / `2021-`), `released` top-level e episodi col fuso del paese alle 20:00, `links` Tier-1 (DuckDB), `behaviorHints.hasScheduledVideos`, `runtime` per le serie e `trailerStreams` (`42783b30`). Voto IMDb (Q8) rimandato.
- **Cache: serve-stale su errore e invalidazione `artConfig` (ticket 05, Q12, Q24)**: `CacheManager` conserva `{v,t,ttl}` fino a `ttl × 2` (`DEFAULT_STALE_FACTOR`) servendo la copia scaduta solo su errore (senza toccare la struttura blob unico della scheda, Q13/Q30); il salvataggio di un `artConfig` modificato invalida le pagine catalogo dell'account via `cache.invalidaCataloghiUtente` (`5acf4691`).
- **Libreria: copertine riscritte al sync (ticket 06, Q25)**: `src/posters/libraryPosterRefresh.js` riscrive al sync gli URL storici `/erdb-poster/` e `/images/poster/` dal pattern arte corrente dell'account (`0c22b08e`).
- **Cancellazioni e residui (ticket 07, 08, 10)**: rimossi ~30 file/route/helper morti a basso rischio (`eabb6ea0`, incluso `public/fiamma_yaca.png` duplicato e codice CSRF client inutilizzato), gli script una-tantum `backfill-cjk-titles.js`, `backfill-runtime-ignoto.js`, `migra-watchhistory-indice-medium.js`, la route `POST /api/configurazione/verifica` + `api.validateTmdbKey` (`211fddc0`), **`scripts/tabula-rasa-profili.js`** (+ test) e i residui `_forceBadgeText` / `EP n` / `ITA n` in `src/anime/airing.js` (mantenendo i cloni `_ita_offset`).
- **Documentazione (ticket 09)**: rimosso `docs/TIMER_POSTER.md`, riscritto corto `docs/EPISODE_BADGES.md`, aggiornati `docs/STREMIO_INTERNALS.md`, `docs/DEPLOYMENT_HOME_SERVER.md`, `docs/FRONTEND.md`, `docs/INDEX.md`, `docs/DUCKDB_ARCHITECTURE.md`, `docs/TESTING_UTILITIES.md`, `docs/CURA_AND_AGENT_API.md`, `docs/CATALOG_LOGIC.md`, `docs/KITSU_MAPPING.md`, `docs/LIBRARY_MODULE.md`, `docs/TIMER_DOPPIAGGI.md`, `README*.md` e lo skill `.agents/skills/yaca-catalog-analyzer/SKILL.md`.

### Handoff v5: anteprima di riga spenta, `riga.nascondi`, libreria override/rimozione/sospette, `titoliDettagli` e `stato`/`origine` in `/istantanee` (25/12/2026)

Chiusa la mappa `.scratch/handoff-v5` (ticket 01–06), nata dal test reale sul pannello di FuegoLAB dopo il rilascio v4 (merge: `f9772934`, `a470304a`):

- **Anteprima di riga spenta (ticket 01)**: `POST /api/configurazione/anteprima` accetta `id` **o `rowId`**; una riga dell'istantanea viva non nel manifest (spenta) o un catalogo manuale disattivato **con titoli salvati** risponde `200` con **`spenta: true`** al top level e card dai `titoli` salvati (cap 20), arricchite via cache metadati (zero TMDB) e con **`anime: boolean`** su ogni card; senza titoli salvati risponde **`409`** con `{ error: { code: 'riga_spenta', message } }` (non più `404 catalogo_sconosciuto`); `type` incoerente resta `400`. `formatPreviewResponse` mette `anime` su tutte le card e `spenta: true` solo quando vero. `GET /api/agent/v1/rows` espone **`anteprimabile: boolean`** per riga (`src/api/configurazione.js`, `src/catalog/previewContract.js`, `src/cura/letture.js`, `tests/v5RigheEAnteprima.test.js`).
- **`riga.nascondi` — 12ª operazione della cura (ticket 02)**: `{ op: 'riga.nascondi', rowId, nascosto?: boolean }` (default `true`), solo righe `origine: motore` e solo se `spenta` (altrimenti `400` azionabile); persiste `Cura.nascoste: [rowId]` + `nascosta: true` sulla riga dell'istantanea; esclusa da `GET /rows`, `GET /state.righe`, manifest (`righeServibili`) e `POST /compile.righe`; `POST /compile` la dichiara in **`righeMotore.nascoste`** (mai in `aggiunte`/`riattivate`) e non la riammette nemmeno se il cluster torna con lo stesso `rowId`. Reversibile con `nascosto: false`, `PATCH /cure` `rimuovi: [{ op: 'riga.nascondi', rowId }]`, `PUT` senza l'op o `cura.svuota`; idempotente; conta nel limite di 60 op/richiesta; non pesa sul tetto delle 24 righe visibili. Resta invariata la garanzia v4 sulle righe spente non nascoste (`src/cura/operazioni.js`, `src/cura/risoluzione.js`, `src/cura/compila.js`, `src/cura/istantanea.js`, `src/cura/models/Cura.js`, `src/cura/models/Istantanea.js`, `src/pool/istantanea.js`, `tests/v5RigheEAnteprima.test.js`).
- **Libreria: override, rimozione, `risoluzioniSospette` e `titolo-ambiguo` (ticket 03)**: nuove rotte `POST /api/profilo/libreria/:itemId/override` (`{ profileId?, medium?, tmdbId?, a?, motivo? }` → `{ success, profileId, da, a, motivo, il }`, salva `ProfileSeedRule` `kind: 'override'`) e `DELETE /api/profilo/libreria/:itemId` (soft-delete `removed: true` + `ignoraSeme` `motivo: 'rimosso-da-libreria'`, accetta anche chiavi canoniche via `trovaItemLibreriaCanonico`, `profileId` altrui → `404`). `GET /api/profilo/libreria` accetta `?profileId=`, mostra `override: { da, a, motivo, il }` e `risoluzione: { ok: true, override: true }`. Aggiunto **`risoluzioniSospette`** in `GET /api/agent/v1/state` (`[{ itemId, rawItemId, titolo, motivo, chiaveSuggerita?, alternative?, ignorato? }]`). Nell'ingest Stremio `LibrarySyncService.rilevaTitoliAmbigui` (`src/library/diagnostica.js`) marca i titoli normalizzati con ≥ 2 identità canoniche distinte come `risoluzione: { ok: false, motivo: 'titolo-ambiguo', alternative: [...] }` in `UserLibraryItem.risoluzione`. Documentato che `ignora_seme` lascia l'item visibile in libreria e lo cita in `risoluzioniSospette` con `ignorato: true` (`src/api/profilo.js`, `src/library/diagnostica.js`, `src/library/reader.js`, `src/library/models/UserLibraryItem.js`, `src/library/ingestion/LibrarySyncService.js`, `src/cura/letture.js`, `tests/v5LibreriaOverrideSospette.test.js`).
- **Dettagli dei titoli serviti (ticket 04)**: `GET /api/agent/v1/rows?dettagli=1` aggiunge **`titoliDettagli: [{ chiave, tmdbId, medium, titolo, anno, generi, voto, anime }]`** e **`titoliTotale`** tramite un'unica chiamata a `leggiMetaSemiBatch` per tutte le righe (zero TMDB); titolo senza chiave valida → campi `null`/`generi: []`/`anime: false`, mai errore; `anime` anche nelle card dell'anteprima (`src/cura/letture.js`, `src/catalog/previewContract.js`, `tests/v5RigheEAnteprima.test.js`).
- **Minori (ticket 05)**: confermato con test che `GET /api/agent/v1/rows` di una riga `spenta` espone comunque `titoli` e `semiChiavi`; `GET /api/agent/v1/istantanee` espone `stato` e `origine` su ogni riga come `/rows` (fallback `accesa`/`motore`) (`src/cura/compila.js`, `tests/v5RigheEAnteprima.test.js`).

Documentazione aggiornata in [CURA_AND_AGENT_API.md](CURA_AND_AGENT_API.md).

### Handoff v4: lineage cluster motore, versione/migrazione separate, cura in delta, ricerca titoli film+serie, semi ignorati/override/libreria e metadati semi (25/12/2026)

Chiusa la mappa `.scratch/handoff-v4` (ticket 01–08), nata dal secondo test utente reale sul profilo «Film e serie» (merge: `d9c3cf54`, `fadeb7e9`, `f71a36c9`, `658aa35e`):

- **Cluster motore — lineage e diff (ticket 01)**: `riconciliaRigheDettaglio` riconcilia per stesso medium con priorità `jaccard ≥ 0.5 → lineage → nome → seme`; l'intento (`stato`/`nome`/`ordine`) viene ereditato e applicato subito (una riga spenta non torna accesa da sola). `POST /compile` espone `righeMotore: { aggiunte, rimosse, riattivate, spente }`, `righeCambiate` con `azione: "rigenerata"`, `righeMotoreNonRispettate: [{ rowId, nome, statoRichiesto, esito }]` e `migrazioniRighe` (persistite nell'istantanea ed esposte anche in `GET /istantanee`). `riga.togli` su riga motore resta idempotente (`src/cura/istantanea.js`, `src/cura/compila.js`, `src/cura/models/Istantanea.js`, `tests/lineageEAddendumV4.test.js`).
- **Versione e migrazione separate + storico (ticket 02)**: `Cura` aggiunge `revisioneMigrazione`, `migrazione { il, da, a }`, `ultimaScrittura { origine, il }` (`agente` con Bearer, `pannello` con cookie) e `storico` (max 50 voci). La migrazione automatica in `compila.js` **non incrementa più `versione`**. `GET /cure` espone `migrazione` e `ultimaScrittura`; `409 conflitto_versione` include `versioneAttuale`, `origine`, `aggiornataIl`, `soloId`, `operazioniCambiate`. Nuova rotta `GET /api/agent/v1/cure/storico?limit=20` (`src/cura/models/Cura.js`, `src/cura/cura.js`, `src/cura/errori.js`, `src/api/agent/index.js`, `tests/versioneECuraDeltaV4.test.js`).
- **Cura in delta e limite 60 (ticket 06)**: nuova rotta `PATCH /api/agent/v1/cure` con `{ expectedVersion?, aggiungi?, aggiorna?, rimuovi?, ordina?, profileId? }` applicato dal server atomicamente (`rimuovi → aggiorna → aggiungi → ordina`) con validazione come `PUT` (`PUT /cure` resta sostitutivo). `OPERAZIONI_PER_RICHIESTA_MAX` alzato da **30 a 60**; `riga.aggiungi` + `riga.unisci` nella stessa richiesta funzionano (`src/cura/limiti.js`, `src/cura/cura.js`, `src/api/agent/index.js`, `tests/versioneECuraDeltaV4.test.js`).
- **Addendum `riga.semiMotore` e `righeOrfane` (ticket 07)**: `togli` di un seme presente nella riga viva ma non risolvibile nell'indice (es. `movie:79788`) è ora accettato; `GET /cure` omette gli array vuoti (`aggiungi: []` / `togli: []`); la ri-validazione di `riga.semiMotore` già accettate è idempotente; `expectedVersion` è controllata prima della validazione semantica; `righeOrfane` esclude le righe agente rimosse esplicitamente con `riga.togli` (`src/cura/semi.js`, `src/cura/operazioni.js`, `src/cura/risoluzione.js`, `src/cura/cura.js`, `src/cura/istantanea.js`, `tests/lineageEAddendumV4.test.js`).
- **Ricerca titoli: film e serie, forma unica, prestazioni (ticket 03)**: `GET /api/ricerca?tipo=titolo` interroga `movie` e `series` in parallelo su indice locale + TMDB (`/search/multi` o `/search/movie`/`/search/tv`), accetta `medium=movie|series` (400 se non valido), garantisce la forma unica `{ id: "tmdb:<id>", tmdbId, type: "movie"|"series", name, releaseInfo?, poster?, vote_average? }` (scartando `person`), deduplica per `${type}:${tmdbId}` anteponendo match esatti/prefissi, usa cache `ricerca_titolo` (L1 5 min + Redis) con singleflight e timeout TMDB dedicato di 4 s (`src/api/ricerca.js`, `src/ricerca/door.js`, `src/ricerca/registry.js`, `src/ricerca/fusione.js`, `tests/ricercaTitoliTicket03.test.js`).
- **Semi ignorati, override di medium, libreria normalizzata e ingest Stremio (ticket 04)**: nuovo modello `ProfileSeedRule` (`kind: 'ignora' | 'override'`), rotte `POST/DELETE /api/agent/v1/signals/ignora` e `POST /api/agent/v1/signals/override`. `GET /seeds` e `GET /state` espongono `ignorati: [{ chiave, titolo, motivo, il }]`; `raccoltaSemi` applica prima gli override e poi esclude gli ignorati. `GET /api/profilo/libreria` normalizza `itemId` canonico (`movie:<id>`/`tv:<id>`) con `rawItemId`, `tmdbId`, `medium`, `fonte` e `risoluzione: { ok, motivo? }`. Fix `LibrarySyncService.classifySyncItemType` (non sovrascrive `movie` con `anime`) e `identity.normalizeLibraryId` (collassa i doppi prefissi) (`src/library/models/ProfileSeedRule.js`, `src/library/signals.js`, `src/api/profilo.js`, `src/library/ingestion/LibrarySyncService.js`, `src/library/identity.js`, `tests/v4SemiIgnoraOverrideLibreria.test.js`).
- **Metadati dei semi nelle letture (ticket 05)**: `GET /seeds?dettagli=1` (o `arricchisci=semi`) aggiunge `generi`, `anno`, `voto`, `anime`; `GET /rows?dettagli=1` aggiunge `semiDettagli`; nuovo endpoint batch `POST /api/agent/v1/semi/dettagli` (max 100 chiavi) con cache in memoria TTL 5 min invalidata al cambio di `indice.identita()`, zero chiamate TMDB (`src/cura/letture.js`, `src/api/agent/index.js`, `tests/v4MetadatiSemiLetture.test.js`).

Documentazione aggiornata in [CURA_AND_AGENT_API.md](CURA_AND_AGENT_API.md).

### Handoff v3: `rowId` stabili, cataloghi manuali, dedup+metriche, `riga.semiMotore`, duplica profilo e `WatchHistory` per medium (24/12/2026)

Chiusa la mappa `.scratch/handoff-v3` (ticket 01–07 e 09), nata dal primo test utente reale dell'agente esterno:

- **`rowId` stabili, riconciliazione e `400` espliciti (ticket 01)**: `catalog_id` / `rowId` delle righe del motore ora è `yaca_<sha1(semi ordinati)[:10]>_<medium>` (`_catalog_id_stabile` in `services/graph/interessi.py`), con `seme_forte` esposto come metadato (`int | null`) fuori dall'id. La guardia anti-duplicato dei blueprint resta storica separata dall'hash (`756195c0`). Alla compilazione `riconciliaRighe` (Jaccard ≥ 0.5, matching 1-a-1 per medium) migra automaticamente le operazioni della cura salvate (`versione+1`) e restituisce `migrazioniRighe` e `righeOrfane`. `riga.ordina`/`riga.stato`/`riga.rinomina` con `rowId` sconosciuto rispondono `400 richiesta_non_valida` con «Rileggi GET /rows e riprova.». `isHeroCatalogId` resta compatibile con i vecchi id numerici (`c1b36b88`, `355415d0`, `756195c0`, `5463bf71`).
- **Catalogo manuale via API + anteprima esplicita (ticket 02, §8a)**: aggiunte `GET/POST/PATCH/DELETE /api/agent/v1/cataloghi-manuali` con contratto vincolante sugli id tipizzati (`movie:<id>` / `tv:<id>` o `{ tmdbId, medium }`, mai numeri nudi), `id` stabile `creazione_<nanoid(10)>`, comparsa in Esplora gruppo `creazioni`, serving in ordine dato via `CatalogRouter.serveCatalogoManuale` senza passare dal motore. In `POST /api/configurazione/anteprima`: id sconosciuto → `404 non_trovato`, `type` invalido/incoerente → `400 richiesta_non_valida` (`98dafab7`, `427c908f`, `809ce121`, `e4cd4ff8`).
- **Dedup tra righe e metriche per riga (ticket 03, §8c)**: `POST /api/agent/v1/compile` accetta `opzioni: { dedupRighe: true }` (default `false`); un titolo compare una sola volta nella riga più prioritaria, le righe svuotate si omettono e `ordine` è rinumerato. Ogni riga espone `metriche: { titoli, giaVisti, duplicatiConRighePrecedenti, punteggioMin, punteggioMax }` e la risposta porta `duplicatiRimossi`; metriche esposte anche in `GET /istantanee` e `POST /istantanee/:id/attiva` (ripiego dichiarato per istantanee vecchie: ricalcolo con `giaVisti: 0`) (`d06b110c`, `ced285be`).
- **`riga.semiMotore` (ticket 04)**: nuova operazione (11ª della lista chiusa) `{ op: "riga.semiMotore", rowId, aggiungi?, togli? }` con soli semi tipizzati `movie:<id>` / `tv:<id>` (1..20 semi, validazioni identiche a `riga.semi`), esclusiva per righe del motore (`riga.semi` resta solo-agente). La riga resta `origine: 'motore'` con `catalog_id` = `rowId`, inviata come gruppo dichiarato (`d06b110c`, `ced285be`).
- **Duplica profilo e verifica `PATCH` tipo sul profilo attivo (ticket 05, §8b)**: aggiunta `POST /api/profilo/profili/:profileId/duplica` (`{ nome, ereditaSemiDa?, tipo?, emoji? }`) che crea un profilo nuovo non attivo e, con `ereditaSemiDa`, copia solo i documenti `WatchHistory` del sorgente (watchlist dell'account, cura e istantanee non copiate; profilo `bambini` isolato). Verificato `PATCH /api/profilo/profili/:profileId { tipo }` anche sul profilo attivo con guardia idempotente `tipoPrima !== tipoScelto` per non cancellare le istantanee a parità di tipo (`be3146a5`, `660f6fe1`).
- **`WatchHistory` per medium (ticket 06)**: indice unico aggiornato a `{ owner: 1, context: 1, tmdbId: 1, type: 1 }`, helper `chiaveCronologia(type, tmdbId)` in `src/library/reader.js`, script di migrazione fail-closed `scripts/migra-watchhistory-indice-medium.js` (dry-run di default, `--apply` per eseguire). `movie:1420` e `tv:1420` convivono come due documenti distinti (`85303d53`, `022e66cc`, `219b6f41`). **Ticket 10** (emerso dalla verifica viva): `raccoltaSemi` in `src/cura/semi.js` è ora indicizzata per **chiave canonica** `movie:<id>`/`tv:<id>` invece che per `tmdbId` numerico — `movie:1420` e `tv:1420` convivono anche in `/seeds`, nei conteggi di `/state` e nel payload verso il motore (il `1420` numerico in cura resta `400` «Seme ambiguo») (`1e93c803`, `58b3c238`).
- **Segnali ambigui → `400` (ticket 07)**: `POST/DELETE /api/agent/v1/signals` con `tmdbId` numerico ambiguo (esiste sia come film sia come serie nell'indice) rispondono `400 richiesta_non_valida` con messaggio `«id ambiguo: … usa tv:<id> o movie:<id> (o il campo medium).»`; chiavi tipizzate e `medium` restano autoritativi, gli id non ambigui funzionano come prima (`85303d53`, `022e66cc`, `219b6f41`).

Documentazione aggiornata in [CURA_AND_AGENT_API.md](CURA_AND_AGENT_API.md).

### `medium` esplicito su semi, righe, cure, `/auth`, `/signals` e meta Tier 1 (24/12/2026)

Chiusa la mappa `.scratch/medium-esplicito` (ticket 01–08): TMDB condivide gli id numerici fra film e serie (es. `1420` = *Breakfast on Pluto* film / *New Girl* serie), quindi l'API dell'agente ora trasporta il medium in modo esplicito senza cambiare il contratto di `POST /scaffali`.

- **`GET /api/agent/v1/seeds`**: ogni voce di `semi` espone `medium` (`movie` | `series`) e `chiave` (`movie:<id>` | `tv:<id>`); nel ramo di fusione cross-medium di `raccoltaSemi`, `medium`, `chiave` e `sorgente` seguono il segnale vincente (`PRECEDENZA_SEGNALE`, poi `peso`, poi `at`) (`src/cura/semi.js`, `src/cura/letture.js`).
- **`GET /api/agent/v1/rows` (e `/compile`, `/istantanee/:id/attiva`)**: esposto `semiChiavi` allineato per lunghezza e ordine a `semi`, con ripiego dichiarato `chiaveDaMedium` per le istantanee vecchie (`src/cura/istantanea.js`).
- **`PUT /api/agent/v1/cure`**: ammessi semi tipizzati (`movie:<id>` | `tv:<id>`) accanto ai numeri in `riga.aggiungi.semi`, `riga.semi.aggiungi/togli`, `riga.separa.semi` e `riga.sposta.seme`. Precedenza per il numerico: unico seme del profilo ⇒ quello, entrambi ⇒ `400` «Seme ambiguo», altrimenti indice `movie` → `tv`, altrimenti `400`. Il seme tipizzato è autoritativo (nessun ripiego sull'altro medium). Duplicati controllati sulla chiave canonica (`400` dichiarato). `GET/PUT /cure` restituiscono le operazioni nella forma inviata; `idSepara` mantiene la formula storica per soli numeri e usa prefisso `v2|` su chiavi canoniche ordinate se almeno un seme è tipizzato (`src/cura/operazioni.js`, `src/cura/risoluzione.js`, `src/cura/semi.js`, `src/cura/cura.js`, `src/cura/compila.js`).
- **`POST/DELETE /api/agent/v1/signals`**: accettano `tmdbId` come chiave tipizzata (`"tv:1420"`) o un campo `medium` esplicito (`movie` | `series` | `tv`), autoritativo sull'indice e sul `doc.type` aggiornato (la convivenza reale di due documenti `movie` e `tv` per lo stesso `tmdbId` richiede ancora la migrazione dell'indice di `WatchHistory`) (`src/library/signals.js`, `src/api/agent/index.js`).
- **`POST /api/agent/v1/auth`**: `profiles[]` passa da `vistaProfilo` e restituisce `tipo` normalizzato e `attivo` booleano vero solo per il profilo attivo, senza seconde letture Mongo (`src/api/agent/index.js`, `src/profile/anagrafica.js`).
- **Scheda meta Tier 1 e cache `meta_v3`**: `getDuckDbMetaDetails` valorizza `genres` (nomi), `runtime` (solo film, forma `"139m"`; omesso per le serie) e `trailers` (`[{ source, type: 'Trailer' }]` quando `trailer_key` è presente); il namespace della cache passa da `meta_v2` a `meta_v3` registrato in `src/cache/index.js` (`src/indice/duckDbProvider.js`, `src/stremio/meta.js`, `src/cache/index.js`).
- **`rowId` del motore**: confermato il `400 richiesta_non_valida` dichiarato quando un'operazione nomina un `rowId` del motore scomparso dall'istantanea viva (nessuna modifica all'istantanea); il `rowId` del motore può cambiare fra compilazioni al variare del seme rappresentativo, quindi l'agente legge `GET /rows` prima di scrivere la cura (`tests/curaModulo.test.js`).

Documentazione aggiornata in [CURA_AND_AGENT_API.md](CURA_AND_AGENT_API.md).

### Cura della home e API dell'agente esterno (ticket 07–22 di `cura-e-api`)

**L'accesso.** `POST /api/agent/v1/auth` verifica la chiave Stremio contro Stremio, trova l'account (mai creato) e conia un **token proprietario** (in chiaro solo nella risposta; in `agenttokens` il `sha256`, con etichetta, ultimo uso a bassa frequenza, revoca). Il token viaggia come `Bearer` e `richiedeSessione` lo accetta accanto al cookie del frontend: un solo posto per l'identità. Tutto sotto `/api/agent/v1` vive dietro `AGENT_API=on` (spento ⇒ 404) (`src/api/agent/index.js`, `src/api/middleware/sessione.js`, `src/models/AgentToken.js`).

**La cura, la compilazione, l'istantanea.** La cura è una lista chiusa di dieci operazioni per profilo (`GET/PUT /cure`, `expectedVersion` ⇒ 409 sul conflitto): scriverla non tocca la home. `POST /compile` chiama il motore in modo sincrono, una alla volta per profilo, e mette online una **istantanea** (le righe con i titoli dentro; una sola viva, le ultime 10 conservate, `POST /istantanee/:id/attiva` torna indietro). Limiti dichiarati in un posto solo: 24 righe, nome 32 caratteri, 20 semi per riga, 30 operazioni per richiesta, 20 s di tetto alla compilazione (`src/cura/`). Letture: `GET /state` (forma compatta), `GET /seeds` (peso, data, **sorgente**), `GET /rows`; nessuna chiamata al motore sul percorso di lettura (`src/cura/letture.js`).

**Il motore.** `POST /scaffali` accetta `gruppi: [{riga, nome, semi}]` — «questi semi sono una riga, si chiama così»: i semi dichiarati escono dal clustering automatico, le righe dichiarate stanno sopra il budget `n`; senza `gruppi` la risposta resta identica bit-per-bit (`services/graph/servizio.py`, `services/graph/interessi.py`).

**La home servita.** Con una istantanea viva (e `AGENT_API=on`) il manifest dichiara le righe dell'istantanea, nell'ordine dato, e i cataloghi servono solo quei titoli; l'id dell'istantanea entra nella chiave di cache solo quando esiste (`src/pool/istantanea.js`, `src/stremio/shelvesResolver.js`, `src/cache/shelfKey.js`).

**I fatti dell'agente.** `POST/DELETE /signals` scrive e toglie segnali (`loved | liked | negative | watched`) con `source: 'agent'` nella cronologia del profilo; una sync Stremio successiva non li cancella e, sullo stesso titolo, vince il segnale più forte. La **scala di precedenza è una sola** (`src/library/signals.js`, importata da `ProfileBuilder`), e `/seeds` dichiara per ogni seme la provenienza (`agent | stremio | manuale`) del segnale più forte (`src/library/signals.js`, `src/library/seeds.js`, `src/cura/semi.js`).

Il distillato delle regole che valgono è in [CURA_AND_AGENT_API.md](CURA_AND_AGENT_API.md).

### I profili tornano persone (ticket 01–06 di `cura-e-api`)

**Il modello.** Un account ha **più profili**, ognuno una persona intera (storia, cursori, cataloghi attivi) con un `tipo: 'generale' | 'anime' | 'bambini'`. `film` e `serie` non sono più caselle: il tipo `generale` serve entrambi i medium. Le leve (medium, politica anime, kids, isolamento dei semi) sono **uscite** di `derivaLeve(tipo)` (`src/profile/tipo.js`), non più booleani scritti a mano: `settings.typeSelectors` e `settings.kidsMode` spariscono. `generale` include gli anime; `anime` restringe l'uscita e non perde i semi; `bambini` isola anche i **semi** (la libreria dell'account non diventa mai un suo seme). Gli id dei profili sono `nanoid` opachi: l'id speciale `global` non esiste più, e un account nuovo nasce con un profilo «Generale» (`src/models/AddonConfig.js`, `src/models/UserConfig.js`, `src/profile/door.js`, `src/profile/context.js`).

**Via le cinque modalità.** `MODI_ABILITATI` e il suo cablaggio sono rimossi (flag, `src/profile/modo.js`, `src/profile/attivazioneModi.js`, le rotte `/api/profilo/modi`). I cataloghi attivi sono del **profilo** (`profile.catalogs`: campo assente = seed di default, array vuoto = niente), non più `config.cataloghi[modo]`; i cursori pure (`profile.sliders`). La chiave della cache scaffali è l'id del profilo, senza `::modo`, e `buildShelfCacheKey` non ha più il campo `modo` (l'id dell'istantanea entrerà solo quando esisterà, ticket 16). La cronologia torna per profilo (`contestoCronologia`), la sincronizzazione Stremio fa **fan-out** su tutti i profili dell'account con la guardia di un documento per (titolo, profilo) e contatori `$max` (`src/cache/shelfKey.js`, `src/library/reader.js`, `src/profile/ProfileBuilder.js`, `src/profile/cataloghiDefault.js`, `src/profile/cataloghiEsplora.js`, `src/stremio/manifest.js`, `src/stremio/fingerprint.js`, `src/pool/index.js`).

**Anagrafica profili.** Nuove rotte con sessione e proprietà verificata: `GET/POST /api/profilo/profili`, `PATCH/DELETE /api/profilo/profili/:id`, `POST /api/profilo/profili/:id/attiva`. L'ultimo profilo non si elimina (400), il tipo si può cambiare, un `profileId` di un altro account è 404 (`src/profile/anagrafica.js`, `src/api/profilo.js`).

**Tabula rasa.** Nessuna migrazione: `scripts/tabula-rasa-profili.js` (dry-run di default, `--apply` per eseguire) butta le collezioni del modello superato — `addonconfigs`, `tasteprofiles`, `watchhistories`, `profileuistates`, `userlibraryorders`, `recommendationimpressions` — e lascia credenziali e libreria: al login l'account riparte dal profilo «Generale».

## [Novembre – Dicembre 2026]

### Cataloghi in modalità, watchlist disattivabili e ordinamenti coerenti

> **Superata il 23/12/2026** dal ticket 02 della mappa `cura-e-api`: `MODI_ABILITATI`, `config.cataloghi[modo]` e `src/profile/modo.js` non esistono più (profili-persone, `profile.catalogs`, tipo `generale | anime | bambini`). Voce storica.

**Manifest (`MODI_ABILITATI=1`).** `config.cataloghi[modo]` è l'unica verità dei cataloghi attivi: il manifest non filtra più gli scaffali hero con i vecchi `selectedPresets` statici (`yaca_mondi_*`) né ricade su «mostra tutte le righe» quando l'intersezione è vuota. Chiave della modalità **assente** = seed di default (watchlist applicabili in testa, scaffali correnti del grafo per slot, preset legacy mappabili); array **vuoto** = niente attivo. Le due ricerche restano fisse in testa, poi l'ordine utente di `cataloghi[modo].ordine`. Le tre watchlist sono voci normali della whitelist (seed in testa, disattivabili e riordinabili). Il primo toggle materializza il seed effettivo e poi applica +/-1 (`src/profile/cataloghiDefault.js`, `src/stremio/manifest.js`, `src/profile/cataloghiEsplora.js`, `src/profile/modo.js`).

**Ordinamento Stremio.** `preset_new_series_eps` non è più ordinabile e ordina in SQL su `last_air_date DESC NULLS LAST, id ASC` prima di `LIMIT/OFFSET` (rimosso `applyCatalogSpecialOrdering` post-slice; colonna `last_air_date` aggiunta anche allo schema di fallback DuckDB). Il menu `sortBy` dipende dal tipo: le serie non espongono più «Incassi» (nessun fallback silenzioso a popolarità). Le creazioni con `testo`/`intenti` applicano davvero `sortBy`, che vince anche sul multi-blocco (consensus+popolarità solo di default). «Solo in italiano» viene normalizzato a `onlyIta: true` + `sortBy: 'popularity.desc'` canonico con extra ripulito da `lingua`: `sortBy=Solo in italiano` e `lingua=Solo italiano` condividono la stessa chiave di cache (`src/catalog/catalogSorting.js`, `src/stremio/catalogHandler.js`, `src/ricerca/compilatore.js`, `src/ricerca/registry.js`, `src/stremio/providers/AiDiscoveryProvider.js`).

### Il nome è un predicato a firma: i giri 8-13 di «tema-prima» (16/12/2026)

La sequenza «tema-prima» porta il banco di prova (40 profili sintetici da 180 semi, più il profilo
reale `REOZrGNRr3`) dal **26,2% di righe sbagliate** del giro 0 al **1,7%** del giro 13, con le
buone dal 16,4% al **71,4%** (591 righe, 5 valutatori in cieco, verdetti riga per riga).
Fermi restando il grafo `W`, `engine.raccomanda_multi` e `U(r)` (non toccati), offline, CPU,
deterministici.

**Il predicato a firma (CNF).** Ogni parola del nome è un predicato sulle *firme* del titolo
(`tassonomia.prova_del_nome` → `conferme_del_nome`): generi (`GENRE_MASK`, 27 generi TMDB in un
uint32 in `metadati-canone.npz`), keyword (`kw-tfidf`), anno, tono, `PAESE`/lingua (`almeno uno` /
`nessuno`), `ANIME`, adulto, regista/studio. Un titolo che viola una clausola `forbid_*` è FALSE
hard. Il **cancello è a 4/5** in testa (`RIGA_TESTA_MIN=4`, +1 ignoto ammesso), finestra 12 con ≥8
TRUE e ≤4 ignoti, `RIGA_LEN_MIN=8`; la coda oltre `L*` entra solo se TRUE (0 FALSE su tutta la
lista servita).

**Generazione per concetto.** Il correlation clustering è una partizione disgiunta (un seme → un
gruppo): i **blueprint** per concetto la rompono — 28 concetti strutturali (`strutturali.py`,
`x-struct.npz`: generi, keyword, paesi, lingue, anime, studio) più i blueprint keyword dalla
tassonomia, con PPR **proiettata** sui titoli conformi (1,0/0,75/0,35/0 per i keyword; 0/1 per i
concetti strutturali) e gate di massa (`MASSA_PPR_MIN=0.08`). La proiezione di un concetto
strutturale non propaga ai vicini non conformi: `T_struct` è esaustiva (+90 righe, purezza
invariata).

**Il nome.** Una definizione unica di tema (`tema_riga`), il verificatore unico
(`conferme_del_nome`), lift di quartiere come gate del nome (`lift-etichette.json`: contenuto ≥5,
ambientazione ≥15), `broad` non esce nudo (`broad-specific.json` + `conflict-map.json` + Width
Index `width-index.json`), famiglie semantiche (un nome per famiglia, un nome per profilo), ordine
canonico dei composti, nomi ≤32 caratteri. Niente faccette temporali (`FACCETTE_ERA_ATTIVE=False`),
niente `TitleCoer` (`TITLECOER_ATTIVO=False`, AUC 0,615 in hold-out), niente Profile Lift
(`PROFILE_LIFT_ATTIVO=False`, non conferma in 6/91 righe): tutti e tre misurati e spenti.

**Il giro 11 e il ticket 46.** I concetti strutturali nuovi (paesi, lingue, anime) non vedevano le
proprie clausole in testa: 398 violazioni indipendenti, 63,5% B / 10,4% S. Il ticket 46 le rende
obbligatorie su ogni titolo della testa (`anime`, `languages`, `forbid_languages`, `countries`,
`forbid_countries`, `req_genres`, `forbid_genres`, `req_keywords`, `forbid_keywords`) e aggiunge
`anime=True` a *Anime sportivi*: 0 violazioni, 37/37 sbagliate chiuse, 671 righe, 72,6% B / 3,0% S.

**Il giro 13 (47-50).** I paesi di produzione completi nel sidecar (`tmdb-lingue.json`:
`[lingua, [paesi…]]`, prima ne perdeva uno per costruzione: `forbid_countries={US}` non poteva
scattare sulle coproduzioni GB/US); clausole strette su *Boys' Love (BL)* (lingue asiatiche),
*Documentari sportivi*, *Fantasmi*, *Clown*, *Commedie natalizie*; sync delle patch g11 sul ramo
`tema` (spente `based on manga`, `shounen`, `seinen`, `shoujo`, `nazi`, `nazi occupation`);
famiglie semantiche; `min_semi` adattivo sul bacino (2/3/4) e semi dello stesso medium;
`medical_drama` allargato a 16 keyword + due concetti nuovi (*Fantascienza e avventura*,
*Intelligenza artificiale*); Stadio A «struttura ok + ≥4 vicini nei primi 12» (il tag mancante non
è una violazione). Risultato: **71,4% B / 26,9% V / 1,7% S** su 591 righe, 0 violazioni
indipendenti, 0 FALSE su 18.848 titoli serviti, latenza media ~0,9-1,1 s.

**Tentativi misurati e RESPINTI (documentati, non nel codice).** L'espansione delle keyword coi
sinonimi del grafo gerarchico (`src/data/hierarchical_graph.json`, 6.104/16.944 keyword):
V1 sulla generazione (513 righe, −78, righe fuse), V2 anche nel gate (4.350 FALSE, rumore 50% su un
campione di 30 titoli ammessi solo per sinonimo), V3 ristretta ai semi orfani (580 righe, −0,8 pt
di copertura, 1 solo orfano assorbito su 29 e con un sinonimo sbagliato: `seinen` → `isekai`).
I flag `KW_SINONIMI_*` non esistono più; gli script e i report stanno in
`.scratch/tema-prima/` (`tentativi-sinonimi/`). Dallo scontro è uscito un fix vero e tenuto:
`sh.anime` si rilegge dalla testa servita dentro `_filtra_riga_12` (era stantio dopo una fusione:
33 FALSE su una riga nel giro 14).

### La finestra 12, i decenni esatti e il pool in `assigned` (giro 7, 15/12/2026)

Settimo giro di «tema-prima» (ticket 28, 29, 30). Il cancello guardava **5** titoli mentre i
valutatori ne vedono **12**: le posizioni 6-12 si riempivano di titoli che il nome li smentiva.

**Finestra 12 (M1).** Dopo la nomina ogni riga servita passa un filtro hard
(`interessi.filtra_finestra_12`, funzione pura): nei primi 20 titoli i FALSE espliciti — quelli che
non portano il nome — si **tolgono** (non si riordinano), i titoli senza metadati restano (UNKNOWN,
esclusi dal denominatore), e sui primi 12 servono `FINESTRA_12_MIN_TRUE` (8) TRUE, al massimo 4
UNKNOWN, **0 FALSE**. Sotto `RIGA_LEN_MIN` (8) titoli la riga muore invece di riempirsi di coda. Il
filtro si ripete dopo la fusione per impronta, che riscrive i titoli. Le righe ripescate (ticket 08)
sono l'eccezione dichiarata. Misurato sul banco dei 40 profili: `Purity@12` media **100%** (min
91,7%), `tail_leak` 1 riga su 552.

**Decenni esatti (M3).** `QUALIFICATORI` non ha più `anni 2000 = 2000-2014` né un solo `anni '80-'90`
(vent'anni): sono cinque decenni di calendario esatti (`anni '80`, `'90`, `2000`, `2010`, `recenti`
≥ 2020). Audit sul banco: **0** titoli fuori decennio su 145 righe qualificate.

**Doppioni e conflitti (M4).** La dedup del pool guarda anche la **finestra 12**
(`POOL_MAX_CONDIVISI_12` = 2, board `BOARD_MAX_CONDIVISI_12` = 1) e i blueprint in conflitto
(containment ≥ 0,40 dall'artefatto del ticket 28) non pagano due colonne PPR.

**`broad` non esce nudo (M5).** Un concetto `broad` nello strato (prevalenza > 7%, coerenza interna
sotto il 30° percentile, o ruolo demografico) non può essere il nome di una riga senza qualificatore:
restano le faccette (`· anni '80`, `· cupi`) e i composti.

**Latenza (M6).** La faccetta **riusa il vettore PPR del padre** (una colonna per camminata, non per
riga) e `BLUEPRINT_MAX` scende da 64 a 32: da **3.040 ms** a **1.801 ms** per chiamata sul banco
(80 chiamate, 40 profili × 2 medium).

**Artefatti offline (28).** `services/graph/upstream/titlecoer-conflict-broad.py` produce
`x-concept-clean.npz` (stessa forma di `kw-tfidf`), `conflict-map.json` (604+321+902+436 coppie in
conflitto nei quattro strati) e `broad-specific.json` (223/114/203/126 concetti `broad`), più
`titlecoer-manifest.json` con i sha256. **`TitleCoer` è spento per default** (`TITLECOER_ATTIVO =
False`): l'hold-out da 200 coppie etichettate a mano non lo promuove (AUC 0,615; il punto operativo
che tiene le vere perse sotto il 10% rimuove il 6% delle incidentali contro il 70% chiesto). Il
**guardrail di forma** resta, ma si appoggia a un tag keyword (`documentary`) e non a un campo
genere: è dichiarato come **proxy** e non si conta fra i guadagni.

**Superficie (30).** `POST /scaffali` con `board_giorno` restituisce **due chiavi**: `scaffali` (la
board 6+6 di oggi, quella che il manifest dichiara) e `pool` (l'intero pool verificato). Il client
Node (`src/pool/index.js`, `righeDelGrafo`) indicizza **tutto il pool** in `assigned[catalog_id]`,
così un manifest in cache da 2-5 giorni trova ogni `catalog_id` popolato. Protocollo di misura
doppio (board + pool) in `docs/PROTOCOLLO_DOPPIO_GIRO7.md`. **La cache delle liste è fredda**:
`parametri.impronta()` cambia (nuovi parametri del giro 7).

### La firma strutturale: il regista e lo studio come prova del nome (14/12/2026)

Quarto giro di «tema-prima» (ticket 21). Il problema non era la regola, erano i dati: TMDB **non**
tagga i film Ghibli come `hand drawn animation`, quindi sulla riga di *Totoro*, *Mononoke* e *Il
ragazzo e l'airone* il nome *Animazione d'autore* non era verificabile con l'evidenza disponibile, e
la riga si chiamava **«Anime»** — il formato al posto del concetto. Ma il **regista** (`DIR`, già nel
canone) e lo **studio** (`production_companies`, solo nei Parquet grezzi) sono fatti esatti: la voce
ora si prova con uno dei due.

**`TaxonomyEntry` ha `directors` e `companies` (id TMDB), e il predicato è una disgiunzione
tipizzata.** La struttura (medium/anime/adulto/lingua/paese) resta obbligatoria; poi serve **almeno
una prova** fra keyword/`firma` (≥ `min_confidence`), regista in lista, studio in lista. La `firma`
non è più un rifiuto definitivo: è la prova del canale keyword. Un solo film Ghibli in mezzo a
cinque non fa una riga «Animazione d'autore»: la soglia strutturale è la stessa `min_confidence`
(0,50) dei membri.

**Il sidecar `graph/data/tmdb-studi.json` (2,25 MB, sha256 `79c353ed…`).** Prodotto da
`services/graph/upstream/estrai-studi.py` dai Parquet (76.433 voci delle 76.497 del canone, 72.456
con almeno uno studio, 45.813 studi distinti), formato `{"manifest": {versione, sha256 del payload,
conteggi}, "studi": {"movie:129": [company_id, …]}}`, letto da `canon.studi()` **per riga** del
canone. Stesso patto di `tmdb-lingue.json`: è un artefatto del modulo (esiste anche nel container) e
se manca lo si dichiara una volta, senza proxy inventati. **I registi non hanno un sidecar**: `DIR`
è già nel canone, un artefatto in più sarebbe una seconda verità da tenere allineata.

**La verifica del nome accetta il fatto (ticket 20 esteso).** `conferme_strutturali` conta i titoli
della testa con la **stessa regola di maggioranza** (`confermato`: 3 su 5) e lo **stesso predicato
ternario** (un titolo senza keyword né regista né studi è un'ignoranza, non un no), e conta solo i
primi `RIGA_TESTA_N` (5) titoli: un fatto che si vede all'ottavo titolo non conferma un nome che
l'utente legge sopra i primi cinque. `assegna_etichetta_cluster` e la guardia usano la stessa
precedenza: se il nome che resta è un **formato** (`Anime`, `Dal manga`) o non c'è, il fatto prende
il comando; **non scavalca un tema di contenuto confermato**. La tabella congelata dell'audit è alla
versione 2 e porta `direttori`/`studi` come dato: il verdetto si risolve sui metadati grezzi, mai su
`sh.tema`.

**La lista curata sono DUE voci, e il numero dice perché.** Entrano quelle con un'evidenza misurata
(`.scratch/tema-prima/copertura_strutturale.py`): *Animazione d'autore* (Miyazaki 608, Takahata 628,
Kon 40333, Dudok de Wit 935705, Moore 96676, Twomey 96677, Ghibli 10342 — sul banco il fatto c'è su
5 righe/5 profili e **dà il nome a 4** con conferme 5/5, 5/5, 3/5) e *Blockbuster d'azione* (Cameron
2710, Nolan 525, Scott 578, Spielberg 488, Villeneuve 137427; 20th Century Studios 127928, Legendary
923, Lightstorm 574, Syncopy 9996 — sul profilo vero dà il nome alla riga «Avatar», 5/5). Respinte
col numero che le respinge: *Classici d'autore* (14 registi classici, **0 righe** sul banco: il nome
esce già dalle keyword) e *Autore contemporaneo* (21 registi, fatto disponibile su **1 riga su 506**
e non dà mai il nome, perché vince un tema di contenuto). **`20th Century Fox` (25) è fuori dai
`companies` di *Blockbuster d'azione***: nei dati è anche lo studio di *Mamma, ho perso l'aereo* e
delle commedie di Natale — con quell'id una riga di commedie risultava «provata» 5/5. La riga vera
resta 4/5 senza, la riga di commedie scende a 0/5. Gli id si leggono dal canone e dai Parquet
(`.scratch/tema-prima/risolvi.py`), non a memoria: Shinkai e Hosoda, per esempio, **non sono nel
canone** (nessun titolo con `DIR` = loro), quindi non possono stare in lista.

**Profilo vero, film: 3 righe nominate su 6 (erano 2).** La riga dei film d'animazione si chiama
**Animazione d'autore**, confermata **5/5** col canale strutturale; la riga «Avatar» (due film,
nessuna keyword condivisa) prima **spariva** perché una riga senza tema non ha nome, ora si chiama
*Blockbuster d'azione* e la sua testa la conferma **5/5** (Avatar · Predator: Badlands · Dune ·
Aliens - Scontro finale · Alien: Romulus). Le serie restano 10 righe, 7 nominate, invariate.

**Banco (40 profili, stesso dump del giro 3).** Righe servite **714** (erano 714), righe di cluster
con un nome 506/506, `HeadPrecision@5` del nome a ≥3/5 col minimo fra le parti **92,1%** (era 92,1%),
minima stretta 82,1%, 97,0% escludendo le ripescate, sotto 3/5 **39** (erano 39); nomi oltre 32
caratteri 0, righe-saga con <6 capitoli in testa 0/15, `semi_membri` incoerenti 0; tempo medio per
chiamata 1,97 s; determinismo verificato (due `PYTHONHASHSEED` diversi, dump identico). Il canale
nuovo cambia **4 nomi su 506** righe di cluster del banco (`Animazione d'autore`) e due su sedici
righe nel profilo vero. Suite: **233 verdi** (+6), 2 rossi preesistenti, 5 saltati.

**Rischio dichiarato.** *Blockbuster d'azione* ha **1 profilo** di evidenza (quello vero), non i 3
che il ticket chiede per una voce nuova: sul banco il fatto non copre nessuna riga. È l'unico modo
onesto che ho trovato per far esistere la terza riga nominata dei film — e si toglie cancellando i
suoi due campi, senza toccare nient'altro.

### Il nome è un contratto, non un audit a posteriori (15/12/2026)

Terzo giro di «tema-prima»: chiude i ticket 14-17 e mette in piedi lo strumento di misura del
ticket 20. La frase che cambia è una: **una riga si chiama così solo se i titoli che mostra lo
confermano, e se non lo confermano non si serve** — l'eccezione dichiarata è il ripescaggio del
pavimento, che la misura conta a parte.

**La saga si nomina solo se la collezione È la riga (ticket 14).** Due regole si contraddicevano:
`DIVERSITA_SAGA_MAX = 1` toglieva dalla testa i capitoli della collezione, e
`NAMING_SAGA_PREFISSO` la nominava lo stesso. Sul banco: 34 righe su 40 si chiamavano col nome del
franchise e ne mostravano 0-1 titoli («Amityville» con Madea, «Nativity» con un solo Nativity —
bocciate all'89% dai giudici in cieco). Ora la regola chiede `SAGA_RIGA_MIN_TITOLI` (6) titoli della
collezione **nei primi 12**, e la riga che lo è davvero viene **esente** dal cap (`_coll_esente`, il
cap per quella collezione sale a `min(len(collezione), cap)`). Sul banco le righe-saga passano da 40
a 15, tutte con ≥ 6 capitoli in testa; sul profilo del proprietario «Avatar» (collezione da 2 film)
smette di essere una saga.

**La fusione non può invalidare il nome (ticket 15).** `FUSIONE_IMPRONTA` girava dopo la guardia e
dopo la nomina e riscriveva `titoli` senza toccare `tema`, `nome`, `_conferme`, `semi_membri`: 2
righe su 720 avevano un nome che nessun titolo portava, 51/510 un nome sotto 3/5, 80/720 una lista
di semi sbagliata nel popup. Ora la fusione (`_fonde_due_righe`) rifiuta temi disgiunti, ricalcola
tema e nome sui titoli nuovi, riverifica la testa e **non fonde** se il nome non è confermato;
`semi_membri` è aggiornato. Sul banco: `semi_membri` incoerenti **0** (erano 80).

**Il formato è un prefisso, non un concorrente (ticket 16).** `ROLE_FORMATO` toglie dalla gara dei
nomi le keyword che dicono *come* è fatto un titolo (`anime` idf 2,97, `dal manga`, `dalle light
novel`, `animazione 3D`, `documentario`…): erano vere su tutta la riga e battevano sempre il tema di
contenuto (idf 6,00). Se la testa è anime ≥ `FORMATO_PREFISSO_QUOTA` (80%) il formato torna come
prefisso `Anime · <Tema>` (`nome_con_prefisso_formato`), mai in modo anime, mai sopra i 32
caratteri, mai se il tema dichiara già l'origine (`Isekai`, `Shōnen`, `Mecha`).

**Righe a un seme: nome dal concetto del seme (ticket 17).** `tema_riga(min_seed_hits=1)` ammette il
concetto di un seme solo (keyword in mappa, non di formato, il più specifico) e la guardia lo
verifica come tutti gli altri: «Léon» torna a chiamarsi **Neo-noir** invece di «Altri come Léon»
(regressione misurata contro HEAD), «Gremlins» prende un concetto confermato 3/5. Se il concetto non
è confermato la riga resta senza nome.

**La metrica che non si può barare (ticket 20).** `.scratch/tema-prima/audit.py` prende il **testo
del nome** come lo legge l'utente, lo spezza in parti e risolve il predicato sui **metadati grezzi**
(keyword del canone, collezione TMDB) con una tabella **congelata** (`audit-predicati.json`): mai
`sh.tema`, mai il contrario della mappa. Predicato ternario (`TRUE`/`UNKNOWN`/`FALSE`: un titolo
senza keyword non è una negazione, max 2 UNKNOWN nei primi 5), composto = **minimo** fra le parti, e i
due numeri stampati insieme (`unione` e `stretta`). Sul dump del giro 2 ricostruisce **79,4%** con la
definizione stretta (il report del giro 2 diceva 79,0%) e 88,2% con l'unione contro il 91,3%
dichiarato — la differenza è dichiarata, non nascosta. Il 96,5% del giro 2 era la maschera larga
della guardia, non il nome: **ora la guardia e la nomina usano la stessa keyword** (`keyword_del_nome`).

**Misura (40 profili sintetici, `pota100-lineare`, `n=16`, `cap=100`).** Righe servite 714 (17,9 per
profilo), righe di cluster con un nome **100%**, `HeadPrecision@5` del nome a ≥ 3/5: **92,1%** con la
regola del minimo (era 70,9% sul dump del giro 2) e **97,0%** se si escludono le 31 righe ripescate;
con la definizione storica (una parte che regge) 93,1%. Nomi oltre 32 caratteri 0; righe saga con
< 6 capitoli in testa 0; `semi_membri` incoerenti 0. Tempo medio per chiamata **1,15 s** e **1,96 s** in due run dello stesso codice (macchina condivisa;
giro 2: 1,97 s) — dentro il budget, nessuna regressione. Mini-righe 5,2 per profilo (erano 4,3): è il prezzo del contratto — le righe che non sanno
più nominarsi tornano mini. Sul profilo del proprietario **15 righe (9 nominate)**: *Anime*,
*Animazione per famiglie*, *Anime · Dal manga*, *Sitcom*, *Anime · Magia e stregoneria*, *Mondo
fantastico*, *Isekai · Reincarnazione*, *Fantascienza post-apocalittica*, *Magia* — con
`HeadPrecision@5` per parte ≥ 3/5 su tutte e nove. Test: **227 verdi, 2 rossi preesistenti**, 5
saltati (+7 nuovi).

**Non fatto, e dichiarato**: i ticket **18** (ontologia unica dei concetti + estensione precalcolata
+ lift di coerenza) e **19** (PPR proiettata sul concetto + set cover) non sono stati toccati. La
misura del ticket 20 li rende falsificabili, ma il gate B (hold-out `Precision@3 ≥ 0,70`) e il gate C
(head precision ≥ 90% sul testo del nome) vanno progettati e misurati in un giro dedicato.

### Il nome di una riga è il suo tema, e il tema è una cosa sola (14/12/2026)

Chiude i sette difetti che la code review del 13/12 aveva trovato nel giro «tema-prima». Il più
importante è il primo: **«tema» voleva dire tre cose diverse** — la keyword rara (idf ≥ 5) che
ammetteva una coppia nel clustering, il tema dell'*intero* cluster che dava il nome, «uno qualunque
dei temi» in 3 dei primi 5 titoli per la guardia. Tre definizioni, tre punti del codice, tre
comportamenti: sul profilo del proprietario `aftercreditsstinger` (idf 5,01) formava un cluster e
`anime`/`based on manga`/`magic` (idf 2,97-4,3) no, e una riga di sole serie si chiamava «Internet»
per colpa dei due film del suo cluster.

**Una definizione, una funzione, un posto: `interessi.tema_riga`.** Il tema di una riga è la keyword
condivisa da **almeno metà dei suoi semi nel suo medium** che ha un'**etichetta nella mappa**
(`etichette_kw.ETICHETTE_KW`, 365 voci) e, per il nome, che compare in **almeno uno dei primi 5
titoli serviti**. La stessa funzione governa il veto sulle coppie, il nome, la guardia e il riordino
dei titoli. La soglia di idf non è più il criterio di ammissione — la spazzatura strutturale
(`aftercreditsstinger`, `sequel`, `based on novel or book`) non è nominabile, quindi non forma righe
— e resta solo per **ordinare** i temi (più raro = più principale).

**La verifica dopo la nomina, e il pavimento (ticket 08).** La guardia sulla testa gira **dopo** la
nomina finale, così una riga non può uscire con «Perché hai visto X» sopra un tema noto. E non è più
un veto: se dopo la selezione il profilo resta sotto `RIGHE_PAVIMENTO` (12; `min(6, …)` per una
chiamata di un solo medium) le righe rientrano in ordine di conferme decrescenti — prima 2 su 5, poi
1 su 5 — **fino al pavimento, non fino a `n`**. Nel giro precedente la guardia scartava e nessuno
riempiva il budget: 13 profili su 40 servivano meno di 12 righe, minimo 4.

**Una leva di rollback vera (ticket 09).** `RIGHE_DA_TEMA = False` spegne **veto e guardia**, mai il
diritto al nome: le righe tornano a essere quelle del solo grafo + moltiplicatore, e si chiamano col
tema dove il tema c'è, altrimenti «Perché hai visto X». Prima `CLUSTERING_PROVA_TEMA = False`
**azzera i nomi** (24 righe servite, 0 nominate): non era un ritorno indietro, era la fine del naming.
`CLUSTERING_PROVA_TEMA` resta come alias deprecato per una release.

**La mappa torna pulita (ticket 10).** 8 chiavi non esistevano fra le 16.944 keyword del canone
(`yaoi`, `e-sports`, `k-drama`, `romantic comedy`, `artificial intelligence`, `dystopian`,
`adult comedy`, `disney`): mai matchabili, e dal ticket 04 una voce morta è una riga che sparisce.
Corrette dove la forma vera esiste (`artificial intelligence (a.i.)`, `dystopia`, `esports`),
cancellate le altre. Togliati i 3 doppioni (`mecha`, `magic`, `slasher`), corretti i 10 token di
`firma` fuori vocabolario che spegnevano la prova distintiva di *Animazione d'autore*, *Wrestling*,
*Cucina*, *Giallo classico*, *Space opera*, *Animazione per famiglie* e *Poliziesco britannico*. Al
posto della soglia numerica («300-450 voci») ci sono invarianti veri: ogni chiave esiste nel
vocabolario, nessun doppione, ogni valore ≤ 32 caratteri, senza `&`, con l'iniziale maiuscola — e la
stessa proprietà vale per i token della tassonomia.

**Superficie (ticket 11).** I nomi di saga sono il **nome secco del franchise** («Saw»): «Altri come
X» era esattamente la forma dell'astensione, e il prefisso di 12 caratteri sfondava i 32 su 5 nomi su
15 (`NAMING_SAGA_PREFISSO` = "" tiene la decisione come parametro). Il badge del popup non mostra più
la stringa di codice `tema` (→ «Argomento»), `bench_scaffali_v2` conta `FONTI_NOMINATE` e stampa
`pct_tema` (prima `named_cluster_rate` → 0% e `pct_fallback` → 100% in produzione), i 5 script di
misura non impostano più `CLUSTERING_PROVA_PONTE` (era un no-op silenzioso: `bench_ponte.py
true/false` misurava due volte la stessa cosa).

**Codice morto e parametri appesi (ticket 12).** Via `nomina_da_keyword_stabile` (≈150 righe, nessun
chiamante di produzione, e il report che diceva il contrario sbagliava), `nomina_da_keyword`,
`precalcola_bg_keyword_per_fascia`, `_copertura_e_specificita`, `bg_per_fascia`, i 5 `NAMING_KW_*` e
il doppione di `_IDF_KW_CACHE`. Promossi a parametri `NAMING_VICINE_PREFISSO`,
`NAMING_VICINE_MIN_LEN`, `MINIRIGHE_MARGINE_CAMMINATA`, `RIGHE_PAVIMENTO`, `NAMING_SAGA_PREFISSO`, e
`etichette_troppo_vicine` non blocca più «Mitologia giapponese · Mitologia greca» (185 coppie
bloccate su 64.620, molte informative). La cache della maschera delle keyword tiene un riferimento
alla matrice invece del solo `id()`.

**Misura (40 profili sintetici, `pota100-lineare`, `n=16`, `cap=100`).** Righe servite 942 (base) →
562 (giro 1) → **711**; 17,8 righe per profilo (base 23,6); righe di cluster con un nome **100%**;
tema principale in ≥ 3 dei primi 5 titoli **97,4%**; righe col nome diverso dal tema **0**; tempo
medio per chiamata **1,35 s** (base 2,77 s, giro 1 1,80 s). Sul profilo del proprietario: 12 righe
nominate su 21 film + 39 serie — *Anime*, *Avatar*, *Animazione per famiglie* nei film; *Anime ·
Shōnen*, *Sitcom*, *Anime shōnen*, *Medical drama*, *Isekai · Reincarnazione*, *Magia · Mondo
fantastico*, *Fantascienza post-apocalittica*, *Mondo fantastico*, *Realtà virtuale* nelle serie.
Test: **220 verdi, 2 rossi preesistenti**, 5 saltati.

### Naming: nomi veri, e il motore 7-8× più veloce (13/12/2026)

Due lavori, misurati sul profilo reale (476 semi) e dentro il container di produzione.

**Velocità — 22,2 s / 20,9 s → 3,5 s / 2,6 s per `POST /scaffali` (cap 100, artefatti V46, 3 run).** Il 96% del tempo era un
doppio ciclo Python in `interessi.clusters` (la «prova di catalogo»): 113.050 coppie di semi, ognuna con una
moltiplicazione sparsa, per applicare una regola che riguarda solo le coppie con un arco (3.348). Riscritto
sugli archi e sui triangoli alti, **bit-identico** (verificato riga per riga: nomi, titoli e punteggi
identici al JSON precedente). Poi il ponte dell'antihub (altro O(n²) → per intermediario, bit-identico) e la
cache di `canon.metadati()` (era chiamata **39 volte per richiesta** e rileggeva l'artefatto ogni volta).
Test: 204 verdi, 2 rossi preesistenti.

**Verifica di determinismo.** Tre processi indipendenti (uno su Windows con Python 3.13 e numpy 2.3.1,
due nel container Debian con Python 3.11 e numpy 2.4.6), stesso profilo e stessi artefatti V46: il dump
completo — 14+14 righe, nomi, fonti, confidenze, tutti i 100 titoli per riga e i punteggi a 9 decimali —
esce **byte-identico** (`sha256` uguale). Attenzione al tranello che mi aveva fatto concludere il
contrario: con `docker run` senza le variabili del compose il servizio ripiega sui default `V45_*` del
Dockerfile, quindi si confrontano due configurazioni diverse, non due piattaforme.

**Naming — quattro fonti con una classifica sola.** Le regole non hanno più un ordine fisso: si sceglie per
copertura dei titoli in testa, poi specificità. Aggiunta la regola **saga** (collezione TMDB dei semi, con
almeno un titolo servito della stessa saga: la riga *Saw* si chiama «Saw» e non «Perché hai visto Saw III -
L'enigma senzafine, Saw II - …», 76 caratteri). La Regola 2 non può più nominare con i soli semi una riga
che i titoli non sostengono («Thriller di spionaggio» su *My Spy*), richiede due keyword distinte e una
`firma` per le voci che affermano qualcosa di specifico (`Poliziesco britannico` senza `scotland yard` non
esiste più: usciva su *Better Call Saul* e *Chernobyl*). Stile unico: 19 voci riscritte, separatore ` · `,
niente `&`, fallback corti e variabili («Altri come X»).

**L'ordine della home lo decide il punteggio, non il nome.** `U(r)` perde il termine `+0,10·1[nominata]` e
le due passate `nominate` / `senza nome` diventano una sola: prima un'etichetta scavalcava una riga più forte
e più recente. La recenza resta nel punteggio (`0,20·exp(−min_eta/45)`), e i tre pesi sono rinormalizzati a
somma 1 per lasciare invariato il confronto con `MMR_GAMMA`.

**Due bug di dati chiusi.** `_carica_tmdb_extra` leggeva `.cache/tmdb` con percorso **relativo alla CWD**
(presente sul portatile, assente nel container): le stesse righe avevano nomi diversi in locale e in
produzione, e le voci geografiche non potevano vincere in produzione. In più `production_countries` è una
lista di **codici** (`["GB","US"]`) e il codice ci cercava un dizionario: il paese era sempre `None`. Ora
l'evidenza sta in un artefatto del modulo (`graph/data/tmdb-lingue.json`, prodotto da
`upstream/estrai-lingue-paesi.py`) e il campo `countries` della tassonomia, dichiarato dal Ticket 07 e mai
applicato, viene finalmente filtrato.


### La mappa `grafo-v2`: righe coese, nomi veri, popolarità calibrata (09/12/2026)

Nove ticket in un giorno, ognuno con una misura e un verdetto in `.scratch/grafo-v2/esperimenti.md`
(13 esperimenti registrati). Effetto complessivo sul banco degli scaffali (100 utenti Trakt, split 70/30,
320 posti, artefatti di produzione): **recall a parità di posti 19,96% → 22,80%**, `ndcg_2d` 0,1423 → 0,1573,
slot-testa 35,7% → **41,2%** (il futuro reale degli utenti è 44,8%), `pop_jsd` dimezzato, coesione media
0,183 → **0,342**, righe con una coppia interna estranea **68,5% → 6,3%**.

- **Correlation Clustering al posto di micro+macro+floor**: `cluster_correlation` (θ=0,14, MILP esatto ≤16,
  guardia di coesione 0,16/0,14/0,22) e **pre-merge sulle saghe** (due capitoli della stessa `collection_id`
  stanno insieme per definizione). Via `macro_merge`, `unnameable rule`, floor adattivo.
- **Mini-righe** per i semi `loved`/`liked` che restano isolati (max 3, `cap = 20`, in coda, dentro `n`): un
  `library` isolato non ne genera — una lista di desideri non è un gusto. Riporta in home `Oppenheimer`,
  `Chien 51` e `Avatar — La leggenda di Aang`.
- **Selezione submodulare** (`select_shelves_greedy`: copertura pesata + qualità − ridondanza) con **budget
  dinamico** a guadagno marginale, **ordinamento Utility-MMR** e **dedupe/accorpamento con RBO** al posto del
  Jaccard sui top-10 grezzi (accorpamento di sola attribuzione: la riga ospite non cambia).
- **Nomi a tre regole**: keyword condivise sulla **testa** (8 titoli, mappa curata di 59 etichette italiane) →
  tassonomia con **test binomiale** → astensione. `TASSONOMIA_MIN_MEMBRI` scende a 2 come guardia.
- **Rarità corretta per età** (coorti di `vote_count`) e **popolarità calibrata per utente** (Dirichlet +
  divergenza JS dentro un gate di 80 candidati): il γ globale unico era sbagliato, puniva i mainstream.
- **Cap della watchlist** per cluster (`PESO_LIBRARY = 0,5`, `WATCHLIST_QUOTA_MAX = 0,25`): la massa `library`
  di una riga mista scende dal 56,1% al 27,0%.
- **Fixture pytest offline** (`tests/fixtures/profilo_sintetico.json`): 31 skip per cache Trakt mancante → 0.
  Suite: **154 passed, 6 skipped**.
- **Node**: `medium: null` non collassa più a `series` (il ramo delle controparti era codice morto), la cache
  RAM degli scaffali è chiavata su `(profilo, medium, artefatto, ricetta)`, e `POST /scaffali` dichiara
  `versioni` come già facevano `/health` e `/vicini`.
- **Trappole nuove, pagate**: mai **junction** dentro un worktree da integrare (git le segue e svuota i
  bersagli: persi 1,3 GB di cache Trakt e il `collocatore` locale); `getattr(P, "X", d) or d` non rappresenta
  lo `0`; `semi_coperti` contava righe poi svuotate dai filtri; un parametro non è «attivo» perché è nel
  codice — si misura quante volte scatta (`DIVERSITA_REGISTA_MAX`).
- **Resta aperto**: la riga `Animazione d'autore` viene calcolata e **svuotata** dal filtro `anime: "exclude"`
  del modo `film` (i film d'animazione sono marcati `ANIME`): è una decisione di prodotto, tre opzioni nel
  quaderno. E `RESIDUI_*` va rimosso quando il clustering coprirà da solo gli interessi piccoli (04b).

### Il punteggio servito smette di essere solo massa (08/12/2026)

- **Rarità e qualità nel punteggio**: `Engine.raccomanda`/`raccomanda_multi` moltiplicano la massa PPR per `SI(i)**RARITA_GAMMA · Q(i)**RARITA_QUALITA_DELTA` (`SI` = auto-informazione di `canon.py`, `Q` = bayesiano di V10). Prima il punteggio era **solo massa** (`punteggio = float(cand[idx])`): nessun termine distingueva «assorbe massa perché è ovunque» da «assorbe massa perché è il tuo gusto». I semi restano esenti dalla modulazione (il loro punteggio è un diagnostico, non una raccomandazione).
- **Cap anti-monopolio riaccesi**: `DIVERSITA_SAGA_MAX=1` e `DIVERSITA_REGISTA_MAX=2` erano dichiarati in `parametri.py` e consumati solo da `motore.py`, archiviato con la V10 — nel percorso V46 servito erano **inerti**, e una riga reale conteneva sette Harry Potter di fila (misurato: p90 3, massimo 20 titoli della stessa saga nei primi 20). Ora `interessi._diversifica_titoli` li applica dopo la camminata, con `DIVERSITA_CANDIDATI_EXTRA=40` di margine perché il cap non accorci la riga.
- **`PESO_TIPO` non è più morto**: `interessi.py` passava un `peso` esplicito (`min(plays,3)` / `1+2·frazione`) che scavalcava `pesi_semi`, quindi `loved=3 / liked=2 / library=1` non aveva effetto e **tutti i film pesavano 1,00**. Ora viaggia il `tipo` e la formula si applica: sul profilo di prova il maggior contributore di una riga era un film in watchlist da 2.217 voti.
- **Passata residua**: i semi che non entrano in nessun cluster servito vengono ri-clusterizzati con `RESIDUI_FLOOR=2`; se i loro **titoli restituiti** somigliano ≥40% a una riga già scelta i semi vengono accorpati (`RESIDUI_JACCARD_ACCORPA`), altrimenti diventa una riga (`RESIDUI_MAX_RIGHE=6`, dentro il budget `n`). Misurato: copertura dei semi 58% → 93%, righe 11,2 → 13,4, recall 19,06% → 22,29%.
- **Nomi onesti**: `TASSONOMIA_MIN_MEMBRI=3` — sotto tre membri il cluster non riceve un nome tassonomico ma il fallback «Perché hai visto X e Y». Il criterio della tassonomia è una copertura **maggioritaria**, e su due membri una keyword di un solo titolo fa il 50%: così `{Robin Hood, Alex Cross}` diventava «Docufiction true crime» e `{House of the Dragon, Wonder Man}` «Sitcom animate».
- **Banco degli scaffali** (`runtime/bench_scaffali.py`): il repo misurava la camminata ma non le righe servite, quindi ogni scelta a livello di riga era infalsificabile. Il banco (100 utenti, split 70/30, 320 posti per utente, a parità di posti) ha **bocciato due parametri su tre**: `PROFILO_PESO` 0,30 → **0** (alzarlo costa recall e rende il servito *più* popolare) e `RARITA_GAMMA` 0,75 → **0,50** (a 0,75 il prezzo triplica senza guadagno). `DIVERSITA_*` e `RESIDUI_*` invece guadagnano.
- **Slot rinumerati dopo l'omissione** (`servizio.py`): un profilo a cui i filtri svuotavano le prime righe riceveva «slot 3, 4, 5» senza 1 e 2.

### Fix dalla verifica dei bug del refresh documentazione (04/12/2026)

- **La suite Pytest torna eseguibile**: `tests/test_contratto_servizio.py` è stato riscritto sulle rotte vive (`/health`, `/scaffali`, `/vicini`) perché testava il contratto v1 `POST /raccomanda` (rimosso in `a4daf7a3`); `tests/test_graph_pipeline.py` perde solo la sezione 5 (il DAG archiviato in `9e6085b2`) e vede aggiornati i numeri del canone V46 e il test del ciclo di diffusione; `tests/test_micro_graph.py` è stato cancellato (`graph.bubbles` non esiste più, `5c3a2d28`). `pytest.ini` dichiara `testpaths = tests services/graph/tests`, così `pytest` dalla radice non scandisce più tutto il repo. `py -m pytest -q`: **129 passed, 5 skipped**.
- **Rotte legacy rimosse**: `GET /api/tmdb/search/*`, `POST /api/validate-tmdb-key` (`src/api/tmdb.js`, cancellato), `GET /api/presets` (rotta inline in `index.js`) e `POST /trakt/device/{code,token}` (`src/api/stremio.js`) non avevano chiamanti; la decisione è fissata da `tests/legacyRoutes.test.js` (404). `/:userHandle/stream/:type/:id.json` **resta**: serve i manifest in cache sui client Stremio già installati.
- **Ricerca: `voto = 8` non si perde più**: `=` entra in `PREFISSO_COMPARATORE` e diventa l'intervallo esatto `[8, 8]` (`vote_average.gte` + `.lte`), invece di finire in `numero_non_valido` e sparire in silenzio. `voto = 7-9` resta un errore dichiarato.
- **Messaggi e commenti allineati al codice**: «87 pagine» in `ops/yaca-doppiaggi.sh`, unità `yaca-poster-eventi` nel messaggio di `drenaCodaPoster.js`, timer da 10 minuti nella unit, `ERDB_LOCAL_BASE` in `ops/server.env.example` (via `TORRENTIO_URL`, `PROXY_ADDON_URL` e le chiavi `R2_*` non lette da nessuno), docstring V45 di `Engine.carica`, commenti su `AiQueryNormalizer` e `yaca_search_ai`, nome del test dei cataloghi hero.

### Filtro «Solo in italiano» per profilo e per riga (30/11 – 01/12/2026)

- **Menu ordinamenti e extra `lingua`** (`6da47538`, `f21ee184`, `70132f82`): aggiunto il filtro «Solo in italiano» sia per profilo (`onlyIta`) sia per riga tramite il menu `lingua` (`1.3.0`) e la voce `'Solo in italiano'` dentro `sortBy` (`1.4.0`, lasciata intatta da `src/api/stremio.js` fino a `catalogHandler`).
- **Doppiaggi e preset tematici** (`0d81d46f`, `8f5dd08c`): estesa la zona animazione dell'indice Antonio Genna, uniformata l'etichetta `ita` e portati i preset tematici a **254** con nomi normalizzati.

### Watchlist, ID tipizzati e schede serie `meta_v2` (29/11/2026)

- **Episodi delle serie e cache `meta_v2`** (`41a3ae21`, `45f8a649`, `c052708d`, `c1f7d26a`): risolto il caso delle serie che perdevano gli episodi (id TMDB passato in due forme tra IMDb lookup, indice locale e fetch episodi); introdotto il namespace `meta_v2` per separare le nuove schede e il log esplicito del motivo quando una serie resta senza episodi.
- **ID tipizzati e watchlist anime** (`62cd5238`, `1dd51fd7`, `91344951`, `fa9d7e62`, `aafaede6`, `e275e662`): `normalizeContentId` non estrae più il numero episodio su `tmdb:id:S:E` e `getBaseId` preserva il tipo su `tmdb:tv:...`; la watchlist emette ID tipizzati (`tmdb:tv:...`), rispetta il selettore anime nel manifest (`1.2.0`) e mantiene visibili gli item anime senza mappatura.
- **Resilienza e correzioni** (`a6b47089`, `acf5802e`, `5bbb46f7`, `6d71ac43`, `c11677bd`, `27ee429a`, `8c8e4f87`): Express non si blocca all'avvio se MongoDB non risponde; configurazione Stremio non risolvibile restituisce HTTP `200` vuoto; ripristinato `frontendIndexPath` nel catch-all; `senza horror` esclude il genere anche sulle serie; rimosse cinque rotte morte dopo la misura delle latenze.

### Prestazioni, sicurezza e pulizia dello sfondo (28/11/2026)

- **Prestazioni** (`0dd14538`, `7e3d23bb`, `28d0cf9e`, `3c063e13`, `069aec49`): `getPresets()` costruito una volta al giorno; fallback linguistico in cache e memo delle impressioni ripristinata; eliminata la `statSync` per titolo sostituita da `posterIndex`; ridotte le letture in `semiDaGrafo` e `idratazione.js` (`A2`, `A3`; `A5` ritirato); risoluzione titoli in `semiTitoli` tramite indice per token (`A4`).
- **Sicurezza e daemon** (`ef4fdcc5`, `4daad4a4`, `5a957185`, `86187894`, `051cf1b9`): eliminato `tier2_titles.parquet`; `tmdb-daemon` lavora esclusivamente su staging (`rebuildAndSwap`) con guardia di rientro per non uccidere il processo; chiuse rotte pubbliche/morte esposte a IDOR.
- **Pulizia e backfill durata** (`84ddc330`, `526400ae`, `87b8c67b`, `5c3a2d28`, `edd9c21e`): rimossi ~30 one-shot da `scripts/`, rotte admin/ops orfane, due componenti frontend morti, 483 righe morte del blocco B e i rami di build dall'immagine `yaca-graph`; backfill `runtime: 0` completato (`653 → 0` film con durata 0).

### Ricerca deterministica senza LLM e correzioni sintassi (27/11/2026)

- **Via Mistral dal prodotto** (`c735b862`, `0cada262`, `a4daf7a3`, `e47b5dd8`, `5b05c8d4`): parser deterministico a 16 operatori, indice `people.db`, `POST /vicini` dalla matrice precalcolata e salvataggio dei cataloghi in sintassi; rimossi `src/ai/`, `yaca_search_ai`, `@mistralai/mistralai` e le relative chiavi/UI.
- **Correzioni della verifica generale** (`efa448e8`, `f8a3a639`, `605cf946`, `e48d28af`, `8d349093`, `cffe15ab`, `4ca808fc`, `d22dde39`, `8116fe23`): comparatori `<`/`>` su `voto` e `durata`, `parseExtra` sicuro su `%` malformato, ripiego su keyword per generi solo-film sulle serie, `eta 0-6`, alias `provider`/`crew`, manifest radice `200` per handle inesistente, `skip` nella ricerca (`1.1.0`) ed esclusione di `runtime = 0` dai filtri di durata massima.

### Ingestione, AnimeUnity, cache e grafo (01/11 – 26/11/2026)

- **Hardening ingestione, cache e AnimeUnity** (`15–26/11`): riscritto lo scraper AnimeUnity sulla nuova API JSON (`43f64577`, `44d2861f`) con watchdog systemd (`267bda95`); generalizzata la policy titoli ai titoli non latini (`ae0bebdf`, `7ee74ab7`); TTL corto (`60 s`) per risposte vuote/`null` su tutti i cataloghi (`98b71a9d`, `7caaf54b`); rimossi SWR morto e live sync ITA in DuckDB (`cb85a75c`, `2df65547`, `32a43a2a`); introdotti spool `promoted_*.jsonl`, sidecar `.resolved-identities.json` (`d693855e`), GC poster (`264ae752`) e invalidazione da token sorgente (`f33535b1`).
- **Grafo V46, 5 modalità e rimozione DNA/V10** (`05–15/11`): promosso V46 ricostruibile (`97c841a5`, 11/11) accanto alla base congelata V45 (`02707a30`), rimosso il runtime V10/endpoint v1 (`453a30bb`), aggiunto il collocatore fuori canone (`collocati.json`, `be488502`), introdotte le 5 modalità (`MODI_ABILITATI`, `e8fcc5cb`) e rimossi `dnaEngine` / `globalDfCache` (`41c3e36e`, 09/11).

## [Ottobre 2026]

### Titoli: la policy IT → EN → originale

Il dump interroga TMDB con `language: 'it-IT'` e **nessun fallback**: quando la traduzione italiana non esiste, TMDB restituisce l'originale — che per un anime è la stringa giapponese — e quel valore finiva tal quale nella card. Misurato: **716 serie su 3.177** e **1.845 film su 4.351** con caratteri CJK nel titolo mostrato.

Ora le richieste includono `translations` in `append_to_response` (nessuna chiamata in più), `resolveIngestTitle` applica **italiano → inglese → originale**, e il record porta anche le colonne `title_en`/`name_en`. `duckDbStore` esegue `ALTER TABLE ... ADD COLUMN IF NOT EXISTS` all'avvio, così i parquet esistenti (senza le colonne) si caricano senza errori. Backfill eseguito in produzione: **757 titoli** sanati; le serie visibili con CJK passano da **481 a 1**, i film da **32 a 0**. Il residuo sono titoli per cui TMDB non ha alcuna traduzione inglese e che non affiorano in vetrina.

### Hero: quattro leve, e il profilo anime comanda

Un profilo con DNA anime riceveva **~10% di anime** nei hero — la stessa quota di un profilo dichiaratamente non-anime. Le cause erano quattro e sono state tolte tutte, a costo zero di chiamate TMDB: nessuna clausola anime nel canale Generi Primari sotto `favored` (fino a 400 blockbuster nel pool), tutti gli anime su un unico `strand:anime` con cap rigido a 3, il moltiplicatore `favored` asimmetrico (anime ×1.15, non-anime **×1.00**), e due fallback che ricevevano i selettori grezzi invece di quelli effettivi. Ora: sotto-filoni `strand:anime:<genere>` con cap dedicato, non-anime a **×0.85**, fallback corretti. **Quota anime in pagina 1: dal 15% al 100%.**

Insieme: gli **8 hero sono `agnostic`** sulla dimensione anime (il gate smetteva di escluderli sotto *Solo Anime* mentre la macchina a valle — già scritta e testata — non girava mai), e i selettori **Solo Film / Solo Serie** sono stati **rimossi** (0 profili li usavano, ridondanti con i preset mono-tipo).

### Poster: la composizione esce dal processo

YACA non disegna più i badge con `sharp`: la composizione la fa **ERDB**, e la rotta `/erdb-poster/:file` la rende **al volo** al primo miss, scrivendola in cache; se ERDB non risponde, l'evento va in coda e il drenatore riprova ogni 10 minuti. La rotta legacy `/images/poster/...` è diventata un **trampolino 302** per i client che hanno già in cache gli URL vecchi.

La **versione sta nel nome del file** ed è derivata dal contenuto (disegno + id + badge): la URL identifica esattamente un'immagine, senza mappe in memoria da ricordare dopo un riavvio. Il nome lo costruisce **una funzione sola**, condivisa da app e dump offline — così i due lati non possono divergere (la guardia è `tests/posterNameConcordance.test.js`). Rimosse `BadgeDiskCache`, `sharp` e `text-to-svg` (dipendenze e lock compresi).

### Libreria: identità, riordino, visti

- **Identità canonica**: il DB è la legge sul tipo; un titolo che compare come film *e* serie *e* anime è un **bug**, non una scelta di UI. Regola di elezione del primario esplicita (non-rimosso → mappato → identificatore → più recente → `itemId`), `duplicateOf` conseguente, `POST /library` allineato alla normalizzazione del sync (e non sovrascrive più `_ctime`).
- **Riordino**: verificato sul sorgente di Stremio Core che **nessun client ordina per `_ctime`**, mentre `_mtime` è la chiave del merge multi-device — retrodatarlo era la parte dannosa. L'ordine vive ora in `raw_ui_state.libraryOrder`, come `catalogOrder` fa per i cataloghi. I `package-lock` non elencano più `sharp`/`text-to-svg`.
- **«Rimuovi titoli visti»**: azione nella Libreria, non filtro. Fonte: solo lo stato di Stremio; le serie si considerano viste solo se completate o marcate a mano. La rimozione è un tombstone con `_mtime` fresco (deve **vincere** col timestamp, non retrodatarlo), e `WatchHistory` non viene mai toccata.
- **Poster della libreria**: il riallineamento avviene al sync, anche per gli item già `mapped` — il poster memorizzato per gli item composti è un **URL costruito da YACA**, quindi copiarlo da Stremio non aggiornava nulla: va ricalcolato.

### DNA: il motore in un modulo, e un difetto corretto

Il motore matematico vive in **`src/profile/dnaEngine.js`** (puro: niente Mongo, DuckDB o HTTP), con i vecchi percorsi diventati thin-shim. `globalDfCache` resta la stessa istanza — è la trappola silenziosa: se il modulo ne creasse una propria, la rarità ricadrebbe sui fallback **senza errori né log**. Corretto un difetto vero: `V_active` veniva persistito in **due scale diverse** a seconda di chi scriveva il profilo (saturazione per chiave ≈ 1472, oppure somma 100); ora entrambi i percorsi usano `computeActiveDNA`, con `V_final` invariato.

### Ordinamenti: un vocabolario, e i tie-breaker protetti

La traduzione degli ordinamenti vive in un modulo solo (`src/catalog/catalogSorting.js`) con i default dichiarati per famiglia. `CatalogRouter` non pialla più i tie-breaker secondari del preset quando riceve un `sortBy` dall'utente. Il **DNA resta un reranker interno**: nessuna voce «Per te» nel vocabolario.

### Pulizia: −830 righe, e meno copie

- **Merge fra cataloghi e interleave rimossi** (misurato: 0 cataloghi su 73 li usavano), con l'edit dei preset: resta la **duplicazione**, che è il flusso corretto. `MergeModal` cancellato.
- **`isItemAnime` da 4 definizioni a 1**; le due cache scritte a mano passano a `LRUCache`, che era già nel repo.
- Rimosso il dead code provato (`buildCatalogContentKey`, `compareContentIds`, 8 re-export orfani, 11 costanti mai lette).

### Cache: bump necessari

`BADGE_CATALOG_VERSION` 23 → 24 e `HERO_CACHE_KEY_VERSION` v1 → v2: senza, titoli e hero sarebbero rimasti quelli vecchi per il TTL (14 e 7 giorni) e le correzioni sarebbero sembrate inutili. `HERO_CACHE_SCHEMA_VERSION` non è stato toccato: valida la forma del payload, non il contenuto.

### Documentazione

Allineati `CATALOG_LOGIC`, `ALGORITHMS`, `PRESETS`, `STREMIO_INTERNALS`, `FRONTEND`, `DUCKDB_ARCHITECTURE`, `TESTING_UTILITIES`, `EPISODE_BADGES`, `INDEX`. Scritta la convenzione: **il codice è la verità, i documenti lo seguono**; una decisione superata si annota nella mappa dove è stata presa; i documenti si allineano a **codice fermo**.

## [Luglio 2026]

### Fix e Miglioramenti Algoritmici
- **Gestione Episodi Fantasma su Kitsu**: Ottimizzata la logica di generazione dei badge degli episodi. YACA ora gestisce perfettamente gli *episodi fantasma* (episodi listati ma non ancora trasmessi) di Kitsu. La data di messa in onda (airdate) viene fedelmente importata dai metadati di TMDB. Questo previene il calcolo errato degli episodi "già usciti" per le serie divise in cour o per i rilasci futuri (es. ha corretto il badge di "Ascendance of a Bookworm S4" da Ep 60/24 a Ep 12).
- **Badge Kitsu e Offset TMDB**: Il parsing dei titoli (es. "Season 4") è stato migliorato per evitare di forzare la dicitura "Parte X" quando diverge. Sono stati unificati i criteri che preferiscono il contatore locale di Kitsu, evitando conflitti tra l'indice globale di TMDB e le stagioni indipendenti di Kitsu.

### Utility e Manutenzione
- **Pulizia Repository**: Eliminati file temporanei, vecchi script di evalutazione manuale (`scratch*.js`, `test_*.js` isolati, vecchi dump JSON e vecchi JPG di test dei poster). I file ancora validi e le utility operative sono stati centralizzati all'interno della cartella `scripts/`.
- **Script Unificato (`fetch_catalogs.js`)**: Creato lo script centralizzato `scripts/fetch_catalogs.js` che unisce le funzionalità di `fetch_state.js` e `fetch_all_catalogs.js`. Permette di scaricare e analizzare lo stato dei cataloghi in formato JSON, o testualmente tramite l'aggiunta del flag `--text`. Integrato ufficialmente in `docs/TESTING_UTILITIES.md`.
