Status: resolved (giro 1, run 384dc0e5)
Type: task

# 01 — La mappa keyword → etichetta a copertura piena

`etichette_kw.ETICHETTE_KW` ha 61 voci. Il 39% delle righe senza nome ha un tema evidente nei semi e nei
titoli ma **nessuna etichetta** per dirlo: i temi persi più frequenti sono `romance` (23 righe), `based on
manga` (15), `halloween` (12), `telenovela` (7), `black and white` (8), `girls' love (gl)`, `harem`,
`school`, `coming of age`, `ecchi`, `suspense`. Solo il 28% dei temi persi è già in mappa.

## Cosa fare

Portare la mappa a copertura piena delle keyword TMDB **rare** (idf ≥ 5) che compaiono in almeno 2
semi di almeno un profilo del banco (40 sintetici + REOZrGNRr3). Stimo 150-250 voci.

Regole, già fissate dal progetto: italiano, iniziale maiuscola, niente `&`, ≤ 32 caratteri, una sola
etichetta per keyword, nessun composto `A · B` nella mappa (il composto lo forma il naming).

Da decidere dentro il ticket (e scrivere in Esito):
- **sinonimi**: più keyword → stessa etichetta (`romance`, `love triangle`, `romantic comedy`? no: la
  commedia romantica resta distinta). Va tenuto l'elenco delle fusioni.
- **keyword di formato** (`sitcom`, `mockumentary`, `documentary`, `anthology`) → etichette di formato,
  che il ticket 05 obbliga a verificare con `firma`.
- **keyword troppo generiche anche se rare nel canone** (`duringcreditsstinger`, `sequel`, `remake`,
  `based on comic` da solo): **non entrano**. Una keyword entra solo se, nei 40 profili, i titoli che la
  contengono stanno anche nei titoli serviti (controllo: copertura ≥ 50% della testa in ≥ 2 righe).
- **anime/manga**: `based on manga`, `based on visual novel`, `isekai`, `shōnen`… vanno in mappa, e la
  voce tassonomica resta un arricchimento (ticket 04).

## Accettazione

- Script `.scratch/tema-prima/01-copertura.py`: per ogni profilo del banco, quota delle righe il cui
  tema comune (idf ≥ 5, ≥ metà dei semi) ha un'etichetta in mappa: da 28% a **≥ 85%**.
- Nessuna etichetta oltre 32 caratteri o con `&`.
- I test esistenti di `etichette_kw` restano verdi; nessun nome attuale del profilo REOZrGNRr3 cambia
  per le righe già nominate.

## File

`services/graph/etichette_kw.py` (solo la tabella + l'eventuale dizionario dei sinonimi).
