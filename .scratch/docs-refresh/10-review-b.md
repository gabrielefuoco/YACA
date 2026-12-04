# Brief — `docs-review-2` (revisione, emivita B)

Leggi prima [`COMMON.md`](COMMON.md): regole di casa e restrizioni. Vale anche che **non correggi** i
documenti dell'emivita A: quelli hanno un altro revisore.

## Contesto

Otto slave hanno appena riscritto `docs/` modulo per modulo. Tu sei la revisione: gli altri hanno guardato
il proprio giardino, tu guardi se il giardino sta insieme. Il tuo lavoro non è «riassumere meglio», è
**trovare e correggere il falso**.

Il criterio, uno solo: *un lettore che apre il codice con questo documento a fianco deve trovare quello che
il documento dice, con la riga giusta.*

## Documenti che possiedi (e sono gli unici che puoi toccare)

- `docs/LIBRARY_MODULE.md`
- `docs/ALGORITHMS.md`
- `docs/DUCKDB_ARCHITECTURE.md`
- `docs/AI_ENGINE.md`
- `docs/ENGINE.md`
- `docs/RECOMMENDATION_GRAPH.md`
- `docs/DEPLOYMENT_HOME_SERVER.md`
- `docs/TIMER_DOPPIAGGI.md`
- `docs/TIMER_POSTER.md`
- `docs/TESTING_UTILITIES.md`
- `docs/storico-script.md`
- `docs/CHANGELOG.md` — **solo tuo**: verifica che le voci recenti (25/11 → 01/12) corrispondano ai commit
  reali (`git log --oneline --date=short --format='%ad %s' -60`) e aggiungi quelle mancanti, nello stile
  delle esistenti. Non inventare voci.
- `docs/todo/*.md` — sola lettura, per capire cosa è già previsto e non è un difetto

Gli altri documenti (`STREMIO_INTERNALS`, `INTEGRATIONS`, `EPISODE_BADGES`, `KITSU_MAPPING`,
`CATALOG_LOGIC`, `PRESETS`, `PRESETS_DATE`, `PROFILE_AND_IDENTITY`, `FRONTEND`, `INDEX`) sono di
`docs-review-1`: puoi **leggerli** per coerenza e segnalare in `STALE_TROVATI`, ma **non modificarli**.

## Cosa devi fare, in quest'ordine

1. **Verifica meccanica dei riferimenti.** Estrai da ogni documento del tuo elenco tutti i link relativi
   (`[testo](percorso)` e `[testo](percorso#Lnn)`) e controlla che il file esista; per i `#Lnn`, che la riga
   esista e contenga ciò che il testo dice. Puoi scrivere lo script in `%TEMP%`, **mai nel repo**. Riporta
   il numero di riferimenti controllati e quanti erano rotti.
2. **Verifica dei fatti e delle misure.** Questa emivita è piena di numeri: latenze, RSS, conteggi di nodi,
   righe di dataset, MB di artefatti. Per ognuno: è ancora vero? è datato? È il punto in cui i documenti
   mentono più facilmente. Un numero non rimisurabile resta solo se **datato come misura storica**.
3. **Le trappole.** `RECOMMENDATION_GRAPH.md` e `ENGINE.md` elencano trappole già pagate; verifica
   che siano ancora trappole e non storia. Una trappola risolta va marcata superata, non cancellata.
4. **Coerenza interna a `docs/`.** Gli stessi concetti devono avere lo stesso nome ovunque (il servizio
   grafo, la porta del motore, il modulo Pool, gli stati dell'ingestione). Elenca le divergenze e allineale.
   In particolare: `ALGORITHMS.md` e `RECOMMENDATION_GRAPH.md` si sono divisi il tema Pool/grafo — verifica
   che non ci siano due descrizioni divergenti dello stesso flusso, e che i link incrociati siano giusti.
5. **Il registro.** Non deve passare: inglese misto all'italiano, aggettivi di marketing, misure senza data,
   elenchi di file senza una frase che dica cosa fanno, link relativi rotti, sezioni che descrivono codice
   cancellato senza marcatura. Correggi tu.
6. **I comandi.** In `DEPLOYMENT_HOME_SERVER.md`, `TIMER_*.md`, `TESTING_UTILITIES.md` ogni comando deve
   essere eseguibile oggi: verifica i nomi dei servizi in `docker-compose.yml`, i path delle unità in
   `ops/`, gli script citati in `scripts/`.

## Rilievi ereditati

Prima di iniziare, leggi [`rilievi.md`](rilievi.md): la lista dei sospetti raccolti dagli slave di
stesura. Ogni riga indica chi la verifica: tu o l'altro revisore. Un rilievo non è una verità —
confermalo sul codice prima di scriverlo in un documento.

## Ticket da leggere (spiegano il perché — e ti dicono cosa è già stato deciso)

- `.scratch/confini/issues/` — **tutti i 60 ticket** della mappa dei confini: è la mappa che ha deciso dove
  vive ogni cosa, e quindi la chiave per giudicare se un documento attribuisce una responsabilità al modulo
  sbagliato. Leggi almeno `map.md` e i ticket dei moduli della tua emivita
  (01, 07, 08, 09, 10, 12, 13, 14, 15, 16, 18, 19, 20, 22, 25, 29, 30, 34, 38, 39, 41, 42, 43, 45, 48, 50,
  51, 53, 54, 55, 57, 58).
- `.scratch/grafo-servibile/`, `.scratch/righe-vive/`, `.scratch/distillazione-grafo/`,
  `.scratch/ricerca-senza-llm/`, `.scratch/ingestione-hardening/` — le fonti primarie dei documenti che
  revisioni.
- `.scratch/audit2/` … `.scratch/audit6/`, `.scratch/verifica-generale/` — audit e verifiche successive.

## Cosa NON fare

- Non riscrivere un documento da capo se non è rotto: la revisione è chirurgica.
- Non toccare codice, `ops/`, `scripts/`, `.scratch/`, `README*`.
- Non toccare i documenti dell'emivita A.

## Report

```
REPORT: <sintesi della revisione + numeri: riferimenti controllati / rotti / corretti, misure contestate>
DOCS: <file toccati>
CREATI: <o "nessuno">
STALE_TROVATI: <problemi trovati e NON corretti perché fuori perimetro (emivita A, codice, README)>
VERIFICA: <esito git status --porcelain: solo .md? sì/no>
```
