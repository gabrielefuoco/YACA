# Regole comuni — refresh della documentazione YACA

Valgono per **ogni** slave di questa mappa. Le regole specifiche stanno nel brief dello slave.

## 1. Cosa puoi toccare

- Repository: `C:/Users/gabri/APP/YACA`, branch `main`, **in place** (nessun worktree).
- Puoi **creare e modificare solo file `.md` dentro `docs/`**, e solo quelli elencati nel tuo brief.
- **Vietato** modificare codice, test, configurazioni, `package.json`, `.scratch/`, `services/*/data`,
  artefatti `.npz`/`.parquet`, `frontend/`, `ops/`. Sono tutti in **sola lettura**.
- **Vietato** eseguire `git add`, `git commit`, `git stash`, `git checkout`, `git reset`, `git worktree`.
  Lascia le modifiche nel working tree: committa il master alla fine.
- Alla fine devi poter mostrare che `git status --porcelain` elenca **soltanto** `.md` in `docs/`.
  Se compare altro, ripristina quei file (`git checkout -- <path>`) e segnalalo.

## 2. Cosa non eseguire mai

- Non avviare server, non fare `npm install`, `npm test`, `npm run build`, `tsc`, `jest`, `pytest`,
  `docker`, né chiamate di rete. Il lavoro è **lettura statica**.
- Se ti serve davvero eseguire `node -e` per un dubbio circoscritto: sempre con `timeout` e sempre
  chiudendo con `process.exit(0)` — un `require` di un modulo del prodotto apre ioredis/mongoose e
  **non esce più** (è successo: otto ore di comando bloccato). Preferisci `grep`/`sed -n`.

## 3. Come si scrive il documento

Il registro della casa (guardane un paio prima di scrivere: `docs/ENGINE.md`, `docs/RECOMMENDATION_GRAPH.md`,
`docs/DUCKDB_ARCHITECTURE.md`):

- **Lingua: italiano.** Titolo `# …`, un paragrafo d'apertura che dice a chi serve il documento e cosa
  risponde, poi sezioni numerate `## 1. …`.
- **Riferimenti tecnici sempre cliccabili**, relativi a `docs/`:
  `[src/indice/compiler.js](../src/indice/compiler.js)` oppure, con la riga,
  `[src/library/reader.js:41](../src/library/reader.js#L41)`. Ogni `file:riga` che scrivi lo hai
  **aperto e controllato adesso**: file esistente, riga che contiene ciò che dici.
- **Le misure si datano.** Un numero senza data invecchia in silenzio: `p50 1,5 s (misurato 26/11/2026)`.
- **Non si inventa niente.** Niente prestazioni, niente conteggi, niente nomi di funzioni a memoria.
  Se un dato non è verificabile, dichiaralo come stima o non scriverlo.
- **Le trappole già pagate** vanno in callout `> [!IMPORTANT]` o `> [!NOTE]`, con il perché — sono la
  parte più utile del documento per chi ci sbatte contro.
- **Le decisioni superate si marcano**, non si cancellano:
  `> **Superata il <data>** dal ticket <N> della mappa `<nome>`: <perché>.`
- Niente marketing, niente aggettivi ("potente", "rivoluzionario"), niente elenchi di file senza una frase
  che dica cosa fanno. Frasi brevi, sostantivi concreti.
- Mantieni lo stile di titoli già usato nel file che stai modificando (alcuni usano emoji nelle sezioni,
  altri no): non introdurre un registro nuovo.
- Ogni link relativo del documento deve risolvere. Verifica i path che tocchi.

## 4. Il codice vince, i ticket spiegano

- La documentazione descrive **il codice com'è adesso**. I ticket di `.scratch/` raccontano *come ci si è
  arrivati*, le misure, i vicoli ciechi, le decisioni poi ribaltate.
- Quindi: **leggi i ticket prima di scrivere**, per capire perché una cosa è fatta così — e **verifica
  sempre sul codice** se quella cosa è ancora così. Un ticket che dice «aggiungeremo X» non autorizza a
  documentare X: guarda se X c'è.
- Il ticket è la fonte del **perché**; il codice è la fonte del **cosa**.

## 5. Il report finale

Le **ultime righe** del tuo output devono essere il report, perché è quello che il master legge:

```
REPORT: <una riga: cosa hai aggiornato e i numeri chiave>
DOCS: <file toccati, separati da virgola>
CREATI: <file nuovi, o "nessuno">
STALE_TROVATI: <problemi di documentazione trovati e NON risolti da te perché fuori dal tuo perimetro>
VERIFICA: <esito di `git status --porcelain` — solo .md? sì/no>
```
