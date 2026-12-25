Status: open
Type: task
Blocked by: 01

# 02 — La riconciliazione automatica non brucia `versione` (+ diagnosi del 409, storico)

## Perché

`riconciliaRighe` riscrive la cura con i nuovi id **incrementando `versione`**: per il client è
indistinguibile da una scrittura concorrente (v11→v12→v13→v14 senza scritture, e `scrivi_cura` con
`expectedVersion: 13` rifiutata). Specifica: [`../handoff-v4.md`](../handoff-v4.md) §2.

## Cosa deve uscire

1. **Separare la revisione utente dalla migrazione**: la migrazione automatica aggiorna un campo a
   parte (`revisioneMigrazione` / `migrataIl` / `migrazione: {il, da, a}`) e **non** incrementa
   `versione`; `GET /cure` espone `versione` (scritture) e `migrazione`; `PUT /cure` accetta
   `expectedVersion` sulla versione scritture. (Chi scrive la cura resta `PUT/PATCH /cure` → +1.)
2. **`409 conflitto_versione` diagnostico**: il corpo include `versioneAttuale`, `origine`
   (`agente | pannello | migrazione | sistema`), `aggiornataIl`, e se sono cambiate le operazioni o
   solo gli id.
3. **`GET /cure`**: `ultimaScrittura: { origine, il }`; e **`GET /cure/storico?limit=20`**
   (versione, origine, il, operazioni cambiate) — breve, si può tenere in un array nel documento o
   in una collezione a parte (decidi e dichiara).
4. Test: una compilazione che migra id **non** cambia `versione`; `expectedVersion` resta valida
   dopo una migrazione automatica; il 409 porta i campi nuovi; `GET /cure/storico` elenca.

## Cosa NON deve uscire

- Nessun `docs/` (ticket 08). Non toccare `src/library/`, `services/graph/`.

## Come si verifica

`npx jest` verde + test nuovi; prova viva: scrivi cura → compila (con migrazione) → rileggi
`GET /cure`: `versione` invariata, `migrazione` valorizzata; `PUT` con la stessa `expectedVersion`
passa.
