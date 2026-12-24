Status: open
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
