Status: open
Type: task
Blocked by: 01, 02, 03, 04, 05, 06, 07

# 08 — Documentazione, changelog, chiusura della mappa

## Perché

Ogni punto dell'handoff v4 chiede il suo pezzo di `docs/CURA_AND_AGENT_API.md` e la convenzione
del repo vuole changelog + Esito.

## Cosa deve uscire

- **`docs/CURA_AND_AGENT_API.md`**:
  - §1 (cluster motore): lineage del cluster rigenerato (stato/nome/posizione ereditati),
    `righeMotoreNonRispettate`, `righeMotore` diff in `/compile` (`aggiunte`/`rimosse`/
    `riattivate`/`spente`), `azione: "rigenerata"`, `riga.togli` su riga motore idempotente,
    `migrazioniRighe` in `/istantanee`;
  - §2 (versione/migrazione): `versione` = solo scritture, `migrazione`/`revisioneMigrazione`
    separata, `409` con `versioneAttuale`/`origine`/`aggiornataIl`, `GET /cure` con
    `ultimaScrittura`, `GET /cure/storico`;
  - §3 (ricerca): film e serie, `medium=movie|series`, forma unica
    `{id:"tmdb:<id>", tmdbId, type, name, …}`, prestazioni;
  - §4 (semi ignorati/override/libreria): le rotte `/signals/ignora`, `/signals/override`,
    `ignorati` in `/seeds` e `/state`, la libreria con `itemId` canonico + `risoluzione`;
  - §5 (metadati semi): `generi`/`anno`/`voto`/`anime` in `/seeds`/`/rows` (o `?dettagli=1` + batch
    `POST /semi/dettagli`), con cache;
  - §6 (cura delta): `PATCH /cure` con `aggiungi`/`aggiorna`/`rimuovi`/`ordina`, limite 60,
    `riga.aggiungi`+`riga.unisci` atomici;
  - §7 (addendum `riga.semiMotore`): togli di un seme non risolvibile, array vuoti omessi,
    idempotenza, `righeOrfane` senza righe agente rimosse.
  - Ogni `file:riga` citato verificato.
- **`docs/CHANGELOG.md`**: voce del 25/12/2026 (handoff v4).
- **`.scratch/handoff-v4/map.md`**: sezione **Esito** (commit, verifica, cosa resta).
- Ticket 08: `Status: resolved` + `## Esito` (gli 01–07 li chiudono i loro autori).

## Cosa NON deve uscire

- Nessuna modifica al codice.

## Come si verifica

Nessun link morto in `docs/INDEX.md`; i `file:riga` esistono.
