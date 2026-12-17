Status: open
Type: task
Blocked-by: 25

# 26 — Generazione per concetto: PPR proiettata, faccette, yield estimator

## Perché (misurato)

Il tetto di 9 righe sul profilo vero non è il budget: con `n = 48` e pavimento 0 restano **9**. È che
**il correlation clustering è una partizione disgiunta**: un seme alimenta un solo cluster, e 62 semi
producono 6-9 cluster. Per moltiplicare le righe bisogna **smettere di partizionare i semi** e
proiettare i semi sui concetti: lo stesso seme può alimentare due concetti ortogonali, e la PPR
proiettata garantisce che le due righe escano disgiunte.

Imbuto reale (profilo vero): film 21 semi → 16 concetti in ≥2 semi → **8** con lift ≥5 → 4 righe;
serie 39 semi → 40 → **31** con lift ≥5 → 5 righe. C'è un fattore 4-6 fra candidati e righe servite.

## Cosa fare

1. **Blueprint per concetto**: per ogni concetto (mappa + tassonomia + regista/studio) che copre ≥2
   semi, o 1 seme `loved`/`liked` con lift ≥ 6, e con bacino nel canone ≥ 25 titoli non visti: un
   candidato `(concetto, semi, strato)`.
2. **PPR proiettata sul concetto** (sostituisce `_riordina_per_tema`, che si ritira): dopo
   `engine.raccomanda_multi`, moltiplicare il vettore dei punteggi per `1.0` se il titolo porta il
   concetto direttamente, `0.75` se propagato, `0.35` se `UNKNOWN` (senza metadati), `0.0` se il
   concetto dice esplicitamente NO; poi riordinare, poi diversificare. **Gate di massa**: la massa PPR
   che resta dentro il concetto deve essere ≥ 8% di quella libera, altrimenti il candidato muore
   (protezione contro l'over-filtering).
3. **Faccette per i concetti saturi** (≥5 semi e bacino ≥120): epoca (`1980-1999`, `2000-2014`,
   `≥2018`) e tono (assi `tono` esistenti, `cupi`/`leggeri`) — maschere **disgiunte e verificabili**
   su `ANNO`/assi, mai keyword di ambientazione. Il qualificatore entra nel nome (`Anime · anni '90`)
   e si verifica come le altre clausole (≥4/5, precisione ≥0,80).
4. **Yield estimator prima della camminata**: retention a un passo sui `vicini-top100`
   (`Σ w_sj · 1[j ∈ concetto] / Σ w_sj`, media pesata sui semi), bacino nel canone, Jaccard fra
   candidati; stima righe attese e **confrontala con le righe ottenute** (l'estimatore va calibrato,
   non solo scritto).

## Accettazione

- **Pool** (righe con nome confermato ≥4/5, `RIGHE_PAVIMENTO = 0`) sul profilo vero: **≥ 12**
  (oggi 9), e **≥ 5 per medium**.
- Sul banco: **mediana ≥ 18 righe di pool per profilo** (180 semi) e minimo ≥ 10; pool < 4/5: 0.
- `P_eff` (dimensione effettiva, `Σ 1/(1+Σ RBO)`) **≥ 10** per profilo: il pool non deve essere di
  cloni.
- Tempo per chiamata ≤ 2,5 s con ≤ 64 blueprint; determinismo (2 `PYTHONHASHSEED`).
- L'estimatore riporta: righe attese vs ottenute su 10 profili (errore mediano dichiarato).
- `test_la_ppr_proiettata_non_peggiora_la_testa`, `test_una_faccetta_ha_la_testa_disgiunta_dal_padre`,
  `test_il_gate_di_massa_uccide_il_candidato_vuoto`.

## File

`services/graph/interessi.py` (generazione + proiezione), `tassonomia.py`,
`services/graph/assi.py` (tono), `parametri.py` (`MASSA_PPR_MIN`, `FACCETTE_*`, `BLUEPRINT_MAX`).
