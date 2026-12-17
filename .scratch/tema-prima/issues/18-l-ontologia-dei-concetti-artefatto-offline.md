Status: open
Type: task
Blocked-by: 16

# 18 — L'ontologia dei concetti: un solo registro, la sua estensione precalcolata

## Perché

Oggi ci sono **due** fonti che si contendono i nomi (`ETICHETTE_KW`, 365 voci; `TASSONOMIA_36`, 47 voci)
più i canali strutturali che nessuno usa (`COLL`, `DIR`, lingua, paese). Da qui nascono tre difetti
strutturali: (a) parole vere che non sono in mappa non possono ammettere una coppia (`adult animation`,
`hand drawn animation`, `surrealism`); (b) la tassonomia può solo «arricchire» e non nominare;
(c) il segnale più forte che avevamo (`studio ghibli` nella `firma`) è stato cancellato perché non è una
keyword.

## Cosa fare

**Artefatto offline** (script, non runtime): un registro unico `CONCETTI` (~420 voci) compilato da mappa
+ tassonomia + canali strutturali. Ogni concetto dichiara:

```python
Concept(
  concept_id, label,             # etichetta italiana <= 32 char
  role,                          # "contenuto" | "formato" | "ambientazione"
  keywords, firma,               # come oggi
  medium, anime, adulto,         # filtri strutturali
  countries, languages, collections, companies, directors, decennio,
  exclusive_group,               # per vietare composti contraddittori (shounen vs seinen)
  priorita,
)
```

più due cose precalcolate, salvate in un artefatto (`.npz` + `.json`):

1. **l'estensione**: matrice 76.497 × C booleana (o float16 con valori propagati) — un titolo «porta» il
   concetto per keyword/firma/canale strutturale;
2. **`coherence_lift(C)`**: sul grafo di co-visione,
   `P(un vicino porta C | il titolo porta C) / P(un titolo porta C)` — misura se il concetto è
   *descrittivo* (`zombie`, `isekai`: lift alto) o *incidentale* (`irlanda`, `anni trenta`: lift basso).

**Sidecar nuovo** `services/graph/data/tmdb-studi.json` (come `tmdb-lingue.json`): `chiave → [company_id…]`
e `chiave → [director_id]` dai parquet TMDB, prodotto da `upstream/estrai-studi.py`. Serve a rendere
*Ghibli* un fatto esatto.

**Propagazione (opzionale, ma misurata)**: per i titoli con < 2 keyword, un passo di label propagation
sui vicini mutui (α 0.35, soglia 0.25) assegna i concetti con un valore in (0, 1). Va tenuta **separata**
dai match diretti (il runtime deve poter distinguere 1.0 da 0.4).

## Accettazione

- Artefatto prodotto da uno script riproducibile, con `manifest.json` (sha256, conteggi, versione).
- `CONCETTI` ≥ 380 voci, 0 etichette > 32 caratteri, 0 `&`, 0 `exclusive_group` violati.
- **Hold-out**: azzerate le keyword del 20% dei titoli taggati, misurata `Precision@3 ≥ 0.70` e
  `Recall@5 ≥ 0.70` sui concetti curati. Se non si raggiunge, la propagazione **non entra** e si tiene
  solo l'estensione diretta (dichiararlo).
- `coherence_lift` calcolato per tutti i concetti; i primi 10 per lift e gli ultimi 10 riportati nel
  report (sanity: `zombie`/`isekai` alti, `irlanda`/`anni trenta` bassi).
- Test: `test_l_estensione_riproduce_i_numeri_noti` (3 concetti, conteggi attesi), `test_nessun_concetto_
  contraddice_il_suo_exclusive_group`.

## File

`services/graph/concetti.py` (nuovo), `services/graph/upstream/estrai-studi.py` (nuovo),
`services/graph/data/` (artefatti), `etichette_kw.py`/`tassonomia.py` (letti come sorgente, non modificati
nella semantica).
