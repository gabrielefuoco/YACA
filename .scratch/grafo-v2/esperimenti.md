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

## E12 · Lo stato dopo 03+04a+06+07+12 (09/12/2026)
**Cosa c'è dentro main**: Correlation Clustering (03), mini-righe per `loved`/`liked` isolati (04a), rarità per
coorte d'età + `Q` asimmetrico + popolarità calibrata per utente (06), naming a tre regole sulla testa
(`NAMING_KW_TOP_TITOLI = 8`) (07), pre-merge delle saghe (12), fusione dei rami (13).

**Come**: banco v2, 40 casi, artefatti di produzione; e la sonda `righe_vere.py` sul profilo reale.

| configurazione | rec320 | recCom | ndcg2d | testa | popJSD | coesione | badP | righe |
|---|---|---|---|---|---|---|---|---|
| **baseline precedente** (E06) | 22,28% | 19,96% | 0,1423 | 35,7% | 0,0275 | 0,183 | **68,5%** | 13,7 |
| **main nuovo** | **23,35%** | **23,27%** | **0,1597** | **43,6%** | **0,0133** | **0,314** | **7,3%** | 14,1 |
| RAND-CLUST (controllo) | 20,87% | 20,71% | 0,1216 | 43,1% | 0,0137 | 0,027 | 91,9% | 14,1 |
| POP-ONLY (controllo) | 21,77% | 21,10% | 0,1355 | 97,1% | 0,306 | 0 | 0% | 16,0 |

**Verdetto**: meglio della baseline **su ogni asse**. In particolare `slot-testa` 43,6% contro il 44,8% che gli
utenti guardano davvero: la calibrazione per utente sta facendo esattamente il suo mestiere (E02), dove il γ
globale sbagliava. `pop_jsd` dimezzato. Le righe con una coppia estranea: da due su tre a una su quattordici.

**Le righe del profilo reale** (film): `Marvel · Dal fumetto` (Avatar 2 e 3 **insieme**: il pre-merge funziona)
· `Animazione 3D` · **`Neo-noir`** (AHX + Léon → Lock & Stock, I soliti sospetti, Seven, **Fight Club, Pulp
Fiction**, Snatch, Blow) · `Perché hai amato Chien 51` · **`Perché ti è piaciuto Oppenheimer`** (Tenet,
Interstellar, EEAAO, Babylon, I due papi, Green Book). Serie: `Sitcom` · `Dal fumetto · Supereroi` ·
**`Perché hai amato Robin Hood`** (King & Conqueror, I pilastri della Terra, Spartacus, Outlander, Domina) ·
`Perché ti è piaciuto Avatar - La leggenda di Aang`.

**Le tre righe che il proprietario contestava, risolte**: Harry Potter è uscito dalla riga con AHX/Léon (ora
`Neo-noir`, pura); `Oppenheimer` ha una riga sua e non è più mescolato agli Avatar; `Alex Cross` è uscito dalla
riga di Robin Hood (ora solo medioevo).

**Difetto che resta, ed è una decisione di prodotto**: la riga `Animazione d'autore` (La tomba delle lucciole,
Paprika, Il ragazzo e l'airone) **viene calcolata e poi svuotata** dal filtro `anime: "exclude"` del modo
`film`: i film d'animazione sono marcati `ANIME`. Con il filtro spento esce allo slot 1. Opzioni: (a) nel modo
`film` escludere gli anime **serie** e non i film d'animazione; (b) considerare l'animazione una modalità a sé;
(c) lasciare com'è e dichiarare che nel modo `film` l'animazione d'autore non compare.

## E13 · Il namespace `ANIME` era rotto, e spiegava la riga dell'animazione (10/12/2026)
**Provato**: leggere il codice di `canon.metadati()` dopo la segnalazione del Senior (§0.1): un solo `set()`
di id TMDB in cui finiscono le liste **film** e **serie**, applicato a entrambi i Parquet.
**Risultato**: 2.361 film marcati `ANIME`, di cui solo una minoranza veri; **2.242 falsi positivi**, 876 per
collisione con l'id di una *serie* anime. *The Social Network*, *I Tenenbaum*, *Monster House* risultavano
anime. Nel modo `film` (`anime: exclude`) quei film venivano **esclusi**; nel modo `anime` (`only`) venivano
**inclusi**. Un filtro al contrario, in silenzio, per mesi.
**Secondo difetto, trovato ricostruendo**: `themoviedb_id` in `anime-list-mini.json` è `{'movie': [128]}` —
il valore è una **lista**, e `_parse_anime_id` si aspetta uno scalare: dopo il primo fix i film anime
flagati erano **0**. Il file però distingue già il medium con la **chiave del dict**.
**Verdetto**: due insiemi separati + gestione delle liste. Misurato **prima → dopo**: film `ANIME`
**2.361 → 699**, falsi positivi `False`, veri (`La tomba delle lucciole`, `Paprika`) `True`. L'artefatto è
stato ricostruito **in locale** (il mate impiega troppo, indicazione del proprietario) e caricato.

**La riga dell'animazione**: il cluster produce *Totoro, La città incantata, Tokyo Godfathers, Perfect Blue* —
tutti anime **veri**. Quindi il filtro la uccideva legittimamente: la decisione non era un bug, ed è stata
presa (riga ad hoc per i film anime, mai mescolati ai live-action).

## E14 · Naming stabile e righe watchlist (10/12/2026)
**Provato**: togliere le keyword strutturali dalla mappa tematica (`sequel`, `based on novel or book`, …),
ancorare il nome ai semi, deduplicare dopo la selezione; dare alle righe 100% `library` un tetto, un rango
più basso e il copy «Dalla tua lista».
**Risultato**: la riga blockbuster passa da `Seguiti` a **`Cyberpunk & Futuro distopico`** e il nome **non
cambia più** quando si muove `WATCHLIST_QUOTA_MAX` (0,25 → 0,15) — prima cambiava, ed era la fragilità
misurata. Zero nomi duplicati. Le righe 100% watchlist hanno `solo_watchlist = true`, e il fallback dice
«Dalla tua lista: X e Y».
**Verdetto**: fatto e verificato sul profilo reale. **Non integrato**: il merge a mano con il fix anime è
andato in conflitto su due punti di logica e due test (calibrati sul ramo pre-merge) sono caduti. Il ramo è
stato tenuto (`activity/grafo-nomi2-…`), non forzato: si rifà come rebase sul main nuovo, che è la lezione
di E10 (non si integra ciò che non si è verificato).

## E15 · Cosa impariamo sulla ricostruzione degli artefatti (10/12/2026)
Il tentativo di ricostruire `metadati-canone.npz` **sul mate** è stato abortito per timeout (indicazione del
proprietario: i job complessi di creazione del grafo sul mate sono troppo lenti). Nel frattempo il comando
aveva **rinominato** l'artefatto servito (`metadati-canone.npz` → `.old`): se il container fosse ripartito in
quei minuti, il motore avrebbe degradato in silenzio. Ripristinato subito.
**Regola nuova**: le build di artefatto si fanno **in locale**; sul mate si carica solo il risultato, e il
rename dell'artefatto servito va fatto **solo quando il nuovo è pronto e verificato**.

## E16 · La potatura: il tema è già perso prima, non è il taglio top-16 (10/12/2026)
**Provato** (su indicazione del Senior §1, test da 2 minuti): quanti dei **top-20 vicini semantici** (coseno
TF-IDF delle keyword) di un titolo sopravvivono in `vicini-top100`, in `pota-32` e in `pota-16`; campione
casuale di 274 titoli del canone, artefatti di produzione.

| dove | sopravvive |
|---|---|
| `vicini-top100` (top-100 non potato) | **59,0%** |
| `pota-32` (ricavabile in 2 s da `vicini-top100`) | 31,5% |
| `pota-16` (quello servito) | **23,0%** |

**Verdetto: non si ricostruisce il grafo, e non serve alzare `pota`.** Il taglio top-16 costa **8,4 punti**
di vicinato semantico; il **41,0%** del tema è già perso **prima**, dentro il top-100 prodotto dal mixer RRF.
Quindi il difetto non è la potatura: è che le co-visioni pesano più di `KWSEM` nella fusione, e per
correggerlo bisognerebbe ricostruire — l'opzione che il Senior stesso giudica ad alto rischio.
Conseguenza operativa: il grafo risponde legittimamente «chi guarda questo guarda anche quello». Se si vuole
il tema, la strada a costo zero è un **riordino semantico confinato al bacino PPR** (`rerank_semantico_bacino`,
+1-2 ms, zero artefatti), da misurare sul banco con `ilsc_8` — non una ricostruzione.

## E18 · Il 45% di nomi duplicati: scomposto, era per metà un artefatto della metrica (10/12/2026)
**Provato** (la diagnostica che il Senior chiede in §1): per ogni coppia di righe con lo stesso nome, il RBO
tra i loro top-20 titoli, il medium, la fonte del nome. 60 utenti Trakt, artefatti di produzione.

| | codice vecchio (pre-v3) | **codice attuale** |
|---|---|---|
| coppie omonime | 234 | **45** |
| di cui **stesso medium** | 54,7% | **0,0%** |
| RBO mediana fra le omonime | 0,000 | 0,000 |
| coppie con RBO ≥ 0,25 | **0,0%** | **0,0%** |
| fonti | keyword/keyword 94% | keyword 26 · tassonomia 10 · miste 9 |

**Verdetto**: le due domande del Senior hanno una risposta sola. (a) **Non è ridondanza**: RBO mediana 0,000,
nessuna coppia sopra 0,25 — le righe sono diverse e hanno preso la stessa etichetta. (b) **Il fix del naming ha
già risolto i duplicati nello stesso medium** (54,7% → **0%**): le 45 coppie che restano sono **tutte
film+serie**, e non si vedono mai insieme perché ogni richiesta è di un medium solo.
**Conseguenza sulla metrica**: `name_dup_rate` va contata **per medium**; com'era (per profilo, su entrambi i
medium) misurava un difetto che in produzione non esiste. Il 45% dell'handoff 3 era metà vecchio codice e metà
metrica sbagliata.

