Status: open
Type: task
Blocked-by: 29

# 30 — Superficie: `/scaffali` restituisce board e pool, il manifest tiene tutto il pool

## Perché

La rotazione esiste lato Python (`servizio.esegui_scaffali` accetta `board_giorno` e restituisce la
vista del giorno), ma `src/stremio/shelvesResolver.js` salva solo il risultato secco di una chiamata e
`poolFinestra(storia, 7)` **non è collegata**. Un client Stremio con il manifest in cache di 2-5 giorni
fa riceve `catalog_id` che non risolve più → righe vuote.

## Cosa fare

1. **`POST /scaffali`** (quando `board_giorno` è attivo) restituisce due chiavi distinte:
   - `scaffali`: la **board del giorno** (6+6, usata dal manifest);
   - `pool`: l'intero pool (~18-24 righe, senza i 60 titoli completi o con i soli già calcolati).
2. **`src/pool/index.js` (`righeDelGrafo`)**: indicizzare in `assigned[shelf.catalog_id]` **tutto il
   pool**; `shelvesResolver.js` espone al manifest solo `scaffali`. Così un client con il manifest di
   ieri trova ogni `catalog_id` popolato.
3. **Test end-to-end**: due chiamate con due date diverse → stessi `catalog_id` risolvibili, nessun
   `metas: []`.
4. **Protocollo di misura doppio** (documento, non codice): il giro 7 giudica **prima le 12 servite**
   (board) e **poi le rimanenti del pool**, nello stesso passaggio. Due numeri:
   - **pool** (comparabile con g1-g6) — il KPI del giro resta questo: BUONE ≥ 70%, SBAGLIATE ≤ 6%;
   - **board 6+6** (il numero di prodotto, riportato accanto).
   Aggiungere all'audit `Purity@12` media, `overlap@12` e `P_eff` per medium.

## Accettazione

- `/scaffali` con `board_giorno` contiene `scaffali` e `pool`; senza `board_giorno`, solo `scaffali`.
- Due chiamate a date diverse: l'unione dei `catalog_id` coincide con il pool, e ogni `catalog_id` dei
  due giorni è risolvibile (test JS).
- `docs/DEPLOYMENT_HOME_SERVER.md` e `docs/CHANGELOG.md` aggiornati (la cache delle liste è fredda:
  `impronta()` cambia).
- Se il frontend/JS non è testabile in questo ambiente (no toolchain), dichiararlo e lasciare il test
  scritto.

## File

`services/graph/servizio.py`, `src/pool/index.js`, `src/stremio/shelvesResolver.js`, `docs/`.
