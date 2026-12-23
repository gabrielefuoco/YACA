Status: open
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
