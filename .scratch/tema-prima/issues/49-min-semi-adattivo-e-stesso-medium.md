Status: open
Type: task
Blocked-by: 48

# 49 — G13-3: `min_semi` adattivo per bacino + semi dello stesso medium sui blueprint `X_struct`

## Perché

Il blocco debole del giro 12 è P01-08 («congrui»): **59,5% B / 36,5% V / 4,0% S**, contro 80,9% di
P09-16. La causa (`risp4.txt` §1.4) non è il profilo: concetti `X_struct` larghi (bacino
1.000–5.000) accesi da **1–2 semi per caso** (*Supereroi* da *Holiday Special*, *Western* da 1 seme,
*Film noir* da 1 seme, *Storie lesbiche* da *Carol*), e **semi dell'altro medium** che accendono un
blueprint (`risp4.txt` §1.4 punto 2).

## Cosa fare (`risp4.txt` §1.4, §3.3 `genera_blueprint_strutturali_g13`)

1. In `genera_blueprint_strutturali` (`services/graph/interessi.py`):
   - **filtrare i semi sul medium del blueprint** prima della proiezione (`seed_is_tv` == medium);
   - **`min_semi` adattivo sul bacino**: 2 se `bacino ≤ 500`, **3** (≥2 non-library) se `500 < bacino ≤ 2000`,
     **4** se `bacino > 2000`; `ammetti_singolo_loved` solo se `bacino ≤ 300`;
   - niente riempimento a tutti i costi: se restano solo candidate con <3 semi su concetti larghi, la
     board si ferma prima.
2. Parametri in `parametri.py` (nuovi, con nomi chiari e commento).

## Accettazione

- P01-08: buone **≥ 70%** (da 59,5) nel cieco, o almeno +8 punti in cieco; il tasso di sbagliate non
  sale (≤ 4,0%).
- Il conteggio righe totale non scende sotto **600** (il pool serve a ruotare 6+6 al giorno; se il
  taglio è più forte di −50 righe, dillo con i numeri e proponi la soglia alternativa).
- Copertura semi invariata o migliore (±1 pt).
- Determinismo ok, latenza ≤ 1.300 ms, suite verde (+1 rosso preesistente), test:
  `test_min_semi_adattivo_per_bacino`, `test_blueprint_non_acceso_da_semi_altro_medium`,
  `test_singolo_loved_solo_su_concetti_stretti`.

## File

`services/graph/interessi.py`, `services/graph/parametri.py`, `services/graph/tests/`.
