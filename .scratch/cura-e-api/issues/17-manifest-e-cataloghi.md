Status: resolved
Type: task
Blocked by: 16

# 17 — Manifest e cataloghi dichiarano l'istantanea

## Perché

Decisione del grilling: il risultato si vede **in tutti e due** — anteprima in app, resa reale in
Stremio. Il manifest (`src/stremio/manifest.js` da `sharedState.shelves`) dichiara i cataloghi;
il catalog handler (`src/stremio/catalogHandler.js` / `shelvesResolver.js`) li serve da
`assigned`. Se il manifest non dichiara l'istantanea, la cura non si vede dove guardi i film.

## Cosa deve uscire

- Il manifest dichiara le righe dell'istantanea **nell'ordine dato, con i nomi dati**, per il
  profilo servito.
- I cataloghi servono i titoli dell'istantanea (con poster e metadati come oggi).
- La regola esistente resta: **uno scaffale senza titoli non si dichiara**.
- Se l'istantanea viva manca (o il flag è spento): manifest e cataloghi come oggi.
- Test: manifest con le righe dell'istantanea (nomi e ordine); `catalog/:type/:id.json` serve i
  titoli dell'istantanea; riga vuota omessa.

## Cosa NON deve uscire

- Nessuna riscrittura del manifest oltre la sorgente delle righe; nessun cambio di formato
  (`catalog_id` resta `yaca_<tmdbId>_<medium>` dove nasce dal motore).

## Come si verifica

Test di manifest e catalog handler con un'istantanea di prova; un giro reale in Stremio con una
cura di una riga.

## Esito

Fatto. Il manifest e i cataloghi leggono l'istantanea viva quando c'è (e `AGENT_API=on`);
altrimenti restano quelli di oggi.

- `src/stremio/shelvesResolver.js`: prima della cache e del motore legge l'istantanea viva e
  restituisce le righe servibili come scaffali, con `slot = ordine` e il nome dato; righe vuote
  e spente omesse. Il manifest le dichiara nell'ordine dato coi nomi dati.
- `catalogDefinitionsFromShelves` (`src/catalog/registry.js`) e `cataloghiDefaultDelProfilo`
  (`src/profile/cataloghiDefault.js`) ordinano anche per `ordine` e scartano righe vuote/spente
  (controllo attivo solo quando i campi ci sono, quindi i riassunti del pool restano com'erano).
- `isHeroCatalogId` riconosce anche gli id dichiarati dalla cura (`yaca_r_<riga>_<medium>`),
  senza riammettere i legacy rimossi (`yaca_hybrid_series`, `yaca_true_blend_movies`).
- `catalogHandler` serve i titoli dell'istantanea tramite il pool; `serveHybridCatalog` non
  riempie con i popolari quando c'è l'istantanea (altrimenti la riga curata si sporcherebbe).
  L'id dell'istantanea entra anche nella chiave della pagina (`buildCatalogDesc` / cache
  `catalog_page`), così una nuova compilazione non resta nascosta dalla cache.
- Test: `tests/istantaneaManifestCatalogo.test.js` (manifest con ordine e nomi dati, riga
  vuota/spenta omessa, catalog handler coi soli titoli dell'istantanea, fallback al motore con
  flag spento).