## E19 · BASELINE DI RIFERIMENTO (10/12/2026) — da qui in poi si confronta solo con questa
`provenance: artefatto_sha=095b39235ee9b0d4 · metadati_sha=a8322faac45602a7 · ricetta_sha=e5ec3f29a477fc41`
Canone 76.497 · **200 casi (dev 100 / test 100)** · cap 320 posti · artefatti di produzione, `UTENTI=100`.

| configurazione (profilo completo) | rec320 | ndcg2d | efd_20 | testa | popJSD | coes | badP | ilsc8 | dup% | kw/tx/fb | righe | sg90 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| riferimento: tutto spento | 21,32% | 0,1474 | 0,0113 | 44,1% | 0,0205 | 0,349 | 4,1% | **0,117** | 0,0% | 40/13/47 | 13,6 | 7 |
| **produzione** | **22,06%** | **0,1509** | 0,0117 | 45,0% | 0,0189 | 0,348 | **4,1%** | 0,099 | **0,0%** | 39/14/47 | 13,5 | 1 |
| + watchlist simulata | 22,20% | **0,1520** | 0,0114 | 47,3% | 0,0189 | 0,350 | 4,4% | 0,099 | 0,0% | 41/15/44 | 13,9 | 1 |
| POP-ONLY (controllo) | 20,50% | 0,1301 | 0,0083 | 97,7% | 0,3077 | 0 | 0,0% | 0,018 | — | — | 16,0 | 4 |
| RAND-CLUST (controllo) | 20,69% | 0,1239 | 0,0104 | 44,3% | 0,0131 | 0,032 | 93,8% | 0,050 | — | — | 13,5 | 1 |
| SHUFFLED-SLOTS (controllo) | 22,06% | 0,1247 | 0,0098 | 45,0% | 0,0189 | 0,348 | 4,1% | 0,099 | — | — | 13,5 | 1 |

**Verdetto — la ricetta batte tutti e tre i controlli su ciò che conta:**
- `ndcg_2d` 0,1509 contro **0,1247** di SHUFFLED-SLOTS (+21%): l'ordinamento degli slot **adesso conta**, prima non contava.
- `rec320` 22,06% contro **20,69%** di RAND-CLUST (+1,37 pp) e 20,50% di POP-ONLY.
- `badP` **4,1%** (target < 5%) e coesione **0,348** (target > 0,30): i due criteri del ticket 03 sono passati.
- `dup%` **0,0%**: contata per medium, conferma che il 45% era metà codice vecchio e metà metrica (E18).
- `ilsc8` 0,099 contro **0,050** del controllo: la testa delle righe ha un filo semantico doppio del caso.

**Il trade-off da guardare**: il «riferimento tuttopento» ha `ilsc8` **0,117 > 0,099** della produzione. Cioè rarità per età + calibrazione **comprano** `ndcg_2d` e `pop_jsd` e **pagano** un po' di coerenza semantica. È esattamente lo spazio in cui deve lavorare il riordino semantico (`η`), e il criterio del Senior — `ilsc8` su, `ndcg_2d`/`rec320` non giù — è ora misurabile contro questa tabella.

