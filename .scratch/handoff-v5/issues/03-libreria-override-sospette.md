Status: resolved
Type: task
Blocked by:

# 03 — Libreria: override/rimozione di un item, risoluzioni sospette, titoli ambigui

## Perché

`ignora_seme("tv:12477")` esclude il seme dai gusti, ma l'item resta in libreria Stremio come
`tv:12477` «Fourth Reading»: l'agente non può correggerne la risoluzione né rimuoverlo. Il sync
può anche produrre doppioni ambigui (*Scrubs* `tv:295778` revival 2026 vs `tv:4556` serie 2001:
stesso titolo, due schede, nessun avviso). Specifica: [`../handoff-v5.md`](../handoff-v5.md) §2.

## Cosa deve uscire

1. **Override di un item di libreria**: endpoint per correggere la risoluzione di un item
   (es. `POST /api/profilo/libreria/:itemId/override { medium?, tmdbId?, motivo? }` o
   `{ da, a }`, con `profileId` validato come le altre rotte) e per **rimuoverlo**
   (`DELETE /api/profilo/libreria/:itemId`, con effetto su `/seeds` e `/libreria`); in alternativa
   estendere `ProfileSeedRule` agli item di libreria. **Scegli la rotta e dichiarala**; deve
   funzionare sia con la sessione (pannello) sia con il Bearer dell'agente (`/api/agent/v1/...` se
   preferisci una rotta agente dedicata, o entrambe riusando la stessa porta).
2. **`risoluzioniSospette`** in `GET /api/agent/v1/state` (e, se costa poco, in `/seeds`):
   `[{ itemId, rawItemId, titolo, motivo, chiaveSuggerita? }]` per gli item di libreria con
   `risoluzione.ok === false` o `motivo: 'titolo-ambiguo'`; così l'agente lo vede in `stato` senza
   chiamare `libreria` a ogni giro.
3. **`titolo-ambiguo` nell'ingest Stremio**: se durante l'ingest lo stesso titolo normalizzato
   corrisponde a **più schede TMDB** (stesso nome, anni/ID diversi — es. *Scrubs* 2001 vs 2026)
   oppure un item ha `risoluzione.ok === false`, salvare l'avviso
   `risoluzione: { ok: false, motivo: 'titolo-ambiguo', alternative: [...] }` visibile in
   `GET /api/profilo/libreria`; l'item resta in libreria ma è segnalato.
4. **`ignora_seme` non basta per la libreria**: documenta (nel codice e nell'`## Esito`) che un
   item ignorato come seme **resta visibile in libreria**, e che `risoluzioniSospette` lo cita
   (oppure, se decidi diversamente, che l'ignora lo toglie da libreria: dichiaralo).
5. Test: override di `tv:12477` → `movie:12477` cambia i semi derivati; `DELETE` dell'item lo
   toglie da `/libreria` e da `/seeds`; `risoluzioniSospette` in `/state` elenca l'item con
   `ok:false` e quello `titolo-ambiguo`; ingest con due candidati stesso titolo → `alternative`
   valorizzato; profilo di un altro account → 404.

## Cosa NON deve uscire

- Nessun `docs/` (ticket 06). Non toccare `src/cura/` (tranne l'aggiunta minima di
  `risoluzioniSospette` in `leggiStato`, `src/cura/letture.js`), `src/api/configurazione.js`,
  `services/graph/`.
- Nessuna nuova dipendenza, nessun LLM.

## Esito

Chiuso il ticket 03 (handoff-v5) con le scelte seguenti:

1. **Override e rimozione di un item di libreria** (`src/api/profilo.js`, riusando `richiedeSessione` che accetta sia sessione cookie del pannello sia Bearer dell'agente):
   - **`POST /api/profilo/libreria/:itemId/override`** con body `{ profileId?, medium?, tmdbId?, a?, motivo? }`: risolve il profilo dell'account (404 `non_trovato` se altrui), individua l'item anche per chiave canonica (`movie:<id>`/`tv:<id>`) via `trovaItemLibreriaCanonico`, e registra una regola `ProfileSeedRule` (`kind: 'override'`) tramite `overrideSeme`. Non muta il documento raw di Stremio: `GET /api/profilo/libreria` e `GET /api/agent/v1/seeds`/`/state` applicano entrambi gli override del profilo, quindi la correzione è reversibile e resiste ai sync successivi.
   - **`DELETE /api/profilo/libreria/:itemId`** con `profileId` opzionale in query/body (404 se altrui): soft-delete (`removed: true`) sull'item trovato anche per chiave canonica, sincronizzazione verso Stremio se la chiave è presente, e registrazione di `ignoraSeme` (`motivo: 'rimosso-da-libreria'`) sulla chiave canonica quando nota, così anche gli item già visti (che `visioniDaItemsLibreria` mantiene intenzionalmente nonostante `removed: true`) spariscono da `/seeds` e `/state`.
   - **`GET /api/profilo/libreria`** accetta anche `?profileId=` (404 se altrui) e applica `normalizzaVoceLibreria` + `applicaOverrideLibreria` + `arricchisciConTipoIncoerente` (da `src/library/diagnostica.js`).
2. **`risoluzioniSospette` in `GET /api/agent/v1/state`**: `calcolaRisoluzioniSospette` (`src/library/diagnostica.js`, esportata come `library.risoluzioniSospette`) produce `[{ itemId, rawItemId, titolo, motivo, chiaveSuggerita?, alternative?, ignorato? }]` per gli item con `risoluzione.ok === false` (inclusi `titolo-ambiguo`, `tipo-incoerente` con `chiaveSuggerita`, `doppio-prefisso`, `kitsu-senza-mappa`, `imdb-non-mappato`, `id-non-risolto`) e per gli item ignorati come seme. Gli item corretti da override escono dall'elenco.
3. **`titolo-ambiguo` nell'ingest Stremio**: aggiunto `risoluzione: { type: Mixed, default: null }` in `UserLibraryItem`. `LibrarySyncService.rilevaTitoliAmbigui` raggruppa gli item attivi per titolo normalizzato e, quando ci sono ≥ 2 identità canoniche `(medium, tmdbId)` distinte (es. *Scrubs* `tv:295778` 2026 vs `tv:4556` 2001), mantiene entrambi in libreria marcando `risoluzione: { ok: false, motivo: 'titolo-ambiguo', alternative: [...] }`.
4. **Scelta dichiarata per `ignora_seme`**: un item ignorato come seme **resta visibile in libreria** (si esclude solo dai gusti e dai semi); `risoluzioniSospette` in `/state` lo cita comunque con `ignorato: true` (`motivo: 'ignorato-come-seme'` se la risoluzione era `ok: true`, altrimenti il motivo di errore esistente).
5. **Test**: aggiunto `tests/v5LibreriaOverrideSospette.test.js` (6 test su override, delete, isolamento 404, `risoluzioniSospette`, `ignora_seme`, `rilevaTitoliAmbigui`).
