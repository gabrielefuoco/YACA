Status: resolved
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

## Esito

Fatto. Modulo `src/cura/` (porta in `src/cura/index.js`, modelli `models/Cura.js` e
`models/Istantanea.js`) e rotte in `src/api/agent/index.js`.

- `POST /api/agent/v1/compile` è **sincrona**: risolve la cura in gruppi dichiarati, legge i
  semi del profilo dai due medium dalla porta della libreria (`src/library.semiDi`), chiama
  `POST /scaffali` **senza** `board_giorno` (e senza `medium`, così un solo giro copre film e
  serie), con i `gruppi` risolti e i semi «di curiosità» aggiunti alla lista `semi`. Tetto di
  tempo dichiarato: `LIMITI.TEMPO_MASSIMO_COMPILAZIONE_MS = 20000` ms, oltre ⇒ `motore_giu`.
- `graphClient.scaffali` inoltra `gruppi` (normalizzati) solo quando ci sono: senza `gruppi`
  il payload è quello di oggi (test in `tests/graphClientGruppi.test.js`, più la parità del
  motore già in `services/graph/tests`).
- Una sola compilazione alla volta per profilo (lock in memoria per `owner::profilo`):
  la seconda risponde `409 compilazione_in_corso`.
- Successo: nasce l'istantanea `ok` (righe con titoli, `semi`, `versioni` del motore, durata),
  prima come non viva, poi scambio di bandierina con compensazione: se lo scambio fallisce
  la precedente torna viva. Le righe dichiarate stanno sopra il budget `n` (16, misurato su
  `SCAFFALI_PER_MODALITA`), il budget si stringe per non superare le 24 righe di profilo, e
  uno scaffale senza titoli non entra nell'istantanea. Si conservano le ultime 10 compilazioni
  più la viva.
- Fallimento (rete, timeout, 5xx, risposta senza scaffali): `motore_giu` o `non_disponibile`;
  si registra un documento `esito: 'errore'` con `errore: { code, message }` (così `/state`
  può dire che l'ultimo tentativo è fallito) e **la viva precedente resta intatta**.
- `GET /api/agent/v1/istantanee` elenca le compilazioni (id, data, esito, durata, viva, righe
  sintetiche). Ritorno indietro: `POST /api/agent/v1/istantanee/:istantaneaId/attiva` elegge a
  viva una istantanea `ok` precedente, una chiamata sola, nessun motore (una fallita ⇒
  `richiesta_non_valida`; id sconosciuto ⇒ 404 `non_trovato`). Rotta scelta da noi: il ticket
  diceva «tornare indietro» senza nominarla.
- Test: `tests/curaModulo.test.js` — compile riuscita (payload senza `board_giorno`, con
  `gruppi`), fallita (viva precedente intatta + `/state` esito errore), concorrente (409),
  rollback (nessuna chiamata al motore).
