Status: resolved
Type: task
Blocked by: —

# 03 — Semi tipizzati nella cura (`PUT /cure`)

## Perché

Con chiavi numeriche `movie:1420` e `tv:1420` collidono nelle mappe indicizzate dal tmdbId: uno
dei due semi sparisce in silenzio. Specifica completa in
[`handoff-medium.md`](../handoff-medium.md) §4 (leggila tutta: è il ticket più grosso).

## Cosa deve uscire

- In tutti i campi che oggi portano un seme (`riga.aggiungi.semi`, `riga.semi.aggiungi/togli`,
  `riga.separa.semi`, `riga.sposta.seme`) si accettano **due forme**: numero intero (o stringa di
  cifre, retrocompatibile) **e** chiave tipizzata `movie:<id>` | `tv:<id>` (minuscolo, solo cifre
  dopo i due punti; malformata ⇒ `400 richiesta_non_valida`).
- **Identità interna di un seme = chiave canonica**: ribattezza le mappe di
  `src/cura/risoluzione.js` e `mappaSemiDaRighe` (`src/cura/semi.js`) sulla chiave; `semi` numerico
  si deriva con `tmdbIdDaChiave`.
- **Risoluzione di un seme numerico** (nell'ordine):
  1. se il profilo ha **un solo** seme con quel `tmdbId` fra le chiavi note ⇒ si usa quella;
  2. se ne ha **entrambe** (`movie:<id>` e `tv:<id>`) ⇒ `400 richiesta_non_valida`, messaggio
    「Seme ambiguo: 1420 è sia movie:1420 sia tv:1420; usa la chiave tipizzata (tv:1420).」
  3. altrimenti (curiosità) ⇒ indice come oggi: `movie` prima, poi `tv`;
  4. altrimenti `400` 「Seme sconosciuto: …」.
- **Seme tipizzato**: autoritativo, si verifica **solo** il medium dichiarato; se non esiste in quel
  medium ⇒ `400` che nomina chiave e medium (`「Seme sconosciuto: tv:1420 non esiste nell'indice
  come serie.」`), **nessun ripiego** sull'altro medium.
- **Duplicati**: controllo sulla chiave canonica; duplicato ⇒ `400` dichiarato
  (「Il campo semi contiene il seme duplicato tv:1420.」), mai dedup silenzioso.
- `riga.sposta` con seme tipizzato non presente nella riga `da` ⇒ `400` dichiarato.
- `GET /cure` e `PUT /cure` restituiscono le operazioni **nella forma inviata** (numeri restano
  numeri, chiavi restano stringhe).
- **`idSepara`**: soli semi numerici ⇒ formula attuale (nessun `r_s…` esistente cambia); con almeno
  un seme tipizzato ⇒ hash sulle chiavi canoniche ordinate con prefisso di versione (es. `v2|…`).
- `gruppi.semi` verso il motore restano chiavi canoniche; **nessuna modifica al contratto di
  `POST /scaffali`**.
- Test: handoff §6.2 punto 2 (tutti i casi: convivenza `movie:1420`+`tv:1420`, ambiguità,
  tipizzato inesistente, duplicato, `sposta`/`separa`/`semi`, `idSepara`, cura legacy con soli
  numeri che continua a passare).

## Cosa NON deve uscire

- Modifiche a `services/graph/` (al più un test opzionale lì, non richiesto).
- Nessun `docs/` (ticket 08).

## Come si verifica

`npx jest` verde + i test nuovi; una cura con `["tv:1420","movie:603"]` salvata, compilata
(`graphClient.scaffali` riceve `gruppi[0].semi` con **entrambe** le chiavi) e riletta da `/rows`.

## Esito

- `src/cura/operazioni.js`: `validaSeme` accetta sia interi positivi (o stringhe di cifre) sia chiavi tipizzate `movie:<id>`/`tv:<id>` (minuscolo, cifre; malformate ⇒ 400); `raccogliSemiDalleOperazioni` preserva le stringhe tipizzate senza convertirle a `NaN`.
- `src/cura/semi.js`: `eChiaveTipizzata`, `etichettaMedium`, `risolviRiferimentiSemi` (precedenza numerico: profilo unico ⇒ quella chiave, entrambi ⇒ 400 «Seme ambiguo», altrimenti indice `movie`→`tv`, altrimenti 400; tipizzato autoritativo senza ripiego ⇒ 400 «Seme sconosciuto: … come serie/film.»); `mappaSemiDaRighe` indicizzata per chiave canonica.
- `src/cura/risoluzione.js`: `riga.semi` ri-indicizzata su chiave canonica (`Map<chiave, tmdbId>`) per tutte le operazioni (`riga.aggiungi`, `riga.semi`, `riga.sposta`, `riga.unisci`, `riga.separa`) e per il controllo duplicati tra righe e intra-operazione; `idSepara` preserva la formula legacy per soli numeri e usa prefisso `v2|` su chiavi canoniche ordinate se almeno un seme è tipizzato.
- `src/cura/cura.js` e `src/cura/compila.js`: costruiscono `chiaviProfilo` da `mappaSemiDaRighe` + `raccoltaSemi` e chiamano `risolviRiferimentiSemi`, passando `mappaSemi` e `chiaviNumeriche` a `risolviCura`. `GET/PUT /cure` restituiscono le operazioni nella forma inviata. Nessuna modifica a `services/graph/` né a `docs/`.
- Test: `tests/curaModulo.test.js` copre convivenza `movie:1420`+`tv:1420`, precedenza numerico, ambiguità, tipizzato inesistente senza ripiego, chiave malformata, duplicato canonico, `riga.sposta`/`riga.separa`/`riga.semi` mirati per medium, `idSepara` legacy vs `v2|`.
