Status: open
Type: task

# 44 — G11-3: maschera `genre 16` prima di `argpartition`/`L*`, `Q_high` 0,72 → 0,64 per i CNF

## Perché

Nel giro 10 la guardia Animazione/live-action ha tolto 205 righe fuori posto, ma girando **dopo** il
taglio top-k/`L*` molte righe live-action sane muoiono per fame di candidati (sotto `RIGA_LEN_MIN=8`).
Inoltre il gate a due regimi con `Q_high = 0,72` tiene fuori dal pool righe con nome CNF/specifico
(il divario segnalato nel giro 9: Q≈0,62 per un tema medio).
E `ppr_multi` crea un `ThreadPoolExecutor(max_workers=8)` **per chiamata** (verificato): sotto carico
è thread churn e jitter (921 ms vs 1.984 ms nel dump).

## Cosa fare

1. **Maschera `F_anim` (`genre=16`) dentro il vettore di proiezione PPR**, prima di `argpartition` e
   `L*` (per le righe che non dichiarano animazione/anime).
2. **`Q_high` da 0,72 a 0,64** per i soli concetti `specific`/CNF verificati (mai `broad`).
3. **`ThreadPoolExecutor` singleton di processo** per `nth` in `camminata.ppr_multi` (con
   `atexit.register`), al posto del pool per chiamata.

## Accettazione

- **+25/40 righe** live-action sane recuperate rispetto al giro 10 (a parità di sbagliate).
- Latenza mediana **< 1.300 ms** (3 × 40 × 2), con `ThreadPoolExecutor` singleton.
- `Purity@12` ≥ 99,5%; 0 titoli con animazione fuori posto.
- `test_la_maschera_animazione_gira_prima_di_L_star`, `test_il_pool_thread_e_un_singleton`.

## File

`services/graph/interessi.py` (proiezione/L*), `camminata.py` (pool thread), `parametri.py`.
