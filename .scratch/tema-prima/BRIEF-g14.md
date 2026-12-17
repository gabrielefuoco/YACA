# Giro 14 — ticket 51: sinonimi delle keyword dal grafo gerarchico, misurati A/B

## Goal

Eseguire il ticket `.scratch/tema-prima/issues/51-sinonimi-delle-keyword-dal-grafo-gerarchico.md`:
espandere le keyword coi sinonimi del grafo gerarchico (`src/data/hierarchical_graph.json`),
**dietro un interruttore** (`KW_SINONIMI_ATTIVO`, default spento), e misurarlo A/B sul banco.

Leggi il ticket (contiene il perché, i dati già misurati, le due varianti V1/V2 e l'accettazione).
Il contesto del giro 13 sta in `C:/Users/gabri/AppData/Local/Temp/yaca-full/AGGIORNAMENTO-giro13.md`.

## Regole

- **Niente commit, push, deploy, SSH.** Solo working tree + test + misure.
- Env obbligatorio per ogni misura (le `YACA_*` sono no-op):
```bash
export YACA_TRANSIZIONE_PATH=services/graph/data/v46-transizione/pota100-lineare.npz
export YACA_VICINI_PATH=services/graph/data/v46-vicini100/vicini-top100.npz
export ASSI_CANONE_PATH=services/graph/data/assi-canone.npz
export KW_TFIDF_DIR=services/graph/data/kw-tfidf
```
- Python `py -3`. Determinismo totale.
- Baseline = `dump-g13b.json` (591 righe, Purity@12 100%, 0 violazioni indipendenti, copertura 41,2%,
  latenza 881 ms, profilo vero 4 film + 7 serie e 31/60 semi, suite 302 verdi + 1 rosso preesistente).
- **Flag spento = dump identico a `dump-g13b.json`** (prova del rollback).
- Non aggiustare un test all'esito; se un allentamento serve, dichiaralo coi numeri.
- Il tentativo può anche **fallire**: in quel caso riporta i numeri, lascia il flag spento e spiega
  perché (il tentativo è fatto).

## Report

`C:/Users/gabri/.herdr/slaves/reports/<run>.md`: artefatto costruito (copertura dei sinonimi,
esempi), file:riga toccati, numeri A/B (V1, V2, baseline: righe, Purity@12, violazioni
indipendenti, famiglie/nomi vietati/FALSE, copertura semi, latenza, suite, determinismo), il profilo
vero (righe e copertura, e se entrano Figli dell'IA / sitcom / HotD-Knight-Robin Hood /
NieR-Witch Hat), il campione di 30 titoli ammessi solo grazie ai sinonimi col verdetto,
le righe nuove e quelle perse, rischi aperti.
