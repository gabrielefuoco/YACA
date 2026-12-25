Status: open
Type: task
Blocked by:

# 02 — Nascondere (eliminare) una riga motore spenta, in modo reversibile

## Perché

Una riga del motore spenta **resta per sempre**: `riga.togli` su riga motore oggi è idempotente e
si limita a rimetterla `spenta` (serve al ticket 01 di v4: «una riga spenta non torna accesa da
sola»). L'agente non ha modo di toglierla dall'elenco. Specifica:
[`../handoff-v5.md`](../handoff-v5.md) §1b.

## Cosa deve uscire

1. **Nuova operazione di cura** (12ª) `riga.nascondi { rowId, nascosto?: boolean }` (default
   `nascosto: true`) — oppure `riga.elimina { rowId }`, **scegli e dichiara**:
   - vale **solo su righe motore** (`origine: motore`) e **solo se `stato: spenta`** (se accesa →
     400 con messaggio che dice di spegnerla prima con `riga.stato`);
   - lo stato «nascosta» si persiste nella cura (es. `nascoste: [rowId]`), quindi sopravvive a
     ricompilazioni, riavvii e `PATCH`;
   - con `nascosto: false` si annulla (la riga ricompare in `/rows` e nel manifest).
2. **Effetto**: una riga nascosta è **esclusa** da `GET /rows`, da `/state.righe` e dal manifest;
   `POST /compile` non la rimette in gioco (nemmeno se la riconciliazione le riporta lo stesso
   `rowId`/stessi semi: resta nascosta) e la dichiara in un campo esplicito (`righeMotore.nascoste`
   o `nascoste`), non la conta come «aggiunta».
3. **Reversibilità**: togliere l'operazione dalla cura (`PATCH /cure` `rimuovi: [{op, rowId}]` o
   `PUT` che non la contiene) o `cura.svuota` fa tornare la riga all'automatico (visibile di nuovo
   se il motore la produce). Non tocca le righe accese.
4. **Limiti e validazione**: la nuova op conta nel limite di 60 operazioni per richiesta, accetta
   solo `rowId` noti (400 con l'elenco come le altre op), ed è idempotente (nascondere due volte
   la stessa riga non è un errore).
5. Test: spegni → nascondi → `/rows` non la contiene più, `/compile` non la rimette, manifest
   senza quella riga; `nascosto:false` o rimozione della op → ricompare; riga accesa → 400;
   `cura.svuota` → torna all'automatico; idempotenza.

## Cosa NON deve uscire

- Nessun `docs/` (ticket 06). Non toccare `src/library/`, `services/graph/`.
- Non rompere la garanzia v4 del ticket 01: una riga **spenta** (non nascosta) continua a non
  tornare accesa da sola dopo una ricompilazione.
