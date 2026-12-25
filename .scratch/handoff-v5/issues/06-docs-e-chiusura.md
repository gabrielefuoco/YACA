Status: open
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
