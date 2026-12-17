Status: open
Type: task
Blocked-by: 31

# 35 — Dedup finale con Exclusive Peeling, gate a due regimi, regola ≥2 semi

## Perché

I valutatori trovano ancora **5 coppie duplicate con 8/12 titoli uguali** (`Dramma d'epoca`/`Dramma in
costume · Romantico`, `Samurai`/`Samurai e jidaigeki`, `Relazioni lesbiche`/`Storie LGBTQ+`,
`Commedia romantica asiatica`/`Amore gay`, `Vita quotidiana`/`Vita quotidiana · recenti`).

`POOL_MAX_CONDIVISI_12 = 2` **è dichiarato e usato** in `costruisci_pool` (verificato), quindi le
ipotesi sono due, entrambe da verificare: (a) il dedup gira **prima** del filtro finestra 12 e della
diversificazione, e togliendo i FALSE risalgono gli stessi titoli; (b) `RBO@20(p=0.85)` è quasi cieco
agli 8 titoli in posizione 4-12 (i primi 3 slot assorbono ~40% del peso). **Diagnosi prima della cura.**

## Cosa fare

1. **Un solo cancello post-pipeline** (dopo firma, L*, diversificazione): `overlap@5 ≤ 1` (0 in board),
   `overlap@12 ≤ 2` (1 in board), `OverlapCoefficient@12 ≤ 0.20`, `RBO@20 < 0.35`.
2. **Exclusive Peeling**: quando due righe collidono, sottrarre i top-12 già presi e tenere la seconda
   solo se conserva `L* ≥ 8`, purezza intatta e ≥65% della rilevanza (salva le righe che condividono
   solo blockbuster ponte, uccide i cloni).
3. **Regola ≥ 2 semi** (salvo 1 seme `loved` con `lift ≥ 8` e `width_index < 0.35`): chiude le righe da
   1 seme «interessi mai espressi» dai valutatori.
4. **Gate a due regimi**: fino a K_min = 7 righe per medium ammette Q ≥ 0,55 e ΔF > 0; da K_min+1 a
   K_max = 10 solo se Q ≥ 0,72 e ΔF ≥ τ_high. (Dopo il 32, che porta `Q`.)

## Accettazione

- Coppie con `overlap@12 > 2` o `OverlapCoefficient@12 > 0.20`: **0** su tutti i 40 profili.
- `P_eff / pool ≥ 0.92`; righe da 1 seme: **0** (salvo la regola dichiarata).
- Le 5 coppie nominate: o sparisce una delle due, o il contenuto è ridotto a ≤2 titoli condivisi.
- `test_il_cancello_finale_uccide_i_cloni`, `test_exclusive_peeling_salva_la_riga_distinta`.

## File

`services/graph/interessi.py` (`costruisci_pool`, `board_del_giorno`), `parametri.py`.
