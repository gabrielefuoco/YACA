Status: resolved
Type: task
Blocked by: 01, 02, 03, 04, 05

# 06 — Documentazione, changelog, chiusura della mappa handoff-v5

## Perché

Perché le rotte, i campi e i limiti nuovi siano scritti dove l'agente li cerca, e la mappa
racconti com'è finita.

## Cosa deve uscire

1. **`docs/CURA_AND_AGENT_API.md`**: anteprima di riga spenta (payload `spenta: true`, `anime`
   nelle card, errore `riga_spenta`), `anteprimabile` in `/rows`, la nuova operazione
   `riga.nascondi` (o `riga.elimina`) con effetto/reversibilità, le rotte di override/rimozione
   della libreria e `risoluzioniSospette` in `/state`, `titolo-ambiguo` nell'ingest,
   `titoliDettagli` in `/rows?dettagli=1`, `stato`/`origine` in `/istantanee`, i limiti nuovi;
   ogni `file:riga` verificato sul sorgente al momento della scrittura.
2. **`docs/CHANGELOG.md`**: voce del 25/12/2026 (handoff v5).
3. **`.scratch/handoff-v5/map.md`**: sezione **Esito (25/12/2026)** — commit, verifica, cosa resta.
4. Ticket 06 `Status: resolved` + `## Esito`.

## Cosa NON deve uscire

- Solo documentazione: nessuna modifica a `src/`, `services/`, `tests/`, `scripts/`.

## Esito

- Aggiornato `docs/CURA_AND_AGENT_API.md`:
  - aggiornato il conteggio operazioni da 11 a **12** (intro e §6) e aggiunto riferimento a `.scratch/handoff-v5/`;
  - documentata **`riga.nascondi`** (§6, `Cura.nascoste`, `Istantanea.nascosta`, esclusione da `/rows`, `/state.righe`, `righeServibili`, `POST /compile.righe` e presenza in `righeMotore.nascoste`);
  - documentati **`anteprimabile`**, **`titoliDettagli`** e **`titoliTotale`** in `GET /rows` (§4.5) e la persistenza di `titoli`/`semiChiavi` sulle righe spente non nascoste;
  - documentati **`stato`** e **`origine`** in `GET /istantanee` (§4.9);
  - documentate le rotte **`POST /api/profilo/libreria/:itemId/override`** e **`DELETE /api/profilo/libreria/:itemId`**, `?profileId=` su `GET /api/profilo/libreria`, `titolo-ambiguo` in ingest (`LibrarySyncService.rilevaTitoliAmbigui` / `UserLibraryItem.risoluzione`), `trovaItemLibreriaCanonico`, e il comportamento di `ignora_seme` rispetto alla libreria (§4.16);
  - documentato **`risoluzioniSospette`** in `GET /api/agent/v1/state` (§5);
  - documentata l'anteprima di riga spenta / catalogo manuale disattivato (`rowId`, `spenta: true`, `409 riga_spenta`, `anime: boolean` su tutte le card) in §8.2 e `riga_spenta` nella tabella errori §10;
  - aggiornati i `file:riga` spostati e la tabella §12 con i file e test v5 (`tests/v5RigheEAnteprima.test.js`, `tests/v5LibreriaOverrideSospette.test.js`).
- Aggiunta voce handoff v5 (25/12/2026) in `docs/CHANGELOG.md`.
- Aggiunta sezione `## Esito (25/12/2026)` in `.scratch/handoff-v5/map.md`.
- Verifica automatica: tutti i link relativi e i riferimenti `file:riga` di `docs/CURA_AND_AGENT_API.md` esistono e sono in range (`bad=0`); tutti i termini richiesti sono presenti.
