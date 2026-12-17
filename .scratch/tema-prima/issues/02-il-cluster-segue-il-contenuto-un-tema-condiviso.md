Status: resolved (giro 1, run 384dc0e5)
Type: task

# 02 — Il cluster segue il contenuto: due semi stanno insieme se condividono un tema

Oggi `clusters()` costruisce `S` dal solo grafo (`calcola_sim_grafo_antihub`) e la "prova di catalogo"
(`_prova_catalogo_moltiplicatore`) è solo un **moltiplicatore**: due semi senza keyword in comune restano
uniti se l'arco è forte. È il caso A: 126 righe (30% delle senza nome) con semi legati solo dal pubblico
(*Mulan* + *Ocean's 8*, *Midnight in Paris* + *Non lasciarmi*, *Tess* + *Per favore, non mordermi*).

## Cosa fare

In `clusters()`, **dopo** la costruzione di `S` e **prima** del partizionatore, azzerare ogni coppia
`S[i,j]` in cui i due semi non condividono **nessuna keyword rara** (idf ≥ `CLUSTERING_TEMA_IDF_MIN`,
default 5,0). Il grafo decide *quanto* due semi sono uniti, non *se*.

È l'estensione di `CLUSTERING_PROVA_PONTE` (che agisce solo sui ponti) a **tutti** gli archi. Il
parametro `CLUSTERING_PROVA_TEMA` (default `True`) la accende; `CLUSTERING_PROVA_PONTE` diventa
un caso particolare e si può ritirare.

Le regole a valle che agganciano isolati ai cluster (**ibrido**, lucchetto freddi, soccorso di catalogo)
ereditano la stessa condizione: un isolato entra in un cluster solo se condivide un tema con almeno un
membro (oggi usano solo la similarità media `S2`/`Sc`). Altrimenti annullano la guardia.

Cosa **non** cambia: vincolo collezione (`S = 1,0` per stessa saga), pre-merge saghe, split per medium
e anime, `_cluster_ammesso` (coesione), min 2 semi.

## Il rischio da misurare prima

Una soglia per keyword troppo stretta isola i semi con poche keyword (film vecchi, nicchie) e li manda
in mini-riga. Quindi in questo ticket, **prima** di toccare il default:

1. dump dei cluster su REOZrGNRr3 con `CLUSTERING_TEMA_IDF_MIN` ∈ {4, 5, 6} e `PROVA_TEMA` on/off:
   righe servite, righe nominationate, righe perse;
2. stessa cosa sui 40 sintetici: righe totali (base 939, di cui 424 senza tema) e righe A
   sopravvissute (base 126, obiettivo ≤ 20);
3. si tiene la soglia che porta le righe A vicino a zero **senza** far scendere REOZrGNRr3 sotto le 12
   righe nominate tra film e serie (oggi 19 nominate + 6 mini).

## Accettazione

- Righe senza tema nei semi (caso A): ≤ 5% delle righe servite (base 13,4% del totale).
- REOZrGNRr3: ≥ 12 righe nominate, nessuna riga buona attuale persa (elenco in `map.md` del giro
  precedente: *Anime shōnen*, *Isekai · Magia*, *Dark fantasy*, *Animazione d'autore*, …).
- `test_i_cluster_non_uniscono_semi_senza_keyword_comune` (nuovo) verde.
- Determinismo: dump byte-identico fra due run.

## File

`services/graph/interessi.py` (`clusters`, `_prova_catalogo_moltiplicatore` → `_prova_tema`),
`services/graph/parametri.py`.
