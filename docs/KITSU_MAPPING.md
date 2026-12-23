# Kitsu & TMDB: Strategia Ibrida di Mapping

Questo documento descrive come **YACA** classifica i contenuti anime (`_isAnime`), mappa gli identificativi TMDB↔Kitsu per serie multi-stagione e film, gestisce fallback/collisioni in `metaHandler` e integra gli id Kitsu nella cache poster ERDB. È rivolto a chi lavora su `src/anime/`, `src/stremio/meta.js` e `src/indice/`.

> **Superata il 23/12/2026** dal ticket 02 della mappa `cura-e-api`: `MODI_ABILITATI` non esiste più. La politica anime si legge dai `typeSelectors` passati dai consumatori (proiezione delle leve del tipo del profilo, `selettoriDaLeve` in [`src/profile/tipo.js`](../src/profile/tipo.js)): dove questo documento dice «con `MODI_ABILITATI=1` … `neutral`», leggi che senza selettore la politica è `neutral`.

---

## 1. L'incompatibilità strutturale e i confini del modulo Anime

- **TMDB** raggruppa tutte le stagioni di un anime sotto un unico id serie con `Season 1`, `Season 2`, ecc.
- **Kitsu** assegna un identificativo separato a ogni stagione/sequel/split-cour, con numerazione episodi che riparte da `1`.

