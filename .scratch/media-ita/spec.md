# Cataloghi «solo in italiano»: prototipo

Status: needs-triage
Type: prototype

## Destination

Usare la lista dei doppiaggi italiani che già abbiamo per **filtrare**, non solo per **badgare**. Oggi l'utente vede l'overlay ITA sul poster ma non può chiedere «solo roba in italiano». Qui si decide *dove* mettere quel filtro, con i numeri alla mano.

## Cosa esiste già (e non va reinventato)

**Il dato.** Colonna `ita` nel parquet, sia `movies` che `tv`, prodotta da `services/doppiaggi-source`:

| fonte | cosa copre |
|---|---|
| **Il Mondo dei Doppiatori** (antoniogenna.net) | indici `film`, `telefilm`, `anim`, `soap` (79 pagine, `altro.htm` escluso) |
| **AnimeUnity** via `anime_airing_state` | anime, inclusi i film con la regola dei ≤3 episodi |

Merge con precedenza `true > null > assente`, e «mai declassare un true». Tre stati:

| stato | significato |
|---|---|
| `true` | doppiaggio **documentato** |
| `null` | omonimia irrisolta (c'è un doppiaggio, non sappiamo di quale opera) |
| assente → `false` | **nessuna traccia** — non è la prova che non sia doppiato, è l'assenza di riscontro |

Copertura sul catalogo sopra soglia (film ≥50 voti, serie ≥20):

| | titoli | `ita` true | false | null |
|---|---:|---:|---:|---:|
| film | 36.431 | **11.845 (32%)** | 22.490 | 2.096 |
| serie | 12.670 | **4.366 (34%)** | 7.822 | 482 |

**Il filtro.** `F.onlyIta(strict)` produce `"ita" IS NOT FALSE` (default: confermati + incerti) oppure `"ita" IS TRUE` (strict). `onlyIta`, `isDubbed` e `strictIta` sono già gestiti da `buildPresetFromFilters` e dichiarati in `capabilities.js`.

**Il badge.** `_itaBadge` → overlay `ITA` sul poster e prefisso `ITA - EP 12` sui nuovi episodi anime. Per i 21 cataloghi che non passano dal parquet (Trakt, hero, watchlist, simulcast) c'è uno snapshot in RAM da `ita_annotations.jsonl` (`src/catalog/itaAnnotations.js`, ~1,6 MB, TTL 60s).

**Chi lo usa oggi:** nessun preset e nessuna schermata. `onlyIta` arriva solo dai filtri di ricerca del Creator/AI (`src/api/configurazione.js`).

## Due problemi misurati che decidono il progetto

### 1. «doppiato» non è «in italiano»

| catalogo | titoli | `ita IS TRUE` | `ita IS TRUE OR lingua='it'` |
|---|---:|---:|---:|
| Cinema italiano | 645 | **139 (22%)** | **645 (100%)** |
| Commedie italiane | 580 | 111 | **580** |

I film italiani non sono doppiati: sono originali. Un filtro scritto male qui cancella il 78% del nostro catalogo più identitario. La regola corretta è **«disponibile in italiano»** = doppiato **oppure** lingua originale italiana.

### 2. Su interi filoni la resa crolla

Con `ita IS TRUE`:

| catalogo | titoli | in italiano | resa |
|---|---:|---:|---:|
| I più votati di sempre (Film) | 4.995 | 3.754 | **75%** |
| Commedie romantiche | 1.959 | 1.100 | 56% |
| Popolari (Serie) | 5.907 | 2.910 | 49% |
| Popolari (Film) | 23.471 | 10.268 | 48% |
| Horror: i migliori | 679 | 354 | 52% |
| Anime popolari | 1.027 | 361 | 35% |
| Nordic noir | 112 | 28 | 25% |
| **K-drama: romantici** | 222 | **9** | **4%** |
| **Bollywood & cinema indiano** | 604 | **12** | **2%** |
| **Docuserie: true crime** | 64 | **0** | **0%** |

Un interruttore **globale** svuoterebbe K-drama, Bollywood e tutte le docuserie: l'indice Genna non le copre. Il filtro va quindi **acceso catalogo per catalogo, solo dove ha resa**, e mai sui cataloghi la cui lingua originale è già l'italiano (dove è la regola del punto 1 a fare il lavoro).

## Le quattro forme possibili

| forma | come si vede | costo | rischio |
|---|---|---|---|
| **A. Interruttore di profilo** | una casella «solo contenuti in italiano», vale per tutto (cataloghi, hero, watchlist) | basso | svuota i filoni del punto 2; cambia la natura di hero e watchlist; un utente lo accende e pensa che l'addon sia rotto |
| **B. Varianti ITA curate** | 6-8 scaffali in più accanto ai fratelli: «Popolari in italiano», «I più votati in italiano»… | medio | più cataloghi da scorrere; il nome deve dire il medium e la lingua senza diventare illeggibile |
| **C. Flag per catalogo nel preset** (`onlyIta: true`) | la variante nasce dal preset, quindi la stessa cosa di B ma senza decidere a mano quali | medio | chi crea un preset nuovo può accenderlo su un catalogo a resa 2% e non accorgersene |
| **D. Filtro alla Stremio** (menu «Lingua» come il menu «sortBy») | l'utente sceglie per riga: tutte / solo italiano | medio | nessuno sulla paginazione, **se** il filtro finisce nella `where` SQL (e ci finisce): il taglio avviene prima di `LIMIT`. Il costo vero è il manifest: ogni opzione aggiunge byte al tetto di 8 KB |

## Il dato NON è pronto: due buchi sistematici (misurati)

Prima di decidere dove mettere l'interruttore, va detto che **oggi il filtro mentirebbe**. La colonna `ita` non copre due famiglie intere:

| gruppo (film ≥50 voti) | n | `true` | `false` | `null` |
|---|---:|---:|---:|---:|
| **animazione** | 2.946 | **10%** | 86% | 4% |
| non animazione | 33.485 | 34% | 60% | 6% |
| **animazione ≥1000 voti** | 462 | **18%** | **77%** | 6% |
| **non animazione ≥1000 voti** | 4.533 | **81%** | 9% | 10% |
| film italiani (lingua `it`) | 1.778 | 17% | 79% | 4% |

Il confronto che chiude la questione è fra i film più votati: dove il non-animazione è all'81% `true`, l'animazione sta al 18%. Testati 32 classici Disney/Pixar/DreamWorks: **31 su 32 sono `false` o `null`** — *Biancaneve*, *Aladdin*, *Il libro della giungla*, *Ratatouille*, *Gli Incredibili*, *Alla ricerca di Nemo*, *Monsters & Co.*, *Up*, *Inside Out*, *Frozen*, *Oceania*, *Soul*, *Kung Fu Panda*, *Madagascar*, *L'era glaciale*. L'unico `true` è *Luca*.

Non è «l'indice non copre il cinema d'animazione»: Genna ha una zona dedicata (`anim`, 26 pagine, `anim-film.htm` inclusa). È un problema di **parse o di matching** di quella zona, e finché c'è un catalogo «solo in italiano» senza *Il re leone* e *Toy Story* è peggio di non averlo.

### Gli incerti (`null`) invece sono quasi tutti doppiati

Campione dei 25 `null` più popolari: *Matrix*, *Fight Club*, *Avatar*, *Harry Potter e i Doni della Morte 2*, *Iron Man*, *Alice in Wonderland*, *Whiplash*, *Napoleon*, *Parasite*, *Black Widow*, *Supergirl*, *Toy Story 5*. Sono ambiguità di omonimia («Matrix», «Obsession», «Superman» hanno decine di voci), non «forse non doppiato».

Quindi la modalità giusta è **permissiva** (`ita IS NOT FALSE`), al contrario di quanto avevo proposto prima: escludere i `null` butterebbe fuori Matrix e Fight Club.

Un segnale di controllo l'ho provato e **non serve**: la lingua italiana fra le `spoken_languages` TMDB è al 7% in tutti e tre gli stati — non distingue niente.

## Cosa proporrei per il prototipo

Scelte dall'utente: **forma A + D** (interruttore di profilo e menu «Lingua» per riga), niente varianti curate. Ordine di lavoro proposto:

**0. Riparare il dato (bloccante).** Capire perché la zona `anim` non atterra: parse di `anim.htm`/`anim-film.htm` o matching dei titoli. Criterio di uscita: animazione ≥1000 voti con `true` ≥70% (oggi 18%). Senza questo, ogni interruttore è una bugia.

**1. Semantica.** «In italiano» = `ita IS NOT FALSE OR original_language = 'it'`. I `null` restano dentro (sono Matrix e Fight Club), gli italiani restano dentro (non sono «doppiati», sono originali), i `false` restano fuori — **ma solo dopo il punto 0**, altrimenti restano fuori anche Shrek e Il re leone.

**2. Interruttore di profilo.** `profile.settings.onlyIta`; alla costruzione della `where` il router inietta il filtro in un punto solo. I cataloghi che non passano dal parquet (hero, watchlist) hanno bisogno dello snapshot `ita_annotations.jsonl`: **oggi il file non c'è** in questo ambiente, quindi i badge ITA sono spenti e l'interruttore non li coprirebbe. Da decidere se filtrarli o dichiararli esclusi.

**3. Menu «Lingua» per riga.** `extra: [{ name: 'lingua', options: ['Tutte', 'Solo italiano'] }]` accanto a `sortBy`; il parametro entra nella `where` **prima** di `LIMIT`, quindi la paginazione resta corretta. Da misurare sul tetto di 8 KB del manifest: con 25 preset siamo già a 8,1 KB.

**4. Guardia di resa.** Con il filtro attivo alcuni cataloghi crollano (K-drama 9/222, Bollywood 12/604, docuserie 0/64). Serve o un avviso in dashboard con l'elenco dei cataloghi che restano sotto i 20 titoli, o la possibilità di escludere un singolo catalogo dal filtro.

## Questioni aperte

- **Il file `ita_annotations.jsonl` non c'è in questo ambiente** (`.cache/tmdb`, `/data/tmdb`, `./data`: nessuno). La colonna del parquet è piena, quindi il filtro funzionerebbe, ma i **badge ITA oggi sono spenti in locale** e `ingestionStatus` segna rosso. È solo il mio ambiente o anche il server? Va rigenerato da `doppiaggi-source`.
- **Serie**: l'indice dice «la serie è doppiata», non «tutte le stagioni». Una serie con 5 stagioni può avere solo la prima in italiano. Ci fidiamo o serve un segnale per stagione?
- **Chi ripara la zona `anim`**: è un lavoro su `services/doppiaggi-source` (parse + matching), misurabile con la tabella qui sopra come criterio di accettazione.
- **Hero e watchlist**: filtrarli con lo snapshot (che va rigenerato) o dichiararli fuori dal filtro?


## Stato del lavoro (29/11/2026)

| punto | stato |
|---|---|
| 0. riparare la zona `anim` | **fatto**: animazione ≥1000 voti da 17,5% a **88,3%**, i 32 classici Disney/Pixar 32/32, non-animazione 81% → 83,4% (nessuna regressione) |
| 1. semantica «in italiano» | **fatto**: `ita: true` = «disponibile in italiano» (doppiato **o** `original_language = 'it'`). Il badge `ITA` anche sui poster degli italiani è una **richiesta esplicita dell'utente**; il filtro `F.onlyIta()` tiene comunque l'OR sulla lingua come rete di sicurezza |
| 2. interruttore di profilo | **fatto**: `profiles[].settings.onlyIta`, filtro iniettato nella `where` prima di `LIMIT`; hero/watchlist/ricerca esclusi e dichiarati |
| 3. menu «Lingua» per riga | **fatto**: `extra: [{ name: 'lingua', options: ['Tutte','Solo italiano'] }]`, valore piegato in `onlyIta` dentro `catalogHandler`; `VERSIONE_MANIFEST` 1.2.0 → 1.3.0 |

### Sul cambiamento di semantica (recepito dalla review)

Il revisore ha bloccato il primo giro perché marcare gli originali italiani come `ita` sposta il
significato da «doppiato» a «in italiano» senza aggiornare i consumatori. Risolto così:

- `ita` = **«disponibile in italiano»** (documentato in `src/catalog/itaAnnotations.js`);
- il badge `ITA` continua a voler dire **«doppiato»**, e `badges.js`/`meta.js` lo spengono sulle
  opere con `original_language = 'it'` (test: `tests/itaBadgeOriginaleItaliano.test.js`);
- le 129 promozioni `null → true` di opere italiane restano: sotto la nuova semantica sono corrette,
  l'ambiguità che si perde riguardava quale voce dell'indice avesse fatto match, e nessun consumatore
  la usa. Vanno contate nel report del giro;
- `CAP_CAMBI` del diff 5.000 → 20.000, altrimenti il primo deploy reale troncherebbe proprio il report
  dei cambi legittimi (~4.000 originali italiani + ~1.500 animazioni).

### Cosa resta aperto (secondo giro, in corso sullo stesso slave)

Vedi `.scratch/media-ita/reports/review-genna.md`: dedup senza `isAnimZone`, il ritorno anticipato
sull'anno che salta i registi (*I musicanti di Brema*), `STUDIO_HINT_RE` cucito su «(Disney)»,
`fetchDetailPage` senza cache negativa né dedup per href, le 7 voci `anim-film` che su TMDB sono
serie, e il buco più grande: **7.235 film e 2.053 serie con titolo non latino** (`normBase === ''`)
non vengono mai annotati.


## Decisione finale sulla semantica (29/11/2026, dopo due review)

Le due review hanno bloccato (correttamente) la strada «marca gli italiani come `ita`»: il flag
serve a **tre consumatori con bisogni diversi** — il badge/poster vuole «doppiato», il filtro vuole
«in italiano», il pavimento di ingestione accetta entrambi — e un solo campo non può dire due cose
senza mentire a uno dei tre. Marcare i 4.575 italiani faceva comparire il badge `ITA` su ogni film
italiano e accodava ~4.000 build di poster `_ITA` inutili (`scripts/erdb-builder/dump-list.js:74`,
`dump-list-anime.js:130`, coda del diff), e su `meta.js` la lingua veniva perfino cancellata prima
della cache.

**Scelta: il flag resta «doppiaggio documentato», la regola «in italiano» va nel filtro.**

```js
onlyIta: (strict) => strict
  ? `("ita" IS TRUE OR "original_language" = 'it')`
  : `("ita" IS NOT FALSE OR "original_language" = 'it')`
```

Effetti, misurati sul parquet attuale (colonna `ita` ancora quella vecchia, vedi deploy):

| catalogo | titoli | con il filtro | resa |
|---|---:|---:|---:|
| Cinema italiano | 645 | 645 | **100%** |
| Commedie italiane | 580 | 580 | **100%** |
| Popolari (Film) | 23.471 | 12.668 | 54% |
| Docuserie: true crime | 64 | 8 | 13% |
| K-drama: romantici | 222 | 13 | 6% |
| Bollywood | 604 | 24 | 4% |

Il badge, i poster e la coda del diff restano **intoccati**: nessuna guardia sulla lingua da
aggiungere in cinque punti, nessuna cache poster da rigenerare per gli italiani.

## Prima del deploy in produzione

1. **Ricostruire il parquet** (`tmdbDumpDaemon` + `convert_to_parquet`): oggi la colonna `ita` è
   quella vecchia, quindi né la correzione dell'animazione né il filtro hanno effetto reale.
2. **Rigenerare le annotazioni** dopo il revert del marcatore (in corso sullo stesso slave).
3. **Cache poster**: i titoli animati che guadagnano `ita=true` prendono il badge `ITA`, quindi la
   cache va rigenerata una volta (non per gli italiani: non lo prendono).
4. Il diff ha il tetto a 20.000: il primo giro reale produrrà ~1.500 cambi legittimi, sotto il tetto.


## Esito finale (verificato da me, non solo riferito)

Artefatto dopo il revert: **24.249 righe**, 20.727 `true`, 3.522 `null`.

| metrica | prima del fix | dopo |
|---|---:|---:|
| animazione ≥1000 voti | 81/462 (17,5%) | **408/462 (88,3%)** |
| 32 classici Disney/Pixar | 1/32 | **32/32** |
| non animazione ≥1000 voti | 3.673/4.533 (81,0%) | **3.736/4.533 (82,4%)** |
| italiani con doppiaggio documentato | 572/4.575 (12,5%) | **585/4.575 (12,8%)** — il marcatore è stato rimosso |

La guardia del 2% di `writer.js` **ha fatto il suo lavoro**: il write senza override è stato rifiutato
(i `true` calavano del 16,1%), quindi la scrittura è passata con `--ignore-guard` e il motivo a log
(`rev-genna2: revert marcatura automatica original_language=it`). Il diff registra 3.990 cambi, tutti
rimozioni: nessun `true` nuovo, nessuno perso a caso.

I tre casi che la marcatura aveva toccato sono tornati al loro stato onesto: *La vita è bella*
(movie:637), *Pinocchio* 2019 (movie:413518), *8½* (movie:422) sono di nuovo `null` — ambiguità
irrisolta, non «doppiato».

Test: **125/125** sul servizio, **37/37** sui consumatori runtime, **308** sulle aree dei cataloghi.


## Ultima parola sulla semantica (29/11/2026, richiesta esplicita)

> «anche i poster degli italiani devono avere il badge ita»

Con questa richiesta il marcatore torna, e diventa **la scelta giusta**: `ita: true` = «disponibile
in italiano», un solo significato letto da tutti i consumatori.

| consumatore | cosa legge | effetto sugli italiani |
|---|---|---|
| filtro «solo in italiano» | `ita` (+ OR sulla lingua, difensivo) | inclusi |
| badge `ITA` sulla card | snapshot delle annotazioni | **badge acceso** (richiesto) |
| poster `_ITA` | `ita` dal parquet | **variante generata** (richiesto) |
| pavimento di ingestione | `ita` o `original_language` | invariato |

Le due review precedenti bloccavano perché il badge e i poster venivano toccati **senza che fosse
una richiesta**. Ora lo è, e il costo è dichiarato: **~3.990 build di poster `_ITA`** al primo giro,
una volta sola, più un diff che le registra (tetto a 20.000, sotto).

La versione «italiano nel filtro soltanto» resta scritta sopra in questo file perché è l'alternativa
a costo zero, se un giorno il badge sugli italiani dovesse sembrare rumore: si toglie il marcatore
dalla pipeline e si tiene l'OR in `F.onlyIta`.


## Chiusura: parquet aggiornato e tutto verificato (30/11/2026)

Il parquet qui **non** si poteva ricostruire con il converter ufficiale (mancano i dump `master_*.jsonl`
di TMDB), ma la colonna `ita` è un LEFT JOIN sulle annotazioni: `.scratch/media-ita/data/refresh-ita-column.js`
la riscrive da sola, con la stessa semantica del converter (`CASE WHEN ann.t IS NULL THEN false ELSE ann.ita END`)
e senza toccare nessun altro campo. Backup: `movies.parquet.bak`, `tv.parquet.bak`.

| | prima | dopo |
|---|---:|---:|
| movies, righe con `ita = true` | 14.305 | **19.228** |
| movies, `ita` null | 4.082 | 2.905 |
| tv, `ita = true` | 5.102 | **5.446** |
| tv, `ita` null | 659 | 488 |

I classici che il bug teneva fuori ora sono dentro: **Shrek, Il re leone, Toy Story, Alla ricerca di
Nemo, Ratatouille, Up, Inside Out → `ita = true`**.

Filtro «solo in italiano» sul dato nuovo:

| catalogo | titoli | con il filtro | resa |
|---|---:|---:|---:|
| Cinema italiano | 645 | 645 | **100%** |
| Commedie italiane | 580 | 580 | **100%** |
| Horror: i migliori | 679 | 431 | 63% |
| Popolari (Film) | 23.471 | 13.303 | 57% |
| Popolari (Serie) | 5.907 | 3.277 | 55% |
| K-drama: romantici | 222 | 14 | 6% |
| Docuserie: true crime | 64 | 3 | 5% |
| Bollywood | 604 | 20 | 3% |

Le ultime tre sono la ragione dell'avviso in dashboard: chi accende l'interruttore deve sapere che
K-drama, Bollywood e docuserie restano quasi vuoti.

Verifiche finali: `audit.js` → 254 preset, nessun problema · **271** test sulle aree toccate ·
**126** sul servizio · diff delle annotazioni: 3.990 `diventatiDoppiati`, 0 persi, sotto il tetto.

## Resta un solo passo, e non si può fare qui

La coda dei poster è Redis (`event_queue:in_attesa`) e in locale non c'è (`ECONNREFUSED`). Dove gira
lo stack:

```bash
node scripts/push-diff-in-coda.js   # accoda i 3.990 cambi dal diff delle annotazioni
```

poi il drenaggio (`src/posters/drenaCodaPoster.js`, timer dell'app) costruisce le varianti `_ITA`.
Una tantum, e stavolta è la cosa giusta: **i poster degli italiani devono avere il badge**.
