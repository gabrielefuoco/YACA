Status: open
Type: task

# 31 — Predicato a firma (CNF) + GENRE_MASK + Width Index

## Perché

`Purity@12` dice 100% e i valutatori trovano **14-26 righe su 630 col nome falso**:
*Documentari sportivi* con 7 film di finzione sul pugilato, *Cyberpunk* con film sull'IA,
*Animazione per famiglie* con Švankmajer. La causa: **il predicato è l'unione delle keyword del
concetto**, non la firma del nome. E il canone **non ha i generi TMDB** (`metadati-canone.npz` ha
solo `generi_sha`, un'impronta): i parquet in `.cache/tmdb` hanno la colonna `genres`.

## Cosa fare

1. **`GENRE_MASK`**: array `uint32` (76.497) in `metadati-canone.npz` (bit dei generi TMDB), estratto
   dai parquet con uno script in `services/graph/upstream/` (stessa forma di `estrai-lingue-paesi.py`).
   ~300 KB.
2. **Predicato a clausole (CNF)** al posto del sacco di keyword, per le voci che affermano un formato o
   un ambito: `struttura obbligatoria` (genere/anime/adulto/lingua/paese) **AND** `firma obbligatoria`
   **AND** `contenuto (≥k keyword)`; es.
   *Documentari sportivi* = `genre 99 (Documentary) AND (sport|boxing|athlete|…)`;
   *Animazione per famiglie* = `genre 16 AND NOT adulto AND (genre 10751 OR tono ≤ 0) AND
   NOT(surrealism|avant-garde|macabre|adult animation)`.
   Il codice di riferimento è in `C:/Users/gabri/AppData/Local/Temp/yaca-full/risp.txt` §4.1
   (`SignaturePredicate`, `valuta_predicato_vettorizzato`) — da adattare ai nostri nomi: **non** è
   scritto contro il nostro codice (l'autore non ha potuto leggere `interessi.py`, `tassonomia.py`,
   `etichette_kw.py`, `servizio.py`).
3. **Width Index offline** (4 segnali, <3 s): `non_sig_dominance` (quota dell'estensione che non porta
   la firma), `genre_entropy`, `axis_spread` (tono/complessità), `leave_out_coherence` (coseno medio
   dopo aver azzerato le colonne del concetto). Applicato alle 47 voci di tassonomia + 365 etichette;
   le voci con `width_index > 0.50` o `non_sig_dominance > 0.40` vanno convertite a predicato CNF.

## Accettazione

- `GENRE_MASK` nell'artefatto, con manifest; 0 regressioni sui test esistenti.
- ≥ 20 voci convertite a predicato a firma; l'elenco con il loro Width Index nel report.
- **Sanity check sui 3 casi citati**: su `23_random`, `35_random`, `36_random` le righe con nome
  *Documentari sportivi*, *Animazione per famiglie*, *Cyberpunk* o spariscono o cambiano contenuto;
  `Purity@12` resta ≥ 90% **misurata con il predicato nuovo**.
- Righe servite: perdita di righe buone **< 10** su 630; SBAGLIATE attese −3,5/+−6 punti (si misura).
- `test_documentari_sportivi_non_accetta_film_di_finzione`,
  `test_il_width_index_segnala_le_voci_larghe` (≥ 10 voci note).

## File

`services/graph/upstream/estrai-generi.py` (nuovo), `services/graph/data/metadati-canone.npz` (nuovo
campo), `services/graph/tassonomia.py`, `interessi.py`, `parametri.py`.