Gli addon streaming Stremio (es. Torrentio) risolvono gli anime tramite id Kitsu (`kitsu:<kitsuId>:<episode>`). Tutta la logica anime applicativa è incapsulata dietro la porta unica [src/anime/index.js](../src/anime/index.js), composta da:
- [src/anime/identita.js](../src/anime/identita.js): regola canonica e marcatore `_isAnime`;
- [src/anime/mapping.js](../src/anime/mapping.js): store in RAM `animeMappingStore`;
- [src/anime/politica.js](../src/anime/politica.js): policy `only`/`favored`/`neutral`/`exclude` e moltiplicatori VSM;
- [src/anime/airing.js](../src/anime/airing.js): lettore di `anime_airing_state` (simulcast, vedi [EPISODE_BADGES.md](EPISODE_BADGES.md#5-badge-anime-e-catalogo-simulcast-srcanimeairingjs)).

---

## 2. Identità canonica anime, store a tre stati e `_isAnime`

### 2.1 Lo store `animeMappingStore` (`src/anime/mapping.js`)

L'app non scarica mai Anibridge o Fribb in proprio: legge l'artefatto atomico generato da `services/anime-source` tramite `snapshotDaArtefatto` con TTL **60 s** e politica `keepLastKnown` ([src/anime/mapping.js:30,116-127](../src/anime/mapping.js#L116-L127)). Il parsing di Anibridge/Fribb è **unico** (`buildMappingIndex` e `DEFAULT_FILENAME = 'anime-mappings.json'` importati da [services/anime-source/src/mappingIndex.js](../services/anime-source/src/mappingIndex.js), [mapping.js:26](../src/anime/mapping.js#L26)).

Ordine di risoluzione del file artefatto (`mappingPath()` in [mapping.js:32-48](../src/anime/mapping.js#L32-L48)):
1. `ANIME_MAPPING_PATH` oppure `ANIME_MAPPINGS_PATH`;
2. `anime-mappings.json` (fallback legacy `anime_mapping.json`) nella cartella `ANIME_MAPPING_DIR` → `TMDB_DUMP_DIR` → `/data/tmdb` → `.cache/tmdb`.

L'artefatto unisce tre sorgenti:
1. **Anibridge**: cluster multi-provider (AniDB, AniList, MAL, LiveChart, Kitsu) con range e offset per convertire `(tmdbId, season, episode)` in `(kitsuId, kitsuEpisode)`.
2. **Fribb (`anime-list-mini`)**: mapping incrociato Kitsu/AniDB/AniList/MAL/TMDB inclusi i film (`tmdbToKitsuMovie`, dove `themoviedb_id.movie` può essere un array di varianti/rifacimenti).
3. **Override locali (`certify` ed `exclude`)**: definiti in `services/anime-source/data/anime-overrides.json` e inclusi nell'artefatto (`certifiedTmdbIds` / `excludedTmdbIds`, [mapping.js:225-230](../src/anime/mapping.js#L225-L230)).

I set in RAM sono separati per tipo (`animeTmdbIdsMovie` e `animeTmdbIdsShow`, esposti da `idsByType()`, [mapping.js:255-260](../src/anime/mapping.js#L255-L260)). Chiamare `isAnimeTmdbId(id, tipo)` senza `tipo` emette un warning one-shot e ricade sull'unione `isAnimeTmdbIdAny` ([mapping.js:606-630](../src/anime/mapping.js#L606-L630)).

#### Schema del file `anime-mappings.json`, chi scrive e chi legge

- **Chi scrive**: `produceMappingIndex` in [services/anime-source/src/mappingIndex.js:350-390](../services/anime-source/src/mappingIndex.js#L350-L390) (chiamato da [services/anime-source/src/identity.js:465](../services/anime-source/src/identity.js#L465)) tramite scrittura atomica `.tmp.<ts>.<pid>` → `rename` (`writeMappingIndexAtomic`, [mappingIndex.js:310-336](../services/anime-source/src/mappingIndex.js#L310-L336)).
- **Chi legge**: esclusivamente `AnimeMappingStore._leggiArtefatto` / `applyArtifact` in [src/anime/mapping.js:148-249](../src/anime/mapping.js#L148-L249) (snapshot in RAM con TTL **60 s**).
- **Campi dell'artefatto** (`buildMappingIndex`, [mappingIndex.js:274-299](../services/anime-source/src/mappingIndex.js#L274-L299)):

| Campo | Tipo | Contenuto |
|---|---|---|
| `schemaVersion` | `number` | `SCHEMA_VERSION = 1` ([mappingIndex.js:18,275](../services/anime-source/src/mappingIndex.js#L18)) |
| `generatedAt` | `string` | Timestamp ISO-8601 di generazione ([mappingIndex.js:276](../services/anime-source/src/mappingIndex.js#L276)) |
| `sources`, `provenance` | `object` | `{ anibridge, fribb, overrides }` con `{ url\|path, fetchedAt, rowCount }` ([mappingIndex.js:256-278](../services/anime-source/src/mappingIndex.js#L256-L278)) |
| `animeTmdbIdsMovie`, `animeTmdbIdsShow` | `string[]` | ID TMDB anime per film e serie dopo merge AniBridge + Fribb + `certify` − `exclude` ([mappingIndex.js:230-249,279-280](../services/anime-source/src/mappingIndex.js#L230-L249)) |
| `anibridgeTmdbIds`, `anibridgeShowTmdbIds`, `anibridgeMovieTmdbIds` | `string[]` | ID TMDB estratti dai nodi `tmdb_show:` / `tmdb_movie:` di AniBridge ([mappingIndex.js:203-208,281-283](../services/anime-source/src/mappingIndex.js#L203-L208)) |
| `certifiedTmdbIds`, `excludedTmdbIds` | `string[]` | Insiemi deduplicati degli ID in override (`exclude` vince su `certify`, [mappingIndex.js:81-82,284-285](../services/anime-source/src/mappingIndex.js#L81-L82)) |
| `certify`, `exclude` | `Array<{ tmdbId, title, note }>` | Record completi degli override validi ([mappingIndex.js:67-71,85-89,286-287](../services/anime-source/src/mappingIndex.js#L67-L71)) |
| `tmdbToKitsu`, `tmdbToKitsuMovie`, `kitsuToTmdb`, `kitsuToTmdbType`, `malToTmdb` | `Array<[string, string\|number]>` | Coppie `[chiave, valore]` serializzate dalle rispettive `Map` ([mappingIndex.js:288-292](../services/anime-source/src/mappingIndex.js#L288-L292)) |
| `tmdbToAnimeNode` | `Array<[string, Array<{ bridgeNode, rules }>]>` | Chiave `${tmdbId}:${season}`; `bridgeNode: { p: 'anidb'\|'anilist'\|'mal', id }`, `rules: [{ start, end, offset }]` ([mappingIndex.js:181-225,293](../services/anime-source/src/mappingIndex.js#L181-L225)) |
| `fribbIndex` | `{ anidb, anilist, mal }` | Ciascuno è `Array<[string, number]>` verso `kitsu_id` ([mappingIndex.js:94,105-109,294-298](../services/anime-source/src/mappingIndex.js#L105-L109)) |

- **Valori ammessi di `statoAnime(tmdbId, tipo)`** ([mapping.js:372-398](../src/anime/mapping.js#L372-L398)): `'si'` | `'no'` | `'non-lo-so'`.

### 2.2 La regola canonica a tre stati (`isAnimeContent`)

In [src/anime/identita.js:127-181](../src/anime/identita.js#L127-L181), `isAnimeContent` interroga prima `animeMappingStore.statoAnime(tmdbId, tipo)` ([mapping.js:372-398](../src/anime/mapping.js#L372-L398)):

| Risposta `statoAnime` | Condizione | Esito `isAnimeContent` |
|---|---|---|
| `'si'` | Presente in `animeTmdbIdsMovie`/`Show` o `certify` (e non escluso) | `true` |
| `'no'` | Presente in `exclude` (**vince sempre** anche su indici e `certify`) | `false` — **ferma l'euristica** |
| `'non-lo-so'` | Assente dallo store (o store non disponibile) | Decide l'euristica TMDB |

**Euristica TMDB** (eseguita solo su `'non-lo-so'`, identica per film e serie):
`hasAnimationGenre(genreIds)` (genere `16`) **E** (`originalLanguage === 'ja'` **OPPURE** keyword che contiene `'anime'` case-insensitive escludendo `\banime[- ]?(inspired|influenced|style)\b`, [identita.js:58-62,164-180](../src/anime/identita.js#L58-L62)).

Quando l'euristica risponde `true` su un titolo `'non-lo-so'`, registra `{ id, title }` in `candidatiCertify` e lo svuota in una singola riga di log aggregata a ogni refresh dello store (`flusheLogCandidatiCertify`, [identita.js:23-48](../src/anime/identita.js#L23-L48), [mapping.js:183](../src/anime/mapping.js#L183)).

### 2.3 Il marcatore unico `_isAnime` (`normalizeAnimeMarker`)

`normalizeAnimeMarker(item, options)` ([src/anime/identita.js:246-288](../src/anime/identita.js#L246-L288)) è l'unico contratto di normalizzazione:
- se `item._isAnime` è già boolean, lo restituisce subito senza ricalcolare;
- prove positive immediate: `item.type === 'anime'`, oppure `id` (ripulito da `_ita_offset`) che inizia con `kitsu:` o `anilist:`;
- altrimenti chiama `isAnimeContent(...)` estraendo `tmdbId` (`extractAnimeTmdbId`, tollera `tmdb:<id>` e `tmdb:<tipo>:<id>`), generi, lingua e keyword;
- in assenza di prove imposta `ANIME_MARKER_DEFAULT = false` (`_isAnime = false`).

I consumatori applicano `normalizeAnimeMarker` ai boundary della pipeline: [duckDbProvider.js:373,504](../src/indice/duckDbProvider.js#L373), [StremioFormatter.js:255](../src/stremio/formatters/StremioFormatter.js#L255), [catalogHandler.js:225,262](../src/stremio/catalogHandler.js#L225), [badges.js:87](../src/stremio/badges.js#L87) e [meta.js:137,293](../src/stremio/meta.js#L137) (che in `buildResponseMeta` opera sulla copia senza mutare l'oggetto in `final_meta_cache`).

> [!WARNING]
> Il suffisso `_ita_offset` del simulcast non cambia l'identità: `extractAnimeTmdbId`, `normalizeAnimeMarker` e `metaHandler` lo rimuovono prima di ogni lookup.

### 2.4 Tabella DuckDB `anime_mappings` e filtro SQL `F.animeOf(tipo)`

A ogni load/refresh (`syncDuckDb`, [mapping.js:262-274](../src/anime/mapping.js#L262-L274)) e dopo la riapertura del database (`ensureFreshHandle`), lo store popola in DuckDB la tabella:

```sql
CREATE TABLE anime_mappings (tmdb_id BIGINT, tipo VARCHAR, PRIMARY KEY (tmdb_id, tipo));
```

via `duckDbStore.updateAnimeMapping(idsByType)` ([src/indice/duckDbStore.js:663-723](../src/indice/duckDbStore.js#L663-L723)), che esige la forma `{ movie: [...], tv: [...] }`, rimuove eventuali prefissi/suffissi stagionali (`:1`), deduplica e scarta i non numerici.

Il filtro SQL corrispondente in [src/indice/filters.js:159-165](../src/indice/filters.js#L159-L165) è **`F.animeOf(tipo)`** (`tipo` normalizzato a `'movie'|'tv'`):

```sql
("id" IN (SELECT "tmdb_id" FROM anime_mappings WHERE tipo = '<t>')
 OR (list_contains(..., 16) AND "original_language" = 'ja'))
```

La regola SQL esclude intenzionalmente le keyword TMDB (fragili e fonte di falsi positivi). La copertura del dump Parquet verso i titoli del simulcast non è totale (misurata il **22/09/2026**: 114 serie in `tv`, 99 in `movies`, 64 assenti su 235 documenti — 73%): i titoli assenti dal Parquet vengono saltati da `AiringStateProvider` ([AiringStateProvider.js:69](../src/stremio/providers/AiringStateProvider.js#L69)).

### 2.5 Politica Anime (`src/anime/politica.js`)

`resolveAnimePolicy(profile, typeSelectors)` ([politica.js:83-99](../src/anime/politica.js#L83-L99)) applica `typeSelectors.anime` se presente (`only`, `favored`, `neutral`, `exclude`); in assenza di selettore ritorna `'neutral'` (il vecchio calcolo automatico da quota DNA è stato rimosso dal percorso vivo; il ramo `MODI_ABILITATI=1` che lo diceva è **superato** il 23/12/2026 dal ticket 02 della mappa `cura-e-api` — oggi vale sempre). `computeAnimeScoreMultiplier(item, policy, tipo)` ([politica.js:139-151](../src/anime/politica.js#L139-L151)) applica:
- `only`: `1.25` anime / `0.4` non-anime;
- `favored`: `1.15` / `0.85`;
- `neutral`: `1.0`;
- `exclude`: `0.4` / `1.0`.

---

## 3. Risoluzione episodica e Consensus Voting (`src/stremio/meta.js`)

Per le serie anime, `getTmdbMetaDetails` in [`src/clients/tmdb.js`](../src/clients/tmdb.js) non scarica le stagioni di sua iniziativa; [src/stremio/meta.js:357-405,488-492](../src/stremio/meta.js#L357-L405) scarica la griglia episodi TMDB tramite `arricchisciEpisodiSerie` → `resolveAnimeEpisodes` (solo se `videos` è ancora vuoto e `_numberOfSeasons` è presente) e poi invoca `applyKitsuMappingToMeta(meta, tmdbId)` ([meta.js:134-176](../src/stremio/meta.js#L134-L176)).

### 3.1 Serie multi-stagione (`resolveKitsu`)

`animeMappingStore.resolveKitsu(tmdbId, season, episode)` ([src/anime/mapping.js:429-512](../src/anime/mapping.js#L429-L512)) lavora in tre passi:
1. **Selezione per range più stretto**: legge `tmdbToAnimeNode.get("${tmdbId}:${tSeason}")`, filtra le regole con `tEpisode` in `[rule.start, rule.end]` e tiene solo quelle con `width = rule.end - rule.start` minimo (la regola più specifica scarta quelle larghe).
2. **Votazione**: risolve `kitsuId` via `fribbIndex[mapping.bridgeNode.p]`, calcola `kitsuEpisode = tEpisode + rule.offset` e raggruppa per `kitsuId:kitsuEpisode` contando i voti (`count * 100`).
3. **Spareggio ponderato**: a parità di voti usa `bestProviderScore` con pesi `anilist: 5`, `mal: 4`, `anidb: 3`, `livechart: 2`, `kitsu: 1`.

Ogni episodio mappato riceve `video.id = 'kitsu:' + mapped.kitsuId + ':' + mapped.kitsuEpisode`. Per i **film anime** (`meta.type === 'movie'`), `applyKitsuMappingToMeta` usa `resolveKitsuMovie(tmdbId)` e imposta `meta.behaviorHints.defaultVideoId = 'kitsu:' + kitsuId` ([meta.js:140-149](../src/stremio/meta.js#L140-L149)).

### 3.2 Miss, collisioni e contatori in RAM

- **Nessun fallback euristico**: episodi non coperti (es. special/OVA non mappati) restano con l'id TMDB nativo (`tmdb:<id>:<S>:<E>`).
- **Collisioni (`usedKitsuIds`, [meta.js:153-166](../src/stremio/meta.js#L153-L166))**: se due episodi TMDB producono lo stesso `kitsu:{id}:{ep}`, solo il primo lo riceve e il duplicato mantiene l'id nativo.
- **Monitoraggio aggregato in RAM (`kitsuStats`, [meta.js:29-132](../src/stremio/meta.js#L29-L132))**: `recordMiss` e `recordCollision` aggiornano due `Map` limitate a `MAX_TRACKED_KEYS = 200` (espulsione per frequenza minima) ed emettono `[KitsuMapping Stats]` con top-5 ogni `LOG_INTERVAL_MISSES = 50` miss, `LOG_INTERVAL_COLLISIONS = 10` collisioni, oppure ogni `LOG_INTERVAL_MS = 10 minuti`.

### 3.3 Regole anti-collisione (elenco numerato)

1. **Separazione `movie` / `tv` negli insiemi TMDB**: film e serie restano disaccoppiati in `animeTmdbIdsMovie` e `animeTmdbIdsShow` sia in build ([mappingIndex.js:230-249](../services/anime-source/src/mappingIndex.js#L230-L249)) sia nello store ([mapping.js:296-348](../src/anime/mapping.js#L296-L348)), ed esposti separatamente da `idsByType()` ([mapping.js:255-260](../src/anime/mapping.js#L255-L260)).
2. **Chiave primaria `(tmdb_id, tipo)` in DuckDB**: `anime_mappings` usa `PRIMARY KEY (tmdb_id, tipo)` ([duckDbStore.js:663-723](../src/indice/duckDbStore.js#L663-L723)) e `F.animeOf(tipo)` filtra `WHERE tipo = '<t>'` ([filters.js:159-165](../src/indice/filters.js#L159-L165)).
3. **Guardia sul `tipo` mancante in `isAnimeTmdbId`**: invocare `isAnimeTmdbId(id, tipo)` senza `tipo` registra un warning one-shot con stack trace prima di ricadere su `isAnimeTmdbIdAny` ([mapping.js:606-630](../src/anime/mapping.js#L606-L630)).
4. **Precedenza assoluta di `exclude`**: un ID in `exclude` è scartato da `certify` in build ([mappingIndex.js:81-82](../services/anime-source/src/mappingIndex.js#L81-L82)), cancellato da `movieSet`/`showSet` ([mappingIndex.js:245-249](../services/anime-source/src/mappingIndex.js#L245-L249), [mapping.js:335-344](../src/anime/mapping.js#L335-L344)), e fa restituire `'no'` a `statoAnime` fermando l'euristica ([mapping.js:383-391](../src/anime/mapping.js#L383-L391), [identita.js:147-149](../src/anime/identita.js#L147-L149)).
5. **Normalizzazione TMDB prima del lookup**: `_tmdbIdPuro` ([mapping.js:593-597](../src/anime/mapping.js#L593-L597)) ed `extractAnimeTmdbId` ([identita.js:186-204](../src/anime/identita.js#L186-L204)) rimuovono `_ita_offset`, `tmdb:`, `tmdb:tv:`, `tmdb:movie:` e segmenti `:stagione:episodio`.
6. **Filtro anti-falsi positivi sulle keyword**: `isAnimeKeywordString` esclude `\banime[- ]?(inspired|influenced|style)\b` ([identita.js:58-62](../src/anime/identita.js#L58-L62)) e `F.animeOf` non interroga le keyword TMDB in SQL ([filters.js:159-165](../src/indice/filters.js#L159-L165)).
7. **Range più stretto + tie-break ponderato in `resolveKitsu`**: vince il range con `width = rule.end - rule.start` minimo ([mapping.js:448-466](../src/anime/mapping.js#L448-L466)) e a parità di voti decide `providerWeights` (`anilist: 5 > mal: 4 > anidb: 3 > livechart: 2 > kitsu: 1`, [mapping.js:489-509](../src/anime/mapping.js#L489-L509)).
8. **Set `usedKitsuIds` sugli episodi**: in `applyKitsuMappingToMeta`, un `kitsu:{id}:{ep}` già assegnato lascia l'episodio successivo sull'id TMDB nativo e incrementa `kitsuStats.collisions` ([meta.js:153-166](../src/stremio/meta.js#L153-L166)).
9. **Esclusione anime in `alignVideoIdsToRequestedForm`**: la riscrittura in `tt…:S:E` esce immediatamente se `normalizeAnimeMarker(meta)` è `true` e ignora ogni id `kitsu:` ([meta.js:184,200](../src/stremio/meta.js#L184)).

> [!NOTE]
> `alignVideoIdsToRequestedForm` ([src/stremio/meta.js:181-214](../src/stremio/meta.js#L181-L214)) riscrive gli id episodio delle serie standard in `tt…:S:E`, ma esce subito quando `normalizeAnimeMarker(meta)` è `true` (e ignora qualsiasi id `kitsu:`), così gli episodi anime mantengono `kitsu:{id}:{ep}` e il relativo fallback TMDB.

---

## 4. Poster ERDB e `resolveKitsuDaTmdbId`

- **Chiave ERDB**: `getErdbId` ([StremioFormatter.js:112-114](../src/stremio/formatters/StremioFormatter.js#L112-L114)) mantiene `kitsu:<id>` invariato per gli item Kitsu, così ERDB serve la copertina della singola stagione anziché quella generica TMDB della serie.
- **Lista offline anime**: [scripts/erdb-builder/dump-list-anime.js](../scripts/erdb-builder/dump-list-anime.js) incrocia Fribb con `movies.parquet` e `tv.parquet` (gestendo `themoviedb_id.movie` come array) ed emette `{ erdbId: "kitsu:{id}", badge: "ITA" }` per [src/posters/erdb/build.js](../src/posters/erdb/build.js).
- **Risoluzione a runtime con motivo (`resolveKitsuDaTmdbId`)**: [src/anime/mapping.js:79-86,559-591](../src/anime/mapping.js#L559-L591) distingue 6 motivi (`MOTIVI_RESOLVE_KITSU`: `mappato`, `non_e_un_anime`, `anime_senza_kitsu`, `store_non_pronto`, `tipo_non_gestito`, `id_mancante`). Il drenatore [src/posters/drenaCodaPoster.js:129-158](../src/posters/drenaCodaPoster.js#L129-L158) conta i motivi e segnala `store_non_pronto` così i poster anime non vengono ricostruiti solo lato TMDB in silenzio.

---

## 5. ~~Part Detection via `src/clients/kitsu.js`~~ — superata dal 09/07/2026

> [!CAUTION]
> Il modulo `src/clients/kitsu.js` (insieme a `TmdbToKitsuMapper.js`, `KitsuProvider` e `TmdbToKitsuMapping`) è stato rimosso il **09/07/2026** (commit `a028ff6`). Nessun codice popola più `item._kitsuPart`, quindi il ramo `if (item._kitsuPart)` in [StremioFormatter.js:313-319](../src/stremio/formatters/StremioFormatter.js#L313-L319) è dormiente.

Resta invece attivo il fallback testuale sul titolo dell'item in [StremioFormatter.js:291-296,321-336](../src/stremio/formatters/StremioFormatter.js#L321-L336): se il nome contiene `Stagione|Season N` o `Parte|Part|Cour N`, `sanitizeCatalogMeta` estrae rispettivamente `S{N}` e `Pt{N}` in `tlBadge` (quando il badge stagione/parte è attivo) e ripulisce la dicitura da `baseName`.
