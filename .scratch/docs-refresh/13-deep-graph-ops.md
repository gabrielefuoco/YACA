# Giro 2 — `deep-graph-ops`

Leggi [`GIRO2-COMMON.md`](GIRO2-COMMON.md) (e `COMMON.md`). Regola unica: **nessuna frase senza prova**.
Questo giro aggiunge, non riscrive.

## Documenti che possiedi

- `docs/ENGINE.md`
- `docs/RECOMMENDATION_GRAPH.md`
- `docs/ALGORITHMS.md`
- `docs/DEPLOYMENT_HOME_SERVER.md`
- `docs/TIMER_DOPPIAGGI.md`
- `docs/TIMER_POSTER.md`
- `docs/TESTING_UTILITIES.md`
- `docs/storico-script.md`

Non toccare `INDEX.md` né `CHANGELOG.md` (li gestisce il master), né documenti di altri.

## Cosa manca, secondo me — verificalo, non fidarti

**`RECOMMENDATION_GRAPH.md`** + **`ENGINE.md`** — `services/graph/`
- Il **contratto** delle tre rotte come specifica: campi del payload in ingresso (obbligatori, ammessi,
  rifiutati — c'è una `ALLOWED_SEED_KEYS` da citare), forma della risposta, codici di errore, e i limiti
  (`cap` massimo, numero di semi).
- La distinzione **V46 servito / V45 congelato**: una tabella con `|| dove sta cosa | file:riga ||` —
  quali artefatti, quale lock, quale rollback. Il giro 1 l'ha scritta in prosa in tre documenti; qui serve
  il riferimento secco.
- `GET /health`: tutti i campi che restituisce e da dove vengono.
- Gli iperparametri: quali sono in `parametri.py`, quali nel lock, e quali di quei valori **sono anche in
  un altro documento** (se un numero vive in due posti, il lettore deve sapere quale è la fonte).

**`ALGORITHMS.md`** — `src/pool/`, `src/profile/ProfileScorer.js`
- La **formula** come si legge: simboli, range, e la riga di codice di ciascun termine. Se la formula è già
  scritta, verifica che i pesi citati esistano ancora nel codice e che i numeri coincidano.
- La divergenza fra formula IMDb Node (`300 / 6.5`) e le formule SQL: dov'è ciascuna, con le righe.
- Il decadimento delle impressioni: la formula, i parametri, e dove stanno.

**`DEPLOYMENT_HOME_SERVER.md`** — `docker-compose.yml`, `ops/`, `.github/workflows/`
- La tabella **servizio → immagine → comando di salute → dipendenze**: una riga per container, presa dal
  compose.
- Le variabili d'ambiente **per servizio**: chi le legge, con il file. (La tabella globale è in `INDEX.md`:
  qui servono quelle che cambiano il comportamento di un container specifico.)
- La catena di deploy con i file: quale workflow, quale immagine, quale watchtower.

**`TIMER_DOPPIAGGI.md`** + **`TIMER_POSTER.md`** — `ops/*.service`, `ops/*.timer`, `ops/*.sh`
- Per ogni unità: `OnCalendar`, `Persistent`, `RandomizedDelaySec` se ci sono, cosa esegue, dove scrive,
  come si verifica. **Tabella**, una riga per unità, valori presi dai file `.timer`.
- Cosa succede se due esecuzioni si sovrappongono (c'è un `flock`? dove?).

**`TESTING_UTILITIES.md`** — `tests/`, `package.json`, `pytest.ini`, `scripts/qa/`
- La mappa **area → suite**: quali file coprono quale modulo. Prendila dai nomi reali con un `ls`, non a
  memoria.
- I comandi esatti per eseguire un singolo file, una suite, e i test dei servizi.

**`storico-script.md`** — solo se serve: gli SHA sono già verificati. Se non hai nulla di vero da
aggiungere, **dichiarlo e non toccarlo**.

## Fonti per il *perché*

`.scratch/confini/issues/` (01, 07, 08, 09, 13, 18, 20, 25, 29, 30, 34, 57, 58),
`.scratch/grafo-servibile/`, `.scratch/v45-raccomandazioni-yaca/`, `.scratch/righe-vive/`,
`.scratch/ingestione-hardening/`.

## Report

```
REPORT: <n. fatti aggiunti per documento + cosa hai rifiutato perché non provabile>
DOCS: <file>
REGISTRO: .scratch/docs-refresh/aggiunte-deep-graph-ops.md — <n> righe
STALE_TROVATI: <elenco breve>
VERIFICA: <git status --porcelain: solo i tuoi .md + il registro? sì/no>
```
