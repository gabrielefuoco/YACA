# Giro 13, blocco B — ticket 49 e 50 (`min_semi` adattivo + stesso medium; G45 corretto)

## Goal

Eseguire **in quest'ordine** i ticket in `.scratch/tema-prima/issues/`:
1. `49-min-semi-adattivo-e-stesso-medium.md`
2. `50-g45-corretto-medical-drama-nuovi-concetti-stadio-a-struttura.md`

Leggi i ticket e **`C:/Users/gabri/AppData/Local/Temp/yaca-full/risp4.txt`** (§1.4, §1.5, §3.3
`genera_blueprint_strutturali_g13`, §3.4 `assorbi_orfani_con_struttura`): c'è il codice pronto,
adattalo al repo (il senior non vede alcuni file e scrive contro contratti).

## Contesto: il blocco A (ticket 47+48) è già nel working tree

Stato attuale = `dump-g13a.json`: **619 righe**, Purity@12 100%, 0 violazioni indipendenti, 0 FALSE su
19.290 titoli serviti, latenza media 1.107,6 ms, suite 295 passed + 1 rosso preesistente
(`test_interessi.py::test_premerge_saghe_senza_coesione_unisce_capitoli_separati`).
P1: nota che `test_la_x_struct_tematica_ha_i_26_concetti` fisserà 26 → aggiornalo a 28 col ticket 50.
Copertura semi 39,3% (da 44,0%), nomi vietati 0, famiglie 0 oltre il tetto.

## Regole

- **Niente commit, push, deploy, SSH.** Solo working tree + test + misure.
- Env obbligatorio per ogni misura (le `YACA_*` sono no-op):
```bash
export YACA_TRANSIZIONE_PATH=services/graph/data/v46-transizione/pota100-lineare.npz
export YACA_VICINI_PATH=services/graph/data/v46-vicini100/vicini-top100.npz
export ASSI_CANONE_PATH=services/graph/data/assi-canone.npz
export KW_TFIDF_DIR=services/graph/data/kw-tfidf
```
- Python `py -3`.
- Misura col tag nuovo: `misura.py --tag g13b` → `dump-g13b.json`; poi `audit.py`,
  `gate_g42.py`, `gate_g43.py`, `gate_g13.py` (deve restare a 0 su US/BL/nomi vietati/famiglie/FALSE),
  e `reale_vero.py --json reale-g13b.json` sul profilo vero `REOZrGNRr3`.
- Confronto: `dump-g13a.json` (prima) e i verdetti in `verdetti_g12.json` (per sapere quali righe
  erano buone/vaghe/sbagliate nel giro 12).
- Non aggiustare un test all'esito; se un allentamento serve, dillo nel report con i numeri.
- Ricostruisci `x-struct.npz` + manifest col ticket 50 e verifica che `test_la_matrice_strutturale_e_riproducibile` passi.

## Accettazione (in sintesi; il dettaglio è nei ticket)

- 49: P01-08 migliora (nel cieco ≥70% B o +8 pt); righe totali **non sotto 600**; copertura semi ±1 pt;
  `test_min_semi_adattivo_per_bacino`, `test_blueprint_non_acceso_da_semi_altro_medium`,
  `test_singolo_loved_solo_su_concetti_stretti`.
- 50: profilo vero *Scrubs* → **Medical drama**, *Overlord* in *Isekai*, copertura **≥40/60**, **≥5
  righe film**, 0 FALSE nei primi 12; banco: copertura ≥52%, righe ≥600, i gate del 47/48 restano
  verdi; `test_medical_drama_allargato_prende_scrubs`,
  `test_stadio_a_assorbe_struttura_ok_con_vicini`, `test_stadio_a_rifiuta_violazione_structural`,
  `test_scifi_avventura_e_intelligenza_artificiale`.
- Determinismo (2 `PYTHONHASHSEED` → dump identico), latenza ≤1.300 ms, suite verde (+1 rosso
  preesistente).

## Report

`C:/Users/gabri/.herdr/slaves/reports/<run>.md`: file:riga toccati, numeri prima/dopo (righe,
copertura semi, violazioni, nome-vietato/famiglie/FALSE, latenza, suite, determinismo), righe buone
g12 perse con la causa, test nuovi, rischi aperti, e qualunque scostamento dal ticket.
