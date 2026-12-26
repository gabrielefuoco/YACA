# Cura della home e API dell'agente esterno

Questo documento è il riferimento completo del modulo **cura** (`src/cura/`) e della superficie
HTTP **`/api/agent/v1`** (mappa `.scratch/cura-e-api`, ticket 01–23): il modello
cura → compilazione → home corrente, l'autenticazione con token proprietario e Bearer, ogni rotta
con schemi ed esempi reali, le 12 operazioni ammesse, i limiti dichiarati, gli errori, il
contratto del motore (`gruppi` su `POST /scaffali` e `POST /spiegazione`), il comportamento in
Stremio e cosa è volutamente fuori perimetro.

La storia del *perché* e delle decisioni prese durante i lavori sta in `.scratch/cura-e-api/`
(`spec.md` e `issues/`), `.scratch/handoff-v3/` (dopo il primo test utente reale del
24/12/2026), `.scratch/handoff-v4/` (dopo il secondo test utente reale del 25/12/2026) e
`.scratch/handoff-v5/` (dopo il test sul pannello del 25/12/2026); qui è documentato **il
codice com'è adesso**.

---

## 1. Cos'è e a chi serve

YACA calcola da solo la home di Stremio: partendo dai semi dell'utente (titoli visti, amati o
in libreria) interroga il motore a grafo Python, raggruppa, verifica, nomina le righe, assegna
i titoli in modo esclusivo e ne ruota una parte con il decadimento giornaliero.

L'API `/api/agent/v1` nasce per un'**app esterna proprietaria** (chat + agente, con
approvazione umana lato app) che vuole **costruire e curare il profilo** senza passare dal
cookie di sessione del frontend: rinominare o spegnere righe, riordinarle, creare righe con
semi scelti, fondere o separare gruppi, iniettare segnali (`loved`/`liked`/`watched`/`negative`),
chiedere spiegazioni e vedere il risultato **in Stremio**.

