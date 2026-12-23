Status: open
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
