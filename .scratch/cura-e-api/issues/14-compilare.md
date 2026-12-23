Status: open
Type: task
Blocked by: 11, 12

# 14 — Compilare: `POST /compile`, `GET /istantanee`, tornare indietro

## Perché

La compilazione è l'atto che trasforma le istruzioni in una home: chiama il motore con i semi del
profilo e le istruzioni della cura, e mette online l'istantanea. È l'unico momento in cui il
motore viene chiamato per la cura.

## Cosa deve uscire

- `POST /compile` — chiama il motore (ingresso del ticket 10), valida, produce l'istantanea,
  la rende viva. Risposta: id istantanea, versione, righe.
- `GET /istantanee` — l'elenco delle compilazioni del profilo (data, esito, durata, righe).
- Tornare indietro: eleggere a viva una istantanea precedente.
- Fallimento (motore giù, errore, timeout): `motore_giu` / `non_disponibile`, **l'istantanea
  precedente resta viva**, nessuna scrittura a metà.
- Una sola compilazione alla volta per profilo (chi vince lo decide il ticket 12).
- Test: compilazione riuscita; fallita; rollback; due compilazioni concorrenti.

## Cosa NON deve uscire

- Nessuna compilazione automatica, né a orologio né su scrittura di cura.
- Nessuna chiamata al motore dal percorso di lettura di Stremio.

## Come si verifica

Test di integrazione con il motore finto: `compile` → `GET /rows` mostra le righe nuove; un
`compile` fallito lascia `GET /rows` come prima.
