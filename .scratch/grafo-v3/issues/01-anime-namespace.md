Status: open
Type: task
Blocked by: —

# 01 — `ANIME` non è più un unico set di id numerici

## Perché (misurato il 10/12/2026)

`canon.metadati()` costruisce **un solo `set()` di interi TMDB** (`anime_ids`) in cui finiscono
`animeTmdbIdsMovie`, `animeTmdbIdsShow` e tutti i `themoviedb_id` di `anime-list-mini.json`; poi applica
`if int(id) in anime_ids: ANIME[riga] = True` **sia a `movies.parquet` sia a `tv.parquet`**.

Poiché su TMDB molti id numerici esistono sia come film sia come serie, un film occidentale che condivide
l'id con una serie anime viene marcato `ANIME = True`:

```
anime-list: 316 id presenti in entrambe le liste (film e serie)
nel canone: 2.361 FILM marcati ANIME
   · veri positivi (id nella lista FILM anime):      119
   · FALSI POSITIVI:                               2.242
        di cui per collisione con una SERIE anime:   876
The Social Network · I Tenenbaum · Monster House · Jupiter Ascending · Scary Movie 5  → ANIME=True
```

Conseguenza doppia e silenziosa: nel modo `film` (`anime: exclude`) **2.242 film non-anime vengono esclusi**;
nel modo `anime` (`only`) quegli stessi film **entrano** come anime.

## Cosa deve uscire

1. **Due insiemi separati**: `anime_ids_movie` (da `animeTmdbIdsMovie` + le voci `type == "MOVIE"` di
   `anime-list-mini.json`) e `anime_ids_tv` (da `animeTmdbIdsShow` + le voci `TV`/`OVA`/`ONA`). Il flag si
   costruisce **per parquet**: i film si confrontano solo con la lista film, le serie solo con la lista serie.
2. Se una fonte non distingue il tipo (es. `anime_mapping.json` con `certifiedTmdbIds` senza medium), quella
   lista va applicata **solo alle serie** e **dichiarata** nel log — mai a entrambi: è l'errore che stiamo
   correggendo.
3. Il log di build deve dire quante voci sono finite in ciascun insieme e quanti titoli hanno il flag, per
   medium.
4. **Test**: un fixture sintetico con un film e una serie che condividono lo stesso id numerico; il film non
   deve risultare `ANIME` se l'id è solo nella lista serie. E un test che i `type == "MOVIE"` finiscano in
   `anime_ids_movie`.

## Cosa NON deve uscire

- Non cambiare il significato del flag per le serie: oggi è corretto per costruzione, e i 2.802 titoli
  marcati serie-anime restano.
- Non inventare un proxy per i film senza id (niente `genres == Animation`): il flag è «certificato», non
  dedotto.
- Non toccare `metadati-canone.npz` da qui: è un artefatto servito, lo rigenera il master sul mate.

## Come si verifica

1. `py -m pytest services/graph/tests -q` → 0 failed.
2. Dopo la rigenerazione dell'artefatto (ops, sul mate): i film marcati `ANIME` scendono da **2.361** a
   ~119-150, e *The Social Network*, *I Tenenbaum*, *Monster House*, *Jupiter Ascending*, *Scary Movie 5*
   **non** sono più `ANIME`. Va incollato il conteggio prima/dopo.
3. `py -m graph.assi --build` no: il controllo è su `canon.metadati()`.

---

## Riferimento Senior

§0.1 (il bug, con la meccanica esatta) e §3 (perché va corretto prima di toccare il modello delle modalità).
