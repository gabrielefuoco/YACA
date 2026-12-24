Status: resolved
Type: task
Blocked by: 01

# 04 — Modificare i semi di una riga del motore

## Perché

`riga.semi` funziona solo sulle righe dell'agente: per correggere una sovrapposizione tra due
righe del motore l'unica strada era `riga.separa` o fonderle. Specifica:
[`../handoff-v3.md`](../handoff-v3.md) §4.

## Cosa deve uscire

- Una operazione di cura nuova — es. `riga.semiMotore { rowId, aggiungi?: [...], togli?: [...] }`
  — che modifica i semi di una riga **del motore** con le stesse validazioni di `riga.semi`:
  semi **tipizzati** (`movie:<id>` / `tv:<id>`), 1..20 semi, la riga non resta senza semi, seme
  inesistente/duplicato → `400`.
- Effetto alla compilazione successiva: la riga resta «del motore» (origine `motore`), con il
  nuovo set di semi (cioè diventa un gruppo dichiarato al motore con quei semi, ma resta
  presentata come riga del motore — decidi e dichiara come si compone con `origine` e `catalog_id`).
- `GET /cure` la restituisce nella forma inviata; `PUT /cure` la valida subito (senza motore).
- Test: aggiungi/togli su una riga del motore, riga che resterebbe senza semi → 400, seme
  inesistente, doppio uso con `riga.semi` (che resta solo-agente → 400).

## Cosa NON deve uscire

- Nessun `docs/` (ticket 09). Niente motore (il motore accetta già `gruppi`).

## Come si verifica

`npx jest` verde + test nuovi; prova viva: riga motore con un seme tolto e uno aggiunto.

## Esito

- **Operazione**: aggiunta `riga.semiMotore { rowId, aggiungi?, togli? }` in `src/cura/operazioni.js` (`OPERAZIONI_AMMESSE`, `CAMPI_PER_OPERAZIONE`, `raccogliSemiDalleOperazioni`) e `src/cura/risoluzione.js`.
- **Validazioni**:
  - `validaListaSemiTipizzati` richiede esclusivamente chiavi tipizzate `movie:<id>` / `tv:<id>` (numeri nudi → `400`), 1..20 semi, nessun duplicato, almeno un campo tra `aggiungi` e `togli` non vuoto;
  - `PUT /cure` valida subito contro l'istantanea viva e l'indice senza chiamare il motore: seme inesistente → `400`, già presente in `aggiungi` → `400`, assente in `togli` → `400`, riga che resterebbe senza semi → `400`, totale > 20 semi → `400`;
  - `riga.semiMotore` rifiuta righe dell'agente (`400`, indicando di usare `riga.semi`); `riga.semi` resta solo-agente (`400` su righe del motore);
  - `GET /cure` restituisce `riga.semiMotore` esattamente nella forma inviata.
- **Composizione con `origine`, `catalog_id` e riconciliazione (ticket 01)**:
  - la riga resta `origine: 'motore'` e viene inviata al motore come gruppo dichiarato (`gruppi`) con il nuovo insieme di semi;
  - in `costruisciRighe` (`src/cura/istantanea.js`), quando una riga dichiarata ha `origine === 'motore'` e il suo `rowId` è nel formato motore (`yaca_<10 hex|tmdbId>_<movie|series>`), `catalog_id` resta uguale a `rowId` invece del `yaca_<rowId>_<medium>` restituito dal motore: così `isHeroCatalogId` (manifest/catalogHandler) continua a riconoscerla e `riconciliaRighe` non produce migrazioni spurie;
  - in compilazione `risolviCura` usa `idempotenteSemiMotore: true`, così ricompilare la stessa cura quando l'istantanea viva ha già i semi aggiornati non fallisce con `400`.
- **Test**: `tests/dedupSemiMotore.test.js`.
