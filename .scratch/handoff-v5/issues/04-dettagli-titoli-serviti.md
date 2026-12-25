Status: open
Type: task
Blocked by:

# 04 — Dettagli dei titoli serviti (non solo dei semi) in `/rows?dettagli=1`

## Perché

Per verificare il vincolo «no anime» su *tutte* le righe accese, `semiDettagli` copre solo i semi
dichiarati; i titoli serviti dalla riga (fino a 60) non hanno `anime`/generi/anno. L'agente può
controllare solo i semi. Specifica: [`../handoff-v5.md`](../handoff-v5.md) §3.

## Cosa deve uscire

1. **`GET /api/agent/v1/rows?dettagli=1`**: oltre a `semiDettagli`, ogni riga espone
   **`titoliDettagli: [{ chiave, tmdbId, medium, titolo, anno, generi, voto, anime }]`** per i
   titoli che la riga restituisce (stessa cache condivisa di `leggiMetaSemiBatch`, letta una volta
   per chiave su tutte le righe), con **`titoliTotale`**; se i titoli sono troppi si può cappare
   (dichiaralo; il client chiede già fino a 60 titoli per riga — il default sensato è servire
   tutti i titoli presenti nella riga dell'istantanea, che sono già capped dal limite).
2. Le chiavi dei titoli si ricavano dal titolo stesso (`key`/`tmdbId`/`medium`, vedi
   `chiaveTitolo` in `src/cura/istantanea.js`); un titolo senza chiave valida → voce con campi
   `null` e `titolo` dal titolo stesso, senza far fallire la riga.
3. **`POST /api/configurazione/anteprima`**: le card portano `anime: boolean` anche per le righe
   accese e per i cataloghi di profilo (accanto a quelli del ticket 01).
4. Test: `/rows?dettagli=1` con istantanea di prova → `titoliDettagli` con `anime`/`generi`/`anno`
   coerenti con l'indice; senza `dettagli` niente campi; riga con titolo senza chiave → non
   esplode; card dell'anteprima con `anime`.

## Cosa NON deve uscire

- Nessun `docs/` (ticket 06). Non toccare `src/library/`, `services/graph/`.
- Non aggiungere chiamate TMDB: solo indice/cache esistenti.
