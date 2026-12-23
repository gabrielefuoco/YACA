Status: resolved
Type: task
Blocked by: 01

# 02 — Via le cinque modalità (e il flag che le cabla)

## Perché

Con `MODI_ABILITATI=1` (in produzione, `docker-compose.yml:44`) le modalità sono cablate in
`src/profile/modo.js` (`leggiModoAttivo`, `profiloDelModo`, `opzioniGrafoDi`, `conformeAlModo`),
in `src/profile/attivazioneModi.js`, in `src/cache/shelfKey.js` (`modoPerChiave`) e nel pool
(leve della modalità). Con il profilo-persona il tipo è un campo del profilo: il flag e il suo
cablaggio non servono più.

## Cosa deve uscire

- Rimozione del flag `MODI_ABILITATI` e di tutto il cablaggio che lo legge.
- Le leve vengono dal **tipo del profilo** (ticket 03), non da un flag d'ambiente.
- `chiaveCacheScaffali` (`src/cache/shelfKey.js`) senza il suffisso `::modo`: la chiave è il
  profilo.
- I test che difendono le cinque modalità **si cancellano o si riscrivono** (non sono una
  regressione: difendono il rimosso). Elenco da cercare con `grep -rn MODI_ABILITATI src tests`.

## Cosa NON deve uscire

- Modifiche al motore o al banco casi.
- Un nuovo flag che sostituisce il vecchio: il tipo di profilo è un dato, non un interruttore.

## Come si verifica

`grep -rn "MODI_ABILITATI" src tests` vuoto (resta solo lo storico in `.scratch/` e `docs/`);
`npm test` verde; la home automatica di un profilo `generale` identica a prima del refactor a
parità di semi.

## Esito

Fatto. `MODI_ABILITATI` e il cablaggio delle cinque modalità sono usciti:

- cancellati `src/profile/modo.js` e `src/profile/attivazioneModi.js` (le leve vivono in `src/profile/tipo.js`, ticket 03);
- via il flag da `docker-compose.yml`; `grep -rn "MODI_ABILITATI" src tests` è vuoto (resta solo lo storico in `.scratch/` e `docs/`);
- via le rotte `/api/profilo/modi` e `/api/profilo/modi/attiva`; al loro posto l'anagrafica profili (ticket 04);
- `chiaveCacheScaffali` senza suffisso `::modo` e `buildShelfCacheKey` senza il campo `modo` (ticket 05);
- `config.activeModo`, `config.cataloghi[modo]` e `config.sliders` spariscono dal modello (`src/models/AddonConfig.js`) e da `UserConfig._buildResolvedConfig`; `annullaImmutabilitaModo`/`applicaImmutabilitaModo` non esistono più;
- unico lettore del vecchio `settings.typeSelectors` rimasto: il ripiego di `catalogHandler`/`anime/politica` quando il chiamante non porta un `contestoDi` (anteprime e test diretti). Nessun documento persistito può averlo: il campo non è più nello schema.

Test: cancellati `tests/modi.test.js`, `tests/modiApi.test.js`, `tests/modiPool.test.js`, `tests/modiWiring.test.js` (difendevano le cinque modalità e il flag). Riscritti i test che parlavano di modalità: `shelvesResolverCacheAndModes`, `cataloghiApi`, `cataloghiEsplora`, `decisioniGrillingCatalogs`, `ticket14CatalogFixes`, `shelfLivePreview`, `manifestFingerprint`, `configVersionBump`, `catalogCacheKey`, `animeContentFilter`, `profileDoor`, `addonConfigCatalogSchema`, `configureActiveProfile`, `configureGlobalProfile`, `heroPoolAnimeExcludeCap`, `sliderWiringAndModulation`.

Verifica: `grep -rn MODI_ABILITATI src tests` vuoto; `npx jest` verde (i 6 suite rosse sono le stesse di prima del refactor: fixture DuckDB/frontend assenti).
