# Brief — `docs-ops`

Leggi prima [`COMMON.md`](COMMON.md): contiene le regole di casa e le restrizioni (solo `.md` in `docs/`).

## Obiettivo

Riallineare i cinque documenti **operativi**: deployment sul server di casa, i timer di sistema, gli
strumenti di test e amministrazione, e il registro degli script rimossi. Le aree sono cambiate il 28-30/11
(`ops/`, `scripts/`, `services/doppiaggi-source/`, `services/tmdb-daemon/`, `src/posters/`, `src/infra/`).

## Documenti che possiedi (e sono gli unici che puoi toccare)

- `docs/DEPLOYMENT_HOME_SERVER.md` (612 righe — il più lungo della repo)
- `docs/TIMER_DOPPIAGGI.md`
- `docs/TIMER_POSTER.md`
- `docs/TESTING_UTILITIES.md`
- `docs/storico-script.md`

## Codice e configurazione da leggere

```
ops/                    yaca-*.sh, yaca-*.service, yaca-*.timer, server.env.example, erdb-legion/
scripts/                i 16 script reali: backfill-*.js, build-people-index.js, convert_to_parquet.js,
                        seed_learned_names.js, push-diff-in-coda.js, erdb-builder/, qa/
tests/                  l'inventario delle suite (jest + pytest), i nomi e cosa coprono
services/doppiaggi-source/   struttura, entry point, cache, come si invoca
services/tmdb-daemon/        struttura, protocollo con l'app, come si avvia
services/anime-source/       struttura (380 file: leggi src/, non i dati), cli.js, Dockerfile
src/posters/            codaEventi.js, drenaCodaPoster.js, drenaPoster.js, gcPosterCache.js,
                        libraryPosterRefresh.js, posterDaEvento.js, posterIndex.js, posterResolver.js,
                        sorgenti.js, volumeContract.js, erdb/build.js
src/infra/              ingestionStatus.js, mongoConnect.js, logger.js, atomicWrite.js, retry.js,
                        rateLimiter.js, snapshotDaArtefatto.js, LRUCache.js, resultMerger.js, testo.js,
                        axiosClient.js, helpers.js
Dockerfile, docker-compose.yml, .github/workflows/, .dockerignore, start.sh
```

Domande a cui i documenti devono rispondere, oggi:

1. **Deployment**: catena reale CI → GHCR → Watchtower sul mate, variabili d'ambiente vere
   (`docker-compose.yml`, `ops/server.env.example`, `.env.example`, `secrets.env.example`), volumi, limiti
   di memoria, healthcheck. Verifica ogni variabile citata: se un documento nomina una variabile che il
   codice non legge, è un difetto.
2. **Timer**: per ogni unità in `ops/` — cosa fa, quando, con quale retry, dove scrive, come si verifica.
   Manca un timer che esiste? Esiste un timer che non è documentato? Elencali tutti con nome file.
3. **Poster**: la coda eventi, il drenaggio, il GC, il volume, il contratto `volumeContract.js`, e il
   rapporto con ERDB (`src/posters/erdb/build.js`, `ops/erdb-legion/`).
4. **Strumenti**: quali script `scripts/` sono **attivi** oggi, cosa fanno e come si invocano; quali sono
   di QA; quali generano artefatti versionati e quali no. Incrocia con `.gitignore`.
5. **Test**: come si eseguono (comandi esatti da `package.json`, `pytest.ini`), quante suite, cosa coprono
   per area, e quali sono i test «di guardia» sui confini dei moduli.
6. **`storico-script.md`**: registro dei 19 script rimossi con SHA di recupero. Verifica che gli SHA
   esistano (`git cat-file -e <sha>`) e che gli script non siano nel frattempo tornati.

## Ticket da leggere (obbligatorio — spiegano il perché)

- `.scratch/confini/issues/` — `05-root-e-file-spuri.md`, `06-assetto-delle-cartelle.md`,
  `20-suite-rosse-dal-refactor.md`, `25-modulo-poster.md`, `29-ambiente-della-suite.md`,
  `30-deploy-del-giro.md`, `34-daemon-tmdb-fuori-dal-processo.md`, `57-i-poster-come-servizio.md`,
  e `58-keyword-graph-e-doppiaggi-source.md`.
- `.scratch/ingestione-hardening/` — la parte su poster/cache/persistenza (leggi `map.md` e le ricerche).
- `.scratch/audit2/` … `.scratch/audit6/` — audit successivi: cercaci i rilievi operativi.
- `.scratch/verifica-generale/`, `.scratch/verifica-loop/` — come si verifica il sistema.
- Poi `grep -rln "ops/\|timer\|systemd\|watchtower\|poster" .scratch/*/issues .scratch/*/ricerche` e leggi
  quel che salta fuori.

## Controlli finali

- `DEPLOYMENT_HOME_SERVER.md` è lungo: non riscriverlo per gusto, **correggi** ciò che è falso e aggiungi
  ciò che manca. Se una sezione è storia e non procedura, spostala in un blocco datato.
- Ogni comando scritto in un documento deve essere eseguibile oggi: se citi `docker exec yaca-app …`,
  verifica il nome del servizio in `docker-compose.yml`.
- Se trovi problemi di codice applicativo, mettili in `STALE_TROVATI` — non li correggi.

## Report

```
REPORT: <cosa hai aggiornato + inventario (n. timer, n. script attivi, n. suite)>
DOCS: DEPLOYMENT_HOME_SERVER.md, TIMER_DOPPIAGGI.md, TIMER_POSTER.md, TESTING_UTILITIES.md, storico-script.md
CREATI: <o "nessuno">
STALE_TROVATI: <elenco breve>
VERIFICA: <esito git status --porcelain: solo .md? sì/no>
```
