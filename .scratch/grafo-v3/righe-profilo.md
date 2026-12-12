# Le righe del profilo reale, nelle tre configurazioni

Profilo `REOZrGNRr3`. Semi ricostruiti dai dati di produzione: **38 nel canone** (10 film, 28 serie),
di cui 15 `watched` e 23 `library`. Pesi del segnale: `loved` 4, `liked` 3, `watched` 2, `library` 1.

> **Avvertenza sui dati di questo documento.** I numeri aggregati (orfani, `rec320`, `badP`, coverage)
> vengono dalla misura dello slave `unico` con `semiDi`, che legge il campo `tmdbId` degli item.
> Il dump riga-per-riga qui sotto viene da uno script che ricava l'id dal **suffisso di `itemId`**: per
> gli item che iniziano con `tt` (IMDb) questo produce un `tmdbId` sbagliato. Nel dump compaiono perciò
> chiavi non risolte (`movie:117008`, `tv:1196027`, `movie:765128`): sono semi mappati sul titolo
> sbagliato. **Il contenuto dei gruppi è indicativo; gli aggregati sono corretti.**

---

## 1. Configurazione in produzione: `CLUSTERING_METRICA = grafo`

4 righe film, 5 serie. **Orfani: 12 film e 12 serie** (misura valida con `semiDi`; il dump sotto ne
mostra 5/10 per la differenza di mappatura).

### Film

| riga | tipo | semi | peso | contenuto (primi 6 titoli) |
|---|---|---|---|---|
| Cyberpunk & Futuro distopico | CLUSTER (2) | Avatar: Fuoco e cenere · Avatar: La via dell'acqua | watched 2 · watched 2 | Avatar, Predator: Badlands, Dune, Aliens - Scontro finale, Alien: Romulus, Spider-Man: No Way Home |
| Perché hai visto Chien 51 | SINGLETON | Chien 51 | watched 2 | Bac Nord, November, Anniversary, The Running Man, The Animal Kingdom |
| Perché hai visto Oppenheimer | SINGLETON | Oppenheimer | watched 2 | Tenet, Interstellar, EEAAO, Babylon, They Shall Not Grow Old, 1917 |
| Perché hai visto La tomba delle lucciole | SINGLETON | La tomba delle lucciole | watched 2 | Totoro, La città incantata, Pioggia di ricordi, Tokyo Godfathers |

**Orfani film (5/10 nel dump):** Avengers: Infinity War, Masters of the Universe, Harry Potter e la
pietra filosofale, American History X, Léon.

> **American History X e Léon restano fuori entrambi** — sono il gruppo più ovvio del profilo, e in
> questa configurazione non si incontrano né fra loro né con altro.

### Serie

| riga | tipo | semi | contenuto |
|---|---|---|---|
| Anime shōnen | CLUSTER (3) | Elfen Lied · Berserk · (id non risolto) | Higurashi, Hellsing Ultimate, Hell Girl, Baccano!, Kiseiju, Trigun |
| Medical drama | CLUSTER (2) | Scrubs 2001 · Scrubs 2026 | Rooster, Shrinking, Ground Floor, The Resident, Spin City |
| Magia · Isekai | CLUSTER (2) | Mushoku Tensei · Witch Hat Atelier | That Time I Got Reincarnated, Frieren, Eminence in Shadow, Seirei Gensouki |
| Isekai · Magia | CLUSTER (3) | Hell Mode · (2 id non risolti) | I Was Reincarnated…, Killing Slimes, Eminence in Shadow, Failure Frame |

**Orfani serie (12/28 nel dump):** Avatar - La leggenda di Aang, Skeleton Knight, Shakugan no Shana,
The Exiled Heavy Knight, RIN, 22.11.63, Dororo, D.Gray-Man, Serial Experiments Lain, The Twelve
Kingdoms, Norn9, Watchmen.

---

## 2. Approccio A — `CLUSTERING_METRICA = ppr-rarita`

Similarità costruita nello **spazio PPR** (due passi di propagazione, poi impronta dei 200 nodi di massa
maggiore e coseno), con peso di **rarità** `log1p(N / (1 + in_degree))`: i titoli di nicchia contano più
degli hub. Il restart è stato escluso perché schiacciava tutte le coppie sotto θ.

