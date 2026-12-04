# Timer e Gestione Poster: Coda Eventi, GC e Contratto ERDB

Questo documento descrive i due timer di sistema dedicati ai poster ([`ops/yaca-poster-eventi.*`](../ops/yaca-poster-eventi.service) per [`src/posters/drenaCodaPoster.js`](../src/posters/drenaCodaPoster.js) e [`ops/yaca-poster-gc.*`](../ops/yaca-poster-gc.service) per [`src/posters/gcPosterCache.js`](../src/posters/gcPosterCache.js)), il funzionamento della coda eventi su Redis, il contratto formale del volume `yaca_erdb_cache` ([`src/posters/volumeContract.js`](../src/posters/volumeContract.js)) e il rapporto con ERDB ([`src/posters/erdb/build.js`](../src/posters/erdb/build.js), [`ops/erdb-legion/`](../ops/erdb-legion/README.md)).

---

## 1. Cos'è e Obiettivo Operativo

I poster composti sono file statici serviti dalla rotta `/erdb-poster/<file>` ([`src/api/staticPosters.js`](../src/api/staticPosters.js)) e, finché il titolo o la locandina sorgente non cambiano, quel file va bene per mesi. Quando però un titolo **diventa doppiato** (o non lo è più), cambia locandina sorgente, oppure manca dal volume, il file va rigenerato senza attendere la scadenza naturale.

### La coda eventi (`src/posters/codaEventi.js`)
La coda vive in Redis ([`src/posters/codaEventi.js`](../src/posters/codaEventi.js)) su tre chiavi con TTL **7 giorni** (`TTL_SECONDS = 604800`):
- `event_queue:in_attesa` (`LIST` delle chiavi `tipo|id` in ordine di arrivo);
- `event_queue:eventi` (`HASH` `chiave -> JSON` con `{ tipo, id, badge }`, deduplica via `HSETNX`);
- `event_queue:tentativi` (`HASH` `chiave -> conteggio fallimenti`, scarto automatico dopo `MAX_TENTATIVI = 5`).

`take(n)` (default `DEFAULT_BATCH = 10`) legge gli eventi **senza rimuoverli**: restano in coda finché `done(evento)` non li chiude o `fail(evento)` non esaurisce i 5 tentativi.

**La coda ha due produttori**:
1. **Il diff dei doppiaggi**: `services/doppiaggi-source` scrive `ita_annotations.diff.json` e [`scripts/push-diff-in-coda.js`](../scripts/push-diff-in-coda.js) (eseguito a fine giro da [`ops/yaca-doppiaggi.sh`](../ops/yaca-doppiaggi.sh)) accoda un evento per ogni titolo cambiato.
2. **La rotta `/erdb-poster/<file>` on-miss**: quando un file non è in cartella e l'istanza ERDB locale non risponde entro 5 s (`TIMEOUT_ERDB_MS` in [`src/api/staticPosters.js:67`](../src/api/staticPosters.js#L67)), la rotta risponde 404 (o 302 su `fallback` ammesso) e inoltra l'evento in coda in modalità fire-and-forget (`mettiInCoda`, riga 144). Il tetto di 5 s è volutamente più corto del render a freddo di un anime (~8,6–11,8 s misurati dal mate): il drenatore ha 20 s per completarlo al giro dopo.

