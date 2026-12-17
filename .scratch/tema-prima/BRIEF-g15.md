# Giro 15 — ticket 52: sinonimi SOLO per i semi orfani (loved/liked/watched), righe e gate invariati

## Goal

Eseguire `.scratch/tema-prima/issues/52-sinonimi-solo-per-i-semi-orfani.md`: usare i sinonimi delle
keyword (`espandi_sinonimi`, artefatto `services/graph/data/kw-sinonimi.json` del ticket 51) **solo
per gli orfani** (Stadio A/B/C), lasciando righe, nomi e gate **esatti** come in `dump-g13b.json`.
Chiudi anche il bug preesistente di `sh.anime` stantio (§3 del ticket).

Contesto: leggi il ticket 52, e per il perché il ticket 51 è fallito (V1/V2) guarda
`C:/Users/gabri/.herdr/slaves/reports/e8b5fa22-71c1-4eb2-8e93-666a4cf35eb1.md` (§0-§6).
I 29 semi fuori del profilo vero sono in
`C:/Users/gabri/AppData/Local/Temp/yaca-full/AGGIORNAMENTO-giro13.md` §2.

## Regole

- Niente commit, push, deploy, SSH. Solo working tree + test + misure.
- Env obbligatorio per ogni misura (le `YACA_*` sono no-op):
```bash
export YACA_TRANSIZIONE_PATH=services/graph/data/v46-transizione/pota100-lineare.npz
export YACA_VICINI_PATH=services/graph/data/v46-vicini100/vicini-top100.npz
export ASSI_CANONE_PATH=services/graph/data/assi-canone.npz
export KW_TFIDF_DIR=services/graph/data/kw-tfidf
```
- `py -3`, determinismo totale.
- Baseline `dump-g13b.json`: 591 righe, Purity@12 100%, 0 violazioni indipendenti, 0 FALSE su
  18.848 titoli serviti, copertura 41,2%, profilo vero 4 film + 7 serie e 31/60 semi, suite
  306 passed + 1 rosso preesistente (`test_premerge_saghe...`) + 5 skipped.
- Flag spento = dump **identico** a `dump-g13b.json`.
- Non aggiustare un test all'esito; se il saldo è nullo o negativo, dillo e lascia il flag spento.

## Report

`C:/Users/gabri/.herdr/slaves/reports/<run>.md`: file:riga toccati, numeri spento/acceso (righe,
Purity@12, violazioni indipendenti, FALSE, famiglie/nomi vietati, copertura semi, latenza, suite,
determinismo), le righe nuove/cambiate con la causa, **quali dei 29 semi fuori entrano e con quale
sinonimo**, il fix di `sh.anime` con il test, rischi aperti.
