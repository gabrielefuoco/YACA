Status: open
Type: task
Blocked by: 14

# 21 — Le letture dell'agente: `/state`, `/seeds`, `/rows`

## Perché

La superficie di lettura è decisa (`spec.md` §5, ticket 09 risolto) ma nessun ticket la costruisce:
senza, l'agente non ha occhi. Sono tre rotte di sola lettura, **nessuna chiamata al motore**.

## Cosa deve uscire

- `GET /api/agent/v1/state?profileId=` — **la forma esatta del ticket 09 risolto** (profilo, semi
  per segnale più forte, righe con nome/ordine/stato/origine, cura, compilata, `segnaliDopo` come
  numero). Senza istantanea viva: `compilata: null`, `righe: []`.
- `GET /api/agent/v1/seeds?profileId=` — i semi del profilo con peso e data, dal segnale più
  forte: `{ semi: [{ tmdbId, titolo, tipo, peso, at }] }`. I semi si leggono dalla **porta della
  libreria** (`src/library` — `semiDi` / `collectRealSeeds`), i titoli dall'indice esistente: non
  una query nuova a DuckDB.
- `GET /api/agent/v1/rows?profileId=` — le righe dell'istantanea viva con i titoli dentro (o `[]`
  se non c'è istantanea), nell'ordine dato.
- Tutte: `richiedeSessione` (Bearer), `profileId` verificato come appartenente all'account
  (altrimenti 404 `non_trovato`), guardia `AGENT_API`, errori nel formato del repo.

## Cosa NON deve uscire

- Nessuna chiamata al motore: `/state`, `/seeds`, `/rows` leggono Mongo e la porta della libreria.
- Nessun accesso diretto a `WatchHistory` da fuori `src/library`.

## Come si verifica

- Test: la forma di `/state` è quella del ticket 09 (campi e nomi); isolamento A/B; profilo di un
  altro account ⇒ 404; senza istantanea `/state` dice `compilata: null` e `righe: []`; `/seeds`
  porta peso e data; `/rows` porta i titoli dell'istantanea.
- `npx jest` verde (le suite rosse d'ambiente note a parte).
