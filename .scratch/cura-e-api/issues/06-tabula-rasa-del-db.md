Status: open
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
