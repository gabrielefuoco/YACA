Status: open
Type: task

# 43 — G11-2: studi solo Ghibli e Pixar, `X_struct` tematica, `strato_riga` unico

## Perché

Tre fatti verificati sui verdetti del giro 10: **Studio Ghibli 5/5 B e Animazione Pixar 3/3 B**
(gli unici studi assolti); *Anime Toei* 3 (2 V, 1 S), *Marvel Studios* 2 (1 B, 1 V), *Anime MAPPA*
1 S; e **`_e_strutturale` seleziona solo voci con `companies` o `directors`** — quindi in `X_struct`
non sono mai entrati i concetti tematici (`Anime sportivi`, `Medical drama`, `Film di guerra`, `Heist`,
`Boys' Love`, né `Paese × Genere`): è il perché di G40 fermo a 4/20 voci con ≥3 righe.
Inoltre 4 nomi larghi nudi dal ramo `tema` (Romantico, Ecchi, Psicologico, Vita quotidiana) nascono da
una **discordanza di «strato»** fra `anime_pct` (continuo, codice) e `sh.anime` (booleano, dump).

## Cosa fare (codice: `risp3.txt` §2.1, §2.3, §4.2, §4.3)

1. **Nomi di studio**: tenere in nomina **solo `Studio Ghibli` e `Animazione Pixar`**; rimuovere tutti
   gli altri (MAPPA, Toei, Madhouse, KyoAni, Production I.G, Blumhouse, A24, Marvel Studios,
   Legendary, Syncopy) — né come nomi né come generatori.
2. **`X_struct` tematica** (~24-26 concetti): `Paese × Genere`, `Genere × Genere`, `Genere × Core-KW`
   — *Anime sportivi*, *Medical drama*, *Boys' Love (BL)*, *Thriller coreani*, *Drammi coreani*,
   *Commedie francesi*, *Drammi francesi*, *Crime britannico*, *Commedie britanniche*, *Thriller
   spagnoli*, *Nordic noir*, *Horror giapponese*, *Film di guerra*, *Western*, *Film di gangster*,
   *Heist e rapine*, *Courtroom drama*, *Commedie horror*, *Fantascienza horror*, *Fantascienza
   thriller*, *True crime*, *Documentari naturalistici*, più Ghibli e Pixar. Precalcolare i bacini
   (`bacino_movie`, `bacino_series`) in `carica_x_struct` (oggi si chiama `K.titoli()` e
   `np.flatnonzero` a ogni richiesta).
3. **`strato_riga` unico**: una funzione booleana sulla testa servita
   (`anime_arr[head_rows].mean() >= 0.80`) che imposta `sh.anime` e si usa per `largo_nudo`,
   `lift-etichette` e il prefisso `Anime ·`; il dump legge `sh.anime` senza ricalcolarlo.

## Accettazione

- 0 righe nominate con studi multi-genere; Ghibli e Pixar restano in nomina.
- **≥ 12 concetti su 26** in `X_struct` tematica con ≥3 righe sul banco; **+55/85 righe** rispetto al
  giro 10 (576).
- **0 broad nudi residui dal ramo `tema`** (`strato_riga` unico).
- `test_nessuno_studio_multigenere_nomina`, `test_x_struct_tematica_ha_i_bacini_precalcolati`,
  `test_strato_riga_unico`.

## File

`services/graph/strutturali.py`, `tassonomia.py`, `interessi.py`, `parametri.py`,
`upstream/costruisci-x-struct.py`.
