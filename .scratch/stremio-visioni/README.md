# Le visioni di Stremio: dove stavano e come sono state lette

Misura read-only sul MongoDB di produzione (`yaca`, utente `REOZrGNRr3`, addonUuid
`ff7084d8-904b-42d9-91f5-ea2b4ae37590`), 12/12/2026.

## Cosa dicono i dati

| Fatto | Valore |
|---|---|
| item in `userlibraryitems` | 235 |
| item con `timesWatched` al **primo livello** > 0 | **0** |
| item con `state.timesWatched` > 0 | **49** |
| item con `state.flaggedWatched === 1` | 23 |
| item con `state.watched` valorizzato | 48 |
| item `removed: true` | 155 (= gli stessi 155 con `mapped: false`) |
| documenti in `watchhistories` | 22, l'ultimo segnale di visione al 30/11/2026 |
| `New Girl` (`tmdb:1420`) | `state.timesWatched: 16`, `state.lastWatched: 2026-12-11T22:46:35.437Z`, `removed: true` |

## Prima / dopo, sul codice vero (immagine di produzione vs codice nuovo)

`misura-semi-produzione.js` chiama `semiDi` — la porta dei semi vera — in un container usa-e-getta
dalla stessa immagine, con l'indice DuckDB e la mappatura anime inizializzati come in `index.js`.
Nessuna scrittura sul database: solo `find`/`lean`.

| | movie prima | movie dopo | tv prima | tv dopo |
|---|---|---|---|---|
| semi distinti | 18 | **21** | 29 | **49** |
| semi con segnale `watched` | 2 | **5** | 6 | **29** |
| visioni con data | 5 | **8** | 15 | **38** |
| ultima visione nota | 11/11/2026 | 11/11/2026 | 30/11/2026 | **11/12/2026** |
| `New Girl` fra i semi | no | no | **no** | **sì, `plays: 16`** |
| item dichiarati fuori canone | — | 12 | — | 12 |

I 12 fuori canone (dichiarati, non contati come semi): 8 segnaposto `yaca-profile-*`, 3 `tt…`
che l'indice non risolve, 1 `kitsu:…` che la mappatura non copre.

## Come si rifà la misura

```bash
ssh matebook "sudo mkdir -p /tmp/duckdata && sudo cp /var/lib/docker/volumes/yaca_tmdb/_data/catalog.duckdb /tmp/duckdata/ \
  && sudo chmod -R 777 /tmp/duckdata"
ssh matebook "mkdir -p /tmp/stremio-misura"
scp misura-semi-produzione.js src/library/seeds.js src/library/stremioState.js matebook:/tmp/stremio-misura/
ssh matebook "docker run --rm --env-file /srv/yaca/.env -e NODE_PATH=/app/node_modules \
  -e TMDB_DUMP_DIR=/data/tmdb -e DUCKDB_PATH=/duck/catalog.duckdb \
  -e ANIME_MAPPING_PATH=/data/anime-source/anime-mappings.json \
  -v /tmp/stremio-misura:/m:ro -v /tmp/duckdata:/duck \
  -v /var/lib/docker/volumes/yaca_tmdb/_data:/data/tmdb:ro \
  -v /var/lib/docker/volumes/yaca_anime_source_cache/_data:/data/anime-source:ro \
  -w /app ghcr.io/gabrielefuoco/yaca:latest node /m/misura-semi-produzione.js"
```

Senza `-e NEW_SEEDS_DIR=/m` il container misura il codice dell'immagine (il «prima»); con
quella variabile i due file nuovi vengono copiati sopra l'immagine dentro il container
usa-e-getta (il «dopo»). `measure-stremio-visioni*.js` sono le sonde pregresse: contano gli
item per stato, gli id per prefisso e la risolvibilità IMDb/Kitsu.
