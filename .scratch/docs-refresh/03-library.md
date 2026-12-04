# Brief — `docs-library`

Leggi prima [`COMMON.md`](COMMON.md): contiene le regole di casa e le restrizioni (solo `.md` in `docs/`).

## Obiettivo

Due cose:

1. **Riallineare** `docs/LIBRARY_MODULE.md` al modulo Libreria com'è oggi (`src/library/` — ultimo commit
   10/11/2026, quindi il documento può essere ragionevolmente vicino, ma va verificato riga per riga).
2. **Scrivere da zero** `docs/PROFILE_AND_IDENTITY.md`: il modulo Profilo e il modulo Configurazione non
   hanno **nessun** documento, e sono cambiati molto (modi di profilo, identità di account, selettori,
   cataloghi di Esplora, decadimento, `UserAccount`). È il buco più grande di `docs/`.

## Documenti che possiedi (e sono gli unici che puoi toccare)

- `docs/LIBRARY_MODULE.md` (esistente)
- `docs/PROFILE_AND_IDENTITY.md` (**nuovo**, da creare)

Non toccare `docs/INDEX.md`: lo aggiorna il master alla fine, con il tuo report.

## Codice da leggere

```
src/library/            index.js, reader.js, seeds.js, identity.js, ingestion/, models/, traktFetchers.js,
                        syncRecommendations.js
src/profile/            index.js, door.js, context.js, profileContext.js, ProfileBuilder.js,
                        ProfileScorer.js (solo la parte di dominio, lo scoring lo documenta docs-pool),
                        modo.js, attivazioneModi.js, selettoriEffettivi.js, cataloghiEsplora.js,
                        profileStaleness.js, impressions.js, vectorElements.js, models/
src/configurazione/     index.js, door.js, chiavi.js
src/models/             UserAccount.js, UserConfig.js, UserCredentials.js, TasteProfile.js,
                        AddonConfig.js, ImdbToTmdbMapping.js, RecommendationImpression.js, SystemLog.js
src/db/                 connection.js  (infrastruttura: connessione e migrazioni, niente modelli)
```

Domande a cui i due documenti devono rispondere, oggi:

1. **Confini fra i tre moduli.** `src/library/` possiede i fatti, `src/profile/` deduce, `src/configurazione/`
   possiede l'identità e le chiavi. Dichiara per ciascuno la porta pubblica (il file che gli altri possono
   importare) e l'elenco di ciò che è vietato importare da fuori. Verifica che sia vero: cerca import
   incrociati con `grep -rn "require('\.\./library\|require('\.\./profile\|require('\.\./configurazione"`.
2. **Macchina a stati dell'ingestione**: stati reali, transizioni, chi le scrive, dove sta la coda.
3. **Contesto a tre chiavi** `{ userId, profileId, addonUuid }`: dove si risolve, cosa succede se una
   chiave manca o il DB non risponde.
4. **Modi di profilo** (`modo.js`, `attivazioneModi.js`, `selettoriEffettivi.js`): quali modi esistono,
   sono mutuamente esclusivi, che cosa attivano/disattivano, e come i selettori effettivi si calcolano.
5. **Identità e chiavi** (`src/configurazione/`, `src/models/UserAccount.js`): risoluzione delle chiavi API
   (`chiaveEffettiva`/`chiaveGlobale`), degrado quando l'utente non ha la chiave.
6. **Esplora** (`cataloghiEsplora.js`): perché è il luogo dove i cataloghi si attivano, e che contratto
   espone.
7. **`profileStaleness`**: quando un profilo è da ricalcolare, e chi lo ricalcola.

## Ticket da leggere (obbligatorio — spiegano il perché)

- `.scratch/profili-e-identita/` — **tutto**: è la mappa che ha deciso modi, identità di account e la
  riorganizzazione della dashboard (26 issue, ~2.200 righe). Leggi `map.md` per prima, poi le issue.
- `.scratch/profilo-impostazioni/` — tutto.
- `.scratch/ingestione-hardening/` — tutto: è l'hardening dell'ingestione (TMDB, anime, doppiaggi, poster)
  e tocca direttamente la macchina a stati della libreria. La mappa ha una `risposta-senior.md`.
- `.scratch/confini/issues/` — `14-modulo-libreria.md`, `15-modulo-libreria-lettura.md`,
  `16-ingestione-nel-modulo-libreria.md`, `21-modulo-profilo.md`, `26-modulo-configurazione.md`,
  `36-modelli-in-una-casa.md`, `49-il-dna-al-profilo.md`, `51-db-torna-infrastruttura.md`.
- Poi `grep -rln "resolveLibraryContext\|semiDi\|UserAccount\|modo\.js\|selettoriEffettivi" .scratch/*/issues .scratch/*/ricerche`
  e leggi i ticket che citano i tuoi file.

## Nota di perimetro

`ALGORITHMS.md` documenta lo scoring (`ProfileScorer`) ed è posseduto da un altro slave: **non toccarlo**.
Nel tuo documento puoi citarlo con un link, ma non duplicarne il contenuto.

## Report

```
REPORT: <cosa hai aggiornato in LIBRARY_MODULE + cosa hai messo in PROFILE_AND_IDENTITY>
DOCS: LIBRARY_MODULE.md, PROFILE_AND_IDENTITY.md
CREATI: PROFILE_AND_IDENTITY.md (o "nessuno")
STALE_TROVATI: <elenco breve>
VERIFICA: <esito git status --porcelain: solo .md? sì/no>
```
