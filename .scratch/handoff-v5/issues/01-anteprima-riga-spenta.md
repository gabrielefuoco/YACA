Status: open
Type: task
Blocked by:

# 01 — L'anteprima di una riga spenta funziona (non `404 Catalogo sconosciuto`)

## Perché

Dopo `riga.stato { acceso: false }` su una riga del motore (es. `yaca_5ce9573d88_series`), il
pannello chiede l'anteprima con `POST /api/configurazione/anteprima { id, type, profileId }` e
YACA risponde `404 non_trovato — Catalogo sconosciuto: yaca_5ce9573d88_series`, perché una riga
spenta non entra nel manifest del profilo. Specifica: [`../handoff-v5.md`](../handoff-v5.md) §1a.

## Cosa deve uscire

1. **`POST /api/configurazione/anteprima`** accetta anche un `rowId` (o un `catalog_id`) di riga
   **presente in `/rows` ma spenta**: risponde con le card dei titoli dell'ultima istantanea in cui
   era accesa (i `titoli` salvati nella riga dell'istantanea viva), con un campo **`spenta: true`**
   al livello del payload; non `404`.
   - Vale anche per `POST /api/configurazione/anteprima { id }` di un **catalogo manuale
     disattivato** (definizione presente ma catalogo spento).
   - Se la riga è spenta e **non ha titoli salvati** (istantanea vecchia, riga nata spenta, …):
     errore **strutturato** `riga_spenta` (non `catalogo_sconosciuto`), con messaggio azionabile.
   - Le card dell'anteprima portano **`anime: boolean`** (serve a verificare a colpo d'occhio una
     riga; vedi anche il ticket 04).
   - Il tipo richiesto resta validato come oggi (400 se incoerente).
2. **`GET /api/agent/v1/rows`** (e `/rows` agente): ogni riga espone **`anteprimabile: boolean`**
   (`true` se la riga ha titoli con cui costruire l'anteprima, `false` altrimenti) così il client
   evita la chiamata che fallisce. Deve essere coerente con ciò che l'anteprima sa servire.
3. Test: anteprima di riga motore spenta → 200 con `spenta: true` e tante card quanti i titoli
   della riga; riga spenta senza titoli → errore `riga_spenta`; anteprima di catalogo manuale
   spento; `anteprimabile` false per riga spenta senza titoli e true per riga accesa.

## Cosa NON deve uscire

- Nessun `docs/` (ticket 06). Non toccare `src/library/`, `services/graph/`.
- Non cambiare il contratto delle anteprime esistenti (preset, prompt, filters, catalogo di
  profilo acceso): stessi campi di oggi, più `anime` e `spenta`.
