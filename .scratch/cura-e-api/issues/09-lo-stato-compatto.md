Status: resolved
Type: grilling
Blocked by: 07

# 09 — Lo stato compatto: che forma ha `GET /state`?

## Question

Decisione del grilling: **REST**, con **una chiamata di stato compatto** e pochi dettagli a
parte. Serve la forma esatta, pensata per un agente in chat che non deve fare sette chiamate per
capire dov'è il profilo — e che non deve ricevere un payload che non può digerire.

Da chiudere:

1. **Cosa c'è dentro** — profilo (id, nome, tipo), profilo attivo, quanti semi (e per tipo di
   segnale?), i gruppi con i nomi e i conteggi, le righe con nome/stato/ordine (e origine:
   motore o agente?), la cura in atto, data e durata dell'ultima compilazione, quanti segnali
   nuovi sono arrivati dopo.
2. **Cosa si tronca** — i gruppi: solo nome e conteggio, o anche i primi N membri? I membri per
   intero stanno in `GET /seeds`.
3. **I segnali nuovi** — solo un conteggio, o anche i titoli? «3 nuovi segnali» basta all'agente
   per decidere se ricompilare?
4. **Le versioni** — in testa a ogni risposta `{ versioni: { artefatto, ricetta, istantanea } }`
   (i nomi veri del `/health` del grafo). L'istantanea c'è solo se compilata.
5. **Gli errori del motore** — se l'ultima compilazione è fallita, `/state` lo dice?
6. **Forma dei nomi** — italiano o inglese? (Il resto del repo usa l'italiano nei campi di
   dominio; decidere una volta e non mischiare.)

La risoluzione va scritta qui con un esempio di risposta JSON.

## Vincoli già decisi

- REST, non GraphQL. Una chiamata di stato + dettagli a parte.
- Il profilo è una scatola chiusa: si riceve un `profileId` (o il profilo attivo) e non si guarda
  dentro.

## Risoluzione

### La forma

```json
{
  "versioni": { "artefatto": "a1b2…", "ricetta": "c3d4…", "istantanea": "ist_7" },
  "profilo": { "id": "pr_2", "nome": "Gabri", "tipo": "generale", "attivo": true },
  "semi": { "totale": 32, "loved": 4, "liked": 6, "watched": 19, "libreria": 3 },
  "righe": [
    { "rowId": "r_1", "nome": "Sci-fi d'autore", "ordine": 1,
      "origine": "motore", "semi": 9, "stato": "accesa" },
    { "rowId": "r_7", "nome": "Serate con amici", "ordine": 2,
      "origine": "agente", "semi": 5, "stato": "accesa" }
  ],
  "cura": { "versione": 6, "operazioni": 3, "aggiornataIl": "2026-12-23T18:02:00Z" },
  "compilata": { "il": "2026-12-23T18:05:00Z", "durataMs": 2100, "esito": "ok" },
  "segnaliDopo": 3
}
```

- **Nomi in italiano**, come il resto del dominio. Niente campi doppi (inglese + italiano).
- `versioni`: i nomi veri del `/health` del grafo (`artefatto`, `ricetta`) più `istantanea`
  (l'id dell'istantanea viva, presente solo se compilata).
- `semi`: conteggi per **segnale più forte** (loved 4, liked 3, watched 2, libreria 1 — come il
  peso del seme), non per somma di segnali.
- `righe`: solo le righe dell'istantanea viva; `origine` è `motore` o `agente`; `stato` è
  `accesa` o `spenta`; `semi` è un **numero**, non l'elenco.
- `compilata`: `il`, `durataMs`, `esito` (`ok` | `errore`); se `errore`, anche
  `errore: { code, message }`. Senza compilazione: `compilata: null` e `righe: []` (la home è
  quella automatica, e lo stato lo dice).
- `segnaliDopo`: **solo il numero** dei segnali arrivati dopo la compilazione. Quali siano si
  legge in `GET /seeds` (che ha pesi e date).
- `profileId` opzionale in query; default il profilo attivo. `attivo` dice se è quello.

### Cosa NON c'è

- I membri delle righe (in `GET /rows` e `GET /seeds`).
- L'elenco dei semi (in `GET /seeds`).
- Nessuna chiamata al motore: `/state` legge solo Mongo.
