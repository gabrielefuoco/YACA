# Report fix pipeline annotazioni ITA (`services/doppiaggi-source`)

## 1. Tabelle Before / After

> Nota operativa: `ita_annotations.jsonl` è stato rigenerato da `services/doppiaggi-source/cli.js` contro il catalogo reale (`.cache/tmdb/movies.parquet` + `tv.parquet`, 108.209 titoli, più 909 record da MongoDB `anime_airing_state`, 87 pagine indice di Antonio Genna e 24 schede di dettaglio `anim-film` in cache). Il passaggio completo del demone (`tmdbDumpDaemon` / `scripts/convert_to_parquet.js`) **è stato saltato** perché `master_movies.jsonl` e `master_tv.jsonl` non sono presenti in questo workspace locale (e riscrivere `movies.parquet` invaliderebbe la freschezza di `catalog.duckdb`). I valori **After** sotto sono quindi misurati unendo il file rigenerato `.cache/tmdb/ita_annotations.jsonl` a `.cache/tmdb/movies.parquet` / `tv.parquet` con la stessa logica SQL di `scripts/convert_to_parquet.js` (`CASE WHEN ann.t IS NULL THEN false ELSE ann.ita END`).

### Criteri di accettazione (Job 1 & Job 2)

| Metrica | Before | After | Soglia richiesta | Esito |
|---|---:|---:|---:|---|
| **Animazione (film ≥1000 voti)** `ita=true` | 81 / 462 (**17,5%**) *(f=355, n=26)* | 408 / 462 (**88,3%**) *(f=52, n=2)* | ≥ 70% | **PASS** |
| **32 classici Disney/Pixar/DreamWorks** `ita=true` | 1 / 32 (**3,1%**) *(solo Luca)* | 32 / 32 (**100,0%**) | ≥ 90% | **PASS** |
| **Non-animazione (film ≥1000 voti)** `ita=true` | 3.673 / 4.533 (**81,0%**) *(f=419, n=441)* | 3.783 / 4.533 (**83,5%**) *(f=382, n=368)* | ≥ 78% (no regression) | **PASS** |
| **Originali italiani (`original_language='it'`, film)** | 531 / 4.311 (**12,3%**) | 4.311 / 4.311 (**100,0%**) | 100% | **PASS** |
| **Originali italiani (`original_language='it'`, serie TV)** | 41 / 264 (**15,5%**) | 264 / 264 (**100,0%**) | 100% | **PASS** |

### Copertura complessiva catalogo (dopo la rigenerazione)

| Sottoinsieme | Before `true` | After `true` | `false` | `null` |
|---|---:|---:|---:|---:|
| Film animazione ≥50 voti (n=2.946) | 300 (10,2%) | 1.136 (**38,6%**) | 1.752 | 58 |
| Film non-animazione ≥50 voti (n=33.485) | 11.545 (34,5%) | 13.263 (**39,6%**) | 18.731 | 1.491 |
| Tutti i film ≥50 voti (n=36.431) | 11.845 (32,5%) | 14.399 (**39,5%**) | 20.483 | 1.549 |
| Tutte le serie TV ≥20 voti (n=12.670) | 4.366 (34,5%) | 4.593 (**36,3%**) | 7.696 | 381 |
| Serie TV animazione ≥20 voti (n=3.049) | 1.153 (37,8%) | 1.200 (**39,4%**) | 1.782 | 67 |

Output `.cache/tmdb/ita_annotations.jsonl`: **28.110 righe** (`true`: **24.717**, `null`: **3.393**; 0 righe invalide, 0 `false`). In `.cache/tmdb/ita_annotations.meta.json`: `italianOriginals = { total: 4575, added: 3861, promotedFromNull: 129, alreadyTrue: 585 }`.

---

## 2. Elenco dei bug trovati e risolti (con misure)

