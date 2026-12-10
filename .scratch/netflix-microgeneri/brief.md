# Brief condiviso — nuovi cataloghi YACA (5 slave)

Leggi tutto prima di toccare qualsiasi file. Il tuo compito specifico è in fondo, nella tua sezione.

## Cos'è YACA (il minimo per non sbagliare)

Addon Stremio che serve cataloghi **già filtrati** sul catalogo TMDB locale (`.cache/tmdb/*.parquet`: 97.847 film, 19.649 serie). Non c'è AI nel giro: ogni catalogo è un preset curato, cioè un blocco di query in stile TMDB tradotto in SQL da `buildPresetFromFilters` (`src/indice/duckDbProvider.js`). I preset vivono in `src/catalog/presets.js`; le voci nuove che scrivi tu finiscono in un file separato già agganciato lì.

I cataloghi si **misurano**, non si indovinano. Un catalogo che promette «Cinema britannico» e dentro ci mette *Interstellar* è un catalogo rotto, anche se il numero è alto.

## Regole di naming (deciso dall'utente — non cambiarle)

1. **Sentence case**: «Commedie romantiche», non «Commedie Romantiche».
2. **Italiano**. Si tiene l'inglese solo se è il nome proprio della cosa (Nordic noir, Heist, Donghua, Slasher).
3. **Il medium nel nome solo per le coppie**: quando lo stesso tema esiste in film e serie, il suffisso va su **entrambi** — «Vampiri (Film)» / «Vampiri (Serie)». Un catalogo che esiste in un solo medium non lo dichiara: lo dice già la scheda Film/Serie di Stremio.
4. **Niente nomi copiati da Netflix**: la lista Netflix è solo una mappa dei temi. Il nome lo scrivi tu, corto e chiaro.
5. Mai due nomi uguali o quasi uguali a un preset esistente. Controlla `.scratch/netflix-microgeneri/data/presets.json` (i 163 esistenti con id, nome, tipo, categoria).

## Formato di una voce

Identico a un elemento di `rawPresets` in `src/catalog/presets.js`. Solo numeri, nessun import:

```js
{
    id: 'preset_cinema_british',            // snake_case, unico, prefisso preset_
    name: 'Cinema britannico',              // regole sopra
    emoji: '🎩',                            // uno solo, pertinente
    category: "🌍 Cinema dal Mondo",        // una delle categorie della tua sezione
    type: 'movie',                          // 'movie' | 'series'
    presentation_strategy: 'popularity',    // sempre così
    queries: [{
        strategy: 'discovery',
        with_genres: 28,                    // numeri, OR con '|' o ','  — vedi sotto
        with_keywords: '123|456',
        without_keywords: '210024',         // obbligatorio sui cataloghi non-anime di serie/film animati
        with_original_language: 'en',
        with_origin_country: 'GB',
        without_origin_country: 'US',       // per togliere le coproduzioni USA
        sort_by: 'popularity.desc',         // oppure 'vote_average.desc'
        'vote_count.gte': 50
    }]
}
```

`require('./presets')` **non** serve: il file esporta direttamente l'array.

### Trappole note (verificate, non ipotesi)

- La tabella `tv` **non ha** i generi Horror (27), Thriller (53), Romance (10749), War (10752), Sci-Fi (878), Fantasy (14). Per le serie si usano le keyword: 6152 supernatural, 256183 supernatural horror, 12565 psychological thriller, 9840 romance, 4565 dystopia, 10765 = «Sci-Fi & Fantasy» come genere TV.
- `with_genres` con la virgola nella sintassi TMDB significa AND; con `|` OR. Se ti serve un AND esplicito scrivi `_andGenres: [27, 35]` **nel blocco queries solo per la misura** e poi segnalalo: nella voce finale l'AND si fa con generi in virgola (es. `with_genres: '35,10749'`).
- Per escludere l'animazione giapponese dai cataloghi non-anime: `without_keywords: '210024'`.
- `with_crew` / `with_cast` esistono solo per i film (le serie usano `created_by`).
- Soglie: film `vote_count.gte: 50` (usa 100-200 per i cataloghi «importanti»), serie `vote_count.gte: 20`.
- **Ogni catalogo deve avere almeno 60 titoli reali; sotto i 150 meglio non farlo.** Se un tema non arriva a 60, scartalo e scrivilo nel report.

## Strumenti (usali, non stimare)

