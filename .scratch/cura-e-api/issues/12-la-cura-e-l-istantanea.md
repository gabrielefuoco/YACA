Status: resolved
Type: grilling
Blocked by: 09, 10

# 12 — La cura e l'istantanea: schema, operazioni, nomi

## Question

Decisione del grilling: la cura sono le **istruzioni** (gratis, non toccano la home), la
compilazione è l'**atto** (chiama il motore), l'istantanea è la **home** (ferma, con i titoli
dentro, una sola viva). Serve la forma esatta.

Da chiudere:

1. **Schema Mongo** — `cure` (una per `(owner, profilo)`): campi, `version`, `aggiornataIl`,
   provenienza. `istantanee`: campi, righe con titoli, id, data, durata, esito. Indici.
2. **Le operazioni ammesse** sulla cura, in lista chiusa: rinomina riga, spegni/accendi riga,
   riordina, aggiungi riga con semi, togli seme da un gruppo, sposta seme? Il minimo che serve
   alla prima versione, e niente di più.
3. **La validazione**: seme sconosciuto (non nella storia né nella libreria? e i semi «di
   curiosità»?), duplicati, nomi oltre 32 caratteri, ordine con buchi, righe oltre il tetto,
   modifiche oltre il tetto.
4. **Come si scrive l'istantanea quando una riga curata resta senza titoli** — si omette (come fa
   oggi: «uno scaffale senza titoli non si dichiara»), o si tiene con `metas: []`?
5. **Il nome di una riga aggiunta dall'agente**: lo dà l'agente (il motore lo riceve, ticket 10),
   e il motore non lo cambia.
6. **`compile` quando il motore è giù**: `motore_giu`, istantanea precedente intatta, nessuna
   scrittura a metà.
7. **Quanto dura e cosa si mostra mentre gira** (un minuto? secondi?), e se la compilazione è
   sincrona o asincrona.
8. **Le vecchie istantanee**: quante si conservano (tutte? ultime N?), come si torna indietro (si
   elegge una precedente a viva?).
9. **Concorrenza**: chi vince se due compilazioni partono insieme (una sola alla volta per
   profilo?).

La risoluzione va scritta qui con lo schema e l'elenco chiuso delle operazioni.

## Vincoli già decisi

- Nessun orfano, nessuna deriva: la cura è un fermo immagine.
- La cura modifica, non sostituisce: ciò che non nomina resta com'era alla compilazione.
- I segnali nuovi non cambiano nulla finché non si compila.

## Risoluzione

### 1. Due collezioni

**`cure`** — una per `(owner, profilo)`, indice unico:

```
{ owner, profilo, versione, operazioni: [ … ], aggiornataIl }
```

**`istantanee`** — una per compilazione:

```
{ owner, profilo, id, creataIl, durataMs, esito: 'ok'|'errore', errore?,
  versioni: { artefatto, ricetta },
  righe: [{ rowId, catalog_id, nome, ordine, origine, stato, medium,
            semi: [tmdbId], titoli: [ … ] }],
  viva: true|false }
```

Indice parziale unico su `(owner, profilo)` con `viva: true`: una sola viva per profilo.
Si conservano le **ultime 10** istantanee più quella viva (le più vecchie si potano).

### 2. Le operazioni: lista chiusa

| operazione | effetto |
|---|---|
| `riga.rinomina {rowId, nome}` | cambia il nome (≤ 32 caratteri) |
| `riga.stato {rowId, acceso}` | spegne o riaccende una riga (anche del motore) |
| `riga.ordina {ids: [rowId]}` | l'ordine delle righe |
| `riga.aggiungi {rowId?, nome, semi: [tmdbId]}` | riga nuova dell'agente; `rowId` generato dalla cura (`r_<nanoid>`) |
| `riga.togli {rowId}` | toglie una riga **dell'agente** (quelle del motore si spengono, non si cancellano) |
| `riga.semi {rowId, aggiungi: [tmdbId], togli: [tmdbId]}` | cambia i semi di una riga dell'agente |
| `riga.sposta {seme, da, a}` | **macro**: il seme esce dalla riga `da` ed entra in `a` |
| `riga.unisci {righe: [rowId, rowId], nome}` | **macro**: due righe diventano una |
| `riga.separa {rowId, nome, semi: [tmdbId]}` | **macro**: una riga si divide in due |
| `cura.svuota {}` | si torna all'automatico |

**Le macro non chiedono niente di nuovo al motore**: si risolvono in *gruppi dichiarati*
(ticket 10) usando i semi dell'istantanea viva. I semi di quelle righe escono dal clustering
automatico e diventano una riga dichiarata, con `catalog_id` dal `rowId`.

### 3. Validazione

- Un seme è valido se è un **titolo che esiste nell'indice** (DuckDB): non deve essere nella
  storia dell'utente — i semi «di curiosità» sono ammessi (non scrivono fatti, ticket 18).
- Niente duplicati nella stessa riga; un seme in due righe dichiarate ⇒ errore.
- Nome ≤ 32 caratteri; `ordine` senza buchi né duplicati; righe ≤ 24; operazioni ≤ tetto (ticket 15).
- Una riga che dopo la compilazione resta **senza titoli** si **omette** (come oggi: uno scaffale
  senza titoli non si dichiara).
- Il nome di una riga aggiunta dall'agente è quello dato dall'agente: il motore non lo cambia.

### 4. La compilazione

- **Sincrona**: `POST /compile` chiama il motore, aspetta, restituisce l'istantanea fatta (o
  l'errore). Tetto di tempo dichiarato; oltre ⇒ `motore_giu`.
- **Una alla volta per profilo**: se una compilazione è in corso, `409 compilazione_in_corso`.
- **Fallimento**: l'istantanea precedente resta viva, nessuna scrittura a metà.
- La compilazione chiama `/scaffali` **senza** `board_giorno` (niente rotazione) e con i `gruppi`
  risolti dalla cura.
- **Tornare indietro**: si elegge a viva una istantanea precedente (una chiamata sola, nessun
  motore).
