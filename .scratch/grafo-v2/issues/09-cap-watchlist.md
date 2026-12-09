Status: open
Type: task
Blocked by: 03

# 09 — Cap della watchlist: massa `library` ≤ 25%

## Perché

Misurato sul profilo reale con la decomposizione esatta della massa (un PPR per seme singolo):

| modo | loved | liked | watched | **library** |
|---|---|---|---|---|
| film | 5% | 5% | 9% | **81%** |
| serie | 40,6% | 36,1% | 23,3% | — |

E la copertura per tipo, su tutti i semi: `loved` 11 → **4 in una riga (36%)**, `liked` 4 → 3 (75%),
`watched` 6 → 4 (67%), `library` 26 → **10 (38%)**.

La watchlist è il **55% dei semi** e produce l'**81% della massa** delle righe film **solo per numerosità**: la
somma dei pesi non è normalizzata per gruppo. Il difetto è doppio e va detto per intero: la watchlist domina
dove entra, e i `loved` — i segnali più forti — sono i meno coperti, perché il clustering non li fa incontrare
(`Chien 51` è loved e isolato, affinità massima 0,038).

Il principio è già scritto in `parametri.py` (voce `PESO_TIPO`, ticket 02): «una lista di desideri non è un
gusto, e non deve pesare più di un film visto». Il codice non lo rispetta.

## Cosa deve uscire

**Normalizzazione gerarchica a budget di tipo** (§D.15):

1. `library` scende da **1,0 a 0,5** nel peso base;
2. **tetto di quota per cluster**: se il cluster contiene almeno un seme in `G_strong = {loved, liked,
   watched}`, la massa dei semi `library` viene scalata affinché non superi `η_lib = 0,25`:

   ```
   w'_i = w_i · min(1, η/(1−η) · Σ_{G_strong} w_j / Σ_{G_lib} w_j)    ∀ i ∈ G_lib
   ```

3. Il cap si applica **dentro ogni cluster** (non globalmente), perché è la riga che non deve essere snaturata;
4. `η_lib` va in `parametri.py` come `WATCHLIST_QUOTA_MAX`, stato `MISURATO` dopo il banco.

**Effetto atteso sul profilo reale**: la quota `library` delle righe film scende da 81% a ≤ 25%, e nei cluster
come quello di Oppenheimer (1 liked + 4 watchlist) il film realmente apprezzato guida la camminata.

## Cosa NON deve uscire

- **Non azzerare la watchlist**: un cluster di sola watchlist resta legittimo (con la soglia di coesione più
  alta del ticket 03, §A.4 condizione 3: ≥ 0,22), e una riga può essere costruita solo su `library`.
- Non toccare `pesi_semi` in `camminata.py`: la formula dei film/serie (ri-visioni, frazione episodi) resta.
  Il cap è una normalizzazione **di gruppo**, applicata dove si costruisce il vettore di restart.
- Non cambiare `PESO_TIPO` nei valori dichiarati: si aggiunge il cap, non si riscrivono i pesi per tipo.

## Come si verifica

1. **Decomposizione della massa** con `.scratch/grafo-cataloghi/contributi.py` sul profilo reale: quota
   `library` delle righe film **≤ 25%** (era 81%), e `loved`+`liked` insieme **≥ 40%** (erano 10%).
2. **Copertura dei `loved`** non deve peggiorare (anzi: il ticket 04 la porta a ≥ 10/11); se il cap la riduce,
   il cap è troppo aggressivo.
3. **Banco v2**: `recall_320` non sotto −0,3 pp, `head_share` non in aumento (la watchlist è più popolare
   della media: toglierle massa non deve alzare la testa).
4. Test unitario: un cluster `{1 loved, 13 library}` → la massa `library` totale è ≤ 25% della massa del
   cluster; un cluster `{0 strong, 3 library}` → i pesi restano invariati.

---

## Riferimento Senior

§D.15 (la formula, i valori `library = 0.5` e `η_lib = 0.25`, l'effetto atteso «da 81% a ≤ 25%»), §0.4 (il
clustering cieco al tipo di segnale), §5.10 dell'handoff (la concentrazione misurata).
