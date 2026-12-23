# Cura della home e API dell'agente esterno

Questo documento raccoglie **le regole che valgono ancora** della mappa `cura-e-api`
(ticket 01–18, 21–22): il contratto di `/api/agent/v1`, il token proprietario, la cura /
compilazione / istantanea, il campo `gruppi` del motore, i limiti dichiarati e la tabella
degli errori. La storia del perché sta in `.scratch/cura-e-api/` (`map.md`, `spec.md`,
`issues/`); qui c'è il codice **com'è adesso**.

---

## 1. I confini

| Modulo | Cosa possiede | Porta pubblica |
|---|---|---|
| [`src/cura/`](../src/cura/) | Cura (istruzioni), istantanea (la home con i titoli), limiti, risoluzione in gruppi | [`src/cura/index.js`](../src/cura/index.js) |
| [`src/api/agent/index.js`](../src/api/agent/index.js) | Le rotte `/api/agent/v1` e il token dell'agente (`agenttokens`) | router Express |
| [`src/library/`](../src/library/) | I fatti: cronologia, segnali (`source: 'agent'`), la **scala di precedenza** dei segnali e le etichette di provenienza | [`src/library/index.js`](../src/library/index.js) |
| [`src/pool/istantanea.js`](../src/pool/istantanea.js) | Il ponte fra l'istantanea viva e la home servita a Stremio | `leggiIstantaneaViva`, `shelvesDaSnapshot` |
| [`services/graph/`](../services/graph/) | Il motore: riceve semi e `gruppi`, restituisce scaffali; spiega un titolo per seme. **Non conosce** cura, istantanea, agente | `POST /scaffali`, `POST /spiegazione` |

