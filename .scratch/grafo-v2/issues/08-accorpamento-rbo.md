Status: open
Type: task
Blocked by: 05

# 08 — Accorpamento: RBO, merge pre-PPR sui centroidi, attenuazione

## Perché

L'accorpamento oggi usa **Jaccard sui top-20 titoli restituiti** con soglia 0,40. Tre difetti:

1. **richiede di eseguire la PPR prima di sapere se due cluster sono lo stesso interesse** (costo e ordine
   sbagliati: la decisione dovrebbe stare prima);
2. **tratta la posizione 1 e la 20 allo stesso modo** — la testa di una lista è ciò che l'utente vede;
3. **è gonfiato dai blockbuster**: due cluster diversi che pescano gli stessi sei film famosi raggiungono un
   Jaccard artificiale.

Con il clustering nuovo (ticket 03) l'accorpamento è meno necessario, ma resta il caso di due candidati minori
che restituiscono quasi le stesse cose.

## Cosa deve uscire

**a) Due stadi, nell'ordine giusto:**
- **pre-PPR, veloce**: coseno fra i **centroidi pesati in `W_aff`** (top-100 non potati) ≥ `τ_cent` (0,35) ⇒
  i due cluster si uniscono (o uno dei due si scarta) **prima** di qualsiasi camminata;
- **post-PPR, dedupe finale**: **RBO con `p = 0,85`** sui top-20 **già passati da `_diversifica_titoli`**,
  al posto del Jaccard sui top-10 grezzi. Soglia calibrata (vedi sotto).

**b) L'accorpamento non deve snaturare la riga ospite.** Due opzioni, da confrontare sul banco:
- **attribuzione con peso 0 (raccomandata)**: se la riga ospite `H` produce già i titoli che servirebbero a
  `R` (RBO ≥ 0,45), i semi di `R` si segnano come coperti **senza toccare il vettore di restart di `H`**. Zero
  snaturamento, zero ricalcolo. È la risposta a §5.11 dell'handoff (la riga Oppenheimer che si annacqua nei
  cinque semi);
- **attenuazione proporzionale**: se si vuole un contributo, `w'_s = w_s · (λ_acc/|R|) · min(1, S̄(s,H)/coesione(H))`
  con `λ_acc ∈ [0,20; 0,35]`.

**c) Un solo round, senza transitività**: coppie ordinate per RBO decrescente, `locked` dopo un merge,
verifica di coesione sull'unione (`coesione(A∪B) ≥ τ_coh` e `min S_ij ≥ τ_min`). Altrimenti si ricrea il
single-linkage collapse appena eliminato.

**d) Calibrare la soglia senza ground truth** (§C.10, esperimento da 30 secondi): sui 100 utenti Trakt,
**coppie positive** = cluster grandi ad alta coesione (≥ 0,30, size ≥ 6) spezzati a metà a caso (per
costruzione sono lo stesso interesse); **coppie negative** = cluster dello stesso utente con cross-affinity
< 0,03. Scegliere `τ*` che massimizza F1 (o fissa FPR ≤ 5%). Nessun overfitting sul profilo singolo.

## Cosa NON deve uscire

- Non reintrodurre il Jaccard sui risultati grezzi in nessun ramo.
- Non usare l'accorpamento per **ridurre** il numero di righe sotto il budget: quello è il ticket 05.
- Non fondere due cluster di **medium diversi** (la separazione P2 resta a valle).

## Come si verifica

1. **Ground truth sintetico**: distribuzione di `cos_centroid` e `RBO` per coppie positive e negative;
   soglia scelta con F1 riportato; **FPR ≤ 5%**.
2. **Caso reale**: sul profilo reale, la riga «Oppenheimer/Avatar» non deve più esistere come mescolanza (il
   ticket 03 la scioglie); se un seme residuo viene accorpato, la riga ospite **non** deve cambiare la sua
   top-10 (verifica: RBO fra prima e dopo l'accorpamento = 1,0 con peso 0).
3. **Nessun collasso**: su un profilo con 5 cluster a catena (A~B~C~D~E con affinità 0,20), il merge a un
   round ne produce **al massimo 3**, non 1.
4. `ndcg_2d` non deve peggiorare; `redundancy` in calo.

---

## Riferimento Senior

§C.10 (tabella delle metriche, i due stadi, il ground truth sintetico), §C.11 (le due opzioni di accorpamento,
con la raccomandazione «peso 0»), §C.12 (merge simmetrico senza collasso transitivo), §5.11 dell'handoff (la
diluizione tematica).
