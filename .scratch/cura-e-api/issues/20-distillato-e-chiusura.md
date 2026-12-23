Status: open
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
