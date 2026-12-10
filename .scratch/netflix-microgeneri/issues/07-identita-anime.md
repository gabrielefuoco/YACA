# 07 — Come un titolo viene marcato «anime» (e dove la SQL non lo sa)

Status: needs-triage
Type: research

## La regola canonica: tre stati, non una lingua

`isAnimeContent` (`src/anime/identita.js`) chiede prima allo store, e solo se lo store non sa passa all'euristica.

**1. Store — `animeMappingStore.statoAnime(tmdbId, tipo)` risponde uno di tre stati**

| stato | significato | fonte |
|---|---|---|
| `si` | è anime | id in `animeTmdbIdsMovie` (2.754) / `animeTmdbIdsShow` (4.342) oppure in `certifiedTmdbIds` (oggi 1) |
| `no` | non è anime, e l'euristica **non** si applica | id in `excludedTmdbIds` (oggi **0**) |
| `non-lo-so` | decide l'euristica | id assente da tutto |

Gli indici vengono dall'artefatto `anime-mappings.json` (schema 1, generato 26/10), prodotto da `services/anime-source/src/mappingIndex.js` incrociando **AniBridge + Fribb + Kitsu** (`tmdbToKitsu`, `kitsuToTmdb`, `malToTmdb`, `fribbIndex`). Non c'è nessun download a runtime.

Regola d'ordine: **exclude vince su indici e certify** — se un id sta in entrambi, vince `no` e lo store logga un warning.

**2. Euristica — si applica *solo* su `non-lo-so`**

`genere 16 (Animation)` **e** (`original_language === 'ja'` **oppure** una keyword che contiene `anime`, respingendo `anime-inspired|influenced|style`).

Un `si` prodotto dall'euristica non è definitivo: finisce nel buffer `candidatiCertify` e viene emesso come log aggregato al refresh, per essere promosso nell'artefatto.

Quindi: **la lingua originale non è il criterio**. È uno dei due rami di un'euristica che entra in gioco solo quando lo store non conosce l'id — ed è per questo che *Cyberpunk: Edgerunners* (`original_language = 'en'`) è anime a tutti gli effetti: sta nei mapping.

## Dove la SQL diverge

`F.animeOf(tipo)` (`src/indice/filters.js:151`) è un proxy:

```sql
"id" IN (SELECT "tmdb_id" FROM anime_mappings WHERE tipo = 't')
OR ("genres" LIKE genere 16 AND "original_language" = 'ja')
```

Mancano tre cose rispetto alla regola canonica:

1. **il ramo `exclude`** — oggi vuoto, quindi innocuo, ma strutturalmente assente: se domani si esclude un titolo, i cataloghi continuano a prenderlo;
2. **il ramo keyword «anime»** — misurato: **99 titoli** hanno una keyword anime e lingua ≠ `ja`, e la SQL non li vede (l'euristica sì);
3. **i tre stati** — la SQL è un OR secco, quindi un id in `exclude` verrebbe comunque preso dal ramo `genere 16 AND ja`.

## La trappola che mi ha ingannato

`preset.isAnime: true` **non produce SQL**. È un marcatore di asse: lo leggono `catalogKind`, i selettori di tipo del profilo e il filtro post-fetch che tiene solo gli item anime.

L'SQL `animeOf` compare solo se il flag sta **dentro il blocco `queries[0]`** (`buildPresetFromFilters` riceve solo quello). Per questo `preset_pop_anime` non ha nessuna clausola `anime_mappings` nella `where`, e per questo `preset_anime_west` ha dovuto dichiarare `isAnime: true` in entrambi i posti.

## Che cosa cambierebbe chiudere il buco

- Portare la regola canonica in SQL significherebbe materializzare `exclude` e la lista dei «keyword anime» nel dump: due righe in più nella tabella `anime_mappings` (`tipo = 'exclude'`), già che la tabella esiste.
- Il ramo keyword, in SQL, si può fare subito: `keywords LIKE '%anime%'` filtrato dalle eccezioni. Non è elegante, ma è misurato: 99 titoli oggi invisibili ai cataloghi.
