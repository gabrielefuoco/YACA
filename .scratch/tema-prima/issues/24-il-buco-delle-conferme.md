Status: open
Type: task

# 24 — Il buco delle conferme: 72 righe su 491 contano qualcosa che non è il nome mostrato

## Perché (misurato sul dump del giro 4)

Confrontando `conferme` (il campo che il dump registra per ogni riga) con il supporto **letterale** del
nome mostrato — i titoli dei primi 5 che portano almeno una keyword dell'etichetta scritta:

- righe di cluster: 506, di cui 491 con un nome risolvibile;
- righe in cui `conferme` **≠** supporto letterale: **72**.

Esempi:

```
32_random movie  «Arti marziali»        conferme=4   supporto letterale=1-2
   B13 (hand to hand combat) · Fast & Furious 5 · Resident Evil · Danny the Dog (martial arts) · Transporter
02_congruo movie «Anime · Vita di campagna» conferme=1   supporto letterale=5
03_congruo series «Fantasy»             conferme=5   supporto letterale=3
```

Non è una scelta di disegno: è il residuo del percorso in cui `_conferme` nasceva dal **tema** (e dal
suo insieme di keyword) invece che dalla **parola del nome**. Il ticket 20 ha reso la misura
indipendente, ma la guardia interna è rimasta indietro su una parte delle righe: l'audit dice 92,1% e
i giudici vedono nomi falsi.

## Cosa fare

1. **Una sola funzione**: `conferme_del_nome(nome, testa_kws)` in `tassonomia.py`, che risolve il
   predicato **letterale** del testo (mappa: la keyword che dà l'etichetta; tassonomia: la `firma`
   se c'è, altrimenti le keyword della voce; fatto strutturale: regista/studio) e conta i titoli dei
   primi `RIGA_TESTA_N` che lo soddisfano, con lo stato ternario (UNKNOWN ≠ FALSE).
2. La guardia, il ripescaggio e il campo `conferme` del dump devono usare **questa** funzione, e
   l'audit del ticket 20 deve dare lo stesso numero **per costruzione** (stesso codice, non una
   seconda implementazione).
3. **Diagnosi prima della cura**: per le 72 righe, riporta quali erano i due numeri e quale percorso
   li produceva. Se una riga era servita con `conferme` gonfiato, dillo con il nome.

## Accettazione

- Righe in cui `conferme != supporto letterale`: **0** (verificabile con lo stesso script che ha
  trovato le 72; va lasciato in `.scratch/tema-prima/`).
- Audit e guardia danno lo stesso numero sulla stessa riga: test
  `test_la_guardia_e_l_audit_contano_la_stessa_cosa` (su 20 righe del dump, congelate).
- Sul banco: `HeadPrecision@5` (minimo fra le parti) ≥ 90% e righe servite ≥ 700. Se la correzione
  fa scendere le righe sotto 700, **dichiara il numero** e non allentare la soglia.
- `test_la_conferma_e_letterale_sul_nome_mostrato`.

## File

`services/graph/tassonomia.py` (`conferme_del_nome`), `services/graph/interessi.py` (guardia,
ripescaggio, dump), `.scratch/tema-prima/audit.py` (riuso della funzione).
