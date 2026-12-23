Status: resolved
Type: task
Blocked by: 12

# 15 — Limiti dichiarati

## Perché

Il motore ha le sue misure: il pool di un profilo sta in **18-24 righe**, i nomi stanno dentro i
**32 caratteri** (`parametri.py`), ogni riga costa una diffusione. Un agente senza freni riempie
la home di quaranta righe con nomi lunghi un tema. I tetti sono **quelli di oggi**, dichiarati,
non numeri inventati.

## Cosa deve uscire

- Tetti in un posto solo (costanti del modulo cura), con il numero accanto al nome:
  - righe per profilo: **24**;
  - lunghezza nome: **32 caratteri**;
  - semi per riga: **DA FISSARE** (ragionevole);
  - modifiche per richiesta: **DA FISSARE** (ragionevole).
- Oltre il tetto: `{ error: { code: 'richiesta_non_valida', message } }` con il limite toccato
  nel messaggio; nessuna scrittura.
- Test: ogni tetto, con il confine (24 sì / 25 no).

## Cosa NON deve uscire

- Tetti diversi nelle diverse rotte: uno solo, riusato dalla validazione.

## Come si verifica

Test dei limiti; `grep -n` delle costanti: una definizione sola.

## Esito

Fatto. I tetti stanno in **un posto solo**: `src/cura/limiti.js` (`LIMITI`), letti da
validazione, risoluzione e compilazione; nessun altro file ne ridefinisce i numeri.

I due numeri che il ticket lasciava da fissare:
- **semi per riga: 20** — una riga con più di venti semi non è più un tema, è la storia intera;
- **modifiche per richiesta: 30** — una richiesta che tocca più di trenta cose è una
  riscrittura, non una cura (un riordino ampio di 24 righe resta sotto il tetto).

Valori già decisi e confermati: righe per profilo **24**, nome riga **≤ 32 caratteri**.

Oltre il tetto: `{ error: { code: 'richiesta_non_valida', message } }` con il limite toccato
nel messaggio (es. «supera il limite di 20 semi per riga», «Troppe righe: il limite è 24
righe per profilo») e **nessuna scrittura** (la versione della cura non cambia).

Test in `tests/curaModulo.test.js`: ogni confine provato da tutt'e due i lati — nome 32 sì /
33 no, semi 20 sì / 21 no, operazioni 30 sì / 31 no, righe 24 sì / 25 no — più i casi
`riga.semi`/`riga.unisci` che supererebbero i 20 semi dopo l'operazione.
