# Verifica indipendente del ticket 46 (fatto da uno slave agy)

## Goal

Verificare, senza fidarsi, che il ticket 46 sia stato eseguito **davvero** e che il risultato
**migliori** rispetto al giro 11 (dove la tornata in cieco era crollata a 63,5% B / 10,4% S per colpa
dei concetti `X_struct`), senza trucchi e senza rompere il resto.

## Cosa è stato chiesto (ticket 46)

Leggi `.scratch/tema-prima/issues/46-clausole-dei-concetti-strutturali-verificate-in-testa.md`.
In sintesi: (a) `anime_sportivi` doveva avere `anime=True`; (b) la conferma del nome deve verificare
**tutte** le clausole del concetto strutturale (`anime`, `countries`, `forbid_countries`,
`languages`, `forbid_languages`, `req_genres_any`, `forbid_genres`, `req_keywords_any`,
`forbid_keywords`); (c) niente allentamenti; (d) ≥30 delle 37 righe sbagliate dei concetti citati
sparite o cambiate; (e) il resto del giro 11 resta (28/29 sbagliate del giro 10 chiuse).

## Il report di chi ha eseguito

`C:/Users/gabri/.herdr/slaves/reports/0041319f-53c3-4b1d-a365-c8ef2fdc22f6.md` (dichiara: 671 righe,
Purity@12 100%, 37/37 sbagliate citate sparite/cambiate, latenza 1.202 ms, suite 281 verdi + 1 rosso
preesistente, determinismo ok). **Da verificare, non da credere.**

## Env (le `YACA_*` sono no-op)

```bash
export YACA_TRANSIZIONE_PATH=services/graph/data/v46-transizione/pota100-lineare.npz
export YACA_VICINI_PATH=services/graph/data/v46-vicini100/vicini-top100.npz
export ASSI_CANONE_PATH=services/graph/data/assi-canone.npz
export KW_TFIDF_DIR=services/graph/data/kw-tfidf
```

## Cosa verificare

1. **Il codice**: `git diff` dei file toccati (`strutturali.py`, `tassonomia.py`, `interessi.py`,
   `clausole_g11.py`, `audit.py`, `test_tema_prima_giro11.py`). In particolare:
   - `anime=True` su `anime_sportivi`, e `anime`/`countries`/`languages`/`forbid_*` verificate su
     **ogni titolo della testa** in `prova_del_nome` / `_struttura_del_titolo` / `conferme_del_nome`;
   - **nessun allentamento**: soglie (`RIGA_TESTA_MIN`, `L*`, `RIGA_LEN_MIN`, lift) invariate;
     nessuna voce spenta in blocco oltre a quelle dichiarate (*Capodanno*, *Islam*, *Cristianesimo*,
     *Dei*, *Josei*…): verifica che la lista delle voci disattivate sia motivata e non nasconda
     righe buone (quante righe **buone** del giro 10/11 sono state uccise da queste disattivazioni?);
   - `_proietta_su_concetto`: il cambiamento (`propagati=()` per i concetti strutturali) è corretto
     o è un modo per far passare più righe? Misura l'effetto da solo (ablation).
2. **Le misure**: rigenera il banco con un tag tuo (`py -3 .scratch/tema-prima/misura.py --tag ver46`),
   poi `audit.py --dump dump-ver46.json`, `gate_g42.py`, `gate_g43.py`. Confronta con
   `dump-g11h.json` (giro 11: 596 righe) e `dump-g10i.json` (giro 10: 576 righe).
3. **La verifica delle 37**: ricontrolla tu (con `verdetti_g11.json` + `verdetti_g10.json`) quante
   delle sbagliate citate spariscono o cambiano, e **quante sbagliate NUOVE** sono comparse nel dump
   (per esempio: nomi nuovi mai visti prima, con Purity 100% ma dubbi — guarda i nomi dei concetti
   strutturali nuovi).
4. **Il colpo di scena possibile**: verifica che le righe nominate con concetti strutturali
   (*Commedie britanniche*, *Drammi francesi*, *Anime sportivi*, *Thriller spagnoli*…) ora contengano
   titoli conformi **davvero** (campiona 3 righe per concetto e guarda i primi 5 titoli).
5. **Test e determinismo**: `py -3 -m pytest services/graph/tests -q` (attendi 281 verdi + 1 rosso
   preesistente `test_premerge_saghe_senza_coesione_unisce_capitoli_separati`); due `PYTHONHASHSEED`
   → dump identico (a meno di `ms`).

## Cosa riportare

- **Verdetto secco**: il ticket 46 è eseguito davvero e il risultato **migliora** il giro 11? Sì/no,
  con i numeri (righe, Purity, sbagliate citate chiuse, sbagliate nuove, righe buone perse).
- I finding: cose sbagliate, trucchi, o effetti collaterali con file:riga.
- Rischi aperti. **Nessuna modifica al codice**: solo verifica; script tuoi in
  `.scratch/tema-prima/ver46/`. Nessun commit/deploy.
