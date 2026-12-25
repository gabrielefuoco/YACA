# Esito decisioni: cosa copiare da AIOMetadata

**Fonte:** `yaca-aiometadata-decisioni.md` (30 risposte) + 7 domande di chiarimento.
**Stato:** tutte le decisioni prese. Piano in ticket in fondo (§4).

## 1. Decisioni

### SI copia da AIO

| Q | Cosa | Nota operativa |
|---|---|---|
| Q1 | `releaseInfo` a intervallo (`2021-2023` / `2021-`) | dal dump: `last_air_date` + `status`/`in_production` |
| Q2 | `released` top-level sul meta | data di prima uscita |
| Q3 | `released` dei video con fuso del paese + 20:00 | tabella paese→fuso; orario non nel dump |
| Q4 | `links` sul percorso Tier-1 (DuckDB) | generi, cast, regia, sceneggiatura, keywords, reti, saga, `imdb_id`; niente home/social |
| Q5 | `hasScheduledVideos` calcolato | da `status`/`in_production` |
| Q6 | `runtime` per le serie | dump ha `runtime` (durata episodio) |
| Q7 | `trailerStreams` | proiezione da `trailers` |
| Q12 | serve-stale su errore | envelope `{v,t,ttl}` → chiave Redis a `ttl × k`, servita solo su errore |
| Q14 | **eviscerare il sottosistema poster/ERDB** | sparisce tutto: container, volume 15,9 GB, coda, drenatore, GC, 2 timer, `posterIndex`, `volumeContract`, `posterBadgeVersion`, `sorgenti`, `erdb/build`, `/erdb-poster/:file`, `ERDB_*`, 2 patch |
| Q15 | **pattern configurabile completo, default Pictorium hosted · config GLOBALE (account)** | tutti i 5 pattern + tutti i placeholder + preset provider |
| Q16 | tutti e 5 i pattern | poster, background, landscape, logo, miniatura episodio |
| Q17 | placeholder AIO + `{title}`, `{release_date}`, `{badge}`, `{rv}` | + `{x?}`, `{a|b}`, `{shape}`; placeholder obbligatorio senza valore ⇒ scarta l'URL ⇒ arte normale; testuali encodati, id no |
| Q18 | basta `{a|b}` | niente fallback automatico multi-id stile RPDB |
| Q21 | `landscapePoster` sul meta | dal pattern con `{shape}` |
| Q22 | blur miniature **solo via placeholder `{blur}`** | nessun proxy locale: il blur è del provider |
| Q24 | invalidazione cache al salvataggio della config | non hash nella chiave di cache |

**Principio ribadito (risposta a Q22):** tutti i dettagli dei poster si affidano al provider; da AIO si copia *il meccanismo* (i pattern + i placeholder), non logica locale di rendering.

### SI tiene YACA (non si copia)

| Q | Cosa |
|---|---|
| Q9 | attribuzione TMDB: resta solo nella configure |
| Q11 | cache validator: resta l'auto-guarigione "serie senza episodi → miss" |
| Q13 / Q30 | **la cache delle schede non si tocca**: blob unico per (tmdbId, tipo), nessuna cache a componenti, nessun `videos` separato |
| Q23 | limite cast: resta com'è |
| Q26 | multi-provider (TVDB/IMDb/TVMaze/MAL/AniList): no |
| Q27 | stack anime (filler, date AniList, rating episodi): no |
| Q28 | campi Jellyfin/AIOStreams (`ids`, `app_extras`, `people`, `seasons`, `available`): no |
| Q29 | proxy interno per nascondere le chiavi: no (chiave in URL) |

### Decisioni sciolte con le domande di chiarimento

| Tema | Deciso |
|---|---|
| **Cache schede** (Q13 vs Q30) | **non si tocca**: resta il blob unico di YACA. Nessuna cache a componenti, nessun `videos` separato |
| **imdbRating** (Q10 vs Q8) | si adotta la **proiezione a lettura solo per il voto IMDb** (una funzione, in `buildResponseMeta`). *Ma* la fonte del voto è rimandata → vedi sotto |
| **Fonte del voto IMDb** (Q8) | **rimandata**: per ora resta `vote_average` TMDB dentro `imdbRating`. Lo slot della proiezione si costruisce quando arriva la fonte (dataset IMDb locale) |
| **Blur** (Q22) | solo placeholder `{blur}` nel pattern: nessun proxy, nessuno switch locale |
| **Config pattern** (Q15) | **globale (account)**, non per profilo |
| **Stagione** (Q20) | **nessun nome / nessun badge**: tlBadge perso e "Stagione X" resta fuori dal nome come oggi. La stagione si vede solo nella scheda |
| **Badge ITA** (Q19) | `extra=` di Pictorium **non funziona** (verificato, §3) → **ITA nel nome + filtro nei cataloghi** |
| **Libreria** (Q25) | **solo riscrittura al sync**, nessuna rotta 302 ponte |

