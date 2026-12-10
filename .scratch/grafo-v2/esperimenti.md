# Quaderno degli esperimenti — mappa grafo-v2

Ogni voce: **cosa è stato provato**, **come**, **cosa ha detto la misura**, **verdetto**. I numeri sono
quelli stampati dalle sonde, non ricordati. Le sonde stanno in `.scratch/grafo-cataloghi/`.

Le misure girano **sul mate con gli artefatti di produzione** (`/srv/yaca/services/graph/data`), perché gli
artefatti locali hanno sha diversa (`095b39…` contro `9badb7…`). Il campione Trakt è `/tmp/trakt_banco`
(180 utenti, seed `20261208`).

---

## E01 · Rarità nel punteggio servito — 09/12/2026
**Provato**: moltiplicare la massa PPR per `SI^γ · Q^δ` (auto-informazione × bayesiano).
**Come**: banco delle righe (100 utenti, split 70/30, 320 posti).
**Risultato**: γ0 □ rec 22,29% / testa 43% · γ0,50 rec 21,93% / 38% · γ0,75 rec 20,67% / 34% ·
γ0,75 δ0,5 rec 20,01% / 33%.
**Verdetto**: γ = **0,50** (costa 0,36 pp e toglie 5 punti di popolarità). δ = 1,0 resta: senza, i B-movie
poco votati risalgono.

## E02 · Un γ unico per tutti è sbagliato — 09/12/2026
**Provato**: la stessa penalità di popolarità per ogni utente.
**Come**: composizione per fascia dell'oro futuro sui 100 utenti.
**Risultato**: il futuro reale è **44,8% testa** (film 59,5%, serie 26,9%). Noi servivamo 38%.
**Verdetto**: servire il 38% **non** è «meno popolare e meglio»: è sotto il tasso naturale. Il fastidio da
«troppo popolare» veniva dai **semi** (2 blockbuster su 18), non dal ranking. → ticket 06.

## E03 · Blend del profilo intero — 09/12/2026
**Provato**: `score = (1-p)·r_cluster + p·r_profilo`, per far contribuire i semi non coperti e il cross-medium.
**Risultato**: p 0 → rec 20,67% / testa 34% · p 0,15 → 20,47% / 35% · p 0,30 → 20,18% / **36%**.
**Verdetto**: **spento** (`PROFILO_PESO = 0`). Alzarlo costa recall *e* rende il servito **più** popolare: la
massa del profilo è concentrata sul nucleo popolare.

## E04 · De-hubbing e pavimento di qualità — 09/12/2026
**Provato**: normalizzare per la distribuzione stazionaria del grafo; e il pavimento `VAVE ≥ 6,4 & VOT ≥ 150`.
**Risultato**: stazionaria → recall piatto (3,12 → 3,08%) e coda peggiore. Pavimento → tiene il 18% del
canone e porta la testa dal 57% al **64%**.
**Verdetto**: entrambi **scartati**. Il grafo non è dominato dagli hub (`corr(log stazionaria, log voti) = 0,10`);
il pavimento è un amplificatore di popolarità.

## E05 · Cap anti-monopolio — 09/12/2026
**Provato**: riaccendere `DIVERSITA_SAGA_MAX=1` e `DIVERSITA_REGISTA_MAX=2` nel percorso servito.
**Risultato**: saga massima nei primi 20: **20 → 2** (banco) e 7 → 1 (profilo reale). Costo di recall: **0**.
Sui registi: sulle 7 righe del profilo reale **nessuna riga ha più di 2 titoli dello stesso regista** → il cap
non scatta mai. `DIR` è popolato al 91,2% ed è corretto: è la composizione delle righe a non creare monopolî.
**Verdetto**: il cap sulle saghe **vale**; quello sui registi resta come guardia a costo zero, dichiarato
«misurato quasi inerte» in `parametri.py`.

