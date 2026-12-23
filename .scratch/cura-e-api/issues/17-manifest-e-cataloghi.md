Status: open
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
