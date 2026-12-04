# Brief — `docs-frontend`

Leggi prima [`COMMON.md`](COMMON.md): contiene le regole di casa e le restrizioni (solo `.md` in `docs/`).

## Obiettivo

Riallineare `docs/FRONTEND.md` alla SPA com'è oggi. `frontend/src/` è cambiato il 30/11/2026; il documento è
fermo al 29/11 e descrive React 19 + Next 16 con export statico. Verifica che sia ancora tutto vero, e
soprattutto documenta le cose che il documento oggi tace: come il client parla col backend (superficie di
dominio, non infrastruttura), il contratto di sessione, e cosa succede quando il backend degrada.

## Documento che possiedi (ed è l'unico che puoi toccare)

- `docs/FRONTEND.md`

## Codice da leggere

```
frontend/               package.json (versioni reali delle dipendenze), next.config.ts, tsconfig.json,
                        postcss.config.mjs, components.json
frontend/src/           struttura completa: app/ (o pages/), components/, lib/, hooks/ — leggi l'albero
                        prima con `find frontend/src -type f -name "*.ts*"`, poi i file che contano
frontend/README.md      cosa dichiara il frontend di sé
scripts/qa/preflight-deploy.js   se tocca il frontend
src/api/                configurazione.js, profilo.js, admin.js, auth/, configure/, middleware/
                        (le rotte che il client chiama davvero)
index.js                come il backend serve l'export statico e il catch-all
```

Domande a cui il documento deve rispondere, oggi:

1. **Versioni reali** di Next, React, e delle librerie di UI: leggile da `frontend/package.json`, non dalla
   documentazione. Se il documento dice «React 19 / Next 16» e il file dice altro, vince il file.
2. **Struttura dell'albero**: dove stanno le pagine, i componenti, lo stato, le chiamate. Un albero
   commentato (non un elenco nudo di file).
3. **Il contratto con il backend**: quali rotte il client chiama, con quale forma di sessione (cookie,
   CSRF), e quali rotte sono vietate al client. La regola «il client nomina solo il dominio e mai
   l'infrastruttura» è una decisione presa nella mappa `confini`: verifica se il codice la rispetta e
   documentala, con gli esempi giusti e quelli sbagliati.
4. **Export statico**: come viene prodotto, dove finisce (`frontend/out`), chi lo serve, e perché l'export è
   stato portato fuori dal processo Node (ticket 56).
5. **Degrado**: cosa vede l'utente se il backend non risponde, se il profilo non è ancora configurato
   («non ancora» ≠ «zero cataloghi», commit del 29/11), se l'addon non è sincronizzato.
6. **Debouncing / sincronizzazione addon**: il documento parla di debouncing degli aggiornamenti verso
   Stremio — verifica che esista ancora e dove.

## Ticket da leggere (obbligatorio — spiegano il perché)

- `.scratch/frontend-verifica/` — **tutto**: dal PDF alla cura dal telefono; i rilievi sono verificati riga
  per riga contro il codice (`ricerche/01-verifica-rilievi-frontend-pdf.md` è la fonte più densa).
- `.scratch/frontend-responsive/` — tutto: le decisioni di adattamento e cosa è stato scartato.
- `.scratch/confini/issues/` — `03-superficie-di-dominio.md`, `11-il-client-nomina-solo-il-dominio.md`,
  `17-export-statico-del-client.md`, `27-rilievi-della-revisione.md`,
  `56-l-export-di-next-fuori-dal-processo.md`.
- Poi `grep -rln "frontend/" .scratch/*/issues .scratch/*/ricerche` e leggi quel che salta fuori.

## Controlli finali

- Il documento deve restare utile a chi apre il codice: ogni affermazione architetturale con il file che la
  dimostra.
- Non toccare nulla sotto `frontend/`: sola lettura.
- Se trovi problemi di backend, mettili in `STALE_TROVATI`.

## Report

```
REPORT: <cosa hai aggiornato + versioni reali trovate>
DOCS: FRONTEND.md
CREATI: <o "nessuno">
STALE_TROVATI: <elenco breve>
VERIFICA: <esito git status --porcelain: solo .md? sì/no>
```