```bash
# misura + campione (parquet in memoria, veloce, nessun lock)
node .scratch/netflix-microgeneri/data/try.js --kw 207317 --min-votes 50 --limit 15
node .scratch/netflix-microgeneri/data/try.js --type series --kw 158718 --min-votes 20
node .scratch/netflix-microgeneri/data/try.js --genre 27 --and-genre 35 --limit 20
node .scratch/netflix-microgeneri/data/try.js --country GB --without-origin-country US --min-votes 50

# cercare le keyword per nome (senza '*' = nome esatto, con '*' = contiene)
node .scratch/netflix-microgeneri/data/try.js --kw-name "dark comedy" --limit 12

# motore vero (obbligatorio per gli anime, che passano da anime_mappings)
node .scratch/netflix-microgeneri/data/try.js --engine --type series --lang ja --genre 16 --kw 14643
```

`.scratch/netflix-microgeneri/data/keywords.json` è il dizionario completo: nome → `{id, movies, tv}` di 38.329 keyword. Usalo per esplorare (`node .scratch/netflix-microgeneri/data/lookup.js dark comedy satire`), poi verifica con `try.js`.

`--sort` accetta `quality` (default, media bayesiana), `popularity`, `votes`, `rating`, `newest`.

## Metodo di lavoro (obbligatorio)

Per **ogni** catalogo della tua lista:

1. **Trova le keyword**: parti dai nomi dei concetti, non dagli id. Prova 3-6 candidati, anche combinazioni (una keyword da sola spesso è troppo stretta o troppo larga).
2. **Misura** con `try.js`. Annota il totale.
3. **Guarda i primi 15 titoli.** Chiediti: sono davvero quel tema? Ci sono intrusi? Manca l'ovvio? Se il campione è imbarazzante, il catalogo non si fa.
4. **Bilancia le esclusioni**: per ogni `without_keywords` che aggiungi, rimisura e controlla che il taglio sia chirurgico e non demolitivo.
5. **Scrivi la voce** nel tuo file, con il filtro più semplice che ottiene il risultato (una keyword buona batte cinque).
6. Se un tema **non sta in piedi**, non forzarlo: mettilo nel report con il numero misurato e il motivo.

## Cosa consegni

1. Il tuo file `src/catalog/presets/<tuo>.js` con le voci, ordinate per categoria.
2. Un report `.scratch/netflix-microgeneri/reports/<tuo>.md`, una sezione per catalogo:

```md
## Cinema britannico — `preset_cinema_british` (movie)
Filtro: with_origin_country GB, without_origin_country US, vote_count>=50
Totale: 2.350
Campione: Il pianista 2002 · The Father 2020 · Trainspotting 1996 · ...
Scartati: solo GB senza esclusione US → 4.275 ma dentro Interstellar/Inception (coproduzioni USA)
Note: «Paris, Texas» resta dentro, è coproduzione UK/DE/FR.
```

Più una riga finale con i temi che hai **scartato** e perché (numero misurato).

## Cosa NON tocchi

`src/catalog/presets.js`, `src/indice/*`, il frontend, i test, i file degli altri slave. Se ti serve un helper che non esiste, scrivilo nel report: lo aggiunge chi coordina.

## Verifica finale (obbligatoria)

```bash
node -e "const {getPresets}=require('./src/catalog/presets'); const p=getPresets(); console.log(p.length); console.log(p.filter(x=>x.category==='<la tua categoria>').map(x=>x.id+' | '+x.name).join('\n'))"
```

Deve stampare `163 + quanti ne hai aggiunti tu`, senza errori né warning di validazione. Se `presets.js` esplode, il problema è nel tuo file.

Rispondi alla fine con: catalogo → totale misurato, in una tabella. Niente prosa.

---
---

# Le 5 sezioni

## A — `src/catalog/presets/mondo.js` · categoria `🌍 Cinema dal Mondo`

Oggi YACA ha solo: Italia, Francia, Corea, India (Bollywood), Turchia (dizi), Asia-action. Manca il resto del mondo.

Temi da valutare (tutti `type: 'movie'` salvo dove aggiungi il gemello serie se supera 150):
britannico · canadese · giapponese · spagnolo · australiano · cinese · latinoamericano (MX/AR/BR/CO/CL) · russo · nordico (SE/NO/DK/FI/IS) · mediorientale (EG/SA/AE/LB/IL/IR/TR) · europeo orientale (PL/CZ/HU/RO) · indiano contemporaneo (distinto da Bollywood).