**10 comunità. Orfani: 5 film, 2 serie.** Coverage dei semi **75,4%** (contro 37,6% della produzione),
`singleton_row_rate` 23,8%, semi medi per cluster 3,5.

### I gruppi ottenuti (dalla misura con `semiDi`)

| gruppo | semi | corrisponde alla partizione umana? |
|---|---|---|
| Anime shōnen | Berserk, Code Geass, Hunter x Hunter, D.Gray-Man | sì |
| Anime dark '90-2000 | Elfen Lied, Serial Experiments Lain, Yu degli spettri, Dororo | sì |
| Isekai | Mushoku Tensei, Log Horizon, Skeleton Knight, Twelve Kingdoms, Shana | sì |
| Sitcom | Scrubs 2001, Scrubs 2026, How I Met Your Mother | sì |
| Neo-noir | American History X, Léon | sì — **recuperato** |
| Animazione d'autore | La tomba delle lucciole, Paprika, Il ragazzo e l'airone | parziale: l'umano la voleva singola |
| Animazione 3D | Flow, Il robot selvaggio | sì |

**Orfani:** i titoli del 2025-2026 (Hell Mode, Exiled Heavy Knight, Witch Hat Atelier, Wonder Man,
Robin Hood, Scrubs 2026) e pochi altri. **Atteso**: un grafo di co-visualizzazioni storiche non ha
archi per uscite dell'ultimo anno.

### Sul banco (100 utenti dev)

| | rec320 | ndcg2d | badP | **catBadP** |
|---|---|---|---|---|
| A | **24,95%** | **0,1770** | **0,0%** | **12,7%** |

---

## 3. Approccio B — `CLUSTERING_METRICA = antihub`

Forza mutua normalizzata **per riga** (`sqrt((W_ij/max_i)·(W_ji/max_j))`, nessun `p99` globale) più un
ponte a **un solo intermediario** non-hub, penalizzato con Adamic-Adar. È l'evoluzione di `orfani-ponte`.

**5 righe film, 6 serie. Orfani: 6 film, 10 serie.** Coverage 58,1% (misura valida).

### Film

| riga | tipo | semi | contenuto |
|---|---|---|---|
| Cyberpunk & Futuro distopico | CLUSTER (2) | Avatar 3 · Avatar 2 (watched 2 · watched 2) | Avatar, Predator: Badlands, Dune, Aliens, Alien: Romulus |
| Marvel | CLUSTER (2) | Oppenheimer · (id non risolto) | Tenet, Interstellar, Avengers: Endgame, EEAAO, Babylon |
| Neo-noir | CLUSTER (2) | (2 id non risolti) | Seven, Lock & Stock, Pulp Fiction, I soliti sospetti, Trainspotting |
| Perché hai visto Chien 51 | SINGLETON | Chien 51 | Bac Nord, November, Anniversary, The Running Man |
| Perché hai visto La tomba delle lucciole | SINGLETON | La tomba delle lucciole | Totoro, La città incantata, Pioggia di ricordi |

**Orfani film:** Avengers: Infinity War, Masters of the Universe, Harry Potter, American History X, Léon.

### Serie

| riga | tipo | semi | contenuto |
|---|---|---|---|
| Anime shōnen | CLUSTER (3) | Elfen Lied · Berserk · (id) | Higurashi, Hellsing, Hell Girl, Baccano!, Kiseiju |
| Medical drama | CLUSTER (2) | Scrubs 2001 · Scrubs 2026 | Rooster, Shrinking, Ground Floor, The Resident |
| Magia · Isekai | CLUSTER (2) | Mushoku Tensei · Witch Hat Atelier | That Time I Got Reincarnated, Frieren, Eminence in Shadow |
| Isekai · Magia | CLUSTER (3) | Hell Mode · (2 id) | I Was Reincarnated…, Killing Slimes, Failure Frame |
| Perché hai visto Code Geass | CLUSTER (2) | Code Geass · Yu degli spettri | Fullmetal Alchemist, Kenshin, InuYasha, Samurai Champloo, Hunter x Hunter |
| **Dalla tua lista: 22.11.63 e Watchmen** | CLUSTER (2) | (2 id) | Dark, Westworld, Lost, Chernobyl, Altered Carbon |

