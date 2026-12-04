# Brief — `docs-review-1` (revisione, emivita A)

Leggi prima [`COMMON.md`](COMMON.md): regole di casa e restrizioni. Vale anche che **non correggi** i
documenti dell'emivita B: quelli hanno un altro revisore.

## Contesto

Otto slave hanno appena riscritto `docs/` modulo per modulo. Tu sei la revisione: gli altri hanno guardato
il proprio giardino, tu guardi se il giardino sta insieme. Il tuo lavoro non è «riassumere meglio», è
**trovare e correggere il falso**.

Il criterio, uno solo: *un lettore che apre il codice con questo documento a fianco deve trovare quello che
il documento dice, con la riga giusta.*

## Documenti che possiedi (e sono gli unici che puoi toccare)

- `docs/STREMIO_INTERNALS.md`
- `docs/INTEGRATIONS.md`
- `docs/EPISODE_BADGES.md`
- `docs/KITSU_MAPPING.md`
- `docs/CATALOG_LOGIC.md`
- `docs/PRESETS.md`
- `docs/PRESETS_DATE.md`
- `docs/PROFILE_AND_IDENTITY.md`
- `docs/FRONTEND.md`
- `docs/INDEX.md` — **solo tuo**: nessun altro lo tocca
- `docs/todo/*.md` — sola lettura, per capire cosa è già previsto e non è un difetto

Gli altri documenti (`LIBRARY_MODULE`, `ALGORITHMS`, `DUCKDB_ARCHITECTURE`, `AI_ENGINE`, `ENGINE`,
`RECOMMENDATION_GRAPH`, `DEPLOYMENT_HOME_SERVER`, `TIMER_*`, `TESTING_UTILITIES`, `storico-script`,
`CHANGELOG`) sono di `docs-review-2`: puoi **leggerli** per coerenza e segnalare in `STALE_TROVATI`, ma
**non modificarli**.

## Cosa devi fare, in quest'ordine

1. **Verifica meccanica dei riferimenti.** Estrai da ogni documento del tuo elenco tutti i link relativi
   (`[testo](percorso)` e `[testo](percorso#Lnn)`) e controlla che il file esista; per i `#Lnn`, che la riga
   esista e contenga ciò che il testo dice. Puoi scrivere lo script in `%TEMP%`, **mai nel repo**. Riporta
   il numero di riferimenti controllati e quanti erano rotti.
2. **Verifica dei fatti.** Per ogni affermazione tecnica forte — un nome di funzione, un endpoint, una
   variabile d'ambiente, un flag, un formato di id, una versione — apri il codice e conferma. Le
   affermazioni non verificabili o si datano come storiche o si tolgono.
3. **Coerenza interna a `docs/`.** Gli stessi concetti devono avere lo stesso nome ovunque (es. la chiave
   di cache, il modulo Pool, la porta della libreria, i profili). Elenca le divergenze e allineale.
4. **`docs/INDEX.md`** — è tuo, e va rifatto: deve elencare **tutti** i documenti esistenti in `docs/`
   (oggi `ENGINE.md` non c'è, per esempio), con descrizione vera e link corretti; la mappa Mermaid deve
   corrispondere ai moduli reali; la tabella delle variabili d'ambiente deve corrispondere a ciò che il
   codice legge davvero (`grep -rho "process\.env\.[A-Z_]*" src/ index.js | sort -u`).
5. **Il registro.** Non deve passare: inglese misto all'italiano, aggettivi di marketing, misure senza data,
   elenchi di file senza una frase che dica cosa fanno, link relativi rotti, sezioni che descrivono codice
   cancellato senza marcatura. Correggi tu.

## Rilievi ereditati

Prima di iniziare, leggi [`rilievi.md`](rilievi.md): la lista dei sospetti raccolti dagli slave di
stesura. Ogni riga indica chi la verifica: tu o l'altro revisore. Un rilievo non è una verità —
confermalo sul codice prima di scriverlo in un documento.

## Ticket da leggere (spiegano il perché — e ti dicono cosa è già stato deciso)

- `.scratch/confini/issues/` — **tutti i 60 ticket** della mappa dei confini: è la mappa che ha deciso dove
  vive ogni cosa, e quindi la chiave per giudicare se un documento attribuisce una responsabilità al modulo
  sbagliato. Leggi almeno `map.md` e i ticket dei moduli della tua emivita
  (23, 24, 32, 33, 35, 46, 47, 52, 61, 03, 11, 17, 27, 56, 21, 26, 36, 49).
- `.scratch/audit2/` … `.scratch/audit6/` — audit successivi: cerca i rilievi che riguardano la
  documentazione o le superfici che stai revisionando.
- `.scratch/nuvio-native/`, `.scratch/netflix-microgeneri/`, `.scratch/qc-cataloghi/`,
  `.scratch/profili-e-identita/`, `.scratch/frontend-verifica/` — le fonti primarie dei documenti che
  revisioni.

## Cosa NON fare

- Non riscrivere un documento da capo se non è rotto: la revisione è chirurgica.
- Non toccare codice, `frontend/`, `.scratch/`, `README*`.
- Non toccare i documenti dell'emivita B.

## Report

```
REPORT: <sintesi della revisione + numeri: riferimenti controllati / rotti / corretti, fatti contestati>
DOCS: <file toccati>
CREATI: <o "nessuno">
STALE_TROVATI: <problemi trovati e NON corretti perché fuori perimetro (emivita B, codice, README)>
VERIFICA: <esito git status --porcelain: solo .md? sì/no>
```
