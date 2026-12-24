Status: open
Type: task
Blocked by: —

# 07 — `rowId` del motore: il 400 dichiarato, con un test

## Perché

Le righe del motore hanno `rowId = catalog_id = yaca_<seme rappresentativo>_<medium>`: se un
segnale nuovo cambia il seme rappresentativo, il `rowId` cambia e le operazioni della cura che lo
nominavano diventano stantie. Specifica in [`handoff-medium.md`](../handoff-medium.md) §5.2.

**Decisione (dal handoff, suggerita e presa qui):** per ora si tiene il **`400` dichiarato**
(`«Riga sconosciuta per …»`), nessuna scelta silenziosa; l'identità stabile del `rowId`
(impronta ordinata del set di semi del cluster, con `catalog_id` Python e riconciliazione
manifest) resta **fuori da questa mappa** (`map.md`, *Not yet specified*).

## Cosa deve uscire

- Un test che verifichi: un'operazione che nomina un `rowId` del motore **scomparso**
  dall'istantanea viva dà `400 richiesta_non_valida` e **non tocca** l'istantanea viva.
  (Se un test così esiste già, basta dichiararlo nel report.)
- La nota nel documento (`docs/CURA_AND_AGENT_API.md` §6, sotto «Cosa succede a `rowId`»): il
  `rowId` di una riga del motore **può cambiare fra compilazioni**; l'agente legge `GET /rows`
  prima di scrivere la cura e non conserva `rowId` del motore fra due compilazioni — la nota la
  scrive il ticket 08.

## Cosa NON deve uscire

- Nessun cambio al `catalog_id` del motore (Python) né al manifest Stremio.

## Come si verifica

Test nuovo (o esistente dichiarato) + nota nel ticket 08.
