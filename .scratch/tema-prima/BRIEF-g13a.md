# Giro 13, blocco A — ticket 47 e 48 (paesi di produzione, coda sh.titoli, clausole strette, sync ramo tema, famiglie)

## Goal

Eseguire **in quest'ordine** i ticket in `.scratch/tema-prima/issues/`:
1. `47-paesi-di-produzione-completi-e-coda-sh-titoli-pulita.md`
2. `48-clausole-strette-e-sync-ramo-tema-e-famiglie.md`

Leggi i ticket e **`C:/Users/gabri/AppData/Local/Temp/yaca-full/risp4.txt`** (§1.1, §1.2, §1.3, §3.1,
§3.2, §3.3: c'è il codice pronto; adattalo al repo — il senior non vede alcuni file e il suo codice è
scritto contro contratti).

## Regole

- **Niente commit, push, deploy, SSH.** Solo modifiche nel working tree + test + misure.
- Env obbligatorio per ogni misura (le `YACA_*` sono no-op):
```bash
export YACA_TRANSIZIONE_PATH=services/graph/data/v46-transizione/pota100-lineare.npz
export YACA_VICINI_PATH=services/graph/data/v46-vicini100/vicini-top100.npz
export ASSI_CANONE_PATH=services/graph/data/assi-canone.npz
export KW_TFIDF_DIR=services/graph/data/kw-tfidf
```
- Python: `py -3`.
- **Misura sempre prima/dopo con gli stessi strumenti** (tag nuovo per il dopo):
  `py -3 .scratch/tema-prima/misura.py --tag g13a` (~10 min: scrive `dump-g13a.json` + metriche),
  poi `py -3 .scratch/tema-prima/audit.py --dump .scratch/tema-prima/dump-g13a.json`,
  `py -3 .scratch/tema-prima/gate_g42.py --dump .scratch/tema-prima/dump-g13a.json` (o come si chiama
  l'argomento: guarda `--help`), e per il profilo reale `py -3 .scratch/tema-prima/reale_vero.py`.
- Confronto: `dump-ver46.json` (giro 12: 671 righe, 72,6% B / 3,0% S; verdetti in
  `verdetti_g12.json`), `dump-g11h.json`, `dump-g10i.json`.
- Non aggiustare un test all'esito; se un allentamento è necessario, scrivilo nel report.
- Ricostruzioni artefatti: `estrai-lingue-paesi.py` (paesi), `costruisci-x-struct.py` (x-struct).
- Verifica le clausole con un controllo **indipendente** dal codice di produzione (metadati grezzi:
  `GENRE_MASK`, parquet `.cache/tmdb`, `tmdb-lingue.json`, ANIME): 0 titoli US nei concetti
  britannici/francesi/spagnoli/nordici; 0 non-asiatici in Boys' Love; 0 FALSE su tutta `sh.titoli`.

## Accettazione dei due ticket (in sintesi; il dettaglio è nei ticket)

- 47: 0 titoli US in *Commedie britanniche*, *Poliziesco britannico*, *Drammi francesi*, *Nordic
  noir*, *Thriller spagnoli*; 0 FALSE sull'**intera** `sh.titoli` di tutte le righe; ≥6/9 delle
  sbagliate citate (7 britanniche + Poliziesco P16 + Drammi P33) chiuse; latenza ≤1.300 ms.
- 48: 0 non-asiatici in BL; 0 righe *Anime · Dal manga*, *Shōnen · leggeri*, *Nazismo*; 0 duplicati
  nelle famiglie; ≥11 delle 13 sbagliate singole sparite/ripulite; elenca le righe **buone** del giro
  12 sparite con il verdetto.
- Le 28/29 sbagliate del giro 10 restano chiuse; determinismo (2 `PYTHONHASHSEED` → dump identico);
  suite `py -3 -m pytest services/graph/tests -q` (attesa: verdi + 1 rosso preesistente
  `test_premerge_saghe_senza_coesione_unisce_capitoli_separati`).

## Report

`C:/Users/gabri/.herdr/slaves/reports/<run>.md` con: cosa hai toccato (file:riga), i numeri
prima/dopo (righe, Purity@12, violazioni indipendenti, famiglie/duplicati, righe buone perse,
latenza, suite, determinismo), i test nuovi, i rischi aperti. Se qualcosa non torna con il ticket,
dillo e spiega.
