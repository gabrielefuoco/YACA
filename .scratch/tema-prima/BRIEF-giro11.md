# Brief — giro 11: chiudere le 29 sbagliate, rimettere righe, far entrare i semi orfani

## Goal

Chiudere i ticket **42 → 43 → 44 → 45** (G11-1..4): portare il banco da **71,5% buone / 5,0%
sbagliate / 576 righe / copertura 37,5%** verso **78-83% buone, ≤2% sbagliate, 640-685 righe,
copertura ≥55%** (profilo vero ≥46/60), con latenza <1.300 ms.

## Fonti

- `C:/Users/gabri/AppData/Local/Temp/yaca-full/risp3.txt` (638 righe): l'audit voce per voce delle 29
  sbagliate con le clausole CNF, le regole globali G1/G2/G3, il fix di `assi.py`, la nuova `X_struct`
  tematica (`§4.2`) e `strato_riga` (`§4.3`). Leggila tutta.
- `C:/Users/gabri/AppData/Local/Temp/yaca-full/sbagliate-g10.md`: le **29 SBAGLIATE + 134 VAGHE**
  riga per riga (profilo | nome | motivo) — è il termine di confronto del gate G11-1.
- Il JSON con gli stessi verdetti: `.scratch/tema-prima/verdetti_g10.json`
  (`{"prof": {id: [B,V,S]}, "righe": [{profilo, nome, v, motivo}]}`).

## Dove

Repo `C:/Users/gabri/APP/YACA` (Windows, `bash`, **`py -3`**). Working tree **non committato**
(giri 1–10). Leggi anche i report del giro 10 (`~/.herdr/slaves/reports/0b4a6bff-*.md`) e del giro 9
latenza (`9ea870a6-*.md`).

## Env (le `YACA_*` sono no-op)

```bash
export YACA_TRANSIZIONE_PATH=services/graph/data/v46-transizione/pota100-lineare.npz
export YACA_VICINI_PATH=services/graph/data/v46-vicini100/vicini-top100.npz
export ASSI_CANONE_PATH=services/graph/data/assi-canone.npz
export KW_TFIDF_DIR=services/graph/data/kw-tfidf
```

## Baseline (giro 10, dump `dump-g10i.json`)

576 righe servite (573 nominate, 3 fallback), `Purity@12` 100%, 0 duplicati, 0 faccette temporali,
0 animazione fuori posto, copertura semi 37,5%, latenza 921 ms (3×40×2) / 1.984 ms nel dump,
profilo vero 10 righe (29/60 semi coperti), **cieco: 71,5% B / 23,4% V / 5,0% S**.

## Ordine e gate

```
42 (G1/G2/G3 + fix assi.py + clausole CNF 16 voci)  → G42: ≥23/29 sbagliate sparite o cambiate;
                                                            0 doc/stand-up in fiction; 0 horror in «leggeri»;
                                                            0 Autore contemporaneo/Classici d'autore/Halloween;
                                                            0 fallback su profili ≥15 semi
43 (solo Ghibli+Pixar, X_struct tematica 26, strato unico) → G43: 0 studi multi-genere; ≥12/26 concetti
                                                            con ≥3 righe; +55/85 righe; 0 broad nudi residui
44 (maschera animazione prima di L*; Q_high 0,64; pool thread) → G44: +25/40 righe sane; latenza <1.300 ms
45 (assorbimento orfani a 3 stadi, blindato)          → G45: profilo vero ≥46/60 semi, ≥5 righe film,
                                                            ≥3/4 loved recuperati, Scrubs→Medical drama,
                                                            Overlord in Isekai; banco copertura ≥55%
```

**Come si misura G42**: si genera il nuovo dump (tag `g11…`) e si confrontano le coppie
`(profilo, nome)` delle 29 sbagliate di `verdetti_g10.json` con le righe del nuovo dump: contare
quante **non ci sono più o sono cambiate di nome/contenuto** (per «contenuto cambiato»: primi 12
diversi). Script in `.scratch/tema-prima/`.

Se un gate non passa, **fermati lì** e scrivi il numero vero. Non allentare una verifica per far
passare un numero. Se un artefatto non passa la sua validazione, si spegne.

## Regole

- Ogni numero con il comando accanto. Nessun test adeguato all'esito.
- **Nessun commit, push, deploy, SSH.** Nessuna tornata in cieco (la lancia il master, con verdetti
  riga per riga).
- Determinismo: due `PYTHONHASHSEED` → dump identico; rotazione pura.
- Non toccare: grafo `W`, `engine.raccomanda_multi`, `U(r)`.
- Test suite: `py -3 -m pytest services/graph/tests -q` → oggi 268 verdi + 1 rosso preesistente
  (`test_premerge_saghe_senza_coesione_unisce_capitoli_separati`); c'è anche
  `tests/test_graph_pipeline.py::test_i_metadati_riproducono_i_numeri_noti` (preesistente, in `tests/`).

## Cosa riportare

1. Per ogni ticket: cosa hai cambiato, numeri prima/dopo, gate raggiunto o no.
2. **G42**: la tabella delle 29 (profilo, nome) con esito sparita/cambiata/invariata; l'elenco delle
   clausole CNF effettivamente applicate voce per voce; il fix di `assi.py` con il test.
3. **G43**: l'elenco dei 26 concetti di `X_struct` con righe generate; quali studi sono rimasti.
4. **G44**: righe recuperate, latenza prima/dopo (3×40×2).
5. **G45**: profilo vero riga per riga (nome, conferme, primi 6 titoli), copertura semi, l'elenco dei
   recuperati (Overlord, Ranma, Scrubs, Chien 51, NieR, Robin Hood, Oppenheimer…) e di chi resta fuori.
6. Test, `git diff --stat`, artefatti nuovi (percorso, byte, sha256). Rischi aperti.
