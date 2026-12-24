Status: resolved
Type: task
Blocked by: —

# 05 — Duplica profilo con eredità dei semi (+ PATCH tipo verificato)

## Perché

I profili nuovi partono con 0 semi: l'agente ha dovuto copiare a mano ~40 semi di curiosità in due
cure. Manca `duplica`. E il cambio di `tipo` via PATCH sul profilo attivo va confermato (lo userà
un agente). Specifica: [`../handoff-v3.md`](../handoff-v3.md) §5 e §8 secondo punto.

## Cosa deve uscire

- `POST /api/profilo/profili/:id/duplica` (o sotto `/api/agent/v1`, decidi e dichiara) con body
  `{ nome, ereditaSemiDa?: profileId, tipo? }`: crea un profilo nuovo (tipo `generale` salvo
  richiesta) e, se `ereditaSemiDa` c'è, copia nel nuovo profilo i **semi** del profilo sorgente
  (i segnali/watchlist del sorgente) **senza toccare il sorgente** e **senza copiare cura né
  istantanee**. Errori chiari se il sorgente non esiste o il nome è duplicato.
- Documenta nel report (e per il ticket 09) **cosa** viene copiato: solo i segnali? anche la
  watchlist? (decidi la regola più semplice e coerente con `WatchHistory`).
- Verifica del §8b: `PATCH /api/profilo/profili/:id { tipo }` funziona anche quando il profilo è
  **quello attivo**, e l'eliminazione delle istantanee curate al cambio tipo è quella
  documentata (`cambiaTipoProfilo` in `src/profile/anagrafica.js`). Se qualcosa non torna,
  sistemalo.
- Test: duplica con eredità (i semi appaiono in `/seeds` del nuovo profilo, il sorgente non
  cambia, cura e istantanee non copiate), errori, PATCH tipo sull'attivo.

## Cosa NON deve uscire

- Nessun `docs/` (ticket 09). Non toccare `WatchHistory`/`signals` (ticket 06-07 li toccano in un
  altro lavoro: qui si scrivono solo i segnali tramite la porta della libreria).

## Come si verifica

`npx jest` verde + test nuovi; prova viva: duplica un profilo e leggi `/seeds` del nuovo.

## Esito

- **Rotta scelta**: `POST /api/profilo/profili/:profileId/duplica` (stessa superficie di anagrafica profili protetta da `richiedeSessione`, utilizzabile sia con cookie sia con Bearer dell'agente; `src/api/agent/index.js` lasciato intatto per il ticket 02).
- **Body**: `{ nome, ereditaSemiDa?: profileId, tipo?, emoji? }`. Il profilo nuovo nasce non attivo con `tipo: 'generale'` salvo richiesta esplicita.
- **Cosa viene copiato** (solo se `ereditaSemiDa` è indicato): i documenti `WatchHistory` del profilo sorgente (tutti i segnali salvati nel documento: `loved`, `liked`, `watched`, `negative`, `library`), letti e scritti esclusivamente tramite la porta della libreria (`cronologiaDi` / `scriviBatchCronologia` in `src/library`). La watchlist `UserLibraryItem` è a livello di account (non per profilo) e non viene duplicata: `semiDi` la legge automaticamente per i profili non-`bambini` appena c'è almeno una riga in `WatchHistory`, mentre per `bambini` resta isolata (`isolaSemi: true`). Il profilo sorgente non viene modificato; `Cura`, `Istantanea` e `TasteProfile` non vengono copiati.
- **Errori**: `400 richiesta_non_valida` per nome mancante/duplicato nell'account (confronto case-insensitive dopo `trim`) o `tipo` invalido; `404 non_trovato` se `:profileId` o `ereditaSemiDa` non esistono o appartengono a un altro account.
- **Verifica §8b (`PATCH /api/profilo/profili/:profileId { tipo }` sull'attivo)**: funziona anche sul profilo attivo (mantiene `activeProfileId`, bumpa `manifestChanged: true` e `configVersion`, elimina `Istantanea` per `{ owner, profilo }` e lascia `Cura`). Aggiunta guardia `tipoPrima !== tipoScelto` in `cambiaTipoProfilo` così un PATCH idempotente con lo stesso tipo non cancella le istantanee.
- **File modificati**: `src/profile/anagrafica.js`, `src/profile/index.js`, `src/api/profilo.js`, `tests/anagraficaProfili.test.js`, `.scratch/handoff-v3/issues/05-duplica-profilo.md`.
- **Verifica**: `npx jest` → `tests/anagraficaProfili.test.js` verde (23/23); sulla suite completa 237/243 passed (1 skipped), 6 failed dovute ad ambiente worktree senza dump DuckDB/TMDB e senza `frontend/node_modules` (`duckDbAndMatchmaker`, `candidateProvider`, `activeProfileHydration`, `animeOverridesCertify`, `donghuaCatalog`, `presetBurtonOrdering`).