1. **Hub `anim-film.htm` non instradato alle 6 sottopagine (`anim-film-1.htm`..`anim-film-6.htm`)** — `src/indici.js`
   - **Causa**: `KNOWN_PAGES.anim` conteneva `anim-film.htm`, che però è una pagina indice intermedia con **0 schede titolo** (`rel=0`), mentre i link effettivi ai lungometraggi d'animazione stanno su `anim-film-1.htm`..`anim-film-6.htm`.
   - **Misura**: **1.487 schede** di film d'animazione completamente saltate; da sola, la correzione porta i film animazione ≥1000 voti dal **7,4%** (solo AG, 34/462) al **79,0%** (365/462).
   - **Fix**: aggiunte `anim-film-1.htm`..`anim-film-6.htm` in `KNOWN_PAGES.anim` (87 pagine totali).

2. **`zoneToType` / `parseIndexPage` classificava `anim-film-*.htm` come `series` anziché `movie`** — `src/parse.js`
   - **Causa**: `zoneOrFile.split('-')[0]` produceva `'anim'`, mappato a `'series'`.
   - **Misura**: su 1.487 voci di `anim-film-1..6.htm`, **1.089** hanno candidati solo `movie` in TMDB contro 7 solo `tv`.
   - **Fix**: introdotta `normalizeZoneName()` che riconosce `anim-film` come zona dedicata con `type: 'movie'` e `isAnimZone: true`.

3. **Deduplica per solo `href` (`agMapByHref`) scartava 447 titoli alternativi e antologie** — `cli.js`
   - **Causa**: `cli.js` teneva solo la prima occorrenza di ogni `href`. Quando un `href` compare con titoli diversi in pagine diverse (es. `film1/frozen.htm` compare come `"Frozen"` in `film-7.htm` e come `"Frozen - Il regno di ghiaccio"` in `anim-film-2.htm`; `film1/lenottideisuperrobot.htm` contiene 7 film anime diversi; `film/laputa-ilcastnelcielo.htm` ha sia `"Castello nel cielo (Il)"` che `"Laputa - Il castello nel cielo"`), gli altri titoli venivano persi.
   - **Misura**: **493** `href` ripetuti sugli indici, di cui **447** con chiave titolo diversa (tra cui *Frozen - Il regno di ghiaccio*, 17.974 voti, rimasto `false`).
   - **Fix**: deduplica per chiave composta `href|key|year|type`.

4. **Match cross-tipo (`movie` ↔ `series`) in `R1_single_candidate`, `R2_exact_year`, `fuzzy_strict_single`** — `src/match.js`, `src/parse.js`
   - **Causa**: se il candidato aveva lunghezza 1 (es. serie fuori soglia Tier 1 ma film omonimo presente in `movies.parquet`), `R1` e `fuzzy_strict` assegnavano il match ignorando la discrepanza tra `ag.type` e `c.type`.
   - **Misura**: **517 falsi positivi cross-tipo** prima del fix (`telefilm` 207, `anim` 160, `soap` 69, `film` 65, `anim-film` 15, `film-corti` 1) — es. la telenovela *The Beach* su *The Beach* (film, 2000), la soap *Bianca* su *Bianca* (1984), l'anime *Alexander* su *Alexander* (2004), *Luca Tortuga* su *Luca* (Pixar), *8 mm* sulla serie anime *MM!*, *Eternal Sunshine of the Spotless Mind* sulla serie *Spotless*. Inoltre `film-mini.htm` (*Sceneggiati e miniserie TV*, 487 voci) risultava forzata a `movie`, nonostante **112** voci abbiano solo candidati `tv`, **95** solo `movie` e **75** entrambi.
   - **Fix**: filtraggio preventivo per tipo (`c.type === ag.type`) su tutte le zone a tipo certo, e marcatura esplicita di `film-mini` come zona mista (`type: null`). **0** match cross-tipo residui sulle zone tipizzate.

