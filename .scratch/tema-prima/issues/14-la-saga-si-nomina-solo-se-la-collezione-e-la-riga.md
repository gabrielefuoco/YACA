Status: open
Type: task

# 14 — La saga si nomina solo se la collezione È la riga

## Perché (misurato, non ipotizzato)

Due regole si contraddicono:

```python
DIVERSITA_SAGA_MAX = 1      # nei primi 20 slot, al massimo 1 titolo per collezione
NAMING_SAGA_PREFISSO = ""   # ma la riga si chiama col nome della collezione
```

Sul banco: **40 righe-saga**, quota media di titoli della collezione nei primi 12 = **25,5%**
(mediana 20%), **34 su 40 hanno 0 o 1** titolo della collezione, solo **2 su 40** superano il 50%.
I giudici in cieco le bocciano all'**89%** («Hotel Transylvania» con Super Mario e Sing 2, «Amityville»
con Madea, «Nativity» con 1 solo Nativity).

E il canone peggiora il quadro: **3.894 collezioni, mediana 2 titoli, media 2,3**; solo **173 (4%)
hanno ≥6 titoli**; solo il **3,3% dei semi del banco** vive in una collezione abbastanza grande.

## Cosa fare

Regola binaria, in `clusters`/`scaffali`:

1. `nomina_da_saga` propone il nome **solo se** `len(collezione) >= SAGA_RIGA_MIN_TITOLI` (nuovo
   parametro, 6) **e** la testa della riga contiene ≥ `SAGA_RIGA_MIN_TITOLI` titoli di quella
   collezione dopo la camminata.
2. Quando la riga è una saga vera, **è esente da `DIVERSITA_SAGA_MAX`** (il cap si alza a
   `min(len(collezione), cap)`): una riga che si chiama come la collezione deve poterla mostrare.
3. Negli altri casi la riga **non si chiama** come la collezione: prende il nome dal tema/concetto.
   Se non ha un tema, è una riga tematica qualunque e segue le regole normali (guardia, fallback).

## Accettazione

- Sul banco: righe `nome_fonte="saga"` con < 6 titoli della collezione nei primi 12: **0** (oggi 34/40).
- `test_una_riga_saga_contiene_la_saga`: se `nome_fonte == "saga"` allora ≥6 dei primi 12 appartengono
  alla collezione dei semi.
- `test_una_collezione_da_due_film_non_nomina`: con una collezione di 2 titoli la riga non si chiama
  come il franchise.
- Profilo reale: la riga «Avatar» (2 film) **sparisce** come saga e diventa una riga tematica (o mini);
  nessuna riga del profilo si chiama come una collezione da <6 titoli.

## File

`services/graph/tassonomia.py` (`nomina_da_saga`), `interessi.py` (esenzione dal cap, in
`_diversifica_titoli`), `parametri.py` (`SAGA_RIGA_MIN_TITOLI`).
