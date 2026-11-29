# Handoff — «le serie della watchlist si aprono come film»

> **Risolto in `c1f7d26a`** (29/11/2026, deployato e verificato: `tt1442449` 0 → 39 episodi, `tt3581920` 0 → 16, `tt0251439` 0 → 26 con id `kitsu:`). Causa e prove in `diagnosi.md`, `## Review` per i rilievi delle due review.

**Solo questo problema.** Scritto il 29/11/2026 da una sessione esaurita: contiene i fatti raccolti e le domande aperte, **non** le soluzioni (quelle tentate sono elencate per non ripeterle a vuoto).

Stato del repo: `c052708d`, deployato su `matebook` (`yaca-app` healthy, `restarts=0`).

---

## 1. Il sintomo, come lo vede l'utente

> «film è scomparso, ma le serie nella watchlist hanno lo stesso problema (obv si applica solo al catalogo serie della watchlist)»

Risposte date alle domande di chiarimento:

| domanda | risposta |
|---|---|
| Cosa vedi esattamente? | **Stesso titolo, pagina film**: nome giusto, ma niente stagioni, niente episodi, durata invece di episodi |
| Su quali titoli? | **Tutte** le serie di quel catalogo, nessuna esclusa |
| Hai ricaricato il manifest dopo il deploy (1.2.0)? | **Sì** |
| Da quando? | **Da ieri/oggi**, cioè da quando sono iniziate le modifiche alla watchlist e al manifest |

Precedente storico dello stesso filone (risolto e verificato, tenuto qui per contesto): una card **film vuota** compariva nella tab «serie»; era la riga di catalogo vecchia nella cache di Stremio, sparita alzando la versione del manifest a `1.2.0` (`aafaede6`).

---

## 2. Fatti verificati (con i comandi)

### 2.1 Il servizio dichiara il tipo giusto

```bash
curl -s https://…/REOZrGNRr3/BauPSauk/manifest.json | jq '.catalogs[] | select(.id|test("watchlist")) | {id,type}'
# yaca_watchlist_movies  type=movie
# yaca_watchlist_series  type=series
```

```bash
curl -s https://…/REOZrGNRr3/BauPSauk/catalog/series/yaca_watchlist_series.json
# 20 metas, tutti "type": "series", id IMDb (tt…), nomi corretti
# Spartacus, Daredevil: Rinascita, Il Conte di Montecristo, Robin Hood, Wonder Man, Pearson,
# The Last of Us, Trigun, Yu degli spettri, Utawarerumono, Golden Kamui, Date A Live, Ergo Proxy,
# Samurai Champloo, Baccano!, Cyberpunk: Edgerunners, Spider-Noir, Witch Hat Atelier, 姫騎士は蛮族の嫁,
# Darker than Black
```

```bash
curl -s https://…/meta/series/tt1442449.json   # type: series, name: Spartacus
curl -s https://…/meta/series/tt3581920.json   # type: series, name: The Last of Us
curl -s https://…/meta/series/tt0251439.json   # type: series, name: Trigun
```

### 2.2 Il difetto vero è l'assenza di episodi

```bash
curl -s https://…/meta/series/tt1442449.json | jq '{type, n:(.meta.videos|length), seasons:.meta.seasons}'
# { "type": "series", "n": 0, "seasons": null }
```

Idem per `tt3581920`. **La scheda serie viene servita senza `videos`**: niente stagioni, niente episodi. È questo che Stremio rende come una pagina che sembra un film. Il `type` non c'entra.

### 2.3 TMDB sa produrre gli episodi

Dentro il container, con la chiave d'ambiente:

```bash
docker cp dbg-meta.js yaca-app:/tmp/ && docker exec -w /app yaca-app node /tmp/dbg-meta.js
# chiave presente: true | lunghezza: 32
# meta: true | type: series | videos: 39        <-- Spartacus (tmdb 46296)
```

### 2.4 La risposta NON passa dal codice di `metaHandler` che oggi arricchisce gli episodi

Chiamando direttamente l'handler dentro il container:

```bash
docker cp dbg2.js yaca-app:/tmp/ && docker exec -w /app yaca-app node /tmp/dbg2.js
# chiavi ritorno: [ 'meta' ]
# type: series | videos: 0 | id: tt1442449
```

Il file `src/stremio/meta.js` contiene oggi:

- un blocco che, per le serie senza episodi, chiede gli episodi a TMDB (`41a3ae21`, spostato poi fuori dal ramo cache… vedi §4);
- un `console.warn` che scatta **in tutti i casi** in cui una serie finisce senza episodi (`c052708d`).

Rifacendo la richiesta HTTP su `tt1442449`, il log **non compare**:

```bash
docker logs --since 2m yaca-app | grep -a "senza episodi"   # nessuna riga
```

Mentre la risposta continua ad avere `videos: 0`. **Conclusione fattuale:** la scheda a 0 episodi viene servita da uno strato che precede `metaHandler`, oppure `metaHandler` non è il codice che risponde su questa rotta. Nel codice esiste una cache delle schede (`final_meta_cache`) con chiavi osservate:

