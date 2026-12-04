# Giro 2 — `deep-engine`

Leggi [`GIRO2-COMMON.md`](GIRO2-COMMON.md) (e `COMMON.md`). Regola unica: **nessuna frase senza prova**.
Questo giro aggiunge, non riscrive.

## Documenti che possiedi

- `docs/DUCKDB_ARCHITECTURE.md`
- `docs/AI_ENGINE.md`
- `docs/LIBRARY_MODULE.md`
- `docs/PROFILE_AND_IDENTITY.md`

Non toccare `INDEX.md` (lo aggiorna il master), né documenti di altri.

## Cosa manca, secondo me — verificalo, non fidarti

Guarda il codice e decidi tu; queste sono le piste più promettenti.

**`LIBRARY_MODULE.md`** — `src/library/`
- Gli export **pubblici** di `src/library/index.js`: firma di ogni funzione, argomenti, forma del ritorno.
  Oggi il documento racconta il dominio ma non è un riferimento consultabile.
- Collezioni Mongo e **indici** reali (`src/library/models/*.js`): quali campi sono indicizzati, quali
  vincoli di unicità, cosa succede se l'indice manca.
- `semiDi`: la forma esatta di `seeds` e `counts` (tipi di chiave, campi per voce), con `file:riga`.
- La coda di conversione: `BATCH_SIZE`, `MAX_CONVERSION_ATTEMPTS` e gli altri numeri — ognuno con la sua
  riga, non «circa».
- Cosa **non** c'è: il documento del giro 1 dice che in `src/library/` non c'è coda poster. Verifica e, se
  è vero, dillo esplicitamente: sapere dov'è il confine vale quanto sapere cosa c'è.

**`PROFILE_AND_IDENTITY.md`** — `src/profile/`, `src/configurazione/`, `src/models/`
- I **5 modi**: tabella con nome, cosa attiva, cosa disattiva, dove è definito (`file:riga`).
- `selettoriEffettivi`: la funzione che li calcola, input e output.
- `chiaveEffettiva` / `chiaveGlobale` in `src/configurazione/chiavi.js`: precedenza reale fra chiave utente
  e chiave globale, e il degrado quando nessuna delle due c'è.
- `profileStaleness`: quali campi decidono che un profilo è stantio, con la soglia e la sua riga.
- I modelli in `src/models/`: per ciascuno, collezione, campi chiave, indici. Tabella, non prosa.

**`DUCKDB_ARCHITECTURE.md`** — `src/indice/`
- La superficie pubblica di `src/indice/index.js`: `query` vs `queryRaw` (la trappola citata nel giro 1),
  con le righe.
- Il lock: quali variabili d'ambiente, quale messaggio d'errore, cosa fa il processo che arriva secondo
  (`duckDbStore.js`).
- Gli artefatti: elenco con nome file, cosa contiene, dimensione se la ricavi da un `ls`/`stat` (e allora
  data la misura come «al 04/12/2026»), e quali sono gitignorati.
- `people.db`: schema delle due tabelle e le soglie di ricerca per prefisso.

**`AI_ENGINE.md`** — `src/ricerca/`
- La tabella dei **16 operatori**: chiave, forme accettate, tipo (`lista`/`valore`/`flag`/`numero`). Sono
  già elencati? Se sì, aggiungi le **forme** e i comparatori (`>`, `<`, `≤`, `≥`) con `pianificatore.js`.
- L'ordine di risoluzione (lessico → `people.db` → sorelle): dove si decide, con `file:riga`.
- I limiti: quanti risultati, che cosa succede oltre, chi applica lo `skip`.

## Fonti che puoi consultare per il *perché* (senza copiarne le conclusioni)

`.scratch/ricerca-senza-llm/`, `.scratch/confini/issues/` (14, 15, 16, 19, 21, 22, 26, 36, 38, 42, 48, 49,
51, 53, 54), `.scratch/profili-e-identita/`, `.scratch/ingestione-hardening/`.

## Report

```
REPORT: <n. fatti aggiunti per documento + cosa hai rifiutato perché non provabile>
DOCS: <file>
REGISTRO: .scratch/docs-refresh/aggiunte-deep-engine.md — <n> righe
STALE_TROVATI: <elenco breve>
VERIFICA: <git status --porcelain: solo i tuoi .md + il registro? sì/no>
```
