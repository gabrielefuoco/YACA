# Brief — `docs-catalog`

Leggi prima [`COMMON.md`](COMMON.md): contiene le regole di casa e le restrizioni (solo `.md` in `docs/`).

## Obiettivo

Riallineare ai tre documenti dei cataloghi e dei preset a ciò che `src/catalog/` fa **oggi** (ultimo
commit che ha toccato il modulo: 01/12/2026 — «cataloghi: 254 preset tematici, nomi normalizzati, pillole
nuove», «ita: "solo in italiano" per profilo e per riga», «la voce nel menu degli ordinamenti non veniva
tradotta»).

## Documenti che possiedi (e sono gli unici che puoi toccare)

- `docs/CATALOG_LOGIC.md` — ciclo di vita di una richiesta di catalogo per Stremio, merge/interleaving,
  caching L1/L2. Verifica se descrive ancora l'ordine reale delle operazioni.
- `docs/PRESETS.md` — struttura dei preset, dizionario delle entità, script CLI.
- `docs/PRESETS_DATE.md` — perché sette (oggi quanti?) preset hanno la data di oggi dentro la definizione.

## Codice da leggere (tutto di `src/catalog/`, più i vicini)

```
src/catalog/            presets.js, presets/ (cartella), registry.js, catalogDefinition.js, definition.js,
                        catalogKind.js, catalogSorting.js, capabilities.js, contentId.js,
                        itaAnnotations.js, kidsModeFilters.js, previewContract.js, validation.js, index.js
src/cache/              shelfKey.js, requestHash.js, CacheManager.js, cacheInstances.js  (la chiave della cache)
scripts/qa/             catalog-audit.js, simulate.js, top50-dump.js, check-lessico.js
```

Domande a cui il documento deve rispondere, oggi:

1. Quanti preset esistono davvero, come sono distribuiti per `id`/`cacheTag`/tipo (film, serie, anime, kids,
   misto)? Contali sul file, non a memoria: `grep -c` su `presets.js` e sulla cartella `presets/`.
2. Che cos'è cambiato con «nomi normalizzati» e «pillole nuove»: dove vive la normalizzazione, chi la usa,
   e perché serviva (cerca nei ticket qui sotto, poi verifica il codice).
3. L'annotazione **«solo in italiano»** (`itaAnnotations.js`, `kidsModeFilters.js`): da dove arriva il
   segnale, in quali punti entra, e cosa cambia nell'ordinamento (`catalogSorting.js`) — l'ultimo commit
   dice che la voce del menu non era tradotta.
4. La **chiave della cache** di una richiesta di catalogo: da quali componenti è composta oggi
   (`src/cache/shelfKey.js`, `requestHash.js`), e quali voci di preset entrano nella chiave.
5. `previewContract.js` e `validation.js`: che contratto impongono a un preset, e chi li esegue.

## Ticket da leggere (obbligatorio — spiegano il perché)

- `.scratch/netflix-microgeneri/` — **tutto** (map + issues + ricerche): è la mappa che ha prodotto i
  microgeneri e i preset tematici.
- `.scratch/qc-cataloghi/` — **tutto**: il QC dei preset e delle righe hero. Attenzione: la mappa è
  marcata **scartata** (11/11/2026) — capisci cosa è stato scartato e cosa è sopravvissuto nel codice.
- `.scratch/confini/issues/` — `23-modulo-catalogo.md`, `24-modulo-cache.md`,
  `46-cataloghi-vecchi-rimossi.md`, `47-le-righe-hero-spente.md`.
- Poi, per non perdere decisioni nate altrove:
  `grep -rln "src/catalog\|presets\.js\|catalogSorting\|itaAnnotations" .scratch/*/issues .scratch/*/ricerche`
  e leggi i ticket che citano i tuoi file.

## Controlli finali

- Ogni numero di preset che scrivi deve venire da un comando eseguito in questa sessione, non da un doc
  vecchio.
- I tre documenti non devono contraddirsi tra loro: se `PRESETS_DATE.md` dice «sette» e il codice ne ha
  altri, correggi nel documento e dichiara la misura data.
- Se trovi un'affermazione che riguarda un altro modulo (es. l'handler Stremio, il pool), **non
  correggerla**: mettila in `STALE_TROVATI`.

## Report

Le ultime righe del tuo output:

```
REPORT: <cosa hai aggiornato + numeri chiave (n. preset, n. righe cambiate)>
DOCS: CATALOG_LOGIC.md, PRESETS.md, PRESETS_DATE.md
CREATI: <o "nessuno">
STALE_TROVATI: <elenco breve>
VERIFICA: <esito git status --porcelain: solo .md? sì/no>
```