Regola di ferro: il profilo è una **scatola chiusa** per l'API — arriva un `profileId` e la
proprietà si verifica sempre contro l'account della sessione
([`src/cura/contesto.js:23-65`](../src/cura/contesto.js#L23-L65)); un `profileId` di un altro
account è `404 non_trovato`.

---

## 2. L'accesso: token proprietario e Bearer

- **Il flag**: `AGENT_API=on` monta il router
  ([`index.js:178-180`](../index.js#L178-L180)); spento, ogni rotta sotto `/api/agent/v1`
  risponde `404 non_trovato` ([`src/api/agent/index.js:57-63`](../src/api/agent/index.js#L57-L63)).
- **`POST /auth`** — body `{ stremioAuthKey, label? }`: YACA **verifica la chiave contro
  Stremio** (`GetUser`, [`src/api/agent/index.js:68-88`](../src/api/agent/index.js#L68-L88)) e
  trova l'account già esistente. **Non crea account**: chiave valida ma nessun account YACA ⇒
  `401 non_autenticato`. La password di Stremio non entra mai in YACA; la chiave di Stremio
  non è mai la credenziale delle chiamate.
- **Il token**: `crypto.randomBytes(32).toString('base64url')`, in chiaro **solo nella
  risposta** di `/auth`. In Mongo (`agenttokens`) si salva `sha256(token)` con
  `{ userId, label, createdAt, lastUsedAt, revokedAt }`; `lastUsedAt` si aggiorna al massimo
  ogni 60 s ([`src/api/middleware/sessione.js:34`](../src/api/middleware/sessione.js#L34)).
- **`POST /auth/revoke`** — revoca il token che ha autenticato la richiesta
  ([`src/api/agent/index.js:165-180`](../src/api/agent/index.js#L165-L180)).
- **Bearer su tutto** — `richiedeSessione`
  ([`src/api/middleware/sessione.js:108-129`](../src/api/middleware/sessione.js#L108-L129))
  accetta `Authorization: Bearer …` **oltre** al cookie del frontend, verifica l'hash in
  `agenttokens` (token revocato ⇒ `401`) e mette sempre `req.utenteId`: un solo posto per
  l'identità. Lo stesso middleware protegge `/api/profilo`, `/api/configurazione`,
  `/api/ricerca` (ticket 08).
- **Mai identità dal client**: nessuna rotta accetta `userId`/`userHandle` in query o body
  come identità. `profileId` sì (è un id opaco), verificato come sopra.
- **Rate limit** sulle due rotte di auth: 20 richieste / 15 minuti ⇒ `429 non_disponibile`
  ([`src/api/agent/index.js:43-54`](../src/api/agent/index.js#L43-L54)).

---

## 3. Cura, compilazione, istantanea

Tre oggetti, tre verbi.

- **Cura** — le istruzioni dell'agente su un profilo. **Scriverla non tocca la home**: non
  chiama il motore e non crea istantanee; verifica solo che i semi nominati esistano
  nell'indice ([`src/cura/cura.js:59-132`](../src/cura/cura.js#L59-L132)). Una per
  `(owner, profilo)`.
- **Compilazione** — `POST /compile`, **sincrona**: chiama il motore con i semi del profilo e
  i gruppi della cura, produce l'istantanea e la mette online
  ([`src/cura/compila.js:150-298`](../src/cura/compila.js#L150-L298)). Una alla volta per
  profilo (lock in memoria + indice parziale unico sulla viva): la seconda è
  `409 compilazione_in_corso`. Una compilazione fallita **non** tocca la viva precedente:
  resta un documento `esito: 'errore'` (senza righe) che `/state` mostra come ultimo tentativo.
- **Istantanea** — le righe **con i titoli dentro**, cioè la home. **Una sola viva per
  profilo** (indice parziale unico `{ owner, profilo }` con `viva: true`,
  [`src/cura/models/Istantanea.js:52-56`](../src/cura/models/Istantanea.js#L52-L56)). Le
  precedenti restano: si può tornare indietro con `POST /istantanee/:id/attiva`; le ultime
  **10** si conservano ([`src/cura/limiti.js:17-30`](../src/cura/limiti.js#L17-L30)).

Regole che valgono sempre:

- **La cura modifica, non sostituisce**: quello che l'agente non nomina resta com'era alla
  compilazione (righe del motore comprese).
- **Fermo immagine**: guardare un film nuovo non cambia la home curata. `/state` dice quanti
  segnali sono arrivati dopo la compilazione (`segnaliDopo`, un **numero**).
- **Niente rotazione** sull'istantanea: quando esiste (e con `AGENT_API=on`) manifest e
  cataloghi servono le righe dell'istantanea, nell'ordine dato, con i nomi dati.
- **Nessuna chiamata al motore sul percorso di lettura** quando l'istantanea esiste: `/state`,
  `/seeds`, `/rows`, `/istantanee` leggono Mongo e l'indice.
- **Cache**: l'id dell'istantanea entra nella chiave degli scaffali **solo** quando esiste
  ([`src/cache/shelfKey.js:83-102`](../src/cache/shelfKey.js#L83-L102)); senza istantanea la
  chiave è quella di sempre — nessuna invalidazione globale.
- **Il tetto delle 24 righe** si applica in [`src/cura/istantanea.js:50-122`](../src/cura/istantanea.js#L50-L122):
  le righe dichiarate stanno sopra il budget, le automatiche sotto; il motore non manda
  scaffali senza titoli, e qui la regola si difende comunque.

### 3.1 La lista chiusa delle operazioni

Il campo discriminante è `op`; ogni operazione ammette **solo** i campi elencati
([`src/cura/operazioni.js:20-45`](../src/cura/operazioni.js#L20-L45)). Un campo di troppo o
un'operazione sconosciuta ⇒ `400 richiesta_non_valida`.

| `op` | Campi | Effetto |
|---|---|---|
| `riga.rinomina` | `rowId`, `nome` | Cambia il nome di una riga (anche del motore) |
| `riga.stato` | `rowId`, `acceso` (booleano) | Accende/spegne una riga |
| `riga.ordina` | `ids` | Ordine esplicito delle righe |
| `riga.aggiungi` | `rowId?`, `nome`, `semi` | Riga nuova dalla cura (`rowId` `r_…`, altrimenti generato) |
| `riga.togli` | `rowId` | Toglie una riga dalla home |
| `riga.semi` | `rowId`, `aggiungi?`, `togli?` | Cambia i semi di una riga |
| `riga.sposta` | `seme`, `da`, `a` | Macro: sposta un seme da una riga a un'altra |
| `riga.unisci` | `righe` (due id), `nome` | Macro: fonde due righe |
| `riga.separa` | `rowId`, `nome`, `semi` | Macro: estrae dei semi in una riga nuova |
| `cura.svuota` | — | Riporta tutto all'automatico (deve essere l'unica operazione) |

Le tre macro non chiedono nulla di nuovo al motore: si risolvono in **gruppi dichiarati**
(§5) usando i semi dell'istantanea viva. I semi «di curiosità» citati dalla cura non sono
fatti: non scrivono nulla nella cronologia.

---

## 4. La superficie `/api/agent/v1`

Le risposte di cura e di lettura (`/state`, `/seeds`, `/rows`, `/cure`, `/compile`,
`/istantanee`, `/istantanee/:id/attiva`) portano in testa `versioni: { artefatto, ricetta }`
più `istantanea` (l'id della viva) quando esiste
([`src/cura/versioni.js:15-23`](../src/cura/versioni.js#L15-L23)). I nomi sono quelli veri del
`/health` del grafo. `/auth`, `/auth/revoke` e `/signals` non portano `versioni`.

| Rotta | Corpo / query | Risposta |
|---|---|---|
| `POST /auth` | `{ stremioAuthKey, label? }` | `{ token, userId, profiles, activeProfileId }` |
| `POST /auth/revoke` | — | `{ success: true }` |
| `GET /state` | `?profileId` | **lo stato compatto** (sotto) |
| `GET /seeds` | `?profileId` | `{ versioni, semi: [{ tmdbId, titolo, tipo, sorgente, peso, at }] }` |
| `GET /rows` | `?profileId` | `{ versioni, righe: [riga pubblica con i titoli] }` |
| `GET /cure` | `?profileId` | `{ versioni, profileId, versione, operazioni, aggiornataIl }` (senza cura: `versione: 0`, `[]`) |
| `PUT /cure` | `{ operazioni, expectedVersion?, profileId? }` | come `GET /cure`, con la versione nuova |
| `POST /compile` | `?profileId` (o body) | `{ versioni: { …, istantanea }, id, creataIl, durataMs, righe }` |
| `GET /istantanee` | `?profileId` | `{ versioni, profileId, istantanee: [...] }` dalla più recente |
| `POST /istantanee/:id/attiva` | `?profileId` | l'istantanea tornata viva (`id`, `creataIl`, `durataMs`, `righe`) |
| `POST /signals` | `{ profileId?, tmdbId, tipo, at? }` | `{ profileId, tmdbId, tipo, source: 'agent', at }` |
| `DELETE /signals` | `?tmdbId&tipo&profileId` | `{ profileId, tmdbId, tipo, rimosso }` |
| `POST /explain` | `{ profileId?, candidato, rowId?, semi? }` | `{ versioni, punteggio, contributi: [{ tmdbId, titolo, peso, attivazione, contributo }] }` |
| `GET /neighbors` | `?tmdbId&k&medium&profileId` | `{ versioni, titoli: [{ tmdbId, titolo, medium, punteggio }] }` |

Senza `profileId` si parla del **profilo attivo** dell'account (non del primo della lista).
`profileId` viaggia in query (o nel corpo per `PUT /cure`).

**`/state`** (forma chiusa dal ticket 09, [`src/cura/letture.js:71-129`](../src/cura/letture.js#L71-L129)):

```
{ versioni, profilo: { id, nome, tipo, attivo },
  semi: { totale, loved, liked, watched, libreria },      // un seme conta per il suo segnale più forte
  righe: [{ rowId, nome, ordine, origine, semi, stato }], // `semi` è un conteggio
  cura: { versione, operazioni, aggiornataIl },
  compilata: { il, durataMs, esito, errore? } | null,
  segnaliDopo: <numero> }
```

**`/seeds`** — un seme per riga: `tipo` e `peso` vengono dal segnale più forte, e `sorgente`
(`agent` | `stremio` | `manuale`) è la provenienza di **quello stesso segnale**
([`src/library/seeds.js:338-550`](../src/library/seeds.js#L338-L550)). Il titolo si chiede
all'indice esistente. Regola della provenienza: `source: 'agent'` ⇒ `agent`, `'stremio'` ⇒
`stremio`, `'manual'` ⇒ `manuale`; qualunque altra cosa (assente, `'trakt'` di documenti
vecchi) si dichiara `manuale` — non si attribuisce a Stremio un fatto che non è suo
([`src/library/signals.js:66-71`](../src/library/signals.js#L66-L71)).

**`PUT /cure` e `expectedVersion`**: se `expectedVersion` c'è e non è la versione corrente ⇒
`409 conflitto_versione`; due scritture concorrenti, una sola vince (indice unico
`(owner, profilo)` come rete).

**`POST`/`DELETE /signals`** — i fatti scritti dall'agente: `tipo` ∈
`loved | liked | negative | watched`; il medium lo dichiara l'indice; senza `at` il segnale
resta senza data (nessuna età inventata). Vince il segnale più forte **dentro la stessa
sorgente**, e una sorgente non tocca i segnali di un'altra: una sync Stremio successiva
lascia stare quelli dell'agente e viceversa (`source` fa da confine). `DELETE` toglie solo il
segnale dell'agente; se il documento l'aveva creato l'agente e non resta niente, sparisce
anche il documento (così il titolo non risorge come `watched`).

**`/explain` e `/neighbors`** — `POST /explain` risponde a «perché questo titolo è in questa riga?»:
se c'è `rowId`, i semi sono quelli della riga dell'istantanea viva (riga o istantanea
inesistente ⇒ 404); altrimenti si passano `semi` espliciti (senza né l'uno né l'altro ⇒ 400).
`GET /neighbors` è un passaggio su `POST /vicini` del motore: i vicini di un titolo, `k` da 1
a **100** (la matrice è top-100), default 20. Medium e titoli si risolvono dall'indice: se un
titolo non c'è, 400 — il medium non si inventa. La spiegazione sono i **contributi per seme**
(§5.1): nessun «canale» — scelta del grilling del 23/12, niente sidecar.

### 4.1 La scala di precedenza dei segnali (una sola)

`loved 4 > liked 3 > watched 2 > library 1 > negative 0` è definita **una volta sola** in
[`src/library/signals.js:37-43`](../src/library/signals.js#L37-L43) e la importa chiunque ne
abbia bisogno (`ProfileBuilder`, `cura/semi.js`, `library/seeds.js`). Il comportamento della
regola non è cambiato con l'unificazione (ticket 22): è cambiato solo il numero di copie.

---

## 5. Il motore: «questi semi sono una riga»

`POST /scaffali` accetta un campo **opzionale** `gruppi`:

```json
{ "semi": [ … ], "cap": 60, "n": 8,
  "gruppi": [{ "riga": "r_7", "nome": "Serata con amici", "semi": ["movie:603", "tv:1399"] }] }
```

Regole ([`services/graph/servizio.py:129-201`](../services/graph/servizio.py#L129-L201)):

- `riga` è un id **opaco** del chiamante (non vuoto, non ripetuto): compone il `catalog_id`
  `yaca_<riga>_<medium>`;
- `nome` è del chiamante, con lo stesso tetto dei nomi del motore (`NAMING_MAX_CHARS` = 32 in
  [`services/graph/parametri.py:359`](../services/graph/parametri.py#L359));
- `semi` sono **chiavi** (`movie:<id>` o `tv:<id>`) che devono esistere fra i `semi` della
  richiesta; lo stesso seme in due gruppi ⇒ errore; un seme ripetuto dentro un gruppo si conta
  una volta;
- i semi dichiarati **escono dal clustering automatico**, le righe dichiarate stanno **sopra**
  il budget `n` e nascono verificate come le altre (nomi, assegnazione esclusiva dei titoli);
- **senza `gruppi`** (o con lista vuota) `/scaffali` resta identico **bit-per-bit**.

La compilazione manda `gruppi` solo quando la cura ne dichiara almeno uno, e stringe `n` per
non superare le 24 righe del profilo ([`src/cura/compila.js:215-228`](../src/cura/compila.js#L215-L228)).
La parità bit-per-bit è difesa dai test in `services/graph/tests/` (non da questo lato).

### 5.1 Il motore spiega un titolo

`POST /spiegazione` riceve `{ semi: [ … ], candidato: { key? tmdbId?, medium? } }` e
restituisce `{ ok: true, punteggio, contributi: [{ key, tmdbId, peso, attivazione, contributo }],
versioni }`:

- `attivazione` è il PageRank del seme **da solo** sul candidato (una colonna per seme,
  normalizzata a somma 1); `contributo = (peso / Σ pesi) * attivazione`; `punteggio` = somma dei
  contributi;
- **è l'attivazione prima delle modulazioni di riga** (rarità, qualità, gate del profilo): non è
  il punteggio finale della riga, e il docstring lo dice;
- niente camminata nuova: si usano `pesi_semi` e `ppr_multi` che ci sono già;
- costo misurato: ~120 ms su una riga da 9 semi;
- errori 400 in italiano su ingressi invalidi (semi vuoti, chiave sconosciuta, candidato fuori
  canone).

---

## 6. I limiti dichiarati

Tutti in un posto solo: [`src/cura/limiti.js:17-30`](../src/cura/limiti.js#L17-L30). Oltre il
tetto ⇒ `400 richiesta_non_valida` con il limite toccato nel messaggio, e **nessuna scrittura**.

| Limite | Valore | Perché |
|---|---|---|
| Righe per profilo | **24** | la misura del pool di oggi |
| Nome riga | **32** caratteri | la regola di `parametri.py` (`NAMING_MAX_CHARS`) |
| Semi per riga | **20** | oltre, non è più un tema: è la storia intera |
| Operazioni per richiesta | **30** | un riordino ampio, non una riscrittura |
| Istantanee conservate | **10** | per tornare indietro (più la viva) |
| Tempo massimo di compilazione | **20 000 ms** | oltre, il motore è `motore_giu` |

---

## 7. Gli errori

Formato unico del repo: `{ "error": { "code": "...", "message": "..." } }`
([`src/api/middleware/sessione.js:130-137`](../src/api/middleware/sessione.js#L130-L137)).
La tabella stato↔codice vive in [`src/cura/errori.js:8-16`](../src/cura/errori.js#L8-L16).

| `code` | HTTP | Quando |
|---|---|---|
| `non_autenticato` | 401 | senza cookie né Bearer, token revocato, chiave Stremio rifiutata o senza account YACA |
| `non_trovato` | 404 | profilo/istantanea di un altro account o inesistente; rotta spenta (`AGENT_API` off) |
| `richiesta_non_valida` | 400 | corpo malformato, operazione/campo sconosciuto, seme fuori indice, limite superato, riga inesistente |
| `conflitto_versione` | 409 | `expectedVersion` non è la versione corrente (o due `PUT` insieme) |
| `compilazione_in_corso` | 409 | una compilazione (o un ritorno a un'istantanea) è già in corso per quel profilo |
| `motore_giu` | 503 | il motore non risponde entro il tempo massimo o è irraggiungibile / in errore |
| `non_disponibile` | 500 | errore interno, risposta del motore senza scaffali, indice non disponibile; 429 sul rate limit di auth |

---

## 8. Dove sta cosa

| Cosa | Dove | Test |
|---|---|---|
| Rotte `/api/agent/v1` | [`src/api/agent/index.js`](../src/api/agent/index.js) | `tests/agentAuthTicket07.test.js`, `tests/bearerTicket08.test.js`, `tests/agentSegnaliTicket18.test.js` |
| Token e Bearer | [`src/api/middleware/sessione.js`](../src/api/middleware/sessione.js), [`src/models/AgentToken.js`](../src/models/AgentToken.js) | `tests/agentAuthTicket07.test.js` |
| Modulo cura (porta) | [`src/cura/index.js`](../src/cura/index.js) | `tests/curaModulo.test.js` |
| Limiti | [`src/cura/limiti.js`](../src/cura/limiti.js) | `tests/curaModulo.test.js` (i confini 24/32/20/30) |
| Operazioni (lista chiusa) | [`src/cura/operazioni.js`](../src/cura/operazioni.js) | `tests/curaModulo.test.js` |
| Compilazione e ritorno indietro | [`src/cura/compila.js`](../src/cura/compila.js) | `tests/curaModulo.test.js` |
| Righe dell'istantanea | [`src/cura/istantanea.js`](../src/cura/istantanea.js) | `tests/curaModulo.test.js` |
| Letture (`/state`, `/seeds`, `/rows`) | [`src/cura/letture.js`](../src/cura/letture.js) | `tests/curaModulo.test.js` |
| Segnali dell'agente e scala di precedenza | [`src/library/signals.js`](../src/library/signals.js) | `tests/agentSegnaliTicket18.test.js` (ticket 18 e 22) |
| Semi con tipo, peso, sorgente | [`src/library/seeds.js`](../src/library/seeds.js) | `tests/agentSegnaliTicket18.test.js`, `tests/tipoDelSemeDichiarato.test.js` |
| Istantanea servita a Stremio | [`src/pool/istantanea.js`](../src/pool/istantanea.js) | `tests/istantaneaHomePool.test.js`, `tests/istantaneaManifestCatalogo.test.js` |
| `gruppi` nel motore | [`services/graph/servizio.py`](../services/graph/servizio.py), [`services/graph/interessi.py`](../services/graph/interessi.py) | `services/graph/tests/` |
