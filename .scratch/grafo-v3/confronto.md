# Confronto delle configurazioni del clustering — YACA, 11–12/12/2026

Documento di lettura. Raccolta di tutto quello che abbiamo provato sul raggruppamento dei semi
(clustering) e sui metri con cui lo abbiamo giudicato. **Non è una guida: è un verbale**, con i
numeri come sono usciti e i dubbi dichiarati.

---

## 0. Avvertenza da leggere prima dei numeri

Tre cose che rendono le tabelle sotto **non confrontabili alla cifra decimale**:

1. **Profilo di partenza instabile.** Ho ricostruito più volte i semi del profilo reale e ho
   sbagliato cinque volte (suffissi di `itemId` invece del `tmdbId`, posizioni di `seeds_indices`
   confrontate con righe canoniche). I numeri validi per il profilo reale sono quelli che iniziano
   da **47 semi (18 film, 29 serie)** e sono misurati con gli script di `.scratch/diagnosi-orfani/`.
   Altre misure danno 12/18 e 11/29 orfani invece di 9/18 e 10/29: differenza non spiegata.
2. **Il banco non è deterministico.** Due esecuzioni identiche variano nelle colonne ausiliarie e a
   volte in `badP`; varia anche `POP-ONLY`, che **non usa né clustering né guardia**. Le colonne di
   merito (`rec320`, `ndcg_2d`) sono risultate stabili a 10 e 25 utenti. Finché questo non è
   sistemato, ogni differenza sotto ~1 punto percentuale è rumore.
3. **`badP` è cambiato tre volte** durante il lavoro (minimo contro soglia fissa 0,03 → percentile
   delle coppie del profilo → percentile sui soli archi positivi → test di permutazione esatto).
   I `badP` letti in giorni diversi **non sono lo stesso numero**.

---

## 1. Il problema

I semi (i titoli del profilo) vanno raggruppati in righe che siano **un interesse**, non una media
di cose lontane. Il clustering decide **quali semi stanno insieme**; la diffusione (PPR) decide **quali
titoli finiscono dentro** la riga; il naming decide **come si chiama**.

Il difetto ricorrente: **i semi che non hanno un legame diretto con altri semi restano fuori**. Sul
profilo reale, con la misura più attendibile: **9 film su 18 e 10 serie su 29** stanno in nessuna
riga (con la metrica `grafo`). Quei semi vengono poi serviti dal *paracadute* (mini-righe da un seme:
«Perché hai visto X»).

Causa accertata: la matrice di similarità `S` è calcolata **solo fra i semi**. Un titolo può avere
100 vicini nel grafo e restare isolato, se nessuno di quei vicini è a sua volta un seme del profilo.

---

## 2. Le configurazioni provate

| nome | come raggruppa | cosa usa | pregi | difetti | stato |
|---|---|---|---|---|---|
| **`borsa`** (storica) | Correlation Clustering su **coseno fra le borse dei 100 vicini** | solo grafo, indirettamente | ranking migliore di tutte nelle ultime misure (`rec320` 24,5–25,4%, `ndcg` 0,178–0,181); pochi orfani di serie (4) | è la metrica che dà **0,18** ai due Avatar (due film della stessa saga); perde il legame diretto | **scartata** d'ufficio? no: è il candidato concorrente di `grafo` |
| **`grafo`** (in produzione) | Correlation Clustering sui **pesi veri degli archi**, simmetrizzati e normalizzati al p99 | grafo | i due Avatar stanno insieme (3,77 su 3,77); coesione alta (0,408); `badP` 0,8% | lascia più orfani (12/18, 11/29); ranking leggermente sotto `borsa` | **ATTIVA in produzione** dal 11/12 |
| **`diffusione`** | coseno fra i vicinati espansi a **2 passi** (`W_norm²`) | grafo | recupera quasi tutti gli orfani (serie 1/29!); ranking alto (24,3%, 0,177) | `badP` **21–52%**: unisce chi condivide un solo vicino (*Oppenheimer* e *Totoro*) | spenta, codice presente |
| **`ponte`** | `grafo` + legame tramite **un solo intermediario non-seme** (`max min(m_ik, m_jk)`, top-20 reciproco, peso 0,70) | grafo | **il miglior ranking** (24,9%, 0,168); orfani 7/18 e 7/29; recupera *AHX+Léon*, *Log Horizon* | non misurato col banco deterministico; +0,3% di `badP` | branch `activity/orfani-ponte` |
| **`cat`** | raggruppa gli orfani per **catalogo**: 0,55·generi + 0,35·keyword + 0,10·decennio, + collection | catalogo TMDB, **non** il grafo | recupera più orfani di tutti (film 6/18, serie **3/29**); `ilsc8` migliore | è un criterio di **genere**: rischia di separare film simili di decenni diversi, e di unire roba che c'entra poco; profilo corto `badP` 3,7% | branch `activity/orfani-cat`; **bocciata dal proprietario** |
| **`leiden`** | **Leiden** su `S = W_sym + α·W_sym²` (α 0,3) con vincolo locale `COLL` | grafo | **zero semi da soli per costruzione**; più veloce (265 ms vs 411); gruppi coerenti coi gruppi fatti a occhio | `badP` 11–35%; sul profilo reale **serve solo singleton**; gli Avatar restano separati | branch `activity/guardia`; **non adottabile** |
| **`guardia` nuova** | test di **permutazione** al posto delle soglie fisse 0,16/0,14/0,22 | — | corretta concettualmente (relativa alla taglia del cluster) | su `grafo` è **neutra** (24,00 → 23,91); su `leiden` ammette comunità con coppie a similarità 0 | spenta di default |

---

## 3. Le righe vere, guardate a mano

Il pezzo che le metriche non dicono. Profilo reale, 47 semi.

