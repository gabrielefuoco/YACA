Status: open
Type: task
Blocked by: —

# 11 — Le fixture pytest non dipendono più da una cache non versionata

## Perché

Il 09/12/2026, durante l'integrazione del ticket 01, `.cache/` è stata svuotata (vedi §Incidente in
`map.md`). Dentro c'erano `.cache/trakt/users/` — **4.452 file, 1,3 GB, 2.226 utenti** — da cui i test di
accettazione leggono le cronologie di `warnok`, `sangam456`, `carverclan`.

Il rifetch mirato (`services/graph/fetch/fetch-trakt-users.js` ricava gli utenti dagli autori delle liste
popolari, che erano anch'esse in `.cache`) ha risposto **HTTP 403**: la cronologia pubblica di un utente non è
più leggibile con la sola `trakt-api-key`. Quindi quei dati, su questa macchina, **non sono ricostruibili**
con gli strumenti del repo.

Conseguenza: 26 test di accettazione (`test_servizio_scaffali`, `test_assi_retrieval`, `test_interessi`,
`test_kids`, `test_runtime`) non possono girare. Sono stati resi **skip dichiarati** (`conftest.py`,
`richiedi_storia`) invece di lasciarli rossi — un test rosso per ambiente nasconde le regressioni vere — ma
la copertura persa è reale: 129 passed → 103 passed, 5 skipped → 31 skipped.

## Cosa deve uscire

Una suite **autosufficiente**, che non dipende da una cache fuori dal repo:

1. **Un profilo sintetico versionato** in `services/graph/tests/fixtures/` (JSON, pochi KB) con la forma che
   serve ai test: 30–40 titoli, `key`, `plays`, `eta_giorni`, e una composizione **voluta** (un cluster coeso
   da 3, una coppia forte, un isolato `loved`, un `library` isolato, 2–3 anime) così che le asserzioni
   strutturali (16 righe, omogeneità del medium, cap ≤ 60, adiacenza delle controparti) restino vere.
2. **Le asserzioni ricalibrate sul profilo sintetico**: oggi alcune pinnano i numeri di `warnok` (16 righe,
   7 semi, 4 coperti) e quei numeri non hanno significato fuori da quel profilo.
3. **`richiedi_storia`** usa il fixture versionato quando la cache reale manca, e la cache reale quando c'è
   (per le misure sul banco, che vogliono utenti veri).
4. Il fetch dei tre utenti veri, se un giorno la cache tornasse, resta possibile: la funzione è già scritta in
   `.scratch/grafo-cataloghi/refetch-trakt.js` (oggi bloccata dal 403).

## Cosa NON deve uscire

- Non committare le cronologie reali degli utenti: sono dati di persone, e 1,3 GB in git non si mettono.
- Non cancellare i test: si ricalibrano.
- Non reintrodurre dipendenze dalla rete nella suite: i test devono girare offline.

## Come si verifica

`py -m pytest services/graph/tests -q` **senza** `.cache/trakt/users` → **0 failed, 0 skipped per cache
mancante** (gli skip legittimi restano quelli per artefatti assenti). E con la cache presente i test devono
dare gli stessi risultati di prima dell'incidente.
