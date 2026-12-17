# Brief — giro 6: il cancello a 4/5, il pool per concetto, la rotazione

## Goal

Chiudere i ticket **25 → 26 → 27**: il nome di una riga deve essere vero **per 4 titoli su 5** (non 3),
il pool deve nascere **proiettando i semi sui concetti** (non partizionandoli) e la board deve
**ruotare** su quel pool, senza mai riempire con righe false.

## La fonte del disegno

`C:/Users/gabri/AppData/Local/Temp/yaca-handoff/risp2.txt` (1059 righe, con **codice pronto** per il
cancello, il generatore per concetto con yield estimator, la proiezione PPR, il pool builder e la
rotazione). Leggila tutta prima di scrivere codice. I punti in cui ci discostiamo sono in fondo.

## Dove

Repo `C:/Users/gabri/APP/YACA` (Windows, `bash`, **`py -3`**). Working tree **non committato**: cinque
giri sopra. Costruisci sopra.

Leggi: i ticket `25`, `26`, `27`; il report del giro 5 (`~/.herdr/slaves/reports/982ad13a-*.md`, §1
per la distribuzione delle conferme e §2 per il lift stratificato); `map.md`.

## Env (le `YACA_*` sono no-op)

```bash
export YACA_TRANSIZIONE_PATH=services/graph/data/v46-transizione/pota100-lineare.npz
export YACA_VICINI_PATH=services/graph/data/v46-vicini100/vicini-top100.npz
export ASSI_CANONE_PATH=services/graph/data/assi-canone.npz
export KW_TFIDF_DIR=services/graph/data/kw-tfidf
```

## Baseline (giro 5, misurata)

| metrica | valore |
|---|---|
| banco: righe servite / di cluster con nome | 759 / 545 |
| conferme del nome: 5/5 · 4/5 · **3/5** · ≤2/5 | 37,3% · 24,4% · **29,9%** · 8,3% |
| **≥4/5 (il nuovo cancello)** | **61,7%** (334 righe) |
| profilo vero: righe nominate | 10 (film 5, serie 5) |
| profilo vero: pool con `n=48`, pavimento 0 | **9** ← il tetto da rompere |
| copertura dei semi (banco, media) | 36,9% |
| mini-righe | 208 su 759 |
| tempo per chiamata | ~1,9 s |
| giudizio in cieco | 28,3% buone / 45,2% vaghe / 26,5% sbagliate |

## Ordine e gate

```
25 (cancello 4/5 + lift stratificato)  → G25: 0 righe <4/5; il crollo misurato e dichiarato (300-360 nomi)
26 (generazione per concetto + proiezione + faccette) → G26: pool ≥12 sul profilo vero, mediana ≥18 sul banco, P_eff ≥10
27 (pool + rotazione + viste dichiarate + cruscotto)  → G27: 7 giorni simulati, 0 collisioni, ≥50% fresco/giorno
```

**G25 da solo fa scendere le righe**: non è un fallimento, è l'aritmetica (334 nomi su 545). Non
consegnare il 25 senza il 26: lo stato servibile è quello dopo il 26. Se il 26 non arriva al gate,
**fermati e scrivi il numero vero**: meglio un pool di 9 righe vere che 20 righe finte.

**G27**: se la rotazione entra ma il pool non regge 7 giorni senza collisioni, dillo e tieni la
rotazione spenta (`ROTATION_ENABLED=False`) invece di servire doppioni.

## Punti in cui ci discostiamo dal senior

1. **`used_concepts`/padre per medium**, non globale.
2. **Riusa `rbo_top`** esistente, non la sua `rbo_top20`.
3. **L'Approccio 3** (concetti a un passo dal grafo) **non entra** in questo giro: rischio che i
   `semi_membri` diventino irriconoscibili nel popup. Resta per un giro successivo, misurato.
4. **Le soglie del lift stratificato vanno misurate**, non importate: contenuto ≥5 e ambientazione ≥15
   sono il punto di partenza; se sul banco `magia`/`romantico` restano fuori, abbassa a 4,5 e riporta
   il numero, ma **non** sotto.
5. **Il gate a 4/5 si applica anche alle faccette e ai nomi composti** (minimo fra le clausole), e
   anche alle varianti di nome del ticket 27.

## Regole

- Ogni numero con il comando accanto. Nessun test adeguato all'esito.
- **Nessun commit, push, deploy, SSH.** La tornata in cieco la lancia il master.
- Determinismo: due run con `PYTHONHASHSEED` diversi → dump identico; la rotazione è una funzione
  pura di `(profilo, data, pool)`.
- Non toccare: grafo `W`, `engine.raccomanda_multi`, `U(r)`, il canale strutturale del giro 4 (a parte
  il riuso nel cancello).
- Test: oggi 240 verdi / 2 rossi preesistenti
  (`tests/test_graph_pipeline.py::test_i_metadati_riproducono_i_numeri_noti`,
  `services/graph/tests/test_interessi.py::test_premerge_saghe_senza_coesione_unisce_capitoli_separati`)
  / 5 saltati.

## Cosa riportare

1. Per ogni ticket: cosa hai cambiato (file + funzioni), numeri prima/dopo contro l'accettazione,
   gate raggiunto o no.
2. **Il crollo del 25** (quanti nomi restano, quali si perdono) e **la ricostruzione del 26** (pool,
   `P_eff`, yield stimato vs ottenuto).
3. **Profilo vero riga per riga**: nome, concetto, conferme per parte, primi 5 titoli.
4. **La simulazione a 7 giorni**: tabella giorno per giorno (righe servite, nuove, collisioni).
5. Test, `git diff --stat`, artefatti nuovi (percorso, byte, sha256).
6. Rischi aperti e cosa non ha funzionato come previsto.
