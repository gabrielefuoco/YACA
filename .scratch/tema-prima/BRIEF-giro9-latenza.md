# Brief — ticket 37: latenza sotto 2,2 s senza perdere righe né purezza

## Goal

Chiudere il **ticket 37**: dal giro 8 il banco ha 691 righe, `Purity@12` 99,9%, 0 doppioni, ma la
latenza media per chiamata è 4.029 ms (era 1.801; budget di prodotto 2.500). Tornare **≤ 2.200 ms**
a parità di risultato.

## Dove

Repo `C:/Users/gabri/APP/YACA` (Windows, `bash`, **`py -3`**). Working tree **non committato** (giri
1–8). Leggi: `.scratch/tema-prima/issues/37-latenza-sotto-2-2-secondi.md` e il report del giro 8
(`~/.herdr/slaves/reports/6e085cbe-*.md`, §8 rischio 1, §1 ablation).

## Env (le `YACA_*` sono no-op)

```bash
export YACA_TRANSIZIONE_PATH=services/graph/data/v46-transizione/pota100-lineare.npz
export YACA_VICINI_PATH=services/graph/data/v46-vicini100/vicini-top100.npz
export ASSI_CANONE_PATH=services/graph/data/assi-canone.npz
export KW_TFIDF_DIR=services/graph/data/kw-tfidf
```

## Baseline (giro 8, dump `dump-g8e.json`)

691 righe, `Purity@12` 99,9% (min 66,7%), 0 coppie overlap@12>2, 0 righe da 1 seme, 0 nomi a 3 slot,
latenza media 4.029 ms (mediana da rimisurare a macchina scarica), suite 255 verdi + 1 rosso
preesistente (`services/graph/tests/test_interessi.py::test_premerge_saghe_senza_coesione_unisce_capitoli_separati`),
determinismo `dbfda66593d03908`.

## Regole

- **Nessuna regressione di risultato**: righe 691 ±2, Purity ≥99,9%, doppioni 0. Se un taglio costa
  righe, dillo e riporta il trade-off; non sceglierlo da solo.
- Ogni numero col comando accanto. Nessun test adeguato all'esito.
- **Nessun commit, push, deploy, SSH.**
- Determinismo invariato (due `PYTHONHASHSEED` → dump identico a meno di `ms`).
- Non toccare: grafo `W`, `engine.raccomanda_multi`, `U(r)`.

## Cosa riportare

1. La profilazione (prime 12 voci per cumtime/tottime su 3-4 chiamate) e la latenza mediana **a
   macchina scarica** (3 ripetizioni).
2. Cosa hai cambiato (file + funzioni) e il prima/dopo di latenza.
3. Ablazioni misurate (es. `BLUEPRINT_MAX`, doppio cancello, incrementalità).
4. Verifica del risultato: righe, Purity@12, doppioni, 1 seme, determinismo, suite.
5. Rischi aperti.
