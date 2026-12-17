# Brief — giro 10: chiudere le falle del nome, un nome per profilo, blueprint strutturali, semi orfani

## Goal

Chiudere i ticket **38 → 39 → 40 → 41** (le quattro mosse G10-1..4 del senior): portare il banco da
**66,1% buone / 7,1% sbagliate / copertura 47,8%** verso **74-78% buone, ≤2,5% sbagliate, copertura
≥60%** (profilo vero ≥77%), restando sotto i 1.800 ms.

## La fonte del disegno

`C:/Users/gabri/AppData/Local/Temp/yaca-full/risp2.txt` (873 righe, con codice per: `X_struct` e
blueprint strutturali §4.1, il recupero orfani a 3 stadi §4.2, il gate nomi §4.3).
**ATTENZIONE**: anche stavolta l'autore **non ha potuto leggere** `interessi.py`, `tassonomia.py`,
`etichette_kw.py`, `parametri.py`, `servizio.py` (errore cp1252). Il suo codice è scritto contro
interfacce/contratti e **non** contro i nostri simboli: adattalo, verifica ogni nome prima di usarlo.

## Dove

Repo `C:/Users/gabri/APP/YACA` (Windows, `bash`, **`py -3`**). Working tree **non committato**:
giri 1–8 + giro 9 (latenza). Leggi: i ticket `38`-`41`, il report del giro 8
(`~/.herdr/slaves/reports/6e085cbe-*.md`), il report del giro 9 latenza
(`~/.herdr/slaves/reports/9ea870a6-*.md`), `AGGIORNAMENTO-giro9.md`.

## Env (le `YACA_*` sono no-op)

```bash
export YACA_TRANSIZIONE_PATH=services/graph/data/v46-transizione/pota100-lineare.npz
export YACA_VICINI_PATH=services/graph/data/v46-vicini100/vicini-top100.npz
export ASSI_CANONE_PATH=services/graph/data/assi-canone.npz
export KW_TFIDF_DIR=services/graph/data/kw-tfidf
```

## Baseline (giro 9, working tree attuale — attenzione: 688, non 691)

| metrica | valore |
|---|---|
| banco: righe servite | **688** (il dump `g8e` della tornata in cieco ne aveva 691: 3 in più, voci strutturali poi rimosse) |
| latenza | **1.208 ms** (mediana delle medie, 3 passate × 40 × 2) |
| `Purity@12` | 99,9% (min 66,7%) |
| conferme 5/5 | 100% |
| coppie overlap@12 > 2 | 0 |
| copertura semi (banco) | 47,8% |
| profilo vero | 13 righe generate (3 film + 10 serie); pool 8 serie (2 escluse da `RIGA_SEMI_MIN`), semi coperti **34/60** |
| cieco (giro 8, 691 righe) | **66,1 / 26,8 / 7,1** |

## Ordine e gate

```
38 (coerenza finale: ri-verifica CNF, guardia Animazione, no faccette temporali, UNKNOWN)
    → G38: 0 genre16 in righe live-action; 0 faccette temporali; 0 UNKNOWN nei 5; Purity ≥99%;
           [cieco: SBAGLIATE ≤2,5% — non lo misuri tu]
39 (gate un nome/famiglia per profilo, cross-medium; largo_nudo in nomina_cluster_calibrato)
    → G39: 0 nome duplicato per profilo (film+serie); 0 famiglia >2; 0 broad nudi dal ramo tassonomia
40 (X_struct + blueprint strutturali + ripristino delle 8 voci M3)
    → G40: ≥12 voci su 20 con ≥3 righe; +40 righe; Purity@12 ≥98%; ≥85% buone sul campione cieco
           delle sole righe strutturali; latenza ≤1.800 ms
41 (assorbimento orfani a 3 stadi)
    → G41: profilo vero copertura 34/60 → ≥46/60; ≥5 righe film; ≥3/4 loved recuperati;
           banco copertura ≥60%; Stadio C ≤3% sbagliate nel cieco (se no, lift min 10 o Stadio C off)
```

Se un gate non passa, **fermati lì** e scrivi il numero vero. Non allentare una verifica per far
passare un numero. Se un artefatto non passa la sua validazione, si spegne (lezione di TitleCoer).

## Regole

- Ogni numero con il comando accanto. Nessun test adeguato all'esito.
- **Nessun commit, push, deploy, SSH.** Nessuna tornata in cieco (la lancia il master; da questo
  giro con **verdetti riga per riga**).
- Determinismo: due `PYTHONHASHSEED` → dump identico; rotazione pura.
- Non toccare: grafo `W`, `engine.raccomanda_multi`, `U(r)`.

## Cosa riportare

1. Per ogni ticket: cosa hai cambiato, numeri prima/dopo, gate raggiunto o no.
2. **L'audit delle voci recidive** (38.5): quali clausole hai stretto e l'effetto su righe/Purity.
3. **Il ripristino delle voci strutturali** e la matrice `X_struct` (byte, sha256, tempi).
4. **Profilo vero riga per riga** (nome, conferme, primi 6 titoli) e **copertura semi** con
   l'elenco di chi resta fuori.
5. **La latenza** (mediana su 3 × 40 × 2).
6. Test, `git diff --stat`, artefatti nuovi.
7. Rischi aperti.
