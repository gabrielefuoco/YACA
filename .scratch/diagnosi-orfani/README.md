# Diagnosi degli «orfani» del profilo reale (E34)

Qui ci sono gli strumenti che hanno misurato la SORTE dei semi, e il perché il numero di partenza
(«28 serie su 28 orfane») era un artefatto di misura, non un fatto sul motore.

## Come si ricostruisce il profilo vero

**Non** si ricostruiscono gli id a mano: `src/library/seeds.js` usa `tmdbId` (esiste per 79 degli 80
item attivi di libreria) e applica i limiti dei bucket. Il modo fedele è eseguire `semiDi` sul DB:

```js
// in yaca-app (NODE_PATH=/app/node_modules), con MONGODB_URI dell'ambiente
const { semiDi } = require("/app/src/library/seeds.js");
const r = await semiDi({ userId, profileId: "global", context: "global", medium: "tv",
                         user: { uuid: addonUuid } });
```

Il dump usato qui è `/tmp/semi_prod.json` (`{movie: {seeds, tipi, counts, plays}, tv: {...}}`).

## Come si esegue la misura

Il container `yaca-graph` ha gli artefatti in `/app/services/graph/data` ma non il codice della
worktree né pytest. Quindi:

```bash
tar czf /tmp/graphwt.tgz --exclude='graph/data' services/graph          # dalla worktree
scp /tmp/graphwt.tgz mate:/tmp/ && scp .scratch/diagnosi-orfani/*.py mate:/tmp/
# sul mate
rm -rf /tmp/diag && mkdir -p /tmp/diag && tar xzf /tmp/graphwt.tgz -C /tmp/diag
docker exec yaca-graph rm -rf /tmp/diag/graph && docker cp /tmp/diag/services/graph yaca-graph:/tmp/diag/graph
docker exec yaca-graph ln -sfn /app/services/graph/data /tmp/diag/graph/data
docker cp /tmp/semi_prod.json yaca-graph:/tmp/     # + /tmp/seeds_reoz.json per il confronto
docker exec -w /app yaca-graph python /tmp/diagnosi_finale.py          # grafo|borsa|diffusione
```

Lo script inserisce `/tmp/diag` **dopo** `/app/services` in `sys.path` e poi in testa: il codice della
worktree deve vincere sul pacchetto installato. `CLUSTERING_METRICA` è un **attributo del modulo**
(`P.CLUSTERING_METRICA`), non una variabile d'ambiente letta da `_param`: si passa come argomento.

## Gli script

- `diagnosi_finale.py` — fedeltà dei semi (fedele vs vecchia ricostruzione) + sorte di ogni seme
  (in cluster / solo mini-riga / non servito) letta da `diagnostica["clusters"]`, con autocontrollo
  dell'invariante. Accetta la metrica come argomento.
- `semi_falsi_in_canone.py` — quali chiavi della vecchia ricostruzione cadono su un ALTRO titolo del
  canone (es. `tv:10` «Monster» → «All in Good Faith»).
- `sorte_semi.py` — le tre ricostruzioni a confronto (fedele / vecchia per-medium / vecchia mista),
  cioè la riproduzione del percorso di misura che aveva prodotto «28/28».

## Il naming (E40)

- `nomi_righe.py` — i NOMI delle righe del profilo reale con la prova che li sostiene: per ogni riga
  con >= 2 semi stampa nome, fonte, semi, primi titoli serviti e le keyword candidate della Regola 1
  (copertura sui titoli serviti, se presente nei semi) + il diag della regola vincente. Misura anche
  il costo del naming in ms/riga. Scrive un JSON per il diff PRIMA -> DOPO.
- `probe_nomi.py` — la radiografia delle due regole su ogni riga rimasta sul fallback: quali keyword
  hanno fallito quale cancello (copertura, lift, p, mappa) e, per la Regola 2, copertura semi e
  titoli, p-value per fonte e combinato.
- `misura_naming_banco.py` — i quattro numeri del banco (`named_cluster_rate`, `dup%`, `rec320`,
  `ndcg_2d`) sulla ricetta di produzione e sugli stessi casi dev del banco, senza griglia né
  controlli negativi (~8 minuti invece di ~40). Stampa due impronte dei titoli serviti: una che
  include l'ordine delle righe, una che non lo include.
- `qa_nomi_banco.py` — i nomi nuovi del banco con i titoli serviti accanto (QA a occhio; `--compatto`
  per il diff PRIMA/DOPO).

## L'errore da non ripetere

`Shelf.seeds_indices` sono **posizioni** nella lista dei semi entrati in canone, non righe canoniche.
Confrontarli con `row_of[k]` fa sembrare orfano quasi ogni seme: è l'errore che ha gonfiato il conteggio
a «30 orfani su 28 chiavi in canone». Per contare gli orfani si mappa prima posizione → riga.