**La riga di base per i confronti**: `rec320 22,06% · ndcg2d 0,1509 · badP 4,1% · coes 0,348 · ilsc8 0,099 · righe 13,5`.

## E20 · Il paracadute dei profili corti al posto di `RESIDUI_*` (10/12/2026)
Il Senior ha demolito la mia lettura del §4: il `+0,0029` non era merito del ri-clustering, era un **bug**.
Su un profilo corto, dopo i cluster primari restano 2–7 semi; richiamando `clusters()` su quel
sottoinsieme, `is_tiny_profile` (`n_seeds < 8`) **scattava per sbaglio**, portava `min_cluster_size` a 1 e
creava righe singleton da un seme `watched`. E il ticket 04a (mini-righe solo `loved`/`liked`) è **inerte sul
banco Trakt**, dove tutti i semi sono `watched`: `RESIDUI_*` era la porta di servizio accidentale.

**Provato**: esteso esplicitamente il blocco 04a con una regola dichiarata — se il profilo ha prodotto meno di
`MINIRIGHE_FLOOR_RIGHE` (=5) righe, anche i semi `watched` isolati (**mai `library`**) ricevono una mini-riga
`"Perché hai visto X"`, con priorità dopo `loved` e `liked`. Nessuna seconda chiamata a `clusters()`.

| profilo corto (100 utenti Trakt, dev, 99 casi) | senza | **con paracadute** | Δ |
|---|---|---|---|
| `rec320` | 12,27% | **13,75%** | **+1,48 pp** |
| `ndcg_2d` | 0,1233 | **0,1307** | **+0,0074** |
| `ilsc_8` | 0,085 | 0,089 | +0,004 |
| `badP` | 1,2% | 0,7% | −0,5 |
| righe | 4,3 | **6,1** | +1,8 |
| coesione | 0,316 | 0,221 | −0,095 |
| `efd_20` | 0,0294 | 0,0213 | −0,0081 |

**Verdetto**: **+0,0074 di `ndcg_2d` è 2,5 volte il guadagno che il vecchio `RESIDUI_*` millantava** (+0,0029),
senza bug, senza `clusters()`, senza mai servire un singleton `library`, e **con il profilo pieno intoccato** —
verificato: la guardia `len(chosen) < 5` non scatta mai lì, e la riga di produzione sul profilo completo è
identica (22,20% / 0,1520 con watchlist simulata, come in E19).
Il costo è la **coesione** (0,316 → 0,221): su un profilo corto con 4–6 righe la coesione è rumorosa *per
costruzione*, e `badP` migliora comunque (1,2% → 0,7%). Da guardare, non da ignorare.

## E21 · Blind A/B generato (10/12/2026) — non giudicato, ma ha trovato due bug veri
`--blind-ab-only`, 5 profili fissi, chiave in coda. Output: `%TEMP%\blind-ab-2026-12-10.md`.
Il giudizio qualitativo è del proprietario e **non è stato dato**. La lettura ha però trovato tre cose:

1. **BUG — stesso titolo due volte nella stessa riga**: `Perché hai visto L'amante -> Lolita, Indocina,
   **Lolita**, Il nome della rosa, …`. Presente in **entrambe** le varianti: `_diversifica_titoli` non
   deduplica per `key` su questi percorsi.
2. **BUG — il seme dentro la propria mini-riga**: `Perché hai visto Cashback -> **Cashback**, Rotto, …`.
   Il PPR da un seme ritorna il seme; il blocco 04a esclude le righe *scelte* (`seen_catalog_ids`), non
   il seme della mini-riga stessa.
3. **LA METRICA È TARATA MALE, non il prodotto**: 6 righe hanno `coh = 0,00` e almeno una è ottima a
   occhio (`Perché hai visto Inception -> Interstellar, The Prestige, Shutter Island, Sopravvissuto,
   Ex Machina`). La coesione è il coseno TF-IDF medio **sulle keyword**: una mini-riga da un solo seme
   non ha keyword condivise per costruzione, quindi vale 0 sempre. **Non usare `coesione` come proxy di
   qualità sulle mini-righe**, e se entra in un criterio di promozione va ristretta a `|C| ≥ 2`.
   Questo spiega anche il «costo 0,316 → 0,221» di E20: su un profilo corto, dove le mini-righe sono 6
   su 7 righe, la coesione media misura soprattutto quante mini-righe ci sono.

## E21-bis · I due difetti corretti, e la coesione di E20 era un artefatto (10/12/2026)
**La correzione del Senior sui numeri di E20** (tutti e due i «costi» del paracadute erano aritmetici):
- **coesione** −0,095: una mini-riga da 1 seme ha `C(1,2) = 0` coppie, quindi la sua coesione **non è
  definita**, non è 0. Mettendola a 0 nella media di profilo esce esattamente `0,316 × 4,3/6,1 = 0,2227
  ≈ 0,221`: **la coesione dei cluster veri non si è mossa di un millesimo**. Ora `mean_cohesion` è
  ristretta ai `|C| ≥ 2`.
- **`efd_20`** −0,0081: il denominatore era `len(righe) · col_k`, cioè i posti *serviti*: aggiungere
  1,8 righe (+42% di denominatore) schiaccia il numero meccanicamente. Stesso errore della vecchia recall
  senza budget fisso. Ora normalizzato sul **budget fisso** (`max_righe · col_k`), come `idcg_2d`.
→ **Il paracadute è un guadagno pulito su tutta la linea** (+1,48 pp recall, +0,0074 ndcg, +0,004 ilsc8,
−0,5 pp badP) e non aveva alcun costo nascosto. Ero io a leggere male.

