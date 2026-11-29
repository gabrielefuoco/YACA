# Diagnosi — «le serie della watchlist si aprono come film»

29/11/2026. Risposta al handoff (`handoff.md`, stesso folder). Le sezioni sono le chiavi di una
mappa, non capitoli: si legge per voce.

---

## 1. Sintomo

`GET /:user/:ver/meta/series/tt1442449.json` (Spartacus) risponde `type: "series"`, `name`
giusto, `videos: []`. Stremio disegna una serie con `videos` vuoto **esattamente come un film**:
niente stagioni, niente episodi, «durata» invece del numero di episodi. Tutte le serie del
catalogo `yaca_watchlist_series` — cioè tutte quelle con id **IMDb** (`tt…`).

Riprodotto sulla box prima di toccare niente:

```bash
ssh matebook 'curl -s http://127.0.0.1:7860/REOZrGNRr3/BauPSauk/meta/series/tt1442449.json'
# {'id': 'tt1442449', 'type': 'series', 'name': 'Spartacus', 'videos': 0}
```

## 2. Causa

**L'id TMDB arriva in due forme e il percorso degli episodi vuole una sola di quelle.**

- l'indice locale (`translateImdbToTmdb` → `indice.resolveImdbIds`) restituisce `id: "tmdb:46296"`,
  **con il prefisso**;
- MongoDB (`ImdbToTmdbMapping`) e TMDB (`/find/…`) restituiscono `46296`, nudo.