### Con `grafo` (produzione)

```
[2 semi] Medical drama           → Rooster, Shrinking, Ground Floor, The Resident, Spin City
[2 semi] Magia · Isekai          → That Time I Got Reincarnated, Frieren, Eminence in Shadow, …
[2 semi] Perché hai visto Code Geass → Fullmetal Alchemist, Kenshin, InuYasha, Samurai Champloo, Hunter x Hunter
[1 seme] Perché hai visto House of the Dragon → A Knight of the Seven Kingdoms, Il Trono di Spade, …
```

Contenuti buoni. La terza riga è **ottima** (cinque anime coerenti) ma ha il **nome sbagliato**: usa
il fallback invece di un'etichetta. **Il problema è il naming, non il raggruppamento.**

### Con `leiden`

```
[1 seme] Perché hai visto Avatar: Fuoco e cenere    → Avatar, Predator, F1, …
[1 seme] Perché hai visto Avatar: La via dell'acqua → Avatar, Spider-Man, Doctor Strange, …
[1 seme] Perché hai visto Chien 51                  → Bac Nord, November, Anniversary, …
```

**Tutte e tre le righe film sono singleton**, e i due Avatar sono **separati di nuovo**. Le comunità
che Leiden forma vengono scartate a valle, e resta solo il paracadute. Nessuna metrica del banco
lo segnalava: `rec320` diceva «20% invece di 24%», non «non stai servendo nessuna comunità».

**Bug individuato**: il vincolo `COLL` (stessa collection ⇒ `S_ij = 1.0`) è applicato **prima** del
ramo che sceglie la metrica, quindi `grafo` lo eredita e `leiden` no. Va spostato.

---

## 4. Cosa il banco misura, e cosa no

| numero | cosa dice davvero | cosa **non** dice |
|---|---|---|
| `rec320` / `ndcg_2d` | quanti titoli del "futuro" dell'utente finiscono serviti | se la riga è un interesse; se i nomi sono giusti |
| `badP` | se una riga contiene coppie deboli, **misurate sulla borsa** | se la riga è bella; penalizza le righe grandi (minimo + soglia fissa) |
| `coesione` | coerenza media dei semi | idem sopra |
| `ilsc_8` | filo tematico dei primi 8 titoli serviti | se il nome corrisponde |
| `dup%` | nomi duplicati | se il nome è **adatto** |
| **assente** | — | quante righe servite sono **singleton**; quanti semi stanno in comunità vere; qualità dei nomi |

Il metro che manca e che avrebbe urlato subito: **`% di righe servite che sono mini-righe da un
seme`**. Con `leiden` sul profilo reale: 3 su 3.

---

## 5. Cosa è in produzione adesso

```
CLUSTERING_METRICA   = grafo
CLUSTERING_COLL_VINCOLO = True     (stessa collection ⇒ S=1.0, vincolo sull'arco)
CLUSTERING_IBRIDO    = False       (con grafo rompeva i cluster in _cluster_ammesso)
transizione          = pota100-lineare.npz   (matrice unica, top-100 normalizzata a runtime)
YACA_DEBUG_CLUSTER   = 1           (da spegnere: scrive 3 righe per richiesta)
```

Misurato: `rec320` ~24,0% · `ndcg_2d` ~0,164 · `badP` 0,8% · coesione 0,408 · 14 righe.
I suggerimenti sono piaciuti al proprietario. Gli Avatar stanno insieme.

---

## 6. I bug trovati per strada (veri, indipendenti dal clustering)

1. **`genres` e `keywords` letti senza parsare le stringhe JSON** → la build partiva con **0 generi e
   0 keyword**. Naming e `ilsc_8` lavoravano su un catalogo vuoto. Corretto: 27 generi, 35.951 keyword.
2. **`_cluster_ammesso` scarta i cluster senza rimetterli nel pool degli orfani**: i semi di un cluster
   respinto non vengono ritentati da nessuna parte.
3. **Item `mapped:false` (es. *Watchmen*) non diventano mai semi** e non sono dichiarati in
   `semi_fuori_canone`: buco silenzioso.
4. **Il banco non è deterministico** (vedi §0).
5. **Id Kitsu/Hanime**: 13 item attivi del profilo reale sono `kitsu:` e non mappano sul canone come
   `tv:` — vanno risolti con il loro id anime, altrimenti restano invisibili.

---

## 7. Cosa resta aperto, in ordine di valore

1. **Determinismo del banco.** Senza, ogni confronto è indecidibile.
2. **Bug dell'ordine del vincolo `COLL`** (2 righe) → poi riguardare `leiden` a occhio.
3. **Due metri nuovi**: % di righe singleton servite, e un giudizio sui nomi (non solo i duplicati).
4. **La cronologia**: i tre fix sono su `main` ma il Trakt del proprietario è in `requires_reauth`
   dal 7 ottobre e i segnali nuovi non arrivano. Metà del problema delle righe poche è questo.
5. **`ponte`** è il candidato più promettente non ancora misurato col banco deterministico.

---

## 8. Le lezioni, che valgono più delle tabelle

- **Ogni volta che ho deciso su un numero solo, ho deciso male.** Quattro conclusioni ribaltate
  dalla domanda «come è costruito quel numero?».
- **I miei errori ricorrenti sono di spazio degli indici e di chiave**: posizioni scambiate per righe,
  `userId` per `addonUuid`, suffissi di `itemId` per `tmdbId`. Un «zero risultati» non è mai una prova.
- **Uno slave che «finisce» può non aver committato**: controllare `git log` del branch prima di
  leggere il report.
- **Guardare le righe non è un controllo finale, è il controllo principale.** Le metriche hanno
  nascosto per due giorni che con una configurazione servivamo solo paracadute.