5. **Mancata disambiguazione per genere Animazione (`id: 16`) su `anim` / `anim-film`** — `src/match.js`
   - **Causa**: le pagine `anim` / `anim-film` contengono esclusivamente opere animate, ma il matcher non usava `genres` TMDB per scartare i remake live-action e i titoli non animati omonimi.
   - **Misura**: **25** film d'animazione ≥1000 voti rimanevano `null` per collisione con omonimi live-action (*Up*, *Inside Out*, *Soul*, *Coco*, *Mulan*, *Bambi*, *Dumbo*, *Lilo & Stitch*, *Dragon Trainer*, *Robin Hood*), e **21** voci `anim-film` assenti in TMDB producevano falsi positivi o `null` su film live-action (es. `transformers-anim.htm` → *Transformers* 2007 di Michael Bay; `piccoledonne1980.htm` → `null` su 5 adattamenti live-action; `topolino-itremosch.htm` → `null` su 6 *Tre Moschettieri* live-action).
   - **Fix**: quando il catalogo espone i generi TMDB e la voce proviene da zona `anim` / `anim-film`, i candidati vengono ristretti a `isAnim === true`.

6. **Token numerici a 1 cifra scartati dal fuzzy matching (`t.length > 1`)** — `src/match.js`
   - **Causa**: `extractTokens` filtrava `t.length > 1`, eliminando cifre singole come `0`, `2`, `3`, `4`, `9` dai sequel numerati.
   - **Misura**: impediva il match di *Bambi 2* e *Jujutsu Kaisen 0*, e causava falsi positivi come *8 mm 2* → *MM!* e *Cruel Intentions 2* (film) → *Cruel Intentions* (serie 2024).
   - **Fix**: conservati i token a singola cifra numerica (`/^\d$/`).

7. **Gap di normalizzazione su sottotitoli, suffisso `3D` e qualificatore `(Disney)`** — `src/parse.js`, `src/match.js`
   - **Causa & Misura**:
     - *Gli Incredibili* (AG `"Incredibili (Gli)"` vs TMDB `"Gli Incredibili - Una \"normale\" famiglia di supereroi"`) falliva il fuzzy per `df("incredibili") > 3`; **345** nuovi match esatti sul prefisso prima di `" - "` / `": "` (`main_prefix_single`).
     - *Megamind 3D* falliva il match per suffisso `" 3D"` (risolti anche *Capitan Harlock 3D*, *Gladiatori di Roma 3D*, ecc. in assenza di match esatto).
     - *Pinocchio (Disney)* falliva per qualificatore di studio non rimosso (`studioHint: 'disney'`).
   - **Fix**: lookup su `byMainKey` prima del fuzzy, ripiego controllato del suffisso `3d` solo se il match esatto è vuoto, estrazione `studioHint` per `(Disney)`.

8. **Omonimi `anim-film` privi di anno nell'indice vs mockbuster dello stesso anno** — `src/indici.js`, `src/parse.js`, `src/match.js`, `cli.js`
   - **Causa**: nell'indice alfabetico, classici come *Aladdin*, *Il libro della giungla*, *La bella e la bestia*, *La sirenetta*, *Cenerentola*, *Hercules*, *Alice nel Paese delle Meraviglie*, *Anastasia*, *A Christmas Carol*, *Il gobbo di Notre Dame*, *9*, *Il gatto con gli stivali* non riportano l'anno e collidono in TMDB con mockbuster direct-to-video omonimi (es. Golden Films 1992 *Aladdin*, 1997 *Hercules*).
   - **Misura**: **24** omonimi `anim-film` residui dopo il filtro genere; arricchendoli con `PRODUZIONE` (anno) e `REGIA` (registi) dalla propria scheda di dettaglio su `antoniogenna.net` (con cache su disco in `.cache/details/`), **22 su 24** si risolvono 1-a-1 (tutti i 13 ≥1000 voti, inclusi *Aladdin*, *Hercules*, *Anastasia* e *Il gobbo di Notre Dame* grazie alla regia).
   - **Fix**: `fetchDetailPage` + `parseDetailMeta` applicati solo agli omonimi `anim-film` irrisolti (`<= 50` per giro, fallback silenzioso se offline).

