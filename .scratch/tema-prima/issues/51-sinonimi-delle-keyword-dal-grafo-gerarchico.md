Status: open
Type: task

# 51 — Espansione delle keyword coi sinonimi del grafo gerarchico (`hierarchical_graph.json`), misurata A/B

## Perché

L'idea del proprietario: il grafo gerarchico delle keyword (`src/data/hierarchical_graph.json`,
costruito da `services/keyword-graph/build_graph.py` con PPMI + embedding `bge-small-en-v1.5` +
Leiden, 6.125 keyword in 1.382 micro-cluster L1) mappa **sinonimi** (co-occorrenza + coseno ≥0,75).
Usarlo per **espandere le query** di un film/serie: se un titolo ha `knight` vale anche `medieval`,
`camelot`, `jousting`… I cancelli esistenti (4/5 in testa, purity, CNF, famiglie) scelgono poi il
meglio. Va **provato e misurato**, non dato per buono: l'espansione può portare rumore.

Dati misurati (canone): il grafo copre 6.104 delle sue 6.125 keyword, che sono il **36%** del nostro
vocabolario (16.944); è fatto su film (25k), non ha serie; alcuni cluster sono sporchi (`dragon` →
{master, sensei, panda, dragon}; `steampunk` → {heiress, animate statue, steampunk}; `anime`,
`based on manga`, `based on video game` nello stesso cluster). Espandere alla cieca le firme dei 28
concetti aggiungerebbe moltissimi titoli (misurato: *K-drama romantici* +928, *Poliziesco britannico*
+1.428, *Boys' Love* +2.466, *Doc naturalistici* +877). **Ma** i cluster sono nella maggior parte
sinonimi veri (`artificial intelligence (a.i.)` → {android, android horror, human android
relationship}; `magic` → sorcerer, wizard, magic spell…; `knight` → jousting, camelot, excalibur,
king arthur, medieval; `gladiator` → ancient rome, 1st century, roman empire) e la co-occorrenza
**sul nostro canone** è più pulita del grafo (es. `medieval` → knight, robin hood, 12th century).

## Cosa fare

1. **Artefatto** `services/graph/data/kw-sinonimi.json` + manifest, costruito da
   `services/graph/upstream/kw-sinonimi.py` (nuovo): per ogni keyword del nostro vocabolario
   (`kw-tfidf/vocab.json`, 16.944) la lista dei **sinonimi** = membri dello stesso cluster L1 del
   grafo gerarchico (esclusa la keyword stessa), filtrati sul nostro vocabolario. Determininistico,
   ordinato. Opzionale (dichiaralo): per le keyword **fuori** dal grafo, un secondo strato di
   sinonimi dalla **co-occorrenza nel canone** (lift alto, es. ≥50, e co-occorrenza ≥5 titoli) — solo
   se lo misuri e dici che aggiunge segnale.
2. **Helper + interruttore**: `parametri.py` `KW_SINONIMI_ATTIVO = False` (default spento, rollback
   vero) e una funzione unica che, dato l'insieme di keyword di un titolo (o di una firma), lo
   espande coi sinonimi. Un solo posto, niente copie sparse.
3. **Dove applicarla** — misura **almeno due varianti** e riportale entrambe:
   - **V1 (generazione)**: nell'espansione dei **semi/tema** e nei **blueprint keyword** e nello
     **Stadio A/B degli orfani** (matching seme→concetto e seme→riga). Il gate di verifica resta
     **esatto** (la firma CNF deve restare sui tag veri: è ciò che rende il nome vero).
   - **V2 (anche il gate)**: in più, `prova_del_nome`/`conferme_del_nome` accetta un titolo che porta
     un **sinonimo** della keyword della firma. Qui serve un controllo **indipendente**: quante
     violazioni "esatte" compaiono, e **campiona 30 titoli ammessi SOLO grazie ai sinonimi** con il
     verdetto a occhio (pertinente / rumore).
4. **Misure A/B** (env di sempre):
```bash
export YACA_TRANSIZIONE_PATH=services/graph/data/v46-transizione/pota100-lineare.npz
export YACA_VICINI_PATH=services/graph/data/v46-vicini100/vicini-top100.npz
export ASSI_CANONE_PATH=services/graph/data/assi-canone.npz
export KW_TFIDF_DIR=services/graph/data/kw-tfidf
```
   `misura.py --tag sinonimi_v1` (e `_v2`), `audit.py`, `gate_g13.py`, `gate_g42.py`,
   `reale_vero.py --json reale-sinonimi.json`. Confronto col **giro 13** (`dump-g13b.json`: 591
   righe, Purity@12 100%, 0 violazioni, copertura 41,2%, latenza 881 ms; profilo vero 4 film + 7
   serie, 31/60 semi).
5. **Cosa guardare sul profilo vero**: i 29 semi fuori (vedi
   `C:/Users/gabri/AppData/Local/Temp/yaca-full/AGGIORNAMENTO-giro13.md` §2): *Figli dell'intelligenza
   artificiale* (`synthetic human`, non è nel grafo: dillo), le sitcom (Friends/New Girl/HIMYM),
   House of the Dragon + A Knight of the Seven Kingdoms + Robin Hood (+ Spartacus), NieR:Automata e
   Witch Hat Atelier.

## Accettazione

- Flag **spento** = dump identico a `dump-g13b.json` (nessuna regressione, rollback vero).
- Flag **acceso** (la variante migliore): righe **≥ 591**, Purity@12 **100%**, **0** violazioni
  indipendenti sul gate esatto, 0 FALSE su tutta `sh.titoli`, famiglie/nomi vietati invariati,
  determinismo ok, latenza ≤1.300 ms, suite verde (+1 rosso preesistente).
- Copertura semi **≥ 41,2%** e profilo vero **≥ 31/60**; elenca le righe nuove nate grazie ai
  sinonimi e quelle perse, con il verdetto del giro 13 dove esiste (`verdetti_g13.json`).
- Se **nessuna** variante migliora senza rompere i gate, **dillo con i numeri** e lascia il flag
  spento: il tentativo è fatto, il risultato è negativo e va scritto.

## File

`services/graph/upstream/kw-sinonimi.py` (nuovo), `services/graph/data/kw-sinonimi.json` (+ manifest),
`services/graph/parametri.py`, `services/graph/interessi.py`, `services/graph/tassonomia.py`,
`services/graph/tests/test_tema_prima_giro14.py`.
