Status: open
Type: task
Blocked by: —

# 01 — Motore di URL pattern per l'arte

## Perché

Oggi i poster sono **file**: ERDB li compone, il drenatore li scarica, il GC li butta, il
formatter serve `/erdb-poster/<file>`. Con un pattern la URL del poster diventa una stringa
risolta alla serializzazione (funzione pura, nessuno stato) e il bersaglio si può cambiare
senza toccare codice. È il ticket che spegne la composizione locale del poster e apre al 03
(eviscerazione). Decisioni: Q14–Q18, Q21, Q22 in [`../decisioni.md`](../decisioni.md).

## Cosa deve uscire

1. **Config arte globale (account)** — non per profilo (Q15): i **cinque** pattern
   `poster`, `background`, `landscape`, `logo`, `thumbnail` (miniatura episodio) + i valori
   dei provider (chiave/`u`/`rv`) come parte della config dell'account, accanto alle chiavi
   TMDB. Pattern vuoto = arte normale (TMDB), nessun servizio.
2. **Grammatica di sostituzione** (come `resolvePattern` di AIO):
   - id: `{id}` `{imdb_id}` `{tmdb_id}` `{tvdb_id}` `{mal_id}` `{kitsu_id}` `{anilist_id}`
     `{anidb_id}` `{type}`
   - lingua: `{language}` (it-IT) `{language_short}` (it)
   - episodio: `{season}` `{episode}` `{blur}` `{thumbnail}` `{title}` (url-encoded)
     `{release_date}`
   - extra: `{badge}` `{rv}` `{shape}` (`poster`|`landscape`|`square`)
   - chiavi: `{pictorium_u}` `{pictorium_key}` `{rpdb_key}` `{top_key}` `{tmdb_key}`
   - modificatori: `{x?}` (se manca, svuota — non scarta), `{a|b}` (il primo id disponibile),
     `{shape}`
3. **Regola d'oro**: un placeholder **obbligatorio** senza valore ⇒ si scarta l'**intera URL**
   e si resta sull'arte normale. Mai un poster rotto. I placeholder testuali (titolo,
   thumbnail) si encodano; gli id no.
4. **Unico punto di decisione**: `sanitizeCatalogMeta` (`src/stremio/formatters/StremioFormatter.js`)
   — sostituisce `urlPosterComposto` / `urlPosterInCache` / `getErdbId`. Niente composizione
   del badge nel poster (l'ITA va nel nome: ticket 02).
5. **Preset Pictorium hosted** (default, `fmt=jpeg` obbligatorio perché il default è WebP):
   - poster: `https://pictorium.elfhosted.com/api/poster/{type}/{tmdb_id|imdb_id}?u={pictorium_u}&api_key={pictorium_key}&rv={rv}&fmt=jpeg`
   - miniatura: `https://pictorium.elfhosted.com/api/thumbnail/tv/{tmdb_id}/season/{season}/episode/{episode}?still={thumbnail}&w=320&badges=both&blur={blur}&u={pictorium_u}&api_key={pictorium_key}&rv={rv}&fmt=jpeg`
   Preset anche per RPDB e TOP (riempiono il campo, non aggiungono codice). `{a|b}` basta:
   niente fallback multi-id automatico tipo RPDB (Q18).
6. **`landscapePoster` sul meta** dal pattern con `{shape}` (o dal pattern `landscape` se
   impostato) — Q21.
7. **`{blur}`** passato al renderer: nessun proxy di blur locale, nessuno switch locale (Q22).
8. **UI di configurazione**: sezione con i 5 campi, preset scegliibile, legenda dei
   placeholder (modello: `ArtProviderSettings` di AIO, sola lettura come riferimento).

## Cosa NON deve uscire

- Nessun proxy interno per nascondere le chiavi (Q29): la chiave sta nel pattern.
- Nessuna cache locale dei poster (l'URL è la cache del client).
- Nessun hash del pattern nella chiave di cache: si invalida al salvataggio (ticket 05, Q24).
- Nessuna modifica alla struttura della cache delle schede (Q13/Q30).
- Niente composizione locale di badge o rating.

## Come si verifica

- Test unitari: sostituzione con placeholder mancante ⇒ fallback all'arte normale;
  `{a|b}`; `{x?}`; `{shape}`; encoding di `{title}`/`{thumbnail}`; URL Pictorium costruita
  per un film (poster) e per un episodio (miniatura) per snapshot.
- Prova viva: catalogo servito con pattern Pictorium ⇒ le `poster` degli item sono URL
  Pictorium che rispondono 200; `landscapePoster` presente sul meta.
- Pattern vuoto ⇒ poster = TMDB come oggi.
