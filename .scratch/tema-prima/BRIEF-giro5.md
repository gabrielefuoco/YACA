# Brief — giro 5: il buco delle conferme, il gate del lift, i semi orfani

## Goal

Chiudere i ticket **24 → 22 → 23** in quest'ordine, perché si tengono: prima si rende **onesta la
misura** (la guardia deve contare la stessa cosa dell'audit), poi si usa quella misura per togliere i
nomi incidentali, poi si usano le regole rimaste per far entrare in una riga i semi che oggi non
finiscono da nessuna parte.

## Dove

Repo `C:/Users/gabri/APP/YACA` (Windows, `bash`, **`py -3`**). Working tree **non committato**: quattro
giri sopra. Costruisci sopra.

Leggi: i ticket `.scratch/tema-prima/issues/{24,22,23}-*.md`; il report del giro 4
(`~/.herdr/slaves/reports/5cb3580b-*.md`); il report del giro 3 (`ca284c62-*.md`, §1 ticket 20 per
l'audit e §7 per i rischi aperti). Il dump di riferimento è `.scratch/tema-prima/dump-giro4d.json`.

## Env (le `YACA_*` sono no-op)

```bash
export YACA_TRANSIZIONE_PATH=services/graph/data/v46-transizione/pota100-lineare.npz
export YACA_VICINI_PATH=services/graph/data/v46-vicini100/vicini-top100.npz
export ASSI_CANONE_PATH=services/graph/data/assi-canone.npz
export KW_TFIDF_DIR=services/graph/data/kw-tfidf
```

## Baseline (stato attuale, giro 4)

| metrica | valore |
|---|---|
| banco: righe servite | 714 (17,9/profilo) |
| banco: nome confermato ≥3/5 (minimo fra le parti) | 92,1% — stretta 82,1% |
| banco: righe con nome <3/5 | 39 su 491 valutabili |
| righe in cui `conferme` ≠ supporto letterale | **72** ← questo è il ticket 24 |
| profilo vero | 16 righe: 10 nominate (3 film + 7 serie) + 6 mini |
| profilo vero: semi coperti | **10/21 film, 25/41 serie** |
| mini-righe per profilo | 5,2 |
| tempo per chiamata | ~1,9 s |

## Il fatto che devi usare per il gate del lift

Il lift di quartiere si calcola **una volta** sul grafo e va in un artefatto. Valori già misurati (usali
per validare il tuo script, tolleranza ±5%):

```
new york city 1.05 · 1970s 1.63 · 1960s 1.88 · 1980s 2.33 · anime 2.56 · based on manga 3.35
1940s 3.44 · time travel 5.58 · martial arts 5.98 · neo-noir 6.49 · superhero 7.56 · christmas 7.65
halloween 8.59 · dark fantasy 8.93 · zombie 14.85 · documentary 17.04 · madrid, spain 40.17
ireland 41.96 · vietnam war 41.04 · isekai 44.05
```

Suggerimento di calcolo (evita le conversioni): `x = colonna della keyword in `X_kw` (densa su `n`),
`s = W_bin @ x`, `lift = mean(s[mask] / deg[mask]) / (n_tag / N)`. Su 20 tag costa secondi.

## Gate (bloccanti, in ordine)

- **G1 (ticket 24)**: righe con `conferme != supporto letterale` = **0**; audit e guardia danno lo
  stesso numero; banco ≥ 90% e righe ≥ 700. Se la correzione fa scendere le righe sotto 700, dillo.
- **G2 (ticket 22)**: lo sweep `{3,4,5,6,8}` con la tabella per soglia; il default è quello che
  massimizza la precisione senza scendere sotto 700 righe. Sul banco **0** nomi di ambientazione sotto
  soglia; `HeadPrecision@5` non scende sotto 92,1%.
- **G3 (ticket 23)**: profilo vero — **Léon → Neo-noir** (≥3/5); semi coperti nei film **≥ 14/21**;
  righe nominate totali **≥ 12**; `HeadPrecision` ≥ 92,1%; righe con nome <3/5 ≤ 39.
- `py -3 -m pytest -q` → **233 verdi / 2 rossi preesistenti**
  (`tests/test_graph_pipeline.py::test_i_metadati_riproducono_i_numeri_noti`,
  `services/graph/tests/test_interessi.py::test_premerge_saghe_senza_coesione_unisce_capitoli_separati`)
  / 5 saltati.

Se un gate non passa, **fermati lì**, scrivi il numero vero e cosa hai provato. Non allentare una
verifica per far uscire un nome.

## Regole

- Ogni numero con il comando accanto. Nessun test adeguato all'esito.
- **Nessun commit, push, deploy, SSH.** La tornata in cieco la lancia il master.
- Determinismo: due run con `PYTHONHASHSEED` diversi → dump identico.
- Non toccare: grafo `W`, `engine.raccomanda_multi`, `U(r)`, il canale strutturale del giro 4 (a parte
  il riuso in `conferme_del_nome`).

## Cosa riportare

1. Per ogni ticket: cosa hai cambiato, numero prima/dopo, gate raggiunto o no.
2. **Per il 24**: la diagnosi delle 72 righe (quali percorsi le producevano), non solo la correzione.
3. **Per il 22**: la tabella dello sweep con i nomi persi e guadagnati.
4. **Per il 23**: il profilo vero riga per riga (nome, fonte, conferme per parte, primi 6 titoli) e la
   copertura dei semi nei 40 profili (media e minimo, prima/dopo).
5. Test, `git diff --stat`, artefatti nuovi (percorso, byte, sha256).
6. Rischi aperti in ordine di quanto ti preoccupano.
