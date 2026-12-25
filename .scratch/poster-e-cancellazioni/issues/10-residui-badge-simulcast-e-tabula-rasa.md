Status: open
Type: task
Blocked by: —

# 10 — Residui: badge del simulcast perso, tabula-rasa via

## Perché

Due decisioni prese dopo i ticket: il badge `EP 12` / `ITA 8` del simulcast anime si perde come
il `tlBadge` (Q20), e `scripts/tabula-rasa-profili.js` si cancella con il suo test (il reset del
vecchio modello «modalità» è già stato eseguito). Il primo lascia in `airing.js` un produttore
di testo che non consuma più nessuno; il secondo è l'unica voce saltata dal ticket 07.

## Cosa deve uscire

1. **`src/anime/airing.js` — `applyAiringStateBadges`**: smette di produrre il testo che non
   disegna più nessuno (`_forceBadgeText` / `EP n` / `ITA n`). Tieni i cloni `_ita_offset` e
   tutto ciò che serve ancora alla card (stato, `_airingDocTmdbId`, `_itaBadge`): rimuovi solo
   ciò che dopo il ticket 02 non ha più consumatori — verifica con `git grep` prima di togliere.
   Aggiorna/rimuovi i test dei badge simulcast che restano orfani.
2. **`scripts/tabula-rasa-profili.js`** (126L) e **`tests/tabulaRasaProfili.test.js`**:
   cancellati (conferma dell'utente: reset già eseguito).
3. Chiudi la voce in `.scratch/poster-e-cancellazioni/issues/07-cancellazioni-rischio-basso.md`
   (spunta e annota «risolta dal ticket 10») e annota la decisione in `02-ita-nel-nome.md`.

## Cosa NON deve uscire

- Niente `docs/` (ticket 09). Nessun'altra cancellazione. Niente cambi di comportamento fuori
  dal badge perso.

## Come si verifica

- `npx jest` — baseline prima e dopo: stessi rossi preesistenti.
- `npm run lint` pulito sui file toccati.
- `git grep _forceBadgeText` (o il nome del campo): 0 consumatori.
