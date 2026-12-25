Status: resolved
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

## Esito

- `POST /api/configurazione/anteprima` accetta anche `rowId` oltre a `id`.
- Se `id`/`rowId` corrisponde a una riga dell'istantanea viva (non nel manifest perché spenta) o a un catalogo manuale disattivato (`enabled: false` / `disabled: true` / `attivo: false`):
  - valida `type` come oggi (`400 richiesta_non_valida` se incoerente);
  - se la riga/catalogo ha titoli salvati: `200` con `spenta: true` al top level e card dai titoli salvati (cap `PREVIEW_CAP = 20`), arricchite tramite `leggiMetaSemiBatch` (zero chiamate TMDB) e con `anime: boolean` su ogni card;
  - se la riga/catalogo è spenta senza titoli salvati: errore strutturato **`409 riga_spenta`** (non `404 non_trovato`) con messaggio azionabile.
- `src/catalog/previewContract.js` (`formatPreviewResponse`): aggiunge `anime: boolean` su ogni card e `spenta: true` al top level solo quando richiesta.
- `GET /api/agent/v1/rows`: ogni riga espone `anteprimabile: boolean` (`Array.isArray(titoli) && titoli.length > 0`).
- Test in `tests/v5RigheEAnteprima.test.js`.