```bash
docker exec yaca-redis redis-cli --scan --pattern "*46296*"
# final_meta_cache:meta_tmdb:46296_series
# final_meta_cache:meta_tmdb:46296_movie
```

Cancellare quelle chiavi e rifare la richiesta **non** ha cambiato l'esito (sempre 0 episodi).

---

## 3. Cosa è stato escluso (e perché non riprovarci)

| ipotesi | come è stata esclusa |
|---|---|
| tipo sbagliato nel manifest o nel catalogo | verificato: `movie`/`series` giusti in tutti e tre i punti (manifest, catalogo, meta) |
| id non tipizzato → Stremio apre un film | corretto e verificato: `tmdb:tv:1396` → Breaking Bad (prima `null`), `tmdb:movie:1396` → Lo specchio (`91344951`) |
| riga di catalogo stantia nel client | era vera per la card film vuota; risolta col manifest `1.2.0`; il sintomo attuale è rimasto |
| cache dei dettagli TMDB avvelenata | cancellare le chiavi `*46296*` non ha cambiato nulla |
| chiave TMDB assente | la chiave c'è (32 caratteri) e una chiamata diretta restituisce 39 episodi |
| id condivisi film/serie come causa di *questo* sintomo | il dump ne ha 5.972, ma il sintomo è l'assenza di episodi con il titolo giusto, non un titolo sbagliato |

---

## 4. Cosa è stato toccato in quest'area (per non ripetere i tentativi a vuoto)

| commit | cosa | esito osservato |
|---|---|---|
| `fa9d7e62` | la watchlist rispetta il selettore anime (opzione 2 voluta dall'utente) | funziona: la riga serie non compare più sul profilo anime |
| `aafaede6` | manifest `1.2.0` | funziona: la card film vuota è sparita |
| `91344951` | id tipizzati nella watchlist + meta handler che li legge | funziona e verificato |
| `41a3ae21` | blocco che chiede gli episodi a TMDB quando mancano | **nessun effetto osservabile** |
| `45f8a649` | namespace nuovo per la cache delle schede (`meta_v2`) | **nessun effetto osservabile** |
| `c052708d` | log diagnostico `[Meta] serie senza episodi: …` | **il log non scatta mai** su questa rotta |

Nota: `45f8a649` ha cambiato `nome: 'meta'` → `nome: 'meta_v2'` in `src/stremio/meta.js` (cache delle schede). Se il prossimo passo trova che il namespace non serviva, si può tornare indietro senza perdita.

---

## 5. Domande aperte (le sole cose da risolvere)

1. **Da quale strato viene servita la meta a 0 episodi**, se il `console.warn` aggiunto in `metaHandler` non scatta mai? Il candidato osservabile è la cache delle schede (`final_meta_cache`), ma non è stato dimostrato *chi* la scrive e *quale* rotta la legge prima di `metaHandler`. Serve una traccia: log all'ingresso di `metaHandler` (con l'id ricevuto) e nel punto in cui la risposta viene composta/servita.
2. **Perché i metodi di arricchimento non vengono raggiunti** in produzione, pur essendo nel file deployato (il container è stato ricreato da Watchtower alle 14:44, immagine = registry).
3. Una volta raggiunto il punto giusto: **quali serie sono coinvolte** — solo quelle servite dall'indice locale (il dump non ha episodi) o anche quelle servite da TMDB?

## 6. Come riprodurre in due minuti

```bash
ssh matebook
curl -s "http://127.0.0.1:7860/REOZrGNRr3/BauPSauk/meta/series/tt1442449.json" | python3 -m json.tool | head -20
# guarda: meta.videos  -> []
docker logs --since 2m yaca-app | tr -d '\000' | grep -a "senza episodi"   # atteso: una riga, oggi: niente
```

Titoli utili: `tt1442449` (Spartacus, live action), `tt3581920` (The Last of Us), `tt0251439` (Trigun, anime), `tt30460310` (Spider-Noir).
Equivalente TMDB diretto per la stessa serie: id `46296`.

## 7. Vincoli del repo che valgono anche per la prossima sessione

- le rotte Stremio rispondono sempre 200 con payload vuoto, mai 5xx (regola «le porte non sollevano mai»);
- un valore non riconosciuto è un `motivo` dichiarato, mai un silenzio;
- non si indovina fra film e serie: si decide con una prova (id tipizzato, dump, mappatura anime);
- la libreria personale non si filtra (ticket 13/14) — la watchlist decide solo *dove compare*, non *cosa contiene*;
- Stremio tiene le righe dei cataloghi in cache: cambiare la lista dei cataloghi richiede di alzare `VERSIONE_MANIFEST` (`src/stremio/manifest.js`);
- i test difendono il comportamento: `tests/animeContentFilter.test.js`, `tests/ticket14CatalogFixes.test.js`, `tests/watchlistTipoAndTypedId.test.js`, `tests/posterIndex.test.js`.