### Il drenatore (`src/posters/drenaCodaPoster.js`) e il GC (`src/posters/gcPosterCache.js`)
- **Drenatore ([`src/posters/drenaCodaPoster.js`](../src/posters/drenaCodaPoster.js))**: prende fino a 10 eventi per giro, carica la mappa anime TMDB→Kitsu solo se nel lotto ci sono id TMDB (`serveMappa`), scarica il JPEG da ERDB con header `Accept: image/jpeg` e verifica i magic byte `ff d8` (`eJpeg` in [`src/posters/drenaPoster.js:68-71`](../src/posters/drenaPoster.js#L68-L71)), scrive su `<file>.<pid>-<n>.tmp` e rinomina atomicamente, aggiornando `posterIndex` e `versioni.json`. Durata **misurata** il 19/10/2026 a coda vuota: **1 s** (risoluzione systemd). Non lancia mai: Redis o ERDB giù → esce **0**; esce **1** solo se manca `ERDB_LOCAL_BASE`. Watchdog interno: 10 minuti (`DEFAULT_TIMEOUT_GIRO_MS = 600000`).
- **Garbage Collector ([`src/posters/gcPosterCache.js`](../src/posters/gcPosterCache.js))**: mantiene sotto controllo il volume `yaca_erdb_cache` rimuovendo:
  1. file `.tmp` orfani con età > **15 minuti** (`TMP_ORPHAN_MS`);
  2. poster con `mtime` più vecchio di **`ttlDays` giorni** (60 gg in produzione), fino a `maxDelete`.
  Protezioni: barriera di grazia di **60 minuti** (`WRITER_GRACE_MS`), salto esplicito di `versioni.json`, `report.json` e `sorgenti.json` (`SKIPPED_FILES`), e conservazione di qualsiasi file il cui nome non sia riconosciuto da `erdbIdDaNomeFile`. Alla cancellazione rimuove la voce anche da `posterIndex`.

### Cadenze Operative
- **Drenaggio (`yaca-poster-eventi.timer`)**: nel repo ogni **10 minuti** (`:00,10,20,30,40,50`). Gli eventi sono 10–50 al giorno e un giro a coda vuota costa ~1 s.
- **Garbage Collector (`yaca-poster-gc.timer`)**: una volta al giorno alle **05:00** con `--max-delete 3000 --ttl-days 60`.
  > [!NOTE]
  > **Perché `--max-delete 3000` e non il default JS `500`**: il 28/11/2026 su `yaca_erdb_cache` sono stati misurati **109.887 file (15,9 GB)** con crescita di **~850 file/giorno**. Con il tetto a 500 il backlog cresceva di ~350 file al giorno per costruzione e la soglia dei 60 giorni non arrivava mai a incidere; `3000` supera la crescita giornaliera pur mantenendo un argine contro giri distruttivi su cartelle errate ([`ops/yaca-poster-gc.service:12-15`](../ops/yaca-poster-gc.service#L12-L15)).

---

## 2. Architettura del Deploy: Perché Systemd Timer, e Perché Dentro il Container

Come gli altri job batch schedulati di YACA (`ops/yaca-doppiaggi.*`, `ops/yaca-backup.*`, `ops/yaca-dump-backup.*`) il lavoro è un **Systemd Timer + Oneshot Service**: dieci minuti di lavoro al giorno non giustificano un container sempre allocato su un server da 8 GB.

La differenza rispetto agli altri timer è **dove** gira il processo. `yaca-doppiaggi.service` chiama Node direttamente sull'host, ma lì il modulo ha le sue dipendenze e i suoi file. Il drenatore, invece, è uno script **dell'app** e ha bisogno di tre cose che sull'host non ci sono:

1. **Le dipendenze dell'app**: `ioredis` per la coda e `better-sqlite3`/DuckDB per la mappa anime. Sono dentro l'immagine `ghcr.io/gabrielefuoco/yaca`, compilate per quella piattaforma.
2. **La rete del compose**: `REDIS_URL=redis://redis:6379` e `redis` è un nome interno della rete Docker — dall'host non si risolve.
3. **La cartella dei poster**: `ERDB_CACHE_DIR=/data/erdb-cache` è il volume `yaca_erdb_cache`, cioè **la stessa cartella che serve la rotta `/erdb-poster/<file>`**. Fuori dal container quel percorso non esiste; il drenatore scriverebbe file che nessuno vedrebbe mai.

Per questo `ExecStart` è un `docker exec` dentro il container `yaca-app`: è l'unico posto dove le tre cose sono già vere. Le variabili d'ambiente arrivano con `-e`, dallo stesso `/srv/yaca/.env` che il compose passa a `yaca-app`: il drenatore e l'app non possono così leggere due configurazioni diverse.

Il `--dry-run` esiste per lo stesso motivo: dentro un timer un errore non gestito accenderebbe la pagina dei failed e l'unico che la guarda è un umano che non c'è.

---

## 3. Componenti nel Repository (`ops/`)

- [`ops/yaca-poster-eventi.service`](../ops/yaca-poster-eventi.service): unità systemd `oneshot`.
  - `EnvironmentFile=-/srv/yaca/.env`: legge `ERDB_LOCAL_BASE` ed `ERDB_CACHE_DIR`, passate dentro `yaca-app` con `-e`.
  - `ExecStart=/usr/bin/flock -n /run/yaca-poster-eventi.lock /usr/bin/docker exec --workdir /app -e ERDB_LOCAL_BASE=${ERDB_LOCAL_BASE} -e ERDB_CACHE_DIR=${ERDB_CACHE_DIR} yaca-app node src/posters/drenaCodaPoster.js`: il lock non bloccante `flock -n` impedisce che due giri sovrapposti (ad es. se ERDB o la mappa anime rallentano oltre l'intervallo del timer) processino gli stessi 10 eventi.
  - `Restart=no`: Redis o ERDB giù non fanno fallire l'unità (lo script esce 0). Se `docker` non è in `/usr/bin` sul server, va cambiato quel percorso.
  - `TimeoutStartSec=15min`: lascia margine al watchdog interno dello script (`600 s`).
  - `StandardOutput/StandardError=journal`.
- [`ops/yaca-poster-eventi.timer`](../ops/yaca-poster-eventi.timer): timer systemd su `OnCalendar=*-*-* *:00,10,20,30,40,50:00`, con `Persistent=true` e `RandomizedDelaySec=30`.
- [`ops/yaca-poster-gc.service`](../ops/yaca-poster-gc.service): unità systemd `oneshot` per il GC.
  - `ExecStart=/usr/bin/docker exec --workdir /app -e ERDB_CACHE_DIR=${ERDB_CACHE_DIR} yaca-app node src/posters/gcPosterCache.js --max-delete 3000 --ttl-days 60` (`TimeoutStartSec=15min`).
- [`ops/yaca-poster-gc.timer`](../ops/yaca-poster-gc.timer): timer systemd giornaliero alle `05:00` (`OnCalendar=*-*-* 05:00:00`, `Persistent=true`, `RandomizedDelaySec=60`).

### Tabella di riferimento delle unità e gestione sovrapposizioni

| Unità | `OnCalendar` | `Persistent` | `RandomizedDelaySec` | Cosa esegue (`TimeoutStartSec`) | Dove scrive | Come si verifica | Sovrapposizioni (`flock`) |
|---|---|---|---|---|---|---|---|
| [`yaca-poster-eventi.timer`](../ops/yaca-poster-eventi.timer) / [`.service`](../ops/yaca-poster-eventi.service) | `*-*-* *:00,10,20,30,40,50:00` ([`:8`](../ops/yaca-poster-eventi.timer#L8)) | `true` ([`:9`](../ops/yaca-poster-eventi.timer#L9)) | `30` ([`:12`](../ops/yaca-poster-eventi.timer#L12)) | `docker exec ... yaca-app node src/posters/drenaCodaPoster.js` ([`service:36`](../ops/yaca-poster-eventi.service#L36), `15min` [`:41`](../ops/yaca-poster-eventi.service#L41)) | JPEG, `versioni.json` in `ERDB_CACHE_DIR` (`/data/erdb-cache`), aggiorna `posterIndex` e coda Redis | `systemctl list-timers 'yaca-poster-*'`; `journalctl -u yaca-poster-eventi.service`; `curl -s http://127.0.0.1:7860/erdb-poster/health` | **Non bloccante (`flock -n`)**: `/usr/bin/flock -n /run/yaca-poster-eventi.lock` ([`service:36`](../ops/yaca-poster-eventi.service#L36)) — se il lock è occupato esce subito senza avviare `docker exec` *(il commento a riga 34 cita «5 minuti», il `.timer` scatta ogni 10)* |
| [`yaca-poster-gc.timer`](../ops/yaca-poster-gc.timer) / [`.service`](../ops/yaca-poster-gc.service) | `*-*-* 05:00:00` ([`:7`](../ops/yaca-poster-gc.timer#L7)) | `true` ([`:8`](../ops/yaca-poster-gc.timer#L8)) | `60` ([`:10`](../ops/yaca-poster-gc.timer#L10)) | `docker exec ... yaca-app node src/posters/gcPosterCache.js --max-delete 3000 --ttl-days 60` ([`service:22`](../ops/yaca-poster-gc.service#L22), `15min` [`:24`](../ops/yaca-poster-gc.service#L24)) | Rimuove `.tmp` (> 15 min) e poster (`mtime` > 60 gg) in `ERDB_CACHE_DIR` e da `posterIndex` | `systemctl list-timers 'yaca-poster-*'`; `journalctl -u yaca-poster-gc.service`; `--dry-run` | **Nessun `flock`** in [`service:22`](../ops/yaca-poster-gc.service#L22): la sicurezza con scrittori concorrenti usa la barriera `WRITER_GRACE_MS` (60 min) e il salto `.tmp` < 15 min |

### Le due variabili d'ambiente

Vanno nel `.env` del server (`/srv/yaca/.env`), accanto alle altre:

```bash
# Base dell'istanza ERDB locale, COL TOKEN dentro il path (senza si prende un 404 su ogni
# poster). La base deve essere raggiungibile DA DENTRO il container yaca-app: se l'istanza ERDB
# sta sulla stessa rete compose del progetto `yaca`, si usa il nome del suo servizio
# (non 127.0.0.1: dentro il container quello è l'app stessa).
ERDB_LOCAL_BASE=http://erdb:3000/Tk-<tuo-token>

# Cartella dei poster già composti, servita da /erdb-poster/: dentro il container è il volume
# yaca_erdb_cache. Se la omitti, lo script usa il suo default, che è lo stesso (/data/erdb-cache).
ERDB_CACHE_DIR=/data/erdb-cache
```

Il drenatore non accetta una base senza token e non ha un default di comodo: senza, ogni richiesta sarebbe un 404 e la coda consumerebbe i suoi 5 tentativi per evento per scoprire ogni volta la stessa cosa. Per questo l'assenza è un errore **rumoroso** (exit 1 con il messaggio che spiega cosa mettere dove).

---

## 3-bis. Il Volume, il Contratto (`volumeContract.js`) e il Rapporto con ERDB

Il volume Docker `yaca_erdb_cache` (`/data/erdb-cache`, configurabile via `ERDB_CACHE_DIR`) è l'interfaccia condivisa tra i produttori di poster e la rotta HTTP dell'app.

1. **Contratto di versione ([`src/posters/volumeContract.js`](../src/posters/volumeContract.js))**:
   - Ogni produttore (`erdb-builder`, `drena-coda-poster`, e `static-posters` al primo render on-miss se assente) scrive atomicamente `versioni.json` nel volume:
     - `contratto: 1`, `schemaVersion: 1`;
     - `versioni.disegno`: hash `BADGE_IMG_VERSION` calcolato sui byte del font in [`src/stremio/formatters/posterBadgeVersion.js:11-24`](../src/stremio/formatters/posterBadgeVersion.js#L11-L24);
     - `versioni.convenzione: "calcolaVersionePoster"`.
   - `GET /erdb-poster/health` e `GET /erdb-poster/versioni` ([`src/api/staticPosters.js:239-256`](../src/api/staticPosters.js#L239-L256)) rispondono `200` se la directory esiste e `versioni.disegno === BADGE_IMG_VERSION`, altrimenti `503`.
   - Quando un poster richiesto da `/erdb-poster/:file` manca dopo il tentativo su ERDB, `registraRichiestaPoster` logga `[StaticPosters] ANOMALIA: poster richiesto non presente nel volume: <fileName>` e lo registra nel buffer circolare `ultimiMancanti` (max 50 voci, esposto in `/erdb-poster/health` e nel semaforo `GET /api/admin/ingestion-status`).

2. **Mappa delle sorgenti ([`src/posters/sorgenti.js`](../src/posters/sorgenti.js))**:
   - L'hash del nome file (`calcolaVersionePoster({ erdbId, badge, source })`) include il token canonico dell'immagine TMDB (`estraiTokenSorgente`, es. `/abc123.jpg` → `abc123`).
   - Poiché la coda `codaEventi` trasporta solo `{ tipo, id, badge }` (senza `source`), `sorgenti.json` nel volume salva la mappa `erdbId -> token` (`MAX_SORGENTI_KEYS = 200000`, cache RAM TTL `60 s`). Così `drenaCodaPoster`, [`posterDaEvento.js`](../src/posters/posterDaEvento.js) e [`libraryPosterRefresh.js`](../src/posters/libraryPosterRefresh.js) producono esattamente lo stesso nome file richiesto da `StremioFormatter`.

3. **Indice in RAM ([`src/posters/posterIndex.js`](../src/posters/posterIndex.js))**:
   - Mantiene in memoria un `Set<string>` dei file presenti in `ERDB_CACHE_DIR` (caricato via `readdir` asincrono), evitando decine di `fs.statSync` bloccanti a ogni pagina di catalogo. Viene tenuto aggiornato da `drenaPoster.scrivi` (`aggiungi`) e `gcPosterCache` (`rimuovi`).

4. **Rapporto con ERDB ([`src/posters/erdb/build.js`](../src/posters/erdb/build.js) e [`ops/erdb-legion/`](../ops/erdb-legion/README.md))**:
   - [`src/posters/erdb/build.js`](../src/posters/erdb/build.js) è l'unica fonte di verità per la nomenclatura (`posterFileName`, `posterUrl`, `sanitizeErdbId`, `sanitizePart`) e per la build batch offline invocata da [`scripts/erdb-builder/build.js`](../scripts/erdb-builder/build.js) sulle liste generate da [`dump-list.js`](../scripts/erdb-builder/dump-list.js) e [`dump-list-anime.js`](../scripts/erdb-builder/dump-list-anime.js).
   - [`ops/erdb-legion/`](../ops/erdb-legion/README.md) conserva le patch storiche per l'immagine patchata `erdb-patch:0.7.5` ([`erdb-badge.patch`](../ops/erdb-legion/patch/erdb-badge.patch) per `customBadge` e [`erdb-formato.patch`](../ops/erdb-legion/patch/erdb-formato.patch) per il supporto `Accept: image/jpeg`). Gli script one-shot di prefill su Legion sono stati rimossi il 28/11/2026 (`526400ae`).

---

## 4. Installazione sul Server (`mate`)

Dalla cartella principale del progetto sul server (`/srv/yaca`):

```bash
# 1. Copiare le unità systemd nella directory di sistema
sudo cp /srv/yaca/ops/yaca-poster-eventi.service /srv/yaca/ops/yaca-poster-eventi.timer \
        /srv/yaca/ops/yaca-poster-gc.service /srv/yaca/ops/yaca-poster-gc.timer /etc/systemd/system/

# 2. Ricaricare la configurazione di systemd
sudo systemctl daemon-reload

# 3. Abilitare e avviare entrambi i timer
sudo systemctl enable --now yaca-poster-eventi.timer yaca-poster-gc.timer
```

Prima conviene accertarsi che `ERDB_LOCAL_BASE` e `ERDB_CACHE_DIR` siano nel `/srv/yaca/.env` (vedi §3): senza la base il primo giro esce 1 e lo dice.

---

## 5. Verifica e Monitoraggio

### 5.1 Verifica dello stato dei Timer e del Volume
```bash
systemctl list-timers 'yaca-poster-*'
curl -s http://127.0.0.1:7860/erdb-poster/health | jq .
```

### 5.2 Esecuzione manuale di prova
Per innescare immediatamente un ciclo senza attendere lo scatto del timer:
```bash
# Drenatore tramite systemd o direttamente nel container
sudo systemctl start yaca-poster-eventi.service
cd /srv/yaca && docker exec --workdir /app yaca-app node src/posters/drenaCodaPoster.js

# GC (prima sempre con --dry-run!)
cd /srv/yaca && docker exec --workdir /app yaca-app node src/posters/gcPosterCache.js --dry-run --max-delete 3000 --ttl-days 60
sudo systemctl start yaca-poster-gc.service
```

### 5.3 Prova a mano senza toccare nulla (`--dry-run`)
Il `--dry-run` sul drenatore prende gli eventi e **dice** quali file scriverebbe: nessun download, nessuna scrittura, nessun `done`/`fail`:
```bash
cd /srv/yaca && docker exec --workdir /app \
  -e ERDB_LOCAL_BASE="$(grep '^ERDB_LOCAL_BASE=' /srv/yaca/.env | cut -d= -f2-)" \
  yaca-app node src/posters/drenaCodaPoster.js --dry-run
```
Se la coda è vuota l'ultima riga è `coda vuota: niente da rifare`. Altrimenti elenca un `da rifare <file> (n/N)` per ogni file che il giro vero avrebbe scritto.

### 5.4 Controllo dei Log
Il log di entrambi i servizi finisce nel journal delle rispettive unit:
```bash
journalctl -u yaca-poster-eventi.service -n 100 --no-pager
journalctl -u yaca-poster-gc.service -n 100 --no-pager
```
La riga di chiusura di ogni giro del drenatore è il riepilogo:
```
[Drena] 6 presi, 6 resi, 0 falliti — out=/data/erdb-cache
```
e, quando qualcosa non torna, dice perché: `motivi: http_404=6, timeout=2`, `avvisi: redis=1`, `mappa anime NON pronta (store_non_pronto su 4 eventi…)`. **`avvisi: redis=1` non è una coda vuota**: è una coda che non si è potuta leggere.

> [!NOTE]
> Nel messaggio d'errore per `ERDB_LOCAL_BASE` mancante ([`src/posters/drenaCodaPoster.js:56`](../src/posters/drenaCodaPoster.js#L56)) il testo cita ancora il vecchio nome `yaca-drena` per `systemctl`/`journalctl`: l'unità reale è `yaca-poster-eventi.service`.

### 5.5 Quando qualcosa non funziona
| Cosa si vede | Cosa significa | Cosa fare |
|---|---|---|
| exit 1 e `CONFIGURAZIONE: manca la base dell'istanza ERDB locale` | manca `ERDB_LOCAL_BASE` nel `.env` (o la variabile non è passata dentro il container) | metterla in `/srv/yaca/.env`, riavviare la unit |
| `docker exec`: `No such container: yaca-app` | il container dell'app non è acceso | `docker compose up -d app` |
| `avvisi: redis=1` | Redis non raggiungibile | controllare `docker compose ps redis` |
| `motivi: http_404=N` quasi tutti | base ERDB sbagliata (manca il token nel path, o host/porta non è quello) | riverificare `ERDB_LOCAL_BASE` con un `curl` |
| `mappa anime NON pronta` | la mappa TMDB→Kitsu non è stata caricata in tempo: i poster anime di quel giro hanno solo il lato TMDB | il giro successivo la ricarica; se persiste, guardare il `journalctl` del servizio |
| la unit è `failed` ma il journal è vuoto | il problema è a monte del drenatore (Docker, container) | `systemctl status yaca-poster-eventi.service` |

---

## 6. Disinstallazione

Per disattivare e rimuovere completamente il timer dal server:

```bash
# 1. Arrestare e disabilitare i timer
sudo systemctl stop yaca-poster-eventi.timer yaca-poster-gc.timer
sudo systemctl disable yaca-poster-eventi.timer yaca-poster-gc.timer

# 2. Rimuovere i file di configurazione systemd
sudo rm -f /etc/systemd/system/yaca-poster-eventi.service /etc/systemd/system/yaca-poster-eventi.timer \
           /etc/systemd/system/yaca-poster-gc.service /etc/systemd/system/yaca-poster-gc.timer

# 3. Ricaricare systemd
sudo systemctl daemon-reload
```

La coda non si svuota disinstallando il timer: gli eventi restano in Redis e vengono presi al giro successivo, quando il timer torna su. Se non torna mai più, vanno presi a mano con `docker exec … node src/posters/drenaCodaPoster.js`.
