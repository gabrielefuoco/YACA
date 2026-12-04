# Giro 2 — brief comuni: solo aggiunte vere

Leggi prima [`COMMON.md`](COMMON.md). Questo giro **non riscrive**: aggiunge dettagli mancanti. E la regola
che vince su tutte è una sola.

## La regola: nessuna frase senza prova

Ogni frase che aggiungi deve avere una prova che hai **aperto in questa sessione**:

- un `file:riga` verificato (il file esiste, la riga contiene quello che dici), oppure
- un comando eseguito qui di cui riporti l'output (`grep -c …` → N), oppure
- se la prova è un **commento nel codice**, va detto: «secondo il commento in `src/x/y.js:12`».

Se non hai la prova, **non scrivi**. Non «probabilmente», non «sembra», non «dovrebbe», non «in futuro».
Un documento corto e vero vale più di uno lungo e plausibile: il giro precedente ha appena tolto
2.332 righe, non le rimettiamo.

In particolare, sono **vietati**:

- numeri non misurati in questa sessione e non datati come misura storica (una misura vecchia resta solo
  con la sua data, e non si «arrotonda»);
- prestazioni, conteggi, soglie «a memoria»;
- affermazioni su cosa il codice «intende fare»;
- duplicare quello che un altro documento già dice: **linkalo**.

## Cosa aggiungere (e cosa no)

Aggiungi **contratti e fatti verificabili**, cioè le cose che chi apre il codice vuole sapere e che oggi
mancano:

| Sì | No |
|---|---|
| firme degli export pubblici (nome, argomenti, forma del ritorno) | architettura narrata di nuovo |
| collezioni Mongo, indici, chiavi di partizione | opinioni, «sarebbe meglio» |
| namespace di cache e TTL reali | roadmap, TODO, «in futuro» |
| codici di errore, status HTTP, comportamenti di degrado | aggettivi |
| costanti magiche (batch, timeout, limiti) con `file:riga` | elenchi di file senza una frase che li spieghi |
| variabili d'ambiente lette **davvero**, con default | variabili che esistono solo in `.env.example` |
| formati di dato: grammatica degli id, forma del JSON | storia (se non è una trappola, non serve) |
| **ciò che non c'è** («non esiste», «rimosso il …») | |
| trappole con la prova che sono ancora trappole | |

## Regole di ingaggio

- Solo i file `.md` elencati nel tuo brief, dentro `docs/`. **Non creare file nuovi.**
- In più puoi scrivere **un solo** file fuori da `docs/`: il tuo registro
  `.scratch/docs-refresh/aggiunte-<nome-slave>.md`. Nient'altro.
- Niente `git add`/`commit`. Niente server, test, build, chiamate di rete. Lettura statica.
- Se trovi un difetto in un documento **non tuo**, non correggerlo: mettilo in `STALE_TROVATI`.
- Se un documento del tuo elenco è già corretto e completo, **dichiarlo e fermarti**. Non riempire.

## Il registro delle aggiunte (obbligatorio)

Nel file `.scratch/docs-refresh/aggiunte-<nome-slave>.md` scrivi **una riga per ogni fatto aggiunto**:

```
| documento | fatto aggiunto (in breve) | prova |
|---|---|---|
| LIBRARY_MODULE.md | semiDi restituisce {seeds, counts} | src/library/seeds.js:90-118 |
| DUCKDB_ARCHITECTURE.md | 3 namespace di cache L2 | src/cache/index.js:28-40 |
```

Questo registro è come il master verifica: una riga senza prova viene rifiutata, e con lei la frase nel
documento.

## Report

```
REPORT: <quanti fatti aggiunti, su quali documenti, e cosa hai deciso di NON aggiungere perché non provabile>
DOCS: <file toccati>
REGISTRO: .scratch/docs-refresh/aggiunte-<nome>.md — <n> righe
STALE_TROVATI: <elenco breve>
VERIFICA: <git status --porcelain: solo i tuoi .md + il registro? sì/no>
```
