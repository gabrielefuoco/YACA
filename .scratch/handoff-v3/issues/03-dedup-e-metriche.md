Status: resolved
Type: task
Blocked by: 01

# 03 — Dedup tra righe + metriche per riga nella compilazione

## Perché

Due righe del motore (anime) condividono 3 titoli; nelle righe create a mano la sovrapposizione è
maggiore. Non c'è modo di dire «non ripetere titoli già presenti in una riga precedente» né di
vedere l'entità della sovrapposizione. Specifica: [`../handoff-v3.md`](../handoff-v3.md) §3 e
§8 terzo punto.

## Cosa deve uscire

1. **Opzione di compilazione/cura** (es. `opzioni: { dedupRighe: true }` sul `PUT /cure` o sul
   `POST /compile` — decidi la forma e dichiarala): un titolo appare **una sola volta** nella
   home, nella riga più prioritaria (ordine dichiarato), **senza buchi**.
2. **Metriche nella risposta di `POST /compile`**: per ogni riga
   `metriche: { titoli, giaVisti, duplicatiConRighePrecedenti, punteggioMin, punteggioMax }`, più
   un riepilogo globale (`duplicatiRimossi: n`). Le stesse metriche anche nelle istantanee
   recenti di `GET /istantanee` (§8c) — o almeno dichiara cosa c'è.
3. Test: titolo presente in due righe → con `dedupRighe: true` compare solo nella prima;
   metriche coerenti; senza opzione il comportamento è quello di oggi.

## Cosa NON deve uscire

- Nessun `docs/` (ticket 09). Niente frontend.

## Come si verifica

`npx jest` verde + test nuovi; prova viva con due righe che si sovrappongono.

## Esito

- **Opzione scelta**: `opzioni: { dedupRighe: true }` nel corpo di `POST /api/agent/v1/compile` (default `false`: comportamento invariato). Validazione stretta in `src/cura/compila.js` (`validaOpzioniCompilazione`): tipi errati o chiavi sconosciute → `400 richiesta_non_valida`. `src/api/agent/index.js` inoltra `opzioni` a `cura.compila` (1 riga).
- **Dedup e buchi**: `applicaDedupEMetriche` (`src/cura/istantanea.js`) scorre le righe nell'`ordine` finale (dopo eventuale riordino da `migrazioniRighe`). Con `dedupRighe: true` ogni titolo (`chiaveTitolo`) appare una sola volta nella riga più prioritaria; le righe che si svuotano vengono omesse e `ordine` viene rinumerato `1..k` (niente buchi).
- **Metriche per riga e globale**:
  - ogni riga in `POST /compile`, `POST /istantanee/:id/attiva` e `GET /rows` espone `metriche: { titoli, giaVisti, duplicatiConRighePrecedenti, punteggioMin, punteggioMax }` (`punteggioMin`/`Max` sono `null` se assenti; `duplicatiConRighePrecedenti` conta le sovrapposizioni con righe precedenti prima della rimozione);
  - riepilogo globale `duplicatiRimossi: n` salvato su `Istantanea` (`src/cura/models/Istantanea.js`) e restituito da `POST /compile`, `POST /istantanee/:id/attiva` e `GET /istantanee`;
  - **ripiego dichiarato per istantanee vecchie** in `GET /istantanee`: se `r.metriche` non è salvato, `metricheDiRigaConRipiego` ricalcola `titoli`, `duplicatiConRighePrecedenti`, `punteggioMin`, `punteggioMax` sui titoli salvati con `giaVisti: 0` (la cronologia al momento della vecchia compilazione non è storicizzata) e `duplicatiRimossi: 0`.
- **Test**: `tests/dedupSemiMotore.test.js` (unit + HTTP end-to-end).
