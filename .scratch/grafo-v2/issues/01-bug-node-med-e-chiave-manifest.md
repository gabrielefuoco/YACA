Status: open
Type: task
Blocked by: —

# 01 — I due bug Node: `med` che collassa e la chiave del manifest

## Perché

Due difetti nel confine Node, **indipendenti dal clustering** e misurati in produzione il 09/12/2026.
Il senior li mette al primo posto perché nessuna modifica al motore si può vedere finché ci sono.

**a) `medium: null` collassa a `'series'`.** In `src/pool/index.js:380`:

```js
const med = ctx.mediaType === 'movie' ? 'movie' : 'series';
```

`modo_generale`, `modo_anime` e `modo_bambini` hanno `leve.medium = null` (cioè **entrambi** i medium, vedi
`src/profile/modo.js`), ma qui `null` diventa `'series'`. Conseguenza misurata: **il servizio non riceve mai
`medium: null`**, quindi il ramo delle controparti in `interessi.scaffali` (`other_indices` +
`TAU_CONTROPARTE = 0.025`) è **codice morto in produzione**. Sul profilo reale i ratio delle controparti sono
38,1% e 44,2% — la soglia non è il problema, è che non si arriva mai lì.

**b) `cachedProfileShelves` non è chiavata sulle versioni del grafo.** La Map in RAM (`src/pool/index.js`,
`setCachedProfileShelves`/`getCachedProfileShelves`) è chiavata su `(profilo, medium)` e basta. Il manifest di
Stremio legge gli scaffali da lì (`src/stremio/manifest.js`, `getCachedProfileShelves`). Dopo il deploy del
grafo del 09/12 il servizio rispondeva col codice nuovo (`ricetta b0193d64f13fc293`) mentre il manifest
mostrava ancora i nomi vecchi — «Docufiction true crime», «Sitcom animate» — **per 20 minuti**, risolti solo
con `docker compose restart app`.

## Cosa deve uscire

1. **`med` corretto**:
   ```js
   const med = ctx.mediaType === 'movie' ? 'movie'
             : (ctx.mediaType === 'series' ? 'series' : null);
   ```
   Verificare che tutti i consumatori a valle tollerino `null`: `graphClient.scaffali(semi, {medium: med})`,
   `buildShelfCacheKey({medium: med})` (`src/cache/shelfKey.js` normalizza già `'all'`), e il ramo
   controparti di `interessi.scaffali`.
2. **La chiave della cache RAM include le versioni del grafo**: `setCachedProfileShelves` e
   `getCachedProfileShelves` prendono le `versioni` (da `graphClient.getGraphHealthVersionsCached()`) e le
   usano nella chiave — stessa disciplina di `buildShelfCacheKey`, che già le include. Se le versioni sono
   ignote, **non si scrive** in cache (bypass), come fa già `catalogHandler` per le righe hero.
3. Un test che lo tenga fermo: chiave diversa ⇒ cache mancata; versioni cambiate ⇒ manifest ricalcolato.

## Cosa NON deve uscire

- Nessun cambio al contratto HTTP di `POST /scaffali` (il servizio accetta già semi misti: `_chiave_seme`
   legge il `medium` di ogni seme).
- Nessun cambio al comportamento dei **preset** (non c'entrano) né a `modo_film`/`modo_serie`, che hanno un
  medium esplicito e devono restare invariati.
- Non toccare `CHIAVE_VERSIONE`/`HERO_CACHE_KEY_VERSION` per "far vedere" il cambiamento: se serve, è un bump
  dichiarato, non un trucco.

## Come si verifica

```bash
# 1. il payload ora porta medium:null nei tre modi
docker exec yaca-app node -e "/* stessa sonda di .scratch/grafo-cataloghi/dump.js */" | grep -o '"medium":"[a-z]*"'
# 2. il manifest cambia SENZA restart dell'app
curl -s "http://127.0.0.1:7860/<uuid>/manifest.json" | python3 -c "import json,sys;[print(c['name']) for c in json.load(sys.stdin)['catalogs']]"
# 3. la suite
py -m pytest tests -q        # baseline: 18 passed
```

Prova finale: cambiare `parametri.py` (una virgola basta), rifare il deploy del grafo, e verificare che il
manifest si aggiorni **senza** `restart app`.

---

## Riferimento Senior

§0.5 («`PROFILO_PESO = 0` e il ramo cross-medium sono debito morto mascherato da architettura»), §B.9 (la
patch a `index.js:380`), §F.18 punto 5 della critica, e il riepilogo operativo: «**(1)** correggere subito i
due bug Node».