`metaHandler` prendeva quell'id così com'era e lo passava a tutti i consumatori. `getTmdbMetaDetails`
se ne accorgeva (`id.replace('tmdb:','')`, quindi gli episodi **arrivavano**), ma
`fetchTmdbEpisodes` no: costruiva `/tv/tmdb:46296` → **404** → `[]`, e quel `[]` veniva scritto in
`meta.videos` **sopra** la griglia appena ottenuta (`resolveAnimeEpisodes` veniva chiamata senza
condizioni perché `_numberOfSeasons` è sempre valorizzato dall'indice, `|| 1`). Due download della
stessa cosa, il secondo vuoto, e vince il secondo.

Da qui tutto il resto del handoff: la scheda nasce monca, viene messa in cache 6 ore, e le
richieste successive la servono **dalla cache** — dove l'arricchimento (e il `console.warn`)
stanno dentro il ramo `else`, quindi non girano e il log non compare. `45f8a649` cambiò il
namespace (`meta_v2`) per aggirare le voci vecchie, ma le voci nuove nascevano monche uguale.

### 2.1 La prova decisiva

TMDB, sulla box, con la chiave d'ambiente:

```bash
KEY=$(docker exec yaca-app printenv TMDB_API_KEY)
curl -s -o /dev/null -w "%{http_code}\n" "https://api.themoviedb.org/3/tv/tmdb:46296?api_key=$KEY"   # 404
curl -s -o /dev/null -w "%{http_code}\n" "https://api.themoviedb.org/3/tv/46296?api_key=$KEY"         # 200
```

E il percorso reale dentro il container (handler chiamato come lo chiama la rotta, `.scratch/dbg3.js`):

```
[DBG log] [TMDB] Carico episodi TMDB per tmdb:46296
[DBG WARN] [Meta] serie senza episodi: id=tt1442449 tmdb=tmdb:46296 chiave=si stagioni=3 anime=no
[DBG log] esito {"ms":7725,"id":"tt1442449","type":"series","name":"Spartacus","videos":0}
```

`tmdb=tmdb:46296` **con il prefisso**, `stagioni=3`, `anime=no`: la chiamata parte, prende 404,
7,7 s buttati. (E il `console.warn` **c'era**: non si vedeva nel `docker logs` perché Watchtower
ricrea il container a ogni deploy e le righe della generazione precedente spariscono.)

### 2.2 Le piste del brief, una per una

| pista | esito |
|---|---|
| 1. l'arricchimento vive nel ramo `else` di `cacheStatus === 'fresh'` | **confermata come amplificatore**, non come causa. Una voce senza episodi servita come fresca non viene né arricchita né loggata: è il motivo per cui il guasto resta per tutto il TTL (6 h). Prova: `GET default_cache:meta_v2:*` restituiva `{id:"tmdb:46296", videos:0, ttl:21600000}`, e cancellarla non cambiava nulla perché il calcolo successivo **riavvelenava** la voce. |
| 2. `meta_v2` non è un nome di prima classe in `deriva()` | **confermata**. Finiva nel ramo `default`: chiave md5 anonima (`meta_v2:aeefaf2360ea`) e istanza `defaultCache` (100 voci, 5 min di RAM) invece di `finalMetaCache`. TTL: quello esplicito del chiamante (6 h/14 g), quindi il TTL non era sbagliato — sbagliati erano **chiave** (non si trovava la voce in Redis senza calcolarne l'hash) e **istanza**. Le chiavi `final_meta_cache:meta_tmdb:46296_series` viste dal handoff sono **residui della generazione prima** di `45f8a649` (nessun codice le legge: `grep -rn "nome: 'meta'" src/` → 0 chiamanti): cancellarle non poteva cambiare niente, ed è per questo che non cambiò niente. |
| 3. classificazione anime falsa o budget TMDB | **refutata**. `anime=no` nel log qui sopra, e TMDB risponde 200. Il ramo anime c'entra solo di rimbalzo: `resolveAnimeEpisodes` era l'unico punto che **sovrascriveva** `videos` senza guardare se c'erano già. |
| 4. `sanitizeCatalogMeta` che svuota `videos` | **refutata**. `if (videos) baseItem.videos = videos` copia l'array così com'è: il formatter non tocca la lista (`src/stremio/formatters/StremioFormatter.js:480`). |

## 3. Correzione

Tre file, nessun refactor.

### 3.1 `src/stremio/meta.js`

- `normalizzaTmdbId()`: una volta sola, subito dopo la risoluzione dell'id, l'id diventa nudo
  (`46296`), o `null` se non è numerico. Vale per la chiave di cache, per la URL TMDB, per la
  mappatura Kitsu e per gli id degli episodi.
- `arricchisciEpisodiSerie()`: il blocco di arricchimento diventa una funzione che **restituisce
  il motivo** per cui la scheda resta senza episodi — `anime_episodi_da_kitsu`, `tmdb_senza_episodi`,
  `tmdb_errore: …`, `indice_senza_stagioni`, `anime_mappatura_kitsu_vuota`. Il `catch` muto non
  c'è più: una non-riuscita è un `motivo` dichiarato, come vuole la regola del repo.
- `resolveAnimeEpisodes()`: non sovrascrive una griglia già presente (era il colpevole materiale:
  il secondo download cancellava il primo) e riceve l'id normalizzato.
- Self-healing: una voce `fresh` di **serie** senza episodi vale come `miss`. Si ricostruisce, si
  logga `motivo=cache_senza_episodi`, si riscrive. Se anche il ricalcolo resta monco, la voce si
  scrive con **TTL 60 s** (`TTL_SCHEDA_SENZA_EPISODI_MS`) invece di 6 h: una scheda senza episodi
  non è una verità, è quasi sempre un guasto transitorio — stesso principio già in
  `CacheManager` per i payload vuoti (`EMPTY_PAYLOAD_TTL_MS`).

### 3.2 `src/clients/tmdb.js`

`fetchTmdbEpisodes()` toglie il prefisso e, se l'id non è numerico, **dice perché** e restituisce
`[]` invece di fare una richiesta che prenderà 404 in silenzio. È la difesa in profondità che
manca quando qualcuno, un domani, passerà di nuovo un id prefissato.

### 3.3 `src/cache/index.js`

`meta_v2` diventa un caso esplicito di `deriva()` — chiave leggibile `meta_v2_46296_series`, TTL di
default per medium (14 g film / 6 h serie), id normalizzato — e ha la sua istanza
(`finalMetaCache`, 300 voci, 1 h di RAM) in `getCacheInstanceForNome()`.

**Perché non tornare a `nome: 'meta'`** (l'alternativa che il handoff lasciava aperta): perché le
chiavi `meta_<id>_<tipo>` esistono già in produzione con dentro le schede monche della generazione
prima (alcune con l'id prefissato, `meta_tmdb:46296_series`), e riusare quel namespace
rimescolerebbe le generazioni — che è esattamente ciò che `45f8a649` voleva evitare. Tenendo
`meta_v2` si tiene il confine, e il caso esplicito dà la chiave leggibile: durante questa diagnosi
il costo di una chiave md5 anonima è stato concreto (non si sapeva dire quale strato servisse la
scheda). Il ramo `default` che assorbiva un nome nuovo era la trappola, non il nome.

## 4. Test

Nuovi:

- `tests/metaSerieEpisodi.test.js` — 3 casi: (a) serie con id IMDb esce con gli episodi e **nessuna**
  chiamata a TMDB con l'id prefissato; (b) una voce di cache senza episodi non viene servita come
  fresca, si ricostruisce e si riscrive; (c) se gli episodi non arrivano il log dichiara il motivo e
  la voce si scrive con TTL 60 s.
- `tests/metaCacheNome.test.js` — 3 casi sul nome `meta_v2`: chiave leggibile, istanza
  `final_meta_cache`, id nudo e prefissato non producono due voci, TTL per medium.

Prima/dopo (i tre file `src` messi in `git stash`):

```
$ npx jest tests/metaSerieEpisodi.test.js tests/metaCacheNome.test.js     # con il codice vecchio
Tests: 6 failed, 0 passed
$ npx jest tests/metaSerieEpisodi.test.js tests/metaCacheNome.test.js     # con la correzione
Tests: 6 passed, 6 total
```

Aggiornati (una costante, non l'asserzione): `CACHE_KEY` in `tests/metaHandlerCacheImmutability.test.js`,
`metaHandlerEpisodeIds.test.js`, `metaHandlerSeriesVideoOrder.test.js` passa da `meta_1668_*` a
`meta_v2_1668_*`. Quei tre file erano **già rossi su `main`** da `45f8a649` (cercavano la voce in
`final_meta_cache` con la chiave vecchia, mentre il codice scriveva un hash in `default_cache`);
con la chiave leggibile tornano a provare quello che dicono di provare. 33 test su 33 verdi.

Suite completa, con la correzione:

```
Test Suites: 2 failed, 219 passed, 221 total
Tests:       2 failed, 1 skipped, 2191 passed, 2194 total
```

I due rossi sono `tests/duckDbPresetsValidation.test.js` e `tests/heroMovieDateRegression.test.js`:
**preesistenti e flaky**, dipendono dalla rete (fanno chiamate TMDB vere e sforano i 30 s di
timeout). Provati da soli: verdi. Sull'albero pulito (`git stash`) la suite completa dà gli stessi
due rossi.

`npx eslint src/ tests/`: 18 errori, **tutti preesistenti** (`no-useless-assignment`,
`no-control-regex`, `UserAccount is not defined`) e in file non toccati. Sui file della correzione:
0 errori, 0 warning nuovi (restano i 5 unused-var già lì in `src/clients/tmdb.js`).

## 5. Verifica sulla box, senza deploy

Il codice corretto è stato caricato in `/tmp` dentro il container (nessun file dell'app toccato,
nessun riavvio) con i `require` puntati a `/app/src/…`, e chiamato sugli id veri:

```
esito {"id":"tt1442449","ms":607,"name":"Spartacus","type":"series","videos":39,"primoEpisodio":"tt1442449:1:1"}
esito {"id":"tt3581920","ms":10,"name":"The Last of Us","type":"series","videos":16,"primoEpisodio":"tt3581920:1:1"}
```

Self-healing, provato avvelenando di proposito la voce in Redis (`videos: []`, come quelle del
29/11) e rifacendo la richiesta:

```
[DBG WARN] [Meta] scheda serie in cache senza episodi: la ricostruisco (id=tt1442449 tmdb=46296) motivo=cache_senza_episodi
esito {..., "videos":39, "primoEpisodio":"tt1442449:1:1"}
=== voce in cache dopo: videos = 39 | ttl = 21600000 | primo = tt1442449:0:1
```

Script: `.scratch/serie-senza-episodi/{dbg3,dbg4,dbg5,dbg6}.js` (e `meta_fix/`, `cache_fix/` per i
`require` riscritti).

## 6. Cosa NON è stato toccato, di proposito

- **Il tipo**: era giusto dall'inizio (manifest, catalogo, meta). Non si è toccata la logica
  `movie`/`series` né la watchlist.
- **`getTmdbMetaDetails`** (il client TMDB): già corretto, toglie lui il prefisso. Cambiarlo
  significava allargare il diff senza motivo.
- **La cache dei dettagli grezzi** (`tmdb_details_raw`) e quella degli episodi (`tmdb_episodes`,
  chiave `eps:<id>`): non erano avvelenate (`fetchTmdbEpisodes` scrive solo liste non vuote) e non
  servono invalidazioni.
- **`final_meta_cache:meta_*`** (le voci della generazione vecchia): non le legge nessuno, le lascio
  scadere da sole. Cancellarle sarebbe rumore, non una correzione.
- **Il manifest**: la versione non c'entra, non c'è niente da alzare (nessun catalogo cambia).
- **`tests/duckDbPresetsValidation` / `heroMovieDateRegression`**: flaky preesistenti, non miei.

## 7. Rischio residuo

1. **Richieste ripetute su schede che restano monche**: con TTL 60 s, una serie che TMDB non sa
   servire (anime senza mappatura, titolo senza episodi) costa un arricchimento al minuto mentre
   qualcuno tiene la scheda aperta. Accettato: meglio un minuto di lavoro che sei ore di scheda
   sbagliata; il caso è anche visibile nel log (`motivo=…`).
2. **Id non numerici** (kitsu che risolve in qualcosa di strano): `normalizzaTmdbId` restituisce
   `null` e la risposta è `{meta: null}` invece di una richiesta che prende 404. È la regola del
   repo (porte che non sollevano), ma è un cambio di risposta osservabile per quegli id.
3. **Chiave di cache nuova**: al primo avvio dopo il deploy le voci `default_cache:meta_v2:*` (hash)
   non vengono più lette — sono orfane, scadono da sole entro 6 h. Le voci `meta_v2_<id>_<tipo>` in
   `final_meta_cache` sono nuove: primo giro freddo (≈0,6–8 s sulla prima serie), poi caldo.
4. **`normalizzaTmdbId` conserva il tipo** (numero → numero, stringa → stringa) per non cambiare
   niente a chi riceveva già un numero da MongoDB/TMDB; la mappatura Kitsu non è stata esercitata
   con un id numerico in questa diagnosi.

## 8. Dopo il deploy (comandi di verifica)

La voce avvelenata **guarisce da sola**, non serve nessun `DEL` a mano: il namespace e la forma
della chiave cambiano (`default_cache:meta_v2:<hash>` → `final_meta_cache:meta_v2_<id>_<tipo>`),
quindi le voci vecchie non vengono lette; e se una scheda monca finisse comunque in cache, il ramo
di self-healing la tratta come miss.

```bash
ssh matebook
# 1) la scheda ha gli episodi (atteso: videos > 0, primo id tt…:S:E)
curl -s "http://127.0.0.1:7860/REOZrGNRr3/BauPSauk/meta/series/tt1442449.json" \
  | python3 -c 'import sys,json; m=json.load(sys.stdin)["meta"]; print(m["type"], m["name"], len(m.get("videos") or []), (m.get("videos") or [{}])[0].get("id"))'
# atteso: series Spartacus 39 tt1442449:1:1

# 2) la voce di cache è nella forma nuova e leggibile
docker exec yaca-redis redis-cli --scan --pattern "final_meta_cache:meta_v2*"
# atteso: final_meta_cache:meta_v2_46296_series

# 3) nessuna scheda monca servita: se compare, il log dice il motivo
docker logs --since 10m yaca-app | tr -d '\000' | grep -a "serie senza episodi"
# atteso: nessuna riga (se c'è, porta motivo=<dichiarato>)

# 4) seconda serie a caso della watchlist (l'ultima volta: 16 episodi)
curl -s "http://127.0.0.1:7860/REOZrGNRr3/BauPSauk/meta/series/tt3581920.json" \
  | python3 -c 'import sys,json; m=json.load(sys.stdin)["meta"]; print(len(m.get("videos") or []))'
```

## Review

### Applicati
- **M2** (`src/stremio/meta.js:430-433`, `511-516`): in `metaHandler`, quando la risoluzione non produce un id TMDB valido (`!tmdbId`), il prefisso id non è riconosciuto oppure il tipo nell'id è incompatibile con quello richiesto, la risposta resta `200 { meta: null }` ma viene dichiarato il `motivo=` in log (`motivo=tmdb_id_non_valido`, `motivo=prefisso_id_non_riconosciuto`, `motivo=tipo_id_incompatibile`). Esteso `tests/metaSerieEpisodi.test.js:150-169`.
- **M3** (`src/api/stremio.js:233-239`): per `type === 'series'` con `meta` priva di `videos`, la rotta imposta `Cache-Control: max-age=60, public` allineato al TTL server; invariati film (`max-age=86400, public`) e serie con episodi (`max-age=1800, public`). Verificato in `tests/metaRouteCacheControl.test.js`.
- **N4** (`src/cache/index.js:40-47`, `226-242`): estratto `metaDefaults(varia)` condiviso fra `meta`/`final_meta` e `meta_v2`; le chiavi `meta_*` restano byte-identiche e `meta_v2` mantiene `meta_v2_<id>_<mediaType>` con prefisso `tmdb:` rimosso.
- **N3** (`src/stremio/meta.js:26`, `342-405`, `451`, `463`, `494`, `507`; `src/cache/index.js:235-238`; `src/clients/tmdb.js:365`): rimossi date, storia della diagnosi e spiegazioni Stremio ripetute, lasciando solo gli invarianti; uniformato anche l'uso di `haEpisodi()` in `metaHandler`.
- **Delta 1 (M3 `{ meta: null }`)** (`src/api/stremio.js:233-238`): esteso `max-age=60, public` anche a `type === 'series'` con `!response?.meta` (`{ meta: null }`); aggiunto caso in `tests/metaRouteCacheControl.test.js:70-77`.
- **Delta 2 (`motivo=meta_non_trovato`)** (`src/stremio/meta.js:509-511`): con `tmdbId` valido ma `indice.getMetaDetails` e `getTmdbMetaDetails` entrambi `null`, loggato `[Meta] motivo=meta_non_trovato id=… tmdb=… type=…` prima di restituire `{ meta: null }`; fissato in `tests/metaSerieEpisodi.test.js:171-181`.

### Dichiarati SKIPPED (non modificati)
- `arricchisciEpisodiSerie` con ritorno `string|null`: convenzione `motivo` dichiarata del repo, già documentata in JSDoc.
- `ttl` esplicito in `metaDesc`: più esplicito al punto di chiamata, e il percorso a 60 s si appoggia all'opzione di `cache.scrivi`.
- Rimozione di `tmdb:` dentro `src/clients/tmdb.js`: guardia di confine del modulo TMDB.
