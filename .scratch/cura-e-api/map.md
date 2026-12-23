# Mappa — Cura della home e API per un'app esterna

## Destination

Un'API HTTP con **token proprietario** che dà a un'**app esterna** (chat + agente; HITL e
interfaccia vivono di là dal confine) **tutto YACA**, e che lascia che l'agente **curi la home**:
lui dà i semi, il motore sceglie i titoli, la cura è un **fermo immagine** che si vede sia
nell'app sia in **Stremio**. Prima di tutto: i profili tornano persone (più profili per account,
tipi `generale | anime | bambini`).

Destination = **il tubo verticale in piedi**: dalla chat a Stremio, su un profilo, con una
modifica sola. La spec del modello sta in [`spec.md`](spec.md).

## Notes

- Nasce da un grilling del 23/12/2026. Le decisioni di prodotto stanno qui (*Decisions so far*) e
  in `spec.md`; i ticket chiudono le **forme tecniche** rimaste aperte.
- Riferimenti: `src/profile/modo.js` (le cinque modalità, `MODI_ABILITATI`), `src/profile/door.js`
  (profilo attivo), `src/pool/index.js` (pool, assegnazione esclusiva, `assigned`),
  `src/cache/shelfKey.js` (`CHIAVE_VERSIONE`, `chiaveCacheScaffali`), `src/api/middleware/sessione.js`
  (identità in un posto solo, IDOR), `src/api/auth/index.js` (`loginHandler`, `apiKeys.stremio`),
  `services/graph/servizio.py` (`/scaffali`, `esegui_scaffali`), `services/graph/interessi.py`
  (`scaffali`, `ruota_pool`).
- Il motore **non conosce** cura, istantanea, agente: riceve semi e gruppi, restituisce righe.
- Il profilo è una **scatola chiusa** per l'API: si riceve un `profileId` e non si guarda dentro.
  È il motivo per cui il refactor dei profili non riscrive l'API.
