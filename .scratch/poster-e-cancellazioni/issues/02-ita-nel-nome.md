Status: resolved
Type: task
Blocked by: —

# 02 — L'ITA va nel nome: spariscono i badge sul poster

## Perché

Tolto ERDB, nessuno disegna più il badge sul poster: l'`extra=` di Pictorium è stato provato
e **non funziona** su hosted (stessa immagine con e senza). Quindi l'informazione "doppiato
in italiano" deve avere una casa nuova: il **nome** (Q19, con il filtro ITA che resta nei
cataloghi). Il `tlBadge` (S3 / Pt2) si perde, e "Stagione X" resta fuori dal nome come oggi
(Q20). Va insieme al ticket 01: 01 toglie la composizione, 02 dà all'ITA la casa nuova.

## Cosa deve uscire

1. **Nome con ITA** in `sanitizeCatalogMeta` (`StremioFormatter.js`): suffisso nel `name`
   (es. `Nome · ITA`), applicato dove oggi si applica `badgeText = 'ITA'`, **idempotente** (non
   si deve poter scrivere due volte) e sui soli titoli che `itaAnnotations` / `animeAiringState`
   danno per doppiati.
2. **Via la logica dei badge sul poster**: `badgeText`, `tlBadge`, `ITA - <badge>`,
   `_forceBadgeText`, `_itaOnlyBadge`, `itaCacheBadge`, `getEpisodeBadgeText`,
   `findLatestAiredEpisode` (se serve solo ai badge), `shouldApplyEpisodeBadge`.
3. **Il diff dei doppiaggi non deve più spingere eventi poster**: `ops/yaca-doppiaggi.sh`
   passo 8 (`scripts/push-diff-in-coda.js`) diventa **invalidazione della cache dei cataloghi**
   per i titoli cambiati — altrimenti una pagina in cache 14 giorni continua a mostrare il
   nome senza ITA (e viceversa quando l'ITA viene a mancare).
4. Test: titolo doppiato ⇒ nome con ITA; titolo non doppiato ⇒ nome invariato; doppio giro di
   formattazione ⇒ ITA una volta sola; cambio di stato doppiaggio ⇒ la pagina in cache non
   mostra più il nome vecchio.

## Cosa NON deve uscire

- Nessun badge disegnato in nessun modo (né locale né via `extra=`).
- Nessuna stagione nel nome (`S3`/`Pt2` perduti — Q20); lo strip di "Stagione X" dal nome
  resta com'è.
- `itaAnnotations` e `animeAiringState` non si toccano: restano il filtro ITA e la sorgente
  dello stato.

## Come si verifica

- `npx jest` verde; test nuovi su formatter e sull'invalidazione.
- Prova viva su un catalogo con doppiati: il nome porta l'ITA, il poster è quello del
  pattern (o TMDB), nessun riferimento a `/erdb-poster`.

## Nota — decisione aperta

Il badge **`EP 12`** del simulcast / novità anime era anch'esso disegnato da ERDB e non è
stato messo a decisione ([`../map.md`](../map.md) §Not yet specified): se il ticket lo
incontra, va scritto l'esito qui e deciso con l'utente (nome o perso).

## Esito

- **ITA nel nome (idempotente)**: aggiunte `formattaNomeIta`, `pulisciNomeBase` e `SUFFISSO_ITA = ' · ITA'` in `src/stremio/formatters/StremioFormatter.js`. `sanitizeCatalogMeta` applica ` · ITA` al `name` quando `item._itaBadge` è vero (mantenendo `_rawName` pulito) e lo rimuove se diventa falso o se già presente (idempotente anche senza `_rawName`). Mantenuto lo strip di `Stagione X` / `Season X` (Q20).
- **Rimossi i badge sul poster**: eliminati da `StremioFormatter.js` `findLatestAiredEpisode`, `getEpisodeBadgeText`, `badgeText`, `tlBadge`, `ITA - <badge>`, `_forceBadgeText`, `_itaOnlyBadge`, `itaCacheBadge`, `shouldApplyEpisodeBadge`, `urlPosterInCache`, `esistePosterInCache` e lo strip di `Parte X`/`Part X`/`Cour X`. Aggiornati `src/stremio/badges.js` (rimossi `_itaOnlyBadge` e `shouldApplyEpisodeBadge`, ri-formatta ogni card per riflettere sia l'aggiunta sia la rimozione di ` · ITA`) e `src/api/stremio.js` (`_itaBadge` passato al posto di `itaCacheBadge`).
- **Bug reale corretto in `src/library/ingestion/LibraryConverterService.js`**: rimosso `_itaBadge: true` forzato (che avrebbe aggiunto ` · ITA` a tutti i titoli convertiti in libreria anche se non doppiati).
- **Diff doppiaggi → invalidazione cache cataloghi**: riscritto `scripts/push-diff-in-coda.js` per invalidare in Redis le chiavi `tmdb_catalog:*` contenenti i titoli cambiati in `ita_annotations.diff.json` (con `SCAN`, match per `(tipo, tmdbId)` e risoluzione Kitsu opzionale, attesa connessione Redis inline senza dipendere da `src/posters`). Aggiornato il passo 8 di `ops/yaca-doppiaggi.sh`.
- **File toccati**: `src/stremio/formatters/StremioFormatter.js`, `src/stremio/badges.js`, `src/api/stremio.js`, `src/library/ingestion/LibraryConverterService.js`, `scripts/push-diff-in-coda.js`, `ops/yaca-doppiaggi.sh`, `tests/itaNelNome.test.js`, `tests/pushDiffInCoda.test.js` e i test legacy sui badge/poster aggiornati (`animeAiringCatalogBadges`, `animeAllCatalogsDubbedBadge`, `animeBadgePolicy`, `animeIdentityHandler`, `animeSimulcastCardBadge`, `animeSimulcastHomeSource`, `catalogBadgeNonAnime`, `formatterPosterCacheStatica`, `itaFallbackTipoAnimeBadge`, `schedaPosterCacheIta`, `schedaSenzaErdb`, `ticket14TitlePolicy`).
- **Verifica**: `npx jest` = 5 suite rosse / 8 test falliti (identiche alla baseline: `donghuaCatalog`, `animeOverridesCertify`, `presetBurtonOrdering`, `duckDbAndMatchmaker`, `candidateProvider` per Parquet assenti), 252 suite verdi / 2463 test verdi (vs 250 / 2455 di baseline). `npm run lint` = 311 problemi (58 errori, 253 warning vs 314 / 58 / 256 di baseline). `frontend npx tsc --noEmit` exit 0.
- **Punti aperti (decisione utente)**:
  - **Badge `EP 12` / `ITA 8` del simulcast anime**: `src/anime/airing.js` (`applyAiringStateBadges`) non è stato toccato come da regole del brief e continua ad allegare `_forceBadgeText` e creare i cloni `_ita_offset`. Poiché `sanitizeCatalogMeta` non disegna più badge sul poster, `EP 12` / `ITA 8` oggi non compaiono da nessuna parte: va deciso con l'utente se spostarli nel nome o lasciarli cadere come `tlBadge`.
  - Prova viva su catalogo con titoli doppiati in ambiente con chiavi/Redis/Mongo.
  - Rimozione export legacy ERDB in `StremioFormatter.js` rimandata al ticket 03.
