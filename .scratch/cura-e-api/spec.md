# Spec — Cura della home e API per un'app esterna

Stato: bozza di lavoro (23/12/2026). Le decisioni di prodotto sono chiuse (grilling del 23/12); le
**forme tecniche** ancora aperte vivono nei ticket di [`issues/`](issues/) e sono marcate **DA
DECIDERE**.

## 1. Il problema

YACA ha una home che il motore calcola da solo: dai semi dell'utente (i titoli con un segnale)
ricava i vicini, verifica, nomina, sceglie, assegna i titoli in modo esclusivo, e ogni giorno ne
ruota una parte in Stremio. Non c'è modo, da fuori, di **chiedere** una home diversa: né di
rinominare una riga, né di spegnerne una, né di dire «questa riga parla di questi film».
E non c'è modo di far parlare con YACA un'app esterna: le rotte esistono solo con la sessione a
cookie del frontend.

Il desiderio: un'**app proprietaria** (chat + agente, con HITL lato app) che **costruisca il
profilo** — scelga cosa mostrare, crei gruppi di semi, liste ad hoc, inietti semi e segnali — e
che veda il risultato **in Stremio**, dove si guardano i film.

## 2. Il modello: cura, compilazione, istantanea

Tre oggetti, tre verbi.

- **Cura** — le istruzioni dell'agente per un profilo: rinomina questa riga, spegni quella,
  riordina, aggiungi una riga con questi semi, togli un seme da un gruppo. Scriverla **non tocca
  la home**. Una per `(owner, profilo)`.
- **Compilazione** — l'atto esplicito (`compile`). Chiama il motore con i semi del profilo e le
  istruzioni della cura; il motore calcola, verifica, assegna i titoli; il risultato è
  l'istantanea. Può fallire senza rovinare quella viva.
- **Istantanea** — le righe **con i titoli dentro**, cioè la home. È ciò che `src/pool` serve e
  che il manifest dichiara. **Una sola viva per profilo**; le precedenti restano (si può tornare
  indietro).

Regole:

- **La cura modifica, non sostituisce**: quello che l'agente non nomina resta, com'era al momento
  della compilazione (righe del motore comprese).
- **Fermo immagine**: guardare un film nuovo non cambia la home curata. `/state` dice quanti
  segnali nuovi sono arrivati dopo la compilazione; si ricompila quando si vuole.
- **Niente rotazione** sull'istantanea: la compilazione decide righe **e** cosa dichiara il
  manifest. Sui profili non curati la rotazione di oggi resta.
- **Nessuna chiamata al motore sul percorso di lettura** quando l'istantanea esiste: la home è
  veloce e stabile.
- `shelfKey` include l'id dell'istantanea — **solo** quando esiste e solo con il flag acceso,
  come fa `modo` oggi: nessuna invalidazione globale per gli altri.
- Non serve più `clusterId = sha1(membri)`: non c'è deriva da inseguire, non ci sono orfani.

## 3. I profili tornano persone

Oggi (`MODI_ABILITATI=1`, in produzione) i profili **sono** le modalità: una casella per ciascuna
di `generale, film, serie, anime, bambini`, e i profili-come-persone non esistono.

Modello nuovo:

- **Più profili per account**, ognuno di tipo `generale | anime | bambini`.
- `film` e `serie` non sono più caselle: il tipo `generale` serve **entrambi i medium**, come
  faceva YACA prima delle modalità.
- Il tipo è la sorgente delle leve (`derivaLeve`), non un flag: `MODI_ABILITATI` sparisce.
- **Nessuna migrazione**: il db si pulisce. I test che difendono le cinque modalità si riscrivono;
  il resto deve restare verde.
- **Per l'API il profilo è una scatola chiusa**: si riceve un `profileId` e non si guarda dentro.

La forma esatta del modello è chiusa in [ticket 01](issues/01-il-profilo-torna-persona.md):

- **Il profilo è una persona intera**: storia, watchlist, cursori, cataloghi attivi, cura e
  istantanea. L'account tiene credenziali, lingua, regione, `addonUuid`, `activeProfileId`.
- `tipo: 'generale' | 'anime' | 'bambini'` esplicito e **modificabile**: cambiarlo butta
  l'istantanea viva, la cura resta.
