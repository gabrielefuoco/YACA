Status: resolved
Type: task
Blocked by: 12

# 13 — Scrivere la cura: `GET /cure`, `PUT /cure`

## Perché

Le istruzioni della cura sono ciò che l'agente scrive in chat mentre discute con te; sono il
punto di scrittura più frequente e devono essere **gratis**: nessuna chiamata al motore, nessun
effetto sulla home.

## Cosa deve uscire

- `GET /cure?profileId=` — la cura del profilo (istruzioni + versione + data).
- `PUT /cure` — sostituisce le istruzioni; valida tutto secondo il ticket 12; niente effetto sulla
  home.
- `expectedVersion` (o equivalente) per non pestarsi i piedi; conflitto ⇒ `conflitto_versione`.
- Limiti (ticket 15) dichiarati negli errori.
- Test: scrivere la cura non cambia `GET /rows` né `/state`; validazioni; conflitto di versione.

## Cosa NON deve uscire

- Nessuna chiamata al motore dentro `PUT /cure`.
- Nessuna compilazione implicita.

## Come si verifica

Test: due `PUT` con la stessa `expectedVersion`: uno solo vince; `PUT` invalido ⇒
`richiesta_non_valida` con il motivo.

## Esito

Fatto. `GET /api/agent/v1/cure?profileId=` e `PUT /api/agent/v1/cure` vivono nel modulo
`src/cura/` e parlano solo con la sua porta (`src/cura/index.js`); le rotte stanno in
`src/api/agent/index.js`. Tutte richiedono `richiedeSessione` (cookie o Bearer), verificano
`profileId` come dell'account (altrimenti 404 `non_trovato`) e rispettano `AGENT_API`.

- Scrivere la cura NON chiama il motore e NON tocca l'istantanea viva: `PUT /cure` valida,
  risolve e salva solo il documento `cure` (versione + 1, `aggiornataIl`). Un test misura che
  dopo un `compile` un `PUT /cure` lascia `/rows` e `/state` identici e non aggiunge chiamate
  al motore.
- La lista chiusa è in `src/cura/operazioni.js`: le dieci operazioni del ticket 12, con
  discriminante `op` (scelta nostra: il ticket non lo nominava) e campi ammessi uno per uno.
  Le macro `riga.sposta`, `riga.unisci`, `riga.separa` si risolvono in gruppi dichiarati in
  `src/cura/risoluzione.js` (la stessa funzione usata dal PUT e dalla compilazione).
- Validazione: seme sconosciuto ⇒ `richiesta_non_valida` (verifica su `indice.getById`),
  duplicati nella stessa riga, seme in due righe dichiarate, nome > 32 caratteri, semi per riga
  > 20, operazioni per richiesta > 30, righe per profilo > 24, riferimenti a righe inesistenti:
  sempre `richiesta_non_valida` con il limite nel messaggio e nessuna scrittura.
- `expectedVersion` (intero ≥ 0) è il testimone del conflitto: due PUT con la stessa versione
  fanno vincere il primo e rispondere `409 conflitto_versione` al secondo (scrittura atomica
  su `(owner, profilo, versione)` + indice unico `(owner, profilo)`).
- Decisione presa (dove il ticket taceva): le righe aggiunte dall'agente fanno parte della
  cura; un PUT che non le nomina più le toglie dall'istantanea, mentre le righe dell'agente
  nominate da un'operazione (rinomina/stato/sposta/…) restano. Una riga del motore non si
  cancella mai: `riga.togli` la spegne.
- Test: `tests/curaModulo.test.js` (cura che non tocca la home, validazione, conflitto,
  macro, limiti). `npx jest` verde a meno delle 6 suite rosse d'ambiente dichiarate.
