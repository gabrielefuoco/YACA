Status: open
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
