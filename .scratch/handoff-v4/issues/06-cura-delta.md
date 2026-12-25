Status: resolved
Type: task
Blocked by: 01

# 06 — Cura in delta (`PATCH /cure`), limite 60, `riga.aggiungi`+`riga.unisci` atomici

## Perché

Il profilo ha 18–23 operazioni su un limite di 30 e `PUT /cure` **sostituisce** tutta la lista: a
ogni giro l'agente doveva ricostruire a mano tutte le operazioni (rischio di perdere righe, margine
quasi zero). E `riga.aggiungi` + `riga.unisci` nella stessa richiesta dà 400 (la macro non vede le
righe create nel primo passaggio). Specifica: [`../handoff-v4.md`](../handoff-v4.md) §6.

## Cosa deve uscire

1. **`PATCH /api/agent/v1/cure` con delta applicato dal server**:
   `{ expectedVersion, aggiungi?: [op], aggiorna?: [op], rimuovi?: [{op, rowId}], ordina?: [ids] }`
   — legge la cura corrente, applica le modifiche **atomicamente** (le `riga.aggiungi` esistenti
   restano), valida come `PUT` e risponde con la cura nuova.
2. **Limite operazioni a 60** (da 30) — o entrambi: alza il limite e aggiungi il `PATCH`.
3. **`riga.aggiungi` + `riga.unisci` nella stessa richiesta**: la macro deve vedere le righe create
   nel primo passaggio (oggi 400). Anche `riga.semiMotore` su una riga aggiunta dalla stessa cura.
4. Test: PATCH delta (aggiungi, aggiorna, rimuovi, ordina) → cura risultante giusta e `versione` +1;
   `expectedVersion` sbagliata → 409; due PATCH concorrenti, uno solo vince; 60 operazioni passano;
   `riga.aggiungi` + `riga.unisci` nella stessa richiesta → ok.

## Cosa NON deve uscire

- Nessun `docs/` (ticket 08). Non cambiare la semantica di `PUT /cure` (sostituisce ancora).

## Come si verifica

`npx jest` verde + test nuovi; prova viva: PATCH che aggiunge una riga e ne unisce due appena create.

## Esito

- `src/cura/limiti.js`: `OPERAZIONI_PER_RICHIESTA_MAX` alzato da 30 a 60.
- `src/cura/cura.js`, `src/cura/index.js`, `src/api/agent/index.js`: aggiunto `PATCH /api/agent/v1/cure` con delta `{ expectedVersion, aggiungi?, aggiorna?, rimuovi?, ordina? }`, applicato atomicamente alla cura corrente e validato con lo stesso percorso di `PUT /cure` (`validaESalvaCura`), restituendo la cura aggiornata con `versione` +1 (e `409 conflitto_versione` diagnostico su conflitto/concorrenza).
- `riga.aggiungi` + `riga.unisci` nella stessa richiesta verificato sia su `PUT` sia su `PATCH` (il primo passaggio di `risolviCura` crea le righe prima della valutazione delle macro).
- Test: aggiornato il test del limite in `tests/curaModulo.test.js` (60 sì, 61 no) e aggiunti test dedicati in `tests/versioneECuraDeltaV4.test.js` (delta, concorrenza, limite 60, `aggiungi`+`unisci`).
