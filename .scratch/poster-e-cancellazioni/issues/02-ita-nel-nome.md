Status: open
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