- **Interruttore**: la superficie è accesa solo con `AGENT_API=on`
  ([`index.js:178-180`](../index.js#L178-L180)). Con il flag spento il router non è montato
  (e, anche invocato direttamente, risponde `404 non_trovato`,
  [`src/api/agent/index.js:60-65`](../src/api/agent/index.js#L60-L65)); in più pool, manifest
  e catalog handler ignorano la home compilata.
- **Confine netto**: YACA espone primitivi deterministici e verificati; non contiene alcun LLM,
  nessuna chat e nessuna UI dedicata all'agente (§13).

### I confini dei moduli

| Modulo | Cosa possiede | Porta pubblica |
|---|---|---|
| [`src/cura/`](../src/cura/) | Cura (istruzioni), home corrente compilata (la home con i titoli), limiti, validazione e risoluzione in `gruppi`, compilazione sincrona, letture (`/state`, `/seeds`, `/rows`) | [`src/cura/index.js`](../src/cura/index.js) |
| [`src/api/agent/index.js`](../src/api/agent/index.js) | Le rotte HTTP `/api/agent/v1`, la verifica della chiave Stremio, il rate limit di auth e il token dell'agente (`agenttokens`) | router Express |
| [`src/api/middleware/sessione.js`](../src/api/middleware/sessione.js) | L'unico punto che legge cookie `yaca_session` **o** `Authorization: Bearer …`, popola `req.utenteId` e formatta `{ error: { code, message } }` | `richiedeSessione`, `erroreDominio`, `hashToken` |
| [`src/library/`](../src/library/) | I fatti oggettivi: cronologia, segnali dell'agente (`source: 'agent'`), la **scala unica di precedenza** (`PRECEDENZA_SEGNALE`) e le etichette di provenienza (`etichettaSorgente`) | [`src/library/index.js`](../src/library/index.js) |
| [`src/profile/`](../src/profile/) | Profili-persone (`generale \| anime \| bambini`), anagrafica, profilo attivo, derivazione delle leve (`derivaLeve`) | [`src/profile/index.js`](../src/profile/index.js), [`anagrafica.js`](../src/profile/anagrafica.js), [`tipo.js`](../src/profile/tipo.js) |
| [`src/pool/istantanea.js`](../src/pool/istantanea.js) | Il ponte fra la home corrente compilata e la home servita a Stremio (pool, manifest, catalog handler) | `flagAgenteAcceso`, `leggiHomeCorrente`, `righeServibili`, `shelvesDaSnapshot`, `tokenHome` |
| [`src/clients/graphClient.js`](../src/clients/graphClient.js) | Client HTTP verso il motore Python (`GET /health`, `POST /scaffali`, `POST /vicini`, `POST /spiegazione`) | `scaffali`, `vicini`, `spiegazione`, `getGraphHealthVersions` |
| [`services/graph/`](../services/graph/) | Il motore Python: riceve semi e `gruppi`, calcola scaffali; calcola i vicini e spiega un titolo per seme. **Non conosce** cura, home compilata né agente | `GET /health`, `POST /scaffali`, `POST /vicini`, `POST /spiegazione` |

**Regola di isolamento**: per l'API il profilo è una **scatola chiusa**. Arriva un `profileId`
opaco e la proprietà si verifica **sempre** contro l'account della sessione
([`src/cura/contesto.js:23-66`](../src/cura/contesto.js#L23-L66),
[`src/api/agent/index.js:336-352`](../src/api/agent/index.js#L336-L352)): un `profileId` di un
altro account (o inesistente) risponde sempre `404 non_trovato`.

---

## 2. Come si comincia (quickstart)

### Prerequisiti e variabili d'ambiente

| Variabile | Valore | Perché |
|---|---|---|
| `AGENT_API` | `on` | Abilita il router `/api/agent/v1` ([`index.js:178`](../index.js#L178)) e abilita la lettura della home corrente in Stremio ([`src/pool/istantanea.js:21-23`](../src/pool/istantanea.js#L21-L23)). Con qualunque altro valore (o assente) tutto è spento. |
| `GRAPH_SERVICE_URL` | es. `http://graph:7862` | URL base del motore Python ([`src/clients/graphClient.js:19`](../src/clients/graphClient.js#L19)). Serve per `POST /compile`, `POST /explain` e `GET /neighbors`. |

L'account YACA deve **già esistere**: l'API dell'agente non crea account su una chiave Stremio
sconosciuta.

### 1) Ottenere il token proprietario

La chiave Stremio dell'utente è il passe-partout del suo account Stremio e non si revoca per
singola app. Per questo si invia **una volta sola** a `POST /api/agent/v1/auth`: YACA la
verifica contro Stremio (`GetUser`, [`src/api/agent/index.js:71-91`](../src/api/agent/index.js#L71-L91)),
cerca l'account YACA esistente e conia un token proprietario (`crypto.randomBytes(32).toString('base64url')`).

- Il **token in chiaro esiste solo nella risposta** di `/auth`.
- In Mongo (collezione `agenttokens`, [`src/models/AgentToken.js:15-30`](../src/models/AgentToken.js#L15-L30))
  si salva solo `sha256(token)` con `{ tokenHash, userId, label, createdAt, lastUsedAt, revokedAt }`.
- La password di Stremio non entra mai in YACA.

> **Nota sulla porta**: gli esempi usano `http://localhost:7860` (la porta di `docker-compose.yml`);
> in locale la porta è quella impostata in `PORT` nel proprio `.env` (es. `7000`).

```bash
curl -sS -X POST http://localhost:7860/api/agent/v1/auth \
  -H 'Content-Type: application/json' \
  -d '{
    "stremioAuthKey": "LA_TUA_AUTH_KEY_STREMIO",
    "label": "agente-casa"
  }'
```

Risposta:

```json
{
  "token": "yaca_token_base64url_di_43_caratteri",
  "userId": "usr_abc123",
  "profiles": [
    { "id": "p_gen1", "name": "Generale", "tipo": "generale", "attivo": true }
  ],
  "activeProfileId": "p_gen1"
}
```

### 2) Usare `Authorization: Bearer …` su tutte le rotte

Il middleware unico `richiedeSessione`
([`src/api/middleware/sessione.js:108-128`](../src/api/middleware/sessione.js#L108-L128))
accetta `Authorization: Bearer <token>` **oltre** al cookie `yaca_session` del frontend,
verifica l'hash su `agenttokens` con `revokedAt: null` e imposta `req.utenteId`. Aggiorna
`lastUsedAt` al massimo una volta ogni **60 secondi**
([`src/api/middleware/sessione.js:34,82-88`](../src/api/middleware/sessione.js#L34)).

Lo stesso middleware protegge sia `/api/agent/v1/*` sia le **rotte di dominio esistenti**:
- `/api/profilo` ([`src/api/profilo.js:6`](../src/api/profilo.js#L6))
- `/api/configurazione` ([`src/api/configurazione.js:6`](../src/api/configurazione.js#L6))
- `/api/ricerca` ([`src/api/ricerca.js:7`](../src/api/ricerca.js#L7))

Esempi:

```bash
TOKEN="yaca_token_base64url_di_43_caratteri"

# Stato compatto del profilo attivo
curl -sS http://localhost:7860/api/agent/v1/state \
  -H "Authorization: Bearer $TOKEN"

# Rotta di dominio esistente (identica a come risponde al frontend col cookie)
curl -sS http://localhost:7860/api/profilo \
  -H "Authorization: Bearer $TOKEN"

# Scrivere una cura e poi compilarla
curl -sS -X PUT http://localhost:7860/api/agent/v1/cure \
  -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{
    "expectedVersion": 0,
    "operazioni": [
      { "op": "riga.aggiungi", "nome": "Serata con amici", "semi": [603, 1399] }
    ]
  }'

curl -sS -X POST http://localhost:7860/api/agent/v1/compile \
  -H "Authorization: Bearer $TOKEN"
```

### 3) Revocare il token

La revoca è soft (`revokedAt = new Date()`) e colpisce **solo il token che ha autenticato la
richiesta**:

```bash
curl -sS -X POST http://localhost:7860/api/agent/v1/auth/revoke \
  -H "Authorization: Bearer $TOKEN"
```

Risposta: `{ "success": true }`. Da quel momento il token risponde `401 non_autenticato` su
qualsiasi rotta. Se si chiama `/auth/revoke` con il solo cookie di sessione (senza Bearer),
risponde `401 non_autenticato` perché non c'è nessun token agente da revocare
([`src/api/agent/index.js:173-177`](../src/api/agent/index.js#L173-L177)).

> **Nessuna identità dal client**: nessuna rotta accetta `userId` o `userHandle` in query o
> body come identità. `profileId` sì (è un id opaco di un profilo dell'account autenticato).

---

## 3. Il modello

### Cura → Compilazione → Home corrente

Tre oggetti distinti, tre verbi distinti:

1. **Cura** (collezione `cure`, [`src/cura/models/Cura.js`](../src/cura/models/Cura.js)):
   le **istruzioni** dell'agente per un profilo, una per `(owner, profilo)` (indice unico).
   Ha una `versione` intera che cresce di 1 a ogni scrittura utente (`PUT`/`PATCH /cure`)
   riuscita; la riconciliazione automatica degli id motore in compilazione **non** incrementa
   `versione`, ma aggiorna il contatore separato `revisioneMigrazione` e `migrazione: { il, da, a }`.
   Il documento conserva anche `ultimaScrittura: { origine, il }` (`origine`: `'agente'` con
   Bearer, `'pannello'` con cookie) e uno `storico` breve (ultime 50 voci). **Scrivere la cura
   non tocca la home**: non chiama il motore e non scrive la home compilata.
2. **Compilazione** (`POST /compile`, [`src/cura/compila.js`](../src/cura/compila.js)):
   l'atto esplicito e **sincrono** che legge i semi del profilo e la cura, traduce le
   operazioni in `gruppi` dichiarati, chiama `POST /scaffali` sul motore e **sovrascrive**
   la home corrente del profilo (un solo documento per profilo).
3. **Home corrente** (collezione `homecompilate`, [`src/cura/models/HomeCompilata.js`](../src/cura/models/HomeCompilata.js)):
   le **righe con i titoli già dentro**, cioè la home servita a Stremio. Esiste **un solo
   documento per profilo** (indice unico `{ owner: 1, profilo: 1 }`), sovrascritto a ogni
   `POST /compile`: **nessuno storico, nessun rollback** — le istantanee di profilo non
   esistono più (handoff v7). `ultimoTentativo: { il, durataMs, esito, errore }` dice se
   l'ultima compilazione è fallita senza buttare la home buona; `compilataIl: null` = nessuna
   home (mai compilata o svuotata).

### Fermo immagine

Una volta compilata, la home corrente è un **fermo immagine** (nessuna compilazione in
background, nessuno storico): guardare un film o aggiungere un
segnale dopo la compilazione **non cambia** la home servita a Stremio. Non c'è rotazione
giornaliera né decadimento delle impressioni sulla home compilata. L'agente sa se ci sono novità
guardando il campo `segnaliDopo` (un numero intero) in `GET /state`, e decide lui quando
richiamare `POST /compile`.

### I profili-persone e i tre tipi

Le vecchie cinque modalità con `MODI_ABILITATI` sono state rimosse (ticket 01–06). Ogni
account possiede **uno o più profili-persone** (crea/rinomina/cambia tipo/elimina/attiva in
[`src/profile/anagrafica.js`](../src/profile/anagrafica.js)):

- **Un account nuovo** nasce con un profilo «Generale» (`tipo: 'generale'`).
- **Un addon solo per account**: l'URL Stremio non cambia; il `activeProfileId` decide cosa
  serve Stremio.
- **Tre tipi** (`TIPI` in [`src/profile/tipo.js:24,42-46`](../src/profile/tipo.js#L24)):

| `tipo` | `medium` | `anime` | `kids` | `isolaSemi` | Note |
|---|---|---|---|---|---|
| `generale` | `null` | `'neutral'` | `false` | `false` | Serve film e serie insieme, inclusi gli anime. |
| `anime` | `null` | `'only'` | `false` | `false` | Restringe l'uscita agli anime; i semi restano tutta la storia. |
| `bambini` | `null` | `'neutral'` | `true` | `true` | Isola anche i **semi in ingresso** (sicurezza). |

- **Cambiare tipo** (`cambiaTipoProfilo`,
  [`src/profile/anagrafica.js:232-264`](../src/profile/anagrafica.js#L232-L264)) funziona
  anche sul profilo attivo (mantiene `activeProfileId`, aggiorna `manifestChanged` e
  `configVersion`) e **svuota la home corrente** del profilo (il documento `HomeCompilata`
  viene eliminato: quelle righe erano nate con altre leve); **la cura resta** (sono
  istruzioni, non righe) e il successivo `POST /compile` la ricostruisce col nuovo tipo. La
  risposta include `homeSvuotata: boolean`. Un `PATCH` idempotente con lo stesso tipo
  (`tipoPrima === tipoScelto`) non tocca la home (`homeSvuotata: false`).
- **Duplicare un profilo** (`POST /api/profilo/profili/:profileId/duplica`,
  [`src/api/profilo.js:181-197`](../src/api/profilo.js#L181-L197),
  [`src/profile/anagrafica.js:280-350`](../src/profile/anagrafica.js#L280-L350)) con body
  `{ nome, ereditaSemiDa?, tipo?, emoji? }`: crea un profilo nuovo (**non attivo**,
  `tipo: 'generale'` se omesso). Se `ereditaSemiDa` è indicato, copia i documenti
  `WatchHistory` del profilo sorgente (tutti i segnali salvati nel documento: `loved`,
  `liked`, `watched`, `negative`, `library`) tramite `cronologiaDi` / `scriviBatchCronologia`
  della libreria, senza modificare il sorgente. La **watchlist** `UserLibraryItem` è condivisa
  a livello di account e **non** viene duplicata (`semiDi` la legge automaticamente per i
  profili non-`bambini`, mentre per `bambini` resta isolata con `isolaSemi: true`). **Cura**,
  **home compilata** e `TasteProfile` **non** vengono copiati. Errori: nome mancante/duplicato
  (case-insensitive) o `tipo` invalido ⇒ `400 richiesta_non_valida`; `:profileId` o
  `ereditaSemiDa` inesistente o di altro account ⇒ `404 non_trovato`.
- **Eliminare un profilo** (`eliminaProfilo`,
  [`src/profile/anagrafica.js:359-400`](../src/profile/anagrafica.js#L359-L400)) rimuove
  anche `TasteProfile`, `WatchHistory`, `Cura` e `HomeCompilata` di quel profilo (l'ultimo
  profilo non si può eliminare).

### La regola «la cura modifica, non sostituisce»

Quello che l'agente non nomina resta com'era alla compilazione — comprese le righe generate
automaticamente dal motore. Una riga del motore non si cancella con `riga.togli`: viene
**spenta** (`stato: 'spenta'`). Le righe aggiunte dall'agente (`origine: 'agente'`), invece,
esistono solo finché la cura le dichiara con `riga.aggiungi` (o le riferisce per modifica):
poiché `PUT /cure` sostituisce l'elenco delle operazioni, per conservare una riga aggiunta
bisogna mantenerla nella lista (`GET /cure` la restituisce già con il suo `rowId`).

### Perché non ci sono orfani

Nel modello precedente senza home compilata bisognava inseguire i cluster che cambiavano a ogni
ricalcolo. Qui la home è un fermo immagine: ogni riga del motore porta il proprio
`catalog_id` stabile `yaca_<sha1(semi ordinati)[:10]>_<medium>` come `rowId` (derivato
dall'insieme ordinato dei semi, non dal seme forte; vedi §6); ogni riga dell'agente porta il
proprio `r_…`. Quando il set di semi di un cluster cambia fra compilazioni, la compilazione
riconcilia gli id (`migrazioniRighe` / `righeOrfane`, §4.8 e §6). Quando un profilo viene
eliminato, `eliminaProfilo` cancella esplicitamente `Cura` e `HomeCompilata` associate.

---

## 4. Riferimento delle rotte `/api/agent/v1`

Tutte le rotte tranne `POST /auth` richiedono `richiedeSessione` (`Authorization: Bearer …`
oppure cookie `yaca_session`).

- **Senza `profileId`** si opera sempre sul **profilo attivo** dell'account (non sul primo
  della lista). `profileId` si passa in query (`?profileId=…`) oppure, per `PUT /cure`,
  `POST /compile`, `POST /signals` e `POST /explain`, nel body JSON (su `/cure`, `/compile`,
  `/state`, `/seeds`, `/rows` la query ha precedenza sul body se entrambi sono
  presenti: [`src/api/agent/index.js:214-218`](../src/api/agent/index.js#L214-L218)).
- **Intestazione `versioni`**: le rotte di cura, compilazione, lettura e spiegazione
  restituiscono in testa `versioni: { artefatto, ricetta }` (i nomi veri del `/health` del
  grafo, letti dal documento della home corrente;
  [`src/cura/versioni.js`](../src/cura/versioni.js)). Finché non esiste almeno una home
  compilata in Mongo, `artefatto` e `ricetta` sono **`null`** (il percorso di lettura non
  chiama il motore). Nessun id di compilazione (`ist_…`) esiste più: le istantanee di
  profilo sono state rimosse (handoff v7):

  ```json
  { "artefatto": null, "ricetta": null }
  ```

  Fa eccezione `GET /neighbors`, che non dipende dalla home compilata e legge le versioni di
  `/health` da `graphClient` (cache in RAM, con recupero a richiesta se la cache è vuota).
  Le rotte `/auth`, `/auth/revoke` e `/signals` non includono `versioni`.

### 4.1 `POST /api/agent/v1/auth`

Verifica la chiave Stremio contro Stremio (`GetUser`), trova l'account YACA esistente e conia
un token revocabile. Non richiede autenticazione preventiva; è protetta dal rate limiter di
auth (20 richieste / 15 minuti).

**Corpo JSON**

| Campo | Tipo | Obbligatorio | Vincoli |
|---|---|---|---|
| `stremioAuthKey` | string | **Sì** | Non vuota, max `1024` caratteri (`CHIAVE_STREMIO_MAX`) |
| `label` | string \| null | No | Etichetta libera per riconoscere il token, max `80` caratteri (`ETICHETTA_MAX`) |

**Risposta `200`**

| Campo | Tipo | Significato |
|---|---|---|
| `token` | string | Token in chiaro (`base64url`, 32 byte casuali). **Visibile solo qui.** |
| `userId` | string | Id dell'account YACA proprietario |
| `profiles` | array | Elenco dei profili dell'account passati da `vistaProfilo` (`id` stringa, `tipo` normalizzato, `attivo` booleano vero solo per il profilo attivo) |
| `activeProfileId` | string | Id del profilo attualmente attivo |

```json
{
  "token": "k9F3...xQ",
  "userId": "usr_abc123",
  "profiles": [
    { "id": "p_gen1", "name": "Generale", "tipo": "generale", "attivo": true },
    { "id": "p_ani2", "name": "Anime", "tipo": "anime", "attivo": false }
  ],
  "activeProfileId": "p_gen1"
}
```

**Errori**: `400 richiesta_non_valida` (chiave assente/troppo lunga, `label` non valida),
`401 non_autenticato` (chiave rifiutata da Stremio o nessun account YACA associato),
`404 non_trovato` (`AGENT_API` spento), `429 non_disponibile` (rate limit),
`503 motore_giu` (Stremio irraggiungibile durante la verifica), `500 non_disponibile` (errore
interno in emissione).

---

### 4.2 `POST /api/agent/v1/auth/revoke`

Revoca (soft, `revokedAt = new Date()`) il token Bearer che ha autenticato la richiesta.
Protetta da rate limit auth (20 / 15 min) e `richiedeSessione`.

**Corpo / query**: nessuno.

**Risposta `200`**

```json
{ "success": true }
```

**Errori**: `401 non_autenticato` (nessun Bearer, token già revocato/invalido, oppure chiamata
eseguita con il solo cookie di sessione), `404 non_trovato` (`AGENT_API` spento),
`429 non_disponibile` (rate limit), `500 non_disponibile` (errore DB).

---

### 4.3 `GET /api/agent/v1/state`

Lo **stato compatto** del profilo: la prima chiamata che l'agente fa per orientarsi senza
scaricare cataloghi interi. Non chiama il motore.

**Query**: `profileId?` (string).

**Risposta `200`**: descritta campo per campo in **§5**.

**Errori**: `401 non_autenticato`, `404 non_trovato` (profilo inesistente o di altro account,
oppure `AGENT_API` spento), `500 non_disponibile`.

---

### 4.4 `GET /api/agent/v1/seeds`

I semi del profilo letti dalla porta della libreria (`src/library`), **uno per chiave canonica**
(`movie:<id>` / `tv:<id>`): un `tmdbId` che l'utente ha sia come film sia come serie dà **due**
voci distinte — `movie:1420` e `tv:1420` — con i propri `medium`, `chiave` e `titolo`
([`src/cura/semi.js:66-156`](../src/cura/semi.js#L66-L156), possibile perché l'indice di
`WatchHistory` è per `(owner, context, tmdbId, type)`, §4.11). In `raccoltaSemi` vengono
applicate le regole per profilo (`ProfileSeedRule`, §4.11): **prima gli `override`**, **poi gli
`ignorati`**, così un seme ignorato non compare in `semi`, non conta nei totali di `/state`,
non alimenta righe né viene inviato al motore. Ogni seme riporta `tipo` e `peso` del segnale
**più forte**, e `sorgente` è la provenienza di quello stesso segnale. I titoli (e, su
richiesta, i metadati Tier 1) sono risolti tramite l'indice esistente (`indice.getById`) con
cache in memoria (TTL 5 minuti, max 2000 chiavi, invalidata se cambia `indice.identita()`,
zero chiamate TMDB). Ordinati per forza del segnale (`PRECEDENZA_SEGNALE`), poi per `peso`
decrescente, poi per `at` decrescente ([`src/cura/letture.js:347-391`](../src/cura/letture.js#L347-L391)).

**Query**:
- `profileId?` (string);
- `dettagli=1` (o `arricchisci=semi`, opzionale): aggiunge a ogni seme `generi` (`string[]`),
  `anno` (`number | null`), `voto` (`number | null`, arrotondato a 1 decimale) e `anime` (`boolean`).

**Risposta `200`**

| Campo | Tipo | Significato |
|---|---|---|
| `versioni` | object | `{ artefatto, ricetta }` |
| `semi` | array | Elenco dei semi del profilo (esclusi quelli in `ignorati`) |
| `semi[].tmdbId` | number | Id TMDB del titolo |
| `semi[].medium` | string | `'movie'` \| `'series'`, dal tipo del documento di cronologia del segnale vincente (`WatchHistory.type` normalizzato via `toSeedMediaType`; documento senza `type` ⇒ `'movie'`) |
| `semi[].chiave` | string | Chiave canonica tipizzata `'movie:<id>'` \| `'tv:<id>'`, coerente con `medium` (`chiaveDaMedium`) |
| `semi[].titolo` | string \| null | Titolo dall'indice (o `null` se assente) |
| `semi[].tipo` | string | `loved` \| `liked` \| `watched` \| `library` (il più forte per quel titolo) |
| `semi[].sorgente` | string | `agent` \| `stremio` \| `manuale` (provenienza del segnale vincente) |
| `semi[].peso` | number | Peso del segnale nella libreria, arrotondato a 4 decimali: `loved` = `4`, `liked` = `3`, `library` = `1`, `watched` = `max(0.20, 0.5^(giorni/60))` dalla data del segnale (senza data ⇒ `0.20`). **Attenzione**: è un peso diverso dal campo `peso` di `/explain` (che è il peso del seme calcolato dal motore da `plays`/`eta`) |
| `semi[].at` | string \| null | Data ISO 8601 o `null` se assente |
| `semi[].generi` | string[] | Solo con `?dettagli=1` / `?arricchisci=semi`: nomi dei generi dall'indice locale |
| `semi[].anno` | number \| null | Solo con `?dettagli=1` / `?arricchisci=semi`: anno di uscita |
| `semi[].voto` | number \| null | Solo con `?dettagli=1` / `?arricchisci=semi`: `vote_average` arrotondato a 1 decimale |
| `semi[].anime` | boolean | Solo con `?dettagli=1` / `?arricchisci=semi`: `true` se marcato anime (o `original_language === 'ja'` + genere Animation) |
| `ignorati` | array | Semi esclusi per il profilo: `{ chiave, titolo, motivo, il }` |

```json
{
  "versioni": { "artefatto": "a1b2c3d4", "ricetta": "e5f60718" },
  "semi": [
    {
      "tmdbId": 1420,
      "medium": "series",
      "chiave": "tv:1420",
      "titolo": "New Girl",
      "tipo": "loved",
      "sorgente": "agent",
      "peso": 4,
      "at": "2026-12-20T18:30:00.000Z"
    }
  ],
  "ignorati": [
    {
      "chiave": "tv:12477",
      "titolo": "Fourth Reading",
      "motivo": "risolto sul medium sbagliato",
      "il": "2026-12-25T10:00:00.000Z"
    }
  ]
}
```

**Regola della provenienza** (`etichettaSorgente`,
[`src/library/signals.js:66-71`](../src/library/signals.js#L66-L71)): `'agent'` → `'agent'`,
`'stremio'` (o prefisso `'stremio'`) → `'stremio'`; qualunque altro valore (`'manual'`,
assente, `'trakt'` legacy) → `'manuale'`. Non si attribuisce mai a Stremio un fatto non suo.

**Errori**: `401 non_autenticato`, `404 non_trovato`, `500 non_disponibile`.

---

### 4.5 `GET /api/agent/v1/rows`

Tutte le righe visibili della home corrente **con i titoli dentro**, nell'ordine dichiarato
(escluse le righe nascoste con `riga.nascondi`, §6). Una riga con `stato: 'spenta'` (non
nascosta) **restituisce comunque `titoli` e `semiChiavi`** (e `semiDettagli`/`titoliDettagli`
con `?dettagli=1`). Senza home compilata risponde `righe: []` (nessun 404). Non chiama il
motore.

**Query**:
- `profileId?` (string);
- `dettagli=1` (o `arricchisci=semi`, opzionale): aggiunge `semiDettagli`, **`titoliTotale`**
  e **`titoliDettagli`** a ogni riga con i metadati Tier 1 dei suoi semi e dei titoli serviti,
  raccolti e letti in un'**unica chiamata** alla cache condivisa (`leggiMetaSemiBatch`,
  [`src/cura/letture.js:117-166`](../src/cura/letture.js#L117-L166), zero chiamate TMDB). Un
  titolo senza chiave valida produce una voce con campi `null`, `generi: []`, `anime: false` e
  `titolo` preso dal titolo stesso, senza far fallire la riga.

**Risposta `200`**

| Campo | Tipo | Significato |
|---|---|---|
| `versioni` | object | `{ artefatto, ricetta }` |
| `righe` | array | Righe in forma pubblica (`rigaPubblica`, [`src/cura/istantanea.js:640-660`](../src/cura/istantanea.js#L640-L660)) |
| `righe[].rowId` | string | Id stabile della riga: `yaca_<sha1(semi ordinati)[:10]>_<medium>` per righe del motore (vedi §6; vecchi id numerici compatibili in lettura), `r_…` per righe dell'agente |
| `righe[].catalog_id` | string \| null | Identificativo catalogo dichiarato al motore / Stremio |
| `righe[].nome` | string | Nome visualizzato della riga |
| `righe[].ordine` | number | Posizione 1-based |
| `righe[].origine` | string | `'motore'` \| `'agente'` |
| `righe[].stato` | string | `'accesa'` \| `'spenta'` |
| `righe[].medium` | string | `'movie'` \| `'series'` |
| `righe[].anteprimabile` | boolean | `true` se la riga ha titoli con cui costruire l'anteprima (`Array.isArray(titoli) && titoli.length > 0`), `false` altrimenti |
| `righe[].nascosta` | boolean | Presente solo con `?nascoste=1` (o `includiNascoste=1`): la riga è nascosta con `riga.nascondi` (handoff v8 §5). Senza il parametro le righe nascoste sono escluse |
| `righe[].semi` | number[] | `tmdbId` dei semi della riga |
| `righe[].semiChiavi` | string[] | Chiavi canoniche `'movie:<id>'` \| `'tv:<id>'`, sempre presenti e allineate per lunghezza e ordine a `semi` (per home vecchie prive del campo o con lunghezza diversa, ripiego dichiarato `chiaveDaMedium(riga.medium, id)`). Esposto anche in `POST /compile` |
| `righe[].semiDettagli` | array | Solo con `?dettagli=1` / `?arricchisci=semi`: `[{ chiave, tmdbId, medium, titolo, generi, anno, voto, anime }]` |
| `righe[].titoli` | array | Oggetti titolo così come restituiti dal motore (`{ key, tmdbId, medium, punteggio, anime }`; **non** contiene `titolo`) |
| `righe[].titoliTotale` | number | Solo con `?dettagli=1` / `?arricchisci=semi`: numero totale di titoli nella riga della home corrente |
| `righe[].titoliDettagli` | array | Solo con `?dettagli=1` / `?arricchisci=semi`: `[{ chiave, tmdbId, medium, titolo, anno, generi, voto, anime }]` per i titoli serviti dalla riga (chiave ricavata con `chiaveTitolo`, [`src/cura/istantanea.js:502-520`](../src/cura/istantanea.js#L502-L520)) |
| `righe[].metriche` | object | `{ titoli, giaVisti, duplicatiConRighePrecedenti, punteggioMin, punteggioMax }` (per home vecchie prive del campo, ricalcolate con ripiego `giaVisti: 0`) |

```json
{
  "versioni": { "artefatto": "a1b2c3d4", "ricetta": "e5f60718" },
  "righe": [
    {
      "rowId": "r_7",
      "catalog_id": "yaca_r_7_movie",
      "nome": "Serata con amici",
      "ordine": 1,
      "origine": "agente",
      "stato": "accesa",
      "medium": "movie",
      "semi": [1420, 603],
      "semiChiavi": ["tv:1420", "movie:603"],
      "titoli": [
        { "key": "movie:863", "tmdbId": 863, "medium": "movie", "punteggio": 0.019593, "anime": false }
      ]
    }
  ]
}
```

**Errori**: `401 non_autenticato`, `404 non_trovato`, `500 non_disponibile`.

---

### 4.5b `POST /api/agent/v1/semi/dettagli`

Lookup batch dei metadati Tier 1 (generi, anno, voto, anime, titolo) dall'indice locale per
chiavi canoniche `movie:<id>` / `tv:<id>`. Usa la stessa cache in memoria di `/seeds` e `/rows`
(`leggiMetaSemiBatch`, [`src/cura/letture.js:117-166`](../src/cura/letture.js#L117-L166)):
TTL **5 minuti**, max **2000** chiavi, invalidata automaticamente al cambio di
`indice.identita()`. **Zero chiamate TMDB.**

**Corpo JSON**

| Campo | Tipo | Obbligatorio | Vincoli |
|---|---|---|---|
| `chiavi` | string[] | **Sì** | Array di chiavi canoniche `movie:<id>` \| `tv:<id>`, max **`100`** (`BATCH_DETTAGLI_MAX`, [`src/cura/letture.js:23`](../src/cura/letture.js#L23)) |

**Risposta `200`**

```json
{
  "dettagli": [
    {
      "chiave": "movie:603",
      "tmdbId": 603,
      "medium": "movie",
      "titolo": "Matrix",
      "generi": ["Azione", "Fantascienza"],
      "anno": 1999,
      "voto": 8.2,
      "anime": false,
      "trovato": true
    }
  ]
}
```

**Errori**: `400 richiesta_non_valida` (`chiavi` non array, più di 100 elementi, chiave non
canonica), `401 non_autenticato`, `500 non_disponibile`.

---

### 4.6 `GET /api/agent/v1/cure`

Legge la cura salvata del profilo. Senza cura salvata risponde `versione: 0`, `migrazione: null`,
`ultimaScrittura: null`, `operazioni: []`, `aggiornataIl: null` (non un 404). In lettura gli
array vuoti (`aggiungi: []` / `togli: []`) su `riga.semiMotore` vengono omessi
(`compattaOperazioniInLettura`, [`src/cura/operazioni.js:383-391`](../src/cura/operazioni.js#L383-L391)).

**Query**: `profileId?` (string).

**Risposta `200`**

| Campo | Tipo | Significato |
|---|---|---|
| `versioni` | object | `{ artefatto, ricetta }` |
| `profileId` | string | Id del profilo risolto |
| `versione` | number | Versione corrente delle **scritture utente** (`0` se mai salvata; non incrementata dalle migrazioni automatiche) |
| `migrazione` | object \| null | Ultima riconciliazione automatica degli id motore: `{ il, da, a }` (`revisioneMigrazione` da/a) o `null` |
| `ultimaScrittura` | object \| null | Ultima scrittura utente: `{ origine, il }` (`origine`: `'agente'` con Bearer, `'pannello'` con cookie) o `null` |
| `operazioni` | array | Elenco delle operazioni normalizzate (con `rowId` generati dove mancava e array vuoti omessi su `riga.semiMotore`) |
| `aggiornataIl` | string \| null | Data ISO 8601 dell'ultima scrittura o migrazione |

```json
{
  "versioni": { "artefatto": "a1b2c3d4", "ricetta": "e5f60718" },
  "profileId": "p_gen1",
  "versione": 2,
  "migrazione": { "il": "2026-12-25T10:15:00.000Z", "da": 0, "a": 1 },
  "ultimaScrittura": { "origine": "agente", "il": "2026-12-25T10:10:00.000Z" },
  "operazioni": [
    { "op": "riga.aggiungi", "rowId": "r_Ab12Cd34Ef", "nome": "Serata con amici", "semi": [603, 1399] }
  ],
  "aggiornataIl": "2026-12-25T10:15:00.000Z"
}
```

**Errori**: `401 non_autenticato`, `404 non_trovato`, `500 non_disponibile`.

---

### 4.6b `GET /api/agent/v1/cure/storico`

Restituisce lo storico breve delle scritture utente e delle migrazioni automatiche della cura,
dalla più recente alla più vecchia (conservato nel documento `Cura`, max **50** voci,
[`src/cura/cura.js:336-367`](../src/cura/cura.js#L336-L367)).

**Query**: `profileId?` (string), `limit?` (intero positivo, default `20`, cappato a `50`).

**Risposta `200`**

```json
{
  "versioni": { "artefatto": "a1b2c3d4", "ricetta": "e5f60718" },
  "profileId": "p_gen1",
  "versione": 2,
  "storico": [
    {
      "versione": 2,
      "revisioneMigrazione": 1,
      "origine": "migrazione",
      "il": "2026-12-25T10:15:00.000Z",
      "soloId": true,
      "operazioniCambiate": 1
    },
    {
      "versione": 2,
      "origine": "agente",
      "il": "2026-12-25T10:10:00.000Z",
      "soloId": false,
      "operazioniCambiate": 2
    }
  ]
}
```

**Errori**: `400 richiesta_non_valida` (`limit` non intero o `< 1`), `401 non_autenticato`,
`404 non_trovato`, `500 non_disponibile`.

---

### 4.7 `PUT /api/agent/v1/cure`

Sostituisce le istruzioni della cura, valida struttura, semi sull'indice, risoluzione e
limiti, e incrementa `versione` di 1. **Non chiama il motore e non tocca la home.**
`expectedVersion` viene controllata **prima** della validazione semantica
([`src/cura/cura.js:385-396`](../src/cura/cura.js#L385-L396)), così un conflitto restituisce
sempre `409 conflitto_versione` invece di un `400` ingannevole.

**Query / corpo JSON**

| Campo | Tipo | Obbligatorio | Vincoli |
|---|---|---|---|
| `operazioni` | array | **Sì** | Lista chiusa (§6), max **`60`** operazioni (alzato da 30) |
| `expectedVersion` | integer | No | Se presente, intero `>= 0` (solo scritture utente; non toccato dalle migrazioni automatiche); se diverso dalla versione corrente ⇒ `409 conflitto_versione` |
| `profileId` | string | No | In query o body; senza, profilo attivo |

**Risposta `200`**: stessa forma di `GET /cure`, con la nuova `versione`, le `operazioni`
normalizzate **nella forma inviata** (i numeri restano numeri, le chiavi tipizzate `"tv:1420"` /
`"movie:603"` restano stringhe) e il nuovo `aggiornataIl` / `ultimaScrittura`.

I campi che nominano un seme (`riga.aggiungi.semi`, `riga.semi.aggiungi/togli`,
`riga.separa.semi`, `riga.sposta.seme`) accettano sia numeri `tmdbId` sia chiavi tipizzate
`movie:<id>` \| `tv:<id>` (minuscolo, cifre). Le regole complete di precedenza, ambiguità,
duplicato canonico e `idSepara` v2 sono in **§6**.

```json
{
  "versioni": { "artefatto": "a1b2c3d4", "ricetta": "e5f60718" },
  "profileId": "p_gen1",
  "versione": 3,
  "migrazione": null,
  "ultimaScrittura": { "origine": "agente", "il": "2026-12-23T15:12:45.000Z" },
  "operazioni": [
    { "op": "riga.rinomina", "rowId": "r_Ab12Cd34Ef", "nome": "Sci-fi del venerdì" },
    { "op": "riga.aggiungi", "rowId": "r_Ab12Cd34Ef", "nome": "Sci-fi del venerdì", "semi": ["tv:1420", "movie:603"] }
  ],
  "aggiornataIl": "2026-12-23T15:12:45.000Z"
}
```

**Errori**: `400 richiesta_non_valida` (operazione/campo sconosciuto, chiave seme malformata,
seme numerico ambiguo tra `movie:<id>` e `tv:<id>`, seme tipizzato inesistente nel medium
dichiarato, seme inesistente nell'indice, duplicato canonico, riga inesistente o `rowId` del
motore scomparso dalla home corrente, limite sforato, `expectedVersion` non intero o negativo,
`cura.svuota` non esclusiva), `401 non_autenticato`, `404 non_trovato`,
`409 conflitto_versione` (`expectedVersion` stantia o scrittura concorrente; il corpo `error`
include i campi diagnostici `versioneAttuale`, `origine`, `aggiornataIl`, `soloId`,
`operazioniCambiate`), `500 non_disponibile` (indice non disponibile o errore interno).

---

### 4.7b `PATCH /api/agent/v1/cure`

Applica un **delta atomico** alla cura corrente senza dover ricostruire l'intera lista di
operazioni ([`src/cura/cura.js:414-456`](../src/cura/cura.js#L414-L456),
[`src/api/agent/index.js:243-252`](../src/api/agent/index.js#L243-L252)). `PUT /cure` resta
invariato (sostitutivo).

**Corpo JSON**

| Campo | Tipo | Obbligatorio | Significato |
|---|---|---|---|
| `expectedVersion` | integer | No | Controllata prima della validazione (`409 conflitto_versione` diagnostico se diversa) |
| `rimuovi` | array | No | Lista di `{ op, rowId }` (o `{ op: "riga.ordina" }`), rimozione idempotente |
| `aggiorna` | array | No | Lista di operazioni: sostituisce la corrispondente (per `op`+`rowId`, `riga.ordina`, `riga.sposta` o `riga.unisci`) oppure la accoda |
| `aggiungi` | array | No | Lista di operazioni accodate |
| `ordina` | string[] | No | Sostituisce o aggiunge `{ op: "riga.ordina", ids: ordina }` |
| `profileId` | string | No | In query o body; senza, profilo attivo |

**Ordine di applicazione**: `rimuovi` → `aggiorna` → `aggiungi` → `ordina`; poi la lista
risultante viene validata (struttura + risoluzione, inclusi i limiti: max `60` operazioni) e
salvata atomicamente con `versione` +1 (stessa risposta `200` di `GET/PUT /cure`).
`riga.aggiungi` + `riga.unisci` nella stessa richiesta funzionano perché il primo passaggio
di `risolviCura` crea le righe aggiunte prima di valutare le macro.

**Errori**: stessi codici di `PUT /cure`.

---

### 4.8 `POST /api/agent/v1/compile`

Compila in modo **sincrono** la cura corrente del profilo chiamando `POST /scaffali` sul
motore e **sovrascrivendo la home corrente** (un solo documento per profilo). Nessuna
istantanea né storico: la risposta non ha `id` né `creataIl` (handoff v7). Il dettaglio del
ciclo di vita è in **§7**.

**Query / corpo JSON**

| Campo | Tipo | Obbligatorio | Vincoli |
|---|---|---|---|
| `profileId` | string | No | In query o body; senza, profilo attivo |
| `opzioni` | object | No | Oggetto con chiavi ammesse: `{ dedupRighe?: boolean }` (default `false`). Con `dedupRighe: true`, un titolo compare **una sola volta** nella riga più prioritaria (ordine finale); le righe svuotate sono omesse e `ordine` è rinumerato `1..k`. Chiavi sconosciute o tipi errati ⇒ `400 richiesta_non_valida` ([`src/cura/compila.js:164-180`](../src/cura/compila.js#L164-L180)) |

**Risposta `200`**

| Campo | Tipo | Significato |
|---|---|---|
| `versioni` | object | `{ artefatto, ricetta }` |
| `durataMs` | number | Durata totale della compilazione in ms |
| `duplicatiRimossi` | number | Totale titoli rimossi per deduplica (`0` se `dedupRighe` è `false` o assente) |
| `righe` | array | Righe pubbliche visibili (stessa forma di `GET /rows`, inclusa `metriche`; escluse quelle nascoste con `riga.nascondi`) |
| `righeMotore` | object | Diff delle righe motore rispetto alla home corrente precedente: `{ aggiunte, rimosse, riattivate, spente, nascoste }`, ciascuno array di `{ rowId, nome, motivo? }`. Una riga nascosta con `riga.nascondi` è dichiarata in `nascoste` (mai in `aggiunte`/`riattivate`) |
| `righeCambiate` | array | Presente solo se almeno un cluster motore è stato riconciliato: `{ rowId, oldRowId, nome, azione: "rigenerata", motivo }` |
| `migrazioniRighe` | object | Presente solo se almeno un `rowId` del motore è stato riconciliato (`{ [idVecchio]: idNuovo }`). La cura salvata viene riscritta con i nuovi id **senza incrementare `versione`** (incrementa `revisioneMigrazione`, aggiorna `migrazione: { il, da, a }` e accoda una voce in `storico` con `origine: 'migrazione'` e `soloId: true`). Persistita nella home corrente |
| `righeMotoreNonRispettate` | array | Presente solo se un'op cita una riga motore scomparsa senza riconciliazione: `[{ rowId, nome, statoRichiesto, esito }]` (`esito: 'scomparsa_non_riconciliata'`). `riga.togli` su riga motore scomparsa è idempotente e non viene segnalata |
| `righeOrfane` | string[] | Presente solo se la cura cita id non presenti e non riconciliati nelle righe compilate. Esclude le righe dell'agente (`r_...`) rimosse esplicitamente con `riga.togli` e `riga.togli` su righe motore già scomparse |

```json
{
  "versioni": { "artefatto": "a1b2c3d4", "ricetta": "e5f60718" },
  "durataMs": 3840,
  "duplicatiRimossi": 0,
  "righe": [
    {
      "rowId": "r_Ab12Cd34Ef",
      "catalog_id": "yaca_r_Ab12Cd34Ef_movie",
      "nome": "Sci-fi del venerdì",
      "ordine": 1,
      "origine": "agente",
      "stato": "accesa",
      "medium": "movie",
      "semi": [603, 1399],
      "semiChiavi": ["movie:603", "tv:1399"],
      "titoli": [ { "key": "movie:62", "tmdbId": 62, "medium": "movie", "punteggio": 0.024118, "anime": false } ],
      "metriche": { "titoli": 1, "giaVisti": 0, "duplicatiConRighePrecedenti": 0, "punteggioMin": 0.024118, "punteggioMax": 0.024118 }
    }
  ]
}
```

**Errori**: `400 richiesta_non_valida` (cura non risolvibile o seme fuori indice),
`401 non_autenticato`, `404 non_trovato`, `409 compilazione_in_corso` (altra compilazione già
in corso per quel profilo), `503 motore_giu` (timeout oltre `20000` ms,
connessione rifiutata o 5xx del motore), `500 non_disponibile` (motore risponde senza
`scaffali`, indice non disponibile o errore salvataggio).

---

### 4.9–4.10 (rimosse) — istantanee di profilo

Le rotte `GET /api/agent/v1/istantanee` e `POST /api/agent/v1/istantanee/:id/attiva` **non
esistono più** (handoff v7): rispondono `404`. La home del profilo è una sola, quella scritta
da `POST /compile`; non c'è storico né rollback.

---

### 4.11 `POST /api/agent/v1/signals` e `DELETE /api/agent/v1/signals`

Permettono all'agente di scrivere e disfare **fatti** nella cronologia (`WatchHistory`) tramite
la porta della libreria ([`src/library/signals.js`](../src/library/signals.js)).

**Regole di convivenza con Stremio**:
- Ogni segnale scritto qui porta sempre `source: 'agent'`.
- **Scala unica di precedenza** (`PRECEDENZA_SEGNALE`,
  [`src/library/signals.js:37-43`](../src/library/signals.js#L37-L43)):
  `loved (4) > liked (3) > watched (2) > library (1) > negative (0)`.
- Dentro la stessa sorgente vince il segnale più forte (l'agente non può abbassare il proprio
  segnale più forte; riscrivere lo stesso aggiorna solo `at` se presente).
- **Una sorgente non tocca l'altra**: una sync Stremio successiva lascia intatti i segnali
  dell'agente, e viceversa.
- Senza `at`, il segnale resta **senza data** (`at: null`): nessuna età inventata.
- Il medium (`movie` \| `tv`) si può dichiarare esplicitamente tramite chiave tipizzata in
  `tmdbId` (`"tv:1420"` / `"movie:603"`, minuscolo) oppure tramite il campo `medium`
  (`"movie"` \| `"series"` \| `"tv"`). Se dichiarato, è **autoritativo**: la verifica
  sull'indice riguarda solo quel medium (`400 richiesta_non_valida` se assente, nessun ripiego
  sull'altro); se sia chiave tipizzata sia `medium` sono presenti e discordano ⇒ `400`.
- **Segnali ambigui (`400`)**: se `tmdbId` è un numero nudo (o stringa di sole cifre) **senza**
  `medium` esplicito e l'id esiste **sia** come film sia come serie nell'indice (es. `1420`),
  sia `POST /signals` sia `DELETE /signals` rispondono `400 richiesta_non_valida` con
  messaggio: `«id ambiguo: 1420 esiste sia come film sia come serie; usa tv:1420 o movie:1420 (o il campo medium).»`
  ([`src/library/signals.js:200-238`](../src/library/signals.js#L200-L238)). Un id non ambiguo
  continua a funzionare come prima.
- **Unicità `WatchHistory` per medium**: l'indice unico della collezione è
  `{ owner: 1, context: 1, tmdbId: 1, type: 1 }`
  ([`src/library/models/WatchHistory.js:29`](../src/library/models/WatchHistory.js#L29)),
  quindi `movie:1420` e `tv:1420` convivono come due documenti distinti nello stesso profilo.
  La libreria espone `chiaveCronologia(type, tmdbId)`
  ([`src/library/reader.js:374-377`](../src/library/reader.js#L374-L377)); migrazione già applicata (script rimosso dal repo). In `DELETE /signals` la rimozione agisce solo
  sulla coppia `(tmdbId, type)`.
- `library` non è ammesso: un'aggiunta in watchlist è un fatto di libreria, non un segnale.

#### `POST /api/agent/v1/signals`

**Corpo JSON**

| Campo | Tipo | Obbligatorio | Vincoli |
|---|---|---|---|
| `profileId` | string | No | Senza, profilo attivo |
| `tmdbId` | integer \| string | **Sì** | Intero positivo (`1420`), stringa numerica o chiave tipizzata `"movie:<id>"` \| `"tv:<id>"` (minuscolo) |
| `medium` | string | No | `"movie"` \| `"series"` \| `"tv"`; autoritativo se presente (deve concordare con l'eventuale prefisso di `tmdbId`) |
| `tipo` | string | **Sì** | `loved` \| `liked` \| `negative` \| `watched` |
| `at` | string (ISO 8601) \| Date | No | Se omesso/null/vuoto resta `null` |

**Risposta `200`**

```json
{
  "profileId": "p_gen1",
  "tmdbId": 603,
  "tipo": "loved",
  "source": "agent",
  "at": "2026-12-20T18:30:00.000Z"
}
```

#### `DELETE /api/agent/v1/signals`

Rimuove **solo** il segnale con `source: 'agent'` e `type: tipo`. Se il documento era stato
creato dall'agente e non resta nessun altro segnale, viene eliminato l'intero documento (così
il titolo non risorge come `watched`). Un documento preesistente di Stremio resta intatto.

**Query**

| Campo | Tipo | Obbligatorio | Vincoli |
|---|---|---|---|
| `tmdbId` | integer \| string | **Sì** | Intero positivo o chiave tipizzata `"movie:<id>"` \| `"tv:<id>"` |
| `medium` | string | No | `"movie"` \| `"series"` \| `"tv"`; se dichiarato e diverso da `doc.type`, non cancella il segnale |
| `tipo` | string | **Sì** | `loved` \| `liked` \| `negative` \| `watched` |
| `profileId` | string | No | Senza, profilo attivo |

**Risposta `200`**

```json
{
  "profileId": "p_gen1",
  "tmdbId": 603,
  "tipo": "loved",
  "rimosso": true
}
```

**Errori (`POST` e `DELETE`)**: `400 richiesta_non_valida` (`tmdbId`, `tipo` o `at` non
validi), `401 non_autenticato`, `404 non_trovato` (profilo inesistente o di altro account),
`500 non_disponibile` (cronologia non disponibile).

#### Semi ignorati e override di medium (`ProfileSeedRule`)

Per neutralizzare o correggere un item Stremio risolto sul medium sbagliato (es. `tv:12477`
*Fourth Reading* al posto di `movie:12477` *La tomba delle lucciole*) senza mutare la
cronologia raw `WatchHistory`, esiste il modello per profilo
[`src/library/models/ProfileSeedRule.js`](../src/library/models/ProfileSeedRule.js)
(indice unico `{ owner, context, kind, chiave }`, `kind: 'ignora' | 'override'`).

| Rotta | Input | Comportamento / Risposta |
|---|---|---|
| `POST /api/agent/v1/signals/ignora` | Body `{ chiave, motivo?, profileId? }` | Marca la chiave canonica (`movie:<id>`/`tv:<id>`) come ignorata (`upsert`). Risposta: `{ profileId, chiave, motivo, il }` |
| `DELETE /api/agent/v1/signals/ignora` | Query `?chiave=&profileId=` | Rimuove l'esclusione (reversibile). Risposta: `{ profileId, chiave, rimosso }` |
| `POST /api/agent/v1/signals/override` | Body `{ da, a, motivo?, profileId? }` oppure `{ chiave, medium, motivo?, profileId? }` | Corregge la risoluzione di un seme senza perdere il fatto raw (verifica la destinazione sull'indice se disponibile). Risposta: `{ profileId, da, a, motivo, il }` |

- `raccoltaSemi` ([`src/cura/semi.js:126-153`](../src/cura/semi.js#L126-L153)) applica
  **prima gli `override`**, **poi esclude gli `ignorati`**.
- Un seme ignorato non compare in `semi` di `GET /seeds`, non conta nei totali di `GET /state`,
  non alimenta righe né viene inviato al motore (`POST /compile`), ed è elencato in `ignorati`
  di `GET /seeds` e `GET /state` (`[{ chiave, titolo, motivo, il }]`).
- Rotte montate in [`src/api/agent/index.js:431-433`](../src/api/agent/index.js#L431-L433);
  funzioni di dominio in [`src/library/signals.js:396-512`](../src/library/signals.js#L396-L512).

---

### 4.12 `POST /api/agent/v1/explain`

Risponde alla domanda «perché questo titolo è in questa riga?» chiamando
`POST /spiegazione` del motore (§11.2). Restituisce i contributi per seme **prima delle
modulazioni di riga** (rarità, qualità, gate del profilo): nessun canale/sidecar.

**Corpo JSON**

| Campo | Tipo | Obbligatorio | Vincoli |
|---|---|---|---|
| `profileId` | string | No | Senza, profilo attivo |
| `candidato` | object \| integer | **Sì*** | `{ tmdbId, medium? }` oppure `tmdbId` intero (in alternativa campi top-level `tmdbId` e `medium?`) |
| `rowId` | string | Condizionale | Se presente, i semi sono quelli di quella riga della home corrente |
| `semi` | array di integer | Condizionale | Usato se manca `rowId`; lista non vuota di `tmdbId`. Senza né `rowId` né `semi` ⇒ `400` |

Medium e titoli sia dei semi sia del candidato sono risolti dall'indice esistente
(`indice.getById`): se un seme non esiste nell'indice ⇒ `400 richiesta_non_valida`.
`tv` viene normalizzato in `series`.

**Risposta `200`**

| Campo | Tipo | Significato |
|---|---|---|
| `versioni` | object | `{ artefatto, ricetta }` |
| `punteggio` | number | Somma dei `contributo` |
| `contributi` | array | Ordinato per `contributo` decrescente |
| `contributi[].tmdbId` | number | Id TMDB del seme |
| `contributi[].titolo` | string \| null | Titolo dall'indice |
| `contributi[].peso` | number | Peso assegnato dal motore (`pesi_semi`, da `plays`/`eta`; diverso dal `peso` dei segnali in `/seeds`) |
| `contributi[].attivazione` | number | PPR del seme **da solo** sul candidato (somma 1) |
| `contributi[].contributo` | number | `(peso / Σ pesi) * attivazione` |

```json
{
  "versioni": { "artefatto": "a1b2c3d4", "ricetta": "e5f60718" },
  "punteggio": 0.01842,
  "contributi": [
    { "tmdbId": 603, "titolo": "Matrix", "peso": 1.0, "attivazione": 0.0312, "contributo": 0.0156 },
    { "tmdbId": 1399, "titolo": "Il Trono di Spade", "peso": 1.0, "attivazione": 0.00564, "contributo": 0.00282 }
  ]
}
```

**Errori**: `400 richiesta_non_valida` (`candidato` mancante/invalido, `medium` invalido,
né `rowId` né `semi`, `semi` vuoto, seme non intero o fuori indice, riga senza semi, oppure
400 dal motore), `401 non_autenticato`, `404 non_trovato` (profilo, nessuna home compilata
o `rowId` inesistente), `500 non_disponibile` (indice non disponibile), `503 motore_giu`
(motore irraggiungibile/timeout/5xx).

---

### 4.13 `GET /api/agent/v1/neighbors`

Risponde a «chi somiglia a questo titolo?» passando direttamente su `POST /vicini` del
motore (lettura diretta della matrice precalcolata `vicini-top100.npz`).

**Query**

| Campo | Tipo | Obbligatorio | Vincoli |
|---|---|---|---|
| `tmdbId` | integer | **Sì** | Intero positivo |
| `k` | integer | No | Default `20`; intero tra `1` e **`100`** (`NEIGHBORS_K_MAX`, [`src/api/agent/index.js:446`](../src/api/agent/index.js#L446)) |
| `medium` | string | No | `movie` \| `series` \| `tv` (normalizzato a `series`). Se assente, viene risolto dall'indice (titolo sconosciuto ⇒ `400`) |
| `profileId` | string | No | Verificato come appartenente all'account |

**Risposta `200`**

| Campo | Tipo | Significato |
|---|---|---|
| `versioni` | object | `{ artefatto, ricetta }` — **le stesse versioni di `/health`** viste in `/state` (lette dalla cache di `graphClient`, con recupero a richiesta se vuota), **non** quelle dell'artefatto vicini (`POST /vicini` espone hash diversi a 16 hex) |
| `titoli` | array | Vicini ordinati come restituiti dal motore |
| `titoli[].tmdbId` | number | Id TMDB del vicino |
| `titoli[].titolo` | string \| null | Titolo dall'indice |
| `titoli[].medium` | string | `'movie'` \| `'series'` |
| `titoli[].punteggio` | number | Punteggio di affinità dalla matrice |

```json
{
  "versioni": { "artefatto": "a1b2c3d4", "ricetta": "e5f60718" },
  "titoli": [
    { "tmdbId": 604, "titolo": "Matrix Reloaded", "medium": "movie", "punteggio": 0.8742 },
    { "tmdbId": 27205, "titolo": "Inception", "medium": "movie", "punteggio": 0.5123 }
  ]
}
```

**Errori**: `400 richiesta_non_valida` (`tmdbId` mancante/invalido, `k` fuori `[1, 100]` o
non intero, `medium` non valido, titolo sconosciuto senza `medium`, o 400 dal motore),
`401 non_autenticato`, `404 non_trovato` (profilo inesistente/di altro account),
`500 non_disponibile` (indice non disponibile per risolvere `medium`), `503 motore_giu`.

---

### 4.14 Cataloghi manuali (`/api/agent/v1/cataloghi-manuali`)

API per creare e gestire **cataloghi manuali** («creazioni» di Esplora con lista di titoli
scelta a mano), **indipendenti dalla cura** e dal motore
([`src/profile/cataloghiManuali.js`](../src/profile/cataloghiManuali.js),
[`src/api/agent/index.js:756-790`](../src/api/agent/index.js#L756-L790)).

**Contratto sugli id (vincolante)**: TMDB condivide gli id numerici fra film e serie
(`1420` = *Breakfast on Pluto* film / *New Girl* serie). Ogni elemento di `titoli` deve
essere una chiave tipizzata canonica **`"movie:<id>"`** / **`"tv:<id>"`** oppure un oggetto
`{ tmdbId, medium }` (o `{ key, ... }`, dove `key` comanda sempre). **I numeri nudi sono
sempre rifiutati (`400`)**.

| Rotta | Body / Query | Risposta |
|---|---|---|
| `GET /api/agent/v1/cataloghi-manuali` | `?profileId=` | `200 { profileId, cataloghi: [{ id, nome, tipo, titoli, attivo }] }` |
| `POST /api/agent/v1/cataloghi-manuali` | `{ profileId?, nome, tipo: "movie"\|"series"\|"anime"\|"bambini", titoli: ["movie:603", "tv:1420", …] }` | `201 { id, nome, tipo, titoli, attivo }` (`id` = `creazione_<nanoid(10)>`) |
| `PATCH /api/agent/v1/cataloghi-manuali/:id` | `{ profileId?, nome?, tipo?, titoli? }` (almeno un campo) | `200 { id, nome, tipo, titoli, attivo }` |
| `DELETE /api/agent/v1/cataloghi-manuali/:id` | `?profileId=` | `200 { id, eliminato: true, rimossoDaProfili }` (rimuove e disattiva da tutti i profili) |

- **Validazioni**: `titoli` non vuoto, max **`200`** (`MAX_TITOLI_MANUALI`), `nome` non vuoto
  max **`80`** caratteri (`MAX_NOME_MANUALE`), nessun duplicato canonico, ogni chiave deve
  esistere nell'indice per il medium dichiarato (altrimenti `400 richiesta_non_valida` con il
  nome della chiave).
- **Esplora, manifest e anteprima**: la creazione vive in `AddonConfig.customCatalogs` con
  `source: 'manuale'`, compare in Esplora nel gruppo `creazioni`, si attiva con
  `/api/profilo/cataloghi/attiva`, e Stremio la serve nell'**ordine dato** senza passare dal
  motore ([`src/stremio/CatalogRouter.js:22-61`](../src/stremio/CatalogRouter.js#L22-L61)).
  Con `POST /api/configurazione/anteprima` e l'`id` del catalogo vengono restituite le card
  dei titoli scelti. Non entra mai in `GET /rows` né nella home compilata.

```bash
curl -sS -X POST http://localhost:7860/api/agent/v1/cataloghi-manuali \
  -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{
    "nome": "Preferiti misti",
    "tipo": "movie",
    "titoli": ["movie:603", "tv:1420"]
  }'
```

---

### 4.15 Ricerca titoli (`GET /api/ricerca?tipo=titolo`)

Rotta di dominio protetta da `richiedeSessione` (cookie o Bearer,
[`src/api/ricerca.js:20-66`](../src/api/ricerca.js#L20-L66)) che passa dalla porta
[`src/ricerca/door.js`](../src/ricerca/door.js):

- **Film e serie insieme**: `tipo=titolo` interroga in parallelo l'indice locale **sia** `movie`
  **sia** `series` ([`src/ricerca/registry.js:166-195`](../src/ricerca/registry.js#L166-L195))
  e TMDB (`/search/multi`, oppure `/search/movie` / `/search/tv` se si passa `medium`).
- **Filtro opzionale `medium`**: `medium=movie|series` filtra lato YACA; valori diversi
  restituiscono `400 richiesta_non_valida`.
- **Forma unica garantita** (`normalizzaRisultatoTitolo`,
  [`src/ricerca/door.js:101-137`](../src/ricerca/door.js#L101-L137)):
  `{ id: "tmdb:<id>", tmdbId: <int>, type: "movie"|"series", name, releaseInfo?, poster?, vote_average? }`.
  Mai id numerici nudi né oggetti privi di `type`; i risultati `person` di `/search/multi`
  vengono scartati. La fusione (`fondiEOrdinaTitoli`,
  [`src/ricerca/door.js:154-200`](../src/ricerca/door.js#L154-L200)) deduplica per
  `${type}:${tmdbId}` (preservando film e serie omonimi con lo stesso id) e antepone match
  esatti e di prefisso.
- **Prestazioni**: fonti locali e TMDB eseguiti in parallelo, timeout TMDB dedicato di
  **4 s** (`TMDB_TITLE_SEARCH_TIMEOUT_MS`, [`src/ricerca/door.js:41`](../src/ricerca/door.js#L41)),
  cache `ricerca_titolo` (L1 5 min + Redis 10 min) con singleflight
  ([`src/ricerca/door.js:33-37`](../src/ricerca/door.js#L33-L37)).

---

### 4.16 Libreria normalizzata, override e rimozione (`/api/profilo/libreria`)

Tutte le rotte sotto `/api/profilo/libreria` passano da `richiedeSessione` (accettano sia la
sessione cookie del pannello sia il Bearer dell'agente) e verificano la proprietà di
`profileId` contro l'account autenticato (`404 non_trovato` se altrui o inesistente).

#### `GET /api/profilo/libreria?profileId=`

[`src/api/profilo.js:370-421`](../src/api/profilo.js#L370-L421) normalizza ogni voce di
libreria usando le funzioni di [`src/library/diagnostica.js`](../src/library/diagnostica.js)
(`normalizzaVoceLibreria`, `applicaOverrideLibreria`, `arricchisciConTipoIncoerente`):

- `itemId` canonico (`movie:<id>` / `tv:<id>`) e `rawItemId` (quando differisce dall'originale);
- `tmdbId`, `medium` (`movie` | `tv`), `fonte` (`stremio` | `yaca`);
- `override`: `{ da, a, motivo, il }` se sul profilo è presente una regola `ProfileSeedRule`
  (`kind: 'override'`) che corregge quell'item (in tal caso `risoluzione` diventa
  `{ ok: true, override: true }`);
- `risoluzione: { ok, motivo?, alternative?, chiaveSuggerita?, override? }` con motivi possibili:
  - `doppio-prefisso` (es. `tmdb:movie:671`),
  - `kitsu-senza-mappa`,
  - `imdb-non-mappato`,
  - `id-non-risolto`,
  - `tipo-incoerente` (es. genere News su un titolo marcato film/anime, o serie News quando
    esiste il film con lo stesso `tmdbId`),
  - `titolo-ambiguo` (calcolato in ingest da `LibrarySyncService.rilevaTitoliAmbigui`,
    [`src/library/ingestion/LibrarySyncService.js:554-555,723`](../src/library/ingestion/LibrarySyncService.js#L554-L555)
    → [`src/library/diagnostica.js:205`](../src/library/diagnostica.js#L205), e salvato nel
    campo `risoluzione` di [`UserLibraryItem`](../src/library/models/UserLibraryItem.js#L39)):
    quando lo stesso titolo normalizzato corrisponde a **≥ 2 identità canoniche** distinte
    `(medium, tmdbId)` (es. *Scrubs* `tv:295778` 2026 vs `tv:4556` 2001), entrambi restano in
    libreria con `risoluzione: { ok: false, motivo: 'titolo-ambiguo', alternative: [{ itemId, tmdbId, medium, name, year }] }`;
    stesso titolo + stesso `tmdbId` resta `ok: true`.

#### `POST /api/profilo/libreria/:itemId/override`

[`src/api/profilo.js:512-584`](../src/api/profilo.js#L512-L584): corregge la risoluzione di
un item di libreria per profilo salvando una regola `ProfileSeedRule` (`kind: 'override'`)
senza mutare il documento raw di Stremio (la correzione resiste ai sync successivi ed è
reversibile). Individua l'item anche per chiave canonica (`movie:<id>`/`tv:<id>`) tramite
`trovaItemLibreriaCanonico` ([`src/library/reader.js:133`](../src/library/reader.js#L133)).

- **Body**: `{ profileId?, medium?, tmdbId?, a?, motivo? }`.
- **Risposta `200`**: `{ success: true, profileId, da, a, motivo, il }`.
- **Errori**: `400 richiesta_non_valida`, `401 non_autenticato`, `404 non_trovato` (`profileId`
  altrui o account assente), `500 non_disponibile`.

#### `DELETE /api/profilo/libreria/:itemId`

[`src/api/profilo.js:593-664`](../src/api/profilo.js#L593-L664): rimuove un item dalla
libreria (accetta anche chiavi canoniche `movie:<id>`/`tv:<id>` tramite
`trovaItemLibreriaCanonico`; `trovaItemLibreria` mette `_id` nel filtro solo se l'id è un
ObjectId a 24 hex, così una chiave canonica non fa il cast di Mongoose — coperto da
[`tests/trovaItemLibreriaChiaveCanonica.test.js`](../tests/trovaItemLibreriaChiaveCanonica.test.js)).
Un item assente con chiave canonica risponde comunque `200 { success: true, chiave }` e
registra la regola `ignora`.

- **Query / body**: `profileId?` (404 se altrui).
- **Effetto**: soft-delete (`removed: true` su `UserLibraryItem`, propagato a Stremio se
  disponibile) **più** regola `ignoraSeme` (`motivo: 'rimosso-da-libreria'`) sulla chiave
  canonica quando nota, così anche gli item già visti (che `visioniDaItemsLibreria` mantiene
  nonostante `removed: true`) spariscono sia da `GET /api/profilo/libreria` sia da `/seeds` e
  `/state`.
- **Risposta `200`**: `{ success: true, chiave? }`.

#### `ignora_seme` vs libreria

Un item escluso con `POST /api/agent/v1/signals/ignora` (`ignora_seme`) **resta visibile in
`GET /api/profilo/libreria`**: la regola esclude il titolo solo dai gusti e dai semi (`/seeds`,
`/state.semi`, righe e motore). Per evitare che resti invisibile all'agente,
`risoluzioniSospette` in `GET /api/agent/v1/state` lo cita comunque con **`ignorato: true`**
(`motivo: 'ignorato-come-seme'` se la risoluzione era `ok: true`, altrimenti il motivo di
errore esistente).

L'ingest Stremio include inoltre le correzioni:
- `LibrarySyncService.classifySyncItemType`
  ([`src/library/ingestion/LibrarySyncService.js:57-65`](../src/library/ingestion/LibrarySyncService.js#L57-L65))
  non sovrascrive più `type: 'movie'` con `'anime'`;
- `normalizeLibraryId`
  ([`src/library/identity.js:45-62`](../src/library/identity.js#L45-L62)) collassa i doppi
  prefissi `tmdb:(movie|tv|series):<id>` a `tmdb:<id>`.

---

### 4.17 Account Stremio: addon, libreria Datastore e sotto-profili (handoff v6)

Rotte sotto `/api/agent/v1/stremio/*` (più `PUT /api/agent/v1/profilo/profili/:profileId/stremio`).
Passano da `richiedeSessione` (Bearer o cookie) e leggono la chiave Stremio **solo**
dall'account autenticato (`req.utenteId`): nessuna rotta accetta né restituisce `authKey`
(assente ⇒ `409 stremio_non_collegato`). Parlano con le API non ufficiali di
`api.strem.io` attraverso un'unica porta ([`src/stremio/accountApi.js`](../src/stremio/accountApi.js)):
timeout 30 s, retry **solo** su richieste idempotenti (letture), errori di dominio leggibili
(`502 stremio_credenziale_rifiutata` su 400/401/403 di Stremio, `502 stremio_non_disponibile`
per rete/timeout, mai con la chiave nel testo).

**Regole comuni ai tre blocchi**

- **Segreti**: `transportUrl`/install URL (token Debrid/Trakt/config) non escono mai dalle
  risposte; gli addon si espongono come `{ id, nome, versione, host, haConfig, abilitato,
  ordine, flags }` e le mutazioni si fanno per `id` (`manifest.id`).
- **Snapshot prima di ogni scrittura**: modello
  [`StremioSnapshot`](../src/models/StremioSnapshot.js) (`stremiosnapshots`, `tipo` `addon` |
  `addon-profilo` | `libreria`, `causa`, `creatoIl`, `riepilogo` sanificato, `dati` grezzi
  ripristinabili mai esposti). Se lo snapshot non si salva, la scrittura non parte.
- **Shrink guard**: `409 addon_collezione_sospetta` se la nuova collezione azzera gli addon o
  ne lascia meno di metà (`violaShrinkGuard`); si supera solo con `allowCollectionShrink` /
  `force: true`. Anche una lettura vuota/corrotta (`addons: null`, 403 transitorio) blocca le
  scritture (`409 addon_collezione_sospetta`) e fa tornare l'**ultima collezione buona** tenuta
  in memoria, riprovando a riscriverla su Stremio.
- **Errori**: formato unico `{ error: { code, message } }`; `404 non_trovato` per id/chiave
  assenti, `400 richiesta_non_valida` per input non validi, `409` per shrink guard/collezione
  sospetta/`stremio_non_collegato`, `502` per Stremio.

#### §1 Addon

| Rotta | Effetto |
|---|---|
| `GET /stremio/addon` | `{ addon: [sanificati], yaca: { installato, versioneInstallata, versioneUltima, aggiornabile }, collezioneCorrotta?, avviso? }`. Lettura con `update: false`; `addons: null` ⇒ `collezioneCorrotta: true` e lista vuota |
| `POST /stremio/addon/yaca/installa` e `.../yaca/aggiorna` | installa YACA (manifest costruito **in-process** con `buildManifest`, non scaricato dall'hostname pubblico) o aggiorna il manifest preservando posizione e URL installata → `{ azione: 'installato'\|'aggiornato', versionePrecedente, versione, snapshot }` |
| `POST /stremio/addon/installa` `{ url?, id?, dryRun? }` | con `url`: valida l'URL (solo http/https, no localhost/IP private, deve finire in `/manifest.json`), scarica e **sanifica** il manifest (campi noti: `id/name/version/types/resources/…`), dedupe per `transportUrl`, `dryRun` ⇒ `{ dryRun: true, anteprima: { id, nome, versione, giaInstallato, azione, host } }`; senza `url` (o `id` di YACA) equivale a installa/aggiorna YACA |
| `POST /stremio/addon/:id/aggiorna` | ri-scarica il manifest dall'URL installata e aggiorna i metadati preservando posizione/URL → `{ daVersione, aVersione, snapshot }` |
| `PATCH /stremio/addon/:id` `{ abilitato?, ordine? }` | abilita/disabilita (`flags.disabled`, convenzione non ufficiale: gli altri flag restano) e riordina (intero `0..n-1`) |
| `DELETE /stremio/addon/:id` `{ force? }` | rimozione con shrink guard e snapshot → `{ rimosso, totalePrima, totaleDopo, snapshot }` |
| `POST /stremio/addon/collezione-ripara` `{ conferma: true }` | ripara una collezione corrotta (`addons: null`) scrivendo `[]` **solo** se richiesto esplicitamente |
| `GET /stremio/addon/salute` | per ogni addon: manifest raggiungibile, JSON valido, `versioneRemota`, `aggiornabile` (URL validate contro SSRF) |
| `POST /stremio/addon/snapshot` `{ causa? }` · `GET /stremio/addon/snapshot?limit=` · `POST /stremio/addon/snapshot/:id/ripristina` | snapshot manuale, elenco sanificato (`dati` assente), ripristino (prima uno snapshot `pre-ripristino:<id>`) |

#### §2 Libreria Stremio (Datastore `libraryItem`)

| Rotta | Effetto |
|---|---|
| `GET /stremio/libreria?soloSospetti=1&limit=&offset=&profileId=` | `datastoreGet` con **`all: true`** (senza, Stremio restituisce tuple `[id, _mtime]` invece dei documenti: verificato il 25/12/2026); la risposta può essere l'array oppure `{ library: [...] }`. elenco sanificato: `{ totale, totaleAccount, limit, offset, items: [{ _id, chiave, idStremio, type, name, year, state, removed, _ctime, _mtime, tmdbId, medium, fonte, risoluzione, ignorato, visione }] }`. `state`: `removed` \| `watched` (visione completata/marcata) \| `inLibrary`. `risoluzione` riusa [`src/library/diagnostica.js`](../src/library/diagnostica.js) (`doppio-prefisso`, `tipo-incoerente` con `chiaveSuggerita`, `titolo-ambiguo`, `id-non-risolto`, …) più override/ignorati del profilo. `?soloSospetti=1` filtra gli **item attivi** con risoluzione non ok o ignorati (i tombstones restano fuori) |
| `GET /stremio/libreria/diagnostica` | `{ totale, attivi, tombstones, sospetti, orfani, perMotivo }` (`orfani` = item **attivi** senza identità TMDB risolta: `id-non-risolto`/`kitsu-senza-mappa`/`imdb-non-mappato`). `sospetti`, `orfani` e `perMotivo` contano solo gli item attivi: i tombstones stanno in `tombstones` |
| `GET /stremio/libreria/meta` | `{ mtime, ultimoSync, cambiata }` da `datastoreMeta` + `lastStremioSync` (per evitare riletture complete). `datastoreMeta` restituisce un array di tuple `[id, mtimeMs]`: si prende il valore più recente, si riconosce l'unità dalla grandezza (ns/µs/ms/s) e si accetta solo una data plausibile (2000 → anno prossimo); altrimenti `mtime: null`, mai date assurde (es. 9965) |
| `POST /stremio/libreria/:chiave/correggi` `{ medium?, tmdbId?, profileId?, motivo? }` | scrive l'item corretto con `DatastorePut` (`_id` `tmdb:<id>` coerente, `type`, date ISO valide); se l'id cambia, il vecchio `_id` diventa tombstone con date valide. Aggiorna la mappatura locale (`UserLibraryItem`) se esiste → `{ da, a, stremio: { daId, aId }, snapshot }`. Caso di riferimento: `tv:12477` (*Fourth Reading*) → `movie:12477` (*La tomba delle lucciole*) |
| `DELETE /stremio/libreria/:chiave` `{ dryRun?, profileId? }` | tombstone `removed: true` con `_ctime`/`_mtime` validi (**mai** delete fisico), soft-delete locale + `ignoraSeme` (`motivo: 'rimosso-da-libreria-stremio'`); `dryRun` ⇒ `{ dryRun: true, anteprima }` senza scritture |
| `POST /stremio/libreria/ripara` `{ dryRun? }` | ripara date mancanti/corrotte, tombstone senza date, `duration` non valida, `state.season/episode/timeOffset/timeAsPercentage` fuori range; report `{ riparabili, modifiche: [{ id, campi }], nonRiparabili }`, scrittura solo degli item riparati, nessuno snapshot se non c'è nulla da riparare |
| `POST /stremio/libreria/snapshot` `{ causa? }` · `GET /stremio/libreria/snapshot?limit=` · `POST /stremio/libreria/snapshot/:id/ripristina` | snapshot dell'intera libreria (mai esposto in `dati`), elenco, ripristino (rimette gli item dello snapshot e mette a tombstone quelli aggiunti dopo) |

#### §3 Sotto-profili Stremio (Stremio Supporters, feature-detect)

I sotto-profili server-side sono una feature **Stremio Supporters** (`premium_expire` attivo,
`premiumPrefs.userProfiles` con più profili): su account free o con il solo «Master Profile» le
risposte sono `{ supportati: false, profili: [master] }` senza errori e YACA resta sul modello a
profili YACA. I profili **locali** di Stremio Windows non passano dall'API account e non sono
raggiungibili. `pin` è solo booleano (`hasPin`): il valore del PIN non esce mai.

**Forma reale di `userProfiles`** (verificata il 25/12/2026 su account reale): è una **mappa**
`id → { name, hasPin, avatar }` (una sola voce «Master Profile» su account free), non un array;
si accettano entrambe le forme. `profili` non è **mai** vuota: senza voci si restituisce il
Master di fallback `{ id: 'master', nome: 'Master Profile', avatar: null, pin: false, èMaster: true }`.
Ogni `stremioProfiloId` che non sia tra i profili dell'account (o non verificabile) risponde
**`404 non_trovato`** — su `PUT /profilo/profili/:profileId/stremio`, su `GET/PUT /stremio/profili/:id/addon`
e sul clone addon: nessun fallback silenzioso.

Il `409 stremio_non_collegato` dipende dalla presenza di `apiKeys.stremio` sull'account, **non**
dal flag `hasStremio` (sull'account reale può essere `false`/assente con le rotte funzionanti).

| Rotta | Effetto |
|---|---|
| `GET /stremio/profili` | `{ supportati, premium, profiloCorrente, profili: [{ id, nome, avatar, pin, èMaster }], collegamenti: [{ profileId, stremioProfiloId }] }` |
| `GET /stremio/profili/:id/addon` | addon sanificati del sotto-profilo; endpoint non ufficiale assente/forma inattesa ⇒ `{ supportati: false, addon: [], motivo }` (credenziale rifiutata ⇒ `502`) |
| `PUT /stremio/profili/:id/addon` `{ azione: 'installa'\|'aggiorna'\|'modifica'\|'rimuovi', id?, url?, abilitato?, ordine?, force?, dryRun? }` | stessi guardrail del §1 (manifest validato/sanificato, dedupe, shrink guard, snapshot `addon-profilo` con `scope`) |
| `PUT /profilo/profili/:profileId/stremio` `{ stremioProfiloId: string \| null }` | collega/sgancia un profilo YACA a un sotto-profilo Stremio (salvato su `AddonConfig.profiles[].stremioProfiloId`, non entra nell'impronta del manifest); id inesistente tra i profili Stremio ⇒ `404 non_trovato` |
| `POST /api/profilo/profili/:profileId/duplica` `{ …, stremioProfiloDestinazione?, stremioModalita? }` | oltre a `WatchHistory`, se il sotto-profilo di destinazione è indicato e l'account è Supporters copia gli addon del sotto-profilo sorgente (collegato al profilo duplicato o Master; `append` con dedupe, default, o `overwrite`) e collega il nuovo profilo YACA a quel sotto-profilo. Risposta con `stremioAddon: { supportati, copiati, totale, … }` (su account free: `{ supportati: false }`) |

**Da verificare (non inventato)**: `premiumPrefs/getProfilesAddons` e `premiumPrefs/setProfileAddons`
non sono stati osservati su un account Supporters reale (25/12/2026: account utente non
Supporters). Il codice li tratta come opzionali: qualunque forma inattesa ricade su
`supportati: false`. Non è noto nemmeno se `datastoreGet/Put` (`libraryItem`) accetti uno scope
per sotto-profilo: **non** viene passato alcun parametro non verificato, quindi cronologia e
libreria Stremio restano a livello account e la separazione per profilo resta quella YACA.

---

### 4.18 Handoff v8: cataloghi coerenti, watchlist filtrata, preset, manifest e performance

**Cataloghi attivi coerenti (§1).** `GET /api/profilo/cataloghi` ora restituisce anche:

- `attivi: string[]` — gli id attivi **servibili**, nell'ordine dichiarato: è la stessa lista
  che `attiva_catalogo`/`ordina_cataloghi` restituiscono in `attivi` e che
  `GET /api/profilo/cataloghi?soloAttivi=1` filtra nei gruppi (stessa fonte, nessun id stantio);
- `orfani: [{ id, motivo }]` — id attivi non risolvibili (`non-risolto`) o non più servibili
  nel profilo (`non-servibile`): niente scarti silenziosi;
- `fissi: [{ id: "yaca_search_standard", type: "movie"|"series", nome }]` — i cataloghi sempre
  presenti nel manifest (Ricerca), non disattivabili e non in `profile.catalogs` (`CATALOGHI_FISSI`
  in `src/stremio/manifest.js`).

Alla compilazione (`compila.js`) i cataloghi dinamici del profilo vengono **riconciliati**
(`riconciliaCataloghiProfilo`): gli `yaca_r_*`/`yaca_*` non più esistenti si tolgono, le righe
nuove accese si aggiungono in coda (le righe spente/nascoste no; una riga che esisteva già e non
era attiva era stata spenta dall'utente e non si riattiva), ordine, watchlist, preset e creazioni
restano. Se `profile.catalogs` è assente (seed di default) non si tocca nulla. Ogni modifica dei
cataloghi (attivazione, riordino, riconciliazione, creazioni) entra in `AddonConfig.cataloghiStorico`
(ultime 50 voci: `{ il, configVersion, origine: "agente"|"pannello"|"compilazione", profilo, cambi: [{ id, da, a }] }`)
e si legge con `GET /api/agent/v1/cataloghi/storico?limit=` (§7).

**Watchlist filtrata per profilo (§2).** `getWatchlistCatalog` applica le leve del profilo al
contenuto: politica anime (`exclude` ⇒ niente anime, `only` ⇒ solo anime; flag anime da mappatura
anime, tipo `anime`, o giapponese + genere Animation), `kids` (stesso filtro degli altri
cataloghi), `medium`. I cataloghi manuali/creazioni (`serveCatalogoManuale`) applicano la stessa
regola di conformità.

**Preset Esplora rivisti (§3).** Soglie di qualità e coerenza nome↔contenuto; `descrizione` esposta
in Esplora (`GET /api/profilo/cataloghi`) per i preset che ce l'hanno:

| Preset | Regola |
|---|---|
| `preset_big_sagas` «Le grandi saghe» | franchise d'avventura: niente keyword MCU (180547), `without_companies` Marvel/DC, `without_genres` 16\|99, voto ≥ 6.8, voti ≥ 400, ordina per voto |
| `preset_classici_scifi_fantasy` | fino al 1989, voto ≥ 7.2, voti ≥ 800, senza animazione/documentari/romantici |
| `preset_hbo_max_series` | HBO/Max senza kids, animazione, talk, reality, news; voto ≥ 6.8, voti ≥ 80 |
| `preset_scifi_thriller` | voto ≥ 6.7, voti ≥ 500, ordina per voto |
| `preset_tv_high_fantasy` «Fantasy epico» | niente produzioni cinesi/coreane/giapponesi, voto ≥ 7, voti ≥ 200 |
| `preset_sitcoms` «Sitcom americane» | `with_origin_country: US`, senza animazione, voto ≥ 6.5, voti ≥ 100 |
| `preset_fantasy_magic` | senza animazione né Marvel/DC, voto ≥ 6.5, voti ≥ 500, ordina per voto |

Nuovo filtro `without_companies` (F.notCompany in `filters.js`, dichiarato in `capabilities.js`).
`POST /api/profilo/cataloghi/valuta { ids: [..], profileId? }` (1..30 id) restituisce per ogni
catalogo `{ id, totale, votoMedio, quotaSotto7, quotaAnime, esempi }` calcolati dallo stesso
serving/cache dell'anteprima (`{ profiloId, valutazioni: [...] }`; id ignoto ⇒ `{ id, errore: "catalogo_sconosciuto" }`).

**Manifest leggibile e refresh forzato (§4).**

- `GET /api/agent/v1/stremio/manifest` → `{ configVersion, versione, cataloghi: [{ id, type, nome }], totale, ultimaCompilazione, addonUrlHost, ultimoFetchClient? }` (nessun URL con token).
- `POST /api/agent/v1/stremio/manifest/refresh` → alza `configVersion` (nuovo id) e riscrive l'addon nella collezione Stremio (stesso percorso di `aggiorna_yaca`); `{ configVersionPrima, configVersionDopo, riscritto }`.
- Ogni richiesta del manifest del client registra in `AddonConfig.config.ultimoFetchManifest` `{ il, userAgent }` (fire-and-forget, nessun URL).

**Righe nascoste e «rimuovi» (§5).** `GET /api/agent/v1/rows?nascoste=1` (o `includiNascoste=1`)
include anche le righe nascoste con `nascosta: true` (default: escluse come prima).
`riga.nascondi` **è** la rimozione (reversibile) dalla home/manifest: non esiste un `riga.elimina`
definitivo per le righe del motore (si tolgono con `riga.togli`, che le spegne).

**Cura: operazioni ridondanti assorbite (§6).** Quando si applica `riga.nascondi { nascosto: true }`
su una riga del motore già spenta nella home, la `riga.stato { acceso: false }` per lo stesso
`rowId` viene rimossa; il ripristino (`nascosto: false`) è l'assenza dell'operazione. La stessa
pulizia gira in compilazione senza toccare `versione` (expectedVersion del client resta valida).

**`risoluzioniSospette` e gravità (§8).** Ogni voce (`/state.risoluzioniSospette` e voci di
`GET /api/profilo/libreria`) porta `gravita: "errore"|"provenienza"` e `richiedeIntervento: boolean`:
`errore` = `tipo-incoerente`, `doppio-prefisso`, `titolo-ambiguo`; `provenienza` =
`imdb-non-mappato`, `kitsu-senza-mappa`, `id-non-risolto`, `ignorato-come-seme`. In `/state` il
nuovo campo `errori` contiene solo le voci con `richiedeIntervento: true`. Le voci di
`normalizzaVoceLibreria` portano `gravita`/`richiedeIntervento` al livello della voce.

**Minori (§9).** `POST /api/configurazione/anteprima` senza `type` deduce il tipo dal catalogo noto
(watchlist, preset, creazione, riga); le card dell'anteprima normalizzano l'id (`tmdb:tv:79788` →
`tmdb:79788`, `tmdb:movie:603` → `tmdb:603`, `tt…` invariato).

**Rifiniture v9 (handoff v9-fix).** `POST /api/profilo/cataloghi/valuta` calcola `votoMedio`/`quotaSotto7`/`quotaAnime`
con id riconosciuti in tutte le forme (`tmdb:123`, `tmdb: 123 `, `tmdb:tv:123`, numeri nudi, `tmdbId`/`rawTMDB.id`): i
titoli senza voto non entrano nel denominatore del voto, e `quotaAnime` è il rapporto sugli item con informazione anime nota
(`null` se nessuno; per `yaca_watchlist_anime` e i preset anime tutti gli item sono anime).
`scripts/riconcilia-cataloghi-profili.js` (dry-run di default, `--apply`) applica `riconciliaCataloghiProfilo` a **tutti**
i profili con lista esplicita usando la home corrente, per riparare gli orfani dei profili non ricompilati.
`/state` con `?timings=1` è servito dalla cache quando caldo (`timings.cache: "hit"`); `/stremio/libreria` e `diagnostica`
memoizzano le voci arricchite 20 s (epoch delle scritture). Il frontend YACA non chiama più `/istantanee` (`CuraPanel`
mostra «Righe della home corrente», niente storico). URL poster con `api_key` (Pictorium): **noto e accettato** in v9
(finche' non c'è un proxy `/api/poster/<hash>` lato YACA, l'URL con chiave resta nei payload di dettaglio).

**Performance delle letture (§10).** `indice.getByIds([{ id, type }])` fa due query DuckDB
(`WHERE id IN (...)`) invece di N `getById`: la usano `leggiMetaSemiBatch` (quindi `/rows?dettagli=1`,
`/seeds?dettagli=1`, `/semi/dettagli`) e `arricchisciConTipoIncoerente` (libreria e
`risoluzioniSospette`). `raccoltaSemi` legge film e serie in parallelo. `/state` e `/seeds` sono
memoizzati 10 s (risoluzioni sospette 60 s) con chiave legata all'epoch delle scritture
(`src/cache/epochLetture.js`, bump su cura, compilazione, segnali e su ogni rotta agente non-GET).
`GET /api/agent/v1/state?timings=1` aggiunge `timings: { totaleMs, profiloMs, mongoMs, lettureMs, fineMs }`
(il default resta senza `timings`, forma chiusa invariata più `errori`).

---

## 5. La forma di `/state`

Forma chiusa dal ticket 09 e implementata in
[`src/cura/letture.js:277-340`](../src/cura/letture.js#L277-L340). Nessun elenco di titoli né
array di semi: quelli stanno in `/rows` e `/seeds`.

```json
{
  "versioni": {
    "artefatto": "a1b2c3d4",
    "ricetta": "e5f60718"
  },
  "profilo": {
    "id": "p_gen1",
    "nome": "Generale",
    "tipo": "generale",
    "attivo": true
  },
  "semi": {
    "totale": 42,
    "loved": 8,
    "liked": 14,
    "watched": 16,
    "libreria": 4
  },
  "ignorati": [],
  "risoluzioniSospette": [],
  "righe": [
    {
      "rowId": "r_Ab12Cd34Ef",
      "nome": "Sci-fi del venerdì",
      "ordine": 1,
      "origine": "agente",
      "semi": 2,
      "stato": "accesa"
    }
  ],
  "cura": {
    "versione": 3,
    "operazioni": 2,
    "aggiornataIl": "2026-12-23T15:12:45.000Z"
  },
  "compilata": {
    "il": "2026-12-23T15:13:02.410Z",
    "durataMs": 3840,
    "esito": "ok"
  },
  "segnaliDopo": 3
}
```

| Campo | Tipo | Significato |
|---|---|---|
| `versioni` | object | `{ artefatto, ricetta }` |
| `profilo` | object | `{ id, nome, tipo, attivo }` del profilo interrogato (`tipo` ∈ `generale \| anime \| bambini`) |
| `semi` | object | `{ totale, loved, liked, watched, libreria }`. Ogni seme **canonico** (`movie:<id>` / `tv:<id>`) conta **una volta**, per il suo segnale **più forte** — quindi `movie:1420` e `tv:1420` sono due (`conteggiSemi`, [`src/cura/semi.js:162-172`](../src/cura/semi.js#L162-L172)). I semi ignorati sono esclusi dai conteggi |
| `ignorati` | array | Semi ignorati per il profilo: `[{ chiave, titolo, motivo, il }]` |
| `errori` | array | Sottoinsieme di `risoluzioniSospette` con `richiedeIntervento: true` (gravità `errore`: medium sbagliato, tipo incoerente, doppio prefisso, titolo ambiguo) — handoff v8 §8 |
| `risoluzioniSospette` | array | Riepilogo delle voci di libreria sospette o ignorate (`calcolaRisoluzioniSospette`, [`src/library/diagnostica.js:299-374`](../src/library/diagnostica.js#L299-L374)): `[{ itemId, rawItemId, titolo, motivo, chiaveSuggerita?, alternative?, ignorato? }]`. Motivi possibili: `titolo-ambiguo`, `tipo-incoerente`, `doppio-prefisso`, `kitsu-senza-mappa`, `imdb-non-mappato`, `id-non-risolto`, `ignorato-come-seme`. Gli item corretti da `override` escono dall'elenco |
| `righe` | array | Righe visibili della home corrente (vuoto se non esiste; escluse le righe nascoste con `riga.nascondi`): `{ rowId, nome, ordine, origine, semi, stato }`, dove `semi` è un **conteggio** |
| `cura` | object | `{ versione, operazioni, aggiornataIl }`, dove `operazioni` è il **numero** di operazioni nella cura salvata |
| `compilata` | object \| null | Ultimo tentativo di compilazione (`{ il, durataMs, esito, errore? }`). Se l'ultimo tentativo è fallito riporta `esito: 'errore'` e `errore: { code, message }`, mentre `righe` continua a mostrare la home corrente buona precedente. `null` se mai compilato |
| `segnaliDopo` | number | Numero di segnali in cronologia con data successiva a `compilataIl` della home corrente (`0` se non esiste una home) |

---

## 6. Le 12 operazioni della cura (lista chiusa)

Il campo discriminante è `op`. Ogni operazione accetta **solo** i campi elencati
([`src/cura/operazioni.js:20-49`](../src/cura/operazioni.js#L20-L49)): qualunque campo extra
o `op` sconosciuta restituisce `400 richiesta_non_valida`.

| `op` | Campi ammessi | Cosa fa e regole chiave |
|---|---|---|
| `riga.rinomina` | `rowId`, `nome` | Rinomina una riga (anche del motore). `nome` max 32 caratteri. `rowId` ignoto ⇒ `400`. |
| `riga.stato` | `rowId`, `acceso` | Accende (`true`) o spegne (`false`) una riga. `acceso` booleano obbligatorio. `rowId` ignoto ⇒ `400`. |
| `riga.ordina` | `ids` | Ordine esplicito delle righe (lista senza duplicati, max 24). Ogni id ignoto ⇒ `400`. |
| `riga.aggiungi` | `rowId?`, `nome`, `semi` | Aggiunge una riga dell'agente. Se `rowId` manca viene generato `r_<nanoid(10)>`; se fornito deve rispettare `/^r_[A-Za-z0-9_-]{1,64}$/`. `semi`: lista non vuota di `tmdbId` o chiavi tipizzate `movie:<id>` \| `tv:<id>` unici per chiave canonica (max 20). |
| `riga.togli` | `rowId` | Su una riga dell'agente la rimuove (e non compare in `righeOrfane`); **su una riga del motore la spegne** (`stato: false`, non si cancella, idempotente anche se la riga scompare). |
| `riga.nascondi` | `rowId`, `nascosto?` | (12ª op, handoff v5) Nasconde in modo reversibile una riga del motore **già spenta** (default `nascosto: true`). Solo `origine: 'motore'` (altrimenti `400` indicando `riga.togli`) e solo se `spenta` (nella home corrente o per op precedente nella stessa cura; altrimenti `400` che invita a spegnerla prima con `riga.stato`). `rowId` ignoto ⇒ `400`. Idempotente; conta nel limite di 60 op/richiesta. Persiste `Cura.nascoste: [rowId]` ([`src/cura/models/Cura.js:33`](../src/cura/models/Cura.js#L33)) + `nascosta: true` sulla riga della home corrente ([`src/cura/models/HomeCompilata.js`](../src/cura/models/HomeCompilata.js)). Esclusa da `GET /rows`, `GET /state.righe`, manifest (`righeServibili`) e `POST /compile.righe`; in `POST /compile` è dichiarata in `righeMotore.nascoste` (mai in `aggiunte`/`riattivate`) e non torna nemmeno se il cluster riappare con lo stesso `rowId`. Non pesa sul tetto delle 24 righe visibili. Reversibile con `nascosto: false`, `PATCH /cure` `rimuovi: [{ op: 'riga.nascondi', rowId }]`, `PUT` senza l'op o `cura.svuota`. La garanzia v4 resta invariata: una riga spenta **non nascosta** non torna accesa da sola. |
| `riga.semi` | `rowId`, `aggiungi?`, `togli?` | Aggiunge e/o toglie semi (`tmdbId` o chiavi tipizzate) **solo su righe dell'agente** (su una riga del motore è `400`). Almeno uno dei due campi non vuoto; la riga non può restare senza semi. |
| `riga.semiMotore` | `rowId`, `aggiungi?`, `togli?` | Aggiunge e/o toglie semi **solo tipizzati** (`movie:<id>` \| `tv:<id>`, mai numeri nudi) **solo su righe del motore** (su una riga dell'agente ⇒ `400`, indica di usare `riga.semi`). Valida 1..20 semi, duplicati, riga non vuota ⇒ `400`. `togli` di un seme presente nella riga viva ma non risolvibile nell'indice (es. `movie:79788`) è accettato (`semiRimozioneTollerati`, [`src/cura/semi.js:395-430`](../src/cura/semi.js#L395-L430)); gli array vuoti vengono omessi in uscita da `GET /cure`; la ri-validazione di un'op già accettata è idempotente. La riga resta `origine: 'motore'` con `catalog_id` = `rowId`, inviata al motore come gruppo dichiarato. |
| `riga.sposta` | `seme`, `da`, `a` | **Macro**: sposta un `seme` (`tmdbId` o chiave tipizzata) dalla riga `da` alla riga `a` (`da !== a`). Deve essere presente nella riga `da`; la riga `da` non può restare senza semi. |
| `riga.unisci` | `righe`, `nome` | **Macro**: fonde due righe diverse (`righe: [id1, id2]`) nella prima, applica il nuovo `nome` e rimuove la seconda. |
| `riga.separa` | `rowId`, `nome`, `semi` | **Macro**: estrae i `semi` indicati (`tmdbId` o chiavi tipizzate) da `rowId` in una nuova riga dell'agente con id deterministico `r_s<sha1(10)>` (formula legacy per soli numeri; prefisso `v2|` su chiavi canoniche ordinate se almeno un seme è tipizzato). La riga di partenza non può restare senza semi. |
| `cura.svuota` | *(solo `op`)* | Riporta tutto all'automatico. **Deve essere l'unica operazione** nella richiesta. Lo stato canonico salvato è `operazioni: []` (handoff v9 §5): `GET /cure` non mostra la sentinella e il limite operazioni non la conta. |

### Semi numerici e chiavi tipizzate

L'identità interna di un seme nella cura è la **chiave canonica** (`movie:<id>` \| `tv:<id>`,
[`src/cura/semi.js:209-305`](../src/cura/semi.js#L209-L305), [`src/cura/risoluzione.js:51-67`](../src/cura/risoluzione.js#L51-L67)):
`movie:1420` e `tv:1420` sono due semi distinti e convivono senza collisioni.

- **Forme ammesse** (`validaSeme`, [`src/cura/operazioni.js:79-111`](../src/cura/operazioni.js#L79-L111)):
  - numero intero positivo o stringa di cifre (`1420`, `"1420"`) — retrocompatibile;
  - chiave tipizzata `"movie:<id>"` \| `"tv:<id>"` (minuscolo, sole cifre positive dopo `:`;
    ogni forma malformata come `series:1420`, `TV:1420`, `tv:abc` restituisce `400 richiesta_non_valida`).
- **Precedenza per un seme numerico**:
  1. se il profilo ha **un solo** seme con quel `tmdbId` tra le chiavi note (`mappaSemiDaRighe` +
     `raccoltaSemi`) ⇒ risolve quella chiave;
  2. se il profilo ha **entrambi** `movie:<id>` e `tv:<id>` ⇒ `400 richiesta_non_valida`:
     `«Seme ambiguo: 1420 è sia movie:1420 sia tv:1420; usa la chiave tipizzata (tv:1420).»`;
  3. altrimenti (seme di curiosità non nel profilo) ⇒ interroga l'indice `movie` poi `tv`;
  4. se assente in entrambi i medium ⇒ `400 richiesta_non_valida` (`«Seme sconosciuto: 1420 non esiste nell'indice.»`).
- **Seme tipizzato**: è **autoritativo**. Si verifica sull'indice **solo** il medium dichiarato;
  se manca ⇒ `400 richiesta_non_valida` (`«Seme sconosciuto: tv:1420 non esiste nell'indice come serie.»`),
  senza ripiego sull'altro medium.
- **Duplicato canonico**: il controllo è sulla chiave canonica risolta (`["movie:1420", "tv:1420"]`
  sono distinti; `["tv:1420", 1420]` se `1420` risolve a `tv:1420` ⇒ `400 richiesta_non_valida`:
  `«Il campo semi contiene il seme duplicato tv:1420.»`). Mai deduplica silenziosa.
- **Forma restituita**: `GET /cure` e `PUT /cure` restituiscono le operazioni **nella forma
  inviata** (numeri restano numeri, chiavi tipizzate restano stringhe).
- **`idSepara`** ([`src/cura/risoluzione.js:77-89`](../src/cura/risoluzione.js#L77-L89)): con
  soli semi numerici resta la formula storica (`r_s<sha1(10)>` sui `tmdbId` ordinati); con
  almeno un seme tipizzato usa l'hash sulle chiavi canoniche ordinate con prefisso `v2|`.

### Cosa succede a `rowId`

- **Righe del motore (`rowId` stabili)**: `catalog_id` / `rowId` è generato da
  `_catalog_id_stabile` ([`services/graph/interessi.py:414-423`](../services/graph/interessi.py#L414-L423))
  come **`yaca_<sha1(semi ordinati)[:10]>_<medium>`**, non più dal seme rappresentativo: se un
  voto cambia il seme forte del cluster, l'id resta identico. Il seme rappresentativo resta
  esposto nel metadato `seme_forte` (`int | null`,
  [`services/graph/servizio.py:1045-1047`](../services/graph/servizio.py#L1045-L1047)) fuori
  dall'id.
- **Riconciliazione, lineage e migrazione**: quando un cluster cambia set di semi fra
  compilazioni, `riconciliaRigheDettaglio`
  ([`src/cura/istantanea.js:178-268`](../src/cura/istantanea.js#L178-L268)) esegue matching
  greedy 1-a-1 per stesso medium in ordine di priorità: (1) **`jaccard >= 0.5`**,
  (2) **`lineage`** (set vecchio contenuto nel nuovo o viceversa), (3) **`nome`** normalizzato
  invariato, (4) **`seme`** in comune sotto soglia 0.5. La compilazione
  ([`src/cura/compila.js:306-415`](../src/cura/compila.js#L306-L415)) riscrive le operazioni
  della cura con i nuovi id **senza incrementare `versione`** (incrementa `revisioneMigrazione`
  e aggiorna `migrazione: { il, da, a }`), eredita e applica subito `stato`, `nome` e `ordine`
  sulle righe rigenerate (una riga spenta non torna accesa da sola), riallinea `riga.ordina` e
  restituisce `righeMotore` (`{ aggiunte, rimosse, riattivate, spente }`), `righeCambiate`
  (`azione: "rigenerata"`), `migrazioniRighe` (`{ [idVecchio]: idNuovo }`, persistito anche
  nella home corrente), `righeMotoreNonRispettate` e `righeOrfane` (escluse
  le righe agente rimosse esplicitamente con `riga.togli`).
- **Id sconosciuti (`400`)**: `prendiRiga`
  ([`src/cura/risoluzione.js:181-189`](../src/cura/risoluzione.js#L181-L189)) rifiuta
  qualunque `rowId` sconosciuto in `riga.ordina`, `riga.stato`, `riga.rinomina` (e nelle altre
  operazioni) con `400 richiesta_non_valida`:
  `«Riga sconosciuta per <op>: <rowId>. Rileggi GET /rows e riprova.»` — niente «scivola in fondo».
- **Compatibilità**: `isHeroCatalogId`
  ([`src/catalog/registry.js:336-346`](../src/catalog/registry.js#L336-L346)) riconosce sia
  i nuovi id `[a-f0-9]{10}` sia i vecchi id numerici `\d+` sia `r_.+`. I vecchi id numerici
  delle home esistenti migrano automaticamente alla prima compilazione.
- **Righe dell'agente**: `rowId` ha prefisso `r_` (`r_<nanoid(10)>` per `riga.aggiungi`,
  `r_s<sha1(10)>` per `riga.separa`).
- Quando una riga dichiarata dall'agente torna dal motore, il `catalog_id` è
  `yaca_<rowId>_<medium>` e `nome_fonte` è `'cura'`. Per `riga.semiMotore` (`origine: 'motore'`),
  `catalog_id` resta uguale a `rowId` così `isHeroCatalogId` continua a riconoscerla e la
  riconciliazione non genera migrazioni spurie.

### Come si risolvono le macro in `gruppi` dichiarati

[`src/cura/risoluzione.js`](../src/cura/risoluzione.js) è una **funzione pura** usata sia da
`PUT /cure` (validazione anticipata, senza motore) sia da `POST /compile`. Quindi una cura
accettata in scrittura è strutturalmente identica a quella compilata.

1. Si parte dalle righe del motore della home corrente, più le righe dell'agente riferite
   dalla nuova cura.
2. Primo passaggio: si creano tutte le `riga.aggiungi` (così l'ordine nella lista non invalida
   i riferimenti successivi, incluso `riga.aggiungi` + `riga.unisci` nella stessa richiesta).
3. Secondo passaggio: si applicano le altre operazioni. Le tre macro (`riga.sposta`,
   `riga.unisci`, `riga.separa`) leggono i `semi` e le relative chiavi canoniche (`semiChiavi`,
   es. `movie:603`) già salvati nella home corrente e marcano le righe toccate come
   `dichiarata: true`.
4. Ogni riga dichiarata diventa un elemento di `gruppi`:
   `{ riga: rowId, nome, semi: ["movie:603", ...] }`.
5. **Controlli finali**: nessun seme può apparire in due gruppi dichiarati; ogni riga
   dichiarata ha tra `1` e `20` semi; il totale delle righe non supera `24`.

   - `riga.unisci`, `riga.sposta`, `riga.separa` e `riga.togli` su una riga del motore
     richiedono che quella riga esista nella **home corrente**; altrimenti `PUT /cure`
     risponde `400 richiesta_non_valida`, es.:
     `«Riga sconosciuta per riga.unisci: yaca_680_movie. Rileggi GET /rows e riprova.»`
     ([`src/cura/risoluzione.js:181-189`](../src/cura/risoluzione.js#L181-L189)).
   - Se uno stesso seme finisce in due righe dichiarate: `400 richiesta_non_valida`, es.:
     `«Il seme movie:603 compare in due righe dichiarate: r_a e r_b.»`
     ([`src/cura/risoluzione.js:413-423`](../src/cura/risoluzione.js#L413-L423)).

### Esempio di `PUT /cure` con più operazioni

```json
{
  "expectedVersion": 1,
  "operazioni": [
    { "op": "riga.aggiungi", "rowId": "r_nocturne1", "nome": "Notte noir", "semi": ["movie:278", "tv:1420"] },
    { "op": "riga.sposta", "seme": "movie:603", "da": "auto_scifi", "a": "r_nocturne1" },
    { "op": "riga.unisci", "righe": ["auto_thriller", "auto_crime"], "nome": "Tensione pura" },
    { "op": "riga.separa", "rowId": "auto_dramma", "nome": "Drammi brevi", "semi": ["movie:497", "movie:550"] },
    { "op": "riga.stato", "rowId": "auto_vecchia", "acceso": false },
    { "op": "riga.ordina", "ids": ["r_nocturne1", "auto_thriller"] }
  ]
}
```

I semi «di curiosità» citati da `riga.aggiungi` o `riga.semi` **non sono fatti**: non scrivono
nulla in `WatchHistory`. Durante la compilazione vengono aggiunti solo alla lista `semi` del
payload verso `/scaffali` (con `plays: 1, tipo: 'watched'`), così il motore può costruire la
riga anche per un titolo che l'utente non ha ancora visto
([`src/cura/compila.js:230-241`](../src/cura/compila.js#L230-L241)).

---

## 7. Il ciclo di vita di una compilazione

1. **Scrivere la cura (`PUT /cure`) non tocca la home**: aggiorna solo il documento in `cure`.
2. **Lock per profilo**: le compilazioni dello stesso profilo condividono un lock in memoria
   `compilazioniInCorso` (`owner::profilo`, [`src/cura/compila.js`](../src/cura/compila.js)).
   Una seconda chiamata sovrapposta riceve `409 compilazione_in_corso`.
3. **Budget delle righe automatiche**: le righe dichiarate stanno **sopra** il budget `n` del
   motore, quindi `compila.js` restringe `n` a
   `max(1, min(SCAFFALI_PER_MODALITA, 24 - numeroDichiarate))`
   ([`src/cura/compila.js:245-248`](../src/cura/compila.js#L245-L248)). `gruppi` si invia solo
   se `numeroDichiarate > 0`.
4. **Chiamata sincrona al motore**: `graphClient.scaffali(payload, { timeout: 20000 })`.
5. **In caso di fallimento**: la home corrente buona **non viene toccata**. Si aggiorna solo
   `ultimoTentativo: { il, durataMs, esito: 'errore', errore }` sul documento del profilo
   (visibile in `/state.compilata`, che riporta `esito: 'errore'` + `errore`). Timeout o
   errori di rete / 5xx diventano `503 motore_giu`; risposte senza `scaffali` o rifiuti non
   classificati diventano `500 non_disponibile`.
6. **In caso di successo**: il documento unico del profilo (`HomeCompilata`) viene
   **sovrascritto** con `righe`, `compilataIl`, `durataMs`, `versioni`, `duplicatiRimossi`,
   `migrazioniRighe` e `ultimoTentativo.esito: 'ok'`. L'indice unico `{ owner, profilo }` è
   la rete nel database. **Nessuno storico**: ogni compilazione sostituisce la precedente.

---

## 8. Cosa succede in Stremio

Il ponte unico è [`src/pool/istantanea.js`](../src/pool/istantanea.js).

- **Con `AGENT_API=on` e home corrente compilata presente**:
  - `righeDelGrafo` in [`src/pool/index.js:455-478`](../src/pool/index.js#L455-L478) serve
    direttamente le righe della home: **nessuna chiamata al motore**.
  - `getHeroPool` salta sia la chiamata a `/health` sia `applicaDecadimento`
    ([`src/pool/index.js:900-942`](../src/pool/index.js#L900-L942)): **niente rotazione né
    decadimento giornaliero**.
  - `shelvesResolver` ([`src/stremio/shelvesResolver.js:123-125`](../src/stremio/shelvesResolver.js#L123-L125))
    restituisce `shelvesDaSnapshot(home)`: il manifest dichiara le righe nell'**ordine**
    (`slot = ordine`) e con i **nomi** dati dalla cura o dal motore.
  - `catalogHandler` ([`src/stremio/catalogHandler.js:160-173`](../src/stremio/catalogHandler.js#L160-L173))
    e `hybridServing` ([`src/stremio/hybridServing.js:56-57,169`](../src/stremio/hybridServing.js#L56-L57))
    servono solo i titoli della home corrente (senza riempimento ulteriore).
  - **Righe spente, nascoste o vuote non si dichiarano né si servono** (`righeServibili`,
    [`src/pool/istantanea.js:58-72`](../src/pool/istantanea.js#L58-L72), filtra
    `riga.stato !== 'spenta' && !riga.nascosta`).
  - **Cache**: il token della home (`compilataIl` in ISO) entra nella chiave solo quando esiste
    ([`src/cache/shelfKey.js:87-105,123-127`](../src/cache/shelfKey.js#L87-L105)), evitando
    invalidazioni globali per gli altri profili.
- **Con `AGENT_API` spento oppure senza home compilata**: tutto funziona esattamente come
  prima (nessuna lettura a Mongo, nessuna variazione alle chiavi di cache, rotazione normale).

### 8.1 Scheda meta Tier 1 e cache `meta_v3`

Il percorso veloce Tier 1 (`getDuckDbMetaDetails`,
[`src/indice/duckDbProvider.js:484-514`](../src/indice/duckDbProvider.js#L484-L514)) valorizza
sulla scheda meta gli stessi campi essenziali del ripiego TMDB API:

- `genres`: array di **nomi** (filtrati da `parsedGenres`, non solo `genre_ids`);
- `runtime`: solo per i **film**, forma `"<minuti>m"` (es. `"139m"`) quando `runtime > 0`; per le
  **serie** viene **omesso** perché nel parquet la colonna rappresenta la durata del singolo
  episodio/film e non la durata complessiva;
- `trailers`: `[{ source: item.trailer_key, type: 'Trailer' }]` quando `trailer_key` è presente.

Per invalidare le schede precedenti prive di questi campi, il namespace della cache meta in
[`src/stremio/meta.js:452`](../src/stremio/meta.js#L452) è passato da `meta_v2` a **`meta_v3`**,
registrato come nome di prima classe in
[`src/cache/index.js:32,244`](../src/cache/index.js#L32) (chiave leggibile
`meta_v3_<id>_<mediaType>` sulla stessa istanza `finalMetaCache`).

### 8.2 Anteprima esplicita (`POST /api/configurazione/anteprima`)

L'endpoint accetta **`id` oppure `rowId`** ([`src/api/configurazione.js:160-163`](../src/api/configurazione.js#L160-L163)).
Per id non-preset (`watchlist`, creazioni manuali, righe del grafo), risolve prima la
definizione invece di restituire silenziosamente `total: 0`:

- **Riga spenta o catalogo manuale disattivato** (`rispondiAnteprimaSpenta`,
  [`src/api/configurazione.js:72-135`](../src/api/configurazione.js#L72-L135)): se `id`/`rowId`
  corrisponde a una riga della home corrente (non nel manifest perché `spenta`) o a un
  catalogo manuale disattivato (`enabled: false` / `disabled: true` / `attivo: false`):
  - valida `type` come oggi (`400 richiesta_non_valida` se incoerente);
  - **con titoli salvati**: risponde `200` con **`spenta: true`** al top level e card dai
    `titoli` salvati (cap `PREVIEW_CAP = 20`), arricchite tramite la cache metadati condivisa
    (zero chiamate TMDB);
  - **senza titoli salvati**: risponde **`409`** con errore strutturato
    `{ error: { code: 'riga_spenta', message } }` (non più `404 catalogo_sconosciuto`).
- **Id sconosciuto** (non preset, non nel manifest, non nella home corrente, non catalogo
  manuale disattivato) ⇒ **`404 non_trovato`** (`«Catalogo sconosciuto: <id>.»`).
- **`type` invalido o incoerente**: diverso da `"movie"` / `"series"` oppure incoerente con la
  definizione risolta ⇒ **`400 richiesta_non_valida`** (`«Tipo incoerente per il catalogo <id>: ...»`).
  Per i cataloghi manuali il `type` può essere omesso (usa il tipo dichiarato del catalogo).
- **Flag `anime` su tutte le card**: `formatPreviewResponse`
  ([`src/catalog/previewContract.js:39-101`](../src/catalog/previewContract.js#L39-L101))
  espone **`anime: boolean`** su **ogni card** (righe accese, spente e cataloghi di profilo) e
  imposta `spenta: true` al top level solo quando richiesto.

---

## 9. Limiti dichiarati

Tutti i tetti della cura vivono in un solo file:
[`src/cura/limiti.js:17-30`](../src/cura/limiti.js#L17-L30). Altri tre tetti specifici vivono
nel router HTTP [`src/api/agent/index.js`](../src/api/agent/index.js).

| Limite | Valore | Dove è dichiarato | Perché | Risposta al superamento |
|---|---|---|---|---|
| Righe per profilo | **24** | `LIMITI.RIGHE_PER_PROFILO` | Misura massima del pool di oggi: oltre, la home smette di essere una home | `400 richiesta_non_valida` |
| Nome riga | **32** caratteri | `LIMITI.NOME_RIGA_MAX` | Stessa regola di `NAMING_MAX_CHARS` in [`services/graph/parametri.py:359`](../services/graph/parametri.py#L359) | `400 richiesta_non_valida` |
| Semi per riga | **20** | `LIMITI.SEMI_PER_RIGA_MAX` | Oltre, non è più un tema ma la storia intera | `400 richiesta_non_valida` |
| Operazioni per richiesta | **60** | `LIMITI.OPERAZIONI_PER_RICHIESTA_MAX` | Alzato da 30 (handoff v4 §6) per dare margine a cure curate | `400 richiesta_non_valida` |
| Chiavi in `POST /semi/dettagli` | **100** | `BATCH_DETTAGLI_MAX` ([`src/cura/letture.js:23`](../src/cura/letture.js#L23)) | Lookup batch metadati Tier 1 con cache in memoria | `400 richiesta_non_valida` |
| Voci in `GET /cure/storico` | **50** (default `20`) | `STORICO_MAX_VOCI` ([`src/cura/cura.js:47`](../src/cura/cura.js#L47)) | Storico breve dentro il documento `Cura` | Cappato a 50 |
| Tempo max compilazione | **20 000 ms** | `LIMITI.TEMPO_MASSIMO_COMPILAZIONE_MS` | Oltre, il motore è considerato non raggiungibile | `503 motore_giu` |
| `k` di `GET /neighbors` | **1–100** (default `20`) | `NEIGHBORS_K_MAX` ([`src/api/agent/index.js:446`](../src/api/agent/index.js#L446)) | Coerente con la matrice precalcolata `vicini-top100.npz` | `400 richiesta_non_valida` |
| `stremioAuthKey` | **1024** caratteri | `CHIAVE_STREMIO_MAX` ([`src/api/agent/index.js:36`](../src/api/agent/index.js#L36)) | Evita di inoltrare payload enormi verso Stremio | `400 richiesta_non_valida` |
| `label` in `/auth` | **80** caratteri | `ETICHETTA_MAX` ([`src/api/agent/index.js:37`](../src/api/agent/index.js#L37)) | Etichetta breve leggibile | `400 richiesta_non_valida` |
| Rate limit auth | **20 / 15 min** | `limitatoreAuth` ([`src/api/agent/index.js:46-57`](../src/api/agent/index.js#L46-L57)) | Protegge `/auth` e `/auth/revoke` da abusi verso Stremio | `429 non_disponibile` |

Oltre i tetti della cura **non avviene alcuna scrittura** in database.

---

## 10. Gli errori

Formato unico del repo:

```json
{
  "error": {
    "code": "richiesta_non_valida",
    "message": "Il campo `nome` supera il limite di 32 caratteri."
  }
}
```

Prodotto da `erroreDominio`
([`src/api/middleware/sessione.js:131-138`](../src/api/middleware/sessione.js#L131-L138)) con
la mappa di dominio `STATI` in [`src/cura/errori.js:8-16`](../src/cura/errori.js#L8-L16):

| `code` | HTTP | Quando capita |
|---|---|---|
| `richiesta_non_valida` | `400` | Corpo malformato, campo/operazione sconosciuta, `rowId` non valido, seme o titolo fuori indice, limite superato, `cura.svuota` non esclusiva, `expectedVersion` invalida, `k` fuori `[1, 100]`, 400 dal motore |
| `non_autenticato` | `401` | Cookie/Bearer assenti, token invalido o revocato, `/auth/revoke` chiamato col solo cookie, chiave Stremio rifiutata o priva di account YACA |
| `non_trovato` | `404` | `AGENT_API` spento, profilo inesistente o di altro account, nessuna home compilata o `rowId` inesistente in `/explain`, rotte rimosse (`/istantanee*`) |
| `conflitto_versione` | `409` | `expectedVersion` diversa dalla versione corrente della cura, o due `PUT`/`PATCH /cure` concorrenti; include `versioneAttuale`, `origine`, `aggiornataIl`, `soloId`, `operazioniCambiate` |
| `compilazione_in_corso` | `409` | Un'altra compilazione è già attiva per quel profilo |
| `riga_spenta` | `409` | In `POST /api/configurazione/anteprima` ([`src/api/configurazione.js:90-98`](../src/api/configurazione.js#L90-L98)): riga spenta o catalogo manuale disattivato privo di titoli salvati |
| `non_disponibile` | `429` | Superato il rate limit su `POST /auth` o `POST /auth/revoke` (20 richieste / 15 min) |
| `motore_giu` | `503` | Motore Python irraggiungibile/timeout (> 20 s)/5xx, oppure Stremio irraggiungibile durante `POST /auth` |
| `non_disponibile` | `500` | Errore interno, indice non disponibile, cronologia non disponibile, risposta del motore senza `scaffali` |

---

## 11. Il motore

### 11.1 `gruppi` su `POST /scaffali`

`POST /scaffali` accetta un campo **opzionale** `gruppi`:

```json
{
  "semi": [
    { "key": "movie:603", "tmdbId": 603, "medium": "movie", "plays": 1, "tipo": "loved" },
    { "key": "tv:1399", "tmdbId": 1399, "medium": "series", "plays": 1, "tipo": "watched" }
  ],
  "cap": 60,
  "n": 8,
  "gruppi": [
    { "riga": "r_7", "nome": "Serata con amici", "semi": ["movie:603", "tv:1399"] }
  ]
}
```

Regole di `valida_gruppi` ([`services/graph/servizio.py:133-205`](../services/graph/servizio.py#L133-L205)):

- `riga`: stringa non vuota, opaca, non ripetuta; compone il `catalog_id` `yaca_<riga>_<medium>`.
- `nome`: stringa non vuota, max `NAMING_MAX_CHARS` = **32** caratteri
  ([`services/graph/parametri.py:359`](../services/graph/parametri.py#L359)).
- `semi`: lista non vuota di chiavi canoniche (`movie:<id>` o `tv:<id>`) **presenti nei `semi`
  della richiesta**. Un seme ripetuto dentro lo stesso gruppo si conta una volta; lo stesso seme
  in due gruppi diversi ⇒ errore `400`.
- Chiavi extra nel gruppo ⇒ errore `400`.
- I semi dichiarati **escono dal clustering automatico**; le righe dichiarate nascono con
  `nome_fonte: "cura"`, stanno **sopra** il budget `n` e sono verificate come le altre
  (assegnazione esclusiva dei titoli inclusa).
- **Parità bit-per-bit e semi tipizzati**: i semi tipizzati accettati dalla cura arrivano al
  motore già come chiavi canoniche `movie:<id>` / `tv:<id>` (contratto di `POST /scaffali`
  invariato). Senza `gruppi` (o con `gruppi: []`) `POST /scaffali` restituisce lo stesso
  identico output di prima (`graphClient.scaffali` omette il campo se vuoto).

### 11.2 `POST /spiegazione`

Calcola quanto ciascun seme attiva un titolo candidato sfruttando la linearità del PageRank
personalizzato (`camminata.ppr_multi` batched, una colonna per seme, normalizzata a somma 1).
Nessun artefatto nuovo, nessun sidecar di canali.

> **Definizione onesta** (docstring di `esegui_spiegazione`,
> [`services/graph/servizio.py:1177-1197`](../services/graph/servizio.py#L1177-L1197)): questa
> misura è l'attivazione PPR **prima delle modulazioni di riga** (rarità, qualità, gate del
> profilo). Non è il punteggio finale della riga servita da `/scaffali`.

**Esempio di richiesta**

```json
{
  "semi": [
    { "key": "movie:603", "tmdbId": 603, "medium": "movie", "plays": 1 },
    { "key": "tv:1399", "tmdbId": 1399, "medium": "series", "plays": 1 }
  ],
  "candidato": { "key": "movie:27205", "tmdbId": 27205, "medium": "movie" }
}
```

**Esempio di risposta `200`**

```json
{
  "ok": true,
  "punteggio": 0.01842,
  "contributi": [
    { "key": "movie:603", "tmdbId": 603, "peso": 1.0, "attivazione": 0.0312, "contributo": 0.0156 },
    { "key": "tv:1399", "tmdbId": 1399, "peso": 1.0, "attivazione": 0.00564, "contributo": 0.00282 }
  ],
  "versioni": {
    "artefatto": "a1b2c3d4",
    "ricetta": "e5f60718"
  }
}
```

- `contributo = (peso / Σ pesi) * attivazione`; `punteggio = Σ contributi`.
- Ordinamento deterministico per `(-contributo, key)`.
- Costo misurato sul grafo reale (riga da 9 semi): ~**120 ms** (mediana su 5 esecuzioni dopo
  warmup).
- Errori `400` in italiano su `semi` vuota/non lista, chiavi non ammesse, `candidato` o seme
  mancante/fuori canone; `503` se la matrice di transizione non è disponibile.

---

## 12. Dove sta cosa

| Area | File | Test principali |
|---|---|---|
| Rotte `/api/agent/v1` | [`src/api/agent/index.js`](../src/api/agent/index.js) | [`tests/agentAuthTicket07.test.js`](../tests/agentAuthTicket07.test.js), [`tests/bearerTicket08.test.js`](../tests/bearerTicket08.test.js), [`tests/agentSegnaliTicket18.test.js`](../tests/agentSegnaliTicket18.test.js), [`tests/agentSpiegazioniTicket23.test.js`](../tests/agentSpiegazioniTicket23.test.js) |
| Token e middleware Bearer | [`src/api/middleware/sessione.js`](../src/api/middleware/sessione.js), [`src/models/AgentToken.js`](../src/models/AgentToken.js) | [`tests/agentAuthTicket07.test.js`](../tests/agentAuthTicket07.test.js), [`tests/bearerTicket08.test.js`](../tests/bearerTicket08.test.js) |
| Porta modulo cura | [`src/cura/index.js`](../src/cura/index.js) | [`tests/curaModulo.test.js`](../tests/curaModulo.test.js) |
| Limiti dichiarati | [`src/cura/limiti.js`](../src/cura/limiti.js) | [`tests/curaModulo.test.js`](../tests/curaModulo.test.js) |
| Errori di dominio | [`src/cura/errori.js`](../src/cura/errori.js) | [`tests/curaModulo.test.js`](../tests/curaModulo.test.js) |
| Verifica proprietà profilo | [`src/cura/contesto.js`](../src/cura/contesto.js) | [`tests/curaModulo.test.js`](../tests/curaModulo.test.js) |
| Versioni in testa alle risposte | [`src/cura/versioni.js`](../src/cura/versioni.js) | [`tests/curaModulo.test.js`](../tests/curaModulo.test.js) |
| Operazioni (lista chiusa, 12 op incl. `riga.nascondi`) | [`src/cura/operazioni.js`](../src/cura/operazioni.js) | [`tests/curaModulo.test.js`](../tests/curaModulo.test.js), [`tests/v5RigheEAnteprima.test.js`](../tests/v5RigheEAnteprima.test.js) |
| Risoluzione in `gruppi` | [`src/cura/risoluzione.js`](../src/cura/risoluzione.js) | [`tests/curaModulo.test.js`](../tests/curaModulo.test.js), [`tests/v5RigheEAnteprima.test.js`](../tests/v5RigheEAnteprima.test.js) |
| Lettura/scrittura/delta cura, storico | [`src/cura/cura.js`](../src/cura/cura.js), [`src/cura/models/Cura.js`](../src/cura/models/Cura.js) | [`tests/curaModulo.test.js`](../tests/curaModulo.test.js), [`tests/versioneECuraDeltaV4.test.js`](../tests/versioneECuraDeltaV4.test.js) |
| Compilazione, lock, home corrente (sovrascrittura, nessuno storico) e migrazione `istantanee`→`homecompilate` | [`src/cura/compila.js`](../src/cura/compila.js), [`src/cura/models/HomeCompilata.js`](../src/cura/models/HomeCompilata.js), [`scripts/migra-home-compilata.js`](../scripts/migra-home-compilata.js) | [`tests/curaModulo.test.js`](../tests/curaModulo.test.js), [`tests/rowidStabili.test.js`](../tests/rowidStabili.test.js), [`tests/dedupSemiMotore.test.js`](../tests/dedupSemiMotore.test.js), [`tests/lineageEAddendumV4.test.js`](../tests/lineageEAddendumV4.test.js), [`tests/v5RigheEAnteprima.test.js`](../tests/v5RigheEAnteprima.test.js), [`tests/migraHomeCompilata.test.js`](../tests/migraHomeCompilata.test.js) |
| Costruzione righe, dedup, metriche, lineage | [`src/cura/istantanea.js`](../src/cura/istantanea.js) | [`tests/curaModulo.test.js`](../tests/curaModulo.test.js), [`tests/rowidStabili.test.js`](../tests/rowidStabili.test.js), [`tests/dedupSemiMotore.test.js`](../tests/dedupSemiMotore.test.js), [`tests/lineageEAddendumV4.test.js`](../tests/lineageEAddendumV4.test.js) |
| Cataloghi manuali («creazioni») | [`src/profile/cataloghiManuali.js`](../src/profile/cataloghiManuali.js), [`src/stremio/CatalogRouter.js`](../src/stremio/CatalogRouter.js) | [`tests/cataloghiManuali.test.js`](../tests/cataloghiManuali.test.js) |
| Letture (`/state`, `/seeds`, `/rows`, `/semi/dettagli`, `titoliDettagli`, `anteprimabile`) | [`src/cura/letture.js`](../src/cura/letture.js), [`src/cura/semi.js`](../src/cura/semi.js) | [`tests/curaModulo.test.js`](../tests/curaModulo.test.js), [`tests/semiMedium.test.js`](../tests/semiMedium.test.js), [`tests/v4MetadatiSemiLetture.test.js`](../tests/v4MetadatiSemiLetture.test.js), [`tests/v5RigheEAnteprima.test.js`](../tests/v5RigheEAnteprima.test.js) |
| Ricerca titoli (film+serie, forma unica, cache) | [`src/api/ricerca.js`](../src/api/ricerca.js), [`src/ricerca/door.js`](../src/ricerca/door.js), [`src/ricerca/registry.js`](../src/ricerca/registry.js), [`src/ricerca/fusione.js`](../src/ricerca/fusione.js) | [`tests/ricercaTitoliTicket03.test.js`](../tests/ricercaTitoliTicket03.test.js) |
| Scheda meta Tier 1 e cache | [`src/indice/duckDbProvider.js`](../src/indice/duckDbProvider.js), [`src/stremio/meta.js`](../src/stremio/meta.js), [`src/cache/index.js`](../src/cache/index.js) | [`tests/metaTier1Campi.test.js`](../tests/metaTier1Campi.test.js), [`tests/metaCacheNome.test.js`](../tests/metaCacheNome.test.js) |
| Segnali agente, ignorati/override, libreria, diagnostica, ingest | [`src/library/signals.js`](../src/library/signals.js), [`src/library/diagnostica.js`](../src/library/diagnostica.js), [`src/library/models/ProfileSeedRule.js`](../src/library/models/ProfileSeedRule.js), [`src/library/models/UserLibraryItem.js`](../src/library/models/UserLibraryItem.js), [`src/library/seeds.js`](../src/library/seeds.js), [`src/library/identity.js`](../src/library/identity.js), [`src/library/ingestion/LibrarySyncService.js`](../src/library/ingestion/LibrarySyncService.js), [`src/library/models/WatchHistory.js`](../src/library/models/WatchHistory.js), [`src/library/reader.js`](../src/library/reader.js) | [`tests/agentSegnaliTicket18.test.js`](../tests/agentSegnaliTicket18.test.js), [`tests/tipoDelSemeDichiarato.test.js`](../tests/tipoDelSemeDichiarato.test.js), [`tests/watchHistoryPerMedium.test.js`](../tests/watchHistoryPerMedium.test.js), [`tests/v4SemiIgnoraOverrideLibreria.test.js`](../tests/v4SemiIgnoraOverrideLibreria.test.js), [`tests/v5LibreriaOverrideSospette.test.js`](../tests/v5LibreriaOverrideSospette.test.js) |
| Profili-persone, duplica, leve | [`src/profile/tipo.js`](../src/profile/tipo.js), [`src/profile/anagrafica.js`](../src/profile/anagrafica.js), [`src/api/profilo.js`](../src/api/profilo.js) | [`tests/anagraficaProfili.test.js`](../tests/anagraficaProfili.test.js), [`tests/v5LibreriaOverrideSospette.test.js`](../tests/v5LibreriaOverrideSospette.test.js) |
| Account Stremio: addon (§1) | [`src/stremio/accountApi.js`](../src/stremio/accountApi.js), [`src/stremio/gestioneAddon.js`](../src/stremio/gestioneAddon.js), [`src/stremio/snapshotStremio.js`](../src/stremio/snapshotStremio.js), [`src/models/StremioSnapshot.js`](../src/models/StremioSnapshot.js), [`src/api/agent/stremio.js`](../src/api/agent/stremio.js) | [`tests/stremioV6Addon.test.js`](../tests/stremioV6Addon.test.js) |
| Account Stremio: libreria Datastore (§2) | [`src/stremio/libreriaStremio.js`](../src/stremio/libreriaStremio.js), [`src/api/agent/stremio.js`](../src/api/agent/stremio.js) | [`tests/stremioV6Libreria.test.js`](../tests/stremioV6Libreria.test.js) |
| Account Stremio: sotto-profili (§3) | [`src/stremio/profiliStremio.js`](../src/stremio/profiliStremio.js), [`src/profile/anagrafica.js`](../src/profile/anagrafica.js) (`impostaProfiloStremio`) | [`tests/stremioV6Profili.test.js`](../tests/stremioV6Profili.test.js) |
| Anteprima cataloghi (anche spente) e `anime` nelle card | [`src/api/configurazione.js`](../src/api/configurazione.js), [`src/catalog/previewContract.js`](../src/catalog/previewContract.js) | [`tests/cataloghiManuali.test.js`](../tests/cataloghiManuali.test.js), [`tests/shelfLivePreview.test.js`](../tests/shelfLivePreview.test.js), [`tests/v5RigheEAnteprima.test.js`](../tests/v5RigheEAnteprima.test.js) |
| Home corrente servita a Stremio | [`src/pool/istantanea.js`](../src/pool/istantanea.js), [`src/pool/index.js`](../src/pool/index.js), [`src/stremio/shelvesResolver.js`](../src/stremio/shelvesResolver.js), [`src/stremio/catalogHandler.js`](../src/stremio/catalogHandler.js), [`src/stremio/hybridServing.js`](../src/stremio/hybridServing.js) | [`tests/istantaneaHomePool.test.js`](../tests/istantaneaHomePool.test.js), [`tests/istantaneaManifestCatalogo.test.js`](../tests/istantaneaManifestCatalogo.test.js) |
| Chiave cache con token della home | [`src/cache/shelfKey.js`](../src/cache/shelfKey.js) | [`tests/istantaneaHomePool.test.js`](../tests/istantaneaHomePool.test.js) |
| Client HTTP grafo | [`src/clients/graphClient.js`](../src/clients/graphClient.js) | [`tests/graphClientGruppi.test.js`](../tests/graphClientGruppi.test.js), [`tests/graphClientSpiegazione.test.js`](../tests/graphClientSpiegazione.test.js) |
| Motore Python (`gruppi`, `/spiegazione`, `catalog_id` stabili) | [`services/graph/servizio.py`](../services/graph/servizio.py), [`services/graph/interessi.py`](../services/graph/interessi.py), [`services/graph/parametri.py`](../services/graph/parametri.py) | [`services/graph/tests/test_gruppi_dichiarati.py`](../services/graph/tests/test_gruppi_dichiarati.py), [`services/graph/tests/test_spiegazione.py`](../services/graph/tests/test_spiegazione.py), [`services/graph/tests/test_servizio_scaffali.py`](../services/graph/tests/test_servizio_scaffali.py), [`services/graph/tests/test_vicini.py`](../services/graph/tests/test_vicini.py), [`services/graph/tests/test_rowid_stabili.py`](../services/graph/tests/test_rowid_stabili.py) |

---

## 13. Cosa non c'è (e perché)

- **Canali / sidecar per la spiegazione** (es. «affinità», «keyword», «saga»): esclusi nella
  decisione di prodotto del 23/12/2026 (ticket 19). Servirebbe un artefatto offline dedicato
  costruito in fase di build solo per appiccicare un'etichetta; i contributi PPR per seme
  sfruttano la linearità già presente in `ppr_multi` senza nuovi artefatti.
- **`POST /explain` basato sui canali**: di conseguenza, `/explain` espone solo i contributi
  per seme e dichiara apertamente che precedono le modulazioni di riga.
- **LLM dentro YACA**: YACA resta un addon deterministico con API tipizzate e verificate. La
  chat, il ragionamento e l'approvazione umana vivono nell'app esterna.
- **UI dell'agente dentro il frontend YACA**: la SPA continua a usare il cookie `yaca_session`
  per la configurazione standard; l'agente ha la sua interfaccia separata.
- **Trakt dentro questa mappa**: fuori perimetro della spec `cura-e-api` (la sync esterna di
  questa superficie riguarda i fatti Stremio e quelli con `source: 'agent'`; eventuali vecchi
  documenti `source: 'trakt'` vengono semplicemente etichettati `'manuale'` in `/seeds`).