**Orfani serie (19/28 nel dump):** HIMYM, House of the Dragon, NieR, Avatar Aang, Wonder Man, Alex
Cross, Log Horizon, Robin Hood, Skeleton Knight, Shakugan no Shana, Exiled Heavy Knight, RIN, 22.11.63,
Dororo, D.Gray-Man, Serial Experiments Lain, Twelve Kingdoms, Norn9, Watchmen.

### Sul banco (100 utenti dev)

| | rec320 | ndcg2d | badP | **catBadP** |
|---|---|---|---|---|
| B | **25,38%** | **0,1779** | 2,6% | **4,8%** |

---

## 4. Confronto sintetico

| | orfani film | orfani serie | coverage semi | solo-nei-cluster | rec320 | ndcg2d | badP | catBadP | ms/profilo |
|---|---|---|---|---|---|---|---|---|---|
| **`grafo`** (produzione) | 12/12 | 12/28 | 37,6% | 1,5% | 24,40% | 0,1676 | 3,4% | **4,2%** | 0,5 |
| **A `ppr-rarita`** | **5/10** | **2/28** | **75,4%** | 23,8% | 24,95% | 0,1770 | **0,0%** | 12,7% | 25,6 |
| **B `antihub`** | 6/10 | 10/28 | 58,1% | 23,3% | **25,38%** | **0,1779** | 2,6% | 4,8% | 27,8 |

**Il numero che mancava da due giorni**: `coverage`. La produzione mette in cluster **37,6% dei semi**;
A il **75,4%**, B il **58,1%**. Gli altri sono serviti dal paracadute, una riga per seme.

**Il trade-off**: A raggruppa di più ma alza `catBadP` (coerenza misurata sul catalogo, indipendente dal
grafo) al 12,7%; B tiene `catBadP` a 4,8% — uguale alla produzione — con `rec320` migliore di tutti.

---

## 5. Perché A e B funzionano dove `grafo` fallisce

1. **Niente `p99` globale.** In `calcola_sim_grafo`, con 10 film e 5-8 archi positivi, il 99° percentile
   **coincide col massimo** (Avatar 3,77): un arco ottimo da 0,45 viene normalizzato a 0,119 e muore
   sotto θ = 0,14. B toglie la normalizzazione globale e usa la forza **relativa alla riga**, così
   *American History X* + *Léon* non dipendono dal fatto che l'utente abbia visto *Avatar*.
2. **A non chiede l'arco diretto.** Propaga sulla transizione e confronta i vettori di massa: due semi
   affini si incontrano anche senza un arco fra loro. Con un peso di rarità che impedisce agli hub
   mainstream di legare tutto con tutto (il difetto di `diffusione`, che dava `badP` 21-52%).
3. **Il ponte a un intermediario** (B) è il modo più stretto di usare due passi: un solo tramite, e solo
   se sta nei top-20 di **entrambi** i semi, con peso ridotto dal grado dell'intermediario.

---

## 6. Il difetto da correggere prima di adottare qualsiasi cosa

Gli item di libreria con `itemId` che inizia per `tt` (IMDb) vengono passati al motore con l'id
**ricavato dal suffisso**, trattato come `tmdbId`. Alcuni finiscono su un titolo che non c'entra (nel
dump: `movie:117008`, `tv:1196027`, `movie:765128`).

Serve: risolvere `tt…` → `tmdbId` con la mappatura IMDb→TMDB, oppure **escluderli dichiarandoli** in
`semi_fuori_canone`. Finché restano così, alcune righe sono costruite attorno al titolo sbagliato — e
nessuna metrica del banco lo vede, perché il banco misura il futuro dell'utente, non l'identità dei semi.

---

## 7. Raccomandazione

**B (`antihub`)** come metrica di produzione: `catBadP` 4,8% (la coerenza che non dobbiamo perdere),
`rec320` 25,38% (il migliore), coverage **58,1%** contro 37,6% di oggi. Costo 27,8 ms per profilo.

**A** resta il candidato se si accetta `catBadP` più alto in cambio di coverage 75% — ed è
verosimilmente la base su cui innestare lo **step 3** (catalogo come prior) per recuperare i 9 semi del
2025-26, che con il solo grafo non si recuperano per costruzione.

**Prima di entrambi**: il fix degli id IMDb→TMDB e il merge su `main` del cruscotto (fase 1, commit
`a5ab8257`), senza il quale le misure successive non hanno il metro anti-paracadute.
