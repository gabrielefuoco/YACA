Status: resolved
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

## Esito

- Confermata la decisione: resta il `400 richiesta_non_valida` dichiarato quando un'operazione nomina un `rowId` del motore scomparso dall'istantanea viva; nessuna modifica a `services/graph/` né al manifest Stremio.
- Test aggiunto in `tests/curaModulo.test.js`: `rowId del motore scomparso dall'istantanea viva ⇒ 400 dichiarato e istantanea intatta` (compila un'istantanea viva, invia `PUT /api/agent/v1/cure` con `riga.rinomina` su `yaca_999999_movie`, verifica `400 richiesta_non_valida` che nomina il `rowId`, nessuna cura scritta, e `Istantanea` viva + `GET /api/agent/v1/rows` invariati).
- Nota da riportare in `docs/CURA_AND_AGENT_API.md` §6 (ticket 08): il `rowId` di una riga del motore può cambiare fra compilazioni quando cambia il seme rappresentativo; l'agente legge `GET /rows` prima di scrivere la cura e non conserva `rowId` del motore fra due compilazioni.
