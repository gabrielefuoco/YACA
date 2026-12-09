Status: open
Type: task
Blocked by: 03, 04

# 05 — Selezione e ordine delle righe: greedy/MILP + Utility-MMR + budget dinamico

## Perché

Oggi il budget si spende con un greedy che massimizza i semi scoperti, con tre vincoli: max 1 riga per
etichetta tassonomica, dedupe per famiglia, Jaccard < 0,5 sui **top-10 titoli grezzi**. Tre difetti misurati
o dimostrabili:

1. **il cap di diversità è applicato *dopo* l'overlap dedupe**: il greedy giudica la sovrapposizione sui
   `top10_cands` **prima** di `_diversifica_titoli`, che poi rimescola la top-20 (sostituendo 6 Harry Potter
   con altri candidati). Due righe giudicate disgiunte possono convergere dopo il cap, e viceversa;
2. **il Jaccard non pesa la posizione**: la posizione 1 e la 20 valgono uguale, e i blockbuster gonfiano
   l'overlap (due cluster diversi che pescano gli stessi 6 film famosi raggiungono un Jaccard artificiale);
3. **`n = 16` fisso è un artefatto del protocollo, non una verità di prodotto**: un profilo con 18 film ha 4–6
   interessi reali. Su Stremio l'utente scorre 5–8 righe: le righe 12–16 hanno valore quasi nullo.

## Cosa deve uscire

**a) Selezione come problema di sottoinsiemi.** Con `M` candidati (tipicamente 6–35, comprese le mini-righe
del ticket 04) scegliere `A`, `|A| ≤ B`:

```
max  Σ_s w_s · min(1, Σ_{r∈A} a_sr)  +  λ_q Σ_{r∈A} q_r  −  λ_ov Σ_{{r,r'}⊂A} ov(r,r')
```
con `q_r = coesione(r)^α · (1 + β·1[ha un loved/liked])`, `ov` = **RBO(0.85)** sui top-20 già diversificati,
e i vincoli rigidi: 1 riga per etichetta, 1 per collection dominante, `ov ≥ 0.45 ⇒ y_r + y_{r'} ≤ 1`.

Due implementazioni dal senior, entrambe pronte: **MILP** (`scipy.optimize.milp`, ottimo globale, 3–12 ms per
`M ≤ 35`, gestisce le quote per medium) e **greedy submodulare** (garanzia 1−1/e, < 0,5 ms, più facile da
leggere). Sceglierne una e dichiarare perché; il banco confronta le due su `ndcg_2d`.

**b) Budget dinamico** (decisione 4): una riga si aggiunge solo se il guadagno marginale
`ΔU(r) = Δcov_pesata + λ_q·q_r − λ_ov·Σ RBO(r, r')` supera `τ_stop`. Calibrare `τ_stop` sul banco v2 e
dichiararlo in `parametri.py` con l'IC 95%.

**c) Ordine degli slot: Utility-MMR.**

```
U(r) = 0.40·W_sig_norm(r) + 0.30·coesione(r) + 0.20·exp(−min_eta(r)/45) + 0.10·1[nominata]
slot_t = argmax_{r ∉ O_<t} [ U(r) − γ_mmr · max_{r' ∈ O_{t-2:t-1}} RBO(r, r') ]
```
dove `W_sig_norm` è il peso normalizzato dei semi **non-watchlist** del cluster. Slot 1 = interesse forte e
coeso, mai una watchlist aggiunta ieri; slot adiacenti alternano temi (e medium, in `generale`).

## Cosa NON deve uscire

- Nessun cambio al contratto JSON.
- Non toccare i **preset** (non passano da qui).
- La penalità di ridondanza non deve diventare un vincolo rigido mascherato: o è nell'obiettivo (MILP) o è
  `ov ≥ 0.45` (vincolo). Le due cose insieme si contano due volte.
- Non cambiare `MAX_SCAFFALI_SERVITI = 24`: è il tetto di sicurezza, non il budget.

## Come si verifica

1. **Banco v2** (ticket 02): `ndcg_2d` **+5–10%** contro `SHUFFLED-SLOTS` a parità di righe servite;
   `redundancy` **−30–50%**; `n_shelves` che si ferma da solo (atteso 8–12 su profili ricchi, 4–6 sul profilo
   reale film, 6–8 serie).
2. `recall_320` non sotto −0,3 pp: il budget dinamico **non** deve comprare `ndcg_2d` vendendo recall.
3. Test: un profilo sintetico con due righe identiche (RBO = 1,0) → il selettore ne serve **una**; un profilo
   con 3 righe a guadagno marginale decrescente → si ferma alla terza.
4. Latenza: `POST /scaffali` non oltre +50 ms (oggi 0,38–0,43 s a cache fredda).

---

## Riferimento Senior

§B.6 (formulazione, vincoli, codice di `select_shelves_milp` e `select_shelves_greedy`, `CandidateShelf`,
`rbo_top`), §B.7 (stopping criterion), §B.8 (Utility-MMR), §0.6 (il cap applicato dopo il dedupe), §B.9
(quote per medium, per il ticket 01).
