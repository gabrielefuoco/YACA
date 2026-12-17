# Brief — giro 8: predicato a firma, broad specializzati, canale strutturale, lunghezza ottima

## Goal

Chiudere i ticket **31 → 32 → 33 → 34 → 35 → 36**: rendere la verifica del nome una **firma** e non un
sacco di keyword, convertire le 200 righe VAGHE in righe specifiche, allargare il pool senza perdere
purezza. Bersaglio: **BUONE ≥ 68-70% sul pool, SBAGLIATE ≤ 6%**, righe da 630 a **685-760**, pool
**14-18 righe/profilo** (7-9 per medium).

## La fonte del disegno

`C:/Users/gabri/AppData/Local/Temp/yaca-full/risp.txt` (877 righe, con codice pronto per: predicato
CNF + Width Index §4.1, lunghezza ottima §4.2, dedup con Exclusive Peeling §4.3).
**ATTENZIONE — verificato da me**: l'autore **non ha potuto leggere** `interessi.py`, `tassonomia.py`,
`etichette_kw.py`, `servizio.py` (errore cp1252 nel digest), quindi il suo codice è scritto **contro i
contratti** e **non** contro i nostri simboli. Va adattato: verifica ogni nome di funzione/parametro
prima di usarlo.

## Double check che ho fatto io (usalo, non rifarlo)

- **Parametri corretti nel handoff** (errore mio): `FINESTRA_12_MIN_TRUE = 8` (non 10),
  `FINESTRA_12_MAX_IGNOTI = 4`, `RIGA_LEN_MIN = 8`, `BLUEPRINT_MAX = 32` (non 64), `MASSA_PPR_MIN = 0.08`,
  `CONFLITTO_MIN_SET = 10`, `SELEZIONE_LAMBDA_Q = 0.35`, `SELEZIONE_TAU_STOP = 0.04`,
  `POOL_MAX_CONDIVISI_TESTA5 = 1`, `POOL_MAX_CONDIVISI_12 = 2`, `RIGA_TESTA_N = 5`, `RIGA_TESTA_MIN = 4`.
- **`POOL_MAX_CONDIVISI_12` esiste ed È usato** in `costruisci_pool` (`interessi.py:1089-1135`): quindi
  le 5 coppie con 8/12 titoli uguali hanno **un'altra causa**. Da diagnosticare prima di riscrivere
  (ipotesi: il dedup gira prima del filtro finestra 12 / della diversificazione, oppure `RBO@20` è
  cieco alle posizioni 4-12, oppure un ramo non passa da `costruisci_pool`).
- **`metadati-canone.npz` non ha i generi** (solo `generi_sha`), ma `.cache/tmdb/{movies,tv}.parquet`
  ha la colonna **`genres`** (e `production_companies`, `spoken_languages`, `production_countries`):
  `GENRE_MASK` è fattibile.
- **`utilita` del pool = `confidenza`** (`interessi.py:810`): confermato che non premia la specificità.
- Esistono: `src/pool/impressioni.js` (decadimento `0.85**giorni` + `alphaDelGiorno`), i preset
  `src/catalog/presets/{mondo,genere}.js`.

## Dove

Repo `C:/Users/gabri/APP/YACA` (Windows, `bash`, **`py -3`**). Working tree **non committato**: sette
giri sopra. Leggi: i ticket `31`-`36`, il report del giro 7
(`~/.herdr/slaves/reports/1867bca8-*.md`, §3 i difetti dei valutatori, §6 i rischi), `map.md`.

## Env (le `YACA_*` sono no-op)

```bash
export YACA_TRANSIZIONE_PATH=services/graph/data/v46-transizione/pota100-lineare.npz
export YACA_VICINI_PATH=services/graph/data/v46-vicini100/vicini-top100.npz
export ASSI_CANONE_PATH=services/graph/data/assi-canone.npz
export KW_TFIDF_DIR=services/graph/data/kw-tfidf
```

## Baseline (giro 7, misurata)

| metrica | valore |
|---|---|
| banco: righe servite · con nome | 630 · 630 |
| cieco (pool, 5 valutatori): BUONE / VAGHE / SBAGLIATE | **53,8 / 31,7 / 14,4** |
| `Purity@12` · conferme ≥4/5 · 5/5 | 100% · 100% · 100% |
| pool/profilo (mediana) · `P_eff` | 14,5 · 14,4 |
| pool/medium (mediana) | 8 |
| copertura dei semi | 42,9% |
| latenza | 1.801 ms |
| freschezza 7 giorni | 28,8% (0 collisioni) |
| profilo vero | 11 righe (5 film + 6 serie) |
| suite | 258 verdi / 2 rossi preesistenti / 5 saltati |

## Ordine e gate

```
31 (CNF + GENRE_MASK + Width Index)  → G31: 3 casi citati chiusi; perdita buone <10; SBAGLIATE −3,5+
32 (broad su tema + specializzazione + max 2 slot + Q) → G32: VAGHE ≤22%, righe non in calo
33 (canale strutturale allargato)     → G33: pool +1,0 riga/profilo
34 (lunghezza ottima L*)              → G34: ≥660 righe, SBAGLIATE +≤0,5
35 (dedup finale + peeling + ≥2 semi) → G35: 0 coppie >2/12, P_eff/pool ≥0.92
36 (Profile Lift)                     → G36: Jaccard inter-profilo −0,15, purezza intatta
```

Se un gate non passa, **fermati lì** e scrivi il numero vero. Non allentare una verifica per far
passare un numero. **Non** applicare un artefatto che non ha passato la sua validazione (lezione di
TitleCoer).

## Regole

- Ogni numero con il comando accanto. Nessun test adeguato all'esito.
- **Nessun commit, push, deploy, SSH.** La tornata in cieco la lancia il master.
- Determinismo: due run con `PYTHONHASHSEED` diversi → dump identico; rotazione pura di (profilo, data, pool).
- Non toccare: grafo `W`, `engine.raccomanda_multi`, `U(r)`.

## Cosa riportare

1. Per ogni ticket: cosa hai cambiato, numeri prima/dopo, gate raggiunto o no.
2. **La diagnosi delle 5 coppie duplicate** (prima di riscrivere il dedup): perché passano con
   `POOL_MAX_CONDIVISI_12 = 2`.
3. **Le voci convertite a predicato a firma**: elenco con Width Index; i 3 casi citati prima/dopo.
4. **Le specializzazioni `Broad × Genere/Tono`**: quali sono entrate e con quanti semi/titoli.
5. **Le voci strutturali nuove**: copertura, righe generate, verdetto sul campione cieco.
6. **Profilo vero riga per riga** (nome, conferme, primi 6 titoli) e pool.
7. Test, `git diff --stat`, artefatti nuovi (percorso, byte, sha256).
8. Rischi aperti e cosa non ha funzionato come previsto.
