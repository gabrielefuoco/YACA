# Mappa — Poster a URL pattern, eviscerazione ERDB, cancellazioni

## Destination

**Stato mappa: chiusa (25/12/2026)** — ticket 01–06, 09, 10 `resolved`; ticket 07–08 `done`.

Togliere ERDB da YACA e mettere i poster su **URL pattern** configurabile (default Pictorium
hosted), come fa AIO: spariscono container, volume da 15,9 GB, coda, drenatore, GC e due
timer. Insieme: i campi della scheda che Stremio legge (da AIO, Q1–Q7), il serve-stale su
errore, l'invalidazione al salvataggio della config arte, la riscrittura delle copertine al
sync, e le **cancellazioni** dell'audit (1.014 righe tracciate, di cui 373 a rischio basso).

## Notes

- Fonte: [`decisioni.md`](decisioni.md) (le 30 risposte + i 7 chiarimenti) e
  [`audit-cancellazioni.md`](audit-cancellazioni.md) (lo slave `morti-audit`, 25/12/2026).
- **La cache delle schede non si tocca** (Q13/Q30): resta il blob unico per (tmdbId, tipo).
  Nessuna cache a componenti, nessun `videos` separato. Il serve-stale (ticket 05) è un
  comportamento di degrado, non una struttura nuova.
- **Regola dei pattern**: placeholder obbligatorio senza valore ⇒ si butta l'intera URL e
  resta l'arte normale (TMDB). Mai un `<img>` rotto.
- **Ondate**:
  1. indipendenti: **02** (ITA nel nome), **04** (campi meta), **07** (cancellazioni a basso
     rischio);
  2. poi **01** (motore di pattern): è il ticket che spegne la composizione del poster;
  3. poi **03** (eviscerazione ERDB) e **05**/**06**;
  4. poi **08** (script una-tantum e route, con le conferme), **09** (docs e chiusura).
- 01 e 02 vanno insieme o con 02 prima: 01 toglie la composizione del badge dal poster, 02 dà
  all'ITA una casa nuova (il nome). Nessuna finestra in cui l'ITA non si vede.
- I ticket di codice **non toccano `docs/`**: se ne occupa il 09.

## I punti delle decisioni → ticket

| Q | cosa | ticket |
|---|---|---|
| Q14–Q18, Q21, Q22 | motore di URL pattern: grammatica, 5 pattern, preset, placeholder, `landscapePoster`, `{blur}` | [01](issues/01-motore-pattern-arte.md) |
| Q19, Q20 | ITA nel nome; tlBadge via; doppiaggi → invalidazione cache | [02](issues/02-ita-nel-nome.md) |
| Q14, Q25 | eviscerazione ERDB (moduli, rotte, env, unit, volume, container) | [03](issues/03-eviscerazione-erdb.md) |
| Q1–Q7 | campi meta: releaseInfo, released, links Tier-1, hasScheduledVideos, runtime serie, trailerStreams | [04](issues/04-campi-meta.md) |
| Q12, Q24 | serve-stale su errore; invalidazione cache al salvataggio della config | [05](issues/05-cache.md) |
| Q25 | libreria: copertine riscritte al sync | [06](issues/06-libreria-copertine-al-sync.md) |
| audit | cancellazioni a rischio basso (373 righe) | [07](issues/07-cancellazioni-rischio-basso.md) |
| audit | script una-tantum e route a rischio medio (641 righe) | [08](issues/08-script-unatantum-e-route.md) |
| — | residui: badge del simulcast perso, `tabula-rasa-profili.js` via | [10](issues/10-residui-badge-simulcast-e-tabula-rasa.md) |
| — | docs, changelog, chiusura | [09](issues/09-docs-e-chiusura.md) |

## Not yet specified

- **Fonte del voto IMDb** (Q8): rimandata. Per ora resta `vote_average` TMDB dentro
  `imdbRating`. Lo slot della proiezione a lettura si costruisce quando c'è la fonte (dataset
  IMDb locale).
- **`extra=` di Pictorium per il badge ITA**: verificato che su hosted non funziona (stessa
  immagine con e senza `extra`). Se un giorno si self-hosta Pictorium si può riaprire.

## Deciso dopo (25/12, in corso d'opera)

- **Badge `EP 12` / `ITA 8` del simulcast**: perso, come il `tlBadge` → ticket 10.
- **`scripts/tabula-rasa-profili.js`**: si cancella con il suo test (reset già eseguito) → ticket 10.
- **`scripts/push-diff-in-coda.js`**: resta — il ticket 02 l'ha riconvertito a invalidare la
  cache dei cataloghi (non più coda poster).

## Trovato per strada (fuori scope, non è una cancellazione)

- `src/library/ingestion/LibrarySyncService.js:601`: `UserAccount is not defined` (`no-undef`
  da ESLint) — bug vero, da ticket suo.
- Artefatti locali non tracciati (~405 KB): `digest.txt`, `frontend/lint_output.json`,
  `frontend/tsconfig.tsbuildinfo`, `services/graph/log/*.log`, i due `.stackdump`,
  `.pytest_cache/` — igiene del disco, elencati nel ticket 07.

## Out of scope

- Multi-provider (TVDB/IMDb/TVMaze/MAL/AniList), stack anime (filler, date AniList, rating
  episodi), campi per Jellyfin/AIOStreams, proxy per nascondere le chiavi, cache a
  componenti, attribuzione TMDB nella descrizione (Q9/Q26–Q30).
- Frontend oltre la sezione di configurazione dell'arte.
- `.scratch/` (memoria di cantiere, versionata per scelta).
