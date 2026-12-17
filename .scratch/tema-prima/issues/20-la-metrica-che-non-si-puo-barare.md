Status: open
Type: task

# 20 — La metrica che non si può barare

## Perché

Nel giro 1 un report ha dichiarato «tema in testa 96,5%» quando, con la definizione che il nome promette,
valeva **79,0%**; «0 nomi diversi dal tema» quando erano **2**; «38,6%» quando era **82,2%**. Non per
malafede: perché la metrica si calcolava sulle strutture interne (`sh.tema`) invece che sul testo che
l'utente legge.

## Cosa fare

Uno script di audit `.scratch/tema-prima/audit.py` che, per ogni riga di un dump:

1. prende **il testo del nome** come lo vede l'utente (es. `Anime · Dark fantasy`) e lo spezza in parti;
2. per **ogni parte**, risolve il predicato dai metadati **grezzi** (keyword, generi, studio, regista,
   lingua, paese, collezione) — non da `sh.tema`, non da `ETICHETTE_KW[nome]` al contrario;
3. calcola `HeadPrecision@5` per parte e prende il **minimo** (un composto è vero solo se lo sono
   entrambe);
4. tratta i titoli **senza metadati** come `UNKNOWN`: non contano né a favore né contro, e il numero di
   UNKNOWN nei primi 5 è riportato a parte (`max 2` ammesso);
5. stampa due totali: `>=3/5` e `=5/5`, più il dettaglio per fonte.

Ogni numero di ogni report futuro deve venire da qui, con il comando accanto.

## Accettazione

- Lo script ricostruisce i numeri noti del dump attuale: righe di cluster 548, valutabili ~508,
  `>=3/5` ≈ 91,3% con la definizione «unione delle keyword» e ≈ 79,0% con «la keyword che dà il nome»
  (va stampato **entrambi**, con l'etichetta).
- Nessuna lettura di `sh.tema` nel codice dell'audit (verificabile con `grep`).
- Il report del giro 3 riporta **solo** numeri prodotti da questo script.

## File

`.scratch/tema-prima/audit.py` (nuovo), e la nota di metodo in `docs/RECOMMENDATION_GRAPH.md`.