**Una tensione da tenere d'occhio**: Q12 (serve-stale su errore) tocca `CacheManager`, mentre la risposta sulla cache dice "non toccare la cache". L'ordine è stato dato sulla *struttura* (componenti); il serve-stale è un comportamento di degrado e resta come deciso in Q12. Se invece vale anche per quello, si toglie con una riga.

---

## 2. Verifiche fatte su Pictorium hosted (con la chiave di Gabri)

**Poster** (`/api/poster/movie/27205?u=…&api_key=…&rv=370ace94fb`):
- 200, **`image/webp`** di default (65 KB) → **aggiungere `&fmt=jpeg`** al pattern (200 JPEG, 59 KB). Precedente: la patch `erdb-formato` esisteva perché un client rifiutava il WebP.
- Cosa disegna con lo spazio `u=`: gradiente, **una** valutazione aggregata (★ 8.4) e il titolo. **Non** le 4 pillole di ERDB (TMDB/IMDb/Trakt + una in basso).
- Parametri **onorati**: `badges`. **Ignorati** in presets/hosted: `extra`, `label`, `pre`, `bs`, `lang` → **`extra` non è utilizzabile per il badge ITA**.
- `Cache-Control`: con `live=1` → `no-cache, must-revalidate`; senza → `max-age=119`. In entrambi i casi il client rivalida via ETag (304).

**Miniatura episodio** (`/api/thumbnail/tv/1396/season/1/episode/1?still=&w=320&badges=both&blur=false&…`):
- 200, webp, 12,5 KB, 16:9, badge ★ 9.0.
- Con `still=` vuoto risolve da sé la prima still dell'episodio → `{thumbnail}` vuoto non rompe.

---

## 3. Piano in ticket

| # | Ticket | copre |
|---|---|---|
| T1 | **Motore di pattern arte** (config globale): grammatica (`{x}`, `{x?}`, `{a|b}`, `{shape}`), 5 pattern, preset (Pictorium hosted di default con `fmt=jpeg`, RPDB, TOP), regola "placeholder obbligatorio senza valore ⇒ scarta URL ⇒ arte normale", encoding per placeholder; wiring in `sanitizeCatalogMeta`; `landscapePoster` dal `{shape}`; placeholder `{blur}` | Q14–Q18, Q21, Q22 |
| T2 | **Eviscerazione ERDB**: rimozione moduli/rotte/env/unit/volume/container, pulizia di `docs/TIMER_POSTER.md`, `DEPLOYMENT_HOME_SERVER.md`, `STREMIO_INTERNALS §6-7`; `itaAnnotations`/`animeAiringState` restano; **nessuna rotta 302** | Q14, Q25 |
| T3 | **Nome**: ITA nel nome (il filtro resta); tlBadge via; "Stagione X" resta fuori dal nome; nessuna resa grafica locale | Q19, Q20 |
| T4 | **Campi meta**: releaseInfo range, released meta, released video con fuso, links Tier-1, hasScheduledVideos, runtime serie, trailerStreams · *(imdbRating: rimandato)* | Q1–Q7 |
| T5 | **Cache**: serve-stale su errore (Q12) + invalidazione al salvataggio della config pattern (Q24) · *niente componenti, niente `videos` separato* · *proiezione voto IMDb: slot pronto, fonte TBD* | Q12, Q24 |
| T6 | **Libreria**: riscrittura copertine al sync | Q25 |

**Dipendenze**: T2 dopo T1 (non si spegne ERDB prima che il pattern serva i poster). T3 dentro T1/T2 (stesso punto: `sanitizeCatalogMeta`). T4 e T5 indipendenti.

**Rimandato (fuori dai ticket)**: fonte del voto IMDb (Q8) — dataset IMDb locale da decidere quando si riprende.
