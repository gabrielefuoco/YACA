Status: resolved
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

## Esito

- Aggiornato `docs/CURA_AND_AGENT_API.md` con tutte le modifiche dell'handoff v4 (ticket 01–07): lineage e diff del cluster motore, separazione `versione`/`revisioneMigrazione` + `GET /cure/storico` + diagnosi `409`, `PATCH /cure` delta + limite 60 operazioni, addendum `riga.semiMotore` e `righeOrfane`, nuova §4.15 ricerca titoli film+serie (`GET /api/ricerca?tipo=titolo`), rotte `signals/ignora` e `signals/override` + `ProfileSeedRule`, nuova §4.16 libreria normalizzata (`GET /api/profilo/libreria`) e metadati Tier 1 (`?dettagli=1` e `POST /api/agent/v1/semi/dettagli`).
- Aggiornati i riferimenti `file:riga` stantii in `docs/CURA_AND_AGENT_API.md` sul sorgente corrente (verifica automatica `bad=0`).
- Aggiunta voce del 25/12/2026 in `docs/CHANGELOG.md` e sezione **Esito (25/12/2026)** in `.scratch/handoff-v4/map.md`.
- Nessuna modifica al codice (`src/`, `services/`, `tests/`, `scripts/`).
