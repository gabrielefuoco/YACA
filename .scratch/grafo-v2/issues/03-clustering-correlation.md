Status: open
Type: task
Blocked by: 02

# 03 — Clustering: Correlation Clustering al posto di micro + macro + floor

## Perché

Il clustering attuale (`services/graph/interessi.py`, `clusters()`) è una catena di rimedi:
`micro_clustering` con **average linkage a `micro_tau = 0.02`** (che produce *componenti connesse*, non
gruppi), `macro_merge` a 0.03, `bisect_cluster` con `average linkage + maxclust=2` (che su un cluster con un
outlier restituisce quasi sempre `(N-1, 1)` e il singleton viene buttato), `unnameable rule` (> 12 semi senza
etichetta), **floor adattivo** `min(4, max(2, ceil(n/4)))` che scarta gli interessi piccoli, e infine la
**passata residua** per recuperare ciò che il floor ha buttato.

**Le due cause tecniche, misurate sul profilo reale:**

1. **catene.** `{American History X, Léon}` = 0,443; `{Harry Potter, LotR}` = 0,200; il ponte `Léon–LotR` =
   0,056 e `AHX–LotR` = 0,044. Con soglia 0,02 tutto diventa **un** cluster da 4 semi, coesione **0,124**,
   con una coppia interna a **0,000**. La riga mescola cinema di genere anni '90 e fantasy per famiglie.
2. **due spazi metrici nella stessa pipeline.** `calcola_sim_affinity` usa `W_aff` (top-100 **non potati**),
   ma `macro_merge` e `bisect_cluster` passano a `engine.Tr` (transizione **potata top-16**, riga-stocastica).
   Due nozioni di similarità diverse nello stesso albero di decisione.

## Cosa deve uscire

**Correlation Clustering** al posto di micro+macro+floor, con i valori decisi il 09/12/2026:

- `cluster_correlation(S, theta=0.14, milp_max_comp=16, min_pair_guard=0.02)` — codice del senior §A.1:
  componenti connesse del grafo positivo `G+ = {S_ij ≥ θ}`, **MILP esatto** (`scipy.optimize.milp`) sulle
  componenti `≤ 16`, greedy + local search 1-nodo sopra; `_enforce_min_pair` per spezzare i cluster con una
  coppia estranea;
- **guardia sulle coppie** (decisione 1): per `|C| = 2` coesione **≥ 0,16**, per `|C| ≥ 3` **≥ 0,14**; in più
  la terza condizione di §A.4 (un cluster 100% `library` richiede coesione ≥ 0,22);
- **via `macro_merge`**, **via `unnameable rule`**, **via il floor adattivo**;
- **staple-diet split** conservato solo come valvola: soglia abbassata da **> 40 a > 25** semi e riscritto
  come **Correlation Clustering con `θ' = θ + 0.05`** (non `bisect_cluster`), così un megacluster di
  blockbuster si spezza nei sottogeneri invece di staccare un outlier alla volta;
- il **medium split (policy P2)** resta com'è: i cluster si formano su entrambi i medium, la separazione per
  riga viene dopo;
- `_diversifica_titoli` (cap saga/regista) resta.

**Atteso sul profilo reale (misurato il 09/12, già con il codice del senior):** 6 cluster film a coesione
0,200–0,597 (`La tomba/Paprika/L'airone` 0,597 · `Flow/Il robot` 0,514 · `AHX/Léon` 0,443 · `Avatar2/Infinity
War` 0,296 · `Avatar3/Masters` 0,289 · `HP/LotR` 0,200) e **5 isolati** (`Chien 51` loved, `Oppenheimer`
liked, `Cyrano`, `Matilda`, `Chiedimi se sono felice`). Sulle serie: **8 cluster** invece di 2, coesione media
0,247.

## Cosa NON deve uscire

- **Nessun cambio al contratto JSON** di `POST /scaffali` (stessi campi, stesso `catalog_id`, stessa
  numerazione degli slot).
- Non toccare `parametri.SCHEDA` in modo incompatibile: i parametri morti (`MICRO_TAU`, il floor) si
  **rimuovono dichiarandolo**, non si lasciano a mentire.
- Non introdurre `sklearn`.
- Non usare il profilo reale per scegliere θ: θ è deciso (0,14) e il banco (ticket 02) dice se regge.
- Non buttare la passata residua in questo ticket: la toglie il 04, dopo che il clustering nuovo è misurato.

## Come si verifica

1. **Unit test sui due casi del senior** (devono essere nel repo, non solo nella risposta):
   - `S1` (4×4, il caso Harry Potter): `cluster_correlation(S1, 0.14)` → `[[0,1],[2,3]]`, **non** `[[0,1,2,3]]`;
   - `S2` (3×3, il caso Animazione d'autore): → `[[0,1,2]]`.
2. **Sul profilo reale** (sonda in `.scratch/grafo-cataloghi/prova_cc.py`, artefatti di produzione): 6 cluster
   film con `HP` separato da `AHX/Léon`, e `Robin Hood/Alex Cross` **respinto** dalla guardia (0,143 < 0,16).
3. **Banco v2** (ticket 02): `mean_cohesion` > 0,30, `worst_pair_frac` < 5%, `recall_320` non sotto −0,3 pp
   dal 21,54%, e **sopra `RAND-CLUST`** su `ndcg_2d` (altrimenti il clustering non sta aggiungendo valore).
4. `py -m pytest services/graph/tests -q` — i test che pinnano il vecchio clustering vanno **riscritti sul
   contratto**, non cancellati.

---

## Riferimento Senior

§A.1 (tabella comparativa e codice: `cluster_cohesion`, `_cc_milp_component`, `_cc_greedy_component`,
`cluster_correlation`, `_enforce_min_pair`), §A.2 (la coesione ha identità matematica con l'obiettivo:
`Σ_{i<j∈C}(S_ij − θ) = C(|C|,2)·(coesione − θ)`), §A.4 (le tre condizioni perché un cluster sia un interesse),
§A.5 (macro_merge da rimuovere, staple-diet a 25 con θ+0,05, unnameable rule da rimuovere), §0.2 (i due spazi
metrici), §0.1 (la passata residua come pezza).
