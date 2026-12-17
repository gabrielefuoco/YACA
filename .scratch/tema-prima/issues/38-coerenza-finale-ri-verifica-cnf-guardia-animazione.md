Status: open
Type: task

# 38 — G10-1: coerenza finale del nome (ri-verifica CNF, guardia Animazione, niente faccette temporali)

## Perché (diagnosi delle 49 SBAGLIATE del giro 8, 7,1%)

Quattro falle di coerenza — non soglie:

1. **Rinomina tassonomica senza ri-verifica**: quando una voce di tassonomia rinomina una riga nata
   da un tema, la testa **non viene ri-filtrata col predicato CNF di quella voce**. Da qui «Anime
   romantici» con *Barakamon* e *Laid-Back Camp*, «Fantascienza post-apocalittica» con *Alien* e
   *TRON*.
2. **Animazione dentro righe live-action**: `genre 16` (Animation) non è vietato dove il concetto
   non dichiara animazione. Da qui «Supereroi» = solo DC animato, «Natale · anni 2000» = 5 film
   Barbie.
3. **Faccette temporali** («recenti», «anni 2000», «anni 2010») e titoli `UNKNOWN` in testa
   (`FINESTRA_12_MAX_IGNOTI = 4` oggi consentito; sul banco solo 1 riga ne ha 1, ma le faccette
   temporali sono il vero problema: «Seinen · recenti», «Vita quotidiana · recenti»).
4. **Monopoli senza `COLL`**: i film DTV (Barbie, Batman animato) non condividono la collezione →
   scavalcano `DIVERSITA_SAGA_MAX`.

## Cosa fare

1. **Ri-verifica CNF sul nome finale**: dopo ogni cambio di nome (tassonomia, arricchimento,
   specializzazione, fatto strutturale) la testa viene ri-filtrata con il predicato **della voce
   che dà il nome**, non con quello del concetto precedente.
2. **Guardia Animazione / live-action**: se il concetto non dichiara animazione o anime nel proprio
   predicato, ogni titolo con `genre 16` (Animation) è `FALSE` nei primi 12.
3. **UNKNOWN**: `0 UNKNOWN` nei primi 5 titoli, `≤1 UNKNOWN` nei primi 12 (parametri).
4. **Stop alle faccette temporali sui concetti non storici**: le faccette d'epoca si ammettono solo
   se il concetto è storico (es. *Storie di Natale*?) o si eliminano del tutto; la faccetta **semantica**
   (genere/tono) resta.
5. **Audit delle 5-10 voci recidive della tassonomia**: stringere le clausole (`dystopia`/`space`/
   `survival` non implicano post-apocalittico; `ecchi`/`harem`/`erotica` in `forbid_keywords` di
   Anime shōnen, ecc.), con l'elenco nel report.
6. **Cap di prefisso/studio in testa** (es. max 2 titoli con lo stesso prefisso significativo di 2
   parole: Barbie, Batman; max 40% di titoli dello stesso studio nei primi 12 se la riga non è di
   studio).

## Accettazione

- 0 righe con `genre 16` in una riga che non dichiara animazione/anime.
- 0 faccette temporali nel banco («· recenti», «· anni 20xx»).
- 0 `UNKNOWN` nei primi 5, ≤1 nei primi 12 su tutte le righe servite.
- `Purity@12` resta ≥ 99%.
- **Nel cieco**: SBAGLIATE ≤ **2,5%** (bersaglio del proprietario: <2%).
- `test_la_rinomina_tassonomica_ri-verifica_con_cnf`, `test_niente_animazione_in_righe_live_action`,
  `test_niente_faccette_temporali`.

## File

`services/graph/tassonomia.py` (predicato, `assegna_etichetta_cluster`), `interessi.py` (filtro
finestra, guardie), `parametri.py` (soglie UNKNOWN, cap prefisso/studio).
