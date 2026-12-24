Status: open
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