- **Un account nuovo nasce con un profilo «Generale»**; id `nanoid` opachi (via `global`).
- **Un addon solo per account**: l'URL non cambia, il profilo attivo decide cosa Stremio serve.
- La storia è **per profilo**; la sincronizzazione Stremio scrive **a tutti i profili**
  (fan-out), con un documento per (titolo, profilo) e contatori `$max`. Trakt fuori dal progetto.

## 4. L'accesso

- `POST /api/agent/v1/auth` — body `{ stremioAuthKey, label? }`. YACA **verifica la chiave
  contro Stremio** (non si fida della stringa), trova l'account, conia il token. **Non crea
  account** su una chiave inventata.
- Token: `crypto.randomBytes(32).toString('base64url')`; in chiaro esiste **solo nella risposta**.
  In Mongo `agenttokens`: `sha256(token)`, `{ userId, label, createdAt, lastUsedAt, revokedAt }`.
  `lastUsedAt` a bassa frequenza (60 s).
- `POST /api/agent/v1/auth/revoke` — revoca il token corrente.
- **Bearer accettato dalle rotte esistenti**: `richiedeSessione` (o un gemello) accetta
  `Authorization: Bearer …` oltre al cookie, e mette sempre `req.utenteId`. Un solo posto per
  l'identità: la lezione dell'IDOR di `sessione.js` non si tocca.
- **Mai** `userId`/`userHandle` in query o body come identità.
- Errori nel formato del repo: `{ error: { code, message } }`; codici: `non_autenticato`,
  `non_trovato`, `richiesta_non_valida`, `conflitto_versione`, `motore_giu`, `non_disponibile`.
