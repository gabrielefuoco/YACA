# Badge e indicazione `ITA`

Questo documento descrive lo stato attuale dell'indicazione di disponibilità in italiano (`ITA`) e dei badge dei cataloghi **YACA** dopo la rimozione di ERDB e della composizione grafica sui poster (mappa `.scratch/poster-e-cancellazioni`, ticket 01–03 e 10).

> **Superato il 25/12/2026**: non esiste più alcun renderer grafico sui poster né alcuna cache su disco (`/erdb-poster/:file`, `drenaCodaPoster`, `gcPosterCache`, `posterBadgeVersion`, `volumeContract`, `BADGE_IMG_VERSION`). I badge episodio (`S2 E5`, `EP 12`, `ITA 8`) e il badge stagione/parte (`tlBadge`: `S3`, `Pt2`) sono **stati persi** (decisione Q20 e ticket 10). L'unico indicatore rimasto è il suffisso **` · ITA`** nel **nome** del titolo (decisione Q19).

---

## 1. Come funziona oggi (`StremioFormatter.js` e `badges.js`)

1. **`sanitizeCatalogMeta`** ([src/stremio/formatters/StremioFormatter.js](../src/stremio/formatters/StremioFormatter.js)):
   - applica in modo **idempotente** il suffisso `SUFFISSO_ITA = ' · ITA'` tramite `formattaNomeIta(rawName, Boolean(item._itaBadge))`;
   - salva il nome pulito in `_rawName`, così un doppio passaggio di formattazione non raddoppia il suffisso e la revoca del doppiaggio (`_itaBadge: false`) lo rimuove;
   - mantiene lo strip storico di `Stagione X` / `Season X` dal nome (`pulisciNomeBase`, decisione Q20);
   - non disegna né inietta alcun badge nell'URL del poster (l'arte è risolta solo da `src/stremio/artPatterns.js`).
2. **`applyPostCacheBadges`** ([src/stremio/badges.js](../src/stremio/badges.js)):
   - legge lo snapshot in RAM di `ita_annotations.jsonl` ([src/catalog/itaAnnotations.js](../src/catalog/itaAnnotations.js), TTL 60 s, politica `emptyAndRetry`);
   - per ogni card non-simulcast calcola `dubbed` sulla chiave `(tipo, tmdbId)` (con supporto al fallback controllato `movie → tv` sui film anime verificato da `animeAiringState.isDubbedFilmDocForCard`) e ri-formatta con `_itaBadge: dubbed`;
   - la rotta `/meta/` ([src/api/stremio.js](../src/api/stremio.js)) passa `_itaBadge: await isMetaDubbed(response.meta, type)` a `sanitizeCatalogMeta`.
3. **Invalidazione su diff doppiaggi**: quando `services/doppiaggi-source` produce `ita_annotations.diff.json`, il passo 8 di [`ops/yaca-doppiaggi.sh`](../ops/yaca-doppiaggi.sh) invoca [`scripts/push-diff-in-coda.js`](../scripts/push-diff-in-coda.js), che invalida in Redis le pagine `tmdb_catalog:*` contenenti i titoli cambiati (evitando che una pagina in cache 14 giorni conservi il vecchio nome con o senza ` · ITA`).

---

## 2. I tre stati delle annotazioni ITA (`src/catalog/itaAnnotations.js`)

Il flag `ita: true` significa **«disponibile in italiano»**: doppiaggio documentato da *Il Mondo dei Doppiatori* (`services/doppiaggi-source`) e `anime_airing_state` (AnimeUnity), **oppure** lingua originale italiana (`original_language = 'it'`).

| Stato `ita` | Significato | Suffisso nel nome | Inclusione in `F.onlyIta` |
|---|---|---|---|
| `true` | Doppiato (AG / AnimeUnity) **o** `original_language = 'it'` | ` · ITA` | Sì |
| `null` | Indecisione da omonimia in AG | Nessuno | Sì (default permissivo `ita IS NOT FALSE`) |
| `false` (riga assente) | Nessuna traccia di doppiaggio né lingua italiana | Nessuno | No |

---

## 3. Simulcast anime (`src/anime/airing.js`)

Nel catalogo **Simulcast (Nuovi Episodi)** ([AiringStateProvider.js](../src/stremio/providers/AiringStateProvider.js) + [src/anime/airing.js](../src/anime/airing.js)):
- la fonte resta `homeReleases` in `anime_airing_state` con `HOME_MAX_AGE_DAYS = 3` e snapshot L1 da 60 s (`keepLastKnown`);
- `applyAiringStateBadges` ([src/anime/airing.js](../src/anime/airing.js)) **non produce più** `_forceBadgeText` / `EP n` / `ITA n` (persi con il ticket 10, come `tlBadge`);
- mantiene il clone `id: '${item.id}_ita_offset'` quando `info && info.dub` è presente, e rimuove il marker interno `_airingDocTmdbId` prima di emettere la risposta (`senzaRiferimentoAiring`).

---

## 4. `BADGE_CATALOG_VERSION`

`BADGE_CATALOG_VERSION` in [src/catalog/catalogDefinition.js](../src/catalog/catalogDefinition.js) entra nella chiave di cache delle pagine di catalogo (`catalog_page`) e va incrementato ogni volta che cambia il formato del nome o dell'arte.