## E06 · Correlation Clustering (ticket 03) — 09/12/2026
**Provato**: sostituire micro+macro+floor con correlation clustering (θ=0,14, MILP esatto ≤16, guardia
coesione 0,16/0,14/0,22).
**Come**: banco v2, 40 casi, artefatti di produzione, più la sonda sul profilo reale.
**Risultato**: righe con una coppia interna < 0,03: **68,5% → 4,6%**; coesione media **0,183 → 0,314**;
recall a parità di posti **19,96% → 21,54%**; `ndcg_2d` 0,1423 → 0,1480; `rec320` 22,28% → 21,85% (−0,43,
perché la ricetta attuale compra 34 posti residui in più). Bootstrap vs RAND-CLUST: ndcg2d **+0,0452
[+0,0259, +0,0672]**, rec **+4,54% [+1,65, +7,76]**.
**Verdetto**: il clustering **vince** sulla coesione e a parità di posti. **Ma**: (a) separa Avatar 2 da
Avatar 3 (vedi E08), (b) da solo fa sparire la riga dell'animazione (svuotata dal filtro `anime: exclude`) e
Oppenheimer (isolato, affinità massima 0,133). Non integrato da solo: serve 04a.

## E07 · Nomi: dai cataloghi curati o dalle keyword? — 09/12/2026
**Provato**: (a) dare alla riga il nome del catalogo curato che le somiglia di più; (b) nome dalle keyword
condivise.
**Risultato (a)**: sovrapposizione riga↔preset dal **4% al 23%**, e il massimo (Marvel sulla riga Nolan) è un
falso positivo. **(b)**: `HotD/Wonder Man` = `based on comic` 11/20, `marvel cinematic universe` 9, `superhero`
8; `Flow/Il robot` = `3d animation` 15/20; `Sitcom` = `sitcom` 14/20.
**Verdetto**: (a) **morta** — avevo confuso «il 90% dei titoli sta in qualche preset» con «la riga somiglia a
un preset». (b) **adottata** (ticket 07): 7 righe su 7 con un nome vero.

## E08 · Due capitoli della stessa saga — 09/12/2026
**Provato**: (osservazione del proprietario) con il clustering nuovo `Avatar 2` e `Avatar 3` finiscono in due
righe diverse.
**Causa misurata**: `Avatar2–Infinity War` = 0,296 e `Avatar3–Masters` = 0,289 battono `Avatar2–Avatar3` =
0,182, quindi il correlation clustering massimizza l'accordo scegliendo **due coppie** invece della catena.
**Verdetto**: è corretto per l'algoritmo e sbagliato per il prodotto. Serve un **pre-merge sulle
`collection_id`**: due capitoli della stessa saga sono lo stesso interesse per definizione, senza chiedere
permesso alla coesione. → ticket 12.

## E09 · Il nome legge la coda, non la testa — 09/12/2026
**Provato**: (osservato sulle righe vere) `Marvel · Dal fumetto` su una riga che comincia con *A Knight of the
Seven Kingdoms, Lanterns, Il Trono di Spade*; `Thriller · Tratto da un libro` su una riga medievale.
**Causa**: `NAMING_KW_TOP_TITOLI = 20`, ma l'utente vede le prime 5-8 locandine. Le keyword Marvel stanno ai
posti 11-20.
**Verdetto**: la prova va contata sulla **testa** (8-10 titoli), non sui 20. → dentro il ticket 07.

## E10 · La sonda che dice il falso — 09/12/2026
**Provato**: lo slave del ticket 07 ha riportato «7 righe su 7 con un nome vero».
**Risultato**: vero della *funzione di naming*, falso dell'*output*. Il terzo valore `nome_fonte = "keyword"`
non era gestito in **tre punti** che decidono topologia e selezione: le righe nominate finivano nel ramo del
fallback, venivano bisecate se avevano più di 12 semi e **non entravano fra i candidati**, quindi non venivano
mai servite.
**Verdetto**: corretto con `FONTI_NOMINATE`; e lezione: **una sonda che misura la funzione invece del
prodotto non è una verifica**.

## E11 · L'incidente delle junction — 09/12/2026
**Provato**: far girare i test nel worktree con due junction Windows verso i dati veri.
**Risultato**: `slaves integrate` ha rimosso il worktree **seguendo le junction** e ha svuotato i bersagli:
persi `.cache/` (1,3 GB di Trakt, DuckDB TMDB, MovieLens) e `collocatore/` locale. Ripristinati dal mate
`assi-canone`, `kw-tfidf`, `keyword-bambini` e il campione Trakt da 180 utenti. I 4.452 utenti Trakt non sono
ricostruibili (Trakt risponde **403** sulla cronologia pubblica) → 26 test ora skip dichiarati (ticket 11).
**Verdetto**: mai junction dentro un worktree da integrare; rimuoverle **prima** di `integrate`.
