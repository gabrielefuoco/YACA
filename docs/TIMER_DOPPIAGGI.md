# Timer Doppiaggi ITA: Scraper Periodico & Unione Anime

Questo documento descrive il funzionamento, l'architettura, l'installazione, la verifica e la disinstallazione del timer di sistema per il modulo **`services/doppiaggi-source`** su ambiente Linux (host home server `mate`).

---

## 1. Cos'è e Obiettivo Operativo

Il servizio [`services/doppiaggi-source`](../services/doppiaggi-source/cli.js) è il componente autonomo di YACA incaricato di costruire la verità sui titoli disponibili in italiano per film, serie e anime:
1. **Scraping cortese degli indici** ([`src/indici.js`](../services/doppiaggi-source/src/indici.js)): scarica le **87 pagine d'indice** note in `KNOWN_PAGES` di *Il Mondo dei Doppiatori* (`antoniogenna.net/doppiaggio/`: 27 `film`, 25 `telefilm`, 32 `anim` inclusi `anim-film.htm` e `anim-film-1..6.htm`, 3 `soap`, più eventuale discovery di nuove sottopagine `anim-film-*`) con delay di 800 ms, connessione singola, `User-Agent` identificativo e cache su disco con TTL di **12 ore** e rotazione di `Math.ceil(pagine/4)` pagine per giro (**22** a regime). La decodifica HTML prova prima UTF-8 e ripiega su `windows-1252` solo se compaiono caratteri di sostituzione `\uFFFD`.
2. **Parsing & Disambiguazione** ([`src/parse.js`](../services/doppiaggi-source/src/parse.js), [`cli.js:330-370`](../services/doppiaggi-source/cli.js#L330-L370)): applica le tre regole misurate (rimozione tag senza spazi, normalizzazione articolo invertito italiano e inglese, estrazione anno esatto di disambiguazione) e arricchisce fino a `detailLimit = 50` omonimi non risolti nelle zone configurate (default `anim-film`) leggendo le relative schede di dettaglio.
3. **Matching & Fusioni** ([`src/match.js`](../services/doppiaggi-source/src/match.js), [`src/annotations.js`](../services/doppiaggi-source/src/annotations.js)): incrocia le schede con i dump JSONL del catalogo YACA (`master_movies.jsonl`, `master_tv.jsonl`; fallback automatico su Parquet/DuckDB se i JSONL mancano), fonde in precedenza `true > null > assente`:
   - gli anime doppiati da `anime_airing_state` su MongoDB Atlas (sola lettura, veto serie `maxEpisodeNumber > 3` → `tv`);
   - i titoli in lingua originale italiana (`original_language = 'it'`, `extractItalianOriginalRows`);
   - il sidecar durevole `.resolved-identities.json` prodotto da `--resolve-ids` ([`src/resolvedIdentities.js`](../services/doppiaggi-source/src/resolvedIdentities.js)).
4. **Scrittura atomica, Diff & Guardia** ([`src/writer.js`](../services/doppiaggi-source/src/writer.js), [`src/giro.js`](../services/doppiaggi-source/src/giro.js), [`src/diff.js`](../services/doppiaggi-source/src/diff.js)): calcola `ita_annotations.diff.json` **prima** di sovrascrivere `ita_annotations.jsonl` (atomico con `scriviAtomicoSync`) e `ita_annotations.meta.json`. Se i `true` calano oltre il **2%** (`GUARD_THRESHOLD = 0.02`), blocca la sovrascrittura, azzera il diff marcandolo `guardia: true` (salvando i cambi scartati in `cambiNonApplicati`) ed esce con codice `2`.

### Cadenza Operativa
Come stabilito nelle decisioni di cortesia e aggiornamento quotidiano:
- **Due passate al giorno: alle 04:00 e alle 16:00**.
- La cadenza dimezza la latenza di ricezione dei nuovi doppiaggi (massimo 12 ore sull'indice, 48 ore di finestra completa con rotazione a un quarto per giro) con un impatto a regime di **22** pagine aggiornate per giro (fino a 44 richieste al giorno verso la fonte).

---

## 2. Architettura del Deploy: Perché Systemd Timer

A differenza del modulo gemello [`services/anime-source`](../services/anime-source/cli.js) (che opera come demone persistente in container Docker `yaca-anime-source` con polling home incrementale ogni 15 minuti, home completa ogni 24 ore e scansione serie in corso ogni 3 ore), `doppiaggi-source` è stato implementato come **Systemd Timer + Oneshot Service**:

1. **Esecuzione episodica batch vs Demone 24/7**:
   L'esecuzione con cache calda richiede circa **7 secondi** (misurato il 19/10/2026: 04:01:09 → 04:01:16, stato 0). Tenere un container Docker Node.js sempre allocato in RAM per girare ~14 secondi al giorno sprecherebbe circa 150–250 MB di memoria su un server a risorse limitate (8 GB RAM totali condivisi con OS, app, Redis, grafo, daemon e `anime-source`).
2. **Accesso diretto ai dump del catalogo & Lock**:
   Il modulo ha bisogno di leggere `master_movies.jsonl` e `master_tv.jsonl` e di scrivere `ita_annotations.*` nel volume Docker `yaca_tmdb` (`/var/lib/docker/volumes/yaca_tmdb/_data`). Per evitare sovrapposizioni tra giri consecutivi sullo stesso artefatto, `ops/yaca-doppiaggi.sh:95-96` acquisisce un lock esclusivo `flock -w 300 9` su `/run/yaca-doppiaggi.lock` **dopo** la gestione rapida di `--health-check`.
3. **Coerenza con le operazioni esistenti**:
   Segue il pattern dei job batch schedulati di YACA in [`ops/`](../ops) (`yaca-backup.*`, `yaca-dump-backup.*`).

---

## 3. Componenti nel Repository (`ops/`)

- [`ops/yaca-doppiaggi.sh`](../ops/yaca-doppiaggi.sh): Wrapper bash eseguibile (gira con `set -euo pipefail`, gestisce l'uscita CLI senza `exec` finale così da eseguire il push del diff).
  - Carica le variabili da `/srv/yaca/.env` (in particolare `MONGODB_URI` e, per `--resolve-ids`, `TMDB_API_KEY`).
  - Forza IPv4 su Node (`NODE_OPTIONS="${NODE_OPTIONS:-} --dns-result-order=ipv4first"`) per evitare problemi di routing IPv6 casalingo.
  - Risolve `node` su 5 percorsi candidati (mise `22`, mise `latest`, `command -v`, `/usr/local/bin/node`, `/usr/bin/node`) ed effettua il bootstrap di `npm install --omit=dev` in `services/doppiaggi-source/` se `mongodb` non è presente.
  - Gestisce `--health-check` subito (prima del lock, così un controllo di salute non aspetta mai dietro un giro di scrape).
  - Acquisisce `flock -w 300 9` su `/run/yaca-doppiaggi.lock`.
  - Risolve automaticamente `TMDB_DIR` controllando `/data/tmdb`, `/var/lib/docker/volumes/yaca_tmdb/_data` o `.cache/tmdb`.
  - Esegue `cli.js` passando eventuali flag extra (`--dry-run`, `--force-refresh`, `--resolve-ids`, ecc.).
  - Se `cli.js` esce `0` e `ita_annotations.diff.json` esiste, spinge il diff nella coda Redis dentro `yaca-app` tramite `scripts/push-diff-in-coda.js`; se la push fallisce, esce `1` in modo rumoroso.
- [`ops/yaca-doppiaggi.service`](../ops/yaca-doppiaggi.service): Unità systemd di tipo `oneshot` (`WorkingDirectory=/srv/yaca`, `PATH` con mise Node 22).
- [`ops/yaca-doppiaggi.timer`](../ops/yaca-doppiaggi.timer): Timer systemd configurato su `OnCalendar=*-*-* 04,16:00:00` con `Persistent=true` e `RandomizedDelaySec=60`.

### Tabella di riferimento dell'unità e gestione sovrapposizioni

| Unità | `OnCalendar` | `Persistent` | `RandomizedDelaySec` | Cosa esegue | Dove scrive | Come si verifica | Sovrapposizioni (`flock`) |
|---|---|---|---|---|---|---|---|
| [`yaca-doppiaggi.timer`](../ops/yaca-doppiaggi.timer) / [`.service`](../ops/yaca-doppiaggi.service) | `*-*-* 04,16:00:00` ([`:6`](../ops/yaca-doppiaggi.timer#L6)) | `true` ([`:7`](../ops/yaca-doppiaggi.timer#L7)) | `60` ([`:8`](../ops/yaca-doppiaggi.timer#L8)) | `/bin/bash /srv/yaca/ops/yaca-doppiaggi.sh` ([`service:15`](../ops/yaca-doppiaggi.service#L15)) → `services/doppiaggi-source/cli.js` + `scripts/push-diff-in-coda.js` in `yaca-app` ([`sh:134-158`](../ops/yaca-doppiaggi.sh#L134-L158)) | `${TMDB_DIR}/ita_annotations.jsonl`, `.meta.json`, `.diff.json` ([`sh:128,155`](../ops/yaca-doppiaggi.sh#L128)), cache indici in `${CACHE_DIR}` ([`:32`](../ops/yaca-doppiaggi.sh#L32)), coda Redis in `yaca-app` ([`:158`](../ops/yaca-doppiaggi.sh#L158)) | `systemctl list-timers yaca-doppiaggi.timer`; `journalctl -u yaca-doppiaggi.service -n 100`; `sudo bash /srv/yaca/ops/yaca-doppiaggi.sh --health-check` ([`:84-88`](../ops/yaca-doppiaggi.sh#L84-L88)) | **Bloccante con timeout 300 s**: `exec 9>/run/yaca-doppiaggi.lock` + `flock -w 300 9` ([`sh:95-96`](../ops/yaca-doppiaggi.sh#L95-L96)); oltre 300 s logga e esce `0`. `--health-check` gira **prima** del lock ([`:84-88`](../ops/yaca-doppiaggi.sh#L84-L88)) |

---

## 4. Installazione sul Server (`mate`)

Dalla cartella principale del progetto sul server (`/srv/yaca`):

```bash
# 1. Rendere eseguibile lo script wrapper
chmod +x /srv/yaca/ops/yaca-doppiaggi.sh

# 2. Copiare le unità systemd nella directory di sistema
sudo cp /srv/yaca/ops/yaca-doppiaggi.service /etc/systemd/system/
sudo cp /srv/yaca/ops/yaca-doppiaggi.timer /etc/systemd/system/

# 3. Ricaricare la configurazione di systemd
sudo systemctl daemon-reload

# 4. Abilitare e avviare il timer
sudo systemctl enable --now yaca-doppiaggi.timer
```

---

## 5. Verifica e Monitoraggio

### 5.1 Verifica dello stato del Timer
Per verificare che il timer sia attivo e visualizzare il prossimo orario di scatto (04:00 o 16:00):
```bash
systemctl list-timers yaca-doppiaggi.timer
# oppure
systemctl status yaca-doppiaggi.timer
```

### 5.2 Esecuzione manuale di prova
Per innescare immediatamente un ciclo senza attendere l'orario prefissato:
```bash
# Tramite systemd
sudo systemctl start yaca-doppiaggi.service

# Oppure direttamente tramite lo script wrapper
sudo /srv/yaca/ops/yaca-doppiaggi.sh
```

### 5.3 Controllo dei Log
Per visualizzare i log dettagliati dell'ultimo ciclo:
```bash
journalctl -u yaca-doppiaggi.service -n 100 --no-pager
```

### 5.4 Verifica Battito di Salute (`--health-check`)
Il modulo scrive un battito di salute in `last-run.json`. È possibile interrogarlo in qualsiasi momento (restituisce exit 0 se l'ultimo giro è avvenuto da meno di 24 ore):
```bash
sudo bash /srv/yaca/ops/yaca-doppiaggi.sh --health-check
```

> Nota (03/10/2026): il `bash` davanti non è un vezzo. Lo script era committato **senza il bit
eseguibile**, quindi il comando senza `bash` rispondeva `comando non trovato` — la verifica di fine
mappa `doppiaggio-ita` se n'è accorta. Il bit ora c'è, ma la riga resta con `bash` perché funzioni
anche se il file viene copiato perdendo i permessi.

### 5.5 Ispezione dei file prodotti
I file vengono scritti accanto ai dump JSONL:
```bash
# Ispezione conteggio righe
wc -l /var/lib/docker/volumes/yaca_tmdb/_data/ita_annotations.jsonl

# Statistiche salvate nel metadato
cat /var/lib/docker/volumes/yaca_tmdb/_data/ita_annotations.meta.json
```

A ogni giro scritto nasce anche `ita_annotations.diff.json`: **quali titoli hanno cambiato
doppiaggio** (diventati doppiati / non più doppiati), cioè quali poster composti vanno rifatti.
È calcolato *prima* della riscrittura del `.jsonl` (è l'unico momento in cui su disco c'è ancora il
giro precedente) e nel `journalctl` la riga da cercare è `[Diff] N cambi di doppiaggio in questo giro`.

```bash
# I cambi dell'ultimo giro
cat /var/lib/docker/volumes/yaca_tmdb/_data/ita_annotations.diff.json
```

Dal lato dell'app, [`scripts/push-diff-in-coda.js`](../scripts/push-diff-in-coda.js) legge quell'artefatto e mette in coda
[`scripts/push-diff-in-coda.js`](../scripts/push-diff-in-coda.js), che invalida in Redis le pagine `tmdb_catalog:*` contenenti i titoli cambiati (così il suffisso ` · ITA` nel nome si aggiorna subito senza attendere il TTL di 14 giorni).
aspettare il TTL. L'app legge invece le annotazioni finali tramite [`src/catalog/itaAnnotations.js:37`](../src/catalog/itaAnnotations.js#L37) (snapshot in RAM con TTL 60 s).

**Dal 04/10/2026 la push è dentro il giro** (`ops/yaca-doppiaggi.sh`, passo 8), non più un comando a
mano. Finché era manuale i poster cambiati restavano vecchi finché qualcuno non se ne ricordava — e
il diff è un **delta**: un cambiamento riportato in un giro non ricompare in quello dopo, quindi una
push dimenticata è una perdita **permanente** (quel poster resta vecchio fino al TTL della sua fascia,
che per un titolo concluso è **200 giorni**). Gira dentro `yaca-app` perché lì ci sono le tre cose che
servono: le dipendenze dell'app (ioredis), la rete del compose e il volume `yaca_tmdb` su `/data/tmdb`.

Lo script **aspetta che Redis sia connesso** (`--attesa-redis <ms>`, default 10 s) prima di spingere, e
**esce 1** se un evento non è finito in coda: distinguere "era già in coda" da "non ci sono riuscito"
è l'unica cosa che impedisce a un guasto di passare per un successo. La riga finale dice tre numeri
(spinte, già in coda, falliti) e **nomina** gli eventi perduti.

A mano resta possibile, ed è idempotente (a deduplicare è la coda):

```bash
docker exec --workdir /app yaca-app node scripts/push-diff-in-coda.js --file /data/tmdb/ita_annotations.diff.json
```

---

## 6. Disinstallazione

Per disattivare e rimuovere completamente il timer dal server:

```bash
# 1. Arrestare e disabilitare il timer
sudo systemctl stop yaca-doppiaggi.timer
sudo systemctl disable yaca-doppiaggi.timer

# 2. Rimuovere i file di configurazione systemd
sudo rm -f /etc/systemd/system/yaca-doppiaggi.service /etc/systemd/system/yaca-doppiaggi.timer

# 3. Ricaricare systemd
sudo systemctl daemon-reload
```
