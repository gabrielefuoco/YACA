# Brief — giro 7: dal 48% verso il 70% (TitleCoer, finestra 12, broad/specific, latenza)

## Goal

Chiudere i ticket **28 → 29 → 30**: pulire il rumore che resta nei dati che già abbiamo (tag
incidentali, code oltre il 5°, decenni sbagliati, doppioni, nomi-categoria), riportare la latenza sotto
2,2 s e far vivere la rotazione dalla parte del client. Nessun segnale nuovo: lo dice anche la
consulenza — il 70% si fa con gli artefatti che abbiamo.

## La fonte del disegno

`C:/Users/gabri/AppData/Local/Temp/yaca-handoff/risp3.txt` (817 righe, con **codice pronto** per
`TitleCoer`, il guardrail di genere, il filtro hard sulla finestra 12, la dedup su finestra 12, il
grafo di conflitto e la funzione di specificità `broad`/`specific`). Leggila tutta prima di scrivere
codice.

## Dove

Repo `C:/Users/gabri/APP/YACA` (Windows, `bash`, **`py -3`**). Working tree **non committato**: sei
giri sopra. Costruisci sopra.

Leggi: i ticket `28`, `29`, `30`; il report del giro 6 (`~/.herdr/slaves/reports/4007de3a-*.md`, §3 i
difetti dei valutatori, §4 i limiti aperti); `map.md`.

## Env (le `YACA_*` sono no-op)

```bash
export YACA_TRANSIZIONE_PATH=services/graph/data/v46-transizione/pota100-lineare.npz
export YACA_VICINI_PATH=services/graph/data/v46-vicini100/vicini-top100.npz
export ASSI_CANONE_PATH=services/graph/data/assi-canone.npz
export KW_TFIDF_DIR=services/graph/data/kw-tfidf
```

## Baseline (giro 6, misurata)

| metrica | valore |
|---|---|
| banco: righe servite · con nome | 773 · 723 |
| cieco (pool, 5 valutatori): BUONE / VAGHE / SBAGLIATE | **48,0 / 33,5 / 18,5** |
| conferme: ≥4/5 · 5/5 | 100% · 70,7% |
| pool per profilo (mediana) · `P_eff` | 19 · 18,4 (per medium 9,8) |
| copertura dei semi | 56,4% |
| mini-righe · ripescaggi · righe-frase | 0 · 0 · 1 |
| **latenza** | **3.040 ms** (budget 2.500) |
| freschezza 7 giorni | 32% (0 collisioni) |
| profilo vero | 14 righe, tutte con un nome |

## Ordine e gate

```
28 (artefatti offline: TitleCoer + conflitto + broad/specific)  → G28: hold-out ≥70% rimossi, <10% persi
29 (runtime: finestra 12, decenni, PPR padre, dedup 12, broad non nudo, latenza) → G29
30 (superficie: /scaffali board+pool, assigned, documento del protocollo doppio) → G30
```

**G28 (bloccante)**: l'hold-out di `TitleCoer` su 200 coppie etichettate a mano deve dare **≥ 70%** di
incidentali rimossi e **< 10%** di vere perse. Se non passa, si aggiusta la soglia e si riporta il
numero: non si entra nel 29 con un artefatto non validato.

**G29**: `Purity@12` media **≥ 92%** (min ≥ 75%), 0 titoli FALSE espliciti nei primi 12, 0 errori di
decennio, 0 doppioni (`overlap@12 > 2`), **latenza media ≤ 2.200 ms**, pool mediano per profilo **≥ 18**,
`P_eff` per profilo ≥ 15, 0 righe <4/5, 0 righe-frase.

**G30**: `/scaffali` con `board_giorno` restituisce `scaffali` + `pool`; due date diverse → ogni
`catalog_id` dei due giorni risolvibile (test JS o dichiarazione se manca la toolchain).

Se un gate non passa, **fermati lì** e scrivi il numero vero. Non allentare una verifica per far
passare un numero.

## Punti in cui ci discostiamo dalla consulenza

1. **Il protocollo di misura non è «comparabile 1:1»**: il pool ha 19 righe, la board 6+6. Il giro 7
   giudica **entrambi** nello stesso passaggio (prima le 12 servite, poi le rimanenti del pool). Il
   KPI di confronto con g1-g6 resta il **pool**; la board è il numero di prodotto.
2. **Le viste dichiarate non esistono** (decisione del proprietario, già presa): se il pool è corto,
   la board è corta.
3. **La latenza**: prima di spegnere le colonne del Correlation Clustering verifica che le saghe
   grandi (collezione ≥ 6) sopravvivano; non perdere la regola saga (ticket 14).

## Regole

- Ogni numero con il comando accanto. Nessun test adeguato all'esito.
- **Nessun commit, push, deploy, SSH.** La tornata in cieco la lancia il master.
- Determinismo: due run con `PYTHONHASHSEED` diversi → dump identico.
- Test: oggi 249 verdi / 2 rossi preesistenti
  (`tests/test_graph_pipeline.py::test_i_metadati_riproducono_i_numeri_noti`,
  `services/graph/tests/test_interessi.py::test_premerge_saghe_senza_coesione_unisce_capitoli_separati`)
  / 5 saltati.

## Cosa riportare

1. Per ogni ticket: cosa hai cambiato (file + funzioni), numeri prima/dopo contro l'accettazione,
   gate raggiunto o no.
2. **G28**: i numeri dell'hold-out (incidentali rimossi / vere perse), e la procedura con cui le 200
   coppie sono state etichettate (se a mano: chi, con quale criterio).
3. **G29**: `Purity@12`, errori di decennio, doppioni, latenza (media e p95), pool e `P_eff` prima/dopo;
   il **profilo vero riga per riga** (nome, concetto, conferme per parte, primi 6 titoli).
4. **G30**: cosa risponde `/scaffali`, il test end-to-end, e il documento del protocollo doppio.
5. Test, `git diff --stat`, artefatti nuovi (percorso, byte, sha256).
6. Rischi aperti e cosa non ha funzionato come previsto.