La difficoltà è una sola: `production_countries` include le coproduzioni, quindi mezzo cinema USA risulta britannico o canadese. Usa `without_origin_country` per togliere l'ingrediente dominante e **guarda il campione** per decidere. Per il Giappone e la Corea valuta `with_original_language` invece del paese.

Riporta anche i temi che scarti (Africa, Sud-est asiatico, ecc.) col numero misurato.

## B — `src/catalog/presets/stagioni.js` · categoria `🎄 Natale & Halloween`

Zero cataloghi stagionali oggi. Temi: film di Natale · commedie di Natale · romanzi di Natale · Natale per i più piccoli · Natale in serie TV · Halloween per famiglie · Halloween horror · commedie di Halloween · Halloween in serie TV · Capodanno · San Valentino.

Keyword di partenza: 207317 christmas, 3335 halloween, 613 new year's eve, 9840 romance. Cerca tu le altre (`christmas romance` 272698, `christmas horror` 186466, `halloween party`, `valentine`...). Attenzione: i cataloghi per bambini vogliono il genere Family (10751) o Animation (16), non solo la keyword.

## C — `src/catalog/presets/classici.js` · categorie `🕰️ Classici Eterni` e `📚 Tratti da Libri`

Tre gruppi:
1. **Classici per genere** (spartiacque 1990, come i decenni che già abbiamo): film noir · film muti · commedie classiche · thriller classici · fantascienza e fantasy classiche · film di guerra classici · western classici.
2. **Adattamenti**: tratti da libri (film) · tratti da libri (serie) · tratti da libri per bambini · tratti da young adult.
3. **Pezzi d'epoca**: film in costume / d'epoca · serie in costume / d'epoca.

Keyword di partenza: 9807 film noir, 154802 silent film, 818 based on novel or book, 15101 based on children's book, 246466 based on young adult novel, 15060 period drama, 195013 costume drama. Il punto delicato è che «classico» non è un genere: decidi tu se per «commedie classiche» basta `genre 35 + data < 1990` o se serve anche un filtro di qualità (voti), e mostra il campione.

## D — `src/catalog/presets/identita.js` · categorie `🏳️🌈 LGBTQ+`, `💕 Romantico`, `🙏 Fede & Spiritualità`

1. **LGBTQ+**: film · serie · drammi · commedie (keyword 158718 lgbt). Valuta se serve distinguere «queer» da «gay/lesbico» e scarta il tema se il campione è sporco (attenzione ai film *sull*'omofobia, che non sono film queer).
2. **Romantico**: oggi c'è solo «Commedie romantiche». Aggiungi drammi romantici · romantici piccanti · romantici stranieri. Il resto del romanticismo (strappalacrime, amori impossibili) valutalo tu.
3. **Fede e spiritualità**: film su fede e spiritualità (keyword 11001 religion, 6150 faith, 253695 christian film). Valuta se il campione è devozionale o se pesca film in cui la religione è solo ambientazione.

## E — `src/catalog/presets/genere.js` · categorie esistenti (`🍿 Serata Leggera & Risate`, `🕵️ Crimine, Mistero & Thriller`, `🐉 Fantascienza & Fantasy`, `👻 Brivido & Paura`, `🏮 Solo Anime`)

Buchi di genere, tutti da misurare:
commedie cupe · satira · parodia e spoof · commedie horror · film di gangster (oggi solo serie) · alieni · fantascienza horror · fantascienza thriller · horror adolescenziale · storie sataniche · horror di culto · anime commedie · anime horror · anime drammatici · film sul calcio · film sulla boxe · concerti e live.

Keyword di partenza: 10123 dark comedy, 8201 satire, 11931 spoof / 9755 parody, 9715 superhero, 10291 mafia, 9951 alien, 3335 halloween / 3099 satanism / 163055 satanic cult, 6158 cult film, 13042 football (soccer), 209476 boxing, 6029 concert.

Per gli **anime** sei obbligato a `--engine` (passano da `anime_mappings`) e al genere TV 16 + `with_original_language: 'ja'`. Attenzione: «anime sci-fi» e «anime fantasy» via genere danno lo stesso identico catalogo (10765), quindi non farne due. Se un tema anime duplica `preset_anime_shonen` / `_seinen` / `_mecha` / `_isekai` / `_slice_of_life` / `_dark`, scartalo.
