Status: open
Type: task
Blocked by: —

# 02 — Catalogo manuale via API (+ anteprima che non tace)

## Perché

Manca una API per creare e gestire un **catalogo manuale** (una «creazione» di Esplora) con una
lista di titoli scelti a mano, indipendente dalla cura; e `POST /api/configurazione/anteprima`
con un `id` sconosciuto o un `type` incoerente risponde `total: 0` in silenzio. Specifica in
[`../handoff-v3.md`](../handoff-v3.md) §2 e §8 primo punto.

## Il punto critico: gli id

TMDB condivide gli id numerici fra film e serie (`1420` = *Breakfast on Pluto* film / *New Girl*
serie). Gli elementi della lista **non devono mai essere numeri nudi**: solo chiavi tipizzate
canoniche `movie:<id>` / `tv:<id>` (le stesse di `semiChiavi`), oppure `{ tmdbId, medium }` con il
medium obbligatorio — la chiave comanda.

## Cosa deve uscire

- `POST /api/agent/v1/cataloghi-manuali` — body `{ profileId?, nome, tipo: "movie"|"series"|"anime"|"bambini", titoli: ["movie:603","tv:1420", …] }` → crea la creazione;
  - `titoli`: non vuota, max ragionevole (es. 200), chiavi tipizzate obbligatorie; malformata → 400;
    inesistente nell'indice per quel medium → 400 con il nome della chiave; duplicato (stessa
    identità canonica) → 400;
  - `id` stabile e leggibile (`creazione_<nanoid>`), restituito e riutilizzabile in
    `cataloghi/attiva`, `configurazione/anteprima`.
- `GET /api/agent/v1/cataloghi-manuali?profileId=` (id, nome, tipo, titoli, attivo);
  `PATCH /api/agent/v1/cataloghi-manuali/:id` (`nome?`, `titoli?`, `tipo?`, stesse validazioni);
  `DELETE /api/agent/v1/cataloghi-manuali/:id` (rimuove e disattiva).
- **Comportamento**: la creazione compare in Esplora nel gruppo `creazioni` ed è attivabile con
  `/api/profilo/cataloghi/attiva` come oggi; il **manifest Stremio** la serve come catalogo
  `movie`/`series` con i soli titoli scelti, **nell'ordine dato**, senza passare dal motore;
  `POST /api/configurazione/anteprima` con l'id del catalogo restituisce le card dei titoli
  scelti; le regole di servibilità di Esplora valgono come per le altre creazioni.
  Punti di partenza: `AddonConfig.customCatalogs` (`catalogSchema`), `src/profile/cataloghiEsplora.js`
  (gruppo `creazioni`), `src/catalog/catalogDefinition.js`, `src/stremio/catalogHandler.js` e
  `manifest.js`, `src/api/configurazione.js` (anteprima).
- **Anteprima** (§8a): con `id` sconosciuto o `type` incoerente (id di riga `series` senza
  `type: "series"`) → `400`/`404` esplicito con messaggio, non `total: 0`.
- Tutte le rotte nuove: `richiedeSessione` (cookie o Bearer), `profileId` verificato, `AGENT_API`,
  errori `{ error: { code, message } }`.
- Test: creazione, modifica, errore su id nudo/ambiguo, titolo inesistente, attivazione + manifest
  che la serve con i titoli nell'ordine, anteprima con l'id.

## Cosa NON deve uscire

- Il catalogo manuale **non** è una riga della cura (non entra in `/rows` né in `istantanee`).
- Nessun `docs/` (ticket 09), niente frontend, niente motore.

## Come si verifica

`npx jest` verde (3 suite rosse preesistenti a parte) + i test nuovi; prova viva con l'app.
