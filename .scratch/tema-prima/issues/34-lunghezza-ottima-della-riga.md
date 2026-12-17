Status: open
Type: task

# 34 — Lunghezza ottima della riga L* ∈ [8, 20] con purezza proporzionale

## Perché

Oggi la finestra 12 è una soglia rigida: `FINESTRA_12_MIN_TRUE = 8` su 12 (il report diceva 10, il
parametro è 8), `RIGA_LEN_MIN = 8`. Una nicchia con 9 titoli tutti veri può morire; una riga con 12
veri e 8 ignoti si sporca. Il giro 7 ha perso 143 righe (−18%) e ~32 righe **buone** in assoluto.

## Cosa fare

Scegliere per ogni riga il prefisso ottimo `L* ∈ [8, 20]` massimizzando
`J(L) = P_eff(L)^2 · Rel_DCG(L)^0.5 · (1 − e^{−L/6})` con purezza proporzionale
(`n_true(min(L,12)) ≥ 0.75·min(L,12)`, **0 FALSE**), dopo aver scartato FALSE e titoli sotto il
pavimento PPR. Codice di riferimento in `risp.txt` §4.2 (`seleziona_lunghezza_ottima`).

## Accettazione

- Recupera **≥ 30 righe** sui 40 profili (da 630 a ≥ 660) senza far salire SBAGLIATE oltre +0,5 punti.
- Almeno il 65% delle righe recuperate giudicato BUONO in cieco.
- 0 FALSE nei primi min(L*,12); `test_la_lunghezza_ottima_non_introduce_false`.

## File

`services/graph/interessi.py` (`filtra_finestra_12` → `seleziona_lunghezza_ottima`), `parametri.py`.