- Rate limit sulle rotte di auth (`express-rate-limit` c'è già).

## 5. La superficie API

**Con Bearer, rotte esistenti** (nessuna nuova): `/api/profilo` (profilo attivo, cataloghi,
libreria, visti, sincronizzazione, aggiorna), `/api/configurazione`, `/api/ricerca`.

**Nuove, sotto `/api/agent/v1`** (dietro `AGENT_API=on`; spento ⇒ 404 come oggi):

| rotta | cosa fa |
|---|---|
| `POST /auth`, `POST /auth/revoke` | token proprietario |
| `GET /state` | **lo stato compatto**: profilo, tipo, quanti semi, i gruppi con i nomi, le righe con nome e stato, la cura in atto, quando è stata compilata, quanti segnali nuovi dopo |
| `GET /seeds` | dettaglio semi (peso, data), a richiesta |
| `GET /rows` | righe dell'istantanea viva con i titoli, a richiesta |
| `GET /cure`, `PUT /cure` | leggere e scrivere le istruzioni (lista chiusa di operazioni, ticket 12) |
| `POST /compile` | compila **sincrona**: chiama il motore, produce l'istantanea, la mette online |
| `GET /istantanee` | le compilazioni (ultime 10), per tornare indietro |
| `POST /signals`, `DELETE /signals` | fatti scritti dall'agente, etichettati |

Ogni risposta porta in testa le versioni: `{ versioni: { artefatto, ricetta, istantanea } }` (i
nomi veri del `/health` del grafo, non `graph`/`dataset`).

La forma di `/state` è chiusa in [ticket 09](issues/09-lo-stato-compatto.md): profilo, semi per
segnale più forte, righe con nome/ordine/stato/origine, cura, compilata, `segnaliDopo` come
**numero**. Nomi in italiano; i membri delle righe e l'elenco dei semi stanno nelle rotte di
dettaglio.

## 6. Il motore: «questi semi sono una riga»

- Ingresso nuovo (in `servizio.py`, stessa validazione/forma di `/scaffali` per ciò che serve):
  il chiamante dichiara **gruppi di semi** — «questi semi sono una riga, si chiama così» — e il
  motore li toglie dal clustering automatico e calcola quelle righe **come le altre**: verifica,
  nomi, assegnazione esclusiva dei titoli, in un solo giro.
- **Obbligo di parità**: a parità di ingressi di oggi, `/scaffali` resta identico **bit-per-bit**.
  Test in `services/graph/tests/`.
- Nessuna duplicazione della logica di clustering: si estrae una funzione pura riusata da
  `/scaffali` e dal nuovo ingresso, con la parità come rete.
- Il motore **non conosce** cura, istantanea, agente.

La forma dell'ingresso è chiusa in [ticket 10](issues/10-il-motore-accetta-una-riga.md): un campo
`gruppi: [{ riga, nome, semi: [chiavi] }]` su `POST /scaffali`; i semi dichiarati **escono dal
clustering automatico**; `catalog_id = yaca_<riga>_<medium>`; le righe dichiarate stanno **sopra**
il budget `n`; senza `gruppi` tutto identico bit-per-bit.

## 7. Fatti e segnali

- L'agente scrive **tutto**: cronologia, segnali (`loved | liked | negative | watched`),
  watchlist.
- Ogni scrittura porta `source: "agent"`, si vede come tale in app e si può disfare.
- Conflitto con la sincronizzazione: **vince il segnale più forte** (regola esistente in
  `ProfileBuilder.syncStremioData`; dal ticket 22 la scala è una sola, `PRECEDENZA_SEGNALE` in
  `src/library/signals.js`, importata da `ProfileBuilder`). La sincronizzazione non
  cancella: **fonde**.
- I semi «di curiosità» dentro una riga **non** sono fatti: sono input della cura, e non scrivono
  nulla nella storia.

## 8. Limiti dichiarati

- Righe per profilo: **24** (la misura del pool di oggi).
- Nome riga: **32 caratteri** (regola scritta in `parametri.py`).
- Semi per riga e modifiche per richiesta: **DA DECIDERE** in
  [ticket 15](issues/15-limiti-dichiarati.md).
- Oltre il tetto: `richiesta_non_valida` con il limite toccato nel messaggio.

## 9. Cosa cambia nel prodotto

- Il **manifest** dichiara le righe dell'istantanea, nell'ordine dato, con i nomi dati; i
  **cataloghi** le servono. La regola esistente resta: **uno scaffale senza titoli non si
  dichiara**.
- Su un profilo curato **non** c'è rotazione giornaliera.
- Su un profilo non curato (o senza cura) **tutto è come oggi**.
- La UI di YACA non cambia: continua col cookie.

## 10. Ordine dei lavori

1. **Profili** (ticket 01–06): multi-profilo per account, tipi `generale | anime | bambini`, via
   le cinque modalità e `MODI_ABILITATI`; tabula rasa del db; home automatica invariata.
2. **Token + Bearer** (07–08), stato compatto (09).
3. **Motore**: ingresso «questi semi sono una riga» (10–11), con la parità.
4. **Cura + compilazione + istantanea** (12–15).
5. **Manifest e cataloghi** (16–17): l'istantanea diventa la home.
6. **Fatti dell'agente** (18).
7. **Dopo** (19): spiegazioni. **Chiusura** (20): distillato nei `docs/`.

## 11. Accettazione

1. Profili: più profili per account, tipi `generale | anime | bambini`; niente `film`/`serie`;
   home automatica identica a prima del refactor (a parità di semi).
2. Auth: `/auth` con chiave Stremio valida conia un token; chiave inventata ⇒ rifiuto, nessun
   account creato; token revocato ⇒ 401; **`userHandle` da solo non autorizza nulla**.
3. Isolamento: il token di A non legge né scrive nulla di B.
4. Bearer sulle rotte esistenti: `/api/profilo` risponde con Bearer come con il cookie.
5. Motore: `/scaffali` bit-per-bit identico a parità di ingressi; una riga dichiarata nasce
   verificata, senza titoli in due righe.
6. Cura: scrivere la cura non cambia la home; `compile` sì; una compilazione fallita lascia viva
   la precedente; tornare a un'istantanea vecchia funziona.
7. Fermo: guardare un film nuovo non cambia la home curata; `/state` dice quanti segnali nuovi
   sono arrivati dopo la compilazione.
8. Stremio: il manifest dichiara le righe dell'istantanea, nell'ordine dato, con i nomi dati;
   nessuna rotazione su quel profilo.
9. Limiti: oltre il tetto ⇒ errore chiaro, nessuna scrittura.
10. Regressione: `npm test` verde; `pytest services/graph/tests` verde; `AGENT_API` spento ⇒
    comportamento di oggi.
