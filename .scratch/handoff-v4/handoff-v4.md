# Handoff YACA v4 — dopo il secondo test utente reale (25/12/2026, profilo «Film e serie»)

> **Perimetro**: solo YACA (`src/cura/`, `src/api/`, `src/profilo/`, `src/libreria/`, `src/ricerca/`, `services/graph/`, `docs/`). Nessun LLM in YACA. Nessun dettaglio FuegoLAB.
> **Origine**: report dell'agente `report-team-agente-film-2026-12-25.md` + verifica dei transcript di produzione (5 chat film, sessioni del 24–25/12). Tutti i punti sotto sono stati confermati dal vivo.

---

## 1. Lo stato/rinomina/ordine delle righe del motore si perde quando il cluster rigenera (ALTO)

**Fatto verificato** (cura v10→v11→v13→v15 del 25/12):
- La cura v11 scrive 5 `riga.stato { acceso:false }` su id motore **esistenti** nell'istantanea viva (`yaca_5ce9573d88_series`, `yaca_0b322a7804_series`, `yaca_5da7f41a86_movie`, `yaca_06ca11d32f_series`, `yaca_c2c792d965_series`). Il `PUT` passa (nessun 400: gli id esistevano).
- La compilazione successiva rigenera quei cluster con **id nuovi** (hash del nuovo set di semi, seed presi in parte dalle righe dell'agente) e li mette online **accesi**: `Isekai · Reincarnazione: motore: accesa: aggiunta`, `Epica storica e medievale: accesa: aggiunta`, mentre le righe spente risultano `rimosse`. `riconciliaRighe` non ha collegato vecchio→nuovo (Jaccard < 0.5) e le `riga.stato` sono rimaste orfane senza dirlo.
- Risultato: l'utente aveva chiesto «togli gli anime», l'agente ha spento le righe, e dopo la compilazione le righe anime sono tornate accese con altri id. Solo la seconda scrittura (v15, con gli id nuovi) le ha spente davvero.

**Richiesta**:
1. **Persistenza dell'intento utente sul cluster motore**: quando un cluster rigenera con id nuovo, eredita `stato` / `nome` / `posizione` dalla riga precedente anche se l'overlap è sotto 0.5 (matching per nome invariato, seme in comune, stesso medium, o lineage dal motore) — una riga spenta non deve tornare accesa da sola.
2. Se un'op della cura cita un id motore che sparisce alla compilazione, non ignorarla in silenzio: applica la riconciliazione o dichiarala in `righeOrfane` **e** in un campo esplicito `righeMotoreNonRispettate: [{ rowId, nome, statoRichiesto, esito }]`.
3. `POST /compile` espone il diff delle righe motore: `righeMotore: { aggiunte: [...], rimosse: [...], riattivate: [...], spente: [...] }` con `{rowId, nome, motivo?}`, e in `righeCambiate` `azione: "rigenerata"` quando l'id cambia per lo stesso cluster.
4. Test: `riga.stato acceso:false` su riga motore → nuova compilazione con segnali che cambiano il cluster → la riga resta spenta o viene dichiarata non rispettata; nessun ritorno silenzioso.

---

## 2. La riconciliazione automatica non deve bruciare `versione` (ALTO)

**Fatto verificato**: nelle 4 scritture della chat di audit ci sono due `conflitto_versione` apparentemente immotivati:
- v11 scritta → compilazione con migrazione righe motore → **v12** (nessuna scrittura);
- v13 scritta → compilazione con migrazione → **v14** (nessuna scrittura) → `scrivi_cura` con `expectedVersion: 13` rifiutata «La cura è alla versione 14, non 13». La v14 aveva le stesse operazioni della v13 (nessun altro autore).
La causa è documentata: [`CURA_AND_AGENT_API.md` §6] «`riconciliaRighe` … riscrive le operazioni della cura con i nuovi id (incrementando `versione`)». Per il client è indistinguibile da una scrittura concorrente.

**Richiesta** (una delle due, preferibilmente entrambe):
1. **Separare la revisione utente dalla migrazione**: la migrazione automatica aggiorna un campo a parte (es. `revisioneMigrazione` / `migrataIl`) e **non** incrementa `versione`; oppure `GET /cure` espone `versione` (scritture) + `migrazione` e `PUT /cure` accetta `expectedVersion` sulla versione scritture.
2. **Diagnostica del conflitto**: il `409 conflitto_versione` include `versioneAttuale`, `autore`/`origine` (`agente | pannello | migrazione | sistema`), `aggiornataIl`, e se le operazioni sono cambiate o solo gli id; `GET /cure` aggiunge `ultimaScrittura: { origine, il }` e uno storico breve (`GET /cure/storico?limit=20`: versione, origine, il, operazioni cambiate). Serve a rispondere a «chi ha scritto la v14?».

---

## 3. Ricerca titoli: le serie mancano e i risultati hanno due forme (ALTO)

**Fatto verificato** (`GET /api/ricerca?tipo=titolo&q=…&limit=5`):
- `The Witcher` → solo film (*The Witcher: Nightmare of the Wolf*, *Dietro le quinte*, *Making…*), **niente serie** (71912).
- `The Sandman` → solo film del 1991/2017; `Ted Lasso` → niente serie; `The Good Place` → solo film omonimi.
- Le forme sono miste: `{ id: "tmdb:550", name, type: "movie", releaseInfo, poster }` per alcuni risultati e `{ id: 85720, name, vote_average, … }` **senza `type`** per altri (id numerico nudo: per l'agente è ambiguo per costruzione).
- Latenza: in batch paralleli di 4–8 ricerche, 7 chiamate su ~24 hanno superato i 10 s (timeout del client).

**Richiesta**:
1. `tipo=titolo` cerca **film e serie** (TMDB multi o due chiamate movie+tv fuse) e restituisce le serie con il loro `type`/`medium`; parametro opzionale `medium=movie|series` per filtrare.
2. **Forma unica** per ogni risultato: `{ id: "tmdb:<id>", tmdbId: <int>, type: "movie"|"series", name, releaseInfo?, poster?, vote_average? }` (mai id numerico nudo; mai risultati senza `type`).
3. Prestazioni: una ricerca titolo non deve richiedere >5 s a regime (cache/indice locale se serve) — il client aggiungerà timeout 30 s, retry breve e limite di concorrenza, ma 7/24 di timeout restano troppi.
4. Test con `The Witcher` (serie 71912 presente), `Ted Lasso`, `The Good Place`, `The Sandman`; test forma risultati.

---

## 4. Neutralizzare/override dei semi Stremio sbagliati + diagnostica libreria (MEDIO-ALTO)

**Fatto verificato**: nel profilo «Film e serie» c'è `tv:12477` **«Fourth Reading»** (genere News, senza anno/poster, voto 8) tra i semi di libreria, accanto a `movie:12477` **«La tomba delle lucciole»** (amato). È l'item Stremio del film risolto sul medium sbagliato. Oggi non c'è modo di neutralizzarlo: `togli_gusto` cancella solo i segnali `agent`, il segnale Stremio resta e continua a contare in `/seeds`, `/state`, righe e analisi. Inoltre `GET /api/profilo/libreria` restituisce `itemId` in formati misti: `tmdb:79788`, `kitsu:42241`, `tt0252985`, `tmdb:movie:671` (doppio prefisso).

**Richiesta**:
1. **Semi ignorati per profilo**: `POST /api/agent/v1/signals/ignora { chiave: "tv:12477", motivo? , profileId? }`, `DELETE .../ignora?chiave=`, e `ignorati` esposti in `GET /seeds` / `GET /state` (lista `{chiave, titolo?, motivo?, il}`). Un seme ignorato: non compare in `semi`/`semiScoperti`, non conta nei totali, non alimenta righe né motore (come se non esistesse), ma resta in cronologia raw.
2. **Override di medium**: alternativa/complementare, `POST /api/agent/v1/signals/override { da: "tv:12477", a: "movie:12477" }` (o `chiave` + `medium` corretti) per correggere la risoluzione di un item Stremio sbagliato, con effetto su `/seeds` e sulle righe.
3. **Libreria normalizzata + diagnostica**: `itemId` canonico (`movie:<id>`/`tv:<id>`) con campi `tmdbId`, `medium`, `fonte` (`stremio` | `yaca`), `risoluzione: { ok, motivo? }`; un `itemId` con prefisso doppio o tipo incoerente (News per un film) va segnalato (`risoluzione.ok=false`) e non deve entrare nei semi senza avviso. Sistemare l'ingest Stremio che ha prodotto `tv:12477`.
4. Test: ignora → sparisce da seeds/state; override → `movie:12477` presente, `tv:12477` no; libreria con `itemId` canonico e diagnostica.

---

## 5. Metadati dei semi nelle letture (`generi`/`anno`) per l'audit semantico (MEDIO)

**Fatto verificato**: per verificare 9 semi fuori tema l'agente ha chiamato ~53 `dettaglio_titolo` (uno per seme) perché `semi`/`righe` non portano generi/anno. Il controllo «seme coerente col nome della riga» (Chernobyl dentro *Fantasy · serie* passa tutti i controlli di sovrapposizione) resta manuale.

**Richiesta**: includere nelle risposte di `GET /api/agent/v1/seeds` e `GET /api/agent/v1/rows` (per ogni seme di ogni riga) i metadati già disponibili dalla meta Tier 1: `generi` (array), `anno`, `voto`, e se esiste `anime: boolean` (o `animation: boolean`). Se la risposta diventerebbe pesante, esporre `?dettagli=1` (o `arricchisci=semi`) e/o un endpoint batch `POST /api/agent/v1/semi/dettagli { chiavi: [...] }` max 100. Con cache. Test.

---

## 6. Cura in delta / limite operazioni (MEDIO)

**Fatto verificato**: il profilo ha 12 righe agente + 5 righe motore = **18–23 operazioni** su un limite di **30** (`PUT /cure` sostituisce tutta la lista). A ogni giro l'agente ha dovuto ricostruire a mano 18–23 operazioni (rischio di perdere righe, margine quasi zero).

**Richiesta**:
1. `PATCH /api/agent/v1/cure` con **delta** applicato dal server: `{ expectedVersion, aggiungi?: [op], aggiorna?: [op], rimuovi?: [{op: "riga.aggiungi", rowId}], ordina?: [ids] }` — il server legge la cura corrente, applica le modifiche in modo atomico (le `riga.aggiungi` esistenti restano) e risponde con la cura nuova; **oppure** alzare il limite a 60 operazioni.
2. Rendere atomico anche il caso `riga.aggiungi` + `riga.unisci` nella stessa richiesta (la macro deve vedere le righe create nel primo passaggio; oggi un `unisci` su righe appena aggiunte dà 400).

---

## 7. Minori

- **`riga.togli` su riga motore** = spegne (docs §6): confermare che sia idempotente e che non rientri nel punto 1.
- **`POST /compile`**: `metriche` per riga già ci sono; aggiungere `righeMotore` (§1) e `righeSpente/Accese` nel diff.
- **`GET /istantanee`**: includere `migrazioniRighe` se la compilazione ha riconciliato id.
- **Segnali**: `ignora` (§4) deve valere anche per `proponi_voti`? No — lato plugin escluderemo i semi ignorati dalle proposte voti una volta esposti in `/seeds`.

---

## Addendum — trovati dal collaudo v4 (25/12/2026, profilo temporaneo)

- **`riga.semiMotore` su seme rotto**: una riga motore conteneva `movie:79788` (Watchmen serie risolto come film); `riga.semiMotore.togli: ["movie:79788"]` viene rifiutato con `Seme sconosciuto: movie:79788 non esiste nell'indice come film` → impossibile togliere il seme rotto. Serve accettare la rimozione di un seme presente nella riga anche se non risolve nell'indice.
- **`riga.semiMotore` non idempotente + `togli: []`**: dopo `aggiungi`, `GET /cure` restituisce `{ op: "riga.semiMotore", aggiungi: [...], togli: [] }`; un `PUT /cure` successivo fallisce per `togli` vuoto e, una volta omesso, per «Il seme movie:155 è già nella riga "Supereroi"» (validato **prima** di `expectedVersion`, quindi 409). Omettere gli array vuoti in `GET /cure` e rendere idempotente la ri-validazione di `riga.semiMotore`.
- **`righeOrfane` include righe agente rimosse**: `r_...` tolto con `riga.togli` compare in `righeOrfane` alla compilazione; escludere le righe agente rimosse esplicitamente.
- **Ricerca**: *The Witcher* e *The Sandman* restituiscono ancora solo film; `medium` non è ancora filtrato lato YACA (il plugin mitiga con buffer 30 + filtro locale). Vedi §3.
