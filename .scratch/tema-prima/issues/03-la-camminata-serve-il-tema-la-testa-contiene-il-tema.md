Status: resolved (giro 1, run 384dc0e5)
Type: task
Blocked-by: 02

# 03 — La camminata serve il tema: la testa della riga contiene il tema del cluster

Caso B: 106 righe (25% delle senza nome) hanno semi con un tema comune e una testa che non lo mostra.
*Frankenweenie* + *Piccoli mostri* (monster), *Les Tuche 4* + *Vacanze di Natale* (christmas),
*La collina dei papaveri* + *Wolf Children* + *Totoro* (rural area): la PPR da 2-3 semi restituisce
l'unione dei quartieri, e il tema sparisce dai primi 8 titoli.

## Cosa fare

Dopo `engine.raccomanda_multi` in `scaffali()`, per ogni riga con ≥ 2 semi e un tema `t` (il risultato
del ticket 02: l'insieme delle keyword rare condivise dai semi), **ri-ordinare** i titoli candidati:

```
punteggio(k) = rango_PPR(k)  −  bonus  se  k contiene una keyword di t
```

con bonus tale che un titolo col tema passi davanti a uno senza tema solo se il loro rapporto di PPR
è ≥ `RIGA_TEMA_RAPPORTO` (default 0,6: un titolo senza tema molto più forte resta davanti). È un
riordino del vettore restituito dalla camminata, **prima** di `_diversifica_titoli`, così i cap
anti-monopolio e la diversificazione operano già sull'ordine giusto.

Non è un filtro: i titoli fuori tema restano in coda. Non è una seconda camminata: costa O(cap) per riga.

## Accettazione

- Sul banco, fra le righe il cui cluster ha un tema (post-02): quota con il tema in ≥ 3 dei primi 5
  titoli: da misurare (base stimata ~50%) a **≥ 85%**.
- Il caso B scende sotto il 5%.
- REOZrGNRr3: le righe buone attuali restano buone a occhio (i 12 titoli non cambiano di più di 3
  posizioni in testa).
- Il tempo di `POST /scaffali` resta < 4 s (oggi 3,5 s).

## File

`services/graph/interessi.py` (`scaffali`, nuova `_riordina_per_tema`), `parametri.py`.
