Status: open
Type: task
Blocked-by: 18

# 19 — Retrieval vincolato al concetto + set cover con il vincolo del nome vero

## Perché

Oggi il nome è un audit a posteriori su una lista che nasce dalla PPR libera: la co-visione tira verso
il pubblico affine, la guardia taglia, il ripescaggio riapre. È una guerra di attrito, e il 28,6% di
righe sbagliate ne è il prezzo.

## Cosa fare

Tre pezzi, nell'ordine:

1. **PPR proiettata sul concetto.** Dopo `engine.raccomanda_multi` e **prima** di `_diversifica_titoli`,
   per ogni candidato `(concetto, semi)` moltiplicare il vettore dei punteggi per un peso:
   `1.0` se il titolo porta il concetto direttamente, `0.75` se propagato, `0.35` se UNKNOWN (senza
   metadati, ammesso solo se il PPR è altissimo, max 1 nei primi 5), `0.0` se l'estensione dice
   esplicitamente NO. Ricalcolare l'ordine, poi diversificare.
   *(Questo sostituisce `_riordina_per_tema`, che è misurato inutile: `RIGA_TEMA_RAPPORTO` si ritira.)*
2. **Generazione dei candidati per concetto.** Per ogni concetto con ≥2 semi (o 1 seme `loved`/`liked`
   `e` concetto ad alta specificità): i semi che lo portano formano un candidato; se il sottografo
   interno ha più di una componente connessa (ponte ≥ 0,01), si spezza — **ma** se il concetto ha
   `idf ≥ 5.5` e `coherence_lift ≥ 5` e ≥3 semi, si tiene il gruppo intero (è il caso *Supereroi*).
   Limite: ≤80 candidati, pre-ordinati per massa dei semi × specificità × (0,5 + coesione).
3. **Selezione = set cover submodulare** con i semi pesati, rendimenti decrescenti sulla copertura
   (1.0 alla prima copertura, 0.25 alla seconda), penalità di sovrapposizione RBO (riusare `rbo_top`
   esistente, **non** una reimplementazione), e **vincolo rigido**: entra solo un candidato con
   `naming.is_valid`. Il pavimento `RIGHE_PAVIMENTO` resta, ma il ripescaggio può riammettere solo
   candidati con nome valido con conferme minori — non righe senza nome.

## Accettazione

- `HeadPrecision@5` calcolata **sul testo del nome mostrato** (per i composti, il **minimo** fra le due
  parti) e **mai** su `sh.tema`: ≥ 90% delle righe di cluster a ≥3/5.
- Righe di cluster servite senza nome: 0.
- Banco, giudizio in cieco con lo stesso protocollo: **BUONE ≥ 40%**, **SBAGLIATE ≤ 15%**.
- Profilo reale: ≥ 12 righe servite, ≥ 10 nominate; *Animazione d'autore*, *Neo-noir* e *Supereroi*
  presenti se l'evidenza lo consente (o assenti con una spiegazione misurata).
- Tempo per chiamata ≤ 2,5 s.
- `test_il_nome_non_puo_essere_smentito_dalla_testa` (su un mondo sintetico con un titolo fuori tema in
  testa: la riga non esce o il titolo viene sostituito).

## File

`services/graph/interessi.py` (`scaffali`: proiezione, generazione candidati, selezione),
`parametri.py` (nuovi pesi), `tassonomia.py` (naming dal concetto).
