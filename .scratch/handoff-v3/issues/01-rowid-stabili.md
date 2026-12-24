Status: open
Type: task
Blocked by: —

# 01 — `rowId` stabili per le righe del motore

## Perché

L'id di una riga del motore è `yaca_<tmdbId>_<medium>` dove `<tmdbId>` è il **seme
rappresentativo** del cluster: dopo un voto il seme forte cambia e l'id cambia («Sitcom» da
`yaca_1420_series` a `yaca_1100_series`). Le operazioni della cura che citano il vecchio id
restano salvate ma non trovano più nulla; `riga.ordina` con un id mancante **non dà errore** e la
riga scivola in fondo. Specifica completa: [`../handoff-v3.md`](../handoff-v3.md) §1.

## Cosa deve uscire

1. **`catalog_id` (e quindi `rowId`) stabile finché il cluster esiste**: derivato da
   un'impronta dell'**insieme ordinato dei semi** del cluster — es. `yaca_<sha1(semi ordinati)[:10]>_<medium>`
   — non dal seme rappresentativo. Il seme forte resta un metadato (es. `seme_forte`) senza
   entrare nell'id. Punto di partenza: `services/graph/interessi.py` (`catalog_id = f"yaca_{top_tmdb_id}_{m_type}"`,
   intorno a `:4737`, più gli altri punti che lo compongono), e ogni consumatore
   (`src/catalog/registry.js` `isHeroCatalogId`, `src/cura/istantanea.js`, `src/pool`).
2. **Riconciliazione** quando il cluster cambia (semi diversi → id nuovo): la compilazione
   restituisce una mappa `id_vecchio → id_nuovo` per i cluster riconosciuti (es. sovrapposizione
   di semi ≥ soglia) e le operazioni della cura salvate con l'id vecchio vengono **migrate** o
   dichiarate (`400` con motivo) — **mai ignorate in silenzio**.
3. **`riga.ordina` / `riga.stato` / `riga.rinomina`** con un `rowId` sconosciuto nell'istantanea
   viva → **`400 richiesta_non_valida`** con messaggio che nomina l'id e suggerisce di rileggere
   `GET /rows` (niente «scivola in fondo»). Oggi `riga.ordina` non dà errore: verifica in
   `src/cura/risoluzione.js` (`prendiRiga` e il `case 'riga.ordina'`).
4. **Compatibilità**: i vecchi `catalog_id` `yaca_<tmdbId>_<medium>` continuano a essere letti
   (almeno per le istantanee esistenti) o migrati alla prima compilazione — e il nuovo formato
   deve essere riconosciuto ovunque (manifest, `isHeroCatalogId`, pool).
5. Test: due compilazioni con gli stessi semi → stessi id; un voto che cambia il seme forte di un
   cluster → id invariato; un'operazione con id inesistente → 400; la migrazione di una cura con
   l'id vecchio; manifest/cataloghi con il nuovo id. Test Python in `services/graph/tests/`.

## Cosa NON deve uscire

- Nessun altro cambiamento al motore oltre a questo.
- Nessun `docs/` (ticket 09). Niente frontend.

## Come si verifica

`py -m pytest services/graph/tests -q` (7 rossi preesistenti a parte) + `npx jest` (3 suite rosse
preesistenti a parte) + i test nuovi; e una prova viva: compila due volte, vota un titolo che
cambia il seme forte, ricompila → `rowId` invariato.
