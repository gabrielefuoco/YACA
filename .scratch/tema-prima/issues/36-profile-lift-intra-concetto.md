Status: open
Type: task
Blocked-by: 31

# 36 — Profile Lift intra-concetto (personalizzazione)

## Perché

I valutatori: «le stesse 12 card ricompaiono identiche in profili diversissimi: gli stessi 12 Pixar in
*Animazione per famiglie*, gli stessi DC in *Supereroi*, lo stesso pool isekai». Metà è l'artefatto del
banco (40 profili dagli stessi cataloghi), metà è reale: in un sottografo denso la PPR proiettata
converge sugli stessi hub del concetto. **Non** serve un vincolo di unicità globale fra utenti.

## Cosa fare

Sui soli titoli che hanno superato il predicato a firma, modulare lo score per il *Profile Lift*:
`score *= ((r_profilo(i) + ε) / (r_globale(i) + ε)) ** 0.20`, con `r_globale` = PageRank della
transizione con restart uniforme, precalcolato **una volta offline** e salvato come artefatto
(`pagerank-globale.npy`, 76.497 float32 = 300 KB).

## Accettazione

- Jaccard medio dei top-12 fra profili che condividono lo stesso concetto: **−0,15** (o più).
- Nessun calo su `Purity@12` (≥ 90%) né su `ndcg_2d`; 0 righe <4/5.
- Pool e righe servite invariate (±2%).
- `test_profile_lift_non_cambia_la_purezza`, `test_l_artefatto_del_pagerank_globale_e_riproducibile`.

## File

`services/graph/interessi.py` (proiezione/ranking), `services/graph/upstream/` (artefatto),
`parametri.py` (`PROFILE_LIFT_BETA = 0.20`).
