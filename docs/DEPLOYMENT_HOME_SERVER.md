# Guida Operativa di Deploy: YACA su Home Server Linux Headless

Questo runbook operativo documenta l'installazione, la configurazione, l'esposizione e la manutenzione di YACA su un home server Linux headless (laptop o mini-PC dedicato, 8 GB RAM, 256 GB SSD), coprendo le fasi B, C e D del piano di migrazione.

---

> **Piattaforme rimosse il 04/10/2026**: Hugging Face Spaces, VPS Hetzner, Render e Cloudflare Worker **non si usano più**. I documenti che li descrivevano (`DEPLOYMENT_OPS.md`, `DEPLOYMENT_VPS_HETZNER.md`) sono stati cancellati, insieme alle variabili `SPACE_HOST` e `RENDER_EXTERNAL_URL` nel codice. Questo è l'unico deploy: se incontri un riferimento a quelle piattaforme o a un reverse proxy Caddy, è un residuo da rimuovere, non una configurazione da ripristinare.

## 0. Cosa ti serve prima di iniziare

- [ ] Chiavetta USB con **Debian 12 netinst** (o Ubuntu Server 24.04) — nessun ambiente grafico
- [ ] I valori dei segreti dal PC di sviluppo (file `secrets.env` del repo): `MONGODB_URI`, `TMDB_API_KEY`, `JWT_SECRET`, `ADMIN_PASS`, eventuali `TRAKT_*`
- [ ] Un account **Tailscale nuovo** (gratis) per la tailnet del server
- [ ] L'ultima GitHub Action **verde**, con le immagini presenti su GHCR (`ghcr.io/gabrielefuoco/yaca:latest`, `yaca-graph:latest`, `yaca-anime-source:latest`)
- [ ] Nessun dominio richiesto: l'esposizione pubblica passa da Tailscale Funnel

> [!WARNING]
> **I segreti del vecchio Hugging Face Space non esistono più.** Lo Space è morto e i suoi secrets sono andati con lui: `MONGODB_URI`, `TMDB_API_KEY`, `JWT_SECRET` e `ADMIN_PASS` vanno **rigenerati o recuperati** prima della fase C. Non tentare di recuperarli dal server: non ci sono.

Ordine di esecuzione: **§2** installazione + checklist → **§3** file e primo avvio → **§4** Funnel e `HOST_URL` → **§5** cold start (una notte, in background) → **§6** accesso admin → **§7** backup e monitoring (quando vuoi).

---

## 0-bis. Il frontend viaggia con l'app (dal 20/10/2026, ticket 24)

Lo stack di [`docker-compose.yml`](../docker-compose.yml) avvia **6 container** (`redis`, `app`, `graph`, `anime-source`, `tmdb-daemon`, `watchtower`), con **3 immagini custom** pubblicate da GitHub Actions su GHCR:

| pezzo | immagine / workflow | chi lo aggiorna |
|---|---|---|
| `app` (Node) + **frontend static** | `ghcr.io/gabrielefuoco/yaca:latest` ([`deploy.yml`](../.github/workflows/deploy.yml)) | Watchtower |
| `tmdb-daemon` (ingestione TMDB) | stessa immagine `ghcr.io/gabrielefuoco/yaca:latest` (comando `services/tmdb-daemon/cli.js`) | Watchtower |
| `graph` (Python) | `ghcr.io/gabrielefuoco/yaca-graph:latest` ([`deploy-graph.yml`](../.github/workflows/deploy-graph.yml)) | Watchtower |
| `anime-source` (worker AnimeUnity) | `ghcr.io/gabrielefuoco/yaca-anime-source:latest` ([`deploy-anime-source.yml`](../.github/workflows/deploy-anime-source.yml)) | Watchtower |
| `redis` · `watchtower` | `redis:7-alpine` · `ghcr.io/nicholas-fedor/watchtower:latest` | Compose / aggiornamento manuale |

