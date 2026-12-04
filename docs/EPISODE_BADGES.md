# Logica e Generazione dei Badge Episodi e ITA

Questo documento descrive come nascono i badge sui poster di **YACA** (episodio, stagione/parte Kitsu e disponibilità in italiano `ITA`), dove avviene la composizione dell'immagine e come la cache su disco e il drenatore asincrono si mantengono allineati al codice al 01/12/2026.

---

## 1. Architettura dei badge e pipeline di rendering

La generazione dei metadati badge avviene in tre punti coordinati:

1. **`catalogHandler`** ([src/stremio/catalogHandler.js:289-307](../src/stremio/catalogHandler.js#L289-L307)): prima della scrittura in cache `catalog_page`, per `type === 'series'` con `catalogMeta?.showEpisodeBadge === true` o `EPISODE_CATALOG_IDS.has(baseId)` ([src/stremio/constants.js:4-8](../src/stremio/constants.js#L4-L8): `'preset_new_series_eps'`, `'preset_new_anime_eps'`, `'preset_anime_simulcast'`), idrata `rawTMDB` tramite `hydrateEpisodeBadgesFromCache` ([MetadataHydrator.js:7-32](../src/stremio/processors/MetadataHydrator.js#L7-L32), fino a `MAX_BADGE_CACHE_HYDRATION_ITEMS = 60` card), poi formatta con `formatStremioCatalog`.
2. **`badges.js`** ([src/stremio/badges.js:80-180](../src/stremio/badges.js#L80-L180)): dopo la lettura della cache `catalog_page`, `applyPostCacheBadges` applica:
   - per il simulcast anime (`isAiringStateCatalog`), `applyAiringStateBadges` ([src/anime/airing.js:751-816](../src/anime/airing.js#L751-L816));
   - per tutti gli altri cataloghi, lo stato `ITA` dallo snapshot in RAM di `itaAnnotations` ([src/catalog/itaAnnotations.js](../src/catalog/itaAnnotations.js)) e ri-formatta le card con `sanitizeCatalogMeta`.
3. **`StremioFormatter.js`** ([src/stremio/formatters/StremioFormatter.js:250-491](../src/stremio/formatters/StremioFormatter.js#L250-L491)): `sanitizeCatalogMeta` calcola il testo del badge episodio (`badgeText`) e di stagione/parte (`tlBadge`), costruisce l'eventuale prefisso `ITA - <badgeText>` o `ITA` secco, e sceglie l'URL finale del poster (`/erdb-poster/<nome>` in cache o on-miss, oppure immagine TMDB nuda).

> [!NOTE]
> [`catalogHandler.js:290`](../src/stremio/catalogHandler.js#L290) attiva `hydrateEpisodeBadgesFromCache` solo per `type === 'series'`, mentre [`badges.js:107`](../src/stremio/badges.js#L107) e [`StremioFormatter.js:501`](../src/stremio/formatters/StremioFormatter.js#L501) controllano `type === 'series' || type === 'anime'`. Per gli anime fuori dal simulcast [`badges.js:158`](../src/stremio/badges.js#L158) imposta `_itaOnlyBadge: true` (quindi nessun badge episodio); nel simulcast i testi arrivano da `_forceBadgeText` (`EP n` / `ITA n`).

### 1.1 Tabella di precedenza complessiva dei badge (`badges.js`, `airing.js`, `StremioFormatter.js`)

Dato un titolo con più condizioni attive, la precedenza effettiva del testo di badge (`badgeText`) e del badge stagione/parte (`tlBadge`) segue quest'ordine dall'alto verso il basso:

| Priorità | Condizione | Esito su `badgeText` | Esito su `tlBadge` / poster | Righe che decidono |
|---|---|---|---|---|
| 1 | `!item?.poster` | `null` (nessun badge episodio) | — | [StremioFormatter.js:61](../src/stremio/formatters/StremioFormatter.js#L61) |
| 2 | `isLandscapeEnabled === true` | Calcola `badgeText`, ma `posterErdbId = null` | `tlBadge` ignorato per composizione; usa `background` nudo | [StremioFormatter.js:338-343](../src/stremio/formatters/StremioFormatter.js#L338-L343) |
| 3 | Simulcast (`isAiringStateCatalog`) e `!info` (assente o > 3 gg) | `null` (`_itaBadge: false`, `shouldApplyEpisodeBadge: false`) | Nessun badge | [badges.js:100-102](../src/stremio/badges.js#L100-L102), [airing.js:781-788](../src/anime/airing.js#L781-L788) |
| 4 | Simulcast con `info.sub` / `info.dub` | Card base: `'EP ' + sub.episode` (o nessun badge se solo `dub`); clone `_ita_offset`: `'ITA ' + dub.episode` (`_itaBadge: false`) | `_forceBadgeText` vince su `_itaOnlyBadge`, `_forceEpisode`, `rawTMDB` e `videos` | [airing.js:790-808](../src/anime/airing.js#L790-L808), [StremioFormatter.js:64-66,259](../src/stremio/formatters/StremioFormatter.js#L64-L66) |
| 5 | Anime fuori dal simulcast (`isItemAnime(item)`) | Imposta `_itaOnlyBadge: true`: vince `'ITA'` se `animeDubbed`, altrimenti `null` (mai badge episodio) | `_itaOnlyBadge` azzera `tlBadge = null` | [badges.js:154-166](../src/stremio/badges.js#L154-L166), [StremioFormatter.js:69,366](../src/stremio/formatters/StremioFormatter.js#L69) |
| 6 | Scheda `/meta/` (`src/api/stremio.js`) | `shouldApplyEpisodeBadge: false`, `itaCacheBadge: await isMetaDubbed(...)` | Nessun badge episodio; usa file statico `_ITA` in cache se presente | [src/api/stremio.js:224-235](../src/api/stremio.js#L224-L235), [StremioFormatter.js:407-413](../src/stremio/formatters/StremioFormatter.js#L407-L413) |
| 7 | Non-anime con `shouldApplyEpisodeBadge: true` | Vince il primo non-nullo in `getEpisodeBadgeText`: `_forceEpisode` → `rawTMDB.next_episode_to_air` → `rawTMDB.last_episode_to_air` (se non `Ended`/`Canceled`) → `findLatestAiredEpisode(videos)` | Se `_itaBadge: true`, diventa `'ITA - ' + badgeText`; altrimenti se solo `_itaBadge: true`, diventa `'ITA'` | [StremioFormatter.js:71-99,259-267](../src/stremio/formatters/StremioFormatter.js#L71-L99) |
| 8 | Card `kitsu:` / `:absolute:` senza `_itaOnlyBadge` | Come sopra per `badgeText` | `tlBadge`: `S{actualSeason}` (`> 1`, oppure `1` se non long-running e non film) + `Pt{N}` (`_kitsuPart` dormiente vince su regex titolo) | [StremioFormatter.js:278-333](../src/stremio/formatters/StremioFormatter.js#L278-L333) |

---

## 2. Calcolo del badge episodio (`getEpisodeBadgeText` e `findLatestAiredEpisode`)

In [StremioFormatter.js:60-100](../src/stremio/formatters/StremioFormatter.js#L60-L100), `getEpisodeBadgeText(item)` valuta le sorgenti in questo ordine di precedenza:

1. Se `!item?.poster` → `null`.
2. Se `item._forceBadgeText` → restituisce la stringa forzata (usato dal simulcast: `EP n` / `ITA n`).
3. Se `item._itaOnlyBadge` → `null` (anime fuori dal catalogo novità: resta solo eventuale `ITA`).
4. Se `item._forceEpisode` → `Ep ${episode}` se Kitsu (`kitsu:` o `:absolute:`) o `season <= 1`, altrimenti `S${season} E${episode}`.
5. Se `item.rawTMDB` e `type` è `'series'` o `'anime'`:
   - `rawTMDB.next_episode_to_air?.episode_number` → `S${season_number || 1} E${episode_number}`;
   - altrimenti `rawTMDB.last_episode_to_air?.episode_number` se lo status non è `'Ended'` / `'Canceled'` → `S${season_number || 1} E${episode_number}`.
6. Fallback su `findLatestAiredEpisode(item.videos)` ([StremioFormatter.js:25-58](../src/stremio/formatters/StremioFormatter.js#L25-L58)):
   - esclude gli episodi «fantasma» (senza `overview`, senza thumbnail reale diversa da placeholder/`easyratingsdb.com`, e titolo mancante o generico `Episode N` / `Episodio N`);
   - include episodi con `released <= now` (o `released` assente come fallback);
   - ordina per `released` decrescente, a parità per `episode` decrescente;
   - formatta `Ep ${episode}` se `type === 'anime'` o `season <= 1`, altrimenti `S${season} E${episode}`.

### Badge di stagione e parte (`tlBadge`) per item Kitsu

Quando l'id della card è `kitsu:` (o `:absolute:`) e non ha `_itaOnlyBadge` ([StremioFormatter.js:280-333](../src/stremio/formatters/StremioFormatter.js#L280-L333)):
- legge `item.kitsuSeason || item.tmdbSeason || sampleVideo.tmdbSeason || sampleVideo.season` (o il match `(?:Stagione|Season)\s*(\d+)` dal nome);
- se `actualSeason > 1` → `S${actualSeason}`; se `actualSeason === 1` → `S1` salvo serie long-running (`videos.length > 50` con `tmdbTotalSeasons <= 1`) o film;
- se è presente `item._kitsuPart` (campo dormiente, non più scritto dopo la rimozione di `src/clients/kitsu.js`) o se il titolo contiene `(?:Parte|Part|Cour)\s*(\d+)` → aggiunge `Pt${N}` (ripulendo titolo da `Stagione X` / `Parte X`).

---

## 3. Badge `ITA` («disponibile in italiano»)

Dal 30/11/2026 (`0d81d46f` e `.scratch/media-ita/spec.md`), il flag `ita: true` significa **«disponibile in italiano»**: doppiaggio documentato da *Il Mondo dei Doppiatori* (`services/doppiaggi-source`) e `anime_airing_state` (AnimeUnity), **oppure** titoli con lingua originale italiana (`original_language = 'it'`). Il vecchio scanner torrent non esiste più.

### 3.1 I tre stati (`src/catalog/itaAnnotations.js`)

| Stato `ita` | Significato | Badge sul poster | Inclusione nel filtro `F.onlyIta` |
|---|---|---|---|
| `true` | Doppiato (scheda AG / AnimeUnity) **oppure** `original_language = 'it'` | **`ITA`** | Sì |
| `null` | Indecisione da omonimia in AG (non scritta come `false`) | Nessun badge | Sì (default permissivo `ita IS NOT FALSE`) |
| `false` (riga assente) | Nessuna traccia di doppiaggio né lingua italiana | Nessun badge | No (`OR "original_language" = 'it'` in `F.onlyIta`) |

### 3.2 Come il badge arriva sulle card e sulla scheda

`applyPostCacheBadges` ([src/stremio/badges.js:80-180](../src/stremio/badges.js#L80-L180)) legge uno **snapshot in RAM** di `ita_annotations.jsonl` ([src/catalog/itaAnnotations.js:36,105-134](../src/catalog/itaAnnotations.js#L105-L134), TTL **60 s**, politica `emptyAndRetry` se il file manca) invece della colonna Parquet, coprendo così anche i cataloghi che non passano da DuckDB (Trakt, hero, watchlist, simulcast).

La chiave è sempre `(tipo, tmdbId)` perché su TMDB migliaia di id numerici esistono sia in `movies` sia in `tv` (5.933 misurati il 04/10/2026; 5.972 sul dump del 29/11/2026). `annotationKeyFor` ([badges.js:27-60](../src/stremio/badges.js#L27-L60)) risolve:
- `tmdb:<tipo>:<id>` / `tmdb:<id>` → chiave diretta;
- `tt…` → ponte batch su DuckDB (`resolveImdbMap` → `indice.resolveImdbIds`, una sola query per pagina);
- `kitsu:…` → `animeMappingStore.resolveTmdbFromKitsu` o `doc.tmdbId` da `anime_airing_state`.

**Fallback controllato `movie` → `tv` sui film anime**: il writer delle annotazioni può classificare come `tv` alcuni film anime; per recuperarli senza contaminare i film omonimi, [`badges.js:139-147`](../src/stremio/badges.js#L139-L147) e `isMetaDubbed` in [src/stremio/meta.js:313-329](../src/stremio/meta.js#L313-L329) abilitano `allowTypeFallback` in `itaAnnotations.isDubbed` **solo** se `animeAiringState.isDubbedFilmDocForCard(doc, tmdbId, animeMappingStore)` ([src/anime/airing.js:642-647](../src/anime/airing.js#L642-L647)) verifica entrambe le prove (documento anime doppiato con `maxEp <= MOVIE_MAX_EPISODES = 3` e `resolveKitsuMovie(tmdbId)` presente).

### 3.3 Ri-formattazione post-cache e `BADGE_CATALOG_VERSION`

Il poster viene scelto quando la card viene formattata per la cache `catalog_page`, cioè *prima* di `applyPostCacheBadges`. Per questo sia il ramo anime sia il ramo non-anime in [badges.js:160-176](../src/stremio/badges.js#L160-L176) devono ri-eseguire `sanitizeCatalogMeta` quando il titolo ha `dubbed` o `shouldApplyEpisodeBadge`.

- **`BADGE_CATALOG_VERSION`**: vale **24** in [src/catalog/catalogDefinition.js:9](../src/catalog/catalogDefinition.js#L9) (riesportato in [`catalogHandler.js:387`](../src/stremio/catalogHandler.js#L387)). Va incrementato a ogni modifica alle regole di badge o composizione URL, altrimenti le voci già in cache (fino a 14 giorni) continuano a servire i vecchi URL (trappola già pagata alle versioni 18 e 19).
- **Scheda vs catalogo**: la rotta `/meta/` ([src/api/stremio.js:234](../src/api/stremio.js#L234)) passa `itaCacheBadge: await isMetaDubbed(response.meta, type)` a `sanitizeCatalogMeta` con `shouldApplyEpisodeBadge: false`, così la scheda del titolo usa il file composto `_ITA` senza disegnare il badge episodio.

---

## 4. Come nasce l'immagine del poster (`erdb-poster`, versione e coda)

YACA non disegna i badge in-process (niente `sharp`): la composizione è delegata all'istanza **ERDB** locale (`ERDB_LOCAL_BASE`), mentre l'app costruisce gli URL statici, serve i file da disco, rende on-miss con timeout corto e drena gli aggiornamenti in coda.

### 4.1 Nome del file e versione derivata dalla sorgente

Il formato del file è `<erdbId-sanificato>-<versione>[_<badge>].jpg` (es. `tmdb-movie-27205-460b8042_ITA.jpg`), prodotto da una sola funzione condivisa tra app e builder offline: `posterFileName` in [src/posters/erdb/build.js:71-84](../src/posters/erdb/build.js#L71-L84) (riesportata anche da [scripts/erdb-builder/build.js](../scripts/erdb-builder/build.js)).

`calcolaVersionePoster({ erdbId, badge, source })` in [src/stremio/formatters/posterBadgeVersion.js:43-52](../src/stremio/formatters/posterBadgeVersion.js#L43-L52) calcola `sha1(...).slice(0, 8)` su:
- `BADGE_IMG_VERSION` (hash SHA-1 della font `src/assets/fonts/noto-sans.ttf`, [posterBadgeVersion.js:11-24](../src/stremio/formatters/posterBadgeVersion.js#L11-L24));
- `erdbId` e `badge`;
- **token canonico dell'immagine sorgente** (`estraiTokenSorgente(source)`, [posterBadgeVersion.js:30-35](../src/stremio/formatters/posterBadgeVersion.js#L30-L35)), quando `source` è disponibile.

> **Superata il 16/11/2026** dal ticket 08 della mappa `ingestione-hardening`: la versione nel nome **ora dipende** anche dal token dell'immagine sorgente (privato di dominio, dimensione e estensione), così un cambio di poster su TMDB invalida il JPEG composto. Per permettere al builder offline e al drenatore asincrono (che ricevono solo `{ tipo, id, badge }`) di calcolare lo stesso hash, il token `erdbId → token` è persistito in `sorgenti.json` dentro `/data/erdb-cache` e letto con cache in RAM a 60 s da [src/posters/sorgenti.js](../src/posters/sorgenti.js).

In [StremioFormatter.js:368-414](../src/stremio/formatters/StremioFormatter.js#L368-L414):
- se `isLandscapeEnabled`, usa `background` (niente cache poster verticale);
- se c'è `badgeText` o `tlBadge`, costruisce l'URL composto `{host}/erdb-poster/{nomeFile}?fallback=...&badge=...&tlBadge=...` (`urlPosterComposto`);
- se è un `ITA` secco, preferisce `urlPosterInCache` (controllo O(1) in RAM tramite [src/posters/posterIndex.js](../src/posters/posterIndex.js), caricato al boot da [`index.js:221`](../index.js#L221) per evitare una `statSync` per ogni card) e solo su miss emette `urlPosterComposto`;
- se non ha né `badgeText` né `tlBadge` e `itaCacheBadge !== true`, tiene il poster TMDB nudo salvo hit già pronto in cache (`urlPosterInCache(hostUrl, posterErdbId, null)`).

### 4.2 La rotta `/erdb-poster/:file`, la coda Redis e il GC

In [src/api/staticPosters.js:258-309](../src/api/staticPosters.js#L258-L309):
1. Valida il nome (`isSafeFileName`, estensioni `.jpg`/`.jpeg`/`.webp`, `resolveInsideCacheDir`).
2. Se il file esiste (`filePresente` usa `posterIndex` in RAM se carico): serve il file con `Cache-Control: public, max-age=86400`.
3. Se il file manca: `chiediPosterAErdb` ([staticPosters.js:192-235](../src/api/staticPosters.js#L192-L235)) interroga `ERDB_LOCAL_BASE` con `Accept: image/jpeg`, magic check JPEG (`ff d8`), scrittura atomica `.tmp.<pid>-<n>` → `rename` e `posterIndex.aggiungi` — entro **`TIMEOUT_ERDB_MS = 5000` ms**.
4. Se ERDB non risponde o la scrittura fallisce: accoda l'evento su Redis (`mettiInCoda` → `codaEventi.push`, deduplicato per `tipo|id`, fire-and-forget), poi redirige (`302`) a `query.fallback` se l'host è in `FALLBACK_HOSTS` (`image.tmdb.org`, `media.kitsu.io`, `media.kitsu.app`, `images.metahub.space`, [staticPosters.js:87-103](../src/api/staticPosters.js#L87-L103)) oppure risponde `404` con `Cache-Control: public, max-age=300`.
5. **Drenatore asincrono**: [src/posters/drenaCodaPoster.js](../src/posters/drenaCodaPoster.js) + [src/posters/drenaPoster.js](../src/posters/drenaPoster.js) (timer `yaca-poster-eventi.timer`, batch default `10`, timeout `20 s`, ritenta fino a 5 volte per evento) risolve per gli anime sia l'id TMDB sia l'id Kitsu tramite `erdbIdsDaEvento` ([src/posters/posterDaEvento.js:288-315](../src/posters/posterDaEvento.js#L288-L315)) e aggiorna `versioni.json`.
6. **Garbage Collector**: [src/posters/gcPosterCache.js](../src/posters/gcPosterCache.js) rimuove `.tmp` orfani > **15 minuti** e poster con `mtime` > **60 giorni** (`ttlDays`), rispettando una grazia di **60 minuti** sui file recenti (`WRITER_GRACE_MS`), ignorando nomi non riconosciuti da `erdbIdDaNomeFile` e i metadati (`versioni.json`, `report.json`, `sorgenti.json`), e chiamando `posterIndex.rimuovi`. `dryRun` è `true` di default in invocazione programmatica.
7. **Rotta legacy**: `/images/poster/:type/:id/:episode/:cacheBuster?` ([src/api/stremio.js:281-298](../src/api/stremio.js#L281-L298)) non compone più: esegue un redirect `302` verso `/erdb-poster/...` (`urlPosterDaRottaLegacy`).

---

## 5. Badge Anime e catalogo Simulcast (`src/anime/airing.js`)

Fuori dal catalogo simulcast (`preset_anime_simulcast`), le card anime mostrano solo `ITA` secco (`_itaBadge: true` + `_itaOnlyBadge: true` in [src/stremio/badges.js:154-166](../src/stremio/badges.js#L154-L166)), grazie all'unione tra le annotazioni AG e `anime_airing_state` eseguita in `services/doppiaggi-source`.

Nel catalogo **Simulcast (Nuovi Episodi)** ([AiringStateProvider.js](../src/stremio/providers/AiringStateProvider.js) + [src/anime/airing.js](../src/anime/airing.js)):
- **Fonte**: campo `homeReleases` di `anime_airing_state` (scritto da `services/anime-source` dalla home di AnimeUnity), letto con snapshot L1 da **60 s** e politica `keepLastKnown` ([airing.js:292-308](../src/anime/airing.js#L292-L308)).
- **Freschezza della conferma**: `HOME_MAX_AGE_DAYS = 3` ([airing.js:53,365-389](../src/anime/airing.js#L53)): se `homeReleases.checkedAt` è più vecchio di 3 giorni, `getHomeInfo` restituisce `null` e il titolo esce dal simulcast invece di mostrare uscite stantie.
- **Card generate**:
  - card base: se `info.sub` è presente, riceve `_forceBadgeText: 'EP ' + info.sub.episode` e `_itaBadge: false`; se esiste solo `dub`, la card base resta senza badge ([airing.js:790-800](../src/anime/airing.js#L790-L800));
  - clone doppiato: se `info.dub` è presente, viene aggiunta una seconda card con `id: '${item.id}_ita_offset'`, `_forceBadgeText: 'ITA ' + info.dub.episode` e `_itaBadge: false` ([airing.js:801-808](../src/anime/airing.js#L801-L808)).
- **Tracciamento provenienza**: [AiringStateProvider.js:78](../src/stremio/providers/AiringStateProvider.js#L78) allega `meta._airingDocTmdbId` affinché `applyAiringStateBadges` ritrovi il documento nello snapshot anche quando `meta.id` è già diventato un `kitsu:` stagionale, e `senzaRiferimentoAiring` lo rimuove prima di emettere la risposta ([airing.js:744-749](../src/anime/airing.js#L744-L749)).
