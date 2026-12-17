Status: open
Type: task
Blocked-by: 08

# 11 — Superficie: nomi saga, badge, diagnostiche, script, documenti

## Perché

Cinque cose visibili al primo sguardo o che mentono a chi misura, emerse dalla review B.

## Cosa fare

**D5 — Nomi saga.** `nomina_da_saga` prepende «Altri come» a tutte le 15 righe-saga: (1) è lo stesso formato dell'astensione `_format_fallback` variante 1 — chi legge non distingue «collezione esatta» da «non lo so»; (2) 5 nomi su 15 superano i 32 caratteri (`Altri come Il ritorno dei morti viventi` = 39); (3) il test è stato adeguato all'esito invece di difendere l'invariante.

> **Decisione del proprietario.** Opzioni, in ordine di raccomandazione:
> - **nome secco del franchise** («Saw», «I Cavalieri dello zodiaco»): è l'unico caso in cui il nome è un *fatto* (la collezione TMDB), sempre ≤ 32, e la riga si riconosce dai titoli. Netflix fa così. È anche il comportamento di `HEAD` prima del 13/12.
> - **«Saga · X»**: esplicito, ma sfonda comunque i 32 caratteri sui nomi lunghi e va troncato.
> - **tenere «Altri come X»** e cambiare il formato dell'astensione (resta solo «Perché hai visto X»): si perde la varietà delle due formule voluta il 13/12.
>
> Lo slave implementa l'opzione **secca** come default e la espone con `NAMING_SAGA_PREFISSO = ""`, così la decisione è un parametro.

**D3 — Badge frontend.** `frontend/src/components/shared/CatalogItem.tsx:314` mostra la stringa `tema` in minuscolo per ~300 righe su 562. Aggiungere la mappa `tema → "Argomento"` (o "Tema"), e il tipo in `frontend/src/types/index.ts`.

**D4 — Diagnostiche.** `services/graph/runtime/bench_scaffali_v2.py:190, 295` contano solo `keyword`/`tassonomia`: in produzione `named_cluster_rate` → 0%, `pct_fallback` → 100%. Usare `FONTI_NOMINATE` e aggiungere `pct_tema`; il test deve usare `Shelf` con `nome_fonte="tema"`.

**D9 — Script di misura.** 5 script in `.scratch/` assegnano `P.CLUSTERING_PROVA_PONTE` (ritirato): l'assegnazione è un no-op silenzioso e `bench_ponte.py true/false` misura due volte la stessa cosa. Puntarli a `RIGHE_DA_TEMA` o cancellare le righe.

**D10 — Ricetta.** I brief esportano `YACA_ASSI_CANONE_PATH` e `YACA_KW_TFIDF_DIR`: il codice legge `ASSI_CANONE_PATH` e `KW_TFIDF_DIR`. Correggere in `BRIEF*.md` e nei report: chi cambia artefatti alternativi crederebbe di averlo fatto.

**Documenti.** `docs/RECOMMENDATION_GRAPH.md:160-176` (Regola 2 nomina da sola; stile ≤ 32), `docs/CHANGELOG.md:26-34` (classifica a quattro fonti; «la riga Saw si chiama Saw»): aggiornare al commit, con la voce della release in cima. `docs/AI_ENGINE.md` e `ALGORITHMS.md` non parlano del naming Python: nulla da fare.

**Cachefredda.** `impronta()` cambia (182 → 187 parametri): dopo il deploy la cache delle liste è fredda. Va scritto nel CHANGELOG, non è un bug.

## Accettazione

- Nessun nome servito oltre 32 caratteri (test esteso alle saga).
- Nessuna riga di astensione e nessuna saga con lo stesso formato.
- `bench_scaffali_v2` sul banco dà `named_cluster_rate` > 90%.
- `git grep -n "CLUSTERING_PROVA_PONTE"` → solo commenti storici.
- Frontend: nessun badge uguale a una chiave grezza di `nome_fonte`.

## File

`services/graph/tassonomia.py`, `services/graph/runtime/bench_scaffali_v2.py`, `frontend/src/components/shared/CatalogItem.tsx`, `frontend/src/types/index.ts`, `.scratch/*.py`, `.scratch/tema-prima/BRIEF*.md`, `docs/`.