> [!NOTE]
> Un commit che modifica solo `docs/**`, `.scratch/**` o `*.md` non avvia [`deploy.yml`](../.github/workflows/deploy.yml#L9-L12) (`paths-ignore`), evitando ricostruzioni e riavvii inutili in produzione. `deploy-graph.yml` e `deploy-anime-source.yml` scattano invece solo sui rispettivi sottoalberi (`services/graph/**`, `services/anime-source/**`) o via `workflow_dispatch`.

**Catena completa CI/CD → GHCR → Watchtower**:

| Workflow / Servizio | Trigger & Contesto di build | Immagine prodotta / tag | Aggiornamento su host (`watchtower`) |
|---|---|---|---|
| [`.github/workflows/deploy.yml`](../.github/workflows/deploy.yml) | `push` su `main` (esclusi `docs/**`, `.scratch/**`, `**/*.md`, `:4-12`) o `workflow_dispatch` (`:13`); `context: .`, [`Dockerfile`](../Dockerfile), arg `GIT_SHA=${{ github.sha }}` (`:50-58`) | `ghcr.io/gabrielefuoco/yaca:latest` e `:${{ github.sha }}` (`:42-45`), usata da `app` (`:23`) e `tmdb-daemon` (`:135`) | Entrambi hanno label `com.centurylinklabs.watchtower.enable=true` ([`docker-compose.yml:60,150`](../docker-compose.yml#L60)) |
| [`.github/workflows/deploy-graph.yml`](../.github/workflows/deploy-graph.yml) | `push` su `main` su `services/graph/**` o workflow (`:14-18`) o `workflow_dispatch` (`:19`); `context: ./services/graph` (`:58`) | `ghcr.io/gabrielefuoco/yaca-graph:latest` e `:${{ github.sha }}` (`:48-51`), usata da `graph` (`:79`) | Label `com.centurylinklabs.watchtower.enable=true` ([`docker-compose.yml:94`](../docker-compose.yml#L94)) |
| [`.github/workflows/deploy-anime-source.yml`](../.github/workflows/deploy-anime-source.yml) | `push` su `main` su `services/anime-source/**` o workflow (`:4-8`) o `workflow_dispatch` (`:9`); `context: ./services/anime-source` (`:46`) | `ghcr.io/gabrielefuoco/yaca-anime-source:latest` e `:${{ github.sha }}` (`:38-41`), usata da `anime-source` (`:108`) | Label `com.centurylinklabs.watchtower.enable=true` ([`docker-compose.yml:118`](../docker-compose.yml#L118)) |
| `watchtower` ([`docker-compose.yml:163-180`](../docker-compose.yml#L163-L180)) | Poll ogni `3600` s (`WATCHTOWER_POLL_INTERVAL=3600`, `:173`), `WATCHTOWER_LABEL_ENABLE=true` (`:174`), `WATCHTOWER_CLEANUP=true` (`:172`) | `ghcr.io/nicholas-fedor/watchtower:latest` (`:167`) | Aggiorna i 4 container con label; ignora `redis` e se stesso |

Il frontend **non è più una cartella montata**: si costruisce dentro l'immagine dell'app (stadio `frontend-build` del [`Dockerfile`](../Dockerfile#L18-L28)) e si serve da `/app/frontend/out`. Una build, una versione, un deploy. Prima era un bind mount aggiornato da uno script, e il 20/10/2026 i container erano aggiornati mentre la dashboard serviva il JS del giorno prima.

**Come si verifica quale frontend stai servendo**:

```bash
curl -s http://127.0.0.1:7860/health
# -> "frontend": {"sha": "<sha del commit>", "source": "immagine", "built": "..."}
```

La sha deve essere quella dell'ultima immagine tirata su. Se manca `version.json`, l'immagine non è stata
costruita dal `Dockerfile` (manca lo stadio del frontend).

**Costo dichiarato**: una modifica al solo frontend ora costa il riavvio dell'app (5-10 s, quello che
Watchtower fa comunque a ogni nuova immagine) invece di zero. Era il prezzo che il ticket 56 non voleva
pagare; il 24 l'ha pagato per togliere la divergenza.

## 1. Architettura e Budget di Sistema

Lo stack permanente in [`docker-compose.yml`](../docker-compose.yml) comprende **6 container** con un tetto teorico complessivo di **4.702 MB (~4,6 GB)** su un host da 8 GB (il picco da 2 GB di `tmdb-daemon` dura ~1 minuto due volte al giorno durante la build DuckDB/Tier 2; a regime il consumo resta sotto ~1,5 GB):

```
Internet ──HTTPS──> Tailscale Funnel (*.ts.net) ──> host 127.0.0.1:7860
                                                       ├─> app (Node+DuckDB, cap 1536m) ──> graph:7862 (cap 512m)
                                                       ├─> redis (cap 300m, maxmemory 256mb, no RDB)
                                                       ├─> anime-source (cap 256m)
                                                       ├─> tmdb-daemon (cap 2048m)
                                                       └─> watchtower (cap 50m)
Atlas M0 (dati utente)  ◄── app, anime-source, via WAN (TLS)
GitHub main ──Actions──> GHCR (3 immagini) ──pull──> Watchtower (poll 3600 s)
Volumi Docker: yaca_tmdb (/data/tmdb) · yaca_badges (/data/badges)
               yaca_erdb_cache (/data/erdb-cache, GC 60 gg)
               yaca_anime_source_cache (/app/.cache su anime-source, /data/anime-source:ro su app)
Bind host:     /srv/yaca/services/graph/data ──:ro──> graph:/app/services/graph/data
               ./services/graph/data/collocatore ──:ro──> app:/app/services/graph/data/collocatore
```

| Servizio (`container_name`) | Immagine (`docker-compose.yml`) | Comando di salute (`healthcheck`) | Dipendenze (`depends_on`) & Cap |
|---|---|---|---|
| `redis` (`yaca-redis`) | `redis:7-alpine` ([`:3`](../docker-compose.yml#L3)) | `redis-cli ping` (`10s` / `3s` / `3`, [`:8-12`](../docker-compose.yml#L8-L12)) | Nessuna · `mem_limit: 300m` (`:7`), `--maxmemory 256mb --maxmemory-policy allkeys-lru --save ""` (`:6`) |
| `app` (`yaca-app`) | `ghcr.io/gabrielefuoco/yaca:${YACA_TAG:-latest}` ([`:23`](../docker-compose.yml#L23)) | `node -e "require('http').get('http://127.0.0.1:7860/health', ...)"` (`30s` / `5s` / `3` / start `25s`, [`:61-66`](../docker-compose.yml#L61-L66)) | `redis` (`condition: service_healthy`, [`:26-28`](../docker-compose.yml#L26-L28)) · `mem_limit: 1536m` (`:58`) |
| `graph` (`yaca-graph`) | `ghcr.io/gabrielefuoco/yaca-graph:${GRAPH_TAG:-latest}` ([`:79`](../docker-compose.yml#L79)) | `python -c "...urlopen('http://127.0.0.1:7862/health')..."` (`10s` / `2s` / `3` / start `10s`, [`:95-100`](../docker-compose.yml#L95-L100)) | Nessuna · `mem_limit: 512m` (`:82`), `:ro` su `/srv/yaca/services/graph/data` (`:92`) |
| `anime-source` (`yaca-anime-source`) | `ghcr.io/gabrielefuoco/yaca-anime-source:${ANIME_SOURCE_TAG:-latest}` ([`:108`](../docker-compose.yml#L108)) | `node cli.js --health-check` (`5m` / `10s` / `2` / start `5m`, [`:122-127`](../docker-compose.yml#L122-L127)) | Nessuna · `mem_limit: 256m` (`:111`), `unhealthy` oltre 12 h o `zeroItems: true` ([`discovery.js:212-240`](../services/anime-source/src/discovery.js#L212-L240)) |
| `tmdb-daemon` (`yaca-tmdb-daemon`) | `ghcr.io/gabrielefuoco/yaca:${YACA_TAG:-latest}` ([`:135`](../docker-compose.yml#L135)) | `node services/tmdb-daemon/cli.js --health-check` (`10m` / `10s` / `2` / start `2m`, [`:151-156`](../docker-compose.yml#L151-L156)) | Nessuna · `mem_limit: 2048m` (`:144`, alzato da 1024m il 28/11/2026 per DuckDB `max_memory: '2GB'` in [`duckDbStore.js:226`](../src/indice/duckDbStore.js#L226)) |
| `watchtower` (`yaca-watchtower`) | `ghcr.io/nicholas-fedor/watchtower:latest` ([`:167`](../docker-compose.yml#L167)) | Nessuno in [`docker-compose.yml:163-184`](../docker-compose.yml#L163-L184) | Nessuna (monta `/var/run/docker.sock`, `:176`) · `mem_limit: 50m` (`:170`), poll `3600 s` con `WATCHTOWER_LABEL_ENABLE=true` |
| **Totale cap Compose** | — | — | **4.702 MB** (pienamente negli 8 GB dell'host; OS ~310 MB a riposo) |

### 1.1 Job Batch e Produttori Schedulati da Systemd Timer (Zero RAM a Regime)

Oltre ai 6 container permanenti orchestrati da Compose, l'infrastruttura sul server casalingo usa **7 Systemd Timers + Oneshot Services** in [`ops/`](../ops) per carichi periodici o batch. Tenere container dedicati sempre attivi per lavori che durano pochi secondi o minuti al giorno sprecherebbe centinaia di MB di RAM.

> [!IMPORTANT]
> **Watchtower aggiorna i container, non il clone `/srv/yaca/ops/` né `/etc/systemd/system/`.** I timer sull'host eseguono gli script dal checkout `/srv/yaca` usando le unit copiate in `/etc/systemd/system/`. Dopo modifiche in `ops/`, servono `git -C /srv/yaca pull` e (se cambiano `.service`/`.timer`) `sudo cp` + `sudo systemctl daemon-reload`.

| Timer (`ops/`) | Cadenza nel repo | Dove gira & Lock | Cosa fa e dove scrive | Stato / Note |
|---|---|---|---|---|
| [`yaca-doppiaggi.timer`](../ops/yaca-doppiaggi.timer) | 04:00 e 16:00 (`RandomizedDelaySec=60`) | Host (Node via [`yaca-doppiaggi.sh`](../ops/yaca-doppiaggi.sh)), `flock -w 300` | Scraping AG (87 pagine) + unione `anime_airing_state`; scrive `ita_annotations.*` in `yaca_tmdb` (letto da [`src/catalog/itaAnnotations.js:37`](../src/catalog/itaAnnotations.js#L37)) e spinge il diff in Redis dentro `yaca-app`. Durata misurata 19/10/2026: **7 s**. Vedi [`TIMER_DOPPIAGGI.md`](TIMER_DOPPIAGGI.md). | Attivo |
| [`yaca-poster-eventi.timer`](../ops/yaca-poster-eventi.timer) | Ogni 10 min (`:00,:10,…,:50`, `RandomizedDelaySec=30`) | `docker exec` in `yaca-app`, `flock -n` ([`yaca-poster-eventi.service:36`](../ops/yaca-poster-eventi.service#L36)) | Drena la coda Redis `codaEventi` invocando [`src/posters/drenaCodaPoster.js`](../src/posters/drenaCodaPoster.js) verso ERDB e aggiorna `yaca_erdb_cache` e `versioni.json`. Durata a coda vuota misurata 19/10/2026: **1 s** (risoluzione systemd). Vedi [`TIMER_POSTER.md`](TIMER_POSTER.md). | Attivo |
| [`yaca-poster-gc.timer`](../ops/yaca-poster-gc.timer) | 05:00 giornaliero (`RandomizedDelaySec=60`) | `docker exec` in `yaca-app` | Esegue [`src/posters/gcPosterCache.js`](../src/posters/gcPosterCache.js) (`--max-delete 3000 --ttl-days 60`): rimuove `.tmp` orfani (>15 min) e poster con `mtime` > 60 gg in `/data/erdb-cache` (soglia alzata da 500 a 3000 il 28/11/2026 su crescita ~850 file/giorno). Vedi [`TIMER_POSTER.md`](TIMER_POSTER.md). | Attivo |
| [`yaca-anime-source-watchdog.timer`](../ops/yaca-anime-source-watchdog.timer) | Ogni 30 min (`:07,:37`, `RandomizedDelaySec=30`) | Host ([`yaca-anime-source-watchdog.sh`](../ops/yaca-anime-source-watchdog.sh)) | Controlla stato container, `node cli.js --health-check` e età di `/app/.cache/last-home-run.json` (<= 6 h); riavvia `yaca-anime-source` se bloccato. Esce sempre 0. | Disabilitato dal 25/11/2026 durante l'incidente AnimeUnity finché lo scraper non sarà riscritto (`.scratch/ingestione-hardening/issues/15-animeunity-riscrittura.md`). |
| [`yaca-backup.timer`](../ops/yaca-backup.timer) | 03:30 giornaliero (`RandomizedDelaySec=300`) | Host ([`yaca-backup.sh`](../ops/yaca-backup.sh)) | Dump compresso MongoDB Atlas (`mongodump`, 3 tentativi × 10 s) su `${R2_DESTINATION}/mongo/` via `rclone`; retention `BACKUP_RETENTION_DAYS` (30 gg). | Ricetta tenuta in repo (`4daad4a4`), disabilitato in prod se coperto da backup rclone esterni. |
| [`yaca-dump-backup.timer`](../ops/yaca-dump-backup.timer) | 04:30 giornaliero (`RandomizedDelaySec=300`) | Host ([`yaca-dump-backup.sh`](../ops/yaca-dump-backup.sh)) | Estrae `movies.parquet`, `tv.parquet`, `cursor.json` (da `yaca-app`) e `airing-series.json`, `dubbed-series.json` (da `yaca-anime-source`) verso `${R2_DESTINATION}/tmdb/parquet/` e `/anime-source/`. | Come sopra: disabilitato in prod. |
| [`yaca-dump-backup-full.timer`](../ops/yaca-dump-backup-full.timer) | Domenica 05:00 (`RandomizedDelaySec=300`) | Host (`yaca-dump-backup.sh --full`) | Come sopra + `master_movies.jsonl` e `master_tv.jsonl` verso `${R2_DESTINATION}/tmdb/jsonl/` (solo se `cursor.json` ha `completed.movies && completed.tv`, retention `JSONL_RETENTION_DAYS=21`). | Come sopra: disabilitato in prod. |

### 1.2 Costruttori Offline e Contratti Dati Condivisi

Alcune componenti del repository non sono né container permanenti né timer host, ma **costruttori offline una-tantum**:
- **`services/keyword-graph`**: Costruttore offline del Grafo Gerarchico delle keyword TMDB ([`services/keyword-graph/build_graph.py`](../services/keyword-graph/build_graph.py), Python 3.10, clustering Leiden su embeddings `BAAI/bge-small-en-v1.5`, ~1 GB VRAM). Non è nel compose e non ha workflow CI/CD. Il file tracciato in git [`src/data/hierarchical_graph.json`](../src/data/hierarchical_graph.json) (`version: "2.3"`, ~1.0 MB) è letto da [`src/indice/HierarchicalGraph.js:18`](../src/indice/HierarchicalGraph.js#L18) e da [`services/graph/upstream/spazi-trakt.py:128`](../services/graph/upstream/spazi-trakt.py#L128). *(Nota verificata: `build_graph.py` commesso oggi emette schema `2.0` + `L1_adjacency` e usa percorsi relativi `../movies.parquet` e `../src/data/hierarchical_graph.json` non aggiornati dopo lo spostamento in `services/`; `graph_data.json` è stato eliminato nel commit `482fa3d`.)*
- **`scripts/build-sorelle-affini.js`**: Costruttore offline che legge `catalog.duckdb` e `src/data/hierarchical_graph.json` per produrre l'artefatto tracciato [`src/data/sorelle-affini.json`](../src/data/sorelle-affini.json).
- **`scripts/erdb-builder`**: Costruttore offline per la generazione delle liste JSONL (`dump-list.js`, `dump-list-anime.js`) e il prefill dei poster pre-composti (`build.js` → [`src/posters/erdb/build.js`](../src/posters/erdb/build.js)).
- **Artefatti runtime del grafo ([`services/graph/runtime/prepara.py`](../services/graph/runtime/prepara.py), [`services/graph/assi.py`](../services/graph/assi.py))**: costruttori offline degli artefatti serviti dal container `graph` (`v46-transizione/transizione-pota16.npz`, `v46-vicini100/vicini-top100.npz`, `assi-canone.npz`, `kw-tfidf/`, `keyword-bambini/blacklist.json`) più `tmdb-lingue.json` (lingua originale e paese per titolo, prodotto da [`services/graph/upstream/estrai-lingue-paesi.py`](../services/graph/upstream/estrai-lingue-paesi.py), ~1,9 MB) e `tmdb-studi.json` (case di produzione per titolo, prodotto da [`services/graph/upstream/estrai-studi.py`](../services/graph/upstream/estrai-studi.py), ~2,25 MB: è la prova strutturale delle voci con `directors`/`companies`, ticket 21): senza quel file le voci tassonomiche geografiche del naming non possono vincere — il servizio lo dichiara nel log all'avvio invece di degradare in silenzio, montati in sola lettura da `/srv/yaca/services/graph/data`. *(Il vecchio costruttore V10 `uscite.py` per `uscite-collocate.npz` e l'albero `_archivio-v10/` sono stati archiviati/rimossi insieme al vecchio timer `yaca-grafo`.)*

---

## 2. Fase B — Preparazione Server e Checklist Primo Boot

Installare una distribuzione Linux a 64-bit minimale senza ambiente grafico (consigliate **Debian Minimal** o **Ubuntu Server**).

### 2.1 Layout Disco e Partizioni
- **Partizione unica**: Allocare un'unica partizione `ext4` per `/` sull'intero SSD. La cartella predefinita di Docker rimarrà `/var/lib/docker`.
- **Spazio libero raccomandato**: Mantenere costantemente almeno 30 GB di spazio libero sul disco.

### 2.2 Configurazione Swap e zram
Per prevenire crash da Out-Of-Memory (OOM) durante picchi transitori di allocazione:

```bash
# 1. Creazione swapfile da 4 GB su SSD
sudo fallocate -l 4G /swapfile || sudo dd if=/dev/zero of=/swapfile bs=1M count=4096
sudo chmod 600 /swapfile
sudo mkswap /swapfile
sudo swapon /swapfile
echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab

# 2. Installazione e attivazione zram (~2 GB compressi in RAM)
sudo apt update && sudo apt install -y zram-tools
sudo tee /etc/default/zramswap << 'EOF'
ALGO=zstd
PERCENT=25
PRIORITY=100
EOF
sudo systemctl restart zramswap
```

**Il governor della CPU — e il fatto che non è persistito.** Su una macchina che fa il server (sempre accesa e alimentata) il risparmio energetico costa caro: con `scaling_governor = powersave` la CPU del mate girava a **1100 MHz su 3400 disponibili** — temperature basse (33-42 °C), quindi non era calore — e ogni lavoro legato alla CPU andava **tre volte più lento**: il rendering dei poster in primo luogo. Sulla rete l'effetto è piccolo (4,35 → 4,75 MB/s).

```bash
# Verifica (powersave = sospetto)
cat /sys/devices/system/cpu/cpu0/cpufreq/scaling_governor
cat /sys/devices/system/cpu/cpu0/cpufreq/scaling_cur_freq

# Impostazione a caldo (vale fino al riavvio)
echo performance | sudo tee /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor
```

**Attenzione (verificato il 04/10/2026)**: sul mate l'impostazione era stata fatta a mano e **non era persistita da niente** — nessuna unit systemd, nessun cron, nessun `/etc/sysfs.conf`, nessun `rc.local`. Al riavvio la CPU **torna a un terzo** e nessuno se ne accorge, perché tutto continua a funzionare, solo più lento.

Il pacchetto `cpufrequtils` **non esiste più su Debian 13 (trixie)** (nessun candidato da installare): la via stabile è una unit minima, fatta e **provata** il 04/10/2026.

```sh
# /usr/local/bin/cpu-governor.sh
#!/bin/sh
for g in /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor; do
  [ -w "$g" ] && echo performance > "$g"
done
```

```ini
# /etc/systemd/system/cpu-governor.service
[Unit]
Description=CPU governor a performance (il mate e' un server sempre acceso)
After=multi-user.target

[Service]
Type=oneshot
ExecStart=/usr/local/bin/cpu-governor.sh
RemainAfterExit=yes

[Install]
WantedBy=multi-user.target
```

```bash
sudo chmod +x /usr/local/bin/cpu-governor.sh
sudo systemctl daemon-reload
sudo systemctl enable --now cpu-governor.service
```

**Come si prova senza riavviare** (ed è la prova che è stata fatta): si guasta a mano e si fa ripartire la unit —

```bash
echo powersave | sudo tee /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor
sudo systemctl restart cpu-governor
cat /sys/devices/system/cpu/cpu0/cpufreq/scaling_governor   # deve dire performance
```

Esito reale: `powersave` → la unit → `performance`. Con `is-enabled` = `enabled` e il symlink in `multi-user.target.wants`, la stessa cosa succede al boot.

**Se il mate sembra lento su qualcosa di CPU, il primo sospetto è il governor.**

### 2.3 Checklist Operativa Headless (Primo Boot)
1. **Autenticazione SSH a chiave**:
   Configurare la chiave pubblica in `~/.ssh/authorized_keys`, quindi disattivare le password in `/etc/ssh/sshd_config`:
   ```bash
   sudo sed -i 's/^#*PasswordAuthentication .*/PasswordAuthentication no/' /etc/ssh/sshd_config
   sudo systemctl restart ssh
   ```
2. **Gestione coperchio laptop**:
   Se il server è un laptop, evitare la sospensione alla chiusura del coperchio:
   ```bash
   sudo sed -i 's/^#*HandleLidSwitch=.*/HandleLidSwitch=ignore/' /etc/systemd/logind.conf
   sudo systemctl restart systemd-logind
   ```
3. **Disattivazione Wi-Fi Power Management**:
   Evitare che la scheda di rete wireless vada in sospensione:
   ```bash
   sudo tee /etc/NetworkManager/conf.d/default-wifi-powersave-on.conf << 'EOF'
   [connection]
   wifi.powersave = 2
   EOF
   sudo systemctl restart NetworkManager || true
   ```
   *(Consigliato: riservare l'indirizzo IP locale del server tramite DHCP statico sul router di casa).*
4. **Sincronizzazione orario NTP**:
   Il daemon TMDB utilizza timestamp UTC per verificare gli export; un orologio disallineato impedisce il download degli aggiornamenti:
   ```bash
   sudo timedatectl set-ntp true
   timedatectl status
   ```
5. **Aggiornamenti di sicurezza automatici**:
   ```bash
   sudo apt install -y unattended-upgrades
   sudo dpkg-reconfigure -plow unattended-upgrades
   ```
6. **Firewall (UFW)**:
   Poiché il server accede tramite Tailscale e Funnel con connessioni uscenti, la policy in ingresso deve essere restrittiva:
   ```bash
   sudo ufw default deny incoming
   sudo ufw default allow outgoing
   # Consenti SSH solo dall'interfaccia Tailscale o LAN di emergenza:
   sudo ufw allow in on tailscale0 to any port 22 proto tcp
   sudo ufw enable
   ```
7. **Installazione Docker e Compose Plugin**:
   ```bash
   curl -fsSL https://get.docker.com | sudo sh
   sudo usermod -aG docker "$USER"
   newgrp docker
   ```

---

## 3. Fase C — Primo Deploy di YACA

### 3.1 Preparazione della cartella operativa
Sul server, creare la directory standard del servizio:

```bash
sudo mkdir -p /srv/yaca/ops
sudo chown -R "$USER:$USER" /srv/yaca
```

### 3.2 Copia dei file di configurazione
Sul server il checkout del repository vive in `/srv/yaca` (`git clone … /srv/yaca`) perché i timer systemd eseguono gli script wrapper direttamente da `/srv/yaca/ops/` e `docker-compose.yml` monta `./services/graph/data/collocatore`. Dal PC di lavoro (o copiando i soli file di configurazione) verificare che siano presenti `docker-compose.yml`, [`ops/server.env.example`](../ops/server.env.example), le unit `ops/yaca-*` e gli artefatti binari del grafo in `/srv/yaca/services/graph/data/`.

### 3.3 Configurazione delle Variabili d'Ambiente
Sul server casalingo, creare il file `.env` basandosi sul modello [`ops/server.env.example`](../ops/server.env.example):

```bash
cp /srv/yaca/ops/server.env.example /srv/yaca/.env
chmod 600 /srv/yaca/.env
nano /srv/yaca/.env
```

Variabili **obbligatorie** lette dal codice e dalle unit systemd:
- `HOST_URL=https://<nome-nodo>.<tailnet>.ts.net` (popolato/verificato dopo l'avvio di Tailscale Funnel; letto in [`index.js`](../index.js) e [`src/infra/helpers.js:92`](../src/infra/helpers.js#L92))
- `MONGODB_URI=<stringa-di-connessione-atlas>` (letto da `app`, `anime-source`, `yaca-doppiaggi`, `yaca-backup`)
- `TMDB_API_KEY=<tua-chiave-api-tmdb>` (letto in [`src/configurazione/chiavi.js:66`](../src/configurazione/chiavi.js#L66), `tmdb-daemon`, `anime-source`, `doppiaggi-source`)
- `JWT_SECRET=<stringa-casuale-generata-con-openssl-rand-hex-32>` (letto in [`src/api/auth/index.js:55`](../src/api/auth/index.js#L55))
- `ADMIN_PASS=<password-admin-desiderata>` (letto in [`src/api/middleware/adminAuth.js:2`](../src/api/middleware/adminAuth.js#L2))
- `ERDB_LOCAL_BASE=http://<host>:<porta>/Tk-<token>` — **obbligatoria per i poster** (richiesta da [`ops/yaca-poster-eventi.service:36`](../ops/yaca-poster-eventi.service#L36), [`src/posters/drenaCodaPoster.js:77`](../src/posters/drenaCodaPoster.js#L77) e [`src/api/staticPosters.js:195`](../src/api/staticPosters.js#L195); al 04/12/2026 non compare ancora in `ops/server.env.example`, va aggiunta a mano in `/srv/yaca/.env`)

Variabili **opzionali** realmente lette dal codice / compose / timer:
- `TRAKT_CLIENT_ID` e `TRAKT_CLIENT_SECRET` (OAuth e scrobble Trakt)
- `SYSTEM_LOG=console` (default su console Docker; `SYSTEM_LOG=mongo` riaccende la scrittura su Atlas in [`src/infra/logger.js:5`](../src/infra/logger.js#L5))
- `ERDB_CACHE_DIR=/data/erdb-cache` (default `/data/erdb-cache`, montata come volume `yaca_erdb_cache`)
- `TMDB_DUMP_CONCURRENCY` (default `8`) e `TMDB_DUMP_DELAY_MS` (default `285`) — ritmo del cold start in [`services/tmdb-daemon/tmdbDumpDaemon.js:213-214`](../services/tmdb-daemon/tmdbDumpDaemon.js#L213-L214), vedi §5
- `ANIMEUNITY_BASE_URL` (override dominio per `anime-source`, default `https://animeunity.cx` in [`services/anime-source/src/animeunity.js:11`](../services/anime-source/src/animeunity.js#L11))
- `R2_DESTINATION` (default `r2:yaca-backups`), `BACKUP_RETENTION_DAYS` (default `30`), `JSONL_RETENTION_DAYS` (default `21`) — letti dagli script `yaca-backup.sh` / `yaca-dump-backup.sh`
- `YACA_TAG`, `GRAPH_TAG`, `ANIME_SOURCE_TAG` — letti solo da `docker-compose.yml` (default `latest`)

> [!IMPORTANT]
> **`PORT`, `REDIS_URL` e `ANIME_MAPPING_PATH` nel `.env` sono gestite da `docker-compose.yml`**: il blocco `environment:` del servizio `app` ([`docker-compose.yml:34-44`](../docker-compose.yml#L34-L44)) li imposta esplicitamente e vince su `.env`. Lo stesso vale per `PORT` e i path artefatti di `graph` (`YACA_TRANSIZIONE_PATH`, `YACA_VICINI_PATH`, `ASSI_CANONE_PATH`, `KW_TFIDF_DIR`). *(Fino al 23/12/2026 il compose impostava anche `MODI_ABILITATI=1`: la variabile è stata rimossa con il modello a cinque modalità — ticket 02 della mappa `cura-e-api`.)*
>
> **Variabili rimosse da `ops/server.env.example` il 04/12/2026 perché nessun file le legge**: `TORRENTIO_URL`, `PROXY_ADDON_URL`, `R2_ACCOUNT_ID`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY`, `R2_BUCKET` (rclone usa `~/.config/rclone/rclone.conf` e `R2_DESTINATION`, definito in [`ops/yaca-backup.sh:50`](../ops/yaca-backup.sh#L50)); restano elencate nel blocco «deprecate» dello stesso file. Nello stesso giro è stata **aggiunta `ERDB_LOCAL_BASE`**, che mancava dall'esempio pur essendo necessaria: la legge [`src/api/staticPosters.js:195`](../src/api/staticPosters.js#L195) e [`src/posters/drenaCodaPoster.js:77`](../src/posters/drenaCodaPoster.js#L77), e la unit la passa al container con `-e`. `ERDB_CONFIG` compare ancora come flag legacy `hasGlobalErdb` in `index.js`/`profilo.js`/`configurazione.js`, ma è marcata obsoleta in [`secrets.env.example:41`](../secrets.env.example#L41). `MISTRAL_API_KEY` e `CORS_ALLOWED_ORIGINS` non esistono più nel codice applicativo.

**Variabili d'ambiente per singolo container (chi legge cosa, con il file)**:

| Servizio | Variabili lette e file sorgente |
|---|---|
| **`app`** | Compose [`docker-compose.yml:34-44`](../docker-compose.yml#L34-L44): `PORT=7860` ([`index.js:58`](../index.js#L58)), `REDIS_URL` ([`redisClient.js:19`](../src/cache/redisClient.js#L19)), `ANIME_MAPPING_PATH` ([`mapping.js:40`](../src/anime/mapping.js#L40)). Dal `.env` / override: `AGENT_API` (opzionale: se `'on'` monta `/api/agent/v1`, [`src/api/agent/index.js:38`](../src/api/agent/index.js#L38), [`index.js:178`](../index.js#L178)), `HOST_URL` ([`index.js:225`](../index.js#L225), [`helpers.js:92`](../src/infra/helpers.js#L92), [`reconciler.js:83`](../src/stremio/reconciler.js#L83)), `MONGODB_URI` ([`connection.js:39`](../src/db/connection.js#L39), [`mongoConnect.js:43`](../src/infra/mongoConnect.js#L43)), `TMDB_API_KEY` ([`chiavi.js:66`](../src/configurazione/chiavi.js#L66)), `JWT_SECRET` ([`auth/index.js:55`](../src/api/auth/index.js#L55)), `ADMIN_PASS` ([`adminAuth.js:2`](../src/api/middleware/adminAuth.js#L2)), `ERDB_LOCAL_BASE` ([`staticPosters.js:195`](../src/api/staticPosters.js#L195), [`drenaCodaPoster.js:77`](../src/posters/drenaCodaPoster.js#L77)), `ERDB_CACHE_DIR` (default `/data/erdb-cache`, [`staticPosters.js:9`](../src/api/staticPosters.js#L9), [`drenaCodaPoster.js:25`](../src/posters/drenaCodaPoster.js#L25), [`gcPosterCache.js:126`](../src/posters/gcPosterCache.js#L126)), `TRAKT_CLIENT_ID` / `TRAKT_CLIENT_SECRET` ([`trakt.js:21,45-46`](../src/clients/trakt.js#L21)), `SYSTEM_LOG` ([`logger.js:5`](../src/infra/logger.js#L5)), `GRAPH_SERVICE_URL` (default `http://graph:7862`, [`graphClient.js:19`](../src/clients/graphClient.js#L19)), `YACA_COLLOCATI_PATH` ([`semiNuovi.js:30`](../src/pool/semiNuovi.js#L30)), `CATALOG_PAGE_SIZE` ([`config.js:14`](../src/config.js#L14)). |
| **`graph`** | Compose [`docker-compose.yml:83-88`](../docker-compose.yml#L83-L88) (sovrascrive [`services/graph/Dockerfile:14-18`](../services/graph/Dockerfile#L14-L18)): `PORT=7862` ([`servizio.py:1057`](../services/graph/servizio.py#L1057)), `YACA_TRANSIZIONE_PATH` / `V45_TRANSIZIONE_PATH` ([`:106-107`](../services/graph/servizio.py#L106-L107)), `YACA_VICINI_PATH` / `V45_VICINI_PATH` ([`:108-109,135`](../services/graph/servizio.py#L108-L109)), `ASSI_CANONE_PATH` ([`:110,143`](../services/graph/servizio.py#L110)), `KW_TFIDF_DIR` ([`:111,150`](../services/graph/servizio.py#L111), [`kids.py:59`](../services/graph/kids.py#L59)). Opzionali: `HOST` (default `0.0.0.0`, [`servizio.py:1056`](../services/graph/servizio.py#L1056)), `BLACKLIST_BAMBINI_PATH` / `BLACKLIST_PATH` ([`servizio.py:112,155`](../services/graph/servizio.py#L112), [`kids.py:51`](../services/graph/kids.py#L51)). |
| **`anime-source`** | `MONGODB_URI` / `MONGO_URI` ([`services/anime-source/cli.js:27`](../services/anime-source/cli.js#L27)), `TMDB_API_KEY` ([`identity.js:29`](../services/anime-source/src/identity.js#L29), [`tmdbFallback.js:106`](../services/anime-source/src/tmdbFallback.js#L106), [`tvdbBridge.js:17`](../services/anime-source/src/tvdbBridge.js#L17)), `ANIMEUNITY_BASE_URL` (default `https://animeunity.cx`, [`animeunity.js:11`](../services/anime-source/src/animeunity.js#L11)), `ANIME_MAPPINGS_PATH` / `ANIME_MAPPING_PATH` ([`mappingIndex.js:33-34`](../services/anime-source/src/mappingIndex.js#L33-L34)), `ANIME_OVERRIDES_PATH` ([`overrides.js:12-13`](../services/anime-source/src/overrides.js#L12-L13)), `MAPPINGS_MAX_AGE_MS` ([`identity.js:27`](../services/anime-source/src/identity.js#L27)). |
| **`tmdb-daemon`** | `TMDB_API_KEY` ([`chiavi.js:66`](../src/configurazione/chiavi.js#L66)), `TMDB_DUMP_CONCURRENCY` (default `8`, [`tmdbDumpDaemon.js:213`](../services/tmdb-daemon/tmdbDumpDaemon.js#L213)), `TMDB_DUMP_DELAY_MS` (default `285`, [`tmdbDumpDaemon.js:214`](../services/tmdb-daemon/tmdbDumpDaemon.js#L214)), `TMDB_DUMP_DIR` ([`tmdbDumpStore.js:14-15`](../services/tmdb-daemon/tmdbDumpStore.js#L14-L15)), `DUCKDB_PATH` / `DUCKDB_STAGING_PATH` ([`duckDbStore.js:27,38`](../src/indice/duckDbStore.js#L27)). |
| **`watchtower`** | Compose [`docker-compose.yml:171-174`](../docker-compose.yml#L171-L174): `WATCHTOWER_CLEANUP=true`, `WATCHTOWER_POLL_INTERVAL=3600`, `WATCHTOWER_LABEL_ENABLE=true`. |
| **`redis`** | Nessuna env letta; parametri passati in `command:` ([`docker-compose.yml:6`](../docker-compose.yml#L6)). |

La cartella dei poster già composti (`ERDB_CACHE_DIR`, default `/data/erdb-cache`, volume `yaca_erdb_cache`) si popola copiandoci dentro i poster prodotti fuori dal server con [`scripts/erdb-builder/build.js`](../scripts/erdb-builder/build.js) oppure al volo via `ERDB_LOCAL_BASE`; la rotta [`/erdb-poster/<file>`](../src/api/staticPosters.js) li serve da lì.

### 3.4 Autenticazione GHCR (se il repository/package è privato)
Se l'immagine container su GitHub Container Registry non è resa pubblica:
```bash
# `sudo` è necessario se poi monti /root/.docker/config.json in Watchtower (v. nota sotto)
echo "<GITHUB_PERSONAL_ACCESS_TOKEN>" | sudo docker login ghcr.io -u <GITHUB_USERNAME> --password-stdin
```
*(Se il package GHCR è impostato su 'Public', il login non è necessario).*

⚠️ **Se il package resta privato, Watchtower non vede quelle credenziali**: `docker login` scrive in `/root/.docker/config.json` sull'host, ma il container non lo vede. Dopo il login, scommenta in `docker-compose.yml` il mount `- /root/.docker/config.json:/config.json:ro` sotto il servizio `watchtower` e rilancia `docker compose up -d watchtower`. In alternativa (più semplice) rendi pubblico il package: Profile → Packages → yaca → Package settings → Change visibility.

### 3.5 Avvio dei container
Posizionarsi nella directory `/srv/yaca` ed eseguire l'avvio in background:

```bash
cd /srv/yaca
docker compose pull
docker compose up -d
```

Verificare che tutti e **sei** i container (`yaca-app`, `yaca-redis`, `yaca-graph`, `yaca-anime-source`, `yaca-tmdb-daemon`, `yaca-watchtower`) siano operativi:
```bash
docker compose ps
```

### 3.6 Verifica di Salute Locale
Eseguire una richiesta HTTP agli endpoint locali di salute e stato (tutti protetti da `x-admin-pass` tranne `/health` ed `/erdb-poster/health`):

```bash
curl -s http://127.0.0.1:7860/health | jq .
curl -s http://127.0.0.1:7860/erdb-poster/health | jq .
curl -s -H "x-admin-pass: <ADMIN_PASS>" http://127.0.0.1:7860/api/admin/ingestion-status | jq .
```

Risposta attesa: `HTTP/1.1 200 OK` su `/health` (con `status: "ok"` e `frontend.sha`), `ok: true` su `/erdb-poster/health` (503 finché `versioni.json` non viene scritto) e `overall: "green"` sul semaforo di [`src/infra/ingestionStatus.js`](../src/infra/ingestionStatus.js).

### 3.7 Servizio Anime Source (`anime-source`)
Modulo worker autonomo in background (`yaca-anime-source`) che scansiona le serie anime in corso, popola `anime_airing_state` su MongoDB e pubblica l'artefatto condiviso `/app/.cache/anime-mappings.json` sul volume `yaca_anime_source_cache` (montato in `:ro` su `yaca-app` come `/data/anime-source/anime-mappings.json`).
- **Verifica stato**: `docker compose ps` (`healthy`; diventa `unhealthy` se l'ultimo giro supera 12 ore **oppure** se `last-home-run.json` segnala `zeroItems: true`, vedi [`services/anime-source/src/discovery.js:212-240`](../services/anime-source/src/discovery.js#L212-L240)).
- **Health check manuale**: `docker compose exec anime-source node cli.js --health-check` (exit `0` se sano, `1` se obsoleto, assente o 0 item).
- **Verifica dati su MongoDB**: `db.anime_airing_state.countDocuments()` e `db.anime_airing_state.countDocuments({ homeReleases: { $exists: true } })`.
- **Cadenze in [`services/anime-source/cli.js:28-37`](../services/anime-source/cli.js#L28-L37)**: `--home` (prima pagina, ogni 15 minuti), `--home-full` (giro paginato sulle ultime due settimane, ogni 24 ore), scansione serie in corso ogni 3 ore (`REFRESH_AIRING_MS`).
- **Watchdog host**: Docker non riavvia autonomamente i container `unhealthy`; il timer [`ops/yaca-anime-source-watchdog.timer`](../ops/yaca-anime-source-watchdog.timer) controlla anche che `last-home-run.json` non sia più vecchio di 6 ore e riavvia il container. *(Nota: disattivare il watchdog durante guasti upstream noti di AnimeUnity per evitare loop di riavvii inutili.)*

---

## 4. Esposizione Pubblica con Tailscale Funnel

Tailscale Funnel consente di esporre la porta locale `7860` a chiunque su Internet (compresi client Stremio mobili e smart TV) su connessione HTTPS certificata da Let's Encrypt senza bisogno di acquistare un dominio o aprire porte sul router.

### 4.1 Prerequisiti nella Admin Console di Tailscale
Accedere alla dashboard Tailscale (`https://login.tailscale.com/admin`):
1. **DNS**:
   - Abilitare **MagicDNS**.
   - Abilitare **HTTPS Certificates**.
2. **Access Controls (ACL)**:
   Aggiungere l'attributo `funnel` nella sezione `nodeAttrs`:
   ```json
   "nodeAttrs": [
     {
       "target": ["autogroup:member"],
       "attr": ["funnel"]
     }
   ]
   ```

### 4.2 Attivazione del Funnel sul Server
Sul server casalingo, avviare il demone Funnel in background inoltrando la porta 443 HTTPS verso il loopback locale:

```bash
tailscale funnel --bg --https=443 http://127.0.0.1:7860
```

Verificare lo stato e l'URL pubblico assegnato:
```bash
tailscale funnel status
```

L'URL generato avrà il formato:
`https://<nome-nodo>.<nome-tailnet>.ts.net`

### 4.3 Allineamento HOST_URL
Aggiornare il file `/srv/yaca/.env` inserendo l'URL pubblico ottenuto:
```bash
# In /srv/yaca/.env:
HOST_URL=https://<nome-nodo>.<nome-tailnet>.ts.net
```

Riavviare il container applicativo per caricare il nuovo hostname nei manifest (`restart` NON rilegge il `.env`: serve ricreare il container):
```bash
cd /srv/yaca
docker compose up -d app
```

### 4.4 Verifica Esterna da Rete Terza
Da un dispositivo **non collegato a Tailscale** (ad esempio uno smartphone con connessione dati 4G/5G disattivando il Wi-Fi), aprire il browser o eseguire da terminale:

```bash
curl -s https://<nome-nodo>.<nome-tailnet>.ts.net/manifest.json | jq .
```

Se il manifest JSON risponde correttamente, l'addon è pronto per essere installato su Stremio aggiungendo l'URL `https://<nome-nodo>.<nome-tailnet>.ts.net/manifest.json`.

---

## 5. Cold Start TMDB Daemon (una notte)

### 5.1 Come Funziona
Il container dedicato `tmdb-daemon` (`yaca-tmdb-daemon`, `mem_limit: 2048m`) in [`docker-compose.yml:134-161`](../docker-compose.yml#L134-L161) (`command: ["node", "services/tmdb-daemon/cli.js"]`) gira in ciclo **ogni ora** (il container `app` non avvia il daemon). Al suo avvio, se `TMDB_API_KEY` è valida e i dati completi non sono già presenti nel volume `yaca_tmdb` (`/data/tmdb`), `TmdbDumpDaemon` avvia automaticamente il cold start:
- Scarica l'export giornaliero di TMDB e recupera i dettagli di **tutti i titoli, film e serie** (~533.000 al 2026-10, la conta cresce con TMDB).
- Esegue le richieste in parallelo con `TMDB_DUMP_CONCURRENCY` richieste in volo (default **8**) e una pausa di `TMDB_DUMP_DELAY_MS` ms fra un gruppo e il successivo (default **285**) per non incappare nel rate limit.
- Durata stimata con i default: **~9 ore**. Sequenziale (concurrency 1) la stessa mole sarebbe ~3 giorni.
- Artefatti prodotti in `/data/tmdb` (`yaca_tmdb`): `master_movies.jsonl`, `master_tv.jsonl`, `cursor.json`, `movies.parquet`, `tv.parquet`, `catalog.duckdb`, `titles_fts5.db`, `people.db`, `dump_status.json` (più `ita_annotations.*` scritti dal timer doppiaggi). Il daemon lavora **su staging** (`rebuildAndSwap`) per non contendere il lock DuckDB a `yaca-app` (`services/tmdb-daemon/tmdbDumpDaemon.js:507-513`).

Il criterio di completezza non è "i file esistono" ma: **i due JSONL `master_movies.jsonl` e `master_tv.jsonl` esistono e `cursor.json` ha `completed.movies` e `completed.tv` a `true`**. I parquet e gli indici sono un **derivato**: se esiste un JSONL preesistente, il daemon riconverte al boot (`Pre-existing JSONL detected. Parquet missing or stale: running boot conversion...`) e poi rigenera `catalog.duckdb`, `titles_fts5.db` e `people.db`. Per questo un parquet assente non fa ripartire il cold start, e un parquet già presente non lo evita.

> [!NOTE]
> Durante il cold start l'addon è **già funzionante** e risponde a Stremio; cataloghi e raccomandazioni si popoleranno progressivamente man mano che il dump avanza. Al termine il daemon passa in `dailySync` e poi cicla nello stesso processo ogni ora (`puoPartire` in [`services/tmdb-daemon/tmdbDumpDaemon.js:469`](../services/tmdb-daemon/tmdbDumpDaemon.js#L469)).

> [!WARNING]
> ~~"Elabora ~87.000 film e ~35.000 serie TV, ~120.000 chiamate, 10-12 ore"~~ — **valido fino al 2026-09-20, obsoleto**: era la stima della ricerca di progetto, basata su un export parziale. Il codice e `ops/server.env.example` parlano di ~533.000 titoli. Alzare `TMDB_DUMP_CONCURRENCY` accelera, ma il limite pratico è TMDB e la banda di casa: una concorrenza troppo alta fa fallire il cold start a metà (il cursore riprende, ma si perde tempo).

### 5.2 Monitoraggio del Cold Start
È possibile monitorare lo stato di avanzamento in tempo reale tramite i log di Docker o il CLI del daemon:

```bash
docker compose logs -f tmdb-daemon | grep -E "TmdbDump|parquet|Tier 2|people"
docker compose exec tmdb-daemon node services/tmdb-daemon/cli.js --status
docker compose exec tmdb-daemon node services/tmdb-daemon/cli.js --health-check
```

Oppure interrogando l'endpoint di stato protetto da credenziali admin (che legge `dump_status.json` dal volume `yaca_tmdb` tramite [`TmdbDumpStore.loadStatus`](../services/tmdb-daemon/tmdbDumpStore.js#L250-L394); segnala `isStale: true` se l'heartbeat supera **10 minuti**, se `lastSync` supera **36 ore** o se `phase === 'error'`):

```bash
curl -s -H "x-admin-pass: <ADMIN_PASS>" http://127.0.0.1:7860/api/admin/tmdb-dump/status | jq .
```

---

## 6. Accesso Admin via Node Sharing

Se il proprio PC di lavoro appartiene a un altro account o tailnet personale/aziendale, non è necessario disconnettersi dal proprio tailnet:
1. Dalla Admin Console Tailscale del tailnet in cui risiede il server casalingo, individuare la macchina del server.
2. Cliccare sul menu `...` del nodo e selezionare **Share machine...** (Node Sharing).
3. Inserire l'indirizzo email del proprio account principale oppure generare l'URL di invito.
4. Dal PC di lavoro, accettare l'invito.
5. Il server diventerà raggiungibile dal PC di lavoro tramite il suo indirizzo IP privato Tailscale (`100.x.y.z`) o il suo FQDN completo, permettendo l'accesso SSH o l'apertura delle pagine di amministrazione dell'addon senza passare per il tunnel pubblico.

---

## 7. Fase D — Dati, Backup e Sorveglianza

### 7.1 Configurazione Backup Notturno su Cloudflare R2

Atlas M0 non include backup automatici; la persistenza dei dati utente viene salvaguardata con dump notturni compressi caricati su un bucket Cloudflare R2 (10 GB gratuiti a vita).

#### 1. Configurazione rclone per Cloudflare R2
Installare rclone sul server casalingo:
```bash
sudo apt install -y rclone
```

Eseguire `sudo rclone config` per creare un remote denominato `r2` (il servizio di backup gira come root, quindi la config deve stare in `/root/.config/rclone/`):
- Type: `s3`
- Provider: `Cloudflare`
- `access_key_id`: la chiave R2 generata nella dashboard Cloudflare
- `secret_access_key`: il secret R2 generato
- `endpoint`: `https://<account_id>.r2.cloudflarestorage.com`

Verificare la connessione creando o listando il bucket:
```bash
rclone lsf r2:yaca-backups
```

#### 2. Installazione del Timer Systemd
Copiare lo script e i file di servizio systemd:

```bash
chmod +x /srv/yaca/ops/yaca-backup.sh
sudo cp /srv/yaca/ops/yaca-backup.service /etc/systemd/system/
sudo cp /srv/yaca/ops/yaca-backup.timer /etc/systemd/system/

sudo systemctl daemon-reload
sudo systemctl enable --now yaca-backup.timer
```

Verificare che il timer sia attivo e schedulato per le 03:30 di ogni notte:
```bash
systemctl list-timers yaca-backup.timer
```

#### 3. Test Manuale del Backup
Verificare che il backup funzioni correttamente eseguendolo una tantum:

```bash
sudo /srv/yaca/ops/yaca-backup.sh
```

Verificare la presenza del file `.archive.gz` su Cloudflare R2:
```bash
rclone lsf r2:yaca-backups
```

### 7.2 Procedura Verificata di Restore
In caso di perdita accidentale o corruzione dei dati su MongoDB Atlas (nota: [`ops/yaca-backup.sh:133`](../ops/yaca-backup.sh#L133) carica gli archivi nella sottocartella `/mongo/`, e `mongo:7` richiede `--entrypoint mongorestore` come documentato in [`ops/yaca-backup.sh:17-23`](../ops/yaca-backup.sh#L17-L23)):

```bash
# 1. Elencare i backup disponibili:
rclone lsf r2:yaca-backups/mongo

# 2. Scaricare l'archivio desiderato:
rclone copy r2:yaca-backups/mongo/yaca-mongo-backup-XXXXXXXX_XXXXXX.archive.gz /tmp/

# 3. Caricare le variabili d'ambiente (in una shell manuale NON sono esportate):
set -a; . /srv/yaca/.env; set +a

# 4. Ripristinare il database su MongoDB Atlas:
# Con mongorestore nativo (se installato):
mongorestore --uri="$MONGODB_URI" --archive=/tmp/yaca-mongo-backup-XXXXXXXX_XXXXXX.archive.gz --gzip --drop

# Oppure tramite container Docker (senza dipendenze sull'host):
docker run --rm --user "$(id -u):$(id -g)" --entrypoint mongorestore \
  -v /tmp:/backup mongo:7 \
  --uri="$MONGODB_URI" --archive=/backup/yaca-mongo-backup-XXXXXXXX_XXXXXX.archive.gz --gzip --drop

# 5. Rimuovere il file temporaneo:
rm /tmp/yaca-mongo-backup-XXXXXXXX_XXXXXX.archive.gz
```

*(Per i backup locali opzionali dei parquet/JSONL e della cache anime, vedi i commenti di restore in [`ops/yaca-dump-backup.sh:17-31`](../ops/yaca-dump-backup.sh#L17-L31).)*

### 7.3 Installazione dei Timer Systemd Periodici

I timer batch periodici completano la pipeline su `mate` (tutti i 7 timer in [`ops/`](../ops)):

#### 1. Timer Doppiaggi ITA (`yaca-doppiaggi.timer`)
Scarica gli indici di Antonio Genna, unisce le informazioni AnimeUnity da MongoDB Atlas e rigenera `ita_annotations.jsonl` nel volume `yaca_tmdb` due volte al giorno (04:00 e 16:00), spingendo il diff dei titoli cambiati nella coda Redis:

```bash
chmod +x /srv/yaca/ops/yaca-doppiaggi.sh
sudo cp /srv/yaca/ops/yaca-doppiaggi.service /srv/yaca/ops/yaca-doppiaggi.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now yaca-doppiaggi.timer
systemctl list-timers yaca-doppiaggi.timer
```
Dettagli completi: [`docs/TIMER_DOPPIAGGI.md`](TIMER_DOPPIAGGI.md).

#### 2. Timer Poster (`yaca-poster-eventi.timer` e `yaca-poster-gc.timer`)
Drena periodicamente la coda Redis dei poster (`yaca-poster-eventi`) e ripulisce ogni notte alle 05:00 i `.tmp` orfani e i poster oltre 60 giorni (`yaca-poster-gc`), entrambi via `docker exec` dentro `yaca-app`:

```bash
sudo cp /srv/yaca/ops/yaca-poster-eventi.service /srv/yaca/ops/yaca-poster-eventi.timer \
        /srv/yaca/ops/yaca-poster-gc.service /srv/yaca/ops/yaca-poster-gc.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now yaca-poster-eventi.timer yaca-poster-gc.timer
systemctl list-timers 'yaca-poster-*'
```
Dettagli completi su `ERDB_LOCAL_BASE`, contratto `versioni.json` e troubleshooting: [`docs/TIMER_POSTER.md`](TIMER_POSTER.md).

#### 3. Timer Opzionali: Watchdog Anime Source e Backup Dump Locali
- **Watchdog Anime (`yaca-anime-source-watchdog.timer`)**: riavvia `yaca-anime-source` se `unhealthy` o se `last-home-run.json` supera 6 ore. Installazione: `chmod +x /srv/yaca/ops/yaca-anime-source-watchdog.sh`, copia `.service`/`.timer`, `enable --now`. *(Tenere spento se AnimeUnity sta avendo cambi di API che richiedono aggiornamento codice, altrimenti riavvia il container a vuoto.)*
- **Backup dump locali (`yaca-dump-backup.timer`, `yaca-dump-backup-full.timer`)**: opzionali su R2 (`04:30` giornaliero parquet/anime, `05:00` domenica JSONL `--full`), stessa sequenza di copia e `enable --now` di `yaca-backup.timer`.

### 7.4 Monitoring Esterno a Zero RAM
Non installare agenti pesanti sul server. Configurare un servizio esterno gratuito (ad esempio **Healthchecks.io** o **UptimeRobot**):
- Tipo controllo: `HTTP GET`
- URL da monitorare: `https://<nome-nodo>.<tailnet>.ts.net/health`
- Frequenza: ogni 5 minuti
- Notifiche: via Email, Telegram o Discord in caso di mancata risposta (blackout, crash o disconnessione internet).

### 7.5 Manutenzione Ordinaria

> ⚠️ **Watchtower aggiorna le IMMAGINI, non il `docker-compose.yml`.** Quando un push cambia il compose
> (un volume nuovo, una variabile, un servizio in più), Watchtower scarica la nuova immagine ma **ricrea il
> container con la vecchia configurazione**: il mount e le env nuove non entrano mai, e il container resta
> `healthy` mentre il pezzo nuovo non c'è. È una rottura silenziosa, ed è già costata una diagnosi
> (19/10/2026: il volume dell'artefatto anime montato in un compose che nessuno applicava).
>
> **Dopo ogni push che tocca `docker-compose.yml`**, sul mate:
> ```bash
> ssh matebook
> git -C /srv/yaca pull                          # il compose e ops/ sono nel clone
> cd /srv/yaca && docker compose pull            # le immagini nuove
> docker compose up -d --no-build                # ← questo applica il compose
> docker compose ps                              # tutto healthy?
> ```
> E la verifica che il pezzo nuovo ci sia davvero: `docker inspect <container> --format '{{range .Mounts}}{{.Destination}} {{end}}'`
> deve elencare il volume nuovo, e `docker inspect <container> --format '{{range .Config.Env}}{{println .}}{{end}}' | grep <VARIABILE>`
> deve trovare la variabile nuova. **Senza il `up -d --no-build`, il deploy è a metà e sembra riuscito.**
>
> Il guardiano di questo e di altri silenzi: `node scripts/qa/preflight-deploy.js` (esce 1 se qualcosa non torna).

- **Aggiornamenti automatici app**: Watchtower controlla GHCR ogni 3600 secondi (1 ora). Quando una nuova commit entra su `main`, la GitHub Action compila l'immagine, Watchtower effettua il pull ed esegue il restart a zero downtime dell'app, rimuovendo la vecchia immagine.
  L'immagine di Watchtower **non è `containrrr/watchtower`**: il compose usa il fork mantenuto `ghcr.io/nicholas-fedor/watchtower`. Il progetto originale non è più aggiornato e il suo client parla l'API Docker 1.25 mentre Engine 29 richiede ≥ 1.40, quindi va in crash-loop. Il fork è drop-in: stesse label `com.centurylinklabs.watchtower.enable` e stesse variabili `WATCHTOWER_*`. Non "sostituirlo" con l'upstream.
- **Pulizia spazio disco**: Quando lo spazio libero scende verso i 30 GB, ripulire le cache di build e immagini orfane:
  ```bash
  docker system prune -f
  ```
- **Blackout improvvisi**: Poiché il laptop opera senza batteria, un'interruzione di corrente provocherà uno spegnimento improvviso. All'avvio successivo, Docker riavvierà automaticamente i container grazie alla direttiva `restart: unless-stopped`.

---

## 8. Trappole note e comandi utili

| Sintomo | Causa | Rimedio |
|---|---|---|
| Watchtower non aggiorna mai l'app | package GHCR privato e container senza credenziali | rendi pubblico il package, oppure `sudo docker login ghcr.io` + scommenta in `docker-compose.yml` il mount `/root/.docker/config.json:/config.json:ro` e poi `docker compose up -d watchtower` |
| Watchtower in crash-loop | immagine `containrrr/watchtower` (upstream, non più mantenuto, API Docker 1.25) | tieni il fork `ghcr.io/nicholas-fedor/watchtower` già presente nel compose |
| Poster con URL sbagliati o manifest con host errato | `HOST_URL` non aggiornato dopo il Funnel | correggi `.env` e **`docker compose up -d app`** (`restart` non rilegge il `.env`) |
| Il volume `yaca_tmdb` resta vuoto e il cold start riparte a ogni riavvio | `TmdbDumpStore` sceglie `/data/tmdb` solo se esiste `/data`: senza volume montato scrive silenziosamente in `.cache/tmdb` dentro il container, che sparisce a ogni `docker compose up` | verifica `docker compose config` e `docker volume ls \| grep yaca_tmdb`; il path del container deve contenere `master_movies.jsonl` |
| `ls /data/db` dal nome di qualche documentazione | path fantasma del vecchio Mongo locale | non montarlo: i dati utente stanno su Atlas via `MONGODB_URI`, il resto è rigenerabile |
| Cataloghi vuoti per ore | cold start TMDB in corso, oppure `TMDB_API_KEY` assente | `curl -H "x-admin-pass: <ADMIN_PASS>" http://127.0.0.1:7860/api/admin/tmdb-dump/status` |
| La ricerca non trova una frase naturale | la frase non è nella sintassi: il testo libero si cerca solo senza operatori, e con un operatore il resto è `ignorato` | scrivere gli operatori (`tema`, `anno`, `cast`, …); i motivi sono nei log `[RicercaUnificata]` |
| Backup notturno mai eseguito | rclone configurato per l'utente, ma il servizio gira come root | `sudo rclone config` (remote `r2`), oppure `User=<utente>` nel unit systemd |
| Dopo un blackout l'app non riparte | spegnimento sporco (batteria rimossa) | riavvia il server; i dati utente sono su Atlas e i parquet si rigenerano — in ultima istanza si reinstalla |

Comandi quotidiani (da `/srv/yaca`):

```bash
docker compose ps                 # stato dei 6 container (redis, app, graph, anime-source, tmdb-daemon, watchtower)
docker compose logs -f app        # log applicativi
docker stats --no-stream          # RAM/CPU reali per container
systemctl list-timers 'yaca-*'    # stato dei timer host
df -h /                           # spazio libero (tenere ≥ 30 GB)
docker system prune -f            # pulizia immagini e cache orfane
```

## Giro 7 (ticket 28-30): artefatti offline nuovi e cache fredda

Tre file nuovi in `services/graph/data/` — **fuori dal commit** (`.gitignore`), vanno copiati in
`/srv/yaca/services/graph/data/`:

| file | byte | sha256 (primi 16) |
|---|---|---|
| `x-concept-clean.npz` | 162481 | vedi `titlecoer-manifest.json` |
| `conflict-map.json` | 783633 | vedi `titlecoer-manifest.json` |
| `broad-specific.json` | 382890 | vedi `titlecoer-manifest.json` |
| `titlecoer-manifest.json` | — | il manifest con i tre sha256 |

Si rigenerano con:

```bash
py -3 services/graph/upstream/titlecoer-conflict-broad.py
py -3 services/graph/upstream/titlecoer-conflict-broad.py --holdout   # numeri dell'hold-out
```

Se mancano, il servizio parte lo stesso: `interessi._mappe_giro7()` lo dichiara una volta e le due
regole che leggono gli artefatti (`BROAD_NON_NUDO`, conflitto fra concetti) restano spente.

**La cache delle liste è FREDDA**: `parametri.impronta()` cambia (12 parametri nuovi del giro 7) e
`POST /scaffali` con `board_giorno` risponde con una chiave in più (`pool`). Il client Node
(`src/pool/index.js`) indicizza tutto il pool in `assigned`; `shelvesResolver.js` espone al manifest
solo `scaffali`. Dopo il deploy: svuotare `shelvesCache` (o aspettare il TTL) perché le liste
costruite con la ricetta vecchia non contengono il pool.
