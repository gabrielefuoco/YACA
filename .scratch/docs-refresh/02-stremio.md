# Brief — `docs-stremio`

Leggi prima [`COMMON.md`](COMMON.md): contiene le regole di casa e le restrizioni (solo `.md` in `docs/`).

## Obiettivo

Riallineare la documentazione della **superficie Stremio** — manifest, handler, id tipizzati, meta,
integrazioni esterne (Trakt), mappatura anime e badge — al codice aggiornato al 01/12/2026. È l'area che ha
ricevuto più commit negli ultimi tre giorni: manifest 1.2.0, id tipizzati `tmdb:tv:…`, episodi delle serie
che «sembravano un film», namespace nuovo per la cache delle schede, configurazione non risolvibile che
deve dare 200 vuoto e non 500.

## Documenti che possiedi (e sono gli unici che puoi toccare)

- `docs/STREMIO_INTERNALS.md` — manifest dinamico, profili multipli, catalogo.
- `docs/INTEGRATIONS.md` — sincronizzazione Trakt (Device Auth Flow, failover, cronologia e voti).
- `docs/EPISODE_BADGES.md` — badge episodi e doppiaggio ITA sui poster.
- `docs/KITSU_MAPPING.md` — mappatura ibrida Kitsu↔TMDB.

## Codice da leggere

```
src/stremio/            manifest.js, CatalogRouter.js, catalogHandler.js, hybridServing.js, meta.js,
                        idratazione.js, badges.js, collection.js, reconciler.js, shelvesResolver.js,
                        fingerprint.js, constants.js, formatters/, processors/, providers/
src/api/                stremio.js, middleware/, configure/, auth/, tmdb.js, admin.js, ricerca.js,
                        staticPosters.js, profilo.js, configurazione.js
src/anime/              index.js, mapping.js, identita.js, politica.js, airing.js
src/clients/            trakt.js, idMapping.js, tmdb.js, tmdbBudget.js, index.js
src/library/            traktFetchers.js, syncRecommendations.js, identity.js   (solo lettura)
index.js                (radici Express, catch-all, ordine dei middleware)
```

Domande a cui i documenti devono rispondere, oggi:

1. **Manifest**: versione corrente, quali `resources`/`idPrefixes`/`catalogs` dichiara, come si costruisce
   per profilo, e perché la versione è stata alzata a 1.2.0.
2. **Id tipizzati**: la grammatica reale (`tmdb:tv:…`, `tmdb:movie:…`, `tt…`), chi la scrive
   (`src/library/identity.js`? `src/clients/idMapping.js`?) e chi la legge. Il 29/11 ci sono stati una
   regressione («la base di un id tipizzato tiene il tipo») e un fix sugli episodi («un id episodio non è
   il numero dell'episodio»): documenta la regola finale, e la trappola in un callout.
3. **Meta delle serie**: perché le serie perdevano gli episodi, che cosa è cambiato (id TMDB in due forme,
   namespace nuovo della cache delle schede) e quale è la chiave di cache oggi.
4. **Degrado**: configurazione non risolvibile → `200` vuoto e non `500`; Mongo giù → non si muore.
   Elenca i punti di degrado dichiarati e cosa restituiscono.
5. **Trakt**: stato attuale del flusso (device auth, refresh, failover), dove stanno i fetcher e cosa
   scrivono, e come si riconcilia con la libreria. Se `INTEGRATIONS.md` descrive un comportamento che il
   codice non ha più, correggilo.
6. **Anime**: la regola canonica del marker `_isAnime` (`src/anime/identita.js`), la mappatura Kitsu↔TMDB
   compresa la parte multi-stagione, e i badge (`badges.js`, `airing.js`).

## Ticket da leggere (obbligatorio — spiegano il perché)

- `.scratch/nuvio-native/` — **tutto** (map + 15 issue): superfici, contratti e limiti dell'addon visti da
  un client alternativo. È la fonte migliore su «cosa il protocollo Stremio permette davvero».
- `.scratch/media-ita/` — tutto.
- `.scratch/confini/issues/` — `11-il-client-nomina-solo-il-dominio.md`, `32-modulo-anime.md`,
  `33-cosa-estrarre-e-unificare.md`, `35-protocollo-stremio-in-un-modulo.md`,
  `52-gli-id-al-loro-posto.md`, `61-ciclo-ricerca-stremio.md`.
- `.scratch/ingestione-hardening/` — la parte su Trakt/anime/poster (leggi `map.md`, poi i ticket che
  citano `trakt`, `anime`, `poster`).
- Poi `grep -rln "src/stremio\|src/api/stremio\|manifest\.js\|idMapping" .scratch/*/issues .scratch/*/ricerche`
  e leggi quel che salta fuori.

## Controlli finali

- Il documento `STREMIO_INTERNALS.md` è lungo e mescola storia e stato attuale: separa esplicitamente
  «com'è adesso» da «come ci si è arrivati», o sposta la storia in un callout datato.
- Non documentare endpoint/handler che non esistono: verifica ogni rotta con `grep -n` su `src/api/`.
- Se trovi un problema di un altro modulo, mettilo in `STALE_TROVATI`.

## Report

```
REPORT: <cosa hai aggiornato + i punti chiave (versione manifest, grammatica id, chiave cache schede)>
DOCS: STREMIO_INTERNALS.md, INTEGRATIONS.md, EPISODE_BADGES.md, KITSU_MAPPING.md
CREATI: <o "nessuno">
STALE_TROVATI: <elenco breve>
VERIFICA: <esito git status --porcelain: solo .md? sì/no>
```
