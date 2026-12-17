Status: open
Type: task

# 10 — Igiene della mappa: con il ticket 04 la mappa È il naming

## Perché

Dal ticket 04 una riga il cui tema non ha voce in mappa **non viene servita**. Ogni errore della mappa o fa sparire una riga o arriva dritto all'utente. Review A e B hanno trovato:

- **8 chiavi che non esistono nel vocabolario** (16.944 keyword): `adult comedy`, `artificial intelligence`, `disney`, `dystopian`, `e-sports`, `k-drama`, `romantic comedy`, `yaoi`. Mai matchabili → righe in meno.
- **3 chiavi duplicate** (`mecha`, `magic`, `slasher`): 375 righe di mappa, 372 voci; nessun test se ne accorge.
- **10 token di `firma` fuori vocabolario** in `TASSONOMIA_36`: spengono la prova distintiva di 3 voci (Ghibli, Christie, DreamWorks).
- **etichette sbagliate** che possono uscire: `home alone` → «Casa vuota», `god` → «Dei», `medical` → «Medical».
- **117 voci su 372 mai temi** sul banco: coda non verificata.
- **voci discutibili** dichiarate dallo stesso slave: `based on tv series` → «Tratto da una serie», `original video animation (ova)` → «OAV», `carry on` → «Carry On», `step-sibling romance` → «Fratellastri e sorellastre», `male homosexuality` → «Omosessualità maschile».

## Cosa fare

1. Cancellare o correggere le 8 chiavi morte (verificare la forma vera nel vocabolario: `artificial intelligence (a.i.)`, `dystopia`, `romcom`…).
2. Togliere i 3 doppioni.
3. Invariante al posto della soglia numerica: il test «40-60 voci» → «300-450» diventa un test di proprietà — ogni chiave ∈ vocabolario, ogni valore ≤ `NAMING_MAX_CHARS`, nessun `&`, nessun `::`, valori unici **a meno di sinonimi dichiarati** (tabella a parte), iniziale maiuscola.
4. Correggere i token di `firma` fuori vocabolario (stesso controllo automatico su `TASSONOMIA_36`).
5. Rivedere a mano le etichette sbagliate e le discutibili: deciderle è del proprietario, lo slave **propone** una tabella (chiave, etichetta attuale, etichetta proposta, perché) e non le cambia finché non ha la risposta.
6. Le 117 mai usate: verificarne 20 a campione sui titoli del canone che le contengono; quelle che non descrivono i loro titoli escono.

## Accettazione

- `test_la_mappa_ha_chiavi_nel_vocabolario_e_valori_conformi` verde; chiavi fuori vocabolario: 0; doppioni: 0; token di `firma` fuori vocabolario: 0.
- Copertura del banco (ticket 01) non scende sotto l'85% aggregato.
- La tabella «discutibili» è nel report, con una riga per voce.

## File

`services/graph/etichette_kw.py`, `services/graph/tassonomia.py` (`firma`), test.
