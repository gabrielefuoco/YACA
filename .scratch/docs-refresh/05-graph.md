# Brief — `docs-graph`

Leggi prima [`COMMON.md`](COMMON.md): contiene le regole di casa e le restrizioni (solo `.md` in `docs/`).

## Obiettivo

Riallineare i due documenti del **motore a grafo** — il servizio Python e le sue decisioni — al codice di
`services/graph/`, `services/graph_dense/`, `services/keyword-graph/` e al client `src/clients/graphClient.js`.
Sono i documenti con la più alta densità di misure e di decisioni ribaltate, e il servizio è cambiato il
28/11/2026.

## Documenti che possiedi (e sono gli unici che puoi toccare)

- `docs/RECOMMENDATION_GRAPH.md` — architettura dei confini, contratto HTTP, integrazione nel modulo Pool,
  metriche di runtime, trappole già pagate. **Attenzione**: oggi descrive anche il modulo Pool, che è codice
  Node (`src/pool/`) ed è cambiato dopo. Parte del contenuto potrebbe dover migrare in `ALGORITHMS.md`
  (posseduto da un altro slave): **non modificare quel file**, ma segnala in `STALE_TROVATI` i paragrafi che
  secondo te sono fuori posto, con il titolo esatto della sezione.
- `docs/ENGINE.md` — come YACA raccomanda, quali numeri sono misurati e quali sono ancora scelte.

## Codice da leggere

```
services/graph/         struttura reale (leggi il README se c'è), runtime/engine.py, runtime/bench.py,
                        camminata.py, parametri.py, build/, recipes/V45.lock.json, V45.md, Dockerfile,
                        requisiti, endpoint HTTP
services/graph_dense/   modello denso, distillazione, artifact
services/keyword-graph/ build_graph.py
src/clients/graphClient.js   contratto lato Node: timeout, retry, degrado
docker-compose.yml      servizio yaca-graph, volumi, limiti di memoria
```

Domande a cui i documenti devono rispondere, oggi:

1. **Il contratto HTTP reale**: elenca le rotte che il servizio espone *adesso* (verifica nel codice Python,
   non nel documento), con payload e risposta. `POST /raccomanda` è stato rimosso il 26/11: conferma e
   verifica che non ci siano altre rotte morte documentate.
2. **La ricetta congelata**: cosa contiene `recipes/V45.lock.json`, quali impronte blocca, e cosa succede se
   una non combacia.
3. **I pesi dei canali**: la tabella dei pesi in `ENGINE.md` è verificabile su `parametri.py`? Se sì, cita il
   file e la riga; se i numeri sono cambiati, aggiorna e data la misura.
4. **Le misure di servizio** (latenza `POST /vicini`, p50/p95 di `/scaffali`, RSS, margine nel container da
   512 MiB): data di misura esplicita. Se non sono rimisurabili da te, restano ma datate come storiche.
5. **Lo studente denso** (`services/graph_dense/`): che rapporto ha con il grafo servito, dove finisce
   l'artefatto, chi lo consuma.
6. **Le trappole già pagate**: la sezione esiste e va tenuta, ma va verificata — chiave cache v13, veleno a
   7 giorni, cap prima/dopo i filtri, `node -e` pendente, `tv`/`series`. Per ognuna: è ancora vera?

## Ticket da leggere (obbligatorio — spiegano il perché)

Questa è la zona con più memoria del repo. Leggi `map.md` di ciascuna, poi le issue pertinenti:

- `.scratch/grafo-servibile/` — la mappa principale: contratto del servizio, bolle, ricetta, misure.
  (24 issue + 21 ricerche: leggi `spec.md` e le ricerche che riguardano pesi, canali, gating, ricetta).
- `.scratch/distillazione-grafo/` — il modulo denso (`services/graph_dense/`).
- `.scratch/eterogeneo/` — il grafo eterogeneo, la trama come arco.
- `.scratch/livello-latente/` — la decisione sul modello denso.
- `.scratch/modulo/` — «il grafo ha una casa, e un comando».
- `.scratch/bolle-nitrile/` — i quattro difetti meccanici della matrice data a Leiden.
- `.scratch/coerenza/` — le quattro domande del senior e i cinque interventi.
- `.scratch/todo-grafo/` — i tre bug silenziosi e la soluzione in due mosse per le serie.
- `.scratch/mappa-pesata/` — il grafo pesato al posto dell'adiacenza, i 94 cross-medium.
- `.scratch/ocean-prototipo/`, `.scratch/graph_dense-archive/` — prototipi: capisci cosa è sopravvissuto.
- `.scratch/confini/issues/` — `01-contratto-del-motore.md`, `07-il-motore-diventa-un-servizio.md`,
  `08-il-prodotto-parla-col-servizio.md`, `09-l-artefatto-esce-dal-prodotto.md`, `13-i-docs-del-grafo.md`,
  `18-il-servizio-in-produzione.md`, `31-cosa-si-estrae-e-cosa-si-cancella.md`,
  `58-keyword-graph-e-doppiaggi-source.md`.

## Controlli finali

- `docs/ENGINE.md` è la fonte del *perché* e delle misure; `docs/RECOMMENDATION_GRAPH.md` quella del
  *come è fatto e come si serve*. Non devono contraddirsi: se si contraddicono, vince il codice e lo dici.
- Nessuna ricetta o peso va scritto a memoria: cita `parametri.py` o `recipes/V45.lock.json` con la riga.
- Segnala in `STALE_TROVATI` tutto ciò che riguarda `src/pool/` o `src/profile/` e non è tuo.

## Report

```
REPORT: <cosa hai aggiornato + i punti chiave (rotte vive, pesi, misure datate)>
DOCS: RECOMMENDATION_GRAPH.md, ENGINE.md
CREATI: <o "nessuno">
STALE_TROVATI: <elenco breve, incluse le sezioni che secondo te appartengono ad ALGORITHMS.md>
VERIFICA: <esito git status --porcelain: solo .md? sì/no>
```
