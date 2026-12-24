Status: resolved
Type: task
Blocked by: 01, 02, 03, 04, 05, 06, 07

# 09 — Documentazione, changelog, chiusura della mappa

## Perché

Ogni punto dell'handoff v3 chiede il suo pezzo di `docs/CURA_AND_AGENT_API.md` e la convenzione
del repo vuole changelog + Esito.

## Cosa deve uscire

- **`docs/CURA_AND_AGENT_API.md`**:
  - §1 (rowId): il nuovo formato dell'id (`yaca_<sha1(semi)[:10]>_<medium>`), il seme forte come
    metadato, la riconciliazione `id_vecchio → id_nuovo` nella compilazione, il `400` su id
    sconosciuto in `riga.ordina`/`stato`/`rinomina`, la compatibilità coi vecchi id;
  - §2 (catalogo manuale): le quattro rotte `/api/agent/v1/cataloghi-manuali`, il contratto sugli
    id tipizzati (con l'esempio `1420`), il comportamento in Esplora/manifest/anteprima;
  - §3 (dedup + metriche): l'opzione, le metriche per riga e globali, `metriche` in `/istantanee`;
  - §4 (`riga.semiMotore`): l'operazione nuova nella tabella delle operazioni;
  - §5 (duplica profilo): rotta, eredità dei semi, cosa si copia e cosa no;
  - §6 (indice `WatchHistory` per medium): come convivono `movie:<id>` e `tv:<id>`;
  - §7 (segnali ambigui → 400): la regola;
  - §8a (anteprima con id sconosciuto/tipo incoerente → 400/404).
  - Ogni `file:riga` citato verificato.
- **`docs/CHANGELOG.md`**: voce del 24/12/2026 (handoff v3).
- **`.scratch/handoff-v3/map.md`**: sezione **Esito** (commit, verifica, cosa resta).
- Ticket 09: `Status: resolved` + `## Esito` (gli 01–07 li chiudono i loro autori).

## Cosa NON deve uscire

- Nessuna modifica al codice.

## Come si verifica

Nessun link morto in `docs/INDEX.md`; i `file:riga` esistono.

## Esito

- **`docs/CURA_AND_AGENT_API.md`**: aggiornato su tutti i punti dell'handoff v3 (nuovo formato `rowId` stabile + `seme_forte` + riconciliazione + `400` espliciti + compatibilità, §4.14 cataloghi manuali con id tipizzati ed esempio `1420`, `dedupRighe` + `duplicatiRimossi` + `metriche` in `/compile`/`/rows`/`/istantanee`/`/attiva`, operazione `riga.semiMotore` nella lista ora di 11 operazioni, `POST /api/profilo/profili/:profileId/duplica` e guardia idempotente su `cambiaTipoProfilo`, indice `WatchHistory` per medium + migrazione + `chiaveCronologia`, `400` su `tmdbId` numerico ambiguo in `POST/DELETE /signals`, §8.2 anteprima `404`/`400`, tabella §12 aggiornata con i file e test nuovi). Tutti i riferimenti `file:riga` riallineati al sorgente corrente.
- **`docs/CHANGELOG.md`**: aggiunta voce del 24/12/2026 per l'handoff v3 con i commit di `main`.
- **`.scratch/handoff-v3/map.md`**: aggiunta sezione **Esito (24/12/2026)**.
- **Verifica**: controllo automatico link relativi e `file:riga` in `docs/CURA_AND_AGENT_API.md` e `docs/INDEX.md` (`bad=0`); grep positivo di tutti i 12 nomi di campo/simboli nuovi in `docs/CURA_AND_AGENT_API.md`. Nessuna modifica a `src/`, `services/`, `tests/`, `scripts/`.
