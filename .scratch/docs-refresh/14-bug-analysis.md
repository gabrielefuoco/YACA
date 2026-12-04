# Brief — `bug-analysis` (pi)

Analisi dei bug trovati durante il refresh della documentazione. **Nessuna modifica al codice.**

## Input

[`bug.md`](bug.md): 17 bug in 6 gruppi (A–F), **già verificati dal master** con le prove. Non ripartire da
zero e non fidarti di un documento di `docs/`: riparti da `bug.md` e verifica sul codice.

## Cosa devi produrre

Un file nuovo: `.scratch/docs-refresh/bug-analysis.md`. **Una sezione per bug**, con questi campi:

1. **Verdetto**: `CONFERMATO` / `FALSO POSITIVO` / `DA DECIDERE`
2. **Causa radice**: `file:riga`, con la riga che la dimostra
3. **Impatto**: cosa succede davvero a chi usa il sistema. Per i test: cosa non viene eseguito.
4. **Fix minimo**: quale file, quali righe, cosa cambia. Se sono due modi possibili, il più piccolo e perché.
5. **Rischio del fix**: cosa può rompersi, e come accorgersene.
6. **Test**: se esiste già qualcosa che copre il caso, e quale test andrebbe scritto.

## Cosa puoi eseguire

Sì e utile:

- `py -m pytest services/graph/tests -q` (8 file, si raccolgono)
- `py -m pytest tests/test_x.py -q` per vedere l'errore esatto di un singolo file
- `npx jest <un-file>` — un file per volta, mai la suite intera
- `git log`, `git log -S`, `grep`, `node -e` **sempre con `process.exit(0)`**

No:

- avviare server o container, `npm install`, `npm run build`, `tsc`, chiamate di rete
- `git add`, `git commit`, `git checkout`, `git stash`
- modificare qualsiasi file che non sia `.scratch/docs-refresh/bug-analysis.md`

## Domande a cui il documento deve rispondere

**Gruppo A (3 file pytest con `ImportError`)** — la più importante.
- Cosa testavano quei tre file? Cercali in `git log --follow` per capire quando sono rimasti indietro.
- La copertura che offrivano **esiste altrove** in `services/graph/tests/` (8 file)? Elenca per ciascuno
  quale comportamento perdi se lo cancelli.
- Riparare costa quanto? Un `ImportError` su un simbolo scomparso può voler dire «il test è vecchio» o
  «il codice ha perso una funzione che serviva». Distingui i due casi: cerca dove è finita quella
  funzione (o se è stata deliberatamente rimossa in un commit).
- Raccomanda: **riparare** o **cancellare**, per ognuno dei tre, con l'argomento.

**Gruppo B (frontend)**
- `authGuest`: chi la chiama davvero? (grep dei call site, non solo la definizione). Se nessuno la chiama,
  è codice morto; se qualcuno la chiama, è un percorso rotto.
- `"Unauthorized"`: quale messaggio produce davvero il backend quando la sessione manca? Trova la
  funzione che risponde. Proponi il confronto corretto, o proponi di non confrontare per messaggio.
- `text-[10px]`/`text-[11px]`: è un problema di leggibilità o una scelta di densità? Guarda il contesto
  delle 16 occorrenze prima di giudicare.
- slider: trova i due scrittori e spiega la sequenza che produce la doppia scrittura.

**Gruppo E (logica)**
- `isKidsMode` calcolato e non restituito: chi legge `selettoriEffettivi(...)` e si aspetta quel campo?
  `grep -rn "selettoriEffettivi"` di tutti i call site. Se nessuno lo legge, è un calcolo inutile: dillo.
  Se qualcuno lo legge, è un bug.
- `PREFISSO_COMPARATORE` senza `=`: `voto = 8` è una frase che un utente scriverebbe? Che messaggio
  riceve? Il fix è aggiungere `=` alla regex o toglierlo alle altre due? Argomenta.

**Gruppo F (rotte legacy)**
Solo fotografia: quali rotte sono raggiungibili oggi, e chi le chiama (frontend, Stremio, nessuno).
**Non proporre rimozioni**: sono una decisione di prodotto.

## Report finale

Le ultime righe del tuo output:

```
REPORT: <n> confermati, <n> falsi positivi, <n> da decidere — e la raccomandazione sul gruppo A
QUALI: A1=…, A2=…, A3=…, B1=…, … (verdetto per ogni id)
```
