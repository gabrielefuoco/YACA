Status: open
Type: task
Blocked by: —

# 19 — Le spiegazioni, dopo

## Perché

L'handoff v1 prevedeva `POST /explain` e `GET /neighbors`. Si sovrappongono a ciò che il motore
già fa con `/vicini` e con gli `assi` (`src/clients/graphClient.js`,
`services/graph/servizio.py`): prima di scriverne una terza copia, si guarda se una delle due
esistenti basta.

## Cosa deve uscire

- Solo se e quando servirà: `explain` (perché questo titolo è in questa riga) e `neighbors`
  (i vicini di un titolo), come **viste** sopra il motore che già esiste.
- La forma la decide un grilling a parte, con i numeri alla mano.

## Cosa NON deve uscire

- Una seconda camminata sul grafo, o un sidecar di canali, prima di sapere che serve.

## Nota

Non è un prerequisito di niente: il tubo verticale (ticket 01–18) sta in piedi senza.
