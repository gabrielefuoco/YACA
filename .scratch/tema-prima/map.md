# tema-prima — le righe nascono da un tema, non da un nome cercato dopo

## Il difetto (misurato sui 40 profili sintetici, 939 righe, 5 slave in cieco)

Oggi la pipeline è: `semi → S (grafo di co-visualizzazione) → cluster → camminata PPR → titoli → NOME`.
Il cluster nasce da un legame di **pubblico**, il nome è una **congettura a posteriori** sul contenuto.
Risultato: 16,4% BUONE / 57% VAGHE / 26% SBAGLIATE, identico su cronologie congrui, misti e random.

Sulle 424 righe senza nome ("Perché hai visto X", 45% del totale):

| caso | quota | lettura |
|---|---|---|
| A — nessun tema, né nei semi né nei titoli | 30% | cluster falso: *Mulan* + *Ocean's 8* uniti dal solo pubblico |
| B — tema nei semi, la camminata lo diluisce | 25% | *Frankenweenie* + *Piccoli mostri*: il tema c'è, la testa della riga no |
| D — tema nei semi **e** nei titoli, nessuna etichetta | **39%** | `romance` (23), `based on manga` (15), `halloween` (12), `telenovela` (7) non sono né in `ETICHETTE_KW` (61 voci) né in `TASSONOMIA_36` |

I nomi falsi hanno la stessa radice: cluster di pubblico, nome di contenuto, verifica lasca
(8 titoli, ne basta la metà; voci di formato come «Documentari sportivi» senza `firma`).

## Destination

```
semi → TEMA di ciascun seme (keyword TMDB rara, idf ≥ 5)
     → cluster = semi che condividono un tema          (il grafo dice QUANTO, non SE)
     → camminata PPR, ri-ordinata per tema             (la testa contiene il tema)
     → NOME = il tema, se la testa lo conferma         (altrimenti la riga non esce)
```

Obiettivo sul banco dei 40 profili (stessa tornata di slave in cieco): **≥ 40% BUONE, ≤ 8% SBAGLIATE**,
con almeno 10 righe per profilo. Base: 16,4% / 26,2%.

## Ordine

```
01 mappa ─► 02 tema ─► 03 riordino ─► 04 nome ─► 05 testa ─► 06 banco      ← giro 1, eseguito (run 384dc0e5)
                                                    │
                     review A (numeri) + review B (codice) ──┘  «non deployabile: tema = 3 cose,
                                                                nessun rollback, profili vuoti»
                                                        │
07 un solo tema ──► 08 verifica dopo la nomina + pavimento ──► 13 banco (profilo vero → 40 → cieco)
      ├──► 09 leva di rollback vera
      ├──► 10 igiene mappa            (indipendente)
      └──► 12 codice morto, parametri (indipendente)
11 superficie (saga, badge, diag, docs) ──► dopo 08
```

Il 02 è la mossa che tocca il prodotto e va tarata sul profilo reale (REOZrGNRr3) **prima** di ogni altro.

## Non si tocca

Il grafo W, la PPR (`engine.raccomanda_multi`), il punteggio/ordine delle righe (`U(r)`), le mini-righe,
il determinismo (dump byte-identico Windows/container). Nessuna riga va fusa per nome.

## Cosa ha detto il giro 1 (review A + B, 13/12)

Vero e confermato: casi A e B a zero, determinismo a prova di seed, ottimizzazioni invisibili, tempi
2,26 s contro 2,54 s. Falso o rotto: il tema è tre cose (veto idf≥5 / nome sul cluster intero / guardia
«qualunque tema»), la guardia gira prima della nomina finale, nessun ripescaggio (13 profili su 40
sotto 12 righe), `CLUSTERING_PROVA_TEMA=False` azzera i nomi, mappa con 8 chiavi morte. I tre numeri
sbagliati del report (38,6% → 82,2%; «0 nomi diversi» → 2; «61 voci» → 58) non cambiano il verdetto.
Sul profilo vero i film scendono da 7 a 4 righe: `aftercreditsstinger` (idf 5,01) forma cluster,
`anime`/`based on manga`/`magic` (idf < 5) no. Da qui i ticket 07-13.