**I due difetti del Blind A/B, corretti** (guardie in `_diversifica_titoli`, tre, a costo zero e attive
anche senza `COLL`/`DIR`): stessa `key` mai due volte; due titoli con lo **stesso nome normalizzato** non
possono stare entrambi nei primi 20 slot (Lolita 1962 vs 1997 hanno `tmdbId` diversi e passavano);
il **titolo del seme** non può comparire tra i serviti (Cashback 2004 → 2006).
Verifica sul Blind A/B rigenerato: `Lolita, Indocina, Lolita` → **0 occorrenze**; `Perché hai visto
Cashback -> Cashback, …` → **0**; ora è `-> Rotto, Metro Manila, Le mele di Adamo, …`.
**Trappola pagata**: il primo tentativo non funzionava perché nel ciclo di emissione `titolo_seme` è una
variabile **stale** (l'ultima del ciclo precedente, non quella della riga): il seme si ricava dal nome
della riga, e l'ho scritto nel codice perché non ricapiti.

## E22 · Il Blind A/B v6 giudicato: **A 6 – B 3**, e il protocollo era cieco solo sulla carta (11/12/2026)
Primo giudizio qualitativo umano della sessione. `A` = produzione (`cap + rarita 0.50`), `B` = tutto spento.
**6–3 per A.** Il guadagno principale è l'**abbattimento della saturazione da franchise**: spariscono i 5
*One Piece*, i 5 *007*, i 4 *Ben 10* e 3 *Captain America*, i 3 *Harry Potter* e 5 *Fast & Furious*, i 3
*Insidious* e 3 *Futurama*. E liberando gli slot occupati dai seguiti **emergono titoli migliori in coda**
(*Brazil* in Distopia, *The Poughkeepsie Tapes* in Found footage, *The Substance* in Horror).

**Il protocollo non era cieco.** Con salt `exp-2026-12-11-v6` **9 hash su 9 sono usciti dispari**: A era
sempre il candidato nuovo (1 possibilità su 512, ed è capitata). Il lancio di moneta indipendente per
profilo non garantisce l'equilibrio. Ora l'assegnazione è **bilanciata** (profili ordinati per hash del
salt, A/B alternati): 50/50 garantito per qualunque salt, imprevedibile senza. Test che lo verifica su 5 salt.

**Le tre regressioni di A, in ordine di danno:**
1. **Il cap anti-franchise colpisce anche le righe che *sono* un franchise** → intrusi palesi: *Lanterns* e
   *A Knight of the Seven Kingdoms* dentro `Marvel · Dal fumetto`, *Jurassic World* dentro `Supereroi ·
   Dal fumetto`, *Matrix* dentro `High fantasy`. Il cap deve essere **esente quando il franchise coincide
   con l'etichetta della riga**.
2. **Etichette forzate su cluster a bassa coerenza**: *Commedia romantica* su *Haider* e *Omkara*
   (`coh=0.19`), *Distopia* su *The Raid 2* / *John Wick*, *Storie vere* su *Wrath of Man*, *Arti marziali*
   su *Stargate*. Il fallback `Perché hai visto…` era più onesto. Serve una soglia di coerenza minima
   **e** di copertura (quanti titoli serviti condividono la keyword) prima di promuovere un'etichetta.
3. **Fragilità sui profili corti/specifici**: su 22 semi, ridondanza + rarità svuotano i candidati ad alta
   affinità e il rumore emerge prima.

**Difetti comuni a entrambi** (non sono regressioni di A, sono debiti): righe cross-media secondarie a
`coh=0.00` (*Sitcom (film)* → *Al di là dei sogni*), errori di tassonomia a monte (anime sportivi →
*Documentari sportivi*, *Il Signore degli Anelli* → *Cyberpunk*), e franchise senza `collection_id` unica
(i 4 corti *Irripetibili Marvel* restano).

## E23 · Una matrice sola per diffusione e clustering: **la normalizzazione lineare vince** (11/12/2026)
Il proprietario ha chiesto: *"sei sicuro che normalizzando sia meglio? per i risultati singoli"*. Non lo ero, e
aveva ragione lui: la mia proposta era ingenua. Il grafo è **piatto** (misurato su 76.497 righe: il 1° vicino
pesa il **3,6%** della riga, i primi 16 il **33,5%**, i vicini 17-100 il **66,5%**). Il `pota16` non "affila":
**tronca** un grafo che non ha picchi, e poi rinormalizza su 16 — il vicino forte passa da 3,6% a 6,25% per
effetto della potatura, non di un parametro.

Ho proposto uno sharpening `w^γ` con γ>1. **Sbagliato.** Misura su dev, 60 utenti, `--no-short`:

| transizione | rec320 | ndcg2d | testa | popJSD | ilsc8 | badP |
|---|---|---|---|---|---|---|
| **pota16, γ=1 (in produzione)** | 23,09% | 0,1588 | 42,3% | 0,0168 | 0,098 | 4,0% |
| **top-100, γ=1 (lineare)** | **24,30%** | **0,1769** | **46,7%** | **0,0162** | **0,115** | 4,0% |
| top-100, γ=2 (la mia idea) | 23,68% | 0,1702 | 44,9% | 0,0154 | 0,107 | 3,9% |
| top-32, γ=2 | 23,37% | 0,1686 | 43,9% | 0,0151 | 0,106 | 3,9% |

**La lineare batte tutto**: `rec320` **+1,21 pp**, `ndcg_2d` **+11,4%**, `ilsc_8` 0,098 → **0,115** (era il
livello che il Senior chiedeva: ≥0,115, e ora c'è senza nessun rerank semantico), `pop_jsd` migliore,
`badP` invariato. Lo sharpening non serve: **serviva solo smettere di buttare il 66,5% della massa**.

**Lezione**: `γ` era un parametro inventato per risolvere un problema che non esisteva. Il difetto era a
monte — la potatura — e nessun esponente lo compensa. La cosa onesta era provare prima la variante
banale (γ=1) e solo dopo aggiungere manopole.
**Da verificare prima di adottarla**: picco RSS con la transizione a 7,6M archi (~90 MB) *più* la
`vicini-top100` (307 MB) nello stesso container da 512 MB. Se sfonda, k=64 è il compromesso.

## E23-bis · Confermato a UTENTI=100, e ci sta in memoria (11/12/2026)
Stesso confronto su **100 utenti (dev)**, protocollo completo (strati e watchlist inclusi):

| transizione | rec320 | ndcg2d | testa | popJSD | ilsc8 | badP | ridond. |
|---|---|---|---|---|---|---|---|
| `pota16` (produzione) | 23,66% | 0,1642 | 43,0% | 0,0164 | 0,097 | 4,1% | 3,7% |
| **`top100` lineare** | **25,12%** | **0,1801** | **47,3%** | 0,0176 | **0,114** | 4,2% | 5,7% |

- `rec320` **+1,46 pp** · `ndcg_2d` **+9,7%** · `ilsc_8` **+0,017** (0,097 → 0,114).
- `slot_testa` 43,0% → **47,3%** contro il futuro reale 44,8%: per la prima volta **lo superiamo** invece di
  inseguirlo. Da tenere d'occhio: sopra il 47% il rischio è servire "ciò che è popolare", non ciò che è giusto.
- Costo dichiarato: **ridondanza 3,7% → 5,7%** (più vicini = più ripetizioni tra righe) e `pop_jsd` appena
  peggiore. Nessuno dei due tocca i criteri di accettazione (badP 4,2%, coesione 0,329).
- **Memoria: 321 MB di picco con transizione (7,6M archi) + `vicini-top100` caricate insieme, su 512 MB.**
  190 MB di margine: la ragione per cui esistevano due artefatti non c'è più.

**Adozione (non eseguita, di proposito)**: `prepara.py` produce `v47-transizione-pota100-lineare.npz` con
provenienza; si punta `YACA_TRANSIZIONE_PATH` al nuovo file **dopo** aver verificato che il servizio si avvii
e serve; **poi** si dismette `pota16`. Non si rinomina né si sovrascrive l'artefatto servito prima della
verifica — è la trappola già pagata il 09/12 (artefatto rinominato `.old`, degrado silenzioso).

## E24 · Il caso Avatar non si riproduce: il bug è a monte del clustering (11/12/2026)
Prova in isolamento con gli artefatti veri, semi = i due Avatar e nient'altro:

```
--- soli 2 Avatar (76600+83533), entrambi loved
   Cyberpunk & Futuro distopico   miniriga=False   titoli=20      ← UNA riga sola
--- 2 Avatar + 5 altri
   Cyberpunk & Futuro distopico   miniriga=False                    ← ancora una, con gli altri in righe separate
   Perché hai visto Oppenheimer, Interstellar  miniriga=False
   Perché hai visto American History X         miniriga=True
   Perché hai visto La tomba delle lucciole    miniriga=True
```

**I due Avatar stanno insieme.** Nel profilo reale, invece, la cache di produzione ha due cataloghi
distinti (`yaca_76600_movie` 60 titoli e `yaca_83533_movie` 20). Quindi il difetto **non è nel clustering**:
con quei semi, `cluster_correlation` li unisce.

Dove guardare adesso: **la pipeline app → grafo**. Ipotesi in ordine di probabilità:
1. i due titoli non arrivano nella **stessa richiesta** (una riga per seme, o seme aggiunto dopo la cache);
2. la riga che li conteneva è stata **scartata** dalla selezione e il seme è caduto nel paracadute;
3. l'app materializza un catalogo **per seme** e ne chiede la riga separatamente.

**Nota di metodo (trappola pagata anche questa)**: nel primo script ho stampato i `seeds_indices` come se
fossero righe del canone, mentre sono **posizioni nella lista dei semi** (lo dimostra il blocco mini-righe,
che confronta `i in semi_in_chosen` su `range(len(chiavi))`). Le etichette dei semi in quell'output sono
quindi sbagliate; la struttura — una riga sola — è quella giusta.

## E25 · Avatar: due ricostruzioni, nessuna riproduzione. Serve strumentare (11/12/2026)
**Ipotesi testata**: `_staple_diet_split` riparte i cluster con `θ' = θ + 0,05 = 0,19`, e la coppia Avatar
(`S = 0,1821`) ci passa sopra: entra col cluster a θ=0,14, poi si spezza. I numeri tornavano al millesimo
(0,1821 > 0,16 guardia, < 0,19 split).

**Prova 1** — 60 semi = i titoli **della sua riga reale** (dalla cache): 6 righe, nessuna da 20, nessun orfano.
**Prova 2** — gli stessi + `movie:83533` come `loved`: 5 righe, il seme viene **assorbito** in
«Fantascienza d'invasione», nessuna mini-riga.

**Quindi l'ipotesi è smentita su queste ricostruzioni**, e non va scritta come se fosse vera. Cosa resta
diverso fra le mie prove e la produzione:
- il profilo vero (589 semi, tipi reali `library`/`watched`/`loved`), che non è recuperabile: **l'app prende i
  semi da Trakt a ogni richiesta**, non li conserva sul server (Redis ha solo `recommendation_cache:*`);
- il contesto `modo_generale`, dove l'app fa **due richieste** separate (movie e series) e i `catalog_id`
  arrivano dal grafo.

**Come si chiude**: strumentare, non indovinare. Un flag `YACA_DEBUG_CLUSTER=1` che, per una richiesta,
scriva in log: numero di semi, cluster con dimensioni, esiti di `_staple_diet_split`, righe servite con il
loro `catalog_id` e `seeds_indices`. Una riga di codice, un riavvio, una richiesta reale: da lì il caso si
vede invece di dedurlo. **Tre ricostruzioni sintetiche di fila hanno sbagliato tutte** — è il segnale che il
metodo giusto non è un'altra ricostruzione.

## E26 · Avatar: **riprodotto** con i semi veri, e non era lo split staple-diet (11/12/2026)
Semi ricostruiti dal database di produzione (MongoDB `yaca`): **22 visioni** (`WatchHistory`, tutte `source:
trakt`, segnale `watched`) + **80 item di libreria attivi** (`UserLibraryItem`, 155 dei 235 sono `removed`)
= **39 semi** che entrano nel canone. Eseguito `scaffali` con quelli:

```
=== movie: 5 righe
   yaca_76600_movie  Supereroi                              tit=60  mini=False  semi=2
   yaca_73_movie     Neo-noir                               tit=60  mini=False  semi=2
   yaca_83533_movie  Perché hai visto Avatar: Fuoco e ce…   tit=20  mini=True   semi=1
   yaca_1266798_movie Perché hai visto Chien 51             tit=20  mini=True   semi=1
   yaca_872585_movie  Perché hai visto Oppenheimer          tit=20  mini=True   semi=1
```

**Riprodotto esattamente come in produzione** (60 + 20). Ma il colpevole **non è `_staple_diet_split`**:
nessun cluster qui supera i 25 semi, quindi la valvola non scatta. Il fatto vero è che
`cluster_correlation` **ha isolato `movie:83533`**, e il paracadute dei profili corti (E20) gli ha dato la
sua riga da 20 — perché `len(chosen)=2 < MINIRIGHE_FLOOR_RIGHE=5`.

**Perché lo isola se `S = 0,1821 > θ = 0,14`?** Perché il Correlation Clustering è un'ottimizzazione
**globale**, non una decisione a coppie: massimizza `Σ (S_ij − θ)·x_ij` sotto i vincoli di triangolo. Il
margine della coppia Avatar è `0,1821 − 0,14 = **+0,042**`: un pelo sopra la soglia. Basta che 76600
abbia un arco positivo verso un nodo che sta meglio con un altro gruppo, e il MILP **sacrifica** quella
coppia per guadagnare di più altrove. Un legame al rango 1 reciproco con peso 3,77 nel grafo viene
trattato come un arco qualsiasi appena sopra soglia.

**Conseguenza sulla correzione**: non basta proteggere la coppia nello split (quello era il sospetto
sbagliato). La protezione va messa **dentro il clustering**: un vincolo che renda non-negoziabili le
coppie forti — legame reciproco al rango 1-3 nel grafo, oppure stessa `COLL`. È lo stesso rimedio che
avevo proposto come "A", ma applicato un livello più a monte.

**Nota di metodo**: il paracadute dei profili corti (E20) ha reso **visibile** un difetto che altrimenti
sarebbe stato silenzioso — il seme sarebbe semplicemente sparito. Il guadagno misurato in E20 (+0,0074 di
`ndcg_2d`) è reale, ma la sua prima conseguenza pratica è stata di esibire questo caso.

**Dato collaterale, sul modulo libreria**: `watchhistories` contiene 22 documenti in tutto il database, tutti
`source: trakt`, tutti `watched`; **nessun `loved` e nessun `liked` in tutta la collezione**. I segnali forti
da Stremio non arrivano.

## E27 · Clustering sul grafo: i due Avatar tornano insieme (11/12/2026)
Aggiunto `calcola_sim_grafo`: `S = symmetrize(W[semi][:, semi])`, simmetrizzato con il **massimo** (la
potatura top-100 rende gli archi direzionati), riportato su [0,1] dividendo per il **99° percentile** delle
coppie (i pesi del grafo sono illimitati: una scala assoluta non esiste). Selezionabile con
`CLUSTERING_METRICA` = `borsa` (storico) | `grafo`.

Stessi 39 semi reali del profilo, stesso θ = 0,14:

| metrica | righe film | i due Avatar |
|---|---|---|
| **borsa** (coseno borse, 100 dim) | 5 | `yaca_76600_movie` 60 tit. **+** `yaca_83533_movie` **20 tit. mini-riga** |
| **grafo** (pesi veri, p99) | 4 | **`yaca_83533_movie` 60 tit. semi=2** — una riga sola |

**I due Avatar stanno insieme, in una riga da 60 titoli e 2 semi.** Sparisce la mini-riga da 20 e sparisce la
riga duplicata. Il motivo è quello misurato in E26: sulla borsa la coppia vale 0,1821 con un margine di
**+0,042** su θ, e il Correlation Clustering — che ottimizza globalmente — la sacrifica. Sui pesi veri la
coppia vale **3,77 su un massimo di riga di 3,77** e non c'è niente da sacrificare.

**Da misurare prima di adottarla** (non fatto, deliberatamente): il banco completo su 100 utenti con
`CLUSTERING_METRICA=grafo` contro la baseline `e5ec3f29a477fc41` — `ndcg_2d`, `rec320`, coesione, `badP`,
righe. Il clustering sul grafo è più **fedele**, ma cambia la forma di tutte le partizioni: potrebbe servire
una θ diversa (la scala ora è relativa al p99 del profilo), e questo va deciso sui numeri, non a occhio.

## E28 · Clustering sul grafo su 100 utenti: righe molto più coerenti, ranking leggermente giù (11/12/2026)
Banco completo, **100 utenti dev**, stesso codice, cambia solo `CLUSTERING_METRICA`:

| metrica | rec320 | ndcg2d | testa | **coesione** | **badP** | ilsc8 | ridond. | righe |
|---|---|---|---|---|---|---|---|---|
| `borsa` (storica) | **23,59%** | **0,1639** | 42,9% | 0,330 | **4,1%** | **0,098** | **3,7%** | 13,7 |
| `grafo` (nuova) | 23,34% | 0,1603 | 44,7% | **0,426** | **0,1%** | 0,094 | 6,2% | 14,0 |

**È uno scambio, non un miglioramento netto**, e va letto così:

- **guadagno grosso sulla coerenza**: `badP` **4,1% → 0,1%** (le righe con una coppia pessima passano da una ogni
  24 a una ogni 1000) e coesione **+29%** (0,330 → 0,426). È esattamente l'obiettivo dichiarato del progetto —
  «interessi coesi, non medie di semi lontani» — e il caso Avatar lo dimostra in miniatura.
- **costo piccolo ma reale sul ranking**: `ndcg_2d` −0,0036 (−2,2% relativo), `rec320` −0,25 pp.
- **costo sulla ripetizione**: ridondanza 3,7% → 6,2%. Righe più coese = stessi titoli che ricompaiono in più
  righe. Da guardare, non da ignorare.

**Decisione: non presa.** Non sta a me stabilire se −0,0036 di `ndcg_2d` valga `badP` 4,1% → 0,1%: la
metrica di ranking misura "indovina il futuro", `badP` misura "la riga ha senso". Il progetto nasce per la
seconda, ma il primo è ciò che si misura sul banco da otto giorni.
**Prima di adottarla** varrebbe una prova con θ ritarata: la scala ora è relativa al p99 del profilo, e
θ = 0,14 è stata scelta su una scala diversa. Un punto di θ in più o in meno sposta l'equilibrio fra i due
lati di questo scambio, e non l'ho esplorato.

**Nota**: lo slave `storia-segnali` ha prodotto il report (§E26) e poi è uscito con codice 1 — la sua
verifica finale non è passata. Il contenuto del report è stato usato; la sua worktree va scartata.

## E29 · Diffusione a 2 passi: risolve la frammentazione ma rompe la coerenza (11/12/2026)
Il problema vero, misurato sui 41 semi reali del profilo: **64 coppie su 820 hanno un arco diretto (7,8%)**.
Non era la normalizzazione (p99→p90→p75→mediana→rank: isolati 27→19→18→17→18, `max` sempre 3): è che il
grafo diretto non collega i titoli di un profilo eclettico.

Aggiunta `calcola_sim_diffusione`: `H = W_norm[semi] @ W_norm`, `S = coseno fra le righe di H`.

**Sul profilo reale funziona:**
| metrica | coppie ≥ θ | cluster | isolati | max |
|---|---|---|---|---|
| grafo (1 passo) | 13 | [3,3,2,2,2,2] | **27** | 3 |
| **diffusione (2 passi)** | **133** | [9,8,5,4,3,3,2,2] | **5** | **9** |

**Sul banco a 100 utenti no:**
| metrica | rec320 | ndcg2d | coes | **badP** | ilsc8 | righe |
|---|---|---|---|---|---|---|
| borsa | 23,59% | 0,1639 | 0,330 | 4,1% | 0,098 | 13,7 |
| **grafo (1 passo)** | 23,34% | 0,1603 | **0,426** | **0,1%** | 0,094 | 14,0 |
| diffusione (2 passi) | **24,30%** | **0,1758** | 0,217 | **51,8%** | 0,110 | 12,3 |

La diffusione ha **il miglior ranking di tutte** (`rec320` 24,30%, `ndcg_2d` 0,1758) e il miglior `ilsc_8`
(0,110) — perché unisce più semi per riga — ma **`badP` 51,8%**: **metà delle righe contiene una coppia
pessima**. Due passi uniscono tutto ciò che condivide un vicino, e su un grafo che collega blockbuster tra
loro questo significa unire *Oppenheimer* e *Totoro*.

**Verdetto**: la diffusione non è la metrica giusta da sola. La riga è un interesse, e a due passi tutto
diventa affine a tutto. Resta però l'osservazione che l'ha motivata — **27 semi isolati su 41** — che è un
difetto reale e va risolto senza rompere le righe.

**Prossimo tentativo (non fatto)**: ibrido. Clustering a **1 passo** (preciso, `badP` 0,1%) e poi, per i soli
semi rimasti isolati, un aggancio al cluster più vicino **solo se** la similarità a 2 passi supera una soglia
alta. Così si recuperano gli orfani senza fondere il resto.

## E30 · `badP` è fragile: il minimo condanna la riga, e il percentile va sugli archi positivi (11/12/2026)
Domanda del proprietario: *«badP come viene misurato? magari la metrica usata è il problema»*. Verificato:
`badP` = % di righe la cui **coppia peggiore** (coseno-borsa fra i semi) sta sotto **0,03** — un **minimo**
contro una **soglia fissa**.

Due difetti reali:
1. **Il minimo è la statistica più fragile**: una sola coppia debole condanna la riga intera. Con righe da 9
   semi (diffusione) ci sono 36 coppie; con righe da 2, una sola. `diffusione` 51,8% e `grafo` 0,1% **non
   sono confrontabili** su questo numero, perché misurano righe di dimensioni diverse.
2. **Soglia fissa su scale diverse**: 0,03 significa cose diverse su una borsa (0-1, addensata) e su pesi
   normalizzati al p99.

**Non è però circolare**: la coesione è sempre calcolata con `calcola_sim_affinity` (la borsa),
indipendentemente da `CLUSTERING_METRICA`. È un yardstick esterno — ma è *il* yardstick che abbiamo bocciato
sul caso Avatar (0,18 su due film della stessa saga).

**Tentativo e bocciatura**: sostituito il minimo con "la coppia peggiore sotto il 20° percentile delle coppie
del profilo". Misurato: `borsa` → **badP 0,0%**. Motivo: la distribuzione delle coppie di un profilo è fatta
al **92% di zeri** (nessun arco), quindi il 20° percentile vale 0 e nessuna riga è più "bad". Regola
ripristinata; il percentile resta calcolato (`c[2]`) ma **va calcolato sui soli archi positivi** per avere un
senso.
**Stato**: la misura di `badP` è dichiarata inaffidabile per confrontare metriche che producono righe di
dimensioni diverse. Da rifare prima di qualunque decisione su `CLUSTERING_METRICA`.

## E31 · Con una misura decente di `badP`, vince la metrica VECCHIA (11/12/2026)
`badP` ricalcolato sul **percentile della coppia peggiore fra i soli archi positivi** del profilo (sotto il
20° = riga bad), invece del minimo contro la soglia fissa 0,03. 60 utenti dev, stessa transizione
(`pota100-lineare`), cambia solo `CLUSTERING_METRICA`:

| metrica | rec320 | ndcg2d | testa | coes | **badP** | ilsc8 | ridon |
|---|---|---|---|---|---|---|---|
| **`borsa`** (storica) | **24,49%** | **0,1778** | 46,9% | 0,326 | **0,6%** | **0,115** | **5,3%** |
| `grafo` (accesa stanotte) | 23,37% | 0,1574 | 48,3% | **0,421** | 0,0% | 0,109 | 8,1% |

**Il colpo di scena è nel `badP`**: la `borsa`, che con la vecchia misura stava a **4,1%**, con una misura
robusta sta a **0,6%**. Il "guadagno" 4,1% → 0,1% che mi aveva convinto ad accendere `grafo` era in gran parte
**un artefatto della soglia fissa**: 0,03 su un minimo penalizza le righe grandi e dura su scale diverse.

Con una misura decente:
- **`badP` è quasi identico** (0,6% vs 0,0%): la coerenza non era il problema della borsa;
- **il ranking è nettamente a favore della borsa**: `rec320` **+1,12 pp**, `ndcg_2d` **+13%**, `ilsc8` 0,115 vs
  0,109;
- `grafo` vince solo su **coesione** (0,421 vs 0,326) e perde su **ridondanza** (8,1% vs 5,3%).

**Verdetto onesto**: la metrica `grafo` non è un miglioramento generale. Compra coesione e il caso Avatar,
paga ranking. **La `borsa` è la scelta migliore** su questi numeri, e il caso Avatar va risolto con una regola
**mirata** (vincolo duro su `COLL` / coppie al rango reciproco 1-3), non sostituendo la metrica di tutto il
sistema.

**Da correggere**: la scelta di stanotte (default = `grafo`) è stata presa su un `badP` artefatto. Va riportata
a `borsa`, e questo è il secondo parametro di questa sessione promosso da una metrica difettosa — il primo fu
γ, che era inutile.

## E32 · Ibrido: recupera orfani senza fondere le righe (11/12/2026)
`CLUSTERING_IBRIDO`: dopo il clustering a un passo, i semi rimasti isolati si agganciano al cluster più
affine **solo se** la similarità a **due passi** (diffusione) supera `CLUSTERING_IBRIDO_SOGLIA = 0,50`.
I due passi non toccano mai le righe già decise: agiscono solo sugli orfani.

Sul profilo reale (media film, `CLUSTERING_METRICA=grafo`):

| | righe | semi per cluster | mini-righe | semi dentro un cluster |
|---|---|---|---|---|
| senza ibrido | 4 | [2] | 3 | 2 |
| **con ibrido** | 4 | **[4]** | 3 | **4** |

**Recupera 2 semi su 41 raddoppiando il cluster** (da 2 a 4), senza creare righe nuove e senza fondere nulla
che il passo singolo avesse già deciso. Guadagno piccolo ma del tipo giusto: gli orfani hanno una casa.

**Non è ancora una prova**: (a) la soglia 0,50 è `INVENTATO` e non è stata esplorata — abbassandola si
recuperano più orfani ma si rischia il ritorno del problema della diffusione pura (unire Oppenheimer e
Totoro); (b) non è stato misurato sul banco a 100 utenti. Entrambe le cose vanno fatte prima di considerarlo
un miglioramento.

**La causa a monte resta**: 27 semi su 41 isolati nel profilo reale. L'ibrido ne recupera 2. Il resto è
frammentazione vera, e su quella il passo singolo non ha niente da agganciare.

## E33 · Gli orfani del profilo reale: il grafo non c'entra, e ci sono id sbagliati (11/12/2026)
Analisi dei semi isolati con nomi, anni, voti, vicini e tipo. TRE risultati.

**1. Il numero vero di orfani è molto più basso di quello che avevo detto.** Contando solo i semi che sono
**nel canone**: **9 film** e **30 serie** (non 20 e 63 — quel conto includeva semi fuori canone e doppioni).

**2. Il grafo NON è il problema.** Ogni orfano ha **100 vicini**, con pesi anche altissimi: *Harry Potter e la
pietra filosofale* `w=6,32`, *Avatar* 3,77, *La tomba delle lucciole* 2,65, *Léon* 2,20. Non sono titoli
freddi o sconosciuti.

**3. La causa vera**: `S` è calcolata **solo fra i semi del profilo**. Un titolo può avere 100 vicini forti e
restare isolato se **nessuno di quei vicini è a sua volta un seme**. È esattamente il caso del proprietario:
i suoi semi non sono vicini *tra loro*, e il clustering a un passo non ha nulla su cui unirli.

**4. ID sbagliati, trovati incrociando i nomi del DB con i titoli del canone:**
| chiave | nome nel DB | titolo nel canone |
|---|---|---|
| `tv:10` | Monster | **All in Good Faith (1985)** |
| `tv:295778` | Scrubs | **Scrubs (2026)** — e `tv:4556` è *Scrubs - Medici ai primi ferri (2001)*: stessa serie su due id |

**5. Doppioni nei semi**: `movie:12477` e `tv:94997` compaiono due volte (storia + libreria). `seeds.js` ha
`keepMostRecentSeed` e dovrebbe deduplicare — il mio script non lo faceva — ma va verificato che accada
davvero nel percorso servito.

**Conseguenza**: il rimedio non è una soglia più bassa sull'ibrido (che media su cluster di 2-4 membri e resta
cieco), ma **permettere il legame attraverso un intermediario non-seme**: due semi che condividono un vicino
forte devono poter stare insieme. È la diffusione, ma applicata come **regola di vicinato a un intermediario**
(un solo salto tramite un terzo titolo), non come similarità mediata su tutto il vicinato — che è ciò che ha
prodotto il `badP` 51,8% di E29.

## E35 · Leiden + spreading: **zero semi da soli**, e i gruppi sono quelli umani (11/12/2026)
Proposta del proprietario: matrice top-100 → spreading a un hop con decadimento → **Leiden** con risoluzione
tarata sul numero di semi. Provata su container usa-e-getta (`pip install leidenalg igraph`, non ancora
nell'immagine).

`S = W_sym[semi][:,semi] + α · (W_sym[semi] · W_sym[:,semi])`, normalizzata sul massimo, grafo pesato completo,
`leidenalg.RBConfigurationVertexPartition`, `seed=42`, γ cercato per bisezione sul target `comunità ≈ n/6`.

**Serie (28 semi) — α=0,3, γ=1,5 → 5 comunità, 0 semi da soli:**
```
[11] Elfen Lied, Avatar Aang, Code Geass, Berserk, Yu degli spettri, …
[ 6] House of the Dragon, Wonder Man, Alex Cross, Robin Hood, 22.11.63
[ 5] Hell Mode, Mushoku Tensei, Log Horizon, Skeleton Knight, Exiled Heavy Knight   ← isekai
[ 3] Scrubs 2001, How I Met Your Mother, Scrubs 2026                              ← sitcom
[ 3] NieR, Witch Hat Atelier, The Twelve Kingdoms
```

**Film (10 semi) — α=0,5 → 3 comunità, 0 da soli:** *Avatar 3 + Chien 51 + Masters of the Universe* (blockbuster
sci-fi recenti), *American History X + Léon* (cult '90), e un gruppo misto di blockbuster.

**Confronto con i gruppi fatti a occhio dal proprietario**: isekai, sitcom, cult '90 e blockbuster recenti
**coincidono**. L'unica divergenza è che Leiden fonde i suoi due gruppi anime ('90 dark e fantasy) in uno da 11.

**Lo spreading è indispensabile**: con **α = 0** Leiden produce 12 comunità con **7 semi da soli**. Con α = 0,3-0,5,
**zero**. È il primo approccio della sessione che non ha bisogno di un paracadute: Leiden assegna ogni nodo a una
comunità per costruzione.

**Da fare prima di adottarlo**: (1) `leidenalg`+`igraph` nel Dockerfile con versioni pinnate e seed fisso
(`pip` c'è, le wheel per py3.11 linux esistono); (2) sweep α×γ sul banco a 100 utenti con il metro nuovo
(`badP` a permutazione esatta + `catBadP` come verifica esterna); (3) sostituire il Correlation Clustering,
non affiancarlo.

## E36 · Ibriodo spento + vincolo COLL locale: gli Avatar tornano insieme (12/12/2026)
Due modifiche, entrambe suggerite dai report degli slave:

1. **`CLUSTERING_IBRIDO = False`** — `orfani-ponte` ha documentato che con `CLUSTERING_METRICA=grafo`
   l'ibrido a due passi **rompe i cluster in `_cluster_ammesso`**. Era acceso per default da stanotte.
2. **`CLUSTERING_COLL_VINCOLO`**: se due semi hanno la stessa `COLL > 0`, `S_ij = 1.0`. **Vincolo
   sull'arco, non moltiplicatore globale.** Provato il moltiplicatore ×3 e ×6: unisce gli Avatar ma gonfia il
   gruppo attorno (Oppenheimer, Avengers, Harry Potter in un cluster da 8) — il moltiplicatore alza anche gli
   archi indiretti fra collection diverse, ed è per questo che allarga.

**Verifica sul profilo reale** (47 semi, 10 film e 28 serie nel canone): con ibrido spento + vincolo COLL, i
due Avatar stanno in **una riga sola** (`Cyberpunk & Futuro distopico`, semi=2) che contiene entrambi.

**ATTENZIONE, errore ripetuto**: nel mio ultimo output gli orfani risultavano 8/10 e 28/28 perché ho
confrontato **posizioni** in `Shelf.seeds_indices` con **righe canoniche** — lo stesso errore che
`orfani-diagnosi` aveva già identificato e corretto (E34). I numeri validi restano quelli della diagnosi:
**9/18 film, 10/29 serie** con `grafo`. Quinta volta in due giorni che sbaglio lo spazio degli indici.