- Nessuna migrazione: il db si pulisce (non ci sono utenti reali).
- Il nome «ricetta» è occupato (l'impronta congelata del grafo): si dice **cura**.
- Zero dipendenze nuove se non strettamente necessario. Nessuna chiamata LLM dentro YACA.
- Proseguire in italiano.

## Decisions so far

- **Il consumatore è un'app esterna** (chat-first, agente autonomo, HITL lato app). La UI di YACA
  non è il consumatore. *(ticket 07–09)*
- **Il risultato si vede in tutti e due**: anteprima in app, resa reale in Stremio ⇒ **manifest e
  cataloghi entrano nel perimetro**. *(ticket 17)*
- **Ambito: tutto YACA**, non solo la cura. *(ticket 08)*
- **Bearer sulle rotte che già esistono** (`/api/profilo`, `/api/configurazione`, `/api/ricerca`),
  stessa logica, stesso codice; sotto `/api/agent/v1` nasce **solo ciò che oggi non esiste**.
  Una sola implementazione per comportamento, due porte. *(ticket 08)*
- **Primo accesso**: l'app fa il login Stremio per conto suo, manda la chiave **una volta sola** a
  `POST /api/agent/v1/auth`; YACA la **verifica contro Stremio**, trova l'account e conia un
  **token suo** (etichetta, ultimo uso, revoca). La password di Stremio non entra mai in YACA; la
  chiave di Stremio non è mai la credenziale delle chiamate. *(ticket 07)*
- **Titoli**: l'agente dà i **semi**, il motore i **titoli** ⇒ il motore riceve un ingresso nuovo:
  «questi semi sono una riga, si chiama così». *(ticket 10–11)*
- **La cura è un fermo immagine**: sta ferma finché non la si ricompila. I segnali nuovi si
  accumulano da parte. Niente orfani, niente deriva. *(ticket 12–14)*
- **Profili**: da cinque modalità a **più profili per account**, di tipo
  `generale | anime | bambini`. Film e serie spariscono come caselle. Stesso progetto dell'API.
  **Nessuna migrazione**: il db si pulisce. *(ticket 01–06)*
- **La cura modifica, non sostituisce**: quello che l'agente non nomina resta, com'era al momento
  della compilazione. *(ticket 12–16)*
- **L'agente può scrivere tutto**: cronologia, segnali, watchlist. *(ticket 18)*
- **Conflitto con la sincronizzazione**: vince il segnale più forte (regola che esiste già,
  `STREMIO_SIGNAL_PRECEDENCE`), e ogni scrittura dell'agente porta l'etichetta «scritto
  dall'agente». *(ticket 18)*
- **Rotazione giornaliera**: spenta sui profili curati. Fermo vuol dire fermo. Sui profili non
  curati resta quella di oggi. *(ticket 16)*
- **Chi compila**: un comando esplicito. Scrivere la cura è gratis; compilare è l'atto che chiama
  il motore e va online. *(ticket 14)*
- **Letture**: REST, con **uno stato compatto** e pochi dettagli a parte. Niente GraphQL.
  *(ticket 09)*
- **Limiti**: quelli di oggi, dichiarati (24 righe, nomi entro 32 caratteri, semi per riga
  ragionevoli, modifiche per richiesta limitate). Oltre il tetto: errore chiaro. *(ticket 15)*
- **Ordine**: prima il refactor dei profili, poi il tubo. *(ticket 01–17)*

### Forme tecniche (grilling 2, 23/12/2026)

- **Il profilo è una persona intera**: storia, watchlist, cursori, cataloghi attivi, cura e
  istantanea. L'account tiene credenziali, lingua, regione, `addonUuid`, `activeProfileId`.
  *(ticket 01)*
- **Il tipo è esplicito e modificabile**: `tipo: generale|anime|bambini`, leve derivate; cambiarlo
  butta l'istantanea viva, la cura resta. *(ticket 01)*
- **Un addon solo per account**: l'URL non cambia, il profilo attivo decide cosa Stremio serve
  (con la nota di ritardo: il client tiene il manifest in cache). *(ticket 01)*
- **Un account nuovo nasce con un profilo «Generale»**; id `nanoid` opachi, via l'id speciale
  `global`. *(ticket 01)*
- **La sincronizzazione Stremio scrive a tutti i profili** (fan-out), con la guardia di un
  documento per (titolo, profilo) e contatori `$max`. Trakt fuori dal progetto. *(ticket 01)*
- **`/state` è compatto con conteggi**: profilo, semi per segnale più forte, righe con
  nome/ordine/stato/origine, cura, compilata, `segnaliDopo` come **numero**. Nomi in italiano.
  *(forma: ticket 09; costruzione: ticket 21, con `/seeds` e `/rows`)*
- **Il motore riceve `gruppi` su `POST /scaffali`**: `{riga, nome, semi: [chiavi]}`; i semi
  dichiarati **escono dal clustering automatico**; `catalog_id = yaca_<riga>_<medium>`; le righe
  dichiarate stanno **sopra** il budget `n`; senza `gruppi` tutto identico. *(ticket 10)*
- **La cura**: due collezioni (`cure`, `istantanee`), dieci operazioni (incluse le macro
  `sposta`/`unisci`/`separa`, che si risolvono in gruppi dichiarati), compilazione **sincrona**,
  una alla volta per profilo, ultime 10 istantanee conservate. *(ticket 12)*

## Not yet specified

- **I numeri dei limiti** ancora da fissare: semi per riga, modifiche per richiesta. *(ticket 15)*
- **Le spiegazioni** (`explain`/`neighbors`): si sovrappongono a `/vicini` e `assi`, si progettano
  quando servono davvero. *(ticket 19)*

## Out of scope

- Chat, HITL, interfaccia dell'app: di là dal confine.
- UI di YACA (resta com'è; il frontend continua a usare il cookie).
- Pesi del grafo, ricetta congelata, `transizione`/`vicini`/`assi` a runtime.
- DuckDB, dump TMDB, `ricerca`, cataloghi Stremio **esistenti** (si aggiunge la dichiarazione
  dell'istantanea, non si riscrive il resto).
- Profili oltre i tre tipi; profili personalizzati con nome libero.
