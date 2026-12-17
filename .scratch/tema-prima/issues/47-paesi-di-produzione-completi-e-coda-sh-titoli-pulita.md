Status: open
Type: task

# 47 — G13-1: tutti i paesi di produzione nel sidecar, clausole paese, coda di `sh.titoli` senza FALSE

## Perché

Giro 12: 72,6% B / 3,0% S (20 sbagliate su 671). **7 sbagliate su 20 sono «Commedie britanniche»**
(più 1 *Poliziesco britannico*, 1 *Drammi francesi*) e la causa è nei dati: `tmdb-lingue.json` salva
**un solo paese** (`estrai-lingue-paesi.py::_paese()` → `production_countries[0]`), TMDB dà
`["GB","US"]` a molti film USA → `forbid_countries={"US"}` non può scattare. In più un bug: quando i
titoli tenuti sono un prefisso contiguo, `sh.titoli` non viene troncato (6 righe su 671 con FALSE
dopo la posizione 12; **P38 Animazione Pixar: 100 titoli serviti, 70 non-Pixar**).

## Cosa fare (`risp4.txt` §1.1, §1.2, §3.1, §3.2)

1. **`services/graph/upstream/estrai-lingue-paesi.py`**: `_paese()` → `_paesi_tutti()`, salvare
   **tutti** i paesi come lista: `chiave → [lingua, [paesi…]]` nello stesso `tmdb-lingue.json`.
   Ricostruire il sidecar (con le chiavi già presenti).
2. **Lettore retrocompatibile** (`normalizza_paesi_sidecar`: stringa `'GB'` o lista `['GB','US']`) e
   in `strutturali.py::costruisci_matrice_strutturale()` iterare su **tutti** i paesi del titolo
   (`for ct in cts: tmp_c.setdefault(ct, []).append(int(r))`).
   Semantica: `countries` = «almeno uno», `forbid_countries` = «nessuno» (se US è *tra* i paesi → no).
3. **Ricostruire `x-struct.npz`** (e il manifest) con il nuovo sidecar.
4. **Clausole paese** (`strutturali.py`, `CONCETTI_STRUTTURALI_V2`), come da `risp4.txt` §3.3:
   - `drammi_francesi`: `countries={"FR"}`, `forbid_countries={"US","CA"}`, `forbid_genres={16,27,28,35,80}`
   - `crime_britannico`: `forbid_genres={16,35,878,10765,14,27}`, `req_keywords_any={"detective","police","police investigation","murder investigation","scotland yard","crime investigation","inspector","serial killer"}`
   - `nordic_noir`: `forbid_countries={"US"}`, `forbid_genres={16,35,27}`
   - `commedie_britanniche`: `forbid_genres={16,27,53,80,9648}`
   - `horror_giapponese`: `forbid_countries={"US"}`, `forbid_keywords={"kaiju","giant monster","monster movie"}`
   - `thriller_coreani`, `kdrama_romantici`: `forbid_countries={"US"}`
   **Attenzione**: verifica su dati veri che le clausole non uccidano le righe **buone** (misura
   quante righe con quei nomi sopravvivono e quante sono sparite; se un concetto resta senza righe,
   dillo con i numeri invece di allentarlo di nascosto).
5. **`services/graph/interessi.py:7464`** — il troncamento: **non** tagliare a 12, **filtrare l'intera
   lista servita** (la coda serve allo scroll Stremio): i primi `L*` sono la testa verificata, il
   resto entra solo se `valuta_titolo(t) == 1` (TRUE); 0 FALSE in tutta `sh.titoli`
   (`risp4.txt` §3.2 `applica_filtro_testa_e_coda`).
6. **Gate automatico**: 0 FALSE sull'**intera** `sh.titoli` di tutte le righe del dump (non solo i
   primi 12), con test dedicato (il caso P38 Animazione Pixar: 0 non-Pixar fra i titoli serviti).

## Accettazione

- 0 titoli `US` in *Commedie britanniche*, *Poliziesco britannico*, *Drammi francesi*, *Nordic noir*,
  *Thriller spagnoli* (verifica indipendente sul dump, non solo con la funzione di produzione).
- **0 FALSE sull'intera `sh.titoli`** su tutte le righe del dump; `P38 Animazione Pixar` non serve
  più titoli non-Pixar.
- Le 7 «Commedie britanniche» sbagliate del giro 12 sparite o ripulite (≥6/9 delle sbagliate citate
  chiuse: 7 britanniche + Poliziesco P16 + Drammi P33).
- Le 28/29 sbagliate del giro 10 restano chiuse; nessun duplicato nuovo; determinismo ok; latenza
  ≤ 1.300 ms; suite verde (+1 rosso preesistente).
- Test nuovi: `test_paesi_lista_completa_forbid_countries`, `test_coda_sh_titoli_zero_false`,
  `test_commedie_britanniche_esclude_coproduzioni_usa`.

## File

`services/graph/upstream/estrai-lingue-paesi.py`, `services/graph/data/tmdb-lingue.json`,
`services/graph/data/x-struct.npz` + manifest, `services/graph/strutturali.py`,
`services/graph/interessi.py`, `services/graph/tests/`.
