Status: resolved
Type: task
Blocked by: 01

# 06 — Tabula rasa: si pulisce il db, non si migra

## Perché

Decisione del grilling: **nessuna migrazione** — non ci sono utenti reali, c'è un profilo di
prova. Le cinque caselle e tutto ciò che è stato salvato per modo vanno buttati, non mappati.
Il ticket 01 di `profili-e-identita` aveva già scelto «tabula rasa» una volta: la stessa scelta,
rifatta sul modello nuovo.

## Cosa deve uscire

- L'elenco esatto delle collezioni e dei campi da ripulire, dettato dal ticket 01 (caselle di
  modo, ui state per modo, ordini cataloghi per modo, `TasteProfile` per modo, ricette…).
- Uno script una tantum, eseguito una volta, che non lasci dati del modello superato letti per
  sbaglio.
- Verifica: un account che fa login riparte con il profilo creato secondo 01; la home automatica
  funziona; nessun documento orfano del modello vecchio.

## Cosa NON deve uscire

- Un livello di compatibilità o un fallback «se c'è il campo vecchio, leggilo»: è il genere di
  cosa che resta per anni e sbaglia in silenzio.

## Come si verifica

Il conteggio delle collezioni prima/dopo; un giro completo di login → profilo → home → manifest su
db pulito.

## Esito

Fatto. Nessuna migrazione e nessun livello di compatibilità: i dati del modello superato si buttano.

**Elenco esatto di ciò che si butta** (in `scripts/tabula-rasa-profili.js`, eseguito una volta):

| collezione | perché |
|---|---|
| `addonconfigs` | profili con `modo`, `config.activeModo`, `config.cataloghi[modo]`, `config.sliders`, `profiles[].settings.typeSelectors`/`kidsMode`, `profiles[].catalogs` come definizioni, id `global`/`modo_*` |
| `tasteprofiles` | gusto per (owner, modo/global) |
| `watchhistories` | cronologia per modo e copia unica `global` |
| `profileuistates` | stato UI per modo |
| `userlibraryorders` | ordine libreria per profilo/modo |
| `recommendationimpressions` | impressioni con la chiave del profilo/modo vecchio |

**Cosa resta**: `useraccounts` (le credenziali), `userlibraryitems` e le mappature IMDb/TMDB (la libreria è dell'account, non del modo).

**Verifica**: lo script è in dry-run di default (`--apply` per eseguire) e stampa il conteggio prima/dopo per collezione; un account che fa login riparte con il profilo «Generale» (`tests/tabulaRasaProfili.test.js`: lista, conteggi prima/dopo, profilo di partenza completo e senza campi del modello superato, id opachi distinti).

Nessun fallback «se c'è il campo vecchio, leggilo»: i campi vecchi non sono nello schema (`strict` li scarta) e nessun percorso li legge.