9. **Originali italiani (`original_language = 'it'`) mancanti in `ita_annotations.jsonl` e fallback lettura Parquet/DuckDB** — `src/match.js`, `src/writer.js`, `cli.js`
   - **Causa**: `cli.js` annotava solo titoli doppiati da AG/AnimeUnity (lasciando all'88% `false`/`null` i titoli nativi italiani: `531/4.311` film e `41/264` serie TV) e non leggeva i `.parquet` / `catalog.duckdb` quando i `master_*.jsonl` mancavano in locale.
   - **Fix**: `extractItalianOriginalRows` emette `ita: true` per tutti i titoli con `original_language === 'it'` (4.311 film + 264 serie = 4.575 righe unite con `mergeAnnotationRows`); `loadCatalogFromParquet` fornisce fallback da Parquet/DuckDB senza aggiungere dipendenze native obbligatorie a `services/doppiaggi-source/package.json`. Documentata la nuova semantica («disponibile in italiano») nell'header di `src/writer.js`.

10. **Bug minori nella CLI (`last-run.json` e fallback `--resolve-ids`)** — `cli.js`
    - **Causa**: `writeResult.diventatiDoppiati` (era `undefined`, il campo sta in `writeResult.diff.diventatiDoppiati`); fallback `--resolve-ids` senza file preesistente perdeva le righe `animeRows`. Corretto entrambi.

---

## 3. Bug / limiti trovati e lasciati aperti (con motivazione)

1. **Sezione `extra-docum.htm` non inclusa (`179` documentari/docuserie)**
   - **Misura**: `extra-docum.htm` contiene **179** schede (`movieOnly=13, tvOnly=63, both=3, none=100`), motivo per cui `Docuserie: true crime` in `spec.md` risulta a 0%.
   - **Motivo scelta**: `indici.js` esclude per contratto l'intera sezione `extra`/`altro` (contenente anche videogiochi, radio, pubblicità, audiolibri). Aggiungere `extra-docum.htm` richiede una decisione esplicita di prodotto e regole di disambiguazione dedicate (miste film/serie come `film-mini`), ma il dato misurato è pronto se si vorrà includerlo.

2. **Titoli non latini scartati dal matching lessicale (`9.287` record TMDB: `7.234` film, `2.053` serie)**
   - **Misura**: `normBase(title)` produce stringa vuota su titoli in caratteri CJK/cirillico/arabo/indiani; `551` di essi hanno `title_en` valorizzato e `0` hanno `original_language = 'it'`.
   - **Motivo scelta**: su Antonio Genna i titoli sono in italiano (o inglese per gli inediti), quindi `title_en` non copre i titoli italiani e può introdurre falsi positivi; inoltre per anime e titoli orientali intervengono `anime_airing_state` e `--resolve-ids`. Scartare i titoli non latini resta il comportamento atteso in `writer.js`.

3. **52 film d'animazione ≥1000 voti ancora `false` e 2 ancora `null`**
   - **Misura**:
     - I **2 `null`** (*Blame!* 2017 con due record `isAnim` del 2017 e stesso regista in TMDB, e *Toy Story of Terror* — cortometraggio/special TV vs movie) sono omonimie genuine non risolte con certezza.
     - Tra i **52 `false`**: cortometraggi Pixar/Disney muti o non presenti in `anim-film` (*Paperman*, *Piper*, *For the Birds*, *Bao*, *Geri's Game*, *Lava*, *Partly Cloudy*, *Presto*, *In a Heartbeat*, *Jack-Jack Attack*), oppure film i cui titoli italiani su AG differiscono dal titolo su TMDB (*Princess Mononoke* vs `"Principessa Mononoke"`, *5 cm al secondo* vs `"5 cm per second"`, *Flow - Un mondo da salvare* non presente su AG, *Jujutsu Kaisen 0 - Il film* vs titolo senza sottotitolo o anime). Risolubili in parte con un passaggio `--resolve-ids` (API TMDB `alternative_titles`), non eseguito in questo task.

4. **Omonimi `film` / `telefilm` / `anim` (non `anim-film`) privi di anno nell'indice**
   - **Misura**: rimangono `368` `null` tra i non-animazione ≥1000 voti (`3.372` `null` complessivi nel file).
   - **Motivo scelta**: applicare l'arricchimento da scheda di dettaglio a ~1.300 omonimi `film`/`telefilm` supererebbe di molto il budget di ~7s del timer `yaca-doppiaggi.service`; l'arricchimento è stato quindi limitato ai soli omonimi `anim-film` (24 pagine).

5. **Distinzione visiva badge `ITA` tra «doppiato» e «originale italiano» (Job 2)**
   - **Conseguenza**: come richiesto, l'inclusione di `original_language = 'it'` in `ita_annotations.jsonl` fa apparire il badge `ITA` anche sui titoli italiani nativi (4.311 film e 264 serie).
   - **Raccomandazione (non applicata al formatter)**: per chiarezza verso l'utente (soprattutto in *Cinema italiano* dove oggi quasi ogni locandina riceverebbe il badge `ITA`), il formatter Stremio dovrebbe valutare se omettere il badge `ITA` quando `original_language === 'it'` (tenendo `ita: true` per il filtro SQL) oppure usare una dicitura distinta (`ITA orig` vs `ITA dopp`). Questa decisione resta al worker di `src/stremio` / `frontend`.

---

## 4. File modificati

- [cli.js](file:///C:/Users/gabri/APP/YACA/services/doppiaggi-source/cli.js) — deduplica per scheda+chiave+anno+tipo+zona, fallback Parquet/DuckDB, arricchimento omonimi `anim-film` da scheda AG (dedup per `href` + `forceRefresh`), unione `original_language='it'` con conteggio in `meta.json` (`italianOriginals`), fix heartbeat `diventatiDoppiati` e fallback `--resolve-ids`.
- [indici.js](file:///C:/Users/gabri/APP/YACA/services/doppiaggi-source/src/indici.js) — aggiunte `anim-film-1..6.htm` in `KNOWN_PAGES.anim` (87 pagine) + scoperta dinamica sub-pagine hub `anim-film.htm`, e `fetchDetailPage` con cache su disco, `fallbackDirs`, TTL, `forceRefresh` e cache negativa (`.miss.json`).
- [parse.js](file:///C:/Users/gabri/APP/YACA/services/doppiaggi-source/src/parse.js) — `normalizeZoneName`, `anim-film` → `movie` (`isAnimZone: true`), `film-mini` → `null` (mista), rimozione `STUDIO_HINT_RE` a favore di `baseKey` + `qualifierHint` generico (ordine arbitrario con `(YYYY)` e articolo), `parseDetailMeta` delimitato e multi-`PRODUZIONE:`.
- [match.js](file:///C:/Users/gabri/APP/YACA/services/doppiaggi-source/src/match.js) — vincolo tipo su zone non miste, filtro `isAnim` per zone animazione, fallback `byKey` → `byMainKey` → `fuzzy_strict` non bloccato da `year_mismatch`, `qualifierMatchesCandidate`, disambiguazione registi per cognome+iniziale, conservazione cifre singole in `extractTokens`, `loadCatalogFromParquet`, `extractItalianOriginalRows`.
- [writer.js](file:///C:/Users/gabri/APP/YACA/services/doppiaggi-source/src/writer.js) — documentata nell'header la nuova semantica `ita: true` («disponibile in italiano») e la conseguenza sul badge `ITA`; supporto `opts.extraMeta` in `.meta.json`.
- [indici.test.js](file:///C:/Users/gabri/APP/YACA/services/doppiaggi-source/tests/indici.test.js), [parse.test.js](file:///C:/Users/gabri/APP/YACA/services/doppiaggi-source/tests/parse.test.js), [match.test.js](file:///C:/Users/gabri/APP/YACA/services/doppiaggi-source/tests/match.test.js), [cli.test.js](file:///C:/Users/gabri/APP/YACA/services/doppiaggi-source/tests/cli.test.js) — 124 test verdi (`node --test`).
- Artefatti rigenerati (non tracciati): `.cache/tmdb/ita_annotations.jsonl`, `.cache/tmdb/ita_annotations.meta.json`, `.cache/tmdb/ita_annotations.diff.json`, `services/doppiaggi-source/.cache/*`.

---

## 5. Second pass (fix da code review)

1. **Dedup key incompleta (`cli.js`) — Risolto**:
   - Aggiunto `entry.zone ?? ''` alla chiave `${entry.href}|${entry.key}|${entry.year ?? ''}|${entry.type ?? ''}|${entry.zone ?? ''}`.
   - Impatto misurato: i **6** `href` presenti sia in `film` sia in `anim-film` (tra cui *Bubble*, `movie:912598`, ora `ita: true`) conservano `isAnimZone: true` per la scheda in `anim-film` anziché essere sovrascritti da `film`.

2. **Early return `year_mismatch` + bug affini in `match.js` e `parseDetailMeta` — Risolto**:
   - In `disambiguatePool`, `year_mismatch` non interrompe il flusso quando un solo ramo fallisce per anno e `matchCatalog` prosegue su `qualifierHint`, `directors`, `byMainKey` e `fuzzy_strict` quando non c'è ancora un match certo.
   - Rimosso il pattern rigido su `(YYYY)`/`(The)`/studio a favore di un loop su parentesi finali `(YYYY)`, articoli e qualificatori generici (`baseKey` + `qualifierHint`).
   - Raffinato `directorsMatch` con confronto per cognome + iniziale/token intero (evitando falsi match da sottostringhe di nomi comuni) e `parseIsAnim` con word boundary `/\"id\"\s*:\s*16\b/`.
   - Corretto `parseDetailMeta` su schede con due blocchi `PRODUZIONE:` (prima studio senza anno, poi paese + anno, es. `film__imusicantidibrema.htm`): usa `matchAll` fino a trovare l'anno nella sezione `PRODUZIONE:`.
   - Impatto misurato: *I musicanti di Brema* (1997) matcha `movie:78694` (*La banda del rock - I musicanti di Brema*, `ita: true`) invece di restituire `no_candidate_in_db`, e *I dodici mesi* (1980) passa a `true` (`movie:80536`); *Bubble* (`movie:912598`) passa a `true`; *Blame!* (`movie:409421`) resta `null` per omonimia genuina nel 2017; la copertura totale sale da `28.068` (`true: 24.696`) a `28.110` (`true: 24.717`, +21 `true` netti inclusi i +2 film non-animazione ≥1000 voti: `3.781 → 3.783`, +10 non-anim >=50 e +6 TV >=20).

3. **Rimozione `STUDIO_HINT_RE` hardcodata su Disney — Risolto**:
   - Eliminata l'espressione regolare cablata su `(disney)` e la proprietà nascosta `_extraItalianOriginals` (sostituita dal valore normale di ritorno e da `extractItalianOriginalRows`).
   - Generalizzata la logica tramite `qualifierHint`: ogni qualificatore tra parentesi in coda al titolo viene usato solo come *hint* disambiguante contro titolo originale / tagline / case di produzione quando `baseKey` corrisponde. Testato con `Pinocchio (1940) (Disney)` -> `movie:10895` (`ita: true`).

4. **Cache negativa, TTL, `forceRefresh` e dedup `href` in `fetchDetailPage` (`indici.js`, `cli.js`) — Risolto**:
   - Deduplicati gli URL `href` prima del ciclo di fetch in `cli.js` step 4b e propagato `forceRefresh`.
   - Aggiunto a `fetchDetailPage`: `ttlMs`, `forceRefresh`, `fallbackDirs`, log d'errore/fallback e marcatore di cache negativa (`<safeName>.miss.json`) per evitare di ri-scaricare sullo stesso giro o nei giri successivi URL in `!res.ok`, payload sotto `minBytes` o errori di rete.

5. **Voci `anim-film` con candidati solo `tv` (7) o senza genere 16 (21) — Lasciato invariato (misurato)**:
   - **7 voci `anim-film` con `movie=0, tv(isAnim)>=1`**: es. *Halo: The Fall of Reach*, *LEGO Hero Factory*, *Pippi Calzelunghe*, *Space Adventure Cobra*, *Tarzan e Jane*, *L'audacia degli X-Men*, *Il gatto col cappello*. Non è stato attivato un fallback automatico su `tv` perché le verifiche sul catalogo reale mostrano falsi positivi cronologici/di edizione (es. `film/tarzanejane.htm` Disney 2002 → `tv:69450` serie Netflix 2017; *Il gatto col cappello* 1971 → serie TV 2010). Restano scartate per coerenza di tipo (`movie`).
   - **21 voci `anim-film` con film TMDB privi di `genre 16`**: in prevalenza collisioni omonime con film live-action (*Transformers*, *Padre Pio*, *Piccole donne*, *I tre moschettieri*, *Il paradiso può attendere*, *Kamasutra*). Mantenere il vincolo `isAnim !== false` evita di introdurre falsi positivi su live-action.

6. **Titoli non latini (`9.287` record TMDB: `7.234` film, `2.053` serie TV) — Documentato come limite noto**:
   - Misura verificata con `normBase` su `movies.parquet` (90.613) e `tv.parquet` (17.596): **9.287** record hanno `normBase === ''` (`7.234` film, `2.053` TV; `551` hanno `title_en`/`name_en`; `0` hanno `original_language = 'it'`).
   - Un lookup su `title_en`/`name_en` tocca appena `34` schede AG e introduce quasi solo collisioni false cross-lingua (es. *Psycho* tamil 2020 vs Hitchcock, *Suits* arabo 2022 vs USA, *Criminal Minds* coreano 2017 vs USA, *Noise* coreano 2025 vs USA). Il percorso sicuro per questi titoli resta `anime_airing_state` + `--resolve-ids` (API TMDB `alternative_titles` italiane).

7. **Conteggio esplicito promozioni originali italiani (`129`) e stato badge `ITA`**:
   - Le **129** promozioni `null → true` per titoli `original_language = 'it'` sono intenzionali (un titolo italiano è in italiano a prescindere dall'omonimia di doppiaggio) e sono esposte in `ita_annotations.meta.json` (`italianOriginals.promotedFromNull: 129`, `added: 3861`, `alreadyTrue: 585`, `total: 4575`) e nei log CLI.
   - Nota: sul ramo Stremio (`src/stremio/badges.js`, `src/stremio/meta.js`, non toccato da questo task) l'orchestratore ha già allineato il badge `ITA` disattivandolo sugli originali italiani mentre `ita` nel catalogo/parquet significa «disponibile in italiano».

8. **Test aggiunti nel secondo pass e verifiche eseguite**:
   - `cd services/doppiaggi-source && node --test`: **124/124 PASS** (inclusi routing end-to-end `anim-film.htm → anim-film-1..7.htm`, `fetchDetailPage` su `!res.ok` / `< minBytes` / network throw / `fallbackDirs` / cache negativa / `forceRefresh`, CLI step 4b + merge `original_language='it'` incluse promozioni `null → true`, `I musicanti di Brema (1997)`, `qualifierHint`, registi non latini, `(YYYY)`/`(The)`/`(Disney)`, 3 omonimi, multi-`PRODUZIONE:` in `parseDetailMeta`).
