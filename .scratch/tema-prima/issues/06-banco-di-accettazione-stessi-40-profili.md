Status: resolved (giro 1, run 384dc0e5)
Type: task
Blocked-by: 05

# 06 — Banco di accettazione: stessi 40 profili, stessa tornata in cieco

Il banco esiste già: `.scratch/profili_sintetici/` (40 profili × 180 titoli: 10 congrui, 10 misti,
20 random), dossier ciechi in `.scratch/valutazione_sintetica/`, brief in
`.scratch/briefs_sintetici/slave_1..5.md`. Base misurata: **16,4% BUONE / 57,4% VAGHE / 26,2%
SBAGLIATE** su 923 righe giudicate, 5 slave `pi` interactive.

## Cosa fare

1. Rifare i dossier con il codice nuovo (stessi profili, stesso `cap=100`, `n=16`, **con
   `YACA_TRANSIZIONE_PATH` = `pota100-lineare.npz`** come in produzione: il baseline precedente
   girava con `pota16` e non è confrontabile sui titoli — rifare anche il baseline con `pota100`).
2. Tornata di 5 slave in cieco (sint-6..10), stesso brief, stesso criterio BUONE/VAGHE/SBAGLIATE.
3. Consolidare con lo stesso script (`.scratch/verdetti_sintetici.json`) e produrre la tabella
   congrui / misti / random + totale, prima/dopo.
4. Misurare anche: righe per profilo, % righe con nome (base 44%), % righe con tema nei semi,
   tempo di `POST /scaffali` sul container.

## Accettazione (laDestination di `map.md`)

| | base | obiettivo |
|---|---|---|
| BUONE | 16,4% | **≥ 40%** |
| SBAGLIATE | 26,2% | **≤ 8%** |
| righe nominate | 44% | ≥ 90% |
| righe per profilo | 23,5 | 10-16 |

Se BUONE sta fra 25% e 40%: si riapre il ticket indicato dagli slave (quale difetto domina) e si
ri-misura, non si deploya. Se ≥ 40%: commit unico, immagine su GHCR, `docker compose pull && up -d
--no-build` sul mate (sidecar `tmdb-lingue.json` già in `/srv/yaca/services/graph/data/`).

## File

`.scratch/valutazione_sintetica/`, `.scratch/briefs_sintetici/`, `docs/CHANGELOG.md` alla fine.
