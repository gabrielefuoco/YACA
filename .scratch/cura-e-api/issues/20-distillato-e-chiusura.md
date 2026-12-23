Status: resolved
Type: task
Blocked by: 02, 08, 11, 14, 17, 18

# 20 — Distillato nei docs e chiusura della mappa

## Perché

Convenzione della repo (`docs/INDEX.md`, «Come si mantengono questi documenti»): nella mappa
resta il racconto, nei `docs/` il distillato. E le decisioni superate si **marcano**, non si
lasciano stanti.

## Cosa deve uscire

- `docs/PROFILE_AND_IDENTITY.md`: marcare superato il modello «cinque modalità» (con data,
  ticket, motivo) e descrivere il modello profili-persone.
- `docs/INDEX.md` e gli altri doc che parlano di `MODI_ABILITATI`: aggiornati o marcati.
- Le regole che valgono ancora (contratto `/api/agent/v1`, il token, la cura/istantanea, i limiti)
  in un documento di `docs/` — poche pagine, non un documento per ticket.
- Verifica a mano dei `file:riga` citati.
- Chiusura della mappa: `map.md` aggiornata con l'esito.

## Cosa NON deve uscire

- Un documento per ogni ticket.

## Come si verifica

Nessun link morto in `docs/INDEX.md`; chi non ha mai visto questa mappa legge `docs/` e sa chi
possiede cosa.

## Esito

Fatto. Il distillato della mappa è in `docs/`, e la mappa è chiusa.

- **`docs/PROFILE_AND_IDENTITY.md` rifatto** sul modello **profili-persone** (più profili per
  account, tipo `generale | anime | bambini`, leve da `derivaLeve`, anagrafica, storia per
  profilo con fan-out); la parte sul modello «cinque modalità» è marcata **superata** con data
  (23/12/2026), ticket (01–06 della mappa `cura-e-api`) e motivo; tutti i `file:riga` del
  documento sono stati verificati sul sorgente corrente.
- **Nuovo `docs/CURA_AND_AGENT_API.md`** (poche pagine, non un documento per ticket): contratto
  di `/api/agent/v1` (token proprietario, Bearer, `/state`, `/cure`, `/compile`, `/istantanee`,
  `/seeds`, `/rows`, `/signals`), cura / compilazione / istantanea, lista chiusa delle dieci
  operazioni, limiti dichiarati (24 righe, 32 caratteri, 20 semi, 30 operazioni, 10 istantanee,
  20 s), campo `gruppi` del motore, sorgente del seme e scala di precedenza unica, tabella degli
  errori, dove sta cosa (con i test). Aggiunto a `docs/INDEX.md` (mappa dei documenti, elenco
  moduli, Mermaid).
- **`docs/INDEX.md`**: modulo Profilo aggiornato (profili-persone), nuovo modulo Cura/API
  agente, riga `MODI_ABILITATI` via dalla tabella d'ambiente (al suo posto `AGENT_API`), zero
  link morti (verificato con script).
- **Gli altri `docs/`** che parlavano di `MODI_ABILITATI` / cinque modalità / `activeModo` /
  `config.cataloghi[modo]` sono aggiornati o marcati superati (stessa formula: data, ticket,
  motivo): `ALGORITHMS.md`, `CATALOG_LOGIC.md`, `FRONTEND.md`, `INTEGRATIONS.md`,
  `KITSU_MAPPING.md`, `LIBRARY_MODULE.md`, `PRESETS.md`, `STREMIO_INTERNALS.md`,
  `DEPLOYMENT_HOME_SERVER.md`, `CHANGELOG.md` (più la voce nuova per i ticket 07–22).
- **`map.md`**: *Decisions so far* aggiornata con il ticket 22 (sorgente del seme, scala unica) e
  sezione **Esito (23/12/2026)**: cosa è in main, la verifica, e cosa resta (solo il ticket 19,
  rimandato).
- **Verifica**: `docs/INDEX.md` senza link morti; ogni `file:riga` citato nei documenti scritti o
  modificati esiste e punta alla riga giusta (controllo automatico su path, range e prima/ultima
  riga). Restano `file:riga` stantii in sezioni storiche di documenti marcati superati
  (`STREMIO_INTERNALS.md` su `manifest.js`, `FRONTEND.md` su `configurazione.js`), lasciati come
  storia sotto la nota di superamento.
