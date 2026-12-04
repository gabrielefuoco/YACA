# Date dinamiche nei preset e impatto sulla cache

Questo documento spiega perché **7** dei **254** preset curati (più **1** annuale) contengono una data dinamica nella propria definizione, come quella data entra nella query SQL di DuckDB e nella chiave di cache, e perché questi sette cataloghi usano un TTL dedicato di **36 ore** invece dei 14 giorni standard. È rivolto a chi modifica [src/catalog/presets.js](../src/catalog/presets.js), [catalogDefinition.js](../src/catalog/catalogDefinition.js) o le politiche TTL in [catalogHandler.js](../src/stremio/catalogHandler.js).

> [!NOTE]
> Documento nato dall'indagine del ticket 47b (03–04/10/2026) e aggiornato allo stato del codice verificato il **04/12/2026** (`254` preset totali, cache giornaliera in `getPresets()` e TTL `DAILY_WINDOW_CATALOG_IDS` a 36 ore già attivi).

---

## 1. I sette preset giornalieri (e l'ottavo annuale)

In [src/catalog/presets.js:55-79](../src/catalog/presets.js#L55-L79), `getPresets()` mantiene una cache in RAM per giorno UTC (`_cachePresets = { giorno, valore }`) e ricostruisce i **254** preset tramite `_costruisciPresets()` allo scoccare della mezzanotte UTC, calcolando quattro soglie scorrevoli rispetto a `today`:
- `todayStr`: data odierna in formato `YYYY-MM-DD` (riga 67);
- `twoMonthsAgoStr`: `-2 mesi` (riga 71);
- `sixMonthsAgoStr`: `-6 mesi` (riga 75);
- `recentEpisodesWindowStr`: `-45 giorni` (riga 79).

Misura verificata su `getPresets()` il **04/12/2026** (`254` preset totali): esattamente **7** preset producono una definizione che cambia ogni giorno:

| # | `id` preset | Riga (`presets.js`) | Nome | Finestra / segnale usato |
|---|---|---|---|---|
| 1 | `preset_new_movies` | [89](../src/catalog/presets.js#L89) | `Nuove uscite (Film)` | `primary_release_date.lte: todayStr`, `.gte: twoMonthsAgoStr` |
| 2 | `preset_new_series` | [90](../src/catalog/presets.js#L90) | `Nuove uscite (Serie)` | `first_air_date.lte: todayStr`, `.gte: sixMonthsAgoStr` |
| 3 | `preset_new_series_eps` | [91](../src/catalog/presets.js#L91) | `Episodi recenti` | `air_date.lte: todayStr`, `.gte: recentEpisodesWindowStr` |
| 4 | `preset_anime_shonen` | [261](../src/catalog/presets.js#L261) | `Anime: battle shōnen` | `permissive_recent: true` (`-6 mesi` calcolati dal provider) |
| 5 | `preset_anime_shoujo` | [263](../src/catalog/presets.js#L263) | `Anime: shōjo` | `permissive_recent: true` (`-6 mesi` calcolati dal provider) |
| 6 | `preset_anime_mecha` | [265](../src/catalog/presets.js#L265) | `Anime: mecha & robot` | `permissive_recent: true` (`-6 mesi` calcolati dal provider) |
| 7 | `preset_anime_isekai` | [266](../src/catalog/presets.js#L266) | `Anime: isekai & fantasy` | `permissive_recent: true` (`-6 mesi` calcolati dal provider) |

Ottavo caso che varia **una volta all'anno** (non ogni giorno):

| 8 | `preset_top_current_year` | [293](../src/catalog/presets.js#L293) | `Il meglio dell'anno` | `primary_release_year: today.getFullYear()` |

---

## 2. Come la data entra nella `WHERE` SQL

La data non è un metadato decorativo: finisce direttamente nella clausola `WHERE` eseguita da DuckDB, quindi i risultati attesi cambiano ogni giorno.

### I tre preset «Nuove uscite» / «Episodi recenti»

In [src/indice/duckDbProvider.js:170-174](../src/indice/duckDbProvider.js#L170-L174), `buildPresetFromFilters` legge i limiti `YYYY-MM-DD` da `queries[0]` e li traduce su `"release_date"` (film) o `"first_air_date"` (serie):

```javascript
const dateCol = isTv ? '"first_air_date"' : '"release_date"';
const dateGte = q['primary_release_date.gte'] || q['first_air_date.gte'] || q['air_date.gte'];
const dateLte = q['primary_release_date.lte'] || q['first_air_date.lte'] || q['air_date.lte'];
if (dateGte) where.push(`${dateCol} >= '${dateGte}'`);
if (dateLte) where.push(`${dateCol} <= '${dateLte}'`);
```

Ogni giorno il pavimento esclude i titoli usciti oltre la finestra (-2 mesi, -6 mesi o -45 giorni) e il soffitto ammette quelli del giorno corrente. Togliere quelle chiavi da `queries[0]` eliminerebbe il filtro temporale trasformando i tre preset in cataloghi generici ordinati per popolarità.

### I quattro preset anime con `permissive_recent`

I quattro preset anime (`preset_anime_shonen`, `preset_anime_shoujo`, `preset_anime_mecha`, `preset_anime_isekai`) dichiarano `permissive_recent: true` e `vote_count.gte: 50` senza passare un `recent_since` esplicito nel preset. In [src/indice/duckDbProvider.js:50-63](../src/indice/duckDbProvider.js#L50-L63), se `q.recent_since` è assente, il builder calcola autonomamente `recentDate` (`-6 mesi` per TV, `-2 mesi` per film) e chiama `F.permissiveFloor` ([src/indice/filters.js:117-126](../src/indice/filters.js#L117-L126)):

```sql
("vote_count" >= 50 OR ("first_air_date" IS NOT NULL AND "first_air_date" >= '<YYYY-MM-DD>'))
```

La data funziona come soglia permissiva per le uscite dell'ultimo semestre con meno di 50 voti; anche qui `where` cambia ogni giorno per costruzione.

### `preset_top_current_year`

In [src/indice/duckDbProvider.js:176-182](../src/indice/duckDbProvider.js#L176-L182) + `F.releasedInYear` ([src/indice/filters.js:143](../src/indice/filters.js#L143)), `primary_release_year` genera `"release_date" BETWEEN '<anno>-01-01' AND '<anno>-12-31'`, restando stabile per tutto l'anno solare.

---

## 3. Perché la data entra nella chiave di cache

In [src/stremio/catalogHandler.js:152-163](../src/stremio/catalogHandler.js#L152-L163), `buildCatalogDesc` ([src/catalog/catalogDefinition.js:86-141](../src/catalog/catalogDefinition.js#L86-L141)) inserisce in `dipendenze.invalida.catalogDef` il risultato di `canonicalCatalogDefinition(catalogMeta)` ([src/catalog/catalogDefinition.js:16-33](../src/catalog/catalogDefinition.js#L16-L33)), poi passato a `cache.deriva` ([src/cache/index.js:189-225](../src/cache/index.js#L189-L225)) e `generateRequestHash` ([src/cache/requestHash.js:14-38](../src/cache/requestHash.js#L14-L38)).

`canonicalCatalogDefinition()` serializza **tutto** l'oggetto catalogo in forma canonica a chiavi ordinate (escludendo solo `_id` e `__v`), comprese `queries` e `where`:
- **Meccanismo**: non esiste un ramo speciale per le date; la data entra nella chiave perché fa parte di `queries`/`where` dell'oggetto serializzato.
- **Correttezza**: poiché la data determina la `WHERE` SQL, escluderla dalla chiave farebbe servire la finestra di ieri sotto la richiesta di oggi.

---

## 4. TTL dedicato a 36 ore (`DAILY_WINDOW_CATALOG_IDS`)

Poiché la chiave di cache di questi 7 preset cambia allo scoccare della mezzanotte UTC, la voce del giorno precedente non verrà mai più riletta. Lasciarla sul TTL standard di 14 giorni (`CACHE_TTL_MS` in [src/config.js:23](../src/config.js#L23)) occuperebbe spazio su Redis con chiavi morte per due settimane.

Per questo:
1. [src/catalog/registry.js:435-447](../src/catalog/registry.js#L435-L447) definisce `DAILY_WINDOW_CATALOG_IDS` con esattamente questi **7** ID e l'helper `isDailyWindowCatalog(id)`.
2. [src/stremio/catalogHandler.js:326, 333, 337](../src/stremio/catalogHandler.js#L326-L338) abbatte il TTL effettivo a `TTL_DAILY_WINDOW = 36 * 60 * 60 * 1000` (**36 ore**) tramite `Math.min(ttlEffettivo, TTL_DAILY_WINDOW)`: copre l'intera giornata di validità più un margine operativo prima della scadenza automatica su Redis.

`preset_top_current_year` resta fuori da `DAILY_WINDOW_CATALOG_IDS` perché la sua definizione cambia una sola volta l'anno (1 gennaio).
