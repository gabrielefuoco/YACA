Status: open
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
